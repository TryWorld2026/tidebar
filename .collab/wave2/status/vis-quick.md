# vis-quick — Quick Settings 质感精修（Claude Code）

## 状态

- 2026-12-29：**完成**（`blood check` ok，`blood test -k panel_quick` 14/14，全量 `blood test` 430/430）。
- 分支：`TryWorld2026/vis-quick`，基于 main@80905e3；仅修改 `src/panel_quick.blood`。

## 做了什么

- 重写 `src/panel_quick.blood`（400×468 不变）为 Smooth 风 Quick Settings：
  - 2×2 磁贴：Wi-Fi（信息）、蓝牙（ID_BT 真实切换）、电源（ID_POWER 循环电源计划）、剪贴板（900）。
  - 全宽胶囊滑条：音量（`500+pct` 点击直接设定，5% 步进）、亮度（`700+pct`，仅 DDC/CI 可用时绘制/命中；无硬件时宫格上移居中）；静音药丸放在标题右侧（`ID_MUTE`），静音态实 accent 底显示「已静音」。
  - 4 列快捷宫格：截图(902)、计时(901)、静音(12)、设置(903，默认 no-op，契约建议 integrator 接设置面板)。
  - 页脚：矢量电池 + 百分比 + 状态（充电中/剩余/已充满/交流供电）+ 右侧当前电源计划；顶部 1px line 分隔线。
  - 全部矢量图标（`draw.arc/rr/rrs/circle`），无 emoji；接入 `docs/QUALITY-TOKENS.md` 的 card/track/line/accent tokens（深/浅双主题）。
- 几何统一由 rect helper 生成，`hit_for` 与 `draw` 共用；`hit()` 通过缓存的 `brightness_get` 判断亮度行显示，与 `draw` 一致。
- 拆出纯函数 `action_for_id(id)` 与 `hit_for(x,y,bri_vis)`，测试不触碰任何真实硬件写入。

## 决定 / 取舍

- **保持 W/H=400×468 与剪贴板磁贴位于 (293,155)**：`verify-panels.py`、`verify-panel-motion.py` 与 `capture-showcase.py` **零改动**。
- 设置(903) 是本模块唯一新增 host id；未接线时 `click(903)` 返回 0 安全，无假动作。其余 id 全部是已有宿主 900/901/902 或真实 bridge 动作。
- 静音在标题药丸与宫格两处出现（同一 `ID_MUTE`，状态同步）；这是规格同时要求「滑条旁/标题右药丸」与「4–8 个真实小格」后的最优填充，不引入假按钮。
- 未把「输出设备循环」等未要求动作塞进宫格；宁少勿假。
- 亮度不可用时的布局：宫格 y=302（音量底 258 与页脚 426 间对称 44 DIP），可用时 y=326（距亮度条 18、距页脚 20）。
- 数值文字：仅在填充完全覆盖右端数值（≥95%）时改用 `p.on_accent`，避免半覆盖的对比度问题。

## 验证

- `blood check` → `ok: check`
- `blood test -k panel_quick` → `14 executed, 14 passed`
- `blood test` → `430 executed, 430 passed`（基线 424）
- 未运行 GUI / `dist/tidebar.exe` / taskkill（遵守 integrator 独占约束）。
- 另用临时 PIL mock（scratch 目录，未入库）按同一几何渲染深/浅、亮度有/无、静音 4 种状态核对布局与图标形状，无重叠/越界。

## 交接

- 契约：`E:/CodingXM/Tidebar/.collab/wave2/CONTRACT-VIS-QUICK.md`
- integrator 可选接线：`main.blood` quick 分支加 `else if qid == 903 { panel_id = 5; panel_w = panel_settings.W; panel_h = panel_settings.H; ...; repaint = true }`（零接线也可安全运行）。
- 无其它待办。
