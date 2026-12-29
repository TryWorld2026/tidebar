# Track 2 任务书：PRD 正式 M0 证据补跑 + 50 行台账审计（不改任何源码）

你是证据与台账 worker，在基于 `main` 的独立子工作树中工作。
**铁律：绝不修改 `src/**`、`win/**`、`package.blood`、`tools/**` 任何文件；绝不修改 `docs/PRD-STATUS.md`（留给协调者统一合并）。** 你的代码改动权限仅限：运行 `tools/run_prd_evidence.py` 产生的 `docs/verify/**` 日志、截图和 `gate-runs.json`，以及你自己的新报告。

## 背景
`docs/PRD-STATUS.md` 里大量行因为缺「测试脚本在最近一次 M0 gate-run 退出码为 0 的记录（登记在 `docs/verify/gate-runs.json`）」而无法转 `已完成`。`tools/run_prd_evidence.py` 就是专门补跑并严格按 `m0_gate.py` 格式写入 `gate-runs.json` 的工具（79/79 单测已验证）。注意 `m0_gate.py` 本体已被防递归硬拒绝，不在 `--only` 白名单里。

## GUI 互斥锁铁律（最高优先级）
全机器有多个 worker 共享同一个桌面，严禁在锁外启动 `tidebar.exe` 或在锁外 `taskkill /IM tidebar.exe`。
`tools/run_prd_evidence.py` 会在内部自行做窗口最小化与进程清理，因此**每一批补跑都必须包在共享锁里调用**（在**你自己工作树根目录**执行；`gui_run.py` 自带 0.2s 全程看门狗，不会被 Orca 聊天弹窗顶掉最小化）：

```
PYTHONUTF8=1 python E:/CodingXM/Tidebar/.collab/gui_run.py --owner track2-evidence --cwd <你的工作树绝对路径> -- python tools/run_prd_evidence.py --root <你的工作树绝对路径> --kill-existing --timeout-s 900 --out <你的工作树绝对路径>/docs/verify/gate-runs.json --only <逗号分隔脚本列表>
```

- **绝不要嵌套 `gui_run.py`**（不会死锁外层，因为 `run_prd_evidence.py` 本身不加锁，是安全的）。
- 进入 `gui_run.py` 锁后，机器上只会有你自己的 `tidebar.exe`，`--kill-existing` 清理自身前一批残留是安全的。
- `blood test` / 纯 Python 单测不需要锁，但不要在别人 GUI 锁存在时跑重型编译。

## 执行步骤
1. 先 `git log -1 --oneline` 记录基线。运行 `PYTHONUTF8=1 python tools/run_prd_evidence.py --list` 获取当前真实缺登记的候选脚本清单（上次为 9 个：`verify-panel-motion.py`、`verify-startmenu.py`、`verify-prd-p1.py`、`verify-panels.py`、`verify-notify.py`、`verify-wave2-panels.py`、`verify-switcher.py`、`verify-tray.py`、`verify-audio.py`，**以你实际 `--list` 输出为准**）。
2. 先跑一次 `--dry-run --only ...`（不需要 GUI 锁）确认解析与白名单计划完全匹配。
3. 分 3–4 小批（例如把菜单/面板类 `verify-startmenu.py`、`verify-panels.py` 分开单独成批，其余按相似性 2 个一组）在 `gui_run.py` 锁内依次真跑。**每跑完一批立即记录结果**（退出码、脚本耗时、写入 `gate-runs.json` 的 `exit_code`），再跑下一批，避免一次批处理超时丢掉整批上下文。
4. 若某脚本返回非 0：
   - **绝不篡改退出码、不伪造日志、不改 `gate-runs.json` 里的 `exit_code`、不改 `tools/` 测试脚本断言。**
   - 读取它的 `.log` 尾部与关键报错，判断根因（如：与 Pass 1 新菜单 12 项或尺寸不符的断言过时、脚本自身超时、还是真实接线 bug、还是被环境干扰）。把证据原文行写进报告。
   - 若判断为偶发环境干扰（非代码/断言问题），可在 `gui_run.py` 锁内对该单个脚本重跑一次（工具会覆盖该脚本最新记录，`m0_gate` 取 `_latest_record`）；报告里必须如实写明「重跑过、初跑失败原因、重跑结果」。
5. 证据落库检查：
   - `docs/verify/m2/verify-notify.log` 和 `docs/verify/m2/verify-tray.log` 会被 `.gitignore` 的 `*.log` 忽略：用 `git add -f` 把它们加入提交，确保 fresh clone 后 `check-prd-coverage.py` 也能找到证据。
   - 运行 `PYTHONUTF8=1 python tools/check_prd_gates.py`（它会刷新 `docs/verify/prd-gate-audit.json`，可一起提交）和 `PYTHONUTF8=1 python tools/check-prd-coverage.py`，记录完整输出。
6. 写两份审计文档（写到**主工作树绝对路径**共享目录）：
   - `E:/CodingXM/Tidebar/.collab/prd-wave/PRD-ROW-AUDIT.md`：
     a) 基于最新 `check_prd_gates.py` 与 `gate-runs.json`，列出当前**已具备「代码文件存在 + 测试脚本登记 M0 exit=0 + 证据非空」形式要件**的 PRD 行（ID + 对应测试脚本 + 证据文件），同时注明「形式要件齐备不等于整行功能验收全过，仍需对照 `docs/PRD.md` 验收列」。
     b) 把 50 行里所有「代码位置」写「未建」的行逐一核查：用文件搜索（`Glob`/`Grep`）找出仓库里其实已存在的相关 `src/*.blood` / `win/*.cpp` 模块，并检查 `src/main.blood` 里是否已 import/调用（区分「代码已存在但未接线」和「真的完全没写」），列成表格。
   - `E:/CodingXM/Tidebar/.collab/prd-wave/status/track2-evidence.md`：每脚本执行结果汇总表、失败原因与重跑说明、各耗时、commit hash。
7. 提交与纪律：把 `docs/verify/**`（含 `git add -f` 的两个 m2 日志与新生成的 png/log/json）commit 到你自己分支；`git status` 保持干净（不要提交 `docs/PRD-STATUS.md` 的任何改动——你本来就不该改它）。**不 push、不开 PR、不 merge main**。
