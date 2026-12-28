// PRD-ID: C-03
// Non-destructive focus helpers for the timer / pomodoro linkage:
//   * tb_fa_supported          link/ABI marker (always 1)
//   * tb_fa_beep(style)        short system beep via MessageBeep (no files, no long beep,
//                              returns immediately; honours TIDEBAR_SILENT_BEEP=1 /
//                              TIDEBAR_TEST_SILENT=1 so automated tests stay silent)
//   * tb_fa_dnd_query()        READ-ONLY query of HKCU\Software\Microsoft\Windows\
//                              CurrentVersion\Notifications\Settings\
//                              NOC_GLOBAL_SETTING_TOASTS_ENABLED (0 = DND on,
//                              1/absent = notifications allowed); never writes the key
//   * tb_fa_open_focus_settings()  honest user-facing guide: opens the Windows focus
//                              settings page (ms-settings:quiethours, fallback
//                              ms-settings:focusassist). Never called by probes/tests.
//
// SECURITY: no registry writes, no process creation, no system focus mutation.
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#include <shellapi.h>
#include <winreg.h>

#include <cstdint>

namespace {

constexpr wchar_t kNotifKey[] = L"Software\\Microsoft\\Windows\\CurrentVersion\\Notifications\\Settings";
constexpr wchar_t kToastsValue[] = L"NOC_GLOBAL_SETTING_TOASTS_ENABLED";

bool env_is_one(const wchar_t* name) {
    wchar_t v[8] = {};
    const DWORD n = GetEnvironmentVariableW(name, v, 8);
    return n > 0 && v[0] == L'1';
}

// 1 = notifications enabled (DND off), 0 = DND on, 1 when the key/value is absent,
// -1 on an unexpected registry error.
int32_t read_toasts_enabled() {
    HKEY key = nullptr;
    LONG r = RegOpenKeyExW(HKEY_CURRENT_USER, kNotifKey, 0, KEY_QUERY_VALUE, &key);
    if (r == ERROR_FILE_NOT_FOUND || r == ERROR_PATH_NOT_FOUND) return 1;
    if (r != ERROR_SUCCESS || !key) return -1;

    DWORD type = 0;
    DWORD bytes = 0;
    r = RegQueryValueExW(key, kToastsValue, nullptr, &type, nullptr, &bytes);
    if (r == ERROR_FILE_NOT_FOUND) {
        RegCloseKey(key);
        return 1;
    }
    if (r != ERROR_SUCCESS) {
        RegCloseKey(key);
        return -1;
    }

    int32_t result = 1;
    if (type == REG_DWORD && bytes >= sizeof(DWORD)) {
        DWORD v = 0;
        DWORD sz = sizeof(v);
        r = RegQueryValueExW(key, kToastsValue, nullptr, &type, reinterpret_cast<LPBYTE>(&v), &sz);
        result = (r == ERROR_SUCCESS) ? (v == 0 ? 0 : 1) : -1;
    } else if (type == REG_SZ && bytes >= sizeof(wchar_t)) {
        wchar_t buf[32] = {};
        DWORD sz = static_cast<DWORD>(sizeof(buf) - sizeof(wchar_t));
        r = RegQueryValueExW(key, kToastsValue, nullptr, &type, reinterpret_cast<LPBYTE>(buf), &sz);
        result = (r == ERROR_SUCCESS) ? (buf[0] == L'0' ? 0 : 1) : -1;
    } else {
        result = 1; // unexpected type: assume default notifications-on
    }
    RegCloseKey(key);
    return result;
}

} // namespace

extern "C" {

__declspec(dllexport) int32_t tb_fa_supported() {
    return 1;
}

// Plays one short system beep. style: 0 asterisk, 1 ok/default, 2 exclamation; any other
// value falls back to MB_OK. Returns 1 when played (or suppressed by a test env), 0 on
// failure. Never blocks on audio playback.
__declspec(dllexport) int32_t tb_fa_beep(int32_t style) {
    try {
        if (env_is_one(L"TIDEBAR_SILENT_BEEP") || env_is_one(L"TIDEBAR_TEST_SILENT")) {
            return 1; // automated-test suppression: no sound
        }
        UINT type = MB_OK;
        if (style == 0) type = MB_ICONASTERISK;
        else if (style == 1) type = MB_OK;
        else if (style == 2) type = MB_ICONEXCLAMATION;
        else type = MB_OK;
        return MessageBeep(type) ? 1 : 0;
    } catch (...) {
        return 0;
    }
}

// Read-only DND query (see header comment). Never writes NOC_GLOBAL_SETTING_TOASTS_ENABLED.
__declspec(dllexport) int32_t tb_fa_dnd_query() {
    try {
        return read_toasts_enabled();
    } catch (...) {
        return -1;
    }
}

// Opens the Windows focus settings page as a user-facing guide. The host calls this only
// when focus_link returns ACT_DND_REQUEST_ENABLE (auto_dnd opt-in). Probes never call it.
__declspec(dllexport) int32_t tb_fa_open_focus_settings() {
    try {
        HINSTANCE r = ShellExecuteW(nullptr, L"open", L"ms-settings:quiethours", nullptr, nullptr, SW_SHOWNORMAL);
        if (reinterpret_cast<INT_PTR>(r) > 32) return 1;
        r = ShellExecuteW(nullptr, L"open", L"ms-settings:focusassist", nullptr, nullptr, SW_SHOWNORMAL);
        return reinterpret_cast<INT_PTR>(r) > 32 ? 1 : 0;
    } catch (...) {
        return 0;
    }
}

} // extern "C"
