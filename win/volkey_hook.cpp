// PRD-ID: X-04 (experimental, default OFF)
// Optional hardware volume-key takeover host (self-contained C++20 translation unit).
//
// Why this file exists: the M3 spike (docs/verify/spikes/vol-osd.md) verified that a
// WH_KEYBOARD_LL hook can swallow VK_VOLUME_UP/DOWN/MUTE and apply Core Audio changes through
// the existing win/sys_ext.cpp bridge, but the native Windows 11 volume OSD could not be
// proven suppressible on the spike machine. The PRD therefore treats hardware volume-key
// takeover as an EXPLICIT, EXPERIMENTAL opt-in: nothing is installed at process start.
//
// Contract with the host (all plain C ABI, no native.h):
//   * tb_vk_supported() -> 1 (this host exists; the feature is available on Windows).
//   * tb_vk_enabled() -> 0/1 (current hook state; default 0).
//   * tb_vk_set_enabled(on) -> new state 1/0, -1 on failure (state is forced back to 0).
//       on != 0: idempotently start a dedicated message-loop thread, install WH_KEYBOARD_LL,
//                and only then mark enabled=1.
//       on == 0: idempotently post WM_QUIT, unhook, join (<= 1500 ms + 500 ms retry) and
//                reset the event ring.
//   * tb_vk_poll() -> pop one int32 event: 1 = volume up, -1 = volume down, 2 = mute toggle,
//                     0 = empty. Consumer drains up to a few per main-loop tick.
//   * tb_vk_test_inject(vk, is_down) -> TEST ONLY: runs the exact hook decision function
//       (should_swallow_and_queue) without installing a system hook or touching audio.
//
// Hook callback fast path (< 1 ms): atomic enabled check -> vk filter -> lock-free ring
// push (no allocations, no I/O). Only the three volume keys are ever swallowed while
// enabled; every other key always goes to CallNextHookEx. Modifier state is never touched.
// Auto-repeat keydowns are queued like normal keydowns so holding the key steps the volume;
// keyups are swallowed without queueing a second step.
// No admin/elevated-foreground or lock-screen check is done inside the callback (an
// OpenProcess/GetTokenInformation round trip would risk LowLevelHooksTimeout); LL hooks do
// not fire on the secure desktop and UIPI only governs cross-integrity injection, so this
// is documented in CONTRACT-X04-VOLKEY.md for the integrator.
//
// There is NO temporary/virtual volume: every event is applied by the host as a real Core
// Audio step. Turning the switch off (or crashing) leaves the system at its real volume and
// simply stops intercepting keys — no restore pass is required.

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>

#include <cstdint>

namespace {

// ---- lock-free SPSC event ring: hook thread (producer) -> main thread (consumer) ----
constexpr LONG kRingCap = 64;
constexpr int32_t kEvUp = 1;
constexpr int32_t kEvDown = -1;
constexpr int32_t kEvMute = 2;

int32_t g_ring[kRingCap] = {};
volatile LONG g_ring_head = 0; // consumer-owned read index
volatile LONG g_ring_tail = 0; // producer-owned write index

void ring_reset() {
    InterlockedExchange(&g_ring_head, 0);
    InterlockedExchange(&g_ring_tail, 0);
}

void ring_push(int32_t ev) {
    const LONG tail = InterlockedCompareExchange(&g_ring_tail, 0, 0);
    const LONG head = InterlockedCompareExchange(&g_ring_head, 0, 0);
    if (static_cast<ULONG>(tail - head) >= static_cast<ULONG>(kRingCap)) return; // drop newest when full
    g_ring[static_cast<ULONG>(tail) % static_cast<ULONG>(kRingCap)] = ev;
    InterlockedExchange(&g_ring_tail, tail + 1);
}

int32_t ring_pop() {
    const LONG head = InterlockedCompareExchange(&g_ring_head, 0, 0);
    const LONG tail = InterlockedCompareExchange(&g_ring_tail, 0, 0);
    if (head == tail) return 0;
    const int32_t ev = g_ring[static_cast<ULONG>(head) % static_cast<ULONG>(kRingCap)];
    InterlockedExchange(&g_ring_head, head + 1);
    return ev;
}

volatile LONG g_enabled = 0; // 1 only while the hook thread is installed and live
volatile LONG g_hook_ok = 0;

// Lifecycle state: only touched by tb_vk_set_enabled under g_lifecycle_mu.
SRWLOCK g_lifecycle_mu = SRWLOCK_INIT;
struct SrwGuard {
    SRWLOCK* lock;
    explicit SrwGuard(SRWLOCK* l) : lock(l) { AcquireSRWLockExclusive(lock); }
    ~SrwGuard() { ReleaseSRWLockExclusive(lock); }
};
HANDLE g_thread = nullptr;
DWORD g_thread_id = 0;
HANDLE g_ready = nullptr;

inline bool enabled_now() {
    return InterlockedCompareExchange(&g_enabled, 0, 0) == 1;
}

bool is_volume_vk(int vk) {
    return vk == VK_VOLUME_UP || vk == VK_VOLUME_DOWN || vk == VK_VOLUME_MUTE;
}

// Single decision point shared by the real LL hook and tb_vk_test_inject.
// Returns true when the event must be swallowed (and queues a code on keydown).
bool should_swallow_and_queue(int vk, bool down) {
    if (!enabled_now()) return false;
    int32_t ev = 0;
    if (vk == VK_VOLUME_UP) ev = kEvUp;
    else if (vk == VK_VOLUME_DOWN) ev = kEvDown;
    else if (vk == VK_VOLUME_MUTE) ev = kEvMute;
    else return false;
    if (down) ring_push(ev); // keyup is swallowed too, but never queues a second step
    return true;
}

LRESULT CALLBACK ll_proc(int code, WPARAM wp, LPARAM lp) {
    if (code != HC_ACTION) return CallNextHookEx(nullptr, code, wp, lp);
    if (!enabled_now()) return CallNextHookEx(nullptr, code, wp, lp);
    const KBDLLHOOKSTRUCT* k = reinterpret_cast<const KBDLLHOOKSTRUCT*>(lp);
    if (!k) return CallNextHookEx(nullptr, code, wp, lp);
    const bool down = (wp == WM_KEYDOWN || wp == WM_SYSKEYDOWN);
    const bool up = (wp == WM_KEYUP || wp == WM_SYSKEYUP);
    if (!down && !up) return CallNextHookEx(nullptr, code, wp, lp);
    const int vk = static_cast<int>(k->vkCode);
    if (!is_volume_vk(vk)) return CallNextHookEx(nullptr, code, wp, lp);
    if (should_swallow_and_queue(vk, down)) return 1;
    return CallNextHookEx(nullptr, code, wp, lp);
}

DWORD WINAPI hook_thread_proc(LPVOID) {
    // Make sure the thread owns a message queue before installing the hook so WM_QUIT and
    // low-level hook callbacks can be delivered immediately.
    MSG msg;
    PeekMessageW(&msg, nullptr, WM_USER, WM_USER, PM_NOREMOVE);
    HHOOK hook = SetWindowsHookExW(WH_KEYBOARD_LL, ll_proc, GetModuleHandleW(nullptr), 0);
    InterlockedExchange(&g_hook_ok, hook ? 1 : 0);
    if (g_ready) SetEvent(g_ready);
    if (!hook) return 0;
    while (GetMessageW(&msg, nullptr, 0, 0) > 0) {
        TranslateMessage(&msg);
        DispatchMessageW(&msg);
    }
    UnhookWindowsHookEx(hook);
    return 0;
}

// Joins the hook thread (if any) and closes its handles. Caller holds g_lifecycle_mu and
// has already cleared g_enabled. Returns false when the thread did not exit in time.
bool stop_thread_locked() {
    if (!g_thread) {
        if (g_ready) {
            CloseHandle(g_ready);
            g_ready = nullptr;
        }
        return true;
    }
    const DWORD tid = g_thread_id;
    if (tid) PostThreadMessageW(tid, WM_QUIT, 0, 0);
    DWORD wr = WaitForSingleObject(g_thread, 1500);
    if (wr != WAIT_OBJECT_0) {
        if (tid) PostThreadMessageW(tid, WM_QUIT, 0, 0);
        wr = WaitForSingleObject(g_thread, 500);
    }
    if (wr != WAIT_OBJECT_0) return false;
    CloseHandle(g_thread);
    g_thread = nullptr;
    g_thread_id = 0;
    if (g_ready) {
        CloseHandle(g_ready);
        g_ready = nullptr;
    }
    return true;
}

int32_t set_enabled_impl(int32_t on) {
    SrwGuard lk(&g_lifecycle_mu);
    if (on != 0) {
        if (enabled_now() && g_thread != nullptr) return 1; // idempotent
        InterlockedExchange(&g_enabled, 0);
        if (g_thread && !stop_thread_locked()) return -1; // stale thread from an earlier timeout
        ring_reset();
        if (!g_ready) g_ready = CreateEventW(nullptr, TRUE, FALSE, nullptr);
        if (!g_ready) {
            InterlockedExchange(&g_enabled, 0);
            return -1;
        }
        ResetEvent(g_ready);
        InterlockedExchange(&g_hook_ok, 0);
        g_thread_id = 0;
        g_thread = CreateThread(nullptr, 0, hook_thread_proc, nullptr, 0, &g_thread_id);
        if (!g_thread) {
            CloseHandle(g_ready);
            g_ready = nullptr;
            InterlockedExchange(&g_enabled, 0);
            return -1;
        }
        WaitForSingleObject(g_ready, 3000);
        if (InterlockedCompareExchange(&g_hook_ok, 0, 0) == 0) {
            stop_thread_locked();
            ring_reset();
            InterlockedExchange(&g_enabled, 0);
            return -1;
        }
        InterlockedExchange(&g_enabled, 1);
        return 1;
    }
    // Disable: stop swallowing first, then unhook + join on this caller's thread.
    InterlockedExchange(&g_enabled, 0);
    const bool stopped = stop_thread_locked();
    ring_reset();
    if (!stopped) return -1;
    return 0;
}

} // namespace

extern "C" {

__declspec(dllexport) int32_t tb_vk_supported(void) { return 1; }

__declspec(dllexport) int32_t tb_vk_enabled(void) {
    return enabled_now() ? 1 : 0;
}

__declspec(dllexport) int32_t tb_vk_set_enabled(int32_t on) {
    return set_enabled_impl(on != 0 ? 1 : 0);
}

__declspec(dllexport) int32_t tb_vk_poll(void) {
    return ring_pop();
}

// Test-only seam used by tools/probe_volkey.py (never call from Tidebar's hot path).
// Exercises the exact decision function without installing a global hook or changing audio.
__declspec(dllexport) int32_t tb_vk_test_inject(int32_t vk_code, int32_t is_down) {
    return should_swallow_and_queue(static_cast<int>(vk_code), is_down != 0) ? 1 : 0;
}

} // extern "C"
