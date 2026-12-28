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

---

## 5. 最终 API 契约（G6 托盘宿主 + C-04 Spike 交付，2026-12-28）

> 交付验证：`blood check` ok；`blood test -k tray` 11/11；`blood test` 全绿；`blood build -o dist/tidebar.exe` OK（导出 10 个 `tb_tray_*`，无 MSVCP/VCRUNTIME 导入）；`python tools/verify-tray.py` 20/20 PASS → `docs/verify/m2/verify-tray.log`；`docs/verify/spikes/notify.md`。
> `package.blood` 只改一行：`c_sources` 追加 `win/tray_host.cpp`；`libs` 无需追加（`ole32`/`oleaut32`/`user32` 已有；`CUIAutomation`/`IUIAutomation` GUID 在 MSVC/clang-cl 下由 `__uuidof` 头文件属性生成，不依赖 `uuid.lib`）。

### 5.1 C ABI — `win/tray_host.cpp`（独立 TU，`extern "C"`，无 C++ stdlib）

路径/结构：UIA 镜像 Explorer 的托盘；`Shell_TrayWnd` 树中 `AutomationId="SystemTrayIcon"` 的 `Button`（`ClassName="SystemTray.AccentButton"` 为系统按钮，最左一个是溢出 chevron 被排除；`SystemTray.ShowDesktopButton` 也列为系统按钮）+ `AutomationId="NotifyItemIcon"`（pinned 第三方）；溢出窗口 `TopLevelWindowForOverflowXamlIsland`（fallback `NotifyIconOverflowWindow`）里 `AutomationId="NotifyItemIcon"` / `ClassName="SystemTray.NormalButton"` 的 `Button`（`Name` = tooltip）。不按本地化名称匹配。不注入、不挂钩、不移动光标。

```c
int32_t tb_tray_avail(void);
int32_t tb_tray_refresh(void);
int32_t tb_tray_count(void);
int32_t tb_tray_kind(int32_t i);
int32_t tb_tray_name(int32_t i, uint8_t* out, size_t cap);
int32_t tb_tray_rect(int32_t i, float* x, float* y, float* w, float* h);
int32_t tb_tray_rect4(int32_t i, uint8_t* out, size_t cap);
int32_t tb_tray_invoke(int32_t i);
int32_t tb_tray_overflow_open(void);
int32_t tb_tray_overflow_close(void);
```

| 导出 | 语义 / 返回值 / 单位 |
|---|---|
| `tb_tray_avail()` | `1` = `Shell_TrayWnd` 存在且 `IUIAutomation::ElementFromHandle` 成功；`0` = Explorer/任务栏/UIA 不可用。约 15–20 ms。 |
| `tb_tray_refresh()` | 重新枚举并重建进程内缓存，返回图标数 `0..=64`（UIA/Explorer 不可用 → `0`，缓存清空）。缓存顺序：**可见区按钮按 `rect.left` 升序（同 x 按 top）**（不含 chevron），**随后溢出图标按 flyout 网格顺序**。溢出窗口存在且当前隐藏时：UIA Invoke chevron → 等窗口可见（≤320 ms）→ 等首图标 rect 连续两次采样一致（≤450 ms，等打开动画结束；动画期间 rect 被裁剪，如 y=48/h=41）→ `FindAll` 读全部按钮 → Invoke chevron 关闭（≤320 ms，失败 30 ms 后重试一次）。**若 flyout 原本已打开则保持打开**。实测冷刷新 ≈0.78–0.9 s（打开动画 ~250 ms + 关闭动画 ~250 ms 为 Explorer 固有延迟）；flyout 已开时仅扫描 ≈0.15–0.2 s；Explorer UIA provider 繁忙时偶发数秒（新图标刚注册时观测到一次 5.5 s）。 |
| `tb_tray_count()` | 上次 `refresh()` 的缓存数量（新进程为 0）。 |
| `tb_tray_kind(i)` | `0` 溢出第三方图标；`1` 可见任务栏系统按钮（AccentButton 非 chevron、ShowDesktop）；`2` 可见第三方 pinned（`autoid=NotifyItemIcon` 或 `class=SystemTray.NormalButton`）；`-1` 越界。 |
| `tb_tray_name(i, out, cap)` | 返回 tooltip/`Name` 的**完整 UTF-8 字节长度**（可能 > `cap-1`）；当 `out != null && cap > 0` 时写 `min(len, cap-1)` 字节 + NUL；`-1` 越界。名称可能多行（如 `" Clash Verge 2.6.0\n系统代理: on\nTUN: on..."`），取首行/截断由 `src/tray.blood` 负责。建议 buffer 1024 字节。 |
| `tb_tray_rect(i, x, y, w, h)` | 写**物理像素屏幕坐标**（UIA `BoundingRectangle`；调用进程需 DPI-aware，与 `tray_fixture` 一致）。`1` ok；`0` 越界或四指针全 null；单个指针可为 null（跳过）。溢出图标为 Explorer 的 60×60 物理像素 cell（如 `2131,73,60,60`）；可见系统按钮约 36×48 / 81×48。 |
| `tb_tray_rect4(i, out, cap)` | 同 `rect`，以 4 个小端 `f32`（x,y,w,h）写入 ≥16 字节 buffer（Blood `mut out: [u8]` 友好）。`1` ok；`0` 越界/`cap<16`/`out=null`。 |
| `tb_tray_invoke(i)` | 左键激活（`IUIAutomationInvokePattern::Invoke`，向所有者发送真实 `WM_LBUTTONDOWN`/`WM_LBUTTONUP`/`NIN_SELECT`，坐标 = 图标中心）。`1` Invoke 成功，`0` 越界/元素缺失/失败。可见按钮：按缓存 rect（±1 px）重新定位，失败按左→右位置 fallback（~0.15 s）。溢出图标：如 flyout 关闭则打开并等打开动画结束（保证点击坐标为最终图标中心）、按溢出位置+tooltip 名定位、Invoke、等 40 ms 再关闭 flyout（关闭失败重试一次）；flyout 原本已开则不动它（~0.6–0.65 s）。**不要在 flyout 打开动画未结束时 Invoke**：元素存在但坐标/命中在动画中间态，可能丢点击。 |
| `tb_tray_overflow_open()` | 已开 → no-op `1`；隐藏 → Invoke chevron，窗口可见即 `1`（约 50–200 ms，不等动画结束）；无溢出窗口/Invoke 失败 → `0`。 |
| `tb_tray_overflow_close()` | 无溢出窗口或已隐藏 → `1`；可见 → Invoke chevron 并等 `IsWindowVisible == false`（≤320 ms）→ `1`；否则 `0`（约 250–400 ms，等关闭动画）。 |

- **线程/COM**：仅单线程（Tidebar UI/STA 线程）调用。首次调用 `CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED)`（`S_OK`/`S_FALSE`/`RPC_E_CHANGED_MODE` 均接受，不改变调用方已有 apartment，不 `CoUninitialize`），再 `CoCreateInstance(CLSID_CUIAutomation)` 并静态缓存 `IUIAutomation*`。无窗口、无 UIA 事件订阅、无钩子。缓存为每进程静态（跨进程不共享）。
- **稳健性**：每次调用重新 `FindWindow`/`ElementFromHandle`，不跨调用缓存 UIA 元素 → Explorer 重启/Taskbar 重建后下次 `refresh` 自动恢复；Explorer 不在 → `avail=0`/`refresh=0`，不崩；所有空指针/越界安全。
- 构建说明：MSVC / clang-cl 用 `__uuidof(CUIAutomation)`/`__uuidof(IUIAutomation)`；MinGW-w64（standalone probe）用 `libuuid` 的 `CLSID_CUIAutomation`/`IID_IUIAutomation`（`#if defined(_MSC_VER)` 分支）。

### 5.2 Blood bridge — `src/tray_host_bridge.blood`

`namespace tidebar.bridge_tray`，`extern service Native`（服务名 `tidebar.bridge_tray.Native`，**未接线**，main.blood 不调用）：`avail()`, `refresh()`, `count()`, `kind(i)`, `name(i, mut out: [u8])`, `rect4(i, mut out: [u8])`, `invoke(i)`, `overflow_open()`, `overflow_close()` — 映射到上表同名 `tb_tray_*`（`mut out: [u8]` → `(uint8_t*, size_t)`）。语义/返回值/单位与 5.1 完全一致；`tb_tray_rect`（4 个 `float*`）不经 Blood FFI，Blood 侧用 `rect4`（16 字节 buffer，f32×4 小端）。

### 5.3 `src/tray.blood`（`namespace tidebar.tray`，纯模型，单位 DIP）

- 常量：`KIND_OVERFLOW=0`, `KIND_SYSTEM=1`, `KIND_PINNED=2`, `KIND_UNKNOWN=3`；`MAX_ICONS=64`, `MAX_COLS=4`, `PAD=12.0`, `GAP=8.0`, `HEADER_H=32.0`, `RADIUS=14.0`, `CELL=60.0`, `CELL_DENSE=56.0`, `DENSE_ABOVE=16`。
- 值类型：`Rect { x, y, w, h }`、`Layout { w, h, pad, header_h, cols, rows, cell, gap, radius, grid_w, grid_h }`（均 `@derive(Copy)`）。
- `cols_for(n) -> i32`：`ceil(sqrt(n))` clamp 1..4（0/1→1，2..4→2，5..9→3，≥10→4）。
- `layout_for(n) -> Layout`：`nn = clamp(n,1,64)`；`rows = ceil(nn/cols)`；`cell = 60`（`nn<=16`）否则 `56`；`grid_w = cols*cell + (cols-1)*gap`，`grid_h = rows*cell + (rows-1)*gap`；`w = grid_w + 2*pad`，`h = header_h + grid_h + 2*pad`（header 在最上，网格自 `(pad, pad+header_h)` 起 row-major）。16 图标：288×320；17 图标：272×368。
- `cell_rect(l, i) -> Rect`：row-major cell；`i < 0` 或 `>= cols*rows` 返回零矩形。
- `hit(l, n, x, y) -> i32`：`[0, min(n, cols*rows))` 内命中的 cell 索引，间隙/外部/`n<=0` → `-1`。
- 分组：`is_overflow_kind/is_system_kind/is_pinned_kind(kind) -> bool`；`kind_rank(kind)`（pinned 0, system 1, overflow 2, 其它 3）；`group_order(kinds: Vec<i32>) -> Vec<i32>`（稳定分组：pinned → system → overflow → unknown，返回原列表索引）；`count_kind(kinds, kind) -> i32`。
- 选择：`clamp_sel(sel, n)`；`step(sel, delta, n)`（全回绕）；`grid_move(sel, dx, dy, cols, n)`（dx 行内回绕含短尾行，dy 首/尾行 clamp 不回绕，`cols<=0` 视为 1 列）；`move_sel(l, sel, dx, dy, n) = grid_move(..., l.cols, ...)`。
- 文本：`text_width(s)`（列宽：ASCII/歧义 1，CJK/全角/emoji 2，控制字符 0，`…` 1）；`truncate_name(name, max_cols)`（超宽时保留 `…` 1 列，按码点边界截断；`max_cols<=0`→`""`；`max_cols==1`→`"…"`）；`display_name(name)`（tooltip 首行 + trim，空 → `"?"`）；`label_cols(l)`；`label(name, l) = truncate_name(display_name(name), label_cols(l))`（60/56 DIP cell → 8 列）。
- 测试：11 条 `test "tray ..."`（布局边界/不重叠、n=0/1/2/5/16/17/64、hit、密度切换、分组顺序、截断、首行、标签、导航）。`blood test -k tray` 11/11。

### 5.4 接入 `main.blood` 的建议（Wave 2.5）

1. **数据流**：打开托盘弹层（或 hover 停留 ≥120 ms）时调用 `bridge_tray.Native.refresh()` → `n`；对 `i in 0..n`：`kind(i)`、`name(i, buf1024)`（按返回长度切 `str`）、`rect4(i, buf16)`（解析 4×f32 物理像素，可选，仅用于锚点/截图裁剪）→ `names: Vec<str>` + `kinds: Vec<i32>` → `order = tidebar.tray.group_order(kinds)`；显示槽位 `s` 对应原索引 `order[s]`，绘制用 `layout_for(n)` + `cell_rect(l, s)` + `label(names[idx], l)`；点击时 `s = hit(l, n, lx, ly)` → `idx = order[s]` → `invoke(idx)`。
2. **节流/线程**：冷 `refresh()` ≈0.8 s、溢出 invoke ≈0.6 s，绝不可在 `draw_frame`/动画帧内调用；用弹层打开事件触发一次并显示上次缓存/占位，最小刷新间隔 ≥1.5 s。Explorer UIA provider 繁忙时单次 UIA 调用可能阻塞数秒（宿主侧无法取消跨进程 COM 调用）→ 若不能接受 UI 线程一次性卡顿，Wave 2.5 可把 `refresh`/`invoke` 放到 worker 线程（宿主内部不依赖 UI 线程，但需保证同线程调用；`g_uia` 非线程安全，需加锁或限定单线程）并加异步结果回传。UI 线程直接调用时，期间冻结输入/动画是预期行为。
3. **COM 线程**：在 Tidebar UI 线程（STA，comp_host 已初始化 COM）调用即可，宿主复用该 apartment；不要从 MTA worker 调用 UIA。
4. **交互时序**：点击溢出图标时，建议先隐藏 Tidebar 自己的弹层再调 `invoke(idx)`，避免 Explorer 的 overflow flyout 与 Tidebar popup 抢焦点（flyout 失焦会自动关闭）；`invoke` 返回时 flyout 已关闭。键盘：方向键 `move_sel(l, sel, dx, dy, n)`，Enter=`invoke`，Esc=关闭。
5. **Explorer 重启 / 任务栏隐藏**：`avail()==0` 或 `refresh()==0` 时在弹层显示诚实降级（“系统托盘暂不可用”），不要显示陈旧列表；Explorer 恢复后下一次 `refresh` 自动恢复（宿主无跨调用元素缓存）。若未来要 Tidebar 自有图标用 `NIM_ADD`（spike §5.1 的 `tb_tray_init/add/poll/own_rect` 设计，本次未实现）。
6. **通知（C-04）**：见 `docs/verify/spikes/notify.md`：本机 `GetAccessStatus()=Allowed`，`GetNotificationsAsync(Toast)` 可读（7 条，~180 ms，app/title/body/time），`wpndatabase.db` 只读可打开（不推荐直接读）。建议实现 `win/notify_host.cpp`（`tb_notify_avail/status/request_access/poll/count/app/title/body/time_ms/open_settings`），沿用 `win/media.cpp` 的 C++/WinRT + 静态 CRT 写法；`Unspecified` 首次授权弹窗路径未实机验证（探针 `--request` 可测）。

### 5.5 已知限制（诚实声明）

- UIA 取不到第三方图标位图/`HICON`：v1 用首字母/默认 glyph 占位 + tooltip 名称（可选后续：对 `tb_tray_rect` 的屏幕矩形截图裁剪，仅当 tray/flyout 可见时）。
- 第三方图标只能左键 `Invoke`；右键菜单（`WM_CONTEXTMENU`）不可用。可见系统按钮（网络/音量/时钟等）的 Invoke 会触发系统 UI（flyout/设置），本轮只验证了结构与 chevron/fixture；未逐一验证系统按钮点击后果。
- 可见区 pinned 第三方图标（kind 2）本机不存在，归类基于 UIA 属性结构，未实机验证。
- 仅主任务栏 `Shell_TrayWnd`（不含 `Shell_SecondaryTrayWnd` 多显示器副栏）；旧式 `NotifyIconOverflowWindow` 仅做窗口查找 fallback（Win11 26300 不存在该窗口，其 UIA 结构未验证）。
- 冷 `refresh()` ≈0.78–0.9 s，溢出 `invoke` ≈0.6–0.65 s，`open-overflow` ≈50–200 ms，`close-overflow` ≈250–400 ms；UIA provider 繁忙时偶发数秒阻塞（无超时机制）。
- 单线程/每进程缓存；`tb_tray_refresh()` 期间会短暂闪现一次 Explorer 溢出 flyout（≤每次调用一次）。
- 名称取 `Name`（tooltip），可能是多行/动态更新（如 Clash Verge 代理状态），模型层只显示首行、8 列截断。
