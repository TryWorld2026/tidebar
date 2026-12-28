你是 Tidebar PRD 冲刺的并行子工作树 worker（续作任务，沿用你的现有工作树）。**Integration Pass 1 integrator 正在独占运行 Tidebar GUI 实机测试 —— 你绝对禁止运行 `tidebar.exe`、禁止 GUI verify、禁止 `taskkill`、禁止 `blood build`、禁止模拟鼠标键盘**（只跑 `blood check` 与 `blood test -k <你的模块>`；全量 `blood test` 跑前确认没有 CPU 静默广播，优先 `-k`）。
先在你自己的工作树 `git status` 确认干净，然后 `git merge main`（应与 main 干净合并/快进对齐到含你上一任务的最新 main）。
铁律：只改/新建分配给你的文件；绝不 push、绝不 merge main 分支到远端。共享文件写到主工作树绝对路径 `E:/CodingXM/Tidebar/.collab/prd-wave/` 下。
Blood 规则：`let` 可重赋值、无 `let mut`、`mut` 参数、无分号、`while`、顶层 `test`；含 `str` 的 struct 不加 `@derive(Copy)`。

# S6c：PRD `X-03` Floating panels（悬浮面板）与原地展开两模式纯模型 + `A-11`/`X-02` Open apps 与多屏策略纯模型
状态文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/status/s6c-modes.md`
契约文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-S6C-MODES.md`

## 你的文件（全部新建；不碰 `layout.blood`、`main.blood` 或任何现有文件）
- `src/panel_mode.blood`（namespace `tidebar.panel_mode`：纯布局与策略模型 + ≥ 20 条测试）

## 先读（只读）
- `docs/PRD.md` 的 `X-03` 行（原文：开关默认开启可切换：开启时 Start、搜索、快捷设置、通知、溢出菜单等作为独立悬浮玻璃面板出现在 Bar 上方（顶部停靠则在下方），打开时**不推动 Bar 上的图标移动**；关闭时由**对应岛原地变宽/展开形变**容纳面板内容，Bar 上其它岛弹簧让位，关闭面板后缩回；以及悬停媒体岛嵌入播放控制可选）与 `X-03` 验收（黑盒对比开启 Floating 前后应用槽位中心坐标：开启时槽位坐标不变，关闭时按设计让位/回缩）。
- `A-11` / `X-02` 行里 `Open apps` 策略（`显示全部打开的应用` vs `仅显示在该屏有窗口的应用`）与多屏每屏显示/仅主屏过滤策略。
- `src/layout.blood`（只读：`Arrangement`、`arrange_full`、`apps_x`/`apps_w`、`bar_w`、`clock_x`、`sys_x`、`desk_x` 等字段名与 `prev_frame`/`panel_frame` 几何结构）—— 理解现状布局怎样算各岛 x 坐标。

## 交付：`src/panel_mode.blood`（纯函数，零 bridge 依赖，全部纯浮点/整数计算）
1. **原地展开模式（Floating panels 关闭）布局**：输入 bar 当前各岛基准布局参数（`apps_x, apps_w, clock_x, clock_w, desk_x, desk_w, sys_x, sys_w, bar_w, gap`，用一个简单 `@derive(Copy) pub struct Islands { ... }` 传参）和打开面板的归属岛 `anchor_island`（`ISL_APPS=0, ISL_CLOCK=1, ISL_SYS=2`）以及目标展开宽度 `target_w`（面板宽度）：输出 `OutIslands`（各岛新的 x/w 与 `bar_w`）与槽位偏移规则：
   - 规则（符合 PRD X-03 描述）：归属岛变宽到 `target_w`（居中或从原位置向右扩写明一种固定规则并测试：例如归属岛中心保持或左边缘固定向左/右扩，选择「归属岛左边缘不变向右扩展（底部水平 bar）或固定，其它右侧岛向右弹簧让位 `(target_w - apps_w)`，bar 总宽增加同等差额」——选最简单确定规则：**归属岛宽度变为 `target_w`，排在它右侧的所有岛 x 统一增加 `(target_w - old_w)`，左侧岛 x 不变；若整体超出屏幕可用宽，提供 `shift_to_fit(out, screen_left, screen_right)` 平移整体不压缩岛宽**）；
   - 关闭 Floating 的各模式几何纯函数 `apply_in_place(islands: Islands, anchor: i32, target_w: f32) -> Islands` 测试：开启 Floating 时 `floating_islands` 保持原值不动（slot 中心位移为 0）；关闭时归属岛变宽、其它岛整体让位不重叠、所有岛间距仍保持 `gap`、缩回后（`target_w <= old_w`）精确回到原 `Islands`（往返复原断言！）。
2. **Open apps 窗口过滤纯策略（`A-11`/`X-02`）**：`WindowInfo { key: u32, monitor_id: i32, rect_l: i32, rect_t: i32, rect_r: i32, rect_b: i32 }`（简单 `@derive(Copy)` 坐标/ID），`visible_on_monitor(w: WindowInfo, mon_id: i32, mon_rect: Rect4, policy: i32) -> bool`（`policy`：`OPEN_ALL=0` 全部显示（仅主屏模式下也显示所有）/`OPEN_ON_SAME=1` 只显示主显示器/当前显示器上的窗口：`w.monitor_id == mon_id` 或与显示器矩形相交面积过半 `center_in_rect`）；`filter_group_mask` 不需要 Vec 位运算复杂化，写纯 `should_show_window(w, policy, target_mon, target_rect_l, ..._b)` 测试跨屏边界（窗口中心落在本屏 vs 邻屏、跨屏窗口中心判定、policy=0 全部通过、policy=1 过滤）。
3. 菜单/设置映射辅助：`floating_setting_toggle(cur) -> i32`（0/1 翻转）与 `next_open_policy(cur) -> i32`（0↔1 循环）纯函数。
4. ≥ 20 条测试：Floating 开槽位零偏移、Floating 关归属岛扩展与右侧让位、岛间 gap 不变、关闭面板恢复与开启前完全一致、屏幕边界夹取、各岛互不重叠、Open apps 各策略窗口中心判定。

## 契约（给 integrator）
写 `CONTRACT-S6C-MODES.md`：给出 `main.blood` / `layout.blood` 接线建议（注意 `layout.blood` 可能被其他集成改动，建议**最小侵入接线方案**：在 `main.blood` 持有 `floating_panels: i32`（默认 1 开启 = 当前行为完全不变！）和 `open_policy: i32`（默认 0 全部窗口 = 当前行为完全不变！）写入 settings.json 或独立持久化；当 `floating_panels == 1` 时**现有布局一行不改**，当 `floating_panels == 0` 时打开面板用 `panel_mode.apply_in_place` 计算让位偏移 `shift_dx` 加到绘制/命中偏移 `f_draw.ox`/`arr`（读 G3 与当前 main.blood 的 `f_draw`/`arr` 结构给一个**不动 `layout.blood`、只在 main.blood 调偏移的具体实现片段**：比如对非归属岛加 `let extra_dx = ...` 或在 `draw_frame`/`hit_test` 输入上统一偏移，若太复杂就给出「在 `layout.arrange_full` 之后对 `arr` 的可变字段平移」的纯 main.blood 包装 helper 完整代码并读 `Arrangement` 字段确认它是可构造 struct，在仓库外临时副本跑 `blood check` 验证片段！））；设置项入口（设置面板 Bar 分类加一个开关或 Dock 菜单 cmd `318` 顶级「悬浮面板模式 开/关」不进「面板与工具」）。commit 仅你的新文件，worker_done 简明回报。目标 35 分钟。
