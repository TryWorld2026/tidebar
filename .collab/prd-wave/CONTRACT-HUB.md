# CONTRACT-HUB — 主线 Hub worker 交付契约

分支：`TryWorld2026/hub-main`（基点 `main` @ `7886c88`，未 push、未 merge main）。提交：`8c9efbd0c3`（代码/脚本）、`6b46b24d2e`（X-07 证据截图）。
所有者文件（本分支只改这些）：`src/main.blood`、`win/comp_host.cpp`、`win/native.h`、`win/win_enum.cpp`、`win/hotkeys.cpp`（规范允许并在此列明）、`src/bridge.blood`、`src/hotkeys.blood`、`src/survival_bridge.blood`、`win/survival.cpp`、`src/switcher.blood`、`src/switcher_bridge.blood`；新建 `tools/verify-x07-parity.py`、`tools/verify-survival-cli.py`。
未改动：`src/panel_*.blood` 全部、`package.blood`、`win/input.cpp`（无需改）、`src/input.blood` 无。

---

## 1. X-07 / D-01 / B-04 切换器（gliding frame + Esc 焦点归还 + 点击直切）

### 1.1 选中框弹簧滑动（`src/switcher.blood` + `src/main.blood`）
- 纯逻辑新增（`tidebar.switcher`）：
  - `pub const FOLLOW_OMEGA: f32 = 22.0`、`pub const FOLLOW_ZETA: f32 = 0.82`（QUALITY-TOKENS `follow`）。
  - `pub fn follow_period(speed: i32, reduced: bool) -> f32`：`2π / (22 * k)`，speed 0 快 k=1.4 / 1 标准 1.0 / 2 慢 0.72；reduced 返回 0.05（实际路径不走弹簧，直接 snap）。
  - `pub fn follow_zeta(motion: i32, reduced: bool) -> f32`：Springy = 0.82；Calm / reduced = 1.0。
- `switcher_run(p, reduced, sel_period, sel_zeta)`：原来 `cur_period * 0.70, 0.82` 改为上面的 follow token；首帧仍用 `physics.spring2(init_rect)` snap；reduced/`--no-anim` 每帧 `spring2(target)` 直接到位；选中/过滤/Delete 网格变化都从当前弹簧位置/速度重定目标。
- `draw_switcher` 选中环：`glow(accent α0.08)` + 淡底 `rr(accent α0.09)` + 2px accent 外环 + 1px accent α0.42 内细线；只画在弹簧中心/尺寸上，卡片布局矩形与 `thumb_rect` 不变（DWM 缩略图不抖）。
- 开/关第一帧 `record_foreground()` 在 `scan()` 之前；commit 不做任何归还。

### 1.2 Esc 取消归还焦点（新 FFI）
- `win/win_enum.cpp`（`namespace tbenum`）：静态 `g_sw_prev_fg`；`sw_record_foreground()` 记录 `GetForegroundWindow()`（忽略自身 HWND/Tidebar）；`sw_restore_foreground() -> int` 对有效 HWND 调 `bring_to_front`（内部 `ShowWindow(SW_RESTORE if iconic)` + `AttachThreadInput` + `SetForegroundWindow/BringWindowToTop/SetActiveWindow`），成功返回 1。
- `win/native.h` 声明；`win/comp_host.cpp` 导出：
  - `tb_sw_record_foreground()` -> `tb_sw_record_foreground`（无返回值）
  - `tb_sw_restore_foreground() -> i32` -> `tb_sw_restore_foreground`
- `src/switcher_bridge.blood` 新声明 `record_foreground()` / `restore_foreground() -> i32`（同一 `tidebar.bridge_sw.Native` service，无需新 provide）。
- Esc 路径：钩子在 CFG_SWITCHER 打开时把 Esc 作为 `EV_SW_KEY(vk=0x1B)` 送给切换器；`EV_ESC` 观察路径也保留；两处均设 `cancel=true, done=true`，循环退出后（非 commit）调 `restore_foreground()`。commit（松开 Alt / Enter / 点击卡片）只走 `activate(entry)`，不归还旧焦点。
- 点击卡片：鼠标 down 设置 `pressed/sel`，up 同卡即 `commit=true` 并激活关闭；点击 ×（title 行右端 `sw_close_hit` 先于 `hit_card` 判定）发 `SC_CLOSE` + `remove`，保持切换器打开（回归保持）。

### 1.3 验证
- `blood test -k switcher` 7/7（含新增 follow token 测）。
- `tools/verify-switcher.py` 18/18（回归）。
- 新增 `tools/verify-x07-parity.py` 13/13：截图像素定位 accent 选中环（缩略图横向带内只含环左右边，避开 title 行数字徽标）证明首帧 snap、Shift+Alt+Tab 中间帧环中心严格位于两卡中心之间（如 284.4 → 558.7 → 833.2）并收敛；Esc 取消后 `GetForegroundWindow()` 回到打开前窗口（含打开期间焦点被另一 dummy 抢走再归还的强测）；PostMessage 点击卡片 3 直接激活并关切换器；点击 × 只关窗且保持 overlay 打开；`--no-anim` 立即到位。新截图：`docs/verify/m1/x07-open.png`、`x07-gliding-mid.png`、`x07-settled.png`（如未随提交保留见 git log）。
- 脚本运行前最小化所有 `Chrome_WidgetWin_1` + 标题 `"Orca"` 的窗口（`ShowWindow(h,6)`），finally `ShowWindow(h,9)` 恢复；备份并恢复 `%APPDATA%\Tidebar`。
- 注意：低层钩子吞掉 Alt 释放后 `GetAsyncKeyState(VK_MENU)` 可能残留 down（基线已有行为；下一次物理 Alt 或脚本可清），连续跑 GUI 脚本前若做过 Alt+Tab 测试需先补发 Alt down/up，否则后续 Esc 会被系统当成 Alt+Esc（测试脚本团队注意，非产品代码回归）。

---

## 2. A-03 / X-11 / PRD M2 生存闭环安全接线

### 2.1 新 C++ FFI（全部在 `win/survival.cpp` `extern "C"`，`tb_surv_*`；`src/survival_bridge.blood` 已声明）
| Blood (`tidebar.bridge_surv.Native`) | C 导出 | 说明 |
|---|---|---|
| `self_pid() -> i32` | `tb_surv_self_pid` | 当前进程 pid |
| `pid_alive(pid) -> i32` | `tb_surv_pid_alive` | 进程存活探测 |
| `write_recovery(ptr_addr,byte_len) -> i32` | `tb_surv_write_recovery` | 原子写 `recovery.json`（tmp+flush+MoveFileEx+回读大小校验），1=已落盘 |
| `read_recovery(mut out:[u8]) -> i32` | `tb_surv_read_recovery` | 读取 `recovery.json` 字节数 |
| `remove_recovery() -> i32` | `tb_surv_remove_recovery` | 删 `recovery.json`/`heartbeat.txt` |
| `taskbar_hide(mock) -> i32` | `tb_surv_taskbar_hide` | 先校验 `recovery.json` 非空，再原子写 `taskbar.txt`（hidden/mode/pid/tray_visible/abm_state/work/ts）并校验；成功后隐藏 `Shell_TrayWnd`+`Shell_SecondaryTrayWnd`；mock 只写文件+追加 `mock.log` `hide(mock)`，绝不动真实任务栏 |
| `taskbar_restore() -> i32` | `tb_surv_taskbar_restore` | 非 mock `ShowWindow(SW_SHOW)` 主/副任务栏；mock 只记 `restore(mock)`；删 `taskbar.txt` |
| `heartbeat() -> i32` | `tb_surv_heartbeat` | 每 500ms 触碰 `heartbeat.txt`（替换模式主循环） |
| `quit_running() -> i32` | `tb_surv_quit_running` | 向 `TidebarGlassWnd` Post `WM_CLOSE` |
| `confirm_replace() -> i32` | `tb_surv_confirm_replace` | `MessageBoxW` 需确认（默认否） |
| `guard_run() -> i32` | `tb_surv_guard_run` | `--guard` 阻塞看门狗（无 UI/不建窗口）：每 150ms 读 `recovery.json`；若 marker 消失则退出 0；owner pid 死亡或 heartbeat mtime >4s（或无 heartbeat 超过启动 6s）则恢复任务栏并清 marker 后退出（mock 记 `restore(guard-mock)`，不碰真实任务栏） |

状态目录：`TIDEBAR_SURVIV_DIR` 覆盖，否则 `%LOCALAPPDATA%\Tidebar`；文件 `recovery.json`（`survival.encode_record` 生成的 JSON）、`taskbar.txt`、`heartbeat.txt`、`mock.log`。
`TIDEBAR_SURVIV_MOCK=1`：全程 mock（状态文件照写临时目录/README 约定），`Shell_TrayWnd` 不被隐藏/显示（读取只读状态安全）。

### 2.2 `src/main.blood` CLI 与主循环
- `run_app()` 最前（在 `tidebar.bridge.Win.init` / 单实例 Mutex **之前**）：用 `survival.parse_args(surv_args(args))` 解析（`surv_args` 仅挑出 `--restore/--quit/--guard/--trial/--try/--mode/--minimized/--keep-data/--uninstall` 及其值，UI flags 不干扰）：
  - `restore`：`surv_restore_all()`（`taskbar_restore` + `remove_recovery`）→ `return 0`，不启动 UI、不受 Mutex 阻挡。
  - `quit`：`quit_running()` 发 `WM_CLOSE`，随后 `surv_restore_all()` → `return 0`（运行中实例收到 WM_CLOSE 后自身清理也会恢复）。
  - `guard`：`guard_run()` → `return 0`（不启动 UI/Mutex）。
  - `invalid`（如坏 `--trial=abc`、冲突参数）：`return 2`。
- 启动模式：`scli_act == "trial"` → 共存模式运行（**绝不隐藏任务栏**），`trial_limit_ms` 取 `TIDEBAR_SURVIV_TRIAL_MS`（测试专用毫秒覆盖）否则 `survival.trial_seconds(cli.trial_minutes)*1000`；主循环累计 `dt_ms`，到期 `break` → 清理 `surv_restore_all()` → `Win.close()` → `return 0`。
  - 注：任务书写明 `--trial` 以共存模式运行（不隐藏），与模块 `hides_taskbar(MODE_TRIAL)=true` 的完整 PRD 替代式试用不同；按任务安全要求落地共存试用 + 到期恢复退出，模块函数未改。
- `scli.mode == MODE_REPLACE`（`--mode=replace`）→ `surv_begin_hide(MODE_REPLACE, guard=true, mock)`：`spawn_guard` → 写 `recovery.json`（`started_taskbar_hidden=false`）→ `taskbar_hide` → 成功后写回 `started_taskbar_hidden=true` → `heartbeat()` → 启动 `TaskbarCreated` 监听；任一步失败则回滚（restore + remove + kill guard），绝不隐藏。
- 主循环（仅 `task_mode != 0` 时）：每 500ms `heartbeat()`；`taskbar_created_pending()` 为 1 时重新 `taskbar_hide`（`taskbar_hide` 再次校验 `recovery.json` 存在，外部已恢复则拒绝再隐藏）。
- 退出清理（`WM_CLOSE`、`--quit`、trial 到期、热键后退出）：若 `task_mode!=0 || task_guard_pid>0 || trial_active || surv_markers_present()` → `surv_restore_all()` + kill guard。
- `menu_task_mode` 变化时调用新 Win FFI `tidebar.bridge.Win.set_taskbar_mode(mode)`（子菜单勾选，0 共存 / 1 替代）。

### 2.3 菜单（`win/comp_host.cpp` `tb_menu` kind 0，Dock 右键菜单）
新顶级子菜单 **「安全与任务栏」**（不改「面板与工具」，其 11 项硬编码断言保持不变）：
- `cmd 300` `共存模式（默认·推荐）`（勾选当 `g_task_mode==0`）：若隐藏/有 guard 则恢复并结束 guard，`task_mode=0`。
- `cmd 301` `隐藏系统任务栏（需确认）`（勾选当 `g_task_mode==1`）：先 `confirm_replace()`（默认按钮否）→ `surv_begin_hide`（guard + recovery.json + taskbar.txt + hide，mock 安全）。
- `cmd 302` `立即恢复系统任务栏`：当前隐藏或有 marker 时 `surv_restore_all()`；清 marker/guard；`task_mode=0`。
- 新 C 导出 `tb_set_taskbar_mode(i32)`（`win/comp_host.cpp`），`src/bridge.blood` `Win.set_taskbar_mode(mode)`。
- 编号：`300..302` 已用；`292..299`、`303..309` 仍空闲（Hub 段）。`310/311/312` 留给音频/日历/Stash，未触碰。App 菜单（kind 1）既有逐窗口切换 `300+i` 是另一套返回值，与 Dock 菜单 cmd 不冲突。

### 2.4 保底热键 Ctrl+Alt+Shift+R（`win/hotkeys.cpp` + `src/hotkeys.blood` + `src/main.blood`）
- `win/hotkeys.cpp`（规范允许修改，已列明）：新增 `K_RESTORE = 9`；`ll_proc` 在 `cfg == 0` 检查**之前**匹配 `vk=='R'` 且 Ctrl+Alt+Shift 全按下（按下沿 push `K_RESTORE(vk 'R', flags=mods)`，吞掉 down+up），即使 `tb_hotkeys_config` 为 0/关闭其他热键也生效。
- `src/hotkeys.blood`：`EV_RESTORE = 9`、`Intent.EmergencyRestore`、`event_intent` 映射、`intent_action` → `ACT_EMERGENCY_RESTORE`（默认表已有 `Ctrl+Alt+Shift+R` 项）；新增单测。
- `src/main.blood` 主循环 `match hint` 新增 `EmergencyRestore`：有隐藏/marker 时 `surv_restore_all()` + 结束 guard；`task_mode=0`；`panel_id=0; pan_vis=0; prev_on=false; ov_on=false; set_key_mode(0)`；若 trial 中则 `trial_exit=true`（下一帧退出恢复）；不退出主程序。
- 验证：`tools/verify-survival-cli.py` 第 9 项 mock replace + 注入 Ctrl+Alt+Shift+R → marker 清除 + `restore(mock)` 日志 + 进程存活；关闭退出 0。

### 2.5 验证（`tools/verify-survival-cli.py`，全程 `TIDEBAR_SURVIV_MOCK=1` + 临时 `TIDEBAR_SURVIV_DIR`，不隐藏真实任务栏）
21/21：
1. `--restore` 无实例：exit 0、清 `recovery.json`/`taskbar.txt`、`mock.log` 有 `restore(mock)`、无 UI。
2. `--quit` 无实例：exit 0 清 marker。
3. `--trial=abc` / `--restore --quit`：exit 2、无 UI。
4. `--mode=replace` mock：`recovery.json` 字段（mode=1/pid/guard_pid>0/started_taskbar_hidden=true）、`taskbar.txt`（hidden/mode=mock/tray_visible/abm_state/work/ts）、真实 `Shell_TrayWnd` 仍可见、`hide(mock)` 日志、`WM_CLOSE` exit 0 恢复清 marker、guard 退出。
5. 仅杀主 pid 强杀：guard 4s 内恢复（`restore(guard-mock)`）清 marker，真实任务栏仍可见。
6. 实例运行中外部 `--restore`（绕过 Mutex）：exit 0、清 marker、`restore(mock)`，UI 实例保持存活随后 `WM_CLOSE` exit 0。
7. `taskkill /F /IM tidebar.exe` 双杀后 `--restore` 清 marker 且 `restore(mock)` 计数增加。
8. `--trial 1` + `TIDEBAR_SURVIV_TRIAL_MS=1600`：约 2s 到期 exit 0，无 `hide(` 日志（共存），`restore(mock)` 且 marker 清空。
9. Ctrl+Alt+Shift+R mock replace：marker 清除 + `restore(mock)`，进程存活、可正常关闭 exit 0。

---

## 3. 为后续接线预铺

- **surface 13 结论**：`TB_MAX_SURFACES = 16`（`win/native.h`），`tb_init` 的 `for (int i = 0; i < TB_MAX_SURFACES; ++i) build_surface(...)` 已创建 0..15 全部 surface（含 shadow/spec/geometry/atlas），`tb_set_surface(13, x,y,w,h,r,visible)` 与 `tb_draw_*` 直接可用，无需改 `comp_host.cpp`；`src/bridge.blood` `Win.set_surface(13,...)` 无范围限制。surface 13 仍留给中央胶囊 Pill（S4），14/15 备用。
- 菜单 cmd：`300..302` 已用（安全与任务栏）；`292..299`、`303..309` 空闲留给后续 Hub 面板/功能。不要往 `面板与工具` 里加条目（`verify-panels.py` 硬编码 11 项、`verify-startmenu.py` 也断言）。
- 新面板接线只需在 `main.blood` 的 `cmd` 分支增加 `panel_id=12/13/14`（surface 11 面板宿主，仍由 `pan_vis` 驱动）；`panel_*` public API 本轮未改。
- `src/main.blood` 新增 `needs { std.sys.Env }` 的私有 helper（`env_text/env_flag`）与 `surv_args/surv_begin_hide/surv_restore_all/surv_markers_present`；`run_app` 的 needs 已含 `std.sys.Env`、`bridge_surv.Native`、Arena，无需再改 `main()` 的 provide 栈（未新增 service）。
- 合并注意：本分支只改上述单写者文件；`win/hotkeys.cpp` 的 `ll_proc` 重排把 `is_down/is_up/vk/ts/mods/was_down` 计算与紧急热键判断移到 `cfg == 0` 早退之前（其他热键逻辑不变）；`win/survival.cpp` 新增的 helper 都放在匿名 namespace，未改既有 8 个导出实现。
- `package.blood` 无需新增 c_sources/libs（`shellapi.h/SHAppBarMessage` 在已有 `shell32` 链接里；`survival.cpp` 已在列表）。

---

## 4. 验证结果（本工作树，最后一次改动后）
- `blood check`: ok
- `blood test`: 484/484 passed（新增 switcher follow 1 测 + hotkeys emergency 1 测）
- `blood build -o dist/tidebar.exe`: ok
- `tools/verify-switcher.py`: 18/18
- `tools/verify-x07-parity.py`: 13/13
- `tools/verify-survival-cli.py`: 21/21（全程 mock）
- `tools/verify-taskbar.py`: 14/14（idle CPU 0.047–0.062s 边缘波动；静默窗口重跑通过）
- `tools/verify-panels.py`: 43/43（注意：跑过 Alt+Tab 脚本后若系统残留 Alt down 会导致截图面板 Esc 被系统当 Alt+Esc；先清 Alt 状态即 43/43）
- `tools/tests/m0_gate.py`（最小化 Orca 下跑 2 次，均 18/19，波动项不同、均非本分支改动引入）：
  - 第 1 次：仅 `verify_taskbar_regression` exit=1（`idle_cpu_near_zero` 0.062s > 0.05；其余 18 项含所有功能回归全 PASS）；单独复跑 `verify-taskbar.py` 14/14（idle 0.047s）。
  - 第 2 次：`verify_taskbar_regression` 14/14 PASS（idle 0.047s），仅 `verify_x02_regression` exit=1（重启后子菜单状态读取为空，其余 27 项 PASS）；单独复跑 `verify-x02.py` 36/36。
  - 按 lead 指令不再跑第 3 次全量 m0_gate，由 lead 在安静环境统一跑最终门禁。
- 全程未隐藏/显示真实任务栏（mock 断言 `Shell_TrayWnd` 保持可见）；未 push、未 merge main。
