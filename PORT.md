# Tidebar P0 迁移矩阵（Smooth `1f8b2cc`）

- 上游固定版本：`fursonek/smooth` `1f8b2cc07c88b0a524974bae6487ce537c1d9786`（`UPSTREAM`）。范围为 `crates/` 下非 `film` 的全部 139 个 `.rs` 文件（上游该目录实际无 `film/` 文件）。
- Blood 核对基准：只读集成目录 `E:/CodingXM/Tidebar-Blood` 的 `src/*.blood`、`package.blood` 与 `tools/`（非本 worktree 较旧的 `src/` 快照）。下文链接按集成仓库根目录的 `src/...` 书写；标 `—` 表示没有对应 Blood 实现。
- 判定从严：
  - **已移植**：该文件公开 API 与用户可感知行为全部覆盖（仅做语言惯用类型/签名映射），并有对应 Blood 测试。
  - **部分**：已有对应代码或部分接入，但 API、用户行为、持久化格式、系统能力、交互或渲染等价存在缺口；孤立常量/静态占位文案不算功能接入。
  - **未接入**：集成 Blood 程序没有对应用户功能。

| 状态汇总 | 已移植 | 部分 | 未接入 | 合计 |
|---|---:|---:|---:|---:|
| 文件数 | 4 | 48 | 87 | 139 |

## 用户最关心的差异（P0 现实差距）

1. **任务栏与系统融合**：当前只是一个底部横排悬浮玻璃栏（磁盘/内存/CPU/状态/Pill/应用），只覆盖主屏一对窗口；不隐藏/替代 Explorer 任务栏，不接管系统托盘图标、系统开始菜单或 Alt+Tab，无四边竖排、TOML 配置、岛拖拽换位与固定但未运行的应用按钮。`tools/reference.py` 对比工具虽已存在，但 Blood `main.blood` **没有 `--render` / `--render layers`**，不能产出参考像素基准。
2. **应用栏与 Start 搜索**：有 AppsFolder + `.lnk` 应用目录、图标、容错模糊匹配与启动；无开始菜单固定磁贴/文件夹、字母分组跳转、文件搜索（Everything/索引）、计算器、网页 URL/快捷键搜索、使用习惯学习、卸载入口、应用右键专属菜单（右键任意处只弹同一个通用 `Menu`）及跳转列表。多窗口应用左键未调用已写好的 `next_window`，不会循环切换其窗口。
3. **快速设置/控制**：音量滑条、静音、深浅色切换、专注计时可用；网络、蓝牙、夜间模式、热点、电源、亮度、勿扰、投影等按钮绝大多数只是打开 `ms-settings:` 页面，不能在栏内直接切换；无亮度滑条、Wi-Fi 列表连接或蓝牙设备电量。
4. **Home/日程/计时/媒体**：有周/月历、待办增删勾选、简单 `HH:MM` 日程、计时/专注/秒表与本地 JSON 原子保存，但待办不存 `Todo.day`、文件格式不是 Smooth 原 JSON，`quickadd` 的自然语言日期解析（“明天 3pm”）未接。剪贴板暂存与通知两个 tab 只是静态提示；无 ICS 日历/天气/屏幕时间/歌词/媒体封面。计时的 `KeptTimer` 未接落盘恢复。
5. **输入、剪贴板与无障碍**：输入依赖原生 Win32 `EDIT` 与窗口内鼠标消息；无全局键盘钩子（按 Win 仍弹系统开始菜单，无 Win+V/Alt+Tab 快捷键替换）、触摸手势、剪贴板历史与秘密过滤、截图/OCR/QR/拖放/取色，也无 UIA 无障碍树供屏幕阅读器读取。
6. **通知、AI/Agent 与外观/生命周期**：无通知监听/ toast 解析/验证码/角标，无 Claude/Codex/OpenCode/Copilot/T3/Orca 用量与额度，无自启/安装/自动更新/守护恢复/壁纸取色（强调色硬编码 `0x7aa2f7`）。界面文案硬编码中文、`AM/PM` 固定英文，没有 16 语言切换；合成动效只有基础弹簧移动/淡入缩放/图标悬停放大，缺 `parts`/`play`/`effect`/`thumbs` 的大量动态效果。

## compose（8）

| 上游文件（相对 `crates/`） | 状态 | Blood 对应与剩余功能 |
|---|---|---|
| `compose/src/effect.rs` | 未接入 | `—`；`CompositionEffectFactory` 效果节点图与 `Value`/`Effect` 属性声明缺失。 |
| `compose/src/gfx.rs` | 部分 | [src/compose.blood](src/compose.blood) 建 D3D11/D2D/DWrite/Compositor 设备与桌面 target，[src/painter.blood](src/painter.blood) 管 `Layer` 表面；`Gfx` 为 `priv`，缺公开 `Gfx`/`Layer` API 与完整图层/共享表面语义。 |
| `compose/src/glass.rs` | 部分 | [src/glass.blood](src/glass.blood)（模糊 backdrop、渐变 tint、圆角 rim、`Glass.move_to` 弹簧）与 [src/shadow.blood](src/shadow.blood)；缺 `Backdrop`/`GlassStyle`/`Shape` 公开样式体系、`ui_color`/`single`/`span`/`fade`/`fade_late`/`zoom` 等完整 API。 |
| `compose/src/lib.rs` | 部分 | 功能拆在 `tidebar.main` 私有文件 `compose.blood`/`glass.blood`/`painter.blood`；无 `compose` 库导出，`effect`/`parts`/`play`/`thumbs` 模块缺失。 |
| `compose/src/painter.rs` | 部分 | [src/painter.blood](src/painter.blood) `Canvas` 有 `fill`/`dot`/`line`/`ring`/`text`/`glyph`/`icon`；缺 `Painter`/`Bitmap`/`TextStyle`/`Align`/`Shared` 公开类型与通用位图/富文本/裁剪绘制 API。 |
| `compose/src/parts.rs` | 未接入 | `—`；`Wave`/`Marquee`/`Verse`/`Caret`/`Lens`/`Frame`/`glide`/`push`/`soft_edges` 均未实现（波形、跑马灯、歌词行、光标、透镜动效缺）。 |
| `compose/src/play.rs` | 部分 | [src/pictures.blood](src/pictures.blood) 有图标悬停放大弹簧、[src/scene.blood](src/scene.blood) 有面板内容淡入缩放；`Away`/`Carrier`/`Touch` 与 `hop`/`dip`/`fly`/`bloom` 指针波浪、让位/飞入、点击光晕未接入。 |
| `compose/src/thumbs.rs` | 未接入 | `—`；DWM 实时窗口缩略图（任务栏/Alt+Tab 实时预览）完全缺失。 |

## core（49）

| 上游文件（相对 `crates/`） | 状态 | Blood 对应与剩余功能 |
|---|---|---|
| `core/build.rs` | 未接入 | `—`；`lang/*.txt` 16 语言 deflate 压缩打包及 `@meta` 语言探测头生成缺失。 |
| `core/src/agents.rs` | 未接入 | `—`；T3 Code/OpenCode/Copilot 会话解析与 `Agent`/`Phase`/`Wsl` 状态摘要缺失。 |
| `core/src/applist.rs` | 部分 | [src/start.blood](src/start.blood) 仅按名称排序后画 6 列网格；缺 `rows` 首字母分组、`letters` 字母索引、`homes` 文件夹归属及分组导航。 |
| `core/src/banner.rs` | 未接入 | `—`；重复 Windows 横幅收纳与自动恢复 `Banner` 缺失。 |
| `core/src/bluetooth.rs` | 未接入 | `—`；蓝牙设备枚举/种类/电量环 `devices`/`rings`/`kind` 缺失（Quick 蓝牙卡只跳系统设置）。 |
| `core/src/bubble.rs` | 未接入 | `—`；音量变化气泡与亮度提示抑制/恢复 `Bubble`/`brightness` 缺失。 |
| `core/src/calc.rs` | 未接入 | `—`；搜索内表达式计算器 `eval`/`show` 未接（Start 仅搜应用）。 |
| `core/src/codes.rs` | 未接入 | `—`；通知文本一次性验证码本地提取 `find` 缺失（无通知源可提取）。 |
| `core/src/config.rs` | 部分 | [src/layout.blood](src/layout.blood) 只搬了 `Edge`；其余在 `main.blood`/`model.blood` 硬编码；缺 TOML `Config`/`Island`/`Tool`/`Bar`/`Profile` 读写、错误回退与全部设置项。 |
| `core/src/copilot.rs` | 未接入 | `—`；GitHub Copilot 事件流会话状态 `Session`/`about` 解析缺失。 |
| `core/src/counters.rs` | 未接入 | `—`；Windows 原始性能计数器 `PerfQueryCounterData` 解析 `read` 缺失。 |
| `core/src/date.rs` | 部分 | [src/date.blood](src/date.blood) 21 个函数与测试齐全；但 `clock`/`clock_seconds` 的 12 小时制固定英文 `AM/PM`，未接 `i18n::half_day` 当前语言。 |
| `core/src/downloads.rs` | 未接入 | `—`；浏览器临时文件改名完成判定 `starts_something`/`complete` 缺失。 |
| `core/src/edit.rs` | 部分 | [src/edit.blood](src/edit.blood) 借 Win32 `EDIT` 获得基础输入/IME/Ctrl+C/V；无纯逻辑 `TextBox`/`Preedit`/`Move` 字符位置编辑模型、自绘选区/组合串与光标移动规则。 |
| `core/src/feeds.rs` | 未接入 | `—`；天气 `weather`/`sky`/`air`、城镇 `towns`、日历/GitHub/Steam 网络与本地解析全缺。 |
| `core/src/finger.rs` | 未接入 | `—`；触摸抖动阈值与滚动/拖拽消歧 `Finger`/`Step`/`Lift` 缺失。 |
| `core/src/flow.rs` | 未接入 | `—`；网卡字节计数速率 `Flow` 缺失（只显示有线/Wi-Fi 连接状态图标）。 |
| `core/src/gpu.rs` | 未接入 | `—`；GPU 引擎负载、显存与按进程占用 `Engines`/`memory_of`/`Past` 缺失。 |
| `core/src/habits.rs` | 未接入 | `—`；搜索习惯学习 `Habits`（同输入优先常用结果）未实现/持久化。 |
| `core/src/hush.rs` | 未接入 | `—`；统一勿扰开关及原状态记忆 `Hush`/`out` 缺失；Quick“专注”只起 25 分钟计时，不改系统勿扰或拦截通知。 |
| `core/src/i18n.rs` | 部分 | `quickadd.blood` 内嵌多语言单位/计时词表，其余 UI 文案硬编码中文；缺 `Words`/`Locale`/`locales`/`detect`/`set_language`/`resolve`/`without_accents`/`decimal_comma` 与语言包运行时。 |
| `core/src/ics.rs` | 未接入 | `—`；iCalendar 解析 `Event`/`read_file`/`events`/`whole`/`meeting`、重复事件与订阅日历全缺（只显示自建事件）。 |
| `core/src/jumps.rs` | 未接入 | `—`；任务栏按钮右键跳转列表（最近文件/任务 `Group`/`fit`）逻辑缺失。 |
| `core/src/keyboard.rs` | 未接入 | `—`；键盘布局名/双写符号/下一语言 `Layout`/`label`/`sign`/`next` 缺失。 |
| `core/src/layout.rs` | 部分 | [src/layout.blood](src/layout.blood) 17 个函数及测试齐全；但泛型 `K` 收窄为 `i32`，且集成 UI 固定底部横排，拖拽换位、`Edge` 四边及 `above_keyboard` 均未接交互。 |
| `core/src/lib.rs` | 部分 | 无统一 `core` 模块或 `APP` 常量；已拆成 `tidebar.date`/`layout`/`quickadd`/`agenda` 等独立命名空间，大量 core 模块仍缺。 |
| `core/src/looks.rs` | 未接入 | `—`；对不主动推送变化的来源做轮询的 `Looks`/`Asks` 调度缺失。 |
| `core/src/lyrics.rs` | 未接入 | `—`；歌词解析/定位与按歌曲匹配文件 `parse`/`line_at`/`songs`/`pick` 全缺。 |
| `core/src/night.rs` | 未接入 | `—`；夜间模式注册表记录识别与状态判定 `on`/`switched` 缺失。 |
| `core/src/qr.rs` | 未接入 | `—`；ISO/IEC 18004 QR 编码 `Code`/`code`（版本 1–20、字节模式、纠错 L）缺失。 |
| `core/src/quickadd.rs` | 部分 | [src/quickadd.blood](src/quickadd.blood) 有 `duration`/`timer`/`narrow`/`length`（测试齐）；缺 `Entry`/`parse`（日期/星期/明天+时间+标题抽取）与 `Sum`/`sum`，且时长词表用全语言并集而非当前/输入语言。 |
| `core/src/release.rs` | 未接入 | `—`；GitHub 新版本检查 `Version`/`Release`/`read` 与本地发布记忆 `Memory`/`News` 缺失。 |
| `core/src/removal.rs` | 未接入 | `—`；卸载注册表与 MSI 匹配 `title`/`split`/`msi`/`Remove` 及卸载流程缺失。 |
| `core/src/search.rs` | 部分 | [src/launcher.blood](src/launcher.blood) 仅移植 `fold`/容错 `score`/`program_score` 内部子集并以应用 `search` 暴露；缺 `other_layout`、`score_exact`、`mentions`、`shortcut`、`encode`/`as_url` 公开 API 与非应用结果类型。 |
| `core/src/secrets.rs` | 未接入 | `—`；密钥/token/私钥识别 `looks_secret` 缺失（剪贴板历史未开启）。 |
| `core/src/start.rs` | 部分 | [src/start.blood](src/start.blood) 只有全量应用 6 列网格；缺 `StartPins`/`Pin`/`Folder`/`Zone`/`Target`、稳定文件夹 ID、Windows 固定磁贴读取与拖拽固定/导出 `exported`。 |
| `core/src/stash.rs` | 未接入 | `—`；剪贴板历史模型 `Stash`/`StashItem`/`Sort`/持久化索引全缺；Home“暂存区”页只是静态关闭提示。 |
| `core/src/stats.rs` | 部分 | [src/stats.blood](src/stats.blood) 只有整机占用；缺按进程统计 `Process`/`entries`/`top`/`may_end`、辅助进程归属与结束进程规则。 |
| `core/src/store.rs` | 部分 | [src/agenda.blood](src/agenda.blood) + [src/timer.blood](src/timer.blood) `KeptTimer` + [src/edit.blood](src/edit.blood) 保存；`Todo.day` 丢失、落盘改为 `tidebar.agenda` v1 而非上游格式，`KeptTimer` 未接落盘恢复，缺后台 `Writer`、`ScreenTime` 等。 |
| `core/src/tasks.rs` | 部分 | [src/apps.blood](src/apps.blood) 分组并保留打开窗口顺序；不支持固定但未运行应用（`pinned`/`pins`/`hidden`/`Aside` 规则缺）、`next_window` 多窗循环未接入 `click`，`switch_menu`/`recent`/`by_use` 等菜单与排序策略缺失。 |
| `core/src/toast.rs` | 未接入 | `—`；通知 XML 解析 `lines`/`Face`/`asks`、按钮点击/会话/分组/角标 `badge` 全缺；Home“通知”页为静态空提示。 |
| `core/src/tray_menu.rs` | 未接入 | `—`；托盘图标菜单焦点/前台归属状态机 `MenuFocus`/`Action` 缺失（系统托盘未接管）。 |
| `core/src/usage.rs` | 未接入 | `—`；Claude/Codex 本地额度窗口与回合解析 `Window`/`Plan`/`Turn`/`merge` 等全缺。 |
| `core/src/usage/asked.rs` | 未接入 | `—`；主动查询 Claude/Codex 配额报告 `Report`/`claude_report`/`codex_report` 缺失。 |
| `core/src/usage/money.rs` | 未接入 | `—`；费用金额类型 `Money` 与格式化缺失。 |
| `core/src/usage/orca.rs` | 未接入 | `—`；Orca 账户额度序列（`host\|provider\|account\|window` 点集）读取解析缺失。 |
| `core/src/usage/saved.rs` | 未接入 | `—`；脚本保存的服务配额原始响应读取/落盘接入缺失。 |
| `core/src/wheel.rs` | 未接入 | `—`；高精度滚轮步进阈值 `Steps` 未移植；`main.blood` 每个 `WM_MOUSEWHEEL` 固定滚一行。 |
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
| `platform/src/clipboard.rs` | 未接入 | `—`；剪贴板监听 `watch`/`read_changed`、文本/图片写入及密码管理器秘密标记忽略未实现（EDIT 内复制粘贴只是系统控件默认能力）。 |
| `platform/src/copilot.rs` | 未接入 | `—`；Copilot 会话目录扫描与文件增量读取 `root`/`stamp`/`read` 缺失。 |
| `platform/src/counters.rs` | 未接入 | `—`；绕过重型中间库直读性能计数器 `Counters` 封装缺失。 |
| `platform/src/desks.rs` | 未接入 | `—`；虚拟桌面枚举/监视 `Desks`/`Watch` 与切换/新建/关闭/任务视图 `go`/`add`/`close`/`task_view` 缺失。 |
| `platform/src/downloads.rs` | 未接入 | `—`；下载目录监视 `Download`/`watch`/`stop` 未接入。 |
| `platform/src/files.rs` | 未接入 | `—`；基于系统现有索引的文件搜索 `search`/`Hit`/`Watch`/`elsewhere` 未接入。 |
| `platform/src/files/everything.rs` | 未接入 | `—`；Everything 1.4.1+ IPC 文件检索 `search` 未接入。 |
| `platform/src/gpu.rs` | 未接入 | `—`；显卡列表与 GPU 计数器采样 `Gpu`/`Cards` 缺失。 |
| `platform/src/headset.rs` | 未接入 | `—`；蓝牙音频设备连接/断开驱动私有调用 `ends`/`ask` 缺失。 |
| `platform/src/hotspot.rs` | 未接入 | `—`；移动热点状态与开关 `get`/`switch` 缺失。 |
| `platform/src/image.rs` | 部分 | [src/painter.blood](src/painter.blood) 能绘制 HICON；缺通用 `Pixels` 解码/加载/保存 `load`/`save_png`、`for_dark`/`for_light`/`round_off`/`trim` 图像 API 与媒体封面解码。 |
| `platform/src/indicator.rs` | 未接入 | `—`；接管与恢复 Windows 亮度提示浮窗 `restore`/`wake`/`replace` 缺失。 |
| `platform/src/jumps.rs` | 未接入 | `—`；读取 shell 跳转列表数据 `read` 缺失。 |
| `platform/src/keyboard.rs` | 未接入 | `—`；当前窗口输入语言读取/切换与监听 `Now`/`ids`/`Ask`/`start` 缺失。 |
| `platform/src/keys.rs` | 未接入 | `—`；全局低级键盘钩子与 Win 键/Alt+Tab/Win+V/音量/锁屏等系统快捷键替换 `Key` 完全未接（无 `SetWindowsHookEx`）。 |
| `platform/src/lib.rs` | 未接入 | `—`；无平台库命名空间与 `Post<T>` 回调类型；后台通信用 `jobs.blood` 私有 `Channel` 代替，仅 3 类 Job。 |
| `platform/src/media.rs` | 部分 | [src/media.blood](src/media.blood) + [src/jobs.blood](src/jobs.blood) 支持当前曲目标题/歌手/播放态/进度与三个传输键；`Track` 缺 `app`/`cover`/`can_next`/`can_prev`/`can_seek`/`source`，无封面、多播放器切换、seek 与 `quiet` 后台工作线程。 |
| `platform/src/net.rs` | 部分 | [src/stats.blood](src/stats.blood) 仅本地 `GetIfTable2` 判断有线/Wi-Fi；缺 Wi-Fi 列表/密码连接 `Wifi`/`Asked`、网络/飞行模式开关 `Net`/`Cmd`、蓝牙与后台 `Watch`。 |
| `platform/src/night.rs` | 未接入 | `—`；写夜间模式注册表记录并即时生效 `get`/`switch` 缺失（仅打开系统设置）。 |
| `platform/src/notify.rs` | 未接入 | `—`；WinRT 通知监听 `Note`/`Event`/`Cmd`、按钮回调 `clicked` 与后台会话 `start` 全缺。 |
| `platform/src/ocr.rs` | 未接入 | `—`；Windows 本地 OCR `ready`/`read` 完全缺失。 |
| `platform/src/opencode.rs` | 未接入 | `—`；OpenCode 本地数据库只读查询 `database`/`stamp`/`read`/`link` 缺失。 |
| `platform/src/power.rs` | 部分 | [src/stats.blood](src/stats.blood) 只读电量与充电标志；缺电源模式/计划 `mode`/`plans`/`schemes`、屏幕亮度 `brightness`、投影 `duplicated` 与 `Cmd` 控制。 |
| `platform/src/privacy.rs` | 未接入 | `—`；麦克风/摄像头占用进程与屏幕共享监测 `InUse`/`shared`/`watch` 缺失。 |
| `platform/src/sqlite.rs` | 未接入 | `—`；Windows 自带 SQLite 只读封装 `Db` 缺失（agents/OpenCode 读取底座亦缺）。 |
| `platform/src/stats.rs` | 部分 | [src/stats.blood](src/stats.blood) 提供整机 CPU/内存/系统盘/电量/链路/主音量采样；缺按进程统计、多磁盘 `disks`、网络吞吐、GPU 及按需 `Sampler`（当前关面板也每秒在 UI 线程采样）。 |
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
| `shell/src/acts.rs` | 部分 | `main.blood` `click` 与 `edit.blood` `submit` 只实现面板开关、应用启动、待办/事件、计时、音量/静音、主题/动画、系统设置跳转与退出；网络/蓝牙/VPN/亮度/剪贴板/通知/固定磁贴/歌词 seek 等大量 `Act` 无分支。 |
| `shell/src/app.rs` | 部分 | [src/main.blood](src/main.blood) 有 STA 消息循环、1s 统计、2s 应用刷新、45ms 悬停定时与脏重绘；只建一对窗口（单显示器）、缺 `Services`/`Tick` 完整定时调度（日历提醒/天气刷新等）、`--render` 离屏模式与配置热加载。 |
| `shell/src/ask.rs` | 未接入 | `—`；向 Claude Code/Codex 询问额度的受众/结果清理 `Who`/`Outcome`/`Audience`/`ask` 未接入。 |
| `shell/src/clips.rs` | 未接入 | `—`；剪贴板收集/秘密过滤/粘回目标窗口 `Pasting`/`Taking`/`Flight`/`sweep` 与截图卡片全缺。 |
| `shell/src/drop.rs` | 未接入 | `—`；外部内容拖入 bar 的接受/拒绝、拖放提示与加载 `Load`/`Does`/`hint`/`accept` 未接入。 |
| `shell/src/guard.rs` | 未接入 | `—`；主进程异常退出后恢复任务栏的独立守护进程 `PANIC`/`detach`/`give_back`/`watch` 缺失。 |
| `shell/src/icons.rs` | 部分 | `launcher.blood`/`apps.blood` 有 EXE/窗口/ShellItem 图标提取；缺统一 key 前缀（应用 id/路径/特殊图标）与 `load` 缓存接口，Start 图标只在面板打开/滚动路径补载。 |
| `shell/src/input.rs` | 部分 | `main.blood` `events` + `edit.blood` 覆盖鼠标左/右键、滚轮、外点关闭、EDIT 回车/Esc；缺全局键盘钩子、`Grab`/`Touching` 拖拽阈值与多指触摸、Alt+Tab/Win+V 输入流。 |
| `shell/src/install.rs` | 未接入 | `—`；开机自启 `autostart`/`set_autostart`、安装/卸载/自修复 `install`/`uninstall`/`mend_autostart` 与 Claude 集成配置 `claude_setup`/`claude_undo` 全缺。 |
| `shell/src/jobs.rs` | 部分 | [src/jobs.blood](src/jobs.blood) 后台线程仅跑应用目录、媒体读取/控制三类 Job；缺天气/城镇/日历/GitHub 网络任务、文件搜索、剪贴板读取、图片/截图处理与后台统计（统计在 UI 线程同步跑）。 |
| `shell/src/layout.rs` | 部分 | [src/bar.blood](src/bar.blood) `arrange` 用 `tidebar.layout` 排底部一行并在拥挤时收起小仪表；缺 `shell/layout.rs` 的四边 `strip`/`anchored`/`popover`/`above` 弹层锚定与多显示器岛布局规则。 |
| `shell/src/main.rs` | 部分 | `main.blood` 支持 `--version`/`--help`/`--try`（仅接受不特判）/`--light`/`--no-anim`/`--home`/`--quit`/`--diagnostics`；缺 `--render`/`--render layers` 离屏 CLI、单实例保护与上游启动参数语义。 |
| `shell/src/overlay.rs` | 部分 | [src/scene.blood](src/scene.blood) 管理固定 6 个玻璃 tile、页面过渡与输入区域，`panels.blood` 算面板尺寸；缺每屏独立 `Overlay`/`Scene`/`Panel`、动态 `Cargo` 尺寸、`in_the_middle` 及切换器/通知/截图等浮层栈。 |
| `shell/src/pick.rs` | 未接入 | `—`；图片/程序/设置系统选择器 `picture`/`program`/`settings` 与屏幕取色 `colour` 全缺。 |
| `shell/src/render.rs` | 未接入 | `—`；`--render <scene> <png>` 与 `--render layers` 离屏绘制未接入 `main.blood`；`tools/reference.py`/`test_reference.py` 只是外部对比夹具，不等于产品行为。 |
| `shell/src/search.rs` | 部分 | `start.blood` `search` 只对应用目录调 `tidebar.launcher.search` 并在回车时启动 `matches[0]`；缺 `tool`/`place`/`file_hit` 命令/位置/文件混合结果、`pins_changed` 固定项与 `habit` 习惯加权。 |
| `shell/src/start.rs` | 未接入 | `—`；系统开始菜单被抢按或管理员前台导致钩子失效时的补偿逻辑 `Theirs` 未接入（Tidebar Start 与系统开始菜单并存）。 |
| `shell/src/state.rs` | 部分 | [src/model.blood](src/model.blood) `State`/`Panel`/`Field`/`Act` 只含简易主页/快捷/开始/菜单状态；缺 `Tab`/`Page`/`Slide`/`Session`/`Change`/`Claude`/`Quick` 等大量变体与剪贴板/切换器/更新/天气/AI 状态。 |
| `shell/src/surface.rs` | 部分 | `scene.blood` `render` 脏表面重绘 + `pictures.blood` 裁剪外图标层；`Cx`/`Place`/`DragIcon`/`Pull`/`Poke`/`Page` 等公开抽象、拖拽图标飞行/指针波纹与 IME 组合串绘制未移植。 |
| `shell/src/take.rs` | 未接入 | `—`；从暂存区向外拖出内容的 OLE 拖放源线程模型 `Load`/`OURS`/`start` 缺失。 |
| `shell/src/ui.rs` | 部分 | [src/model.blood](src/model.blood) `Ui` 有 `spot`/`button`/`key` 与本地命中 `Spot`；缺 `Role`/`Sprite`/`Badge`/`Drawn`/`Out`/`Ctx`/`Kind` 控件角色、徽标/精灵、无障碍语义与声明式动画参数体系。 |
| `shell/src/uia.rs` | 未接入 | `—`；UI Automation 控件树（按钮/开关/滑块/字段）、`Ask`/`decode`/`announce`/`focused` 全缺，屏幕阅读器读不到自绘内容。 |
| `shell/src/update.rs` | 未接入 | `—`；版本检查 `Answer`、下载校验 `fetch`、并排试运行 `clean`/`clean_beside` 与交接 `hand_over` 全缺。 |
| `shell/src/views/bar.rs` | 部分 | [src/bar.blood](src/bar.blood) + [src/pictures.blood](src/pictures.blood) 画 3 个仪表、状态图标/日期时钟、Pill 与应用图标/底条；缺可配置岛集合（壁纸/GitHub/AI 等）、四边竖排、系统托盘区、拖拽重排及像素级基准等价。 |
| `shell/src/views/clips.rs` | 未接入 | `—`；Win+V 剪贴板历史视图与截图卡 `tile`/`shot` 等未实现（Home 暂存 tab 仅显示关闭提示）。 |
| `shell/src/views/home.rs` | 部分 | [src/home.blood](src/home.blood) 有周/月历、待办/自建事件列表、计时条与媒体条；缺封面/歌词/多播放器/进度交互、天气/日历/屏幕时间组件、真实剪贴板与通知页、完整编辑及上游布局/文案/高度像素等价。 |
| `shell/src/views/marks.rs` | 未接入 | `—`；AI 服务商标识矢量点阵（Simple Icons）`known`/`draw` 缺失。 |
| `shell/src/views/menu.rs` | 部分 | `panels.blood` `menu` 只有主页/设置/主题或动画/退出几行；缺 `question`/`program`/`ending` 上下文文案与应用/任务/窗口专属右键菜单（任意右键只切同一个 `Menu` 面板）。 |
| `shell/src/views/mod.rs` | 部分 | `panels.blood` `panel` 分发 7 种现有面板；缺 `title`/`topics`/`Key`/`Change`/`change`/`key`/`flows`/`radius` 键盘焦点/变更机制及 Clips/Settings/Switcher/Note/Update/Welcome 分发。 |
| `shell/src/views/note.rs` | 未接入 | `—`；屏幕角落独立通知卡片视图 `whole`/`extra`/`face` 未实现。 |
| `shell/src/views/quick.rs` | 部分 | `panels.blood` `quick` 画 4 状态块、音量条和 8 个按钮；除静音/音量/主题/专注计时外大多只开 `ms-settings:`，无亮度滑条、真实 Wi-Fi/蓝牙/热点/VPN/勿扰开关与展开详情。 |
| `shell/src/views/settings.rs` | 部分 | `panels.blood` `.Preferences` 分支仅主题、减少动画、退出 3 行；缺 `settings.rs` 全部设置页（岛开关/排序、栏位置外观触发、专注日历天气、快捷键、剪贴板隐私、更新自启、重置等）。 |
| `shell/src/views/start.rs` | 部分 | [src/start.blood](src/start.blood) 有搜索框、6 列 92-DIP 网格、图标与滚动；缺固定磁贴/文件夹展开 `folder`/`folder_body`/`paint_tile`、字母分组、拖拽重排、混合搜索结果与方向键选择高亮（Enter 恒启首项）。 |
| `shell/src/views/switcher.rs` | 未接入 | `—`；Alt+Tab 实时窗口缩略图切换器视图 `size`/`draw` 未实现，`Panel` 无 Switcher 分支。 |
| `shell/src/views/update.rs` | 未接入 | `—`；新版本更新说明与更新按钮视图 `size`/`draw`/`body` 未实现。 |
| `shell/src/views/welcome.rs` | 未接入 | `—`；首次运行三问欢迎引导 `draw`/`mark` 与首启标记未实现。 |
| `shell/src/views/widgets.rs` | 部分 | `panels.blood` `widget` 只有 CPU 曲线/内存环/磁盘环三种 344×186 面板；缺 `views/widgets.rs` 天气/GitHub/网络/日历/AI 用量等其余小组件、窗口列表 `window_name` 与预览 `PREVIEW`。 |
| `shell/src/win.rs` | 部分 | [src/window.blood](src/window.blood) `window_proc` 转发鼠标激活/编辑变更/关闭/显示/DPI/设置消息并建 `Pair` 双窗口；缺 `WM_IME_*` 组合消息、触摸/原始输入/键盘钩子事件、`Ev`/`Call`/`Wheel`/`Ime` 完整类型与 `wheel_lines` 折算。 |
