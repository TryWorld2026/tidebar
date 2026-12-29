# Track 3 任务书：PRD 50 项闭环归属审计 + Pass 3 任务书撰写（纯文档，零 GUI，零源码改动）

你是审计与任务书架构师，在基于 `main` 的独立子工作树中工作。
**严格边界（违反即失败）：**
- **只读**代码、`docs/`、`.collab/`；**绝不修改或新建 `src/**`、`win/**`、`package.blood`、`tools/**` 下的任何文件**（即使发现缺模块，也只把建议代码/接口草案写进 `.collab` 文档里，不写进 `src/`）。
- **绝不启动 `tidebar.exe`、绝不 `taskkill`、绝不运行任何 `tools/verify-*.py` 或 `m0_gate.py`、绝不运行 `blood build` 或全量 `blood test`**（其他 worker 正在用桌面跑像素门禁，CPU 和进程都不能抢）。纯阅读分析，不需要任何编译或 GUI。
- 产出直接写到**主工作树共享绝对路径** `.collab/prd-wave/` 下（见下），**不要在主工作树执行 `git add` / `git commit`**（留给协调者统一提交）。你自己工作树保持 `git status` 干净。

## 必读输入（都在主工作树 `E:/CodingXM/Tidebar/` 下）
- `docs/PRD.md`（**50 个一级 ID 的原始验收标准是最高准绳**）
- `docs/PRD-STATUS.md`（当前登记表：已完成 2、进行中 36、未开始 12）
- `E:/CodingXM/Tidebar/.collab/prd-wave/MENU-IDS.md`（菜单 cmd 唯一登记表）
- `E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-PASS1-RESULT.md` 与 `src/main.blood`（判断 Pass 1 已接线什么）
- 五份已排期但未执行的集成任务书：`E:/CodingXM/Tidebar/.collab/prd-wave/specs/integrate-pass2a.md`、`integrate-pass2b.md`、`integrate-pass2c.md`、`integrate-pass2d.md`、`integrate-pass2e.md`
- 所有相关契约 `E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-*.md`、`docs/verify/M3/`（含 `vol-osd.md` 等 Spike 结论）、`docs/verify/decisions.md`（D-M0-1 / D-M0-2 待用户确认项）。

## 任务一：全量模块归属盘点（找出所有「源码已写但无人接线」的模块）
列出 `src/*.blood` 与 `win/*.cpp` 全部文件清单，逐一核对：
1. 是否已被 `src/main.blood` / `src/bridge.blood` 实际接线（区分「只存在于仓库」与「真正在 `main.blood` 被 import/provide/调用上屏」）；
2. 若未接线，是否已被 Pass 2A–2E 五份任务书明确覆盖（指出在哪份文件哪个小节；只被顺带提名字但正文没有明确接线步骤的，算「覆盖不落实」，归入 Pass 3）；
3. 若 Pass 2 也没明确覆盖，归入 **Pass 3 或独立补缺清单**。

协调者初筛出的重点嫌疑（**必须逐一读源码与 PRD 原文核实，不可照抄我的结论**）：
- **F-03**（联网扩展与自定义额度 URL，默认关、明示权限）：查 `src/ai_usage.blood`、`src/panel_ai.blood` 现状与 PRD F-03 原文。若缺自定义 URL 配置与拉取模型，在报告里给出最小可行接口设计与 Blood 参考片段（纯文档），并说明原生 HTTP 层是否已有可复用实现。
- **X-04**（硬件音量键接管与原生音量 OSD 抑制，中央胶囊音量条）：`win/volkey_hook.cpp` 已在仓库。读它的导出函数与 `docs/verify/M3/vol-osd.md`（或相关 M3 报告）的真实结论！按 Spike 实测结论决定 Pass 3 怎么接（默认开还是默认关、抑制 OSD 成功率、失败降级路径、如何不卡死用户键盘）。测试红线：绝不让测试永久改用户主音量或禁用键盘，若需按键模拟只测 hook 内部逻辑/开关安装卸载，测后恢复。
- **X-10**（壁纸调色板与 Bar 小开关；GitHub 公开贡献 feed 默认关）：查 `win/wallpaper.cpp`、`src/palette.blood` 现状，查仓库是否已有 GitHub contributions 相关代码；读 PRD X-10 原文，判断壁纸调色板部分能接多少、贡献 feed 缺哪层（若需新增轻量原生 HTTP 导出函数，在任务书里给出 C++ 与 Blood bridge 接口草案：仅 HTTPS `api.github.com`、超时 ≤3s、默认关闭、仅在用户显式开启并填公开用户名后请求、失败静默降级；测试用本地文件/mock 不访问外网）。
- **截图涂鸦与历史闭环**：`src/shot_annotate.blood`、`win/shot_burn.cpp`、`src/shot_history.blood` 与现有 `src/panel_shot.blood` / `win/screenshot.cpp` 如何串起来（截图 → 标注预览 → 烧录新 PNG → 入历史 → 可复制；绝不默认覆盖用户原图文件）。给出真实函数签名与 `main.blood` 调用流程。
- **多显示器**：`win/monitors.cpp` 真实导出函数（注意它没有独立 `src/monitors*.blood` 时，bridge 声明该放哪），如何接 bar 定位与全屏避让且**默认单屏行为不变**（不能破坏 `m0_gate` 与 `verify-taskbar` 像素基线）。
- **`ai_accounts.blood`**（多账号用量合并）、**`home_cards_cfg.blood`**（Home 卡片开关模型——核对 Pass 2A 是否会用，确保不重复）、**`privacy_cfg.blood`**、**`notify_rules.blood`**、**`island_order.blood`**、**`steam_dock.blood`**、**`panel_mode.blood`**（X-03 浮动/原地展开）、**`win/vdesk.cpp` 虚拟桌面**、**首启向导 `onboarding.blood` / `panel_onboarding.blood`**（核对 PRD 是否要求、Pass 2D 是否真接）等，逐一确认归属批次。

## 任务二：写出两份主交付物（写到主工作树绝对路径）
### 1. `E:/CodingXM/Tidebar/.collab/prd-wave/PRD-50-COVERAGE-MAP.md`
50 个一级 ID 一行不漏的总表（列：ID | 模块名/PRD 验收核心要求（精简一句） | 当前 PRD-STATUS 状态 | 实际接线责任批次（P1已接 / P2A / P2B / P2C / P2D / P2E / P3 / 需原生补缺 / 需用户决策） | 关键源码文件 | 整行验收测试脚本与证据要求 | 风险/缺口备注）。
表后单列：
- **「需要用户拍板/确认的 PRD 外部项」清单**（例如 `docs/verify/decisions.md` 里 D-M0-1 `HostBackdropBrush` 模糊源、D-M0-2 `SetWindowRgn` 与原 PRD 表述差异，以及任何需要真实硬件/登录态/付费账号才能验收的项），写清每项给用户的一句话选择建议。
- **「源码本身尚缺失、需独立模块开发 worker 先写代码」的清单**（若有）：写出建议新建文件路径、公开函数签名、单测数量目标、预计工作量（这类 worker 不改 `main.blood`，可以与 Pass 2 完全并行！）。

### 2. `E:/CodingXM/Tidebar/.collab/prd-wave/specs/integrate-pass3.md`
一份可以直接喂给全新上下文集成 worker 执行的高质量 Pass 3 任务书，风格与 `integrate-pass2a.md` 一致，必须包含：
- **严格按模块核实的真实 API 签名**：去各 `src/*.blood` 里把真实 `pub fn` 签名、常量名、bridge 模块名（如 `tidebar.bridge_xxx.Native`）**原样复制**进任务书，禁止凭猜测写函数名（历史教训：凭记忆编签名导致集成 worker 反复返工）。
- 接线顺序（小步快跑，每步 `blood check`），`package.blood` `c_sources` 要追加的 `.cpp` 清单（先读每个 `.cpp` 顶部确认它能否独立编译、导出函数名是什么、是否已定义同名符号或与已有 TU 冲突；确认 `win/volkey_hook.cpp` 若含 `WinMain` 或独立 `main` 等特殊点必须标出）。libs 需要追加什么（若有）写清楚。
- `main()` `provide` 链与 `run_app`/`switcher_run` `needs` **只累加嵌套不覆盖前批**的明确清单（提醒读前批 `CONTRACT-PASS*-RESULT.md`）。
- 菜单 cmd 编号建议：先读 `MENU-IDS.md`，只用表中未占用编号，并注明「执行 Pass 3 前协调者需先把建议编号写进 `MENU-IDS.md`」。是否进「面板与工具」要明确，若进则写清子菜单项数由多少变多少、同步哪几个测试脚本。
- 默认行为不破坏 `m0_gate` 19 项像素/尺寸基线的设计（例如非常驻胶囊、非常驻开关默认关，或加开关时默认不影响 bar 静态几何）。
- 实机验收脚本清单、沙箱保护要求、以及「所有 GUI 运行必须包在 `E:/CodingXM/Tidebar/.collab/gui_run.py` 互斥锁内」的规则（锁用法参考 `gui_run.py` 头部 docstring：默认 cwd 为调用时目录，禁止嵌套调用）。

## 完成后
写 `E:/CodingXM/Tidebar/.collab/prd-wave/status/track3-pass3-audit.md`，简述：共盘点多少 `.blood` 模块与多少 `.cpp`、发现几个未排期接线模块、几个需独立补代码的 PRD 缺口、几个需用户拍板项。最终回复用中文简洁总结关键发现。你自己子工作树 `git status` 必须干净（无未跟踪源码/临时文件）。
