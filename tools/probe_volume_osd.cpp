// PRD-ID: X-04 / M3 spike (verification probe)
// Stand-alone Win32 probe: does a WH_KEYBOARD_LL hook that swallows VK_VOLUME_UP/DOWN/MUTE
// stop the Windows 11 native volume OSD (ShellExperienceHost), when the probe itself applies
// the volume change through IAudioEndpointVolume?
//
// Safety:
//   * Reads the current default render endpoint's master scalar + mute first and ALWAYS
//     restores them (RAII guard + explicit verified restore before exit).
//   * Never starts Tidebar, never writes files, never changes persistent settings.
//   * Total runtime < 15 s; a >= 2 s gap separates the baseline and suppressed groups.
//
// Groups (one key each, injected with SendInput):
//   A baseline  (g_swallow=0): VK_VOLUME_DOWN -> Windows handles it; watch 800 ms for new
//                              visible top-level windows (OSD); restore master volume.
//   B suppressed(g_swallow=1): VK_VOLUME_UP   -> hook swallows down+up and posts to the main
//                              thread, which calls SetMasterVolumeLevelScalar(+/-0.02);
//                              watch 1500 ms for OSD and verify the volume moved only by our
//                              increment; restore master volume.
//
// Parseable stdout (UTF-8, one record per line):
//   hook_ok=1
//   orig_scalar=... orig_mute=...
//   window group=A class="..." title="..." process="..." pid=... w=... h=...
//   baseline_osd=0|1
//   our_adjust vk=0xAF delta=...
//   suppressed_osd=0|1
//   our_audio_changed=0|1
//   restored=0|1 orig_scalar=... final_scalar=... orig_mute=... final_mute=...

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <mmdeviceapi.h>
#include <endpointvolume.h>
#include <objbase.h>

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cwctype>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <vector>

namespace {

constexpr UINT WM_APP_VOLKEY = WM_APP + 42;
constexpr double VOL_STEP = 0.02;
constexpr double VOL_TOL = 0.005;

std::atomic<LONG> g_swallow{0};
std::atomic<DWORD> g_main_tid{0};
std::atomic<LONG> g_swallowed_down{0};
std::atomic<LONG> g_swallowed_up{0};
std::atomic<LONG> g_hook_ok{0};
HANDLE g_hook_ready = nullptr;
HANDLE g_hook_thread = nullptr;
DWORD g_hook_tid = 0;

// ---------------------------------------------------------------------------
// output helpers
// ---------------------------------------------------------------------------

void out(const std::string& line) {
    std::string s = line;
    s.push_back('\n');
    DWORD written = 0;
    HANDLE h = GetStdHandle(STD_OUTPUT_HANDLE);
    if (h && h != INVALID_HANDLE_VALUE) WriteFile(h, s.data(), (DWORD)s.size(), &written, nullptr);
}

std::string to_utf8(const std::wstring& w) {
    if (w.empty()) return std::string();
    int n = WideCharToMultiByte(CP_UTF8, 0, w.data(), (int)w.size(), nullptr, 0, nullptr, nullptr);
    if (n <= 0) return std::string();
    std::string s((size_t)n, '\0');
    WideCharToMultiByte(CP_UTF8, 0, w.data(), (int)w.size(), s.data(), n, nullptr, nullptr);
    return s;
}

std::string quote_utf8(const std::wstring& w) {
    std::string src = to_utf8(w);
    std::string r = "\"";
    for (unsigned char c : src) {
        if (c == '"') r += "\\\"";
        else if (c == '\\') r += "\\\\";
        else if (c == '\n') r += "\\n";
        else if (c == '\r') r += "\\r";
        else if (c == '\t') r += "\\t";
        else if (c < 0x20 || c == 0x7F) {
            char buf[8];
            std::snprintf(buf, sizeof(buf), "\\x%02X", (unsigned)c);
            r += buf;
        } else {
            r.push_back((char)c);
        }
    }
    r.push_back('"');
    return r;
}

std::string f3(double v) {
    char buf[32];
    std::snprintf(buf, sizeof(buf), "%.3f", v);
    return std::string(buf);
}

std::wstring lower_w(std::wstring s) {
    for (auto& ch : s) ch = (wchar_t)towlower(ch);
    return s;
}

// ---------------------------------------------------------------------------
// hook thread
// ---------------------------------------------------------------------------

bool is_volume_vk(int vk) {
    return vk == VK_VOLUME_UP || vk == VK_VOLUME_DOWN || vk == VK_VOLUME_MUTE;
}

LRESULT CALLBACK ll_proc(int code, WPARAM wp, LPARAM lp) {
    if (code != HC_ACTION) return CallNextHookEx(nullptr, code, wp, lp);
    const KBDLLHOOKSTRUCT* k = reinterpret_cast<const KBDLLHOOKSTRUCT*>(lp);
    if (!k) return CallNextHookEx(nullptr, code, wp, lp);
    if (g_swallow.load(std::memory_order_relaxed) == 0) return CallNextHookEx(nullptr, code, wp, lp);
    const int vk = (int)k->vkCode;
    if (!is_volume_vk(vk)) return CallNextHookEx(nullptr, code, wp, lp);
    const bool is_down = (wp == WM_KEYDOWN || wp == WM_SYSKEYDOWN);
    const bool is_up = (wp == WM_KEYUP || wp == WM_SYSKEYUP);
    if (!is_down && !is_up) return CallNextHookEx(nullptr, code, wp, lp);
    if (is_down) {
        g_swallowed_down.fetch_add(1, std::memory_order_relaxed);
        const DWORD tid = g_main_tid.load(std::memory_order_relaxed);
        if (tid) PostThreadMessageW(tid, WM_APP_VOLKEY, (WPARAM)vk, 0);
    } else {
        g_swallowed_up.fetch_add(1, std::memory_order_relaxed);
    }
    return 1; // swallow both keydown and keyup for the volume keys
}

DWORD WINAPI hook_thread_proc(LPVOID) {
    MSG msg;
    PeekMessageW(&msg, nullptr, WM_USER, WM_USER, PM_NOREMOVE);
    HHOOK hook = SetWindowsHookExW(WH_KEYBOARD_LL, ll_proc, GetModuleHandleW(nullptr), 0);
    g_hook_ok.store(hook ? 1 : 0, std::memory_order_relaxed);
    if (g_hook_ready) SetEvent(g_hook_ready);
    if (hook) {
        while (GetMessageW(&msg, nullptr, 0, 0) > 0) {
            TranslateMessage(&msg);
            DispatchMessageW(&msg);
        }
        UnhookWindowsHookEx(hook);
    }
    return 0;
}

bool install_hook() {
    if (!g_hook_ready) g_hook_ready = CreateEventW(nullptr, TRUE, FALSE, nullptr);
    if (!g_hook_ready) return false;
    ResetEvent(g_hook_ready);
    g_hook_ok.store(0, std::memory_order_relaxed);
    g_hook_thread = CreateThread(nullptr, 0, hook_thread_proc, nullptr, 0, &g_hook_tid);
    if (!g_hook_thread) return false;
    WaitForSingleObject(g_hook_ready, 3000);
    return g_hook_ok.load(std::memory_order_relaxed) != 0;
}

void uninstall_hook() {
    if (g_hook_thread) {
        if (g_hook_tid) PostThreadMessageW(g_hook_tid, WM_QUIT, 0, 0);
        WaitForSingleObject(g_hook_thread, 2000);
        CloseHandle(g_hook_thread);
        g_hook_thread = nullptr;
    }
    if (g_hook_ready) {
        CloseHandle(g_hook_ready);
        g_hook_ready = nullptr;
    }
    g_hook_ok.store(0, std::memory_order_relaxed);
}

// ---------------------------------------------------------------------------
// core audio with a hard restore guard
// ---------------------------------------------------------------------------

struct VolumeGuard {
    IAudioEndpointVolume* vol = nullptr;
    double orig_scalar = 0.0;
    BOOL orig_mute = FALSE;
    bool have_orig = false;
    bool restored = false;

    ~VolumeGuard() {
        if (vol && !restored) restore();
        if (vol) {
            vol->Release();
            vol = nullptr;
        }
    }

    bool open() {
        IMMDeviceEnumerator* en = nullptr;
        HRESULT hr = CoCreateInstance(__uuidof(MMDeviceEnumerator), nullptr, CLSCTX_ALL,
                                      __uuidof(IMMDeviceEnumerator), (void**)&en);
        if (FAILED(hr) || !en) return false;
        IMMDevice* dev = nullptr;
        hr = en->GetDefaultAudioEndpoint(eRender, eConsole, &dev);
        en->Release();
        if (FAILED(hr) || !dev) return false;
        hr = dev->Activate(__uuidof(IAudioEndpointVolume), CLSCTX_ALL, nullptr, (void**)&vol);
        dev->Release();
        if (FAILED(hr) || !vol) return false;
        float s = 0.0f;
        BOOL m = FALSE;
        if (FAILED(vol->GetMasterVolumeLevelScalar(&s))) return false;
        if (FAILED(vol->GetMute(&m))) return false;
        orig_scalar = (double)s;
        orig_mute = m;
        have_orig = true;
        return true;
    }

    double read_scalar() const {
        if (!vol) return -1.0;
        float s = 0.0f;
        if (FAILED(vol->GetMasterVolumeLevelScalar(&s))) return -1.0;
        return (double)s;
    }

    BOOL read_mute() const {
        if (!vol) return FALSE;
        BOOL m = FALSE;
        if (FAILED(vol->GetMute(&m))) return FALSE;
        return m;
    }

    bool set_scalar(double v) {
        if (!vol) return false;
        if (v < 0.0) v = 0.0;
        if (v > 1.0) v = 1.0;
        return SUCCEEDED(vol->SetMasterVolumeLevelScalar((float)v, nullptr));
    }

    // Restore original scalar + mute and verify by reading back.
    bool restore() {
        if (!vol || !have_orig) return false;
        for (int attempt = 0; attempt < 2; ++attempt) {
            HRESULT hr1 = vol->SetMasterVolumeLevelScalar((float)orig_scalar, nullptr);
            HRESULT hr2 = vol->SetMute(orig_mute, nullptr);
            float s = -1.0f;
            BOOL m = !orig_mute;
            HRESULT hr3 = vol->GetMasterVolumeLevelScalar(&s);
            HRESULT hr4 = vol->GetMute(&m);
            const bool ok = SUCCEEDED(hr1) && SUCCEEDED(hr2) && SUCCEEDED(hr3) && SUCCEEDED(hr4)
                && std::fabs((double)s - orig_scalar) <= VOL_TOL && m == orig_mute;
            if (ok) {
                restored = true;
                return true;
            }
            Sleep(60);
        }
        return false;
    }
};

// ---------------------------------------------------------------------------
// window observation
// ---------------------------------------------------------------------------

struct WinInfo {
    HWND hwnd = nullptr;
    std::wstring cls;
    std::wstring title;
    DWORD pid = 0;
    std::wstring proc;
    int w = 0;
    int h = 0;
};

std::unordered_map<DWORD, std::wstring> g_proc_cache;

std::wstring proc_name(DWORD pid) {
    auto it = g_proc_cache.find(pid);
    if (it != g_proc_cache.end()) return it->second;
    std::wstring name;
    HANDLE p = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pid);
    if (p) {
        wchar_t buf[1024];
        DWORD n = (DWORD)(sizeof(buf) / sizeof(buf[0]));
        if (QueryFullProcessImageNameW(p, 0, buf, &n)) {
            std::wstring full(buf, n);
            size_t pos = full.find_last_of(L"\\/");
            name = (pos == std::wstring::npos) ? full : full.substr(pos + 1);
        }
        CloseHandle(p);
    }
    g_proc_cache.emplace(pid, name);
    return name;
}

bool is_own_pid(DWORD pid) {
    return pid == GetCurrentProcessId();
}

void get_class_title(HWND hwnd, std::wstring& cls, std::wstring& title) {
    wchar_t buf[512];
    int n = GetClassNameW(hwnd, buf, (int)(sizeof(buf) / sizeof(buf[0])));
    cls.assign(buf, n > 0 ? (size_t)n : 0);
    n = GetWindowTextW(hwnd, buf, (int)(sizeof(buf) / sizeof(buf[0])));
    title.assign(buf, n > 0 ? (size_t)n : 0);
}

struct EnumCtx {
    std::unordered_set<HWND>* seen = nullptr;
    std::vector<WinInfo>* out = nullptr;
    bool add_new = false;
};

BOOL CALLBACK enum_visible_proc(HWND hwnd, LPARAM lp) {
    EnumCtx* ctx = reinterpret_cast<EnumCtx*>(lp);
    if (!IsWindowVisible(hwnd)) return TRUE;
    std::wstring cls, title;
    get_class_title(hwnd, cls, title);
    if (cls.empty()) return TRUE;
    if (ctx->seen->find(hwnd) != ctx->seen->end()) return TRUE;
    ctx->seen->insert(hwnd);
    if (!ctx->add_new || !ctx->out) return TRUE;
    DWORD pid = 0;
    GetWindowThreadProcessId(hwnd, &pid);
    RECT rc{};
    GetWindowRect(hwnd, &rc);
    int w = rc.right - rc.left;
    int h = rc.bottom - rc.top;
    if (w <= 0 || h <= 0) return TRUE;
    WinInfo info;
    info.hwnd = hwnd;
    info.cls = cls;
    info.title = title;
    info.pid = pid;
    info.proc = proc_name(pid);
    info.w = w;
    info.h = h;
    ctx->out->push_back(std::move(info));
    return TRUE;
}

std::unordered_set<HWND> snapshot_visible() {
    std::unordered_set<HWND> seen;
    seen.reserve(256);
    EnumCtx ctx;
    ctx.seen = &seen;
    ctx.out = nullptr;
    ctx.add_new = false;
    EnumWindows(enum_visible_proc, (LPARAM)&ctx);
    return seen;
}

void collect_new_visible(std::unordered_set<HWND>& seen, std::vector<WinInfo>& out_list) {
    EnumCtx ctx;
    ctx.seen = &seen;
    ctx.out = &out_list;
    ctx.add_new = true;
    EnumWindows(enum_visible_proc, (LPARAM)&ctx);
}

// Windows 11 volume OSD: hosted by ShellExperienceHost.exe as a XAML popup / CoreWindow.
// The class checks are a fallback for processes whose image name cannot be queried.
bool looks_like_osd(const WinInfo& info) {
    std::wstring p = lower_w(info.proc);
    std::wstring c = lower_w(info.cls);
    if (p.find(L"shellexperiencehost") != std::wstring::npos) return true;
    if (p.find(L"surface") != std::wstring::npos && c.find(L"osd") != std::wstring::npos) return true;
    if (c.find(L"xaml_windowedpopupclass") != std::wstring::npos) return true;
    if (c.find(L"windows.ui.core.corewindow") != std::wstring::npos) return true;
    if (c.find(L"volumeosd") != std::wstring::npos || c.find(L"volume_osd") != std::wstring::npos) return true;
    return false;
}

std::string window_line(const char* group, const WinInfo& info) {
    std::string s = "window group=";
    s += group;
    s += " class=" + quote_utf8(info.cls);
    s += " title=" + quote_utf8(info.title);
    s += " process=" + quote_utf8(info.proc);
    s += " pid=" + std::to_string((unsigned long)info.pid);
    s += " w=" + std::to_string(info.w);
    s += " h=" + std::to_string(info.h);
    s += std::string(" osd=") + (looks_like_osd(info) ? "1" : "0");
    return s;
}

// ---------------------------------------------------------------------------
// injection
// ---------------------------------------------------------------------------

bool send_volume_key(WORD vk) {
    INPUT in[2];
    std::memset(in, 0, sizeof(in));
    WORD scan = (WORD)MapVirtualKeyW(vk, MAPVK_VK_TO_VSC);
    in[0].type = INPUT_KEYBOARD;
    in[0].ki.wVk = vk;
    in[0].ki.wScan = scan;
    in[0].ki.dwFlags = KEYEVENTF_EXTENDEDKEY;
    in[1] = in[0];
    in[1].ki.dwFlags = KEYEVENTF_EXTENDEDKEY | KEYEVENTF_KEYUP;
    UINT n = SendInput(2, in, sizeof(INPUT));
    return n == 2;
}

// ---------------------------------------------------------------------------
// observation loop
// ---------------------------------------------------------------------------

struct ObserveResult {
    std::vector<WinInfo> windows;
    int osd_count = 0;
    int our_adjust_count = 0;
    double expected_delta = 0.0;
    double vol_after = -1.0;
    std::vector<HWND> osd_hwnds;
};

// Pump the thread message queue (hook -> WM_APP_VOLKEY), apply our own volume step when the
// hook swallowed a volume key, and poll top-level windows every ~8 ms.
ObserveResult observe(int duration_ms, VolumeGuard& audio, std::unordered_set<HWND>& seen,
                      const char* group, bool handle_keys) {
    ObserveResult r;
    const DWORD start = GetTickCount();
    DWORD last_enum = 0;
    while (true) {
        const DWORD now = GetTickCount();
        if ((int)(now - start) >= duration_ms) break;
        MSG msg;
        while (PeekMessageW(&msg, nullptr, 0, 0, PM_REMOVE)) {
            if (msg.message == WM_APP_VOLKEY && handle_keys && audio.vol) {
                const int vk = (int)msg.wParam;
                const double cur = audio.read_scalar();
                double delta = 0.0;
                if (vk == VK_VOLUME_UP) delta = (cur >= 1.0 - VOL_STEP / 2.0) ? -VOL_STEP : VOL_STEP;
                else if (vk == VK_VOLUME_DOWN) delta = (cur <= VOL_STEP / 2.0) ? VOL_STEP : -VOL_STEP;
                if (delta != 0.0) {
                    const double target = std::min(1.0, std::max(0.0, cur + delta));
                    const bool ok = audio.set_scalar(target);
                    r.our_adjust_count += 1;
                    r.expected_delta += delta;
                    char line[160];
                    std::snprintf(line, sizeof(line), "our_adjust vk=0x%02X delta=%.3f from=%.3f to=%.3f ok=%d",
                                  (unsigned)vk, delta, cur, target, ok ? 1 : 0);
                    out(line);
                }
            } else {
                TranslateMessage(&msg);
                DispatchMessageW(&msg);
            }
        }
        if (last_enum == 0 || (now - last_enum) >= 8) {
            last_enum = now;
            std::vector<WinInfo> added;
            collect_new_visible(seen, added);
            for (auto& w : added) {
                out(window_line(group, w));
                if (looks_like_osd(w)) {
                    r.osd_count += 1;
                    r.osd_hwnds.push_back(w.hwnd);
                }
                r.windows.push_back(std::move(w));
            }
        }
        Sleep(2);
    }
    // one final sweep so a window that flashed right before the deadline is still logged
    {
        std::vector<WinInfo> added;
        collect_new_visible(seen, added);
        for (auto& w : added) {
            out(window_line(group, w));
            if (looks_like_osd(w)) {
                r.osd_count += 1;
                r.osd_hwnds.push_back(w.hwnd);
            }
            r.windows.push_back(std::move(w));
        }
    }
    r.vol_after = audio.read_scalar();
    return r;
}

// Wait at least min_ms and until every baseline OSD window has hidden/closed, capped at max_ms.
void wait_osd_gone(const std::vector<HWND>& osd_hwnds, int min_ms, int max_ms) {
    const DWORD start = GetTickCount();
    while (true) {
        const DWORD elapsed = GetTickCount() - start;
        if ((int)elapsed >= max_ms) break;
        if ((int)elapsed >= min_ms) {
            bool any_visible = false;
            for (HWND h : osd_hwnds) {
                if (h && IsWindow(h) && IsWindowVisible(h)) {
                    any_visible = true;
                    break;
                }
            }
            if (!any_visible) {
                // small settle so a fade-out is complete
                Sleep(120);
                break;
            }
        }
        Sleep(40);
    }
}

} // namespace

int main() {
    SetConsoleOutputCP(CP_UTF8);
    const DWORD t_start = GetTickCount();
    MSG msg;
    PeekMessageW(&msg, nullptr, WM_USER, WM_USER, PM_NOREMOVE);
    g_main_tid.store(GetCurrentThreadId(), std::memory_order_relaxed);

    out("probe_volume_osd: X-04 M3 spike (WH_KEYBOARD_LL swallow vs Windows 11 volume OSD)");

    HRESULT cohr = CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED);
    if (FAILED(cohr)) {
        out("error=CoInitializeEx failed");
        return 4;
    }

    VolumeGuard audio;
    if (!audio.open()) {
        out("error=no default render endpoint / IAudioEndpointVolume unavailable");
        CoUninitialize();
        return 4;
    }
    out("orig_scalar=" + f3(audio.orig_scalar) + " orig_mute=" + std::to_string((int)audio.orig_mute));

    if (!install_hook()) {
        out("hook_ok=0");
        out("restored=" + std::to_string(audio.restore() ? 1 : 0));
        audio.vol->Release();
        audio.vol = nullptr;
        CoUninitialize();
        return 4;
    }
    out("hook_ok=1");

    bool ok = true;

    // ---------------- Group A: baseline (hook does not swallow) ----------------
    g_swallow.store(0, std::memory_order_relaxed);
    Sleep(60);
    double a_before = audio.read_scalar();
    auto seen_a = snapshot_visible();
    bool sent_a = send_volume_key(VK_VOLUME_DOWN);
    out(std::string("group=A swallow=0 vk=VK_VOLUME_DOWN duration_ms=800 send_ok=") + (sent_a ? "1" : "0"));
    ObserveResult ra = observe(800, audio, seen_a, "A", false);
    const double a_after = ra.vol_after;
    const int baseline_osd = ra.osd_count > 0 ? 1 : 0;
    out("groupA_vol_before=" + f3(a_before) + " groupA_vol_after=" + f3(a_after)
        + " groupA_delta=" + f3(a_after - a_before) + " groupA_osd_windows=" + std::to_string(ra.osd_count));
    out("baseline_osd=" + std::to_string(baseline_osd));
    if (!sent_a) ok = false;

    // Restore the original volume right after group A, then wait for the OSD to disappear
    // (at least 2 s gap, up to 5 s) so group B starts from a clean slate.
    bool restore_a = audio.restore();
    out(std::string("groupA_restore=") + (restore_a ? "1" : "0"));
    wait_osd_gone(ra.osd_hwnds, 2100, 5000);
    Sleep(80);

    // ---------------- Group B: hook swallows, probe adjusts Core Audio ----------------
    g_swallow.store(1, std::memory_order_relaxed);
    Sleep(120);
    double b_before = audio.read_scalar();
    const LONG swallowed_before = g_swallowed_down.load(std::memory_order_relaxed);
    auto seen_b = snapshot_visible();
    bool sent_b = send_volume_key(VK_VOLUME_UP);
    out(std::string("group=B swallow=1 vk=VK_VOLUME_UP duration_ms=1500 send_ok=") + (sent_b ? "1" : "0"));
    ObserveResult rb = observe(1500, audio, seen_b, "B", true);
    g_swallow.store(0, std::memory_order_relaxed);
    const double b_after = rb.vol_after;
    const LONG swallowed_down = g_swallowed_down.load(std::memory_order_relaxed) - swallowed_before;
    const double expected_after = std::min(1.0, std::max(0.0, b_before + rb.expected_delta));
    const double actual_delta = b_after - b_before;
    const double native_extra = actual_delta - rb.expected_delta;
    const bool our_audio_changed = rb.our_adjust_count > 0 && std::fabs(actual_delta - rb.expected_delta) <= VOL_TOL
        && std::fabs(b_after - expected_after) <= VOL_TOL;
    const int suppressed_osd = rb.osd_count > 0 ? 1 : 0;
    out("groupB_vol_before=" + f3(b_before) + " groupB_vol_after=" + f3(b_after)
        + " groupB_expected_delta=" + f3(rb.expected_delta) + " groupB_actual_delta=" + f3(actual_delta)
        + " groupB_native_extra=" + f3(native_extra) + " groupB_osd_windows=" + std::to_string(rb.osd_count));
    out("swallowed_down=" + std::to_string((long)swallowed_down) + " swallowed_up="
        + std::to_string((long)g_swallowed_up.load(std::memory_order_relaxed))
        + " our_adjust_count=" + std::to_string(rb.our_adjust_count));
    out("suppressed_osd=" + std::to_string(suppressed_osd));
    out("our_audio_changed=" + std::to_string(our_audio_changed ? 1 : 0));
    if (!sent_b) ok = false;

    // ---------------- final restore + verify ----------------
    g_swallow.store(0, std::memory_order_relaxed);
    bool restore_final = audio.restore();
    const double final_scalar = audio.read_scalar();
    const int final_mute = (int)audio.read_mute();
    const bool restored_ok = restore_final && std::fabs(final_scalar - audio.orig_scalar) <= VOL_TOL
        && final_mute == (int)audio.orig_mute;
    out("restored=" + std::to_string(restored_ok ? 1 : 0) + " orig_scalar=" + f3(audio.orig_scalar)
        + " final_scalar=" + f3(final_scalar) + " orig_mute=" + std::to_string((int)audio.orig_mute)
        + " final_mute=" + std::to_string(final_mute));
    const DWORD elapsed = GetTickCount() - t_start;
    out("elapsed_ms=" + std::to_string((unsigned long)elapsed));

    uninstall_hook();
    // Release explicitly before CoUninitialize (the guard destructor still runs afterwards).
    audio.vol->Release();
    audio.vol = nullptr;
    CoUninitialize();

    if (!restored_ok) return 3;
    if (!ok) return 2;
    return 0;
}
