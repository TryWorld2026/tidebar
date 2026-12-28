# B6b — PRD G-01 完整快捷键表与「交还 Windows」开关模型

工作树：`C:/Users/18225/orca/workspaces/Tidebar/b6-start-plus`（分支 `TryWorld2026/b6-start-plus`，已 `git merge main` 对齐）
契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-B6B-HOTKEYS.md`

## 状态：实现完成，验证中（2026-12-29 03:05）

### 交付
- [x] `src/hotkey_table.blood`（新，`tidebar.hotkey_table`，纯模块：无 extern / 无 needs / 无 I/O）
  - `KeyCombo { mods, vk, tap_only }`、`M_SHIFT=1/M_CTRL=2/M_ALT=4`（与 `hotkeys.blood MOD_*` 一致）+ `M_WIN=8`
  - `combo_eq`、`combo_conflict`（Win 单按 vs Win+组合不冲突；LWIN/RWIN 单按等价；tap_only 细节已测）、`is_valid_combo`（拒绝空修饰符非单按、纯修饰键、非法 tap；允许裸 PrintScreen/F1–F24）
  - 36 动作（32 固定 + 4 自定义）：`ACT_START`（Win 单按）、`ACT_START_ESC`（Ctrl+Esc）、`ACT_SEARCH_S`（Win+S）、`ACT_SLOT_1..9` + `ACT_SLOT_NEW_1..9`、`ACT_QUICK`（Win+A）、`ACT_HOME_NOTIF`（Win+N）、`ACT_VOLUME_MIX`（Win+Ctrl+V）、`ACT_TRAY_KB`（Win+B）、`ACT_CLIP`（Win+V）、`ACT_ALTTAB`（Alt+Tab）、`ACT_ALTTAB_ALL`（Win+Alt+Tab）、`ACT_FOCUS`（Ctrl+Alt+F）、`ACT_SHOT`（Win+Shift+S）、`ACT_EYEDROP`（Win+Shift+C）、`ACT_RESTORE_ALL`（Ctrl+Alt+Shift+R）、`ACT_CUSTOM_1..4`（Ctrl+Alt+1..4，默认禁用）
  - `default_combo` / `label_zh` / `label_en` / `combo_text` / `slot_index` / `slot_new_index` / `slot_act` / `slot_new_act` / `custom_act` / `is_fixed_critical`（仅恢复键）
  - `Table`（`enabled/mods_arr/vk_arr/tap_arr` 长度 64 按动作 id 下标）：`table_default`、`get_combo`、`is_enabled`、`set_enabled`（恢复键 false 拒绝返回 false 且保持 1；启用冲突拒绝）、`rebind`（0 成功 / 1 启用项冲突 / 2 非法组合或动作 / 3 试图清空恢复键；禁用项不占组合；不改 enabled）、`should_handle`（禁用/未绑定/非法 → 0 放行）、`tables_equal`、`sanitize_table`
  - JSON：`to_json` / `from_json`（`{"version":1,"bindings":[{"act","enabled","mods","vk","tap"}]}`；坏 JSON/版本/形状回 `table_default()`；越界 act/非法组合忽略；恢复键强制 enabled=1 且非法组合回落默认；手改重复触发器确定性修复）
  - 23 条测试全绿（含 6 条持久化测试）
- [x] `CONTRACT-B6B-HOTKEYS.md`
  - §0 模型 API/动作表/默认组合/返回码/JSON 形状
  - §1 **交还 Windows 的正确闭环**（基于只读 `win/hotkeys.cpp` 现状）：现有 `tb_hotkeys_config` 粗粒度位不够（位 16 `owns_win_combo` 仍会吞已禁用 Win+S/V；ALT 硬拒 Win+Alt+Tab；无 Ctrl+Esc/恢复键捕获）；给出 `win/hotkeys.cpp` 最小补丁（`tb_hotkeys_allow(vk, mask16)` per-key allow mask、`K_PLAIN_COMBO=9`、`CFG_PLAIN_TABLE=128`、在 `CFG_SWITCHER` 之前 `!g_win_down` 检查 plain 掩码）、`hotkeys_bridge.blood` 一行 `allow`、`main.blood` 的 `hk_apply` / `hk_event_combo` 完整片段、动作→现有面板/API 分发表、`switcher_run` 模态保留 plain 掩码与紧急恢复（`Ctrl+Alt+Shift+R`）
  - §2 `hotkeys.json` 路径/加载保存片段（`std.sys.Fs` + `Win.write_atomic`）
  - §3 S7 `panel_settings` 页 5 完整表格：追加 `hk_pages/hk_hit_ex/hk_click_page/draw_hk_table_rows`（36 项 3 页 × 12 行，开/关/锁 状态，逐项开关写盘 + `hk_apply`），main 点击/滚轮补丁
  - §4 安全与验收
- [x] 契约 Blood 片段隔离实测：`b6b-verify` 副本粘贴 `hotkeys_bridge.allow` + main `hk_*` helpers/state + panel_settings 追加函数后 `blood check` → `ok: check`
- [x] C++ 补丁基于 `win/hotkeys.cpp` 实际代码逐行核对，并在 scratch 副本应用后 `clang++ -std=c++20 -fsyntax-only -DWIN32_LEAN_AND_MEAN -Iwin win/hotkeys.cpp` → 0 错误（`ll_proc` 顺序、`!g_win_down`、`CFG_SWITCHER`、`switcher_run` config 75/11）

### 验证记录
- `git merge main`：已对齐（HEAD 含 `2a81400 merge(b6)` 等主线提交，工作树干净起步）
- `blood check`（本工作树）→ `ok: check`
- `blood test -k hotkey_table` → `23 picked / 23 passed`
- 全量 `blood test`（最终文件状态）→ `609 picked / 609 passed / 0 failed / 0 skipped / 0 refused`（含 `hotkey_table` 23 条）

### 备注 / 留给 integrator
- 提交：`7488a20`（分支 `TryWorld2026/b6-start-plus`，仅新增 `src/hotkey_table.blood`；未改任何共享文件，未 push / 未 merge main）。
- 仅新增 `src/hotkey_table.blood`，未改任何共享文件（`hotkeys.blood` / `main.blood` / `win/*` 均未动）。
- 若只接 Blood 过滤而不接 §1 的 C++ allow mask，会出现「面板不开但系统键被吞」；契约 §1 给出最小正确 C++ 补丁与 main 同步函数。
- 设置页 5 截图/改键：模型已完整支持 `rebind`；契约先给逐项开关 + 3 页表格，改键捕获作为可选二阶段（`hk_rebind_act`）。
