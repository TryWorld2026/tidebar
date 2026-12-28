# CONTRACT-HOME-I18N — G-03 Home 面板多语言渲染入口 `home_draw_lang`

基线：`main` @ `4aadf06`（已 merge 进 `TryWorld2026/s7-settings-edit`）。交付文件仅 2 个：
- 新建 `src/panel_i18n.blood`（namespace `tidebar.panel_i18n`，17 条测试）
- 修改 `src/panel_home.blood`（新增 `home_draw_lang` 等本地化入口，旧签名零改动，29 条旧测试断言一字未动 + 7 条新测试）

验证（工作树）：
- `blood check` → `ok: check`
- `blood test -k panel_i18n` → **17/17**
- `blood test -k panel_home` → **36/36**（29 old + 7 new）
- 全量 `blood test`：见状态文件 / worker_done

---

## 1. `src/panel_i18n.blood` API（纯函数，无 bridge 依赖）

语言索引与 `src/i18n.blood` 完全一致：`0 en · 1 zh-CN · 2 zh-TW · 3 ja · 4 ko · 5 de · 6 fr · 7 es`（8..15 回退英文）。

| 常量 / 函数 | 行为 |
|---|---|
| `LANG_AUTO = -1`、`LANG_EN=0`、`LANG_ZH=1`、`LANG_ZH_TW=2`、`LANG_JA=3`、`LANG_KO=4`、`LANG_DE=5`、`LANG_FR=6`、`LANG_ES=7` | 命名语言索引 |
| `is_zh_like(lang)` | `true` 当 `lang ∈ {-1, 1, 2}`（`-1` 跟随系统/未解析 与 zh-TW 均用中文文案，保证旧像素不变） |
| `lang_idx_of(lang)` | 归一化：`-1/1/2 → 1`；`0/3/4/5/6/7` 原样；其余（8..15、越界）→ `0` 英文 |
| `greet(hour, lang)` | 五档：`<5` 深夜好/Good night/Gute Nacht/Bonne nuit/Buenas noches…、`<11` 早上好、`<13` 中午好、`<18` 下午好、否则 晚上好；小时自动 `% 24` 回绕 |
| `music_empty_title(lang)` / `music_empty_sub(lang)` | 音乐卡空态标题 / 提示 |
| `media_status(status, lang)` | `tidebar.media.STATUS_*` → 正在播放/已暂停/正在切换/已停止（本地化）；`STATUS_NONE → ""` |
| `media_unknown_title(lang)` / `media_unknown_artist(lang)` | 未知曲目 / 未知艺术家 |
| `timer_idle(lang)` / `timer_running(t, lang)` | 计时器空闲 / `计时中 ${t}` 等 |
| `tab_clip(lang)` / `tab_todo(lang)` / `tab_cal(lang)` | 三个 tab 名 |
| `clip_empty/clip_hint`、`todo_empty/todo_hint`、`cal_empty/cal_hint`、`agenda_empty`、`add_placeholder` | 空态、提示、添加行占位 |
| `clip_source(lang)` | 剪贴板来源回落名 |
| `relative_time(age_min, lang)` | 刚刚 / N 分钟前 / N 小时前 / 昨天 / N 天前（各语言单复数处理） |
| `all_day(lang)` / `unnamed_event(lang)` | 全天 / 未命名日程 |
| `clip_glyph(lang)` / `cal_glyph(lang)` | 座位/空态符号：zh `文`/`日`；其余 `≡`/`▦` |
| `weekday_abbr(wd_iso, lang)` | ISO 1..7 周一..周日 → zh `一..日` / en `Mon..Sun` / ja `月..日` / ko `월..일` / de `Mo..So` / fr `Lun..Dim` / es `Lun..Dom`；越界返回 `""` |
| `month_title(y, m, lang)` | zh `${y}年${m}月`；en `${Month} ${y}`（`December 2026`）；其余 `${y}-${MM}`（`2026-12`）；月份夹取 1..12 |
| `date_line_lang(month, day, wd_iso, lang)` | zh `12月28日 周一`（与旧 `date_line` 逐字一致）；en `Mon, Dec 28`；ja `12月28日 (月)`；ko `12월 28일 월`；de `Mo, 28.12.`；fr/es `Lun 28/12`；星期越界省略星期且不留悬挂符号 |

覆盖语言：**zh / en / ja / ko / de / fr / es**（7 种完整手写表）；zh-TW 复用简体文案（见 §5 边界）；i18n 的 8..15（it/pt/ru/pl/cs/hu/tr/vi）回退英文。

---

## 2. `src/panel_home.blood` 新增入口（旧签名完全不变）

### 2.1 新绘制入口 `home_draw_lang`

```blood
pub fn home_draw_lang(px: f32, py: f32, p: Palette, state: HomeState,
                      board: tidebar.notes.Board, today: i32, mins: i32, timer_label: str,
                      clips: Vec<HomeClip>, events: Vec<HomeEvent>, lang: i32)
    needs { tidebar.bridge.Win, std.mem.Arena, tidebar.bridge_media.Native }
```
- 前 10 个参数与 `home_draw` **完全同序**，末尾追加 `lang: i32`。
- `lang` 传 `-1` / `1` / `2` → 所有字符串与改前硬编码中文**逐字相同**（旧像素不变）；传 `0` → 全英文 Home；传 3..7 → 对应语言；8..15 → 英文。
- 旧 `pub fn home_draw(...10 参数)` 保留原签名，内部改为 `home_draw_lang(..., -1)`；旧 `draw(...8 参数)` 继续调 `home_draw` 不动。
- 私有绘制函数（`draw_header/draw_music_card/draw_timer_row/draw_tabs/draw_empty_state/draw_clip_list/draw_todo_list/draw_event_list/draw_list/draw_calendar/draw_agenda/draw_add_row`）仅追加 `lang: i32` 参数（全部 priv，外部无感）。

### 2.2 本地化辅助函数（旧函数保留作包装，行为不变）

| 新函数 | 旧等价函数（未改） | 说明 |
|---|---|---|
| `greeting_for_min_lang(mins, lang)` | `greeting_for_min(mins)` | 五档问候 |
| `date_line_for(today, lang)` | `date_line(today)` | 调 `panel_i18n.date_line_lang(c.month, c.day, weekday_iso, lang)` |
| `media_status_text_lang(status, lang)` | `media_status_text(status)` | 播放状态 |
| `media_title_display_lang(title, w, size, lang)` | `media_title_display` | 空标题回退本地化「未知曲目」 |
| `media_artist_display_lang(artist, w, size, lang)` | `media_artist_display` | 空艺术家回退本地化 |
| `timer_chip_label_lang(timer_label, lang)` | `timer_chip_label` | 空闲 / 计时中 |
| `source_name_lang(path, lang)` | `source_name` | 无路径回落本地化「剪贴板」 |
| `relative_time_lang(age_min, lang)` | `relative_time_zh` | 相对时间 |
| `clip_meta_lang(source, age_min, lang)` | `clip_meta` | `${source} · ${relative}` |
| `event_time_for(time, lang)` | `event_time_label` 产物 | `"全天"` 哨兵 → 本地化；`"16:30"` 原样 |
| `event_title_for(title, lang)` | `event_title_text` 产物 | 空 / `"未命名日程"` 哨兵 → 本地化；用户标题原样 |
| `tab_label_lang(tab, clips_n, todos_n, events_n, lang)` | `tab_label` | `${tab_name} ${n}` |
| `empty_state_text_lang(tab, lang) -> (str, str)` | `empty_state_text` | (标题, 副标题) |
| `cal_title_lang(today, offset, lang)` | `cal_title` | 月标题（zh 一致，en `December 2026`，其余 `2026-12`） |
| `cal_weekday_header_lang(i, lang)` | `cal_weekday_header` | 列 0..6（周一..周日） |

绘制细节（保证 zh 像素不变）：
- 空态标题/副标题、音乐卡空态、agenda 空提示、日历周头改用 `fit_text(..., 原宽度)`；中文原文均未超宽，`fit_text` 返回原串，绘制结果逐像素一致。
- 剪贴板行座位符号：zh `文`（不变），其他语言 `≡`；非链接行同样替换。
- 空态座位符号：zh `文`/`日`/`✓`（不变）；其他语言 `≡`/`▦`/`✓`。
- 事件行时间/标题、agenda 行时间/标题在绘制前映射 `全天`/`未命名日程` 哨兵（zh 原样）。
- 几何常量、矩形、hit id、交互逻辑**零改动**。

### 2.3 测试

- 既有 29 条 `panel_home` 测试：**断言一字未改，全部通过**。
- 新增 7 条：`lang=-1` 与旧函数逐字一致（含 tab/empty/timer/media/clip/event 全部包装）；英文分支全量标签；de/ja/es 分支；7 语言文案在其标签盒宽度内不截断（`fit_text == 原串`）；本地化标签盒与 8 个区块仍在 `[0,W]×[0,H]` 且 hit 不变；zh-TW 与中文一致；事件/剪贴板/媒体哨兵与用户文本。

---

## 3. `src/main.blood` 最小接线（仅 1 处绘制调用）

当前 `main.blood @ 4aadf06`（Home 绘制分支，约 line 3483–3485）：

```blood
                    let hc = tidebar.panel_home.clips_from_history(cl_hist, mins, 4)
                    let he: Vec<tidebar.panel_home.HomeEvent> = Vec.new()
                    tidebar.panel_home.home_draw(pf_vis.rect.x, pf_vis.rect.y, p, home_state, home_board, today_day,
                        mins, home_timer_label(tm, pm, mono_ms), hc, he)
```

### 方案 A（零风险 / B7 尚未接线时）：传 `-1`，保持旧中文像素 100% 不变

```blood
                    tidebar.panel_home.home_draw_lang(pf_vis.rect.x, pf_vis.rect.y, p, home_state, home_board, today_day,
                        mins, home_timer_label(tm, pm, mono_ms), hc, he, -1)
```
效果与 `home_draw` 完全一致；可以先行合并、无任何视觉风险。

### 方案 B（B7 已按 `CONTRACT-B7-I18N.md` §3 接线后）：传解析后的 `set_lang`

```blood
                    tidebar.panel_home.home_draw_lang(pf_vis.rect.x, pf_vis.rect.y, p, home_state, home_board, today_day,
                        mins, home_timer_label(tm, pm, mono_ms), hc, he, set_lang)
```

前提（B7 契约 §3.4/§3.5/§3.6 已套用）：
- `cur_lang` = `settings.json` 的 `lang` 偏好（`-1` 跟随系统 / `0..15` 显式）；
- `set_lang = tidebar.i18n_store.resolve_lang(cur_lang, lang_tags)`（启动初始化，热重载与面板语言点击时同步更新）；
- 默认 `settings.lang = -1` 时解析 Windows UI 语言（中文系统 → 1 → 中文 Home，与旧版本一致；英文系统 → 0 → 英文 Home）。

**重要**：在未套用 B7 契约的当前 main 上，`set_lang` 仍是旧占位值 `0`（英文）；此时**必须用方案 A 的字面 `-1`**，否则默认 Home 会变成英文（破坏旧像素）。

`panel_settings` 语言网格点击后（旧分支 `sid >= 300` 或 S7 分支 `sid >= 2000`）会更新 `set_lang`（B7 落盘 `cur_lang` 并重推菜单），Home 面板下一帧绘制即使用新语言，无需额外 hook。

> 若希望 Home 语言与菜单语言可分开展示（例如系统英文但 Home 仍中文），可自行定义 `let home_lang: i32 = ...` 并传入；本契约不新增配置项。

---

## 4. 接线后验证清单

1. `blood check` → ok；`blood test -k panel_home` → 36/36；`-k panel_i18n` → 17/17。
2. 实机（Integrator / Hub 安静时）：
   - 默认（`settings.lang` 缺失或 `-1`，中文系统）打开 Home：与改前截图逐像素一致（问候、日期、音乐空态、tab、空态、日历周头/月份、添加行）；
   - `settings.json` 写 `"lang":0` → 重开/热重载：Home 全部英文（Good morning / Mon, Dec 28 / December 2026 / Clipboard / To-dos / Schedule / Nothing playing / Timer · Not running / Unknown track / Add to today: e.g. Lunch 13:00 / 周头 Mon..Sun）；
   - `"lang":5`（de）/`7`（es）/`3`（ja）抽样检查；`"lang":8`（it 未覆盖）→ 英文回退；
   - 设置面板切换语言 → Home 当帧/下一帧更新，持久化后重开保持。
3. 范围核对：面板尺寸仍为 600x560，hit id 与布局不变。

---

## 5. 已知边界（如实）

- **未本地化**：待办到期徽标（`due_label` → `tidebar.notes.day_label`，如「今天 / 明天 / 已过期 N 天 / 12/31 周四」）与旧摘要 `day_header/day_sub/home_counts` 仍为中文——`notes.blood` 不在本 worker 文件边界内；Home 绘制中的待办行若用户数据为中文不受影响，仅系统生成的到期文字保持中文。后续若要本地化，可在 `panel_home` 增加 `due_label_lang` 并替换 `draw_todo_list` 一行（或由 notes 模块提供）。
- 计时预设芯片 `5 min` / `15 min` / `Focus 25` 保持英文国际写法（原任务允许保留）。
- 音乐时间 `0:00`、`1:05` 格式与用户内容（剪贴板文本、事件标题/时间、待办文本）不翻译；仅 `全天`/`未命名日程`/空源回落等系统哨兵本地化。
- `zh-TW`（索引 2）复用简体中文表（不另写繁体）；`is_zh_like` 视为中文。
- 未知/未覆盖语言索引（8..15、越界、非预期值）回退英文；`-1` 与 1/2 走中文（保证旧行为）。
- 日文/韩文/德文/法文/西文为常用 UI 地道翻译，字号与宽度已用 `fit_text` 兜底并在测试中验证不截断；若后续调整字号/布局宽度需重跑 7 语言 `fit_text` 测试。

---

## 6. 交付 commit

- 文件：`src/panel_i18n.blood`（新）、`src/panel_home.blood`（改）
- 分支 `TryWorld2026/s7-settings-edit`；commit：**`acbf9bb`**（未 push、未 merge main）
- 验证：`blood check` ok、`blood test -k panel_i18n` 17/17、`blood test -k panel_home` 36/36（29 old + 7 new）；全量 `blood test` 未跑（Integrator GUI 测试期间按纪律只用 `-k`）
