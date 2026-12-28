# S3 — 搜索词义快捷 / 电源确认模型 / 安全卸载匹配

工作树：`C:/Users/18225/orca/workspaces/Tidebar/s3-shortcuts`（分支 `TryWorld2026/s3-shortcuts`，基线 `7886c88`）
单写文件：`src/shortcuts.blood`（`namespace tidebar.shortcuts`）
契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-S3-SHORTCUTS.md`

## 状态：完成（2026-12-29 02:54）— commit `a481bb1206970753b8489c4817a1194c384c52fd`

提交仅 `src/shortcuts.blood`（1544 行）；未 push、未 merge main。分支 `TryWorld2026/s3-shortcuts`。

- [x] `src/shortcuts.blood` 完成（约 1544 行；纯逻辑，无 `needs`/extern，绝不执行任何系统动作）
  - 词义快捷 `parse` / `append_to_results`：timer（`timer/计时/计时器`，`10`/`5m`/`90s`/`1h 30m` 等，默认分钟，>0 且 ≤24h）、focus（`focus/专注`，默认 25，1..=180）、web（`yt/youtube`、`gh/github`、`wiki/wikipedia`→zh.wikipedia、`maps`、`b/bd/baidu`；`url_encode` RFC 3986 大写 `%XX`，「咖啡」→ `%E5%92%96%E5%95%A1`）、power（整词中英映射 + `power/电源` 5 项）、非法参数 → `KIND_TIP` 格式提示、非命令词 → 空 Vec
  - 新 kind：`KIND_TIMER=8`、`KIND_FOCUS=9`、`KIND_WEB=10`、`KIND_POWER=11`、`KIND_TIP=12`（自动被 `panel_start` 识别为特殊行，已测）
  - 电源目录：`PW_LOCK=1..PW_SIGNOUT=5`，仅锁屏 `needs_confirm=false`；`confirm_title`、`shell_target`（惰性串）、`bridge_op`；`ConfirmState` + `request/confirm/cancel/remaining_ms/pending_title`（5 s 超时边界 5000 有效 / 5001 失效，一次性消费，时钟倒退作废）
  - 卸载匹配：`InstalledApp` / `SteamApp` / `UninstallPlan`；`normalize_name`（版本/架构装饰剥离，保留中文）、`names_related`（整词前缀）、歧义拒绝（Git vs Git Bash）、图标目录证据、`folder_shared` 共享目录不作证据、Steam `steam://uninstall/<appid>`、兜底 `ms-settings:appsfeatures`、`confirm_text` 用条目正式名；纯数据永不自动执行
- [x] `blood check` → `ok: check`
- [x] `blood test -k shortcuts` → `listed=0 picked=26 executed=26 passed=26 failed=0 skipped=0 refused=0`（本模块 25 条 + hotkeys 1 条）
- [x] 全量 `blood test` → `ok listed=0 picked=507 executed=507 passed=507 failed=0 skipped=0 refused=0`（2026-12-29 02:53，8 个 worker 并行编译下跑完）
- [x] 契约 `CONTRACT-S3-SHORTCUTS.md`：包含 `src/power_bridge.blood` 全文、`win/power.cpp` 全文（`clang-22 --target=x86_64-w64-windows-gnu -std=c++20 -fsyntax-only -Wall -Wextra` 零告警）、`package.blood` 一行、`win/comp_host.cpp` Dock「电源」子菜单（**cmd 350–354**，因 292–309 已归 Hub、310–313 已分配；任务文本举例的 305–307 与 BOARD 冲突故避开）、`main.blood` 全套精确补丁（provide 链 / run_app needs / `sm_activate` 全文 / 4 处 `append_to_results` / 2 处调用 / cmd 350–354 处理）、`panel_start` 可选标签+图标补丁、`ConfirmState` 非阻塞备选片段、Wave B 卸载接线
- [x] **接线补丁已在工作树外隔离副本实测**：`.../chat-scratch/.../s3-verify` 按契约贴入 `power_bridge.blood` + `main.blood` 全部补丁 + `panel_start` 补丁后 `blood check` → `ok: check`（同步最新 `shortcuts.blood` 后复测仍 `ok: check`）

## 关键设计决定

- 不新增 `panel_id` / `surface`；不修改共享文件；电源确认本次接线用原生 `MessageBoxW`（OK/Cancel，默认取消，`MB_DEFBUTTON2`），最稳且无自绘面板；`ConfirmState` 仍完整交付并测试，供 integrator 改为非阻塞确认条（契约 §6 片段）。
- `win/power.cpp` 走 Win32 直调：`LockWorkStation()` / `SetSuspendState(FALSE,FALSE,FALSE)` / `ExitWindowsEx`（启用 `SE_SHUTDOWN_NAME` 特权）；`tb_uninstall_run` 用 `CreateProcessW` 直接启动注册表卸载串（不经 `cmd.exe`）。
- Dock 菜单「电源」为独立顶级子菜单，放在「打开设置文件夹 / 退出」旁，不进「面板与工具」。

## 测试清单（25 条 `shortcuts …`）

url encoding；timer aliases；duration parser；timer invalid hint；focus default/custom/invalid；web engines；web missing term hint；non-command empty；power catalog；power shell targets；power query mapping；confirm state machine；confirm dialog titles；append_to_results（含 panel_start 集成断言）；normalize_name；folder/dir helpers；uninstall unique display name；Git vs Git Bash ambiguous；icon dir evidence；empty uninstall fallback；missing match fallback；Steam + duplicate；app-over-steam + shared folder；pure data/never auto execute；case-insensitive keywords。
