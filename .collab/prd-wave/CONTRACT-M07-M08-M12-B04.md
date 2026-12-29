# CONTRACT M07 / M08 / M12 / B-04 — 开始菜单自定义 + 热键录制 + 托盘 Pin + 桌面菜单（纯模型）

日期：2026-12-29 · 工作树 `C:/Users/18225/orca/workspaces/Tidebar/mod-input-tray`（分支 `TryWorld2026/mod-input-tray`，基线 `main@5612171`）
Commit：`09b6372` — `feat(mod): B-04 start custom, G-01 hotkey record, X-09 tray pins, A-07 desk menu pure models`

交付文件（仅 4 个新建 `.blood`，未触碰任何已有源码文件 / `main.blood` / `package.blood` / `win/*`）：

| 文件 | namespace | PRD-ID | 测试数 |
|---|---|---|---|
| `src/start_custom.blood` | `tidebar.start_custom` | B-04 | 24（`-k start_custom`） |
| `src/hotkey_record.blood` | `tidebar.hotkey_record` | G-01 | 30（`-k hotkey_record`） |
| `src/tray_pins.blood` | `tidebar.tray_pins` | X-09 | 20（`-k tray_pins`） |
| `src/desk_menu.blood` | `tidebar.desk_menu` | A-07 | 14（`-k desk_menu`） |

**无 `.cpp`、无 C ABI、无新 lib、无 `c_sources` 变更、无 `provide`/`needs`**：四个模块都是纯函数 / 纯数据模型（仅 `std.json` / `std.text`），可直接被 `main.blood` 引用，不产生链接面。测试全部毫秒级纯 CPU。

---

## 0. 公共约定（集成前必读）

- **JSON 惯例**：与 `settings.blood` / `home_store.blood` / `home_cards_cfg.blood` 一致 —— `@derive(std.Json)` + `std.json.encode/decode`，解码前把缺失字段注入默认值，坏 JSON 回退默认（配置）或空列表（持久列表）。
- **持久化**（由宿主执行，模型不做 I/O）：建议存 `%APPDATA%\Tidebar\` 下：
  - `start_custom.json` ← `start_custom.to_json(cfg)` / `from_json`
  - `start_pins.json` ← `start_custom.pinned_to_json(pins)` / `pinned_from_json`
  - `tray_pins.json` ← `tray_pins.to_json(cfg)` / `from_json`
  - 可复用 `tidebar.home_store.write_home_file(path, text)`（内部 `Win.write_atomic`，自动建目录）。
- **菜单/命令编号**：
  - `start_custom.CTX_*`（1..6）与 `desk_menu.ID_*`（7001..7021）**都不是 `WM_COMMAND`**。Pass 3 需把 `desk_menu.ID_*` 映射到 `MENU-IDS.md` 预留的 `511–540` 段（或原生 `tb_menu` 自用号段），不要直接复用 `100–189 / 280–313 / 350–459 / 500–510` 已占号。
  - `desk_menu` 的 `action_of(id)` 返回 `(宿主动作枚举, 参数)`，宿主也可完全绕开 `WM_COMMAND`（例如自绘玻璃菜单直接按 id 分派）。
- **安全红线（全部模块）**：
  - 模型永不执行外部命令 / 卸载 / 提权 / 锁屏 / 终止进程；`ctx_plan`、`MenuSpec`、`click_action*` 只是描述。
  - 卸载 plan 恒 `requires_confirm = true`，首选 `ms-settings:appsfeatures`，**宿主自动化测试绝不真实卸载软件**。
  - 退出（`CMD_EXIT`）与恢复任务栏（`CMD_RESTORE_TASKBAR`）**必须调用现有 `surv_restore_all()`（`main.blood:131`）**恢复原生任务栏 + 清理恢复记录，再退出/继续；绝不能只关窗口。
  - 紧急恢复键 `Ctrl+Alt+Shift+R` 只属于 `ACT_RESTORE_ALL(40)`；宿主不得把录制结果写回该 action 或让其它 action 占用该组合。
  - "结束该程序"（`ACT_TIDEBAR_PIN_MENU`）若宿主实现，必须用户确认后按真实 PID 终止；`tray_host` 目前不暴露属主进程路径/PID，**不得按 tooltip 名字模糊杀进程**。

---

## 1. `src/start_custom.blood`（B-04）

### 1.1 公开声明（逐字）

```blood
pub const MAX_PINS: i32 = 64

pub const CTX_PIN: i32 = 1
pub const CTX_UNPIN: i32 = 2
pub const CTX_UNINSTALL: i32 = 3
pub const CTX_OPEN_LOCATION: i32 = 4
pub const CTX_PIN_TASKBAR: i32 = 5
pub const CTX_RUN_ADMIN: i32 = 6

pub const PLAN_NONE: i32 = 0
pub const PIN_LIST_CHANGE: i32 = 1     // host applies pin_add / pin_remove on PinnedList(target)
pub const OPEN_FOLDER_SELECT: i32 = 2  // host runs explorer.exe /select,"<target>"
pub const SHELL_VERB: i32 = 3          // host runs shell verb `verb` on target (e.g. taskbarpin)
pub const RUN_AS: i32 = 4              // host runs ShellExecute(W) verb `runas` on target
pub const OPEN_SETTINGS_URI: i32 = 5   // host opens `settings_uri` (e.g. ms-settings:appsfeatures)
pub const APPS_SETTINGS_URI: str = "ms-settings:appsfeatures"

@derive(std.Json) pub struct StartCustomCfg {
    show_recently_added: bool
    show_most_used: bool
    show_recommended: bool
}

pub fn cfg_default() -> StartCustomCfg
pub fn to_json(cfg: StartCustomCfg) -> str
pub fn from_json(text: str) -> StartCustomCfg

pub fn key_eq_ci(a: str, b: str) -> bool

@derive(std.Json) pub struct PinnedList {
    items: Vec<str>
}

pub fn pinned_new() -> PinnedList
pub fn pinned_len(p: PinnedList) -> i32
pub fn pinned_has(p: PinnedList, key: str) -> bool
pub fn pin_add(mut p: PinnedList, key: str, pos: i32) -> bool
pub fn pin_remove(mut p: PinnedList, key: str) -> bool
pub fn pin_set(items: Vec<str>, from: i32, to: i32) -> Vec<str>
pub fn pin_move(mut p: PinnedList, from_idx: i32, to_idx: i32) -> bool
pub fn pinned_to_json(p: PinnedList) -> str
pub fn pinned_from_json(text: str) -> PinnedList

pub struct CtxItem {
    action: i32
    label: str
}

pub fn ctx_items(is_pinned: bool, is_uwp: bool) -> Vec<CtxItem>

pub struct CtxPlan {
    action: i32
    target: str
    verb: str
    settings_uri: str
    supported: bool
    requires_confirm: bool
    note: str
}

pub fn ctx_plan(action: i32, target_path: str, is_uwp: bool) -> CtxPlan
```

### 1.2 行为说明（已单测）

- **显示开关** `StartCustomCfg`：默认 `true / true / true`（对齐 Windows 11 开始菜单三项默认显示；现有 Pinned 区不受这 3 个开关控制，只有用户显式关掉才隐藏对应分区）。`to_json` 往返无损；缺失字段注入默认；非对象/坏 JSON 回默认。语义建议映射：
  - `show_recently_added` → 「最近添加」块
  - `show_most_used` → 「最常用」块（可映射到现有 `start_sections` 的 Recent/MRU 区）
  - `show_recommended` → 「推荐文件」块
- **固定列表** `PinnedList`（键 = 稳定唯一标识：`.lnk` 全路径 / exe 路径 / UWP AUMID，**不存显示名索引**）：
  - 所有比较先 `trim`，ASCII 大小写不敏感（Windows 路径/AUMID 不区分大小写）；空白键忽略。
  - `pin_add(mut p, key, pos)`：`pos < 0` 或 `pos > len` → 追加末尾；`0..len` → 指定位置插入；重复/空白/满 `MAX_PINS(64)` 返回 `false`。
  - `pin_remove(mut p, key)`：删除所有大小写不敏感匹配项；返回是否删除。
  - `pin_move(mut p, from_idx, to_idx)`：拖拽重排；`to_idx` clamp 到 `[0, len-1]`；源非法或目标等于源（无变化）返回 `false`，实际变形返回 `true`。
  - `pin_set(items, from, to) -> Vec<str>`：**纯函数版拖拽重排**（不修改输入；源非法返回原样拷贝，`to` clamp）。
  - `pinned_to_json` / `pinned_from_json`：JSON 形状 `{"items":["C:\\Apps\\Code.lnk","Contoso.App!App"]}`；坏 JSON / `{}` / 非对象 / `items` 类型错 → 空列表；解码时 trim、去空、大小写不敏感去重（保留首个）、上限 64。
- **右键菜单** `ctx_items(is_pinned, is_uwp)`：

  | 条件 | 返回（按顺序） |
  |---|---|
  | 未固定、非 UWP | `(CTX_PIN,"固定") (CTX_RUN_ADMIN,"以管理员身份运行") (CTX_OPEN_LOCATION,"打开文件位置") (CTX_PIN_TASKBAR,"固定到任务栏") (CTX_UNINSTALL,"卸载")` |
  | 已固定、非 UWP | 首项换 `(CTX_UNPIN,"取消固定")`，其余同上 |
  | UWP（固定/未固定） | 首项 `固定`/`取消固定`，然后 `(CTX_PIN_TASKBAR,"固定到任务栏") (CTX_UNINSTALL,"卸载")`（UWP 无文件位置、不可提权，故省略这两项） |

- **`ctx_plan` 输出表（宿主只按此描述执行，模型不执行）**：

  | 输入 `action` | 条件 | `CtxPlan` 关键字段 |
  |---|---|---|
  | `CTX_PIN` / `CTX_UNPIN` | `target_path` 非空 | `action=PIN_LIST_CHANGE`, `target=trimmed`, `supported=true`, `requires_confirm=false`, `verb=""`, `settings_uri=""` |
  | `CTX_PIN` / `CTX_UNPIN` | 空路径 | 空 plan（`action=PLAN_NONE`, `supported=false`, 全空串） |
  | `CTX_OPEN_LOCATION` | 非 UWP 且路径非空 | `action=OPEN_FOLDER_SELECT`, `target=path`, `supported=true` |
  | `CTX_OPEN_LOCATION` | UWP 或空路径 | 空 plan，`supported=false`，**绝不硬拼路径** |
  | `CTX_PIN_TASKBAR` | 非 UWP 且路径非空 | `action=SHELL_VERB`, `verb="taskbarpin"`, `target=path`, `supported=true`, `note` 明示 Win11 可能阻止编程式 pin、宿主须回读验证 |
  | `CTX_PIN_TASKBAR` | UWP 或空路径 | 空 plan，`supported=false` |
  | `CTX_RUN_ADMIN` | 非 UWP 且路径非空 | `action=RUN_AS`, `verb="runas"`, `target=path`, `supported=true` |
  | `CTX_RUN_ADMIN` | UWP 或空路径 | 空 plan，`supported=false` |
  | `CTX_UNINSTALL` | 任意（含空 target） | `action=OPEN_SETTINGS_URI`, `settings_uri="ms-settings:appsfeatures"`, `target=path`, `supported=true`, `requires_confirm=true`, `verb=""`（UWP 与 Win32 同一安全首选，绝不携带自动执行命令） |
  | 其它/未知 | — | 空 plan，`supported=false` |

### 1.3 与现有 `panel_start` / `start_sections` 的对接（不覆盖 Pass 2B）

- 现有 `start_sections.blood` 的 `HomeState.pins`（显示名 key）+ `build_home(apps, pinned, mru_keys)` 与 `panel_start.start_draw2` / `start_hit2` **原样保留，不修改**。`start_custom.PinnedList` 是 B-04 的「稳定 key + 拖拽排序 + JSON」持久化模型，用于右键固定/重排；集成时二选一：
  1. **推荐增量路线**：保留 `start_sections` 驱动渲染；右键固定/取消固定时同时维护 `PinnedList`（稳定 key）并派生显示名列表喂给 `start_sections.build_home`；`PinnedList` 的顺序即 Pinned 网格顺序（`build_home` 已按 `pinned_keys` 顺序映射，未匹配跳过）。`pin_move` 后重新派生即可实现拖拽排序持久化。
  2. 或后续把 `recent.json` 的 `pins` 升级为 `PinnedList` 的稳定 key 表示；属 Pass 3 决策，本契约不改 `start_sections` 任何签名。
- 右键命中：`start_hit2` 的 `ID_PIN_BASE+slot`(100..109) / `ID_RECENT_BASE+slot`(200..205) / `ID_SEARCH_BASE+slot`(300..307)，宿主按 slot 反查 app 下标/稳定 key；UWP 判定可复用 `tidebar.uwp_model.is_uwp_aumid(key)`；稳定 key 可用 `tidebar.bridge_launcher` / `tidebar.launcher_bridge` 的 `.lnk` 路径（`app_path(i)`）、exe（`app_exe(i)`）或 UWP AUMID。

### 1.4 宿主接线片段（示意，Pass 3 按实际 `main.blood` 行号合并）

```blood
// 载入 / 保存（%APPDATA%\Tidebar\start_custom.json 与 start_pins.json）
let cfg_text = std.sys.Fs.read_text("$dir\\start_custom.json") ?? ""
let sc_cfg = tidebar.start_custom.from_json(cfg_text)
let pins_text = std.sys.Fs.read_text("$dir\\start_pins.json") ?? ""
let pins = tidebar.start_custom.pinned_from_json(pins_text)
// 保存：tidebar.home_store.write_home_file("$dir\\start_pins.json", tidebar.start_custom.pinned_to_json(pins))

// 右键菜单项 + 动作执行（示意；宿主自绘玻璃菜单或原生菜单均可）
let menu = tidebar.start_custom.ctx_items(tidebar.start_custom.pinned_has(pins, key), is_uwp)
let plan = tidebar.start_custom.ctx_plan(action, key, is_uwp)
if plan.supported {
    if plan.action == tidebar.start_custom.PIN_LIST_CHANGE {
        if action == tidebar.start_custom.CTX_PIN { let _ = tidebar.start_custom.pin_add(mut pins, plan.target, -1) }
        else { let _ = tidebar.start_custom.pin_remove(mut pins, plan.target) }
        // 持久化 + 重新派生喂给 start_sections
    } else if plan.action == tidebar.start_custom.OPEN_FOLDER_SELECT {
        let _ = tidebar.bridge_launch_ext.reveal(plan.target)          // 已有：explorer /select,"path"
    } else if plan.action == tidebar.start_custom.RUN_AS {
        let _ = tidebar.bridge_launch_ext.open_as(plan.target)          // 已有：ShellExecuteExW "runas"
    } else if plan.action == tidebar.start_custom.OPEN_SETTINGS_URI {
        let _ = tidebar.launcher_bridge.open_target(plan.settings_uri)  // 已有：ShellExecuteW "open"
    } else if plan.action == tidebar.start_custom.SHELL_VERB {
        // taskbarpin：现有 win/ 无此导出；Pass 3 需新增小原生 helper（ShellExecuteW "taskbarpin"），
        // 成功后回读任务栏固定项验证；Win11 失败则提示用户手动固定。
    }
}
```

现有可复用能力核对（已读源码）：
- `win/launch_ext.cpp` → `tidebar.bridge_launch_ext.reveal/open_as/open_new`（`/select,"path"` 与 `runas` 已实现）。
- `win/launcher.cpp` → `tidebar.launcher_bridge.open_target` = `ShellExecuteW("open")`，可开 `ms-settings:` / URL / 路径。
- **缺口**：`taskbarpin` shell verb 无导出；`shellexecute` 卸载字符串预览没有现成 helper（宿主如需展示可用 `tidebar.uninstall_bridge` 枚举，但按本契约默认只打开 `ms-settings:appsfeatures`）。

---

## 2. `src/hotkey_record.blood`（G-01）

### 2.1 公开声明（逐字）

```blood
pub const M_SHIFT: i32 = 1
pub const M_CTRL: i32 = 2
pub const M_ALT: i32 = 4
pub const M_WIN: i32 = 8

pub const VK_TAB: i32 = 0x09
pub const VK_ESCAPE: i32 = 0x1B
pub const VK_SNAPSHOT: i32 = 0x2C
pub const VK_SPACE: i32 = 0x20
pub const VK_DELETE: i32 = 0x2E
pub const VK_A: i32 = 0x41
pub const VK_D: i32 = 0x44
pub const VK_E: i32 = 0x45
pub const VK_F: i32 = 0x46
pub const VK_L: i32 = 0x4C
pub const VK_P: i32 = 0x50
pub const VK_R: i32 = 0x52
pub const VK_S: i32 = 0x53
pub const VK_V: i32 = 0x56
pub const VK_X: i32 = 0x58
pub const VK_LWIN: i32 = 0x5B
pub const VK_RWIN: i32 = 0x5C
pub const VK_F1: i32 = 0x70
pub const VK_F4: i32 = 0x73
pub const VK_F12: i32 = 0x7B
pub const VK_F24: i32 = 0x87
pub const VK_SHIFT: i32 = 0x10
pub const VK_CONTROL: i32 = 0x11
pub const VK_MENU: i32 = 0x12
pub const VK_LSHIFT: i32 = 0xA0
pub const VK_RSHIFT: i32 = 0xA1
pub const VK_LCONTROL: i32 = 0xA2
pub const VK_RCONTROL: i32 = 0xA3
pub const VK_LMENU: i32 = 0xA4
pub const VK_RMENU: i32 = 0xA5

pub const REC_IDLE: i32 = 0
pub const REC_CAPTURING: i32 = 1
pub const REC_VALID: i32 = 2
pub const REC_INVALID: i32 = 3
pub const REC_CONFLICT: i32 = 4

pub const ERR_NONE: i32 = 0
pub const ERR_NEED_MODIFIER: i32 = 1
pub const ERR_RESERVED_EMERGENCY: i32 = 2
pub const ERR_LOCKED_EMERGENCY: i32 = 3
pub const ERR_SYSTEM_RESERVED: i32 = 4
pub const ERR_UNSUPPORTED: i32 = 5
pub const ERR_CONFLICT: i32 = 6

pub const CONFLICT_NONE: i32 = -1
pub const CONFLICT_SYSTEM: i32 = -2
pub const ACT_RESTORE_ALL: i32 = 40

pub struct RecState {
    status: i32
    action_id: i32
    current_str: str
    mods: i32
    vk: i32
    display: str
    error_kind: i32
    conflict_action: i32
}

pub fn idle_state() -> RecState
pub fn begin_capture(action_id: i32, current_display: str) -> RecState
pub fn is_capturing(s: RecState) -> bool
pub fn is_modifier_vk(vk: i32) -> bool
pub fn mods_from(ctrl: bool, shift: bool, alt: bool, win: bool) -> i32
pub fn vk_name(vk: i32) -> str
pub fn combo_display(mods: i32, vk: i32) -> str
pub fn is_emergency_combo(mods: i32, vk: i32) -> bool
pub fn minimum_modifier_ok(mods: i32, vk: i32) -> bool
pub fn combo_key(display: str) -> str
pub fn is_system_reserved_display(display: str) -> bool
pub fn system_reserved_reason(display: str) -> str
pub fn error_text(kind: i32) -> str
pub fn key_down(mut s: RecState, vk: i32, ctrl: bool, shift: bool, alt: bool, win: bool)
pub fn conflict_owner(candidate_display: str, action_id: i32, existing_table: Vec<(i32, str)>) -> i32
pub fn check_conflict(candidate_display: str, action_id: i32, existing_table: Vec<(i32, str)>) -> i32
pub fn resolve_conflicts(mut s: RecState, existing_table: Vec<(i32, str)>) -> i32
pub fn commit(s: RecState) -> Option<str>
```

### 2.2 状态机与行为

- `M_SHIFT/M_CTRL/M_ALT/M_WIN` 与 `tidebar.hotkey_table` 完全一致（单测断言）；`combo_display` 与 `hotkey_table.combo_text` 输出一致（Win → Ctrl → Alt → Shift → Key，单测逐个默认组合校验）。`ACT_RESTORE_ALL = 40` 镜像 `hotkey_table.ACT_RESTORE_ALL`（单测断言）。
- 状态流转：
  - `begin_capture(action_id, current_display)` → `REC_CAPTURING`；`current_str` 保留原绑定文本，`display=""`。
  - `key_down` 在 `REC_IDLE` / `REC_VALID` 时忽略；在 `REC_CAPTURING` / `REC_INVALID` / `REC_CONFLICT` 时接受下一次尝试（输错后无需重启录制框；按修饰键会把状态拉回 `REC_CAPTURING` 并清错误）。
  - **修饰键单按**（vk `0x10..0x12`、`0xA0..0xA5`、`0x5B/0x5C`）：只更新 `mods`（自动 OR 该键对应位，防止宿主事件布尔滞后），不完成录制。
  - **单独 Esc**（无修饰）：取消回 `REC_IDLE`，清空 `display/mods/vk/error/conflict_action`，保留 `action_id`/`current_str`，`commit` 为 None。带修饰的 Esc 是正常组合（如 `Ctrl+Esc`）。
  - **非修饰键**：先规范化 `display`，再按顺序校验：
    1. `vk` 越界（`<=0 || >255`）→ `REC_INVALID / ERR_UNSUPPORTED`
    2. `action_id == ACT_RESTORE_ALL` → `REC_INVALID / ERR_LOCKED_EMERGENCY`（紧急恢复键本身锁定）
    3. 组合等于 `Ctrl+Alt+Shift+R` 且 action 非紧急恢复 → `REC_INVALID / ERR_RESERVED_EMERGENCY`
    4. 最少修饰规则：无 Ctrl/Alt/Win 时只允许裸 `F1..F24` 或裸 `PrintScreen`；裸字母/数字/`Shift+A` 等 → `REC_INVALID / ERR_NEED_MODIFIER`
    5. 系统保留组合（`Win+L`、`Alt+F4`、`Ctrl+Alt+Del`、`Win+D/E/R/Tab/P/X`）→ `REC_INVALID / ERR_SYSTEM_RESERVED`（`system_reserved_reason(display)` 给中文原因）。Tidebar 自己的 `Win+S/A/N/B/V/1..9`、`Alt+Tab`、`Ctrl+Esc`、`Win+Shift+S` 不在保留清单。
    6. 否则 `REC_VALID`。
  - `resolve_conflicts(mut s, existing_table)`：仅 `REC_VALID` 生效（其它状态原样返回其状态码）；通过 `check_conflict` 判断。冲突时 → `REC_CONFLICT`，`conflict_action` = 对方 action id / `CONFLICT_SYSTEM(-2)` / `ACT_RESTORE_ALL(40)`，`error_kind` 对应 `ERR_CONFLICT / ERR_SYSTEM_RESERVED / ERR_RESERVED_EMERGENCY`；返回 `REC_CONFLICT`。无冲突返回 `REC_VALID`。
  - `commit(s)`：仅 `REC_VALID` 返回 `Option.Some(display)`，其余 `Option.None`。**宿主必须先 `resolve_conflicts` 再 `commit`**（`key_down` 不带表，冲突 resolve 是独立一步）。
- 冲突判定 `conflict_owner(candidate_display, action_id, existing_table)`：
  - 表项 `(other_action_id, other_display)`，跳过 `other_action_id == action_id`（自身当前绑定不算冲突）。
  - 显示字符串先经 `combo_key` 规范化（大小写、空格、修饰键顺序、`Control/Escape/Del` 等别名均等价）：`"Ctrl+Alt+T" == "alt + ctrl + t"`。
  - 命中表项 → 返回该其他 action id；否则若为紧急组合且 action 非 40 → 返回 `40`；否则若系统保留 → 返回 `CONFLICT_SYSTEM`；否则 `CONFLICT_NONE(-1)`。
  - `check_conflict(...)` 返回 `REC_VALID(2)` 无冲突 / `REC_CONFLICT(4)` 有冲突（含系统保留）。
- 其它 helper：`is_emergency_combo(mods, vk)`、`minimum_modifier_ok(mods, vk)`、`is_system_reserved_display(display)`、`system_reserved_reason(display)`、`error_text(err)`（全部有单测）。

**与任务书措辞差异说明**：任务书把录制错误码泛称为 `need_modifier / reserved_emergency / locked_emergency`，本实现导出正式 `ERR_*` 常量（值 1/2/3）；宿主请用常量而非字面量。

### 2.3 宿主接线片段（设置页"快捷键 Keys"录制框）

```blood
// 1) 点击录制框：开始（current_display 用 hotkey_table.combo_text(get_combo(t, act))）
rec = tidebar.hotkey_record.begin_capture(act, cur_text)
recording = true

// 2) 设置页处于录制态时，在 keydown 事件分支（main.blood 的 ev.kind == 8）最先处理：
let ctrl  = tidebar.bridge.Win.key_down(17) != 0   // 已有 tb_key_down (GetAsyncKeyState)
let shift = tidebar.bridge.Win.key_down(16) != 0
let alt   = tidebar.bridge.Win.key_down(18) != 0
let win   = tidebar.bridge.Win.key_down(91) != 0 || tidebar.bridge.Win.key_down(92) != 0
tidebar.hotkey_record.key_down(mut rec, ev.pad, ctrl, shift, alt, win)
if rec.status == tidebar.hotkey_record.REC_VALID {
    // 3) 组装现有 hotkey_table 的启用绑定表（跳过 tap_only 的 Win 单按）
    let rows: Vec<(i32, str)> = Vec.new()
    let i: i32 = 0
    while i < tidebar.hotkey_table.action_count() {
        let a = tidebar.hotkey_table.action_at(i)
        let c = tidebar.hotkey_table.get_combo(hk_table, a)
        if tidebar.hotkey_table.is_enabled(hk_table, a) && tidebar.hotkey_table.is_valid_combo(c) && !c.tap_only {
            rows.push((a, tidebar.hotkey_table.combo_text(c)))
        }
        i += 1
    }
    let st = tidebar.hotkey_record.resolve_conflicts(mut rec, rows)
    if st == tidebar.hotkey_record.REC_VALID {
        // 4) 应用到 G-01 表并持久化；rec.mods / rec.vk 可直接构造 KeyCombo
        let combo = tidebar.hotkey_table.KeyCombo { mods: rec.mods, vk: rec.vk, tap_only: false }
        if tidebar.hotkey_table.rebind(mut hk_table, rec.action_id, combo) == tidebar.hotkey_table.REBIND_OK {
            // 保存 hotkeys.json + 同步 hook 允许掩码；结束录制框
        }
    }
    // INVALID / CONFLICT：显示 tidebar.hotkey_record.error_text(rec.error_kind)
    // （系统保留时可用 system_reserved_reason(rec.display) 细化提示）；保持在录制态可继续按新组合
}
if rec.status == tidebar.hotkey_record.REC_IDLE { recording = false } // Esc 取消，原绑定不变
```

宿主也可在任意时刻用 `let new_text = tidebar.hotkey_record.commit(rec) ?? ""` 取最终文本；`commit` 在非 VALID 时返回 None。`rec.current_str` 是取消/失败后应恢复显示的旧文本。

---

## 3. `src/tray_pins.blood`（X-09）

### 3.1 公开声明（逐字）

```blood
pub const MOD_CTRL: i32 = 1  // bit0
pub const MOD_SHIFT: i32 = 2 // bit1

pub const BTN_LEFT: i32 = 0
pub const BTN_RIGHT: i32 = 1
pub const BTN_DOUBLE: i32 = 2

pub const ACT_NONE: i32 = -1
pub const ACT_INVOKE: i32 = 0            // plain left: forward left click to the icon owner
pub const ACT_OPEN_NEW: i32 = 1          // Ctrl+left: open new window / run
pub const ACT_INVOKE_DOUBLE: i32 = 2     // double-click: forward the double-click sequence
pub const ACT_OWNER_MENU: i32 = 3        // plain right: owner's own context menu
pub const ACT_TIDEBAR_PIN_MENU: i32 = 4  // Shift+right: Tidebar pin menu (pin/unpin, end app)
pub const ACT_TIDEBAR_MENU: i32 = 5      // Ctrl+right: Tidebar menu (hide on bar, quick settings)
pub const MAX_PINS: i32 = 32

@derive(std.Json) pub struct TrayPinCfg {
    pinned_names: Vec<str>
    show_overflow_count: bool
}

pub fn cfg_default() -> TrayPinCfg
pub fn to_json(cfg: TrayPinCfg) -> str
pub fn from_json(text: str) -> TrayPinCfg
pub fn key_eq_ci(a: str, b: str) -> bool
pub fn pin_key(name: str) -> str
pub fn is_pinned(cfg: TrayPinCfg, name: str) -> bool
pub fn pin_add(mut cfg: TrayPinCfg, name: str) -> bool
pub fn pin_remove(mut cfg: TrayPinCfg, name: str) -> bool
pub fn pin_toggle(mut cfg: TrayPinCfg, name: str) -> bool
pub fn pin_move(mut cfg: TrayPinCfg, from_idx: i32, to_idx: i32) -> bool

pub struct TrayPinItem {
    name: str
    visible: bool
    id: i32
}

pub fn pin_item(name: str, visible: bool, id: i32) -> TrayPinItem
pub fn apply_pins(items: Vec<TrayPinItem>, cfg: TrayPinCfg) -> (Vec<TrayPinItem>, Vec<TrayPinItem>, i32)
pub fn apply_pins_cap(items: Vec<TrayPinItem>, cfg: TrayPinCfg, max_visible: i32) -> (Vec<TrayPinItem>, Vec<TrayPinItem>, i32)
pub fn badge_count(cfg: TrayPinCfg, overflow_count: i32) -> i32
pub fn badge_text(cfg: TrayPinCfg, overflow_count: i32) -> str
pub fn click_action(modifiers: i32) -> i32
pub fn click_action_btn(button: i32, modifiers: i32) -> i32
pub fn click_action_label(action: i32) -> str
```

### 3.2 行为说明（已单测）

- **默认值**：`pinned_names = []`，`show_overflow_count = true`。理由（PRD X-09 原文）："空间不足时多余的图标收进计数徽章（如 `+3`），点击计数在快捷设置里展开查看其余图标" —— 徽章是默认行为且未要求默认关闭，故默认 `true`；保留字段供设置页/快捷设置关闭。`from_json` 缺失字段按此默认补全，坏 JSON 回默认。
- **匹配规则**：`pin_key(name)` 取 tooltip **第一行**（按 `\n`/`\r` 截断）并 trim（与 `tidebar.tray.display_name` 约定一致，避免第二行动态状态文字改变固定身份）；所有 `is_pinned / pin_add / pin_remove / pin_toggle` 均按第一行 **ASCII 大小写不敏感** 比较。`pin_add` 存规范化后的第一行 key；`from_json` 清洗 trim / 去空 / 去重（保留首个）/ 上限 32。`pin_move` 拖拽重排 pinned 组（clamp；无变化/源非法返回 false），顺序随 `to_json` 持久化（PRD "固定的图标组作为整体可沿 Bar 拖动改位置"）。
- **`apply_pins(items, cfg) -> (visible, overflow, overflow_count)`**：
  1. 固定组前置：按 `cfg.pinned_names` 顺序扫描 `items`，运行中（存在于 items）的 pinned 项全部进入可见组（**原本在溢出区也提升到可见区**），按配置顺序；未运行的 pinned 名跳过（"只有该程序正在运行时图标才出现"）。**pinned 项即使原本 `visible=true` 也统一排进前置固定组**，这样固定组才能整体拖动重排。
  2. 其余原本 `visible=true` 的项按原相对顺序跟在后面。
  3. 其余原本 `visible=false` 的项按原相对顺序进入 overflow。
  4. 返回的 `TrayPinItem` 用 `visible=true/false` 标记所在组，`id` 原样保留（用于 `tb_tray_invoke`）。
  - `apply_pins_cap(items, cfg, max_visible)`：在 `apply_pins` 基础上把超出 `max_visible`（`<=0` 表示不限）的可见项按顺序移到 overflow **最前面**，返回的总溢出数即徽章来源。
- **徽章**：`badge_count(cfg, overflow_count)` 在 `show_overflow_count=false` 或 `overflow_count<=0` 时返回 **0**（约定：0 = 不绘制徽章；非 -1）；否则返回溢出数。`badge_text` 返回 `"+3"` 或 `""`。
- **点击映射**（PRD X-09 原文为准）：
  - `click_action(modifiers)` 是**左键**入口（任务书签名）：bit0 Ctrl、bit1 Shift；`Ctrl` 置位 → `ACT_OPEN_NEW`，否则 `ACT_INVOKE`。
  - `click_action_btn(button, modifiers)` 完整矩阵：
    - `BTN_LEFT`：Ctrl → `ACT_OPEN_NEW`，否则 `ACT_INVOKE`
    - `BTN_RIGHT`：Shift → `ACT_TIDEBAR_PIN_MENU`（固定到 Bar/取消固定、结束该程序）；Ctrl → `ACT_TIDEBAR_MENU`（在 Bar 上隐藏、打开快捷设置）；否则 `ACT_OWNER_MENU`（属主自己的菜单）；Ctrl+Shift → 优先 Shift（pin 菜单）
    - `BTN_DOUBLE`：Ctrl → `ACT_OPEN_NEW`，否则 `ACT_INVOKE_DOUBLE`
    - 其它 button → `ACT_NONE`
  - **与任务书措辞的说明**：任务书简写为 "Shift+右键→原生高级菜单，默认右键→标准托盘右键菜单"，但 PRD X-09 原文与验收明确要求 **普通右键属于程序本身、Shift+右键/Ctrl+右键弹出 Tidebar 菜单**；本实现按 PRD 原文，且 `ACT_OWNER_MENU` 就是普通右键（属主原生菜单）。
- **`win/tray_host.cpp` 现有转发能力核对**（读源码确认）：
  - 已有：`tb_tray_invoke(i)`（左键 InvokePattern = 真实 `WM_LBUTTONDOWN/UP` + `NIN_SELECT`）、`tb_tray_invoke_right(i)`（真实右键 `WM_CONTEXTMENU` 给属主，临时移光标后恢复，overflow 保持展开）、`tb_tray_refresh/count/kind/name/rect4/hicon/icon/overflow_open/overflow_close`。
  - **缺口（诚实标注）**：
    - 无专用双击导出 → `ACT_INVOKE_DOUBLE` 宿主可用两次 `invoke(i)` 近似，或 Pass 3 再加 `tb_tray_invoke_double`。
    - 无"新窗口/运行"导出，且 tray_host 不暴露属主 exe/AUMID → `ACT_OPEN_NEW` 需新宿主能力（由 tooltip 名反查进程/启动路径不可靠），否则提示暂不支持。
    - 无"结束该程序"的 PID 解析 → `ACT_TIDEBAR_PIN_MENU` 的结束进程项需新原生能力；**不得按名字模糊杀进程**。
    - `win/input.cpp` 当前 `WM_LBUTTONDOWN`(kind 1) / `WM_RBUTTONUP`(kind 7) 事件不带修饰位；宿主无需改 input.cpp 即可用 `tidebar.bridge.Win.key_down(17/16)`（`tb_key_down` = GetAsyncKeyState）在点击处理时取 Ctrl/Shift 组 `modifiers`。

### 3.3 宿主接线片段（托盘面板 / Bar 固定图标组）

```blood
// 载入配置（%APPDATA%\Tidebar\tray_pins.json）
let cfg_text = std.sys.Fs.read_text("$dir\\tray_pins.json") ?? ""
let tcfg = tidebar.tray_pins.from_json(cfg_text)

// 组装 TrayPinItem（来自 tb_tray_refresh 快照；id = host cache index）
let raw: Vec<tidebar.tray_pins.TrayPinItem> = Vec.new()
let i: i32 = 0
while i < tray_n {
    // visible: tb_tray_kind(i) == 1(系统可见按钮) 或 2(已固定任务栏的第三方)；0 = overflow
    let vis = tidebar.bridge_tray.Native.kind(i) != 0
    raw.push(tidebar.tray_pins.pin_item(tray_names[i], vis, i))
    i += 1
}
let res = tidebar.tray_pins.apply_pins_cap(raw, tcfg, max_bar_slots) // max<=0 不限
let vis_items = res.0
let overflow_n = res.2
let badge = tidebar.tray_pins.badge_text(tcfg, overflow_n) // "" = 不画徽章

// 点击处理（panel_id == 10 的 ev.kind == 1 / EV_RIGHT_CLICK 分支）
let mods = (if tidebar.bridge.Win.key_down(17) != 0 { tidebar.tray_pins.MOD_CTRL } else { 0 })
         | (if tidebar.bridge.Win.key_down(16) != 0 { tidebar.tray_pins.MOD_SHIFT } else { 0 })
let act = if ev.kind == tidebar.panel_tray.EV_RIGHT_CLICK {
    tidebar.tray_pins.click_action_btn(tidebar.tray_pins.BTN_RIGHT, mods)
} else {
    tidebar.tray_pins.click_action_btn(tidebar.tray_pins.BTN_LEFT, mods)
}
if act == tidebar.tray_pins.ACT_INVOKE {
    let _ = tidebar.bridge_tray.Native.invoke(host_index)          // 已有
} else if act == tidebar.tray_pins.ACT_OWNER_MENU {
    let _ = tidebar.bridge_tray.Native.invoke_right(host_index)    // 已有
} else if act == tidebar.tray_pins.ACT_TIDEBAR_PIN_MENU
       || act == tidebar.tray_pins.ACT_TIDEBAR_MENU {
    // 宿主自绘玻璃菜单；pin 菜单项调用 pin_add/pin_remove/pin_toggle + 保存 tray_pins.json
} // ACT_OPEN_NEW / ACT_INVOKE_DOUBLE：见 §3.2 缺口说明
```

---

## 4. `src/desk_menu.blood`（A-07）

### 4.1 公开声明（逐字）

```blood
pub const KIND_NORMAL: i32 = 0
pub const KIND_SEP: i32 = 1
pub const KIND_SUBMENU: i32 = 2

pub const ID_MIN: i32 = 7001
pub const ID_MAX: i32 = 7099
pub const ID_DISPLAY: i32 = 7001
pub const ID_PERSONALIZE: i32 = 7002
pub const ID_TASKMGR: i32 = 7003
pub const ID_TERMINAL: i32 = 7004
pub const ID_EXPLORER: i32 = 7005
pub const ID_NEW_FOLDER: i32 = 7006
pub const ID_NEW_TEXTFILE: i32 = 7007
pub const ID_REFRESH_DESKTOP: i32 = 7008
pub const ID_SEP_1: i32 = 7009
pub const ID_TIDEBAR_SETTINGS: i32 = 7010
pub const ID_DARK_TOGGLE: i32 = 7011
pub const ID_ISLAND_MENU: i32 = 7012
pub const ID_ISLAND_DEFAULT: i32 = 7013
pub const ID_ISLAND_CW: i32 = 7014
pub const ID_ISLAND_CCW: i32 = 7015
pub const ID_SEP_2: i32 = 7016
pub const ID_RESTORE_TASKBAR: i32 = 7017
pub const ID_RELOAD_CONFIG: i32 = 7018
pub const ID_SEP_3: i32 = 7019
pub const ID_ABOUT: i32 = 7020
pub const ID_EXIT: i32 = 7021

pub const ACT_NONE: i32 = 0
pub const ACT_SETTINGS_URI: i32 = 1 // open target as ms-settings: URI
pub const ACT_LAUNCH: i32 = 2       // launch target executable (ShellExecute "open")
pub const ACT_TIDEBAR_CMD: i32 = 3  // dispatch internal command token in target to the host

pub const CMD_NEW_FOLDER: str = "desktop.new_folder"
pub const CMD_NEW_TEXTFILE: str = "desktop.new_textfile"
pub const CMD_REFRESH_DESKTOP: str = "desktop.refresh"
pub const CMD_TIDEBAR_SETTINGS: str = "tidebar.settings"
pub const CMD_TOGGLE_DARK: str = "tidebar.toggle_dark"
pub const CMD_ISLAND_DEFAULT: str = "island.default"
pub const CMD_ISLAND_CW: str = "island.rotate_cw"
pub const CMD_ISLAND_CCW: str = "island.rotate_ccw"
pub const CMD_RESTORE_TASKBAR: str = "taskbar.restore"
pub const CMD_RELOAD_CONFIG: str = "tidebar.reload_config"
pub const CMD_ABOUT: str = "tidebar.about"
pub const CMD_EXIT: str = "tidebar.exit"

pub const MODE_COEXIST: i32 = 0
pub const MODE_REPLACE: i32 = 1
pub const MODE_TRIAL: i32 = 2

pub struct MenuSpec {
    id: i32
    label: str
    kind: i32
    checked: bool
    enabled: bool
    parent: i32
}

pub fn items(dark_mode: bool, taskbar_hidden: bool, survival_mode: i32) -> Vec<MenuSpec>
pub fn action_of(id: i32) -> (i32, str)
pub fn needs_survival_restore(id: i32) -> bool
pub fn ids_unique(items: Vec<MenuSpec>) -> bool
pub fn index_of_id(items: Vec<MenuSpec>, id: i32) -> i32
```

### 4.2 `items()` 返回结构（21 项，扁平列表，全部 id 唯一且在 7001..7099）

| 顺序 | id | label | kind | 备注 |
|---|---|---|---|---|
| 1 | `ID_DISPLAY` 7001 | 显示设置 | 普通 | `ms-settings:display` |
| 2 | `ID_PERSONALIZE` 7002 | 个性化 | 普通 | `ms-settings:personalization` |
| 3 | `ID_TASKMGR` 7003 | 任务管理器 | 普通 | `Taskmgr.exe` |
| 4 | `ID_TERMINAL` 7004 | 终端 | 普通 | `wt.exe`（宿主可回退 powershell/cmd，见 §4.4） |
| 5 | `ID_EXPLORER` 7005 | 文件资源管理器 | 普通 | `explorer.exe` |
| 6 | `ID_NEW_FOLDER` 7006 | 新建文件夹 | 普通 | `desktop.new_folder` |
| 7 | `ID_NEW_TEXTFILE` 7007 | 新建文本文档 | 普通 | `desktop.new_textfile` |
| 8 | `ID_REFRESH_DESKTOP` 7008 | 刷新桌面 | 普通 | `desktop.refresh` |
| 9 | `ID_SEP_1` 7009 | （空） | 分隔线 | `enabled=false` |
| 10 | `ID_TIDEBAR_SETTINGS` 7010 | Tidebar 设置 | 普通 | `tidebar.settings` |
| 11 | `ID_DARK_TOGGLE` 7011 | 深色模式 | 普通 | **`checked=dark_mode`**（唯一 checked 项，宿主映射 `MF_CHECKED`） |
| 12 | `ID_ISLAND_MENU` 7012 | 岛顺序 | 子菜单父项 | `parent=0`；后接 3 个子项 |
| 13 | `ID_ISLAND_DEFAULT` 7013 | 默认顺序（应用·时钟·桌面·系统） | 普通 | `parent=ID_ISLAND_MENU`；`island.default` |
| 14 | `ID_ISLAND_CW` 7014 | 顺时针轮换 | 普通 | `parent=ID_ISLAND_MENU`；`island.rotate_cw` |
| 15 | `ID_ISLAND_CCW` 7015 | 逆时针轮换 | 普通 | `parent=ID_ISLAND_MENU`；`island.rotate_ccw` |
| 16 | `ID_SEP_2` 7016 | （空） | 分隔线 | |
| 17 | `ID_RESTORE_TASKBAR` 7017 | `taskbar_hidden=true` → 「立即恢复任务栏」（`survival_mode==MODE_TRIAL` 时为「立即恢复任务栏（限时试用中）」）；否则「恢复原生任务栏」 | 普通 | **`enabled = taskbar_hidden`**（未隐藏时禁用防误点）；`taskbar.restore` |
| 18 | `ID_RELOAD_CONFIG` 7018 | 重新加载配置 | 普通 | `tidebar.reload_config` |
| 19 | `ID_SEP_3` 7019 | （空） | 分隔线 | |
| 20 | `ID_ABOUT` 7020 | 关于 Tidebar | 普通 | `tidebar.about` |
| 21 | `ID_EXIT` 7021 | 退出 Tidebar | 普通 | `tidebar.exit`；**退出前必须 `surv_restore_all()`** |

- `taskbar_hidden` 是恢复项 enabled 的唯一依据；`survival_mode` 只细化标签（镜像 `tidebar.survival.MODE_*`，单测断言一致）。`MODE_COEXIST/REPLACE/TRIAL` 传非法值不崩溃（按非试用标签）。
- 子菜单渲染：宿主按顺序遍历 `items`；遇到 `kind==KIND_SUBMENU` 建 `CreatePopupMenu()` + `AppendMenuW(MF_POPUP,…)`；紧随其后 `parent==该 id` 的项加入该子菜单；`kind==KIND_SEP` → `MF_SEPARATOR`；`checked` → `MF_CHECKED`；`!enabled` → `MF_GRAYED`。
- `action_of(id)` 完整映射：见上表"备注"列；分隔线、子菜单父项 `ID_ISLAND_MENU`、未知 id → `(ACT_NONE, "")`。
- `needs_survival_restore(id)`：`ID_EXIT` 与 `ID_RESTORE_TASKBAR` 为 `true`，其余 `false`。**宿主执行这两个动作前必须调用现有 `surv_restore_all()`（`main.blood:131`，内部 `bridge_surv.Native.taskbar_restore()` + 清理恢复/心跳标记）**；退出后关闭窗口/进程。
- 与 PRD A-07 对照：PRD 原文的"新建文件夹/文本文档（在桌面）""刷新桌面"也已纳入模型（在文件资源管理器之后、第一分隔线之前）；"外观/深色浅色快速切换"以带 `checked` 的「深色模式」开关项承载；"恢复/切换原生任务栏"按实际隐藏状态启用；"退出前自动完全恢复系统状态"由 `needs_survival_restore` + 宿主调用 `surv_restore_all()` 保证。

### 4.3 宿主接线片段（桌面 / Dock 空白处右键）

```blood
// 1) 仅在被点击的是桌面/空白区（不是槽位、不是岛、不是托盘图标）且为右键时弹菜单
let m = tidebar.desk_menu.items(s_dark, taskbar_hidden, surv_mode)
// 2a) 自绘玻璃菜单：按 m / m[i].parent 布局 + 命中；或
// 2b) 原生菜单：为每项 AppendMenuW(MF_STRING | (checked?MF_CHECKED:0) | (enabled?0:MF_GRAYED), cmd_for(id), label)
//     cmd_for(id) 由 Pass 3 从 MENU-IDS.md 511–540 分配并登记（本地 7001.. 不是 WM_COMMAND）。

// 3) 触发动作
let (act, param) = tidebar.desk_menu.action_of(id)
if tidebar.desk_menu.needs_survival_restore(id) {
    surv_restore_all()                         // 现有恢复钩子：恢复原生任务栏 + 清理标记
}
if act == tidebar.desk_menu.ACT_SETTINGS_URI {
    let _ = tidebar.launcher_bridge.open_target(param)   // ms-settings:display / personalization
} else if act == tidebar.desk_menu.ACT_LAUNCH {
    let _ = tidebar.launcher_bridge.open_target(param)   // Taskmgr.exe / wt.exe / explorer.exe
} else if act == tidebar.desk_menu.ACT_TIDEBAR_CMD {
    if param == tidebar.desk_menu.CMD_EXIT {
        surv_restore_all()                     // 必须：恢复全部系统状态后再退出
        // 退出流程（close/cleanup）
    } else if param == tidebar.desk_menu.CMD_RESTORE_TASKBAR {
        // surv_restore_all() 已调用；若在替代模式需同步把任务栏模式回退 coexist
    } else if param == tidebar.desk_menu.CMD_TIDEBAR_SETTINGS {
        // 打开设置（panel_id=5 或设置窗口）
    } else if param == tidebar.desk_menu.CMD_TOGGLE_DARK {
        // 翻转 settings.Config.dark（跟随系统→深/浅），持久化并立即刷新风格
    } else if param == tidebar.desk_menu.CMD_ISLAND_DEFAULT {
        // 岛顺序：tidebar.island_order.default_order() → apply_to_arr + 持久化 island_order.order_to_json
    } else if param == tidebar.desk_menu.CMD_ISLAND_CW {
        // tidebar.island_order.rotate_order(cur, true)
    } else if param == tidebar.desk_menu.CMD_ISLAND_CCW {
        // tidebar.island_order.rotate_order(cur, false)
    } else if param == tidebar.desk_menu.CMD_RELOAD_CONFIG {
        // 重新读取 settings.Config 并刷新界面
    } else if param == tidebar.desk_menu.CMD_ABOUT {
        // 打开关于 / settings 关于页
    } else if param == tidebar.desk_menu.CMD_NEW_FOLDER
           || param == tidebar.desk_menu.CMD_NEW_TEXTFILE {
        // 宿主在桌面创建不重名的「新建文件夹」「新建文本文档.txt」（可用 std.sys.Fs；理想是 CSIDL_DESKTOPDIRECTORY 处理 OneDrive 桌面重定向）
    } else if param == tidebar.desk_menu.CMD_REFRESH_DESKTOP {
        // 原生 SHChangeNotify / 重绘桌面（现无导出，见 §4.4）
    }
}
```

### 4.4 诚实边界 / 现有能力缺口

- `ACT_LAUNCH` 用 `ShellExecuteW("open", target)`：`Taskmgr.exe`/`explorer.exe` 可解析；`wt.exe` 在未安装 Windows Terminal 的机器会失败，宿主应在启动前检查或回退 `powershell.exe`/`cmd.exe`（本模型不探测文件系统）。
- `CMD_NEW_FOLDER` / `CMD_NEW_TEXTFILE` / `CMD_REFRESH_DESKTOP` 无现成 native 导出；新文件可用 `std.sys.Fs` 在桌面目录创建（注意 `%USERPROFILE%\Desktop` 可能被 OneDrive 重定向，严格做法需 `SHGetKnownFolderPath(FOLDERID_Desktop)` 新 helper），刷新桌面理想用 `SHChangeNotify`（缺省不刷新用户也可手动 F5）。
- 桌面全局右键的触发点（桌面或 Dock 空白处）当前 `main.blood` 没有现成的"A-07 桌面全局菜单"分支（已有 `tb_menu` 是应用/分组右键菜单 `kind=1`）；Pass 3 需新增右键命中与菜单弹出分支，或复用/扩展 `win/comp_host.cpp` 的 `tb_menu` 本地号段（注意避开已有 100–189 / 200–313 等原生 cmd）。

---

## 5. 覆盖诚实声明（PRD 子项 vs 模型/宿主边界）

| PRD 子项 | 纯模型覆盖 | 仍需宿主 / 原生 / 实机验证 |
|---|---|---|
| B-04 右键固定/取消固定、固定列表持久化 | `ctx_items`/`ctx_plan`/`PinnedList`/JSON/拖拽重排 | 右键事件接线、UI 菜单绘制、`start_sections` 派生、`start_custom.json`/`start_pins.json` 原子写 |
| B-04 卸载（跳系统卸载设置/卸载字符串） | `CTX_UNINSTALL` 安全 plan：`ms-settings:appsfeatures` + `requires_confirm=true` | 用户确认对话框、真实跳转/卸载由宿主实现（自动化测试绝不真实卸载） |
| B-04 打开文件位置 / 管理员运行 | `OPEN_FOLDER_SELECT` / `RUN_AS` plan | 复用已有 `bridge_launch_ext.reveal/open_as` 接线 |
| B-04 固定到任务栏 | `SHELL_VERB` + `verb="taskbarpin"` + Win11 限制 note | **无现成 native 导出**；需新 helper 或提示用户手动固定 + 回读验证 |
| B-04 三个显示开关 | `StartCustomCfg` + JSON | 宿主按开关隐藏「最近添加/最常用/推荐文件」区块（现有 panel_start 仅 Pinned/Recent，推荐块尚未有 UI） |
| G-01 录制状态机 / 规范化显示 / 最少修饰 / 保留组合 / 紧急键双向保护 | 全部纯模型 + 30 测 | 设置页录制框接线（`ev.kind==8` 与 `bridge.Win.key_down` 取修饰）、`hotkey_table.rebind` + `hotkeys.json` 持久化、hook 侧生效实机验证 |
| G-01 冲突检测（含 Windows 保留键） | `check_conflict`/`conflict_owner`/`resolve_conflicts`（排除自身、别名/顺序/大小写规范化） | 宿主把当前启用表喂入、在 UI 展示 `error_text`/`system_reserved_reason` |
| X-09 Pin icons 配置 / 名称匹配 / 提升到可见区 / 溢出计数 / 组内拖拽排序 | 全部纯模型 + JSON + 20 测 | 快捷设置 "Pin icons" 选择 UI；Bar 上固定图标组绘制、拖动落点与持久化；`tray_pins.json` 保存 |
| X-09 修饰键点击矩阵 | `click_action` / `click_action_btn` + 常量 | 现有 `tb_tray_invoke`（左键）/`tb_tray_invoke_right`（属主右键）可直接接普通左右键；**双击、Ctrl+左键新窗口、结束进程（需 PID）、Ctrl/Shift 右键 Tidebar 菜单绘制** 需宿主/新原生能力；`win/input.cpp` 事件本身不带修饰位，现可用 `tb_key_down` 补读 |
| A-07 桌面全局右键菜单项/勾选/禁用/子菜单/动作映射 | `MenuSpec`/`items`/`action_of`/`ids_unique`/`needs_survival_restore`（21 项 + 14 测） | 右键触发点、菜单绘制（玻璃风格或原生）、`511–540` cmd 映射、关于/设置/重载/深色切换/岛顺序命令处理、退出与恢复走 `surv_restore_all()`、新建桌面项与刷新桌面原生实现、实机黑盒"新窗口/退出"验收 |

---

## 6. 验证记录

| 命令 | 结果 |
|---|---|
| `PYTHONUTF8=1 blood test -k start_custom` | `ok listed=0 picked=24 executed=24 passed=24 failed=0 skipped=0 refused=0` |
| `PYTHONUTF8=1 blood test -k hotkey_record` | `ok listed=0 picked=30 executed=30 passed=30 failed=0 skipped=0 refused=0` |
| `PYTHONUTF8=1 blood test -k tray_pins` | `ok listed=0 picked=20 executed=20 passed=20 failed=0 skipped=0 refused=0` |
| `PYTHONUTF8=1 blood test -k desk_menu` | `ok listed=0 picked=14 executed=14 passed=14 failed=0 skipped=0 refused=0` |
| `PYTHONUTF8=1 blood check` | `ok: check` |

无 `.cpp` 故无 `cl` 探针；未运行 `blood build` / 全量 `blood test` / 任何 GUI 验证脚本。详见 `status/mod-input-tray.md`。
