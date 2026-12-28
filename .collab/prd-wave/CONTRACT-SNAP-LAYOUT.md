# CONTRACT — Snap Layout 纯几何模型（`src/snap_layout.blood`，PRD X-07 / A-06）

作者：worker `s5-audio-net`（task `task_773f9168e0eb`）
基线：`main` @ `7b556a4`（已 `git merge main` 对齐）
改动：**仅新建 `src/snap_layout.blood`**（`namespace tidebar.snap_layout`，零 extern service，22 条测试）。未改任何现有文件。

> 性质：纯几何规划模块，**本批不接线**；接线完全由 integrator 后续可选完成。未接线时对现有行为零影响（`verify-a06.py` 22/22 不受任何影响）。

---

## 1. `snap_layout` API（已交付）

```blood
pub const Z_NONE: i32 = 0
pub const Z_LEFT_HALF: i32 = 1      // 左边缘带（距左缘 < 18 DIP，垂直中段）
pub const Z_RIGHT_HALF: i32 = 2     // 右边缘带（距右缘 ≤ 18 DIP，垂直中段）
pub const Z_TOP_HALF: i32 = 3       // 顶边缘带（距顶缘 < 18 DIP，非中央带）
pub const Z_MAX: i32 = 4            // 顶边缘带中央 20% 带（最大化 / 全工作区）
pub const Z_TL: i32 = 5             // 四角方形（边长 corner = min(ww,wh)*0.28）
pub const Z_TR: i32 = 6
pub const Z_BL: i32 = 7
pub const Z_BR: i32 = 8
pub const Z_TOP_L: i32 = 9          // 顶部布局带 y∈[40,100) DIP，按水平三等分
pub const Z_TOP_M: i32 = 10
pub const Z_TOP_R: i32 = 11

pub const EDGE: f32 = 18.0
pub const CORNER_FRAC: f32 = 0.28
pub const TOPBAR_MIN: f32 = 40.0
pub const TOPBAR_MAX: f32 = 100.0

@derive(Copy) pub struct Rect { x: f32, y: f32, w: f32, h: f32 }

pub fn corner_size(ww: f32, wh: f32) -> f32
pub fn zone_at(wx: f32, wy: f32, ww: f32, wh: f32, x: f32, y: f32) -> i32
pub fn rect_for_zone(zone: i32, wx: f32, wy: f32, ww: f32, wh: f32) -> Rect
pub fn preview_outline(zone: i32, wx: f32, wy: f32, ww: f32, wh: f32) -> Rect  // = rect_for_zone
pub fn zone_name(zone: i32) -> str   // "左半屏" / "右上角" / "上中 1/3" / "最大化" / "无" ...
pub fn zero_rect() -> Rect
pub fn overlap_area(a: Rect, b: Rect) -> f32
pub fn rect_inside_work(r: Rect, wx: f32, wy: f32, ww: f32, wh: f32) -> bool
pub fn rects_disjoint(a: Rect, b: Rect) -> bool
pub fn fill_rects(wx: f32, wy: f32, ww: f32, wh: f32, occupied: Rect, count: i32) -> Vec<Rect>
```

### 1.1 `zone_at` 识别规则（优先级严格按序，互不串区）

输入 `(wx, wy, ww, wh)` 为屏幕**工作区** DIP 矩形（`wx/wy` 可非 0，支持副屏），`(x, y)` 指针 DIP。

1. `ww <= 0 || wh <= 0` 或指针在工作区外（`x < wx || y < wy || x >= wx+ww || y >= wy+wh`）→ `Z_NONE`。
2. **角落优先**（方形边长 `corner = min(ww, wh) * 0.28`，例：1600×900 → 252 DIP）：
   - `dx < corner && dy < corner` → `Z_TL`；`dxr <= corner && dy < corner` → `Z_TR`；
   - `dx < corner && dyr <= corner` → `Z_BL`；`dxr <= corner && dyr <= corner` → `Z_BR`。
   （`dx = x-wx`, `dy = y-wy`, `dxr = wx+ww-x`, `dyr = wy+wh-y`；左/上严格 `<`，右/下 `<=`，四角及其边界无缝衔接。）
3. **边缘窄带**（先左右，再顶）：
   - `dx < 18` → `Z_LEFT_HALF`；`dxr <= 18` → `Z_RIGHT_HALF`；
   - `dy < 18`：`dx ∈ [0.40·ww, 0.60·ww]` → `Z_MAX`（顶部中央 20% 窄带 = 最大化/全工作区），否则 `Z_TOP_HALF`；
   - 底边无吸附区（返回 `Z_NONE`，除非落在底部两角方形内）。
4. **顶部布局带**（`40 <= dy < 100`）：按全宽三等分 → `dx < ww/3` → `Z_TOP_L`；`dx < 2ww/3` → `Z_TOP_M`；否则 `Z_TOP_R`。
5. 其余 → `Z_NONE`（含 `18 <= dy < 40` 的过渡带与屏幕中央）。

小屏退化情形（测试覆盖 40×40、120×120）：`corner < 18` 时角落方形仍优先于边缘带；边缘带优先于顶部布局带。

### 1.2 `rect_for_zone` 目标矩形（全部在 `(wx,wy,ww,wh)` 内）

| zone | Rect |
|---|---|
| `Z_LEFT_HALF` | `(wx, wy, ww/2, wh)` |
| `Z_RIGHT_HALF` | `(wx+ww/2, wy, ww-ww/2, wh)` |
| `Z_TOP_HALF` | `(wx, wy, ww, wh/2)` |
| `Z_MAX` | `(wx, wy, ww, wh)` 全工作区 |
| `Z_TL / TR / BL / BR` | 对应四分之一（`ww/2 × wh/2`） |
| `Z_TOP_L / M / R` | 宽 `ww/3` 三列全高；右列宽 `ww - 2*(ww/3)` 吸收余数 |
| `Z_NONE` / 未知 / 退化工作区 | 零矩形 `(0,0,0,0)`（宿主不得移动窗口） |

测试证明：左右半屏无缝拼接覆盖工作区（重叠 0）；四象限两两不相交且面积和 = 工作区面积；三列同样无缝；`preview_outline == rect_for_zone`。

### 1.3 `fill_rects` 补全算法（确定性、可证明互不重叠）

输入 `occupied`（主窗口占用的 `rect_for_zone` 结果，也可为任意轴对齐矩形）、`count`（其余窗口数）。返回 `Vec<Rect>`：

- `count <= 0`、`ww <= 0 || wh <= 0`、或 `occupied` 覆盖整个工作区 → 空 Vec。
- **Stage 1**：把工作区切 4×4 格（`cw=ww/4, ch=wh/4`），任何与 `occupied` 交集面积 `> 0.01` 的格子视为占用；每行把连续空格子合并为一个**行段 slot**（`x = wx + start*cw, w = run_len*cw, y = wy + gy*ch, h = ch`）。slot 两两不相交且与 `occupied` 不相交（每个空格与 occupied 重叠 ≤0.01；主窗口为任意 `rect_for_zone` 时为零）。
- **Stage 2a（`count <= slot 数 m`）**：把 m 个 slot 按顺序均匀分成 `count` 组（组大小 `base + (g < rem ? 1 : 0)`，和为 m）；组内 slot 若 `x/w` 相同且垂直首尾相接则合并为一个高矩形，否则只取该组第一个 slot。每组输出 1 个矩形 → `len == count`，互不重叠。
- **Stage 2b（`count > m`）**：slot j 分为 `q_j = 1 + e_j` 等宽列，`e_j = max(0, (count - m - 1 - j) / m + 1)`（整数截断除）；恒有 `Σ q_j == count`。列边界用同一表达式算左/右缘（相邻列 `right == next.left` 精确相等），故 f32 舍入也不产生重叠；最后一列吸收余数。
- 典型结果（1600×900）：左半屏占用 → 1 个兄弟 = 右半屏整块；2 个 = 右半屏上下对半；3 个 = 上 1/2 + 下 1/4 + 下 1/4；5 个 = 顶行分两列 + 下面三条。左上象限占用 → 1 个 = 右上四分之一；2 个 = 右上四分之一 + 底部整条半高；3 个 = 右上四分之一 + 中条 + 底条；4 个 = 4 个 slot。

---

## 2. 接线建议（可选；读 `src/main.blood` 现有 `pulling` 流程与 `win/win_enum.cpp` `pull_*`/`arrange` 后给出最小序列）

现有拖出流程（A-06，`src/main.blood`）：
- `prev_press >= 0 && prev_press < 100 && !pulling` 且指针从按下点移动 > 8 DIP → `tidebar.bridge.Win.pull_start(prev_group, prev_press)` → `pulling = true`；
- 移动期间（`ev.kind == 3`）`if pulling { tidebar.bridge.Win.pull_move() }`（C++ `tbenum::pull_move` 仅 `GetCursorPos` + `SetWindowPos(orig + delta)`，不改尺寸）；
- 松开（`ev.kind == 2`）`else if pulling { pulling = false; tidebar.bridge.Win.pull_end(0) }`（窗口留在松手位置）；
- Esc（`ev.kind == 8 && vk == 27 && pulling`）→ `pull_end(1)` 还原原位（`pull_end` 保存了 `orig` rect / `was_max` / `was_min`）。

最小接线（不破坏现有行为）：

### 2.1 C++ 小导出（新增；`win/win_enum.cpp` + `src/bridge.blood` 声明）

需要 3 个宿主能力（目前只有 `tb_cursor_x` 与主屏 `tb_work_w/h`）：
1. 指针屏幕 DIP 坐标 `tb_cursor_dip_y()`（`GetCursorPos` + 该点所在显示器 DPI，单位 DIP；`tb_cursor_x` 已存在）；
2. 指针所在显示器工作区 DIP `tb_work_rect4(mut out: [u8])`（16 字节 4×f32 LE `x,y,w,h`，`MonitorFromPoint` + `GetMonitorInfoW(rcWork)`，除以 DPI 缩放）；
3. 放置窗口 `tb_group_place(index: i32, wi: i32, x: f32, y: f32, w: f32, h: f32) -> i32`：对 `g_groups[index].hwnds[wi]`，若最大化/最小化先 `ShowWindow(SW_RESTORE)`，再 `SetWindowPos(h, nullptr, px, py, pw, ph, SWP_NOZORDER | SWP_NOACTIVATE)`（DIP→物理像素），`++g_epoch`，返回 1。可加一个批量版 `tb_group_place_many` 减少重复查组。

```cpp
// sketch (win/win_enum.cpp)，实际按该 TU 现有 DPI/缩放 helper 换算
int place(int index, int wi, float xd, float yd, float wd, float hd, float scale) {
    if (index < 0 || index >= (int)g_groups.size()) return 0;
    const Group& g = g_groups[index];
    if (wi < 0 || wi >= g.count) return 0;
    HWND h = g.hwnds[wi];
    if (!h || !IsWindow(h)) return 0;
    if (IsZoomed(h) || IsIconic(h)) ShowWindow(h, SW_RESTORE);
    SetWindowPos(h, nullptr, (int)(xd * scale), (int)(yd * scale), (int)(wd * scale), (int)(hd * scale),
                 SWP_NOZORDER | SWP_NOACTIVATE);
    ++g_epoch;
    return 1;
}
```

### 2.2 Blood 侧（`main.blood`）

状态：`let pull_zone: i32 = 0`、`let pull_work: Vec<f32>`（或 4 个 f32 变量 `pw_x/pw_y/pw_w/pw_h`）。

移动时（替换现有 `if pulling { tidebar.bridge.Win.pull_move(); repaint = true }` 段附近）：

```blood
                if pulling {
                    tidebar.bridge.Win.pull_move()
                    // read cursor + work rect in DIPs (new exports above), classify snap zone
                    let rb = std.bytes.Bytes.zeroed(16)
                    if tidebar.bridge.Win.work_rect4(mut rb) != 0 {
                        let v = rb.view_of()
                        let wx = rd_f32_le(v, 0)
                        let wy = rd_f32_le(v, 4)
                        let ww = rd_f32_le(v, 8)
                        let wh = rd_f32_le(v, 12)
                        let z = tidebar.snap_layout.zone_at(wx, wy, ww, wh, tidebar.bridge.Win.cursor_x(), tidebar.bridge.Win.cursor_y())
                        if z != pull_zone { pull_zone = z; repaint = true }
                    }
                    repaint = true
                }
```
（`rd_f32_le` 可仿 `main.blood` 现有 `rd_i32_le` 实现；或让新导出直接返回 `tb_cursor_dip_y() -> f32` 与 4 个单独 `tb_work_x/y/w/h() -> f32` 更省事。）

松开（替换现有 `ev.kind == 2` 的 `if pulling { ... pull_end(0) ... }`）：

```blood
                if pulling {
                    let z = pull_zone
                    pull_zone = 0
                    pulling = false
                    let _ = tidebar.bridge.Win.pull_end(0)
                    prev_press = -1
                    pressed = tidebar.layout.HIT_NONE
                    drag_on = false
                    if z != tidebar.snap_layout.Z_NONE {
                        // Work area DIPs (same values read above; cache in main state before drop)
                        let target = tidebar.snap_layout.rect_for_zone(z, pw_x, pw_y, pw_w, pw_h)
                        if target.w > 0.0 && target.h > 0.0 {
                            let _ = tidebar.bridge.Win.group_place(prev_group, dragged_wi, target.x, target.y, target.w, target.h)
                            let cnt = tidebar.bridge.Win.prev_count(prev_group) - 1
                            let slots = tidebar.snap_layout.fill_rects(pw_x, pw_y, pw_w, pw_h, target, cnt)
                            let k: i32 = 0
                            while k < cnt && k.to_u64() < slots.len() {
                                let sr = slots[k.to_u64()]
                                // place each sibling except dragged_wi
                                let wi = if k >= dragged_wi { k + 1 } else { k }
                                let _ = tidebar.bridge.Win.group_place(prev_group, wi, sr.x, sr.y, sr.w, sr.h)
                                k += 1
                            }
                        }
                    }
                    refresh_ms = 0
                    repaint = true
                }
```
（`dragged_wi` 即 `pull_start(prev_group, prev_press)` 时的 `prev_press`——注意 `pull_end(0)` 前把它存下，因为随后 `prev_press = -1`；`group_place` 内会 `SW_RESTORE` 原最大化/最小化窗口。Esc 的 `pull_end(1)` 分支保持不变，`pull_zone = 0` 复位。）

预览高亮（可选 Phase 2）：现有窗口只有 Dock 小窗，无法直接画全屏框。两种做法：
- 轻量：把 `tidebar.snap_layout.zone_name(pull_zone)` 画在 Dock 已有的悬浮/提示区域（或作为 ripple/状态条文字），不新增顶层窗口；
- 完整：增加一个无边框 `WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE` 的预览窗（`tb_pull_preview(outline_rect)`）或复用截图 overlay 的 D2D 表面，在拖拽期间按 `preview_outline(zone, ...)` 画玻璃描边；`pull_zone == Z_NONE` 时隐藏。两种都不改变 `pull_move()` 的跟手行为。

### 2.3 触发与开关

- 仅在「预览卡拖出（`pulling`）松手」且 `zone_at != Z_NONE` 时触发；未拖到热区时走原路径（`pull_end(0)`，窗口留在松手处）。
- 建议默认开启（18 DIP 边缘热区足够窄，不影响普通拖出）；如需保险可加 `--no-snap` / 设置项 `snap` 控制是否在松手时应用 `rect_for_zone`。

### 2.4 `verify-a06.py` 兼容性核实

- `tools/verify-a06.py` 拖出测试（步骤 2/3）：在预览卡片 0 缩略图中心按下，移动 `step1=(22,18)` DIP（未超阈值）后 `step2=(120,92)` DIP 松手。卡片位于 Dock 窗口上方的预览岛 2×2 网格（`CARD_W=224, THUMB_W=208`），Dock 窗口（`WIN_W=623, WIN_H=442` DIP）居中贴屏幕底部；按 2560×1600@150%（DIP 1706×1067）估算，松手指针约在屏幕中部偏上（距左/右缘 > 500 DIP、距顶/底 > 250 DIP，水平远离顶部中央 20% 带），**不属于任何 18 DIP 边缘带、角落方形（290 DIP）或顶部 [40,100) 布局带** → `zone_at` 返回 `Z_NONE` → 原路径 `pull_end(0)` 原地落下，`dropping keeps the window at the dropped position` 断言不受影响。
- 步骤 3 的第二次拖拽同样松手后 Esc 才按下（Esc 走 `pull_end(1)` 还原），`pull_zone` 复位不参与。
- 该脚本的 4 种 arrange 模式测试走 `group_arrange`，与本模块无关。
- 结论：本批纯新增 `src/snap_layout.blood`，**不修改任何现有文件**，`verify-a06.py` 22/22 与 `verify-panels.py` 零回归；即使后续接线，只要保持「仅在 `pulling` 松手且 zone != Z_NONE 时应用」，上述拖出坐标不落入热区。

---

## 3. 验证

- `blood check` → `ok: check`。
- `blood test -k snap_layout` → **22/22 passed**：zone 常量与名称、工作区外/退化、四角识别与领先边缘带、左右 18 DIP 带与垂直中段、顶部带与 Z_MAX 中央带、顶部布局带 [40,100) 三等分、优先级（40×40/120×120 小屏）、边界不串区（角落/中央带/三等分逐点）、`rect_for_zone` 精确值（含副屏偏移、三等分余数）、所有 zone 矩形在工作区内且正尺寸、`preview_outline` 一致、`Z_NONE` 零矩形、半/四分/三列无缝拼接无重叠、`overlap_area` 与矩形谓词、`fill_rects` 退化输入/全占用、左半屏 1/2/3 兄弟、象限 1..4 兄弟、1/2/3/5/8/13/25 × 7 种 occupied zone 全量不变量（数量==count、与 occupied 及彼此 `overlap_area <= 0.01`、在工作区内、正尺寸）、副屏偏移/未对齐 third/工作区外 occupied、确定性、5+ 兄弟列切分及 13 兄弟正宽度、10 种 zone 配对 occupied 的全量不变量、`Z_MAX` 占满时无兄弟槽。
- 未启动 `tidebar.exe`、未运行 GUI verify/build/`taskkill`（`Integration Pass 1` 在跑 GUI）；仅 `blood check` 与 `blood test -k snap_layout`。
