// win/power.cpp — PRD-ID B-02 / D-03 (S3b): confirmed power actions + uninstaller runner.
//
// Self-contained plain Win32, pure C ABI (`tb_pw_*`), no `native.h`, no WinRT.
// SAFETY MODEL: nothing here runs on load and nothing loops on a timer. Every mutating
// export is called by Blood only AFTER an explicit user confirmation:
//   * tb_pw_confirm_text  — Win32 MessageBoxW OK/Cancel (default button = Cancel)
//   * tb_pw_power         — LockWorkStation / SetSuspendState / ExitWindowsEx
//   * tb_pw_uninstall_run — CreateProcessW on a registry UninstallString
// Read-only exports (safe in any self-test): tb_pw_supported, tb_pw_battery_pct.
// Out-of-range kinds are rejected BEFORE any OS call, so `tb_pw_power(9999)` is a no-op.
//
// Link libs (already in package.blood): user32, shell32 (for other host TUs),
// advapi32 (token privilege), powrprof (SetSuspendState). kernel32 is implicit.
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#include <powrprof.h>
#include <cstddef>
#include <cstdint>
#include <string>

namespace {

std::wstring from_utf8(const uint8_t* p, size_t n) {
    if (!p || n == 0) return {};
    const int need = MultiByteToWideChar(CP_UTF8, 0, reinterpret_cast<const char*>(p), static_cast<int>(n), nullptr, 0);
    if (need <= 0) return {};
    std::wstring w(static_cast<size_t>(need), L'\0');
    MultiByteToWideChar(CP_UTF8, 0, reinterpret_cast<const char*>(p), static_cast<int>(n), w.data(), need);
    return w;
}

// Enables SeShutdownPrivilege on the current process token (required by ExitWindowsEx).
void enable_shutdown_privilege() {
    HANDLE tok = nullptr;
    if (!OpenProcessToken(GetCurrentProcess(), TOKEN_ADJUST_PRIVILEGES | TOKEN_QUERY, &tok)) return;
    TOKEN_PRIVILEGES tp{};
    LUID luid{};
    // Wide literal directly: does not depend on the UNICODE macro being defined.
    if (LookupPrivilegeValueW(nullptr, L"SeShutdownPrivilege", &luid)) {
        tp.PrivilegeCount = 1;
        tp.Privileges[0].Luid = luid;
        tp.Privileges[0].Attributes = SE_PRIVILEGE_ENABLED;
        AdjustTokenPrivileges(tok, FALSE, &tp, sizeof(tp), nullptr, nullptr);
    }
    CloseHandle(tok);
}

} // namespace

extern "C" {

// Read-only capability query. 1 = valid power action kind (1 lock, 2 sleep, 3 restart,
// 4 shutdown, 5 sign out), 0 = unknown/out of range. Never executes anything.
__declspec(dllexport) int32_t tb_pw_supported(int32_t kind) {
    return (kind >= 1 && kind <= 5) ? 1 : 0;
}

// Read-only battery percent from GetSystemPowerStatus: 0..100, or -1 when unknown / no
// battery (desktops) / error. Used by the probe self-test and optional battery UI.
__declspec(dllexport) int32_t tb_pw_battery_pct(void) {
    try {
        SYSTEM_POWER_STATUS sps{};
        if (!GetSystemPowerStatus(&sps)) return -1;
        if (sps.BatteryFlag == 128 || sps.BatteryFlag == 255) return -1; // no battery / unknown
        if (sps.BatteryLifePercent == 255) return -1;                    // unknown
        return static_cast<int32_t>(sps.BatteryLifePercent);
    } catch (...) {
        return -1;
    }
}

// Generic destructive-action confirmation dialog (UTF-8 text, e.g. "确认重启？").
// OK/Cancel with Cancel as the default button so Enter never confirms by accident.
// 1 = user pressed OK, 0 = cancel / empty text / too long / error.
__declspec(dllexport) int32_t tb_pw_confirm_text(uint64_t ptr_addr, uint64_t len) {
    try {
        if (ptr_addr == 0 || len == 0 || len > 8192) return 0;
        const std::wstring text = from_utf8(reinterpret_cast<const uint8_t*>(static_cast<uintptr_t>(ptr_addr)),
                                            static_cast<size_t>(len));
        if (text.empty()) return 0;
        const int r = MessageBoxW(nullptr, text.c_str(), L"Tidebar",
                                  MB_OKCANCEL | MB_ICONWARNING | MB_DEFBUTTON2 | MB_SETFOREGROUND);
        return r == IDOK ? 1 : 0;
    } catch (...) {
        return 0;
    }
}

// Executes an already-confirmed power action.
// 1 = lock screen, 2 = sleep, 3 = restart, 4 = shutdown, 5 = sign out.
// Any other kind returns 0 immediately with NO OS side effect (hard boundary guard).
__declspec(dllexport) int32_t tb_pw_power(int32_t kind) {
    if (kind < 1 || kind > 5) return 0;
    try {
        if (kind == 1) return LockWorkStation() ? 1 : 0;
        if (kind == 2) {
            // hibernate=false, force=false, disable wake events=false -> sleep / modern standby.
            return SetSuspendState(FALSE, FALSE, FALSE) ? 1 : 0;
        }
        enable_shutdown_privilege();
        UINT flags = EWX_FORCEIFHUNG;
        if (kind == 3) flags |= EWX_REBOOT;
        else if (kind == 4) flags |= EWX_POWEROFF;
        else flags |= EWX_LOGOFF;
        return ExitWindowsEx(flags, 0) ? 1 : 0;
    } catch (...) {
        return 0;
    }
}

// Runs an already-confirmed registry UninstallString via CreateProcessW (no cmd.exe / no
// shell interpretation beyond what the registry string itself specifies).
// 1 = process started, 0 = empty / too long / create failed / error.
__declspec(dllexport) int32_t tb_pw_uninstall_run(uint64_t ptr_addr, uint64_t len) {
    try {
        if (ptr_addr == 0 || len == 0 || len > 32768) return 0;
        std::wstring cmd = from_utf8(reinterpret_cast<const uint8_t*>(static_cast<uintptr_t>(ptr_addr)),
                                     static_cast<size_t>(len));
        if (cmd.empty()) return 0;
        STARTUPINFOW si{};
        si.cb = sizeof(si);
        PROCESS_INFORMATION pi{};
        // CreateProcessW may modify the command line buffer; std::wstring::data() is
        // writable from C++17 on.
        if (!CreateProcessW(nullptr, cmd.data(), nullptr, nullptr, FALSE, 0, nullptr, nullptr, &si, &pi)) return 0;
        CloseHandle(pi.hThread);
        CloseHandle(pi.hProcess);
        return 1;
    } catch (...) {
        return 0;
    }
}

} // extern "C"
