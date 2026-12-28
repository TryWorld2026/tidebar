# Tidebar M3 Spike 汇总报告（D-03 / X-04 / D-02 / C-04）

> 生成脚本：`tools/make_m3_report.py`（确定性生成：无时间戳；同源文件 → 同字节；源文件哈希见 §0）。
> 本报告只汇总既有实测证据与当前实现状态，**不代用户确认任何降级**；未确认项保持「待用户确认」。
>
> **PRD M3 硬门禁原文**：输出 `docs/verify/M3/spike-report.md`：每项给出"原生可用 / 受限可用（附限制） / 不可行（附替代交互方案）"结论与实测日志；向用户逐项汇报并确认替代交互后锁定 D-02、D-03、C-04、X-04 最终验收口径，未经用户确认不得静默降级为仅打开设置页。

- 报告路径：`docs/verify/M3/spike-report.md`（PRD M3 指定路径，大写 M3）
- 四项 Spike：D-03 托盘托管 / X-04 硬件音量键 OSD 抑制 / D-02·X-08 快捷设置硬件接口 / C-04 通知读取
- 用户确认总状态：**未确认（待用户逐项确认并锁定）**

## 0. 数据源与确定性信息

| 项目 | 源文件 | 是否存在 | 行数 | SHA-256[:16] | 采用路径 |
|---|---|---|---|---|---|
| D-03 托盘托管 | `tray.md` | 是 | 311 | `ec237dd14378d522` | `C:\Users\18225\orca\workspaces\Tidebar\b2-code-spike\docs\verify\spikes\tray.md` |
| D-02 / X-08 快捷设置硬件接口 | `sys-ext.md` | 是 | 133 | `2cc2b821837e3f5a` | `C:\Users\18225\orca\workspaces\Tidebar\b2-code-spike\docs\verify\spikes\sys-ext.md` |
| C-04 UserNotificationListener | `notify.md` | 是 | 147 | `2d22f36ec82ad79c` | `C:\Users\18225\orca\workspaces\Tidebar\b2-code-spike\docs\verify\spikes\notify.md` |
| X-04 硬件音量键 / 原生 OSD 抑制 | `vol-osd.md` | 是 | 78 | `3093165167b42d0d` | `E:\CodingXM\Tidebar\docs\verify\spikes\vol-osd.md` |

- 查找顺序：`--spikes-dir`（若指定）→ 主工作树 `E:/CodingXM/Tidebar/docs/verify/spikes/` → 本仓库 `docs/verify/spikes/` → B2 工作树 `.../b2-code-spike/docs/verify/spikes/`；多个副本取最新 mtime。
- B2 的 `vol-osd.md` 落地后，只需重新运行 `python tools/make_m3_report.py`，§1 表与 §3 会自动纳入实测结论与日志摘录。

## 1. 汇总结论表（待用户逐项确认锁定）

| 项目 | 结论分类 | 关键实测证据 | 当前 Tidebar 实现状态 | 限制与降级方案 | 待用户确认的替代口径 |
|---|---|---|---|---|---|
| **D-03 托盘托管** | 受限可用（附限制） | `tray_fixture.exe` 实测：本进程 `NIM_ADD`/`NIM_SETVERSION(4)`/`NIM_DELETE` 全部 ok；不注入 Explorer 时可通过 UIA `InvokePattern` 打开/关闭 Win11 溢出窗，枚举全部溢出第三方图标（`NotifyItemIcon`、tooltip Name、60×60 rect），`Invoke()` 会向属主送达真实 `WM_LBUTTONDOWN`/`WM_LBUTTONUP`/`NIN_SELECT`（实测坐标 2162,104）。 | 已落地文件：`win/tray_host.cpp`、`src/tray_host_bridge.blood`、`src/tray.blood`、`src/panel_tray.blood`、`tools/tray_fixture.cpp`、`tools/verify-tray.py` | 无法无注入枚举/拦截其它进程的 `Shell_NotifyIcon` 注册与回调；UIA 只能读 Name+rect，无第三方图标像素（可截屏或首字母圆标）；第三方图标右键/悬停/双击未暴露；WinRT 无托盘枚举 API；`Shell_NotifyIconGetRect` 对溢出图标只返回溢出箭头矩形；任务栏隐藏或 Explorer 退出时第三方托盘不可用（未实测）。 方案 (a) 自家图标走真实 `NIM_ADD` + v4 回调；(b) UIA 镜像 Explorer 托盘/溢出并左键转发；(c) UIA 不可用/任务栏隐藏时退回 Tidebar 自己的系统功能图标与诚实空态；另提供「打开系统完整托盘」入口（待确认）。 | 请确认 D-03 验收口径：第三方托盘以 UIA 镜像 + 左键转发交付（右键/悬浮/像素按限制如实标注，不画假图标）；`Pin icons` 按可见托盘/溢出分组；UIA 失败时显示诚实空态与系统托盘入口。（未确认（待用户确认）） |
| **X-04 音量键 / 原生 OSD 抑制** | 不可行（附替代交互方案，待用户确认） | X-04 Spike — 硬件音量键接管与 Windows 11 原生音量 OSD 抑制（M3）；baseline_osd=0；suppressed_osd=0；our_audio_changed=1 | 已落地文件：`tools/probe_volume_osd.cpp`、`tools/verify-volume-osd.py`、`win/hotkeys.cpp`、`src/panel_pill.blood`；vol-osd.md 已读取（`E:\CodingXM\Tidebar\docs\verify\spikes\vol-osd.md`） | 详见 §3 自动提取的实测结论与日志摘录（B2 报告）。 | 请按 §3 实测结论确认：若原生 OSD 可被零注入抑制则锁定「原生可用」；否则在「接受双显示」与「仅胶囊跳变/保留系统 OSD」之间明确选择（PRD §7.2，绝不承诺未验证效果）。（未确认（待用户确认）） |
| **D-02 / X-08 快捷设置硬件接口** | 原生可用（部分受限：亮度不可用、IPolicyConfig 仅同设备回读验证） | `probe-sysext.exe` 实测：Wi-Fi state/SSID/信号原生可用（`ssid="星级家庭-5G"`、signal=99）；蓝牙 WinRT `Radio::SetStateAsync` 本机 On→Off round-trip 成功；默认输出音量/静音 Core Audio 20→20 / mute 0→0 round-trip 成功；渲染端点枚举 1 个「扬声器 (Realtek(R) Audio)」；`IPolicyConfig` 对当前默认设备 `SetDefaultEndpoint`+回读成功（仅 1 个端点）；电源计划 `PowerEnumerate` 1 项「平衡」set/active 成功；DDC/CI 亮度 `tb_brightness_get()=-1`（本机不可用）。 | 已落地文件：`win/sys_ext.cpp`、`src/sys_ext_bridge.blood`、`tools/probe-sysext.cpp`、`win/net_audio.cpp`、`tools/probe_audio.cpp`、`tools/verify-audio.py`、`src/panel_audio.blood` | 本机无第二端点，切换默认输出到其它设备未实测；`IPolicyConfig` 是未公开 COM 接口（跨大版本有 IID 变更风险）；本机仅暴露 1 个电源方案、无电池、无可用 DDC/CI 亮度；Wi-Fi 连接/断开与蓝牙配对列表不在该模块；企业 802.1X 仍走系统弹窗。 `audio_set_default_device` 失败返回 0，UI 回退提示或打开 `ms-settings:sound`；亮度 `get()<0` 时隐藏滑条并显示「此显示器不支持 DDC/CI 亮度」；电源方案 count<=1 时优雅隐藏；Wi-Fi 连接走系统弹窗/`ms-settings:network-wifi`；IPolicyConfig 带版本探测与失败回退，绝不写坏音频端点。 | 请确认 D-02/X-08 口径：亮度不可用时隐藏滑条 + 明确提示（不是静默打开设置页）；IPolicyConfig 失败时回退「声音设置→输出设备」并明示；单电源方案/无电池环境下对应控件隐藏或只读。（未确认（待用户确认）） |
| **C-04 通知中心** | 受限可用（附限制：首次未授权流程未实测；仅当前 Action Center Toast） | `probe_notify.exe` 实测：未打包桌面进程 `UserNotificationListener::Current()` 可用，`GetAccessStatus()=1 (Allowed)`（无需 MSIX 清单）；`GetNotificationsAsync(Toast)` 172 ms 返回 count=7（app/title/body/CreationTime 可读）；`wpndatabase.db` 只读可打开（SQLite，1 MiB + ~3 MB WAL）。 | 已落地文件：`win/notify_host.cpp`、`src/notify_bridge.blood`、`src/notify.blood`、`src/panel_notify.blood`、`tools/probe_notify.cpp`、`tools/verify-notify.py` | 本机 `access_status` 已是 Allowed，`RequestAccessAsync` 授权弹窗/拒绝/Esc 流程未实测；仅能看到当前保留在 Action Center 的 Toast（约 20 条）；仅提取 ToastGeneric 文本元素（图片/按钮/进度条未提取）；`NotificationChanged` 推送与清除/移除 API 未验证；wpndatabase.db 直读不稳定，不采用；通知正文必须纯内存零落盘零日志。 状态 `Unspecified`：一次性 `RequestAccessAsync` + 明确授权引导；`Denied`/不可用：通知面板显示明确「打开通知设置」引导行调用 `ms-settings:notifications`（诚实入口，非空白）；空列表显示空态；隐私：正文只驻内存、不写日志/文件。 | 请确认 C-04 口径：主路径为真实 UserNotificationListener 读取；仅未授权/被拒时以明确的授权引导（打开系统通知设置）作为诚实兜底；通知正文纯内存零落盘；首次授权弹窗需在未授权机器上再验证一次。（未确认（待用户确认）） |

## 2. D-03 托盘托管 Spike（`tray.md`）

- 采用源：`C:\Users\18225\orca\workspaces\Tidebar\b2-code-spike\docs\verify\spikes\tray.md` · 311 行 · sha256[:16]=`ec237dd14378d522`
- **结论分类**：受限可用（附限制）
- **证据摘要**：`tray_fixture.exe` 实测：本进程 `NIM_ADD`/`NIM_SETVERSION(4)`/`NIM_DELETE` 全部 ok；不注入 Explorer 时可通过 UIA `InvokePattern` 打开/关闭 Win11 溢出窗，枚举全部溢出第三方图标（`NotifyItemIcon`、tooltip Name、60×60 rect），`Invoke()` 会向属主送达真实 `WM_LBUTTONDOWN`/`WM_LBUTTONUP`/`NIN_SELECT`（实测坐标 2162,104）。
- **当前实现状态**：已落地文件：`win/tray_host.cpp`、`src/tray_host_bridge.blood`、`src/tray.blood`、`src/panel_tray.blood`、`tools/tray_fixture.cpp`、`tools/verify-tray.py`
- **限制**：无法无注入枚举/拦截其它进程的 `Shell_NotifyIcon` 注册与回调；UIA 只能读 Name+rect，无第三方图标像素（可截屏或首字母圆标）；第三方图标右键/悬停/双击未暴露；WinRT 无托盘枚举 API；`Shell_NotifyIconGetRect` 对溢出图标只返回溢出箭头矩形；任务栏隐藏或 Explorer 退出时第三方托盘不可用（未实测）。
- **降级/替代交互**：方案 (a) 自家图标走真实 `NIM_ADD` + v4 回调；(b) UIA 镜像 Explorer 托盘/溢出并左键转发；(c) UIA 不可用/任务栏隐藏时退回 Tidebar 自己的系统功能图标与诚实空态；另提供「打开系统完整托盘」入口（待确认）。
- **待用户确认**：请确认 D-03 验收口径：第三方托盘以 UIA 镜像 + 左键转发交付（右键/悬浮/像素按限制如实标注，不画假图标）；`Pin icons` 按可见托盘/溢出分组；UIA 失败时显示诚实空态与系统托盘入口。（状态：未确认（待用户确认））

关键原文行（自动提取）：

- Creates a hidden window `TidebarTrayFixtureWnd`, calls `Shell_NotifyIconW(NIM_ADD)` then
- `NIM_SETVERSION(NOTIFYICON_VERSION_4)`; logs every callback message (event name/code, icon id,
- `--probe`: `Shell_NotifyIconGetRect` on its own icon + tray window class lookup.
- invokes its own icon via UIA, then closes the flyout again.
- `NIM_ADD ok=1`, `NIM_SETVERSION version=4 ok=1`, `NIM_DELETE ok=1`, no elevation.
- autoid="NotifyItemIcon" class="SystemTray.NormalButton" rect=(2131,73)-(2191,133)` (60×60 hit
- `LOWORD(lParam)` = event (`NIN_SELECT`, `WM_CONTEXTMENU`, `WM_LBUTTONDOWN/UP`, …),
- A left activation delivered `WM_LBUTTONDOWN` → `WM_LBUTTONUP` → `NIN_SELECT`, all with
- `id=1` and coords `x=2162 y=104` (center of the icon button), ~600 ms after `Invoke()`.
- 2.2 `Shell_NotifyIconGetRect`
- Chevron reacts to `IUIAutomationInvokePattern::Invoke()` (no `TogglePattern`).
- → overflow window becomes `visible=1`; a second `Invoke()` closes it (`visible=0`). Verified.
- Button name="Tidebar tray fixture"      autoid="NotifyItemIcon" class="SystemTray.NormalButton" rect=(2131,73)-(2191,133)
- Button name=" Orca"                     autoid="NotifyItemIcon" class="SystemTray.NormalButton" rect=(2192,73)-(2252,133)

原始日志关键摘录：

`tray.md` L90-L101
```
Pane name="系统托盘溢出窗口。" class="TopLevelWindowForOverflowXamlIsland" rect=(2106,48)-(2457,219)
  Pane class="Windows.UI.Input.InputSite.WindowClass" rect=(2106,48)-(2340,162)
    Button name="Tidebar tray fixture"      autoid="NotifyItemIcon" class="SystemTray.NormalButton" rect=(2131,73)-(2191,133)
      Image rect=(2150,92)-(2174,116)
    Button name=" Orca"                     autoid="NotifyItemIcon" class="SystemTray.NormalButton" rect=(2192,73)-(2252,133)
    Button name=" OpenCode Go ..."          autoid="NotifyItemIcon" class="SystemTray.NormalButton" rect=(2252,73)-(2312,133)
    Button name="联想电脑管家"              autoid="NotifyItemIcon" class="SystemTray.NormalButton" rect=(2312,73)-(2372,133)
    Button name=" Clash Verge 2.6.0 ..."    autoid="NotifyItemIcon" class="SystemTray.NormalButton" rect=(2372,73)-(2432,133)
    Button name="Windows 安全中心 - ..."    autoid="NotifyItemIcon" class="SystemTray.NormalButton" rect=(2131,134)-(2191,194)
    ...
```

`tray.md` L149-L177
```
[20:39:17.366] +0.000s tray_fixture start pid=25504 seconds=3 click=1 delay=300 right=0 double=0 probe=1 probe_uia=0
[20:39:17.413] +0.047s NIM_ADD ok=1 lastError=0 hwnd=00000000009D0A6A uID=1 callback=0x8001(WM_APP+1) name="Tidebar tray fixture"
[20:39:17.415] +0.047s NIM_SETVERSION version=4 ok=1 lastError=0
[20:39:17.419] +0.047s Shell_NotifyIconGetRect(own icon) hr=0x00000000 rect=(2262,0)-(2298,48) size=36x48
[20:39:17.422] +0.047s   monitor=(0,0)-(2560,1600) primary=1
[20:39:17.422] +0.047s window class=Shell_TrayWnd hwnd=0000000000010160 visible=1 rect=(0,0)-(2560,48) title=""
[20:39:17.422] +0.047s window class=Shell_TrayWnd count=1
[20:39:17.422] +0.047s window class=Shell_SecondaryTrayWnd count=0
[20:39:17.422] +0.047s window class=NotifyIconOverflowWindow count=0
[20:39:17.422] +0.047s window class=TopLevelWindowForOverflowXamlIsland hwnd=0000000000030462 visible=0 rect=(2106,48)-(2457,219) title="系统托盘溢出窗口。"
[20:39:17.422] +0.047s window class=TopLevelWindowForOverflowXamlIsland count=1
[20:39:17.422] +0.047s window class=Windows.UI.Core.CoreWindow count=15
[20:39:17.728] +0.359s simulate click kind=left anchor=(2280,24) messages=4 (PostMessage to callback 0x8001)
[20:39:17.743] +0.375s callback event=WM_LBUTTONDOWN(0x0201) id=1 raw.wParam=0x001808E8 raw.lParam=0x00010201
[20:39:17.743] +0.375s   coords x=2280 y=24 cursor=(129,191) mods=none
[20:39:17.796] +0.422s callback event=WM_LBUTTONUP(0x0202) id=1 raw.wParam=0x001808E8 raw.lParam=0x00010202
[20:39:17.796] +0.422s   coords x=2280 y=24 cursor=(128,191) mods=none
[20:39:17.860] +0.484s callback event=NIN_SELECT(0x0400) id=1 raw.wParam=0x001808E8 raw.lParam=0x00010400
[20:39:17.861] +0.484s   coords x=2280 y=24 cursor=(128,191) mods=none
[20:39:17.893] +0.531s simulate sequence posted
[20:39:17.893] +0.531s callback event=WM_LBUTTONUP(0x0202) id=1 raw.wParam=0x001808E8 raw.lParam=0x00010202
[20:39:17.893] +0.531s   coords x=2280 y=24 cursor=(128,191) mods=none
[20:39:20.423] +3.047s timer seconds=3 elapsed - closing
[20:39:20.423] +3.047s msg WM_CLOSE
[20:39:20.424] +3.063s msg WM_DESTROY
[20:39:20.427] +3.063s NIM_DELETE ok=1 lastError=0
[20:39:20.427] +3.063s tray_fixture exit
```

`tray.md` L185-L201
```
[20:38:59.228] +1.125s uia     Button(50000) name="Tidebar tray fixture" autoid="NotifyItemIcon" class="SystemTray.NormalButton" lct="按钮" rect=(2131,73)-(2191,133)
[20:38:59.293] +1.188s overflow: pattern Invoke hr=0x00000000 available
[20:38:59.293] +1.188s overflow: pattern LegacyIAccessible hr=0x00000000 available
[20:38:59.295] +1.188s overflow: invoking fixture icon via UIA InvokePattern...
[20:38:59.300] +1.204s overflow: Invoke returned hr=0x00000000
[20:38:59.915] +1.813s callback event=WM_LBUTTONDOWN(0x0201) id=1 raw.wParam=0x00680872 raw.lParam=0x00010201
[20:38:59.916] +1.813s   coords x=2162 y=104 cursor=(1239,921) mods=none
[20:38:59.916] +1.813s callback event=WM_LBUTTONUP(0x0202) id=1 raw.wParam=0x00680872 raw.lParam=0x00010202
[20:38:59.916] +1.813s   coords x=2162 y=104 cursor=(1239,921) mods=none
[20:38:59.916] +1.813s callback event=NIN_SELECT(0x0400) id=1 raw.wParam=0x00680872 raw.lParam=0x00010400
[20:38:59.916] +1.813s   coords x=2162 y=104 cursor=(1239,921) mods=none
[20:38:59.986] +1.875s overflow: chevron candidate name="显示隐藏的图标" left=2263
[20:38:59.987] +1.891s overflow: using InvokePattern
[20:39:00.008] +1.907s overflow: toggle close ok=1
[20:39:00.411] +2.313s overflow: after toggle visible=0
```

## 3. X-04 硬件音量键接管与原生 OSD 抑制 Spike（`vol-osd.md`）

- 采用源：`E:\CodingXM\Tidebar\docs\verify\spikes\vol-osd.md` · 78 行 · sha256[:16]=`3093165167b42d0d`
- **自动提取的结论分类**：不可行（附替代交互方案，待用户确认）
- **当前实现状态**：已落地文件：`tools/probe_volume_osd.cpp`、`tools/verify-volume-osd.py`、`win/hotkeys.cpp`、`src/panel_pill.blood`；vol-osd.md 已读取（`E:\CodingXM\Tidebar\docs\verify\spikes\vol-osd.md`）
- **待用户确认**：请逐项确认最终验收口径与替代交互（PRD §7.2）；未确认前不将 X-04 降级为仅打开设置页。（状态：未确认（待用户确认））

自动提取的结论/判定行：

- X-04 Spike — 硬件音量键接管与 Windows 11 原生音量 OSD 抑制（M3）
- baseline_osd=0
- suppressed_osd=0
- our_audio_changed=1
- restored=1 orig_scalar=0.140 final_scalar=0.140 orig_mute=0 final_mute=0
- | `baseline_osd` | `0` | A 组（未吞键）是否观测到原生 OSD 窗口 |
- | `suppressed_osd` | `0` | B 组（钩子吞键 + 自调 Core Audio）是否仍观测到 OSD 窗口 |
- | `our_audio_changed` | `1` | B 组系统音量是否只按探针的 ±0.02 增量变化（`groupB_actual_delta=0.020`，`native_extra=-0.000`） |
- | `restored` | `1` | 退出前音量/静音是否恢复成功（`0.140` → `0.140`，mute `0` → `0`） |
- 5. 结论
- **结论：观测受干扰 / 无法判定原生 OSD 抑制（音量键接管 + Core Audio 自调已验证：受限可用）**
- 基线组送入了 VK_VOLUME_DOWN，系统音量确实变化（groupA_delta=-0.020），证明注入的硬件音量键被系统处理；但 800 ms（及额外诊断 1.5 s）内没有观测到任何新的可见顶层 OSD 窗口（本机 ShellExperienceHost 无顶层窗口、无新窗口属主），因此无法判定原生 OSD 是否出现，也就无法判定 LL 钩子能否抑制它。B 组钩子成功吞掉音量键（swallowed_down=1 / swa…
- M3 判定口径（原生可用 / 受限可用 / 不可行）
- 本轮为 **观测受干扰 / 无法判定 OSD 抑制**；其中「硬件音量键被 LL 钩子吞掉 + 探针自调 Core Audio」已实测可用（受限可用），但「原生 OSD 抑制」未得到有效验证。

原始日志关键摘录：

`vol-osd.md` L8-L10
```
  cl /nologo /std:c++20 /O2 /EHsc /utf-8 "C:\Users\18225\orca\workspaces\Tidebar\b2-code-spike\tools\probe_volume_osd.cpp" /Fe:"D:\18225\Temp\tidebar-volosd-uj1farzj\probe_volume_osd.exe" /Fo:"D:\18225\Temp\tidebar-volosd-uj1farzj\\" /link ole32.lib user32.lib uuid.lib
```

`vol-osd.md` L21-L37
```
probe_volume_osd: X-04 M3 spike (WH_KEYBOARD_LL swallow vs Windows 11 volume OSD)
orig_scalar=0.140 orig_mute=0
hook_ok=1
group=A swallow=0 vk=VK_VOLUME_DOWN duration_ms=800 send_ok=1
groupA_vol_before=0.140 groupA_vol_after=0.120 groupA_delta=-0.020 groupA_osd_windows=0
baseline_osd=0
groupA_restore=1
group=B swallow=1 vk=VK_VOLUME_UP duration_ms=1500 send_ok=1
our_adjust vk=0xAF delta=0.020 from=0.140 to=0.160 ok=1
groupB_vol_before=0.140 groupB_vol_after=0.160 groupB_expected_delta=0.020 groupB_actual_delta=0.020 groupB_native_extra=-0.000 groupB_osd_windows=0
swallowed_down=1 swallowed_up=1 our_adjust_count=1
suppressed_osd=0
our_audio_changed=1
restored=1 orig_scalar=0.140 final_scalar=0.140 orig_mute=0 final_mute=0
elapsed_ms=4938
```

## 4. D-02 / X-08 快捷设置硬件与接口 Spike（`sys-ext.md`）

- 采用源：`C:\Users\18225\orca\workspaces\Tidebar\b2-code-spike\docs\verify\spikes\sys-ext.md` · 133 行 · sha256[:16]=`2cc2b821837e3f5a`
- **结论分类**：原生可用（部分受限：亮度不可用、IPolicyConfig 仅同设备回读验证）
- **证据摘要**：`probe-sysext.exe` 实测：Wi-Fi state/SSID/信号原生可用（`ssid="星级家庭-5G"`、signal=99）；蓝牙 WinRT `Radio::SetStateAsync` 本机 On→Off round-trip 成功；默认输出音量/静音 Core Audio 20→20 / mute 0→0 round-trip 成功；渲染端点枚举 1 个「扬声器 (Realtek(R) Audio)」；`IPolicyConfig` 对当前默认设备 `SetDefaultEndpoint`+回读成功（仅 1 个端点）；电源计划 `PowerEnumerate` 1 项「平衡」set/active 成功；DDC/CI 亮度 `tb_brightness_get()=-1`（本机不可用）。
- **当前实现状态**：已落地文件：`win/sys_ext.cpp`、`src/sys_ext_bridge.blood`、`tools/probe-sysext.cpp`、`win/net_audio.cpp`、`tools/probe_audio.cpp`、`tools/verify-audio.py`、`src/panel_audio.blood`
- **限制**：本机无第二端点，切换默认输出到其它设备未实测；`IPolicyConfig` 是未公开 COM 接口（跨大版本有 IID 变更风险）；本机仅暴露 1 个电源方案、无电池、无可用 DDC/CI 亮度；Wi-Fi 连接/断开与蓝牙配对列表不在该模块；企业 802.1X 仍走系统弹窗。
- **降级/替代交互**：`audio_set_default_device` 失败返回 0，UI 回退提示或打开 `ms-settings:sound`；亮度 `get()<0` 时隐藏滑条并显示「此显示器不支持 DDC/CI 亮度」；电源方案 count<=1 时优雅隐藏；Wi-Fi 连接走系统弹窗/`ms-settings:network-wifi`；IPolicyConfig 带版本探测与失败回退，绝不写坏音频端点。
- **待用户确认**：请确认 D-02/X-08 口径：亮度不可用时隐藏滑条 + 明确提示（不是静默打开设置页）；IPolicyConfig 失败时回退「声音设置→输出设备」并明示；单电源方案/无电池环境下对应控件隐藏或只读。（状态：未确认（待用户确认））

关键实测行（自动提取）：

- tb_wifi_state                1
- tb_bt_available              1
- tb_bt_enabled                0
- tb_bt_set_enabled(current)   1
- tb_bt_enabled(after)         0
- tb_audio_volume              20
- tb_audio_set_volume(same)    1
- tb_audio_volume(after)       20
- tb_audio_set_volume(-1)      0
- tb_audio_set_volume(101)     0
- tb_audio_muted               0
- tb_audio_set_muted(same)     1
- tb_audio_muted(after)        0
- [Audio render endpoints / IPolicyConfig]
- tb_audio_device_count        1
- tb_audio_default_device      0

原始 probe 输出摘录：

`sys-ext.md` L30-L70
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

`sys-ext.md` L77-L84
```text
  roundtrip set(1)             1
  roundtrip enabled(1)         1
  roundtrip set(0)             1
  roundtrip enabled(0)         0
  roundtrip restore            1
  roundtrip enabled(restored)  0
```

## 5. C-04 通知读取 Spike（`notify.md`）

- 采用源：`C:\Users\18225\orca\workspaces\Tidebar\b2-code-spike\docs\verify\spikes\notify.md` · 147 行 · sha256[:16]=`2d22f36ec82ad79c`
- **结论分类**：受限可用（附限制：首次未授权流程未实测；仅当前 Action Center Toast）
- **证据摘要**：`probe_notify.exe` 实测：未打包桌面进程 `UserNotificationListener::Current()` 可用，`GetAccessStatus()=1 (Allowed)`（无需 MSIX 清单）；`GetNotificationsAsync(Toast)` 172 ms 返回 count=7（app/title/body/CreationTime 可读）；`wpndatabase.db` 只读可打开（SQLite，1 MiB + ~3 MB WAL）。
- **当前实现状态**：已落地文件：`win/notify_host.cpp`、`src/notify_bridge.blood`、`src/notify.blood`、`src/panel_notify.blood`、`tools/probe_notify.cpp`、`tools/verify-notify.py`
- **限制**：本机 `access_status` 已是 Allowed，`RequestAccessAsync` 授权弹窗/拒绝/Esc 流程未实测；仅能看到当前保留在 Action Center 的 Toast（约 20 条）；仅提取 ToastGeneric 文本元素（图片/按钮/进度条未提取）；`NotificationChanged` 推送与清除/移除 API 未验证；wpndatabase.db 直读不稳定，不采用；通知正文必须纯内存零落盘零日志。
- **降级/替代交互**：状态 `Unspecified`：一次性 `RequestAccessAsync` + 明确授权引导；`Denied`/不可用：通知面板显示明确「打开通知设置」引导行调用 `ms-settings:notifications`（诚实入口，非空白）；空列表显示空态；隐私：正文只驻内存、不写日志/文件。
- **待用户确认**：请确认 C-04 口径：主路径为真实 UserNotificationListener 读取；仅未授权/被拒时以明确的授权引导（打开系统通知设置）作为诚实兜底；通知正文纯内存零落盘；首次授权弹窗需在未授权机器上再验证一次。（状态：未确认（待用户确认））

关键实测行（自动提取）：

- `%LOCALAPPDATA%\Microsoft\Windows\Notifications\wpndatabase.db` (+ `-wal` / `-shm`): existence,
- `GetAccessStatus()` (0 Unspecified, 1 Allowed, 2 Denied).
- `--request[=MS]` (opt-in) → `RequestAccessAsync()` polled with a timeout (default 8000 ms); if the
- and waits out the remaining time. Skipped when the status is already set (RequestAccessAsync then
- When the status is Allowed: `GetNotificationsAsync(NotificationKinds::Toast)` (timeout 5000 ms) →
- probe_notify: UserNotificationListener + wpndatabase.db (read-only)
- wpndatabase: C:\Users\18225\AppData\Local\Microsoft\Windows\Notifications\wpndatabase.db-wal exists=1 size=3065312
- wpndatabase: C:\Users\18225\AppData\Local\Microsoft\Windows\Notifications\wpndatabase.db-shm exists=1 size=32768
- wpndatabase: path=C:\Users\18225\AppData\Local\Microsoft\Windows\Notifications\wpndatabase.db exists=1 size=1048576
- wpndatabase: CreateFileW(GENERIC_READ, share RW+Delete) ok
- wpndatabase: read ok bytes=100 header="SQLite format 3" page_size=4096
- access_status: 1 (Allowed)

原始 probe 输出摘录（源文档已对个人 toast 正文做省略处理）：

`notify.md` L39-L62
```
probe_notify: UserNotificationListener + wpndatabase.db (read-only)
request_mode=1 timeout_ms=2000
wpndatabase: C:\Users\18225\AppData\Local\Microsoft\Windows\Notifications\wpndatabase.db-wal exists=1 size=3065312
wpndatabase: C:\Users\18225\AppData\Local\Microsoft\Windows\Notifications\wpndatabase.db-shm exists=1 size=32768
wpndatabase: path=C:\Users\18225\AppData\Local\Microsoft\Windows\Notifications\wpndatabase.db exists=1 size=1048576
wpndatabase: CreateFileW(GENERIC_READ, share RW+Delete) ok
wpndatabase: read ok bytes=100 header="SQLite format 3" page_size=4096
CoInitializeEx(COINIT_APARTMENTTHREADED) hr=0x00000000
listener: UserNotificationListener::Current() ok
access_status: 1 (Allowed)
request_access: skipped (status already Allowed)
access_status_after: 1 (Allowed)
notifications: GetNotificationsAsync(Toast) status=1 after 172 ms
notifications: count=7
  toast[0] app="Antigravity" time_unix=1798215501 title="Antigravity" body="Agent finished: Remove Installed Appearance Plugin"
  toast[1] app="magpie" time_unix=1798326585 title="WorkBuddy AI · tryworld2026" body="Extra credits还剩 30 积分，…（略）"
  toast[2] app="magpie" time_unix=1798329885 title="OpenCode Go" body="7 天窗口还剩 62%，明天 08:00 重置，…（略）"
  toast[3] app="Windows Hello" time_unix=1798348182 title="不能使用 Windows Hello 登录吗?" body="再次进行设置，…（略）"
  toast[4] app="Windows Hello" time_unix=1798377828 title="帮助 Windows 认出你。" body="更好的光线或更清晰的人脸视图…（略）"
  toast[5] app="腾讯视频" time_unix=1798417456 title="你正在追的《仙逆》更新至173集，点击立刻观看" body="\n\t\t\t"
  toast[6] app="腾讯视频" time_unix=1798431264 title="…（个人内容，略）" body="…（个人内容，略）"
probe_notify done
```

## 6. PRD「未经用户确认不得静默降级为仅打开设置页」合规检查清单

> 规则：**未经用户确认不得静默降级为仅打开设置页**；任何「诚实跳转系统设置」入口都必须显式标注为受限交付并等待用户确认。

- 用户确认记录文件：`docs/verify/decisions.md` → 当前 M3 确认状态：D-02=未确认（待用户确认）；D-03=未确认（待用户确认）；C-04=未确认（待用户确认）；X-04=未确认（待用户确认）
- 结论：**本报告不声称用户已确认任何替代交互**；以下「诚实跳转系统设置 / 诚实降级」项全部标记为「待用户确认」。

### 6.1 代码中实际存在的系统设置跳转 / 降级入口（生成时扫描 `src/`、`win/`）

| 代码位置 | 代码行（裁剪） | 当前性质 | 用户确认状态 |
|---|---|---|---|
| `src/main.blood:2339` | `tidebar.bridge.Win.open_settings_folder()` | 打开本机配置文件夹（不是跳系统设置页，不属于降级） | 无需确认（如实说明） |
| `src/main.blood:2699` | `let _ = tidebar.bridge_notify.Native.open_settings()` | C-04 诚实降级入口：未授权/被拒时打开系统通知设置（主路径仍为真实 UserNotificationListener） | 未确认（待用户确认） |
| `src/notify_bridge.blood:50` | `fn open_settings() -> i32 = "tb_notify_open_settings";` | C-04 诚实降级入口：未授权/被拒时打开系统通知设置（主路径仍为真实 UserNotificationListener） | 未确认（待用户确认） |
| `src/panel_settings.blood:471` | `tidebar.bridge.Win.open_settings_folder()` | 打开本机配置文件夹（不是跳系统设置页，不属于降级） | 无需确认（如实说明） |
| `src/quick_ext.blood:101` | `if id == QE_WIFI_SETTINGS { return "ms-settings:network-wifi" }` | 系统设置/深链引用（需逐条确认是否作为降级兜底） | 待用户确认 |
| `src/quick_ext.blood:102` | `if id == QE_BT_SETTINGS { return "ms-settings:bluetooth" }` | 系统设置/深链引用（需逐条确认是否作为降级兜底） | 待用户确认 |
| `src/quick_ext.blood:103` | `if id == QE_NIGHT_LIGHT { return "ms-settings:nightlight" }` | 系统设置/深链引用（需逐条确认是否作为降级兜底） | 待用户确认 |
| `src/quick_ext.blood:104` | `if id == QE_ACCESS_SETTINGS { return "ms-settings:easeofaccess" }` | 系统设置/深链引用（需逐条确认是否作为降级兜底） | 待用户确认 |
| `src/quick_ext.blood:105` | `if id == QE_OUTPUT_SWITCH { return "ms-settings:sound" }` | 系统设置/深链引用（需逐条确认是否作为降级兜底） | 待用户确认 |
| `src/shortcuts.blood:54` | `pub const SETTINGS_APPS_URI: str = "ms-settings:appsfeatures"` | 卸载兜底：无匹配卸载项时打开「安装的应用」设置页（B4b 安装器的 Uninstall 注册表为主路径） | 待用户确认（A-10/S3 卸载口径） |
| `src/shortcuts.blood:613` | `un_plan(UN_SETTINGS, SETTINGS_APPS_URI.clone(), display.clone(), false, ambiguous, -1, 0)` | 卸载兜底：无匹配卸载项时打开「安装的应用」设置页（B4b 安装器的 Uninstall 注册表为主路径） | 待用户确认（A-10/S3 卸载口径） |
| `win/comp_host.cpp:1969` | `__declspec(dllexport) int32_t tb_open_settings_folder() {` | 打开本机配置文件夹（不是跳系统设置页，不属于降级） | 无需确认（如实说明） |
| `win/notify_host.cpp:567` | `HINSTANCE r = ShellExecuteW(nullptr, L"open", L"ms-settings:notifications", nullptr,` | C-04 诚实降级入口：未授权/被拒时打开系统通知设置（主路径仍为真实 UserNotificationListener） | 未确认（待用户确认） |
| `win/procs.cpp:254` | `const HINSTANCE r = ShellExecuteW(nullptr, L"open", L"ms-settings:storagesense", nullptr, nullptr, SW_SHOWNORMAL);` | 系统设置/深链引用（需逐条确认是否作为降级兜底） | 待用户确认 |

> 扫描已过滤：`src/i18n.blood` 的翻译键、`src/search.blood` 的用户主动输入深链（`ms-settings:` 搜索是交互功能而非降级）、`src/panel_start.blood` 测试夹具行与 assert 行；`open_settings_folder` 仅打开本机配置文件夹，不是系统设置页。

### 6.2 按 M3 Spike 口径设计、尚未以「仅打开设置页」偷换的降级方案

| 功能 / 项 | 主路径 | 允许的替代/降级方案（需用户确认） | 是否已静默降级为仅打开设置页 |
|---|---|---|---|
| D-03 第三方托盘图标 | UIA 镜像 Explorer 托盘/溢出 + `Invoke` 左键转发；Tidebar 自身图标 `NIM_ADD` | UIA 不可用/任务栏隐藏 → 诚实空态 + 打开系统完整托盘入口；右键/像素按限制标注 | 否（未以跳设置页替代） |
| X-04 音量键与原生 OSD | LL 钩子拦截 `VK_VOLUME_*` + Core Audio 调音量；零注入抑制实测见 §3 | 按 `vol-osd.md` 实测结果由用户选择：原生抑制 / 接受双显示 / 仅胶囊跳变（PRD §7.2） | 否（未确认前不降级） |
| D-02 默认输出切换 | `IPolicyConfig` `SetDefaultEndpoint`（未公开 COM，带版本探测与回读） | 失败时跳 `ms-settings:sound` 输出设备页并明示「接口不可用」；单端点时禁用切换 | 否（主路径保留，仅失败兜底） |
| D-02 显示器亮度 | DDC/CI `dxva2` `GetMonitorBrightness`/`SetMonitorBrightness` | 本机 `get()=-1`（无 DDC/CI）→ 隐藏亮度滑条 + 显示「此显示器不支持 DDC/CI 亮度」 | 否（隐藏并提示，不是跳设置页） |
| D-02 蓝牙开关 | WinRT `Radio::SetStateAsync`（本机 round-trip 验证） | 无蓝牙/被拒 → 隐藏或禁用磁贴并提示 | 否 |
| D-02 Wi-Fi 连接/断开 | `wlanapi` profile/connect（Spike 只验证读取态） | 企业 802.1X/失败 → 打开系统 Wi-Fi 弹窗/`ms-settings:network-wifi` 并明示 | 否（读取主路径真实；连接为诚实降级，待确认） |
| C-04 通知 | `UserNotificationListener` 真实读取 Toast（本机 Allowed，172ms） | 未授权/被拒 → 明确授权引导按钮打开 `ms-settings:notifications`；空列表显示空态 | 否（主路径真实；仅未授权时诚实引导） |

### 6.3 合规结论

- 当前代码中的 `ms-settings:notifications` 为 C-04 未授权/被拒时的**明确授权引导**，主读取路径仍为 `UserNotificationListener`；`SETTINGS_APPS_URI` 为卸载匹配器兜底，不属于 D-02/D-03/C-04/X-04 的降级替代。
- M3 四项均未出现「仅打开设置页冒充功能完成」的实现；但 D-03 / C-04 / D-02 受限项与 X-04 尚需用户逐项确认替代口径后锁定，确认前按上表保持「待用户确认」状态。

## 7. 向用户逐项汇报与确认清单（待用户确认后锁定验收口径）

> 以下每项都需要用户明确表态；确认后请把用户原话与时间记录到 `docs/verify/decisions.md`（例如追加小节 `## M3 Spike 结论确认（用户原话，YYYY-MM-DD）`，并写明「已确认 D-03 / D-02 / C-04 / X-04」），然后重跑本脚本。

- [ ] **D-03 托盘托管** — 建议口径：受限可用（附限制）；请确认 D-03 验收口径：第三方托盘以 UIA 镜像 + 左键转发交付（右键/悬浮/像素按限制如实标注，不画假图标）；`Pin icons` 按可见托盘/溢出分组；UIA 失败时显示诚实空态与系统托盘入口。　状态：未确认（待用户确认）
- [ ] **X-04 音量键 / 原生 OSD** — 当前结论：不可行（附替代交互方案，待用户确认）；请按 §3 实测结论确认：若原生 OSD 可被零注入抑制则锁定「原生可用」；否则在「接受双显示」与「仅胶囊跳变/保留系统 OSD」之间明确选择（PRD §7.2，绝不承诺未验证效果）。　状态：未确认（待用户确认）
- [ ] **D-02 / X-08 硬件接口** — 建议口径：原生可用（部分受限：亮度不可用、IPolicyConfig 仅同设备回读验证）；请确认 D-02/X-08 口径：亮度不可用时隐藏滑条 + 明确提示（不是静默打开设置页）；IPolicyConfig 失败时回退「声音设置→输出设备」并明示；单电源方案/无电池环境下对应控件隐藏或只读。　状态：未确认（待用户确认）
- [ ] **C-04 通知中心** — 建议口径：受限可用（附限制：首次未授权流程未实测；仅当前 Action Center Toast）；请确认 C-04 口径：主路径为真实 UserNotificationListener 读取；仅未授权/被拒时以明确的授权引导（打开系统通知设置）作为诚实兜底；通知正文纯内存零落盘；首次授权弹窗需在未授权机器上再验证一次。　状态：未确认（待用户确认）

确认原则（PRD M3 / §7）：

1. 每项都必须落到「原生可用 / 受限可用（附限制） / 不可行（附替代交互方案）」之一，且附实测日志（本报告 §2–§5）。
2. 未获用户确认前，**不得**把任何受限/不可行项静默降级为「仅打开设置页」；不允许假开关或假图标。
3. 用户确认的替代交互方案写入 `docs/verify/decisions.md` 后才作为最终验收口径（D-02、D-03、C-04、X-04 锁定）。

## 8. 复现与重新生成

```powershell
python tools/make_m3_report.py
python tools/make_m3_report.py --out docs/verify/M3/spike-report.md --spikes-dir E:/CodingXM/Tidebar/docs/verify/spikes
```

- `vol-osd.md` 出现后重跑本脚本即可自动更新 §0/§1/§3（无需手改本报告）。
- M3 实机验收黑盒脚本（新接功能）：`python tools/verify-prd-wave.py --selftest` / `python tools/verify-prd-wave.py`。
- 本报告不含生成时间戳，正文由源文件内容与仓库文件存在性确定（同输入 → 同输出），便于 diff 审阅与复现。

