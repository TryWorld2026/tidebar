# Wave 3 · Home 面板视觉精修 — Claude Code 状态

- 工作树：`C:/Users/18225/orca/workspaces/Tidebar/vis-home`，分支 `TryWorld2026/vis-home`，基线 `main@80905e3`。
- 单写者：仅 `src/panel_home.blood`（测试同文件）。共享：`CONTRACT-VIS-HOME.md`、本文件。
- 状态：**已提交（`bd84367` `feat(home): visual polish ...`），契约与本文件已更新，准备回报**。

## 交付摘要

- 文件：`src/panel_home.blood`（唯一改动，约 +707 / -202 行）
- 尺寸：`W = 600.0`，`H = 560.0`（未变）
- API：`home_draw / home_hit / home_click / state_new / clamp_tab`、`HomeState / HomeClip / HomeEvent`、`home_draw` needs、旧兼容 API **全部签名未变**；id 段语义未变；新增只读几何/数据 helper（`tab_track_rect / tab_thumb_rect / cal_week_header_rect / cal_day_num_rect / block_rect` 及命名区块矩形、行卡/图标座/勾选环矩形、`overlaps`、`clip_is_link`）。

## 视觉精修（对照 Smooth dark.jpg / light.jpg）

1. **标签**：去掉 3 个独立描边药丸 → 一条连续胶囊轨道 `with_alpha(p.text, 18)`（无描边）+ 选区内缩 3 DIP 滑块 `with_alpha(p.text, 30)`；三段等宽均分；选中 `p.text` semibold / 未选 `p.dim`；hit 200..202 = 轨道三段本身（相邻无缝）。
2. **周历**：`‹`/`›` 放入 26×26 `p.tile` 按钮座 + 15pt `p.text` 字形（亮、清晰）；标题 14pt semibold；周头 10pt `p.dim` 居中于列中心（与日期列中心精确一致）；今天 accent 圆 + `p.on_accent`；选中日 1.5px accent 环；非当月 `p.faint`；dot r=1.6；移除分隔线。
3. **列表行**：统一骨架（柔和行底 `with_alpha(p.text, 12)` 无描边 + 左侧圆角图标座 + 标题 + 副行/到期）；待办 22×22 座 + 勾选环（高优先/到期 accent）；剪贴板 26×26 accent 淡底座（`http` 双环链接矢量 / `文` 字标）+ 标题/来源时间两行；日程列表 26×26 座 + 矢量时钟图标；空态 44×44 居中图标座 + `p.text` 标题 + `p.dim` 副提示。
4. **音乐卡**：80 高 `p.tile` 无描边；68×68 封面（accent 淡底 + 径向 glow + 柔光 + 首字/♪）；标题 14 semibold、歌手 11 `p.dim`；4 高进度条 + accent 填充 + 4.5 knob，时间 9.5；上/下一首 `p.dim` `⏮`/`⏭` 无圆底；主播放键 38 DIP accent 圆 + 矢量播放三角（12 条重叠圆角竖条）/暂停双竖条；空态紧凑。
5. **计时芯片**：28 高全圆角；当前计时 `p.tile` + 矢量时钟图标（active accent/`p.text`）；`5 min`/`15 min` `with_alpha(p.text, 20)` + `p.text`；`Focus 25` accent + 矢量靶心 + `p.on_accent`；右侧 8 DIP 间隔对齐。
6. **议程 / 添加行**：议程行 24 高柔和底 + 3×18 accent 左竖条 + 时间 12 semibold + 标题 12；空态居中 `p.dim`；添加行整条 `with_alpha(p.text, 16)` 胶囊 + accent 淡圆底矢量 `＋` + 占位 11 `p.dim`。
7. **节奏**：左右 20、顶 14、底 12，八个区块统一 8 DIP 间隙；所有相邻区块 bbox 两两不相交（测试断言）。

## 关键决定 / 取舍（偏差已在契约 §4 写明）

- **8 DIP 区块间隙（非 10–12）**：`H=560` 内需容纳 5 行待办 + 2 行议程 + 音乐卡 + 周历 + 标签 + 计时 + 添加行 + 顶栏；10–12 会挤压行高。统一 8 DIP 保持节奏且全部区块不相交。
- **图标座 22×22 / 26×26（非 32×32）**：同理，32×32 需要 ≥36 DIP 行高（5 行即 180+ DIP）会溢出面板；按 Smooth 实际比例缩放并保持一致骨架。
- **周历箭头用 `‹`/`›` 字符**：draw bridge 无 line/polygon 原语，无法画精确斜线矢量；15pt `p.text` 明亮可读。
- **播放/暂停矢量**：暂停双 `rr` 竖条；播放三角由 12 条重叠圆角竖条组成（无字体/多边形依赖）。上/下一首用既有 `⏮`/`⏭`（此前版本已验证可渲染）。
- `TAB_GAP` 常量保留为 `0.0`（连续轨道语义）。

## 验证

- `blood check` → `ok: check`
- `blood test -k panel_home` → **29/29**（`listed=0 picked=29 executed=29 passed=29 failed=0`）
- 全量 `blood test` → **432/432**（`listed=0 picked=432 executed=432 passed=432 failed=0`）

## 进度

- 2026-12-29：读参考截图（Smooth dark/light）与现有 `panel_home.blood` → 重算 600×560 八区块几何 → 重写标签轨道 / 周历 / 列表行 / 音乐卡 / 计时芯片 / 议程 / 添加行绘制与图标（全部用 `rr/rrs/circle/glow/text` 原语）→ 更新布局测试并新增 8 条几何/命中/ID 测试 → `blood check` ok、`blood test -k panel_home` 29/29、全量 432/432 → 写契约与本状态文件 → commit `bd84367`（仅 `src/panel_home.blood`）。
