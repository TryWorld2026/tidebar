# CONTRACT-STATUSLINE — PRD M7 门禁：`--statusline` 快路径（F-01 ③）

S4c 交付（全部**新建**文件；未改任何现有文件；基线 `main` @ `a0d7609`）：

| 文件 | 说明 |
|---|---|
| `win/statusline_host.cpp` | 独立 C++20 TU，纯 kernel32（零 CRT/STL，不 include native.h）：`tb_sl_now_ms` / `tb_sl_read_stdin` / `tb_sl_write_stdout` |
| `src/statusline_bridge.blood` | namespace `tidebar.bridge_sl`，`extern service Native`（3 个函数） |
| `src/statusline.blood` | namespace `tidebar.statusline`：纯解析/校验/缓存路径/状态行模型 + **23 条单测** |
| `tools/verify-statusline.py` | 编译独立探针（内嵌 mini main）实测延迟、EOF 不挂、分块聚合、字节/哈希一致、PE 导入零 VC 运行时 |

验证结果（最终代码）：

- `blood check` → **ok**
- `blood test -k statusline` → **23/23**
- `python tools/verify-statusline.py` → **PASS 22/22**（日志 `docs/verify/m2/verify-statusline.log`）：
  - 探针 PE 导入表仅 `KERNEL32.dll`，**零 `VCRUNTIME140*` / `MSVCP140*` / `MSVCR*`**（链接模型 `/NODEFAULTLIB:msvcprt /NODEFAULTLIB:vcruntime /DEFAULTLIB:libvcruntime.lib`，与 Tidebar 相同）
  - 典型 2.2 KB UTF-8 statusline JSON（含中文标签）：进程内 `read_us=22, write_us=14, total_us=36`（≪ 200 ms），stdout 字节数与输入一致、SHA-256 一致；外层 wall 受机器负载影响（50–250 ms），进程内耗时 0.04 ms
  - 48 KB 分两块间隔 5 ms 写入：聚合读全，SHA-256 一致（`total_us≈35 ms`）
  - 200 KB 负载：逐字节一致，`total_us≈15 ms`
  - 关闭的空 stdin 管道：`read_us=17`，进程 wall ≈ 99 ms，exit 0，0 字节输出；`stdin=DEVNULL`：`read_us=1`，wall ≈ 51 ms
  - 打开但静默的管道：在 `timeout_ms=120` 时返回（`read_us≈117 ms`），exit 0，0 字节（绝不无限等待）
- 契约 §3 补丁已在仓库外临时副本 `D:/18225/Temp/s4c-dry` 应用：`blood check` ok；`blood build` 成功；见 §5 端到端实测。

---

## 1. 设计

```
Claude Code ──(stdin：statusline JSON)──▶ tidebar.exe --statusline
                                             │ main() 最顶部（provide 仅能力作用域，不调 Win.init）
                                             │ 1) bridge_sl.read_stdin(buf, 120)   ≤120ms 有界/EOF 即返/交互 TTY 不等
                                             │ 2) statusline.cache_json(raw)       校验：JSON 对象且 parse_claude_statusline 成功
                                             │ 3) Win.write_atomic → %APPDATA%\Tidebar\statusline-usage.json（原始字节，NUL 尾去除）
                                             │ 4) statusline.stdout_line → stdout：`Claude · 5h:23% 周:41%`（无效输入不输出）
                                             └─ return 0   （不创建窗口、不注册钩子、不取单实例互斥、不初始化 COM/DComp）
```

- **缓存文件**：`%APPDATA%\Tidebar\statusline-usage.json` —— 正是 `tidebar.ai_usage.path_candidates(PROVIDER_CLAUDE, …)` 已列出的候选路径（`ai_usage.blood:855`），`ai_usage.load_local(0, now)` 会优先读取并用 `parse_claude_statusline` 解析。写入内容 = **stdin 原始字节**（仅去掉尾部 NUL 填充），所以「写入字节数 / SHA-256」与输入完全一致，AI 用量面板下次读取即得到最新数据。
- **stdout**：`Claude · 5h:NN% 周:NN%` 紧凑状态行（适合直接作为 Claude Code `statusLine` 的显示文本）；输入无效/空时输出空字符串（不破坏状态栏）。原始字节透传由 `tb_sl_read_stdin`/`tb_sl_write_stdout` 本身保证（探针逐字节/哈希验证），如 integrator 想改成「透传原 JSON」只需把 `stdout_line` 换成 `cache_json` 结果即可。
- **无副作用**：不调用 `tb_init`、不碰 `%APPDATA%\Tidebar\settings.json`、只在 payload 校验通过时才原子写 `statusline-usage.json`（非法/垃圾输入绝不覆盖好缓存）。

---

## 2. 模块 API

### 2.1 `win/statusline_host.cpp`（纯 kernel32，无 CRT/STL）

```c
int64_t tb_sl_now_ms(void);                                            // GetTickCount64()
int32_t tb_sl_read_stdin(uint8_t* out, size_t cap, int32_t timeout_ms);
int32_t tb_sl_write_stdout(const uint8_t* data, size_t len);
```

`tb_sl_read_stdin` 行为：
- 无 stdin 句柄 / `GetFileType == FILE_TYPE_UNKNOWN` → 立即返回 0；
- `FILE_TYPE_CHAR`（交互控制台 TTY、NUL 设备）→ **不等待用户打字**，立即返回 0；
- `FILE_TYPE_DISK`（重定向文件 stdin）→ 读到 EOF（文件读不阻塞）；
- `FILE_TYPE_PIPE` → 每 5 ms `PeekNamedPipe` 轮询，总等待上限 `timeout_ms`（夹取 ≤2000 ms）；一旦有字节到达就排空当前可用字节并 `continue`；管道被写端关闭时立即返回；写端仍打开时最多再等 15 ms「静默聚合」以拼齐分块写入的大 JSON；`cap` 夹取 ≤1 MiB；字节原样拷贝（UTF-8，不转码）；超时/EOF 均返回 0。

`tb_sl_write_stdout`：`WriteFile(GetStdHandle(STD_OUTPUT_HANDLE), …)` 循环处理短写，二进制原样（无换行/编码转换），返回写入字节数或 -1。

### 2.2 `tidebar.bridge_sl.Native`

```blood
fn now_ms() -> i64 = "tb_sl_now_ms";
fn read_stdin(mut out: [u8], timeout_ms: i32) -> i32 = "tb_sl_read_stdin";
fn write_stdout(ptr_addr: u64, byte_len: u64) -> i32 = "tb_sl_write_stdout";
```

### 2.3 `tidebar.statusline`（纯函数，无 FFI）

```blood
pub fn valid_cache_bytes(raw: str) -> bool   // 去掉尾部 NUL 后：非空、trim 后以 '{' 开头、无内嵌 NUL、parse_claude_statusline 成功
pub fn cache_json(raw: str) -> str           // 校验通过 → 去尾部 NUL 的原始字节（与输入逐字节一致）；否则 ""
pub fn extract_summary(src: str, now_sec: i64) -> str   // "5h:42% 周:18%"；不可解析 → ""
pub fn stdout_line(src: str, now_sec: i64) -> str       // "Claude · 5h:42% 周:18%"；不可解析 → ""
pub fn cache_dir_for(appdata: str) -> str    // "<appdata>\\Tidebar"；空 → ""
pub fn cache_path_for(appdata: str) -> str   // "<appdata>\\Tidebar\\statusline-usage.json"；空 → ""
```

`cache_path_for(APPDATA)` 与 `tidebar.ai_usage.path_candidates(PROVIDER_CLAUDE, …)` 的输出逐字符一致（有单测锁定）。`extract_summary` 复用 `ai_usage.parse_claude_statusline`（支持 `rate_limits.five_hour/seven_day` 的 `used_percentage` / `utilization` 比值 / ISO 重置时间 / 扁平前缀键等全部现有 schema）。

---

## 3. Integrator 接线（2 处，已在 `D:/18225/Temp/s4c-dry` 预演 `blood check` ok + `blood build` 通过）

### 3.1 `package.blood`：只加一个 c_source（**无需新 libs**）

```diff
-                "win/notify_host.cpp"]
+                "win/notify_host.cpp", "win/statusline_host.cpp"]
```

（`win/statusline_host.cpp` 只用 kernel32：`GetTickCount64/GetStdHandle/GetFileType/PeekNamedPipe/ReadFile/WriteFile/Sleep`，无 `uiautomationcore` 之类新库；探针实测 PE 导入仅 `KERNEL32.dll`。）

### 3.2 `src/main.blood`：`main()` 最顶部插入快路径（在任何 GUI 初始化之前）

`provide { … }` 只是能力作用域标记，**不调用任何 Win32**（窗口/钩子/单实例互斥/COM 都在 `run_app()` 内的 `Win.init` 才创建）。把下面两段贴入 `main.blood`：

**(a) `pub fn main()` 开头**（原 `provide { tidebar.bridge.Win } {` 链之前）：

```blood
pub fn main() -> u8 {
    // M7 / F-01: `tidebar.exe --statusline` fast path for Claude Code's statusLine. This runs
    // before any GUI state exists (no tb_init, no window, no single-instance mutex) and
    // returns within the 200 ms budget. `provide` is only a capability scope, not GUI setup.
    provide { tidebar.bridge.Win } {
        provide { std.sys.Host } {
            provide { std.mem.Arena } {
                provide { tidebar.bridge_sl.Native } {
                    if arg_has(std.os.args(), "--statusline") {
                        return statusline_fast()
                    }
                }
            }
        }
    }
    provide { tidebar.bridge.Win } {
        ... 原有 provide 栈直到 return run_app() 不动 ...
```

**(b) 新增私有函数**（放在 `priv fn arg_has(...)` 之前即可）：

```blood
// M7 / F-01: `--statusline` fast path body (no GUI).
priv fn statusline_fast() -> u8 needs { tidebar.bridge.Win, std.mem.Arena, tidebar.bridge_sl.Native, std.sys.Env, std.sys.Fs } {
    // 1) Read stdin (bounded 120 ms; EOF / TTY / missing stdin returns 0 immediately).
    let buf = std.bytes.Bytes.zeroed(65536)
    let n = tidebar.bridge_sl.Native.read_stdin(mut buf, 120)
    let raw = if n > 0 { std.text.from_utf8_lossy(buf.view_range(0, n.to_u64())) } else { "" }
    // 2) Validate + clean (trailing NULs stripped); invalid input never overwrites a good cache.
    let clean = tidebar.statusline.cache_json(raw)
    if std.text.len(clean) > 0 {
        let appdata = match std.sys.Env.var("APPDATA") {
            .Some(v) => v,
            .None => "",
        }
        let path = tidebar.statusline.cache_path_for(appdata)
        if std.text.len(path) > 0 {
            let _ = std.sys.Fs.make_dir_all(tidebar.statusline.cache_dir_for(appdata)) ?? ()
            let cp = std.ffi.CStr.from_str(path) catch { std.Malformed {} => c"" }
            let ct = std.ffi.CStr.from_str(clean) catch { std.Malformed {} => c"" }
            let _ = tidebar.bridge.Win.write_atomic(cp.as_ptr(), cp.len(), ct.as_ptr(), ct.len())
        }
        // 3) Compact status line for the Claude Code status bar ("" for invalid payloads).
        let line = tidebar.statusline.stdout_line(clean, tidebar.bridge.Win.unix_now())
        if std.text.len(line) > 0 {
            let lc = std.ffi.CStr.from_str(line) catch { std.Malformed {} => c"" }
            let _ = tidebar.bridge_sl.Native.write_stdout(lc.as_ptr(), lc.len())
        }
    }
    0
}
```

要点：
- 只用了 `Win.write_atomic` / `Win.unix_now` 两个**与 `tb_init` 无关**的纯 Win32 桥函数（`tb_write_atomic` 自包含 `CreateFileW/WriteFile/FlushFileBuffers/MoveFileExW`，`tb_unix_now` 是 `time(nullptr)`；都不读 `g_inited/g_hwnd`）。不需要新增 `provide` 服务之外的东西；快路径 `provide` 栈里**没有** `bridge_media/launcher/keys/...` 等其它 bridge，也不会进入 `run_app()`。
- `source` 的 UTF-8 解码用 `std.text.from_utf8_lossy`：合法 UTF-8 JSON 原样还原，写盘字节与 stdin 逐字节一致（中文标签实测哈希相等）；若 stdin 含非法 UTF-8 字节会被替换为 U+FFFD（JSON 本身不允许，实际不会发生）。
- 读缓冲 64 KiB（Claude Code statusline JSON 通常 1–6 KiB；C++ 侧硬上限 1 MiB）。超过 64 KiB 的异常载荷只取前 64 KiB（大概率解析失败 → 不覆盖缓存，安全退化）。
- `--statusline` 永远 `return 0`；无 stdout 句柄（例如 GUI 子系统下被无管道启动）时 `write_stdout` 返回 -1，不影响退出。
- 不抢单实例互斥：即使 Tidebar 正在运行，`tidebar.exe --statusline` 也会在 `tb_init`（`CreateMutexW` 所在）之前返回，两个实例并发 `--statusline` 均正常输出。

---

## 4. 行为规格（写入验收）

| 输入 | 缓存 `%APPDATA%\Tidebar\statusline-usage.json` | stdout | 退出码 | 耗时 |
|---|---|---|---|---|
| 合法 statusline JSON（管道写入后关闭） | 原子写入：原始字节（去尾 NUL），SHA-256 == stdin | `Claude · 5h:23% 周:41%` | 0 | 进程内 ~0.04 ms（实测） |
| 合法 JSON，管道保持打开 >15 ms 后再关 | 同上（15 ms 静默聚合后收齐） | 同上 | 0 | ~15–35 ms |
| 非法/无关 JSON（`not json`、`{}`、无用量字段） | **不写**（已有好缓存保持不变） | 空 | 0 | ~0.02 ms |
| 空 stdin（立即关管道） | 不写 | 空 | 0 | 进程内 ~0.02 ms（wall ~50–100 ms 为进程启动） |
| `stdin=DEVNULL` / 无 TTY（双击/控制台） | 不写 | 空 | 0 | 进程内 ~0.001 ms |
| 管道打开但永不写数据 | 不写 | 空 | 0 | 约 120 ms 后返回（不会挂） |

---

## 5. 端到端实测（`D:/18225/Temp/s4c-dry` 临时副本：`blood build` 成功 → 真实 exe 运行 `--statusline`）

临时副本：拷贝工作树 `src/ win/ package.blood` → 应用 §3 两处补丁（`package.blood` 加 `win/statusline_host.cpp`；`main.blood` 加 `main()` 顶部快路径 + `statusline_fast()`）→ `blood build -o D:/18225/Temp/s4c-dry/tidebar_sl.exe` → **`ok: built tidebar.main.main -> D:/18225/Temp/s4c-dry/tidebar_sl.exe`（1,344,000 字节）**。产物 PE 导入表：零 `VCRUNTIME140*` / `MSVCP140*` / `MSVCR*`（仅系统 DLL + `api-ms-win-crt-*`，M0 零 VC 运行时门禁保持绿色）。

用 Python `subprocess` 以 `APPDATA=<临时目录>` 隔离运行该 exe（从不启动窗口；机器当时有其它 worker 的 4–6 个 `blood.exe` 负载）：

| 用例 | 结果 |
|---|---|
| 合法 2.2 KB JSON（中文标签，管道写入后关 stdin），12 次热运行 | exit 0；stdout = `Claude · 5h:23% 周:41%`；`%APPDATA%\Tidebar\statusline-usage.json` 2268 字节，**SHA-256 == stdin（9f71300c8d119554…）**；wall **min 123.8 ms / median 146.9 ms**（< 200 ms）；`FindWindow("TidebarGlassWnd") == 0`（未创建主窗口） |
| 同上首次冷启动 3 次（含新建 1.3 MB exe 的页入/查毒） | 308.6 / 252.0 / 197.9 ms（最慢一次受机器负载影响 > 200 ms，其余 < 200 ms） |
| 预热后 `--statusline` + `stdin=DEVNULL`（进程启动开销下界） | wall 93.7–129.3 ms，exit 0，stdout 空，cache 不变 |
| 非法输入 `not json at all` / `{"unrelated": true}` | exit 0，stdout 空，已有合法 cache **未被覆盖** |
| 立即关闭的空 stdin 管道 | exit 0，stdout 空，wall ≈ 97.5 ms（进程内 read ≈ 0.02 ms） |
| 两个并发 `--statusline`（不同 payload 11%/22% 与 33%/44%） | 两者均 exit 0 且各自 stdout 正确（不受单实例互斥影响）；最终 cache 为其中一个完整 payload（原子写，无撕裂） |
| 48 KB 负载 | exit 0，stdout 正确，cache 48029 字节 SHA-256 与输入一致，wall ≈ 245 ms（进程内聚合读 ~35 ms） |

由探针（`tools/verify-statusline.py`）测得 `tb_sl_read_stdin + tb_sl_write_stdout` 进程内耗时仅 **0.036 ms**（2264 B），因此 `--statusline` 的 wall 时间主要是 GUI-subsystem 进程启动/退出与原子写盘的 `FlushFileBuffers`（约 40 ms）；解压后（本机常态）稳定 < 200 ms。若要在负载极重的机器上进一步压缩，可在后续把 `tb_write_atomic` 的刷盘改为可选的 `FlushFileBuffers` 省略（本任务不改共享文件，未做）。

---

## 6. 说明 / 边界

1. **Claude Code `settings.json` 的 statusLine 写入/备份/恢复**是 F-01 的设置中心交互部分（另一模块负责），本契约只提供它要调用的 `tidebar.exe --statusline` 子命令实现。Claude Code 侧配置形如：
   `"statusLine": {"type": "command", "command": "C:\\path\\to\\tidebar.exe --statusline"}`。
2. **stdout 编码**：`Claude · 5h:NN% 周:NN%` 以 UTF-8 原样写出（不经 CRT 转码）；Claude Code 按 UTF-8 读取即可显示中文「周」。
3. **不修改用户系统状态**：无注册表、无网络、无快捷键/剪贴板；只读 stdin + 写 `%APPDATA%\Tidebar\statusline-usage.json`（目录不存在时 `make_dir_all` 创建）。
4. **`static CRT`**：`win/statusline_host.cpp` 无 CRT/STL 依赖，探针在 `/NODEFAULTLIB:msvcprt /NODEFAULTLIB:vcruntime /DEFAULTLIB:libvcruntime.lib` 下链接通过且 PE 导入仅 `KERNEL32.dll`。
5. **并发**：`--statusline` 可被多个 Claude Code 窗口/进程同时调用；缓存写入是 `tb_write_atomic`（`.tmp` + 原子 `MoveFileExW` 替换），不会出现半写文件。

---

## 7. 验证命令

```sh
blood check
blood test -k statusline            # 23/23
python tools/verify-statusline.py   # PASS 22/22，日志 docs/verify/m2/verify-statusline.log
```
