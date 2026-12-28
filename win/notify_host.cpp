// PRD-ID: C-04
// Notification center host (WinRT Windows.UI.Notifications.Management.UserNotificationListener).
//
// Reads the user's current Action Center toasts (app display name, title, body text, creation
// time, notification id) into a small in-memory cache and exposes them over a plain C ABI
// (`tb_notify_*`). Also exposes the access-status flow (GetAccessStatus / one-shot async
// RequestAccessAsync), best-effort single/all dismiss, and the Windows notification settings
// deep link as the honest degradation path when access is not granted.
//
// Privacy: notification text lives only in this process's memory. Nothing is written to disk or
// logged. See docs/verify/spikes/notify.md for the measured behaviour and its limits.
//
// ABI: plain C exports, UTF-8 out-buffers, never throws across the boundary. All exports are
// safe to call when Explorer/WinRT/the listener is unavailable (they return 0 / -1).
// Threading: call from the UI thread (COM/WinRT apartment initialized on demand, existing
// STA/MTA reused). The cache is guarded by an SRWLOCK; tb_notify_poll blocks for the
// GetNotificationsAsync round trip (~180 ms measured), so never call it inside a render frame.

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

#include <objbase.h>
#include <shellapi.h>

#include <version>
#ifdef __cpp_lib_format
#undef __cpp_lib_format
#endif
#include <winrt/base.h>
#include <winrt/Windows.ApplicationModel.h>
#include <winrt/Windows.Foundation.h>
#include <winrt/Windows.Foundation.Collections.h>
#include <winrt/Windows.UI.Notifications.h>
#include <winrt/Windows.UI.Notifications.Management.h>

namespace {

using ListenerT = winrt::Windows::UI::Notifications::Management::UserNotificationListener;
using AccessT = winrt::Windows::UI::Notifications::Management::UserNotificationListenerAccessStatus;
using RequestOpT = winrt::Windows::Foundation::IAsyncOperation<AccessT>;
using DateTimeT = winrt::Windows::Foundation::DateTime;
using KindsT = winrt::Windows::UI::Notifications::NotificationKinds;

constexpr int32_t kMaxItems = 32;
constexpr size_t kAppChars = 128;
constexpr size_t kTitleChars = 256;
constexpr size_t kBodyChars = 768;

// 1601-01-01 -> 1970-01-01 in milliseconds (DateTime is 100 ns ticks since 1601).
constexpr int64_t kWinEpochToUnixMs = 11644473600000LL;

struct Entry {
    wchar_t app[kAppChars];
    wchar_t title[kTitleChars];
    wchar_t body[kBodyChars];
    int32_t app_len;
    int32_t title_len;
    int32_t body_len;
    uint32_t id;
    int64_t time_ms;
};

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
Entry g_items[kMaxItems];
int32_t g_count = 0;
int32_t g_status_cache = -1; // last observed access status (0 Unspecified, 1 Allowed, 2 Denied)

// C++/WinRT projected types delete operator new, so heap holders wrap them; the holders are
// intentionally leaked at process exit (their destructors would run after WinRT teardown).
struct ListenerHolder {
    ListenerT listener;
    explicit ListenerHolder(ListenerT const& l) : listener(l) {}
};
ListenerHolder* g_listener = nullptr;

struct RequestHolder {
    RequestOpT op;
    explicit RequestHolder(RequestOpT const& o) : op(o) {}
};
RequestHolder* g_request = nullptr; // in-flight or last RequestAccessAsync (never re-created while set)

thread_local bool t_winrt_ready = false;

// Joins the thread apartment once. Already-initialized threads (the host calls
// winrt::init_apartment(multi_threaded) in comp_host.cpp, or a STA caller) are accepted as-is.
void ensure_winrt() {
    if (t_winrt_ready) return;
    try {
        winrt::init_apartment(winrt::apartment_type::multi_threaded);
    } catch (winrt::hresult_error const&) {
        // RPC_E_CHANGED_MODE and friends: the thread already has an apartment; WinRT is usable.
    } catch (...) {
    }
    t_winrt_ready = true;
}

int store_wide(wchar_t* dst, size_t cap, winrt::hstring const& s) {
    if (cap == 0) return 0;
    size_t n = s.size();
    if (n >= cap) n = cap - 1;
    if (n > 0) std::memcpy(dst, s.c_str(), n * sizeof(wchar_t));
    dst[n] = L'\0';
    return static_cast<int>(n);
}

// Appends `s` to dst (already NUL-terminated) separated by one space when len > 0.
void append_wide(wchar_t* dst, size_t cap, int& len, winrt::hstring const& s, bool space) {
    if (cap == 0 || s.size() == 0) return;
    size_t l = len < 0 ? 0 : static_cast<size_t>(len);
    if (space && l > 0 && l + 1 < cap) {
        dst[l++] = L' ';
    }
    size_t n = s.size();
    if (l + n >= cap) n = (cap - 1) - l;
    if (n > 0 && n <= s.size()) {
        std::memcpy(dst + l, s.c_str(), n * sizeof(wchar_t));
        l += n;
    }
    dst[l] = L'\0';
    len = static_cast<int>(l);
}

// UTF-8 out buffer helper (same contract as tb_media_title): returns the full UTF-8 byte
// length, copies as much as fits in `cap - 1` bytes (never splitting a multi-byte sequence)
// and NUL-terminates when cap > 0.
int32_t write_utf8(wchar_t const* wide, int32_t wide_len, uint8_t* out, size_t cap) {
    if (wide_len <= 0 || wide[0] == L'\0') {
        if (out && cap > 0) out[0] = 0;
        return 0;
    }
    char tmp[kBodyChars * 3 + 16];
    int bytes = WideCharToMultiByte(CP_UTF8, 0, wide, wide_len, tmp, static_cast<int>(sizeof(tmp)),
                                    nullptr, nullptr);
    if (bytes <= 0) {
        if (out && cap > 0) out[0] = 0;
        return 0;
    }
    if (static_cast<size_t>(bytes) > sizeof(tmp)) bytes = static_cast<int>(sizeof(tmp));
    if (out && cap > 0) {
        size_t n = static_cast<size_t>(bytes);
        if (n > cap - 1) {
            n = cap - 1;
            while (n > 0 && (static_cast<uint8_t>(tmp[n]) & 0xC0) == 0x80) n--;
        }
        if (n > 0) std::memcpy(out, tmp, n);
        out[n] = 0;
    }
    return bytes;
}

void clear_cache() {
    SrwGuard g(&g_lock);
    g_count = 0;
}

// Returns the cached listener, creating it on first successful use. nullptr when the listener
// is unavailable (e.g. no shell/Explorer session).
ListenerT get_listener() {
    if (g_listener) return g_listener->listener;
    ensure_winrt();
    try {
        ListenerT l = ListenerT::Current();
        if (!l) return nullptr;
        ListenerHolder* h = nullptr;
        try {
            h = new ListenerHolder(l);
        } catch (...) {
            return l;
        }
        g_listener = h;
        return l;
    } catch (...) {
        return nullptr;
    }
}

// 0 Unspecified, 1 Allowed, 2 Denied; -1 when the listener is unavailable or the read fails
// with no previous value.
int32_t read_status(ListenerT const& l) {
    if (!l) return -1;
    try {
        int32_t v = static_cast<int32_t>(l.GetAccessStatus());
        if (v < 0 || v > 2) {
            // Unknown future enum value: report unavailable rather than guessing.
            return -1;
        }
        SrwGuard g(&g_lock);
        g_status_cache = v;
        return v;
    } catch (...) {
        SrwGuard g(&g_lock);
        return g_status_cache;
    }
}

int32_t clamp_enum_status(AccessT s) {
    int32_t v = static_cast<int32_t>(s);
    if (v == 0 || v == 1 || v == 2) return v;
    return -1;
}

// Copies entry i into `dst` under the lock. Returns false for an out-of-range index.
bool copy_entry(int32_t i, Entry& dst) {
    SrwGuard g(&g_lock);
    if (i < 0 || i >= g_count) return false;
    std::memcpy(&dst, &g_items[i], sizeof(Entry));
    return true;
}

// Reads one cached wide field of entry i; returns -1 for an out-of-range index.
int32_t read_field(int32_t i, uint8_t* out, size_t cap, int which) {
    Entry e;
    if (!copy_entry(i, e)) {
        if (out && cap > 0) out[0] = 0;
        return -1;
    }
    if (which == 0) return write_utf8(e.app, e.app_len, out, cap);
    if (which == 1) return write_utf8(e.title, e.title_len, out, cap);
    return write_utf8(e.body, e.body_len, out, cap);
}

// Reads the toast text elements: element 0 is the title, the rest form the body (joined with
// single spaces). Only the ToastGeneric binding exposes text this way.
void read_texts(winrt::Windows::UI::Notifications::UserNotification const& un, Entry& e) {
    try {
        auto notif = un.Notification();
        if (!notif) return;
        auto vis = notif.Visual();
        if (!vis) return;
        auto binding = vis.GetBinding(winrt::Windows::UI::Notifications::KnownNotificationBindings::ToastGeneric());
        if (!binding) return;
        auto texts = binding.GetTextElements();
        if (!texts) return;
        uint32_t n = texts.Size();
        for (uint32_t k = 0; k < n && k < 8; ++k) {
            try {
                auto te = texts.GetAt(k);
                if (!te) continue;
                winrt::hstring s = te.Text();
                if (s.empty()) continue;
                if (k == 0) {
                    e.title_len = store_wide(e.title, kTitleChars, s);
                } else {
                    append_wide(e.body, kBodyChars, e.body_len, s, true);
                }
            } catch (...) {
                continue;
            }
        }
    } catch (...) {
        // A malformed binding must not lose the rest of the notification.
    }
}

void read_one(winrt::Windows::UI::Notifications::UserNotification const& un, Entry& e) {
    e.app[0] = L'\0';
    e.title[0] = L'\0';
    e.body[0] = L'\0';
    e.app_len = 0;
    e.title_len = 0;
    e.body_len = 0;
    e.id = 0;
    e.time_ms = 0;
    try {
        e.id = static_cast<uint32_t>(un.Id());
    } catch (...) {
        e.id = 0;
    }
    try {
        DateTimeT dt = un.CreationTime();
        int64_t ticks = dt.time_since_epoch().count(); // 100 ns units since 1601-01-01
        e.time_ms = ticks / 10000 - kWinEpochToUnixMs;
    } catch (...) {
        e.time_ms = 0;
    }
    try {
        auto info = un.AppInfo();
        if (info) {
            auto disp = info.DisplayInfo();
            if (disp) e.app_len = store_wide(e.app, kAppChars, disp.DisplayName());
        }
    } catch (...) {
        // keep an empty app name; the UI falls back to a generic glyph
    }
    read_texts(un, e);
}

} // namespace

extern "C" {

// 1 when UserNotificationListener::Current() is available, else 0.
__declspec(dllexport) int32_t tb_notify_avail() {
    try {
        return get_listener() ? 1 : 0;
    } catch (...) {
        return 0;
    }
}

// Access status: 0 Unspecified, 1 Allowed, 2 Denied; -1 when the listener is unavailable.
// Read live from GetAccessStatus() (falls back to the last observed value on error).
__declspec(dllexport) int32_t tb_notify_status() {
    try {
        ListenerT l = get_listener();
        if (!l) return -1;
        return read_status(l);
    } catch (...) {
        return -1;
    }
}

// One-shot non-blocking RequestAccessAsync flow (only meaningful when status is Unspecified;
// when the status is already 1/2 it just returns that status and never prompts).
// Returns:
//   0 = request in flight -> poll again later (the system consent dialog may be on screen)
//   1 = Allowed, 2 = Denied (settled outcome; the result is also cached as the status)
//   3 = request settled unchanged (Unspecified: user dismissed the dialog; no retry until called again)
//  -1 = unavailable / the async operation failed
// While a request is in flight, repeated calls return 0 without starting another dialog.
__declspec(dllexport) int32_t tb_notify_request_access() {
    try {
        ListenerT l = get_listener();
        if (!l) return -1;
        int32_t st = read_status(l);
        if (st == 1 || st == 2) return st;
        if (st != 0) return -1;

        if (g_request) {
            RequestOpT op = g_request->op;
            auto ast = op.Status();
            if (ast == winrt::Windows::Foundation::AsyncStatus::Started) return 0;
            g_request = nullptr; // settled: allow a later explicit, user-initiated retry
            if (ast == winrt::Windows::Foundation::AsyncStatus::Completed) {
                try {
                    int32_t res = clamp_enum_status(op.GetResults());
                    if (res == 1 || res == 2) {
                        SrwGuard g(&g_lock);
                        g_status_cache = res;
                        return res;
                    }
                    return 3;
                } catch (...) {
                    return -1;
                }
            }
            return -1; // Canceled / Error
        }

        // Start the one-shot request. It is kept in g_request; the dialog is owned by the
        // system, so nothing is cancelled if the caller stops polling.
        RequestOpT op = l.RequestAccessAsync();
        if (!op) return read_status(l);
        RequestHolder* h = nullptr;
        try {
            h = new RequestHolder(op);
        } catch (...) {
            h = nullptr;
        }
        if (h) g_request = h;
        auto ast = op.Status();
        if (ast == winrt::Windows::Foundation::AsyncStatus::Started) return 0;
        if (ast == winrt::Windows::Foundation::AsyncStatus::Completed) {
            try {
                int32_t res = clamp_enum_status(op.GetResults());
                if (res == 1 || res == 2) {
                    SrwGuard g(&g_lock);
                    g_status_cache = res;
                    return res;
                }
                g_request = nullptr;
                return 3;
            } catch (...) {
                g_request = nullptr;
                return -1;
            }
        }
        g_request = nullptr;
        return -1;
    } catch (...) {
        return -1;
    }
}

// Refresh the cache from GetNotificationsAsync(Toast) (blocking round trip ~180 ms measured).
// Returns the cached count (0..=32). When the listener is unavailable or access is not
// Allowed the cache is cleared and 0 is returned (never throws, never prompts).
__declspec(dllexport) int32_t tb_notify_poll() {
    try {
        ListenerT l = get_listener();
        if (!l) {
            clear_cache();
            return 0;
        }
        if (read_status(l) != 1) {
            clear_cache();
            return 0;
        }
        auto op = l.GetNotificationsAsync(KindsT::Toast);
        auto vec = op.get();
        Entry local[kMaxItems];
        int32_t n = 0;
        if (vec) {
            uint32_t total = vec.Size();
            for (uint32_t k = 0; k < total && n < kMaxItems; ++k) {
                try {
                    auto un = vec.GetAt(k);
                    if (!un) continue;
                    Entry& e = local[n];
                    read_one(un, e);
                    ++n;
                } catch (...) {
                    continue;
                }
            }
        }
        {
            SrwGuard g(&g_lock);
            for (int32_t k = 0; k < n; ++k) std::memcpy(&g_items[k], &local[k], sizeof(Entry));
            g_count = n;
        }
        return n;
    } catch (...) {
        clear_cache();
        return 0;
    }
}

// Count from the last tb_notify_poll().
__declspec(dllexport) int32_t tb_notify_count() {
    SrwGuard g(&g_lock);
    return g_count;
}

// UTF-8 app display name of entry i: full byte length (>= 0), -1 for an invalid index.
// Same out-buffer contract as tb_media_title (writes up to cap-1 bytes + NUL).
__declspec(dllexport) int32_t tb_notify_app(int32_t i, uint8_t* out, size_t cap) {
    try {
        return read_field(i, out, cap, 0);
    } catch (...) {
        if (out && cap > 0) out[0] = 0;
        return -1;
    }
}

// UTF-8 title (first toast text element) of entry i; -1 invalid index.
__declspec(dllexport) int32_t tb_notify_title(int32_t i, uint8_t* out, size_t cap) {
    try {
        return read_field(i, out, cap, 1);
    } catch (...) {
        if (out && cap > 0) out[0] = 0;
        return -1;
    }
}

// UTF-8 body (remaining toast text elements joined by spaces) of entry i; -1 invalid index.
__declspec(dllexport) int32_t tb_notify_body(int32_t i, uint8_t* out, size_t cap) {
    try {
        return read_field(i, out, cap, 2);
    } catch (...) {
        if (out && cap > 0) out[0] = 0;
        return -1;
    }
}

// Creation time of entry i as Unix milliseconds (0 for an invalid index / missing time).
__declspec(dllexport) int64_t tb_notify_time_ms(int32_t i) {
    try {
        Entry e;
        if (!copy_entry(i, e)) return 0;
        return e.time_ms;
    } catch (...) {
        return 0;
    }
}

// UserNotification.Id of entry i (the notification-center id, fed to tb_notify_clear_one);
// 0 for an invalid index or an id-less notification.
__declspec(dllexport) int32_t tb_notify_id(int32_t i) {
    try {
        Entry e;
        if (!copy_entry(i, e)) return 0;
        return static_cast<int32_t>(e.id);
    } catch (...) {
        return 0;
    }
}

// Best-effort dismissal of entry i: listener.RemoveNotification(id) (synchronous in this SDK;
// the *Async variants do not exist for UserNotificationListener). On success the entry is
// removed from the cache (later entries shift down, count decreases by one) and 1 is returned.
// 0 when the index/id is invalid, the listener/access is unavailable, or the call failed.
__declspec(dllexport) int32_t tb_notify_clear_one(int32_t i) {
    try {
        ListenerT l = get_listener();
        if (!l) return 0;
        if (read_status(l) != 1) return 0;
        uint32_t id = 0;
        {
            SrwGuard g(&g_lock);
            if (i < 0 || i >= g_count) return 0;
            id = g_items[i].id;
        }
        if (id == 0) return 0;
        l.RemoveNotification(id);
        {
            SrwGuard g(&g_lock);
            if (i >= 0 && i < g_count && g_items[i].id == id) {
                for (int32_t k = i; k + 1 < g_count; ++k) {
                    std::memcpy(&g_items[k], &g_items[k + 1], sizeof(Entry));
                }
                g_count--;
            }
        }
        return 1;
    } catch (...) {
        return 0;
    }
}

// Best-effort dismissal of every toast: listener.ClearNotifications() (synchronous in this
// SDK). Clears the cache and returns 1 on success; 0 when unavailable or failed.
__declspec(dllexport) int32_t tb_notify_clear_all() {
    try {
        ListenerT l = get_listener();
        if (!l) return 0;
        if (read_status(l) != 1) return 0;
        l.ClearNotifications();
        clear_cache();
        return 1;
    } catch (...) {
        return 0;
    }
}

// Opens the Windows notification settings page (ms-settings:notifications) - the honest
// degrade path when access is Unspecified/Denied. 1 when ShellExecute accepted it.
__declspec(dllexport) int32_t tb_notify_open_settings() {
    try {
        HINSTANCE r = ShellExecuteW(nullptr, L"open", L"ms-settings:notifications", nullptr,
                                    nullptr, SW_SHOWNORMAL);
        return reinterpret_cast<INT_PTR>(r) > 32 ? 1 : 0;
    } catch (...) {
        return 0;
    }
}

} // extern "C"
