这是你（B5 托盘增强 worker）的后续任务（同一工作树 `C:/Users/18225/orca/workspaces/Tidebar/b5-tray-plus`）。你的 B5 已合入 main。先 `git status` 确认干净，执行 `git merge main` 对齐最新 main（干净合并）。

# B5b：PRD E-01 剩余 —— CPU/内存 Top 进程列表与磁盘清理入口模块（新 C++ TU + 纯模型 + 明细面板）
状态文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/status/b5b-sys-top.md`
契约文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-B5B-SYS-TOP.md`

## 严格文件边界（全部新建；不改任何现有文件）
- 新建 `win/procs.cpp`（独立 C++20 TU，纯 C ABI `tb_pt_*`；只用 `kernel32` 导出的 `K32EnumProcesses`/`K32GetProcessMemoryInfo` 或 `GetProcessMemoryInfo`（注意 `GetProcessMemoryInfo` 在 `kernel32`（K32）与 `psapi` 都有，优先直接用 `K32GetProcessMemoryInfo` 和 `K32EnumProcesses` —— **kernel32.dll 已在链接列表无需加库**；CPU 采样用 `GetProcessTimes`（kernel32）与 `GetSystemTimes`（kernel32）计算两次采样间隔内进程 CPU 占用百分比）。不 include `native.h`，避免重复 CRT 符号，纯 `<windows.h>`/`<vector>`/`<string>` 简单代码（参考 `win/launcher.cpp` 的头写法与 `yvals_core`/`_HAS_CXX20` 处理，简单到不引 CRT 异常符号最佳）。
- 新建 `src/procs_bridge.blood`（namespace `tidebar.bridge_procs`，`extern service Native`）
- 新建 `src/panel_sys.blood`（namespace `tidebar.panel_sys`：系统明细面板 `panel_id = 15`、菜单 `cmd = 314`，纯绘制/命中/动作模型 + 测试；尺寸建议 `W=460 H=520`）
- 新建 `tools/probe_procs.cpp` 和 `tools/verify-procs.py`（独立只读探针验证枚举与 CPU/内存排序；**不启动 `tidebar.exe`**）
共享：`CONTRACT-B5B-SYS-TOP.md`、`status/b5b-sys-top.md`（绝对路径写主工作树共享目录）。

## 交付 A：`win/procs.cpp`
- 缓存 `refresh()` 重采 Top N（上限 32 条缓存，按内存或 CPU 排序由参数指定：`refresh(by_cpu: i32)`：`by_cpu=0` 按工作集内存降序、`by_cpu=1` 按 CPU 占用降序）。CPU 占用计算：保存上次采样的每 PID `kernel+user` FILETIME 与系统总时间，本次计算 `proc_delta / sys_delta * 100`（首次采样或找不到历史 PID 时 CPU% 给 0，2 秒节流缓存避免每帧重算 —— 简单 SRWLOCK 或 UI 单线程调用即可，注释写明单线程 UI 调用）。过滤 `pid == 0`/`4`（System Idle / System 内核内存怪值可保留或过滤写明）与取不到进程名的受保护进程；名称用 `QueryFullProcessImageNameW`（`OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION)`）取 exe 基名（UTF-8）。
- 导出：`tb_pt_refresh(int32_t by_cpu) -> int32_t`（返回缓存条数）、`tb_pt_count() -> int32_t`、`tb_pt_name(i, mut out: [u8]) -> i32`（C++ `int32_t tb_pt_name(int32_t, uint8_t*, size_t)`）、`tb_pt_mem_mb(i) -> i32`（工作集 MB）、`tb_pt_cpu_pct(i) -> i32`（0..100 整数百分比或十分比写清，建议 0..100 整数）、`tb_pt_pid(i) -> i32`。
- **安全**：绝不提供 kill/terminate 进程函数（Top 列表只读展示 + 跳任务管理器即可，安全）。`taskmgr` 打开动作由宿主用 `ShellExecuteW("taskmgr.exe")`（`bridge_launcher.Native.open_target` 可打开 `taskmgr` 或提供导出 `tb_pt_open_taskmgr()` —— 加一个 `tb_pt_open_taskmgr()` 简单 ShellExecute 导出方便用户一键查看详情）。

## 交付 B：`src/procs_bridge.blood` + `src/panel_sys.blood`
- bridge 声明全部 `tb_pt_*`（`Native` 服务）。**`main.blood` 尚未 provide `tidebar.bridge_procs.Native`** → `panel_sys.blood` 的 `draw/hit/click` **不要直接调 `bridge_procs.Native`**（否则 `blood check` 因 main 未 provide 报错）：采用纯参数绘制（宿主把刷新后的数据整理成 `Vec` 传给 `draw`），保持无 bridge 依赖（只用 `draw` 需要的 `tidebar.bridge.Win` + `std.mem.Arena`，main 已 provide）。写测试验证。
- 面板设计（Smooth 质感 token，遵循 `QUALITY-TOKENS.md` `card_bg/track_bg` 规则）：
  - 标题「系统详情」+ 右上切换排序按钮（id `10`：显示「按 CPU」/「按内存」，点击切换）+ 右上「任务管理器」小按钮（id `11`）；
  - 两个标签分段轨道（id `20` = 进程榜、`21` = 磁盘与存储 或复用 `10` 切换页签：选简单两 tab 轨道 `TAB_PROCS=0`/`TAB_DISK=1`，id `20/21` 或 tab0/tab1 编码清楚）：
    - 进程榜页：列头 `名称` | `CPU` | `内存 MB`；最多 10 行：排名序号小标（Top 3 accent 淡标）+ 进程名截断 + CPU% 小条/数值 + 内存 MB；底部提示（采样节流说明）；空态柔和提示。
    - 磁盘页：显示系统盘可用空间 MB/GB（宿主从 `Win.sys_disk_gb()` 传入参数 `disk_gb_free`）+ 「打开存储感知 / 磁盘清理」入口按钮（id `30`，由宿主 `ShellExecute` 打开 `ms-settings:storagesense`（诚实跳转 Windows 存储设置，不做假清理按钮！））+ 说明小字「大文件与临时文件清理在系统存储设置中完成」。
  - 纯动作解析 `decode_action(id) -> ...` 或返回指令码表（`SA_SORT_CPU`、`SA_SORT_MEM`、`SA_OPEN_TASKMGR`、`SA_OPEN_STORAGE`、`SA_NONE`）方便宿主直接 switch；`hit(x,y, tab)` 纯几何与 `draw` 完全一致。
  - ≥ 12 条测试：id 编码、几何不重叠且在面板内、tab 切换命中分支、CPU/内存数值格式、空态、边界（0 行、超长名截断）。
- 独立探针 `tools/verify-procs.py`：编译 `probe_procs.cpp`（链接 `win/procs.cpp`，`kernel32`/`user32`/`shell32`）→ 跑两次 `refresh`（间隔 ~1.2s 让 CPU delta 有效）→ 断言内存排序非递增（后一条 mem_mb ≤ 前一条 mem_mb + 1 容差）且 count ≥ 5、名字非空 UTF-8 可读、`tb_pt_open_taskmgr` **不调用**（避免弹任务管理器窗口）、非法索引安全返回负/0。探针独立 exe，可以安全运行（不启动 Tidebar、不动鼠标键盘、不改系统状态）。

## 契约（给 integrator 的一次性接线片段）
`CONTRACT-B5B-SYS-TOP.md` 给出：①`package.blood` `c_sources` 追加 `"win/procs.cpp"`（无需新 lib 写明确认）；②`main()` 完整替换文本（加 `provide { tidebar.bridge_procs.Native }`）与 `run_app` `needs` 增加项；③菜单 cmd **314**（建议加入「面板与工具」子菜单并同步更新 `verify-panels.py`/`verify-startmenu.py` 的 ITEMS/PANELS 列表——给出更新后的完整列表和所有同步点，或者为少改测试也可给出放顶级菜单的建议，二选一并写明精确改法）；④`main.blood` `cmd == 314` 打开（`panel_id = 15`, `panel_w/h = panel_sys.W/H`, 首次 refresh + 填充缓存 Vec）、每 ~2s 在面板打开时节流 refresh 缓存、`pan_vis == 15` 绘制分支（坐标 `pf_vis.rect`）、`panel_id == 15` 点击分支（tab 切换、排序切换调 `refresh`、任务管理器与存储设置调用对应 bridge）。全部片段在仓库外临时副本套好后跑 `blood check`（C++ 文件临时加进 `package.blood` 后在临时副本跑 `blood build` 验证链接通过——**临时副本只 build 不运行 GUI，不会和其他 worker 抢单实例**！但 `blood build` CPU 重，只在 `blood check` 之后做一次即可；如果遇 CPU 让行广播期就只做 `blood check` + 探针链接自检（探针编译已链接证明 `win/procs.cpp` 无外部缺符号！），探针编译过就不缺符号）。
- commit 你的新文件，worker_done 简明回报。目标 35 分钟。
