# CONTRACT — G4：Home 面板 Smooth 对手版重排（owner: claude / Claude Code）

> 子工作树：`g4-home-panel`（基于 main@37268a0）。单写者文件：**仅 `src/panel_home.blood`**（测试写在同一文件内）。
> 不要改 `src/main.blood`、`layout.blood`、`bridge*.blood`、`win/*`、`package.blood`、`tools/*` 或任何其它仓库文件。
> 共享协作文件：`E:/CodingXM/Tidebar/.collab/wave2/status/claude-home.md`、本契约末尾「最终集成契约」段。

## 1. 目标（Smooth Home 截图对标）

参考：`E:/tmp/smooth-repo/docs/images/dark.jpg`（中上：Home 面板）、`E:/tmp/claude-home-spec.md`（上一版规格，仍基本适用，以本契约与当前代码为准）、`docs/SMOOTH-PARITY.md` §2 G4、`E:/tmp/bb-ref/FEATURES.md` Home 段。
现状：`src/panel_home.blood` 为三栏简版（待办/便签/今天摘要，640×440，API：`W/H`, `hit(x,y)`, `click(id, mut board, today)`, `draw(px,py,p,board,today,media_title,timer_label,screentime_min)`, `home_counts`, `fit_text` 等）。`main.blood` 调用点（只读参考）：`main.blood:1924-1925`（W/H）、`2129-2131`（hit/click）、`2753`（draw）。

把 `src/panel_home.blood`（namespace `tidebar.panel_home`）重写成 Smooth 对标版 Home 面板：

### 布局与视觉（Smooth 风格）
- 面板建议尺寸：`W = 640.0`、`H = 520.0`（或 600×560 等更贴近 Smooth 高瘦比例；最终 W/H 写进契约，集成方会同步 `verify-panels.py` 的期望尺寸）。内边距 18–22；圆角 14–18；玻璃卡底 `p.tile` / `with_alpha(p.text, 14..22)`；hairline `p.rrs(..., p.faint)`；字号层级：大时钟 30–34 bold `p.text`、问候 15–16 semibold、行标题 13–14、次要 11–12 `p.dim`、微标 9.5；accent 克制（选中标签 / 主播放键 / 今天 / 专注芯片 / 强调条）。
- **所有绘制元素中心必须落在面板矩形内**（surface 路由按形状中心选表面）；`fit_text` 截断防溢出；保持模块内 `test` 断言几何不越界。

### 内容（自上而下，对 Smooth 截图）
1. **顶部**：按小时的问候语（由 `mins` 本地分钟推导，如 0–5 深夜好 / 5–11 早上好 / 11–13 中午好 / 13–18 下午好 / 18–24 晚上好，分档测试）；右侧大号时钟 `HH:MM` + 小号日期行（`12月28日 周日` 之类）；最右小齿轮图标（装饰/预留 id）。
2. **音乐卡**：通过 `tidebar.bridge_media.Native`（`poll()`, `status()`, `title(mut out: [u8])`, `artist(...)`, `pos_ms()`, `dur_ms()`, `control(cmd)`，见 `src/media_bridge.blood`；参考 `src/panel_media.blood:220-330` 的读法与 `tidebar.media.fmt_ms/progress_permille`）绘制：封面占位圆角渐变块（首字母或音符）、标题/歌手、进度条 + 已播/总时长、上一首/大号播放暂停/下一首圆按钮、无会话空态。点击 `control(cmd)`（0 play/1 pause/2 toggle/3 next/4 prev）。`needs { tidebar.bridge_media.Native, tidebar.bridge.Win, std.mem.Arena }`（能力由 main 顶层 provide 提供；若检查报错，参考 panel_media 的 `needs` 写法）。
3. **计时芯片行**：当前计时/专注状态芯片（宿主传入 `timer_label` 或空）+ 快捷预设芯片 `5 min` / `15 min` / `Focus 25`（Smooth 第三个是 accent 填充）；点击返回动作 id（由宿主启动 panel_timer/tomato；写进契约）。
4. **分段标签页**：`剪贴板 N` | `待办 N` | `日程 N`（选中=胶囊底 accent 10–14% + `p.text`，未选 `p.dim`）；`tab` 状态由宿主传入（也可 `click` 返回切换动作/`mut` 参数）；默认页与 Smooth 类似（建议 剪贴板 或 待办；契约定）。
5. **列表内容区**（随 tab）：
   - 待办：沿用 `tidebar.notes.home_todos(board, today)` 与 `TODO_ID_BASE` 约定（现有 `hit/click` 兼容层必须仍可勾选待办）；行样式：圆角行底 + 左侧勾选环 + 标题 + 到期小字（`due_label/due_urgent`）；最多 5–6 行，空态文案。
   - 剪贴板：宿主传入最近文本条目（建议 `clips: Vec<str>` 或 `clips: Vec<tidebar.clipboard.Clip>`? 选最简可行；宿主当前只有 `cl_hist: Vec<tidebar.clipboard.Clip>` 在 main.blood；若用 `tidebar.clipboard` 类型需检查是否需要公开字段——选不依赖未公开 API 的传递形式并写进契约）；每行：预览文本 + 来源/时间小字；点击返回复制动作 id。
   - 日程：宿主传入今日事件列表（如 `events: Vec<str>` 或 `(time,title)` 行；或使用 `tidebar.calendar` 纯函数生成的 `Occ`—检查 API 可行性）；每行时间 + 标题；空态。
6. **月历条**：仿 Smooth 截图：`2026年12月`/`12月 2026` 标题 + `<` `>` 切换（返回事件/偏移状态），周头 `一 二 三 四 五 六 日`，当前周 7 天（今天高亮圆 + accent、有事件小点可选；可支持月视图时用 `tidebar.calendar.civil_from_days/weekday_iso/days_from_civil/days_in_month` 计算；`today` 是 1970-01-01 起天数）。测试覆盖周起始与今天高亮。
7. **今日日程行**：2–4 行 agenda（时间点 + 标题，左侧 accent 细条），Smooth 截图样式；空态时省略或提示。
8. **底部**：柔和添加行 `＋ 添加到今天：…`（点击 id 留给宿主打开输入/添加到今日；或显示今日摘要），保持留白。

## 2. API 与兼容性（重要）

- **必须在工作树内保持 `blood check` 通过**：`main.blood` 仍按旧 API 调用你，所以保留旧公共符号可用：
  - `pub const W / H`（可改数值，集成方同步）
  - `pub fn hit(x: f32, y: f32) -> i32`（旧 640×440 待办行映射：兼容层可用新布局里的待办区；旧测试可调整但旧调用要语义合理）
  - `pub fn click(id: i32, mut board: tidebar.notes.Board, today: i32) -> i32`（旧语义：待办勾选）
  - `pub fn draw(px: f32, py: f32, p: tidebar.palette.Palette, board: tidebar.notes.Board, today: i32, media_title: str, timer_label: str, screentime_min: i32)`（兼容包装：用默认状态渲染完整新 Home；music 卡可真实读 bridge 或显示空态）
  - `home_counts`, `fit_text`, `due_label`, `due_urgent`, `todo_id_for_row`, `todo_row_of_id`, `timer_active`, `day_header`, `day_sub`, `note_color`, `with_alpha` 等旧 pub 可在保留兼容的前提下调整实现（测试随附）。
- **新增正式 API（推荐，写进契约）**：例如
  - `pub struct HomeState { tab: i32, ... }` 或散参数；`pub fn state_new() -> HomeState`；`pub fn new_hit(state, x, y) -> i32` / `new_click(id, mut state, mut board, today, mins) -> i32` / `new_draw(px, py, p, state, board, today, mins, timer_label, clips: Vec<str>, events: Vec<str>)` — 具体签名你定，但必须：
    - 所有状态由宿主持有（tab/周偏移/选中等），纯函数无全局状态；
    - 点击动作映射成清晰 id 段（如 100+ 待办、200+ 标签、300+ 音乐控制、400+ 计时芯片、500+ 月历切换/日期、600+ 剪贴板条目、700+ 日程/添加行），并在契约给出 id 表 + 宿主需执行的动作；
    - `draw` 内直接读 media bridge 时在契约说明（避免宿主重复 poll；`poll()` 每次 draw 调一次即可）。
- **测试**：≥ 12 条 `test "panel_home ..."`：布局几何全在 [0,W]×[0,H]；问候分档；标签 hit/切换；待办勾选与 id；月历周计算/今天高亮；音乐进度/时间格式/空态；剪贴板/日程行空态与截断；旧 API 兼容（`hit/click` 旧测试保持通过或合理更新）。`blood test -k panel_home` 全绿。
- **不运行 `blood build`、不跑 GUI/verify 脚本**（避免与 omp 的实机验证冲突）；验证只用 `blood check` 与 `blood test -k panel_home`。
- 完成后：`E:/CodingXM/Tidebar/.collab/wave2/CONTRACT-HOME.md` 末尾补「最终集成契约」（最终 W/H、全部新 API 精确签名、HomeState 字段、id 表与动作、宿主 main.blood 需要的状态/调用、`poll()` 约定、兼容层说明）；`status/claude-home.md` 记录进度/决定/问题；子工作树分支提交（只提交 `src/panel_home.blood`）。

---

# 最终集成契约（G4 Home 面板，Claude Code 交付）

> 交付分支：子工作树 `g4-home-panel`，基线 `main@37268a0`；仓库内**只修改** `src/panel_home.blood`。
> 验证（交付时）：`blood check` → `ok: check`；`blood test -k panel_home` → **21/21**；全量 `blood test` → **358/358**。
> 测试全在 `src/panel_home.blood` 内，名称均以 `panel_home ` 开头。

## A. 最终尺寸

- `tidebar.panel_home.W = 600.0`，`tidebar.panel_home.H = 560.0`（原 640×440）。
- 窗口几何：`panel_frame` 下窗口宽 `max(bar_w, 600) + 80`，窗口高 `560 + 56 + 30*2 + 12 = 688 DIP`；本机 1707×1067 @150%（约 1138×711 DIP）可完整容纳。
- 集成时请更新 `tools/verify-panels.py` 的 Home 期望（`("主页", "home", 600.0, 560.0)`）与相关截图/文档尺寸；`main.blood` 已动态读取 `W/H`，无需硬编码修改。

## B. 新正式 API（精确签名）

```blood
// 状态（全部由宿主持有，纯函数无全局状态）
pub struct HomeState {
    tab: i32          // TAB_CLIPS=0 剪贴板 / TAB_TODOS=1 待办 / TAB_CAL=2 日程
    cal_offset: i32   // 周历偏移（周），0 = 今天所在周；home_click 翻周时夹在 ±520
    selected_day: i32 // 周历选中日（epoch day）；0 = 未选中
}
pub struct HomeClip { text: str, source: str, age_min: i32 } // 剪贴板文本行
pub struct HomeEvent { time: str, title: str }              // 议程行（time 为 "HH:MM" 或 "全天"）

pub fn state_new() -> HomeState            // { tab: TAB_TODOS, cal_offset: 0, selected_day: 0 }
pub fn clamp_tab(tab: i32) -> i32          // 非法 tab 回退到 TAB_TODOS

pub fn home_hit(state: HomeState, x: f32, y: f32) -> i32
pub fn home_click(id: i32, mut state: HomeState, mut board: tidebar.notes.Board, today: i32,
                  clips: Vec<HomeClip>, events: Vec<HomeEvent>) -> i32
pub fn home_draw(px: f32, py: f32, p: tidebar.palette.Palette, state: HomeState,
                 board: tidebar.notes.Board, today: i32, mins: i32, timer_label: str,
                 clips: Vec<HomeClip>, events: Vec<HomeEvent>)
    needs { tidebar.bridge.Win, std.mem.Arena, tidebar.bridge_media.Native }
```

- `today`：epoch day（与现有 `today_day` 相同）。
- `mins`：**本地分钟**（`tidebar.bridge.Win.local_minutes()`，0 点起/跨日都可；问候与 HH:MM 均由它推导）。
- `timer_label`：宿主格式化的当前计时/专注标签；空/空白 = 未在计时（显示「计时器 · 未在计时」），非空显示「计时中 <label>」。
- `home_hit`：纯几何；按 `state.tab` 决定列表槽位：待办 `100..104`（5 行）、剪贴板 `600..603`（4 行）、日程 tab 列表 `700..703`（4 行）；议程区固定 2 行 `700..701`；`700+` 行 id 由 `home_click` 按 `events.len()` 校验。
- `home_click` 返回约定：
  - **本地已处理或无效 → 返回 `0`**：切换 tab（200..202）、勾选待办（100..104，仅待办 tab）、周历翻周（500/501）、选择日期（510..516）、无效/越界/非当前 tab 的行 id。宿主只需重绘。
  - **宿主动作 → 原样返回元素 id**（见 §C 表）；`home_click` 不直接调用媒体/计时/剪贴板 bridge，保持纯函数可测。
- `home_draw` 直接读取 `tidebar.bridge_media.Native`，并在每次调用开头 `poll()` **一次**；宿主不要为 Home 重复 `poll()`。需要 `tidebar.bridge.Win`、`std.mem.Arena`、`tidebar.bridge_media.Native`（main 顶层 provide 已全部具备）。

### 数据转换辅助（宿主直接用）

```blood
pub fn clips_from_history(h: tidebar.clipboard.History, now_min: i32, limit: i32) -> Vec<HomeClip>
// 按 History 顺序（固定/最新优先）筛 KIND_TEXT 且非空白文本，最多 limit 条；age_min = max(0, now_min - minute)。

pub fn event_from_occ(o: tidebar.calendar.Occ) -> HomeEvent
pub fn events_from_occs(items: Vec<tidebar.calendar.Occ>) -> Vec<HomeEvent>
// Oc.summary 去空白（空→"未命名日程"）；all_day→"全天"，否则取 start_min 的 "HH:MM"（与日历面板的时间范围不同，Home 用时间点）。

pub fn music_cmd_for_id(id: i32) -> i32
// 300→4(prev), 301→2(toggle), 302→3(next), 其它→-1（CMD_PLAY=0/CMD_PAUSE=1 备用）。

pub fn timer_preset_min(id: i32) -> i32   // 401→5, 402→15, 403→25, 其它→0
pub fn timer_preset_focus(id: i32) -> bool // 403
```

### 其余新公开纯函数（测试/宿主可选，精确签名）

```blood
// 头部
pub fn greeting_for_min(mins: i32) -> str
pub fn clock_label(mins: i32) -> str
pub fn date_line(today: i32) -> str

// 音乐
pub fn media_present(status: i32, title: str) -> bool
pub fn media_status_text(status: i32) -> str
pub fn media_title_display(title: str, max_width: f32, size: f32) -> str
pub fn media_artist_display(artist: str, max_width: f32, size: f32) -> str
pub fn media_initial(title: str) -> str
pub fn media_fill_w(track_w: f32, pos_ms: i64, dur_ms: i64) -> f32
pub fn media_time_text(ms: i64) -> str

// 计时
pub fn timer_chip_label(timer_label: str) -> str

// 剪贴板
pub fn source_name(path: str) -> str
pub fn relative_time_zh(age_min: i32) -> str
pub fn clip_meta(source: str, age_min: i32) -> str

// 日程
pub fn event_time_label(start_min: i32, all_day: bool) -> str
pub fn event_title_text(summary: str) -> str

// 标签/空态
pub fn tab_label(tab: i32, clips_n: i32, todos_n: i32, events_n: i32) -> str
pub fn empty_state_text(tab: i32) -> (str, str)

// 周历
pub fn cal_step(offset: i32, delta: i32) -> i32
pub fn cal_week_days(today: i32, offset: i32) -> Vec<i32>
pub fn cal_title(today: i32, offset: i32) -> str
pub fn cal_weekday_header(i: i32) -> str
pub fn cal_day_number(day: i32) -> i32
pub fn cal_highlight(day: i32, today: i32, selected_day: i32) -> i32
pub fn cal_day_in_month(day: i32, today: i32, offset: i32) -> bool
pub fn cal_day_has_dot(day: i32, today: i32, event_count: i32) -> bool

// 几何
pub fn rect(x: f32, y: f32, w: f32, h: f32) -> Rect
pub fn inside(r: Rect, x: f32, y: f32) -> bool
pub fn rect_inside_panel(r: Rect) -> bool
pub fn gear_rect() -> Rect
pub fn clock_rect() -> Rect
pub fn greeting_rect() -> Rect
pub fn date_rect() -> Rect
pub fn music_card_rect() -> Rect
pub fn music_art_rect() -> Rect
pub fn music_btn_rect(slot: i32) -> Rect
pub fn timer_chip_rect(slot: i32) -> Rect
pub fn tab_rect(i: i32) -> Rect
pub fn todo_row_rect(r: i32) -> Rect
pub fn clip_row_rect(r: i32) -> Rect
pub fn event_row_rect(r: i32) -> Rect
pub fn cal_nav_rect(which: i32) -> Rect
pub fn cal_day_cx(i: i32) -> f32
pub fn cal_day_rect(i: i32) -> Rect
pub fn agenda_row_rect(r: i32) -> Rect
pub fn add_rect() -> Rect
```

- 语义：`cal_highlight` 0 无 / 1 今天 / 2 选中 / 3 今天且选中；`media_fill_w` 零进度 0、极小进度保底 4 DIP、满进度夹到 `track_w`；`media_time_text` 复用 `tidebar.media.fmt_ms`；`cal_day_has_dot` 仅今天且 `event_count > 0`。

## C. 元素 id 表与宿主动作

| id | 控件 | 处理方 | 动作 |
|---|---|---|---|
| `-1` | 空白/面板外 | — | `home_hit` 返回；宿主忽略 |
| `100..104` | 待办行（`TODO_ID_BASE + row`，可见 0..4） | `home_click` | 按 `home_todos(board,today)` 顺序 `notes.todo_toggle`，返回 0 |
| `200..202` | 分段标签 剪贴板 / 待办 / 日程 | `home_click` | `state.tab = id - 200`，返回 0 |
| `300` | 音乐 上一首 | **宿主** | `control(music_cmd_for_id(300))` = `control(4)` |
| `301` | 音乐 播放/暂停 | **宿主** | `control(2)` |
| `302` | 音乐 下一首 | **宿主** | `control(3)` |
| `400` | 当前计时/专注芯片 | **宿主** | 打开计时器面板（如 `panel_id=4`、`panel_w/H=panel_timer.W/H`）或聚焦现有计时面板 |
| `401` | `5 min` | **宿主** | 启动 5 分钟倒计时（推荐 `tidebar.panel_timer.click_preset(1, mut tm, mono_ms)` 或 `timer.start_ms(5*60000, ...)`） |
| `402` | `15 min` | **宿主** | 启动 15 分钟倒计时（`click_preset(2, ...)`） |
| `403` | `Focus 25` | **宿主** | 启动 25 分钟专注（推荐 `tidebar.timer.pomo_start(mut pm, mono_ms)`；或 25 分钟倒计时 `click_preset(3, ...)`，宿主二选一并写进主循环） |
| `450` | 小齿轮 | **宿主** | 打开设置面板（如 `panel_id=5`、`panel_w/H=panel_settings.W/H`，与菜单命令一致） |
| `500` / `501` | 周历 `<` / `>` | `home_click` | `cal_offset ∓ 1`（夹 ±520 周），返回 0 |
| `510..516` | 周历 周一..周日 | `home_click` | `state.selected_day = shown_week[di]`，返回 0 |
| `600..603` | 剪贴板行（仅剪贴板 tab） | **宿主** | 复制 `clips[r].text` 回剪贴板；`home_click` 已按 `clips.len()` 校验，越界返回 0 |
| `700..703` | 日程 tab 行 / 今日议程行 | **宿主** | 打开/编辑对应日程（当前 main 无事件源时可安全 no-op）；`home_click` 已按 `events.len()` 校验 |
| `710` | 底部 `＋ 添加到今天` | **宿主** | 打开快速添加输入（预留；可先 no-op） |

> 备注：音乐空态时 `home_hit` 仍按固定几何返回 300..302；宿主 `control()` 返回 0 即无害。剪贴板行在非剪贴板 tab、待办行在非待办 tab 上 `home_click` 直接返回 0（防误触）。

## D. 宿主 `main.blood` 需要的状态与调用

1) 新增状态（`home_board` 旁）：
```blood
let home_state = tidebar.panel_home.state_new()   // 默认 tab = 待办；若想默认剪贴板：let home_state = ...; home_state.tab = tidebar.panel_home.TAB_CLIPS
```
   - `tab`、`cal_offset`、`selected_day` 都保存在此结构里；Home 关闭再打开保持上次状态（如需每次打开重置，可在打开命令 `cmd == 288` 里 `home_state = tidebar.panel_home.state_new()`）。
2) 数据：`clips` 每次点击/绘制由现有 `cl_hist` 转换（最多 4 条）：
```blood
let home_clips = tidebar.panel_home.clips_from_history(cl_hist, mins, 4)
```
   `events` 目前 main 无 `.ics` 数据源：传空 `Vec.new()`；未来接日历时用 `events_from_occs(tidebar.calendar.expand(...))`。
3) 绘制（`panel_id == 8`，替换 `main.blood:2753`）：
```blood
let home_clips = tidebar.panel_home.clips_from_history(cl_hist, mins, 4)
let home_events: Vec<tidebar.panel_home.HomeEvent> = Vec.new()
let home_timer_label = /* 运行中取 tidebar.timer.timer_remaining_text(tm, mono_ms) / pomo_remaining_text(pm, mono_ms)，否则 "" */
tidebar.panel_home.home_draw(pf.rect.x, pf.rect.y, p, home_state, home_board, today_day,
                             mins, home_timer_label, home_clips, home_events)
```
4) 点击（`panel_id == 8`，替换 `main.blood:2127-2134`）：
```blood
let hid = tidebar.panel_home.home_hit(home_state, ev.x - pf_ev.rect.x, ev.y - pf_ev.rect.y)
if hid >= 0 {
    let hc = tidebar.panel_home.clips_from_history(cl_hist, mins, 4)
    let he: Vec<tidebar.panel_home.HomeEvent> = Vec.new()
    let act = tidebar.panel_home.home_click(hid, mut home_state, mut home_board, today_day, hc, he)
    if act >= 300 && act <= 302 {
        let _ = tidebar.bridge_media.Native.control(tidebar.panel_home.music_cmd_for_id(act))
    } else if act == 400 {
        // 打开计时器面板，或聚焦现有面板
    } else if act == 401 || act == 402 || act == 403 {
        // 401/402: panel_timer.click_preset(1/2, mut tm, mono_ms); 403: pomo_start(mut pm, mono_ms) 或 click_preset(3, ...)
    } else if act == 450 {
        // 打开设置面板（同菜单命令）
    } else if act >= 600 && act <= 603 {
        let ri = (act - 600).to_u64()
        if ri < hc.len() {
            let raw = std.bytes.of_str(hc[ri].text)
            let _ = tidebar.bridge_clip.Native.write_text(raw.view_of())
        }
    } else if act == 710 {
        // 预留：打开快速添加输入（可先 no-op）
    }
    repaint = true
}
```
   说明：`hc` 在 Blood 中可按值重复传递（本模块测试已验证）；`home_click` 对 `clips/events` 传值不消费宿主后续使用。
5) `poll()` 约定：`home_draw` 内部调用一次 `tidebar.bridge_media.Native.poll()` 后读取 `status/title/artist/pos_ms/dur_ms`；宿主无需再 poll，点击音乐按钮也无需重新 poll，直接 `control(cmd)`。旧 `draw` 同样触发一次 poll。
6) `verify-panels.py`：Home 的期望尺寸改为 `600.0 × 560.0`；面板位置仍由 `panel_frame` 居中 clamp，无需其他改动。

## E. 兼容层说明（旧 API 行为）

- `W/H`：已改为 `600.0 / 560.0`，`main.blood` 现有读取自动生效。
- `hit(x, y)`：**只映射新待办列表**（全宽行，5 个可见行位 `LIST_Y=232`、行高 `26 + gap 3`），返回 `100 + row`；旧 `TODO_ID_BASE=100` 保留。原三栏几何常量（`TODO_X/NOTE_X/SUM_X` 等）不再存在；`todo_row_at / todo_id_for_row / todo_row_of_id` 保留，id 映射仍支持 `100..107`（`notes.HOME_TODO_MAX`）。
- `click(id, mut board, today)`：与旧语义完全一致：按 `id - 100` 从 `home_todos` 取待办并 `todo_toggle`，变更返回 1，越界/无效返回 0；id 范围仍为 `100..107`（比新 `home_click` 多接受 5..7）。
- `draw(px, py, p, board, today, media_title, timer_label, screentime_min)`：签名保留（`needs` 增加 `tidebar.bridge_media.Native`，main 已 provide）。内部用 `state_new()`（待办 tab）、空 `clips/events`、真实媒体 bridge、`Win.local_minutes()` 渲染完整新 Home；`timer_label` 照常用于计时芯片；`media_title`、`screentime_min` 为兼容而接收并忽略（音乐真源是 bridge）。旧路径每次重绘都是待办页，且仅待办行可点——与旧 `hit/click` 配套；要启用完整交互请按 §D 接新 API。
- 旧公开辅助函数保留且行为不变：`fit_text`、`with_alpha`、`note_color`、`home_counts`、`due_label`、`due_urgent`、`timer_active`、`day_header`、`day_sub`（仍返回 `12/28 周一` 格式）；新增 `date_line` 返回 `12月28日 周一` 格式供头部使用。
- 旧测试已随新几何更新为 21 条 `panel_home ...` 测试并全部通过（原 8 条中的功能断言保留在对应测试中）。

## F. 视觉/行为取舍

- 布局 600×560：顶栏(14..56) / 音乐卡(64..152) / 计时芯片(158..188) / 标签(194..226) / 列表(232..374) / 周历条(378..458) / 今日议程 2 行(464..516) / 添加行(522..552)，水平内边距 20；满足元素中心全部落在面板内（`panel_home layout geometry stays inside the panel` 断言全部 rect/列中心）。
- 列表容量：待办 5 行（`home_todos` 取前 5；计数显示全部未完成数）、剪贴板 4 行、日程 4 行；行数超出时截断（本期无滚动，像 Smooth 截图一样展示最近项）。
- 周历条：按**周**翻页（`cal_offset`），标题取锚点日（`today + offset*7`）所在年月；周一起始；今天 accent 圆填充；选中日 accent 描边；今天有日程时数字下方 accent 小点；非锚点月份日期 `p.faint`。
- 默认页选「待办」（`state_new().tab = TAB_TODOS`）：让旧 `draw/hit/click` 路径在未接新 API 时立即可用；新宿主可自选 `TAB_CLIPS` 作为默认。
- 未实现（留待后续）：剪贴板行删除/固定按钮、议程 × 删除、事件点按日分布（目前只有今天事件源）、月视图展开、滚动；底部添加行只返回 id（宿主未接输入前按契约 no-op 或留空）。

