# CONTRACT — S3c：PRD A-08 Steam 库 Dock 集成 + 全屏游戏避让 + Steam 卸载链接（`src/steam_dock.blood`）

> 工作树：`C:/Users/18225/orca/workspaces/Tidebar/s3-shortcuts`（分支 `TryWorld2026/s3-shortcuts`，已 `git merge main` 到 `89444bb`，含 S3/S3b 与 B6 `win/uninstall.cpp`；**commit `e074c7f7dc00a4a1f3c7dd962a8e37fadf460f9c`** 仅 1 文件 `src/steam_dock.blood`，936 行，未 push/未 merge）
> 单写者新文件：**仅 `src/steam_dock.blood`**（`namespace tidebar.steam_dock`，纯模型；只有一个磁盘扫描函数 `needs { std.sys.Fs }`，测试不碰盘）
> 复用：`tidebar.steam`（VDF/acf 解析、`SteamGame`、候选 exe/icon、`is_fullscreen_game`、`read_games`、`default_candidates`、`find_root`）与 `tidebar.shortcuts`（`InstalledApp` / `SteamApp` / `UninstallPlan` / `plan_uninstall` / `UN_STEAM`）
> 预留编号：**Dock 菜单「游戏」子菜单 `cmd = 360–459`（`360 + game_index`，最多 100 个游戏）**——避开 Hub `292–309`、S1/S5/S6 `310–312`、S4 `313`、S3 电源 `350–354`、以及应用菜单窗口切换 `300–331`；不改「面板与工具」子菜单，无数量断言风险。
> 不新增 `panel_id` / `surface`。

## 0. 交付验证

- `blood check` → `ok: check`
- `blood test -k steam_dock` → **18/18 全绿**（`picked=18 executed=18 passed=18 failed=0`；全为纯字符串/纯结构测试，不读真实用户盘）
- 仓库外干跑副本 `D:/18225/Temp/s3c-dry/repo`（当前 main + 本契约全套 `main.blood` / `bridge.blood` / `comp_host.cpp` 补丁）：`blood check` → `ok: check`；`blood build -o dist/tidebar.exe` → **`ok: built tidebar.main.main -> dist/tidebar.exe`**（exit 0，1,376,256 字节，只构建未启动；PE 导出表含 `tb_set_steam_games`）——补丁可直接合入。

## 1. `src/steam_dock.blood` 公共 API（`namespace tidebar.steam_dock`）

### 1.1 常量

| 常量 | 值 | 含义 |
|---|---|---|
| `CMD_STEAM_BASE` | `360` | Dock「游戏」子菜单首项 cmd；`cmd = 360 + index` |
| `CMD_STEAM_MAX` | `459` | 末项 cmd（共 100 项）；`360–459` 独占保留 |
| `MAX_MENU_GAMES` | `100` | 子菜单最多游戏数（`cmd 字段宽度`） |
| `SCAN_INTERVAL_MS` | `60000` | 磁盘扫描节流建议（60 s；禁止放进 draw/每帧） |

### 1.2 结构体

```blood
pub struct Game {
    appid: i32
    name: str
    install_dir: str   // ACF installdir（文件夹名）
    size_gb: i32       // 四舍五入 GB（size_gb_of）
    size_mb: i64       // 精确 MiB（去重/展示用）
    library_index: i32 // libraryfolders.vdf 库索引；-1 = 未列在 VDF apps 中 / legacy VDF
}
```

### 1.3 纯解析 / 转换 / URI

| 函数 | 说明 |
|---|---|
| `library_roots(libraryfolders_vdf: str) -> Vec<str>` | VDF 库根路径（反斜杠归一化）；支持现代/legacy 格式 |
| `merge_games(libraryfolders_vdf: str, appmanifests: Vec<str>) -> Vec<Game>` | 解析全部 `appmanifest_*.acf` 文本 → 按 `appid` 去重（**较大 `size_mb` 胜出，相等保留先出现**）→ 按名称大小写不敏感升序（同名按 appid）；`library_index` 由 VDF `apps` 块得出，未列出 → -1；坏输入跳过 |
| `size_gb_of(size_mb: i64) -> i32` | `(size_mb + 512) / 1024`（0/负 → 0） |
| `game_from_steam(g: SteamGame, library_index: i32) -> Game` / `to_steam_game(g: Game) -> SteamGame` | 与 `tidebar.steam.SteamGame` 互转 |
| `launch_uri(appid) -> str` | `steam://rungameid/<appid>`（≤0 → `""`，复用 `steam.launch_url`） |
| `uninstall_uri(appid) -> str` | `steam://uninstall/<appid>`（≤0 → `""`） |
| `game_exe_candidates(lib_path, g) -> Vec<str>` | 复用 `steam.exe_candidates`（`<lib>\steamapps\common\<install_dir>\<install_dir>.exe` 等） |
| `game_icon_candidates(steam_root, lib_path, g) -> Vec<str>` | 复用 `steam.icon_candidates`（`appcache\librarycache\<appid>_icon.jpg` 等；避免全部显示 `steam.exe` 图标） |
| `normalize_exe(path) -> str` | 去引号/取 basename/小写/去 `.exe`（如 `"C:\...\CS2.EXE"` → `cs2`） |

### 1.4 全屏游戏 / 游戏避让（纯函数）

```blood
pub fn game_for_window(front_title: str, front_exe: str, games: Vec<Game>) -> i32   // 命中的 appid，0 = 非游戏
pub fn is_game_window(front_title: str, front_exe: str, games: Vec<Game>) -> bool
pub fn should_auto_hide_bar(front_title: str, front_exe: str, games: Vec<Game>, smart_hide: bool) -> bool
pub fn is_non_game_exe(stem: str) -> bool      // 浏览器/记事本/explorer/终端/steam/steamwebhelper…
pub fn game_like_stem(stem: str) -> bool       // cs2 / csgo / dota2 / valorant / game
```

判定顺序（`game_for_window`）：
1. `front_exe` 规范化后若属于非游戏 exe（`chrome/msedge/edge/firefox/brave/opera/vivaldi/iexplore/explorer/notepad/notepad++/steam/steamwebhelper/code/cmd/powershell/pwsh/windowsterminal/wt/taskmgr/regedit`）→ **立即 0**（即使标题含游戏名）。
2. `front_title` 带浏览器窗口后缀（` - google chrome` / ` - microsoft edge` / ` - mozilla firefox` / ` - brave` / ` - opera` / ` - vivaldi`）→ **立即 0**（`front_exe == ""` 时也防误判）。
3. 精确 VDF 派生 exe 名匹配：`front_exe` stem == `<install_dir>.exe` 或 `<name>.exe`（大小写不敏感）→ 该游戏 appid。
4. 标题匹配：标题规范化（trim + 折叠空白 + 小写）后等于或前缀命中某已装游戏的 `name` 或 `install_dir`，且**边界规则**：前缀后的下一字符必须是分隔符 `- : ( [ | / , . ! ? _` 或结束（可隔空格）——`Hades II` / `Playing Hades` / `dota 2 betamax` **不命中** `Hades` / `Dota 2`；`Hades - Main Menu` / `Hades(R)` / `Hades: …` 命中。
5. 启发式 stem：仅 `cs2/csgo/dota2/valorant`（`game` 无模糊匹配）且**必须能在已装游戏列表里找到 `name`/`install_dir` 对应项**（`cs2/csgo` ↔ `counter-strike`/`install_dir` 含 `cs2`/`csgo`；`dota2` ↔ `dota`；`valorant` ↔ `valorant`）；库为空或标题无关 → 0（`game.exe` + 任意标题恒 0，除非标题/exe 名字精确命中已装游戏）。
- 普通窗口（记事本、浏览器、资源管理器、任意无关 exe/标题）恒为 0；`steam.exe` 自身永不算游戏。
- `is_game_window(...) = game_for_window(...) != 0`。
- `should_auto_hide_bar(..., smart_hide)`：`smart_hide == false` → 恒 false；否则 = `is_game_window(...)`。宿主在 `auto_hide == 1`（smart）时把它与几何探测 `dock_covered()` 做 OR（`dock_covered()` 仍负责 95% 全屏/最大化几何判定；本函数补充「前台是已识别游戏」信号；`auto_hide == 0` never / `2` always 原逻辑不变）。

### 1.5 卸载匹配对接（复用 `tidebar.shortcuts`）

```blood
pub fn to_steam_app(g: Game) -> tidebar.shortcuts.SteamApp
pub fn steam_apps(games: Vec<Game>) -> Vec<tidebar.shortcuts.SteamApp>
pub fn steam_uninstall_plan(g: Game) -> tidebar.shortcuts.UninstallPlan
```
- `steam_apps(games)` 直接喂给现有 `tidebar.shortcuts.plan_uninstall(app_name, source_icon_dir, installed_apps, steam_apps)`：规范化名（含版本剥离如 `Hades 1.0.0`）命中已装 Steam 游戏 → `kind = UN_STEAM`、`target = steam://uninstall/<appid>`、`confirm_text = Steam 条目名`、`needs_confirm = true`、`ambiguous = false`、`steam_appid = appid`、`matched_index = -1`；未命中回退 `UN_SETTINGS`。
- `steam_uninstall_plan(g)` 直接给出同形状计划（`appid <= 0` → `UN_NONE` / 空 target / `needs_confirm = false`）。
- **不把 Game 转成 `InstalledApp`**（`InstalledApp` 的 `uninstall_string` 会被 matcher 当成 `UN_UNINSTALLER` 走 `CreateProcessW`，而 Steam URI 应由 `open_target` 打开）；统一走 `SteamApp` 列表或 `steam_uninstall_plan`。永不自动执行。

### 1.6 Dock「游戏」子菜单数据

```blood
pub fn menu_cmd(index: i32) -> i32                      // 360 + index（index 0..99），越界 → 0
pub fn appid_for_cmd(cmd: i32, games: Vec<Game>) -> i32 // 越界/无该项 → 0
pub fn menu_names_text(games: Vec<Game>) -> str         // '\n' 分隔，每游戏一行（≤100），空名回退 install_dir，内部换行→空格
```
- `menu_names_text` 行序即 `cmd = 360 + 行号`；供 `tb_set_steam_games` 推给 `comp_host` 生成菜单标签。

### 1.7 磁盘扫描（唯一碰盘函数）

```blood
pub fn split_roots(text: str) -> Vec<str>   // ";" "," "\n" "\r" 分隔、trim、去空
pub fn scan_installed_games(extra_roots_text: str) -> Vec<Game> needs { std.sys.Fs }
```
- 根列表 = `split_roots(extra_roots_text)` + `steam.default_candidates("")`（`C:\Program Files (x86)\Steam`、`C:\Steam`）；`steam.find_root(roots)` 取首个存在者；`read_library_paths` → 每个 `<lib>\steamapps` 用 `std.sys.Fs.list` 枚举 `appmanifest_*.acf` → `read_text` → `parse_acf` → 去重排序。
- 找不到 Steam → 空 `Vec`。**调用处 `needs` 需含 `std.sys.Fs`**（`run_app` 已有）；不在 draw/每帧调用；60 s 节流。
- `std.sys.Fs.list` 在 Blood 标准库可用（`steam.read_games` 已用同款），无需新增 C++ 目录枚举函数。

## 2. 接线补丁（当前 `main` @ `89444bb` 锚点；S3 补丁如已应用则按文本锚点插入，不冲突）

> 已实测：隔离副本贴入 §2.1–§2.4 后 `blood check` → `ok: check`（见 §0；`blood build` 结果见状态文件）。全部补丁**不改现有行为**，仅新增。

### 2.1 `src/bridge.blood`：`extern service Win` 增加 1 行（`fn menu(...)` 附近）

```blood
    // S3c (A-08): Dock "游戏" submenu labels (UTF-8, '\n'-separated, max 100); returns count.
    fn set_steam_games(ptr_addr: u64, byte_len: u64) -> i32 = "tb_set_steam_games";
```

### 2.2 `win/comp_host.cpp`（3 处，共 ~35 行）

**(a) 全局（`int g_menu_state[23] = ...;` 之后）**：
```cpp
// S3c (A-08): Dock "游戏" submenu labels pushed from Blood (UTF-8 '\n'-separated, max 100).
std::wstring g_steam_names[100];
int g_steam_count = 0;
```

**(b) 导出（`tb_menu` 函数之前，`extern "C"` 内）**：
```cpp
// S3c (A-08): replace the Dock "游戏" submenu labels (UTF-8, '\n'-separated, max 100 games).
// Line i maps to menu cmd 360 + i. Pure memory copy; never launches anything.
__declspec(dllexport) int32_t tb_set_steam_games(const uint8_t* data, size_t len) {
    g_steam_count = 0;
    if (!data || len == 0) return 0;
    const int need = MultiByteToWideChar(CP_UTF8, 0, reinterpret_cast<const char*>(data), static_cast<int>(len), nullptr, 0);
    if (need <= 0) return 0;
    std::wstring all(static_cast<size_t>(need), L'\0');
    MultiByteToWideChar(CP_UTF8, 0, reinterpret_cast<const char*>(data), static_cast<int>(len), all.data(), need);
    size_t pos = 0;
    while (g_steam_count < 100) {
        const size_t nl = all.find(L'\n', pos);
        if (nl == std::wstring::npos) {
            g_steam_names[g_steam_count++] = all.substr(pos);
            break;
        }
        g_steam_names[g_steam_count++] = all.substr(pos, nl - pos);
        pos = nl + 1;
    }
    return g_steam_count;
}
```

**(c) `tb_menu` kind==0：在 `AppendMenuW(m, MF_STRING, 160, L"打开设置文件夹");` 之前插入**（不进「面板与工具」子菜单）：
```cpp
        // S3c (A-08): Steam games submenu — cmd = 360 + index (range 360..459), disjoint
        // from Hub 292..313, S3 power 350..354 and the 300..331 window-switch ids.
        if (g_steam_count > 0) {
            HMENU msg = CreatePopupMenu();
            const int lim = g_steam_count > 100 ? 100 : g_steam_count;
            for (int i = 0; i < lim; ++i) {
                std::wstring lb = g_steam_names[i];
                if (lb.size() > 44) lb = lb.substr(0, 43) + L"…";
                AppendMenuW(msg, MF_STRING, 360 + i, lb.c_str());
            }
            AppendMenuW(m, MF_POPUP | MF_STRING, reinterpret_cast<UINT_PTR>(msg), L"游戏");
        }
```

### 2.3 `src/main.blood`：状态变量（`run_app` 内，`// Auto-hide state machine (A-09).` 的 `let hide_p = ...` 之后）

```blood
    // A-08 (S3c): Steam games cache + foreground probe for fullscreen-game avoidance.
    let sd_games: Vec<tidebar.steam_dock.Game> = Vec.new()
    let sd_scan_ms: i32 = tidebar.steam_dock.SCAN_INTERVAL_MS
    let sd_fg_ms: i32 = 400
    let sd_fg_title = ""
```

### 2.4 `src/main.blood`：主循环扫描 + 前台探测 + 自动隐藏接入（`// ---- auto-hide (A-09): never / smart (maximized window covers the dock) / always ----` 之前插入；`mode_hides` 行替换）

插入块：
```blood
        // ---- A-08 (S3c): Steam library scan (60 s throttle) + foreground title probe ----
        sd_scan_ms += dt_ms
        if sd_scan_ms >= tidebar.steam_dock.SCAN_INTERVAL_MS {
            sd_scan_ms = 0
            sd_games = tidebar.steam_dock.scan_installed_games("")
            let sd_names = tidebar.steam_dock.menu_names_text(sd_games)
            let sd_names_cs = std.ffi.CStr.from_str(sd_names) catch { std.Malformed {} => c"" }
            let _ = tidebar.bridge.Win.set_steam_games(sd_names_cs.as_ptr(), sd_names_cs.len())
        }
        sd_fg_ms += dt_ms
        if sd_fg_ms >= 400 {
            sd_fg_ms = 0
            let sd_sw = tidebar.bridge_sw.Native.scan()
            if sd_sw > 0 {
                let sd_buf = std.bytes.Bytes.zeroed(512)
                let sd_k = tidebar.bridge_sw.Native.title_text(0, mut sd_buf)
                sd_fg_title = if sd_k > 0 { std.text.from_utf8_lossy(sd_buf.view_range(0, sd_k.to_u64())) } else { "".clone() }
            } else {
                sd_fg_title = "".clone()
            }
        }
        let sd_game_hide = tidebar.steam_dock.should_auto_hide_bar(sd_fg_title, "", sd_games, auto_hide == 1)
```
把原：
```blood
        let mode_hides = auto_hide == 2 || (auto_hide == 1 && tidebar.bridge.Win.dock_covered() != 0)
```
改为：
```blood
        let mode_hides = auto_hide == 2 || (auto_hide == 1 && (tidebar.bridge.Win.dock_covered() != 0 || sd_game_hide))
```
> 说明：`front_exe` 目前传 `""`（现有桥只有 `bridge_sw.title_text(0)` 前景标题；标题匹配覆盖绝大多数游戏窗口）；将来若新增前景 exe 导出（如 `tb_sw_exe(0)`），把 `""` 换成它即可，判定函数已完整支持 exe。`run_app` 的 `needs` 已含 `std.sys.Fs`、`tidebar.bridge_sw.Native`、`tidebar.bridge.Win`、`tidebar.bridge_launcher.Native`、`std.mem.Arena`，**无需新增 needs/provide**。

### 2.5 `src/main.blood`：Dock 菜单 `cmd 360–459` 处理（`} else if cmd == 160 {` 之前插入；若已接入 S3 电源 `cmd 350–354` 分支，则放在其后）

```blood
                    } else if cmd >= tidebar.steam_dock.CMD_STEAM_BASE && cmd <= tidebar.steam_dock.CMD_STEAM_MAX {
                        // S3c (A-08): Dock "游戏" submenu — launch steam://rungameid/<appid>.
                        let sd_aid = tidebar.steam_dock.appid_for_cmd(cmd, sd_games)
                        if sd_aid > 0 {
                            let sd_uri = tidebar.steam_dock.launch_uri(sd_aid)
                            let sd_cs = std.ffi.CStr.from_str(sd_uri) catch { std.Malformed {} => c"" }
                            let _ = tidebar.bridge_launcher.Native.open_target(sd_cs.as_ptr(), sd_cs.len())
                        }
                        repaint = true
                    } else if cmd == 160 {
```
（`sd_games` 为 `run_app` 局部变量，同一作用域可取。）

### 2.6 卸载接线（B6 `win/uninstall.cpp` + S3 匹配器 + 本次 Steam 列表）

在 B6 契约 §5 的组装 `uninst_apps` 之后，把 Steam 列表一并传入：
```blood
let sd_steam_apps = tidebar.steam_dock.steam_apps(sd_games)
let plan = tidebar.shortcuts.plan_uninstall(app_name, source_icon_dir, uninst_apps, sd_steam_apps)
if plan.kind == tidebar.shortcuts.UN_STEAM {
    // confirm_text 为 Steam 正式名（如 "Dota 2"）；确认后由浏览器/Steam 打开卸载 URI
    let msg = "确认卸载 ${plan.confirm_text}？"
    if tidebar.bridge_power.confirm_text(msg) != 0 {
        let ucs = std.ffi.CStr.from_str(plan.target) catch { std.Malformed {} => c"" }
        let _ = tidebar.bridge_launcher.Native.open_target(ucs.as_ptr(), ucs.len())
    }
} else if plan.kind == tidebar.shortcuts.UN_UNINSTALLER {
    let msg = "确认卸载 ${plan.confirm_text}？"
    if tidebar.bridge_power.confirm_text(msg) != 0 {
        let _ = tidebar.bridge_power.uninstall_run(plan.target)
    }
} else if plan.kind == tidebar.shortcuts.UN_SETTINGS {
    let ucs = std.ffi.CStr.from_str(plan.target) catch { std.Malformed {} => c"" }
    let _ = tidebar.bridge_launcher.Native.open_target(ucs.as_ptr(), ucs.len())
}
```
- 直接对单个游戏给出计划：`let p = tidebar.steam_dock.steam_uninstall_plan(g)`（`kind = UN_STEAM`、`needs_confirm = true`）。
- 图标/名称关联：`let aid = tidebar.steam_dock.game_for_window(title, exe, sd_games)` → 在 `sd_games` 中按 `appid` 取 `name`，图标候选用 `tidebar.steam_dock.game_icon_candidates(steam_root, lib_root, g)`（`lib_root` 用 `tidebar.steam.read_library_paths(root)` / `library_roots(vdf)`）。

## 3. 测试清单（18 条 `test "steam_dock …"`）

1. 多库 VDF 库根解析（现代 + legacy）
2. 多库合并 + `library_index` + UTF-8 名称 + 排序
3. `appid` 去重保留较大 size（相等保留先出现）
4. 空/坏 VDF 与坏 acf 容错、legacy VDF → `library_index = -1`
5. `launch_uri` / `uninstall_uri` 及非法 appid
6. `size_gb_of`、`game_from_steam`/`to_steam_game`、exe/icon 候选路径
7. 标题匹配已装游戏（精确/前缀分隔符/大小写/空白）
8. exe 名与启发式 stem 匹配（`Hades.exe`、`cs2.exe`、`dota2.exe`、`valorant.exe`、引号路径）
9. 标题边界拒绝未安装续作（`Hades II`、`Playing Hades`、`dota 2 betamax`）
10. 浏览器/记事本/explorer/steam/终端/VS Code 永不误判
11. 启发式 stem 必须有已装游戏匹配（空库/无关标题 → 0；`game.exe` 需标题命中）
12. `should_auto_hide_bar` 正反例（`smart_hide=false` 恒 false）
13. UTF-8 游戏名（`哈迪斯`）标题与 exe 匹配、续作拒绝
14. `steam_uninstall_plan`：`UN_STEAM` + `steam://uninstall/<id>` + `needs_confirm=true`；非法 → `UN_NONE`
15. `tidebar.shortcuts.plan_uninstall(..., steam_apps(games))` 命中：`Dota 2`、版本剥离 `Hades 1.0.0`、未知回退 `UN_SETTINGS`
16. 菜单 cmd 区间 `360–459`（与 292–313 / 350–354 互斥）+ `appid_for_cmd` 越界
17. `menu_names_text` 每游戏一行（嵌入换行→空格、空名回退 install_dir、空列表）
18. `split_roots` 与 `normalize_exe` / `is_non_game_exe`
