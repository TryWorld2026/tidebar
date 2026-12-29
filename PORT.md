# Tidebar 0.3.0 · Smooth 的 Blood 移植

Tidebar 是 Smooth 在 Windows 11 上的原生 Blood 移植，上游固定为 `fursonek/smooth` 的 `1f8b2cc07c88b0a524974bae6487ce537c1d9786`（见 [UPSTREAM](UPSTREAM)）。本文按当前集成工作区（含未提交改动）的 [package.blood](package.blood) 与 `src/` 源码核对，版本为 `0.3.0`。

## 运行与构建

在 Windows 11 x64 上需要 Blood 0.0.26 和 LLVM 的 `llvm-objcopy`。在仓库根目录执行 `tools/build.ps1` 会先构建 Release 控制台程序，再把子系统转换为 Windows GUI 并输出 `dist\Tidebar.exe`，同时复制许可证与上游版本说明到 `dist/`。

```powershell
.\tools\build.ps1
blood check
blood test
blood test --engine native
```

普通启动直接运行 `dist\Tidebar.exe`。首次运行且尚无 `settings.json` 时会自动打开三步使用引导。默认不与系统任务栏抢位，替代 Explorer 任务栏、全局快捷键和登录启动均为默认关闭的可选项。

- 单击问候语或时钟打开主页与 Quick 区域。单击状态块可进入网络、蓝牙、声音或电源详情，也可以打开音频、电源、托盘、虚拟桌面、键盘布局、天气和 GitHub 贡献面板。
- 单击四点图标打开 Start 搜索。支持应用、计算器、自然语言计时、网页快捷词与网址、可选本机文件索引搜索和首字母跳转。右键应用固定或取消固定自有收藏（最多 6 个），右键四点图标或按 Alt+Tab（启用快捷键后）进入窗口切换器。
- 按住任务栏岛屿拖动可换位，支持顶、底、左、右四边、悬浮与自动隐藏。启用悬停预览后，在应用图标上停留会显示带实时 DWM 缩略图的预览，悬停预览中的窗口可直接激活或关闭。
- 剪贴板历史默认关闭，开启后仅在内存中保留最多 30 条文本、文件或 DIB 图片，退出或关闭开关即清空。文本与链接可复制或预览二维码，图片可触发本地 OCR，回车可把选中项写回剪贴板并尝试向原前台窗口模拟 Ctrl+V 粘贴，Ctrl+Enter 只复制。粘贴前会检查目标窗口仍在前台且修饰键已松开。
- 数据保存在 `%LOCALAPPDATA%\Tidebar-Blood`，可用环境变量 `TIDEBAR_HOME` 改到独立目录。主要文件为 `settings.json`、`agenda.json`、`favorites.json`、`habits.json` 与 `sources.json`。设置导入导出为 JSON 并保留本机权限、快捷键与接管选项的边界处理。
- 再次启动默认实例会通过命名互斥体找到现有窗口并转发面板打开请求。面板参数有 `--home`、`--start`、`--quick`、`--switcher`、`--clips`、`--settings`、`--tools`、`--audio`、`--power`、`--tray`、`--weather`、`--github`、`--network`、`--bluetooth`、`--players`、`--desks`、`--layouts`、`--performance` 与 `--welcome`。
- `--try` 是试用模式，不启用系统任务栏接管、全局键盘钩子和系统设置改动，不是默认模式。`--light`、`--no-anim`、`--no-media` 与 `--diagnostics` 覆盖初始外观和诊断输出，`--version` 与 `--help` 打印版本和用法。`--quit` 通知现有实例退出， `--restore` 按保存记录强制恢复 Explorer 任务栏。内部的 `--guard <pid>` 与 `--watch <pid>` 供脱离主进程的看护副本使用。

实机冒烟脚本见 [tools/smoke.py](tools/smoke.py)，需要 Python 与 Pillow 及隔离的交互桌面。性能对照脚本 [tools/bench.py](tools/bench.py) 与参考对照脚本 [tools/reference.py](tools/reference.py) 需要按实际路径指定 Smooth 可执行文件。两者后台功能覆盖不同，这里不给出倍数结论，也不把脚本存在视为硬件测试结论。

## 迁移矩阵

核对 `fursonek/smooth` 在 `1f8b2cc07c88b0a524974bae6487ce537c1d9786` 下 `crates/` 中非 `film` 的 139 个 `.rs` 文件，对照集成工作区的 `src/*.blood` 与 `tools/`。下表行顺序固定为原有 139 行顺序，文件名相对上游 `crates/`。链接是相对集成仓库根目录的源码路径，`—` 表示该行无对应实现链接。

状态含义如下。

- **已移植** 指该纯逻辑模块的上游行为与测试向量在 Blood 中覆盖且有对应测试。符合 Blood 习惯的方法接收者、数值或名称映射在行内注明，不代表整个功能已接入界面。
- **部分** 指已有对应实现、平台模块或界面接入，但公开 API、系统集成、生命周期、渲染或部分边界行为仍有差异。
- **未接入** 指当前集成树中没有该模块对应的实现或用户功能。

| 状态汇总 | 已移植 | 部分 | 未接入 | 合计 |
|---|---|---|---|---|
| 文件数 | 11 | 81 | 47 | 139 |

## 与上游的主要差异

- **系统外壳与任务栏** 替代系统任务栏是默认关闭的可选项。开启后会校验 Explorer 所有权与目录互斥锁，写入恢复记录，启动一次性看护进程等待本实例退出并恢复任务栏，主循环也会处理 Explorer 重启后的再隐藏。系统托盘没有代理 `Shell_TrayWnd` 消息流，托盘面板只是按需用 UI Automation 列出项目并以通用图标加名称的行展示。系统开始菜单与 Tidebar Start 并存，`Theirs` 补偿状态机与 UIA 服务端无障碍树缺失。
- **显示布局与渲染** 支持四边任务栏、左右竖排、多显示器场景、悬浮、三种自动隐藏模式、显示桌面按钮和悬停预览。任务栏固定类型仍主要是仪表、状态、应用、胶囊与桌面按钮，固定未运行应用不显示。上游 `--render` 与 `--render layers` 离屏绘制未接入 `main.blood`，像素级等价未建立。
- **Start 与搜索** 已有应用目录、最多 6 个自有收藏、首字母索引视图、计算器与计时表达式、网页快捷搜索与网址识别、Windows Search OLE DB 文件检索及用户文件夹回退、拼音或错字容错、备用键盘布局重试、可选使用习惯加权和右侧结果详情。仍缺 Windows 固定磁贴与开始菜单文件夹数据模型、任务栏固定项同步、卸载入口、Steam 库、Everything IPC 与设置等系统命令搜索类别。
- **Quick 与设备控制** 已能切换 Wi-Fi 无线电开关、移动热点、蓝牙无线电、已保存 VPN 配置连接断开、音频输出设备、每应用音量与静音、麦克风总静音、电源模式与电源计划，以及主屏亮度。夜间模式、投屏和系统通知开关在 Quick 中仍跳转系统设置。Wi-Fi 扫描与密码连接、蓝牙设备连接断开与电量环、蓝牙耳麦驱动切换和多屏分别调亮度未完成。隐私指示灯模块只提供接口与测试，尚未在界面显示。
- **主页、媒体与剪贴板** 已有周月历、自建待办与日程、本地及订阅 ICS 导入与会议链接、计时与事件提前提醒、多播放器列表选择与传输 seek 封面、手动载入本地 LRC 歌词、文本文件图片剪贴板、OCR、链接二维码和目标窗口粘回，以及默认关闭的 Windows 通知中心列表读取、单条移除与清空。缺通知按钮回调与协议点击激活、常驻通知推送会话、截图卡片与自动过期、OLE 向外拖出、在线歌词匹配和 AI 用量卡片。
- **平台与工程边界** 已有文件与颜色选择器、壁纸设置、系统强调色读取、Run 键登录启动、跟随系统深浅色和进程网络 GPU 性能详情。缺失 `core` 与 `platform` 上游库命名空间导出、TOML 完整配置、多语言资源框架（界面固定中文且 `AM/PM` 固定英文）、卸载流程、更新下载交接、AI 代理会话解析、`secrets` 内容密钥扫描、跨解析器统一垃圾输入测试入口与资源图标清单嵌入。

## compose（8）

| 上游文件（相对 `crates/`） | 状态 | Blood 对应与剩余功能 |
|---|---|---|
| `compose/src/effect.rs` | 未接入 | `—`。`Value`、`Effect`、`CompositionEffectFactory` 效果节点图与 saturation、blur 属性声明没有对应 Blood 实现。 |
| `compose/src/gfx.rs` | 部分 | [src/compose.blood](src/compose.blood) 建立 D3D11、D2D、DWrite、Compositor 设备与桌面 target，[src/painter.blood](src/painter.blood) 管私有 `Layer` 表面。`Gfx` 与 `Layer` 不是上游公开 API 形态，缺 `generation`、`recover`、`offscreen` 与共享表面完整语义。 |
| `compose/src/glass.rs` | 部分 | [src/glass.blood](src/glass.blood) 与 [src/shadow.blood](src/shadow.blood) 提供模糊 backdrop、渐变 tint、圆角 rim、阴影和 `Glass.move_to` 弹簧移动，由 [src/scene.blood](src/scene.blood) 驱动显隐与过渡。缺 `Backdrop`、`GlassStyle`、`Shape` 公开样式体系及 `fade`、`fade_late`、`zoom` 等完整公开方法表。 |
| `compose/src/lib.rs` | 部分 | 组合层拆在 `tidebar.main` 私有文件 [src/compose.blood](src/compose.blood)、[src/glass.blood](src/glass.blood)、[src/painter.blood](src/painter.blood) 中，无 `compose` 库导出，也无上游模块聚合入口。 |
| `compose/src/painter.rs` | 部分 | [src/painter.blood](src/painter.blood) 的私有 `Canvas` 支持 `fill`、`dot`、`line`、`ring`、`text`、`glyph` 与 `icon`。缺公开 `Painter`、`Bitmap`、`TextStyle`、`Align`、`Shared` 类型以及通用位图、渐变填充、裁剪栈、富文本测量与字符索引 API。 |
| `compose/src/parts.rs` | 未接入 | `—`。`Frame`、`Wave`、`Marquee`、`Verse`、`Caret`、`Lens`、`glide`、`push` 与 `soft_edges` 均未实现。主页歌词只是普通文本行，不带跑马灯或波形组件。 |
| `compose/src/play.rs` | 部分 | [src/pictures.blood](src/pictures.blood) 有图标层与悬停放大，[src/scene.blood](src/scene.blood) 有面板内容淡入缩放过渡。上游 `Away`、`Carrier`、`Touch` 与 `hop`、`dip`、`fly`、`bloom` 指针波浪、让位和点击光晕未接入。 |
| `compose/src/thumbs.rs` | 部分 | [src/switcher.blood](src/switcher.blood) 通过 DWM 注册实时缩略图并按来源比例居中缩放，支持切换器网格和悬停预览，过滤或面板关闭后释放。缺上游公开 `Thumbs` 封装接口及完整恢复状态机，注册在动画稳定后延迟执行。 |

## core（49）

| 上游文件（相对 `crates/`） | 状态 | Blood 对应与剩余功能 |
|---|---|---|
| `core/build.rs` | 未接入 | `—`。[package.blood](package.blood) 未嵌入 `lang/*.txt` 压缩语言包，也未生成 `@meta` 语言探测头。 |
| `core/src/agents.rs` | 未接入 | `—`。T3 Code、OpenCode 与 Copilot 会话解析以及 `Agent`、`Phase`、`Wsl` 状态摘要缺失。 |
| `core/src/applist.rs` | 部分 | [src/launcher.blood](src/launcher.blood) 递归枚举开始菜单快捷方式与 AppsFolder 并打平排序，[src/results.blood](src/results.blood) 的界面函数按首字母计算 28 个跳转格并滚动定位。缺上游纯数据 API `rows` 分组、`letters` 列表与 `homes` 文件夹归属。 |
| `core/src/banner.rs` | 未接入 | `—`。重复 Windows 横幅收纳与自动恢复 `Banner` 缺失。 |
| `core/src/bluetooth.rs` | 部分 | [src/radios.blood](src/radios.blood) 提供经典与 BLE 蓝牙设备的合并、连接布尔状态与去重排序，模型为私有于 `radios` 接口的简化 `Bluetooth` 结构。缺 `DeviceKind`、`kind`、电量 `Level` 与 `rings` 电量环，配对设备行只打开系统设置。 |
| `core/src/bubble.rs` | 未接入 | `—`。无 `Bubble` 时序判定与 `brightness` 浮窗尺寸分类。滚轮调音量时胶囊短暂显示音量数值只是 [src/bar.blood](src/bar.blood) 的定时文字提示，不接管或抑制系统提示窗。 |
| `core/src/calc.rs` | 已移植 | [src/calc.blood](src/calc.blood) 与 [src/calc_tests.blood](src/calc_tests.blood) 覆盖 `eval`、`show` 及上游测试。已接入 [src/start.blood](src/start.blood) 即时求值和复制结果，界面调用固定 `comma`、`points` 为 `false`。 |
| `core/src/codes.rs` | 已移植 | [src/notify_codes.blood](src/notify_codes.blood) 把上游 `find` 映射为公开 `find_code`，[src/notify_codes_tests.blood](src/notify_codes_tests.blood) 用 4 个测试组覆盖上游 8 组多语言提示、土耳其语大小写、年份排除、电话与优先级向量。当前主页通知行尚未调用该提取器。 |
| `core/src/config.rs` | 部分 | [src/prefs.blood](src/prefs.blood) 持久化 JSON 偏好并支持便携导入导出与 `.bad` 回退，字段含主题、动效速度、强调色、不透明度、媒体、剪贴板、四边位置、自动隐藏、多屏、悬浮、快捷键、接管、通知与计时等。[src/layout.blood](src/layout.blood) 有 `Edge` 模型。仍非上游 TOML `Config`，缺完整 `Island`、`Tool`、`Bar`、`Profile` 与外部文件修改热加载。 |
| `core/src/copilot.rs` | 未接入 | `—`。GitHub Copilot 事件流会话状态 `Session` 与 `about` 解析缺失。 |
| `core/src/counters.rs` | 部分 | [src/perf_counters.blood](src/perf_counters.blood) 以私有 `read_perf` 解析 `PerfQueryCounterData` 缓冲并处理截断或异常长度，由 [src/perf.blood](src/perf.blood) 真实采样调用，测试见 [src/perf_tests.blood](src/perf_tests.blood)。未导出上游公开泛型 `read` 接口。 |
| `core/src/date.rs` | 部分 | [src/date.blood](src/date.blood) 与 [src/date_tests.blood](src/date_tests.blood) 覆盖日期运算、格式化和提醒窗口函数。`clock` 与 `clock_seconds` 的 12 小时制固定英文 `AM/PM`，未接上游 `i18n` 模块 `half_day` 的当前语言标记。 |
| `core/src/downloads.rs` | 未接入 | `—`。浏览器临时下载文件后缀判定 `starts_something` 与完成判定 `complete` 均缺失。 |
| `core/src/edit.rs` | 部分 | [src/edit.blood](src/edit.blood) 用 Win32 `EDIT` 控件处理输入法、选区读取与系统剪贴板快捷键，并由合成层绘制文字和光标。缺纯逻辑 `TextBox`、`Move` 与公开组合串 `Preedit` 模型，草稿上限为 1023 字符。 |
| `core/src/feeds.rs` | 已移植 | [src/feeds.blood](src/feeds.blood) 提供全部上游类型与 `sky`、`towns`、`town_names`、`weather`、`hours`、`sun`、`air`、`air_level`、`calendar`、`calendar_file`、`github_user`、`contributions`、`vdf` 函数，并附请求 URL 与 WinHTTP 获取封装。`Weather.hours` 按 Blood 值语义返回 `Vec<Hour>`，`calendar_file` 签名带 `Web` 权限标记但内部只查本地文件，[src/feeds_tests.blood](src/feeds_tests.blood) 20 个测试覆盖上游 17 项测试及补充边界，天气和贡献数据已接入面板。 |
| `core/src/finger.rs` | 未接入 | `—`。触摸抖动阈值与滚动拖拽消歧 `Finger`、`Step`、`Lift` 缺失，当前指针交互按鼠标消息处理。 |
| `core/src/flow.rs` | 部分 | [src/flow.blood](src/flow.blood) 移植私有 `flow_speed` 字节速率计算与网卡优选评分，被 [src/perf.blood](src/perf.blood) 用于吞吐采样并在 CPU 详情面板显示上下行速率，规则测试在 [src/perf_tests.blood](src/perf_tests.blood)。未导出上游公开 `Count` 与 `Flow.speed` 类型方法。 |
| `core/src/gpu.rs` | 部分 | [src/gpu.blood](src/gpu.blood) 与 [src/perf.blood](src/perf.blood) 实现 GPU 引擎计数器名称解析、负载选取、显存与卡片粘滞选择并用于详情面板，测试在 [src/perf_tests.blood](src/perf_tests.blood)。缺公开 `Load`、`Engines`、`Choice`、`Past` 历史队列完整 API。 |
| `core/src/habits.rs` | 已移植 | [src/habits.blood](src/habits.blood) 的 `Habits.learn` 与 `Habits.lifts` 覆盖上游学习、前缀加权与改选覆盖规则，另加排序、容量和 JSON 持久化扩展，[src/habits_tests.blood](src/habits_tests.blood) 包含上游三组数值向量。已在 [src/start.blood](src/start.blood) 作为默认关闭的可选搜索排序接入。 |
| `core/src/hush.rs` | 部分 | 上游该文件是多个设备静音状态的聚合与记忆恢复，而非系统勿扰。[src/mixer.blood](src/mixer.blood) 仅移植了对应 `out` 的私有 `quiet_from` 聚合麦克风总静音状态并有测试，`microphones` 可统一切换麦克风静音。缺记忆原本静音集合的 `Hush` 结构与 `set` 恢复规则。 |
| `core/src/i18n.rs` | 部分 | [src/quickadd.blood](src/quickadd.blood) 内嵌多语言时长词表，[src/eventparse.blood](src/eventparse.blood) 内嵌中英文日期时间词表，[src/start.blood](src/start.blood) 搜索维基快捷词固定使用 `zh`。其余界面文案硬编码中文，`AM/PM` 固定英文，缺 `Words`、`Locale`、`detect`、`set_language` 与运行时语言包。 |
| `core/src/ics.rs` | 部分 | [src/ics.blood](src/ics.blood) 有 `Event`、`meeting`、`whole`、`read_file`、解析与本地或网络订阅 `load`，支持折叠、时区、重复规则、参会链接和文件上限，38 个测试在 [src/ics_tests.blood](src/ics_tests.blood)，并经 [src/sources.blood](src/sources.blood) 接入主页事件和提醒。上游 `events` 映射为 `parse` 且用固定分钟偏移而非 `to_local` 闭包，跨夏令时区间换算及 7 项上游月度或 DST 测试未完全对齐。 |
| `core/src/jumps.rs` | 未接入 | `—`。任务栏按钮右键跳转列表纯逻辑 `Jump`、`Group`、`file_name`、`fit` 缺失。 |
| `core/src/keyboard.rs` | 部分 | [src/layouts.blood](src/layouts.blood) 有 `Layout` 结构、私有标签生成及 `writes_two_ways`、`ime_sign`、`next_layout` 规则与测试，标签和输入规则见 [src/layouts_tests.blood](src/layouts_tests.blood)。公开函数名为扩展后的集合，上游 `label`、`sign`、`next` 原名未公开，循环切换规则也未接入全局快捷键。 |
| `core/src/layout.rs` | 部分 | [src/layout.blood](src/layout.blood) 公开了上游全部纯函数与 `Seat`、`Edge`、`Item`、`Placed` 类型，[src/layout_tests.blood](src/layout_tests.blood) 覆盖全部 14 个上游测试场景，`Item.kind` 固定为 `i32`。界面使用了四边 `Edge.place`、`rows`、`grow`、`fit_apps` 与 `drop_index`，而 `drop_at`、`land`、`input_bounds`、`above_keyboard` 等纯函数未接入实际窗口定位。 |
| `core/src/lib.rs` | 部分 | 功能拆成 `tidebar.calc`、`date`、`layout`、`prefs`、`agenda`、`timer`、`feeds`、`ics` 等独立命名空间，无统一 `core` 导出与上游 `APP` 常量。 |
| `core/src/looks.rs` | 未接入 | `—`。无独立 `Looks` 与 `Asks` 轮询调度模型，主循环 [src/main.blood](src/main.blood) 只用固定计时器周期和秒数取模触发刷新。 |
| `core/src/lyrics.rs` | 部分 | [src/lyrics.blood](src/lyrics.blood) 移植 `Line`、`parse` 与 `line_at` 并有测试，经 [src/dialogs.blood](src/dialogs.blood) 手动选择 LRC 后由 [src/home.blood](src/home.blood) 按播放进度显示当前句。缺 `Song` 类型与在线地址或匹配函数 `address`、`songs`、`pick`。 |
| `core/src/night.rs` | 未接入 | `—`。夜间模式注册表记录识别与状态判定 `on`、`switched` 缺失。 |
| `core/src/qr.rs` | 已移植 | [src/qr.blood](src/qr.blood) 以 `Matrix`、`encode` 与 `Matrix.dark` 对应上游 `Code`、`code` 与 `dark`，支持版本 1 至 20 字节模式、ECC L 纠错、掩码与格式信息，[src/qr_tests.blood](src/qr_tests.blood) 覆盖上游三组标准测试并补充容量边界。已在剪贴板链接预览中绘制二维码。 |
| `core/src/quickadd.rs` | 部分 | [src/quickadd.blood](src/quickadd.blood) 有 `narrow`、`length`、`duration`、`timer` 及测试，[src/eventparse.blood](src/eventparse.blood) 以 `Event` 移植 `Entry` 和 `parse` 的中英子集并接入 [src/edit.blood](src/edit.blood) 提交。缺 `Sum` 与 `sum`，其余语言词表和完整 `i18n` 联动未接入，时长词表仍是多语言并集。 |
| `core/src/release.rs` | 未接入 | `—`。GitHub 新版本检查 `Version`、`Release`、`read` 与本地发布记忆 `Memory`、`News` 缺失。 |
| `core/src/removal.rs` | 未接入 | `—`。卸载注册表枚举与 MSI 匹配 `Entry`、`Remove`、`Entries`、`title`、`split`、`msi` 及卸载执行缺失，设置只跳转系统应用列表。 |
| `core/src/search.rs` | 部分 | [src/search.blood](src/search.blood) 公开 `plain`、`score`、`score_exact`、`mentions`、`other_layout`、`program_score`、`encode`、`shortcut`、`as_url` 及扩展的 `shortcut_in`，5 个合并测试在 [src/search_tests.blood](src/search_tests.blood)。上游公开 `fold` 未导出为公共函数，默认 `shortcut` 的维基语言固定为 `en` 而界面固定传 `zh`，未随动态语言切换。 |
| `core/src/secrets.rs` | 未接入 | `—`。文本内密钥、令牌与私钥内容识别 `looks_secret` 缺失。[src/stash.blood](src/stash.blood) 只按密码管理器剪贴板格式或特定密码页 URL 排除来源，不做文本内容密钥扫描。 |
| `core/src/start.rs` | 部分 | [src/start.blood](src/start.blood) 有全量应用 6 列网格、首字母视图和最多 6 个自有持久化收藏，[src/favorites.blood](src/favorites.blood) 负责保存与排序。缺 `StartPins`、`Pin`、`Folder`、`Tile`、`Zone`、`Target`、稳定文件夹 ID、Windows 磁贴读取、文件夹展开、拖拽固定和 `exported` 导出。 |
| `core/src/stash.rs` | 部分 | [src/stash.blood](src/stash.blood) 有 `ItemKind`（文本、文件、图片）、内存 `Shelf`、30 条上限与置顶优先、CF_HDROP 文件列表解析写回、DIB 与 DIBV5 图片解码及缩放预览，测试在 [src/stash_tests.blood](src/stash_tests.blood)，界面在 [src/clips.blood](src/clips.blood)。缺上游 `ShotOffers`、`Picture`、`Sort` 类型与截图生命周期、分类过滤枚举和持久化索引。 |
| `core/src/stats.rs` | 部分 | [src/perf.blood](src/perf.blood) 与 [src/perf_counters.blood](src/perf_counters.blood) 解析本机进程快照、计算 CPU 差值并按 CPU 与内存排序出前若干进程，显示在 CPU 详情面板，测试在 [src/perf_tests.blood](src/perf_tests.blood)。缺公开 `entries`、`top` 函数签名、`Instance` 与 `By` 模型、`may_end` 结束权限规则及结束进程操作。 |
| `core/src/store.rs` | 部分 | [src/agenda.blood](src/agenda.blood)、[src/prefs.blood](src/prefs.blood)、[src/favorites.blood](src/favorites.blood) 与 [src/habits.blood](src/habits.blood) 负责带版本的 JSON 原子写入和损坏回退，`KeptTimer` 在 [src/timer.blood](src/timer.blood) 随设置保存恢复。仍同步写盘而非上游后台 `Writer`，格式不是上游原布局，`Todo.day` 不单独保存，缺 `ScreenTime`、`claude_files` 与 `forget`。 |
| `core/src/tasks.rs` | 部分 | [src/apps.blood](src/apps.blood) 按 AUMID 或 exe 分组并保持稳定键顺序与窗口句柄，支持激活、最小化、关闭请求与多窗循环，接入任务栏点击、右键窗口列表和 Win+数字快捷键。缺固定未运行应用及 `pinned`、`pins`、`hidden`、`Aside` 和 `switch_menu`、`recent`、`by_use`、`mend` 等完整纯规则。 |
| `core/src/toast.rs` | 已移植 | [src/toast.blood](src/toast.blood) 公开 `lines`、`source`、`Face`、`face`、`asks`、`Click`、`click`、`listener`、`session`、`groups`、`callers`、`badge` 全部上游接口，[src/toast_tests.blood](src/toast_tests.blood) 10 个测试覆盖上游 14 项测试的 XML 与协议向量及补充边界。这是纯解析库，当前 [src/notify.blood](src/notify.blood) 通知列表走自身文本读取路径，尚未消费这些点击和角标结果。 |
| `core/src/tray_menu.rs` | 未接入 | `—`。托盘菜单焦点与前台归属状态机 `MenuFocus`、`Action`、`change` 缺失。 |
| `core/src/usage.rs` | 未接入 | `—`。Claude、Codex 等额度窗口与回合解析 `Window`、`Plan`、`Turn`、`merge` 等缺失。 |
| `core/src/usage/asked.rs` | 未接入 | `—`。主动查询 Claude 与 Codex 配额报告的 `Report`、`claude_report`、`codex_report` 缺失。 |
| `core/src/usage/money.rs` | 未接入 | `—`。费用金额类型 `Money` 与格式化缺失。 |
| `core/src/usage/orca.rs` | 未接入 | `—`。Orca 账户额度序列读取与点集解析缺失。 |
| `core/src/usage/saved.rs` | 未接入 | `—`。脚本保存的服务配额原始响应读取与落盘接入缺失。 |
| `core/src/wheel.rs` | 已移植 | [src/wheel.blood](src/wheel.blood) 在 `tidebar.main` 内以私有 `Steps` 与 `turn` 移植整格、精细触摸板阈值、惯性抑制和反向重置，并由 [src/wheel_tests.blood](src/wheel_tests.blood) 覆盖。接入条带滚轮调音量或切窗口以及各面板滚动。 |
| `core/tests/garbage.rs` | 未接入 | `—`。上游跨解析器统一损坏输入限时与防崩溃语料套件未作为测试入口移植。现有 Blood 测试只在各自模块内覆盖部分畸形输入和长度边界。 |

## motion（1）

| 上游文件（相对 `crates/`） | 状态 | Blood 对应与剩余功能 |
|---|---|---|
| `motion/src/lib.rs` | 已移植 | [src/motion.blood](src/motion.blood) 与 [src/motion_tests.blood](src/motion_tests.blood) 覆盖 `Spring`、`sample`、`Animated`、`Style`、`Speed`、`Motion` 的公开函数，时间按约定映射为秒 `f32` 与调用方传入时间戳，界面过渡用于面板切换和内容缩放。 |

## platform（39）

| 上游文件（相对 `crates/`） | 状态 | Blood 对应与剩余功能 |
|---|---|---|
| `platform/examples/probe.rs` | 未接入 | `—`。无 `wins`、`apps` 模块探测示例程序，现有 `--diagnostics` 只向标准错误输出窗口尺寸和 DPI。 |
| `platform/src/agents.rs` | 未接入 | `—`。T3 Code 本地数据库定位、读取与额度查询 `root`、`stamp`、`read`、`link`、`limits` 缺失。 |
| `platform/src/apps.rs` | 部分 | [src/launcher.blood](src/launcher.blood) 枚举开始菜单快捷方式与 AppsFolder 并启动 EXE 或 AUMID，提供图标提取，[src/apps.blood](src/apps.blood) 提供窗口图标。缺开始菜单文件夹层级保留、任务栏固定项读取、`uninstall`、Steam 库、最近使用记录、`preview` 参数化绘制与通知来源 `sender_name`、`listener` 解析。 |
| `platform/src/ask.rs` | 未接入 | `—`。隐藏窗口启动子进程逐行对话并清理整个进程树的 `Next` 与 `talk` 缺失。 |
| `platform/src/audio.rs` | 部分 | [src/mixer.blood](src/mixer.blood) 枚举输出设备与进程会话，支持切换输出设备、每应用音量与静音、麦克风总静音和会话播放状态，测试在 [src/mixer_tests.blood](src/mixer_tests.blood)，界面在 [src/controls.blood](src/controls.blood)。缺频谱 `BANDS` 与 `listen`、`Ears` 和公开 `Cmd` 音频线程接口。 |
| `platform/src/badges.rs` | 未接入 | `—`。Store 或 UWP 应用通知数字角标监听 `Numbers` 与 `start` 缺失。[src/toast.blood](src/toast.blood) 仅有未接入列表显示的 XML 角标字符串解析器。 |
| `platform/src/clipboard.rs` | 部分 | [src/stash.blood](src/stash.blood) 通过 `AddClipboardFormatListener` 监听序号变化，读取文本、CF_HDROP 文件和 DIB 图片并可写回这些格式，主循环按 50 ms 最多重试 20 次并在监听不可用时按秒检查。缺图片或文件的来源应用与拥有者程序信息、`write_secret` 和上游 `watch` 流接口。 |
| `platform/src/copilot.rs` | 未接入 | `—`。Copilot 会话目录扫描与文件增量读取 `root`、`Stamp`、`stamp`、`read` 缺失。 |
| `platform/src/counters.rs` | 部分 | [src/perf.blood](src/perf.blood) 用私有 `Counters` 服务封装 `PerfOpenQueryHandle`、`PerfAddCounters`、`PerfQueryCounterData` 与 `PerfCloseQueryHandle` 并由 `Monitor` 驱动，[src/perf_counters.blood](src/perf_counters.blood) 负责安全解包。没有上游独立的公开 `Counters.open` 与 `Counters.read` 模块 API。 |
| `platform/src/desks.rs` | 部分 | [src/desks.blood](src/desks.blood) 提供 `Desk` 列表、相对切换 `go`、新建 `add`、关闭 `close` 与任务视图 `task_view`，测试在 [src/desks_tests.blood](src/desks_tests.blood)，接入 [src/workspace_view.blood](src/workspace_view.blood) 面板。切换按键序列通过模拟输入完成，缺后台 `Watch` 桌面变更订阅和按 GUID 或任意窗口跨桌面移动的完整 API。 |
| `platform/src/downloads.rs` | 未接入 | `—`。下载目录监视 `Download`、`watch`、`stop` 未实现。 |
| `platform/src/files.rs` | 部分 | [src/filehits.blood](src/filehits.blood) 用 `Search.CollatorDSO` OLE DB 查询 Windows Search 索引并按修改时间排序，索引不可用时回退桌面、文档和下载目录的非递归查找，测试在 [src/filehits_tests.blood](src/filehits_tests.blood)。已由 [src/actions.blood](src/actions.blood) 接入 Start 文件结果，缺 `Watch` 变更订阅和 `elsewhere` 接口。 |
| `platform/src/files/everything.rs` | 未接入 | `—`。Everything 1.4.1 及以上版本的 IPC 文件检索 `search` 未接入。 |
| `platform/src/gpu.rs` | 部分 | [src/perf.blood](src/perf.blood) 与 [src/gpu.blood](src/gpu.blood) 采样 GPU 引擎负载、显存和主显卡选择并显示于 CPU 详情面板，测试在 [src/perf_tests.blood](src/perf_tests.blood)。未导出上游公开 `Gpu` 与 `Cards` 封装类型。 |
| `platform/src/headset.rs` | 未接入 | `—`。蓝牙音频设备连接与断开的驱动私有调用 `ends` 和 `ask` 缺失。 |
| `platform/src/hotspot.rs` | 部分 | [src/radios.blood](src/radios.blood) 读取移动热点运行状态并通过 `toggle(2, on)` 调用 Windows 网络操作员热点管理接口开关，测试在 [src/radios_tests.blood](src/radios_tests.blood)，直接接入 [src/radio_view.blood](src/radio_view.blood) 的移动热点行。功能在 `Network` 模型内提供，未单独公开上游 `get` 与 `switch` 函数签名。 |
| `platform/src/image.rs` | 部分 | [src/painter.blood](src/painter.blood) 能画 HICON，[src/media.blood](src/media.blood) 用 WIC 把封面流解码为 HICON，[src/stash.blood](src/stash.blood) 解码 DIB 为预览像素。缺通用公开 `Pixels` 类型、`load`、`save_png`、`for_dark`、`for_light`、`round_off` 与 `trim` API。 |
| `platform/src/indicator.rs` | 未接入 | `—`。接管和恢复 Windows 原生亮度或音量提示浮窗的 `restore`、`wake`、`replace` 缺失。 |
| `platform/src/jumps.rs` | 未接入 | `—`。读取 shell 跳转列表数据 `read` 缺失。 |
| `platform/src/keyboard.rs` | 部分 | [src/layouts.blood](src/layouts.blood) 面向指定目标窗口句柄读取当前键盘布局列表并通过输入语言消息切换，接入键盘布局面板，测试在 [src/layouts_tests.blood](src/layouts_tests.blood)。缺上游 `Now`、`Ask` 和后台 `start` 监听循环，需打开面板手动读取或刷新。 |
| `platform/src/keys.rs` | 部分 | [src/shortcuts.blood](src/shortcuts.blood) 用 `SetWindowsHookExW` 低级键盘钩子处理 Win 单按、Ctrl+Esc、Alt+Tab 与 Shift 反向和 Esc 取消、Win+A、Win+N、Win+S、Win+V、Win+X、Win+B、Win+Ctrl+V 及 Win+数字，并以 `SendInput` 发送遮罩键和 Ctrl+V，测试在 [src/shortcuts_tests.blood](src/shortcuts_tests.blood)。仅覆盖上述默认关闭的子集，缺上游公开 `Key` 常量全集、音量媒体键接管、`pasting_by_hand` 与忙碌判定模型。 |
| `platform/src/lib.rs` | 未接入 | `—`。无平台库聚合导出与公开 `Post<T>` 回调类型，后台通信用私有 `std.sync.Channel` 在各工作线程间传递消息。 |
| `platform/src/media.rs` | 部分 | [src/media.blood](src/media.blood) 支持多播放器枚举、按播放器选择曲目、播放暂停上下曲、seek 和封面 HICON，测试在 [src/media_tests.blood](src/media_tests.blood)，经 [src/jobs.blood](src/jobs.blood) 接入播放器面板与主页。`Track` 仅含标题、歌手、播放态与进度时长，`Player` 仅含 id、名称与播放态，缺 `can_next`、`can_prev`、`can_seek`、`source` 等字段和公开 `Cmd`、`Button`、`quiet` 类型。 |
| `platform/src/net.rs` | 部分 | [src/radios.blood](src/radios.blood) 提供 Wi-Fi 无线电开关和链路状态读取，链路图标类型在 [src/stats.blood](src/stats.blood)，面板在 [src/radio_view.blood](src/radio_view.blood)。缺 Wi-Fi SSID 扫描与密码连接 `Wifi`、`Asked`、飞行模式开关 `Net` 与后台 `Watch` 网络监视。 |
| `platform/src/night.rs` | 未接入 | `—`。夜间模式注册表写入与即时生效 `get`、`switch` 缺失，Quick 夜间模式按钮只打开 Windows 设置页。 |
| `platform/src/notify.rs` | 部分 | [src/notify.blood](src/notify.blood) 通过 WinRT 通知监听器按需请求权限并列出通知标题、正文、来源 AUMID 与时间，支持按 id 移除和清空，测试在 [src/notify_tests.blood](src/notify_tests.blood)。经 [src/actions.blood](src/actions.blood) 接入主页通知区（默认关闭），采用定时轮询而非上游 `Event`、`Cmd`、`start` 推送会话，不支持通知按钮或点击协议激活，缺公开 `whole_sender` 函数。 |
| `platform/src/ocr.rs` | 部分 | [src/ocr.blood](src/ocr.blood) 提供 `ready` 和面向剪贴板图片项的 `recognize` Windows 本地 OCR，带超时并测试了文本清理规则，见 [src/ocr_tests.blood](src/ocr_tests.blood)。已接入剪贴板图片按钮并把识别文本放回暂存区，上游函数名 `read` 未沿用，也没有独立截图 OCR 流程。 |
| `platform/src/opencode.rs` | 未接入 | `—`。OpenCode 本地数据库只读查询 `database`、`stamp`、`read`、`link` 缺失。 |
| `platform/src/power.rs` | 部分 | [src/stats.blood](src/stats.blood) 读电池电量与充电标志，[src/brightness.blood](src/brightness.blood) 支持主屏亮度读写（内置面板、HDR SDR 白点和外接 DDC/CI），[src/energy.blood](src/energy.blood) 提供电源模式与电源计划枚举切换并有测试，均接入 Quick 和电源面板。缺多显示器 `Screen` 列表及逐屏亮度、公开 `Cmd` 接口与投影模式 `duplicated` 直接切换。 |
| `platform/src/privacy.rs` | 部分 | [src/privacy.blood](src/privacy.blood) 实现摄像头、麦克风占用进程与屏幕共享状态读取 `InUse`、`shared` 和 `read`，7 个测试在 [src/privacy_tests.blood](src/privacy_tests.blood)。模块尚未被主界面或状态条调用，也缺上游后台 `watch` 回调。 |
| `platform/src/sqlite.rs` | 未接入 | `—`。Windows 自带 SQLite 只读封装 `Db` 缺失，[package.blood](package.blood) 未声明 sqlite 库链接。 |
| `platform/src/stats.rs` | 部分 | [src/stats.blood](src/stats.blood) 周期采样 CPU、内存、系统盘、电量、网络类型与主音量，[src/perf.blood](src/perf.blood) 在 CPU 小组件详情打开时额外采样上下行速率、GPU、显存和进程排行，界面见 [src/workspace_view.blood](src/workspace_view.blood)。缺多物理磁盘 `disks` 枚举、网卡 `adapters` 详情、进程结束规则与完整公开 `Stats` 字段模型。 |
| `platform/src/taskbar.rs` | 部分 | [src/shellbar.blood](src/shellbar.blood) 实现可选的 Explorer 主副任务栏隐藏与恢复、自动隐藏状态保存、互斥串行化、Explorer 重启再覆盖、显示桌面 `desktop` 和运行对话框 `run_dialog`，测试在 [src/shellbar_tests.blood](src/shellbar_tests.blood) 并接入主循环。没有上游 `open_start` 和公开的 `strip_rect`、`work_area`、`Strip` 接口，任务栏接管与开始菜单按钮行为不追求默认等价。 |
| `platform/src/tray.rs` | 部分 | [src/tray.blood](src/tray.blood) 用 UI Automation 查找可见通知区和溢出区图标身份与位置，支持左键或右键调用及同快照复用，测试在 [src/tray_tests.blood](src/tray_tests.blood) 并接入托盘面板。缺 `Shell_TrayWnd` 消息代理镜像、真实图标位图绘制（面板画通用字形）、`Badges`、`Progress`、气泡、拖拽和后台变更推送。 |
| `platform/src/util.rs` | 部分 | UTF-16 转换、COM 辅助、DPI 和进程路径散在 [src/abi.blood](src/abi.blood)、[src/window.blood](src/window.blood) 等文件，注册表读取与系统深色判断在 [src/startup.blood](src/startup.blood)，显示器枚举在 [src/displays.blood](src/displays.blood)。无统一公开 `util` 模块，缺成体系的 `data_dir`、`to_local`、`local_now` 与注册表通用公开函数。 |
| `platform/src/vpn.rs` | 部分 | [src/radios.blood](src/radios.blood) 通过 WinRT VPN 管理代理枚举已保存配置并调用 `ConnectProfileAsync` 或 `DisconnectProfileAsync` 连接断开，测试在 [src/radios_tests.blood](src/radios_tests.blood)，接入网络面板 VPN 列表。列表字段名为 `Network.vpns`、开关名为 `switch_vpn`，未按上游 `Vpn` 类型与 `list`、`switch` 函数名导出。 |
| `platform/src/wallpaper.rs` | 部分 | [src/wallpaper.blood](src/wallpaper.blood) 用 `IDesktopWallpaper` 实现当前壁纸路径 `wallpaper()` 与全显示器设置 `set_wallpaper()`，设置入口经 [src/dialogs.blood](src/dialogs.blood) 接到桌面壁纸图片选择器。`wallpaper()` 当前未被界面调用，缺 `Picture`、像素提取 `pixels`、切换监听 `watch` 和候选列表 `choices`，强调色也不从壁纸像素取色。 |
| `platform/src/web.rs` | 部分 | [src/web.blood](src/web.blood) 基于 WinHTTP 提供仅 HTTPS 且校验无凭据 URL 的 `get`、`get_up_to` 与字节上限 `fetch_bytes`，测试在 [src/web_tests.blood](src/web_tests.blood)，已服务天气、城镇、GitHub 与日历订阅请求。`fetch` 名称映射为 `fetch_bytes`，`missing` 辅助和自动更新请求栈未实现。 |
| `platform/src/wins.rs` | 部分 | [src/apps.blood](src/apps.blood) 过滤任务栏可见窗口、按应用分组、读图标并提供激活、最小化和关闭请求，窗口切换器在 [src/switcher.blood](src/switcher.blood)。缺 `Lister` 全量缓存、跨虚拟桌面枚举 `all_desktops`、窗口移动缩放或半屏下屏排列、置顶前后台管理、`menu_of` 和按进程结束等通用接口。 |

## shapes（3）

| 上游文件（相对 `crates/`） | 状态 | Blood 对应与剩余功能 |
|---|---|---|
| `shapes/src/color.rs` | 已移植 | [src/colors.blood](src/colors.blood) 与 [src/colors_tests.blood](src/colors_tests.blood) 覆盖 `Color` 全部构造转换函数以及 `accent`、`vivid`、`readable`、`Palette` 和 `Contrast`。 |
| `shapes/src/geom.rs` | 已移植 | [src/shapes.blood](src/shapes.blood) 与 [src/shapes_tests.blood](src/shapes_tests.blood) 覆盖 `Rect` 与 `rect` 的全部构造和方法，行为与上游测试一致。 |
| `shapes/src/lib.rs` | 已移植 | [src/shapes.blood](src/shapes.blood) 与 [src/colors.blood](src/colors.blood) 同属公开 `tidebar.shapes` 命名空间，对外导出 `Rect`、`rect`、`Color`、`Palette` 等模块词汇。 |

## shell（39）

| 上游文件（相对 `crates/`） | 状态 | Blood 对应与剩余功能 |
|---|---|---|
| `shell/build.rs` | 未接入 | `—`。[package.blood](package.blood) 与 [tools/build.ps1](tools/build.ps1) 未嵌入应用图标、Windows manifest 和版本资源元数据，GUI 子系统仅通过 `llvm-objcopy` 修改。 |
| `shell/src/acts.rs` | 部分 | 动作分派在 [src/main.blood](src/main.blood) 的点击与外设循环、[src/edit.blood](src/edit.blood) 提交、[src/controls.blood](src/controls.blood) 控制指令、[src/actions.blood](src/actions.blood) 文件通知 OCR 与运行指令以及 [src/dialogs.blood](src/dialogs.blood) 选择器回调中，覆盖任务栏、媒体、剪贴板、搜索、数据源、桌面、布局、系统与登录等操作。私有 `Act` 枚举拆由多个函数处理，不是上游公开 `At` 全集，缺网络密码连接、卸载、更新与 AI 等分支。 |
| `shell/src/app.rs` | 部分 | [src/main.blood](src/main.blood) 的 STA 消息循环驱动每秒计时与提醒、ShellHook 合并窗口刷新、45 ms 指针与悬停检查、65 ms 自动隐藏、多显示器活动场景切换、来源数据定时刷新及多工作线程结果合并，支持设置和计时持久化恢复与单实例转发。缺外部配置文件监听热重载、完整壁纸和隐私状态编排及上游服务装配结构。 |
| `shell/src/ask.rs` | 未接入 | `—`。向 Claude Code 或 Codex 询问额度的 `Who`、`Outcome`、`Audience`、`ask` 未接入。 |
| `shell/src/clips.rs` | 部分 | [src/main.blood](src/main.blood) 实现选中剪贴板项后恢复原前台窗口并以 `SendInput` 模拟 Ctrl+V 的粘回流程，等待修饰键松开且校验剪贴板序号未变，开关 `paste` 关闭或按 Ctrl+Enter 时仅复制。[src/clips.blood](src/clips.blood) 管理列表、详情、搜索和复制。缺上游 `Pasting`、`Taking`、`Flight` 类型、sweep 定期清理、截图卡片自动过期与来源追踪。 |
| `shell/src/drop.rs` | 未接入 | `—`。外部内容拖入任务栏的 `Load`、`Does`、`hint`、`accept` 与 `refuse` 未实现，窗口未注册 OLE 拖放目标。 |
| `shell/src/guard.rs` | 部分 | [src/shellbar.blood](src/shellbar.blood) 在任务栏接管前派生脱离主进程的同一可执行文件副本，以 `--guard <pid>` 打开精确进程句柄和会话检查，等待进程退出或异常终止后按恢复记录恢复 Explorer 任务栏，`--restore` 可手动强制恢复。对应崩溃恢复用户能力，但无上游 `PANIC` 常量与 `detach`、`give_back` 公开函数形态。 |
| `shell/src/icons.rs` | 部分 | [src/launcher.blood](src/launcher.blood) 提取 EXE、ShellItem 与打包应用图标，[src/start.blood](src/start.blood) 按当前可视区域和固定行分批后台加载并缓存于 `st.icons`，窗口图标在 [src/apps.blood](src/apps.blood)。缺上游按固定尺寸与前缀 key 区分的 `load` 缓存键体系，图标不会跨启动持久化缓存。 |
| `shell/src/input.rs` | 部分 | 输入处理在 [src/main.blood](src/main.blood)、[src/drag.blood](src/drag.blood)、[src/edit.blood](src/edit.blood)、[src/hover.blood](src/hover.blood) 与 [src/shortcuts.blood](src/shortcuts.blood)，覆盖左右键、右键菜单或收藏、窗口列表与关闭、拖拽换位、滑条捕获、滚轮切窗或调音量、精细滚轮、搜索和切换器键盘导航、可选全局快捷键与粘回。缺 `Grab`、`Touching` 公开抽象、多指触摸、外部拖放文件和完整 `ime` 输入事件流。 |
| `shell/src/install.rs` | 部分 | [src/startup.blood](src/startup.blood) 实现 Run 键开机登录启动的读取与设置、启动命令引号处理及系统深色主题读取并有测试，接入系统设置页和引导第 3 页的登录启动开关。任务管理器禁用项不能简单绕过，上游完整安装卸载、自修复 `install`、`uninstall`、`mend_autostart` 和 Claude 集成配置 `claude_setup` 仍缺失。 |
| `shell/src/jobs.rs` | 部分 | [src/main.blood](src/main.blood) 与 [src/jobs.blood](src/jobs.blood) 及控制、动作、数据源工作线程并行处理应用目录与可视区图标、GSMTC 媒体与多播放器选择、设备统计与亮度、性能详情、网络或电源或音频或桌面控制、文件搜索、Windows 通知、OCR 以及天气城镇 GitHub 与 ICS 数据。缺卸载描述、AI 会话与额度、在线歌曲搜索和壁纸候选后台任务。 |
| `shell/src/layout.rs` | 部分 | [src/bar.blood](src/bar.blood) 按偏好顺序排横向或竖向条带并处理溢出，`tidebar.layout` 提供四边坐标变换，[src/scene.blood](src/scene.blood) 锚定面板位置，[src/upright.blood](src/upright.blood) 画左右竖条内容。已支持四边与多显示器切换，仍缺公开 `strip`、`anchored`、`popover`、`above` 布局函数及完整动态岛宽规则。 |
| `shell/src/main.rs` | 部分 | [src/main.blood](src/main.blood) 支持 `--try` 试用模式、`--diagnostics`、`--light`、`--no-anim`、`--no-media`、19 种面板直达参数、`--version`、`--help`、`--quit` 与 `--restore`，普通启动默认非试用，首次无配置时进入引导，单实例由 [src/instance.blood](src/instance.blood) 转发面板参数。缺 `--render` 和 `--render layers` 参数。 |
| `shell/src/overlay.rs` | 部分 | [src/scene.blood](src/scene.blood) 为各显示器建立玻璃 tile 与弹出层场景、处理过渡动画与输入区域，[src/hide.blood](src/hide.blood) 处理边缘唤出、延迟收起和遮挡时隐藏，[src/scene.blood](src/scene.blood) 另设独立 `FLYOUT` 面板承载层。缺公开 `Overlay`、`Panel`、`Cargo` 类型、按内容自由增减的岛种集合和完整多屏独立面板并发模型。 |
| `shell/src/pick.rs` | 部分 | [src/picker.blood](src/picker.blood) 用 `IFileOpenDialog` 和 `IFileSaveDialog` 提供壁纸图片、ICS、LRC、JSON 导入导出五类文件对话框，并用 `ChooseColorW` 取色和 `DwmGetColorizationColor` 读系统强调色，测试在 [src/picker_tests.blood](src/picker_tests.blood) 并接入设置与播放器页面。上游 `program` 可执行程序专用选择和 `settings` 语义未单列公开函数。 |
| `shell/src/render.rs` | 未接入 | `—`。[src/main.blood](src/main.blood) 未接入 `--render` 与 `--render layers` 离屏场景绘制。`tools/reference.py` 和 `tools/test_reference.py` 只是外部参考对照夹具，不等于产品内建渲染命令。 |
| `shell/src/search.rs` | 部分 | [src/start.blood](src/start.blood) 与 [src/results.blood](src/results.blood) 组合计时识别、计算器、网页快捷词和 URL、应用模糊与容错排序、备用键盘布局、可选文件索引结果、习惯排序和详情面板启动，支持 6 个自有收藏及首字母跳转。缺上游 `tool` 系统命令工具、`place` 位置结果、`with_app` 上下文以及 `pins_changed` 任务栏固定同步模型。 |
| `shell/src/start.rs` | 未接入 | `—`。系统开始菜单被抢按或管理员前台导致钩子失效时的补偿状态 `Theirs` 未接入。快捷键钩子只在用户开启且非试用时装载，其余时候 Tidebar Start 与系统开始菜单并存。 |
| `shell/src/state.rs` | 部分 | [src/model.blood](src/model.blood) 的私有 `State` 与 `Panel` 覆盖主页、Quick、天气、贡献、托盘、网络、蓝牙、播放器、桌面、键盘布局、电源、音频、工具、Start、切换器、悬停预览、剪贴板、窗口列表、设置、引导和菜单等大量面板与数据。`State` 非公开导出，缺上游 `What`、`Quick`、`Menu`、`Page`、`Slide`、`Session`、`Change`、`Claude`、`Toast`、`Update` 等完整类型体系。 |
| `shell/src/surface.rs` | 部分 | [src/scene.blood](src/scene.blood) 做脏表面重绘、离屏页交换和输入区域 HRGN 合并，[src/pictures.blood](src/pictures.blood) 管应用图标层，[src/model.blood](src/model.blood) 提供命中目标表。缺公开 `Cx`、`Place`、`DragIcon`、`Pull`、`Poke`、`Page` 抽象、拖拽图标飞行轨迹、指针波纹与自绘 IME 组合串光标。 |
| `shell/src/take.rs` | 未接入 | `—`。从剪贴板暂存区向外拖出内容的 OLE 拖放源线程模型 `Load`、`OURS`、`start` 缺失。 |
| `shell/src/ui.rs` | 部分 | [src/model.blood](src/model.blood) 的 `Ui` 提供 `spot`、`button`、`key` 与本地 `Spot` 命中记录，由合成层绘制卡片、按钮和字形。缺上游公开 `Role` 语义角色、`Sprite`、`Badge`、`Drawn`、`Out`、`Ctx` 声明式体系及无障碍状态映射。 |
| `shell/src/uia.rs` | 未接入 | `—`。Tidebar 自身控件未实现 UI Automation 服务端提供程序，`Ask`、`decode`、`publish`、`announce`、`focused` 缺失。托盘模块对系统托盘按钮做的是 UIA 客户端查询，不能替代自绘界面的屏幕阅读器支持。 |
| `shell/src/update.rs` | 未接入 | `—`。版本检查 `Answer`、下载校验 `fetch`、并排试运行 `clean_beside` 和交接 `hand_over` 缺失。 |
| `shell/src/views/bar.rs` | 部分 | [src/bar.blood](src/bar.blood)、[src/upright.blood](src/upright.blood) 与 [src/pictures.blood](src/pictures.blood) 绘制 3 个可开关仪表（含 CPU 曲线）、天气胶囊、网络音量电池状态、日期时钟、问候计时媒体胶囊、分组应用图标与多窗标记、显示桌面按钮，支持四边位置、顶底或左右方向、拖拽排序、悬停放大、悬停缩略图预览、右键窗口组和滚轮调音量。缺固定未运行任务栏应用、内嵌系统托盘图标、可配置其他岛种与像素级基准等价。 |
| `shell/src/views/clips.rs` | 部分 | [src/clips.blood](src/clips.blood) 提供独立搜索和详情视图，展示文本、文件与 DIB 图片预览，支持方向键选择、回车复制或粘回原窗口、Ctrl+Enter 只复制、Ctrl+P 置顶、Ctrl+Delete 删除、图片 OCR 按钮和文本链接二维码，测试在 [src/clips_tests.blood](src/clips_tests.blood)。启用剪贴板与快捷键后 Win+V 可打开该面板。缺外部拖出、截图卡片流和上游像素布局等价。 |
| `shell/src/views/home.rs` | 部分 | [src/home.blood](src/home.blood) 与 [src/notices.blood](src/notices.blood) 有周月历、自建待办与日程增删勾选、中英自然语言快速添加、ICS 导入日程与会议链接、计时条与持久化恢复、计时结束与日程提前 5 分钟提醒（12 秒胶囊提示、5 分钟稍后提醒和专注计时抑制非计时提醒）、剪贴板页、合并本地提醒和可选 Windows 通知的提醒页，以及带封面、seek、音量和本地 LRC 歌词字幕的媒体卡。缺上游完整多栏布局等价、在线歌词、截图或屏幕时间卡片及通知动作按钮交互。 |
| `shell/src/views/marks.rs` | 未接入 | `—`。AI 服务商标识矢量点阵 `known` 与 `draw` 缺失。 |
| `shell/src/views/menu.rs` | 部分 | [src/panels.blood](src/panels.blood) 的菜单含主页、设置、退出 3 行。右键应用图标打开该组窗口列表并可激活或关闭单个窗口，右键 Start 应用切换自有收藏。缺 `question`、`program`、`ending` 上下文文案以及固定到任务栏、跳转列表和关闭全部窗口等完整右键菜单项。 |
| `shell/src/views/mod.rs` | 部分 | [src/panels.blood](src/panels.blood) 分发主页、Quick、仪表、Start、更多窗口、窗口组、设置、菜单、天气、贡献、音频、电源、托盘、网络、蓝牙、播放器、虚拟桌面、键盘布局、工具和引导等面板。缺上游 `title`、`topics`、`Key`、`Change`、`change`、`key` 焦点变更机制，也没有独立的更新、角落通知卡片等专用分发类型。 |
| `shell/src/views/note.rs` | 未接入 | `—`。屏幕角落独立通知卡片窗口的 `whole`、`extra`、`face` 视图未实现。本地提醒和 Windows 通知只显示在主页列表和胶囊短暂文字中。 |
| `shell/src/views/quick.rs` | 部分 | [src/panels.blood](src/panels.blood) 的 Quick 画 4 个详情入口块、主音量和主屏亮度滑条及 8 个按钮，底部另有天气、贡献、虚拟桌面、键盘布局、托盘和运行入口。[src/controls.blood](src/controls.blood) 与 [src/radio_view.blood](src/radio_view.blood) 提供网络、蓝牙、混音器、电源、桌面和键盘布局详情。Quick 的通知按钮仍只开系统通知设置，专注按钮只起 25 分钟计时，夜间模式、投屏和辅助功能仍跳系统设置页。 |
| `shell/src/views/settings.rs` | 部分 | [src/settings.blood](src/settings.blood) 有外观、任务栏、主页、布局、系统、数据源、搜索、关于 8 页，支持主题（含跟随系统）、预设色与取色器、系统强调色、不透明度、动效与速度、壁纸选择、顶或四边位置、自动隐藏、多显示器、悬浮、显示桌面、仪表、媒体、剪贴板与粘回、Windows 通知、系统任务栏接管、快捷键、登录启动、来源地址、文件搜索与习惯学习、设置导入导出和重开引导，经 [src/prefs.blood](src/prefs.blood) 持久化。仍非 TOML `Config` 全项等价，缺完整岛种工具配置、快捷键改键和一键重置全部上游项。 |
| `shell/src/views/start.rs` | 部分 | [src/start.blood](src/start.blood) 与 [src/results.blood](src/results.blood) 有搜索框、6 列网格与滚动、最多 6 个收藏行、首字母跳转网格、计算器或计时答案、网页与文件混合结果列表和右侧详情预览、右键固定收藏及方向键回车启动。缺 Windows 固定磁贴与开始菜单文件夹展开 `folder`、`folder_body`、`paint_tile`、拖拽磁贴重排和卸载入口。 |
| `shell/src/views/switcher.rs` | 部分 | [src/switcher.blood](src/switcher.blood) 有实时 DWM 缩略图网格、标题筛选、方向键、Tab、数字键、回车切换、悬停选中与单窗关闭按钮，测试在 [src/switcher_tests.blood](src/switcher_tests.blood)。开启系统快捷键选项后，Alt+Tab 与 Alt+Shift+Tab 会被全局钩子替换为打开该面板并在 Alt 松开时激活。缺跨虚拟桌面全量窗口保证及上游像素尺寸完全等价。 |
| `shell/src/views/update.rs` | 未接入 | `—`。新版本更新说明与更新按钮视图 `size`、`draw`、`body` 未实现。 |
| `shell/src/views/welcome.rs` | 部分 | [src/welcome.blood](src/welcome.blood) 实现三步引导，含功能简介、浅色深色或跟随系统主题与四边位置选择，以及非试用下的任务栏替代、系统快捷键和登录启动开关，首次无 `settings.json` 时自动打开并可在关于页重开。界面为 `tidebar.main` 私有绘制函数，交互文案和布局与上游 `draw` 并非逐项相同。 |
| `shell/src/views/widgets.rs` | 部分 | [src/panels.blood](src/panels.blood) 的 `widget` 提供 344×186 的内存环和磁盘环面板，以及 404×548 的 CPU 曲线加性能详情面板（显示 GPU 负载与显存、上下行网速和进程 CPU 内存排行，见 [src/workspace_view.blood](src/workspace_view.blood)）。另有独立的天气和贡献面板，但不属于上游统一 `widgets` 组件分发。缺 `PREVIEW`、窗口预览 `window_name`、AI 用量和通用小组件目录全项等价。 |
| `shell/src/win.rs` | 部分 | [src/window.blood](src/window.blood) 建立分层合成窗口与输入窗口配对并转发鼠标、关闭、显示、DPI 与 `WM_SETTINGCHANGE` 消息，[src/wheel.blood](src/wheel.blood) 读取 `SPI_GETWHEELSCROLLLINES` 处理精细滚动，[src/edit.blood](src/edit.blood) 用系统 `EDIT` 窗口承接文本与 IME。缺上游 `Button`、`Touch`、`Ime` 事件枚举、原始输入 `WM_INPUT`、组合串自绘消息和多指触摸。 |

## 许可证与归属

Smooth 原仓库由 `fursonek` 及贡献者维护。上游提交和仓库地址记录在 [UPSTREAM](UPSTREAM)。Smooth 的 MIT 许可部分见 [LICENSE-Smooth-MIT](LICENSE-Smooth-MIT)，Tidebar 整体按 GPL-3.0-only 分发，见 [LICENSE](LICENSE) 与 [NOTICE.md](NOTICE.md)。Blood 源文件保留对应 SPDX 标识和 Smooth 来源注释。上游 `film` crate 不在本矩阵的 139 文件核对范围内。
