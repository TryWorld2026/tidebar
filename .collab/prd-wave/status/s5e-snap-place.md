# S5e — 窗口分屏落位原生桥（`win/snap_place.cpp` + `src/snap_place_bridge.blood` + `tools/verify-snap-place.py`，PRD X-07）

状态：**DONE**（2026-12-29），基线 `main` @ `04567e2`（先 `git merge main` 对齐），提交见文末（仅 3 个新文件，零现有文件改动）。

## 交付
- 新建 `win/snap_place.cpp`（独立 C++20 TU，自包含 `windows.h`，无 `native.h`，纯 `user32`）：
  - `tb_sp_dpi_scale(hwnd)` = `GetDpiForWindow/96`（失败/无效回退 `GetDpiForSystem`，再回退 96；不依赖 gdi32）；
  - `tb_sp_work_x/y/w/h(hwnd)` = `MonitorFromWindow` + `GetMonitorInfoW(rcWork)` 物理像素（hwnd 0/无效用主显示器，兜底 `SPI_GETWORKAREA`/屏幕尺寸）；
  - `tb_sp_cursor_x/y()` = `GetCursorPos` 物理像素；
  - `tb_sp_place(hwnd,x,y,w,h)`：`IsWindow` + 有限值 + `w<40||h<40` 拒绝返回 0；`IsZoomed||IsIconic` 先 `ShowWindow(SW_RESTORE)`；`SetWindowPos(..., SWP_NOACTIVATE|SWP_NOZORDER)`；成功 1 / 失败 0；不抢焦点不改 Z 序；
  - `tb_sp_rect(hwnd, out, cap)`：`GetWindowRect` → 16 字节小端 4×float `x,y,w,h`；`cap<16`/null/无效 hwnd → 0。
- 新建 `src/snap_place_bridge.blood`：`namespace tidebar.bridge_sp` `extern service Native` 声明 9 个函数。
- 新建 `tools/verify-snap-place.py`：脚本内嵌探针 main（仅创建自有 3 个 `WS_EX_NOACTIVATE|WS_EX_TOOLWINDOW` 窗口 SnapProbeA/B/C），MSVC `vcvars64` + `cl /std:c++20 /O2 /EHsc /utf-8` 仅链接 `user32.lib`，输出 `docs/verify/m2/verify-snap-place.log`，18 项断言。
- 契约 `E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-SNAP-PLACE.md`：导出表/单位约定、`package.blood` `c_sources`、`bridge.blood` `group_window_hwnd`、`comp_host.cpp` 3 行导出（复用已有 `tbenum::window_hwnd`，核查确无按组取 HWND 的 C 导出）、`main()` provide / `run_app` needs、`snap_zone` 状态、拖动中 `zone_at` 判定、松手 `rect_for_zone` 放主窗 + `fill_rects` 放兄弟（`place` 覆盖原位落下）、4 处 Esc/关闭 `snap_zone = 0` 复位、预览框方案 A（画 `zone_name` 文案）/B（layered 窗，后续可选，未实现不写假开关）、`verify-a06.py` 中部 drop `Z_NONE` 兼容性核实。

## 验证（最后一次编辑后实跑）
- `python tools/verify-snap-place.py` → **PASS 18/18**（构建仅 `user32.lib`；实机读数：`dpi_scale=1.0`、`work=(0,32,1707,1035)` 物理像素、`cursor=(812,1012)`；`place(A,100,100,500,400)=1` → `GetWindowRect`/`tb_sp_rect` 均 `(100,100,500,400)` 误差 0；`ShowWindow(SW_MAXIMIZE)` → `IsZoomed=1`，`place(A,200,150,600,450)=1` → `IsZoomed=0` 落位 `(200,150,600,450)` 误差 0；`place(0)=0`/`place(fake)=0`/`w=10→0`/`h=39→0` 且窗口矩形未变；`tb_sp_rect` hwnd 0/fake/null/cap=8 均 0；`destroyed=3 exit=0`，探针运行 442 ms）。
- `blood check` → `ok: check`（含新 `snap_place_bridge.blood` 声明）。
- 契约补丁实测：`ovnfs new --name snap-place-check` 仓库外副本套用 §2.1–2.8（`package.blood` / `bridge.blood` / `comp_host.cpp` / `main.blood`）→ `blood check` `ok: check`；随后 `ovnfs rm snap-place-check` 清理（未提交、未推送）。
- 未运行 `tidebar.exe`、未运行 Tidebar GUI verify/build/`taskkill`、未移动鼠标键盘、未触碰非自建 HWND。

## Commit
- 分支 `TryWorld2026/s5-audio-net`：follow-up commit（仅 `win/snap_place.cpp`、`src/snap_place_bridge.blood`、`tools/verify-snap-place.py`）；未 push、未 merge main。

- Commit: `6237a7baaf`（parent `04567e2` = merged main），仅 3 个新文件。
