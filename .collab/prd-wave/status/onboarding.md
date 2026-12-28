# Onboarding status — A-10 首启向导模型与玻璃面板

状态：**实现、单测与临时副本集成补丁验证完成**（2026-12-29）；未运行 `tidebar.exe` / GUI verify。
分支：`TryWorld2026/b4-soak-release`（`git merge main` 到 `f3f3eb7`；提交 `1691991`）。
契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-ONBOARDING.md`

## 交付文件（仅 2 个新文件；未改任何现有文件）
- `src/onboarding.blood` — `namespace tidebar.onboarding`，纯状态机模型（17 条测试）：
  - 5 步：`STEP_WELCOME/ISLANDS/ORDER/TAKEOVER/DONE`；`state_new/next/back/can_next/toggle_island/move_island/set_mode/set_confirm_takeover/toggle_confirm_takeover/finish_plan/wizard_done_json/auto_open_allowed`；
  - 5 个岛：`ISLE_APPS/CLOCK/DESK/SYS/EXTRA`（默认前 4 开、占位 EXTRA 关；`island_label/desc/config_key`；`apps/clock/show_desk/sys` 映射）；
  - 安全默认：共存模式、`privacy_offline=1`；全取消禁下一步；替代模式需 `confirm_takeover` 二次确认，`finish_plan.taskbar_mode` 未确认强制 0；`order` 独立拷贝；
  - 首启策略 `auto_open_allowed(settings_json_exists, reset_flag, env_no_onboard)`：仅全新无 `settings.json` + 非 `--reset` + 非 `TIDEBAR_NO_ONBOARD=1` 才自动弹出；
  - `wizard_done_json(done, lang)` = `{"version":1,"onboarded":true|false,"lang":N}`。
- `src/panel_onboarding.blood` — `namespace tidebar.panel_onboarding`，560×460 Smooth 质感向导面板（13 条测试）：
  - `draw(px,py,p,wiz)` / `hit(x,y,wiz)` / `click(id, mut wiz)`；`OB_FINISHED=100`；
  - 进度 4 胶囊 + 18pt 标题/12pt 副说明 + 底部「上一步」「下一步/完成」（不可用 well 灰禁用态；Palette 无 well_bg 用淡 tint 等价）；
  - WELCOME 3 信息卡；ISLANDS 5 行勾选（全关禁用+提示）；ORDER 序号+↑/↓；TAKEOVER 共存在/替代卡（推荐/需谨慎）+ 安全提示两行 + 二次确认勾选；DONE ✓ 徽章+摘要；
  - id 表：BACK=10 NEXT=11 ISLAND=20..24 UP=30..34 DOWN=40..44 MODE_COEXIST=50 MODE_REPLACE=51 CONFIRM=52 OB_FINISHED=100；几何互不重叠、hit 与 draw 对齐。

## 验证记录
- `blood test -k onboarding` → `passed=30 failed=0`（onboarding 17 + panel_onboarding 13）
- `blood check`（工作树）→ `ok: check`
- 仓库外临时副本 `D:/18225/Temp/tb-onboard-patch`（src+win+package.blood）套用契约 §3 补丁（comp_host.cpp cmd 315 顶级菜单 + main.blood 首启判定/状态/cmd 315/panel_id 16 点击 + persist + onboarding.json/pan_vis 16 绘制）→ **`blood check` = `ok: check`**；期间发现 `persist` 的 `xoff` 需 `.to_i32()` 已写入契约；临时副本已删。
- 未运行 `tidebar.exe` / GUI verify。

## 关键决策 / 给 integrator
- `panel_id = 16`、菜单 `cmd = 315`「首启向导…」放在 Dock **顶级**菜单（`AppendMenuW(m, MF_STRING, 315, ...)`），不进「面板与工具」→ `verify-panels/startmenu` 的 11 项子菜单断言不受影响。
- 首启自动弹窗严格限制：无 `settings.json` && 非 `--reset` && 无 `TIDEBAR_NO_ONBOARD=1` → `verify-panels`/`verify-taskbar` 永不因意外向导失败；其它清配置采集脚本请设 `TIDEBAR_NO_ONBOARD=1`。
- 向导完成时宿主应用 `finish_plan` 的 4 个 `show_*` 到 live 变量并调用现有 `persist` + 写可选 `%APPDATA%\Tidebar\onboarding.json`；`taskbar_mode=REPLACE` 仅记录意图、强制 `task_mode=0`，真正替代仍走既有「安全与任务栏」确认（recovery.json + 守护进程），绝不在向导里直接隐藏任务栏。
- 设置 › 通用 › 重播首次欢迎：`wiz = tidebar.onboarding.state_new()` 后走同一打开 panel 16 逻辑；右键菜单 cmd 315 随时重开。
- 三模式（共存/替代/试用）仍由既有「安全与任务栏」子菜单与 `--trial` 承载；本向导为 5 步「欢迎/选岛/排序/共存默认·替代需确认/完成」，未新增试用分钟 UI。

## 待办（integrator / lead）
1. 按 `CONTRACT-ONBOARDING.md §3` 六处补丁接线（comp_host.cpp 1 处 + main.blood 5 处）；接线后 `blood check` + `blood test -k onboarding`/全量 `blood test`。
2. 实机：全新清理 `%APPDATA%\Tidebar` 后不带 `--reset` 启动应弹 560×460 向导；`--reset` 或 `TIDEBAR_NO_ONBOARD=1` 不弹；右键菜单「首启向导…」可重开；取消所有岛时「下一步」禁用；选替代未勾确认时「完成」禁用；完成后 settings.json 反映所选岛并出现 `onboarding.json`；`verify-panels.py` / `verify-startmenu.py` 回归不受影响。
