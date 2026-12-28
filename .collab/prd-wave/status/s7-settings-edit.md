# S7 状态 — 设置中心就地编辑（F-05）与运行时应用映射

- 负责人：S7（s7-settings-edit），dispatch `ctx_d8789992a475`
- 工作树：`C:\Users\18225\orca\workspaces\Tidebar\s7-settings-edit`，分支 `TryWorld2026/s7-settings-edit`，基线 `7886c88`
- 契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-S7-SETTINGS.md`（`main.blood` 精确可粘贴补丁；已在一份临时副本上整套套用并 `blood check` → `ok: check`）

## 当前状态：实现 + 验证完成，已提交（commit `9fca6e3`）

### 已完成
- `src/settings_map.blood`（新，666 行，12/12 测试）：
  - 20 个真实设置项（外观 7 / Bar 与布局 8 / 动效 2 / 语言 1 / 启动 1 / 快捷键与隐私 1），全部 1:1 对应 `main.blood` live 变量与 `settings.json` 字段；
  - `items_for_cat / item_cat / item_kind / item_label / item_n_opts / opt_value / opt_label / value_index / value_label / next_value / set_option_value / strength_float_of`；
  - `menu_cmd_of(item, value)` 映射到现有右键菜单 cmd（100..264）+ 命中 id 编解码 `hit_of_item / item_of_hit / opt_of_hit`（`1000 + item*16 + opt`，与 100..111 / 2000..2015 不冲突）。
- `src/panel_settings.blood`（重写，1140 行，15/15 测试）：
  - `SetState`（Copy）+ `state_default()`（与 settings.defaults 一致）+ `value_of`；
  - `draw_ex(px, py, p, st, page, hover_id)`：6 分类侧栏 + 真实控件行（Smooth 胶囊拨动开关 / 2–5 档分段按钮 / 6 档循环 pill `‹ 当前值 ›` / 16 语言网格 / 壁纸按钮 / 中键分段 / 2 列快捷键表 + 隐私卡）；Smooth 质感 token（card 6.5% / track 12% / raised 17%，浅色 46% / 8% / 88%，p.faint 不再当外框）；
  - `hit_ex(st, x, y, page)`：分类 100..105、设置项 `1000+item*16+opt`、壁纸按钮 110/111、语言 2000..2015；所有行/控件在 640x440 内；
  - `click_ex(id, cur_val)` 纯函数：bool 翻转 / 分段直选 / 循环回绕 / 语言格子；`click(id, lang)` 仍只做 native 壁纸动作；
  - 兼容旧 `W/H/hit/click/draw` 签名（旧 `draw/hit` 包装默认状态，旧 `main.blood` 仍可 `blood check`）。
  - 保留 `act_label / key_combo_text / shortcut_rows / category_title` 等公共函数与既有快捷键测试。
- 契约 `CONTRACT-S7-SETTINGS.md`：`set_hover`、`SetState` 构造、`panel_id == 5` 点击分支完整替换（逐项更新 live 变量 + 副作用 + `persist(...)`）、绘制分支替换、菜单 cmd 对照表、热重载幂等说明、验证清单、已知边界。

### 验证记录（工作树）
- `blood check` → `ok: check`
- `blood test -k settings_map` → 12/12 passed
- `blood test -k panel_settings` → 15/15 passed
- 临时副本套用契约 `main.blood` 补丁 → `blood check` → `ok: check`
- 全量 `blood test` → 503/503 passed（failed=0 skipped=0 refused=0）

### 关键契约要点（给 integrator）
1. `set_hover: i32 = -1`；打开设置面板三处入口（cmd 284 / quick 903 / Home 450）建议 `set_hover = -1`。
2. 点击分支（约 main:2500，锚点 `} else if panel_id == 5 {`）整段替换为契约 §3.2：`SetState` 快照 → `hit_ex` → `click_ex` → 按 item 更新 live（预设/动效速度重算 `cur_period/cur_zeta`，尺寸/圆角/间距重算 `sp`，强调色 3/4 调取色/输入框，自启写注册表，中键调 `set_middle_mode`）→ `persist(...)`。
3. 绘制分支（约 main:3281，锚点 `} else if pan_vis == 5 {`）替换为契约 §3.3：同款 `SetState` → `draw_ex(..., set_page, set_hover)`。
4. `W/H` 保持 640x440，不改 `verify-panels.py`；不使用新 `panel_id/cmd/surface`。
5. 热重载：`persist` 把 live 值写盘，下一轮 600ms 重载读回相同值，天然幂等，不会回退。

### 已知边界
- 语言 `set_lang` 仍不落盘（`settings.Config` 无字段，S7 无权改 `settings.blood`）。
- 自启初始显示沿用旧 `set_autostart = false`（无注册表回读桥）。
- 壁纸主色在无采样（`pal0 == 0`）时点击保持原值（同菜单 250 保护）。
- 旧 `hit` 包装仅覆盖默认状态 page 0；完整交互需应用契约补丁。

### 待办
- [x] 全量 `blood test` 绿（503/503）
- [x] `git commit` 仅 `src/panel_settings.blood` + `src/settings_map.blood` → `9fca6e3`
- [x] `worker_done` 回报
