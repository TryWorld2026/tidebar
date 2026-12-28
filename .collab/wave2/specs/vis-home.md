你是 Tidebar Wave 3「视觉质感精修」的 **Home 面板视觉精修** worker（Claude Code，独立子工作树）。你的任务：在不改公共 API 签名的前提下，把 `src/panel_home.blood` 的细节质感打磨到 **Smooth Home 截图级**（参考 `E:/tmp/smooth-repo/docs/images/dark.jpg` 中上 Home 与 `light.jpg` 同位置）。当前 Home 结构已经搭好（600×560：问候时钟 / 音乐卡 / 计时芯片 / 标签 / 列表 / 周历 / 议程 / 添加行），但有些细节还显“塑料”：三个标签是 3 个各自带描边的药丸框、周历 `< >` 箭头太暗看不清、行内缺图标座细节、部分边框对比偏硬。

## 严格边界
- **只允许修改** `src/panel_home.blood`（测试写在同一文件）。不改 `main.blood`、`verify` 脚本、其它模块。
- 可写共享文件：`E:/CodingXM/Tidebar/.collab/wave2/CONTRACT-VIS-HOME.md`、`E:/CodingXM/Tidebar/.collab/wave2/status/vis-home.md`。
- 禁止运行 GUI / `dist/tidebar.exe` / `taskkill` / `blood build`。只用 `blood check` 与 `blood test`。

## 硬性 API 约束（Integrator 已经在调用这些签名，**签名一个都不许改**，内部几何/绘制随意优化）
- `W`、`H`：保持 `600.0`、`560.0`（不改尺寸就不用动任何 verify 脚本尺寸表；内部所有分区间距重新排匀）。
- `HomeState { tab, cal_offset, selected_day }`、`HomeClip`、`HomeEvent` 字段不变。
- `pub fn state_new() -> HomeState`、`clamp_tab`
- `pub fn home_hit(state: HomeState, x: f32, y: f32) -> i32`、`pub fn home_click(id: i32, mut state: HomeState, mut board: tidebar.notes.Board, today: i32, clips: Vec<HomeClip>, events: Vec<HomeEvent>) -> i32`
- `pub fn home_draw(px: f32, py: f32, p: tidebar.palette.Palette, state: HomeState, board: tidebar.notes.Board, today: i32, mins: i32, timer_label: str, clips: Vec<HomeClip>, events: Vec<HomeEvent>)`（`needs` 保持原样）
- id 段语义不变（100..104 待办、200..202 标签、300..302 音乐、400..403 计时芯片、450 齿轮、500/501 翻周、510..516 日格、600..603 剪贴板行、700..703 日程/议程行、710 添加行）——**所有 id 值含义与 action 返回语义保持不变**；`hit` 内部区域随你的新绘制几何同步调整即可（你自洽，integrator 只调模块函数）。
- 兼容旧 API：`W/H`、`hit(x,y)`、`click(id, mut board, today)`、`draw(px,py,p,board,today,media_title,timer_label,screentime_min)` 与 `fit_text`、`with_alpha`、`due_label`、`due_urgent`、`todo_id_for_row`、`todo_row_of_id`、`timer_active`、`day_header`、`day_sub`、`clips_from_history`、`music_cmd_for_id` 等保持签名可用（兼容 `draw` 直接转调新实现）。旧 `hit(x,y)` 映射新待办行几何（100..104）。

## 精修清单（对照 Smooth dark.jpg / light.jpg）
先用 Read 看 `E:/tmp/smooth-repo/docs/images/dark.jpg`（中上 Home）再动手：
1. **分段标签 → 连续轨道**（最重要）：去掉现在 3 个分开带描边的大框。改成：一条连续圆角胶囊轨道（`rr(track_x, y, W - 2*PAD, 32, 16.0, with_alpha(p.text, 18))`，外框无描边）；选中标签在轨道内画一个滑块胶囊（内缩 3 DIP，`rr(sel_x+3, y+3, seg_w-6, 26, 13.0, ...)`）：配色参考 Smooth——选中滑块用柔和的浅底（dark 下可用 `with_alpha(p.text, 34)` 或 `p.accent` 22% 底 + `p.text` 文字，统一走 `with_alpha(p.text, 30)` 更接近 Smooth `Stash` 那块浅灰滑块），文字 `p.text`（weight 1），未选文字 `p.dim`（weight 0），**不要描边**。三个标签等宽均分轨道宽度，`200/201/202` hit 区 = 各自轨道分段区域。
2. **周历 `<` `>` 与月份行**：当前 `<` `>` 太暗几乎看不见。改法：左右箭头各放在 26×26 的柔和小圆角按钮座上（`p.tile` 底、无描边），内用**矢量箭头**（画两条短斜线组成 `‹`/`›` 或用大号清晰字符 `‹`/`›` 12.5pt `p.text` 居中——`‹`(U+2039) 在 Segoe UI 下比 `<` 好看且宽，可测试确认或直接字符 `‹`/`›`），`500/501` hit 区覆盖整个按钮座；月份标题 `14pt p.text`；周头 `一..日` 10pt `p.dim`；7 个日期格水平均匀分布在 `W - 2*PAD` 内（列中心坐标整列对齐周头文字中心！现在周头字符如果左对齐而日期居中会错位——**周头也必须居中于各列中心**）；今天 accent 圆填充 + `p.on_accent` 数字，选中日加细 accent 环（`rrs` 1.5px），非当月日期 `p.faint`。
3. **列表行质感**（待办 / 剪贴板 / 日程统一一套行骨架）：
   - 行底：`rr(row_x, y, row_w, row_h - 4, 10.0, with_alpha(p.text, 12))`（柔和内层卡，别用太亮的 `p.tile` 导致过白）；
   - 左侧 **32×32 圆角图标座**（`p.tile` 底 + 小图标）：待办画圆形勾选环（未选 `rrs` 1.6px `p.dim`/`p.accent` 高优先，完成填 accent + ✓）；剪贴板行根据内容识别（文本含 `http` 画链接符号，否则画 `≡`/`文` 小字标，`p.accent` 淡底圆角块）；日程行画小时间圆标或 accent 左竖条（3×18 圆角竖条，`p.accent`）；
   - 标题 12.5–13pt `p.text`（截断到合适宽度），副行/到期小字 10pt `p.dim`（`due_urgent` 时才用 `p.accent`），右侧可选 × 小图标（`p.dim`，未接入动作就别画假按钮——有对应 id 才画）。待办保留点行勾选（id 100+r）语义。
   - 空态：柔和圆角图标座（带淡色 ✓ 或 ○）+ 一句 `p.text` 标题 + 一句 `p.dim` 副提示，居中，垂直位置不要太飘。
4. **音乐卡**：保持功能但收紧层次——封面圆角方块（68–76 DIP，`rr` 底 + 径向感可用两层叠色 + 首字/音符，颜色用 `p.accent` 混 `p.tile` 的柔和渐变感，不要死紫）；标题 14pt bold `p.text`、歌手 11pt `p.dim`；进度条细圆角（高 4，圆角 2，填充 `p.accent` + 右端小圆 knob 4.5），时间小字 9.5 `p.dim`；上一首/下一首用 `p.dim` 矢量小三角（或干净字符），主播放键用 `p.accent` 实心圆（直径 ~38–40）+ `p.on_accent` 播放/暂停矢量图形（两个竖条或三角形，**画矢量比字符居中更精致**）。无会话空态保持优雅紧凑。
5. **计时芯片行**：左计时状态芯片（淡底 `p.tile`、左小计时圆图标、文字 11.5 `p.dim` 或计时中时 `p.text`），右三颗芯片 `5 min`/`15 min`/`Focus 25`：5/15 为淡胶囊底（`with_alpha(p.text, 20)`）+ `p.text`；`Focus 25` 保持 accent 填充（左小靶心圆点），三者高度 28–30 DIP、圆角全圆角（15）对齐。
6. **今日议程与底部添加行**：议程行画 accent 左细竖条 + 时间 `12pt semibold p.text` + 标题 `12pt p.text` + 副位置（无则不画）+ 柔和行底（像 Smooth 的 agenda 行）；底部添加行画一整条圆角输入框底（`with_alpha(p.text, 16)`、圆角 14），左侧 `＋` accent，占位文字 11pt `p.dim`。
7. **内边距与分区节奏**：20 DIP 左右内边距；各区块之间 10–12 DIP 垂直间距，重新精确计算所有 `*_Y` 常量，确保 `H=560` 内从上到顶 14 下到底 12，不挤不散（写测试断言：所有相邻区块 bbox 两两不相交、最下元素底 ≤ H-10、每个形状中心在 [0,W]×[0,H] 内）。字号层级参考 Smooth（标题 14–15、正文 12.5–13、次要 10.5–11、微标 9.5）。

## 测试与交付
- 更新/补充 `test "panel_home ..."`（保持 ≥ 20 条全绿）：重点加「标签轨道三段 hit 互不重迭且等于绘制分段」、「周头 7 列中心与日期中心精确一致（误差 <0.01）」、「所有分区 bbox 互不重叠且在面板内」、「音乐按钮圆心位置与 hit 匹配」、「待办勾选 id 不变」、「旧兼容 API 通过」。
- 验证：`blood test -k panel_home` 全绿、`blood check` ok、`blood test` 全绿。
- 写 `E:/CodingXM/Tidebar/.collab/wave2/CONTRACT-VIS-HOME.md`：确认 `home_draw/home_hit/home_click` 签名未变（或如有变动精确列出）、W/H 保持 600×560 的确认、对 integrator 的零/最小改动说明、主要视觉改动清单；`status/vis-home.md` 记录；子工作树分支 commit 仅 `src/panel_home.blood`；worker_done 简明回报。目标 30 分钟内完成。
