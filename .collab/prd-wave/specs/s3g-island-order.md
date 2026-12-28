你是 Tidebar PRD 冲刺的续作 worker（沿用你当前工作树 `C:/Users/18225/orca/workspaces/Tidebar/s3-shortcuts`，先 `git status` 确认干净后 `git merge main` 对齐最新 main——干净合并）。
**当前处于 CPU 静默窗口（约至 04:25）**：禁止全量 `blood test`、`blood build`；只跑 `blood check`（一次）与 `blood test -k island_order`。**禁止** `tidebar.exe`、GUI verify、`taskkill`、模拟鼠标键盘！
只新建一个纯 Blood 文件；绝不 push/merge main。共享契约/status 写主工作树绝对路径 `E:/CodingXM/Tidebar/.collab/prd-wave/...`。Blood：`let` 可重赋值、无 `let mut`、`mut` 参数、无分号、`while`、顶层 `test`；含 `str` 的 struct 不加 `@derive(Copy)`。

# 任务：PRD `X-02` 剩余「岛间拖拽排序并持久化岛顺序」纯布局模型（`src/island_order.blood`）
状态文件：`E:/CodingXM/Tidebar/.collab/prd-wave/status/s3g-island-order.md`
契约文件：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-ISLAND-ORDER.md`

## 你的文件（只新建这一个纯 Blood 文件；零 extern service；不改 `layout.blood` 或任何现有文件）
- `src/island_order.blood`（namespace `tidebar.island_order`，测试同文件）

## 先读（只读）
1. `src/layout.blood`（`Arrangement` struct 的字段名与类型、`arrange_full` 函数怎么摆放 apps / clock / desk / sys 各岛的 `x` 和 `w` 以及 `bar_w`——把字段名和坐标公式读清楚：`apps_x, apps_w, clock_x, clock_w, desk_x, desk_w, sys_x, sys_w, overflow_x, bar_w, gap` 等真实字段名）；
2. `src/main.blood` 里 `arr = tidebar.layout.arrange_full(...)` 之后怎么使用 `arr`（只读：draw/hit 都用 `arr.apps_x`/`arr.clock_x` 等字段——**如果你的重排纯函数直接返回一个按新顺序改写了 x/bar_w 的 `Arrangement` struct（在 `src/island_order.blood` 里写 `pub fn apply_to_arr(arr: tidebar.layout.Arrangement, order: Vec<i32>) -> tidebar.layout.Arrangement`！`Arrangement` 是 `@derive(Copy)` 吗？读代码确认：若带 Copy 直接 struct 拷贝改字段返回，main 一行 `arr = tidebar.island_order.apply_to_arr(arr, order)` 就完成重排！** 这会让集成成本极低且 draw/hit 自动一致！）。

## 交付（≥ 22 条测试）
1. 岛 ID 常量：`ISL_APPS = 0, ISL_CLOCK = 1, ISL_DESK = 2, ISL_SYS = 3`（4 个固定可排序岛；若有 overflow 岛处理写清：简化把 overflow 绑在 apps 尾部或固定在最后不参与排序，选固定不动最简并在注释说明）。`default_order() -> Vec<i32>` 返回 `[ISL_APPS, ISL_CLOCK, ISL_DESK, ISL_SYS]`（**必须等于当前 `arrange_full` 的默认从左到右岛顺序**——读 `layout.blood` 核实当前默认岛顺序到底是 apps/clock/desk/sys 还是别的顺序，**以 `layout.blood` 真实顺序为准让 `default_order()` 与现状逐像素一致！**）。
2. 顺序校验与操作（全部返回合法排列：长度 4、包含 0..3 各恰好一次）：
   - `sanitize_order(order: Vec<i32>) -> Vec<i32>`：去重、剔除非法值（负数或 >=4），把缺失的岛按默认顺序补齐到末尾，保证输出恒为 0..3 的一个排列（测试乱序输入 `[2,2,9]` 输出是合法排列且 2 排第一）；
   - `move_before(order: Vec<i32>, dragged: i32, target: i32) -> Vec<i32>`：把 `dragged` 移到 `target` 的位置（插入到 `target` 之前；`dragged==target` 或非法 id 原样返回；测试 `[0,1,2,3]` 拖 0 到 3 前 → `[1,2,0,3]`、拖 3 到 1 前 → `[0,3,1,2]` 等）；
   - `move_to_index(order: Vec<i32>, from: i32, to: i32) -> Vec<i32>`：把下标 `from` 的元素移动到下标 `to` 位置（越界夹取 0..3；测试 `[0,1,2,3]` from=0,to=3 → `[1,2,3,0]`，from=3,to=0 → `[3,0,1,2]`，from==to 不变，往返复原）；
   - `is_default(order: Vec<i32>) -> bool`。
3. **重排 `Arrangement` 坐标（关键高价值函数）**：`reorder_positions` 或 `apply_to_arr`：
   - 输入现有 `arr` 和 `order`（`sanitize_order` 后使用）：按 `order` 从左到右依次摆放可见的岛（若某个岛 `*_visible` 为 false（比如隐藏时钟/隐藏应用岛）跳过不分配空间，保持它在隐藏态下的原字段不干扰），可见岛之间间距用 `arr.gap`（若 `Arrangement` 里 gap 字段名不同读真实字段名）；计算起始 x 与结束 x，重算每个可见岛的 `*_x` 字段、以及总宽 `bar_w`（保持 `arr.pad_x` 等不变：`bar_w = 最后可见岛的右缘 - 起始x + 2*起始偏移`——**读 `arrange_full` 源码把 `bar_w` 公式与 `apps_x` 起始关系抄准**，保证 `default_order()` 时输出 `bar_w` 与输入 `arr.bar_w` **逐位相等（误差 < 0.001 DIP）**且所有岛 x 与输入完全一致！这是最重要的回归保护测试：默认顺序零变化断言！）。`overflow` 若可见绑定排在 `apps` 右边固定相对位置更新 `overflow_x`（读 `layout.blood` overflow 如何挂在 apps 后计算）。
   - 测试：默认顺序 `bar_w` 与所有 `*_x` 完全不变；交换两个岛顺序后左起顺序变为新顺序且 `bar_w` 仍等于岛宽和+gap 总和（总宽不变！只是顺序换了）、交换两次恢复完全等于原 `arr`；隐藏 clock 时重排正常跳过不留空位。
4. **拖拽目标识别纯函数 `drop_target_index(order: Vec<i32>, island_centers_x: Vec<f32>, pointer_x: f32) -> i32`**（给定当前各岛中心屏幕/窗口 x 坐标列表和拖动中指针 x，计算被拖岛应该插入到哪个目标下标——按最近中心或中线二分规则（指针超过某岛中心即插到其后一位），返回 0..3 的插入下标；测试指针在最左/最右/两岛正中/两岛间边界返回合理插入下标，拖动时交换幂等稳定不乱跳）。
5. **顺序 JSON 持久化** `order_to_json(order) -> str` / `order_from_json(s) -> Vec<i32>`（如 `[2,0,3,1]`，解析数字数组坏 JSON 回 `default_order()`）。≥ 6 条持久化测试。
6. **拖拽手势防冲突纯判定 `can_drag_island(hit_kind: i32, over_island_handle: bool, mods: i32) -> bool` 或规则说明**：防止与 bar 水平拖动 `xoff` 或槽位拖动重排冲突（建议契约明确：用 **Alt + 拖动岛背景** 或菜单「岛顺序」子菜单「上移/下移/重置」触发重排，避免在默认拖拽手势上与现有 `xoff` 拖拽冲突！菜单方式最稳：`cmd` 子菜单「岛顺序」提供几个预设顺序或上下移按钮）。模型提供菜单辅助 `swap_adjacent(order, pos: i32)` 交换相邻两项供菜单按钮用（测试交换第 0/1 项）。

## 契约（给 integrator）
1. `main.blood` 在计算 `arr = arrange_full(...)` 之后加一行 `arr = tidebar.island_order.apply_to_arr(arr, island_order)`（若变量名 `arr` 有多个赋值点（main 循环里和 `pf_ev` 计算处），把 grep 到的 `arrange_full` 全部调用点列全并在每处后套一行 `apply_to_arr` —— 保证绘制和命中计算用同一重排后的 `arr`！）。
2. 持久化 `%APPDATA%\Tidebar\island-order.json`（`Win.write_atomic` + 读文件）与菜单项：按 `MENU-IDS.md` 登记新子菜单「岛顺序」（cmd 用 **502..506** 段在 `MENU-IDS.md` 追加登记：502=默认顺序重置、503=应用岛后移/循环移到末尾、504=时钟岛移到最左、505=顺时针轮换岛顺序，菜单全部在顶级新子菜单「岛顺序」或外观菜单里，**不进「面板与工具」**）——用菜单点选顺序的方式零手势冲突、可直接用 verify 脚本点菜单黑盒测试验证 `bar_w` 不变而像素位置变化/顺序持久化跨重启！写出完整菜单与 cmd 处理片段并在仓库外临时副本跑 `blood check` 验证。commit 仅你的新文件（和 `MENU-IDS.md` 追加登记行），worker_done 简明回报。目标 30 分钟。
