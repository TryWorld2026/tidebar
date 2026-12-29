# Pass 2B 集成执行令（协调者下发，全新上下文集成 worker）

你是 Pass 2B 集成 worker，在协调者基于最新 `main` 为你创建的独立子工作树中工作。**基线已包含**：Pass 1 + Pass 2A 全部接线成果，以及协调者合入的全部补缺模块源码（含 `start_custom.blood`、`wifi_connect` 等）。当前机器上**只有你一个 worker 在跑集成**（协调者负责合并与推送）。

## 第一步：完整阅读（绝对路径，读主工作树最新共享版）
1. `E:/CodingXM/Tidebar/.collab/prd-wave/specs/integrator-template.md`（通用纪律）
2. `E:/CodingXM/Tidebar/.collab/prd-wave/specs/integrate-pass2b.md`（**你的主任务书，按其范围执行**，结合本执行令的修正项）
3. `E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-PASS2A-RESULT.md`（**最重要**：Pass 2A 刚改过的 `main.blood` provide 链（最内层 `bridge_tin.Native`）、`run_app` needs、`c_sources`（已含 `win/text_input.cpp`）、helper 名（`cards_*`、`notes_md_*`、`ics_*`、`prompt_and_add_home` 等，**不要重名重声明**）、菜单 cmd 处理结构、「面板与工具」**当前已是 13 项**、Home `panel_id == 8` 点击结构）
4. `E:/CodingXM/Tidebar/.collab/prd-wave/MENU-IDS.md`（cmd 与 `panel_id` 唯一准绳：13 日历、14 Stash、15 系统详情、17 屏幕时间、18 Wi-Fi；`311` 日历、`312` Stash、`314` 系统详情、`316` 屏幕时间、`317` Wi-Fi、`511` Stash 持久化开关已登记）
5. `E:/CodingXM/Tidebar/.collab/prd-wave/DECISIONS-APPLIED.md`（统一口径决议，必须遵守）
6. 各模块契约：`CONTRACT-B6-START.md`、`CONTRACT-UWP.md`、Stash 契约、`CONTRACT-WIFI-PANEL.md`、`CONTRACT-M07-M08-M12-B04.md`（B-04 `start_custom`）、以及你实际用到的模块源码头部 `pub fn` 签名（**契约与源码签名不一致时以源码为准，改到 `blood check` 通过**）。

## 范围与基线修正
1. **开始菜单 Pinned/Recent + MRU + 卸载安全链 + UWP 入搜索与启动（`CONTRACT-B6-START.md`、`CONTRACT-UWP.md`）**：
   - `package.blood` 追加 `"win/uwp_apps.cpp"`、`"win/uninstall.cpp"` 等本批需要的 TU（**先读每个 `.cpp` 顶部确认可独立编入、无 `main`/`WinMain`、无同名导出冲突，libs 原则上不动**；`main()` provide 链只**累加嵌套**新 service（如 `bridge_uwp.Native`、`bridge_uninst.Native`），`run_app` `needs` 同步追加，**严禁覆盖 Pass 1 / Pass 2A 的 `bridge_na`、`bridge_clip_paste`、`bridge_power`、`bridge_tin` 等全部已有 service**）。
   - **B-04 字面要求补齐（用刚交付的 `src/start_custom.blood`，24 测已在 main 上）**：读 `CONTRACT-M07-M08-M12-B04.md` 与 `start_custom.blood` 真实签名，把三个显示开关（显示最近添加 / 显示最常用 / 显示推荐文件，JSON 持久化）、固定项拖动排序持久化、开始菜单应用右键菜单（固定/取消固定、打开文件位置、以管理员运行、卸载）接进开始面板或宿主菜单动作链（**不要破坏 Pass 1 `panel_start` 的 `kind_label` 与 `start_draw2/start_hit2` 搜索逻辑**；若 `panel_start` 内部 draw 不支持开关隐藏分区，在 `main.blood` 传入分区开关映射/或在外层控制搜索候选与右键菜单并如实记录面板内显隐实现程度）。`uninstall` 动作**只跳转 `ms-settings:appsfeatures` 或弹出确认框并测试「取消」**，绝不调用真实卸载字符串/`ShellExecute` 卸载 exe！
   - **UWP 与 `.lnk` 混排索引映射**：必须写 ≥2 个纯单测或脚本测试证明点击第 N 个搜索结果时 `.lnk` 走 `bridge_launcher.Native` 而 UWP 走 `bridge_uwp` 且 index 一一对应不串位。
   - **UWP 实机启动测试修正（重要）**：协调者的 `gui_run.py` 看门狗每 0.2s 会把 `ApplicationFrameWindow` 大窗口最小化，所以**绝不要在测试里启动「计算器」等 UWP 窗口**（会被反复最小化导致假失败和窗口残留）。只测 UWP 枚举列表非空（系统自带 UWP 应 ≥1）、索引映射正确性、搜索候选合并不崩、菜单/面板渲染截图。在报告与 PRD-STATUS 诚实注明 UWP 启动动作未做自动实机点击验收。
2. **Stash 暂存架（`panel_id=14`、cmd 312、`panel_stash` 480×460）**：
   - 菜单放「面板与工具」**末尾第 14 项**（`312 Stash 暂存架`），保持现有 13 项顺序完全不变！同步更新 `tools/verify-panels.py` 的 `ITEMS`/`PANELS`（14 项，尺寸按脚本公式）、`tools/verify-startmenu.py` 的 `PANEL_ITEMS` 与断言文案（14 项），并 grep 其它测试脚本是否硬编码 13 项（`verify-wave2-panels.py`、`verify-prd-p1.py` 等）一并同步。
   - **持久化默认关（铁律，`DECISIONS-APPLIED.md` U-09）**：`stash_persist` 默认 `false`（默认仅会话内存保留）。接入菜单 cmd **`511`**「Stash 跨重启持久化」勾选开关（`MF_CHECKED` 独立全局布尔量 `g_stash_persist` + 导出 `tb_set_stash_persist` 或直接 Blood 侧状态传入 `set_menu_state`/菜单生成处，参考 `g_home_cards_mask` 在 `comp_host.cpp` 的轻量模式，不破坏 `set_menu_state` 现有签名）。持久化开关状态本身保存到一个独立小文件 `%APPDATA%\Tidebar\stash_cfg.json`（用 `Win.write_atomic`）。当 `stash_persist=false`：不加载 `stash.json`、也不写 `stash.json`（**已有用户旧 `stash.json` 文件保留不删**）；为 true 时才读写持久化。写一个纯逻辑/脚本测试证明默认重启会话后列表为空、开启开关后写入并重新加载成功（测试全程沙箱）。
   - **OLE 拖出（`win/drag_out.cpp` + `drag_model`）**：`win/drag_out.cpp` 已在 main 上修好 MTA→STA worker 问题并新增 `tb_drag_out_selftest` 导出（读 `CONTRACT-M06-DRAG-SHOT.md` 与源码头部）。**自动测试绝对禁止调用会进入真实 `DoDragDrop` 鼠标模态循环的导出函数**（会卡住桌面直到超时）！本批若接 OLE 拖出，只接宿主手动鼠标按住拖动阈值逻辑 + 调导出函数，并在自动化脚本里只验证 `selftest`/模型拖拽距离计算，不模拟按住鼠标拖出屏幕；若不安全就留给 Pass 3 手动验收并在报告写明。
   - **桌面拖入（`win/drop_target.cpp`）安全审查（接之前必读源码！）**：先读 `win/drop_target.cpp` 全文确认它的注册方式：
     * 如果只是对 **Tidebar 自身窗口 HWND** 调 `RegisterDragDrop` / `WM_DROPFILES`（拖文件到 Stash 面板/Bar 岛）：安全可接（注意 OLE `RegisterDragDrop` 要求该窗口所在线程为 STA——主线程 MTA 时 `RegisterDragDrop` 会失败，读代码看它怎么处理，若 MTA 失败请如实记录并用 `WM_DROPFILES`（`DragAcceptFiles`，不依赖 OLE apartment）作为 Windows 原生可靠 fallback 路径）。
     * **绝对禁止**对 Explorer 桌面窗口（`Progman`/`SHELLDLL_DefView`）调用 `RevokeDragDrop`/`RegisterDragDrop`、注入 DLL 或全局钩子替换系统桌面拖放行为！若该文件含这类行为，本批跳过 `drop_target.cpp`（不加入 `c_sources`），只接 `WM_DROPFILES` 自身窗口拖入并在 PRD-STATUS 与报告如实说明原因与 PRD C-09 剩余差距。
3. **系统详情 Top 进程（`panel_sys` 460×520，`panel_id=15`、cmd 314 顶级菜单）**、`win/procs.cpp` + `src/panel_sys.blood`：菜单放**顶级菜单**（不进「面板与工具」），读源码确认真实 draw/hit 签名。只结束自己测试启动的无害 dummy 进程（如果测试结束进程功能），绝不结束任何系统/用户进程——更安全做法：测试只验证枚举非空、排序/搜索过滤、面板渲染与点击选中，不点「结束进程」执行按钮（或在沙箱专用 dummy 上由脚本单独验证结束逻辑，若涉及风险跳过并注明）。
4. **屏幕时间面板（`panel_screen` 520×440，`panel_id=17`、cmd 316 顶级菜单）**与 Wi-Fi 网络面板（`panel_wifi`，`panel_id=18`、cmd 317 顶级菜单）：
   - 菜单都放**顶级菜单**（`MENU-IDS.md` 已标顶级菜单），不进「面板与工具」（保持「面板与工具」停在 14 项！）。若顶级菜单新增项影响 `verify-x02.py`/`verify-taskbar.py` 顶级索引查找，读脚本看按 label 还是索引，必要时同步为更稳健的标签查找并跑通。
   - `panel_screen` 测试沙箱化其持久化文件；Wi-Fi 用 `bridge_na.Native`（Pass 1 已 provide）与 `panel_wifi.blood` 真实 API，Wi-Fi 点击行只打开 `ms-settings:network-wifi` 或展示详情（本批不要自动测试打开设置窗口遮挡桌面——只测模型与绘制，或通过菜单触发后立即 Esc/关闭测试窗口）。
   - 电池提醒 `battery_alert` 若你接上，在 `CONTRACT-PASS2B-RESULT.md` 写明接在哪、多久检查一次（默认 60s），Pass 2C 就不会重复初始化。

## GUI 互斥锁与测试保护铁律
- **所有**启动 `tidebar.exe` 的脚本、`m0_gate`、任何 `taskkill /IM tidebar.exe` 都必须在共享锁内运行（当前只有你跑，拿锁会是 0 等待）：
  - 官方 M0 门禁（19 项）：
    `PYTHONUTF8=1 python E:/CodingXM/Tidebar/.collab/gui_run.py --owner pass2b -- python tools/run_quiet_gate.py`
  - 单个 verify 脚本：
    `PYTHONUTF8=1 python E:/CodingXM/Tidebar/.collab/gui_run.py --owner pass2b -- python tools/verify-panels.py`
  - 也可一次锁内串跑多个脚本（减少锁开销，例如写一个小 Python 批次脚本放 `D:/18225/Temp/` 依次 subprocess 跑各 verify，外面只包一层 `gui_run.py`；**绝不嵌套 `gui_run.py`**）。
  - 严禁锁外启动 `tidebar.exe` 或锁外 `taskkill /IM tidebar.exe`。测试结束确保无残留 `tidebar.exe`。
- **配置/剪贴板双保险**：`win/comp_host.cpp` 的 `settings_dir()` 和 `win/win_enum.cpp` 用 `SHGetKnownFolderPath`/`SHGetFolderPathW`，**不读 `APPDATA` 环境变量**！所以任何会写配置/`home.json`/`stash*.json`/`recent.json` 的测试，除了给子进程设临时 `APPDATA`/`LOCALAPPDATA`，还必须**在测试前完整备份用户真实 `%APPDATA%\Tidebar` 与 `%LOCALAPPDATA%\Tidebar` 目录到 Temp，`finally` 原样恢复**（恢复后再删临时备份），同时备份并恢复用户剪贴板文本（不打印剪贴板内容到日志）。
- Python 统一 `PYTHONUTF8=1`，`subprocess` 捕获用 `encoding="utf-8", errors="replace"`。
- 安全红线不变：不隐藏真实任务栏（只 MOCK）、不执行任何电源动作/锁屏、不真实卸载、不改用户真实音量。

## 完成交付标准
1. `blood check`、`blood test`（当前基线 **1923/1923**，接线新增测试后应 ≥1923 且全绿）、`blood build -o dist/tidebar.exe`（PE 零 VC 导入）。
2. 实机验证（锁内）：`tools/verify-panels.py`（更新为 14 项后全过）、`tools/verify-startmenu.py`、`tools/verify-wave2-panels.py`、`tools/verify-prd-p1.py`、你新增的 Stash/系统详情/开始自定义 验证脚本（命名 `tools/verify-pass2b-*.py`，含真实截图到 `docs/verify/m2/p2b-*.png`）、官方 `m0_gate` **19/19 全过**（用 `gui_run.py -- python tools/run_quiet_gate.py` 跑，安静环境下应一次通过）。跑 `python tools/check-license.py` 和 `python tools/check-prd-coverage.py` 均 PASS。
3. `docs/PRD-STATUS.md`：如实更新本批涉及行的代码位置（把已接线行的「未建」改为真实文件列表！）、测试脚本（含新增的 `verify-pass2b-*.py` 和已有脚本）与截图证据路径；B-04 若三开关/固定重排/右键动作已实机验证可写清已覆盖子项，未全满足仍保持 `进行中` 不谎报 `已完成`；Stash `C-09` 按真实完成度标 `进行中` 并写清剩余项（例如 OLE 拖出未自动实机验证）。
4. 所有改动 commit 到你自己的分支（`git status` 最终干净；被 `.gitignore` 忽略的 m0/m1 已跟踪日志正常提交，新 m2 png 直接 add）。**不 push、不 merge main、不开 PR**。
5. 写到主工作树绝对路径的交接文件（后续 Pass 2C–2E 必读）：
   - `E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-PASS2B-RESULT.md`：完整最终 `c_sources`、`main()` provide 链（外→内完整列表）、`run_app` `needs` 末尾新增项、新增全局变量/helper 名（精确签名与所在位置锚点）、菜单 cmd 完整列表、「面板与工具」**14 项**精确顺序、新增 `panel_id`（14/15/17/18）打开与绘制分支位置、`set_menu_state` 是否改动、沙箱测试注意事项。
   - `E:/CodingXM/Tidebar/.collab/prd-wave/status/pass2b-integrator.md`：基线 hash、最终 commit hash、各项测试精确数字（`blood test`、`m0_gate`、各 verify）、截图路径列表、未完成项与风险（含 UWP 启动未实机测、OLE 拖出/桌面拖入实际状态）。
   - 若新建/修改了 `CONTRACT-*.md` 或 `MENU-IDS.md`，同步复制一份到主工作树 `.collab/prd-wave/` 对应位置。
