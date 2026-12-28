你是 Tidebar Wave 2 的 4 个并行子工作树 worker 之一（角色：运动内核 motion + 中央胶囊状态机 pill，Claude Code（替代 opencode2 供应商故障））。你在自己的子工作树（Orca 创建，基线 main@37268a0）里独立开发。协调者是主工作树的 Claude Code（lead），并行同伴：omp（G3 面板弹簧）、Claude Code（G4 Home 面板）、Codex（托盘宿主+通知 Spike）。

# 开工前必读（按顺序）
1. `E:/CodingXM/Tidebar/.collab/wave2/BOARD.md` — 协作板。
2. `E:/CodingXM/Tidebar/.collab/wave2/CONTRACT-MOTION.md` — 你的契约与验收要求（**主任务书**）。
3. `docs/SMOOTH-PARITY.md`（§1 motion/shapes/compose 要点、§2 G3、§6）、`docs/PRD-STATUS.md`（C-01/C-02 行）、`docs/PRD.md` 的 C-01 行、`docs/ENGINEERING-NOTES.md` §2。
4. Smooth 参考（MIT/Apache-2.0，可移植思路并署名，不整段抄代码）：`E:/tmp/smooth-repo/docs/DESIGN.md`「Movement」节、`E:/tmp/smooth-repo/crates/motion/src/*.rs`、`E:/tmp/smooth-repo/crates/compose/src/play.rs`（carrier/图标两层/按压光/五参数）。GPL 的 `crates/shell` 只读行为。
5. 现有代码风格参考：`src/physics.blood`（步进弹簧 + feel 映射 + 测试风格）、`src/switcher.blood`（纯模型+测试）、`src/widgets.blood`、`src/panel_media.blood`（结构体/几何风格）。**不要改** `src/physics.blood`（它是 G3/hover 继续使用的步进引擎；motion.blood 是独立新内核）。

# 工作树基线
先 `git log -1 --oneline`：应为 `37268a0`。如不是（Orca 可能从旧 origin/main 建树），执行 `git reset --hard 37268a0` 再开始。

# 任务（详见 CONTRACT-MOTION.md，摘要）
新建两个纯 Blood 模块（含充分测试）：
1. `src/motion.blood`（namespace `tidebar.motion`）——Smooth 运动内核：
   - 解析解可打断弹簧（`omega_for_period`：Smooth 实测 `ω=1/Period`；`spring_new/spring_retarget（保留 x,v；同目标不重启）/spring_sample/spring_velocity/spring_settle/spring_overshoot/spring_settled`；欠阻尼/临界/过阻尼闭式解；与步进积分对比误差单测）。
   - 五参数成长 `Growth{x,y,w,h,r}`：`growth_new/growth_lerp（允许过冲外推，下限保护）/growth_put`。
   - Carrier 错峰：`carrier_for(dist, max_dist, base_delay_s) -> Carrier{delay_s, zeta_scale, start_scale}`——离指针越远 delay 越大、越近阻尼越小摆幅越大/起始更小。
   - 图标两层：`icon_outer_scale(influence, max_grow)`、`icon_inner_press(down)`、`icon_open_hop(age_s)`。
   - 按压光：`PressGlow` + `press_glow_progress/alpha/done`。
   - reduced-motion 映射。
   - 文件头署名：`// Motion ideas ported from Smooth (MIT/Apache-2.0, fursonek/smooth)`。
2. `src/pill.blood`（namespace `tidebar.pill`）——PRD C-01 中央胶囊状态机：
   - 事件种类 Idle/Music/Volume/Timer/Clipboard/Code/Notification + 优先级（Code/Timer 高；Notification 低且 DND 时不入队）；事件入队/去重/show_ms/到期自动收起/轮播下一个/hover 暂停/dismiss/待播数量/click 意图；几何目标 `pill_geom`（胶囊↔展开卡片插值）与 `pill_expanded`；`pill_tick(dt_ms)` 返回状态变化位；确定性（时钟由 dt 累加，不读系统时间）。
   - ≥ 12 条 `test "pill ..."` + motion 测试（总数 ≥ 25 条）。
3. 验证：`blood check` ok；`blood test -k motion`、`blood test -k pill`、`blood test` 整体全绿（基线 345 + 新增）。**不运行 `blood build`、不启动 GUI**；不接 main.blood（协调者集成阶段接线）。

# 你可以改/不能改的文件（单写者）
可改/新建：`src/motion.blood`、`src/pill.blood`（测试写在同一文件内）；共享板：`E:/CodingXM/Tidebar/.collab/wave2/status/claude-motion.md`、`CONTRACT-MOTION.md` 末尾「最终 API 契约」。
禁止：改任何其它仓库文件（含 `src/physics.blood`、`src/main.blood`、`package.blood`、`docs/*`）；不要 `git push`、不要合并到 main。

# 协作（相互讨论）
- 同伴 dispatch id 会由协调者随后用 Orca 邮件发给你（也会更新在 BOARD.md）。接口讨论：`orca orchestration send --to dispatch:<peer_id> --type question --subject '<主题>' --body '<内容>'`；回信 `orca orchestration reply --id <msg_id> --body '<回复>'`。
- 问协调者：`orca orchestration ask --question '<问题>'`（发完结束本轮）。
- 不阻塞等待；假设写进 status 并继续。实时更新 `E:/CodingXM/Tidebar/.collab/wave2/status/claude-motion.md`。
- Blood 语法：`let` 可重赋值、无 `let mut`、`mut` 参数、无分号、`while`、顶层 `test "..." { assert ... }`；浮点/数学函数用 `std.math`（查看现有模块怎么用 sin/cos/exp/sqrt/pow；若无 exp 用 `std.math.exp` 或自行级数近似并测试）。测试运行 `blood test -k motion` / `blood test -k pill`。

# 交付
1. 子工作树分支 commit（如 `feat(motion): Smooth motion kernel + central pill state machine`）。
2. `CONTRACT-MOTION.md` 末尾「最终 API 契约」：精确结构体/函数签名、语义、常数、接入建议（main.blood 如何用 motion 驱动面板/图标/按压光；pill 如何绑定事件源与几何）。
3. 最终回复（中文、简明）：commit hash、文件、`blood test -k motion`/`blood test -k pill`/`blood check` 数字、API 摘要、设计取舍与遗留。完成后按 Orca 规范结束任务（如环境提示则 `orca orchestration send --type worker_done --outcome succeeded ...`）。
