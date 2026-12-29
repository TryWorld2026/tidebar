# CONTRACT-PREVIEW-FLUID — A-06 预览延迟可配 + 液态桥（预览岛 ↔ 槽位）几何纯模型

作者：S2（worker `s2-clip-session`，后续任务 `task_de6a87ceb388` / dispatch `ctx_5b9a41a54218`）
基线：`main` @ `70de988`（已 merge 至最新；`main.blood` 仍未套用各契约补丁）。
本任务**只新增 1 个纯 Blood 文件**，未改任何现有文件、未 push、未 merge main、未运行 `tidebar.exe`、未做 GUI/输入操作（静默窗口期间只跑 `blood check` 与 `blood test -k preview_fluid`）。

## 0. 交付文件与验证结果

| 文件 | 说明 |
|---|---|
| `src/preview_fluid.blood` | `namespace tidebar.preview_fluid`，纯 Blood、零 extern service：预览 dwell 延迟档位/夹取/就绪判定/JSON 偏好 + 液态桥 3 段叠层圆角矩形几何（上下两个停靠方向统一）；**19 条测试** |

已跑验证：

- `blood check` → `ok: check`
- `blood test -k preview_fluid` → **`19/19 passed`**（`picked=19 executed=19 passed=19 failed=0`）
- 契约补丁自检（临时副本）：套用 §2 的 main.blood 片段后 `blood check` → **ok**
- 未跑全量 `blood test` / `blood build`（CPU 静默窗口要求）；无既有文件改动。

## 1. 固定 API（`src/preview_fluid.blood`）

### 1.1 预览延迟可配

读取自 `main.blood` 现状：悬停触发阈值为字面量 `if dwell_ms >= 320 {`（约 2873 行，comment 亦写 `dwell 320 ms`），所以 `DELAY_DEFAULT_MS = 320`，`pref=0` 时毫秒数与现状完全一致。

- 常量：`DELAY_DEFAULT_MS = 320`、`DELAY_FAST_MS = 120`、`DELAY_SLOW_MS = 600`、`DELAY_MIN_MS = 50`、`DELAY_MAX_MS = 1500`。
- `clamp_delay_ms(v: i32) -> i32`：夹到 50..1500。
- `delay_ms_for_pref(pref: i32, default_ms: i32) -> i32`：
  - `pref == 1` → 120ms（快）；
  - `pref == 2` → 600ms（慢）；
  - `pref == 0` 或其它任何值（`-1, 3, 99…`）→ `clamp_delay_ms(default_ms)`（标准/回退）。
  - 结果一律夹到 50..1500（例如 `default_ms=0` → 50，`9999` → 1500）。
- `delay_from_pref(pref: i32) -> i32`：等价 `delay_ms_for_pref(pref, DELAY_DEFAULT_MS)`；`delay_from_pref(0) == 320`。
- `dwell_ready(elapsed_ms: i32, delay_ms: i32, enabled: i32) -> bool`：
  - `enabled == 0` → **永远 false**（用户彻底关掉悬停预览）；任何非零 enabled 视为开启；
  - `elapsed_ms < 0` → false；`delay_ms` 先经 `clamp_delay_ms`；`elapsed_ms >= delay` → true（边界精确：319/320 false、320 true）。
- `pref_to_json(pref: i32) -> str` / `pref_from_json(s: str) -> i32`：`{"hover_preview_delay":N}`；档位夹到 0..2；坏文本/非对象/缺字段/类型错 → 0。
  > **档位映射取舍说明**：任务描述里两处档位表不一致（bullet 1：pref 2 标准 / pref 3 慢 550；bullet 2：0 标准 / 1 快 120 / 2 慢 600 / 非法回默认）。本模块按更具体的 `delay_ms_for_pref` 函数规格实现 3 档（0=默认 320、1=快 120、2=慢 600、其余回默认），持久化夹 0..2；若产品后续要 4 档，只需在此文件扩展常量与映射，不影响调用方。

### 1.2 液态桥几何

- 常量：`BRIDGE_SEGS_DEFAULT = 3`、`BRIDGE_SEG_MIN = 1`、`BRIDGE_SEG_MAX = 16`、`BRIDGE_MIN_GAP = 2.0`（DIP）。
- `@derive(Copy) BridgeSeg { x, y, w, h, r }`（f32，窗口局部 DIP，`y` 为上边）。
- `bridge_rects(slot_cx, slot_top_y, slot_w, prev_cx, prev_bottom_y, prev_w, open_t, n_segs) -> Vec<BridgeSeg>`：
  - 参数语义：`slot_top_y` = **槽位/bar 朝向预览的边**（底部停靠：bar 胶囊顶边 `f.pill_y`；顶部停靠：bar 胶囊底边 `f.pill_y + sp.pill_h`）；`prev_bottom_y` = **预览岛朝向 bar 的边**（底部停靠：`f.grid_y + f.grid_h`；顶部停靠：`f.grid_y`）。函数按 `delta = prev_bottom_y - slot_top_y` 的符号自动判断方向：
    - 底部停靠（预览在上，`prev_bottom_y < slot_top_y`，delta<0）：桥从槽位顶边**向上**生长；
    - 顶部停靠（预览在下，`prev_bottom_y > slot_top_y`，delta>0）：桥从 bar 底边**向下**生长。
  - 空条件：`gap = |delta| < 2.0` → 空；`open_t <= 0`（clamp 后为 0）→ 空；`slot_w <= 0 || prev_w <= 0` → 空。`open_t > 1` 夹到 1。
  - 生长：`t = clamp(open_t,0,1)`、`cur_h = gap * t`、`n = clamp(n_segs, 1, 16)`、`seg_h = cur_h / n`。第 k 段（0..n-1）沿 `y_start = slot_top_y` → `y_end = prev_bottom_y` 方向占 `a = y_start + delta*t*(k/n)` 到 `b = y_start + delta*t*((k+1)/n)`；矩形 `y = min(a,b)`、`h = |b-a|`。段间端点严格相接（误差 0），`t=1` 时覆盖完整 `[min(slot_top_y,prev_bottom_y), max(...)]` 且不越出两锚点。
  - 宽度/中心：段沿 slot→preview 的参数 `f = 0`（k=0，靠槽位）… `1`（k=n-1，靠预览；`n==1` 时 `f=0.5`）。
    - `cx = lerp(slot_cx, prev_cx, f)`，`x = cx - w/2`；
    - `f <= 0.5`：`w = lerp(slot_w*0.55, mid_w, 2f)`；`f > 0.5`：`w = lerp(mid_w, prev_w*0.55, 2f-1)`；`mid_w = min(slot_w, prev_w)*0.72`；
    - `r = w * 0.25`。
  - `n_segs == 3`（默认）即任务指定 3 层：**槽位端**（底部停靠的视觉“下段”）宽 `slot_w*0.55`、中心 `slot_cx`；**中段**宽 `min(slot_w,prev_w)*0.72`、中心 `(slot_cx+prev_cx)/2`；**预览端**（视觉“上段”）宽 `prev_w*0.55`、中心 `prev_cx`。顶部停靠时几何自动镜像（槽位端靠 bar、预览端靠预览）。
  - `n_segs=1` → 中段（宽 mid_w、中心中点、高 cur_h）；`n_segs=2` → 仅两端；4..16 → 同一分段线性剖面；>16 夹 16、<1 夹 1。

## 2. `src/main.blood` 低破坏接线片段（已在 scratch `blood check` 验证）

### 2.1 状态变量（`let dwell_ms: i32 = 0` 之后）

```diff
     let dwell_slot: i32 = -1
     let dwell_ms: i32 = 0
+    // A-06: configurable hover-preview dwell (0 = standard 320 ms default -> unchanged) and
+    // optional liquid bridge switch (off by default; no visual change unless enabled).
+    let prev_delay_pref: i32 = 0
+    let preview_enabled: i32 = 1
+    let liquid_bridge: i32 = if arg_has(args, "--liquid-bridge") { 1 } else { 0 }
```

- `prev_delay_pref = 0` → 320ms，与现状完全一致；改 1/2 即快/慢。要持久化可选加 `%APPDATA%\Tidebar\preview-pref.json`（`pref_to_json`/`pref_from_json`，见 §2.4）。
- `preview_enabled = 0` 即关闭悬停自动预览（未来设置面板开关可直接绑定；0 时 `dwell_ready` 恒 false）。
- `liquid_bridge` 默认 0（关闭）；仅当传 `--liquid-bridge` 时为 1。**不新增菜单 cmd**（避免改 `comp_host.cpp` 与 `verify-x02`/`verify-taskbar` 等菜单数量断言）；若将来要菜单项，按 `MENU-IDS.md` 从 502+ 选空号（503 当前空闲，使用前先在表内登记）。

### 2.2 悬停 dwell 阈值替换（约 2872-2873 行；`pref=0` 像素行为不变）

```diff
                 dwell_ms += dt_ms
-                if dwell_ms >= 320 {
+                if tidebar.preview_fluid.dwell_ready(dwell_ms, tidebar.preview_fluid.delay_ms_for_pref(prev_delay_pref, tidebar.preview_fluid.DELAY_DEFAULT_MS), preview_enabled) {
```

> `delay_ms_for_pref(0, 320)` 精确等于 320，`dwell_ready(e, 320, 1)` 等价于 `e >= 320`（负 elapsed 不会出现在原逻辑中），因此默认配置下触发时机逐毫秒一致。

### 2.3 液态桥绘制（默认关闭；开关开启才增加绘制，零像素影响关闭态）

需要 3 处小改（scratch 已验证编译）：

**(a) `draw_frame` 签名末尾加参数**：

```diff
-                   sm_rank: Vec<i32>, sm_apps: Vec<str>, sm_sel: i32, sm_scroll: i32)
+                   sm_rank: Vec<i32>, sm_apps: Vec<str>, sm_sel: i32, sm_scroll: i32, liquid_bridge: i32)
```

**(b) 调用处（约 3468 行 `draw_frame(...)`）末尾加实参**：

```diff
-                pan_vis, sm_query, sm_res, sm_rank, sm_apps, sm_sel, sm_scroll)
+                pan_vis, sm_query, sm_res, sm_rank, sm_apps, sm_sel, sm_scroll, liquid_bridge)
```

**(c) 在 `if f.active && prev_count > 0 {` 预览块内、`let solidc = tidebar.palette.from_argb(p.solid)` 之后、卡片循环 `let ci: i32 = 0` 之前插入**：

```blood
        // A-06 liquid bridge (default off): 3 stacked rounded rects between the hovered slot
        // and the preview island, grown toward the preview (bottom or top dock).
        if liquid_bridge != 0 && prev_group >= 0 && prev_group < n {
            let slot_cx_b = f.ox + arr.apps_x + xs[prev_group.to_u64()].x
            let prev_cx_b = f.grid_x + f.grid_w * 0.5
            let bottom_dock = f.grid_y + f.grid_h <= f.pill_y
            let slot_y_b = if bottom_dock { f.pill_y } else { f.pill_y + sp.pill_h }
            let prev_y_b = if bottom_dock { f.grid_y + f.grid_h } else { f.grid_y }
            let segs_b = tidebar.preview_fluid.bridge_rects(slot_cx_b, slot_y_b, sp.pitch * 0.84, prev_cx_b, prev_y_b, f.grid_w, 1.0, tidebar.preview_fluid.BRIDGE_SEGS_DEFAULT)
            let bi: u64 = 0
            while bi < segs_b.len() {
                let sg = segs_b[bi]
                tidebar.bridge.Win.draw_round_rect(sg.x, sg.y, sg.w, sg.h, sg.r,
                    tidebar.palette.to_argb(tidebar.palette.with_alpha(solidc, 0.30)))
                bi += 1
            }
        }
```

说明：
- 坐标全为窗口局部 DIP（与 `draw_frame` 其它绘制一致）；`slot_cx_b` 用真实悬停槽位弹簧 x（`arr.apps_x + xs[...].x + f.ox`），`slot_w` 取悬停药丸宽 `sp.pitch * 0.84`；预览岛矩形用 `f.grid_x/grid_y/grid_w/grid_h`；按 `f.grid_y + f.grid_h <= f.pill_y` 自动区分底部/顶部停靠并选对应锚边。
- 颜色：`solidc`（当前面板玻璃 solid 色）30% 透明，经 `palette.with_alpha` + `palette.to_argb`；如需更淡可调 0.22–0.32。
- `open_t` 目前传 `1.0`（`f.active` 即完整桥；无额外弹簧状态，保持低破坏）；未来若预览有展开弹簧，可把 `1.0` 换成其 `pos` 获得生长动画。
- 仅 `liquid_bridge != 0` 才执行；默认 0 时与现有绘制/截图断言完全一致。

### 2.4 可选：预览延迟偏好持久化（片段，非必需）

用现有 `Win.write_atomic` 读写 `%APPDATA%\Tidebar\preview-pref.json`：

```blood
priv fn preview_pref_load() -> i32 needs { std.sys.Env, std.sys.Fs } {
    let base = match std.sys.Env.var("APPDATA") { .Some(b) => b, .None => "" }
    if base == "" { return 0 }
    let p = "$base\\Tidebar\\preview-pref.json"
    if !(std.sys.Fs.exists(p) ?? false) { return 0 }
    tidebar.preview_fluid.pref_from_json(std.sys.Fs.read_text(p) ?? "")
}

priv fn preview_pref_save(pref: i32) needs { std.sys.Env, std.sys.Fs, std.mem.Arena, tidebar.bridge.Win } {
    let base = match std.sys.Env.var("APPDATA") { .Some(b) => b, .None => "" }
    if base == "" { return }
    let d = "$base\\Tidebar"
    let _ = std.sys.Fs.make_dir_all(d) ?? ()
    let p = "$d\\preview-pref.json"
    let text = tidebar.preview_fluid.pref_to_json(pref)
    let cp = std.ffi.CStr.from_str(p) catch { std.Malformed {} => c"" }
    let ct = std.ffi.CStr.from_str(text) catch { std.Malformed {} => c"" }
    let _ = tidebar.bridge.Win.write_atomic(cp.as_ptr(), cp.len(), ct.as_ptr(), ct.len())
}
```

状态初始化改为 `let prev_delay_pref: i32 = preview_pref_load()`（无文件 → 0 → 320ms）；设置面板/快捷键改动后调用 `preview_pref_save(prev_delay_pref)`。不改 `settings.blood` schema。

## 3. 验收清单（Hub/lead）

1. `blood check` 通过；`blood test -k preview_fluid` 19/19；安静窗口结束后全量 `blood test` 由门禁补跑。
2. 默认状态（`prev_delay_pref=0`, `preview_enabled=1`, `liquid_bridge=0`）：悬停预览 320ms 触发与现状逐毫秒一致；无任何新增绘制（m0 像素/门禁不受影响）。
3. `--liquid-bridge` 开启：底部停靠悬停槽位出现 3 段渐变圆角桥，连接槽位胶囊顶边与预览岛底边、居中插值；顶部停靠时桥从 bar 底边向下连接预览顶边；预览卡片/关闭按钮矩形不被桥遮挡（桥先画，卡片在独立 surface 2..5）。
4. 若要验证延迟档位：临时把 `prev_delay_pref` 设 1/2 或加载 `preview-pref.json`，悬停分别在 120ms/600ms 弹出；`preview_enabled=0` 时不自动弹出。
5. 因禁用 GUI 与静默窗口，本任务未实机截图验证；桥视觉（颜色/宽度）可在开启后按需微调常量（不改变 API）。

## 4. 已知边界

- **纯模型 + 可选接线**：不画界面、不改 `layout.blood`/`main.blood`/`comp_host.cpp`/`settings.blood`；液态桥默认关闭，开启需 integrator 应用 §2.3 三处小改。
- **档位映射**：按 `delay_ms_for_pref` 规格实现 0=默认 320 / 1=快 120 / 2=慢 600 / 其它=默认；任务另一处提到的「pref 3 慢 550 / pref 2 标准」未采用（冲突已在 §1.1 说明）；持久化夹 0..2。
- **桥 open_t**：接线片段静态用 1.0（预览激活即整桥）；动画生长需宿主把预览展开弹簧值传入（模型支持任意 0..1，且 open_t=0 返回空、>1 夹 1）。
- **桥的 n_segs**：默认 3 层；通用 1..16 用同一条分段线性宽度/中心剖面，`n=3` 与任务给定三段公式逐值一致；`n_segs < 1` 夹 1、`>16` 夹 16。
- **菜单**：未新增任何菜单 cmd（避免菜单数量测试与 comp_host 改动）；如未来要开关项，按 `MENU-IDS.md` 从 502+ 取空号（503 空闲）并登记后再用。
- **未实机 GUI**：仅 `blood check`、`-k preview_fluid`、scratch `blood check`；视觉验收待 Hub。

## 5. 交付记录

- 分支：`TryWorld2026/s2-clip-session`，commit `2c7218e` —— 仅新增 `src/preview_fluid.blood`（未改任何现有文件；未 push / 未 merge main）。
- 验证：`blood check` ok；`blood test -k preview_fluid` **19/19 passed**；§2 片段在临时副本 `blood check` ok；全量 `blood test`/`blood build` 因静默窗口未发起，新增模块不改既有文件。
- 剩余：integrator 应用 §2 片段；Hub 实机验收（默认无像素变化、`--liquid-bridge` 开启桥视觉、延迟档位 120/600ms、`preview_enabled=0` 关闭）；飞入/桥生长动画可在预览弹簧接线后把 open_t 从 1.0 换成弹簧值。
