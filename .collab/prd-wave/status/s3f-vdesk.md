# S3f — PRD D-01/X-07 剩余「虚拟桌面过滤」：`win/vdesk.cpp` + `vdesk_filter` 策略模型

工作树：`C:/Users/18225/orca/workspaces/Tidebar/s3-shortcuts`（分支 `TryWorld2026/s3-shortcuts`，已 `git merge main` 到 `8772b33`）
契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-VDESK.md`
安全：全程未运行 `tidebar.exe`、未 GUI verify、未 taskkill、未模拟输入；**绝不创建/切换/移动虚拟桌面**；探针只读查询 + 自建隐藏窗口，`GetForegroundWindow` 前后不变。

## 状态：实现与验证完成（2026-12-29 03:57）— commit `6f68f15ad05a2fbb872d3dc3f364129debbd845c`

提交：`6f68f15`（分支 `TryWorld2026/s3-shortcuts`，基于已 `git merge main` 的 `8772b33`；4 个新文件：`win/vdesk.cpp`、`src/vdesk_bridge.blood`、`src/vdesk_filter.blood`、`tools/verify-vdesk.py`；未改任何现有文件；未 push、未 merge main）。干跑副本 `D:/18225/Temp/s3f-dry/` 未提交。

### 交付文件（全部新建，未改任何现有文件）
- **`win/vdesk.cpp`**（独立 C++20 TU，纯 C ABI `tb_vd_*`，不 include `native.h`，无 STL 容器）
  - `tb_vd_available() -> i32`：首次 `CoInitializeEx(APARTMENTTHREADED)` + `CoCreateInstance(__uuidof(VirtualDesktopManager), …, __uuidof(IVirtualDesktopManager), &p)` 进程级缓存；1=可用，0=不可用
  - `tb_vd_is_on_current(uint64_t hwnd_addr) -> i32`：`hwnd=0`/非窗口/接口不可用/HRESULT 失败 → **-1**；`IsWindowOnCurrentVirtualDesktop` 成功 → 1（当前）或 0（确定在别的桌面）
  - 头守卫 `_WIN32_WINNT 0x0A00` / `NTDDI_VERSION 0x0A000000`（mingw `shobjidl.h` 的 WINTHRESHOLD 守卫，同 `win/wallpaper.cpp`）；只读，无 `MoveWindowToDesktop`/`SwitchDesktop`/`CreateDesktop`
- **`src/vdesk_bridge.blood`**（`namespace tidebar.bridge_vdesk`，`extern service Native`，`available() -> tb_vd_available`、`is_on_current(hwnd_addr) -> tb_vd_is_on_current`；包装同名函数）
- **`src/vdesk_filter.blood`**（`namespace tidebar.vdesk_filter`，纯模型，18 条测试）
  - `VD_ALL=0`（默认，全保留含 -1）、`VD_CURRENT_ONLY=1`（只隐藏确定 `0`，保留 `1` 与未知 `-1`）、`VD_CURRENT/VD_OTHER/VD_UNKNOWN`
  - `should_include`、`filter_indices`、`vdesk_keep_indices`（别名）、`clamp_policy`、`policy_to_json/from_json`、`policy_label`
  - 组合规则：先 `vdesk_keep_indices` 得原始下标，再按 `switcher.matches(titles[oi], query)` 过滤，`filtered` 始终是原始下标 → 不改 `Vec<str>` 所有权、不改现有 `switcher.filter_indices`
- **`tools/verify-vdesk.py`**（只读探针 + 静态审计 + 纯 Python PE 导入表解析）

### 契约（CONTRACT-VDESK.md）
- ① `package.blood` `c_sources` 加 `"win/vdesk.cpp"`（`libs` 已有 ole32/user32，无需新增）
- ② `main()` provide **嵌套合并**加 `tidebar.bridge_vdesk.Native`（勿覆盖 Pass 1 已有 service）；`run_app` / `switcher_run` `needs` 追加同名
- ③ 菜单 `cmd = 501`（`安全与任务栏` 子菜单，`g_vd_only` 静态勾选状态 + `TrackPopupMenuEx` 后切换；请登记 `MENU-IDS.md` 501）；`main.blood` `cmd == 501` 切换 `vd_policy`（默认 `VD_ALL`=现有行为）
- ④ `main.blood`：`sw_vdesk_kept(n, vd_policy)` + `sw_filter(titles, query, vd_kept)` 两个 helper；`switcher_run` 加 `vd_policy: i32` 参数；初始化/删窗（2 处重算 vd_kept）/query 变更（2 处）/调用处共 6 处替换
- 干跑副本 `D:/18225/Temp/s3f-dry/repo` 应用全套补丁（含 comp_host 菜单）后 `blood check` → `ok: check`

### 验证
- [x] `python tools/verify-vdesk.py` → **16/16 checks passed**（`vdesk_probe_ok`；`available=1`、自建隐藏窗口 `on_current=1`、`hwnd=0`/非法 HWND → `-1`、`foreground_unchanged=1`；PE 导入无 VCRUNTIME140/MSVCP140；静态审计只读）
- [x] 仓库 `blood check` → `ok: check`
- [x] 仓库 `blood test -k vdesk` → `listed=0 picked=18 executed=18 passed=18 failed=0 skipped=0 refused=0`
- [x] 仓库外干跑 `D:/18225/Temp/s3f-dry/repo`：`blood check` → `ok: check`
- [ ] 干跑 `blood build`：**按协调者 CPU 静默窗口（Pass 1 m0_gate）未发起**；`win/vdesk.cpp` 编译链接由 `verify-vdesk.py` 独立 exe 验证
- [ ] 全量 `blood test`：未跑（仅模块测试；避免干扰 Pass 1 GUI/门禁）
