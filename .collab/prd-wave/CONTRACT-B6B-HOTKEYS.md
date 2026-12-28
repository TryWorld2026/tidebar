# CONTRACT B6b — PRD G-01 完整键盘快捷键表与「交还 Windows」开关模型

日期：2026-12-29 · 工作树 `C:/Users/18225/orca/workspaces/Tidebar/b6-start-plus`（分支 `TryWorld2026/b6-start-plus`，已 `git merge main` 对齐）
交付文件（仅新增，纯 Blood 模块，**无 bridge / 无 extern service / 无 needs**）：
- `src/hotkey_table.blood`（`namespace tidebar.hotkey_table`，23 条同文件测试）
- 共享：`CONTRACT-B6B-HOTKEYS.md`、`status/b6b-hotkey-table.md`

本模块只提供纯数据/判定；真正让「交还 Windows 后原生行为恢复」生效，必须把启用项同步给 C++ 钩子**在吞键之前**（见 §1，现有 `tb_hotkeys_config` 的粗粒度位不足以逐项交还，必须加 per-key allow mask）。

---

## 0. 模型 API 速查（`tidebar.hotkey_table`）

### 0.1 绑定与冲突

```blood
@derive(Copy) pub struct KeyCombo { mods: i32, vk: i32, tap_only: bool }
pub const M_SHIFT: i32 = 1   // == tidebar.hotkeys.MOD_SHIFT
pub const M_CTRL: i32 = 2    // == tidebar.hotkeys.MOD_CTRL
pub const M_ALT: i32 = 4     // == tidebar.hotkeys.MOD_ALT
pub const M_WIN: i32 = 8     // extra bit (hotkeys.blood carries Win as Shortcut.win)
```

- `combo(mods, vk)` 普通组合；`tap_combo()` = `{mods: M_WIN, vk: VK_LWIN, tap_only: true}`（Win 单按）。
- `combo_eq(a, b)` 字段严格相等；`combo_conflict(a, b)` 触发器等价：
  - 两个非单按组合：`mods` 与 `vk` 都相同才冲突（`Win+V` 与 `Win+Ctrl+V`、`Win+S` 与 `Win+Shift+S`、`Alt+Tab` 与 `Win+Alt+Tab` 均不冲突）；
  - 两个 `tap_only`：同属 Win 单按（`VK_LWIN` 与 `VK_RWIN` 等价）冲突；
  - `tap_only` 与非单按组合：**永不冲突**（单按要求 Win 期间无其它键）。
- `is_valid_combo(c)`：
  - `tap_only`：`mods == M_WIN` 且 `vk == VK_LWIN/VK_RWIN`；
  - 非单按：`vk` 非 0、非修饰键（Shift/Ctrl/Alt/Win/L*/R*），`mods` 在 `0..15`，且 `mods != 0` 或裸键为 `VK_SNAPSHOT`（PrintScreen）或 `F1..F24`。裸字母/数字/Enter/Tab/Esc 一律非法。
- `combo_text(c)`：`"Win+Ctrl+V"` / `"Ctrl+Alt+Shift+R"` / `"Win 单按"` / `"PrintScreen"`（常规 Windows 顺序 Win→Ctrl→Alt→Shift→key）。

### 0.2 动作表（36 个：32 固定 + 4 自定义）

| id | 常量 | 默认组合 | 说明 / 中文标签 |
|---|---|---|---|
| 1 | `ACT_START` | Win 单按（`tap_combo()`） | 开始菜单（Win 单按） |
| 2 | `ACT_START_ESC` | `Ctrl+Esc` | 开始菜单（Ctrl+Esc） |
| 3 | `ACT_SEARCH_S` | `Win+S` | 搜索 |
| 10..18 | `ACT_SLOT_1..9` / `slot_act(i)` | `Win+1..9` | 激活应用槽位 N |
| 20..28 | `ACT_SLOT_NEW_1..9` / `slot_new_act(i)` | `Win+Shift+1..9` | 打开槽位 N 新窗口 |
| 30 | `ACT_QUICK` | `Win+A` | 快捷设置 |
| 31 | `ACT_HOME_NOTIF` | `Win+N` | Home 通知列表 |
| 32 | `ACT_VOLUME_MIX` | `Win+Ctrl+V` | 每应用音量与输出设备 |
| 33 | `ACT_TRAY_KB` | `Win+B` | 托盘键盘聚焦 |
| 34 | `ACT_CLIP` | `Win+V` | 剪贴板历史 |
| 35 | `ACT_ALTTAB` | `Alt+Tab` | 窗口切换器 |
| 36 | `ACT_ALTTAB_ALL` | `Win+Alt+Tab` | 全窗口整理切换器（blood-bar） |
| 37 | `ACT_FOCUS` | `Ctrl+Alt+F` | 专注模式 |
| 38 | `ACT_SHOT` | `Win+Shift+S` | 截图（可禁用或改到 `PrintScreen`；默认不占 PrintScreen） |
| 39 | `ACT_EYEDROP` | `Win+Shift+C` | 屏幕取色 |
| 40 | `ACT_RESTORE_ALL` | `Ctrl+Alt+Shift+R` | 紧急恢复全部（**不可禁用**，可改键） |
| 50..53 | `ACT_CUSTOM_1..4` / `custom_act(i)` | `Ctrl+Alt+1..4` | 自定义热键（默认 `enabled=0`） |

辅助：`action_count()` = 36；`action_at(i)` 稠密索引→动作 id；`index_of(act)`；`is_valid_action`；`is_custom_action`；`is_fixed_critical(act)` **仅** `ACT_RESTORE_ALL` 为 true；`slot_index(act)`（仅 `ACT_SLOT_1..9` 返回 0..8，其它 -1）；`slot_new_index(act)`；`default_combo(act)`；`label_zh(act)` / `label_en(act)`。

> 默认值口径：`ACT_VOLUME_MIX` 采用 **`Win+Ctrl+V`**（PRD G-01 原文与现有 `hotkeys.blood` 的 `ACT_MIXER` 一致；任务示例文字中的 `Ctrl+Alt+Win+V` 视为笔误，可用 `rebind` 任意改键）。`ACT_SHOT` 默认 `Win+Shift+S`（PrintScreen 默认不绑定、留给 Windows；可禁用交还 Snipping Tool，或 `rebind` 到 `combo(0, VK_SNAPSHOT)`）。

### 0.3 运行时表与判定

```blood
pub struct Table {
    enabled: Vec<i32>   // 0/1，长度 64，按动作 id 直接下标
    mods_arr: Vec<i32>
    vk_arr: Vec<i32>
    tap_arr: Vec<i32>
}
pub fn table_default() -> Table
pub fn get_combo(t, act) -> KeyCombo
pub fn is_enabled(t, act) -> bool
pub fn set_enabled(mut t, act, on: bool) -> bool
pub fn rebind(mut t, act, c: KeyCombo) -> i32
pub fn should_handle(t, c: KeyCombo) -> i32
pub fn tables_equal(a, b) -> bool
pub fn sanitize_table(mut t)
```

- `table_default()`：32 个固定动作 `enabled=1`（恢复键强制 1），4 个自定义槽位 `enabled=0`，组合取 `default_combo`。
- `is_enabled(t, ACT_RESTORE_ALL)` 恒为 `true`。
- `set_enabled(mut t, act, on) -> bool`：
  - `ACT_RESTORE_ALL`：`on=false` → 返回 `false` 并保持 `enabled=1`；`on=true` 返回 `true`；
  - 非法动作 → `false`；
  - `on=true` 且组合与另一条**启用中**的动作冲突 → 返回 `false`（保持禁用）；
  - 其它合法情况切换并返回 `true`。禁用后该组合立即空闲（可被别的动作重绑）。
- `rebind(mut t, act, c) -> i32`：
  - `0` (`REBIND_OK`) 成功；`1` (`REBIND_CONFLICT`) 与另一条**启用中**动作冲突（禁用项不占组合）；`2` (`REBIND_INVALID`) 非法动作或非法组合；`3` (`REBIND_PROTECTED`) 用非法/空组合清空 `ACT_RESTORE_ALL`。
  - 不改变 `enabled`（`ACT_RESTORE_ALL` 恒保持启用）；禁用的自定义槽改键后仍需 `set_enabled(true)` 才生效。
  - `ACT_RESTORE_ALL` 可以改到合法且不冲突的新组合。
- `should_handle(t, c) -> i32`：`ACT_RESTORE_ALL` 优先检查且永不失效；否则返回第一个启用且触发器匹配的动作 id；未匹配/已禁用/非法 → `ACT_NONE(0)` = **钩子与主循环必须放行、不消费**。
- `sanitize_table`：紧急键始终启用并保证有效组合；启用项之间若冲突，后序项回退到默认组合，仍冲突则禁用（确定、无歧义）。
- `to_json(t)` / `from_json(s)`：见 §2。

**已测关键点（23 条 `-k hotkey_table`）**：默认映射与合法性、默认互不冲突、Win 单按 vs Win+组合不冲突、`Win+V`/`Alt+Tab`/`Win 单按`/`Win+S`/`Win+Shift+S`/槽位禁用后 `should_handle=0`、恢复键全禁仍命中且不可禁用只能改键、冲突检测忽略禁用项、重绑不改变 enabled、JSON 往返/坏 JSON 回默认/越界 act 忽略/恢复键强制开启/手改重复触发器修复。

---

## 1. 钩子接线 — 「交还 Windows」的正确闭环（核心）

### 1.1 现状与问题

`win/hotkeys.cpp` 的钩子线程在 `ll_proc` 里直接 `return 1` 吞键，`tb_hotkeys_config` 只有粗粒度位：
`1 Win tap / 2 Alt+Tab / 4 shot(Alt+Shift+S & Win+Shift+S) / 8 Win+V / 16 Tidebar-owned Win+key / 32 PrintScreen / 64 switcher`。

如果只在 Blood 里 `should_handle==0` 就忽略事件，C++ 已经吞掉的键不会回到 Windows（例如关掉 `ACT_CLIP` 后 Win+V 不开面板也不弹系统剪贴板）。而且位 16 会让 `owns_win_combo` 继续吞掉所有 Win+S/A/N/B/1..9/V，无法逐键交还。另外当前钩子**没有任何 Ctrl+Esc、Ctrl+Alt+Shift+R 或自定义普通组合的捕获**。

### 1.2 最小正确方案：per-vk allow mask + 普通组合事件

新增 `tb_hotkeys_allow(vk, mask16)`：Blood 每次表变化时把 `hotkey_table` 的**启用中**组合编译成每个 vk 的 16 位掩码（低 8 位 = 无 Win 组合，位号 = `mods & 7`；高 8 位 = Win 组合，位号 = `8 + (mods & 7)`；mods 位 `1 Shift / 2 Ctrl / 4 Alt`）。钩子只吞掩码允许的组合，其余 `CallNextHookEx` 原样交给 Windows。

#### (a) `win/hotkeys.cpp` 精确补丁（最小改动）

1) 事件 kind / config 常量（放在 `K_SW_KEY`、`CFG_DEFAULT` 附近）：

```cpp
constexpr int32_t K_PLAIN_COMBO = 9;     // G-01 non-Win combo allowed by the allow mask
constexpr int32_t CFG_PLAIN_TABLE = 128; // bit7: consume plain combos in g_allow
```

2) 全局 allow 表与判定（放在 `volatile LONG g_cfg = CFG_DEFAULT;` 附近）：

```cpp
// G-01 per-key allow masks written by tb_hotkeys_allow().
// bits 0..7  = plain (no Win) combos, bit index = mods & 7 (1 shift, 2 ctrl, 4 alt);
// bits 8..15 = Win+key combos, bit index = 8 + (mods & 7).
volatile LONG g_allow[256] = {};

bool win_allowed(int vk, int mods) {
    if (vk < 0 || vk > 255) return false;
    const LONG m = InterlockedCompareExchange(&g_allow[vk], 0, 0);
    return (m & (1 << (8 + (mods & 7)))) != 0;
}

bool plain_allowed(int vk, int mods) {
    if (vk < 0 || vk > 255) return false;
    const LONG m = InterlockedCompareExchange(&g_allow[vk], 0, 0);
    return (m & (1 << (mods & 7))) != 0;
}
```

3) 把 `owns_win_combo(int vk, int mods)` 的函数体替换为（保留函数名以免改调用点；旧硬编码表停用）：

```cpp
bool owns_win_combo(int vk, int mods) {
    return win_allowed(vk, mods);
}
```

> 这样 `Win+1..9`、`Win+Shift+1..9`、`Win+S/A/N/B/V`、`Win+Ctrl+V`、`Win+Alt+Tab`（注意旧实现遇到 `ALT` 直接返回 false，现在由掩码决定，可支持 Win+Alt+Tab）都逐键可控；禁用某项后对应位为 0 → 钩子走到 `push_event(K_WIN_COMBO...)` 后 `CallNextHookEx`，事件不会被 Blood 处理，键回到 Windows。
>
> 防御加固（推荐一并加，避免 integrator 漏改旧 `config(11)` 时仍误吞）：给旧硬编码路径也加掩码判定——
> - `g_win_down` 分支里 `own_v` 末尾加 `&& win_allowed(vk, mods)`；`own_shot` 末尾加 `&& win_allowed(vk, mods)`；
> - 非 Win 分支的 `Alt+Shift+S` 条件末尾加 `&& plain_allowed(vk, mods)`；`VK_SNAPSHOT` 条件末尾加 `&& plain_allowed(vk, mods)`。
> 这样即使 `CFG_WIN_V(8)/CFG_SHOT(4)/CFG_PRINTSCREEN(32)` 还开着，已禁用项也不会被吞。

4) 普通（无 Win）组合分支：插在 `ll_proc` 非 Win key-down 段、Alt+Tab 分支之后、`if ((cfg & CFG_SWITCHER) != 0) {...}` 之前（`!g_win_down` 守卫保证 Win 按住时仍由上面的 Win 分支处理）：

```cpp
    // G-01: plain combos allowed by the hotkey_table mask: Ctrl+Esc start, emergency
    // Ctrl+Alt+Shift+R, focus/custom chords, Alt+Shift+S / PrintScreen when explicitly bound.
    // Checked before CFG_SWITCHER so the mandatory emergency chord also fires in modal loops.
    if (((cfg & CFG_PLAIN_TABLE) != 0) && !g_win_down && plain_allowed(vk, mods)) {
        push_event(K_PLAIN_COMBO, vk, mods, ts_ms);
        g_swallowed[vk] = true;
        return 1;
    }
```

`!g_win_down` 保证 Win 按住时走下面的 `if (g_win_down)` 分支（Win+Ctrl+Alt+Shift+R 不会误当纯组合，也不会产生双触发）。

说明：
- `Ctrl+Esc` 走此分支 → 事件 `(kind=9, vk=0x1B, flags=2)`；禁用 `ACT_START_ESC` 时掩码不含该位 → 落回原 `VK_ESCAPE` 观察分支并 `CallNextHookEx`，Windows 原生开始菜单恢复。
- `Ctrl+Alt+Shift+R` 走此分支（flags=7, vk=0x52）；即使其它全部禁用也始终在掩码中。
- `Alt+Shift+S` / 裸 `PrintScreen` 若被用户绑定也走此分支（`flags` 1..7 / 0，`vk=0x53` / `0x2C`）。
- 建议 Blood 侧把 `CFG_WIN_V(8)`、`CFG_SHOT(4)`、`CFG_PRINTSCREEN(32)` 设为 0，让 `Win+V`、`Win+Shift+S` 统一走 `CFG_WIN_TABLE` + allow mask（避免旧硬编码分支再吞掉已禁用键）。旧位仍保留兼容，但 `hk_apply` 不再设置它们。

5) 导出 `tb_hotkeys_allow`（`extern "C"` 里 `tb_hotkeys_config` 附近）：

```cpp
// G-01 per-vk allow mask: bits 0..7 plain combos, bits 8..15 Win+key combos.
// Returns the previous mask. Called from the UI thread; the hook reads atomically.
__declspec(dllexport) int32_t tb_hotkeys_allow(int32_t vk, int32_t mask16) {
    if (vk < 0 || vk > 255) return 0;
    return static_cast<int32_t>(InterlockedExchange(&g_allow[vk], static_cast<LONG>(mask16 & 0xFFFF)));
}
```

6) `src/hotkeys_bridge.blood` 的 `extern service Native` 加一行：

```blood
    // G-01 per-vk allow mask: bits 0..7 plain combos, bits 8..15 Win+key combos.
    fn allow(vk: i32, mask16: i32) -> i32 = "tb_hotkeys_allow";
```

### 1.3 `main.blood` 同步 allow 掩码 + config 位

在 `main.blood` 增加：

```blood
// B6b / G-01: compile the enabled hotkey_table bindings into the hook's per-vk allow masks
// and config bits. Disabled actions clear their bits -> ll_proc passes the key to Windows.
priv fn hk_apply(t: tidebar.hotkey_table.Table) needs { tidebar.bridge_keys.Native } {
    let masks: Vec<i32> = Vec.new()
    let vi: i32 = 0
    while vi < 256 {
        masks.push(0)
        vi += 1
    }
    let any_win = false
    let any_plain = false
    let ai: i32 = 0
    while ai < tidebar.hotkey_table.action_count() {
        let act = tidebar.hotkey_table.action_at(ai)
        if tidebar.hotkey_table.is_enabled(t, act) {
            let c = tidebar.hotkey_table.get_combo(t, act)
            if !c.tap_only && c.vk > 0 && c.vk < 256 {
                let extra = c.mods & (tidebar.hotkey_table.M_SHIFT | tidebar.hotkey_table.M_CTRL | tidebar.hotkey_table.M_ALT)
                let bit = 1 << extra
                let u = c.vk.to_u64()
                if (c.mods & tidebar.hotkey_table.M_WIN) != 0 {
                    masks[u] = masks[u] | (bit << 8)
                    any_win = true
                } else if act != tidebar.hotkey_table.ACT_ALTTAB {
                    // Alt+Tab stays on CFG_ALT_TAB so disabling it hands back to Windows.
                    masks[u] = masks[u] | bit
                    any_plain = true
                }
            }
        }
        ai += 1
    }
    vi = 0
    while vi < 256 {
        let _ = tidebar.bridge_keys.Native.allow(vi, masks[vi.to_u64()])
        vi += 1
    }
    let sc = tidebar.hotkey_table.get_combo(t, tidebar.hotkey_table.ACT_START)
    let f0 = if tidebar.hotkey_table.is_enabled(t, tidebar.hotkey_table.ACT_START) && sc.tap_only { 1 } else { 0 }
    let f1 = if tidebar.hotkey_table.is_enabled(t, tidebar.hotkey_table.ACT_ALTTAB) { 2 } else { 0 }
    let f4 = if any_win { 16 } else { 0 }
    let f7 = if any_plain { 128 } else { 0 }
    let _ = tidebar.bridge_keys.Native.config(f0 | f1 | f4 | f7)
}
```

要点：
- `ACT_ALTTAB` 归 `CFG_ALT_TAB`（2），不写入 plain 掩码；禁用后钩子直接放行 Alt+Tab。
- `ACT_CLIP` 等 Win 项写入 `win` 掩码；禁用后 `CFG_WIN_TABLE` 仍可能开着（其它项需要），但该键位为 0 → 钩子不吞。
- `ACT_START` 仅在绑定仍是 `tap_only` 时置 `CFG_WIN_TAP`；若用户把它改到普通组合，Win 单按即交还 Windows。
- `CFG_WIN_V/CFG_SHOT/CFG_PRINTSCREEN` 始终为 0（全部走掩码），避免旧分支误吞。
- 调用时机：`install()` 之后、加载 `hotkeys.json` 之后、每次 `set_enabled`/`rebind` 后、`switcher_run` 退出后。

### 1.4 `main.blood` 事件解码 → `should_handle`

```blood
// B6b / G-01: map a hook event to the KeyCombo used by hotkey_table.
priv fn hk_event_combo(he: tidebar.hotkeys.HotkeyEvent) -> tidebar.hotkey_table.KeyCombo {
    if he.kind == tidebar.hotkeys.EV_WIN_TAP { return tidebar.hotkey_table.tap_combo() }
    if he.kind == tidebar.hotkeys.EV_WIN_COMBO {
        return tidebar.hotkey_table.combo(he.flags | tidebar.hotkey_table.M_WIN, he.vk)
    }
    if he.kind == 9 { // K_PLAIN_COMBO
        return tidebar.hotkey_table.combo(he.flags, he.vk)
    }
    if he.kind == tidebar.hotkeys.EV_ALT_TAB {
        return tidebar.hotkey_table.combo(tidebar.hotkey_table.M_ALT, tidebar.hotkeys.VK_TAB)
    }
    if he.kind == tidebar.hotkeys.EV_WIN_V {
        return tidebar.hotkey_table.combo(tidebar.hotkey_table.M_WIN, tidebar.hotkeys.VK_V)
    }
    if he.kind == tidebar.hotkeys.EV_SHOT {
        if he.flags == 0 { return tidebar.hotkey_table.combo(tidebar.hotkey_table.M_ALT | tidebar.hotkey_table.M_SHIFT, tidebar.hotkeys.VK_S) }
        if he.flags == 1 { return tidebar.hotkey_table.combo(tidebar.hotkey_table.M_WIN | tidebar.hotkey_table.M_SHIFT, tidebar.hotkeys.VK_S) }
        if he.flags == 2 { return tidebar.hotkey_table.combo(0, tidebar.hotkeys.VK_SNAPSHOT) }
    }
    tidebar.hotkey_table.combo(0, 0)
}
```

把现有 `match hint { ... }` 改为先算 `hk_act = tidebar.hotkey_table.should_handle(hk_table, hk_event_combo(he))`，`hk_act == ACT_NONE` 直接跳过（**此时钩子未吞键**），其余按动作分发。动作 → 现有 main 能力对照：

| 动作 | 接线（现有 API） |
|---|---|
| `ACT_START` / `ACT_START_ESC` | 开/关开始面板：`panel_id == 1` 时关闭；否则复用现在 WinTap 分支的打开代码（`panel_id=1`, `panel_w/h = panel_start.W/H`, `sm_query=""`, `set_key_mode(1)`；首次扫描同上） |
| `ACT_SEARCH_S` | 同上打开开始面板并聚焦搜索框（`sm_query=""`, `set_key_mode(1)`，`repaint=true`） |
| `ACT_SLOT_1..9` | `tidebar.bridge.Win.group_action(tidebar.hotkey_table.slot_index(act), 1)`（`tb_group_action` action 1 = 激活/最小化切换，ghost 槽位会自动启动）；`refresh_ms = 160` |
| `ACT_SLOT_NEW_1..9` | `group_action(slot_new_index(act), 6)`（action 6 = `launch_new_instance` 新窗口）；`refresh_ms = 240` |
| `ACT_QUICK` | `panel_id = 2`, `panel_w/h = panel_quick.W/H`, `set_key_mode(0)` |
| `ACT_HOME_NOTIF` | 现有 Home=8 / 通知中心=11：打开通知列表用 `panel_id = 11`（或 `panel_id = 8` 后切通知视图，若后续 Home 加通知 tab） |
| `ACT_VOLUME_MIX` | 合入 S5 后：`panel_id = 12`, `panel_w/h = panel_audio.W/H`，按 `CONTRACT-S5-AUDIO.md §2.3` 刷新 `au_*` 快照；未合入时先打开快速设置 `panel_id = 2` 兜底 |
| `ACT_TRAY_KB` | 复用 `cmd == 290` 的托盘快照代码：`tr_avail/refresh → tr_names/tr_kinds/tr_order`, `tr_sel = 0`, `panel_id = 10`, `panel_w/h = panel_tray.W/H`, `set_key_mode(1)`；后续方向键/Enter 已由 `panel_id == 10` 分支处理（Shift+F10 菜单可加：`tidebar.bridge_tray.Native.invoke`/右键事件） |
| `ACT_CLIP` | `panel_id = 3`, `panel_w/h = panel_clipboard.W/H`, 重置 `cl_query/cl_filter/cl_sel/cl_scroll`, `set_key_mode(1)` |
| `ACT_ALTTAB` | 现有 `switcher_run(...)`（保持 `panel_id == 0 && !drag_active` 守卫） |
| `ACT_ALTTAB_ALL` | 全窗口整理：调用 `switcher_run` 的全量模式（不按 Bar 槽位过滤）或先 `Win.group_action(0, 1)`? 建议后续给 `switcher_run` 加 `all_windows: bool`（`true` 时保留所有窗口、忽略槽位过滤），此处先按现有 switcher 调起并在契约注明待补全窗口列表 |
| `ACT_FOCUS` | 专注模式：复用 `panel_timer` 的专注/番茄状态（`tm_tab=1`; `tidebar.panel_timer.click(...)` 或 `pm.running` 翻转；打开面板 `panel_id=4`） |
| `ACT_SHOT` | 复用现有截图触发（`cmd == 285` / quick `qid == 902` 的 `bridge_shot.Native.grab()` 流程） |
| `ACT_EYEDROP` | 复用 `cmd == 232` 的 `tidebar.bridge.Win.pick_screen_color()`（成功则更新 `accent_mode=3` / `accent_hex` / `persist`） |
| `ACT_RESTORE_ALL` | 见 §1.5 |
| `ACT_CUSTOM_1..4` | 默认/暂不绑定 UI：可开设置页或忽略（`repaint=true`） |

### 1.5 模态切换器与紧急恢复键 `Ctrl+Alt+Shift+R`

紧急键要求「不可被禁用，用户可改键」，且要在模态卡死场景仍可触发：
1. 钩子必须在 `CFG_SWITCHER` 分支**之前**检查 plain 掩码（§1.2 步骤 4 已按此顺序）；`switcher_run` 进入时把 config 设为 `75` 会清掉 `CFG_PLAIN_TABLE(128)` → 改为 `75 | 128`，退出清理时把 `config(11)` 替换为 `hk_apply(hk_table)`（可传 `hk_table` 进 `switcher_run` 或将清理移回调用处）。
2. `switcher_run` 事件循环先处理 `K_PLAIN_COMBO` 命中恢复键（为避免丢事件，让 `switcher_run` 返回 `bool` = 是否请求紧急恢复）：

```blood
// 调用点（main.blood WinTap/AltTab 附近）：
//   if switcher_run(swp, reduced, cur_period, hk_table) { hk_restore_all(...) }
priv fn switcher_run(p: tidebar.palette.Palette, reduced: bool, cur_period: f32,
                     hk_table: tidebar.hotkey_table.Table) -> bool {
    ...
    let restore_req = false
    let _ = tidebar.bridge_keys.Native.config(75 | 128) // keep CFG_PLAIN_TABLE for the emergency chord
    ...
    while hkevs... {
        let he = hkevs[hki]
        if he.kind == 9 {
            let hc = tidebar.hotkey_table.combo(he.flags, he.vk)
            if tidebar.hotkey_table.should_handle(hk_table, hc) == tidebar.hotkey_table.ACT_RESTORE_ALL {
                restore_req = true
                done = true
                // 不 commit；直接退出循环
            }
        } else if he.kind == tidebar.hotkeys.EV_ALT_TAB { ... } // 原分支
        ...
    }
    ...
    hk_apply(hk_table) // 替换原 config(11)，恢复由 hotkey_table 计算的 config + allow mask
    ...
    restore_req
}
```

恢复动作本身（由 integrator 实现）：关闭面板/浮层（`panel_id = 0`, `pan_vis = 0`?, `prev_on = false`, `ov_on = false`），退出托盘/截图模态，`tidebar.bridge.Win.set_key_mode(0)`，`tidebar.bridge.Win.unhide_all()`，`tidebar.bridge.Win.set_bar_visible(1)`，刷新窗口与 `hk_apply(hk_table)`。若需要「Dock 线程完全卡死」的最终保底，还需 C++ 看门狗（不在本纯模型范围，契约如实标注）。

---

## 2. 持久化 `%APPDATA%\Tidebar\hotkeys.json`

模型：`to_json(t) -> str` / `from_json(s) -> Table`。JSON 形状（`version` 必须为 1，36 行按动作表顺序）：

```json
{"version":1,"bindings":[
  {"act":1,"enabled":1,"mods":8,"vk":91,"tap":1},
  {"act":3,"enabled":1,"mods":8,"vk":83,"tap":0},
  {"act":34,"enabled":0,"mods":8,"vk":86,"tap":0}
]}
```

- 坏 JSON / 非对象 / `version != 1` / 缺字段 → `table_default()`。
- 未知 `act` 行忽略（不崩溃）；非法组合行忽略（该动作保持默认）；`ACT_RESTORE_ALL` 无论文件 `enabled` 为何都强制 `enabled=1` 且组合非法时回落默认。
- 手改出的重复触发器由 `sanitize_table` 修复：后序启用项回退默认组合，仍冲突则禁用；紧急键优先。

`main.blood` 加载/保存片段（放在 `settings` 加载之后、`config` 之前或紧随其后）：

```blood
priv fn hk_path() -> str needs { std.sys.Env } {
    match std.sys.Env.var("APPDATA") {
        .Some(base) => "$base\\Tidebar\\hotkeys.json",
        .None => "",
    }
}

priv fn hk_load() -> tidebar.hotkey_table.Table needs { std.sys.Env, std.sys.Fs } {
    let p = hk_path()
    if p == "" { return tidebar.hotkey_table.table_default() }
    if !(std.sys.Fs.exists(p) ?? false) { return tidebar.hotkey_table.table_default() }
    let text = std.sys.Fs.read_text(p) ?? ""
    tidebar.hotkey_table.from_json(text)
}

priv fn hk_save(t: tidebar.hotkey_table.Table)
    needs { std.sys.Env, std.sys.Fs, std.mem.Arena, tidebar.bridge.Win } {
    let p = hk_path()
    if p == "" { return }
    let dir = match std.sys.Env.var("APPDATA") {
        .Some(base) => "$base\\Tidebar",
        .None => "",
    }
    if dir != "" { let _ = std.sys.Fs.make_dir_all(dir) ?? () }
    let text = tidebar.hotkey_table.to_json(t)
    let cp = std.ffi.CStr.from_str(p) catch { std.Malformed {} => c"" }
    let ct = std.ffi.CStr.from_str(text) catch { std.Malformed {} => c"" }
    let _ = tidebar.bridge.Win.write_atomic(cp.as_ptr(), cp.len(), ct.as_ptr(), ct.len())
}
```

`run_app` 状态（在 `let cfg = ...` 附近）：`let hk_table = hk_load()`；在 `bridge_keys.Native.install()` 与现有 `config(11)` 之后调用 `hk_apply(hk_table)`（覆盖旧 config(11)）。每次改开关/改键后：`hk_save(hk_table)` + `hk_apply(hk_table)`。

---

## 3. 设置面板「快捷键与隐私」页 — 完整 36 项表格 + 逐项开关

S7 `panel_settings` 当前页 5 用 `shortcut_rows()` 只显示 12 行静态概览（`tidebar.hotkeys.default_table`），没有开关/改键。建议在 `src/panel_settings.blood` 末尾追加以下函数（保留旧 `draw`/`hit` 兼容；integrator 在 main 中接新版调用）：

```blood
// ---- B6b / G-01: full hotkey table page (12 rows per page, 3 pages = 36 actions) ----
pub const HK_PAGE_SIZE: i32 = 12
pub const ID_HK_PREV: i32 = 2900
pub const ID_HK_NEXT: i32 = 2901
pub const ID_HK_TOGGLE_BASE: i32 = 3000 // 3000 + dense action index (0..35)

pub fn hk_pages() -> i32 {
    (tidebar.hotkey_table.action_count() + HK_PAGE_SIZE - 1) / HK_PAGE_SIZE
}

fn hk_nav_rect(which: i32) -> Rect {
    let x0 = CONTENT_X + CONTENT_W - 86.0
    rect(x0 + which.to_f32() * 46.0, 94.0, 40.0, 20.0)
}

pub fn hk_hit_ex(x: f32, y: f32, page: i32) -> i32 {
    if x < 0.0 || y < 0.0 || x >= W || y >= H { return ID_NONE }
    if inside(hk_nav_rect(0), x, y) { return ID_HK_PREV }
    if inside(hk_nav_rect(1), x, y) { return ID_HK_NEXT }
    let pg = if page < 0 || page >= hk_pages() { 0 } else { page }
    let base = pg * HK_PAGE_SIZE
    let i: i32 = 0
    while i < HK_PAGE_SIZE {
        let idx = base + i
        if idx >= tidebar.hotkey_table.action_count() { break }
        if inside(shortcut_cell(i), x, y) { return ID_HK_TOGGLE_BASE + idx }
        i += 1
    }
    ID_NONE
}

// -1 = not a pager click; otherwise the new page (wraps).
pub fn hk_click_page(id: i32, page: i32) -> i32 {
    let n = hk_pages()
    if id == ID_HK_PREV {
        let p = page - 1
        return if p < 0 { n - 1 } else { p }
    }
    if id == ID_HK_NEXT {
        let p = page + 1
        return if p >= n { 0 } else { p }
    }
    -1
}

pub fn draw_hk_table_rows(px: f32, py: f32, p: tidebar.palette.Palette,
                          t: tidebar.hotkey_table.Table, page: i32, hover_id: i32)
    needs { tidebar.bridge.Win, std.mem.Arena } {
    let pg = if page < 0 || page >= hk_pages() { 0 } else { page }
    let base = pg * HK_PAGE_SIZE
    // pager: ‹ 1/3 ›
    let prev = hk_nav_rect(0)
    let next = hk_nav_rect(1)
    tidebar.draw.rr(px + prev.x, py + prev.y, prev.w, prev.h, 8.0,
                    if hover_id == ID_HK_PREV { hover_bg(p) } else { card_bg(p) })
    tidebar.draw.label("‹", px + prev.x, py + prev.y, prev.w, prev.h, 13.0, p.text, 1, 1)
    tidebar.draw.rr(px + next.x, py + next.y, next.w, next.h, 8.0,
                    if hover_id == ID_HK_NEXT { hover_bg(p) } else { card_bg(p) })
    tidebar.draw.label("›", px + next.x, py + next.y, next.w, next.h, 13.0, p.text, 1, 1)
    tidebar.draw.label("${pg + 1} / ${hk_pages()}", px + next.x - 150.0, py + prev.y,
                       100.0, prev.h, 10.5, p.dim, 2, 1)
    let i: i32 = 0
    while i < HK_PAGE_SIZE {
        let idx = base + i
        if idx >= tidebar.hotkey_table.action_count() { break }
        let act = tidebar.hotkey_table.action_at(idx)
        let c = shortcut_cell(i)
        if (i % SH_COL_ROWS) > 0 { rule(px, py, c.x, c.y, c.w, line_bg(p)) }
        let hot = hover_id == ID_HK_TOGGLE_BASE + idx
        if hot && act != tidebar.hotkey_table.ACT_RESTORE_ALL {
            tidebar.draw.rr(px + c.x - 4.0, py + c.y + 1.0, c.w + 8.0, c.h - 2.0, 8.0, hover_bg(p))
        }
        let cb = tidebar.hotkey_table.get_combo(t, act)
        let combo = tidebar.hotkey_table.combo_text(cb)
        let on = tidebar.hotkey_table.is_enabled(t, act)
        let ccol = if on { p.text } else { p.dim }
        tidebar.draw.label(combo, px + c.x, py + c.y, 86.0, c.h, 10.0, ccol, 0, 0)
        let lab = tidebar.panel_start.fit_text(tidebar.hotkey_table.label_zh(act), c.w - 124.0, 10.5)
        tidebar.draw.label(lab, px + c.x + 88.0, py + c.y, c.w - 124.0, c.h, 10.5, p.dim, 0, 0)
        if act == tidebar.hotkey_table.ACT_RESTORE_ALL {
            tidebar.draw.label("锁", px + c.x + c.w - 26.0, py + c.y, 26.0, c.h, 10.5, p.accent, 2, 0)
        } else {
            tidebar.draw.label(if on { "开" } else { "关" }, px + c.x + c.w - 26.0, py + c.y,
                               26.0, c.h, 10.5, if on { p.accent } else { p.dim }, 2, 0)
        }
        i += 1
    }
}
```

接线（以当前 `main.blood` 旧 settings API 为例；若已应用 S7 的 `SetState/hit_ex/draw_ex`，把同样的调用放到新 draw 的 `page == 5` 分支）：

1. 状态：`let hk_table = hk_load()`；`let set_hk_page: i32 = 0`。
2. 绘制（`panel_settings.draw(...)` 之后、仅 `set_page == 5`）：
   - 旧版/新版 `draw_shortcuts_privacy` 中删掉原静态 `shortcut_rows()` 循环，改为调用 `draw_hk_table_rows(px, py, p, t, page, hover_id)`（给 `draw_shortcuts_privacy` 增加 `t`/`page` 参数；旧 `draw` 兼容入口传 `tidebar.hotkey_table.table_default(), 0`）。
   - 或保留旧卡并把新卡插到 `SH_CARD_Y` 同位置覆盖（不推荐重叠）。推荐直接替换那 14 行。
3. 命中/点击（`panel_id == 5` 且 `set_page == 5`，在现有 `sid = hit(...)` 之前判断；事件坐标用 `ev.x - pf_ev.rect.x`）：

```blood
let hx = ev.x - pf_ev.rect.x
let hy = ev.y - pf_ev.rect.y
let hid = tidebar.panel_settings.hk_hit_ex(hx, hy, set_hk_page)
if hid == tidebar.panel_settings.ID_HK_PREV || hid == tidebar.panel_settings.ID_HK_NEXT {
    set_hk_page = tidebar.panel_settings.hk_click_page(hid, set_hk_page)
    repaint = true
} else if hid >= tidebar.panel_settings.ID_HK_TOGGLE_BASE {
    let idx = hid - tidebar.panel_settings.ID_HK_TOGGLE_BASE
    let act = tidebar.hotkey_table.action_at(idx)
    if act != tidebar.hotkey_table.ACT_NONE && act != tidebar.hotkey_table.ACT_RESTORE_ALL {
        let want = !tidebar.hotkey_table.is_enabled(hk_table, act)
        if tidebar.hotkey_table.set_enabled(mut hk_table, act, want) {
            hk_save(hk_table)
            hk_apply(hk_table)
            repaint = true
        }
    }
}
```

4. 滚轮翻页（`panel_id == 5`、`ev.kind == 5`）：`set_hk_page = if ev.wheel < 0 { ...next } else { ...prev }`（clamp）。
5. 改键（可选二阶段）：保持 `hk_rebind_act: i32 = -1`；点击/双击某行（或按 Enter）进入捕获，下一次普通键盘事件用 `KeyCombo { mods: 当前修饰键, vk, tap_only: false }` 调 `rebind(mut hk_table, act, c)`；`0` 成功则 `hk_save + hk_apply`，`1` 显示「与其它快捷键冲突」，`3` 维持恢复键。当前模型已完整支持，UI 捕获可在后续接 `Win.key_down`/hook `K_PLAIN_COMBO`。

**完整表格可读性**：36 行 = 3 页 × 12 行（2 列 × 6 行），每行显示 `combo_text`、中文标签、开关状态（`开/关/锁`）；恢复键行右侧固定「锁」，点击不改变启用状态。若需要单页显示全部 36 项，可改为独立快捷键说明面板/更高卡片并加滚动，本模型无需改动。

---

## 4. 安全与验收说明

- **纯模块**：`src/hotkey_table.blood` 无 `needs`、无 extern、无 I/O、无系统调用；只会被 `main` / 设置页读取。
- **交还 Windows**：`should_handle` 返回 `ACT_NONE` 的语义是「不消费」；必须配合 §1 的 C++ allow mask（否则钩子已吞键）。禁用 `ACT_CLIP`/`ACT_ALTTAB`/`ACT_START`/`ACT_SEARCH_S`/`ACT_SHOT` 后对应 Windows 原生 Win+V / Alt+Tab / Win 单按 / Win+S / Win+Shift+S 恢复。
- **紧急恢复**：`ACT_RESTORE_ALL` 在模型层不可禁用、可改键；钩子层 plain 掩码优先于 `CFG_SWITCHER`，保证模态切换器内也可触发；Dock 线程完全死锁的看门狗不在本模块范围（需另加 C++/外部 watchdog）。
- **注册表/卸载**：与 B6 的 `uninstall` 无关，不触碰网络、不写系统设置，只写 `%APPDATA%\Tidebar\hotkeys.json`。
- 验证：`blood check` ok；`blood test -k hotkey_table` 23/23；全量 `blood test` 待安静窗口后补跑（见 status）。
