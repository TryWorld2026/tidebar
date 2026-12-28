// PRD-ID: C-04 (verification probe)
// Stand-alone command-line probe for win/notify_host.cpp (no Blood, never starts Tidebar).
// Built by tools/verify-notify.py with MSVC + the Windows SDK C++/WinRT headers (MinGW has
// no C++/WinRT nor <winrt/Windows.UI.Notifications.Management.h>):
//   cl /nologo /std:c++20 /O2 /EHsc /I "<SDK>\Include\<ver>\cppwinrt" `
//      tools\notify_probe.cpp win\notify_host.cpp /Fe:<tmp>\notify_probe.exe `
//      /link windowsapp.lib ole32.lib shell32.lib user32.lib
//
// Subcommands (stdout is UTF-8, one record per line):
//   avail    tb_notify_avail()  -> "avail=<0|1>"
//   status   tb_notify_status() -> "status=<0|1|2|-1> status_name=<...>"
//   list     tb_notify_poll() then one "item <i> app=<..> title=<..20 chars..> time_ms=<..>
//            id=<..> body_len=<..>" line per notification.
//
// Privacy: notification bodies are NEVER printed (only their byte length); titles are cut to
// 20 code points; nothing is written to disk. No subcommand here calls clear/remove or opens
// the Windows settings page (destructive / focus-stealing) - those exports exist in
// win/notify_host.cpp for Tidebar itself.

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>

#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>

extern "C" {
int32_t tb_notify_avail(void);
int32_t tb_notify_status(void);
int32_t tb_notify_poll(void);
int32_t tb_notify_count(void);
int32_t tb_notify_app(int32_t i, uint8_t* out, size_t cap);
int32_t tb_notify_title(int32_t i, uint8_t* out, size_t cap);
int32_t tb_notify_body(int32_t i, uint8_t* out, size_t cap);
int64_t tb_notify_time_ms(int32_t i);
int32_t tb_notify_id(int32_t i);
}

namespace {

void out(const std::string& line) {
    std::string s = line;
    s.push_back('\n');
    DWORD written = 0;
    HANDLE h = GetStdHandle(STD_OUTPUT_HANDLE);
    if (h && h != INVALID_HANDLE_VALUE) WriteFile(h, s.data(), (DWORD)s.size(), &written, nullptr);
}

// Escape control bytes so every record stays on one parseable line.
std::string escape(const std::string& s) {
    std::string r;
    r.reserve(s.size() + 8);
    for (unsigned char c : s) {
        if (c == '\n') r += "\\n";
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
    return r;
}

// First `max_cp` UTF-8 code points of s, with "…" appended when cut.
std::string truncate_cp(const std::string& s, size_t max_cp) {
    size_t i = 0;
    size_t cp = 0;
    while (i < s.size() && cp < max_cp) {
        unsigned char c = (unsigned char)s[i];
        size_t len = 1;
        if ((c & 0xE0) == 0xC0) len = 2;
        else if ((c & 0xF0) == 0xE0) len = 3;
        else if ((c & 0xF8) == 0xF0) len = 4;
        if (i + len > s.size()) len = s.size() - i;
        i += len;
        ++cp;
    }
    std::string r = s.substr(0, i);
    if (i < s.size()) r += "…";
    return r;
}

std::string fetch(int32_t i, int which, int32_t* out_len) {
    uint8_t buf[4096];
    int32_t n = -1;
    if (which == 0) n = tb_notify_app(i, buf, sizeof(buf));
    else if (which == 1) n = tb_notify_title(i, buf, sizeof(buf));
    else n = tb_notify_body(i, buf, sizeof(buf));
    if (out_len) *out_len = n;
    if (n <= 0) return std::string();
    size_t take = (size_t)n < sizeof(buf) - 1 ? (size_t)n : sizeof(buf) - 1;
    // The NUL terminator written by the host bounds the stored bytes even when n is larger.
    size_t stored = 0;
    while (stored < take && buf[stored] != 0) ++stored;
    return std::string((const char*)buf, stored);
}

const char* status_name(int32_t st) {
    if (st == 0) return "Unspecified";
    if (st == 1) return "Allowed";
    if (st == 2) return "Denied";
    if (st == 3) return "SettledUnspecified";
    return "Unavailable";
}

} // namespace

int main(int argc, char** argv) {
    SetConsoleOutputCP(CP_UTF8);
    if (argc < 2) {
        out("usage: notify_probe.exe avail|status|list");
        return 2;
    }
    const char* cmd = argv[1];

    if (std::strcmp(cmd, "avail") == 0) {
        int32_t a = tb_notify_avail();
        out("avail=" + std::to_string(a));
        return a == 1 ? 0 : 1;
    }

    if (std::strcmp(cmd, "status") == 0) {
        int32_t st = tb_notify_status();
        out("status=" + std::to_string(st) + " status_name=" + status_name(st));
        return 0;
    }

    if (std::strcmp(cmd, "list") == 0) {
        int32_t st = tb_notify_status();
        out("status=" + std::to_string(st) + " status_name=" + status_name(st));
        ULONGLONG t0 = GetTickCount64();
        int32_t n = tb_notify_poll();
        ULONGLONG ms = GetTickCount64() - t0;
        out("poll_ms=" + std::to_string((unsigned long long)ms));
        out("count=" + std::to_string(n));
        out("count_check=" + std::to_string(tb_notify_count()));
        for (int32_t i = 0; i < n; ++i) {
            int32_t app_len = -1, title_len = -1, body_len = -1;
            std::string app = fetch(i, 0, &app_len);
            std::string title = fetch(i, 1, &title_len);
            int32_t bl = 0;
            (void)fetch(i, 2, &bl);
            body_len = bl;
            int64_t tms = tb_notify_time_ms(i);
            int32_t id = tb_notify_id(i);
            char head[256];
            std::snprintf(head, sizeof(head),
                          "item %d app=\"%s\" title20=\"%s\" time_ms=%lld id=%d id_len=%d body_len=%d app_len=%d title_len=%d",
                          (int)i, escape(app).c_str(), escape(truncate_cp(title, 20)).c_str(),
                          (long long)tms, (int)id, (int)tb_notify_id(i), (int)body_len,
                          (int)app_len, (int)title_len);
            out(std::string(head));
        }
        // Boundary probes: invalid indices must fail cleanly, never crash.
        uint8_t tmp[64];
        out("invalid_app=" + std::to_string(tb_notify_app(-1, tmp, sizeof(tmp))) + "/"
            + std::to_string(tb_notify_app(n, tmp, sizeof(tmp))));
        out("invalid_title=" + std::to_string(tb_notify_title(-1, tmp, sizeof(tmp))) + "/"
            + std::to_string(tb_notify_title(n, tmp, sizeof(tmp))));
        out("invalid_body=" + std::to_string(tb_notify_body(-1, tmp, sizeof(tmp))) + "/"
            + std::to_string(tb_notify_body(n, tmp, sizeof(tmp))));
        out("invalid_time=" + std::to_string((long long)tb_notify_time_ms(-1)) + "/"
            + std::to_string((long long)tb_notify_time_ms(n)));
        out("invalid_id=" + std::to_string(tb_notify_id(-1)) + "/" + std::to_string(tb_notify_id(n)));
        return 0;
    }

    out(std::string("unknown command: ") + cmd);
    return 2;
}
