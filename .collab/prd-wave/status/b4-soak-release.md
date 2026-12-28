# B4 status — M8 长稳压测脚本 + 发布打包 / 自更新安全校验工具

状态：**实现与纯 Python 验证完成**（2026-12-29），等待 lead 在独占 GUI 环境执行 120s 冒烟与 24h 正式压测。
分支：`TryWorld2026/b4-soak-release`（工作树 `C:\Users\18225\orca\workspaces\Tidebar\b4-soak-release`，已按要求 `git reset --hard 7886c88` 到基线）。
契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-B4-SOAK-RELEASE.md`
提交：`2bd4ebb feat(soak-release): M8 soak stability harness + release packager & update safety checks` + `dbcb356 fix(soak-release): DPI-correct dummy placement, safe config backup restore & honest early-abort timing`（HEAD `dbcb356`，仅 3 个 `.py`）

## 交付文件（仅这 3 个新文件，未改 src / win / package.blood / README）
- `tools/soak_stability.py` — M8 长稳压测（默认 86400s；`--duration-s`/`--minutes`/`--interval-s`/`--out`/`--minimize-orca` 默认 true/`--allow-real-explorer-restart` 默认 false/`--warmup-tour` 默认 true）
- `tools/package_release.py` — 发布打包（zip + `SHA256SUMS.txt` + `release-manifest.json` + `RELEASE-NOTES.txt`）+ 自更新纯函数（`verify_candidate`、`handover_swap`（bool）/`handover_swap_verbose`、`finalize_or_rollback`、manifest 校验）
- `tools/test_release_manifest.py` — 纯 Python 单测（66 项检查）

## 独立评审（只读子代理）与修订
评审复跑 65/65（修订前）并确认 ctypes 签名、坐标数学、阈值/streak、full_24h 逻辑、打包与回滚语义无问题；指出的 4 项已修并复验（66/66）：
1. `start_dummies`：`dummy_window.cpp` 非 DPI-aware，改为把物理 work area 按 `GetDpiForSystem()/96` 换算成逻辑坐标再传（与 `verify-x01.py` 一致），修复 125%–200% 下第 3/4 个 dummy 跑出屏幕导致 `window_switch` 必败。
2. `backup_config`/`restore_config`：先 `copytree` 成功并标记 `ready` 后才清空原配置；备份失败时 finally 不再删除用户原 `%APPDATA%\Tidebar`（纯函数自测覆盖 3 种情况）。
3. 基线阶段失败/异常：新增 `abort_run`/`actual_elapsed`，如实记录已运行秒数并执行关停；`finalize_report` 在无后续采样时把 `final` 回填为 `baseline`。
4. `switch_window` 切回：只切回属于自己的 Tidebar/dummy，或点击另一个自己的 dummy；绝不 `SetForegroundWindow`/点击任意用户窗口。
5. `verify_candidate`：候选存在但不可读（OSError）返回 `(False, "file_unreadable")` 而非抛异常（新增单测）。

## 验证记录
- `python -m py_compile tools/soak_stability.py tools/package_release.py tools/test_release_manifest.py` → OK
- `python tools/test_release_manifest.py` → `SUMMARY 66/66 checks passed`，退出码 0
  - 含 marker 脚本证明：SHA-256 不匹配且 `require_exec_check=True` 时 runner 调用次数 0、坏文件未被解释执行；匹配哈希才调用 runner 并校验 `--version` 输出
  - 回滚场景：`handover_swap` + `finalize_or_rollback(healthy=False)` 恢复原字节；healthy=True 删 `.old`；缺 `.new`/缺 exe/`.new` 改名失败/旧 exe 锁定/坏 exe 锁定/缺 `.old` 均安全不丢文件
  - 合成 PE32+ 解析：KERNEL32 通过、VCRUNTIME140/MSVCP140 被拒；损坏 JSON/缺字段/坏 sha/路径穿越/重复文件名 manifest 被拒
- `python tools/soak_stability.py --help` → OK；纯函数自测（阈值边界、`full_24h_passed` 仅 actual>=86000 且 PASS、参数解析、自身进程 `read_process_metrics`、`find_orca_windows` 命中、`find_clang` 可用）→ OK
- `python tools/package_release.py --skip-build` → OK：check-license PASS、PE imports 62 DLL 零 VC 运行时、产物在 `dist/release/`（不入 git）
  - 说明：工作树不共享 git-ignored 的 `dist/`，验证时把主工作树 `E:/CodingXM/Tidebar/dist/tidebar.exe` 复制到本工作树 `dist/tidebar.exe` 后打包（未改源码/构建产物）；最终哈希以 lead 最终构建为准
  - 本次打包 exe sha256 `ce303613d4b8b47b8407752f5bbd5b7287f7ba3f72f7291bf4441ee31a70859a`（`Tidebar-0.1.0-win64.zip` ~587.7 KB；zip 的 SHA-256 随每次运行的 RELEASE-NOTES 时间戳/zip mtime 变化，不固定，以生成的 `SHA256SUMS.txt`/`release-manifest.json` 为准）

## 设计与取舍
- **不跑 GUI**：按铁律未在本工作树启动 `tidebar.exe`/dummy 窗口/`taskkill`；soak 只能静态 + 纯函数验证，真实 GUI 冒烟交给 lead。
- **预热巡回（默认开启，可 `--no-warmup-tour` 关闭）**：20s 预热后再做一轮"每面板开/关 + 窗口切换 + TaskbarCreated"再采基线，避免首次打面板的懒分配（图标/字体/GDI 缓存）被误判为泄漏；细节写入报告 `warmup`。
- **5% 阈值同时约束 GDI / USER / HANDLE**；私有内存（`PrivateUsage`）15%；连续两次采样超限才 FAIL，末次单次超限会补采确认。
- **安全**：不杀 explorer.exe（除显式 `--allow-real-explorer-restart`）；不杀他人 `tidebar.exe`（预检直接报错退出）；只终止自己启动的进程；`switch_window` 先将自己的 dummy `SetWindowPos(HWND_TOP, NOACTIVATE)` 再点击，避免误点其它应用；配置与 Orca 在 finally 恢复。
- **报告诚实性**：`actual_seconds` 记录基线→测量结束的真实秒数；`full_24h_passed` 只在 `actual_seconds >= 86000` 且 `result == PASS` 时为 true。
- **未纳入**：PRD M8 文字中的媒体切换（默认会干扰用户播放，B4 任务事件集为面板/窗口/广播三类）与空闲/动画 p95 帧耗时（当前应用无帧计时接口；已记录 CPU 秒辅助，契约给出后续埋点建议）；DPI/多显示器实机核对不在自动化范围。
- **自更新现状**：`tidebar.exe` 0.1.0 未实现 `--version` 与更新客户端；`verify_candidate` 默认 `require_exec_check=False`，待原生 `win/update.cpp` 补 `--version` 后再启用；命名 `<stem>.new.exe` / `<stem>.old.exe`（等价 PRD `.bak`）。

## 待办（lead）
1. 独占 GUI、无其它 `tidebar.exe` 环境下跑 120s 冒烟：`python tools/soak_stability.py --duration-s 120 --out docs/verify/soak-smoke.json`（约 160s）。
2. 24h 正式：`python tools/soak_stability.py --duration-s 86400 --out docs/verify/soak-report.json`（只有实际 ≥86000s 才可能 `full_24h_passed:true`）。
3. 最终构建后主工作树重跑 `python tools/package_release.py`（或 `--skip-build`）并核对 `dist/release/` 哈希；发布时 zip + `SHA256SUMS.txt` + `release-manifest.json` 一并上传。
