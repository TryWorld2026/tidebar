// PRD-ID: B-01 (UWP remainder) — read-only console probe for win/uwp_apps.cpp.
//
// Calls tb_uwp_refresh / tb_uwp_count / tb_uwp_name / tb_uwp_aumid and prints the first 10
// entries plus boundary checks. It NEVER calls tb_uwp_launch with a valid index (opening a
// pile of UWP windows would steal focus and pollute the desktop); only the out-of-range path
// launch(-1) is checked. Build (MSVC + SDK C++/WinRT, see tools/verify-uwp.py):
//   cl /nologo /std:c++20 /O2 /EHsc /utf-8 /I <sdk>\cppwinrt tools\probe_uwp.cpp win\uwp_apps.cpp ^
//      /Fe:probe_uwp.exe /link windowsapp.lib ole32.lib shell32.lib user32.lib
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <chrono>

extern "C" {
int32_t tb_uwp_refresh(void);
int32_t tb_uwp_count(void);
int32_t tb_uwp_name(int32_t i, uint8_t* out, size_t cap);
int32_t tb_uwp_aumid(int32_t i, uint8_t* out, size_t cap);
int32_t tb_uwp_launch(int32_t i);
}

namespace {

std::string one_line(const std::string& s) {
    std::string r;
    r.reserve(s.size());
    for (unsigned char c : s) {
        if (c == '\n') r += "\\n";
        else if (c == '\r') r += "\\r";
        else if (c == '\t') r += "\\t";
        else if (c == '"') r += "\\\"";
        else if (c < 0x20 || c == 0x7F) {
            char b[8];
            std::snprintf(b, sizeof(b), "\\x%02X", static_cast<unsigned>(c));
            r += b;
        } else {
            r.push_back(static_cast<char>(c));
        }
    }
    return r;
}

bool fetch(int32_t i, bool aumid, std::string& out) {
    uint8_t buf[1024];
    std::memset(buf, 0, sizeof(buf));
    const int32_t n = aumid ? tb_uwp_aumid(i, buf, sizeof(buf)) : tb_uwp_name(i, buf, sizeof(buf));
    if (n < 0) return false;
    out.assign(reinterpret_cast<const char*>(buf), static_cast<size_t>(n));
    return true;
}

bool has_bang_pair(const std::string& a) {
    const size_t p = a.find('!');
    return p != std::string::npos && p > 0 && p + 1 < a.size() && a.find('!', p + 1) == std::string::npos;
}

} // namespace

int main(int argc, char** argv) {
    int limit = 10;
    if (argc > 1) {
        limit = std::atoi(argv[1]);
        if (limit < 0) limit = 0;
    }
    const auto t0 = std::chrono::steady_clock::now();
    const int32_t refreshed = tb_uwp_refresh();
    const auto t1 = std::chrono::steady_clock::now();
    const int32_t counted = tb_uwp_count();
    const long long refresh_ms = std::chrono::duration_cast<std::chrono::milliseconds>(t1 - t0).count();
    std::printf("refreshed=%d count=%d refresh_ms=%lld\n", refreshed, counted, refresh_ms);
    if (counted > 0) {
        const int32_t show = counted < limit ? counted : limit;
        for (int32_t i = 0; i < show; ++i) {
            std::string name;
            std::string aumid;
            const bool okn = fetch(i, false, name);
            const bool oka = fetch(i, true, aumid);
            std::printf("uwp i=%d name=\"%s\" aumid=\"%s\" valid=%d\n", i,
                        okn ? one_line(name).c_str() : "<err>",
                        oka ? one_line(aumid).c_str() : "<err>",
                        (okn && oka && !name.empty() && has_bang_pair(aumid)) ? 1 : 0);
        }
    }
    // Bound checks: out-of-range indices must fail cleanly without launching anything.
    uint8_t buf[64];
    const int32_t b_name_neg = tb_uwp_name(-1, buf, sizeof(buf));
    const int32_t b_name_hi = tb_uwp_name(counted + 7, buf, sizeof(buf));
    const int32_t b_aumid_neg = tb_uwp_aumid(-1, buf, sizeof(buf));
    const int32_t b_aumid_hi = tb_uwp_aumid(counted + 7, buf, sizeof(buf));
    const int32_t b_launch_neg = tb_uwp_launch(-1);
    const int32_t b_launch_hi = tb_uwp_launch(counted + 7);
    std::printf("boundary name_neg=%d name_hi=%d aumid_neg=%d aumid_hi=%d launch_neg=%d launch_hi=%d\n",
                b_name_neg, b_name_hi, b_aumid_neg, b_aumid_hi, b_launch_neg, b_launch_hi);
    std::printf("probe_ok=%d\n", (refreshed == counted && counted >= 0 && counted <= 256
                                 && b_name_neg == -1 && b_name_hi == -1 && b_aumid_neg == -1
                                 && b_aumid_hi == -1 && b_launch_neg == 0 && b_launch_hi == 0) ? 1 : 0);
    return 0;
}
