# S3c — PRD A-08 Steam 库 Dock 集成 + 全屏游戏避让 + Steam 卸载链接

工作树：`C:/Users/18225/orca/workspaces/Tidebar/s3-shortcuts`（分支 `TryWorld2026/s3-shortcuts`，已 `git merge main` 到 `89444bb`）
单写者新文件：`src/steam_dock.blood`（`namespace tidebar.steam_dock`，纯模型 + 1 个 `needs { std.sys.Fs }` 扫描包装；测试不碰盘）
契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-S3C-STEAM.md`

## 状态：实现与验证全部完成（2026-12-29 03:21）— commit `e074c7f7dc00a4a1f3c7dd962a8e37fadf460f9c`

提交：`e074c7f`（分支 `TryWorld2026/s3-shortcuts`，基于已 `git merge main` 的 `89444bb`；仅 1 文件 `src/steam_dock.blood`，936 行；未 push、未 merge main）。干跑副本 `D:/18225/Temp/s3c-dry/` 未提交。

### 交付 API 摘要
- `Game { appid, name, install_dir, size_gb, size_mb, library_index }`
- 纯解析：`library_roots(vdf)`、`merge_games(vdf, manifests)`（appid 去重保留较大 size；VDF apps → library_index；名称排序）、`size_gb_of`、`game_from_steam` / `to_steam_game`
- URI / 路径：`launch_uri`（`steam://rungameid/<id>`）、`uninstall_uri`（`steam://uninstall/<id>`）、`game_exe_candidates`、`game_icon_candidates`（复用 `steam.*`）
- 游戏避让：`game_for_window` / `is_game_window` / `should_auto_hide_bar(front_title, front_exe, games, smart_hide)`；`is_non_game_exe`（浏览器/记事本/explorer/steam/终端/VS Code…）、`game_like_stem`（cs2/csgo/dota2/valorant/game）；标题边界规则拒绝 `Hades II` / `Playing Hades`；启发式仅在有已装游戏匹配时生效
- 卸载对接：`to_steam_app` / `steam_apps(games)` 喂给 `tidebar.shortcuts.plan_uninstall(..., steam_apps)`（→ `UN_STEAM` + `steam://uninstall/<id>` + `needs_confirm=true`）；`steam_uninstall_plan(g)` 直接给出计划；不转 `InstalledApp`（避免误走 `UN_UNINSTALLER`）
- Dock「游戏」子菜单：`CMD_STEAM_BASE=360`、`CMD_STEAM_MAX=459`、`MAX_MENU_GAMES=100`、`menu_cmd`、`appid_for_cmd`、`menu_names_text`（'\n' 分隔、≤100 行、空名回退 install_dir）
- 磁盘扫描：`split_roots`、`scan_installed_games(extra_roots_text)`（`std.sys.Fs`；`find_root` → `read_library_paths` → `Fs.list` `appmanifest_*.acf` → `parse_acf`；找不到 Steam 返回空）；测试不调用

### 验证
- [x] 仓库 `blood check` → `ok: check`
- [x] 仓库 `blood test -k steam_dock` → `listed=0 picked=18 executed=18 passed=18 failed=0 skipped=0 refused=0`
- [x] 仓库外干跑副本 `D:/18225/Temp/s3c-dry/repo`（当前 main + 全套 `bridge.blood`/`main.blood`/`comp_host.cpp` 补丁）：`blood check` → `ok: check`
- [x] 干跑副本 `blood build -o dist/tidebar.exe` → **`ok: built tidebar.main.main -> dist/tidebar.exe`**（03:20，exit 0，1,376,256 字节；只构建，未启动 exe）；PE 导出表含 `tb_set_steam_games` —— 证明 `comp_host.cpp` 补丁 + `bridge.blood` 新增声明 + `main.blood` 补丁整体可编译链接

### 备注
- `cmd 360–459` 独占（避开 Hub 292–313、S3 电源 350–354、窗口切换 300–331）；「面板与工具」子菜单不变，无数量断言风险。
- 全屏避让接入点：主循环 `auto-hide (A-09)` 前的 60s 扫描 + 400ms 前景标题探测（`bridge_sw.scan()` + `title_text(0)`）→ `should_auto_hide_bar(..., auto_hide == 1)` → `mode_hides` 与 `dock_covered()` 做 OR；`front_exe` 目前传 `""`（无前景 exe 导出，标题匹配已覆盖），后续可替换。
- `run_app` 现有 `needs` 已含 `std.sys.Fs` / `tidebar.bridge_sw.Native` / `tidebar.bridge.Win` / `tidebar.bridge_launcher.Native` / `std.mem.Arena`，**无需新增 provide/needs**。
