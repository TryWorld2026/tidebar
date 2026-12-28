# Tidebar

<p>
  <b>Windows 11 液态玻璃 Dock · 用 Blood 语言写的桌面外壳</b><br/>
  把 Smooth 的玻璃质感与可打断弹簧、现代聚合面板，与任务栏级的窗口管理装在一起。
</p>

<p>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-blue.svg"></a>
  <img alt="Platform" src="https://img.shields.io/badge/platform-Windows%2011-0078D6">
  <img alt="Language" src="https://img.shields.io/badge/core-Blood%200.0.25-8B5CF6">
  <img alt="Native" src="https://img.shields.io/badge/shim-C%2B%2B20%20%C2%B7%20WinRT-555555">
</p>

[English](README.md) · [功能规格与状态](docs/PRD-STATUS.md) · [PRD](docs/PRD.md) · [Smooth 对标拆解](docs/SMOOTH-PARITY.md) · [质感 Token 规范](docs/QUALITY-TOKENS.md)

![Tidebar 面板弹簧动效](docs/verify/showcase/panel-spring.gif)

*真实运行中的 `dist/tidebar.exe` 录制（未修图）：面板从 Dock 锚点弹簧展开、收回，可随时打断。玻璃里的模糊来自 Windows Acrylic 对后方内容的实时模糊，不是静态图片。*

| LiquidGlass（默认） | CalmGlass（Smooth 原生色板） | Blood（暗红液态） |
| --- | --- | --- |
| ![LiquidGlass](docs/verify/m0/liquid-rest.png) | ![CalmGlass](docs/verify/m0/calm-rest.png) | ![Blood](docs/verify/m0/blood-rest.png) |

---

## 为什么是 Tidebar

Tidebar 的核心逻辑（布局、命中、弹簧、调色板、主题 token、面板状态机、窗口策略）全部用新兴的 **Blood** 语言编写，C++20 只保留一层很薄的 Win32 / DWM / WinRT Compositor / Direct2D 宿主：

- **像玻璃，不像贴图**：`user32` Acrylic（`SWCA`）实时模糊同级窗口，`WinRT Composition` 为每块岛建立独立阴影 / 圆角裁剪 / 渐变 tint / 高光 rim 视觉树。所有形状共享一组几何参数，移动时不分家。
- **动起来顺手**：面板从 bar 边缘锚点用弹簧展开、收回绝不过冲、中途切换面板直接重定向不闪回；玻璃岛 hover 抬升；`--no-anim` 或系统关闭动画时全部立即到位。
- **信息密度高但不乱**：内存圆环 + CPU 滚动柱形折线独立成系统信息胶囊；开始菜单画真实应用图标并聚合算式/单位换算/设置深链/网址/文件搜索；Home 聚合音乐、计时、待办、剪贴板、日程与周历。
- **敢替换，也可共存**：默认与 Windows 任务栏共存（不抢 Win 键以外的系统面板除非用户触发）；自研生存状态机 / 恢复记录模块已配单测，用于后续完整的任务栏接管与守护闭环。
- **MIT 开源、边界清楚**：借鉴 Smooth 的 `motion` / `shapes` / `compose`（MIT / Apache-2.0，已署名），参考 blood-bar 的功能清单（GPL-3.0，仅作行为对标，不复制代码）。详见 [第三方声明](THIRD-PARTY-NOTICES.md)。

## 功能亮点

### 玻璃 Dock 与窗口管理
- **多岛布局**：应用岛、时钟胶囊、显示桌面按钮、系统信息胶囊、溢出岛各自独立成玻璃胶囊，16 DIP 间隙与岛外区域点击穿透。
- **窗口分组与操作**：按 AppUserModelID（回退 exe 路径）分组；左键激活 / 再点最小化；中键新建实例（可配为关闭 / 组内切换）；滚轮切换组内窗口；`Win` 单击打开开始菜单、`Win+V` 打开剪贴板。
- **悬停实时预览**：DWM 实时缩略图卡片（多窗口网格）、逐卡关闭、卡片工具栏**层叠 / 并排 / 3×2 网格 / 象限**快速排布、缩略图按住拖动窗口、拖动中 `Esc` 恢复原矩形。
- **固定与个性化**：固定到 Bar（无窗口时保留可点击启动的幽灵槽）、首启导入 Windows 任务栏 pins、跨槽拖拽重排与弹簧让位、隐藏应用与一键恢复、自定义图标（`.ico / .png / .exe / .dll`，系统对话框选图与重置）。
- **状态反馈**：多窗口计数角标、启动弹跳直到窗口出现、关注请求（`HSHELL_FLASH`）琥珀高亮、右键完整菜单（以管理员运行、所有窗口子菜单、结束任务确认框、系统属性页）。
- **停靠与自动隐藏**：底部 / 顶部、4 档尺寸、整条 bar 水平拖动持久化、三态自动隐藏（从不 / 最大化时智能隐藏 / 始终隐藏为 3 DIP 玻璃细线，触边缘弹回）。

### Smooth 对标的交互与面板
- **面板弹簧与玻璃质感**：面板从 bar 锚点弹簧生长与收回（内容按最终矩形绘制、圆角 body clip 逐帧露出），岛 hover 抬升弹簧；三种预设色板 + Live / Wallpaper / Solid 三材质 + 5 档玻璃强度 + 壁纸取色强调色。
- **Home 聚合面板（600×560）**：时段问候语 + 大号时钟、GSMTC 音乐卡（封面占位、进度与时间、矢量播放控制）、计时/专注芯片行、连续轨道分段标签（剪贴板 / 待办 / 日程）、带按钮座的周历条、今日议程行与底部添加栏。
- **开始菜单与聚合搜索**：真实 exe 快捷方式图标、搜索框放大镜与闪烁光标、模糊评分排序、`= 算式`、长度/质量/温度/数据/速度/单位换算、`ms-settings:` 深链、URL、本地文件搜索、键帽提示页脚。
- **快捷设置**：2×2 圆盘图标磁贴（Wi-Fi 信息、蓝牙开关、电源计划循环、剪贴板跳转）、**点击轨道任意位置直接设值**的胶囊音量/亮度滑条（亮度在支持 DDC/CI 的机器显示）、功能小宫格（截图 / 计时 / 静音 / 设置）、矢量电池页脚；硬件读数内置 ~1s 缓存，开关面板顺滑不卡帧。
- **双栏剪贴板（720×500）**：顶部搜索 + 四段连续过滤轨道（全部/图片/文本/文件），左侧 `固定 / 最近` 分组列表（**纯色条目直接画色块**、链接链环图标、文件/相框/`Aa` 图标座、pin 与 × 删除按钮），右侧详情预览卡（色值与 RGB、URL、自动折行预览 + 主复制按钮），底部键帽提示。文本历史只存内存，支持上限与固定逻辑。
- **系统托盘面板**：基于 Windows UI Automation 的**零注入托盘镜像**（只按结构识别 `Shell_TrayWnd` 与溢出窗口按钮，不 hook Explorer），网格磁贴展示，点击先收起面板再通过 UIA `Invoke` 真实激活原托盘图标。
- **通知中心面板**：使用 WinRT `UserNotificationListener` 读取系统 Action Center 通知（应用名、标题、正文、时间），显示真实相对时间、清除单条 / 清除全部；权限未授予时提供明确「授权 / 打开系统通知设置」引导；通知正文仅驻留内存、绝不落盘或写日志。
- **Alt+Tab 实时切换器**：DWM 实时缩略图网格，按住 Alt 连按循环、Shift 反向、方向键网格移动、数字键直跳、打字过滤窗口标题、`Delete` 关闭窗口且保持打开、松开 Alt / Enter 确认、`Esc` 取消还原。
- **其余面板**：计时器 / 番茄钟、媒体控制（GSMTC + WASAPI 峰值波形）、AI 用量（Claude Code / Codex / T3 本地数据圆环与预测）、截图遮罩（全屏选区、窗口识别、4x 放大镜）、设置面板（16 语言表、壁纸下一张、开机自启注册表开关）。

## 画廊

| Home 聚合面板 | 快捷设置（滑条直点） |
| --- | --- |
| ![Home](docs/verify/showcase/home-panel.png) | ![Quick](docs/verify/showcase/quick-panel.png) |
| **开始菜单（真实图标 + 搜索）** | **双栏剪贴板（色块 / 预览）** |
| ![Start](docs/verify/showcase/start-panel.png) | ![Clipboard](docs/verify/showcase/clipboard-panel.png) |
| **Alt+Tab 实时缩略图** | **系统托盘面板（UIA 镜像）** |
| ![Alt+Tab](docs/verify/showcase/alt-tab.png) | ![Tray](docs/verify/m2/tray-panel.png) |
| **通知中心（WinRT 监听）** | **媒体 / AI 用量** |
| ![Notify](docs/verify/m2/notify-panel.png) | ![Media](docs/verify/showcase/media-panel.png) |

![Dock 悬停放大与实时预览巡演](docs/verify/showcase/tidebar-showcase.gif)

## 快速开始

### 环境要求
- Windows 11（建议 22H2 及以上；已在 2560×1600 @ 150% DPI 与 1707×1067 逻辑分辨率实测）
- **Blood 工具链 `0.0.25+`**（`blood` 在 PATH 上）
- MSVC 2022 Build Tools + Windows 10/11 SDK（Blood 调用其 clang 编译 `win/*.cpp`；运行时只依赖 Windows 自带 DLL，不需要安装 VC++ Redist）

### 构建、测试、运行

```powershell
blood check                        # 全仓类型/能力检查
blood test                         # 纯逻辑单元测试（482/482 实测通过）
blood build -o dist/tidebar.exe    # 构建可执行文件（先结束正在运行的 tidebar.exe）

./dist/tidebar.exe                 # LiquidGlass 深色（默认）
./dist/tidebar.exe --light         # 浅色玻璃
./dist/tidebar.exe --preset=1      # CalmGlass（Smooth 原生色板，低饱和深烟色玻璃）
./dist/tidebar.exe --preset=2      # Blood（暗红玻璃预设）
```

> 构建前请先关闭旧的 `dist/tidebar.exe`（`taskkill /F /IM tidebar.exe`），否则 Windows 锁定 exe 会报 `Permission denied`。单实例 Mutex 保证同时只跑一份。

### 常用参数

| 参数 | 作用 |
| --- | --- |
| `--preset=0..2` | 0 LiquidGlass（默认）/ 1 CalmGlass / 2 Blood |
| `--material=live\|wallpaper\|solid` | 玻璃底材质：实时模糊 / 壁纸模糊 / 纯色 |
| `--strength=low\|mid\|high` | 玻璃浓度（也可在右键菜单选 35%–92% 五档） |
| `--accent=auto\|indigo\|windows` / `--accent-color=#RRGGBB` | 强调色来源（壁纸取色 / 靛蓝 / Windows 色 / 自定义色值） |
| `--motion=springy\|calm` / `--speed=fast\|normal\|slow` | 弹簧手感与速度档 |
| `--no-anim` | 禁用弹簧动画（系统「显示动画效果」关闭时也会自动直达） |
| `--top` / `--bottom`、`--size=0..3`、`--autohide=never\|smart\|always` | 停靠位置、尺寸档与自动隐藏三态 |
| `--sys` / `--no-sys`、`--clock` / `--no-clock`、`--apps` / `--no-apps` | 系统信息胶囊 / 时钟 / 应用岛开关 |
| `--reset` | 本次启动忽略已保存 `settings.json`（不删除存档） |

设置持久化在 `%APPDATA%\Tidebar\settings.json`（原子写入，损坏自动隔离为 `.corrupt` 并恢复默认值，文件热重载约 600ms 生效）。

### 日常使用

- **右键 Dock**：打开 Dock 菜单 →「面板与工具」里有全部 **11 个面板/工具**；也可在这里切换预设、材质、外观、自动隐藏、尺寸、圆角、图标间距、动效、玻璃强度、强调色、显示项、恢复隐藏应用与退出。
- **开始菜单**：单击 `Win` 键（默认阈值内未组合其它键）或 Dock 菜单打开；输入即搜，`Enter` 启动，`Esc` 关闭。
- **剪贴板历史**：`Win+V` 或菜单打开；列表中选中项复制回剪贴板，`Enter` 复制并关闭。
- **Alt+Tab**：按住 `Alt` 连按 `Tab` 呼出实时缩略图切换器；打字过滤，`Delete` 关窗，松开 `Alt` 切换。

## 架构

```mermaid
flowchart LR
    subgraph Blood["Blood 逻辑与状态 (src/*.blood)"]
        M["main.blood<br/>事件循环 · 输入策略 · 绘制编排"]
        L["layout.blood / physics.blood<br/>胶囊几何 · 步进弹簧"]
        MO["motion.blood / pill.blood<br/>解析解弹簧 · carrier · bloom/hop · 胶囊状态机"]
        P["palette.blood / settings.blood<br/>HSL/对比度 · 壁纸调色板 · 原子持久化"]
        SW["switcher.blood<br/>Alt+Tab 模型与过滤"]
        PN["panel_*.blood (11 个面板)<br/>home / start / quick / clipboard / tray / notify ..."]
        D["notes · timer · calendar · media<br/>clipboard · search · ai_usage · survival · i18n"]
        B["bridge.blood + *_bridge.blood<br/>extern service FFI 声明"]
        M --> L & MO & P & SW & PN & D --> B
    end
    subgraph Native["C++20 薄原生层 (win/*.cpp)"]
        CH["comp_host.cpp<br/>HWND · SWCA Acrylic · Composition 视觉树 · 菜单/对话框"]
        CT["content.cpp<br/>D2D 图元/文字 · 图标/启动图标位图缓存"]
        WE["win_enum.cpp<br/>EnumWindows · AUMID · DWM 缩略图 · 快速排布"]
        TR["tray_host.cpp<br/>UIA 托盘镜像 (零注入)"]
        NT["notify_host.cpp<br/>WinRT UserNotificationListener"]
        SX["sys_ext.cpp · media.cpp · launcher.cpp<br/>硬件读缓存 · GSMTC · 快捷方式与图标"]
        CH --- CT & WE & TR & NT & SX
    end
    B -- 'extern "C" tb_*' --> Native
```

**职责边界**：Blood 管一切可单测的决定（几何、命中、弹簧、配色、过滤、状态机、设置迁移），C++ 只调 Win32/DWM/WinRT/D2D。FFI 铁律：字符串以 `std.ffi.CStr` 的 `(ptr_addr, byte_len)` 传递，`[T]` 展开为 `(ptr, len)`，非 `move` 结构体按 `const S*` 传。所有 C++ 静态链接 MSVC CRT，PE 导入表中**没有** `VCRUNTIME140*` / `MSVCP140*`。

## 验证与质量门禁

| 检查 | 命令 | 说明 |
| --- | --- | --- |
| 类型 / 能力检查 | `blood check` | 全仓通过 |
| 纯逻辑单测 | `blood test` | 覆盖弹簧、布局、面板几何、过滤、持久化、`.ics` RRULE、剪贴板、运动曲线等 |
| M0 硬门禁（19 项） | `python tools/tests/m0_gate.py` | 子套件 + 许可 + PE 导入 + 单实例 + 200 次岛重建零 GDI/USER 泄漏 + 三预设像素 |
| 面板回归 | `python tools/verify-panels.py`、`tools/verify-wave2-panels.py` | 11 个面板打开尺寸/内容/交互/关闭 |
| 面板弹簧与抬升 | `python tools/verify-panel-motion.py` | 开/关中间态几何、过冲收敛、`--no-anim` 直达、岛抬升 |
| 专项黑盒 | `tools/verify-{taskbar,x01,a06,a05-overflow,x02,a04-badge,motion,accent,palette,strength,sysinfo,switcher,startmenu,tray,notify}.py` | 真实 exe 驱动 dummy 窗口与系统 API |
| 展示采集 | `python tools/capture-showcase.py` | 自动备份/恢复配置、隔离桌面背景、截图与 GIF |
| 合规检查 | `python tools/check-license.py`、`python tools/check-prd-coverage.py` | 库依赖白名单与 50 个 PRD ID 1:1 追踪 |

> **实机验证环境提示**：门禁用真实窗口与像素采样。运行 `m0_gate.py` 或取色类 `verify-*` 时，请最小化其它覆盖桌面测试区域的窗口（例如最大化的 IDE/浏览器/Orca 主窗口），避免遮挡 dummy 条纹或抢走鼠标点击；提交前 `docs/verify/gate-runs.json` 与日志保存在 `docs/verify/`。

## 路线图与诚实边界

PRD 共 **50 个一级功能 ID**，当前登记状态：**2 已完成 · 35 进行中 · 13 未开始**（详见 [`docs/PRD-STATUS.md`](docs/PRD-STATUS.md)，每行附代码文件、测试脚本与截图证据）。本仓库坚持「做完了什么就写什么」，下列事项**尚未完成或仍在完善**：

- **已完成状态行**：A-02（弹簧引擎与空闲 CPU 门禁）、X-01（应用右键菜单 / 自定义图标 / 隐藏 / 结束任务确认 / 属性 / 启动弹跳 / 琥珀提醒）。其它行均为部分落地、持续补齐验收中。
- **已写好模块但尚未接入主程序 UI 的**：`motion.blood` / `pill.blood` 的中央胶囊常驻形态（C-01）、`i18n.blood` 16 语言文案到菜单/面板的全面接线（G-03）、`survival.blood` 的 `--guard / --trial / --restore` 与隐藏任务栏主流程（A-03 / X-11）。**这些在主程序里暂未生效，请勿当作已交付能力。**
- **系统级能力边界**：
  - 托盘面板 v1 用图标首字母/颜色圆标展示（UIA 不暴露第三方 `HICON` 位图），只支持左键激活（右键菜单未转发），冷刷新需短暂开关一次 Explorer 溢出窗（约 0.8s）；
  - 通知中心在本机 `Allowed` 状态下已实机验证读取与展示；首次授权弹窗（`Unspecified`）、清除动作刻意未对真实通知做自动化破坏性测试；行点击打开来源应用暂未接线；
  - 剪贴板图片/文件写入历史与拖出（X-05）、截图飞入胶囊与涂鸦标注、每应用音量混音器、多显示器每屏独立配置、完整键盘映射与 UIA Provider（G-01 / G-02）仍在路线图中。
- 联网功能（天气 / GitHub 等）**默认关闭**，主程序不使用外部网络服务；本地优先是默认形态。

## 许可证与致谢

- Tidebar 采用 **[MIT License](LICENSE)**。
- **Smooth**（`https://github.com/fursonek/smooth`）：`motion`、`shapes`、`compose` 三个 crate 为 MIT OR Apache-2.0，本项目在玻璃层叠、调色板对比度算法、运动 token 与曲线设计上参考并移植了其中公开的设计思想（已在源码注释与 [`THIRD-PARTY-NOTICES.md`](THIRD-PARTY-NOTICES.md) 中署名）；Smooth 的 `core` / `platform` / `shell` 为 GPL-3.0-only，仅作只读行为规格参考，未复制任何代码。
- **blood-bar**（`https://github.com/tuancookiez-hub/blood-bar`）：GPL-3.0-only，作为功能清单与交互行为（安全开关、液态反馈、面板体验）的对标参考；Tidebar 未复制其代码。
- **Blood 编程语言**（`0.0.25`，MIT）：感谢 Blood 语言与工具链作者。
