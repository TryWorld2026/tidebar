这是你（S6 系列 worker）的下一棒（同一工作树 `C:/Users/18225/orca/workspaces/Tidebar/s6-stash-shot`）。你的 S6c 已合入 main。先 `git status` 确认干净，`git merge main` 对齐最新 main（快进/干净合并）。

# S6d：PRD `C-06` 剩余 —— Home 卡片模块显示开关、顺序与紧凑/标准密度纯配置模型（`src/home_cards_cfg.blood`）
状态文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/status/s6d-home-cards.md`
契约文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-HOME-CARDS.md`

## 严格文件边界（只新建这一个纯 Blood 文件；零 bridge；不改 `panel_home.blood` 或任何现有文件！）
- `src/home_cards_cfg.blood`（namespace `tidebar.home_cards_cfg`，测试同文件；**不跑 GUI/tidebar.exe/taskkill/build**，只跑 `blood check` 与 `blood test -k home_cards_cfg`）
共享：`CONTRACT-HOME-CARDS.md`、`status/s6d-home-cards.md`（绝对路径写主工作树共享目录）。

## 先读（只读）
1. `docs/PRD.md` 的 `C-06` 行（原文：「Home 面板（聚合主页）：点击时钟/胶囊/热键打开的聚合玻璃面板，**包含可自由组合排序的卡片模块（用户在设置勾选与拖动排序）**：①日历月视图…②日程列表…③Todo…④媒体大卡片…⑤番茄钟与专注控制…⑥快捷笔记/便签…⑦天气卡（默认关）…⑧系统状态摘要…**各卡片支持独立开关与紧凑/标准密度**。验收：黑盒…禁用某卡片后断言不再渲染」）；
2. `src/settings.blood` 的手写 JSON 编码/解码/默认值迁移风格与 `src/clipboard.blood` 的 JSON 转义函数。

## 交付：`src/home_cards_cfg.blood`
1. 定义 PRD 要求的 8 个卡片 ID 常量：`CARD_CALENDAR=1, CARD_AGENDA=2, CARD_TODO=3, CARD_MUSIC=4, CARD_TIMER=5, CARD_NOTES=6, CARD_WEATHER=7, CARD_SYS=8`（当前 Home 页面已画的有音乐、计时、待办/日程/剪贴板标签、周历、议程等——你的配置模型提供统一 id 并能映射到当前 Home 各区块的开关控制语义）。
2. `@derive(Copy) pub struct CardCfg { id: i32, enabled: i32, order: i32, density: i32 }`（全数值字段可 `@derive(Copy)`：`enabled` 0/1；`order` 排序序号 0..7；`density` 0 标准/1 紧凑，常量 `DENSITY_STD=0, DENSITY_COMPACT=1`）。`Cfg { cards: Vec<CardCfg> }`。
3. 纯函数：
   - `cfg_default() -> Cfg`（8 张卡全部存在，`enabled=1` 除了 **`CARD_WEATHER` 默认 `enabled=0`**（PRD「天气默认关、本地优先」！），`order` 按 `1..8` 顺序，`density=0`）；
   - `is_enabled(c: Cfg, card_id: i32) -> bool`（禁用卡片断言不渲染的判断依据！未知 card_id 返回 false）；
   - `set_enabled(mut c, card_id: i32, on: bool) -> Cfg`（找不到 id 原样返回不崩；测试禁用某卡片后 `is_enabled` 为 false、其它卡片不受影响）；
   - `toggle_density(mut c, card_id: i32) -> Cfg`（0↔1 翻转）与 `density_of(c, card_id) -> i32`；
   - `move_card(mut c, card_id: i32, dir: i32) -> Cfg`（在**已排序**序列中上移 `dir=-1` / 下移 `dir=1`：先按 `order` 找到目标当前位置交换相邻项的 `order` 值 —— 实现后 `ordered_ids(c) -> Vec<i32>` 返回按 `order` 升序排列的 id 列表；测试边界第 0 个上移不变、最后下移不变、交换两次恢复、移动后 `ordered_ids` 顺序精确符合预期）；
   - `only_enabled_order(c) -> Vec<i32>`（按顺序只返回 `enabled==1` 的卡片 id —— 面板只渲染这个列表即可保证「禁用某卡片后不再渲染」！测试禁用 2 张卡后列表长度 = 6 且不含被禁 id）；
   - JSON 持久化 `to_json(c) -> str` / `from_json(s: str) -> Cfg`（缺某卡片 id 时补齐默认配置；越界 `density/order` 修正；`enabled` 非 0/1 规范为 0/1；坏 JSON 回 `cfg_default()`；保证 `ordered_ids` 无重复 id！测试：往返保持 enabled/order/density、部分缺失 JSON 补齐 8 张卡、坏 JSON 回默认天气关闭）。
4. ≥ 22 条测试：默认天气关其它开、禁用后 `only_enabled_order` 不含该卡片（对应 PRD 验收「禁用某卡片后断言不再渲染」）、重新启用恢复、密度翻转、move_card 边界与交换往返、JSON 往返与迁移补齐。

## 契约（给 integrator 落地建议）
写 `CONTRACT-HOME-CARDS.md`：①纯模块无 bridge 直接可用；②由于当前 `src/panel_home.blood` 是固定分区排布（从上到下固定位置画卡片），给出**最稳妥的落地路径**：在 `main.blood` 持有 `home_cards: Cfg` 存 `%APPDATA%\\Tidebar\\home_cards.json`（设置面板「Home 卡片」分类可加开关，或先通过顶级菜单 cmd **325**（遵循 `.collab/prd-wave/MENU-IDS.md`！读取本表用未占用号）「Home 卡片显示开关」子菜单 `cmd = 325 + card_id`（值 326..333 对应 8 张卡，在契约说明编号规则）逐项勾选开关，勾选直接改 `home_cards` 并写盘）；面板渲染过滤说明：由于固定坐标 Home 改动面大，第一阶实现「开关关闭对应区块不绘制/替换为折叠占位（不画即满足禁用不渲染）」需要在 `panel_home` 内部传入开关掩码 —— 给出**最小且具体的 `panel_home` 增参建议**：新增 `home_draw_cfg(..., mask: i32)`（bit0 音乐卡、bit1 计时芯片、bit2 列表区、bit3 周历、bit4 议程 —— 但本 worker **不改** `panel_home.blood`，只给后续 Pass 一个 10 行函数包装思路，或者直接说明由 integrator 在设置层/下一批给 `panel_home` 加掩码函数）；若 integrator 想立刻全量生效，在契约提供一个独立函数 `mask_for(cfg: Cfg) -> i32`（把开关组合成一个 bitmask 整数供上面掩码函数使用！）实现并测试 `mask_for` 与 `is_enabled` 的一致性。commit 仅你的新文件，worker_done 简明回报。目标 25 分钟。
