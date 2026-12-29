# B4f status — 合规证据补跑与 M0 gate-run 登记器（`tools/run_prd_evidence.py`）

状态：**交付完成**（2026-12-29）；纯 Python fake runner 单测 **79/79 PASS**；`--list` 纯只读结果 **7 个待补记录脚本 / 18 行**。
分支：`TryWorld2026/b4f-evidence-fresh`（`git merge main` 快进至 `fb7f8eb`；本任务提交 `966dfa7`）。
契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-EVIDENCE-RUNNER.md`

## 交付文件（仅 2 个新文件；未改现有文件）
- `tools/run_prd_evidence.py` — 串行证据补跑 + M0 gate-run 登记器：
  - `--list`：纯只读复用 `tools/check_prd_gates.py` 解析/判定，列出 PRD-STATUS 测试列 `.py` 但 gate-runs 缺通过 M0 记录的候选（含 ID/原因/日志/可运行状态）。
  - `--only`（显式白名单才真跑）：仅允许仓库内 `tools/verify-*.py` / `tools/tests/*.py`；**硬拒绝 `m0_gate.py`**（防递归）；绝对路径/`..`/越界/缺失脚本均 rc 2 且整批不执行。
  - 安全保护：无 `--only` 拒绝真跑（只能 `--list`/`--dry-run`）；检测到已有 `tidebar.exe` 打印「有别的 Tidebar 进程在跑，为避免互斥冲突退出」并 rc 3（仅 `--kill-existing` 才先 `taskkill /F /IM tidebar.exe` 并二次检测）；串行执行，每脚本前后只清理 `tidebar.exe` 残留；最小化 Orca 主窗（`Chrome_WidgetWin_1`/`Orca`）与 ≥50% 虚拟屏大窗口，`finally` 逆序恢复。
  - 子进程 `timeout` 默认 900s（可 `--timeout-s`）；日志默认写 PRD-STATUS 登记的 `.log`，否则 `docs/verify/m0/<stem>.log`；超时/异常记 `exit_code=1` 不崩溃。
  - **严格复刻 `tools/tests/m0_gate.py` / `_gate_util.record_run` 格式**：`{"runs": {script: {"exit_code": int, "suite": "M0", "timestamp": <UTC ISO>, "log": <rel path>}}}`；每脚本跑完重新读现有 JSON → 保留其它记录/顶层键 → 原子写（`.tmp` + `os.replace`，失败清理 `.tmp`）；既有 gate-runs 损坏则拒绝运行（不静默清空历史）。
  - `--dry-run`：内部 fake runner 打印将写入记录；不写日志/gate-runs、不动进程/窗口。
  - `--out` / `--root` / `--timeout-s` / `--kill-existing`；退出码 0/1/2/3。
- `tools/test_evidence_runner.py` — 纯 Python 单测 **79 项检查全通过**（临时目录 + 复制真实 gate-runs 结构 + fake runner + fake 进程/窗口 hooks，零真实子进程）：
  - 真实 repo `--list` 7 个候选与 ID 映射、只读无副作用；
  - fake 0 退出 → 原生字段/类型/日志/旧 13 条完整保留/无 `.tmp`/`--out` 独立路径；并 **import-load 真实 `tools/check-prd-coverage.py` 以其 `main()`（50-ID 临时 fixture）验证新记录被判 `[PRD-COVERAGE] PASS`**；
  - fake 非 0（3）与 `TimeoutExpired`（7.5s）：如实记录失败、不崩溃、coverage 拒绝；
  - 多脚本串行/部分失败；登记日志（notify/tray → `docs/verify/m2/*.log`）与 fallback `docs/verify/m0/<stem>.log`；
  - 拒绝 `m0_gate.py`（3 形态）与非法白名单；无 `--only` 注入 fake runner 断言调用数 == 0；
  - tidebar 已在跑拒绝 rc 3 精确提示、`--kill-existing` 顺序、kill 后仍残留拒绝；
  - 每脚本前后清理 2 次、`finally` 窗口恢复（含写 gate-runs 失败场景）；
  - 损坏 gate-runs 不覆盖；原子写无 `.tmp` 及 `os.replace` 失败清理；`--dry-run` 带/不带 `--only` 零写入；真实 `docs/verify/gate-runs.json` 结束 sha256 未变。

## 验证记录
- `git merge main`：快进 `14472c2..fb7f8eb`（仅新增 `src/ai_accounts.blood`、`src/ics_local.blood`，无冲突）。
- `python -B -m py_compile tools/run_prd_evidence.py tools/test_evidence_runner.py` → OK
- `python -B tools/test_evidence_runner.py` → **`SUMMARY 79/79 checks passed`**（exit 0）
- `python -B tools/run_prd_evidence.py --list` → exit 0，**7 个待补记录脚本（全部 runnable）**：
  1. `tools/verify-panel-motion.py` — A-01, D-02 — `docs/verify/m0/verify-panel-motion.log`
  2. `tools/verify-startmenu.py` — B-01, B-02, B-03 — `docs/verify/m0/verify-startmenu.log`
  3. `tools/verify-panels.py` — C-02, C-03, C-06, C-08, D-02, E-04, F-01, F-02, F-05 — `docs/verify/m0/verify-panels.log`
  4. `tools/verify-notify.py` — C-04 — `docs/verify/m2/verify-notify.log`（PRD-STATUS 登记；被 gitignore）
  5. `tools/verify-wave2-panels.py` — C-04, C-06, D-03, X-09 — `docs/verify/m0/verify-wave2-panels.log`
  6. `tools/verify-switcher.py` — D-01, X-07 — `docs/verify/m0/verify-switcher.log`
  7. `tools/verify-tray.py` — D-03, X-09 — `docs/verify/m2/verify-tray.log`（PRD-STATUS 登记；被 gitignore）
- 未执行任何真实补跑 / `tidebar.exe` / `taskkill` / GUI verify；未写真实 `docs/verify/gate-runs.json`（测试只用临时副本，结束校验 sha256 不变）。
- 未修改 `docs/PRD-STATUS.md`；未 push / 未把本分支 merge 到 main。

## 给 lead 的执行提示
1. 等 Integrator Pass 1 / lead 的官方 m0_gate 用完 GUI、桌面安静且无 `tidebar.exe` 后：
   `python tools/run_prd_evidence.py --dry-run` → 确认 7 条计划记录；
   `python tools/run_prd_evidence.py --only verify-panel-motion.py,verify-startmenu.py,verify-panels.py,verify-notify.py,verify-wave2-panels.py,verify-switcher.py,verify-tray.py`（可按需分批；默认 900s/脚本；有别的 tidebar 进程会默认拒绝，确需清理再加 `--kill-existing`）。
2. 跑完后 `docs/verify/m0/*.log` 已被 git 跟踪可直接提交；`docs/verify/m2/verify-notify.log` / `verify-tray.log` 被 `*.log` 忽略，若要作为正式证据需 `git add -f` 或另行处理。
3. 每个脚本成功会在 `docs/verify/gate-runs.json` 以其原生格式写入 `exit_code/suite/timestamp/log`（其它既有记录保留）；随后可跑 `python tools/check_prd_gates.py` 与 `python tools/check-prd-coverage.py` 复核。
4. 注意：本工具只清理 `tidebar.exe` 残留；各 verify 脚本的 dummy 测试窗口进程由脚本自身清理（超时/异常时需人工检查）。
