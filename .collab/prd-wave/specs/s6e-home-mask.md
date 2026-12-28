你是 Tidebar PRD 冲刺的续作 worker（沿用你当前工作树 `C:/Users/18225/orca/workspaces/Tidebar/s6-stash-shot`，先 `git status` 确认干净后 `git merge main` 对齐最新 main——干净合并到你的 home_cards_cfg 已合入的最新 main）。
**当前处于 CPU 静默窗口（至约 04:25）**：禁止全量 `blood test`、`blood build`；只跑 `blood check` 与 `blood test -k panel_home` / `-k home_cards_cfg`。**禁止** `tidebar.exe`、GUI verify、`taskkill`、模拟鼠标键盘！
只改分配给你的文件；绝不 push/merge main。共享契约/status 写主工作树绝对路径 `E:/CodingXM/Tidebar/.collab/prd-wave/...`。Blood：`let` 可重赋值、无 `let mut`、`mut` 参数、无分号、`while`、顶层 `test`；含 `str` 的 struct 不加 `@derive(Copy)`。

# 任务 S6e：把 Home 卡片开关真正落实到绘制层 —— `panel_home.blood` 新增 `home_draw_cfg`（掩码控制各区块是否绘制），保证默认全开像素与现状完全一致
状态文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/status/s6e-home-mask.md`
契约文件（更新你已有的契约）：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-HOME-CARDS.md`（**顶部插入「⚠️ S6e 更新：home_draw_cfg 已交付，掩码关闭即不再渲染」节**，覆盖你上一版说「画面过滤待 wrapper」的旧表述！）

## 你的文件边界（只允许这两个仓库文件；不碰 `comp_host.cpp`、`bridge.blood`、`main.blood`）
- `src/panel_home.blood`（已核实当前没有其他 worker 在写它：B7b 加的 `home_draw_lang` 已合并进 main；你在此基础上扩展，保留全部现有 pub 函数签名不变）
- 不改 `home_cards_cfg.blood`（除非发现 bug，改后跑 `-k` 测试）
共享：更新 `CONTRACT-HOME-CARDS.md`、`status/s6e-home-mask.md`。

## 先读
1. 你自己的 `src/home_cards_cfg.blood`（`mask_for` 默认掩码、`card_mask`/`mask_enabled` 的 bit 位定义与对应卡片映射，把 bit 常量列清）；
2. 当前 `src/panel_home.blood` 的 `home_draw` / `home_draw_lang`（B7b 加了 `home_draw_lang(..., lang)`）内部结构：看清它调用哪些内部绘制子函数（如音乐卡、计时芯片、标签+列表区、周历、议程、底部添加行——把区块与 `mask` bit 的映射一一对应写清，特别注意 `home_cards_cfg.mask_for` 默认掩码是多少（如 191 或 255，读代码确认实际默认值！），让 `home_draw` 默认走 `mask = 该默认全开掩码` 时**绘制的区块与现状一个不多一个不少、坐标完全不变**！）。

## 交付要求
1. 在 `src/panel_home.blood` 新增：
   `pub fn home_draw_cfg(px, py, p, state, board, today, mins, timer_label, clips, events, mask: i32, lang: i32)`（前 10 个参数与现有 `home_draw` 完全一致，末尾追加 `mask: i32, lang: i32`；`needs` 与原 `home_draw` 完全一致）。
   - 让 `home_draw_lang(..., lang)` 内部改为调用 `home_draw_cfg(..., 默认全开掩码常量, lang)`；`home_draw` 保持调用 `home_draw_lang(..., -1)`（或同样默认全开掩码）——**重构后旧路径像素与原版完全一致**（通过测试验证绘制分区块调用逻辑与 rect 常量未变）。
   - `home_draw_cfg` 按 mask 位决定各区块是否绘制：
     - 音乐卡位（bit0 或你契约里定义的 `MASK_MUSIC`）：为 0 时**不画音乐卡**；
     - 计时芯片位（`MASK_TIMER`）：为 0 时不画计时芯片行；
     - 列表区/标签位（`MASK_TODO`/`MASK_LIST`）：为 0 时不画标签轨与列表区（或保留标签仅隐藏列表内容？选整块不画并写清与 `CARD_*` 的映射）；
     - 周历位（`MASK_CAL`）：为 0 时不画周历条；
     - 议程位（`MASK_AGENDA`）：为 0 时不画议程区；
     - **底部添加行与顶部问候时钟始终绘制**（保证面板骨架可用，写注释说明）。
   - 各区块位置保持原固定几何位置（本期不做空洞回填重排——在契约诚实写明「关闭某卡片后该区块不渲染，其余卡片保留原坐标；固定槽位重排留后续」——PRD 验收「禁用某卡片后断言不再渲染」满足！）。
   - `hit` 保护：`home_hit` 若某卡片被隐藏其区域还能点出 id 会误触——因为 `home_hit` 签名不能加 mask 参数，提供一个 `pub fn home_hit_cfg(mask: i32, state: HomeState, x: f32, y: f32) -> i32`（`mask` 中对应区域被关时直接返回 `-1` 不命中该区域控件，开启时委托原 `home_hit`！）并在契约让 integrator 点击处改用 `home_hit_cfg(mask, ...)`。这是很重要的交互正确性细节！
2. 测试（在 `panel_home.blood` 内）：
   - 原有全部测试（含 B7b 的 36 条）不改动断言全数通过；
   - 新增 ≥ 8 条测试：`home_hit_cfg` 在关闭音乐位时点击原音乐按钮坐标返回 `-1`、开启时返回原音乐按钮 id；关闭列表区时待办 id `home_hit_cfg` 返回 -1；关闭周历位时周历翻页按钮 `500/501` 返回 -1；开启全部位时 `home_hit_cfg` 与 `home_hit` 全区域逐点一致（抽 20 个代表点断言一致）；`home_draw_cfg` 默认掩码常量 == `home_cards_cfg.mask_for(home_cards_cfg.cfg_default())`（直接调 `home_cards_cfg` 纯函数断言掩码常量和你的默认 mask 常量一致！**这能保证 `cfg_default()` 打开 Home 时渲染和现状完全一致**——测试这一条若不等就修正默认掩码常量或映射！）；
   - 同时测试 `home_cards_cfg` 默认关掉天气卡不影响这 5 个已画区块（默认 5 个已画区块位全部开启）。
3. 验证（遵守静默窗口）：`blood check` ok、`blood test -k panel_home` 与 `-k home_cards_cfg` 全绿；**不跑全量 test/build**。

## 契约更新（让 integrator 直接照贴就能用且过编译）
在 `CONTRACT-HOME-CARDS.md` 顶部「S6e 更新」节写**完整、可编译**的接线片段（`main.blood` + `win/comp_host.cpp` + `src/bridge.blood` 三处都给代码文本，但提醒 integrator **合并进现有内容不要覆盖**）：
1. `main.blood`：加载/保存 `home_cards.json` 的小 helper（读 `%APPDATA%\\Tidebar\\home_cards.json` 用 `Win.write_atomic` 保存）与 `let home_cards_cfg_st = ...`；绘制分支把 `home_draw`（或 S1 之后的 Home 绘制调用）替换为 `home_draw_cfg(..., tidebar.home_cards_cfg.mask_for(home_cards_st), lang_val)`；点击分支把 `home_hit` 换成 `home_hit_cfg(mask, ...)`；菜单 cmd **326..333** 处理（`326` 对应 `CARD_CALENDAR=1` … 按 `MENU-IDS.md` 登记的 `card_id = cmd - 325`：`let cid = cmd - 325;` → `home_cards_st = tidebar.home_cards_cfg.set_enabled(home_cards_st, cid, !tidebar.home_cards_cfg.is_enabled(home_cards_st, cid))` → 写盘持久化 → `repaint = true`）；
2. `comp_host.cpp` / `bridge.blood` 菜单子项：给**最小改动**方案：在「安全与任务栏」或顶级新子菜单（由 integrator 选位置，避开 Pass 1 加的「面板与工具」12 项）加 8 个复选菜单项 cmd 326..333，勾选状态用一个静态 `int g_home_cards_mask = 191` + 导出 `tb_set_home_cards_mask(int)`（给 `comp_host.cpp` 3 行静态变量 + `__declspec(dllexport)` setter + `AppendMenuW` 带 `MF_CHECKED` 的循环代码 + `bridge.blood` `Win` service 加 `fn set_home_cards_mask(m: i32) = "tb_set_home_cards_mask"` 声明片段，并在 main 启动/每次切换后调用它同步勾选！）——在仓库外临时副本把这三处片段都贴入并跑 `blood check`（即使 Pass 1 未合并，在基于当前 main 的临时副本也能跑 `blood check`；验证 `main.blood` 调用与 `panel_home` 签名完全匹配！）通过后在报告里注明「main/bridge/comp_host 片段已在当前 main 基线临时副本验证 blood check ok」。
commit 你的 `panel_home.blood`（以及改了的 `home_cards_cfg.blood` 若有），worker_done 简明回报。目标 35 分钟。
