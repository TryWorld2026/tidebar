# B7d 状态 — Timer / AI 用量面板多语言 `*_draw_lang`（G-03 第三块）

- 负责人：B7d（s7-settings-edit 续作），dispatch `ctx_181e2b121171`
- 工作树：`C:\Users\18225\orca\workspaces\Tidebar\s7-settings-edit`，分支 `TryWorld2026/s7-settings-edit`，已 `git merge main` → `d5aa9d8`
- 契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-TIMER-AI-I18N.md`

## 当前状态：实现 + 模块测试完成，已提交（commit `b34e8b2`）

### 已完成
- `src/panel_i18n.blood`（追加，原 Home/Quick/Notify 函数与测试未动）：
  - Timer `tm_*` 22 个：tab 名、主按钮（开始/暂停/继续/再来一次/下一阶段）、次按钮（重置/+5 分/跳过）、快捷时长、状态词（进行中/已暂停/时间到/准备开始/选择快捷时长/已完成）、阶段（专注/短休/长休 + `tm_phase_name`）、`tm_minutes`、`tm_preset_label`、`tm_round_text`、`tm_done_text`、页脚提示 2 条；
  - AI `ai_*` 14 个：标题/副标题/无数据、`ai_usage_line`、`ai_severity`、`ai_forecast`（按 `FORECAST_*` 码）、`ai_reset_unknown/soon/window_tag/reset_duration`；
  - 7 语言（zh/en/ja/ko/de/fr/es），`-1`/zh-CN/zh-TW 与原中文逐字一致，8..15 回退英文；+9 条测试（总数 28 → 37）。
- `src/panel_timer.blood`（改，+4 条测试）：
  - 新增 `draw_lang(px,py,p,tab,t,pm,now_ms,lang)`（`needs` 与原 `draw` 相同）；旧 `draw` 委托 `-1`；`hit/click/id/Rect` 全未动；
  - 新增 `countdown_primary_label_lang / pomo_primary_label_lang / countdown_caption_lang / pomo_caption_lang / next_phase_caption_lang / pomo_round_text_lang / pomo_done_text_lang / preset_label_lang` + 本地 `fit_text`；
  - 番茄钟阶段名改用 `panel_i18n.tm_phase_name`（不再依赖 timer.blood 中文阶段名）。
- `src/panel_ai.blood`（改，+4 条测试）：
  - 新增 `draw_lang(px,py,p,u0,u1,u2,lang)`；旧 `draw` 委托 `-1`；`hit/click` 未动；
  - 新增 `usage_line_lang / reset_line_lang / severity_text / forecast_text`；`draw_row_data/none/row` 追加 `lang`；
  - 严重度/预测/重置时间均改走 `panel_i18n`（按真实 sev / FORECAST status 码）；供应商品牌名不翻译。

### 验证记录
- `blood check` → `ok: check`
- `blood test -k panel_i18n` → **37/37**（原 28 + 新 9）
- `blood test -k panel_timer` → **12/12**（原 8 + 新 4）
- `blood test -k panel_ai` → **12/12**（原 8 + 新 4）
- 未跑全量 `blood test`/`build`/GUI（静默窗口纪律）

### 关键接线（契约 §4）
- Timer（main ~3478）：`panel_timer.draw(...)` → `draw_lang(..., tm_tab, tm, pm, mono_ms, lang_arg)`。
- AI（main ~3488）：`panel_ai.draw(..., u0, u1, u2)` → `draw_lang(..., u0, u1, u2, lang_arg)`。
- `lang_arg`：未接 B7 用字面 `-1`（像素不变；当前 main `set_lang` 仍是占位 0=英文）；接好 B7 后传 `set_lang`。

### 诚实边界（契约 §5）
- Timer：`mm:ss`/进度/轮次点/用户倒计时标签不翻译；timer.blood 的 phase_name 仍中文但面板显示已换用本地化阶段名。
- AI：品牌名（Claude Code/Codex/T3 Code/AI）、账户 label、百分比/环扫描不翻译。
- zh-TW 复用简体；8..15 回退英文；面板 W/H 与 hit/click 全未变。

### 待办
- [x] panel_timer 12/12、panel_ai 12/12 全绿
- [x] commit 3 个文件 → `b34e8b2`
- [x] worker_done 回报
