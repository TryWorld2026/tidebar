# CONTRACT — Wave 3 · Home 面板视觉精修（owner: claude / Claude Code）

> 子工作树：`vis-home`（`C:/Users/18225/orca/workspaces/Tidebar/vis-home`，分支 `TryWorld2026/vis-home`，基线 `main@80905e3`）。
> 仓库内**唯一改动**：`src/panel_home.blood`（测试同文件）。共享文件：本文件、`status/vis-home.md`。
> 参考：`E:/tmp/smooth-repo/docs/images/dark.jpg` / `light.jpg` 中上 Home。

## 1. 结论（给 Integrator）

- **API 签名零变化**：`home_draw / home_hit / home_click / state_new / clamp_tab`、`HomeState / HomeClip / HomeEvent` 字段、`home_draw` 的 `needs { tidebar.bridge.Win, std.mem.Arena, tidebar.bridge_media.Native }`、旧兼容 API（`W/H`、`hit(x,y)`、`click(id, mut board, today)`、`draw(px,py,p,board,today,media_title,timer_label,screentime_min)`、`fit_text / with_alpha / due_label / due_urgent / todo_id_for_row / todo_row_of_id / timer_active / day_header / day_sub / clips_from_history / music_cmd_for_id` 等）全部保持原签名与原语义。
- **W/H 保持 `600.0 × 560.0`**：不需要改 `verify-panels.py` / `verify-panel-motion.py` 的尺寸表。
- **Integrator 零改动**：不需要任何接线变更；`home_hit` 返回的 id 段（`100..104` / `200..202` / `300..302` / `400..403` / `450` / `500..501` / `510..516` / `600..603` / `700..703` / `710`）含义与 `home_click` 返回语义完全不变。仅内部几何/绘制重排，hit 区域与绘制几何同步（由测试锁定）。
- 若 verify 脚本按坐标点击 Home 控件，请用 §2 的几何 helper 计算（本轮新增的 `pub fn`，不破坏任何既有签名）。

## 2. 新几何一览（600×560；八个区块统一 8 DIP 垂直节奏，顶部 14、底部 12）

| # | 区块 | y 范围 | x 范围 | 高度 |
|---|---|---|---|---|
| 0 | 顶栏（问候/日期 + 时钟 + 齿轮） | 14..52 | 20..580 | 38 |
| 1 | 音乐卡 | 60..140 | 20..580 | 80 |
| 2 | 计时芯片行 | 148..176 | 20..580 | 28 |
| 3 | 标签轨道（连续胶囊） | 184..214 | 20..580 | 30 |
| 4 | 列表区（待办 5 / 剪贴板 4 / 日程 4） | 222..370 | 20..580 | 148 |
| 5 | 周历区 | 378..450 | 20..580 | 72 |
| 6 | 今日议程（2 行） | 458..510 | 20..580 | 52 |
| 7 | 添加行 | 518..548 | 20..580 | 30 |

- 相邻区块间隙全部为 8 DIP；最底元素 `ADD_Y + ADD_H = 548 = H - 12`；顶部 `GREET_Y = 14`。
- 新增只读几何/数据 helper（verify 脚本与测试可直接用）：
  - `tab_track_rect()`, `tab_thumb_rect(i)`, `cal_week_header_rect(i)`, `cal_day_num_rect(i)`
  - `header_block_rect()`, `timer_row_rect()`, `list_block_rect()`, `calendar_block_rect()`, `agenda_block_rect()`, `block_rect(i)`, `overlaps(a, b)`
  - `todo_row_card_rect(r)`, `clip_row_card_rect(r)`, `event_row_card_rect(r)`, `row_seat_rect(card, size)`, `todo_seat_rect(r)`, `clip_seat_rect(r)`, `event_seat_rect(r)`, `todo_check_rect(r)`
  - `clip_is_link(text) -> bool`（文本含 `http`，大小写不敏感）
- 关键 hit 坐标：
  - 标签：三段等宽 `[20 + i*186.66666, 20 + (i+1)*186.66666)`，y 184..214；中心 `(113.33, 199) / (300, 199) / (486.67, 199)`。
  - 音乐播控：圆心 `(452, 100)`（上一首 r14）、`(502, 100)`（播放/暂停 r19）、`(552, 100)`（下一首 r14）。
  - 计时芯片：当前计时 `(170, 162)`、`5 min` `(361, 162)`、`15 min` `(435, 162)`、`Focus 25` `(528, 162)`。
  - 周历箭头：`<` 座 520..546、`>` 座 554..580，y 378..404；7 日列中心 `60, 140, 220, 300, 380, 460, 540`，日格 hit y 404..450。
  - 齿轮中心 `(567, 33)` r13；添加行 20..580 × 518..548（id 710）。
  - 待办 5 行 slot：y = `222 + i*30`，高 28（i=0..4）；剪贴板/日程 tab 4 行：y = `222 + i*38`，高 34。

## 3. 主要视觉改动（对照 Smooth dark/light）

1. **分段标签 → 连续轨道**：整条胶囊 `(20, 184, 560, 30, r=15)` 填充 `with_alpha(p.text, 18)`，无描边；选中滑块内缩 3 DIP（`x+3, y+3, seg_w-6, 24, r=12`）填充 `with_alpha(p.text, 30)`；选中文字 `p.text` semibold、未选 `p.dim` regular；三段等宽、hit 区 = 三段本身（无缝隙）。
2. **周历**：`‹`/`›` 各放进 26×26 `p.tile` 圆角按钮座，字形 `p.text` 15pt（比原来更大更亮）；月份标题 14pt semibold；周头 `一..日` 10pt `p.dim`，**居中于各列中心**，与日期圆/数字列中心精确一致（误差 <0.01）；今天 accent 圆 + `p.on_accent` 数字；选中日 1.5px accent 环（今天且选中时改为 accent 圆上 `p.on_accent` 150 内环）；非当月 `p.faint`；今天有日程时下方 accent 小点（r=1.6）；移除旧横分隔线。
3. **列表行统一骨架**：柔和行底 `with_alpha(p.text, 12)`（无描边）+ 左侧圆角图标座：
   - 待办：28 高 slot / 26 高卡（r=9），22×22 `p.tile` 座 + 13×13 勾选环（1.6px；高优先或到期为 `p.accent`，否则 `p.dim`；done 分支填 accent + ✓）；标题 12.5 `p.text`、到期 10 `p.dim`（urgent 时 `p.accent`）；行点击仍返回 `100+r`。
   - 剪贴板：34 高 slot / 30 高卡（r=10），26×26 accent 淡底座（`with_alpha(p.accent, 36)`）；文本含 `http` 画双环链接图标，否则 `文` 小字标；标题 12.5 + 来源/时间 10。
   - 日程列表：34 高 slot / 30 高卡，26×26 accent 淡底座 + 矢量时钟图标；时间 12 semibold + 标题 12.5。
   - 空态：44×44 居中柔和图标座（`p.tile` + 淡 accent 符号）+ 标题 13 `p.text` + 副提示 11 `p.dim`，在 148 高列表区内垂直居中。
4. **音乐卡**：卡片 80 高 `p.tile` 无描边；封面 68×68（r=14）accent 淡底 + 左上径向 glow + 右下柔光叠层 + 27pt 首字/♪；标题 14 semibold、歌手 11 `p.dim`；进度条 4 高 r=2（`with_alpha(p.text, 24)` 轨 + accent 填充 + 4.5 knob + 内点），时间 9.5；上一首/下一首去掉圆底，改用 `p.dim` 的 `⏮`/`⏭`（14pt）；主播放键 accent 实心圆直径 38（r=19）+ 光晕，播放三角/暂停双竖条均由 `rr` 矢量绘制（无字体依赖）；空态紧凑居中（标题 14 `p.dim` + 副提示 11 `p.faint`）。
5. **计时芯片行**：高度 28、全圆角；当前计时芯片 `p.tile` 底 + 矢量时钟图标（active 时图标 accent、文字 `p.text` semibold 11.5，否则 `p.dim`）；`5 min`/`15 min` 淡胶囊 `with_alpha(p.text, 20)` + `p.text`；`Focus 25` accent 填充 + 左侧矢量靶心 + `p.on_accent` 文字；四颗芯片右侧 8 DIP 间距对齐。
6. **今日议程 / 添加行**：议程行 24 高、`with_alpha(p.text, 12)` 底（r=9）+ 3×18 accent 左竖条 + 时间 12 semibold `p.text` + 标题 12 `p.text`；空态居中一行 `p.dim`；添加行整条圆角输入框底 `with_alpha(p.text, 16)`（r=15）+ accent 淡圆底矢量 `＋` + 占位 11 `p.dim`。
7. **内边距与节奏**：左右 20；头部顶 14；区块间统一 8 DIP；底部 12；字号层级 30 / 15.5 / 14 / 12.5 / 11.5 / 11 / 10 / 9.5。

## 4. 取舍与偏差（与需求清单的显式差异）

- **区块间距 8 DIP 而非 10–12**：560 DIP 高度内同时容纳「5 行待办（100..104）+ 2 行议程 + 音乐卡 80 + 周历 72 + 标签 30 + 计时 28 + 添加 30 + 顶栏 38」时，10–12 间距会把列表行高挤到 24 DIP 以下。最终采用**统一 8 DIP**（八个区块 7 个间隙全部相等），上下边距 14/12，节奏一致且不挤。所有相邻区块 bbox 两两不相交（测试锁定）。
- **行内图标座 22×22（待办）/ 26×26（剪贴板、日程）而非 32×32**：32×32 座需要 ≥36 DIP 行高（5 行 = 180+ DIP），会溢出面板；已按 Smooth 实际比例（图标座约占行高 75–85%）缩放，并保留统一骨架。
- **周历箭头用 `‹`/`›` 字符（15pt `p.text`）而非手绘矢量**：`tidebar.draw` bridge 只提供 `rr / rrs / circle / glow / arc / text`，没有 line/polygon，斜线矢量无法精确绘制；字符在 Segoe UI 下清晰且居中。
- **播放/暂停图标为矢量**：暂停 = 两条 `rr` 竖条；播放 = 12 条重叠圆角竖条拼成的右向三角（bridge 无多边形原语）。上一首/下一首保留既有 `⏮`/`⏭` 字符（已在此前版本渲染验证），颜色改为 `p.dim` 并去掉圆底。
- **保留 `TAB_GAP = 0.0` 常量**（旧代码/测试引用），语义为连续轨道的段间缝隙。
- 列表行未画 × 按钮（无对应删除 id，符合「未接入动作就别画假按钮」）。

## 5. 验证结果

- `blood check` → `ok: check`
- `blood test -k panel_home` → **29/29** 通过（原 21 条 + 新增 8 条：标签轨道三段与绘制分段一致/周头与日列中心精确对齐/八区块互不重叠且内缩/音乐播控圆心与 hit/待办行骨架与 id 不变/剪贴板与日程行骨架/链接识别与议程几何/顶栏·计时·周历箭头·添加行对齐）
- 全量 `blood test` → **432/432** 通过（`listed=0 picked=432 executed=432 passed=432 failed=0`）
