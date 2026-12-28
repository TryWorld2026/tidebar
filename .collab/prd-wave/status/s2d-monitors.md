# S2d 状态 — 多显示器支持（A-11 / X-02 / A-09）：显示器枚举 TU + 每屏布局/策略模型

- 负责人：S2（s2-clip-session），后续任务 `task_a3a1a3b1470c` / dispatch `ctx_20390e57f701`
- 工作树：`C:\Users\18225\orca\workspaces\Tidebar\s2-clip-session`，分支 `TryWorld2026/s2-clip-session`，已 `git merge main` 到 `d3f1221`
- 契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-MONITORS.md`（含 package.blood / comp_host.cpp / main.blood 精确补丁、可选的每屏覆盖与多 HWND 边界说明、验收清单）

## 当前状态：完成（已 commit `ac8bd12`，待 integrator 合入契约补丁与 Hub 实机验收）

### 新增文件（全部新建，未改任何现有文件；未运行 tidebar.exe / 任何 GUI / 输入模拟）
- `win/monitors.cpp`：纯 `user32` 只读显示器枚举（不链 `shcore`/`gdi32`、不改 libs）：`EnumDisplayMonitors` 缓存（主屏优先，再 left/top 排序）、`rcMonitor`/`rcWork` 物理像素、`GetDpiForWindow`/`GetDpiForSystem` DPI scale、`MONITORINFOF_PRIMARY`、`MonitorFromPoint` 点命中（半开区间兜底，屏幕外 -1）、`tb_mon_current_index`（主窗口中心所在屏，只读）、显式 `tb_mon_move_window` 后备（同时移动 `TidebarGlassWnd` + `TidebarShadowWnd`；探针不调用）。
- `src/monitor_bridge.blood`：`tidebar.bridge_mon.Native`（refresh/count/x/y/w/h/work_*/is_primary/scale/index_for_point/current_index/move_window + comp_host 补丁提供的 `set_monitor_rect`）。
- `src/monitor_policy.blood`：`DockTarget` + `dock_rect_for_monitor`（bottom/top、DPR 1.0/1.25/1.5、非零/负原点、宽度/高度/边距夹取、退化输入安全）、`MON_ONLY_PRIMARY/MON_ALL_SCREENS` + `dock_screen_indices`、`PerMonOverride` + `xoff_for_override`/`tier_for_override`/`apply_xoff_override`（唯一 upsert + 去重 + 保留 tier）/`clean_overrides`/`to_json`/`from_json`（坏数据回空 + 清洗夹取）、`MonRect`/`WindowMonitor`/`monitor_of_point`/`window_monitor_for_rect`/`visible_for_screen`（policy 0/1 跨屏中心判定）；**24 条测试全绿**。
- `tools/verify-monitors.py`：编译 `win/monitors.cpp` + 生成只读探针（仅链 `user32`），断言 count>=1、恰 1 主屏且排首、几何为正且 work 在 monitor 内、scale∈[1,8]、每屏中心/左上角点命中自身、远负/屏幕外点 -1、越界 getter 返回 0、二次 refresh 稳定、current_index 合法；不创建窗口、不发输入、不调 move_window。

### 验证记录
- `blood check` → `ok: check`
- `blood test -k monitor_policy` → **`24/24 passed`**
- `python tools/verify-monitors.py` → **`monitors 17/17 PASS`**（exit 0）。本机实测：`count=1 rect=(0,0 2560x1600) work=(0,48 2560x1552) primary=1 scale=1.500`（任务栏 48px 排除；DPI 由 WindowFromPoint→GetDpiForWindow 得 144/96=1.5）；中心/左上角命中；远负点 -1；越界 0；`current_index=-1`（只读，未发现窗口）。
- clang++ `-std=c++20 -O2 -fsyntax-only -Wall -Wextra win/monitors.cpp`（MinGW 目标，需 `_WIN32_WINNT=0x0A00` 暴露 GetDpiForWindow/GetDpiForSystem）→ 通过
- clang++ `--target=x86_64-pc-windows-msvc -std=c++20 -O2 -fsyntax-only -DNDEBUG -DWINRT_LEAN_AND_MEAN win/monitors.cpp` → 通过
- 契约补丁自检（临时副本）：仅 S2d（package.blood + main.blood + comp_host.cpp）→ `blood check` ok；打补丁后的 `win/comp_host.cpp` clang MSVC 目标 `-fsyntax-only` exit 0；S2+S2b+S6+S2c+S2d 全叠加 → `blood check` ok
- 全量 `blood test`：**未运行**——Integration Pass 1 integrator 正独占运行 Tidebar GUI 测试，按本轮指示「优先 `-k`、禁止干扰 GUI 时序」只跑模块测试与独立探针；待 GUI 集成窗口结束后由 lead/后续门禁跑全量（本任务无既有模块改动，风险仅新文件）

### 待办
- [x] commit `ac8bd12`（分支 `TryWorld2026/s2-clip-session`，仅 4 个新文件）并回报 worker_done
- [ ] integrator 合入契约 §2/§3/§4 补丁后由 Hub 实机验收（双屏/混合 DPI/负坐标/菜单 321/`--screen=N`）

### 诚实边界
- 单主 HWND 架构；不实现每屏多 Dock 实例；`MON_ALL_SCREENS`/每屏 `DockTarget` 为模型准备。
- 无 `shcore`：scale 由 user32 `WindowFromPoint→GetDpiForWindow`（→主窗口→`GetDpiForSystem`）推断；混合 DPI 且副屏中心无窗口时可能回退系统 DPI。
- `--screen=N` 为 0 基缓存索引（主屏优先再 left/top）；选中屏不跨重启持久化（除非带 flag）；每屏覆盖持久化与每屏 Open apps 过滤为可选下一步（模型已测）。
- 本机仅单显示器 2560x1600@150%；多屏/负坐标/混合 DPI 由纯模型单测与代码路径覆盖，实机验收待 Hub。
