你是 Tidebar PRD 冲刺的续作 worker（沿用你当前工作树 `C:/Users/18225/orca/workspaces/Tidebar/b4-soak-release`，先 `git status` 确认干净后 `git merge main` 对齐最新 main——若仅 `.collab` 文档冲突取 theirs 保留你的文件）。
**Integration Pass 1 integrator 正在独占 Tidebar GUI —— 你绝对禁止运行 `tidebar.exe`、禁止 GUI verify、禁止 `taskkill`、禁止执行真实补跑！** 只跑纯 Python 单测（fake runner / 临时目录文件）。
只新建分配给你的文件；绝不 push/merge main；不改 `docs/PRD-STATUS.md`。共享契约/status 写主工作树绝对路径 `E:/CodingXM/Tidebar/.collab/prd-wave/...`。

# 任务：合规证据补跑与 M0 gate-run 登记器 `tools/run_prd_evidence.py`（严格复刻 `m0_gate.py` 的 `gate-runs.json` 写入格式）
状态文件：`E:/CodingXM/Tidebar/.collab/prd-wave/status/b4f-evidence-runner.md`
契约文件：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-EVIDENCE-RUNNER.md`

## 你的文件（只允许新建这两个）
- `tools/run_prd_evidence.py`
- `tools/test_evidence_runner.py`（纯 Python fake runner 测试，不启动外部程序）

## 先读（关键：格式必须 100% 兼容）
1. `tools/tests/m0_gate.py` 全文——重点读它**怎么读写 `docs/verify/gate-runs.json`**（找 `gate-runs.json` / `record_run` / 写 JSON 的代码段，逐行看清它写入的**顶层键结构、每条记录的字段名与值类型（`exit_code`、`ts`/`time`/`timestamp`、`script`/`name` 键到底叫什么、`m0` 标记字段等）**，以及 `check-prd-coverage.py` 是怎么读 `gate-runs.json` 判定 `exit_code == 0` 的！把真实的读写逻辑精确搞清楚再写，不能猜 schema！）。
2. `tools/check_prd_gates.py`（你刚写的审计器，复用它的审计解析函数或 import 它找出「测试列有 `.py` 文件但 `gate-runs.json` 缺通过记录」的行）。

## 交付 A：`tools/run_prd_evidence.py`
1. 作用：在**显式指定要跑的脚本白名单**后，在安静桌面串行执行这些真实存在的仓库 `tools/verify-*.py`（或 `tools/tests/` 下的测试脚本，但**拒绝**包含 `m0_gate.py` 自身防无限递归调用！），每次运行：
   - 先检查当前是否有 `tidebar.exe` 进程在跑：若有，默认**拒绝开始**并打印「有别的 Tidebar 进程在跑，为避免互斥冲突退出」返回码非 0（只有显式传 `--kill-existing` 才先 `taskkill /F /IM tidebar.exe`——默认安全保护！）；运行前后各做一次清理（只结束本测试拉起的或残留匹配的测试进程，串行执行一个测完再跑下一个）；
   - 最小化 Orca 主窗口（标题 `"Orca"` 类 `"Chrome_WidgetWin_1"`）与遮挡大窗口，全部跑完在 `finally` 恢复原窗口；
   - 每个子进程设 `timeout`（默认 900s，可 `--timeout-s` 配置），捕获输出写到对应的日志文件（默认写该测试在 PRD-STATUS 登记的日志路径或 `docs/verify/m0/<script-stem>.log`——**若写进 `docs/verify/m0/*.log` 现在已被 git 跟踪可提交为正式证据**）；
   - 跑完后按 **`m0_gate.py` 的原生记录格式**把这次运行写入 `docs/verify/gate-runs.json`（写之前先读现有 JSON，**保留已有其他记录与历史**，原子写入：先写临时文件再 `os.replace`！绝不清空或覆盖掉其它已有通过记录！）。
2. CLI：`--list`（只列出当前缺 `gate-runs` 记录的候选脚本并打印，什么都不运行，纯只读，可以安全运行测试）；`--only script1.py,script2.py`（显式白名单才运行）；`--dry-run`（模拟运行流程用 fake runner 打印将写入的记录不实际写 `gate-runs.json`）；`--out <path>` 指定 `gate-runs.json` 路径（测试时指向临时目录！）。**防呆**：不传 `--only` 时不允许执行真实子进程（只能 `--list` 或 `--dry-run`），避免误跑整批脚本！
3. **你不允许执行任何真实子进程或写真实 `docs/verify/gate-runs.json`**——只运行 `--list`（纯只读列出候选）和 `python tools/test_evidence_runner.py`（在临时目录用 fake runner 模拟退出码 0/1/超时三种情况测试 `gate-runs.json` 写入格式与合并保留逻辑）。

## 交付 B：`tools/test_evidence_runner.py`（纯 Python 测试 ≥ 20 断言）
- 用临时目录复制一份你读取的真实 `gate-runs.json` 结构副本作为起点：fake runner 返回 `exit_code=0` → 断言写入后的 JSON 被 **`tools/check-prd-coverage.py` 里的同款判定逻辑读取验证能通过**（直接 import 或复刻 `check-prd-coverage.py` 里读 `gate-runs.json` 的那段判断函数在测试里验证新记录能被识别为 M0 通过！）；已有其他脚本旧记录完整保留未丢；fake runner 返回非 0 退出码时记录 `exit_code` 如实记录且不被判为通过；fake runner 超时（抛 TimeoutExpired）安全记录为失败退出码且程序不崩；原子写入无 `.tmp` 残留；拒绝 `m0_gate.py` 自身进入 `--only` 白名单；默认无 `--only` 拒绝执行真 runner（通过注入假 runner 断言调用次数 == 0）。

## 契约
写 `CONTRACT-EVIDENCE-RUNNER.md`：用法（`python tools/run_prd_evidence.py --list`、`python tools/run_prd_evidence.py --only verify-a04-badge.py,...` 给 lead 在机器空闲安静时运行）、与 `m0_gate.py` 记录格式的对应字段说明、安全保护说明。commit 你的两个 `.py` 文件，worker_done 简明回报（单测数、`--list` 列出的待补记录脚本数）。目标 30 分钟。
