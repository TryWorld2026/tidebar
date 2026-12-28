# CONTRACT-S7-SETTINGS — F-05 设置中心就地编辑 + 运行时应用映射

基线：`main` @ `7886c88`。交付 commit：`9fca6e3`（分支 `TryWorld2026/s7-settings-edit`，仅含 `src/panel_settings.blood` + `src/settings_map.blood`；已实测 `blood check` ok、`blood test` 503/503、并在临时副本套用本契约 §3 全部补丁后 `blood check` → `ok: check`）。所有行号以 `7886c88` 的 `src/main.blood` 为准；若 Hub 已改动 `main.blood` 导致行号偏移，按给出的**代码锚点**定位（每段都附原文上下文）。

交付文件（S7 独占，已 commit 到子工作树分支）：

- `src/settings_map.blood`（新）— 纯设置元数据 / 值映射 / 菜单命令映射 + 12 条测试
- `src/panel_settings.blood`（重写）— 6 分类交互式面板（`SetState` / `draw_ex` / `hit_ex` / `click_ex`）+ 15 条测试；旧 `hit` / `click` / `draw` 签名保留为兼容包装

不改 `src/settings.blood`。不新增 `panel_id` / `cmd` / surface（仍为 `panel_id = 5`、surface 11、`640 x 440`，`tools/verify-panels.py` 的 settings 行无需改）。

---

## 1. 新 API 速查

### `src/settings_map.blood`（namespace `tidebar.settings_map`）

| 符号 | 说明 |
|---|---|
| 分类 `CAT_LOOK=0, CAT_BAR=1, CAT_MOTION=2, CAT_LANG=3, CAT_START=4, CAT_KEYS=5` | 对应 外观 / Bar 与布局 / 动效 / 语言与区域 / 启动与壁纸 / 快捷键与隐私 |
| item id `IT_PRESET=1 … IT_MIDDLE=20`，`ITEM_COUNT=20` | 20 个真实设置项，全部对应 `main.blood` live 变量 + `settings.json` 字段 |
| `hit_of_item(item, opt)` / `item_of_hit(hit)` / `opt_of_hit(hit)` | 控件命中 id 编解码：`1000 + item*16 + opt`（1000..1335，避开 100..111 与 2000..2015） |
| `items_for_cat(cat) -> Vec<i32>` / `item_cat` / `item_kind` / `item_label` / `item_n_opts` | 元数据 |
| `opt_value(id, idx)` / `opt_label(id, idx)` / `value_index(id, val)` / `value_label(id, cur)` | 档位 ↔ 值 / 标签 |
| `next_value(id, cur)` / `set_option_value(id, idx)` | 点击整控件（bool 翻转 / 枚举循环回绕）/ 直选某档 |
| `strength_float_of(pct)` | `pct / 100.0`（settings.json 存整数百分比，`main` 用 f32） |
| `menu_cmd_of(id, value)` | 该值对应的**现有右键菜单 cmd**（100..264，见下表）；`-1` 表示由宿主直接应用（语言 / 自启 / 中键） |

### `src/panel_settings.blood`（namespace `tidebar.panel_settings`）

- `SetState`（`@derive(Copy)`，字段：`preset, dark_ov, material, strength_pct, accent, radius, gap, tier, pos, autohide, show_clock, use_24h, show_apps, show_desk, show_sys, motion, speed, lang, autostart, middle`）
- `state_default()` — 与 `settings.defaults()` 一致的缺省快照（tier=1, strength_pct=64, clock/24h/apps/desk/sys=true, speed=1）
- `value_of(st, item_id) -> i32` — 取某项当前 live 值（bool 返回 0/1）
- `draw_ex(px, py, p, st: SetState, page: i32, hover_id: i32)`
- `hit_ex(st, x, y, page) -> i32`，返回：
  - `100..105` 左侧分类
  - `1000 + item*16 + opt` 设置控件（bool 行整行可点；分段项点具体档；循环项点 pill）
  - `110` 下一张壁纸 / `111` 打开设置文件夹（`click(id, lang)` 仍负责这两个 native 动作，返回 1 表示已处理）
  - `2000..2015` 语言格子
  - `-1` 无
- `click_ex(id, cur_val) -> i32` — **纯函数**：返回点击后的新值；`-1` 表示非设置值控件（分类 / 壁纸按钮 / 落空）
- 兼容旧签名：`W, H, hit(x,y), click(id,lang), draw(px,py,p,lang,page,autostart)`（旧 `hit` 等价于 `hit_ex(state_default(), x, y, 0)`；**未接线的旧分支只能导航分类，交互值需按下面补丁接线**）

### 页面与布局（`640 x 440`，与旧 W/H 完全一致）

| page | 分类 | 内容 |
|---|---|---|
| 0 | 外观 | 预设(3 段) / 明暗(3 段) / 材质(3 段) / 玻璃强度(5 段 35..92%) / 强调色(循环 6 档) / 圆角(4 段 自动·8·14·20) / 图标间距(3 段 0·4·8) + 底部提示 |
| 1 | Bar 与布局 | 尺寸(4 段) / 位置(2 段) / 自动隐藏(3 段) / 显示时钟·24h·应用岛·桌面按钮·系统信息(5 个开关) |
| 2 | 动效 | 动效手感(2 段 弹跳/平静) / 动效速度(3 段 快/标准/慢) + 图标起跳曲线预览卡 |
| 3 | 语言与区域 | 16 语言 2x8 网格 + 当前语言指示 |
| 4 | 启动与壁纸 | 开机自动启动开关行 + 启动说明卡 + 壁纸轮换卡 + 下一张壁纸 / 打开设置文件夹 |
| 5 | 快捷键与隐私 | 中键点击(3 段 新建/关闭/循环) + 2 列快捷键总览 + 隐私与数据卡 |

---

## 2. 设置项 ↔ live 变量 ↔ 菜单 cmd 对照

| item | id | 分类 | kind | 选项/值 | main live 变量 | 菜单 cmd（`menu_cmd_of`） |
|---|---|---|---|---|---|---|
| 外观预设 | 1 | 0 | SEG 3 | 0 液态玻璃 / 1 平静玻璃 / 2 血液 | `preset_id` | 100 / 101 / 102 |
| 明暗外观 | 2 | 0 | SEG 3 | 0 跟随系统 / 1 深色 / 2 浅色 | `dark_ov`（+`dark`） | 125 / 126 / 127 |
| 窗口材质 | 3 | 0 | SEG 3 | 0 实时模糊 / 1 壁纸采样 / 2 纯色 | `material` | 110 / 111 / 112 |
| 玻璃强度 | 4 | 0 | SEG 5 | 35/48/64/80/92 (%) | `strength`（f32 = pct/100） | 260 / 261 / 262 / 263 / 264 |
| 强调色 | 5 | 0 | CYCLE 6 | 0 壁纸取色 → 1 靛蓝 → 2 跟随 Windows → 5 壁纸主色 → 3 屏幕取色 → 4 自定义 | `accent_mode` / `accent_hex` / `accent` | 230 / 240 / 231 / 250 / 232 / 233 |
| 圆角 | 6 | 0 | SEG 4 | 0 自动 / 8 / 14 / 20 | `radius_dip`（+`sp`） | 170 / 171 / 172 / 173 |
| 图标间距 | 7 | 0 | SEG 3 | 0 紧凑 / 4 标准 / 8 宽松 | `gap_dip`（+`sp`） | 175 / 176 / 177 |
| Dock 尺寸 | 8 | 1 | SEG 4 | 0 紧凑 / 1 标准 / 2 舒展 / 3 大号 | `tier`（+`sp`） | 130 / 131 / 132 / 133 |
| 停靠位置 | 9 | 1 | SEG 2 | 0 底部 / 1 顶部 | `pos_flag` | 140 / 141 |
| 自动隐藏 | 10 | 1 | SEG 3 | 0 从不 / 1 智能 / 2 始终 | `auto_hide`（+`hide_timer_ms=0`） | 121 / 122 / 123 |
| 显示时钟 | 11 | 1 | BOOL | 0/1 | `show_clock`（关时若 `!show_apps` 则 `show_apps=true`） | 150 |
| 24 小时制 | 12 | 1 | BOOL | 0/1 | `use_24h` | 151 |
| 显示应用岛 | 13 | 1 | BOOL | 0/1 | `show_apps`（关时若 `!show_clock` 则 `show_clock=true`） | 152 |
| 显示桌面按钮 | 14 | 1 | BOOL | 0/1 | `show_desk` | 153 |
| 显示系统信息 | 15 | 1 | BOOL | 0/1 | `show_sys` | 154 |
| 动效手感 | 16 | 2 | SEG 2 | 0 弹跳 Springy / 1 平静 Calm | `motion_mode`（+`cur_period/cur_zeta`） | 190 / 191 |
| 动效速度 | 17 | 2 | SEG 3 | 0 快 / 1 标准 / 2 慢 | `speed_mode`（+`cur_period`） | 195 / 196 / 197 |
| 界面语言 | 18 | 3 | LANG 16 | 0..15（`tidebar.i18n`） | `set_lang`（**无 settings.json 字段，见 §4**） | —（格子直接 `set_lang = sid - 2000`） |
| 开机自动启动 | 19 | 4 | BOOL | 0/1 | `set_autostart` + 注册表 `reg_autostart_enable` | —（沿用旧 200 分支代码） |
| 中键点击 | 20 | 5 | SEG 3 | 0 新建实例 / 1 关闭窗口 / 2 循环切换 | `middle_mode` + `set_middle_mode` | —（直接 `set_middle_mode`） |

> 说明：`menu_cmd_of(IT_LANG/AUTOSTART/MIDDLE, …) == -1`，这三项由宿主直接应用（见下面补丁）。菜单 cmd 数字来自 `win/comp_host.cpp` 的 `BuildDockMenu` 与 `main.blood` 现有 `ev.kind == 7` 的 `cmd` 链。

---

## 3. `src/main.blood` 接线补丁（精确可粘贴）

### 3.1 新增悬停状态（约 line 1333，现有 `set_page / set_lang / set_autostart` 旁）

原文：
```blood
    // F-05 settings panel state: active category page, language id, autostart toggle.
    let set_page: i32 = 0
    let set_lang: i32 = 0
    let set_autostart = false
```
改为：
```blood
    // F-05 settings panel state: active category page, language id, autostart toggle, hover id.
    let set_page: i32 = 0
    let set_lang: i32 = 0
    let set_autostart = false
    let set_hover: i32 = -1
```

（可选）在打开设置面板的三个入口把悬停清零：`cmd == 284`（约 line 2027）、quick `qid == 903`（约 line 2235）、Home `act == 450`（约 line 2370），在各自 `panel_h = tidebar.panel_settings.H` 后加一行 `set_hover = -1`。

### 3.2 点击分支替换（约 lines 2500–2522，锚点 `} else if panel_id == 5 {`）

**整段替换**为以下内容（`set_state` 快照 + `hit_ex` + `click_ex` + 逐项应用 live 变量与副作用，最后统一 `persist(...)`）：

```blood
                } else if panel_id == 5 {
                    let sst = tidebar.panel_settings.SetState {
                        preset: preset_id,
                        dark_ov: dark_ov,
                        material: material,
                        strength_pct: (strength * 100.0 + 0.5).to_i32(),
                        accent: accent_mode,
                        radius: radius_dip,
                        gap: gap_dip,
                        tier: tier,
                        pos: pos_flag,
                        autohide: auto_hide,
                        show_clock: show_clock,
                        use_24h: use_24h,
                        show_apps: show_apps,
                        show_desk: show_desk,
                        show_sys: show_sys,
                        motion: motion_mode,
                        speed: speed_mode,
                        lang: set_lang,
                        autostart: set_autostart,
                        middle: middle_mode,
                    }
                    if ev.kind == 3 {
                        let hov = if in_panel { tidebar.panel_settings.hit_ex(sst, ev.x - pf_ev.rect.x, ev.y - pf_ev.rect.y, set_page) } else { -1 }
                        if hov != set_hover {
                            set_hover = hov
                            repaint = true
                        }
                    } else if ev.kind == 4 {
                        if set_hover != -1 {
                            set_hover = -1
                            repaint = true
                        }
                    } else if ev.kind == 1 && in_panel {
                        let sid = tidebar.panel_settings.hit_ex(sst, ev.x - pf_ev.rect.x, ev.y - pf_ev.rect.y, set_page)
                        if sid >= 100 && sid <= 105 {
                            set_page = sid - 100
                            set_hover = -1
                            repaint = true
                        } else if sid == 110 || sid == 111 {
                            // 110 下一张壁纸 / 111 打开设置文件夹（native 动作仍走 panel_settings.click）
                            let c = tidebar.panel_settings.click(sid, set_lang)
                            if c != 0 { repaint = true }
                        } else if sid >= 2000 && sid < 2016 {
                            // 16 种语言格子：与旧 300+i 行为一致（运行时切换，不写入 settings.json）
                            set_lang = sid - 2000
                            repaint = true
                        } else {
                            let item = tidebar.settings_map.item_of_hit(sid)
                            if item > 0 {
                                let cur = tidebar.panel_settings.value_of(sst, item)
                                let nv = tidebar.panel_settings.click_ex(sid, cur)
                                if nv >= 0 && nv != cur {
                                    if item == tidebar.settings_map.IT_PRESET {
                                        preset_id = nv
                                        cur_period = feel_period_of(preset_id, motion_mode, speed_mode, reduced)
                                        cur_zeta = feel_zeta_of(preset_id, motion_mode, reduced)
                                    } else if item == tidebar.settings_map.IT_DARK {
                                        dark_ov = nv
                                        dark = if dark_ov == 1 { true } else if dark_ov == 2 { false } else { tidebar.bridge.Win.system_theme() != 0 }
                                    } else if item == tidebar.settings_map.IT_MATERIAL {
                                        material = nv
                                    } else if item == tidebar.settings_map.IT_STRENGTH {
                                        strength = tidebar.settings_map.strength_float_of(nv)
                                    } else if item == tidebar.settings_map.IT_ACCENT {
                                        if nv == 1 {
                                            accent_mode = 1
                                            accent_hex = 0x6366F1
                                            accent = accent_for(accent_mode, accent_hex)
                                        } else if nv == 3 {
                                            let picked = tidebar.bridge.Win.pick_screen_color()
                                            if picked >= 0 {
                                                accent_mode = 3
                                                accent_hex = picked
                                                accent = accent_for(accent_mode, accent_hex)
                                            }
                                        } else if nv == 4 {
                                            let cur_hex = if accent_mode == 4 { accent_hex } else { 0x6366F1 }
                                            let got = tidebar.bridge.Win.prompt_hex_color(cur_hex)
                                            if got >= 0 {
                                                accent_mode = 4
                                                accent_hex = got
                                                accent = accent_for(accent_mode, accent_hex)
                                            }
                                        } else if nv == 5 {
                                            if pal0 != 0 {
                                                accent_mode = 5
                                                accent_hex = pal0
                                                accent = accent_for(accent_mode, accent_hex)
                                            }
                                        } else {
                                            accent_mode = nv
                                            accent = accent_for(accent_mode, accent_hex)
                                        }
                                    } else if item == tidebar.settings_map.IT_RADIUS {
                                        radius_dip = nv
                                        sp = styled_for(tier, radius_dip, gap_dip)
                                    } else if item == tidebar.settings_map.IT_GAP {
                                        gap_dip = nv
                                        sp = styled_for(tier, radius_dip, gap_dip)
                                    } else if item == tidebar.settings_map.IT_TIER {
                                        tier = nv
                                        sp = styled_for(tier, radius_dip, gap_dip)
                                    } else if item == tidebar.settings_map.IT_POS {
                                        pos_flag = nv
                                    } else if item == tidebar.settings_map.IT_AUTOHIDE {
                                        auto_hide = nv
                                        hide_timer_ms = 0
                                    } else if item == tidebar.settings_map.IT_SHOW_CLOCK {
                                        show_clock = nv != 0
                                        if !show_clock && !show_apps { show_apps = true }
                                    } else if item == tidebar.settings_map.IT_USE_24H {
                                        use_24h = nv != 0
                                    } else if item == tidebar.settings_map.IT_SHOW_APPS {
                                        show_apps = nv != 0
                                        if !show_apps && !show_clock { show_clock = true }
                                    } else if item == tidebar.settings_map.IT_SHOW_DESK {
                                        show_desk = nv != 0
                                    } else if item == tidebar.settings_map.IT_SHOW_SYS {
                                        show_sys = nv != 0
                                    } else if item == tidebar.settings_map.IT_MOTION {
                                        motion_mode = nv
                                        cur_period = feel_period_of(preset_id, motion_mode, speed_mode, reduced)
                                        cur_zeta = feel_zeta_of(preset_id, motion_mode, reduced)
                                        if reduced {
                                            bounce_on = false
                                            bounce_idx = -1
                                        }
                                    } else if item == tidebar.settings_map.IT_SPEED {
                                        speed_mode = nv
                                        cur_period = feel_period_of(preset_id, motion_mode, speed_mode, reduced)
                                    } else if item == tidebar.settings_map.IT_AUTOSTART {
                                        set_autostart = nv != 0
                                        let eb = std.bytes.Bytes.zeroed(1024)
                                        let en = tidebar.bridge.Win.exe_path(mut eb)
                                        if en > 0 {
                                            let cs = std.ffi.CStr.from_str(std.text.from_utf8_lossy(eb.view_range(0, en.to_u64()))) catch { std.Malformed {} => c"" }
                                            let _ = tidebar.bridge_surv.Native.reg_autostart_enable(cs.as_ptr(), cs.len(), if set_autostart { 1 } else { 0 })
                                        }
                                    } else if item == tidebar.settings_map.IT_MIDDLE {
                                        middle_mode = nv
                                        tidebar.bridge.Win.set_middle_mode(middle_mode)
                                    }
                                    persist(preset_id, dark_ov, material, strength, tier, pos_flag, show_clock, use_24h, accent_mode, middle_mode, motion_mode, speed_mode, auto_hide, n, show_apps, xoff.to_i32(), show_desk, radius_dip, gap_dip, imported_flag, show_sys, accent_hex)
                                }
                                repaint = true
                            }
                        }
                    }
                } else if panel_id == 6 {
```

> 为什么这就是「先改 live 变量再 persist」：`persist(...)` 把当前 live 值原样写入 `settings.json`（`tidebar.settings.save`）。每 600ms 的热重载只有在 `raw_hash()` 变化时才 `load()` 并把文件值赋回 live（见 §4），因此写入后的下一轮重载读回的正是刚写入的相同值，天然幂等、不会回退。**不要反向先改文件再等重载**，也不要省略 `persist`。

### 3.3 绘制分支替换（约 lines 3281–3282，锚点 `} else if pan_vis == 5 {`）

原文：
```blood
                } else if pan_vis == 5 {
                    tidebar.panel_settings.draw(pf_vis.rect.x, pf_vis.rect.y, p, set_lang, set_page, set_autostart)
                } else if pan_vis == 6 {
```
改为：
```blood
                } else if pan_vis == 5 {
                    let sst = tidebar.panel_settings.SetState {
                        preset: preset_id,
                        dark_ov: dark_ov,
                        material: material,
                        strength_pct: (strength * 100.0 + 0.5).to_i32(),
                        accent: accent_mode,
                        radius: radius_dip,
                        gap: gap_dip,
                        tier: tier,
                        pos: pos_flag,
                        autohide: auto_hide,
                        show_clock: show_clock,
                        use_24h: use_24h,
                        show_apps: show_apps,
                        show_desk: show_desk,
                        show_sys: show_sys,
                        motion: motion_mode,
                        speed: speed_mode,
                        lang: set_lang,
                        autostart: set_autostart,
                        middle: middle_mode,
                    }
                    tidebar.panel_settings.draw_ex(pf_vis.rect.x, pf_vis.rect.y, p, sst, set_page, set_hover)
                } else if pan_vis == 6 {
```

G3 的 `pan_vis` / `pf_vis` 结构不变：内容仍画在静态最终帧 `pf_vis.rect` 上，开合弹簧只驱动玻璃与窗口尺寸；`hit_ex` 仍用 `ev.x - pf_ev.rect.x` / `ev.y - pf_ev.rect.y`（与旧 `hit` 完全一致）。

### 3.4 可选：想复用菜单 cmd 链的替代接线

如果 integrator 更愿意把现有 `ev.kind == 7` 的 `cmd` 处理链抽成可共享函数，`tidebar.settings_map.menu_cmd_of(item, nv)` 已给出 17 个菜单项（除语言/自启/中键外）的精确 cmd（见 §2 表）。设置面板点击后设置 `let set_cmd: i32 = tidebar.settings_map.menu_cmd_of(item, nv)` 并走同一处理即可；但注意 `persist`/副作用必须在设置分支后仍执行一次，且 cmd 232/233 的取色/输入框取消语义要与 §3.2 保持一致。**推荐直接用 §3.2**（最少改动、完全自洽）。

---

## 4. 热重载一致性（读代码确认）

- `main.blood` 每 600ms 检查 `tidebar.settings.raw_hash()`；只有与 `cfg_hash` 不同才 `tidebar.settings.load()` 并回填 live 变量（`preset_id/motion/speed/material/tier/pos/strength/clock/24h/accent/middle/dark/autohide/apps/xoff/desk/sys/radius/gap` + `apply_saved_order`），随后 `refresh_ms = 0; repaint = true`。
- `persist(...)`（`main.blood:878`）将全部 live 值 + 当前窗口槽位顺序/固定写入 `%APPDATA%\Tidebar\settings.json`（原子写）。
- §3.2 的每个控件都是「更新 live → 调 `persist`」，且 `persist` 不修改 `cfg_hash`：下一次重载会读到与 live 相同的值并做一次幂等回填。CLI 覆盖标志（`o_*`）在热重载里对对应字段不覆盖，而 `persist` 写入的又是已应用 CLI 后的 live 值，因此也不会回退。
- 副作用与菜单一致：预设/手感/速度重算 `cur_period`/`cur_zeta`；圆角/间距/尺寸重算 `sp = styled_for(...)`；自动隐藏重置 `hide_timer_ms`；时钟/应用岛互保；强调色 3/4 走 `pick_screen_color()` / `prompt_hex_color()`（取消则不变）；`style`/`menu_state` 在下一次循环因 `key`/`menu_key` 变化自动刷新（`applied_key` / `menu_key` 检测），无需额外调用 `set_style`。
- **`set_lang` 不在 `settings.Config` 中**（`src/settings.blood` 没有语言字段，且 S7 不允许改它）：语言点击沿用旧行为仅更新运行时 `set_lang`，不持久化。`set_autostart` 的持久位置是注册表（`HKCU\...\Run`），不在 settings.json；`middle` 有 `settings.json` 字段，`persist` 已带上。

---

## 5. 编号与资源

- 未使用新 `panel_id`、未使用新 `cmd`、未占用新 surface（surface 11 原样）。
- 设置控件 hit id 段：分类 `100..105`、壁纸按钮 `110/111`、设置项 `1000..1335`（`item 1..20 × stride 16`）、语言 `2000..2015`；与旧 `300+i` / `200` / `100/101` 旧 id 不混用（旧 `hit` 已切换为新 id 方案）。
- `W = 640, H = 440` 不变 → `tools/verify-panels.py` 中 `("设置", "settings", 640.0, 440.0)` 无需修改。

---

## 6. 集成后验证清单

1. `blood check` → `ok: check`
2. `blood test -k settings_map` → 12/12；`blood test -k panel_settings` → 15/15；全量 `blood test` 全绿
3. 实机（Hub / integrator 在安静环境）：
   - 菜单 `设置`（cmd 284）/ Quick 903 / Home 450 打开仍为 640x440、surface 11；
   - 外观页：点预设三段、强度五段、圆角落点、强调色循环 pill → 立即变化，关闭重开保留（settings.json 已写）；
   - Bar 与布局：8 行均可点；「显示时钟」「显示应用岛」都关时保留其一；尺寸/位置/自动隐藏即时生效；
   - 动效：手感/速度切换后开合/悬停弹簧变化；
   - 语言：16 格切换立即更新 `set_lang`（不持久化，重开默认 0，沿用旧行为）；
   - 启动与壁纸：自启开关写/删注册表；下一张壁纸、打开设置文件夹沿用旧 native 行为；
   - 快捷键与隐私：中键点击三段改变 `set_middle_mode` 并在重开后保留（`settings.json` 的 `middle`）。
4. 所有改动后 600ms 内文件被热重载读回时不出现值回退（验证：面板改预设 → 等 1s → 值保持；外部手改 settings.json → 面板下次重绘同步）。

---

## 7. 已知边界（如实）

- 语言 `set_lang` 仍不落盘（`settings.Config` 无字段，S7 无权改 `src/settings.blood`；如需持久化请由 integrator/Hub 在 `Config` 增加 `lang` 字段并在 `persist`/热重载中带）。
- 自启初始显示为 `false`（沿用旧 `set_autostart = false`，没有注册表回读桥）；本轮未新增桥。
- 强调色「壁纸主色」在壁纸调色板无采样（`pal0 == 0`）时点击保持原值（与菜单 250 的 `accent_hex != 0` 保护一致）。
- 旧 `hit` 包装仅覆盖默认状态 page 0；**必须应用 §3.2/§3.3 才能启用完整交互**（当前 main 未接线前 `blood check` 通过、分类导航仍可点，其余控件点击会落入 `item_of_hit` 之外而安全 no-op）。
