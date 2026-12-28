# M3 Spike — D-02 / X-08 Quick Settings hardware APIs (sys_ext)

Date: 2026-12-28. Machine: Windows 11 desktop PC (build 10.0.26300.10251, zh-CN locale, no battery),
1 active render endpoint, 1 exposed power scheme, monitor without usable DDC/CI brightness.

Code under test: `win/sys_ext.cpp` (C ABI), bridge `src/sys_ext_bridge.blood`, console probe `tools/probe-sysext.cpp`.

## Build + run of the probe

```sh
clang++ -std=c++20 -O2 -DNDEBUG -DWINRT_LEAN_AND_MEAN \
  -I"C:/Program Files (x86)/Windows Kits/10/Include/10.0.26100.0/cppwinrt" \
  tools/probe-sysext.cpp win/sys_ext.cpp \
  -lwlanapi -lole32 -loleaut32 -lpowrprof -ldxva2 -lwindowsapp -luser32 \
  -o %TEMP%/probe-sysext.exe
%TEMP%\probe-sysext.exe              # non-destructive: writes only values already in effect
%TEMP%\probe-sysext.exe --bt-roundtrip   # OPT-IN: toggles the BT radio On→Off and restores
```

Libraries actually needed: `wlanapi`, `ole32`, `oleaut32`, `powrprof`, `dxva2`, `windowsapp`, `user32`.
`bthprops` and `propsys` are **not** needed (Radio uses WinRT `windowsapp`; `PKEY_Device_FriendlyName`
is spelled out locally as a `PROPERTYKEY` constant). Note: `lowlevelmonitorconfigurationapi.h`
does not declare `GetMonitorBrightness`; the declarations live in `highlevelmonitorconfigurationapi.h`
(Windows SDK um header; never include the mingw `lowlevelmonitorconfigurationapi.h` for these).
C++/WinRT headers are the SDK projection under `Windows Kits/10/Include/<ver>/cppwinrt`; the
syntax check/standalone build needs `-I` to that directory (the Blood build already supplies it).

## Real probe output (non-destructive run)

```text
Tidebar sys_ext probe
=====================
[Wi-Fi]
  tb_wifi_state                1
  tb_wifi_ssid(buf512)         15
  ssid                         "星级家庭-5G"
  tb_wifi_ssid(null,0)         -1
  tb_wifi_signal               99
[Bluetooth]
  tb_bt_available              1
  tb_bt_enabled                0
  tb_bt_set_enabled(current)   1
  tb_bt_enabled(after)         0
[Audio default render endpoint]
  tb_audio_volume              20
  tb_audio_set_volume(same)    1
  tb_audio_volume(after)       20
  tb_audio_set_volume(-1)      0
  tb_audio_set_volume(101)     0
  tb_audio_muted               0
  tb_audio_set_muted(same)     1
  tb_audio_muted(after)        0
[Audio render endpoints / IPolicyConfig]
  tb_audio_device_count        1
  device[0] = "扬声器 (Realtek(R) Audio)"
  tb_audio_default_device      0
  tb_audio_set_default_device(def) 1
  tb_audio_default_device(after) 0
  tb_audio_device_name(999)    -1
[Power plans]
  tb_power_plan_count          1
  plan[0] = "平衡"
  tb_power_plan_active         0
  tb_power_plan_set(active)    1
  tb_power_plan_active(after)  0
[Monitor brightness]
  tb_brightness_get            -1
  tb_brightness_set(101)       0
[Done]
```

## Opt-in Bluetooth round-trip (`--bt-roundtrip`)

The radio was initially off. The probe requested On, read back, requested Off, read back,
then restored the original state:

```text
  roundtrip set(1)             1
  roundtrip enabled(1)         1
  roundtrip set(0)             1
  roundtrip enabled(0)         0
  roundtrip restore            1
  roundtrip enabled(restored)  0
```

So `Radio::SetStateAsync` works from this desktop console process with no elevation and no
access-denied result on this machine (state changed immediately and read back correctly).

## Results

| Capability | API call(s) | Result on this machine |
|---|---|---|
| Wi-Fi state / SSID / signal | `WlanOpenHandle`+`WlanEnumInterfaces`+`WlanQueryInterface(current_connection)` | **Works**: state=1, SSID="星级家庭-5G", signal=99 (0..100). Not connected → state 0, ssid 0 bytes, signal -1. |
| Bluetooth radio detect | WinRT `Radio::GetRadiosAsync`, `Kind==Bluetooth` | **Works**: radio found (`available=1`). |
| Bluetooth enable/disable | WinRT `Radio::SetStateAsync(...).get()` | **Works**: `Allowed`, On→Off round-trip verified (returns 0 if no radio/denied/not verified). |
| Default output volume / mute | `IMMDeviceEnumerator::GetDefaultAudioEndpoint(eRender)` → `IAudioEndpointVolume` | **Works**: volume 20→20 round-trip, mute 0→0, out-of-range rejected. |
| Render endpoint list / names | `EnumAudioEndpoints(eRender, DEVICE_STATE_ACTIVE)` + `PKEY_Device_FriendlyName` | **Works**: 1 endpoint "扬声器 (Realtek(R) Audio)". |
| Default output switch (`IPolicyConfig`) | undocumented CLSID `{870af99c-…}`, IID `{f8679f50-…}`, `SetDefaultEndpoint` ×3 roles + read-back | **Works on this build** when targeting the already-default device (verified read-back). Only one endpoint exists here, so switching between two real devices was not exercised. |
| Power plans | `PowerEnumerate(ACCESS_SCHEME)` + `PowerReadFriendlyName` + `PowerGetActiveScheme` / `PowerSetActiveScheme` | **Works**: 1 scheme exposed ("平衡"), active=0; set(active)=1. This desktop exposes only one active scheme (hidden schemes are not returned by `ACCESS_SCHEME`). |
| Monitor brightness | dxva2 `GetPhysicalMonitorsFromHMONITOR` + `GetMonitorBrightness` / `SetMonitorBrightness` | **Unavailable here**: `tb_brightness_get() = -1`; `set` returns 0. Expected for a desktop monitor without MCCS/DDC-CI or with DDC/CI disabled. |

## Recommendations for D-02 / X-08 UI

1. Wi-Fi tile: show state from `wifi_state` (0/1/2), label from `wifi_ssid`, signal bars from `wifi_signal`
   (-1 → hide bars). `wifi_state==2` maps to "connecting…". This module is read-only for Wi-Fi; the
   SSID list / connect / disconnect work (D-02/X-08) still needs its own `wlanapi` exports
   (`WlanGetNetworkBssList`, `WlanSetProfile`, `WlanConnect`, `WlanDisconnect`).
2. Bluetooth tile: gate on `bt_available`; disabled/hidden when 0. `bt_set_enabled` mutates the real
   radio, so only call it on an explicit user click, then re-read `bt_enabled` (it already re-reads).
   Paired-device list is not part of this module (`Windows.Devices.Enumeration` is separate work).
3. Audio tile: poll `audio_volume`/`audio_muted`; slider write must be debounced (each call creates an
   enumerator; cheap but not free) and clamped 0..100. `audio_device_count`/`audio_device_name` feed a
   device picker; `audio_default_device` marks the current one; `audio_set_default_device(i)` only
   accepts an enumerated index and returns 0 unless the console default reads back as that device.
4. Power plan UI: list `power_plan_count` schemes; mark `power_plan_active`; call `power_plan_set(i)` on
   click. With only one scheme exposed on this desktop, show the list gracefully (or hide when count <= 1).
5. Brightness: hide the slider when `brightness_get() < 0` (this desktop). On laptops expect 0..100.
   Also check `SystemInformation.PowerStatus.BatteryChargeStatus`/battery presence in Blood for the
   battery/AC tile — not provided by this module (this PC has no battery).
6. Volume OSD/key injection (X-04) is separate; this module's `audio_set_volume` is the Core Audio call
   it can reuse.
7. `IPolicyConfig` is undocumented and could break on a future Windows build: keep it behind
   `audio_set_default_device` with the failure return 0 and fall back to opening
   `ms-settings:sound` (or showing "不可用").

## Not verified on this machine

- No second render endpoint, so switching default output to a *different* device was not tested
  (interface creation, call and read-back all succeeded for the existing endpoint).
- Laptop brightness / `SetMonitorBrightness` changing real backlight — unavailable on this desktop.
- Wi-Fi connecting to a new network / disconnect (not implemented in this module).
- GUI integration: no `blood build`, no Tidebar window interaction; only the standalone console probe
  and `blood check`.
