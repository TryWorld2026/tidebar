你是 Tidebar PRD 冲刺的**集成 worker（Pass 2B，全新上下文）**。基线是 Pass 2A 已由协调者合并到 `main` 的版本（Pass 1 + Pass 2A 已接线：Pass 1 的 6 项 + Home 持久化/文本输入快速添加/`Tidebar-local.ics`/日历月视图 `panel_id 13` cmd 311 / 便签 `.md` 镜像；「面板与工具」子菜单此时应已是 **13 项**）。本批由你负责接线：开始菜单 Pinned/Recent 分区 + MRU、卸载安全链、UWP 应用入搜索与启动、Stash 面板与桌面拖入、Top 进程与存储面板、屏幕时间面板、Wi-Fi 网络面板。

## 严格纪律（与前几批相同）
1. 先读 `E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-PASS1-RESULT.md` 与 `CONTRACT-PASS2A-RESULT.md`（主工作树绝对路径）——知道前面批次已改了哪些 `main.blood` 变量、helper 名、菜单项与绘制分支，**不要覆盖或重声明同名变量**（在现有基础上追加你需要的变量/函数）。
2. 你拥有本工作树的 `src/main.blood`、`package.blood`、`win/comp_host.cpp`、`src/bridge.blood`（需要时）、`tools/verify-*.py`（同步菜单/尺寸期望）、`docs/PRD-STATUS.md`、`docs/SMOOTH-PARITY.md` 以及新测试脚本与截图。不改其他 `.blood` 模块内部（调用它们的 public 接口即可；若模块签名与契约不符先 grep 源码确认真实签名再写调用）。
3. **多契约合并铁律**：`main()` 的 `provide` 链和 `run_app` `needs` **只能累加合并，不能整段覆盖前批已加的 `bridge_na` / `bridge_clip_paste` / `bridge_power` / `bridge_tin` 等**！`package.blood` 的 `c_sources` 在现有数组末尾**追加**新 TU 条目。每合并一处就跑 `blood check` 验证。
4. **GUI 与编码纪律**：你是本批唯一运行 `tidebar.exe` GUI 的人。所有实机 verify/m0 用 `PYTHONUTF8=1` 运行并在临时包装脚本里最小化标题 `"Orca"` 类 `"Chrome_WidgetWin_1"` 窗口（`finally` 恢复）。Python `subprocess` 捕获文本一律 `encoding="utf-8", errors="replace"`。测试结束清理自起 dummy 与 `tidebar.exe`。
5. **破坏性动作安全红线**：
   - **卸载**：卸载链接好后，自动化测试**绝不执行真实卸载命令**！可以验证卸载匹配函数选中项、确认提示文本正确，并在确认弹窗点「取消/否」或完全不触发卸载执行分支。绝不在测试里卸载本机任何软件（包括 Tidebar 自己！）。
   - **电源**：不碰任何电源动作确认执行。
   - **UWP 启动**：可以写一个最小实机点击 UWP 启动测试（例如启动系统自带「计算器 Calculator」`Microsoft.WindowsCalculator` 后找到它的窗口并正常关闭它——**只启动这一个无害自带应用且测完关闭它的窗口**，不要批量启动一堆 UWP 应用）。如果不确定 AUMID 就跳过 launch 实机只测列表显示，在报告写明。
   - **用户配置保护**：所有会写配置的测试把子进程的 `APPDATA`/`LOCALAPPDATA` 指向临时沙箱目录（先读 `src/settings.blood` 确认它读环境变量还是写死路径；写死则先备份再恢复），测完清理临时沙箱。绝不碰用户真实 `%APPDATA%\Tidebar` 里的文件（备份恢复兜底）。

## 必读契约（主工作树 `E:/CodingXM/Tidebar/.collab/prd-wave/` 下）
1. `CONTRACT-B6-START.md`（`panel_start.start_draw2/start_hit2` Pinned/Recent 分区 + `start_sections` MRU/Pinned、`recent.json` 持久化，以及 `win/uninstall.cpp` / `tidebar.bridge_uninst.Native` 卸载枚举接入；注意 Pass 1 的 `panel_start` 新增 kind_label 别覆盖掉——你只替换 `main.blood` 调用处）。
2. `CONTRACT-UWP.md`（`win/uwp_apps.cpp` + `tidebar.bridge_uwp.Native` 与 `src/uwp_model.blood` `combine_apps`：**重点处理 UWP 与 `.lnk` 应用混排时的索引映射问题**——点击某个搜索结果时，必须准确区分它是 `.lnk`（调 `bridge_launcher.Native.open(launch_idx)`）还是 UWP（调 `bridge_uwp.Native.launch(uwp_idx)`），写 ≥ 1 个单元或脚本测试覆盖索引映射正确性！开始面板搜索时把 UWP 名放进搜索候选或按 `uwp_model` 契约合并——读 `CONTRACT-UWP.md` 选它推荐的、不与 `start_draw2` 冲突的方案，并在临时副本验证 `blood check`）。
3. `CONTRACT-S3-SHORTCUTS.md`（读卸载匹配 `shortcuts.app_from_registry`（S3b 加的适配 B6 卸载行的函数）与 `plan_uninstall` 签名、`bridge_power` 的 `uninstall_run`（`CONTRACT-S3B` 已在 S3 契约顶部更新）→ 接线开始面板应用右键卸载或面板卸载入口：**必须经过确认对话框确认后才调 `uninstall_run`；`UN_SETTINGS` 打开 `ms-settings:appsfeatures` 兜底**。若卸载入口要放右键菜单需改 `win_enum`/`comp_host`，简化方案：**在 Stash 或开始面板底部/卸载搜索词触发卸载匹配**（例如搜索词 `uninstall xxx` 或 `卸载 xxx` 由 `shortcuts` 卸载计划触发，或在应用搜索结果的 Alt+Enter / 右键走已有菜单前先支持「卸载 <应用名>」搜索命令——优先选**不改动 C++ 原生菜单结构**的方式，在 Blood `main.blood` 内做「卸载 xxx」搜索指令 → 调 `shortcuts` 卸载匹配器显示确认方案）。同时把 `win/uninstall.cpp` 加进 `package.blood` 并 `provide` `bridge_uninst.Native`（可用在卸载匹配器枚举数据源）。这样零 C++ 菜单风险又给用户真实可用的「输入 卸载 微信 / uninstall git → 匹配已装卸载项 → 确认 → 执行卸载/Steam URI」完整链路！）。
4. `CONTRACT-S6-STASH-SHOT.md` 的 Stash 部分（**只接 Stash 面板 `panel_id=14`、cmd 312、`stash.json` 持久化；截图涂鸦本批先不接留给下一批**——防止一次范围过大）。读当前 `src/stash.blood` 和 `src/panel_stash.blood` 实际 API 签名再写调用（契约片段若与最新源码签名不一致以源码为准修改到 `blood check` 通过）。
5. `CONTRACT-S2C-DROP-IN.md`（`win/drop_target.cpp` + `tidebar.bridge_dt.Native` + `src/drop_route.blood`：主循环检测拖入 `WM_DROPFILES` 路径列表，写入 Stash（用你上面建好的 Stash 状态与持久化变量名）和/或剪贴板历史；启动时调 `attach_found()` 按窗口类名 attach，退出前 `detach`）。
   - Stash 行 OLE 拖出（`win/drag_out.cpp` + `drag_model`）若本批时间充裕可做（按 `CONTRACT-S2B-DRAG.md`：Stash 行按住拖出 >8 DIP 调 `bridge_drag.Native` 导出 `drag_files`），时间紧可列为下一步并在报告写明。
6. `CONTRACT-B5B-SYS-TOP.md`（`win/procs.cpp` + `tidebar.bridge_procs.Native` + `panel_sys` Top 进程与存储 `panel_id 15` cmd 314）。
7. `CONTRACT-SCREEN-BATTERY.md`（**只接 `panel_screen` 屏幕时间面板 `panel_id 17`、cmd 316 顶级菜单 + 30s 屏幕时间采样与 5 分钟持久化 + 10s 面板刷新；`battery_alert` 电池提醒检测逻辑也可接进 main 每 60s 跑，但在胶囊没接前先用状态变量记录或在设置/屏幕上显示，不弹打扰窗口**）。
8. `CONTRACT-WIFI-PANEL.md`（`panel_wifi` Wi-Fi 列表 `panel_id 18`、cmd 317 顶级菜单不进「面板与工具」；`bridge_na.Native` 已在 Pass 1 provide 好了直接可用！点行打开 `ms-settings:network-wifi` 诚实入口已在内）。

## 菜单与 verify 脚本同步（关键，一次改对别乱）
- 「面板与工具」子菜单当前应为 **13 项**（前 12 项同 Pass 1 末项音频混音器，第 13 项 Pass 2A 的日历月视图 cmd 311）。本批你往「面板与工具」只新增 **2 项**：**Stash 暂存架（cmd 312）** 和 **系统详情（cmd 314，`panel_sys`）** → 子菜单共 **15 项**（顺序与 `AppendMenuW` 顺序严格一致）。
- 同步更新 `tools/verify-panels.py`（`ITEMS` 15 项、`PANELS` 增加 Stash `(480.0, 460.0)`（以 `src/panel_stash.blood` 实际 `W/H` 为准）和 系统详情 `(以 src/panel_sys.blood 实际 W/H 为准)`，并检查是否有列表数断言）、`tools/verify-startmenu.py`（`PANEL_ITEMS` 15 项与断言文案）、`tools/verify-wave2-panels.py`（若它硬编码了菜单项数或按索引定位子菜单项，改为按菜单文字查找或更新索引）。
- 其它顶级菜单新项：cmd **316**（`屏幕使用时间…` → `panel_id 17`）、cmd **317**（`Wi-Fi 网络…` → `panel_id 18`）放 Dock **顶级菜单**（不进「面板与工具」），跑 `verify-x02.py`、`verify-taskbar.py` 确认顶级菜单没因索引硬编码挂掉（若有顶级菜单数字索引断言，改为按标签查找或更新正确索引，不删断言）。

## 面板绘制与输入规则（沿用 G3/Pass1 结构）
- 绘制放 G3 的 `if pf_vis.active` 下按 `pan_vis`（13 已有，14 Stash、15 系统详情、17 屏幕、18 Wi-Fi）分发，坐标用 `pf_vis.rect.x/y`；输入命中仍用 `panel_id` + `pf_ev.rect`；打开只设 `panel_id`、`panel_w/h`（G3 自动弹簧 `pan_vis` 同步）；关闭设 `panel_id = 0`；非文本面板 `set_key_mode(0)`，Stash 若要搜索过滤可 `set_key_mode(1)`（不写搜索就先 `0`）。

## 执行与门禁
1. 按模块小步接：UWP 卸载桥 + package.blood → start 分区与 UWP 合并索引 → 卸载命令匹配 → Stash + 拖入 → `panel_sys` → `panel_screen` → `panel_wifi`。每步 `blood check` 通过再继续。
2. `blood check` ok；`blood test --timeout 15` 全绿（记录数）；`blood build -o dist/tidebar.exe` 成功。
3. 写新黑盒 `tools/verify-pass2b-panels.py`（参考 `verify-wave2-panels.py` / `verify-prd-p1.py`，复用辅助与沙箱配置）：
   - 开始菜单打开新 `draw2` 显示 Pinned/Recent 区域（若默认无 MRU 记录 Recent 空态，Pinned 有默认项则验证像素/非空；模拟启动一个 dummy 应用后 `recent.json` 是否更新记录——读 `CONTRACT-B6` MRU 记录位置验证）；
   - 输入「卸载 <已知已装应用名片段>」或「uninstall ...」（按你实现的卸载触发前缀）验证出现卸载匹配结果行（**绝不按确认执行卸载**，只截图 `p2b-uninstall-match.png` 后 Esc 关闭面板！）；
   - 搜索一个本机存在的 UWP 应用（如 `计算器` 或 `Calculator` 或从 `uwp_model` 探针读到的本机 UWP 名——用 PowerShell 读 `%TEMP%` 探针输出或固定常见内置名「照片/计算器」匹配查询）断言搜索列表出现非空结果（或记录 SKIP 若名字本地化差异找不到，不要假 PASS）；
   - 新开 15 项子菜单里的 Stash、系统详情两个面板：尺寸匹配、亮像素非空（Stash 空态或写入 1 条测试后行、Top 进程有系统进程必然非空），截图 `p2b-stash.png`、`p2b-sys-top.png`，Esc 关闭恢复 bar；
   - 顶级菜单打开屏幕时间（316）与 Wi-Fi（317）两个顶级面板：尺寸匹配（屏幕 520×440 / Wi-Fi 420×500 以源码 W/H 为准）、截图 `p2b-screen-time.png`、`p2b-wifi.png`、Esc 关闭恢复 bar；
   - 输出 `SUMMARY x passed, y failed` 全过。
4. 全量回归（Orca 最小化、`PYTHONUTF8=1`）：
   - `verify-panels.py`（15 项更新后）、`verify-wave2-panels.py`、`verify-prd-p1.py`、`tools/verify-pass2a-home.py`（Pass 2A 脚本不回归！）、`verify-panel-motion.py`、`verify-startmenu.py`、`verify-taskbar.py`、`verify-x02.py`、`verify-switcher.py`、`tools/verify-prd-wave.py`（存在则跑，SKIP 可接受，记录 passed/skipped）、你的新 `verify-pass2b-panels.py`
   - `python tools/tests/m0_gate.py`（完整官方跑一次，期望 19/19；若单次 CPU 抖动 18/19 如实记录并单独重测波动项确认通过）
   - `python tools/check-license.py`、`python tools/check-prd-coverage.py`
5. 更新 `docs/PRD-STATUS.md` 备注（B-01 UWP 枚举与启动链路、Pinned/Recent、卸载匹配；B-02 卸载命令源；C-09 Stash 面板与桌面拖入；D-03/X-09 等已有面板不重复；E-01 Top 进程与存储入口已接；E-03 屏幕时间采样与面板已接；D-02 Wi-Fi 列表已接——全部如实写，**不新标 `已完成`**，改完跑 `check-prd-coverage.py` PASS）。`docs/SMOOTH-PARITY.md` 追加 Pass 2B 集成记录。
6. 在主工作树写 `E:/CodingXM/Tidebar/.collab/prd-wave/status/pass2b-integrator.md` 与 `CONTRACT-PASS2B-RESULT.md`（列出你新增的 main 变量名、helper 名、`panel_id` 分支位置、当前「面板与工具」15 项完整顺序，给 Pass 2C 参考）。
7. 提交到分支（保留新代码、脚本、`docs/verify/m2/` 截图、m0 正式门禁产物与 `gate-runs.json`、`PRD-STATUS`/`SMOOTH-PARITY`；`git checkout -- design` 还原测试临时背景抖动；工作树 `git status` 干净），worker_done 简明回报（commit hash、各门禁数字、截图清单、未接/已知边界）。
