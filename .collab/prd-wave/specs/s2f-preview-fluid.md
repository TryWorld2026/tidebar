你是 Tidebar PRD 冲刺的续作 worker（沿用你当前工作树 `C:/Users/18225/orca/workspaces/Tidebar/s2-clip-session`，先 `git status` 确认干净后 `git merge main` 对齐最新 main）。
**当前处于 CPU 静默窗口（至约 04:25）**：禁止全量 `blood test`、`blood build`；只跑 `blood check`（一次）与 `blood test -k preview_fluid`。**禁止** `tidebar.exe`、GUI verify、`taskkill`、模拟鼠标键盘！
只新建一个纯 Blood 文件；绝不 push/merge main。共享契约/status 写主工作树绝对路径 `E:/CodingXM/Tidebar/.collab/prd-wave/...`。Blood：`let` 可重赋值、无 `let mut`、`mut` 参数、无分号、`while`、顶层 `test`；含 `str` 的 struct 不加 `@derive(Copy)`。

# 任务：PRD `A-06` 剩余「预览延迟可配」与「液态桥（预览岛 ↔ 槽位连接带）几何」纯模型（`src/preview_fluid.blood`）
状态文件：`E:/CodingXM/Tidebar/.collab/prd-wave/status/s2f-preview-fluid.md`
契约文件：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-PREVIEW-FLUID.md`

## 你的文件（只新建这一个纯 Blood 文件；零 extern service；不改 `layout.blood` 或任何现有文件）
- `src/preview_fluid.blood`（namespace `tidebar.preview_fluid`，测试同文件）

## 先读（只读）
1. `src/main.blood` 里悬停预览 dwell 延迟的触发逻辑（grep `dwell` / `320` 或 `prev_ms` 在 `src/main.blood` 找悬停计时累加与阈值常量，读真实的变量名和默认阈值数值——当前默认是 320ms，写代码让默认值 == 现状阈值保证行为不变！）；
2. `src/layout.blood` 里 `prev_frame` / `prev_card` / 预览岛几何与 bar 槽位几何（`PrevFrame` 字段：`active, extra_h, win_w, ox, pill_y` 等，槽位在 bar 的 x 位置计算方式）与 `palette.blood` 的 `with_alpha` 透明色处理。

## 交付（≥ 18 条测试）
1. **预览延迟可配纯模型**：
   - 档位常量与默认常量：先读 main.blood 里当前实际默认 dwell 毫秒值（例如 `320`），设 `DELAY_DEFAULT_MS = <那个精确数值>`（测试 `delay_from_pref(0) == 默认`、`pref=1` 为「快/立即或 120ms」、`pref=2` 标准默认、`pref=3` 慢 550ms —— 自定义档位映射写清，保证「pref=0 自动/标准」映射回当前默认毫秒数，使不配置时行为与现状完全一致！）；
   - `delay_ms_for_pref(pref: i32, default_ms: i32) -> i32`：`pref` 0=标准用 `default_ms`（宿主传当前默认常量）、1=快 120ms、2=慢 600ms、非法值回 `default_ms`；`clamp_delay_ms(v: i32) -> i32`（夹到 50..1500ms）；
   - `dwell_ready(elapsed_ms: i32, delay_ms: i32, enabled: i32) -> bool`（`enabled == 0` 时永远不自动弹预览，返回 false —— 支持用户彻底关掉悬停预览；`elapsed_ms >= delay_ms` 返回 true；负 elapsed 不触发）；
   - 持久化 `pref_to_json`/`pref_from_json`（0..3 整数解析夹取，坏 JSON 回默认 0）。
2. **液态桥连接带几何（纯几何函数，输出一串圆角矩形片参数供绘制）**：
   - `@derive(Copy) pub struct BridgeSeg { x: f32, y: f32, w: f32, h: f32, r: f32 }`；
   - 概念：在应用槽位胶囊（顶边 `slot_bottom_y`、中心 `slot_cx`、宽 `slot_w`）和上方弹出的预览岛底边（底边 `prev_bottom_y`、中心 `prev_cx`、宽 `prev_w`）之间的空隙画一座柔和的「液态桥」连接带，随 `open_t`（0 收起 → 1 完全展开）生长过渡：
     - `bridge_rects(slot_cx: f32, slot_top_y: f32, slot_w: f32, prev_cx: f32, prev_bottom_y: f32, prev_w: f32, open_t: f32, n_segs: i32) -> Vec<BridgeSeg>`：对上方预览（`prev_bottom_y <= slot_top_y`）：桥连接区总高 `H = slot_top_y - prev_bottom_y`（若 `H <= 0` 返回空 Vec），从预览底部向下生长当前可见高度 `cur_h = H * clamp(open_t, 0, 1)`（0 高度时返回空 Vec；`n_segs` 夹取 1..16 段或固定 3 段叠层画宽度过渡圆角矩形——选「**3 个垂直叠放的圆角矩形**」：上段宽 `prev_w * 0.55`、中段宽 `min(slot_w, prev_w) * 0.72`、下段宽 `slot_w * 0.55`，高度均分 `cur_h/3`（最小高 0 时返回空），每段中心 x 在 `prev_cx` 与 `slot_cx` 之间线性插值对应比例（上段靠 `prev_cx`、中段居中插值 `(prev_cx+slot_cx)/2`、下段靠 `slot_cx`），`r = 段宽 * 0.25`，`open_t <= 0` 或空隙 < 2 DIP 返回空 Vec！）——简单 3 段叠层产生柔和桥接视觉效果，确定性好测！同时支持预览在下方（顶部停靠 `prev_bottom_y > slot_top_y` 时桥从 bar 底边向下长向预览顶边，函数处理正反向或写一个统一参数 `bridge_dir_y`：用 `y_start = slot_top_y` 与 `y_end = prev_bottom_y` 两点连线方向自动处理正反向：`cur_h = abs(y_end - y_start) * open_t`，第 k 段在 `y_start + (y_end-y_start)*open_t*(k/3)` 方向均匀分布，**统一实现同时支持底部停靠向上预览与顶部停靠向下预览**！测试顶部停靠负向 case 所有矩形也在两锚点之间）。
   - ≥ 12 条桥几何测试：open_t=0 返回空、open_t=1 总覆盖区间 `[min(y), max(y)]` 连续不脱节（相邻段端点相接误差 <0.01 DIP）、每段 w>0 且 r 合理、中心 x 随插值单调过渡、下方/上方两方向均在工作矩形间不越界（y 超出两锚点范围的比例 <0.01 或在允许的圆角溢出容差内）、n 固定 3 段数量正确。

## 契约（给 integrator 可选低破坏接线片段）
1. 预览延迟可配：在 `main.blood` 持有 `prev_delay_pref: i32 = 0`（默认 0 走原默认 dwell 毫秒数，行为 100% 不变），把原 hover 预览阈值 `320`（或真实常量）替换为 `tidebar.preview_fluid.delay_ms_for_pref(prev_delay_pref, 原常量)`，把原 `enabled` 条件加上 `&& prev_delay_pref != 9`（不用魔法 9 关闭：提供单独 `preview_enabled: i32 = 1` 变量用 `dwell_ready(elapsed, delay_ms, preview_enabled)` 替换原判断 —— 读原 hover 代码给出精确替换 2 行的片段，`pref=0` 时 `delay == 原常量` 像素行为不变！）；
2. 液态桥绘制（默认 `liquid_bridge: i32 = 0` **默认关闭**，不开启时完全不影响现有绘制与任何像素断言！）：给出开启时在 `main.blood` 画预览卡的位置（`if f.active` 附近）调 `bridge_rects(...)` 用 `tidebar.draw.rr` 以低 alpha 玻璃色画在预览岛与槽位之间的片段代码（仅在 `liquid_bridge == 1` 分支内执行），开关可挂在菜单 cmd（遵循 `MENU-IDS.md` 从 **503** 起读最新登记表选空号登记，或直接挂在设置面板开关说明里 —— 选不破坏菜单测试的方式写契约）。在仓库外临时副本跑 `blood check` 验证片段。commit 仅你的新文件，worker_done 简明回报。目标 25 分钟。
