# CONTRACT — G4：Home 面板 Smooth 对手版重排（owner: claude / Claude Code）

> 子工作树：`g4-home-panel`（基于 main@37268a0）。单写者文件：**仅 `src/panel_home.blood`**（测试写在同一文件内）。
> 不要改 `src/main.blood`、`layout.blood`、`bridge*.blood`、`win/*`、`package.blood`、`tools/*` 或任何其它仓库文件。
> 共享协作文件：`E:/CodingXM/Tidebar/.collab/wave2/status/claude-home.md`、本契约末尾「最终集成契约」段。

## 1. 目标（Smooth Home 截图对标）

参考：`E:/tmp/smooth-repo/docs/images/dark.jpg`（中上：Home 面板）、`E:/tmp/claude-home-spec.md`（上一版规格，仍基本适用，以本契约与当前代码为准）、`docs/SMOOTH-PARITY.md` §2 G4、`E:/tmp/bb-ref/FEATURES.md` Home 段。
现状：`src/panel_home.blood` 为三栏简版（待办/便签/今天摘要，640×440，API：`W/H`, `hit(x,y)`, `click(id, mut board, today)`, `draw(px,py,p,board,today,media_title,timer_label,screentime_min)`, `home_counts`, `fit_text` 等）。`main.blood` 调用点（只读参考）：`main.blood:1924-1925`（W/H）、`2129-2131`（hit/click）、`2753`（draw）。

把 `src/panel_home.blood`（namespace `tidebar.panel_home`）重写成 Smooth 对标版 Home 面板：

### 布局与视觉（Smooth 风格）
- 面板建议尺寸：`W = 640.0`、`H = 520.0`（或 600×560 等更贴近 Smooth 高瘦比例；最终 W/H 写进契约，集成方会同步 `verify-panels.py` 的期望尺寸）。内边距 18–22；圆角 14–18；玻璃卡底 `p.tile` / `with_alpha(p.text, 14..22)`；hairline `p.rrs(..., p.faint)`；字号层级：大时钟 30–34 bold `p.text`、问候 15–16 semibold、行标题 13–14、次要 11–12 `p.dim`、微标 9.5；accent 克制（选中标签 / 主播放键 / 今天 / 专注芯片 / 强调条）。
- **所有绘制元素中心必须落在面板矩形内**（surface 路由按形状中心选表面）；`fit_text` 截断防溢出；保持模块内 `test` 断言几何不越界。

### 内容（自上而下，对 Smooth 截图）
1. **顶部**：按小时的问候语（由 `mins` 本地分钟推导，如 0–5 深夜好 / 5–11 早上好 / 11–13 中午好 / 13–18 下午好 / 18–24 晚上好，分档测试）；右侧大号时钟 `HH:MM` + 小号日期行（`12月28日 周日` 之类）；最右小齿轮图标（装饰/预留 id）。
2. **音乐卡**：通过 `tidebar.bridge_media.Native`（`poll()`, `status()`, `title(mut out: [u8])`, `artist(...)`, `pos_ms()`, `dur_ms()`, `control(cmd)`，见 `src/media_bridge.blood`；参考 `src/panel_media.blood:220-330` 的读法与 `tidebar.media.fmt_ms/progress_permille`）绘制：封面占位圆角渐变块（首字母或音符）、标题/歌手、进度条 + 已播/总时长、上一首/大号播放暂停/下一首圆按钮、无会话空态。点击 `control(cmd)`（0 play/1 pause/2 toggle/3 next/4 prev）。`needs { tidebar.bridge_media.Native, tidebar.bridge.Win, std.mem.Arena }`（能力由 main 顶层 provide 提供；若检查报错，参考 panel_media 的 `needs` 写法）。
3. **计时芯片行**：当前计时/专注状态芯片（宿主传入 `timer_label` 或空）+ 快捷预设芯片 `5 min` / `15 min` / `Focus 25`（Smooth 第三个是 accent 填充）；点击返回动作 id（由宿主启动 panel_timer/tomato；写进契约）。
4. **分段标签页**：`剪贴板 N` | `待办 N` | `日程 N`（选中=胶囊底 accent 10–14% + `p.text`，未选 `p.dim`）；`tab` 状态由宿主传入（也可 `click` 返回切换动作/`mut` 参数）；默认页与 Smooth 类似（建议 剪贴板 或 待办；契约定）。
5. **列表内容区**（随 tab）：
   - 待办：沿用 `tidebar.notes.home_todos(board, today)` 与 `TODO_ID_BASE` 约定（现有 `hit/click` 兼容层必须仍可勾选待办）；行样式：圆角行底 + 左侧勾选环 + 标题 + 到期小字（`due_label/due_urgent`）；最多 5–6 行，空态文案。
   - 剪贴板：宿主传入最近文本条目（建议 `clips: Vec<str>` 或 `clips: Vec<tidebar.clipboard.Clip>`? 选最简可行；宿主当前只有 `cl_hist: Vec<tidebar.clipboard.Clip>` 在 main.blood；若用 `tidebar.clipboard` 类型需检查是否需要公开字段——选不依赖未公开 API 的传递形式并写进契约）；每行：预览文本 + 来源/时间小字；点击返回复制动作 id。
   - 日程：宿主传入今日事件列表（如 `events: Vec<str>` 或 `(time,title)` 行；或使用 `tidebar.calendar` 纯函数生成的 `Occ`—检查 API 可行性）；每行时间 + 标题；空态。
6. **月历条**：仿 Smooth 截图：`2026年12月`/`12月 2026` 标题 + `<` `>` 切换（返回事件/偏移状态），周头 `一 二 三 四 五 六 日`，当前周 7 天（今天高亮圆 + accent、有事件小点可选；可支持月视图时用 `tidebar.calendar.civil_from_days/weekday_iso/days_from_civil/days_in_month` 计算；`today` 是 1970-01-01 起天数）。测试覆盖周起始与今天高亮。
7. **今日日程行**：2–4 行 agenda（时间点 + 标题，左侧 accent 细条），Smooth 截图样式；空态时省略或提示。
8. **底部**：柔和添加行 `＋ 添加到今天：…`（点击 id 留给宿主打开输入/添加到今日；或显示今日摘要），保持留白。

## 2. API 与兼容性（重要）

- **必须在工作树内保持 `blood check` 通过**：`main.blood` 仍按旧 API 调用你，所以保留旧公共符号可用：
  - `pub const W / H`（可改数值，集成方同步）
  - `pub fn hit(x: f32, y: f32) -> i32`（旧 640×440 待办行映射：兼容层可用新布局里的待办区；旧测试可调整但旧调用要语义合理）
  - `pub fn click(id: i32, mut board: tidebar.notes.Board, today: i32) -> i32`（旧语义：待办勾选）
  - `pub fn draw(px: f32, py: f32, p: tidebar.palette.Palette, board: tidebar.notes.Board, today: i32, media_title: str, timer_label: str, screentime_min: i32)`（兼容包装：用默认状态渲染完整新 Home；music 卡可真实读 bridge 或显示空态）
  - `home_counts`, `fit_text`, `due_label`, `due_urgent`, `todo_id_for_row`, `todo_row_of_id`, `timer_active`, `day_header`, `day_sub`, `note_color`, `with_alpha` 等旧 pub 可在保留兼容的前提下调整实现（测试随附）。
- **新增正式 API（推荐，写进契约）**：例如
  - `pub struct HomeState { tab: i32, ... }` 或散参数；`pub fn state_new() -> HomeState`；`pub fn new_hit(state, x, y) -> i32` / `new_click(id, mut state, mut board, today, mins) -> i32` / `new_draw(px, py, p, state, board, today, mins, timer_label, clips: Vec<str>, events: Vec<str>)` — 具体签名你定，但必须：
    - 所有状态由宿主持有（tab/周偏移/选中等），纯函数无全局状态；
    - 点击动作映射成清晰 id 段（如 100+ 待办、200+ 标签、300+ 音乐控制、400+ 计时芯片、500+ 月历切换/日期、600+ 剪贴板条目、700+ 日程/添加行），并在契约给出 id 表 + 宿主需执行的动作；
    - `draw` 内直接读 media bridge 时在契约说明（避免宿主重复 poll；`poll()` 每次 draw 调一次即可）。
- **测试**：≥ 12 条 `test "panel_home ..."`：布局几何全在 [0,W]×[0,H]；问候分档；标签 hit/切换；待办勾选与 id；月历周计算/今天高亮；音乐进度/时间格式/空态；剪贴板/日程行空态与截断；旧 API 兼容（`hit/click` 旧测试保持通过或合理更新）。`blood test -k panel_home` 全绿。
- **不运行 `blood build`、不跑 GUI/verify 脚本**（避免与 omp 的实机验证冲突）；验证只用 `blood check` 与 `blood test -k panel_home`。
- 完成后：`E:/CodingXM/Tidebar/.collab/wave2/CONTRACT-HOME.md` 末尾补「最终集成契约」（最终 W/H、全部新 API 精确签名、HomeState 字段、id 表与动作、宿主 main.blood 需要的状态/调用、`poll()` 约定、兼容层说明）；`status/claude-home.md` 记录进度/决定/问题；子工作树分支提交（只提交 `src/panel_home.blood`）。
