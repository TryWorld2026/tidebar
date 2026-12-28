# B6c — PRD C-03 计时器/番茄钟与专注联动 + 到时提示音状态模型

工作树：`C:/Users/18225/orca/workspaces/Tidebar/b6-start-plus`（分支 `TryWorld2026/b6-start-plus`，已 `git merge main` 对齐至含 B6b 的最新 main）
契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-B6C-FOCUS.md`

## 状态：实现完成，验证完成（2026-12-29 03:42）

### 交付
- [x] `src/focus_link.blood`（新，`tidebar.focus_link`，纯状态机，无 extern/needs/I/O）
  - `LinkCfg { auto_dnd, sound_on, toast_pill }`（默认 `false/true/true`）；`LinkState { phase, dnd_active_by_us, prior_dnd, signal_latched, chime_played }`；`PHASE_IDLE/FOCUS/BREAK`；`ACT_DND_REQUEST_ENABLE`；`SIG_CHIME/PILL_TIMER/DND_RESTORE`
  - `pomo_focus_begin`：仅 `auto_dnd && prior_dnd==1` 才记 `prior_dnd=1`、占有并返回引导指令；`prior_dnd==0`（系统原本勿扰）或 `auto_dnd=false` 永不请求/不占有/`prior_dnd==-1`
  - `on_pomo_signal`：按 `sound_on/toast_pill` 给 CHIME/PILL；仅 `dnd_active_by_us` 带 `SIG_DND_RESTORE` 并释放（专注结束立即恢复，休息不看勿扰）；`signal_latched` 防重复
  - `pomo_break_begin` 重装 latch；`on_pomo_pause` 保留 DND 占有只清 latch；`on_pomo_reset` 释放并只返回一次 `SIG_DND_RESTORE`；`sync_pomo_state` 按 `pm.phase/pm.running` 驱动
  - `on_timer_signal`：倒计时仅 CHIME/PILL，永不 DND
  - 睡眠/时钟：`elapsed_real(prev,now)=max(0,now-prev)`（8h 睡眠保留真实跨度、回拨 0）；`sanitize_dt_ms` 钳 `[0,5000]`
  - F-02：`once_reminder_due(last,now,interval)`（`last<0` 首次 true、30min 一次、回拨不刷屏、interval<=0 常 true）、`reminder_key(account,window,threshold)`、`REMINDER_INTERVAL_MS=30min`、`REMINDER_THRESHOLD_PCT=15`
  - 引导 URI：`FOCUS_SETTINGS_URI="ms-settings:quiethours"`、fallback `ms-settings:focusassist`
  - 22 条测试全绿
- [x] `win/focus_aux.cpp`（新，自包含 C++20；不走 native.h）
  - `tb_fa_supported()=1`
  - `tb_fa_beep(style)`：`MessageBeep`（0 asterisk / 1 MB_OK 默认 / 2 exclamation / 其它→MB_OK）；`TIDEBAR_SILENT_BEEP=1` 或 `TIDEBAR_TEST_SILENT=1` 时直接返回 1 不发声（测试静音）
  - `tb_fa_dnd_query()`：只读 `HKCU\...\Notifications\Settings\NOC_GLOBAL_SETTING_TOASTS_ENABLED`，0=勿扰开 / 1=通知开 / 缺失=1 / 错误=-1；无任何注册表写 API
  - `tb_fa_open_focus_settings()`：`ShellExecuteW ms-settings:quiethours`，失败退 `ms-settings:focusassist`；探针只取地址不调用
- [x] `src/focus_aux_bridge.blood`（新，`tidebar.bridge_fa.Native` + `BEEP_*` 常量）
- [x] `tools/verify-focus-aux.py`（新）：临时目录生成探针、`clang++` 编译链接 `win/focus_aux.cpp`（user32/advapi32/shell32），只读验证；静态审计无 `RegSet/Create/Delete`、`CreateProcess`、`PlaySound`、`ShellExecuteEx`、`WriteFile`；默认运行不调 beep（`dnd_query=1` 确定性），`--allow-beep` 仅在 silent env 下运行（`beep=1` 无声）；**不调用 open_settings、不实际响铃**
- [x] `CONTRACT-B6C-FOCUS.md`：模型 API、C ABI、`package.blood` 加 `win/focus_aux.cpp`、`main()` provide/run_app needs 完整文本、`focus_prior_dnd` helper、`fl_cfg/fl_state` 状态、主循环计时/番茄信号块替换（beep/toast/DND 引导）、panel 4 跳过/暂停清理、`hotkeys.json` 无关、菜单 cmd 319 顶级「到时提示音 开/关」（comp_host + bridge + main 补丁）、S7 可选设置入口、验收对照
- [x] 契约 Blood 片段隔离实测：`b6c-verify` 副本粘贴 package/bridge/main（provide、needs、helper、状态、信号块、面板清理、cmd 319）后 `blood check` → `ok: check`

### 验证记录
- `git merge main`：已对齐最新 main（含 B6b `96e66da`），工作树干净起步
- `blood check`（本工作树）→ `ok: check`
- `blood test -k focus_link` → `22 picked / 22 passed`
- `python tools/verify-focus-aux.py` → `18/18 checks passed`（`dnd_query=1`，不响铃/不弹设置）
- 全量 `blood test`：**未运行**（Integration Pass 1 正独占 GUI 实机测试；按任务要求只跑 `blood check` 与 `-k`）

### 备注 / 留给 integrator
- 提交：`06e8151`（分支 `TryWorld2026/b6-start-plus`，仅新增 `src/focus_link.blood` `win/focus_aux.cpp` `src/focus_aux_bridge.blood` `tools/verify-focus-aux.py`；未改 `timer.blood`/`settings.blood`/`main.blood`/任何现有文件；未 push / 未 merge main 远端）。
- 默认 `auto_dnd=false`：不请求、不引导、不占有；`prior_dnd==0`（用户本来勿扰）永不发恢复。
- 系统 DND 绝不写注册表：`ACT_DND_REQUEST_ENABLE`/`SIG_DND_RESTORE` 只触发打开 `ms-settings:quiethours` 引导（auto_dnd 开启时）；若不想自动弹设置窗，把契约 ④ 里的 `open_focus_settings()` 换成应用内 toast。
- 自动化测试静音：设 `TIDEBAR_SILENT_BEEP=1`（或 `TIDEBAR_TEST_SILENT=1`）即完全无声，无需改 main。
- 睡眠校正备注：`timer.blood` 用单调锚点即已按真实经过时间；当前 main 的 `mono_ms += dt_ms` 若不变则睡眠后少计但不误报/不负值；完整校正需宿主以真实单调时钟差值推进 `mono_ms`（契约 ④ 说明）。
