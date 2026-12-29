# S6e 状态 — Home 卡片开关落实到绘制层（`panel_home.home_draw_cfg` / `home_hit_cfg`）

更新时间：2026-12-29 04:06（Worker：S6 / Claude Code，task `task_9389fba05bbb`，dispatch `ctx_83fb8cf60a25`）

## 状态：完成（已 commit，待 integrator 合入；未 push）

基线：`git merge main` 已快进对齐 `9326e6d`（含 S6d 的 `home_cards_cfg.blood` 与 B7b 的 `home_draw_lang`）；未 push、未 merge main 到远端；静默窗口内未跑全量 test/build；未启动 `tidebar.exe`、未 taskkill、未 GUI verify。

### 交付（仅修改 `src/panel_home.blood`；未改 `home_cards_cfg.blood`）
- **掩码常量与门控**（与 `tidebar.home_cards_cfg.MASK_*` 同 bit 布局）：
  `HMASK_MUSIC=1`（媒体卡）、`HMASK_TIMER=2`（计时芯片行）、`HMASK_LIST=4`（标签轨+列表区 ← CARD_TODO）、`HMASK_WEEK=8`（周历条 ← CARD_CALENDAR）、`HMASK_AGENDA=16`（今日议程行 ← CARD_AGENDA）、`HMASK_ALL_DRAWN=31`、`HMASK_DEFAULT=191`（== `home_cards_cfg.mask_for(cfg_default())`，仅天气位 0）；`pub fn region_on(mask, bit) -> bool`。
- **`pub fn home_draw_cfg(px, py, p, state, board, today, mins, timer_label, clips, events, mask: i32, lang: i32)`**（needs 与 `home_draw_lang` 相同）：
  - `draw_header` 与 `draw_add_row` 始终绘制（面板骨架）；其余 5 区块按 `region_on(mask, HMASK_*)` 决定是否调用 `draw_music_card` / `draw_timer_row` / `draw_tabs`+`draw_list` / `draw_calendar` / `draw_agenda`；关闭位完全不画（无占位），其余区块保持原固定坐标（不做空洞回填重排，契约诚实写明）。
  - `home_draw_lang(..., lang)` 改为调用 `home_draw_cfg(..., HMASK_DEFAULT, lang)`；`home_draw` 保持调用 `home_draw_lang(..., -1)` → 旧路径等价于 default mask 191（5 位全开）→ 调用顺序/坐标/子函数与原版逐像素一致。
- **`pub fn home_hit_cfg(mask: i32, state: HomeState, x: f32, y: f32) -> i32`**：关闭位对应控件直接返回 `ID_NONE`（音乐 300..302、计时 400..403、标签 200..202、列表行 100../600../700..、周历 500/501/510..516、议程 700..701）；齿轮 450 与添加行 710 始终命中；越界/位 5..7 不启用任何区域；`home_hit` 保留并委托 `home_hit_cfg(HMASK_DEFAULT, ...)`（逐点等价，含 20 点网格 × 3 tab）。
- **新增 11 条测试**（`panel_home.blood` 共 47 条）：掩码常量/卡片位与 `home_cards_cfg` 默认一致（`HMASK_DEFAULT == mask_for(cfg_default()) == 191`、5 已画区块位全开、天气位关、位 5/7 忽略）、`region_on` 与 6 个区块矩形互不相交、`home_hit_cfg` 全开时控制点逐项与 `home_hit` 一致、20 点网格×3 tab 全等、关 `HMASK_MUSIC`/`HMASK_TIMER`/`HMASK_LIST`/`HMASK_WEEK`/`HMASK_AGENDA` 各自命中 -1 且其余区域仍命中、零掩码仅齿轮+添加行命中、经 `home_cards_cfg.set_enabled` → `mask_for` 驱动命中门控（含全关仅骨架、重新启用即恢复）。
- **契约** `CONTRACT-HOME-CARDS.md` 顶部已插入「⚠️ S6e 更新」节（覆盖旧「画面过滤待 wrapper」表述；§2.4 标注已被取代）：包含可粘贴的 `main.blood`（cards_dir/path/load/save、`home_cards_st` + `set_home_cards_mask` 启动同步、`home_draw_cfg(..., mask_for(home_cards_st), -1)`、`home_hit_cfg(mask_for(...), ...)`、`cmd 326..333` 切换+存盘+勾选同步）、`bridge.blood`（`Win.set_home_cards_mask`）、`comp_host.cpp`（`g_home_cards_mask=191`、`tb_set_home_cards_mask` 导出、顶级「Home 卡片显示开关」子菜单 326..333 带 `MF_CHECKED`，不进「面板与工具」不影响 12 项断言）；并提示在 `MENU-IDS.md` 登记 325–333（未占用；退路 492..499）。

### 验证
- `blood check` → ok
- 临时副本 `D:/18225/Temp/s6e-check`（当前 main 9326e6d 复制后贴入 main+bridge+comp_host 三处片段）：`blood check` → **ok: check**（`main.blood` 对 `home_draw_cfg`/`home_hit_cfg` 签名、`set_home_cards_mask`、`cards_*` 调用全部通过；`comp_host.cpp` 为 C++ 片段未编译，仅文本核对）
- `blood test -k panel_home` → **47/47**（原 36 + 新增 11；首次 46/47：最后一测试链里把已禁用的 CALENDAR 误断言为可点，重写该测试后全绿）
- `blood test -k home_cards_cfg` → **24/24**（23 条模型测试 + panel_home 里 1 条引用 home_cards_cfg 的掩码一致性测试）
- 未跑全量 test/build、无 GUI。

### 提交与清理
- commit：`5f23c0e` on `TryWorld2026/s6-stash-shot`（基线 `9326e6d`；仅修改 `src/panel_home.blood`，+474/-43；`src/home_cards_cfg.blood` 未改）
- 临时副本 `D:/18225/Temp/s6e-check` 已清理（patch 脚本 `D:/18225/Temp/s6e_apply_patch.py` 保留在 Temp 供复核）
- 未 push、未 merge main 到远端；静默窗口内未跑全量 test/build；未启动 tidebar.exe、未 GUI verify、未 taskkill。
