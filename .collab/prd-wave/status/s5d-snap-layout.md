# S5d — Snap Layout 纯几何模型（`src/snap_layout.blood`，PRD X-07 / A-06）

状态：**DONE**（2026-12-29），基线 `main` @ `7b556a4`，提交见文末（仅新建 `src/snap_layout.blood`）。

## 交付
- 新建 `src/snap_layout.blood`（`namespace tidebar.snap_layout`，**零 extern service / 零全局状态**，22 条测试）：
  - **zone 常量**：`Z_NONE=0, Z_LEFT_HALF=1, Z_RIGHT_HALF=2, Z_TOP_HALF=3, Z_MAX=4, Z_TL=5, Z_TR=6, Z_BL=7, Z_BR=8, Z_TOP_L=9, Z_TOP_M=10, Z_TOP_R=11`；`EDGE=18.0, CORNER_FRAC=0.28, TOPBAR_MIN=40.0, TOPBAR_MAX=100.0`。
  - **`zone_at(wx,wy,ww,wh,x,y)`**：优先级 角落方形（边长 `min(ww,wh)*0.28`）→ 左右/顶边缘带（左/右 18 DIP；顶 18 DIP 内中央 20% 宽为 `Z_MAX`，其余 `Z_TOP_HALF`）→ 顶部布局带 `dy∈[40,100)` 按全宽三等分 `Z_TOP_L/M/R` → `Z_NONE`；工作区外/退化工作区返回 `Z_NONE`；左/上边界严格 `<`、右/下 `<=` 保证不串区。
  - **`rect_for_zone(zone, wx,wy,ww,wh) -> Rect`**（`@derive(Copy) Rect`）：左/右半屏、四象限、上半屏、全屏（`Z_MAX`）、三等分列（右列吸收余数）；左半+右半、四象限、三列均无缝拼接覆盖工作区（重叠 0）；`Z_NONE`/未知/退化 → 零矩形。
  - **`preview_outline(...)`**（= `rect_for_zone`）、**`zone_name(zone)`**（`左半屏`/`右上角`/`上中 1/3`/`最大化`/`无`…）。
  - **`fill_rects(wx,wy,ww,wh, occupied: Rect, count) -> Vec<Rect>`**：4×4 网格剔除与 `occupied` 相交格 → 每行连续空格合并为行段 slot → `count <= m` 时均匀分组成 `count` 组并垂直合并同列连续 slot；`count > m` 时 slot j 分 `q_j` 等宽列（`Σ q_j == count`，相邻列左右边用同一表达式故 f32 舍入零重叠）。恒满足：`len == max(0,count)`（除非 occupied 覆盖整个工作区→空）、全部在工作区内、与 occupied 及彼此 `overlap_area <= 0.01`、正尺寸、确定性。
  - 辅助：`overlap_area`、`rect_inside_work`、`rects_disjoint`、`zero_rect`、`corner_size`、`minf/maxf/absf`。
- 契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-SNAP-LAYOUT.md`：API 与 zone 优先级表、`fill_rects` 算法证明要点、最小接线序列（读现有 `pulling`/`pull_start/pull_move/pull_end` 流程：建议新增 `tb_cursor_dip_y`、`tb_work_rect4`、`tb_group_place` 小导出，给出移动时 `zone_at` 判定、松手时 `rect_for_zone` 放主窗 + `fill_rects` 放其余窗口的 Blood 片段、Esc 保持 `pull_end(1)`）、预览高亮两种方案、触发/开关（仅 `pulling` 松手且 zone != NONE 时触发）、`verify-a06.py` 22/22 兼容性估算（拖出松手点约屏幕中部偏上，距各边缘/角落/顶部带 ≫ 18 DIP → `Z_NONE` 照旧原位落下）。

## 验证（最后一次编辑后实跑）
- `blood check` → `ok: check`。
- `blood test -k snap_layout` → **22/22 passed**。
- 未启动 `tidebar.exe`、未运行 GUI verify / build / `taskkill`（`Integration Pass 1` 在跑 GUI）；未运行全量 `blood test`（按纪律仅跑本模块）。
- 本批零共享文件改动，现有行为零变化（模块尚未接线，纯新增）。

## Commit
- 分支 `TryWorld2026/s5-audio-net`：follow-up commit（仅 `src/snap_layout.blood`）；未 push、未 merge main。

- Commit: `023e17461b`（仅 `src/snap_layout.blood`；未 push、未 merge main）。
