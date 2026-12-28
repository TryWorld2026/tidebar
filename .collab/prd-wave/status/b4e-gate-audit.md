# B4e status — PRD 50 行验收证据与门禁自动审计（`tools/check_prd_gates.py`）

状态：**交付完成**（2026-12-29）；只读审计与纯 Python 单测全通过；**未运行 `--run-missing`**（GUI 被 Integrator Pass 1 独占）。
分支：`TryWorld2026/b4-soak-release`（`git merge main` 到 `04567e2`；本任务提交 `1049cc7`）。
契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-GATE-AUDIT.md`

## 交付文件（仅 3 个新文件；未改 `docs/PRD-STATUS.md` 或任何现有工具）
- `tools/check_prd_gates.py` — 50 行形式证据/M0 门禁审计（只读）：
  - 解析算法与 `tools/check-prd-coverage.py` 同源（`split_row` / `extract_paths` / `ID_RE`）；逐行输出 `code_missing / test_py_missing / test_script_note / artifact_missing(+issues) / formal_files_ready / in_gate_runs_passed / m0_compliant(仅已完成) / issues`；
  - `gate-runs.json` 按真实 schema `{"runs": {"<script>": {"exit_code","suite","timestamp","log"}}}` 解析（兼容 list → 取最新 timestamp）；`M0` 规则=`suite=="M0" && exit_code==0`；仅 `blood test` 行映射 `tools/tests/run-blood-tests.py`；
  - 默认写 `docs/verify/prd-gate-audit.json` 并退出 0；`--strict` 在任一 `已完成` 行不合规时退出 2；`--root`/`--out` 可覆盖；
  - `--run-missing IDS`（opt-in，未运行）：只规划并串行运行缺失/未通过的已登记 `.py` 脚本（先最小化 Orca、finally 恢复），结果仅写 `docs/verify/prd-gate-missing-runs.json`（`--missing-out`），绝不改 `PRD-STATUS.md` / `gate-runs.json`；无效/空/未知 ID 返回 2 且不执行不写文件；`runner/minimize/restore` 可注入便于纯测。
- `tools/test_prd_gates.py` — 纯 Python 单测（47 项检查，秒级，零外部程序）：全部用 `tempfile.mkdtemp()` 假 PRD-STATUS / 假代码/测试/产物 / 假 gate-runs；覆盖 6 类判定（已完成全合规、缺截图、0 字节截图、缺测试脚本、仅 `blood test`、gate exit_code≠0）+ gate 缺失/非 M0/list 最新记录 + `未建`/空目录/非空目录/坏 JSON/缺文件 + `--strict` 退出码 + 真实仓库只读 50 唯一 ID + `plan_missing_runs` + `run_missing` fake runner/Orca hooks（串行/异常恢复/源文件字节不变）+ CLI 非法 ID。
- `docs/verify/prd-gate-audit.json` — 本工作树初始只读审计结果。

## 验证记录
- `python -m py_compile tools/check_prd_gates.py tools/test_prd_gates.py` → OK
- `python tools/test_prd_gates.py` → **`SUMMARY 47/47 checks passed`**
- `python tools/check_prd_gates.py` → exit 0，写 `docs/verify/prd-gate-audit.json`；真实解析 **50 行 / 50 唯一 ID**，与 `docs/PRD.md` 50 ID 完全一致；无重复/无 invalid status。
- 主工作树本地只读对照 `audit(E:/CodingXM/Tidebar)`（未写主工作树）→ 用于定位 `.log` 差异（见下）。

## 真实审计结果摘要
- **本工作树（fresh-checkout 等价）**：状态 `未开始=13, 进行中=35, 已完成=2, Spike 待定=0, 受限交付=0`；`formal_files_ready` **25 行**（已完成 0、进行中 25）；`已完成` **0/2 合规**（`--strict` 退出 2）：
  - A-02 缺 `docs/verify/m0/verify-taskbar.log`；X-01 缺 `docs/verify/m0/verify-x01.log`；
  - 原因：`.gitignore` 第 10 行 `*.log`，这些日志未入 git，仅在主工作树本地存在。
- **主工作树本地（只读）**：`formal_files_ready` **28 行**（已完成 2、进行中 26）；`已完成` **2/2 合规**；与工作树差 3 个 gitignored `.log`：A-02 `verify-taskbar.log`、E-01 `verify-sysinfo.log`、X-01 `verify-x01.log`。
- 仅 `blood test` 无 `.py` 的 11 行：A-03, A-07, A-08, A-09, A-10, A-11, C-01, C-07, E-03, G-03, X-11（均记 `test_script_note`）。
- `gate-runs.json` 当前仅 13 个脚本；**18 个进行中行**登记的测试脚本无通过 M0 记录：A-01, B-01, B-02, B-03, C-02, C-03, C-04, C-06, C-08, D-01, D-02, D-03, E-04, F-01, F-02, F-05, X-07, X-09（多为 `verify-panels.py`/`verify-switcher.py`/`verify-tray.py`/`verify-wave2-panels.py`/`verify-panel-motion.py` 新脚本未登记）。
- **无缺 `.py` 测试脚本文件**（`missing_test_py_ids=[]`）。

## 给 lead 的整改建议
1. 让 fresh checkout 也能通过已完成行证据核对：`git add -f docs/verify/m0/verify-taskbar.log docs/verify/m0/verify-x01.log docs/verify/m0/verify-sysinfo.log`（以及后续被引用的 `.log`），或把这些证据路径换成已跟踪的 PNG/JSON / 调整 `.gitignore` 白名单；否则 fresh clone/CI 上 `check-prd-coverage.py` 也会失败（主工作树本地因文件存在当前通过）。
2. 任何行在标 `已完成` 前：先跑其登记的 `.py` 测试并把 M0 exit 0 记入 `gate-runs.json`（当前 18 个进行中行缺记录）；仅 `blood test` 的行按覆盖率规则还需登记至少一个 `.py` 黑盒脚本。
3. 收尾前可跑 `python tools/check_prd_gates.py --strict` 作为已完成行形式证据硬门禁（工作树当前退出 2；整改 `.log` 后应为 0）。

## 说明
- 未运行 `--run-missing`、未运行 `tidebar.exe` / GUI verify / taskkill。
- 审计器的 `formal_files_ready`/`m0_compliant` 只衡量形式证据完整度，不代替产品验收或用户确认。
