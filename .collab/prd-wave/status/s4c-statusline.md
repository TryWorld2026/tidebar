# S4c — PRD M7 门禁：`--statusline` 快路径（F-01 ③）+ 零 VC 导入原生辅助 TU

状态：**已完成，待 integrator 按契约接线**（已 merge main 对齐 a0d7609；未改任何现有文件）

- 新增文件（工作树）：
  - `win/statusline_host.cpp` — 纯 kernel32 C++20 TU（零 CRT/STL，不 include native.h）：`tb_sl_now_ms` / `tb_sl_read_stdin`（PeekNamedPipe 5ms 轮询 + 15ms 聚合宽限 + 120ms 超时上限、CLOSED 立即返回、FILE_TYPE_DISK 读至 EOF、FILE_TYPE_CHAR TTY/无句柄立即 0）/ `tb_sl_write_stdout`（WriteFile 短写循环，二进制原样）
  - `src/statusline_bridge.blood` — namespace `tidebar.bridge_sl`，extern service Native（now_ms/read_stdin/write_stdout）
  - `src/statusline.blood` — namespace `tidebar.statusline`：`valid_cache_bytes` / `cache_json`（去尾 NUL、字节原样）/ `extract_summary`（`5h:42% 周:18%`）/ `stdout_line`（`Claude · 5h:42% 周:18%`）/ `cache_dir_for` / `cache_path_for`（= ai_usage 候选 `%APPDATA%\Tidebar\statusline-usage.json`）；**23 条单测**
  - `tools/verify-statusline.py` — 内嵌 mini main 探针 + 22 项实测（延迟/EOF/分块聚合/哈希一致/PE 导入零 VC 运行时）
- 共享文档：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-STATUSLINE.md`（package.blood 加 1 个 c_source；main.blood `main()` 顶部快路径 + `statusline_fast()` 逐行补丁）

## 验证结果
- `blood check` → ok
- `blood test -k statusline` → **23/23**（按协调者 CPU 静默窗口通知，未发起新全量 blood test/build；仅模块测试）
- `python tools/verify-statusline.py` → **PASS 22/22**（日志 `docs/verify/m2/verify-statusline.log`）：探针 PE 导入仅 KERNEL32.dll、零 VCRUNTIME140/MSVCP140；2.2KB UTF-8 负载进程内 read+write **36 µs**、stdout 与 stdin 逐字节及 SHA-256 一致；48KB 分块 5ms 间隔聚合后 SHA-256 一致；关闭空管道 read 17µs / wall 98.9ms exit 0；DEVNULL read 1µs / wall 51.4ms；静默开管道 116.7ms 超时返回 0 字节；200KB 负载 14.8ms 逐字节一致
- **端到端**（`D:/18225/Temp/s4c-dry` 临时副本，按契约补丁后 `blood build` 成功 1.34 MB exe；PE 导入零 VCRUNTIME140/MSVCP140）：真实 exe 运行 `--statusline`（Python 子进程，APPDATA 指向临时目录）
  - 合法 2.2KB JSON（中文）：exit 0，stdout `Claude · 5h:23% 周:41%`，cache 2268 字节 SHA-256 == 输入；热运行 wall **min 123.8 ms / median 146.9 ms（< 200 ms）**；未创建 Tidebar 主窗口（FindWindow == 0）
  - 非法输入/无关 JSON：exit 0、stdout 空、已有合法 cache 不被覆盖
  - 空 stdin / DEVNULL：立即 exit 0；两并发 `--statusline` 均成功（不触碰单实例互斥）；48KB 负载 SHA-256 一致

## 备注
- PRD 的「写入字节数/哈希一致」：cache 文件写入 = stdin 原始字节（仅去尾 NUL），实测 SHA-256 相等；stdout 输出紧凑状态行（无效输入为空）。探针另验证读写原语逐字节透传一致。
- stdout 采用紧凑状态行（`Claude · 5h:NN% 周:NN%`）以便直接作 Claude Code statusLine 展示文本；若要透传原 JSON 只需把 `stdout_line` 换 `cache_json`。
- 写盘用 `Win.write_atomic`（自包含 Win32，不依赖 tb_init）；目录不存在时 `std::sys.Fs.make_dir_all` 创建。
- `settings.json` 的 statusLine 写入/备份/恢复属 F-01 设置中心部分（其他模块），不在本任务范围。
- 未 push/merge、未启动 Tidebar 主窗口（只运行临时副本 exe 的 `--statusline` 子命令）。
