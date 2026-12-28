# S6 状态 — Stash 暂存架（C-09）+ 截图涂鸦标注（E-04 标注 / X-05 数据准备）

更新时间：2026-12-29 03:07（Worker：S6 / Claude Code，dispatch ctx_a3aa5004f11b）

## 状态：完成（已 commit，等待 integrator 合入；未 push）

commit：`dcd524d` on `TryWorld2026/s6-stash-shot`（基线 `7886c88`，仅含 3 个新文件，未动任何共享文件）

### 交付文件
- `src/stash.blood`（`tidebar.stash`）— `StashItem`/`Stash`（上限 60）、`stash_add` 去重刷新并移到最新、pin/remove/clear_unpinned、`stash_order`（pin 新→旧，其余新→旧）、`stash_kind_of_path`（含 Windows 中文/空格路径、图片后缀、文件夹、文本）、`stash_name_for`、`drag_payload`/`drag_is_file`、`to_json`/`from_json`/`stash_sanitize`。**7/7 测试通过**。
- `src/panel_stash.blood`（`tidebar.panel_stash`）— 480×460 面板：标题「Stash 暂存架」+ 计数胶囊、`添加剪贴板文本`(id 20)、`清空未固定`(id 21)、关闭 ×(210)、7 行可滚列表（类型图标座几何/`Aa`、名称截断、路径/摘要、pin、×、固定行 accent 细环、hover 抬升）、右侧滚动条、底部 keycap（`点击 复制 · 点图标 打开 · × 移除`）+ 计数、空态柔和搁架图标 + 诚实提示（`drop_ready=false` 时显示剪贴板添加提示）。`hit`/`click`/`slot_item` 共用几何；`click` 返回 `SA_*` 动作码（pin/删除/清空就地改 model）。**7/7 测试通过**。
- `src/shot_annotate.blood`（`tidebar.shot_annotate`）— 直线/矩形/自由笔/箭头扁平 `Op` 模型（capture-local 非负物理像素）、`begin_stroke/add_point/end_stroke/undo/redo/clear`、`count/op_count`、`segments()`（矩形拆 4 边、箭头 3 段、自由笔每段 dot）、`line_points()`（≤40 点）、`to_capture`/`to_panel_local`、`pack_segs()`（28B/段，供 C++ 烧录）、HUD 几何 `hud_hit`、工具调色板（6 色 + 3 线宽）、上限 `MAX_SEGS_PER_SHAPE=240 / MAX_OPS=800 / MAX_PTS=40`。**11/11 测试通过**。

### 验证结果
- `blood check` → `ok: check`
- `blood test -k stash` → 7/7
- `blood test -k panel_stash` → 7/7
- `blood test -k shot_annotate` → 11/11
- 全量 `blood test`（03:06 静默窗口后）→ **507/507**（482 基线 + 25 新增）passed, failed=0, refused=0

### 契约（主工作树绝对路径）
`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-S6-STASH-SHOT.md`，含：
1. `win/comp_host.cpp` 菜单加 `312 L"Stash 暂存架"`（在 `291 通知中心` 之后）；
2. `main.blood` 可粘贴补丁：`stash_dir/path/load/save`（`%APPDATA%\Tidebar\stash.json` + `Win.write_atomic`）、状态变量、`cmd == 312`、`panel_id == 14` 事件分支（复制→`bridge_clip.Native.write_text`；打开路径→`bridge_launcher.Native.open_target`；添加剪贴板文本→`read_text` + `stash_add` + 存盘；pin/删除/清空→存盘；关闭）、`pan_vis == 14` 绘制分派（`drop_ready=false`）；
3. `verify-panels.py` / `verify-startmenu.py` 完整 12 项列表（`ITEMS`/`PANEL_ITEMS` 追加 `"Stash 暂存架"`，`PANELS` 追加 `("Stash 暂存架","stash",480.0,460.0)`，断言文案 eleven→twelve，`BRIGHT_MIN["stash"]=500` 建议阈值 + 可选种 3 条 stash.json）；
4. 截图涂鸦 `panel_id == 6` 补丁：状态变量、两处进入重置、整块替换事件分支（HUD toggle/撤销/重做/清空、标注模式左键拖动画笔、数字键 1-4 切直线/矩形/箭头/自由笔、Ctrl+Z/Ctrl+Y、Esc 沿用现有全局关闭）、`draw_chrome` 后追加描边绘制（`segments`+`line_points`+`draw.circle`）与 HUD 胶囊；
5. **诚实边界**：`tb_shot_save_png` 只编码抓屏 DIB，Blood 叠加层不进 PNG；契约 2.6 给出 `win/screenshot.cpp` 的 `tb_shot_save_png_ann`（28B 记录胶囊距离场软件光栅化）+ `screenshot_bridge.blood` + main Enter 替换的完整补丁，**本次未应用**（worker 不可改 `win/`），明确标为「预览+撤销/重做已就绪，烧录进 PNG 待 C++ 桥」；
6. 拖入（`WM_DROPFILES`/OLE drop）与 OLE 拖出（`IDropSource`）未实现，接入点/所需数据已写清；`drag_payload`/`drag_is_file` 就绪。

### 走查注意
- 全量测试数变为 507，`README.md` / `README.zh-CN.md` 的 `482/482` 与 `docs/SMOOTH-PARITY.md` 验证行需 lead 刷新。
- `verify-panels.py` 的 `"stash"` 亮度阈值未实机验证（本 worker 遵守 GUI 隔离，未启动 `tidebar.exe`、未 taskkill、未 GUI verify），需 integrator 实测微调。
- Stash 持久化默认全量落盘（PRD 写「默认仅会话保留、可配置」）：如要严格默认仅会话，把 `stash_load()` 换成 `stash_new()` 并只在显式设置下调用 `stash_load/save`，模型与面板 API 不用改。
