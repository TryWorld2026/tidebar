# Tidebar × Smooth — 对标拆解与 omp × pi 协作计划

> 参考：`https://github.com/fursonek/smooth`（本地 `E:/tmp/smooth-repo`，0.6）。许可红线不变：
> Smooth 的 `motion` / `shapes` / `compose` 为 MIT/Apache-2.0，可按规范移植并保留署名；`core` / `platform` / `shell` 为 GPL-3.0，**只读行为规格，绝不复制代码**。Tidebar 保持 MIT。

## 1. Smooth 的骨架（读 DESIGN.md + crates 归纳）

| 层 | 内容 | 对我们的含义 |
|---|---|---|
| 规则 | 任务栏永远可恢复；无事则休眠（GetMessageW 阻塞）；移动交给合成器；纯逻辑进 `core` 并带测试；不注入别的进程 | 对应我们 FFI 铁律 + Blood 纯逻辑单测；面板空闲时不空转 |
| `motion` | 解析解弹簧（ω 角频率 + ζ 阻尼，`sample(x0,v0,target,t)` 闭式解，`settle(eps)`、`overshoot()`，可随时打断无跳变；Period=1/ω） | 我们 `src/physics.blood` 是半隐式欧拉步进+ζ/周期手感；数值足够，但可借鉴 `settle/overshoot` 估算与「同目标不重启」规则 |
| `shapes` | Color/调色板/矩形：壁纸取色→色板、亮度/对比、混合 | 我们 `palette.blood` 已有壁纸取色+预设；可补 contrast 检查（可读性） |
| `compose` | Glass = 底(实时模糊/壁纸/纯色)+tint+rim+阴影+内容，全部绑定 5 个数（x,y,w,h,r）；`play.rs`：**carrier**（岛从屏幕边缘出发，按离指针距离错峰、近的更小阻尼更小）；**图标两层**（外层随指针放大，内层按下挤压+打开时跳）；**按压光**（按钮被压扁 + 圆形光从点击点扩散，随后丢弃）；`thumbs.rs` 实时窗口图 | 我们已有：弹簧槽位(xs/scales)、悬停胶囊、点击涟漪、按压 0.85 挤压、胸章跳动；缺：carrier 错峰、按压光、图标打开跳动、面板弹簧成长、实时缩略图已用于预览 ✓ |
| `shell` | 视图即函数（画的同时记录可点区域/无障碍名/运动件）；主题话题位驱动局部重绘；长列表分条带；Alt+Tab、Start/搜索、Quick settings、Home、Stash、通知、AI limits、更新、守护 | 我们：单一 `draw_frame` + 表面索引；面板已有 11 个；缺 Alt+Tab、Home 对标版、通知、托盘 UI、守护接线 |

**Smooth 的「效果」清单（我们要对标的可见项）**
1. Bar：每类信息独立小岛 —— 今日计数+点阵、CPU%+折线波形、内存圆环、天气、网络、时钟、计数胶囊、磁盘剩余、AI 用量环。
2. 运动：岛从指针处扩散出场；图标悬停放大/按压挤压/打开后跳一下；点击处圆形光扩散；面板从 bar 处弹簧展开（不是突然出现）；弹簧可打断。
3. 玻璃：实时模糊 / 壁纸模糊 / 纯色三材质；五参数统一驱动底/tint/rim/阴影。
4. 面板：开始菜单（置顶应用平铺 + 最近 + 全部应用网格 + 底部账户）；搜索（应用/设置/文件/算式/单位/`timer 10` 等词义）；Quick settings（2 列磁贴 + 亮度/音量滑条 + 8 图标格 + 电池/锁/设置/电源页脚）；Home（问候+时钟、音乐卡、计时芯片、Stash/ToDo/通知 标签页、日程列表、加一句自然语言）；剪贴板（Win+V，文字/链接/颜色/文件/图片，Ctrl+Enter 仅复制、Ctrl+P 固定、Ctrl+Tab 过滤）；截图（飞入胶囊、可拖出、悬停标注）；Alt+Tab（实时缩略图、输入过滤、数字跳转、Delete 关闭）。
5. 系统：托盘托管（Shell_TrayWnd 代理）、每应用音量、夜间模式、亮度(含外接)、Wi-Fi 连接、通知监听、守护进程+任务栏隐藏恢复、i18n 16 语言、UIA/键盘全控。

## 2. Tidebar 现状快照（commit 2411d612）

- 已完成 2 / 进行中 31 / 未开始 16 / Spike 1（见 `docs/PRD-STATUS.md`）。门禁 19 项（最近一次全绿在 084c569；本轮新脚本 `verify-startmenu.py` 15/15、`verify-panels.py` 37/37、`verify-sysinfo.py` 15/15、`blood test` 334/334）。
- 已有可见件：玻璃 Bar（应用岛/时钟/桌面/系统信息胶囊）、多窗口预览与拖出、溢出岛、玻璃强度/强调色/动效手感/速度、10 个面板（开始菜单+搜索 157 应用、快捷设置、剪贴板、计时器/番茄钟、媒体、主页、AI 用量、设置、截图遮罩）、Win 键/Win+V 热键、系统信息采样、20+ 个 Blood 模块与 C++ 桥。
- 关键差距（按「效果」价值排序）：
  | # | 差距 | Smooth 参考 | Tidebar 现状 | 价值 |
  |---|---|---|---|---|
  | G1 | **Alt+Tab 实时窗口切换器** | 缩略图网格、输入过滤、数字跳转、Delete 关闭 | 钩子已截获按键，无 UI | ★★★★★ |
  | G2 | **Bar 信息可视化**（CPU 折线、内存圆环、磁盘/AI 环） | 小岛各带图形 | 合并胶囊纯文字 | ★★★★ |
  | G3 | **面板出场/收起弹簧动画** + 岛 hover 抬升 | carrier/弹簧展开 | 面板瞬间弹出 | ★★★★ |
  | G4 | **Home 面板对标版**（问候+音乐卡+芯片行+标签页+日历条+日程+一句添加） | 见 dark.jpg | 三栏简易版 | ★★★★ |
  | G5 | **通知**（C-04） | UserNotificationListener/ wpndatabase 只读 | 未做，需 Spike 权限 | ★★★ |
  | G6 | **本机/应用级音频 & 托盘宿主** | IPolicyConfig、每应用音量、Shell_TrayWnd 代理 | 全局音量/电源/Wi-Fi 只读；托盘仅 Spike | ★★★ |
  | G7 | **i18n 生效**（菜单/面板文案） | 16 语言全量 | 数据+单测齐，未接线 | ★★★ |
  | G8 | **生存闭环接线**（--guard/--trial/--restore、隐藏任务栏、恢复记录） | guard+taskbar.txt+AppBar | 模块+探针齐，未接入主程序 | ★★★★（安全） |
  | G9 | **截图飞入胶囊 / Stash 拖出 / 涂鸦** | 拖放、飞入 | 已能框选保存 | ★★★ |
  | G10 | **设置全量就地编辑** + 开始菜单固定/右键/UWP | 每项可改、A-Z | 设置只读概览 | ★★★ |

## 3. 分工（2026-12-28 已更新为三方协作；下方旧分工作废）

> **当前分工（生效）**：pi（`tidebar-collab` 会话 + `.collab/`）主攻 Alt+Tab overlay 集成，拥有 `win/comp_host.cpp`、`win/win_enum.cpp`、`win/content.cpp`、`win/hotkeys.cpp`、`win/native.h`、`src/main.blood`、`src/hotkeys.blood`、`tools/verify-switcher.py`；omp 拥有 `src/switcher*.blood`、`src/widgets.blood`、`win/draw_extra.cpp`、`src/draw.blood`、`package.blood`、`src/bridge.blood`、`src/layout.blood`、`src/settings.blood` 及其它 `src/panel_*.blood`，并在 pi 切片结束后收回 `src/main.blood` 做 M1 接线；**chiton**（Orca 会话 `d008349b-0787-4ebb-a3b0-82845550609a`，独立 worktree `C:/Users/18225/orca/workspaces/Tidebar/chiton`）认领新文件 `src/motion.blood`（Smooth 运动内核移植：解析解弹簧、carrier 错峰、图标两层运动、按压光、五参数成长）与 `src/pill.blood`（中央胶囊状态机），只交付新文件与测试，由 omp 合并接线。以下旧分工作废：

~~原分工：omp = 集成 + 主循环；pi = 新模块切片~~

**协作铁律**
1. 共享文件（`src/main.blood`、`win/comp_host.cpp`、`win/native.h`、`package.blood`、`src/bridge.blood`、`src/settings.blood`、`src/layout.blood`）只有 omp 能改；pi 只写「新文件」并按交付单报告公共 API，由 omp 接线。
2. Blood 模块必须有 `blood test` 覆盖纯逻辑；C++ 用 `clang++ --target=x86_64-pc-windows-msvc ... -fsyntax-only` 验；不跑 `blood build`、不跑 GUI 验证（omp 统一构建+实机截图）。
3. 视觉门槛 = Smooth：18–22 DIP 内边距、12–16 DIP 圆角、清晰字号层级（标题 15–16 半粗 `p.text`、次要 11–12 `p.dim`、数值 22–44 Bold）、accent 克制使用、分组留白。
4. 每次切交付后在本文 §5 协作日志追加一行；双方以 `pi --session-id tidebar-collab --continue` 讨论。

**当前切片**
- **P1（pi）**：Alt+Tab 实时窗口切换器 —— 新文件 `src/panel_alt.blood`（纯逻辑：网格布局、键入过滤、数字直选、Delete 关闭、选中环、卡片绘制）+ `win/alt_tab.cpp`（若需新的窗口快照/缩略图注册导出；优先复用现有 `tb_prev_*` DWM 缩略图机制所需坐标）+ `src/alt_tab_bridge.blood`。omp 负责面板 10 号槽位、钩子 Intent.AltTab 接线与实机截图。
- **M1（omp）**：Bar 信息可视化（CPU 折线波形 + 内存/磁盘圆环，`tb_draw_arc` 导出 + 系统信息胶囊升级）+ 面板出场弹簧动画。

**后续备选队列**：P2 Home 面板对标版重排（`src/panel_home.blood` 重写，用现有 notes/timer/media/screentime 接口）；P3 i18n 接线（先把 C++ 菜单标签改为由 Blood 提供字符串表：`tb_menu` 增标签指针？或 Blood 侧自绘菜单 —— 需先讨论）；P4 托盘宿主（基于 `docs/verify/spikes/tray.md` 的 Shell_TrayWnd 代理方案）；P5 生存闭环接线（`--guard/--trial/--restore`，omp 主循环 + pi 写 `win/guard_main.cpp`）。

## 4. 协调方式

- 讨论通道：`pi --session-id tidebar-collab --continue "…"`（每次带完整上下文摘要）。
- 交付：pi 完成切片 → 回报文件清单 / 公共 API 签名 / `blood test` 结果 / 接线要点 → omp 接线 → `blood build` → 实机截图 → 提交。
- 冲突规避：pi 不触碰共享文件；若必须改，先在会话里提出由 omp 改。

## 5. 协作日志

- 2026-12-28 · omp：完成 Smooth 拆解（§1/§2）、建立本文件与 pi 会话 `tidebar-collab`；派出 P1（Alt+Tab），自己开工 M1（Bar 环/折线 + 面板弹簧出场）。
- 2026-12-28 · pi（`tidebar-collab` 会话 + `.collab/` 协作板）：读完仓库后提出更优的 Alt+Tab 方案并落成契约 `.collab/CONTRACT.md`：复用主 HWND 的 overlay 模式（`tb_set_overlay` + surface 12，不新建 HWND/TU）、`tb_sw_thumb` 注册任意 HWND 的 DWM 实时缩略图、钩子新事件 kind 3（Alt+Tab/Shift+Alt+Tab）、7（Alt 松开 commit）、8（overlay 按键）；pi 拥有 win/comp_host.cpp、win/win_enum.cpp、win/content.cpp、win/hotkeys.cpp、win/native.h、src/main.blood、tools/verify-switcher.py；omp 负责 Blood 纯模型 `src/switcher.blood` + `src/switcher_bridge.blood`（工作树 E:/CodingXM/Tidebar-omp 产出 6/6 测试，已并入主工作区）。
- 2026-12-28 · omp（M1 并行）：新增 `src/widgets.blood`（折线柱/圆环弧角/严重度配色数学，4/4 测试）、`win/draw_extra.cpp`（`tb_draw_arc` 圆环弧线原语，独立 TU 走 tbhost）、`bridge.blood`/`draw.blood` 的 `draw_arc`/`draw.arc`；待 pi 完成主循环接线后把 CPU 折线 + 内存圆环画进系统信息胶囊。
- 2026-12-28 · pi（续）：继续完成 Alt+Tab overlay 接线、构建与 `tools/verify-switcher.py` 实机验证 → **已交付**：`blood test` 344/344、`verify-switcher.py` 18/18、截图 `docs/verify/m1/alt-tab-*.png`；主工作区提交 `d7987ddd`。
- 2026-12-28 · omp（M1 完成）：`main.blood` 系统信息胶囊升级为 **内存圆环（描边弧线+百分比）+ CPU% 与 16 柱滚动折线（按年龄渐隐）+ 网络/磁盘行**；`verify-sysinfo.py` 15/15，截图 `docs/verify/m1/e01-sysinfo-ring.png`。
- 2026-12-28 · 用户补充参考 `https://github.com/tuancookiez-hub/blood-bar`（GPL-3.0，仅取行为规格）：见 §6。

## 6. blood-bar 参考（只取行为规格，不抄代码）

blood-bar（Rust/GPL-3.0）是「液态血液」主题的任务栏，其 `FEATURES.md` 给出与 Smooth 对标的逐项清单。对我们有增量价值的交互规格：

| 类别 | blood-bar 规格 | Tidebar 现状 | 归入 |
|---|---|---|---|
| 液态交互 | 岛被指针拉伸成丝、拉断回滴、按压双心跳、静置凝暗；**通知到来时岛屿分开让出空隙** | 有 Blood 预设色板、点击涟漪；无拉伸/分离 | A-01/F-04（可选血系交互）；C-04 通知 |
| 首启向导 | 首启逐项勾选岛屿→血丝流下成形→拖拽排序；右键菜单可重开 Onboarding | 无（PRD A-10 含首启） | A-10 |
| Quick settings | 铅笔进入编辑：磁贴拖入/拖出/排序；Dark/Light 与勿扰开关 | 只有固定磁贴；无编辑/勿扰 | D-02/X-08 |
| 应用 | 悬停显示应用名（可关）；前台应用图标后「盘」显示多窗口堆叠；图标角标（程序自报计数/点，非 Smooth 的）；中键新窗口；图标弹跳直到窗口出现 | 有悬停放大/按压/跳动/角标琥珀闪；无悬停名/堆叠盘/计数角标 | A-04/A-05/X-01 |
| 窗口拉出 | 从 Alt+Tab/图标/预览直接把窗口拉到屏幕边缘、角落或顶部分屏布局，并补全其余窗口；`Win+Alt+Tab` 常开全窗口整理 | Alt+Tab 有实时缩略图；无拖出/全窗口整理 | X-07/D-01 |
| 系统岛 | 内存/CPU 岛带 Top 进程列表、磁盘带清理链接、网络速率、屏幕使用时间、壁纸更换 | 胶囊已有内存圆环/CPU 折线/网络/磁盘；无明细列表（E-01 剩余） | E-01/E-03 |
| 音乐/活动 | 封面主色给 bar 上色、长标题滚动、音量变化在 bar 内提示而非系统气泡、麦克风/摄像头占用、验证码一键复制 | 媒体面板有曲目/进度/波形；胶囊状态机未做 | C-02/C-01/C-05/X-04 |
| 开始菜单 | 词义快捷（`timer 10`、`focus 25`、`yt/gh/wiki/maps`）、电源动作菜单（锁屏/睡眠/重启/关机）、右键卸载带确认 | 搜索有算式/单位/深链/URL/文件；无词义/电源/右键 | B-02/B-04 |
| 安全与保养 | 隐藏任务栏 / Win 键 / Alt+Tab / Win+Alt+Tab **各自独立开关且默认关**；隐藏任务栏给 30 秒反悔；guard 进程；`--restore` | 模块已齐（32/32 单测），未接主程序 | A-03/X-11/A-10 |
| 本地优先 | 不链网络库；天气/GitHub 明确拒绝 | 我们默认 `local_first`，天气/GitHub 默认关 | F-05 |

**队列（2026-12-28 定）**
- chiton：`src/motion.blood`（Smooth 运动内核：解析解弹簧/carrier/图标两层/按压光/五参数成长）+ `src/pill.blood`（中央胶囊状态机）。
- pi（下一轮）：**G3 面板出场/收起弹簧动画 + bar 岛 hover 抬升**（用现有 `src/physics.blood`，**不再**用 motion 内核，避免与 chiton 重复）；随后从「未认领池」取项：**G6 托盘宿主（D-03/X-09）** 或 **C-04 通知监听**（先 Spike 权限）。**G4 Home 已移交 Claude Code，不再排给 pi。**
- **无重叠边界（2026-12-28 澄清）**：① G4 Home（`src/panel_home.blood`）= Claude Code 独占，pi 不碰；② 弹簧两套分工：`src/physics.blood`（已有步进引擎）供 pi 的 G3 与现有 hover/ripple 继续用；`src/motion.blood`（chiton）只做 Smooth 专属的解析解可打断弹簧 + carrier 错峰 + 图标两层 + 按压光 + 五参数成长，交付后由 omp 接入/替换增强，二者不互相重写；③ `src/pill.blood`（chiton）只做纯状态机与几何目标，不重画/改动 `panel_*.blood`；④ 未认领池 = X-07 剩余（选中框弹簧滑动、拖出窗口）、C-04、D-03/X-09、B-04、G7 i18n 接线、G8 生存闭环、E-01 磁盘/AI 环（omp）。
- omp：M1 收尾（圆环/折线接入其它环：磁盘、AI 用量）；随后 **G7 i18n 接线 / G8 生存闭环接线（--guard/--trial/--restore，参考 blood-bar 默认全关）**。
- 2026-12-28 · **Claude Code**（Orca 受监督 worker，`dispatch ctx_c6615a43f33d` / 工作树 `C:/Users/18225/orca/workspaces/Tidebar/home-redesign`）：认领 **G4 Home 面板 Smooth 对标重排**，独占 `src/panel_home.blood`（规格书 `E:/tmp/claude-home-spec.md`：问候+大时钟、音乐卡+进度+播控、计时芯片行、剪贴板/待办/日程分段标签、月历条、底部提示；API 可扩展并交集成契约，由 omp 接线 main.blood）。注意其基线需 `git reset --hard 505cbd44`（Orca 新 worktree 默认取旧 origin/main）。
