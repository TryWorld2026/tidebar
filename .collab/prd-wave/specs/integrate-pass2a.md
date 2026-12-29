你是 Tidebar PRD 冲刺的**集成 worker（Pass 2A，全新上下文）**。基线是协调者已把 Pass 1 合并并推送后的最新 `main`（已包含 Pass 1 接线的 6 项：音频混音 `panel_id=12`、剪贴板富会话 `draw2`、设置就地编辑 `draw_ex`、词义快捷/电源、托盘真实图标 `draw2`，以及 Home 持久化/日历/输入框/`.ics`/便签 MD 等全部模块源码文件）。你的任务：接线 **Home 持久化 + 快速添加输入框 + `Tidebar-local.ics` 写入 + 日历月视图面板 + 便签 `.md` 自动保存 + Home 卡片掩码（若 S6e 契约已就绪）**，跑通门禁、截图并更新 `PRD-STATUS.md`。协调者随后合并你的分支、复核门禁并 push GitHub。

## 工作纪律（与 Pass 1 相同的严格标准）
1. 先 `git log -1 --oneline` 记录基线 commit hash。你的工作树由协调者基于最新 `main` 创建（已含所有待接模块的 `.blood` 源文件）。
2. **共享文件所有权**：你是本工作树唯一改 `src/main.blood`、`package.blood`、`win/comp_host.cpp`、`src/bridge.blood`（需要时）、`tools/verify-panels.py`、`tools/verify-startmenu.py`、`docs/PRD-STATUS.md`、`docs/SMOOTH-PARITY.md` 的人。**不要改 `src/home_store.blood`、`src/ics_local.blood` 等已验证模块内部逻辑**（如需调用包装直接写在你拥有的 `main.blood` 里）。
3. **菜单 / 编号铁律**：先读 `E:/CodingXM/Tidebar/.collab/prd-wave/MENU-IDS.md`（主工作树绝对路径最新版）。当前 Pass 1 已让「面板与工具」子菜单为 **12 项**（末尾 310 音频混音器）；若你把 **日历月视图 cmd 311** 加进「面板与工具」就变成 **13 项**——必须同步把 `tools/verify-panels.py` 的 `ITEMS`/`PANELS` 和 `tools/verify-startmenu.py` 的 `PANEL_ITEMS` 同步为 13 项（日历尺寸从 `src/panel_calendar.blood` `W/H` 读取，写 `PANELS` 期望窗口尺寸按脚本公式；检查 `verify-wave2-panels.py` 若有列表断言也同步）。
   - **多契约 `main()` provide 陷阱**：每个契约可能给一整段替换后的 `main()` —— **严禁直接覆盖前一个契约加进去的 `provide` 层**！读取当前 `src/main.blood` 的 `main()`，把需要的 `tidebar.bridge_tin.Native`（S1b 文本输入）等新 extern service **逐个嵌套追加到现有 provide 链内**，保留 Pass 1 已有的 `bridge_na.Native` / `bridge_clip_paste.Native` / `bridge_power.Native` 等全部不动；`run_app` `needs` 同步合并包含。`package.blood` 的 `c_sources` **在现有基础上追加 `"win/text_input.cpp"`**，保留已有所有条目。
4. **GUI 安静与编码规则**：
   - 跑任何实机 `verify` / `m0_gate` 前：用 `PYTHONUTF8=1` 环境变量运行 Python（防止 GBK 管道崩溃），并在包装脚本里最小化标题 `"Orca"` 类 `"Chrome_WidgetWin_1"` 的主窗口（`finally` 恢复）。跑前 `taskkill /F /IM tidebar.exe` 清理。
   - 测试脚本 `subprocess` 捕获输出时写 `encoding="utf-8", errors="replace"`。
5. **菜单测试与首启弹窗保护**：Onboarding 不在本批接线；但接线任何新菜单项后跑 `verify-panels.py` 与 `verify-startmenu.py` 必须 100% 通过。Home 待办持久化测试要注意：**不要让真实用户的 `home.json`/`settings.json`/`Tidebar-local.ics` 被黑盒测试永久改脏**——黑盒测试先备份整个 `%APPDATA%\Tidebar`（或单独备份 `settings.json`/`home.json`/`Tidebar-local.ics`/`notes\`），在 `finally` 完整恢复，清理测试启动的 `tidebar.exe`。
6. 不 push、不 merge main，提交到你的分支，工作树最终干净。

## 必读契约文件（都在主工作树 `E:/CodingXM/Tidebar/.collab/prd-wave/` 下）
- `CONTRACT-S1-HOME-DATA.md`（Home Board `home.json` 加载/保存、Home 的 `events` 参数接本地事件源、`panel_calendar` 日历面板 `panel_id=13` cmd 311 接线、`blood` 代码片段与 S1 §7 GUI 验收清单）
- `CONTRACT-S1B-TEXT-INPUT.md`（**优先看它的合并补丁节**：`win/text_input.cpp` 加进 `package.blood`、`tidebar.bridge_tin.Native` 合并进 `main()` provide 与 `run_app` `needs`、Home `act==710` 弹输入框 → `parse_add`/`apply_add`/`save_board` 持久化 + 日历面板 `F2` 在选中日快速添加的 `prompt_and_add_home` 共用 helper；S1b 契约里给了与 S1 合并的完整补丁/11-anchor delta，**把它与当前 main 里 Pass 1 的 Home 点击代码（`panel_id == 8`）融合时保留 Pass 1 的 Home 点击逻辑**）
- `CONTRACT-ICS-LOCAL.md`（**PRD `C-07` 字面要求**：把日程类快速添加写入 `%APPDATA%\Tidebar\Tidebar-local.ics`，并把 Home 日程展示与日历月视图事件合并改用 `ics_local` 的 `expand_sources`/`build_local_with_new`——替换或叠加到 S1 `events.json` 方案上：可以同时写 `events.json` 与 `.ics` 兼容，但 `.ics` 文件必须真实生成且包含事件，Home/日历读取合并它，加 2s 缓存节流不每帧读盘！）
- `CONTRACT-NOTES-FILES.md`（S5f 便签 `.md` 自动保存到 `%LOCALAPPDATA%\Tidebar\notes\`：`bridge.Win.write_atomic` + `std.sys.Fs` 建目录/列目录/删孤儿 `.md` 文件（`std.sys.Fs` 函数名按契约与代码实际为准）；在 Home Board 变更持久化处一起同步 `.md` 镜像）
- 若 `CONTRACT-HOME-CARDS.md` 顶部已有「S6e 更新：`home_draw_cfg` 已交付」且当前工作树 `src/panel_home.blood` 已有 `pub fn home_draw_cfg`：把 Home 卡片开关菜单（cmd `326..333` + `325` 父菜单，按 `MENU-IDS.md` 登记位置放顶级或外观菜单不进「面板与工具」）与 `home_hit_cfg` 一并接上；若 `home_draw_cfg` 尚未在 `src/panel_home.blood` 里（S6e 还没合并进来），**跳过 Home 卡片开关接线**并在报告注明留 Pass 3。

## 执行顺序（每步跑 `blood check` 小步推进）
1. `package.blood` 加 `"win/text_input.cpp"`，`main()` provide 加 `tidebar.bridge_tin.Native`（合并嵌套进现有链，不覆盖 bridge_na 等）、`run_app` `needs` 同步 → `blood check`。
2. 接 Home Board 持久化（启动 load `home.json`，`home_click` 修改后 save）→ `blood check`。
3. 接 `text_input` 与 `prompt_and_add_home`（Home `act==710` 弹窗添加，日历面板添加调用）→ `blood check`。
4. 接 `ics_local`：日程添加写 `Tidebar-local.ics`、Home `events` 与日历 `occs` 从本地 `.ics` + 外部来源合并（带缓存节流）→ `blood check`。
5. 接便签 `.md` 镜像保存到 `%LOCALAPPDATA%\Tidebar\notes\`（在 Home 数据保存点触发 1.5s 节流同步，只清 `notes_files` 认定的孤儿格式文件）→ `blood check`。
6. 接日历月视图面板：`cmd == 311` 菜单（按第 3 条同步 `verify-panels`/`verify-startmenu`/`verify-wave2-panels` 为 13 项含日历！），`panel_id = 13` 的打开/绘制（G3 `pan_vis == 13` 用 `pf_vis.rect.x/y`）/鼠标点击/键盘（方向键/Enter 选日/`<` `>` 或 PageUp/PageDown 翻月/`F2` 添加/Esc 关闭）→ `blood check`。
7. Home 底部添加行提示更新：检查 `panel_home` 的 `add_placeholder`（中文默认串）——底部添加行现在点击能弹原生输入框了，已画提示就是「添加到今天：例如…」与点击弹窗语义一致，很好；无需改面板模块。

## 全量验证（先 `taskkill /F /IM tidebar.exe`；`blood build` 后跑）
1. `blood check` ok；`blood test --timeout 15` 全绿（记录数字）；`blood build -o dist/tidebar.exe` ok（检查 PE 零 VC 运行时）。
2. 写新黑盒验收脚本 `tools/verify-pass2a-home.py`（参考 `verify-wave2-panels.py`/`verify-prd-p1.py` 复用辅助；运行前备份并在 finally 恢复用户 `%APPDATA%\Tidebar` 中相关文件与 `notes\`，使用干净临时配置启动 `--reset`）：
   - **Todo 跨重启持久化黑盒（PRD `C-06` 验收硬指标）**：干净环境启动 → 预写合法 `home.json`（用 Python 按 `src/home_store.blood` `board_to_json` 真实 JSON 字段格式写 2 条含中文与英文的待办）或先通过 UI 验证加载 → 启动 Tidebar 打开 Home → 截图 `p2a-home-persist.png` → **完全关闭 `tidebar.exe` 并重启** → 再打开 Home 截图 `p2a-home-persist-restart.png` 并断言 `home.json` 加载状态仍含这 2 条待办（窗口尺寸/亮像素/区域像素内容一致/文件内容未被清空！）；
   - **`.ics` 本地文件生成与 Home 显示**：预先把一个已知测试日程写入 `%APPDATA%\Tidebar\Tidebar-local.ics`（用 `ics_local` 格式生成或简单手写一个合法 `VCALENDAR/VEVENT`（今天日期 `DTSTART;...` 与 `SUMMARY:午餐测试1230`）——按 `calendar.parse_ics` 支持的格式手写最稳）→ 启动 Tidebar 打开 Home 点「日程」tab → 截图 `p2a-home-schedule.png` 断言列表非空亮像素与空态不同；再断言若走快速添加路径能往 `.ics` 写入（测试通过点击 710 弹窗验证窗口能弹出后 Esc 取消安全关闭 —— 若用 `TIDEBAR_TIN_AUTO` 环境变量模式自动填充输入文本再点 710，验证 `.ics` 文件自动新增了对应 `VEVENT` 和磁盘文件非空！`TIDEBAR_TIN_AUTO` 正是 S1b 设计给自动测试的钩子，利用它在无人工干预下跑通输入→解析→写 `.ics`→Home 显示的完整闭环！写脚本时给启动 `tidebar.exe` 的 env 注入 `TIDEBAR_TIN_AUTO=测试待办<随机数>` 跑快速添加，测完恢复 env 和配置！）；
   - **日历月视图面板**：菜单打开日历（13 项之一），断言窗口尺寸与 `panel_calendar.W/H` 匹配、亮像素非空、截图 `p2a-calendar.png`、翻月按钮点击后画面变化（像素差 > 阈值）且窗口尺寸不变、Esc 关闭恢复 bar；
   - **便签 `.md` 文件镜像**：预写 `home.json` 含 2 条便签启动 → 触发同步后检查 `%LOCALAPPDATA%\Tidebar\notes\`（注意测试也隔离重定向 `LOCALAPPDATA` 到临时目录或者备份 `notes\` 目录——**最稳妥：给测试子进程 env 同时重定向 `APPDATA` 和 `LOCALAPPDATA` 到临时目录**！这样 `.ics`、`home.json`、`notes\` 全部落在临时沙箱，**完全不碰用户真实配置目录，测试结束直接删临时目录，连备份恢复都免了**！——检查 `settings.blood`/`home_store` 读路径是不是读 `APPDATA`/`LOCALAPPDATA` 环境变量（S1 `home_store` 与 `settings.blood` 是读环境变量 `%APPDATA%`/`%LOCALAPPDATA%` 吗？先读 `src/settings.blood` `data_dir` 实现确认它读 `APPDATA` 还是别的 API！若 `settings.blood` 读环境变量则 env 重定向生效，若写死路径则备份恢复。写脚本前用 Python 打印确认路径逻辑！））目录里生成了两个非空 `<stem>_<id>.md` 文件且内容含便签原文。
3. 全量回归（Orca 最小化 + `PYTHONUTF8=1` 安静跑，记录真实数字）：
   - `tools/verify-panels.py`（更新为 13 项后应 46+ 全过）
   - `tools/verify-wave2-panels.py`
   - `tools/verify-prd-p1.py`（Pass 1 的 29 项不回归！）
   - `tools/verify-panel-motion.py`
   - `tools/verify-startmenu.py`
   - `tools/verify-taskbar.py`
   - `tools/verify-switcher.py`
   - 你的新 `tools/verify-pass2a-home.py`
   - `python tools/tests/m0_gate.py`（官方完整跑一次，期望 **19/19**；若单项 CPU 抖动导致 18/19 且仅 idle_cpu 波动，单独安静重跑该项确认通过并如实记录，再跑一次 m0 最多共 2 次，报告真实数字）
   - `python tools/check-license.py`、`python tools/check-prd-coverage.py`
4. 文档更新：
   - `docs/PRD-STATUS.md`：C-06 备注更新（待办持久化跨重启实测、面板内输入新建已接线、日历月视图已接、`.ics` 写入已接、便签 `.md` 镜像已接，剩余项如实保留）；C-07 备注更新（本地 `Tidebar-local.ics` 写入已接 + Home/日历展示合并已接；状态仍 `进行中` 除非整行 PRD 验收全满足，**不新标已完成**）；`A-10` 不标完成。改完跑 `check-prd-coverage.py` PASS。
   - `docs/SMOOTH-PARITY.md` 末尾追加「PRD Pass 2A 集成记录」小节（模块、门禁数字、截图 `docs/verify/m2/p2a-*.png`、已知边界）。
   - 在主工作树写 `E:/CodingXM/Tidebar/.collab/prd-wave/status/pass2a-integrator.md` 与 `CONTRACT-PASS2A-RESULT.md`（列出你接线的变量名/helper 名（如 `home_board` 保存 helper 名、`ics_local` 缓存变量、`panel_id==13` 分支位置），方便 Pass 2B/2C 继续接线不覆盖！）。把 `CONTRACT-PASS1-RESULT.md` 也读一遍确保没覆盖 Pass 1 接线点。
5. 提交到你分支（代码 + 脚本 + `docs/verify/m2/p2a-*.png` + 文档；还原无关的 `design/` 与 `m1` 二进制截图抖动（`git checkout -- design`），`m0` 官方门禁更新保留；工作树 `git status` 干净），worker_done 简明回报（commit hash、各门禁数字、截图清单、已知边界）。
