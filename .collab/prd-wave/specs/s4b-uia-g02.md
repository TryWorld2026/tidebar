这是你（S4 worker）的后续任务（同一工作树 `C:/Users/18225/orca/workspaces/Tidebar/s4-pill-ui`）。你的 S4 已合入 main。先 `git status` 确认干净，执行 `git merge main` 对齐最新 main（快进/干净合并到含你 S4 的最新 main）。

# S4b：PRD G-02 —— UI Automation Provider（`win/uia.cpp`）+ 键盘焦点环导航纯模型（`src/kbd_nav.blood`）
状态文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/status/s4b-uia-g02.md`
契约文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-S4B-G02.md`

## 严格文件边界（全部新建；不改任何现有文件，特别是 `main.blood`、`comp_host.cpp`、`package.blood`）
- 新建 `win/uia.cpp`（独立 C++20 TU，基于 Windows SDK 原生 COM `UIAutomationCore.h` / `UIAutomationCoreApi.h` 实现 `IRawElementProviderSimple` + `IRawElementProviderFragment` 子节点；导出 C ABI `tb_uia_*`；不 include `native.h`，注意与 `win/sys_ext`/`notify_host` 一样避免 CRT/重复符号问题，简单 Win32/COM 代码）
- 新建 `src/uia_bridge.blood`（namespace `tidebar.bridge_uia`，声明 `Native` 服务）
- 新建 `src/uia_tree.blood`（namespace `tidebar.uia_tree`：Blood 侧节点树模型与打包字符串生成 + 测试）
- 新建 `src/kbd_nav.blood`（namespace `tidebar.kbd_nav`：PRD G-02 全键盘焦点环模型：Tab/Shift+Tab、方向键、Enter/Space、Esc 归还焦点、键盘模式焦点环显隐 —— 测试同文件）
- 新建 `tools/uia_host_fixture.cpp` 与 `tools/verify-uia.py`（独立探针验证，见下）
共享：`CONTRACT-S4B-G02.md`、`status/s4b-uia-g02.md`（绝对路径写主工作树共享目录）。

## 先读
1. `docs/PRD.md` 的 **`G-02`** 行（原文：在 `win/uia.cpp` 响应 `WM_GETOBJECT`（`UiaRootObjectId`）返回 `IRawElementProviderSimple`/`IRawElementProviderFragment` 树，每个交互节点暴露 ① `Name`（本地化可读名称，如 `"记事本，3 个窗口，运行中"`、`"音量"`、`"CPU 占用 42%"`）② `ControlType`（`Button`/`ListItem`/`MenuItem`/`Slider`/`Edit`/`ToggleButton`/`Text`）③ 值（`IValueProvider` 读滑条数值、`IToggleProvider` 读 `ToggleState`、`ISelectionItemProvider` 读选中项、`IInvokeProvider` 支持 Invoke 触发点击）④焦点事件与结构变更通知 `UiaRaiseAutomationEvent`/`UiaRaiseStructureChangedEvent`；验收原文：**黑盒 Python/PowerShell 脚本通过 `.NET System.Windows.Automation`（UIAutomationClient）获取主窗口 AutomationElement 树，断言能找到含名称的按钮节点、读取滑条 `ValuePattern` 数值并通过 `InvokePattern.Invoke()` 触发按钮激活**）。
2. `package.blood` `libs` 里有哪些系统库：`uiautomationcore` 是否需要添加（**在契约里写明需在 `package.blood` libs 追加 `"uiautomationcore"`**，同时 `UiaReturnRawElementProvider`/`UiaRaiseAutomationEvent` 等导出函数链接 `uiautomationcore.lib`；你的独立探针编译时直接链 `uiautomationcore.lib` 测试可用性）。
3. `src/pill.blood`/`src/tray.blood` 的纯模型与测试风格；`src/draw` 无关本模块。

## 架构设计（重要：C++ 不调 Blood，单向推送快照 + 拉取 Invoke 队列，接线极简）
1. **Blood → C++ 推送节点表**（`uia_tree.pack_nodes(...) -> str` 生成 UTF-8 文本，每行一个节点）：
   行格式（`\\`、`\t`、`\n` 转义或简单替换空格处理——标签不允许 tab/换行，生成时清洗即可）：
   `node_id\tparent_id\tcontrol_type\tname\tvalue\tx\ty\tw\th\tflags\ttoggle\tselected\n`
   - `control_type`：整数映射到 UIA 常量（约定：`1=Button`、`2=ListItem`、`3=MenuItem`、`4=Slider`、`5=Edit`、`6=ToggleButton`、`7=Text`、`8=CheckBox`——在 `uia_tree` 与 C++ 统一常量并写清）。
   - `flags` 位：`1=IsKeyboardFocusable/IsEnabled`、`2=支持 ValuePattern`、`4=支持 TogglePattern`、`8=支持 SelectionItemPattern`、`16=支持 InvokePattern`（按 flags 位决定 `GetPatternProvider` 返回什么接口）。
   - 坐标 `x,y,w,h` 是**屏幕 DIP 或物理像素？**：UIA `BoundingRectangle` 必须是**屏幕物理像素**（UIA 约定 DIP=屏幕像素即 Win32 像素，Win32 自身像素）——由 `main.blood` 推入时用窗口 `GetWindowRect` 或 C++ 侧在 `uia.cpp` 里加窗口原点偏移：`tb_uia_set_origin(left_px, top_px)` 由 C++ 在提供 BoundingRectangle 时加 `left/top`（推荐 C++ 记录宿主窗口左上角物理像素，Blood 只传窗口相对物理像素/DIP*scale 坐标，C++ 在 BoundingRectangle 里 `+ origin`；契约写明约定，探针测试验证 BoundingRectangle 落在窗口屏幕 rect 内！）。
2. **C++ 实现**：
   - `tb_uia_set_nodes(ptr_addr, byte_len)`：解析行文本替换静态节点缓存（`std::vector<Node>`），释放旧节点 COM 引用缓存，调 `UiaRaiseStructureChangedEvent(root_provider, StructureChangeType_ChildrenInvalidated, nullptr, 0)`（或 `ChildrenBulkAdded` 简单用 `StructureChangeType_ChildrenInvalidated` 带 root 安全，包 try/catch）。
   - `tb_uia_set_origin(int32_t left_px, int32_t top_px)` 和 `tb_uia_attach_hwnd(uint64_t hwnd_addr)`（root provider 用 `UiaGetRootNode`? 不需要：root fragment 的 `get_HostRawElementProvider` 返回窗口自身的 `IRawElementProviderSimple`？标准做法：root fragment 实现 `IRawElementProviderFragmentRoot` 或在 `get_HostRawElementProvider` 通过 `UiaHostProviderFromHwnd(hwnd, &prov)`（`uiautomationcore` 公开函数 `UiaHostProviderFromHwnd`！）取得宿主 HWND 默认 provider —— 用这个最标准省事！root 的 `get_HostRawElementProvider` 返回 `UiaHostProviderFromHwnd` 的结果，`get_FragmentRoot` 返回自身，`get_NativeWindowHandle` 返回 hwnd）。
   - `extern "C" __declspec(dllexport) IRawElementProviderSimple* tb_uia_provider(void)`：返回 root 的 `IRawElementProviderSimple*`（调用方在 `WM_GETOBJECT` 里：`if ((DWORD)dwParam == UiaRootObjectId) { IRawElementProviderSimple* p = tb_uia_provider(); if (!p) return 0; return UiaReturnRawElementProvider(hwnd, wParam, lParam, p); }` —— 注意 `UiaReturnRawElementProvider` 与 root 生命周期引用计数做好，不要泄漏或重复释放）。
   - 子节点枚举：`Fragment` root `GetChildren` 返回一级子节点数组；子节点 `Navigate`（Parent 回到 root/parent_id、NextSibling/PreviousSibling）实现简单完整；`get_BoundingRectangle` 返回 `x+origin_x, y+origin_y, w, h`；`get_IsOffscreen` 根据是否在客户区判定或 `0`；`GetPatternProvider` 按 `flags` 返回自持的 `IInvokeProvider`/`IValueProvider`/`IToggleProvider`/`ISelectionItemProvider`（节点自身多接口继承实现最省：子节点类 `UiaNode` 继承 `IRawElementProviderSimple`, `IRawElementProviderFragment`, `IInvokeProvider`, `IValueProvider`, `IToggleProvider`, `ISelectionItemProvider`，`QueryInterface` 按 flags 决定是否暴露对应接口给外部；`Invoke()` 往静态队列 push `node_id`，`SetValue(val)` 往队列 push `SET_VALUE` 编码事件，`Toggle()` push `TOGGLE` 编码事件）。
   - 导出给 Blood 轮询的队列接口：`tb_uia_poll_event() -> i32`（非空时弹出一条事件编码返回：正数编码动作类型与 node_id——简单两个函数 `tb_uia_take_action() -> i64` 返回 `(action_kind << 32) | node_id` 或返回两个函数 `tb_uia_event_count()`/`tb_uia_next_event_id()`/`...`，选最简单：一次打包成 `i64` 返回，`0` 表示无事件；`uia_tree.decode_event(ev: i64) -> (kind, node_id)` 纯函数解码并测试）。
   - `UiaRaiseAutomationEvent` 在 `Toggle`/`Invoke`/`SetValue` 时触发相应事件（如 `UIA_Toggle_ToggleStatePropertyId` / `UIA_Invoke_InvokedEventId`，安全判空包 try/catch）。
3. **独立探针与 .NET UIA 实测（这是 PRD G-02 的验收标准复现！）**：
   - `tools/uia_host_fixture.cpp`：创建一个小 Win32 窗口（类名 `TidebarUiaFixture`，标题 `"Tidebar UIA Fixture"`，`WS_OVERLAPPED | WS_VISIBLE`，但 **`WS_EX_NOACTIVATE` + `WS_EX_TOOLWINDOW`**，放在屏幕右下角不挡 Dock 测试的位置如 `(1700, 900)`，不调用 `SetForegroundWindow`，测试结束 `WM_CLOSE` 销毁）：
     - `WndProc` 处理 `WM_GETOBJECT`：`if ((DWORD)lParam == UiaRootObjectId)`（注意 `WM_GETOBJECT` 的 `lParam` 才是 `UiaRootObjectId`（`0xFFFFFFF0`），`wParam` 是 client id —— **务必核对 Win32 消息签名**：`WM_GETOBJECT` 签名是 `(WPARAM wParam = idObject, LPARAM lParam = idChild)`，**`UiaRootObjectId` 在 `lParam` 里！** 用 `lParam == (LPARAM)UiaRootObjectId`！写对！）返回 `UiaReturnRawElementProvider(hwnd, wParam, lParam, tb_uia_provider())`。
     - 窗口 `main` 里调用 `tb_uia_attach_hwnd(hwnd)` + `tb_uia_set_nodes(示例节点字符串)`（fixture 内置 4 个测试节点：Button `node_id=101` Name=`"音量，按钮"` flags 含 Invoke、Slider `node_id=102` Name=`"音量滑条"` value=`"42"` flags 含 Value、ToggleButton `node_id=103` Name=`"勿扰模式"` toggle=0 flags 含 Toggle、Text `node_id=104` Name=`"CPU 占用 42%"`）；实现 `Invoke`/`Toggle`/`SetValue` 动作时通过消息 `PostMessage` 或直接轮询 `tb_uia_take_action` 改变 fixture 内部值并更新节点（fixture 的消息循环每 30ms 调 `tb_uia_take_action()` 取出动作并更新缓存再 `tb_uia_set_nodes` 推回 —— 这样测试 Invoke 后 `Button` 被点击计数 +1、Slider `SetValue(75)` 后读回 value 变 `75`、Toggle 后 `ToggleState` 翻转！）；fixture 跑 ≤ 30s 或被 WM_CLOSE 自动退出。
   - `tools/verify-uia.py`：
     - 编译 `win/uia.cpp` + `tools/uia_host_fixture.cpp`（用 MSVC `vcvars64.bat` `cl /std:c++20 /EHsc` 链接 `uiautomationcore.lib ole32 oleaut32 user32` —— `uia.cpp` 用 C++/COM 可以带 `/EHsc`，只要它的符号不污染 Tidebar 的静态链接（Tidebar `package.blood` 不带 `/EHsc`? 看 package.blood c_flags `["-std=c++20", "-O2", "-DNDEBUG", ...]`：Blood 默认不加 `/EHsc` 时 MSVC STL `<vector>` 抛异常模板仍可用（项目已有 TU 用 std::vector，参考 `win/launcher.cpp` 怎么写头/异常 —— 照 `win/launcher.cpp` 的头部写法写 `uia.cpp` 确保 Blood 默认 c_flags 也能编译！在契约里注明））；fixture 单独编一个 exe（探针有自己的 `main` 不会被加进 `package.blood`）。
     - 启动 fixture 进程（后台 `subprocess.Popen`），用 PowerShell 脚本调用 .NET `UIAutomationClient` / `UIAutomationTypes`：
       `Add-Type -AssemblyName UIAutomationClient; Add-Type -AssemblyName UIAutomationTypes; $root = [System.Windows.Automation.AutomationElement]::FromHandle([IntPtr]<hwnd>); ...`
       断言：①能找到 `Name` 含 `"音量"` 的按钮节点（`FindAll(TreeScope_Descendants, Condition.TrueCondition)` 列表非空且含 Name 属性）；②能读 `Slider` 的 `ValuePattern.Current.Value` 初始为 `"42"` 且 `ValuePattern.SetValue("75")` 后 fixture 值变为 75；③能对 `Button` 调 `InvokePattern.Invoke()` 后 fixture 的点击计数变 1（fixture 可把状态写到一个临时 stdout 行或响应 `WM_USER` 查询、或写临时 JSON 状态文件供测试断言——简单用 fixture 每收到动作更新窗口标题如 `"Tidebar UIA Fixture clicks=1 val=75 toggle=0"`，PowerShell/Python 直接 `GetWindowTextW` 读标题断言，最干净可靠！）；④Toggle 后 `TogglePattern.Current.ToggleState` 翻转。
     - 测试结束 `PostMessage(WM_CLOSE)` 并等待进程退出（超时则 terminate 探针 fixture），恢复原窗口状态。
     - 跑通 `python tools/verify-uia.py` 真实 PASS！这是真实机器上的 UIA 黑盒验证，非常有说服力（不碰 `tidebar.exe`、不抢前台焦点、不动鼠标）。

## 交付 C：`src/uia_tree.blood` + `src/kbd_nav.blood`
- `uia_tree`：节点 struct `Node { id: i32, parent: i32, ctype: i32, name: str, value: str, x: f32, y: f32, w: f32, h: f32, flags: i32, toggle: i32, selected: i32 }`（`make_btn`/`make_slider`/`make_toggle` 等便利构造，控制类型与 flags 常量统一），`pack_nodes(nodes: Vec<Node>, ox: f32, oy: f32) -> str`（清洗 tab/换行、坐标取整）与 `decode_action(ev: i64) -> (kind, node_id)` 与 C++ 编码规则一致（≥ 12 条测试：编码文本不含未转义换行、坐标计算、flags 编码、事件解码往返）。
- `kbd_nav`：PRD G-02 全键盘导航纯模型：
  - `FocusRing { ids: Vec<i32>, cur: i32, visible: bool }`（节点 id 焦点列表，`cur` 下标 `-1` 无焦点）；`tab_next(ring, shift: bool) -> i32`（循环；`visible = true` 键盘模式开启焦点环）、`arrow_move(ring, dx, dy) -> i32`（或按行 grid 简化循环）、`mouse_move(ring) -> i32`（**鼠标移动自动隐藏焦点环 `visible=false` 但保留焦点** —— PRD 明确要求「键盘导航时显示高对比焦点环，鼠标移动后自动隐藏焦点环」）、`activate_key(vk) -> i32`（Enter/Space 返回 1 激活，Esc 返回 2 关闭并归还焦点，Tab 返回 3 移动，其它 0）、`focus_ring_rect(...)` 纯计算高对比焦点框几何。≥ 12 条测试（Tab 正反向循环、Shift+Tab、鼠标移动隐环、键盘恢复显环、Enter/Space/Esc 动作码、空列表不崩）。

## 验证与契约
- `blood check` ok、`blood test -k uia_tree` / `-k kbd_nav` 全绿（全量 `blood test` 若在 CPU 静默窗口外跑一次即可，若收到全量测试限制就只跑 `-k`）。
- `python tools/verify-uia.py` **实际运行并通过**（把结果日志路径与 PowerShell 断言输出贴进报告；独立 fixture 无风险）。
- 在契约写 integrator 接线片段（非常精简）：①`package.blood` `c_sources` 加 `"win/uia.cpp"`、`libs` 加 `"uiautomationcore"`；②`win/comp_host.cpp` WndProc 里加 5 行 `WM_GETOBJECT`（含 `#include <uiautomation.h>` 或 `<UIAutomationCoreApi.h>` 声明 `UiaReturnRawElementProvider`/`UiaRootObjectId`）与退出时 `tb_uia_shutdown`（释放 provider）；③`main()` `provide` 加 `tidebar.bridge_uia.Native` 的完整替换 `main()` 文本与 `run_app` `needs`；④`main.blood` 每 ~500ms 或 dirty 时用 `uia_tree` 收集当前可见岛/槽位/活动面板节点 `pack_nodes` → `bridge_uia.Native` 推送 + 轮询 `take_action` 执行对应按钮点击（给出启动/开始/时钟/音量滑条等最小节点清单示例代码，证明能直接编译；可在仓库外临时副本跑 `blood check` 预演通过！）。
- commit 你的新文件，worker_done 简明回报（测试数、.NET UIA 实测通过断言摘要）。目标 45 分钟。
