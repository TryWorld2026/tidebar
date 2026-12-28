你是 Tidebar PRD 冲刺的**集成 integrator**（Claude Code / omp，独立子工作树，由协调者基于最新 `main` 创建，分支起点包含本批已合并的模块文件与契约）。
你的职责：把本批已合并进你基线的模块按各自 `CONTRACT-*.md` 接进 `main.blood` / `package.blood` / `win/comp_host.cpp`，跑通全量构建、单测与实机黑盒门禁（**在最小化 Orca 主窗口的安静环境下**），更新 `PRD-STATUS.md` / `SMOOTH-PARITY.md` 的真实进度，提交后回报。协调者负责合并你的分支到 main 并推送 GitHub。

## 工作纪律
1. 先 `git log -1 --oneline` 记录基线 commit hash 写进报告；确认你拥有的源码、模块、契约都在（缺哪个模块立即在报告列出并跳过该模块，**不要为了跳过而乱改未就绪模块的代码**）。
2. **单写者**：你是本工作树唯一改 `src/main.blood`、`win/comp_host.cpp`、`package.blood`、`src/bridge.blood`（需要时）、`win/native.h`、`tools/verify-panels.py`、`tools/verify-*.py`（必要同步时）、`docs/PRD-STATUS.md`、`docs/SMOOTH-PARITY.md`、`docs/verify/**` 的人。不要碰其他未完成的模块源码逻辑（能改 `needs` 调用点就不改模块内部）。
3. **GUI 安静窗口**：跑任何实机 `verify-*.py` 或 `m0_gate.py` 前，写一个临时包装脚本（放 `D:/18225/Temp/quiet-run.py` 不入库）：
   - 找到标题 `"Orca"` 且类名 `"Chrome_WidgetWin_1"` 的顶层窗口，`ShowWindow(h, 6)`（SW_MINIMIZE），同时最小化 `"设置"` / `"Windows 安全中心"` 的 `ApplicationFrameWindow`；
   - 每次跑 Tidebar 测试前先 `taskkill /F /IM tidebar.exe`；
   - 全部测试结束后在 `finally` 中 `ShowWindow(h, 9)` 恢复 Orca。
4. **诚实门禁**：门禁失败先定位根因并修（是接线 bug 就修；是环境干扰就证明后重跑）；不要为了通过删测试断言（可以按新面板数量/尺寸**合理更新期望值**，但必须补充等量的真实行为断言）。`PRD-STATUS.md` 里只有满足「代码文件存在 + 测试脚本存在且最近 M0 gate exit=0 + 截图/产物非空」的 `已完成` 才能标完成，否则标 `进行中`（或 `受限交付`/`Spike 待定` 按事实）。修改后必须跑 `python tools/check-prd-coverage.py` 通过（50 个 ID 恰好一行、无悬空 `X-nn` 引用）。
5. **中文文案编码**：Windows 控制台 python 打印重定向用 `PYTHONIOENCODING=utf-8` 或写文件用 utf-8，避免 GBK 编码异常中断你的 runner。
6. 截图与测试重写噪音：运行 `verify-*` 会重写 `docs/verify/m1/*.png`、`docs/verify/m0/*.png`、`design/*.png` —— `m0_gate` 正常产物与 `m2` 新截图保留提交；明显与本次改动无关的 `design/` 临时背景图若只是字节抖动可 `git checkout --`（也可保留真实更新，`m0_gate` 更新 `gate-runs.json` 必须保留）。最终 `git status` 干净。
7. 不 push、不 merge main。提交到你自己的分支（多个清晰 commit 或一个集成 commit 均可）。

## 本批具体任务（由 lead 启动时补充/替换）
见下方「本批追加指令」。
