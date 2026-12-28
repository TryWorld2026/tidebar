# vis-start — Start real icons + Start menu polish (Wave 3)

- 工作树：`C:/Users/18225/orca/workspaces/Tidebar/vis-start`，分支 `TryWorld2026/vis-start`，基线 `main@80905e3`。
- 任务：`specs/vis-start.md`（Claude Code）。目标：开始菜单真实 exe/lnk 图标 + Smooth 级干净玻璃视觉（无紫方块/无亮紫描边）。

## 状态：实现完成，验证中/已通过（见下）

### 改动文件（仓库，4 个）
- `win/launcher.cpp`：图标提取 + 懒缓存 + 新导出 `tb_launch_gen()` / `tb_l_hicon(index)`（`SHGetImageList(SHIL_EXTRALARGE)` 48px → `SHGetFileInfoW(SHGFI_ICON|LARGEICON)` → `ExtractIconExW`；`scan` 清旧 HICON；`tried` 防重复失败调用）。
- `win/content.cpp`：`tbcontent::draw_launch_icon` + `tb_l_icon(index, cx, cy, size) -> int32`（1 已画/0 未画）；`g_launchIconBitmap[1024]` 缓存，按 `(gen, dc)` 失效；未改任何现有 `tbcontent::*` / `tb_draw_win_icon` / `tb_sw_icon`。
- `src/launcher_bridge.blood`：`Native.icon(...) -> i32 = "tb_l_icon"` + `pub fn app_icon(...)` 包装。
- `src/panel_start.blood`：视觉重写（W/H 保持 640×460；LIST_Y 70→88 以容纳 section 标题；ROW_H 40；键帽页脚；真实图标；QUALITY-TOKENS 的 card/track/line/raised token）；旧 API 全部保留；16 条 `panel_start ...` 单测。

### 关键决定 / 发现
1. **`draw_frame` 必须加 1 行 `needs`（发现的任务假设偏差）**：任务原本假设只要 `main.blood` 顶层 `provide { bridge_launcher.Native }`，`panel_start.draw` 加 `needs` 就能过 `blood check`。实测 Blood 能力检查要求**调用链上每个函数**都声明：`panel_start.draw` 只被 `main.blood draw_frame`（`main.blood:856`）调用，`draw_frame` 的 `needs` 是 `{ bridge.Win, Arena }` → 报 `rejected service_wiring ... (tidebar.main.draw_frame) at src/main.blood:856`。局部 `provide { extern service }` 也不被允许（已实测）。
   - 处理：按任务「如确需改动写明具体行与代码」在契约 §6 写明 1 行改动：`main.blood:558` `needs { tidebar.bridge.Win, std.mem.Arena, tidebar.bridge_launcher.Native }`。
   - 该 1 行**仅在本地工作树临时应用**用于 `blood check`/`blood test`/`blood build` 验证；按文件边界**不提交** `src/main.blood`（commit 只含 4 个文件），由 integrator 合并时补上。
2. `tb_l_icon` 返回 `int32`（1/0）而非 void：让 Blood 能区分「已画真实图标」与「无图标」并画字母 fallback；对忽略返回值的调用方 C ABI 安全（契约已于 `launcher_bridge.blood` 注释）。
3. 图标尺寸取 48px（`SHIL_EXTRALARGE`）而非 32px：26 DIP 行在本机 150% DPI 为 39 物理 px，32px 源会被放软；48px 源缩放更锐利。失败自动回退 32px → `ExtractIconExW`。
4. 未新增库/DLL：`commctrl.h`/`commoncontrols.h` 仅编译期声明，`SHGetImageList`/`SHGetFileInfoW`/`ExtractIconExW` 均在已链接 `shell32`；`IImageList` uuid 用 `__uuidof`，无需 uuid.lib。
5. `panel_start.draw` 保留 `W/H=640×460`（零 `verify-panels` 尺寸改动风险）；`row_at` 与 `draw` 共用 `LIST_Y/ROW_H` 且都先 `clamp_scroll`，main.blood 点击/键盘逻辑零改动。
6. 颜色遵循协调者补充 `docs/QUALITY-TOKENS.md`：暗色卡/轨道用 `with_alpha(p.text, 16/30)`、浅色卡 46% 白/轨道 8% 黑、hairline `with_alpha(p.text, 22)`（不用 `p.faint`），选中行用 raised / 浅 accent 10% 淡底 + 1px 淡线（无亮紫描边）。
7. 搜索框不画不可点的清除 `×`（当前鼠标模型仅行点击，假按钮会造成错误暗示）。

### 验证（已完成）
- `blood test -k panel_start` → **16/16** 通过。
- 全量 `blood test` → **434/434** 通过（基线 424；旧 6 条 panel_start 测试替换为 16 条）。
- `blood check` → `ok: check`（含本地临时 `draw_frame` needs 行；见上「关键决定 1」）。
- `blood build -o dist/tidebar.exe` → **成功**（`ok: built tidebar.main.main -> dist/tidebar.exe`；仅编译链接，未运行 exe、未 taskkill、未跑任何 GUI/verify）。
- `blood lint --dead --entry tidebar.main.main`：新 pub `pinned_suggestions` / `row_cy` / `app_icon` 为 `unwired_export` 警告（仓库既有同类 845 项，非门禁；`pinned_suggestions`/`app_icon` 为任务要求的后续/包装辅助）。
- commit：`f220749`（`win/launcher.cpp`, `win/content.cpp`, `src/launcher_bridge.blood`, `src/panel_start.blood`）；`src/main.blood` 仅本地 1 行未提交（按边界）。

### 交付物
- 契约：`E:/CodingXM/Tidebar/.collab/wave2/CONTRACT-VIS-START.md`（含 C++ 导出签名/缓存生命周期/bridge 新增/W-H 与几何/视觉说明/§6 integrator 1 行接线/§7 验证/§8 限制）。
- commit：子工作树分支 `TryWorld2026/vis-start`，仅 `win/launcher.cpp`、`win/content.cpp`、`src/launcher_bridge.blood`、`src/panel_start.blood`。

### 未做 / 限制
- 禁止运行 GUI：真实图标与视觉最终观感需 integrator 实机截图验收。
- 未实现 Pinned 网格（按任务优先级）；提供 `pinned_suggestions(apps, n)` 纯辅助。
