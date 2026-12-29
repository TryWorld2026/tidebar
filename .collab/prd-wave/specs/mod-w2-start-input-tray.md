# 补缺 Worker W2：开始菜单自定义（B-04）+ 热键录制（G-01）+ 托盘 Pin（X-09）+ 桌面菜单模型（A-07）

先读并严格遵守：`E:/CodingXM/Tidebar/.collab/prd-wave/MODULE-WORKER-RULES.md`。
再读 `E:/CodingXM/Tidebar/.collab/prd-wave/PRD-MODULE-ACCEPTANCE.md` 中 `## B-04`、`## G-01`、`## X-09`、`## A-07` 原文（注意：`docs/PRD-STATUS.md` 里 B-04 备注曾误写成 Alt+Tab，**以 `PRD.md` 原文为准，B-04 是开始菜单自定义与固定/卸载/右键**）。

## 允许新建的 4 个纯 `.blood` 文件（严禁修改任何已有源码文件）
1. `src/start_custom.blood`（B-04 纯模型，≥ 20 测，测试名含 `start_custom`）
2. `src/hotkey_record.blood`（G-01 纯模型，≥ 18 测，测试名含 `hotkey_record`）
3. `src/tray_pins.blood`（X-09 纯模型，≥ 15 测，测试名含 `tray_pins`）
4. `src/desk_menu.blood`（A-07 纯模型，≥ 12 测，测试名含 `desk_menu`）

全部不 import 任何新 bridge、不做文件 I/O（JSON 解析与序列化用项目惯用方式，先读 `src/settings.blood` 或 `src/home_store.blood` 看 JSON 生成/解析惯例）、不调用 `draw`（这些是纯交互/数据模型，适合纯函数测试）。

### 1. `src/start_custom.blood`（PRD B-04：开始菜单自定义与固定/卸载/右键）
先读 `src/panel_start.blood`（看现有 Pinned/Recent/搜索项结构与 kind 常量，契约里写明如何对接，不覆盖 Pass 2B 的 `start_sections`）与 `src/launcher.blood`（看应用项字段）。
- 三个显示开关：`StartCustomCfg { show_recently_added: bool, show_most_used: bool, show_recommended: bool }`（默认值按 PRD 合理选择并在契约写明，建议默认 true/true/true 或对齐现有 `panel_start` 默认分区行为，契约解释）。`to_json(cfg)` / `from_json(text)` 往返无损，坏 JSON 回退默认。
- 固定列表持久化模型：`PinnedList`（存稳定唯一 key，如 AUMID 或 `.lnk` 路径或 exe 路径，不存易漂移的显示名索引）。提供 `pin_add`（去重、追加到末尾或指定位置）、`pin_remove`、`pin_move(from_idx, to_idx)`（拖拽重排，越界 clamp 且返回是否变更）、`pin_set(items, from, to)`、`pinned_to_json` / `pinned_from_json`（损坏 JSON 回空列表不崩，拒绝重复 key）。
- 右键动作菜单模型：`CTX_PIN=1, CTX_UNPIN=2, CTX_UNINSTALL=3, CTX_OPEN_LOCATION=4, CTX_PIN_TASKBAR=5, CTX_RUN_ADMIN=6`；`ctx_items(is_pinned: bool, is_uwp: bool) -> Vec<CtxItem>`（按是否已固定显示「固定」或「取消固定」，返回 label + action id，文案简洁中文）。`ctx_plan(action: i32, target_path: str, is_uwp: bool) -> CtxPlan`：只描述宿主动作类型与参数，绝不执行：
  - `CTX_PIN`/`CTX_UNPIN` → 改 `PinnedList`；
  - `CTX_OPEN_LOCATION` → `action=OPEN_FOLDER_SELECT`（宿主调 explorer `/select,"path"`，UWP 无路径时标记 `supported=false` 返回空 plan 不硬拼路径）；
  - `CTX_PIN_TASKBAR` → 描述 explorer shell verb `taskbarpin`（并诚实注明 Win11 限制可能阻止编程式 pin，宿主需回读验证）；
  - `CTX_RUN_ADMIN` → `verb="runas"` 启动目标路径；
  - `CTX_UNINSTALL` → 若 UWP 返回打开 `ms-settings:appsfeatures` 或受控卸载 plan（由宿主确认后执行）；若是 `.lnk`/普通 exe 返回「跳转系统卸载设置 `ms-settings:appsfeatures` 或系统卸载字符串预览」的安全 plan，**默认 plan 里 `requires_confirm=true` 且提供 `settings_uri` 首选**，契约写明宿主测试绝不真实卸载。

### 2. `src/hotkey_record.blood`（PRD G-01：热键录制与冲突检测）
先读 `src/hotkey_table.blood`（看 15 键模型与 `Ctrl+Alt+Shift+R` 紧急恢复键现有表示）。
- 状态机 `REC_IDLE / REC_CAPTURING / REC_VALID / REC_INVALID / REC_CONFLICT`（命名按你设计但导出常量，模型记录 `action_id`、`current_str`、`mods` 位掩码或 `ctrl/shift/alt/win: bool`、`vk: i32`、`display: str`、`error_kind: i32`）。
- `begin_capture(action_id, current_display)` → 进入 capturing；`key_down(mut s, vk, ctrl, shift, alt, win)`：
  - 单独按 Ctrl/Shift/Alt/Win 修饰键（vk 0x10..0x12、0xA0..0xA5、0x5B/0x5C 等）只更新修饰状态不完成录制；
  - **单独按 Esc**：取消录制回到 idle，不修改绑定；
  - 非修饰键按下：规范化组合字符串（如 `Ctrl+Alt+T`、`Win+Shift+S`、`Alt+Shift+S`），校验最少修饰规则（普通字母/数字热键必须带 Ctrl/Alt/Win 至少一个或 F 功能键，防把用户普通打字吞掉——单独裸字母 `A` 返回 `REC_INVALID` 原因 `need_modifier`）；拒绝纯系统保留危险组合或不可注册组合时给出明确原因（例如拒绝仅 `Win+L` 防锁屏误导）。
  - **紧急恢复键铁律**：`Ctrl+Alt+Shift+R` 永远保留给紧急恢复，不能被改绑到别的功能（若 `action_id` 是紧急恢复键本身则锁定不可改并返回 `locked_emergency`；若其它 action 尝试绑定 `Ctrl+Alt+Shift+R` 返回 `REC_INVALID` / `reserved_emergency`）。测试必须覆盖这两个方向。
- 冲突检测：`check_conflict(candidate_display, action_id, existing_table: Vec<(i32, str)>) -> i32`（排除自身 action_id 后与其他绑定冲突返回 `REC_CONFLICT` 并给出冲突的对方 action_id；与 Windows 系统常见保留热键 `Win+L`、`Alt+F4` 等明确冲突或需提示的返回标记）。
- `commit(s)` 仅在 `REC_VALID` 时返回新绑定字符串，否则 None。

### 3. `src/tray_pins.blood`（PRD X-09：Pin icons / 后台计数 / 修饰右键模型）
先读 `src/tray.blood`（看现有托盘项结构与分类）。
- `TrayPinCfg { pinned_names: Vec<str>, show_overflow_count: bool }`（默认 `pinned_names` 空、`show_overflow_count=true`——是否默认 true 读 PRD X-09 原文后决定并注释），`to_json`/`from_json`。
- `pin_add` / `pin_remove` / `pin_toggle` / `is_pinned(cfg, name)`（大小写不敏感匹配可选并写明）。
- `apply_pins(items: Vec<TrayItem>, cfg: TrayPinCfg) -> (Vec<TrayItem>, Vec<TrayItem>, i32)` 或轻量重排函数（输入为名字列表 `Vec<str>` + visible 标志列表的简单结构以避免依赖 `tray.blood` 内部 struct 布局——**优先自定义轻量输入 struct `TrayPinItem { name: str, visible: bool, id: i32 }`**）：把 pinned 且原本在溢出区的项提升到可见区（按 `pinned_names` 顺序排列），其余保持原相对顺序；返回（可见列表, 溢出列表, 溢出数量 `count`）。`show_overflow_count=false` 时 `badge_count` 返回 0（或返回 -1 表示隐藏，契约写明）。
- 修饰键点击映射 `click_action(modifiers: i32)`（bit0 Ctrl、bit1 Shift）：普通左键→激活/打开主窗口，Ctrl+左键→新窗口/运行，Shift+右键→原生高级菜单，默认右键→标准托盘右键菜单；只返回动作枚举常量，宿主调用 `tray_host` 对应接口（读 `win/tray_host.cpp` 导出注释确认哪些转发能力已存在并在契约写明）。

### 4. `src/desk_menu.blood`（PRD A-07：桌面全局右键菜单纯模型）
- 定义不依赖 C++ 的 `MenuSpec { id: i32, label: str, kind: i32, checked: bool, enabled: bool, parent: i32 }`（kind 0 普通、1 分隔线、2 子菜单父项）。
- `items(dark_mode: bool, taskbar_hidden: bool, survival_mode: i32) -> Vec<MenuSpec>`：显示设置、个性化、任务管理器、终端、文件资源管理器、分隔、Tidebar 设置、外观/深色浅色快速切换（带 `MF_CHECKED`）、岛顺序或面板、分隔、恢复任务栏（或「立即恢复任务栏」在 `taskbar_hidden` 时 enabled=true，否则 enabled=false 防误点）、重新加载配置、关于/退出（退出项语义说明：退出前必须走 `survival` 恢复钩子，契约写明宿主必须调用现有恢复函数）。
- `action_of(id: i32) -> (i32, str)` 映射到宿主动作枚举（如 `ACT_SETTINGS_URI` + `"ms-settings:display"`、`ACT_LAUNCH` + `"Taskmgr.exe"`、`ACT_TIDEBAR_CMD` + 内部命令码）。`ids_unique(items)` 纯函数供自测验证所有菜单 id 唯一。
- 建议 cmd 区间留给协调者分配：用**模块内部局部 action ID**（如 7001..7099，不直接当 `WM_COMMAND` cmd！契约说明由 Pass 3 映射到菜单 cmd 段，避开 `MENU-IDS.md` 已占号）。

完成后按公共规则写 `CONTRACT-M07-M08-M12-B04.md` 与 `status/mod-input-tray.md`（放主工作树绝对路径 `.collab/prd-wave/` 下），commit 自己分支。最终回复报告 commit 与各 `-k` 测试精确 `picked/passed`。
