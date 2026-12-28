# S1 状态 — Home 数据持久化、快速添加与日历月视图面板（C-06 / C-07）

- 负责人：S1（s1-home-data）
- 工作树：`C:\Users\18225\orca\workspaces\Tidebar\s1-home-data`，分支 `TryWorld2026/s1-home-data`，基线 `7886c88`
- 契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-S1-HOME-DATA.md`（含已编译验证的 `main.blood` 完整补丁 + `comp_host.cpp` 菜单行）

## 当前状态：完成（已 commit，待 integrator 合入 main 补丁 + 实机验收）

- Commit：`56d8bb4`（最终 HEAD；功能 `76029f8` + lint 清理 `56d8bb4`，仅 2 个自有新文件，未 push、未 merge main、未改任何共享文件）
- `git show --stat`：`src/home_store.blood`（新，12 测试）、`src/panel_calendar.blood`（新，13 测试）
- 本工作树：`blood check` → ok；`blood test -k home_store` 12/12；`blood test -k panel_calendar` 13/13；全量 `blood test` → **507/507 passed**（基线 482 + 25，在 `76029f8` 上跑；`56d8bb4` 仅 5 行 lint 清理，已重跑 check + 两模块测试全绿，未再跑第二次全量以避开 lead 的 CPU 静默窗）
- 仓库外临时副本套用契约 §3 的 `main.blood` 补丁后：`blood check` → ok（`56d8bb4` 刷新重验）、全量 `blood test` → **507/507 passed**（`76029f8` 版本）；`git apply --check` 对基线 `7886c88` 通过
- `blood lint --dead`：本模块 0 advice / error（仅剩接线后消失的 `unwired_export` 提示）
- 未做（按铁律）：未运行 `tidebar.exe`、未做任何 GUI verify / 模拟输入 / 系统状态改动。实机验收由 Hub/lead 合入后执行（清单见契约 §7）。

### 已完成

- `src/home_store.blood`（新，namespace `tidebar.home_store`）：
  - Board 无损 JSON：`board_to_json`/`board_from_json`（`std.json`，与 `notes.board_encode` 同格式）；坏/缺字段/超 2MB → `board_new()`；`sanitize_board` 上限 500 todos / 200 notes、`id<=0`/重复 id 修复、`next_*` 推过所有 id；输出 `%APPDATA%\Tidebar\home.json`。
  - 自定义事件存储：`CustomEvent`/`EventStore`、`events_to_json`/`events_from_json`（sanitize）、`events.json`。
  - `.ics` 数据桥：`events_range`（原始 expand）、`day_occs`（按日拆分：多日全天/跨午夜）、`custom_day_occs`、`occs_range_with_custom`、`occ_at_day`、`events_today_from_ics`、`events_today_with_custom`（≤8 条、按开始时间、全天优先）、`event_days_in_month`。
  - 一句输入：`parse_add`（`待办/todo`、`便签/note` 前缀 → 1/3；`calendar.parse_quick_add` 命中 → 2；其余非空文本 → 普通待办；空白/空前缀 → 0）、`plan_is_all_day`、`apply_add`（todo/note → 新 id）、`apply_event`（日程 → 自定义事件列表新 id）。
  - 文件助手：`home_dir/board_path/events_path/ics_candidates/load_ics_text/write_home_file/save_board/load_board/save_events/load_events`（`std.sys.Env` + `std.sys.Fs` + `tidebar.bridge.Win.write_atomic`，与 `settings.blood` 同款；.ics 只读，候选：`Tidebar-local.ics`、`calendar.ics`、`calendar\Tidebar-local.ics`、`calendar\calendar.ics`）。
- `src/panel_calendar.blood`（新，namespace `tidebar.panel_calendar`）：
  - 420×480 月视图面板（`panel_id = 13`、`cmd = 311`）：顶栏 `2026年12月` + `‹ ›`(100/101) + `今天`(102) + `×`(210)；星期头 `一..日`；6×7 周一首列格（110..151，补位月 `p.faint`、今天 accent 圆、选中 `raised+accent 环`、今天+选中内环、hover 圆、事件小圆点）；选中日标题+计数、3 行日程（`format_time_range` + 标题）、空态「这一天还没有安排」、页脚提示+溢出「还有 N 项」。
  - 纯状态机：`state_new / shift_month / goto_today / select_day`（翻月选中日不在新月 → 落到 1 日；点补位日期 → 视图跳到该月）、`grid_start/grid_day/cell_index/in_view_month/month_title/weekday_header/day_title/count_label/overflow_label`、`occ_overlaps_day/has_event_on_day/occs_for_day`、全部几何 helper、`hit/click/draw/draw_with_hover`。
  - 13 条测试覆盖：网格对齐（2026-12 周二起、2026-03 周日起、2026-06 周一起、2027-02 周一起）、2024 闰年 2/29、2026 非闰 2 月、翻月跨年与大 delta、选日期/补位跳月、hit 按钮/42 格/边角/空白、事件重叠与跨午夜拆分、几何全在面板内且不重叠、全部 12+ 个月 6 行覆盖。
- 契约 `CONTRACT-S1-HOME-DATA.md`：
  - §3 `main.blood` 完整 unified diff（12 处改动：`home_commit_add` 助手、状态加载、5s `.ics` 节流、Home 勾选落盘、`act == 710` 行内输入胶囊（复用 `set_key_mode` + `ev.kind 8/9`）、`pan_vis == 8` 合并事件 + 输入叠画、`cmd == 311` / `panel_id == 13` / `pan_vis == 13` 月历接线、`home_add_esc` Esc 守卫、`sm_close` 清理）。
  - §4 `comp_host.cpp` 菜单加 `AppendMenuW(mpn, MF_STRING, 311, L"日历月视图");`（归 Hub）。
  - §5 可选的 Wave B 通用文本输入 FFI `tb_prompt_text` 规格（非必需，当前行内输入已可用）。
  - §6 诚实边界（未改 `panel_home.blood`；快速添加日程落 `events.json` 而非写 `Tidebar-local.ics`；`.ics` 目录不枚举；`today_day` 仍启动时计算一次；Home 目前无 Todo 删除/便签展示 UI）。
  - §7 实机验收清单（待 Hub/lead）。

### 待办（integrator / lead）

- [ ] 合入 §3 `main.blood` 补丁（`git apply` 或按 §3.1 锚点；Hub 可能并行改了 `main.blood`，冲突时按锚点粘）与 §4 `comp_host.cpp` 菜单行。
- [ ] 合入后 `blood check` + 全量 `blood test`（期望 507/507）并实机验收 §7。
- [ ] 如需严格满足 PRD C-07「写入 Tidebar-local.ics」，后续加 CustomEvent→VEVENT 序列化并停用 `Tidebar-local.ics` 读取候选（未阻塞当前交付）。

### 关键决策摘要

- Board JSON 复用 `std.json`（与 `notes.blood` 一致），未手写解析器；`home.json` 与 `notes.board_encode` 输出同构。
- 自定义日程走 `events.json`（任务指定设计），`.ics` 文件只读；两者在 `occs_range_with_custom` / `events_today_with_custom` 合并。
- 月历 42 格固定 6 行（`GRID_DAYS = 42`），宿主用 `home_store.occs_range_with_custom(ics, custom, panel_calendar.grid_start(cs), 42)` 传 `occs`；翻月时重算，选日期不重算。
- 日历面板 id 区间避开 Home/托盘/通知：`100/101/102` 按钮、`110..151` 网格、`210` 关闭（与托盘/通知同号语义）。
- 输入方案零 C++ 改动：`set_key_mode(1)` + `panel_start.push_cp/drop_last_cp` + main 绘制叠层；Esc 用 `home_add_esc` 避免同时触发全局关面板。
