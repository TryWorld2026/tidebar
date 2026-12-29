# Pass 2D 集成执行令（协调者下发，全新上下文集成 worker）

你是 Pass 2D 集成 worker，在协调者基于最新 `main` 创建的独立子工作树中工作。你是本批唯一修改 `main.blood` 的人。

## 第一步：完整阅读
1. `E:/CodingXM/Tidebar/.collab/prd-wave/specs/integrate-pass2d.md`（**主任务书，按其 7 大块完整执行**）与 `integrator-template.md`。
2. 前批交接契约（全部存在的都读）：`CONTRACT-PASS1-RESULT.md`、`CONTRACT-PASS2A-RESULT.md`、`CONTRACT-PASS2B-RESULT.md`、`CONTRACT-PASS2C-RESULT.md`（主工作树绝对路径）。以及 `E:/CodingXM/Tidebar/.collab/prd-wave/MENU-IDS.md`、`E:/CodingXM/Tidebar/.collab/prd-wave/DECISIONS-APPLIED.md`。
3. 必读模块契约：`CONTRACT-STATUSLINE.md`、`CONTRACT-M7-STATUSLINE-GATE.md`、`CONTRACT-X06-SEARCH-KEYS.md`、`CONTRACT-S3E-LAUNCH-EXT.md`、`CONTRACT-SYS-SOURCES.md`、`CONTRACT-NOTIFY-RULES.md`、`CONTRACT-PRIVACY.md`、`CONTRACT-CLIP-PERSIST.md`、`CONTRACT-S3C-STEAM.md`、`CONTRACT-UPDATE-AUX.md`。调用任何模块函数前**先打开对应 `src/*.blood` 核对真实 `pub fn` 签名**。
4. **合并铁律**：`package.blood` `c_sources` 只在现有数组末尾**追加** `"win/statusline_host.cpp"`、`"win/launch_ext.cpp"`、`"win/update_aux.cpp"`（保留全部前批 TU，含 `text_input.cpp` 与 2B/2C 新加的 TU）；`libs` 非必要不动，若契约明确要求新增纯系统库（如 `bcrypt`）先确认编译链接通过且 **PE 零 VC 运行时 DLL 导入**（`m0_gate` 第 13 项 `pe_imports` 必须 PASS）。`main()` `provide` 链与 `run_app`（以及 `--statusline` 快路径专属 `provide`）**只合并嵌套追加，绝不整段覆盖前批任何 service**（前 2C 为止所有 service 全保留，`CONTRACT-PASS2C-RESULT.md` 列了完整清单）。每加一处跑 `blood check`。

## 各块关键要求与安全红线
1. **`--statusline` 与 `--version` 快路径**：
   - 必须在 `main.blood` `main()` **最顶部**（任何 `Win.init` / `bridge.Win` 调用 / 窗口创建 / 单实例互斥 / 任务栏检测**之前**）处理并立即返回退出码。`--statusline` 用契约要求的最小 `provide` 链调用 `statusline` / `bridge_sl` 读写 stdin/stdout，绝不创建窗口。`--version` 用 `bridge_sl.Native` 的 stdout 写原语输出 `package.blood` 中的版本号（`0.1.0`，读实际 `Package.version` 保持同步）+ 换行后退出。
   - 必须运行 `PYTHONUTF8=1 python tools/verify-m7-statusline-gate.py`（在锁外或锁内均可——它不弹窗口的话按脚本性质决定；为保险统一包在 `gui_run.py` 锁内跑）通过（<200ms 典型延迟、500ms 内预算、无 TTY stdin EOF 不挂死、缓存 SHA-256 一致、PE 导入检查）。并验证 `--statusline` 在已有 Tidebar GUI 实例运行时不会触发单实例退出或杀掉现有 bar（测试后 bar 仍存活）。
2. **`X-06` 搜索键盘矩阵 + `launch_ext` + 中文退格 trap 修复**：
   - **真实 bug 必修**：`main.blood` 中搜索输入退格目前调用 `panel_start.drop_last_cp`（删除中文/Emoji 时 `std.text.push_byte` 触发 `requires_violation` trap）——找到 `main.blood` 里全部 `drop_last_cp` 调用点（已知约 2 处），替换为 `search_keys.safe_drop_cp`（先读 `src/search_keys.blood` 确认真实函数名与签名）。必须写测试用合成键盘事件输入中文 `"设置"`（含非 ASCII UTF-8 多字节）后连按 Backspace 直到空，断言**进程不退出（无 trap）、字符串正确变空**；再测 Emoji `😀` 退格安全。
   - 搜索 `panel_id == 1` 键盘矩阵按契约接 `Enter`/`Ctrl+Enter`（管理员 `open_as`）/`Ctrl+Shift+Enter` 或契约指定组合/`Alt+Enter`（所在位置 `reveal`）/失败回退普通 `sm_activate`、`Left/Right`/`Ctrl+Tab` 分类切换、`PageUp/Down` 翻页等。管理员启动测试只验证 `open_as` 参数构造或回退分支（**绝不弹出真实 UAC 提权框卡桌面**——若 `open_as` 会触发 UAC，测试环境跳过真实管理员拉起或用不支持提权的 dummy 目标验证回退到普通启动，报告写明）。
3. **`B-02` 系统工具聚合源 `system_sources`**：读 `src/system_sources.blood` 真实 API，先探测剔除本机不存在的路径项，合并进搜索候选（注意与 Pass 2B 的 UWP/开始菜单索引映射共存——若搜索点击分发有索引映射表，把系统源加进映射表并写 ≥1 个索引不串位测试，不要破坏 2B 的 `.lnk` vs UWP 区分！）。不自动启动系统管理工具（`compmgmt.msc`/`services.msc` 等），只验证搜索能搜到、回车启动映射函数被正确选中（可用测试钩子拦截实际 ShellExecute 并断言目标字符串）。
4. **通知安全 `notify_rules` + 隐私总闸 `privacy_cfg` + 剪贴板持久化 `clip_persist`**：
   - `notify_rules`：接通知点击安全打开（危险 scheme/文件路径拦截或白名单确认）与按应用静音、正文清洗模型（先读 `src/notify_rules.blood` 签名与 Pass 1/2 `notify` 面板点击分支）。自动测试只测模型判定与面板点击过滤逻辑，**不弹真实 Windows toast、不点击真实外部程序链接**。静音持久化写沙箱文件。
   - `privacy_cfg`：联网总闸菜单 **cmd `500`**（已登记，放顶级菜单，不进「面板与工具」），`master_block` 开启时所有已接联网入口（天气/GitHub/自定义 URL/更新检查等已在或未来接的联网函数）统一查总闸拦截——做一个统一包装 helper（如 `net_gate_ok(feature)`），供本批与未来 Pass 3B 联网点复用。测试断言总闸开时各联网动作返回未发送。
   - `clip_persist` + `clip_persist` 清空：按 `CONTRACT-CLIP-PERSIST.md`（**默认内存 only 不持久化**，用户显式开启才写 `clips.json`；排除密码管理器来源/标记文本）。一键清空菜单 **cmd `502`**（已登记顶级菜单）：清空 Tidebar 剪贴板历史内存 + 删除沙箱 `clips.json`（若存在），**绝不调用 `EmptyClipboard` 清空用户系统剪贴板**！自动测试在临时沙箱 `APPDATA`/`LOCALAPPDATA` + 真实目录备份恢复下验证：开启持久化后重启历史保留、关闭后不写盘、点 cmd 502 后历史为空且 `clips.json` 被清除，并测试前备份/测试后恢复用户系统剪贴板文本确认字节未变。
5. **Steam `steam_dock`（cmd `360–459`）**：菜单放顶级「游戏」子菜单或契约指定位置（不进「面板与工具」，「面板与工具」保持 **14 项**不变）；60s 节流扫描与全屏游戏避让（全屏检测测试用模型参数模拟，不真切全屏游戏）。**绝不点击启动 Steam 游戏或执行 Steam 游戏卸载**——测试只验证子菜单列出、数量、`steam://` URI 构造正确与「卸载」菜单动作只生成确认/URI 不触发执行。
6. **`update_aux` 自更新本地安全原语**：默认关、默认零联网（按 `DECISIONS-APPLIED.md` U-17：仓库 `TryWorld2026/tidebar` 可作为常量展示，但不自动发请求）。本批只接本地校验/SHA-256 对比/`.bak` 原子替换与失败回滚模型 + 设置开关（默认关）。测试全部在 `D:/18225/Temp/` 下创建 dummy exe/zip 文件模拟「好哈希替换成功」「坏签名/坏哈希拒绝替换原文件不动」「模拟新版本崩溃标记触发回滚恢复 `.bak`」，**绝不对真实 `dist/tidebar.exe` 或正在运行的 exe 做替换**！测试脚本命名 `tools/verify-pass2d-*.py`。

## GUI 互斥锁与沙箱
- 所有 `tidebar.exe` / `verify-*.py` / `m0_gate` 必须包在共享锁内（`gui_run.py` 已内置全量后台窗口快照隔离，**不要嵌套** `gui_run.py`，不要锁外 `taskkill /IM tidebar.exe`）：
  - 官方 M0：`PYTHONUTF8=1 python E:/CodingXM/Tidebar/.collab/gui_run.py --owner pass2d -- python tools/run_quiet_gate.py`
  - 单个 verify：`PYTHONUTF8=1 python E:/CodingXM/Tidebar/.collab/gui_run.py --owner pass2d -- python tools/verify-panels.py`
- 配置双保险：临时 `APPDATA`/`LOCALAPPDATA` + **真实 `%APPDATA%\Tidebar` 与 `%LOCALAPPDATA%\Tidebar` 测试前完整备份、`finally` 恢复**（因为 C++ `SHGetKnownFolderPath` 不读 env）；备份恢复用户剪贴板；`PYTHONUTF8=1`。
- 安全红线：不隐藏真实任务栏、不执行电源动作/锁屏、不点 Win+L、不真实卸载、不重启 Explorer。

## 完成交付
1. 门禁：`blood check`、`blood test`（基线 1923+ 只增不减全绿）、`blood build`、官方 `m0_gate` **19/19**（锁内）、`tools/verify-m7-statusline-gate.py` PASS、你新增的 `tools/verify-pass2d-*.py`（覆盖中文/emoji 退格不 trap、搜索键盘矩阵动作分发映射、系统源合并索引不串位、隐私总闸拦截、剪贴板默认不持久化与一键清空不动系统剪贴板、Steam 菜单与模型、更新本地原语沙箱测试）、相关旧 `verify-*.py`（菜单/面板回归，锁内）、`check-license.py` 与 `check-prd-coverage.py` PASS。截图存 `docs/verify/m2/p2d-*.png`。
2. 更新 `docs/PRD-STATUS.md`（只改真实涉及行：M7/B-02/B-03/C-08/C-04/X-06/X-08/X-11 等，如实标状态与剩余项；更新「未建」为真实代码文件）与 `docs/SMOOTH-PARITY.md` 追加记录。
3. Commit 到你自己分支，`git status` 干净；不 push、不 merge main、不开 PR。
4. 写主工作树绝对路径：
   - `E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-PASS2D-RESULT.md`（完整 `c_sources` 与 libs、完整 `main()` provide 链与 `--statusline` 专属 provide 位置、`run_app` `needs`、新增变量/helper 签名与锚点、统一联网门禁 helper 名（Pass 3B 必须调用它！）、`launch_ext` 索引映射结构、`hotkeys` 相关变动、菜单 cmd 完整列表）。
   - `E:/CodingXM/Tidebar/.collab/prd-wave/status/pass2d-integrator.md`（基线、最终 commit、精确测试数字、截图清单、未完成与风险）。
