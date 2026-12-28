# CONTRACT — S5c：Quick 面板 X-08 扩展页（`quick_ext` 接入 `panel_quick`）

作者：S5（worker `s5-audio-net`，dispatch `ctx_82afd290e5b0`）
基线：`main` @ `dce0b89`（已含 S5/S5b 文件）
改动文件：**仅 `src/panel_quick.blood`**（新文件列表外零改动）。提交：见 status 文件。

> 兼容性总览
> - 旧 `hit(x,y)` / `click(id)` / `draw(px,py,p)` **签名与第 1 页布局、id 完全不变**；`verify-panels.py` 的剪贴板磁贴点击坐标 `(293,155)` 仍命中 `ID_CLIPBOARD = 900`（`W=400, H=468` 不变）。
> - 唯一可见变化：第 1 页 header 空白处（标题与静音药丸之间，x 234..302, y 14..38）新增小药丸 `更多 ›` → `hit_for()/hit()` 返回新 id **`ID_MORE = 410`**；`action_for_id(410) == ACT_NONE`（`click()` 不触碰硬件）。
> - 新增第 2 页（X-08 扩展磁贴）：`draw_page` / `hit_page` / `draw_ext` / `hit_ext_for` / `decode_ext_qid`；页面状态 `quick_page` 由 `main.blood` 持有，本模块无任何全局状态。
> - 扩展磁贴 qid = **`920 + slot`**（slot 0..8 → 920..928，对应 `tidebar.quick_ext` 的 `QE_*` 0..8），与旧 id（12/20/30、500..600、700..800、900..903）及 410/411 完全不相交。

---

## 1. `panel_quick` 新增 API（已交付）

```blood
pub const ID_MORE: i32 = 410        // 第 1 页 header 药丸 "更多 ›"
pub const ID_BACK: i32 = 411        // 第 2 页 header 药丸 "‹ 返回" 与底部 "‹ 返回快捷设置" 按钮
pub const EXT_QID_BASE: i32 = 920   // 扩展磁贴 qid = 920 + slot

pub fn page_nav_rect() -> Rect      // {234, 14, 68, 24} 两页共用 header 药丸
pub fn ext_back_rect() -> Rect      // {20, 388, 360, 36} 第 2 页底部返回按钮
pub fn ext_count() -> i32           // = tidebar.quick_ext.tile_count() = 9
pub fn ext_qid(slot: i32) -> i32    // 920 + slot，越界 -1
pub fn ext_tile_rect(slot: i32) -> Rect  // 3x3 网格（x0=20,y0=54,w=113.3333,h=100,gap=10）
pub fn decode_ext_qid(qid: i32) -> i32   // 920..928 -> quick_ext.tile_action_kind(slot)，否则 0
pub fn hit_ext_for(x: f32, y: f32) -> i32   // 纯几何（第 2 页）：tile qid / ID_BACK / -1
pub fn hit_page(page: i32, x: f32, y: f32) -> i32   // page==0 -> hit(x,y)；否则 hit_ext_for
pub fn draw_ext(px: f32, py: f32, p: tidebar.palette.Palette, mic_muted: i32, dark: bool)
pub fn draw_page(px: f32, py: f32, p: tidebar.palette.Palette, page: i32, mic_muted: i32, dark: bool)
```

- 第 2 页视觉：标题 `扩展工具` + 副标题 `X-08 · 系统入口` + 右上 `‹ 返回`；3×3 磁贴（圆图标座 + `tile_title(slot)` + 动态 `tile_subtitle(slot, mic_muted, dark)`；麦克风静音与深色磁贴在激活时用 accent 底 + 1px accent 描边）；底部 `‹ 返回快捷设置` 按钮 + 提示线。9 个磁贴全部在 `[0,400]×[0,468]` 内互不重叠（顶部 54..374，返回按钮 388..424，提示 434..454）。
- 所有图标为矢量绘制（无 emoji）；Smooth 质感 token 沿用 `card_bg/track_bg/accent_fill/with_alpha`。
- 第 1 页仅多画 `更多 ›` 药丸（`draw_nav_pill`），其余元素坐标、id 均未变。

---

## 2. `main.blood` 精确补丁（已在本分支副本 `O:\s5c-check` 套用并通过 `blood check`）

> 前提：`tidebar.bridge_na.Native` 已按 `CONTRACT-S5-AUDIO.md` §2 在 `main()` 的 `provide` 链与 `run_app` 的 `needs` 中加入（`quick_ext` 的麦克风/输出磁贴直接调用它）。若 integrator 尚未合并 S5 接线，请一并套用（本补丁验证副本已套用）。
> 音频面板变量名说明：`QEA_OPEN_PANEL_AUDIO` 分支只设置 `panel_id = 12` / `panel_w/h`；若 Pass 1 已按 S5 契约 §2.3 在打开时填充 `au_*` 快照，请把该快照 helper 调用放进下面的 `// AUDIO_SNAPSHOT` 注释处（变量名以 S5 契约 `au_names/au_vols/au_mutes/au_outs/au_out_sel/au_master/au_sel/au_scroll/au_hover/au_refresh_ms` 为准；未接前面板会显示空态，不会崩溃）。

### 2.1 新增状态变量（在 `let pan_press_h: f32 = 0.0` 之后，约行 1285）

```blood
    // S5c: quick settings page (0 = main, 1 = X-08 extended tiles; panel_id 2).
    let quick_page: i32 = 0
```

### 2.2 `cmd == 281` 打开快捷设置时回到主页（约行 1999）

```blood
                    } else if cmd == 281 {
                        panel_id = 2
                        panel_w = tidebar.panel_quick.W
                        panel_h = tidebar.panel_quick.H
                        prev_on = false
                        ov_on = false
                        quick_page = 0
                        tidebar.bridge.Win.set_key_mode(0)
                        repaint = true
```

### 2.3 面板关闭时复位（`if sm_close {` 块内，约行 2617）

```blood
                if sm_close {
                    // G3: the screenshot overlay's captured bitmap stays alive while surface 11
                    // retracts into the bar; it is released once the panel has collapsed (or on
                    // the next open). panel_id returns to 0 right away so no closed-panel input fires.
                    if panel_id == 6 { pan_release_shot = true }
                    quick_page = 0
                    panel_id = 0
                    tidebar.bridge.Win.set_key_mode(0)
                    repaint = true
                }
```

### 2.4 点击分支（`panel_id == 2`，约行 2195）：`hit` → `hit_page`，新增 410/411 与 920..928 分支

```blood
                } else if panel_id == 2 {
                    if ev.kind == 1 && in_panel {
                        let qid = tidebar.panel_quick.hit_page(quick_page, ev.x - pf_ev.rect.x, ev.y - pf_ev.rect.y)
                        if qid == 900 {
                            panel_id = 3
                            panel_w = tidebar.panel_clipboard.W
                            panel_h = tidebar.panel_clipboard.H
                            cl_query = ""
                            cl_filter = 0
                            cl_sel = 0
                            cl_scroll = 0
                            tidebar.bridge.Win.set_key_mode(1)
                            repaint = true
                        } else if qid == 901 {
                            panel_id = 4
                            panel_w = tidebar.panel_timer.W
                            panel_h = tidebar.panel_timer.H
                            repaint = true
                        } else if qid == 902 {
                            if pan_release_shot {
                                tidebar.bridge_img.Native.reset()
                                let _ = tidebar.bridge_shot.Native.release()
                                pan_release_shot = false
                            }
                            if tidebar.bridge_shot.Native.grab() != 0 {
                                tidebar.bridge_img.Native.reset()
                                panel_id = 6
                                panel_w = tidebar.panel_shot.W
                                panel_h = tidebar.panel_shot.H
                                prev_on = false
                                ov_on = false
                                sh_sel = tidebar.screenshot.selection_none()
                                sh_src = tidebar.screenshot.Rect { x: 0, y: 0, w: 0, h: 0 }
                                sh_win = tidebar.screenshot.Rect { x: 0, y: 0, w: 0, h: 0 }
                                sh_drag = false
                                sh_hx = -1.0
                                sh_hy = -1.0
                                tidebar.bridge.Win.set_key_mode(1)
                                repaint = true
                            }
                        } else if qid == 903 {
                            panel_id = 5
                            panel_w = tidebar.panel_settings.W
                            panel_h = tidebar.panel_settings.H
                            prev_on = false
                            ov_on = false
                            tidebar.bridge.Win.set_key_mode(0)
                            repaint = true
                        } else if qid == tidebar.panel_quick.ID_MORE {
                            quick_page = 1
                            repaint = true
                        } else if qid == tidebar.panel_quick.ID_BACK {
                            quick_page = 0
                            repaint = true
                        } else if qid >= tidebar.panel_quick.EXT_QID_BASE && qid < tidebar.panel_quick.EXT_QID_BASE + tidebar.quick_ext.tile_count() {
                            let slot = qid - tidebar.panel_quick.EXT_QID_BASE
                            let k = tidebar.quick_ext.tile_action_kind(slot)
                            if k == tidebar.quick_ext.QEA_MIC_TOGGLE {
                                let m = tidebar.bridge_na.Native.mic_muted()
                                if m >= 0 {
                                    let _ = tidebar.bridge_na.Native.mic_set_mute(if m > 0 { 0 } else { 1 })
                                }
                            } else if k == tidebar.quick_ext.QEA_OPEN_PANEL_AUDIO {
                                panel_id = 12
                                panel_w = tidebar.panel_audio.W
                                panel_h = tidebar.panel_audio.H
                                prev_on = false
                                ov_on = false
                                tidebar.bridge.Win.set_key_mode(0)
                                // AUDIO_SNAPSHOT: if S5 §2.3 audio-panel open code exists, run the
                                // same au_* snapshot here (sessions/outputs/master/mic/refresh_ms).
                            } else if k == tidebar.quick_ext.QEA_CYCLE_OUTPUT {
                                let oc = tidebar.bridge_na.Native.output_count()
                                if oc > 1 && tidebar.bridge_na.Native.output_switch_supported() != 0 {
                                    let cur = tidebar.bridge_na.Native.output_default()
                                    let base = if cur < 0 { 0 } else { cur }
                                    let _ = tidebar.bridge_na.Native.output_set_default((base + 1) % oc)
                                } else {
                                    let _ = tidebar.bridge_launcher.open_target(tidebar.quick_ext.tile_uri(slot))
                                }
                            } else if k == tidebar.quick_ext.QEA_OPEN_SETTINGS_URI {
                                let _ = tidebar.bridge_launcher.open_target(tidebar.quick_ext.tile_uri(slot))
                            } else if k == tidebar.quick_ext.QEA_CYCLE_DARK {
                                dark_ov = if dark_ov == 1 { 2 } else { 1 }
                                dark = if dark_ov == 1 { true } else if dark_ov == 2 { false } else { tidebar.bridge.Win.system_theme() != 0 }
                                persist(preset_id, dark_ov, material, strength, tier, pos_flag, show_clock, use_24h, accent_mode, middle_mode, motion_mode, speed_mode, auto_hide, n, show_apps, xoff.to_i32(), show_desk, radius_dip, gap_dip, imported_flag, show_sys, accent_hex)
                            } else if k == tidebar.quick_ext.QEA_EYEDROPPER {
                                let _ = tidebar.bridge.Win.pick_screen_color()
                            }
                            repaint = true
                        } else if qid >= 0 {
                            let _ = tidebar.panel_quick.click(qid)
                            repaint = true
                        }
                    }
```

要点：
- `QEA_MIC_TOGGLE`：`bridge_na.Native.mic_muted()`（0/1/-1）→ `mic_set_mute(if m > 0 { 0 } else { 1 })`；无麦克风时 `-1` 不动作。
- `QEA_OPEN_PANEL_AUDIO`：`panel_id = 12` + `panel_audio.W/H`；`panel_audio` 模块已存在，故 `blood check` 通过。`AUDIO_SNAPSHOT` 处按 S5 契约 §2.3 追加 `au_*` 快照（可选但推荐，否则进入面板为空态；点开后再关重开可刷新）。
- `QEA_CYCLE_OUTPUT`：等价 `output_switch` 的别名 `output_set_default`（S5b）；仅 1 个输出端点/不支持切换时回退打开 `tile_uri(slot) = ms-settings:sound`。
- `QEA_OPEN_SETTINGS_URI`：`tidebar.bridge_launcher.open_target(uri)`（`launcher_bridge` 已有 Blood 包装，内部转 CStr 调 `tb_launch_open_target`；`run_app` 已 provide `bridge_launcher.Native` + `std.mem.Arena`）。
- `QEA_CYCLE_DARK`：复用现有 `cmd 125..127` 的 `dark_ov` 循环与 `persist(...)` 调用（`dark_ov == 1 ? 2 : 1` 在深/浅间切换；`dark` 同步重算使当帧生效）。如果只想要 深/浅（不回到跟随系统），此实现保持与现有菜单一致的二进制循环（1↔2）。
- `QEA_EYEDROPPER`：复用 `tidebar.bridge.Win.pick_screen_color()`（现有 F-04 取色入口；宿主可按需接后续 hex 提示）。
- `ID_MORE`/`ID_BACK` 在 `qid >= 0` 兜底之前处理，`click()` 永远不会收到 410/411/920+（它们都不在 `action_for_id` 的硬件段）。

### 2.5 绘制分支（约行 3258）

把：
```blood
                if pan_vis == 2 {
                    tidebar.panel_quick.draw(pf_vis.rect.x, pf_vis.rect.y, p)
                }
```
替换为：
```blood
                if pan_vis == 2 {
                    let qmic = if quick_page != 0 { tidebar.bridge_na.Native.mic_muted() } else { 0 - 1 }
                    tidebar.panel_quick.draw_page(pf_vis.rect.x, pf_vis.rect.y, p, quick_page, qmic, dark)
                }
```
（`qmic` 为 -1 时 `quick_ext.tile_subtitle` 把麦克风副标题显示为 `关`；`dark` 为现成的 `let dark: bool`。第 1 页走 `draw()` 原逻辑 + `更多 ›` 药丸；第 2 页走 `draw_ext`。）

---

## 3. 验证

- `blood check` → `ok: check`（本工作树）。
- `blood test -k panel_quick` → **24/24 passed**（原 14 + 新增 10 条扩展页测试；含旧剪贴板点 `(293,155) == ID_CLIPBOARD`、410/411/920..928 不冲突、3×3 网格全部在面板内且互不重叠、`decode_ext_qid(920+s)` 与 `quick_ext` 动作一一对应、`hit_ext_for` 边界半开）。
- 契约补丁实测：在 `ovnfs new --name s5c-check` 的仓库外副本套用 §2.1–2.5（含 `provide { tidebar.bridge_na.Native }` 与 `run_app` needs）→ `blood check` `ok: check`；随后 `ovnfs rm s5c-check` 已清理。副本仅用于校验补丁编译，未提交、未推送。
- 未启动 `tidebar.exe`、未跑 GUI verify（非 Hub）；`verify-panels.py` 预期零回归（第 1 页 W/H、磁贴/滑条/动作行坐标与 id 全未动，剪贴板磁贴仍为 `x 206..380, y 134..206`，中心 `(293,155)`；新增 `更多 ›` 药丸只增加少量亮像素）。
