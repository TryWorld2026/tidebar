# CONTRACT-S4-PILL — S4 中央液态胶囊（PRD C-01）接线契约

交付文件：`src/panel_pill.blood`（新建，namespace `tidebar.panel_pill`，25 条单测内置在同文件）
基线：`main` @ `7886c88`（下文行号均指该基线；锚点文字更稳）
验证：`blood check` ok；`blood test -k panel_pill` 25/25；全量 `blood test` 507/507（482 + 25 新增）；
本契约第 2 节与菜单补丁已在**仓库外隔离副本**（`chat-scratch/.../s4-check`）按行号全部应用后重跑 `blood check` → ok，可直接粘贴。

> 本文件是给 integrator 的**可直接粘贴**接线说明。S4 未改动任何共享文件；下面每段代码都给出
> 插入位置与锚点。所有片段只用到 `main` 已 `provide` 的服务（`tidebar.bridge.Win`、
> `std.mem.Arena`、`tidebar.bridge_media.Native`、`tidebar.bridge_clip.Native`），**无需新增
> `provide` / 无新 extern service**。

---

## 0. TL;DR 改动清单（`src/main.blood` 共 7 处 + 可选菜单 3 文件）

| # | 位置（main.blood 基线行） | 做什么 |
|---|---|---|
| 1 | ~1344 `let sh_hist = ...` 之后 | 声明 `pill_st` 等状态变量 |
| 2 | 1375–1380 定时器 tick 块 | 计时器/番茄钟完成 → `pill_push` Timer；DND 联动；媒体/轮询事件源；`pill_tick` |
| 3 | 1500–1512 事件循环帧计算 | 计算 pill 帧 `pill_ev_pl`，`eff_ox/eff_py` 纳入 pill 帧（否则 pill 可见时 bar 命中偏移） |
| 4 | 1513 `if ev.kind == 1 {` 首分支 + 2137 行面板事件块加守卫 | 点击 → `hit` → `click_action` → 执行 ACT_*；并把同一事件挡在 panel 事件块之外 |
| 5 | 1685 `ev.kind == 3` / 1758 `ev.kind == 4` 开头 | 悬停进入/离开 → `pill_set_hover` |
| 6 | 3050–3072 帧与窗口、3108 之后 surface、3310 之后 draw | pill 帧（窗口向上扩 `cur_h + 12`）、`surface 13`、`draw_state` |
| 7 | 2126 之后 + 2940–2946 + 菜单 3 文件 | 菜单 `cmd = 313`「中央胶囊」开关 + 勾选状态 |

**资源编号（已按分配使用）**：`surface 13` = Pill；菜单 `cmd = 313`；`panel_id` 不新增（点击胶囊打开 Home 复用 `panel_id = 8`）。

---

## 1. 模块 API 速查（`tidebar.panel_pill.*`）

几何 / 视图模型（纯函数，无 FFI）：

| 签名 | 说明 |
|---|---|
| `BASE_W: f32 = 196.0, BASE_H: f32 = 48.0, CARD_W: f32 = 380.0, RADIUS_MAX: f32 = 22.0` | 胶囊基尺寸 / 卡片宽 / 最大圆角 |
| `CARD_H_IDLE=96, CARD_H_MUSIC=150, CARD_H_VOLUME=110, CARD_H_TIMER=130, CARD_H_CLIPBOARD=128, CARD_H_CODE=132, CARD_H_NOTIFICATION=122` | 各 kind 卡片高度 |
| `card_h(kind: i32) -> f32` / `card_size(kind: i32) -> (f32, f32)` | 卡片尺寸 |
| `target_size(p: Pill, base_w, base_h, card_w) -> (f32, f32)` | 按 `pill_expand` 线性插值到 `card_h(current_kind)`（两端精确、单调） |
| `target_size_h(p: Pill, base_w, base_h, card_w, ch_in) -> (f32, f32)` | 同上，自定卡片高度（配合 `latched_card_h`） |
| `latched_card_h(p: Pill, last_kind: i32) -> f32` | 收起阶段（cur=IDLE 且 expand>0 且未 hover）沿用上次 kind 的卡片高度，避免 dismiss 瞬间高度跳变；**推荐宿主用这个** |
| `current_radius(_cur_w, cur_h) -> f32` | `min(cur_h * 0.5, 22)`；传给 `set_surface` 的 `r` |
| `is_capsule(w, h) -> bool` | `w < 240 && h < 64`（与 `draw` 内的胶囊/卡片切换完全一致） |
| `should_show(p: Pill) -> bool` | `pill_expanded(p) \|\| pill_expand(p) > 0`：事件中 / hover / 正在收起 |
| `progress_ratio(p: Pill) -> f32` | `remaining_ms / show_ms`（ring、进度条、底部剩余线共用） |
| `placement(pos, padx, pady, pill_h, bar_w, anchor_x_bar, cur_w, cur_h) -> Placement` | 浮动 pill 帧：`{x,y,w,h, extra_h, win_w, ox, pill_y}`，镜像 `layout.prev_frame`：底栏 `pos=0` 向上扩窗，顶栏 `pos=1` 挂在 bar 下方 |
| `surface_rect(...) -> Rect` | `placement` 的 `{x,y,w,h}` 快捷版（事件循环用，避免两次取字段） |

绘制入口（`needs { tidebar.bridge.Win, std.mem.Arena }`）：

```blood
pub fn draw(x: f32, y: f32, w: f32, h: f32, p: tidebar.palette.Palette, pill: tidebar.pill.Pill,
            mins: i32, accent_override: u32)
pub fn draw_state(x: f32, y: f32, w: f32, h: f32, p: tidebar.palette.Palette, pill: tidebar.pill.Pill,
                  mins: i32, accent_override: u32, media_playing: bool)
```

- `(x, y)` 为 surface 13 左上角窗口 DIP；`(w, h)` 为当前动画尺寸（来自 `target_size_h`）。
- `mins` = 距零点分钟（Idle 时钟用）；`accent_override` = 0 用 `p.accent`，非 0 用该 ARGB（如按应用着色通知）。
- `draw(...)` = `draw_state(..., true)`（Music 卡显示暂停图标）；接入真实 GSMTC 时用 `draw_state(..., tidebar.media.is_playing(st))`。
- 胶囊态（`w<240 && h<64`）与卡片态是两套布局，动画中按当前 `(w,h)` 居中裁剪，所有形状/文字中心都被 clamp 在 surface 内（D2D 按中心找面 + body 圆角 clip）。

交互（纯函数）：

```blood
pub fn hit(x: f32, y: f32, w: f32, h: f32, p: tidebar.pill.Pill) -> i32   // x,y 为相对 surface 13 左上角
pub fn click_action(id: i32, mut p: tidebar.pill.Pill) -> i32
```

元素 id（`hit` 返回）：

| id | 常量 | 位置 |
|---|---|---|
| -1 | `ID_NONE` | 胶囊/卡片外 |
| 1 | `ID_OPEN_HOME` | 胶囊任意位置、卡片空白、Idle 详情整卡 |
| 10 | `ID_COPY` | 剪贴板/验证码卡的主按钮 + 预览区/大数字区（点预览或数字也可复制） |
| 300 / 301 / 302 | `ID_MUSIC_PREV / ID_MUSIC_TOGGLE / ID_MUSIC_NEXT` | Music 卡 上一首 / 播放暂停 / 下一首 |
| 310 | `ID_TIMER_PLUS5` | Timer 卡「+5 分」 |
| 320 | `ID_DISMISS` | 所有事件卡右上 `×` |
| 321 | `ID_TIMER_SKIP` | Timer 卡「跳过」（与 × 同语义） |

指令码（`click_action` 返回，**与元素 id 独立编号空间**）：

| 码 | 常量 | 宿主动作 |
|---|---|---|
| 0 | `ACT_NONE` | 无 |
| 1 | `ACT_OPEN_HOME` | 打开 Home 面板（`panel_id = 8`, 600×560） |
| 2 | `ACT_COPY_TEXT` | 取 `tidebar.pill.pill_text(pill)` 写剪贴板（模块不改事件文本） |
| 3 | `ACT_MEDIA_TOGGLE` | `bridge_media.Native.control(CMD_TOGGLE = 2)` |
| 4 | `ACT_MEDIA_PREV` | `control(CMD_PREV = 4)` |
| 5 | `ACT_MEDIA_NEXT` | `control(CMD_NEXT = 3)` |
| 6 | `ACT_DISMISS` | 模块**已本地调用 `pill_dismiss`**（当前项已切到下一个最高优先事件或 Idle）；宿主只需 `repaint = true` |
| 7 | `ACT_TIMER_PLUS5` | 宿主给计时器 +5 分钟，然后自行 `pill_dismiss`（见 2.3 片段） |

文本 / 格式辅助（可复用）：`fmt_mmss(ms)`（`"05:00"` / `"1:00:00"`）、`clock_label(mins)`、`pending_text(n)`（`"+N"`，上限 `+99`）、`parse_percent(s)`、`spaced_code(s)`、`two_lines(s,w,size)`、`fit_text(s,w,size)`、`char_count(s)`、`auto_hide_text(p)`、`with_alpha`。

视觉规格（Smooth token）：胶囊 196×48（圆角 22），卡片 380×ch（圆角 22）；卡内圆角 14–18/track 胶囊 10×5；`card_bg`（暗 6.5% 白 / 浅 46% 白）、`track_bg`（暗 12% / 浅 8% 黑）、`line_bg`（9% / 8%）；所有图标为矢量条/圆/弧（无 emoji）。卡片右上统一 `×` 关闭芯片，`+N` 队列角标在其左侧；底部 3 DIP 剩余时间进度线；Music/Timer/Code/Clipboard/Volume/Notification/Idle 各有专属卡片布局（Music 150、Timer 130、Code 132 等，见 `card_h`）。

---

## 2. `src/main.blood` 接线（按顺序粘贴）

### 2.1 新增状态变量

在 `run_app` 状态区、`let sh_hist: tidebar.screenshot.History = tidebar.screenshot.history_new()`（约 1344 行）之后插入：

```blood
    // C-01 central liquid capsule (surface 13). `pill_last_kind` remembers the last event kind
    // so the collapse after a dismiss shrinks from its own card height (latched_card_h).
    let pill_st = tidebar.pill.pill_new()
    let pill_last_kind: i32 = 0
    let pill_hover_on = false
    let pill_enabled = true
    let pill_dnd_prev = false
    let pill_md_ms: i32 = 0
    let pill_md_seeded = false
    let pill_md_title = ""
    let pill_clip_on = false      // optional clipboard-history source (off by default, avoids noise)
    let pill_menu_on: i32 = -1    // menu checkmark cache for cmd 313
```

### 2.2 驱动 pill：tick + 最小事件源 + DND

把 1375–1380 行这段：

```blood
        // C-03: advance timers/pomodoro; a finish signal repaints the timer panel.
        tidebar.timer.tick(mut tm, mono_ms)
        tidebar.timer.pomo_tick(mut pm, mono_ms)
        if tidebar.timer.consume_signal(mut tm) != 0 || tidebar.timer.pomo_consume_signal(mut pm) != 0 {
            repaint = true
        }
```

替换为：

```blood
        // C-03: advance timers/pomodoro; a finish signal repaints the timer panel.
        tidebar.timer.tick(mut tm, mono_ms)
        tidebar.timer.pomo_tick(mut pm, mono_ms)
        let tm_sig = tidebar.timer.consume_signal(mut tm)
        let pm_sig = tidebar.timer.pomo_consume_signal(mut pm)
        if tm_sig != 0 || pm_sig != 0 {
            repaint = true
            // C-01: timer / pomodoro finished -> high-priority Timer card ("00:00" + caption).
            if tm_sig != 0 {
                let tl = tidebar.timer.timer_finished_text(tm.label)
                let _ = tidebar.pill.pill_push(mut pill_st, tidebar.pill.event_new(tidebar.pill.KIND_TIMER, "00:00", tl, 6000))
            }
            if pm_sig != 0 {
                let pl = tidebar.timer.pomo_finished_text(pm.last_done_phase)
                let _ = tidebar.pill.pill_push(mut pill_st, tidebar.pill.event_new(tidebar.pill.KIND_TIMER, "00:00", pl, 6000))
            }
        }

        // C-01: drive the central capsule. DND follows the pomodoro focus phase: while a
        // pomodoro runs, ordinary notifications are dropped at admission (Code/Timer pass).
        let pill_dnd = pm.running
        if pill_dnd != pill_dnd_prev {
            pill_dnd_prev = pill_dnd
            tidebar.pill.pill_set_dnd(mut pill_st, pill_dnd)
        }
        // A panel opening (any route) releases the pill's hover pause.
        if (panel_id != 0 || prev_on || ov_on) && pill_hover_on {
            pill_hover_on = false
            tidebar.pill.pill_set_hover(mut pill_st, false)
        }
        // Media source: the first poll only seeds the baseline; afterwards a changed GSMTC
        // title while a session is active (playing / paused) becomes a Music event.
        pill_md_ms += dt_ms
        if pill_md_ms >= 800 {
            pill_md_ms = 0
            let _ = tidebar.bridge_media.Native.poll()
            let mst = tidebar.bridge_media.Native.status()
            let mactive = tidebar.media.is_playing(mst) || mst == tidebar.media.STATUS_PAUSED
            let mtb = std.bytes.Bytes.zeroed(512)
            let mtn = if mactive { tidebar.bridge_media.Native.title(mut mtb) } else { 0 }
            let mtt = if mtn > 0 { std.text.from_utf8_lossy(mtb.view_range(0, clamp_len(mtn, 512))) } else { "" }
            let mtt_in = std.text.trim(mtt)
            if !pill_md_seeded {
                pill_md_seeded = true
                pill_md_title = mtt_in.clone()
            } else if std.text.len(mtt_in) == 0 {
                pill_md_title = ""
            } else if mtt_in != pill_md_title {
                pill_md_title = mtt_in.clone()
                let mab = std.bytes.Bytes.zeroed(512)
                let man = tidebar.bridge_media.Native.artist(mut mab)
                let mat = if man > 0 { std.text.from_utf8_lossy(mab.view_range(0, clamp_len(man, 512))) } else { "" }
                let _ = tidebar.pill.pill_push(mut pill_st, tidebar.pill.event_new(tidebar.pill.KIND_MUSIC, mtt_in, mat, 4000))
                repaint = true
            }
        }
        // Advance the pill: auto-hide countdown, priority queue rotation, expand/collapse.
        let pill_bits = tidebar.pill.pill_tick(mut pill_st, dt_ms)
        if pill_bits != 0 { repaint = true }
```

可选事件源（剪贴板新增文本，默认关；在 1404–1423 现有剪贴板 watcher 的 `if ttn > 0 { ... }` 块内、`let _ = tidebar.clipboard.add_text(...)` 之后追加一行）：

```blood
                        if pill_clip_on {
                            let push_r = tidebar.pill.pill_push(mut pill_st, tidebar.pill.event_new(tidebar.pill.KIND_CLIPBOARD, ttxt.clone(), ssrc.clone(), 2600))
                            if push_r != tidebar.pill.PUSH_IGNORED && push_r != tidebar.pill.PUSH_DROPPED { repaint = true }
                        }
```

未来通知 hook（示例，DND 开启时 `pill_push` 自动丢弃 Notification）：

```blood
        // let _ = tidebar.pill.pill_push(mut pill_st, tidebar.pill.event_new(tidebar.pill.KIND_NOTIFICATION, title, body, 4200))
```

音量事件（宿主音量 OSD 接入处）示例：

```blood
        // let _ = tidebar.pill.pill_push(mut pill_st, tidebar.pill.event_new(tidebar.pill.KIND_VOLUME, "${pct}%", "音量", 1800))
```

> 说明：`pill_tick` 的 `dt_ms` 与主循环一致；`pill_tick` 返回 `CHG_CONTENT | CHG_COLLAPSE | CHG_GEOM` 位掩码，非 0 即需重绘。

### 2.3 事件循环：pill 帧 + hover + click

在 `while tidebar.bridge.Win.poll_event(mut ev) != 0 {`（1497 行）内，`let f_ev = ...`（1500–1501 行）之后、`let eff_ox = ...`（1502 行）之前插入：

```blood
            // C-01: pill frame for this event. Mirrors the render frame so the bar-local lx/ly
            // and the pill hit rect stay aligned while the window is grown upward.
            let pill_ev_on = pill_enabled && panel_id == 0 && !fo_ev.active && !f_ev.active && !ov_on
                && !(prev_on && prev_count > 0) && tidebar.panel_pill.should_show(pill_st)
            let pill_ev_pl = if pill_ev_on {
                let k_now = tidebar.pill.pill_current(pill_st)
                let lk = if k_now != tidebar.pill.KIND_IDLE { k_now } else { pill_last_kind }
                let ch_now = tidebar.panel_pill.latched_card_h(pill_st, lk)
                let (pw_e, ph_e) = tidebar.panel_pill.target_size_h(pill_st, tidebar.panel_pill.BASE_W, tidebar.panel_pill.BASE_H, tidebar.panel_pill.CARD_W, ch_now)
                tidebar.panel_pill.placement(pos_flag, padx, pady, sp.pill_h, arr.bar_w, arr.bar_w * 0.5, pw_e, ph_e)
            } else {
                tidebar.panel_pill.placement(pos_flag, padx, pady, sp.pill_h, arr.bar_w, arr.bar_w * 0.5, 0.0, 0.0)
            }
            let pill_in = pill_ev_on && ev.x >= pill_ev_pl.x && ev.x <= pill_ev_pl.x + pill_ev_pl.w
                && ev.y >= pill_ev_pl.y && ev.y <= pill_ev_pl.y + pill_ev_pl.h
```

并把紧随其后的两行：

```blood
            let eff_ox = if fo_ev.active { fo_ev.ox } else { f_ev.ox }
            let eff_py = if fo_ev.active { fo_ev.pill_y } else { f_ev.pill_y }
```

改为：

```blood
            let eff_ox = if fo_ev.active { fo_ev.ox } else if pill_ev_on { pill_ev_pl.ox } else { f_ev.ox }
            let eff_py = if fo_ev.active { fo_ev.pill_y } else if pill_ev_on { pill_ev_pl.pill_y } else { f_ev.pill_y }
```

**点击**：`if ev.kind == 1 {`（1513 行）的首个分支 `if fo_ev.active && oh >= 0 {`（1514 行）前插入 pill 分支：

```blood
                if pill_ev_on && pill_in {
                    // C-01: capsule / card click -> element id -> local dismiss + host action.
                    let pid = tidebar.panel_pill.hit(ev.x - pill_ev_pl.x, ev.y - pill_ev_pl.y, pill_ev_pl.w, pill_ev_pl.h, pill_st)
                    let pact = tidebar.panel_pill.click_action(pid, mut pill_st)
                    if pact == tidebar.panel_pill.ACT_OPEN_HOME {
                        panel_id = 8
                        panel_w = tidebar.panel_home.W
                        panel_h = tidebar.panel_home.H
                        prev_on = false
                        ov_on = false
                        pill_hover_on = false
                        tidebar.pill.pill_set_hover(mut pill_st, false)
                        tidebar.bridge.Win.set_key_mode(0)
                    } else if pact == tidebar.panel_pill.ACT_COPY_TEXT {
                        let ptxt = tidebar.pill.pill_text(pill_st)
                        if std.text.len(std.text.trim(ptxt)) > 0 {
                            let praw = std.bytes.of_str(ptxt.clone())
                            let _ = tidebar.bridge_clip.Native.write_text(praw.view_of())
                        }
                    } else if pact == tidebar.panel_pill.ACT_MEDIA_TOGGLE {
                        let _ = tidebar.bridge_media.Native.control(tidebar.panel_home.CMD_TOGGLE)
                    } else if pact == tidebar.panel_pill.ACT_MEDIA_PREV {
                        let _ = tidebar.bridge_media.Native.control(tidebar.panel_home.CMD_PREV)
                    } else if pact == tidebar.panel_pill.ACT_MEDIA_NEXT {
                        let _ = tidebar.bridge_media.Native.control(tidebar.panel_home.CMD_NEXT)
                    } else if pact == tidebar.panel_pill.ACT_TIMER_PLUS5 {
                        if pm.phase_done {
                            tidebar.timer.pomo_skip(mut pm, mono_ms)
                        } else {
                            tidebar.timer.add_minutes(mut tm, 5, mono_ms)
                        }
                        let _ = tidebar.pill.pill_dismiss(mut pill_st)
                    }
                    // Swallow the press so no bar state machine engages; the release event is inert.
                    pressed = tidebar.layout.HIT_NONE
                    drag_on = false
                    drag_active = false
                    body_on = false
                    body_active = false
                    prev_press = -1
                    repaint = true
                } else if fo_ev.active && oh >= 0 {
```

（`ACT_DISMISS` / `ACT_NONE` 无需分支：dismiss 已在 `click_action` 内完成，`repaint = true` 即可。）

**同一事件的防重复处理（必须）**：`ACT_OPEN_HOME` 在 1513 行的 bar 事件块里就设置了 `panel_id = 8`，而同一轮 `poll_event` 的 body 稍后还有面板事件块 `if panel_id != 0 {`（2137 行）会再次处理这个 `ev.kind == 1`（Home 面板的矩形覆盖 pill 区域，会被误当成 Home 内的点击）。把 2137 行的：

```blood
            if panel_id != 0 {
```

改为：

```blood
            if panel_id != 0 && !(pill_ev_on && pill_in && ev.kind == 1) {
```

（`pill_ev_on / pill_in / ev` 在同一 `while poll_event` 作用域内仍然可见。）

**悬停**：
- `} else if ev.kind == 3 {`（1685 行）之后第一行插入：

```blood
                // C-01: hovering the pill pauses its countdown / expands the idle detail.
                if pill_ev_on || pill_hover_on {
                    if pill_in != pill_hover_on {
                        pill_hover_on = pill_in
                        tidebar.pill.pill_set_hover(mut pill_st, pill_in)
                        repaint = true
                    }
                }
```

- `} else if ev.kind == 4 {`（1758 行）之后第一行插入：

```blood
                if pill_hover_on {
                    pill_hover_on = false
                    tidebar.pill.pill_set_hover(mut pill_st, false)
                }
```

### 2.4 渲染帧：pill 帧、`f_draw` 覆盖、surface 13、draw

**(a)** 在 `// ---- window + surfaces ----`（约 3050 行）之前插入（此时 `pan_vis/panel_id/prev_on/ov_on` 已定，`animating` 已在 2966 行声明）：

```blood
        // C-01: floating capsule frame. It yields the extra window space to panels, the hover
        // preview and the overflow popup (only shown while panel_id == 0 and none is active).
        let pill_vis_on = pill_enabled && panel_id == 0 && pan_vis == 0 && !prev_on && !ov_on && tidebar.panel_pill.should_show(pill_st)
        let pill_kind_now = tidebar.pill.pill_current(pill_st)
        if pill_kind_now != tidebar.pill.KIND_IDLE { pill_last_kind = pill_kind_now }
        let pill_cur_ch = tidebar.panel_pill.latched_card_h(pill_st, pill_last_kind)
        let (pill_cur_w, pill_cur_h) = tidebar.panel_pill.target_size_h(pill_st, tidebar.panel_pill.BASE_W, tidebar.panel_pill.BASE_H, tidebar.panel_pill.CARD_W, pill_cur_ch)
        let pill_pl = tidebar.panel_pill.placement(pos_flag, padx, pady, sp.pill_h, arr.bar_w, arr.bar_w * 0.5, pill_cur_w, pill_cur_h)
        if pill_vis_on {
            // Keep repainting while visible (ring / progress drain); 16 ms cadence only then.
            repaint = true
            let pe = tidebar.pill.pill_expand(pill_st)
            if pe > 0.0 && pe < 1.0 { animating = true }
        }
```

**(b)** 在 3063–3071 行的 `f_draw` 选择链里，`} else if pfa.active {` 分支之后、`} else { f }` 之前加入 pill 分支：

```blood
        } else if pill_vis_on {
            tidebar.layout.PrevFrame { active: false, extra_h: pill_pl.extra_h, win_w: pill_pl.win_w, ox: pill_pl.ox, pill_y: pill_pl.pill_y,
                grid_x: 0.0, grid_y: 0.0, grid_w: 0.0, grid_h: 0.0 }
```

这样 `win_h = sp.pill_h + pady*2 + f_draw.extra_h`（3073 行）自动把窗口向上扩 `cur_h + 12`（底栏 `pos=0`），`set_window`/bar 岛屿坐标 `f_draw.ox / f_draw.pill_y` 全部沿用既有逻辑，bar 在屏幕上位置不变。顶栏（`pos=1`）由 `placement` 自动改为挂在 bar 下方。

**(c)** 在 surface 11 的 `set_surface_bounds(11, ...)` 块（3106–3109 行的 `}`）之后、`let si: i32 = 0`（3110 行）之前插入：

```blood
        // C-01: surface 13 = the floating liquid capsule / card (radius follows the height).
        if pill_vis_on {
            tidebar.bridge.Win.set_surface(13, pill_pl.x, pill_pl.y, pill_pl.w, pill_pl.h,
                tidebar.panel_pill.current_radius(pill_pl.w, pill_pl.h), 1)
        } else {
            tidebar.bridge.Win.set_surface(13, 0.0, 0.0, 0.0, 0.0, 22.0, 0)
        }
```

**(d)** 在 `if repaint || dirty_flag != 0 {` 绘制块内、`if pf_vis.active { ... }` 结束（约 3310 行 `}`）之后、`tidebar.bridge.Win.draw_end()` 之前插入：

```blood
            // C-01: paint the pill on surface 13 (only while it is on screen).
            if pill_vis_on {
                let pill_playing = tidebar.media.is_playing(tidebar.bridge_media.Native.status())
                tidebar.panel_pill.draw_state(pill_pl.x, pill_pl.y, pill_pl.w, pill_pl.h, p, pill_st, mins, 0,
                    pill_playing)
            }
```

> `accent_override = 0` 使用 `p.accent`。如需按应用/事件着色，可在这里按 `pill_kind_now` 选色（如通知用 `0xFF000000 | (tidebar.notify.app_color(app) & 0xFFFFFF)`）。

### 2.5 菜单开关（`cmd = 313`「中央液态胶囊」勾选，顶级菜单，不进「面板与工具」）

**(a) `src/main.blood`**：在 `cmd == 291` 分支结束（2126 行 `}`）之后、`} else if cmd == 160 {` 之前插入：

```blood
                    } else if cmd == 313 {
                        pill_enabled = !pill_enabled
                        pill_hover_on = false
                        tidebar.pill.pill_set_hover(mut pill_st, false)
                        repaint = true
```

**(b) `src/main.blood` 2940–2946 行**：菜单勾选同步（`pill_enabled` 变化时重推 `set_menu_state`）。

```blood
        let mk: i64 = tidebar.settings.menu_key(...)
        let pill_on_i: i32 = if pill_enabled { 1 } else { 0 }
        if mk != menu_key || spct != menu_spct || pal_dirty == 1 || pill_on_i != pill_menu_on {
            menu_key = mk
            menu_spct = spct
            pal_dirty = 0
            pill_menu_on = pill_on_i
            tidebar.bridge.Win.set_menu_state(preset_id, dark_ov, material, tier, pos_flag, auto_hide, if show_clock { 1 } else { 0 }, if use_24h { 1 } else { 0 }, if show_apps { 1 } else { 0 }, if show_desk { 1 } else { 0 }, radius_dip, gap_dip, motion_mode, speed_mode, accent_mode, accent_hex, pal0, pal1, pal2, pal3, pal4, spct, if show_sys { 1 } else { 0 }, pill_on_i)
        }
```

（注意把原 `set_menu_state(...)` 调用末尾补上 `, pill_on_i`。）

**(c) `src/bridge.blood` 第 68 行**：签名末尾加一个参数：

```blood
    fn set_menu_state(preset: i32, dark: i32, material: i32, tier: i32, pos: i32, autohide: i32, show_clock: i32, h24: i32, show_apps: i32, show_desk: i32, radius: i32, gap: i32, motion: i32, speed: i32, accent: i32, accent_hex: i32, pal0: i32, pal1: i32, pal2: i32, pal3: i32, pal4: i32, strength_pct: i32, show_sys: i32, show_pill: i32) = "tb_set_menu_state";
```

**(d) `win/comp_host.cpp`**：

1. 244 行：`int g_menu_state[23] = {0, 0, 0, 1, 0, 0, 1, 1, 1, 1, 0, 0, 0, 1, 0, 0x6366F1, 0, 0, 0, 0, 0, 64, 1};`
   → `int g_menu_state[24] = {0, 0, 0, 1, 0, 0, 1, 1, 1, 1, 0, 0, 0, 1, 0, 0x6366F1, 0, 0, 0, 0, 0, 64, 1, 1};`
2. `tb_set_menu_state`（2011–2040 行）：签名末尾加 `int32_t show_pill`，函数体末加 `g_menu_state[23] = show_pill;`。
3. `tb_menu`（2136 行 `面板与工具` 子菜单之后）插入顶级勾选项：

```cpp
        AppendMenuW(m, MF_STRING | (g_menu_state[23] ? MF_CHECKED : MF_UNCHECKED), 313, L"中央液态胶囊");
```

> 必须是**顶级**菜单项（放在 `面板与工具` 子菜单之后即可，与 Hub 的「安全与任务栏」子菜单互不影响）；
> 不要加进 `面板与工具` 里——`tools/verify-panels.py` 硬编码断言该子菜单恰好 11 项。

> 持久化（可选，后续接入 S7 settings）：把 `pill_enabled` 写入 `settings.blood` 的字段并在 `persist(...)` 保存；本契约先保持内存默认 `true`。

---

## 3. 渲染/交互行为速览（便于验收）

| 状态 | 胶囊态（196×48，收起） | 卡片态（380×ch，展开） |
|---|---|---|
| Idle（hover 空闲胶囊） | 圆点 + `HH:MM` + 「轻点查看」 | 96 高：时钟图标 + 28pt 时钟 + 「点击打开 Home」+「今日概览」 |
| Music | 音符座 + 标题 + 副行 + 三柱均衡器（或 `+N` 徽标） | 150 高：封面占位（accent 洗 + 光晕 + 矢量音符）+ 16pt 标题 + 12pt 副行 + 剩余条 + ⏮/⏸/⏭ + `X.Xs 后收起` |
| Timer | 进度环（剩余/总时长）+ 倒计时 + 副行 | 130 高：30 半径环（进度弧 + 端点圆钮）+ 28pt 倒计时 + `+5 分` / `跳过` 芯片 |
| Volume | 喇叭座 + `NN%` + 迷你填充条 | 110 高：喇叭座 + 32pt `NN%` + 10 高胶囊填充条（带旋钮） |
| Clipboard | 剪贴板座 + 文本 + 副行 | 128 高：2 行预览 + `N 字` + accent「复制」主按钮 |
| Code | 锁座 + 验证码 + 「点击查看」 | 132 高：32pt Bold accent 间距码（`4 8 2 9 1 3`）+ hint + accent「复制验证码」主按钮 |
| Notification | 铃铛座 + 标题 + 副行 + accent 圆点 | 122 高：40 铃铛圆标 + 14.5pt 标题 + 2 行正文 + 右上 `×` |
| 通用 | `+N` 队列徽标（`pill_pending > 0`） | 右上 `×` 关闭、`×` 左侧 `+N` 徽标、底部 2 秒级剩余进度线 |

- 点击胶囊/卡片空白 → `ACT_OPEN_HOME`；点击 `×` /「跳过」→ 本地 `pill_dismiss`（按优先级轮播队列，见 `pill.blood`）→ `ACT_DISMISS`。
- 悬停：`pill_set_hover(true)` 暂停倒计时（`pill_tick` 内冻结 `left_ms` 与 `expand_t` 在 1）；离开恢复；空闲收起阶段悬停会展开 Idle 详情卡。
- 排队：多事件按 `Code > Timer > Volume > Music > Clipboard > Notification` 轮播（`pill.blood` 负责）；DND 时 Notification 被丢弃，Code/Timer 等不受影响。
- 自动收起：`show_ms` 到了后 `cur = idle`，`expand_t` 在 `EXPAND_MS = 180 ms` 内回 0，`should_show` 转 false → surface 13 隐藏、窗口回缩。

---

## 4. 可选：常显极简胶囊（PRD「平时极简状态」+ 空闲悬停展开详情）

上面 2.4(a) 是事件驱动（默认推荐，最稳、最省重绘）。如需「空闲也常驻 196×48 极简胶囊、悬停展开 Idle 详情」：把 2.4(a) 的 `pill_vis_on` 条件改为

```blood
        let pill_vis_on = pill_enabled && panel_id == 0 && pan_vis == 0 && !prev_on && !ov_on && (tidebar.panel_pill.should_show(pill_st) || true)
```

（即去掉 `should_show` 限制；`target_size_h` 在空闲 `expand_t == 0` 时返回 `BASE_W × BASE_H`，`draw_state` 画 Idle 胶囊；悬停命中走 `hit(...)` → `ID_OPEN_HOME`，`ev.kind == 3` 的 `pill_in` 仍会触发 `pill_set_hover` → Idle 详情卡展开。）代价是窗口常驻多出 `BASE_H + 12 = 60 DIP` 高度且空闲也按 16 ms 重绘；如在意，可把 `if pill_vis_on { repaint = true ... }` 里稳态改为 50 ms 节流。默认交付按事件驱动，不在验收路径上强依赖常显。

---

## 5. 注意点 / 边界

1. **事件循环的 `eff_ox/eff_py` 必须纳入 pill 帧**（2.3）：底栏 pill 帧把 bar 在窗口内下移 `cur_h + 12`，不更新会让 pill 可见时整条 bar 的点击/悬停坐标偏移。
1b. **pill 点击必须挡住同一事件的面板块**（2.3 末）：点胶囊打开 Home 时 `panel_id = 8` 会在同一 `poll_event` 迭代里触发 2137 行的 `if panel_id != 0 {`，Home 矩形覆盖 pill 区域，不加 `&& !(pill_ev_on && pill_in && ev.kind == 1)` 守卫会被误当 Home 内点击。
2. `pill_ev_on` 在事件循环用 `panel_id == 0 && !pan_vis` 无法读到（`pan_vis` 在事件之后更新），仅在面板收起动画的 ~180 ms 内可能多算一次 pill 命中；区域在 bar 上方，与面板无关，可接受。如要绝对严格可在 `sm_close` 处同时置 `pill_hover_on = false`。
3. `draw_state(..., media_playing)`：`draw(...)` 默认 `true`；宿主接 `tidebar.media.is_playing(status)` 后播放/暂停图标自动切换。`bridge_media.Native.status()` 是缓存值（本契约每 800 ms `poll()` 一次）。
4. Music 卡的进度条/底部的剩余线 = 胶囊自身 `remaining/show` 倒计时（`Pill` 不携带歌曲进度）；歌曲名/歌手来自 `event_new(KIND_MUSIC, title, artist, show_ms)`。
5. Timer 事件约定：`text` 放大号倒计时（如 `"00:00"` / `"25:00"`，空则回退为胶囊剩余时间 `MM:SS`），`sub` 放说明（`"「煮茶」时间到"` / `"专注结束，休息一下"`）；`+5 分` 的宿主语义见 2.3 片段。
6. Volume 事件约定：`text` 含百分比（如 `"65%"` / `"音量 65%"`），`parse_percent` 解析失败时卡片只显示文本、不画填充。
7. Code 事件约定：`text` 为验证码（最多 8 位参与间距排版；`spaced_code` 仅保留前 8 个标量），`sub` 为说明；点击大数字或「复制验证码」都返回 `ACT_COPY_TEXT`，宿主从 `tidebar.pill.pill_text(pill_st)` 取原文（**未经空格分隔**）。
8. 窗口扩高逻辑完全复用 `f_draw.extra_h`，与 `panel_frame`/`prev_frame`/`ov_frame` 同一套；pill 只在 `panel_id == 0 && pan_vis == 0 && !prev_on && !ov_on` 生效，面板/预览/溢出打开时自动让位并隐藏 surface 13。
9. 弹簧：`pill_tick` 的 `expand_t` 是 180 ms 线性；`draw` 接受任意 `(w,h)`。若后续要换 Spring（`motion.tok_panel` / `tok_retreat`），只需宿主自己弹簧 `cur_w/cur_h` 并继续用 `current_radius` / `is_capsule` 阈值（240×64）即可，本模块无需改动。

---

## 6. 验收

- `blood check` → ok
- `blood test -k panel_pill` → 25/25
- `blood test` → 507/507（482 + 25）
- 实机（Hub/integrator）：
  1. 计时器到点 / 番茄钟阶段完成 → bar 正上方浮出 Timer 卡（`00:00` + 说明 + 环 + `+5 分`/`跳过`），6 s 自动缩回；点 `+5 分` 计时器续 5 分钟并切入队列下一项。
  2. 播放器切歌 → Music 卡（封面占位 + 标题/歌手 + 进度 + ⏮/⏸/⏭），点 ▶/⏸ 调 `bridge_media.control`，点 `×` 关闭。
  3. 推送验证码（临时 `pill_push(KIND_CODE, "482913", "登录 GitHub", 6000)`）→ 大号间距数字 +「复制验证码」，点击后剪贴板写入 `482913`（点预览/大数字也可复制）。
  4. 悬停卡片 → 倒计时暂停不缩回；移开恢复；`×` 或超时 → 液滴缩回胶囊并隐藏。
  5. 顶栏模式（`pos=1`）同样成立：pill 挂在 bar 下方，命中与绘制一致。
  6. 菜单勾选「中央液态胶囊」关闭后不再出现（surface 13 隐藏），再开恢复。
