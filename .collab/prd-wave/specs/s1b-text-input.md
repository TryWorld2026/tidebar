这是你（S1 worker）的后续小任务（同一工作树 `C:/Users/18225/orca/workspaces/Tidebar/s1-home-data`）。你的 S1 已合入 main。先 `git status` 确认干净，执行 `git merge main` 对齐最新 main（快进/干净合并）。

# S1b：通用原生文本输入对话框 TU（`win/text_input.cpp`）—— 解锁 Home 快速添加、日历添加事件等输入闭环
状态文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/status/s1b-text-input.md`
契约文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-S1B-TEXT-INPUT.md`

## 严格文件边界（全部新建；不改任何现有文件）
- 新建 `win/text_input.cpp`（独立 C++20 TU，纯 Win32 自绘简单对话框窗口，不依赖资源文件、不 include `native.h`）
- 新建 `src/text_input_bridge.blood`（namespace `tidebar.bridge_tin`，`extern service Native`）
- 新建 `tools/probe_text_input.cpp` 与 `tools/verify-text-input.py`（独立探针测试，不启动 `tidebar.exe`）
共享：`CONTRACT-S1B-TEXT-INPUT.md`、`status/s1b-text-input.md`（绝对路径写主工作树共享目录）。

## 先读（只读）
- `win/comp_host.cpp` 里 `tb_prompt_hex_color`（grep `prompt_hex_color`）——读它现在怎么弹一个简单输入对话框（如果 `comp_host.cpp` 的 `prompt_hex_color` 已经是用 `CreateWindowExW` 自建编辑框对话框写的，你可以直接复用其模式并扩展为通用函数；如果它用了别的 Win32 API 也照其实现风格）。看它的 `DialogBox`/`CreateWindow` 做法和消息循环，做到**和项目一致的 UTF-16/UTF-8 处理与样式**。
- `src/bridge.blood` `prompt_hex_color` 声明；你的 `home_store.blood` 的 `parse_add(text, today_day, now_min)` / `apply_add(...)` 签名（读你自己刚写的 `src/home_store.blood` 写准确签名）与 `src/panel_calendar.blood`（读它的 click/hit 有无添加事件入口 id）。

## 交付 A：`win/text_input.cpp`
用纯 Win32 `CreateWindowExW` 创建一个临时模态对话框窗口（无 owner 或指定 owner HWND，居中于屏幕工作区或 owner 矩形，`WS_POPUP | WS_BORDER | WS_CAPTION | WS_SYSMENU`，尺寸约 `520×210` DIP × DPI 缩放；客户区放一个提示 `STATIC` 文本、一个 `EDIT` 输入框（默认聚焦并全选初始文本）、「确定」「取消」两个 `BUTTON`）：
- 消息循环：跑自己的 `GetMessage`/`DispatchMessage` 模态循环直到窗口关闭（`WM_CLOSE` → 视为取消结果 0，销毁窗口）；「确定」按钮 click（`BN_CLICKED`）→ 从 `EDIT` 取 `WM_GETTEXT` UTF-16 → 转 UTF-8 写入 `out`（确保以 NUL 结尾、不超 `cap`），保存写入字节数到结果变量并销毁窗口退出循环；「取消」按钮 → 返回 0。
- **键盘处理**：子类化 `EDIT`（`SetWindowLongPtrW(GWLP_WNDPROC, ...)` 保存旧 proc）拦截 `WM_KEYDOWN`：`VK_RETURN`（Enter）→ 触发与点「确定」完全相同的确认逻辑（`SendMessage(dlg, WM_COMMAND, MAKEWPARAM(ID_OK, BN_CLICKED), 0)` 或直接调用确认函数），返回 0 不发出响声；`VK_ESCAPE` → 取消销毁返回 0。`Tab` 默认焦点移动保持。保证旧 proc 在窗口销毁前恢复（或不使用长期悬挂指针，结构体局部保存 lpWndProc 到 `GWLP_USERDATA` 清理）。
- 外观干净：标准字体 `Segoe UI` 14pt（`CreateFontW` 创建并 `DeleteObject` 释放 GDI 句柄，不泄漏！），背景色与系统一致（`COLOR_BTNFACE+1` 刷背景或默认类背景刷）；结束时销毁所有子窗口由父窗口销毁自动完成，释放 GDI 对象句柄 0 泄漏。
- C ABI 导出（参数风格严格遵守 FFI 规则，字符串入参用 `(u64 ptr_addr, u64 byte_len)` 或 `mut out: [u8]`）：
  - `int32_t tb_tin_run(uint64_t title_addr, uint64_t title_len, uint64_t prompt_addr, uint64_t prompt_len, uint64_t init_addr, uint64_t init_len, uint8_t* out, size_t cap)`（在 `text_input_bridge.blood` 里对应声明：`fn run(title_addr: u64, title_len: u64, prompt_addr: u64, prompt_len: u64, init_addr: u64, init_len: u64, mut out: [u8]) -> i32 = "tb_tin_run"` —— `mut out: [u8]` 展开成 `(uint8_t* out, size_t cap)`，C++ 签名最后一个参数写成 `(uint8_t* out, size_t cap)` 或 `(uint8_t* out, uint64_t cap)` 项目习惯是 `size_t`，与 bridge.blood 现有 `mut out: [u8]` 一致）。返回值：**>0 = 用户确定后写入的 UTF-8 字节数**（允许空字符串确定时返回 0？区分「空字符串确定」与「取消」：确定即使空串也返回 **`1000000`**? 不要魔数——返回 `int32_t` 定义为：`>= 1` 非空输入字节数；`0` = 用户点了确定但输入为空；`-1` = 取消（Esc/点取消/关窗）！这样三种情况清晰区分：>0 有内容，==0 确定但空（调用方忽略空输入），-1 取消）。写进 bridge 注释与契约。
- **自动化测试钩子（仅测试用）**：导出 `int32_t tb_tin_run_for_test(...)`? 更简单：读环境变量 `TIDEBAR_TIN_AUTO`（值非空时：对话框正常创建后**不开模态等待人工**，立即把 `EDIT` 设成该环境变量值并走确认路径返回结果、销毁窗口；若 `TIDEBAR_TIN_AUTO_CANCEL=1` 则走取消路径返回 -1）。这样独立探针可以**真实创建窗口、设置文本、走确认/取消代码路径**，无需注入鼠标键盘就能自动测通全流程！（默认无环境变量时完全正常弹窗等待用户。）

## 交付 B：独立探针验证 `tools/verify-text-input.py`
编译 `probe_text_input.cpp` + `win/text_input.cpp`（链接 `user32 gdi32 comctl32 ole32`，纯 Win32）：
1. `TIDEBAR_TIN_AUTO="明天下午3点 看牙医"` → `tb_tin_run` 返回字节数 >0 且读回 UTF-8 与输入完全一致（中文 UTF-8 往返！）；
2. `TIDEBAR_TIN_AUTO_CANCEL=1` → 返回 `-1`；
3. `TIDEBAR_TIN_AUTO=""`（设环境变量为空字符串的特殊处理——用一个独立环境变量 `TIDEBAR_TIN_AUTO_EMPTY=1` 表示用户确定但输入空）→ 返回 `0`；
4. 验证 GDI/句柄不泄漏：连续跑 20 次自动模式（调用同一探针 `loop 20` 内部循环调 `tb_tin_run` 20 次）前后 `GetGuiResources(GR_GDI)` 增量 == 0 或 ≤ 2（断言增长 ≤ 2）。
探针自身可以安全运行（不启动 Tidebar、不抢鼠标键盘——自动模式窗口一闪即关；给窗口加 `WS_EX_TOOLWINDOW` 避免闪任务栏按钮）。

## 契约（给 integrator 的三处接线片段）
1. `package.blood` `c_sources` 加 `"win/text_input.cpp"`（无需新 lib 或写明需加 `comctl32` 若要）。
2. `main()` `provide` 加 `tidebar.bridge_tin.Native`（给完整替换后的 `main()` 函数文本）与 `run_app` `needs` 加 `tidebar.bridge_tin.Native`。
3. **Home 底部「添加到今天」交互闭环**（给精确 `main.blood` 补丁片段）：
   - 在 `panel_id == 8` 的 `home_click` 动作分支里，`act == 710`（底部添加行 id）时：调用 `tin.run(...)` 弹出标题「添加到今天」、提示「输入待办或日程，如「午餐 13:00」「买牛奶」「明天下午3点 看牙医」」、初始空串；返回 `>0` 时用 `std.text.from_utf8_lossy` 取文本 → `tidebar.home_store.parse_add(txt, today_day, mins)`（读你 `home_store` 实际签名）→ 若 `kind == 1` 待办 / `kind == 3` 便签直接 `tidebar.home_store.apply_add(plan, mut home_board, today_day)`（按你实际签名）并 `save_board` 落盘 → 若 `kind == 2` 日程调你的 `apply_event`/事件存储函数落盘 `events.json` → `home_state` 切到对应 tab 或保持并 `repaint = true`；
   - 日历月视图面板（`panel_id == 13`）也加一个「在选中日添加」按钮/快捷键（若 `panel_calendar` 有 id 直接用，若没有给出 main 里 `F2` 或一个菜单项触发同一输入 helper 的片段——给 `main.blood` 写一个共用 `priv fn prompt_and_add_home(...) -> i32` 小函数供 Home 和日历两处调用，代码完整可贴，并在仓库外临时副本跑 `blood check` 验证这段片段真能编译！）。临时副本把 `win/text_input.cpp` 加进 `package.blood` 后可跑一次 `blood build`（不运行 exe，只编译链接证明无符号缺失；若当前是 CPU 静默窗口就只做探针链接 + `blood check`）。

## 验证与提交
- `blood check` ok、`python tools/verify-text-input.py` PASS。
- commit 你的新文件，worker_done 简明回报（探针验证结果、GDI 增量、契约路径）。目标 30 分钟。
