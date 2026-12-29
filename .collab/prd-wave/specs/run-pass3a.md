# Pass 3A 集成执行令（协调者下发，全新上下文集成 worker）

你是 Pass 3A 集成 worker，负责 Track 3 审计后规划的核心补接批次。在协调者基于最新 `main` 创建的独立子工作树中工作（基线已含 Pass 1、2A、2B、2C、2D、2E 全部接线成果与全部补缺模块源码）。你是本批唯一修改 `main.blood` 的人。

## 第一步：完整阅读
1. `E:/CodingXM/Tidebar/.collab/prd-wave/specs/integrate-pass3.md`（**你的主任务书**：§1 真实签名速查、Step 1–Step 7 接线步骤、§2 `c_sources` 追加清单、§4 provide/comp_host 清单、§5 实机验收与沙箱）。**注意**：该任务书撰写时 §7 列的 M-01/M-02/M-03 等补缺模块「未建」早已过时——它们现已全部在 `src/` 仓库里，但**归 Pass 3B 接线，不在你本批范围**（你只需专注 §1–§6 的 7 大块，外加下方明确补充）。不要为了接线 Pass 3B 的模块而分散精力导致本批失控。
2. `integrator-template.md` 与全部前批结果契约（在主工作树 `E:/CodingXM/Tidebar/.collab/prd-wave/` 下：`CONTRACT-PASS1-RESULT.md`、`CONTRACT-PASS2A/B/C/D/E-RESULT.md`，存在的都读，重点看最后一批 `CONTRACT-PASS2E-RESULT.md` 的完整 `c_sources`/`libs`/provide 链/变量与 helper 名，**严禁覆盖前批任何接线**）。
3. `E:/CodingXM/Tidebar/.collab/prd-wave/MENU-IDS.md` 与 `DECISIONS-APPLIED.md`。
4. 契约：`CONTRACT-MONITORS.md`、`CONTRACT-ONBOARDING.md`、`CONTRACT-S6B-SHOT-BURN.md`、`CONTRACT-SHOT-HISTORY.md`、`CONTRACT-X04-VOLKEY.md`、`CONTRACT-B6C-FOCUS.md`、`CONTRACT-AI-ACCOUNTS.md`，以及 **W4/W6 新交付契约** `CONTRACT-M05-SHOT-SUITE.md` 和 `CONTRACT-M06-DRAG-SHOT.md`。

## 对 `integrate-pass3.md` 的关键修正与增强（重要）
1. **`package.blood` 与 libs**：按 §2 清单只**追加**（预计含 `"win/monitors.cpp"`、`"win/shot_burn.cpp"`、`"win/volkey_hook.cpp"`，以及你若接截图增强则追加 `"win/shot_burn_ext.cpp"`、`"win/clip_image.cpp"`、`"win/drag_out.cpp"` 等——**每个 `.cpp` 加之前先读文件头与导出符号确认可独立编译且不与已有 TU 重复符号**；`win/drag_out.cpp` 已在 main 经 W6 改为 STA worker 修复版并新增 `tb_drag_out_selftest` 导出，不要回退它）。`libs` 只在契约核实需要时追加纯系统库（如 `winhttp` 已在），确保 `m0_gate` 的 PE 零 VC 导入检查 PASS。
2. **多显示器（Step 1）**：`--screen=N`、菜单 **cmd 321**「移到下一显示器」（`MENU-IDS.md` 已登记）与 `monitor_policy` 每屏覆盖；**默认单主屏几何、位置、像素与 `m0_gate` 基线 100% 不变**；测试只切 `--screen` 参数/配置模型与当前主屏上的偏移往返后恢复主屏（**绝不在测试期间改变系统显示器拓扑/分辨率/排列**；本机若只有 1 个物理显示器，多屏模型与策略用 fixture 单测覆盖并在 PRD-STATUS 如实注明「单物理屏环境，多屏实机未测」）。
3. **首启向导（Step 2，`panel_onboarding` `panel_id=16`、cmd 315 顶级菜单）**：
   - **绝不能污染 `m0_gate` 或其它自动测试启动**：自动弹出逻辑必须严格限制为「真实首次运行、配置目录中尚无任何用户配置文件、且非 `--reset`、且环境变量 `TIDEBAR_NO_ONBOARD` 未设为 1、且非 `m0_gate` 默认 `--preset`/`--no-anim` 参数启动」。更稳妥的默认：新建配置的第一次启动写入 `onboarded=false` 但**仅在用户从菜单 cmd 315 手动打开或显式首启条件下弹出**，或者把自动弹条件做到只对全新真实用户配置触发——无论采用哪种，**必须在脚本里实测删除沙箱配置后以 `m0_gate` 使用的启动参数启动时首启向导绝不自动弹出遮挡 bar**（这是硬性验收点！`m0_gate` 19/19 必须过）。
   - 向导内模式选择绝不自动隐藏任务栏（只写配置模式或切共存模式，隐藏任务栏仍需单独确认且测试不执行）。
4. **E-04 截图涂鸦/烧录/历史/飞入胶囊闭环（Step 3，用 W4/W6 安全增强版）**：
   - 标注模型用现有 `shot_annotate` 和/或已交付的 `shot_annotate_ext`（支持画笔/直线/矩形/箭头/马赛克/文字与 undo/redo `Ctrl+Z`/`Ctrl+Y`），先读 `src/shot_annotate_ext.blood` 与 `CONTRACT-M05-SHOT-SUITE.md` 的真实函数签名。
   - **烧录安全（铁律）**：绝不覆盖用户原始截图 PNG！保存/应用标注时生成**唯一新文件名**（如 `shot_YYYYMMDD_HHMMSS_mmm_<rand>.png` 放截图输出目录）并调用 `tb_shot_burnx_png`（支持马赛克/文字，`shot_burn_ext.cpp`）或 `tb_shot_burn_copy_png`（`shot_burn.cpp` 已含）烧录到全新目标——两者都会拒绝同路径（`-7`）和已存在目标（`-8`）；调用后断言 `rc >= 0` 且原图字节数/哈希完全不变！
   - **剪贴板写图**：`win/clip_image.cpp` 提供 `tb_clip_img_png_to_dib`（纯内存）与 `tb_clip_img_write_dib`（写系统剪贴板）。宿主「复制图片到剪贴板」动作在用户点击时调 write 包装（或直接对现有 PNG 读文件字节转换写入）；**自动测试只允许调用纯内存 `tb_clip_img_png_to_dib` 验证 DIB 长度与头部字段**，若要在脚本里测端到端剪贴板图片，必须**先备份用户剪贴板内容（文本格式备份或 `OleGetClipboard` 延迟渲染句柄复制——复杂度高时只备份文本并在 `finally` 恢复文本，报告注明测试只恢复了文本格式）**——更简单安全：端到端自动测试只断言「复制按钮点击处理函数被调用且目标路径 PNG 存在」，纯内存转换由 `tb_clip_img_png_to_dib` 探针断言，**不在自动测试里清空用户剪贴板**。
   - 历史：`shot_history` 接入持久化索引文件（`hist_new(50)` 对齐 PRD 默认 50 条），删除历史默认只移除索引不删用户磁盘原图（`panel_shot_history.blood` 已内建此安全语义）；历史面板 `panel_shot_history` 用逻辑 **`panel_id=20`、菜单 cmd `509`**（`MENU-IDS.md` 已登记，顶级菜单不进「面板与工具」，保持「面板与工具」**14 项**不变！）。
   - 飞入胶囊：若 Pass 2C 已接 Pill（读 `CONTRACT-PASS2C-RESULT.md`），截图完成后把截图结果推为胶囊事件（缩略图/「截图已复制 · 点击标注」事件并带液态弹性出现与默认 6s 停留参数），测试用截图像素或状态断言截图后胶囊出现并在超时/点击后收起。
5. **X-04 音量键接管（Step 4，cmd `320`）**：默认 **OFF**、实验性 opt-in，菜单勾选文案诚实写「实验：音量键胶囊接管（系统 OSD 可能并存）」（不得宣称无 OSD）。测试只验证开关切换后 hook 安装/卸载句柄正确释放、紧急热键不受影响、进程退出后 hook 一定卸载，**不模拟按真实媒体音量键、不改用户真实主音量与静音状态**（用 `volkey_ctrl` 纯模型单测模拟音量增量事件推胶囊音量条）。PRD-STATUS X-04 状态如实标 `进行中` 或 `受限交付` 并写清 M3 OSD 限制。
6. **`focus_link`（Step 5）与 `ai_accounts`（Step 6）**：`focus_link` 接 DND 恢复/提醒时钟校正（测试设 `TIDEBAR_SILENT_BEEP=1`、`auto_dnd=false`，绝不打开 Windows 专注设置页面、不响铃）；`ai_accounts` 按 `CONTRACT-AI-ACCOUNTS.md` 路径 A 接多账户配置合并与 5 分钟节流 collect/remind（测试用临时 fixture 文件目录，不读用户真实 `~/.claude` 等隐私账号目录——如代码默认路径指向用户目录，测试时显式传入沙箱路径参数！）。
7. **兜底项（Step 7）与 `--uninstall` 分派（新增明确任务）**：
   - `kbd_nav` 若 Pass 2E 结果契约显示未接或仅模型，则本批补上焦点环与键盘导航（默认鼠标模式像素零变化）；`preview_fluid` 若未接且配置默认像素零变化可接；`drag_out` 宿主鼠标拖出逻辑若 2B 未接可补接（调用已修好 STA worker 的 `drag_out.cpp`），但自动测试**绝不进入真实 `DoDragDrop` 模态循环**，只跑 `tb_drag_out_selftest` 与 `drag_model` 阈值单测。
   - **修复 `--uninstall` 落入正常 GUI 启动的真实 bug**（Track 3 实测发现 `parse_args` 产出 `action_code="uninstall"` 但 `main.blood` 未处理）：在 `main.blood` 参数分派早期处理 `uninstall`：只弹出说明对话框/跳系统应用卸载设置 `ms-settings:appsfeatures`（或在沙箱 dry-run 下仅输出计划文本）并干净退出，**绝不执行任何卸载字符串或删除任何文件**。支持 `--uninstall --dry-run` 返回码 0 并输出「uninstall plan only」标记供自动测试断言（脚本验证普通启动未受影响）。

## GUI 互斥锁、沙箱与门禁
- 所有 `tidebar.exe` / `verify-*.py` / `m0_gate` 必须在 `E:/CodingXM/Tidebar/.collab/gui_run.py` 锁内（已含全量后台窗口隔离，不嵌套）：
  - 官方 M0：`PYTHONUTF8=1 python E:/CodingXM/Tidebar/.collab/gui_run.py --owner pass3a -- python tools/run_quiet_gate.py`
  - 单脚本：`PYTHONUTF8=1 python E:/CodingXM/Tidebar/.collab/gui_run.py --owner pass3a -- python tools/verify-panels.py`
- 配置双保险：临时 `APPDATA`/`LOCALAPPDATA` + **真实 `%APPDATA%\Tidebar` 与 `%LOCALAPPDATA%\Tidebar` 测试前完整备份、`finally` 恢复**（`SHGetKnownFolderPath` 不读 env！首启测试尤其要保护真实 `settings.json`！）；剪贴板不动或文本备份恢复；`PYTHONUTF8=1`；菜单「面板与工具」保持 **14 项**。

## 完成交付
1. 门禁：`blood check`、`blood test`（基线只增不减全绿）、`blood build`（PE 零 VC 导入）、官方 `m0_gate` **19/19**（锁内）、新增 `tools/verify-pass3a-*.py`（覆盖多屏策略模型/主屏往返恢复、首启手动打开与不自动弹污染、截图涂鸦马赛克/文字撤销与**新文件烧录且原图 sha 不变**、历史索引 50 条持久化模型、X-04 默认关 hook 装卸无残留、`focus_link` 模型、`ai_accounts` fixture 合并、`--uninstall --dry-run` 安全分派）、旧 `verify-panels.py`/`verify-startmenu.py`/`verify-taskbar.py` 等回归全过、`check-license.py` 与 `check-prd-coverage.py` PASS。截图存 `docs/verify/m2/p3a-*.png`。
2. 更新 `docs/PRD-STATUS.md`（A-09、A-11、A-10、E-04、X-04、X-05、C-03、F-01、A-03、X-11、A-07、A-01 等本批真实涉及行，如实状态，绝不把「待硬件/用户决策」硬标已完成）与 `docs/SMOOTH-PARITY.md`。
3. Commit 到你自己分支，`git status` 干净；不 push、不 merge main、不开 PR。
4. 写主工作树绝对路径 `E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-PASS3A-RESULT.md`（完整 `c_sources`/`libs`/provide 链/变量与 helper 签名和锚点/菜单 cmd/Pill 接口供 Pass 3B 接 Agents 事件、统一联网门禁 helper、截图输出目录函数）和 `status/pass3a-integrator.md`（精确门禁数字、commit、截图清单、未完成项与剩余需用户拍板点）。
