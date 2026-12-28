你是 PRD 全量冲刺（目标今天中午前交付成熟、美观、惊艳的 PRD 级 Tidebar）的并行子工作树 worker。
仓库：Tidebar（Windows 11 液态玻璃 Dock，Blood 0.0.25 写逻辑 `src/*.blood` + C++20 WinRT/D2D 薄原生层 `win/*.cpp`，MIT）。
基线：`main` @ `7886c88`。进入工作树先 `git log -1 --oneline`；若不是 `7886c88` 且你还没改文件，先 `git reset --hard 7886c88`。
当前 main 已实机验证：`blood check` ok、`blood test` 482/482、`m0_gate` 19/19、11 个面板全部接线可用（Home 600x560、Start 640x460 真实图标、Quick 400x468 胶囊滑条、Clipboard 720x500 双栏、Tray 288x344、Notify 460x500，panel_id 已用到 11，surface 已用到 12）。

# 铁律（违反会毁掉并行协作，必须遵守）
1. **严格单写者**：只改/新建「你的文件清单」里的文件。绝不动 `src/main.blood`、`win/comp_host.cpp`、`win/native.h`、`package.blood`、`src/bridge.blood` 等共享文件（除非清单明确包含）。需要宿主配合，写进你的契约文件，给出**精确可直接粘贴的 Blood 补丁片段**。
2. **绝不 push、绝不 merge main**。在自己子工作树分支 commit 你的文件，回报 commit hash。
3. **GUI 隔离**：除 Hub worker 外，**禁止运行 `tidebar.exe`、禁止任何 GUI verify、禁止 `taskkill`、禁止模拟鼠标/键盘、禁止修改用户系统状态**（不要真连/断 Wi-Fi、不要改系统音量或电源计划、不要清除真实通知、不要隐藏任务栏、绝不触发锁屏/睡眠/关机/重启！）。验证只用 `blood check`、`blood test -k <你的模块>`（临近交付可跑一次全量 `blood test`），C++ 独立模块可编译**只读探针**运行验证。
4. **Blood 语法/FFI**：`let` 可重赋值，无 `let mut`，`mut` 参数就地改，无分号，`while` 循环，顶层 `test "name" { assert ... }`；`str` 拼接用 `out.push` 或 `"${x}"`；带 `str` 字段的 struct **不能** `@derive(Copy)`。字符串跨 FFI 用 `(ptr_addr: u64, byte_len: u64)`（`std.ffi.CStr.from_str(s) catch { std.Malformed {} => c"" }`）；`[u8]` / `mut [u8]` 展开为 `(ptr, len)`；`needs { ... }` 用到的 extern service 必须已在 `main` 顶层 `provide`（`main` 已 provide：`bridge.Win`、`bridge_launcher.Native`、`bridge_keys.Native`、`bridge_clip.Native`、`bridge_sysext.Native`、`bridge_media.Native`、`bridge_img.Native`、`bridge_shot.Native`、`bridge_wp.Native`、`bridge_surv.Native`、`bridge_sw.Native`、`bridge_tray.Native`、`bridge_notify.Native` —— 以 `main.blood` 顶部 `provide` 实际为准）。若新增 service 桥，写契约让 integrator 在 `main` 加 `provide`（如 `tidebar.bridge_net_audio.Native` 或 `bridge_clip_paste.Native`）。
5. **质感 Token**：读 `docs/QUALITY-TOKENS.md`（card=6.5% 暗白 / track=12% / raised=17%，浅色 card=white 46% / track=black 8%；`p.faint` 不当外框；面板内每个形状/文字中心必须在 `[0,W]×[0,H]` 内）。参考 `src/panel_home.blood`、`src/panel_quick.blood`、`src/panel_clipboard.blood` 的最新写法。
6. **协作与沟通**：共享板 `E:/CodingXM/Tidebar/.collab/prd-wave/BOARD.md`（用绝对路径读写主工作树下的共享目录，不要只写你工作树里的同名目录！）；你的进度写 `E:/CodingXM/Tidebar/.collab/prd-wave/status/<你的状态文件>.md`。需要问同伴或 lead 时用 `orca orchestration send --to dispatch:<id> --type question --subject '...' --body '...'`（lead 也可 `orca orchestration ask --question '...'`）。不阻塞等待，假设写进契约继续推进。
7. **预留资源编号（防冲突，严格用分配给你的号）**：
   - 现有 `panel_id` 已用 0..11（10=托盘, 11=通知），**新分配**：`panel_id = 12` 音频混音器、`13` 日历月视图、`14` Stash 暂存架；
   - 菜单命令 `cmd`：已用到 291，**分配段**：Hub 用 292–309；音频混音器菜单 `cmd = 310`；日历月视图菜单 `cmd = 311`；Stash 菜单 `cmd = 312`；
   - surface 索引：`TB_MAX_SURFACES = 16`，0..12 已用，**surface 13 预留给中央胶囊 Pill（S4）**，14、15 备用。

# 你的角色：S5 — 每应用音量混音器、输出设备与 Wi-Fi 列表原生桥 + 音频混音面板（omp）
你的状态文件：`E:/CodingXM/Tidebar/.collab/prd-wave/status/s5-audio-net.md`
你的契约文件：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-S5-AUDIO.md`
PRD 目标行：`D-02` / `X-08`（快捷设置扩展：Wi-Fi 连接准备、输出/混音）、PRD 提到的「每应用音量与声音输出设备面板」（`Win+Ctrl+V` 对应功能，先做面板本体）以及 blood-bar「音乐：每个程序的音量」。

## 你的文件（只创建/修改这些；绝不改 `package.blood`、`src/main.blood`、`src/bridge.blood`、`win/comp_host.cpp`、`win/native.h`）
- 新建 `win/net_audio.cpp`（独立 C++20 TU，纯 C ABI `tb_na_*`；**不要包含 `native.h`** 以避免跨 TU 符号冲突，自包含 Windows SDK 头）
- 新建 `src/net_audio_bridge.blood`（namespace `tidebar.bridge_na`，`extern service Native`）
- 新建 `src/panel_audio.blood`（namespace `tidebar.panel_audio`：音频混音器面板，纯 `draw`/`hit`/`click` 由宿主传 session 数据与动作回调，测试同文件；尺寸建议 `W=440 H=500`，`panel_id` 预留 **12**，菜单 `cmd` 预留 **310**）
- 新建 `tools/probe_audio.cpp`（独立命令行探针，验证只读枚举）与 `tools/verify-audio.py`（编译探针并断言只读行为；可加 `win/net_audio.cpp` 独立语法检查）
共享：`CONTRACT-S5-AUDIO.md`、`status/s5-audio-net.md`（绝对路径写主工作树共享目录）。

## 先读代码（复用项目的 Windows API / WinRT / CRT 写法）
- `win/media.cpp`（GSMTC / Core Audio 设备激活 `IMMDeviceEnumerator` / `IAudioMeterInformation`、`_HAS_CXX20`/`__cpp_lib_format` 头处理、SRWLOCK 缓存、UTF-16↔UTF-8 转换、`CoInitializeEx` 处理——照它的写法避免踩坑；**注意不要复制 static CRT 的重复定义**，读 `docs/ENGINEERING-NOTES.md` §1：新 TU 不要重复定义 `std::_Xbad_alloc` 等已存在的符号，简单 Win32/COM 头即可）。
- `win/sys_ext.cpp`（音量读写实现参考）与 `package.blood` `libs`（确认有哪些库已链接：`ole32`、`user32`、`powrprof` 等；`ole32`/`oleaut32` 用于 COM；若需 `avrt` 不必要）。
- `tools/verify-notify.py`（看它如何用 MSVC `vcvars64.bat` + `cl` 或 clang 编译独立探针 exe——你的 `tools/verify-audio.py` 复用同样探测方式编译 `probe_audio.cpp`，确保探针能在本机编过跑通）。

## 交付 A：`win/net_audio.cpp`（C ABI，全部安全降级、异常不跨边界、内存缓存）
1. **每应用音量会话枚举（Core Audio）**：
   - 用 `IMMDeviceEnumerator` → `GetDefaultAudioEndpoint(eRender, eConsole, &dev)` → `Activate(__uuidof(IAudioSessionManager2), ...)` → `IAudioSessionManager2::GetSessionEnumerator` → `GetCount` / `GetSession(i)` → `GetProcessId`（忽略 pid==0 系统声音会话，或单独标记）→ `QueryInterface(ISimpleAudioVolume)` 读 `GetMasterVolume`（0..1 → 0..100）与 `GetMute`；
   - 会话显示名：通过 `OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION)` + `QueryFullProcessImageNameW` 取 exe 基名（去掉 `.exe`，或读 FileDescription 简单做：基名即可），同名多进程可聚合也可逐会话列出（建议**按进程 PID 区分但同名合并显示或按 exe 合并取最大音量/任一静音**——选简单：逐音频会话列出并记录 `session_index` 与 `pid`，契约写明顺序在两次 refresh 间保持稳定即可）；
   - 缓存：宿主调 `refresh()` 重建 `struct Entry { pid: u32, vol: int, mute: int, name: string }` 向量（上限 64）；`count()` / `name(i, out, cap)` / `vol(i)` / `mute(i)` / `pid(i)`；`set_vol(i, vol0_100)` 与 `set_mute(i, on)`：通过缓存里存的会话 `ISimpleAudioVolume`（或按 pid+session 查找）调用 `SetMasterVolume`/`SetMute` 后**立即回读更新缓存**，返回 1 成功 0 失败（参数夹取 0..100）。
2. **默认输出设备（扬声器/耳机）列表与切换（诚实降级）**：
   - 枚举 `IMMDeviceEnumerator::EnumAudioEndpoints(eRender, DEVICE_STATE_ACTIVE)`：列出名称（读 `PKEY_Device_FriendlyName` via `IPropertyStore`，`PropVariantClear` 用 `ole32`/`propsys` 已有链接）与 `GetDefaultAudioEndpoint` 的 `IMMDevice::GetId` 比对标记 `is_default`；`get_output_count()`、`output_name(i, out, cap)`、`output_is_default(i)`。
   - 切换默认设备：**不要用未签名未声明风险的导入表函数**。若 `IPolicyConfig`（CLSID `{870af99c-171d-4f9e-af0d-e63df40c2bc9}`、IID 常见 Win10 `{f8679f50-850a-41cf-9c72-430f290290c5}`）通过 `CoCreateInstance` 可拿到且 `SetDefaultEndpoint` vtable 调用成功则实现并在探针做**只读 CLSID 实例化检测（不在探针里切换默认设备！）**；若风险/不稳定，导出 `switch_output_supported()` 返回 0 并在文档诚实声明降级（面板按钮打开系统声音设置 `ms-settings:sound` 或 `SndVol.exe` 由宿主 ShellExecute —— PRD M3 允许明确回退但需写明，不做假开关）。
3. **Wi-Fi 可用网络扫描（只读枚举，绝不在代码/测试里调 `WlanConnect` 断开用户当前网络！）**：
   - `WlanOpenHandle`（`wlanapi` 已在 `package.blood` `libs`）→ `WlanEnumInterfaces` → `WlanScan`（可选节流，仅用户点刷新）/ `WlanGetAvailableNetworkList` → 读取每个网络 `strProfileName`（SSID）、`dot11Ssid`、`bSecurityEnabled`、`wlanSignalQuality`、`wlanConnectionMode`（是否已连接看接口 `WlanQueryInterface` `wlan_intf_opcode_current_connection` 读 SSID）；`wifi_count()`、`wifi_ssid(i, out, cap)`、`wifi_signal(i)`、`wifi_secured(i)`、`wifi_connected(i)`；`WlanCloseHandle` 正确释放；无无线网卡返回 0 不报错。
   - Wi-Fi 连接实现可以做**仅对已知开放/已存在 profile** 的 `WlanConnect` 接口导出（参数 profile 名），但**绝不带明文密码处理用户真实 Wi-Fi、绝不在 verify 中调用**——在契约与 Spike 备注写明带密码连接需用户显式确认与 `WlanSetProfile` XML（密码内存临时构造零落盘），列入 X-08 边界。更简单稳妥：本轮 `net_audio.cpp` 只做只读 Wi-Fi 列表 + 信号 + 已连接标记 + 跳系统 `ms-settings:network-wifi` 的入口，**不实现自动改密码连 Wi-Fi**，把有限的连接留为诚实降级项（PRD M3 明令未验证前不得写假开关，诚实声明优于半成品假按钮）。
4. **探针与只读实机验证 `tools/verify-audio.py`**：
   - 编译 `probe_audio.cpp`（链接 `win/net_audio.cpp`，库：`ole32 oleaut32 propsys user32 shell32 wlanapi uuid`，用 MSVC `cl` 或 `clang++` 按机器工具链，脚本自动找 vcvars）→ 运行探针打印：`na_sessions <n>` 及各会话名/音量/静音（不修改！）、`outputs <n>`（当前默认输出设备名非空）、`wifi <m>`（本机有 Wi-Fi 网卡时 m>=0，已连接 SSID 与 `WlanGetAvailableNetworkList` 一致性检查）。
   - 断言：探针 exit 0；`outputs >= 1` 且默认设备名非空；会话接口调用不崩、非法索引 `vol(9999)`/`set_vol(9999, 50)` 安全返回错误码；`wifi` 扫描接口返回正常（0 个网络也算 PASS，不崩即可）。
   - **绝不**在 verify 脚本里调用 `set_vol` 改真实应用音量、`set_mute` 改真实静音、`SetDefaultEndpoint` 切默认输出、或 `WlanConnect`！
   - 跑 `python tools/verify-audio.py` 通过并把日志存到你自己工作树 `docs/verify/m2/verify-audio.log`（不入 git 的 log 无需 commit）。

## 交付 B：`src/net_audio_bridge.blood` + `src/panel_audio.blood`
- `src/net_audio_bridge.blood`：`namespace tidebar.bridge_na`，`extern service Native { ... }` 精确声明上述 `tb_na_*`（字符串 out-buffer `mut out: [u8]`）。**`main.blood` 现在还没 `provide` 它**，所以你的 `panel_audio.blood` **不要**在 `draw`/`hit`/`click` 里直接调用 `bridge_na.Native`（否则 `blood check` 会因 main 未 provide 报错）——采用 **`panel_tray` 的模式**：`draw(px, py, p, ...)` 接收宿主准备好的数据（例如 `names: Vec<str>, vols: Vec<i32>, mutes: Vec<i32>, sel: i32, master_vol: i32, out_names: Vec<str>, out_sel: i32` 或紧凑 struct `MixState` 由宿主传引用/值），纯绘制 + `hit`/`click` 返回动作 id 让宿主调用 `bridge_na.Native.set_vol` 等。
  - 视觉（Smooth 质感 token）：顶部标题「声音」+ 输出设备切换行（显示当前输出设备名 + 左右切换或下拉循环 id，不可用显示 `系统默认输出`）+「主音量」胶囊滑条（沿用点击直设百分比分段 id）+ 应用会话列表（每行：应用名 + 静音小喇叭图标按钮 + 一条可点设值的细滑条，支持每行独立 id 编码），空态（无音频会话显示「当前没有正在播放音频的应用」），底部提示。
  - 元素 id 编码规则干净（不冲突，如主音量 `500+pct`、第 r 行音量 `1000 + r*128 + pct_step` 或直接按行/按钮分段 id——用 `row_slider_id(r, x)` 纯函数算 id，测试验证编码解码一致！），`hit(x, y) -> i32` 纯几何，`click(id)` 不自己调 bridge（返回给宿主或由宿主解 id 调 `set_vol`），写清纯 `decode_action(id) -> (action_kind, row, value)` 便于单测与 main 使用。
  - ≥ 12 条测试：id 编码/解码往返、滑条命中值映射、空态无命中、所有几何在面板内不重叠、主音量与行音量区间隔离。
- `blood check` ok、`blood test -k panel_audio` 全绿、全量 `blood test` 绿。`win/net_audio.cpp` 能被独立 MSVC/clang 编译通过（探针已证明）。

## 契约（给 integrator / Hub 一次性接线）
`CONTRACT-S5-AUDIO.md` 写精确可粘贴片段：
1. `package.blood` `c_sources` 加 `"win/net_audio.cpp"`（已证明 libs 里 `wlanapi` 等足够，若需新 lib 写明）；
2. `main.blood` `main()` 最内层 `provide` 链加 `provide { tidebar.bridge_na.Native } { ... }`、`run_app` `needs` 加 `tidebar.bridge_na.Native`（精确说明第几层插入不会破坏配对大括号——给出修改后的完整 `main()` 函数文本最简单！复制当前 `main()` 改好发在契约里，integrator 直接替换整个 `main()`）；
3. 菜单 cmd **310**（加在 `comp_host.cpp` 面板子菜单还是顶级？为避免破坏「面板与工具」11 项数量断言，**加在顶级菜单新子菜单或「面板与工具」外的位置**，或契约注明让 integrator 同时更新 `verify-panels.py` 的 `ITEMS` 加第 12 项——给出两个方案并推荐**加入「面板与工具」同步改 `ITEMS` 与 `PANELS`**，因为 12 个面板统一入口对用户更直观！写清 `verify-panels.py` 需同步的行号与内容）；
4. `main.blood` `cmd == 310` 打开（`panel_id = 12`, `panel_w/h = panel_audio.W/H`；先调 `na.refresh()` + `audio_volume()` 组状态到 `Vec` 缓存，加 ~1s 刷新节流）、draw 分支（放 G3 `if pf_vis.active` 按 `pan_vis == 12` 画，坐标 `pf_vis.rect.x/y`）、点击分支（按你的 decode 调 `bridge_na.Native` 的 set_vol/set_mute/切换输出后刷新缓存）、键盘 Up/Down 与 Esc。

## 时间纪律
35–45 分钟内完成；遇 `IPolicyConfig` vtable 不稳立刻砍掉切换改诚实打开系统声音设置，不卡壳。commit 你的新文件（不含 package.blood），worker_done 简明回报。
