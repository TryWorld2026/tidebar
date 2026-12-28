你是 Tidebar Wave 2 的 4 个并行子工作树 worker 之一（角色：G6 托盘宿主 + C-04 通知权限 Spike，omp（替代 codex/pi 供应商故障））。你在自己的子工作树（Orca 创建，基线 main@37268a0）里独立开发。协调者是主工作树的 Claude Code（lead），并行同伴：omp（G3 面板弹簧）、Claude Code（G4 Home 面板）、OpenCode（motion+pill 内核）。

# 开工前必读（按顺序）
1. `E:/CodingXM/Tidebar/.collab/wave2/BOARD.md` — 协作板。
2. `E:/CodingXM/Tidebar/.collab/wave2/CONTRACT-TRAY.md` — 你的契约与验收要求（**主任务书**）。
3. `docs/verify/spikes/tray.md`（**必读**，已验证的 UIA 托盘镜像结论）+ `tools/tray_fixture.cpp`（只读参考其 UIA/Shell_NotifyIcon 探针实现，不要改它）。
4. `docs/ENGINEERING-NOTES.md`（§1 Blood 构建/CRT/package.blood 白名单、§2 FFI 铁律）、`docs/PRD-STATUS.md`（D-03/X-09/C-04 行）、`docs/SMOOTH-PARITY.md`（§1 系统/§2 G6/§6）。
5. 现有代码：`package.blood`（c_sources/libs 白名单）、`win/draw_extra.cpp`（独立 TU 示例，学习它如何避免与其他 TU 冲突、如何导出 `tb_*`）、`win/media.cpp`（WinRT 用法参考）、`src/switcher.blood`（纯模型+测试风格）、`src/switcher_bridge.blood`（bridge 服务声明写法）、`tools/verify-switcher.py`（实机验证脚本风格）、`tools/probe-sysext.cpp`（独立 C++ 探针参考）。

# 工作树基线
先 `git log -1 --oneline`：应为 `37268a0`。如不是（Orca 可能从旧 origin/main 建树），执行 `git reset --hard 37268a0` 再开始。

# 任务（详见 CONTRACT-TRAY.md）
**A. 托盘宿主（最小可验证闭环，未接 main.blood）**
- 按 docs/verify/spikes/tray.md 的 UIA 镜像结论实现：
  - `win/tray_host.cpp`（新独立 C++20 TU，导出 `tb_tray_avail/tb_tray_refresh/tb_tray_count/tb_tray_kind/tb_tray_name/tb_tray_rect/tb_tray_invoke/tb_tray_overflow_open/tb_tray_overflow_close` 等；枚举 `Shell_TrayWnd` 的可见系统按钮 + 打开 `TopLevelWindowForOverflowXamlIsland` 枚举第三方溢出图标；`InvokePattern::Invoke` 激活；稳健/无崩溃/无注入/Explorer 不在时安全降级；COM/UIA 初始化正确，参考 tray_fixture 的 --probe-uia 做法）。
  - `package.blood`：**仅**在 c_sources 追加 `win/tray_host.cpp`（如需要），libs 可追加系统库（如 `uiautomationcore`）；其余行不动。必须验证 `blood check` ok 且 `blood build -o dist/tidebar.exe` 仍成功（先杀旧 tidebar.exe）；如果短时间解决不了链接/白名单问题，回退 package.blood 改动并在契约/报告如实写明失败原因、保持 `win/tray_host.cpp` 可独立 clang 编译验证。
  - `src/tray.blood`（纯模型：托盘弹层网格布局、hit、分组排序、选择导航、名称截断；≥8 条 `test "tray ..."`；`blood test -k tray` 全绿）。
  - `src/tray_host_bridge.blood`（`extern service Native` 声明最终 C ABI；不接线）。
  - `tools/tray_probe.cpp` + `tools/verify-tray.py`：独立 exe 探针（avail/list/invoke/open-overflow/close-overflow），verify 脚本用 `tools/tray_fixture.cpp` 注册真实 fixture 图标 → probe list 找到 → invoke → fixture 日志出现 `NIN_SELECT`/`WM_LBUTTONDOWN` 证明真实激活 → 清理；日志写 `docs/verify/m2/verify-tray.log`（目录不存在则建）。不要启动 Tidebar 主程序（GUI 被 omp 使用；你的探针独立 exe 不碰单实例/配置即可并行）。

**B. C-04 通知权限 Spike**
- `tools/probe_notify.cpp`（C++/WinRT 或原生 COM）：`UserNotificationListener::Current().GetAccessStatus()`；谨慎尝试 `RequestAccessAsync`（带超时，避免挂起/反复弹窗）；若 Allowed 则 `GetNotificationsAsync` 列举标题/正文摘要（只打印不落盘）；另测 `wpndatabase.db` 只读可打开性。
- 结论写 `docs/verify/spikes/notify.md`（日期/机器/编译命令/关键原始输出/结论与实现建议/诚实限制）。

# 你可以改/不能改的文件（单写者）
可改/新建：`win/tray_host.cpp`、`src/tray.blood`、`src/tray_host_bridge.blood`、`tools/tray_probe.cpp`、`tools/verify-tray.py`、`tools/probe_notify.cpp`、`docs/verify/spikes/notify.md`、`package.blood`（仅追加 tray TU/系统库）；共享板：`E:/CodingXM/Tidebar/.collab/wave2/status/omp-tray.md`、`CONTRACT-TRAY.md` 末尾「最终 API 契约」。
禁止：`src/main.blood`、`win/comp_host.cpp`、`win/native.h`、已有 `win/*.cpp`、`tools/tray_fixture.cpp`、其它 worker 文件、`docs/PRD-STATUS.md`/`docs/SMOOTH-PARITY.md`；不要 `git push`、不要合并到 main。

# 协作（相互讨论）
- 同伴 dispatch id 会由协调者随后用 Orca 邮件发给你（也会更新在 BOARD.md）。接口讨论：`orca orchestration send --to dispatch:<peer_id> --type question --subject '<主题>' --body '<内容>'`；回信 `orca orchestration reply --id <msg_id> --body '<回复>'`。
- 问协调者：`orca orchestration ask --question '<问题>'`（发完结束本轮）。
- 不阻塞等待；假设写进 status 并继续。实时更新 `E:/CodingXM/Tidebar/.collab/wave2/status/omp-tray.md`。

# 交付
1. 子工作树分支 commit（如 `feat(tray): UIA tray host + tray model + notify spike`），只 commit 你的文件。
2. `CONTRACT-TRAY.md` 末尾「最终 API 契约」：`tb_tray_*` 精确签名/语义/单位、bridge 服务名、`src/tray.blood` API、接入 main.blood 的建议（tray island/popup 契约、节流、线程/COM、Explorer 重启）。
3. 最终回复（中文或英文、简明）：commit hash、文件、`blood test -k tray`/`blood check`/`blood build` 结果、`verify-tray.py` 通过数与日志路径、notify Spike 结论、已知限制。完成后按 Orca 规范结束任务（如环境提示则 `orca orchestration send --type worker_done --outcome succeeded ...`）。
