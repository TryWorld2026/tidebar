// PRD-ID: D-02, X-08, M3
// Quick Settings hardware capabilities (Win32/WinRT, plain C ABI):
//   Wi-Fi state/SSID/signal (wlanapi), Bluetooth radio state + toggle (Windows.Devices.Radios),
//   default render endpoint volume/mute (Core Audio), power plans (powrprof),
//   monitor brightness (dxva2 DDC/CI), render endpoint enumeration + an isolated
//   undocumented IPolicyConfig default-endpoint switch attempt.
// Every export is defensive: 0 / -1 when the capability or hardware is unavailable,
// never throws across the ABI.
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
// WinRT headers pull <chrono>; in C++20 mode that drags <format>/<locale> (msvcprt symbols this
// static-CRT app does not link). Same include order as win/comp_host.cpp and win/media.cpp.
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
// winrt/base.h pulls <format> when __cpp_lib_format is visible; that drags <locale> and its
// msvcprt symbols. Same suppression as win/comp_host.cpp.
#include <version>
#ifdef __cpp_lib_format
#undef __cpp_lib_format
#endif

#include "native.h"

#include <objbase.h>
#include <mmdeviceapi.h>
#include <endpointvolume.h>
#include <mmreg.h>
#include <propsys.h>
#include <wlanapi.h>
#include <powrprof.h>
#include <physicalmonitorenumerationapi.h>
#include <highlevelmonitorconfigurationapi.h>

#include <winrt/base.h>
#include <winrt/Windows.Foundation.h>
#include <winrt/Windows.Foundation.Collections.h>
#include <winrt/Windows.Devices.Radios.h>

#include <algorithm>
#include <climits>
#include <cmath>
#include <cstring>
#include <string>
#include <vector>

namespace {

// Balances CoInitializeEx only when this call actually initialized COM; a thread that
// is already STA (RPC_E_CHANGED_MODE) keeps working without an unbalanced uninit.
struct ComInit {
    bool owned = false;
    ComInit() {
        const HRESULT hr = CoInitializeEx(nullptr, COINIT_MULTITHREADED);
        owned = SUCCEEDED(hr);
    }
    ~ComInit() {
        if (owned) CoUninitialize();
    }
    ComInit(const ComInit&) = delete;
    ComInit& operator=(const ComInit&) = delete;
};

int32_t write_utf8(const wchar_t* data, size_t len, uint8_t* out, size_t cap) {
    if (!out || cap == 0) return -1;
    if (len == 0) return 0;
    const int in_len = static_cast<int>(std::min<size_t>(len, static_cast<size_t>(INT_MAX)));
    const int out_cap = static_cast<int>(std::min<size_t>(cap, static_cast<size_t>(INT_MAX)));
    const int n = WideCharToMultiByte(CP_UTF8, 0, data, in_len, reinterpret_cast<char*>(out), out_cap,
                                      nullptr, nullptr);
    return n > 0 ? n : -1;
}

int clamp_pct(int32_t v) {
    return v < 0 ? 0 : (v > 100 ? 100 : v);
}

// Hardware reads (Wi-Fi / Bluetooth / Core Audio / power plans / DDC/CI brightness) cost tens
// of milliseconds each and panel_quick.draw() calls them on every spring-animation frame. Cache
// each group for ~1 s (GetTickCount64); every setter below updates or invalidates its group so
// a click is reflected on the very next read. All exports run on the single Tidebar UI thread
// (same as the rest of this TU), so plain statics are safe without a lock.
constexpr uint64_t kReadCacheTtlMs = 1000;

uint64_t cache_now_ms() {
    return static_cast<uint64_t>(GetTickCount64());
}

// ---------------------------------------------------------------- Wi-Fi (wlanapi)

struct WifiInfo {
    int state = 0;      // 0 off/disconnected, 1 connected, 2 connecting/authenticating
    int signal = -1;    // 0..100 when connected
    std::string ssid;   // raw SSID bytes (usually UTF-8)
};

WifiInfo wifi_query() {
    WifiInfo info;
    HANDLE handle = nullptr;
    DWORD negotiated = 0;
    if (WlanOpenHandle(2, nullptr, &negotiated, &handle) != ERROR_SUCCESS || !handle) return info;

    PWLAN_INTERFACE_INFO_LIST list = nullptr;
    if (WlanEnumInterfaces(handle, nullptr, &list) == ERROR_SUCCESS && list) {
        int best = 0; // 0 none, 2 connecting, 1 connected
        for (DWORD i = 0; i < list->dwNumberOfItems; ++i) {
            const WLAN_INTERFACE_INFO& itf = list->InterfaceInfo[i];
            int st = 0;
            if (itf.isState == wlan_interface_state_connected) st = 1;
            else if (itf.isState == wlan_interface_state_associating ||
                     itf.isState == wlan_interface_state_authenticating ||
                     itf.isState == wlan_interface_state_discovering) st = 2;
            if (st == 0) continue;

            if (st == 1) {
                DWORD sz = 0;
                PVOID raw = nullptr;
                WLAN_OPCODE_VALUE_TYPE vtype = wlan_opcode_value_type_invalid;
                if (WlanQueryInterface(handle, &itf.InterfaceGuid, wlan_intf_opcode_current_connection,
                                       nullptr, &sz, &raw, &vtype) == ERROR_SUCCESS && raw &&
                    sz >= sizeof(WLAN_CONNECTION_ATTRIBUTES)) {
                    const auto* attrs = static_cast<const WLAN_CONNECTION_ATTRIBUTES*>(raw);
                    if (attrs->isState == wlan_interface_state_connected) {
                        const WLAN_ASSOCIATION_ATTRIBUTES& a = attrs->wlanAssociationAttributes;
                        DWORD slen = a.dot11Ssid.uSSIDLength;
                        if (slen > sizeof(a.dot11Ssid.ucSSID)) slen = sizeof(a.dot11Ssid.ucSSID);
                        info.ssid.assign(reinterpret_cast<const char*>(a.dot11Ssid.ucSSID), slen);
                        info.signal = static_cast<int>(std::min<DWORD>(100, a.wlanSignalQuality));
                        info.state = 1;
                        WlanFreeMemory(raw);
                        break;
                    }
                }
                if (raw) WlanFreeMemory(raw);
            }
            if (st > best) best = st;
        }
        if (info.state == 0 && best == 2) info.state = 2;
        WlanFreeMemory(list);
    }
    WlanCloseHandle(handle, nullptr);
    return info;
}

struct WifiCache {
    bool valid = false;
    uint64_t stamp = 0;
    WifiInfo info;
};

const WifiInfo& wifi_read() {
    static WifiCache cache;
    const uint64_t now = cache_now_ms();
    if (!cache.valid || now - cache.stamp >= kReadCacheTtlMs) {
        cache.info = wifi_query();
        cache.stamp = now;
        cache.valid = true;
    }
    return cache.info;
}

// ------------------------------------------------------- Bluetooth radio (WinRT)

void ensure_winrt() noexcept {
    try {
        winrt::init_apartment(winrt::apartment_type::multi_threaded);
    } catch (...) {
        // RPC_E_CHANGED_MODE (already STA) or similar: WinRT is still usable on this thread.
    }
}

winrt::Windows::Devices::Radios::Radio find_bluetooth_radio() {
    using namespace winrt::Windows::Devices::Radios;
    ensure_winrt();
    auto radios = Radio::GetRadiosAsync().get();
    for (auto const& r : radios) {
        if (r.Kind() == RadioKind::Bluetooth) return r;
    }
    return nullptr;
}

struct BtCache {
    bool valid = false;
    uint64_t stamp = 0;
    int32_t available = 0;
    int32_t enabled = 0;
};

BtCache& bt_cache() {
    static BtCache cache;
    return cache;
}

void bt_refresh() {
    using namespace winrt::Windows::Devices::Radios;
    BtCache& cache = bt_cache();
    try {
        auto radio = find_bluetooth_radio();
        cache.available = radio ? 1 : 0;
        cache.enabled = (radio && radio.State() == RadioState::On) ? 1 : 0;
    } catch (...) {
        cache.available = 0;
        cache.enabled = 0;
    }
    cache.stamp = cache_now_ms();
    cache.valid = true;
}

const BtCache& bt_read() {
    BtCache& cache = bt_cache();
    if (!cache.valid || cache_now_ms() - cache.stamp >= kReadCacheTtlMs) bt_refresh();
    return cache;
}

// ------------------------------------------- Core Audio endpoint volume / devices

bool open_default_render_volume(IAudioEndpointVolume** out) {
    *out = nullptr;
    IMMDeviceEnumerator* enumerator = nullptr;
    HRESULT hr = CoCreateInstance(__uuidof(MMDeviceEnumerator), nullptr, CLSCTX_ALL,
                                  __uuidof(IMMDeviceEnumerator),
                                  reinterpret_cast<void**>(&enumerator));
    if (FAILED(hr) || !enumerator) return false;

    IMMDevice* device = nullptr;
    hr = enumerator->GetDefaultAudioEndpoint(eRender, eConsole, &device);
    enumerator->Release();
    if (FAILED(hr) || !device) return false;

    hr = device->Activate(__uuidof(IAudioEndpointVolume), CLSCTX_ALL, nullptr,
                          reinterpret_cast<void**>(out));
    device->Release();
    if (FAILED(hr) || !*out) {
        if (*out) { (*out)->Release(); *out = nullptr; }
        return false;
    }
    return true;
}

// One MMDevice activation serves both tb_audio_volume() and tb_audio_muted().
struct AudioCache {
    bool valid = false;
    uint64_t stamp = 0;
    int32_t volume = -1;
    int32_t muted = -1;
};

AudioCache& audio_cache() {
    static AudioCache cache;
    return cache;
}

void audio_refresh() {
    AudioCache& cache = audio_cache();
    cache.volume = -1;
    cache.muted = -1;
    try {
        ComInit com;
        IAudioEndpointVolume* vol = nullptr;
        if (open_default_render_volume(&vol)) {
            float scalar = 0.0f;
            BOOL muted = FALSE;
            if (SUCCEEDED(vol->GetMasterVolumeLevelScalar(&scalar))) {
                const long pct = std::lround(static_cast<double>(scalar) * 100.0);
                cache.volume = static_cast<int32_t>(std::clamp<long>(pct, 0, 100));
            }
            if (SUCCEEDED(vol->GetMute(&muted))) cache.muted = muted ? 1 : 0;
            vol->Release();
        }
    } catch (...) {
        // Leave the -1 sentinels (unavailable) on failure.
    }
    cache.stamp = cache_now_ms();
    cache.valid = true;
}

const AudioCache& audio_read() {
    AudioCache& cache = audio_cache();
    if (!cache.valid || cache_now_ms() - cache.stamp >= kReadCacheTtlMs) audio_refresh();
    return cache;
}

// PKEY_Device_FriendlyName {a45c254e-df1c-4efd-8020-67d146a850e0}, 14 — spelled out
// locally so the module links without a propsys GUID library on every toolchain.
const PROPERTYKEY kPkeyDeviceFriendlyName = {
    {0xa45c254e, 0xdf1c, 0x4efd, {0x80, 0x20, 0x67, 0xd1, 0x46, 0xa8, 0x50, 0xe0}}, 14};

struct AudioDeviceInfo {
    std::wstring name;
    std::wstring id;
};

bool enum_render_devices(std::vector<AudioDeviceInfo>& devices) {
    devices.clear();
    IMMDeviceEnumerator* enumerator = nullptr;
    HRESULT hr = CoCreateInstance(__uuidof(MMDeviceEnumerator), nullptr, CLSCTX_ALL,
                                  __uuidof(IMMDeviceEnumerator),
                                  reinterpret_cast<void**>(&enumerator));
    if (FAILED(hr) || !enumerator) return false;

    IMMDeviceCollection* collection = nullptr;
    hr = enumerator->EnumAudioEndpoints(eRender, DEVICE_STATE_ACTIVE, &collection);
    if (FAILED(hr) || !collection) {
        enumerator->Release();
        return false;
    }

    UINT count = 0;
    collection->GetCount(&count);
    devices.reserve(count);
    for (UINT i = 0; i < count; ++i) {
        IMMDevice* device = nullptr;
        if (FAILED(collection->Item(i, &device)) || !device) continue;
        AudioDeviceInfo info;
        LPWSTR id = nullptr;
        if (SUCCEEDED(device->GetId(&id)) && id) {
            info.id = id;
            CoTaskMemFree(id);
        }
        IPropertyStore* store = nullptr;
        if (SUCCEEDED(device->OpenPropertyStore(STGM_READ, &store)) && store) {
            PROPVARIANT pv;
            PropVariantInit(&pv);
            if (SUCCEEDED(store->GetValue(kPkeyDeviceFriendlyName, &pv)) &&
                pv.vt == VT_LPWSTR && pv.pwszVal) {
                info.name = pv.pwszVal;
            }
            PropVariantClear(&pv);
            store->Release();
        }
        device->Release();
        devices.push_back(std::move(info));
    }
    collection->Release();
    enumerator->Release();
    return true;
}

// Calls fn(hPhysicalMonitor, min, cur, max) on the physical monitors of the primary
// display that expose GetMonitorBrightness; stops at the first success.
bool each_brightness_monitor(int (*fn)(HANDLE, DWORD, DWORD, DWORD, void*), void* ctx) {
    const HMONITOR hm = MonitorFromPoint(POINT{0, 0}, MONITOR_DEFAULTTOPRIMARY);
    if (!hm) return false;
    DWORD count = 0;
    if (!GetNumberOfPhysicalMonitorsFromHMONITOR(hm, &count) || count == 0) return false;
    if (count > 32) count = 32;
    std::vector<PHYSICAL_MONITOR> monitors(count);
    if (!GetPhysicalMonitorsFromHMONITOR(hm, count, monitors.data())) return false;
    bool ok = false;
    for (DWORD i = 0; i < count && !ok; ++i) {
        DWORD mn = 0, cur = 0, mx = 0;
        if (GetMonitorBrightness(monitors[i].hPhysicalMonitor, &mn, &cur, &mx) && mx > mn) {
            if (fn(monitors[i].hPhysicalMonitor, mn, cur, mx, ctx) != 0) ok = true;
        }
    }
    DestroyPhysicalMonitors(count, monitors.data());
    return ok;
}

int brightness_read_cb(HANDLE, DWORD mn, DWORD cur, DWORD mx, void* ctx) {
    const long pct = std::lround((static_cast<double>(cur) - mn) * 100.0 /
                                 (static_cast<double>(mx) - mn));
    *static_cast<int32_t*>(ctx) = static_cast<int32_t>(std::clamp<long>(pct, 0, 100));
    return 1;
}

int brightness_write_cb(HANDLE h, DWORD mn, DWORD, DWORD mx, void* ctx) {
    const int32_t v = *static_cast<const int32_t*>(ctx);
    const DWORD target = mn + static_cast<DWORD>(
        (static_cast<unsigned long long>(mx - mn) * static_cast<unsigned>(v)) / 100ull);
    return SetMonitorBrightness(h, target) != FALSE ? 1 : 0;
}

struct BrightCache {
    bool valid = false;
    uint64_t stamp = 0;
    int32_t value = -1;
};

BrightCache& bright_cache() {
    static BrightCache cache;
    return cache;
}

const BrightCache& bright_read() {
    BrightCache& cache = bright_cache();
    if (!cache.valid || cache_now_ms() - cache.stamp >= kReadCacheTtlMs) {
        int32_t result = -1;
        try {
            each_brightness_monitor(brightness_read_cb, &result);
        } catch (...) {
            result = -1;
        }
        cache.value = result;
        cache.stamp = cache_now_ms();
        cache.valid = true;
    }
    return cache;
}

} // namespace

// ============================================================================
// Wi-Fi
// ============================================================================

extern "C" {

__declspec(dllexport) int32_t tb_wifi_state() {
    try {
        return wifi_read().state;
    } catch (...) {
        return 0;
    }
}

__declspec(dllexport) int32_t tb_wifi_ssid(uint8_t* out, size_t cap) {
    try {
        if (!out || cap == 0) return -1;
        const WifiInfo& info = wifi_read();
        if (info.state != 1 || info.ssid.empty()) return 0;
        if (cap < info.ssid.size()) return -1;
        std::memcpy(out, info.ssid.data(), info.ssid.size());
        return static_cast<int32_t>(info.ssid.size());
    } catch (...) {
        return -1;
    }
}

__declspec(dllexport) int32_t tb_wifi_signal() {
    try {
        const WifiInfo& info = wifi_read();
        if (info.state != 1 || info.signal < 0) return -1;
        return static_cast<int32_t>(std::min(100, info.signal));
    } catch (...) {
        return -1;
    }
}

// ============================================================================
// Bluetooth radio (Windows.Devices.Radios)
// ============================================================================

__declspec(dllexport) int32_t tb_bt_available() {
    try {
        return bt_read().available;
    } catch (...) {
        return 0;
    }
}

__declspec(dllexport) int32_t tb_bt_enabled() {
    try {
        return bt_read().enabled;
    } catch (...) {
        return 0;
    }
}

__declspec(dllexport) int32_t tb_bt_set_enabled(int32_t on) {
    try {
        using namespace winrt::Windows::Devices::Radios;
        auto radio = find_bluetooth_radio();
        if (!radio) return 0;
        const RadioState target = on ? RadioState::On : RadioState::Off;
        const RadioAccessStatus status = radio.SetStateAsync(target).get();
        if (status != RadioAccessStatus::Allowed) {
            bt_cache().valid = false;
            return 0;
        }
        const bool ok = radio.State() == target;
        // Update the cached state from the post-write readback (skip the next slow query).
        BtCache& cache = bt_cache();
        cache.available = 1;
        cache.enabled = ok ? 1 : 0;
        cache.stamp = cache_now_ms();
        cache.valid = true;
        return ok ? 1 : 0;
    } catch (...) {
        bt_cache().valid = false;
        return 0;
    }
}

// ============================================================================
// Audio: default render endpoint volume / mute
// ============================================================================

__declspec(dllexport) int32_t tb_audio_volume() {
    try {
        return audio_read().volume;
    } catch (...) {
        return -1;
    }
}

__declspec(dllexport) int32_t tb_audio_set_volume(int32_t v) {
    try {
        if (v < 0 || v > 100) return 0;
        ComInit com;
        IAudioEndpointVolume* vol = nullptr;
        if (!open_default_render_volume(&vol)) {
            audio_cache().valid = false;
            return 0;
        }
        const HRESULT hr = vol->SetMasterVolumeLevelScalar(static_cast<float>(v) / 100.0f, nullptr);
        vol->Release();
        if (FAILED(hr)) {
            audio_cache().valid = false;
            return 0;
        }
        AudioCache& cache = audio_cache();
        if (cache.valid) {
            cache.volume = v;
            cache.stamp = cache_now_ms();
        }
        return 1;
    } catch (...) {
        audio_cache().valid = false;
        return 0;
    }
}

__declspec(dllexport) int32_t tb_audio_muted() {
    try {
        return audio_read().muted;
    } catch (...) {
        return -1;
    }
}

__declspec(dllexport) int32_t tb_audio_set_muted(int32_t m) {
    try {
        ComInit com;
        IAudioEndpointVolume* vol = nullptr;
        if (!open_default_render_volume(&vol)) {
            audio_cache().valid = false;
            return 0;
        }
        const HRESULT hr = vol->SetMute(m ? TRUE : FALSE, nullptr);
        vol->Release();
        if (FAILED(hr)) {
            audio_cache().valid = false;
            return 0;
        }
        AudioCache& cache = audio_cache();
        if (cache.valid) {
            cache.muted = m ? 1 : 0;
            cache.stamp = cache_now_ms();
        }
        return 1;
    } catch (...) {
        audio_cache().valid = false;
        return 0;
    }
}

// ============================================================================
// Audio: render endpoint list (settings UI)
// ============================================================================

__declspec(dllexport) int32_t tb_audio_device_count() {
    try {
        ComInit com;
        std::vector<AudioDeviceInfo> devices;
        if (!enum_render_devices(devices)) return -1;
        return static_cast<int32_t>(devices.size());
    } catch (...) {
        return -1;
    }
}

__declspec(dllexport) int32_t tb_audio_device_name(int32_t i, uint8_t* out, size_t cap) {
    try {
        if (i < 0) return -1;
        ComInit com;
        std::vector<AudioDeviceInfo> devices;
        if (!enum_render_devices(devices)) return -1;
        if (static_cast<size_t>(i) >= devices.size()) return -1;
        const std::wstring& name = devices[static_cast<size_t>(i)].name;
        return write_utf8(name.c_str(), name.size(), out, cap);
    } catch (...) {
        return -1;
    }
}

__declspec(dllexport) int32_t tb_audio_default_device() {
    try {
        ComInit com;
        std::vector<AudioDeviceInfo> devices;
        if (!enum_render_devices(devices)) return -1;
        IMMDeviceEnumerator* enumerator = nullptr;
        if (FAILED(CoCreateInstance(__uuidof(MMDeviceEnumerator), nullptr, CLSCTX_ALL,
                                    __uuidof(IMMDeviceEnumerator),
                                    reinterpret_cast<void**>(&enumerator))) || !enumerator) {
            return -1;
        }
        IMMDevice* def = nullptr;
        const HRESULT hr = enumerator->GetDefaultAudioEndpoint(eRender, eConsole, &def);
        enumerator->Release();
        if (FAILED(hr) || !def) return -1;
        LPWSTR id = nullptr;
        std::wstring def_id;
        if (SUCCEEDED(def->GetId(&id)) && id) {
            def_id = id;
            CoTaskMemFree(id);
        }
        def->Release();
        if (def_id.empty()) return -1;
        for (size_t i = 0; i < devices.size(); ++i) {
            if (devices[i].id == def_id) return static_cast<int32_t>(i);
        }
        return -1;
    } catch (...) {
        return -1;
    }
}

// ============================================================================
// Undocumented IPolicyConfig: switch the default render endpoint.
// Isolated in its own block; only ever called explicitly with the device id of
// an enumerated active render endpoint (never a constructed/invalid id).
// CLSID_CPolicyConfigClient {870af99c-171d-4f9e-af0d-e63df40c2bc9}
// IID_IPolicyConfig          {f8679f50-850a-41cf-9c72-430f290290c8}
// ============================================================================

namespace policyconfig {

struct IPolicyConfig : IUnknown {
    virtual HRESULT STDMETHODCALLTYPE GetMixFormat(PCWSTR, WAVEFORMATEX**) = 0;
    virtual HRESULT STDMETHODCALLTYPE GetDeviceFormat(PCWSTR, INT, WAVEFORMATEX**) = 0;
    virtual HRESULT STDMETHODCALLTYPE ResetDeviceFormat(PCWSTR) = 0;
    virtual HRESULT STDMETHODCALLTYPE SetDeviceFormat(PCWSTR, WAVEFORMATEX*, WAVEFORMATEX*) = 0;
    virtual HRESULT STDMETHODCALLTYPE GetProcessingPeriod(PCWSTR, INT, PINT64, PINT64) = 0;
    virtual HRESULT STDMETHODCALLTYPE SetProcessingPeriod(PCWSTR, PINT64) = 0;
    virtual HRESULT STDMETHODCALLTYPE GetShareMode(PCWSTR, void*) = 0;
    virtual HRESULT STDMETHODCALLTYPE SetShareMode(PCWSTR, void*) = 0;
    virtual HRESULT STDMETHODCALLTYPE GetPropertyValue(PCWSTR, const PROPERTYKEY&, PROPVARIANT*) = 0;
    virtual HRESULT STDMETHODCALLTYPE SetPropertyValue(PCWSTR, const PROPERTYKEY&, PROPVARIANT*) = 0;
    virtual HRESULT STDMETHODCALLTYPE SetDefaultEndpoint(PCWSTR wszDeviceId, ERole eRole) = 0;
    virtual HRESULT STDMETHODCALLTYPE SetEndpointVisibility(PCWSTR, INT) = 0;
};

const CLSID kClsidPolicyConfigClient = {
    0x870af99c, 0x171d, 0x4f9e, {0xaf, 0x0d, 0xe6, 0x3d, 0xf4, 0x0c, 0x2b, 0xc9}};
const IID kIidPolicyConfig = {
    0xf8679f50, 0x850a, 0x41cf, {0x9c, 0x72, 0x43, 0x0f, 0x29, 0x02, 0x90, 0xc8}};

// Switches all three roles to `device_id`; returns true when the console default
// reads back as that device id afterwards.
bool set_default_endpoint(const std::wstring& device_id) {
    IPolicyConfig* pc = nullptr;
    const HRESULT hr = CoCreateInstance(kClsidPolicyConfigClient, nullptr, CLSCTX_ALL,
                                        kIidPolicyConfig, reinterpret_cast<void**>(&pc));
    if (FAILED(hr) || !pc) return false;

    const HRESULT hr_console = pc->SetDefaultEndpoint(device_id.c_str(), eConsole);
    pc->SetDefaultEndpoint(device_id.c_str(), eMultimedia);
    pc->SetDefaultEndpoint(device_id.c_str(), eCommunications);
    pc->Release();
    if (FAILED(hr_console)) return false;

    IMMDeviceEnumerator* enumerator = nullptr;
    if (FAILED(CoCreateInstance(__uuidof(MMDeviceEnumerator), nullptr, CLSCTX_ALL,
                                __uuidof(IMMDeviceEnumerator),
                                reinterpret_cast<void**>(&enumerator))) || !enumerator) {
        return false;
    }
    IMMDevice* def = nullptr;
    const HRESULT hr_def = enumerator->GetDefaultAudioEndpoint(eRender, eConsole, &def);
    enumerator->Release();
    if (FAILED(hr_def) || !def) return false;
    LPWSTR id = nullptr;
    bool same = false;
    if (SUCCEEDED(def->GetId(&id)) && id) {
        same = (device_id == id);
        CoTaskMemFree(id);
    }
    def->Release();
    return same;
}

} // namespace policyconfig

__declspec(dllexport) int32_t tb_audio_set_default_device(int32_t i) {
    try {
        if (i < 0) return 0;
        ComInit com;
        std::vector<AudioDeviceInfo> devices;
        if (!enum_render_devices(devices)) return 0;
        if (static_cast<size_t>(i) >= devices.size()) return 0;
        const std::wstring& id = devices[static_cast<size_t>(i)].id;
        if (id.empty()) return 0;
        return policyconfig::set_default_endpoint(id) ? 1 : 0;
    } catch (...) {
        return 0;
    }
}

// ============================================================================
// Power plans (powrprof)
// ============================================================================

namespace {

bool power_plan_guid(int32_t index, GUID& out) {
    if (index < 0) return false;
    DWORD size = sizeof(GUID);
    return PowerEnumerate(nullptr, nullptr, nullptr, ACCESS_SCHEME,
                          static_cast<DWORD>(index),
                          reinterpret_cast<UCHAR*>(&out), &size) == ERROR_SUCCESS;
}

struct PowerCache {
    bool valid = false;
    uint64_t stamp = 0;
    int32_t count = 0;
    int32_t active = -1;
    std::vector<std::wstring> names;
};

PowerCache& power_cache() {
    static PowerCache cache;
    return cache;
}

// Friendly name for one scheme GUID (same PowrProf calls the export used to do per call).
bool power_plan_friendly(const GUID& g, std::wstring& out) {
    DWORD size = 0;
    DWORD rc = PowerReadFriendlyName(nullptr, &g, nullptr, nullptr, nullptr, &size);
    if ((rc != ERROR_SUCCESS && rc != ERROR_MORE_DATA) || size == 0) return false;
    std::vector<wchar_t> buf(size / sizeof(wchar_t) + 2, L'\0');
    DWORD size2 = static_cast<DWORD>(buf.size() * sizeof(wchar_t));
    rc = PowerReadFriendlyName(nullptr, &g, nullptr, nullptr,
                               reinterpret_cast<UCHAR*>(buf.data()), &size2);
    if (rc != ERROR_SUCCESS) return false;
    size_t len = 0;
    while (len < buf.size() && buf[len] != L'\0') ++len;
    out.assign(buf.data(), len);
    return true;
}

void power_refresh() {
    PowerCache& cache = power_cache();
    cache.names.clear();
    int count = 0;
    GUID g;
    while (count < 256 && power_plan_guid(count, g)) {
        std::wstring name;
        if (!power_plan_friendly(g, name)) name.clear();
        cache.names.push_back(std::move(name));
        ++count;
    }
    cache.count = count;
    cache.active = -1;
    GUID* active = nullptr;
    if (PowerGetActiveScheme(nullptr, &active) == ERROR_SUCCESS && active) {
        const GUID target = *active;
        LocalFree(active);
        for (int i = 0; i < count; ++i) {
            if (power_plan_guid(i, g) && IsEqualGUID(g, target)) { cache.active = i; break; }
        }
    }
    cache.stamp = cache_now_ms();
    cache.valid = true;
}

const PowerCache& power_read() {
    PowerCache& cache = power_cache();
    if (!cache.valid || cache_now_ms() - cache.stamp >= kReadCacheTtlMs) power_refresh();
    return cache;
}

} // namespace

__declspec(dllexport) int32_t tb_power_plan_count() {
    try {
        return power_read().count;
    } catch (...) {
        return -1;
    }
}

__declspec(dllexport) int32_t tb_power_plan_name(int32_t i, uint8_t* out, size_t cap) {
    try {
        if (!out || cap == 0) return -1;
        const PowerCache& cache = power_read();
        if (i < 0 || static_cast<size_t>(i) >= cache.names.size()) return -1;
        const std::wstring& name = cache.names[static_cast<size_t>(i)];
        return write_utf8(name.data(), name.size(), out, cap);
    } catch (...) {
        return -1;
    }
}

__declspec(dllexport) int32_t tb_power_plan_active() {
    try {
        return power_read().active;
    } catch (...) {
        return -1;
    }
}

__declspec(dllexport) int32_t tb_power_plan_set(int32_t i) {
    try {
        GUID g;
        if (!power_plan_guid(i, g)) return 0;
        if (PowerSetActiveScheme(nullptr, &g) != ERROR_SUCCESS) return 0;
        PowerCache& cache = power_cache();
        if (cache.valid) {
            cache.active = i;
            cache.stamp = cache_now_ms();
        }
        return 1;
    } catch (...) {
        return 0;
    }
}

// ============================================================================
// Monitor brightness (dxva2 DDC/CI, primary monitor)
// ============================================================================

__declspec(dllexport) int32_t tb_brightness_get() {
    try {
        return bright_read().value;
    } catch (...) {
        return -1;
    }
}

__declspec(dllexport) int32_t tb_brightness_set(int32_t v) {
    try {
        if (v < 0 || v > 100) return 0;
        int32_t value = v;
        if (!each_brightness_monitor(brightness_write_cb, &value)) {
            bright_cache().valid = false;
            return 0;
        }
        BrightCache& cache = bright_cache();
        if (cache.valid) {
            cache.value = v;
            cache.stamp = cache_now_ms();
        }
        return 1;
    } catch (...) {
        bright_cache().valid = false;
        return 0;
    }
}

} // extern "C"
