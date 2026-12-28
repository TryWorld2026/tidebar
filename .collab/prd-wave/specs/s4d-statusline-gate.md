你是 Tidebar PRD 冲刺的续作 worker（沿用你当前工作树 `C:/Users/18225/orca/workspaces/Tidebar/s4-pill-ui`，先 `git status` 确认干净后 `git merge main` 对齐最新 main——干净合并到你的 S4c 模块已合入 main）。
**Integration Pass 1 integrator 正在跑 Tidebar GUI 门禁与 CPU 静默窗口**：你**禁止运行主 GUI 模式 `tidebar.exe`（不带 `--statusline` 参数）、禁止 GUI verify、禁止 `taskkill`、禁止全量 `blood test`/`blood build` 在主仓库或占用大量 CPU**；但你可以**运行不带窗口的快路径 `--statusline` 进程**（无窗口、0.15s 结束、CPU 占用极低，与 GUI 互不影响）！
只新建一个文件；绝不 push/merge main。共享契约/status 写主工作树绝对路径 `E:/CodingXM/Tidebar/.collab/prd-wave/...`。

# 任务 S4d：编写正式的 M7 `--statusline` 黑盒门禁脚本 `tools/verify-m7-statusline-gate.py` 并在 dry exe 上跑出真实 PASS 证据
状态文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/status/s4d-statusline-gate.md`
契约文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-M7-STATUSLINE-GATE.md`

## 你的文件（只新建这一个 Python 文件）
- `tools/verify-m7-statusline-gate.py`

## 目标（对应 PRD M7 门禁原文）
PRD M7：「`--statusline` 500ms 超时预算内返回（实测 < 200ms）且写入字节数/哈希一致；无 TTY stdin EOF 不挂死」。你的脚本是一个可重复执行的 Python 黑盒门禁，验证主程序 `tidebar.exe --statusline` 的真实行为。

## 要求
1. CLI：`--exe <path>`（默认 `dist/tidebar.exe` 在脚本所在仓库根目录下，支持传任意临时 dry-built exe 路径！）；`--selftest`（纯 Python 参数/辅助函数测试，**不运行任何 exe**，返回 0）；默认运行模式若目标 `--exe` 不存在则 FAIL 退出 1。
2. **完全隔离不污染用户数据**：为子进程构造临时环境变量（`env = dict(os.environ)` 把 `APPDATA` 和 `LOCALAPPDATA` 都指向临时目录 `tempfile.mkdtemp()` 下的子目录 —— 因为你的 `--statusline` 缓存写到 `%APPDATA%\Tidebar\statusline-usage.json`，把 `APPDATA` 重定向到临时目录后**绝不会碰用户真实的 `%APPDATA%\Tidebar`**！验证这一点：测试结束删除临时目录，并检查真实用户目录下 `statusline-usage.json` 未被本次脚本修改）。同时 `--statusline` 不应启动窗口也不应碰单实例互斥：测试断言运行前后 `FindWindowW("TidebarGlassWnd", "Tidebar")` 若原本为 0 运行后仍为 0（且临时目录里出现了 `statusline-usage.json`）。
3. 测试场景（全部用 `subprocess.run([exe, "--statusline"], input=..., capture_output=True, timeout=..., env=temp_env)`，用 `time.perf_counter()` 测 wall ms）：
   - 跑 N=5 次合法典型 Claude statusline JSON（含 `rate_limits`/5h/weekly 字段——读你自己的 `src/ai_usage.blood` 的 `parse_claude_statusline` 与 `src/statusline.blood` 测试里的真实 JSON 样例构造！）：
     * 每次进程 wall 耗时 < **500ms**（PRD 硬超时预算）——把 5 次的 min/median/max 都记录并打印；硬门禁通过条件：`max_wall_ms < 500` **且** `median_wall_ms < 300`（把 `median < 200` 作为独立可选严格项打印报告：`m7_median_under_200ms: bool`，门禁通过线按 PRD「500ms 超时预算内返回（实测 <200ms）」——**保守设门禁通过线为 `max_wall_ms < 500 and median_wall_ms < 200`**（你刚实测 dry exe median 146.9ms 能过这条！），若个别运行因机器抖动 max>200 允许，median 要 <200ms 才 PASS）；
     * **缓存字节与 SHA-256 一致性**：每次运行后读临时 `%APPDATA%\Tidebar\statusline-usage.json`，断言它的字节数与 `hashlib.sha256` 与输入原始字节 **完全一致**（按你 S4c 的实现 `cache 2268 字节 SHA-256 与输入一致` 写断言！若你的 S4c 对尾部空白有 trim 处理就按 S4c 的精确缓存写入规则对齐并写明）；
     * `exit_code == 0`、stdout 非空包含状态行、且没有窗口被创建；
     * 大 payload（例如 ~200KB JSON 在填充字段里补 padding 到 200KB）也在 500ms 内且哈希一致（若 200KB 超你 stdin 聚合读取上限，按你 `tb_sl_read_stdin` 实际上限选 50KB 测试，写清选择的 payload 大小）；
     * **坏 JSON 不覆盖好缓存**：先跑一次好 JSON 记录缓存哈希 → 再运行一次 `input=b"not a json at all"` → 断言好缓存文件 SHA-256 **未变**（仍是上次好数据）；
     * **EOF 不挂死**：`input=b""`（空输入立即关闭）→ 在 timeout=1.0s 内退出，exit code 合理（记录实际码）；`stdin=subprocess.DEVNULL` → 1s 内退出；
     * **并发运行**：同时起 2 个 `Popen`（不同临时 APPDATA 或同 APPDATA 你 S4c 已验证过原子写并发安全 —— 用各自独立 APPDATA 更稳且再测一组同 APPDATA）同时喂相同 JSON → 都在 1s 内 exit 0 且缓存有效；
     * **PE 导入检查**：读目标 exe 导入表断言无 `VCRUNTIME140`/`MSVCP140`。
   - 输出 `SUMMARY x passed, y failed`（全部断言通过返回 0，任一失败返回 1）并写 JSON 报告到临时或指定 `--report <path>`（可指定写到你的契约目录或直接打印 JSON 在 stdout，别写仓库 `docs/` 下你名下以外的固定文件以免冲突——若写报告写到 `docs/verify/m7-statusline-report.json` 允许提交这个 json 作为证据）。
4. **实测**：用 `--exe` 指向你之前 `D:/18225/Temp/s4c-dry/...` 的 dry-built exe（如果还在的话；不在就用最小代价在仓库外临时目录构建一次（上次已构建过缓存应很快，或直接用 `D:/18225/Temp/s4c-dry/repo/dist/tidebar.exe` 检查是否存在））跑一次 `python tools/verify-m7-statusline-gate.py --exe <dry exe>` —— 确认**真实 PASS**（把 PASS 输出贴进报告与契约！）。若 dry exe 被删了不在，不要花几分钟重编——先检查路径是否存在，存在就跑；不存在则在 `--selftest` 纯测之外如实说明「dry exe 已被清理，脚本已按实测 S4c 规则编写，待 integrator 构建主 exe 后运行」。优先检查路径是否还在。
5. 写 `CONTRACT-M7-STATUSLINE-GATE.md`：给 integrator 的使用说明（接完 S4c 的 2 处补丁后跑哪条命令验收 M7 `--statusline` 门禁）与实测结果数字。commit 你的新文件（以及生成的 m7 json 报告若写了），worker_done 简明回报（PASS 数、median/max 延迟实测数字）。目标 20 分钟。
