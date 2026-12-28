# CONTRACT — G6 托盘宿主（D-03 / X-09）+ C-04 通知权限 Spike（owner: codex）

> 子工作树：`g6-tray-host`（基于 main@37268a0）。
> 单写者文件（新建）：`win/tray_host.cpp`、`src/tray.blood`、`src/tray_host_bridge.blood`、`tools/verify-tray.py`、`tools/tray_probe.cpp`、`tools/probe_notify.cpp`、`docs/verify/spikes/notify.md`；另外**仅允许**在 `package.blood` 的 `c_sources` 追加 `win/tray_host.cpp`（如需要）并在 `libs` 追加必要系统库（如 `uiautomationcore`）；不改 package.blood 其它行。
> **不碰** `src/main.blood`、`win/comp_host.cpp`、`win/native.h`、`win/*.cpp`（已有文件）、`src/tray*.blood` 之外的 src、`tools/tray_fixture.cpp`、其它 worker 文件。
> 共享协作：`E:/CodingXM/Tidebar/.collab/wave2/status/codex-tray.md`、本契约末尾「最终 API 契约」段。

## 1. 背景与已证实结论（先读 `docs/verify/spikes/tray.md` + `tools/tray_fixture.cpp`）

- Windows 11 build 26300，非管理员会话：无法枚举/拦截第三方 `Shell_NotifyIcon`（无文档 API，回调只发给各应用自己的 hwnd，禁止注入）。
- **可行路径 = UI Automation 镜像（已实测）**：
  - `Shell_TrayWnd` 的 UIA 树里有托盘按钮（`AutomationId="SystemTrayIcon"`、`ClassName="SystemTray.AccentButton"` / `SystemTray.ShowDesktopButton`）；溢出箭头是 `TrayNotifyWnd` 里最左的 `SystemTrayIcon/SystemTray.AccentButton`（本地化名字不可靠，按结构找）。
  - `IUIAutomationInvokePattern::Invoke()` 溢出箭头可打开 `TopLevelWindowForOverflowXamlIsland`（标题「系统托盘溢出窗口。」），其中列出全部第三方溢出图标（`Button`、`autoid="NotifyItemIcon"`、`class="SystemTray.NormalButton"`，`Name`=tooltip，60×60 cells，rect 物理像素），再 Invoke 一次关闭。
  - 对第三方图标 `Invoke()` 会向所有者发送真实 `WM_LBUTTONDOWN/UP + NIN_SELECT`（已验证）——无需移动光标/注入。
  - 可见区（非溢出）系统按钮同样可用 UIA 枚举/Invoke。
  - 图标位图提取（UIA `Image`）尚不确定；v1 可用首字母/默认 glyph 占位 + tooltip 名称（在契约诚实写明）。
- 原则：不注入 explorer、不挂钩第三方进程；Explorer 重启/托盘不存在时安全返回 0（不崩溃、不卡 UI）；所有 UIA 调用尽量短超时，失败即降级。

## 2. Deliverable A — 托盘宿主（可独立验证的最小闭环）

### 2.1 `win/tray_host.cpp`（新独立 TU，C ABI `tb_tray_*`）
参考 spike 的 UIA 用法（`tools/tray_fixture.cpp` 的 `--probe-uia`/`--probe-overflow` 实现可读，不可改；可借鉴其 COM/UIA 初始化与查找逻辑，自己重写）。导出函数建议（最终写进契约）：
```c
int32_t tb_tray_avail(void);                                  // 1 = 找到 Shell_TrayWnd/UIA 可用
int32_t tb_tray_refresh(void);                                // 重新枚举（打开溢出→读图标→关闭），返回图标计数（0..=64）
int32_t tb_tray_count(void);                                  // 上次枚举数量
int32_t tb_tray_kind(int32_t i);                              // 0 = 溢出第三方图标, 1 = 任务栏可见系统按钮, 2 = 可见第三方(pinned)
int32_t tb_tray_name(int32_t i, uint8_t* out, size_t cap);    // UTF-8 bytes（tooltip/Name），返回写入字节数
int32_t tb_tray_rect(int32_t i, float* x, float* y, float* w, float* h); // 物理像素 rect（可选；或返回 DIP 由上层换算）
int32_t tb_tray_invoke(int32_t i);                            // 左键激活（InvokePattern），1 ok
int32_t tb_tray_overflow_open(void);                          // 开溢出（若已开则 no-op）
int32_t tb_tray_overflow_close(void);
```
注意事项：
- 线程/COM：调用线程可能无 COM；用最短路径确保可用（参考 spike 如何在 fixture 里初始化 `IUIAutomation`，例如 `CoInitializeEx(COINIT_APARTMENTTHREADED)` + `CoCreateInstance(CLSID_CUIAutomation, ...)`；重复初始化要无害；每次 refresh 后释放节点缓存）。
- 枚举溢出图标需要短暂打开溢出 flyout（会闪一下）——只在 `tb_tray_refresh()` 做；缓存列表；调用方（未来 main.blood）负责节流。若 flyout 原本已开则保持；文档写清。
- 稳健性：空指针/越界索引返回 0/-1；UIA 失败/Explorer 重启/Taskbar 重建后重新可用；不崩、不阻塞 > ~300ms/次（尽量短）。
- 构建：把 `win/tray_host.cpp` 加入 `package.blood` c_sources；libs 视需要加 `uiautomationcore`（已检查 Spike 用的库：`ole32`, `oleaut32`, `user32`, `uuid`；Blood `libs` 里已有 `ole32`,`oleaut32`,`user32`，`uiautomationcore` 可能需要新增）。遵循 `win/draw_extra.cpp` 这类独立 TU 的写法（看它怎么包含 `tbhost`/头文件/避免与 comp_host 重复符号）。**不允许**违禁 c_flags（`-fno-exceptions` 等会被白名单拒绝；如遇 CRT/异常问题，参考 `ENGINEERING-NOTES.md` 的 crt 处理，优先保持 `blood build` 成功；若确实无法在 Blood 构建里链接 UIA，可让 tray_host.cpp 自包含并只在探针里用 clang 编译，同时如实报告）。
- 必须证明 `blood check` 仍 ok；`blood build -o dist/tidebar.exe` OK（先杀旧 tidebar.exe）。若因 `package.blood` 改动导致 build 失败且短时无法解决：回退 package.blood 改动，保留独立 TU 由 clang 编译验证，并在契约/报告里给出精确失败信息与建议。

### 2.2 `src/tray.blood`（namespace `tidebar.tray`，纯模型 + 测试）
- `TrayIcon` 值结构（index、kind、name 等——字符串如何存：建议 `names` 由宿主传 `Vec<str>` 或简单 `(idx,kind)` 列表 + 上层持有名字；参考 `switcher.blood` 的 `Vec<str>` 传参风格）。
- 托盘弹层布局（Smooth/blood-bar 风格）：网格（如 4 列 / `cols = ceil(sqrt(n))` clamp 1..4；cell 56–60 DIP，gap 8–12，圆角 12–14）、`layout_for(n)`、`cell_rect`、`hit(x,y,n)`、名称截断（CJK 宽字符感知可复用 `switcher.blood`/`widgets.blood` 思路但别复制粘贴整段）、可见系统按钮与溢出图标分组顺序、选择移动（方向键网格）、`is_system_kind` 等。
- 测试 ≥ 8 条：布局在边界内、不重叠、hit 正确、n=0/1/2/5/16、截断、分组/排序。

### 2.3 `src/tray_host_bridge.blood`（namespace `tidebar.bridge_tray`）
- 按 2.1 的最终 C ABI 声明 `extern service Native { ... }`（字符串 out-buffer 用 `mut out: [u8]` 或 `(ptr_addr, len)` 模式，与现有 bridge 一致）。不接线（main 不调用），只声明。

### 2.4 独立实机验证 `tools/tray_probe.cpp` + `tools/verify-tray.py`
- `tools/tray_probe.cpp`：小命令行 exe（不依赖 Blood），链接/包含 `win/tray_host.cpp`（直接 `#include "tray_host.cpp"` 或同编译），子命令：`avail`、`list`（打印 count + 每项 kind/name/rect）、`invoke <i>`、`open-overflow`、`close-overflow`；stdout 为 UTF-8/可解析行。用 clang++/g++ 编译（参考 `tools/tray_fixture.cpp` 构建命令），或通过 Blood build 后的 exe? 独立编译最稳。
- `tools/verify-tray.py`：
  1. 编译 `tools/tray_fixture.cpp`（若已有可复用）与 `tools/tray_probe.cpp`（clang++ 或 g++，`-std=c++20 -O2 -mwindows/-municode` 按需；记录命令）。
  2. 启动 fixture（注册一个 tooltip 可辨认的托盘图标，如 `TidebarTrayProbeFixture`，`--log <file>`）。
  3. 运行 probe `list`：断言 `count >= 1` 且能找到 fixture 名称；记录所有图标名。
  4. 运行 probe `invoke <fixture_idx>`：断言 fixture 日志出现 `NIN_SELECT`/`WM_LBUTTONDOWN`（证明真实激活；如果 fixture Invoke 在溢出里被弹出/收起影响，按 spike 的 verify 流程调整：先确保溢出打开）。
  5. `open-overflow` / `close-overflow` 幂等；结束清理 fixture 进程。
  6. 日志写到 `docs/verify/m2/verify-tray.log`（不存在目录则创建）。真实结果 PASS/FAIL；若环境差异导致 UIA 名/Z顺序变化要稳健（按 fixture 名查找）。
- 说明：本切片**不改 main.blood**，所以 tray 还未出现在 Tidebar UI；探针证明宿主可用 + 模型单测即可。集成阶段把 tray island/popup 接到 main.blood。

## 3. Deliverable B — C-04 通知权限 Spike

- 目标：为 PC-04「UserNotificationListener 读取通知」给出实测结论。写 `tools/probe_notify.cpp`（C++/WinRT 或原生 COM WinRT，参考 `win/media.cpp` 的 WinRT 用法与 `package.blood` 的 `windowsapp`/`runtimeobject` 等；独立 clang 编译最稳，可参考现有 `tools/probe-sysext.cpp` 的写法）：
  - 调用 `Windows.UI.Notifications.Management.UserNotificationListener::Current().GetAccessStatus()` 打印状态（Unspecified/Allowed/Denied/Unavailable）。
  - 尝试 `RequestAccessAsync()`（若可行/不挂起；注意可能返回 Unspecified 或需要 UI；加超时，不要无限等）并打印结果。
  - 若 Allowed：`GetNotificationsAsync(NotificationKinds::Toast)` 打印数量、AppInfo 显示名、标题/正文摘要（仅内存打印，不落盘）。
  - 探测 `wpndatabase.db` 位置与只读可读性（`%LOCALAPPDATA%\Microsoft\Windows\Notifications\wpndatabase.db` 是否存在/可否以读共享打开；可用 `CreateFileW(FILE_SHARE_READ|WRITE|DELETE)` 测试；不要尝试写）。
  - 记录是否需要在未打包桌面应用下走 `UserNotificationListener` 权限弹窗、真实可行性、失败模式。
- 输出 `docs/verify/spikes/notify.md`：机器/日期、编译命令、实测输出（原始关键行）、结论与实现建议（若不可用 → 诚实入口/降级方案；若可用 → 最小实现建议 + 需要的新文件/FFI）。
- 若 `RequestAccessAsync` 可能弹出系统权限弹窗影响当前机器：谨慎处理（可先只读 `GetAccessStatus`；需要请求授权时说明并尽量用后台超时/可取消方式；若弹出未决弹窗，记录并继续，不要反复触发）。

## 4. 验证、报告与交付

- `blood check` ok；`blood test -k tray` 全绿；`blood test` 全绿；如改 package.blood：`blood build -o dist/tidebar.exe` OK（尽量证明；失败要如实报告根因与已回退状态）。
- `python tools/verify-tray.py` 通过（实机 UIA 证据）→ `docs/verify/m2/verify-tray.log`。
- `tools/probe_notify.cpp` 编译运行 → `docs/verify/spikes/notify.md`。
- `CONTRACT-TRAY.md` 末尾补「最终 API 契约」：`tb_tray_*` 精确签名/语义/单位、Blood bridge 服务名、`src/tray.blood` API、接入 main.blood 的建议（tray island/popup 的 draw/hit/click 契约、节流、Com 线程注意、Explorer 重启）；`status/codex-tray.md` 记录进度/决定/问题；子工作树分支提交。
- 注意：本机 GUI 被 omp 用于面板动画实机验证，你的探针是独立 exe（不启动 Tidebar 单实例、不读写 `%APPDATA%\Tidebar`），可安全并行；避免启动真实的 `dist/tidebar.exe`（除非 clang 探针需要，尽量不用）。
