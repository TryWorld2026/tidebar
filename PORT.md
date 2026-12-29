# Tidebar 0.2.0 · Smooth 的 Blood 移植

## 运行与构建

在 Windows 11 x64 上双击 `dist\Tidebar.exe`。首次运行在主屏工作区底部显示六个浮岛，与 Windows 任务栏共存。

- 单击问候语或时钟进入主页，单击网络、音量或电池区域打开快捷控制。右键问候语打开主页、设置和退出菜单。
- 单击四点图标打开应用搜索。可以输入 `37*16+3` 或 `计时10分钟`，右键应用可固定。右键四点图标可按标题筛选窗口，用方向键或 Tab 选择，回车切换。
- 按住浮岛拖动可换位。设置、收藏、计时和日程保存在 `%LOCALAPPDATA%\Tidebar-Blood`，可用 `TIDEBAR_HOME` 指定独立目录。剪贴板历史默认关闭，开启后最多保留 30 条文本，关闭或退出时清空。
- 再次启动打开现有实例的设置页。指定 `--home`、`--quick`、`--start`、`--switcher`、`--clips` 或 `--settings` 直接打开对应面板，`--quit` 通知实例退出。

使用 Blood 0.0.26 和 LLVM 的 `llvm-objcopy` 构建。实机检查需要 Python、Tk、Pillow 和空闲的交互桌面。运行前先退出当前 Tidebar 与 Smooth。

```powershell
.\tools\build.ps1
blood check
blood test
blood test --engine native
python tools/smoke.py --exe dist/Tidebar.exe --out outputs/smoke
python tools/bench.py --smooth ..\smooth\target\release\smooth.exe --rounds 3 --out outputs/bench.json
```

性能对照需要 `UPSTREAM` 指定修订的 Smooth Release 程序，按实际路径调整 `--smooth`。两者交替以 `--try` 和临时数据目录运行。`ready_ms` 从开始创建进程计至输入窗口可见、区域非空且能响应消息。预热 6.25 秒后测量 10 秒，`core_pct` 为单核占比，`end_ws_mib` 为采样结束时进程工作集。两者的后台功能覆盖范围不同。

## 迁移矩阵

核对 `fursonek/smooth` `1f8b2cc07c88b0a524974bae6487ce537c1d9786`（`UPSTREAM`）`crates/` 下非 `film` 的 139 个 `.rs` 文件，对照集成 Blood 仓库的 `src/*.blood`、`package.blood` 与 `tools/`。链接指向集成仓库根目录相对路径，`—` 表示无对应实现。状态分**已移植**（公开 API 与行为覆盖且有 Blood 测试）、**部分**（已有对应实现或接入，仍有 API/行为/系统/渲染缺口）与**未接入**（无对应用户功能）。

| 状态汇总 | 已移植 | 部分 | 未接入 | 合计 |
|---|---:|---:|---:|---:|
| 文件数 | 6 | 53 | 80 | 139 |

## 与上游的主要差异

- **系统任务栏替代** 尚未隐藏 Explorer 任务栏或接管系统托盘、系统开始菜单与 Alt+Tab，缺左右竖排、多显示器与 `--render` 离屏像素基准。
- **Start 与搜索** 支持应用搜索、计算器和最多 6 个收藏应用，仍缺 Windows 固定磁贴与文件夹、字母索引、文件搜索、网页快捷键、习惯学习与卸载入口，任务栏也不显示固定但未运行的应用。
- **快捷控制与设置** 直接读写系统主音量、静音与受支持的主屏亮度。主题、动效、顶底位置、仪表开关与媒体/剪贴板偏好可持久化。Wi-Fi、蓝牙、夜间模式、热点、VPN、电源计划、系统勿扰与投影仍主要跳转系统设置页。
- **主页与媒体** 已有待办日程、中英自然语言事件解析、计时持久化恢复、本地计时/日程提醒、可选内存剪贴板文本历史与封面/seek，仍缺 ICS、天气、歌词、多播放器切换、截图卡片、粘回目标窗口与 Windows toast 通知监听。
- **输入与平台服务** 缺全局键盘钩子、Win+V/Alt+Tab 快捷键替换、UIA 无障碍树、触摸手势、OCR/QR/取色与外部拖放，也无 AI 用量、自启/自动更新/守护恢复、16 语言切换与壁纸取色。

## compose（8）

| 上游文件（相对 `crates/`） | 状态 | Blood 对应与剩余功能 |
|---|---|---|
| `compose/src/effect.rs` | 未接入 | `—`；`CompositionEffectFactory` 效果节点图与 `Value`/`Effect` 属性声明缺失。 |
| `compose/src/gfx.rs` | 部分 | [src/compose.blood](src/compose.blood) 建 D3D11/D2D/DWrite/Compositor 设备与桌面 target，[src/painter.blood](src/painter.blood) 管 `Layer` 表面；`Gfx` 为 `priv`，缺公开 `Gfx`/`Layer` API 与完整图层/共享表面语义。 |
| `compose/src/glass.rs` | 部分 | [src/glass.blood](src/glass.blood)（模糊 backdrop、渐变 tint、圆角 rim、`Glass.move_to` 弹簧）与 [src/shadow.blood](src/shadow.blood)；缺 `Backdrop`/`GlassStyle`/`Shape` 公开样式体系、`ui_color`/`single`/`span`/`fade`/`fade_late`/`zoom` 等完整 API。 |
| `compose/src/lib.rs` | 部分 | 功能拆在 `tidebar.main` 私有文件 `compose.blood`/`glass.blood`/`painter.blood`；无 `compose` 库导出，`effect`/`parts`/`play` 模块缺失，DWM 缩略图绑定见 `switcher.blood`。 |
| `compose/src/painter.rs` | 部分 | [src/painter.blood](src/painter.blood) `Canvas` 有 `fill`/`dot`/`line`/`ring`/`text`/`glyph`/`icon`；缺 `Painter`/`Bitmap`/`TextStyle`/`Align`/`Shared` 公开类型与通用位图/富文本/裁剪绘制 API。 |
| `compose/src/parts.rs` | 未接入 | `—`；`Wave`/`Marquee`/`Verse`/`Caret`/`Lens`/`Frame`/`glide`/`push`/`soft_edges` 均未实现（波形、跑马灯、歌词行、光标、透镜动效缺）。 |
| `compose/src/play.rs` | 部分 | [src/pictures.blood](src/pictures.blood) 有图标悬停放大弹簧、[src/scene.blood](src/scene.blood) 有面板内容淡入缩放；`Away`/`Carrier`/`Touch` 与 `hop`/`dip`/`fly`/`bloom` 指针波浪、让位/飞入、点击光晕未接入。 |
| `compose/src/thumbs.rs` | 部分 | [src/switcher.blood](src/switcher.blood) 用 DWM 注册实时缩略图，按源窗口比例居中缩放，退出、过滤或来源变化后释放。缺任务栏悬停预览。 |

## core（49）

| 上游文件（相对 `crates/`） | 状态 | Blood 对应与剩余功能 |
|---|---|---|
| `core/build.rs` | 未接入 | `—`；`lang/*.txt` 16 语言 deflate 压缩打包及 `@meta` 语言探测头生成缺失。 |
| `core/src/agents.rs` | 未接入 | `—`；T3 Code/OpenCode/Copilot 会话解析与 `Agent`/`Phase`/`Wsl` 状态摘要缺失。 |
| `core/src/applist.rs` | 部分 | [src/start.blood](src/start.blood) 仅按名称排序后画 6 列网格；缺 `rows` 首字母分组、`letters` 字母索引、`homes` 文件夹归属及分组导航。 |
| `core/src/banner.rs` | 未接入 | `—`；重复 Windows 横幅收纳与自动恢复 `Banner` 缺失。 |
| `core/src/bluetooth.rs` | 未接入 | `—`；蓝牙设备枚举/种类/电量环 `devices`/`rings`/`kind` 缺失（Quick 蓝牙卡只跳系统设置）。 |
| `core/src/bubble.rs` | 未接入 | `—`；音量变化气泡与亮度提示抑制/恢复 `Bubble`/`brightness` 缺失。 |
| `core/src/calc.rs` | 已移植 | [src/calc.blood](src/calc.blood) + [src/calc_tests.blood](src/calc_tests.blood) 移植 `eval`/`show` 及上游测试；已接入 [src/start.blood](src/start.blood) 搜索即时显示结果，回车或点击 `.Answer` 复制结果到剪贴板（UI 调用固定 `comma`/`points` 为 `false`）。 |
| `core/src/codes.rs` | 未接入 | `—`；通知文本一次性验证码本地提取 `find` 缺失（无通知源可提取）。 |
| `core/src/config.rs` | 部分 | [src/layout.blood](src/layout.blood) 有 `Edge`；[src/prefs.blood](src/prefs.blood)（含测试）持久化 `settings.json` 子集（深浅色、动效/速度、强调色、不透明度、媒体、剪贴板开关、顶/底、悬停放大、仪表位掩码、岛屿顺序、`KeptTimer`），损坏文件备份 `.bad` 并回退默认；[src/settings.blood](src/settings.blood) 提供设置页。仍缺 TOML `Config`/`Island`/`Tool`/`Bar`/`Profile` 完整模型、其余设置字段与外部修改热加载。 |
| `core/src/copilot.rs` | 未接入 | `—`；GitHub Copilot 事件流会话状态 `Session`/`about` 解析缺失。 |
| `core/src/counters.rs` | 未接入 | `—`；Windows 原始性能计数器 `PerfQueryCounterData` 解析 `read` 缺失。 |
| `core/src/date.rs` | 部分 | [src/date.blood](src/date.blood) 21 个函数与测试齐全；但 `clock`/`clock_seconds` 的 12 小时制固定英文 `AM/PM`，未接 `i18n::half_day` 当前语言。 |
| `core/src/downloads.rs` | 未接入 | `—`；浏览器临时文件改名完成判定 `starts_something`/`complete` 缺失。 |
| `core/src/edit.rs` | 部分 | [src/edit.blood](src/edit.blood) 通过 Win32 `EDIT` 支持输入法、Ctrl+C/V 和选区读取，[src/home.blood](src/home.blood) 绘制选区与插入点。缺纯逻辑 `TextBox`、`Move` 和组合串 `Preedit`。 |
| `core/src/feeds.rs` | 未接入 | `—`；天气 `weather`/`sky`/`air`、城镇 `towns`、日历/GitHub/Steam 网络与本地解析全缺。 |
| `core/src/finger.rs` | 未接入 | `—`；触摸抖动阈值与滚动/拖拽消歧 `Finger`/`Step`/`Lift` 缺失。 |
| `core/src/flow.rs` | 未接入 | `—`；网卡字节计数速率 `Flow` 缺失（只显示有线/Wi-Fi 连接状态图标）。 |
| `core/src/gpu.rs` | 未接入 | `—`；GPU 引擎负载、显存与按进程占用 `Engines`/`memory_of`/`Past` 缺失。 |
| `core/src/habits.rs` | 未接入 | `—`；搜索习惯学习 `Habits`（同输入优先常用结果）未实现/持久化。 |
| `core/src/hush.rs` | 未接入 | `—`；系统勿扰开关与原状态记忆 `Hush`/`out` 缺失；Quick“专注”起 25 分钟计时，`quiets_alerts` 仅抑制本地非计时提醒，不改系统勿扰。 |
| `core/src/i18n.rs` | 部分 | `quickadd.blood` 内嵌多语言时长/计时词表，`eventparse.blood` 内嵌中英文日期时间词表，其余 UI 文案硬编码中文、`AM/PM` 固定英文；缺 `Words`/`Locale`/`locales`/`detect`/`set_language`/`resolve`/`without_accents`/`decimal_comma` 与语言包运行时。 |
| `core/src/ics.rs` | 未接入 | `—`；iCalendar 解析 `Event`/`read_file`/`events`/`whole`/`meeting`、重复事件与订阅日历全缺（只显示自建事件）。 |
| `core/src/jumps.rs` | 未接入 | `—`；任务栏按钮右键跳转列表（最近文件/任务 `Group`/`fit`）逻辑缺失。 |
| `core/src/keyboard.rs` | 未接入 | `—`；键盘布局名/双写符号/下一语言 `Layout`/`label`/`sign`/`next` 缺失。 |
| `core/src/layout.rs` | 部分 | [src/layout.blood](src/layout.blood) 纯函数及测试已移植（泛型 `K` 收窄为 `i32`）；`drop_index` 已接入 [src/drag.blood](src/drag.blood) 岛屿拖拽换位，[src/prefs.blood](src/prefs.blood) 支持顶部/底部切换；左右竖排四边 `Edge` 布局与 `above_keyboard` 仍未接交互。 |
| `core/src/lib.rs` | 部分 | 无统一 `core` 模块或 `APP` 常量；已拆成 `tidebar.date`/`layout`/`quickadd`/`agenda`/`calc`/`prefs`/`favorites`/`stash`/`eventparse`/`timer` 等独立命名空间，大量 core 模块仍缺。 |
| `core/src/looks.rs` | 未接入 | `—`；对不主动推送变化的来源做轮询的 `Looks`/`Asks` 调度缺失。 |
| `core/src/lyrics.rs` | 未接入 | `—`；歌词解析/定位与按歌曲匹配文件 `parse`/`line_at`/`songs`/`pick` 全缺。 |
| `core/src/night.rs` | 未接入 | `—`；夜间模式注册表记录识别与状态判定 `on`/`switched` 缺失。 |
| `core/src/qr.rs` | 未接入 | `—`；ISO/IEC 18004 QR 编码 `Code`/`code`（版本 1–20、字节模式、纠错 L）缺失。 |
| `core/src/quickadd.rs` | 部分 | [src/quickadd.blood](src/quickadd.blood) 有 `duration`/`timer`/`narrow`/`length`（测试齐）；[src/eventparse.blood](src/eventparse.blood)（含测试）以 `Event` 移植 `Entry` 与 `parse` 的中英子集（相对日/星期/上下晚时间+标题），已接入 [src/edit.blood](src/edit.blood) 待办/日程提交；仍缺 `Sum`/`sum`、其余语言词表与全语言 `i18n` 驱动，时长解析词表仍为多语言并集。 |
| `core/src/release.rs` | 未接入 | `—`；GitHub 新版本检查 `Version`/`Release`/`read` 与本地发布记忆 `Memory`/`News` 缺失。 |
| `core/src/removal.rs` | 未接入 | `—`；卸载注册表与 MSI 匹配 `title`/`split`/`msi`/`Remove` 及卸载流程缺失。 |
| `core/src/search.rs` | 部分 | [src/launcher.blood](src/launcher.blood) 仅移植 `fold`/容错 `score`/`program_score` 内部子集并以应用 `search` 暴露；缺 `other_layout`、`score_exact`、`mentions`、`shortcut`、`encode`/`as_url` 公开 API 与非应用结果类型。 |
| `core/src/secrets.rs` | 未接入 | `—`；文本内密钥/token/私钥识别 `looks_secret` 缺失（`stash.blood` 仅按剪贴板格式标记排除密码管理器与禁用历史项，不做内容密钥识别）。 |
| `core/src/start.rs` | 部分 | [src/start.blood](src/start.blood) 有全量应用 6 列网格及最多 6 个自有收藏行（`favorites.blood` 持久化）；缺上游 `StartPins`/`Pin`/`Folder`/`Zone`/`Target` 模型、稳定文件夹 ID、Windows 固定磁贴读取、文件夹展开与拖拽固定/导出 `exported`。 |
| `core/src/stash.rs` | 部分 | [src/stash.blood](src/stash.blood)（含测试）实现纯文本内存 `Shelf`/`Item`（上限 30 条、单条 64 KiB、去重置顶、`pin`/`remove`/`insert`），默认关闭、退出即清空、不落盘；缺 `StashKind` 文件/图片/验证码项、`StashItem` 完整字段、`Sort`/`Picture`/`ShotOffers` 与持久化索引。 |
| `core/src/stats.rs` | 部分 | [src/stats.blood](src/stats.blood) 只有整机占用；缺按进程统计 `Process`/`entries`/`top`/`may_end`、辅助进程归属与结束进程规则。 |
| `core/src/store.rs` | 部分 | [src/agenda.blood](src/agenda.blood) 与 [src/prefs.blood](src/prefs.blood) 负责 JSON 原子读写与 `.bad` 回退，`KeptTimer` 已随 `Prefs.timer` 写入 `settings.json` 并在 `main.blood` 启动恢复；`Todo.day` 仍不保存，日程落盘为 `tidebar.agenda` v1 而非上游原格式与独立文件布局，缺后台 `Writer`/`finish_writing`、`ScreenTime`、`claude_files`/`forget` 等。 |
| `core/src/tasks.rs` | 部分 | [src/apps.blood](src/apps.blood)（含测试）按 AUMID/exe 分组、按稳定 `key` 保留组顺序与 Z-order 成员列表，`next_window` 已接入 `main.blood` `.App` 点击（活动单窗最小化，活动多窗循环切换，非活动激活最前窗），右键应用图标打开 `.Group` 窗口列表（`panels.blood` `running`）；仍缺任务栏固定未运行应用（`pinned`/`pins`/`hidden`/`Aside`）及 `switch_menu`/`recent`/`by_use`/`mend`/`put` 等纯函数规则（Start 的 6 个收藏独立于任务栏 pins）。 |
| `core/src/toast.rs` | 未接入 | `—`；通知 XML 解析 `lines`/`Face`/`asks`、按钮点击/会话/分组/角标 `badge` 全缺；Home 第 3 个 tab 现显示 [src/notices.blood](src/notices.blood) 本地计时与日程提醒，并非 Windows toast 通知。 |
| `core/src/tray_menu.rs` | 未接入 | `—`；托盘图标菜单焦点/前台归属状态机 `MenuFocus`/`Action` 缺失（系统托盘未接管）。 |
| `core/src/usage.rs` | 未接入 | `—`；Claude/Codex 本地额度窗口与回合解析 `Window`/`Plan`/`Turn`/`merge` 等全缺。 |
| `core/src/usage/asked.rs` | 未接入 | `—`；主动查询 Claude/Codex 配额报告 `Report`/`claude_report`/`codex_report` 缺失。 |
| `core/src/usage/money.rs` | 未接入 | `—`；费用金额类型 `Money` 与格式化缺失。 |
| `core/src/usage/orca.rs` | 未接入 | `—`；Orca 账户额度序列（`host\|provider\|account\|window` 点集）读取解析缺失。 |
| `core/src/usage/saved.rs` | 未接入 | `—`；脚本保存的服务配额原始响应读取/落盘接入缺失。 |
| `core/src/wheel.rs` | 已移植 | [src/wheel.blood](src/wheel.blood) 移植 `Steps` 整格、精细滚动阈值、惯性抑制与反向重置，接入日历与窗口切换器。列表按 Windows 设置换算距离并累计余量。覆盖见 [src/wheel_tests.blood](src/wheel_tests.blood)。 |
| `core/tests/garbage.rs` | 未接入 | `—`；跨全部解析器的损坏输入防 panic/限时鲁棒性测试语料未移植（现有 Blood 测试只覆盖各自正常与部分边界用例）。 |

## motion（1）

| 上游文件（相对 `crates/`） | 状态 | Blood 对应与剩余功能 |
|---|---|---|
| `motion/src/lib.rs` | 已移植 | [src/motion.blood](src/motion.blood) + [src/motion_tests.blood](src/motion_tests.blood)：`Spring`/`sample`/`Animated`/`Style`/`Speed`/`Motion` 全部 31 个公开函数覆盖（`Duration`/`Instant` 按约定映射为秒 `f32` 与调用方传入时间戳）。 |

## platform（39）

| 上游文件（相对 `crates/`） | 状态 | Blood 对应与剩余功能 |
|---|---|---|
| `platform/examples/probe.rs` | 未接入 | `—`；无 `wins`/`apps` 等模块探测示例程序（仅 `--diagnostics` 打印窗口尺寸/DPI）。 |
| `platform/src/agents.rs` | 未接入 | `—`；T3 Code 本地数据库线程与额度读取 `root`/`read`/`link`/`limits` 缺失。 |
| `platform/src/apps.rs` | 部分 | [src/launcher.blood](src/launcher.blood) 应用目录/图标/启动与 [src/apps.blood](src/apps.blood) 窗口图标；缺开始菜单文件夹层级保留、任务栏固定项、`uninstall`、`steam` 游戏、`preview` 与 `sender_name`/`listener` 通知来源解析。 |
| `platform/src/ask.rs` | 未接入 | `—`；隐藏窗口启动子进程逐行对话并清理整个进程树 `Next`/`talk` 缺失。 |
| `platform/src/audio.rs` | 部分 | [src/stats.blood](src/stats.blood) 仅默认主音量/静音读写；缺输出设备切换 `Device`、每应用音量 `Session`、音乐频谱 `BANDS`/`listen` 与后台 `Cmd` 音频线程。 |
| `platform/src/badges.rs` | 未接入 | `—`；Store/UWP 应用通知数字角标 `Numbers`/`start` 监听缺失。 |
| `platform/src/clipboard.rs` | 部分 | [src/stash.blood](src/stash.blood) 在用户启用后通过 `AddClipboardFormatListener` 监听文本，按序号去重，排除自身与私密格式。占用时每隔 50 ms 重试，最多 20 次。订阅失败时每秒检查序号。缺图片、文件、`write_secret`、`dropped` 和来源应用。 |
| `platform/src/copilot.rs` | 未接入 | `—`；Copilot 会话目录扫描与文件增量读取 `root`/`stamp`/`read` 缺失。 |
| `platform/src/counters.rs` | 未接入 | `—`；绕过重型中间库直读性能计数器 `Counters` 封装缺失。 |
| `platform/src/desks.rs` | 未接入 | `—`；虚拟桌面枚举/监视 `Desks`/`Watch` 与切换/新建/关闭/任务视图 `go`/`add`/`close`/`task_view` 缺失。 |
| `platform/src/downloads.rs` | 未接入 | `—`；下载目录监视 `Download`/`watch`/`stop` 未接入。 |
| `platform/src/files.rs` | 未接入 | `—`；基于系统现有索引的文件搜索 `search`/`Hit`/`Watch`/`elsewhere` 未接入。 |
| `platform/src/files/everything.rs` | 未接入 | `—`；Everything 1.4.1+ IPC 文件检索 `search` 未接入。 |
| `platform/src/gpu.rs` | 未接入 | `—`；显卡列表与 GPU 计数器采样 `Gpu`/`Cards` 缺失。 |
| `platform/src/headset.rs` | 未接入 | `—`；蓝牙音频设备连接/断开驱动私有调用 `ends`/`ask` 缺失。 |
| `platform/src/hotspot.rs` | 未接入 | `—`；移动热点状态与开关 `get`/`switch` 缺失。 |
| `platform/src/image.rs` | 部分 | [src/painter.blood](src/painter.blood) 能绘制 HICON，[src/media.blood](src/media.blood) 可将封面流解码为 HICON；缺通用 `Pixels` 位图类型、`load`/`save_png`、`for_dark`/`for_light`/`round_off`/`trim` 公共图像 API。 |
| `platform/src/indicator.rs` | 未接入 | `—`；接管与恢复 Windows 亮度提示浮窗 `restore`/`wake`/`replace` 缺失。 |
| `platform/src/jumps.rs` | 未接入 | `—`；读取 shell 跳转列表数据 `read` 缺失。 |
| `platform/src/keyboard.rs` | 未接入 | `—`；当前窗口输入语言读取/切换与监听 `Now`/`ids`/`Ask`/`start` 缺失。 |
| `platform/src/keys.rs` | 未接入 | `—`；全局低级键盘钩子与 Win 键/Alt+Tab/Win+V/音量/锁屏等系统快捷键替换 `Key` 完全未接（无 `SetWindowsHookEx`）。 |
| `platform/src/lib.rs` | 未接入 | `—`；无平台库命名空间与 `Post<T>` 回调类型；后台通信用 `jobs.blood` 私有 `Channel` 代替，现有 5 类 Job（`Sample`/`Brightness`/`Control`/`Seek`/`Forget`）仅服务内部线程。 |
| `platform/src/media.rs` | 部分 | [src/media.blood](src/media.blood)（含测试）+ [src/jobs.blood](src/jobs.blood) 支持当前曲目标题/歌手/播放态/进度、传输键、`seek`（`TryChangePlaybackPositionAsync`）与 `cover`（WIC 转 HICON），UI 已显示封面与 seek 滑条；`Track` 仍缺 `app`/`cover`/`can_next`/`can_prev`/`can_seek`/`source`/`sources` 字段（封面单独返回 HICON），无多播放器列表/切换、`Player`/`Button` 公共类型与 `quiet` 策略。 |
| `platform/src/net.rs` | 部分 | [src/stats.blood](src/stats.blood) 仅本地 `GetIfTable2` 判断有线/Wi-Fi；缺 Wi-Fi 列表/密码连接 `Wifi`/`Asked`、网络/飞行模式开关 `Net`/`Cmd`、蓝牙与后台 `Watch`。 |
| `platform/src/night.rs` | 未接入 | `—`；写夜间模式注册表记录并即时生效 `get`/`switch` 缺失（仅打开系统设置）。 |
| `platform/src/notify.rs` | 未接入 | `—`；WinRT 通知监听 `Note`/`Event`/`Cmd`、按钮回调 `clicked` 与后台会话 `start` 全缺。 |
| `platform/src/ocr.rs` | 未接入 | `—`；Windows 本地 OCR `ready`/`read` 完全缺失。 |
| `platform/src/opencode.rs` | 未接入 | `—`；OpenCode 本地数据库只读查询 `database`/`stamp`/`read`/`link` 缺失。 |
| `platform/src/power.rs` | 部分 | [src/stats.blood](src/stats.blood) 读电量与充电标志；[src/brightness.blood](src/brightness.blood)（含测试）支持主屏亮度读取与设置（内置面板 IOCTL、HDR SDR 白点亮度、外接 DDC/CI），经 `jobs.blood` 后台执行并接入 Quick 亮度滑条；缺多屏 `Screen` 列表/`Cmd` 通道接口、电源模式/计划 `mode`/`plans`/`schemes` 切换与投影 `duplicated`。 |
| `platform/src/privacy.rs` | 未接入 | `—`；麦克风/摄像头占用进程与屏幕共享监测 `InUse`/`shared`/`watch` 缺失。 |
| `platform/src/sqlite.rs` | 未接入 | `—`；Windows 自带 SQLite 只读封装 `Db` 缺失（agents/OpenCode 读取底座亦缺）。 |
| `platform/src/stats.rs` | 部分 | [src/stats.blood](src/stats.blood) 采样 CPU、内存、系统盘、电量、链路和音量。首帧后后台每 2 秒采样，仪表、快捷控制或带媒体的主页每秒采样。缺按进程、多磁盘、吞吐和 GPU 统计。 |
| `platform/src/taskbar.rs` | 未接入 | `—`；隐藏/恢复 Explorer 任务栏（带防失联落盘状态）、开关开始菜单/桌面 `toggle_desktop`/`open_start`、运行对话框全缺。 |
| `platform/src/tray.rs` | 未接入 | `—`；代理 `Shell_TrayWnd` 转发托盘消息并镜像图标/进度/气泡/徽标 `Icon`/`Badges`/`Progress` 完全未接（只在排除规则里跳过该类名）。 |
| `platform/src/util.rs` | 部分 | UTF-16/COM/进程路径/DPI 帮助散在 `abi.blood`/`window.blood`/`apps.blood`；无统一 `util` 模块，缺注册表读写 `reg_u32`/`reg_keys`/`reg_text`、数据目录与 `to_local`/`local_now` 公共 API。 |
| `platform/src/vpn.rs` | 未接入 | `—`；Windows VPN 列表与连接/断开 `Vpn`/`list`/`switch` 缺失。 |
| `platform/src/wallpaper.rs` | 未接入 | `—`；当前壁纸路径/像素/切换监听/设置/候选列表 `current`/`pixels`/`watch`/`set`/`choices` 全缺（强调色写死，不从壁纸取色）。 |
| `platform/src/web.rs` | 未接入 | `—`；带字节上限的网络下载 `get`/`get_up_to`/`fetch` 与更新请求栈缺失（无网络客户端接入）。 |
| `platform/src/wins.rs` | 部分 | [src/apps.blood](src/apps.blood) 有任务栏窗口过滤、分组、图标、激活/最小化；缺 `Lister` 全量缓存、`all_desktops`/`elsewhere`/`monitor_of`/`menu_of` 及窗口移动/关闭/跨桌面等通用操作 API。 |

## shapes（3）

| 上游文件（相对 `crates/`） | 状态 | Blood 对应与剩余功能 |
|---|---|---|
| `shapes/src/color.rs` | 已移植 | [src/colors.blood](src/colors.blood) + [src/colors_tests.blood](src/colors_tests.blood)：`Color` 16 项函数（含 `accent`/`vivid`/`readable`）与 `Palette`/`Contrast` 全部覆盖。 |
| `shapes/src/geom.rs` | 已移植 | [src/shapes.blood](src/shapes.blood) + [src/shapes_tests.blood](src/shapes_tests.blood)：`rect`/`Rect` 全部 16 个构造与方法行为一致。 |
| `shapes/src/lib.rs` | 已移植 | `shapes.blood` 与 `colors.blood` 同属 `tidebar.shapes` 命名空间，`Rect`/`rect`/`Color`/`Palette` 均公开导出，模块对外词汇完整。 |

## shell（39）

| 上游文件（相对 `crates/`） | 状态 | Blood 对应与剩余功能 |
|---|---|---|
| `shell/build.rs` | 未接入 | `—`；`package.blood` 未嵌入 Smooth/Tidebar 图标、Windows manifest 与资源管理器版本元数据（ProductName/FileDescription/OriginalFilename 等）。 |
| `shell/src/acts.rs` | 部分 | `main.blood` `click` 与 `edit.blood` `submit` 实现面板开关、应用启动与多窗循环、窗口列表选择、待办/事件增删与自然语言快速添加、计时/暂停/稍后提醒、音量/静音、主屏亮度、媒体传输与 seek、剪贴板历史开关/置顶/删除/复制、本地提醒忽略、主题/强调色/不透明度/动效/速度/顶底边/仪表开关/媒体开关、收藏固定与退出；仍无统一公开 `At`/`Act` 全集及网络/蓝牙/VPN/系统勿扰/歌词等大量上游动作分支。 |
| `shell/src/app.rs` | 部分 | [src/main.blood](src/main.blood) 的 STA 消息循环按秒检查提醒，合并 75 ms 内的 Shell 窗口变更，另定时核对窗口列表。展开或悬停时按 45 ms 检测指针与选区。支持脏区重绘、计时恢复和单实例。缺多屏、天气刷新和外部配置热加载。 |
| `shell/src/ask.rs` | 未接入 | `—`；向 Claude Code/Codex 询问额度的受众/结果清理 `Who`/`Outcome`/`Audience`/`ask` 未接入。 |
| `shell/src/clips.rs` | 未接入 | `—`；面向目标窗口的粘回状态机 `Pasting`/`Taking`/`Flight`/`sweep` 与截图卡片缺失（`stash.blood` 仅把选中文本写回剪贴板并关闭面板，不自动粘贴到原目标窗口）。 |
| `shell/src/drop.rs` | 未接入 | `—`；外部内容拖入 bar 的接受/拒绝、拖放提示与加载 `Load`/`Does`/`hint`/`accept` 未接入。 |
| `shell/src/guard.rs` | 未接入 | `—`；主进程异常退出后恢复任务栏的独立守护进程 `PANIC`/`detach`/`give_back`/`watch` 缺失。 |
| `shell/src/icons.rs` | 部分 | `launcher.blood`/`apps.blood` 有 EXE/窗口/ShellItem 图标提取；缺统一 key 前缀（应用 id/路径/特殊图标）与 `load` 缓存接口，Start 图标只在面板打开/滚动路径补载。 |
| `shell/src/input.rs` | 部分 | `main.blood` `events` + [src/drag.blood](src/drag.blood) + `edit.blood` 覆盖鼠标左/右键、右键收藏或窗口列表、窗口筛选与切换、精细滚轮、外点关闭、搜索方向键选择、5 DIP 拖拽阈值换位与指针捕获滑条拖动、EDIT 回车/Esc；缺公开 `Grab`/`Touching` 抽象、全局键盘钩子、多指触摸与 Alt+Tab/Win+V 输入流。 |
| `shell/src/install.rs` | 未接入 | `—`；开机自启 `autostart`/`set_autostart`、安装/卸载/自修复 `install`/`uninstall`/`mend_autostart` 与 Claude 集成配置 `claude_setup`/`claude_undo` 全缺。 |
| `shell/src/jobs.rs` | 部分 | [src/jobs.blood](src/jobs.blood) 在独立 STA 枚举应用和加载图标，两个 MTA 任务分别处理媒体与设备采样。音量和亮度按版本号过滤过期结果。缺天气、城镇、日历、GitHub、文件搜索和截图处理。 |
| `shell/src/layout.rs` | 部分 | [src/bar.blood](src/bar.blood) `arrange` 按 `st.prefs.order` 排一行并用 `tidebar.layout` 布局，[src/scene.blood](src/scene.blood) 支持顶部或底部定位，[src/drag.blood](src/drag.blood) 支持岛屿拖拽换位；缺左右四边竖排 `strip`、完整 `anchored`/`popover`/`above` 弹层锚定与多显示器岛布局规则。 |
| `shell/src/main.rs` | 部分 | [src/main.blood](src/main.blood) 支持上述面板参数及 `--version`、`--help`、`--light`、`--no-anim`、`--no-media`、`--diagnostics`。默认行为同 `--try`。[src/instance.blood](src/instance.blood) 转发面板与退出命令。缺 `--render` 和 `--render layers` 等上游参数。 |
| `shell/src/overlay.rs` | 部分 | [src/scene.blood](src/scene.blood) 管理固定 6 个玻璃 tile、页面过渡与输入区域，`panels.blood` 算面板尺寸；缺每屏独立 `Overlay`/`Scene`/`Panel`、动态 `Cargo` 尺寸、`in_the_middle` 及通知/截图等完整浮层栈。 |
| `shell/src/pick.rs` | 未接入 | `—`；图片/程序/设置系统选择器 `picture`/`program`/`settings` 与屏幕取色 `colour` 全缺。 |
| `shell/src/render.rs` | 未接入 | `—`；`--render <scene> <png>` 与 `--render layers` 离屏绘制未接入 `main.blood`；`tools/reference.py`/`test_reference.py` 只是外部对比夹具，不等于产品行为。 |
| `shell/src/search.rs` | 部分 | `start.blood` `search` 先尝试 `tidebar.calc` 表达式求值（结果可复制），否则对应用目录调 `tidebar.launcher.search`，回车启动 `st.chosen ?? 0` 选中项；支持最多 6 个持久化收藏应用首行展示。缺 `tool`/`place`/`file_hit` 命令/位置/文件混合结果、`pins_changed` 与 `habit` 习惯加权。 |
| `shell/src/start.rs` | 未接入 | `—`；系统开始菜单被抢按或管理员前台导致钩子失效时的补偿逻辑 `Theirs` 未接入（Tidebar Start 与系统开始菜单并存）。 |
| `shell/src/state.rs` | 部分 | [src/model.blood](src/model.blood) `State`/`Panel`/`Field`/`Act` 覆盖 Home/Quick/Start/Switcher/Clips/More/Group/Preferences/Menu/Widget 面板、窗口组键、提醒列表、亮度、剪贴板 shelf、封面句柄与 `Prefs`；缺上游 `Tab`/`Page`/`Slide`/`Session`/`Change`/`Claude`/`Quick` 等完整变体与更新/天气/AI 状态。 |
| `shell/src/surface.rs` | 部分 | `scene.blood` `render` 脏表面重绘 + `pictures.blood` 裁剪外图标层；`Cx`/`Place`/`DragIcon`/`Pull`/`Poke`/`Page` 等公开抽象、拖拽图标飞行/指针波纹与 IME 组合串绘制未移植。 |
| `shell/src/take.rs` | 未接入 | `—`；从暂存区向外拖出内容的 OLE 拖放源线程模型 `Load`/`OURS`/`start` 缺失。 |
| `shell/src/ui.rs` | 部分 | [src/model.blood](src/model.blood) `Ui` 有 `spot`/`button`/`key` 与本地命中 `Spot`；缺 `Role`/`Sprite`/`Badge`/`Drawn`/`Out`/`Ctx`/`Kind` 控件角色、徽标/精灵、无障碍语义与声明式动画参数体系。 |
| `shell/src/uia.rs` | 未接入 | `—`；UI Automation 控件树（按钮/开关/滑块/字段）、`Ask`/`decode`/`announce`/`focused` 全缺，屏幕阅读器读不到自绘内容。 |
| `shell/src/update.rs` | 未接入 | `—`；版本检查 `Answer`、下载校验 `fetch`、并排试运行 `clean`/`clean_beside` 与交接 `hand_over` 全缺。 |
| `shell/src/views/bar.rs` | 部分 | [src/bar.blood](src/bar.blood) + [src/pictures.blood](src/pictures.blood) 画可开关/重排的 3 个仪表、状态图标/日期时钟、Pill（含封面小图标）与分组应用图标/底条，支持顶/底位置、悬停放大开关、岛屿拖拽换位与多窗循环切换，右键应用弹 `.Group` 窗口列表；缺可配置岛种类（壁纸/GitHub/AI 等）、左右竖排、任务栏固定未运行应用、系统托盘区及像素级基准等价。 |
| `shell/src/views/clips.rs` | 部分 | [src/clips.blood](src/clips.blood) 有独立文本搜索与详情，通过主页暂存区或 `--clips` 打开。支持方向键、回车复制、Ctrl+P 固定和 Ctrl+Delete 删除。缺图片、文件、粘回原窗口与 Win+V 接管。 |
| `shell/src/views/home.rs` | 部分 | [src/home.blood](src/home.blood) + [src/notices.blood](src/notices.blood) 有周/月历、待办与自建事件增删勾选、中英自然语言快速添加（`eventparse.blood`）、计时条与持久化恢复、本地计时/5 分钟预告提醒（含 12s 横幅、专注免打扰非计时提醒、5 分钟稍后提醒与忽略）、可选剪贴板文本页（复制/置顶/删除）及带封面与 seek 滑条的媒体条；缺 ICS 外部日历、歌词、多播放器切换、天气/屏幕时间、Windows toast 通知、截图/文件剪贴板与上游布局像素等价。 |
| `shell/src/views/marks.rs` | 未接入 | `—`；AI 服务商标识矢量点阵（Simple Icons）`known`/`draw` 缺失。 |
| `shell/src/views/menu.rs` | 部分 | `panels.blood` `menu` 含主页/设置/退出 3 行；右键应用图标改为打开 `.Group` 窗口列表（激活指定窗口），右键 Start 应用切换收藏；缺 `question`/`program`/`ending` 上下文文案及含固定到任务栏、关闭窗口、跳转列表的完整应用/窗口右键菜单。 |
| `shell/src/views/mod.rs` | 部分 | `panels.blood` `panel` 分发 Home/Quick/Widget/Start/More 与 Group（共用 `running` 窗口列表）/Preferences/Menu；缺 `title`/`topics`/`Key`/`Change`/`change`/`key`/`flows`/`radius` 焦点/变更机制及独立 Clips/Switcher/Note/Update/Welcome 面板分发。 |
| `shell/src/views/note.rs` | 未接入 | `—`；屏幕角落独立通知卡片视图 `whole`/`extra`/`face` 未实现。 |
| `shell/src/views/quick.rs` | 部分 | `panels.blood` `quick` 画 4 状态块、音量滑条、可用时的主屏亮度滑条和 8 个按钮；静音/音量/亮度/主题/专注计时可直接控制，网络、蓝牙、夜间模式、热点、电源、投影等仍只打开 `ms-settings:`，无 Wi-Fi 列表/蓝牙电量/热点/VPN/系统勿扰开关与展开详情。 |
| `shell/src/views/settings.rs` | 部分 | [src/settings.blood](src/settings.blood) 有外观/任务栏/主页/关于 4 页导航与实时控件（深色、5 色强调色、3 档玻璃不透明度、减少动画、平稳动效、动画速度、顶/底位置、图标悬停放大、3 个仪表开关、媒体开关、剪贴板历史 opt-in、退出），经 `prefs.blood` 落盘；缺左右竖排、完整岛屿/工具配置、专注日历天气、快捷键、更新自启、重置与 TOML `Config` 全项等价。 |
| `shell/src/views/start.rs` | 部分 | [src/start.blood](src/start.blood) 有搜索框、6 列网格与滚动、计算器结果提示、空查询时最多 6 个持久化收藏应用行（右键应用固定/取消固定）、方向键选择高亮并按选中项回车启动；缺 Windows 固定磁贴/文件夹展开 `folder`/`folder_body`/`paint_tile`、字母分组、拖拽重排、文件/网页混合结果。 |
| `shell/src/views/switcher.rs` | 部分 | [src/switcher.blood](src/switcher.blood) 有实时预览网格、标题筛选、方向键、Tab、数字键和回车切换。右键开始图标或 `--switcher` 打开。缺系统 Alt+Tab 入口。 |
| `shell/src/views/update.rs` | 未接入 | `—`；新版本更新说明与更新按钮视图 `size`/`draw`/`body` 未实现。 |
| `shell/src/views/welcome.rs` | 未接入 | `—`；首次运行三问欢迎引导 `draw`/`mark` 与首启标记未实现。 |
| `shell/src/views/widgets.rs` | 部分 | `panels.blood` `widget` 只有 CPU 曲线/内存环/磁盘环三种 344×186 面板；缺 `views/widgets.rs` 天气/GitHub/网络/日历/AI 用量等其余小组件、窗口列表 `window_name` 与预览 `PREVIEW`。 |
| `shell/src/win.rs` | 部分 | [src/window.blood](src/window.blood) 建双窗口并转发鼠标、编辑、关闭、显示、DPI 与设置消息。[src/wheel.blood](src/wheel.blood) 读取 `SPI_GETWHEELSCROLLLINES` 并识别触摸板。缺组合串消息、原始输入、多指触摸和键盘钩子。 |
