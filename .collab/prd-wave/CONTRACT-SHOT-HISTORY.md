# CONTRACT-SHOT-HISTORY — E-04 截图自动收起存历史 + 飞入状态模型

作者：S2（worker `s2-clip-session`，后续任务 `task_a0af73b6187a` / dispatch `ctx_763884a7bf2d`）
基线：`main` @ `04567e2`（已 merge 至最新；`main.blood` 仍未套用各契约补丁）。
本任务**只新增 1 个纯 Blood 文件**，未改任何现有文件、未 push、未 merge main、未运行 `tidebar.exe`、未做 GUI/输入操作（Integration Pass 1 期间严格遵守 GUI 隔离；只跑 `blood check` 与 `blood test -k shot_history`）。

## 0. 交付文件与验证结果

| 文件 | 说明 |
|---|---|
| `src/shot_history.blood` | `namespace tidebar.shot_history`，纯 Blood、**零 extern service、零磁盘/UI 调用**：跨重启截图索引 `Hist`（路径/尺寸/时间/来源标签/上限/去重/淘汰/JSON）、飞入动画 `FlyAnim`（ease-out cubic + scale 缩小 + reduced 立即到位）、自动收起 `AutoHide`（单次触发倒计时）；**28 条测试（≥ 22）** |

已跑验证：

- `blood check` → `ok: check`
- `blood test -k shot_history` → **`28/28 passed`**（`picked=28 executed=28 passed=28 failed=0`）
- 契约补丁自检（临时副本）：套用 §2/§3 片段后 `blood check` → **ok**（`shot_history` 纯模块无 provide 负担）。
- 未跑全量 `blood test` / `blood build`：Integration Pass 1 正在跑 m0_gate，按协调者安静窗口要求只跑 `-k` 与静态检查。

## 1. 与 `tidebar.screenshot.History` 的分工（互补不重复）

| | `tidebar.screenshot.History`（现有，未改） | `tidebar.shot_history.Hist`（本模块） |
|---|---|---|
| 生命周期 | 进程内内存环形缓冲（cap 50，无持久化） | 跨重启持久化 PNG **索引**（`%APPDATA%\Tidebar\shot-history.json`） |
| 字段 | `path` + `time: i64` | `id, path, w, h, saved_min, tag`（`region`/`window`/`fullscreen`） |
| 顺序 | 旧→新环形（`start` 指针） | 最新在前（index 0 最新，末尾最旧优先淘汰） |
| 上限 | 固定 50 | `max_keep` 默认 60（`hist_new(0)`），夹 1..500；PRD 原文写「默认保留最近 50 张」，如需对齐传 `hist_new(50)` 即可，持久化后以保存的 `max_keep` 为准 |
| 去重 | 无 | 相同 `path` 更新尺寸/时间/标签并移到最前（保留原 id，不重复） |
| 删除 | 仅内存 | `remove` **只删索引行，绝不删除磁盘 PNG**（PNG 保留在 `%USERPROFILE%\Pictures\Tidebar` 由用户管理） |

## 2. 固定 API（`src/shot_history.blood`）

### 2.1 截图索引与持久化

- 常量：`MAX_KEEP_DEFAULT = 60`、`MAX_KEEP_MAX = 500`、`TAG_REGION="region"`、`TAG_WINDOW="window"`、`TAG_FULLSCREEN="fullscreen"`。
- `ShotEntry { id: i32, path: str, w: i32, h: i32, saved_min: i32, tag: str }`（`@derive(std.Json)`）。
- `Hist { items: Vec<ShotEntry>, next_id: i32, max_keep: i32 }`（`@derive(std.Json)`；最新在前）。
- `hist_new(max_keep: i32) -> Hist`：`<= 0` → 默认 60；正值夹 1..500；`next_id` 从 1 起。
- `clamp_keep(k: i32) -> i32`、`clamp_tag(tag: str) -> str`（trim 后精确匹配 `window`/`fullscreen`，否则 `region`）、`count(h) -> i32`、`find_path(h, path) -> i64`（trim 后精确匹配，找不到 -1）。
- `push(mut h: Hist, path: str, w: i32, h_px: i32, min: i32, tag: str) -> i32`：
  - trim 后空 `path`、`w <= 0`、`h_px <= 0` → 返回 0（不消耗 id，不改列表）；
  - 已存在同 path → 更新 `w/h/saved_min/tag` 并移到最前，返回**原 id**；
  - 否则分配 `h.next_id`（自增），新条目插到最前，然后从**末尾**淘汰直到 `len <= max_keep`；返回新 id。`next_id` 只增不复用（即使 remove/淘汰）。
  - 不创建/移动/删除任何 PNG 文件。
- `remove(mut h: Hist, id: i32) -> bool`：只删除索引行；未知 id 返回 false。
- `recent_paths(h: Hist, n: i32) -> Vec<str>`：从最新开始取 `min(max(n,0), len)` 条路径。
- `sanitize(h: Hist) -> Hist`：夹 `max_keep`、丢弃空路径/非正尺寸/非正 id、按 path 与 id 去重（保留靠前/较新者）、截断到 `max_keep`、`next_id = max(h.next_id, max_id+1)`（至少 1）。
- `to_json(h: Hist) -> str`：先 `sanitize` 再 `std.json.encode`（`{"items":[...],"next_id":N,"max_keep":M}`）。
- `from_json(s: str) -> Hist`：非 `{...}` 或解码失败 → `hist_new(60)`；成功则 `sanitize`（坏数据不崩、超限截断、next_id 修复、标签/上限清洗）。中文/反斜杠/空格/引号路径 JSON round-trip 已测。

### 2.2 飞入动画 `FlyAnim`

- 常量：`FLY_DUR_MS = 380`、`FLY_TARGET_W = 48.0`、`FLY_MIN_SCALE = 0.1`。
- `@derive(Copy) FlyAnim { active: bool, start_ms: i64, elapsed_ms: i64, dur_ms: i64, from_x: f32, from_y: f32, to_x: f32, to_y: f32, start_w: f32 }`。
- `fly_start(fx, fy, tx, ty, start_w, reduced: bool) -> FlyAnim`：`start_ms = 0`（0 基准时钟/测试用）；`reduced=true` → `dur_ms=0, active=false`；`start_w < 1` 归一到 1。
- `fly_start_at(fx, fy, tx, ty, start_w, reduced, now_ms: i64) -> FlyAnim`：同上但记录 `start_ms = now_ms`——**宿主接入请用这个**（配 `mono_ms`）。
- `ease_out_cubic(t) -> f32`：`1-(1-t)^3`，`t` 夹 0..1（单调、快起慢落）。
- `fly_target_scale(start_w) -> f32`：`clamp(48 / max(start_w, 1), 0.1, 1.0)`（小图不放大、大图最小 0.1）。
- `fly_pos(f, now_ms) -> (cur_x, cur_y, cur_scale, done: i32)`：`t = clamp((now_ms - start_ms)/dur_ms, 0, 1)`（`dur_ms <= 0` → `t=1`）；`e = ease_out_cubic(t)`；x/y 线性插值（按 e）；`scale = 1 + (target_scale - 1) * e`；`t >= 1` → `done=1`。`now_ms < start_ms` 安全夹到 t=0；远超终点保持终点。
- `fly_tick(mut f, now_ms) -> i32`：写 `elapsed_ms`（夹 0..dur），到点/超时置 `active=false` 并返回 1（之后每次也返回 1）；reduced (`dur<=0`) 第一次调用即返回 1。

### 2.3 自动收起 `AutoHide`

- 常量：`AUTO_HIDE_MS = 6000`（PRD 默认停留 6 秒；可传自定义）。
- `@derive(Copy) AutoHide { open_ms: i64, started_ms: i64, active: bool }`——**字段语义**：`open_ms` = 卡片应展示的毫秒数（duration），`started_ms` = 倒计时起点时间戳（`now_ms`），`active` = 倒计时进行中。
- `auto_start(now_ms, duration_ms) -> AutoHide`：负 duration 视为 0，`active=true`。
- `auto_tick(mut a, now_ms) -> bool`：`active && now_ms - started_ms >= open_ms` 时置 `active=false` 并返回 true（**恰好一次**）；之前/取消后/重复调用均 false。`now_ms < started_ms` 不触发（哪怕 duration=0）。
- `auto_cancel(mut a)`：手动关闭；之后永不触发。
- `auto_remaining_ms(a, now_ms) -> i64`：剩余毫秒（inactive/到期为 0；早于开始时间时为 `open_ms + (started - now)`）。

## 3. `src/main.blood` 接入片段（已通过 scratch `blood check` 验证）

> 当前 `main.blood` 的截图保存分支只返回保存成功码（`save_png`），但**路径 `full`、文件名、选区 `sh_src.w/h`、`now_u`、`mins` 都在作用域内**，可直接记录索引；`remove` 不删 PNG。`tidebar.panel_pill` / `bridge_mon` 尚未在 `main` 接线，所以飞入目标先用选区中心（状态机运转但无视觉），见 §4 诚实说明。
> 注意：`history_push(mut sh_hist, full, now_u)` 会 **move `full`**，所以本模块的 `push(..., full.clone(), ...)` 必须放在它**之前**（scratch 编译已按此验证）。

### 3.1 持久化助手（插在 `priv fn run_app()` 之前；若已合 S6 的 stash 助手，它们也在 `run_app` 前，本段放在 `run_app` 前即可）

```blood
// E-04: persistent screenshot PNG index at %APPDATA%\Tidebar\shot-history.json
// (atomic write via Win.write_atomic; bad/missing JSON falls back to an empty Hist).
priv fn shot_hist_dir() -> str needs { std.sys.Env } {
    match std.sys.Env.var("APPDATA") {
        .Some(base) => "$base\\Tidebar",
        .None => "",
    }
}

priv fn shot_hist_path() -> str needs { std.sys.Env } {
    let d = shot_hist_dir()
    if d == "" { return "" }
    "$d\\shot-history.json"
}

priv fn shot_hist_load() -> tidebar.shot_history.Hist needs { std.sys.Env, std.sys.Fs } {
    let p = shot_hist_path()
    if p == "" { return tidebar.shot_history.hist_new(0) }
    if !(std.sys.Fs.exists(p) ?? false) { return tidebar.shot_history.hist_new(0) }
    tidebar.shot_history.from_json(std.sys.Fs.read_text(p) ?? "")
}

priv fn shot_hist_save(h: tidebar.shot_history.Hist) needs { std.sys.Env, std.sys.Fs, std.mem.Arena, tidebar.bridge.Win } {
    let d = shot_hist_dir()
    let p = shot_hist_path()
    if p == "" { return }
    let _ = std.sys.Fs.make_dir_all(d) ?? ()
    let text = tidebar.shot_history.to_json(h)
    let cp = std.ffi.CStr.from_str(p) catch { std.Malformed {} => c"" }
    let ct = std.ffi.CStr.from_str(text) catch { std.Malformed {} => c"" }
    let _ = tidebar.bridge.Win.write_atomic(cp.as_ptr(), cp.len(), ct.as_ptr(), ct.len())
}
```

### 3.2 状态变量（`let sh_hist: tidebar.screenshot.History = tidebar.screenshot.history_new()` 之后）

```diff
     let sh_hist: tidebar.screenshot.History = tidebar.screenshot.history_new()
+    // E-04 persistent PNG index (cross-restart) + shot-card fly-in / auto-hide state.
+    let sh_idx = shot_hist_load()
+    let sh_fly = tidebar.shot_history.fly_start(0.0, 0.0, 0.0, 0.0, 1.0, true)
+    let sh_card = tidebar.shot_history.AutoHide { open_ms: 0, started_ms: 0, active: false }
```

### 3.3 截图保存成功处（`main.blood` 约 2794-2797 行，`save_png` 成功分支）

> 若已合入 `CONTRACT-S6-STASH-SHOT.md` 的截图标注烧录补丁，把同样几行放进其保存成功分支（`history_push` 之前），保留 `full.clone()` 与顺序。

```diff
                                     if tidebar.bridge_shot.Native.save_png(sh_src.x, sh_src.y, sh_src.w, sh_src.h, cp.as_ptr(), cp.len()) != 0 {
+                                        // E-04: persistent index row (in-memory ring below stays as is).
+                                        // remove() only drops the row; PNGs stay in Pictures\Tidebar.
+                                        let sh_tag = if tidebar.screenshot.is_window_hover(sh_sel) { "window" } else { "region" }
+                                        let _ = tidebar.shot_history.push(mut sh_idx, full.clone(), sh_src.w, sh_src.h, mins, sh_tag)
+                                        shot_hist_save(sh_idx)
+                                        // E-04: arm fly-in + 6 s auto-hide. Until the central pill (surface 13)
+                                        // is wired the target is the capture centre (inert state, no visual).
+                                        let sh_cx = sh_src.x.to_f32() + sh_src.w.to_f32() * 0.5
+                                        let sh_cy = sh_src.y.to_f32() + sh_src.h.to_f32() * 0.5
+                                        sh_fly = tidebar.shot_history.fly_start_at(sh_cx, sh_cy, sh_cx, sh_cy, sh_src.w.to_f32(), reduced, mono_ms)
+                                        sh_card = tidebar.shot_history.auto_start(mono_ms, tidebar.shot_history.AUTO_HIDE_MS)
                                         tidebar.screenshot.history_push(mut sh_hist, full, now_u)
                                         sm_close = true
                                     }
```

- `sh_tag`：当前保存路径能区分窗口悬停（`is_window_hover(sh_sel)` → `"window"`）与框选/其它（`"region"`）；`"fullscreen"` 留给未来全屏捕获入口（`push` 的 tag 已支持）。
- 模式：默认 `shot_hist_load()` 无文件时为 `hist_new(0)`（60 条）；若要严格对齐 PRD「默认保留最近 50 张」，把加载/初始化改为 `hist_new(50)` 即可（已保存文件的 `max_keep` 优先）。

### 3.4 每帧推进飞入/自动收起（`mono_ms` 累计后、计时器 tick 之后，约 1534-1538 行）

```diff
         tidebar.timer.tick(mut tm, mono_ms)
         tidebar.timer.pomo_tick(mut pm, mono_ms)
+        // E-04 screenshot card timers: fly-in (380 ms ease-out) + one-shot auto-hide.
+        if sh_fly.active {
+            let _ = tidebar.shot_history.fly_tick(mut sh_fly, mono_ms)
+            repaint = true
+        }
+        if sh_card.active {
+            if tidebar.shot_history.auto_tick(mut sh_card, mono_ms) {
+                repaint = true
+            }
+        }
```

### 3.5 `--no-anim` / 减少动画

`reduced` 变量已存在（`no_anim_flag` 或系统关动画）。`fly_start_at(..., reduced, mono_ms)` 在 `reduced=true` 时 `dur_ms=0`，`fly_pos` 首帧即返回目标与 `done=1`；`auto_tick` 行为不依赖 `reduced`（卡片停留时间仍按 `AUTO_HIDE_MS`，若要 reduced 立即收起可传 `if reduced { 0 } else { AUTO_HIDE_MS }`）。

## 4. 飞入视觉与胶囊接入（诚实说明）

- **飞入视觉目前未自动展示在本批 UI**：`tidebar.panel_pill`（S4 中央胶囊，surface 13 预留）文件已合入但 `main.blood` 尚未接线（无 `panel_pill` / `set_surface(13, ...)` 调用）；因此本批的 `sh_fly` 状态机虽然被启动/推进，但没有绘制缩略图的 surface，目标暂用选区中心（`fly_pos` 的 x/y/scale 起点=终点，视觉不可见）。**模块与状态机已就绪**，接线后即可显示。
- **pill 接线后的用法**：
  1. 计算屏幕物理像素目标：胶囊在目标显示器工作区顶部居中 → 用 `bridge_mon`（见 `CONTRACT-MONITORS.md`）或 `Win.work_w/h` 得到锚点；把 `fly_start_at` 的 `to_x/to_y` 换成该锚点（`to_x = work_x + work_w/2`, `to_y = work_y + pill_h*scale/2`）。
  2. 每帧：`let (fx, fy, fs, fdone) = tidebar.shot_history.fly_pos(sh_fly, mono_ms)`；把缩略图以 `(fx, fy)` 为中心、`start_w * fs` 为尺寸绘制到胶囊 surface（`tidebar.draw` / `panel_pill` 绘制函数；`surface 13` 按 S4 契约的 `set_surface(13, ...)` 显示）；`fdone == 1` 且 `auto_tick` 到期后执行收起动画（可基于 `auto_remaining_ms` 做最后 200ms 的缩略/淡出）并隐藏卡片。
  3. `AutoHide` 到时（`auto_tick` 返回 true）即 PRD 的「自动收起」时刻；`remove(mut sh_idx, id)` 仅从索引移除，磁盘 PNG 不动。
- **历史列表 UI**：`sh_idx.items` 最新在前，可直接供胶囊 History 区/面板展示（路径、尺寸、时间、tag）；`recent_paths(sh_idx, n)` 给最近 n 条路径；清空时建议逐条 `remove` 索引行并 `shot_hist_save`（同样不删磁盘 PNG；若产品要「清空并删除文件」，需显式二次确认后另外调文件删除，本模块不提供删除磁盘行为）。

## 5. 验收清单（Hub/lead，安静环境）

1. `blood check` 通过；`blood test -k shot_history` 28/28；全量 `blood test`（待安静窗口结束后由门禁补跑）。
2. 实机（含「自动收起存历史」的黑盒断言）：
   - 截图保存成功 → `%APPDATA%\Tidebar\shot-history.json` 新增一条（`path` 与 `Pictures\Tidebar\Tidebar_*.png` 一致、`w/h` 为选区物理像素、`tag` 为 `window`/`region`、`saved_min` 有值）；同路径重复保存不增行；超过 `max_keep` 淘汰最旧；
   - 重启后 `shot-history.json` 能加载（`from_json` 回读）且列表顺序保持；
   - 手动删除/清空索引项后磁盘 PNG 仍存在（安全原则）；
   - 6 s 后自动收起触发（当前无卡片 UI 时为内部状态 `sh_card.active` 转 false，无可见残留）；
   - `--no-anim` 下 `fly_pos` 首帧 `done=1`。
3. 若本批未接 pill：以上 UI 视觉项按「模块就绪、未展示」如实记录，不算已实现飞入视觉。

## 6. 已知边界

- **仅纯模型 + main 数据接入**：不画界面、不改 `screenshot.blood`/`main.blood`/bridge；飞入缩略图渲染与自动收起视觉需 pill/卡片 surface 接线（§4）。
- **索引删除不删文件**：`remove` 只删 `shot-history.json`/内存索引行，PNG 保留在 `%USERPROFILE%\Pictures\Tidebar`；UI「清空」如需删盘须另加二次确认删除逻辑（不在本模块）。
- **tag 判定**：当前保存路径仅能区分 window-hover 与其它；`fullscreen` 预留；`sh_sel` 在保存后仍保留旧值只用于打标，不影响保存本身。
- **默认上限 60 vs PRD 50**：本任务指定默认 60（`hist_new(0)`）；如需对齐 PRD 文本改传 `hist_new(50)`。
- **`fly_start` 的 `start_ms=0`**：如果宿主直接用 `mono_ms`/`unix_now` 调 `fly_start` 会瞬间完成——请用 `fly_start_at(..., now_ms)` 或随后设置 `f.start_ms = now_ms`（字段可读写，`FlyAnim` Copy）。
- **AutoHide 字段语义**：`open_ms` 为展示时长、`started_ms` 为起点时间戳（与字段名直觉略有差异，模型注释与 §2.3 已写明）。
- **未实机 GUI**：按 GUI 隔离与安静窗口要求仅跑 `blood check` + `-k shot_history`；视觉/持久化实机等待 Hub。

## 7. 交付记录

- 分支：`TryWorld2026/s2-clip-session`，commit `4395f98` —— 仅新增 `src/shot_history.blood`（未改任何现有文件；未 push / 未 merge main）。
- 验证：`blood check` ok；`blood test -k shot_history` **28/28 passed**；§3 片段在临时副本 `blood check` ok（`full.clone()` 必须早于 `history_push(move full)`）。
- 全量 `blood test` / `blood build`：按 Integration Pass 1 安静窗口（m0_gate）要求未发起，仅 `-k` 与静态检查；新增模块不改既有文件，待集成窗口结束后由门禁补跑。
- 剩余：integrator 合入 §3 片段后 Hub 实机验收（shot-history.json 落盘/重启回读/6s 自动收起/索引删除不删 PNG）；飞入视觉待 `panel_pill`（surface 13）接线后按 §4 显示。
