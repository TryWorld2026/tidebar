你是 Tidebar PRD 冲刺的并行子工作树 worker（续作任务，沿用你的现有工作树）。**Integration Pass 1 integrator 正在独占运行 Tidebar GUI 实机测试 —— 你绝对禁止运行 `tidebar.exe`、禁止 GUI verify、禁止 `taskkill`、禁止 `blood build`、禁止模拟鼠标键盘**（只跑 `blood check` 与 `blood test -k <你的模块>`；全量 `blood test` 跑前确认没有 CPU 静默广播，优先 `-k`）。
先在你自己的工作树 `git status` 确认干净，然后 `git merge main`（应与 main 干净合并/快进对齐到含你上一任务的最新 main）。
铁律：只改/新建分配给你的文件；绝不 push、绝不 merge main 分支到远端。共享文件写到主工作树绝对路径 `E:/CodingXM/Tidebar/.collab/prd-wave/` 下。
Blood 规则：`let` 可重赋值、无 `let mut`、`mut` 参数、无分号、`while`、顶层 `test`；含 `str` 的 struct 不加 `@derive(Copy)`。

# B6c：PRD `C-03` 计时器/番茄钟与专注（Do Not Disturb）联动 + 到时声音提醒状态模型（保护用户原配置，绝不破坏系统设置）
状态文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/status/b6c-focus-timer.md`
契约文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-B6C-FOCUS.md`

## 你的文件（只允许这些）
- 新建 `src/focus_link.blood`（namespace `tidebar.focus_link`：纯状态机 + 配置保护模型 + 测试）
- 新建 `win/focus_aux.cpp`（极简单只读/无破坏 C++ TU，只导出安全函数，见下）
- 新建 `src/focus_aux_bridge.blood`（namespace `tidebar.bridge_fa`，声明 `Native` 服务）
- 新建 `tools/verify-focus-aux.py`（独立探针测试）
不修改 `timer.blood`、`settings.blood`、`main.blood` 或任何现有文件！

## 先读（只读）
- `docs/PRD.md` 的 `C-03` 行（原文：「可联动 Windows 专注（Do Not Disturb）状态：番茄专注期间开启勿扰、结束恢复（通过设置专注状态接口或引导开关，禁止破坏系统专注配置）；到时玻璃岛弹跳+提示音（系统提示音，可静音）+ 本地 toast…… Blood 单测状态机（开始/暂停/继续/重置/完成/睡眠时钟跳变）」）与 `F-02`（阈值提醒一次与恢复）；
- `src/timer.blood`（读番茄钟 `Pomodoro` struct 与 `pomo_start`/`pomo_tick`/`pomo_consume_signal`/`pomo_pause` 等实际 API——你的状态机用来跟 `Pomodoro` 联动而不改 timer.blood！契约给出在 main.blood 里 `pomo_tick` 返回或状态变化处接入的片段）；
- 现有 `win/sys_ext.cpp` 里「免打扰 / 专注」有没有已实现接口（grep `dnd`/`quiet`/`focus`/`NOC_` 看 sys_ext 有没有），有就复用，没有就按下面保守方案。

## 交付 A：`win/focus_aux.cpp`（**只做无副作用操作**：系统提示音与注册表只读查询，绝不改系统专注配置！）
PRD 明确说「禁止破坏系统专注配置」且通过设置接口或引导开关。最安全、绝不搞坏 Windows 专注的落地：
- Windows 11 专注/勿扰状态在 `HKCU\Software\Microsoft\Windows\CurrentVersion\Notifications\Settings` 的 `NOC_GLOBAL_SETTING_TOASTS_ENABLED`（DWORD，0 = 勿扰开，1/不存在 = 默认允许）以及专注会话状态 —— **只读读取**，绝不写这个系统键！
- 导出：
  - `int32_t tb_fa_beep(int32_t style)`（调 `MessageBeep`：`style=0` → `MB_ICONASTERISK (0x40)`、`style=1` → `MB_OK (0)`、`style=2` → `MB_ICONEXCLAMATION`；系统提示音由 Windows 音量/静音规则管，**不播放文件、不长鸣**；返回调用结果，立即返回不会卡）；
  - `int32_t tb_fa_dnd_query(void)`（只读查询 `NOC_GLOBAL_SETTING_TOASTS_ENABLED`：`1` 表示系统通知开启（即勿扰关），`0` 表示勿扰开，读取失败/键不存在返回 `1`（默认通知开启），错误返回 `-1`）；
  - `int32_t tb_fa_open_focus_settings(void)`（`ShellExecuteW(nullptr, L"open", L"ms-settings:quiethours", ...)` 或 `ms-settings:focusassist` —— 实测哪个 URI 能打开；用 `ShellExecuteW` 打开系统专注设置页作为「用户手动开关」的诚实引导，返回 1 启动成功 0 失败）。**注意**：`open_focus_settings` 会打开系统设置窗口，**你的探针测试里绝不调用它**！探针只调 `tb_fa_beep`（一次极短系统提示音可接受，或者探针也只测 `style=999` 非法映射到默认 `MB_OK`? 干脆导出 `tb_fa_supported() -> i32` 返回 1 用于无副作用链接测试，beep 只在运行时用户触发或探针可选 `--beep` 跑一次）。为完全不打扰用户，探针只测 `dnd_query`（纯只读注册表）与 `tb_fa_supported`（返回 1）与 `tb_fa_beep` **仅在显式传 `--allow-beep` 时才响**，默认探针不响！
- `tools/verify-focus-aux.py`：编译探针链接 `win/focus_aux.cpp`（`user32 advapi32 shell32`）→ 运行 → 断言 exit 0、`dnd_query()` 返回值 ∈ {-1,0,1} 且多数正常是 0 或 1、链接符号完整（不调用 open_settings，不响 beep）。

## 交付 B：`src/focus_link.blood`（纯联动状态机，管理「只在需要时请求引导/恢复原值」的状态，绝不直接改系统设置）
- 配置与状态：`LinkCfg { auto_dnd: bool, sound_on: bool, toast_pill: bool }`（默认 `auto_dnd=false` 尊重用户系统配置默认不自动改、`sound_on=true` 到时提示音、`toast_pill=true`）；`LinkState { phase: i32, dnd_active_by_us: bool, prior_dnd: i32, signal_latched: bool, chime_played: bool }`（`phase`：0 空闲、1 专注进行中、2 休息中）。
- 纯函数与规则（全部可单测）：
  - `pomo_focus_begin(mut s, prior_dnd: i32, cfg: LinkCfg) -> i32`（开始专注时若 `cfg.auto_dnd` 且 `prior_dnd == 1`（原先通知开）才记录 `prior_dnd` 并返回指令 `ACT_DND_REQUEST_ENABLE=1` 让宿主**引导**开启专注（契约写明：原生不静默改系统专注键，返回引导打开专注设置或系统支持的安全 API；若 `auto_dnd=false` 返回 0 不动勿扰）；`dnd_active_by_us` 仅当先前 `prior_dnd==1` 时置 true（记录是我们申请的），测试「原先系统已经是勿扰时**绝不在结束时关闭勿扰**」这条关键保护规则！）；
  - `on_pomo_signal(mut s, is_focus_finished: bool) -> i32`（番茄专注阶段到时：返回位掩码 `SIG_CHIME=1 | SIG_PILL_TIMER=2 | SIG_DND_RESTORE=4`：按 `cfg.sound_on` 决定是否带 `SIG_CHIME`、`cfg.toast_pill` 带 `SIG_PILL_TIMER`；只有当 `s.dnd_active_by_us == true` 且结束后恢复才带 `SIG_DND_RESTORE`（进入休息时按休息策略决定是否保持勿扰——选定：进入休息也恢复系统勿扰（休息不看勿扰）或保持写清并测试；选「专注结束即恢复勿扰（如果原本不是勿扰）」最直观安全）；
  - 普通倒计时到时 `on_timer_signal(cfg)`：返回 `SIG_CHIME | SIG_PILL_TIMER`（静音配置时不带 CHIME）；
  - **睡眠唤醒时钟跳变校正（PRD C-03 验收「睡眠唤醒后按真实经过时间校正不误报」）**：`sanitize_dt_ms(dt_ms: i32) -> i64`（dt_ms < 0 或 > 5000ms 时按真实经过时间夹取？timer.blood 本身用单调时钟 —— 纯函数 `elapsed_real(prev_mono: i64, now_mono: i64) -> i64`：取 `max(0, now-prev)`，并测试回拨时钟不产生负经过时间）。
- `reminder_key` 防重复提醒纯状态（如 AI 用量快用完提醒：30 分钟内同一窗口阈值只提醒一次 `once_reminder_due(last_ms, now_ms, interval_ms)`）。
- ≥ 20 条测试覆盖：默认 `auto_dnd=false` 不触发勿扰请求；开启 `auto_dnd` 且原先非勿扰 → 申请并记录 `dnd_active_by_us`；原先已是勿扰 → 结束恢复指令**不**发出（不破坏用户原有勿扰！）；静音配置无 CHIME 位；计时到点一次信号不重复响（`signal_latched` 防重）；暂停/重置清理状态；负 dt 保护；专注设置引导目标 URI 正确。

## 契约与验证
- `blood check` ok、`blood test -k focus_link` 全绿；`python tools/verify-focus-aux.py` 运行 PASS（只读，不响铃不弹设置）。
- `CONTRACT-B6C-FOCUS.md` 给 integrator 精确 `main.blood`/`package.blood` 接线片段：①`package.blood` `c_sources` 加 `"win/focus_aux.cpp"`；②`main()` `provide` **合并**加入 `tidebar.bridge_fa.Native`（勿覆盖别人）与 `run_app` `needs`；③在主循环 `timer.consume_signal` / `pomo_consume_signal` 分支（读当前 main.blood 约 1245 行附近的计时信号块）接入：`consume_signal` 触发时若 `focus_cfg.sound_on` 调 `bridge_fa.Native.beep(0)`（**在自动测试中不要触发真实响铃**：测试走 `TIDEBAR_TEST_SILENT=1` 或代码里加 `if !test_keys_mode` 环境判断，契约写明加环境变量 `TIDEBAR_SILENT_BEEP=1` 测试抑制）；接番茄钟 `pomo` 状态变化到 `focus_link` 状态机（读 `timer.blood` `Pomodoro` 字段判断当前 phase）；设置面板「专注联动」开关或菜单 cmd（分配 `cmd = 319` 顶级菜单「到时提示音 开/关」不进「面板与工具」）。在仓库外临时副本跑 `blood check` 验证片段。commit 你的新文件，worker_done 简明回报。目标 30 分钟。
