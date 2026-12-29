# Pass 2E 集成执行令（协调者下发，全新上下文集成 worker）

你是 Pass 2E 集成 worker，在协调者基于最新 `main` 创建的独立子工作树中工作。你是本批唯一修改 `main.blood` 的人。

## 第一步：完整阅读
1. `E:/CodingXM/Tidebar/.collab/prd-wave/specs/integrate-pass2e.md`（**主任务书，按其范围完整执行**）与 `integrator-template.md`。
2. 前批交接契约（读主工作树绝对路径最新版）：`CONTRACT-PASS1-RESULT.md` 及所有已存在的 `CONTRACT-PASS2A/B/C/D-RESULT.md`（重点看 `CONTRACT-PASS2D-RESULT.md` 最终 `c_sources`、`libs`、`main()` provide 链与 `--statusline` 位置）。以及 `E:/CodingXM/Tidebar/.collab/prd-wave/MENU-IDS.md` 与 `DECISIONS-APPLIED.md`。
3. 模块契约：`CONTRACT-S4B-G02.md`（UIA G-02）、`CONTRACT-VDESK.md`、`CONTRACT-SNAP-LAYOUT.md`、`CONTRACT-SNAP-PLACE.md`、`CONTRACT-S6C-MODES.md`、`CONTRACT-ISLAND-ORDER.md`、`CONTRACT-PREVIEW-FLUID.md`、键盘导航 `kbd_nav` 相关契约（在 `.collab/prd-wave/` 搜 `kbd_nav` 对应契约）。
4. **合并铁律**：`package.blood` `c_sources` **只追加** `"win/uia.cpp"`、`"win/vdesk.cpp"`、`"win/snap_place.cpp"`（保留前批全部 TU）；`libs` 按 `CONTRACT-S4B-G02.md` 追加 `"uiautomationcore"`（保留全部现有 libs；确保 `m0_gate` PE 零 VC 运行时导入检查 PASS）。`main()` `provide` 链与 `run_app`/`switcher_run`/`draw_frame` `needs` **只合并追加，绝不整段覆盖前批已加的 service**（`bridge_sl`/`bridge_launch_ext`/`bridge_upd`/`bridge_na`/`bridge_procs`/`bridge_tin` 等全部保留）。每加一批 `provide` 先跑 `blood check`。
5. 菜单 cmd 一律以 `MENU-IDS.md` 为准（契约旧编号冲突时改代码与 comp_host 服从表）：cmd **501**（虚拟桌面过滤，「安全与任务栏」子菜单，默认关 `VD_ALL`）、cmd **318**（Floating panels 开关）、**322/323**（`panel_mode` 备选动作）、cmd **503–507**（「岛顺序」顶级子菜单）。以上**都不进「面板与工具」**——「面板与工具」保持 **14 项**不动！若 `panel_mode` 或 `island_order` 契约写别的 cmd，按 `MENU-IDS.md` 改号并在交接契约记录。

## 各块关键实现与安全红线
1. **G-02 UIA Provider 接真实主窗口 + 全键盘导航 `kbd_nav`**：
   - 按 `integrate-pass2e.md` 与 `CONTRACT-S4B-G02.md`：`win/comp_host.cpp` 加 `WM_GETOBJECT`（注意判断 `(LONG)lParam == (LONG)UiaRootObjectId`），创建/初始化时 attach provider，销毁时 `tb_uia_shutdown()`；`tidebar.bridge_uia.Native`（读 `src/uia_bridge.blood` 真实模块名）合并进 `main()` `provide` 与 `run_app` `needs`。
   - 节点快照推送（`uia_tree.pack_nodes`，dirty 或 ~500ms 节流推送）与动作轮询（`tb_uia_take_action` / `uia_bridge` 真实函数名）执行**安全动作**（应用槽位激活、时钟切预设、开始面板打开后 Esc 关闭等）。节点 Name 用 `"应用：<名称>"`、`"时钟"`、`"系统信息"`、`"显示桌面"` 等清晰名称，`IsKeyboardFocusable` 合理设置。
   - `kbd_nav`：Tab/方向键在岛/面板间移动焦点，Enter/Space 触发聚焦项，`Esc` 退出键盘导航；焦点环细 accent 框**只在键盘 Tab/方向键导航激活时绘制**（鼠标移动立即隐藏——保证 `m0_gate` 鼠标驱动像素截图无焦点框干扰！）。
   - **UIA 黑盒测试**：写 Python 脚本（可用 PowerShell/C# 或 ctypes 加载 .NET `UIAutomationClient`/`UIAutomationTypes` 程序集——G-02 已有 fixture 测试先例 `win/uia.cpp` 27/27 探针，读 `tools/` 下现有 UIA 测试脚本复用其加载方式，在 `.collab/prd-wave/` 搜 `UIAutomationClient`）连真实 `tidebar.exe` 窗口：
     * 验证能读到主窗口与岛/按钮子节点 `Name`/`ControlType`/`BoundingRectangle`（非空且坐标合理）、`IsKeyboardFocusable` 属性存在；
     * **Invoke 只允许安全目标**：例如 Invoke「时钟」按钮触发预设切换并验证像素/状态变化后恢复，或 Invoke「开始」按钮打开开始面板（断言开始面板打开）再 Esc 关闭。**绝对禁止 Invoke 电源关机/锁屏/重启、退出 Tidebar、隐藏任务栏、卸载、删除文件类按钮！**
     * UIA 测试也**绝不切换用户虚拟桌面**。
2. **`X-07` 虚拟桌面过滤 `win/vdesk.cpp` + `vdesk_filter`**：
   - cmd `501` 切换内部过滤标志（默认 `VD_ALL` 显示全部，关闭过滤 → 默认像素/列表与基线一致）。测试只读当前虚拟桌面 GUID 与模型过滤函数结果（模拟不同桌面归属 fixture），**绝不调用任何切换/新建/删除虚拟桌面的函数**（不碰用户虚拟桌面环境）。
3. **窗口分屏 `snap_layout` + `win/snap_place.cpp` 落位**：
   - 拖到屏幕边缘/角落的拖拽阈值与分屏布局模型 + 补全其余窗口（按契约接预览绘制与释放落位）。
   - **自动测试只能对自己创建的 dummy 测试窗口**（脚本启动的独立 dummy 进程窗口）验证落位坐标（通过 `GetWindowRect` 断言位置尺寸符合分屏模型），测完关闭这些 dummy 窗口并恢复屏幕干净；**绝不对用户已打开的真实窗口（Edge/Explorer/记事本等）做 `MoveWindow`/`SetWindowPos` 移动**！虚拟鼠标拖拽合成只在 `gui_run.py` 锁内且目标区域只落在 dummy 窗口/Bar 上，测试 `finally` 恢复鼠标位置并释放所有鼠标键（`mouse_event` LEFTBUTTONUP）与键盘修饰键。
4. **`X-03` `panel_mode`（Floating vs 原地展开）与 `X-02` `island_order`（岛顺序持久化）**：
   - `panel_mode` 两模式切换真实改变面板展开行为，cmd `318` 切换开关持久化（如 `modes.json`）。**默认模式必须与现状一致**（默认不改变现有面板展开方式与截图基线；若 `modes.json` 不存在用默认值）。
   - `island_order` 6 命令（cmd 503–507）改岛顺序并持久化；**`layout.blood` 仅允许契约要求的那 3 处 `hit_test`/hover `apps_x` 偏移小改**，改完必须跑 `blood test -k layout` 全过、`verify-taskbar.py`、`verify-x02.py`、`verify-a06.py` 全过（证明岛点击命中坐标在非默认顺序/默认顺序下都对！）。**默认岛顺序必须与 `m0_gate` 像素基线完全一致**（持久化文件放用户配置目录，测试全程沙箱+备份恢复，跑完 `m0_gate` 时配置必须是默认顺序，且测试后把用户真实配置恢复原样）。
5. **Home 卡片开关兜底与 `preview_fluid`**：
   - `home_draw_cfg` 已在 Pass 2A 接线并实测，本批只需验证未回退（不必重做）。
   - `preview_fluid`（A-06 悬停延迟可配 + 液态桥几何）按 `CONTRACT-PREVIEW-FLUID.md` 可选接入：**默认配置必须产生与现状零像素差异的效果**，测试用模型参数验证配置改变时几何计算正确，默认路径跑 `verify-a06.py` 确认无回归。

## GUI 互斥锁与沙箱
- 所有 `tidebar.exe` / `verify-*.py` / `m0_gate` 都在 `E:/CodingXM/Tidebar/.collab/gui_run.py` 锁内（已带全量后台窗口隔离与修饰键自动释放，**禁止嵌套 `gui_run.py`**）：
  - 官方 M0：`PYTHONUTF8=1 python E:/CodingXM/Tidebar/.collab/gui_run.py --owner pass2e -- python tools/run_quiet_gate.py`
  - 单个 verify：`PYTHONUTF8=1 python E:/CodingXM/Tidebar/.collab/gui_run.py --owner pass2e -- python tools/verify-taskbar.py`
- 配置与文件双保险：临时 `APPDATA`/`LOCALAPPDATA` + **真实 `%APPDATA%\Tidebar` 与 `%LOCALAPPDATA%\Tidebar` 完整备份/`finally` 恢复**；备份恢复用户剪贴板；`PYTHONUTF8=1`，`encoding="utf-8", errors="replace"`。
- 紧急恢复键 `Ctrl+Alt+Shift+R` 不可禁用；隐藏任务栏只 MOCK；不执行电源/卸载动作。测试结束确保没有残留 dummy 窗口和 `tidebar.exe`。

## 完成交付
1. 门禁：`blood check`、`blood test`（基线 1923+ 只增不减全绿，含 `layout` 单测）、`blood build`（PE 零 VC 导入）、官方 `m0_gate` **19/19**（锁内）、UIA 黑盒脚本全过（截图/日志证据存 `docs/verify/`）、虚拟桌面过滤模型测试、分屏落位 dummy 实测、`island_order` 默认与非默认顺序下 `verify-taskbar.py`/`verify-x02.py` 全过、`verify-panels.py`（14 项）/`verify-startmenu.py`/`verify-a06.py`/`verify-panel-motion.py`（锁内）通过、`check-license.py` 与 `check-prd-coverage.py` PASS。截图存 `docs/verify/m2/p2e-*.png`。
2. 更新 `docs/PRD-STATUS.md`（G-02、X-07、X-03、X-02、A-05、A-06、A-11、G-01 键盘导航部分等如实更新代码位置、测试脚本、证据路径与状态备注；未全满足的保持 `进行中` 并写清剩余项）和 `docs/SMOOTH-PARITY.md` 追加记录。
3. Commit 到你自己分支，`git status` 干净；不 push、不 merge main、不开 PR。
4. 写主工作树绝对路径：
   - `E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-PASS2E-RESULT.md`（最终完整 `c_sources` 与 `libs`、完整 `main()` provide 链与各 `needs`、新增变量/helper 签名与位置锚点、UIA 节点推送/动作函数名、kbd_nav 状态变量与绘制开关、`panel_mode`/`island_order` 配置路径与默认值、菜单 cmd 清单、为 Pass 3 预留的接入点）。
   - `E:/CodingXM/Tidebar/.collab/prd-wave/status/pass2e-integrator.md`（基线、最终 commit、精确测试数字、证据与截图路径、未完成与风险）。
