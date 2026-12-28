这是你（S3 系列 worker）的后续小任务（同一工作树 `C:/Users/18225/orca/workspaces/Tidebar/s3-shortcuts`）。你的 S3/S3b 已合入 main。先 `git status` 确认干净，执行 `git merge main` 对齐最新 main（干净合并）。

# S3c：PRD `A-08` Steam 库 Dock 集成 + 全屏游戏避让策略 + Steam 卸载链接接入卸载匹配器（纯 Blood 模块）
状态文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/status/s3c-steam.md`
契约文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-S3C-STEAM.md`

## 严格文件边界（只允许这些新文件；不改任何现有文件）
- 新建 `src/steam_dock.blood`（namespace `tidebar.steam_dock`：纯模型 + 可选 Fs 读 VDF 文件函数，测试全部纯字符串/纯结构不读真实用户盘！）
共享：`CONTRACT-S3C-STEAM.md`、`status/s3c-steam.md`（绝对路径写主工作树共享目录）。

## 先读（只读）
1. `docs/PRD.md` 的 `A-08` 行（Steam 游戏识别、Dock 展示、全屏游戏避让）和 `A-09` / `X-02`（全屏避让、Dock 隐藏相关）；
2. `src/steam.blood`（已有 860 行 VDF `libraryfolders`/`appmanifest` 解析、`appid/名称/安装目录/大小`、`steam://` 启动链接、exe 候选与全屏游戏判定模型——**把它的 public struct/函数签名完整读清楚**：VDF 解析函数签名、app manifest 字段名、全屏游戏判定函数名/参数/返回类型，直接复用不要重写）；
3. 你自己的 `src/shortcuts.blood` 的 `InstalledApp` struct 与 `UninstallPlan` / 卸载匹配入口函数名（读代码确认字段名），写转换让 Steam 游戏能作为 `InstalledApp` 列表项喂给卸载匹配器（或生成 `steam://uninstall/<appid>` 的 Steam 卸载计划）。
4. `src/settings.blood` 是怎么用 `std.sys.Fs` 读文件的（函数名/返回 Option/Result 怎么 catch），以便写可选的磁盘读取包装（注意：`std.sys.Fs` 能力在 main 里通过什么 provide 提供？读 `src/main.blood` 里 `std.sys.Fs` 的用法——main 已经用到 Fs 读 `settings.json` 并在 `run_app` `needs` 里有 `std.sys.Fs`，所以 `steam_dock` 里若有读文件函数需 `needs { std.sys.Fs }` 或 `std.sys.Env`，在契约写明让 integrator 确认调用处 `needs` 已含 `std.sys.Fs`）。

## 交付：`src/steam_dock.blood`
1. **从库根目录解析全部已安装游戏（纯字符串合并函数，便于单测）**：
   - 给定 `libraryfolders_vdf: str` 和每个库路径下读到的若干 `appmanifest_*.acf` 文本列表（`appmanifests: Vec<str>`），合并去重（按 appid 去重保留先出现或较大 size）返回 `Vec<GameEntry>`（struct 定义与 `steam.blood` 的 struct 对齐或直接定义 `pub struct Game { appid: i32, name: str, install_dir: str, size_gb: i32 }` 简单值类型带 str 不 Copy）；
   - `launch_uri(appid) -> str`（`steam://rungameid/<appid>`）、`uninstall_uri(appid) -> str`（`steam://uninstall/<appid>`）、`icon_guess_paths`（可选，写常见 exe 候选路径由 `steam.blood` 已有的候选函数提供就复用）；
   - **真实磁盘读取包装** `scan_installed_games(extra_roots_text: str) -> Vec<Game>`（`needs { std.sys.Fs }`）：若 `steam.blood` 已有从磁盘扫描的纯/IO 函数直接用；没有则用 `std.sys.Fs` 读取 Steam 默认路径 `C:/Program Files (x86)/Steam/steamapps/libraryfolders.vdf`（以及用户传入的自定义 Steam 根目录列表），找出各 library 的 `steamapps` 目录（`std.sys.Fs` 怎么列目录？若 Blood `std.sys.Fs` 不支持列目录，就用固定枚举 appmanifest id 不现实——改方案：在契约说明用一个很小的只读 C++ 目录枚举 TU 留给 integrator 或复用 `bridge_launcher` 的文件搜索？**避免复杂化**：把磁盘扫描写成接收 `manifest_paths: Vec<str>`（路径字符串列表）逐个用 `std.sys.Fs` 读文件解析 —— 路径列表的获取若 Blood Fs 列目录可行就写，不可行就在契约里给出 20 行 C++ `FindFirstFileW("steamapps\\appmanifest_*.acf")` 小函数建议供 integrator 或后续 C++ 补）。单测只测纯文本解析合并函数，绝不读用户硬盘！
2. **全屏游戏 / 游戏避让判定策略（纯函数）**：
   - `should_auto_hide_bar(front_title: str, front_exe: str, games: Vec<Game>, smart_hide: bool) -> bool`（结合 `steam.blood` 的全屏游戏判定模型 + 常见游戏平台 exe 名 `steam.exe` 本身不算全屏游戏、`cs2.exe`/`valorant`/`game` 启发式仅在 `front_title` 或 VDF 匹配已安装游戏 install_dir/exe 时判定为游戏）：非全屏普通窗口不触发游戏避让，已识别全屏游戏/游戏进程返回 true；测试正反例覆盖（不把浏览器/记事本误判为游戏）。
   - `steam_to_installed_game(g: Game) -> ...`（返回你 `shortcuts.InstalledApp` 同字段结构或 Steam 卸载 `UninstallPlan`：kind=Steam `steam://uninstall/<appid>`，`needs_confirm = true` —— 用你 `shortcuts.blood` 真实存在的 `UninstallPlan` 类型或纯返回字符串与确认标志，避免与 `shortcuts` 私有类型冲突，写清返回类型并在 `blood check` 通过）。
3. **≥ 16 条测试**：多库 VDF 解析合并、appid 去重、UTF-8 游戏名、launch/uninstall URI、全屏游戏避让正反例（记事本/浏览器不误判、已知游戏命中）、与卸载匹配的 Steam URI 生成与 `needs_confirm=true`。
4. `blood check` ok、`blood test -k steam_dock` 全绿（全量 `blood test` 跑一次若不在 CPU 静默窗口——若收到 lead 新广播避让就跳全量，汇报模块测试数即可）。
5. 契约 `CONTRACT-S3C-STEAM.md`：给出在 `main.blood` 里接线 A-08 的精确片段：①启动时或每 60s 节流扫描 Steam 库（`Steam 游戏` 子菜单或 Dock 菜单里加入已安装 Steam 游戏项？注意别破坏「面板与工具」子菜单数量断言！建议把 Steam 游戏放到 **Dock 顶级新子菜单「游戏」或应用右键菜单**并在契约写明 comp_host 菜单 cmd 用 Hub 未用区段：`cmd = 360 + game_index`（Steam 子菜单单独 cmd 区段 360–459，避开 Hub 292–309 与 S3 电源 350–354！在契约写明 360–459 区段））；②`should_auto_hide_bar` 接入主循环全屏避让探测的位置（读 `main.blood` 现有 `autohide_probe`/`dock_covered` 或 smart auto-hide 分支给精确插入片段）；③仓库外临时副本 `blood check` 验证补丁可编译。commit 仅你的新文件，worker_done 简明回报。目标 30 分钟。
