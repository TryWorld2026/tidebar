// PRD-ID: C-02
// Media control + audio peak for the media capsule.
//
// GSMTC (Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager) supplies the
// current system media session: title / artist / album, playback status, timeline (position and
// duration) and transport commands. State is cached here; tb_media_poll() refreshes the cache and
// reports whether anything the UI draws changed. Core Audio's IAudioMeterInformation on the
// default render endpoint supplies the output peak level used to drive the waveform bars.
//
// ABI: plain C exports, UTF-8 in/out, never throws across the boundary.

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif

#include <cstdint>
#include <cstddef>
#include <yvals_core.h>
#include <algorithm>
#include <memory>
#include <string>
#pragma push_macro("_HAS_CXX20")
#undef _HAS_CXX20
#define _HAS_CXX20 0
#include <chrono>
#include <cwchar>
#include <cstring>
#pragma pop_macro("_HAS_CXX20")

#include "native.h"

#include <objbase.h>
#include <mmdeviceapi.h>
#include <endpointvolume.h>

#include <version>
#ifdef __cpp_lib_format
#undef __cpp_lib_format
#endif
#include <winrt/base.h>
#include <winrt/Windows.Foundation.h>
#include <winrt/Windows.Foundation.Collections.h>
#include <winrt/Windows.Media.h>
#include <winrt/Windows.Media.Control.h>

namespace {

using ManagerT = winrt::Windows::Media::Control::GlobalSystemMediaTransportControlsSessionManager;
using SessionT = winrt::Windows::Media::Control::GlobalSystemMediaTransportControlsSession;
using PlayStatusT = winrt::Windows::Media::Control::GlobalSystemMediaTransportControlsSessionPlaybackStatus;

constexpr size_t kMaxChars = 512; // per title/artist/album field, UTF-16 units

// ---------------------------------------------------------------------------
// Cross-thread cache guard
// ---------------------------------------------------------------------------

struct SrwGuard {
    SRWLOCK* lock;
    explicit SrwGuard(SRWLOCK* l) : lock(l) { AcquireSRWLockExclusive(lock); }
    ~SrwGuard() { ReleaseSRWLockExclusive(lock); }
    SrwGuard(const SrwGuard&) = delete;
    SrwGuard& operator=(const SrwGuard&) = delete;
};

SRWLOCK g_lock = SRWLOCK_INIT;

// Wrapper because C++/WinRT's projected types delete operator new. The heap instance is
// intentionally leaked at process exit (its destructor would run after WinRT teardown).
struct MgrHolder {
    ManagerT mgr;
    explicit MgrHolder(ManagerT const& m) : mgr(m) {}
};
MgrHolder* g_mgr = nullptr;

int32_t g_status = 0; // 0 none, 1 stopped/closed, 2 playing, 3 paused, 4 changing
wchar_t g_title[kMaxChars] = {};
int32_t g_title_len = 0;
wchar_t g_artist[kMaxChars] = {};
int32_t g_artist_len = 0;
wchar_t g_album[kMaxChars] = {};
int32_t g_album_len = 0;
int64_t g_pos_ms = 0;
int64_t g_dur_ms = 0;
ULONGLONG g_sample_tick64 = 0;

thread_local bool g_winrt_ready = false;

// Joins the thread apartment once. Already-initialized threads (the host calls
// winrt::init_apartment(multi_threaded) in comp_host.cpp, or a STA caller) are accepted as-is.
void ensure_winrt() {
    if (g_winrt_ready) return;
    try {
        winrt::init_apartment(winrt::apartment_type::multi_threaded);
    } catch (winrt::hresult_error const&) {
        // RPC_E_CHANGED_MODE and friends: the thread already has an apartment; WinRT is usable.
    } catch (...) {
    }
    g_winrt_ready = true;
}

ManagerT manager_copy() {
    ManagerT m{nullptr};
    {
        SrwGuard g(&g_lock);
        if (g_mgr) m = g_mgr->mgr;
    }
    return m;
}

// Requests a fresh session manager, installs it as the cache and returns a local copy.
ManagerT request_manager() {
    try {
        ManagerT m = ManagerT::RequestAsync().get();
        if (!m) return nullptr;
        MgrHolder* created = nullptr;
        try {
            created = new MgrHolder(m);
        } catch (...) {
            return m;
        }
        MgrHolder* replaced = nullptr;
        {
            SrwGuard g(&g_lock);
            replaced = g_mgr;
            g_mgr = created;
        }
        if (replaced) delete replaced;
        return m;
    } catch (...) {
        return nullptr;
    }
}

ManagerT ensure_manager() {
    ManagerT m = manager_copy();
    if (!m) m = request_manager();
    return m;
}

int store_wide(wchar_t* dst, size_t cap, winrt::hstring const& s) {
    size_t n = s.size();
    if (n >= cap) n = cap - 1;
    if (n > 0) std::memcpy(dst, s.c_str(), n * sizeof(wchar_t));
    dst[n] = L'\0';
    return static_cast<int>(n);
}

int32_t map_status(PlayStatusT st) {
    switch (st) {
    case PlayStatusT::Playing: return 2;
    case PlayStatusT::Paused: return 3;
    case PlayStatusT::Changing: return 4;
    case PlayStatusT::Closed:
    case PlayStatusT::Stopped:
    case PlayStatusT::Opened:
        return 1;
    default:
        return 1;
    }
}

int64_t time_span_ms(winrt::Windows::Foundation::TimeSpan const& ts) {
    return static_cast<int64_t>(ts.count() / 10000); // 100 ns ticks -> ms
}

struct PollResult {
    bool have = false;
    bool update_props = false;
    bool update_timeline = false;
    int32_t status = 0;
    int64_t pos_ms = 0;
    int64_t dur_ms = 0;
    int32_t title_len = 0;
    int32_t artist_len = 0;
    int32_t album_len = 0;
    wchar_t title[kMaxChars] = {};
    wchar_t artist[kMaxChars] = {};
    wchar_t album[kMaxChars] = {};
};

PollResult read_session(SessionT const& session) {
    PollResult r;
    r.have = true;

    // Playback status.
    r.status = 1;
    try {
        r.status = map_status(session.GetPlaybackInfo().PlaybackStatus());
    } catch (...) {
        r.status = 1;
    }

    // Timeline: duration is endTime - startTime; position is relative to 0 (some sources
    // carry a non-zero start offset, so shift the raw position by it).
    try {
        auto const tl = session.GetTimelineProperties();
        int64_t start = time_span_ms(tl.StartTime());
        int64_t end = time_span_ms(tl.EndTime());
        int64_t pos = time_span_ms(tl.Position());
        int64_t dur = end - start;
        if (dur < 0) dur = 0;
        if (pos < 0) pos = 0;
        if (dur > 0 && pos > dur) pos = dur;
        r.pos_ms = pos;
        r.dur_ms = dur;
        r.update_timeline = true;
    } catch (...) {
        r.update_timeline = false;
    }

    // Track metadata (asynchronous WinRT call, blocked on completion).
    try {
        auto props = session.TryGetMediaPropertiesAsync().get();
        if (props) {
            r.title_len = store_wide(r.title, kMaxChars, props.Title());
            r.artist_len = store_wide(r.artist, kMaxChars, props.Artist());
            r.album_len = store_wide(r.album, kMaxChars, props.AlbumTitle());
            r.update_props = true;
        }
    } catch (...) {
        r.update_props = false;
    }
    return r;
}

// Reads the current session, refreshing the manager once when the session has closed.
SessionT current_session(ManagerT& mgr) {
    SessionT session{nullptr};
    for (int attempt = 0; attempt < 2; ++attempt) {
        SessionT cur{nullptr};
        try {
            cur = mgr.GetCurrentSession();
        } catch (...) {
            cur = nullptr;
        }
        bool closed = false;
        if (cur) {
            try {
                closed = cur.GetPlaybackInfo().PlaybackStatus() == PlayStatusT::Closed;
            } catch (...) {
                closed = true;
            }
        }
        session = cur;
        bool stale = (!cur) || closed;
        if (stale && attempt == 0) {
            ManagerT fresh = request_manager();
            if (!fresh) break;
            mgr = fresh;
            continue;
        }
        break;
    }
    return session;
}

int32_t apply_and_diff(PollResult const& r) {
    int32_t changed = 0;
    SrwGuard g(&g_lock);

    int32_t new_status = r.have ? r.status : 0;
    if (g_status != new_status) changed = 1;
    g_status = new_status;

    if (!r.have) {
        if (g_title_len != 0 || g_artist_len != 0 || g_album_len != 0) changed = 1;
        g_title[0] = L'\0';
        g_artist[0] = L'\0';
        g_album[0] = L'\0';
        g_title_len = 0;
        g_artist_len = 0;
        g_album_len = 0;
        if (g_pos_ms != 0 || g_dur_ms != 0) changed = 1;
        g_pos_ms = 0;
        g_dur_ms = 0;
        g_sample_tick64 = GetTickCount64();
        return changed;
    }

    if (r.update_timeline) {
        if (g_pos_ms != r.pos_ms || g_dur_ms != r.dur_ms) changed = 1;
        g_pos_ms = r.pos_ms;
        g_dur_ms = r.dur_ms;
        g_sample_tick64 = GetTickCount64();
    }
    if (r.update_props) {
        if (g_title_len != r.title_len || g_artist_len != r.artist_len || g_album_len != r.album_len ||
            std::wcscmp(g_title, r.title) != 0 || std::wcscmp(g_artist, r.artist) != 0 ||
            std::wcscmp(g_album, r.album) != 0) {
            changed = 1;
        }
        std::memcpy(g_title, r.title, sizeof(g_title));
        std::memcpy(g_artist, r.artist, sizeof(g_artist));
        std::memcpy(g_album, r.album, sizeof(g_album));
        g_title_len = r.title_len;
        g_artist_len = r.artist_len;
        g_album_len = r.album_len;
    }
    return changed;
}

// UTF-8 out buffer helper: returns the full UTF-8 byte length, copies as much as fits in
// `cap` bytes (never splitting a multi-byte sequence) and NUL-terminates when cap > 0.
int32_t write_utf8(wchar_t const* wide, int32_t wide_len, uint8_t* out, size_t cap) {
    if (wide_len <= 0 || wide[0] == L'\0') {
        if (out && cap > 0) out[0] = 0;
        return 0;
    }
    char tmp[kMaxChars * 3 + 16];
    int bytes = WideCharToMultiByte(CP_UTF8, 0, wide, wide_len, tmp, static_cast<int>(sizeof(tmp)), nullptr, nullptr);
    if (bytes <= 0) {
        if (out && cap > 0) out[0] = 0;
        return 0;
    }
    if (static_cast<size_t>(bytes) > sizeof(tmp)) bytes = static_cast<int>(sizeof(tmp));
    if (out && cap > 0) {
        size_t n = static_cast<size_t>(bytes);
        if (n > cap - 1) {
            n = cap - 1;
            // Back off to a UTF-8 lead byte so we never emit a partial code point.
            while (n > 0 && (static_cast<uint8_t>(tmp[n]) & 0xC0) == 0x80) n--;
        }
        if (n > 0) std::memcpy(out, tmp, n);
        out[n] = 0;
    }
    return bytes;
}

// ---------------------------------------------------------------------------
// Core Audio peak meter (thread-local cache; device switch re-checked every 2 s)
// ---------------------------------------------------------------------------

struct PeakSlot {
    IMMDeviceEnumerator* enumerator;
    IMMDevice* device;
    IAudioMeterInformation* meter;
    ULONGLONG last_check;
};

thread_local PeakSlot t_peak = {nullptr, nullptr, nullptr, 0};
thread_local bool t_com_done = false;

void ensure_com() {
    if (t_com_done) return;
    // S_OK / S_FALSE: we joined an apartment. RPC_E_CHANGED_MODE: already in an STA; COM
    // objects can still be created there. Either way the flag prevents repeated calls.
    HRESULT hr = CoInitializeEx(nullptr, COINIT_MULTITHREADED | COINIT_DISABLE_OLE1DDE);
    (void)hr;
    t_com_done = true;
}

void release_meter(PeakSlot& s) {
    if (s.meter) {
        s.meter->Release();
        s.meter = nullptr;
    }
    if (s.device) {
        s.device->Release();
        s.device = nullptr;
    }
}

} // namespace

extern "C" {

__declspec(dllexport) int32_t tb_media_poll() {
    try {
        ensure_winrt();
        ManagerT mgr = ensure_manager();
        if (!mgr) {
            PollResult none;
            return apply_and_diff(none);
        }
        SessionT session = current_session(mgr);
        if (!session) {
            PollResult none;
            return apply_and_diff(none);
        }
        PollResult r = read_session(session);
        return apply_and_diff(r);
    } catch (...) {
        return 0;
    }
}

__declspec(dllexport) int32_t tb_media_status() {
    SrwGuard g(&g_lock);
    return g_status;
}

__declspec(dllexport) int32_t tb_media_title(uint8_t* out, size_t cap) {
    wchar_t buf[kMaxChars];
    int32_t len = 0;
    {
        SrwGuard g(&g_lock);
        std::memcpy(buf, g_title, sizeof(buf));
        len = g_title_len;
    }
    return write_utf8(buf, len, out, cap);
}

__declspec(dllexport) int32_t tb_media_artist(uint8_t* out, size_t cap) {
    wchar_t buf[kMaxChars];
    int32_t len = 0;
    {
        SrwGuard g(&g_lock);
        std::memcpy(buf, g_artist, sizeof(buf));
        len = g_artist_len;
    }
    return write_utf8(buf, len, out, cap);
}

__declspec(dllexport) int32_t tb_media_album(uint8_t* out, size_t cap) {
    wchar_t buf[kMaxChars];
    int32_t len = 0;
    {
        SrwGuard g(&g_lock);
        std::memcpy(buf, g_album, sizeof(buf));
        len = g_album_len;
    }
    return write_utf8(buf, len, out, cap);
}

__declspec(dllexport) int32_t tb_media_control(int32_t cmd) {
    if (cmd < 0 || cmd > 4) return 0;
    try {
        ensure_winrt();
        ManagerT mgr = ensure_manager();
        if (!mgr) return 0;
        SessionT session = current_session(mgr);
        if (!session) return 0;
        bool ok = false;
        switch (cmd) {
        case 0: ok = session.TryPlayAsync().get(); break;
        case 1: ok = session.TryPauseAsync().get(); break;
        case 2: ok = session.TryTogglePlayPauseAsync().get(); break;
        case 3: ok = session.TrySkipNextAsync().get(); break;
        case 4: ok = session.TrySkipPreviousAsync().get(); break;
        default: return 0;
        }
        return ok ? 1 : 0;
    } catch (...) {
        return 0;
    }
}

__declspec(dllexport) int64_t tb_media_pos_ms() {
    SrwGuard g(&g_lock);
    int64_t pos = g_pos_ms;
    if (g_status == 2 && g_dur_ms > 0) {
        ULONGLONG now = GetTickCount64();
        ULONGLONG dt = now >= g_sample_tick64 ? now - g_sample_tick64 : 0;
        if (dt > 5000) dt = 5000; // a stalled poll must not make the bar jump
        pos += static_cast<int64_t>(dt);
        if (pos > g_dur_ms) pos = g_dur_ms;
    }
    if (pos < 0) pos = 0;
    return pos;
}

__declspec(dllexport) int64_t tb_media_dur_ms() {
    SrwGuard g(&g_lock);
    return g_dur_ms < 0 ? 0 : g_dur_ms;
}

__declspec(dllexport) int32_t tb_media_peak() {
    try {
        ensure_com();
        PeakSlot& s = t_peak;
        ULONGLONG now = GetTickCount64();

        if (!s.enumerator) {
            IMMDeviceEnumerator* en = nullptr;
            HRESULT hr = CoCreateInstance(__uuidof(MMDeviceEnumerator), nullptr, CLSCTX_ALL,
                                          __uuidof(IMMDeviceEnumerator), reinterpret_cast<void**>(&en));
            if (FAILED(hr) || !en) return 0;
            s.enumerator = en;
            s.device = nullptr;
            s.meter = nullptr;
            s.last_check = 0;
        }

        if (!s.device || !s.meter || now - s.last_check >= 2000) {
            IMMDevice* dev = nullptr;
            HRESULT hr = s.enumerator->GetDefaultAudioEndpoint(eRender, eConsole, &dev);
            s.last_check = now;
            if (FAILED(hr) || !dev) {
                release_meter(s);
                return 0;
            }
            bool same = false;
            if (s.device) {
                LPWSTR old_id = nullptr;
                LPWSTR new_id = nullptr;
                if (SUCCEEDED(s.device->GetId(&old_id)) && SUCCEEDED(dev->GetId(&new_id)) && old_id && new_id) {
                    same = std::wcscmp(old_id, new_id) == 0;
                }
                if (old_id) CoTaskMemFree(old_id);
                if (new_id) CoTaskMemFree(new_id);
            }
            if (same) {
                dev->Release();
            } else {
                IAudioMeterInformation* meter = nullptr;
                hr = dev->Activate(__uuidof(IAudioMeterInformation), CLSCTX_ALL, nullptr,
                                   reinterpret_cast<void**>(&meter));
                if (FAILED(hr) || !meter) {
                    dev->Release();
                    release_meter(s);
                    return 0;
                }
                release_meter(s);
                s.device = dev;
                s.meter = meter;
            }
        }

        if (!s.meter) return 0;
        float peak = 0.0f;
        if (FAILED(s.meter->GetPeakValue(&peak))) return 0;
        if (!(peak > 0.0f)) return 0; // also rejects NaN
        if (peak > 1.0f) peak = 1.0f;
        int32_t v = static_cast<int32_t>(peak * 1000.0f + 0.5f);
        if (v < 0) v = 0;
        if (v > 1000) v = 1000;
        return v;
    } catch (...) {
        return 0;
    }
}

} // extern "C"
