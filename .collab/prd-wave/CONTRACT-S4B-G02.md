# CONTRACT-S4B-G02 — PRD G-02：UI Automation Provider（win/uia.cpp）+ 键盘焦点环模型（kbd_nav）

S4b 交付（全部**新建**文件；未改任何现有文件；基线 `main` @ `51540cc`，S4 已合入）：

| 文件 | 说明 |
|---|---|
| `win/uia.cpp` | 独立 C++20 TU（不 include native.h）的 UIA Provider：`IRawElementProviderSimple` + `IRawElementProviderFragment` + `IRawElementProviderFragmentRoot` + `IInvokeProvider` / `IValueProvider` / `IToggleProvider` / `ISelectionItemProvider`，导出 `tb_uia_*` |
| `src/uia_bridge.blood` | namespace `tidebar.bridge_uia`，`extern service Native`（7 个函数） |
| `src/uia_tree.blood` | namespace `tidebar.uia_tree`：节点表模型、`pack_nodes`、`decode_action`、朗读标签 + 12 条单测 |
| `src/kbd_nav.blood` | namespace `tidebar.kbd_nav`：全键盘焦点环模型（Tab/Shift+Tab、方向键、Home/End/PgUp/PgDn、Enter/Space/Esc、鼠标隐环、焦点框几何）+ 15 条单测 |
| `tools/uia_host_fixture.cpp` | 独立探针窗口（类 `TidebarUiaFixture`，WS_EX_NOACTIVATE｜WS_EX_TOOLWINDOW，右下角，不抢前台），内置 4 个节点，跑 ≤30 s 或 WM_CLOSE 退出 |
| `tools/verify-uia.py` | **真实 .NET `System.Windows.Automation` 黑盒验证**（编译 fixture → 启动 → PowerShell UIAutomationClient 查询/读值/Invoke/SetValue/Toggle/SetFocus → 断言 → WM_CLOSE） |

验证结果（本工作树，最后一次代码改动后）：

- `blood check` → **ok**
- `blood test -k uia_tree` → **12/12**；`blood test -k kbd_nav` → **15/15**；全量 `blood test` → **644/644**（含本任务 27 条新增；补丁预演副本 643/643 —— 副本拷贝于第 12 条 uia_tree 测试加入之前）
- `python tools/verify-uia.py` → **PASS 27/27**（日志：`docs/verify/m2/verify-uia.log`），真实 .NET UIA 断言摘要见 §6
- 契约第 3 节补丁已在仓库外隔离副本（`chat-scratch/.../s4b-check4`）逐条贴入：`blood check` **ok**、全量 `blood test` **643/643**；补丁后的 `win/comp_host.cpp` 单独用 `cl /std:c++20 /O2 /DNDEBUG /DWINRT_LEAN_AND_MEAN /utf-8 /EHsc /c` 编译 **通过**（0 error / 0 warning）；`win/uia.cpp` 用 Blood 同款链接模型（`/NODEFAULTLIB:msvcprt` + 静态 `libvcruntime.lib`）做了独立链接探针 **通过**（无未解析 STL 符号）

---

## 1. 设计（单向推送 + 拉取动作队列，C++ 不调 Blood）

```
Blood（main.blood 每 ~400 ms）
  uia_tree 构造当前可见交互节点 → pack_nodes() → UTF-8 行文本
        │ bridge_uia.Native.set_nodes(ptr_addr, byte_len)     （一次推送替换整棵树）
        ▼
win/uia.cpp  ── WM_GETOBJECT (lParam == UiaRootObjectId) ──▶ 返回 root provider
        │  IRawElementProviderSimple/Fragment 树 + 4 个 Pattern
        ▼
Windows UIA core ──▶ 讲述人 / NVDA / .NET System.Windows.Automation 客户端
        │  Invoke() / SetValue() / Toggle() / Select()  写动作队列；(旧)set_nodes 触发结构变更事件
        ▼
Blood 主循环：bridge_uia.Native.take_action() → uia_tree.decode_action() → 执行（点击槽位 / 调音量 / 切专注…）
```

### 1.1 节点表行格式（`uia_tree.pack_nodes` ↔ `win/uia.cpp` 解析）

每行一个节点，`\n` 结尾，`\t` 分隔 12 列：

```
node_id \t parent_id \t ctype \t name \t value \t x \t y \t w \t h \t flags \t toggle \t selected
```

- `parent_id = 0` → 挂在窗口根下；其它值 → 挂到同表内该 `node_id` 节点下（可嵌套多级）。
- `name` / `value` 由 `uia_tree.sanitize` 清洗（tab/换行/控制字符 → 空格），绝不可能破坏行分帧。
- **坐标是窗口本地 DIP**（与 `draw` 同一坐标系）；`pack_nodes(nodes, ox, oy)` 四舍五入到整数 DIP 并加视图偏移（bar 用 `0, 0`，面板用 `panel_frame.rect.x/y`）。C++ 侧换算成 UIA 屏幕坐标：`screen = windowOrigin + dip * (GetDpiForWindow(hwnd)/96)`，其中 `windowOrigin` 默认取自 `GetWindowRect(attach 的 hwnd)`（窗口拖动自动跟随），`tb_uia_set_origin` 可显式覆盖。Tidebar 进程是 per-monitor-v2 DPI aware → 自动得到真实物理像素；探针 fixture 是 DPI-unaware → scale=1，UIA 客户端按系统缩放自动换算（实测 150% 下 BoundingRectangle 均落在窗口屏幕 rect 内）。

### 1.2 常量表（两侧必须一致；`uia_tree.blood` 与 `win/uia.cpp` 顶部均已固化并测试）

| ctype | 含义 | UIA ControlType | 默认 flags 的 Pattern |
|---|---|---|---|
| 1 | Button | Button (50000) | Invoke |
| 2 | ListItem | ListItem (50007) | SelectionItem + Invoke |
| 3 | MenuItem | MenuItem (50011) | Invoke |
| 4 | Slider | Slider (50015) | Value（+ SelectionItem 可选） |
| 5 | Edit | Edit (50004) | Value |
| 6 | ToggleButton | Button (50000)（UIA 无 ToggleButton 类型，同 WinUI） | Toggle |
| 7 | Text | Text (50020) | — |
| 8 | CheckBox | CheckBox (50002) | Toggle |

`flags` 位：`1` IsEnabled/IsKeyboardFocusable、`2` IValueProvider、`4` IToggleProvider、`8` ISelectionItemProvider、`16` IInvokeProvider。
（`GetPatternProvider` 与 `QueryInterface` 都按 flags 位决定暴露哪些 Pattern 接口。）

动作编码：`i64 = (kind << 32) | (node_id & 0xFFFFFFFF)`，`0` = 队列空。

| kind | 常量 | 触发方式 | 宿主动作 |
|---|---|---|---|
| 1 | `ACT_INVOKE` | `IInvokeProvider.Invoke()`（+ `UiaRaiseAutomationEvent(Invoke_InvokedEventId)`） | 执行按钮点击 |
| 2 | `ACT_SET_VALUE` | `IValueProvider.SetValue(str)`（+ PropertyChanged `ValueValue`）；值经 `take_value()` 读取 | 应用数值（如音量） |
| 3 | `ACT_TOGGLE` | `IToggleProvider.Toggle()`（+ PropertyChanged `ToggleState`） | 翻转开关 |
| 4 | `ACT_SELECT` | `ISelectionItemProvider.Select()`（+ `ElementSelected` 事件） | 选中项 |

另外 `tb_uia_set_focus(node_id)`（Blood 键盘焦点环移动时调用）会：记录焦点节点（`HasKeyboardFocus` 属性变为 true）+ `UiaRaiseAutomationEvent(AutomationFocusChangedEventId)`；`Basic` 属性 `Name / ControlType / AutomationId("tb-<id>") / IsEnabled / IsKeyboardFocusable / HasKeyboardFocus / IsControlElement / IsContentElement / IsOffscreen / Value / ToggleState / IsSelected` 均通过 `GetPropertyValue` 暴露（`AutomationId` 方便黑盒脚本稳定定位）。

`tb_uia_set_nodes` 每次替换整棵树后对 root 发 `UiaRaiseStructureChangedEvent(StructureChangeType_ChildrenInvalidated)`；旧 provider 对象若仍被 UIA 持有则由 COM 引用计数保活（旧节点被摘除后导航返回空，不悬空）。

线程：所有导出与 UIA 回调由递归 `CRITICAL_SECTION` 串行化；`UiaProvider` 树/动作队列只在 UI 线程写入，UIA RPC 线程安全读取；`tb_uia_shutdown` 在 `tb_close` 里释放。

---

## 2. 模块 API（`tidebar.uia_tree` / `tidebar.bridge_uia` / `tidebar.kbd_nav`）

### 2.1 `tidebar.uia_tree`（纯函数，无 FFI）

```blood
pub const CT_BUTTON..CT_CHECKBOX : i32 = 1..8 ;  pub const FL_FOCUSABLE=1, FL_VALUE=2, FL_TOGGLE=4, FL_SELECT=8, FL_INVOKE=16
pub const ACT_NONE=0, ACT_INVOKE=1, ACT_SET_VALUE=2, ACT_TOGGLE=3, ACT_SELECT=4 ;  pub const ROOT_ID: i32 = 0
pub struct Node { id, parent, ctype, name: str, value: str, x, y, w, h: f32, flags, toggle, selected: i32 }
pub fn node_new(id,parent,ctype,move name,move value,x,y,w,h,flags,toggle,selected) -> Node
pub fn btn(id,parent,move name,x,y,w,h) -> Node            // Button + Invoke
pub fn slider(id,parent,move name,move value,x,y,w,h) -> Node   // Slider + Value + Select
pub fn toggle_btn(id,parent,move name,on: bool,x,y,w,h) -> Node // ToggleButton + Toggle
pub fn checkbox(id,parent,move name,on,x,y,w,h) -> Node
pub fn list_item(id,parent,move name,selected: bool,x,y,w,h) -> Node  // ListItem + Select + Invoke
pub fn menu_item(id,parent,move name,x,y,w,h) -> Node
pub fn edit(id,parent,move name,move value,x,y,w,h) -> Node
pub fn text_node(id,parent,move name,x,y,w,h) -> Node       // Text, 不可聚焦
pub fn label_slot(name: str, windows: i32, running: bool) -> str   // "记事本，3 个窗口，运行中"
pub fn label_clock(mins: i32) -> str      // "时钟 09:41"
pub fn label_volume(pct: i32) -> str      // "音量 42%"（0..100 夹紧）
pub fn label_cpu(pct: i32) -> str         // "CPU 占用 42%"
pub fn pct_text(pct: i32) -> str          // "42%"
pub fn sanitize(s: str) -> str
pub fn round_px(v: f32) -> i32
pub fn pack_line(n: Node, ox: f32, oy: f32) -> str
pub fn pack_nodes(nodes: Vec<Node>, ox: f32, oy: f32) -> str
pub fn encode_action(kind: i32, node_id: i32) -> i64
pub fn decode_action(ev: i64) -> (i32, i32)   // 0 -> (0, 0)
pub fn parse_set_value(s: str) -> i32         // "75" / "75%" / " 75 " -> 75（0..100）；无数字 -> -1
```

### 2.2 `tidebar.bridge_uia.Native`

```blood
fn attach_hwnd(hwnd_addr: u64)                        // tb_uia_attach_hwnd（通常 comp_host 在 tb_init 里调）
fn set_origin(left_px: i32, top_px: i32)              // tb_uia_set_origin（覆盖 GetWindowRect 原点；一般不用）
fn set_nodes(ptr_addr: u64, byte_len: u64) -> i32     // tb_uia_set_nodes → 接受节点数 / -1
fn node_count() -> i32                                // tb_uia_node_count
fn take_action() -> i64                               // tb_uia_take_action → 打包动作 / 0
fn take_value(mut out: [u8]) -> i32                   // tb_uia_take_value（SET_VALUE 的 UTF-8，返回全长）
fn set_focus(node_id: i32) -> i32                     // tb_uia_set_focus（0 清焦点）
fn shutdown()                                         // tb_uia_shutdown
```

### 2.3 `tidebar.kbd_nav`（PRD G-02 全键盘焦点环，纯函数）

```blood
pub const ACT_NONE=0, ACT_ACTIVATE=1, ACT_CLOSE=2, ACT_MOVE=3, ACT_NAV=4
pub const VK_TAB=9, VK_RETURN=13, VK_ESCAPE=27, VK_SPACE=32, VK_PRIOR=33, VK_NEXT=34,
           VK_END=35, VK_HOME=36, VK_LEFT=37, VK_UP=38, VK_RIGHT=39, VK_DOWN=40
pub const PAGE_STEP: i32 = 5 ;  pub const FOCUS_RING_PAD: f32 = 2.0 ;  pub const FOCUS_RING_R_MAX: f32 = 14.0
pub struct FocusRing { ids: Vec<i32>, cur: i32, visible: bool }   // cur 为下标，-1 = 无焦点
pub fn ring_new() -> FocusRing
pub fn ring_with(move ids: Vec<i32>) -> FocusRing
pub fn ring_set_ids(mut r: FocusRing, move ids: Vec<i32>)   // 保留仍在表内的焦点，否则夹紧/清空
pub fn ring_reset(mut r: FocusRing)                         // cur=-1, visible=false（Esc/关面板）
pub fn ring_count(r) -> i32 ; ring_visible(r) -> bool ; ring_index(r) -> i32 ; current_id(r) -> i32
pub fn focus_node(mut r: FocusRing, id: i32) -> i32         // 点击/选中把焦点放到 id；返回下标或 -1
pub fn tab_next(mut r: FocusRing, shift: bool) -> i32       // 循环；无焦点时正向→首项、Shift→末项；显示环
pub fn arrow_move(mut r: FocusRing, dx: i32, dy: i32) -> i32 // dx 优先；非零 step 循环；纵向传 dy=±列数；显示环
pub fn page_move(mut r: FocusRing, vk: i32) -> i32          // Home/End/PageUp/PageDown 夹紧；显示环
pub fn mouse_move(mut r: FocusRing) -> i32                  // 隐藏焦点环、保留焦点（PRD 明确要求）
pub fn keyboard_activity(mut r: FocusRing) -> i32           // 任何键盘活动重新显示焦点环
pub fn activate_key(vk: i32) -> i32                         // Enter/Space→1；Esc→2；Tab→3；方向/Home/End/PgUp/PgDn→4；其它→0
pub fn action_id(r: FocusRing, vk: i32) -> i32              // Enter/Space 时返回 current_id，否则 -1
pub fn focus_ring_rect(x, y, w, h) -> Rect {x,y,w,h,r}      // 高对比焦点框：外扩 2 DIP，r = min(min(w,h)/2, 14) + 2
```

宿主画焦点环：`let fr = kbd_nav.focus_ring_rect(node_x, node_y, node_w, node_h)` 后用 `tidebar.draw.rrs(fr.x, fr.y, fr.w, fr.h, fr.r, 2.0, p.accent)`（2 DIP accent 高对比描边）；鼠标 `ev.kind == 3` 时调 `mouse_move` 隐环，键盘事件（`ev.kind == 8`，`ev.pad` 即 VK）调 `keyboard_activity` 显环。

---

## 3. 接线补丁（全部在仓库外副本预演通过）

### 3.1 `package.blood`

```diff
-                "win/draw_img.cpp", "win/tray_host.cpp",
-                "win/notify_host.cpp"]
+                "win/draw_img.cpp", "win/tray_host.cpp",
+                "win/notify_host.cpp", "win/uia.cpp"]
-            libs: [..., "imm32", "libvcruntime"]
+            libs: [..., "imm32", "libvcruntime", "uiautomationcore"]
```

`uiautomationcore` 提供 `UiaReturnRawElementProvider` / `UiaHostProviderFromHwnd` / `UiaRaiseAutomationEvent` / `UiaRaiseAutomationPropertyChangedEvent` / `UiaRaiseStructureChangedEvent` / `UiaGetReservedNotSupportedValue` 的导入库（在本机 Win11 SDK `10.0.26100.0` 实测可链接）。
**静态 CRT 兼容**：`win/uia.cpp` 不使用 `std::to_wstring` / `<locale>` / `<deque>` / `std::stoi`（避免拉 `msvcprt`）；只用 `<string> <vector> <new> <utility>` 的内联 STL + `libvcruntime`（`new (std::nothrow)`/EH）+ `ole32/oleaut32`（`SysAllocString`/`SafeArray`/`Variant*`）+ `user32` + `uiautomationcore`。已用与 Tidebar 相同的链接模型（`/NODEFAULTLIB:msvcprt /NODEFAULTLIB:vcruntime /DEFAULTLIB:libvcruntime.lib`）独立链接探针通过，无未解析符号；`comp_host.cpp` 里现成的 `crtimpl_xlength_error` / `__std_find_*` shim 仍覆盖 STL 头可能发出的内部符号。

### 3.2 `win/comp_host.cpp`（4 处）

**(a) 头文件**（在第 41 行 `#include <objbase.h>` 之后）：

```cpp
#include <objbase.h>
#include <UIAutomationCore.h>
#include <UIAutomationCoreApi.h>
```

**(b) 声明 `win/uia.cpp` 的 C 导出**（放进文件顶部现有的 `extern "C" { ... }` 块，`CreateDispatcherQueueController` 声明之后）：

```cpp
extern "C" {
struct TbDqOpts { unsigned long dwSize; int threadType; int apartmentType; };
__declspec(dllimport) long __stdcall CreateDispatcherQueueController(TbDqOpts, void**);
// G-02: UI Automation provider bridge (win/uia.cpp). tb_uia_provider returns the root
// IRawElementProviderSimple with an added reference; release it after UiaReturnRawElementProvider.
void tb_uia_attach_hwnd(uint64_t hwnd_addr);
void tb_uia_shutdown(void);
void* tb_uia_provider(void);
}
```

**(c) `GlassWndProc` 的 `WM_GETOBJECT`**（插在 `switch (msg) {` 之后第一个 `case WM_NCHITTEST:` 之前；**不要**加进 `ShadowWndProc`）：

```cpp
    switch (msg) {
        case WM_GETOBJECT: {
            // G-02: UI Automation root for this custom-drawn window. WM_GETOBJECT carries the
            // object id in lParam; UIA root requests arrive as (LONG)lParam == UiaRootObjectId.
            if (static_cast<LONG>(lp) == static_cast<LONG>(UiaRootObjectId)) {
                auto* prov = static_cast<IRawElementProviderSimple*>(tb_uia_provider());
                if (prov) {
                    const LRESULT r = UiaReturnRawElementProvider(hwnd, wp, lp, prov);
                    prov->Release();
                    return r;
                }
            }
            break;
        }
        case WM_NCHITTEST: {
            if (!g_open) return HTTRANSPARENT;
```

> 关键：`WM_GETOBJECT` 的 `wParam` = client id，`lParam` = object id；UIA 根请求是 `(LONG)lParam == UiaRootObjectId`（`UIAutomationCoreApi.h` 里定义为 `-25`，即 `0xFFFFFFE7`）。`tb_uia_provider()` 返回带 +1 引用的 root，`UiaReturnRawElementProvider` 之后再 `Release()`（标准 provider 生命周期写法，不泄漏不重复释放）。

**(d) 生命周期**：`tb_init` 里 `g_hwnd` 创建成功后（`if (!g_hwnd) { ... fail_tb_init(-8); }` 下一行）：

```cpp
        tb_uia_attach_hwnd(static_cast<uint64_t>(reinterpret_cast<uintptr_t>(g_hwnd)));
```

`tb_close` 开头（`g_open = false;` 之后）：

```cpp
    tb_uia_shutdown();
```

（`attach_hwnd` 之后 provider 的 BoundingRectangle 原点自动跟随 `GetWindowRect(g_hwnd)`，窗口拖动 / 位置切换无需再同步；DPI 变化时 `GetDpiForWindow` 自动重取。）

### 3.3 `src/main.blood`（provide + needs + 状态 + 发布/轮询块）

**(a) `main()` 顶层 `provide`** 追加 `tidebar.bridge_uia.Native`（最内层包裹 `return run_app()`）：

```blood
                                                            provide { tidebar.bridge_notify.Native } {
                                                                provide { tidebar.bridge_uia.Native } {
                                                                    return run_app()
                                                                }
                                                            }
```

**(b) `run_app` 的 `needs`** 末尾追加 `, tidebar.bridge_uia.Native`：

```blood
priv fn run_app() -> u8 needs { tidebar.bridge.Win, std.sys.Env, std.mem.Arena, std.sys.Fs, tidebar.bridge_launcher.Native, tidebar.bridge_keys.Native, tidebar.bridge_clip.Native, tidebar.bridge_sysext.Native, tidebar.bridge_media.Native, tidebar.bridge_img.Native, tidebar.bridge_shot.Native, tidebar.bridge_wp.Native, tidebar.bridge_surv.Native, tidebar.bridge_sw.Native, tidebar.bridge_tray.Native, tidebar.bridge_notify.Native, tidebar.bridge_uia.Native } {
```

**(c) 状态变量**（`run_app` 状态区，`let sh_hist: tidebar.screenshot.History = tidebar.screenshot.history_new()` 之后）：

```blood
    let uia_ms: i32 = 0
    let nav_ring = tidebar.kbd_nav.ring_new()
```

**(d) 发布节点表 + 轮询 UIA 动作 + 焦点环成员**（主循环 `mono_ms += dt_ms.to_i64()` 之后，定时器 tick 之前；此处 `arr/n_vis/mins/sys_cpu_v/pm/panel_id/panel_w/panel_h` 全部已定义）：

```blood
        // G-02: publish the UIA node table for screen readers / external tools (~400 ms).
        // Coordinates are window-local DIPs; win/uia.cpp converts them to screen pixels.
        uia_ms += dt_ms
        if uia_ms >= 400 {
            uia_ms = 0
            let uia_nodes: Vec<tidebar.uia_tree.Node> = Vec.new()
            let uia_pf = tidebar.layout.panel_frame(sp, arr, padx, pady, pos_flag, panel_id != 0, panel_w, panel_h, arr.bar_w * 0.5)
            let ui: i32 = 0
            while ui < n_vis {
                let ux = padx + arr.apps_x + tidebar.layout.slot_rel_cx(sp, ui) - 18.0
                let uy = pady + (sp.pill_h - 36.0) * 0.5
                uia_nodes.push(tidebar.uia_tree.list_item(100 + ui, 0, tidebar.uia_tree.label_slot("应用 ${ui + 1}", 1, true), false, ux, uy, 36.0, 36.0))
                ui += 1
            }
            if arr.clock_visible {
                uia_nodes.push(tidebar.uia_tree.text_node(150, 0, tidebar.uia_tree.label_clock(mins), padx + arr.clock_x, pady, arr.clock_w, sp.pill_h))
            }
            if arr.desk_visible {
                uia_nodes.push(tidebar.uia_tree.btn(151, 0, "显示桌面", padx + arr.desk_x, pady, arr.desk_w, sp.pill_h))
            }
            if arr.sys_visible {
                uia_nodes.push(tidebar.uia_tree.text_node(152, 0, tidebar.uia_tree.label_cpu(sys_cpu_v), padx + arr.sys_x, pady, arr.sys_w, sp.pill_h))
            }
            if panel_id == 2 {
                let vol_now = tidebar.bridge_sysext.Native.audio_volume()
                let vol_v = if vol_now >= 0 { vol_now } else { 0 }
                let u_sr = tidebar.panel_quick.slider_rect(false)
                uia_nodes.push(tidebar.uia_tree.slider(200, 0, "音量", tidebar.uia_tree.pct_text(vol_v),
                    uia_pf.rect.x + u_sr.x, uia_pf.rect.y + u_sr.y, u_sr.w, u_sr.h))
                let u_mr = tidebar.panel_quick.header_mute_rect()
                uia_nodes.push(tidebar.uia_tree.toggle_btn(201, 0, "勿扰模式", pm.running,
                    uia_pf.rect.x + u_mr.x, uia_pf.rect.y + u_mr.y, u_mr.w, u_mr.h))
            }
            let uia_blob = tidebar.uia_tree.pack_nodes(uia_nodes, 0.0, 0.0)
            let uia_cs = std.ffi.CStr.from_str(uia_blob) catch { std.Malformed {} => c"" }
            let _ = tidebar.bridge_uia.Native.set_nodes(uia_cs.as_ptr(), uia_cs.len())
        }
        // G-02: drain UIA actions (Invoke / SetValue / Toggle / Select) queued by win/uia.cpp.
        let uia_ev = tidebar.bridge_uia.Native.take_action()
        if uia_ev != 0 {
            let (uk, un) = tidebar.uia_tree.decode_action(uia_ev)
            if uk == tidebar.uia_tree.ACT_INVOKE {
                if un >= 100 && un < 100 + n_vis {
                    tidebar.bridge.Win.group_action(un - 100, 1)
                    refresh_ms = 240
                } else if un == 151 {
                    tidebar.bridge.Win.show_desktop()
                    refresh_ms = 240
                }
                let _ = tidebar.kbd_nav.focus_node(mut nav_ring, un)
                repaint = true
            } else if uk == tidebar.uia_tree.ACT_SET_VALUE {
                let uvb = std.bytes.Bytes.zeroed(32)
                let uvn = tidebar.bridge_uia.Native.take_value(mut uvb)
                if un == 200 && uvn > 0 {
                    let uvs = std.text.from_utf8_lossy(uvb.view_range(0, uvn.to_u64()))
                    let uvp = tidebar.uia_tree.parse_set_value(uvs)
                    if uvp >= 0 { let _ = tidebar.bridge_sysext.Native.audio_set_volume(uvp) }
                    repaint = true
                }
            } else if uk == tidebar.uia_tree.ACT_TOGGLE {
                if un == 201 {
                    if pm.running { tidebar.timer.pomo_pause(mut pm, mono_ms) } else { tidebar.timer.pomo_start(mut pm, mono_ms) }
                }
                repaint = true
            } else if uk == tidebar.uia_tree.ACT_SELECT {
                let _ = tidebar.kbd_nav.focus_node(mut nav_ring, un)
                repaint = true
            }
        }
        // G-02: focus ring membership follows the open Quick Settings panel (ids 200/201).
        if panel_id == 2 && tidebar.kbd_nav.ring_count(nav_ring) == 0 {
            let nav_ids: Vec<i32> = Vec.new()
            nav_ids.push(200)
            nav_ids.push(201)
            tidebar.kbd_nav.ring_set_ids(mut nav_ring, move nav_ids)
        } else if panel_id != 2 && tidebar.kbd_nav.ring_count(nav_ring) > 0 {
            let nav_empty: Vec<i32> = Vec.new()
            tidebar.kbd_nav.ring_set_ids(mut nav_ring, move nav_empty)
            tidebar.kbd_nav.ring_reset(mut nav_ring)
        }
```

> 节点 id 约定（本示例）：`100 + i` = bar 第 i 个槽位（可 Invoke）；`150` 时钟（Text）；`151` 显示桌面（Button）；`152` 系统信息 CPU（Text）；`200` 快捷设置音量滑条（Slider/Value）；`201` 勿扰模式（ToggleButton）。
> **槽位真实名称**：当前 `comp_host` 没有返回分组名的导出（`tb_group_label` 只画字），示例用 `"应用 N"`；后续可加一个 `tb_group_name(index, out, cap)` 导入到 `bridge.blood`，再 `tidebar.uia_tree.label_slot(real_name, prev_count, true)` 即可得到 PRD 示例的「记事本，3 个窗口，运行中」。窗口数可先取 `tidebar.bridge.Win.prev_count(i)`。
> 扩展其它面板（开始菜单、剪贴板列表、Home 卡片、托盘、通知、日历、音频等）按同一模板：在 `panel_id == N` 分支用 `panel_*.blood` 已导出的 rect 函数 + `uia_pf.rect.x/y` 偏移 push 节点；动作 id 与面板 `click()` 的 id 对齐后直接在 `ACT_INVOKE` 分支转调对应面板的 `click`/`hit`。

**(e) 键盘焦点环（PRD G-02 键盘导航；事件循环）**——在事件循环 `let oh = ...`（约 1512 行）之后插入按键处理（`ev.kind == 8` 为 key down，`ev.pad` 就是 VK；`ev.kind == 3` 鼠标移动时隐环）：

```blood
                // G-02: keyboard focus ring keys (event kind 8 = key down, pad = virtual key).
                if ev.kind == 8 {
                    let _ = tidebar.kbd_nav.keyboard_activity(mut nav_ring)
                    let kact = tidebar.kbd_nav.activate_key(ev.pad)
                    if kact == tidebar.kbd_nav.ACT_MOVE {
                        let kshift = tidebar.bridge.Win.key_down(16) != 0
                        let _ = tidebar.kbd_nav.tab_next(mut nav_ring, kshift)
                        let _ = tidebar.bridge_uia.Native.set_focus(tidebar.kbd_nav.current_id(nav_ring))
                        repaint = true
                    } else if kact == tidebar.kbd_nav.ACT_NAV {
                        if ev.pad == tidebar.kbd_nav.VK_LEFT { let _ = tidebar.kbd_nav.arrow_move(mut nav_ring, -1, 0) }
                        else if ev.pad == tidebar.kbd_nav.VK_RIGHT { let _ = tidebar.kbd_nav.arrow_move(mut nav_ring, 1, 0) }
                        else if ev.pad == tidebar.kbd_nav.VK_UP { let _ = tidebar.kbd_nav.arrow_move(mut nav_ring, 0, -1) }
                        else if ev.pad == tidebar.kbd_nav.VK_DOWN { let _ = tidebar.kbd_nav.arrow_move(mut nav_ring, 0, 1) }
                        else { let _ = tidebar.kbd_nav.page_move(mut nav_ring, ev.pad) }
                        let _ = tidebar.bridge_uia.Native.set_focus(tidebar.kbd_nav.current_id(nav_ring))
                        repaint = true
                    } else if kact == tidebar.kbd_nav.ACT_ACTIVATE {
                        let nid = tidebar.kbd_nav.action_id(nav_ring, ev.pad)
                        if nid == 200 {
                            // volume slider: host applies a step or opens its editor
                            repaint = true
                        } else if nid > 0 {
                            let _ = tidebar.bridge.Win.group_action(nid - 100, 1)
                        }
                        repaint = true
                    } else if kact == tidebar.kbd_nav.ACT_CLOSE {
                        tidebar.kbd_nav.ring_reset(mut nav_ring)
                        let _ = tidebar.bridge_uia.Native.set_focus(0)
                        if panel_id != 0 { panel_id = 0 }
                        repaint = true
                    }
                }
```

`ev.kind == 3` 分支开头加一行：`let _ = tidebar.kbd_nav.mouse_move(mut nav_ring)`（鼠标移动隐藏焦点环、保留焦点）。
绘制焦点环（`draw_end()` 之前）：

```blood
            // G-02: paint the high-contrast focus ring (2 DIP accent stroke) around the focused node.
            if tidebar.kbd_nav.ring_visible(nav_ring) {
                let nfr = tidebar.kbd_nav.focus_ring_rect(pf_vis.rect.x + 20.0, pf_vis.rect.y + 20.0, 66.0, 26.0)
                tidebar.draw.rrs(nfr.x, nfr.y, nfr.w, nfr.h, nfr.r, 2.0, p.accent)
            }
```

> 说明：该键盘块是**可编译的最小接线**（已在 scratch 副本通过 `blood check`）：实际接入时把它并入现有面板的 `ev.kind == 8` 键盘处理（开始菜单搜索框继续吃字符，其余面板按该模板），焦点环矩形按当前焦点节点 `current_id(nav_ring)` 对应 rect 取（示例用占位矩形）；`Esc` 关闭面板时若原本无面板则归还焦点给原窗口（Tidebar 窗口本身是 NOACTIVATE 工具窗，无需 `SetForegroundWindow`）。`ring_with(ids)` 可在打开面板时一步建好焦点列表；`kbd_nav` 的列数步长：网格面板调 `arrow_move(mut r, 0, ±cols)`。

---

## 4. 已知边界 / 说明

1. **菜单**：右键菜单是 Win32 原生菜单，键盘（方向键/Enter/Esc）与 UIA 由系统自带支持，无需节点表；Tidebar 主窗口的节点只描述自绘部分。
2. **多显示器 / DPI**：`BoundingRectangle` 由 `GetWindowRect(hwnd) + DIP * GetDpiForWindow(hwnd)/96` 得出；`WM_DPICHANGED` 后下一帧自动生效（`GetDpiForWindow` 每次现取）。
3. **UIA 客户端看到的 ToggleButton**：ControlType 为 Button + TogglePattern（UIA 规范没有 ToggleButton 类型，WinUI 同）。
4. **结构变更事件**：每次 `set_nodes`（≤400 ms 节流）都会发 `ChildrenInvalidated`；UIA 客户端会在下一次 `FindAll` 拿到新树。若客户端正持有旧元素引用，旧元素的属性仍可读（对象保活），但 Navigate/Pattern 动作会作用于旧 id 并进入队列——与现有节点表一致。
5. **`take_value`**：与其它桥一致 `(mut out: [u8]) -> i32` 返回全长，缓冲 32 字节足够；非 SET_VALUE 动作后 `take_value` 返回空串。
6. **性能**：`set_nodes` 每次重建 ≤ 几十个 COM 对象（UI 线程，微秒级）；`take_action` O(1)；UIA 属性和 Pattern 调用只在客户端查询时发生。
7. 未改 `main.blood`/`comp_host.cpp`/`package.blood`/`bridge.blood`；未 push/merge；`tools/uia_host_fixture.cpp` 只用于探针（不加入 `package.blood`，自带 `main`）。

---

## 5. 验证命令

```sh
blood check
blood test -k uia_tree      # 12/12
blood test -k kbd_nav       # 15/15
blood test                  # 644/644（含本任务 27 条新增）
python tools/verify-uia.py  # PASS 27/27，日志 docs/verify/m2/verify-uia.log
```

## 6. `verify-uia.py` 实测断言摘要（真实 .NET `System.Windows.Automation`，本机 2560×1600 @150% DPI）

- 编译：`cl /nologo /std:c++20 /O2 /EHsc /utf-8 win\uia.cpp tools\uia_host_fixture.cpp /link uiautomationcore.lib ole32.lib oleaut32.lib user32.lib gdi32.lib` → exit 0
- 启动 fixture（`WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW`，右下角，不抢前台）→ `READY hwnd=...`；初始状态文件 `clicks=0 val=42 toggle=0 selected=0`
- PowerShell（`Add-Type -AssemblyName UIAutomationClient; UIAutomationTypes`）：
  - `AutomationElement.FromHandle(hwnd)` → `ControlType.Window`，Name `"Tidebar UIA Fixture clicks=0 val=42 toggle=0"`，BoundingRectangle `(1871,1031,630,390)`（窗口屏幕物理像素）
  - `FindAll(TreeScope.Descendants, TrueCondition)` → 4 个节点：
    - `tb-101` `音量，按钮` `ControlType.Button` + `InvokePattern`，rect `(1901,1061,180,54)`（含窗口内 20,20,120,36 DIP × 1.5）
    - `tb-102` `音量滑条` `ControlType.Slider` + `ValuePattern=42` + `SelectionItemPattern`
    - `tb-103` `勿扰模式` `ControlType.Button` + `TogglePattern=Off`
    - `tb-104` `CPU 占用 42%` `ControlType.Text`
  - 全部子元素 BoundingRectangle 落在根窗口 rect 内
  - `ValuePattern.Current.Value == "42"` → `SetValue("75")` → 读回 `"75"`
  - `InvokePattern.Invoke()` → fixture `clicks=1`
  - `TogglePattern.Toggle()` → `Off→On`，fixture `toggle=1`
  - `SetFocus()` → 重新查询 `tb-101.Current.HasKeyboardFocus == True`
  - 500 ms 后重新 `FromHandle`：仍 4 节点，`ValuePattern=75`、`ToggleState=On`、根 Name 更新为 `"...clicks=1 val=75 toggle=1"`
  - `PostMessage(WM_CLOSE)` → fixture exit 0，窗口销毁
- 对照 PRD G-02 验收原文：「通过 .NET System.Windows.Automation 获取主窗口 AutomationElement 树，断言能找到含名称的按钮节点、读取滑条 ValuePattern 数值并通过 InvokePattern.Invoke() 触发按钮激活应用」——fixture 实测逐项通过；同一 provider 文件（`win/uia.cpp`）接入 Tidebar 主窗口只需 §3 的补丁。
