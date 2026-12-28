# CONTRACT-S1-HOME-DATA — S1 Home 数据持久化、快速添加与日历月视图面板（C-06 / C-07）

基线：`main` @ `7886c88`。S1 工作树分支 `TryWorld2026/s1-home-data`，**只新增了 2 个自有文件**，最终 HEAD `56d8bb4`（功能 commit `76029f8` + lint 清理 commit `56d8bb4`，5 行无行为变化：`Rect` 加 `Copy`、去掉 2 处多余 clone）：

| 文件 | 状态 | 说明 |
|---|---|---|
| `src/home_store.blood` | 新增（~980 行，12 条测试） | `namespace tidebar.home_store`：Board 无损 JSON 持久化 + 自定义事件 JSON + `.ics` 展开/按日拆分 + `parse_add` 一句输入解析 + `apply_add`/`apply_event` + `%APPDATA%\Tidebar` 原子读写 |
| `src/panel_calendar.blood` | 新增（~1010 行，13 条测试） | `namespace tidebar.panel_calendar`：420×480 日历月视图面板（`panel_id = 13`，菜单 `cmd = 311`）：6×7 周一首列月网格、今天/选中/补位日期样式、事件小圆点、选中日日程列表与空态、悬停态、纯 `hit`/`click` 状态机 |

**未改任何共享文件**：`main.blood`、`comp_host.cpp`、`native.h`、`package.blood`、`bridge.blood`、`notes.blood`、`calendar.blood`、`panel_home.blood` 全部未动（只读）。无需新增 `package.blood` 条目或 `provide` service —— 文件 IO 复用现有 `tidebar.bridge.Win.write_atomic` + `std.sys.Env`/`std.sys.Fs`（与 `settings.blood` 完全同款）。

## 0. 验证结果（本工作树 + 临时副本，均未运行 `tidebar.exe` / 无 GUI / 无系统状态改动）

工作树 `C:\Users\18225\orca\workspaces\Tidebar\s1-home-data`（最终 HEAD `56d8bb4`）：

- `blood check` → `ok: check`
- `blood test -k home_store` → `passed=12 failed=0`
- `blood test -k panel_calendar` → `passed=13 failed=0`
- 全量 `blood test` → **`507/507 passed`**（基线 482 + 25；在 `76029f8` 上跑；随后 `56d8bb4` 仅 lint 清理，已重跑 `blood check` + 两个模块测试全绿，按 lead 的 CPU 静默窗约定未再跑第二次全量）
- `blood lint --dead`：本模块 0 个 advice / error；仅剩目标为「接 main 补丁后才会消失」的 `unwired_export` 提示（`apply_add` / `parse_add` / `click` 等由 §3 补丁接线）
- `git show --stat`：仅 `src/home_store.blood`、`src/panel_calendar.blood`

临时副本（`../chat-scratch/.../tb-s1-patch`，仓库外的一份 `src/win/package.blood` 拷贝）套用本契约 §3 的 `main.blood` 完整补丁后：

- `blood check` → `ok: check`（清理后的 `56d8bb4` 文件已刷新重验）
- 全量 `blood test` → **`507/507 passed`**（在 `76029f8` 版本文件上跑；证明 §3 补丁类型正确、不破坏任何既有测试）
- 该临时副本已清理出工作树，不污染仓库。

## 1. `tidebar.home_store` API（`src/home_store.blood`）

### 1.1 常量与类型

```blood
pub const KIND_NONE: i32 = 0      // 空/无效
pub const KIND_TODO: i32 = 1      // 待办
pub const KIND_EVENT: i32 = 2     // 日程（写自定义事件列表）
pub const KIND_NOTE: i32 = 3      // 便签
pub const HOME_EVENTS_MAX: i32 = 8
pub const MAX_TODOS: i32 = 500
pub const MAX_NOTES: i32 = 200
pub const MAX_CUSTOM_EVENTS: i32 = 500
pub const CUSTOM_DUR_MAX: i32 = 525600
pub const BOARD_JSON_MAX_BYTES: u64 = 2097152
pub const EVENTS_JSON_MAX_BYTES: u64 = 1048576

@derive(std.Json) pub struct CustomEvent { id: i32, title: str, day: i32, start_min: i32, dur_min: i32, all_day: bool }
@derive(std.Json) pub struct EventStore  { next_id: i32, events: Vec<CustomEvent> }
pub struct AddPlan { kind: i32, text: str, day: i32, minute: i32, dur_min: i32 }
```

### 1.2 文件与路径（`needs` 标注在函数上）

| 函数 | 行为 |
|---|---|
| `home_dir() -> str` `needs { std.sys.Env }` | `%APPDATA%\Tidebar`（与 `settings.blood` 同目录；`APPDATA` 缺失返回 `""`） |
| `board_path() -> str` | `%APPDATA%\Tidebar\home.json` |
| `events_path() -> str` | `%APPDATA%\Tidebar\events.json` |
| `ics_candidates() -> Vec<str>` | 只读 `.ics` 候选（按优先级）：`Tidebar-local.ics`、`calendar.ics`、`calendar\Tidebar-local.ics`、`calendar\calendar.ics`（均在 `%APPDATA%\Tidebar` 下） |
| `load_ics_text() -> str` `needs { Env, Fs }` | 把存在的候选文件用 `\n` 拼接（`parse_ics` 忽略拼接边界）；没有则 `""`；永不写盘 |
| `write_home_file(path, text) -> bool` `needs { Win, Env, Fs, Arena }` | `make_dir_all(%APPDATA%\Tidebar)` 后用 `tidebar.bridge.Win.write_atomic`（tmp + flush + MoveFileEx） |
| `save_board(path, b) -> bool` | 原子写 `board_to_json(b)` |
| `load_board(path) -> Board` `needs { Fs }` | 文件缺失/不可读 → `notes.board_new()`；否则 `board_from_json(text)` |
| `save_events(path, evs) -> bool` / `load_events(path) -> Vec<CustomEvent>` | 同上，格式为 `EventStore` JSON |

### 1.3 Board JSON（C-06）

- `board_to_json(b: Board) -> str`：直接 `std.json.encode(b)`（`tidebar.notes.Board` 已有 `@derive(std.Json)`，字段 `next_todo_id / next_note_id / todos[{id,text,done,priority,due_day,created_day}] / notes[{id,text,color,pinned,updated_min}]` 全量无损，UTF-8 中文/引号/换行/emoji/反斜杠由 `std.json` 转义）。
- `board_from_json(s: str) -> Board`：
  - 长度 > `BOARD_JSON_MAX_BYTES`、空串、非 `{...}`、JSON 坏、字段缺失/类型错 → `tidebar.notes.board_new()`（不崩、`next_* = 1`）；
  - 合法 JSON → `sanitize_board`：
    1. `tidebar.notes.board_sanitize`（trim/clamp 文本、去掉空文本 todo、clamp priority/color/due_day、修 `next_*`）；
    2. 截断到 `MAX_TODOS` / `MAX_NOTES`（保留文件顺序前 N 条）；
    3. **id 修复**：`id <= 0` 或重复 id 改为下一个空闲 id（从 `next_*` 起递增），保证唯一；
    4. `next_todo_id` / `next_note_id` 推到 `max(现有 id, 修复分配 id) + 1` 之上 → 恢复后 `notes.todo_add` / `note_add` 绝不与旧 id 冲突。
- `sanitize_board(raw: Board) -> Board` 也公开导出（纯函数）。

### 1.4 自定义事件 JSON（快速添加的日程落盘）

- `events_to_json(evs: Vec<CustomEvent>) -> str` → `{"next_id":N,"events":[...]}`。
- `events_from_json(s: str) -> Vec<CustomEvent>`：坏 JSON / 空 / 超长 → 空 Vec；逐条 sanitize：`title` trim+clamp 到 `NOTE_TEXT_MAX`、空标题丢弃、`id<=0`/重复修复、`start_min` clamp 0..1439、`dur_min` clamp 1..`CUSTOM_DUR_MAX`、`all_day` 仅当 `start_min==0 && dur_min>=1440 && dur_min%1440==0` 才成立；最多 `MAX_CUSTOM_EVENTS` 条。
- 日程类 `apply_event` 的落盘由宿主调用 `save_events(events_path(), custom)` 完成（见 §3 补丁 `home_commit_add`）。

### 1.5 `.ics` → 展开/按日拆分/Home 行（C-07）

| 函数 | 行为 |
|---|---|
| `events_range(text, start_day, days) -> Vec<Occ>` | `calendar.expand(calendar.parse_ics(text), start_day, days)` 原始展开（窗口裁剪，每个事件每段时间一条） |
| `day_occs(raw, start_day, days) -> Vec<Occ>` | **按日拆分**：把每条 Occ 切成它在窗口内重叠的每一天一片（多日全天事件 → 每天都有一条 `00:00` 起 1440 分钟的 `all_day` 行；23:00–01:00 跨午夜 → 当天 `23:00` 60min + 次日 `00:00` 60min；窗口裁剪）。排序规则：绝对开始时间升序 → 同一时刻 `all_day` 优先 → 时长升序 |
| `custom_day_occs(custom, start_day, days) -> Vec<Occ>` | 自定义事件同样按日拆分（`summary = title`） |
| `occs_range_with_custom(text, custom, start_day, days) -> Vec<Occ>` | `.ics` + 自定义事件按日拆分后合并排序（Home / 月历面板统一数据源） |
| `occ_at_day(occs, day) -> Vec<Occ>` | `day_occs(occs, day, 1)`；对原始 `expand` 输出和已拆分输出都正确 |
| `events_today_from_ics(text, today_day) -> Vec<HomeEvent>` | 今天（含跨午夜/全天）→ `panel_home.event_from_occ`（`time` = `HH:MM` 或 `全天`，`title` = summary/`未命名日程`），排序，截断 ≤ `HOME_EVENTS_MAX`(8) |
| `events_today_with_custom(text, custom, today_day) -> Vec<HomeEvent>` | 同上，合并自定义事件（**Home 面板最终就用这个**） |
| `event_days_in_month(text, y, m) -> Vec<i32>` | 该月有事件的日号（升序去重，1..31），供月历小圆点预计算 |

### 1.6 一句输入解析（C-06 / C-07，「添加到今天」）

`parse_add(text: str, today_day: i32, now_min: i32) -> AddPlan`（`now_min` = 当天分钟数 0..1439，与 `calendar.parse_quick_add` 一致）：

| 输入示例 | `kind` | `text` | `day` / `minute` / `dur_min` |
|---|---|---|---|
| `明天下午3点 看牙医` | 2 | `看牙医` | `today+1` / `900` / `60` |
| `周五 14:00 开会`（今天=周一 2026-12-28） | 2 | `开会` | `today+4` / `840` / `60` |
| `lunch 13:00`（now=10:00） | 2 | `lunch` | `today` / `780` / `60` |
| `2小时后 电话`（now=10:00） | 2 | `电话` | `today` / `720` / `60` |
| `明天 写周报` / `明天 3天 出差` | 2 | `写周报` / `出差` | `today+1` / `0` / `1440` / `4320`（全天） |
| `待办 明天下午3点 看牙医` | 1 | `明天下午3点 看牙医` | `today` / `now_min` / `0`（前缀优先于自然语言） |
| `待办：买牛奶` / `todo: Buy milk` / `TODO ship release` | 1 | 去掉前缀与分隔符后的文本 | `today` / `now_min` / `0` |
| `todolist`（无分隔符粘连） | 1 | `todolist` | 普通待办 |
| `便签 记住带伞` / `note: remember this` / `便签：密码提示` | 3 | 去掉前缀后的文本 | `today` / `now_min` / `0` |
| 任意 `calendar.parse_quick_add` 不识别的非空文本（`买牛奶`、`call mom about dinner`） | 1 | 原文 trim | `today` / `now_min` / `0` |
| `""` / `"   "` / `待办 ` / `todo ` / `便签` / `note` | 0 | `""` | — |

- 分隔符：空格 / Tab / ASCII `:` / 全角 `：`；中英文前缀大小写不敏感（`TODO`/`Todo`）；前缀后粘连字符（`todolist`）不算前缀。
- `plan_is_all_day(plan) -> bool`：`kind==2 && minute==0 && dur_min>=1440 && dur_min%1440==0`。
- `apply_add(plan: AddPlan, mut b: Board, today_day: i32) -> i32`：
  - kind 1 → `notes.todo_add(mut b, text, 1, 0, today_day)`（优先级 normal、无 due），返回新 id（0 = 空文本/其他 kind）；
  - kind 3 → `notes.note_add(mut b, text, 0, today_day*1440 + minute)`（color 0，`updated_min` 取本地 epoch 分钟），返回新 id；
  - 其余返回 0、不改 Board。
- `apply_event(plan: AddPlan, mut evs: Vec<CustomEvent>, today_day: i32) -> i32`：仅 kind 2，追加到 `evs`，返回新 id（max id + 1；满 `MAX_CUSTOM_EVENTS` → 0）；`all_day = plan_is_all_day(plan)`，全天时 `start_min` 归 0。
- 落盘/合并：宿主在 `apply_add` 后 `save_board`，在 `apply_event` 后 `save_events`（§3 的 `home_commit_add` 已封装，两个都做了）。

## 2. `tidebar.panel_calendar` API（`src/panel_calendar.blood`）

### 2.1 尺寸 / 资源号 / 元素 id

- `W = 420.0`，`H = 480.0`，`PAD = 20.0`，`COL_W = (W - 2*PAD)/7 ≈ 54.2857`，`CELL_H = 42.0`，6 行 × 7 列 = `GRID_DAYS = 42`（固定月网格，周一首列）。
- 预留号：`panel_id = 13`、菜单 `cmd = 311`、surface 用现有面板通用 surface（与 Home/托盘/通知一致，G3 `pan_vis` 绘制）。
- `hit()` id：
  - `100` 上个月 ‹、`101` 下个月 ›、`102` 今天、`110..151` 网格单元（`row*7 + col`，0..41）
  - `210` 关闭 ×（与 `panel_tray.ID_CLOSE` / `panel_notify` 一致；`click()` 原样返回 210 给宿主 `sm_close = true`）
  - `-1` 无命中（标题空白、分隔线、日程行、页脚、空态、面板外均不响应）
- `click(id, mut cs, today) -> i32`：`100/101` 翻月、`102` 回今天、`110..151` 选中该格日期（补位月日期会把视图切到那个月）→ 本地改 `cs` 返回 `0`；`210` 返回 `ID_CLOSE`；其它返回 `0` 不改状态。
  - 翻月规则：`shift_month(mut cs, delta)` 的 `delta` 可任意正负（跨年正确）；原选中日不在新月份时选中日落到新月份 1 日（保证下半区日程与视图一致）。
  - `goto_today(mut cs, today)`：`y/m = 今天`、`sel_day = today`。
  - `select_day(mut cs, day)`：`sel_day = day` 并把 `y/m` 切到该日所在月。

### 2.2 纯函数

| 函数 | 行为 |
|---|---|
| `state_new(today) -> CalState` | `CalState { y, m, sel_day: today }`（`@derive(Copy)`） |
| `month_title(y, m) -> str` | `"2026年12月"` |
| `grid_start(cs) -> i32` | 当月 1 号所在周的周一（`first - (weekday_iso(first)-1)`） |
| `grid_day(cs, idx) -> i32` | 第 `idx` 格（0..41）的 epoch day；越界夹到 0..41 |
| `cell_index(cs, day) -> i32` | `day` 在 42 格中的下标；不在网格返回 `-1` |
| `in_view_month(cs, day) -> bool` | 补位月判断（false → 日期数字用 `p.faint`） |
| `weekday_header(i) -> str` | `一..日` |
| `day_title(day, today) -> str` | `"今天 · 12月28日 周一"` / `"12月29日 周二"` |
| `count_label(n) -> str` | `0 → "暂无日程"`，`n>0 → "共 N 项日程"` |
| `overflow_label(n) -> str` | `n > 3 → "还有 N-3 项"`，否则 `""` |
| `occ_overlaps_day(o, day) -> bool` | 与 `[day 00:00, day+1 00:00)` 区间重叠（全天/跨午夜/零时长都正确） |
| `has_event_on_day(occs, day) -> bool` | 月历小圆点；对原始 `expand` 输出和 `home_store.occs_range_with_custom` 的按日拆分输出都正确 |
| `occs_for_day(occs, day) -> Vec<Occ>` | 当天行（裁剪到当天、排序：all_day 先、再开始时间） |
| `rect/inside/title_rect/nav_rect(id)/week_rect(i)/grid_rect/cell_rect(idx)/cell_cx/cell_cy/divider_rect/day_head_rect/count_rect/row_rect(i)/list_rect/empty_text_rect/footer_rect` | 全部导出，`hit()`、`draw()` 与测试共用同一套几何 |

### 2.3 绘制与视觉（quality tokens，`docs/QUALITY-TOKENS.md`）

```blood
pub fn draw(px: f32, py: f32, p: tidebar.palette.Palette, cs: CalState, today: i32, occs: Vec<tidebar.calendar.Occ>)
    needs { tidebar.bridge.Win, std.mem.Arena }
pub fn draw_with_hover(px: f32, py: f32, p: tidebar.palette.Palette, cs: CalState, today: i32,
                       occs: Vec<tidebar.calendar.Occ>, hover: i32)
    needs { tidebar.bridge.Win, std.mem.Arena }
```

- **顶栏**（`y=14..44`）：`2026年12月`（22, 17.5pt bold）；`‹`(240..268) `›`(272..300) 28×28 `card_bg` 圆角 9（hover `raised_bg`）；`今天`(308..364) 56×28 胶囊 `accent 36%` 底 + `p.accent` 字（hover 64%）；`×`(372..400) 与托盘同配方（hover 34% 底 + `p.text`）。
- **星期头**（`y=52..66`）：`一..日` 10pt `p.dim`，列居中。
- **月网格**（`y=70..322`，每格 54.29×42）：
  - 今天：`p.accent` 实心圆 r=14.5 + `p.on_accent` 数字（bold）；今天且选中：内圈 `on_accent 170` 1.6px 描边环；
  - 仅选中：`raised_bg`（暗 16.5% / 浅 88%）圆 + `p.accent` 1.5px 描边环 + `p.text` bold；
  - 仅 hover：`p.text` 24%（暗）/16%（浅）柔圆；
  - 补位月数字 `p.faint`、当月 `p.text`；
  - 事件点：圆心下方 `cy+18` r=1.7：当月 `p.accent`、补位月 `p.dim`、今天 `p.on_accent`（落在 accent 圆上可见）。
- **分隔线**（`y=328`）：`line_bg`（暗 9% / 浅 8%）1px。
- **选中日**（`y=334..354`）：左 `今天 · 12月28日 周一`（今天用 `p.accent`，否则 `p.text`，12.5pt bold）；右 `共 N 项日程` / `暂无日程`（10.5pt `p.dim`）。
- **日程列表**（`y=360..452`，3 行 × 28 高、间距 4）：行底 `card_bg`（暗 6.5% / 浅 47% 白）圆角 9；左侧 3×18 accent 竖条；时间 `format_time_range`（`09:00 - 10:30` / `全天`）10.5pt bold；标题 12pt（空 summary → `未命名日程`，`fit_text` 截断）。
- **空态**：`y=387` 圆心 `accent 24%` 圆 + `—` accent 字；`y=410` `这一天还没有安排` 11.5pt `p.dim`。
- **页脚**（`y=456..474`）：左 `点击日期查看 · < > 翻月`（10.5pt `p.dim`）；右仅当选中日日程 > 3 条时显示 `还有 N 项`（不静默截断，另有 `共 N 项日程` 报总数）。
- 面板内所有矩形/圆/文字中心均落在 `[0,W]×[0,H]` 内，且各区块纵向不重叠（测试 `panel_calendar geometry stays inside the panel and never overlaps` 逐项断言）。

## 3. `src/main.blood` 精确补丁（已在一份临时副本整套套用并全量 507/507 通过）

基线 `7886c88` 的 `git apply --check` 已通过。Hub 可能已在并行修改 `main.blood`（cmd 292–309、switcher、截图等），若直接 `git apply` 冲突请按下面的锚点逐块粘贴；所有改动都在 `run_app()` 内，无需改 `provide` / `needs`（`run_app` 已具备 `tidebar.bridge.Win, std.sys.Env, std.sys.Fs, std.mem.Arena`）。

```diff
--- a/src/main.blood
+++ b/src/main.blood
@@ -1012,6 +1012,28 @@
     ""
 }
 
+// S1: parse the Home "add to today" line and persist the result (todo/note -> home.json,
+// event -> events.json). Returns true when something was added.
+priv fn home_commit_add(text: str, mut board: tidebar.notes.Board, mut custom: Vec<tidebar.home_store.CustomEvent>, today_day: i32, now_min: i32) -> bool
+    needs { tidebar.bridge.Win, std.sys.Env, std.sys.Fs, std.mem.Arena } {
+    let plan = tidebar.home_store.parse_add(text, today_day, now_min)
+    if plan.kind == tidebar.home_store.KIND_NONE { return false }
+    if plan.kind == tidebar.home_store.KIND_EVENT {
+        let eid = tidebar.home_store.apply_event(plan, mut custom, today_day)
+        if eid > 0 {
+            let _ = tidebar.home_store.save_events(tidebar.home_store.events_path(), custom)
+            return true
+        }
+        return false
+    }
+    let id = tidebar.home_store.apply_add(plan, mut board, today_day)
+    if id > 0 {
+        let _ = tidebar.home_store.save_board(tidebar.home_store.board_path(), board)
+        return true
+    }
+    false
+}
+
 // UTF-8 byte count clamped to the NUL-terminated payload of a `cap`-byte host buffer.
 priv fn clamp_len(n: i32, cap: i32) -> u64 {
     if n <= 0 { 0 } else if n > cap - 1 { (cap - 1).to_u64() } else { n.to_u64() }
@@ -1302,9 +1324,20 @@
     let tm_tab: i32 = 0
     let mono_ms: i64 = 0
     let md_frame: i32 = 0
-    let home_board = tidebar.notes.board_new()
-    let home_state = tidebar.panel_home.state_new()
     let today_day = tidebar.calendar.days_from_civil(date_num / 10000, (date_num / 100) % 100, date_num % 100)
+    // S1 (C-06/C-07): Board + local events load from %APPDATA%\Tidebar; .ics sources are read
+    // once here and refreshed at most every 5 s in the main loop (never in draw).
+    let home_board = tidebar.home_store.load_board(tidebar.home_store.board_path())
+    let home_state = tidebar.panel_home.state_new()
+    let home_custom: Vec<tidebar.home_store.CustomEvent> = tidebar.home_store.load_events(tidebar.home_store.events_path())
+    let ics_text = tidebar.home_store.load_ics_text()
+    let ics_ms: i32 = 0
+    let home_add_on = false
+    let home_add_q = ""
+    // S1 calendar month panel (panel_id = 13): view state + cached per-day occurrences.
+    let cal_state = tidebar.panel_calendar.state_new(today_day)
+    let cal_occs: Vec<tidebar.calendar.Occ> = Vec.new()
+    let cal_hover: i32 = -1
 
     // D-03/X-09 tray panel state (panel_id = 10): snapshot from the UIA tray host taken once
     // when the panel opens (never inside draw); `tr_order[s]` maps a display slot to the
@@ -1422,6 +1455,22 @@
             }
         }
 
+        // S1 (C-07): throttled local .ics refresh (one read per 5 s; never in draw).
+        ics_ms += dt_ms
+        if ics_ms >= 5000 {
+            ics_ms = 0
+            let nt = tidebar.home_store.load_ics_text()
+            if nt != ics_text {
+                ics_text = nt
+                if panel_id == 13 {
+                    cal_occs = tidebar.home_store.occs_range_with_custom(ics_text, home_custom,
+                        tidebar.panel_calendar.grid_start(cal_state), tidebar.panel_calendar.GRID_DAYS)
+                    repaint = true
+                }
+                if panel_id == 8 { repaint = true }
+            }
+        }
+
         // Global hotkeys: Win tap -> start menu, Win+V -> clipboard panel.
         let hk_buf = std.bytes.Bytes.zeroed(128)
         let hk_n = tidebar.bridge_keys.Native.poll(mut hk_buf)
@@ -2069,6 +2118,8 @@
                         panel_h = tidebar.panel_home.H
                         prev_on = false
                         ov_on = false
+                        home_add_on = false
+                        home_add_q = ""
                         tidebar.bridge.Win.set_key_mode(0)
                         repaint = true
                     } else if cmd == 289 {
@@ -2124,6 +2175,19 @@
                         nt_order = no
                         tidebar.bridge.Win.set_key_mode(1)
                         repaint = true
+                    } else if cmd == 311 {
+                        // S1 (C-06/C-07): calendar month panel, panel_id = 13.
+                        cal_state = tidebar.panel_calendar.state_new(today_day)
+                        cal_occs = tidebar.home_store.occs_range_with_custom(ics_text, home_custom,
+                            tidebar.panel_calendar.grid_start(cal_state), tidebar.panel_calendar.GRID_DAYS)
+                        cal_hover = -1
+                        panel_id = 13
+                        panel_w = tidebar.panel_calendar.W
+                        panel_h = tidebar.panel_calendar.H
+                        prev_on = false
+                        ov_on = false
+                        tidebar.bridge.Win.set_key_mode(0)
+                        repaint = true
                     } else if cmd == 160 {
                         tidebar.bridge.Win.open_settings_folder()
                     } else if cmd == 161 {
@@ -2145,6 +2209,7 @@
                 let sm_nspec = tidebar.panel_start.special_count(sm_res)
                 let sm_total = tidebar.panel_start.total_rows(sm_nspec, sm_rank.len().to_i32())
                 let sm_close = false
+                let home_add_esc = false
                 if panel_id == 1 {
                     if ev.kind == 9 {
                         if ev.wheel >= 32 {
@@ -2346,15 +2411,42 @@
                         }
                     }
                 } else if panel_id == 8 {
-                    // G4 Home new API: local changes (tab, todo toggle, calendar) return 0;
-                    // host actions come back as the element id. Events have no local source yet.
-                    if ev.kind == 1 && in_panel {
+                    // S1 (C-06/C-07): events come from the local .ics cache merged with quick-add
+                    // events; todo toggles persist to home.json; 710 opens the inline add input.
+                    if home_add_on && ev.kind == 9 {
+                        if ev.wheel >= 32 {
+                            home_add_q = tidebar.panel_start.push_cp(home_add_q, ev.wheel)
+                            repaint = true
+                        }
+                    } else if home_add_on && ev.kind == 8 {
+                        let vk = ev.pad
+                        if vk == 8 {
+                            if std.text.len(home_add_q) > 0 {
+                                home_add_q = tidebar.panel_start.drop_last_cp(home_add_q)
+                                repaint = true
+                            }
+                        } else if vk == 13 {
+                            let _ = home_commit_add(home_add_q, mut home_board, mut home_custom, today_day, mins)
+                            home_add_q = ""
+                            home_add_on = false
+                            tidebar.bridge.Win.set_key_mode(0)
+                            repaint = true
+                        } else if vk == 27 {
+                            home_add_q = ""
+                            home_add_on = false
+                            home_add_esc = true
+                            tidebar.bridge.Win.set_key_mode(0)
+                            repaint = true
+                        }
+                    } else if ev.kind == 1 && in_panel {
                         let hid = tidebar.panel_home.home_hit(home_state, ev.x - pf_ev.rect.x, ev.y - pf_ev.rect.y)
                         if hid >= 0 {
                             let hc = tidebar.panel_home.clips_from_history(cl_hist, mins, 4)
-                            let he: Vec<tidebar.panel_home.HomeEvent> = Vec.new()
+                            let he = tidebar.home_store.events_today_with_custom(ics_text, home_custom, today_day)
                             let act = tidebar.panel_home.home_click(hid, mut home_state, mut home_board, today_day, hc, he)
-                            if act >= 300 && act <= 302 {
+                            if act == 0 && hid >= tidebar.panel_home.TODO_ID_BASE && hid < tidebar.panel_home.TODO_ID_BASE + tidebar.panel_home.TODO_VISIBLE {
+                                let _ = tidebar.home_store.save_board(tidebar.home_store.board_path(), home_board)
+                            } else if act >= 300 && act <= 302 {
                                 let _ = tidebar.bridge_media.Native.control(tidebar.panel_home.music_cmd_for_id(act))
                             } else if act == 400 {
                                 // Timer chip opens the timer panel (Smooth parity).
@@ -2377,6 +2469,11 @@
                                     let raw = std.bytes.of_str(hc[ri].text)
                                     let _ = tidebar.bridge_clip.Native.write_text(raw.view_of())
                                 }
+                            } else if act == 710 {
+                                // Bottom add row: capture text inline with the start-panel key ring.
+                                home_add_on = true
+                                home_add_q = ""
+                                tidebar.bridge.Win.set_key_mode(1)
                             }
                             repaint = true
                         }
@@ -2497,6 +2594,30 @@
                         nt_scroll = tidebar.notify.clamp_scroll(nt_scroll + (if ev.wheel < 0 { 1 } else { -1 }), nt_n)
                         repaint = true
                     }
+                } else if panel_id == 13 {
+                    // S1: calendar month panel — local month/day changes update cal_state; the
+                    // cached occurrences refresh only when the shown month changes.
+                    if ev.kind == 3 {
+                        let hov = if in_panel { tidebar.panel_calendar.hit(ev.x - pf_ev.rect.x, ev.y - pf_ev.rect.y) } else { -1 }
+                        if hov != cal_hover {
+                            cal_hover = hov
+                            repaint = true
+                        }
+                    } else if ev.kind == 1 && in_panel {
+                        let cid = tidebar.panel_calendar.hit(ev.x - pf_ev.rect.x, ev.y - pf_ev.rect.y)
+                        if cid >= 0 {
+                            let vy0 = cal_state.y
+                            let vm0 = cal_state.m
+                            let cact = tidebar.panel_calendar.click(cid, mut cal_state, today_day)
+                            if cact == tidebar.panel_calendar.ID_CLOSE {
+                                sm_close = true
+                            } else if cal_state.y != vy0 || cal_state.m != vm0 {
+                                cal_occs = tidebar.home_store.occs_range_with_custom(ics_text, home_custom,
+                                    tidebar.panel_calendar.grid_start(cal_state), tidebar.panel_calendar.GRID_DAYS)
+                            }
+                            repaint = true
+                        }
+                    }
                 } else if panel_id == 5 {
                     if ev.kind == 1 && in_panel {
                         let sid = tidebar.panel_settings.hit(ev.x - pf_ev.rect.x, ev.y - pf_ev.rect.y)
@@ -2593,7 +2714,7 @@
                         }
                     }
                 }
-                if ev.kind == 8 && ev.pad == 27 {
+                if ev.kind == 8 && ev.pad == 27 && !home_add_esc {
                     sm_close = true
                 } else if ev.kind == 2 && !in_panel {
                     // Release outside closes the panel, unless this press switched panels (a shorter
@@ -2619,6 +2740,8 @@
                     // retracts into the bar; it is released once the panel has collapsed (or on
                     // the next open). panel_id returns to 0 right away so no closed-panel input fires.
                     if panel_id == 6 { pan_release_shot = true }
+                    home_add_on = false
+                    home_add_q = ""
                     panel_id = 0
                     tidebar.bridge.Win.set_key_mode(0)
                     repaint = true
@@ -3265,9 +3388,27 @@
                     tidebar.panel_media.draw(pf_vis.rect.x, pf_vis.rect.y, p, md_frame)
                 } else if pan_vis == 8 {
                     let hc = tidebar.panel_home.clips_from_history(cl_hist, mins, 4)
-                    let he: Vec<tidebar.panel_home.HomeEvent> = Vec.new()
+                    let he = tidebar.home_store.events_today_with_custom(ics_text, home_custom, today_day)
                     tidebar.panel_home.home_draw(pf_vis.rect.x, pf_vis.rect.y, p, home_state, home_board, today_day,
                         mins, home_timer_label(tm, pm, mono_ms), hc, he)
+                    if home_add_on {
+                        // S1: inline add overlay over the bottom "添加到今天" row (Home keeps its own draw).
+                        let ax = pf_vis.rect.x + tidebar.panel_home.ADD_X
+                        let ay = pf_vis.rect.y + tidebar.panel_home.ADD_Y
+                        tidebar.draw.rr(ax, ay, tidebar.panel_home.ADD_W, tidebar.panel_home.ADD_H, tidebar.panel_home.ADD_R,
+                                        tidebar.panel_home.with_alpha(p.text, 34))
+                        tidebar.draw.circle(ax + 24.0, ay + tidebar.panel_home.ADD_H * 0.5, 10.0, tidebar.panel_home.with_alpha(p.accent, 46))
+                        let empty_q = std.text.len(home_add_q) == 0
+                        let shown = if empty_q {
+                            "键入待办或日程，如「明天下午3点 看牙医」· 回车添加 · Esc 取消"
+                        } else {
+                            "${home_add_q}▏"
+                        }
+                        let qw = tidebar.panel_home.ADD_W - 54.0
+                        tidebar.draw.label(tidebar.panel_home.fit_text(shown, qw, tidebar.panel_home.SIZE_ADD),
+                                           ax + 42.0, ay, qw, tidebar.panel_home.ADD_H, tidebar.panel_home.SIZE_ADD,
+                                           if empty_q { p.dim } else { p.text }, 0, 0)
+                    }
                 } else if pan_vis == 9 {
                     let now_s = tidebar.bridge.Win.unix_now()
                     tidebar.panel_ai.draw(pf_vis.rect.x, pf_vis.rect.y, p,
@@ -3278,6 +3419,9 @@
                 } else if pan_vis == 11 {
                     tidebar.panel_notify.draw(pf_vis.rect.x, pf_vis.rect.y, p, nt_status, nt_items,
                                               nt_sel, nt_scroll, nt_hover)
+                } else if pan_vis == 13 {
+                    tidebar.panel_calendar.draw_with_hover(pf_vis.rect.x, pf_vis.rect.y, p, cal_state, today_day,
+                                                           cal_occs, cal_hover)
                 } else if pan_vis == 5 {
                     tidebar.panel_settings.draw(pf_vis.rect.x, pf_vis.rect.y, p, set_lang, set_page, set_autostart)
                 } else if pan_vis == 6 {
```

### 3.1 锚点对应说明（若 `git apply` 因 Hub 并行改动冲突，按此逐块粘贴）

1. **`home_commit_add`**：插在 `priv fn home_timer_label(...) { ... }` 之后、`priv fn clamp_len` 之前（约 1014 行）。
2. **状态初始化**：替换 `let home_board = tidebar.notes.board_new()` / `let home_state = ...` 两行，并把 `today_day` 提到前面（约 1305 行）。新增 `home_custom / ics_text / ics_ms / home_add_on / home_add_q / cal_state / cal_occs / cal_hover`。
3. **`.ics` 5 秒节流刷新**：插在主循环剪贴板 watcher（`cl_ms >= 400 { ... }` 块，约 1404–1423 行）之后、`// Global hotkeys` 之前。只在内容变化时更新 `ics_text`；月历打开时重算 `cal_occs`，Home 打开时置 `repaint`。**不在 draw 里读盘**。
4. **cmd 288（Home 打开）**：在 `set_key_mode(0)` 前补 `home_add_on = false` / `home_add_q = ""`（约 2067 行）。
5. **cmd 311（日历打开）**：插在 `cmd == 291` 块之后、`cmd == 160` 之前（约 2126 行）：初始化 `cal_state`、按当前月网格算 `cal_occs`（`grid_start(cal_state)` + `GRID_DAYS=42`）、`panel_id = 13`、`panel_w/h = panel_calendar.W/H`、`prev_on = ov_on = false`、`set_key_mode(0)`。
6. **`let home_add_esc = false`**：紧跟 `let sm_close = false`（约 2147 行）。
7. **`panel_id == 8` 块整体替换**（约 2348–2383 行）：
   - 输入态（`home_add_on`）时接管 `ev.kind == 9`（`ev.wheel >= 32` 追加码点，复用 `panel_start.push_cp`）与 `ev.kind == 8`（`vk == 8` 退格 `drop_last_cp`、`vk == 13` 回车提交并 `set_key_mode(0)`、`vk == 27` Esc 取消并 `home_add_esc = true`）；
   - 非输入态点击：`he = home_store.events_today_with_custom(ics_text, home_custom, today_day)`；todo 行点击（`act == 0 && hid ∈ [TODO_ID_BASE, TODO_ID_BASE+TODO_VISIBLE)`）后 `save_board`；`act == 710` 进入输入态（`home_add_on = true; home_add_q = ""; set_key_mode(1)`）。
8. **`panel_id == 13` 点击块**：插在 `panel_id == 11` 块之后、`panel_id == 5` 之前（约 2499 行）：`ev.kind == 3` 更新 `cal_hover`；`ev.kind == 1 && in_panel` 调 `panel_calendar.click(cid, mut cal_state, today_day)`，`ID_CLOSE` → `sm_close = true`；月份变化时重算 `cal_occs`（选中日变化不重算，纯状态）。
9. **Esc 守卫**：`if ev.kind == 8 && ev.pad == 27 && !home_add_esc {`（约 2596 行）——保证输入态 Esc 只取消输入、不关整块面板。
10. **`sm_close` 收尾**：在 `if panel_id == 6 { pan_release_shot = true }` 后补 `home_add_on = false` / `home_add_q = ""`（约 2621 行）。
11. **`pan_vis == 8` 绘制**（约 3266 行）：`he` 换成 `events_today_with_custom(...)`；`home_draw` 之后若 `home_add_on`，在 `panel_home.ADD_*` 行位置叠画输入胶囊（`with_alpha(p.text, 34)` 底、accent 46% 圆、占位文案或 `"${home_add_q}▏"`，`fit_text` 限宽 `ADD_W-54`）——**不改 `panel_home.blood`**，Home 原绘制完全保留。
12. **`pan_vis == 13` 绘制**：插在 `pan_vis == 11` 之后、`pan_vis == 5` 之前（约 3281 行）：`tidebar.panel_calendar.draw_with_hover(pf_vis.rect.x, pf_vis.rect.y, p, cal_state, today_day, cal_occs, cal_hover)`。

### 3.2 行为说明

- **启动加载**：`home_board` 从 `%APPDATA%\Tidebar\home.json` 读（缺失/损坏 → 空 Board）；`home_custom` 从 `events.json` 读；`ics_text` 从候选 `.ics` 读一次。
- **持久化时机**：Home todo 勾选后立即 `save_board`（写入量小、点击触发，非每帧）；输入提交后 `home_commit_add` 内落盘 todo/note 或 event；月历/Home 其余只读操作不写盘。
- **缓存节流**：`.ics` 只在主循环每 ≥5 s 读一次（`ics_ms += dt_ms`），内容未变不触发重绘；Home 每次重绘用内存里的 `ics_text` 纯计算今日日程；月历在打开和翻月/补位日期点击改变月份时重算 42 天 `cal_occs`。
- **输入交互**：点 Home 底部 `添加到今天`（id 710）→ 行内出现输入胶囊 → 输入法/键盘经现有 `ev.kind 9` 码点与 `ev.kind 8` 键码（与开始菜单/剪贴板同一条 key ring）→ 回车提交、Esc 只取消输入；再点其它 Home 元素仍可正常操作；面板被外部关闭时输入态自动清理。
- **今日日程数据流**：`ics_text`(本地 .ics) + `home_custom`(快速添加日程) → `events_today_with_custom` → `home_click` / `home_draw` 的 `events` 参数（Home 的 日程 tab 显示前 4 条、agenda 显示前 2 条；最多 8 条）。

## 4. `win/comp_host.cpp` 菜单补丁（归 Hub / integrator；S1 未改）

在 `win/comp_host.cpp` 约 2135 行 `AppendMenuW(mpn, MF_STRING, 291, L"通知中心");` 之后加一行（与 S5 的 310、S6 的 312 等新菜单同处合并即可）：

```diff
         AppendMenuW(mpn, MF_STRING, 290, L"系统托盘");
         AppendMenuW(mpn, MF_STRING, 291, L"通知中心");
+        AppendMenuW(mpn, MF_STRING, 311, L"日历月视图");
         AppendMenuW(m, MF_POPUP | MF_STRING, reinterpret_cast<UINT_PTR>(mpn), L"面板与工具");
```

（`cmd == 311` 的 Blood 处理已在 §3 补丁内；无需新 `provide`、无需新 C++ 符号、无需改 `package.blood`。）

## 5. 给 Hub 的可选 Wave B FFI 需求（通用文本输入对话框；**当前非必需**）

`win/comp_host.cpp` 目前只有 `tb_prompt_hex_color`（颜色专用），没有通用文本输入。S1 已用「`set_key_mode(1)` + 面板内联输入胶囊」完成最小可用方案（§3 补丁 7/11），**不阻塞**任何 PRD 验收。若 Wave B 要做系统级文本输入对话框（供 Home 快速添加、日历添加、搜索重命名等复用），建议 Hub 在 `win/win_enum.cpp` 照 `prompt_hex_color`（约 1578–1635 行）复制一个通用版并在 `comp_host.cpp` 导出：

```cpp
// win/comp_host.cpp
__declspec(dllexport) int32_t tb_prompt_text(const uint8_t* title, size_t title_len,
                                             const uint8_t* init, size_t init_len,
                                             uint8_t* out, size_t cap);
// 返回写入 out 的 UTF-8 字节数（不含 NUL，out 以 NUL 结尾）；取消返回 -1。
```

```blood
// src/bridge.blood（extern service Win 内）
fn prompt_text(title_addr: u64, title_len: u64, init_addr: u64, init_len: u64, mut out: [u8]) -> i32 = "tb_prompt_text";
```

接入方式：`panel_id == 8` 的 `act == 710` 分支改为弹框取文本 `q`，非空时调用现有 `home_commit_add(q, mut home_board, mut home_custom, today_day, mins)` 即可——解析、落盘、合并、重绘全部复用本契约代码。S1 不需要修改任何自有文件。

## 6. 已知边界 / 诚实说明

1. **未做 GUI 实机验证**（按铁律）：S1 只运行了 `blood check` / `blood test` 与仓库外副本编译；真实渲染与输入法/CJK 输入需 Hub/lead 合入后在实机验收（清单见 §7）。
2. **`panel_home.blood` 未改**（不在 S1 文件清单）：
   - Home 的周历条圆点仍只标今天（`cal_day_has_dot` 由 `panel_home` 决定）；**完整事件圆点在新的月视图面板（panel_id 13）**。
   - Home 顶部 日程 tab 只显示前 4 条、agenda 前 2 条（最多 8 条数据已传入，其余可在月历面板看）。
   - Home 目前没有 Todo 删除/改优先级/到期日的按钮 UI 与便签展示区；Board 数据层/JSON 持久化已完整支持（`notes` 全部字段 + `note_add`/`todo_remove`/`todo_edit`/`todo_set_priority`/`todo_set_due`），后续 UI 接线后在对应操作后调用 `home_store.save_board(board_path(), home_board)` 即可（本补丁已覆盖新增/勾选）。
   - 输入胶囊是 main 在 `home_draw` 之后叠画（复用 `panel_home.ADD_*` 常量与 `fit_text`），不改 Home 绘制；输入时不显示光标闪烁动画（静态 `▏`），接受 IME/`ev.kind 9` 码点（与开始菜单搜索同一条路径）。
3. **C-07「写入 `Tidebar-local.ics`」**：按本任务设计，快速添加的日程写入 `%APPDATA%\Tidebar\events.json`（`EventStore` JSON），并与 `.ics` 合并输出；**不写 `.ics` 文件**。`Tidebar-local.ics` 仍是只读候选源（若用户手工放入也会被读入）。如后续要求严格 ICS 落盘，可加一个 `CustomEvent -> VEVENT` 纯序列化函数并把 `Tidebar-local.ics` 从只读候选中拆出，避免与 `events.json` 重复。
4. **`.ics` 目录扫描**：只读固定候选路径（§1.2），不枚举文件夹（`std.sys.Fs` 用法与 `settings.blood` 一致）；RRULE/EXDATE/TZID 等解析能力沿用既有 `tidebar.calendar`（本次未改动）。
5. **`today_day` 跨午夜**：沿用 `main.blood` 现状（启动时由 `date_num` 算一次）；长时间跨午夜后 Home/月历的「今天」不会自动滚动，属既有宿主限制。
6. **`save_board` 时机**：只在 Home todo 勾选（`hid ∈ 100..104`）与快速添加提交时写盘；若未来在 Home 外的地方修改 `home_board`，宿主需自行调用 `save_board`。

## 7. 合入后的实机验收清单（由 Hub / lead 执行，S1 未运行 `tidebar.exe`）

1. `git apply` §3 补丁 + §4 菜单行；`blood check` → ok；`blood test` → 507/507。
2. 打开 Home（菜单 288）：
   - 勾选一条 Todo → `%APPDATA%\Tidebar\home.json` 出现/更新，该条 `done:true`；重启 Tidebar 后该条仍为已完成（不在待办列表）。
   - 删掉/备份 `home.json` 后再开 → 正常空 Board 不崩；放入一个损坏的 `home.json` → 回退空 Board 不崩。
3. 点 Home 底部「添加到今天」行（id 710）→ 出现输入胶囊：
   - 输入 `买牛奶` + 回车 → 待办列表新增 `买牛奶`，`home.json` 写入；重启后仍在。
   - 输入 `便签 记住带伞` + 回车 → `home.json` 的 `notes` 新增一条（color 0）；重启后仍在。
   - 输入 `明天下午3点 看牙医` + 回车 → `events.json` 新增事件；Home 输入态退出。
   - Esc 只取消输入、面板不关闭。
4. 本地 `.ics`：样例文件放到 `%APPDATA%\Tidebar\calendar.ics`（或 `calendar\Tidebar-local.ics`）→ 5 秒内 Home 日程 tab/agenda 出现今日事件（含全天「全天」与跨午夜「00:00」）；修改文件 → 5 秒内更新；删除文件 → 5 秒内清空。
5. 菜单「面板与工具 → 日历月视图」（cmd 311）→ 420×480 面板（panel_id 13）：
   - 标题 `2026年12月`、‹ › 翻月跨年正确、「今天」回跳并选中今天；× 与 Esc 关闭。
   - 网格周一为首列；补位月日期淡显；今天 accent 圆；点击任意日期选中（选中环）且下半区显示该日日程/空态「这一天还没有安排」；点击补位月日期跳转该月。
   - 有事件日期下方出现小圆点（含 `.ics` 事件与快速添加的 `events.json` 事件）；超过 3 条时页脚显示「还有 N 项」，标题右侧显示总条数。
   - 鼠标悬停按钮/日期出现柔和 hover 态。
6. 回归：开始菜单、剪贴板、计时器、通知中心、托盘等既有面板的键盘/点击行为不变（补丁只在 `panel_id == 8/13` 与 `home` 输入态分支生效；`home_add_esc` 仅在输入态 Esc 时为 true）。

## 8. 预留号确认

- 使用：`panel_id = 13`（日历月视图）、菜单 `cmd = 311`。
- 未占用：`panel_id 12/14`、`cmd 310/312`、surface 13/14/15、`cmd 292–309`。
