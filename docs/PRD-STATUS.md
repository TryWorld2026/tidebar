# Tidebar PRD 功能状态登记表（PRD §8.1 / §8.2 核销基线）

- 本表与 `docs/PRD.md` §4 定义的 **50 个一级功能 ID** 一一对应（每个 ID 恰好一行）。
- 状态取值仅允许：`未开始` / `进行中` / `Spike 待定` / `已完成` / `受限交付`。
- `已完成` 必须同时满足：代码文件存在、登记的测试脚本存在且最近一次 M0 门禁运行退出码为 0（记录在 `docs/verify/gate-runs.json`）、证据截图/日志真实存在且非空。
- 标记为 `进行中` 的项仅表示部分子功能已落地，其整行验收以 `docs/PRD.md` 验收列为准，**不得当作已完成交付**。
- M0 期间与 PRD 原文表述存在工程实测差异之处（`HostBackdropBrush` 模糊源、`SetWindowRgn` 使用）已登记于 `docs/verify/decisions.md` 的 D-M0-1 / D-M0-2，状态为 **待用户确认**，未擅自修改原 PRD 验收文字。

| ID | 状态 | 代码位置 | 测试脚本 | 截图或验证产物路径 | 备注 |
|---|---|---|---|---|---|
| A-01 | 进行中 | `win/comp_host.cpp` `win/content.cpp` `src/layout.blood` `src/main.blood` `src/physics.blood` `src/palette.blood` | `blood test` `tools/verify-taskbar.py` | `docs/verify/m0/liquid-rest.png` `docs/verify/m1/s2-blood.png` `docs/verify/m1/s2-light.png` `docs/verify/m1/x02-bar-3islands.png` | S2：Smooth 式胶囊布局（独立圆角胶囊、间距，WinRT 合成器阴影/高光/模糊三材质）、弹簧槽位/hover 胶囊/涟漪、4 档尺寸、底部/顶部位置、拖拽重排与右键菜单、自动隐藏；X-02：新增独立 Show desktop 按钮岛（玻璃胶囊 + 显示器轮廓图标）与岛可见性开关；圆角/不透明度实时滑条仍待后续 M1 切片。 |
| A-02 | 已完成 | `src/physics.blood` `src/main.blood` | `tools/tests/run-blood-tests.py` `tools/verify-taskbar.py` | `docs/verify/m0/blood-test.log` `docs/verify/m0/verify-taskbar.log` | 弹簧引擎本体（标量/二维向量、ζ/T 可调、retarget 初速度连续、临界不过冲、欠阻尼回弹单测）及 3s 空闲 CPU <0.05s 门禁通过；岛宽变化当前由 WinRT 弹簧动画承担、多岛槽位全面接入 Blood 弹簧在 M1 A-01 继续跟踪。 |
| A-03 | 未开始 | 未建 | - | - | M2 三种任务栏关系模式与独立 `--guard` 守护恢复器。 |
| A-04 | 进行中 | `win/win_enum.cpp` `win/input.cpp` `src/main.blood` `src/bridge.blood` | `blood test` `tools/verify-taskbar.py` | `docs/verify/m0/liquid-rest.png` `docs/verify/m1/s2-pinned.png` | S2 新增单实例 key 哈希、固定分组优先排序、新建实例/打开文件位置动作；已实现可见窗口枚举、按 exe/AUMID 分组、激活/最小化切换、默认中键新开实例、滚轮组内切换；未读角标、UWP 深度核对与管理员提权前台键盘放行待 M1/M4。 |
| A-05 | 进行中 | `src/main.blood` `src/settings.blood` `src/layout.blood` `win/win_enum.cpp` `win/comp_host.cpp` `win/native.h` `src/bridge.blood` | `blood test` `python E:/tmp/tbcap/f05.py` `python E:/tmp/tbcap/pins.py` | `docs/verify/m1/s2-drag-mid.png` `docs/verify/m1/s2-size3.png` `docs/verify/m1/x02-clock-desk.png` `docs/verify/m1/f05-radius-14.png` `docs/verify/m1/x01-ghost-pin.png` `docs/verify/m1/x01-import-pins.png` | S2：槽位拖拽实时重排（超 7 DIP 启动、被拖图标跟手、其它槽位弹簧让位，落点写入 settings.json 的 order）、右键固定/取消固定（pins 按 key 哈希持久化并在启动时回放）、4 档尺寸（菜单与 `--size`）；X-02：Dock 菜单「显示应用岛」开关并持久化 apps；F-05 切片：Dock 菜单新增「圆角」（自动/8/14/20）与「图标间距」（0/4/8）子菜单并持久化 radius/gap，styled() 夹取后实时重排；A-05/X-01 本切片：固定应用无活窗时保留为可启动幽灵槽（从 `%APPDATA%\Tidebar\pins.txt` 读取 key+exe，`extract_hicon` 取 exe 图标，点击 `launch_new_instance` 重启、右键「取消固定」移除），首次启动枚举 Windows 任务栏固定快捷方式（IShellLinkW→.exe）自动写入 pins 与 `imported:true`，支持 `--import-pins` / `--import-pins-dir <dir>` 与 `TIDEBAR_NO_IMPORT`，实机 pins.py 23/23 通过；溢出岛 `»`、自定义图标替换、更改/重置图标、在 Bar 上隐藏此应用、跳动/琥珀闪烁与设置面板滑条待做。 |
| A-06 | 进行中 | `src/layout.blood` `src/main.blood` `src/bridge.blood` `win/comp_host.cpp` `win/win_enum.cpp` `win/native.h` | `blood test` `tools/verify-a06.py` | `docs/verify/m1/s2-preview-open.png` `docs/verify/m1/s2-preview-hover.png` `docs/verify/m1/s2-preview-multi.png` `docs/verify/m1/a06-preview.png` `docs/verify/m1/a06-arrange-cascade.png` `docs/verify/m1/a06-arrange-side.png` `docs/verify/m1/a06-arrange-grid.png` `docs/verify/m1/a06-arrange-quadrant.png` `docs/verify/m1/a06-dragout.png` `docs/verify/m1/a06-escape-restore.png` | S2：悬停槽位 320ms 弹出预览岛（主窗口在胶囊上方/下方扩展，卡片复用玻璃 surface 2..5），DWM 实时缩略图（`DwmRegisterThumbnail` 贴合卡片缩略图矩形）显示组内每个窗口，附标题、× 关闭按钮、多窗口 2 列网格与 `+N` 溢出、悬停/按下描边与关闭圆高亮，离开 260ms 或失焦收起，悬停其它槽立即切换；点击卡片聚焦窗口、点 × 关闭窗口（`window_action` 激活/关闭）；复制实时画面验证：窗口高度 174→489px（单窗 +210 DIP）、多窗 804×422px、关闭后 dummy 进程退出。本切片：预览卡标题行新增四枚 16×16 快速排布工具栏按钮（层叠/并排/网格/象限，位于 × 左侧 18 DIP 步进，悬停高亮、点击热区半径 9 DIP），`tbenum::arrange` 按工作区对组内窗口执行层叠（75% 工作区 + 28 px 步进夹取）/并排等宽填满/网格 3×2（`ceil(sqrt(n))` 列）/象限 2×3（TL→TR→BL→BR），点击后预览保持打开、窗口全部存活；从卡片缩略图按住拖动超 8 DIP 进入真实窗口移动（`tbenum::pull_*` + `SetWindowPos SWP_NOACTIVATE`，窗口跟手并在落点保持、无意外焦点切换），拖动中按 Esc 恢复拖前矩形；`tools/verify-a06.py` 22/22 通过（5 个同 exe dummy 窗口实机）。液态桥（预览岛 ↔ 槽位跟随鼠标的流体连接）与预览延迟可配待做。 |
| A-07 | 进行中 | `win/comp_host.cpp` `src/main.blood` `src/bridge.blood` `win/win_enum.cpp` | `blood test` | `docs/verify/m1/s2-menu-app-full.png` `docs/verify/m1/s2-menu-submenu.png` `docs/verify/m1/s2-menu-preset.png` `docs/verify/m1/s2-menu-light.png` | S2：原生弹出菜单——应用菜单升级为：打开（激活/还原）、新窗口、以管理员身份运行（runas 提权）、打开文件所在位置、所有窗口子菜单（逐窗口切换/最小化全部/关闭全部）、固定/取消固定带勾选、最小化、关闭窗口、结束任务…（确认框 + TerminateProcess）、属性（Shell 属性页）；Dock 菜单含预设/材质/外观/自动隐藏/尺寸/位置/显示时钟/24 小时制/打开设置文件夹/退出，勾选态实时同步、选择即持久化；玻璃样式菜单、更改/重置图标、隐藏此应用与桌面全局右键菜单待做。 |
| A-08 | 未开始 | 未建 | - | - | M1 Steam 库本地解析、游戏图标关联与全屏游戏避让。 |
| A-09 | 进行中 | `src/main.blood` `win/comp_host.cpp` `src/settings.blood` `win/win_enum.cpp` `win/native.h` `src/bridge.blood` | `blood test` `python E:/tmp/tbcap/a09.py` | `docs/verify/m1/a09-peek-strip.png` `docs/verify/m1/a09-autohide-menu.png` `docs/verify/m1/a09-smart-maximized.png` `docs/verify/m1/a09-top-peek-strip.png` `docs/verify/m1/a09-top-shown.png` `docs/verify/m1/a09-always-shown.png` | S2：自动隐藏开关与 650ms 延迟。A-09：三态 0 从不 / 1 智能（仅当同屏存在最大化或 ≥85% 工作区的近全屏窗口覆盖 Dock 时隐藏，`tbenum::dock_covered` 探测）/ 2 始终；Dock 菜单「自动隐藏」改为三项子菜单并持久化 i32 `autohide`（旧布尔 true→2、false→0 迁移）；隐藏不再 SW_HIDE，而是弹簧（`step_zeta`，0.72T/ζ0.86）驱动整窗滑出屏幕边缘并保留 3 DIP 玻璃细线（surface 7）可见，光标触边缘或窗口从最大化还原/关闭后弹回；支持底部与顶部停靠；20/20 实机断言通过。多屏独立配置待后续。 |
| A-10 | 未开始 | 未建 | - | - | M2 当前用户安装/卸载、自启、注册表卸载项与首启向导。 |
| A-11 | 进行中 | `src/layout.blood` `src/main.blood` `win/comp_host.cpp` `src/settings.blood` `win/input.cpp` | `blood test` | `docs/verify/m1/s2-top.png` `docs/verify/m1/s2-size3.png` | S2：底部/顶部位置切换（Dock 菜单与 `--top/--bottom`）并持久化、4 档尺寸菜单、岛组水平居中；X-02：整条 Bar 可沿水平方向拖动（`tb_cursor_x` + `tb_set_xoff`，xoff 持久化并夹取 ±2000 DIP，重启恢复）、`--apps/--no-apps`；每屏独立 HWND/DPI、Open apps 过滤、Floating panels 开关待做。 |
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
| E-02 | 进行中 | `src/clock.blood` `win/content.cpp` `src/main.blood` `src/settings.blood` | `blood test` `tools/verify-taskbar.py` | `docs/verify/m0/liquid-rest.png` | S2：时钟胶囊显示 12/24h 与日期副行，滚轮/双击切换 12h/24h，Dock 菜单可开关显示时钟与 24 小时制并持久化；电池 20%/10% 提醒与 Open-Meteo 天气（默认关、CC BY 4.0 署名）在 M6 完成。 |
| E-03 | 未开始 | 未建 | - | - | M6 备忘录/便签岛与电池状态提醒整合。 |
| E-04 | 未开始 | 未建 | - | - | M5 截图框选、窗口识别、飞入胶囊涂鸦与历史拖出。 |
| F-01 | 未开始 | 未建 | - | - | M7 AI 用量统计（本地源优先 `--statusline` 200ms 预算，联网默认关）。 |
| F-02 | 未开始 | 未建 | - | - | M7 AI Agents 活动监听面板（本地优先、默认关）。 |
| F-03 | 未开始 | 未建 | - | - | M7 联网扩展与自定义额度 URL（默认关、明示权限）。 |
| F-04 | 进行中 | `src/palette.blood` `win/comp_host.cpp` `src/main.blood` `src/settings.blood` | `blood test` | `docs/verify/m0/liquid-rest.png` `docs/verify/m1/s2-blood.png` `docs/verify/m1/s2-light.png` | S2：三预设、三材质（Live/Wallpaper/Solid）、`--strength` 实度、外观跟随系统/深色/浅色均可从 Dock 菜单切换并持久化；Smooth 颜色算法移植（HSL、luminance/contrast、readable、vivid、36 桶壁纸主色取色）与壁纸换色自动跟随；设置界面滑条与动效档位留待后续 M1 切片。 |
| F-05 | 进行中 | `src/settings.blood` `src/main.blood` `src/layout.blood` `win/comp_host.cpp` | `blood test` `python E:/tmp/tbcap/f05.py` | `docs/verify/m1/s2-relaunch.png` `docs/verify/m1/f05-dock-menu.png` `docs/verify/m1/f05-radius-14.png` | S2：`%APPDATA%\Tidebar\settings.json` JSON 读写（20 项配置 + pins/order 哈希），启动加载、`--reset` 忽略存档、CLI 覆盖优先级；X-02：新增 `apps`、`xoff` 两项持久化与 sanitize 夹取；F-05 切片：新增 `radius`/`gap`/`show_desk` 三项持久化（Dock 菜单「显示桌面按钮」「圆角」「图标间距」子菜单，styled() 夹取圆角/间距并影响布局宽度）、每 600ms 轮询文件哈希实现热重载（`raw_hash`→`load()`，CLI 覆盖优先）、损坏文件 quarantine 到 `.corrupt` 保留原文并回退默认值、旧版 v1 自动注入新字段默认值、原子写入无 `.tmp` 残留；实机 24/24 通过；设置中心窗口、滑条与分类页在 M7 补齐。 |
| G-01 | 未开始 | 未建 | - | - | M7 完整键盘快捷键表。 |
| G-02 | 未开始 | 未建 | - | - | M7 UI Automation Provider 与全键盘导航。 |
| G-03 | 未开始 | 未建 | - | - | M7 16 语言 i18n 资源与 IME 输入保护。 |
| X-01 | 已完成 | `win/native.h` `win/win_enum.cpp` `win/comp_host.cpp` `src/main.blood` `src/settings.blood` `src/bridge.blood` | `tools/verify-x01.py` `tools/verify-taskbar.py` | `docs/verify/m0/verify-x01.log` `docs/verify/m1/s2-menu-app-full.png` `docs/verify/m1/s2-menu-submenu.png` `docs/verify/m1/x01-ghost-pin.png` `docs/verify/m1/x01-app-menu-unpin.png` `docs/verify/m1/x01-import-pins.png` `docs/verify/m1/x01-custom-icon.png` `docs/verify/m1/x01-bounce.png` `docs/verify/m1/x01-flash.png` `docs/verify/m1/x01-png-icon.png` `docs/verify/m1/x01-endtask-confirm.png` `docs/verify/m1/x01-properties.png` | S2：应用菜单已含 10 项一级（打开/新窗口/管理员/打开文件位置/所有窗口/固定/最小化/关闭窗口/结束任务/属性）+ 所有窗口子菜单（逐窗切换到…/最小化全部窗口/关闭全部窗口），实机 18/18 通过；本切片：首次启动自动读取任务栏固定项（.lnk→exe，写入 pins.txt 与 settings.json 的 `imported` 标志，`--import-pins` / `--import-pins-dir` 可覆盖，`TIDEBAR_NO_IMPORT` 可禁用），pins.py 23/23 通过；收尾切片：应用菜单新增「更改图标…」（comdlg32 系统文件对话框选 .ico/.exe/.dll，源路径写入 `%APPDATA%\Tidebar\icons\<hash>.src`，刷新时按 .src 重取图标，不改 settings.json 结构）、「重置图标」（无自定义时置灰，删除 .src 并复原）、「在 Bar 上隐藏此应用」（key 哈希写入 `%APPDATA%\Tidebar\hidden.txt`，活窗与幽灵槽均隐藏、应用进程不受影响），Dock 菜单新增「恢复隐藏的应用 (N)」（清空 hidden.txt 并恢复槽位）；x01b.py 22/22 通过（含重启后隐藏与自定义图标保留），截图 x01-custom-icon.png；反馈切片：点击幽灵槽或未激活槽位启动应用时图标弹跳（2.2 跳/秒、最高 9 DIP 抛物线，窗口出现并激活或 8 s 后停止），宿主 `RegisterShellHookWindow` + `RegisterWindowMessageW(L"SHELLHOOK")` 处理 HSHELL_FLASH（0x8006）调用 `tbenum::flash_note`，窗口激活/销毁/关闭消息调用 `flash_clear`，槽位绘制 F59E0B 琥珀高亮（α 0.40 底 + 0.78 描边），窗口获得焦点或销毁后消失；自定义图标支持 .png（WIC 解码 → 64×64 居中 BGRA → HICON，对话框过滤器 `*.ico;*.png;*.exe;*.dll`）；x01c.py 21/21 通过（PNG 图标渲染 1137 像素、弹跳抬升 ≥6 px、琥珀高亮出现/聚焦消失/销毁消失），截图 x01-bounce.png x01-flash.png x01-png-icon.png；收尾验证：x01d.py 18/18 通过（「结束任务…」弹出自绘确认框 Tidebar（文案：结束任务？/ 将强制终止 "beta.exe" 的进程，未保存的数据可能丢失。），选「否」两应用均存活且栏宽不变 503 px，选「是」终止 beta.exe 并移除槽位（503 → 451 px）、另一应用不受影响；「属性」打开 Shell 属性页「alpha 属性」并可取消关闭；修复 group_action act 10 在调用线程先 CoInitializeEx(STA) 再 ShellExecuteExW(SEE_MASK_INVOKEIDLIST, properties)），截图 x01-endtask-confirm.png x01-properties.png。 |
| X-02 | 进行中 | `src/main.blood` `src/settings.blood` `src/layout.blood` `src/bridge.blood` `win/win_enum.cpp` `win/comp_host.cpp` `win/input.cpp` `win/native.h` | `python E:/tmp/tbcap/x02.py` | `docs/verify/m1/x02-bar-3islands.png` `docs/verify/m1/x02-menu-apps-toggle.png` `docs/verify/m1/x02-clock-desk.png` `docs/verify/m1/x02-apps-desk.png` | S2：槽位拖拽跨组重排并持久化 order、pins 固定回放；X-02：Dock 菜单「显示应用岛」独立开关（隐藏应用岛后仅剩时钟+桌面按钮，关时钟时自动回开应用岛）、Show desktop 独立按钮岛（首次点击最小化全部应用窗口并记录本次集合，再点仅还原这些窗口：`SW_MINIMIZE`/`SW_RESTORE`）、整条 Bar 沿水平拖动并持久化 xoff，实机 29/29 通过；Show desktop 开关项、岛间拖拽排序并持久化岛顺序、What is on the bar 子菜单、多显示器每屏显示/仅主屏与 Open apps 策略待做。 |
| X-03 | 未开始 | 未建 | - | - | M1 blood-bar 继承：Floating panels 与原地展开两模式验证。 |
| X-04 | 未开始 | 未建 | - | - | M3 Spike ②：硬件音量键接管与原生音量 OSD 抑制实测，M5 实现中央胶囊音量条。 |
| X-05 | 未开始 | 未建 | - | - | M5 blood-bar 继承：截图/剪贴板拖出与桌面文件拖入联动。 |
| X-06 | 未开始 | 未建 | - | - | M4 blood-bar 继承：搜索/启动器键盘交互矩阵。 |
| X-07 | 未开始 | 未建 | - | - | M4 blood-bar 继承：窗口切换器缩略图与过滤增强。 |
| X-08 | 未开始 | 未建 | - | - | M6 快捷设置扩展磁贴（Wi-Fi 加入、蓝牙配对、麦克风静音、取色器、辅助功能）。 |
| X-09 | 未开始 | 未建 | - | - | M6 托盘交互矩阵、Pin icons 分组与后台计数徽章（接 M3 Spike 结论）。 |
| X-10 | 未开始 | 未建 | - | - | M1 壁纸调色板与 Bar 小开关；M7 GitHub 公开贡献 feed（默认关）。 |
| X-11 | 未开始 | 未建 | - | - | M2 生存闭环命令行（`--trial`/`--restore`/`--quit`）与 Explorer `TaskbarCreated` 恢复；M7 自更新 SHA-256/原子替换/30s 回滚。 |
