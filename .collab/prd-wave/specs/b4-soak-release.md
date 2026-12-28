你是 Tidebar PRD 冲刺的并行子工作树 worker。仓库 Tidebar（Blood 0.0.25 + C++20 Win32，MIT），基线 main@7886c88（进入工作树确认 `git log -1` 为 7886c88，否则未改文件前 `git reset --hard 7886c88`）。
铁律：只改你名下文件；绝不 push、绝不 merge main；**禁止运行 `tidebar.exe`、禁止 GUI verify、禁止 `taskkill`**（其他 worker 在独占 GUI；`package_release.py --skip-build` 只打包现有文件不启动进程，允许跑）。验证用 `py_compile` 与纯 Python 单测。

# 任务 B4：M8 长稳压测脚本 + 发布打包/自更新安全校验工具
你的状态文件：`E:/CodingXM/Tidebar/.collab/prd-wave/status/b4-soak-release.md`（绝对路径）
你的契约文件：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-B4-SOAK-RELEASE.md`

## 你的文件（只允许这些，全部新建；禁止改任何 src/win/package.blood/README）
- `tools/soak_stability.py`
- `tools/package_release.py`
- `tools/test_release_manifest.py`（纯 Python 单测，测试哈希/清单/拒绝坏包/文件回滚，无需运行 Tidebar）

## 背景与目标（读 `docs/PRD.md` M7、M8 行与 X-11 ④）
- PRD M8 原文：「长稳压测脚本跑 24h（定时切换窗口/开关面板/模拟 Explorer 重启/媒体切换），句柄与 GDI 对象净增长 < 5%、私有内存增长 < 15%；记录空闲与动画 p95 帧耗时基线；100%/125%/150%/200% DPI 与多显示器实机核对；MIT `LICENSE` 与 `THIRD-PARTY-NOTICES.md` 随包分发。」
  - 今天中午前物理上无法跑满 24h，**脚本必须原生支持 24h 参数**，也支持 `--duration-s N` / `--minutes N` 做短冒烟；报告里**如实记录实际秒数**，`full_24h_passed` 只有实际运行 ≥ 86000s 才可能为 `true`。
- 自更新行为参考（Smooth 更新设计 + PRD M7 门禁「模拟坏签名更新包拒绝替换、模拟新版启动崩溃 30s 内自动回滚」）：
  - 下载到 `<exe>.new.exe`；先强校验 SHA-256，不匹配**绝不执行**该文件；
  - 运行中 exe 重命名为 `<exe>.old.exe`，新文件改名为正式名；交接进程等待并观察新版本健康心跳（默认 30s 内窗口存活/健康检查通过）；
  - 若提前退出/无窗口/超时：把文件名改回旧名并重启旧版本（回滚）；成功则删除 `.old`。

## 先读
`tools/tests/m0_gate.py`（现有 `pe_imported_dlls` 解析 PE 导入表的代码、`res_counts` GDI/USER 句柄采集、子套件执行方式）、`tools/verify-taskbar.py`（dummy 编译、`start_tidebar`、close 清理、`GetProcessMemoryInfo`/CPU 采样等可借鉴写法）、`.gitignore`（确认 `dist/`、`out/` 忽略规则——把打包产物默认写到已被忽略的目录，如 `dist/release/`）。

## 交付 A：`tools/soak_stability.py`
1. CLI：`--duration-s N`（默认 `86400`）、`--minutes N`（可选覆盖）、`--interval-s S`（默认 15s）、`--out <path>`（默认 `docs/verify/soak-report.json`）、`--minimize-orca`（默认 True：开始前最小化标题为 `"Orca"` 的 `Chrome_WidgetWin_1` 窗口并在 finally 恢复——保证无人值守测试不被遮挡）。
2. 运行逻辑（**安全，绝不杀 `explorer.exe`**；「模拟 Explorer 重启」默认用 `PostMessageW(HWND_BROADCAST, RegisterWindowMessageW("TaskbarCreated"), 0, 0)` 模拟系统广播消息，如确有真实重启 Explorer 需求必须显式 `--allow-real-explorer-restart` 参数才执行，默认禁用）：
   - 预检 `dist/tidebar.exe` 存在；确认当前没有其他 `tidebar.exe` 在跑（有则报错退出，不强杀别人的进程）；备份并隔离 `%APPDATA%\Tidebar`；编译并启动 4 个 dummy 窗口与 `dist/tidebar.exe --reset`；
   - 预热 20s 后采基线：`GDI`、`USER`、`HANDLE`（`GetProcessHandleCount`）、私有内存（`GetProcessMemoryInfo` 的 `PrivateUsage`）；
   - 每个周期交替：①轮换开关面板（开始菜单 / 快捷设置 / 主页 / 剪贴板，参考 `verify-panels.py` 的菜单打开与关闭）；②鼠标 hover 或激活某个 dummy 窗口再切回（模拟切换窗口）；③post `TaskbarCreated` 广播；
   - 每 5–10s 采样一次 GDI/USER/HANDLE/PrivateUsage/CPU 时间，并用 `SendMessageTimeoutW(WM_NULL, ..., timeout=1000ms)` 做窗口响应心跳（超时判为卡死，记录并判 FAIL 终止）；
   - 若 GDI 或句柄净增长 >5%、私有内存 >15%（以初始基线对比，并且连续两次超限才判 FAIL 以容忍瞬时抖动）、或 Tidebar 崩溃/无响应 → 立即终止并写 `result:"FAIL"` 报告与现场值；
   - 正常结束发 `WM_CLOSE` 验证干净 exit 0，finally 清理所有自起进程与 dummy、恢复配置与 Orca；
   - 输出 JSON：`actual_seconds, requested_seconds, full_24h_passed, baseline:{...}, final:{...}, net_pct:{gdi,user,handles,private}, thresholds:{handle_gdi_pct:5, private_pct:15}, events_done, errors:[], result:"PASS"|"FAIL"`。
3. **你不跑这个 GUI 脚本**（避免与其他 worker 冲突）；只跑 `python -m py_compile tools/soak_stability.py` 和参数解析自测（`--help`），把「跑 120s 冒烟」与「跑 24h 正式」的命令写进契约交给 lead 执行。

## 交付 B：`tools/package_release.py` + `tools/test_release_manifest.py`
1. `package_release.py`：
   - CLI：`--version <str>`（默认从 `package.blood` 解析 `version`）、`--skip-build`、`--out-dir`（默认 `dist/release/`）。构建分支（不带 `--skip-build` 时）执行 `blood check` 和 `blood build -o dist/tidebar.exe`；`check-license.py` 必须 PASS。
   - 用 PE 解析检查 `dist/tidebar.exe` 零 `VCRUNTIME140*` / `MSVCP140*` / `MSVCR*` 导入（导入检查函数内嵌或复用 `m0_gate` 模块只读函数——import `m0_gate` 前确认它顶层不会直接跑门禁，`m0_gate.py` 的 `main()` 有 `if __name__ == "__main__"` 保护才可 import，否则自包含 30 行 PE 解析代码）；SHA-256；zip 包含 `Tidebar.exe`（或 `tidebar.exe`）、`LICENSE`、`THIRD-PARTY-NOTICES.md` 及生成的 `RELEASE-NOTES.txt`（含版本、未签名说明、MIT 声明、SHA-256）；同时输出 `SHA256SUMS.txt` 与 `release-manifest.json`（`version, sha256, size_bytes, unsigned: true, files`）。
2. 自更新安全校验纯函数（供测试与后续原生实现对照）：
   - `verify_candidate(file_path, expected_sha256, require_exec_check=False, expected_version="") -> (bool, reason)`：**先做文件存在与 SHA-256 校验**，不匹配立即 `(False, "sha256_mismatch")` 返回，**绝不执行哈希不匹配的二进制**；哈希匹配且 `require_exec_check=True` 时才可选运行 `subprocess.run([file_path, "--version"], timeout=5, creationflags=subprocess.CREATE_NO_WINDOW)` 检查版本（默认 False 防未知 flag 起 GUI；在注释与契约写明 Tidebar 当前主程序尚未实现 `--version` stdout 输出，后续应加）。
   - 文件交接与回滚模拟函数（对传入的目录路径操作，单测在 `tempfile.mkdtemp()` 临时目录里用文本假文件运行）：`handover_swap(exe_path)`（把 `exe` 改名 `.old`，若已有 staging `.new` 则把 `.new` 改名正式 `exe`，返回成功/失败，失败时尽量恢复原状态）与 `finalize_or_rollback(exe_path, healthy: bool)`（`healthy=True` 删除 `.old`；`healthy=False` 删除坏 `exe`、把 `.old` 改回正式名并返回 `"rolled_back"`）。
3. `tools/test_release_manifest.py`（纯单测，≥ 15 个断言/用例，直接 `python tools/test_release_manifest.py` 退出码 0）：
   - 用临时假 exe 文件测：正确 SHA-256 通过；错 SHA-256 拒绝且**通过 marker 文件断言坏文件根本没被执行**（用一个 `.py` 脚本代替或把 exe 换成会写 marker 的脚本——把 `verify_candidate` 设计为只对 `run_version_check` 提供可注入 runner 参数，测试传 fake runner，断言 runner 在哈希不匹配时调用次数 == 0，干净可测！）；大小写 hex 兼容；损坏 manifest 拒绝；
   - 在临时目录模拟：`handover_swap` 后坏版本 `finalize_or_rollback(..., healthy=False)` 恢复原文件内容；好版本 `healthy=True` 删除 `.old`；目录权限/缺 `.new` 时安全不丢原 exe。
   - 跑通 `python tools/test_release_manifest.py` 与 `python tools/package_release.py --skip-build`（只打包当前 `dist/tidebar.exe` + 文档，秒级完成，产物在 `dist/release/` 不入 git）。

## 契约与提交
- 写 `CONTRACT-B4-SOAK-RELEASE.md`：用法命令、报告字段说明、lead 跑 120s 冒烟与 24h 正式压测的命令、自更新原生实现建议（C++ `win/update.cpp` 需要做什么、`.bak`/`--version`/签名现状）。commit 你的 3 个 `.py` 文件（不 commit 临时测试目录），worker_done 简明回报。目标 30 分钟内。
