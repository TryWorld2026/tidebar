# S5 — 音频混音器 / 输出设备 / Wi-Fi 只读桥（D-02 / X-08）

状态：**DONE**（2026-12-29 约 03:00 完成，commit 见文末）

## 交付文件（全部为新文件，未改任何共享文件）
- `win/net_audio.cpp` — `tb_na_*` C ABI：
  - 每应用音量会话枚举（`IAudioSessionManager2` → `IAudioSessionEnumerator` → `ISimpleAudioVolume`，pid==0 系统音跳过，名称 = exe 基名去 `.exe`，上限 64），`set_vol`/`set_mute` 重新枚举匹配 `(pid, slot)`、写入后回读进缓存再返回；
  - 输出端点枚举（`EnumAudioEndpoints(eRender, DEVICE_STATE_ACTIVE)` + `PKEY_Device_FriendlyName` + `GetDefaultAudioEndpoint` 比对标记 `is_default`），`output_switch_supported()`（只读实例化 `IPolicyConfig`）、`output_switch(i)`（隔离 `IPolicyConfig` + Console/Multimedia/Communications + 回读校验）；
  - Wi-Fi 只读枚举（`WlanOpenHandle`/`WlanEnumInterfaces`/`WlanQueryInterface(current_connection)`/`WlanGetAvailableNetworkList`，稳定排序，上限 32，正确 `WlanFreeMemory`/`WlanCloseHandle`），`wifi_scan()` 仅 `WlanScan` 触发射频扫描；**无 `WlanConnect`/`WlanSetProfile`/密码处理**。
  - 所有导出 `try/catch(...)` + `SRWLOCK` 缓存；不包含 `native.h`；不重复定义 CRT shim。
- `src/net_audio_bridge.blood` — `tidebar.bridge_na.Native` extern 声明（18 个函数）。
- `src/panel_audio.blood` — `tidebar.panel_audio`（W=440 H=500，panel_id 预留 12，cmd 310）：纯 `draw`/`hit`/`decode_action`/`click`，不引用 bridge；顶部标题+副标题+关闭（210）、输出设备行（230/231 切换、232 打开系统声音设置）、主音量胶囊（500+pct）、「应用音量」6 行列表（行音量 `1000+r*32+pct/5`、行静音 `5000+r`，含细轨道+填充+旋钮+矢量喇叭图标+选中描边）、空态（「当前没有正在播放音频的应用」）、底部提示；Smooth 质感 token（card 6.5%/track 12%/line 9%，浅色 card 46%/track black 8%），全部几何在面板内且不相交。
- `tools/probe_audio.cpp` + `tools/verify-audio.py` — 只读探针与验证脚本。
- 契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-S5-AUDIO.md`（含 `package.blood`、整段 `main()` 替换、state/helper/cmd 310/draw/click/1s 刷新片段、菜单方案 A/B、`verify-panels.py` 同步行）。

## 验证结果（均在最后一次编辑后实跑）
- `python tools/verify-audio.py` → **PASS 13/13**（MSVC 2022 BuildTools `cl /std:c++20 /O2 /EHsc /utf-8` 编译 `probe_audio.cpp + net_audio.cpp`；只用 `ole32 oleaut32 propsys user32 shell32 wlanapi` 无 `uuid.lib` 也已单独验证可链接；实机输出：3 个音频会话、1 个输出设备「扬声器 (Realtek(R) Audio)」（默认，`switch_supported=1`）、1 个 Wi-Fi 网卡 / 1 个已连接网络且当前 SSID 与可用列表一致；边界全符合）。日志：`docs/verify/m2/verify-audio.log`（gitignore 忽略）。
- 探针不调用任何有效写入：无 set_vol/set_mute（有效索引）、无 output_switch（有效索引）、无 WlanConnect/WlanSetProfile/WlanScan；未启动 tidebar.exe、无 GUI、无 taskkill。
- `blood check` → `ok: check`。
- `blood test -k panel_audio` → `13/13 passed`。
- 全量 `blood test` → **495/495 passed**（基线 482 + 新增 13）。

## 诚实降级 / 留给 integrator 的边界
- 带密码连接/切换 Wi-Fi 未实现（`WlanSetProfile` XML + 用户明文确认，列入 X-08 后续）；Wi-Fi 入口沿用 `ms-settings:network-wifi`，不写假开关。
- 面板本体不含 Wi-Fi 列表 UI（只读桥已备好 `wifi_*`，供快捷设置 X-08 后续接线）。
- 主程序尚未接线（按铁律未改 `main.blood`/`package.blood`/`comp_host.cpp`/`verify-panels.py`）；按契约 §1–3 粘贴即可，需 integrator 同步 `tools/verify-panels.py` 的 `ITEMS`/`PANELS`。

## Commit
- 分支 `TryWorld2026/s5-audio-net`：`098850c31b`（parent `7886c88`），仅含 5 个新文件；未 push、未 merge main。
