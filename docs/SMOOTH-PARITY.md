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
- 2026-12-28 · pi（续）：继续完成 Alt+Tab overlay 接线、构建与 `tools/verify-switcher.py` 实机验证。
EOF
