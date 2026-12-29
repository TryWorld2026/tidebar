# Pass 4 最终验收、Smooth 质感走查与展示/README 冲刺（全新上下文独占 worker）

你是 Tidebar PRD 冲刺的**最终验收与质感打磨 worker**。所有功能集成批次（Pass 1、2A–2E、3A、3B）均已由协调者合并进你工作树的基线 `main`。协调者给你**独占运行窗口**（不会有其它 worker 跑 GUI 或编译）。你的目标：① 用真实全量门禁与逐行核销把 `PRD-STATUS.md` 调到最诚实、最完整的状态；② 走查全部已上线面板的视觉质感并修掉明显的错位/塑料感/重叠问题；③ 生成最新高清展示画廊与 GIF、刷新中英 README。

## 第一步：阅读与盘点
1. `E:/CodingXM/Tidebar/docs/PRD.md`（50 个一级 ID 与验收列——最高准绳）、`docs/PRD-STATUS.md`、`docs/SMOOTH-PARITY.md`、`docs/QUALITY-TOKENS.md`（Smooth 代码级 token）、`docs/verify/decisions.md`、`E:/CodingXM/Tidebar/.collab/prd-wave/DECISIONS-APPLIED.md`、`E:/CodingXM/Tidebar/.collab/prd-wave/PRD-ROW-AUDIT.md` 以及 `.collab/prd-wave/CONTRACT-PASS*-RESULT.md`（最新几批结果契约，了解已上线功能与已知缺口）。
2. 运行 `python tools/check_prd_gates.py` 看当前形式证据缺口；运行 `python tools/run_prd_evidence.py --list` 看哪些 `.py` 测试脚本还没有最近 M0 exit=0 记录。

## 任务 A：视觉质感走查（对标 Smooth，拒绝塑料感）
在 `gui_run.py` 锁内分批启动 `tidebar.exe`（所有测试配置用沙箱+真实 `%APPDATA%\Tidebar`/`%LOCALAPPDATA%\Tidebar` 完整备份恢复双保险），截取**每一个已上线面板/胶囊状态的高清实机截图**到临时走查目录 `D:/18225/Temp/p4-review/`（然后用 Read 工具**逐张亲眼查看图片**，不要只看测试 PASS！）：
- 必看清单：Bar 三预设（liquid/calm/blood）静息与悬停（深/浅色各看一组）；开始菜单（Pinned/Recent/搜索态）；快捷设置（第 1 页胶囊滑条与第 2 页扩展磁贴）；剪贴板双栏（含色块/图片/详情）；Home（首屏、切标签、附加卡子页、卡片开关）；日历月视图；Stash；计时器；媒体；AI 用量；系统托盘；通知中心；音频混音器；系统详情 Top 进程；屏幕时间；Wi-Fi；设置面板（原有页与扩展 AI/隐私页）；截图与截图历史；壁纸面板；天气面板（本地 fixture 注入数据后的完整态，不能只看默认关空态）；中央 Pill 各事件卡（验证码用假码 `482913`、计时、Agents 提示——用假项目名）；Alt+Tab 覆盖层；首启向导（手动 cmd 打开）。
- 对照 Smooth 质感 token 检查：卡片底色是否死白/死黑塑料块、rim 高光是否过亮（暗色应克制在 ~1px 8.6%–16% 渐变，不是亮白框）、圆角是否一致、文字对比度与层级（主/次/弱字）、内边距与对齐、按钮 hover 态、空态文案、矢量图标是否清晰手绘感而非粗糙方框、弹窗是否超出屏幕工作区或被裁切、多语言长文案是否溢出。
- **发现明确的视觉缺陷**（重叠、裁切、文字看不清、对比度翻车、元素跑出面板外、图标畸形等）：在对应的 `src/panel_*.blood` 绘制函数内做**精准视觉修复**（不改动面板对外 `W`/`H`/尺寸契约，除非同步更新所有相关 verify 脚本并证明合理；不改 `m0_gate` 默认 bar 静态几何与像素基线，修完每个面板跑它的 `blood test -k` 与对应 `verify` 确认全绿）。不要为改风格而大重构。

## 任务 B：全量证据补跑与 50 行严格核销
1. 全部代码定稿后跑非 GUI 门禁（确保无 GUI 锁竞争时）：`blood check`、`blood test`（记录精确 `picked/passed` 数字）、`blood build -o dist/tidebar.exe`、PE 导入检查（由 `m0_gate` 覆盖）、`python tools/check-license.py`、`python tools/check-prd-coverage.py`、`python tools/test_evidence_runner.py`。
2. 在 `E:/CodingXM/Tidebar/.collab/gui_run.py` 锁内跑官方 M0：`PYTHONUTF8=1 python E:/CodingXM/Tidebar/.collab/gui_run.py --owner pass4 -- python tools/run_quiet_gate.py` → **必须 19/19 通过**（若某单项偶发失败，先读日志定位，环境干扰可在确认根因后锁内重跑并在报告如实写明，绝不删断言）。
3. 补记所有 PRD 验证脚本的最新 M0 记录：对 `python tools/run_prd_evidence.py --list` 列出的脚本，以及 PRD-STATUS 测试列里列出的新 `tools/verify-pass*.py` 脚本，分批在锁内用 `run_prd_evidence.py --only ...` 跑（**每批都在 `gui_run.py` 锁内**，`--kill-existing` 只在锁内用）。串行不并发，每个脚本若真实功能 bug 失败就修复后重跑；若是过时菜单项数/尺寸断言（例如菜单项数未同步）先核对实际行为正确后修正测试期望并说明。目标：`--list` 最终为 0（或唯一剩下项有明确诚实原因写入报告），`gate-runs.json` 记录对应当前代码。
4. **逐行核销 `docs/PRD-STATUS.md` 50 行**（每行恰好一个 ID）：
   - `已完成`：必须**同时**满足：① `PRD.md` 该行验收列的功能要求确实全部实现并经实机/自动化验证（对照契约与测试脚本断言，不是靠猜）；② 代码文件存在；③ 测试脚本在最近 M0 运行 `exit=0` 且记录在 `docs/verify/gate-runs.json`（或 `blood test` 仅在规则允许时——注意 `check-prd-coverage.py` 规则对 `已完成` 的口径，运行它以工具判准为准）；④ 截图/日志证据真实非空且已 git 跟踪（`.log` 被忽略的 `git add -f`）。
   - `受限交付`：因 M3 Spike 实测硬件/系统限制（例如托盘右键像素、音量键 OSD 抑制不可判定、亮度 DDC/CI 不可用等）或需用户外部决策/账号/硬件环境（多屏/电池/多显示器架构 U-07、全屏截图遮罩 U-10、真实卸载/隐藏任务栏演练）导致只能受限交付的行，状态可标 `受限交付`（**取值只允许 `未开始`/`进行中`/`Spike 待定`/`已完成`/`受限交付`**），备注写清已完成部分、受限原因与证据。`Spike 待定` 一般不再使用。
   - `进行中` / `未开始`：剩余确有功能未完成的行保持真实状态并写清具体剩余子项，绝不为凑数虚标 `已完成`。
   - 修正所有残留错误备注（如配置文件名 `config.json` → `settings.json` 口径说明、B-04/F-03 描述正确性）。
   - 改完跑 `python tools/check-prd-coverage.py` 与 `python tools/check_prd_gates.py` 必须 **PASS**。

## 任务 C：展示画廊、GIF 与 README 刷新（冲击高 star 门面）
1. 先看 `tools/capture-showcase.py` 与 `docs/`、`README.md`、`README.zh-CN.md` 现有图片引用路径（通常在 `docs/showcase/` 或 `design/`——以 README 实际引用为准）。在不破坏脚本原有隔离/恢复逻辑的前提下运行或扩展展示采集（**必须保留**：隔离 `APPDATA`/`LOCALAPPDATA`、真实桌面壁纸备份恢复、剪贴板/进程恢复、桌面安静）。若 `capture-showcase.py` 有场景因新 UI 改变失败，阅读脚本并合理更新场景点击坐标/菜单路径为当前真实 UI（不可伪造截图——必须真实窗口实拍）。所有采集在 `gui_run.py` 锁内运行（或若采集脚本自己管理窗口，确保包在锁内且注意 `gui_run.py` 不会最小化采集脚本新开的窗口——确认采集脚本只在启动后开新窗口，快照隔离不会误伤它们）。
2. 生成/更新：
   - 弹簧面板开合 `panel-spring.gif` 与总览 `tidebar-showcase.gif`（多帧真实弹簧中间态，别做成两帧跳变 PPT）；
   - 新增 **6–10 张高清画廊图**（例如：Home+日历组合、中央胶囊验证码/通知事件、剪贴板双栏、Stash 暂存架、音频混音+快捷面板、天气与截图涂鸦、设置中心扩展页）放在 README 引用的图库目录（如 `docs/showcase/`），挑视觉最干净的帧（避开鼠标光标挡住文字、避开沙箱假路径暴露个人用户名——沙箱路径用中性目录名如 `Demo`/`TidebarDemo`）。
   - **亲自用 Read 工具逐张查看最终放进 README 的每一张 GIF/PNG**，确认清晰、无错位、无个人敏感信息、无测试失败弹窗。
3. 重写/刷新 `README.md` 与 `README.zh-CN.md`：
   - 真实准确的特性清单（把现在真正接线上屏的新功能加进去：日历 `.ics`、原生中文输入、Stash、音频混音、中央胶囊与验证码、开始菜单自定义/UWP/搜索键盘矩阵、系统详情/屏幕时间/天气/壁纸/设置扩展页、UIA 无障碍与虚拟桌面、隐私总闸等——按实际接线结果写，没接的不吹）；
   - 真实验证数字（`blood test` 精确通过数、`m0_gate` 19/19、补记脚本数）与诚实路线图/已知限制（指向 `docs/PRD-STATUS.md`、`docs/verify/decisions.md`）；
   - 保持 MIT 与第三方致谢准确（Smooth MIT/Apache-2.0 `motion/shapes/compose` 思路署名，blood-bar GPL-3.0-only 仅行为规格参考未复制代码）；
   - 用脚本校验 README 中所有本地相对图片/文档链接 100% 存在。
4. 更新 `docs/SMOOTH-PARITY.md` 与 `docs/verify/decisions.md`（记录视觉走查修了哪些细节）。

## 交付
- 所有改动 commit 到你自己的分支，`git status` 干净（新增 `.png`/`.gif` 确保未被 ignore；被忽略但登记的 `.log` 用 `git add -f`）。**不 push、不 merge main、不开 PR**。
- 写 `E:/CodingXM/Tidebar/.collab/prd-wave/status/pass4-final.md` 与主工作树 `E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-PASS4-FINAL.md`：最终 `blood test` 数、`m0_gate` 19/19、补记脚本通过总数、PRD 最终五种状态各多少个及 ID 清单、视觉修复清单、README 画廊文件清单与自检结果、遗留需用户决策项汇总。
