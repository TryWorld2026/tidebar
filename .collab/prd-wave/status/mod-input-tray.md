# W2 — 补缺模块：开始菜单自定义（B-04）+ 热键录制（G-01）+ 托盘 Pin（X-09）+ 桌面菜单模型（A-07）

工作树：`C:/Users/18225/orca/workspaces/Tidebar/mod-input-tray`（分支 `TryWorld2026/mod-input-tray`；基线 `main@5612171`）
契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-M07-M08-M12-B04.md`

## 状态：实现与验证完成（2026-12-29）

### 交付（4 个新建纯 `.blood`，未改任何已有文件；无 `.cpp`/无 bridge/无 I/O/draw）
- [x] `src/start_custom.blood`（`tidebar.start_custom`，B-04，24 测）
  - `StartCustomCfg` 三显示开关（默认 true/true/true）+ `to_json/from_json`（缺失字段补默认、坏 JSON 回默认）
  - `PinnedList` 稳定 key 固定列表：`pin_add`（去重/指定位置/末尾/上限 64）、`pin_remove`、`pin_move`（clamp + 是否变更）、`pin_set`（纯拖拽重排）、`pinned_to_json/from_json`（坏 JSON → 空、去重/去空/上限）
  - `ctx_items(is_pinned, is_uwp)`（Win32 5 项 / UWP 3 项，固定↔取消固定切换）、`ctx_plan(action, target_path, is_uwp)`（PIN/UNPIN → `PIN_LIST_CHANGE`；打开位置 → `OPEN_FOLDER_SELECT`/UWP 空 plan；固定到任务栏 → `SHELL_VERB` `taskbarpin` + Win11 诚实 note；管理员 → `RUN_AS` `runas`；卸载 → `OPEN_SETTINGS_URI` `ms-settings:appsfeatures` + `requires_confirm=true` 首选）
- [x] `src/hotkey_record.blood`（`tidebar.hotkey_record`，G-01，30 测）
  - 状态机 `REC_IDLE/CAPTURING/VALID/INVALID/CONFLICT`；`begin_capture` / `key_down(mut s, vk, ctrl, shift, alt, win)`（修饰键单按只更新 mods；单独 Esc 取消回 idle；非修饰键规范化 `Win+Ctrl+Alt+Shift+Key`）
  - 最少修饰规则（裸字母/Shift+字母 → `ERR_NEED_MODIFIER`；裸 F1..F24 / PrintScreen 允许）；系统保留（Win+L、Alt+F4、Ctrl+Alt+Delete、Win+D/E/R/Tab/P/X → `ERR_SYSTEM_RESERVED` + 中文原因）
  - 紧急恢复双保险：`action_id==40` 录制任意组合 → `ERR_LOCKED_EMERGENCY`；其它 action 绑 `Ctrl+Alt+Shift+R` → `ERR_RESERVED_EMERGENCY`（两方向均有测）
  - 冲突：`check_conflict` / `conflict_owner(candidate_display, action_id, Vec<(i32,str)>)`（排除自身、大小写/顺序/别名规范化、系统保留 `CONFLICT_SYSTEM(-2)`、表缺省仍保留紧急键归 40）/ `resolve_conflicts` / `commit`（仅 VALID 返回 Some）
  - 与 `hotkey_table` 一致：mods 位、`ACT_RESTORE_ALL`、`combo_display == combo_text`（默认全部组合逐一断言）
- [x] `src/tray_pins.blood`（`tidebar.tray_pins`，X-09，20 测）
  - `TrayPinCfg`（默认 `pinned_names=[]`、`show_overflow_count=true`，注释引 PRD X-09 徽章为默认行为）+ `to_json/from_json`
  - `pin_key` 取 tooltip 首行；`is_pinned/pin_add/pin_remove/pin_toggle` ASCII 大小写不敏感；`pin_move` 组内拖拽重排；`MAX_PINS=32`
  - `TrayPinItem{name,visible,id}` + `apply_pins`（固定项前置按 pinned_names 顺序，含溢出区提升；其余可见/溢出保持相对顺序；返回 visible/overflow/count）+ `apply_pins_cap`（容量不足移入 overflow 前部）；`badge_count`（关/无溢出 → 0=隐藏）/`badge_text`（"+3"）
  - `click_action(modifiers)`（左键入口：Ctrl→`ACT_OPEN_NEW`，否则 `ACT_INVOKE`）+ `click_action_btn(button, modifiers)`（右键盘：普通→属主菜单 `ACT_OWNER_MENU`；Shift→`ACT_TIDEBAR_PIN_MENU`；Ctrl→`ACT_TIDEBAR_MENU`；双击→`ACT_INVOKE_DOUBLE`）+ `click_action_label`
- [x] `src/desk_menu.blood`（`tidebar.desk_menu`，A-07，14 测）
  - `MenuSpec{id,label,kind,checked,enabled,parent}`；`items(dark_mode, taskbar_hidden, survival_mode)` 21 项（显示设置/个性化/任务管理器/终端/文件资源管理器/新建文件夹/新建文本文档/刷新桌面/分隔/Tidebar 设置/深色模式 checked/岛顺序子菜单 3 子项/分隔/恢复任务栏（hidden 才 enabled，trial 标签）/重新加载配置/分隔/关于/退出）
  - `action_of(id)`（`ACT_SETTINGS_URI`+ms-settings、`ACT_LAUNCH`+Taskmgr.exe/wt.exe/explorer.exe、`ACT_TIDEBAR_CMD`+内部 token；分隔/子菜单父项/未知 → `(ACT_NONE,"")`）、`needs_survival_restore(id)`（退出/恢复任务栏）、`ids_unique`、`index_of_id`
  - 本地 id 7001..7021（范围 `ID_MIN..ID_MAX` 7001..7099），**不是 WM_COMMAND**；契约说明 Pass 3 映射 `511–540`
- [x] `CONTRACT-M07-M08-M12-B04.md`（主工作树 `.collab/prd-wave/`）：逐字 public 声明、行为表、与 `panel_start`/`start_sections`/`hotkey_table`/`tray_host`/`survival` 对接、`main.blood` 接线片段、安全红线、诚实边界与缺口

### 验证记录（串行执行，未跑 `blood build`/全量 test/任何 GUI 脚本）
- `PYTHONUTF8=1 blood test -k start_custom` → `ok listed=0 picked=24 executed=24 passed=24 failed=0 skipped=0 refused=0`
- `PYTHONUTF8=1 blood test -k hotkey_record` → `ok listed=0 picked=30 executed=30 passed=30 failed=0 skipped=0 refused=0`
- `PYTHONUTF8=1 blood test -k tray_pins` → `ok listed=0 picked=20 executed=20 passed=20 failed=0 skipped=0 refused=0`
- `PYTHONUTF8=1 blood test -k desk_menu` → `ok listed=0 picked=14 executed=14 passed=14 failed=0 skipped=0 refused=0`
- `PYTHONUTF8=1 blood check` → `ok: check`
- 无 `.cpp`，故无 `cl` 探针 / 断言计数

### 提交
- `09b6372` — `feat(mod): B-04 start custom, G-01 hotkey record, X-09 tray pins, A-07 desk menu pure models`（仅 4 个新文件：`src/start_custom.blood` `src/hotkey_record.blood` `src/tray_pins.blood` `src/desk_menu.blood`；未 push / 未 merge main / 未改 `.collab` 于工作树）
- 提交后 `git status --short` 为空。

### 遗留风险 / 留给 integrator
- 全部为纯模型：**UI 菜单绘制、设置页录制框、托盘固定组绘制与拖动、持久化读写、右键触发点、`511–540` cmd 映射均由 Pass 3 接线**；本批未碰 `main.blood`/`package.blood`/`win/*`。
- `start_custom` 与 Pass 2B `start_sections` 的 Pinned 关系已给出"保留 start_sections 渲染 + PinnedList 稳定 key 派生"方案，未改 `start_sections` 签名；若 Pass 3 改用其他迁移方式需自行保证 `panel_start` 几何/命中测试更新。
- `tray_pins` 按 PRD X-09 原文实现普通右键 = 属主菜单、Shift/Ctrl 右键 = Tidebar 菜单（与任务书简写措辞不同，契约已说明）；`win/input.cpp` 当前点击事件不带修饰位，宿主可直接用已有 `tb_key_down(17/16)` 补读。
- 现有 `win/tray_host.cpp` 缺：双击专用导出、Ctrl+左键新窗口/运行（且不暴露属主 exe/PID）、结束进程 PID 解析；`ACT_INVOKE_DOUBLE` 可由两次 `tb_tray_invoke` 近似，其余需新原生能力或降级提示；不得按 tooltip 名字模糊杀进程。
- `start_custom` 的 `taskbarpin` shell verb 无现成导出且 Win11 可能阻止编程式固定，需新 helper + 回读验证或提示用户手动固定；卸载仅生成 `ms-settings:appsfeatures` 安全 plan，**宿主自动化测试绝不真实卸载**。
- `desk_menu` 的"新建文件夹/文本文档/刷新桌面"模型已就绪，但桌面目录重定向（OneDrive）与 `SHChangeNotify` 刷新需 Pass 3 处理；`wt.exe` 缺失时宿主应回退终端；退出/恢复必须调用现有 `surv_restore_all()`（已写入契约红线）。
- 未做真实 `tidebar.exe` 黑盒/GUI 冒烟（按规则禁止本 worker 启动 GUI），B-04/G-01/X-09/A-07 的实机验收仍待 Pass 3/门禁阶段。
