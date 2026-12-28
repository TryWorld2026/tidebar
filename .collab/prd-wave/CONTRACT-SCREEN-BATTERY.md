# CONTRACT-SCREEN-BATTERY — E-03 屏幕使用时间面板 + E-02 低电量提醒纯模型

工作树：`TryWorld2026/b5-tray-plus`（已 merge main @ f3f3eb7）。**仅新建 2 个文件，未改任何现有文件**：
- `src/battery_alert.blood`（`tidebar.battery_alert`：纯低电提醒状态机 + 格式化 + 15 条测试）
- `src/panel_screen.blood`（`tidebar.panel_screen`：屏幕使用时间 + 电池状态面板 `panel_id = 17` / `cmd = 316`，520×440 DIP，纯绘制，13 条测试）
- 本契约 + `status/screen-battery.md`
- **无需改 `package.blood`**（无新 C++ TU）、**无需新增 provide/needs**（只用到 main 已 provide 且 `run_app` 已在 needs 中的 `tidebar.bridge.Win`、`tidebar.bridge_clip.Native`、`tidebar.bridge_wp.Native`、`std.sys.Env`、`std.sys.Fs`、`std.mem.Arena`）。

---

## 1. `src/battery_alert.blood`（E-02 纯模型）

```blood
pub const ALERT_NONE: i32 = 0
pub const ALERT_20: i32 = 20
pub const ALERT_10: i32 = 10
pub const LOW_PCT: i32 = 20
pub const CRITICAL_PCT: i32 = 10
pub const REARM_ABOVE_PCT: i32 = 25

pub struct AlertState { armed20: bool, armed10: bool, plugged_prev: bool }
pub fn new_alert() -> AlertState                         // armed20=true, armed10=true, plugged_prev=false
pub fn check(mut st: AlertState, pct: i32, present: i32, charging: i32) -> i32   // 0 / 20 / 10
pub fn battery_line(pct: i32, charging: i32, present: i32) -> str
pub fn fmt_minutes(minutes: i32) -> str                  // "45 分钟" / "1 小时 23 分" / "0 分钟"
pub fn alert_title(level: i32) -> str                    // "电量低于 20%" / "电量低于 10%"
pub fn alert_sub(level: i32) -> str                      // "请连接电源" / "请立即连接电源"
```

`check()` 行为（已用 15 条测试锁定）：
1. `present != 1` → 0，`plugged_prev=false`，不触发也不消耗 armed（无电池设备永不提醒）。
2. `charging == 1` → 重新武装 `armed20=armed10=true`，静音（插电时即使 1% 也不提醒）。
3. `pct < 0`（读数未知）→ 0，不消耗 armed。
4. `pct > 25`（未插电但已回升）→ 重新武装两档，0。
5. `pct <= 10` 且 `armed10` → 返回 **10**，**同时消费 `armed20` 与 `armed10`**（当前档优先：从健康直接掉到 8% 只报 10，不会先 20 再 10 连续轰炸）。
6. `10 < pct <= 20` 且 `armed20` → 返回 **20**，仅清 `armed20`（`armed10` 保留，之后掉到 ≤10 再报一次 10）。
7. `21..25` 未插电 → 迟滞带：不提醒、不重新武装（防止 20% 刚消掉又回升到 22% 再掉回 20% 重复轰炸）。
8. 其他 → 0；`plugged_prev` 每次同步为 `charging == 1`（`present != 1` 时强制 false）。
- 重新武装条件：插电（`charging == 1`，即使用户在 15% 拔电，下一次未插电读数若 ≤20 会立即提醒 20）或回升 >25%。
- `battery_line`：`present != 1` → `"未检测到电池"`；`pct < 0` → `"电量未知"`；`charging == 1` → `"78% · 充电中"`；否则 `"78% · 电池供电"`（pct > 100 截到 100）。
- `fmt_minutes`：`<=0` → `"0 分钟"`；`<60` → `"45 分钟"`；整小时 → `"1 小时"`；其余 → `"1 小时 23 分"`。

---

## 2. `src/panel_screen.blood`（E-03/E-02 面板，纯绘制）

```blood
pub fn draw(px: f32, py: f32, p: tidebar.palette.Palette, today_min: i32, week_vals: Vec<i32>,
            apps_names: Vec<str>, apps_min: Vec<i32>, bat_line: str)
    needs { tidebar.bridge.Win, std.mem.Arena }
pub fn hit(x: f32, y: f32) -> i32     // 20 = 壁纸下一张, 210 = 关闭 ×, 其余 -1（内容只读）
```
- 尺寸 `W = 520.0`, `H = 440.0`, `PAD = 18.0`, `INNER_W = 484.0`；`needs` 不含任何 bridge service（`screentime` / `battery` 数据由宿主以参数传入）。
- 元素 id：`ID_WALLPAPER = 20`、`ID_CLOSE = 210`、`ID_NONE = -1`；hero / 柱状图 / 应用行 / footer 全部不可点。
- 版式（面板局部 DIP，全部在 `[0,520]×[0,440]` 内互不重叠）：
  - header y 12..42：标题「屏幕使用时间」、副标题「本地统计 · 仅存应用名与时长」、「壁纸下一张」胶囊（`WP_X=374`，92×28，id 20）、关闭 ×（`CLOSE_X=474`，28×28，id 210）。
  - hero 卡片 50..146：小标「今日屏幕使用」、大数字 `today_label(today_min)` 25pt（「1 小时 23 分钟」/「45 分钟」/「0 分钟」）、左下电池小字 `bat_line`（`battery_line()` 的输出）、右下「近 7 日 X」合计（`week_summary`）。
  - 7 日趋势：小标题 y 156..174（右侧「峰值 …」，全 0 时为空串）；图表卡片 178..282，柱区 `CHART_X=34, CHART_Y=186, CHART_W=452, CHART_H=68`（基线 y=254）。7 根圆角柱按 `bar_height(v, max, 68)` 归一化：今天（最后一根）`accent_fill`，其余 `track_bg`；`max == 0` 时不除零、不画柱，画淡基线 + 居中「近 7 日暂无使用记录」；非零周里的 0 值保留 2 DIP 小柱，极小非零值最小 3 DIP；柱下相对日标签 `week_label`（「今天」accent /「昨天」/「N 天前」——面板不读日历，不猜星期几）。
  - 使用最多应用：小标题 292..310；最多 4 行（`LIST_Y=314, ROW_H=24, ROW_PITCH=27`, 末行 419 < footer 424）：名称截断（`APP_NAME_X=32, W=170`）、细进度条（`APP_BAR_X=214, W=168, H=5`，按 Top1 归一化 `app_bar_w`）、时长 `fmt_minutes`（右对齐 390..490）。应用列表为空时柔和空态：圆底 + `—` +「今日暂无应用使用记录」+「前台应用每 30 秒采样，累计到本机」。
  - footer 424..438：「数据仅保存在本机 · 不记录窗口标题」。
- 纯辅助（可单测）：`today_label / week_label / week_val / week_max / week_sum / chart_max_text / week_summary / bar_height / bar_rect / visible_apps / apps_max / app_bar_w / fit_text / slot_w / bar_w / bar_color / card_bg / track_bg / line_col / accent_fill / with_alpha / close_rect / wp_rect / hero_rect / chart_card_rect / chart_area_rect / apps_row_rect / footer_rect`。
- 色彩：沿用 `docs/QUALITY-TOKENS.md`（dark card=text×16 / light card=0x75FFFFFF；track dark text×30 / light text×20；line；accent fill）。
- `week_vals` 约定：7 个元素，**旧 → 新**（`screentime.week_totals(s, date)` 的顺序，最后一个 = 今天），单位**分钟**；长度不足/负值按 0 处理。

---

## 3. 接线（全部片段已在仓库外临时副本 `D:/18225/Temp/scr-bat-int` 套用并 `blood check` → `ok: check`）

### 3.1 `win/comp_host.cpp` — Dock **顶级菜单**（不进「面板与工具」）
在 `AppendMenuW(m, MF_POPUP | MF_STRING, reinterpret_cast<UINT_PTR>(mpn), L"面板与工具");` 之后插入一行：
```cpp
        AppendMenuW(m, MF_STRING, 316, L"屏幕使用时间…");
```
（若其它 worker 已在「面板与工具」后追加项，则紧随其后即可；命令 id `316` 不在 100s/200s/300..302（安全与任务栏）/300..331（所有窗口子菜单）冲突范围内 —— 后者属于不同 popup 菜单分支，dock 菜单分支只处理 100..291，`316` 未占用。）
**无需同步 `verify-panels.py` / `verify-startmenu.py` 的列表**：它们断言的是「面板与工具」子菜单项（本项是顶级菜单，不改变该列表）；`verify-panels.py` 的 `dock_menu()` 仅检查子菜单存在与子项匹配，顶级多一项不影响既有断言。

### 3.2 `src/main.blood` — 5 个 helper（放在 `priv fn run_app()` 之前，`notify_reload` / `clamp_len` 附近）

已只读核对 `src/screentime.blood` 的真实 API：`new_store() / data_path() / decode(text) -> Option<Store> / encode(s) -> str / total_for(s, date) / week_totals(s, date) -> Vec<i64> / top_apps_n(s, date, n) -> Vec<AppUsage{name,seconds}> / accumulate(mut s, date, app, seconds) / is_idle(now_ms, last_input_ms, threshold_ms) / IDLE_THRESHOLD_MS (60000) / normalize_app(name)`；本模块**自带** `data_path()/encode()/decode()` 但没有磁盘读写，JSON 文件写用 `settings.blood` 同款 `std.sys.Fs` + `Win.write_atomic`。前台进程 exe 用现成 `tidebar.bridge_clip.Native.source_exe(mut out)`（`win/clipboard.cpp` 实现就是 `GetForegroundWindow → QueryFullProcessImageNameW`，返回完整路径；`normalize_app` 去路径与 `.exe`）。

```blood
// E-03: load the local screen-time store (%LOCALAPPDATA%\Tidebar\data\screentime.json).
priv fn screentime_load() -> tidebar.screentime.Store needs { std.sys.Env, std.sys.Fs } {
    let p = tidebar.screentime.data_path()
    if p == "" { return tidebar.screentime.new_store() }
    if !(std.sys.Fs.exists(p) ?? false) { return tidebar.screentime.new_store() }
    let text = std.sys.Fs.read_text(p) ?? ""
    match tidebar.screentime.decode(text) {
        .Some(s) => s,
        .None => tidebar.screentime.new_store(),
    }
}

// E-03: atomic save of the screen-time store (only app names + seconds, never window titles).
priv fn screentime_save(s: tidebar.screentime.Store)
    needs { std.sys.Env, std.sys.Fs, std.mem.Arena, tidebar.bridge.Win } {
    let p = tidebar.screentime.data_path()
    if p == "" { return }
    let base = match std.sys.Env.var("LOCALAPPDATA") {
        .Some(b) => b,
        .None => "",
    }
    if base == "" { return }
    let _ = std.sys.Fs.make_dir_all("$base\\Tidebar\\data") ?? ()
    let text = tidebar.screentime.encode(s)
    let cp = std.ffi.CStr.from_str(p) catch { std.Malformed {} => c"" }
    let ct = std.ffi.CStr.from_str(text) catch { std.Malformed {} => c"" }
    let _ = tidebar.bridge.Win.write_atomic(cp.as_ptr(), cp.len(), ct.as_ptr(), ct.len())
}

// E-03: foreground app basename. bridge_clip.Native.source_exe reads GetForegroundWindow ->
// QueryFullProcessImageNameW (existing FFI); normalize_app strips the path and ".exe".
priv fn screentime_fg_app() -> str needs { tidebar.bridge_clip.Native, std.mem.Arena } {
    let buf = std.bytes.Bytes.zeroed(1024)
    let n = tidebar.bridge_clip.Native.source_exe(mut buf)
    if n <= 0 { return "".clone() }
    let raw = std.text.from_utf8_lossy(buf.view_range(0, clamp_len(n, 1024)))
    tidebar.screentime.normalize_app(raw)
}

// E-02/E-03: one-line battery status for the screen-time panel.
priv fn screen_bat_line() -> str needs { tidebar.bridge.Win } {
    tidebar.battery_alert.battery_line(tidebar.bridge.Win.bat_pct(),
        tidebar.bridge.Win.bat_charging(), tidebar.bridge.Win.bat_present())
}

// E-03: snapshot the screentime store into panel vectors (today minutes, 7 daily minutes
// oldest->today, Top-4 app names + minutes).
priv fn screen_snapshot(s: tidebar.screentime.Store, date: i32) -> (i32, Vec<i32>, Vec<str>, Vec<i32>) {
    let today = (tidebar.screentime.total_for(s, date) / 60).to_i32()
    let wt = tidebar.screentime.week_totals(s, date)
    let week: Vec<i32> = Vec.new()
    let i: u64 = 0
    while i < wt.len() {
        week.push((wt[i] / 60).to_i32())
        i += 1
    }
    let names: Vec<str> = Vec.new()
    let mins: Vec<i32> = Vec.new()
    let top = tidebar.screentime.top_apps_n(s, date, 4)
    let j: u64 = 0
    while j < top.len() {
        names.push(top[j].name.clone())
        mins.push((top[j].seconds / 60).to_i32())
        j += 1
    }
    (today, week, names, mins)
}
```

### 3.3 `src/main.blood` — 状态变量（在 `let nt_req_ms: i32 = 0` 之后）
```blood
    // E-03/E-02 screen-time + battery state: `sc` is the in-memory tidebar.screentime store
    // loaded from %LOCALAPPDATA%\Tidebar\data\screentime.json; the main loop samples the
    // foreground app every ~30 s and saves atomically every ~5 min while dirty.
    let sc = screentime_load()
    let sc_app = ""
    let sc_last_ms: i64 = 0
    let sc_active_ms: i64 = 0
    let sc_cx: f32 = -9999.0
    let sc_sample_ms: i32 = 0
    let sc_save_ms: i32 = 0
    let sc_dirty = false
    let scr_today_min: i32 = 0
    let scr_week: Vec<i32> = Vec.new()
    let scr_names: Vec<str> = Vec.new()
    let scr_mins: Vec<i32> = Vec.new()
    let scr_bat_line = ""
    let scr_ms: i32 = 0
    let bat_st = tidebar.battery_alert.new_alert()
    let bat_ms: i32 = 0
```

### 3.4 `src/main.blood` — `cmd == 316` 打开面板（在 `cmd == 291` 分支之后、`} else if cmd == 160 {` 之前）
```blood
                    } else if cmd == 316 {
                        // E-03: screen-time panel. Reads the in-memory screentime store (sampled
                        // every ~30 s in the main loop); draw() is pure (no bridge calls).
                        let (sct, scw, scn, scm) = screen_snapshot(sc, date_num)
                        scr_today_min = sct
                        scr_week = scw
                        scr_names = scn
                        scr_mins = scm
                        scr_bat_line = screen_bat_line()
                        scr_ms = 0
                        panel_id = 17
                        panel_w = tidebar.panel_screen.W
                        panel_h = tidebar.panel_screen.H
                        prev_on = false
                        ov_on = false
                        tidebar.bridge.Win.set_key_mode(1)
                        repaint = true
```
（`set_key_mode(1)` 使 Esc 走现有通用关闭分支 `ev.kind == 8 && ev.pad == 27 → sm_close`；点面板外/点 bar 也由通用逻辑关闭。）

### 3.5 `src/main.blood` — 主循环采样 / 落盘 / 面板 10s 刷新 / 电池 60s 提醒（放在 `// ---- style ----` 之前，C-04 `if nt_req_pending` 块之后）
```blood
        // E-03: sample the foreground app every ~30 s into the screentime store. Activity proxy:
        // foreground app change or horizontal cursor movement (no GetLastInputInfo FFI exists);
        // 60 s without activity counts as idle via screentime.is_idle().
        sc_sample_ms += dt_ms
        if sc_sample_ms >= 30000 {
            sc_sample_ms = 0
            let fg = screentime_fg_app()
            let cx = tidebar.bridge.Win.cursor_x()
            let now_i = mono_ms
            if fg != sc_app || cx != sc_cx {
                sc_active_ms = now_i
            }
            let secs = (now_i - sc_last_ms) / 1000
            sc_last_ms = now_i
            sc_cx = cx
            sc_app = fg
            if secs > 0 && std.text.len(sc_app) > 0
                && !tidebar.screentime.is_idle(now_i, sc_active_ms, tidebar.screentime.IDLE_THRESHOLD_MS) {
                let _ = tidebar.screentime.accumulate(mut sc, date_num, sc_app, secs)
                sc_dirty = true
            }
        }
        // E-03: persist the screentime store atomically every ~5 min while dirty.
        sc_save_ms += dt_ms
        if sc_save_ms >= 300000 {
            sc_save_ms = 0
            if sc_dirty {
                screentime_save(sc)
                sc_dirty = false
            }
        }
        // E-03: refresh the screen-time panel snapshot every ~10 s while it is open.
        if panel_id == 17 {
            scr_ms += dt_ms
            if scr_ms >= 10000 {
                scr_ms = 0
                let (sct, scw, scn, scm) = screen_snapshot(sc, date_num)
                scr_today_min = sct
                scr_week = scw
                scr_names = scn
                scr_mins = scm
                scr_bat_line = screen_bat_line()
                repaint = true
            }
        }
        // E-02: low-battery alert (20% / 10%) checked once a minute; battery_alert keeps the
        // one-shot arm state so each level fires once per discharge.
        bat_ms += dt_ms
        if bat_ms >= 60000 {
            bat_ms = 0
            let bp = tidebar.bridge.Win.bat_pct()
            let bc = tidebar.bridge.Win.bat_charging()
            let bpr = tidebar.bridge.Win.bat_present()
            scr_bat_line = tidebar.battery_alert.battery_line(bp, bc, bpr)
            let lvl = tidebar.battery_alert.check(mut bat_st, bp, bpr, bc)
            if lvl != tidebar.battery_alert.ALERT_NONE {
                // C-01 pill is not wired into main yet; once it is, replace this with:
                // let _ = tidebar.pill.pill_push(mut pill, tidebar.pill.event_new(tidebar.pill.KIND_TIMER,
                //     tidebar.battery_alert.alert_title(lvl), tidebar.battery_alert.alert_sub(lvl), 8000))
                repaint = true
            }
        }
```
**电池提醒 UI 现状（如实）**：`pill.blood`（C-01）尚未接入 `main.blood`（见 `docs/PRD-STATUS.md` C-01 未开始），因此当前提醒分支只 `repaint = true`（面板若开着，下一次 60s 检查也会刷新 `scr_bat_line`）；等 C-01 的 `pill` 实例就位后，按上面注释替换为 `tidebar.pill.pill_push(mut pill, tidebar.pill.event_new(tidebar.pill.KIND_TIMER, alert_title(lvl), alert_sub(lvl), 8000))`（`KIND_TIMER` 优先级高于媒体/剪贴板且不被 DND 丢弃；签名已对照 `src/pill.blood` 与 `CONTRACT-B2-CODE-SPIKE.md §2.3`）。

### 3.6 `src/main.blood` — `panel_id == 17` 事件分支（在 `panel_id == 11` 分支之后、`} else if panel_id == 5 {` 之前）
```blood
                } else if panel_id == 17 {
                    // E-03 screen time: close x (210) and wallpaper-next chip (20); content is read-only.
                    if ev.kind == 1 && in_panel {
                        let sid = tidebar.panel_screen.hit(ev.x - pf_ev.rect.x, ev.y - pf_ev.rect.y)
                        if sid == tidebar.panel_screen.ID_CLOSE {
                            sm_close = true
                        } else if sid == tidebar.panel_screen.ID_WALLPAPER {
                            let _ = tidebar.bridge_wp.Native.next()
                            repaint = true
                        }
                    }
                } else if panel_id == 5 {
```

### 3.7 `src/main.blood` — `pan_vis == 17` 绘制分支（在 `pan_vis == 11` 之后、`pan_vis == 5` 之前）
```blood
                } else if pan_vis == 17 {
                    tidebar.panel_screen.draw(pf_vis.rect.x, pf_vis.rect.y, p, scr_today_min, scr_week,
                        scr_names, scr_mins, scr_bat_line)
                } else if pan_vis == 5 {
```

---

## 4. 隐私 / 诚实边界
- `screentime.json` 只存 `AppUsage { name, seconds }` + 日期（`screentime.blood` 的 `Store` 结构），**不存窗口标题**；采样用 `source_exe` 的 exe 路径经 `normalize_app` 归一化为应用基名（`chrome.exe` → `chrome`）。文件只写 `%LOCALAPPDATA%\Tidebar\data\screentime.json`，零联网。
- 空闲判定：当前 FFI 没有 `GetLastInputInfo`/输入 tick，采样以「前台 exe 变化 或 光标 X 变化」作为活动代理，连续 60s 无变化才按 `screentime.is_idle` 视为空闲不计时；**已知限制**：纯看视频（光标不动、键盘不敲）超过 60s 会被判空闲、只移动鼠标 Y 方向可能漏判活动。
- 采样粒度 30s：一次采样把「距上次采样的秒数」记到当前前台应用（应用切换之间的时间归到采样时刻的应用），小时级统计足够，不作逐秒精确记账。
- 面板不读时钟/日历：7 日柱状图标签用「今天 / 昨天 / N 天前」相对日，不猜星期几（避免把今天错标成周日）。
- 面板不提供清空/删除按钮（`screentime.wipe()` 已有纯模型；清空开关可作为后续设置页项，本任务未加，避免误触清空用户数据）。

---

## 5. 验证结果
- `blood check` → `ok: check`（本工作树，仅新增 2 个 .blood）
- `blood test -k battery_alert` → **15/15**；`blood test -k panel_screen` → **13/13**
- 全量 `blood test` → **753/753**（`ok listed=0 picked=753 executed=753 passed=753 failed=0`）
- 仓库外临时副本 `D:/18225/Temp/scr-bat-int`（复制本工作树 + 应用 §3.1–3.7 全部片段）：`blood check` → `ok: check`
- 未运行 `tidebar.exe` / GUI verify / `taskkill`（遵守 Integration Pass 1 期间禁 GUI 规则）。

### 待 lead 合并后在安静桌面验证
```
python tools/verify-panels.py      # 既有 11 项面板回归不受影响（新菜单项在顶级菜单，不在子菜单列表）
# 新增手工/脚本检查建议：
#   右键 Dock -> 顶级「屏幕使用时间…」 -> 窗口长到 520x440 面板画今日大数字/7 日柱/电池行；
#   点「壁纸下一张」切换壁纸；Esc/点 bar 关闭；60s 后 %LOCALAPPDATA%\Tidebar\data\screentime.json 出现且只有 name/seconds。
```
