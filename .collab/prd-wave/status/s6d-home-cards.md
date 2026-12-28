# S6d 状态 — Home 卡片模块开关/顺序/密度纯配置模型（PRD C-06 剩余）

更新时间：2026-12-29 03:43（Worker：S6 / Claude Code，task `task_af98dd657853`，dispatch `ctx_ffc5f9a46aba`）

## 状态：完成（已 commit，待 integrator 合入；未 push）

基线：`git merge main` 已快进对齐 `6524af5`；未 push、未 merge main 到远端；未启动 `tidebar.exe`、未 `blood build`、未 GUI verify、未 `taskkill`。

### 交付（仅 1 个新文件，未改任何现有文件）
- **新建 `src/home_cards_cfg.blood`**（`tidebar.home_cards_cfg`，纯函数零 bridge，**23 条测试**）：
  - 8 卡常量 `CARD_CALENDAR=1, CARD_AGENDA=2, CARD_TODO=3, CARD_MUSIC=4, CARD_TIMER=5, CARD_NOTES=6, CARD_WEATHER=7, CARD_SYS=8`；`DENSITY_STD=0 / DENSITY_COMPACT=1`；`ORDER_MIN..ORDER_MAX=0..7`。
  - `@derive(Copy, std.Json) CardCfg { id, enabled, order, density }`；`@derive(std.Json) Cfg { cards: Vec<CardCfg> }`。
  - `cfg_default()`：8 张卡全在，**仅 `CARD_WEATHER` 默认 `enabled=0`**（其余 1），`order=id-1`，`density=0`。
  - 查询：`is_enabled`（未知 id → false）、`density_of`、`ordered_ids`（按 order 升序、同 order 以 id 兜底，无重复）、`only_enabled_order`（**只含 enabled=1 的显示顺序列表** —— 面板只渲染它即可满足「禁用某卡片后不再渲染」）、`card_count/enabled_count`、`card_title/density_label`、`valid_card_id`。
  - 变更：`set_enabled(mut c, id, on) -> Cfg`、`toggle_density(mut c, id) -> Cfg`、`move_card(mut c, id, dir) -> Cfg`（相邻交换并重排 order=0..7；边界/未知/`dir=0` 均 no-op；反向再移一次精确复原）。实现细节：Blood 不允许返回 `mut` 借用，三个函数**就地修改 `mut c` 并返回 owned 克隆**（调用方可用返回值或只靠原地效果）。
  - 区域掩码：`card_mask / mask_for / mask_enabled`；bit0 音乐、bit1 计时、bit2 列表区（TODO）、bit3 周历（CALENDAR）、bit4 议程（AGENDA）+ bit5 笔记、bit6 天气、bit7 系统状态；默认 mask=191；`mask_enabled(mask_for(c), id) == is_enabled(c, id)`（256 种组合全扫测试）。
  - JSON：`to_json / from_json / cfg_sanitize`（沿用 main 现版 `settings.blood`/`clipboard.blood` 的 `@derive(std.Json)` + sanitize 范式；`CardCfg` 无字符串字段，无需手写转义）：坏 JSON → `cfg_default()`（天气关）；缺卡 id 补齐默认；重复 id 首条胜出、未知 id 丢弃；enabled/density 规范 0/1；order 夹到 0..7 后按 (order,id) 重排成 0..7 排列。
- **契约** `E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-HOME-CARDS.md`：
  - ①纯模块无 bridge，直接可用，无需改 `package.blood`；
  - ②`main.blood` 持久化建议：独立 `%APPDATA%\Tidebar\home_cards.json`（`cards_dir/path/load/save` + `Win.write_atomic`，同 stash/modes 模式，不碰共享 `settings.Config`）+ 状态 `let home_cards = cards_load()`；
  - ③菜单入口：顶级子菜单「Home 卡片显示开关」，父项 `cmd 325`、子项 `cmd = 325 + card_id` = `326..333`（**不进「面板与工具」**，不影响 verify 12 项断言）；给 `win/comp_host.cpp` 的 `g_home_cards_mask` + `tb_home_cards_menu(mask)` + 子菜单勾选创建完整片段、`src/bridge.blood` 的 `Win.home_cards_menu(mask)` 一行、`main.blood` 的 `cmd 326..333` 分支；并注明请 lead 在 `MENU-IDS.md` 登记 325–333（当前表未占用；退路 491–499）；
  - ④渲染过滤：本 worker 不改 `panel_home.blood`；给出下一 Pass 的 `home_draw_cfg(..., mask)` 包装思路（bit0 音乐卡/bit1 计时/bit2 列表区/bit3 周历/bit4 议程；全开快路径直接调现有 `home_draw`；关位则不画该区 = 满足「禁用某卡片后不再渲染」；命中侧同样按 mask 裁剪）以及 `mask_for(cfg)` 作为唯一数据源；诚实说明在 wrapper 落地前开关只持久化/勾选，画面不变；
  - ⑤当前 Home 区域 ↔ 8 卡语义映射表（CALENDAR→周历+月历 tab、AGENDA→日程 tab+今日议程、TODO→待办 tab/list、MUSIC→媒体卡、TIMER→计时行、NOTES/WEATHER/SYS 尚无可视卡）。

### 验证
- `blood check` → ok
- `blood test -k home_cards_cfg` → **23/23**（首次 22/23：天气在测试前段已上移 2 步，再上移 3 步落 index 1 而非 index 3，修正断言后全绿）
- 未跑全量 `blood test` / `blood build` / GUI。

### 提交
- commit：`fb9bed1` on `TryWorld2026/s6-stash-shot`（基线 `6524af5`；仅新增 `src/home_cards_cfg.blood`，966 行）
- 未 push、未 merge main 到远端；未启动 tidebar.exe、未 GUI verify、未 taskkill、未 blood build、未跑全量 blood test。
