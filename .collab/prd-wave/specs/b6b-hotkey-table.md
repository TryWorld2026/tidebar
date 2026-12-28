这是你（B6 worker）的后续任务（同一工作树 `C:/Users/18225/orca/workspaces/Tidebar/b6-start-plus`）。你的 B6 已合入 main。先 `git status` 确认干净，执行 `git merge main` 对齐最新 main（快进/干净合并）。

# B6b：PRD G-01 完整键盘快捷键表与“每项交还 Windows”开关模型（`src/hotkey_table.blood`）
状态文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/status/b6b-hotkey-table.md`
契约文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-B6B-HOTKEYS.md`

## 严格文件边界（只允许这些新文件；不改 `hotkeys.blood`、`main.blood`、`win/*`）
- 新建 `src/hotkey_table.blood`（namespace `tidebar.hotkey_table`，测试同文件）
- 可新建 `src/hotkey_table_bridge.blood`? **不需要** bridge（纯模块无 extern service，这样 integrator 接 main.blood 不用加 provide！坚持纯模块，零 bridge）。

## 先读（只读）
1. `docs/PRD.md` 的 `G-01` 行（完整快捷键表：`Win` 单按/`Ctrl+Esc`→开始搜索、`Win+S`→搜索、`Win+1..9`/`Win+Shift+1..9`→槽位激活/新窗口、`Win+A`→快捷设置、`Win+N`→Home 通知、`Win+Ctrl+V`→每应用音量与输出设备面板、`Win+B`→托盘键盘聚焦与方向键/Shift+F10 菜单、`Win+V`→剪贴板、`Alt+Tab`→切换器、自定义专注/截图/取色热键、**紧急恢复热键 `Ctrl+Alt+Shift+R`（不可被禁用，用户可改键位）**；验收：每个热键可单独交还 Windows，交还后 Windows 原生行为恢复）。
2. `src/hotkeys.blood` 和 `win/hotkeys.cpp`（只读现有 `Intent` 枚举、`HotkeyEvent` 字段 `{kind, vk, flags, ...}` 与现有钩子已支持哪些组合键、`MOD_*` 位定义 —— 让 `hotkey_table` 的绑定表示与现有 `HotkeyEvent` 的 `(kind/vk/flags)` 语义兼容，方便 integrator 在钩子上游或 Blood `event_intent` 前用 `hotkey_table` 做过滤！）。
3. `src/clipboard.blood` 的 JSON 编码/解码手写范式（用于 `hotkeys.json` 持久化）。

## 交付：`src/hotkey_table.blood`（纯逻辑 + ≥ 22 条测试）
1. 绑定表示 `@derive(Copy) pub struct KeyCombo { mods: i32, vk: i32, tap_only: bool }`（`mods` 位定义复用 `src/hotkeys.blood` 的 `MOD_*` 常量或自定义 `M_SHIFT=1, M_CTRL=2, M_ALT=4, M_WIN=8` —— 读 `hotkeys.blood` 的实际常量值并保持一致，注释写明；`tap_only` 表示单按 `Win` 松开触发）。`KeyCombo` 比较 `combo_eq(a, b)`、`combo_conflict(a, b) -> bool`（完全相同触发条件算冲突；`Win` 单按与 `Win+...` 组合不算冲突因为 `Win` 单按要求无其他键按下 —— 测试这两个细节！）。
2. 动作表（PRD G-01 全部项 ≥ 16 个固定动作 + 4 个自定义槽位）：常量 `ACT_START`、`ACT_SEARCH_S`、`ACT_SLOT_1`..`ACT_SLOT_9`（或基值+索引函数 `slot_act(i)`）、`ACT_QUICK`、`ACT_HOME_NOTIF`、`ACT_VOLUME_MIX`、`ACT_TRAY_KB`、`ACT_CLIP`、`ACT_ALTTAB`、`ACT_ALTTAB_ALL`（`Win+Alt+Tab` 常开全窗口整理 —— blood-bar 行为规格）、`ACT_FOCUS`、`ACT_SHOT`、`ACT_EYEDROP`（取色）、`ACT_RESTORE_ALL`（紧急恢复）。
   - 每个动作提供：`default_combo(act) -> KeyCombo`（按 PRD G-01 默认值：如 `ACT_VOLUME_MIX` 默认 `Ctrl+Alt+Win+V` 按现有 MOD 位编码；`ACT_RESTORE_ALL` 默认 `Ctrl+Alt+Shift+R`）、`is_fixed_critical(act) -> bool`（仅 `ACT_RESTORE_ALL` 返回 true = **不可禁用**）、`label_zh(act) -> str` 和 `label_en(act) -> str`、`slot_index(act) -> i32`（`ACT_SLOT_1..9` 返回 0..8，其它 -1，供 `Win+1..9` 激活槽位使用）。
3. 运行时表 `Table`（`enabled: Vec<i32>` 存 0/1 布尔、`overrides` 用平行 `mods_arr/vk_arr/tap_arr` 平行 Vec 存自定义组合避免嵌套 struct Vec 所有权麻烦 —— 简单 Blood 代码即可）：
   - `table_default() -> Table`；`set_enabled(mut t, act, on) -> bool`（**`ACT_RESTORE_ALL` 传 `false` 也拒绝返回 false 并保持开启**，测试这条！）；
   - `rebind(mut t, act, c: KeyCombo) -> i32`（返回 `0` 成功；`1` 与另一条启用中的热键冲突拒绝；`2` 非法组合如修饰键为空且非单按拒绝；`3` 试图给不可禁用关键热键清空？`ACT_RESTORE_ALL` 允许改键但不能禁用——写清并测试）；冲突检测忽略 `ACT_*` 里 `enabled==0` 的项（已交还 Windows 的热键不占用组合！）。
   - `should_handle(t: Table, combo: KeyCombo) -> i32`（若该 combo 匹配某个启用中的绑定 → 返回该动作 id；未匹配或被用户 `set_enabled(false)` 交还 → 返回 `0` 表示**钩子必须放行不拦截**，这就是“交还 Windows”的纯判定语义！特别测试：把 `Win+V` 或 `Alt+Tab` `set_enabled(false)` 后 `should_handle` 返回 0，而默认开启时返回对应动作；`ACT_RESTORE_ALL` 即使其余全禁用也照常命中）。
   - JSON 持久化 `to_json(t) -> str` / `from_json(s: str) -> Table`（持久化每个动作的 enabled 与 mods/vk/tap 覆盖；坏 JSON/越界 act 安全回 `table_default()`，但 `ACT_RESTORE_ALL` 强制恢复 enabled=true）。≥ 6 条持久化测试（往返一致、坏 JSON 回默认且紧急键开启、部分自定义重绑定保存）。

## 契约（给 integrator 的接线补丁片段）
`CONTRACT-B6B-HOTKEYS.md` 写：
1. `src/hotkeys.blood` 现有 `event_intent` 或 `main.blood` 分发热键事件处如何插入 `hotkey_table` 过滤：给出方案（最简单的是**在 `main.blood` 收到 `HotkeyEvent`/`Intent` 处**，根据已解析出的意图查映射动作 id → 若 `!enabled` 则忽略（注意钩子若已在 C++ 吞了键，Blood 忽略会导致“既不开面板又吞了系统键”！**必须在 C++ 钩子或 Blood 决策前把禁用项同步给钩子不吞键** —— 读 `win/hotkeys.cpp` 看现有钩子是否有“哪些键要吞”的开关数组或 `Win.set_...` 接口，在契约里给出最小正确方案：比如复用现有 `bridge_keys.Native` 的开关 FFI（读 `src/hotkeys_bridge.blood` 有哪些函数！若有 `set_enabled(mask)` 之类就精确用，若没有则在契约说明需要在 `win/hotkeys.cpp` 加一个 `tb_keys_allow_vk(vk, allow)` 或在 Blood `event_intent` 前过滤但确保钩子不吞已禁用键的具体 C++ 3 行补丁位置）。这点是 G-01 验收“交还后 Windows 原生行为恢复”的关键，务必读 `win/hotkeys.cpp` 与 `src/hotkeys_bridge.blood` 后给出真实可行代码片段，不能瞎写）。
2. 持久化文件 `%APPDATA%\Tidebar\hotkeys.json` 用 `Win.write_atomic` 与 `std.sys.Fs` 读取的加载/保存片段；以及设置面板「快捷键与隐私」页显示完整表格（接上 S7 已交付的 `panel_settings`）或独立快捷键说明面板的建议。
- `blood check` ok、`blood test -k hotkey_table` 全绿、全量 `blood test` 一次绿。commit 仅你的新文件，worker_done 简明回报。目标 35 分钟。
