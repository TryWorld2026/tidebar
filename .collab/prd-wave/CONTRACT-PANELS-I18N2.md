# CONTRACT-PANELS-I18N2 — G-03 Quick / Notify 面板多语言 `*_draw_lang`

基线：`main` @ `6419d9a`（已 merge 进 `TryWorld2026/s7-settings-edit`，含 B7b Home 多语言）。交付文件仅 3 个：
- 修改 `src/panel_i18n.blood`（追加 quick/notify 文案函数 + 11 条测试；原 Home 函数与 17 条测试未动）
- 修改 `src/panel_quick.blood`（新增 `draw_lang` / `draw_page_lang` / `draw_ext_lang` + `*_lang` 文案助手 + 5 条测试；旧 `draw` / `draw_page` / `draw_ext` 保留并委托 `-1`；**几何/hit/click/id 一字未动**）
- 修改 `src/panel_notify.blood`（新增 `draw_lang` + `rel_label` / `empty_copy` / `title_w17` + 5 条测试；旧 `draw` 保留并委托 `-1`；hit/click/id 一字未动）

验证记录（工作树）：
- `blood check` → `ok: check`
- `blood test -k panel_i18n` → **28/28**（原 17 + 新 11）
- `blood test -k panel_quick` → **29/29**（原 24 + 新 5）
- `blood test -k panel_notify` → **15/15**（原 10 + 新 5）
- 未跑全量 `blood test` / `blood build` / GUI（遵循并行纪律，只用 `-k`）

---

## 1. `src/panel_i18n.blood` 追加函数（7 语言，同一 `lang_idx_of` 规则）

`-1` / `1`(zh-CN) / `2`(zh-TW) → 中文原串（与旧硬编码逐字相同）；`0=en · 3=ja · 4=ko · 5=de · 6=fr · 7=es`；其余（8..15、越界）→ 英文。

### Quick（panel_quick）
`q_title` 快捷设置 · `q_mute` 静音 · `q_unmute` 已静音 · `q_unavail` 不可用 · `q_no_audio` 不可用（短音无可用标签，给 60/64 DIP 药丸与滑条值） · `q_bt` 蓝牙 · `q_power` 电源 · `q_clip` 剪贴板 · `q_history` 历史记录 · `q_vol` 音量 · `q_bright` 亮度 · `q_shot` 截图 · `q_timer` 计时 · `q_settings` 设置 · `q_on` 已开启 · `q_off` 已关闭 · `q_connected` 已连接 · `q_connecting` 正在连接… · `q_disconnected` 未连接 · `q_charging` 充电中 · `q_charged` 已充满 · `q_remaining` 剩余 · `q_ac` 交流供电 · `q_plan` 电源计划 · `q_plan_line(name, lang)`（`电源计划 · <name>`，name 为系统数据不翻译） · `q_more` 更多 › · `q_back` ‹ 返回 · `q_back_quick` ‹ 返回快捷设置 · `q_ext_title` 扩展工具 · `q_ext_sub` X-08 · 系统入口 · `q_ext_hint` 点击磁贴执行 · 「系统设置」类会打开 Windows 设置页。

### Notify（panel_notify）
`n_title` 通知 · `n_clear_all` 清除全部 · `n_auth` 授权读取通知 · `n_open_settings` 打开 Windows 通知设置 · `n_close` 关闭 · `n_foot` 点击行打开应用 · × 清除单条 · `n_count(total, lang)`（`N 条` / `N notifications` / `N 件` / `N개` / `N Einträge` / `N éléments` / `N elementos`） · `n_empty_title/n_empty_sub`（Allowed 空态） · `n_unspec_title/n_unspec_sub`（需授权） · `n_denied_title/n_denied_sub`（被拒） · `n_unavail_title/n_unavail_sub`（服务不可用） · `n_empty_for(state, lang)`（按 `notify.empty_state()` 1..4 返回 (title, hint)） · `notify_rel(now_ms, time_ms, tz_min, lang)`（通知相对时间；zh 与 `notify.relative_time_tz` 逐字一致）。

> 补充：`q_no_audio`/`q_unavail` 区分是为宽度：`q_unavail` 用于磁贴副标题/电源计划（98 DIP），`q_no_audio` 用于 66 DIP 静音药丸与 64 DIP 滑条值（"No audio / Kein Ton / Aucun son / Sin audio / 音声なし / 소리 없음 / 不可用"）。

---

## 2. `src/panel_quick.blood` 变更

### 2.1 新入口（旧签名不变）

```blood
pub fn draw_lang(px: f32, py: f32, p: Palette, lang: i32)
    needs { tidebar.bridge.Win, std.mem.Arena, tidebar.bridge_sysext.Native }

pub fn draw_page_lang(px: f32, py: f32, p: Palette, page: i32, mic_muted: i32, dark: bool, lang: i32)
    needs { tidebar.bridge.Win, std.mem.Arena, tidebar.bridge_sysext.Native }

pub fn draw_ext_lang(px: f32, py: f32, p: Palette, mic_muted: i32, dark: bool, lang: i32)
    needs { tidebar.bridge.Win, std.mem.Arena }

// 旧入口保持签名，内部委托 lang = -1：
pub fn draw(px, py, p)                         // -> draw_lang(..., -1)
pub fn draw_ext(px, py, p, mic_muted, dark)    // -> draw_ext_lang(..., -1)
pub fn draw_page(px, py, p, page, mic_muted, dark) // -> draw_page_lang(..., -1)
```

### 2.2 本地化助手（旧助手保持不变）

`wifi_tile_sub_lang(state, ssid, signal, lang)`、`bt_status_lang(available, enabled, lang)`、`plan_text_lang(name, count, active, lang)`、`footer_state_lang(bat_present, pct, charging, lang)`、`footer_plan_text_lang(name, count, active, lang)`、`grid_label_lang(slot, muted, lang)`。
- `lang=-1` 逐字等于旧 `wifi_tile_sub / bt_status / plan_text / footer_state / footer_plan_text / grid_label`（测试断言）。
- **系统数据不翻译**：Wi-Fi SSID、电源计划名（`pname`）原样显示；仅 UI 固定词（已连接/已开启/电源计划/…）本地化。
- 绘制时对标题/药丸/磁贴标题/副标题/滑条标签/页脚/扩展页标题副标题与提示统一使用 `fit_text(..., 原宽度)`；中文原串均未超宽，输出与旧绘制逐字相同。
- 第 1 页新增（已存在）导航药丸 `更多 ›` 使用 `q_more(lang)`；第 2 页 `‹ 返回` / `‹ 返回快捷设置` / 标题 / 副标题 / 底部提示使用 `q_*`；**9 个扩展磁贴的标题/副标题仍来自 `tidebar.quick_ext.tile_title/tile_subtitle`（中文，未翻译）** — 见 §5。
- `hit` / `hit_for` / `hit_page` / `click` / `action_for_id` / 所有 `Rect` / id 常量**完全未改**；`(293,155)` 仍为 `ID_CLIPBOARD (900)`（新增测试断言）。

---

## 3. `src/panel_notify.blood` 变更

```blood
pub fn draw_lang(px: f32, py: f32, p: Palette, status: i32,
                 items: Vec<tidebar.notify.NotifyItem>, sel: i32, scroll: i32, hover: i32, lang: i32)
    needs { tidebar.bridge.Win, std.mem.Arena }

pub fn draw(px, py, p, status, items, sel, scroll, hover)   // 旧签名保留 -> draw_lang(..., -1)
```

- 标题 `n_title(lang)`；计数徽标位置按标题实测宽度动态放置：`bx = px + PAD + 12 + title_w17(title)`。中文 `title_w17("通知") == 34.0` → `PAD + 46`，与旧位置**完全一致**（测试断言）；英文/德文等 `Notifications/Benachrichtigungen` 徽标右移到标题后，标题盒宽 290（zh 仍 72），避免与徽标重叠。
- `清除全部`、页脚提示与 `N 条`、空态标题/说明、`授权读取通知` / `打开 Windows 通知设置` 按钮全部走 `panel_i18n`；空态文案按 `notify.empty_state()`（1/2/3/4）映射 `n_empty_for`。
- 行内相对时间：zh-like（-1/1/2）继续调 `tidebar.notify.relative_time_tz`（像素逐字一致）；其它语言调 `panel_i18n.notify_rel(now_ms, time_ms, tz_min, lang)`（刚刚/N 分钟前/N 小时前/昨天/M月D日 的本地化等价，含 `12月25日 / Dec 25 / 25.12. / 25/12 / 12월 25일`）。
- `hit` / `click` / `btn1_id` / `btn2_id` / 所有 `Rect` / id 常量完全未改。
- 用户内容（app 名、通知标题、正文片段）与 `notify.fit_text` 原样，不翻译。

---

## 4. `src/main.blood` 最小接线（仅 2 处绘制调用）

当前 `main.blood @ 6419d9a`（draw 分支，约 line 3473–3496）：

```blood
                if pan_vis == 2 {
                    tidebar.panel_quick.draw(pf_vis.rect.x, pf_vis.rect.y, p)
                } else if pan_vis == 3 {
                    ...
                } else if pan_vis == 11 {
                    tidebar.panel_notify.draw(pf_vis.rect.x, pf_vis.rect.y, p, nt_status, nt_items,
                                              nt_sel, nt_scroll, nt_hover)
                } else if pan_vis == 5 {
```

### 4.1 方案 A（零风险 / B7 语言变量未接线时）：末尾传字面 `-1`（像素 100% 不变）

```blood
                if pan_vis == 2 {
                    tidebar.panel_quick.draw_lang(pf_vis.rect.x, pf_vis.rect.y, p, -1)
                } else if pan_vis == 3 {
                    ...
                } else if pan_vis == 11 {
                    tidebar.panel_notify.draw_lang(pf_vis.rect.x, pf_vis.rect.y, p, nt_status, nt_items,
                                                   nt_sel, nt_scroll, nt_hover, -1)
                } else if pan_vis == 5 {
```

若 S5C 的 Quick 扩展页契约（`CONTRACT-S5C-QUICK-EXT.md` §2.5）也已接线，则对应位置改为：
```blood
                if pan_vis == 2 {
                    let qmic = if quick_page != 0 { tidebar.bridge_na.Native.mic_muted() } else { 0 - 1 }
                    tidebar.panel_quick.draw_page_lang(pf_vis.rect.x, pf_vis.rect.y, p, quick_page, qmic, dark, -1)
                }
```
（`quick_page` / `qmic` / `dark` 沿用 S5C 契约里的变量。）

### 4.2 方案 B（已按 `CONTRACT-B7-I18N.md` §3 接入语言解析）：把 `-1` 换成 `set_lang`

- B7 §3.4 起 `set_lang = tidebar.i18n_store.resolve_lang(cur_lang, lang_tags)`（0..15 生效语言；`-1` 跟随系统按 Windows UI 语言解析）。
- Quick（当前 main 未接 S5C）：
  ```blood
  tidebar.panel_quick.draw_lang(pf_vis.rect.x, pf_vis.rect.y, p, set_lang)
  ```
- Quick（已接 S5C 扩展页）：
  ```blood
  let qmic = if quick_page != 0 { tidebar.bridge_na.Native.mic_muted() } else { 0 - 1 }
  tidebar.panel_quick.draw_page_lang(pf_vis.rect.x, pf_vis.rect.y, p, quick_page, qmic, dark, set_lang)
  ```
- Notify：
  ```blood
  tidebar.panel_notify.draw_lang(pf_vis.rect.x, pf_vis.rect.y, p, nt_status, nt_items,
                                 nt_sel, nt_scroll, nt_hover, set_lang)
  ```
- **注意**：在未套用 B7 契约的当前 main 上，`set_lang` 仍是旧占位 `0`（英文）；此时必须用方案 A 的字面 `-1`，否则默认界面会变英文。Home 的 `CONTRACT-HOME-I18N.md` §3 同规则。
- 设置面板切换语言（旧 `sid >= 300+i` 或 S7 `sid >= 2000+i` 分支）更新 `set_lang` 后，Quick/Notify 下一帧绘制即用新语言，无需额外 hook。

---

## 5. 诚实边界（未翻译 / 保持原样）

1. **Quick 第 2 页 9 个扩展磁贴的标题与副标题**：`draw_ext_tile` 仍调用 `tidebar.quick_ext.tile_title(slot)` / `tile_subtitle(slot, mic_muted, dark_i)`（中文，如「麦克风静音」「系统设置」「当前：深色」）。`quick_ext.blood` 不在本 worker 文件边界；本契约只本地化第 2 页 chrome（标题、`X-08 · 系统入口` 副标题、`‹ 返回`、`‹ 返回快捷设置`、底部提示）。后续若要本地化：在 `panel_i18n` 加 9 个扩展磁贴标题/副标题表，或在 `quick_ext` 增加 `*_lang` 版本。
2. **系统数据不翻译**：Wi-Fi SSID、电源计划名（如「平衡」/ Balanced 由 Windows 提供）、通知的 app 名 / 标题 / 正文、剪贴板/待办等用户内容。
3. **Quick 第 2 页返回便捷性**：`更多 ›` / `‹ 返回` 已本地化；`W/H=400x468`、全部 Rect、hit/click id 未变。
4. **Notify 标题徽标 x 位置**：非 zh 语言会按标题宽度右移（仅视觉，不改任何 Rect/hit）；zh-like 与旧位置 `PAD+46` 逐像素一致。
5. **Notify 时间字符串**：zh-like 继续由 `notify.relative_time_tz` 生成（中文原样）；其它 7 表语言用 `panel_i18n.notify_rel` 等价本地化（逻辑与 notify 相同：<60s 刚刚，<60min N 分钟前，同日 N 小时前，前一日昨天，更早 `M月D日` / `Dec 25` / `25.12.` / `25/12`）。
6. `zh-TW` 复用简体中文表（`is_zh_like` 为 true）；i18n 的 8..15（it/pt/ru/pl/cs/hu/tr/vi）回退英文。
7. 未覆盖：Quick 磁贴副标题的 `WI-FI` SSID 信号百分比（`"… · 80%"` 中的 `%` 保持）；音量/亮度百分比数字；`Focus 25` 等英文通用项。
8. 未跑全量 `blood test`/`build`/GUI；由 integrator 在安静窗口合入后跑全量门禁与 `verify-panels.py` / `verify-panel-motion.py` 回归（预期零回归：几何/点击点未动）。

---

## 6. 交付 commit

- 文件：`src/panel_i18n.blood`、`src/panel_quick.blood`、`src/panel_notify.blood`
- 分支 `TryWorld2026/s7-settings-edit`；commit：**`2ee6e69`**（未 push、未 merge main）
- 验证：`blood check` ok；`-k panel_i18n` 28/28；`-k panel_quick` 29/29（原 24 + 新 5）；`-k panel_notify` 15/15（原 10 + 新 5）；未跑全量/GUI
