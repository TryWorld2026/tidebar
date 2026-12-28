# CONTRACT — B4d：PRD M4 键盘硬门禁自动化 `tools/verify-m4-keys.py`

> 子工作树：`TryWorld2026/b4-soak-release`（`git merge main` 到 `075f505`）
> 提交：`e25e9f7 feat(m4-keys): safe Win-key/Win+combo 50-press stress gate (Win+L skipped by default, no UAC)`
> 新增文件（仅 1 个；未改任何现有文件）：`tools/verify-m4-keys.py`
> 未创建可选的 `tools/probe_admin_fg.cpp`：非管理员进程无法伪造 elevated token；真实提权前台只能靠 `ShellExecute runas`（会弹 UAC，红线禁止）→ 采用静态代码检查 + 可选 `--run-elevated-self`（见 §3）。
> 状态文件：`E:/CodingXM/Tidebar/.collab/prd-wave/status/b4d-m4-keys.md`

---

## 0. 给 lead 的门禁命令（需安静桌面、无其它 `tidebar.exe`）

```powershell
# 默认安全模式（== --selftest）：只跑纯逻辑测试，不启动 Tidebar、不注入任何按键
python tools/verify-m4-keys.py --selftest

# 实机 M4 键盘门禁（显式 --run 才会启动 Tidebar 并注入按键；Win+L 默认跳过）
python tools/verify-m4-keys.py --run
# 产物：docs/verify/m4-keys-report.json（stdout 同步打印 PASS/FAIL/SKIPPED_BY_SAFETY 分项与 SUMMARY）

# 可选调参（默认 5 轮 × 10 = 每组合 50 次；按键 25ms 保持 / 45ms 间隔 / 150ms 轮间隔）
python tools/verify-m4-keys.py --run --rounds 5 --per-round 10
```

- **没有 `--run` 就绝不会注入按键或启动 Tidebar**（脚本默认 `--selftest`）；`--run` 与 `--selftest` 同时给会报错退出 2。
- `--run` 前预检：`dist/tidebar.exe` 存在；`tasklist` 无其它 `tidebar.exe`（有则报错退出，不强杀）；仅 Windows。
- 退出码：任何 FAIL → 1；仅 PASS + SKIPPED_BY_SAFETY → 0；参数/预检错误 → 1/2。

---

## 1. 安全红线实现（逐条）

| 红线 | 实现 |
|---|---|
| **绝不自动发送 `Win+L`** | 默认连击计划=`win_tap`、`win+e`、`win+r`、`win+d`、`win+1`；`win+l` 不进入计划，并在结果与 JSON 中如实写 `SKIPPED_BY_SAFETY`：「Win+L 自动连击因防锁屏默认跳过（避免把用户锁在屏幕外）」+ `skipped_by_safety: ["win+l"]`。只有显式 `--allow-win-l` 才启用，且**只发一次**（发送后工作站立即锁屏，为避免在锁屏界面继续打字/输入焦点，脚本跳过后续键盘检查并记为 SKIPPED，报告标注 `explicit_allow_win_l: true`）。 |
| **只清测试新开的系统窗口** | 运行前快照所有可见顶层窗口 hwnd `preexisting`；每轮与最终清理只对 `hwnd ∉ preexisting`、`hwnd ∉ protected`（Tidebar 主窗、锚点 dummy）且满足：① `#32770` 且标题含 `运行`/`Run`；② `CabinetWClass`/`ExploreWClass` 的窗口 post `WM_CLOSE`（必要时仅对前台 Run 对话框发 Esc）。**绝不关闭 pre-existing 资源管理器窗口**（selftest 断言 pre-existing 的 `CabinetWClass`/`#32770` 永不被选中、protected 永不选）。不按进程名杀任何进程、不用 taskkill。 |
| **人类快按节奏** | 键保持 25ms、按键间隔 45ms、轮间隔 150ms；5 轮 × 10 = 50 次/组合（`--rounds/--per-round/--hold-ms/--gap-ms/--round-gap-ms` 可调，`validate_pacing` 边界：rounds 1–20、per-round 1–50、hold 10–200ms、gap 20–500ms、round-gap 50–2000ms）。每次按键后 300ms 内观测 Tidebar 窗口高度是否 > 180 DIP（开始菜单误弹检测）。 |
| **清理与恢复** | 开始前最小化 Orca（`Chrome_WidgetWin_1`/`Orca`）；备份 `%APPDATA%\Tidebar` 并清空后以 `TIDEBAR_TEST_KEYS=1`、`TIDEBAR_NO_IMPORT=1` 启动 `dist/tidebar.exe --reset`。finally：停掉仅本脚本启动的 Tidebar（WM_CLOSE，超时 kill）与锚点 dummy；若锚点被测试最小化则 `Win+D` 还原（兜底 `SW_RESTORE`）；恢复 Orca 并 `SetForegroundWindow`；还原 `%APPDATA%\Tidebar`；删除临时目录。 |
| **不弹 UAC** | 从不调用 `ShellExecute runas`/`runas`/提权；管理员前台放行用静态检查（§3）。 |
| **不读写剪贴板、不杀 explorer** | 脚本不碰剪贴板；清理只发 `WM_CLOSE`/Esc 给新开的 Run/Explorer 窗口，绝不终止 `explorer.exe` 或任何用户进程。 |
| **Win+1 的诚实说明** | 当前 `main.blood` `hotkeys.config(11)` 未启用 `CFG_WIN_TABLE`，`Win+1..9` 放行给 Windows（会激活/启动任务栏首个固定应用）。脚本记录新出现的非 Run/Explorer 窗口到 `untracked_new_windows`，**不强关**（避免误关并发出现的用户窗口）；建议在安静桌面运行，若 Win+1 拉起固定应用请在报告里查看该字段。Tidebar 接管 `Win+数字` 时同一检查仍有效（只断言不误弹开始菜单）。 |

---

## 2. `--run` 检查项与判定

环境要点：`keybd_event` 注入（带 `LLKHF_INJECTED`），`win/hotkeys.cpp` 仅在 `TIDEBAR_TEST_KEYS=1` 时接受注入键（与 `verify-switcher.py` 相同方式）；启动参数 `--reset`。锚点窗口 = 编译 `tools/dummy_window.cpp` 得到 `M4KeysAnchor`（`DockProbeWindowClass`），用于 Win+D 最小化/还原观测与前台恢复。

| 项 | 做法 | PASS 判据 |
|---|---|---|
| Win 单按 ×50 | 每轮 10 次：聚焦锚点 → 按 Win（25ms）→ 300ms 内等 Tidebar 高度 >180 → Esc 关闭回 bar；每轮结束清 Run/Explorer、间隔 150ms | 50/50 都打开开始菜单且关闭成功（`opened==50 && close_fail==0`） |
| Win+E ×50 | 每按 1 次观测 300ms 内 Tidebar 不展开；每轮结束统计新 `CabinetWClass/ExploreWClass` 并全部 WM_CLOSE | 无误弹（`misfires==0`）且每轮至少出现 1 个新资源管理器窗口（`rounds_with_explorer==5`） |
| Win+R ×50 | 同上；每轮结束检测新 `#32770` 标题含 `运行`/`Run` 并清理（WM_CLOSE，必要时 Esc） | 无误弹且每轮至少出现 1 个 Run 对话框；`closed_new_run` 记录；无残留 |
| Win+D ×50 | 每按 1 次在 450ms 内断言锚点窗口 `IsIconic` 与奇偶期望一致（第 1 次最小化、第 2 次还原…）；每轮后确保锚点非最小化 | 无误弹且 50/50 交替正确；桌面不留在全最小化 |
| Win+1 ×50 | 每按 1 次观测 300ms 内 Tidebar 不展开；每轮清 Run/Explorer；非 Run/Explorer 新窗口只记录不关 | 无误弹（`misfires==0`） |
| Win+L | 默认 `SKIPPED_BY_SAFETY`；`--allow-win-l` 时只发 1 次并锁屏（后续检查 SKIP） | 默认 SKIPPED；显式允许时 PASS（标记 `explicit_allow_win_l`） |
| 压力后键盘未锁死 | `GetAsyncKeyState(VK_LWIN)` 未按下；再发一次 Win 单按必须仍能打开开始菜单然后 Esc 关闭 | 两者均真 |
| 系统窗口清理 | 结束时 `remaining_new` 为空（新 Run/Explorer 均关闭） | PASS；`closed_new_run`/`closed_new_explorer`/`untracked_new_windows` 记录在报告 |
| 桌面恢复 | 锚点窗口非最小化（必要时 Win+D / SW_RESTORE） | PASS |
| Tidebar 干净关闭 | WM_CLOSE 退出码 0 | PASS |

`--run` 期间任何 `_stress_*` FAIL 不会中止后续项（继续收集），最终 `result = FAIL`、退出码 1。

报告 JSON（`docs/verify/m4-keys-report.json`）结构：
```jsonc
{
  "script": "tools/verify-m4-keys.py", "mode": "run",
  "pacing": {"key_hold_ms":25,"key_gap_ms":45,"round_gap_ms":150,"rounds":5,"per_round":10,"total_per_combo":50},
  "safety": {"win_l_default":"SKIPPED_BY_SAFETY","allow_win_l":false,"uac_never_used":true,
             "only_closes_new_run_and_explorer":true,"explicit_run_flag_required":true},
  "results": [{"name":"...","status":"PASS|FAIL|SKIPPED_BY_SAFETY","detail":"...","metrics":{...}}],
  "admin_foreground_test": {"mode":"STATIC_CODE_CHECK","source":"win/hotkeys.cpp","checks":{...},
                            "elevated_self_requested":false,"self_elevated":false,"note":"..."},
  "system_windows": {"closed_new_run":0,"closed_new_explorer":0,"remaining_new":[],"untracked_new_windows":[]},
  "keyboard_not_wedged": true, "desktop_restored": true,
  "summary": {"passed":N,"failed":0,"skipped_by_safety":1},
  "result": "PASS"
}
```

---

## 3. 管理员前台放行测试边界（B-03 / PRD §7.4；绝不弹 UAC）

- 真实场景要求：前台窗口属于提升权限进程、Tidebar 自身非管理员。普通非管理员脚本**无法**凭空创建 elevated 进程/令牌（除非弹 UAC），也无法伪造 `TokenElevation`；因此本脚本**不申请提权**。
- 实际采用：`admin_foreground_test.mode = "STATIC_CODE_CHECK"` —— 运行期读取 `win/hotkeys.cpp` 并断言（同时纳入 `--selftest`，当前 8/8 检查全真）：
  `TokenElevation`、`query_pid_elevated`、`self_elevated`、`foreground_blocks_us`、`if (foreground_blocks_us())` 分支、该分支内 `CallNextHookEx` 放行（非上述名称的空壳）、`TIDEBAR_TEST_KEYS`+`injected_ok`+`LLKHF_INJECTED` 测试注入开关、`owns_win_combo` 默认放行系统组合（`Win+E/R/D/L` 不吞）且 hook 末尾对系统组合 `CallNextHookEx`。
  - 说明该 guard 的实际语义（读源码）：`ll_proc` 在 `if (foreground_blocks_us())` 时对所有按键（down/up）直接 `CallNextHookEx` 并清理 `g_swallowed`/Win/Alt 状态；`foreground_blocks_us()` 用 `GetForegroundWindow` → `GetWindowThreadProcessId` → `OpenProcessToken`+`GetTokenInformation(TokenElevation)` 判断前台进程是否提权，且 `self_elevated()` 为真时直接返回 false（自身管理员则正常接管）。
- 可选 `--run-elevated-self`：仅当**用户自己从管理员终端启动本脚本**时生效；否则记录 SKIPPED（不申请 UAC）。即使生效，脚本派生的锚点与 Tidebar 也同为提权 → 不会触发「非管理员自身 + 提权前台」的放行分支；报告明确标注仅作环境冒烟，真实放行结论以 `STATIC_CODE_CHECK` 为准。
- 未创建 `tools/probe_admin_fg.cpp` 的原因同上（无法伪造 elevated token；`ShellExecute runas` 会弹 UAC，禁止）。

---

## 4. `--selftest`（默认模式；实测 16/16 PASS，未启动 Tidebar、未注入按键）

覆盖：默认连击计划 5 个安全组合且不含 `win+l`；`win_l_safety_entry(False)` 为 `SKIPPED_BY_SAFETY` 且文案含「防锁屏/Win+L」；`--allow-win-l` 计划末项为 dangerous `win+l`；组合键序列 `win_tap=[WIN]`、`win+e=[WIN,E]`、`win+l=[WIN,L]` 且非法组合抛错；默认节奏 5×10=50 / 25/45/150ms 合法、6 组越界参数被拒；Run 对话框识别（`#32770` + `运行`/`Run`，非 Run `#32770` 拒绝）；Explorer 类识别；窗口差集清理集合（pre-existing 的 explorer/Run 永不被选，protected 不选，新 Run/Explorer 选中，新 Notepad 不选）；`unexpected_new_windows` 集合；对真实 `win/hotkeys.cpp` 的静态 guard 检查全真、对仅含函数名的死壳文本全假（不误判）；报告装配计数（PASS+SKIPPED→PASS；含 FAIL→FAIL）；默认模式为 selftest、`--run` 启用输入、`--run --selftest` 互斥。

本 worker 实际运行：`python tools/verify-m4-keys.py --selftest` → `SELFTEST PASS 16/16`；`python tools/verify-m4-keys.py --help` OK；`python -m py_compile tools/verify-m4-keys.py` OK。**未运行 `--run`**（会注入真实 Win 键/打开系统窗口；留给 lead 安静桌面执行）。

---

## 5. 已知限制 / 注意

- `Win+E` 判定每轮至少出现 1 个新 `CabinetWClass/ExploreWClass`；若某 Windows 版本把 `Win+E` 改为复用已有窗口/新标签而非新窗口，需放宽 `_stress_explorer_combo` 的 `rounds_with_explorer` 判定（阈值已显式写出，报告保留 `closed_new_explorer`/`misfires` 原始值）。
- `Win+R` 的 Run 对话框标题必须含 `运行`（zh-CN）或 `Run`（en）；其它语言系统需在 `is_run_dialog` 增加该语言标题（当前本机 zh-CN）。
- `Win+D` 用锚点 dummy 的 `IsIconic` 奇偶断言；若系统关闭了窗口最小化动画/组策略禁用 Win+D 热键，会 FAIL 并给出 `toggle_parity` 详情。
- `Win+1`: 当前构建把 `Win+1..9` 交给系统（`hotkeys.config(11)` 未含 `CFG_WIN_TABLE`）；它会激活/启动任务栏首个固定应用。因此脚本**不关**非 Explorer 的新窗口，只记入 `untracked_new_windows`；建议在安静桌面运行，若出现意外应用窗口由 lead 查看报告确认。
- 每次 `--run` 约 2–4 分钟（50 次 Win 单按各含开/关面板 + Win+E/R 每轮清理 10 个窗口）。
- `--run` 需在无其它 `tidebar.exe` 的独占桌面执行；脚本只终止自己启动的 Tidebar 与锚点进程，绝不 `taskkill /IM explorer.exe` 或杀用户进程。
