这是你（S2b 拖出 worker）的后续任务（同一工作树 `C:/Users/18225/orca/workspaces/Tidebar/s2-clip-session`）。你的 S2b 已合入 main。先 `git status` 确认干净，执行 `git merge main` 对齐最新 main（快进/干净合并）。

# S2c：桌面文件/文本拖入接收 TU（`win/drop_target.cpp`，非破坏性子类化不碰 comp_host）+ 拖入路由模型
状态文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/status/s2c-drop-in.md`
契约文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-S2C-DROP-IN.md`

## 严格文件边界（全部新建；不改任何现有文件）
- 新建 `win/drop_target.cpp`（独立 C++20 TU，纯 C ABI `tb_dt_*`，纯 Win32 `shell32`/`user32`）
- 新建 `src/drop_target_bridge.blood`（namespace `tidebar.bridge_dt`，声明 `Native` 服务）
- 新建 `src/drop_route.blood`（namespace `tidebar.drop_route`：把拖入的路径列表路由到 Stash（C-09）/剪贴板历史（C-08）的纯决策模型 + 测试）
- 新建 `tools/verify-drop-target.py`（独立探针测试：用 `GlobalAlloc` 构造合法 `HDROP`（`DROPFILES` 头 + 双 NUL 结尾 UTF-16 路径列表）`SendMessage`/`PostMessage` 发给探针里的测试窗口，验证 `DragQueryFileW`/`DragFinish` 解析出正确路径且坐标正确！**不需要真的拖拽鼠标，100% 自动化测通 Windows 拖放文件消息协议**！）
共享：`CONTRACT-S2C-DROP-IN.md`、`status/s2c-drop-in.md`（绝对路径写主工作树共享目录）。

## 先读
1. `src/stash.blood`（S6 已合入 main：`Stash`、`StashItem` 字段、`stash_new`/`stash_add`/`drag_payload`/`to_json` 等真实签名，在契约里写出把文件路径加入 Stash 的精确片段）与 `src/clipboard.blood`（`add_files` 签名——文件拖入剪贴板历史时调用 `tidebar.clipboard.add_files(mut cl_hist, paths_nl, source, mins)`）。
2. `win/input.cpp` 或 `win/comp_host.cpp` 里 WndProc 的名字（grep `WndProc` —— 子类化用 `SetWindowLongPtrW(hwnd, GWLP_WNDPROC, (LONG_PTR)&dt_proc)` 保存原 WndProc 指针 `g_old_proc`，`dt_proc` 里处理完 `WM_DROPFILES` 后其余消息 `return CallWindowProcW(g_old_proc, hwnd, msg, w, l)`；卸载时 `tb_dt_detach(hwnd)` 恢复 `g_old_proc`，确保**可重复 attach/detach 不重复子类化**）。
3. Windows `WM_DROPFILES` 协议：`wParam` 是 `HDROP`（全局内存句柄，含 `DROPFILES` 头：`pFiles` 偏移、`pt` 坐标、`fNC`、`fWide=1`），用 `DragQueryFileW(hdrop, 0xFFFFFFFF, ...)` 取文件数，逐个 `DragQueryFileW` 读路径，最后 `DragFinish(hdrop)` 释放；坐标 `pt` 是屏幕物理像素。还要调 `DragAcceptFiles(hwnd, TRUE)` 使窗口接受拖放（`DragAcceptFiles` 后默认窗口样式变 `WS_EX_ACCEPTFILES` 效果），并在 attach 时调用 `ChangeWindowMessageFilterEx(hwnd, WM_DROPFILES, MSGFLT_ALLOW, nullptr)` 与 `0x0049 (WM_COPYGLOBALDATA)` 防止 UIPI 级别差异拦截（公开 API 安全调用，失败忽略不崩）。

## 交付 A：`win/drop_target.cpp`
- 全局缓存最近拖入的一批路径（`\n` 分隔 UTF-8 字符串）+ 屏幕坐标 `(x, y)` + `g_seq` 计数递增。
- C ABI 导出：
  - `int32_t tb_dt_attach(uint64_t hwnd_addr)` → 子类化并 `DragAcceptFiles`；成功 1，已 attach 幂等返回 1，失败 0；
  - `int32_t tb_dt_detach(uint64_t hwnd_addr)` → 恢复原 WndProc（只有 `dt_proc` 当前挂着才恢复）并 `DragAcceptFiles(hwnd, FALSE)`，返回 1；
  - `int32_t tb_dt_seq(void)` → 自增序号（宿主检测序号变化即读取）；
  - `int32_t tb_dt_count(void)` → 最近这批路径条数（缓存在 C++ `std::vector<std::wstring>` 或解析好的 UTF-8 `std::vector<std::string>`）；
  - `int32_t tb_dt_path(int32_t i, uint8_t* out, size_t cap)` → 第 i 条路径 UTF-8 写入 `out`（`mut out: [u8]` 约定）返回字节数；
  - `float tb_dt_x(void)`、`float tb_dt_y(void)` → 最近拖放屏幕坐标（物理像素或 DIP 由注释写清，推荐**屏幕物理像素**并在契约标注；如 C++ 内部转 DIP 请注明除以 DPI scale）。
- 生命周期安全：收到 `WM_NCDESTROY` 时自动清 `g_old_proc` 防止窗口销毁后悬挂指针调用原 proc。

## 交付 B：探针 `tools/verify-drop-target.py`（真实 Windows 消息协议测试，无需人工拖拽）
编译 `win/drop_target.cpp` + 内嵌小 fixture `main`（放一个创建隐藏 `WS_POPUP` 测试窗口（不显示/不激活不抢焦点）、调 `tb_dt_attach(hwnd)`、跑 2 秒消息循环处理 `WM_DROPFILES` 子类回调、结束后 `tb_dt_detach` 并销毁的 C++ main；fixture 通过一个后台或 Python 外部子进程用 ctypes `GlobalAlloc` 构造 `DROPFILES` HDROP 发给窗口 hwnd）。
- Python 侧用 ctypes `kernel32.GlobalAlloc(GMEM_MOVEABLE|GMEM_ZEROINIT, size)` + `GlobalLock` 写入 `DROPFILES`（`pFiles = 20`（sizeof DROPFILES 在 64 位是 20 字节？`DROPFILES` 含 `DWORD pFiles`(4)、`POINT pt`(8)、`BOOL fNC`(4)、`BOOL fWide`(4) = **20 字节**！`Pack` 用默认对齐即 20 字节，`fWide` 在 offset 16！按 C `sizeof(DROPFILES)` 验证 = 20 对齐 4 字节，写代码时用 `ctypes.sizeof` 自己定义 Structure 自动算！）后面接 UTF-16LE 路径数组（每个路径以 `\0` 结尾，末尾再补一个 `\0`，即双 `\0` 结尾），`PostMessageW(hwnd, WM_DROPFILES, hdrop_as_wparam, 0)`，fixture 的 `DragFinish` 由接收方负责释放 HDROP（`DragFinish` 内部 `GlobalFree`，发送方发完不要再 free！）。
- 测试两条中文与含空格路径：`["C:\\Users\\Test\\我的 文件.txt", "D:\\Data\\photo.png"]` → 断言 `tb_dt_seq()` 增加 1、`tb_dt_count()==2`、`tb_dt_path(0/1)` 读回与发送字符串完全一致、坐标一致、`tb_dt_detach` 后再发 HDROP 不再增加 seq（证明恢复原 proc 生效）。输出 `drop_target ... PASS x/y`。

## 交付 C：`src/drop_route.blood`（纯路由决策，≥ 10 条测试）
- `RoutePlan { target: i32, paths: Vec<str>, note: str }`：`target` 1=加入 Stash（通用文件/图片/目录），2=加入剪贴板历史（文本或文件列表），3=忽略（空列表）；纯决策函数 `plan_for_paths(paths: Vec<str>, drop_on_stash: bool) -> RoutePlan`（当 drop_on_stash 或默认开启时路由到 Stash；提供 `to_newline_list(paths) -> str` 把 Vec<str> 拼成 `\n` 分隔字符串喂给 `stash_add`/`clipboard.add_files`），测试多路径拼接、空路径过滤、Unicode 保留、target 选择。纯函数不调 extern service，保证 `blood check` 无 provide 负担。

## 契约（给 integrator 的接线片段）
1. `package.blood` `c_sources` 加 `"win/drop_target.cpp"`（`shell32`/`user32` 已在 libs 无需新增）。
2. `main()` `provide` 加 `tidebar.bridge_dt.Native`（给合并进现有链的说明，不要覆盖别人的 provide！）与 `run_app` `needs` 加。
3. `main.blood` 主循环：启动时 `bridge_dt.Native.attach(...)`（用 `main` 窗口 HWND —— 读代码看 main 如何拿主窗口 HWND 或新增一个小导出：如果 main 没有主窗口 HWND getter，可在 `win/input.cpp` 已有？不允许改 input.cpp——在契约说明让 Hub/comp_host owner 在 `comp_host.cpp` 加 2 行 `tb_hwnd_addr() -> u64`，或者更简单：**`tb_dt_attach_main()` 无参版在 C++ `win/drop_target.cpp` 里用 `FindWindowW(L"TidebarGlassWnd", L"Tidebar")` 按窗口类名找到 Tidebar 主窗口！**（类名读代码确认是 `TidebarGlassWnd`！）→ 推荐直接在 `win/drop_target.cpp` 里加 `tb_dt_attach_found()` 按类名查找主 HWND 自动 attach，**零 main HWND 依赖**！你现在就在 `win/drop_target.cpp` 实现这个无参 `attach_found()` 导出并在 bridge 声明好，然后契约里主循环启动后直接调 `bridge_dt.Native.attach_found()` 即可！）
4. 主循环每帧检查 `bridge_dt.Native.seq()` 变化 → 读取 `count`/`path(i)` 组装 `Vec<str>` → 调 `drop_route.plan_for_paths` → 对 Stash 调 `tidebar.stash` 的 `stash_add` 并写盘 `stash.json`（读 `src/stash.blood` 与 `S6 契约` 的持久化方法给出精确调用，与 S6 的 `main` 变量名衔接）或同时加进 `cl_hist`（`tidebar.clipboard.add_files`），`repaint = true`。
5. 在仓库外临时副本套 `main.blood` 补丁跑 `blood check` 通过；`verify-drop-target.py` 实跑 PASS。
- commit 你的新文件，worker_done 简明回报。目标 35 分钟。
