你是 Tidebar PRD 冲刺的续作 worker（沿用你当前工作树 `C:/Users/18225/orca/workspaces/Tidebar/b4-soak-release`，先 `git status` 确认干净后 `git merge main` 对齐最新 main——若仅 `.collab` 文档有冲突直接取 theirs/保留你的合并即可）。
**Integration Pass 1 integrator 正在独占 Tidebar GUI —— 禁止运行 `tidebar.exe`、禁止 GUI verify、禁止 `taskkill`、禁止执行 `--run-missing` 参数！** 只跑纯 Python 单测与只读审计。
只新建分配给你的文件；绝不 push/merge main。共享契约/status 写主工作树绝对路径 `E:/CodingXM/Tidebar/.collab/prd-wave/...`。

# 任务：PRD 50 行验收证据与门禁自动审计脚本（`tools/check_prd_gates.py`）
状态文件：`E:/CodingXM/Tidebar/.collab/prd-wave/status/b4e-gate-audit.md`
契约文件：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-GATE-AUDIT.md`

## 你的文件（只新建这些；不改 `docs/PRD-STATUS.md` 或现有工具脚本）
- `tools/check_prd_gates.py`
- `tools/test_prd_gates.py`（纯 Python 单测，秒级，不启动任何外部程序）

## 背景与规则（严格按 PRD 规则，不放宽标准）
读 `docs/PRD-STATUS.md` 文件头规则与 `tools/check-prd-coverage.py` 源码（只读）：`已完成` 必须同时满足：代码文件存在、登记的测试脚本存在且最近一次 M0 门禁运行退出码为 0（记录在 `docs/verify/gate-runs.json`）、证据截图/日志真实存在且非空。审计器只核对**形式证据完整度**并如实分类（不替人宣布产品功能已全完成）。

## 先读
`tools/check-prd-coverage.py`（全文读它的表格解析与 `已完成` 检查逻辑）以及 `docs/verify/gate-runs.json`（用 Python 打印它的 JSON 顶层键与第一条记录结构，按真实结构解析，不要猜字段名！）。

## 交付 A：`tools/check_prd_gates.py`
1. 解析 `docs/PRD-STATUS.md` 全部 50 行（50 个唯一 ID，与 `check-prd-coverage.py` 解析结果一致）：提取 ID、状态、代码位置反引号路径列表、测试脚本列表（区分具体 `.py` 文件与 `blood test` 命令）、证据产物路径列表。
2. 每行输出：
   - `code_missing`：代码列反引号路径在仓库不存在的列表（`未建` 记为缺代码）；
   - `test_py_missing`：测试列中 `.py` 路径不存在的列表；若测试列没有任何 `.py` 文件（只有 `blood test`）记录 `test_script_note`；
   - `artifact_missing`：产物列路径不存在或文件大小为 0 的列表（目录存在且非空算存在）；
   - `formal_files_ready`：上述代码、`.py` 测试脚本、产物文件三类都不缺时为 true（若测试列只有 `blood test` 则 `formal_files_ready` 可为 true 但在 `notes` 写明「测试列为 blood test 命令，无独立黑盒脚本登记」）；
   - `in_gate_runs_passed`：`gate-runs.json` 中是否已有对应测试脚本记录且最近 `exit_code == 0`（按真实 schema 查）。
3. 输出 JSON 到 `--out`（默认 `docs/verify/prd-gate-audit.json`）并打印易读汇总：50 行逐行状态与缺项，统计：`formal_files_ready` 共多少行（区分其中当前已标 `已完成` 与当前 `进行中` 的数量）、当前 `已完成` 行是否全部通过 `m0` 规则核对。
4. 退出码：默认生成报告成功返回 **0**（除非传 `--strict` 且当前 `已完成` 行存在形式证据不合规才返回 2——便于 lead 随时跑审计查看而不报错中断）。提供 `--run-missing` 参数代码（串行跑指定 ID 的缺失 `.py` 脚本、先最小化 Orca 并 finally 恢复、写结果到 JSON 不改 `PRD-STATUS.md`），但你**自己不运行它**（实现并自测其参数校验不启动真实测试即可）。

## 交付 B：`tools/test_prd_gates.py`
纯 Python 测试（全部用 `tempfile.mkdtemp()` 临时目录造假 PRD-STATUS.md / 假代码、假截图文件、假 gate-runs.json）：
- 覆盖「已完成全合规」「缺截图（文件不存在）」「截图为 0 字节」「缺测试脚本」「只有 blood test 无 .py 脚本」「gate-runs 里 exit_code 非 0」6 类判定分支的精确结果断言；
- 对真实仓库只读解析 `docs/PRD-STATUS.md` 断言恰好解析出 50 个不同 ID。
跑通 `python tools/test_prd_gates.py` PASS 并实际跑一次只读 `python tools/check_prd_gates.py` 生成初始 `docs/verify/prd-gate-audit.json`。

## 交付 C：契约摘要
在 `CONTRACT-GATE-AUDIT.md` 写：用法与 `--strict` 含义、当前真实审计结果摘要（`已完成` 合规情况、有多少 `进行中` 行形式文件已齐），供 lead 收尾参考。commit 你的两个 `.py` 文件（初始 `docs/verify/prd-gate-audit.json` 可一起 commit），worker_done 简明回报。目标 30 分钟。
