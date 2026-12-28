你是 Tidebar PRD 冲刺的**集成 integrator**（Claude Code / omp，独立子工作树，由协调者基于最新 `main` 创建，分支起点包含本批已合并的模块文件与契约）。
你的职责：把本批已合并进你基线的模块按各自 `CONTRACT-*.md` 接进 `main.blood` / `package.blood` / `win/comp_host.cpp`，跑通全量构建、单测与实机黑盒门禁（**在最小化 Orca 主窗口的安静环境下**），更新 `PRD-STATUS.md` / `SMOOTH-PARITY.md` 的真实进度，提交后回报。协调者负责合并你的分支到 main 并推送 GitHub。

## 工作纪律
1. 先 `git log -1 --oneline` 记录基线 commit hash 写进报告；确认你拥有的源码、模块、契约都在（缺哪个模块立即在报告列出并跳过该模块，**不要为了跳过而乱改未就绪模块的代码**）。
2. **单写者**：你是本工作树唯一改 `src/main.blood`、`win/comp_host.cpp`、`package.blood`、`src/bridge.blood`（需要时）、`win/native.h`、`tools/verify-panels.py`、`tools/verify-*.py`（必要同步时）、`docs/PRD-STATUS.md`、`docs/SMOOTH-PARITY.md`、`docs/verify/**` 的人。不要碰其他未完成的模块源码逻辑（能改 `needs` 调用点就不改模块内部）。
3. **GUI 安静窗口**：跑任何实机 `verify-*.py` 或 `m0_gate.py` 前，写一个临时包装脚本（放 `D:/18225/Temp/quiet-run.py` 不入库）：
   - 找到标题 `"Orca"` 且类名 `"Chrome_WidgetWin_1"` 的顶层窗口，`ShowWindow(h, 6)`（SW_MINIMIZE），同时最小化 `"设置"` / `"Windows 安全中心"` 的 `ApplicationFrameWindow`；
   - 每次跑 Tidebar 测试前先 `taskkill /F /IM tidebar.exe`；
   - 全部测试结束后在 `finally` 中 `ShowWindow(h, 9)` 恢复 Orca。
4. **诚实门禁**：门禁失败先定位根因并修（是接线 bug 就修；是环境干扰就证明后重跑）；不要为了通过删测试断言（可以按新面板数量/尺寸**合理更新期望值**，但必须补充等量的真实行为断言）。`PRD-STATUS.md` 里只有满足「代码文件存在 + 测试脚本存在且最近 M0 gate exit=0 + 截图/产物非空」的 `已完成` 才能标完成，否则标 `进行中`（或 `受限交付`/`Spike 待定` 按事实）。修改后必须跑 `python tools/check-prd-coverage.py` 通过（50 个 ID 恰好一行、无悬空 `X-nn` 引用）。
5. **中文文案编码**：Windows 控制台 python 打印重定向用 `PYTHONIOENCODING=utf-8` 或写文件用 utf-8，避免 GBK 编码异常中断你的 runner。
6. 截图与测试重写噪音：运行 `verify-*` 会重写 `docs/verify/m1/*.png`、`docs/verify/m0/*.png`、`design/*.png` —— `m0_gate` 正常产物与 `m2` 新截图保留提交；明显与本次改动无关的 `design/` 临时背景图若只是字节抖动可 `git checkout --`（也可保留真实更新，`m0_gate` 更新 `gate-runs.json` 必须保留）。最终 `git status` 干净。
7. 不 push、不 merge main。提交到你自己的分支（多个清晰 commit 或一个集成 commit 均可）。

## 本批具体任务（由 lead 启动时补充/替换）
见下方「本批追加指令」。


# 本批任务：Integration Pass 1 —— 接线音频混音 + 剪贴板富会话 + 设置就地编辑 + 词义快捷/电源 + 托盘真实图标

你的基线已经是 lead 合并好以下模块与 Hub 改动的最新 `main`：
- Hub 的 `main.blood` / `comp_host.cpp` 改动（X-07 选中框弹簧滑动、Esc 焦点归还、A-03/X-11 生存 CLI 安全接线与「安全与任务栏」菜单 cmd 300/301/302）
- S5 音频模块：`win/net_audio.cpp`（已在仓库但未加进 package.blood）、`src/net_audio_bridge.blood`（`tidebar.bridge_na.Native`）、`src/panel_audio.blood`（440×500，panel_id 12）
- S2 剪贴板会话：`win/clip_paste.cpp`、`src/clip_paste_bridge.blood`（`tidebar.bridge_clip_paste.Native`）、`src/clip_session.blood`、`src/panel_clipboard.blood`（含 `draw2`）
- S3 词义快捷与电源：`src/shortcuts.blood` + `win/power.cpp` + `src/power_bridge.blood`（`tidebar.bridge_power.Native`，已在仓库）
- S7 设置就地编辑：`src/settings_map.blood` + `src/panel_settings.blood`（含 `SetState`/`draw_ex`/`hit_ex`/`click_ex`）
- B5 托盘真实图标：`win/tray_host.cpp`/`win/content.cpp` 已含 `tb_tray_icon`/`invoke_right`、`src/panel_tray.blood` 含 `draw2`

## 必读契约文件（用绝对路径读主工作树 `E:/CodingXM/Tidebar/.collab/prd-wave/` 下最新版本——那里的契约是最全的，包含各 worker 写在主工作树共享目录的最终版）
1. `CONTRACT-S5-AUDIO.md`（音频混音器接线；若 `CONTRACT-S5B-EXT-AUDIO.md` 也已出现且 `src/quick_ext.blood` 已在仓库，**本批先只接 S5 基础版，S5B 留到下一批**，避免同时变两层）。
2. `CONTRACT-S2-CLIP.md`（S2 的 `win/clip_paste.cpp` 加入 package.blood、`bridge_clip_paste.Native` provide、watcher 换 `poll_and_capture` 支持图片/文件、`panel_id == 3` 键盘分支支持 Ctrl+Enter 仅复制/Ctrl+P pin/Ctrl+Tab 过滤、Enter 粘贴回 `PasteSession` 驱动、`draw` 切 `draw2`）。
3. `CONTRACT-S3-SHORTCUTS.md` **先读顶部 S3b 更新节**（`win/power.cpp` 已在仓库；`package.blood` 加 `win/power.cpp`、`bridge_power.Native` provide/needs；其余 §3–§6 词义快捷与电源菜单 cmd 350–354、卸载枚举 `app_from_registry` 对接按契约写）。
4. `CONTRACT-S7-SETTINGS.md`（§3 的 main.blood 补丁：构造 `SetState`、绘制分支 `draw_ex`、点击分支 `hit_ex` 改 live 变量后 `persist` 与副作用）。注意 S7b worker 可能正在给 `settings.blood` 加 `lang` 字段但尚未合并——你以当前工作树的 `src/settings.blood` 为准，不要引入未合入的 `lang` 字段代码。
5. `CONTRACT-B5-TRAY.md` §4.3（把托盘绘制从 `panel_tray.draw` 切到 `draw2` 显示真实图标，必要时给调用函数 `needs` 加 `bridge_tray.Native`；可选右键 `ev.kind == 7` 调 `invoke_right`——注意 `ev.kind == 7` 在当前 main 是右键菜单分支，先确认点击右键菜单的现有逻辑不误伤托盘弹层，按契约给的位置加）。

## 防冲突合并铁律（极重要，做错了必编译不过）
1. **多个契约各自给了整段 `main()` `provide` 函数文本**：**严禁直接用一个契约的 `main()` 文本覆盖另一个！** 正确做法：读取你工作树当前的 `src/main.blood` 顶部 `main()`，把你需要的每一个新 extern service **逐个嵌套加进现有 `provide` 链**（本批至少需要加入：`tidebar.bridge_na.Native`、`tidebar.bridge_clip_paste.Native`、`tidebar.bridge_power.Native`；其它已在 `main()` 里的 `bridge_tray`/`bridge_notify` 等全部保留）。`run_app` 的 `needs { ... }` 列表也同步**合并**包含这些 service（以及各模块 `draw` 所需的 `bridge_launcher.Native` 等）。嵌套大括号仔细配对，每合并一个就跑一次 `blood check`！
2. `package.blood` 的 `c_sources` 数组：**在现有所有条目末尾追加** `"win/net_audio.cpp"`、`"win/clip_paste.cpp"`、`"win/power.cpp"`（不要覆盖已有 `win/tray_host.cpp`、`win/notify_host.cpp` 等条目；保留数组最后一个元素后的逗号格式正确——Blood `package.blood` 允许尾随逗号，看现有写法对齐）。`libs` 不要删任何现有库。
3. 面板绘制分支：读你工作树当前 `main.blood`（含 Hub 的 X-07 改动，但面板框架仍是 G3 结构：`if pf_vis.active` 下按 `pan_vis` 分发、坐标用 `pf_vis.rect.x/y`）。加音频 `pan_vis == 12` 分支调 `panel_audio.draw(...)`；其他改 `draw`→`draw_ex`/`draw2` 在对应 `pan_vis == N` 分支内替换。输入命中仍按 `panel_id` 与 `pf_ev` 原逻辑。
4. **电源动作安全铁律**：电源菜单项（cmd 350–354 等）必须经过 S3 的 `ConfirmState` 或明确确认框（不允许单击直接关机！）。自动化验证时**绝不点击确认执行关机的「是」**——可以验证菜单存在、确认框弹出并**点「否/取消」**（或在环境变量 `TIDEBAR_POWER_MOCK=1` 下测试逻辑）。绝不锁屏、绝不睡眠、绝不关机、绝不重启用户电脑！
5. 新面板入口与菜单测试同步（注意：仓库里虽然也已经合入了 `src/panel_sys.blood`（B5b），但**本批不要接 `panel_sys` / cmd 314**，留给下一批！本批只接下面列出的 6 项） `win/comp_host.cpp` 的「面板与工具」子菜单（放在末尾或合适位置）后，必须同步更新 `tools/verify-panels.py` 的 `ITEMS` 与 `PANELS`（尺寸从 `src/panel_audio.blood` 的 `W/H` 读真实常量填进去，窗口高按脚本公式）、`tools/verify-startmenu.py` 的 `PANEL_ITEMS`（数量与顺序匹配！）。若电源子菜单或卸载等加在顶级菜单，跑 `verify-x02.py` / `verify-taskbar.py` 确认菜单索引没被挤乱（它们若按菜单标签查找就不受影响；按固定 index 找顶级菜单的脚本若失败，读脚本把硬编码 index 改为按标签查找或更新 index）。
6. 剪贴板 `draw2` / `click` 返回值约定与 S2 契约完全一致（不要沿用旧 `sm_close = true` 一刀切关掉 pin 面板）：严格按 `CONTRACT-S2-CLIP.md` 写的 `panel_id == 3` 键盘与鼠标分支替换代码执行。

## 执行顺序（小步快跑，每步编译通过再走下一步）
1. 改 `package.blood` 加 3 个 TU → 写合并后的 `main()` `provide` 与 `run_app` `needs`（先不加业务调用）→ `blood check` ok。
2. 接 S5 音频（状态缓存、cmd 310 打开/绘制/点击/节流刷新、菜单与 verify 脚本尺寸同步）→ `blood check`。
3. 接 S2 剪贴板（watcher + 键盘 + PasteSession 主循环推进 + `draw2`）→ `blood check`。
4. 接 S7 设置就地编辑 → `blood check`。
5. 接 S3 词义快捷（搜索结果拼接与 `sm_activate` 分支）与电源（菜单 + ConfirmState + `power_bridge`）→ `blood check`。
6. 接 B5 托盘 `draw2`（真实图标显示）→ `blood check`。
7. 全量编译测试构建（先杀旧 exe）：`blood test --timeout 15`（应全绿，记下数字）、`blood build -o dist/tidebar.exe`（build 成功后检查 PE 无 VCRUNTIME/MSVCP 或 m0_gate 会查）。
8. 写 `tools/verify-prd-p1.py`（新文件，参考 `tools/verify-wave2-panels.py` 复用辅助）：真实黑盒验证本批接线：
   - 音频混音面板（菜单打开、尺寸匹配、关闭恢复 bar）；
   - 设置就地编辑：打开设置 → 点击某个控件（按契约常量/几何点击外观切换项或强度分段）→ 读 `settings.json` 断言对应键改变并落盘（测试结束恢复原 settings 备份）；
   - 开始菜单输入词义快捷（模拟键盘输入 `timer 5` 或 `focus 25` 查询 → 截图断言出现特殊结果行或列表非空且选中首行，不触发计时器也无所谓可 Enter 启动计时器后检查计时器面板状态？安全起见只验证搜索列表渲染与特殊行存在，然后 Esc 关闭不启动真实计时，或者启动后再关闭计时器恢复；不要触发电源项！）；
   - 剪贴板 `Ctrl+P` pin（通过菜单打开剪贴板 → 模拟 Ctrl+P（`keybd_event` VK_CONTROL+`P`）或点 pin 按钮 → 断言面板**保持打开不关闭**且内容更新）与 `Ctrl+Enter`（复制后不关闭）；
   - 托盘面板真实图标绘制（打开托盘面板截图，断言非字母块模式或亮度像素正常，关闭）。
   截图存 `docs/verify/m2/p1-*.png`。
9. 全量门禁（用最小化 Orca 的临时包装脚本在安静环境跑，前后 `finally` 恢复 Orca；记录每项通过数与耗时）：
   - `python tools/verify-panels.py`
   - `python tools/verify-wave2-panels.py`（若 `verify-wave2-panels` 里有依赖「面板与工具」条目数量的断言，合理同步更新）
   - `python tools/verify-panel-motion.py`
   - `python tools/verify-startmenu.py`
   - `python tools/verify-taskbar.py`
   - `python tools/verify-switcher.py`
   - 你的新 `python tools/verify-prd-p1.py` 与 Hub 留下的 `python tools/verify-x07-parity.py`（若存在则跑）
   - `python tools/tests/m0_gate.py`（19/19 期望；失败先查原因，环境抖动重跑一次，记录真实结果）
   - `python tools/check-license.py`、`python tools/check-prd-coverage.py`
10. 文档更新：
   - `docs/PRD-STATUS.md` 对应行备注更新真实接线事实与验证数字（S5 对应 D-02 补充混音面板已接线、X-08 仍部分；C-08 图片/文件摄入与快捷键状态按接线实际写；F-05 就地编辑已接线写真实修改项数；B-02 词义快捷已接入写清；D-03/X-09 托盘真实图标已接入）。不要新标 `已完成`（除原本 2 项外），保持 50 行与 `check-prd-coverage` PASS。
   - `docs/SMOOTH-PARITY.md` 末尾追加「PRD Pass 1 集成记录」小节（列出接线模块、契约来源 commit、门禁数字与已知遗留）。
   - 写共享文件 `E:/CodingXM/Tidebar/.collab/prd-wave/status/pass1-integrator.md` 和 `E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-PASS1-RESULT.md`（集成结果摘要，供下一批 integrator 参考不要覆盖这些代码点）。
11. 提交到你自己分支：commit 源码与必要更新的脚本 + `docs/verify/m2/` 新截图 + `docs/PRD-STATUS.md` + `docs/SMOOTH-PARITY.md` + m0_gate 更新的 `gate-runs.json` 与 m0 截图（测试重写但内容无实质变化的 m1/design 图若不想产生大量二进制 diff 可 `git checkout -- docs/verify/m1 design` 还原；但 `m0/` 和 `gate-runs.json` 保留）。确认工作树干净（无未跟踪杂物文件）。worker_done 简明回报（commit hash、各门禁数字、接线模块、已知遗留）。


**范围锁定补充**：本批严格只接以下 6 项：①S5 `panel_audio`（cmd 310，「面板与工具」仅此新增一项，子菜单从 11 变 12，`verify-panels`/`verify-startmenu` 同步为 12 项含音频混音，尺寸从 `panel_audio.W/H` 取）；②S2 剪贴板；③S7 设置；④S3 shortcuts/power（菜单在顶级电源子菜单 350–354，不进「面板与工具」）；⑤B5 托盘 `draw2`；⑥B5 右键可选（安全可加则加）。`panel_sys`（314）、`panel_calendar`（311）、`panel_stash`（312）、`panel_pill`（313）、`start_draw2`、UWP、onboarding 等**一律留给后续批次，本批不接也不改它们的菜单入口**，避免菜单数量测试混乱。
