# CONTRACT-MONITORS — A-11 / X-02 / A-09 多显示器支持：显示器枚举 TU + 每屏布局与策略模型

作者：S2（worker `s2-clip-session`，后续任务 `task_a3a1a3b1470c` / dispatch `ctx_20390e57f701`）
基线：`main` @ `d3f1221`（已 merge S2c / S1b 等；`main.blood`/`package.blood`/`comp_host.cpp` 仍未套用各契约补丁）。
本任务**只新增 4 个文件**，未改任何现有文件、未 push、未 merge main、未运行 `tidebar.exe`、未做 GUI/鼠标键盘操作（Integration Pass 1 期间严格遵守 GUI 隔离）。

## 0. 交付文件与验证结果

| 文件 | 说明 |
|---|---|
| `win/monitors.cpp` | 独立 C++20 TU，纯 Win32 `user32`（**不链 `shcore`/`gdi32`**，不改 `package.blood` libs）；`EnumDisplayMonitors` 枚举缓存（主屏优先再按 left/top 排序）、`GetDpiForWindow`/`GetDpiForSystem` DPI、`MonitorFromPoint` 点命中、`tb_mon_current_index`、可选显式 `tb_mon_move_window` 辅助 |
| `src/monitor_bridge.blood` | `namespace tidebar.bridge_mon`，`extern service Native`（服务名 `tidebar.bridge_mon.Native`）；含 `set_monitor_rect`（comp_host 补丁提供，见 §3）与 `move_window`（免改 comp_host 的后备） |
| `src/monitor_policy.blood` | `namespace tidebar.monitor_policy`：Dock 目标矩形、显示策略、每屏覆盖 upsert + JSON、Open apps 可见性、点/窗口中心→显示器判定；**24 条测试** |
| `tools/verify-monitors.py` | 独立只读探针：编译 `win/monitors.cpp` + 生成 probe（仅链 `user32`），运行并断言枚举数值/一致性；**不创建窗口、不发输入、不调用 `move_window`** |

已跑验证：

- `blood check` → `ok: check`
- `blood test -k monitor_policy` → **`24/24 passed`**
- `python tools/verify-monitors.py` → **`monitors 17/17 PASS`**（exit 0）。本机实测：`count=1`，`rect=(0,0 2560x1600)`，`work=(0,48 2560x1552)`（顶部 48px 任务栏已排除），`primary=1`，`scale=1.500`（150% DPI，由 `WindowFromPoint` 窗口的 `GetDpiForWindow` 得到）；中心点/左上角点命中自身；远负坐标 `(-1000000,-1000000)` 与屏幕外点返回 -1；越界下标返回 0/0.0f；连续 refresh 稳定；`current_index=-1`（探针运行期间未发现 Tidebar 窗口，只读）。
- `clang++ -std=c++20 -O2 -fsyntax-only -Wall -Wextra win/monitors.cpp`（MinGW 目标）与 `--target=x86_64-pc-windows-msvc -DNDEBUG -DWINRT_LEAN_AND_MEAN` 均通过。
- 契约补丁自检（临时副本，非工作树）：
  - 仅 S2d（package.blood + main.blood + comp_host.cpp 补丁）→ `blood check` **ok**；打补丁后的 `comp_host.cpp` 用 `clang++ --target=x86_64-pc-windows-msvc -std=c++20 -fsyntax-only -DNDEBUG -DWINRT_LEAN_AND_MEAN` 通过（exit 0；因 `cl` 在此环境会卡在 vctip，采用等价的 clang MSVC 目标静态编译验证，未做 `blood build` 以避开集成期 GUI/锁）。
  - `CONTRACT-S2-CLIP` + `CONTRACT-S2B-DRAG` + `CONTRACT-S6` + `CONTRACT-S2C-DROP-IN` + 本契约 全叠加 → `blood check` **ok**。
- 全量 `blood test`：**未运行**——Integration Pass 1 integrator 正独占运行 Tidebar GUI 测试，按本轮「优先 `-k`、避免抢 CPU 干扰 GUI 时序」的要求只跑 `blood check` + `-k monitor_policy` + 独立探针；本任务只新增文件、不改既有模块，待 GUI 集成窗口结束后由 lead/门禁补跑全量。

## 1. 固定契约（勿改）

### 1.1 `win/monitors.cpp` → `tidebar.bridge_mon.Native`（`src/monitor_bridge.blood`）

| Blood 声明 | C 符号 | 行为 |
|---|---|---|
| `fn refresh() -> i32` | `tb_mon_refresh` | 重新 `EnumDisplayMonitors` 快照缓存；返回数量。排序：主屏优先，然后 `rcMonitor.left`、`top`、`right`、`bottom` 升序（跨调用稳定，下标即 `--screen=N` / `mon_key`）。 |
| `fn count() -> i32` | `tb_mon_count` | 缓存数量（refresh 前为 0）。 |
| `fn x(i) / y(i) / w(i) / h(i) -> f32` | `tb_mon_x/y/w/h` | `rcMonitor` **物理像素**，虚拟屏坐标（左屏 x 可为负）。越界返回 0.0f。 |
| `fn work_x/ y/ w/ h(i) -> f32` | `tb_mon_work_*` | `rcWork` 物理像素（排除任务栏）。越界 0.0f。 |
| `fn is_primary(i) -> i32` | `tb_mon_is_primary` | 主屏 1，否则 0（越界 0）。 |
| `fn scale(i) -> f32` | `tb_mon_scale` | DPI 缩放（96 DPI=1.0，120=1.25，144=1.5）；越界 0.0f。 |
| `fn index_for_point(px, py) -> i32` | `tb_mon_index_for_point` | 屏幕物理像素点所属缓存索引；`MonitorFromPoint(MONITOR_DEFAULTTONULL)` 匹配句柄，再按矩形兜底；屏幕外（含远负坐标）返回 -1。 |
| `fn current_index() -> i32` | `tb_mon_current_index` | Tidebar 主窗口中心所在缓存索引（`FindWindowW("TidebarGlassWnd","Tidebar")` + `GetWindowRect`）；窗口不存在返回 -1。只读。 |
| `fn move_window(x, y, w, h) -> i32` | `tb_mon_move_window` | **显式宿主动作**（枚举本身只读；不调用则无副作用）：把 `TidebarGlassWnd` 与 `TidebarShadowWnd` 两个窗口 `SetWindowPos` 到该物理像素矩形；成功 1/失败 0。作为不改 comp_host 的后备方案。 |
| `fn set_monitor_rect(l, t, r, b, scale)` | `tb_set_monitor_rect` | **由 §3 comp_host 补丁提供**（不在 `monitors.cpp` 内）：推送选中显示器的 `rcWork` 物理像素 + DPI scale；`right <= left` 关闭覆盖回到窗口跟随模式。 |

**DPI scale 计算（无 `shcore`，全 `user32`）**：`monitor_scale_for(rcMonitor)`：
1. 取显示器中心点 `WindowFromPoint`，若有窗口 → `GetDpiForWindow(该窗口)`（主机 PerMonitorV2 aware 时即该显示器真实 DPI；本机实测 144/96=1.5）；
2. 否则若 Tidebar 主窗口中心在该显示器 → `GetDpiForWindow(主窗口)`；
3. 否则 `GetDpiForSystem()`；小于 96 一律按 96 处理。
> 诚实边界：若某副屏中心区域完全没有任何窗口且系统 DPI 与副屏 DPI 不同，会回退到系统 DPI（可能偏差）；未来若允许在 `package.blood` 加 `shcore`（或动态 `LoadLibraryW("shcore.dll")` 取 `GetDpiForMonitor`）可完全精确。常规桌面（Explorer/桌面窗口覆盖中心或主程序所在屏）能取到真实值。

**物理像素前提**：`monitors.cpp` 不修改进程 DPI 感知；请如 §4 在 `Win.init()` 之后调用（`comp_host` 在 `tb_init` 内已 `SetProcessDpiAwarenessContext(PER_MONITOR_AWARE_V2)`），此时 `rcMonitor/rcWork` 与 `DROPFILES.pt`、窗口坐标同为物理像素；探针 fixture 自己也设置了同一感知上下文。

### 1.2 `tidebar.monitor_policy`（`src/monitor_policy.blood`）

- 常量：`MON_ONLY_PRIMARY=0`（仅主屏显示 Dock）、`MON_ALL_SCREENS=1`（每屏显示 Dock）；`POLICY_ALL_WINDOWS=0`、`POLICY_SCREEN_ONLY=1`；`XOFF_LIMIT=2000`（与 comp_host `tb_set_xoff` 一致）；`TIER_NONE=-1`、`TIER_MAX=2`。
- `@derive(Copy) DockTarget { x, y, w, h }`、`MonRect { x, y, w, h }`（i32 物理像素）、`@derive(Copy, std.Json) PerMonOverride { mon_key, xoff_dip, tier, has_override }`、`WindowMonitor { center_x, center_y, monitor_id }`、`@derive(std.Json) OverrideList { version, items }`。
- `dock_rect_for_monitor(work_x, work_y, work_w, work_h, scale, bar_w_dip, bar_h_dip, pos_top: i32, margin_dip) -> DockTarget`：
  - `scale <= 0` → 1.0；尺寸 = `bar_*_dip * scale`，超过 work 宽/高时夹取为 work 宽/高；
  - 水平居中：`x = work_x + (work_w - w) / 2`（w 被夹到 work_w 后自然落在 work 内）；
  - `pos_top != 0`：`y = work_y + margin*scale`；否则 `y = work_y + work_h - h - margin*scale`；
  - `margin` 负值按 0；`margin*scale` 夹到 `0..(work_h - h)`，永不越出 work area；`work_w/h <= 0` 等退化输入安全返回零尺寸矩形不越界。
- `dock_screen_indices(count, primary_index, policy) -> Vec<i32>`：`MON_ALL_SCREENS` 返回 `0..count-1`；否则只返回主屏索引（非法主屏回退 0；count<=0 返回空）。
- 每屏覆盖：
  - `xoff_for_override(overrides, mon_id, fallback_xoff) -> i32`：`has_override != 0` 的该屏条目生效（夹到 ±2000），否则回退 `fallback_xoff`（同样夹取）。
  - `tier_for_override(overrides, mon_id, fallback_tier) -> i32`：生效且 `tier >= 0` 的覆盖生效，否则回退。
  - `apply_xoff_override(mut list, mon_id, xoff) -> Vec<PerMonOverride>`：按 `mon_id` 唯一 upsert——已存在则就地更新 `xoff_dip`（保留 tier、置 `has_override=1`）并清掉同 `mon_id` 重复项；不存在则 append（`tier=TIER_NONE, has_override=1`）；xoff 夹取 ±2000。
  - `clean_overrides`：去 `mon_key < 0`、夹取 xoff/tier、`has_override` 归一 0/1、同 `mon_key` 保留第一条。
  - `to_json/from_json`：`{"version":1,"items":[...]}`；坏文本/非对象/字段类型错 → 空 `Vec`；有效行清洗后返回（不 trap）。
- 每屏 Open apps：`monitor_of_point(px, py, rects) -> i32`（半开区间 `[x, x+w) × [y, y+h)`，相邻屏共享边不重复归属，屏幕外 -1）；`window_monitor_for_rect(rc, rects, fallback_id) -> WindowMonitor`（按窗口中心判定跨屏窗口归属，中心在外用 fallback）；`visible_for_screen(wm, screen_mon_id, policy) -> bool`（0 全部可见；1 仅 `wm.monitor_id == screen_mon_id`）。

## 2. `package.blood` 补丁（S2d 未改 package.blood）

`c_sources` 末尾追加 `"win/monitors.cpp"`；**`libs` 无需新增**（仅 `user32` 既有导入）：

```diff
-                "win/notify_host.cpp"]
+                "win/notify_host.cpp", "win/monitors.cpp"]
```

（若已合入其它 worker 的 c_sources 补丁，按同样方式在数组末尾追加即可。）

## 3. `win/comp_host.cpp` 补丁（显式监视器覆盖 + 菜单 321；已在临时副本 clang MSVC 目标静态编译通过）

发现：现有 `place_windows()` / `tb_work_w()` / `tb_work_h()` 已用 `MonitorFromWindow(g_hwnd, MONITOR_DEFAULTTOPRIMARY)`（并非写死主屏），所以「挪窗口后布局会跟随」；但为了**显式**指定目标显示器、同时更新 `tb_work_w/h` 与 `g_scale`（混合 DPI 下窗口 DIP 尺寸按新屏缩放、面板/浮层在目标屏居中），推荐加下面 15 行覆盖状态。菜单 321 为顶级项（不进「面板与工具」）。

### 3.1 全局状态（`float g_win_tuck_dip = 0.0f; ...` 之后）

```cpp
// A-11: explicit layout monitor pushed by Blood (win/monitors.cpp + main cmd 321 / --screen=N).
// When g_mon_override is set, place_windows() / tb_work_w() / tb_work_h() use g_mon_work and
// g_mon_scale instead of MonitorFromWindow(g_hwnd); a degenerate rect turns it back off.
bool g_mon_override = false;
RECT g_mon_work{};
```

### 3.2 `place_windows()` 监视器选择（约 946-950 行）

```diff
     MONITORINFO mi{};
     mi.cbSize = sizeof(mi);
-    HMONITOR hm = MonitorFromWindow(g_hwnd, MONITOR_DEFAULTTOPRIMARY);
-    if (!hm) hm = MonitorFromPoint(POINT{0, 0}, MONITOR_DEFAULTTOPRIMARY);
-    GetMonitorInfoW(hm, &mi);
+    if (g_mon_override) {
+        // A-11: lay out on the monitor selected from Blood (rcWork in physical pixels).
+        mi.rcMonitor = g_mon_work;
+        mi.rcWork = g_mon_work;
+    } else {
+        HMONITOR hm = MonitorFromWindow(g_hwnd, MONITOR_DEFAULTTOPRIMARY);
+        if (!hm) hm = MonitorFromPoint(POINT{0, 0}, MONITOR_DEFAULTTOPRIMARY);
+        GetMonitorInfoW(hm, &mi);
+    }
     int gx = 0;
```

### 3.3 `tb_work_w()` / `tb_work_h()`（约 2302-2313 行）并新增 `tb_set_monitor_rect`

```diff
 __declspec(dllexport) float tb_work_w() {
+    if (g_mon_override) return static_cast<float>(g_mon_work.right - g_mon_work.left) / g_scale;
     MONITORINFO mi{};
     mi.cbSize = sizeof(mi);
     if (!GetMonitorInfoW(MonitorFromWindow(g_hwnd, MONITOR_DEFAULTTOPRIMARY), &mi)) return 0.0f;
     return static_cast<float>(mi.rcWork.right - mi.rcWork.left) / g_scale;
 }
 __declspec(dllexport) float tb_work_h() {
+    if (g_mon_override) return static_cast<float>(g_mon_work.bottom - g_mon_work.top) / g_scale;
     MONITORINFO mi{};
     mi.cbSize = sizeof(mi);
     if (!GetMonitorInfoW(MonitorFromWindow(g_hwnd, MONITOR_DEFAULTTOPRIMARY), &mi)) return 0.0f;
     return static_cast<float>(mi.rcWork.bottom - mi.rcWork.top) / g_scale;
 }
+// A-11: Blood pushes the chosen monitor's rcWork (physical px) + DPI scale here; place_windows
+// moves both windows onto it, re-lays out in DIPs at the new scale and refreshes surfaces.
+// Pass right <= left to return to window-follow mode (MonitorFromWindow).
+__declspec(dllexport) void tb_set_monitor_rect(float left, float top, float right, float bottom, float scale) {
+    if (!(left == left) || !(top == top) || !(right == right) || !(bottom == bottom) || !(scale == scale)) return;
+    const bool on = right > left + 1.0f && bottom > top + 1.0f;
+    g_mon_override = on;
+    if (on) {
+        g_mon_work = RECT{ static_cast<LONG>(std::lround(left)), static_cast<LONG>(std::lround(top)),
+                           static_cast<LONG>(std::lround(right)), static_cast<LONG>(std::lround(bottom)) };
+    }
+    if (scale > 0.25f && scale < 8.0f) {
+        g_scale = scale;
+        g_dpi = static_cast<int>(std::lround(scale * 96.0f));
+    }
+    if (!g_inited || !g_hwnd) return;
+    place_windows(true);
+    tbhost::rebuild_all_surfaces();
+    g_region_dirty = true;
+    g_dirty_flag = true;
+}
```

### 3.4 顶级菜单「移到下一显示器」`cmd = 321`（`tb_menu()` 内「安全与任务栏」子菜单之后，约 2158 行）

```diff
         AppendMenuW(m, MF_POPUP | MF_STRING, reinterpret_cast<UINT_PTR>(mtb), L"安全与任务栏");
+        AppendMenuW(m, MF_STRING, 321, L"移到下一显示器");
```

> **免改 §3.2/3.3 的后备方案**：若 integrator 不想动 `place_windows`，`win/monitors.cpp` 已提供 `tb_mon_move_window(x, y, w, h)`（同时移动玻璃窗与 `TidebarShadowWnd`）与 `tb_mon_current_index()`；Blood 用 `monitor_policy.dock_rect_for_monitor(...)` 算物理矩形后调用 `move_window(...)` 即可（`place_windows` 用 `MonitorFromWindow(g_hwnd)` 会跟随新显示器）。此方案仍需 §3.4 的菜单行；缺点是 `tb_work_w/h` 依赖 `MonitorFromWindow` 且混合 DPI 下 `g_scale` 只能等 `WM_DPICHANGED` 才更新，故推荐用 §3 的显式覆盖。

## 4. `src/main.blood` 精确补丁（基于 `d3f1221` 锚点；与 S2/S2b/S6/S2c 补丁叠加验证通过）

> 与 `CONTRACT-S2C-DROP-IN` 一样，`provide` 用「包裹最深层 `return run_app()`」的方式，不覆盖任何人的 `provide`。

### 4.1 `main()` 的 `provide` 链 + `run_app` 的 `needs`

在现有最深层 `return run_app()` 外再包一层（当前基线最深为 `bridge_notify.Native`；若已合 S2/S2b/S2c 则在最深那个 provide 内）：

```blood
                                                                provide { tidebar.bridge_mon.Native } {
                                                                    return run_app()
                                                                }
```

`run_app` 签名结尾 `} {` 前追加 `, tidebar.bridge_mon.Native`（保留已有列表，按现有长度拼在末尾）。

### 4.2 CLI 助手 `--screen=N`（`parse_i64_str` 之后、`surv_args` 之前）

```blood
// A-11: integer CLI flag in the `--prefix=N` form; -1 when absent.
priv fn arg_after_eq_i32(args: [str], prefix: str) -> i32 {
    let i: u64 = 0
    let pl = std.text.len(prefix)
    while i < args.len() {
        let a = args[i]
        if std.text.len(a) > pl && std.text.starts_with(a, prefix) {
            return parse_i64_str(a[pl..std.text.len(a)]).to_i32()
        }
        i += 1
    }
    -1
}
```

### 4.3 启动时枚举 + `--screen=N`（`Win.init` 成功之后、`set_middle_mode` 之前）

`Win.init` 已创建 `TidebarGlassWnd` 并设置 PerMonitorV2 感知，此时坐标是物理像素；`current_index()` 让 `mon_idx` 与实际所在屏一致：

```diff
     if init_rc <= 0 {
         return 1
     }
+    // A-11: enumerate monitors once after Win.init (PerMonitorV2 => physical pixels) and
+    // honor --screen=N by moving the Dock onto that monitor's work area at its DPI scale.
+    let mon_n0 = tidebar.bridge_mon.Native.refresh()
+    let mon_cur0 = tidebar.bridge_mon.Native.current_index()
+    let mon_idx: i32 = if mon_cur0 >= 0 && mon_cur0 < mon_n0 { mon_cur0 } else { 0 }
+    let mon_init = arg_after_eq_i32(args, "--screen=")
+    if mon_n0 > 1 && mon_init >= 0 && mon_init < mon_n0 && mon_init != mon_idx {
+        mon_idx = mon_init
+        xoff = 0.0
+        tidebar.bridge.Win.set_xoff(0.0)
+        let mwx = tidebar.bridge_mon.Native.work_x(mon_idx)
+        let mwy = tidebar.bridge_mon.Native.work_y(mon_idx)
+        let mww = tidebar.bridge_mon.Native.work_w(mon_idx)
+        let mwh = tidebar.bridge_mon.Native.work_h(mon_idx)
+        let msc = tidebar.bridge_mon.Native.scale(mon_idx)
+        tidebar.bridge_mon.Native.set_monitor_rect(mwx, mwy, mwx + mww, mwy + mwh, msc)
+    }
     tidebar.bridge.Win.set_middle_mode(middle_mode)
```

> 若已合入 `CONTRACT-S2C-DROP-IN`（其 `attach_found()` 插在本块与 `set_middle_mode` 之间），本块放在 `attach_found()` 之后、`set_middle_mode` 之前即可（锚点 `set_middle_mode` + 下一行注释保持唯一）。

### 4.4 菜单 321「移到下一显示器」（`} else if cmd == 160 {` 之前）

每次切换先 `refresh()` 适应热插拔；`mon_idx` 环回；把目标屏 `work` 矩形（物理像素）与 `scale` 推给 comp_host；`xoff` 归零并 `Win.set_xoff(0.0)` 让布局立即在该屏居中（若 `xoff` 原本非 0 会先触发一次旧屏重排，随后 `set_monitor_rect` 在新屏重排）：

```diff
+                    } else if cmd == 321 {
+                        // A-11: move the Dock to the next monitor (cycles 0..count-1, wrapping).
+                        let mcnt = tidebar.bridge_mon.Native.refresh()
+                        if mcnt > 1 {
+                            mon_idx = (mon_idx + 1) % mcnt
+                            if mon_idx >= mcnt { mon_idx = 0 }
+                            let mwx = tidebar.bridge_mon.Native.work_x(mon_idx)
+                            let mwy = tidebar.bridge_mon.Native.work_y(mon_idx)
+                            let mww = tidebar.bridge_mon.Native.work_w(mon_idx)
+                            let mwh = tidebar.bridge_mon.Native.work_h(mon_idx)
+                            let msc = tidebar.bridge_mon.Native.scale(mon_idx)
+                            // Reset the drag offset on the new monitor; per-monitor overrides
+                            // can plug tidebar.monitor_policy.xoff_for_override() here.
+                            xoff = 0.0
+                            tidebar.bridge.Win.set_xoff(0.0)
+                            tidebar.bridge_mon.Native.set_monitor_rect(mwx, mwy, mwx + mww, mwy + mwh, msc)
+                            repaint = true
+                        }
                     } else if cmd == 160 {
```

### 4.5 可选下一步（本契约不强制；模型已就绪）

- **每屏偏移持久化**：状态 `let mon_ov: Vec<tidebar.monitor_policy.PerMonOverride> = Vec.new()`（可从 `%APPDATA%\Tidebar\monitors.json` 用 `from_json` 读，`to_json` + `Win.write_atomic` 写）；切换显示器时 `xoff = tidebar.monitor_policy.xoff_for_override(mon_ov, mon_idx, 0).to_f32()`；用户拖拽结束/改 xoff 时 `mon_ov = tidebar.monitor_policy.apply_xoff_override(mut mon_ov, mon_idx, xoff.to_i32())`。模型已测 upsert 去重、两屏独立、坏 JSON 回空。
- **每屏 Open apps 过滤**：在切换屏/列表构建处读 `WindowMonitor`（`window_monitor_for_rect(MonRect { x, y, w, h }, rects, 0)`，`rects` 用 `bridge_mon` 读 `tb_mon_x/y/w/h` 组装）并 `visible_for_screen(wm, mon_idx, POLICY_SCREEN_ONLY)`。当前 `switcher`/Open apps 仍列全部窗口（policy 0），属可选 enhancement。
- **多屏每屏独立 Dock（真正 `MON_ALL_SCREENS` 同显）**：当前架构是**单主 HWND**（`TB_MAX_SURFACES = 16` 共享图集 + `Local\Tidebar.SingleInstance.<SID>` 互斥 + 单 `g_hwnd`/`g_back`），且已有 12+ 个 surface 在用。每屏独立 HWND 需要：多套 Composition 根视觉/表面 + 多窗口消息循环 + 每窗坐标/DPI 映射 + 每屏面板状态与输入路由——属于较大的架构扩展，**本轮不做也不宣称已支持**；`monitor_policy` 已把每屏 `DockTarget`、`dock_screen_indices`、每屏覆盖与可见性策略模型准备好，供后续增量实现。

## 5. 验收清单（Hub/lead 实机，安静环境）

1. `blood check` 通过；`blood test -k monitor_policy` 24/24；`python tools/verify-monitors.py` → `monitors 17/17 PASS`；全量 `blood test` 绿；`clang++ --target=x86_64-pc-windows-msvc -fsyntax-only` 对补丁后的 `win/comp_host.cpp`、`win/monitors.cpp` 均通过。
2. 构建成功且 PE 导入无新增第三方 DLL（`win/monitors.cpp` 仅用 `user32`：`EnumDisplayMonitors/GetMonitorInfoW/WindowFromPoint/GetDpiForWindow/GetDpiForSystem/FindWindowW/GetWindowRect/MonitorFromPoint/SetWindowPos`）。
3. 实机：
   - 单显示器：右键菜单出现「移到下一显示器」；点击为 no-op（不崩、不移动）；`--screen=0` 启动正常。
   - 双显示器（同 DPI）：`--screen=1` 启动后 Dock 居中出现在第二屏工作区、底/顶停靠与主屏一致、面板/开始菜单/Alt+Tab overlay 在第二屏正常展开；菜单点击「移到下一显示器」在屏间环回，bar 居中、位置不越界。
   - 双显示器（不同 DPI，如 100% + 150%）：切换后 bar 尺寸按目标屏缩放、表面清晰、`work_w/h` 对应目标工作区；切回主屏恢复。
   - 拔掉副屏后点菜单：`refresh()` 数量减少，索引回绕不越界。
   - 负坐标副屏（左/上方）：Dock 居中在负坐标工作区内。
   - 既有门禁（`m0_gate`、`verify-panels` 等）不回归（单显示器下 `g_mon_override` 未启用；只有点 321/`--screen` 才会设置）。

## 6. 已知边界（诚实说明）

- **单主 HWND 架构**：本轮不实现每屏多个 Dock 实例；`MON_ONLY_PRIMARY` 为默认行为，`MON_ALL_SCREENS` 与每屏 `DockTarget` 是模型/策略准备。
- **DPI 探测不用 `shcore`**：按任务要求只链 `user32`，`tb_mon_scale` 通过 `WindowFromPoint→GetDpiForWindow`（→主窗口→`GetDpiForSystem`）推断；混合 DPI 且副屏中心无窗口时可能回退系统 DPI（已在 §1.1 标注；加 `shcore`/动态加载可彻底精确）。
- **`--screen=N` 使用 0 基缓存索引**（主屏优先，再 left/top 排序）；副屏热插拔后索引可能变化，`cmd 321` 每次刷新后再环回；启动时也可改为按 `mon_key` 持久化（覆盖模型）。
- **选中显示器不跨重启持久化**（除非带 `--screen=N`）；用户把 Dock 拖到别屏后重启会回到主屏/`--screen` 指定屏。可选下一步用 `PerMonOverride`/`monitors.json` 记录当前屏。
- **`tb_mon_move_window` 后备**：仅移动 `TidebarGlassWnd` 与 `TidebarShadowWnd`（按类名查找）；若未来窗口类改名需同步；推荐 §3 的 comp_host 覆盖（不依赖窗口类名查找移动）。
- **`tb_set_monitor_rect` 的 scale 会覆盖 `g_scale`/`g_dpi`**：切到同/异 DPI 屏后由 Windows `WM_DPICHANGED` 或下次 `tb_set_monitor_rect` 保持一致；之后若 `g_mon_override` 仍启用，`place_windows` 永远以该工作区布局（传退化矩形可关闭回到窗口跟随）。
- **未实机多屏验证**：本环境只有 1 台 2560x1600@150%（探针实测），多屏/负坐标/混合 DPI 仅由纯模型单测与代码路径覆盖；按 GUI 隔离要求未运行 `tidebar.exe`，实机验收待 Hub 按 §5 执行。

## 7. 资源与冲突检查

- 未新增 `panel_id` / surface；菜单 `cmd = 321` 按任务分配，为顶级项（非「面板与工具」）；不触碰 `package.blood`/`comp_host.cpp`/`main.blood` 本体（补丁由 integrator 合入）。
- 独立命名：C ABI `tb_mon_*`（`package.blood` `symbols: ["tb_*"]` 覆盖）+ comp_host 新符号 `tb_set_monitor_rect`；Blood `tidebar.bridge_mon` / `tidebar.monitor_policy`；无冲突。
- `monitors.cpp` 仅 `user32` 链接（探针 `-luser32` 验证），无需改 `libs`。

## 8. 交付记录

- 分支：`TryWorld2026/s2-clip-session`，commit `ac8bd12` —— 只含 4 个新文件：`win/monitors.cpp`、`src/monitor_bridge.blood`、`src/monitor_policy.blood`、`tools/verify-monitors.py`（未改任何现有文件；未 push / 未 merge main）。
- 验证：`blood check` ok；`blood test -k monitor_policy` 24/24；`python tools/verify-monitors.py` → `monitors 17/17 PASS`；clang++ MinGW/MSVC 目标对 `win/monitors.cpp` 与补丁后的 `win/comp_host.cpp` 语法检查均通过；契约补丁在临时副本单独与全叠加（S2+S2b+S6+S2c+S2d）`blood check` 均 ok。
- 全量 `blood test`：因 Integration Pass 1 独占 GUI 测试期间避免抢 CPU，本任务未发起；待集成窗口结束后由 lead 补跑（新增 24 条测试已单独全绿，无既有模块改动）。
- 剩余：integrator 合入 §2/§3/§4 补丁（package.blood + comp_host.cpp + main.blood）；Hub 按 §5 实机验收多屏/混合 DPI/负坐标/菜单 321/`--screen=N`。
