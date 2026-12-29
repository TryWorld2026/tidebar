# CONTRACT — 合规证据串行补跑与 M0 gate-run 登记器（`tools/run_prd_evidence.py`）

> 子工作树：`TryWorld2026/b4f-evidence-fresh`（`git merge main` 快进对齐 `fb7f8eb`）
> 提交：`966dfa7 feat(evidence): serial PRD evidence runner with m0_gate gate-runs recorder + pure tests`
> 新增文件（仅 2 个，均在 worktree 内）：`tools/run_prd_evidence.py`、`tools/test_evidence_runner.py`
> 未修改 `docs/PRD-STATUS.md`、`docs/verify/gate-runs.json` 或任何现有脚本；未 push / 未 merge main。
> 状态文件：`E:/CodingXM/Tidebar/.collab/prd-wave/status/b4f-evidence-runner.md`
> 契约遵守：本 worker **未运行任何真实子进程 / tidebar.exe / taskkill / GUI verify / 真实补跑**；仅执行 `--list`（纯只读）与 `python tools/test_evidence_runner.py`（临时目录 + fake runner + fake hooks）。

---

## 0. 用途

在 **显式白名单** 指定脚本后，在安静桌面 **串行** 执行仓库里真实存在的 `tools/verify-*.py` 或 `tools/tests/*.py` 测试脚本，捕获 stdout/stderr 写入日志，并按 `tools/tests/m0_gate.py` 的原生记录格式把这次运行原子合并进 `docs/verify/gate-runs.json`。

**安全前提**：未传 `--only` 时本工具拒绝执行任何真实子进程（只允许 `--list` / `--dry-run`）；`m0_gate.py` 自身被硬性拒绝（防无限递归）；检测到已有 `tidebar.exe` 在跑时默认拒绝开始（只有显式 `--kill-existing` 才先 `taskkill /F /IM tidebar.exe`）。

---

## 1. 用法

```powershell
# 1) 纯只读：列出 PRD-STATUS 测试列有 .py 但 gate-runs.json 缺通过 M0 记录的候选脚本
python tools/run_prd_evidence.py --list

# 2) 纯只读模拟：用内部 fake runner（exit 0）打印将写入的记录；不写日志、不写 gate-runs.json、不动进程/窗口
python tools/run_prd_evidence.py --dry-run
python tools/run_prd_evidence.py --dry-run --only verify-panels.py,verify-tray.py

# 3) 真实补跑（仅当 GUI 空闲、没有别的 agent 占用时由 lead 运行）
python tools/run_prd_evidence.py --only verify-panels.py,verify-tray.py
python tools/run_prd_evidence.py --only verify-a04-badge.py,tools/verify-notify.py --timeout-s 900

# 可选：指定 gate-runs.json 路径（测试/对照用；相对路径相对 --root）
python tools/run_prd_evidence.py --only verify-panels.py --out D:/tmp/gate-runs.json
```

| 参数 | 说明 |
|---|---|
| `--list` | 纯只读：import `tools/check_prd_gates.py` 的 `parse_status_rows` / `extract_paths` 与同款 `gate_record_ok`（`suite=="M0" && exit_code==0`，兼容 list 取最新 timestamp）找出「测试列有 `.py` 但 gate-runs 无通过记录」的行；打印脚本、关联 ID、原因、日志路径、是否可运行；退出 0（PRD-STATUS 缺失或 gate-runs 不可解析 → 1）。不调用 runner / 进程检测 / 窗口函数，不写任何文件。 |
| `--only SCRIPTS` | **唯一允许真实执行的开关**。逗号或空白分隔；可写全相对路径（`tools/verify-panels.py`、`tools/tests/run-blood-tests.py`）或裸文件名（`verify-panels.py`、`run-blood-tests.py`，在 `tools/` 与 `tools/tests/` 中解析，歧义/缺失报错）。每个脚本必须：在仓库内、`tools/verify-*.py`（直接位于 tools/）或 `tools/tests/*.py`、存在且为普通文件、非 `m0_gate.py`。任一非法 → **rc 2 且一个脚本都不跑**。 |
| `--dry-run` | 模拟流程：使用内部 fake runner（记录 `exit_code=0`）打印将写入的 `{"exit_code","suite","timestamp","log"}`；**不启动子进程、不检测/结束 tidebar、不最小化窗口、不写日志、不写 gate-runs.json**。不带 `--only` 时对当前 7 个候选脚本预演；带 `--only` 时只预演白名单（仍执行白名单/m0_gate 校验）。 |
| `--out PATH` | `gate-runs.json` 路径（默认 `docs/verify/gate-runs.json`；相对路径相对 `--root`）。真实运行时原子写入该路径；`--list`/`--dry-run` 也只读该路径。不传时写默认路径。 |
| `--root PATH` | 仓库根覆盖（默认脚本所在仓库）；测试用临时目录时必须传。 |
| `--timeout-s SEC` | 单脚本超时秒数，默认 **900s**；`<= 0` → rc 2。超时捕获为失败（`exit_code=1`，日志含 `TIMEOUT after <n>s`），程序不崩溃并继续记录。 |
| `--kill-existing` | 仅当检测到已有 `tidebar.exe` 时显式允许先 `taskkill /F /IM tidebar.exe`（随后再检测一次，仍在跑则 rc 3）。**默认不传 = 拒绝开始**。 |

退出码：`0` 成功 / `--list` / `--dry-run`；`1` 任一脚本非 0/超时/异常、日志或 gate-runs 写入失败、既有 gate-runs 损坏、缺 PRD-STATUS（dry-run 无 `--only` 时）；`2` 用法/校验错误（无 `--only` 真实运行、m0_gate.py、非法路径/脚本、空 `--only`、`--timeout-s<=0`）；`3` 已有 `tidebar.exe` 在跑（未传 `--kill-existing` 或 kill 后仍残留）。

**给 lead 的安静桌面建议顺序**（需你独占 GUI、确认无其他 agent 在跑时）：
```
python tools/run_prd_evidence.py --list
python tools/run_prd_evidence.py --dry-run
python tools/run_prd_evidence.py --only verify-panel-motion.py,verify-startmenu.py,verify-panels.py,verify-notify.py,verify-wave2-panels.py,verify-switcher.py,verify-tray.py
```
（`verify-notify.py` / `verify-tray.py` 会读真实通知/托盘，按 lead 对桌面状态的判断决定是否纳入；可分批跑，已完成脚本的记录会逐条保留。）

---

## 2. 与 `tools/tests/m0_gate.py` 记录格式的对应字段（100% 原生兼容）

已逐行核对 `tools/tests/m0_gate.py`（`from _gate_util import ROOT, record_run`）与 `tools/tests/_gate_util.py::record_run`：

```python
data["runs"][script_rel] = {
    "exit_code": int(exit_code),
    "suite": suite,                       # 本工具固定 "M0"
    "timestamp": datetime.now(timezone.utc).isoformat(),
    "log": log_rel,
}
# 写入前读取既有 JSON（若 dict 且 runs 为 dict 则保留全部其他键/记录）；否则 data = {"runs": {}}
# 先写 <name>.tmp 再 .replace()（本工具显式 os.replace）
```

本工具 `make_record()` 写出的每条记录字段名、类型、顺序与 `_gate_util.record_run` 完全一致：

| 字段 | 类型 | 取值/说明 |
|---|---|---|
| `exit_code` | `int` | 子进程 `returncode` 原样记录（非 0 如实记负/正退出码）；超时/runner 异常/无退出码按 m0_gate 的做法记 `1`（失败）；`record_run` 同样做 `int(exit_code)` |
| `suite` | `str` | 固定 `"M0"`（与 m0_gate 各 `record_run(..., "M0", ...)` 一致） |
| `timestamp` | `str` | `datetime.now(timezone.utc).isoformat()`（带 `+00:00`，与 `_gate_util` 一致；在脚本结束后生成） |
| `log` | `str` | 仓库相对 POSIX 路径（见 §3）；与 `record_run` 的 `log_rel` 同义 |

顶层结构：`{"runs": {script_rel: record, ...}}`，`script_rel` 键与 `test_py_paths` 完全一致（如 `tools/verify-panels.py`、`tools/verify-notify.py`）。

**合并/保留语义**：
- 启动前先读现有 `--out` 文件：保留已有其它脚本记录（字节意义外的 JSON 值逐项不变）及任何其他顶层键；**目标脚本键按 `m0_gate.py::record_run` 同款语义替换为本次最新记录**（对应 `check-prd-coverage.py` 的「最近一次 M0 门禁运行」；其严格要求 `runs[ts]` 为 `dict`）。
- 每跑完一个脚本立即「重新读 → 合并 → 原子写」，中途失败不会丢失已完成脚本的记录。
- 写入：`<out>.tmp` → `os.replace(tmp, out)`；失败时清理 `.tmp` 并抛错；成功后无 `.tmp` 残留。
- 既有 `gate-runs.json` 损坏/非对象/`runs` 非对象：**拒绝运行并返回 1**（不像 m0_gate 静默重置为空 `{"runs":{}}`），绝不覆盖丢失历史。

**与 `tools/check-prd-coverage.py` 判定兼容**（单测已实际加载并运行其 `main()` 验证）：
```python
r = runs.get(ts)
ok = isinstance(r, dict) and r.get("exit_code") == 0 and r.get("suite") == "M0"
```
- fake runner `exit_code=0` → 新记录为 dict 且 `exit_code==0`、`suite=="M0"` → `check-prd-coverage.py` 输出 `[PRD-COVERAGE] PASS`（单测 79/79 中已直接用真实脚本 + 50-ID 临时 fixture 验证）。
- fake runner 非 0 / 超时 → `exit_code` 如实为 3 / 1 → `check-prd-coverage.py` 报 `did not exit 0`（不被判通过）。

---

## 3. 日志路径规则

`resolve_log_path(script_rel, status_rows)`：
1. 先扫描 `docs/PRD-STATUS.md` **产物列（第 5 列）** 反引号路径中 stem 与脚本 stem 相同的 `*.log` → 使用该登记路径；
2. 否则回退 `docs/verify/m0/<script-stem>.log`。

当前 7 个候选实际落点：

| 脚本 | PRD 行 | 日志路径 | 是否被 git 跟踪 |
|---|---|---|---|
| `tools/verify-panel-motion.py` | A-01, D-02 | `docs/verify/m0/verify-panel-motion.log` | 是（`!docs/verify/m0/*.log` 例外） |
| `tools/verify-startmenu.py` | B-01, B-02, B-03 | `docs/verify/m0/verify-startmenu.log` | 是 |
| `tools/verify-panels.py` | C-02, C-03, C-06, C-08, D-02, E-04, F-01, F-02, F-05 | `docs/verify/m0/verify-panels.log` | 是 |
| `tools/verify-notify.py` | C-04 | `docs/verify/m2/verify-notify.log`（PRD-STATUS 登记） | 否（`*.log` 忽略；需正式入库时 `git add -f`） |
| `tools/verify-wave2-panels.py` | C-04, C-06, D-03, X-09 | `docs/verify/m0/verify-wave2-panels.log` | 是 |
| `tools/verify-switcher.py` | D-01, X-07 | `docs/verify/m0/verify-switcher.log` | 是 |
| `tools/verify-tray.py` | D-03, X-09 | `docs/verify/m2/verify-tray.log`（PRD-STATUS 登记） | 否（同上） |

日志内容 = `stdout + stderr`（UTF-8，`errors="replace"`）；超时/异常写入 `[run_prd_evidence] TIMEOUT after ...` / `runner exception: ...` 说明。父目录自动创建。

---

## 4. 安全保护与运行流程（按真实执行顺序）

1. **白名单校验**（无副作用）：
   - 无 `--only` 且非 `--dry-run` → 打印 `FAIL: refusing to run without --only ...`，rc 2，runner 调用数 0；
   - `--only` 逐项规范化（`\`→`/`、去 `./`），拒绝绝对路径/盘符、`..`、非 `tools/`、非 `.py`、非 `tools/verify-*.py` 或 `tools/tests/*.py`、不存在、解析到仓库外；
   - **`m0_gate.py` 递归防护**：basename（大小写不敏感）为 `m0_gate.py` 一律拒绝（裸名与完整路径均拦截，哪怕与其它脚本混写，整批 rc 2 不执行）；
   - `--timeout-s <= 0` → rc 2；`--only` 为空 → rc 2。
2. **既有 `gate-runs.json` 预检**：损坏/结构非法 → rc 1，未动进程/窗口/文件。
3. **安静桌面预检**（仅真实运行）：
   - 调用 `detect_tidebar()`（`tasklist /FI "IMAGENAME eq tidebar.exe" /FO CSV /NH`，解析 `"tidebar.exe"` 行 PID，非 Windows 返回空）；
   - 有在跑且未传 `--kill-existing` → 打印 **`有别的 Tidebar 进程在跑，为避免互斥冲突退出`**（+ PID 提示），rc **3**；不最小化、不执行、不写文件；
   - 传 `--kill-existing` → 先 `taskkill /F /IM tidebar.exe`，等待 0.3s 再检测；仍残留 → 同样打印并 rc 3。
4. **窗口最小化**：枚举可见顶层窗口，最小化：
   - Orca 主窗口：class `"Chrome_WidgetWin_1"` 且 title `"Orca"`；
   - 遮挡大窗口：窗口矩形面积 ≥ 虚拟屏面积 50%（`SM_CXVIRTUALSCREEN`/`SM_CYVIRTUALSCREEN`），排除桌面/任务栏 shell 类（`Progman`/`WorkerW`/`Shell_TrayWnd`/`Shell_SecondaryTrayWnd`/`Windows.UI.Core.CoreWindow`/`MultitaskingViewFrame`/`ForegroundStaging`）、`WS_EX_TOOLWINDOW` 与自身 PID；
   - 记录句柄，全部脚本跑完/异常退出时在 **`finally`** 里逆序 `ShowWindow(SW_RESTORE)`。
5. **串行循环**（一个脚本完整结束后才下一个）：
   - `pre-run` 清理：若检测到 `tidebar.exe`（正常应为空，只可能是上一脚本残留）→ `taskkill`（只针对 `tidebar.exe` 测试进程），等 0.2s；
   - 子进程：`[sys.executable, <root>/<script>]`，cwd=root，`subprocess.run(..., capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout_s)`；
   - `post-run` 清理：检测 → 若测试脚本拉起的 `tidebar.exe` 残留则 `taskkill`（每次运行前后各一次清理）；串行保证互斥冲突最小；
   - 写日志（§3）；超时 `TimeoutExpired` → `exit_code=1` + 日志；其它异常 → `exit_code=1` + 日志；**不崩溃**，继续后续脚本；
   - 立即合并写入 `gate-runs.json`（§2，原子）。
6. **`finally`**：最终清理一次残留 `tidebar.exe` → 恢复被最小化的窗口句柄 → 汇总（passed/failed/未运行）→ 退出码 0/1。

**测试注入点**（纯 Python 单测用，CLI 默认走真实实现）：`run_evidence(..., runner=, detect_fn=, kill_fn=, minimize_fn=, restore_fn=, sleeper=)` 与 `main(..., runner=, ...)`；`--list` / `--dry-run` 路径完全不触碰真实 hooks。

---

## 5. 当前 `--list` 真实结果（2026-12-29，本工作树）

`python tools/run_prd_evidence.py --list` → exit 0，**待补记录候选脚本 7 个（均可运行）**，对应 PRD-STATUS 中 **18 行**：

```
[list] scripts missing a passing M0 gate run: 7 (runnable: 7)
  - tools/verify-panel-motion.py  ids=A-01,D-02  reason=missing_in_gate_runs  log=docs/verify/m0/verify-panel-motion.log  [runnable]
  - tools/verify-startmenu.py     ids=B-01,B-02,B-03  reason=missing_in_gate_runs  log=docs/verify/m0/verify-startmenu.log  [runnable]
  - tools/verify-panels.py        ids=C-02,C-03,C-06,C-08,D-02,E-04,F-01,F-02,F-05  reason=missing_in_gate_runs  log=docs/verify/m0/verify-panels.log  [runnable]
  - tools/verify-notify.py        ids=C-04  reason=missing_in_gate_runs  log=docs/verify/m2/verify-notify.log  [runnable]
  - tools/verify-wave2-panels.py  ids=C-04,C-06,D-03,X-09  reason=missing_in_gate_runs  log=docs/verify/m0/verify-wave2-panels.log  [runnable]
  - tools/verify-switcher.py      ids=D-01,X-07  reason=missing_in_gate_runs  log=docs/verify/m0/verify-switcher.log  [runnable]
  - tools/verify-tray.py          ids=D-03,X-09  reason=missing_in_gate_runs  log=docs/verify/m2/verify-tray.log  [runnable]
```

说明：完整 PRD-STATUS（含 `blood test`-only 行、`未开始` 行等）均不在此列表；已有通过 M0 记录的 13 个脚本不列出。

---

## 6. 测试 `tools/test_evidence_runner.py`（纯 Python，79/79 PASS）

`python -B tools/test_evidence_runner.py` → **`SUMMARY 79/79 checks passed`**（秒级，零真实子进程；只读真实 `docs/verify/gate-runs.json` 复制进临时目录，结束时断言真实文件 sha256 未变）。

覆盖：
- 真实仓库 `--list`：恰好 7 个候选、集合/ID 映射/原因/可运行、退出 0、无 hook 调用、真实 gate-runs 与 m0 日志未动；
- 临时目录复制真实 `gate-runs.json` 为起点（13 条旧记录），fake runner `exit_code=0`：
  - 断言写入记录键集恰为 `{"exit_code","suite","timestamp","log"}`、类型/值/日志路径正确、旧 13 条逐项保留且总数 +1、无 `.tmp` 残留、`--out` 独立路径生效且 root 默认文件未动；
  - **直接 import-load `tools/check-prd-coverage.py` 并以其 `main()` 跑 50-ID 临时 fixture**：新 M0 记录被判 `[PRD-COVERAGE] PASS`；
- 非 0 退出码（3）→ 如实记录、`check-prd-coverage.py` 拒绝（`did not exit 0`）、工具 rc 1；
- `TimeoutExpired`（`--timeout-s 7.5`）→ 记录 `exit_code=1`、日志含 `TIMEOUT`/`7.5`、不崩溃、coverage 拒绝；普通异常同理；
- 多脚本串行顺序、部分失败（1 pass 1 fail）；PRD-STATUS 登记日志路径（notify/tray → `docs/verify/m2/*.log`）与 fallback `m0/<stem>.log`；
- 拒绝 `m0_gate.py`（裸名/完整路径/混写 3 种）及非法白名单（`../`、非 verify 脚本、缺失文件、绝对路径、空串）：rc 2、runner/hooks 0 次、gate-runs 字节不变；
- 无 `--only`：`run_evidence` 与 CLI 均 rc 2，注入 fake runner 调用数 **0**、hooks 0 次、文件不变；
- 已有 `tidebar.exe`：默认 rc 3 + 精确中文提示、runner/kill/minimize/restore 全 0、不写文件；`--kill-existing` 先 kill 再 minimize/run 成功；kill 后仍残留 → rc 3；
- 每脚本前后清理残留 `tidebar.exe`（2 脚本 2 次 kill）与 `finally` 窗口恢复；最终 gate-runs 写失败时仍 `finally` 恢复窗口；
- 既有 `gate-runs.json` 损坏/`runs` 类型非法 → rc 1、不执行、原字节保留（绝不静默覆盖）；
- 原子写：成功无 `.tmp`；模拟 `os.replace` 失败 → 抛错、清理 `.tmp`、原文件不变；
- `--dry-run`（带/不带 `--only`）：rc 0、fake runner/hooks 0 次、不写日志、gate-runs 字节不变、打印 2 条/7 条计划记录与 M0 schema；仍拒绝 `m0_gate.py`；
- `--timeout-s 0` rc 2；绝对 `--out` 路径与未登记脚本 fallback 日志；测试结束真实 `gate-runs.json` sha256 未变。

---

## 7. 已知边界 / 注意事项

- 真实运行会最小化 Orca 与 ≥50% 虚拟屏的大窗口并在 `finally` 恢复；若运行中崩溃/被强杀，窗口可能保持最小化（可手动还原）。**运行前确保没有其他 agent 独占 GUI**（当前集成阶段由 lead/integrator 统一安排）。
- 清理只针对 `tidebar.exe`（`taskkill /F /IM tidebar.exe`），不会结束测试脚本启动的 dummy 窗口进程（由各 verify 脚本自行清理）；若测试脚本异常留下 dummy exe，需由 lead 人工处理。
- 真实补跑时 `precheck` 之后若用户/其他进程启动了 `tidebar.exe`，`pre-run` 清理会结束它（因开始前已确认无进程，视为残留/测试进程）。
- 目标脚本的记录键会被本次结果替换（与 `m0_gate.py::record_run` 一致）；如需保留旧失败记录请先备份 `gate-runs.json`。
- `docs/verify/m2/*.log` 被 `.gitignore` 的 `*.log` 忽略（仅 `!docs/verify/m0/*.log` 例外）；若 notify/tray 日志要作为正式证据提交，lead 需 `git add -f` 或调整证据路径。
- 本 worker 严格遵守集成期约束：未运行任何真实测试/补跑、未 `taskkill`、未动 GUI、未改 `docs/PRD-STATUS.md` / 真实 `docs/verify/gate-runs.json`、未 push / 未 merge main 到共享分支（仅在本地 worktree 快进 `main`）。
