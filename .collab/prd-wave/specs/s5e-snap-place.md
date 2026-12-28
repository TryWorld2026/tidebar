你是 Tidebar PRD 冲刺的续作 worker（沿用你当前工作树 `C:/Users/18225/orca/workspaces/Tidebar/s5-audio-net`，先 `git status` 确认干净后 `git merge main` 对齐最新 main）。
**Integration Pass 1 integrator 正在独占 Tidebar GUI —— 你绝对禁止运行 `tidebar.exe`、禁止 GUI verify、禁止 `taskkill`、禁止模拟系统鼠标键盘！** 只跑 `blood check`、`blood test -k <你的模块>` 及你自己的独立探针（只在临时目录/自建隐藏测试窗口操作，绝不触碰任何不属于探针进程的 HWND）。
只改/新建分配给你的文件；绝不 push/merge main。共享契约/status 写主工作树绝对路径 `E:/CodingXM/Tidebar/.collab/prd-wave/...`。
Blood：`let` 可重赋值、无 `let mut`、`mut` 参数、无分号、`while`、顶层 `test`；含 `str` 的 struct 不加 `@derive(Copy)`。

# 任务：窗口分屏落位原生桥 `win/snap_place.cpp`（把 S5d 分屏模型驱动到真实窗口矩形 SetWindowPos，不抢焦点）
状态文件：`E:/CodingXM/Tidebar/.collab/prd-wave/status/s5e-snap-place.md`
契约文件：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-SNAP-PLACE.md`

## 你的文件（全部新建；不改任何现有文件！）
- `win/snap_place.cpp`（独立 C++20 TU，纯 C ABI `tb_sp_*`，纯 Win32 `user32`）
- `src/snap_place_bridge.blood`（namespace `tidebar.bridge_sp`，声明 `Native` 服务）
- `tools/verify-snap-place.py`（独立探针验证）

## 单位约定（重要）
全链路用**屏幕物理像素**：C++ `tb_sp_work_*` 直接返回 `GetMonitorInfoW` 的 `rcWork` 物理像素；`tb_sp_cursor_*` 返回 `GetCursorPos` 物理像素；`snap_layout` 的 `zone_at`/`rect_for_zone`/`fill_rects` 直接用这套物理像素矩形计算；`tb_sp_place` 也收物理像素。契约给出从 DIP 换算物理像素的公式（`px = dip * scale`，`scale` 用 `tb_sp_dpi_scale` 读取）。

## 导出（HWND 参数用 `u64` 地址风格）
- `float tb_sp_dpi_scale(hwnd_addr: u64)`（`GetDpiForWindow`（user32 Win10+ 导出）/96.0f，失败回退系统 DPI）；
- `float tb_sp_work_x/y/w/h(hwnd_addr: u64)`（`MonitorFromWindow` + `GetMonitorInfoW` 返回该窗口所在显示器 `rcWork` 物理像素）；
- `float tb_sp_cursor_x/y(void)`（`GetCursorPos` 屏幕物理像素）；
- `int32_t tb_sp_place(hwnd_addr: u64, x: f32, y: f32, w: f32, h: f32) -> i32`：`IsWindow` 检查，`w<40 || h<40` 拒绝返回 0；若最大化/最小化则 `ShowWindow(hwnd, SW_RESTORE)` 还原后 `SetWindowPos(hwnd, NULL, (int)roundf(x), (int)roundf(y), (int)roundf(w), (int)roundf(h), SWP_NOACTIVATE | SWP_NOZORDER)`，成功返回 1 失败 0；
- `int32_t tb_sp_rect(hwnd_addr: u64, uint8_t* out, size_t cap) -> i32`（把窗口 `GetWindowRect` 的 x,y,w,h 4 个 float 按小端写入 16 字节 buffer，参考 `tray_host.cpp` 的 `tb_tray_rect4` 写法；`mut out: [u8]` 声明）。

## 探针 `tools/verify-snap-place.py`（只操作探针自建窗口）
编译 `win/snap_place.cpp` 链接成小 exe（内嵌 main 创建 3 个自建测试窗口：`WS_OVERLAPPEDWINDOW | WS_VISIBLE` 带 `WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW`，标题 `SnapProbeA/B/C` 放在 `(60,60)` 等位置）：
1. `place` 窗口 A 到 `(100,100,500,400)` → `GetWindowRect` 与 `tb_sp_rect` 读回宽高差 ≤ 2px、位置差 ≤ 2px；
2. 把窗口 A `ShowWindow(SW_MAXIMIZE)` 最大化后调 `place` 到 `(200,150,600,450)` → 断言已还原（`IsZoomed` 为 0）且尺寸落位正确；
3. `place` 传 hwnd=0、`w=10`（小于 40）都返回 0；
4. `work_w > 0 && work_h > 0` 且光标值是合理数；
5. 结束 `DestroyWindow` 关闭自建 3 窗口干净 `exit 0`（不碰用户/其他进程窗口）。
Python 断言全部通过输出 PASS。全程不动用户鼠标键盘、不启动 Tidebar。

## 契约（给 integrator 接线）
1. `package.blood` `c_sources` 加 `"win/snap_place.cpp"`；
2. `main()` `provide` **合并**加 `tidebar.bridge_sp.Native`（勿覆盖 Pass 1 已加的 `bridge_na` 等）与 `run_app` `needs`；
3. 读 `main.blood` 现有 `pulling`（预览卡拖出窗口跟手 `pull_start`/`pull_move`/`pull_end`）流程：在拖动中读 `tb_sp_cursor_x/y` 与该窗口 `tb_sp_work_*` → `zone_at` → 若 `zone != Z_NONE` 画预览框并在松开鼠标 drop 时用 `place(hwnd, rect_for_zone(...))` 替换原位落下；组内其余窗口补全需要组内 HWND 列表——**如实检查** `bridge.blood` / `switcher_bridge` 是否有按组取 HWND 的接口，没有则在契约给出 `win/win_enum.cpp` 加 5 行导出 `tb_group_window_hwnd(group, wi) -> u64` 的补丁片段（标为 integrator 可选项）；说明 `verify-a06.py` 中部 drop 坐标落点 `zone == Z_NONE` 走原路径不回归。在仓库外临时副本跑 `blood check` 验证片段。commit 你的新文件，worker_done 简明回报。目标 30 分钟。
