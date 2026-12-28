# CONTRACT — PRD 50 行验收证据与门禁自动审计（`tools/check_prd_gates.py`）

> 子工作树：`TryWorld2026/b4-soak-release`（`git merge main` 对齐 `04567e2`）
> 提交：`1049cc7 feat(gate-audit): PRD 50-row formal evidence & M0 gate audit + pure tests`
> 新增文件（仅 3 个；未改 `docs/PRD-STATUS.md` 或任何现有工具脚本）：
> `tools/check_prd_gates.py`、`tools/test_prd_gates.py`、`docs/verify/prd-gate-audit.json`（初始只读审计产物）
> 状态文件：`E:/CodingXM/Tidebar/.collab/prd-wave/status/b4e-gate-audit.md`

---

## 0. 用法与退出码

```powershell
# 只读审计（默认）：解析 50 行 → 写 docs/verify/prd-gate-audit.json → 打印逐行状态与汇总 → 退出 0
python tools/check_prd_gates.py

# 严格模式：若任一「已完成」行未通过 M0 形式证据规则 → 退出 2（不中断/不修改任何文件）
python tools/check_prd_gates.py --strict

# 可选根目录/输出（只读对照另一份 checkout 时）
python tools/check_prd_gates.py --root E:/CodingXM/Tidebar --out <abs-writable.json>

# OPT-IN（本 worker 未运行；Integrator Pass 1 独占 GUI 期间禁止运行）：
python tools/check_prd_gates.py --run-missing A-05,X-02
```

| 参数 | 说明 |
|---|---|
| `--out PATH` | 审计 JSON 输出（默认 `docs/verify/prd-gate-audit.json`；相对路径相对 `--root`） |
| `--strict` | 任一 `已完成` 行 `m0_compliant == false` → 退出码 **2**；默认无论是否合规都退出 0（便于随时查看） |
| `--root PATH` | 仓库根覆盖（默认脚本所在仓库） |
| `--run-missing IDS` | 显式 opt-in：只对给定 ID 行中**登记为 `.py`、文件存在、且 gate-runs 缺失或未通过**的脚本串行执行 `python <script>`；先最小化 Orca（`Chrome_WidgetWin_1`/`Orca`）并在 finally 恢复；结果写 `--missing-out`（默认 `docs/verify/prd-gate-missing-runs.json`）；**绝不修改 `docs/PRD-STATUS.md` / `gate-runs.json`**；不自动记录 gate-run（由 lead/integrator 判定后登记） |
| `--missing-out` / `--missing-timeout` | `--run-missing` 结果 JSON 路径 / 单脚本超时（默认 300s） |

退出码：审计默认 `0`；`--strict` 且存在不合规 `已完成` 行 → `2`；解析/IO 错误（如缺 PRD-STATUS）→ `1`。`--run-missing`：无效 ID/空 ID → `2`（不启动任何进程/不写文件）；全部执行成功或无需执行 → `0`；任一脚本非 0/异常/超时 → `1`。

> ⚠️ `--run-missing` 会启动 `tools/verify-*.py`（可能启动 `tidebar.exe` 或注入按键）。当前 GUI 被 integrator 独占，本 worker **未运行它**，只做了参数校验与注入 fake runner/Orca hooks 的纯 Python 单测。

---

## 1. 审计规则（只核对形式证据，不替人宣布功能完成）

解析与 `tools/check-prd-coverage.py` 完全相同的表格逻辑（`split_row` / `extract_paths` / `ID_RE`），逐行输出：

| 字段 | 含义 |
|---|---|
| `code_missing` | 代码列反引号 `.blood/.cpp/.h` 路径在 root 不存在的列表；`未建` 或未登记代码路径 → `["未建"]` |
| `test_py_missing` | 测试列反引号 `.py` 路径不存在的列表 |
| `test_script_note` | 测试列没有任何 `.py` 时说明：`测试列为 blood test 命令，无独立黑盒脚本登记` / `测试列未登记测试脚本` 等 |
| `artifact_missing` / `artifact_issues` | 产物列路径缺失、文件 0 字节（`zero_bytes`）、目录为空（`empty_dir`）；目录存在且非空视为存在 |
| `formal_files_ready` | 代码（有路径且都存在）∧ 测试（`.py` 都在；或仅 `blood test` 命令带 note）∧ 产物（有登记且都不缺/非空） |
| `in_gate_runs_passed` | `docs/verify/gate-runs.json`（真实 schema：`{"runs": {"<script>": {"exit_code", "suite", "timestamp", "log"}}}`；若值为列表取最新 timestamp 记录）中，该行所有对应测试脚本（有 `.py` 用 `.py`；仅 `blood test` 用 `tools/tests/run-blood-tests.py`）都有记录且**最近记录**满足 `suite == "M0"` 且 `exit_code == 0` |
| `m0_compliant` | 仅 `已完成` 行有值（其它为 `null`），镜像 `check-prd-coverage.py` 规则：代码存在 ∧ **登记了 `.py` 脚本且存在**（仅 `blood test` 不算）∧ 所有 `.py` 的 M0 gate-run 通过 ∧ 产物非空 |
| `issues` | 人类可读缺项列表（`code_missing:` / `test_py_missing:` / `artifact_missing:` / `gate_runs_not_passed:` / `completed_without_py_test_script` / `completed_without_artifacts`） |
| 顶层 `ids` | `row_count/unique_count/duplicate_ids/missing_vs_prd/extra_vs_prd/exactly_50_unique`（与 `docs/PRD.md` §4 的 50 个 ID 对照） |

汇总 `summary`：`status_counts`；`formal_files_ready.total/completed/in_progress/other`（及 ID 列表）；`completed.count/m0_compliant_count/all_m0_compliant/compliant_ids/non_compliant`；`strict_ok`；`missing_test_py_ids`；`blood_test_only_ids`；`not_ready_ids`；`gate_runs_recorded_scripts`。
审计报告注明：`formal_files_ready` / `m0_compliant` 只描述形式证据完整度，**不宣布产品功能验收通过**（PRD §8.4 用户可观察结果由对应 verify 脚本与用户审阅负责）。

---

## 2. 当前真实审计结果（初始 `docs/verify/prd-gate-audit.json`）

### 2.1 本工作树（相当于 fresh checkout）— `python tools/check_prd_gates.py` → 退出 0

- 行数：**50 行 / 50 个唯一 ID**；与 `docs/PRD.md` 定义的 50 个 ID 完全一致（`missing_vs_prd=[]`, `extra_vs_prd=[]`）；无重复、无 invalid status。
- 状态分布：`未开始=13`、`进行中=35`、`已完成=2`（A-02、X-01）、`Spike 待定=0`、`受限交付=0`。
- `formal_files_ready`：**25 行**（`已完成` 0、`进行中` 25、其它 0）。
  - 全部 25 个 `进行中` 且形式文件齐的 ID：A-01, A-04, A-05, A-06, A-07, A-09, A-11, B-01, B-02, B-03, C-02, C-03, C-06, C-08, D-01, D-02, E-02, E-04, F-01, F-02, F-04, F-05, X-02, X-07, X-09。
- `已完成` 行 M0 规则核对：**0/2 合规**（`all_m0_compliant=false`，`--strict` → 2）：
  - `A-02`：`artifact_missing: docs/verify/m0/verify-taskbar.log (missing)`
  - `X-01`：`artifact_missing: docs/verify/m0/verify-x01.log (missing)`
- 仅 `blood test` 无 `.py` 的 11 行：A-03, A-07, A-08, A-09, A-10, A-11, C-01, C-07, E-03, G-03, X-11（已记录 `test_script_note`；其中 A-07/A-09/A-11 因另有 verify 脚本/产物可 `formal_files_ready=true`）。
- `gate_runs` 当前只记录 13 个脚本；**18 个 `进行中` 行**登记的测试脚本没有通过的 M0 gate-run 记录：A-01, B-01, B-02, B-03, C-02, C-03, C-04, C-06, C-08, D-01, D-02, D-03, E-04, F-01, F-02, F-05, X-07, X-09（多为 `tools/verify-panels.py`、`verify-switcher.py`、`verify-tray.py`、`verify-wave2-panels.py`、`verify-panel-motion.py` 等新脚本未记入 `gate-runs.json`）。这些行若将来标 `已完成`，必须先跑并在 `gate-runs.json` 记录 M0 exit 0。

### 2.2 主工作树本地对照（只读：`audit(E:/CodingXM/Tidebar)`，未写主工作树）

- `formal_files_ready` **28 行**（`已完成` **2**、`进行中` 26）；`已完成` **2/2 合规**（A-02、X-01 均通过）。
- 与本工作树差异恰为 **3 个 `.log` 产物**：
  | ID | 缺失产物（本工作树） | 主工作树本地 | 原因 |
  |---|---|---|---|
  | A-02 | `docs/verify/m0/verify-taskbar.log` | 存在 | `.gitignore` 第 10 行 `*.log`，日志未入 git |
  | E-01 | `docs/verify/m0/verify-sysinfo.log` | 存在 | 同上（影响 `formal_files_ready`，E-01 为进行中） |
  | X-01 | `docs/verify/m0/verify-x01.log` | 存在 | 同上（影响 `m0_compliant`） |
- **给 lead 的整改建议（二选一）**：
  1. 把 PRD-STATUS 引用的必需日志强制纳入版本库：`git add -f docs/verify/m0/verify-taskbar.log docs/verify/m0/verify-x01.log docs/verify/m0/verify-sysinfo.log`（以及任何其它被引用的 `.log`，如 `docs/verify/m2/verify-notify.log`/`verify-tray.log` 若后续纳入已完成行则同样需要）；或
  2. 把 PRD-STATUS 中 `已完成`/关键行的证据产物替换为**已跟踪**的 PNG/JSON（如 `docs/verify/m0/m0-gate-results.json`、`docs/verify/m0/m0-gate.log`→改为跟踪文件），或调整 `.gitignore` 允许 `docs/verify/**/*.log`。
  - 否则 fresh clone / CI / 集成工作树里 `tools/check-prd-coverage.py` 也会因这些 `.log` 缺失而失败（主工作树本地因文件存在所以当前通过）。

---

## 3. `--run-missing` 设计（未执行，仅代码+纯测）

- `plan_missing_runs(root, ids)`：只读规划（不执行）；对每个给定 ID 行：`.py` 文件不存在 → skip(`file_missing_on_disk`)；已在 gate-runs 通过 → skip(`already_passed_in_gate_runs`)；gate-runs 无记录/未通过 → run（reason `missing_in_gate_runs` / `gate_run_not_passed`）；仅 `blood test` → skip(note)。同脚本跨 ID 去重并合并 `ids`。
- `run_missing(root, ids, out, timeout, runner=…, minimize_fn=…, restore_fn=…)`：参数校验失败 → 返回 `(2, …)` 且**不最小化/不执行/不写文件**（错误信息打印到 stderr）；否则先最小化 Orca，串行执行 `[sys.executable, script]`（cwd=root），`finally` 恢复 Orca；结果 JSON 含 `executed[{script, ids, reason, exit_code, status, log_tail, error?}], skipped[], summary{planned, ran, passed, failed}, prd_status_modified:false, gate_runs_modified:false`；不改 `PRD-STATUS.md` 与 `gate-runs.json`。`runner/minimize_fn/restore_fn` 可注入以便纯 Python 测试（无需启动任何外部程序）。
- 测试覆盖：规划筛选、CLI 非法/空/未知 ID 返回 2 且无输出文件、fake runner 串行顺序与参数、PASS/FAIL/异常记录、Orca minimize→restore 顺序（异常时仍恢复）、结果 JSON 与源文件字节不变。

---

## 4. 测试 `tools/test_prd_gates.py`（纯 Python，47/47 PASS）

`python tools/test_prd_gates.py` → **`SUMMARY 47/47 checks passed`**（秒级、不启动任何外部程序；仅 fake runner / fake Orca hooks）：
- 6 类判定分支：已完成全合规；缺截图（不存在）；截图 0 字节；缺测试脚本；仅 `blood test` 无 `.py`（已完成 → `formal_files_ready=true` 但 `m0_compliant=false` + note；进行中 → 计入 `in_progress`）；gate-runs `exit_code != 0`（另有 gate 记录缺失、suite≠M0、list 最新记录取最新失败/成功）。
- 其它：`未建` 行、缺代码文件、空/非空产物目录、缺/损坏 `PRD-STATUS.md` 与 `gate-runs.json`、`main --strict` 0/2 与默认 0、CLI 写 JSON、真实仓库只读解析 **50 个唯一 ID 且与 PRD 定义 1:1**、`parse_id_list`、`plan_missing_runs`、`run_missing` fake runner 全流程。
- 已实际跑只读 `python tools/check_prd_gates.py` 生成初始 `docs/verify/prd-gate-audit.json`（exit 0）。

---

## 5. 已知边界

- 审计只读文件存在性/大小/JSON 记录，不验证脚本内容质量或最近一次结果是否针对当前代码（时间戳仅记录；`m0_gate.py` 语义由 gate-runs 维护者负责）。
- `in_gate_runs_passed` 对 `blood test`-only 行映射到 `tools/tests/run-blood-tests.py`（覆盖率脚本对已完成行仍要求 `.py`，本审计保留该更严规则）。
- 产物目录仅判“存在且非空”，不校验内部文件类型/命名。
- `--run-missing` 仅执行测试列登记的 `.py`；不会自动把结果写入 `gate-runs.json` 或改状态（避免审计器替 lead 做验收裁决）。
- `docs/verify/prd-gate-audit.json` 的 `generated_at`/`root` 随生成环境变化；行级判定对同一 root 是确定性的。
