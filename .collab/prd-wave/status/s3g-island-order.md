# S3g — PRD X-02 剩余「岛间拖拽排序并持久化岛顺序」纯模型

工作树：`C:/Users/18225/orca/workspaces/Tidebar/s3-shortcuts`（分支 `TryWorld2026/s3-shortcuts`，已 `git merge main` 到 `bc26d4c`）
契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-ISLAND-ORDER.md`
共享：`MENU-IDS.md` 已追加登记 **503–507**（「岛顺序」顶级子菜单）
安全：CPU 静默窗口期间只跑 `blood check` 与 `blood test -k island_order`；未运行 `tidebar.exe` / GUI verify / taskkill / 模拟输入；未跑全量 `blood test` / `blood build`。

## 状态：实现与验证完成（2026-12-29 04:16）— commit `a9ecfb81800a641728acc7312e199f78a2fd48f1`

提交：`a9ecfb8`（分支 `TryWorld2026/s3-shortcuts`，基于已 `git merge main` 的 `bc26d4c`；仅 1 个新文件 `src/island_order.blood`，1068 行；未改任何现有仓库文件；未 push、未 merge main）。干跑副本 `D:/18225/Temp/s3g-dry/` 未提交。

### 交付文件（仓库内仅新建 1 个）
- **`src/island_order.blood`**（`namespace tidebar.island_order`，纯模型，零 extern service）
  - 常量 `ISL_APPS=0 / ISL_CLOCK=1 / ISL_DESK=2 / ISL_SYS=3 / ISL_COUNT=4`；**overflow 岛不参与排序、固定紧贴 apps 右侧**（与 `arrange_full` 一致）
  - `default_order()` = `[0,1,2,3]`（与 `arrange_full` 默认左→右 apps/clock/desk/sys 逐像素一致）
  - 顺序操作（全部返回合法排列）：`sanitize_order`、`is_permutation`、`is_default`、`move_before`、`move_to_index`（16 组合逆操作复原）、`move_island_to_front/end`、`swap_adjacent`、`rotate_order`、`island_name`
  - **`apply_to_arr(arr, order) -> Arrangement`**（`@derive(Copy)`）：按 `order` 重排可见岛 x 与 `bar_w`；`group_gap_of(arr)` 与顺序无关地从当前 `Arrangement` 推断 `group_gap`；默认顺序输出与 `arrange_full` 逐字段一致（32 种可见性组合测试）；任意顺序 `bar_w` 不变；隐藏岛不占位；全隐藏 `bar_w=0`
  - `drop_target_index(order, centers_x, pointer_x)`：最近中心规则（正中平局取左），0..3；配 `move_to_index` 幂等稳定
  - `order_to_json` / `order_from_json`：规范 `[2,0,3,1]`；坏 JSON 回退 `default_order()`；合法脏数组 sanitize
  - **32 条测试**全绿

### 关键发现（写入契约 §2）
- `tidebar.layout.hit_test`（apps 分支用 `rx >= 0` 且 `lx = rx`）与 `main.blood` 两处 hover 判定（`in_pill` 约 766 行、`in_apps` 约 3353 行）假设 apps 胶囊在 x=0；非默认顺序需 3 处 `apps_x` 偏移补丁（默认顺序 `apps_x=0` 时零变化）。契约给出精确片段并已含在干跑副本验证。

### 契约接线（CONTRACT-ISLAND-ORDER.md §3）
- 纯 Blood 无需改 `package.blood`；`main.blood`：3 个持久化 helper（`%APPDATA%\Tidebar\island-order.json`，`settings.dir()` + `Win.write_atomic`）、`let island_order = island_order_load()`、2 处 `arrange_full`（`init_arr` 约 1274 行与主循环 `arr` 约 1519 行）包 `apply_to_arr`、`cmd 503–507` 处理、§2 三处 apps_x 补丁
- `win/comp_host.cpp`：顶级子菜单「岛顺序」（503 默认重置 / 504 应用岛移到末尾 / 505 时钟岛移到最左 / 506 顺时针轮换 / 507 逆时针轮换），**不进「面板与工具」**；`verify-panels`/`verify-startmenu` 数量断言不受影响
- **编号冲突处理**：任务原文写 502–506，但 `MENU-IDS.md` 中 502 已被 S1e（剪贴板一键清空）占用 → 顺延为 **503–507** 并已登记
- 手势防冲突：菜单点选为主（与 `xoff` 拖拽 / 槽位重排零冲突）；`drop_target_index`+`move_to_index` 预留给未来 Alt+拖动

### 验证
- [x] 仓库 `blood check` → `ok: check`
- [x] 仓库 `blood test -k island_order` → `listed=0 picked=32 executed=32 passed=32 failed=0 skipped=0 refused=0`（首轮 2 条失败已修：`group_gap_of` 改为按 x 排序与顺序无关；修正 1 条测试断言）
- [x] 仓库外干跑副本 `D:/18225/Temp/s3g-dry/repo`（当前 main + 全套补丁含 `layout.hit_test` / `main.blood` / `comp_host.cpp`）：`blood check` → `ok: check`
- [ ] 干跑 `blood build` 与全量 `blood test`：按 CPU 静默纪律未跑
