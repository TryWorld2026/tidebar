# CONTRACT-TIMER-AI-I18N — G-03 Timer / AI 用量面板多语言 `draw_lang`（第三块）

基线：`main` @ `d5aa9d8`（已 merge 进 `TryWorld2026/s7-settings-edit`，含 B7b Home、B7c Quick/Notify 多语言）。交付文件仅 3 个：
- 修改 `src/panel_i18n.blood`（追加 `tm_*` 22 个 + `ai_*` 14 个文案函数与 9 条测试；原 Home/Quick/Notify 函数与全部旧测试未动）
- 修改 `src/panel_timer.blood`（新增 `draw_lang` + `*_lang` 文案助手 + 4 条测试；旧 `draw` / `hit` / `click` / 所有 Rect 与 id 未动）
- 修改 `src/panel_ai.blood`（新增 `draw_lang` + `usage_line_lang` / `reset_line_lang` / `severity_text` / `forecast_text` + 4 条测试；旧 `draw` / `hit` / `click` 未动）

验证（工作树，CPU 静默窗口内只跑模块测试）：
- `blood check` → `ok: check`
- `blood test -k panel_i18n` → 见状态文件（原 28 + 新 9）
- `blood test -k panel_timer` → 见状态文件（原 12 + 新 4）
- `blood test -k panel_ai` → 见状态文件（原 8 + 新 4）
- 未跑全量 `blood test` / `blood build` / GUI

---

## 1. `src/panel_i18n.blood` 追加函数（7 语言，同一 `lang_idx_of` 规则）

规则不变：`-1` / `1`(zh-CN) / `2`(zh-TW) → 与原硬编码中文**逐字相同**；`0=en · 3=ja · 4=ko · 5=de · 6=fr · 7=es`；其余（8..15、越界）→ 英文。

### Timer / Pomodoro（`tm_*`，22 个）
| 函数 | zh（`-1` 原串） | 用途 |
|---|---|---|
| `tm_tab_countdown` / `tm_tab_pomodoro` | 倒计时 / 番茄钟 | 顶部 tab pill |
| `tm_start` / `tm_pause` / `tm_resume` / `tm_restart` / `tm_next_phase` | 开始 / 暂停 / 继续 / 再来一次 / 下一阶段 | 主按钮 + 番茄钟“下一阶段”小标题 |
| `tm_reset` / `tm_add5` / `tm_skip` | 重置 / +5 分 / 跳过 | 次按钮 |
| `tm_quick_duration` | 快捷时长 | 预设区标题 |
| `tm_running` / `tm_paused` / `tm_time_up` / `tm_ready` / `tm_pick_duration` / `tm_completed` | 进行中 / 已暂停 / 时间到 / 准备开始 / 选择快捷时长 / 已完成 | 字幕状态词 |
| `tm_phase_work` / `tm_phase_short` / `tm_phase_long` / `tm_phase_name(phase, lang)` | 专注 / 短休 / 长休 / 按 `tidebar.timer.PHASE_*` 分派 | 番茄钟阶段名（替代外部 `timer.phase_name`） |
| `tm_minutes(min, lang)` | `${m} 分钟` | 下一阶段字幕（`短休 5 分钟`） |
| `tm_preset_label(min, lang)` | `${m} 分` | 预设 chip（`1 分`, `60 分`） |
| `tm_round_text(cycle, long_every, lang)` | `本轮 ${c} / ${l}` | 轮次卡第一行 |
| `tm_done_text(completed, lang)` | `已完成 ${n} 个专注` | 轮次卡第二行（en/de/fr/es 已处理 1 的单复数） |
| `tm_foot_countdown` / `tm_foot_pomo` | `点击按钮操作 · 重置回到初始时长 · Esc 关闭` / `点击按钮操作 · 跳过切换阶段 · Esc 关闭` | 页脚提示 |

### AI 用量（`ai_*`，14 个）
| 函数 | zh（`-1` 原串） | 用途 |
|---|---|---|
| `ai_title` | `AI 用量` | 标题 |
| `ai_subtitle` | `本地用量 · 5 小时 / 每周` | 副标题 |
| `ai_no_data` | `未检测到本地用量数据` | 无数据行 |
| `ai_usage_line(p5, pw, lang)` | `5 小时 ${p5}% · 本周 ${pw}%` | 用量行（en `5h 35% · Weekly 62%`…） |
| `ai_severity(sev, lang)` | 正常 / 偏低 / 告急（sev 0 / 1 / >=2） | 替代外部 `ai_usage.severity_label` |
| `ai_forecast(status, lang)` | 撑得住 / 有点紧 / 撑不到重置 / 已用尽（`FORECAST_OK..EXHAUSTED`） | 替代外部 `ai_usage.forecast_label`（按真实 status 码传参） |
| `ai_reset_unknown` / `ai_reset_soon` | 重置时间未知 / 即将重置 | 重置行兜底 |
| `ai_window_tag(is_5h, lang)` | `5 小时窗口 ` / `周窗口 `（含尾随空格） | 重置行前缀 |
| `ai_reset_duration(minutes, lang)` | `45 分钟后重置` / `2 小时后重置` / `2 小时 15 分钟后重置` | 替代外部 `ai_usage.format_reset_zh`，按语言本地化 |

---

## 2. `src/panel_timer.blood` 变更

### 2.1 新入口（旧签名完全不变）

```blood
pub fn draw_lang(px: f32, py: f32, p: Palette, tab: i32,
                 t: tidebar.timer.Timer, pm: tidebar.timer.Pomodoro, now_ms: i64, lang: i32)
    needs { tidebar.bridge.Win, std.mem.Arena }

pub fn draw(px: f32, py: f32, p: Palette, tab: i32,
            t: tidebar.timer.Timer, pm: tidebar.timer.Pomodoro, now_ms: i64)
    needs { tidebar.bridge.Win, std.mem.Arena } {
    draw_lang(px, py, p, tab, t, pm, now_ms, -1)
}
```
- 参数前 7 个与原 `draw` 完全同序同类型，末尾追加 `lang: i32`；`needs` 完全一致。
- `hit` / `click` / `click_*` / `tab_rect` / `ctrl_rect` / `chip_rect` / 所有 id 常量**一字未动**。
- 绘制文本统一 `fit_text(..., 原宽度)` 兜底（中文原串均未超宽，输出逐字/逐像素一致）。

### 2.2 新文本助手（旧助手保留，未改）

`countdown_primary_label_lang(t, lang)`、`pomo_primary_label_lang(pm, lang)`、`countdown_caption_lang(t, lang)`、`pomo_caption_lang(pm, lang)`、`next_phase_caption_lang(pm, lang)`、`pomo_round_text_lang(pm, lang)`、`pomo_done_text_lang(pm, lang)`、`preset_label_lang(min, lang)`。
- `lang=-1` 与旧 `countdown_primary_label / pomo_primary_label / countdown_caption / pomo_caption / next_phase_caption / pomo_round_text / pomo_done_text / preset_label` 逐字相同（测试断言）。
- 番茄钟阶段名改用 `panel_i18n.tm_phase_name(pm.phase, lang)`（不依赖外部 `timer.pomo_phase_label`），因此 `专注 / 短休 / 长休` 也会随语言切换。
- 用户自定义倒计时标签 `"$label · $status"` 中的 `$label` 保持原样；`mm:ss`、进度条比例、轮次点、数字不翻译。

---

## 3. `src/panel_ai.blood` 变更

```blood
pub fn draw_lang(px: f32, py: f32, p: Palette,
                 u0: Option<tidebar.ai_usage.AccountUsage>,
                 u1: Option<tidebar.ai_usage.AccountUsage>,
                 u2: Option<tidebar.ai_usage.AccountUsage>, lang: i32)
    needs { tidebar.bridge.Win, std.mem.Arena }

pub fn draw(px, py, p, u0, u1, u2)   // 旧签名保留 -> draw_lang(..., -1)
```
- 参数前 6 个与原 `draw` 同序同类型，末尾加 `lang: i32`；`needs` 一致。
- 新增公开助手：`usage_line_lang(u, lang)`、`reset_line_lang(u, lang)`、`severity_text(sev, lang)`、`forecast_text(status, lang)`；旧 `usage_line` / `reset_line` / `forecast_status` / `forecast_color` / `provider_title` / `hit` / `click` 未改。
- `draw_row_data` / `draw_row_none` / `draw_row` 仅追加 `lang` 参数；所有文字经 `fit_text(..., 原宽度)`。
- **预测/严重度/重置时间**：`draw_lang` 使用 `forecast_text(forecast_status(acc), lang)`（按 `FORECAST_*` status 码）、`severity_text(sev, lang)`（按 severity 码）、`reset_line_lang(acc, lang)`（窗口 tag + 本地化时长）；不再调用外部 `ai_usage.forecast_label / severity_label / format_reset_zh` 进行显示（旧 `draw` 走 `-1` 时 text 与旧版逐字相同，测试断言）。
- 供应商名 `Claude Code / Codex / T3 Code / AI` 为品牌名，不翻译；百分比、剩余环、`--` 不翻译。

---

## 4. `src/main.blood` 最小接线（仅 2 处绘制调用）

当前 `main.blood @ d5aa9d8`（draw 分支）：

```blood
                } else if pan_vis == 4 {
                    tidebar.panel_timer.draw(pf_vis.rect.x, pf_vis.rect.y, p, tm_tab, tm, pm, mono_ms)
                } else if pan_vis == 7 {
                    ...
                } else if pan_vis == 9 {
                    let now_s = tidebar.bridge.Win.unix_now()
                    tidebar.panel_ai.draw(pf_vis.rect.x, pf_vis.rect.y, p,
                        tidebar.ai_usage.load_local(0, now_s), tidebar.ai_usage.load_local(1, now_s), tidebar.ai_usage.load_local(2, now_s))
                }
```

### 方案 A（B7 语言变量未接线时）：末尾传字面 `-1`，像素 100% 不变

```blood
                } else if pan_vis == 4 {
                    tidebar.panel_timer.draw_lang(pf_vis.rect.x, pf_vis.rect.y, p, tm_tab, tm, pm, mono_ms, -1)
                } else if pan_vis == 7 {
                    ...
                } else if pan_vis == 9 {
                    let now_s = tidebar.bridge.Win.unix_now()
                    tidebar.panel_ai.draw_lang(pf_vis.rect.x, pf_vis.rect.y, p,
                        tidebar.ai_usage.load_local(0, now_s), tidebar.ai_usage.load_local(1, now_s), tidebar.ai_usage.load_local(2, now_s), -1)
                }
```

### 方案 B（已按 `CONTRACT-B7-I18N.md` §3 接线语言解析后）：把 `-1` 换成 `set_lang`

```blood
                } else if pan_vis == 4 {
                    tidebar.panel_timer.draw_lang(pf_vis.rect.x, pf_vis.rect.y, p, tm_tab, tm, pm, mono_ms, set_lang)
                } else if pan_vis == 7 {
                    ...
                } else if pan_vis == 9 {
                    let now_s = tidebar.bridge.Win.unix_now()
                    tidebar.panel_ai.draw_lang(pf_vis.rect.x, pf_vis.rect.y, p,
                        tidebar.ai_usage.load_local(0, now_s), tidebar.ai_usage.load_local(1, now_s), tidebar.ai_usage.load_local(2, now_s), set_lang)
                }
```
- B7 §3.4 起 `set_lang = tidebar.i18n_store.resolve_lang(cur_lang, lang_tags)`（0..15 生效语言）。
- **注意**：未套用 B7 契约时 `set_lang` 仍是旧占位 `0`（英文）；此时必须用方案 A 的字面 `-1`。与 `CONTRACT-HOME-I18N.md` §3、`CONTRACT-PANELS-I18N2.md` §4 规则一致。
- 设置面板切换语言更新 `set_lang` 后，Timer / AI 面板下一帧即用新语言；`panel_id == 4` / `9` 的打开、键盘与 `idle_ms` 逻辑无需改动。

---

## 5. 诚实边界（未翻译 / 保持原样）

1. **Timer**：`mm:ss` 数字、进度条、轮次点、Esc 键名不变；倒计时用户自定义标签（如「煮茶」）保持用户内容；`tidebar.timer` 模块自身的 `phase_name/pomo_phase_label` 仍为中文，但本面板显示已改用 `panel_i18n.tm_phase_name`（其它模块若仍调用 timer 的中文标签不在本契约范围）。
2. **AI 用量**：供应商品牌名（Claude Code / Codex / T3 Code / AI）与账户 label（来自系统/配置）不翻译；百分比、环扫描进度不翻译；`--` 占位不变。
3. `zh-TW`（索引 2）复用简体中文表（`is_zh_like` 为 true）；i18n 的 8..15（it/pt/ru/pl/cs/hu/tr/vi）回退英文；未知值回退英文。
4. 本任务只做面板绘制文案；`hit`/`click`/几何/面板 `W/H`（Timer 384x420，AI 420x320）全部未变，`verify-panels.py` 预期零回归。
5. 未跑全量 `blood test`/`blood build`/GUI（静默窗口纪律）；由 integrator 合入后跑全量门禁与面板截图回归。
6. `panel_i18n.blood` 已累计 Home/Quick/Notify/Timer/AI 五组文案；后续若要扩展更多语言（8..15），在 `pick` 增加分支并同步 `lang_idx_of` 即可。

---

## 6. 交付 commit

- 文件：`src/panel_i18n.blood`、`src/panel_timer.blood`、`src/panel_ai.blood`
- 分支 `TryWorld2026/s7-settings-edit`；commit：**`见状态文件 / worker_done`**（未 push、未 merge main）
