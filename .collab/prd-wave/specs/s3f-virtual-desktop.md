你是 Tidebar PRD 冲刺的续作 worker（沿用你当前工作树 `C:/Users/18225/orca/workspaces/Tidebar/s3-shortcuts`，先 `git status` 确认干净后 `git merge main` 对齐最新 main）。
**Integration Pass 1 integrator 正在独占 Tidebar GUI —— 禁止运行 `tidebar.exe`、禁止 GUI verify、禁止 `taskkill`、禁止模拟鼠标键盘！** 只跑 `blood check`、`blood test -k vdesk` 及你自己的独立只读探针 exe（只读查询虚拟桌面状态，**绝不创建/切换/移动虚拟桌面**）。
只新建分配给你的文件；绝不 push/merge main。共享契约/status 写主工作树绝对路径 `E:/CodingXM/Tidebar/.collab/prd-wave/...`。Blood：`let` 可重赋值、无 `let mut`、`mut` 参数、无分号、`while`、顶层 `test`；含 `str` 的 struct 不加 `@derive(Copy)`。

# 任务：PRD `D-01`/`X-07` 剩余「虚拟桌面过滤」—— `IVirtualDesktopManager` 查询 TU（`win/vdesk.cpp`）+ 过滤策略模型
状态文件：`E:/CodingXM/Tidebar/.collab/prd-wave/status/s3f-vdesk.md`
契约文件：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-VDESK.md`

## 你的文件（全部新建；不改任何现有文件！）
- `win/vdesk.cpp`（独立 C++20 TU，纯 C ABI `tb_vd_*`，纯 Win32 COM `<shobjidl.h>` 的 `IVirtualDesktopManager`（`CLSID_VirtualDesktopManager`）——只 include `<windows.h>` `<shobjidl.h>` `<objbase.h>` `<cstdint>` 等简单头，不引 `<vector>`/复杂 CRT 或按 `win/launcher.cpp` 的头方式写，确保 Blood 默认 c_flags 与静态 libvcruntime 下无 `MSVCP140` 导入（探针编译验证 PE 导入！））
- `src/vdesk_bridge.blood`（namespace `tidebar.bridge_vdesk`，声明 `Native` 服务）
- `src/vdesk_filter.blood`（namespace `tidebar.vdesk_filter`，纯过滤/策略模型 + ≥ 14 条测试）
- `tools/verify-vdesk.py`（独立只读探针）

## 交付 A：`win/vdesk.cpp`
`IVirtualDesktopManager` 是微软公开文档 COM 接口（IID `aa509086-5ca9-4c25-8f95-589d3c07b48a`，CLSID `aa509086-...`? **不要靠记忆写死 IID/CLSID 数值导致 `__uuidof` 失败——在 MSVC 下直接用 `__uuidof(IVirtualDesktopManager)` 与 `__uuidof(CLSID 对应的 CLSID_VirtualDesktopManager)`**：`__uuidof(CLSID_VirtualDesktopManager)` 语法应为 `__uuidof(IVirtualDesktopManager)` 配 `CLSID_VirtualDesktopManager` 直接作为第一个参数传给 `CoCreateInstance(CLSID_VirtualDesktopManager, nullptr, CLSCTX_INPROC_SERVER, __uuidof(IVirtualDesktopManager), &p)` —— `<shobjidl.h>` / `<ivirtualdesktop.h>` 里定义了 `CLSID_VirtualDesktopManager` 常量符号，用宏常量不要手写 GUID 字符串，找不到 `IVirtualDesktopManager` 声明就 `#include <ivirtualdesktop.h>` 或读 SDK 头确认头文件名！）
- 静态缓存 `IVirtualDesktopManager*`（首次调用 `CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED)`（接受 `S_OK/S_FALSE/RPC_E_CHANGED_MODE`）后 `CoCreateInstance` 创建一次缓存；创建失败返回不可用）；
- 导出：
  - `int32_t tb_vd_available(void)` → 接口可用返回 1，不可用 0（老系统/异常环境优雅回退）；
  - `int32_t tb_vd_is_on_current(uint64_t hwnd_addr)` → 传入窗口 HWND 地址：若接口不可用或 `!IsWindow` 返回 **-1（未知，安全语义由上层决定回退显示）**；调 `IsWindowOnCurrentVirtualDesktop(hwnd, &BOOL out)`：成功且 `out != 0` 返回 1，成功且 `out==0` 返回 0，HRESULT 失败返回 -1。全程 try/catch 不抛异常跨 C 边界。
  - `int32_t tb_vd_is_on_current_by_title`? 不需要，够用。
  - `int32_t tb_vd_filter_active`? 不需要，模式存在 Blood。
- 探针验证：编译 `win/vdesk.cpp` 为独立只读探针 exe（链接 `ole32 user32`），运行只读测试：①`available` 为 0 或 1 正常；②传自己的隐藏测试窗口 hwnd（自建 Win32 窗口 `WS_OVERLAPPED` 初始不可见或可见小窗，不激活）调用 `is_on_current` 返回 0 或 1（自建窗口在当前虚拟桌面应为 1——断言 ≥0 若 available==1）；③传 `hwnd=0` 返回 -1 不崩；④查询期间**不改变当前前台窗口**（记录查询前后 `GetForegroundWindow` 不变！）；⑤检查探针 exe 的 PE 导入表无 `VCRUNTIME140`/`MSVCP140`（验证 C++ 代码 CRT 干净可进 Tidebar）。打印结果并 PASS。

## 交付 B：`src/vdesk_filter.blood`（纯模型 + ≥ 14 条测试）
- 策略常量：`VD_ALL = 0`（显示所有虚拟桌面的窗口，**默认** = 与当前 Alt+Tab 行为完全一致，不破坏现有测试！）、`VD_CURRENT_ONLY = 1`（仅当前虚拟桌面）。
- `should_include(vd_state: i32, policy: i32) -> bool`：`policy == VD_ALL` → 恒 true（包括 `vd_state == -1` 未知也显示！）；`policy == VD_CURRENT_ONLY` → `vd_state != 0`（即 1 或未知 -1 都保留显示——**未知状态宁可保留窗口也不隐藏用户窗口**安全规则，写注释并测试！只有明确返回 0「确定在别的虚拟桌面」才过滤掉）。这条规则很重要：只在确定属于别的虚拟桌面时才隐藏。
- `filter_indices(vd_states: Vec<i32>, policy: i32) -> Vec<i32>`（返回过滤后保留的原下标列表）+ 与 `switcher` 的 `filter_indices` 组合顺序建议（先按虚拟桌面过滤再按文本 query 过滤，或先文本后桌面顺序写清：两个都是保留原序的索引筛选，按「先桌面索引保留后文本过滤时索引映射要一致」注意——给 `filter_titles_by_vdesk(titles: Vec<str>, vd_states: Vec<i32>, policy: i32) -> (Vec<str>, Vec<i32>)`？`Vec<str>` 返回所有权写法若麻烦，只提供纯索引 `vdesk_keep_indices` 并说明在宿主里用保留的原始索引访问 `titles`/`hwnd`，最稳不碰字符串 Vec 所有权转移！）。
- 持久化 `policy_to_json(p)`/`policy_from_json(s)`（0/1 合法夹取，默认 0）。≥ 14 条测试覆盖 VD_ALL 全保留含 -1、CURRENT_ONLY 过滤 0 保留 1 和 -1、空列表、索引顺序、持久化。

## 契约（给 integrator）
写 integrator 接线片段：①`package.blood` `c_sources` 加 `"win/vdesk.cpp"`（libs 已有 `ole32` 无需新库）；②`main()` `provide` **合并**加 `tidebar.bridge_vdesk.Native`（勿覆盖 Pass 1 加的）与 `run_app` `needs`；③菜单开关：在 Hub 的「安全与任务栏」或顶级菜单加一项（按 `MENU-IDS.md` 从 **501** 起登记：`501 = Alt+Tab 仅显示当前虚拟桌面窗口` 切换开关；勾选状态用与 `g_volkey_menu_checked` 相同的小静态变量模式加在 `comp_host` 或菜单命令检查逻辑——给具体代码片段）；④`main.blood` 在打开 Alt+Tab（`bridge_sw.Native.scan()` 扫描后）如何按 `vdesk_filter` 过滤：读 `main.blood` 的 `switcher_run` / `sw` 列表加载段，看 `switcher` 模型拿的是 `filtered` 索引（`filtered` 列表已经支持任意子集！）—— 把默认 `filtered = 全部索引` 改为默认用 `vdesk_filter.vdesk_keep_indices` 计算保留的原始索引列表（`VD_ALL` 默认时返回完整 `0..cnt-1` 与现状完全一致！）写出精确替换片段并在仓库外临时副本 `blood check` 验证通过。commit 你的新文件，worker_done 简明回报。目标 30 分钟。
