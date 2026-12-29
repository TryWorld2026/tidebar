# Pass 2A 集成执行令（协调者下发，全新上下文集成 worker）

你是 Pass 2A 集成 worker，在基于最新 `main`（起点含 `40beec0`）新建的独立子工作树中工作。**你拥有本工作树的 `src/main.blood`、`package.blood`、`win/comp_host.cpp`、`src/bridge.blood`（如需）、`tools/verify-*.py`（菜单/尺寸同步）、`docs/PRD-STATUS.md`、`docs/SMOOTH-PARITY.md` 与新增测试/截图。** 你是当前唯一被允许修改 `main.blood` 的 worker。

## 第一步：完整阅读以下文件（绝对路径，读主工作树最新版）
1. `E:/CodingXM/Tidebar/.collab/prd-wave/specs/integrator-template.md`（通用集成纪律与安全铁律全部适用）
2. `E:/CodingXM/Tidebar/.collab/prd-wave/specs/integrate-pass2a.md`（**你的主任务书，按其范围与要求完整执行**）
3. `E:/CodingXM/Tidebar/.collab/prd-wave/MENU-IDS.md`（菜单 cmd 编号唯一准绳）
4. `E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-PASS1-RESULT.md`（Pass 1 已接线现状）
5. 相关模块契约：`CONTRACT-S1-HOME-DATA.md`、`CONTRACT-S1B-TEXT-INPUT.md`、`CONTRACT-ICS-LOCAL.md`、`CONTRACT-NOTES-FILES.md`、最新 `CONTRACT-HOME-CARDS.md`（顶部 S6e 更新节）。

## 对 `integrate-pass2a.md` 的基线修正（重要）
1. **S6e 已经合入 main**：当前 `src/panel_home.blood` **已经有 `home_draw_cfg` / `home_hit_cfg`**（47 测全过），`src/notes_files.blood` 也已合入。因此**必须接上 Home 卡片开关菜单与掩码**（不要跳过）。
2. 菜单编号先核对 `MENU-IDS.md`：
   - 日历月视图 `cmd 311` 放进「面板与工具」后，子菜单由 **12 项变 13 项**——同步更新 `tools/verify-panels.py` 的 `ITEMS`/`PANELS`、`tools/verify-startmenu.py` 的 `PANEL_ITEMS`，并全局检查 `tools/verify-wave2-panels.py`、`tools/verify-prd-p1.py` 等脚本是否还有 12 项硬编码断言。
   - Home 卡片开关（建议 `cmd 325` 父项 / `326..333` 子项，具体以 `MENU-IDS.md` 为准；若 325–333 尚未在表中登记，先在**主工作树共享文件** `E:/CodingXM/Tidebar/.collab/prd-wave/MENU-IDS.md` 登记并提交你自己工作树内的同名文件）。Home 卡片开关放顶级或外观子菜单，**不进「面板与工具」**，避免再改变 13 项断言。
   - 若与 `verify-startmenu.py` / `verify-panels.py` 中顶级菜单项数断言冲突，同步更新断言并保证测试覆盖新菜单真实勾选状态（`MF_CHECKED`）。
3. `provide` 链、`run_app` `needs`、`package.blood` `c_sources` 一律**只累加嵌套，绝不覆盖 Pass 1 已有的** `bridge_na.Native`、`bridge_clip_paste.Native`、`bridge_power.Native` 等。每接一块就跑 `blood check`。

## GUI 互斥锁铁律（新增，最高优先级，违反会毁掉并行 worker 的测试）
这台电脑上同时有其他 worker 在工作。全机器共享同一个桌面和同一份 `tidebar.exe` 进程名。
- **严禁在 GUI 锁之外**启动 `tidebar.exe`、运行任何会启动它的 `tools/verify-*.py` 或 `m0_gate.py`、或在锁外执行 `taskkill /F /IM tidebar.exe`！
- 所有实机测试一律用共享锁包装器 `E:/CodingXM/Tidebar/.collab/gui_run.py` 执行（它自动获取原子目录锁、每 0.2s 最小化 Orca 与大 UWP 窗口防聊天弹窗污染像素、结束只恢复运行前可见的窗口，**默认 cwd 是你调用它时的当前目录**，所以请在你自己工作树根目录运行）：
  - 跑官方 M0 门禁（19 项）：
    `PYTHONUTF8=1 python E:/CodingXM/Tidebar/.collab/gui_run.py --owner pass2a -- python tools/run_quiet_gate.py`
    或直接：
    `PYTHONUTF8=1 python E:/CodingXM/Tidebar/.collab/gui_run.py --owner pass2a -- python tools/tests/m0_gate.py`
  - 跑单个 verify 脚本：
    `PYTHONUTF8=1 python E:/CodingXM/Tidebar/.collab/gui_run.py --owner pass2a -- python tools/verify-panels.py`
  - **绝不要把 `gui_run.py` 套在另一个 `gui_run.py` 里**（会自己等自己死锁）。`tools/run_quiet_gate.py` 本身不含锁，只有看门狗，所以 `gui_run.py -- python tools/run_quiet_gate.py` 是安全的。
  - `gui_run.py` 最长等待锁 45 分钟，拿到锁后才会运行，不需要你自己轮询或抢锁。
- **CPU 礼让**：`blood check` 随时可跑；跑全量 `blood build` / 大链接前若发现目录 `E:/CodingXM/Tidebar/.collab/GUI_MUTEX` 存在（说明别人正在跑实机像素测试），每 15s 检查一次、等它消失再跑重链接，避免 CPU 抢占导致对方弹簧帧漏采样。
- Python 子进程输出捕获统一 `encoding="utf-8", errors="replace"`，环境带 `PYTHONUTF8=1`。

## 安全红线（任何测试不得违反）
- 绝不隐藏用户真实任务栏（生存测试走 `TIDEBAR_SURVIV_MOCK=1`）。
- 绝不执行电源动作（锁屏/睡眠/重启/关机/注销）、绝不执行真实卸载、绝不点 Win+L。
- 不污染用户真实配置与剪贴板：凡写 `settings.json`/`home.json`/`.ics`/`notes/*.md`/剪贴板的测试，用临时沙箱 `APPDATA`/`LOCALAPPDATA`（先验证代码确实读环境变量，若写死路径则先完整备份 `%APPDATA%\Tidebar`、`%LOCALAPPDATA%\Tidebar` 与用户剪贴板文本，`finally` 恢复），测完恢复用户剪贴板。确认写出的 `Tidebar-local.ics` 与便签 `.md` 在沙箱里真实生成且内容正确。
- 不打印任何 API key。

## 交付与提交（不开 PR、不 push、不 merge main）
1. 全量验证：`blood check`、`blood test`（当前基线 1557，接线后应只增不减，全绿才交）、`blood build`、你接线的面板/功能对应实机 `verify-*` 脚本（锁内跑）、`tools/run_quiet_gate.py` 跑官方 `m0_gate` **19/19 全过**（锁内跑）、`python tools/check-license.py`、`python tools/check-prd-coverage.py`。
2. `docs/PRD-STATUS.md` 只把证据齐全的项如实标状态；把你接过的行「代码位置」列里的「未建」改成真实文件路径，填上真实测试脚本和截图/日志路径。诚实优先：没满足整行验收的保持 `进行中` 并写明剩余缺口。
3. 将改动 commit 到你自己的分支（`git status` 最终干净；`.log` 若被 gitignore 忽略但属于 PRD 登记证据，用 `git add -f` 添加）。
4. **跨工作树交接文件（必须写到主工作树绝对路径，否则后续批次读不到）**：
   - 写 `E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-PASS2A-RESULT.md`（Pass 2B–2E 必读！写清：新增全局变量与 helper 函数名、`main()` provide 链最终完整 service 列表、`run_app` needs 变更、`c_sources` 完整列表、菜单项编号与「面板与工具」当前完整项列表与顺序、改过期望值的测试脚本清单与原因、Home `act` 处理结构现状、日历/Stash 面板如何开关）。
   - 写 `E:/CodingXM/Tidebar/.collab/prd-wave/status/pass2a-integrator.md`（基线 commit、最终 commit hash、blood test 数、m0_gate 结果、截图路径、未完成/风险项）。
   - 若你修改了 `MENU-IDS.md` 或契约文件，也同步复制到主工作树 `E:/CodingXM/Tidebar/.collab/prd-wave/` 对应位置。
