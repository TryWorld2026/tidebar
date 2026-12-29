# CONTRACT — PRD X-02 剩余：岛间拖拽排序与持久化岛顺序（`src/island_order.blood`）

> 工作树：`C:/Users/18225/orca/workspaces/Tidebar/s3-shortcuts`（分支 `TryWorld2026/s3-shortcuts`，已 `git merge main` 到 `bc26d4c`；**commit `a9ecfb81800a641728acc7312e199f78a2fd48f1`** 仅 1 个新文件 `src/island_order.blood`（1068 行），未 push/未 merge）
> 本任务**仅新建** `src/island_order.blood`（`namespace tidebar.island_order`，纯模型，零 extern service，未改任何现有仓库文件）；共享 `MENU-IDS.md` 已追加登记 **503–507**。
> 安全：CPU 静默窗口期间只跑 `blood check` 与 `blood test -k island_order`；**未** 运行 `tidebar.exe`、未 GUI verify、未 taskkill、未模拟输入；未跑全量 `blood test` / `blood build`。

## 0. 验证结果

- 仓库 `blood check` → `ok: check`
- 仓库 `blood test -k island_order` → **32/32 全绿**（`picked=32 executed=32 passed=32 failed=0`）
- 仓库外干跑副本 `D:/18225/Temp/s3g-dry/repo`（当前 main + 本契约 §3 全套补丁：`island_order.blood` + `layout.hit_test` apps_x + `main.blood` helpers/state/两处 `arrange_full` 包装/cmd 503–507/3 处 hover apps_x + `comp_host.cpp`「岛顺序」子菜单）：`blood check` → `ok: check`
- 干跑 `blood build` / 全量 `blood test`：按协调者 CPU 静默窗口纪律**未发起**（纯 Blood 模块，仿真验证由 `blood test -k island_order` 的 32 条几何/回归测试覆盖）

## 1. `src/island_order.blood` 公共 API（`namespace tidebar.island_order`）

| 项 | 说明 |
|---|---|
| `ISL_APPS=0` / `ISL_CLOCK=1` / `ISL_DESK=2` / `ISL_SYS=3` / `ISL_COUNT=4` | 4 个可排序岛；**overflow 岛不参与排序**，固定紧贴 apps 岛右侧（与 `arrange_full` 一致，`orders` 与测试已覆盖） |
| `default_order() -> Vec<i32>` | `[ISL_APPS, ISL_CLOCK, ISL_DESK, ISL_SYS]` —— 与 `arrange_full` 默认左→右（apps, [overflow], clock, desk, sys）逐像素一致（测试实测坐标序） |
| `island_name(id) -> str` | `应用` / `时钟` / `桌面` / `系统`（未知 → `""`） |
| `is_permutation(order) -> bool` | 长度 4 且 0..3 各一次 |
| `sanitize_order(order) -> Vec<i32>` | 去重、剔除 `<0`/`>=4`，缺失岛按默认顺序补到末尾 → 恒为 0..3 的排列。`[2,2,9]` → `[2,0,1,3]`；`[]` → `[0,1,2,3]` |
| `is_default(order) -> bool` | `sanitize_order(order)` 等于默认顺序（`[0,1,2,3]`、`[0,1,2]`、`[]` → true） |
| `move_before(order, dragged, target) -> Vec<i32>` | 把 `dragged` 插到 `target` 之前；`dragged==target`/非法 id 返回 sanitized 原序。`[0,1,2,3]` 0→3 前 = `[1,2,0,3]`；3→1 前 = `[0,3,1,2]` |
| `move_to_index(order, from, to) -> Vec<i32>` | 下标 `from` 移到下标 `to`（`from`/`to` 夹取 0..3）；`[0,1,2,3]` 0→3 = `[1,2,3,0]`；3→0 = `[3,0,1,2]`；`move_to_index(moved, to, from)` 精确复原（全 16 组合测试） |
| `move_island_to_front(order, id)` / `move_island_to_end(order, id)` | 移到最左 / 最右（菜单 505 / 504） |
| `swap_adjacent(order, pos) -> Vec<i32>` | 交换 `pos` 与 `pos+1`（`pos` 0..2，越界不变；两次交换复原） |
| `rotate_order(order, forward: bool) -> Vec<i32>` | 循环轮换：forward `[a,b,c,d]→[b,c,d,a]`；backward → `[d,a,b,c]`；4 次复原（菜单 506 / 507） |
| `group_gap_of(arr: Arrangement) -> f32` | 从任意已布局 `Arrangement`（`arrange_full` 或上次 `apply_to_arr` 结果）**与顺序无关地**推断 `group_gap`：取所有可见段（apps/overflow/clock/desk/sys）按 x 排序，相邻段间距即 gap；<2 段 → 0 |
| `apply_to_arr(arr: Arrangement, order: Vec<i32>) -> Arrangement` | **核心**：返回按 `sanitize_order(order)` 从左到右重排的 `Arrangement`（`@derive(Copy)` 字段全部复制，仅重写 `*_x` 与 `bar_w`）：可见岛依次按 gap 摆放；隐藏岛不占位、`x=0`；overflow 在 apps 可见时紧跟 apps 右侧（+gap）；`bar_w` = 最后可见段右缘（全隐藏 → 0）。**默认顺序输出与输入 `arrange_full` 逐字段一致（<0.001 DIP，32 种可见性组合实测）**；任意顺序下 `bar_w` 不变（仅交换位置） |
| `drop_target_index(order, island_centers_x: Vec<f32>, pointer_x: f32) -> i32` | 拖拽落点：最近中心规则（指针刚好在两中心正中时保留左侧/较小下标），返回 0..3（无中心 → 0；按 `order`/centers 较短长度夹取）；配 `move_to_index` 稳定幂等 |
| `order_to_json(order) -> str` / `order_from_json(s) -> Vec<i32>` | 规范 JSON `[2,0,3,1]`；解析允许 ASCII 空白；坏 JSON（缺括号/非整数/逗号错误/空数组/超长数字）→ `default_order()`；合法整型数组经 `sanitize_order`（`[2,2,0,1]` → `[2,0,1,3]`、越界值丢弃） |

## 2. 关键发现：重排 apps 岛后需要 3 处 `apps_x` 偏移补丁（默认顺序零变化）

`tidebar.layout.hit_test` 与 `main.blood` 的两处悬停判定原先假设 apps 胶囊从 `x = 0` 开始；一旦 `apply_to_arr` 把 apps 岛排到别的位置，需要以下补丁（**默认顺序 `apps_x == 0` 时与原行为完全等价**；已含在干跑副本中 `blood check` 通过）：

**(a) `src/layout.blood` `hit_test()`（约 207 行）**：
```blood
    if arr.apps_visible && rx >= arr.apps_x && rx <= arr.apps_x + arr.apps_w {
        let lx = rx - arr.apps_x
```

**(b) `src/main.blood` `draw_frame` 箭头/热区（约 766–778 行）**：
```blood
        let pill_hx = hover_x - arr.apps_x
        let in_pill = hover_on && hover_x >= arr.apps_x && hover_x <= arr.apps_x + arr.apps_w
        if in_pill {
```
并把该块内两处 `hover_x - pcx` / `hover_x - ncx` 改为 `pill_hx - pcx` / `pill_hx - ncx`：
```blood
            let p_hot = in_pill && tidebar.layout.absf(pill_hx - pcx) <= sp.arrow_w * 0.5 + 4.0
            let n_hot = in_pill && tidebar.layout.absf(pill_hx - ncx) <= sp.arrow_w * 0.5 + 4.0
```

**(c) `src/main.blood` `draw_frame` 图标悬停（约 3353 行）**：
```blood
        let in_apps = hover_on && hover_x >= arr.apps_x && hover_x <= arr.apps_x + arr.apps_w && hover_y >= -8.0 && hover_y <= sp.pill_h + 8.0
```
（其余 `arr.apps_x` 使用点如 `cx = px0 + arr.apps_x + s.x`、`hover_pill` 目标 `arr.apps_x + sx.x`、`lift_target(arr.apps_x…)`、`slot_rel_cx`、`overflow_x`/`clock_x`/`desk_x`/`sys_x` 锚点均已按真实 x 计算，无需改。）

## 3. integrator 接线（当前 main `bc26d4c` 锚点；干跑 `blood check` 通过）

### 3.1 无需改 `package.blood` / C++ 依赖（纯 Blood，零 extern）

### 3.2 `src/main.blood`

**(a) `priv fn run_app()` 之前加入 3 个持久化 helper**：
```blood
// X-02/S3g: persisted island order (%APPDATA%\Tidebar\island-order.json).
priv fn island_order_path() -> str needs { std.sys.Env } {
    let d = tidebar.settings.dir()
    if d == "" { return "" }
    "$d\\island-order.json"
}

priv fn island_order_load() -> Vec<i32> needs { std.sys.Env, std.sys.Fs } {
    let p = island_order_path()
    if p == "" { return tidebar.island_order.default_order() }
    if !(std.sys.Fs.exists(p) ?? false) { return tidebar.island_order.default_order() }
    let text = std.sys.Fs.read_text(p) ?? ""
    tidebar.island_order.order_from_json(text)
}

priv fn island_order_save(order: Vec<i32>)
    needs { std.sys.Env, std.sys.Fs, std.mem.Arena, tidebar.bridge.Win } {
    let d = tidebar.settings.dir()
    let p = island_order_path()
    if p == "" { return }
    let _ = std.sys.Fs.make_dir_all(d) ?? ()
    let text = tidebar.island_order.order_to_json(order)
    let cp = std.ffi.CStr.from_str(p) catch { std.Malformed {} => c"" }
    let ct = std.ffi.CStr.from_str(text) catch { std.Malformed {} => c"" }
    let _ = tidebar.bridge.Win.write_atomic(cp.as_ptr(), cp.len(), ct.as_ptr(), ct.len())
}
```

**(b) 状态（`let cfg = if reset_flag { ... } else { tidebar.settings.load() }` 之后）**：
```blood
    // X-02/S3g: persisted left-to-right island order (default apps / clock / desk / sys).
    let island_order: Vec<i32> = island_order_load()
```

**(c) `arrange_full` 全部调用点（grep 共 2 处，全部包一层 `apply_to_arr` 保证绘制/命中/窗口宽度一致）**：
- 初始化（约 1274 行）：
```blood
    let init_arr = tidebar.island_order.apply_to_arr(
        tidebar.layout.arrange_full(sp, init_vis, show_clock, show_desk, show_apps && init_n > init_vis, show_sys), island_order)
```
- 主循环（约 1519 行）：
```blood
        let arr = tidebar.island_order.apply_to_arr(
            tidebar.layout.arrange_full(sp, n_vis, show_clock, show_desk, ov_count > 0, show_sys), island_order)
```
（随后 `panel_frame`/`ov_frame`/`prev_frame`/`draw_frame`/`hit_test` 全部消费同一个重排后的 `arr`。）

**(d) 菜单命令 `cmd 503–507`（在 `} else if cmd == 160 {` 之前插入；若其它 worker 的 350–354/360–459/501 分支已在此处，则紧随其后并列 `else if`）**：
```blood
                    } else if cmd >= 503 && cmd <= 507 {
                        // X-02/S3g: island order submenu (503 reset / 504 apps end /
                        // 505 clock front / 506 rotate fwd / 507 rotate back).
                        if cmd == 503 {
                            island_order = tidebar.island_order.default_order()
                        } else if cmd == 504 {
                            island_order = tidebar.island_order.move_island_to_end(island_order, tidebar.island_order.ISL_APPS)
                        } else if cmd == 505 {
                            island_order = tidebar.island_order.move_island_to_front(island_order, tidebar.island_order.ISL_CLOCK)
                        } else if cmd == 506 {
                            island_order = tidebar.island_order.rotate_order(island_order, true)
                        } else {
                            island_order = tidebar.island_order.rotate_order(island_order, false)
                        }
                        island_order = tidebar.island_order.sanitize_order(island_order)
                        island_order_save(island_order)
                        repaint = true
                    } else if cmd == 160 {
```
（`run_app` `needs` 已含 `std.sys.Env`、`std.sys.Fs`、`std.mem.Arena`、`tidebar.bridge.Win`，无需新增；`tidebar.island_order` 纯函数无 needs。）

**(e) §2 的 3 处 `apps_x` 偏移补丁**：`src/layout.blood` `hit_test`；`src/main.blood` 两处 hover 判定（见 §2）。

### 3.3 `win/comp_host.cpp`：顶级子菜单「岛顺序」（`cmd 503–507`，**不进「面板与工具」**）

在 `AppendMenuW(m, MF_STRING, 160, L"打开设置文件夹");` 之前插入（§2 的「安全与任务栏」子菜单之后；若其它 worker 已加「电源」「游戏」子菜单，并列放置即可）：
```cpp
        // X-02/S3g: island order submenu (cmd 503..507). Top-level, NOT in 面板与工具.
        HMENU mio = CreatePopupMenu();
        AppendMenuW(mio, MF_STRING, 503, L"默认顺序（应用·时钟·桌面·系统）");
        AppendMenuW(mio, MF_STRING, 504, L"应用岛移到末尾");
        AppendMenuW(mio, MF_STRING, 505, L"时钟岛移到最左");
        AppendMenuW(mio, MF_STRING, 506, L"顺时针轮换岛顺序");
        AppendMenuW(mio, MF_STRING, 507, L"逆时针轮换岛顺序");
        AppendMenuW(m, MF_POPUP | MF_STRING, reinterpret_cast<UINT_PTR>(mio), L"岛顺序");
```
- 不触碰「面板与工具」列表（`verify-panels` / `verify-startmenu` 数量/顺序断言不受影响）；顶级菜单新增子菜单「岛顺序」。
- **编号说明**：任务原文写 502–506，但 `MENU-IDS.md` 中 **502 已被 S1e（剪贴板一键清空）占用**，故按表规则顺延为 **503–507**；已在 `MENU-IDS.md` 追加登记行（`503–507 = 「岛顺序」子菜单（X-02 / S3g）`）。

### 3.4 拖拽手势防冲突（为何用菜单而非默认拖拽）

现有默认手势已被占用：Dock 背景水平拖动 = `xoff` 整条 bar 平移；应用图标拖动 = 槽位顺序重排；因此**岛顺序改由菜单 `503–507` 点选触发**（零冲突、便于黑盒 verify 点菜单验证「`bar_w` 不变而像素顺序变化 / 跨重启持久化」）。
- 模型已备好 `drop_target_index(order, centers_x, pointer_x)` + `move_to_index(order, from, to)`：若后续要加拖拽手势，建议用 **Alt + 拖动岛背景**（勿用裸左键拖岛背景，避免与 `xoff` 冲突），拖动结束调用 `move_to_index` → `sanitize_order` → `island_order_save`。
- `swap_adjacent(order, pos)` 可作菜单「上移/下移」按钮：`swap_adjacent(order, idx - 1)` 左移、`swap_adjacent(order, idx)` 右移。

## 4. 持久化与行为

- 文件：`%APPDATA%\Tidebar\island-order.json`，内容规范化为 `[0,1,2,3]`（如 `[1,2,3,0]`）；原子写复用 `tidebar.bridge.Win.write_atomic`（tmp + flush + `MoveFileEx(REPLACE_EXISTING)`）。
- 读取：文件缺失/损坏/不可读 → `default_order()`；合法但乱序数组 → `sanitize_order` 后仍是合法排列；启动即加载，**默认 `[0,1,2,3]` 时与现有布局逐像素一致**。
- `--reset` 语义：目前仅重置 settings；如需同时重置岛顺序可在 `reset_flag` 分支加 `island_order_save(tidebar.island_order.default_order())`（可选）。

## 5. 测试清单（32 条 `test "island_order …"`）

默认顺序与 `arrange_full` 左→右一致；`sanitize_order` 去重/补全/恒为排列；`move_before` 示例/同 id/非法 id/sanitized 输入；`move_to_index` 前后向/夹取/全 16 组合逆操作复原；`is_default`；`group_gap_of`（默认/overflow/单岛/已重排布局仍可推断）；`apply_to_arr` 默认顺序 32 种可见性组合恒等；交换 apps/clock `bar_w` 不变；逆序 `sys…apps`；隐藏 clock 无空位；隐藏 apps 时钟居左；overflow 在任意顺序紧贴 apps；全隐藏 `bar_w=0`；非法 order 按 sanitize；双交换复原（`swap_adjacent` 与 `move_to_index` 往返）；全部 16 个 `move_to_index` 排列 `bar_w` 不变且不重叠；`drop_target_index` 最近中心/正中平局取左/空与长度夹取；拖拽落点幂等稳定；`order_to_json` 规范化；`order_from_json` 往返/空白；坏 JSON 13 种回退默认；合法脏数组 sanitize；`swap_adjacent` 互换/复原；`rotate_order` 4 次复原/前后向互逆；菜单 helper 移首/移尾；菜单 4 预设 `bar_w` 不变且顺序一致；`is_permutation` 拒绝畸形。

## 6. 黑盒验证建议（verify 脚本）

1. 启动 → 右键 Dock 菜单 → 「岛顺序」→ 点 505（顺时针轮换）：截图/窗口矩形断言 `bar_w`（窗口宽度）不变、各岛像素位置顺序变化；再点 503 恢复默认。
2. 点 504（应用岛移到末尾）→ 重启 Tidebar → 断言 `island-order.json` 为 `[1,2,3,0]`、布局仍为时钟→桌面→系统→应用；点 503 后文件回到 `[0,1,2,3]`。
3. 默认未操作任何菜单时，布局/截图与基线逐像素一致（`island-order.json` 不存在时）。
