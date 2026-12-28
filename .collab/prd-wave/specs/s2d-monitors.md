你是 Tidebar PRD 冲刺的并行子工作树 worker（续作任务，沿用你当前工作树）。**Integration Pass 1 integrator 正在独占运行 Tidebar GUI 测试 —— 你绝对禁止运行 `tidebar.exe`、禁止 GUI verify、禁止 `taskkill`、禁止模拟鼠标/键盘！** 验证用 `blood check`、`blood test -k <你的模块>`（优先 -k）以及你自己的独立探针 exe（只在临时目录操作、不碰真实程序与用户设置）。
先在工作树 `git status` 确认干净后 `git merge main` 对齐最新 main。只改/新建分配给你的文件；绝不 push/merge main。共享契约/status 写主工作树绝对路径 `E:/CodingXM/Tidebar/.collab/prd-wave/...`。Blood：`let` 可重赋值、无 `let mut`、`mut` 参数、无分号、`while`、顶层 `test`；含 `str` 的 struct 不加 `@derive(Copy)`。

# S2d：多显示器支持 —— 显示器枚举 TU（`win/monitors.cpp`）与每屏布局/Open apps 策略模型（PRD `A-11`/`X-02`/`A-09`）
状态文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/status/s2d-monitors.md`
契约文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-MONITORS.md`

## 严格文件边界（全部新建；不改任何现有文件）
- `win/monitors.cpp`（独立 C++20 TU，纯 C ABI `tb_mon_*`，纯 Win32 `user32`，不 include `native.h`）
- `src/monitor_bridge.blood`（namespace `tidebar.bridge_mon`，声明 `Native` 服务）
- `src/monitor_policy.blood`（namespace `tidebar.monitor_policy`：纯布局与策略模型 + ≥ 18 条测试）
- `tools/verify-monitors.py`（独立只读探针验证显示器枚举数值合理与一致性）
共享：`CONTRACT-MONITORS.md`、`status/s2d-monitors.md`。

## 交付 A：`win/monitors.cpp`（只读显示器信息，无副作用）
用 `EnumDisplayMonitors` 枚举全部显示器：每台记录物理像素 `rcMonitor`（x,y,w,h）、物理像素 `rcWork` 工作区（排除任务栏区域——若原生 Windows 任务栏占底部则 rcWork.bottom 小于 rcMonitor.bottom）、`GetDpiForMonitor`（`shcore.dll`？`GetDpiForMonitor` 在 `Shcore.lib`——**`shcore` 是否在 `package.blood` `libs` 里？查 `package.blood` libs：有 `powrprof`、有 `dxva2` 等，查有没有 `shcore`！没有 `shcore` 就**不要**用 `GetDpiForMonitor`，改用 `GetDC(hwnd)` + `GetDeviceCaps(LOGPIXELSX)` 或 `GetDpiForWindow`（`user32` Win10+ 在 user32.dll 有导出！用 `GetDpiForWindow(desktop_hwnd)` 或对每个显示器用 `GetDpiForWindow` 对在该屏的窗口/回退系统 DPI `GetDpiForSystem` —— 全部 `user32` 函数零新库！）拿 DPI scale），并判断 `MONITORINFOF_PRIMARY` 是否主屏。
导出（先 `refresh()` 刷新缓存，返回显示器数量）：
- `int32_t tb_mon_refresh(void)` → 显示器数量（缓存数组）；
- `int32_t tb_mon_count(void)`；
- `float tb_mon_x(int32_t i)`、`float tb_mon_y(int32_t i)`、`float tb_mon_w(int32_t i)`、`float tb_mon_h(int32_t i)`（`rcMonitor` 物理像素，跨屏虚拟坐标含负 x）；
- `float tb_mon_work_x(int32_t i)`、`work_y`、`work_w`、`work_h`（`rcWork` 物理像素）；
- `int32_t tb_mon_is_primary(int32_t i)`（1/0）、`float tb_mon_scale(int32_t i)`（DPI 缩放如 1.0/1.5，无 `shcore` 时按显示器中心 `MonitorFromPoint` + `GetDpiForWindow` 或系统 DPI 返回合理 scale 注释写清）；
- `int32_t tb_mon_index_for_point(int32_t px, int32_t py)`（给定屏幕物理像素点返回所属显示器缓存索引，`MonitorFromPoint` + 遍历匹配句柄，找不到返回 -1）。
越界全部返回 0.0f/0 安全，不崩。
探针 `verify-monitors.py`：编译链接 `win/monitors.cpp`（只链 `user32`）→ 跑探针断言 `count >= 1`、主屏恰好 1 台（`sum(is_primary) == 1`）、每台 `w > 0 && h > 0` 且 `work_w <= w`、`work_h <= h`、屏幕中心点 `tb_mon_index_for_point` 返回对应自身索引 i、负坐标外点安全处理。只读安全可运行。

## 交付 B：`src/monitor_policy.blood`（纯模型 + ≥ 18 条测试）
1. 每屏显示策略与 Dock 目标矩形计算：
   - 配置枚举常量：`MON_ONLY_PRIMARY = 0`（仅主屏显示 Dock）、`MON_ALL_SCREENS = 1`（每屏显示 Dock）；
   - `DockTarget { x: f32, y: f32, w: f32, h: f32 }`；`dock_rect_for_monitor(work_x, work_y, work_w, work_h, scale, bar_w_dip, bar_h_dip, pos_top: i32, margin_dip: f32) -> DockTarget`（把 DIP 尺寸乘该屏 scale 转物理像素，水平居中于该屏 work area：`x = work_x + (work_w - w*scale)/2`（若 work_w 很小夹取在 work area 内），底部停靠 `y = work_y + work_h - h*scale - margin*scale`，顶部停靠 `y = work_y + margin*scale`）；测试底部/顶部、多屏非零原点（第二屏 x=2560 偏移与负 x=-1920 左屏）、DPI 1.0/1.25/1.5 尺寸换算、bar 宽超 work_w 夹取不越界。
2. **每屏独立配置覆盖模型**：`PerMonOverride { mon_key: i32, xoff_dip: i32, tier: i32, has_override: i32 }`（用平行 Vec 或简单 struct 列表存各屏偏移与尺寸档覆盖）：纯函数 `xoff_for_override(overrides: Vec<PerMonOverride>, mon_id: i32, fallback_xoff: i32) -> i32`（无覆盖回退全局默认）、`apply_xoff_override(mut list: Vec<PerMonOverride>, mon_id: i32, xoff: i32) -> Vec<PerMonOverride>`（按 `mon_id` 唯一 upsert 不重复、长度保持更新）+ `to_json/from_json` 简单持久化（键值行或 JSON，测试 upsert 去重、两屏独立偏移互不干扰、解析坏数据回空）。
3. **每屏 Open apps 窗口可见性纯策略（补充 S6c 的模型或独立细化）**：`WindowMonitor { center_x: i32, center_y: i32, monitor_id: i32 }`，`visible_for_screen(wm, screen_mon_id, policy) -> bool`（policy 0 全部窗口显示、policy 1 仅该屏窗口显示），测试跨屏中心判定。

## 契约（给 integrator）
写清当前 Tidebar 架构是**单主 HWND**（`TB_MAX_SURFACES=16`、单实例 Mutex）：完整「每屏独立 HWND」属于较大的架构扩展，本轮提供的是 **①真实显示器枚举与 DPI/工作区原语 ②可持久化的每屏配置模型 ③单主窗口跨屏/换屏定位策略**；给 integrator 两个级别的接线片段：
- 立即可用低风险级（推荐本轮做）：①`main.blood` 启动时或热键切换 `--screen=N`（或 Dock 菜单「移到下一显示器」cmd 分配 **321** 放顶级菜单「移到下一显示器」不进「面板与工具」）：用 `tb_mon_refresh/count` 读下一台显示器的 `work` 矩形与 scale，算出 `xoff` / 停靠偏移使 bar 居中移到目标显示器工作区（注意主窗口贴边定位 `set_window` 用 `pos` 与 `work_w`，给出如何把目标显示器 x 偏移传递给 `main` 现有定位路径的建议：读 `main.blood` 的 `xoff` / `Win.set_xoff` 与 `comp_host` 定位函数——若 `comp_host` 的窗口定位只贴主屏 `rcWork`，在契约给出 comp_host 加一个 `g_monitor_index` / `tb_set_monitor_index(idx)`（用 `EnumDisplayMonitors` 选第 idx 台显示器的 `rcWork` 替代主屏 `rcWork` 计算窗口 left/top）的 8 行 C++ 代码片段 + `main.blood` cmd 321 切显示器时调用它的片段，在仓库外临时副本编译验证 `cl /Zs` 或 `blood build` 链接）；
- 每屏多 HWND 完整架构列为后续说明（诚实不吹单 HWND 已多屏）。
commit 你的新文件，worker_done 简明回报。目标 35 分钟。
