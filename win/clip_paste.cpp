// PRD-ID: C-08, X-05
// Minimal Win32 input helpers for Tidebar's clipboard "paste back" session
// (src/clip_paste_bridge.blood, service tidebar.bridge_clip_paste.Native).
// Plain C ABI, user32 only, no CRT heap, no global state, no rendering, no key logging.
//   tb_cp_foreground()          HWND of the current foreground window (0 when none)
//   tb_cp_set_foreground(hwnd)  activate hwnd without sending any keys; 1 ok, 0 failed
//   tb_cp_keys_idle()           1 when Ctrl/Shift/Alt/Enter/Esc are all released, else 0
//   tb_cp_send_ctrl_v()         SendInput Ctrl down, V down, V up, Ctrl up; events sent
//   tb_cp_app_msg()             private window message id (WM_APP + 0x61)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>

#include <cstdint>

namespace {

bool is_down(int vk) {
    return (GetAsyncKeyState(vk) & 0x8000) != 0;
}

INPUT key_event(WORD vk, bool up) {
    INPUT in{};
    in.type = INPUT_KEYBOARD;
    in.ki.wVk = vk;
    in.ki.wScan = static_cast<WORD>(MapVirtualKeyW(vk, MAPVK_VK_TO_VSC));
    in.ki.dwFlags = up ? KEYEVENTF_KEYUP : 0;
    in.ki.time = 0;
    in.ki.dwExtraInfo = 0;
    return in;
}

} // namespace

extern "C" {

__declspec(dllexport) uint64_t tb_cp_foreground(void) {
    return static_cast<uint64_t>(reinterpret_cast<uintptr_t>(GetForegroundWindow()));
}

// Activates `hwnd` with the standard foreground-lock workaround: restore if minimized,
// borrow the current foreground thread's and the target thread's input state, raise the
// window, then detach. Never sends keyboard input.
__declspec(dllexport) int32_t tb_cp_set_foreground(uint64_t hwnd) {
    HWND target = reinterpret_cast<HWND>(static_cast<uintptr_t>(hwnd));
    if (!target || !IsWindow(target)) return 0;
    if (GetForegroundWindow() == target) return 1;

    if (IsIconic(target)) {
        ShowWindow(target, SW_RESTORE);
    } else {
        ShowWindow(target, SW_SHOW);
    }

    HWND fg = GetForegroundWindow();
    const DWORD cur = GetCurrentThreadId();
    const DWORD fg_tid = fg ? GetWindowThreadProcessId(fg, nullptr) : 0;
    const DWORD tgt_tid = GetWindowThreadProcessId(target, nullptr);
    const bool att_fg = fg_tid && fg_tid != cur && AttachThreadInput(cur, fg_tid, TRUE) != 0;
    const bool att_tgt = tgt_tid && tgt_tid != cur && tgt_tid != fg_tid &&
                         AttachThreadInput(cur, tgt_tid, TRUE) != 0;

    const BOOL ok = SetForegroundWindow(target);
    BringWindowToTop(target);
    SetActiveWindow(target);

    if (att_tgt) AttachThreadInput(cur, tgt_tid, FALSE);
    if (att_fg) AttachThreadInput(cur, fg_tid, FALSE);
    return (ok || GetForegroundWindow() == target) ? 1 : 0;
}

// 1 when every modifier/confirm key that could leak into the paste is released.
__declspec(dllexport) int32_t tb_cp_keys_idle(void) {
    static const int kKeys[] = {
        VK_CONTROL, VK_LCONTROL, VK_RCONTROL,
        VK_SHIFT, VK_LSHIFT, VK_RSHIFT,
        VK_MENU, VK_LMENU, VK_RMENU,
        VK_RETURN, VK_ESCAPE,
    };
    for (const int vk : kKeys) {
        if (is_down(vk)) return 0;
    }
    return 1;
}

// Sends one clean Ctrl+V chord. The caller is responsible for checking tb_cp_keys_idle()
// first so no stale modifier state mixes with the injection.
__declspec(dllexport) int32_t tb_cp_send_ctrl_v(void) {
    INPUT ev[4];
    ev[0] = key_event(VK_CONTROL, false);
    ev[1] = key_event('V', false);
    ev[2] = key_event('V', true);
    ev[3] = key_event(VK_CONTROL, true);
    const UINT sent = SendInput(4, ev, sizeof(INPUT));
    return static_cast<int32_t>(sent);
}

__declspec(dllexport) int32_t tb_cp_app_msg(void) {
    return static_cast<int32_t>(WM_APP + 0x61);
}

} // extern "C"
