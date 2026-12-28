# CONTRACT — 窗口分屏落位原生桥（`win/snap_place.cpp` + `src/snap_place_bridge.blood`，PRD X-07 / S5e）

作者：worker `s5-audio-net`（task `task_95a7154a15a3`）
基线：`main` @ `04567e2`（已 `git merge main` 对齐）
新增文件：`win/snap_place.cpp`、`src/snap_place_bridge.blood`、`tools/verify-snap-place.py`（**零现有文件改动**）。前置：`src/snap_layout.blood`（S5d，已合入 main）。

> **单位约定（重要）**：全链路是**屏幕物理像素**。`tb_sp_work_*` = `GetMonitorInfoW` 的 `rcWork` 物理像素；`tb_sp_cursor_*` = `GetCursorPos` 物理像素；`tb_sp_place` 收物理像素；`snap_layout.zone_at / rect_for_zone / fill_rects` 直接用这套矩形。DIP → 物理：`px = dip * tb_sp_dpi_scale(hwnd)`。

---

## 1. 导出（`win/snap_place.cpp`，纯 `user32`，自包含无 `native.h`）

| C 符号 | 说明 |
|---|---|
| `float tb_sp_dpi_scale(uint64_t hwnd_addr)` | `GetDpiForWindow(hwnd) / 96.0f`；hwnd 为 0/无效回退 `GetDpiForSystem()`，再回退 96 |
| `float tb_sp_work_x/y/w/h(uint64_t hwnd_addr)` | `MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST)` + `GetMonitorInfoW(rcWork)`；hwnd 0/无效用主显示器；兜底 `SPI_GETWORKAREA`/屏幕尺寸，恒成功 |
| `float tb_sp_cursor_x/y(void)` | `GetCursorPos` 物理屏幕像素（失败返回 0） |
| `int32_t tb_sp_place(uint64_t hwnd_addr, float x, float y, float w, float h)` | `IsWindow` 检查；NaN/超范围或 `w < 40 || h < 40` 返回 0；`IsZoomed || IsIconic` → `ShowWindow(hwnd, SW_RESTORE)`；然后 `SetWindowPos(hwnd, nullptr, lround(x), lround(y), lround(w), lround(h), SWP_NOACTIVATE \| SWP_NOZORDER)`；成功 1 / 失败 0。**不抢焦点、不改 Z 序** |
| `int32_t tb_sp_rect(uint64_t hwnd_addr, uint8_t* out, size_t cap)` | `GetWindowRect` → 16 字节小端 4×float `x,y,w,h`（`cap < 16` / null / 无效 hwnd → 0），成功 1 |

Blood 桥 `src/snap_place_bridge.blood`（`namespace tidebar.bridge_sp`，`extern service Native`）：

```blood
namespace tidebar.bridge_sp
extern service Native {
    fn dpi_scale(hwnd_addr: u64) -> f32 = "tb_sp_dpi_scale";
    fn work_x(hwnd_addr: u64) -> f32 = "tb_sp_work_x";
    fn work_y(hwnd_addr: u64) -> f32 = "tb_sp_work_y";
    fn work_w(hwnd_addr: u64) -> f32 = "tb_sp_work_w";
    fn work_h(hwnd_addr: u64) -> f32 = "tb_sp_work_h";
    fn cursor_x() -> f32 = "tb_sp_cursor_x";
    fn cursor_y() -> f32 = "tb_sp_cursor_y";
    fn place(hwnd_addr: u64, x: f32, y: f32, w: f32, h: f32) -> i32 = "tb_sp_place";
    fn rect(hwnd_addr: u64, mut out: [u8]) -> i32 = "tb_sp_rect";
}
```

---

## 2. 接线补丁（已在本分支仓库外副本 `O:\snap-place-check` 套用并通过 `blood check`）

> 若 integrator 已为 Pass 1 加了 `bridge_na` 等其他 provide，请把 `bridge_sp` 合并进同一 `provide` 链（作为最内层或并列层均可，只要所有 `run_app` 的 `needs` 都被 `provide` 覆盖）。

### 2.1 `package.blood` — `c_sources` 追加

```blood
                    c_sources: [..., "win/tray_host.cpp",
                "win/notify_host.cpp", "win/snap_place.cpp"]
```
（`user32` 已在 `libs` 中，无需新 lib。）

### 2.2 `src/bridge.blood` — `extern service Win` 追加 1 行（紧接 `fn pull_end`）

```blood
    fn group_window_hwnd(group: i32, wi: i32) -> u64 = "tb_group_window_hwnd";
```

### 2.3 `win/comp_host.cpp` — 新增 1 个导出（紧接 `tb_pull_end` 之后，约行 1864）

核查结论：`win/native.h` 已有 `tbenum::window_hwnd(int index, int wi)`，但没有按组取 HWND 的 C 导出；补 3 行即可：

```cpp
// X-07 snap placement: HWND (as u64) of the wi-th window in group index (0 when absent).
__declspec(dllexport) uint64_t tb_group_window_hwnd(int32_t group, int32_t wi) {
    return reinterpret_cast<uint64_t>(tbenum::window_hwnd(group, wi));
}
```

### 2.4 `src/main.blood` — `main()` provide 与 `run_app` needs

```blood
// main() 最内层（若已有 bridge_na 等，放到同一最内层旁边）：
                                                            provide { tidebar.bridge_notify.Native } {
                                                                provide { tidebar.bridge_sp.Native } {
                                                                    return run_app()
                                                                }
                                                            }
// run_app() 的 needs 末尾追加：
    ..., tidebar.bridge_notify.Native, tidebar.bridge_sp.Native } {
```

### 2.5 `src/main.blood` — 状态变量（`let pulling = false` 之后，约行 1395）

```blood
    let pulling = false
    // X-07: snap zone under the cursor while dragging a window out of its preview card.
    let snap_zone: i32 = 0
```

### 2.6 `src/main.blood` — 拖动中判定（替换现有 `if pulling { pull_move; repaint }` 块，约行 1905）

```blood
                if pulling {
                    tidebar.bridge.Win.pull_move()
                    // X-07: classify cursor (physical px) against the dragged window's monitor
                    // rcWork; Z_NONE for mid-screen drags (verify-a06 drop unchanged).
                    let hw = tidebar.bridge.Win.group_window_hwnd(prev_group, prev_press)
                    if hw != 0 {
                        let z = tidebar.snap_layout.zone_at(
                            tidebar.bridge_sp.Native.work_x(hw), tidebar.bridge_sp.Native.work_y(hw),
                            tidebar.bridge_sp.Native.work_w(hw), tidebar.bridge_sp.Native.work_h(hw),
                            tidebar.bridge_sp.Native.cursor_x(), tidebar.bridge_sp.Native.cursor_y())
                        if z != snap_zone {
                            snap_zone = z
                            repaint = true
                        }
                    }
                    repaint = true
                }
```

### 2.7 `src/main.blood` — 松手落位（替换现有 `ev.kind == 2` 的 `if pulling { ... }` 块，约行 1779）

```blood
                if pulling {
                    // X-07: a drop on an edge/corner/top-strip hot zone snaps the dragged window
                    // via rect_for_zone and fills the rest of the work area for its siblings
                    // with fill_rects; mid-screen drops keep the old "stays where dropped" path.
                    let drag_wi = prev_press
                    let z = snap_zone
                    snap_zone = 0
                    pulling = false
                    tidebar.bridge.Win.pull_end(0)
                    if z != tidebar.snap_layout.Z_NONE && drag_wi >= 0 {
                        let hw = tidebar.bridge.Win.group_window_hwnd(prev_group, drag_wi)
                        if hw != 0 {
                            let wx = tidebar.bridge_sp.Native.work_x(hw)
                            let wy = tidebar.bridge_sp.Native.work_y(hw)
                            let ww = tidebar.bridge_sp.Native.work_w(hw)
                            let wh = tidebar.bridge_sp.Native.work_h(hw)
                            let target = tidebar.snap_layout.rect_for_zone(z, wx, wy, ww, wh)
                            if target.w > 0.0 && target.h > 0.0 && tidebar.bridge_sp.Native.place(hw, target.x, target.y, target.w, target.h) != 0 {
                                let n = tidebar.bridge.Win.prev_count(prev_group)
                                let sib = if n > 1 { n - 1 } else { 0 }
                                let slots = tidebar.snap_layout.fill_rects(wx, wy, ww, wh, target, sib)
                                let k: i32 = 0
                                while k < sib && k.to_u64() < slots.len() {
                                    let sr = slots[k.to_u64()]
                                    let wi = if k >= drag_wi { k + 1 } else { k }
                                    let sh = tidebar.bridge.Win.group_window_hwnd(prev_group, wi)
                                    if sh != 0 {
                                        let _ = tidebar.bridge_sp.Native.place(sh, sr.x, sr.y, sr.w, sr.h)
                                    }
                                    k += 1
                                }
                            }
                        }
                    }
                    prev_press = -1
                    pressed = tidebar.layout.HIT_NONE
                    drag_on = false
                    refresh_ms = 0
                    repaint = true
                } else if prev_press >= 0 {
```
（`pull_end(0)` 先把窗口放在松手处，随后 `place` 覆盖为分屏目标；`place` 不激活窗口、不改 Z 序；`fill_rects` 里 `placed` 窗口指数跳过 `drag_wi`，其余兄弟按当前组顺序 `0..n-1` 映射。`prev_count(prev_group)` 为组内窗口数，`sib = n - 1`，与 `fill_rects` 返回数量一致。）

### 2.8 `src/main.blood` — Esc/关闭/卡片消失时的复位

在 4 处现有 `tidebar.bridge.Win.pull_end(1)`（约行 2843、2958、2991、3004）之后各加一行 `snap_zone = 0`（同缩进）。

### 2.9 预览高亮（二选一，均不抢焦点）

- **A（最小、诚实）**：拖拽中 `snap_zone != 0` 时，在 Dock 已有的悬浮/提示区域画 `tidebar.snap_layout.zone_name(snap_zone)`（如 `右上角`、`左半屏`、`上中 1/3`），不新增顶层窗口。零额外导出。
- **B（玻璃预览框）**：在 `win/snap_place.cpp` 追加以 `WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW` 创建的无边框提示窗（`UpdateLayeredWindow` 画 accent 描边 + 淡填充），导出 `tb_sp_preview(zone, x, y, w, h)`（`zone==0` 隐藏）并在 `main.blood` 拖动分支按 `rect_for_zone(z, wx, wy, ww, wh)` 调用。建议作为后续可选增强；本批未实现，不写假开关。

---

## 3. `verify-a06.py` 兼容性核实

- `tools/verify-a06.py` 的两次拖出：在预览卡 0 缩略图按下后移动 `(+22,+18)` DIP 再 `+(+120,+92)` DIP 松手。Dock 窗口（`WIN_W=623, WIN_H=442` DIP）居中贴屏幕底部，按 2560×1600@150%（DIP 1706×1067）估算松手点约在屏幕中部（约 DIP (970, 745) → 物理 (1455, 1118)，工作区 `rcWork=(0,32,1707,1035)` 物理）：距左/右/顶/底缘均 ≫ 18 px、不落四角方形（边长 `min(w,h)*0.28`）、不在顶部 `[40,100)` 带 → `zone_at == Z_NONE` → 原路 `pull_end(0)` 窗口留在原地，`dropping keeps the window at the dropped position` 断言不受影响。
- 第二次拖拽的 Esc 发生在松手后的下一次按键，且 Esc 分支 `pull_end(1)` 已复位 `snap_zone = 0`。
- 本批**未改任何现有文件**，`verify-a06.py` 22/22、`verify-panels.py`、`m0_gate` 零回归；接线后仍只在「`pulling` 松手 且 zone != Z_NONE」时生效。

---

## 4. 验证

- `python tools/verify-snap-place.py` → **PASS 18/18**（日志 `docs/verify/m2/verify-snap-place.log`，探针只操作自建 3 个 `WS_EX_NOACTIVATE|WS_EX_TOOLWINDOW` 窗口并销毁，运行 442 ms）：
  - 构建：`win/snap_place.cpp` + 探针 main，`/std:c++20 /O2 /EHsc /utf-8` 仅 `user32.lib`（证明无 gdi32/其他依赖）；
  - 真实读数：`dpi_scale hwnd=1.0 zero=1.0 bad=1.0`；`work x=0 y=32 w=1707 h=1035`（物理像素，来自 `rcWork`，hwnd 与 hwnd 0 一致）；`cursor x=812 y=1012`；
  - `place(A,100,100,500,400)=1` → `GetWindowRect`/`tb_sp_rect` 均 `(100,100,500,400)`，误差 0（≤2 阈值）；
  - `ShowWindow(SW_MAXIMIZE)` → `IsZoomed=1`；`place(A,200,150,600,450)=1` → `IsZoomed=0`，rect `(200,150,600,450)` 误差 0；
  - 拒绝：`place(0)=0`、`place(fake)=0`、`w=10 → 0`、`h=39 → 0`，且窗口矩形未变（`unchanged=1`）；`tb_sp_rect` 对 hwnd 0/fake/null/cap=8 均 0；
  - `destroyed=3 exit=0`。
- 契约补丁实测：`ovnfs new --name snap-place-check` 仓库外副本套用 §2.1–2.8 → `blood check` `ok: check`（随后删除副本）。
- 未运行 `tidebar.exe`、未运行 Tidebar GUI verify、未 `taskkill`、未移动用户鼠标键盘、未触碰非自建 HWND。
