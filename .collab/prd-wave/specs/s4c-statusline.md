这是你（S4 worker）的后续任务（同一工作树 `C:/Users/18225/orca/workspaces/Tidebar/s4-pill-ui`）。你的 G-02 已合入 main。先 `git status` 确认干净，执行 `git merge main` 对齐最新 main（快进/干净合并）。

# S4c：PRD M7 门禁 `--statusline` 快路径（stdin JSON → 解析 → 写缓存 → 输出状态行，< 200ms、EOF 不挂死、无 GUI 初始化）+ 零 VC 导入原生辅助 TU
状态文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/status/s4c-statusline.md`
契约文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-STATUSLINE.md`

## 严格文件边界（只允许这些新文件；不改任何现有文件！）
- 新建 `win/statusline_host.cpp`（独立 C++20 TU，纯 Win32，不 include `native.h`，遵循项目 CRT 静态链接规范——**编译探针时用 `/NODEFAULTLIB:msvcprt` + 静态 `libvcruntime` 并检查 PE 导入无 MSVCP140/VCRUNTIME140**（你刚做过同样验证，沿用该写法：不用 `std::to_wstring`/`std::stoi`/locale 重模板，读文件与写文件用 `CreateFileW`/`ReadFile`/`WriteFile` 简单代码，管道 stdout 写用 `WriteFile(GetStdHandle(STD_OUTPUT_HANDLE), ...)`））
- 新建 `src/statusline_bridge.blood`（namespace `tidebar.bridge_sl`，声明 `Native` 服务）
- 新建 `src/statusline.blood`（namespace `tidebar.statusline`：纯解析/格式化/缓存合并模型 + ≥ 16 条测试）
- 新建 `tools/verify-statusline.py`（编译独立探针并跑延迟/EOF/字节哈希一致性实测）
共享：`CONTRACT-STATUSLINE.md`、`status/s4c-statusline.md`（绝对路径写主工作树共享目录）。

## 先读
1. `docs/PRD.md` 的 M7 门禁行（原文：「`--statusline` 500ms 超时预算内返回（实测 < 200ms）且写入字节数/哈希一致；无 TTY stdin EOF 不挂死」）与 `F-01` 行；
2. `src/ai_usage.blood` 的 `parse_claude_statusline(src: str, now_sec: i64) -> Option<AccountUsage>`（读 `AccountUsage` struct 字段名！读函数体看输入 JSON 的 schema 字段）以及它的文件路径候选 `statusline-usage.json`（`path_candidates` 里看到 `Tidebar\statusline-usage.json` 路径约定 —— 读 `ai_usage.blood` 里读取这个缓存文件的函数名/路径格式，保证我们 `--statusline` 写入的文件正是 AI 用量面板下次读取的文件！如果 `ai_usage` 期望的是 Claude 原始 JSON 存盘，那我们写原始 JSON 到 `%APPDATA%\Tidebar\statusline-usage.json` 最一致——核对代码后选定并写明）。
3. `src/settings.blood` 怎么拿 `%APPDATA%` 路径（`std.sys.Env` 的读取方式）与 `std.sys.Fs` 读写文件方式（读代码确认 `std.sys.Fs` 是否有读文件/写文件函数以及签名；若有则 Blood 直接写缓存 JSON 更快、连 C++ 写文件都不需要！C++ 只负责 **stdin 有界非阻塞/超时读取** 与 **stdout 快速写回**！）。

## 交付 A：`win/statusline_host.cpp`（只做 stdin/stdout/计时三件小事，纯 Win32 kernel32，零新库）
- 导出 `int64_t tb_sl_now_ms(void)`（`GetTickCount64()` 返回 ms，供延迟测量）；
- 导出 `int32_t tb_sl_read_stdin(uint8_t* out, size_t cap, int32_t timeout_ms)`（或签名 `(out_ptr: u64, cap: u64, timeout_ms: i32)`? 用 Blood FFI 最清晰的 `mut out: [u8]` 参数展开 `(uint8_t* out, size_t cap)` 配合 `timeout_ms: i32`：`fn read_stdin(mut out: [u8], timeout_ms: i32) -> i32` —— C 签名 `int32_t tb_sl_read_stdin(uint8_t* out, size_t cap, int32_t timeout_ms)`）：
  - 用 `GetStdHandle(STD_INPUT_HANDLE)`；若句柄无效或 `GetFileType` 为 `FILE_TYPE_UNKNOWN` 且 `GetLastError()!=0` → 返回 `0`（EOF/无 stdin，立即返回不挂！）；
  - **管道输入用 `PeekNamedPipe` 循环等待（带总超时上限默认 `timeout_ms`（调用方传 120ms））**：每隔 5ms `Sleep(5)` 轮询 `PeekNamedPipe` 是否有字节可读，一旦读到字节：先读当前可用全部字节（`ReadFile` 读可用大小），然后**再宽限极短聚合窗口（例如再 `PeekNamedPipe` 最多等 15ms 把同一次写入的剩余字节拼齐，确保大 JSON 一次性写完整读全，保证「字节数/哈希一致」）** 后返回总读取字节数（UTF-8 字节原样写入 `out`，不超 `cap`；`cap` 夹取上限 1MB 防异常大输入）；
  - 若 `GetFileType` 是 `FILE_TYPE_DISK`（重定向文件 stdin）：直接 `ReadFile` 读到 EOF（文件读永不挂）；
  - 若 `GetFileType` 是 `FILE_TYPE_CHAR`（交互式控制台 TTY，没人重定向 stdin！）：**不要阻塞等用户打字**——直接 `PeekConsoleInputW` 或立即返回 0 并写注释（PRD 要求「无 TTY stdin EOF 不挂死」，交互 TTY 直接返回 0 不挂死最稳）；
  - 若超时内始终无字节到达：返回 0（超时 EOF 语义，绝不无限等待）。
- 导出 `int32_t tb_sl_write_stdout(ptr_addr: u64, byte_len: u64)`：用 `WriteFile(GetStdHandle(STD_OUTPUT_HANDLE), ...)` 把 UTF-8 字节原样写出（处理短写循环直到写完或错误），返回写入字节数（`SetConsoleMode` 不需要，管道二进制原样写不转码——保证「写入字节数/哈希一致」！若控制台为 UTF-8 显示注意 PRD 指的是缓存文件写入字节一致，读 PRD 原文「写入字节数/哈希一致」理解是写盘 JSON 或 stdout 内容一致，两边都保证**原样字节不变**最稳）。

## 交付 B：`src/statusline.blood`（纯解析/缓存提取 + ≥ 16 条测试）
- 复用 `tidebar.ai_usage` 的解析函数（读 `parse_claude_statusline` 返回的 `AccountUsage` 字段：5h 已用百分比/剩余、周窗口、重置时间等）：
  - `extract_summary(src: str, now_sec: i64) -> str`（返回紧凑摘要文本如 `5h:42% 周:18%` 或空 `""` 若 JSON 无效）；
  - `cache_json(raw: str) -> str`（验证 `raw` 含 `{` 且能解析出至少一个用量字段才返回清洗后原文（去掉 NUL 尾），非法输入返回 `""` 防止把垃圾覆盖好缓存）；
  - `valid_cache_bytes(raw: str) -> bool`（宿主写盘前校验：非空且以 `{` 开头、`parse_claude_statusline` 解析成功才落盘）；
  - 单测用 `ai_usage.blood` 现有测试里的 statusline JSON 样本（读它的测试块拿一个真实测试 JSON 样例复制到测试里），测试合法 JSON 通过且返回非空摘要、垃圾字符串不覆盖缓存、空串返回 false。

## 交付 C：探针 `tools/verify-statusline.py`（独立 exe 实测 < 200ms、EOF 不挂、哈希一致）
写一个独立 C++ `main` 探针调用 `statusline_host.cpp` 的 stdin/stdout 函数（模拟 main 行为：`t0=GetTickCount64()` → `read_stdin(buf, cap, 120)` → 把读到的原始字节原样 `write_stdout`（模拟透传字节一致性测试）→ 打印到 stderr 或第二参数写耗时文件？stdout 用于字节一致断言，把耗时写到 `argv[1]` 指定的临时文件里或 stderr 管道，用 `QueryPerformanceCounter` 在 C++ 内部写 stderr 一行 `elapsed_us=...`）：
1. Python `subprocess.Popen([probe_exe, time_file], stdin=PIPE, stdout=PIPE, stderr=PIPE)`，喂入一段典型 statusline JSON（长度 ~2KB，UTF-8 含中文标签字段）并关闭 stdin（`communicate(input=raw)`）→ 断言：
   - 进程在 **< 200ms** 内完成（用 `communicate(timeout=0.5)` 外层超时 < 0.5s 同时读 stderr 的 `elapsed_us` 断言进程内从启动到返回耗时 **< 200000us = 200ms**，目标尽量 < 30ms！）；
   - `stdout` 读回字节与输入 `raw` **逐字节完全一致**（`len(out_bytes) == len(raw)` 且 `hashlib.sha256` 相等 —— 直接对应 PRD「写入字节数/哈希一致」！）；
2. EOF 不挂死：①完全不给 stdin 直接关闭管道（`stdin=PIPE` 立即关闭）→ 进程 **< 120ms** 返回 exit 0；②`stdin=subprocess.DEVNULL` → 不挂死正常退出。
3. PE 导入检查：读探针 exe 的 PE 导入表（复制/内嵌 PE 导入解析小函数）断言**不包含** `VCRUNTIME140*.dll` 或 `MSVCP140*.dll`（证明此模块加进 Tidebar 后不破坏零 VC 运行时门禁！）。
探针编译用 MSVC `cl /std:c++20 /O2 /EHsc-` 或项目同等 flags（`/NODEFAULTLIB:msvcprt` 与静态 libvcruntime 方式照你上一个任务验证通过的方案），全部实测 PASS。

## 契约（给 integrator 的主程序 `--statusline` 接入片段，极重要要简单且快）
给 integrator 一段**放在 `main.blood` 的 `pub fn main()` 最顶部、任何 `provide { tidebar.bridge.Win }` 之前**（不创建窗口、不启动钩子！）的快路径代码：
- 解析 `std.os.args()`（需 `std.sys.Env` —— 检查 `args` 获取需要什么 `needs`/`provide`：读当前 `main.blood` `main()` 里 `arg_has` 怎么被调用（`run_app` 用了 `std.os.args()` 需要 `needs { std.sys.Env }`）→ 把 `--statusline` 判断放在 `provide { std.sys.Host }` 和 `provide { std.sys.Env }` 内、但**在 `provide { tidebar.bridge.Win }` 之外**（这样完全不初始化 GUI 窗口！同时 `provide { tidebar.bridge_sl.Native }` 只给这条快路径用）；
- 快路径内 `tb_sl_read_stdin` 读最多 120ms（正常 Claude Code 一次写入 JSON 后关 stdin 会在几毫秒内读齐）→ 用 `statusline.cache_json` 校验合法 → 写到 `%APPDATA%\Tidebar\statusline-usage.json`（用 `std.sys.Fs` 写文件或 `Win.write_atomic`？`Win.write_atomic` 需要 `bridge.Win` service —— 若不想 `provide bridge.Win`（会不会触发窗口初始化？看 `bridge.Win` 只是 extern service，provide 本身只是提供能力上下文**不创建窗口**——`tb_init` 才被 `run_app` 调用！确认 `provide` 是纯能力作用域标记后写 `Win.write_atomic` 最干净，在临时副本 `blood build` 验证链接！），失败 fallback 用 `std.sys.Fs` 写）→ 向 stdout 输出一个紧凑状态行（如 `Tidebar SL ok` 或直接 echo 原始 JSON，选一个写清行为）→ `return 0`（退出码 0）；
- 在仓库外临时副本（`D:/18225/Temp/s4c-dry`）把 `win/statusline_host.cpp` 加进 `package.blood` 并插入你的 `main.blood` 快路径补丁 → **`blood build` 成功**（不运行生成的主 exe，或者你可以**直接运行这个临时 exe 加 `--statusline` 参数并用 Python `subprocess` 喂 JSON 实测它的真实端到端耗时！**——临时 exe 用 `--statusline` 不会启动窗口/不会抢 Tidebar 单实例 Mutex（前提是你的快路径在 `tb_init` 单实例互斥**之前** return！强调在 `main()` 最前 return，绝不调用 `Win.init`！验证用 PowerShell/Python 检查进程 200ms 内退出且无窗口创建），若它真做到 <200ms 且不创建窗口，那就是直接实测通过的完整证据，写进报告！）
- commit 你的新文件，worker_done 简明回报（实测延迟 ms、EOF 耗时、哈希一致结论、临时副本端到端实测耗时）。目标 40 分钟。
