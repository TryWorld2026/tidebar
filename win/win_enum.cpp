// PRD-ID: A-04, A-05, A-06, A-09, X-01
#include "native.h"

#include <objbase.h>
#include <commdlg.h>
#include <shlobj.h>
#include <shellapi.h>
#include <propsys.h>
#include <propkey.h>
#include <dwmapi.h>
#include <wincodec.h>

#include <algorithm>
#include <cstdlib>
#include <cwchar>
#include <string>
#include <vector>

namespace {

constexpr int MAX_HWND_PER_GROUP = 32;

struct Group {
    std::wstring key;   // lowercase grouping key (AUMID, exe path, or pid fallback)
    std::wstring aumid; // AppUserModelID (may be empty)
    std::wstring exe;   // process image path
    HWND hwnds[MAX_HWND_PER_GROUP]{};
    int count = 0;
    int flags = 0;
    HICON hIcon = nullptr;
    bool iconOwned = false;
    bool custom = false; // icon comes from %APPDATA%\Tidebar\icons (X-01)
    int iconVer = 1;
    bool pinned = false;
    bool ghost = false; // pinned app with no open window (A-05 / X-01)
};

std::vector<Group> g_groups;
// Pinned apps remembered by key + executable path (%APPDATA%\Tidebar\pins.txt).
// They stay in the dock as launchable ghost slots while no window of theirs is open.
std::vector<Group> g_ghosts;
bool g_ghosts_loaded = false;
bool g_ghosts_suppress = false;
// App key hashes hidden from the bar via the app menu (%APPDATA%\Tidebar\hidden.txt).
std::vector<uint32_t> g_hidden;
bool g_hidden_loaded = false;
int g_icon_ver = 1;
std::vector<HWND> g_desk_saved;
int g_epoch = 1;
int g_middle_mode = 0; // 0 = new instance (PRD §9 default), 1 = close, 2 = cycle

std::wstring to_lower(std::wstring s) {
    for (auto& c : s) c = static_cast<wchar_t>(towlower(c));
    return s;
}

bool is_cloaked(HWND hwnd) {
    BOOL cloaked = FALSE;
    if (SUCCEEDED(DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, &cloaked, sizeof(cloaked)))) {
        return cloaked != FALSE;
    }
    return false;
}

bool is_taskbar_candidate(HWND hwnd) {
    if (!hwnd || hwnd == tbhost::hwnd()) return false;
    DWORD pid = 0;
    GetWindowThreadProcessId(hwnd, &pid);
    if (pid == GetCurrentProcessId()) return false; // exclude own process windows

    wchar_t cls[128]{};
    GetClassNameW(hwnd, cls, 128);
    // Test isolation: when TIDEBAR_TEST_CLASS is set, only windows of that class are grouped,
    // so regression suites never pick up unrelated desktop windows as extra dock slots.
    static const std::wstring only_class = [] {
        wchar_t b[128]{};
        DWORD n = GetEnvironmentVariableW(L"TIDEBAR_TEST_CLASS", b, 128);
        return (n > 0 && n < 128) ? std::wstring(b, n) : std::wstring();
    }();
    if (!only_class.empty() && only_class != cls) return false;
    if (wcscmp(cls, L"Shell_TrayWnd") == 0 || wcscmp(cls, L"Shell_SecondaryTrayWnd") == 0 ||
        wcscmp(cls, L"Progman") == 0 || wcscmp(cls, L"WorkerW") == 0 ||
        wcsncmp(cls, L"Xaml_", 5) == 0) {
        return false;
    }

    if (!IsWindowVisible(hwnd) || is_cloaked(hwnd)) return false;
    if ((GetWindowLongPtrW(hwnd, GWL_EXSTYLE) & WS_EX_TOOLWINDOW) != 0) return false;
    if (GetWindow(hwnd, GW_OWNER) != nullptr) return false;

    RECT rc{};
    if (!GetWindowRect(hwnd, &rc)) return false;
    if ((rc.right - rc.left) < 40 || (rc.bottom - rc.top) < 40) return false;
    if (GetWindowTextLengthW(hwnd) <= 0) return false;
    return true;
}

std::wstring query_exe_path(HWND hwnd) {
    DWORD pid = 0;
    GetWindowThreadProcessId(hwnd, &pid);
    if (pid == 0) return L"";
    HANDLE h = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pid);
    if (!h) return L"";
    wchar_t buf[MAX_PATH * 4]{};
    DWORD n = static_cast<DWORD>(sizeof(buf) / sizeof(buf[0]));
    std::wstring out;
    if (QueryFullProcessImageNameW(h, 0, buf, &n)) out.assign(buf, n);
    CloseHandle(h);
    return out;
}

std::wstring query_aumid(HWND hwnd) {
    IPropertyStore* ps = nullptr;
    std::wstring aumid;
    if (SUCCEEDED(SHGetPropertyStoreForWindow(hwnd, IID_PPV_ARGS(&ps))) && ps) {
        PROPVARIANT pv;
        PropVariantInit(&pv);
        if (SUCCEEDED(ps->GetValue(PKEY_AppUserModel_ID, &pv)) && pv.vt == VT_LPWSTR && pv.pwszVal) {
            aumid = pv.pwszVal;
        }
        PropVariantClear(&pv);
        ps->Release();
    }
    return aumid;
}

std::wstring group_key_for(HWND hwnd, std::wstring& out_exe, std::wstring& out_aumid) {
    out_aumid = query_aumid(hwnd);
    out_exe = query_exe_path(hwnd);
    if (!out_aumid.empty()) return to_lower(out_aumid);
    if (!out_exe.empty()) return to_lower(out_exe);
    DWORD pid = 0;
    GetWindowThreadProcessId(hwnd, &pid);
    wchar_t b[48] = L"pid:";
    int k = 4;
    unsigned int u = static_cast<unsigned int>(pid);
    wchar_t tmp[16];
    int t = 0;
    if (u == 0) tmp[t++] = L'0';
    while (u > 0 && t < 16) { tmp[t++] = static_cast<wchar_t>(L'0' + (u % 10)); u /= 10; }
    while (t > 0 && k < 46) b[k++] = tmp[--t];
    b[k] = L'\0';
    return std::wstring(b);
}

bool hwnd_in_group(const Group& g, HWND hwnd) {
    if (!hwnd) return false;
    for (int i = 0; i < g.count; ++i) {
        if (g.hwnds[i] == hwnd) return true;
    }
    return false;
}

HICON extract_hicon(HWND hwnd, const std::wstring& fallback_exe, bool& out_owned) {
    out_owned = false;
    if (hwnd) {
        DWORD_PTR result = 0;
        if (SendMessageTimeoutW(hwnd, WM_GETICON, ICON_BIG, 0, SMTO_ABORTIFHUNG, 35, &result) && result) {
            return reinterpret_cast<HICON>(result);
        }
        if (SendMessageTimeoutW(hwnd, WM_GETICON, ICON_SMALL2, 0, SMTO_ABORTIFHUNG, 35, &result) && result) {
            return reinterpret_cast<HICON>(result);
        }
        LONG_PTR h = GetClassLongPtrW(hwnd, GCLP_HICON);
        if (h) return reinterpret_cast<HICON>(h);
        h = GetClassLongPtrW(hwnd, GCLP_HICONSM);
        if (h) return reinterpret_cast<HICON>(h);
    }

    std::wstring exe = hwnd ? query_exe_path(hwnd) : std::wstring();
    if (exe.empty()) exe = fallback_exe;
    if (!exe.empty()) {
        SHFILEINFOW sfi{};
        if (SHGetFileInfoW(exe.c_str(), 0, &sfi, sizeof(sfi), SHGFI_ICON | SHGFI_LARGEICON)) {
            out_owned = true; // SHGFI_ICON creates a new icon the caller must DestroyIcon
            return sfi.hIcon;
        }
    }
    return nullptr;
}

uint32_t fnv_key_hash(const std::wstring& key) {
    uint32_t h = 2166136261u;
    for (wchar_t c : key) {
        h ^= static_cast<uint32_t>(c & 0xFF);
        h *= 16777619u;
        h ^= static_cast<uint32_t>((c >> 8) & 0xFF);
        h *= 16777619u;
    }
    return h;
}

std::wstring appdata_dir() {
    wchar_t buf[MAX_PATH]{};
    if (FAILED(SHGetFolderPathW(nullptr, CSIDL_APPDATA | CSIDL_FLAG_CREATE, nullptr, 0, buf))) return L"";
    std::wstring d = std::wstring(buf) + L"\\Tidebar";
    CreateDirectoryW(d.c_str(), nullptr);
    return d;
}

std::wstring ghost_pins_path() {
    std::wstring d = appdata_dir();
    if (d.empty()) return L"";
    return d + L"\\pins.txt";
}

std::wstring utf8_to_wide(const std::string& s) {
    if (s.empty()) return L"";
    int n = MultiByteToWideChar(CP_UTF8, 0, s.data(), static_cast<int>(s.size()), nullptr, 0);
    if (n <= 0) return L"";
    std::wstring out(static_cast<size_t>(n), L'\0');
    MultiByteToWideChar(CP_UTF8, 0, s.data(), static_cast<int>(s.size()), out.data(), n);
    return out;
}

std::string wide_to_utf8(const std::wstring& s) {
    if (s.empty()) return "";
    int n = WideCharToMultiByte(CP_UTF8, 0, s.c_str(), static_cast<int>(s.size()), nullptr, 0, nullptr, nullptr);
    if (n <= 0) return "";
    std::string out(static_cast<size_t>(n), '\0');
    WideCharToMultiByte(CP_UTF8, 0, s.c_str(), static_cast<int>(s.size()), out.data(), n, nullptr, nullptr);
    return out;
}

void save_ghost_pins() {
    std::wstring path = ghost_pins_path();
    if (path.empty()) return;
    std::string text;
    for (const auto& g : g_ghosts) {
        if (g.ghost && !g.key.empty() && !g.exe.empty()) {
            text += wide_to_utf8(g.key);
            text += '\t';
            text += wide_to_utf8(g.exe);
            text += '\n';
        }
    }
    std::wstring tmp = path + L".tmp";
    HANDLE h = CreateFileW(tmp.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) return;
    DWORD written = 0;
    bool ok = text.empty() || WriteFile(h, text.data(), static_cast<DWORD>(text.size()), &written, nullptr);
    FlushFileBuffers(h);
    CloseHandle(h);
    if (ok) MoveFileExW(tmp.c_str(), path.c_str(), MOVEFILE_REPLACE_EXISTING);
}

void ensure_ghosts_loaded() {
    if (g_ghosts_loaded) return;
    g_ghosts_loaded = true;
    if (g_ghosts_suppress) return;
    std::wstring path = ghost_pins_path();
    if (path.empty()) return;
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) return;
    std::string text;
    char buf[4096];
    DWORD rd = 0;
    while (ReadFile(h, buf, sizeof(buf), &rd, nullptr) && rd > 0) text.append(buf, rd);
    CloseHandle(h);
    size_t start = 0;
    while (start < text.size()) {
        size_t end = start;
        while (end < text.size() && text[end] != '\n') ++end;
        size_t line_end = end;
        if (line_end > start && text[line_end - 1] == '\r') --line_end;
        size_t tab = start;
        while (tab < line_end && text[tab] != '\t') ++tab;
        if (tab < line_end) {
            std::string key8(text.begin() + static_cast<std::ptrdiff_t>(start), text.begin() + static_cast<std::ptrdiff_t>(tab));
            std::string exe8(text.begin() + static_cast<std::ptrdiff_t>(tab + 1), text.begin() + static_cast<std::ptrdiff_t>(line_end));
            std::wstring key = utf8_to_wide(key8);
            std::wstring exe = utf8_to_wide(exe8);
            if (key.empty() || exe.empty()) { start = end + 1; continue; }
            bool dup = false;
            for (auto& g : g_ghosts) {
                if (g.key == key) { dup = true; break; }
            }
            if (!dup) {
                Group g;
                g.key = key;
                g.exe = exe;
                g.pinned = true;
                g.ghost = true;
                g_ghosts.push_back(g);
            }
        }
        start = end + 1;
    }
}
// `--reset` ignores saved settings for this launch: drop the on-disk pin sidecar too, while
// pins added later in this process (e.g. --import-pins) still work and persist.
void ghosts_suppress_internal() {
    g_ghosts.clear();
    g_ghosts_suppress = true;
    g_ghosts_loaded = true;
}
void upsert_ghost(const std::wstring& key, const std::wstring& exe, const std::wstring& aumid) {
    if (key.empty() || exe.empty()) return;
    ensure_ghosts_loaded();
    for (auto& g : g_ghosts) {
        if (g.key == key) {
            if (g.exe != exe || g.aumid != aumid) { g.exe = exe; g.aumid = aumid; save_ghost_pins(); }
            return;
        }
    }
    Group g;
    g.key = key;
    g.exe = exe;
    g.aumid = aumid;
    g.pinned = true;
    g.ghost = true;
    g_ghosts.push_back(g);
    save_ghost_pins();
}

void remove_ghost(const std::wstring& key) {
    if (key.empty()) return;
    ensure_ghosts_loaded();
    size_t before = g_ghosts.size();
    for (size_t i = 0; i < g_ghosts.size();) {
        if (g_ghosts[i].key == key) {
            g_ghosts.erase(g_ghosts.begin() + static_cast<std::ptrdiff_t>(i));
        } else {
            ++i;
        }
    }
    if (g_ghosts.size() != before) save_ghost_pins();
}

bool ghost_exists(const std::wstring& key) {
    ensure_ghosts_loaded();
    for (const auto& g : g_ghosts) {
        if (g.key == key) return true;
    }
    return false;
}

std::wstring hidden_path() {
    std::wstring d = appdata_dir();
    if (d.empty()) return L"";
    return d + L"\\hidden.txt";
}

void save_hidden() {
    std::wstring path = hidden_path();
    if (path.empty()) return;
    std::string text;
    for (uint32_t h : g_hidden) {
        text += std::to_string(h);
        text += '\n';
    }
    std::wstring tmp = path + L".tmp";
    HANDLE h = CreateFileW(tmp.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) return;
    DWORD written = 0;
    bool ok = text.empty() || WriteFile(h, text.data(), static_cast<DWORD>(text.size()), &written, nullptr);
    FlushFileBuffers(h);
    CloseHandle(h);
    if (ok) MoveFileExW(tmp.c_str(), path.c_str(), MOVEFILE_REPLACE_EXISTING);
}

void ensure_hidden_loaded() {
    if (g_hidden_loaded) return;
    g_hidden_loaded = true;
    std::wstring path = hidden_path();
    if (path.empty()) return;
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) return;
    std::string text;
    char buf[4096];
    DWORD rd = 0;
    while (ReadFile(h, buf, sizeof(buf), &rd, nullptr) && rd > 0) text.append(buf, rd);
    CloseHandle(h);
    size_t start = 0;
    while (start < text.size()) {
        size_t end = start;
        while (end < text.size() && text[end] != '\n' && text[end] != '\r') ++end;
        if (end > start) {
            uint32_t v = static_cast<uint32_t>(strtoul(text.substr(start, end - start).c_str(), nullptr, 10));
            if (v != 0) g_hidden.push_back(v);
        }
        while (end < text.size() && (text[end] == '\n' || text[end] == '\r')) ++end;
        start = end;
    }
}

bool is_hidden(uint32_t hash) {
    ensure_hidden_loaded();
    for (uint32_t h : g_hidden) {
        if (h == hash) return true;
    }
    return false;
}

std::wstring icons_dir() {
    std::wstring d = appdata_dir();
    if (d.empty()) return L"";
    std::wstring dir = d + L"\\icons";
    CreateDirectoryW(dir.c_str(), nullptr);
    return dir;
}

std::wstring custom_src_path(const std::wstring& key) {
    std::wstring dir = icons_dir();
    if (dir.empty() || key.empty()) return L"";
    uint32_t h = fnv_key_hash(key);
    static const wchar_t* hex = L"0123456789abcdef";
    wchar_t name[16];
    int k = 0;
    for (int shift = 28; shift >= 0; shift -= 4) name[k++] = hex[(h >> shift) & 0xF];
    name[k] = L'\0';
    return dir + L"\\" + name + L".src";
}

// Returns the stored icon source path (an .ico or an .exe/.dll) or "" when none is set.
std::wstring custom_icon_source(const std::wstring& key) {
    std::wstring p = custom_src_path(key);
    if (p.empty()) return L"";
    HANDLE h = CreateFileW(p.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) return L"";
    std::string text;
    char buf[2048];
    DWORD rd = 0;
    while (ReadFile(h, buf, sizeof(buf), &rd, nullptr) && rd > 0) text.append(buf, rd);
    CloseHandle(h);
    while (!text.empty() && (text.back() == '\n' || text.back() == '\r' || text.back() == ' ')) text.pop_back();
    return utf8_to_wide(text);
}

bool key_has_custom_icon(const std::wstring& key) { return !custom_icon_source(key).empty(); }

HICON png_to_hicon(const std::wstring& src);

HICON load_custom_icon(const std::wstring& key, bool& out_owned) {
    out_owned = false;
    std::wstring src = custom_icon_source(key);
    if (src.empty()) return nullptr;
    std::wstring ext;
    size_t dot = src.find_last_of(L'.');
    if (dot != std::wstring::npos) ext = to_lower(src.substr(dot));
    if (ext == L".ico") {
        HICON ico = static_cast<HICON>(LoadImageW(nullptr, src.c_str(), IMAGE_ICON, 0, 0, LR_LOADFROMFILE | LR_DEFAULTSIZE));
        if (ico) { out_owned = true; return ico; }
    }
    if (ext == L".png") {
        HICON ico = png_to_hicon(src);
        if (ico) { out_owned = true; return ico; }
    }
    SHFILEINFOW sfi{};
    if (SHGetFileInfoW(src.c_str(), 0, &sfi, sizeof(sfi), SHGFI_ICON | SHGFI_LARGEICON) && sfi.hIcon) {
        out_owned = true;
        return sfi.hIcon;
    }
    return nullptr;
}

void write_custom_source(const std::wstring& key, const std::wstring& src) {
    std::wstring p = custom_src_path(key);
    if (p.empty()) return;
    std::string text = wide_to_utf8(src);
    std::wstring tmp = p + L".tmp";
    HANDLE h = CreateFileW(tmp.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) return;
    DWORD written = 0;
    bool ok = WriteFile(h, text.data(), static_cast<DWORD>(text.size()), &written, nullptr);
    FlushFileBuffers(h);
    CloseHandle(h);
    if (ok) MoveFileExW(tmp.c_str(), p.c_str(), MOVEFILE_REPLACE_EXISTING);
}

void clear_groups() {
    for (auto& g : g_groups) {
        if (g.iconOwned && g.hIcon) DestroyIcon(g.hIcon);
        g.hIcon = nullptr;
        g.iconOwned = false;
    }
    g_groups.clear();
}

void bring_to_front(HWND hwnd) {
    if (!hwnd || !IsWindow(hwnd)) return;
    ShowWindow(hwnd, IsIconic(hwnd) ? SW_RESTORE : SW_SHOW);
    HWND fg = GetForegroundWindow();
    DWORD curThread = GetCurrentThreadId();
    DWORD fgThread = fg ? GetWindowThreadProcessId(fg, nullptr) : 0;
    DWORD tgtThread = GetWindowThreadProcessId(hwnd, nullptr);
    bool attachedFg = fgThread && fgThread != curThread && AttachThreadInput(curThread, fgThread, TRUE);
    bool attachedTgt = tgtThread && tgtThread != curThread && tgtThread != fgThread &&
                       AttachThreadInput(curThread, tgtThread, TRUE);

    SetForegroundWindow(hwnd);
    BringWindowToTop(hwnd);
    SetActiveWindow(hwnd);

    if (attachedTgt) AttachThreadInput(curThread, tgtThread, FALSE);
    if (attachedFg) AttachThreadInput(curThread, fgThread, FALSE);
}

bool launch_new_instance(const Group& g) {
    if (g.exe.empty()) return false;
    std::wstring base = g.exe;
    size_t slash = base.find_last_of(L"\\/");
    if (slash != std::wstring::npos) base = base.substr(slash + 1);
    if (!base.empty() && _wcsicmp(base.c_str(), L"ApplicationFrameHost.exe") == 0 && !g.aumid.empty()) {
        std::wstring target = L"shell:appsFolder\\" + g.aumid;
        return reinterpret_cast<INT_PTR>(ShellExecuteW(nullptr, L"open", L"explorer.exe", target.c_str(), nullptr, SW_SHOWNORMAL)) > 32;
    }
    return reinterpret_cast<INT_PTR>(ShellExecuteW(nullptr, L"open", g.exe.c_str(), nullptr, nullptr, SW_SHOWNORMAL)) > 32;
}

BOOL CALLBACK collect_hwnd_proc(HWND h, LPARAM lp) {
    if (is_taskbar_candidate(h)) reinterpret_cast<std::vector<HWND>*>(lp)->push_back(h);
    return TRUE;
}

// X-01: attention requests captured from the shell hook (HSHELL_FLASH) until the window is focused.
std::vector<HWND> g_flash;

int flash_index_of(HWND h) {
    for (size_t i = 0; i < g_flash.size(); ++i) {
        if (g_flash[i] == h) return static_cast<int>(i);
    }
    return -1;
}

void flash_note_internal(HWND h) {
    if (!h) return;
    if (flash_index_of(h) < 0 && g_flash.size() < 32) g_flash.push_back(h);
}

void flash_clear_internal(HWND h) {
    int at = flash_index_of(h);
    if (at >= 0) g_flash.erase(g_flash.begin() + at);
}

// Decodes an image file (.png) through WIC into a 64x64 alpha icon (X-01 custom icons).
HICON png_to_hicon(const std::wstring& src) {
    IWICImagingFactory* fac = nullptr;
    if (FAILED(CoCreateInstance(CLSID_WICImagingFactory, nullptr, CLSCTX_INPROC_SERVER, IID_PPV_ARGS(&fac))) || !fac) return nullptr;
    IWICBitmapDecoder* dec = nullptr;
    IWICBitmapFrameDecode* frame = nullptr;
    IWICFormatConverter* conv = nullptr;
    HICON out = nullptr;
    if (SUCCEEDED(fac->CreateDecoderFromFilename(src.c_str(), nullptr, GENERIC_READ, WICDecodeMetadataCacheOnDemand, &dec)) && dec &&
        SUCCEEDED(dec->GetFrame(0, &frame)) && frame &&
        SUCCEEDED(fac->CreateFormatConverter(&conv)) && conv &&
        SUCCEEDED(conv->Initialize(frame, GUID_WICPixelFormat32bppBGRA, WICBitmapDitherTypeNone, nullptr, 0.0, WICBitmapPaletteTypeCustom))) {
        UINT w = 0, h = 0;
        if (SUCCEEDED(conv->GetSize(&w, &h)) && w > 0 && h > 0) {
            std::vector<uint8_t> spx(static_cast<size_t>(w) * h * 4);
            if (SUCCEEDED(conv->CopyPixels(nullptr, w * 4, static_cast<UINT>(spx.size()), spx.data()))) {
                const int S = 64;
                const double sc = 64.0 / static_cast<double>(w > h ? w : h);
                const int dw = static_cast<int>(w * sc + 0.5), dh = static_cast<int>(h * sc + 0.5);
                const int ox = (S - dw) / 2, oy = (S - dh) / 2;
                std::vector<uint8_t> px(static_cast<size_t>(S) * S * 4, 0);
                for (int y = 0; y < dh; ++y) {
                    int sy = static_cast<int>((y + 0.5) * static_cast<double>(h) / dh);
                    if (sy >= static_cast<int>(h)) sy = static_cast<int>(h) - 1;
                    for (int x = 0; x < dw; ++x) {
                        int sx = static_cast<int>((x + 0.5) * static_cast<double>(w) / dw);
                        if (sx >= static_cast<int>(w)) sx = static_cast<int>(w) - 1;
                        const uint8_t* s0 = &spx[(static_cast<size_t>(sy) * w + sx) * 4];
                        uint8_t* d0 = &px[(static_cast<size_t>(oy + y) * S + (ox + x)) * 4];
                        d0[0] = s0[0]; d0[1] = s0[1]; d0[2] = s0[2]; d0[3] = s0[3];
                    }
                }
                BITMAPV5HEADER bi{};
                bi.bV5Size = sizeof(bi);
                bi.bV5Width = S;
                bi.bV5Height = -S;
                bi.bV5Planes = 1;
                bi.bV5BitCount = 32;
                bi.bV5Compression = BI_BITFIELDS;
                bi.bV5RedMask = 0x00FF0000;
                bi.bV5GreenMask = 0x0000FF00;
                bi.bV5BlueMask = 0x000000FF;
                bi.bV5AlphaMask = 0xFF000000;
                void* bits = nullptr;
                HDC hdc = GetDC(nullptr);
                HBITMAP hbm = hdc ? CreateDIBSection(hdc, reinterpret_cast<BITMAPINFO*>(&bi), DIB_RGB_COLORS, &bits, nullptr, 0) : nullptr;
                if (hbm && bits) {
                    memcpy(bits, px.data(), px.size());
                    HBITMAP hbmMask = CreateBitmap(S, S, 1, 1, nullptr);
                    ICONINFO ii{};
                    ii.fIcon = TRUE;
                    ii.hbmColor = hbm;
                    ii.hbmMask = hbmMask;
                    out = CreateIconIndirect(&ii);
                    if (hbmMask) DeleteObject(hbmMask);
                }
                if (hbm) DeleteObject(hbm);
                if (hdc) ReleaseDC(nullptr, hdc);
            }
        }
    }
    if (conv) conv->Release();
    if (frame) frame->Release();
    if (dec) dec->Release();
    fac->Release();
    return out;
}

} // namespace

namespace tbenum {

int refresh();

void suppress_ghosts() { ghosts_suppress_internal(); }

// X-01: "Hide this app from the bar" keeps the key hash in hidden.txt so the app stays
// out of the dock (live and ghost) until the dock menu restores hidden apps.
int hide_group(int index) {
    if (index < 0 || index >= static_cast<int>(g_groups.size())) return 0;
    std::wstring key = g_groups[index].key;
    if (key.empty()) return 0;
    ensure_hidden_loaded();
    uint32_t h = fnv_key_hash(key);
    if (!is_hidden(h)) g_hidden.push_back(h);
    save_hidden();
    refresh();
    ++g_epoch;
    return 1;
}

int unhide_all() {
    ensure_hidden_loaded();
    if (g_hidden.empty()) return 0;
    g_hidden.clear();
    save_hidden();
    refresh();
    ++g_epoch;
    return 1;
}

int hidden_count() {
    ensure_hidden_loaded();
    return static_cast<int>(g_hidden.size());
}

int has_custom_icon(int index) {
    if (index < 0 || index >= static_cast<int>(g_groups.size())) return 0;
    return key_has_custom_icon(g_groups[index].key) ? 1 : 0;
}

// X-01: "Change icon…" picks an .ico/.exe/.dll through the system open dialog and records
// the source path in %APPDATA%\Tidebar\icons\<hash>.src; the icon is re-extracted on refresh.
int pick_icon(int index) {
    if (index < 0 || index >= static_cast<int>(g_groups.size())) return 0;
    std::wstring key = g_groups[index].key;
    if (key.empty()) return 0;
    wchar_t file[MAX_PATH * 2]{};
    OPENFILENAMEW ofn{};
    ofn.lStructSize = sizeof(ofn);
    ofn.hwndOwner = tbhost::hwnd();
    ofn.lpstrFilter = L"图标或程序 (*.ico;*.png;*.exe;*.dll)\0*.ico;*.png;*.exe;*.dll\0所有文件 (*.*)\0*.*\0\0";
    ofn.lpstrFile = file;
    ofn.nMaxFile = static_cast<DWORD>(sizeof(file) / sizeof(file[0]));
    ofn.lpstrTitle = L"选择图标文件";
    ofn.Flags = OFN_FILEMUSTEXIST | OFN_PATHMUSTEXIST | OFN_NOCHANGEDIR | OFN_HIDEREADONLY;
    if (!GetOpenFileNameW(&ofn)) return 0;
    write_custom_source(key, file);
    ++g_icon_ver;
    refresh();
    ++g_epoch;
    return 1;
}

int reset_icon(int index) {
    if (index < 0 || index >= static_cast<int>(g_groups.size())) return 0;
    std::wstring p = custom_src_path(g_groups[index].key);
    if (p.empty()) return 0;
    DeleteFileW(p.c_str());
    ++g_icon_ver;
    refresh();
    ++g_epoch;
    return 1;
}

// X-01: amber "needs attention" state (HSHELL_FLASH); clears on focus, destroy or when the window hides.
int flashing(int index) {
    if (index < 0 || index >= static_cast<int>(g_groups.size())) return 0;
    const Group& g = g_groups[index];
    HWND fg = GetForegroundWindow();
    for (int i = 0; i < g.count; ++i) {
        HWND h = g.hwnds[i];
        int at = flash_index_of(h);
        if (at < 0) continue;
        if (h == fg) { g_flash.erase(g_flash.begin() + at); continue; }
        if (IsWindow(h) && IsWindowVisible(h)) return 1;
    }
    return 0;
}

void flash_note(HWND h) { flash_note_internal(h); }
void flash_clear(HWND h) { flash_clear_internal(h); }

int refresh() {
    std::vector<HWND> hwndsRaw;
    hwndsRaw.reserve(64);
    EnumWindows(collect_hwnd_proc, reinterpret_cast<LPARAM>(&hwndsRaw));

    std::vector<Group> found;
    found.reserve(32);
    ensure_hidden_loaded();
    for (HWND hwnd : hwndsRaw) {
        std::wstring exe, aumid;
        std::wstring key = group_key_for(hwnd, exe, aumid);
        if (is_hidden(fnv_key_hash(key))) continue;
        int idx = -1;
        for (size_t i = 0; i < found.size(); ++i) {
            if (found[i].key == key) { idx = static_cast<int>(i); break; }
        }
        if (idx < 0) {
            Group ng;
            ng.key = key;
            ng.exe = exe;
            ng.aumid = aumid;
            found.push_back(ng);
            idx = static_cast<int>(found.size()) - 1;
        }
        Group& g = found[idx];
        if (g.count < MAX_HWND_PER_GROUP) g.hwnds[g.count++] = hwnd;
    }

    // Pinned apps with no live window stay as launchable ghost slots (A-05 / X-01).
    ensure_ghosts_loaded();
    for (const auto& gh : g_ghosts) {
        if (is_hidden(fnv_key_hash(gh.key))) continue;
        bool live = false;
        for (auto& f : found) {
            if (f.key == gh.key) { f.pinned = true; live = true; break; }
        }
        if (!live) {
            Group g = gh;
            g.pinned = true;
            g.ghost = true;
            g.count = 0;
            found.push_back(g);
        }
    }

    // Preserve existing slot order first, then append newly seen groups (stable taskbar slots).
    std::vector<Group> next;
    next.reserve(TB_MAX_GROUPS);
    for (size_t pi = 0; pi < g_groups.size() && static_cast<int>(next.size()) < TB_MAX_GROUPS; ++pi) {
        for (auto& f : found) {
            if (!f.key.empty() && f.key == g_groups[pi].key) {
                f.pinned = g_groups[pi].pinned || f.ghost;
                next.push_back(f);
                f.key.clear();
                break;
            }
        }
    }
    for (auto& f : found) {
        if (!f.key.empty() && static_cast<int>(next.size()) < TB_MAX_GROUPS) {
            // A ghost is always a pinned placeholder; a live app on the ghost list stays pinned.
            f.pinned = f.pinned || f.ghost;
            next.push_back(f);
            f.key.clear();
        }
    }
    // Pinned groups always occupy the front block of the dock, in their pin order.
    std::stable_partition(next.begin(), next.end(), [](const Group& g) { return g.pinned; });

    HWND fg = GetForegroundWindow();
    HWND fgRoot = fg ? GetAncestor(fg, GA_ROOT) : nullptr;
    for (auto& g : next) {
        bool anyFg = false;
        bool allMin = (g.count > 0);
        for (int i = 0; i < g.count; ++i) {
            HWND h = g.hwnds[i];
            HWND root = GetAncestor(h, GA_ROOT);
            if (h == fg || (root && fg && root == fgRoot)) anyFg = true;
            if (!IsIconic(h)) allMin = false;
        }
        g.flags = 1 | (anyFg ? 2 : 0) | (allMin ? 4 : 0) | (g.ghost ? 8 : 0);

        bool want_custom = key_has_custom_icon(g.key);
        g.iconVer = g_icon_ver;
        bool reused = false;
        for (auto& prev : g_groups) {
            if (prev.hIcon && prev.key == g.key && prev.custom == want_custom && prev.iconVer == g_icon_ver) {
                g.hIcon = prev.hIcon;
                g.iconOwned = prev.iconOwned;
                g.custom = prev.custom;
                prev.hIcon = nullptr;
                prev.iconOwned = false;
                reused = true;
                break;
            }
        }
        if (!reused) {
            bool owned = false;
            if (want_custom) {
                g.hIcon = load_custom_icon(g.key, owned);
                g.iconOwned = owned;
                g.custom = owned;
            }
            if (!g.hIcon) {
                g.hIcon = extract_hicon(g.count > 0 ? g.hwnds[0] : nullptr, g.exe, owned);
                g.iconOwned = owned;
                g.custom = false;
            }
        }
    }

    bool changed = (next.size() != g_groups.size());
    if (!changed) {
        for (size_t i = 0; i < next.size(); ++i) {
            // A-04: a group's window count feeds the slot count badge, so count changes must repaint.
            if (next[i].key != g_groups[i].key || next[i].flags != g_groups[i].flags || next[i].count != g_groups[i].count) {
                changed = true;
                break;
            }
        }
    }
    if (changed) ++g_epoch;

    clear_groups();
    g_groups.swap(next);
    return static_cast<int>(g_groups.size());
}

int epoch() { return g_epoch; }

// Show desktop button (X-02): first press minimizes every visible group window and remembers it;
// the next press restores exactly those windows. Mirrors the Win+D toggle semantics.
int show_desktop() {
    bool any_visible = false;
    for (const Group& g : g_groups) {
        for (int i = 0; i < g.count; ++i) {
            HWND h = g.hwnds[i];
            if (h && IsWindow(h) && IsWindowVisible(h) && !IsIconic(h)) { any_visible = true; break; }
        }
        if (any_visible) break;
    }
    if (any_visible) {
        g_desk_saved.clear();
        for (const Group& g : g_groups) {
            for (int i = 0; i < g.count; ++i) {
                HWND h = g.hwnds[i];
                if (h && IsWindow(h) && IsWindowVisible(h) && !IsIconic(h)) g_desk_saved.push_back(h);
            }
        }
        for (HWND h : g_desk_saved) ShowWindow(h, SW_MINIMIZE);
    } else {
        for (HWND h : g_desk_saved) {
            if (IsWindow(h) && IsIconic(h)) ShowWindow(h, SW_RESTORE);
        }
        g_desk_saved.clear();
    }
    ++g_epoch;
    return 1;
}

// Smart auto-hide (A-09): true when a maximized window or a near-fullscreen window
// (>= 85% of the work area, e.g. borderless video) sits on the dock's monitor.
int dock_covered() {
    HWND self = tbhost::hwnd();
    if (!self) return 0;
    HMONITOR hm = MonitorFromWindow(self, MONITOR_DEFAULTTONEAREST);
    MONITORINFO mi{};
    mi.cbSize = sizeof(mi);
    if (!hm || !GetMonitorInfoW(hm, &mi)) return 0;
    struct Ctx { HMONITOR hm; RECT work; bool hit; } ctx{ hm, mi.rcWork, false };
    EnumWindows([](HWND h, LPARAM lp) -> BOOL {
        auto* c = reinterpret_cast<Ctx*>(lp);
        if (!is_taskbar_candidate(h)) return TRUE;
        if (MonitorFromWindow(h, MONITOR_DEFAULTTONEAREST) != c->hm) return TRUE;
        if (IsZoomed(h)) { c->hit = true; return FALSE; }
        RECT r{};
        if (!GetWindowRect(h, &r)) return TRUE;
        long long ww = r.right - r.left, wh = r.bottom - r.top;
        long long mw = c->work.right - c->work.left, mh = c->work.bottom - c->work.top;
        if (mw <= 0 || mh <= 0) return TRUE;
        if (ww * 100 >= mw * 85 && wh * 100 >= mh * 85) { c->hit = true; return FALSE; }
        return TRUE;
    }, reinterpret_cast<LPARAM>(&ctx));
    return ctx.hit ? 1 : 0;
}

int flags(int index) {
    if (index < 0 || index >= static_cast<int>(g_groups.size())) return 0;
    return g_groups[index].flags;
}

HICON icon(int index) {
    if (index < 0 || index >= static_cast<int>(g_groups.size())) return nullptr;
    return g_groups[index].hIcon;
}

int group_count() { return static_cast<int>(g_groups.size()); }

int middle_click(int index);

int action(int index, int act) {
    if (act == 4) return middle_click(index); // configured middle-click action (PRD §9)
    if (index < 0 || index >= static_cast<int>(g_groups.size())) return 0;
    const Group& g = g_groups[index];
    // Ghost slots (pinned, no window yet) only support launching and shell actions.
    if (g.count == 0 && act != 1 && act != 6 && act != 7 && act != 8 && act != 10) return 0;

    if (act == 6) return launch_new_instance(g) ? 1 : 0;
    if (act == 7) {
        if (g.exe.empty()) return 0;
        std::wstring args = L"/select,\"" + g.exe + L"\"";
        HINSTANCE r = ShellExecuteW(nullptr, L"open", L"explorer.exe", args.c_str(), nullptr, SW_SHOWNORMAL);
        return reinterpret_cast<INT_PTR>(r) > 32 ? 1 : 0;
    }
    if (act == 8) {
        // Run as administrator (X-01): UAC elevation through the runas verb; UWP apps fall back to launching the AUMID.
        if (!g.exe.empty()) {
            SHELLEXECUTEINFOW sei{};
            sei.cbSize = sizeof(sei);
            sei.fMask = SEE_MASK_FLAG_NO_UI;
            sei.lpVerb = L"runas";
            sei.lpFile = g.exe.c_str();
            sei.nShow = SW_SHOWNORMAL;
            return ShellExecuteExW(&sei) ? 1 : 0;
        }
        if (!g.aumid.empty()) {
            std::wstring target = L"shell:appsFolder\\" + g.aumid;
            return reinterpret_cast<INT_PTR>(ShellExecuteW(nullptr, L"open", L"explorer.exe", target.c_str(), nullptr, SW_SHOWNORMAL)) > 32 ? 1 : 0;
        }
        return 0;
    }
    if (act == 9) {
        // End task (X-01): confirm, then terminate the process that owns the group's window.
        std::wstring name = g.exe;
        size_t slash = name.find_last_of(L"\\/");
        if (slash != std::wstring::npos) name = name.substr(slash + 1);
        if (name.empty()) name = g.key;
        std::wstring msg = L"结束任务？\n\n将强制终止 \"" + name + L"\" 的进程，未保存的数据可能丢失。";
        if (MessageBoxW(nullptr, msg.c_str(), L"Tidebar", MB_YESNO | MB_ICONWARNING | MB_DEFBUTTON2) != IDYES) return 0;
        DWORD pid = 0;
        GetWindowThreadProcessId(g.hwnds[0], &pid);
        if (!pid) return 0;
        HANDLE hp = OpenProcess(PROCESS_TERMINATE, FALSE, pid);
        if (!hp) return 0;
        BOOL ok = TerminateProcess(hp, 1);
        CloseHandle(hp);
        ++g_epoch;
        return ok ? 1 : 0;
    }
    if (act == 10) {
        // Shell properties dialog for the app executable (X-01 "属性"). The properties verb
        // goes through IContextMenu, so COM must be initialized on this thread first.
        if (g.exe.empty()) return 0;
        HRESULT ci = CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED | COINIT_DISABLE_OLE1DDE);
        SHELLEXECUTEINFOW sei{};
        sei.cbSize = sizeof(sei);
        sei.fMask = SEE_MASK_INVOKEIDLIST;
        sei.lpVerb = L"properties";
        sei.lpFile = g.exe.c_str();
        sei.nShow = SW_SHOW;
        BOOL ok = ShellExecuteExW(&sei);
        if (SUCCEEDED(ci)) CoUninitialize();
        return ok ? 1 : 0;
    }
    if (act == 11) {
        for (int i = 0; i < g.count; ++i) PostMessageW(g.hwnds[i], WM_SYSCOMMAND, SC_CLOSE, 0);
        ++g_epoch;
        return 1;
    }
    if (act == 12) {
        for (int i = 0; i < g.count; ++i) ShowWindow(g.hwnds[i], SW_MINIMIZE);
        ++g_epoch;
        return 1;
    }

    if (act == 1) {
        if (g.count == 0) return launch_new_instance(g) ? 1 : 0;
        HWND fg = GetForegroundWindow();
        if (fg && hwnd_in_group(g, fg)) {
            ShowWindow(fg, SW_MINIMIZE);
            ++g_epoch;
            return 1;
        }
        HWND target = g.hwnds[0];
        for (int i = 0; i < g.count; ++i) {
            if (!IsIconic(g.hwnds[i])) { target = g.hwnds[i]; break; }
        }
        bring_to_front(target);
        ++g_epoch;
        return 1;
    }

    if (act == 2) {
        HWND target = g.hwnds[0];
        HWND fg = GetForegroundWindow();
        if (fg && hwnd_in_group(g, fg)) target = fg;
        PostMessageW(target, WM_SYSCOMMAND, SC_CLOSE, 0);
        ++g_epoch;
        return 1;
    }

    if (act == 3) {
        HINSTANCE r = ShellExecuteW(nullptr, L"open", L"explorer.exe", nullptr, nullptr, SW_SHOWNORMAL);
        return reinterpret_cast<INT_PTR>(r) > 32 ? 1 : 0;
    }

    if (act == 5) {
        HWND fg = GetForegroundWindow();
        int start = 0;
        for (int i = 0; i < g.count; ++i) {
            if (g.hwnds[i] == fg) { start = (i + 1) % g.count; break; }
        }
        bring_to_front(g.hwnds[start]);
        ++g_epoch;
        return 1;
    }

    return 0;
}

void set_middle_mode(int mode) {
    g_middle_mode = (mode < 0 || mode > 2) ? 0 : mode;
}

// Stable 32-bit FNV-1a hash of the group key, used by the Blood settings store (E-02).
int key_hash(int index) {
    if (index < 0 || index >= static_cast<int>(g_groups.size())) return 0;
    return static_cast<int>(fnv_key_hash(g_groups[index].key));
}

int pinned(int index) {
    if (index < 0 || index >= static_cast<int>(g_groups.size())) return 0;
    return g_groups[index].pinned ? 1 : 0;
}

// Pin moves a group to the end of the pinned block; unpin moves it to the front of the rest.
int set_pin(int index, bool on) {
    if (index < 0 || index >= static_cast<int>(g_groups.size())) return 0;
    if (g_groups[index].pinned == on) return 1;
    Group g = g_groups[index];
    if (!on && g.ghost) {
        // Unpinning a not-running slot removes it from the dock and from pins.txt.
        remove_ghost(g.key);
        g_groups.erase(g_groups.begin() + index);
        ++g_epoch;
        return 1;
    }
    if (on && !g.exe.empty()) {
        upsert_ghost(g.key, g.exe, g.aumid);
    } else if (!on) {
        remove_ghost(g.key);
    }
    g.pinned = on;
    g_groups.erase(g_groups.begin() + index);
    size_t insert = 0;
    while (insert < g_groups.size() && g_groups[insert].pinned) ++insert;
    g_groups.insert(g_groups.begin() + insert, g);
    ++g_epoch;
    return 1;
}

// Drag reorder: pinned groups may only move inside the pinned block and unpinned groups
// inside the rest, so the front block invariant survives every move.
int move(int from, int to) {
    int sz = static_cast<int>(g_groups.size());
    if (from < 0 || from >= sz) return 0;
    if (to < 0) to = 0;
    if (to >= sz) to = sz - 1;
    int p = 0;
    for (const auto& g : g_groups) {
        if (g.pinned) ++p;
    }
    if (g_groups[from].pinned) {
        if (to >= p) to = p - 1;
        if (to < 0) to = 0;
    } else {
        if (to < p) to = p;
    }
    if (to == from) return 1;
    Group g = g_groups[from];
    g_groups.erase(g_groups.begin() + from);
    g_groups.insert(g_groups.begin() + to, g);
    ++g_epoch;
    return 1;
}

int middle_mode() { return g_middle_mode; }

int middle_click(int index) {
    if (g_middle_mode == 1) return action(index, 2);
    if (g_middle_mode == 2) return action(index, 5);
    if (index < 0 || index >= static_cast<int>(g_groups.size())) return 0;
    return launch_new_instance(g_groups[index]) ? 1 : 0;
}

// Import Windows taskbar pins (X-01): resolve every .lnk in the TaskBar pinned folder
// (or an explicit directory for tests) to its .exe target and keep it as a pinned slot.
int import_taskbar_pins(const std::wstring& dir_override) {
    std::wstring dir = dir_override;
    if (dir.empty()) {
        std::wstring appdata = appdata_dir();
        if (appdata.empty()) return 0;
        size_t slash = appdata.find_last_of(L'\\');
        std::wstring base = slash == std::wstring::npos ? appdata : appdata.substr(0, slash);
        dir = base + L"\\Microsoft\\Internet Explorer\\Quick Launch\\User Pinned\\TaskBar";
    }
    std::wstring pattern = dir + L"\\*.lnk";
    WIN32_FIND_DATAW fd{};
    HANDLE hf = FindFirstFileW(pattern.c_str(), &fd);
    if (hf == INVALID_HANDLE_VALUE) return 0;
    ensure_ghosts_loaded();
    bool com_init = SUCCEEDED(CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED | COINIT_DISABLE_OLE1DDE));
    int added = 0;
    do {
        if (fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) continue;
        IShellLinkW* sl = nullptr;
        if (FAILED(CoCreateInstance(CLSID_ShellLink, nullptr, CLSCTX_INPROC_SERVER, IID_PPV_ARGS(&sl))) || !sl) continue;
        IPersistFile* pf = nullptr;
        if (SUCCEEDED(sl->QueryInterface(IID_PPV_ARGS(&pf))) && pf) {
            std::wstring full = dir + L"\\" + fd.cFileName;
            if (SUCCEEDED(pf->Load(full.c_str(), STGM_READ))) {
                wchar_t target[MAX_PATH * 4]{};
                if (SUCCEEDED(sl->GetPath(target, MAX_PATH * 4, nullptr, 0)) && target[0]) {
                    std::wstring exe(target);
                    if (exe.size() > 4 && _wcsicmp(exe.c_str() + exe.size() - 4, L".exe") == 0) {
                        if (GetFileAttributesW(exe.c_str()) != INVALID_FILE_ATTRIBUTES) {
                            std::wstring key = to_lower(exe);
                            bool exists = ghost_exists(key);
                            if (!exists) {
                                for (const auto& lg : g_groups) {
                                    if (lg.key == key) { exists = true; break; }
                                }
                            }
                            if (!exists) {
                                upsert_ghost(key, exe, L"");
                                ++added;
                            }
                        }
                    }
                }
            }
            pf->Release();
        }
        sl->Release();
    } while (FindNextFileW(hf, &fd));
    FindClose(hf);
    if (com_init) CoUninitialize();
    return added;
}

// Drag-out (A-06): grab a preview thumbnail's window and move it with the cursor. The grab anchor
// is the cursor position at drag start; a cancelled drag restores the original rect and window state.
namespace {
struct PullState {
    bool active = false;
    HWND hwnd = nullptr;
    RECT orig{};
    POINT grab{};
    bool was_max = false;
    bool was_min = false;
};
PullState g_pull;
} // namespace

void cleanup() {
    if (g_pull.active) pull_end(true);
    clear_groups();
}

int window_count(int index) {
    if (index < 0 || index >= static_cast<int>(g_groups.size())) return 0;
    return g_groups[index].count;
}

HWND window_hwnd(int index, int wi) {
    if (index < 0 || index >= static_cast<int>(g_groups.size())) return nullptr;
    const Group& g = g_groups[index];
    if (wi < 0 || wi >= g.count) return nullptr;
    return g.hwnds[wi];
}

// Per-window actions for the hover preview cards (A-06): act 1 = activate, act 2 = close.
int window_action(int index, int wi, int act) {
    if (index < 0 || index >= static_cast<int>(g_groups.size())) return 0;
    const Group& g = g_groups[index];
    if (wi < 0 || wi >= g.count) return 0;
    HWND h = g.hwnds[wi];
    if (!IsWindow(h)) return 0;
    if (act == 1) {
        if (IsIconic(h)) ShowWindow(h, SW_RESTORE);
        bring_to_front(h);
        ++g_epoch;
        return 1;
    }
    if (act == 2) {
        PostMessageW(h, WM_SYSCOMMAND, SC_CLOSE, 0);
        ++g_epoch;
        return 1;
    }
    return 0;
}

// Quick arrangements (A-06) for multi-window groups: cascade, side-by-side columns, uniform grid
// (ceil(sqrt(n)) columns) and 2x2 quadrants, laid out in the work area of the group's monitor.
int arrange(int index, int mode) {
    if (index < 0 || index >= static_cast<int>(g_groups.size())) return 0;
    const Group& g = g_groups[index];
    if (g.count < 2 || mode < 0 || mode > 3) return 0;
    HWND ref = GetForegroundWindow();
    if (!ref || !hwnd_in_group(g, ref)) {
        ref = g.hwnds[0];
        for (int i = 0; i < g.count; ++i) {
            if (!IsIconic(g.hwnds[i])) { ref = g.hwnds[i]; break; }
        }
    }
    HMONITOR hm = MonitorFromWindow(ref, MONITOR_DEFAULTTONEAREST);
    MONITORINFO mi{};
    mi.cbSize = sizeof(mi);
    if (!hm || !GetMonitorInfoW(hm, &mi)) return 0;
    const RECT wa = mi.rcWork;
    const int W = wa.right - wa.left;
    const int H = wa.bottom - wa.top;
    if (W <= 0 || H <= 0) return 0;
    for (int i = 0; i < g.count; ++i) {
        if (IsIconic(g.hwnds[i])) ShowWindow(g.hwnds[i], SW_RESTORE);
    }
    for (int i = 0; i < g.count; ++i) {
        HWND h = g.hwnds[i];
        if (!h || !IsWindow(h)) continue;
        int x = wa.left, y = wa.top, w = W, hgt = H;
        if (mode == 0) {
            // Cascade: 75% of the work area, stepped 28 px, clamped inside the work area.
            const int cw = (W * 3) / 4, ch = (H * 3) / 4;
            const int k = i % 8;
            const int maxx = wa.right - cw, maxy = wa.bottom - ch;
            x = wa.left + (W - cw) / 2 + k * 28;
            y = wa.top + (H - ch) / 2 + k * 28;
            if (x > maxx) x = maxx;
            if (y > maxy) y = maxy;
            w = cw;
            hgt = ch;
        } else if (mode == 1) {
            // Side-by-side: full-height columns left to right.
            const int colW = W / g.count;
            x = wa.left + i * colW;
            w = (i == g.count - 1) ? (wa.right - x) : colW;
        } else if (mode == 2) {
            // Uniform grid: columns = ceil(sqrt(n)), rows = ceil(n / columns).
            int cols = 1;
            while (cols * cols < g.count) ++cols;
            const int rows = (g.count + cols - 1) / cols;
            const int colW = W / cols, rowH = H / rows;
            const int cx = i % cols, cy = i / cols;
            x = wa.left + cx * colW;
            y = wa.top + cy * rowH;
            w = (cx == cols - 1) ? (wa.right - x) : colW;
            hgt = (cy == rows - 1) ? (wa.bottom - y) : rowH;
        } else {
            // Quadrants: two columns filled top-to-bottom quadrant by quadrant (TL, TR, BL, BR).
            const int rows = (g.count + 1) / 2;
            const int colW = W / 2, rowH = H / rows;
            const int cx = i % 2, cy = i / 2;
            x = wa.left + cx * colW;
            y = wa.top + cy * rowH;
            w = (cx == 1) ? (wa.right - x) : colW;
            hgt = (cy == rows - 1) ? (wa.bottom - y) : rowH;
        }
        SetWindowPos(h, nullptr, x, y, w, hgt, SWP_NOZORDER | SWP_NOACTIVATE);
    }
    ++g_epoch;
    return 1;
}

int pull_start(int index, int wi) {
    if (index < 0 || index >= static_cast<int>(g_groups.size())) return 0;
    const Group& g = g_groups[index];
    if (wi < 0 || wi >= g.count) return 0;
    HWND h = g.hwnds[wi];
    if (!h || !IsWindow(h)) return 0;
    if (g_pull.active) pull_end(true);
    g_pull = PullState{};
    g_pull.hwnd = h;
    g_pull.was_max = IsZoomed(h) != FALSE;
    g_pull.was_min = IsIconic(h) != FALSE;
    if (g_pull.was_max || g_pull.was_min) ShowWindow(h, SW_RESTORE);
    GetWindowRect(h, &g_pull.orig);
    GetCursorPos(&g_pull.grab);
    g_pull.active = true;
    ++g_epoch;
    return 1;
}

int pull_move() {
    if (!g_pull.active || !g_pull.hwnd || !IsWindow(g_pull.hwnd)) return 0;
    POINT pt{};
    if (!GetCursorPos(&pt)) return 0;
    SetWindowPos(g_pull.hwnd, nullptr, g_pull.orig.left + (pt.x - g_pull.grab.x), g_pull.orig.top + (pt.y - g_pull.grab.y),
                 0, 0, SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE);
    return 1;
}

int pull_end(bool cancel) {
    if (!g_pull.active) return 0;
    HWND h = g_pull.hwnd;
    g_pull.active = false;
    if (h && IsWindow(h)) {
        if (cancel) {
            SetWindowPos(h, nullptr, g_pull.orig.left, g_pull.orig.top, g_pull.orig.right - g_pull.orig.left,
                         g_pull.orig.bottom - g_pull.orig.top, SWP_NOZORDER | SWP_NOACTIVATE);
            if (g_pull.was_max) ShowWindow(h, SW_SHOWMAXIMIZED);
            else if (g_pull.was_min) ShowWindow(h, SW_SHOWMINIMIZED);
        }
    }
    g_pull.hwnd = nullptr;
    g_pull.was_max = false;
    g_pull.was_min = false;
    ++g_epoch;
    return 1;
}

std::wstring window_title(int index, int wi) {
    if (index < 0 || index >= static_cast<int>(g_groups.size())) return L"";
    const Group& g = g_groups[index];
    if (wi < 0 || wi >= g.count) return L"";
    wchar_t buf[256]{};
    int n = GetWindowTextW(g.hwnds[wi], buf, 256);
    if (n > 0) return std::wstring(buf, static_cast<size_t>(n));
    size_t slash = g.exe.find_last_of(L'\\');
    if (slash != std::wstring::npos && slash + 1 < g.exe.size()) return g.exe.substr(slash + 1);
    return g.key;
}

// A-05 overflow island: short readable label per group (exe basename, else AUMID tail,
// else the first window title / key fallback).
static size_t gl_find_last_of_pair(const std::wstring& s, wchar_t a, wchar_t b) {
    for (size_t i = s.size(); i > 0; --i) {
        wchar_t c = s[i - 1];
        if (c == a || c == b) return i - 1;
    }
    return std::wstring::npos;
}

static size_t gl_find_char(const std::wstring& s, wchar_t ch) {
    for (size_t i = 0; i < s.size(); ++i) {
        if (s[i] == ch) return i;
    }
    return std::wstring::npos;
}

std::wstring group_label(int index) {
    if (index < 0 || index >= static_cast<int>(g_groups.size())) return L"";
    const Group& g = g_groups[index];
    if (!g.exe.empty()) {
        size_t slash = gl_find_last_of_pair(g.exe, L'\\', L'/');
        std::wstring base = slash == std::wstring::npos ? g.exe : g.exe.substr(slash + 1);
        size_t dot = gl_find_last_of_pair(base, L'.', L'.');
        if (dot != std::wstring::npos && dot > 0) base = base.substr(0, dot);
        if (!base.empty()) return base;
    }
    if (!g.aumid.empty()) {
        std::wstring a = g.aumid;
        size_t bang = gl_find_char(a, L'!');
        if (bang != std::wstring::npos && bang > 0) return a.substr(0, bang);
        size_t us = gl_find_char(a, L'_');
        if (us != std::wstring::npos && us > 0) return a.substr(0, us);
        size_t dot = gl_find_last_of_pair(a, L'.', L'.');
        if (dot != std::wstring::npos && dot + 1 < a.size()) return a.substr(dot + 1);
        return a;
    }
    std::wstring t = window_title(index, 0);
    if (!t.empty()) return t;
    return g.key;
}

// ---- F-04 accent sources: DWM accent, screen eyedropper, hex input dialog ----
int win_accent_color() {
    DWORD col = 0;
    BOOL opaque = FALSE;
    if (SUCCEEDED(DwmGetColorizationColor(&col, &opaque))) return static_cast<int>(col & 0xFFFFFFu);
    return -1;
}

bool g_pick_clicked = false;
POINT g_pick_pt{};

LRESULT CALLBACK pick_wnd_proc(HWND hw, UINT msg, WPARAM wp, LPARAM lp) {
    if (msg == WM_LBUTTONDOWN) {
        g_pick_clicked = true;
        g_pick_pt.x = static_cast<int>(static_cast<short>(LOWORD(lp)));
        g_pick_pt.y = static_cast<int>(static_cast<short>(HIWORD(lp)));
        DestroyWindow(hw);
        return 0;
    }
    if (msg == WM_RBUTTONDOWN) {
        g_pick_clicked = false;
        DestroyWindow(hw);
        return 0;
    }
    if (msg == WM_PAINT) {
        PAINTSTRUCT ps{};
        HDC dc = BeginPaint(hw, &ps);
        HBRUSH b = CreateSolidBrush(RGB(0, 0, 0));
        FillRect(dc, &ps.rcPaint, b);
        DeleteObject(b);
        EndPaint(hw, &ps);
        return 0;
    }
    if (msg == WM_SETCURSOR) {
        SetCursor(LoadCursorW(nullptr, MAKEINTRESOURCEW(32515)));
        return TRUE;
    }
    return DefWindowProcW(hw, msg, wp, lp);
}

// F-04: full-screen eyedropper. The desktop is captured once up front (so the dimming
// overlay never shows up in the sample), then a click returns the pixel under the cursor.
int pick_screen_color() {
    const int vx = GetSystemMetrics(SM_XVIRTUALSCREEN);
    const int vy = GetSystemMetrics(SM_YVIRTUALSCREEN);
    const int vw = GetSystemMetrics(SM_CXVIRTUALSCREEN);
    const int vh = GetSystemMetrics(SM_CYVIRTUALSCREEN);
    if (vw <= 0 || vh <= 0) return -1;
    HDC screen = GetDC(nullptr);
    if (!screen) return -1;
    BITMAPINFO bi{};
    bi.bmiHeader.biSize = sizeof(BITMAPINFOHEADER);
    bi.bmiHeader.biWidth = vw;
    bi.bmiHeader.biHeight = -vh;
    bi.bmiHeader.biPlanes = 1;
    bi.bmiHeader.biBitCount = 32;
    bi.bmiHeader.biCompression = BI_RGB;
    void* bits = nullptr;
    HBITMAP bmp = CreateDIBSection(screen, &bi, DIB_RGB_COLORS, &bits, nullptr, 0);
    if (!bmp || !bits) {
        ReleaseDC(nullptr, screen);
        if (bmp) DeleteObject(bmp);
        return -1;
    }
    HDC mem = CreateCompatibleDC(screen);
    HGDIOBJ old = SelectObject(mem, bmp);
    BitBlt(mem, 0, 0, vw, vh, screen, vx, vy, SRCCOPY);
    GdiFlush();
    SelectObject(mem, old);
    DeleteDC(mem);
    ReleaseDC(nullptr, screen);

    static bool reg = false;
    if (!reg) {
        WNDCLASSW wc{};
        wc.lpfnWndProc = pick_wnd_proc;
        wc.hInstance = GetModuleHandleW(nullptr);
        wc.hCursor = LoadCursorW(nullptr, MAKEINTRESOURCEW(32515));
        wc.lpszClassName = L"TidebarPickWnd";
        RegisterClassW(&wc);
        reg = true;
    }
    g_pick_clicked = false;
    g_pick_pt.x = 0;
    g_pick_pt.y = 0;
    HWND hw = CreateWindowExW(WS_EX_TOPMOST | WS_EX_LAYERED | WS_EX_TOOLWINDOW, L"TidebarPickWnd", L"Tidebar 屏幕取色",
                              WS_POPUP, vx, vy, vw, vh, nullptr, nullptr, GetModuleHandleW(nullptr), nullptr);
    if (!hw) {
        DeleteObject(bmp);
        return -1;
    }
    SetLayeredWindowAttributes(hw, 0, 70, LWA_ALPHA);
    ShowWindow(hw, SW_SHOW);
    SetForegroundWindow(hw);
    SetCursor(LoadCursorW(nullptr, MAKEINTRESOURCEW(32515)));
    // Swallow the mouse press that selected the menu item before watching for a new click.
    GetAsyncKeyState(VK_LBUTTON);
    int result = -1;
    while (IsWindow(hw)) {
        MSG m;
        while (PeekMessageW(&m, nullptr, 0, 0, PM_REMOVE)) {
            TranslateMessage(&m);
            DispatchMessageW(&m);
        }
        if (!IsWindow(hw)) break;
        if (GetAsyncKeyState(VK_ESCAPE) & 0x8000) {
            g_pick_clicked = false;
            DestroyWindow(hw);
            break;
        }
        if (GetAsyncKeyState(VK_LBUTTON) & 1) {
            POINT cp{};
            GetCursorPos(&cp);
            g_pick_pt.x = cp.x - vx;
            g_pick_pt.y = cp.y - vy;
            g_pick_clicked = true;
            DestroyWindow(hw);
            break;
        }
        Sleep(5);
    }
    if (IsWindow(hw)) DestroyWindow(hw);
    if (g_pick_clicked && g_pick_pt.x >= 0 && g_pick_pt.y >= 0 && g_pick_pt.x < vw && g_pick_pt.y < vh) {
        const unsigned char* px = static_cast<const unsigned char*>(bits) + (static_cast<size_t>(g_pick_pt.y) * vw + g_pick_pt.x) * 4;
        result = (static_cast<int>(px[2]) << 16) | (static_cast<int>(px[1]) << 8) | static_cast<int>(px[0]);
    }
    DeleteObject(bmp);
    return result;
}

int g_hex_result = -1;
HWND g_hex_wnd = nullptr;
HWND g_hex_edit = nullptr;

int parse_hex_w(const wchar_t* s) {
    while (*s == L' ' || *s == L'\t') ++s;
    if (*s == L'#') ++s;
    wchar_t buf[8]{};
    int n = 0;
    while (s[n] && n < 7) {
        buf[n] = s[n];
        ++n;
    }
    while (n > 0 && (buf[n - 1] == L' ' || buf[n - 1] == L'\t' || buf[n - 1] == L'\r' || buf[n - 1] == L'\n')) --n;
    auto digit = [](wchar_t c) -> int {
        if (c >= L'0' && c <= L'9') return c - L'0';
        if (c >= L'a' && c <= L'f') return c - L'a' + 10;
        if (c >= L'A' && c <= L'F') return c - L'A' + 10;
        return -1;
    };
    if (n == 3) {
        int a = digit(buf[0]), b = digit(buf[1]), c = digit(buf[2]);
        if (a < 0 || b < 0 || c < 0) return -1;
        return a * 0x110000 + b * 0x1100 + c * 0x11;
    }
    if (n != 6) return -1;
    int v = 0;
    for (int i = 0; i < 6; ++i) {
        int d = digit(buf[i]);
        if (d < 0) return -1;
        v = v * 16 + d;
    }
    return v;
}

LRESULT CALLBACK hex_wnd_proc(HWND hw, UINT msg, WPARAM wp, LPARAM lp) {
    if (msg == WM_COMMAND) {
        int id = LOWORD(wp);
        if (id == IDOK) {
            wchar_t buf[64]{};
            if (g_hex_edit) GetWindowTextW(g_hex_edit, buf, 63);
            int v = parse_hex_w(buf);
            if (v >= 0) {
                g_hex_result = v;
                DestroyWindow(hw);
            } else {
                MessageBoxW(hw, L"请输入 6 位十六进制颜色值，例如 #FF00AA。", L"Tidebar", MB_OK | MB_ICONINFORMATION);
                if (g_hex_edit) {
                    SetFocus(g_hex_edit);
                    SendMessageW(g_hex_edit, EM_SETSEL, 0, -1);
                }
            }
            return 0;
        }
        if (id == IDCANCEL) {
            g_hex_result = -1;
            DestroyWindow(hw);
            return 0;
        }
        return 0;
    }
    if (msg == WM_CLOSE) {
        g_hex_result = -1;
        DestroyWindow(hw);
        return 0;
    }
    if (msg == WM_DESTROY) {
        g_hex_wnd = nullptr;
        g_hex_edit = nullptr;
        return 0;
    }
    return DefWindowProcW(hw, msg, wp, lp);
}

// F-04: small modal hex input dialog for a custom accent colour.
int prompt_hex_color(int initial) {
    static bool reg = false;
    if (!reg) {
        WNDCLASSW wc{};
        wc.lpfnWndProc = hex_wnd_proc;
        wc.hInstance = GetModuleHandleW(nullptr);
        wc.hCursor = LoadCursorW(nullptr, MAKEINTRESOURCEW(32512));
        wc.hbrBackground = reinterpret_cast<HBRUSH>(COLOR_BTNFACE + 1);
        wc.lpszClassName = L"TidebarHexWnd";
        RegisterClassW(&wc);
        reg = true;
    }
    const int W = 356, H = 168;
    const int x = (GetSystemMetrics(SM_CXSCREEN) - W) / 2;
    const int y = (GetSystemMetrics(SM_CYSCREEN) - H) / 3;
    g_hex_result = -1;
    HWND hw = CreateWindowExW(WS_EX_TOPMOST | WS_EX_DLGMODALFRAME, L"TidebarHexWnd", L"Tidebar · 自定义强调色",
                              WS_POPUP | WS_CAPTION | WS_SYSMENU, x, y, W, H, nullptr, nullptr, GetModuleHandleW(nullptr), nullptr);
    if (!hw) return -1;
    g_hex_wnd = hw;
    HINSTANCE inst = GetModuleHandleW(nullptr);
    HWND lbl = CreateWindowExW(0, L"STATIC", L"输入颜色值（#RRGGBB，例如 #FF00AA）", WS_CHILD | WS_VISIBLE, 16, 12, W - 32, 20, hw, nullptr, inst, nullptr);
    wchar_t init[32]{};
    swprintf(init, 32, L"#%06X", static_cast<unsigned>(initial & 0xFFFFFF));
    g_hex_edit = CreateWindowExW(WS_EX_CLIENTEDGE, L"EDIT", init, WS_CHILD | WS_VISIBLE | WS_TABSTOP | ES_CENTER | ES_AUTOHSCROLL,
                                 16, 40, W - 32, 24, hw, reinterpret_cast<HMENU>(static_cast<INT_PTR>(1001)), inst, nullptr);
    HWND okb = CreateWindowExW(0, L"BUTTON", L"确定", WS_CHILD | WS_VISIBLE | WS_TABSTOP | BS_DEFPUSHBUTTON,
                               W - 32 - 140, 84, 66, 26, hw, reinterpret_cast<HMENU>(static_cast<INT_PTR>(IDOK)), inst, nullptr);
    HWND cab = CreateWindowExW(0, L"BUTTON", L"取消", WS_CHILD | WS_VISIBLE | WS_TABSTOP,
                               W - 32 - 66, 84, 66, 26, hw, reinterpret_cast<HMENU>(static_cast<INT_PTR>(IDCANCEL)), inst, nullptr);
    HFONT font = static_cast<HFONT>(GetStockObject(DEFAULT_GUI_FONT));
    for (HWND c : {lbl, g_hex_edit, okb, cab}) {
        if (c) SendMessageW(c, WM_SETFONT, reinterpret_cast<WPARAM>(font), TRUE);
    }
    if (g_hex_edit) {
        SendMessageW(g_hex_edit, EM_LIMITTEXT, 15, 0);
        SendMessageW(g_hex_edit, EM_SETSEL, 0, -1);
    }
    ShowWindow(hw, SW_SHOW);
    SetForegroundWindow(hw);
    if (g_hex_edit) SetFocus(g_hex_edit);
    // Poll instead of blocking GetMessageW: the dialog lives on the main UI thread, and a
    // PostQuitMessage-based exit would leave WM_QUIT in the queue and make the app's own main
    // loop terminate right after a custom colour is applied.
    MSG m;
    while (IsWindow(hw)) {
        while (PeekMessageW(&m, nullptr, 0, 0, PM_REMOVE)) {
            if (m.message == WM_QUIT) continue;
            if (!IsDialogMessageW(hw, &m)) {
                TranslateMessage(&m);
                DispatchMessageW(&m);
            }
        }
        Sleep(4);
    }
    if (IsWindow(hw)) DestroyWindow(hw);
    return g_hex_result;
}


// ---- Alt+Tab switcher window list (B-04 / D-01 / X-07) ----
// Enumerated in EnumWindows (z-order) order; index 0 is the top-most/foreground window,
// index 1 is the "previous" window selected when the switcher opens.
struct SwWindow {
    HWND hwnd = nullptr;
    std::wstring title;
    HICON icon = nullptr;
    bool iconOwned = false;
};
std::vector<SwWindow> g_sw;

void sw_clear() {
    for (auto& w : g_sw) {
        if (w.iconOwned && w.icon) DestroyIcon(w.icon);
    }
    g_sw.clear();
}

bool sw_candidate(HWND hwnd) {
    if (!hwnd || !IsWindow(hwnd) || hwnd == tbhost::hwnd()) return false;
    DWORD pid = 0;
    GetWindowThreadProcessId(hwnd, &pid);
    if (pid == GetCurrentProcessId()) return false;
    wchar_t cls[128]{};
    GetClassNameW(hwnd, cls, 128);
    static const std::wstring only_class = [] {
        wchar_t b[128]{};
        DWORD n = GetEnvironmentVariableW(L"TIDEBAR_TEST_CLASS", b, 128);
        return (n > 0 && n < 128) ? std::wstring(b, n) : std::wstring();
    }();
    if (!only_class.empty() && only_class != cls) return false;
    if (wcscmp(cls, L"Shell_TrayWnd") == 0 || wcscmp(cls, L"Shell_SecondaryTrayWnd") == 0 ||
        wcscmp(cls, L"Progman") == 0 || wcscmp(cls, L"WorkerW") == 0 ||
        wcsncmp(cls, L"Xaml_", 5) == 0) {
        return false;
    }
    if (!IsWindowVisible(hwnd) || is_cloaked(hwnd)) return false;
    if ((GetWindowLongPtrW(hwnd, GWL_EXSTYLE) & WS_EX_TOOLWINDOW) != 0) return false;
    if (GetWindow(hwnd, GW_OWNER) != nullptr) return false;
    if (GetWindowTextLengthW(hwnd) <= 0) return false;
    return true;
}

BOOL CALLBACK sw_enum_proc(HWND hwnd, LPARAM) {
    if (g_sw.size() >= 16) return FALSE;
    if (!sw_candidate(hwnd)) return TRUE;
    wchar_t buf[512]{};
    int n = GetWindowTextW(hwnd, buf, 511);
    if (n <= 0) return TRUE;
    SwWindow w;
    w.hwnd = hwnd;
    w.title.assign(buf, static_cast<size_t>(n));
    g_sw.push_back(w);
    return TRUE;
}

int sw_scan() {
    sw_clear();
    EnumWindows(sw_enum_proc, 0);
    return static_cast<int>(g_sw.size());
}

uint64_t sw_hwnd(int i) {
    if (i < 0 || i >= static_cast<int>(g_sw.size())) return 0;
    return static_cast<uint64_t>(reinterpret_cast<uintptr_t>(g_sw[static_cast<size_t>(i)].hwnd));
}

int sw_title_text(int i, uint8_t* out, size_t cap) {
    if (!out || cap == 0 || i < 0 || i >= static_cast<int>(g_sw.size())) return 0;
    const std::wstring& t = g_sw[static_cast<size_t>(i)].title;
    if (t.empty()) return 0;
    int need = WideCharToMultiByte(CP_UTF8, 0, t.c_str(), static_cast<int>(t.size()), nullptr, 0, nullptr, nullptr);
    if (need <= 0) return 0;
    int room = static_cast<int>(cap > 4096 ? 4096 : cap);
    if (need > room) need = room;
    int got = WideCharToMultiByte(CP_UTF8, 0, t.c_str(), static_cast<int>(t.size()), reinterpret_cast<char*>(out), need, nullptr, nullptr);
    return got > 0 ? got : 0;
}

HICON sw_icon(int i) {
    if (i < 0 || i >= static_cast<int>(g_sw.size())) return nullptr;
    SwWindow& w = g_sw[static_cast<size_t>(i)];
    if (!w.icon) {
        bool owned = false;
        std::wstring exe = query_exe_path(w.hwnd);
        w.icon = extract_hicon(w.hwnd, exe, owned);
        w.iconOwned = owned;
    }
    return w.icon;
}

int sw_activate(int i) {
    if (i < 0 || i >= static_cast<int>(g_sw.size())) return 0;
    HWND h = g_sw[static_cast<size_t>(i)].hwnd;
    if (!h || !IsWindow(h)) return 0;
    bring_to_front(h);
    ++g_epoch;
    return 1;
}

int sw_close(int i) {
    if (i < 0 || i >= static_cast<int>(g_sw.size())) return 0;
    HWND h = g_sw[static_cast<size_t>(i)].hwnd;
    if (!h || !IsWindow(h)) return 0;
    PostMessageW(h, WM_SYSCOMMAND, SC_CLOSE, 0);
    return 1;
}

int sw_remove(int i) {
    if (i < 0 || i >= static_cast<int>(g_sw.size())) return static_cast<int>(g_sw.size());
    SwWindow& w = g_sw[static_cast<size_t>(i)];
    if (w.iconOwned && w.icon) DestroyIcon(w.icon);
    g_sw.erase(g_sw.begin() + static_cast<std::ptrdiff_t>(i));
    ++g_epoch;
    return static_cast<int>(g_sw.size());
}

// X-07 / D-01: remember the window that owned focus before the switcher opened. Esc cancel
// calls sw_restore_foreground() to hand focus back (never on commit: commit activates the target).
HWND g_sw_prev_fg = nullptr;

void sw_record_foreground() {
    HWND fg = GetForegroundWindow();
    if (fg && IsWindow(fg) && fg != tbhost::hwnd()) g_sw_prev_fg = fg;
}

int sw_restore_foreground() {
    HWND h = g_sw_prev_fg;
    g_sw_prev_fg = nullptr;
    if (!h || !IsWindow(h)) return 0;
    bring_to_front(h);
    ++g_epoch;
    return 1;
}

} // namespace tbenum

int tb_enum_middle_click(int index) {
    return tbenum::middle_click(index);
}

int tb_enum_arrange(int index, int mode) { return tbenum::arrange(index, mode); }
