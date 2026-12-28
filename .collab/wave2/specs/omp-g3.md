你是 Tidebar Wave 2 的 4 个并行子工作树 worker 之一（角色：G3 面板弹簧 + 岛悬停抬升）。你在自己的子工作树（由 Orca 创建，基线 main@37268a0）里独立开发。协调者是主工作树的 Claude Code（lead），另外三个并行同伴是：Claude Code（G4 Home 面板）、OpenCode（motion+pill 内核）、Codex（托盘宿主+通知 Spike）。

# 开工前必读（按顺序）
1. `E:/CodingXM/Tidebar/.collab/wave2/BOARD.md` — 协作板（成员、铁律、文件所有权、通讯方式）。
2. `E:/CodingXM/Tidebar/.collab/wave2/CONTRACT-G3.md` — 你的契约与验收要求（**主任务书**）。
3. `docs/SMOOTH-PARITY.md`（§1 运动/§2 G3/§6）、`docs/ENGINEERING-NOTES.md`（§2 FFI、§3 合成器/表面、§4 命中/点击穿透、§5 验证）、`docs/PRD-STATUS.md`（A-01/A-02 行）。
4. 代码：`src/main.blood`（draw_frame、run_app、面板状态/帧循环 2559-2800、事件循环）、`src/layout.blood`（panel_frame/panel_hit/prev_frame）、`src/physics.blood`、`win/comp_host.cpp`（tb_set_window / tb_set_surface / surface 11 / 区域 SetWindowRgn）、`tools/verify-panels.py`（真实面板验证脚本，参考其打开面板与断言方式）。

# 工作树基线
先 `git log -1 --oneline`：应为 `37268a0`。如果不是（Orca 可能从旧 origin/main 建树），执行 `git reset --hard 37268a0` 再开始。

# 任务（详见 CONTRACT-G3.md，此处为摘要）
实现 Smooth 对标的 **G3 面板开/合弹簧动画** + **bar 岛 hover 抬升**：
1. 面板（panel_id 1..9，底部/顶部停靠都支持）打开时从 bar 锚点弹簧展开（带轻微过冲，可打断/重定向；最终几何必须精确等于现有 `panel_frame` 静态几何），关闭时弹簧收回后再隐藏；`--no-anim`/reduced-motion 立即到位；动画期间保持低 CPU 事件循环（16ms 帧，settle 回 120ms）；命中/点击仍按最终面板矩形，不破坏任何面板交互语义。
2. bar 玻璃岛（apps/clock/desk/sys）hover 抬升/放大（克制的 1–3 DIP 抬升 + 回弹，留在 SetWindowRgn/窗口预算内），用现有 physics + motion feel（Springy/Calm、速度档、reduced）；不得破坏 hover preview、拖拽重排、自动隐藏、右键菜单、Alt+Tab overlay。
3. 新建 `tools/verify-panel-motion.py` 做**实机验证**（真实 `dist/tidebar.exe` + dummy 窗口）：采窗口 rect/截图（如 0/30/90/180/450ms）证明打开有中间几何、最终到位；关闭有收回；`--no-anim` 直达；截图落 `docs/verify/m2/panel-spring-*.png`，日志 `docs/verify/m2/verify-panel-motion.log`。
4. 回归：`blood check` ok、`blood test` 全绿、`blood build -o dist/tidebar.exe`（先杀旧 tidebar.exe）、`python tools/verify-panels.py`（37/37）与 `python tools/verify-taskbar.py`（14/14）不回归（有余力跑 verify-a06/verify-x02）。

# 你可以改/不能改的文件（单写者）
可改：`src/main.blood`、`src/layout.blood`、`win/comp_host.cpp`、`win/native.h`、`src/bridge.blood`（非必要不动）；可新建：`tools/verify-panel-motion.py`、`docs/verify/m2/panel-spring-*.png`、`docs/verify/m2/verify-panel-motion.log`；可写共享板 `E:/CodingXM/Tidebar/.collab/wave2/status/omp-g3.md` 并在 `CONTRACT-G3.md` 末尾补「实现契约」。
禁止：任何 `src/panel_*.blood`、`src/panel_home.blood`、`package.blood`、`win/tray_host.cpp`、其它 worker 文件；不要改 `docs/PRD-STATUS.md`/`docs/SMOOTH-PARITY.md`（协调者统一更新）；不要 `git push`、不要合并到 main；不要动主工作树的代码文件（主工作树只允许写 `.collab/wave2/status/omp-g3.md` 与 `CONTRACT-G3.md` 末尾）。

# 协作（相互讨论）
- 你的同伴（dispatch id 会由协调者随后用 Orca 邮件发给你，也会更新在 BOARD.md 成员表里）。需要讨论接口/语义：`orca orchestration send --to dispatch:<peer_id> --type question --subject '<主题>' --body '<内容>'`；收到邮件用 `orca orchestration reply --id <msg_id> --body '<回复>'`。
- 问协调者：`orca orchestration ask --question '<问题>'`（发完结束本轮，Orca 带回答唤醒你）。
- 不要阻塞等待同伴；先把假设写进自己的 status 文件并推进。
- 在本波，你是唯一跑 GUI 实机验证/构建的 worker（同伴都是纯 Blood 测试或独立探针）；主工作树不会跑 GUI，放心使用 `dist/tidebar.exe`（每次构建/验证前 `taskkill //F //IM tidebar.exe`，测试结束清理 dummy 窗口）。
- 实时在 `E:/CodingXM/Tidebar/.collab/wave2/status/omp-g3.md` 记录：计划/关键决定/遇到的坑/测试数字/最终摘要。

# 交付
1. 在你自己的子工作树分支上 commit（清晰的 commit message，例如 `feat(g3): spring panel open/close + island hover lift`）；只 commit 你拥有的文件。
2. 完成 `CONTRACT-G3.md` 末尾「实现契约」段：改动点（file:line）、新增状态/API、动画参数、对后续集成（Home 新 API 接线、tray 岛、motion 内核、verify-panels 尺寸更新）的影响。
3. 最终回复（简明，中文即可）：commit hash、改动文件、`blood test`/`blood check`/`blood build` 数字、verify 通过数、截图路径、已知限制/风险。完成后按 Orca 规范结束任务（worker_done 由你的 Orca 运行时处理；如 CLI 提供 `orca orchestration send --type worker_done --outcome succeeded --body ...` 则按环境提示执行）。
