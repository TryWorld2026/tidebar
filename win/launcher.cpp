// PRD-ID: B-01, B-02
// Native side of the Start Menu / search backend:
//   * Start Menu app index: scans user + common Start Menu "Programs" folders for .lnk
//     shortcuts, resolves targets through IShellLinkW, caches the list and launches entries.
//   * Arbitrary target opener (paths, URLs, ms-settings: deep links) via ShellExecuteW.
//   * Bounded recursive file search under the user's shell folders (Desktop / Documents /
//     Downloads) returning UTF-8 "name\tfullpath\n" lines.
// All strings cross the ABI as UTF-8; output buffers are (uint8_t* out, size_t cap) and
// return the byte count written, or -1 on failure.
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include "native.h"

#include <objbase.h>
#include <shellapi.h>
#include <shlobj.h>
#include <shobjidl.h>
#include <commctrl.h>
#include <commoncontrols.h>

#include <algorithm>
#include <cstring>
#include <string>
#include <unordered_set>
#include <vector>

namespace {

// Shell GUIDs mirrored locally so this translation unit needs no uuid import library.
const CLSID kClsidShellLink = {0x00021401, 0x0000, 0x0000, {0xc0, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x46}};
const IID kIidShellLinkW = {0x000214f9, 0x0000, 0x0000, {0xc0, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x46}};

const KNOWNFOLDERID kFolderPrograms = {0xa77f5d77, 0x2e2b, 0x44c3, {0xa6, 0xa2, 0xab, 0xa6, 0x01, 0x05, 0x4a, 0x51}};
const KNOWNFOLDERID kFolderCommonPrograms = {0x0139d44e, 0x6afe, 0x49f2, {0x86, 0x90, 0x3d, 0xaf, 0xca, 0xe6, 0xff, 0xb8}};
const KNOWNFOLDERID kFolderProfile = {0x5e6c858f, 0x0e22, 0x4760, {0x9a, 0xfe, 0xea, 0x33, 0x17, 0xb6, 0x71, 0x73}};
const KNOWNFOLDERID kFolderDesktop = {0xb4bfcc3a, 0xdb2c, 0x424c, {0xb0, 0x29, 0x7f, 0xe9, 0x9a, 0x87, 0xc6, 0x41}};
const KNOWNFOLDERID kFolderDocuments = {0xfdd39ad0, 0x238f, 0x46af, {0xad, 0xb4, 0x6c, 0x85, 0x48, 0x03, 0x69, 0xc7}};
const KNOWNFOLDERID kFolderDownloads = {0x374de290, 0x123f, 0x4565, {0x91, 0x64, 0x39, 0xc4, 0x92, 0x5e, 0x46, 0x7b}};

struct AppEntry {
    std::wstring name;  // display name (shortcut file stem)
    std::wstring exe;   // resolved target path; falls back to the .lnk path
    std::wstring lnk;   // full .lnk path
    std::wstring desc;  // shortcut description (kept for subtitles)
};

std::vector<AppEntry> g_apps;

// Start-menu icons (B-01): lazily extracted HICON per g_apps entry. `tried` records a
// failed extraction too, so a missing icon never re-runs the shell lookup on every frame.
struct AppIconSlot {
    HICON hicon = nullptr;
    bool tried = false;
};
std::vector<AppIconSlot> g_appIcons;
int32_t g_appGen = 0;

void clear_app_icons() {
    for (AppIconSlot& s : g_appIcons) {
        if (s.hicon) DestroyIcon(s.hicon);
        s.hicon = nullptr;
        s.tried = false;
    }
    g_appIcons.clear();
}

template <class T>
struct Com {
    T* p = nullptr;
    ~Com() {
        if (p) p->Release();
    }
    T** put() { return &p; }
    explicit operator bool() const { return p != nullptr; }
};

struct CoGuard {
    bool uninit = false;
    CoGuard() {
        HRESULT hr = CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED | COINIT_DISABLE_OLE1DDE);
        uninit = (hr == S_OK || hr == S_FALSE);
    }
    ~CoGuard() {
        if (uninit) CoUninitialize();
    }
    CoGuard(const CoGuard&) = delete;
    CoGuard& operator=(const CoGuard&) = delete;
};

bool ends_with_ci(const std::wstring& s, const wchar_t* suffix) {
    const size_t n = std::wcslen(suffix);
    if (s.size() < n) return false;
    return _wcsicmp(s.c_str() + (s.size() - n), suffix) == 0;
}

std::wstring ascii_lower(const std::wstring& s) {
    std::wstring r = s;
    for (wchar_t& c : r) {
        if (c >= L'A' && c <= L'Z') c = static_cast<wchar_t>(c - L'A' + L'a');
    }
    return r;
}

std::string to_utf8(const std::wstring& w) {
    if (w.empty()) return std::string();
    const int n = WideCharToMultiByte(CP_UTF8, 0, w.data(), static_cast<int>(w.size()), nullptr, 0, nullptr, nullptr);
    if (n <= 0) return std::string();
    std::string s(static_cast<size_t>(n), '\0');
    WideCharToMultiByte(CP_UTF8, 0, w.data(), static_cast<int>(w.size()), s.data(), n, nullptr, nullptr);
    return s;
}

std::wstring from_utf8(const uint8_t* data, size_t len) {
    if (!data || len == 0) return std::wstring();
    const int n = MultiByteToWideChar(CP_UTF8, 0, reinterpret_cast<const char*>(data), static_cast<int>(len), nullptr, 0);
    if (n <= 0) return std::wstring();
    std::wstring w(static_cast<size_t>(n), L'\0');
    MultiByteToWideChar(CP_UTF8, 0, reinterpret_cast<const char*>(data), static_cast<int>(len), w.data(), n);
    return w;
}

int32_t write_raw(const std::string& s, uint8_t* out, uint64_t cap) {
    if (!out) return -1;
    if (cap < static_cast<uint64_t>(s.size())) return -1;
    if (!s.empty()) std::memcpy(out, s.data(), s.size());
    return static_cast<int32_t>(s.size());
}

int32_t write_wide(const std::wstring& w, uint8_t* out, uint64_t cap) {
    return write_raw(to_utf8(w), out, cap);
}

std::wstring known_folder(REFKNOWNFOLDERID id) {
    PWSTR p = nullptr;
    if (FAILED(SHGetKnownFolderPath(id, 0, nullptr, &p)) || !p) return std::wstring();
    std::wstring r(p);
    CoTaskMemFree(p);
    return r;
}

// ---- Start Menu scanning ----

void collect_lnks(const std::wstring& dir, int depth, std::vector<std::wstring>& out, int& budget) {
    if (depth > 4 || budget <= 0) return;
    std::wstring pattern = dir + L"\\*";
    WIN32_FIND_DATAW fd{};
    HANDLE h = FindFirstFileExW(pattern.c_str(), FindExInfoBasic, &fd, FindExSearchNameMatch, nullptr, FIND_FIRST_EX_LARGE_FETCH);
    if (h == INVALID_HANDLE_VALUE) return;
    do {
        if (std::wcscmp(fd.cFileName, L".") == 0 || std::wcscmp(fd.cFileName, L"..") == 0) continue;
        if (fd.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT) continue;
        const std::wstring full = dir + L"\\" + fd.cFileName;
        if (fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) {
            collect_lnks(full, depth + 1, out, budget);
        } else if (ends_with_ci(fd.cFileName, L".lnk")) {
            if (budget-- <= 0) break;
            out.push_back(full);
        }
        if (budget <= 0) break;
    } while (FindNextFileW(h, &fd));
    FindClose(h);
}

AppEntry resolve_lnk(const std::wstring& lnk) {
    AppEntry e;
    e.lnk = lnk;
    e.exe = lnk;
    const size_t slash = lnk.find_last_of(L"\\/");
    std::wstring file = (slash == std::wstring::npos) ? lnk : lnk.substr(slash + 1);
    if (ends_with_ci(file, L".lnk")) file.resize(file.size() - 4);
    e.name = file;

    Com<IShellLinkW> sl;
    if (FAILED(CoCreateInstance(kClsidShellLink, nullptr, CLSCTX_INPROC_SERVER, kIidShellLinkW,
                                reinterpret_cast<void**>(sl.put()))) || !sl) {
        return e;
    }
    Com<IPersistFile> pf;
    if (SUCCEEDED(sl.p->QueryInterface(IID_PPV_ARGS(pf.put()))) && pf) {
        if (SUCCEEDED(pf.p->Load(lnk.c_str(), STGM_READ))) {
            wchar_t target[1024] = {};
            WIN32_FIND_DATAW wfd{};
            bool have = false;
            if (SUCCEEDED(sl.p->GetPath(target, 1024, &wfd, 0)) && target[0]) {
                have = true;
            } else {
                target[0] = L'\0';
                if (SUCCEEDED(sl.p->GetPath(target, 1024, &wfd, SLGP_RAWPATH)) && target[0]) have = true;
            }
            if (have) {
                std::wstring resolved = target;
                if (resolved.find(L'%') != std::wstring::npos) {
                    wchar_t expanded[1024] = {};
                    DWORD n = ExpandEnvironmentStringsW(resolved.c_str(), expanded, 1024);
                    if (n > 0 && n <= 1024 && expanded[0]) resolved = expanded;
                }
                e.exe = resolved;
            }
            wchar_t desc[512] = {};
            if (SUCCEEDED(sl.p->GetDescription(desc, 512)) && desc[0]) e.desc = desc;
        }
    }
    return e;
}

int32_t scan_apps() {
    g_apps.clear();
    clear_app_icons();
    ++g_appGen;
    CoGuard co;
    std::vector<std::wstring> files;
    files.reserve(256);
    int budget = 800;
    const std::wstring user = known_folder(kFolderPrograms);
    if (!user.empty()) collect_lnks(user, 0, files, budget);
    const std::wstring common = known_folder(kFolderCommonPrograms);
    if (!common.empty()) collect_lnks(common, 0, files, budget);

    std::unordered_set<std::wstring> seen;
    seen.reserve(files.size() + 16);
    std::vector<AppEntry> entries;
    entries.reserve(files.size());
    for (const std::wstring& f : files) {
        AppEntry e = resolve_lnk(f);
        if (e.name.empty()) continue;
        // User shortcuts are collected first and win duplicate display names.
        if (!seen.insert(ascii_lower(e.name)).second) continue;
        entries.push_back(std::move(e));
    }
    std::sort(entries.begin(), entries.end(), [](const AppEntry& a, const AppEntry& b) {
        const int c = _wcsicmp(a.name.c_str(), b.name.c_str());
        if (c != 0) return c < 0;
        return _wcsicmp(a.lnk.c_str(), b.lnk.c_str()) < 0;
    });
    g_apps = std::move(entries);
    g_appIcons.resize(g_apps.size());
    return static_cast<int32_t>(g_apps.size());
}

// ---- Start Menu icons ----

// Prefer the shell's 48 px EXTRALARGE image list so 26 DIP rows stay crisp at 125-175% DPI;
// fall back to the classic 32 px large icon, then ExtractIconExW. Caller owns the HICON.
HICON shell_icon_from_path(const std::wstring& path) {
    if (path.empty()) return nullptr;
    SHFILEINFOW sfi{};
    if (SHGetFileInfoW(path.c_str(), 0, &sfi, sizeof(sfi), SHGFI_SYSICONINDEX)) {
        IImageList* list = nullptr;
        if (SUCCEEDED(SHGetImageList(SHIL_EXTRALARGE, __uuidof(IImageList),
                                     reinterpret_cast<void**>(&list))) && list) {
            HICON icon = nullptr;
            const HRESULT hr = list->GetIcon(sfi.iIcon, ILD_TRANSPARENT, &icon);
            list->Release();
            if (SUCCEEDED(hr) && icon) return icon;
        }
    }
    SHFILEINFOW sfi2{};
    if (SHGetFileInfoW(path.c_str(), 0, &sfi2, sizeof(sfi2), SHGFI_ICON | SHGFI_LARGEICON) && sfi2.hIcon) {
        return sfi2.hIcon;
    }
    HICON large = nullptr;
    if (ExtractIconExW(path.c_str(), 0, &large, nullptr, 1) > 0 && large) return large;
    return nullptr;
}

HICON extract_app_icon(const AppEntry& e) {
    // Resolved target first (real .exe icon), then the shortcut itself (advertised / UWP links
    // and shortcuts carrying an embedded icon location).
    const bool distinct_exe = !e.exe.empty() && _wcsicmp(e.exe.c_str(), e.lnk.c_str()) != 0;
    if (distinct_exe) {
        if (HICON h = shell_icon_from_path(e.exe)) return h;
    }
    if (!e.lnk.empty()) {
        if (HICON h = shell_icon_from_path(e.lnk)) return h;
    } else if (!e.exe.empty()) {
        if (HICON h = shell_icon_from_path(e.exe)) return h;
    }
    return nullptr;
}

// ---- File search ----

struct Frame {
    std::wstring dir;
    int depth;
};

bool is_skip_dir(const wchar_t* name) {
    return _wcsicmp(name, L"AppData") == 0 || _wcsicmp(name, L"node_modules") == 0 ||
           _wcsicmp(name, L".git") == 0 || _wcsicmp(name, L"$RECYCLE.BIN") == 0 ||
           _wcsicmp(name, L"System Volume Information") == 0;
}

std::wstring clean_field(const std::wstring& s) {
    std::wstring r = s;
    for (wchar_t& c : r) {
        if (c == L'\t' || c == L'\n' || c == L'\r') c = L' ';
    }
    return r;
}

constexpr int kSearchMaxDepth = 4;
constexpr int kSearchMaxVisited = 50000;

std::vector<std::wstring> search_roots(const std::wstring& dir_override, const std::wstring& home) {
    std::vector<std::wstring> roots;
    auto add = [&roots](const std::wstring& d) {
        if (d.empty()) return;
        const DWORD attr = GetFileAttributesW(d.c_str());
        if (attr == INVALID_FILE_ATTRIBUTES || !(attr & FILE_ATTRIBUTE_DIRECTORY)) return;
        for (const auto& r : roots) {
            if (_wcsicmp(r.c_str(), d.c_str()) == 0) return;
        }
        roots.push_back(d);
    };
    if (!dir_override.empty()) {
        add(dir_override);
        return roots;
    }
    add(known_folder(kFolderDesktop));
    add(known_folder(kFolderDocuments));
    add(known_folder(kFolderDownloads));
    if (roots.empty() && !home.empty()) {
        add(home + L"\\Desktop");
        add(home + L"\\Documents");
        add(home + L"\\Downloads");
        if (roots.empty()) add(home);
    }
    return roots;
}

int32_t file_search(const uint8_t* query_data, uint64_t query_len, const uint8_t* dir_data, uint64_t dir_len,
                    uint8_t* out, uint64_t cap, int32_t max_hits) {
    std::wstring query = from_utf8(query_data, static_cast<size_t>(query_len));
    // Trim ASCII whitespace from both ends; an empty query matches nothing.
    size_t qa = 0, qb = query.size();
    while (qa < qb && (query[qa] == L' ' || query[qa] == L'\t' || query[qa] == L'\r' || query[qa] == L'\n')) ++qa;
    while (qb > qa && (query[qb - 1] == L' ' || query[qb - 1] == L'\t' || query[qb - 1] == L'\r' || query[qb - 1] == L'\n')) --qb;
    if (qa >= qb) return write_raw(std::string(), out, cap);
    const std::wstring qlow = ascii_lower(query.substr(qa, qb - qa));

    if (max_hits <= 0) max_hits = 24;
    if (max_hits > 100) max_hits = 100;

    const std::wstring dir_override = from_utf8(dir_data, static_cast<size_t>(dir_len));
    const std::wstring home = known_folder(kFolderProfile);
    std::vector<Frame> stack;
    {
        std::vector<std::wstring> roots = search_roots(dir_override, home);
        for (auto it = roots.rbegin(); it != roots.rend(); ++it) stack.push_back({std::move(*it), 0});
    }

    std::string result;
    result.reserve(static_cast<size_t>(max_hits) * 96u);
    int hits = 0;
    int visited = 0;
    std::vector<std::wstring> subdirs;
    while (!stack.empty() && hits < max_hits && visited < kSearchMaxVisited) {
        Frame f = std::move(stack.back());
        stack.pop_back();
        std::wstring pattern = f.dir + L"\\*";
        WIN32_FIND_DATAW fd{};
        HANDLE h = FindFirstFileExW(pattern.c_str(), FindExInfoBasic, &fd, FindExSearchNameMatch, nullptr, FIND_FIRST_EX_LARGE_FETCH);
        if (h == INVALID_HANDLE_VALUE) continue;
        subdirs.clear();
        do {
            if (std::wcscmp(fd.cFileName, L".") == 0 || std::wcscmp(fd.cFileName, L"..") == 0) continue;
            if (++visited > kSearchMaxVisited) break;
            if (fd.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT) continue;
            const bool is_dir = (fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) != 0;
            if (is_dir) {
                if (f.depth < kSearchMaxDepth && !is_skip_dir(fd.cFileName) &&
                    !(fd.dwFileAttributes & (FILE_ATTRIBUTE_HIDDEN | FILE_ATTRIBUTE_SYSTEM))) {
                    subdirs.push_back(f.dir + L"\\" + fd.cFileName);
                }
                continue;
            }
            if (fd.dwFileAttributes & (FILE_ATTRIBUTE_HIDDEN | FILE_ATTRIBUTE_SYSTEM)) continue;
            std::wstring name = fd.cFileName;
            if (ascii_lower(name).find(qlow) == std::wstring::npos) continue;
            const std::wstring full = f.dir + L"\\" + name;
            result += to_utf8(clean_field(name));
            result += '\t';
            result += to_utf8(clean_field(full));
            result += '\n';
            if (++hits >= max_hits) break;
        } while (FindNextFileW(h, &fd));
        FindClose(h);
        if (hits >= max_hits) break;
        if (visited >= kSearchMaxVisited) break;
        for (auto it = subdirs.rbegin(); it != subdirs.rend(); ++it) {
            stack.push_back({std::move(*it), f.depth + 1});
        }
    }
    return write_raw(result, out, cap);
}

int32_t shell_open(const std::wstring& target) {
    if (target.empty()) return 0;
    const HINSTANCE r = ShellExecuteW(nullptr, L"open", target.c_str(), nullptr, nullptr, SW_SHOWNORMAL);
    return (reinterpret_cast<INT_PTR>(r) > 32) ? 1 : 0;
}

} // namespace

extern "C" {

__declspec(dllexport) int32_t tb_launch_scan() {
    try {
        return scan_apps();
    } catch (...) {
        g_apps.clear();
        clear_app_icons();
        return -1;
    }
}

__declspec(dllexport) int32_t tb_launch_count() {
    return static_cast<int32_t>(g_apps.size());
}

__declspec(dllexport) int32_t tb_launch_name(int32_t index, uint8_t* out, uint64_t cap) {
    try {
        if (index < 0 || static_cast<size_t>(index) >= g_apps.size()) return -1;
        return write_wide(g_apps[static_cast<size_t>(index)].name, out, cap);
    } catch (...) {
        return -1;
    }
}

__declspec(dllexport) int32_t tb_launch_exe(int32_t index, uint8_t* out, uint64_t cap) {
    try {
        if (index < 0 || static_cast<size_t>(index) >= g_apps.size()) return -1;
        return write_wide(g_apps[static_cast<size_t>(index)].exe, out, cap);
    } catch (...) {
        return -1;
    }
}

__declspec(dllexport) int32_t tb_launch_path(int32_t index, uint8_t* out, uint64_t cap) {
    try {
        if (index < 0 || static_cast<size_t>(index) >= g_apps.size()) return -1;
        return write_wide(g_apps[static_cast<size_t>(index)].lnk, out, cap);
    } catch (...) {
        return -1;
    }
}

// Bumped by every scan so bitmap caches in content.cpp drop stale entries.
__declspec(dllexport) int32_t tb_launch_gen() {
    return g_appGen;
}

// HICON for launcher entry `index` as an integer address (0 when unavailable). The HICON is
// cached here (lazily extracted once) and destroyed on the next scan / tb_launch_scan failure.
__declspec(dllexport) int64_t tb_l_hicon(int32_t index) {
    try {
        if (index < 0 || static_cast<size_t>(index) >= g_appIcons.size()) return 0;
        AppIconSlot& slot = g_appIcons[static_cast<size_t>(index)];
        if (!slot.tried) {
            slot.tried = true;
            CoGuard co;
            slot.hicon = extract_app_icon(g_apps[static_cast<size_t>(index)]);
        }
        return static_cast<int64_t>(reinterpret_cast<INT_PTR>(slot.hicon));
    } catch (...) {
        return 0;
    }
}

__declspec(dllexport) int32_t tb_launch_open(int32_t index) {
    try {
        if (index < 0 || static_cast<size_t>(index) >= g_apps.size()) return 0;
        const AppEntry& e = g_apps[static_cast<size_t>(index)];
        // Prefer the .lnk itself: it preserves arguments, working dir and UWP targets.
        if (!e.lnk.empty()) return shell_open(e.lnk);
        return shell_open(e.exe);
    } catch (...) {
        return 0;
    }
}

__declspec(dllexport) int32_t tb_launch_open_target(uint64_t ptr_addr, uint64_t len) {
    try {
        const std::wstring target = from_utf8(reinterpret_cast<const uint8_t*>(static_cast<uintptr_t>(ptr_addr)),
                                              static_cast<size_t>(len));
        return shell_open(target);
    } catch (...) {
        return 0;
    }
}

__declspec(dllexport) int32_t tb_open_url(uint64_t ptr_addr, uint64_t len) {
    return tb_launch_open_target(ptr_addr, len);
}

__declspec(dllexport) int32_t tb_file_search(uint64_t query_addr, uint64_t query_len, uint64_t dir_addr, uint64_t dir_len,
                                             uint8_t* out, uint64_t cap, int32_t max_hits) {
    try {
        const uint8_t* q = reinterpret_cast<const uint8_t*>(static_cast<uintptr_t>(query_addr));
        const uint8_t* d = reinterpret_cast<const uint8_t*>(static_cast<uintptr_t>(dir_addr));
        return file_search(q, query_len, d, dir_len, out, cap, max_hits);
    } catch (...) {
        return -1;
    }
}

} // extern "C"
