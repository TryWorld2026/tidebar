// PRD-ID: D-03, X-09
// Standalone command-line probe for win/tray_host.cpp (no Blood, no Tidebar main.exe).
// Built by tools/verify-tray.py:
//   clang++ -std=c++20 -O2 tools/tray_probe.cpp win/tray_host.cpp -lole32 -loleaut32 -luuid -luser32 -lgdi32 -o tray_probe.exe
//
// Subcommands (stdout is UTF-8, one record per line; control characters in tooltips are
// escaped so every icon stays on one line):
//   avail           tb_tray_avail() -> "avail=<0|1>"
//   list            tb_tray_refresh() then "count=<n>" and one
//                   "icon <i> kind=<k> rect=<x>,<y>,<w>,<h> hicon=<0|1> name=<escaped>" line
//                   per icon, plus "icons_ok=..." / "icons_sys_ok=..." / "icons_overflow_ok=..."
//                   (B5 real-icon capture counts) and boundary probes.
//   invoke <i>      refreshes first when the process-local cache is empty (one-shot CLI),
//                   then tb_tray_invoke(i) -> "invoke i=<i> result=<0|1>"
//   invoke-right <i> refreshes first when the cache is empty, then tb_tray_invoke_right(i)
//                   (B5: briefly moves the cursor to the icon centre, right-clicks, restores
//                   the cursor; overflow icons leave the flyout open) ->
//                   "invoke-right i=<i> result=<0|1> ms=<n> visible=<0|1>"
//   open-overflow   tb_tray_overflow_open()  -> "open-overflow result=<0|1> visible=<0|1>"
//   close-overflow  tb_tray_overflow_close() -> "close-overflow result=<0|1> visible=<0|1>"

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
int32_t tb_tray_avail(void);
int32_t tb_tray_refresh(void);
int32_t tb_tray_count(void);
int32_t tb_tray_kind(int32_t i);
int32_t tb_tray_name(int32_t i, uint8_t* out, size_t cap);
int32_t tb_tray_rect(int32_t i, float* x, float* y, float* w, float* h);
int32_t tb_tray_invoke(int32_t i);
int32_t tb_tray_invoke_right(int32_t i);
int64_t tb_tray_hicon(int32_t i);
int32_t tb_tray_overflow_open(void);
int32_t tb_tray_overflow_close(void);
}

namespace {

void out(const std::string& line) {
    std::string s = line;
    s.push_back('\n');
    DWORD written = 0;
    HANDLE h = GetStdHandle(STD_OUTPUT_HANDLE);
    if (h && h != INVALID_HANDLE_VALUE) WriteFile(h, s.data(), (DWORD)s.size(), &written, nullptr);
}

// Escape control bytes (tooltips may contain CR/LF, e.g. "Clash Verge\n系统代理: on") so
// each icon prints on a single parseable line.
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

bool overflow_window_visible() {
    const wchar_t* classes[2] = {L"TopLevelWindowForOverflowXamlIsland", L"NotifyIconOverflowWindow"};
    for (int c = 0; c < 2; ++c) {
        HWND h = nullptr;
        for (int guard = 0; guard < 8; ++guard) {
            h = FindWindowExW(nullptr, h, classes[c], nullptr);
            if (!h) break;
            if (IsWindowVisible(h)) return true;
        }
    }
    return false;
}

} // namespace

int main(int argc, char** argv) {
    // Physical-pixel coordinates across UIA rects and the taskbar (same as tray_fixture).
    SetProcessDPIAware();
    SetConsoleOutputCP(CP_UTF8);

    if (argc < 2) {
        out("usage: tray_probe.exe avail|list|invoke <i>|invoke-right <i>|open-overflow|close-overflow");
        return 2;
    }
    const char* cmd = argv[1];

    if (std::strcmp(cmd, "avail") == 0) {
        int32_t a = tb_tray_avail();
        out("avail=" + std::to_string(a));
        return a == 1 ? 0 : 1;
    }

    if (std::strcmp(cmd, "list") == 0) {
        ULONGLONG start = GetTickCount64();
        int32_t n = tb_tray_refresh();
        ULONGLONG ms = GetTickCount64() - start;
        out("count=" + std::to_string(n));
        out("refresh_ms=" + std::to_string((unsigned long long)ms));
        int32_t icons_ok = 0, sys_ok = 0, ov_ok = 0;
        for (int32_t i = 0; i < n; ++i) {
            float x = 0, y = 0, w = 0, h = 0;
            int32_t rok = tb_tray_rect(i, &x, &y, &w, &h);
            int32_t kind = tb_tray_kind(i);
            int32_t hicon = tb_tray_hicon(i) != 0 ? 1 : 0;
            if (hicon) {
                ++icons_ok;
                if (kind == 0) ++ov_ok;
                else if (kind == 1) ++sys_ok;
            }
            uint8_t buf[1024];
            int32_t len = tb_tray_name(i, buf, sizeof(buf));
            std::string name = (len > 0) ? std::string((const char*)buf, (size_t)len) : std::string();
            char head[256];
            std::snprintf(head, sizeof(head), "icon %d kind=%d rect_ok=%d rect=%.0f,%.0f,%.0f,%.0f hicon=%d name=",
                          (int)i, (int)kind, (int)rok, x, y, w, h, (int)hicon);
            out(std::string(head) + escape(name));
        }
        out("icons_ok=" + std::to_string(icons_ok));
        out("icons_sys_ok=" + std::to_string(sys_ok));
        out("icons_overflow_ok=" + std::to_string(ov_ok));
        out("count_check=" + std::to_string(tb_tray_count()));
        // Boundary probes: invalid indices must fail cleanly, never crash.
        out("invalid_kind=" + std::to_string(tb_tray_kind(-1)) + "/" + std::to_string(tb_tray_kind(n)));
        float bx = 0, by = 0, bw = 0, bh = 0;
        out("invalid_rect=" + std::to_string(tb_tray_rect(-1, &bx, &by, &bw, &bh)) + "/"
            + std::to_string(tb_tray_rect(n, &bx, &by, &bw, &bh)) + "/"
            + std::to_string(tb_tray_rect(0, nullptr, nullptr, nullptr, nullptr)));
        out("invalid_name=" + std::to_string(tb_tray_name(-1, nullptr, 0)) + "/"
            + std::to_string(tb_tray_name(n, nullptr, 0)));
        out("invalid_hicon=" + std::to_string((long long)tb_tray_hicon(-1)) + "/"
            + std::to_string((long long)tb_tray_hicon(n)));
        return 0;
    }

    if (std::strcmp(cmd, "invoke") == 0) {
        if (argc < 3) {
            out("usage: tray_probe.exe invoke <i>");
            return 2;
        }
        int32_t i = std::atoi(argv[2]);
        if (tb_tray_count() <= 0) {
            int32_t refreshed = tb_tray_refresh();
            out("refreshed=" + std::to_string(refreshed));
        }
        ULONGLONG start = GetTickCount64();
        int32_t r = tb_tray_invoke(i);
        ULONGLONG ms = GetTickCount64() - start;
        out("invoke i=" + std::to_string(i) + " result=" + std::to_string(r) + " ms="
            + std::to_string((unsigned long long)ms));
        return r == 1 ? 0 : 1;
    }

    if (std::strcmp(cmd, "invoke-right") == 0) {
        if (argc < 3) {
            out("usage: tray_probe.exe invoke-right <i>");
            return 2;
        }
        int32_t i = std::atoi(argv[2]);
        if (tb_tray_count() <= 0) {
            int32_t refreshed = tb_tray_refresh();
            out("refreshed=" + std::to_string(refreshed));
        }
        ULONGLONG start = GetTickCount64();
        int32_t r = tb_tray_invoke_right(i);
        ULONGLONG ms = GetTickCount64() - start;
        out("invoke-right i=" + std::to_string(i) + " result=" + std::to_string(r) + " ms="
            + std::to_string((unsigned long long)ms) + " visible="
            + std::to_string(overflow_window_visible() ? 1 : 0));
        return r == 1 ? 0 : 1;
    }

    if (std::strcmp(cmd, "open-overflow") == 0) {
        ULONGLONG start = GetTickCount64();
        int32_t r = tb_tray_overflow_open();
        ULONGLONG ms = GetTickCount64() - start;
        out("open-overflow result=" + std::to_string(r) + " visible="
            + std::to_string(overflow_window_visible() ? 1 : 0) + " ms="
            + std::to_string((unsigned long long)ms));
        return r == 1 ? 0 : 1;
    }

    if (std::strcmp(cmd, "close-overflow") == 0) {
        ULONGLONG start = GetTickCount64();
        int32_t r = tb_tray_overflow_close();
        ULONGLONG ms = GetTickCount64() - start;
        out("close-overflow result=" + std::to_string(r) + " visible="
            + std::to_string(overflow_window_visible() ? 1 : 0) + " ms="
            + std::to_string((unsigned long long)ms));
        return r == 1 ? 0 : 1;
    }

    out(std::string("unknown command: ") + cmd);
    return 2;
}
