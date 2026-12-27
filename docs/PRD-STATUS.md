# Tidebar PRD 功能状态登记表（PRD §8.1 / §8.2 核销基线）

- 本表与 `docs/PRD.md` §4 定义的 **50 个一级功能 ID** 一一对应（每个 ID 恰好一行）。
- 状态取值仅允许：`未开始` / `进行中` / `Spike 待定` / `已完成` / `受限交付`。
- `已完成` 必须同时满足：代码文件存在、登记的测试脚本存在且最近一次 M0 门禁运行退出码为 0（记录在 `docs/verify/gate-runs.json`）、证据截图/日志真实存在且非空。
- 标记为 `进行中` 的项仅表示部分子功能已落地，其整行验收以 `docs/PRD.md` 验收列为准，**不得当作已完成交付**。
- M0 期间与 PRD 原文表述存在工程实测差异之处（`HostBackdropBrush` 模糊源、`SetWindowRgn` 使用）已登记于 `docs/verify/decisions.md` 的 D-M0-1 / D-M0-2，状态为 **待用户确认**，未擅自修改原 PRD 验收文字。

| ID | 状态 | 代码位置 | 测试脚本 | 截图或验证产物路径 | 备注 |
|---|---|---|---|---|---|
| A-01 | 进行中 | `win/comp_host.cpp` `win/content.cpp` `src/layout.blood` `src/main.blood` | `blood test` `tools/verify-taskbar.py` | `docs/verify/m0/liquid-rest.png` | S1：Smooth 式双岛布局（独立圆角胶囊、间距、阴影伴随窗、图标/分隔线/时钟/日期），弹簧槽位/hover 放大/涟漪，4 档尺寸（`--size`），`--top` 位置与多显示器自适配；圆角实时滑条与拖拽排序留待后续 M1 切片。 |
| A-02 | 已完成 | `src/physics.blood` `src/main.blood` | `tools/tests/run-blood-tests.py` `tools/verify-taskbar.py` | `docs/verify/m0/blood-test.log` `docs/verify/m0/verify-taskbar.log` | 弹簧引擎本体（标量/二维向量、ζ/T 可调、retarget 初速度连续、临界不过冲、欠阻尼回弹单测）及 3s 空闲 CPU <0.05s 门禁通过；岛宽变化当前由 WinRT 弹簧动画承担、多岛槽位全面接入 Blood 弹簧在 M1 A-01 继续跟踪。 |
| A-03 | 未开始 | 未建 | - | - | M2 三种任务栏关系模式与独立 `--guard` 守护恢复器。 |
| A-04 | 进行中 | `win/win_enum.cpp` `win/input.cpp` `src/main.blood` `src/bridge.blood` | `tools/verify-taskbar.py` | `docs/verify/m0/liquid-rest.png` | 已实现可见窗口枚举、按 exe/AUMID 分组、激活/最小化切换、默认中键新开实例（`--middle=close` 可切关闭）、滚轮组内切换；未读角标、UWP 深度核对与管理员提权前台键盘放行待 M1/M4。 |
| A-05 | 未开始 | 未建 | - | - | M1 槽位拖拽排序、固定 pins、溢出岛、尺寸档位与自定义图标。 |
| A-06 | 未开始 | 未建 | - | - | M1 DWM 实时缩略图预览、预览内交互、拖出窗口与快速排布。 |
| A-07 | 未开始 | 未建 | - | - | M1 玻璃应用右键菜单与桌面全局右键菜单。 |
| A-08 | 未开始 | 未建 | - | - | M1 Steam 库本地解析、游戏图标关联与全屏游戏避让。 |
| A-09 | 未开始 | 未建 | - | - | M1 自动隐藏三态、屏幕边缘唤醒与防误触。 |
| A-10 | 未开始 | 未建 | - | - | M2 当前用户安装/卸载、自启、注册表卸载项与首启向导。 |
| A-11 | 未开始 | 未建 | - | - | M1 多显示器、上下位置、居中与 Floating panels。 |
| B-01 | 未开始 | 未建 | - | - | M4 开始菜单面板（搜索/置顶应用/推荐）。 |
| B-02 | 未开始 | 未建 | - | - | M4 全局搜索多源聚合、计算器、单位换算与系统深链。 |
| B-03 | 未开始 | 未建 | - | - | M4 全局热键体系；M2 先行落地 Win 键精确区分与管理员前台放行初版。 |
| B-04 | 未开始 | 未建 | - | - | M4 Alt+Tab 窗口切换器完整交互。 |
| C-01 | 未开始 | 未建 | - | - | M5 中央胶囊主岛形态。 |
| C-02 | 未开始 | 未建 | - | - | M5 GSMTC 媒体控制与 WASAPI 回环声波胶囊。 |
| C-03 | 未开始 | 未建 | - | - | M5 计时器、番茄钟与专注模式。 |
| C-04 | Spike 待定 | 未建（M3 先实测未打包进程 UserNotificationListener 权限） | - | - | M3 Spike 测权限弹窗与读取能力，M5 按结论实现通知胶囊或诚实入口。 |
| C-05 | 未开始 | 未建 | - | - | M5 登录验证码识别（防误报、纯内存零落盘零日志）。 |
| C-06 | 未开始 | 未建 | - | - | M5 Home 聚合面板与 Todo/便签。 |
| C-07 | 未开始 | 未建 | - | - | M5 `.ics`/RRULE 日历与中英文自然语言新建日程。 |
| C-08 | 未开始 | 未建 | - | - | M5 剪贴板历史、色块预览、快捷键与拖出。 |
| C-09 | 未开始 | 未建 | - | - | M5 Stash 暂存架拖进拖出。 |
| D-01 | 未开始 | 未建 | - | - | M4 启动器/应用启动增强。 |
| D-02 | Spike 待定 | 未建（M3 先实测蓝牙 Radio、电源计划与 IPolicyConfig CLSID/IID） | - | - | M3 Spike 实测未公开/硬件接口，M6 按结论实现快捷设置岛。 |
| D-03 | Spike 待定 | 未建（M3 先写 tray_fixture.exe 实测 Shell_NotifyIcon 消息重定向） | - | - | M3 Spike 决定托盘托管边界，严禁注入 Explorer；M6 实现托盘交互矩阵。 |
| E-01 | 未开始 | 未建 | - | - | M6 快捷设置岛与音量/亮度 OSD 胶囊。 |
| E-02 | 进行中 | `src/clock.blood` `win/content.cpp` `src/main.blood` | `tools/verify-taskbar.py` `tools/tests/m0_gate.py` | `docs/verify/m0/liquid-rest.png` | 时钟胶囊 12/24h 显示、滚轮切换 12/24h 与 DirectWrite 文字像素非空已落地；日期副行、电池 20%/10% 提醒与 Open-Meteo 天气（默认关、CC BY 4.0 署名）在 M6 完成。 |
| E-03 | 未开始 | 未建 | - | - | M6 备忘录/便签岛与电池状态提醒整合。 |
| E-04 | 未开始 | 未建 | - | - | M5 截图框选、窗口识别、飞入胶囊涂鸦与历史拖出。 |
| F-01 | 未开始 | 未建 | - | - | M7 AI 用量统计（本地源优先 `--statusline` 200ms 预算，联网默认关）。 |
| F-02 | 未开始 | 未建 | - | - | M7 AI Agents 活动监听面板（本地优先、默认关）。 |
| F-03 | 未开始 | 未建 | - | - | M7 联网扩展与自定义额度 URL（默认关、明示权限）。 |
| F-04 | 进行中 | `src/palette.blood` `win/comp_host.cpp` `src/main.blood` | `blood test` | `docs/verify/m0/liquid-rest.png` | S1：Smooth 颜色算法移植（HSL、luminance/contrast、readable、vivid、36 桶壁纸主色取色）落地 LiquidGlass/CalmGlass/Blood 三预设（点击时钟循环），Live/Wallpaper/Solid 材质（`--material`）、`--strength` 实度、`--light/--dark`、`--accent=indigo`；设置界面滑条与动效档位留待后续 M1 切片。 |
| F-05 | 未开始 | 未建 | - | - | M1 先做 JSON 原子写入与 `.corrupt` 回退存储核心，M7 补齐全部设置分类页。 |
| G-01 | 未开始 | 未建 | - | - | M7 完整键盘快捷键表。 |
| G-02 | 未开始 | 未建 | - | - | M7 UI Automation Provider 与全键盘导航。 |
| G-03 | 未开始 | 未建 | - | - | M7 16 语言 i18n 资源与 IME 输入保护。 |
| X-01 | 未开始 | 未建 | - | - | M1 blood-bar 继承：12 项菜单、跳动/琥珀闪烁、中键文案、自动读 pins。 |
| X-02 | 未开始 | 未建 | - | - | M1 blood-bar 继承：多岛拖拽排序持久化、Bar 岛开关与 Show desktop。 |
| X-03 | 未开始 | 未建 | - | - | M1 blood-bar 继承：Floating panels 与原地展开两模式验证。 |
| X-04 | 未开始 | 未建 | - | - | M3 Spike ②：硬件音量键接管与原生音量 OSD 抑制实测，M5 实现中央胶囊音量条。 |
| X-05 | 未开始 | 未建 | - | - | M5 blood-bar 继承：截图/剪贴板拖出与桌面文件拖入联动。 |
| X-06 | 未开始 | 未建 | - | - | M4 blood-bar 继承：搜索/启动器键盘交互矩阵。 |
| X-07 | 未开始 | 未建 | - | - | M4 blood-bar 继承：窗口切换器缩略图与过滤增强。 |
| X-08 | 未开始 | 未建 | - | - | M6 快捷设置扩展磁贴（Wi-Fi 加入、蓝牙配对、麦克风静音、取色器、辅助功能）。 |
| X-09 | 未开始 | 未建 | - | - | M6 托盘交互矩阵、Pin icons 分组与后台计数徽章（接 M3 Spike 结论）。 |
| X-10 | 未开始 | 未建 | - | - | M1 壁纸调色板与 Bar 小开关；M7 GitHub 公开贡献 feed（默认关）。 |
| X-11 | 未开始 | 未建 | - | - | M2 生存闭环命令行（`--trial`/`--restore`/`--quit`）与 Explorer `TaskbarCreated` 恢复；M7 自更新 SHA-256/原子替换/30s 回滚。 |
