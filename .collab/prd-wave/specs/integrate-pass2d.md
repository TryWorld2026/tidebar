你是 Tidebar PRD 冲刺的**集成 worker（Pass 2D，全新上下文）**。基线是 Pass 2C 已由协调者合并到 `main` 的版本。本批接线以下专项（源码模块都已在 main 仓库内）：
1. **M7 `--statusline` 快路径**（门禁已有现成验证脚本 `tools/verify-m7-statusline-gate.py`）；
2. **`X-06` 搜索键盘矩阵 + 启动器管理员/新窗/所在位置扩展 + 中文退格 trap 修复**；
3. **`B-02` 系统工具聚合源**（`system_sources`——先检查剔除本机不存在的路径项）；
4. **通知安全打开与按应用静音/正文清洗**（`notify_rules`）；
5. **隐私联网总闸与剪贴板排除 + 剪贴板持久化开关与一键清空**（`privacy_cfg` + `clip_persist`）；
6. **Steam 游戏库子菜单与全屏避让 + 卸载 Steam URI 对接**（`steam_dock`）；
7. **自更新安全原语 + `--version` 输出**（`update_aux` + `--version` 利用 `statusline_host` 的 stdout 写原语输出版本后退出）。

## 严格纪律
- 先读 `E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-PASS1-RESULT.md` 及 `CONTRACT-PASS2A/B/C-RESULT.md`（哪些存在的就读），以及 `E:/CodingXM/Tidebar/.collab/prd-wave/MENU-IDS.md`（**严格按登记表使用菜单 cmd，契约里若 cmd 与表冲突以表为准并同步 main 和 comp_host**）。
- 你拥有本工作树的 `src/main.blood`、`package.blood`、`win/comp_host.cpp`、`src/bridge.blood`、`src/system_sources.blood`（仅允许删除/替换不存在路径的条目并跑 `-k` 测试）与 `tools/verify-*.py`（菜单同步）、`docs/PRD-STATUS.md`、`docs/SMOOTH-PARITY.md` 及新测试脚本/截图。不改其他 `.blood` 模块内部逻辑。
- **合并铁律**：`package.blood` `c_sources` 只**追加**（本批 TU：`win/statusline_host.cpp`、`win/launch_ext.cpp`、`win/update_aux.cpp`——保留已有全部条目）；`main()` `provide` 链与 `run_app`（以及 `--statusline` 快路径专属 provide）**只合并嵌套追加，绝不用某契约整段 `main()` 覆盖前批已加的 service**（`bridge_na`、`bridge_clip_paste`、`bridge_power`、`bridge_tin`、`bridge_uninst`、`bridge_uwp`、`bridge_dt`、`bridge_procs` 等一个都不能丢！）；`run_app` 与新增 helper 的 `needs` 同步合并。
- **安全铁律**：
  - `--statusline` 和 `--version` 必须在 `main.blood` 最顶部（任何 `Win.init` / 窗口创建 / 单实例互斥检查**之前**）直接处理并 `return 0`，绝不创建窗口！
  - 电源、卸载、锁屏、隐藏真实任务栏绝不在测试里执行。卸载只测匹配预览与确认框取消；隐藏任务栏走已有 `TIDEBAR_SURVIV_MOCK=1` 测试脚本。
  - 剪贴板排除测试用你自己的测试进程/模拟来源字符串，不依赖真实密码管理器进程；剪贴板持久化测试全程在临时沙箱 `APPDATA`/`LOCALAPPDATA`（先确认 `settings`/`home_store`/`privacy` 路径是否读环境变量，若写死路径则先备份 `%APPDATA%\Tidebar` 整个目录在 `finally` 恢复）。
  - Steam 子菜单只测试菜单列出与模型匹配，**不点击启动/卸载 Steam 游戏**（避免拉起大型游戏）。
- **GUI/编码纪律**：`PYTHONUTF8=1`、最小化 `"Orca"`（类 `Chrome_WidgetWin_1`）并 `finally` 恢复、Python `subprocess` 用 `encoding="utf-8", errors="replace"`、跑前清理残留 `tidebar.exe`。

## 必读契约与实现细节（主工作树 `E:/CodingXM/Tidebar/.collab/prd-wave/`）
1. `CONTRACT-STATUSLINE.md`（S4c 已验证的精确 2 处补丁：`win/statusline_host.cpp` 加 `package.blood`，`main.blood` 顶部 `--statusline` 快路径 + `statusline_fast()` helper）。注意 bridge `tidebar.bridge_sl.Native` 的 provide 作用域只包快路径即可（按契约写法）。
2. **顺带加 `--version`**（让发布包与后续自更新 `--version` 校验可用）：在同处快路径（`--statusline` 判断旁边）加 `if arg_has(args, "--version")` → 调 `tidebar.bridge_sl.Native` 的 `write_stdout` 写 `package.blood` 对应版本字符串（从 `package.blood` 读 `version: "x.y.z"` 写进字符串 `"Tidebar x.y.z\n"`，`needs` 含该 bridge）→ `return 0`。不创建窗口，< 100ms 退出！用 `subprocess` 实测 `dist/tidebar.exe --version` 输出含版本且 0.3s 内退出（写进新测试脚本）。
3. `CONTRACT-X06-SEARCH-KEYS.md` **先读顶部「⚠️ S3e 更新」节和 `CONTRACT-S3E-LAUNCH-EXT.md`**（`win/launch_ext.cpp` 已在仓库，`tidebar.bridge_launch_ext.Native` 合并进 `main()` provide 与 `run_app` `needs`，`win/launch_ext.cpp` 加进 `package.blood`；旧 §2.5 改 `launcher.cpp` 的补丁**作废忽略**）：
   - 接搜索 `panel_id == 1` 键盘替换块（`Enter` 族调 `bridge_launch_ext` 的 `open_as`/`open_new`/`reveal` 失败回退 `SK_FALLBACK_RUN` 普通 `sm_activate`；`Left/Right`/`Ctrl+Tab` 分类、`PageUp/Down`、补全等）；
   - **修中文/Emoji 退格 trap**：把 `src/main.blood` 里**所有** `tidebar.panel_start.drop_last_cp` 调用（包括开始搜索 backspace 和剪贴板 backspace 两处，grep 确认全部替换）换成 `tidebar.search_keys.safe_drop_cp`；
   - 黑盒测试验证中文退格：打开开始菜单，用键盘消息/字符输入路径输入中文（看 `verify-startmenu.py` 怎么测搜索输入——通常 `WM_CHAR` 或 hook kind 9 注入 Unicode char，测试用 UTF-16 code unit 逐字投递中文 `设`、`备` 到搜索输入），再发 `VK_BACK`（vk=8）→ 断言 Tidebar **进程存活且窗口响应正常（未因 `requires_violation` trap 退出！）**且查询文本缩短（截图像素变化）！这是修复真 bug 的硬证据！
4. `CONTRACT-SYS-SOURCES.md`（`system_sources.blood`）：
   - **先检查目录有效性**：读 `src/system_sources.blood` 里的路径列表，用 Python 检查每条 `C:\Windows\...` 文件路径在本机是否存在（B2d 已指出本机 `System32` 缺 `mspaint.exe`/`SnippingTool.exe`！）——把**本机不存在的路径条目从目录里删掉**（只改 `src/system_sources.blood` 目录数据，保持 20 条测试按修改后预期调整 `catalog_count` 断言若写死数量），保证用户搜出来点开的工具 100% 真实能启动！跑 `blood test -k system_sources` 通过。
   - 按契约给 4 处 `panel_start.build` 后接 `system_sources.merge_system_into_start`（注意 Pass 1 已在这 4 处加了 `shortcuts.append_to_results`，把两个合并顺序理清：`build` → `shortcuts` 合并 → `system_sources` 合并（`merge_system_into_start` 保证插入位置在特殊行区、不动 `rank`）——**必须确认合并后 `panel_start` 的 `n_spec`/`rank`/`special_at` 不变量仍成立**：先读 `shortcuts.append_to_results` 源码确认它是怎么把词义结果插进 `res` 的，确保 `system_sources.merge_system_into_start` 与 `shortcuts` 的插入方式兼容不重复插入到 app 区导致索引错位！若 `shortcuts.append_to_results` 与 `merge_system_into_start` 插入约定不同导致 app 行错位，写一个统一的合并顺序并调整 `main.blood` 调用让两者都插在 `KIND_APPS` 之前的特殊段，在临时副本或运行期 `blood test`/脚本验证搜索结果点击不串行！）。
5. `CONTRACT-NOTIFY-RULES.md`：替换 `main.blood` `panel_id == 11` 的 `act >= 400 && act < 406` no-op 分支为 `notify_rules.click_plan`（`ACT_OPEN_URL` 只打开 http/https 用 `bridge_launcher.Native.open_url`（按契约写的真实签名 `ptr,len` 调用！），`ACT_FOCUS_APP` 尝试按 app 名打开对应应用否则安全关面板）；`notify_fetch` 或组装 `NotifyItem` 处 `body` 包 `notify_rules.clean_body`；可选接静音列表（默认空不影响）。黑盒只测展示与 body 折叠像素非空，**不点击会打开浏览器的行**（若想测 `click_plan` 纯逻辑已有 35 条单测覆盖！）。
6. `CONTRACT-PRIVACY.md` 与 `CONTRACT-CLIP-PERSIST.md`（`privacy_cfg` + `clip_persist`）：
   - 菜单按 `MENU-IDS.md`：`cmd 500`（隐私一键关闭联网总闸切换）、`cmd 502`（一键清空剪贴板历史：内存 + 磁盘 `clips.json` 一起清空）——两个菜单项都放在顶级菜单（或塞进一个顶级「隐私」子菜单里，注意避开现有菜单索引硬编码断言），勾选状态用 `comp_host` 独立静态变量 + setter（模式同 `g_pill_menu_checked`）同步 `MF_CHECKED`，或在 `Win.menu` 每次弹出时按 `bridge` setter 值刷新；`bridge.blood` `Win` service 加对应小 setter 声明。
   - 接剪贴板排除（默认排除 keepass/1password/bitwarden）：在 Pass 1 接的 `clip_session.poll_and_capture` 调用前按 `CONTRACT-PRIVACY.md` 的包裹方式判断当前剪贴板来源 exe 是否命中排除规则，命中则跳过历史捕获只推进 `cl_seq`（不要破坏 `cl_paste.active` 回粘贴会话判断！）。
   - 剪贴板持久化默认关（`priv_cfg.clip_persist == 0` → 启动忽略 `clips.json` 空历史启动、不写盘！）；只有用户把持久化开关打开时才写盘与恢复（提供一个顶级菜单或设置面板开关项 `cmd` 按 `MENU-IDS.md` 从 **324 之后/508** 选未占用的号登记到 `MENU-IDS.md` 并接线）。`on_turn_off` 立即写空历史擦除文件；`cmd 502` 一键清空内存与磁盘。**不要接 `prune_old`**（S1e 提醒当前剪贴板时间戳是当日分钟而非绝对分钟，`prune_old` 启用会误删——保留关闭并在 PRD-STATUS 诚实注明时间基准待迁移后再启用自动过期修剪）。
7. `CONTRACT-S3C-STEAM.md`（`steam_dock.blood` 已在仓库，`steam.blood` 已有）：按其**干跑 `blood build` 已验证**的全套补丁接：`bridge.blood` 加 `tb_set_steam_games` 声明、`comp_host.cpp` 实现 `tb_set_steam_games` 与顶级「游戏」子菜单（cmd `360–459`）以及 `main.blood` 60s 节流扫描 Steam 库 VDF（`std.sys.Fs` 读文件路径按契约，main `needs` 已含 `std.sys.Fs`）+ 推送菜单列表 + `cmd 360..459` 启动分支（`ShellExecute`/launch URI `steam://rungameid/...` 用现有 `open_target`）+ 全屏游戏避让接入 `main.blood` 现有 smart auto-hide 探测分支（**默认只在 smart auto-hide 已开启或全屏游戏条件下生效，不改变默认 `autohide=never` 下 bar 的显示行为**，保证 `verify-taskbar`/`m0` 不受影响）。本机若无 Steam 库，菜单显示空态或禁用态不崩，测试验证菜单项存在且进程正常即可，不硬要求本机有游戏。
8. `CONTRACT-UPDATE-AUX.md`（`win/update_aux.cpp` + `tidebar.bridge_upd.Native` + `src/update_flow.blood`）：把 `win/update_aux.cpp` 加进 `package.blood`、`tidebar.bridge_upd.Native` 合并进 `main()` provide 与 `run_app` `needs`，并在 `main.blood` 写一个**可达的辅助函数**（例如封装 SHA-256 文件哈希检查与暂存文件检测的 `priv fn update_check_local(...) -> i32` 供菜单「检查本地更新包完整性」（顶级菜单 cmd 分配登记 `MENU-IDS.md` 选一个 508 以后空号登记）调用：检查 `<exe>.new` 是否存在并计算其 SHA-256 与暂存信息对比或只显示哈希前 16 位——**只读计算哈希不写不替换不启动任何文件**！这样所有 `tb_up_*` pub bridge 调用在运行路径可达（避免 Blood dead-lint / `blood build` 拒绝未用 pub 风险），又不触碰自更新替换流程）。**诚实边界**：完整联网下载与自动交接重启未启用（联网默认关），`PRD-STATUS` 里 X-11 保持 `进行中` 并写明已接本地 SHA-256/原子换名原语、自动更新闭环待联网开关与确认 UI。

## 门禁与验证
1. `blood check` ok；`blood test --timeout 15` 全绿；`blood build -o dist/tidebar.exe` 成功。
2. 先跑 `python tools/verify-m7-statusline-gate.py`（默认指向新构建的 `dist/tidebar.exe`）→ 要求 **21/21 PASS**（它会更新 `docs/verify/m7-statusline-report.json` 指向正式 exe 的真实报告——提交该 json）！
3. 写 `tools/verify-pass2d-special.py`（沙箱配置、`TIDEBAR_SILENT_BEEP=1`、`TIDEBAR_NO_ONBOARD=1`）：
   - `--version` 直接子进程运行 < 500ms exit 0 且 stdout 含版本；
   - 中文输入 + 退格不崩溃测试（开始面板输入中文字符后发 backspace，断言进程存活且窗口响应）；
   - 搜索「设备管理器」或「防火墙」（或你保留的系统源名称）验证搜索结果列表出现系统工具特殊行（截图 `p2d-sys-src.png` 后 Esc，不启动任何系统工具）；
   - 剪贴板一键清空菜单项 `cmd 502`（或对应菜单标签）存在且点击后剪贴板历史面板为空态（先灌一条测试文本入剪贴板历史 → 执行菜单清空 → 打开剪贴板面板截图断言空态与之前非空像素差 → 恢复用户剪贴板原文本）；
   - 隐私总闸菜单项存在且切换后 `privacy.json` 落盘 `master_block` 字段变化（沙箱内验证）；
   - 输出 `SUMMARY` 全 PASS。
4. 全量回归（Orca 最小化、`PYTHONUTF8=1`）：`verify-panels`、`verify-wave2-panels`、`verify-prd-p1`、`verify-pass2a-home`（存在则跑）、`verify-pass2b-panels`（存在则跑）、`verify-pass2c-parity`（存在则跑）、`verify-panel-motion`、`verify-startmenu`、`verify-taskbar`、`verify-x02`、`verify-switcher`、`verify-x07-parity`、你的新脚本、`python tools/tests/m0_gate.py`（官方完整跑一次，目标 19/19）、`check-license`、`check-prd-coverage`。
5. 更新 `docs/PRD-STATUS.md`（`--statusline` 若属于 F-01/X-11 备注写明 M7 `--statusline` 黑盒门禁 21/21 PASS 与延迟中位实测值；B-02 系统源与卸载搜索与词义快捷备注；X-06 搜索键盘矩阵与中文退格 bug 修复备注；C-04 行点击安全打开/隐私静音与 `volkey` 后续项说明；F-05 隐私总闸/剪贴板排除/持久化开关与一键清空已接备注；A-08 Steam 模型/游戏子菜单/全屏避让策略已接备注（如实写本机是否有 Steam 库实测）；X-11 自更新原语与 `--version` 已具备备注保持 `进行中`；B-04 若还是 `未开始` 请改为 `进行中` 并注明 Alt+Tab 主体已在 D-01 落地）——全部如实不新标 `已完成`，改完跑 `check-prd-coverage.py` PASS。`docs/SMOOTH-PARITY.md` 追加 Pass 2D 记录。
6. 写共享 `E:/CodingXM/Tidebar/.collab/prd-wave/status/pass2d-integrator.md` 与 `CONTRACT-PASS2D-RESULT.md`（给 Pass 2E 的变量名与菜单现状清单）。
7. 提交到分支（保留正式产物，还原无关 `design` 抖动，工作树干净），worker_done 简明回报（commit hash、各门禁数字、`--statusline` 延迟数字、截图清单、已知边界）。
