# CONTRACT — Wave 3「视觉质感精修」Quick Settings（owner: Claude Code / 子工作树 `vis-quick`）

> 单写者文件：**仅 `src/panel_quick.blood`**（含文件内 `test`）。未改动 `main.blood`、`win/*`、`sys_ext`、`draw.blood` 或其它任何仓库文件。
> 交付分支：`TryWorld2026/vis-quick`（基于 main@80905e3）。
> 验证（交付时）：`blood check` → `ok: check`；`blood test -k panel_quick` → **14/14**；全量 `blood test` → **430/430**（基线 424）。

## 1. 尺寸与 main.blood 兼容性

- **`W = 400.0`，`H = 468.0`（未变）**。`main.blood` 打开 panel 2 / `panel_frame` / 窗口尺寸逻辑零改动。
- 旧签名全部保留且 `needs` 与 main 顶层 `provide` 匹配：
  - `pub const W / H`
  - `pub fn hit(x: f32, y: f32) -> i32 needs { tidebar.bridge_sysext.Native }` — 新增 `needs`：内部用 `brightness_get() >= 0` 判断亮度行是否显示（`sys_ext` 已缓存该读取）；与 `draw` 共用同一套几何。
  - `pub fn click(id: i32) -> i32 needs { tidebar.bridge_sysext.Native }`
  - `pub fn draw(px: f32, py: f32, p: tidebar.palette.Palette) needs { tidebar.bridge.Win, std.mem.Arena, tidebar.bridge_sysext.Native }`
- 纯逻辑函数（测试用，无 bridge）：`hit_for(x, y, bri_vis)`、`slider_pct(x)`、`slider_id(base, x)`、`action_for_id(id)`，以及全部 geometry getter（`header_mute_rect` / `tile_rect` / `slider_rect` / `grid_rect` / `grid_y` 等）。

## 2. 布局（panel-local DIP，全部由常量与 rect helper 生成）

| 区域 | 几何 |
|---|---|
| 标题 `快捷设置` | x 22, y 12, 220×28，16 semibold `p.text` |
| 静音药丸（ID_MUTE） | x 314, y 13, 66×26, r 13 |
| 2×2 磁贴 | x 20 / 206，宽 174，高 72，r 16；行1 y 50，行2 y 134，gap 12 |
| └ 图标圆座 | 圆心 (tile.x+31, tile.y+36)，r 15（30 DIP），矢量图标 |
| 音量胶囊 | x 20, y 218, 360×40, r 20 |
| 亮度胶囊（仅 DDC/CI 可用时绘制/命中） | x 20, y 268, 360×40, r 20 |
| 快捷宫格（4 列 × 1 行） | 每格 82.5×80, r 14, gap 10, x = 20 + k·92.5；y：有亮度 326，无亮度 302（居中于音量与页脚之间） |
| 页脚 | y 426, h 24；上方 y 416 一条 1px `line` 淡线 |

- 所有 rect 均在 `[0,W]×[0,H]` 内且互不重叠（含两种亮度布局），由单测覆盖；`draw` 内每个形状/文字中心都在面板内。
- 面板高度 468，底部留白 18 DIP。

## 3. 元素 id 表与行为

| 区域 | id | 行为 / bridge | 宿主是否需要分支 |
|---|---|---|---|
| Wi-Fi 磁贴 | `-1` | 纯信息展示（SSID · 信号%，未连接/正在连接）；无假动作、无 `›` | 否 |
| 蓝牙磁贴 | `20` (`ID_BT`) | `bt_available` → `bt_enabled` → `bt_set_enabled(toggle)` | 否（click 内处理） |
| 电源磁贴 | `30` (`ID_POWER`) | `power_plan_count/active` → `next_plan` → `power_plan_set` 循环电源计划 | 否（click 内处理） |
| 剪贴板磁贴（第 2 行右） | `900` (`ID_CLIPBOARD`) | 宿主跳剪贴板面板（panel 3） | 已有分支 |
| 静音药丸（标题右）与宫格「静音/已静音」 | `12` (`ID_MUTE`) | `audio_muted` → `audio_set_muted(toggle)`；两处同步显示状态 | 否（click 内处理） |
| 音量滑条 | `500 + pct`，pct ∈ {0,5,…,100} | `hit_for` 按点击 x 线性映射到 0..100 并四舍五入到 5%；`click`：`audio_volume() >= 0` 时 `audio_set_volume(pct)` | 否（click 内处理） |
| 亮度滑条 | `700 + pct`，pct ∈ {0,5,…,100} | 仅 `brightness_get() >= 0` 时绘制与命中；`click`：`brightness_set(pct)` | 否（click 内处理） |
| 宫格「截图」 | `902` (`ID_SCREENSHOT`) | 宿主打开截图遮罩（panel 6） | 已有分支 |
| 宫格「计时」 | `901` (`ID_TIMER`) | 宿主跳计时器面板（panel 4） | 已有分支 |
| 宫格「设置」 | `903` (`ID_SETTINGS`) | **本模块 `click(903)` 返回 0（安全 no-op）**；建议 integrator 在 `main.blood` 补一条 `qid == 903` → 打开设置面板（`panel_id = 5`, `panel_w/h = panel_settings.W/H`，参考 901 分支） | **唯一新增可选分支（0 新增也能安全运行）** |
| 未知 id / 负数 / `900+` | — | `action_for_id` 返回 `ACT_NONE`，`click` 返回 0；不触碰硬件 | 否 |

- id 区间不冲突：`12, 20, 30` < `500..600`（音量）< `700..800`（亮度）< `900..903`（宿主）。
- `click` 先经纯函数 `action_for_id(id)` 映射，测试只调纯映射，不触发任何系统改动。
- 亮度不可用（常见台式机）时：亮度行不绘制、命中返回 `-1`，快捷宫格上移到 y=302（仍与页脚/音量保持对称留白 44 DIP）。

## 4. 对 `verify-panels.py` / `verify-panel-motion.py` 的影响

**零改动**：
- `W/H` 仍为 400×468，`verify-panels.py:52`、`verify-panel-motion.py:60/508` 的期望尺寸不变。
- 剪贴板入口仍位于 panel-local **(293, 155)**（第 2 行右磁贴 206..380 × 134..206，id 900）：`verify-panels.py:261` 与 `verify-panel-motion.py` 的 `QUICK_CLIP_X/Y = 293,155` 继续命中并跳到剪贴板面板。
- 标题仍为 `快捷设置`（`capture-showcase.py` 搜索词不变）。
- 若 integrator 验收时想覆盖新控件，可额外点击：音量滑条中心 (200, 238) → 50%；静音药丸 (347, 26)；宫格截图 (61, 366 with bri / 342 without)；宫格设置 (339, 366)。

## 5. 视觉要点（Smooth 质感 + `docs/QUALITY-TOKENS.md`）

- **2×2 磁贴**：普通信息磁贴底 `card_bg(p)`（暗色 `white×6.5%` = `with_alpha(p.text,16)`；浅色 `0x75FFFFFF` 46% 白）；仅蓝牙开启态用 `raised`（`p.tile`）+ 实心 accent 圆标 + `p.on_accent` 图标；未开启为 accent 17% 圆座（`with_alpha(p.accent,44)`）+ `p.text` 矢量图标。
- **矢量图标**（无 emoji 字体）：Wi-Fi 三道弧+点、蓝牙符文（竖线+双半圆弧）、电源环缺口+竖条、剪贴板框+夹+两行、相机框+镜头、秒表（环+顶钮+针）、扬声器（箱体+声波弧，静音去弧）、太阳（圆+8 点）、设置（三轨滑杆）。
- **滑条**：空轨 `track_bg(p)`（暗 `white×12%`，浅 `black×8%`）；填充 `accent_fill(p)`（暗色 accent 85% alpha，浅色实 accent）；内左 13.5 半径图标圆座 + 标签 `音量`/`亮度` 11.5，右端 12.5 半粗百分比；填充覆盖时切 `p.on_accent`。静音时填充为 accent 50% alpha，值显示「已静音」。
- **快捷宫格**：`card_bg(p)` 柔卡 + 矢量图标 + 10.5 标签；静音开启态淡 accent 底（`with_alpha(p.accent,40)`）+ accent 图标 +「已静音」。
- **页脚**：矢量电池（外框 21×12 + 正极凸点 + 按比例内填，充电中内填 accent）+ `78%` + `剩余/充电中/已充满`；右侧 `电源计划 · <当前计划>`；顶部分隔线用 `line` 级 `with_alpha(p.text,23/20)`，不用亮 `p.faint` 描边。
- **深/浅双主题**：颜色由 `card_bg / track_bg / line_col / accent_fill` 四助手统一给出，单测锁定 token 值。

## 6. 测试（`test "panel_quick ..."`，14 条）

布局越界/重叠、磁贴 rect↔hit↔id、静音药丸 rect↔hit、`slider_pct` 取整/单调/夹取、音量分段 id 解码、无亮度硬件时亮度区命中 -1 + 宫格上移、宫格 id/标签、`action_for_id` 全范围（含 900..903 与未知 id 安全）、面板外/页脚/行间 inert、toggle/power/clamp 纯函数、Wi-Fi/蓝牙/电源/页脚文本、深/浅 token、`fit_text` 截断。全部纯函数测试，不调用任何会改系统状态的 bridge。
