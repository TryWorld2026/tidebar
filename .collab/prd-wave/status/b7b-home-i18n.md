# B7b 状态 — Home 面板多语言渲染入口 `home_draw_lang`

- 负责人：B7b（s7-settings-edit 续作），dispatch `ctx_04f450a86bb8`
- 工作树：`C:\Users\18225\orca\workspaces\Tidebar\s7-settings-edit`，分支 `TryWorld2026/s7-settings-edit`，已 `git merge main` → `4aadf06`
- 契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-HOME-I18N.md`

## 当前状态：实现 + 模块测试完成，已提交（commit `acbf9bb`）

### 已完成
- `src/panel_i18n.blood`（新，17 条测试）：
  - 7 语言完整内置表（zh/en/ja/ko/de/fr/es），`lang = -1` / `1` / `2` 返回原中文（旧像素不变），`8..15` 与越界回退英文；
  - API：`is_zh_like / lang_idx_of / greet / music_empty_title / music_empty_sub / media_status / media_unknown_title / media_unknown_artist / timer_idle / timer_running / tab_clip / tab_todo / tab_cal / clip_empty / clip_hint / todo_empty / todo_hint / cal_empty / cal_hint / agenda_empty / add_placeholder / clip_source / relative_time / all_day / unnamed_event / clip_glyph / cal_glyph / weekday_abbr / month_title / date_line_lang`。
- `src/panel_home.blood`（改，+7 条测试，旧 29 条断言未动）：
  - 新增 `home_draw_lang(px, py, p, state, board, today, mins, timer_label, clips, events, lang)`（前 10 参与 `home_draw` 同序）；
  - 旧 `home_draw(...10)` 保留并委托 `home_draw_lang(..., -1)`；旧 `draw(...8)` 不动；
  - 私有绘制函数全部加 `lang` 参数；问候/日期/音乐空态与状态/计时芯片/tab/空态/剪贴板元信息与符号/事件与日程哨兵/日历月标题与周头/添加行占位全部走 `panel_i18n`；
  - 新增包装 helpers：`greeting_for_min_lang / date_line_for / media_status_text_lang / media_title_display_lang / media_artist_display_lang / timer_chip_label_lang / source_name_lang / relative_time_lang / clip_meta_lang / event_time_for / event_title_for / tab_label_lang / empty_state_text_lang / cal_title_lang / cal_weekday_header_lang`；旧同名函数全部保留不变。
- 契约：给出 `main.blood` 唯一 Home 绘制调用替换（方案 A 传 `-1` 零风险；方案 B 在 B7 语言接线后传 `set_lang`；提醒未接 B7 时 `set_lang` 仍为旧占位 0 不可直接用）。

### 验证记录
- `blood check` → `ok: check`
- `blood test -k panel_i18n` → **17/17**
- `blood test -k panel_home` → **36/36**（29 old + 7 new）
- 未跑全量 `blood test`（遵循 Integrator GUI 测试期间只用 `-k` 的纪律）

### 关键接线（详见契约 §3）
1. Home 绘制（约 main:3484）：`home_draw(...)` → `home_draw_lang(..., lang_arg)`。
2. 未接 B7：`lang_arg` 用字面 `-1`（保持中文、像素不变）。
3. 已接 B7（`CONTRACT-B7-I18N.md` §3）：`lang_arg` 用 `set_lang`（由 `i18n_store.resolve_lang(cur_lang, lang_tags)` 解析；默认 `-1` 走系统语言）。
4. 几何/hit id/尺寸（600x560）完全未变。

### 已知边界
- 待办到期徽标（`due_label` → `notes.day_label`）与旧摘要仍中文（`notes.blood` 不在本 worker 边界）。
- `5 min / 15 min / Focus 25` 保持英文国际写法；用户内容不翻译（仅 `全天`/`未命名日程`/空源回落等哨兵本地化）。
- zh-TW 复用简体表；8..15 回退英文。

### 待办
- [x] commit 两个文件 → `acbf9bb`（仅 `src/panel_i18n.blood` + `src/panel_home.blood`）
- [x] `worker_done` 回报
