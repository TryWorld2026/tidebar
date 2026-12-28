# B7c 状态 — Quick / Notify 面板多语言 `*_draw_lang`（G-03 第二块）

- 负责人：B7c（s7-settings-edit 续作），dispatch `ctx_0df705133b40`
- 工作树：`C:\Users\18225\orca\workspaces\Tidebar\s7-settings-edit`，分支 `TryWorld2026/s7-settings-edit`，已 `git merge main` → `6419d9a`
- 契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-PANELS-I18N2.md`

## 当前状态：实现 + 模块测试完成，已提交（commit `2ee6e69`）

### 已完成
- `src/panel_i18n.blood`（追加，原 Home 函数与 17 条测试未动）：
  - Quick：`q_title/q_mute/q_unmute/q_unavail/q_no_audio/q_bt/q_power/q_clip/q_history/q_vol/q_bright/q_shot/q_timer/q_settings/q_on/q_off/q_connected/q_connecting/q_disconnected/q_charging/q_charged/q_remaining/q_ac/q_plan/q_plan_line/q_more/q_back/q_back_quick/q_ext_title/q_ext_sub/q_ext_hint`
  - Notify：`n_title/n_clear_all/n_auth/n_open_settings/n_close/n_foot/n_count/n_empty_title/n_empty_sub/n_unspec_title/n_unspec_sub/n_denied_title/n_denied_sub/n_unavail_title/n_unavail_sub/n_empty_for/notify_rel`
  - 7 语言（zh/en/ja/ko/de/fr/es），`-1`/zh-CN/zh-TW 与原中文逐字相同，8..15 回退英文；+11 条测试
- `src/panel_quick.blood`（改，+5 条测试）：
  - 新增 `draw_lang(px,py,p,lang)`、`draw_ext_lang(...,lang)`、`draw_page_lang(...,page,mic_muted,dark,lang)`；旧 `draw/draw_ext/draw_page` 委托 `-1`；
  - 新增 `wifi_tile_sub_lang / bt_status_lang / plan_text_lang / footer_state_lang / footer_plan_text_lang / grid_label_lang`；
  - 第 1 页：标题/更多药丸/静音药丸/4 磁贴标题与 UI 副标题/音量·亮度标签/4 宫格/页脚状态与电源计划；第 2 页：标题、`X-08 · 系统入口`、`‹ 返回`、`‹ 返回快捷设置`、底部提示；**几何、hit/click、id、`(293,155)==ID_CLIPBOARD` 完全未改**；SSID/电源计划名系统数据不翻译。
- `src/panel_notify.blood`（改，+5 条测试）：
  - 新增 `draw_lang(...,lang)`；旧 `draw` 委托 `-1`；
  - 标题/计数徽标（非 zh 按标题实测宽度右移，zh 仍 `PAD+46` 逐像素一致）/清除全部/页脚提示与计数/四态空态标题·说明/两个按钮/相对时间（zh 仍走 `notify.relative_time_tz`，其它语言走 `notify_rel`）；
  - hit/click/id/Rect 未改；用户内容不翻译。

### 验证记录
- `blood check` → `ok: check`
- `blood test -k panel_i18n` → **28/28**
- `blood test -k panel_quick` → **29/29**（原 24 + 新 5）
- `blood test -k panel_notify` → **15/15**（原 10 + 新 5）
- 未跑全量 `blood test` / `blood build` / GUI（遵守并行纪律）

### 关键接线（详见契约 §4）
1. Quick（当前 main 约 3474）：`panel_quick.draw(...)` → `draw_lang(..., lang_arg)`；若 S5C 扩展页已接：`draw_page(...)` → `draw_page_lang(..., quick_page, qmic, dark, lang_arg)`。
2. Notify（约 3494）：`panel_notify.draw(...)` → `draw_lang(..., lang_arg)`。
3. `lang_arg`：未接 B7 时用字面 `-1`（像素 100% 不变；注意当前 main `set_lang` 仍是占位 0=英文，不可直接用）；接好 `CONTRACT-B7-I18N.md` §3 后传 `set_lang`（已解析 0..15）。
4. Home 的 `CONTRACT-HOME-I18N.md` §3 同规则。

### 诚实边界（契约 §5）
- Quick 第 2 页 9 个扩展磁贴标题/副标题仍由 `quick_ext.tile_title/tile_subtitle` 提供（中文，本 worker 边界外）；只翻译第 2 页 chrome。
- 系统数据（SSID、电源计划名、通知 app/标题/正文、用户内容）不翻译；百分比/`Focus 25` 等保持。
- zh-TW 复用简体；8..15 回退英文。

### 待办
- [x] panel_notify 测试绿（15/15）
- [x] commit 3 个文件 → `2ee6e69`
- [x] worker_done 回报
