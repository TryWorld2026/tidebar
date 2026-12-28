# CONTRACT B6c — PRD C-03 计时器/番茄钟 + Windows 专注（DND）联动、提示音与睡眠时钟校正

日期：2026-12-29 · 工作树 `C:/Users/18225/orca/workspaces/Tidebar/b6-start-plus`（分支 `TryWorld2026/b6-start-plus`，已 `git merge main` 对齐）
交付文件（仅新增，**未改 `timer.blood` / `settings.blood` / `main.blood` / 任何现有文件**）：
- `src/focus_link.blood`（`namespace tidebar.focus_link`，纯状态机，22 条同文件测试）
- `win/focus_aux.cpp`（只读 DND 查询 + 短系统提示音 + 专注设置引导；绝不写系统专注键）
- `src/focus_aux_bridge.blood`（`namespace tidebar.bridge_fa`，`Native` 服务）
- `tools/verify-focus-aux.py`（临时目录生成探针、编译 `win/focus_aux.cpp`、只读验证，18/18 PASS）
- 共享：`CONTRACT-B6C-FOCUS.md`、`status/b6c-focus-timer.md`

---

## 0. 模型 API 速查（`tidebar.focus_link`）

```blood
pub const PHASE_IDLE = 0; pub const PHASE_FOCUS = 1; pub const PHASE_BREAK = 2
pub const ACT_NONE = 0; pub const ACT_DND_REQUEST_ENABLE = 1
pub const SIG_CHIME = 1; pub const SIG_PILL_TIMER = 2; pub const SIG_DND_RESTORE = 4
pub const BEEP_ASTERISK = 0; pub const BEEP_OK = 1; pub const BEEP_EXCLAMATION = 2
pub const FOCUS_SETTINGS_URI = "ms-settings:quiethours"
pub const FOCUS_SETTINGS_URI_FALLBACK = "ms-settings:focusassist"

@derive(Copy) pub struct LinkCfg { auto_dnd: bool, sound_on: bool, toast_pill: bool }
@derive(Copy) pub struct LinkState {
    phase: i32, dnd_active_by_us: bool, prior_dnd: i32, signal_latched: bool, chime_played: bool
}
```

| 函数 | 语义 |
|---|---|
| `cfg_default()` | `auto_dnd=false`（默认尊重系统，绝不自动改/引导）、`sound_on=true`、`toast_pill=true` |
| `cfg_from_ints(a, s, t)` / `cfg_toggle_auto_dnd` / `cfg_toggle_sound` / `cfg_toggle_toast` | 设置/菜单开关用纯变换 |
| `state_new()` | 空闲、未占有 DND、`prior_dnd=-1`、latch/`chime_played` 清零 |
| `pomo_focus_begin(mut s, prior_dnd, cfg) -> i32` | 开始专注：`auto_dnd && prior_dnd==1` 才记 `prior_dnd=1`、`dnd_active_by_us=true` 并返回 `ACT_DND_REQUEST_ENABLE`；**`prior_dnd==0`（系统本就勿扰）或 `auto_dnd=false` 时绝不占有、绝不请求**，`prior_dnd` 保持 -1 |
| `on_pomo_signal(mut s, is_focus_finished, cfg) -> i32` | 番茄阶段到点：按 `sound_on` 带 `SIG_CHIME`、`toast_pill` 带 `SIG_PILL_TIMER`；仅当 `dnd_active_by_us` 时带 `SIG_DND_RESTORE` 并清占有（专注结束进入休息即恢复，休息不看勿扰）；`signal_latched` 防重复，重复调用返回 0 |
| `pomo_break_begin(mut s)` | 休息开始：进入 `PHASE_BREAK` 并为休息到点重新解除 latch |
| `on_pomo_pause(mut s)` | 暂停不是结束：保留 phase 与 DND 占有，只清 `signal_latched/chime_played` |
| `on_pomo_reset(mut s) -> i32` | 重置/取消/退出：若占有返回 `SIG_DND_RESTORE` 并释放，清空全部临时字段；第二次返回 0 |
| `sync_pomo_state(mut s, pomo_phase, running, prior_dnd, cfg) -> i32` | 读 `pm.phase/pm.running` 驱动联动：running WORK 且未在专注 → `pomo_focus_begin`；running 休息 → `PHASE_BREAK` 并重装 latch；暂停/停驻 no-op（保留 DND 占有） |
| `on_timer_signal(cfg) -> i32` | 普通倒计时到点：`SIG_CHIME`（sound_on）+ `SIG_PILL_TIMER`（toast_pill），**永不带 `SIG_DND_RESTORE`** |
| `elapsed_real(prev_mono, now_mono) -> i64` | `max(0, now - prev)`；睡眠唤醒大跳变返回真实经过时间（timer.tick 自己钳到总时长），回拨时钟不产生负值 |
| `sanitize_dt_ms(dt_ms) -> i64` | 帧 delta 钳到 `[0, 5000]`（UI/物理步进防睡眠爆炸；不用于计时剩余时间） |
| `once_reminder_due(last_ms, now_ms, interval_ms) -> bool` | F-02 阈值提醒一次性：`last<0` 从未提醒 → true；距上次 `>= interval` → true；时钟回拨 → false；`interval<=0` → true；`REMINDER_INTERVAL_MS=30min`、`REMINDER_THRESHOLD_PCT=15` |
| `reminder_key(account, window_i, threshold_pct) -> str` | `"ai:<acct>:<win>:<threshold>"` 供宿主 map 记录 last_ms |
| `signal_has(mask, bit)` / `phase_name(phase)` | 位判定与中文阶段名 |

**关键规则（已测）**
- 原先系统已经是勿扰（`prior_dnd==0`）→ `auto_dnd=true` 也不请求、不占有，专注结束/重置**不发** `SIG_DND_RESTORE`（不破坏用户原有勿扰）。
- `auto_dnd=false` 默认 → 永远不请求、不占有、不恢复。
- 静音 `sound_on=false` → 无 `SIG_CHIME`、`chime_played=false`；`toast_pill=false` → 无 `SIG_PILL_TIMER`；两者关仅剩 DND 恢复位（若有占有）。
- 同一到点信号重复调用只返回一次（`signal_latched`）；新阶段（`pomo_focus_begin` / `pomo_break_begin` / running break 的 `sync_pomo_state` / reset）重新武装。
- 睡眠/回拨：`elapsed_real` 回拨 0、8h 睡眠返回 8h；`sanitize_dt_ms` 负数 0、>5000 钳 5000。

> **DND 落地安全口径**：`win/focus_aux.cpp` 不提供任何写勿扰的入口。`ACT_DND_REQUEST_ENABLE` 只让宿主**引导**（`tb_fa_open_focus_settings()` 打开 `ms-settings:quiethours`，失败退 `ms-settings:focusassist`，或应用内提示）；`SIG_DND_RESTORE` 表示「我们曾请求过，且原先系统通知是开的」，宿主应给本地提示让用户关闭勿扰/引导回设置页，**绝不写 `NOC_GLOBAL_SETTING_TOASTS_ENABLED` 或其它系统专注键**。若未来接入 Windows 官方安全专注 API，也必须以 `dnd_active_by_us && prior_dnd == 1` 为唯一恢复条件。

---

## 1. `win/focus_aux.cpp` C ABI（探针无副作用验证 18/18）

| 导出 | 行为 |
|---|---|
| `int32_t tb_fa_supported(void)` | 恒 1（链接/ABI 探针） |
| `int32_t tb_fa_beep(int32_t style)` | `MessageBeep`：0→`MB_ICONASTERISK`，1→`MB_OK`（默认），2→`MB_ICONEXCLAMATION`，其余→`MB_OK`；不播文件、不长鸣、立即返回。**`TIDEBAR_SILENT_BEEP=1` 或 `TIDEBAR_TEST_SILENT=1` 时直接返回 1 不发声**（自动化测试静音） |
| `int32_t tb_fa_dnd_query(void)` | **只读** `HKCU\Software\Microsoft\Windows\CurrentVersion\Notifications\Settings\NOC_GLOBAL_SETTING_TOASTS_ENABLED`（DWORD/REG_SZ）：`1` 通知开（勿扰关），`0` 勿扰开；值/键不存在→`1`；其它错误→`-1` |
| `int32_t tb_fa_open_focus_settings(void)` | `ShellExecuteW("open","ms-settings:quiethours")`，失败退 `ms-settings:focusassist`；成功 1 / 失败 0。**只在用户启用 auto_dnd 后由宿主引导调用；探针只取函数地址验证链接，绝不调用** |

`src/focus_aux_bridge.blood`（`tidebar.bridge_fa`）：`extern service Native { supported/beep/dnd_query/open_focus_settings }` + `BEEP_ASTERISK/BEEP_OK/BEEP_EXCLAMATION` 常量。

`python tools/verify-focus-aux.py`：临时目录生成探针 → `clang++ -std=c++20 -O2 ... -luser32 -ladvapi32 -lshell32` 编译链接 `win/focus_aux.cpp` → 默认运行（只 `supported` + `dnd_query` 两次，本机 `dnd_query=1` 确定性）→ 两次 `--allow-beep` 都在 `TIDEBAR_SILENT_BEEP=1` / `TIDEBAR_TEST_SILENT=1` 下运行（`beep=1` 且无声）→ 18/18 PASS。源码静态审计无 `RegSetValue/RegCreateKey/RegDeleteKey/CreateProcess/PlaySound/ShellExecuteEx/WriteFile`。

---

## 2. Integrator 精确接线

> 基于当前 `main.blood`（已合入 S3/S6/S7/B6/B6b 等，行号会略动；按上下文锚点定位）。所有新增状态都放 `run_app` 内。

### ① `package.blood` — 加入 `win/focus_aux.cpp`

`c_sources` 末尾（当前 `"win/notify_host.cpp"]`）改为：

```blood
                "win/notify_host.cpp", "win/focus_aux.cpp"]
```

若同时合入 B6 的 `win/uninstall.cpp`，按需并列：`"win/notify_host.cpp", "win/uninstall.cpp", "win/focus_aux.cpp"]`。无需新增 `libs`（`user32`、`advapi32`、`shell32` 已在）。

### ② `main()` provide + `run_app` needs

完整替换当前 `pub fn main()`（在 `provide { tidebar.bridge_notify.Native }` 内再嵌一层 `tidebar.bridge_fa.Native`；若其他 worker 已加 `bridge_uninst.Native`/`bridge_power.Native`，把本层并列放进去，**不要覆盖别人**）：

```blood
pub fn main() -> u8 {
    provide { tidebar.bridge.Win } {
        provide { std.sys.Host } {
            provide { std.mem.Arena } {
                provide { tidebar.bridge_launcher.Native } {
                    provide { tidebar.bridge_keys.Native } {
                        provide { tidebar.bridge_clip.Native } {
                            provide { tidebar.bridge_sysext.Native } {
                                provide { tidebar.bridge_media.Native } {
                                    provide { tidebar.bridge_img.Native } {
                                        provide { tidebar.bridge_shot.Native } {
                                            provide { tidebar.bridge_wp.Native } {
                                                provide { tidebar.bridge_surv.Native } {
                                                    provide { tidebar.bridge_sw.Native } {
                                                        provide { tidebar.bridge_tray.Native } {
                                                            provide { tidebar.bridge_notify.Native } {
                                                                provide { tidebar.bridge_fa.Native } {
                                                                    return run_app()
                                                                }
                                                            }
                                                        }
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
```

`run_app` 的 `needs` 末尾（当前 `tidebar.bridge_notify.Native } {`）改为：

```blood
priv fn run_app() -> u8 needs { tidebar.bridge.Win, std.sys.Env, std.mem.Arena, std.sys.Fs, tidebar.bridge_launcher.Native, tidebar.bridge_keys.Native, tidebar.bridge_clip.Native, tidebar.bridge_sysext.Native, tidebar.bridge_media.Native, tidebar.bridge_img.Native, tidebar.bridge_shot.Native, tidebar.bridge_wp.Native, tidebar.bridge_surv.Native, tidebar.bridge_sw.Native, tidebar.bridge_tray.Native, tidebar.bridge_notify.Native, tidebar.bridge_fa.Native } {
```

### ③ `main.blood` helper + 状态

在 `run_app` 之前加：

```blood
// C-03: read-only DND query normalised to 1 (notifications on), 0 (DND on), -1 (unknown).
priv fn focus_prior_dnd() -> i32 needs { tidebar.bridge_fa.Native } {
    let q = tidebar.bridge_fa.Native.dnd_query()
    if q == 0 || q == 1 { q } else { -1 }
}
```

在计时器状态声明处（当前 `let tm = ...` / `let pm = ...` / `let tm_tab` / `let mono_ms` 附近）加入：

```blood
    // B6c C-03: focus/DND linkage state + config (auto_dnd off by default).
    let fl_cfg = tidebar.focus_link.cfg_default()
    let fl_state = tidebar.focus_link.state_new()
    // Sync the top-level menu check state (remove this line if ⑥ is not applied yet).
    tidebar.bridge.Win.set_focus_sound(if fl_cfg.sound_on { 1 } else { 0 })
```

（`fl_cfg` 必须在使用前声明；因此 `run_app` 中 `set_focus_sound` 的启动同步放在这里，而不是 `set_middle_mode` 附近。）

### ④ `main.blood` 主循环：计时/番茄信号 → 提示音 + toast + DND 引导

当前块（`main.blood` ~1534-1538）：

```blood
        // C-03: advance timers/pomodoro; a finish signal repaints the timer panel.
        tidebar.timer.tick(mut tm, mono_ms)
        tidebar.timer.pomo_tick(mut pm, mono_ms)
        if tidebar.timer.consume_signal(mut tm) != 0 || tidebar.timer.pomo_consume_signal(mut pm) != 0 {
            repaint = true
        }
```

替换为：

```blood
        // C-03: advance timers/pomodoro; finish signals drive focus_link (chime/toast/DND).
        tidebar.timer.tick(mut tm, mono_ms)
        tidebar.timer.pomo_tick(mut pm, mono_ms)

        // 1) ordinary countdown finish: chime + pill/toast, never DND.
        let tsig = tidebar.timer.consume_signal(mut tm)
        if tsig != 0 {
            let fsig_t = tidebar.focus_link.on_timer_signal(fl_cfg)
            if tidebar.focus_link.signal_has(fsig_t, tidebar.focus_link.SIG_CHIME) {
                let _ = tidebar.bridge_fa.Native.beep(tidebar.focus_link.BEEP_ASTERISK)
            }
            if tidebar.focus_link.signal_has(fsig_t, tidebar.focus_link.SIG_PILL_TIMER) {
                // Existing timer finish repaint; if the central pill (S4) is merged, push the
                // local "计时结束" toast there. Never a Windows notification.
                repaint = true
            }
        }

        // 2) pomodoro finish signal: work -> break restores requested DND; break -> idle.
        let psig = tidebar.timer.pomo_consume_signal(mut pm)
        if psig != 0 {
            let focus_done = pm.last_done_phase == tidebar.timer.PHASE_WORK
            let fsig_p = tidebar.focus_link.on_pomo_signal(mut fl_state, focus_done, fl_cfg)
            if tidebar.focus_link.signal_has(fsig_p, tidebar.focus_link.SIG_CHIME) {
                let _ = tidebar.bridge_fa.Native.beep(tidebar.focus_link.BEEP_OK)
            }
            if tidebar.focus_link.signal_has(fsig_p, tidebar.focus_link.SIG_PILL_TIMER) {
                // Local toast / glass-island bounce hook (existing repaint at minimum).
                repaint = true
            }
            if tidebar.focus_link.signal_has(fsig_p, tidebar.focus_link.SIG_DND_RESTORE) {
                // We only requested guidance; never write the system DND key. Host may show a
                // local hint "专注结束，勿扰可在系统通知中心关闭" or reopen the guide.
                repaint = true
                let _ = tidebar.bridge_fa.Native.open_focus_settings()
            }
        }

        // 3) drive the linkage from the live Pomodoro phase (start work / enter break).
        let entering_focus = pm.running && pm.phase == tidebar.timer.PHASE_WORK
            && fl_state.phase != tidebar.focus_link.PHASE_FOCUS
        let prior_dnd = if entering_focus && fl_cfg.auto_dnd { focus_prior_dnd() } else { -1 }
        let fl_act = tidebar.focus_link.sync_pomo_state(mut fl_state, pm.phase, pm.running, prior_dnd, fl_cfg)
        if fl_act == tidebar.focus_link.ACT_DND_REQUEST_ENABLE {
            // Honest user-facing guidance only (auto_dnd is opt-in; default never opens Settings).
            let _ = tidebar.bridge_fa.Native.open_focus_settings()
        }
```

说明：
- **测试静音**：`win/focus_aux.cpp` 的 `tb_fa_beep` 在 `TIDEBAR_SILENT_BEEP=1` 或 `TIDEBAR_TEST_SILENT=1` 时直接返回 1 不调用 `MessageBeep`；自动化测试在启动 `tidebar.exe` 前设该环境变量即可完全无声（无需改 main）。
- `SIG_DND_RESTORE` 使用 `open_focus_settings()` 作为恢复引导；如果你希望恢复不自动弹设置窗（默认 auto_dnd=false 时此分支永不触发），把该行换成应用内 toast 即可。**绝不调用任何写注册表/系统专注的 API**。
- 番茄到点 `pomo_consume_signal` 已由 `on_pomo_signal` 去重（`signal_latched`），主循环也只在 `psig != 0` 时处理；`sync_pomo_state` 在 auto-advance 进入休息时自动重装 latch，下一轮专注自动重新请求（若 `auto_dnd` 开且系统通知仍开）。
- 睡眠唤醒：`mono_ms` 若来自真实单调时钟（QPC），`timer.tick/pomo_tick` 已用 `pomo_remaining_ms` 的 `max(0, now-since)` 校正；若宿主改为逐帧累加 `mono_ms`（当前 `mono_ms += dt_ms`），请在检测到 `sanitize_dt_ms(raw_dt)` 被钳制（`raw_dt > 5000` 或 `< 0`）时用 `elapsed_real` 按真实经过时间推进 `mono_ms`：
  ```blood
  // 若 HOST 提供真实单调时间（例如 bridge.Win.unix_now 毫秒或 QPC 桥），替换 mono_ms += dt_ms：
  // let now_mono: i64 = ...; mono_ms += tidebar.focus_link.elapsed_real(prev_mono, now_mono); prev_mono = now_mono;
  ```
  现有 `main.blood` 的 `mono_ms += dt_ms` 会在睡眠后少计；若暂不改时钟源，`timer.tick` 仍不会误报/负值（累计 dt 不包含睡眠时间），契约如实标注：完整睡眠校正需要宿主提供单调时钟差值（`bridge_fa` 不新增时钟接口；可用 `Win.unix_now()` 秒 × 1000 与上一帧做 `elapsed_real`，或由 integrator 提供 QPC 毫秒桥；宽限期内 `mono_ms += dt_ms` 仍可用）。

### ⑤ `panel_id == 4` 番茄暂停/跳过的状态清理（可选但推荐）

当前 `panel_id == 4` 点击分支（`main.blood` ~2528-2548）：在 `wid == 20` 的 pomo 分支后与 `wid >= 0` 前加：

```blood
                        } else if wid == tidebar.panel_timer.ID_SKIP {
                            let _ = tidebar.focus_link.on_pomo_reset(mut fl_state)
                            let _ = tidebar.panel_timer.click(wid, mut tm, mut pm, mono_ms)
                            repaint = true
                        } else if wid >= 0 {
```

并在 `wid == 20` 的 `tm_tab == 1` 分支调用 `click` 之后加：

```blood
                                if !pm.running {
                                    tidebar.focus_link.on_pomo_pause(mut fl_state)
                                }
```

（Home 的 `act == 403` `pomo_start` 不需要改：下一帧 `sync_pomo_state` 检测到 running WORK 会自动 `pomo_focus_begin`。）

### ⑥ 菜单 cmd 319「到时提示音 开/关」（顶级菜单，不进「面板与工具」）

`win/comp_host.cpp`（共享文件；若其他 worker 已改菜单请合并）：

1. 全局区（`int g_task_mode = 0;` 附近）加：
```cpp
// C-03/B6c: finish chime toggle state for the top-level 319 menu item.
int g_focus_sound = 1;
```
2. 导出（`tb_set_taskbar_mode` 附近）加：
```cpp
__declspec(dllexport) void tb_set_focus_sound(int32_t on) { g_focus_sound = (on != 0) ? 1 : 0; }
```
3. 菜单顶层（`tb_menu` 里 `AppendMenuW(m, MF_POPUP | ... L"安全与任务栏");` 之后、hidden/退出项之前）加：
```cpp
        // C-03/B6c: timer finish chime toggle (top-level, NOT inside 面板与工具).
        AppendMenuW(m, MF_STRING | (g_focus_sound ? MF_CHECKED : MF_UNCHECKED), 319, L"到时提示音 开/关");
```
4. `src/bridge.blood` 的 `extern service Win` 里加一行：
```blood
    fn set_focus_sound(on: i32) = "tb_set_focus_sound";
```
5. `main.blood` 的 `cmd` 分发（`cmd == 302` 之后或 `cmd == 280` 之前）加：
```blood
                    } else if cmd == 319 {
                        fl_cfg = tidebar.focus_link.cfg_toggle_sound(fl_cfg)
                        tidebar.bridge.Win.set_focus_sound(if fl_cfg.sound_on { 1 } else { 0 })
                        repaint = true
```
（启动同步已放在 ③ 的 `fl_cfg` 声明之后：`tidebar.bridge.Win.set_focus_sound(if fl_cfg.sound_on { 1 } else { 0 })`；若尚未接 ⑥，先删掉 ③ 里那一行。）
6. 若 `comp_host.cpp` 不便加 `g_focus_sound`/导出，最小替代：顶级菜单改为静态 `AppendMenuW(m, MF_STRING, 319, L"到时提示音 开/关");`，去掉导出与 `set_focus_sound` 调用，仍满足 cmd 319 顶级切换。

可选设置页「专注联动」入口：在 S7 的 `panel_settings` 页 5/新分类里加两行布尔开关，点击时分别 `fl_cfg = tidebar.focus_link.cfg_toggle_auto_dnd(fl_cfg)`（默认 false，开启后专注开始才引导 `ms-settings:quiethours`）与 `cfg_toggle_toast(fl_cfg)`；配置可临时只存运行时（`settings.blood` 不在 B6c 文件范围）。

---

## 3. 验收对照

| PRD C-03 / 任务要求 | 落点 |
|---|---|
| 番茄专注期间开启勿扰、结束恢复，且禁止破坏系统专注配置 | `focus_link`：仅 `auto_dnd && prior_dnd==1` 才请求/占有；`prior_dnd==0` 或 `auto_dnd=false` 永不请求/恢复；`focus_aux` 只读查询 + 打开设置页引导，零写注册表 |
| 到时玻璃岛弹跳 + 提示音（系统提示音，可静音）+ 本地 toast | `on_timer_signal` / `on_pomo_signal` → `SIG_CHIME`/`SIG_PILL_TIMER`；`tb_fa_beep` 用 `MessageBeep`；`sound_on` 静音；main 接 `repaint/toast` |
| 睡眠唤醒按真实经过时间校正不误报 | `elapsed_real`（回拨 0、睡眠保留真实跨度）+ `sanitize_dt_ms`（帧 delta 0..5000）；契约 ④ 说明宿主时钟源替换点 |
| Blood 单测状态机（开始/暂停/继续/重置/完成/睡眠时钟跳变） | `blood test -k focus_link` 22/22（含开始、暂停、重置、完成、latch、DND 保护、时钟跳变、F-02 一次性提醒） |
| 探针只读、无响铃无设置弹窗 | `verify-focus-aux.py` 18/18：默认不调 beep；`--allow-beep` 仅在 `TIDEBAR_SILENT_BEEP=1`/`TIDEBAR_TEST_SILENT=1` 下运行；`open_focus_settings` 只取地址不调用 |
| F-02 阈值提醒一次与恢复 | `once_reminder_due` + `reminder_key` + `REMINDER_INTERVAL_MS=30min` / `REMINDER_THRESHOLD_PCT=15` |
| cmd 319 顶级菜单入口 | 契约 ⑥：`comp_host.cpp` 顶层「到时提示音 开/关」+ `main.blood` 切换 `fl_cfg.sound_on` |

**验证记录**：`blood check` ok；`blood test -k focus_link` 22/22；`python tools/verify-focus-aux.py` 18/18；契约 Blood 片段（provide/needs/helper/状态/信号块）将在隔离副本 `blood check` 复核（见 status）。
