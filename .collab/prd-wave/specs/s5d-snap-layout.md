这是你（S5 系列 worker）的后续任务（同一工作树 `C:/Users/18225/orca/workspaces/Tidebar/s5-audio-net`）。你的 Wi-Fi 面板已合入 main。先 `git status` 确认干净，执行 `git merge main` 对齐最新 main（干净合并）。

# S5d：PRD `X-07` / blood-bar 窗口分屏放置 —— 屏幕边缘/角落/布局目标识别与“补全其余窗口”纯几何模型（`src/snap_layout.blood`）
状态文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/status/s5d-snap-layout.md`
契约文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-SNAP-LAYOUT.md`

## 严格文件边界（只新建这一个 Blood 文件；不改任何现有文件！零 extern service 纯函数）
- 新建 `src/snap_layout.blood`（namespace `tidebar.snap_layout`，测试同文件；`Integration Pass 1` 在跑 GUI，你只跑 `blood check` 与 `blood test -k snap_layout`，不跑 GUI/build/taskkill）
共享：`CONTRACT-SNAP-LAYOUT.md`、`status/s5d-snap-layout.md`（绝对路径写主工作树共享目录）。

## 先读（只读）
1. `docs/PRD.md` 的 `X-07` 行与 `A-06`（预览卡快速排布）及 blood-bar `FEATURES.md` 的「Pull a window out of its icon, and drop it on an edge, a corner or a layout at the top of the screen」「Fill what is left of the screen with the other windows」行为规格（描述见 PRD/FEATURES 行为，不抄任何 Rust/Blood 代码）。
2. 项目现有的快速排布模式参考（grep `arrange` 在 `src/layout.blood` 与 `win/win_enum.cpp` 里 cascade/side/grid/quadrant 的数学——你的新模型是**把拖出单个窗口落到屏幕边缘/角落分区、再把剩余区域补全给其他窗口**的纯规划，与整体排布互补）。

## 交付：`src/snap_layout.blood`（纯几何，零 bridge）
1. **放置区识别 `zone_at(wx: f32, wy: f32, ww: f32, wh: f32, x: f32, y: f32) -> i32`**（参数 `(wx,wy,ww,wh)` 为屏幕工作区 DIP 矩形，`x,y` 为指针 DIP 坐标；返回区域常量 `Z_NONE=0`（不在屏幕上/无区域）与：
   - `Z_LEFT_HALF=1`（左边缘带：距工作区左缘 ≤ 18 DIP 且垂直中段）、`Z_RIGHT_HALF=2`（右边缘带 ≤ 18 DIP）；
   - `Z_TOP_HALF=3`（顶边缘带 ≤ 18 DIP，非角落）、`Z_MAX=4`（拖拽到 bar 顶部中央窄带或双击最大化区，可选）；
   - 四角象限（角落容差边长 `corner = min(w,h)*0.28`）：`Z_TL=5, Z_TR=6, Z_BL=7, Z_BR=8`；
   - 上三分之一三列布局（「顶部屏幕布局条」概念：当指针在顶部布局条区域如顶部 `y - wy` 落在 `[40, 100]` DIP 且非极边缘时，按水平 1/3 位置返回 `Z_TOP_L=9, Z_TOP_M=10, Z_TOP_R=11` —— 区域条件优先级写清楚：先角落、再边缘窄带、再顶部布局带，互不重叠，写测试覆盖每区代表点与相邻区边界点不串区）。
2. **主窗口目标矩形 `rect_for_zone(zone: i32, wx, wy, ww, wh) -> Rect`**（`Rect { x, y, w, h }` `@derive(Copy)`，全部在工作区 `(wx,wy,ww,wh)` 内）：
   - `Z_LEFT_HALF` → 左半屏 `(wx, wy, ww/2, wh)`；`Z_RIGHT_HALF` → 右半屏；`Z_TL/Z_TR/Z_BL/Z_BR` → 对应四角四分之一（宽高各一半，左上加左上、右上右半宽左起中点等精确算）；`Z_TOP_HALF`/`Z_MAX` → 上半屏/全屏（选一个明确语义：设 `Z_TOP_HALF` = 上半屏 `(wx, wy, ww, wh/2)`，`Z_MAX` = 全工作区）；`Z_TOP_L/M/R` → 三等分列（宽 `ww/3`，x 分别 `wx`/`wx+ww/3`/`wx+2*ww/3`，高度 `wh`）；`Z_NONE` → 零矩形或原位（定义并测试）。
   - 测试所有 zone 矩形都在工作区内、宽高为正、`Z_LEFT_HALF` 与 `Z_RIGHT_HALF` 拼起来无缝覆盖工作区（或重叠≤1 DIP）、四象限拼接精确覆盖工作区。
3. **“补全其余窗口”规划 `fill_rects(work_x, work_y, work_w, work_h, occupied: Rect, count: i32) -> Vec<Rect>`（纯几何补全剩余空间）**：
   - 给定主窗口占掉的 `occupied` 矩形（例如左半屏或某个象限），把剩余工作区划分成适合安置其余 `count` 个窗口的矩形列表（长度 = `count`）：
     - 简单实用的切分规则（确定性好测）：计算未占用剩余区域（若 `occupied` 是左半屏 → 剩余为右半屏 `(x+ww/2, y, ww/2, wh)`；若 `occupied` 是左上象限 → 剩余拆为右上 `R1`、左下 `R2`、右下 `R3` 三个槽位区，按 `count` 分配；通用实现：先用两个最大剩余矩形 `R1`（水平切剩余）+ `R2`（垂直切）……实现一个清晰的**两阶段剩余切分器**：把剩余空间看作 1 个主矩形（当 `occupied` 为半边时）或 3 个矩形槽（当 `occupied` 为象限时，按固定优先级顺序 `右上 -> 左下 -> 右下` 取出空闲矩形，若 `count` 超出槽数则对槽循环再细分网格 `2×ceil(count/槽数)`）——选一个**具体、确定、可证明互不重叠**的算法实现，别写太复杂！推荐统一算法：先把 `occupied` 排除后剩下的 `N` 个候选矩形（用「把工作区按网格切开后过滤掉与 occupied 相交的格子」法：将工作区划分为 `gx × gy`（如 `4×4`）小格，剔除与 `occupied` 中心相交的格子，剩余格子按从上到下从左到右顺序分配给 `count` 个窗口（若 `count` 少于剩余格子数，按位置邻近优先/平均分配连续格子；若多于格子数，对格子循环再分半宽）——**用简洁的 4×4 格位分配法实现：保证每个返回矩形不重叠 `occupied`（无交集或重叠面积 0）、且互不重叠、每个面积 >0、数量 == `max(0,count)`！** 用网格行分配实现「4×4 网格剔除占用后按顺序合并同一行的连续空格子」非常优雅且互不重叠好证明！）。
   - 测试：`count=0` 返回空、`count=1` 返回一个有效非重叠矩形、`count=3..12` 时所有返回矩形两两不相交且与 `occupied` 不相交（写矩形相交辅助 `overlap_area(a,b) <= 0.01` 断言全部通过）且都在工作区内。
4. **拖拽预览 outline 反馈 `preview_outline(zone, wx,wy,ww,wh) -> Rect`**（返回区域目标框供宿主在屏幕上画高亮预览描边）与 `zone_name(zone) -> str`（中文名如 `左半屏`/`右上角` 供 overlay 提示）。
5. ≥ 20 条测试覆盖上述所有不变量（zone 优先级边界、rect 边界、fill_rects 数量与不重叠契约在 count=1,2,3,5,8,13,25 下全部成立）。

## 契约（给 integrator 的接线建议，纯说明不强制本批接）
在 `CONTRACT-SNAP-LAYOUT.md` 写：如何把拖拽预览卡拖出（现有 `pull_start`/`pull_move`/`pull_end` 流程，读 `src/main.blood` 中 `pulling` 分支代码理解现有窗口跟手拖动）扩展为「拖到屏幕边缘 18 DIP 热区时显示 `preview_outline` 玻璃框，松开 drop 时按 `rect_for_zone` 设置该窗口位置与尺寸（用现有 `group_arrange` 或 `pull_end` 后调用窗口移动接口——读 `win/win_enum.cpp` 的 `arrange`/`pull_*` 与 bridge.blood `pull_start/pull_move/pull_end` 函数签名给出最小调用序列），随后对组内其余窗口用 `fill_rects` 补全摆放」。说明触发与开关（默认仅在拖到屏幕最边缘 18 DIP 时触发边缘吸附分屏，不改变原有普通拖出跟手行为，保证 `verify-a06.py` 22/22 拖出测试不回归！写清 `verify-a06` 在屏幕中部 (e.g. 800,300) drop 不属于任何边缘 18 DIP 热区所以照旧原位落下——用代码里的 `pull` 测试坐标核实并写出兼容性说明）。commit 你的新文件，worker_done 简明回报。目标 30 分钟。
