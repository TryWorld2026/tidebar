你是 PRD 全量冲刺（目标今天中午前交付成熟、美观、惊艳的 PRD 级 Tidebar）的并行子工作树 worker。
仓库：Tidebar（Windows 11 液态玻璃 Dock，Blood 0.0.25 写逻辑 `src/*.blood` + C++20 WinRT/D2D 薄原生层 `win/*.cpp`，MIT）。
基线：`main` @ `7886c88`。进入工作树先 `git log -1 --oneline`；若不是 `7886c88` 且你还没改文件，先 `git reset --hard 7886c88`。
当前 main 已实机验证：`blood check` ok、`blood test` 482/482、`m0_gate` 19/19、11 个面板全部接线可用（Home 600x560、Start 640x460 真实图标、Quick 400x468 胶囊滑条、Clipboard 720x500 双栏、Tray 288x344、Notify 460x500，panel_id 已用到 11，surface 已用到 12）。

# 铁律（违反会毁掉并行协作，必须遵守）
1. **严格单写者**：只改/新建「你的文件清单」里的文件。绝不动 `src/main.blood`、`win/comp_host.cpp`、`win/native.h`、`package.blood`、`src/bridge.blood` 等共享文件（除非清单明确包含）。需要宿主配合，写进你的契约文件，给出**精确可直接粘贴的 Blood 补丁片段**。
2. **绝不 push、绝不 merge main**。在自己子工作树分支 commit 你的文件，回报 commit hash。
3. **GUI 隔离**：除 Hub worker 外，**禁止运行 `tidebar.exe`、禁止任何 GUI verify、禁止 `taskkill`、禁止模拟鼠标/键盘、禁止修改用户系统状态**（不要真连/断 Wi-Fi、不要改系统音量或电源计划、不要清除真实通知、不要隐藏任务栏、绝不触发锁屏/睡眠/关机/重启！）。验证只用 `blood check`、`blood test -k <你的模块>`（临近交付可跑一次全量 `blood test`），C++ 独立模块可编译**只读探针**运行验证。
4. **Blood 语法/FFI**：`let` 可重赋值，无 `let mut`，`mut` 参数就地改，无分号，`while` 循环，顶层 `test "name" { assert ... }`；`str` 拼接用 `out.push` 或 `"${x}"`；带 `str` 字段的 struct **不能** `@derive(Copy)`。字符串跨 FFI 用 `(ptr_addr: u64, byte_len: u64)`（`std.ffi.CStr.from_str(s) catch { std.Malformed {} => c"" }`）；`[u8]` / `mut [u8]` 展开为 `(ptr, len)`；`needs { ... }` 用到的 extern service 必须已在 `main` 顶层 `provide`（`main` 已 provide：`bridge.Win`、`bridge_launcher.Native`、`bridge_keys.Native`、`bridge_clip.Native`、`bridge_sysext.Native`、`bridge_media.Native`、`bridge_img.Native`、`bridge_shot.Native`、`bridge_wp.Native`、`bridge_surv.Native`、`bridge_sw.Native`、`bridge_tray.Native`、`bridge_notify.Native` —— 以 `main.blood` 顶部 `provide` 实际为准）。若新增 service 桥，写契约让 integrator 在 `main` 加 `provide`（如 `tidebar.bridge_net_audio.Native` 或 `bridge_clip_paste.Native`）。
5. **质感 Token**：读 `docs/QUALITY-TOKENS.md`（card=6.5% 暗白 / track=12% / raised=17%，浅色 card=white 46% / track=black 8%；`p.faint` 不当外框；面板内每个形状/文字中心必须在 `[0,W]×[0,H]` 内）。参考 `src/panel_home.blood`、`src/panel_quick.blood`、`src/panel_clipboard.blood` 的最新写法。
6. **协作与沟通**：共享板 `E:/CodingXM/Tidebar/.collab/prd-wave/BOARD.md`（用绝对路径读写主工作树下的共享目录，不要只写你工作树里的同名目录！）；你的进度写 `E:/CodingXM/Tidebar/.collab/prd-wave/status/<你的状态文件>.md`。需要问同伴或 lead 时用 `orca orchestration send --to dispatch:<id> --type question --subject '...' --body '...'`（lead 也可 `orca orchestration ask --question '...'`）。不阻塞等待，假设写进契约继续推进。
7. **预留资源编号（防冲突，严格用分配给你的号）**：
   - 现有 `panel_id` 已用 0..11（10=托盘, 11=通知），**新分配**：`panel_id = 12` 音频混音器、`13` 日历月视图、`14` Stash 暂存架；
   - 菜单命令 `cmd`：已用到 291，**分配段**：Hub 用 292–309；音频混音器菜单 `cmd = 310`；日历月视图菜单 `cmd = 311`；Stash 菜单 `cmd = 312`；
   - surface 索引：`TB_MAX_SURFACES = 16`，0..12 已用，**surface 13 预留给中央胶囊 Pill（S4）**，14、15 备用。

# 你的角色：S1 — Home 数据持久化、快速添加与日历月视图面板（Claude Code）
你的状态文件：`E:/CodingXM/Tidebar/.collab/prd-wave/status/s1-home-data.md`
你的契约文件：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-S1-HOME-DATA.md`
PRD 目标行：`C-06`（Home 面板 Todo 本地 JSON 存储增删改勾选、日程、月视图上下月切换/点日期、持久化验收）与 `C-07`（本地 `.ics` 解析已有纯模块、快速添加中英文自然语言 → 写入本地 `.ics` 或本地存储）。**这是当前 Home 最大的真实短板：现在 Home 待办改动重启就丢、不能输入新建。**

## 你的文件（只允许这些；不碰 `notes.blood`/`calendar.blood`/`panel_home.blood`/`main.blood`！只读它们）
- 新建 `src/home_store.blood`（namespace `tidebar.home_store`）
- 新建 `src/panel_calendar.blood`（namespace `tidebar.panel_calendar`）
共享输出：`CONTRACT-S1-HOME-DATA.md`、`status/s1-home-data.md`（绝对路径写主工作树共享目录）。

## 先读代码
`src/notes.blood`（`Board`/`Todo`/`Note` 字段、`board_new`、`todo_add`/`todo_edit`/`todo_toggle`/`todo_remove`/`todo_set_due`/`todo_set_priority`、`note_add`、`todo_get`、`board_counts`、`home_todos` 等；注意 `Todo`/`Note` 有 `@derive(std.Json)`）、`src/clipboard.blood` 的 `encode`/`decode`/`sanitize` 实现（学习项目里手写 JSON 编解码与转义的现成范式，复制其编码风格而不是发明有 bug 的解析器）、`src/calendar.blood`（`Event`/`Occ`/`Civil` struct、`days_from_civil`/`civil_from_days`/`days_in_month`/`weekday_iso`、`parse_ics`、`expand`/`expand_event`、`parse_quick_add(text, today_day, now_min) -> Option<Quick...>` 的返回结构与字段！读它的定义再写代码）、`src/win` 的写文件接口 `tidebar.bridge.Win.write_atomic(path_addr, path_len, data_addr, data_len)`（看 `src/bridge.blood` 与 `main.blood` `persist()` 怎么写 `%APPDATA%\Tidebar` 路径——可以用 `std.sys.Fs` 若项目已用，看 `notes`/`ai_usage` 或 `settings.blood` 读写文件用什么）。

## 交付 A：`src/home_store.blood`（纯编解码为主，文件 IO 走显式函数便于单测 mock）
1. **Board 无损 JSON 持久化**：
   - `pub fn board_to_json(b: tidebar.notes.Board) -> str`：把 todos（id/text/priority/due_day/created_day/done 等全部字段）与 notes（id/text/color/updated_min 等全部字段）与 `next_id` 编成稳定 JSON（参考 `clipboard.encode` 手写 Builder 转义方式）。
   - `pub fn board_from_json(s: str) -> tidebar.notes.Board`：解析并 **sanitize**（字段缺失/类型错/坏 JSON 返回 `board_new()` 不崩；id<=0 修复；限制条数上限防爆内存）。若 `std.json` 标准库在 Blood 里可用且项目有使用例子（grep `std.json` / `std.Json` 在 src 里的用法），优先用标准库；否则仿照 `clipboard.blood` 的解析器写（先读 `clipboard.blood` 的 decode 实现再动手，复用其字段扫描思路）。
   - 测试：往返一致性（中文/引号/换行/emoji/反斜杠、优先级、完成态、多笔记）、损坏字符串回退默认不崩、空 Board、id 连续性（新 `todo_add` 不与恢复的旧 id 冲突——确保 `next_id` 恢复正确）。
2. **`.ics` 本地日程源 → Home 数据**：
   - `pub fn events_today_from_ics(text: str, today_day: i32) -> Vec<tidebar.panel_home.HomeEvent>`：用 `tidebar.calendar.parse_ics` + `tidebar.calendar.expand` 展开今天（含跨午夜/全天处理按 `format_time_range`/`format_all_day_marker`），转成按开始时间排序、截断到 ≤ 8 条的 `HomeEvent { time, title }`（`panel_home.HomeEvent` 字段 `time/title`）。
   - `pub fn events_range(text: str, start_day: i32, days: i32) -> Vec<tidebar.calendar.Occ>`（或直接返回 `Occ` 向量供面板/月历点阵使用）与 `pub fn occ_at_day(...)`。
   - `pub fn event_days_in_month(text: str, y: i32, m: i32) -> Vec<i32>` 或 `has_event_on_day(occs, day)` 供月历小圆点。
3. **「添加到今天」一句输入解析（给 Home 底部 710 行接输入框后调用）**：
   - `pub fn parse_add(text: str, today_day: i32, now_min: i32) -> AddPlan`：`AddPlan { kind: i32, text: str, day: i32, minute: i32, dur_min: i32 }`（`kind`：1 = 新建待办（识别「待办/ todo 」前缀或普通无时间词），2 = 新建日程（识别「明天下午3点 看牙医」「周五 14:00 开会」「lunch 13:00」等——优先用 `tidebar.calendar.parse_quick_add` 直接处理日程表达！读它的解析范围并在测试里对齐它的真实行为），3 = 便签（`便签 ` / `note ` 前缀），0 = 空/无效）。
   - 提供 `pub fn apply_add(plan: AddPlan, mut b: tidebar.notes.Board, today_day: i32) -> i32`（对 Todo 调 `notes.todo_add`，对 Note 调 `notes.note_add`，返回新 id 或 0；日程类返回 0 但把 `plan` 的 event 序列化给本地自定义事件列表 JSON 追加：`events_to_json` / `events_from_json` 管理用户自建日程数组，合并到 `events_today_from_ics` 的输出里——这样即使不写磁盘 `.ics` 文件也有本地自建日程持久化能力！设计上把 `events_to_json`/`from_json` 也做成纯函数）。
4. **持久化路径与读写助手**：给出 `pub fn save_board(path: str, b: ...) -> bool`（用 `std.ffi.CStr` + `tidebar.bridge.Win.write_atomic`，`needs { tidebar.bridge.Win, std.mem.Arena }`）与 `load_board` 若标准库 Fs 可用就写纯 Fs 读取或留接口由 main 读字符串传入（契约里写清楚 main 调用方式；单测只测纯字符串编解码）。

## 交付 B：`src/panel_calendar.blood` — 日历月视图面板（C-06① / C-07，panel_id 预留 13，菜单 cmd 预留 311）
- 尺寸建议 `W = 420.0, H = 480.0`（或最优值写契约）：顶部月份标题（`2026年12月`）+ 左右翻月按钮（id `100/101`）+ 「今天」回跳按钮（id `102`）；星期头 `一..日`（列居中对齐）；6 行 × 7 列完整月网格（上/下月补位日期 `p.dim`/faint，今天 accent 圆填充，选中日描边或柔底，**有事件的日期下方小圆点**）；下半区显示**选中日期的当日日程列表**（时间 + 标题，空态「这一天还没有安排」）+ 底部提示行（`点击日期查看 · < > 翻月`）。
- API（stateless 风格，宿主传状态，签名简洁写进契约）：`state_new(today) -> CalState { y, m, sel_day, ... }`（或散参数 `view_year, view_month, selected_day`——推荐 struct 同 Home 风格）；`hit(x, y) -> i32`、`click(id, mut cs, ...) -> i32`、`draw(px, py, p, cs, today_day, occs: Vec<tidebar.calendar.Occ>)`（宿主传入已展开事件，保持绘制无 bridge 依赖除 `draw` 本身）。
- ≥ 12 条测试：月网格 42 格位置/相邻月补位正确（跨 12 月→1 月、闰年 2 月 29 天、周一开始对齐用 `weekday_iso`）、翻月与回今天、选日期映射、事件点判断、所有几何在面板内不重叠。

## 契约与验证
- `blood check` ok、`blood test -k home_store` 与 `-k panel_calendar` 全绿；全量 `blood test` 跑一次全绿。
- `CONTRACT-S1-HOME-DATA.md` 写**可直接粘贴到 `main.blood` 的精确补丁**：①启动时 `load`（读 `%APPDATA%\Tidebar\home.json` → `board_from_json`，没有则 `board_new`）替换 `home_board = tidebar.notes.board_new()` 行；②每次 `home_click` 修改 Board 后或本地改动返回时 `save_board` 持久化（给出 `main.blood` 当前 `panel_id == 8` 点击块上下文，指明插入点）；③Home 的 `events` 参数从传空改为 `events_today_from_ics(ics_text, today_day)` 合并本地自建事件（`ics_text` 怎么首次读 `%APPDATA%\Tidebar\Tidebar-local.ics` 或 `calendar.ics` 目录，写明缓存节流 5s 不要每帧读盘！）；④Home 底部添加行点击 710 的输入流程最小方案（如打开现有计时器/启动输入对话框？看 `win/comp_host.cpp` 是否已有文本输入对话框 FFI——`prompt_hex_color` 是颜色专用；**若无通用文本输入对话框，提供一个 2 行方案：利用开始面板输入或建议 Hub 新增一个小文本输入框 API，在契约明确给 Hub 的 FFI 需求**，其余解析/落盘/合并全部做好）；⑤日历月视图接入：菜单 cmd 311、panel_id 13 的 open/draw/click/close 代码片段（符合 G3 的 `panel_id` 输入 + `pan_vis` 绘制结构，去读 `main.blood` 里 `panel_id == 10` 托盘面板是怎么接线的，照抄结构！）。
- commit 你的两个新文件，回报 commit + 测试数字。目标 40 分钟内完成。
