# CONTRACT-M06-DRAG-SHOT — F-05 设置中心扩展页模型 + MTA 下 OLE 拖出 STA worker 修复 + `shot_burn` 防误覆盖副本入口

作者：W6（worker `mod-settings-sta`，task `task_78b1175ab973`，dispatch `ctx_f34f992f836b`）
分支：`TryWorld2026/mod-settings-sta`，commit `9cbef18` + `e711f87`（仅 5 个文件，未 push / 未 merge main / 未触碰 `main.blood`、`package.blood`、`comp_host.cpp`、`bridge.blood`、`settings.blood`、`panel_settings.blood`、`docs/PRD-STATUS.md` 等）
基线：`5612171`（工作树起始快照）

## 0. 交付文件与验证结果

| 文件 | 类型 | 说明 |
|---|---|---|
| `src/settings_ext.blood` | 新建 | `tidebar.settings_ext`：F-05 扩展配置纯模型（字体/缩放/不透明度、AI/Agents、Home、隐私联网矩阵、逐字段容错 JSON、导入合并、恢复默认、不变量钳制）；**40 条测试** |
| `src/panel_settings_ai.blood` | 新建 | `tidebar.panel_settings_ai`：AI / Agents 扩展页 `hit` / `toggle` / `draw` + `NET_NOTES_*`；**13 条测试** |
| `src/panel_settings_privacy.blood` | 新建 | `tidebar.panel_settings_privacy`：隐私联网矩阵 + 导入/导出/恢复默认 + 二次确认 `PrivState`；**17 条测试** |
| `win/drag_out.cpp` | 修改 | 主线程 MTA 下 OLE 拖出恒返 -2 的根因修复：专用 STA worker 线程；旧导出签名不变；新增 `tb_drag_out_selftest` |
| `win/shot_burn.cpp` | 最小增量修改 | 新增 `tb_shot_burn_copy_png`（同路径 -7 / 目标已存在 -8 / 不覆盖），旧 `tb_shot_burn_png` 行为与签名逐字节保持 |

验证结果（全部非 GUI、串行执行）：
- `PYTHONUTF8=1 blood test -k settings_ext` → `picked=40 executed=40 passed=40 failed=0`
- `PYTHONUTF8=1 blood test -k panel_settings_ai` → `picked=13 executed=13 passed=13 failed=0`
- `PYTHONUTF8=1 blood test -k panel_settings_privacy` → `picked=17 executed=17 passed=17 failed=0`
- `PYTHONUTF8=1 blood check` → `ok: check`
- Temp C++ 探针（`D:/18225/Temp/settings-sta/run_probes.py`）：
  - drag 探针 5/5 PASS：MTA 线程 `OleInitialize` 实测返回 `RPC_E_CHANGED_MODE (0x80010106)`（根因复现），`tb_drag_out_selftest(1)` / `(0)` 均返回 `0`；探针**不调用** `tb_do_drag_files`，无拖拽循环/剪贴板/GUI。
  - shot 探针 34/34 PASS：旧 `tb_shot_burn_png` 原地烧录回归通过；新 `tb_shot_burn_copy_png` 生成新文件且源字节 SHA-256 不变；同路径（含 `sub\..\src.png` 规范化等价）返 `-7`、目标已存在返 `-8` 且双方字节不变；坏数据 `-4`、空数据 `0`、缺源 `-2`、中文+空格目标路径成功；全程无 `.tmp` 残留。
- `git status --short`：空（仅上述 5 个文件已 commit `9cbef18` + `e711f87`）。

---

## 1. 任务 A：`tidebar.settings_ext`（完整公开 API，逐字照抄）

文件：`src/settings_ext.blood`。**纯模型，不做文件 I/O**；宿主读写 `%APPDATA%\Tidebar\settings_ext.json`。

### 1.1 U-15 术语口径（重要）

- PRD F-05 写的 `config.json` 是术语差异；代码实际主配置文件为 `%APPDATA%\Tidebar\settings.json`（`src/settings.blood`，不变）。
- 本模块扩展字段独立存 `%APPDATA%\Tidebar\settings_ext.json`（UTF-8，宿主原子写：临时文件 + `MoveFileEx` 替换，见 `tidebar.bridge.Win.write_atomic` 或既有宿主保存函数）；**不与 `settings.json` 字段冲突、不重命名旧文件**，现有脚本/验收兼容。损坏的 `settings_ext.json` 由 `from_json` 逐字段回退默认，不崩溃；如需 `.corrupt` 备份由宿主在 `from_json` 前保留原文本。

### 1.2 完整 `pub const` / `pub struct` / `pub fn`（逐字）

```blood
namespace tidebar.settings_ext

pub const NET_WEATHER: i32 = 0      // Open-Meteo forecast + geocoding
pub const NET_GITHUB_FEED: i32 = 1  // GitHub public contributions Atom feed
pub const NET_AI_CUSTOM_URL: i32 = 2 // user-supplied AI limits HTTPS URL
pub const NET_AGENTS: i32 = 3       // T3 Code Agents bridge (F-03)
pub const NET_UPDATE_CHECK: i32 = 4 // GitHub Releases update check
pub const NET_COUNT: i32 = 5

pub const F_AI_ENABLED: i32 = 1
pub const F_AI_MULTI_ACCOUNT: i32 = 2
pub const F_AI_AGENTS_ENABLED: i32 = 3
pub const F_AI_CUSTOM_URL_ENABLED: i32 = 4
pub const F_HOME_AUTO_MD: i32 = 5
pub const F_NET_WEATHER: i32 = 10
pub const F_NET_GITHUB_FEED: i32 = 11
pub const F_NET_AI_CUSTOM_URL: i32 = 12
pub const F_NET_AGENTS: i32 = 13
pub const F_NET_UPDATE_CHECK: i32 = 14
pub const F_MASTER_BLOCK: i32 = 20

pub const DEFAULT_FONT: str = "Microsoft YaHei UI"
pub const UI_SCALE_MIN: i32 = 80
pub const UI_SCALE_MAX: i32 = 150
pub const UI_SCALE_DEFAULT: i32 = 100
pub const BAR_OPACITY_MIN: i32 = 0
pub const BAR_OPACITY_MAX: i32 = 100
pub const BAR_OPACITY_DEFAULT: i32 = 100
pub const HOME_REFRESH_MIN: i32 = 2
pub const HOME_REFRESH_DEFAULT: i32 = 5
pub const FIELD_COUNT: i32 = 17

@derive(std.Json) pub struct SettingsExt {
    font_family: str
    ui_scale_pct: i32
    bar_opacity_pct: i32
    ai_enabled: bool
    ai_multi_account: bool
    ai_agents_enabled: bool
    ai_agents_state_dir: str
    ai_custom_url_enabled: bool
    ai_custom_url: str
    home_auto_md: bool
    home_refresh_s: i32
    net_weather: bool
    net_github_feed: bool
    net_ai_custom_url: bool
    net_agents: bool
    net_update_check: bool
    privacy_master_block: bool
}

pub fn defaults() -> SettingsExt
pub fn reset_defaults() -> SettingsExt
pub fn clone_state(st: SettingsExt) -> SettingsExt
pub fn net_valid(feature: i32) -> bool
pub fn net_title(feature: i32) -> str
pub fn net_destination(feature: i32) -> str
pub fn net_flag(st: SettingsExt, feature: i32) -> bool
pub fn effective_net_allowed(st: SettingsExt, feature: i32) -> bool
pub fn any_net_allowed(st: SettingsExt) -> bool
pub fn get_field_bool(st: SettingsExt, field: i32) -> bool
pub fn set_field_bool(st: SettingsExt, field: i32, on: bool) -> SettingsExt
pub fn toggle_field(st: SettingsExt, field: i32) -> SettingsExt
pub fn toggle_net(st: SettingsExt, feature: i32) -> SettingsExt
pub fn set_net(st: SettingsExt, feature: i32, on: bool) -> SettingsExt
pub fn is_https_url(s: str) -> bool
pub fn custom_url_ready(st: SettingsExt) -> bool
pub fn agents_ready(st: SettingsExt) -> bool
pub fn validate_invariants(st: SettingsExt) -> SettingsExt
pub fn from_json(text: str) -> SettingsExt
pub fn to_json(st: SettingsExt) -> str
pub fn export_json(st: SettingsExt) -> str
pub fn import_merge(cur: SettingsExt, import_text: str) -> (SettingsExt, i32)
```

### 1.3 默认值与语义

- 默认：`font_family = "Microsoft YaHei UI"`（**`""` 表示系统默认字体**，允许且往返保留）；`ui_scale_pct = 100`（80..150）；`bar_opacity_pct = 100`（0..100）；`ai_enabled = false`、`ai_multi_account = false`、`ai_agents_enabled = false`、`ai_agents_state_dir = ""`、`ai_custom_url_enabled = false`、`ai_custom_url = ""`；`home_auto_md = true`（C-06 便签自动保存/镜像默认开）；`home_refresh_s = 5`（下限 2）；`net_weather/net_github_feed/net_ai_custom_url/net_agents/net_update_check` 全 `false`；`privacy_master_block = false`。
- **隐私门禁**：`effective_net_allowed(st, feature) = !st.privacy_master_block && net_flag(st, feature)`；未知/越界 feature 恒 `false`。与 `tidebar.privacy_cfg.is_net_allowed` 的 `master_block` 语义一致：总闸始终优先；关/开总闸不改写子开关（记住用户选择）。`any_net_allowed(st)` 返回是否存在任一实际允许项。
- **AI 可用性辅助**：`custom_url_ready(st)` = `ai_custom_url_enabled && is_https_url(ai_custom_url) && effective_net_allowed(st, NET_AI_CUSTOM_URL)`；`agents_ready(st)` = `ai_agents_enabled && effective_net_allowed(st, NET_AGENTS)`。宿主在真正发起自定义 URL 请求 / 读取 Agents 状态前应同时检查对应 `*_enabled`、`effective_net_allowed` 与 `custom_url_ready`。
- **不变量 `validate_invariants`**：数值钳制（`ui_scale_pct` 80..150、`bar_opacity_pct` 0..100、`home_refresh_s >= 2`）；`font_family` / `ai_agents_state_dir` / `ai_custom_url` trim；`ai_custom_url` 非空且不是 `https://`（scheme 大小写不敏感、host 非空）时 `ai_custom_url_enabled = false`（保留输入文本供修正）。空白 URL 不会强制关闭开关，但 `custom_url_ready` 仍为 false。
- **JSON 容错**：`from_json` 对空串/非法 JSON/非对象返回 `defaults()`；对合法对象逐字段读取（缺字段/类型错误字段保留默认，其他合法字段保留；未知键忽略）。`to_json` / `export_json` 输出确定性对象（17 个已知键，不变量已应用，`export_json == to_json`，`from_json(export_json(st))` 等价于 `validate_invariants(st)`）。
- **导入 `import_merge(cur, import_text)`**：非对象/非法 JSON → `(cur 原样, -1)`（不校验/不改写当前状态）；否则只覆盖导入中**合法出现**的已知键，返回 `(新状态, 接受字段数)`；未知键与类型错误键不计入、不写入；结果经 `validate_invariants`。
- **恢复默认**：`reset_defaults()` 等价 `defaults()`。

---

## 2. 任务 B：两个设置扩展页（完整公开 API，逐字照抄）

两页坐标系均为**设置面板 `panel_id = 5` 的面板局部 DIP**（640 x 440；内容列 `x = 180..622`，`y = 64..440`），与 `panel_settings.draw_ex` 同原点；**不修改 `panel_settings` 任何已有签名**。

### 2.1 `tidebar.panel_settings_ai`（`src/panel_settings_ai.blood`）

```blood
namespace tidebar.panel_settings_ai

pub const PANEL_W: f32 = 640.0
pub const PANEL_H: f32 = 440.0
pub const X: f32 = 180.0
pub const W: f32 = 442.0
pub const TITLE_Y: f32 = 14.0
pub const SUB_Y: f32 = 42.0
pub const RULE_Y: f32 = 64.0
pub const ROW_Y0: f32 = 74.0
pub const ROW_H: f32 = 48.0
pub const ROW_GAP: f32 = 4.0
pub const ROW_COUNT: i32 = 4
pub const ROW_LABEL_X: f32 = 198.0
pub const ROW_LABEL_Y_OFF: f32 = 6.0
pub const ROW_NOTE_Y_OFF: f32 = 25.0
pub const ROW_TEXT_W: f32 = 320.0
pub const SWITCH_W: f32 = 46.0
pub const SWITCH_H: f32 = 26.0
pub const SWITCH_X: f32 = 562.0
pub const SWITCH_GAP_Y: f32 = 11.0
pub const DETAIL_Y: f32 = 286.0
pub const DETAIL_H: f32 = 88.0
pub const FIELD_X: f32 = 196.0
pub const FIELD_W: f32 = 410.0
pub const FIELD_H: f32 = 24.0
pub const DIR_BOX_Y: f32 = DETAIL_Y + 20.0
pub const URL_BOX_Y: f32 = DETAIL_Y + 60.0
pub const PRIV_Y: f32 = 382.0
pub const PRIV_H: f32 = 52.0
pub const ID_NONE: i32 = -1
pub const ID_AI_ENABLED: i32 = 100
pub const ID_AI_MULTI_ACCOUNT: i32 = 101
pub const ID_AI_AGENTS_ENABLED: i32 = 102
pub const ID_AI_CUSTOM_URL_ENABLED: i32 = 103
pub const ID_AGENTS_DIR: i32 = 110
pub const ID_CUSTOM_URL: i32 = 111
pub const SWITCH_COUNT: i32 = 4
pub const ACT_NONE: i32 = 0
pub const ACT_AI_ON: i32 = 1
pub const ACT_AI_OFF: i32 = 2
pub const ACT_MULTI_ON: i32 = 3
pub const ACT_MULTI_OFF: i32 = 4
pub const ACT_AGENTS_ON: i32 = 5
pub const ACT_AGENTS_OFF: i32 = 6
pub const ACT_CUSTOM_URL_ON: i32 = 7
pub const ACT_CUSTOM_URL_OFF: i32 = 8
pub const ACT_EDIT_AGENTS_DIR: i32 = 9
pub const ACT_EDIT_CUSTOM_URL: i32 = 10
pub const NET_NOTES_AI: str = "默认关 · 开启后将读取本机 AI 用量文件。"
pub const NET_NOTES_MULTI_ACCOUNT: str = "默认关 · 开启后将读取多个本地账户用量文件。"
pub const NET_NOTES_AGENTS: str = "默认关 · 开启后将读取本地 Agents 状态目录。"
pub const NET_NOTES_CUSTOM_URL: str = "默认关 · 开启后将访问用户自填的 HTTPS 地址。"
pub const NET_NOTES_AGENTS_DIR: str = "留空使用默认目录；仅在本机读取，不上传。"
pub const NET_NOTES_CUSTOM_URL_FIELD: str = "仅接受 https:// 地址，受「隐私与联网」矩阵与总闸约束。"

pub struct Rect { x: f32, y: f32, w: f32, h: f32 }

pub fn row_id(k: i32) -> i32
pub fn row_of_id(id: i32) -> i32
pub fn row_field(k: i32) -> i32
pub fn row_label(k: i32) -> str
pub fn note_of(id: i32) -> str
pub fn field_name(id: i32) -> str
pub fn inside(r: Rect, x: f32, y: f32) -> bool
pub fn row_rect(k: i32) -> Rect
pub fn switch_rect(k: i32) -> Rect
pub fn detail_rect() -> Rect
pub fn dir_box_rect() -> Rect
pub fn url_box_rect() -> Rect
pub fn privacy_rect() -> Rect
pub fn row_on(st: tidebar.settings_ext.SettingsExt, k: i32) -> bool
pub fn value_text(on: bool) -> str
pub fn dir_display(st: tidebar.settings_ext.SettingsExt) -> str
pub fn url_display(st: tidebar.settings_ext.SettingsExt) -> str
pub fn privacy_status_text(st: tidebar.settings_ext.SettingsExt) -> str
pub fn hit(x: f32, y: f32, st: tidebar.settings_ext.SettingsExt) -> i32
pub fn toggle(st: tidebar.settings_ext.SettingsExt, id: i32) -> i32
pub fn action_is_toggle(action: i32) -> bool
pub fn action_is_on(action: i32) -> bool
pub fn field_of_action(action: i32) -> i32
pub fn apply_action(st: tidebar.settings_ext.SettingsExt, action: i32) -> tidebar.settings_ext.SettingsExt
pub fn with_alpha(argb: u32, alpha: i32) -> u32
pub fn draw(px: f32, py: f32, p: tidebar.palette.Palette,
            st: tidebar.settings_ext.SettingsExt, font_str: str, hover: i32)
    needs { tidebar.bridge.Win, std.mem.Arena }
```

行映射：row 0 `ai_enabled`、row 1 `ai_multi_account`、row 2 `ai_agents_enabled`、row 3 `ai_custom_url_enabled`；`ID_AGENTS_DIR` / `ID_CUSTOM_URL` 打开宿主文本输入（编辑 `ai_agents_state_dir` / `ai_custom_url`）。`toggle(st, id)` 返回动作码（ON/OFF 精确到新状态；编辑为 `ACT_EDIT_*`）；宿主用 `apply_action(st, act)` 得到新 `SettingsExt`（`field_of_action` 映射到 `settings_ext.F_*`）。每条开关都有非空 `NET_NOTES_*`（含「默认关 · 开启后将读取/访问 …」），`note_of(id)` 可按行取文案；行内直接绘制。

### 2.2 `tidebar.panel_settings_privacy`（`src/panel_settings_privacy.blood`）

```blood
namespace tidebar.panel_settings_privacy

pub const PANEL_W: f32 = 640.0
pub const PANEL_H: f32 = 440.0
pub const X: f32 = 180.0
pub const W: f32 = 442.0
pub const TITLE_Y: f32 = 14.0
pub const SUB_Y: f32 = 42.0
pub const RULE_Y: f32 = 64.0
pub const MASTER_Y: f32 = 74.0
pub const MASTER_H: f32 = 54.0
pub const ROW_Y0: f32 = 136.0
pub const ROW_H: f32 = 42.0
pub const ROW_GAP: f32 = 4.0
pub const ROW_PITCH: f32 = 46.0
pub const ROW_COUNT: i32 = 5
pub const ROW_LABEL_X: f32 = 198.0
pub const ROW_TITLE_Y_OFF: f32 = 5.0
pub const ROW_DEST_Y_OFF: f32 = 22.0
pub const ROW_TEXT_W: f32 = 300.0
pub const SWITCH_W: f32 = 46.0
pub const SWITCH_H: f32 = 24.0
pub const SWITCH_X: f32 = 562.0
pub const BTN_Y: f32 = 372.0
pub const BTN_H: f32 = 36.0
pub const BTN_GAP: f32 = 8.0
pub const BTN_W: f32 = (W - BTN_GAP * 2.0) / 3.0
pub const HINT_Y: f32 = 414.0
pub const DLG_X: f32 = 231.0
pub const DLG_Y: f32 = 132.0
pub const DLG_W: f32 = 340.0
pub const DLG_H: f32 = 148.0
pub const DLG_BTN_Y: f32 = DLG_Y + 94.0
pub const DLG_BTN_H: f32 = 34.0
pub const DLG_BTN_W: f32 = (DLG_W - 32.0 - 8.0) / 2.0
pub const DLG_YES_X: f32 = DLG_X + 16.0
pub const DLG_NO_X: f32 = DLG_X + 16.0 + DLG_BTN_W + 8.0
pub const ID_NONE: i32 = -1
pub const ID_MASTER: i32 = 100
pub const ID_ROW_BASE: i32 = 110
pub const ID_EXPORT: i32 = 200
pub const ID_IMPORT: i32 = 201
pub const ID_RESET: i32 = 202
pub const ID_CONFIRM_YES: i32 = 210
pub const ID_CONFIRM_NO: i32 = 211
pub const CONFIRM_NONE: i32 = 0
pub const CONFIRM_IMPORT: i32 = 1 // armed, waiting for 确认 / 取消
pub const CONFIRM_RESET: i32 = 2
pub const CONFIRMED_IMPORT: i32 = 3 // user clicked 确认, apply_import may now run
pub const CONFIRMED_RESET: i32 = 4 // user clicked 确认, apply_reset may now run
pub const CLICK_NONE: i32 = 0
pub const CLICK_MASTER: i32 = 1      // host toggles the combined master cut-off
pub const CLICK_TOGGLED: i32 = 2     // a matrix row toggled; state returned in SettingsExt
pub const CLICK_EXPORT: i32 = 3      // host opens a save dialog and writes export_json
pub const CLICK_CONFIRM_ARMED: i32 = 4
pub const CLICK_IMPORT_CONFIRMED: i32 = 5 // host picks a file, then calls apply_import
pub const CLICK_RESET_CONFIRMED: i32 = 6  // host calls apply_reset
pub const CLICK_CONFIRM_CANCELLED: i32 = 7

@derive(Copy) pub struct PrivState {
    confirm_pending: i32
}

pub struct Rect { x: f32, y: f32, w: f32, h: f32 }

pub fn state_default() -> PrivState
pub fn row_id(k: i32) -> i32
pub fn feature_of_row_hit(id: i32) -> i32
pub fn row_feature(k: i32) -> i32
pub fn row_title(k: i32) -> str
pub fn row_destination(k: i32) -> str
pub fn button_id(i: i32) -> i32
pub fn button_label(i: i32) -> str
pub fn master_status_text(master_on: bool) -> str
pub fn row_state_text(st: tidebar.settings_ext.SettingsExt, k: i32, master_on: bool) -> str
pub fn inside(r: Rect, x: f32, y: f32) -> bool
pub fn master_rect() -> Rect
pub fn master_switch_rect() -> Rect
pub fn row_rect(k: i32) -> Rect
pub fn switch_rect(k: i32) -> Rect
pub fn btn_rect(i: i32) -> Rect
pub fn export_rect() -> Rect
pub fn import_rect() -> Rect
pub fn reset_rect() -> Rect
pub fn dialog_rect() -> Rect
pub fn dlg_yes_rect() -> Rect
pub fn dlg_no_rect() -> Rect
pub fn hit(x: f32, y: f32, st: tidebar.settings_ext.SettingsExt) -> i32
pub fn hit_ex(x: f32, y: f32, st: tidebar.settings_ext.SettingsExt, ps: PrivState) -> i32
pub fn dialog_open(ps: PrivState) -> bool
pub fn dialog_title(ps: PrivState) -> str
pub fn dialog_message(ps: PrivState) -> str
pub fn dialog_yes_label(ps: PrivState) -> str
pub fn dialog_no_label(ps: PrivState) -> str
pub fn click(id: i32, mut ps: PrivState, st: tidebar.settings_ext.SettingsExt)
    -> (i32, tidebar.settings_ext.SettingsExt)
pub fn apply_import(mut ps: PrivState, st: tidebar.settings_ext.SettingsExt, import_text: str)
    -> (tidebar.settings_ext.SettingsExt, i32)
pub fn apply_reset(mut ps: PrivState, st: tidebar.settings_ext.SettingsExt)
    -> (tidebar.settings_ext.SettingsExt, i32)
pub fn with_alpha(argb: u32, alpha: i32) -> u32
pub fn draw_ex(px: f32, py: f32, p: tidebar.palette.Palette,
               st: tidebar.settings_ext.SettingsExt, privacy_master_on: bool, hover: i32,
               ps: PrivState)
    needs { tidebar.bridge.Win, std.mem.Arena }
pub fn draw(px: f32, py: f32, p: tidebar.palette.Palette,
            st: tidebar.settings_ext.SettingsExt, privacy_master_on: bool, hover: i32)
    needs { tidebar.bridge.Win, std.mem.Arena }
```

行顺序 = `settings_ext.NET_WEATHER (0)` / `NET_GITHUB_FEED (1)` / `NET_AI_CUSTOM_URL (2)` / `NET_AGENTS (3)` / `NET_UPDATE_CHECK (4)`，每行绘制标题 + `row_destination(k)`（「仅 Open-Meteo 域名」「仅 GitHub 公开 Atom」「用户自填 HTTPS 地址」等）+ 独立开关 + 状态文案（`关闭` / `已允许` / `已阻断`）。底部按钮：`导出配置` (`ID_EXPORT`)、`导入配置` (`ID_IMPORT`)、`恢复默认` (`ID_RESET`)。

**二次确认状态机（防一键误清空）**：
1. 点击 `ID_IMPORT` / `ID_RESET`：`click` 只设置 `ps.confirm_pending = CONFIRM_IMPORT / CONFIRM_RESET`，返回 `CLICK_CONFIRM_ARMED`；`SettingsExt` 不变。此时 `hit_ex` 只命中对话框 `ID_CONFIRM_YES` / `ID_CONFIRM_NO`（背景控件全部吞掉），`draw_ex` 画确认弹窗。
2. 点击 `ID_CONFIRM_NO`：`ps.confirm_pending` 清回 `CONFIRM_NONE`，返回 `CLICK_CONFIRM_CANCELLED`，状态不变。
3. 点击 `ID_CONFIRM_YES`：`CONFIRM_IMPORT → CONFIRMED_IMPORT`（返回 `CLICK_IMPORT_CONFIRMED`），或 `CONFIRM_RESET → CONFIRMED_RESET`（返回 `CLICK_RESET_CONFIRMED`）；状态仍不变。
4. 宿主随后调用：
   - `apply_import(mut ps, st, import_text)`：仅当 `ps.confirm_pending == CONFIRMED_IMPORT` 时执行；否则返回 `(st 原样, -1)` 且不清除 pending。执行时清 `confirm_pending = CONFIRM_NONE` 并返回 `settings_ext.import_merge(st, import_text)`（接受字段数，非法文本 -1 且原状态原样不变）。
   - `apply_reset(mut ps, st)`：仅当 `ps.confirm_pending == CONFIRMED_RESET` 时执行；否则返回 `(st 原样, -1)`。执行时清 pending 并返回 `(reset_defaults(), 0)`。
   - 交叉确认（如 reset 确认后调 `apply_import`）一律被拒（-1，pending 保留），单测覆盖。

**`privacy_master_on` 参数**：页面的联网总闸开关状态（宿主权威）。建议宿主传 `se.privacy_master_block`，若同时保留 `privacy_cfg` 的 master，则传 `se.privacy_master_block || (privacy_cfg.master_block != 0)`，并在点击 `ID_MASTER`（`CLICK_MASTER`）时把两处一起切换（`settings_ext.set_field_bool(se, F_MASTER_BLOCK, !on)` + `privacy_cfg.set_master_block`）。行开关点击仍可切换（记住选择），总闸开启时 `row_state_text` / `SettingsExt.effective_net_allowed` 均视作阻断。

---

## 3. 任务 C：`win/drag_out.cpp` MTA 下 OLE 拖出修复

### 3.1 根因证据（实测）

- 旧实现在**调用线程**直接 `OleInitialize(nullptr)`；Tidebar 宿主主线程很可能已被 WinRT/COM 初始化为 MTA（`COINIT_MULTITHREADED`）。旧代码在 `RPC_E_CHANGED_MODE` 后尝试 `CoInitializeEx(STA)` 同样失败，`ComApartment.ok=false` → 恒返 `-2`（Track 3 报告的现象）。
- Temp 探针实测：主线程 `CoInitializeEx(NULL, COINIT_MULTITHREADED)` 返回 `S_OK` 后，`OleInitialize(NULL)` 返回 **`RPC_E_CHANGED_MODE`（0x80010106）**（探针 PASS 断言）；这证明旧实现在 MTA 主线程上必然走 `-2`。`DoDragDrop`/`SHDoDragDrop` 要求 STA，因此修复必须在专用 STA 线程执行整条 OLE 链。

### 3.2 修复实现

- 新增匿名命名空间内 STA worker：`DragJob` 堆分配（`std::vector<std::wstring> paths` + mode + result/effect + done event），`CreateThread` 启动 `drag_worker_proc`。worker 内 `ComApartment` 调 `OleInitialize(NULL)`（新线程得到 STA，`S_OK` 配对 `OleUninitialize`；`S_FALSE`/已是 STA 视为可用）→ 真实模式：`make_data_object(paths)`（原 shell 路径不变：`SHCreateItemFromParsingName` → 单文件 `SHCreateShellItemArrayFromShellItem` / 多文件 `SHGetIDListFromObject` + `SHCreateShellItemArrayFromIDLists` → `BindToHandler(BHID_DataObject)`，格式支持与原来一致，目标侧拿到 `CF_HDROP`）→ `FileDropSource` → `SHDoDragDrop(nullptr, obj, &source, DROPEFFECT_COPY, &effect)` → 释放全部 COM → `OleUninitialize`（`ComApartment` 析构）→ 写结果/效果 → `SetEvent(done)` → 释放 worker 引用退出。
- 调用线程只做参数校验/路径存在性检查（只读属性）、`CreateThread`、`WaitForSingleObject(done, timeout)`、读取 result/effect、关闭线程句柄；`DragJob` 以原子引用计数（host + worker）管理，超时/正常都不悬空：超时（`-6`）后 worker 继续运行并在结束时自释放。
- 只提供 `DROPEFFECT_COPY`；**绝不删除/移动/改写源文件**；不写剪贴板、无全局 hook、无窗口。
- `tb_do_drag_files` 仍为同步阻塞语义（直到拖拽结束或 10 分钟超时）；`g_last_effect` 在等待结束后写入。

### 3.3 导出 C ABI（`win/drag_out.cpp`）

```cpp
// 旧导出，签名不变
__declspec(dllexport) int32_t tb_do_available(void);                          // -> 1
__declspec(dllexport) int32_t tb_do_drag_files(uint64_t ptr_addr, uint64_t byte_len);
__declspec(dllexport) int32_t tb_do_last_effect(void);
// 新增自检导出（仅探针/诊断用；不进入拖拽循环、不碰剪贴板/文件）
__declspec(dllexport) int32_t tb_drag_out_selftest(uint32_t host_must_be_mta);
```

- `ptr_addr` / `byte_len`：UTF-8 文本首地址与字节长度（不是 UTF-16），`\n` 分隔绝对路径，C++ 侧 trim 两侧空格/`\t`/`\r`、跳过空行与不存在路径，单次上限 1 MiB。**`src/drag_out_bridge.blood` 原声明无需修改**（`tb_do_available` / `tb_do_drag_files(ptr_addr, byte_len)` / `tb_do_last_effect` 二进制签名完全一致）。
- `tb_do_drag_files` 返回码：
  - `> 0`：目标接受 COPY（`effect` 位，保留源项）
  - `0`：取消 / 目标未接受（保留源项）
  - `-1`：参数非法（null / 空 / 超 1 MiB）
  - `-2`：worker 线程 OLE/COM 初始化失败，或线程/事件创建失败
  - `-3`：没有仍存在的路径
  - `-4`：shell item / array / `IDataObject` 构造失败
  - `-5`：`SHDoDragDrop` 返回失败 HRESULT
  - **`-6`（新增）**：worker 10 分钟超时未结束（极长拖拽兜底；worker 自释放继续运行；宿主按失败/取消处理）
- `tb_drag_out_selftest(host_must_be_mta)`：
  - `host_must_be_mta != 0` 时先检查调用线程确实是 MTA（`OleInitialize` 必须返回 `RPC_E_CHANGED_MODE`；若返回 `S_OK` 会立即 `OleUninitialize` 并返回 `-2`，避免污染调用线程；`S_FALSE` 也已 STA，返回 `-2`）。
  - 随后在专用 STA worker 内：`OleInitialize` → 构造内存 `CF_HDROP`（`GlobalAlloc(GHND|GMEM_SHARE)` + `DROPFILES` + dummy 宽字符路径 `C:\Tidebar\selftest-dummy.txt`，仅内存，不创建文件）→ 自建最小只读 `HdropDataObject`（仅实现 `IDataObject`：`QueryInterface` / `QueryGetData` / `EnumFormatEtc(DATADIR_GET)` / `GetData(CF_HDROP)` + `DragQueryFileW` 校验回读路径）→ 创建 `FileDropSource` 并 `QueryInterface(IID_IDropSource)` → 释放 → `OleUninitialize`。
  - **不调用 `SHDoDragDrop`/`DoDragDrop`，不调用 `OleSetClipboard`/任何剪贴板 API**。
  - 返回：`0` 成功；`-2` 宿主非 MTA / worker OLE 初始化失败；`-3` 内存 HDROP 分配失败；`-4` `IDataObject` / 格式枚举 / `GetData` 校验失败；`-5` `IDropSource` 校验失败；`-6` worker 超时。

---

## 4. 任务 D：`win/shot_burn.cpp` 安全副本烧录导出

### 4.1 导出 C ABI

```cpp
// 旧导出：签名与行为完全不变（原地烧录：读 path -> 画 -> 写 "<path>.tmp" ->
// MoveFileExW(REPLACE_EXISTING | WRITE_THROUGH) 原子替换 path）
__declspec(dllexport) int32_t tb_shot_burn_png(uint64_t path_addr, uint64_t path_len,
                                               uint64_t data_addr, uint64_t data_len);

// 新导出：从 src 解码、烧录 data、写成全新 dst；绝不覆盖/改写 src 或已有 dst
__declspec(dllexport) int32_t tb_shot_burn_copy_png(uint64_t src_addr, uint64_t src_len,
                                                    uint64_t dst_addr, uint64_t dst_len,
                                                    uint64_t data_addr, uint64_t data_len);
```

- 所有路径/线段文本均为 UTF-8 `(ptr_addr, byte_len)`：`src`/`dst` 是路径字节地址与长度；`data` 是线段文本（`x0,y0,x1,y1,width,RRGGBB`，每行一段，同 `tidebar.shot_annotate.pack_for_png`），上限 8 MiB；路径上限 32767 字节。
- `tb_shot_burn_copy_png` 行为：
  1. `GetFullPathNameW` 规范化 `src`/`dst` 为绝对路径；`CompareStringOrdinal(..., TRUE)` 大小写不敏感比较，相等直接返回 **`-7`**（不读写任何文件）；
  2. `dst` 已存在（`GetFileAttributesW != INVALID_FILE_ATTRIBUTES`）直接返回 **`-8`**（不创建临时文件、不覆盖）；
  3. 解析 `data`（坏文本 `-4`；空/仅空白返回 `0` 且不创建 `dst`、不改 `src`）；
  4. 从 `src` 解码 PNG、绘制、编码到 `<dst>.tmp`，`MoveFileExW(tmp, dst, MOVEFILE_WRITE_THROUGH)`（**不带** `MOVEFILE_REPLACE_EXISTING`）；若竞态导致失败且 `dst` 已出现返回 `-8`，否则 `-6`；失败一律删除 `.tmp`；
  5. 返回烧录线段数 `>= 0`。
- `tb_shot_burn_png` 保持原有错误码 `-1..-6` 与原地替换行为（内部改为 `burn_png_file(path, path, segs, true)`，与旧路径逐字节一致），回归探针已确认。
- 完整错误码：`-1` 参数非法；`-2` 源文件缺失/不可读/过大；`-3` PNG 解码失败；`-4` 线段文本非法（或 >4096 段）；`-5` 编码/临时文件写失败；`-6` 原子移动失败；**`-7` 同路径（copy 专用）**；**`-8` 目标已存在（copy 专用）**。

---

## 5. `package.blood` 与 `libs` 核实结论

- **本任务未修改 `package.blood`，也没有新增 `.cpp` 文件**：`win/drag_out.cpp`（S2b 已建）和 `win/shot_burn.cpp`（S6b 已建）都已存在。二者由后续 Pass 2B 条件项 / Pass 3 按既有契约加入 `c_sources`：
  - `"win/drag_out.cpp"`：按 `CONTRACT-S2B-DRAG.md` §2 追加（例如 `c_sources: [..., "win/notify_host.cpp", "win/drag_out.cpp"]`）；
  - `"win/shot_burn.cpp"`：按 `CONTRACT-S6B-SHOT-BURN.md` 的 patch 追加（例如 `c_sources: [..., "win/notify_host.cpp", "win/shot_burn.cpp"]`）。
- **`libs` 无需新增**（已用 MSVC 仅用既有 lib 重新链接探针验证 `SHOT_LINK_RC=0` / `DRAG_LINK_RC=0`）：
  - `win/drag_out.cpp` 仅需 `ole32`（OLE/COM、`ReleaseStgMedium`）、`shell32`（shell item / `SHDoDragDrop` / `DragQueryFileW`）、`user32`（`GetAsyncKeyState`）与系统 `kernel32`；**不需要 `uuid`/`oleaut32`**（所有 IID/BHID 为 TU 内本地 GUID 常量）。
  - `win/shot_burn.cpp` 仅需 `windowscodecs`（WIC）、`gdi32`、`ole32`、`user32`、`shell32`；**不需要 `uuid`**（`IID_PPV_ARGS` 的 WIC GUID 由 `windowscodecs.lib` 提供，已实测去掉 `uuid.lib` 可链接）。
  - 以上库均在 `package.blood` 现有 `libs` 中（`ole32`, `oleaut32`, `shell32`, `user32`, `gdi32`, `windowscodecs`）。
- 若 Pass 3 想给宿主新增 `shot_burn` 副本 FFI，可在 `src/shot_burn_bridge.blood`（本任务未改）加：
  ```blood
  fn burn_copy_png(src_addr: u64, src_len: u64, dst_addr: u64, dst_len: u64,
                   data_addr: u64, data_len: u64) -> i32 = "tb_shot_burn_copy_png";
  ```
  `src/drag_out_bridge.blood` 无需改动（旧符号签名不变）。

---

## 6. 宿主接线指导（Pass 3 / integrator 可直接照抄）

### 6.1 `src/main.blood` 状态与持久化

```blood
// run_app 内
let se_path = /* %APPDATA%\Tidebar\settings_ext.json */ ""
let se_raw = /* 宿主读取文本，缺失为 "" */
let se = tidebar.settings_ext.from_json(se_raw)
let se_ps = tidebar.panel_settings_privacy.state_default()
let se_tab: i32 = 0   // 0 = AI/Agents 扩展页，1 = 隐私与联网扩展页，-1 = 原有 panel_settings 页面
```

宿主保存（纯模型不碰文件；用既有原子写，例如 `settings.save` 同款 `tidebar.bridge.Win.write_atomic`）：

```blood
// 保存 settings_ext.json（UTF-8），se = tidebar.settings_ext.validate_invariants(se) 已由 to_json 内部应用
let se_text = tidebar.settings_ext.export_json(se)
// 写入 %APPDATA%\Tidebar\settings_ext.json，建议临时文件 + MoveFileExW 原子替换
// 若独立写入失败，保留内存 se 并提示；主 settings.json 保存路径保持不变（U-15）
```

### 6.2 设置面板内切换扩展页签（`panel_id == 5`）

`panel_settings` 现有 6 页/`SetState` 不改；Pass 3 在设置面板的 draw / hit 分支里按页签 `page >= 6` 分派到新模块（本任务提供独立函数，不占新 surface / 新 panel_id）：

```blood
// draw（px, py 为设置面板左上角；p 为 tidebar.palette.Palette；hover 为上一帧命中 id）
if se_tab == 0 {
    tidebar.panel_settings_ai.draw(px, py, p, se, se_font_family, se_hover)
} else if se_tab == 1 {
    tidebar.panel_settings_privacy.draw_ex(px, py, p, se, se_master_on, se_hover, se_ps)
} else {
    tidebar.panel_settings.draw_ex(px, py, p, ss, page, se_hover)
}
```

```blood
// hit + click（AI 页）
let ai_id = tidebar.panel_settings_ai.hit(lx, ly, se)
if ai_id != tidebar.panel_settings_ai.ID_NONE {
    let act = tidebar.panel_settings_ai.toggle(se, ai_id)
    if act == tidebar.panel_settings_ai.ACT_EDIT_AGENTS_DIR {
        // 打开宿主文本输入框编辑 se.ai_agents_state_dir，确认后 se = validate_invariants(se)
    } else if act == tidebar.panel_settings_ai.ACT_EDIT_CUSTOM_URL {
        // 打开宿主文本输入框编辑 se.ai_custom_url（只接受 https://，否则 validate 自动关闭开关）
    } else if act != tidebar.panel_settings_ai.ACT_NONE {
        se = tidebar.panel_settings_ai.apply_action(se, act)
        // 持久化 settings_ext.json（to_json/export_json），重绘
    }
    repaint = true
}
```

```blood
// hit + click（隐私页，必须用 hit_ex 以在确认弹窗期间吞掉背景点击）
let pr_id = tidebar.panel_settings_privacy.hit_ex(lx, ly, se, se_ps)
if pr_id != tidebar.panel_settings_privacy.ID_NONE {
    let (pr_act, se_next) = tidebar.panel_settings_privacy.click(pr_id, mut se_ps, se)
    if pr_act == tidebar.panel_settings_privacy.CLICK_TOGGLED {
        se = se_next
        // 持久化 settings_ext.json
    } else if pr_act == tidebar.panel_settings_privacy.CLICK_MASTER {
        // 切换总闸：se = settings_ext.set_field_bool(se, settings_ext.F_MASTER_BLOCK, !se_master_on)
        // 若同时维护 privacy_cfg：privacy_cfg = privacy_cfg.set_master_block(privacy_cfg, !se_master_on)
        // 同步持久化两处
    } else if pr_act == tidebar.panel_settings_privacy.CLICK_EXPORT {
        // 宿主另存对话框选路径，写 tidebar.settings_ext.export_json(se)（UTF-8）
    } else if pr_act == tidebar.panel_settings_privacy.CLICK_IMPORT_CONFIRMED {
        // 宿主打开文件选择框读取 UTF-8 文本 -> let (se2, n) = apply_import(mut se_ps, se, text)
        // n >= 0 时 se = se2 并持久化；n == -1 保持原 se（非法 JSON 不改状态）
        let (se2, n) = tidebar.panel_settings_privacy.apply_import(mut se_ps, se, text)
        if n >= 0 { se = se2 /* 持久化 */ }
    } else if pr_act == tidebar.panel_settings_privacy.CLICK_RESET_CONFIRMED {
        let (se2, rc) = tidebar.panel_settings_privacy.apply_reset(mut se_ps, se)
        if rc == 0 { se = se2 /* 持久化 */ }
    }
    // CLICK_CONFIRM_ARMED / CLICK_IMPORT_CONFIRMED / CLICK_CONFIRM_CANCELLED 仅重绘弹窗
    repaint = true
}
```

- `draw_ex` 负责在 `se_ps.confirm_pending != CONFIRM_NONE` 时画模态确认框（背景变暗 + 确认/取消）；`hit_ex` 在弹窗打开时只返回 `ID_CONFIRM_YES` / `ID_CONFIRM_NO`。`draw`/`hit` 是无弹窗简版，宿主接入弹窗时必须用 `draw_ex` + `hit_ex`。
- `se_master_on`：传给隐私页的总闸展示值；推荐 `se.privacy_master_block || (privacy_cfg.cfg.master_block != 0)`，或仅用 `se.privacy_master_block`（如果宿主只采用 `settings_ext` 矩阵）。
- 宿主如需显示 7 类侧边栏：`通用 General` / `任务栏 Bar` / `应用与外观 Look` / `Home 面板与通知` / `AI limits 与 Agents` / `快捷键 Keys` / `隐私与联网 Privacy` —— 扩展字段已由 `SettingsExt` 覆盖（字体/缩放/不透明度、AI/Agents、Home 刷新与镜像、隐私矩阵/导入导出/恢复默认）；侧边栏第 7 个分类和 `panel_settings` 页签编号由 Pass 3 在 `panel_settings` 里接入本契约的两个 helper（本任务不改 `panel_settings` 既有签名/页数断言）。
- 各功能真正读取 `se` 的接入点（Pass 3 逐项）：
  - AI 开关/多账号：仅在 `se.ai_enabled` / `se.ai_multi_account` 为 true 时读取本地账户文件（`F-01/F-02`），无网络；
  - Agents：`se.ai_agents_enabled && tidebar.settings_ext.agents_ready(se)` 才读取 `se.ai_agents_state_dir`（为空用默认 `%LOCALAPPDATA%\Tidebar\agents`），对应 `F-03`；
  - 自定义 URL：`tidebar.settings_ext.custom_url_ready(se) && privacy_cfg.is_net_allowed(...)` 才发请求；
  - Home：`se.home_auto_md` 控制便签 Markdown 镜像写入，`se.home_refresh_s` 作为刷新周期（下限 2s）；
  - 字体/缩放/不透明度：宿主应用窗口字体族、DIP 缩放系数、bar 不透明度（不影响 `settings.json` 已有字段）；
  - 天气/GitHub/更新：分别用 `settings_ext.effective_net_allowed(se, NET_WEATHER / NET_GITHUB_FEED / NET_UPDATE_CHECK)` 作为额外门禁（与 `privacy_cfg` 双保险，任一拒绝即不发请求）。

### 6.3 截图保存副本（Pass 3 / 宿主）

```blood
// 保存涂鸦截图时：先尝试不覆盖副本；-7/-8 由宿主要么换名要么提示用户
let rc = tidebar.bridge_shot_burn.Native.burn_copy_png(
    src_cp.as_ptr(), src_cp.len(), dst_cp.as_ptr(), dst_cp.len(),
    data_cp.as_ptr(), data_cp.len())
// rc >= 0 已生成 dst（源文件保持不变）；rc == -7 同路径；rc == -8 目标已存在；其余负码见 §4
```

真实拖出：`src/drag_out_bridge.blood` 调用不变；宿主在 `ev.kind == 3` 仍同步调用 `drag_files`，现在内部自动经 STA worker，MTA 主线程不再恒返 -2；`-6` 可按 `OUT_FAILED` 处理。`drag_model.drop_outcome` 无需修改。

---

## 7. 安全红线

- 所有联网开关默认 false；`privacy_master_block` 为 true 时 `effective_net_allowed` 对所有项返回 false，且总闸开关不自动改写子开关。
- 导入配置与恢复默认必须经过「点击按钮 → 弹窗确认 → `apply_import`/`apply_reset`」两步；确认前 `apply_*` 一律 `-1` 且状态不变；直接调用 `click` 只 arm，不应用。
- `settings_ext.blood` / 两个面板的 `hit` / `toggle` / `click` 为纯模型，不读写文件/网络/剪贴板；文件 I/O 只在宿主显式动作（保存、导出、导入、恢复默认确认后）执行。
- C++ 探针绝不进入真实 `SHDoDragDrop`/`DoDragDrop`，不调用 `OleSetClipboard`/`OpenClipboard`，不弹 GUI，不启动 `tidebar.exe`，不操作任务管理器/Explorer，不访问外网；仅操作 `D:/18225/Temp/settings-sta/` 下合成文件。`tb_shot_burn_copy_png` 对同路径/已存在目标在任何读写前直接拒绝，永不覆盖已有文件。
- `tools/verify-shot-burn.py` 依赖 `tb_shot_burn_png` 原地替换行为，该接口保持逐字节兼容；本任务未运行会写 `docs/` 的仓库脚本（CPU 礼让），只用 Temp 探针回归验证旧行为。

---

## 8. 诚实覆盖边界（哪些已覆盖、哪些仍需宿主/实机）

**已由模型/探针覆盖**：
- F-05 扩展字段模型（17 字段）：默认值、不变量钳制、URL https 校验、逐字段容错 JSON、未知键忽略、导入合并计数/非法 -1、导出往返、恢复默认、总闸与 5 项矩阵全组合（32 种）不变量。
- AI / Agents 扩展页：4 个开关 + 2 个编辑字段的命中几何、动作码、`NET_NOTES_*` 逐项明示文案、隐私状态卡片、状态往返持久化。
- 隐私与联网页：总闸卡、5 项矩阵 + 数据去向文案、导出/导入/恢复默认按钮、二次确认状态机（确认前不改状态、确认后应用、交叉确认拒绝、取消清除、模态命中拦截）、完整导出→恢复→导入往返。
- C++ 探针：MTA 下 `OleInitialize` 返回 `RPC_E_CHANGED_MODE` 根因复现；专用 STA worker 内 `OleInitialize` → 内存 `CF_HDROP` → `IDataObject` 查询/枚举/GetData 回读 → `IDropSource` → `OleUninitialize` 全链返回 0；旧 `tb_shot_burn_png` 原地烧录回归 5 段像素验证；新 `tb_shot_burn_copy_png` 新文件/源不变/-7/-8/坏数据/空数据/中文路径。

**仍需宿主接线或实机（本任务按铁律未执行）**：
- 7 类侧边栏页签的视觉整合、扩展字段实际生效（应用字体族/UI 缩放/bar 不透明度、Home 刷新定时与便签 Markdown 镜像、AI 账户读取、Agents 状态目录读取与 `F-03` 联动、各功能真正调用 `effective_net_allowed`/`custom_url_ready`/`agents_ready`），以及 `settings_ext.json` 的原子写入与 `.corrupt` 备份策略（由 Pass 3/宿主实现；`from_json` 已做逐字段回退）。
- 导出/导入的系统文件对话框、编辑 URL/状态目录的文本输入框、导出/导入/恢复默认的 UI Automation 黑盒验收（尤其 `config.json` → `settings.json` 的 U-15 口径说明与主设置面板实时预览）。
- 真实 OLE 拖出到资源管理器/记事本/聊天输入框的实机验证（拖拽循环、光标、取消、失效路径降级、源文件不被改写）——本任务仅证明 MTA 根因与 STA worker 对象链，未做真实拖拽。
- 真实 `tidebar.exe` 构建下 `win/drag_out.cpp` + `win/shot_burn.cpp` 同时加入 `c_sources` 的完整 `blood build` 与 PE 导入零第三方 DLL 门禁（本任务只做 `cl` Temp 探针链接，未跑 `blood build`）。
- 文本/图片条目拖出（非 `CF_HDROP`）仍不在 `drag_out.cpp` 范围；`WM_DROPFILES` 接收拖入仍待 `comp_host` owner。
