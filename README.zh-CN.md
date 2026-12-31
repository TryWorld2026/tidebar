# Tidebar

[![CI](https://github.com/TryWorld2026/tidebar/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/TryWorld2026/tidebar/actions/workflows/ci.yml)
[![Blood scan](https://github.com/TryWorld2026/tidebar/actions/workflows/blood-scan.yml/badge.svg?branch=main)](https://github.com/TryWorld2026/tidebar/actions/workflows/blood-scan.yml)
[![Release](https://img.shields.io/github/v/release/TryWorld2026/tidebar?include_prereleases&label=release)](https://github.com/TryWorld2026/tidebar/releases)
[![Written in Blood](https://img.shields.io/badge/written%20in-Blood%200.0.28-B3121F.svg)](https://github.com/anomalyco/blood)
[![License: GPL-3.0-only](https://img.shields.io/badge/license-GPL--3.0--only-blue.svg)](LICENSE)

[English README](README.md) | **简体中文**

Native Windows 11 desktop shell and taskbar in Blood, ported from Smooth.

Tidebar 0.3.0 是用 [Blood](https://github.com/anomalyco/blood) 语言为 Windows 11 编写的桌面任务栏与浮层外壳，原生移植自 [Smooth](https://github.com/fursonek/smooth)。本仓库已公开开源，欢迎通过 [Issues](https://github.com/TryWorld2026/tidebar/issues) 与 [Pull Requests](https://github.com/TryWorld2026/tidebar/pulls) 参与；参与前请阅读 [CONTRIBUTING.md](CONTRIBUTING.md) 与 [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)，安全漏洞请按 [SECURITY.md](SECURITY.md) 私密报告。

## 截图预览（`--render` 离屏渲染）

![Tidebar 任务栏离屏渲染](docs/screenshots/bar.png)

| 主页 Home | 开始菜单 Start |
|---|---|
| ![Home](docs/screenshots/home.png) | ![Start](docs/screenshots/start.png) |
| **Quick 快速设置** | **窗口切换器** |
| ![Quick](docs/screenshots/quick.png) | ![Switcher](docs/screenshots/switcher.png) |

## 下载预发布版本

测试版已发布在 [GitHub Releases](https://github.com/TryWorld2026/tidebar/releases)（当前为 `v0.3.0-test.1` Pre-release，后续版本标签会由 CI 自动构建便携包与 `SHA256SUMS.txt`）。当前预发布二进制**未做 Authenticode 代码签名**，Windows SmartScreen 可能提示未知发布者；请先用同页提供的 `SHA256SUMS.txt` 核对下载文件 SHA-256 哈希后再运行。首次体验建议在 PowerShell 中使用临时数据目录加 `--try`（不会接管任务栏）：

```powershell
$env:TIDEBAR_HOME = Join-Path $env:TEMP ('tidebar-try-' + [guid]::NewGuid().ToString('N'))
.\Tidebar.exe --try --no-media
```

- **版本与入口**：版本 `0.3.0` 见 [package.blood](package.blood)，程序入口为 `tidebar.main.main`。
- **上游固定版本**：上游 `fursonek/smooth` 固定在提交 `1f8b2cc07c88b0a524974bae6487ce537c1d9786`（对应 Smooth 0.6.1），提交号记录在 [UPSTREAM](UPSTREAM)，归属说明见 [NOTICE.md](NOTICE.md)。上游对应目录快照为 `https://github.com/fursonek/smooth/tree/1f8b2cc07c88b0a524974bae6487ce537c1d9786`。
- **目标平台**：Windows 11 x64。程序清单使用 `asInvoker`（不请求管理员提权）、PerMonitorV2 DPI 感知与 `longPathAware`，见 [res/tidebar.manifest](res/tidebar.manifest)。

## 当前移植状态与边界

**Tidebar 仍在持续移植中，尚未与 Smooth 完整 1:1 对齐，也未达到 100 倍提速。** 请不要把逻辑测试通过或离屏渲染可导出理解为生产桌面 UI 已与上游像素级、行为级等价。

逐模块对照矩阵与差异说明见 [PORT.md](PORT.md)。截至本 README 核对时，[PORT.md](PORT.md) 中的汇总行（139 个上游非 `film` 的 `.rs` 文件）为：

| 状态汇总 | 已移植 | 部分 | 未接入 | 合计 |
|---|---|---|---|---|
| 文件数 | 15 | 95 | 29 | 139 |

矩阵随移植批次更新，最新数字以 [PORT.md](PORT.md) 为准。其中「已移植」仅指对应纯逻辑模块的行为与测试向量在 Blood 中覆盖并配有测试，不代表整个上游功能已完整接入生产界面。性能对照脚本 [tools/bench.py](tools/bench.py) 与上游后台功能覆盖范围不同，仓库不据此给出倍数结论。

当前主要差距（已在源码中核实仍存在）：

- **系统任务栏与托盘消息代理**：没有代理 `Shell_TrayWnd` 的完整托盘消息流。托盘面板通过 UI Automation 按需列出图标并以通用字形加名称展示，不画真实图标位图，也没有角标、进度或后台变更推送。系统开始菜单与 Tidebar Start 并存，上游 `Theirs` 补偿状态机未接入。
- **系统固定项与磁贴同步**：任务栏固定项存在自有 `taskbar.json`（最多 6 项），Start 固定磁贴与文件夹存在自有 `favorites.json`，均不与 Windows 系统任务栏固定项或系统开始菜单布局同步。Start 磁贴菜单暂不提供重命名输入，应用卸载只跳转系统应用列表而不执行卸载程序。
- **自动更新与自安装执行**：产品界面中的「检查更新」只在你点击按钮后查询 GitHub 最新正式 Release 并打开已确认的项目 Release 页面，不做后台自动检查、不下载二进制、不执行自替换或交接。`src/update_flow.blood` 与 `src/install_flow.blood` 中的替换、交接与安装路径逻辑未接入产品 UI 的自更新流程，也不代表私有仓库已有可下载的 Release。
- **媒体合成动效**：横向闭合媒体胶囊绘制封面与静态本地歌词句（或标题与歌手），尚未接入上游 `Wave` 波形、`Marquee` 跑马灯或 `Verse` 实时合成绘制组件（`src/parts_model.blood` 有纯几何模型，但 `src/media_parts.blood` 只做静态文本布局绘制）。
- **剪贴板、通知与设备细节**：剪贴板历史只在内存中保留（退出或关闭开关即清空），实时捕获尚不自动填充截图标记 `shot` 与验证码来源 `code_from`；Windows 通知读取缺通知按钮回调、协议点击激活与常驻推送会话。蓝牙设备行点击只打开系统蓝牙设置；Wi-Fi 只读系统缓存列表、不主动扫描也不支持输入新密码连接；隐私指示器按周期轮询而非系统事件回调。

## 已实现功能概览

以下能力均能在当前 `src/*.blood` 源码中找到对应实现，但部分功能默认关闭或需你主动授权、配置。默认值依据 [src/prefs.blood](src/prefs.blood)，详见下一节。

- **任务栏与条带布局**：顶、底、左、右四边与左右竖排、浮动面板、三种自动隐藏模式（关闭 / 总是 / 遮挡时）、多显示器显示（默认开启）；岛屿按住拖动换位、悬停图标放大（默认开）、悬停 DWM 实时窗口缩略图预览（默认开）；自有任务栏固定项与运行窗口合并、窗口组菜单与跳转列表；可选「显示桌面」按钮与 AI / GitHub / 壁纸三个附加状态岛屿（默认全部关闭）；触摸长按、滑条与惯性滚动。
- **Start 搜索与固定**：应用模糊与错字容错排序、备用键盘布局重试、系统设置与 System32 工具白名单搜索、计算器、计时与日期算式、网页快捷词与 URL 识别、本机文件搜索（默认开启，优先 Everything IPC，回退 Windows Search 索引和常用文件夹）、首字母跳转、开始菜单一级程序文件夹浏览；自有 6 列固定磁贴网格与磁贴文件夹（拖拽成组、换位、移出，支持 Tab、方向键、Ctrl+方向键、Enter、上下文菜单键与 Esc 导航）；可选最近使用文件与搜索习惯加权（默认关闭）。
- **Quick 快速设置与设备详情**：Wi-Fi 与蓝牙无线电开关、亮度与音量滑条、输出设备切换与每应用音量、带记忆恢复的麦克风总静音、夜间模式、浅深色切换、截图入口、取色复制十六进制值、锁定工作站与系统关机选项；网络、声音、电源、蓝牙详情面板（含蓝牙设备类型与电量显示）。
- **剪贴板历史**（可选，默认关闭）：仅在内存中保存最多 30 条文本、文件或图片，支持「全部 / 图片 / 文本 / 文件」分类、搜索、置顶与取消置顶、清空未置顶项、复制与写回剪贴板（开启选择后粘贴且符合条件时模拟粘贴，Ctrl+Enter 仅复制）、安全链接校验打开、链接二维码预览、图片本地 OCR，以及文本和文件项向外拖出复制。
- **主页、日历、待办、提醒与天气**：周月历、本地待办与自建日程、本地文件或 HTTPS/Webcal 订阅 ICS 导入与会议链接、计时器与日程提前提醒；可配置城市天气与空气质量（Open-Meteo）以及 GitHub 贡献图（需在数据源设置中显式填写城市或用户名后才联网拉取）。
- **媒体控制与歌词**：多播放器枚举与切换、播放暂停与上下曲、进度跳转、主音量与封面、本地 `.lrc` 文件选择与高亮滚动歌词列表；可选在线 LRCLIB 歌词查询（默认关闭，本地 LRC 优先）。
- **窗口切换器与虚拟桌面**：基于 DWM 实时缩略图的窗口切换网格，支持标题筛选、方向键、Tab、数字键与回车切换；虚拟桌面列表、相对切换、新建、关闭与任务视图入口。
- **性能与进程监控**：CPU、内存、磁盘、GPU 负载与显存、网络吞吐采样，进程列表与性能详情面板（CPU / 内存 / 磁盘环与曲线）。
- **托盘图标面板**：通过 UI Automation 枚举可见通知区与溢出区图标，支持左键或右键调用及同快照复用。
- **网络、VPN 与移动热点**：已知配置文件 Wi-Fi 连接与断开、移动热点状态读取与开关、已保存 VPN 配置的连接与断开（通过 WinRT 管理接口）。
- **OCR 与二维码**：对剪贴板图片项做 Windows 本地 OCR 并把识别文本放回暂存区；为剪贴板中的合规链接生成并绘制二维码（暂无独立截图 OCR 流程）。
- **隐私指示**（可选，默认关闭）：状态栏摄像头、麦克风与屏幕共享占用图标，Quick 底栏麦克风占用提示，隐私详情面板可查看占用进程并跳转系统设置。
- **AI 额度本地报告与会话解析**：在用量面板中手动选择本地 JSON / JSONL 报告、会话文件或目录、T3 / OpenCode SQLite 数据库，离线解析 Claude、Codex、OpenRouter 等额度与 T3 Code、GitHub Copilot、OpenCode、Claude、Codex 会话状态（来源列表需手动添加，不自动扫描你的用户目录）；可选会话待处理提醒（默认关闭）；手动点击按钮触发的 Claude / Codex 额度询问（见「隐私与安全默认值」）。
- **外观与多语言**：深色（默认）、浅色或跟随系统主题（默认关），自定义强调色与玻璃不透明度，平稳/回弹动效与动画速度调节；内嵌 16 种界面语言及「跟随系统」选项（默认 `zh-cn` 简体中文，语言代码与资源见 `src/i18n.blood` 和 `res/lang/`）。
- **设置导入导出、引导与检查更新**：设置导出为便携 JSON、导入时保留本机权限相关开关；首次运行三步引导与随时重开；手动点击的 GitHub Release 更新检查与页面打开（私有仓库无公开 Release 或返回 404 时界面会给出说明）。
- **可选任务栏接管与崩溃恢复守护**（可选，默认关闭，需你在设置或引导中显式开启）：运行时隐藏 Explorer 主副任务栏并写入恢复记录，派生脱离主进程的同二进制看护进程（内部 `--guard <pid>`）等待主进程退出后恢复，处理 Explorer 重启后的再隐藏与正常退出恢复；手动异常时可用 `--restore` 强制恢复。

## 隐私与安全默认值

下表默认值均直接读自 [src/prefs.blood](src/prefs.blood) 的 `Prefs` 结构体初始值（第 32–75 行）及相关模块源码：

| 项目 | 配置键 / 机制 | 默认值 | 代码依据 |
|---|---|---|---|
| 深色主题 | `dark` | 开启（`true`） | `src/prefs.blood:32` |
| 跟随系统深浅色 | `system_theme` | 关闭（`false`） | `src/prefs.blood:53` |
| 界面语言 | `ui_language` | `13`（`zh-cn`），可改为 `-1` 跟随系统 | `src/prefs.blood:49-52` |
| 媒体显示与控制 | `media` | 开启（`true`） | `src/prefs.blood:38` |
| 在线歌词（LRCLIB） | `lyrics` | 关闭（`false`） | `src/prefs.blood:39` |
| 剪贴板历史记录 | `stash` | 关闭（`false`） | `src/prefs.blood:40` |
| 跳过疑似密钥或私钥文本 | `skip_secrets` | 开启（`true`） | `src/prefs.blood:41` |
| 选择后粘贴（非 Ctrl 回车模拟粘贴） | `paste` | 开启（`true`，仅剪贴板历史开启时生效） | `src/prefs.blood:67` |
| 替代系统任务栏（任务栏接管） | `takeover` | 关闭（`false`） | `src/prefs.blood:62` |
| 系统全局快捷键钩子 | `shortcuts` | 关闭（`false`） | `src/prefs.blood:61` |
| 悬停窗口预览 | `peek` | 开启（`true`） | `src/prefs.blood:54` |
| 本机文件搜索 | `files` | 开启（`true`） | `src/prefs.blood:56` |
| 搜索习惯学习与排序 | `habits` | 关闭（`false`） | `src/prefs.blood:55` |
| 最近使用文件显示 | `recent` | 关闭（`false`） | `src/prefs.blood:57` |
| Windows 通知中心读取 | `notifications` | 关闭（`false`），开启时由 WinRT 请求访问权限 | `src/prefs.blood:58`、`src/notify.blood` |
| 隐私占用指示器 | `indicators` | 关闭（`false`） | `src/prefs.blood:47` |
| 下载完成提醒 | `downloads` | 关闭（`false`） | `src/prefs.blood:44` |
| 输入语言标记 / 显示桌面按钮 | `language` / `show_desktop` | 均关闭（`false`） | `src/prefs.blood:48,63` |
| 状态栏 AI / GitHub / 壁纸岛 | `bar_ai` / `bar_github` / `bar_wallpaper` | 均关闭（`false`） | `src/prefs.blood:64-66` |
| 所有显示器显示任务栏 | `all_screens` | 开启（`true`） | `src/prefs.blood:59` |

其他默认边界：

- **登录自启默认关闭**：程序启动时不会自行写入 Run 键。只有你点击「登录时启动」开关（`src/startup.blood` 的 `set`）才会写入或删除当前用户 `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` 下专属值 `Tidebar.Blood`（同时同步任务管理器 `StartupApproved` 状态），并受 `src/main.blood:1442-1446` 的非试用模式条件约束。
- **网络请求最小化**：`src/sources.blood:7-9` 中 `city`、`github`、`calendar` 默认均为空字符串，`src/sources.blood:190-195` 只在对应字段非空时发起天气、GitHub 贡献或 ICS 订阅请求。网络层 `src/web.blood` 只请求 `https://` 且拒绝带用户凭据（含 `@`）的 URL。开启在线歌词后才会向 `lrclib.net` 查询歌名与歌手（`src/lyrics.blood:255`、`src/settings.blood:204`）。更新检查不自动联网（`src/update.blood:82-90`）。
- **AI 本地来源需显式选择**：AI 用量与 Agent 会话读取只处理你在用量面板里显式选择的文件、文件夹或 SQLite 数据库路径（`src/agent_copilot_io.blood:7-9`），`agent_paths` 默认为空、会话提醒默认关闭（`src/sources.blood:11-12`），不读取账号凭据文件。外部 Claude / Codex 额度询问只在点击对应询问按钮后运行（`src/ask_wire.blood:6,21`），有 10 分钟冷却限制；在 `--try` 或 `--notice-test` 模式下 `allow_run` 强制为 `false`，不会启动外部 CLI（`src/ask_wire.blood:43`）。
- **剪贴板不落盘**：剪贴板历史只存内存，上限 30 条并受图片字节预算约束，退出程序或关闭 `stash` 开关即清空；`skip_secrets` 默认过滤疑似密钥文本，但不会替你打开 `stash`。
- **设置导入导出保护本机权限项**：导出使用 `Prefs.portable` 清掉计时器、接管、快捷键、下载提醒、通知、剪贴板、习惯学习、模拟粘贴与最近文件等本机选项；导入使用 `Prefs.imported` 保留当前设备的接管、快捷键、通知、剪贴板、跳过密钥等开关与当前计时器（`src/prefs.blood:528-559`）。

## 环境要求与从源码构建

仓库不提交编译产物：`/build/`、`/dist/`、`/outputs/` 等目录都列在 `.gitignore` 中。可直接从 [GitHub Releases](https://github.com/TryWorld2026/tidebar/releases) 下载预发布便携包（见上文下载说明），或按本节从源码自行构建。

**环境要求**：

- Windows 11 x64（交互式桌面会话，用于运行与桌面测试）。
- Blood 编译器命令 `blood`：已在 **Blood 0.0.28** 上构建测试，且 `package.blood` 已声明 `toolchain: "0.0.28"` 固定版本。
- LLVM 工具 `clang`（≥ 16）、`llvm-objcopy`（把 PE 子系统改为 Windows GUI）与 `llvm-rc`（编译图标、清单和版本资源），以及 PowerShell 自带的 .NET `Add-Type`（调用 Win32 `BeginUpdateResourceW` / `UpdateResourceW` 嵌入资源）。以上可执行工具需位于 `PATH`（通常在 `C:\Program Files\LLVM\bin`）。
- Python 3；运行 [tools/smoke.py](tools/smoke.py)（含 `--self-test`）、[tools/reference.py](tools/reference.py) 与 `test_reference.py` 需要 NumPy 与 Pillow。仓库已附带 [`requirements-dev.txt`](requirements-dev.txt)，运行 `python -m pip install -r requirements-dev.txt` 即可安装。

在仓库根目录用 PowerShell 构建：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools/build.ps1
```

[tools/build.ps1](tools/build.ps1) 的执行步骤为：

1. `blood --db build/blood-db build --release -o build/Tidebar-console.exe` 编译 release 可执行文件。
2. `llvm-objcopy --subsystem=windows` 转成 GUI 子系统，并校验 PE 头子系统字段为 `2`（Windows GUI）。
3. 复制为 `dist/Tidebar.exe`，调用 [tools/embed-resources.ps1](tools/embed-resources.ps1)，从 `package.blood` 读取版本号并用 `llvm-rc` 与 Win32 `UpdateResource` 嵌入 [res/smooth.ico](res/smooth.ico)、版本化后的 [res/tidebar.manifest](res/tidebar.manifest) 和版本信息，随后做只读资源自检。
4. 把 `LICENSE`、`LICENSE-Smooth-MIT`、`NOTICE.md`、`UPSTREAM` 复制到 `dist/`。

最终产物为 `dist/Tidebar.exe`（Windows GUI 子系统）。只修改资源或需要单独重嵌资源时，也可执行 `powershell -NoProfile -ExecutionPolicy Bypass -File tools/embed-resources.ps1 -ExePath dist/Tidebar.exe`。

## 运行方式与命令行参数

### 日常使用与数据目录

构建完成后双击 `dist/Tidebar.exe`，或在终端运行：

```powershell
.\dist\Tidebar.exe
```

- **数据目录**：默认是 `%LOCALAPPDATA%\Tidebar-Blood`（若环境变量 `LOCALAPPDATA` 缺失则回退当前目录 `./Tidebar-Blood`）。可用环境变量 `TIDEBAR_HOME` 改到指定目录，代码见 `src/main.blood:30-31`。
- **主要数据文件**：`settings.json`（偏好设置）、`agenda.json`（日程与待办）、`favorites.json`（Start 固定磁贴与文件夹）、`taskbar.json`（任务栏自有固定项）、`sources.json`（天气城市、GitHub 用户名、日历订阅、AI 本地来源列表与提醒开关）；开启 `habits` 后另有 `habits.json`。
- **单实例**：命名互斥体为 `Local\Tidebar.Blood.Overlay`（`src/instance.blood:44`），不按 `TIDEBAR_HOME` 区分。已有实例运行时再次启动 Tidebar，会把请求转发给现有窗口并直接退出：带面板直达参数时打开对应面板，不带参数时默认打开设置；若加 `--quit` 则通知现有实例退出。因此试用 `--try` 前请先退出正在运行的 Tidebar 实例，否则只会唤醒旧实例。
- **首次引导**：正常启动（非 `--try` / `--notice-test`）且数据目录中尚无 `settings.json` 时自动打开三步使用引导（`src/main.blood:662`、`src/welcome.blood:5-8`）。

### 快速试用：`--try`

```powershell
.\dist\Tidebar.exe --try --no-media
```

`--try` 适合先看界面而暂时不动系统外壳，但请注意它的真实代码边界（不是临时配置沙箱）：

- 它设置 `st.trial = true`（`src/main.blood:77`），禁用任务栏接管（即使 `settings.json` 里 `takeover` 为 true 也不接管，且运行中不能开启，`src/main.blood:614,1616`）、全局键盘钩子（`src/shortcuts.blood:93`）、登录自启切换（`src/main.blood:1442`）、首次引导自动弹出与完成引导写盘（`src/main.blood:662,1542`）、启动时恢复已保存的 AI 来源扫描（`src/main.blood:721`）以及在线歌词联网（`src/main.blood:271` 的 `hands_off`），并在设置与引导页隐藏任务栏、快捷键、登录启动与壁纸开关（`src/settings.blood:155,186-188`、`src/welcome.blood:56-58`）。
- **它不创建临时配置目录，退出时也不清理任何目录**：仍读取并沿用默认 `dir`（或你指定的 `TIDEBAR_HOME`）下的现有 `settings.json` 等文件。
- **`--try` 仍会保存你主动修改的数据**：偏好变更时会写回 `settings.json`（`src/main.blood:1677` 只排除了 `notice_test`）；修改任务栏固定、Start 固定磁贴、日程待办或数据源时也会照常写入 `taskbar.json`、`favorites.json`、`agenda.json`、`sources.json`（`src/dock.blood:50`、`src/start_pin_view.blood:150`、`src/edit.blood:96`、`src/sources.blood:115`）。

想要**完全不碰真实配置目录**的隔离试用，请同时指定一个临时 `TIDEBAR_HOME`，退出后手动删除该目录：

```powershell
$env:TIDEBAR_HOME = Join-Path $env:TEMP ('tidebar-try-' + [guid]::NewGuid().ToString('N'))
.\dist\Tidebar.exe --try --no-media
# 退出 Tidebar 后清理临时目录：
Remove-Item -LiteralPath $env:TIDEBAR_HOME -Recurse -Force
Remove-Item Env:TIDEBAR_HOME
```

### CLI 参数清单

下表参数均已在 `src/main.blood`、`src/instance.blood`、`src/shellbar.blood`、`src/render.blood`、`src/layers.blood` 与 `src/notices.blood` 中核对：

| 参数 | 行为说明 | 代码依据 |
|---|---|---|
| `--version` | 打印 `Tidebar 0.3.0` 版本行并返回 0（优先写 stdout；写失败回退 stderr 并返回 1）。只要在参数中出现即生效，且优先于 `--help` 判断。 | `src/main.blood:10-15,43-50` |
| `--help`、首参 `-h`、首参 `/?` | 打印用法文本并返回 0（优先写 stdout；写失败回退 stderr 并返回 1）。 | `src/main.blood:16-21,43-50` |
| `--try` | 进入试用模式：不接管任务栏、不装全局键盘钩子、不改登录自启、不跑在线歌词与启动时 AI 来源恢复，但仍使用并可能写入当前数据目录。 | `src/main.blood:77,614,662,721,1442,1616`、`src/shortcuts.blood:93` |
| `--no-media` | 本次运行关闭媒体显示与控制（`allow_media = false`），不改磁盘上 `prefs.media` 默认值。 | `src/main.blood:79` |
| `--no-anim` | 本次运行强制减少动画（直接呈现展开和收起后的状态）。 | `src/main.blood:61-63` |
| `--light` | 本次启动强制浅色外观，覆盖深色偏好与跟随系统主题。 | `src/main.blood:77,612` |
| `--diagnostics` | 窗口就绪后向 stderr 输出一行 `Ready <宽>x<高> DPI <DPI>`。 | `src/main.blood:638` |
| `--notice-test` | 本地弹出演示通知卡与 20 秒倒计时胶囊预览（无需系统通知权限），同时进入 `trial` 模式并跳过 `settings.json` 保存。建议按帮助文本写成 `--try --notice-test`。 | `src/main.blood:77,608-609,1677`、`src/notices.blood:317-325` |
| `--quit` | 若已有实例运行，向现有窗口发送 `WM_CLOSE` 并最多等待 10 秒退出；若无实例运行则直接返回，不启动新窗口。 | `src/instance.blood:41-53,66-75` |
| 21 个面板直达参数（见下） | 启动后直接打开指定面板；若已有实例在运行，则转发给现有实例打开该面板并退出当前进程。同时给多个时按代码内部固定数组顺序取第一个匹配项。 | `src/instance.blood:33-37`、`src/main.blood:661`、`src/instance.blood:76-79` |
| `--restore`（须为首参） | 按当前数据目录（`TIDEBAR_HOME` 或默认目录）中保存的恢复记录，强制恢复 Explorer 任务栏并返回 0。若接管时自定义了 `TIDEBAR_HOME`，恢复时也需设同一个目录。 | `src/shellbar.blood:191-196,577-586`、`src/main.blood:30-32` |
| `--guard <pid>` / `--watch <pid>`（内部参数，须为首参） | 两者等价：校验十进制非零且不等于自身的 PID，打开进程句柄等待其退出后按记录恢复任务栏。参数非法或 PID 非法时返回退出码 `2`。由任务栏接管自动派生，日常无需手动调用。 | `src/shellbar.blood:99,191-200,533-586` |
| `--render ...`（须为首参） | 在获取单实例锁和创建桌面窗口之前做离屏夹具绘制，不读取用户设置或剪贴板。格式见下一小节。 | `src/main.blood:22-28`、`src/render.blood:1-3,534-615` |

21 个面板直达参数（`src/instance.blood:34`）：

`--home`、`--start`、`--quick`、`--switcher`、`--clips`、`--settings`、`--audio`、`--power`、`--tray`、`--tools`、`--weather`、`--github`、`--network`、`--bluetooth`、`--players`、`--desks`、`--layouts`、`--performance`、`--welcome`、`--privacy`、`--usage`。

### 离屏渲染：`--render`

`--render` 只在第一个参数位置识别（`args[0]`），输出 PNG，不启动桌面窗口。

普通静态视图：

```powershell
.\dist\Tidebar.exe --render <view> <out.png> [light] [12h] [scale=1.5] [accent=#7aa2f7] [framed]
```

- `<view>` 省略时默认为 `bar`，`<out.png>` 省略时默认为 `out.png`（`src/render.blood:535-536`）。
- 支持视图（`src/render.blood:49-73`）：`bar`、`home`、`player`、`todos`、`month`、`quick`、`start`、`search`、`calc`、`letters`、`clips`、`menu`、`menu-bar`、`tools`、`welcome0` / `welcome1` / `welcome2`（`welcome` 同 `welcome0`）、`settings` 及 `settings-look` / `settings-bar` / `settings-home` / `settings-layout` / `settings-system` / `settings-feeds` / `settings-search` / `settings-about`、`widget-cpu`（`performance` 同）、`widget-memory`、`widget-disk`、`privacy`、`usage`、`network`（`wifi` 同）、`bluetooth`、`desks`、`layouts`、`switcher`。
- 通知卡片与胶囊专用视图：`notice`（在壁纸背景上同时绘制通知卡与胶囊）、`notice-card`（仅卡片）、`notice-pill`（仅胶囊）（`src/notices.blood:437-525`）。这三个视图同样支持 `light`、`scale=`、`accent=` 和语言代码。
- 修饰参数：默认深色、24 小时制、`scale=1.0`；`light` 切浅色，`12h` 切 12 小时制；`scale=` 有效范围 `0.25..4.0`；`accent=` 接受颜色解析器支持的色值（如 `#7aa2f7`）。非法 `scale=` / `accent=`、未知视图、空路径或长度 ≥ 3840 字符的路径都会报错并由 `main` 返回退出码 `1`（`src/render.blood:545-568`、`src/main.blood:23-27`）。
- `framed` 或任意受支持的裸语言代码（`en`、`cs`、`de`、`es`、`fr`、`it`、`hu`、`pl`、`pt`、`vi`、`tr`、`ru`、`ja`、`zh-cn`、`zh-tw`、`ko`）会启用壁纸加玻璃复合背景输出（`src/render.blood:617-622`、`src/layers.blood:43-48`）。语言参数（裸代码或 `lang=<code>`）已通过 `panel_localized` 设置 `lang_idx` 并**会切换渲染出的界面语言**（`src/render.blood:438-448,539-541,613`），默认不传时为 `zh-cn`。
- 非 `framed` 的 `bar` 还支持 `bar-islands` 或 `bar-islands=ai,github,wallpaper`（逗号或加号分隔，接受 `ai`、`github`/`gh`、`wallpaper`）开启附加岛屿（`src/render.blood:557-566`）。

透明图层批量导出（用于图层像素与几何对照）：

```powershell
.\dist\Tidebar.exe --render layers <输出目录> <部件...> [light] [12h] [scale=1.5] [accent=#7aa2f7]
```

- 输出各部件透明 PNG 与 `layers.json`（含 `palette`、`file`、`at`、`radius`、`windows`、`spots` 等字段）。`<部件...>` 为空时只写含调色板的 `layers.json`；未知部件名会向 stderr 报 `unknown view: <名称>` 并继续处理其余部件（`src/render.blood:579-582`、`src/layers.blood:51-60`）。
- 常用部件：`bar`（默认开启三个附加岛并使用示例混排）、`bar:legacy`（或 `bar:none`，仅传统六岛）、`bar:all`、`bar:ai,github`（冒号后子集，逗号或加号分隔）、`pill-volume:<0..1>`、`pill-timer:<秒>`、`search:<关键词>`、`switcher:<序号>`，或上述静态视图名。注意筛选部件时会跳过含 `=` 的参数和裸语言代码，开启附加岛请用 `bar` 或 `bar:all` 等写法，不要裸写 `bar-islands`（`src/layers.blood:51-82`）。

## 测试与验收脚本

所有命令都在仓库根目录运行。`blood test` 与 `test_reference.py` 属于离线测试；`smoke.py` 的桌面模式和 `bench.py` 需要真实交互桌面并会弹出窗口。

### Blood 单元与模块测试

使用 Blood 默认引擎与 `native` 原生引擎各跑一次：

```powershell
blood --all-errors test
blood --all-errors test --engine native
```

模块测试位于 `src/*_tests.blood`（由 Blood 测试机制自动发现），部分模块也把测试内嵌在源文件尾部（例如 `src/mixer.blood`）。如需指定独立数据库目录，可按 [PORT.md](PORT.md) 的方式附加 `--db build/blood-db`。

### 冒烟测试 `tools/smoke.py`

脚本依赖 Python 和 Pillow（顶部直接导入 `PIL`）。

离线逻辑自检（不打开窗口、不截屏、不启动可执行文件，`tools/smoke.py:1472,1698-1703`）：

```powershell
python -X utf8 tools/smoke.py --self-test
```

桌面 UIA / 像素冒烟（需要真实交互桌面）：

```powershell
python -X utf8 tools/smoke.py --exe dist/Tidebar.exe --out outputs/smoke
```

- `--exe` 与 `--out` 在非 `--self-test` 模式下都必填（`tools/smoke.py:1688-1689,1704-1705`），另有 `--timeout`（默认 20 秒）和连续动效采样帧数参数可调。
- 隔离方式：脚本在测试专用条纹背景板上运行，仅以 `--try --diagnostics --no-media` 启动 `--exe` 指定的二进制，传入合成 `USERNAME` 和新建的临时 `TIDEBAR_HOME`，截图严格限制在背景板客户区内（`tools/smoke.py:22-34,1021-1031`）。
- 前置保护：若桌面已存在 `Tidebar.Blood.Overlay` 窗口，脚本会在预检阶段中止并返回退出码 `2`，不会触碰已有实例；结束时只向自己启动的子进程窗口发送 `WM_CLOSE`（`tools/smoke.py:35-41`）。输出目录 `outputs/` 已被 `.gitignore` 忽略。

### 参考脚本单元测试

```powershell
python -X utf8 -m unittest discover -s tools -p test_reference.py
```

对应测试文件为 [tools/test_reference.py](tools/test_reference.py)。

### 离屏渲染对照 `tools/reference.py`

[tools/reference.py](tools/reference.py) 只以 `--render` 模式调用参考程序和候选程序（不启动桌面模式、不访问网络，`tools/reference.py:10-34`），用于导出基线并做像素、区域几何和图层对照。子命令为必填的 `export` 和 `compare`（`tools/reference.py:1405-1433`）：

```powershell
# 1. 用上游 Smooth.exe 导出基线（--smoke 选 6 个场景的冒烟子集；去掉 --smoke 默认是 6 场景 x 2 主题 x 3 语言 x 4 缩放共 144 例）
python -X utf8 tools/reference.py export --exe <Smooth.exe 路径> --out build/reference --smoke

# 2. 用 Tidebar 候选二进制与基线对比（--candidate-exe 与 --candidate-dir 二选一且必填）
python -X utf8 tools/reference.py compare --reference build/reference --candidate-exe dist/Tidebar.exe --out build/compare --smoke
```

`--exe` 也可传夹具 `.py` 脚本（用 `sys.executable` 运行），省略时查找环境变量 `SMOOTH_REFERENCE_EXE` 或同级目录 `../smooth/target/release/smooth.exe`（`tools/reference.py:32-34,1408`）。选择参数还包括 `--scenes`、`--themes`、`--langs`、`--scales`、`--layer-scenes`（`export` / `compare`）与 `--skip-layers`；`compare` 的容差和阈值参数如 `--pixel-tol`、`--max-diff-ratio`、`--geom-tol` 等见脚本 `--help`。退出码约定：0 通过，1 不匹配或失败，2 参数或配置错误。

### 实机资源对照 `tools/bench.py`

[tools/bench.py](tools/bench.py) 在同一桌面上顺序测量 `--try` 模式下的启动就绪时间、空闲 CPU 占用、内存工作集和退出耗时：

```powershell
python -X utf8 tools/bench.py --exe dist/Tidebar.exe --smooth <Smooth.exe 路径> --rounds 3 --out outputs/bench.json
```

- 参数：`--exe`（默认 `dist/Tidebar.exe`）、`--smooth`（可选，提供后一起对比）、`--rounds`（默认 `3`，必须为正整数）、`--out`（默认 `outputs/bench.json`）（`tools/bench.py:116-124`）。
- **运行条件与注意**：需要真实交互桌面（直接复用 `smoke.py` 的 Win32 窗口接口）。脚本每次以隔离临时 `TIDEBAR_HOME` 和 `--try` 启动程序窗口，采样后调用 `--quit` 关闭（`tools/bench.py:77-113`）。开始前桌面不能已有运行中的 Tidebar 或 Smooth 实例，否则直接报错（`tools/bench.py:78-79`）。
- **基准期间不要并行运行其他编译、构建或重型任务**：CPU 采样与就绪时间会受到争用干扰，并行写 `dist/Tidebar.exe` 也会冲突。该脚本只反映本机本次采样条件，不能据此宣称固定倍数的性能提升。

## 仓库结构与开发协作

- [package.blood](package.blood)：Blood 包定义，声明包名 `tidebar`、版本 `0.3.0`、入口 `tidebar.main.main`，以及 Win32 / WinRT / D2D / COM / winsqlite3 等 FFI 符号与链接库列表。
- `src/*.blood`：按功能划分的 Blood 源码模块（命名空间多为 `tidebar.<模块>` 或集中在主命名空间的界面模块）。`*_tests.blood` 为模块测试文件，Blood 测试命令会自动发现并执行；部分测试内嵌在对应源文件中。
- `res/`：资源目录。`res/lang/` 下有 16 个界面语言资源文件（`cs`、`de`、`en`、`es`、`fr`、`hu`、`it`、`ja`、`ko`、`pl`、`pt`、`ru`、`tr`、`vi`、`zh-cn`、`zh-tw` 对应的 `.txt`），`tools/pack_languages.py` 用于语言资源打包；`smooth.ico` 为沿用上游的应用图标；`tidebar.manifest` 为 Windows 应用清单（`asInvoker`、PerMonitorV2、longPathAware）。
- `tools/`：构建与测试脚本目录，包含 `build.ps1`、`embed-resources.ps1`、`smoke.py`、`reference.py`、`bench.py`、`test_reference.py`、`pack_languages.py`。
- [PORT.md](PORT.md)：上游 139 个模块的逐文件移植矩阵、已核对的差异与已知缺口。
- [UPSTREAM](UPSTREAM)：上游仓库 URL 与固定提交哈希（两行纯文本）。
- [NOTICE.md](NOTICE.md)、[LICENSE](LICENSE)、[LICENSE-Smooth-MIT](LICENSE-Smooth-MIT)：版权归属与许可证文本。

开发协作约定：

1. 在独立分支或独立 Git 工作树中开发，避免多个任务同时改动同一工作目录。
2. 改动完成后先跑与改动相关的离线测试（Blood 双引擎测试、`unittest` 等），涉及界面布局或外壳行为的改动在具备真实桌面条件时补跑冒烟或渲染对照，并把实机验证范围如实写进 PR 说明。
3. 由未参与该部分实现的复核者独立检查差异和关键路径，确认后通过 Pull Request 合入 `main`。
4. 公开仓库 [https://github.com/TryWorld2026/tidebar](https://github.com/TryWorld2026/tidebar) 欢迎贡献：请从最新 `main` 切分支并通过 Pull Request 合入，遵守 [CONTRIBUTING.md](CONTRIBUTING.md) 与 [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)。

## Blood 生态与安全检查

- 项目使用 [Blood](https://github.com/anomalyco/blood)（[blood-lang.org](https://blood-lang.org)）编写，`package.blood` 固定 `toolchain: "0.0.28"`，`package.lock` 记录当前零外部 Blood 包依赖。
- 根目录 [`blood-resource.json`](blood-resource.json) 提供 Blood 生态目录所需的机器可读元数据（遵循 Blood Resource Manifest v1.2.0）。
- CI（`.github/workflows/ci.yml`）在 Windows 上运行 `blood check --frozen`、双引擎 `blood test`、Python 离线自检与构建/离屏渲染冒烟；[`blood-scan.yml`](.github/workflows/blood-scan.yml) 使用 HOL [`blood-scanner`](https://github.com/hashgraph-online/blood-scanner) 做静态安全扫描并向 HOL 上报结果（仅路径、行号与规则结果，不含源码内容）。
- Tidebar 是社区移植项目，与 Blood 官方（Anomaly）无隶属关系。Blood 目前处于预发布阶段（`0.0.x`），请按预发布软件对待。

## 许可证与相关链接

- Tidebar 与 Smooth 主体按 **GPL-3.0-only** 分发，完整条款见 [LICENSE](LICENSE)，归属说明见 [NOTICE.md](NOTICE.md)。
- 上游 Smooth 的 motion、shapes 与 compose 组件以 MIT OR Apache-2.0 提供，其中 MIT 许可证声明收录于 [LICENSE-Smooth-MIT](LICENSE-Smooth-MIT)（`Copyright (c) 2026 Smooth contributors`）。
- 应用图标 [res/smooth.ico](res/smooth.ico) 逐字节沿用上游图标，按上游 GPL-3.0-only 资源处理（见 [tools/embed-resources.ps1](tools/embed-resources.ps1) 头部注释）。

常用相对链接汇总：

- 移植状态与上游信息：[PORT.md](PORT.md)、[UPSTREAM](UPSTREAM)、[NOTICE.md](NOTICE.md)
- 许可证：[LICENSE](LICENSE)、[LICENSE-Smooth-MIT](LICENSE-Smooth-MIT)
- 包与构建脚本：[package.blood](package.blood)、[tools/build.ps1](tools/build.ps1)、[tools/embed-resources.ps1](tools/embed-resources.ps1)
- 资源与偏好默认值：[res/tidebar.manifest](res/tidebar.manifest)、[res/lang/](res/lang/)、[src/prefs.blood](src/prefs.blood)、[src/main.blood](src/main.blood)
- 测试与验收工具：[tools/smoke.py](tools/smoke.py)、[tools/reference.py](tools/reference.py)、[tools/bench.py](tools/bench.py)、[tools/test_reference.py](tools/test_reference.py)
