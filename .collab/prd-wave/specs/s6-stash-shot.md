你是 PRD 全量冲刺（目标今天中午前交付成熟、美观、惊艳的 PRD 级 Tidebar）的并行子工作树 worker。
仓库：Tidebar（Windows 11 液态玻璃 Dock，Blood 0.0.25 写逻辑 `src/*.blood` + C++20 WinRT/D2D 薄原生层 `win/*.cpp`，MIT）。
基线：`main` @ `7886c88`。进入工作树先 `git log -1 --oneline`；若不是 `7886c88` 且你还没改文件，先 `git reset --hard 7886c88`。
当前 main 已实机验证：`blood check` ok、`blood test` 482/482、`m0_gate` 19/19、11 个面板全部接线可用（Home 600x560、Start 640x460 真实图标、Quick 400x468 胶囊滑条、Clipboard 720x500 双栏、Tray 288x344、Notify 460x500，panel_id 已用到 11，surface 已用到 12）。

# 铁律（违反会毁掉并行协作，必须遵守）
1. **严格单写者**：只改/新建「你的文件清单」里的文件。绝不动 `src/main.blood`、`win/comp_host.cpp`、`win/native.h`、`package.blood`、`src/bridge.blood` 等共享文件（除非清单明确包含）。需要宿主配合，写进你的契约文件，给出**精确可直接粘贴的 Blood 补丁片段**。
2. **绝不 push、绝不 merge main**。在自己子工作树分支 commit 你的文件，回报 commit hash。
3. **GUI 隔离**：除 Hub worker 外，**禁止运行 `tidebar.exe`、禁止任何 GUI verify、禁止 `taskkill`、禁止模拟鼠标/键盘、禁止修改用户系统状态**（不要真连/断 Wi-Fi、不要改系统音量或电源计划、不要清除真实通知、不要隐藏任务栏、绝不触发锁屏/睡眠/关机/重启！）。验证只用 `blood check`、`blood test -k <你的模块>`（临近交付可跑一次全量 `blood test`），C++ 独立模块可编译**只读探针**运行验证。
4. **Blood 语法/FFI**：`let` 可重赋值，无 `let mut`，`mut` 参数就地改，无分号，`while` 循环，顶层 `test "name" { assert ... }`；`str` 拼接用 `out.push` 或 `"${x}"`；带 `str` 字段的 struct **不能** `@derive(Copy)`。字符串跨 FFI 用 `(ptr_addr: u64, byte_len: u64)`（`std.ffi.CStr.from_str(s) catch { std.Malformed {} => c"" }`）；`[u8]` / `mut [u8]` 展开为 `(ptr, len)`；`needs { ... }` 用到的 extern service 必须已在 `main` 顶层 `provide`（`main` 已 provide：`bridge.Win`、`bridge_launcher.Native`、`bridge_keys.Native`、`bridge_clip.Native`、`bridge_sysext.Native`、`bridge_media.Native`、`bridge_img.Native`、`bridge_shot.Native`、`bridge_wp.Native`、`bridge_surv.Native`、`bridge_sw.Native`、`bridge_tray.Native`、`bridge_notify.Native` —— 以 `main.blood` 顶部 `provide` 实际为准）。若新增 service 桥，写契约让 integrator 在 `main` 加 `provide`（如 `tidebar.bridge_net_audio.Native` 或 `bridge_clip_paste.Native`）。
5. **质感 Token**：读 `docs/QUALITY-TOKENS.md`（card=6.5% 暗白 / track=12% / raised=17%，浅色 card=white 46% / track=black 8%；`p.faint` 不当外框；面板内每个形状/文字中心必须在 `[0,W]×[0,H]` 内）。参考 `src/panel_home.blood`、`src/panel_quick.blood`、`src/panel_clipboard.blood` 的最新写法。
6. **协作与沟通**：共享板 `E:/CodingXM/Tidebar/.collab/prd-wave/BOARD.md`（用绝对路径读写主工作树下的共享目录，不要只写你工作树里的同名目录！）；你的进度写 `E:/CodingXM/Tidebar/.collab/prd-wave/status/<你的状态文件>.md`。需要问同伴或 lead 时用 `orca orchestration send --to dispatch:<id> --type question --subject '...' --body '...'`（lead 也可 `orca orchestration ask --question '...'`）。不阻塞等待，假设写进契约继续推进。
7. **预留资源编号（防冲突，严格用分配给你的号）**：
   - 现有 `panel_id` 已用 0..11（10=托盘, 11=通知），**新分配**：`panel_id = 12` 音频混音器、`13` 日历月视图、`14` Stash 暂存架；
   - 菜单命令 `cmd`：已用到 291，**分配段**：Hub 用 292–309；音频混音器菜单 `cmd = 310`；日历月视图菜单 `cmd = 311`；Stash 菜单 `cmd = 312`；
   - surface 索引：`TB_MAX_SURFACES = 16`，0..12 已用，**surface 13 预留给中央胶囊 Pill（S4）**，14、15 备用。

# 你的角色：S6 — Stash 暂存架（C-09）+ 截图涂鸦标注与撤销（E-04 标注部分）（Claude Code）
你的状态文件：`E:/CodingXM/Tidebar/.collab/prd-wave/status/s6-stash-shot.md`
你的契约文件：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-S6-STASH-SHOT.md`
PRD 目标行：`C-09`（Stash 暂存架拖进拖出）、`E-04`（涂鸦标注与撤销部分）与 `X-05`（拖出数据准备）。

## 你的文件（只允许这些；不碰 `main.blood`/`package.blood`/`win/*`）
- 新建 `src/stash.blood`（namespace `tidebar.stash`：纯数据模型 + JSON 持久化 + 拖拽 payload 描述，含测试）
- 新建 `src/panel_stash.blood`（namespace `tidebar.panel_stash`：Stash 面板绘制/命中/动作，测试同文件；`panel_id` 预留 **14**，菜单 `cmd` 预留 **312**，尺寸建议 `W=480 H=460`）
- 新建 `src/shot_annotate.blood`（namespace `tidebar.shot_annotate`：截图涂鸦标注层纯模型 + 绘制指令生成，测试同文件）
共享：`CONTRACT-S6-STASH-SHOT.md`、`status/s6-stash-shot.md`（绝对路径写主工作树共享目录）。

## 先读
`src/notes.blood` / `src/clipboard.blood`（`encode`/`decode` 手写 JSON 风格、sanitize、字符串转义，照抄项目已验证的 JSON 范式）；`src/panel_home.blood` 或 `src/panel_tray.blood`（panel_tray 是本轮新加的，读 `src/panel_tray.blood` 学简洁卡片网格与纯 `draw/hit` 测试风格）；`src/panel_shot.blood` 与 `src/main.blood` 的 `panel_id == 6` 截图选区绘制分支（只读 main.blood：看 `draw` 怎么画选区、放大镜、`Win` 绘制函数，你的涂鸦层要能画在截图选区之上，坐标为屏幕/虚拟屏像素还是窗口 DIP 读清楚！）；`src/draw.blood` 可用原语（`rr/rrs/circle/arc/glow/label`——**没有线段 draw_line 原语时，用一串小圆点 `circle` 或旋转矩形近似画线段**：写一个纯函数把 `(x0,y0)->(x1,y1)` 离散成 ≤ 40 个等距圆心点供 `draw.circle` 画，或直接输出折线分段，写清性能上限 `MAX_PTS`）。

## 交付 A：`src/stash.blood`（PRD C-09 模型）
- `StashItem { id: i32, kind: i32, name: str, path_or_text: str, added_min: i32, pinned: bool }`（`kind`：1 文件路径, 2 文件夹, 3 文本片段, 4 图片文件路径；`MAX_STASH = 60` 上限）。
- 函数：
  - `stash_new() -> Stash`、`stash_add(mut s: Stash, kind: i32, name: str, payload: str, now_min: i32) -> i32`（去重：同 kind 同 payload 已存在则移到最新位置而不重复，返回 id；`id` 自增管理在 struct 里加 `next_id` 字段）、`stash_remove(mut s, id) -> bool`、`stash_toggle_pin(mut s, id) -> bool`、`stash_clear_unpinned(mut s)`；
  - 排序 `stash_order(s) -> Vec<i32>`（pin 置顶、其余最新在前）；
  - 文本/文件类别名 `stash_kind_of_path(path)`（含 `\` 或 `/` 且有扩展名非目录 → 1；常见图片后缀 `.png/.jpg/.jpeg/.gif/.webp/.bmp` → 4；无路径分隔且有换行或 >80 字 → 3）——纯函数测试覆盖 Windows 路径含中文/空格；
  - 拖拽 payload 序列化 `drag_payload(item: StashItem) -> str`（文件给路径、文本给文本，供宿主交给 OLE drag 或剪贴板）；
  - JSON 持久化 `to_json(s) -> str` / `from_json(t: str) -> Stash`（手写 Builder 转义与字段扫描，仿 `clipboard` 风格，坏 JSON 回 `stash_new()`），测试中文/引号/路径反斜杠转义往返。

## 交付 B：`src/panel_stash.blood`（Stash 面板 UI，纯绘制无 bridge 依赖除 `draw`）
- 卡片/列表混合：顶部标题「Stash 暂存架」+ 计数 + 右侧「添加剪贴板文本」动作提示按钮（id `20`，由宿主从当前剪贴板读文本加入）与「清空未固定」（id `21`）；列表行（最多 7 行可滚）：左侧类型图标座（文件夹/文件/图片/`Aa` 用简单几何或字符）+ 名称（截断）+ 来源路径/摘要小字（`p.dim`）+ 右侧 `复制/拖出准备`（行点击复制 payload 到剪贴板）与 `pin`（id 编码 `100 + slot` 行点击、`1000 + slot` pin、`2000 + slot` 删除 ×）；
- 底部 keycap 提示 + 计数；空态画柔和图标与「把文件或文字拖到这里暂存」（拖入文件到窗口作为可选集成说明写进契约，不伪造已支持拖入）。
- 所有绘制与 `hit` 共用几何，`click` 返回动作码给宿主执行（`SA_NONE=0, SA_COPY=1, SA_OPEN_PATH=2, SA_ADD_CLIP=3, SA_CLEAR=4` + 已本地改 model 的状态码约定——选一种自洽模式写测试，建议 pin/删除在 `click` 内直接改 `mut s` 并返回状态码让宿主存盘，复制/打开返回指令码）。

## 交付 C：`src/shot_annotate.blood`（E-04 涂鸦标注模型）
- `Stroke { kind: i32, color: u32, width: f32, x0: f32, y0: f32, x1: f32, y1: f32 }`（kind：1 直线/箭头线段、2 矩形框、3 自由笔单段折线段也可统一存线段列表；为了可撤销粒度，按**笔画批**存 `strokes: Vec<Stroke>` + `undo_stack`/`redo` 逻辑用「每次 mouse-up 提交一批」或简单**单笔画为一个元素支持逐步 Undo/Redo**：选简单可靠的 `shapes: Vec<Shape>` + `undo_len/redo` 指针方案，`Shape { kind, color, width, pts: Vec... }` 若嵌套 Vec 所有权麻烦，就扁平存 `Ops` 列表 `op: { shape_id, kind, color, width, ax, ay, bx, by }` + `next_shape_id`，按 shape_id 分组撤销一步删该 shape_id 全部段——好写且测试稳）。
- API：`new() -> Doc`、`begin_stroke(mut d, kind, color, width, x, y) -> i32`、`add_point(mut d, x, y)`（自由笔模式按段追加 `op`）、`end_stroke(mut d)`（压入历史步）、`undo(mut d) -> bool`、`redo(mut d) -> bool`、`clear(mut d)`、`count(d) -> i32`；
- `render_points(d: Doc, shape_id_filter..., max_step) -> Vec<P2>` 或直接给宿主一组绘制段：`pub fn segments(d: Doc) -> Vec<Seg>`（`Seg { ax, ay, bx, by, width, argb, dot }` 让 main 用现有 `draw.circle`/`draw.round_rect` 画；矩形转成 4 条边 `Seg`）。测试 Undo 后段数减少、Redo 恢复、矩形拆 4 边、自由笔多段同 shape_id 一次 Undo 全撤、Redo 后再画清空 redo 分支（标准编辑器语义）、坐标非负。

## 验证与契约
- `blood check` ok、`blood test -k stash` / `-k shot_annotate` / `-k panel_stash` 全绿、全量 `blood test` 绿。测试全纯函数不碰系统文件/剪贴板。
- `CONTRACT-S6-STASH-SHOT.md` 给 integrator 精确可粘贴的 `main.blood` / `comp_host` 补丁：①Stash 面板接线（panel_id 14、cmd 312；菜单为了不破坏「面板与工具」11 项数量断言，给出两个方案并写明若加入该子菜单需同步改的 `verify-panels.py`/`verify-startmenu.py` 行——推荐把 Stash 加进「面板与工具」并同步更新两个 verify 脚本的 `ITEMS` 为 12 项，因为统一入口更完整；把更新后的完整列表贴出来！）；②Stash 的保存/加载到 `%APPDATA%\Tidebar\stash.json` 用 `Win.write_atomic`（同 S1 持久化模式）；③行复制调 `bridge_clip.Native.write_text`、打开路径调 `bridge_launcher.Native.open_target`；④截图涂鸦在 `panel_id == 6` 中的接入位置（读当前 main.blood 的 `panel_id == 6` 鼠标/键盘分支和绘制段，给出最小补丁：进入截图面板初始化 `shot_doc`，拖右键或开启「标注」模式按钮后拖动添加笔画、`Ctrl+Z` 或按钮 id Undo、Enter 保存时把标注画进屏幕选区？注意：**截图保存 `tb_shot` 的 `save_png` 是 C++ 抓屏幕位图保存，Blood 画的 overlay 图形不会自动写进 PNG**！读 `src/screenshot.blood` 与 `win/screenshot.cpp` 确认 `save` 怎么工作——在契约诚实写明：标注图层在遮罩上实时可见，若要烧录进保存 PNG 需要把笔画坐标传给 C++ 保存函数绘制，给出 C++ 侧小改动建议（新增 `win/` 里 `tb_shot_annotate` 绘制到已抓位图或保存后 GDI 叠加）或者明确标为「预览标注已就绪、烧录进 PNG 待 C++ 桥」，不吹假完成）。
- commit 你的 3 个新文件，worker_done 简明回报。目标 45 分钟。
