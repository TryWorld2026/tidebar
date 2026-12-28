// PRD-ID: A-03, X-11, A-10
// Survival-loop native helpers (plain C ABI, no C++ types across the boundary):
//   - spawn the detached `--guard` watchdog process, find/kill processes by image name
//   - detect Explorer restarts via the broadcast `TaskbarCreated` message
//   - per-user autostart (HKCU Run) and uninstall registration (HKCU Uninstall)
//   - explicit, confirmation-gated explorer restart
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00
#endif
#include "native.h"

#include <tlhelp32.h>
#include <shellapi.h>
#include <ctime>
#include <string>

namespace {

bool utf8_to_wide(const uint8_t* data, size_t len, std::wstring& out) {
    if (!data || len == 0) return false;
    int n = MultiByteToWideChar(CP_UTF8, 0, reinterpret_cast<const char*>(data), static_cast<int>(len), nullptr, 0);
    if (n <= 0) return false;
    out.assign(static_cast<size_t>(n), L'\0');
    return MultiByteToWideChar(CP_UTF8, 0, reinterpret_cast<const char*>(data), static_cast<int>(len),
                               out.data(), n) == n;
}

std::wstring self_exe_path() {
    std::wstring buf;
    buf.resize(1024);
    for (int i = 0; i < 8; ++i) {
        DWORD n = GetModuleFileNameW(nullptr, buf.data(), static_cast<DWORD>(buf.size()));
        if (n == 0) return std::wstring();
        if (n < buf.size()) {
            buf.resize(n);
            return buf;
        }
        buf.resize(buf.size() * 2);
    }
    return std::wstring();
}

std::wstring quote_arg(const std::wstring& arg) {
    std::wstring out;
    out.reserve(arg.size() + 2);
    out.push_back(L'"');
    size_t backslashes = 0;
    for (wchar_t c : arg) {
        if (c == L'\\') {
            backslashes++;
            continue;
        }
        if (c == L'"') {
            out.append(backslashes * 2 + 1, L'\\');
            out.push_back(L'"');
            backslashes = 0;
            continue;
        }
        if (backslashes) {
            out.append(backslashes, L'\\');
            backslashes = 0;
        }
        out.push_back(c);
    }
    if (backslashes) out.append(backslashes * 2, L'\\');
    out.push_back(L'"');
    return out;
}

// ---- TaskbarCreated listener --------------------------------------------------
// `TaskbarCreated` is broadcast with SendMessageTimeout(HWND_BROADCAST, ...). Message-only
// (HWND_MESSAGE) windows do NOT receive broadcasts, so the dedicated listener thread owns a
// hidden top-level popup window (never shown, no taskbar button) and a plain GetMessage loop.

const wchar_t* const kNotifyClass = L"TidebarSurvivalNotify";

UINT g_taskbar_msg = 0;
HANDLE g_tb_ready = nullptr;
HANDLE g_tb_thread = nullptr;
DWORD g_tb_tid = 0;
LONG g_tb_started = 0;
volatile LONG g_taskbar_pending = 0;

LRESULT CALLBACK notify_proc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
    if (g_taskbar_msg != 0 && msg == g_taskbar_msg) {
        InterlockedExchange(&g_taskbar_pending, 1);
        return 0;
    }
    if (msg == WM_DESTROY) {
        PostQuitMessage(0);
        return 0;
    }
    return DefWindowProcW(hwnd, msg, wp, lp);
}

DWORD WINAPI notify_thread(LPVOID) {
    WNDCLASSEXW wc{};
    wc.cbSize = sizeof(wc);
    wc.lpfnWndProc = notify_proc;
    wc.hInstance = GetModuleHandleW(nullptr);
    wc.lpszClassName = kNotifyClass;
    RegisterClassExW(&wc); // ERROR_CLASS_ALREADY_EXISTS is fine.

    HWND hwnd = CreateWindowExW(WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE, kNotifyClass, L"", WS_POPUP,
                                0, 0, 0, 0, nullptr, nullptr, wc.hInstance, nullptr);
    if (hwnd && g_taskbar_msg != 0) {
        ChangeWindowMessageFilterEx(hwnd, g_taskbar_msg, MSGFLT_ALLOW, nullptr);
    }
    if (g_tb_ready) SetEvent(g_tb_ready);
    if (!hwnd) return 1;

    MSG m{};
    while (GetMessageW(&m, nullptr, 0, 0) > 0) {
        TranslateMessage(&m);
        DispatchMessageW(&m);
    }
    return 0;
}

void ensure_listener() {
    if (InterlockedCompareExchange(&g_tb_started, 1, 0) != 0) {
        HANDLE ready = g_tb_ready;
        if (ready) WaitForSingleObject(ready, 1000);
        return;
    }
    if (g_taskbar_msg == 0) g_taskbar_msg = RegisterWindowMessageW(L"TaskbarCreated");
    if (g_tb_ready == nullptr) g_tb_ready = CreateEventW(nullptr, TRUE, FALSE, nullptr);
    HANDLE th = CreateThread(nullptr, 0, notify_thread, nullptr, 0, &g_tb_tid);
    if (th) {
        g_tb_thread = th;
    } else {
        InterlockedExchange(&g_tb_started, 0);
    }
    if (g_tb_ready) WaitForSingleObject(g_tb_ready, 1000);
}

// ---- Process helpers ----------------------------------------------------------

bool name_matches(const wchar_t* exe_file, const std::wstring& want) {
    if (want.empty() || !exe_file) return false;
    if (lstrcmpiW(exe_file, want.c_str()) == 0) return true;
    std::wstring with_ext = want;
    if (want.find(L'.') == std::wstring::npos) with_ext += L".exe";
    return lstrcmpiW(exe_file, with_ext.c_str()) == 0;
}

int kill_processes_by_name(const wchar_t* want) {
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
    if (snap == INVALID_HANDLE_VALUE) return 0;
    int killed = 0;
    DWORD self = GetCurrentProcessId();
    PROCESSENTRY32W pe{};
    pe.dwSize = sizeof(pe);
    if (Process32FirstW(snap, &pe)) {
        do {
            if (pe.th32ProcessID == 0 || pe.th32ProcessID == self) continue;
            if (lstrcmpiW(pe.szExeFile, want) != 0) continue;
            HANDLE h = OpenProcess(PROCESS_TERMINATE | SYNCHRONIZE, FALSE, pe.th32ProcessID);
            if (!h) continue;
            if (TerminateProcess(h, 1)) {
                WaitForSingleObject(h, 1000);
                killed++;
            }
            CloseHandle(h);
        } while (Process32NextW(snap, &pe));
    }
    CloseHandle(snap);
    return killed;
}

bool spawn_detached(const std::wstring& exe, const std::wstring& cmdline) {
    std::wstring cmd = cmdline;
    STARTUPINFOW si{};
    si.cb = sizeof(si);
    si.dwFlags = STARTF_USESHOWWINDOW;
    si.wShowWindow = SW_HIDE;
    PROCESS_INFORMATION pi{};
    const DWORD flags = DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP;
    if (!CreateProcessW(exe.empty() ? nullptr : exe.c_str(), cmd.data(), nullptr, nullptr, FALSE,
                        flags, nullptr, nullptr, &si, &pi)) {
        return false;
    }
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    return true;
}

// ---- Registry helpers ---------------------------------------------------------

LONG reg_set_sz(HKEY key, const wchar_t* name, const std::wstring& value) {
    return RegSetValueExW(key, name, 0, REG_SZ, reinterpret_cast<const BYTE*>(value.c_str()),
                          static_cast<DWORD>((value.size() + 1) * sizeof(wchar_t)));
}

LONG reg_set_dw(HKEY key, const wchar_t* name, DWORD value) {
    return RegSetValueExW(key, name, 0, REG_DWORD, reinterpret_cast<const BYTE*>(&value), sizeof(value));
}

bool reg_ok(LONG rc) { return rc == ERROR_SUCCESS; }


// ---- Survival state directory, atomic writes, mock logging (X-11 / A-03) ----
// State dir: TIDEBAR_SURVIV_DIR override (tests) or %LOCALAPPDATA%\Tidebar.
std::wstring env_wide(const wchar_t* name) {
    wchar_t buf[1024];
    DWORD n = GetEnvironmentVariableW(name, buf, 1024);
    if (n == 0 || n >= 1024) return std::wstring();
    return std::wstring(buf, n);
}

bool surv_mock() {
    std::wstring v = env_wide(L"TIDEBAR_SURVIV_MOCK");
    return !v.empty() && v != L"0";
}

std::wstring surv_dir() {
    std::wstring d = env_wide(L"TIDEBAR_SURVIV_DIR");
    if (d.empty()) {
        std::wstring base = env_wide(L"LOCALAPPDATA");
        if (base.empty()) base = L".";
        d = base + L"\\Tidebar";
    }
    while (d.size() > 3 && (d.back() == L'\\' || d.back() == L'/')) d.pop_back();
    return d;
}

std::wstring surv_path(const wchar_t* name) {
    return surv_dir() + L"\\" + name;
}

void ensure_dir_tree(const std::wstring& d) {
    if (d.empty()) return;
    std::wstring cur;
    for (size_t i = 0; i < d.size(); ++i) {
        cur.push_back(d[i]);
        if (d[i] == L'\\' && cur.size() > 3) CreateDirectoryW(cur.c_str(), nullptr);
    }
    CreateDirectoryW(d.c_str(), nullptr);
}

std::string read_all_utf8(const std::wstring& path) {
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) return std::string();
    std::string out;
    char buf[4096];
    DWORD got = 0;
    while (ReadFile(h, buf, sizeof(buf), &got, nullptr) && got > 0) {
        out.append(buf, got);
        if (out.size() > 65536) break;
    }
    CloseHandle(h);
    return out;
}

// Temp file + flush + replace + size readback: callers treat 1 as "safe to hide".
bool write_atomic_utf8(const std::wstring& path, const std::string& data) {
    ensure_dir_tree(surv_dir());
    std::wstring tmp = path + L".tmp";
    HANDLE h = CreateFileW(tmp.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS,
                           FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) return false;
    DWORD written = 0;
    BOOL ok = WriteFile(h, data.data(), static_cast<DWORD>(data.size()), &written, nullptr);
    if (ok && written != data.size()) ok = FALSE;
    if (ok) ok = FlushFileBuffers(h) != 0;
    CloseHandle(h);
    if (!ok) { DeleteFileW(tmp.c_str()); return false; }
    if (!MoveFileExW(tmp.c_str(), path.c_str(), MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) {
        DeleteFileW(tmp.c_str());
        return false;
    }
    WIN32_FILE_ATTRIBUTE_DATA fad{};
    if (!GetFileAttributesExW(path.c_str(), GetFileExInfoStandard, &fad)) return false;
    return fad.nFileSizeLow == data.size();
}

void surv_log(const char* line) {
    ensure_dir_tree(surv_dir());
    std::wstring p = surv_path(L"mock.log");
    HANDLE h = CreateFileW(p.c_str(), FILE_APPEND_DATA, FILE_SHARE_READ | FILE_SHARE_WRITE, nullptr,
                           OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) return;
    DWORD written = 0;
    std::string rec = std::string(line) + "\n";
    WriteFile(h, rec.data(), static_cast<DWORD>(rec.size()), &written, nullptr);
    CloseHandle(h);
}

HWND shell_tray_main() { return FindWindowW(L"Shell_TrayWnd", nullptr); }

void shell_trays_show(int cmd) {
    HWND t = shell_tray_main();
    if (t) ShowWindow(t, cmd);
    HWND s = nullptr;
    while ((s = FindWindowExW(nullptr, s, L"Shell_SecondaryTrayWnd", nullptr)) != nullptr) {
        ShowWindow(s, cmd);
    }
}

unsigned long long ft_to_ms(const FILETIME& ft) {
    ULARGE_INTEGER u;
    u.LowPart = ft.dwLowDateTime;
    u.HighPart = ft.dwHighDateTime;
    return static_cast<unsigned long long>(u.QuadPart / 10000ULL);
}

unsigned long long now_ms_utc() {
    FILETIME ft{};
    GetSystemTimeAsFileTime(&ft);
    return ft_to_ms(ft);
}

int json_int_field(const std::string& s, const char* key) {
    std::string needle = std::string("\"") + key + "\"";
    size_t at = s.find(needle);
    if (at == std::string::npos) return 0;
    at = s.find(':', at + needle.size());
    if (at == std::string::npos) return 0;
    ++at;
    while (at < s.size() && (s[at] == ' ' || s[at] == '\t')) ++at;
    int v = 0;
    bool any = false;
    while (at < s.size() && s[at] >= '0' && s[at] <= '9') {
        v = v * 10 + (s[at] - '0');
        any = true;
        ++at;
        if (v > 2000000000) return 0;
    }
    return any ? v : 0;
}

bool pid_is_alive(int32_t pid) {
    if (pid <= 0) return false;
    if (static_cast<DWORD>(pid) == GetCurrentProcessId()) return true;
    HANDLE h = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION | SYNCHRONIZE, FALSE, static_cast<DWORD>(pid));
    if (!h) return false;
    DWORD code = 0;
    bool alive = GetExitCodeProcess(h, &code) && code == STILL_ACTIVE;
    if (alive) alive = WaitForSingleObject(h, 0) == WAIT_TIMEOUT;
    CloseHandle(h);
    return alive;
}

void delete_state_file(const wchar_t* name) {
    DeleteFileW(surv_path(name).c_str());
}
} // namespace

extern "C" {

// Spawns `<exe> --guard [extra_args]` detached. Empty exe path uses the current module.
// Returns the new process id, or 0 on failure.
__declspec(dllexport) int32_t tb_surv_spawn_guard(const uint8_t* exe, size_t exe_len,
                                                  const uint8_t* extra, size_t extra_len) {
    try {
        std::wstring exe_w;
        if (exe && exe_len > 0) {
            if (!utf8_to_wide(exe, exe_len, exe_w)) return 0;
        } else {
            exe_w = self_exe_path();
        }
        if (exe_w.empty()) return 0;

        std::wstring extra_w;
        if (extra && extra_len > 0) {
            if (!utf8_to_wide(extra, extra_len, extra_w)) return 0;
        }

        std::wstring cmd = quote_arg(exe_w) + L" --guard";
        if (!extra_w.empty()) {
            cmd += L" ";
            cmd += extra_w;
        }

        std::wstring cmd_mut = cmd;
        STARTUPINFOW si{};
        si.cb = sizeof(si);
        si.dwFlags = STARTF_USESHOWWINDOW;
        si.wShowWindow = SW_HIDE;
        PROCESS_INFORMATION pi{};
        const DWORD flags = DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP;
        if (!CreateProcessW(exe_w.c_str(), cmd_mut.data(), nullptr, nullptr, FALSE, flags, nullptr,
                            nullptr, &si, &pi)) {
            return 0;
        }
        int32_t pid = static_cast<int32_t>(pi.dwProcessId);
        CloseHandle(pi.hThread);
        CloseHandle(pi.hProcess);
        return pid;
    } catch (...) {
        return 0;
    }
}

// Finds a running process (excluding this one) whose image name matches `name` (with or
// without ".exe", case-insensitive). Returns its pid, or 0.
__declspec(dllexport) int32_t tb_surv_find_pid_by_exe(const uint8_t* name, size_t name_len) {
    try {
        std::wstring want;
        if (!utf8_to_wide(name, name_len, want) || want.empty()) return 0;
        HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
        if (snap == INVALID_HANDLE_VALUE) return 0;
        DWORD self = GetCurrentProcessId();
        int32_t found = 0;
        PROCESSENTRY32W pe{};
        pe.dwSize = sizeof(pe);
        if (Process32FirstW(snap, &pe)) {
            do {
                if (pe.th32ProcessID == 0 || pe.th32ProcessID == self) continue;
                if (name_matches(pe.szExeFile, want)) {
                    found = static_cast<int32_t>(pe.th32ProcessID);
                    break;
                }
            } while (Process32NextW(snap, &pe));
        }
        CloseHandle(snap);
        return found;
    } catch (...) {
        return 0;
    }
}

// Terminates a process by pid. Refuses invalid pids and this process. Returns 1 on success.
__declspec(dllexport) int32_t tb_surv_kill_pid(int32_t pid) {
    try {
        if (pid <= 0) return 0;
        if (static_cast<DWORD>(pid) == GetCurrentProcessId()) return 0;
        HANDLE h = OpenProcess(PROCESS_TERMINATE | SYNCHRONIZE, FALSE, static_cast<DWORD>(pid));
        if (!h) return 0;
        BOOL ok = TerminateProcess(h, 1);
        if (ok) WaitForSingleObject(h, 1000);
        CloseHandle(h);
        return ok ? 1 : 0;
    } catch (...) {
        return 0;
    }
}

// Returns 1 (once) if a `TaskbarCreated` broadcast was seen since the last call. The
// listener thread is started on first use. Returns 0 when nothing is pending.
__declspec(dllexport) int32_t tb_surv_taskbar_created_pending() {
    try {
        ensure_listener();
        return InterlockedExchange(&g_taskbar_pending, 0) ? 1 : 0;
    } catch (...) {
        return 0;
    }
}

// Clears any pending `TaskbarCreated` notification. Returns 1.
__declspec(dllexport) int32_t tb_surv_reset() {
    try {
        InterlockedExchange(&g_taskbar_pending, 0);
        return 1;
    } catch (...) {
        return 0;
    }
}

// Writes HKCU\...\Run "Tidebar" = "<exe> --minimized" (enable != 0) or removes it.
__declspec(dllexport) int32_t tb_surv_reg_autostart_enable(const uint8_t* exe, size_t exe_len,
                                                           int32_t enable) {
    try {
        std::wstring exe_w;
        if (exe && exe_len > 0) {
            if (!utf8_to_wide(exe, exe_len, exe_w)) return 0;
        }
        const wchar_t* run_key = L"Software\\Microsoft\\Windows\\CurrentVersion\\Run";
        HKEY key = nullptr;
        LONG rc = RegCreateKeyExW(HKEY_CURRENT_USER, run_key, 0, nullptr, 0,
                                  KEY_SET_VALUE | KEY_QUERY_VALUE, nullptr, &key, nullptr);
        if (rc != ERROR_SUCCESS || !key) return 0;
        int32_t ok = 0;
        if (enable != 0) {
            if (exe_w.empty()) exe_w = self_exe_path();
            if (!exe_w.empty()) {
                std::wstring cmd = quote_arg(exe_w) + L" --minimized";
                ok = reg_ok(reg_set_sz(key, L"Tidebar", cmd)) ? 1 : 0;
            }
        } else {
            rc = RegDeleteValueW(key, L"Tidebar");
            ok = (rc == ERROR_SUCCESS || rc == ERROR_FILE_NOT_FOUND) ? 1 : 0;
        }
        RegCloseKey(key);
        return ok;
    } catch (...) {
        return 0;
    }
}

// Writes or removes HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\Tidebar.
// Empty install_dir derivatives (dir of exe), exe (self), or version ("0.0.0") are filled in.
__declspec(dllexport) int32_t tb_surv_reg_uninstall_info(const uint8_t* install_dir,
                                                         size_t install_len, const uint8_t* exe,
                                                         size_t exe_len, const uint8_t* version,
                                                         size_t version_len, int32_t enable) {
    try {
        const wchar_t* sub = L"Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\Tidebar";
        if (enable == 0) {
            LONG rc = RegDeleteTreeW(HKEY_CURRENT_USER, sub);
            if (rc == ERROR_FILE_NOT_FOUND || rc == ERROR_PATH_NOT_FOUND) return 1;
            if (rc == ERROR_SUCCESS) return 1;
            // Empty key without children can still be removed with RegDeleteKeyW.
            rc = RegDeleteKeyW(HKEY_CURRENT_USER, sub);
            return (rc == ERROR_SUCCESS || rc == ERROR_FILE_NOT_FOUND || rc == ERROR_PATH_NOT_FOUND)
                       ? 1
                       : 0;
        }

        std::wstring dir_w;
        std::wstring exe_w;
        std::wstring ver_w;
        if (install_dir && install_len > 0 && !utf8_to_wide(install_dir, install_len, dir_w)) return 0;
        if (exe && exe_len > 0 && !utf8_to_wide(exe, exe_len, exe_w)) return 0;
        if (version && version_len > 0 && !utf8_to_wide(version, version_len, ver_w)) return 0;

        if (exe_w.empty()) exe_w = self_exe_path();
        if (exe_w.empty()) return 0;
        if (dir_w.empty()) {
            size_t slash = exe_w.find_last_of(L"\\/");
            if (slash != std::wstring::npos) dir_w = exe_w.substr(0, slash);
        }
        if (ver_w.empty()) ver_w = L"0.0.0";

        HKEY key = nullptr;
        LONG rc = RegCreateKeyExW(HKEY_CURRENT_USER, sub, 0, nullptr, 0, KEY_SET_VALUE, nullptr, &key,
                                  nullptr);
        if (rc != ERROR_SUCCESS || !key) return 0;

        bool ok = true;
        ok = ok && reg_ok(reg_set_sz(key, L"DisplayName", L"Tidebar"));
        ok = ok && reg_ok(reg_set_sz(key, L"DisplayVersion", ver_w));
        ok = ok && reg_ok(reg_set_sz(key, L"InstallLocation", dir_w));
        ok = ok && reg_ok(reg_set_sz(key, L"DisplayIcon", exe_w + L",0"));
        ok = ok && reg_ok(reg_set_sz(key, L"UninstallString", quote_arg(exe_w) + L" --uninstall"));
        ok = ok && reg_ok(reg_set_dw(key, L"NoModify", 1));
        ok = ok && reg_ok(reg_set_dw(key, L"NoRepair", 1));

        WIN32_FILE_ATTRIBUTE_DATA fad{};
        if (GetFileAttributesExW(exe_w.c_str(), GetFileExInfoStandard, &fad)) {
            ULARGE_INTEGER sz{};
            sz.LowPart = fad.nFileSizeLow;
            sz.HighPart = fad.nFileSizeHigh;
            const ULONGLONG kb = (sz.QuadPart + 1023) / 1024;
            if (kb > 0 && kb <= 0xFFFFFFFFull) {
                reg_set_dw(key, L"EstimatedSize", static_cast<DWORD>(kb)); // optional, best effort
            }
        }
        RegCloseKey(key);
        return ok ? 1 : 0;
    } catch (...) {
        return 0;
    }
}

// Explicit "Restart Explorer" path: terminates explorer.exe and starts a fresh one.
// Refuses unless confirmed == 1. Returns 1 when explorer was relaunched.
__declspec(dllexport) int32_t tb_surv_restart_explorer(int32_t confirmed) {
    if (confirmed != 1) return 0;
    try {
        kill_processes_by_name(L"explorer.exe");
        Sleep(250);
        if (spawn_detached(std::wstring(), L"explorer.exe")) return 1;
        wchar_t win_dir[MAX_PATH]{};
        UINT n = GetWindowsDirectoryW(win_dir, MAX_PATH);
        if (n > 0 && n < MAX_PATH) {
            std::wstring full = std::wstring(win_dir) + L"\\explorer.exe";
            if (spawn_detached(full, quote_arg(full))) return 1;
        }
        return 0;
    } catch (...) {
        return 0;
    }
}


// ---- A-03 / X-11 survival loop wiring (plain C ABI) ----

// Current process id (recovery record owner).
__declspec(dllexport) int32_t tb_surv_self_pid() {
    return static_cast<int32_t>(GetCurrentProcessId());
}

// 1 when pid is alive (STILL_ACTIVE and not signaled).
__declspec(dllexport) int32_t tb_surv_pid_alive(int32_t pid) {
    try {
        return pid_is_alive(pid) ? 1 : 0;
    } catch (...) {
        return 0;
    }
}

// Writes recovery.json atomically (UTF-8 JSON bytes) and verifies the on-disk size.
// The caller MUST get 1 back before touching Shell_TrayWnd.
__declspec(dllexport) int32_t tb_surv_write_recovery(const uint8_t* data, size_t len) {
    try {
        if (!data || len == 0 || len > 65536) return 0;
        std::string s(reinterpret_cast<const char*>(data), len);
        return write_atomic_utf8(surv_path(L"recovery.json"), s) ? 1 : 0;
    } catch (...) {
        return 0;
    }
}

// Reads recovery.json into out (UTF-8); returns bytes written, 0 when absent.
__declspec(dllexport) int32_t tb_surv_read_recovery(uint8_t* out, size_t cap) {
    try {
        if (!out || cap == 0) return 0;
        std::string s = read_all_utf8(surv_path(L"recovery.json"));
        if (s.empty()) return 0;
        size_t n = s.size() < cap ? s.size() : cap;
        for (size_t i = 0; i < n; ++i) out[i] = static_cast<uint8_t>(s[i]);
        return static_cast<int32_t>(n);
    } catch (...) {
        return 0;
    }
}

// Removes recovery.json + heartbeat.txt markers (taskbar.txt is removed by taskbar_restore).
__declspec(dllexport) int32_t tb_surv_remove_recovery() {
    try {
        delete_state_file(L"recovery.json");
        delete_state_file(L"recovery.json.tmp");
        delete_state_file(L"heartbeat.txt");
        return (GetFileAttributesW(surv_path(L"recovery.json").c_str()) == INVALID_FILE_ATTRIBUTES) ? 1 : 0;
    } catch (...) {
        return 0;
    }
}

// Hides the native taskbar ONLY after recovery.json exists and taskbar.txt was flushed+verified.
// mock != 0 (or TIDEBAR_SURVIV_MOCK=1) never calls ShowWindow on Shell_TrayWnd; it records the
// same state files and appends "hide(mock)" to mock.log instead.
__declspec(dllexport) int32_t tb_surv_taskbar_hide(int32_t mock) {
    try {
        const bool mk = mock != 0 || surv_mock();
        // Iron law: the recovery record must already be on disk before anything is hidden.
        if (read_all_utf8(surv_path(L"recovery.json")).empty()) return 0;
        HWND t = shell_tray_main();
        const bool visible = t && IsWindowVisible(t);
        DWORD abm = 0;
        if (t) {
            APPBARDATA abd{};
            abd.cbSize = sizeof(abd);
            abd.hWnd = t;
            abm = static_cast<DWORD>(SHAppBarMessage(ABM_GETSTATE, &abd));
        }
        RECT work{};
        SystemParametersInfoW(SPI_GETWORKAREA, 0, &work, 0);
        const long long ts = static_cast<long long>(time(nullptr));
        std::string txt = "hidden=1\nmode=";
        txt += mk ? "mock" : "real";
        txt += "\npid=" + std::to_string(GetCurrentProcessId());
        txt += "\ntray_visible=" + std::to_string(visible ? 1 : 0);
        txt += "\nabm_state=" + std::to_string(abm);
        txt += "\nwork=" + std::to_string(work.left) + "," + std::to_string(work.top) + "," +
               std::to_string(work.right) + "," + std::to_string(work.bottom);
        txt += "\nts=" + std::to_string(ts) + "\n";
        if (!write_atomic_utf8(surv_path(L"taskbar.txt"), txt)) return 0;
        if (mk) {
            surv_log("hide(mock)");
            return 1;
        }
        if (!t) return 0;
        shell_trays_show(SW_HIDE);
        if (IsWindowVisible(t)) return 0;
        surv_log("hide(real)");
        return 1;
    } catch (...) {
        return 0;
    }
}

// Restores Shell_TrayWnd (all monitors), deletes the taskbar.txt marker and logs in mock mode.
__declspec(dllexport) int32_t tb_surv_taskbar_restore() {
    try {
        if (surv_mock()) {
            surv_log("restore(mock)");
        } else {
            HWND t = shell_tray_main();
            if (t) {
                shell_trays_show(SW_SHOW);
                if (!IsWindowVisible(t)) ShowWindow(t, SW_SHOWNOACTIVATE);
            }
            surv_log("restore(real)");
        }
        delete_state_file(L"taskbar.txt");
        delete_state_file(L"taskbar.txt.tmp");
        return 1;
    } catch (...) {
        return 0;
    }
}

// Heartbeat for the --guard watchdog (touches heartbeat.txt; guard checks its mtime).
__declspec(dllexport) int32_t tb_surv_heartbeat() {
    try {
        ensure_dir_tree(surv_dir());
        std::wstring p = surv_path(L"heartbeat.txt");
        HANDLE h = CreateFileW(p.c_str(), GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE, nullptr,
                               CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
        if (h == INVALID_HANDLE_VALUE) return 0;
        DWORD written = 0;
        const ULONGLONG tick = GetTickCount64();
        std::string s = std::to_string(tick);
        WriteFile(h, s.data(), static_cast<DWORD>(s.size()), &written, nullptr);
        CloseHandle(h);
        return 1;
    } catch (...) {
        return 0;
    }
}

// Posts WM_CLOSE to a running Tidebar main window (--quit). Returns 1 when found.
__declspec(dllexport) int32_t tb_surv_quit_running() {
    try {
        HWND h = FindWindowW(L"TidebarGlassWnd", nullptr);
        if (!h || !IsWindow(h)) return 0;
        PostMessageW(h, WM_CLOSE, 0, 0);
        return 1;
    } catch (...) {
        return 0;
    }
}

// Confirmation gate for entering replace mode from the Dock menu (default button = No).
__declspec(dllexport) int32_t tb_surv_confirm_replace() {
    try {
        int r = MessageBoxW(nullptr,
                            L"隐藏系统任务栏后，Tidebar 将接管任务栏区域。\n\n"
                            L"恢复方式：Ctrl+Alt+Shift+R、菜单「立即恢复系统任务栏」、--restore 或正常退出。\n\n"
                            L"确定要隐藏系统任务栏吗？",
                            L"Tidebar · 任务栏替代（安全确认）",
                            MB_YESNO | MB_ICONWARNING | MB_DEFBUTTON2 | MB_TOPMOST);
        return r == IDYES ? 1 : 0;
    } catch (...) {
        return 0;
    }
}

// Detached watchdog (`tidebar.exe --guard`, no UI): exits when recovery.json disappears
// (normal restore/quit), or restores the taskbar + clears markers when the owner pid dies
// or its heartbeat goes stale (> ~4 s). Mock env never touches the real taskbar.
__declspec(dllexport) int32_t tb_surv_guard_run() {
    try {
        const ULONGLONG started = GetTickCount64();
        for (;;) {
            Sleep(150);
            std::string rec = read_all_utf8(surv_path(L"recovery.json"));
            if (rec.empty()) return 0;
            const int pid = json_int_field(rec, "pid");
            if (pid <= 0) return 0;
            bool stale = !pid_is_alive(pid);
            if (!stale) {
                WIN32_FILE_ATTRIBUTE_DATA fad{};
                std::wstring hb = surv_path(L"heartbeat.txt");
                if (GetFileAttributesExW(hb.c_str(), GetFileExInfoStandard, &fad)) {
                    const unsigned long long age = now_ms_utc() - ft_to_ms(fad.ftLastWriteTime);
                    if (age > 4000ULL) stale = true;
                } else if (GetTickCount64() - started > 6000ULL) {
                    stale = true;
                }
            }
            if (stale) {
                if (!surv_mock()) {
                    shell_trays_show(SW_SHOW);
                    surv_log("restore(guard-real)");
                } else {
                    surv_log("restore(guard-mock)");
                }
                delete_state_file(L"taskbar.txt");
                delete_state_file(L"recovery.json");
                delete_state_file(L"heartbeat.txt");
                return 1;
            }
            if (GetTickCount64() - started > 86400000ULL) return 0;
        }
    } catch (...) {
        return 0;
    }
}

} // extern "C"
