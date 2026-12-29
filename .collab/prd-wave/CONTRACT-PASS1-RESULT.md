# PRD Pass 1 — 集成结果摘要（供下一批 integrator 参考）

- 工作树：`C:/Users/18225/orca/workspaces/Tidebar/prd-pass1-int`，分支 `TryWorld2026/prd-pass1-int`
- 基线 commit：`75be9fc`（docs(collab): lock Integration Pass 1 scope and save follow-up specs）
- 集成 commit：`bab0512`（详见 `status/pass1-integrator.md` 与 git log）
- 本批严格只接 6 项：S5 `panel_audio`、S2 剪贴板富会话、S7 设置就地编辑、S3 词义快捷/电源、B5 托盘 `draw2` 真实图标、B5 右键入口。

## 已接线（不要重复覆盖这些点）

### 共享文件 `package.blood`
`c_sources` 末尾已追加：`"win/net_audio.cpp", "win/clip_paste.cpp", "win/power.cpp"`（现有条目与 libs 全部保留）。

### `win/comp_host.cpp`（Dock 菜单）
- `面板与工具` 子菜单顺序（12 项）：开始菜单/快捷设置/剪贴板历史/计时器 番茄钟/设置/截图/媒体控制/主页/待办与便签/AI 用量/系统托盘/通知中心/**音频混音器(310)**。
- 新增顶级 popup `电源`（在 `打开设置文件夹` 之前）：`350 锁定屏幕 / 351 睡眠 / 352 重启 / 353 关机 / 354 注销`。
- 未接 `panel_sys`/cmd 314、calendar 311、stash 312、pill 313 等任何后续入口。

### `src/main.blood`
- `main()` provide 链在 `bridge_notify` 内新增三层：`bridge_na.Native` → `bridge_clip_paste.Native` → `bridge_power.Native`；`run_app` needs 同步追加这三个 service。
- 新增 helper：`audio_fetch_sessions()` / `audio_fetch_outputs()`（快照 COM 缓存，不在 draw 中调用）；`sm_activate` 改为返回 `bool`（`KIND_WEB/TIMER/FOCUS/POWER`；电源经 `power_needs_confirm` + `confirm_text` 后才 `power_do`；`KIND_TIP` 返回 false 让面板保持打开）。
- 4 处 `panel_start.build` 后接 `shortcuts.append_to_results`（WinTap / cmd 280 / 面板字符输入 / 退格）。
- 400ms clipboard watcher → `clip_session.poll_and_capture(mut cl_hist, cl_seq, mins, "")`，`!cl_paste.active` 时跳过；`cl_prev_hwnd` / `cl_paste` 状态；Win+V 在 `set_key_mode(1)` 前后比较 foreground；cmd 282 / Quick 900 置 `cl_prev_hwnd=0` 并 idle 会话。
- `panel_id == 3` 键盘分支走 `clip_session.resolve_key`（Ctrl+P pin 保持打开、Ctrl+Enter 仅复制并关面板、Enter 复制 + `PasteSession`、Ctrl+Tab 过滤、Del 删除、Backspace、↑↓）；主循环 `if sm_close` 之后推进 `PasteSession`（`ACT_SET_FG`/`ACT_CTRL_V`）；`idle_ms` 加 `|| cl_paste.active`；绘制切 `panel_clipboard.draw2`。
- `panel_id == 5` 整段换 `SetState` + `hit_ex/click_ex` + 逐项 live/副作用 + `persist`；`set_hover` 状态；cmd 284 / Quick 903 / Home 450 打开清 `set_hover`；绘制切 `panel_settings.draw_ex`。
- `cmd == 310` 打开音频面板（panel_id 12，440×500，`audio_fetch_*` 快照 + master 音量）；`panel_id == 12` 鼠标/键盘分支（↑↓/M/关闭/输出切换/主音量/行音量/行静音）；`panel_id == 12` 期间每 ~1s 重新快照；`pan_vis == 12` 调 `panel_audio.draw(...)`。
- `cmd 350–354` 电源动作：`confirm_text(power_confirm_title(pk))` 确认后才 `power_do(pk)`；`sm_activate` 的 KIND_POWER 同路径。
- `panel_id == 10` 追加 `ev.kind == 7`（`panel_tray.EV_RIGHT_CLICK`）分支：`right_icon_index(tr_order, hit)` → 关面板 + `set_key_mode(0)` + `bridge_tray.Native.invoke_right(ridx)`；绘制切 `panel_tray.draw2`。

### `src/panel_start.blood`
- S3 可选视觉补丁：`kind_label` 增 `计时/专注/网页/电源/提示`；`special_glyph` 增 `◷/◎/↗/⏻/?`（不影响既有 kind 测试与 B6 的 `draw2/hit2`）。

### 测试脚本
- `tools/verify-panels.py`：`ITEMS` 12 项含 `音频混音器`；`PANELS` 加 `("音频混音器","audio",440.0,500.0)`；`OPEN_TIMEOUT["audio"]=3.0`、`BRIGHT_MIN["audio"]=1000`；文案 twelve tools。
- `tools/verify-startmenu.py`：`PANEL_ITEMS` 12 项。
- `tools/verify-panel-motion.py`：仅 lift 段稳健化——park 后先 `wait_region` 等 region 回静置（1.8s 窗口）并放宽 lift 段 wait_region 到 1.8s；未删断言，Home 弹簧核心断言未改。
- 新增 `tools/verify-prd-p1.py`（29 项黑盒，截图 `docs/verify/m2/p1-*.png`）。

## 门禁结果（本批最终构建）

- `blood check` ok；`blood test --timeout 15` **715/715** passed；`blood build -o dist/tidebar.exe` ok（1.4 MB，PE 无 VCRUNTIME/MSVCP）。
- `verify-panels.py` 46/46；`verify-wave2-panels.py` 23/23；`verify-panel-motion.py` 51/51；`verify-startmenu.py` 15/15；`verify-taskbar.py` 14/14（安静重跑）；`verify-switcher.py` 18/18；`verify-x07-parity.py` 13/13；`verify-prd-p1.py` 29/29。
- `tools/tests/m0_gate.py` 首次 18/19（仅 `verify-taskbar_regression` idle CPU 0.094s 并发抖动；其余含 x01 全过）；单独安静重跑 `verify-taskbar.py` 14/14（idle CPU 0.031s）、`verify-x01.py` 52/52，并按 M0 记录（`docs/verify/gate-runs.json` 更新，`docs/verify/m0/m0-gate-results.json` 保留首次 18/19 事实）。
- `check-license.py` PASS；`check-prd-coverage.py` PASS（50 ID，已完成=2，进行中=36，未开始=12）。

## 下一批可直接接的点（本批刻意未做）

- S5b：`panel_audio.hit2/draw2`（麦克风药丸 id 240 / `ACT_MIC_TOGGLE`）、`bridge_na.mic_*`、`output_set_default`；`src/quick_ext.blood` 9 磁贴。
- B6：`panel_start.start_draw2/start_hit2`、`win/uninstall.cpp` / `bridge_uninst` → `shortcuts.app_from_registry` + `plan_uninstall`（`UN_UNINSTALLER` 确认后用 `bridge_power.uninstall_run`，Steam 用 `open_target`，`UN_SETTINGS` 直接打开；`UN_NONE/ambiguous` 不执行）。
- `panel_sys`（cmd 314）、`panel_calendar`（311）、`panel_stash`（312）、`panel_pill`（313）：均未改菜单入口，接入时需同步 `verify-panels.py` / `verify-startmenu.py` 的项数与 `tools/verify-panel-motion.py`（若涉及面板尺寸）。
- S3 卸载 / Steam 列表、UWP、onboarding、S7b `settings.lang` 持久化、S2 图片/文件写回剪贴板。

## 注意

- `m0_gate.py` 子进程 `text=True` 默认 GBK 解码：设 `PYTHONUTF8=1` 再跑可避免中文输出日志落成 0 字节（本批 `verify-taskbar.log` / `verify-x01.log` 已用 UTF-8 单独重跑补齐）。
- 电源安全：`win/power.cpp` 仅在 `confirm_text()` 返回 1 后执行；自动化只验证菜单 + 「关机」原生确认框 + IDCANCEL，绝不点击锁定/睡眠/重启/关机/注销的确认键。
