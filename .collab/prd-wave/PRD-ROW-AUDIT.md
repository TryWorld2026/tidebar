# PRD 50 行形式要件与「未建」行核查审计（Track 2）

- 日期：2026-12-29
- 工作树：`C:\Users\18225\orca\workspaces\Tidebar\evidence-track2`（分支 `TryWorld2026/evidence-track2`）
- 基线 commit：`40beec0`（`test(m0): official 19/19 M0 gate evidence, quiet gate runner, evidence runner hardening & Pass 2 specs`）
- 证据提交：`29c6994`（`test(evidence): PRD M0 evidence rerun for 9 verify scripts (Track 2)`；仅动 `docs/verify/**`，未改 `src/**`、`win/**`、`package.blood`、`tools/**`、`docs/PRD-STATUS.md`）
- 数据来源：`docs/PRD-STATUS.md`（未改动）、`docs/verify/gate-runs.json`、`docs/verify/prd-gate-audit.json`（本次用 `tools/check_prd_gates.py` 刷新）、`tools/check-prd-coverage.py`、以及本次补跑日志
- 过程与失败细节见：`E:/CodingXM/Tidebar/.collab/prd-wave/status/track2-evidence.md`

> ⚠️ 口径声明：本审计中的「形式要件齐备」仅指 **代码文件存在 + 登记的 `.py` 测试脚本在 `docs/verify/gate-runs.json` 中最近一次 `suite=="M0"` 且 `exit_code==0` 的记录 + 登记的证据文件真实存在且非空**。
> **形式要件齐备 ≠ 整行功能验收全过**。是否验收通过仍须逐项对照 `docs/PRD.md` 的验收列与 `docs/PRD-STATUS.md` 备注（当前 50 行里 36 行为「进行中」的切片交付，仅 2 行为「已完成」）。

---

## 0. 本次补跑摘要

| 项 | 结果 |
|---|---|
| `run_prd_evidence.py --list`（补跑前） | 9 个候选（全部 `runnable`）：`verify-panel-motion.py`、`verify-startmenu.py`、`verify-prd-p1.py`、`verify-panels.py`、`verify-notify.py`、`verify-wave2-panels.py`、`verify-switcher.py`、`verify-tray.py`、`verify-audio.py` |
| 本次新登记到 `gate-runs.json` 的键 | 上述 9 个 `tools/verify-*.py`（共 9 条，`suite=M0`、`exit_code=0`） |
| `run_prd_evidence.py --list`（补跑后） | `scripts missing a passing M0 gate run: 0 (runnable: 0)` |
| `check_prd_gates.py` | 50 行；`formal_files_ready: total=30 (已完成=2, 进行中=28)`；`m0 compliant 2/2`；`blood-test-only rows (11)` |
| `check-prd-coverage.py` | `[PRD-COVERAGE] PASS`：50 ID 1:1；已完成=2，未开始=12，进行中=36；0 dangling |
| 本次新解锁 gate 的行 | 19 行：A-01、B-01、B-02、B-03、C-02、C-03、C-04、C-06、C-08、D-01、D-02、D-03、E-04、F-01、F-02、F-05、X-07、X-08、X-09 |
| 复核提示 | `verify-panel-motion.py` 前两次（初跑 + 1 次重跑）各 50/51 失败（两个不同的动画时序断言，当时机器 CPU 占用一度 96–100%），第 3 次在负载回落（约 15%）后 51/51 通过并成为 `_latest_record`。三次尝试全部如实记录在 `status/track2-evidence.md`。 |

---

## A. 已具备形式要件的 PRD 行（30 行）

判定规则来自 `tools/check_prd_gates.py`（`formal_files_ready=true`）：
`code_paths` 全部存在 且 `test_py_paths` 全部存在 且 `artifact_paths` 全部非空 且 `gate_runs[*].ok=true`（最近一次 M0 运行 `exit_code==0`；`blood test` 由 `tools/tests/run-blood-tests.py` 登记）。

| ID | 状态 | 登记测试脚本（均已登记 M0 exit=0） | 登记证据文件（均存在且非空） |
|---|---|---|---|
| A-01 | 进行中 | `tools/verify-taskbar.py` `tools/verify-strength.py` `tools/verify-panel-motion.py` | `docs/verify/m0/liquid-rest.png` `docs/verify/m1/s2-blood.png` `docs/verify/m1/s2-light.png` `docs/verify/m1/x02-bar-3islands.png` `docs/verify/m1/a01-strength.png` `docs/verify/m2/panel-spring-open-home-450.png` |
| A-02 | 已完成 | `tools/tests/run-blood-tests.py` `tools/verify-taskbar.py` | `docs/verify/m0/verify-taskbar.log` `docs/verify/m0/m0-gate-results.json` `docs/verify/m2/panel-spring-open-home-90.png` |
| A-04 | 进行中 | `tools/verify-taskbar.py` `tools/verify-a04-badge.py` | `docs/verify/m0/liquid-rest.png` `docs/verify/m1/s2-pinned.png` |
| A-05 | 进行中 | `tools/verify-a05-overflow.py` | `docs/verify/m1/s2-drag-mid.png` `docs/verify/m1/s2-size3.png` `docs/verify/m1/x02-clock-desk.png` `docs/verify/m1/f05-radius-14.png` `docs/verify/m1/x01-ghost-pin.png` `docs/verify/m1/x01-import-pins.png` `docs/verify/m1/a05-overflow-closed.png` `docs/verify/m1/a05-overflow-popup.png` `docs/verify/m1/a05-overflow-single.png` |
| A-06 | 进行中 | `tools/verify-a06.py` | `docs/verify/m1/s2-preview-open.png` `docs/verify/m1/s2-preview-hover.png` `docs/verify/m1/s2-preview-multi.png` `docs/verify/m1/a06-preview.png` `docs/verify/m1/a06-arrange-cascade.png` `docs/verify/m1/a06-arrange-side.png` `docs/verify/m1/a06-arrange-grid.png` `docs/verify/m1/a06-arrange-quadrant.png` `docs/verify/m1/a06-dragout.png` `docs/verify/m1/a06-escape-restore.png` |
| A-07 | 进行中 | `tools/tests/run-blood-tests.py` | `docs/verify/m1/s2-menu-app-full.png` `docs/verify/m1/s2-menu-submenu.png` `docs/verify/m1/s2-menu-preset.png` `docs/verify/m1/s2-menu-light.png` |
| A-09 | 进行中 | `tools/tests/run-blood-tests.py` | `docs/verify/m1/a09-peek-strip.png` `docs/verify/m1/a09-autohide-menu.png` `docs/verify/m1/a09-smart-maximized.png` `docs/verify/m1/a09-top-peek-strip.png` `docs/verify/m1/a09-top-shown.png` `docs/verify/m1/a09-always-shown.png` |
| A-11 | 进行中 | `tools/tests/run-blood-tests.py` | `docs/verify/m1/s2-top.png` `docs/verify/m1/s2-size3.png` |
| B-01 | 进行中 | `tools/verify-startmenu.py` | `docs/verify/m1/startmenu-apps.png` `docs/verify/m1/startmenu-search.png` |
| B-02 | 进行中 | `tools/verify-startmenu.py` `tools/verify-prd-p1.py` | `docs/verify/m1/startmenu-search.png` `docs/verify/m2/p1-start-timer.png` |
| B-03 | 进行中 | `tools/verify-startmenu.py` | `docs/verify/m1/panel-settings.png` |
| C-02 | 进行中 | `tools/verify-panels.py` | `docs/verify/m1/panel-media.png` |
| C-03 | 进行中 | `tools/verify-panels.py` | `docs/verify/m1/panel-timer.png` |
| C-04 | 进行中 | `tools/verify-notify.py` `tools/verify-wave2-panels.py` | `docs/verify/m2/notify-panel.png` `docs/verify/m2/verify-notify.log` |
| C-06 | 进行中 | `tools/verify-panels.py` `tools/verify-wave2-panels.py` | `docs/verify/m2/home-todos.png` `docs/verify/m2/home-clips.png` `docs/verify/m2/panel-spring-open-home-450.png` |
| C-08 | 进行中 | `tools/verify-panels.py` `tools/verify-prd-p1.py` | `docs/verify/m1/panel-clipboard-items.png` `docs/verify/m2/p1-clip-open.png` `docs/verify/m2/p1-clip-pinned.png` |
| D-01 | 进行中 | `tools/verify-switcher.py` | `docs/verify/m1/alt-tab-open.png` `docs/verify/m1/alt-tab-arrow.png` `docs/verify/m1/alt-tab-delete.png` `docs/verify/m1/alt-tab-commit.png` |
| D-02 | 进行中 | `tools/verify-panels.py` `tools/verify-panel-motion.py` `tools/verify-prd-p1.py` | `docs/verify/m1/panel-quick.png` `docs/verify/m2/p1-audio.png` |
| D-03 | 进行中 | `tools/verify-tray.py` `tools/verify-wave2-panels.py` `tools/verify-prd-p1.py` | `docs/verify/m2/tray-panel.png` `docs/verify/m2/verify-tray.log` `docs/verify/m2/p1-tray.png` |
| E-01 | 进行中 | `tools/verify-sysinfo.py` `tools/verify-taskbar.py` | `docs/verify/m1/e01-sysinfo-capsule.png` `docs/verify/m1/e01-sysinfo-ring.png` `docs/verify/m0/verify-sysinfo.log` |
| E-02 | 进行中 | `tools/verify-taskbar.py` | `docs/verify/m0/liquid-rest.png` |
| E-04 | 进行中 | `tools/verify-panels.py` | `docs/verify/m1/panel-shot-select.png` |
| F-01 | 进行中 | `tools/verify-panels.py` | `docs/verify/m1/panel-ai.png` |
| F-02 | 进行中 | `tools/verify-panels.py` | `docs/verify/m1/panel-ai.png` |
| F-04 | 进行中 | `tools/verify-motion.py` `tools/verify-accent.py` `tools/verify-palette.py` | `docs/verify/m0/liquid-rest.png` `docs/verify/m1/s2-blood.png` `docs/verify/m1/s2-light.png` `docs/verify/m1/accent-indigo.png` `docs/verify/m1/accent-amber.png` `docs/verify/m1/accent-windows.png` `docs/verify/m1/accent-wallpaper.png` `docs/verify/m1/accent-picked.png` `docs/verify/m1/accent-custom.png` `docs/verify/m1/accent-teal.png` `docs/verify/m1/f04-wallpaper-palette.png` |
| F-05 | 进行中 | `tools/verify-panels.py` `tools/verify-prd-p1.py` | `docs/verify/m1/panel-settings.png` `docs/verify/m2/p1-settings-strength.png` |
| X-01 | 已完成 | `tools/verify-x01.py` `tools/verify-taskbar.py` | `docs/verify/m0/verify-x01.log` `docs/verify/m1/s2-menu-app-full.png` `docs/verify/m1/s2-menu-submenu.png` `docs/verify/m1/x01-ghost-pin.png` `docs/verify/m1/x01-app-menu-unpin.png` `docs/verify/m1/x01-import-pins.png` `docs/verify/m1/x01-custom-icon.png` `docs/verify/m1/x01-bounce.png` `docs/verify/m1/x01-flash.png` `docs/verify/m1/x01-png-icon.png` `docs/verify/m1/x01-endtask-confirm.png` `docs/verify/m1/x01-properties.png` |
| X-02 | 进行中 | `tools/verify-x02.py` | `docs/verify/m1/x02-bar-3islands.png` `docs/verify/m1/x02-menu-apps-toggle.png` `docs/verify/m1/x02-clock-desk.png` `docs/verify/m1/x02-apps-desk.png` |
| X-07 | 进行中 | `tools/verify-switcher.py` | `docs/verify/m1/alt-tab-open.png` `docs/verify/m1/alt-tab-delete.png` |
| X-09 | 进行中 | `tools/verify-tray.py` `tools/verify-wave2-panels.py` `tools/verify-prd-p1.py` | `docs/verify/m2/tray-panel.png` `docs/verify/m2/p1-tray.png` |

补充说明：

- 30 行中 **只有 A-02、X-01 两行是「已完成」**，且两行均通过 `check_prd_gates.py --strict` 的 `m0_compliant` 规则；其余 28 行状态为「进行中」，形式要件齐备只说明登记链路完整，**不代表整行验收列已全部满足**。
- 依赖本次补跑的 19 行（A-01、B-01/B-02/B-03、C-02/C-03/C-04/C-06/C-08、D-01/D-02/D-03、E-04、F-01/F-02/F-05、X-07/X-08/X-09）在补跑前因至少一个登记脚本缺 M0 通过记录而不满足 `in_gate_runs_passed`；本次 9 条记录写入后全部转绿。
- A-01 / D-02 依赖的 `verify-panel-motion.py` 记录来自第 3 次尝试（前两次 50/51 时序抖动），详见 `status/track2-evidence.md`；若后续在负载下重跑出现 `exit_code!=0`，这两行会重新失去形式要件。
- 未达到形式要件的 20 行：8 行仅缺证据文件且测试列只有 `blood test`（A-03、A-08、A-10、C-01、C-07、E-03、G-03、X-11）；11 行「代码位置=未建」（见 §B）；X-08 代码单元格残留「未建」token（见 §B）。

---

## B. 「代码位置=未建」行逐一核查（11 行 + X-08 残留 token）

核查方法：

1. 用 `docs/PRD.md` 的功能描述 + `docs/PRD-STATUS.md` 状态行确定每个「未建」行对应的能力；
2. 在 `src/*.blood`、`win/*.cpp` 中按文件名、`namespace` 和文件头 `// PRD-ID:` 搜索相关模块；
3. 按 `namespace` 在 `src/main.blood` 中统计引用（`tidebar.<ns>.`），检查 `main()` 的 `provide`/`needs` 链是否包含对应 bridge；
4. 检查 `package.blood` 的 `c_sources` 是否编译对应 `win/*.cpp`，以及 `win/comp_host.cpp` 的 Dock 菜单（`面板与工具` 12 项，`comp_host.cpp:2143-2153`）是否有入口。

判定表（「单测数」= 该文件内 `^test ` 块数量，来自 `blood test` 的纯逻辑测试）：

| ID | 状态 | PRD 能力（摘要） | 已存在相关模块（文件 / 单测数 / 声明 PRD-ID） | `main.blood` / `package.blood` / 菜单接线 | 结论 |
|---|---|---|---|---|---|
| B-04 | 未开始 | 开始菜单应用右键：固定/卸载/打开位置/管理员运行；固定项排序持久化；最近/最常用/推荐开关 | `src/start_sections.blood`（17，B-01/B-02，Pinned/Recent home 模型）；`src/panel_start.blood`（`start_hit2`/`start_draw2`、`ID_PIN_BASE`/`ID_UNINSTALL`、footer 卸载/电源 chip）；`src/uninstall_bridge.blood` + `win/uninstall.cpp`（只读枚举卸载项）；`src/shortcuts.blood`（`app_from_registry`/`plan_uninstall`）；`src/launch_ext_bridge.blood` + `win/launch_ext.cpp`（管理员/打开位置，标注 X-06） | `main.blood` 仅调用旧 `panel_start.draw`（:1019）与 `panel_start.build`（:1703、:2300），**0 处** `start_draw2`/`start_hit2`/`start_sections`；`bridge_uninst` 未 provide；`win/uninstall.cpp`、`win/launch_ext.cpp` 均不在 `package.blood`；`plan_uninstall` 仅被 `src/steam_dock.blood` 测试引用；Dock 菜单无相应右键项 | **代码已存在（模型 + draw2/hit2 + 卸载桥），但未接线**；右键菜单动作/固定列表持久化未接 |
| C-05 | 未开始 | 从通知识别登录验证码（正则+关键词+误报过滤+内存去重+胶囊卡片+自动复制，不落盘不进日志） | `src/verify_code.blood`（31，C-05：纯识别模型 + `Dedup` 内存节流） | `tidebar.verify_code` 全仓 0 外部引用；`pill.blood`/`panel_pill.blood`（胶囊）本身也未接（见 X-04） | **代码已存在（识别模型 + 单测），但未接线**；胶囊展示/剪贴板写入/30 秒销毁未接 |
| C-09 | 未开始 | Stash 暂存架：拖入/剪贴板一键暂存/拖出（OLE）/复制/打开/移除/清空/会话内或跨重启保留 | `src/stash.blood`（8，C-09/X-05，Stash 模型 + JSON）；`src/panel_stash.blood`（7，C-09，panel_id 14 480×460 视图）；`src/drag_out_bridge.blood` + `win/drag_out.cpp`（OLE drag source，COPY only）；`src/drop_route.blood`；`src/drop_target_bridge.blood` + `win/drop_target.cpp`（`WM_DROPFILES` 子类接收器） | `main.blood` 无 `tidebar.stash`/`panel_stash`/`bridge_drag`/`bridge_dt`/`drop_route` 引用；上述桥均未 provide；`win/drag_out.cpp`、`win/drop_target.cpp` 不在 `package.blood`；`comp_host.cpp` 无 cmd 312 菜单入口（:2165 仅注释提及预留）；`panel_stash.blood` 头部自述「no WM_DROPFILES / OLE drop bridge is wired yet」 | **代码已存在（面板/模型/拖放桥齐备），但未接线** |
| F-03 | 未开始 | T3 Code Agents 状态联动（默认关闭；轮询 done/question/permission；胶囊提示+点击激活；不自动批准/回复） | 无 T3 线程状态模块。相邻但不同：`src/ai_usage.blood`（F-01，已接 `panel_ai`，仅解析 Claude Code/Codex/T3 **用量**文件）；`src/ai_remind.blood`（F-01/F-02 用量提醒，0 refs）；`src/ai_accounts.blood`（F-01 多账户，0 refs）；`src/privacy_cfg.blood`（文件头标注 F-03/X-10 联网权限矩阵，0 refs） | 无 done/question/permission 状态机、无 T3 状态目录轮询、无点击激活/复制线程标识；胶囊本身未接（X-04） | **真的完全没写**（仅有相邻的 AI 用量/权限模型且多未接线） |
| G-01 | 未开始 | 完整快捷键表：Win/Win+S/Win+1..9(+Shift)/Win+A/Win+N/Win+Ctrl+V/Win+B/Win+V/Alt+Tab/自定义热键，每项可交还 Windows | `src/hotkey_table.blood`（23，G-01：默认表/单项开关/改键/JSON helpers）；`src/hotkeys.blood`（已接 main，Win 状态机/Alt+Tab/Shortcut 映射/事件解码）；`win/hotkeys.cpp`（已编译接线；`CFG_WIN_TABLE=16`、`CFG_PRINTSCREEN=32` 位已实现） | `main.blood:1365` 只调 `config(11)`（WinTap=1｜AltTab=2｜WinV=8）；`main.blood:1680-1744` 只处理 4 个 Intent（WinTap/AltTab/WinV/EmergencyRestore）；`tidebar.hotkey_table` 0 refs；无 `hotkeys.json` 持久化、无设置 UI、无逐项交还开关 | **部分已接**（Win 单按、Win+V、Alt+Tab、Ctrl+Alt+Shift+R）；**完整表/持久化/交还逻辑代码已存在但未接线** |
| G-02 | 未开始 | 全键盘可操作（Tab/方向键/Home/End/PageUp/PageDown/Enter/Space/Esc + 焦点环）与 UI Automation Provider（Name/ControlType/Value/Toggle 等） | `src/kbd_nav.blood`（15，G-02 焦点环模型）；`src/uia_tree.blood`（12，G-02 节点表模型）；`src/uia_bridge.blood`（FFI over `win/uia.cpp`）；`win/uia.cpp`（UIA Provider COM 实现，含 WM_GETOBJECT/UiaRootObjectId） | 四个模块/文件均 0 外部引用；`bridge_uia` 未 provide；`win/uia.cpp` 不在 `package.blood`；`comp_host.cpp` 无 `WM_GETOBJECT`/UiaProvider 处理；各面板仅零散自行处理方向键/Esc/Enter（如 `panel_start.move_sel`、`clip_session.resolve_key`），无统一 Tab 焦点环与 UIA 暴露 | **代码已存在（模型 + COM Provider），但未接线** |
| X-03 | 未开始 | 悬浮面板/原地展开模式开关；媒体预览嵌入播放控制；音乐岛滚动长标题/封面染色；跨屏拖预览 | `src/panel_mode.blood`（28，X-03/A-11/X-02：floating/in-place 布局、modes.json、Open apps/display policy）；`src/preview_fluid.blood`（19，A-06：dwell 延迟 + liquid bridge）；`src/media.blood`（有 `marquee_text` 等纯函数，经 `panel_media`/`panel_home` 使用） | `tidebar.panel_mode`、`tidebar.preview_fluid` 0 refs in `main.blood`；main 的 hover preview 仍为 A-06 固定行为（未读 dwell 偏好）；`main.blood` 无媒体预览嵌入控制（hover preview 段无 media 调用，`tidebar.media.` 在 main 0 refs）；无 Floating panels 开关/设置项 | **代码已存在（模式/预览模型）但未接线**；媒体预览控制/滚动标题/封面染色未写或未接 |
| X-04 | 未开始 | 中央胶囊补充：麦克风/摄像头占用绿点、问候语、瞬时提示、可配时长、独立计时器岛、硬件音量键接管 | `src/pill.blood`（17，C-01 胶囊状态机：事件优先级队列/DND/展开几何）；`src/panel_pill.blood`（25，C-01 surface 13 视图 196×48→380 卡片）；`src/volkey_ctrl.blood`（27，X-04 音量键接管模型，默认 OFF）；`src/volkey_hook_bridge.blood` + `win/volkey_hook.cpp`；`src/battery_alert.blood`（E-02，被未接线的 `panel_screen.blood` 引用）；`src/verify_code.blood`（C-05） | `tidebar.pill`/`panel_pill`/`volkey_ctrl`/`bridge_vk`/`verify_code` 在 `main.blood` 0 refs；`panel_pill` 未绘制（surface 13 未用）；`win/volkey_hook.cpp` 不在 `package.blood`；`panel_mode` 等未接；问候语仅 Home 面板有 `panel_home.greeting_for_min`（C-06 范围，非胶囊）；无麦克风/摄像头占用、瞬时 toast、独立计时器岛实现 | **胶囊/音量键模型代码已存在但未接线**；greeting/占用指示/瞬时提示未写 |
| X-05 | 未开始 | 剪贴板补充：Ctrl+Enter 只复制、Ctrl+P 固定、Ctrl+Tab 过滤、链接/颜色识别、拖出到其它程序、删除/清空全部 | 已接部分：`src/clip_session.blood`（main 21 refs；`resolve_key` 接 `main.blood:2606-2657`）、`src/clipboard.blood`（`normalize_color`/`color_hex`/`detect_link`）、`src/panel_clipboard.blood`（色块/链环绘制、pin/del/filter hit）。未接部分：`src/drag_out_bridge.blood` + `win/drag_out.cpp`；`src/clip_persist.blood`（25，持久化策略）；`src/privacy_cfg.blood`（0 refs） | `bridge_drag` 未 provide、`win/drag_out.cpp` 未编译；`clip_persist`/`privacy_cfg` 0 refs；`clipboard.clear_all` 无调用者，`panel_clipboard.blood` 无「清空全部」按钮/ID（main 仅通知中心有 `clear_all`）；无拖出接线 | **部分已接**（Ctrl+P/Ctrl+Enter/Ctrl+Tab/颜色/链接/单条删除）；**拖出、持久化、清空全部代码已存在但未接线** |
| X-06 | 未开始 | Start/搜索补充：固定网格+All apps 开关；特殊词前缀全集；URL/搜索引擎；应用右键 5 项；锁屏/账户按钮 | 已接部分：`src/search.blood`（经 `panel_start.build` → `search.evaluate`；含 URL/path/deeplink/calc/unit/file）、`src/shortcuts.blood`（main 16 refs；`append_to_results` 已接；前缀 timer/计时/focus/专注/yt/youtube/gh/github/wiki/wikipedia/maps/baidu/bd）、`win/launcher.cpp`（编译接线）。未接/未写部分：`src/start_sections.blood`（17）；`src/search_keys.blood`（27，键盘矩阵/过滤 tab）；`src/system_sources.blood`（.msc/.cpl 目录）；`src/uwp_model.blood`（16）+ `src/uwp_bridge.blood` + `win/uwp_apps.cpp`；`src/uninstall_bridge.blood` + `win/uninstall.cpp`；`src/launch_ext_bridge.blood` + `win/launch_ext.cpp` | `start_sections` 仅被未调用的 `start_draw2/hit2` 引用；`search_keys`/`system_sources`/`uwp_model`/`bridge_uwp`/`bridge_uninst`/`bridge_launch_ext` 0 refs；`win/uwp_apps.cpp`、`win/uninstall.cpp`、`win/launch_ext.cpp` 均未编译；`shortcuts.blood` 无 `so`/`crates` 前缀（grep 无匹配）；Start 应用右键 5 项未写（`comp_host.cpp:2060-2095` 的 app 菜单是 bar 槽位 X-01/A-07，不是 Start 菜单）；`sr` 锁屏/账户按钮未写 | **基础搜索/部分前缀已接；固定网格/All apps/系统源/UWP/卸载/管理员等代码已存在但未接线**（`so`/`crates`、Start 右键、锁屏/账户按钮未写） |
| X-10 | 未开始 | GitHub 活动岛（默认关）、壁纸岛+壁纸更换面板、中键行为设置文案对齐、各小开关清单（growing icons/hover name/previews/room for bar/fullscreen step-aside/greeting/greeting by name/show start button 等） | 已接：中键设置 `src/settings_map.blood`（IT_MIDDLE）+ `main.blood:1361,3035-3037,3406` `set_middle_mode` + `--middle` CLI。未写/未接：无 GitHub 活动模块（`grep -ri github` 仅命中 `shortcuts.blood` 的 `gh` 网页搜索、`privacy_cfg.blood` 联网清单、`notify_rules.blood`/`panel_pill.blood` 样例文本）；`win/wallpaper.cpp`（E-03，壁纸更换/取色后端，经 `bridge_wp` 接 F-04 取色）不是壁纸岛/更换面板；`src/settings_map.blood` 仅 20 项（无 growing/hover name/previews/room for bar/fullscreen/greeting/show start 等键）；`src/privacy_cfg.blood` 0 refs；`src/weather.blood` + `weather_bridge.blood`（E-02 可选天气岛）也 0 refs（bridge_weather 未 provide） | `settings_map` 20 项已接设置面板，其余小开关键不存在；无 GitHub/壁纸岛菜单入口（`面板与工具` 12 项无壁纸/活动项）；`bridge_weather` 未 provide | **中键设置已接；GitHub 活动岛/壁纸岛/小开关清单真的没写**（相邻的隐私矩阵/天气模型存在但未接线） |
| X-08 | 进行中 | 快捷设置补全：Wi‑Fi 开/关+连接、蓝牙开关/设备、麦克风磁贴、电源计划/模式等 | 代码单元格原文：``未建 `win/net_audio.cpp` `src/net_audio_bridge.blood` `src/panel_audio.blood` `` —— 残留「未建」token；三个文件均存在且已接线（`package.blood` 含 `win/net_audio.cpp`；`main()` provide `bridge_na.Native`；cmd 310 / panel_id 12 已接；本次 `verify-audio.py` 19/19、`verify-prd-p1.py` 29/29 登记 exit=0）。未完成子项模块：`src/panel_wifi.blood`（15，D-02/X-08，0 refs）、`src/quick_ext.blood`（13，X-08，0 refs）、`src/volkey_ctrl.blood`（27，X-04，0 refs） | `tidebar.panel_wifi`、`tidebar.quick_ext` 0 refs；`bridge_na.Native` 已 provide（只读会话/输出/麦克风/Wi‑Fi 列表）；无 Wi‑Fi 连接/蓝牙/电源计划 UI 接线 | **部分已接；代码单元格「未建」token 过时**（留给协调者清理 `PRD-STATUS.md`） |

### B.1 汇总判定

- **代码已存在但未接线**（6 行）：B-04、C-05、C-09、G-02、X-03、X-04。
- **代码已存在、部分已接**（3 行）：G-01（仅 Win 单按/Win+V/Alt+Tab/应急恢复已接）、X-05（仅快捷键/颜色/链接/单条删除已接）、X-06（仅基础搜索/部分前缀已接）。
- **真的完全没写**（1 行）：F-03。
- **「未写 + 部分已接」混合**（1 行）：X-10（仅中键设置已接，其余未写）。
- **单元格残留「未建」但核心文件已存在且已接线**（1 行）：X-08（部分子项未完成）。

### B.2 附注（不在「未建」清单但同类的接线缺口）

- **C-01**（状态「未开始」，代码单元格已列 `src/pill.blood` `src/motion.blood`）：`src/pill.blood`（17 tests）、`src/motion.blood`（27 tests，PRD-ID C-01/C-02/F-04）、`src/panel_pill.blood`（25 tests）均存在，但 `main.blood` 对 `tidebar.pill`/`panel_pill`/`motion` 均 0 引用；C-01 的胶囊主形态/通知展开尚未接线，所以状态仍是「未开始」属合理但代码列与「未建」口径不一致（该行有 `blood test` 可跑、形式要件仅缺证据文件）。
- **G-03**（状态「进行中」）：`src/i18n.blood`（5 tests）存在但 `main.blood` 0 引用；`panel_i18n`/`i18n_menu`/`i18n_store` 已在各面板局部使用（如 panel_notify/panel_home），全量语言切换未接。
- **`win/*.cpp` 未编入 `package.blood` 的 16 个文件**（说明「代码存在」但未进入构建）：`drag_out.cpp`、`drop_target.cpp`、`focus_aux.cpp`、`launch_ext.cpp`、`monitors.cpp`、`procs.cpp`、`shot_burn.cpp`、`snap_place.cpp`、`statusline_host.cpp`、`text_input.cpp`、`uia.cpp`、`uninstall.cpp`、`update_aux.cpp`、`uwp_apps.cpp`、`vdesk.cpp`、`volkey_hook.cpp`。
- **`main()` provide 链当前只有 18 个 bridge**（`Win`、`Host`、`Arena`、`bridge_launcher`、`bridge_keys`、`bridge_clip`、`bridge_sysext`、`bridge_media`、`bridge_img`、`bridge_shot`、`bridge_wp`、`bridge_surv`、`bridge_sw`、`bridge_tray`、`bridge_notify`、`bridge_na`、`bridge_clip_paste`、`bridge_power`）；其余 `bridge_*` 模块均 0 引用。

---

## C. 校验输出（原文摘录）

`PYTHONUTF8=1 python tools/check_prd_gates.py`（退出码 0）：

```
rows=50 unique_ids=50 status={'未开始': 12, '进行中': 36, 'Spike 待定': 0, '已完成': 2, '受限交付': 0}
formal_files_ready: total=30 (已完成=2, 进行中=28, 其它=0)
已完成 rows: 2 — m0 compliant 2/2 (all_m0_compliant=True)
blood-test-only rows (11): A-03, A-07, A-08, A-09, A-10, A-11, C-01, C-07, E-03, G-03, X-11
IDs: 50 unique of 50 rows; vs PRD defined 50 (missing=[], extra=[])
```

逐行 `READY/MISS` 明细与完整输出见 `status/track2-evidence.md`；机读结果见 `docs/verify/prd-gate-audit.json`（已随证据提交）。

`PYTHONUTF8=1 python tools/check-prd-coverage.py`（退出码 0）：

```
[PRD-COVERAGE] PASS: 50 unique PRD IDs matched 1:1 in PRD-STATUS.md; Spike 待定=0, 受限交付=0, 已完成=2, 未开始=12, 进行中=36; 0 dangling references
```
