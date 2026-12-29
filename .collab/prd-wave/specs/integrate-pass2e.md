你是 Tidebar PRD 冲刺的**集成 worker（Pass 2E，全新上下文）**。基线是 Pass 2D 已由协调者合并到 `main` 的版本。本批接线剩余的外壳交互与无障碍大项（源码模块都已在 main 仓库内）：
1. **G-02 UIA Provider 接入真实 Tidebar 主窗口**（`win/uia.cpp` + `WM_GETOBJECT` + Blood 节点快照推送与 UIA 动作队列轮询 + .NET `UIAutomationClient` 对真实 `tidebar.exe` 的黑盒验证）；
2. **`X-07` 虚拟桌面过滤**（`win/vdesk.cpp` + `vdesk_filter`，菜单 cmd **501** 默认关 `VD_ALL`）；
3. **`X-07` / blood-bar 窗口拖到屏幕边缘/角落分屏与补全其余窗口**（`snap_layout` + `win/snap_place.cpp` 落位 + `snap_place_bridge`）；
4. **`X-03` 悬浮面板 / 原地展开两模式**（`panel_mode`）与 **`X-02` 岛顺序重排与持久化**（`island_order`——注意契约指出的 `layout.hit_test` / hover 假设 `apps_x=0` 的 3 处偏移补丁）；
5. **可选默认关闭增强**：预览延迟可配与液态桥（`preview_fluid`，默认关闭像素零变化）、Home 卡片开关（若前面批次还没接 `home_draw_cfg`，本批补上并真机验证「禁用某卡片后不渲染」！）。

## 严格纪律
- 先读主工作树 `E:/CodingXM/Tidebar/.collab/prd-wave/` 下 `CONTRACT-PASS1-RESULT.md` 及 `CONTRACT-PASS2A/B/C/D-RESULT.md`（存在的都读）与 `MENU-IDS.md`（**菜单 cmd 以本表为最高准绳**，契约里旧编号冲突的一律按表改，main 与 comp_host 同步改号）。
- 你拥有本工作树的 `src/main.blood`、`package.blood`、`win/comp_host.cpp`、`win/win_enum.cpp`、`win/native.h`、`src/bridge.blood`、`src/layout.blood`（**仅允许在 `layout.blood` 做契约要求的 `hit_test` `apps_x` 偏移小改并跑通 `layout` 全部单测；不要动其他布局逻辑**）与 `tools/verify-*.py`、`docs/PRD-STATUS.md`、`docs/SMOOTH-PARITY.md`、新测试脚本/截图。
- **合并铁律**：`package.blood` `c_sources` 只追加 `"win/uia.cpp"`、`"win/vdesk.cpp"`、`"win/snap_place.cpp"`，`libs` 按 `CONTRACT-S4B-G02.md` 追加 `"uiautomationcore"`（保留全部现有 libs！）；`main()` `provide` 链与 `run_app`/`switcher_run`/`draw_frame` 的 `needs` **只合并追加，绝不整段覆盖前批已加的 service**（特别是 `bridge_sl`/`bridge_launch_ext`/`bridge_upd` 若 Pass 2D 加在 `main()` 内层/顶层、`bridge_na`、`bridge_procs` 等全部保留）。**每加完一批 `provide` 先跑 `blood check`**！
- **安全与测试保护**：
  - UIA `Invoke` 黑盒测试**只对安全测试节点调用**（例如自建的测试 dummy 应用槽位按钮或明确的「开始/时钟之外的测试目标」——**绝不 Invoke 电源关机/退出 Tidebar/隐藏任务栏按钮**！对「开始菜单」按钮 Invoke 打开开始面板验证它真实触发动作后 Esc 关闭，这是安全且极佳的 UIA 验证！）；UIA 测试只读查询 Name/Value/BoundingRectangle，最后确认窗口状态恢复。
  - `Ctrl+Alt+Shift+R` 紧急恢复键不可禁用；隐藏真实任务栏测试只走 `TIDEBAR_SURVIV_MOCK=1`；电源/卸载不执行确认。
  - 配置保护：测试用临时沙箱 `APPDATA`/`LOCALAPPDATA`（确认 `settings.blood` 读环境变量后使用；写死则备份恢复），测完恢复原剪贴板文本，不留 dummy 进程和 `tidebar.exe`。
- **GUI/编码纪律**：`PYTHONUTF8=1`、最小化 `"Orca"`（类 `Chrome_WidgetWin_1`）并 `finally` 恢复；Python `subprocess` 用 `encoding="utf-8", errors="replace"`；你是本批唯一跑 `tidebar.exe` GUI 的人。

## 必读契约（主工作树 `E:/CodingXM/Tidebar/.collab/prd-wave/`）
1. `CONTRACT-S4B-G02.md`（G-02 UIA Provider 接入——已经经过独立 fixture .NET 27/27 验证的 `win/uia.cpp`）：
   - `package.blood` 加 `"win/uia.cpp"` 与 lib `"uiautomationcore"`；
   - `win/comp_host.cpp`：`#include <uiautomation.h>`（或契约指定的头，契约里给出已 `cl /Zs` 编译 0 error 的 include 与代码），WndProc 里加 `WM_GETOBJECT` 分支：**判断 `(LONG)lParam == (LONG)UiaRootObjectId`**（注意是 `lParam`！），调 `UiaReturnRawElementProvider(hwnd, wParam, lParam, tb_uia_provider())`；初始化/创建窗口后调 `tb_uia_attach_hwnd((uint64_t)hwnd)`，销毁资源时调 `tb_uia_shutdown()`；`bridge.blood` 无需加（Blood 用 `src/uia_bridge.blood` 的 `tidebar.bridge_uia.Native` 合并进 `main()` provide 与 `run_app` `needs`）。
   - `main.blood` 节点快照推送与动作轮询：按契约的最小节点集（应用槽位按钮 Name 如 `"应用：<名称>"`、时钟按钮 Name `"时钟"`、系统信息胶囊 Name `"系统信息"`、桌面按钮 Name `"显示桌面"`，以及当前打开面板的代表性按钮/滑条节点（可选至少开始/快捷面板几个控件））→ `uia_tree.pack_nodes(...)` 在 `dirty` 或节流 ~500ms 时推给 `uia`；每帧轮询 `tb_uia_take_action`（按 `uia_bridge` 真实函数名与 `uia_tree.decode_action` 解码）执行对应安全动作（例如点击应用槽位激活窗口、时钟切预设、或快捷面板按钮——在测试环境 `TIDEBAR_TEST_KEYS` 下允许 UIA Invoke 触发对应 `hit` 行为，代码直接调用现有的槽位激活/面板按钮处理函数即可，写清楚调用的是哪个现有动作函数，绝不去伪造鼠标移动）。同时若有键盘焦点环 `kbd_nav` 状态在 main，绘制焦点环（可用细 accent 框，鼠标移动隐藏，键盘 Tab 才显示——若与现有命中绘制冲突可只做模型与节点 `IsKeyboardFocusable` 标志，契约诚实注明焦点环视觉进度）。
   - **编写 `tools/verify-pass2e-uia.py`（PRD G-02 验收标准直接复现）**：用 `PYTHONUTF8=1` 跑真实 `dist/tidebar.exe`（沙箱配置，dummy 窗口 2 个）→ PowerShell 调 `.NET System.Windows.Automation`（参考 `tools/verify-uia.py` 的 PowerShell UIA 调用方式——直接读 `tools/verify-uia.py` 看它怎么从 Python 调 PowerShell 执行 .NET UIA 脚本并传 JSON 回来，完全复用它的驱动函数！）→ 对真实 Tidebar 主窗口 `FromHandle(hwnd)`：
     1. 能找到含本地化 Name 的交互节点（例如 Name 含 `"时钟"` 或 `"应用"` 或 `"系统信息"` 的节点数 ≥ 2）；
     2. 读取各节点 `ControlType` 非空、`BoundingRectangle` 落在 Tidebar 主窗口屏幕矩形（或其上方合理区域）内；
     3. 对一个**安全测试目标**（如 dummy 应用槽位按钮节点）调 `InvokePattern.Invoke()`（若该节点暴露了 InvokePattern）→ 断言产生了预期效果（例如 dummy 窗口被激活成为 foreground 或计数器记录到动作——给 dummy 窗口激活前后 `GetForegroundWindow` 变化做断言最硬！）；若槽位节点没接 Invoke 则对开始/菜单节点测试安全 Invoke，或如实验证 `InvokePattern` 可获取并验证一次安全调用成功；
     4. 全部测试后 Esc 关面板、`WM_CLOSE` 干净关闭 Tidebar（exit 0）。输出 `SUMMARY x/y PASS`。若某项 UIA pattern 在自绘节点未暴露，`uia.cpp` 已实现好的 flags 对应上即可（`uia.cpp` 本身已在 fixture 验证过 4 种 pattern，只需 Blood `uia_tree` flags 传对！）。
2. `CONTRACT-VDESK.md`（`win/vdesk.cpp` + `vdesk_filter`）：
   - `package.blood` 加 `"win/vdesk.cpp"`；`main()` provide **合并**加 `tidebar.bridge_vdesk.Native`，`run_app` 与 `switcher_run` `needs` 同步加（`switcher_run` 签名若契约加 `vd_policy` 参数，main 里调用 `switcher_run` 的地方一起传参）；
   - 菜单项 `cmd` 按 `MENU-IDS.md` 为 **501**（放在 Hub 已有的「安全与任务栏」子菜单末尾！注意 Hub 已有菜单 cmd 300/301/302，加 501 进去**不影响任何子菜单测试**（没有 verify 断言「安全与任务栏」子菜单项数）——比放顶级更安全！勾选状态用独立静态 `g_vd_menu_checked` + `tb_set_vd_menu_checked`（或契约方式）同步）；默认 `VD_ALL=0` 默认顺序行为与现状完全一致。
   - 按契约替换 `switcher_run` 里的过滤索引列表生成（保持 `filtered` 与 `filter_indices` 原始索引一致）；黑盒验证默认 `verify-switcher.py` 18/18 和 `verify-x07-parity.py` 13/13 全过。
3. `CONTRACT-SNAP-PLACE.md`（`win/snap_place.cpp` + `tidebar.bridge_sp.Native` + `CONTRACT-SNAP-LAYOUT` `src/snap_layout.blood`）：
   - 应用契约里已预验证 `blood check` 的补丁（`package.blood` 加 `"win/snap_place.cpp"`、`bridge.blood` 加 `group_window_hwnd` 声明、`comp_host.cpp` 加 `tb_group_window_hwnd` 3 行导出（若 `win_enum` 需要对应 getter 函数——读契约写的是 `comp_host` 调用 `tbenum::...` 还是在 `win/win_enum.cpp` 加导出：按契约写，若涉及 `win/win_enum.cpp` 允许你改它加该 getter）、`main.blood` provide `bridge_sp.Native`、拖动 `pull` 阶段计算 `zone_at` 并在松开时若 `zone != Z_NONE` 用 `rect_for_zone` + `fill_rects` 分屏落位，否则原 `pull_end` 原位落下）；
   - 预览目标框若契约说可选 layered preview window 就不画（只落位分屏，避免新窗口复杂度；或画在主窗口能画的位置——以稳定不破坏测试为先）。给边缘分屏加一个设置/菜单开关（默认可开启但必须验证 `verify-a06.py` 22/22 100% 通过——因为 A-06 拖出落点在屏幕中部 `Z_NONE` 走原位路径！）。
   - 黑盒验证：在 `tools/verify-pass2e-uia.py`（或单独 `verify-pass2e-snap.py`）写一个**边缘拖放分屏测试**：用 2–3 个 dummy 窗口启动、打开组内预览或调用现有拖拽路径拖到屏幕最左边缘 18 DIP 热区内松开 → 断言目标窗口矩形变成接近左半屏（`x ≈ work.left`、`w ≈ work.w/2` 容差 ±30px）！如果 Blood `pull` 自动化拖拽测试实现复杂，可参考 `tools/verify-a06.py` 是怎么模拟拖出窗口的（它 22/22 里已有 drag-out 鼠标按下+移动+松开全流程！直接 import/复用它的拖拽辅助函数，把 drop 终点改到左边缘即可，然后 `verify-a06.py` 原脚本也再跑一遍确认中部 drop 仍是原位不动 22/22）！
4. `CONTRACT-ISLAND-ORDER.md`（`island_order.blood`）与 `CONTRACT-S6C-MODES.md`（`panel_mode.blood`）：
   - 两者都是默认 `island_order = default` 与 `floating = 1` 时**与原布局完全一致**才安全：在 `layout`/`main` 测试里或黑盒里确认默认启动 bar 宽度与每个岛位置与基线完全一致（`verify-taskbar.py` 14/14、`verify-x02.py` 36/36、`verify-a04-badge` 等尺寸硬断言全过是最好证明！）。
   - 岛顺序菜单 `cmd 503–507` 按 `MENU-IDS.md`（顶级「岛顺序」子菜单，不进「面板与工具」）；若接 `layout.hit_test` 的 `apps_x` 偏移，必须同步修改 `layout.blood` 的 `hit_test` 与 `main.blood` hover 偏移（按契约列出的 3 处），改完跑 `blood test -k layout` 全绿且默认顺序下所有 hit 测试不变。
   - 两模式 Floating 菜单按 `MENU-IDS.md`：S6c 契约若写 cmd 318/319/320，**319/320 已被占用，必须改用 `MENU-IDS.md` 指定的 322/323（318=悬浮开关，322=Open apps 策略循环，323=每屏显示策略循环）**！S6c 的 `modes.json` 持久化接入。关闭 Floating 时布局让位用契约里预验证 `blood check` 的最小侵入 `main.blood` 包装（`arr` 在绘制和命中两处都要一致！）。黑盒验证：切 Floating=0 打开面板后截图像素/窗口尺寸或槽位偏移变化（只断言窗口稳定不崩、面板打开正常、切回 Floating=1 恢复原 bar 尺寸！避免对复杂 `arr` 偏移做脆弱像素坐标硬编码断言）。
5. 可选默认关闭的 `preview_fluid`（`CONTRACT-PREVIEW-FLUID.md`）：`liquid_bridge` 默认 0，`preview_delay_pref` 默认 0 → 默认延迟仍是 320ms，像素 0 变化。接上 helper 供后续 CLI `--liquid-bridge` 或设置开关使用（或菜单 cmd 从 `MENU-IDS.md` 选一个空号登记，如 `cmd 324` 切换液态桥开关并持久化到独立小 json 或会话值）。Home 卡片掩码若 Pass 2A 已接则跳过，没接且 `home_draw_cfg` 已在 `src/panel_home.blood` 则按 `CONTRACT-HOME-CARDS.md` S6e 节接上（含菜单 cmd 325–333 按 `MENU-IDS.md` 和 `home_hit_cfg`）。

## 门禁与全量验证（Orca 最小化、`PYTHONUTF8=1`）
1. `blood check` ok；`blood test --timeout 15` 全绿（记录数字）；`blood build -o dist/tidebar.exe` 成功（PE 导入必须零 `VCRUNTIME140`/`MSVCP140`——`m0_gate` 也会强制查这一项，`uia.cpp` 与 `vdesk.cpp` 已预验证零 VC 导入，若链接报错或导入检查失败按 `ENGINEERING-NOTES` 静态 `libvcruntime` 规则修）。
2. 跑你的新 UIA / 分屏黑盒脚本，要求真实 PASS（UIA 至少 Name/ControlType/BoundingRectangle 断言全过 + 安全 Invoke 或 pattern 验证；分屏 drop 落左半屏断言）。
3. 全量回归脚本列表（存在的都跑）：
   - `verify-panels`、`verify-wave2-panels`、`verify-prd-p1`、`verify-pass2a-home`、`verify-pass2b-panels`、`verify-pass2c-parity`、`verify-pass2d-special`、`verify-panel-motion`、`verify-startmenu`、`verify-a06`（22/22 重点防拖出回归！）、`verify-taskbar`（14/14）、`verify-x02`（36/36）、`verify-a04-badge`、`verify-a05-overflow`、`verify-switcher`、`verify-x07-parity`、`verify-m7-statusline-gate`（21/21）
   - `python tools/tests/m0_gate.py`（官方完整跑一次，目标 **19/19**！若因环境抖动 18/19，单独安静重测失败项确认通过并如实记录，最多整门重跑 2 次）
   - `python tools/check-license.py`、`python tools/check-prd-coverage.py`
4. 更新 `docs/PRD-STATUS.md`：
   - **审慎评估哪些行现在真正满足 PRD 验收可标「已完成」**：只有同时满足「PRD 该 ID 整行验收文字全部达成 + 代码文件存在 + 测试脚本存在 + 最新 `gate-runs.json` 有对应 M0 通过记录 + 截图/日志证据真实存在且非空」的行才允许改 `已完成`；**绝不允许只为提高数字而放宽标准**！UIA `G-02` 若 Name/Value/Invoke/全键盘导航已实机验证（键盘焦点环视觉也实现则更好；若键盘焦点环视觉还没做满 PRD 文字就保持 `进行中` 并写清楚完成度）；`X-07` 若 gliding frame / 拖出分屏 / 过滤 / 焦点归还等已全部接并验证可更新状态或备注（对照行验收文字决定，多数仍保持 `进行中` 并在备注里详述实测通过的子项）。其它行（`X-02`、`X-03`、`X-05`、`X-06`、`D-01`、`B-04` 等）更新真实代码位置、测试脚本路径、截图路径和备注（新增的测试脚本路径写进「测试脚本」单元有助于证据齐整；若新增脚本不在 `m0_gate.py` 里，可用 `run_prd_evidence.py`（`tools/run_prd_evidence.py --only <脚本>`，已合并进 main 的话）在安静环境补记官方 `gate-runs.json` 条目——只在测试真实 PASS 后补记，格式由该脚本原生写）。
   - 每次改完运行 `python tools/check-prd-coverage.py` 必须 PASS！
   - `docs/SMOOTH-PARITY.md` 追加 Pass 2E 集成记录（详细列完成项与门禁数字）。
5. 写共享 `E:/CodingXM/Tidebar/.collab/prd-wave/status/pass2e-integrator.md` 与 `CONTRACT-PASS2E-RESULT.md`（最终集成总结与 PRD 状态分布数字）。
6. 提交到分支（源码、脚本、截图与正式门禁 json/log 证据（m0 日志现已被 git 跟踪！）、文档；还原 `design/` 临时背景图抖动；确认 `git status` 干净无残留杂物），worker_done 简明回报（commit hash、门禁数字、`已完成/进行中/未开始` 行数变化及每行晋升理由、截图与证据路径、剩余未完成项诚实清单）。
