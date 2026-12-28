# CONTRACT-ICS-LOCAL — PRD C-07 字面验收：快速添加日程写入 `Tidebar-local.ics`（RFC 5545 序列化 + 多源合并）

**交付文件（唯一新建）**：`src/ics_local.blood` — namespace `tidebar.ics_local`，零 extern service，纯 Blood；未改 `calendar.blood` / `home_store.blood` / `main.blood` 或任何现有文件。

**PRD C-07 字面要求**：本地可写日历文件名固定为 **`Tidebar-local.ics`**，存放路径 **`%APPDATA%\Tidebar\Tidebar-local.ics`**（`tidebar.home_store.ics_candidates()[0]` 已指向同一路径；`home_store.ics_candidates()` 其余项 `calendar.ics` / `calendar\Tidebar-local.ics` / `calendar\calendar.ics` 视为**只读外部订阅**，本模块与宿主接线从不写它们；本地写入只走 `Tidebar-local.ics`）。

---

## 1. 模块 API（全部纯函数，无时钟/无文件 IO）

```blood
pub const LOCAL_FILE_NAME: str = "Tidebar-local.ics"
pub const PRODID: str = "-//Tidebar//Local//CN"
pub const MAX_LINE_BYTES: u64 = 75
pub const CRLF: str = "\r\n"

// 转义（SUMMARY/UID 等 TEXT 值）：\ -> \\, ; -> \;, , -> \,, 换行(LF/CR/CRLF) -> \n
pub fn escape_text(s: str) -> str
// RFC 5545 折行：每物理行 <= 75 UTF-8 字节（含续行前导空格），只在完整码点边界切分，
// 续行为 CRLF + 单空格；tidebar.calendar.unfold(fold_line(x)) == x
pub fn fold_line(line: str) -> str

// 日期/时间基础格式
pub fn basic_date(day: i32) -> str                    // yyyyMMdd（day = 1970-01-01 起天数）
pub fn basic_datetime(day: i32, minute: i32) -> str   // yyyyMMddTHHmmss 本地浮点时间（不带 Z）
pub fn utc_stamp(unix_sec: i64) -> str                // yyyyMMddTHHmmssZ（DTSTAMP）

// VEVENT / VCALENDAR
pub fn make_vevent(uid: str, summary: str, day: i32, start_min: i32, dur_min: i32,
                   all_day: bool, now_unix: i64) -> str
pub fn wrap_calendar(body: str) -> str
pub fn append_vevent(existing_ics: str, vevent: str) -> str
pub fn new_uid(day: i32, start_min: i32, now_unix: i64, existing_count: i32) -> str
pub fn build_local_with_new(existing_ics: str, summary: str, day: i32, start_min: i32,
                            dur_min: i32, all_day: bool, now_unix: i64) -> str

// 多源合并 + 展开
pub fn events_from_sources(local_text: str, external_texts: Vec<str>) -> Vec<tidebar.calendar.Event>
pub fn expand_sources(local_text: str, external_texts: Vec<str>, start_day: i32, days: i32)
    -> Vec<tidebar.calendar.Occ>
```

### 与 `tidebar.calendar.parse_ics` 的兼容契约（已读透真实解析器并用 35 条 round-trip 测试锁定）
- **折行**：物理行上限 75 字节（含续行单空格），在 UTF-8 续字节（`10xxxxxx`）处回退切分，绝不在中文/emoji 多字节中间断；`calendar.unfold` 把 `CRLF + SPACE` 还原为原串（逐字相等）。
- **转义**：`calendar.parse_ics` 对 SUMMARY/UID/LOCATION/DESCRIPTION 调 `unescape`（`\n`/`\N`→换行，`\,` `\;` `\\`），本模块 `escape_text` 与之互逆（CRLF/CR 统一为 `\n`）。
- **时间**：`DTSTART`/`DTEND` 用**本地浮点** `yyyyMMddTHHmmss`（不带 `Z`；`parse_dt` 忽略秒与任何时区后缀，按本地墙钟解析）；全天用 `DTSTART;VALUE=DATE:yyyyMMdd` / `DTEND;VALUE=DATE:次日`（`parse_ics` 全天 dur 为整日 1440 分钟）；`DTSTAMP` 是合法 UTC `yyyyMMddTHHmmssZ`。
- **跨午夜**：`make_vevent` 以 `end_abs = start_min + dur_min`，`DTEND` 日期 = `day + end_abs / 1440`，时间 = `end_abs % 1440`（如 23:30 + 60 → 次日 00:30；跨年 12-31 23:50 + 20 → 01-01 00:10）；`parse_ics` 还原 `dur_min` 正确（`(end_day-start_day)*1440 + end_min-start_min`）。
- **追加**：`append_vevent` 无 `BEGIN:VCALENDAR` → `wrap_calendar` 新建；有则大小写不敏感定位**最后一个** `END:VCALENDAR`，把 VEVENT 插在其前，已有 VEVENT/VALARM/`X-` 属性/注释逐字节保留；缺 `END:VCALENDAR` 的畸形日历在尾部补上新事件并闭合；空/全空白/无头文本均安全。
- **UID**：`new_uid` = `tidebar-local-<now_unix>-<day>-<start_min>-<existing_count>@tidebar.local`（含 day/minute/now，并用现有事件数区分同一秒同一时刻的重复追加）。
- **合并**：`events_from_sources` 先 `parse_ics(local_text)` 再逐个 `parse_ics(external_texts[i])`，按顺序拼成 `Vec<tidebar.calendar.Event>`（缺字段/空文本/畸形文本安全返回空）；`expand_sources` 合并后直接调 `tidebar.calendar.expand(evs, start_day, days)`。

---

## 2. `main.blood` 接线（全部片段已在仓库外临时副本 `D:/18225/Temp/ics-int` 套用并 `blood check` → `ok: check`）

### 2.1 新增 helper（放在 `priv fn run_app()` 之前；**无需新增 needs**：run_app 已含 `Win / std.sys.Env / std.sys.Fs / std.mem.Arena`）

```blood
// C-07: writable local calendar path (%APPDATA%\Tidebar\Tidebar-local.ics). External
// subscription files (calendar.ics / calendar\...) are read-only and never written here.
priv fn ics_local_path() -> str needs { std.sys.Env } {
    let d = tidebar.home_store.home_dir()
    if d == "" { return "" }
    "$d\\${tidebar.ics_local.LOCAL_FILE_NAME}"
}

// C-07: read the writable local text (candidate 0) and the read-only external texts
// (remaining existing candidates), as expected by tidebar.ics_local.events_from_sources.
priv fn ics_sources() -> (str, Vec<str>) needs { std.sys.Env, std.sys.Fs } {
    let cands = tidebar.home_store.ics_candidates()
    let local_text = ""
    let ext: Vec<str> = Vec.new()
    let i: u64 = 0
    while i < cands.len() {
        let p = cands[i].clone()
        if (std.sys.Fs.exists(p) ?? false) {
            let t = std.sys.Fs.read_text(p) ?? ""
            if i == 0 {
                local_text = t
            } else if std.text.len(t) > 0 {
                ext.push(t)
            }
        }
        i += 1
    }
    (local_text, ext)
}

// C-07: merge local + external calendars and expand. Call for a month grid / agenda window.
priv fn ics_range_occs(start_day: i32, days: i32) -> Vec<tidebar.calendar.Occ>
    needs { std.sys.Env, std.sys.Fs } {
    let (lt, et) = ics_sources()
    tidebar.ics_local.expand_sources(lt, et, start_day, days)
}

// C-07: today's Home agenda rows (<= HOME_EVENTS_MAX) from local + external calendars.
priv fn ics_home_events(local_text: str, ext_texts: Vec<str>, today_day: i32)
    -> Vec<tidebar.panel_home.HomeEvent> {
    let occs = tidebar.ics_local.expand_sources(local_text, ext_texts, today_day, 1)
    let lim: u64 = if occs.len() > tidebar.home_store.HOME_EVENTS_MAX.to_u64() {
        tidebar.home_store.HOME_EVENTS_MAX.to_u64()
    } else {
        occs.len()
    }
    let clipped: Vec<tidebar.calendar.Occ> = Vec.new()
    let i: u64 = 0
    while i < lim {
        clipped.push(occs[i].clone())
        i += 1
    }
    tidebar.panel_home.events_from_occs(clipped)
}

// C-07 quick-add: parse one Home line with home_store.parse_add; a KIND_EVENT plan is
// appended to the writable Tidebar-local.ics via ics_local.build_local_with_new and written
// atomically with home_store.write_home_file. Returns true when an event was written
// (todo/note plans return false and stay on the S1 board path).
priv fn ics_add_quick_line(text: str, today_day: i32, now_min: i32) -> bool
    needs { std.sys.Env, std.sys.Fs, std.mem.Arena, tidebar.bridge.Win } {
    let plan = tidebar.home_store.parse_add(text, today_day, now_min)
    if plan.kind != tidebar.home_store.KIND_EVENT { return false }
    let title = std.text.trim(plan.text)
    if std.text.len(title) == 0 { return false }
    let p = ics_local_path()
    if p == "" { return false }
    let existing = if (std.sys.Fs.exists(p) ?? false) { std.sys.Fs.read_text(p) ?? "" } else { "" }
    let all_day = tidebar.home_store.plan_is_all_day(plan)
    let dur = if all_day {
        if plan.dur_min < 1440 { 1440 } else { plan.dur_min }
    } else {
        if plan.dur_min < 1 { 60 } else { plan.dur_min }
    }
    let next = tidebar.ics_local.build_local_with_new(existing, title, plan.day, plan.minute,
        dur, all_day, tidebar.bridge.Win.unix_now())
    tidebar.home_store.write_home_file(p, next)
}
```

### 2.2 状态（在 `let nt_req_ms: i32 = 0` 之后）
```blood
    // C-07 local calendar cache: local + external .ics texts and today's Home agenda rows,
    // refreshed by a 2 s poll in the main loop (never read files inside draw()).
    let ics_poll_ms: i32 = 0
    let ics_local_text = ""
    let ics_ext_texts: Vec<str> = Vec.new()
    let home_events_cache: Vec<tidebar.panel_home.HomeEvent> = Vec.new()
```

### 2.3 主循环 2 s 节流读取 + 合并（放在 `// ---- style ----` 之前）
```blood
        // C-07: refresh local + external .ics calendars at most every 2 s (never in draw).
        // External subscription files are only read; only Tidebar-local.ics is ever written.
        ics_poll_ms += dt_ms
        if ics_poll_ms >= 2000 {
            ics_poll_ms = 0
            let (ltext, etexts) = ics_sources()
            let changed = ltext != ics_local_text
            ics_local_text = ltext
            ics_ext_texts = etexts
            home_events_cache = ics_home_events(ics_local_text, ics_ext_texts, today_day)
            if changed || panel_id == 8 { repaint = true }
        }
```
（Home 面板 `panel_id == 8`；若日历月视图面板接入后需要每 2 s 重绘，把其 `panel_id` 一并加进 `if changed || panel_id == 8 || panel_id == X`。）

### 2.4 Home 日程 tab 使用合并后的本地+外部事件（当前 main 两处 `let he ... = Vec.new()` 占位）
`panel_id == 8` 点击分支（约 `let act = tidebar.panel_home.home_click(...)` 之前）：
```blood
                            let hc = tidebar.panel_home.clips_from_history(cl_hist, mins, 4)
                            let he = home_events_cache
                            let act = tidebar.panel_home.home_click(hid, mut home_state, mut home_board, today_day, hc, he)
```
`pan_vis == 8` 绘制分支：
```blood
                    let hc = tidebar.panel_home.clips_from_history(cl_hist, mins, 4)
                    let he = home_events_cache
                    tidebar.panel_home.home_draw(pf_vis.rect.x, pf_vis.rect.y, p, home_state, home_board, today_day,
                        mins, home_timer_label(tm, pm, mono_ms), hc, he)
```

### 2.5 快速添加输入入口（衔接 S1 `prompt_and_add_home` / Home 快速添加分支）
在拿到用户输入行 `line`（`prompt_and_add_home()` 返回的文本）后用：
```blood
// C-07: KIND_EVENT -> 写入 Tidebar-local.ics；todo/note -> 保持 S1 现有 home_board 路径。
if ics_add_quick_line(line, today_day, mins) {
    ics_poll_ms = 2000   // 下一帧立即触发 2 s poll，Home/月历马上看到新事件
    repaint = true
} else {
    let plan = tidebar.home_store.parse_add(line, today_day, mins)
    if plan.kind == tidebar.home_store.KIND_TODO || plan.kind == tidebar.home_store.KIND_NOTE {
        let _ = tidebar.home_store.apply_add(plan, mut home_board, today_day)
        repaint = true
    }
}
```
字段映射（`AddPlan` → `build_local_with_new`，来自 `home_store.blood` 实读）：
| AddPlan / 来源 | 参数 |
|---|---|
| `plan.kind == tidebar.home_store.KIND_EVENT (2)` | 只有事件类进入 `.ics` |
| `plan.text` | `summary`（trim 后为空则跳过；`build_local_with_new` 内做 `escape_text` + 折行） |
| `plan.day` | `day`（1970-01-01 起天数） |
| `plan.minute` | `start_min`（0..1439；全天事件为 0） |
| `tidebar.home_store.plan_is_all_day(plan)` | `all_day`（`minute==0 && dur_min>=1440 && dur_min%1440==0`） |
| `plan.dur_min` | 全天取 `max(1440, dur_min)`；非全天 `dur_min < 1` 时默认 60（与 `home_store.apply_event` 一致） |
| `tidebar.bridge.Win.unix_now()` | `now_unix`（用于 DTSTAMP 与 UID） |

### 2.6 日历月视图 / 任意窗口（若/当 `panel_calendar` 接入 main）
```blood
// C-07: 月视图 42 天网格（或任意 [start_day, start_day+days) 窗口）的本地+外部合并展开。
let occs = ics_range_occs(grid_start_day, 42)
// 或直接：let (lt, et) = ics_sources(); let occs = tidebar.ics_local.expand_sources(lt, et, grid_start_day, 42)
```
`occs` 已是 `Vec<tidebar.calendar.Occ>`，可直接喂给 `panel_calendar` 已有绘制；每 2 s 由 2.3 的 poll 刷新缓存，**绝不在 draw 中读文件**。

### 2.7 写入文件说明
- 路径：`%APPDATA%\Tidebar\Tidebar-local.ics`（与 PRD 字面文件名一致；`home_store.ics_candidates()[0]` 同路径）。
- 原子写：`tidebar.home_store.write_home_file(p, next)`（现有函数：`make_dir_all(%APPDATA%\Tidebar)` → `%TEMP%` 同目录 tmp → flush → `MoveFileEx(REPLACE_EXISTING)`，通过 `Win.write_atomic`）；UTF-8 文本经 `std.ffi.CStr.from_str` 传字节。
- 外部订阅文件（`calendar.ics` / `calendar\Tidebar-local.ics` / `calendar\calendar.ics`）只读：`ics_sources()` 只 `exists/read_text`，没有任何写路径。

---

## 3. 后续黑盒断言（建议追加进 `tools/verify-prd-wave.py` 或 m5 验收）
1. 在干净配置下启动 Tidebar（`TIDEBAR_NO_IMPORT` 等按现有 verify 约定），在 Home 面板快速添加输入 `明天下午3点 看牙医`。
2. 等待 ≤2.5 s（2 s poll + 余量），断言：
   - `%APPDATA%\Tidebar\Tidebar-local.ics` 存在且字节数 > 0；
   - 内容含 `BEGIN:VCALENDAR`、`BEGIN:VEVENT`、`VERSION:2.0`、`PRODID:-//Tidebar//Local//CN`、`SUMMARY:看牙医`、`DTSTART:`、`DTEND:`；
   - 文件内每物理行（按 `\r\n` 切分）字节长度 ≤ 75；
   - 文件不包含任何窗口标题类文本（只有用户输入的日程标题）；
   - 若预先放置只读外部 `%APPDATA%\Tidebar\calendar.ics`（或 `calendar\calendar.ics`），添加后该外部文件内容/哈希不变，且 Home 日程 tab 同时出现本地新事件与外部事件；
   - 再添加第二条（如 `周五 14:00 开会`）后文件内 `BEGIN:VEVENT` 计数 == 2，第一条 `SUMMARY:看牙医` 仍在。
3. 纯模型回归：`blood test -k ics_local`（35/35）；`blood check` ok。

---

## 4. 验证结果（本工作树，遵守 Pass 1 静默期只跑模块测试）
- `blood check` → `ok: check`
- `blood test -k ics_local` → **35/35**（全为真实 `tidebar.calendar.parse_ics` / `expand` round-trip 断言：ASCII/中文/逗号分号反斜杠换行转义、>75 字节折行逐段 ≤75 且完整码点 + `calendar.unfold` 还原一致、短行不折、基础日期/UTC stamp、定时/全天/跨午夜/跨年/零负时长 VEVENT、DTSTAMP、长摘要折行、UID 含 now/day/minute + 追加递增、空输入建新日历、追加第 3 条保留前 2 条、保留外部 VALARM/`X-` 属性逐字不变、无 VCALENDAR 包裹、缺 END:VCALENDAR 闭合、小写标记、多源合并顺序、空/畸形源安全、本地+外部同日展开排序、追加后立即展开、全天+跨午夜/次日重叠、零天窗口、畸形旧文件、>200 字节摘要、追加全天事件、常量）
- 仓库外临时副本 `D:/18225/Temp/ics-int`（工作树复制 + §2.1–2.4 全部补丁）：`blood check` → `ok: check`
- 未运行 `tidebar.exe` / GUI verify / `taskkill`（Integration Pass 1 独占 GUI）；未跑全量 `blood test` / `blood build`（收到 CPU 静默期通知，仅跑 `-k ics_local`）。

## 5. 已知限制（如实）
- `calendar.parse_ics` 对内容行做 `trim`，因此 SUMMARY 的**尾部空格**经写盘再解析会被裁掉（前导空格与内部空格保留；本模块不额外编码尾部空格）；CRLF/CR 换行在 `escape_text` 中规范为 `\n`。
- 本地 VEVENT 只写 `UID/DTSTAMP/DTSTART/DTEND/SUMMARY`（无 RRULE/LOCATION/DESCRIPTION/VALARM/ATTENDEE）；外部订阅里的这些字段在追加/合并时逐字保留、按 `calendar.parse_ics` 规则展开。
- 时间为本地浮点墙钟（无 TZID），与 `calendar` 模块「忽略 TZID/Z、统一本地墙钟」的既定约定一致。
- UID 唯一性依赖 `now_unix + existing_count`：同一秒内对同一文件的并发写入不在单线程 UI 宿主模型内（UI 串行追加，count 递增），非并发场景不会重复。
