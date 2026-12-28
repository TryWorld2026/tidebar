# CONTRACT — S3 搜索词义快捷 / 电源确认模型 / 安全卸载匹配（`src/shortcuts.blood`）

> ## ⚠️ S3b 更新：power.cpp / power_bridge 已直接交付，契约接线以本节为准
>
> **状态（2026-12-29 03:09，commit `c1eb82dc9c73ad8cf4514045260f91240e3a70bc`）**：`win/power.cpp`、`src/power_bridge.blood`、`tools/probe_power.py` 已由 S3 正式落地进仓库（本分支，见 `status/s3b-power-cpp.md`）。**integrator 不要再手工抄写 C++ 或 `power_bridge.blood`**；原 §2.1/§2.2 代码块仅作历史参考，以本节为准。
>
> ### S3b 已交付文件
> - `win/power.cpp`（纯 C ABI `tb_pw_*`，自包含，不 include `native.h`，不依赖 WinRT）
> - `src/power_bridge.blood`（`namespace tidebar.bridge_power`，`extern service Native`）
> - `tools/probe_power.py`（安全自检：`--selftest` 只读 + `--bad-kind` 仅 `tb_pw_power(9999)`；**15/15 checks passed**，`power_link_ok` / `bad_kind_ok`）
> - `src/shortcuts.blood` 追加纯适配 `app_from_registry(name, display_icon, uninstall_cmd, install_location) -> InstalledApp`（B6 卸载行 → 匹配器输入；旧测试不变，新增 1 条测试）
>
> ### integrator 现在只需要做 3 件事
> 1. **`package.blood`**：`c_sources` 末尾追加 `"win/power.cpp"`：
>    ```blood
>    "win/notify_host.cpp", "win/power.cpp"]
>    ```
>    （`user32` / `shell32` / `advapi32` / `powrprof` 均已在 `libs`，无需新增。）
> 2. **`src/main.blood` `main()`**：在 `provide { tidebar.bridge_notify.Native } { ... }` 内再包一层（原 §3.1）：
>    ```blood
>    provide { tidebar.bridge_notify.Native } {
>        provide { tidebar.bridge_power.Native } {
>            return run_app()
>        }
>    }
>    ```
> 3. **`src/main.blood` `run_app()`**：`needs { ... }` 末尾追加 `, tidebar.bridge_power.Native`（原 §3.2）。
>
> ### `win/power.cpp` 最终导出签名（全部 `extern "C"` + `__declspec(dllexport)`，纯 C ABI）
> | 导出 | 签名 | 语义 |
> |---|---|---|
> | `tb_pw_supported` | `int32_t tb_pw_supported(int32_t kind)` | 只读能力查询：kind 1..5 → 1，其余 → 0；不执行任何动作。 |
> | `tb_pw_battery_pct` | `int32_t tb_pw_battery_pct(void)` | 只读电池百分比（`GetSystemPowerStatus`）：0..100；未知/无电池（台式机）→ -1。 |
> | `tb_pw_confirm_text` | `int32_t tb_pw_confirm_text(uint64_t ptr_addr, uint64_t len)` | UTF-8 文本 → `MessageBoxW`（OK/Cancel，`MB_DEFBUTTON2` 默认取消，`MB_ICONWARNING`）；1=确定，0=取消/空/过长/异常。 |
> | `tb_pw_power` | `int32_t tb_pw_power(int32_t kind)` | 执行**已确认**动作：1 锁屏 `LockWorkStation()`；2 睡眠 `SetSuspendState(FALSE,FALSE,FALSE)`；3 重启 / 4 关机 / 5 注销（先启用 `SeShutdownPrivilege` 再 `ExitWindowsEx`）。**越界 kind 在函数第一行 `return 0`，零 OS 调用**（已被探针验证 `tb_pw_power(9999)==0`）。 |
> | `tb_pw_uninstall_run` | `int32_t tb_pw_uninstall_run(uint64_t ptr_addr, uint64_t len)` | 执行**已确认**的注册表 `UninstallString`：`CreateProcessW`（不经 `cmd.exe`）；1=已启动，0=空/过长/失败。 |
>
> ### `src/power_bridge.blood` 最终包装（`namespace tidebar.bridge_power`）
> - `extern service Native`：`supported(kind) → tb_pw_supported`、`battery_pct() → tb_pw_battery_pct`、`confirm_text(ptr, len) → tb_pw_confirm_text`、`power_do(kind) → tb_pw_power`、`uninstall_run(ptr, len) → tb_pw_uninstall_run`。
> - 包装函数（名字**与原契约 §3/§7 `main.blood` 补丁完全一致**）：`power_supported(kind)`、`battery_pct()`、`confirm_text(text)`、`power_do(kind)`、`uninstall_run(cmd)`。
>
> ### 原契约补丁是否仍适用
> - **原 §3.1–§3.6 `main.blood` 全套补丁保持不变**（`sm_activate` 用 `tidebar.bridge_power.confirm_text(...)` / `.power_do(pk)`；cmd 350–354 相同；`append_to_results` 4 处相同）。
> - **原 §4 `panel_start` 可选视觉补丁保持不变**；**原 §5 `win/comp_host.cpp` Dock「电源」子菜单（cmd 350–354）保持不变**；**原 §6 `ConfirmState` 非阻塞备选片段保持不变**。
> - 原 §2.1/§2.2 示例实现已被实际文件取代（`tb_confirm_text → tb_pw_confirm_text`、`tb_power_do → tb_pw_power`、`tb_uninstall_run → tb_pw_uninstall_run`，并新增 `tb_pw_supported` / `tb_pw_battery_pct`）；**不要照抄旧 §2**。
> - 原 §7 Wave B 卸载接线以 B6 实际接口为准，见下。
>
> ### B6 `win/uninstall.cpp` → S3 匹配器 输入映射（B6 合入后接线）
> B6 交付 `tidebar.bridge_uninst`（`refresh()` 返回条数；`app_name(i)` / `icon(i)` / `uninstall_cmd(i)` / `install_location(i)` 取 UTF-8 字段）。字段与 S3 `InstalledApp` 一一对应（`name / display_icon / uninstall_string / install_location`），**无需改匹配器**；用 S3b 新增的纯适配 `app_from_registry` 组装：
> ```blood
> let cnt = tidebar.bridge_uninst.Native.refresh()   // 只读枚举 ~15–47 ms；别放每帧
> let uninst_apps: Vec<tidebar.shortcuts.InstalledApp> = Vec.new()
> let ui: i32 = 0
> while ui < cnt {
>     uninst_apps.push(tidebar.shortcuts.app_from_registry(
>         tidebar.bridge_uninst.app_name(ui),
>         tidebar.bridge_uninst.icon(ui),
>         tidebar.bridge_uninst.uninstall_cmd(ui),
>         tidebar.bridge_uninst.install_location(ui)))
>     ui += 1
> }
> ```
> 匹配与确认（同 B6 契约 §5）：`let plan = tidebar.shortcuts.plan_uninstall(app_name, source_icon_dir, uninst_apps, steam_apps)`；
> - `UN_UNINSTALLER` → `confirm_text("确认卸载 ${plan.confirm_text}？")` != 0 → `bridge_power.uninstall_run(plan.target)`；
> - `UN_STEAM` → 确认后 `bridge_launcher.open_target(plan.target)`；
> - `UN_SETTINGS` → 直接 `bridge_launcher.open_target(plan.target)`（`ms-settings:appsfeatures`，无需确认）；
> - `UN_NONE` / `ambiguous` → 不执行、必要时提示已回退设置页。
> `source_icon_dir` 可用 `tidebar.shortcuts.dir_of(tidebar.bridge_launcher.app_exe(app_index))` 或传 `""`（唯一规范化名匹配）。永不自动执行。
>
> ### S3b 验证记录
> - `python tools/probe_power.py` → **15/15 checks passed**（`power_link_ok`、`battery_pct=98`、`power_9999_zero=0`、`bad_kind_ok`）；只调用只读函数 + `tb_pw_power(9999)`，从不传 1..5。
> - 仓库 `blood check` → `ok: check`；`blood test -k shortcuts` → `28 picked / 28 passed`（见 `status/s3b-power-cpp.md`）。
> - 仓库外临时副本 `D:/18225/Temp/s3b-dry/repo`（当前 main + 全套补丁 + `win/power.cpp`）：`blood check` → `ok: check`；`blood build -o dist/tidebar.exe` → **`ok: built tidebar.main.main -> dist/tidebar.exe`**（exit 0，1,305,600 字节，只构建未启动；PE 导出表含 5 个 `tb_pw_*` 符号）——证明 `win/power.cpp` 在现有 `package.blood` libs 下可编译链接，integrator 合并几乎零风险。

> 工作树：`C:/Users/18225/orca/workspaces/Tidebar/s3-shortcuts`，分支 `TryWorld2026/s3-shortcuts`
> 基线：`main` @ `7886c88`；**commit `a481bb1206970753b8489c4817a1194c384c52fd`**（仅 1 文件 `src/shortcuts.blood`，1544 行；未 push、未 merge main）
> PRD 行：`B-02`（搜索聚合剩余源）、blood-bar / Smooth 行为规格（`timer 10`、`focus 25`、`yt/gh/wiki/maps`、电源动作菜单、安全卸载匹配）
> 单写者新文件：**仅 `src/shortcuts.blood`**（`namespace tidebar.shortcuts`，纯逻辑，无 `needs`/extern，绝不执行任何系统动作）
> 预留编号：本模块**不新增** `panel_id` / `surface`；Dock 菜单建议 `cmd = 350–354`（见 §5 为何不是 305–307）

## 0. 交付验证

- `blood check` → `ok: check`
- `blood test -k shortcuts` → `26 picked / 26 passed`（本模块 25 条 `test "shortcuts …"` + `hotkeys.blood` 中 1 条名字含 shortcuts 的表测试；见 `status/s3-shortcuts.md`）
- 全量 `blood test` → `picked=507 executed=507 passed=507 failed=0 skipped=0 refused=0`（2026-12-29 02:53，见 `status/s3-shortcuts.md`）
- **接线补丁已在本工作树外的隔离副本上实测**：`C:/Users/18225/AppData/Roaming/orca/chat-scratch/7861d0efe00151bd9d7ccee814ef62f0/s3-verify` 中按 §1–§6 贴入补丁后 `blood check` → `ok: check`（含新增 `src/power_bridge.blood`、`main.blood` 全部改动与 `panel_start` 可选视觉补丁）。
- ~~`win/power.cpp` 已用 `clang-22 … -fsyntax-only` 语法检查通过；未在本机 `blood build`~~ → **S3b 已正式落地 `win/power.cpp` / `src/power_bridge.blood` 并通过 `python tools/probe_power.py`（15/15，真实链接 + 安全自检）与仓库外干跑 `blood build`（见顶部 S3b 节与 `status/s3b-power-cpp.md`）**。注意：用 `<powrprof.h>` 显式引入 `SetSuspendState`，特权名用宽字面量 `L"SeShutdownPrivilege"`（不依赖 `UNICODE` 宏）。

## 1. `src/shortcuts.blood` 公共 API（`namespace tidebar.shortcuts`）

### 1.1 结果 kind 常量（`SearchResult.kind`，与 `search.KIND_*` 不冲突，沿用 8..12）

| 常量 | 值 | 标题 | subtitle | `value` 编码 |
|---|---|---|---|---|
| `KIND_TIMER` | 8 | `启动倒计时 10 分钟` / `启动倒计时 1 分 30 秒` / `启动倒计时 90 分钟` / `启动倒计时 1 小时` | `Timer` | 十进制**秒数**（如 `"600"`、`"5400"`） |
| `KIND_FOCUS` | 9 | `开始专注 25 分钟` | `Focus` | 十进制**分钟数**（如 `"25"`） |
| `KIND_WEB` | 10 | `<引擎> 搜索：<词>`（如 `YouTube 搜索：咖啡`、`Google 地图 搜索：上海外滩`） | `网页搜索（浏览器打开）` | 完整 `https://…` URL |
| `KIND_POWER` | 11 | 动作正式名（`锁定屏幕`/`睡眠`/`重启`/`关机`/`注销`） | `电源动作`（锁屏）或 `电源动作 · 需二次确认` | 十进制 `PowerAction.kind` 1..5 |
| `KIND_TIP` | 12 | `格式示例：timer 10（分钟）` 等提示 | `快捷指令` | `""` |

- 可执行行 `score = 1000000`；`KIND_TIP` `score = 0`。
- 因 `panel_start.is_special_row()` 只排除 `KIND_APPS`/`KIND_QUERY`，**新 kind 自动进入特殊结果区**（`special_count` / `special_at` 无需修改）。已有测试 `shortcuts append_to_results…` 直接断言了 `panel_start.special_count / special_at / app_query`。
- 可选视觉补丁（`panel_start.kind_label` / `special_glyph`）见 §4，让右栏显示 `计时/专注/网页/电源/提示` 与图标 `◷ ◎ ↗ ⏻ ?`。

### 1.2 查询解析

```blood
pub fn parse(raw: str) -> Vec<tidebar.search.SearchResult>
pub fn append_to_results(query: str, res: Vec<tidebar.search.SearchResult>) -> Vec<tidebar.search.SearchResult>
pub fn parse_duration_seconds(raw: str) -> Option<i64>
pub fn format_span(secs: i64) -> str
pub fn url_encode(s: str) -> str
pub fn value_i64(s: str) -> i64          // value 十进制文本 → i64（非法 → 0）
pub fn web_url(engine: i32, term: str) -> str
pub fn web_name(engine: i32) -> str
pub fn web_hint(engine: i32) -> str
```

- 关键词（大小写不敏感；ASCII 关键词要求词边界，中文无需空格）：
  - 计时：`timer`、`计时`、`计时器`。参数：`10`（默认分钟）、`5m`、`90s`、`1h 30m`、`1h30m`、`2 hr`、`1 hour`、`30 min`、`45 sec`、`1m 2s`；单位 `h/hr/hrs/hour/hours`、`m/min/mins/minute/minutes`、`s/sec/secs/second/seconds`；上限 86400s。`timer` / `timer -5` / `timer abc` / `timer 0` → **单条 `KIND_TIP`**（`格式示例：timer 10（分钟）`），不生成假动作。
  - 专注：`focus`、`专注`；无参数默认 25 分钟；范围 1..=180；非法 → `KIND_TIP`（`格式示例：focus 25（分钟）`）。
  - 网页：`yt`/`youtube` → `https://www.youtube.com/results?search_query=<enc>`；`gh`/`github` → `https://github.com/search?q=<enc>`；`wiki`/`wikipedia` → **`https://zh.wikipedia.org/w/index.php?search=<enc>`（固定中文维基）**；`maps` → `https://www.google.com/maps/search/?api=1&query=<enc>`；`b`/`bd`/`baidu` → `https://www.baidu.com/s?wd=<enc>`。缺词 → `KIND_TIP`（`格式示例：yt 关键词` 等）。**仅生成 URL，由用户点击/回车后宿主走 `open_target` 打开浏览器**（本地优先，符合 blood-bar 规则）；subtitle 明示「网页搜索（浏览器打开）」。
  - 电源：整词 `power` / `电源` / `电源菜单` → 5 条 `KIND_POWER`；`lock`/`锁屏`/`锁定`/`锁定屏幕`、`sleep`/`睡眠`/`休眠`、`restart`/`reboot`/`重启`/`重新启动`、`shutdown`/`shut down`/`关机`、`signout`/`sign out`/`logoff`/`log off`/`注销`/`注销用户` → 对应单条。
- `url_encode`：RFC 3986 unreserved `[A-Za-z0-9-_.~]` 原样，其余 UTF-8 字节转**大写** `%XX`；空格 `%20`；`"咖啡"` → `%E5%92%96%E5%95%A1`（18 字符，已测）。
- 非命令词（`chrome`、`微信`、`browser`、`timerx`、`power off`、空串等）→ **空 `Vec`**，正常应用搜索不受影响。
- `append_to_results(query, res)`：把 `parse(query)` 的行**前插**到 `panel_start.build` 的结果向量头部，原有行（含尾部 `KIND_QUERY` 占位行）顺序保留；`panel_start.app_query(query, res)` 仍按原始查询词给应用排序。无快捷命中时返回 `res` 的克隆，行为与未接线一致。

### 1.3 电源动作目录与确认状态机

```blood
pub const PW_LOCK: i32 = 1
pub const PW_SLEEP: i32 = 2
pub const PW_RESTART: i32 = 3
pub const PW_SHUTDOWN: i32 = 4
pub const PW_SIGNOUT: i32 = 5
pub const CONFIRM_TIMEOUT_MS: i64 = 5000

pub struct PowerAction { kind: i32, title: str, needs_confirm: bool, confirm_title: str,
                         shell_target: str, bridge_op: i32 }
pub fn power_action(kind: i32) -> PowerAction        // 非法 kind → 全零
pub fn power_menu_items() -> Vec<PowerAction>        // 5 项，顺序 锁屏/睡眠/重启/关机/注销
pub fn power_shell_target(kind: i32) -> str          // 惰性命令串，模块绝不执行
pub fn power_title(kind: i32) -> str
pub fn power_needs_confirm(kind: i32) -> bool
pub fn power_confirm_title(kind: i32) -> str
pub fn power_kind_of_word(word: str) -> i32          // 整词 → kind 或 0
pub fn power_result(kind: i32) -> tidebar.search.SearchResult

pub struct ConfirmState { pending_kind: i32, requested_ms: i64 }
pub fn confirm_idle() -> ConfirmState
pub fn request(kind: i32, now_ms: i64) -> ConfirmState   // 仅 1..=5 上膛，其余回 idle
pub fn confirm(mut cs: ConfirmState, now_ms: i64) -> i32 // 一次性消费；0 = 空闲/超时/时钟倒退
pub fn cancel(mut cs: ConfirmState)                      // 立即作废
pub fn is_pending(cs: ConfirmState) -> bool
pub fn pending_kind(cs: ConfirmState) -> i32
pub fn remaining_ms(cs: ConfirmState, now_ms: i64) -> i64 // 0..=5000
pub fn pending_title(cs: ConfirmState) -> str             // 确认框标题，如 "确认重启？"
```

| kind | title | needs_confirm | confirm_title | shell_target（惰性兜底） | bridge_op |
|---|---|---|---|---|---|
| 1 | 锁定屏幕 | **false**（一次执行） | 锁定屏幕 | `rundll32.exe user32.dll,LockWorkStation` | 1 |
| 2 | 睡眠 | **true** | `确认进入睡眠？` | `rundll32.exe powrprof.dll,SetSuspendState 0,1,0` | 2 |
| 3 | 重启 | **true** | `确认重启？` | `shutdown.exe /r /t 0` | 3 |
| 4 | 关机 | **true** | `确认关机？` | `shutdown.exe /s /t 0` | 4 |
| 5 | 注销 | **true** | `确认注销？` | `shutdown.exe /l` | 5 |

- 菜单里的「取消」= 关闭菜单（cmd 0）/ 确认框点取消（返回 0）/ `ConfirmState` 回 `0` 并清空，不产生动作。
- 超时语义：`confirm` 恰好 `now - requested_ms == 5000` 有效，`5001` 作废；`now < requested_ms` 作废；第二次 `confirm` 必回 0（一次性消费）。
- **本次接线（§3）采用原生 MessageBox 确认框**（最稳：无自绘面板、默认按钮为「取消」、Enter 不会误触，且无需改 `panel_start`/新增面板）；`ConfirmState` 供 integrator 想改成面板内非阻塞确认条时使用（片段见 §6）。两条路径都只调用 `win/power.cpp` 的 `tb_power_do` 执行。

### 1.4 安全卸载匹配（纯数据，永不自动执行）

```blood
pub const UN_NONE: i32 = 0        // 无计划（空查询）
pub const UN_SETTINGS: i32 = 1    // 兜底打开「安装的应用」设置页
pub const UN_UNINSTALLER: i32 = 2 // 调用条目自带卸载串（需确认）
pub const UN_STEAM: i32 = 3       // steam://uninstall/<appid>（需确认）
pub const SETTINGS_APPS_URI: str = "ms-settings:appsfeatures"

pub struct InstalledApp { name: str, display_icon: str, uninstall_string: str, install_location: str }
pub struct SteamApp { appid: i32, name: str }
pub struct UninstallPlan { kind: i32, target: str, confirm_text: str, needs_confirm: bool,
                           ambiguous: bool, matched_index: i32, steam_appid: i32 }

pub fn normalize_name(s: str) -> str
pub fn normalize_folder(p: str) -> str
pub fn dir_of(p: str) -> str
pub fn folder_shared(apps: Vec<InstalledApp>, folder: str) -> bool
pub fn plan_uninstall(app_name: str, source_icon_dir: str, apps: Vec<InstalledApp>,
                      steam_apps: Vec<SteamApp>) -> UninstallPlan
pub fn plan_uninstall_name(app_name: str, apps: Vec<InstalledApp>) -> UninstallPlan
pub fn plan_uninstall_by_folder(folder: str, apps: Vec<InstalledApp>) -> UninstallPlan
```

规则（Smooth「Uninstalling」行为规格自研，不抄代码）：

1. **名称规范化**（`normalize_name`）：小写 ASCII（保留中文）、折叠空白、循环剥离尾部版本/架构装饰：` v1.2.3` / ` 1.2.3` / `120.0.2210.91` / ` Version 1.0.0` / `(64-bit)` `(x86)` `(x64)` `(arm64)` `(32-bit)` `(64bit)` / `- x64` / `- 64-bit`；`7-Zip`、`Visual Studio 2022`、`v2`（整名即版本）保持不动。
2. **候选集合**：规范化后相等，或整词前缀关系（`git` ↔ `git bash`）。
   - 唯一候选 → `kind=2`，`target = uninstall_string`，`confirm_text = 条目正式名`（如查询 `Git Bash` 但注册表只有 `Git`，确认框显示 `Git`），`needs_confirm = true`。
   - **多个候选 → 歧义保护**：`kind=1`，`target = ms-settings:appsfeatures`，`ambiguous = true`，`matched_index = -1`，不自动选任何卸载器（如同时存在 `Git` 与 `Git Bash`）。
3. **图标目录证据**：调用方传入 `source_icon_dir`（用户触发卸载的图标所在目录；未知传 `""`）。与条目 `display_icon` 的 `dir_of` 均非空且不一致 → 不强匹配，回退 `kind=1` + `ambiguous = true`；一致或任一方缺失 → 按名称唯一匹配。
4. **共享目录**：`folder_shared(apps, folder)` 为 true（同目录 ≥2 个不同规范化名的条目）时该目录**不作匹配证据**；`plan_uninstall_by_folder` 对共享目录/同目录多条目返回 `kind=1` + `ambiguous = true`。同目录唯一条目 → `kind=2`。
5. **Steam**：无已装应用候选时按 `steam_apps` 精确规范化名匹配唯一项 → `kind=3`、`target = steam://uninstall/<appid>`、`confirm_text = Steam 条目名`、`needs_confirm = true`、`steam_appid = appid`；多个同名字段 → `kind=1` + `ambiguous = true`。已装应用匹配优先于 Steam。
6. **兜底**：无任何候选 / `uninstall_string` 为空 → `kind=1`（`ms-settings:appsfeatures`，`needs_confirm=false`，`ambiguous=false`）；`uninstall_string` 为空但已唯一匹配时 `confirm_text = 条目正式名`。空查询 → `kind=0`（`UN_NONE`）。
7. **绝不自动执行**：模块无 extern/无 `needs`，`plan_*` 只返回数据；`kind=2/3` 一律 `needs_confirm=true`，由宿主确认后才可调用 `tb_uninstall_run` / `open_target`。

## 2. 需要 integrator 新建的宿主桥（精确可粘贴）

> **历史参考**：`src/power_bridge.blood` 与 `win/power.cpp` 已由 S3b 正式交付到仓库（见顶部「⚠️ S3b 更新」）；integrator 无需手工创建本节文件，导出名以顶部 S3b 表（`tb_pw_*`）为准。

### 2.1 `src/power_bridge.blood`（新文件，约 30 行）

```blood
namespace tidebar.bridge_power

// PRD-ID: B-02 / D-03 (S3 power + uninstall host bridge)
// Thin FFI over win/power.cpp (plain C ABI). Every export is inert until the host calls
// it AFTER the user confirmed (tidebar.shortcuts.power_needs_confirm / ConfirmState or
// the native confirm_text dialog). Nothing runs on import.

extern service Native {
    // Generic destructive-action dialog (Win32 MessageBoxW, OK/Cancel, default = Cancel).
    // `text` is the UTF-8 confirm title, e.g. "确认重启？". 1 = OK, 0 = cancel/closed/error.
    fn confirm_text(ptr_addr: u64, byte_len: u64) -> i32 = "tb_confirm_text";
    // Executes an already-confirmed power action: 1 lock, 2 sleep, 3 restart, 4 shutdown,
    // 5 sign out. 1 = success, 0 = failure/invalid kind.
    fn power_do(kind: i32) -> i32 = "tb_power_do";
    // Runs an already-confirmed registry UninstallString via CreateProcessW. 1 = started.
    fn uninstall_run(ptr_addr: u64, byte_len: u64) -> i32 = "tb_uninstall_run";
}

pub fn confirm_text(text: str) -> i32 needs { Native, std.mem.Arena } {
    let cs = std.ffi.CStr.from_str(text) catch { std.Malformed {} => c"" }
    Native.confirm_text(cs.as_ptr(), cs.len())
}

pub fn power_do(kind: i32) -> i32 needs { Native } {
    Native.power_do(kind)
}

pub fn uninstall_run(cmd: str) -> i32 needs { Native, std.mem.Arena } {
    let cs = std.ffi.CStr.from_str(cmd) catch { std.Malformed {} => c"" }
    Native.uninstall_run(cs.as_ptr(), cs.len())
}
```

### 2.2 `win/power.cpp`（新文件；纯 Win32，无 WinRT；libs 无需改动）

```cpp
// win/power.cpp — S3: confirmed power actions + registry uninstaller launcher (plain Win32).
// Nothing here runs on load: every export is called by the host only AFTER the user
// confirmed (tidebar.bridge_power.confirm_text / ConfirmState). No WinRT, no extra deps:
// user32 / shell32 / advapi32 / powrprof are already in package.blood libs.
#include <windows.h>
#include <shellapi.h>
#include <powrprof.h>
#include <cstddef>
#include <cstdint>
#include <string>

namespace {

std::wstring from_utf8(const uint8_t* p, size_t n) {
    if (!p || n == 0) return {};
    const int need = MultiByteToWideChar(CP_UTF8, 0, reinterpret_cast<const char*>(p), static_cast<int>(n), nullptr, 0);
    if (need <= 0) return {};
    std::wstring w(static_cast<size_t>(need), L'\0');
    MultiByteToWideChar(CP_UTF8, 0, reinterpret_cast<const char*>(p), static_cast<int>(n), w.data(), need);
    return w;
}

} // namespace

extern "C" {

// Generic confirmation dialog for destructive actions (power, uninstall). OK/Cancel with
// Cancel as the default button so Enter never confirms by accident.
__declspec(dllexport) int32_t tb_confirm_text(uint64_t ptr_addr, uint64_t len) {
    try {
        const std::wstring text = from_utf8(reinterpret_cast<const uint8_t*>(static_cast<uintptr_t>(ptr_addr)),
                                            static_cast<size_t>(len));
        if (text.empty()) return 0;
        const int r = MessageBoxW(nullptr, text.c_str(), L"Tidebar",
                                  MB_OKCANCEL | MB_ICONWARNING | MB_DEFBUTTON2 | MB_SETFOREGROUND);
        return r == IDOK ? 1 : 0;
    } catch (...) {
        return 0;
    }
}

// Executes a power action the user has already confirmed.
// 1 = lock, 2 = sleep, 3 = restart, 4 = shutdown, 5 = sign out.
__declspec(dllexport) int32_t tb_power_do(int32_t kind) {
    try {
        if (kind == 1) return LockWorkStation() ? 1 : 0;
        if (kind == 2) {
            // hibernate=false, force=false, disable wake events=false -> modern standby/sleep.
            return SetSuspendState(FALSE, FALSE, FALSE) ? 1 : 0;
        }
        if (kind < 3 || kind > 5) return 0;
        HANDLE tok = nullptr;
        if (OpenProcessToken(GetCurrentProcess(), TOKEN_ADJUST_PRIVILEGES | TOKEN_QUERY, &tok)) {
            TOKEN_PRIVILEGES tp{};
            LUID luid{};
            if (LookupPrivilegeValueW(nullptr, L"SeShutdownPrivilege", &luid)) {
                tp.PrivilegeCount = 1;
                tp.Privileges[0].Luid = luid;
                tp.Privileges[0].Attributes = SE_PRIVILEGE_ENABLED;
                AdjustTokenPrivileges(tok, FALSE, &tp, sizeof(tp), nullptr, nullptr);
            }
            CloseHandle(tok);
        }
        UINT flags = EWX_FORCEIFHUNG;
        if (kind == 3) flags |= EWX_REBOOT;
        else if (kind == 4) flags |= EWX_POWEROFF;
        else flags |= EWX_LOGOFF;
        return ExitWindowsEx(flags, 0) ? 1 : 0;
    } catch (...) {
        return 0;
    }
}

// Runs a registry UninstallString (already confirmed by the user) via CreateProcessW.
__declspec(dllexport) int32_t tb_uninstall_run(uint64_t ptr_addr, uint64_t len) {
    try {
        std::wstring cmd = from_utf8(reinterpret_cast<const uint8_t*>(static_cast<uintptr_t>(ptr_addr)),
                                     static_cast<size_t>(len));
        if (cmd.empty()) return 0;
        STARTUPINFOW si{};
        si.cb = sizeof(si);
        PROCESS_INFORMATION pi{};
        if (!CreateProcessW(nullptr, cmd.data(), nullptr, nullptr, FALSE, 0, nullptr, nullptr, &si, &pi)) return 0;
        CloseHandle(pi.hThread);
        CloseHandle(pi.hProcess);
        return 1;
    } catch (...) {
        return 0;
    }
}

} // extern "C"
```

> 为什么不用 `ShellExecuteW` 直接跑 `power_shell_target`？`ShellExecuteW("open", lpFile)` 不解析参数（上面带空格的命令串不保证成功），且 `ExitWindowsEx` 需要提权 `SE_SHUTDOWN_NAME`、锁屏用 `LockWorkStation()` 更稳。`power_shell_target()` 仍保留为惰性兜底字符串（测试断言其内容），**推荐走 `tb_power_do(kind)`**。

### 2.3 `package.blood`：`c_sources` 追加 `"win/power.cpp"`

```blood
                "win/notify_host.cpp", "win/power.cpp"]
```

（`user32`/`shell32`/`advapi32`/`powrprof` 已在 `libs` 中，无需新增。）

## 3. `src/main.blood` 精确补丁（已隔离副本 `blood check` 通过）

> 行号基于 `7886c88`；合并其它 worker 后按代码片段定位即可。所有片段均自包含。

### 3.1 `main()` 顶层 `provide` 链（第 39–41 行）

把
```blood
                                                            provide { tidebar.bridge_notify.Native } {
                                                                return run_app()
                                                            }
```
改为
```blood
                                                            provide { tidebar.bridge_notify.Native } {
                                                                provide { tidebar.bridge_power.Native } {
                                                                    return run_app()
                                                                }
                                                            }
```

### 3.2 `run_app()` 的 `needs`（第 1073 行）：末尾追加 `, tidebar.bridge_power.Native`

把 `..., tidebar.bridge_notify.Native } {` 改为 `..., tidebar.bridge_notify.Native, tidebar.bridge_power.Native } {`。

### 3.3 替换 `sm_activate`（第 144–159 行全文）

```blood
// B-01/B-02: open the selected search row — special links via ShellExecute, apps via launcher.
// S3: timer / focus / web / power rows produced by tidebar.shortcuts. Returns true when the
// start panel should close (false for KIND_TIP rows so the user can fix the query).
priv fn sm_activate(sel: i32, res: Vec<tidebar.search.SearchResult>, rank: Vec<i32>, n_spec: i32,
                    mut tm: tidebar.timer.Timer, mut pm: tidebar.timer.Pomodoro, now_ms: i64) -> bool
    needs { tidebar.bridge_launcher.Native, tidebar.bridge_power.Native, std.mem.Arena } {
    if sel < n_spec {
        let sr = tidebar.panel_start.special_at(res, sel)
        if sr.kind == tidebar.search.KIND_URL || sr.kind == tidebar.search.KIND_PATH || sr.kind == tidebar.search.KIND_DEEPLINK {
            let cp = std.ffi.CStr.from_str(sr.value) catch { std.Malformed {} => c"" }
            let _ = tidebar.bridge_launcher.Native.open_target(cp.as_ptr(), cp.len())
            return true
        }
        if sr.kind == tidebar.shortcuts.KIND_WEB {
            let cp = std.ffi.CStr.from_str(sr.value) catch { std.Malformed {} => c"" }
            let _ = tidebar.bridge_launcher.Native.open_target(cp.as_ptr(), cp.len())
            return true
        }
        if sr.kind == tidebar.shortcuts.KIND_TIMER {
            let secs = tidebar.shortcuts.value_i64(sr.value)
            if secs > 0 {
                tm = tidebar.timer.start_ms(secs * 1000, "倒计时", now_ms)
            }
            return true
        }
        if sr.kind == tidebar.shortcuts.KIND_FOCUS {
            let mins = tidebar.shortcuts.value_i64(sr.value)
            if mins > 0 {
                pm = tidebar.timer.pomo_config(mins.to_i32(), tidebar.timer.POMO_SHORT_MIN,
                                               tidebar.timer.POMO_LONG_MIN, tidebar.timer.POMO_LONG_EVERY,
                                               pm.auto_advance)
                tidebar.timer.pomo_start(mut pm, now_ms)
            }
            return true
        }
        if sr.kind == tidebar.shortcuts.KIND_POWER {
            let pk = tidebar.shortcuts.value_i64(sr.value).to_i32()
            let ok = !tidebar.shortcuts.power_needs_confirm(pk)
                || tidebar.bridge_power.confirm_text(tidebar.shortcuts.power_confirm_title(pk)) != 0
            if ok {
                let _ = tidebar.bridge_power.power_do(pk)
            }
            return true
        }
        // KIND_TIP / unknown: keep the panel open so the user can fix the query.
        return false
    }
    let ri = sel - n_spec
    if ri >= 0 && ri.to_u64() < rank.len() {
        let _ = tidebar.bridge_launcher.Native.open(rank[ri.to_u64()])
    }
    true
}
```

说明：`KIND_TIMER` 直接 `tm = start_ms(secs*1000, "倒计时", mono_ms)`（不弹计时面板，后台倒计时，结束信号沿用现有 `timer.consume_signal` 流程）；`KIND_FOCUS` 用 `pomo_config` 设置专注分钟并 `pomo_start`；`KIND_WEB` 与 URL 同一路径 `open_target`（仅在用户激活时打开浏览器）；`KIND_POWER` 需要确认的项先弹原生 OK/Cancel（默认取消），确认后才 `power_do`，锁屏 `needs_confirm=false` 一次执行。

### 3.4 四处「`build` 之后」改为拼接快捷结果

(1) 第 1458–1460 行（Win 热键打开开始菜单）：
```blood
                            let (r0, k0) = tidebar.panel_start.build(sm_query, sm_apps)
                            sm_res = tidebar.shortcuts.append_to_results(sm_query, r0)
                            sm_rank = k0
```

(2) 第 1995–1997 行（Dock 菜单 `cmd == 280` 打开开始菜单）：同上三行（缩进 24 空格）。

(3) 第 2152–2155 行（开始面板字符输入）：
```blood
                            let (r1, k1) = tidebar.panel_start.build(sm_query, sm_apps)
                            sm_res = tidebar.shortcuts.append_to_results(sm_query, r1)
                            sm_rank = k1
                            tidebar.panel_start.file_append(mut sm_res)
```

(4) 第 2165–2168 行（开始面板退格）：同上四行（缩进 32 空格）。

### 3.5 两处 `sm_activate` 调用（第 2178–2190 行）

Enter：
```blood
                        } else if vk == 13 {
                            if sm_total > 0 {
                                if sm_activate(sm_sel, sm_res, sm_rank, sm_nspec, mut tm, mut pm, mono_ms) {
                                    sm_close = true
                                }
                            }
                        }
```
鼠标点击：
```blood
                    } else if ev.kind == 1 && in_panel {
                        let ri = tidebar.panel_start.row_at(pf_ev.rect.y, ev.y, sm_total, sm_scroll)
                        if ri >= 0 {
                            sm_sel = ri
                            if sm_activate(sm_sel, sm_res, sm_rank, sm_nspec, mut tm, mut pm, mono_ms) {
                                sm_close = true
                            }
                        }
```

### 3.6 Dock 菜单命令 `cmd = 350–354` 处理（在 `cmd == 160` 前插入）

```blood
                    } else if cmd >= 350 && cmd <= 354 {
                        // S3: dock "电源" submenu — 350 lock, 351 sleep, 352 restart, 353 shutdown,
                        // 354 sign out. Everything except lock opens the native OK/Cancel dialog
                        // (default = Cancel) before tb_power_do runs.
                        let pk = cmd - 349
                        let ok = !tidebar.shortcuts.power_needs_confirm(pk)
                            || tidebar.bridge_power.confirm_text(tidebar.shortcuts.power_confirm_title(pk)) != 0
                        if ok {
                            let _ = tidebar.bridge_power.power_do(pk)
                        }
                        repaint = true
                    } else if cmd == 160 {
                        tidebar.bridge.Win.open_settings_folder()
```

## 4. 可选视觉补丁（`src/panel_start.blood`，右栏标签与图标）

`kind_label()` 追加：
```blood
    // S3 shortcuts (tidebar.shortcuts.KIND_*)
    if kind == tidebar.shortcuts.KIND_TIMER { return "计时" }
    if kind == tidebar.shortcuts.KIND_FOCUS { return "专注" }
    if kind == tidebar.shortcuts.KIND_WEB { return "网页" }
    if kind == tidebar.shortcuts.KIND_POWER { return "电源" }
    if kind == tidebar.shortcuts.KIND_TIP { return "提示" }
```
`special_glyph()` 追加（`KIND_WEB` 也可走 URL 的链环矢量绘制）：
```blood
    // S3 shortcuts: countdown clock, focus ring, external link, power, hint.
    if kind == tidebar.shortcuts.KIND_TIMER { return "◷" }
    if kind == tidebar.shortcuts.KIND_FOCUS { return "◎" }
    if kind == tidebar.shortcuts.KIND_WEB { return "↗" }
    if kind == tidebar.shortcuts.KIND_POWER { return "⏻" }
    if kind == tidebar.shortcuts.KIND_TIP { return "?" }
```
（若字体不含 `⏻`，可换 `◉`；`↗` 已用于 `KIND_PATH`。`special_subtitle` 无需改：所有快捷行的 `subtitle` 均非空。）

## 5. `win/comp_host.cpp` Dock 菜单：电源子菜单（`tb_menu` kind==0 分支）

在 `AppendMenuW(m, MF_STRING, 160, L"打开设置文件夹");` **之前**插入：

```cpp
        // S3: power submenu (top-level next to settings folder / quit, NOT inside 面板与工具).
        // cmd 350..354: avoids 292–309 (Hub), 310–313 (audio/calendar/stash/pill) and the
        // 300–331 window-switch ids.
        HMENU mpw = CreatePopupMenu();
        AppendMenuW(mpw, MF_STRING, 350, L"锁定屏幕");
        AppendMenuW(mpw, MF_STRING, 351, L"睡眠");
        AppendMenuW(mpw, MF_STRING, 352, L"重启");
        AppendMenuW(mpw, MF_STRING, 353, L"关机");
        AppendMenuW(mpw, MF_STRING, 354, L"注销");
        AppendMenuW(m, MF_POPUP | MF_STRING, reinterpret_cast<UINT_PTR>(mpw), L"电源");
```

> **编号说明**：任务描述里举例 `cmd 305–307`，但 BOARD 已把 `292–309` 划给 Hub、`310–312` 给音频/日历/Stash、`313` 给中央胶囊，故本契约改用 **350–354**（同样不进「面板与工具」子菜单；`tb_menu` kind==0 与 kind==1 的 300–331 窗口切换段也不冲突）。取消 = 菜单关闭（返回 0），不占 cmd。

## 6. 备选：非阻塞 `ConfirmState` 确认条（若 integrator 不想要原生 MessageBox）

```blood
// 声明（sm_res 附近）：let pw_cs = tidebar.shortcuts.confirm_idle()
// 激活 KIND_POWER 行（now_ms = mono_ms）：
let pk = tidebar.shortcuts.value_i64(sr.value).to_i32()
if tidebar.shortcuts.power_needs_confirm(pk) {
    if tidebar.shortcuts.is_pending(pw_cs) && tidebar.shortcuts.pending_kind(pw_cs) == pk
        && tidebar.shortcuts.remaining_ms(pw_cs, now_ms) > 0 {
        let k = tidebar.shortcuts.confirm(mut pw_cs, now_ms)
        if k != 0 { let _ = tidebar.bridge_power.power_do(k) }
    } else {
        pw_cs = tidebar.shortcuts.request(pk, now_ms)
    }
} else {
    let _ = tidebar.bridge_power.power_do(pk)
}
// 确认条文案：tidebar.shortcuts.pending_title(pw_cs)；剩余毫秒：remaining_ms(pw_cs, mono_ms)
// 关闭面板 / Esc：tidebar.shortcuts.cancel(mut pw_cs)
```

## 7. 安全卸载接线（Wave B 注册表枚举后）

1. C++ 侧新增只读枚举导出（Wave B）：`tb_uninstall_enum` 读 `HKCU/HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall`（含 `WOW6432Node`）的 `DisplayName` / `DisplayIcon` / `UninstallString` / `InstallLocation`，返回行文本；Blood 解析为 `Vec<tidebar.shortcuts.InstalledApp>`。Steam 列表同样来自 Wave B（读 `libraryfolders.vdf` + `appmanifest_*.acf` → `Vec<SteamApp>`）。
2. 右键「卸载」/开始菜单卸载路径：

```blood
let plan = tidebar.shortcuts.plan_uninstall(app_name, source_icon_dir, installed_apps, steam_apps)
if plan.kind == tidebar.shortcuts.UN_UNINSTALLER {
    // 确认框使用条目正式名（如 Git，而不是查询词 Git Bash）
    let msg = "确认卸载 ${plan.confirm_text}？"
    if plan.needs_confirm && plan.ambiguous { /* 不会出现：ambiguous 恒回退 settings */ }
    if tidebar.bridge_power.confirm_text(msg) != 0 {
        let _ = tidebar.bridge_power.uninstall_run(plan.target)
    }
} else if plan.kind == tidebar.shortcuts.UN_STEAM {
    let msg = "确认卸载 ${plan.confirm_text}？"
    if tidebar.bridge_power.confirm_text(msg) != 0 {
        let _ = tidebar.bridge_launcher.open_target(plan.target)
    }
} else if plan.kind == tidebar.shortcuts.UN_SETTINGS {
    let _ = tidebar.bridge_launcher.open_target(plan.target)   // ms-settings:appsfeatures，无需确认
}
// plan.kind == UN_NONE：无操作
// plan.ambiguous：可选在 UI 提示「找到多个匹配，已改为打开系统设置」
```
3. 卸载器命令串来自本机注册表（`uninstall_string`），仍只在用户确认后由 `tb_uninstall_run`（`CreateProcessW`，不经过 `cmd.exe`）启动；模块本身永不执行。
4. 文件夹入口用 `plan_uninstall_by_folder(folder, installed_apps)`；`folder_shared` 可单独用于 UI 提示共享目录不作证据。

## 8. 测试覆盖（25 条 `test "shortcuts …"`，`-k shortcuts` 共 pick 26 条）

- URL 编码 1 条（含「咖啡」18 字节与 `C++`、`/ ? = &`、`%`）
- 计时器 4 条（中英别名/组合单位/边界与非法输入提示/大小写与空白）
- 专注 1 条（默认 25、`专注 50`、`FOCUS 30`、0/-5/abc/999 提示）
- 网页快捷 2 条（六类别名 + 缺词提示）
- 非命令词 1 条（空 Vec 不影响应用搜索）
- 电源目录与惰性目标 3 条 + 查询映射 1 条
- 确认状态机 2 条（一次性消费、5000ms 边界 5001 失效、取消、时钟倒退、无效 kind、确认框标题）
- `append_to_results` 1 条（前插、`special_count`/`special_at`/`app_query` 集成断言、`power` 5 行）
- 卸载 8 条（名称规范化/版本剥离、Git vs Git Bash 歧义、图标目录证据、空卸载串回退、无匹配回退、Steam 与重复名、应用优先 + 共享目录拒绝、纯数据永不自动执行）
- 路径辅助 1 条（`dir_of`/`norm_folder`）
