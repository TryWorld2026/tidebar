// PRD-ID: C-04 (Spike)
// Console probe: can an unpackaged desktop process read Windows toast notifications through
// UserNotificationListener, and can it open the notification database read-only?
//
// Read-only by default. `--request[=MS]` additionally calls RequestAccessAsync() (which shows
// the system consent dialog when the access status is Unspecified) and polls the async
// operation with a timeout (default 8000 ms) so the probe can never hang forever; it is
// attempted at most once. If the operation is still pending 1500 ms in, one Esc key press is
// sent to dismiss the consent dialog (the dialog owns the foreground when it is up), and the
// operation is given the remaining time to settle.
//
// Build (MSVC + Windows SDK C++/WinRT; MinGW has no C++/WinRT nor the UserNotificationListener
// ABI header <winrt/Windows.UI.Notifications.Management.h>):
//   call "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat"
//   cl /nologo /std:c++20 /O2 /EHsc ^
//      /I "C:\Program Files (x86)\Windows Kits\10\Include\10.0.26100.0\cppwinrt" ^
//      tools\probe_notify.cpp /Fe:build\probe_notify.exe /link windowsapp.lib ole32.lib
//
// Nothing is written to disk: notification titles/bodies are only printed to stdout.

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#include <objbase.h>

#include <winrt/base.h>
#include <winrt/Windows.ApplicationModel.h>
#include <winrt/Windows.Foundation.h>
#include <winrt/Windows.Foundation.Collections.h>
#include <winrt/Windows.UI.Notifications.h>
#include <winrt/Windows.UI.Notifications.Management.h>

#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>

using winrt::Windows::Foundation::AsyncStatus;
using winrt::Windows::Foundation::DateTime;
using winrt::Windows::UI::Notifications::KnownNotificationBindings;
using winrt::Windows::UI::Notifications::NotificationKinds;
using winrt::Windows::UI::Notifications::Management::UserNotificationListener;
using winrt::Windows::UI::Notifications::Management::UserNotificationListenerAccessStatus;

namespace {

std::string to_utf8(const winrt::hstring& h) {
    if (h.empty()) return {};
    const wchar_t* w = h.c_str();
    int n = WideCharToMultiByte(CP_UTF8, 0, w, (int)h.size(), nullptr, 0, nullptr, nullptr);
    if (n <= 0) return {};
    std::string s((size_t)n, '\0');
    WideCharToMultiByte(CP_UTF8, 0, w, (int)h.size(), s.data(), n, nullptr, nullptr);
    return s;
}

// Control characters / newlines in toast text are escaped so each record stays on one line.
std::string one_line(const std::string& s) {
    std::string r;
    r.reserve(s.size() + 8);
    for (unsigned char c : s) {
        if (c == '\n') r += "\\n";
        else if (c == '\r') r += "\\r";
        else if (c == '\t') r += "\\t";
        else if (c < 0x20 || c == 0x7F) {
            char b[8];
            std::snprintf(b, sizeof(b), "\\x%02X", (unsigned)c);
            r += b;
        } else {
            r.push_back((char)c);
        }
    }
    return r;
}

const char* status_name(UserNotificationListenerAccessStatus s) {
    switch (s) {
    case UserNotificationListenerAccessStatus::Unspecified: return "Unspecified";
    case UserNotificationListenerAccessStatus::Allowed: return "Allowed";
    case UserNotificationListenerAccessStatus::Denied: return "Denied";
    default: return "?";
    }
}

std::string path_utf8(const std::wstring& w) {
    return to_utf8(winrt::hstring(w));
}

void probe_wpndatabase() {
    wchar_t profile[MAX_PATH];
    DWORD n = GetEnvironmentVariableW(L"LOCALAPPDATA", profile, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) {
        std::printf("wpndatabase: LOCALAPPDATA unavailable (err=%lu)\n", GetLastError());
        return;
    }
    std::wstring base = std::wstring(profile) + L"\\Microsoft\\Windows\\Notifications\\";
    std::wstring db = base + L"wpndatabase.db";
    const wchar_t* extras[2] = {L"wpndatabase.db-wal", L"wpndatabase.db-shm"};
    for (int i = 0; i < 2; ++i) {
        std::wstring p = base + extras[i];
        WIN32_FILE_ATTRIBUTE_DATA fa{};
        bool ex = GetFileAttributesExW(p.c_str(), GetFileExInfoStandard, &fa) != 0;
        std::printf("wpndatabase: %s exists=%d size=%lld\n", one_line(path_utf8(p)).c_str(),
                    ex ? 1 : 0, ex ? (long long)(((uint64_t)fa.nFileSizeHigh << 32) | fa.nFileSizeLow) : -1LL);
    }
    WIN32_FILE_ATTRIBUTE_DATA fa{};
    bool exists = GetFileAttributesExW(db.c_str(), GetFileExInfoStandard, &fa) != 0;
    std::printf("wpndatabase: path=%s exists=%d size=%lld\n", one_line(path_utf8(db)).c_str(),
                exists ? 1 : 0, exists ? (long long)(((uint64_t)fa.nFileSizeHigh << 32) | fa.nFileSizeLow) : -1LL);
    if (!exists) return;
    // Read-only open with the share modes SQLite/WPN uses (read+write+delete), never write.
    HANDLE h = CreateFileW(db.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                           nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    DWORD err = GetLastError();
    if (h == INVALID_HANDLE_VALUE) {
        std::printf("wpndatabase: CreateFileW(GENERIC_READ, share RW+Delete) FAILED lastError=%lu\n", err);
        return;
    }
    std::printf("wpndatabase: CreateFileW(GENERIC_READ, share RW+Delete) ok\n");
    unsigned char hdr[100];
    DWORD got = 0;
    BOOL rok = ReadFile(h, hdr, sizeof(hdr), &got, nullptr);
    if (rok && got >= 16 && std::memcmp(hdr, "SQLite format 3", 15) == 0) {
        unsigned page = ((unsigned)hdr[16] << 8) | hdr[17]; // bytes 16..17 are big-endian page size
        std::printf("wpndatabase: read ok bytes=%lu header=\"SQLite format 3\" page_size=%u\n",
                    (unsigned long)got, page);
    } else {
        std::printf("wpndatabase: read ok=%d bytes=%lu header=(not sqlite)\n", rok ? 1 : 0, (unsigned long)got);
    }
    CloseHandle(h);
}

// Poll an IAsyncOperation with a timeout; returns true when Completed (or Error/Canceled).
template <typename Op>
bool wait_op(Op& op, int timeout_ms, AsyncStatus& out_status, unsigned long long& out_ms) {
    ULONGLONG t0 = GetTickCount64();
    while (op.Status() == AsyncStatus::Started && (GetTickCount64() - t0) < (ULONGLONG)timeout_ms) {
        Sleep(50);
    }
    out_status = op.Status();
    out_ms = GetTickCount64() - t0;
    return out_status != AsyncStatus::Started;
}

void send_escape() {
    INPUT in[2]{};
    in[0].type = INPUT_KEYBOARD;
    in[0].ki.wVk = VK_ESCAPE;
    in[1].type = INPUT_KEYBOARD;
    in[1].ki.wVk = VK_ESCAPE;
    in[1].ki.dwFlags = KEYEVENTF_KEYUP;
    SendInput(2, in, sizeof(INPUT));
}

void list_notifications(UserNotificationListener& listener) {
    auto op = listener.GetNotificationsAsync(NotificationKinds::Toast);
    AsyncStatus st = AsyncStatus::Started;
    unsigned long long ms = 0;
    bool done = wait_op(op, 5000, st, ms);
    std::printf("notifications: GetNotificationsAsync(Toast) status=%d after %llu ms\n", (int)st, ms);
    if (!done) {
        std::printf("notifications: timed out, nothing listed\n");
        return;
    }
    if (st != AsyncStatus::Completed) {
        std::printf("notifications: operation did not complete (status=%d)\n", (int)st);
        return;
    }
    auto items = op.GetResults();
    unsigned count = items ? items.Size() : 0;
    std::printf("notifications: count=%u\n", count);
    unsigned shown = 0;
    for (auto&& n : items) {
        if (shown >= 20) break;
        std::string app = "(none)";
        try {
            auto info = n.AppInfo();
            if (info) {
                auto disp = info.DisplayInfo();
                if (disp) app = one_line(to_utf8(disp.DisplayName()));
            }
        } catch (...) {
            app = "(app info error)";
        }
        std::string title;
        std::string body;
        try {
            auto notif = n.Notification();
            if (notif) {
                auto vis = notif.Visual();
                if (vis) {
                    auto binding = vis.GetBinding(KnownNotificationBindings::ToastGeneric());
                    if (binding) {
                        auto texts = binding.GetTextElements();
                        unsigned ti = 0;
                        for (auto&& t : texts) {
                            std::string s = one_line(to_utf8(t.Text()));
                            if (ti == 0) title = s;
                            else if (body.size() < 240) { if (!body.empty()) body += " | "; body += s; }
                            ++ti;
                        }
                    }
                }
            }
        } catch (const winrt::hresult_error& e) {
            body = "(binding error hr=" + std::to_string((unsigned long)e.code().value) + ")";
        } catch (...) {
            body = "(binding error)";
        }
        int64_t unix_s = 0;
        try {
            DateTime dt = n.CreationTime();
            int64_t ticks = dt.time_since_epoch().count(); // 100 ns units since 1601-01-01
            unix_s = ticks / 10000000 - 11644473600LL;
        } catch (...) {
        }
        std::printf("  toast[%u] app=\"%s\" time_unix=%lld title=\"%s\" body=\"%s\"\n",
                    shown, app.c_str(), (long long)unix_s, title.c_str(), body.c_str());
        ++shown;
    }
}

} // namespace

int main(int argc, char** argv) {
    SetConsoleOutputCP(CP_UTF8);
    bool do_request = false;
    int request_timeout_ms = 8000;
    for (int i = 1; i < argc; ++i) {
        if (std::strcmp(argv[i], "--request") == 0) {
            do_request = true;
        } else if (std::strncmp(argv[i], "--request=", 10) == 0) {
            do_request = true;
            request_timeout_ms = std::atoi(argv[i] + 10);
            if (request_timeout_ms < 500) request_timeout_ms = 500;
            if (request_timeout_ms > 30000) request_timeout_ms = 30000;
        }
    }
    std::printf("probe_notify: UserNotificationListener + wpndatabase.db (read-only)\n");
    std::printf("request_mode=%d timeout_ms=%d\n", do_request ? 1 : 0, request_timeout_ms);

    probe_wpndatabase();

    HRESULT hr = CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED);
    std::printf("CoInitializeEx(COINIT_APARTMENTTHREADED) hr=0x%08lX\n", (unsigned long)hr);
    if (FAILED(hr) && hr != RPC_E_CHANGED_MODE) {
        std::printf("COM init failed; aborting WinRT probe\n");
        return 1;
    }

    try {
        UserNotificationListener listener = UserNotificationListener::Current();
        if (!listener) {
            std::printf("listener: UserNotificationListener::Current() returned null\n");
        } else {
            std::printf("listener: UserNotificationListener::Current() ok\n");
            UserNotificationListenerAccessStatus st = listener.GetAccessStatus();
            std::printf("access_status: %d (%s)\n", (int)st, status_name(st));

            if (do_request && st == UserNotificationListenerAccessStatus::Unspecified) {
                std::printf("request_access: calling RequestAccessAsync() (system consent dialog if Unspecified)...\n");
                auto op = listener.RequestAccessAsync();
                // Poll in two phases; if the dialog is still up after 1500 ms send one Esc to
                // dismiss it instead of leaving a modal window on the desktop.
                ULONGLONG t0 = GetTickCount64();
                bool escaped = false;
                while (op.Status() == AsyncStatus::Started && (GetTickCount64() - t0) < (ULONGLONG)request_timeout_ms) {
                    if (!escaped && (GetTickCount64() - t0) >= 1500) {
                        escaped = true;
                        send_escape();
                        std::printf("request_access: still pending after %llu ms -> sent Esc to dismiss consent dialog\n",
                                    GetTickCount64() - t0);
                    }
                    Sleep(50);
                }
                AsyncStatus ast = op.Status();
                unsigned long long ms = GetTickCount64() - t0;
                if (ast == AsyncStatus::Completed) {
                    UserNotificationListenerAccessStatus res = op.GetResults();
                    std::printf("request_access: completed after %llu ms result=%d (%s)\n", ms, (int)res, status_name(res));
                } else {
                    std::printf("request_access: NOT resolved after %llu ms (status=%d, escaped=%d) - not retried\n",
                                ms, (int)ast, escaped ? 1 : 0);
                }
            } else if (do_request) {
                // Already Allowed / Denied / Unavailable: RequestAccessAsync would just echo
                // the current status without a dialog, so skip it.
                std::printf("request_access: skipped (status already %s)\n", status_name(st));
            }

            UserNotificationListenerAccessStatus now = listener.GetAccessStatus();
            std::printf("access_status_after: %d (%s)\n", (int)now, status_name(now));
            if (now == UserNotificationListenerAccessStatus::Allowed) {
                list_notifications(listener);
            } else {
                std::printf("notifications: skipped (access status is not Allowed)\n");
            }
        }
    } catch (const winrt::hresult_error& e) {
        std::printf("winrt exception: hr=0x%08lX msg=\"%s\"\n", (unsigned long)e.code().value,
                    one_line(to_utf8(e.message())).c_str());
    } catch (const std::exception& e) {
        std::printf("std exception: %s\n", e.what());
    } catch (...) {
        std::printf("unknown exception\n");
    }
    std::printf("probe_notify done\n");
    return 0;
}
