# CONTRACT — S6c：Floating panels（X-03）与原地展开两模式 + Open apps / 多屏策略（A-11 / X-02）纯模型

基线：`main` @ `96e66da`（本工作树先 `git merge main` 快进对齐）。新增唯一文件：
- `src/panel_mode.blood`（namespace `tidebar.panel_mode`，纯函数、零 bridge 依赖，**28 条测试**）

**未修改** `layout.blood` / `main.blood` / `settings.blood` / `win/*` / 任何现有文件。下面 §2 的 `main.blood` 补丁只依赖 `panel_mode.blood` 与本文件给出的 helper，已在仓库外临时副本（`D:/18225/Temp/s6c-check`）应用后跑 `blood check` → `ok: check`。

---

## 1. 模型规则与 API

### 1.1 岛布局 `Islands`（bar-local DIPs）
```blood
@derive(Copy) pub struct Islands {
    apps_x: f32  apps_w: f32
    clock_x: f32 clock_w: f32
    desk_x: f32  desk_w: f32   // Show desktop 按钮岛
    sys_x: f32   sys_w: f32    // 系统信息胶囊岛
    bar_w: f32   gap: f32      // 岛间固定间距（= sp.group_gap）
}
```
隐藏岛的 `w == 0`；`gap` 是所有相邻可见岛保持的间距。`island_x/island_w(is, i)` 的 `i` 是**岛顺序下标**（0=apps、1=clock、2=desk、3=sys；越界读 0），注意与 **anchor 常量**（`ISL_APPS=0`、`ISL_CLOCK=1`、`ISL_SYS=2`，desk 不是 anchor）不同：内部用 `anchor_idx()` 把 anchor 映射到顺序下标（0/1/**3**），不要直接把 `ISL_SYS` 传进 `island_x/island_w`。`island_count() == 4`、`bounds_left/bounds_right(is)`（可见岛最左 x / 最右 x+w，全隐藏时 0）。

### 1.2 两模式规则（X-03）
- **Floating panels 开（默认，`floating == 1`）**：`floating_islands(base) == base`；`panel_islands(1, base, anchor, target_w) == base` → 所有岛与 app 槽位位移为 0（现有行为一字不改）。
- **Floating panels 关（`floating == 0`）**：`apply_in_place(base, anchor, target_w)`：
  - `anchor = ISL_APPS(0) | ISL_CLOCK(1) | ISL_SYS(2)`（未知值夹到 `ISL_APPS`）；
  - 归属岛宽度 → `target_w`（左边缘 x 不变）；固定顺序 (apps, clock, desk, sys) 中排在它右侧的岛 `x += (target_w - old_w)`；左侧岛不变；`bar_w += (target_w - old_w)`；`gap` 不变；
  - `target_w <= old_w` → 直接返回 `base`（岛永不缩到基准以下；关闭面板即丢弃叠加层，**精确回到 base**）；
  - `expand_delta(base, anchor, target_w)` 返回该 delta（0 表示不扩展）。
- **屏幕夹取**：`shift_to_fit(is, screen_left, screen_right)` 整体平移不压缩岛宽：
  - `screen_right <= screen_left` 或无可见岛 → 原样返回；
  - 整体宽度 `>=` 可用宽 → 把最左可见边贴到 `screen_left`（右侧可溢出，宽度/间距不变）；
  - 否则左溢出右移、右溢出左移，放得下则原样。
  - `fit_in_place(base, anchor, target_w, screen_left, screen_right)` = `shift_to_fit(apply_in_place(...))`。
- **槽位中心**：`slot_center_x(is, slot, pad, pitch) = is.apps_x + pad + pitch*0.5 + slot*pitch`（`pad = layout.apps_pad(sp)`）。归属岛左边缘固定 ⇒ 扩展开关下 apps 槽位中心不变；只有整体平移（`shift_to_fit`）才让槽位统一平移同一个 dx。
- **面板归属岛映射**（纯函数，宿主可覆盖）：`panel_anchor(panel_id)`
  - apps 侧：`1` Start/Search、`3` Clipboard、`8` Home
  - clock 侧：`4` Timer、`5` Settings
  - sys 侧：`2` Quick、`7` Media、`9` AI、`10` Tray、`11` Notify、`12` Audio、`13` Calendar、`14` Stash
  - 其它（`0` 关闭、`6` 截图遮罩、未知）→ `ISL_CLOCK`（无害默认）

### 1.3 Open apps 窗口过滤（A-11 / X-02）
```blood
@derive(Copy) pub struct Rect4 { l: i32  t: i32  r: i32  b: i32 }
@derive(Copy) pub struct WindowInfo { key: u32  monitor_id: i32  rect_l: i32  rect_t: i32  rect_r: i32  rect_b: i32 }
pub const OPEN_ALL: i32 = 0      // 显示全部打开的应用（默认 = 现有行为）
pub const OPEN_ON_SAME: i32 = 1  // 仅显示目标显示器上的窗口
```
- `window_center_x2/y2(w)`：中心 ×2（`l + r` / `t + b`），整数比较无奇数尺寸舍入偏差；
- `center_in_rect(w, rect)`：半开区间 `[l, r) × [t, b)`（中心恰在右/下边界归下一屏；负坐标显示器同样正确；反转窗口矩形 `r<l` 或 `b<t` 直接 false，零面积点窗口 `r==l` 仍有效）；
- `overlap_majority(w, rect)`：交集面积严格 `> 窗口面积/2`（i64 防溢出；退化窗口/矩形恒 false）；
- `visible_on_monitor(w, mon_id, mon_rect, policy)`：
  1. `clamp_open_policy(policy) == OPEN_ALL` → true（任意未知 policy 值也按 OPEN_ALL 处理 = 现有行为）；
  2. `w.monitor_id == mon_id` → true（id 匹配优先，即使缓存 rect 过期/在别处）；
  3. `center_in_rect(w, mon_rect)` → true（id 未知/过期时按中心判定）；
  4. `overlap_majority(w, mon_rect)` → true（跨屏且过半落在本屏）。
  - 注意：对矩形而言「中心在屏内」与「相交过半」在多数情况一致，但**大窗口中心落在小屏内、面积大半在小屏外**时只有 `center_in_rect` 为真——本模型取 OR（中心在屏内即算属于该屏），测试里专门锁定该差异；
- `should_show_window(w, policy, target_mon, target_l, target_t, target_r, target_b)` 为四整数展平便利版（与 `visible_on_monitor` 等价）。

### 1.4 多屏显示策略与开关/循环
```blood
pub const DISPLAY_PRIMARY: i32 = 0  // 仅主显示器（默认 = 现有行为）
pub const DISPLAY_ALL: i32 = 1      // 每块屏幕显示
pub fn bar_shown_on_monitor(display_policy, mon_id, primary_mon) -> bool
pub fn floating_setting_toggle(cur: i32) -> i32      // 0 <-> 1（非 0 视为开 -> 0）
pub fn next_open_policy(cur: i32) -> i32             // OPEN_ALL <-> OPEN_ON_SAME
pub fn clamp_open_policy(v: i32) -> i32              // 非 1 一律 0
pub fn next_display_policy(cur: i32) -> i32          // PRIMARY <-> ALL
pub fn clamp_display_policy(v: i32) -> i32
```

### 1.5 独立持久化 `ModeConfig`（`%APPDATA%\Tidebar\modes.json`）
```blood
@derive(std.Json) pub struct ModeConfig { floating: i32  open_policy: i32  display_policy: i32 }
pub fn modes_default() -> ModeConfig    // { floating: 1, open_policy: 0, display_policy: 0 } = 现有行为
pub fn modes_sanitize(c) -> ModeConfig  // floating 非 0 -> 1；policy 夹到 0/1
pub fn modes_to_json(c) -> str
pub fn modes_from_json(t: str) -> ModeConfig  // 坏 JSON / 缺字段 -> modes_default()
```
不碰共享 `settings.Config`（避免与 F-05/S7 抢字段）；若 integrator 更想把三项放进 `settings.json`，把这三个字段加进 `Config`（默认 1/0/0）并在 `persist(...)` 里带上即可，`panel_mode` 模型与 `modes_*` 可弃用。

---

## 2. `main.blood` 最小侵入接线（不改 `layout.blood`）

思路：**默认 `floating_panels == 1` 时 `arr` 原样返回**（一行行为变化都没有）；只有 `floating_panels == 0` 且 `panel_id != 0` 时，在 `arrange_full` 之后用 `panel_mode` 计算新岛几何并重建一个 `Arrangement`（`Arrangement` 是本包 `@derive(Copy)` struct、字段同包可构造，已在临时副本 `blood check` 验证）。下游 `draw_frame`、`hit_test`、`panel_frame`、`island_lift`、`set_surface`、`in_pill` 全部读同一个 `arr`，因此**绘制、命中、面板、槽位自动一致**。`f_draw.ox` / 窗口宽度无需单独改偏移：`bar_w` 变化经 `panel_frame/panel_grow_frame` 自然带动 `win_w`/`ox`。

### 2.1 helper（插在 `priv fn run_app()` 之前，约 1182 行）

```blood
// ---- X-03 / A-11: panel hosting modes + Open apps / display policy ----------------
// Behavior config lives in an independent %APPDATA%\Tidebar\modes.json sidecar so the
// shared settings.Config is untouched. Defaults keep the pre-X-03 behavior: floating panels
// on (1), Open apps shows everything (0), primary monitor only (0).

priv fn modes_dir() -> str needs { std.sys.Env } {
    match std.sys.Env.var("APPDATA") {
        .Some(base) => "$base\\Tidebar",
        .None => "",
    }
}

priv fn modes_path() -> str needs { std.sys.Env } {
    let d = modes_dir()
    if d == "" { return "" }
    "$d\\modes.json"
}

priv fn modes_load() -> tidebar.panel_mode.ModeConfig needs { std.sys.Env, std.sys.Fs } {
    let p = modes_path()
    if p == "" { return tidebar.panel_mode.modes_default() }
    if !(std.sys.Fs.exists(p) ?? false) { return tidebar.panel_mode.modes_default() }
    tidebar.panel_mode.modes_from_json(std.sys.Fs.read_text(p) ?? "")
}

priv fn modes_save(c: tidebar.panel_mode.ModeConfig) needs { std.sys.Env, std.sys.Fs, std.mem.Arena, tidebar.bridge.Win } {
    let d = modes_dir()
    let p = modes_path()
    if p == "" { return }
    let _ = std.sys.Fs.make_dir_all(d) ?? ()
    let text = tidebar.panel_mode.modes_to_json(c)
    let cp = std.ffi.CStr.from_str(p) catch { std.Malformed {} => c"" }
    let ct = std.ffi.CStr.from_str(text) catch { std.Malformed {} => c"" }
    let _ = tidebar.bridge.Win.write_atomic(cp.as_ptr(), cp.len(), ct.as_ptr(), ct.len())
}

// X-03: base bar layout -> panel_mode.Islands (bar-local DIPs; gap = sp.group_gap).
priv fn islands_of(arr: tidebar.layout.Arrangement, gap: f32) -> tidebar.panel_mode.Islands {
    tidebar.panel_mode.Islands {
        apps_x: arr.apps_x,
        apps_w: arr.apps_w,
        clock_x: arr.clock_x,
        clock_w: arr.clock_w,
        desk_x: arr.desk_x,
        desk_w: arr.desk_w,
        sys_x: arr.sys_x,
        sys_w: arr.sys_w,
        bar_w: arr.bar_w,
        gap: gap,
    }
}

// X-03: rebuild an Arrangement with the mode-shifted island geometry. The overflow island
// rides with the apps island; visibility flags, pill height and radius copy from the base.
priv fn arr_mode_shift(base: tidebar.layout.Arrangement, shifted: tidebar.panel_mode.Islands) -> tidebar.layout.Arrangement {
    let ov_dx = shifted.apps_x - base.apps_x
    tidebar.layout.Arrangement {
        pill_h: base.pill_h,
        radius: base.radius,
        bar_w: shifted.bar_w,
        apps_x: shifted.apps_x,
        apps_w: shifted.apps_w,
        overflow_x: base.overflow_x + ov_dx,
        overflow_w: base.overflow_w,
        clock_x: shifted.clock_x,
        clock_w: shifted.clock_w,
        desk_x: shifted.desk_x,
        desk_w: shifted.desk_w,
        sys_x: shifted.sys_x,
        sys_w: shifted.sys_w,
        apps_visible: base.apps_visible,
        overflow_visible: base.overflow_visible,
        clock_visible: base.clock_visible,
        desk_visible: base.desk_visible,
        sys_visible: base.sys_visible,
    }
}

// X-03: bar arrangement for the current frame.
//   floating != 0 (default) or no panel open -> base unchanged (existing layout, one line
//                                              of behavior change: none);
//   floating == 0 and panel open            -> the anchor island widens to panel_w, islands
//                                              to its right shift by the same delta, bar_w
//                                              grows, then the bar slides back inside
//                                              [screen_l, screen_r] without compression.
priv fn panel_mode_arr(base: tidebar.layout.Arrangement, gap: f32, floating: i32, panel_id: i32,
                       panel_w: f32, screen_l: f32, screen_r: f32) -> tidebar.layout.Arrangement {
    if floating != 0 || panel_id == 0 || panel_w <= 0.0 { return base }
    let isl = islands_of(base, gap)
    let anchor = tidebar.panel_mode.panel_anchor(panel_id)
    let out = tidebar.panel_mode.fit_in_place(isl, anchor, panel_w, screen_l, screen_r)
    arr_mode_shift(base, out)
}
```

### 2.2 状态（`let sh_hist: ...` 之后，约 1502 行）

```blood
    let sh_hist: tidebar.screenshot.History = tidebar.screenshot.history_new()

    // X-03 / A-11 behavior config (modes.json; defaults keep today's behavior).
    let mode_cfg = modes_load()
    let floating_panels: i32 = mode_cfg.floating
    let open_policy: i32 = mode_cfg.open_policy
    let display_policy: i32 = mode_cfg.display_policy
```

### 2.3 每帧 `arr` 计算（替换 1519 行单行）

```blood
        let base_arr = tidebar.layout.arrange_full(sp, n_vis, show_clock, show_desk, ov_count > 0, show_sys)
        // X-03: Floating panels ON (default) keeps base_arr bit-identical; OFF (0) expands the
        // panel's owning island in place and shifts the islands to its right.
        let arr = panel_mode_arr(base_arr, sp.group_gap, floating_panels, panel_id, panel_w, 0.0, tidebar.bridge.Win.work_w())
```

### 2.4 菜单命令处理（`cmd == 291` 分支之后、`cmd == 160` 之前，约 2338 行）

```blood
                    } else if cmd == 318 {
                        // X-03: toggle Floating panels (default on); persisted to modes.json.
                        floating_panels = tidebar.panel_mode.floating_setting_toggle(floating_panels)
                        let mc = tidebar.panel_mode.ModeConfig {
                            floating: floating_panels,
                            open_policy: open_policy,
                            display_policy: display_policy,
                        }
                        modes_save(tidebar.panel_mode.modes_sanitize(mc))
                        repaint = true
                    } else if cmd == 319 {
                        // A-11 / X-02: cycle Open apps (all apps <-> same-monitor only).
                        open_policy = tidebar.panel_mode.next_open_policy(open_policy)
                        let mc = tidebar.panel_mode.ModeConfig {
                            floating: floating_panels,
                            open_policy: open_policy,
                            display_policy: display_policy,
                        }
                        modes_save(tidebar.panel_mode.modes_sanitize(mc))
                        repaint = true
                    } else if cmd == 320 {
                        // A-11: cycle display policy (primary monitor only <-> every monitor).
                        display_policy = tidebar.panel_mode.next_display_policy(display_policy)
                        let mc = tidebar.panel_mode.ModeConfig {
                            floating: floating_panels,
                            open_policy: open_policy,
                            display_policy: display_policy,
                        }
                        modes_save(tidebar.panel_mode.modes_sanitize(mc))
                        repaint = true
                    } else if cmd == 160 {
```

### 2.5 `win/comp_host.cpp` 菜单（`tb_menu()` dock 分支，`面板与工具` popup 之后加；**不进「面板与工具」，不影响 12 项 verify 列表**）

在 `AppendMenuW(m, MF_POPUP | MF_STRING, reinterpret_cast<UINT_PTR>(mpn), L"面板与工具");` 之后（约 2151 行）加：

```cpp
        // X-03 / A-11: top-level behavior toggles (kept out of the 面板与工具 submenu so the
        // panel-count assertions in verify-panels / verify-startmenu stay at 12 items).
        AppendMenuW(m, MF_STRING, 318, L"悬浮面板模式（开/关）");
        AppendMenuW(m, MF_STRING, 319, L"Open apps（全部 / 仅本屏）");
        AppendMenuW(m, MF_STRING, 320, L"多屏显示（仅主屏 / 每屏）");
```

- **cmd 318 必需**（任务指定）；319/320 可选（若只加入 318，把 main 的 319/320 分支整段删掉即可，编号不冲突：318/319/320 未被现有 cmd 分支占用；`面板与工具` 仍 12 项）。
- 静态标签零状态管线（不需要改 `set_menu_state` / `bridge.blood`）。若希望菜单显示勾选态，可选在 comp_host 加 `static int g_floating = 1;` + 导出 `tb_mode_set_floating(int on)` + `bridge.Win.mode_set_floating(on)`；菜单项改 `MF_STRING | (g_floating ? MF_CHECKED : MF_UNCHECKED)`。此为可选增强，本契约不假装已实现。
- 设置面板入口（可选）：`panel_settings.blood` 的 Bar 分类可加一行开关（引用 `floating_setting_toggle` / `next_open_policy`），但 `panel_settings.blood` 不在本任务文件内；Dock 菜单 318 已满足 X-03「可在设置切换」的入口要求（菜单即设置入口）。

### 2.6 接线备注与诚实边界

1. **窗口居中与屏幕夹取**：`fit_in_place` 在 **bar-local 坐标**里做夹取；当前 `comp_host` 把窗口在屏幕上居中放置（`place_windows` / `tb_set_window`），本补丁不改变窗口定位。对现有面板（最大 960 DIP）与常见工作区（≥1366 DIP），`bar_w` 增长后仍小于屏幕宽，居中显示即可；当 `bar_w > work_w` 时 `shift_to_fit` 把最左可见岛贴到 `screen_left` 不压缩（bar-local）。**若 GUI 验收要求归属岛在屏幕上左缘严格不动**（当前 bar 宽 +delta 且窗口重新居中会让整体在屏幕上左移约 delta/2），需要在 `comp_host` 把窗口 x 再补偿 ±delta/2（或让 `tb_set_window` 支持左对齐锚点）——属 GUI 集成调优，纯模型只保证 bar-local 几何/间距/往返复原；`verify-panels` 里对应的黑盒断言（开 Floating 槽位坐标不变 / 关 Floating 让位后回缩）请 integrator 在安静环境实测定稿。
2. **弹簧**：v1 是即开即收（`apply_in_place` 一步到位）。可选的弹簧让位：用 `target_w = old_w + spring(expand_delta(base_arr_isl, anchor, panel_w))` 每帧替换第 6 个实参即可；收拢时 `target_w <= old_w` → `apply_in_place` 返回 base，无需额外状态。
3. **Open apps / 多屏的真实过滤仍需宿主桥**：`open_policy` / `display_policy` 已持久化、纯判定函数就绪；但现有 C++ `win_enum.cpp` / `bridge.Win` **没有暴露 per-window 的 monitor_id 与 rect**，也没有多 HWND/多 DesktopWindowTarget。因此：
   - 默认值 `open_policy = 0`（全部窗口）/ `display_policy = 0`（仅主屏）→ 现有行为完全不变；
   - 切到 `OPEN_ON_SAME` 或 `DISPLAY_ALL` 后，需要 integrator 在宿主层接线：建议新增 FFI（如 `tb_mode_win_mon(i, wi, out4)` 返回窗口虚拟屏 rect + `MonitorFromWindow` 判定，及 `tb_mode_mon_rect(out4)` 返回主屏 rect），Blood 侧用 `WindowInfo` + `should_show_window(...)` 过滤可见 group；多屏每屏 bar 需要为每屏建 HWND/target，`bar_shown_on_monitor(...)` 给出策略。**在当前交付里这只是模型+持久化+策略函数，未接宿主过滤，不宣称每屏窗口过滤已生效。**
4. **未跑 GUI / 全量测试**：本 worker 遵守 Integration Pass 1 的 GUI 独占期（未启动 `tidebar.exe`、未 taskkill、未 `blood build`）；只跑 `blood check`、`blood test -k panel_mode` 与临时副本 `blood check`。

---

## 3. 验证

```
blood check                       -> ok: check
blood test -k panel_mode          -> 28/28（见 §4 覆盖）
临时副本 D:/18225/Temp/s6c-check（复制 src/win/package.blood/tools 后应用 §2.1-§2.4 的 main.blood 补丁）:
  blood check                     -> ok: check
```
（`git merge main` 已快进对齐 `96e66da`；未 push、未 merge main 到远端。）

## 4. 测试覆盖（`src/panel_mode.blood`，28 条）

1. 基线 Islands 间距/边界/槽位中心与 `bar_w` 一致
2. Floating 开：岛与槽位中心零偏移（3 个 anchor + 1/2/3 模式）
3. Floating 关 apps 锚点：apps 0→640，clock/desk/sys 各 +340，bar 1032，槽位中心不变，gap=16
4. Clock 锚点（400）：desk/sys +268，bar 960，apps/槽位不动
5. Sys 锚点（420）：仅 sys 变宽 +264，bar 956，其它岛不动
6. `target_w <= old_w`（等/小/0/负）精确返回 base（含已扩展态不缩回）
7. 关闭往返：`panel_islands(0, ...)` 扩展 → `panel_islands(1, ...)` 及 `apply_in_place(base, anchor, old_w)` 逐字段等于 base、槽位中心等于 base
8. 多目标宽度（old+1/320/360/480/640/800/1200）× 3 锚点：gap 恒等、无重叠、右侧整体平移、bar_w = bounds_right
9. 隐藏岛（desk 隐藏）仍保持可见岛 gap 与 bar_w；全隐藏 bounds=0、shift 无操作
10. anchor 99/-7 夹到 apps；`expand_delta` 0/200/368/344
11. 右溢出 `shift_to_fit`：整体 -60 平移、边界贴 900、宽度/gap/bar_w 不变；放得下原样
12. 左溢出右移 +100；恰好放下 `[0,692]` 与宽松屏幕原样
13. 比屏幕宽：左缘贴 `screen_left`（0/50），宽度保持 1032 不压缩
14. 退化屏幕（right<=left）与空布局无操作
15. `fit_in_place`：sys 500 + 屏幕 `[100,1200]` → +100 且槽位统一 +100；窄屏 `[-200,800]` → 左缘 -200
16. 槽位中心：three anchor 扩展/ Floating 开 均不变；整体平移统一 +dx
17. 开关/循环：`floating_setting_toggle`、`next_open_policy`、`next_display_policy`、clamp 未知值
18. Open apps `OPEN_ALL`：任意窗口/任意屏/未知 policy 全 true；`OPEN_ON_SAME` 排除远处窗口
19. `OPEN_ON_SAME` monitor_id 优先（rect 过期仍按 id 归属；别屏隐藏）
20. monitor_id 过期/未知（-1/2）回退中心判定
21. 跨屏窗口：中心在左/右/恰在边界（半开区间归右屏）/贴边零重叠
22. 负坐标显示器（`[-1280,0,0,1024]`）：中心归属、外缘边界、上下边界、退化显示器
23. `should_show_window` 与 `visible_on_monitor` 逐项等价（4 窗口 × 2 屏 × 2 policy）
24. 中心 vs 过半面积：包含/远离/半边界/60% 一致；大窗口跨小屏时中心 true、过半 false（OR 取中心）；零面积窗口；反转矩形
25. `bar_shown_on_monitor`：仅主屏/每屏/未知 clamp
26. `ModeConfig`：默认 `{1,0,0}`、JSON 往返、坏值 clamp、坏 JSON 回默认
27. `panel_anchor`：14 个 panel + 0/6/999/-5 映射，全部落在 3 个合法常量
28. `panel_islands`：开/关/负值选择、窄面板不扩展、quick settings 400→sys 936、start 640→bar 1032
