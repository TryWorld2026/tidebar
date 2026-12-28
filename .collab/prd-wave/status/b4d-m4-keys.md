# B4d status — PRD M4 键盘硬门禁自动化 `tools/verify-m4-keys.py`

状态：**交付完成**（2026-12-29）；`--selftest` 16/16 PASS；**未运行 `--run`**（会注入真实 Win 键/打开系统窗口，按安全红线留给 lead 在安静桌面执行）。
分支：`TryWorld2026/b4-soak-release`（`git merge main` 到 `075f505`；本任务提交 `e25e9f7`）。
契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-B4D-M4-KEYS.md`

## 交付文件（仅 1 个新文件；未改任何现有文件）
- `tools/verify-m4-keys.py` — M4 Win 键 / Win 组合 50 连击硬门禁 + B-03 管理员前台放行静态检查。
  - 默认模式 = `--selftest`（纯逻辑，不启动 Tidebar、不注入按键）；只有显式 `--run` 才执行真实 GUI 连击。
  - `Win+L` 默认 `SKIPPED_BY_SAFETY`（防锁屏：「Win+L 自动连击因防锁屏默认跳过」）；仅 `--allow-win-l` 启用且只发 1 次（锁屏后跳过后续键盘检查）。
  - 默认连击：`win_tap`、`win+e`、`win+r`、`win+d`、`win+1`；5 轮 × 10 = 50 次/组合；键保持 25ms / 键间隔 45ms / 轮间隔 150ms（`--rounds/--per-round/--hold-ms/--gap-ms/--round-gap-ms` 可调，边界校验）。
  - 清理：仅关闭测试期间**新出现**的 Run 对话框（`#32770` 标题含 `运行`/`Run`）与新 Explorer 窗口（`CabinetWClass`/`ExploreWClass`）；运行前快照 `preexisting`，绝不动用户原有资源管理器窗口；不按进程名杀进程、不 taskkill、不杀 explorer、不碰剪贴板、绝不弹 UAC。
  - 恢复：最小化 Orca → finally 恢复并 `SetForegroundWindow`；锚点 dummy `M4KeysAnchor` 若被 Win+D 最小化则 Win+D/SW_RESTORE 还原；Tidebar 仅停自己启动的实例（WM_CLOSE 校验退出码 0）；备份/还原 `%APPDATA%\Tidebar`；删除临时目录。
  - 管理员前台放行：`admin_foreground_test.mode = "STATIC_CODE_CHECK"`——读取 `win/hotkeys.cpp` 断言 `TokenElevation`/`query_pid_elevated`/`self_elevated`/`foreground_blocks_us`、`if (foreground_blocks_us())` 分支内 `CallNextHookEx` 放行、`TIDEBAR_TEST_KEYS`+`injected_ok`+`LLKHF_INJECTED`、`owns_win_combo` 不吞系统组合；未创建可选 `probe_admin_fg.cpp`（非提权进程无法伪造 elevated token，`runas` 会弹 UAC）；可选 `--run-elevated-self` 仅在用户手动从管理员终端启动时冒烟（脚本+Tidebar 同为提权，不触发非管理员放行分支，报告如实标注；否则 SKIP 且不申请 UAC）。
  - 报告：`docs/verify/m4-keys-report.json`（pacing / safety / results[PASS|FAIL|SKIPPED_BY_SAFETY] / admin_foreground_test / system_windows / keyboard_not_wedged / desktop_restored / summary / result）；stdout `SUMMARY x passed, y failed, z skipped_by_safety`；无 FAIL 退出 0。

## 验证记录
- `python -m py_compile tools/verify-m4-keys.py` → OK
- `python tools/verify-m4-keys.py --selftest` → **`SELFTEST PASS 16/16`**（默认计划不含 win+l；win+l 条目 `SKIPPED_BY_SAFETY` 含「防锁屏」；`--allow-win-l` 末项 dangerous；组合键序列；节奏 5×10=50 合法与越界拒绝；Run/Explorer 识别；窗口清理差集（pre-existing/protected 永不选）；unexpected 新窗口；真实 `win/hotkeys.cpp` 静态 guard 全真 + 死壳文本被拒；报告装配；CLI 模式默认 selftest / `--run` 互斥）
- `python tools/verify-m4-keys.py --help` → OK
- **未运行 `--run`**（遵守安全红线；留给 lead）

## 设计要点 / 对接
- 复用 `tools/verify-panels.py` 的 `X`（wrect/scale_of/pump/ensure_focus/V.park_mouse）与 `tools/dummy_window.cpp` 编译锚点窗口；`keybd_event` 注入与 `verify-switcher.py` 一致，`TIDEBAR_TEST_KEYS=1` 让 `win/hotkeys.cpp` 接受注入键；`TIDEBAR_NO_IMPORT=1` + `--reset` 隔离配置。
- 当前 `main.blood` `bridge_keys.config(11)` = WIN_TAP|ALT_TAB|WIN_V：Win 单按由 Tidebar 接管打开开始菜单；`Win+E/R/D/1` 由 hook 放行给 Windows（`owns_win_combo` 仅含 1..9/S/A/N/B/V 且 `CFG_WIN_TABLE` 未开）。`Win+1` 可能激活/启动任务栏首个固定应用；脚本只记录非 Run/Explorer 新窗口到 `untracked_new_windows`，不强关（避免误关并发用户窗口），建议安静桌面运行并查看该字段。
- 压力后自检：`GetAsyncKeyState(VK_LWIN)` 未卡住 + 再发一次 Win 单按仍能打开开始菜单。

## 待办（lead）
1. 安静桌面（无其它 `tidebar.exe`）执行 `python tools/verify-m4-keys.py --run`，检查 `docs/verify/m4-keys-report.json`：`result`、各组合 `tidebar_misfires`、`closed_new_explorer/closed_new_run`、`untracked_new_windows`、`keyboard_not_wedged`、`desktop_restored`、`admin_foreground_test.checks.all_ok`。
2. 若需演练 / 调参：`--rounds/--per-round/--hold-ms/--gap-ms/--round-gap-ms`；**不要**在无人值守/远程环境使用 `--allow-win-l`（会立即锁屏）。
3. 如需真实提权前台验证：可为用户提供文档化的“管理员权限记事本 + 非管理员 Tidebar”人工步骤（本脚本不申请 UAC）。
