# Tidebar Wave 2 — 深度分析拆解与子工作树分工

> 生成：2026-12-28 · 基线 `main` @ `37268a0`（`blood check` ok · `blood test` 345/345 · M0 gate 18/18）
> 对标：Smooth 0.6（`E:/tmp/smooth-repo`，`motion/shapes/compose` MIT/Apache-2.0 可移植思路；`core/platform/shell` GPL-3.0 只读行为）、
> blood-bar 0.3.0（`E:/tmp/bb-ref`，Blood 0.0.25 实现，GPL-3.0 只取行为规格，绝不抄代码）。Tidebar 保持 MIT。

## 1. 项目快照（代码结构）

| 层 | 内容 | 规模 |
|---|---|---|
| Blood 逻辑 `src/*.blood` | 30+ 模块：`main.blood`（事件循环/绘制/面板/overlay/菜单分发，2806 行）、`layout`（胶囊/面板/预览几何）、`physics`（步进弹簧+手感）、`palette`（取色/对比度/壁纸调色板）、`settings`（JSON 原子写）、`switcher`（Alt+Tab 纯模型）、`widgets`（折线/圆环）、`draw`（绘制助手）、9 个 `panel_*`、`notes`/`timer`/`calendar`/`media`/`clipboard`/`search`/`ai_usage`/`screenshot`/`screentime`/`weather`/`steam`/`survival`/`hotkeys`/`i18n`/`launcher`/`palette` 等 | ~24k 行 |
| C++20 宿主 `win/*.cpp` | 单 HWND + WinRT Compositor 玻璃岛树 + D2D 绘制 + DWM Acrylic + SWCA；`comp_host.cpp`（2255 行，窗口/表面/菜单/overlay/对话框）、`win_enum.cpp`（窗口枚举/DWM 缩略图/激活）、`content.cpp`、`input.cpp`、`hotkeys.cpp`、`launcher.cpp`、`media.cpp`、`clipboard.cpp`、`screenshot.cpp`、`sys_ext.cpp`、`wallpaper.cpp`、`sysinfo.cpp`、`survival.cpp`、`net_winhttp.cpp`、`draw_extra.cpp`、`draw_img.cpp` | ~9k 行 |
| FFI | `extern service` 声明（`bridge.blood` + `*_bridge.blood`）；字符串按 `(ptr_addr, len)`（`std.ffi.CStr`），`[T]`→`(ptr,len)`，结构体 `const S*` | ~15 服务 |
| 表面 | 单窗口表面索引：0 应用岛、1 时钟、2..5 预览卡、6 显示桌面、7 自动隐藏细线、8 溢出岛、9 溢出弹层、10 系统信息胶囊、11 面板、12 Alt+Tab overlay | — |
| 验证 | `blood test` 345；14 个 `tools/verify-*.py` 实机黑盒（dummy 窗口 + 菜单自动化 + 截图像素断言）；`tools/tests/m0_gate.py` 18 项门禁；`check-prd-coverage.py`（50 ID） | 全绿 |

**架构要点**：Blood 拥有状态/布局/弹簧/策略；C++ 只做窗口、表面、D2D、枚举、系统调用。面板打开时每帧 `layout.panel_frame` → `tb_set_window` 扩窗 + `set_surface(11, …)`；`main.blood` 事件循环靠 `repaint` + settle 决定 16ms/120ms 等待；空闲零重绘。

## 2. Smooth / blood-bar 对标差距矩阵（按可见「效果」价值）

| # | 差距（Smooth / blood-bar 效果） | Tidebar 现状（代码证据） | 优先级 | 归属 |
|---|---|---|---|---|
| G1 | Alt+Tab 实时缩略图切换器 | ✅ `D-01` 已落地（`switcher.blood` + overlay surface 12 + DWM 缩略图 + 过滤/数字/Delete） | — | 已完成（X-07 余：选中框弹簧滑动 / 拖出窗口） |
| G2 | Bar 信息可视化（内存环/CPU 折线/磁盘/AI 环/岛拆分） | ◐ 内存环 + 16 柱 CPU 折线 + 网络/磁盘文字已落地（surface 10）；磁盘/AI 环、Top 进程、岛拆分未做 | ★★★ | 后续（E-01 余） |
| **G3** | **面板从 bar 锚点弹簧展开/收回（可打断）+ 岛 hover 抬升** | ✗ 面板瞬间弹出（`main.blood:2559-2600` 直接用最终 `panel_frame`）；hover 只有图标放大/胶囊，岛本体无抬升 | ★★★★ | **Wave 2 · omp** |
| **G4** | **Home 面板对标版**（问候+大时钟、音乐卡、计时芯片、分段标签、周历、日程、底部添加） | ✗ 仍是三栏简版（`panel_home.blood` 640×440，待办/便签/今天摘要） | ★★★★ | **Wave 2 · Claude Code** |
| G5 | 通知中心（C-04，UserNotificationListener） | ○ 未 Spike（需权限探针） | ★★★ | **Wave 2（Spike 随托盘）· omp** |
| **G6** | **托盘宿主**（D-03/X-09；Spike 结论：UIA 镜像可行） | ○ Spike 已完成（`docs/verify/spikes/tray.md`：UIA 枚举溢出 + Invoke 真实点击）；未实现 | ★★★ | **Wave 2 · omp** |
| G7 | i18n 接线（16 语言 × 119 键） | ◐ `i18n.blood` 数据+单测齐；菜单/面板/对话框未接线 | ★★★ | 后续（Wave 3 / 集成） |
| G8 | 生存闭环接线（`--guard/--trial/--restore`、隐藏任务栏） | ◐ `survival.blood`+`survival.cpp` 32 测齐；主程序未接线 | ★★★★（安全） | 后续（Wave 3） |
| G9 | 截图飞入胶囊 / Stash 拖出 / 涂鸦 / 新建截图快捷方式 | ◐ 框选保存/放大镜已做；飞入/Stash/涂鸦未做 | ★★★ | 后续 |
| G10 | 设置全量就地编辑 + 开始菜单固定/右键/UWP | ◐ 设置只读概览；开始菜单扫描 157 应用 | ★★★ | 后续 |
| **M** | **Smooth 运动内核**（解析解可打断弹簧、carrier 错峰、图标两层、按压光、五参数成长） | ✗ `motion.blood` 不存在（chiton 未交付）；只有 `physics.blood` 步进引擎 | ★★★★ | **Wave 2 · Claude Code** |
| **P** | **中央胶囊状态机（C-01）**（音乐/音量/计时/验证码/通知优先级、轮播、胶囊↔卡片几何） | ✗ `pill.blood` 不存在 | ★★★ | **Wave 2 · Claude Code** |
| B1 | blood-bar：hover 应用名 / 多窗堆叠盘 / 计数角标 | ✗（有角标计数但无 hover 名/堆叠盘） | ★★ | 后续 |
| B2 | blood-bar：拖出窗口分屏布局 / Win+Alt+Tab 常开整理 | ◐ Alt+Tab 已有；无分屏布局/常开模式 | ★★★ | 后续 |
| B3 | blood-bar：快捷设置编辑磁贴/勿扰、电源菜单、语义快捷（timer 10, focus 25, yt/gh/wiki/maps） | ✗ | ★★★ | 后续 |
| B4 | blood-bar：首启向导（A-10）、通知到来岛分离、液态拉伸 | ✗ | ★★★ | 后续 |
| B5 | blood-bar：本地优先不联网（天气/GitHub 默认关） | ✅ 已默认关 | — | — |

## 3. Wave 2 选包理由（4 个互不重叠、可并行的子工作树）

1. **W1 · G3 面板弹簧 + 岛 hover 抬升（omp）**：纯 `main.blood`/`comp_host` 改动，用户最常看见的“Smooth 感”；唯一需要 GUI 实机的新验证（新增 `tools/verify-panel-motion.py` 采窗口 rect/截图）。
2. **W2 · G4 Home 面板重写（Claude Code）**：单文件 `src/panel_home.blood` 独占，高视觉价值；保留旧 API 兼容层让工作树内 `blood check` 绿，新 API 通过 `CONTRACT-HOME.md` 交给集成阶段接 `main.blood`。
3. **W3 · motion + pill 内核（Claude Code）**：两个纯 Blood 新模块（`src/motion.blood`、`src/pill.blood`），Smooth 运动数学 + C-01 状态机，完全不碰共享文件，供后续接入。
4. **W4 · 托盘宿主 + 通知 Spike（omp）**：新独立 TU `win/tray_host.cpp`（UIA 镜像，按已验证 Spike 结论）+ `src/tray.blood` 纯模型 + 独立探针 `tools/verify-tray.py`（fixture 图标 → Invoke → NIN_SELECT 日志）；另交付 C-04 权限 Spike `docs/verify/spikes/notify.md`。不接 main.blood，不碰单实例 Tidebar。

**单写者边界**：`main.blood/layout.blood/comp_host.cpp/native.h/bridge.blood` 仅 W1；`panel_home.blood` 仅 W2；`motion.blood/pill.blood` 仅 W3；`win/tray_host.cpp/tray*.blood/package.blood(仅追加 tray TU)/tray 探针` 仅 W4。集成阶段（Wave 2.5）由合并后的 integrator（omp 子工作树）按契约接线 Home 新 API / 托盘 / motion+pill。

## 4. Wave 2 执行记录（Orca 子工作树，Run `run_45aa24034b3b`，全部 `baseRef: main`）

| 角色 | Agent | 子工作树 | Dispatch | 状态文件 |
|---|---|---|---|---|
| G3 面板弹簧 + hover 抬升 | omp | `g3-panel-spring` | `ctx_220067637266` | `status/omp-g3.md` |
| G4 Home 面板重写 | Claude Code | `g4-home-panel` | `ctx_89e7ebd8b6c1` | `status/claude-home.md` |
| motion + pill 内核 | Claude Code（替代 opencode2） | `motion-pill` | `ctx_692ec0471bee` | `status/claude-motion.md` |
| G6 托盘 + C-04 Spike | omp（替代 codex、pi） | `g6-tray-host` | `ctx_c9bbdddcbe27` | `status/omp-tray.md` |

**供应商故障记录（2026-12-28）**：`opencode2`（OpenCode Go 订阅到期，HTTP 403）、`codex`（默认路由同 403）、`pi`（HTTP 550）在首轮即失败、未产出任何改动；已改派健康路由的 `claude`（`qoder/dfmodel[1m]`）与 `omp`（`magpie/qoder/dfmodel`）worker，复用原空工作树。协调/讨论：`E:/CodingXM/Tidebar/.collab/wave2/BOARD.md`（全员共享）、各 `CONTRACT-*.md`、Orca 邮件（`orca orchestration send/reply/ask`）。

## 5. 集成阶段（Wave 2.5）预案

1. 合并顺序：`motion-pill` / `g4-home-panel` / `g6-tray-host`（纯新文件或独占文件，先并）→ `g3-panel-spring`（`main.blood`/`comp_host`）。如有冲突，以 integrator 在 `g3-panel-spring` 分支上 rebase/重放解决。
2. 接线：Home 新 API（`panel_home` draw/hit/click + home state）替换 `main.blood:1924/2129/2753`；更新 `tools/verify-panels.py` 的 Home 尺寸期望；托盘岛/弹层（`tray_host.cpp` + `tray.blood`）按 `CONTRACT-TRAY.md` 接入（surface 分配 + 节流 + 点击 invoke）；motion/pill 首批采用（面板弹簧/图标两层可用 `motion.blood` 替换增强，pill 先接状态机与几何）。
3. 门禁：`blood check` → `blood test`（基线 345 + 新增）→ `blood build -o dist/tidebar.exe` → `python tools/verify-panels.py` → `tools/verify-panel-motion.py` → `tools/verify-taskbar.py` → `tools/verify-tray.py` → `python tools/tests/m0_gate.py` → 截图 `docs/verify/m2/`。
4. 收尾：更新 `docs/PRD-STATUS.md`（D-01/X-07/C-01/C-06/D-03/X-09/C-04 等）、`docs/SMOOTH-PARITY.md` 协作日志与队列；提交 `.collab/wave2/`。
