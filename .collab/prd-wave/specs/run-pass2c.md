# Pass 2C 集成执行令（协调者下发，全新上下文集成 worker）

你是 Pass 2C 集成 worker，在协调者基于最新 `main` 创建的独立子工作树中工作。你是本批唯一修改 `main.blood` 的人（协调者负责合并与推送 GitHub）。

## 第一步：完整阅读
1. `E:/CodingXM/Tidebar/.collab/prd-wave/specs/integrate-pass2c.md`（**主任务书，按其四大块完整执行**）与 `integrator-template.md`（通用纪律）。
2. 前批交接契约（读主工作树绝对路径最新版，**先核对哪些存在**）：`CONTRACT-PASS1-RESULT.md`、`CONTRACT-PASS2A-RESULT.md`、`CONTRACT-PASS2B-RESULT.md`。**严禁覆盖前批任何变量、helper、菜单项和分支**；`main()` `provide` 链、`run_app`/`switcher_run` `needs`、`package.blood` `c_sources` 一律**只累加嵌套/追加，绝不整段覆盖**（前批已有的 `bridge_na`、`bridge_clip_paste`、`bridge_power`、`bridge_tin` 以及 2B 加的 `bridge_uwp`/`bridge_uninst`/`bridge_procs` 等一个都不能丢！）。
3. `E:/CodingXM/Tidebar/.collab/prd-wave/MENU-IDS.md` 与 `E:/CodingXM/Tidebar/.collab/prd-wave/DECISIONS-APPLIED.md`。
4. 源码模块 API 先读源码真实签名再调用（`src/pill.blood`、`src/panel_pill.blood`、`src/verify_code.blood`、`src/hotkey_table.blood`、`src/panel_audio.blood`、`src/quick_ext.blood`、`src/panel_i18n.blood` 及各 `*_draw_lang` 函数），不要凭契约记忆猜函数名或 `needs`。

## 菜单与基线硬约束（违反会导致 m0_gate 挂）
- 「面板与工具」子菜单保持 **Pass 2B 后的 14 项** 不动！本批菜单项（cmd **313** Pill 开关、**319** 到时提示音开关，以及其它 G-01/i18n/音频/Quick 开关入口）**全部放顶级菜单、外观子菜单或现有面板内部控件，不进「面板与工具」**。
- **默认语言下菜单标签文本必须与当前完全一致**：`verify-motion.py` 明确断言顶级菜单与「动效手感」「速度」子菜单的中文标签（如 `'预设'`、`'动效手感'`、`'速度'`、`'弹跳 Springy'`、`'平静 Calm'` 等），`verify-x02`/`verify-panels` 也依赖现有菜单标签查找。因此 G-03 i18n 菜单本地化必须做到：**`settings.lang` 默认值与原行为一致，未手动切换语言时所有菜单标签逐字符保持当前文本**；测试切换语言后标签变化的验证放独立测试脚本里，测完切回默认并清理沙箱，确保官方 `m0_gate` 与 `verify-motion` 100% 通过。
- **Pill 默认形态**：按 `integrate-pass2c.md` 要求做成「事件驱动」（无活跃事件时不改变 bar 窗口静态几何与尺寸，`panel_id == 0` 且队列空时 `WIN0` 尺寸与 `m0_gate` 像素基线 100% 一致）；surface 13 使用与尺寸扩展按 `CONTRACT-S4-PILL.md` 与源码 `panel_pill.blood` 实际 `needs`/`draw` 签名接入，窗口扩展时确保不与面板弹簧打架，Esc/点击空白能收起并精确恢复原 bar 尺寸。cmd **313** 切换开关用独立全局勾选状态（不改 `set_menu_state` 参数列表——参照 `g_home_cards_mask` 模式加 `g_pill_menu_checked` + `tb_set_pill_menu_checked` 或等价方案）。

## 四大块验收补充与红线
1. **Pill + 事件源（C-01/C-05/E-02/C-03/F-02）**：
   - C-05 验证码：在剪贴板新文本捕获处接入 `verify_code.find_code` + `Dedup`/`should_push` 去重防误报（普通手机号/订单号/长数字串防误报单测按 `verify_code` 能力验证）→ `pill` 推 Code 事件；点击 Code 胶囊卡复制验证码并 dismiss。测试用合成文本（如 `"Your login code is 482913"`）在沙箱剪贴板测试，**测完恢复用户原剪贴板文本**；**铁律：验证码明文绝不写入任何日志文件、截图文件名或磁盘文件**——脚本断言捕获的日志全文与测试临时目录文件中均不含测试验证码字符串（只断言行数或布尔 PASS，不在日志里 print 验证码原文！）。
   - 电池低电 `battery_alert`（E-02）：若 Pass 2B 已接 `battery_alert` 检测循环，复用它的 tick 在其返回 20/10 告警时 `pill_push`；若 2B 没接，在本批按 `CONTRACT-SCREEN-BATTERY.md` 接 60s 节流检查（当前台式机/笔记本电量不会误触发的默认环境下断言无随机弹窗）。不要重复起两套 battery 轮询。
   - AI 提醒 `ai_remind`（F-02）：接进胶囊队列轮播，读取节流模型，测试用模拟用量比例参数调纯函数验证触发逻辑，不访问外网、不打印任何 key。
2. **G-01 `hotkey_table` 与交还 Windows + `hotkeys.json`**：
   - `Ctrl+Alt+Shift+R` 紧急恢复键永远存在、不可禁用（测试断言禁用请求被拒绝）。
   - 测试修改 `hotkeys.json` 或禁用某个非紧急键（例如禁用一个测试快捷键）验证「交还 Windows」时，必须在沙箱配置目录或备份恢复原 `settings`/`hotkeys.json` 下进行，**绝不能永久禁用用户 `Win+V` 或全局热键导致后续测试/用户机器异常**；测试结束 `finally` 恢复原配置并重启 Tidebar 验证恢复生效。录制器 `src/hotkey_record.blood` 已合入（若本批顺手接设置页录制 UI 可用 `TIDEBAR_TEST_KEYS` 合成按键测试；不接则写明留 Pass 3B，Pass 3B 已安排接）。
3. **音频与 Quick 扩展（`panel_audio` `hit2/draw2`、`quick_ext` 第 2 页）**：
   - 若 `panel_audio` 尺寸 `W/H` 变化，同步 `tools/verify-panels.py` 中该项 `PANELS` 期望尺寸（项数仍 14）。
   - **系统音频状态保护**：自动测试对「麦克风静音」和「输出设备切换」默认只做**只读状态回读、模型映射与 UI 绘制/命中断言**；若确需做一次切换回读验证，必须**先读取记录用户当前默认输出设备 ID 与麦克风静音状态，操作后断言回读变化，并在 `finally` 立即恢复原设备与原静音状态**（测试结束后系统静音/默认设备必须与测试前完全一致）。绝不改变用户应用音量大小（`panel_audio` 每应用滑条测试只对测试自建的 dummy 会话或无真实声音进程做模型验证）。

## GUI 互斥锁与沙箱保护
- **所有** `tidebar.exe` 启动 / `verify-*.py` / `m0_gate` 必须在 `E:/CodingXM/Tidebar/.collab/gui_run.py` 锁内运行（它已内置全量后台窗口快照隔离——自动最小化 Edge 等后台窗口且不动任务栏/桌面/测试新窗口，结束时全部恢复；你也无需自己另写最小化包装器）：
  - 官方 M0：`PYTHONUTF8=1 python E:/CodingXM/Tidebar/.collab/gui_run.py --owner pass2c -- python tools/run_quiet_gate.py`
  - 其它 verify：`PYTHONUTF8=1 python E:/CodingXM/Tidebar/.collab/gui_run.py --owner pass2c -- python tools/verify-panels.py`
  - **绝不嵌套 `gui_run.py`、绝不在锁外启动 `tidebar.exe` 或锁外 `taskkill /IM tidebar.exe`**。
- `TIDEBAR_SILENT_BEEP=1` 在所有测试环境变量中设置（绝不响铃，绝不打开系统专注设置窗口，DND 自动联动默认保持 `auto_dnd=false` 关闭）。
- 配置/文件双保险：除设临时 `APPDATA`/`LOCALAPPDATA` 外，**测试前后完整备份并恢复真实 `%APPDATA%\Tidebar` 和 `%LOCALAPPDATA%\Tidebar`**（`comp_host.cpp` 用 `SHGetKnownFolderPath` 不认 env）与用户剪贴板。PowerShell/Python 子进程带 `PYTHONUTF8=1`，捕获 `encoding="utf-8", errors="replace"`。

## 完成交付
1. 门禁（全部实测通过）：`blood check`、`blood test`（基线 1923，只增不减全绿）、`blood build`（PE 零 VC 导入）、你新增的 `tools/verify-pass2c-*.py`（覆盖 Pill 事件弹出与点击、验证码胶囊与磁盘零明文断言、i18n 切语言与恢复默认、热键交还 Windows 与紧急键保护、音频 `draw2` 渲染）、相关旧 `verify-panels.py`/`verify-startmenu.py`/`verify-prd-p1.py`/`verify-panel-motion.py`（锁内）、官方 `m0_gate` **19/19**（锁内）、`check-license.py` 与 `check-prd-coverage.py` PASS。截图存 `docs/verify/m2/p2c-*.png` 并在 `PRD-STATUS.md` 登记。
2. `docs/PRD-STATUS.md` 如实更新本批涉及行（C-01、C-05、F-02、G-01、G-03、C-03、E-02、D-02、X-08 等）代码位置、测试脚本、证据路径与备注（把「未建」改为真实文件，状态严格按验收满足度）。`docs/SMOOTH-PARITY.md` 追加 Pass 2C 集成记录。
3. Commit 到你自己的分支，`git status` 干净（被忽略的必要 m2 `.log` 若作 PRD 登记证据则 `git add -f`，或优选用 png/json 作证据路径）。不 push、不 merge main、不开 PR。
4. 写主工作树绝对路径：
   - `E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-PASS2C-RESULT.md`（完整 `c_sources`、完整 provide 链、新增全局变量与 helper 锚点与签名、`hotkeys.json` 存储格式与读写 helper 名（Pass 3B 热键录制要复用！）、Pill 状态变量名与 `pill_push`/surface 13 调用方式、`panel_id` 开关与菜单 cmd 表、改动过的测试期望清单）。
   - `E:/CodingXM/Tidebar/.collab/prd-wave/status/pass2c-integrator.md`（基线、最终 commit、测试精确数字、截图清单、未完成与风险）。
