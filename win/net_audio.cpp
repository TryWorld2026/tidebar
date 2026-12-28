// PRD-ID: D-02, X-08
// Per-application volume mixer + output endpoint list + Wi-Fi network list (read-only), plain
// C ABI `tb_na_*`. Self-contained C++20 TU (does not include native.h) so it can be compiled
// both into dist/tidebar.exe (package.blood c_sources) and into the standalone probe.
//
// Safety contract:
//   * Every export is defensive: 0 / -1 when a capability or device is unavailable, never
//     throws across the ABI.
//   * Audio sessions and endpoints are cached here; refresh_* rebuilds the caches and the
//     getters only read them. Setters re-enumerate, apply, then read back into the cache and
//     return 1 only when the read-back succeeded.
//   * Wi-Fi is read-only enumeration (no WlanConnect, no WlanSetProfile). `wifi_scan()`
//     triggers a radio scan (WlanScan) but never changes association state.
//   * The default output switch uses the isolated undocumented IPolicyConfig COM object the
//     same way win/sys_ext.cpp does; `output_switch_supported()` only instantiates and releases
//     it (read-only probe).

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif

#include <cstdint>
#include <cstddef>
#include <algorithm>
#include <cstring>
#include <string>
#include <vector>

#include <objbase.h>
#include <mmdeviceapi.h>
#include <audiopolicy.h>
#include <endpointvolume.h>
#include <propsys.h>
#include <wlanapi.h>

namespace {

// Balances CoInitializeEx only when this call actually initialized COM; a thread that is
// already STA (RPC_E_CHANGED_MODE) keeps working without an unbalanced uninit.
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

struct SrwGuard {
    SRWLOCK* lock;
    explicit SrwGuard(SRWLOCK* l) : lock(l) { AcquireSRWLockExclusive(lock); }
    ~SrwGuard() { ReleaseSRWLockExclusive(lock); }
    SrwGuard(const SrwGuard&) = delete;
    SrwGuard& operator=(const SrwGuard&) = delete;
};

SRWLOCK g_lock = SRWLOCK_INIT;

int32_t clamp_pct(int32_t v) {
    return v < 0 ? 0 : (v > 100 ? 100 : v);
}

int32_t scalar_to_pct(float scalar) {
    if (!(scalar > 0.0f)) return 0;
    const float scaled = scalar * 100.0f + 0.5f;
    return clamp_pct(static_cast<int32_t>(scaled));
}

// Writes up to cap bytes of UTF-8 (no terminator). Returns bytes written, -1 on bad args.
int32_t write_utf8(const wchar_t* data, size_t len, uint8_t* out, size_t cap) {
    if (!out || cap == 0) return -1;
    if (len == 0) return 0;
    const int in_len = static_cast<int>(std::min<size_t>(len, 2147483647u));
    const int out_cap = static_cast<int>(std::min<size_t>(cap, 2147483647u));
    const int n = WideCharToMultiByte(CP_UTF8, 0, data, in_len, reinterpret_cast<char*>(out),
                                      out_cap, nullptr, nullptr);
    return n > 0 ? n : -1;
}

void append_u32(std::wstring& s, uint32_t v) {
    wchar_t tmp[16];
    int n = 0;
    if (v == 0) {
        tmp[n++] = L'0';
    } else {
        while (v > 0 && n < 15) {
            tmp[n++] = static_cast<wchar_t>(L'0' + (v % 10u));
            v /= 10u;
        }
    }
    while (n > 0) s.push_back(tmp[--n]);
}

// ============================================================================
// Audio sessions (Core Audio)
// ============================================================================

constexpr size_t kMaxSessions = 64;

struct SessionEntry {
    int32_t pid = 0;
    int32_t slot = -1;  // ordinal in IAudioSessionEnumerator at refresh time
    int32_t vol = -1;   // 0..100, -1 unavailable
    int32_t mute = -1;  // 0/1, -1 unavailable
    std::wstring name;
};

std::vector<SessionEntry> g_sessions;

std::wstring process_display_name(DWORD pid) {
    if (pid == 0) return std::wstring();
    HANDLE h = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pid);
    if (!h) {
        std::wstring fallback = L"应用 ";
        append_u32(fallback, pid);
        return fallback;
    }
    wchar_t buf[1024];
    DWORD len = static_cast<DWORD>(sizeof(buf) / sizeof(buf[0]));
    std::wstring name;
    if (QueryFullProcessImageNameW(h, 0, buf, &len) && len > 0) {
        std::wstring full(buf, len);
        size_t slash = full.find_last_of(L"\\/");
        name = slash == std::wstring::npos ? full : full.substr(slash + 1);
        // Strip a trailing ".exe" (case-insensitive on the ASCII letters).
        if (name.size() > 4) {
            std::wstring tail = name.substr(name.size() - 4);
            for (wchar_t& c : tail) {
                if (c >= L'A' && c <= L'Z') c = static_cast<wchar_t>(c - L'A' + L'a');
            }
            if (tail == L".exe") name.resize(name.size() - 4);
        }
    }
    CloseHandle(h);
    if (name.empty()) {
        std::wstring fallback = L"应用 ";
        append_u32(fallback, pid);
        return fallback;
    }
    return name;
}

// Opens ISimpleAudioVolume for the session matching (pid, slot). Prefers the exact enumerator
// slot when the process id still matches, otherwise the first session of that process.
ISimpleAudioVolume* open_session_volume(int32_t pid, int32_t slot) {
    ComInit com;
    IMMDeviceEnumerator* enumerator = nullptr;
    if (FAILED(CoCreateInstance(__uuidof(MMDeviceEnumerator), nullptr, CLSCTX_ALL,
                                __uuidof(IMMDeviceEnumerator),
                                reinterpret_cast<void**>(&enumerator))) || !enumerator) {
        return nullptr;
    }
    IMMDevice* device = nullptr;
    const HRESULT hr_dev = enumerator->GetDefaultAudioEndpoint(eRender, eConsole, &device);
    enumerator->Release();
    if (FAILED(hr_dev) || !device) return nullptr;

    IAudioSessionManager2* manager = nullptr;
    const HRESULT hr_mgr = device->Activate(__uuidof(IAudioSessionManager2), CLSCTX_ALL, nullptr,
                                            reinterpret_cast<void**>(&manager));
    device->Release();
    if (FAILED(hr_mgr) || !manager) return nullptr;

    IAudioSessionEnumerator* sessions = nullptr;
    const HRESULT hr_enum = manager->GetSessionEnumerator(&sessions);
    manager->Release();
    if (FAILED(hr_enum) || !sessions) return nullptr;

    ISimpleAudioVolume* fallback = nullptr;
    ISimpleAudioVolume* exact = nullptr;
    int count = 0;
    sessions->GetCount(&count);
    for (int i = 0; i < count && !exact; ++i) {
        IAudioSessionControl* ctl = nullptr;
        if (FAILED(sessions->GetSession(i, &ctl)) || !ctl) continue;
        IAudioSessionControl2* ctl2 = nullptr;
        DWORD spid = 0;
        if (SUCCEEDED(ctl->QueryInterface(__uuidof(IAudioSessionControl2),
                                          reinterpret_cast<void**>(&ctl2))) && ctl2) {
            ctl2->GetProcessId(&spid);
            ctl2->Release();
        }
        if (static_cast<int32_t>(spid) != pid) {
            ctl->Release();
            continue;
        }
        ISimpleAudioVolume* vol = nullptr;
        if (SUCCEEDED(ctl->QueryInterface(__uuidof(ISimpleAudioVolume),
                                          reinterpret_cast<void**>(&vol))) && vol) {
            if (i == slot) {
                exact = vol;
            } else if (!fallback) {
                fallback = vol;
            } else {
                vol->Release();
            }
        }
        ctl->Release();
    }
    sessions->Release();
    if (exact) {
        if (fallback) fallback->Release();
        return exact;
    }
    return fallback;
}

bool refresh_sessions_impl(std::vector<SessionEntry>& out) {
    out.clear();
    ComInit com;
    IMMDeviceEnumerator* enumerator = nullptr;
    if (FAILED(CoCreateInstance(__uuidof(MMDeviceEnumerator), nullptr, CLSCTX_ALL,
                                __uuidof(IMMDeviceEnumerator),
                                reinterpret_cast<void**>(&enumerator))) || !enumerator) {
        return false;
    }
    IMMDevice* device = nullptr;
    const HRESULT hr_dev = enumerator->GetDefaultAudioEndpoint(eRender, eConsole, &device);
    enumerator->Release();
    if (FAILED(hr_dev) || !device) return false;

    IAudioSessionManager2* manager = nullptr;
    const HRESULT hr_mgr = device->Activate(__uuidof(IAudioSessionManager2), CLSCTX_ALL, nullptr,
                                            reinterpret_cast<void**>(&manager));
    device->Release();
    if (FAILED(hr_mgr) || !manager) return false;

    IAudioSessionEnumerator* sessions = nullptr;
    const HRESULT hr_enum = manager->GetSessionEnumerator(&sessions);
    manager->Release();
    if (FAILED(hr_enum) || !sessions) return false;

    int count = 0;
    sessions->GetCount(&count);
    for (int i = 0; i < count && out.size() < kMaxSessions; ++i) {
        IAudioSessionControl* ctl = nullptr;
        if (FAILED(sessions->GetSession(i, &ctl)) || !ctl) continue;
        SessionEntry e;
        e.slot = i;
        IAudioSessionControl2* ctl2 = nullptr;
        if (SUCCEEDED(ctl->QueryInterface(__uuidof(IAudioSessionControl2),
                                          reinterpret_cast<void**>(&ctl2))) && ctl2) {
            DWORD pid = 0;
            if (SUCCEEDED(ctl2->GetProcessId(&pid))) e.pid = static_cast<int32_t>(pid);
            ctl2->Release();
        }
        ISimpleAudioVolume* vol = nullptr;
        if (SUCCEEDED(ctl->QueryInterface(__uuidof(ISimpleAudioVolume),
                                          reinterpret_cast<void**>(&vol))) && vol) {
            float scalar = 0.0f;
            BOOL muted = FALSE;
            if (SUCCEEDED(vol->GetMasterVolume(&scalar))) e.vol = scalar_to_pct(scalar);
            if (SUCCEEDED(vol->GetMute(&muted))) e.mute = muted ? 1 : 0;
            vol->Release();
        }
        ctl->Release();
        // pid == 0 is the system-sounds session; sessions without an ISimpleAudioVolume are
        // not volume-controllable. Both are skipped rather than listed as dead rows.
        if (e.pid <= 0 || e.vol < 0) continue;
        e.name = process_display_name(static_cast<DWORD>(e.pid));
        if (e.name.empty()) continue;
        out.push_back(std::move(e));
    }
    sessions->Release();
    return true;
}

// ============================================================================
// Render endpoints + IPolicyConfig default switch
// ============================================================================

// PKEY_Device_FriendlyName {a45c254e-df1c-4efd-8020-67d146a850e0}, 14 — spelled out locally
// so the TU links without functiondiscoverykeys_devpkey.h / uuid.lib.
const PROPERTYKEY kPkeyDeviceFriendlyName = {
    {0xa45c254e, 0xdf1c, 0x4efd, {0x80, 0x20, 0x67, 0xd1, 0x46, 0xa8, 0x50, 0xe0}}, 14};

struct OutputEntry {
    std::wstring name;
    std::wstring id;
    int32_t is_default = 0;
};

std::vector<OutputEntry> g_outputs;

std::wstring default_render_id(IMMDeviceEnumerator* enumerator) {
    std::wstring out;
    IMMDevice* def = nullptr;
    if (SUCCEEDED(enumerator->GetDefaultAudioEndpoint(eRender, eConsole, &def)) && def) {
        LPWSTR id = nullptr;
        if (SUCCEEDED(def->GetId(&id)) && id) {
            out = id;
            CoTaskMemFree(id);
        }
        def->Release();
    }
    return out;
}

bool refresh_outputs_impl(std::vector<OutputEntry>& out) {
    out.clear();
    ComInit com;
    IMMDeviceEnumerator* enumerator = nullptr;
    if (FAILED(CoCreateInstance(__uuidof(MMDeviceEnumerator), nullptr, CLSCTX_ALL,
                                __uuidof(IMMDeviceEnumerator),
                                reinterpret_cast<void**>(&enumerator))) || !enumerator) {
        return false;
    }
    const std::wstring def_id = default_render_id(enumerator);

    IMMDeviceCollection* collection = nullptr;
    const HRESULT hr_col = enumerator->EnumAudioEndpoints(eRender, DEVICE_STATE_ACTIVE,
                                                          &collection);
    if (FAILED(hr_col) || !collection) {
        enumerator->Release();
        return false;
    }
    UINT count = 0;
    collection->GetCount(&count);
    for (UINT i = 0; i < count && out.size() < 32; ++i) {
        IMMDevice* device = nullptr;
        if (FAILED(collection->Item(i, &device)) || !device) continue;
        OutputEntry e;
        LPWSTR id = nullptr;
        if (SUCCEEDED(device->GetId(&id)) && id) {
            e.id = id;
            CoTaskMemFree(id);
        }
        IPropertyStore* store = nullptr;
        if (SUCCEEDED(device->OpenPropertyStore(STGM_READ, &store)) && store) {
            PROPVARIANT pv;
            PropVariantInit(&pv);
            if (SUCCEEDED(store->GetValue(kPkeyDeviceFriendlyName, &pv)) &&
                pv.vt == VT_LPWSTR && pv.pwszVal) {
                e.name = pv.pwszVal;
            }
            PropVariantClear(&pv);
            store->Release();
        }
        device->Release();
        if (e.name.empty()) {
            e.name = L"输出设备 ";
            append_u32(e.name, static_cast<uint32_t>(i + 1));
        }
        e.is_default = (!def_id.empty() && e.id == def_id) ? 1 : 0;
        out.push_back(std::move(e));
    }
    collection->Release();
    enumerator->Release();
    return true;
}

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

// CLSID_CPolicyConfigClient {870af99c-171d-4f9e-af0d-e63df40c2bc9}
const CLSID kClsidPolicyConfigClient = {
    0x870af99c, 0x171d, 0x4f9e, {0xaf, 0x0d, 0xe6, 0x3d, 0xf4, 0x0c, 0x2b, 0xc9}};
// IID_IPolicyConfig (Win10) {f8679f50-850a-41cf-9c72-430f290290c8}
const IID kIidPolicyConfig = {
    0xf8679f50, 0x850a, 0x41cf, {0x9c, 0x72, 0x43, 0x0f, 0x29, 0x02, 0x90, 0xc8}};

IPolicyConfig* create() {
    IPolicyConfig* pc = nullptr;
    const HRESULT hr = CoCreateInstance(kClsidPolicyConfigClient, nullptr, CLSCTX_ALL,
                                        kIidPolicyConfig, reinterpret_cast<void**>(&pc));
    if (FAILED(hr) || !pc) return nullptr;
    return pc;
}

// Switches all three roles to `device_id`; returns true when the console default reads back
// as that device id afterwards.
bool set_default_endpoint(const std::wstring& device_id) {
    IPolicyConfig* pc = create();
    if (!pc) return false;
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
    const std::wstring now = default_render_id(enumerator);
    enumerator->Release();
    return !now.empty() && now == device_id;
}

} // namespace policyconfig

// ============================================================================
// Wi-Fi networks (read-only enumeration)
// ============================================================================

struct WifiEntry {
    std::string ssid;  // raw SSID bytes (usually UTF-8), never NUL-terminated
    int32_t signal = 0;
    int32_t secured = 0;
    int32_t connected = 0;
};

std::vector<WifiEntry> g_wifi;
int32_t g_wifi_ifaces = -1;  // -1 unknown, 0 none, N interfaces at last refresh

std::string ssid_bytes(const DOT11_SSID& s) {
    size_t len = s.uSSIDLength;
    if (len > sizeof(s.ucSSID)) len = sizeof(s.ucSSID);
    size_t n = len;
    while (n > 0 && s.ucSSID[n - 1] == 0) --n;
    return std::string(reinterpret_cast<const char*>(s.ucSSID), n);
}

bool wifi_refresh_impl(std::vector<WifiEntry>& out, int32_t& ifaces) {
    out.clear();
    ifaces = 0;
    HANDLE handle = nullptr;
    DWORD negotiated = 0;
    if (WlanOpenHandle(2, nullptr, &negotiated, &handle) != ERROR_SUCCESS || !handle) return false;

    PWLAN_INTERFACE_INFO_LIST iflist = nullptr;
    if (WlanEnumInterfaces(handle, nullptr, &iflist) != ERROR_SUCCESS || !iflist) {
        WlanCloseHandle(handle, nullptr);
        return true;  // wireless service reachable but no interface: honest 0
    }
    ifaces = static_cast<int32_t>(iflist->dwNumberOfItems);

    // Connected SSIDs per interface (wlan_intf_opcode_current_connection).
    std::vector<std::string> current;
    for (DWORD i = 0; i < iflist->dwNumberOfItems; ++i) {
        const GUID& guid = iflist->InterfaceInfo[i].InterfaceGuid;
        DWORD size = 0;
        void* raw = nullptr;
        if (WlanQueryInterface(handle, &guid, wlan_intf_opcode_current_connection, nullptr,
                               &size, &raw, nullptr) == ERROR_SUCCESS && raw) {
            const WLAN_CONNECTION_ATTRIBUTES* attr =
                reinterpret_cast<const WLAN_CONNECTION_ATTRIBUTES*>(raw);
            if (attr->isState == wlan_interface_state_connected) {
                current.push_back(ssid_bytes(attr->wlanAssociationAttributes.dot11Ssid));
            }
            WlanFreeMemory(raw);
        }
    }

    for (DWORD i = 0; i < iflist->dwNumberOfItems && out.size() < 32; ++i) {
        const GUID& guid = iflist->InterfaceInfo[i].InterfaceGuid;
        PWLAN_AVAILABLE_NETWORK_LIST list = nullptr;
        if (WlanGetAvailableNetworkList(handle, &guid, 0, nullptr, &list) != ERROR_SUCCESS || !list) {
            continue;
        }
        for (DWORD j = 0; j < list->dwNumberOfItems && out.size() < 32; ++j) {
            const WLAN_AVAILABLE_NETWORK& net = list->Network[j];
            const std::string ssid = ssid_bytes(net.dot11Ssid);
            if (ssid.empty()) continue;
            bool dup = false;
            for (const WifiEntry& e : out) {
                if (e.ssid == ssid) { dup = true; break; }
            }
            if (dup) continue;
            WifiEntry e;
            e.ssid = ssid;
            e.signal = clamp_pct(static_cast<int32_t>(net.wlanSignalQuality));
            e.secured = net.bSecurityEnabled ? 1 : 0;
            for (const std::string& cur : current) {
                if (cur == ssid) { e.connected = 1; break; }
            }
            out.push_back(std::move(e));
        }
        WlanFreeMemory(list);
    }
    WlanFreeMemory(iflist);
    WlanCloseHandle(handle, nullptr);

    // Stable order across refreshes: connected first, then strongest signal, then SSID.
    std::stable_sort(out.begin(), out.end(), [](const WifiEntry& a, const WifiEntry& b) {
        if (a.connected != b.connected) return a.connected > b.connected;
        if (a.signal != b.signal) return a.signal > b.signal;
        return a.ssid < b.ssid;
    });
    return true;
}

// ============================================================================
// Default capture endpoint (microphone) volume/mute
// ============================================================================

struct MicState {
    int32_t avail = 0;
    int32_t vol = -1;    // 0..100, -1 unavailable
    int32_t muted = -1;  // 0/1, -1 unavailable
};

MicState g_mic;

IAudioEndpointVolume* open_default_capture_volume() {
    ComInit com;
    IMMDeviceEnumerator* enumerator = nullptr;
    if (FAILED(CoCreateInstance(__uuidof(MMDeviceEnumerator), nullptr, CLSCTX_ALL,
                                __uuidof(IMMDeviceEnumerator),
                                reinterpret_cast<void**>(&enumerator))) || !enumerator) {
        return nullptr;
    }
    IMMDevice* device = nullptr;
    const HRESULT hr_dev = enumerator->GetDefaultAudioEndpoint(eCapture, eConsole, &device);
    enumerator->Release();
    if (FAILED(hr_dev) || !device) return nullptr;
    IAudioEndpointVolume* vol = nullptr;
    const HRESULT hr_act = device->Activate(__uuidof(IAudioEndpointVolume), CLSCTX_ALL, nullptr,
                                            reinterpret_cast<void**>(&vol));
    device->Release();
    if (FAILED(hr_act) || !vol) return nullptr;
    return vol;
}

// Fresh read of the default capture endpoint; avail=1 only when GetMute succeeds.
MicState read_mic() {
    MicState s;
    IAudioEndpointVolume* vol = open_default_capture_volume();
    if (!vol) return s;
    float scalar = -1.0f;
    BOOL muted = FALSE;
    const bool ok_vol = SUCCEEDED(vol->GetMasterVolumeLevelScalar(&scalar));
    const bool ok_mute = SUCCEEDED(vol->GetMute(&muted));
    vol->Release();
    if (!ok_mute) return s;
    s.avail = 1;
    s.muted = muted ? 1 : 0;
    if (ok_vol && scalar >= 0.0f) s.vol = scalar_to_pct(scalar);
    return s;
}

// Switches the default render endpoint to cached output `i`; read-back verified.
int32_t switch_output_impl(int32_t i) {
    std::wstring id;
    {
        SrwGuard g(&g_lock);
        if (i < 0 || static_cast<size_t>(i) >= g_outputs.size()) return 0;
        id = g_outputs[static_cast<size_t>(i)].id;
    }
    if (id.empty()) return 0;
    ComInit com;
    if (!policyconfig::set_default_endpoint(id)) return 0;
    SrwGuard g(&g_lock);
    for (size_t k = 0; k < g_outputs.size(); ++k) {
        g_outputs[k].is_default = (g_outputs[k].id == id) ? 1 : 0;
    }
    return 1;
}

} // namespace

// ============================================================================
// Exported C ABI
// ============================================================================

extern "C" {

// ---- per-application audio sessions ----

__declspec(dllexport) int32_t tb_na_sessions_refresh() {
    try {
        std::vector<SessionEntry> fresh;
        refresh_sessions_impl(fresh);
        SrwGuard g(&g_lock);
        g_sessions = std::move(fresh);
        return static_cast<int32_t>(g_sessions.size());
    } catch (...) {
        return 0;
    }
}

__declspec(dllexport) int32_t tb_na_session_count() {
    try {
        SrwGuard g(&g_lock);
        return static_cast<int32_t>(g_sessions.size());
    } catch (...) {
        return 0;
    }
}

__declspec(dllexport) int32_t tb_na_session_name(int32_t i, uint8_t* out, size_t cap) {
    try {
        if (i < 0 || !out || cap == 0) return -1;
        SrwGuard g(&g_lock);
        if (static_cast<size_t>(i) >= g_sessions.size()) return -1;
        const std::wstring& n = g_sessions[static_cast<size_t>(i)].name;
        return write_utf8(n.data(), n.size(), out, cap);
    } catch (...) {
        return -1;
    }
}

__declspec(dllexport) int32_t tb_na_session_vol(int32_t i) {
    try {
        SrwGuard g(&g_lock);
        if (i < 0 || static_cast<size_t>(i) >= g_sessions.size()) return -1;
        return g_sessions[static_cast<size_t>(i)].vol;
    } catch (...) {
        return -1;
    }
}

__declspec(dllexport) int32_t tb_na_session_mute(int32_t i) {
    try {
        SrwGuard g(&g_lock);
        if (i < 0 || static_cast<size_t>(i) >= g_sessions.size()) return -1;
        return g_sessions[static_cast<size_t>(i)].mute;
    } catch (...) {
        return -1;
    }
}

__declspec(dllexport) int32_t tb_na_session_pid(int32_t i) {
    try {
        SrwGuard g(&g_lock);
        if (i < 0 || static_cast<size_t>(i) >= g_sessions.size()) return -1;
        return g_sessions[static_cast<size_t>(i)].pid;
    } catch (...) {
        return -1;
    }
}

__declspec(dllexport) int32_t tb_na_session_set_vol(int32_t i, int32_t v) {
    try {
        const int32_t pct = clamp_pct(v);
        int32_t pid = 0;
        int32_t slot = -1;
        {
            SrwGuard g(&g_lock);
            if (i < 0 || static_cast<size_t>(i) >= g_sessions.size()) return 0;
            pid = g_sessions[static_cast<size_t>(i)].pid;
            slot = g_sessions[static_cast<size_t>(i)].slot;
        }
        ISimpleAudioVolume* vol = open_session_volume(pid, slot);
        if (!vol) return 0;
        const HRESULT hr = vol->SetMasterVolume(static_cast<float>(pct) / 100.0f, nullptr);
        float scalar = -1.0f;
        if (SUCCEEDED(hr)) vol->GetMasterVolume(&scalar);
        vol->Release();
        if (FAILED(hr) || scalar < 0.0f) return 0;
        SrwGuard g(&g_lock);
        if (i >= 0 && static_cast<size_t>(i) < g_sessions.size()) {
            g_sessions[static_cast<size_t>(i)].vol = scalar_to_pct(scalar);
        }
        return 1;
    } catch (...) {
        return 0;
    }
}

__declspec(dllexport) int32_t tb_na_session_set_mute(int32_t i, int32_t on) {
    try {
        int32_t pid = 0;
        int32_t slot = -1;
        {
            SrwGuard g(&g_lock);
            if (i < 0 || static_cast<size_t>(i) >= g_sessions.size()) return 0;
            pid = g_sessions[static_cast<size_t>(i)].pid;
            slot = g_sessions[static_cast<size_t>(i)].slot;
        }
        ISimpleAudioVolume* vol = open_session_volume(pid, slot);
        if (!vol) return 0;
        const HRESULT hr = vol->SetMute(on ? TRUE : FALSE, nullptr);
        BOOL muted = FALSE;
        if (SUCCEEDED(hr)) vol->GetMute(&muted);
        vol->Release();
        if (FAILED(hr)) return 0;
        SrwGuard g(&g_lock);
        if (i >= 0 && static_cast<size_t>(i) < g_sessions.size()) {
            g_sessions[static_cast<size_t>(i)].mute = muted ? 1 : 0;
        }
        return 1;
    } catch (...) {
        return 0;
    }
}

// ---- render endpoints ----

__declspec(dllexport) int32_t tb_na_outputs_refresh() {
    try {
        std::vector<OutputEntry> fresh;
        const bool ok = refresh_outputs_impl(fresh);
        SrwGuard g(&g_lock);
        g_outputs = std::move(fresh);
        return ok ? static_cast<int32_t>(g_outputs.size()) : -1;
    } catch (...) {
        return -1;
    }
}

__declspec(dllexport) int32_t tb_na_output_count() {
    try {
        SrwGuard g(&g_lock);
        return static_cast<int32_t>(g_outputs.size());
    } catch (...) {
        return 0;
    }
}

__declspec(dllexport) int32_t tb_na_output_name(int32_t i, uint8_t* out, size_t cap) {
    try {
        if (i < 0 || !out || cap == 0) return -1;
        SrwGuard g(&g_lock);
        if (static_cast<size_t>(i) >= g_outputs.size()) return -1;
        const std::wstring& n = g_outputs[static_cast<size_t>(i)].name;
        return write_utf8(n.data(), n.size(), out, cap);
    } catch (...) {
        return -1;
    }
}

__declspec(dllexport) int32_t tb_na_output_is_default(int32_t i) {
    try {
        SrwGuard g(&g_lock);
        if (i < 0 || static_cast<size_t>(i) >= g_outputs.size()) return -1;
        return g_outputs[static_cast<size_t>(i)].is_default;
    } catch (...) {
        return -1;
    }
}

__declspec(dllexport) int32_t tb_na_output_default() {
    try {
        SrwGuard g(&g_lock);
        for (size_t i = 0; i < g_outputs.size(); ++i) {
            if (g_outputs[i].is_default) return static_cast<int32_t>(i);
        }
        return -1;
    } catch (...) {
        return -1;
    }
}

// Read-only detection: instantiates and immediately releases IPolicyConfig. Changes nothing.
__declspec(dllexport) int32_t tb_na_output_switch_supported() {
    try {
        ComInit com;
        policyconfig::IPolicyConfig* pc = policyconfig::create();
        if (!pc) return 0;
        pc->Release();
        return 1;
    } catch (...) {
        return 0;
    }
}

// Switches the default render endpoint to cached output `i`, verified by read-back.
__declspec(dllexport) int32_t tb_na_output_switch(int32_t i) {
    try {
        return switch_output_impl(i);
    } catch (...) {
        return 0;
    }
}

// S5b alias with the explicit name used by the audio panel wiring; same verified switch.
__declspec(dllexport) int32_t tb_na_output_set_default(int32_t i) {
    try {
        return switch_output_impl(i);
    } catch (...) {
        return 0;
    }
}

// ---- default microphone (capture endpoint): availability / volume / mute ----

__declspec(dllexport) int32_t tb_na_mic_avail() {
    try {
        if (!open_default_capture_volume()) return 0;
        return read_mic().avail;
    } catch (...) {
        return 0;
    }
}

__declspec(dllexport) int32_t tb_na_mic_vol() {
    try {
        const MicState s = read_mic();
        SrwGuard g(&g_lock);
        g_mic = s;
        return s.avail ? s.vol : -1;
    } catch (...) {
        return -1;
    }
}

__declspec(dllexport) int32_t tb_na_mic_muted() {
    try {
        const MicState s = read_mic();
        SrwGuard g(&g_lock);
        g_mic = s;
        return s.avail ? s.muted : -1;
    } catch (...) {
        return -1;
    }
}

// Sets the default microphone mute state and verifies it by read-back; 1 ok, 0 failed.
__declspec(dllexport) int32_t tb_na_mic_set_mute(int32_t on) {
    try {
        IAudioEndpointVolume* vol = open_default_capture_volume();
        if (!vol) return 0;
        const BOOL target = on ? TRUE : FALSE;
        const HRESULT hr = vol->SetMute(target, nullptr);
        BOOL muted = !target;
        if (SUCCEEDED(hr)) vol->GetMute(&muted);
        vol->Release();
        if (FAILED(hr)) return 0;
        const int32_t got = muted ? 1 : 0;
        SrwGuard g(&g_lock);
        g_mic.avail = 1;
        g_mic.muted = got;
        return got == (on ? 1 : 0) ? 1 : 0;
    } catch (...) {
        return 0;
    }
}

// Sets the default microphone volume (clamped 0..100) and verifies by read-back; 1 ok.
__declspec(dllexport) int32_t tb_na_mic_set_vol(int32_t pct) {
    try {
        const int32_t v = clamp_pct(pct);
        IAudioEndpointVolume* vol = open_default_capture_volume();
        if (!vol) return 0;
        const HRESULT hr = vol->SetMasterVolumeLevelScalar(static_cast<float>(v) / 100.0f, nullptr);
        float scalar = -1.0f;
        if (SUCCEEDED(hr)) vol->GetMasterVolumeLevelScalar(&scalar);
        vol->Release();
        if (FAILED(hr) || scalar < 0.0f) return 0;
        SrwGuard g(&g_lock);
        g_mic.avail = 1;
        g_mic.vol = scalar_to_pct(scalar);
        return 1;
    } catch (...) {
        return 0;
    }
}

// ---- Wi-Fi networks (read-only) ----

__declspec(dllexport) int32_t tb_na_wifi_available() {
    try {
        HANDLE handle = nullptr;
        DWORD negotiated = 0;
        if (WlanOpenHandle(2, nullptr, &negotiated, &handle) != ERROR_SUCCESS || !handle) return 0;
        PWLAN_INTERFACE_INFO_LIST list = nullptr;
        int32_t n = 0;
        if (WlanEnumInterfaces(handle, nullptr, &list) == ERROR_SUCCESS && list) {
            n = static_cast<int32_t>(list->dwNumberOfItems);
            WlanFreeMemory(list);
        }
        WlanCloseHandle(handle, nullptr);
        return n > 0 ? 1 : 0;
    } catch (...) {
        return 0;
    }
}

// Triggers an active scan on every wireless interface. Association state is never touched.
__declspec(dllexport) int32_t tb_na_wifi_scan() {
    try {
        HANDLE handle = nullptr;
        DWORD negotiated = 0;
        if (WlanOpenHandle(2, nullptr, &negotiated, &handle) != ERROR_SUCCESS || !handle) return 0;
        PWLAN_INTERFACE_INFO_LIST list = nullptr;
        int32_t started = 0;
        if (WlanEnumInterfaces(handle, nullptr, &list) == ERROR_SUCCESS && list) {
            for (DWORD i = 0; i < list->dwNumberOfItems; ++i) {
                const GUID& guid = list->InterfaceInfo[i].InterfaceGuid;
                if (WlanScan(handle, &guid, nullptr, nullptr, nullptr) == ERROR_SUCCESS) ++started;
            }
            WlanFreeMemory(list);
        }
        WlanCloseHandle(handle, nullptr);
        return started > 0 ? 1 : 0;
    } catch (...) {
        return 0;
    }
}

__declspec(dllexport) int32_t tb_na_wifi_refresh() {
    try {
        std::vector<WifiEntry> fresh;
        int32_t ifaces = 0;
        wifi_refresh_impl(fresh, ifaces);
        SrwGuard g(&g_lock);
        g_wifi = std::move(fresh);
        g_wifi_ifaces = ifaces;
        return static_cast<int32_t>(g_wifi.size());
    } catch (...) {
        return 0;
    }
}

__declspec(dllexport) int32_t tb_na_wifi_count() {
    try {
        SrwGuard g(&g_lock);
        return static_cast<int32_t>(g_wifi.size());
    } catch (...) {
        return 0;
    }
}

__declspec(dllexport) int32_t tb_na_wifi_ifaces() {
    try {
        SrwGuard g(&g_lock);
        return g_wifi_ifaces;
    } catch (...) {
        return -1;
    }
}

__declspec(dllexport) int32_t tb_na_wifi_ssid(int32_t i, uint8_t* out, size_t cap) {
    try {
        if (!out || cap == 0) return -1;
        SrwGuard g(&g_lock);
        if (i < 0 || static_cast<size_t>(i) >= g_wifi.size()) return -1;
        const std::string& s = g_wifi[static_cast<size_t>(i)].ssid;
        if (s.size() > cap) return -1;
        if (!s.empty()) std::memcpy(out, s.data(), s.size());
        return static_cast<int32_t>(s.size());
    } catch (...) {
        return -1;
    }
}

__declspec(dllexport) int32_t tb_na_wifi_signal(int32_t i) {
    try {
        SrwGuard g(&g_lock);
        if (i < 0 || static_cast<size_t>(i) >= g_wifi.size()) return -1;
        return g_wifi[static_cast<size_t>(i)].signal;
    } catch (...) {
        return -1;
    }
}

__declspec(dllexport) int32_t tb_na_wifi_secured(int32_t i) {
    try {
        SrwGuard g(&g_lock);
        if (i < 0 || static_cast<size_t>(i) >= g_wifi.size()) return -1;
        return g_wifi[static_cast<size_t>(i)].secured;
    } catch (...) {
        return -1;
    }
}

__declspec(dllexport) int32_t tb_na_wifi_connected(int32_t i) {
    try {
        SrwGuard g(&g_lock);
        if (i < 0 || static_cast<size_t>(i) >= g_wifi.size()) return -1;
        return g_wifi[static_cast<size_t>(i)].connected;
    } catch (...) {
        return -1;
    }
}

} // extern "C"
