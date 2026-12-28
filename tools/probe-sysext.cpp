// PRD-ID: D-02, X-08, M3
// Console runtime probe for win/sys_ext.cpp. Non-destructive: write calls are only made
// with the value already in effect (volume/mute/brightness/power plan/bluetooth state and
// the already-default render endpoint), so running it changes nothing on the machine.
#include <windows.h>

#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>

extern "C" {
int32_t tb_wifi_state();
int32_t tb_wifi_ssid(uint8_t* out, size_t cap);
int32_t tb_wifi_signal();
int32_t tb_bt_available();
int32_t tb_bt_enabled();
int32_t tb_bt_set_enabled(int32_t on);
int32_t tb_audio_volume();
int32_t tb_audio_set_volume(int32_t v);
int32_t tb_audio_muted();
int32_t tb_audio_set_muted(int32_t m);
int32_t tb_audio_device_count();
int32_t tb_audio_device_name(int32_t i, uint8_t* out, size_t cap);
int32_t tb_audio_default_device();
int32_t tb_audio_set_default_device(int32_t i);
int32_t tb_power_plan_count();
int32_t tb_power_plan_name(int32_t i, uint8_t* out, size_t cap);
int32_t tb_power_plan_active();
int32_t tb_power_plan_set(int32_t i);
int32_t tb_brightness_get();
int32_t tb_brightness_set(int32_t v);
}

namespace {

std::string utf8_name(int32_t (*fn)(int32_t, uint8_t*, size_t), int32_t i) {
    uint8_t buf[512];
    const int32_t n = fn(i, buf, sizeof(buf));
    if (n < 0) return "<err>";
    return std::string(reinterpret_cast<const char*>(buf), static_cast<size_t>(n));
}

void line(const char* section, const char* label, long long value) {
    std::printf("  %-28s %lld\n", label, value);
}

} // namespace

int main(int argc, char** argv) {
    bool bt_roundtrip = false;
    for (int i = 1; i < argc; ++i) {
        if (std::strcmp(argv[i], "--bt-roundtrip") == 0) bt_roundtrip = true;
    }
    std::printf("Tidebar sys_ext probe%s\n", bt_roundtrip ? " (bt roundtrip)" : "");
    std::printf("=====================\n");

    // ---- Wi-Fi ----
    std::printf("[Wi-Fi]\n");
    const int32_t wstate = tb_wifi_state();
    line("wifi", "tb_wifi_state", wstate);
    uint8_t ssid[256] = {0};
    const int32_t slen = tb_wifi_ssid(ssid, sizeof(ssid));
    line("wifi", "tb_wifi_ssid(buf512)", slen);
    if (slen > 0) {
        std::printf("  %-28s \"%s\"\n", "ssid", std::string(reinterpret_cast<char*>(ssid), (size_t)slen).c_str());
    }
    line("wifi", "tb_wifi_ssid(null,0)", tb_wifi_ssid(nullptr, 0));
    line("wifi", "tb_wifi_signal", tb_wifi_signal());

    // ---- Bluetooth ----
    std::printf("[Bluetooth]\n");
    const int32_t bt_avail = tb_bt_available();
    const int32_t bt_on = tb_bt_enabled();
    line("bt", "tb_bt_available", bt_avail);
    line("bt", "tb_bt_enabled", bt_on);
    if (bt_avail) {
        // Only re-request the state already in effect (no toggle).
        line("bt", "tb_bt_set_enabled(current)", tb_bt_set_enabled(bt_on));
        line("bt", "tb_bt_enabled(after)", tb_bt_enabled());
    } else {
        line("bt", "tb_bt_set_enabled(skip:no radio)", -1);
    }
    if (bt_avail && bt_roundtrip) {
        // Destructive OPT-IN test: request On, read back, then restore the original state.
        line("bt", "roundtrip set(1)", tb_bt_set_enabled(1));
        line("bt", "roundtrip enabled(1)", tb_bt_enabled());
        line("bt", "roundtrip set(0)", tb_bt_set_enabled(0));
        line("bt", "roundtrip enabled(0)", tb_bt_enabled());
        line("bt", "roundtrip restore", tb_bt_set_enabled(bt_on));
        line("bt", "roundtrip enabled(restored)", tb_bt_enabled());
    }

    // ---- Audio volume / mute ----
    std::printf("[Audio default render endpoint]\n");
    const int32_t vol = tb_audio_volume();
    line("audio", "tb_audio_volume", vol);
    if (vol >= 0) {
        line("audio", "tb_audio_set_volume(same)", tb_audio_set_volume(vol));
        line("audio", "tb_audio_volume(after)", tb_audio_volume());
    }
    line("audio", "tb_audio_set_volume(-1)", tb_audio_set_volume(-1));
    line("audio", "tb_audio_set_volume(101)", tb_audio_set_volume(101));
    const int32_t muted = tb_audio_muted();
    line("audio", "tb_audio_muted", muted);
    if (muted >= 0) {
        line("audio", "tb_audio_set_muted(same)", tb_audio_set_muted(muted));
        line("audio", "tb_audio_muted(after)", tb_audio_muted());
    }

    // ---- Audio render endpoint list + default switch attempt ----
    std::printf("[Audio render endpoints / IPolicyConfig]\n");
    const int32_t n_dev = tb_audio_device_count();
    line("audio", "tb_audio_device_count", n_dev);
    if (n_dev > 0) {
        for (int32_t i = 0; i < n_dev; ++i) {
            std::printf("  device[%d] = \"%s\"\n", (int)i, utf8_name(tb_audio_device_name, i).c_str());
        }
        const int32_t def = tb_audio_default_device();
        line("audio", "tb_audio_default_device", def);
        if (def >= 0) {
            // Explicit call, but targeting the endpoint already default: tests the
            // interface without changing system state.
            line("audio", "tb_audio_set_default_device(def)", tb_audio_set_default_device(def));
            line("audio", "tb_audio_default_device(after)", tb_audio_default_device());
        }
    }
    uint8_t tmp[64];
    line("audio", "tb_audio_device_name(999)", tb_audio_device_name(999, tmp, sizeof(tmp)));

    // ---- Power plans ----
    std::printf("[Power plans]\n");
    const int32_t n_plans = tb_power_plan_count();
    line("power", "tb_power_plan_count", n_plans);
    if (n_plans > 0) {
        for (int32_t i = 0; i < n_plans; ++i) {
            uint8_t buf[512];
            const int32_t n = tb_power_plan_name(i, buf, sizeof(buf));
            std::string name = n < 0 ? "<err>"
                                     : std::string(reinterpret_cast<char*>(buf), (size_t)n);
            std::printf("  plan[%d] = \"%s\"\n", (int)i, name.c_str());
        }
        const int32_t act = tb_power_plan_active();
        line("power", "tb_power_plan_active", act);
        if (act >= 0) {
            line("power", "tb_power_plan_set(active)", tb_power_plan_set(act));
            line("power", "tb_power_plan_active(after)", tb_power_plan_active());
        }
    }

    // ---- Brightness ----
    std::printf("[Monitor brightness]\n");
    const int32_t br = tb_brightness_get();
    line("bright", "tb_brightness_get", br);
    if (br >= 0) {
        line("bright", "tb_brightness_set(same)", tb_brightness_set(br));
        line("bright", "tb_brightness_get(after)", tb_brightness_get());
    }
    line("bright", "tb_brightness_set(101)", tb_brightness_set(101));

    std::printf("[Done]\n");
    return 0;
}
