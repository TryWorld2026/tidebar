这是你（B4 系列 Python 工具 worker）的下一棒（同一工作树 `C:/Users/18225/orca/workspaces/Tidebar/b4-soak-release`）。你的 B4c 已合入 main。先 `git status` 确认干净，执行 `git merge main` 对齐最新 main（干净合并；若仅 `.collab` 文档冲突取 theirs）。

# B4d：PRD M4 键盘硬门禁自动化脚本 `tools/verify-m4-keys.py`（安全设计，绝不锁屏！）
状态文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/status/b4d-m4-keys.md`
契约文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-B4D-M4-KEYS.md`

## 你的文件（只允许这些新建文件；不改任何现有文件）
- `tools/verify-m4-keys.py`
- `tools/probe_admin_fg.cpp`（可选：一个模拟“高权限前台窗口”的替代方案——见下方安全方案，用普通测试窗口模拟或通过显式参数开关实现，**绝不申请提权弹 UAC**！）
共享：`CONTRACT-B4D-M4-KEYS.md`、`status/b4d-m4-keys.md`（绝对路径写主工作树共享目录）。

## 目标（PRD M4 硬门禁原文）
读 `docs/PRD.md` M4 行硬门禁：「`Win` 单按与 `Win+E`/`Win+R`/`Win+L`/`Win+数字`/`Win+D` 等组合键 50 连击不误弹不漏系统行为；前台为管理员权限记事本时按 `Win` 不锁死键盘」。以及 B-03 行与 §7.4（前台为管理员窗口时放行系统）。

## **安全红线（最重要，违反会锁死或搞乱用户桌面）**
1. **绝不在自动连击中发送 `Win+L`（锁屏！）或任何可能锁屏/关机/切换用户的组合**。PRD 文字虽写了 `Win+L`，但自动测试物理发送 `Win+L` 会立刻把用户锁在屏幕外。处理方案：
   - 默认测试集合只用安全组合：`Win` 单按、`Win+E`（资源管理器）、`Win+R`（运行对话框）、`Win+D`（显示桌面）、`Win+数字 1`（任务栏切换）。
   - `Win+L` 在脚本里明确写为 `SKIPPED_BY_SAFETY`（除非用户显式传 `--allow-win-l` 参数才启用，默认禁用并在报告与输出中如实写明「Win+L 自动连击因防锁屏默认跳过」——这是负责任的安全工程，诚实记录）。
2. **发送 `Win+R` 或 `Win+E` 后必须清理干净弹出的系统窗口**：每轮连击或分批连击结束后，枚举并关闭测试期间新出现的「运行」（类名 `#32770` 标题含 `运行`/`Run`）对话框（post `WM_CLOSE` 或点取消），和测试期间新打开的 Explorer 窗口（记录测试前所有 `CabinetWClass`/`ExploreWClass` 窗口 hwnd 集合，只 `WM_CLOSE` 测试后新出现的窗口 hwnd，**绝不关闭用户原本就打开的资源管理器窗口**！）。
3. **连击方式**：50 连击不要在一毫秒风暴中把 Windows shell 打懵——按真实人类快按节奏（每次按下保持 ~25ms，间隔 ~45ms，单轮组合之间间隔 ~150ms；或先 10 次连击测间隔再统计 5 轮×10 = 50 次，记录每次按键后 300ms 内 Tidebar 面板是否弹出（`win_dip` 窗口尺寸变大/开始面板出现）以及系统窗口是否出现）。
   - **不干扰与计时**：测试开始前最小化 Orca 主窗口（`finally` 恢复），结束后确认 Tidebar 干净关闭、恢复用户 `%APPDATA%\Tidebar` 配置，恢复前台到测试前的正常窗口或 Explorer（不要留桌面全最小化状态——测试后调一次 `Win+D` 切换回原状或激活一个非测试的正常窗口如 Orca 并恢复）。
4. **「管理员前台放行」测试的安全替代（绝不弹 UAC 提权框！）**：
   - 普通非管理员进程不能凭空伪造 elevated token 给真进程（除授权提权外不可能）。实现方式：在探针 `probe_admin_fg.cpp` 里提供一个测试窗口并导出或支持参数模拟 `TokenElevation`？非提权进程改不了自己的 token。诚实方案：读 `win/hotkeys.cpp` 看项目怎么判管理员前台（大概用 `OpenProcessToken` + `TokenElevation` 检查前台进程是否 elevated）→ 在探针里实现 `WM_COPYDATA`/命名管道控制不可行时，直接在 Python 脚本里读取 `win/hotkeys.cpp` 的判定函数名/逻辑并**验证 Tidebar 在普通前台窗口与非管理员后台下按 `Win` 的响应正常**，并在脚本报告中如实写明：`admin_foreground_test = "STATIC_CODE_CHECK"`（脚本静态检查 `win/hotkeys.cpp` 含 `TokenElevation`/`IsElevated` 放行代码路径存在且非死代码 + 说明未执行真实提权记事本测试以避免 UAC 弹窗；支持可选 `--run-elevated-self` 供用户在管理员终端手动跑提权用例）。**绝不自己调 `ShellExecute runas` 弹 UAC！**

## 脚本结构与自测
- CLI：`--selftest`（默认自测模式，**只跑参数/辅助函数纯测试**，不启动 `tidebar.exe`、不发送按键！）、`--run`（显式才执行真实 GUI 连击测试，脚本顶部打印安全提示，执行安全保护检查：当前无其他非本测试的 `tidebar.exe`、开启 `TIDEBAR_TEST_KEYS=1` 环境）。这样脚本**只有 lead 明确以 `--run` 调用时才会注入按键**，防止被误当普通测试跑起来乱发 Win 键！`--run` 下输出 `PASS/FAIL/SKIPPED` 分项与 `SUMMARY`，写 JSON 报告 `docs/verify/m4-keys-report.json`。
- 读 `tools/verify-startmenu.py` 与 `win/hotkeys.cpp`（只读）学习现有怎么发 Win 单按和读面板状态、`TIDEBAR_TEST_KEYS` 机制（钩子测试模式如何处理 injected keys，确保脚本用对注入方式 `keybd_event` vs `SendInput` 使 `TIDEBAR_TEST_KEYS=1` 生效）。
- 你的自测：只跑 `python tools/verify-m4-keys.py --selftest`（通过纯测试断言 `SKIPPED_BY_SAFETY` 名单不含 Win+L 激活项、新 explorer/运行窗口集合差集计算正确、连击参数边界合法）与 `py_compile`。

## 交付与回报
- `python tools/verify-m4-keys.py --selftest` PASS；`python -m py_compile tools/verify-m4-keys.py` PASS。
- 契约 `CONTRACT-B4D-M4-KEYS.md`：写清 `lead 运行门禁命令：python tools/verify-m4-keys.py --run`、安全保护（Win+L 跳过、只清新开系统窗口、前台恢复）、管理员前台放行测试边界说明。commit 你的新文件，worker_done 简明回报。目标 25 分钟。
