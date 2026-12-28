你是 PRD 全量冲刺（目标今天中午前交付成熟、美观、惊艳的 PRD 级 Tidebar）的并行子工作树 worker。
仓库：Tidebar（Windows 11 液态玻璃 Dock，Blood 0.0.25 写逻辑 `src/*.blood` + C++20 WinRT/D2D 薄原生层 `win/*.cpp`，MIT）。
基线：`main` @ `7886c88`。进入工作树先 `git log -1 --oneline`；若不是 `7886c88` 且你还没改文件，先 `git reset --hard 7886c88`。
当前 main 已实机验证：`blood check` ok、`blood test` 482/482、`m0_gate` 19/19、11 个面板全部接线可用（Home 600x560、Start 640x460 真实图标、Quick 400x468 胶囊滑条、Clipboard 720x500 双栏、Tray 288x344、Notify 460x500，panel_id 已用到 11，surface 已用到 12）。

# 铁律（违反会毁掉并行协作，必须遵守）
1. **严格单写者**：只改/新建「你的文件清单」里的文件。绝不动 `src/main.blood`、`win/comp_host.cpp`、`win/native.h`、`package.blood`、`src/bridge.blood` 等共享文件（除非清单明确包含）。需要宿主配合，写进你的契约文件，给出**精确可直接粘贴的 Blood 补丁片段**。
2. **绝不 push、绝不 merge main**。在自己子工作树分支 commit 你的文件，回报 commit hash。
3. **GUI 隔离**：除 Hub worker 外，**禁止运行 `tidebar.exe`、禁止任何 GUI verify、禁止 `taskkill`、禁止模拟鼠标/键盘、禁止修改用户系统状态**（不要真连/断 Wi-Fi、不要改系统音量或电源计划、不要清除真实通知、不要隐藏任务栏、绝不触发锁屏/睡眠/关机/重启！）。验证只用 `blood check`、`blood test -k <你的模块>`（临近交付可跑一次全量 `blood test`），C++ 独立模块可编译**只读探针**运行验证。
4. **Blood 语法/FFI**：`let` 可重赋值，无 `let mut`，`mut` 参数就地改，无分号，`while` 循环，顶层 `test "name" { assert ... }`；`str` 拼接用 `out.push` 或 `"${x}"`；带 `str` 字段的 struct **不能** `@derive(Copy)`。字符串跨 FFI 用 `(ptr_addr: u64, byte_len: u64)`（`std.ffi.CStr.from_str(s) catch { std.Malformed {} => c"" }`）；`[u8]` / `mut [u8]` 展开为 `(ptr, len)`；`needs { ... }` 用到的 extern service 必须已在 `main` 顶层 `provide`（`main` 已 provide：`bridge.Win`、`bridge_launcher.Native`、`bridge_keys.Native`、`bridge_clip.Native`、`bridge_sysext.Native`、`bridge_media.Native`、`bridge_img.Native`、`bridge_shot.Native`、`bridge_wp.Native`、`bridge_surv.Native`、`bridge_sw.Native`、`bridge_tray.Native`、`bridge_notify.Native` —— 以 `main.blood` 顶部 `provide` 实际为准）。若新增 service 桥，写契约让 integrator 在 `main` 加 `provide`（如 `tidebar.bridge_net_audio.Native` 或 `bridge_clip_paste.Native`）。
5. **质感 Token**：读 `docs/QUALITY-TOKENS.md`（card=6.5% 暗白 / track=12% / raised=17%，浅色 card=white 46% / track=black 8%；`p.faint` 不当外框；面板内每个形状/文字中心必须在 `[0,W]×[0,H]` 内）。参考 `src/panel_home.blood`、`src/panel_quick.blood`、`src/panel_clipboard.blood` 的最新写法。
6. **协作与沟通**：共享板 `E:/CodingXM/Tidebar/.collab/prd-wave/BOARD.md`（用绝对路径读写主工作树下的共享目录，不要只写你工作树里的同名目录！）；你的进度写 `E:/CodingXM/Tidebar/.collab/prd-wave/status/<你的状态文件>.md`。需要问同伴或 lead 时用 `orca orchestration send --to dispatch:<id> --type question --subject '...' --body '...'`（lead 也可 `orca orchestration ask --question '...'`）。不阻塞等待，假设写进契约继续推进。
7. **预留资源编号（防冲突，严格用分配给你的号）**：
   - 现有 `panel_id` 已用 0..11（10=托盘, 11=通知），**新分配**：`panel_id = 12` 音频混音器、`13` 日历月视图、`14` Stash 暂存架；
   - 菜单命令 `cmd`：已用到 291，**分配段**：Hub 用 292–309；音频混音器菜单 `cmd = 310`；日历月视图菜单 `cmd = 311`；Stash 菜单 `cmd = 312`；
   - surface 索引：`TB_MAX_SURFACES = 16`，0..12 已用，**surface 13 预留给中央胶囊 Pill（S4）**，14、15 备用。

# 你的角色：S3 — 搜索词义快捷、电源动作确认模型与安全卸载匹配（Claude Code）
你的状态文件：`E:/CodingXM/Tidebar/.collab/prd-wave/status/s3-shortcuts.md`
你的契约文件：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-S3-SHORTCUTS.md`
PRD 目标行：`B-02`（搜索聚合剩余源）与 blood-bar/Smooth 行为规格（`timer 10`、`focus 25`、`yt/gh/wiki/maps` 快捷词、电源动作菜单、安全卸载匹配）。

## 你的文件（只允许这些；只读其它模块）
- 新建 `src/shortcuts.blood`（namespace `tidebar.shortcuts`）
共享：`CONTRACT-S3-SHORTCUTS.md`、`status/s3-shortcuts.md`（绝对路径写主工作树共享目录）。
**绝不在任何代码或测试里真执行锁屏/睡眠/重启/关机/卸载程序**（模块做成纯解析与生成命令/URI 字符串，返回给宿主 + 明确确认标志，绝不自己 ShellExecute！）。

## 先读
`src/search.blood`（`SearchResult` 字段 `{kind, title, subtitle, value, score}` 和 `KIND_*` 常量、`evaluate`/`build` 或 `panel_start.build` 是怎么把特殊结果放进列表的——看 `src/panel_start.blood` 的 `build`/`is_special_row` 与 `src/main.blood` 的 `sm_activate`（现在只处理 `KIND_URL`/`KIND_PATH`/`KIND_DEEPLINK`/`KIND_FILE` 等，读 `sm_activate` 全文看每种 kind 怎么处理），这样你扩展后的结果在契约里告诉 integrator 精确怎么加 kind 与分支）。

## 交付：`src/shortcuts.blood`（纯逻辑 + ≥ 24 条测试）
1. **词义快捷解析 `parse(query: str) -> Vec<tidebar.search.SearchResult>`（或返回自定义 `ShortcutItem` 再转换，推荐直接产出与现有 `SearchResult` 兼容的结构，方便 `panel_start` 拼接）**：
   - 支持英文与中文别名（大小写不敏感）：
     - 计时器：`timer 10` / `timer 1h 30m` / `timer 90s` / `timer 5m` / `计时 10` / `计时器 10`（默认单位分钟；支持 `h`/`hr`/`hour`/`m`/`min`/`s`/`sec` 组合如 `1h 15m`）→ 生成一个特殊结果（title `启动倒计时 10 分钟`、subtitle `Timer`、value 编码秒数或新 kind 常量，定义清楚）；
     - 番茄专注：`focus 25` / `focus`（默认 25）/ `专注 25` → 启动专注番茄钟动作；
     - 网页引擎快捷：`yt <词>` / `youtube <词>` → `https://www.youtube.com/results?search_query=<urlencoded>`；`gh <词>` → `https://github.com/search?q=<urlencoded>`；`wiki <词>`（中英文 wiki 同走 zh/en？保持简单：`https://zh.wikipedia.org/w/index.php?search=<urlencoded>` 或 `en.wikipedia.org` 写明）→ `https://...`；`maps <地点>` → `https://www.google.com/maps/search/?api=1&query=<urlencoded>`；`b <词>` 或 `bd <词>` 百度可选（本地优先原则：网页搜索仅在用户主动点击/回车时打开浏览器，属于 blood-bar 明确允许的「用户点击链接才交给浏览器」规则——在 subtitle 里明示「网页搜索（浏览器打开）」）；
     - **正确的 URL percent-encoding**：自己写纯 `url_encode(s: str) -> str`（空格 `%20` 或 `+`，UTF-8 字节非 unreserved `[A-Za-z0-9-_.~]` 全部转大写 `%XX`；测试中文「咖啡」编码长度与字节正确）。
     - 非命令词返回空 `Vec` 不影响正常应用搜索；非法参数（`timer -5`、`timer abc`）不生成假结果或给出「格式示例：timer 10（分钟）」提示行（选一种写清并测试）。
   - 提供 `append_to_results(query: str, mut res: Vec<tidebar.search.SearchResult>) -> Vec<tidebar.search.SearchResult>` 或在 `panel_start.build` 之后由 main 拼接的方案（读 `SearchResult` 是否 `@derive(Copy)` 或需 `.clone()`，遵循所有权规则，让 `blood check` 通过）。
2. **电源动作目录与确认状态机**（PRD blood-bar 电源菜单：锁屏/睡眠/重启/关机/取消，重启/关机/睡眠必须确认防误触）：
   - `PowerAction { kind: i32, title: str, needs_confirm: bool, confirm_title: str, shell_target: str, exit_code... }`（不要复杂 struct 含 str Copy；普通 struct）。
   - 常量：`PW_LOCK=1, PW_SLEEP=2, PW_RESTART=3, PW_SHUTDOWN=4, PW_SIGNOUT=5`。
   - `power_menu_items() -> Vec<PowerAction>`：五项（锁屏可 `needs_confirm=false` 一次执行；**睡眠/重启/关机/注销全部 `needs_confirm=true`** 防误触，二次确认由宿主弹确认框）。
   - `power_shell_target(kind) -> str`：**仅返回目标命令字符串供确认后 ShellExecute**（例如锁屏用 `rundll32.exe user32.dll,LockWorkStation` 或提供 `needs_bridge` 标志让宿主调 Win32 `LockWorkStation()` 更安全——优先在契约里建议新增 2 行 C++ 导出或 `ShellExecuteW` 标准目标，写清哪种最稳；绝不自动执行）。解析 `power query`（如 `锁屏`、`睡眠`、`重启`、`关机` 也映射到电源项搜索）。
   - 电源确认状态机（纯）：`ConfirmState { pending_kind: i32, requested_ms: i64 }`，`request(kind, now) -> ConfirmState`、`confirm(mut cs, now) -> i32`（5 秒超时自动取消！`now - requested_ms > 5000` 返回 0 作废），测试超时与确认一次性消费。
3. **安全卸载匹配器（按 Smooth `DESIGN.md`「Uninstalling」行为规则自研，GPL 不抄代码）**：
   - 输入：`InstalledApp { name: str, display_icon: str, uninstall_string: str, install_location: str }`（只读 struct，宿主从注册表枚举后传入——**卸载注册表枚举由 integrator 后续小 C++ 桥做，你先把纯匹配模型做扎实**）。
   - 规则：规范化应用名（去尾部版本号如 ` v1.2.3`/` 1.2.3`/`(64-bit)`/`- x64` 与多余空格、小写 ASCII 比较）；按①版本无关名称完全相等且 `display_icon` 所在目录一致 → 强匹配；②同名多个候选（如 `Git` 与 `Git Bash` 匹配到同一卸载项）→ **不自动选**（歧义保护：返回 ambiguous 标志或空索引）；③一个文件夹含多个不同条目 → 不当作匹配证据；④都不匹配 → `installed_apps` 设置页（`ms-settings:appsfeatures`）兜底（返回 target=`ms-settings:appsfeatures`、kind=回退打开设置页）。
   - `UninstallPlan { kind: i32, target: str, confirm_text: str, needs_confirm: bool }`：`kind` 0=无, 1=打开系统设置「安装的应用」兜底（needs_confirm=false），2=调用应用自带卸载串（needs_confirm=true，且 `confirm_text` 用**条目显示的正式名称**如 `Git` 而不是 `Git Bash`），3=包管理/MSIX 或 Steam（若 name 匹配已装 Steam appid 列表传入则 `steam://uninstall/<appid>`）。
   - ≥ 8 条测试覆盖：版本剥离、Git vs Git Bash 歧义拒绝、共享目录多应用不匹配、无匹配回退设置页、Steam 匹配、confirm_text 用正式名、永不自动执行。
4. 全部 `blood check` ok、`blood test -k shortcuts` 全绿、全量 `blood test` 绿。
5. 契约 `CONTRACT-S3-SHORTCUTS.md` 给 integrator **精确可粘贴的 `main.blood` 补丁**：①`panel_start.build` 之后（或 `search.evaluate` 之后，读代码看 `sm_res` 怎么来的）调用你的拼接函数把词义结果插入顶部 `n_spec` 特殊结果（**注意**：`panel_start.special_count`/`is_special_row` 判断 `kind != KIND_APPS && kind != KIND_QUERY` —— 若你新造 kind 常量自动被当作特殊行！确认 `sm_activate` 对特殊行的处理——读 `src/main.blood` 的 `sm_activate` 函数 133–148 行全文，给 `sm_activate` 补分支：timer 动作 `let _ = tidebar.panel_timer.click_preset(...)` 或 `timer.start_ms(...)` 直接启动已有 `tm`；网页/文件走 `open_target`；电源走 `ConfirmState` 确认框；写全补丁代码片段！）。②电源菜单 cmd（使用分配给你的？电源菜单放开始面板或 Dock 顶级新项：给出 Dock 菜单建议 cmd 305–307，在契约说明让 integrator 加到 `comp_host` 顶级菜单或「安全与任务栏」旁，不进「面板与工具」）。commit 仅你的文件，worker_done 简明回报。目标 35 分钟。
