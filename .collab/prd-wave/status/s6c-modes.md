# S6c 状态 — Floating panels（X-03）与原地展开 + Open apps / 多屏策略（A-11 / X-02）纯模型

更新时间：2026-12-29 03:32（Worker：S6 / Claude Code，task `task_e2e20f106359`，dispatch `ctx_b10b0e346e1c`）

## 状态：完成（已 commit，待 integrator 合入；未 push）

基线：`git merge main` 已快进对齐 `96e66da`（含 S6/S6b 与最新集成）；未 push、未 merge main 到远端；未启动 `tidebar.exe`、未 `blood build`、未 GUI verify、未 taskkill。

### 交付（仅 1 个新文件，未改任何现有文件）
- **新建 `src/panel_mode.blood`**（`tidebar.panel_mode`，纯函数零 bridge，**28 条测试**）：
  1. **Islands 模型 + X-03 两模式**：`Islands`（apps/clock/desk/sys 的 x/w + bar_w + gap，`@derive(Copy)`）；`floating_islands`（开=原样，槽位零偏移）；`apply_in_place(base, anchor, target_w)`（归属岛宽度→target_w、左缘不变、右侧岛按固定顺序统一 `x += (target_w-old_w)`、`bar_w += delta`、gap 不变；`target_w <= old_w` 精确返回 base 供关闭复原）；`expand_delta`；`shift_to_fit`（整体平移不压缩：放得下夹进屏幕、比屏宽则左缘贴 screen_left、退化屏幕/空布局不动作）；`fit_in_place`；`panel_islands(floating, ...)`（默认 1 = 现有行为）；`panel_anchor(panel_id)`（1/3/8→APPS；4/5→CLOCK；2/7/9/10/11/12/13/14→SYS；其它→CLOCK）；`slot_center_x`；`island_x/island_w/island_count/bounds_left/bounds_right`。
  2. **Open apps / 多屏（A-11/X-02）**：`WindowInfo`/`Rect4`；`OPEN_ALL=0`/`OPEN_ON_SAME=1`；`window_center_x2/y2`（整数中心×2）；`center_in_rect`（半开区间，负坐标显示器正确）；`overlap_majority`（交集 > 窗口面积一半，i64）；`visible_on_monitor(w, mon_id, mon_rect, policy)`（policy clamp→ALL 通过；id 相等；中心在屏内；过半相交）；`should_show_window(...)` 四整数展平版；`DISPLAY_PRIMARY/DISPLAY_ALL` + `bar_shown_on_monitor`；`floating_setting_toggle`、`next_open_policy`/`clamp_open_policy`、`next_display_policy`/`clamp_display_policy`。
  3. **独立持久化 `ModeConfig`**（`@derive(std.Json)`，不碰共享 `settings.Config`）：`modes_default()` = `{floating:1, open_policy:0, display_policy:0}`（= 当前行为）、`modes_sanitize`、`modes_to_json`/`modes_from_json`（坏 JSON 回默认）。
- **契约** `E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-S6C-MODES.md`：
  - §2 `main.blood` 最小侵入补丁（不动 `layout.blood`）：`modes_dir/path/load/save`（`%APPDATA%\Tidebar\modes.json` + `Win.write_atomic`）、`islands_of`、`arr_mode_shift`、`panel_mode_arr`；状态 `floating_panels/open_policy/display_policy`；把 1519 行 `let arr = arrange_full(...)` 改成 `base_arr` + `arr = panel_mode_arr(base_arr, sp.group_gap, floating_panels, panel_id, panel_w, 0.0, Win.work_w())`（`floating==1` 时直接 return base，默认行为 bit-identical；`floating==0` 且面板打开时重建 `Arrangement`，下游 draw/hit/panel/lift/surface 共用一个 `arr` 自动一致）；cmd 318（悬浮面板开关，必需）+ 319（Open apps 循环）+ 320（多屏策略循环，可选）分支；
  - `win/comp_host.cpp` `tb_menu()` 在 `面板与工具` popup 之后加 318/319/320 顶级项（**不进「面板与工具」→ 不影响 verify-panels/verify-startmenu 的 12 项断言**）；
  - 诚实边界：Open apps/多屏实际过滤需宿主桥（现有 `win_enum.cpp`/`bridge.Win` 未暴露 per-window monitor_id/rect，也无多 HWND），默认值 0/0 保持现状，未声称已实现每屏窗口过滤；`fit_in_place` 是 bar-local 夹取，居中的 `comp_host` 窗口在 bar 比屏宽时需 integrator 补偿窗口 x；v1 即开即收，弹簧可选（`expand_delta`）；
  - §3 验证 + §4 28 条测试覆盖清单。

### 验证
- `blood check` → ok
- 临时副本 `D:/18225/Temp/s6c-check`（全新复制 + 应用 §2.1-§2.4 main.blood 补丁）：`blood check` → **ok: check**（确认 `Arrangement`/`Islands`/`ModeConfig` 可跨 namespace 在本包构造、helper 与 cmd 分支类型正确）
- `blood test -k panel_mode` → **28/28**：首次 17/28 → 修掉实现 bug（anchor 枚举 `ISL_SYS=2` 与岛顺序下标 `desk=2` 冲突 → 新增 `anchor_idx` 映射 0/1/3；`center_in_rect` 对反转矩形直接 false）+ 测试期望修正（`next_open_policy(99)`/`next_display_policy(7)`、stale `monitor_id` 与 -1 作屏 id 冲突、w3 id、测试内 anchor 宽度别再用 `island_w(b, anchor)` 直接传锚点）→ 28/28 全绿。
- 未跑全量 `blood test` / `blood build` / 任何 GUI verify（Integration Pass 1 GUI 独占期）。

### 提交与清理
- commit：`f248528` on `TryWorld2026/s6-stash-shot`（基线 `96e66da`；仅新增 `src/panel_mode.blood`，963 行）
- 临时验证副本 `D:/18225/Temp/s6c-check` 已清理（patch 脚本 `D:/18225/Temp/s6c_apply_patch.py` 保留在 Temp 供复核）
- 未 push、未 merge main 到远端；未启动 tidebar.exe、未 GUI verify、未 taskkill、未 blood build。
