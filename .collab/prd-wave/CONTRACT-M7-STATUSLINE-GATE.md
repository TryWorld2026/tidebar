# CONTRACT-M7-STATUSLINE-GATE — PRD M7 `--statusline` 黑盒门禁脚本

S4d 交付（仅新建 2 个文件；未改任何现有文件；基线 `main` @ `14472c2`，S4c 已合入 main）：

| 文件 | 说明 |
|---|---|
| `tools/verify-m7-statusline-gate.py` | 可重复执行的 M7 `--statusline` 黑盒门禁（`--exe` 任意路径 / `--selftest` 纯 Python 自测 / `--report` JSON 报告；默认 `dist/tidebar.exe`） |
| `docs/verify/m7-statusline-report.json` | 本次在 dry-built exe 上实测 PASS 的 JSON 报告（21 checks 明细 + 延迟/EOF/并发/PE 统计） |

## 验证结果（真实机器，dry-built exe `D:/18225/Temp/s4c-dry/tidebar_sl.exe` = S4c 契约补丁后的 `blood build` 产物，1,344,000 字节）

命令：

```sh
python tools/verify-m7-statusline-gate.py --selftest          # 24 passed, 0 failed（不运行 exe）
python tools/verify-m7-statusline-gate.py --exe D:/18225/Temp/s4c-dry/tidebar_sl.exe
```

实测输出（2026-12-29 04:05，Windows 11 10.0.26300）：

```
PASS target exe exists
PASS PE import table has zero VCRUNTIME140*/MSVCP140*/MSVCR* DLLs :: 63 system DLLs
[typical] 5 runs, 2264 bytes, sha256=58dbf5e71732d7b7
  run 1: rc=0 wall=97.7ms out=Claude · 5h:23% 周:41% cache_bytes=2264
  run 2: rc=0 wall=66.0ms out=Claude · 5h:23% 周:41% cache_bytes=2264
  run 3: rc=0 wall=49.8ms out=Claude · 5h:23% 周:41% cache_bytes=2264
  run 4: rc=0 wall=59.6ms out=Claude · 5h:23% 周:41% cache_bytes=2264
  run 5: rc=0 wall=76.8ms out=Claude · 5h:23% 周:41% cache_bytes=2264
PASS typical payload: all 5 runs exit 0 (no timeout)
PASS typical payload: stdout is the compact status line on every run
PASS typical payload: cache bytes == stdin bytes (length + SHA-256) on every run
PASS latency gate: max wall < 500 ms AND median wall < 200 ms :: min=49.8 median=66.0 max=97.7 ms
PASS m7_median_under_200ms :: median=66.0 ms
[large] 48018 bytes: rc=0 wall=67.0ms cache_bytes=48018
PASS large payload (~48 KB): exit 0 and stdout status line
PASS large payload (~48 KB): byte/SHA-256 identical cache
PASS large payload (~48 KB): wall < 500 ms
[oversize] 79904 bytes: rc=0 wall=61.3ms cache_sha_unchanged=True
PASS oversize payload (>64 KiB): exits 0 within 500 ms without crashing
PASS oversize payload: existing good cache left untouched
[badjson] good sha=58dbf5e71732d7b7 preserved across junk inputs
PASS bad/unrelated JSON: exit 0, empty stdout, good cache SHA-256 unchanged
[eof] empty input (stdin closed): rc=0 wall=53.0ms
PASS empty stdin (closed pipe): exits within 1 s (no hang), rc recorded
[eof] stdin=DEVNULL: rc=0 wall=76.6ms
PASS stdin=DEVNULL (no TTY): exits within 1 s, no hang, no output
PASS EOF runs exit code is 0
[concurrent/separate] rc=(0,0) wall=50.0ms caches=(58dbf5e7,58dbf5e7)
PASS concurrent (separate APPDATA): both exit 0, own stdout, valid cache
[concurrent/shared] rc=(0,0) final_cache=2264 atomic=True
PASS concurrent (shared APPDATA): both exit 0, own stdout, atomic complete cache
PASS no Tidebar main window created (FindWindowW stays absent) :: before=0 after=0
PASS real user %APPDATA%\Tidebar\statusline-usage.json untouched (isolation) :: exists=False
PASS temp isolated cache file was actually created at <tmp>\Tidebar\statusline-usage.json
REPORT C:\Users\18225\orca\workspaces\Tidebar\s4-pill-ui\docs\verify\m7-statusline-report.json
SUMMARY 21 passed, 0 failed
```

关键数字：**typical 5 次 min 49.8 / median 66.0 / max 97.7 ms**（门禁线 `max < 500 && median < 200`，全部 < 100 ms）；48 KB 大负载 67.0 ms 且 cache 与输入逐字节/SHA-256 一致；EOF（空输入 53.0 ms、DEVNULL 76.6 ms）均 exit 0；并发（独立/共享 APPDATA）各 50 ms 内 exit 0；PE 导入 63 个系统 DLL，零 `VCRUNTIME140*/MSVCP140*/MSVCR*`；运行前后 `FindWindowW("TidebarGlassWnd","Tidebar") == 0`；真实用户缓存未被触碰。报告见 `docs/verify/m7-statusline-report.json`（`result: PASS, passed: 21, failed: 0`）。

`--selftest`：24/24 PASS（sha256 / 缓存字节规则 / 延迟判定规则 5 组边界 / payload 生成器 5h+周 schema、中文标签、64 KiB 缓冲边界 / 临时 env 隔离且不改 `os.environ` / 合成 PE 导入解析 + 禁用 DLL 识别 / 默认路径）。
`--exe` 缺省且 `dist/tidebar.exe` 不存在时：`FAIL target exe exists`，`SUMMARY 0 passed, 1 failed`，退出码 **1**（实测）。

---

## 1. 给 integrator 的验收流程（PRD M7 门禁）

1. 合入 S4c 的两处补丁（见 `CONTRACT-STATUSLINE.md` §3）：
   - `package.blood` `c_sources` 追加 `"win/statusline_host.cpp"`；
   - `src/main.blood` `main()` 顶部加 `--statusline` 快路径 + `statusline_fast()`。
2. 构建主程序：`blood build -o dist/tidebar.exe`（任选正常发布构建）。
3. 运行门禁（默认自动找仓库根 `dist/tidebar.exe`，**不启动 GUI 窗口、不碰真实 `%APPDATA%`**）：

   ```sh
   python tools/verify-m7-statusline-gate.py
   # 或显式指定 exe / 报告路径：
   python tools/verify-m7-statusline-gate.py --exe dist/tidebar.exe --report docs/verify/m7-statusline-report.json
   ```

4. 期望末行：`SUMMARY 21 passed, 0 failed`，退出码 0；`docs/verify/m7-statusline-report.json` 中 `"result": "PASS"`、`"latency": {"min_ms":…,"median_ms":<200,"max_ms":<500,"gate_ok":true}`。
5. 纯逻辑自检（不需要 exe，可进 CI 快速门禁）：`python tools/verify-m7-statusline-gate.py --selftest` → `SUMMARY 24 passed, 0 failed`。

> 注意：门禁会对 `exe --statusline` 起多个短命子进程（每次 < 100 ms、无窗口、无互斥），可在 CI / 集成脚本中与其它门禁并行执行；但 `--exe` 必须指向已构建的真实 `tidebar.exe`（或 dry-built 同源 exe）。

## 2. 门禁断言清单（21 项）

| 类别 | 断言 |
|---|---|
| 目标与构建 | exe 存在；PE 导入零 `VCRUNTIME140*` / `MSVCP140*` / `MSVCR*`（M0 零 VC 运行时门禁） |
| 典型负载 ×5 | 每次 exit 0；stdout == `Claude · 5h:23% 周:41%`；缓存 `%APPDATA%\Tidebar\statusline-usage.json` 字节数 == 输入且 SHA-256 一致（2264 字节）；延迟门禁 `max < 500 ms` 且 `median < 200 ms`；独立项 `m7_median_under_200ms` |
| 大负载 | ~48 KB（48018 字节）JSON：exit 0、stdout 正确、缓存字节/SHA-256 一致、wall < 500 ms |
| 超限负载 | > 64 KiB（79904 字节，用量键放在截断点之后）：exit 0、< 500 ms、不崩溃、已有好缓存不被覆盖（安全降级） |
| 坏 JSON | `not a json at all` / `{"unrelated": true}` / `[1, 2, 3]`：exit 0、stdout 空、好缓存 SHA-256 不变 |
| EOF | `input=b""`（立即关闭）→ < 1 s、rc 记录（实测 0）、stdout 空；`stdin=DEVNULL` → < 1 s、rc 0、stdout 空；两者 rc 均为 0 |
| 并发 | 2 个 `Popen` 独立 APPDATA → 均 exit 0、各自 stdout、各自缓存有效；2 个共享 APPDATA（不同 payload）→ 均 exit 0、各自 stdout、最终缓存为其中一个完整 payload（原子写无撕裂） |
| 隔离 / 无副作用 | 运行前后 `FindWindowW("TidebarGlassWnd","Tidebar")` 保持 0（若运行前已存在 Tidebar 窗口则跳过并标注）；真实 `%APPDATA%\Tidebar\statusline-usage.json` 前后快照完全一致（不存在→仍不存在）；临时目录确实生成了缓存文件 |

## 3. 设计说明

- **隔离**：`make_temp_env()` 复制 `os.environ` 并把 `APPDATA` 与 `LOCALAPPDATA` 指向 `tempfile.mkdtemp()` 下的子目录；`--statusline` 写缓存只读 `%APPDATA%`，因此真实用户目录永不被触碰。脚本结束 `shutil.rmtree` 清理临时目录，并用前后快照断言真实缓存未变。
- **缓存规则对齐 S4c**：`expected_cache_bytes(raw) = 去掉尾部 NUL 的原始 stdin 字节`（`win/statusline_host.cpp` 读原始字节 + `src/statusline.blood` `cache_json` 仅去尾 NUL）。典型 payload 无 NUL，缓存与输入逐字节相等；带尾随 `\n` 的 payload 也原样保留（selftest 覆盖该规则）。
- **为何大负载取 48 KB 而非 200 KB**：S4c `main.blood` 快路径用 64 KiB 读取缓冲（`std.bytes.Bytes.zeroed(65536)`），48 KB 是整条 Blood 路径的实测支持上限；C++ host 层 `tb_sl_read_stdin` 上限 1 MiB（`tools/verify-statusline.py` 探针已在 200 KB 上验证逐字节/哈希一致）。超过 64 KiB 的输入会被截断为无效 JSON → 不覆盖缓存（本门禁的 oversize 用例专门验证该安全降级）。
- **延迟判定**：PRD M7「500ms 超时预算内返回（实测 < 200ms）」→ 门禁通过线 `max_wall_ms < 500 and median_wall_ms < 200`；`m7_median_under_200ms` 作为独立报告项。机器负载高时个别 run 可能 > 200 ms，但 max 必须 < 500 ms 且 median < 200 ms；本次实测最慢 97.7 ms。
- **PE 解析**：脚本内嵌 CSV/PE32+ 导入表解析（`pe_imports_bytes`），`--selftest` 用合成最小 PE 验证解析器能读出 `KERNEL32.dll` 并识别 `VCRUNTIME140.dll` / `MSVCP140.dll` 为禁用项。
- **报告**：默认写 `docs/verify/m7-statusline-report.json`（可用 `--report <path>` 改；传空串 `--report ""` 不写文件），stdout 同时打印全部 PASS/FAIL 行与 `SUMMARY x passed, y failed`；退出码 0 仅当全部通过。

## 4. 相关文档

- S4c 实现与接线补丁：`CONTRACT-STATUSLINE.md`（`win/statusline_host.cpp`、`src/statusline_bridge.blood`、`src/statusline.blood`、`tools/verify-statusline.py`）
- 状态：`status/s4d-statusline-gate.md`
