// PRD-ID: A-04, A-06, A-09
#include "native.h"

#include <objbase.h>
#include <shlobj.h>
#include <shellapi.h>
#include <propsys.h>
#include <propkey.h>
#include <dwmapi.h>

#include <algorithm>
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
    bool pinned = false;
};

std::vector<Group> g_groups;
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

HICON extract_hicon(HWND hwnd, bool& out_owned) {
    out_owned = false;
    if (!hwnd) return nullptr;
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

    std::wstring exe = query_exe_path(hwnd);
    if (!exe.empty()) {
        SHFILEINFOW sfi{};
        if (SHGetFileInfoW(exe.c_str(), 0, &sfi, sizeof(sfi), SHGFI_ICON | SHGFI_LARGEICON)) {
            out_owned = true; // SHGFI_ICON creates a new icon the caller must DestroyIcon
            return sfi.hIcon;
        }
    }
    return nullptr;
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

} // namespace

namespace tbenum {

int refresh() {
    std::vector<HWND> hwndsRaw;
    hwndsRaw.reserve(64);
    EnumWindows(collect_hwnd_proc, reinterpret_cast<LPARAM>(&hwndsRaw));

    std::vector<Group> found;
    found.reserve(32);
    for (HWND hwnd : hwndsRaw) {
        std::wstring exe, aumid;
        std::wstring key = group_key_for(hwnd, exe, aumid);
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

    // Preserve existing slot order first, then append newly seen groups (stable taskbar slots).
    std::vector<Group> next;
    next.reserve(TB_MAX_GROUPS);
    for (size_t pi = 0; pi < g_groups.size() && static_cast<int>(next.size()) < TB_MAX_GROUPS; ++pi) {
        for (auto& f : found) {
            if (!f.key.empty() && f.key == g_groups[pi].key) {
                f.pinned = g_groups[pi].pinned;
                next.push_back(f);
                f.key.clear();
                break;
            }
        }
    }
    for (auto& f : found) {
        if (!f.key.empty() && static_cast<int>(next.size()) < TB_MAX_GROUPS) {
            f.pinned = false;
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
        g.flags = 1 | (anyFg ? 2 : 0) | (allMin ? 4 : 0);

        bool reused = false;
        for (auto& prev : g_groups) {
            if (prev.hIcon && prev.key == g.key) {
                g.hIcon = prev.hIcon;
                g.iconOwned = prev.iconOwned;
                prev.hIcon = nullptr;
                prev.iconOwned = false;
                reused = true;
                break;
            }
        }
        if (!reused) {
            bool owned = false;
            g.hIcon = extract_hicon(g.count > 0 ? g.hwnds[0] : nullptr, owned);
            g.iconOwned = owned;
        }
    }

    bool changed = (next.size() != g_groups.size());
    if (!changed) {
        for (size_t i = 0; i < next.size(); ++i) {
            if (next[i].key != g_groups[i].key || next[i].flags != g_groups[i].flags) {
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
    if (g.count == 0) return 0;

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
        // Shell properties dialog for the app executable (X-01 "属性").
        if (g.exe.empty()) return 0;
        SHELLEXECUTEINFOW sei{};
        sei.cbSize = sizeof(sei);
        sei.fMask = SEE_MASK_INVOKEIDLIST;
        sei.lpVerb = L"properties";
        sei.lpFile = g.exe.c_str();
        sei.nShow = SW_SHOW;
        return ShellExecuteExW(&sei) ? 1 : 0;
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
    uint32_t h = 2166136261u;
    for (wchar_t c : g_groups[index].key) {
        h ^= static_cast<uint32_t>(c & 0xFF);
        h *= 16777619u;
        h ^= static_cast<uint32_t>((c >> 8) & 0xFF);
        h *= 16777619u;
    }
    return static_cast<int>(h);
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

void cleanup() {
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

} // namespace tbenum

int tb_enum_middle_click(int index) {
    return tbenum::middle_click(index);
}
