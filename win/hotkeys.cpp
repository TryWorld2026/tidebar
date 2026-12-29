// PRD-ID: B-03, D-01, E-04, G-01
// Global low-level keyboard hook (WH_KEYBOARD_LL) + key-intent queue for the UI thread.
//
// Why a dedicated hook thread: low-level hook callbacks are dispatched only when the
// installing thread retrieves messages (GetMessage/PeekMessage). The UI loop
// (src/main.blood -> tb_wait_event in win/input.cpp) blocks in MsgWaitForMultipleObjectsEx
// for up to ~250-500 ms per idle tick without calling PeekMessage, so a hook installed on
// the UI thread would stall each key and risk the OS LowLevelHooksTimeout letting the key
// pass unsuppressed. The hook thread below owns a classic GetMessageW loop, so callbacks
// run immediately; intents cross back through a lock-free single-producer/single-consumer
// ring of 16-byte POD events drained by tb_hotkeys_poll() on the UI thread.
//
// ABI: plain C, no C++ types, nothing throws across the boundary.
// Exports: tb_hotkeys_install, tb_hotkeys_uninstall, tb_hotkeys_installed,
//          tb_hotkeys_config, tb_hotkeys_poll.

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include "native.h"

#include <cstring>

namespace {

// ---- Hook event kinds (mirrored in src/hotkeys.blood EV_*) ----
constexpr int32_t K_WIN_TAP = 1;   // Win pressed & released alone within 350 ms, no combo
constexpr int32_t K_WIN_COMBO = 2; // Win + key down; vk = other key, flags = MOD_* bits
constexpr int32_t K_ALT_TAB = 3;   // Tab down while Alt held; flags bit0 = shift (reverse)
constexpr int32_t K_SHOT = 4;      // screenshot combo; flags: 0 Alt+Shift+S, 1 Win+Shift+S, 2 PrtSc
constexpr int32_t K_WIN_V = 5;     // Win+V clipboard (no Ctrl held)
constexpr int32_t K_ESC = 6;       // Esc down (never suppressed, observer only)
constexpr int32_t K_ALT_UP = 7;    // Alt fully released (Alt+Tab switcher commits)
constexpr int32_t K_SW_KEY = 8;    // keydown while Alt+Tab switcher open (vk + MOD_* flags)
constexpr int32_t K_RESTORE = 9;   // Ctrl+Alt+Shift+R emergency restore (always live)
constexpr int32_t K_PLAIN_COMBO = 10; // G-01: non-Win combo allowed by the per-key allow mask

// ---- tb_hotkeys_config bit groups ----
constexpr int32_t CFG_WIN_TAP = 1;      // bit0: consume single Win tap (suppress Win keyup)
constexpr int32_t CFG_ALT_TAB = 2;      // bit1: consume Alt+Tab / Shift+Alt+Tab
constexpr int32_t CFG_SHOT = 4;         // bit2: consume Alt+Shift+S and Win+Shift+S
constexpr int32_t CFG_WIN_V = 8;        // bit3: consume Win+V (clipboard history)
constexpr int32_t CFG_WIN_TABLE = 16;   // bit4: also consume Tidebar-owned Win+key combos
constexpr int32_t CFG_PRINTSCREEN = 32; // bit5: consume PrintScreen (screenshot)
constexpr int32_t CFG_SWITCHER = 64;    // bit6: switcher open; forward every keydown as K_SW_KEY
constexpr int32_t CFG_PLAIN_TABLE = 128; // bit7: consume plain combos allowed by g_allow
constexpr int32_t CFG_DEFAULT = CFG_WIN_TAP | CFG_ALT_TAB | CFG_SHOT | CFG_WIN_V;

// Modifier bits carried in event flags (mirrored in src/hotkeys.blood MOD_*).
constexpr int32_t TB_MOD_SHIFT = 1;
constexpr int32_t TB_MOD_CTRL = 2;
constexpr int32_t TB_MOD_ALT = 4;

constexpr uint32_t TAP_MS = 350;

// ---- SPSC ring: hook thread pushes, UI thread drains via tb_hotkeys_poll ----
struct HotkeyEvent {
    int32_t kind;
    int32_t vk;
    int32_t flags;
    int32_t ts_ms;
};
static_assert(sizeof(HotkeyEvent) == 16, "hotkey event ABI size must be 16 bytes");

constexpr LONG HQ_CAP = 64;
HotkeyEvent g_q[HQ_CAP];
volatile LONG g_q_head = 0; // consumer-owned read index
volatile LONG g_q_tail = 0; // producer-owned write index

inline void push_event(int32_t kind, int32_t vk, int32_t flags, int32_t ts_ms) {
    const LONG tail = static_cast<LONG>(InterlockedCompareExchange(&g_q_tail, 0, 0));
    const LONG head = g_q_head;
    const ULONG used = static_cast<ULONG>(tail - head);
    if (used >= static_cast<ULONG>(HQ_CAP)) return; // drop newest; UI thread will catch up
    g_q[static_cast<ULONG>(tail) % static_cast<ULONG>(HQ_CAP)] = HotkeyEvent{kind, vk, flags, ts_ms};
    InterlockedExchange(&g_q_tail, static_cast<LONG>(static_cast<ULONG>(tail) + 1u));
}

volatile LONG g_cfg = CFG_DEFAULT;
volatile LONG g_hook_ok = 0;
volatile LONG g_installed = 0;

// G-01 per-key allow masks written by tb_hotkeys_allow() (hotkey_table -> hook).
// bits 0..7  = plain (no Win) combos, bit index = mods & 7 (1 shift, 2 ctrl, 4 alt);
// bits 8..15 = Win+key combos, bit index = 8 + (mods & 7).
volatile LONG g_allow[256] = {};

bool win_allowed(int vk, int mods) {
    if (vk < 0 || vk > 255) return false;
    const LONG m = InterlockedCompareExchange(&g_allow[vk], 0, 0);
    return (m & (1 << (8 + (mods & 7)))) != 0;
}

bool plain_allowed(int vk, int mods) {
    if (vk < 0 || vk > 255) return false;
    const LONG m = InterlockedCompareExchange(&g_allow[vk], 0, 0);
    return (m & (1 << (mods & 7))) != 0;
}

HANDLE g_thread = nullptr;
DWORD g_thread_id = 0;
HANDLE g_ready = nullptr;

// ---- Hook-thread-only state (no synchronization needed) ----
bool g_down[256] = {};
bool g_swallowed[256] = {};
bool g_win_down = false;
bool g_win_used = false;
bool g_win_consumed = false;
int g_win_vk = 0;
uint32_t g_win_t = 0;
bool g_alt_tab_used = false; // an Alt+Tab chord was consumed during this Alt hold

bool is_win_vk(int vk) { return vk == VK_LWIN || vk == VK_RWIN; }

bool is_modifier_vk(int vk) {
    switch (vk) {
        case VK_SHIFT:
        case VK_LSHIFT:
        case VK_RSHIFT:
        case VK_CONTROL:
        case VK_LCONTROL:
        case VK_RCONTROL:
        case VK_MENU:
        case VK_LMENU:
        case VK_RMENU:
            return true;
        default:
            return false;
    }
}

int cur_mods() {
    int m = 0;
    if (g_down[VK_SHIFT] || g_down[VK_LSHIFT] || g_down[VK_RSHIFT]) m |= TB_MOD_SHIFT;
    if (g_down[VK_CONTROL] || g_down[VK_LCONTROL] || g_down[VK_RCONTROL]) m |= TB_MOD_CTRL;
    if (g_down[VK_MENU] || g_down[VK_LMENU] || g_down[VK_RMENU]) m |= TB_MOD_ALT;
    return m;
}

// G-01: a Win+key combo is consumed only when the hotkey_table allow mask has its bit.
bool owns_win_combo(int vk, int mods) {
    return win_allowed(vk, mods);
}

// ---- B-03 elevation guard: never swallow keys while an elevated window is foreground
// and this process is not elevated (avoids wedging focus/UIPI). ----
bool query_pid_elevated(DWORD pid) {
    HANDLE proc = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pid);
    if (!proc) return false;
    bool elevated = false;
    HANDLE tok = nullptr;
    if (OpenProcessToken(proc, TOKEN_QUERY, &tok)) {
        TOKEN_ELEVATION te{};
        DWORD sz = sizeof(te);
        if (GetTokenInformation(tok, TokenElevation, &te, sizeof(te), &sz)) elevated = te.TokenIsElevated != 0;
        CloseHandle(tok);
    }
    CloseHandle(proc);
    return elevated;
}

bool self_elevated() {
    static int cached = -1;
    if (cached < 0) cached = query_pid_elevated(GetCurrentProcessId()) ? 1 : 0;
    return cached == 1;
}

bool foreground_blocks_us() {
    if (self_elevated()) return false;
    static HWND last_hwnd = nullptr;
    static ULONGLONG last_tick = 0;
    static bool last_res = false;
    const HWND fg = GetForegroundWindow();
    const ULONGLONG now = GetTickCount64();
    if (fg == last_hwnd && now - last_tick < 200) return last_res;
    bool res = false;
    if (fg) {
        DWORD pid = 0;
        GetWindowThreadProcessId(fg, &pid);
        if (pid != 0 && pid != GetCurrentProcessId()) res = query_pid_elevated(pid);
    }
    last_hwnd = fg;
    last_tick = now;
    last_res = res;
    return res;
}

void reset_hook_state() {
    for (int i = 0; i < 256; ++i) {
        g_down[i] = false;
        g_swallowed[i] = false;
    }
    // Seed modifiers that were already held when the hook came up.
    static const int seed[] = {VK_LWIN,   VK_RWIN,   VK_SHIFT,  VK_LSHIFT, VK_RSHIFT,
                               VK_CONTROL, VK_LCONTROL, VK_RCONTROL, VK_MENU, VK_LMENU, VK_RMENU};
    for (int vk : seed) g_down[vk] = (GetAsyncKeyState(vk) & 0x8000) != 0;
    g_win_down = false;
    g_win_used = false;
    g_win_consumed = false;
    g_win_vk = 0;
    g_win_t = 0;
    g_alt_tab_used = false;
}

LRESULT CALLBACK ll_proc(int code, WPARAM wp, LPARAM lp) {
    if (code != HC_ACTION) return CallNextHookEx(nullptr, code, wp, lp);
    const KBDLLHOOKSTRUCT* k = reinterpret_cast<const KBDLLHOOKSTRUCT*>(lp);
    if (!k) return CallNextHookEx(nullptr, code, wp, lp);
    // Ignore synthetic input (our own SendInput paste helpers etc.), except under the
    // automated-test switch TIDEBAR_TEST_KEYS=1 so verify scripts can drive the hook.
    static int injected_ok = -1;
    if (injected_ok < 0) {
        wchar_t v[8];
        DWORD n = GetEnvironmentVariableW(L"TIDEBAR_TEST_KEYS", v, 8);
        injected_ok = (n > 0 && v[0] == L'1') ? 1 : 0;
    }
    if (!injected_ok && (k->flags & (LLKHF_INJECTED | LLKHF_LOWER_IL_INJECTED)) != 0) return CallNextHookEx(nullptr, code, wp, lp);

    const bool is_down = (wp == WM_KEYDOWN || wp == WM_SYSKEYDOWN);
    const bool is_up = (wp == WM_KEYUP || wp == WM_SYSKEYUP);
    if (!is_down && !is_up) return CallNextHookEx(nullptr, code, wp, lp);

    const int vk = static_cast<int>(k->vkCode) & 0xFF;
    const uint32_t ts = static_cast<uint32_t>(k->time);
    const int32_t ts_ms = static_cast<int32_t>(ts & 0x7FFFFFFFu);

    const int mods = cur_mods(); // modifiers held before this event
    const bool was_down = g_down[vk];
    g_down[vk] = is_down;

    // Emergency restore chord (Ctrl+Alt+Shift+R): always live, even when every hotkey
    // group is switched off, and never handed to the foreground application.
    if (vk == 'R' && (mods & (TB_MOD_CTRL | TB_MOD_ALT | TB_MOD_SHIFT)) ==
                          (TB_MOD_CTRL | TB_MOD_ALT | TB_MOD_SHIFT)) {
        if (is_down) {
            if (!was_down) { push_event(K_RESTORE, vk, mods, ts_ms); g_swallowed[vk] = true; }
            return 1;
        }
        if (g_swallowed[vk]) { g_swallowed[vk] = false; return 1; }
    }

    const int32_t cfg = static_cast<int32_t>(InterlockedCompareExchange(&g_cfg, 0, 0));
    if (cfg == 0) return CallNextHookEx(nullptr, code, wp, lp);
    // Keep modifier aliases in sync: Windows may report e.g. VK_MENU on the way down
    // and VK_LMENU/VK_RMENU on the way up (keybd_event/SendInput does this), which
    // would otherwise leave the generic alias stuck down and break Alt-up commit.
    if (vk == VK_MENU || vk == VK_LMENU || vk == VK_RMENU) {
        g_down[VK_MENU] = is_down; g_down[VK_LMENU] = is_down; g_down[VK_RMENU] = is_down;
    } else if (vk == VK_SHIFT || vk == VK_LSHIFT || vk == VK_RSHIFT) {
        g_down[VK_SHIFT] = is_down; g_down[VK_LSHIFT] = is_down; g_down[VK_RSHIFT] = is_down;
    } else if (vk == VK_CONTROL || vk == VK_LCONTROL || vk == VK_RCONTROL) {
        g_down[VK_CONTROL] = is_down; g_down[VK_LCONTROL] = is_down; g_down[VK_RCONTROL] = is_down;
    }

    if (foreground_blocks_us()) {
        // Pass everything through; keep our state from going stale.
        if (is_up) {
            if (is_win_vk(vk)) {
                g_win_down = false;
                g_win_used = false;
                g_win_consumed = false;
            }
            if ((vk == VK_MENU || vk == VK_LMENU || vk == VK_RMENU) && (cur_mods() & TB_MOD_ALT) == 0) g_alt_tab_used = false;
            g_swallowed[vk] = false;
        }
        return CallNextHookEx(nullptr, code, wp, lp);
    }

    if (is_up) {
        if (is_win_vk(vk)) {
            if (g_win_down && vk == g_win_vk) {
                const bool used = g_win_used;
                const bool consumed = g_win_consumed;
                const uint32_t dt = ts - g_win_t;
                g_win_down = false;
                g_win_used = false;
                g_win_consumed = false;
                if (consumed) return 1; // a combo we took was active: swallow Win release
                if (!used && (cfg & CFG_WIN_TAP) != 0 && dt <= TAP_MS && cur_mods() == 0) {
                    push_event(K_WIN_TAP, vk, 0, ts_ms);
                    return 1; // swallow release so the native Start menu does not open
                }
            }
            return CallNextHookEx(nullptr, code, wp, lp);
        }
        if (vk == VK_MENU || vk == VK_LMENU || vk == VK_RMENU) {
            // Alt released: commit the Alt+Tab switcher (if any) and swallow the release so
            // the foreground window does not enter its menu bar after a consumed Alt+Tab.
            const bool alt_still = (cur_mods() & TB_MOD_ALT) != 0;
            if (!alt_still) {
                if (g_alt_tab_used || (cfg & CFG_SWITCHER) != 0) push_event(K_ALT_UP, vk, 0, ts_ms);
                if (g_alt_tab_used) {
                    g_alt_tab_used = false;
                    g_swallowed[vk] = false;
                    return 1;
                }
            }
        }
        if (g_swallowed[vk]) {
            g_swallowed[vk] = false;
            return 1;
        }
        return CallNextHookEx(nullptr, code, wp, lp);
    }

    // ---- key down ----
    if (was_down) {
        // Auto-repeat: holding Tab cycles the Alt+Tab switcher; held keys inside the
        // switcher repeat as K_SW_KEY (backspace, arrows). Other repeats are ignored.
        if (vk == VK_TAB && (mods & TB_MOD_ALT) != 0 && (cfg & CFG_ALT_TAB) != 0 && !g_win_down) {
            push_event(K_ALT_TAB, vk, ((mods & TB_MOD_SHIFT) != 0) ? 1 : 0, ts_ms);
            g_alt_tab_used = true;
            return 1;
        }
        if (g_swallowed[vk]) {
            if ((cfg & CFG_SWITCHER) != 0) push_event(K_SW_KEY, vk, mods, ts_ms);
            return 1;
        }
        return CallNextHookEx(nullptr, code, wp, lp); // repeated keydown: ignore
    }
    if (g_swallowed[vk]) return 1; // stray down of a consumed key

    if (is_win_vk(vk)) {
        if (!g_win_down) {
            g_win_down = true;
            g_win_vk = vk;
            g_win_t = ts;
            g_win_used = false;
            g_win_consumed = false;
        }
        // Win keydown always passes: system combos (Win+E/R/D/L...) need it, and the
        // tap/combo decision happens on release.
        return CallNextHookEx(nullptr, code, wp, lp);
    }
    if (is_modifier_vk(vk)) return CallNextHookEx(nullptr, code, wp, lp);

    // Alt+Tab switcher (D-01 / B-04): consume Tab while Alt is held (Win+Alt+Tab goes to
    // the Win branch below so the allow mask decides ACT_ALTTAB_ALL).
    if (vk == VK_TAB && (mods & TB_MOD_ALT) != 0 && (cfg & CFG_ALT_TAB) != 0 && !g_win_down) {
        push_event(K_ALT_TAB, vk, ((mods & TB_MOD_SHIFT) != 0) ? 1 : 0, ts_ms);
        g_alt_tab_used = true;
        g_swallowed[vk] = true;
        return 1;
    }
    // G-01: plain (non-Win) combos allowed by the hotkey_table mask (Ctrl+Esc, Ctrl+Alt+F,
    // emergency chord, Alt+Shift+S / PrintScreen when explicitly bound). Checked before
    // CFG_SWITCHER so modal loops can still forward them to the UI thread.
    if (((cfg & CFG_PLAIN_TABLE) != 0) && !g_win_down && plain_allowed(vk, mods)) {
        push_event(K_PLAIN_COMBO, vk, mods, ts_ms);
        g_swallowed[vk] = true;
        return 1;
    }
    // While the switcher is open every other non-modifier keydown belongs to it.
    if ((cfg & CFG_SWITCHER) != 0) {
        push_event(K_SW_KEY, vk, mods, ts_ms);
        g_swallowed[vk] = true;
        return 1;
    }

    if (g_win_down) {
        if (g_win_consumed) {
            g_swallowed[vk] = true;
            return 1;
        }
        const bool own_v = vk == 'V' && (mods & TB_MOD_CTRL) == 0 && (cfg & CFG_WIN_V) != 0 && win_allowed(vk, mods);
        const bool own_shot = vk == 'S' && (mods & TB_MOD_SHIFT) != 0 && (cfg & CFG_SHOT) != 0 && win_allowed(vk, mods);
        const bool own_table = (cfg & CFG_WIN_TABLE) != 0 && owns_win_combo(vk, mods);
        if (own_v) {
            push_event(K_WIN_V, vk, mods, ts_ms);
            g_win_used = true;
            g_win_consumed = true;
            g_swallowed[vk] = true;
            return 1;
        }
        if (own_shot) {
            push_event(K_SHOT, vk, 1, ts_ms);
            g_win_used = true;
            g_win_consumed = true;
            g_swallowed[vk] = true;
            return 1;
        }
        push_event(K_WIN_COMBO, vk, mods, ts_ms);
        g_win_used = true;
        if (own_table) {
            g_win_consumed = true;
            g_swallowed[vk] = true;
            return 1;
        }
        return CallNextHookEx(nullptr, code, wp, lp); // system combo: let Windows handle it
    }

    // Win not held.
    if (vk == 'S' && (mods & TB_MOD_ALT) != 0 && (mods & TB_MOD_SHIFT) != 0 && (cfg & CFG_SHOT) != 0
        && plain_allowed(vk, mods)) {
        push_event(K_SHOT, vk, 0, ts_ms);
        g_swallowed[vk] = true;
        return 1;
    }
    if (vk == VK_SNAPSHOT && (cfg & CFG_PRINTSCREEN) != 0 && plain_allowed(vk, mods)) {
        push_event(K_SHOT, vk, 2, ts_ms);
        g_swallowed[vk] = true;
        return 1;
    }
    if (vk == VK_ESCAPE) {
        push_event(K_ESC, vk, 0, ts_ms); // observer only: never suppress Esc
        return CallNextHookEx(nullptr, code, wp, lp);
    }
    return CallNextHookEx(nullptr, code, wp, lp);
}

DWORD WINAPI hook_thread_proc(LPVOID) {
    reset_hook_state();
    // Make sure the thread owns a message queue before the hook can be delivered.
    MSG msg;
    PeekMessageW(&msg, nullptr, WM_USER, WM_USER, PM_NOREMOVE);
    HHOOK hook = SetWindowsHookExW(WH_KEYBOARD_LL, ll_proc, GetModuleHandleW(nullptr), 0);
    InterlockedExchange(&g_hook_ok, hook ? 1 : 0);
    if (g_ready) SetEvent(g_ready);
    if (hook) {
        while (GetMessageW(&msg, nullptr, 0, 0) > 0) {
            TranslateMessage(&msg);
            DispatchMessageW(&msg);
        }
        UnhookWindowsHookEx(hook);
    }
    InterlockedExchange(&g_installed, 0);
    return 0;
}

} // namespace

extern "C" {

// Installs the hook on a dedicated pumping thread. Returns 1 when live, 0 on failure.
__declspec(dllexport) int32_t tb_hotkeys_install() {
    try {
        if (g_thread) return (InterlockedCompareExchange(&g_installed, 0, 0) != 0) ? 1 : 0;
        if (!g_ready) {
            g_ready = CreateEventW(nullptr, TRUE, FALSE, nullptr);
            if (!g_ready) return 0;
        } else {
            ResetEvent(g_ready);
        }
        InterlockedExchange(&g_hook_ok, 0);
        InterlockedExchange(&g_installed, 1);
        DWORD tid = 0;
        HANDLE th = CreateThread(nullptr, 0, hook_thread_proc, nullptr, 0, &tid);
        if (!th) {
            InterlockedExchange(&g_installed, 0);
            return 0;
        }
        g_thread_id = tid;
        WaitForSingleObject(g_ready, 3000);
        if (InterlockedCompareExchange(&g_hook_ok, 0, 0) == 0) {
            if (tid) PostThreadMessageW(tid, WM_QUIT, 0, 0);
            WaitForSingleObject(th, 1000);
            CloseHandle(th);
            g_thread_id = 0;
            InterlockedExchange(&g_installed, 0);
            return 0;
        }
        g_thread = th;
        return 1;
    } catch (...) {
        return 0;
    }
}

// Unhooks, joins the hook thread and discards queued intents.
__declspec(dllexport) void tb_hotkeys_uninstall() {
    try {
        HANDLE th = g_thread;
        const DWORD tid = g_thread_id;
        g_thread = nullptr;
        g_thread_id = 0;
        if (th) {
            if (tid) PostThreadMessageW(tid, WM_QUIT, 0, 0);
            WaitForSingleObject(th, 2000);
            CloseHandle(th);
        }
        if (g_ready) {
            CloseHandle(g_ready);
            g_ready = nullptr;
        }
        InterlockedExchange(&g_hook_ok, 0);
        InterlockedExchange(&g_installed, 0);
        InterlockedExchange(&g_q_head, 0);
        InterlockedExchange(&g_q_tail, 0);
    } catch (...) {
    }
}

// 1 while the hook is installed and its thread is alive.
__declspec(dllexport) int32_t tb_hotkeys_installed() {
    return (g_thread && InterlockedCompareExchange(&g_installed, 0, 0) != 0) ? 1 : 0;
}

// Bit groups: 1 win tap, 2 alt+tab, 4 screenshot (Alt+Shift+S / Win+Shift+S),
// 8 win+v, 16 also consume Tidebar-owned Win+key combos, 32 PrintScreen.
// Returns the previous flags so callers can restore them.
__declspec(dllexport) int32_t tb_hotkeys_config(int32_t flags) {
    const LONG prev = InterlockedExchange(&g_cfg, static_cast<LONG>(flags));
    return static_cast<int32_t>(prev);
}

// G-01 per-vk allow mask: bits 0..7 plain combos, bits 8..15 Win+key combos.
// Returns the previous mask. Called from the UI thread; the hook reads atomically.
__declspec(dllexport) int32_t tb_hotkeys_allow(int32_t vk, int32_t mask16) {
    if (vk < 0 || vk > 255) return 0;
    return static_cast<int32_t>(InterlockedExchange(&g_allow[vk], static_cast<LONG>(mask16 & 0xFFFF)));
}

// Drains up to len/16 queued events (16 bytes each: kind, vk, flags, ts_ms) into out.
// Returns the number of events written. Safe to call from the UI thread only.
__declspec(dllexport) int32_t tb_hotkeys_poll(uint8_t* out, size_t len) {
    if (!out || len < sizeof(HotkeyEvent)) return 0;
    const size_t max_events = len / sizeof(HotkeyEvent);
    size_t n = 0;
    while (n < max_events) {
        const LONG tail = static_cast<LONG>(InterlockedCompareExchange(&g_q_tail, 0, 0));
        const LONG head = g_q_head;
        if (head == tail) break;
        const HotkeyEvent ev = g_q[static_cast<ULONG>(head) % static_cast<ULONG>(HQ_CAP)];
        InterlockedExchange(&g_q_head, static_cast<LONG>(static_cast<ULONG>(head) + 1u));
        std::memcpy(out + n * sizeof(HotkeyEvent), &ev, sizeof(HotkeyEvent));
        ++n;
    }
    return static_cast<int32_t>(n);
}

} // extern "C"
