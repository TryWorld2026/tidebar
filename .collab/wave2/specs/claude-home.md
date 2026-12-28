你是 Tidebar Wave 2 的 4 个并行子工作树 worker 之一（角色：G4 Home 面板 Smooth 对手版重写，Claude Code）。你在自己的子工作树（Orca 创建，基线 main@37268a0）里独立开发。协调者是主工作树的 Claude Code（lead），并行同伴：omp（G3 面板弹簧）、OpenCode（motion+pill 内核）、Codex（托盘宿主+通知 Spike）。

# 开工前必读（按顺序）
1. `E:/CodingXM/Tidebar/.collab/wave2/BOARD.md` — 协作板。
2. `E:/CodingXM/Tidebar/.collab/wave2/CONTRACT-HOME.md` — 你的契约与验收要求（**主任务书**）。
3. `E:/tmp/claude-home-spec.md`（上一版规格）、`docs/SMOOTH-PARITY.md`（§1/§2 G4/§6）、`docs/PRD-STATUS.md`（C-06 行）、PRD `docs/PRD.md` 的 C-06 行。
4. Smooth 目标截图：`E:/tmp/smooth-repo/docs/images/dark.jpg`（用 Read 看图，中间高面板是 Home）、可看 `light.jpg` 对照；参考行为 `E:/tmp/smooth-repo/docs/DESIGN.md`（视图/玻璃/运动规则）；blood-bar `E:/tmp/bb-ref/FEATURES.md`（Home 段）。
5. 现有代码：`src/panel_home.blood`（要重写的文件，当前三栏简版）、范式 `src/panel_quick.blood` / `src/panel_media.blood`（bridge 读法与 needs 写法）/ `src/panel_start.blood` / `src/panel_clipboard.blood`；`src/draw.blood`、`src/palette.blood`、`src/notes.blood`（Board/Todo/Note/home_todos/board_counts）、`src/media.blood` + `src/media_bridge.blood`、`src/calendar.blood`（days_from_civil/civil_from_days/weekday_iso/days_in_month/format_*）、`src/timer.blood`（如需标签格式）；`src/main.blood` 的 Home 调用点（grep `panel_home`：W/H 1924-1925、hit/click 2129-2131、draw 2753——只读，不要改 main.blood）。

# 工作树基线
先 `git log -1 --oneline`：应为 `37268a0`。如不是（Orca 可能从旧 origin/main 建树），执行 `git reset --hard 37268a0` 再开始。

# 任务（详见 CONTRACT-HOME.md）
把 `src/panel_home.blood`（namespace `tidebar.panel_home`）重排为 **Smooth 对标版 Home 面板**：
- 顶部：按小时问候语（由 mins 推导）+ 大号时钟 HH:MM + 日期行 + 小齿轮；
- 音乐卡：`tidebar.bridge_media.Native` 读状态/标题/歌手/进度/时长并画封面占位、进度条、时间、上一首/播放暂停/下一首圆按钮（control(cmd)）；空态；
- 计时芯片行：当前计时/专注 + `5 min` / `15 min` / `Focus 25`；
- 分段标签：`剪贴板 N` | `待办 N` | `日程 N`——各自列表（剪贴板条目/待办勾选（保留 TODO_ID_BASE 与 notes.home_todos）/今日日程），空态；
- 月历条（Smooth 风格周条：月份标题 + 周头 + 7 天 + 今天高亮/事件点，用 `tidebar.calendar` 纯函数；可带 < > 月切换偏移）；
- 今日日程 agenda 行；底部添加行；视觉门槛（18–22 内边距、14–18 圆角、p.tile/hairline/字号层级/accent 克制、所有元素中心在面板内）。
- **兼容层必须保留**：`main.blood` 仍按旧 API 调用你，所以旧的 `W/H`、`hit(x,y)`、`click(id, mut board, today)`、`draw(px,py,p,board,today,media_title,timer_label,screentime_min)` 以及 `home_counts/fit_text/due_label/due_urgent/todo_id_for_row/todo_row_of_id/timer_active/day_header/day_sub/note_color/with_alpha` 等旧 pub 符号要能编译并语义合理地工作（`draw` 用默认状态渲染完整新 Home），保证你工作树内 `blood check` ok。新正式 API（HomeState/新 hit/click/draw 等）由你设计，写进契约给集成方接线。
- 测试：≥ 12 条 `test "panel_home ..."`（几何不越界、问候分档、标签切换、待办 id/勾选、月历周计算/今天、音乐进度/时间/空态、剪贴板/日程行、旧 API 兼容等）。`blood test -k panel_home` 全绿、`blood check` ok。

# 你可以改/不能改的文件（单写者）
可改：仅 `src/panel_home.blood`（含文件内测试）。可写共享：`E:/CodingXM/Tidebar/.collab/wave2/status/claude-home.md`、`CONTRACT-HOME.md` 末尾「最终集成契约」。
禁止：改 `src/main.blood`、`src/layout.blood`、`bridge*.blood`、`win/*`、`package.blood`、`tools/*`、其它 `panel_*.blood` 或任何其它仓库文件；不要改 `docs/PRD-STATUS.md`/`docs/SMOOTH-PARITY.md`；不要运行 `blood build`、不要启动 `dist/tidebar.exe` 或 GUI verify 脚本（omp 正在实机验证；你只做纯 Blood 测试）；不要 `git push`、不要合并到 main。

# 协作（相互讨论）
- 同伴 dispatch id 会由协调者随后用 Orca 邮件发给你（也会更新在 BOARD.md）。需要讨论接口：`orca orchestration send --to dispatch:<peer_id> --type question --subject '<主题>' --body '<内容>'`；收到邮件 `orca orchestration reply --id <msg_id> --body '<回复>'`。
- 问协调者：`orca orchestration ask --question '<问题>'`（发完结束本轮，Orca 带回答唤醒）。
- 不阻塞等待；假设写进 status 并继续。
- 实时更新 `E:/CodingXM/Tidebar/.collab/wave2/status/claude-home.md`（计划/决定/坑/测试数字/最终摘要）。
- 注意 Blood 语法：`let` 可重赋值、无 `let mut`、`mut` 参数、无分号、`while`、`str` 用 `push`/`${}` 拼接、`Vec<T>` 索引、`needs { tidebar.bridge_win... }` 按现有模块写法；`blood test -k panel_home` 只跑你的测试（约几秒）；`blood check` 全仓校验。

# 交付
1. 在子工作树分支 commit `src/panel_home.blood`（如 `feat(home): Smooth-parity home panel (G4)`）。
2. `CONTRACT-HOME.md` 末尾：最终 W/H、全部新 API 精确签名、HomeState 字段、id 表与宿主动作、main.blood 需要的状态/调用、`poll()` 约定、兼容层说明。
3. 最终回复（中文、简明）：commit hash、文件、`blood test -k panel_home` / `blood check` 数字、新 API 摘要、设计取舍与遗留。完成后按 Orca 规范结束任务（如环境提示则 `orca orchestration send --type worker_done --outcome succeeded ...`）。
