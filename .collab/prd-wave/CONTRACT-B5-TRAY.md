# CONTRACT-B5-TRAY — 真实托盘图标位图 + 右键菜单转发 + 稳定性（D-03 / X-09 / M6）

工作树：`TryWorld2026/b5-tray-plus`（branched from `main@4d6e933`, docs-only commits on top of `7886c88`）
归属文件（本次只改这些）：
- `win/tray_host.cpp`（改）
- `win/content.cpp`（**仅文件末尾追加**，未动任何既有函数）
- `src/tray_host_bridge.blood`（加 FFI 声明）
- `src/tray.blood`（加纯函数 `kind_supports_icon` / `kind_label` + 1 条测试；原有 11 条测试未动）
- `src/panel_tray.blood`（加 `draw2` / `draw_cell_icon` / 纯函数 + 5 条测试；原 `draw` 与 6 条测试未动）
- `tools/tray_probe.cpp`（`list` 输出加 `hicon=`，新子命令 `invoke-right <i>`）
- `tools/verify-tray.py`（保留原 20 项断言，新增 9 项 = 29 项；编译加 `-lgdi32`）

未改：`package.blood`、`src/main.blood`、`win/native.h`、`tools/tray_fixture.cpp`。

---

## 1. 新增 C ABI（`win/tray_host.cpp` / `win/content.cpp`）

| 导出 | 签名 | 语义 |
|---|---|---|
| `tb_tray_hicon` | `int64_t tb_tray_hicon(int32_t i)` | 返回缓存槽 `i` 的 `HICON` 地址整数（与 `tb_l_hicon` 同约定）；越界 / 截图无有效像素时返回 `0`。HICON 归 host 缓存所有，每次 `refresh()` 会 `DestroyIcon` 重建，调用方不得释放。 |
| `tb_tray_icon_gen` | `int32_t tb_tray_icon_gen(void)` | 每次 `tb_tray_refresh()` 自增（含 UIA 不可用的早退路径），供 `content.cpp` 位图缓存判断 HICON 句柄可能被销毁/复用。 |
| `tb_tray_invoke_right` | `int32_t tb_tray_invoke_right(int32_t i)` | 右键激活：`GetCursorPos` 保存光标 → `SetCursorPos` 到图标屏幕中心 → `mouse_event(RIGHTDOWN/UP)` → 等 60ms（溢出 80ms）→ 恢复光标。`1` 成功发送，`0` 非法索引 / 找不到目标 / 光标移动失败。 |
| `tb_tray_icon` | `void tb_tray_icon(int32_t index, float cx, float cy, float size)`（`win/content.cpp` 末尾） | 把 `tb_tray_hicon(index)` 画到 `(cx, cy)` 所在面板 surface（窗口 DIP，`size` 为正方形边长）。无图标/点不在 surface 时安全 no-op（void；调用方先查 `hicon(i) != 0`）。 |

`src/tray_host_bridge.blood`（服务名 `tidebar.bridge_tray.Native` 不变，`main.blood` 已 provide）新增：

```blood
fn invoke_right(i: i32) -> i32 = "tb_tray_invoke_right";
fn hicon(i: i32) -> i64 = "tb_tray_hicon";
fn icon(i: i32, cx: f32, cy: f32, size: f32) = "tb_tray_icon";
```

`tb_tray_icon_gen` 只在 C++ 内部使用（`content.cpp` 声明），不暴露到 Blood。

---

## 2. 真实图标提取方式（零注入）

- **时机**：`tb_tray_refresh()` 内。可见托盘按钮（kind 1/2）在枚举后立即截图（任务栏常显）；溢出图标（kind 0）在 flyout 经 `wait_overflow_settled()` 稳定后、`Sleep(25)` 等最后一帧合成、`scan_overflow` 之后、**关闭 flyout 之前**截图。
- **裁剪**：以每个 icon 的 UIA `rect` 中心裁一个物理像素正方形，边长 `min(rect.w, rect.h, 36)`（溢出 cell 60×60 → 36×36；可见按钮 36–81×48 → 36×36，宽度不足 36 的按钮按实际宽；中心 24×24 图标完整包含在圆内）。超出虚拟屏（`SM_XVIRTUALSCREEN` 等）直接放弃。
- **像素读取**：`GetDC(NULL)` + `CreateCompatibleDC` + 32bpp top-down `CreateDIBSection` + `BitBlt(SRCCOPY)`（屏幕 DC 不含鼠标指针；不向 Explorer 注入/挂钩任何东西）。
- **有效性判定**：把像素量化为 5-bit RGB 桶，少于 3 个不同桶视为纯单色/空 cell（隐藏任务栏、空区），`icon = nullptr` → UI 走首字母圆标。全透明画面同样得到单一桶。
- **合成 HICON**：保留截图 RGB；写入圆形 alpha（核心不透明，约 1.5px 羽化边，四角透明）+ 与 alpha 一致的 1bpp mask（alpha<128 为透明位），`CreateIconIndirect` 得到 32bpp HICON；`DestroyIcon` 旧句柄在每次 `refresh()` 开头统一释放（进程退出由 OS 回收）。
- **绘制**：`panel_tray.draw2` 每格 `Native.hicon(idx)`，非 0 时画 `icon_base_radius` 圆形柔底（同色系低 alpha）+ `Native.icon(idx, cx, cy, icon_size)`（60 DIP cell → 30 DIP，56 DIP dense cell → 28 DIP，圆心 y=23，位于 40 DIP 标签行上方）；`hicon == 0` 或 kind 未知时保持原字母圆标。
- **缓存**：`content.cpp` 末尾 `g_trayIconBitmap[64]` / `g_trayIconHandle[64]` / `g_trayIconGen` / `g_trayIconDc`；`tb_tray_icon_gen()` 变化或 D2D context 变化时整表重置，复用 `create_icon_bitmap()`（alpha 优先，alpha 被 GDI 丢弃时自动退化到 1bpp mask）。

### 已知限制（诚实标注）
- 截图是「Explorer 任务栏/溢出 flyout 的真实屏幕像素」，含约 6px flyout 底色环（被圆形 alpha 收成圆片）；不是从应用资源提取的原始 32×32 多尺寸图标，缩放到 30 DIP 由 D2D 双线性插值。
- 隐藏任务栏 / 自动隐藏 / 图标被其它窗口遮挡 / 进程非 DPI-aware 时可能截到纯色 → `hicon = 0`，自动降级字母标；不会崩。
- 时钟等宽按钮（54×48）中心 36×36 裁剪可能只截到部分文字；属可接受近似（测试只断言 `icons_ok > 0`、可见系统按钮至少 1 个 HICON、fixture 溢出图标有 HICON）。
- 每次 `refresh()` 多 ~25ms（flyout 已开时）与几次 GDI 读屏，仍在 ~0.8s 冷刷新量级内。
- 仅 `refresh()` 时重建；Explorer 重启后需重新 open 面板（`cmd 290` 本来每次打开都会 refresh）。

---

## 3. 右键转发机制（`tb_tray_invoke_right`）

- **可见区按钮（kind 1/2）**：重新 `tray_elements()` 按缓存 rect（±1px）或左→右序号匹配当前元素，取其当前 rect 中心；临时移光标 → `mouse_event` 右键 down/up → 等 60ms → 恢复光标。
- **溢出图标（kind 0）**：若 flyout 关着先 `overflow_open_impl` + `wait_overflow_settled`；`find_overflow_target(pos, name)` 取当前元素 rect（失败回退缓存 rect；找不到目标时会关闭自己打开的 flyout 并返回 0）；移光标到中心 → 右键 → 等 80ms → 恢复光标；**成功时不主动关 flyout**（右键菜单由 owner 弹出；fixture 不弹菜单，由测试清理 `Esc` + `close-overflow`）。真实应用中点别处/菜单关闭后 Explorer 自动收 flyout。
- **为何用鼠标事件**：UIA 对第三方溢出按钮只提供 `Invoke`（左键语义），没有右键 pattern；跨进程 `PostMessage` 对 XAML island 不可靠。因此采用受控、短暂的 `SetCursorPos` + `mouse_event`，每次调用结束都恢复原光标位置。
- **限制**：需要进程处于可注入输入的桌面会话（非 Elevated/UAC 隔离的普通桌面；锁屏/安全桌面会失败返回 0）；调用期间（约 100ms）光标短暂跳到图标中心，务必仅在用户主动右键时调用，不要在 hover/frame 里调用；桌面被别的 GUI 验证/自动化占用时不要跑（光标会争用）。

### probe / verify
- `tools/tray_probe.cpp`：`list` 每行新增 ` hicon=0|1`（在 `name=` 之前），并输出 `icons_ok=` / `icons_sys_ok=` / `icons_overflow_ok=` / `invalid_hicon=`；新子命令 `invoke-right <i>` 输出 `invoke-right i=<i> result=<0|1> ms=<n> visible=<0|1>`。
- `tools/verify-tray.py`：原 20 项断言名称与顺序全部保留；新增 9 项：
  1. `real tray icon HICONs extracted from screen pixels (icons_ok > 0)`
  2. `fixture overflow icon carries extracted icon pixels (hicon=1)`
  3. `visible taskbar buttons also yield real icon pixels (sys_ok >= 1)`
  4. `tb_tray_hicon boundary probes fail cleanly (0 for -1 and count)`
  5. `panel_tray real-icon API surface present (pure code check)`
  6. `tb_tray_invoke_right(fixture) -> result=1`
  7. `fixture received a real context-menu callback (WM_CONTEXTMENU / WM_RBUTTON*)`
  8. `cursor restored after right-click`
  9. `overflow flyout hidden after right-click cleanup (Esc + close-overflow)`
- 预期结果：`29/29`（`RESULT: PASS (29/29 checks passed)`）。脚本不启动 `tidebar.exe`，只编译 `tools/tray_fixture.cpp` 与 `tools/tray_probe.cpp + win/tray_host.cpp`（链接参数已加 `-lgdi32`）；整个脚本约 8–12 秒。
- **注意**：`verify-tray.py` 第 5b 步会打开溢出 flyout 并短暂移动光标（<1 秒后恢复），随后 `keybd_event(Esc)` + `close-overflow` 清理；请在**安静桌面**运行，不要与其它 GUI 验证/演示并行。

---

## 4. `panel_tray` API 差异与 `main.blood` 接入片段

### 4.1 旧 `draw`（未变）
```blood
pub fn draw(px: f32, py: f32, p: tidebar.palette.Palette, names: Vec<str>, kinds: Vec<i32>,
            order: Vec<i32>, sel: i32, hover: i32, avail: bool)
    needs { tidebar.bridge.Win, std.mem.Arena }
```
行为与基线完全一致（字母圆标 + 原 footer 文案），不需要新 capability；callers 无需改动即可继续编译。

### 4.2 新 `draw2`
```blood
pub fn draw2(px: f32, py: f32, p: tidebar.palette.Palette, names: Vec<str>, kinds: Vec<i32>,
             order: Vec<i32>, sel: i32, hover: i32, avail: bool)
    needs { tidebar.bridge_tray.Native, tidebar.bridge.Win, std.mem.Arena }
```
与 `draw` 同参数同布局；有 HICON 的 cell 画真实图标（圆形柔底 `icon_base_radius(l)` = 16/15 DIP + `icon_draw_size(l)` = 30/28 DIP），无 HICON / kind 未知回退字母圆标；footer 提示改为 `"点击图标激活 · 右键菜单 · Esc 关闭"`。

### 4.3 `main.blood` 精确替换（3 处）

**（1）`src/main.blood:3275-3277`（`pan_vis == 10` 绘制分支）** — 把 `draw` 换成 `draw2`：
```blood
                } else if pan_vis == 10 {
                    tidebar.panel_tray.draw2(pf_vis.rect.x, pf_vis.rect.y, p, tr_names, tr_kinds, tr_order,
                                             tr_sel, tr_hover, tr_avail)
```
无需改 `needs`：该调用位于 `run_app()`（`src/main.blood:1073`），其 `needs` 已包含 `tidebar.bridge_tray.Native`。（`main()` 已 provide 该 service。）

**（2）`src/main.blood:2411-2424`（`panel_id == 10` 的鼠标分支）** — 在 `ev.kind == 1 && in_panel` 之后追加右键分支：
```blood
                    } else if ev.kind == 1 && in_panel {
                        let th = tidebar.panel_tray.hit(tr_n, ev.x - pf_ev.rect.x, ev.y - pf_ev.rect.y)
                        if th == tidebar.panel_tray.ID_CLOSE {
                            sm_close = true
                        } else if th >= 0 && th.to_u64() < tr_order.len() {
                            let idx = tr_order[th.to_u64()]
                            // Hide Tidebar's own panel first so Explorer's flyout does not fight
                            // it for focus; invoke blocks ~0.6 s while the flyout settles.
                            panel_id = 0
                            tidebar.bridge.Win.set_key_mode(0)
                            let _ = tidebar.bridge_tray.Native.invoke(idx)
                            repaint = true
                        }
                    } else if ev.kind == tidebar.panel_tray.EV_RIGHT_CLICK && in_panel {
                        // B5: right-click forwards a real WM_CONTEXTMENU to the tray icon owner.
                        // right_icon_index() returns -1 for chrome / gaps / the close button.
                        let th = tidebar.panel_tray.hit(tr_n, ev.x - pf_ev.rect.x, ev.y - pf_ev.rect.y)
                        let ridx = tidebar.panel_tray.right_icon_index(tr_order, th)
                        if ridx >= 0 {
                            // Close Tidebar's panel first so Explorer's overflow flyout / the
                            // owner's menu does not fight it for focus; the host briefly moves
                            // the cursor to the icon, right-clicks and restores it.
                            panel_id = 0
                            tidebar.bridge.Win.set_key_mode(0)
                            let _ = tidebar.bridge_tray.Native.invoke_right(ridx)
                            repaint = true
                        }
                    }
```
说明：`ev.kind == 7` 即 `WM_RBUTTONUP`（`win/input.cpp:53-55` 的 `push_event(7, ...)`）；`EV_RIGHT_CLICK` 常量就是 `7`，语义更清楚。若右键落在面板覆盖到的 dock 区域，上游 `ev.kind == 7` 的 dock 菜单分支（`src/main.blood:1791`）可能先命中 dock `hit`；现有 popup 面板与 dock 不重叠（左右键路径都如此），正常使用不会触发；如未来面板与 dock 重叠，需在 dock 分支加 `panel_id == 0` 前置条件（本次不改 `main.blood`）。

**（3）`open cmd 290`（`src/main.blood:2082`）** — 无需改动。`refresh()` 现在顺带截取图标；`tr_names/tr_kinds/tr_order` 结构不变，图标按 host cache index 即 `tr_order[s]` 索引，与现有映射一致。`refresh()` 冷耗时约 +25ms。

### 4.4 `panel_tray` 新增纯函数（可用于主程序/测试）
```blood
pub const EV_RIGHT_CLICK: i32 = 7
pub const ACT_NONE: i32 = 0
pub const ACT_CLOSE: i32 = 1
pub const ACT_INVOKE_RIGHT: i32 = 2
pub fn slot_cache_index(order: Vec<i32>, slot: i32) -> i32                 // 显示槽 -> host 索引 / -1
pub fn slot_icon_intent(order: Vec<i32>, kinds: Vec<i32>, slot: i32, hicon: i64) -> i32 // 1 画真图 / 0 字母 / -1 无格
pub fn icon_draw_size(l: tidebar.tray.Layout) -> f32                     // 30 / 28
pub fn icon_base_radius(l: tidebar.tray.Layout) -> f32                   // 16 / 15
pub fn cell_icon_rect(l: tidebar.tray.Layout, s: i32) -> tidebar.tray.Rect
pub fn right_action(hit_id: i32) -> i32                                   // ID_CLOSE->1, 0..15->2, 其它->0
pub fn right_icon_index(order: Vec<i32>, hit_id: i32) -> i32              // 右键 -> invoke_right 的 host 索引 / -1
```
`src/tray.blood` 新增：`kind_supports_icon(kind) -> bool`、`kind_label(kind) -> str`（"溢出"/"系统"/"固定"/"未知"）。

---

## 5. 本工作树验证结果（2026-12-29）

按协调者防冲突指令（Hub 正在独占桌面跑 Tidebar GUI 验证），本工作树**未运行**完整 `verify-tray.py`（不弹 Explorer flyout、不移动鼠标），运行了：
- `blood check` → `ok: check`
- `blood test -k tray` → `23/23`（原 17 + 新增 6：`tray` 1 条、`panel_tray` 5 条）
- `blood test -k panel_tray` → `11/11`
- 全量 `blood test` → `488/488`（`ok listed=0 picked=488 executed=488 passed=488 failed=0`）
- 独立 C++ 编译：`clang++ -std=c++20 -O2 -Wall -Wextra -c win/tray_host.cpp`（0 warning）与 `-c win/content.cpp -Iwin`（0 warning）；`tray_probe.cpp + win/tray_host.cpp -lole32 -loleaut32 -luuid -luser32 -lgdi32` 链接成功；`tray_probe.exe avail` → `avail=1`（唯一运行的 probe 子命令，不弹 flyout、不动光标）
- `blood build -o D:/18225/Temp/tidebar_b5_build.exe` → `ok: built tidebar.main.main`（仅编译链接，**未运行**；验证 Blood 工具链下 `tray_host.cpp` + `content.cpp` 全量链接通过）
- **只读截图路径实测**（临时 harness 包含 `tray_host.cpp`，只读 BitBlt 当前屏幕上的可见任务栏按钮 rect；不开 flyout、不动光标）：本机 7 个可见按钮 7/7 得到 36×36（显示桌面 18×18）HICON，`GetIconInfo`+`GetDIBits` 回读 alpha/像素均非零（36×36：alpha_nz=1020、rgb_nz=1296），证明 `capture_icon` 全链路在本机可用；因此 `sys_ok >= 1` 与 `icons_ok > 0` 断言有真实依据。溢出 cell 路径（同函数、同尺寸 36×36）待在安静桌面由 `verify-tray.py` 实测。
- `python -m py_compile tools/verify-tray.py` 通过；`parse_icons` / `parse_kv` 已用样例输出做离线自测通过。

**待 lead 在安静桌面执行**（合并后统一跑）：
```
python tools/verify-tray.py        # 预期 RESULT: PASS (29/29 checks passed)，<15s
```
如 `invoke-right` 的 `WM_CONTEXTMENU` 断言未通过，优先检查：① 当前是否真有 `Shell_TrayWnd` 可见任务栏与溢出 flyout（`avail=1`）；② fixture 图标是否在溢出（`kind=0`）；③ 桌面是否被其他 GUI 验证占用抢占光标/焦点。可单独调试：`tray_probe.exe list` 看 `icons_ok`/`hicon=`，再 `tray_probe.exe invoke-right <fixture_idx>` 后看 fixture 日志是否出现 `callback event=WM_CONTEXTMENU`。
