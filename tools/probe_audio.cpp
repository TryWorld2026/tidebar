// PRD-ID: D-02, X-08
// Console probe for win/net_audio.cpp (tb_na_*).
//   * enumerates per-app audio sessions, render endpoints, microphone state and Wi-Fi networks;
//   * calls session setters ONLY with out-of-range indices (must fail with 0, changes nothing);
//   * reversible self-tests (skipped with --readonly): toggles the default microphone mute once
//     and immediately restores it to the recorded original value; when >= 2 render endpoints
//     exist, switches the default output to another endpoint and immediately switches back,
//     verifying both read-backs (with 1 endpoint only the idempotent self-switch + invalid index
//     are checked). The original state is always restored before exit;
//   * never changes application volumes, never calls WlanConnect / WlanSetProfile / WlanScan.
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
int32_t tb_na_output_set_default(int32_t i);
int32_t tb_na_mic_avail();
int32_t tb_na_mic_vol();
int32_t tb_na_mic_muted();
int32_t tb_na_mic_set_mute(int32_t on);
int32_t tb_na_mic_set_vol(int32_t pct);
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

int main(int argc, char** argv) {
    bool readonly = false;
    for (int a = 1; a < argc; ++a) {
        if (std::strcmp(argv[a], "--readonly") == 0) readonly = true;
    }
    std::printf("probe=net_audio\n");
    std::printf("mode=%s\n", readonly ? "readonly" : "reversible");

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

    // ---- default microphone (eCapture): read, then reversible mute toggle ----
    const int32_t mavail = tb_na_mic_avail();
    const int32_t mvol = tb_na_mic_vol();
    const int32_t mmuted = tb_na_mic_muted();
    std::printf("mic avail=%d vol=%d muted=%d\n", static_cast<int>(mavail),
                static_cast<int>(mvol), static_cast<int>(mmuted));
    if (readonly) {
        std::printf("mic_test skipped=1\n");
    } else if (mavail == 1 && (mmuted == 0 || mmuted == 1)) {
        const int32_t orig = mmuted;
        const int32_t target = orig != 0 ? 0 : 1;
        const int32_t t_set = tb_na_mic_set_mute(target);
        const int32_t t_read = tb_na_mic_muted();
        // Always restore, even if the toggle failed.
        const int32_t r_set = tb_na_mic_set_mute(orig);
        const int32_t r_read = tb_na_mic_muted();
        const int32_t end = tb_na_mic_muted();
        const int32_t restored = (end == orig && r_read == orig) ? 1 : 0;
        std::printf("mic_test tested=1 orig=%d target=%d toggle_set=%d toggle_read=%d "
                    "restore_set=%d restore_read=%d end=%d restored=%d\n",
                    static_cast<int>(orig), static_cast<int>(target), static_cast<int>(t_set),
                    static_cast<int>(t_read), static_cast<int>(r_set), static_cast<int>(r_read),
                    static_cast<int>(end), static_cast<int>(restored));
    } else {
        std::printf("mic_test tested=0 orig=%d restored=0 reason=unavailable\n",
                    static_cast<int>(mmuted));
    }

    // ---- default output switch (reversible: other endpoint -> back to original) ----
    if (readonly) {
        std::printf("output_switch_test skipped=1\n");
    } else if (oc == 1) {
        // Single endpoint: only the idempotent self-switch and invalid index are exercised.
        const int32_t self_set = tb_na_output_set_default(0);
        const int32_t self_def = tb_na_output_default();
        const int32_t invalid = tb_na_output_set_default(9999);
        std::printf("output_switch_test tested=0 endpoints=1 self_set=%d self_default=%d "
                    "invalid=%d restored=1\n",
                    static_cast<int>(self_set), static_cast<int>(self_def),
                    static_cast<int>(invalid));
    } else if (oc > 1) {
        int32_t d0 = od;
        if (d0 < 0 || d0 >= oc) d0 = 0;
        const int32_t d1 = (d0 + 1) % oc;
        const int32_t sw = tb_na_output_set_default(d1);
        const int32_t mid = tb_na_output_default();
        const int32_t mid_flag = tb_na_output_is_default(d1);
        const int32_t back = tb_na_output_set_default(d0);
        const int32_t end = tb_na_output_default();
        const int32_t end_flag = tb_na_output_is_default(d0);
        const int32_t invalid = tb_na_output_set_default(9999);
        const int32_t restored = (end == d0 && end_flag == 1) ? 1 : 0;
        std::printf("output_switch_test tested=1 endpoints=%d d0=%d d1=%d switch_set=%d "
                    "default_after=%d is_default_d1=%d restore_set=%d default_back=%d "
                    "is_default_d0=%d invalid=%d restored=%d\n",
                    static_cast<int>(oc), static_cast<int>(d0), static_cast<int>(d1),
                    static_cast<int>(sw), static_cast<int>(mid), static_cast<int>(mid_flag),
                    static_cast<int>(back), static_cast<int>(end), static_cast<int>(end_flag),
                    static_cast<int>(invalid), static_cast<int>(restored));
    } else {
        std::printf("output_switch_test tested=0 endpoints=0 restored=1\n");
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
