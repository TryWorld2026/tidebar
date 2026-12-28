# CONTRACT — Wi-Fi 列表可视化面板（`src/panel_wifi.blood`，D-02 / X-08）

作者：worker `s5-audio-net`（task `task_577ebcb7e9e4`）
基线：`main` @ `f3f3eb7`（已 `git merge main` 对齐）
改动：**仅新建 `src/panel_wifi.blood`**（namespace `tidebar.panel_wifi`，15 条测试）。未改任何现有文件。

> 资源：`panel_id = 18`，菜单 `cmd = 317`，菜单文字 `Wi-Fi 网络…`（Dock **顶级**菜单，**不进**「面板与工具」），尺寸 `W=420.0, H=500.0`。
> 纯模块：不调用任何 bridge；`needs` 只有 `tidebar.bridge.Win` + `std.mem.Arena`。数据由宿主传入。
> 诚实降级：面板只读展示网络列表；**不提供密码输入/连接**，点击网络行（非已连接）或底部主按钮都会打开 Windows 原生 Wi-Fi 设置页 `ms-settings:network-wifi` 完成连接（PRD M3 允许的回退，界面与文案均已如实说明）。

---

## 1. `panel_wifi` API（已交付）

```blood
pub const W: f32 = 420.0
pub const H: f32 = 500.0
pub const ROWS: i32 = 7                 // 可见行数；行高 50 DIP
pub const ID_REFRESH: i32 = 10          // 右上「刷新列表」药丸
pub const ID_OPEN_SETTINGS: i32 = 20    // 底部主按钮「打开 Windows Wi-Fi 设置以连接/输密码」
pub const ID_CLOSE: i32 = 210           // 右上 ×
pub const ID_ROW_BASE: i32 = 100        // 行点击 id = 100 + screen_row（0..6 → 100..106）
pub const WA_NONE: i32 = 0
pub const WA_REFRESH: i32 = 1
pub const WA_OPEN_SETTINGS: i32 = 2
pub const WA_CLOSE: i32 = 3
pub const WA_PICK_NET: i32 = 4

pub fn hit(x: f32, y: f32, count: i32) -> i32                 // 顶部视图（scroll = 0）
pub fn hit_scrolled(x: f32, y: f32, count: i32, scroll: i32) -> i32
pub fn click_action(id: i32) -> i32
pub fn pick_row(id: i32) -> i32         // row id -> screen row (0..6)，否则 -1
pub fn row_id(r: i32) -> i32
pub fn clamp_scroll(scroll: i32, count: i32) -> i32
pub fn visible_rows(count: i32, scroll: i32) -> i32
pub fn scroll_for(sel: i32, scroll: i32, count: i32) -> i32
pub fn signal_segments(sig: i32) -> i32 // 0（-1 不可用）/ 1（<40）/ 2（40..69）/ 3（>=70）
pub fn signal_color(p, connected: i32, signal: i32) -> u32  // 已连接 p.accent；>=60 p.text；否则 p.dim
pub fn signal_text(sig: i32) -> str     // "87%" / "—"
pub fn row_status(connected: i32, secured: i32) -> str  // "已连接" / "开放" / ""（加密未连接只画锁）
pub fn row_shows_lock(secured: i32) -> bool
pub fn empty_title() -> str             // "未发现可用 Wi-Fi 网络"
pub fn footer_hint(count: i32, scroll: i32) -> str
pub fn draw(px: f32, py: f32, p: tidebar.palette.Palette,
            names: Vec<str>, signals: Vec<i32>, secured: Vec<i32>, connected: Vec<i32>,
            scroll: i32, hover: i32) needs { tidebar.bridge.Win, std.mem.Arena }
```

- 信号数据源（`src/net_audio_bridge.blood` 实际 API，`win/net_audio.cpp` 实现）：`wifi_refresh() -> n`（读缓存；内部已用 `WlanQueryInterface(current_connection)` + `WlanGetAvailableNetworkList`，排序 connected 降序→signal 降序→SSID 升序，上限 32）、`wifi_count()`、`wifi_ssid(i, mut [u8]) -> 字节数`（原始 SSID 字节，通常 UTF-8；cap 256 足够）、`wifi_signal(i)`（**0..100**，见 `tb_na_wifi_signal` 返回 `clamp_pct(net.wlanSignalQuality)`）、`wifi_secured(i)`（0/1）、`wifi_connected(i)`（0/1）、`wifi_scan()`（仅 `WlanScan` 触发射频扫描，异步，不改连接状态）、`wifi_available()`、`wifi_ifaces()`。
- 行点击/hover：`hit_scrolled` 先判按钮（刷新 10 → 关闭 210 → 主按钮 20）再判行（`100 + screen_row`，仅 `scroll + r < count` 有效）；hover 用同一函数。
- 滚动：`ROWS = 7`（`LIST_Y=52, ROW_H=50` → 列表占 52..402；主按钮 410..454；诚实说明 462..484）。滚轮事件 `ev.kind == 5`：`scroll = clamp_scroll(scroll ± 1, n)`。

---

## 2. 共享文件补丁（integrator 直接粘贴；已在仓库外 `ovnfs` 副本套用并通过 `blood check`）

> 前提：`tidebar.bridge_na.Native` 已按 `CONTRACT-S5-AUDIO.md` §2 加入 `main()` 的 `provide` 链与 `run_app` 的 `needs`（当前 `main.blood` 尚未接线；套用补丁的验证副本已加）。`tidebar.bridge_launcher.open_target(str)` 为现有 Blood 包装（`src/launcher_bridge.blood`，`run_app` 已 provide `bridge_launcher.Native`）。

### 2.1 `win/comp_host.cpp` — 菜单 cmd 317（顶级，不进「面板与工具」）

在 `AppendMenuW(m, MF_POPUP | MF_STRING, reinterpret_cast<UINT_PTR>(mpn), L"面板与工具");`（约行 2151）**之后**加一行：

```cpp
        AppendMenuW(m, MF_STRING, 317, L"Wi-Fi 网络…");
```

核查：`tools/verify-panels.py` 只按标签 `面板与工具` 找子菜单并断言其 11 项，不检查顶级顺序；`tools/verify-x02.py` 只断言 4 个 `TOGGLES` 不再是顶级项并打印 `labels[:6]`，不锁定顶级菜单顺序或数量。**无需改动任何 verify 脚本**（可选：在 `verify-panels.py` 另行加 Wi-Fi 面板验证）。

### 2.2 `src/main.blood` — Wi-Fi 缓存与快照 helper（插在 `notify_fetch` 结束之后、`notify_reload` 之前，约行 1150）

```blood
// D-02/X-08: snapshot win/net_audio.cpp Wi-Fi cache into plain vectors for panel_wifi.draw().
priv fn wifi_snapshot() -> (Vec<str>, Vec<i32>, Vec<i32>, Vec<i32>)
    needs { tidebar.bridge_na.Native, std.mem.Arena } {
    let _ = tidebar.bridge_na.Native.wifi_refresh()
    let n = tidebar.bridge_na.Native.wifi_count()
    let names: Vec<str> = Vec.new()
    let sigs: Vec<i32> = Vec.new()
    let secs: Vec<i32> = Vec.new()
    let conns: Vec<i32> = Vec.new()
    let i: i32 = 0
    while i < n {
        let b = std.bytes.Bytes.zeroed(256)
        let bn = tidebar.bridge_na.Native.wifi_ssid(i, mut b)
        names.push(if bn > 0 { std.text.from_utf8_lossy(b.view_range(0, clamp_len(bn, 256))) } else { "隐藏网络".clone() })
        sigs.push(tidebar.bridge_na.Native.wifi_signal(i))
        secs.push(if tidebar.bridge_na.Native.wifi_secured(i) != 0 { 1 } else { 0 })
        conns.push(if tidebar.bridge_na.Native.wifi_connected(i) != 0 { 1 } else { 0 })
        i += 1
    }
    (names, sigs, secs, conns)
}
```

### 2.3 `src/main.blood` — 面板状态（插在 `let nt_req_ms: i32 = 0` 之后，约行 1488）

```blood
    // D-02/X-08 Wi-Fi list panel state (panel_id = 18): snapshot from bridge_na.Native.
    let wf_names: Vec<str> = Vec.new()
    let wf_signals: Vec<i32> = Vec.new()
    let wf_secured: Vec<i32> = Vec.new()
    let wf_connected: Vec<i32> = Vec.new()
    let wf_sel: i32 = 0
    let wf_scroll: i32 = 0
    let wf_hover: i32 = -1
```

### 2.4 `src/main.blood` — 打开命令 `cmd == 317`（插在 `} else if cmd == 160 {` 之前，约行 2338；无论 310/311/312 等是否已加入都不会冲突）

```blood
                    } else if cmd == 317 {
                        // D-02/X-08: Wi-Fi list panel (panel_id 18); read-only snapshot + system settings entry.
                        let (wn, ws, wse, wco) = wifi_snapshot()
                        wf_names = wn
                        wf_signals = ws
                        wf_secured = wse
                        wf_connected = wco
                        wf_sel = 0
                        wf_scroll = 0
                        wf_hover = -1
                        panel_id = 18
                        panel_w = tidebar.panel_wifi.W
                        panel_h = tidebar.panel_wifi.H
                        prev_on = false
                        ov_on = false
                        tidebar.bridge.Win.set_key_mode(0)
                        repaint = true
```

### 2.5 `src/main.blood` — 点击/滚轮分支（插在 `panel_id == 11` 块结束、`} else if panel_id == 5 {` 之前，约行 2714）

```blood
                } else if panel_id == 18 {
                    // D-02/X-08 Wi-Fi list: ids -> click_action(); rows carry screen row (100+r).
                    let wf_n = wf_names.len().to_i32()
                    if ev.kind == 3 {
                        let hov = if in_panel { tidebar.panel_wifi.hit_scrolled(ev.x - pf_ev.rect.x, ev.y - pf_ev.rect.y, wf_n, wf_scroll) } else { -1 }
                        if hov != wf_hover {
                            wf_hover = hov
                            repaint = true
                        }
                    } else if ev.kind == 1 && in_panel {
                        let wid = tidebar.panel_wifi.hit_scrolled(ev.x - pf_ev.rect.x, ev.y - pf_ev.rect.y, wf_n, wf_scroll)
                        if wid >= 0 {
                            let act = tidebar.panel_wifi.click_action(wid)
                            if act == tidebar.panel_wifi.WA_CLOSE {
                                sm_close = true
                            } else if act == tidebar.panel_wifi.WA_REFRESH {
                                let _ = tidebar.bridge_na.Native.wifi_scan()
                                let (wn, ws, wse, wco) = wifi_snapshot()
                                wf_names = wn
                                wf_signals = ws
                                wf_secured = wse
                                wf_connected = wco
                                wf_scroll = tidebar.panel_wifi.clamp_scroll(wf_scroll, wf_names.len().to_i32())
                            } else if act == tidebar.panel_wifi.WA_OPEN_SETTINGS {
                                let _ = tidebar.bridge_launcher.open_target("ms-settings:network-wifi")
                            } else if act == tidebar.panel_wifi.WA_PICK_NET {
                                let r = tidebar.panel_wifi.pick_row(wid)
                                let abs = wf_scroll + r
                                if r >= 0 && abs >= 0 && abs < wf_n {
                                    wf_sel = abs
                                    if wf_connected[abs.to_u64()] == 0 {
                                        // Honest degrade: password entry happens in the Windows flyout.
                                        let _ = tidebar.bridge_launcher.open_target("ms-settings:network-wifi")
                                    }
                                }
                            }
                            repaint = true
                        }
                    } else if ev.kind == 5 && in_panel {
                        wf_scroll = tidebar.panel_wifi.clamp_scroll(wf_scroll + (if ev.wheel < 0 { 1 } else { -1 }), wf_n)
                        repaint = true
                    }
```

说明：
- `WA_REFRESH`：`wifi_scan()` 仅发起一次射频扫描（异步，结果约 1–2 s 后落盘缓存）；`wifi_snapshot()` 立即重读展示当前缓存，用户再点一次刷新或重开面板即可看到新扫描结果（如需要可加 1.5 s 后自动再刷，非必须）。
- `WA_PICK_NET`：已连接网络点击只更新选中，不动作（命中行仍返回 `WA_PICK_NET`，宿主可在此加提示）；未连接网络诚实打开 `ms-settings:network-wifi`（密码在 Windows 原生面板输入）。
- `WA_CLOSE` 走 `sm_close = true`（现有统一关闭逻辑）。`WA_OPEN_SETTINGS` 打开 `ms-settings:network-wifi`。
- 菜单打开路径 `cmd == 317` 与 `panel_id == 18` 的 draw/hit 均不触发任何系统改动（只读枚举 + 可选 `WlanScan`）。

### 2.6 `src/main.blood` — 绘制分支（插在 `pan_vis == 11` 之后、`pan_vis == 5` 之前，约行 3496）

```blood
                } else if pan_vis == 18 {
                    tidebar.panel_wifi.draw(pf_vis.rect.x, pf_vis.rect.y, p, wf_names, wf_signals,
                                            wf_secured, wf_connected, wf_scroll, wf_hover)
```

---

## 3. 可选：Quick 面板 Wi-Fi 磁贴跳转本面板（建议，不改 `panel_quick.blood` 由你决定）

`panel_quick.tile_id(0)` 目前返回 `ID_NONE`（Wi-Fi 磁贴不可点）。若想让它打开 Wi-Fi 列表：
1. `panel_quick.blood` 中让 `tile_id(0)` 返回新宿主 id（例如在 `ID_SETTINGS=903` 后加 `pub const ID_WIFI_LIST: i32 = 904;`，`tile_id(0)` 返回 `ID_WIFI_LIST`）；
2. `main.blood` 的 `panel_id == 2` 点击分支增加 `} else if qid == 904 {` → `panel_id = 18`，并像 §2.4 一样调用 `wifi_snapshot()` 填充 `wf_*`、设置 `panel_w/h = panel_wifi.W/H`、`wf_sel = 0; wf_scroll = 0; wf_hover = -1; repaint = true`。
本轮未改动 `panel_quick.blood`；不做此可选改动也已满足 D-02/X-08。

---

## 4. 验证

- `blood check` → `ok: check`。
- `blood test -k panel_wifi` → **15/15 passed**（几何在面板内且不重叠、hit 先按钮后行/半开边界、行 id 100..106 与 count 限制、scroll 窗口与 clamp、`click_action` 全映射、id 不冲突、信号段数单调、信号颜色随已连接/强弱/palette、信号文本夹取、行状态与锁、空态、footer 文案、palette token、SSID 截断）。
- 契约补丁实测：`ovnfs new --name wifi-patch` 仓库外副本套用 §2.2–2.6（含 `provide { tidebar.bridge_na.Native }` 与 `run_app` needs）→ `blood check` `ok: check`；`ovnfs rm wifi-patch` 已清理。未启动 `tidebar.exe`、未做 GUI verify、未运行 `taskkill`。
