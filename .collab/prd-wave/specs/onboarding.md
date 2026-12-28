你是 Tidebar PRD 冲刺的并行子工作树 worker。仓库 Tidebar（Blood 0.0.25 + C++20，MIT）。
铁律：只改/新建你名下的文件；绝不 push、绝不 merge main；**禁止运行 `tidebar.exe`、禁止 Tidebar GUI verify、禁止 `taskkill`**（Integration Pass 1 integrator 正在独占 Tidebar GUI 测试！只允许你自己的独立只读探针 exe 运行且不动鼠标键盘、不抢前台）；绝不修改用户系统状态。验证优先 `blood test -k <你的模块>` 与 `blood check`（全量 `blood test` 跑前注意若收到 CPU 静默广播则暂缓）。你在同一工作树 `C:/Users/18225/orca/workspaces/Tidebar/b4-soak-release`，先 `git status` 确认干净再 `git merge main` 对齐最新 main。
Blood 规则：`let` 可重赋值、无 `let mut`、`mut` 参数、无分号、`while`、顶层 `test`；含 `str` 的 struct 不加 `@derive(Copy)`；字符串跨 FFI 用 `u64 ptr_addr + u64 byte_len` 或 `mut out: [u8]`。共享文件写绝对路径 `E:/CodingXM/Tidebar/.collab/prd-wave/...`。菜单编号分配：不得与「面板与工具」子菜单冲突，你的菜单项放 Dock 顶级菜单（不进「面板与工具」）。

# 任务 A-10 首启：Onboarding 首启向导模型与玻璃面板（`A-10` + blood-bar 首启勾选岛 → 排序行为）
状态文件：`E:/CodingXM/Tidebar/.collab/prd-wave/status/onboarding.md`
契约文件：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-ONBOARDING.md`

## 你的文件（只允许新建这些；不改任何现有文件）
- `src/onboarding.blood`（namespace `tidebar.onboarding`：纯状态机与配置生成模型 + 测试）
- `src/panel_onboarding.blood`（namespace `tidebar.panel_onboarding`：向导面板绘制/命中/点击，测试同文件；建议 `W=560, H=460`，`panel_id = 16` 预留给你，菜单 `cmd = 315` **放在 Dock 顶级菜单（不进「面板与工具」）**，菜单文字建议 `首启向导…`）
共享：`CONTRACT-ONBOARDING.md`、`status/onboarding.md`（绝对路径写主工作树共享目录）。

## 先读
- `docs/PRD.md` 的 `A-10` 行、`F-05`（重播首次欢迎）与 `docs/SMOOTH-PARITY.md` §6 blood-bar 首启行为规格（「首启逐项勾选岛屿→拖拽排序；右键菜单可重开 Onboarding」）；`settings.blood`（`Config` 字段与 `imported` 标志 —— 判断首启条件：`imported == false` 且 `settings.json` 尚不存在，或由设置文件里的独立 `onboarded` 标记，契约写明如何让 integrator 判断是否首启且**不在用户已有配置上弹窗打扰** —— 首启默认只对全新无 `settings.json` 的安装弹出，或菜单手动重开）。
- 当前 Tidebar 岛名（`layout.blood` 里可见的岛：应用岛、时钟、显示桌面按钮、系统信息胶囊，加未来的胶囊/托盘）：定义 5 个可勾选岛选项常量。

## 交付：`src/onboarding.blood`（纯模型，≥ 16 条测试）
- 步骤状态：`STEP_WELCOME=0`（欢迎与隐私说明：默认不联网、权限开关默认关闭）→ `STEP_ISLANDS=1`（勾选要显示的岛：应用/时钟/桌面按钮/系统信息/音乐或托盘占位）→ `STEP_ORDER=2`（调整岛顺序：上移/下移按钮）→ `STEP_TAKEOVER=3`（模式选择：默认「与 Windows 任务栏共存」选中；「替代任务栏」选项显示**安全提示且默认不选**）→ `STEP_DONE=4`（完成，生成应用配置与是否显示完成提示）。
- 纯函数：`state_new() -> Wizard`、`next(mut w)`、`back(mut w)`（边界：welcome 不后退，done 不前进）、`toggle_island(mut w, idx)`（至少保留 1 个岛开启才允许进下一步：`can_next(w) -> bool`，全取消勾选时 `can_next=false` 测试覆盖！）、`move_island(mut w, pos, dir)`（上/下移夹取边界）、`set_mode(mut w, mode)`（mode 1=替代任务栏需要确认二次 flag `confirm_takeover` 才生效，默认 mode 0 共存）；`finish_plan(w) -> Plan`（返回 struct：`show_clock, show_apps, show_desk, show_sys` bool/int、`order: Vec<i32>` 岛顺序数组、`taskbar_mode`（默认强制 0 共存除非明确勾选并确认）、`privacy_offline: i32` 默认 1 本地优先离线）——全部字段带默认值，简单纯 struct（bool/i32 可 `@derive(Copy)` 但含 `Vec` 不加 Copy）。
- JSON 持久化 `wizard_done_json(done: bool, lang: i32) -> str` 或简单标记字符串保存（供 `%APPDATA%\Tidebar\onboarding.json` 或写进 settings.json）。

## 交付：`src/panel_onboarding.blood`（Smooth 质感玻璃向导卡片）
- 纯绘制 `draw(px, py, p, w: tidebar.onboarding.Wizard)`（只调 `tidebar.draw` 需要的 `bridge.Win`+`std.mem.Arena`）+ `hit(x, y, w) -> i32` + `click(id, mut w) -> i32`（内部调用 `toggle_island`/`move_island`/`next`/`back` 等状态机函数；返回给宿主的完成信号 `OB_FINISHED=100` 当点击「完成」且状态进入 DONE 时触发；其它返回 0 继续）。
- 视觉：顶部步骤进度条（4 个圆点或细条当前步 accent 点亮）、步骤标题 `18pt semibold p.text` + 副说明 `12pt p.dim`、居中卡片列表（勾选框圆角小方块打勾 `✓` 或矢量勾）、底部「上一步」「下一步/完成（accent 实心主按钮，不可用时 `well_bg` 淡灰禁用态）」；在 `STEP_ISLANDS` 画 5 行岛开关行，`STEP_ORDER` 画当前勾选岛排序列表（每行右侧 `↑`/`↓` 小按钮），`STEP_TAKEOVER` 画两张选项卡（「共存模式（推荐）」默认选中 accent 细边，「替代任务栏」带说明「需谨慎、随时可恢复」，选中替代时显示一行 `p.dim` 安全提示与确认勾选框）。所有形状中心在 `[0,W]×[0,H]` 内、按钮不重叠。
- ≥ 12 条测试：几何与 hit 对齐、各步骤点击流转、不可后退边界、全取消禁下一步、排序边界与顺序结果、替代模式默认拒绝需确认、完成返回 `OB_FINISHED` 且 `finish_plan` 反映勾选结果。

## 契约
写 integrator 接线片段：①`panel_id = 16` 与菜单 cmd 315（加在 `win/comp_host.cpp` 顶级菜单 `AppendMenuW(m, MF_STRING, 315, L"首启向导…");`——**不要**放「面板与工具」子菜单，跑 `verify-panels.py` 确认不受影响）；②`main.blood` 持有 `let wiz = tidebar.onboarding.state_new()`，`panel_id == 16` 打开/`pan_vis == 16` 绘制/点击分支（点击返回 `OB_FINISHED` 时按 `finish_plan(w)` 把 `show_clock/show_apps/show_desk/show_sys` 等应用到 live 变量并调现有 `persist` + 关闭面板，且只落盘本地配置绝不自动开启隐藏任务栏）；③首启自动弹出逻辑（仅当 `settings.json` 原本不存在且环境变量 `TIDEBAR_NO_ONBOARD != "1"` 时，启动第一次循环打开 panel 16；注意 `TIDEBAR_TEST_KEYS` 或 verify 脚本用 `--reset` 启动时若会弹首启向导导致 `verify-panels.py` 失败！**强烈建议首启自动弹窗仅在非 `--reset` 且无 `TIDEBAR_NO_ONBOARD` 环境变量时触发**，或者默认只提供手动菜单「首启向导…」+ 配置项，在契约说明防测试干扰的处理，确保 `verify-panels`/`verify-taskbar` 永不因意外弹窗失败）。在仓库外临时副本跑 `blood check` 验证补丁可编译。commit 你的两个新文件，worker_done 简明回报。目标 35 分钟。
