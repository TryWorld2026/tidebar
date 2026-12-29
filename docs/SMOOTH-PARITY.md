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

## 7. Wave 2 集成记录（2026-12-28/29，integrator / Claude Code，子工作树 `wave2-integrate`）

**基线**：`0ccf88a`（merge G3）= `e3f69ce`（motion + pill 模型）+ `efe92a9`（托盘 UIA 宿主 `da3edb1` + C-04 通知宿主/面板 `e9cacfd`）+ `86f8862`（G4 Home 新 API 600×560）+ `52da197`（G3 面板弹簧开合 + bar 岛 hover 抬升，经 `0ccf88a` 合入）。

**接线点**
- `src/main.blood`：provide/needs 链新增 `tidebar.bridge_tray.Native` 与 `tidebar.bridge_notify.Native`；`home_state`（`panel_home.state_new()`）+ 新 `home_timer_label` / `clamp_len` / `notify_fetch` / `notify_display` / `notify_reload` 辅助；`panel_id == 8` 点击切到 `home_hit/home_click`（300..302 媒体 `control`、400 切计时器面板、401/402 `panel_timer.click_preset(1/2)`、403 `timer.pomo_start`、450 设置面板、600..603 剪贴板 `write_text`），绘制切到 `home_draw`（`pf_vis.rect`、`mins`、`cl_hist` 4 条 clips、空 events；按 G3 在 `pf_vis.active` 下按 `pan_vis` 分发）；新增托盘（cmd 290 / `panel_id 10`：打开同步 `avail()+refresh()` 一次、组 names/kinds/`group_order`、固定 288×344 面板；cell 点击先 `panel_id=0` 再 `bridge_tray.Native.invoke(idx)`；方向键/Esc/Enter；hover 经 `ev.kind == 3`）与通知中心（cmd 291 / `panel_id 11`：打开读 `status()` + `notify_reload()` 一次；`nt_order` slot→host 索引、清除/全部清除后重 poll + clamp、300 走非阻塞三态授权并在事件循环 ≥250 ms 轮询、310 `open_settings`、210 关闭、键盘 ↑↓/Delete/Esc）；面板进入/绘制在 G3 的 `pan_vis` 分发（10/11）内，用 `pf_vis.rect.x/y`；面板 rim 改为 Smooth 克制高光（`draw_round_stroke(pr + 0.5, w-1, r 18, 1.0, dark ? 8.6% : 18% 白)`）；修 G3 交互竞态：从高面板点击切到矮面板（Home 齿轮 → 设置）时底锚窗口收缩使同一 click 的 mouse-up 落在新面板外触发 `sm_close`——记录按下时 `pan_press_id/w/h`，仅同面板的释放才按「点外面」关闭。
- `src/panel_tray.blood`（新，6 条单测）：固定 288×344 DIP 4×4 网格（复用 `tidebar.tray.layout_for(16)`）+ 头部标题/计数/关闭 ×（210）+ 圆标（系统按钮 accent、第三方名哈希色）/8 列截断标签/悬停与选中环 + 页脚提示与「还有 N 个未显示」+ 不可用/无图标诚实空态。
- `win/comp_host.cpp`：`面板与工具` 子菜单追加 `290 系统托盘`、`291 通知中心`（位于 289 之后）。
- `win/sys_ext.cpp`：读接口 ~1 s TTL 进程内缓存（Wi-Fi、蓝牙 available/enabled、音量+静音、电源计划 count/active/names、亮度）；写接口成功即更新或失效对应缓存，点击后下一次读取立刻反映新状态；单线程 UI 调用。
- 工具：`tools/verify-panels.py`（Home 600×560、新增系统托盘/通知中心、11 项菜单、托盘/通知等待超时）、`tools/verify-panel-motion.py`（quick 读缓存断言：open span <0.6 s / close <0.5 s；重定向点击改为跟随移动中的 tile 后立即按下以适配快速动画）、`tools/verify-startmenu.py`（11 项菜单）、`tools/check-license.py`（允许 wlanapi / dxva2 / imm32 系统库）、`tools/verify-wave2-panels.py`（新，23 项：Home 尺寸/标签切换与复制回剪贴板/计时器/设置跳转 + 托盘 + 通知中心 + 截图 + 干净退出）。

**门禁数字（最终构建 `blood build -o dist/tidebar.exe`）**
- `blood check` ok；`blood test` **430/430**（基线 424 + 6 `panel_tray`）；PE 无 VCRUNTIME/MSVCP。
- `verify-panels.py` **43/43**；`verify-panel-motion.py` **51/51**（quick open span 380–418 ms、frame median ~13 ms、close 235–256 ms；home 600×560 解析、388 ms）；`verify-wave2-panels.py` **23/23**；`verify-taskbar.py` 14/14（一次 13/14 为 idle CPU 0.062–0.109 s 抖动，重跑 0.016 s 通过）；`verify-switcher.py` 18/18；`verify-a06.py` 22/22；`verify-x02.py` 36/36；`verify-sysinfo.py` 15/15；`verify-startmenu.py` 15/15（先清掉此前测试残留的 Alt 按下态）；`verify-tray.py` 20/20；`verify-notify.py` 15/15；`check-license.py` PASS（75 文件 / 24 系统库白名单）；`check-prd-coverage.py` PASS。
- `tools/tests/m0_gate.py`：**19/19**（基线 `0ccf88a` 时 14/19：a05/x02/motion/accent/calm 挂）。关键环境结论：本机 **Orca 主窗口最大化 (-11,37,2571,1611) 覆盖整屏**，其被激活置顶时会盖住非 topmost 的测试条纹/哑窗 → `verify-accent` 吸管采到白色/青色、`verify-motion --no-anim click` 合成点击被挡；用临时包装器（不入库）最小化 Orca 主窗口后跑 m0_gate 得 19/19，跑完已恢复窗口。
- 实机验证脚本子项全部单独通过：`verify-motion.py` 31/31、`verify-accent.py` 59/59、`verify-strength.py` 26/26、`verify-palette.py` 30/30。

**截图（`docs/verify/m2/`）**：`home-todos.png`、`home-clips.png`（含剪贴板条目 + 600×560 新 Home）、`tray-panel.png`（11 个托盘图标）、`notify-panel.png`（7 条真实通知）、`panel-spring-open-*`/`panel-spring-closed.png` 等 G3 组图（按新 Home 600×560 与缓存后的 quick 帧率刷新）、`docs/verify/m0/liquid-rest.png` 等 M0 门禁截图最新版。`.log` 按 `.gitignore` 不入库。

**遗留 / 已知限制**
- G3 面板弹簧与岛抬升已并入 main；`src/motion.blood` / `src/pill.blood` 已单测待 UI 接线（C-01）。
- 托盘：UIA 冷刷新 ~0.8–1.0 s（仅打开面板时一次）、无真实图标位图（首字母/首字符圆标）、无右键菜单（左键 Invoke）、可见 pinned 分组本机未验证、多显示器副栏未支持；点击图标后宿主会短暂开关资源管理器溢出 flyout。
- 通知：`clear_one`/`clear_all` 为避免删除用户真实通知未实机点击；`Unspecified` 首次授权弹窗未实机（三态机已单测/实现）；行点击打开应用为 no-op；无 `NotificationChanged` 实时订阅（仅打开/清除后 `poll()`）；打开面板同步 `poll()` ~0.18–0.4 s。
- `win/sys_ext.cpp` 读缓存 TTL ~1 s：外部（非面板）改音量/亮度等最多有 ~1 s 滞后；面板内点击立即可见。
- 外部环境：若最大化应用窗口在验证期间被激活置顶，屏幕采样类验证会受影响（m0_gate 需安静桌面/最小化其它窗口）；测试残留的 Alt 按下态会影响后续键盘类验证，重跑前应释放修饰键。


## 7. Wave 3 视觉质感精修（2026-12-29 子工作树并行，Claude Code workers）

- 质感 token 代码级提取：直读 Smooth MIT 源码 `shapes/color.rs`、`motion/lib.rs`、`compose/glass.rs`、`play.rs`，整理 `docs/QUALITY-TOKENS.md`（card=6.5% vs track=12% vs raised=17%、rim=16%→4.8% 渐变而非 faint 42% 白框、浅色 card=white 46%/track=black 8% 反向规则；`panel ω15 ζ0.78` / `retreat ω19 ζ1.0` / `follow ω22 ζ0.82` / `emerge(near)` / `bloom` / 三段 `hop` 关键帧）。
- 4 个并行子工作树（全部保留旧 API 兼容并 commit 后合入 main）：
  - `vis-start`（`f220749`）：`win/launcher.cpp` 惰性 HICON 缓存 + `win/content.cpp` `tb_l_icon` 把真实 exe/lnk 图标画进面板（`launcher_bridge` `Native.icon`）；`panel_start.blood` 换真实图标 + 矢量放大镜搜索框 + raised 选中 pill + 键帽页脚；`main.blood` 仅 `draw_frame` `needs` 加 `bridge_launcher.Native`。
  - `vis-quick`（`63eea53`）：`panel_quick.blood` 重做为 2×2 圆盘矢量图标磁贴（Wi-Fi/蓝牙/电源/剪贴板）+ 点击轨道任意位置直设百分比的胶囊音量/亮度滑条（步进 5%，亮度无 DDC/CI 自动隐藏）+ 4 宫格快捷（截图/计时/静音/设置）+ 矢量电池页脚；`main.blood` 补 `qid==903` 打开设置面板。
  - `vis-clipboard`（`5cb7945`）：`panel_clipboard.blood` 重做 720×500 双栏（搜索+四段过滤轨道 / 左栏色块色值、链接链环、相框、文件夹、`Aa` 图标座 + pin 与 × / 右栏详情预览卡 + accent 复制主按钮 + 键帽提示），`main.blood` 接 `hit_sel`、过滤 `50+k` 直选、`ret==1` 才关面板（pin/删除返回 2 保持打开）+ `Delete` 键删除，同步 `verify-panels.py` 尺寸。
  - `vis-home`（`bd84367`）：连续胶囊标签轨道 + 内嵌滑块、周历 `< >` 按钮座与周头/日期严格列居中、统一行图标座与间距、音乐卡矢量播放键，W/H 与公共签名不变。
- 其他：`motion.blood` 追加 `2bb03c4`（Smooth tokens `tok_*`、`step_period_for` `2π/ω` 桥接、`bloom_*` 与 `hop_*` 曲线，13 测试）；`main.blood` bar 两侧翻页箭头与分隔线仅在悬停应用岛时绘制（宽度几何不变）；面板 surface 11 外框 rim 改为 1.0px / 0.5 内缩 / 暗色 alpha 22（`06d558a`）。
- 验证（Orca 主窗口最小化安静环境）：`blood test` 482/482；`verify-panels` 43/43；`verify-wave2-panels` 23/23；`verify-panel-motion` 51/51；`verify-startmenu` 15/15；`verify-taskbar` 14/14；`verify-switcher` 18/18；`verify-a06` 22/22；`verify-x02` 36/36；`m0_gate` 19/19；`check-license` / `check-prd-coverage` PASS。`tools/capture-showcase.py` 10/10 场景通过（含 15 帧弹簧中间态的 `panel-spring.gif` 与 `tidebar-showcase.gif`），展示产物在 `docs/verify/showcase/`。

## 8. PRD Pass 1 集成记录（2026-12-29，integrator / Claude Code，子工作树 `prd-pass1-int`）

**基线**：`75be9fc`（docs(collab): lock Integration Pass 1 scope and save follow-up specs，已含 Hub X-07/生存 CLI、S2/S3/S5/S7/B5 模块文件与契约），分支 `TryWorld2026/prd-pass1-int`。

**接线模块（严格 6 项）**
- S5 音频混音器（`CONTRACT-S5-AUDIO.md`，S5 commit `098850c`）：`package.blood` 加 `win/net_audio.cpp`；`main()` provide / `run_app` needs 加 `tidebar.bridge_na.Native`；新增 `audio_fetch_sessions/outputs` 快照 helper；Dock「面板与工具」末尾加 `310 音频混音器`；`Panel id 12 / 440×500 / cmd 310`（打开快照 + `hit/decode_action/click` + ↑↓/M 键 + 1 s 刷新）；`win/comp_host.cpp`、`tools/verify-panels.py`（12 项、音频尺寸/阈值）、`tools/verify-startmenu.py` 同步。S5b（麦克风/`quick_ext`）未接。
- S2 剪贴板富会话（`CONTRACT-S2-CLIP.md`，S2 commit `74fdea6`）：`package.blood` 加 `win/clip_paste.cpp`；`bridge_clip_paste.Native` provide/needs；400 ms watcher 换 `clip_session.poll_and_capture`（文本/图片/文件仅内存）；Win+V 打开前后比较 `foreground()` 记录 `cl_prev_hwnd`，菜单 cmd 282 / Quick 900 置 0；`panel_id == 3` 键盘改走 `resolve_key`（Ctrl+P 固定保持打开、Ctrl+Enter 仅复制并关面板、Enter 复制+`PasteSession` 回粘贴、Ctrl+Tab 过滤、Del 删除）；主循环 tick 推进 `PasteSession`（聚焦→等松键→Ctrl+V→2 s 超时降级仅复制）与 `idle_ms` 16 ms；绘制切 `panel_clipboard.draw2`。
- S7 设置就地编辑（`CONTRACT-S7-SETTINGS.md`，S7 commit `9fca6e3`）：`set_hover`；`panel_id == 5` 整段换 `SetState` 快照 + `hit_ex/click_ex` + 逐项 live 变量/副作用 + `persist`（预设/动效重算 `cur_period/cur_zeta`、圆角/间距/尺寸重算 `sp`、强调色 3/4 取色/输入框、自启写注册表、中键 `set_middle_mode`）；绘制切 `draw_ex`；cmd 284 / qid 903 / Home 450 打开时清 `set_hover`。`src/settings.blood` 未改（无 `lang` 字段）。
- S3 词义快捷 / 电源（`CONTRACT-S3-SHORTCUTS.md` 含 S3b 更新，S3 commits `a481bb1` / `c1eb82d`）：`sm_activate` 改返回 `bool` 并接 `KIND_WEB/TIMER/FOCUS/POWER`（电源需 `confirm_text` 确认后才 `power_do`）；4 处 `panel_start.build` 后 `shortcuts.append_to_results`（WinTap / cmd 280 / 面板字符输入 / 退格）；`cmd 350–354` 顶级「电源」子菜单（`win/comp_host.cpp` 在 160 前插入）经 `bridge_power.confirm_text/power_do`；`win/power.cpp` 加入 `package.blood`，`bridge_power.Native` provide/needs；`panel_start` 补 S3 kind 标签/图标（可选视觉补丁）。B6 注册表卸载枚举 / Steam 匹配未接（留给下一批）。
- B5 托盘真实图标（`CONTRACT-B5-TRAY.md`，B5 status `b5-tray-plus`）：`pan_vis == 10` 切 `panel_tray.draw2`（`tb_tray_hicon` 屏幕像素 30 DIP 真实图标，无 HICON 回退字母圆标）；`panel_id == 10` 增 `ev.kind == 7` 右键分支 → `right_icon_index/invoke_right`（先关面板再转发，光标短暂移动后恢复）。`win/tray_host.cpp`/`win/content.cpp`/bridge 使用基线已合并版本。
- 明确未接（留给后续批次）：`panel_sys`/cmd 314、`panel_calendar` 311、`panel_stash` 312、`panel_pill` 313、`start_draw2`/B6、S5b 麦克风/`quick_ext`、UWP、onboarding、卸载/Steam 接线。

**门禁数字（本工作树 `blood build -o dist/tidebar.exe`，Orca 主窗口最小化安静环境）**
- `blood check` ok；全量 `blood test --timeout 15` **715/715**（failed=0 skipped=0 refused=0）；`dist/tidebar.exe` 1.4 MB，PE 无 VCRUNTIME/MSVCP。
- `tools/verify-panels.py` **46/46**（12 项菜单含音频混音器 520×628）；`tools/verify-wave2-panels.py` **23/23**；`tools/verify-panel-motion.py` **51/51**（仅把 lift 段「先回静置再断言」改为 `wait_region`，等待窗口 1.8 s；未删断言，Home 弹簧中间态/时长断言未改）；`tools/verify-startmenu.py` **15/15**（12 项菜单）；`tools/verify-taskbar.py` **14/14**（首次 13/14 为 `idle_cpu_near_zero` 0.078 s 并发抖动，重跑 0.047 s 通过）；`tools/verify-switcher.py` **18/18**；`tools/verify-x07-parity.py` **13/13**。
- 新增 `tools/verify-prd-p1.py` **29/29**（音频面板开合；设置强度 48%/圆角 14 落盘 settings.json 并过热重载；开始菜单 `timer 5` 特殊行渲染；剪贴板 Ctrl+P 保持打开且列表更新、Ctrl+Enter 复制选中行并关闭不粘贴；托盘真实图标多色桶断言与 Esc；电源子菜单 5 项 + 点「关机」弹原生确认框并 IDCANCEL 取消、Tidebar 存活）。
- `tools/tests/m0_gate.py`：**18/19**（首次安静环境运行；唯一失败 `verify_taskbar_regression` 为 `idle_cpu_near_zero` 0.094 s 并发负载抖动；随后单独安静重跑 `tools/verify-taskbar.py` **14/14**、idle CPU 0.031 s，并单独重跑 `tools/verify-x01.py` **52/52** 补齐 `docs/verify/m0/verify-x01.log`，均按 M0 记录；其余 18 项全过：x01/a06/a05/x02/a04/motion/accent/palette/strength/sysinfo、license、PE 无 VC 运行时、单实例、200 周期零 GDI/USER 泄漏、3 预设像素）。`tools/check-license.py` PASS（101 文件 / 24 系统库）；`tools/check-prd-coverage.py` PASS（50 ID，已完成=2，进行中=36，未开始=12）。

**截图（`docs/verify/m2/`）**：`p1-audio.png`（3 个真实会话 + Realtek 输出 + 主音量）、`p1-settings-strength.png`、`p1-start-timer.png`（计时特殊行 + 计时标签/图标）、`p1-clip-open.png`/`p1-clip-pinned.png`（固定 1 组 + pin 圆点 + `draw2` 键帽页脚）、`p1-tray.png`（12 个真实托盘图标：Orca / OpenCode / Clash / Windows 安全中心等）；`docs/verify/m1/panel-audio.png`（verify-panels 新面板产物）。

**已知遗留 / 诚实边界**
- 音频：面板只做会话/输出/主音量读取与展示验证（未在自动化中改真实用户音量/静音/默认输出）；`audio_set_volume`/输出切换/1 s 刷新按契约接线；S5b 麦克风与 `quick_ext` 留待下一批；Wi-Fi 仅只读 API，无连接/密码。
- 剪贴板：图片/文件仅入历史可查看/固定/删除，写回剪贴板仍仅文本；Win+V 回粘贴目标靠打开前后前台窗口比较（菜单/Quick 打开诚实降级仅复制）；自动化验证走菜单打开，Ctrl+Enter 仅复制并关面板（与 S2 契约一致），未实机触发真实跨窗 Ctrl+V；watcher 在粘贴会话期间暂停。
- 设置：语言 `set_lang` 仍不落盘、自启初值仍 false（无注册表回读）、语言未应用到全部菜单/面板文案；其余 19 项就地编辑均已接线并 `persist`。
- 电源：确认框使用原生 `MessageBoxW`（默认取消）；自动化只验证菜单与「关机」确认框 + IDCANCEL，不点击锁定/睡眠/重启/注销确认；快捷搜索的 KIND_POWER 行未实机 Enter。
- 托盘：真实图标是屏幕像素裁剪（含 Explorer 溢出底色环）而非应用资源原图；隐藏任务栏/遮挡/DPI 异常时回退字母圆标；右键转发入口已接线但未在自动化中点真实右键菜单。
- 测试环境：并发 worker 编译/全量测试会拉低帧率与 idle CPU/时序门禁（已知 `verify-taskbar` idle CPU 抖动、`verify-panel-motion` lift 段等待）；以上数字为安静环境下的真实运行结果。另：`m0_gate.py` 用 `text=True` 默认 GBK 解码子 Python 的 UTF-8 中文输出会让部分 verify 日志落成 0 字节，需在环境里设 `PYTHONUTF8=1`；本批已对受影响且被 coverage 引用的 `verify-x01.log` 单独 UTF-8 重跑补齐。

## 9. PRD Pass 2A 集成记录（2026-12-29，integrator / Claude Code，子工作树 `pass2a-int`）

**基线**：`40beec0`（已含 S6e `home_draw_cfg`/`home_hit_cfg`、`notes_files`、`ics_local`、`home_store`、`panel_calendar`、`text_input`、`home_cards_cfg` 全部模块与契约），分支 `TryWorld2026/pass2a-int`。

**接线模块**
- Home 持久化（`home_store`）：启动 `load_board`/`load_events`/`ics_sources` 缓存；勾选待办立即 `save_board` 写 `%APPDATA%\Tidebar\home.json`；`--reset` 只重置 settings，不影响 `home.json`/`events.json`/`Tidebar-local.ics`/`home_cards.json`/`notes\` 读取。
- 原生文本输入（S1b）：`package.blood` 追加 `win/text_input.cpp`；`main()` provide 链末嵌 `tidebar.bridge_tin.Native`（保留 `bridge_na`/`bridge_clip_paste`/`bridge_power`）；`prompt_and_add_home` 接 Home 添加行 710 与日历 F2/Enter；`KIND_EVENT` 写 `.ics`，todo/note 写 `home.json`。
- C-07 字面：新增 `ics_local` 接线 helper（`ics_local_path`/`ics_sources`/`ics_merged_occs`/`ics_home_events`/`ics_append_plan`）；本地 `%APPDATA%\Tidebar\Tidebar-local.ics` 原子写（`ics_local.build_local_with_new`：VEVENT + ≤75 UTF-8 字节折行 + 保留旧事件）；Home 日程与日历月视图改走 `ics_local.expand_sources` 合并本地+外部（叠加 legacy `events.json` 只读合并），主循环 2 s 节流（绝不在 draw 读盘）。
- 日历月视图（cmd 311 / `panel_id 13`）：「面板与工具」第 13 项（`verify-panels.py`/`verify-startmenu.py` 同步 13 项）；420×480 / 窗口 500×608；‹ ›/今天/选日/关闭点击、方向键/PageUp/PageDown/F2/Enter/Esc、悬停；`pan_vis == 13` 绘制。
- 便签 `.md` 镜像（`notes_files`）：`%LOCALAPPDATA%\Tidebar\notes\` `<stem>_<id>.md`，启动 seed + 保存点 dirty + 1.5 s debounce；孤儿清理只删旧 `<stem>_<id>.md`，用户文件不动。
- Home 卡片开关（S6e）：`home_cards.json`（默认 mask 191）+ 顶层「Home 卡片显示开关」子菜单 cmd 326–333（`MF_CHECKED` 镜像 `g_home_cards_mask`）+ `home_draw_cfg`/`home_hit_cfg`；关闭待办事项后标签+列表区不画且不可点。
- 验证：`tools/verify-pass2a-home.py` 74 项黑盒（临时沙箱 `APPDATA`/`LOCALAPPDATA`，真实配置/剪贴板不写）：Home 2 待办跨完整重启列表像素 diff=0、勾选落盘、2 便签 `.md`、`.ics` 本地+外部展示与 2 s 轮询删除/恢复、710 TIN_AUTO 待办/日程/便签、真实对话框弹出+Esc 取消、日历尺寸/翻月/今天/选日/PageDown/PageUp/F2/Esc、卡片菜单 8 项 cmd id + 默认勾选 + 待办开关落盘/绘制消失不可点/恢复、外部 `calendar.ics` 始终未改。

**门禁数字（本批 `blood build -o dist/tidebar.exe` 1.7 MB，PE 无 VC 运行时）**
- `blood check` ok；`blood test --timeout 15` **1557/1557**（failed=0 skipped=0 refused=0）。
- `tools/verify-pass2a-home.py` **74/74**；`tools/verify-panels.py` **49/49**；`tools/verify-wave2-panels.py` **23/23**；`tools/verify-prd-p1.py` **29/29**；`tools/verify-panel-motion.py` **51/51**；`tools/verify-startmenu.py` **15/15**；`tools/verify-taskbar.py` **14/14**（安静单跑）；`tools/verify-switcher.py` **18/18**。全部经共享锁 `E:/CodingXM/Tidebar/.collab/gui_run.py --owner pass2a`。
- `tools/run_quiet_gate.py` → `tools/tests/m0_gate.py`：**19/19**（共享锁 `gui_run.py --owner pass2a` 内；首次在其它 worker 并发 `blood test -k` 满载（load 99%）时 18/19，唯一失败 `verify_taskbar_regression` 的 `idle_cpu_near_zero` 0.078s 抖动；安静窗口第二次 19/19：taskbar idle CPU 0.047s，其余 18 项全过，`docs/verify/m0/m0-gate-results.json` / `gate-runs.json` 为最终 19/19 事实）
- `tools/check-license.py` PASS（163 源文件 / 24 系统库）；`tools/check-prd-coverage.py` PASS（50 ID，未新增 `已完成`）。

**截图（`docs/verify/m2/`）**：`p2a-home-persist.png`、`p2a-home-persist-restart.png`、`p2a-home-schedule.png`、`p2a-home-quickadd-todo.png`、`p2a-home-quickadd-event.png`、`p2a-home-note-add.png`、`p2a-home-mask-todo-off.png`、`p2a-calendar.png`、`p2a-dialog.png`；`docs/verify/m1/panel-calendar.png`。

**已知边界**：C-06/C-07 保持「进行中」（未标已完成）：Home 内便签/待办编辑改色删除 UI、快捷笔记/天气/系统状态卡片本体与空位回填、多便签 Markdown 预览 UI、日历事件点击/编辑/删除/提醒与日程行宿主动作 700–703 未做；`Tidebar-local.ics` 只写基础 VEVENT（无 RRULE/ALARM/TZID），外部订阅沿用 `calendar` 解析限制；`events.json` 只读 legacy 合并、快速添加不再写；日历 Enter 与 F2 同义（无独立键盘光标）；Stash（312 / panel 14）未接；Home 卡片开关固定槽位不重排空位。交接摘要：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-PASS2A-RESULT.md` 与 `status/pass2a-integrator.md`。

## 10. PRD Pass 2B 集成记录（2026-12-29，integrator / Claude Code，子工作树 `pass2b-int`）

**基线**：`3a27b44`（`Merge pull request #4 from TryWorld2026/pr/pass2a-int`；Pass 1 + Pass 2A 已接线，`面板与工具` 13 项），分支 `TryWorld2026/pass2b-int`。

**接线模块**
- 开始菜单 Pinned/Recent + MRU（B-01/B-06）：`main.blood` 调用 `panel_start.start_draw2/start_hit2`（首页 Pinned 5 列 + Recent 2 列；非空查询仍走旧搜索结果绘制）；`start_sections` MRU + `start_custom.PinnedList` 稳定 key（`start_pins.json`）派生 Pinned 显示名；`recent.json` 记录 MRU；`sm_route`/`sm_combine_apps` 合并 `.lnk` + UWP（`win/uwp_apps.cpp` `tb_uwp_refresh`，保留 launcher 索引 0..lnk_n-1，UWP 追加并经 `uwp_map` 回映射 `bridge_uwp.Native.launch`；因 `uwp_model.dup` 对中文名触发 `std.text.push_byte` 违规，在 main 中提供 UTF-8 安全等价合并 `sm_combine_apps` 并以 6 条单测锁定索引不串位）。UWP 启动未做自动实机点击验收（避免启动计算器等被看门狗最小化）。
- B-04 开始菜单自定义：自绘应用右键菜单（固定/取消固定、打开文件位置 `bridge_launch_ext.reveal`、以管理员运行 `open_as`、卸载→确认卡→仅打开 `ms-settings:appsfeatures`；`固定到任务栏` 无原生导出暂不显示）；Pinned 拖动 >8 DIP 重排并持久化 `start_pins.json`；顶层「开始菜单自定义」子菜单 cmd 541/542/543 → `start_custom.json`，`show_most_used` 实测控制 Recent 显隐，另两项仅持久化（无独立区块，B-04 保持进行中）。
- 卸载安全链（B-01/B-02）：`win/uninstall.cpp` 只读注册表枚举 → `bridge_uninst.Native` + `shortcuts.plan_uninstall_name`；搜索 `卸载 xxx`/`uninstall xxx` 显示「卸载 <应用>」提示行，Enter 打开确认卡，取消不执行；`main.blood` 无 `uninstall_run` 调用。
- Stash 暂存架（C-09，`panel_id=14` / cmd 312，「面板与工具」第 14 项，480×460）：U-09 持久化默认关（不读不写 `stash.json`，旧文件保留）；`stash_cfg.json` + 安全与任务栏 cmd 511 切换，开启时合并旧 `stash.json` 并落盘；`win/drop_target.cpp`（仅子类化 Tidebar 自身窗口的 WM_DROPFILES，不碰桌面窗口）+ `drop_route` 拖入（Stash 面板打开进 Stash，否则剪贴板历史）；`win/drag_out.cpp` + `bridge_drag.Native.drag_files` 接文件行按住 >8 DIP 的 OLE copy-only 拖出（自动化只跑 `tb_drag_out_selftest`/阈值，不做真实鼠标拖出）。
- 系统详情（E-01，`panel_id=15` / cmd 314 **顶级菜单**，460×520）：`win/procs.cpp` 只读 Top 32 进程 + `bridge_procs.Native`；`panel_sys` 排序切换/进程榜/磁盘页/存储设置入口；打开及每 ~2 s 刷新（非 draw）；无终止导出，测试不点任务管理器/存储按钮。
- 屏幕使用时间（E-03，`panel_id=17` / cmd 316 顶级菜单，520×440）：`screentime` 每 30 s 前台采样 + 每 5 min 脏写 `%LOCALAPPDATA%\Tidebar\data\screentime.json`；面板每 10 s 刷新；`battery_alert.check` 每 60 s 检查（缓存 `bat_alert_lvl`，C-01 胶囊未接不弹窗）。
- Wi-Fi 网络（D-02/X-08，`panel_id=18` / cmd 317 顶级菜单，420×500）：只读 `bridge_na.Native` 列表 + 刷新/关闭；点行或主按钮诚实打开 `ms-settings:network-wifi`，不自动连接/输密码。
- 菜单与脚本：`comp_host.cpp`「面板与工具」追加 `312 Stash 暂存架`（共 14 项）；顶级新增 `314 系统详情`、`316 屏幕使用时间…`、`317 Wi-Fi 网络…`、「开始菜单自定义」子菜单（541–543）；「安全与任务栏」追加 `511 Stash 跨重启持久化`；新增 `tb_set_start_custom_mask`/`tb_set_stash_persist`（未改 `set_menu_state`）。`package.blood` 追加 `win/uwp_apps.cpp`、`win/uninstall.cpp`、`win/procs.cpp`、`win/drop_target.cpp`、`win/launch_ext.cpp`、`win/drag_out.cpp`；provide 链末嵌套 `bridge_uwp/uninst/procs/dt/launch_ext/drag`。`MENU-IDS.md` 同步登记 541–543 与 311/312/314/316/317/511 状态。

**门禁数字（本批 `blood build -o dist/tidebar.exe`，PE 无 VC 运行时 DLL）**
- `blood check` ok；`blood test --timeout 20` **1929/1929**（failed=0 skipped=0 refused=0；基线 1923 + 6 条 Pass 2B 纯逻辑测试）。
- `tools/verify-pass2b-panels.py` **70/70**（沙箱 `APPDATA`/`LOCALAPPDATA`、真实配置/剪贴板备份恢复与 manifest 比对；真实临时 `.lnk` → 编译的 dummy 窗口验证 Pinned/搜索/Recent 启动与 MRU；拖拽重排/右键固定取消/开关隐藏 Recent/卸载匹配行+确认卡取消；Stash 默认会话内、WM_DROPFILES 拖入、cmd 511 开启合并旧数据并跨重启重载 3 条；系统详情/屏幕使用时间/Wi-Fi 尺寸/渲染/交互/关闭）。
- `tools/verify-pass2b-drag.py` **5/5**（`win/drag_out.cpp` + MTA host 编译，`tb_drag_out_selftest(1)=0`，阈值与 `drag_model.DRAG_START_DIST` 一致）。
- 回归：`tools/verify-panels.py` **52/52**（14 项 + Stash 面板）；`tools/verify-startmenu.py` **15/15**；`tools/verify-wave2-panels.py` **23/23**；`tools/verify-prd-p1.py` **29/29**；`tools/verify-pass2a-home.py` **74/74**；`tools/verify-panel-motion.py` **51/51**；`tools/verify-taskbar.py` **14/14**；`tools/verify-x02.py` **36/36**；`tools/verify-switcher.py` **18/18**；`tools/verify-prd-wave.py` **19 passed / 1 skipped / 0 failed**（SKIP 为 Home 持久化旧钩子探测，与本批无关）。
- `tools/run_quiet_gate.py` → `tools/tests/m0_gate.py`：**19/19**（共享锁 `gui_run.py --owner pass2b` 内；`docs/verify/m0/m0-gate-results.json` / `gate-runs.json` 为最终事实）。
- `tools/check-license.py` PASS（189 源文件 / 24 系统库）；`tools/check-prd-coverage.py` PASS（50 ID；未新增 `已完成`；B-04/C-09 由未开始→进行中并如实记录剩余）。

**截图（`docs/verify/m2/`）**：`p2b-start-pinned.png`、`p2b-start-recent.png`、`p2b-start-pinned-drag.png`、`p2b-start-pinned-restart.png`、`p2b-start-restart.png`、`p2b-start-context.png`、`p2b-start-context-pin.png`、`p2b-start-most-used-off.png`、`p2b-uninstall-match.png`、`p2b-uninstall-confirm.png`、`p2b-stash-empty.png`、`p2b-stash-items.png`、`p2b-stash-persist-merged.png`、`p2b-stash-persist-items.png`、`p2b-stash-reloaded.png`、`p2b-sys-top.png`、`p2b-sys-disk.png`、`p2b-screen-time.png`、`p2b-wifi.png`；`docs/verify/m1/panel-stash.png`（verify-panels 新面板产物）。

**已知边界 / 留给后续**
- UWP：枚举与合并索引已验，但**未做 UWP 窗口实机启动验收**；UWP 条目图标暂为字母磁贴；UWP 名与 `.lnk` 重名时 `.lnk` 优先。
- B-04：`显示「最近添加」`/`显示「推荐文件」` 仅持久化开关，面板无独立区块 UI；`固定到任务栏` 未提供；右键「打开文件位置/以管理员运行」已接线但自动化未点击（避免拉起资源管理器/UAC）。
- Stash：拖入仅文件/目录（WM_DROPFILES），纯文本拖入需 OLE IDropTarget；OLE 拖出只过 selftest 与阈值，无真实鼠标拖出实机验收；点击行仍即时复制（拖出为附加动作）。
- 屏幕时间：空闲判定用「前台切换/光标 X 移动」代理（纯看视频可能误判空闲）；面板 10 s 刷新与 5 min 落盘节流未在自动化中等待实测；`battery_alert` 只缓存电平，未接入胶囊提醒窗口（C-01 待接）。
- 系统详情：首次 CPU 采样全 0 时按内存/名称并列排序（模块既定）；自动化不点「任务管理器」「打开存储感知」。
- Wi-Fi：仍只读列表，不连接/不输密码；不自动测试打开系统设置窗口。

## 11. PRD Pass 2C 集成记录（2026-12-29，integrator / Claude Code，子工作树 `pass2c-int`）

**基线**：`5c29191`（`Merge pull request #5 from TryWorld2026/pr/pass2b-int`；Pass 1/2A/2B 已接线，`面板与工具` 14 项），分支 `TryWorld2026/pass2c-int`。

**接线模块**
- 中央胶囊（C-01）：`main.blood` 新增 `pill_st`（`tidebar.pill`）、`pill_last_kind`/`pill_hover_on`；事件循环按 `panel_pill.placement` 计算 pill 帧并把 `eff_ox/eff_py` 纳入（bar 命中与 window 上扩对齐），surface 13 按 `target_size_h`/`latched_card_h`/`current_radius` 绘制 `draw_state`，`draw_end` 后叠画；点击走 `hit → click_action`（ACT_OPEN_HOME/ACT_COPY_TEXT/MEDIA_*/TIMER_PLUS5/DISMISS），`panel_id != 0` 块加 `!(pill_ev_on && pill_in && ev.kind == 1)` 防重复；悬停暂停倒计时、番茄钟 DND、面板/预览/溢出打开时让位。默认 **事件驱动**（`pill_mode = 1`）：无活跃事件 `should_show == false`，窗口保持 `WIN0` 456×116；Dock 顶级 cmd **313** 三态循环 `1 events → 2 always → 0 off`，`pill.json`（`mode`/`sound`）持久化，勾选用独立 `g_pill_menu_checked` + `tb_set_pill_menu_checked`（`set_menu_state` 23 参签名未改）。
- 事件源：C-05 验证码（400 ms watcher 新文本 → `verify_code.find_code` + `Dedup/should_push` → `KIND_CODE` 卡，点击复制原文并 dismiss，回写再捕获由 Dedup 抑制，内存态零落盘/零日志）；C-03 计时/番茄完成 → `KIND_TIMER` 卡 + `win/focus_aux.cpp` `tb_fa_beep` 提示音（`TIDEBAR_SILENT_BEEP` 抑制），cmd **319** 顶级「到时提示音」开关 + `pill.json`；E-02 复用 60 s `battery_alert.check` 在 20/10 时 `pill_push(KIND_TIMER, alert_title, alert_sub)`；F-02 每 5 分钟本地 `ai_usage.load_local` → `ai_remind.update_all` → `KIND_NOTIFICATION`（DND 丢弃），纯测用模拟百分比验证阈值/节流/恢复。
- i18n（G-03）：`persist` 增 `cur_lang` 写 `Config.lang`；启动 `Win.user_locale → i18n_store.resolve_lang → push_menu_labels`；`comp_host.cpp` 加 `tb_set_menu_labels`/`tb_user_locale` 与 `loc_append/loc_str`（弹窗标题伪 id + 动态项），**zh-CN 清空标签表保持原中文逐字符一致**；设置面板语言格点击 → `set_lang/cur_lang/push_menu_labels/persist`，600 ms 热重载同步 `settings.lang`；Home/Quick/Notify/Timer/AI 五面板改调 `*_draw_lang(..., set_lang)`。
- 快捷键表（G-01）：`win/hotkeys.cpp` 加 per-vk allow mask `tb_hotkeys_allow`（bits0-7 plain / bits8-15 Win+key）、`K_PLAIN_COMBO=10`、`CFG_PLAIN_TABLE=128`；`owns_win_combo` 走掩码，Alt+Tab 分支加 `!g_win_down`；`main.blood` 新增 `hk_path/hk_load/hk_save/hk_apply/hk_event_combo`，启动加载 `hotkeys.json` 并 `hk_apply`，主循环用 `hotkey_table.should_handle` 分发全部 32 个默认动作；`switcher_run` 透传 allow mask + 模态内恢复键 + 退出 `hk_apply`；`ACT_RESTORE_ALL` 模型/文件双重强制启用。
- 音频/Quick 扩展（D-02/X-08）：`panel_audio.draw2/hit2` 接入（新增 `panel_id == 12` 事件分支：悬停、关闭、麦克风药丸 240、输出默认切换、主/行音量、行静音、↑↓/M/Esc；`cmd 310` 改 `set_key_mode(1)` 便于 Esc）；Quick 第 2 页（`quick_page`，`panel_quick.hit_page/draw_page_lang`）接 `quick_ext` 9 磁贴 qid 920..928，打开/关闭复位第 1 页。`package.blood` 追加 `win/focus_aux.cpp`，provide 链末嵌套 `tidebar.bridge_fa.Native`（保留全部前批 service）。

**门禁数字（本批 `blood build -o dist/tidebar.exe`，PE 无 VC 运行时 DLL）**
- `blood check` ok；`blood test --timeout 30` **1934/1934**（基线 1929 + 5 条 Pass 2C 纯逻辑测试；failed=0 skipped=0 refused=0）。
- 新增：`tools/verify-pass2c-parity.py` **33/33**；`tools/verify-pass2c-i18n.py` **16/16**；`tools/verify-pass2c-hotkeys.py` **15/15**（均沙箱 `APPDATA`/`LOCALAPPDATA` + 真实配置内容哈希 manifest 备份恢复，GUI 锁 `gui_run.py --owner pass2c` 内）。
- 回归（锁内）：`tools/verify-panels.py` **52/52**；`tools/verify-startmenu.py` **15/15**；`tools/verify-wave2-panels.py` **23/23**；`tools/verify-prd-p1.py` **29/29**；`tools/verify-pass2a-home.py` **74/74**；`tools/verify-pass2b-panels.py` **70/70**；`tools/verify-panel-motion.py` **51/51**；`tools/verify-motion.py` **31/31**；`tools/verify-taskbar.py` **14/14**；`tools/verify-x02.py` **36/36**；`tools/verify-switcher.py` **18/18**；`tools/verify-x07-parity.py` **13/13**；`tools/verify-prd-wave.py` **19 passed / 1 skipped / 0 failed**。`tools/verify-m7-statusline-gate.py` 未跑：`--statusline` 快路径属 Pass 2D（未接时会落入 GUI 启动），留 Pass 2D。
- `tools/run_quiet_gate.py` → `tools/tests/m0_gate.py`：**19/19**（共享锁 `gui_run.py --owner pass2c` 内）。
- `tools/check-license.py` PASS；`tools/check-prd-coverage.py` PASS（50 ID；未新增 `已完成`，C-01/C-05/G-01 由未开始→进行中并如实写剩余）。

**截图（`docs/verify/m2/`）**：`p2c-pill-idle.png`、`p2c-pill-code.png`、`p2c-quick-main.png`、`p2c-quick-ext.png`、`p2c-quick-zh.png`、`p2c-quick-en.png`、`p2c-audio-mixer.png`、`p2c-home-zh.png`、`p2c-home-en.png`、`p2c-hotkey-focus.png`。

**已知边界 / 留给后续**
- 中央胶囊默认事件驱动（保 `WIN0` 基线），常显形态仅 cmd 313 第二档；媒体曲目变化与音量 OSD 事件源未接（避免 800 ms COM 轮询影响 idle CPU 门禁）；`pill_tick` 仍为线性 180 ms 展开（未换 Spring）；无多屏胶囊。
- C-05 仅接剪贴板文本来源（通知中心文本未接）；验证码明文只驻留内存，测试以合成文本 + 日志/沙箱零明文断言覆盖。
- G-01 设置页快捷键表/录制 UI 与 `hk_save` UI 调用留 Pass 3B（`hotkey_record` 模型已合入）；`hotkeys.json` 由启动读取（热改需重启）；`ACT_ALTTAB_ALL` 复用普通切换器；`ACT_CUSTOM_*` 无动作；改键后旧恢复组合仍在钩子层被吞。
- G-03 菜单本地化覆盖 70 真实 cmd + 21 伪 id；面板多语言覆盖 Home/Quick/Notify/Timer/AI；其余静态面板与对话框、Quick 扩展磁贴标题仍中文；zh-CN 走宿主内建中文串（与旧菜单逐字一致），其余语言走 i18n 表。
- 音频自动测试不真实点击麦克风静音/输出切换（保持用户系统状态）；`verify-panels` 的音频尺寸仍为 440×500；Quick 第 2 页 9 磁贴中设置类入口打开系统设置页（自动化仅点无副作用的混音器磁贴 `qid 921`）。
- 用户剪贴板/真实 `%APPDATA%\\Tidebar`/`%LOCALAPPDATA%\\Tidebar` 在全部新测试中备份恢复并比对；`i18n` 测试为隔绝 `win_enum.cpp` 读取真实 `pins.txt` 的 ghost 固定项，测试期间临时移开真实配置目录并在 `finally` 原样恢复（内容哈希一致）。
