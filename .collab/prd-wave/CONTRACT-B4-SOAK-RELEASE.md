# CONTRACT — B4：M8 长稳压测脚本 + 发布打包 / 自更新安全校验工具

> 子工作树：`TryWorld2026/b4-soak-release`（基线 `7886c88`）
> 单写者文件（全新，均未改动 src / win / package.blood / README）：
> `tools/soak_stability.py`、`tools/package_release.py`、`tools/test_release_manifest.py`
> 状态文件：`E:/CodingXM/Tidebar/.collab/prd-wave/status/b4-soak-release.md`
> 对应 PRD：M8 长稳/发布候选、M7 / X-11 ④ 自更新安全校验与回滚、§7 签名边界

---

## 0. 交付总览

| 文件 | 作用 | 本工作树内验证（遵守"禁止运行 tidebar.exe / GUI verify / taskkill"） |
|---|---|---|
| `tools/soak_stability.py` | M8 长稳压测（原生 24h + 短冒烟），GDI/USER/HANDLE/私有内存/CPU 采样、窗口响应心跳、面板/窗口切换/TaskbarCreated 轮换、阈值/崩溃/卡死判 FAIL、JSON 报告 | `py_compile` + `--help` + 纯函数自测（阈值、参数、报告字段、`read_process_metrics` 自身进程采样、Orca 窗口查找）；**未启动 GUI** |
| `tools/package_release.py` | 发布打包：`blood check`/`blood build`（或 `--skip-build`）→ `check-license.py` → PE 导入表门禁 → zip + `SHA256SUMS.txt` + `release-manifest.json` + `RELEASE-NOTES.txt`；并内置自更新纯函数 `verify_candidate` / `handover_swap` / `finalize_or_rollback` 及 manifest 校验 | `--skip-build` 实跑成功（见 §3.3）；`py_compile` |
| `tools/test_release_manifest.py` | 纯 Python 单测（66 项检查）：哈希门禁/坏文件绝不执行（marker + 注入 runner）/manifest 损坏拒绝/换名与回滚/PE 解析/版本解析/SHA256SUMS | `python tools/test_release_manifest.py` → **66/66 PASS，退出码 0** |

提交只含这 3 个 `.py` 文件；`dist/`、`dist/release/` 已被 `.gitignore` 的 `dist/` 规则忽略，不入 git；契约/状态文件写在主工作树 `.collab/prd-wave/`（untracked，按 board 约定）。

---

## 1. 交付 A：`tools/soak_stability.py`（M8 长稳）

### 1.1 给 lead 的执行命令（需要独占 GUI；先关掉其它 `tidebar.exe`）

```powershell
# 120s 冒烟（推荐先跑；总耗时约 160s = 20s 预热 + 面板预热巡回 ~12-16s + 3s 沉降 + 120s 测量 + 关停）
python tools/soak_stability.py --duration-s 120 --out docs/verify/soak-smoke.json

# 30 分钟中跑
python tools/soak_stability.py --minutes 30 --out docs/verify/soak-30m.json

# 24h 正式压测（默认参数即 24h；建议指定报告名，便于与冒烟区分）
python tools/soak_stability.py --duration-s 86400 --out docs/verify/soak-report.json
```

- 脚本**不会** `taskkill /IM tidebar.exe`：预检发现已有 `tidebar.exe` 在跑会直接报错退出（`errors`/`failure.reason = fatal`，退出码 1），请先手动关闭其它 worker 的 Tidebar。
- 退出码：`0` = `result:"PASS"`；`1` = `FAIL`（阈值/崩溃/无响应/干净关闭失败/事件失败过多/预检失败）。
- 默认会最小化标题为 `"Orca"` 的 `Chrome_WidgetWin_1` 窗口，`finally` 中恢复；不需要时加 `--no-minimize-orca`。
- 默认**不**动 `explorer.exe`：「模拟 Explorer 重启」用 `PostMessageW(HWND_BROADCAST, RegisterWindowMessageW("TaskbarCreated"), 0, 0)`。只有显式传 `--allow-real-explorer-restart` 才真的 `taskkill /F /IM explorer.exe` 再 `explorer.exe`（脚本会打印 WARNING；24h 正式跑不建议开启）。

### 1.2 CLI 参数

| 参数 | 默认 | 说明 |
|---|---|---|
| `--duration-s N` | `86400` | 测量阶段时长（秒），不含预热与关停；支持小数 |
| `--minutes N` | 无 | 可选覆盖：`requested_seconds = N*60`（与 `--duration-s` 同时给时以 `--minutes` 为准） |
| `--interval-s S` | `15` | 事件轮换间隔（秒）；小于 5 会被钳到 5（采样节拍固定 5s） |
| `--out PATH` | `docs/verify/soak-report.json` | 报告路径；相对路径相对仓库根 |
| `--minimize-orca` / `--no-minimize-orca` | `true` | 开始时最小化 Orca 主窗口（class `Chrome_WidgetWin_1`、标题 `"Orca"`），finally 恢复 |
| `--allow-real-explorer-restart` | `false` | 允许真实重启 explorer.exe（默认禁用） |
| `--warmup-tour` / `--no-warmup-tour` | `true` | 20s 预热后再做一轮"每个面板开/关一次 + 切一次窗口 + 广播一次"再采基线（见 §1.4） |

### 1.3 运行流程（安全边界逐条）

1. **预检**：`dist/tidebar.exe` 存在；`tasklist /FI "IMAGENAME eq tidebar.exe"` 无其它 `tidebar.exe`（有 → 报错退出，绝不强杀别人的进程）；`clang++`/`g++` 可编译 `tools/dummy_window.cpp`。
2. **隔离**：先完整备份 `%APPDATA%\Tidebar` 到临时目录（`copytree` 成功后才标记 `ready` 并清空现目录；若备份失败，原配置保持不动、`finally` 不会删除它）；`finally` 还原（原本不存在则运行后清掉该目录）。注意现行代码 `win/comp_host.cpp::settings_dir()` 用的就是 `FOLDERID_RoamingAppData`/`APPDATA`（PRD 文案里的 `%LOCALAPPDATA%` 与实现不一致，脚本沿用现有 verify 脚本的 `%APPDATA%\Tidebar`）。
3. **dummy 与启动**：编译 `dummy_window.cpp`，复制成 4 个独立 exe（`soak_app_1..4.exe`，形成 4 个 Dock 分组），标题 `SoakApp-1..4`，摆在顶部一行（本脚本 DPI-aware，而 `dummy_window.cpp` 非 DPI-aware，启动坐标按系统 DPI 换算成 96-DPI 逻辑坐标，与 `verify-x01.py` 的 `int(px / sw)` 一致，125%–200% 下不会跑出屏幕）；然后以 `TIDEBAR_NO_IMPORT=1`、`TIDEBAR_TEST_CLASS=DockProbeWindowClass` 启动 `dist/tidebar.exe --reset`。
4. **预热**：等待 `WARMUP_S = 20s`（期间每秒检查进程存活），若 `--warmup-tour`（默认）再做一遍：4 个面板各开/关 1 次 + 1 次 dummy 窗口切换 + 1 次 `TaskbarCreated` 广播，然后 `park_mouse` + 3s 沉降。**目的**：把首次打开面板的懒分配（图标/字体/GDI 缓存）计入基线，避免把一次性分配当成泄漏；`--no-warmup-tour` 可还原"仅等 20s 就采基线"的严格口径。预热细节写入报告 `warmup` 字段。
5. **采基线**：`OpenProcess` + `GetGuiResources`（GDI/USER）+ `GetProcessHandleCount` + `GetProcessMemoryInfo(PrivateUsage)` + `GetProcessTimes`（内核+用户 CPU 秒）；基线必须心跳 OK。
6. **循环直到 `deadline = t_baseline + requested_seconds`**：
   - 每 5s（`SAMPLE_INTERVAL_S`）采样 + 心跳（`SendMessageTimeoutW(hwnd, WM_NULL, 0, 0, SMTO_NORMAL, 1000ms)`）；超时/失败 = 无响应 → FAIL。
   - 每 `--interval-s`（默认 15s）轮换事件 `panel → window_switch → taskbar_broadcast`：
     * `panel`：在时钟岛中心（`窗口宽 - 350 DIP`，与 `tools/capture-showcase.py::clock_center_x` 一致）真实右键打开 Dock 菜单 → hover `面板与工具` → 点击 `开始菜单` / `快捷设置` / `剪贴板历史` / `主页` 之一（轮换）→ 等窗口高度 > 180 DIP 确认展开 → `Esc`，未收起则点 bar 行的中性点（`h - 30 - 28 DIP`，y 与 `capture-showcase.py::close_panel` 一致）→ 等回到 116 DIP 的 bar。
     * `window_switch`：记录当前前台窗口 → 把本轮 dummy 窗口 `SetWindowPos(HWND_TOP, NOACTIVATE)` 提到最上层（避免误点其它应用）→ 真实移动到客户区中心点击并 hover → 读 `GetForegroundWindow` 确认激活 → "切回"：若原前台是自己的 Tidebar/dummy 则切回它，否则点击另一个自己的 dummy 窗口（若原前台是 Tidebar 则 hover bar）；全程只点击/激活自己的 dummy 窗口，绝不激活或点击任意用户窗口 / Dock 应用槽位。
     * `taskbar_broadcast`：`PostMessageW(HWND_BROADCAST, RegisterWindowMessageW("TaskbarCreated"), 0, 0)`；`win/survival.cpp` 的隐藏顶层 popup 监听线程会收到该广播并置 pending 标志。
   - 事件之间总是 `ensure_idle()`（关菜单、park 鼠标、必要时 Esc / 点 bar 回到 116 DIP），保证采样发生在静止态。
7. **FAIL 条件（立即终止并写报告）**：
   - `tidebar.exe` 提前退出（`crash`）；窗口消失（`crash`）；心跳失败/超时（`unresponsive`）；
   - GDI / USER / HANDLE 任一相对基线净增长 > 5%，或 `PrivateUsage` 净增长 > 15%，且**连续两次采样**都超限（`threshold_exceeded`）；容忍单次抖动；
   - 结束时若只有最后一次采样超限，会再等 5s 补采一次确认（两次都超才 FAIL）；
   - 事件尝试 ≥ 3 次且成功率 < 50%（`event_failures`）；或面板 / 窗口切换 / 广播三类中任一类尝试 ≥ 2 次却 0 次成功（`event_failures`，避免"只做了广播也 PASS"）；
   - 正常结束后 `WM_CLOSE` 退出码非 0（`clean_close_failed`）或 8s 未退出（`clean_close_timeout`）。
8. **收尾（finally 始终执行）**：关菜单/park 鼠标 → 只对**自己启动的** Tidebar PID 发 `WM_CLOSE`，超时则 `Popen.kill()` → 终止自己的 4 个 dummy（terminate/kill，不用 taskkill）→ 还原 `%APPDATA%\Tidebar` → 恢复 Orca → 删临时目录（dummy exe 与配置备份）。

### 1.4 报告字段（`--out` JSON）

```jsonc
{
  "script": "tools/soak_stability.py",
  "exe": "...\\dist\\tidebar.exe",
  "started_at": "2026-12-29T..Z", "finished_at": "...Z",
  "requested_seconds": 120.0,          // --duration-s 或 --minutes*60
  "actual_seconds": 123.4,             // 基线采样时刻 → 测量循环结束（不含关停）；如实记录
  "full_24h_passed": false,            // 仅当 result=="PASS" 且 actual_seconds >= 86000 才为 true
  "full_24h_requirement": "actual_seconds >= 86000 and result == PASS",
  "warmup_seconds": 20.0, "warmup_tour": true,
  "warmup": { "seconds": 20.0, "tour_enabled": true, "panels": [{"panel":"开始菜单","opened":true,"closed":true}, ...], "window_switch": true, "taskbar_broadcast": true },
  "interval_seconds": 15.0, "sample_interval_seconds": 5.0, "heartbeat_timeout_ms": 1000,
  "minimize_orca": true, "allow_real_explorer_restart": false,
  "baseline": { "gdi": 0, "user": 0, "handles": 0, "private_bytes": 0, "private_mb": 0.0, "working_set_bytes": 0, "cpu_seconds": 0.0, "at_seconds": 0.0 },
  "final":    { 同上，at_seconds = 最后采样时刻 },
  "net_pct": { "gdi": 0.0, "user": 0.0, "handles": 0.0, "private": 0.0 },   // 相对基线百分比（> 0 = 增长）
  "thresholds": { "handle_gdi_pct": 5.0, "private_pct": 15.0, "consecutive_samples": 2,
                  "applies_to": {"handle_gdi_pct": ["gdi","user","handles"], "private_pct": ["private"]} },
  "events_done": { "total": 0, "attempted": 0, "succeeded": 0, "failures": 0,
                   "panel_toggles": 0, "panel_attempts": 0,
                   "window_switches": 0, "window_attempts": 0,
                   "taskbar_broadcasts": 0, "broadcast_attempts": 0, "by_panel": {"开始菜单": 0} },
  "samples": 1,                          // 采样次数（含基线）
  "peak": { "gdi": 0, "user": 0, "handles": 0, "private_bytes": 0, "cpu_seconds": 0.0 },
  "cpu_seconds_delta": 0.0,              // final - baseline CPU 秒
  "shutdown": { "clean_close": true, "exit_code": 0, "wm_close_posted": true },
  "result": "PASS" | "FAIL",
  "failure": null | { "reason": "threshold_exceeded|crash|unresponsive|clean_close_failed|clean_close_timeout|event_failures|fatal|...", "detail": "...", "at_seconds": 90.0, ... },
  "errors": [],                          // 最多存 100 条；超出时 errors_truncated=true，error_count 为总数
  "error_count": 0
}
```

- `handle_gdi_pct` 同时约束 `gdi`、`user`、`handles` 三项（PRD"句柄与 GDI 对象净增长 < 5%"；USER 对象也是句柄类资源，从严一并校验）。
- `net_pct` 为 `(final - baseline) / baseline * 100`，保留 3 位小数；`baseline` 为 0 时，增长记 100%。
- `full_24h_passed` 绝不因"默认参数是 24h"而虚报：只看 `actual_seconds` 与 `result`。
- 诚实性补充：任何提前终止（含基线阶段崩溃/无响应/异常）都会记录 `actual_seconds = 实际经过秒数` 并尝试关停自起 Tidebar；若基线后尚无后续采样即失败，`final` 回填为 `baseline` 并给出对应 `failure`，不会把已运行时长写成 0。

### 1.5 本工作树已做 / 未做

- 已做：`python -m py_compile tools/soak_stability.py`；`--help` 参数解析自测（默认值、`--minutes` 覆盖、`--interval-s` 钳制、非法 `--minutes 0` 报错、`--no-minimize-orca`、`--no-warmup-tour`）；纯函数自测（`evaluate_thresholds` 各边界、`full_24h_passed` 在 120 / 85999 / 86000 / FAIL+86400 的诚实性、`read_process_metrics` 对自身进程采样、`find_orca_windows()` 命中 1 个 Orca 窗口、`running_tidebar_pids()` 空、`find_clang()` 可用）。
- **未做（按铁律不在本工作树跑 GUI）**：完整 120s 冒烟 / 24h 正式压测的实际运行与报告产物，由 lead 在独占 GUI 的安静环境执行（§1.1 命令），报告写入 `docs/verify/`。
- 已知范围说明：
  * PRD M8 文字提到"媒体切换"与"记录空闲与动画 p95 帧耗时基线"，B4 任务清单的事件集只要求面板/窗口切换/TaskbarCreated 三类（已实现）；媒体键会干扰用户正在播放的媒体，未纳入默认事件集；p95 帧耗时需要应用内帧计时埋点（当前 Tidebar 无对外帧时间接口），建议后续在 `comp_host.cpp` 帧循环加调试计数器后由本脚本扩展采样，本脚本已记录 `cpu_seconds`/`cpu_seconds_delta` 做辅助基线。
  * 100%/125%/150%/200% DPI 与多显示器核对属于实机核对项，不在本脚本自动化范围（当前默认 DPI 的 4 dummy 布局已按工作区尺寸自适应）。
  * 若 120s 冒烟出现 `threshold_exceeded`：先看 `failure`/`net_pct`/`peak` 判断是否真泄漏（例如 GDI 从 40 涨到 45 即 12.5%，5% 阈值对较小基数较严）；预热巡回已把首次面板懒分配纳入基线；可再跑一次确认是否可复现；若仅末次采样超限，脚本已自动补采确认。

---

## 2. 交付 B：自更新安全校验纯函数（`tools/package_release.py`）

供后续原生 `win/update.cpp` 对照实现 + 当前单测回归；**当前 Tidebar 0.1.0 尚未实现更新客户端**。

### 2.1 命名约定

- 安装态：`<dir>\tidebar.exe`
- 下载暂存：`<dir>\tidebar.new.exe`（`new_exe_path(exe)` = `Path(exe).with_name(stem + ".new.exe")`）
- 旧版备份：`<dir>\tidebar.old.exe`（`old_exe_path(exe)`；对应 PRD X-11 文字里的 `tidebar.exe.bak`，原生实现可沿用 `.bak`，但语义必须等价）
- 即 PRD 的 `<exe>.new.exe` / `<exe>.old.exe`（`<exe>` 取可执行文件主名 stem）。

### 2.2 `verify_candidate(file_path, expected_sha256, require_exec_check=False, expected_version="", run_version_check=None) -> (bool, reason)`

**顺序铁律**：① 文件存在 → ② expected 为 64 位 hex（大小写/首尾空白兼容）→ ③ 计算 SHA-256 与 expected 比较 → ④ 仅当 `require_exec_check=True` 才调用 runner 执行 `[file_path, "--version"]`（timeout=5s，`CREATE_NO_WINDOW`），可选检查 `expected_version in stdout`。

- SHA-256 不匹配立即返回 `(False, "sha256_mismatch")`，**绝不执行**该二进制（`run_version_check` 不会被调用）。
- reason 取值：`ok`、`file_missing`、`file_unreadable`（候选存在但读不了/被独占，返回 False 不抛异常）、`sha256_invalid_format`、`sha256_mismatch`、`version_check_timeout`、`version_check_exec_error`、`version_check_error`、`version_check_failed`、`version_mismatch`、`version_output_empty`。
- `run_version_check` 可注入（测试用；返回带 `returncode/stdout/stderr` 的对象）。
- **现状**：Tidebar 0.1.0 主程序**未实现** `--version`（`main.blood` 无该参数分支，未知参数会正常启动 GUI），因此 `require_exec_check` 默认 `False`；待原生实现 `--version`（stdout 打印版本、退出码 0、不建窗口）后才可开启。

### 2.3 `handover_swap(exe_path) -> bool`（详细原因：`handover_swap_verbose(exe_path) -> (bool, reason)`）

1. 要求 exe 与 `.new` 都存在（缺 `.new` → 返回 `False` / `new_missing`，原 exe 不动；缺 exe → `False` / `exe_missing`，`.new` 保留）；
2. 若残留 `.old`：是普通文件则先删除（删除失败 → `False` / `old_cleanup_failed`；非文件 → `False` / `old_conflict_not_file`）；
3. `os.rename(exe, old)`（失败 → `False` / `rename_exe_to_old_failed`，原 exe 不动；真实运行时 exe 被占用即走此分支）；
4. `os.rename(new, exe)`；失败则把 `.old` 改回 exe 并返回 `False` / `rename_new_to_exe_failed`（回滚也失败 → `False` / `rename_new_to_exe_failed_rollback_failed`）；
5. 成功返回 `True`（verbose reason `"ok"`）。

### 2.4 `finalize_or_rollback(exe_path, healthy: bool) -> str`

- `healthy=True`：删除 `.old` 备份，返回 `"committed"`（无 `.old` 时幂等返回 `"committed"`；删除失败 `"commit_cleanup_failed"`；`.old` 非文件 `"commit_failed_old_not_file"`）。
- `healthy=False`：优先 `os.replace(old, exe)`（一步删坏 exe + 恢复旧版）；失败再"删坏 exe → rename .old 回正式名"；成功返回 `"rolled_back"`；失败返回 `"rollback_failed_no_old"` / `"rollback_failed_old_not_file"` / `"rollback_failed_exe_not_file"` / `"rollback_failed"`，且不丢 `.old`（可重试，测试覆盖了"坏 exe 被独占锁时返回 rollback_failed、释放后重试成功"）。

### 2.5 manifest 校验辅助

- `validate_manifest(obj) -> (bool, reason)`：必须有 `version, sha256, size_bytes, unsigned, files`；`sha256` 为 64 位 hex；`size_bytes` 为非负整数（拒绝 bool）；`unsigned` 必须为 `True`（本项目未签名 `sha256_gh` 信任链；声称已签名反而不接受）；`files` 非空、name 非空且不含 `/`、`\`、`..`、无重复，每项含合法 `sha256`/`size_bytes`；`artifact` 若存在同样校验。
- `load_manifest(path) -> (dict|None, reason)`：`manifest_missing` / `manifest_unreadable` / `manifest_invalid_json` / 上述结构错误 / `ok`。
- `verify_manifest_artifact(file_path, manifest) -> (bool, reason)`：按 manifest 顶层 `size_bytes`、`sha256` 校验文件（大小写 hex 兼容），返回 `ok` / `file_missing` / `size_mismatch` / `sha256_mismatch` / manifest 结构错误。
- `make_manifest(...)` 纯函数生成 manifest；`format_sha256sums(items)` 生成按名排序、两空格的 `sha256sum` 兼容文本。

---

## 3. 交付 B：`tools/package_release.py` 打包

### 3.1 用法

```powershell
# 完整构建 + 门禁 + 打包（执行 blood check、blood build -o dist/tidebar.exe、check-license.py、PE 门禁）
python tools/package_release.py

# 只打包现有 dist/tidebar.exe（秒级；仍会跑 check-license.py 与 PE 导入表门禁）
python tools/package_release.py --skip-build

# 指定版本与输出目录
python tools/package_release.py --version 0.2.0 --out-dir dist/release/
```

- `--version` 默认从 `package.blood` 的 `version: "..."` 解析（当前 `0.1.0`）；版本仅允许 `[0-9A-Za-z][0-9A-Za-z._+-]*`。
- 构建分支缺 `blood` 时会报错（查找 PATH 与 `D:\Blood\bin\blood.exe`）；`blood build` 前请先确认没有运行中的 `tidebar.exe`（输出文件被占用会失败，见 `docs/ENGINEERING-NOTES.md`）。
- `check-license.py` 必须退出码 0 且输出含 `PASS`，否则不打包。
- PE 导入表：自包含 PE32+ 解析（与 `tools/tests/m0_gate.py::pe_imported_dlls` 同逻辑、无 import 副作用），任何 `VCRUNTIME140*` / `MSVCP140*` / `MSVCR*` 导入即失败。
- `--out-dir` 相对路径按仓库根解析；默认 `dist/release/`（被 `.gitignore` 的 `dist/` 忽略）。

### 3.2 输出产物（`dist/release/`）

| 文件 | 内容 |
|---|---|
| `Tidebar.exe` | `dist/tidebar.exe` 的字节拷贝（打包内校验 SHA-256 一致） |
| `LICENSE` | 仓库根 MIT `LICENSE` |
| `THIRD-PARTY-NOTICES.md` | 仓库根第三方声明 |
| `RELEASE-NOTES.txt` | 版本、构建时间、`Tidebar.exe` SHA-256 与字节数、未签名（Authenticode）说明与 SmartScreen 提示、MIT 声明、`sha256_gh` 信任边界与校验方法 |
| `Tidebar-<version>-win64.zip` | 上述 4 个文件的扁平 zip（`Tidebar.exe`, `LICENSE`, `THIRD-PARTY-NOTICES.md`, `RELEASE-NOTES.txt`） |
| `SHA256SUMS.txt` | 上述 4 文件 + zip 的 `<sha256>  <name>`（按名排序，`sha256sum -c` 兼容） |
| `release-manifest.json` | 见下 |

`release-manifest.json` 字段语义：
- 顶层 `sha256` / `size_bytes`：**`Tidebar.exe` 二进制**的 SHA-256 与字节数（与 `verify_candidate` 直接对接）；
- `unsigned: true`、`signing` 说明、`generated_by`、`generated_at`；
- `files`: `[{name, sha256, size_bytes}]`，zip 内全部 4 个文件；
- `artifact`: `{name: "Tidebar-<ver>-win64.zip", sha256, size_bytes}` 为 zip 归档本身；
- `product`, `version`。
打包结束前会内部复核：manifest 可通过 `validate_manifest`、`Tidebar.exe` 通过 `verify_manifest_artifact`、zip 每个条目的字节哈希/大小与 `files` 一致。

### 3.3 本工作树实测记录（`--skip-build`）

工作树不共享 git-ignored 的 `dist/`，为跑通 `--skip-build` 将主工作树现有构建产物 `E:/CodingXM/Tidebar/dist/tidebar.exe` 复制到本工作树 `dist/tidebar.exe` 后执行（未修改任何源码/构建产物）：

```
[package] check-license: PASS (scanned 75 source files, 24 system libs allowlisted)
[package] PE imports OK: 62 DLLs, zero VCRUNTIME140*/MSVCP140*/MSVCR* imports
[package] OK: version=0.1.0 exe_sha256=ce303613d4b8b47b8407752f5bbd5b7287f7ba3f72f7291bf4441ee31a70859a
             exe_size=1271296 zip=Tidebar-0.1.0-win64.zip (~587.7 KB) out=<repo>/dist/release
```

`python tools/test_release_manifest.py` → `SUMMARY 66/66 checks passed`（退出码 0）。产物在 `dist/release/`，未入 git。注意：`Tidebar.exe` 的 SHA-256 只取决于 exe；zip 的 SHA-256 会随每次运行的 `RELEASE-NOTES.txt` 构建时间戳 / zip 条目 mtime 变化（同一 exe 重打包 zip 哈希不同，属正常），以每次生成的 `SHA256SUMS.txt`/`release-manifest.json` 为准。lead 在最终构建后请在主工作树重跑 `python tools/package_release.py --skip-build`（或去掉 `--skip-build` 全量构建），以最终 exe 的哈希为准。

---

## 4. 自更新原生实现建议（`win/update.cpp` + `main.blood` / 守护进程；供 Hub/M7 接线参考）

现状（2026-12-29）：
- 主程序**无**更新客户端、**无** `--version`、**无** `--apply-update`；`src/main.blood` 无对应参数分支。`win/survival.cpp` 已有 `TaskbarCreated` 顶层隐藏 popup 监听线程与 `--guard` 基础。
- 未签名：无 Authenticode 证书（PRD §7、`docs/verify/decisions.md` 决策 `sha256_gh`）；README 已如实说明 SmartScreen 提示。更新信任根是"同通道 GitHub Releases 的 SHA-256 清单"，防传输损坏/单点坏包，不等同独立签名信任根。
- 本 Python 三函数的语义与返回值应与 C++ 实现保持逐条一致（可把 `tools/test_release_manifest.py` 当行为规范/回归对照）。

建议 `win/update.cpp` 最小实现步骤：
1. **清单与下载**：仅当用户开启"检查更新"（默认关，PRD §5 联网矩阵）或手动触发；HTTPS 下载到 `%LOCALAPPDATA%\Tidebar\updates\<version>\tidebar.new.exe`（或同目录 `tidebar.new.exe`）；限制大小（PRD 200MB）、仅 https、超时。
2. **校验（执行前铁律）**：读取 `release-manifest.json`（或 `SHA256SUMS.txt`），先校验清单结构（字段齐全、`unsigned == true`、`sha256` 64 位 hex），再 `BCrypt`/`CNG` 计算 `.new.exe` SHA-256，大小写不敏感比较；不匹配立即删除候选文件并向用户报错，**绝不 CreateProcess 未通过校验的二进制**；版本应大于当前版本（防降级，建议显式比较）。
3. **`--version` 支持（需要先补）**：在 `main.blood` 参数分派最前面加 `--version`：向 stdout 打印 `Tidebar <version>`（含 `CARGO_PKG_VERSION` 等价常量或 `package.blood` 注入），退出码 0，不创建任何窗口/Compositor/单实例互斥体。之后 Python/C++ 才能安全用 `require_exec_check=True` 复验下载文件。
4. **交接**：Windows 上运行中的 exe 不能改名/覆盖自身，因此由独立辅助进程执行（PRD §5.1 的 `--apply-update <新包路径>`，或 `--guard` 守护进程）：
   - 主进程收到"安装更新"后退出（优雅退出、恢复原生任务栏、关守护或移交守护）；
   - 辅助进程等待旧进程退出 → 按 `handover_swap` 语义：`tidebar.exe` → `tidebar.exe.old.exe`（PRD 可用 `.bak`，两者等价；先清残留 `.old`），`tidebar.new.exe` → `tidebar.exe`；任一步失败按 §2.3/§2.4 回滚并重启旧版；
   - 辅助进程启动新 `tidebar.exe`，进入 **30s 健康心跳窗口**：观察进程存活 + 主窗口类 `TidebarGlassWnd` 出现 +（建议）新版本首帧玻璃渲染完成后写健康标记文件或命名事件/管道应答；提前退出 / 30s 内无窗口或无健康标记 → 判 unhealthy。
   - `healthy=True` → 删除 `.old`（`finalize_or_rollback`）；`healthy=False` → 结束坏进程（TerminateProcess 自己启动的 PID）→ `os.replace` 等价（`MoveFileExW(MOVEFILE_REPLACE_EXISTING)` / 删除坏 exe 后 `MoveFileW(old, exe)`）恢复旧版并重启旧版 → 记录本地更新失败日志。
5. **幂等与残留**：启动时若发现 `tidebar.exe` 缺失但 `.old.exe` 存在 → 自动恢复 `.old`（覆盖 `rollback_failed` 场景）；发现残留 `.new.exe` 校验不通过则删除。
6. **测试**：用与本仓库单测等价的假 exe（写 marker 的脚本/立即退出的坏 exe）做黑盒：错 SHA 不替换不执行、坏新版 30s 内自动回滚、好新版提交后 `.old` 清理；正式实现后可将 `tools/test_release_manifest.py` 的场景 1:1 映射到 C++ 单测/黑盒脚本。

---

## 5. 交接检查单（lead）

1. 安静环境（无其它 `tidebar.exe`、GUI 独占）先跑 120s 冒烟：`python tools/soak_stability.py --duration-s 120 --out docs/verify/soak-smoke.json`；检查 `result`、`full_24h_passed:false`、`baseline/final/net_pct/events_done/warmup`。如 PASS，再把 24h 正式命令交给长跑环境（`--duration-s 86400`），只有实际 ≥ 86000s 且 PASS 才会 `full_24h_passed:true`。
2. 最终构建后运行 `python tools/package_release.py`（或 `--skip-build`）；核对 `dist/release/` 中 zip 含 `Tidebar.exe`/`LICENSE`/`THIRD-PARTY-NOTICES.md`/`RELEASE-NOTES.txt`，`SHA256SUMS.txt` 与 `release-manifest.json` 的哈希与最终 exe 一致；`python tools/test_release_manifest.py` 保持 0 退出。
3. 发布 GitHub Releases 时把 zip、`SHA256SUMS.txt`、`release-manifest.json` 一并上传，README/Release 说明未签名 + 手动校验方法。
