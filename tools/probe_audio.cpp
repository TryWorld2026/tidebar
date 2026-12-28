// PRD-ID: D-02, X-08
// Console probe for win/net_audio.cpp (tb_na_*). Strictly read-only:
//   * enumerates per-app audio sessions, render endpoints and Wi-Fi networks;
//   * calls setters ONLY with out-of-range indices (must fail with 0 and change nothing);
//   * never switches the default output, never changes a volume/mute, never calls WlanConnect
//     or WlanSetProfile, never triggers WlanScan.
#include <windows.h>

#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>

extern "C" {
int32_t tb_na_sessions_refresh();
int32_t tb_na_session_count();
int32_t tb_na_session_name(int32_t i, uint8_t* out, size_t cap);
int32_t tb_na_session_vol(int32_t i);
int32_t tb_na_session_mute(int32_t i);
int32_t tb_na_session_pid(int32_t i);
int32_t tb_na_session_set_vol(int32_t i, int32_t v);
int32_t tb_na_session_set_mute(int32_t i, int32_t on);
int32_t tb_na_outputs_refresh();
int32_t tb_na_output_count();
int32_t tb_na_output_name(int32_t i, uint8_t* out, size_t cap);
int32_t tb_na_output_is_default(int32_t i);
int32_t tb_na_output_default();
int32_t tb_na_output_switch_supported();
int32_t tb_na_output_switch(int32_t i);
int32_t tb_na_wifi_available();
int32_t tb_na_wifi_scan();
int32_t tb_na_wifi_refresh();
int32_t tb_na_wifi_count();
int32_t tb_na_wifi_ifaces();
int32_t tb_na_wifi_ssid(int32_t i, uint8_t* out, size_t cap);
int32_t tb_na_wifi_signal(int32_t i);
int32_t tb_na_wifi_secured(int32_t i);
int32_t tb_na_wifi_connected(int32_t i);
}

namespace {

std::string utf8_text(int32_t (*fn)(int32_t, uint8_t*, size_t), int32_t i, bool* ok) {
    uint8_t buf[1024];
    const int32_t n = fn(i, buf, sizeof(buf));
    if (n < 0) {
        if (ok) *ok = false;
        return "<err>";
    }
    if (ok) *ok = true;
    return std::string(reinterpret_cast<const char*>(buf), static_cast<size_t>(n));
}

// Quotes a UTF-8 byte string for the log: escapes quotes/backslashes and non-printable bytes.
std::string quote(const std::string& s) {
    std::string out = "\"";
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') {
            out.push_back('\\');
            out.push_back(static_cast<char>(c));
        } else if (c >= 0x20 && c < 0x7f) {
            out.push_back(static_cast<char>(c));
        } else {
            char hex[8];
            std::snprintf(hex, sizeof(hex), "\\x%02X", static_cast<unsigned>(c));
            out += hex;
        }
    }
    out.push_back('"');
    return out;
}

} // namespace

int main() {
    std::printf("probe=net_audio\n");

    // ---- audio sessions ----
    const int32_t sn = tb_na_sessions_refresh();
    const int32_t sc = tb_na_session_count();
    std::printf("sessions n=%d cached=%d\n", static_cast<int>(sn), static_cast<int>(sc));
    for (int32_t i = 0; i < sc; ++i) {
        bool ok = false;
        const std::string nm = utf8_text(tb_na_session_name, i, &ok);
        std::printf("session i=%d pid=%d vol=%d mute=%d name=%s\n",
                    static_cast<int>(i), static_cast<int>(tb_na_session_pid(i)),
                    static_cast<int>(tb_na_session_vol(i)),
                    static_cast<int>(tb_na_session_mute(i)), quote(nm).c_str());
    }

    // ---- render endpoints ----
    const int32_t on = tb_na_outputs_refresh();
    const int32_t oc = tb_na_output_count();
    const int32_t od = tb_na_output_default();
    const int32_t sup = tb_na_output_switch_supported();
    std::printf("outputs n=%d cached=%d default_index=%d switch_supported=%d\n",
                static_cast<int>(on), static_cast<int>(oc), static_cast<int>(od),
                static_cast<int>(sup));
    for (int32_t i = 0; i < oc; ++i) {
        bool ok = false;
        const std::string nm = utf8_text(tb_na_output_name, i, &ok);
        std::printf("output i=%d default=%d name=%s\n", static_cast<int>(i),
                    static_cast<int>(tb_na_output_is_default(i)), quote(nm).c_str());
    }

    // ---- wifi (read-only list; no WlanScan) ----
    const int32_t wa = tb_na_wifi_available();
    const int32_t wn = tb_na_wifi_refresh();
    const int32_t wc = tb_na_wifi_count();
    const int32_t wi = tb_na_wifi_ifaces();
    std::printf("wifi_avail=%d wifi_ifaces=%d wifi n=%d cached=%d\n",
                static_cast<int>(wa), static_cast<int>(wi), static_cast<int>(wn),
                static_cast<int>(wc));
    std::string cur;
    for (int32_t i = 0; i < wc; ++i) {
        bool ok = false;
        const std::string ssid = utf8_text(tb_na_wifi_ssid, i, &ok);
        const int32_t sig = tb_na_wifi_signal(i);
        const int32_t sec = tb_na_wifi_secured(i);
        const int32_t con = tb_na_wifi_connected(i);
        if (con == 1) cur = ssid;
        std::printf("wifi_entry i=%d signal=%d secured=%d connected=%d ssid=%s\n",
                    static_cast<int>(i), static_cast<int>(sig), static_cast<int>(sec),
                    static_cast<int>(con), quote(ssid).c_str());
    }
    std::printf("wifi_cur=%s\n", quote(cur).c_str());

    // ---- boundary probes: invalid indices must fail cleanly, never touch hardware ----
    uint8_t tiny[8] = {0};
    std::printf("boundary"
                " name_m1=%d"
                " name_9999=%d"
                " name_null=%d"
                " vol_9999=%d"
                " mute_9999=%d"
                " pid_9999=%d"
                " set_vol_9999=%d"
                " set_mute_9999=%d"
                " out_name_9999=%d"
                " out_default_9999=%d"
                " out_switch_9999=%d"
                " wifi_ssid_9999=%d"
                " wifi_signal_9999=%d"
                " wifi_secured_9999=%d"
                " wifi_connected_9999=%d"
                "\n",
                static_cast<int>(tb_na_session_name(-1, tiny, sizeof(tiny))),
                static_cast<int>(tb_na_session_name(9999, tiny, sizeof(tiny))),
                static_cast<int>(tb_na_session_name(0, nullptr, 0)),
                static_cast<int>(tb_na_session_vol(9999)),
                static_cast<int>(tb_na_session_mute(9999)),
                static_cast<int>(tb_na_session_pid(9999)),
                static_cast<int>(tb_na_session_set_vol(9999, 50)),
                static_cast<int>(tb_na_session_set_mute(9999, 1)),
                static_cast<int>(tb_na_output_name(9999, tiny, sizeof(tiny))),
                static_cast<int>(tb_na_output_is_default(9999)),
                static_cast<int>(tb_na_output_switch(9999)),
                static_cast<int>(tb_na_wifi_ssid(9999, tiny, sizeof(tiny))),
                static_cast<int>(tb_na_wifi_signal(9999)),
                static_cast<int>(tb_na_wifi_secured(9999)),
                static_cast<int>(tb_na_wifi_connected(9999)));
    return 0;
}
