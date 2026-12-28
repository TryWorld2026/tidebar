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

# 你的角色：S4 — 中央液态胶囊（PRD C-01）面板/卡片绘制模块 `src/panel_pill.blood`（Claude Code）
你的状态文件：`E:/CodingXM/Tidebar/.collab/prd-wave/status/s4-pill-ui.md`
你的契约文件：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-S4-PILL.md`
PRD 目标行：`C-01`（中央液态胶囊：平时极简状态；媒体切换/音量变化/通知/计时到点/复制进度时像液滴平滑变宽展开成富卡片，显示几秒后自动缩回；悬停展开详情，点击展开 Home；多事件按优先级轮播，验证码与计时器高优先，DND 不弹普通通知）。
**`src/pill.blood`（状态机）与 `src/motion.blood`（运动 token/几何插值）已就绪并单测通过，你的任务是给它们写一套高质感、可直接由 `main.blood` 画到 surface 13 的 UI 渲染 + 几何 + 交互模块，让 integrator 花几十行就能接上。**

## 你的文件（只允许这些）
- 新建 `src/panel_pill.blood`（namespace `tidebar.panel_pill`，测试写同文件）
共享：`CONTRACT-S4-PILL.md`、`status/s4-pill-ui.md`（绝对路径写主工作树共享目录）。

## 先读代码（必须读准 API，不要猜函数签名）
1. `src/pill.blood` 与 `E:/CodingXM/Tidebar/.collab/prd-wave/status/claude-motion.md`（或在 main 的 `.collab/wave2/status/claude-motion.md`）里的完整 API：`Pill` 类型、`KIND_IDLE/KIND_MUSIC/KIND_VOLUME/KIND_TIMER/KIND_CLIPBOARD/KIND_CODE/KIND_NOTIFICATION`、优先级、`pill_new`/`pill_push`/`pill_tick`/`pill_current`/`pill_expanded`/`pill_geom`/`pill_dismiss`/`pill_set_hover`/`pill_set_dnd`/`pill_pending`/`pill_text`/`pill_sub`/`pill_remaining_ms`/`pill_show_ms`/`pill_expand`/`event_new` 的**精确参数顺序与返回类型**。
2. `src/motion.blood`：`tok_panel`/`tok_retreat`/`growth_lerp`/`bloom_*`/`hop_*`（用来写弹簧参数建议与几何插值）。
3. `src/palette.blood`（`Palette` 字段：`dark/text/dim/faint/tile/accent/on_accent/acrylic/solid`）与 `src/draw.blood`（`label/rr/rrs/circle/arc/glow`）、`src/panel_home.blood` 的音乐卡/进度条/字体截断风格、`src/notes.blood` 或 `src/media.blood` 的 `fmt_ms`（时间格式化，看 `media.blood` 的 `fmt_ms` 是否可复用）。`tidebar.draw` 只需要 `tidebar.bridge.Win` + `std.mem.Arena`（main 已 provide）。

## 交付：`src/panel_pill.blood`
1. **胶囊几何与状态视图模型**：
   - 常量：胶囊基尺寸 `BASE_W = 196.0, BASE_H = 48.0`（可给 `pub fn base_w_for(preset/p:` 可选；固定常量最简），展开卡片尺寸按当前 kind 返回 `card_size(kind) -> (f32, f32)`（建议 `CARD_W = 380.0`，高度按内容：music 150、timer/clipboard/code 110–130、notification 120、idle 详情 96 —— 测试给出合理范围）。所有坐标返回**面板局部 DIP**（左上角为 0,0），供 `main.blood` 调用 `set_surface(13, screen_x, screen_y, cur_w, cur_h, cur_r, 1)` 使用：
   - `pub fn target_size(p: tidebar.pill.Pill, base_w: f32, base_h: f32, card_w: f32) -> (f32, f32)`：根据 `pill.pill_expand(p)`（展开进度 0..1，如模块暴露的 accessor 名不同按实际 API）插值 `base_w/base_h` ↔ `card_size(current_kind)`（若 `pill_geom` 可直接用也可，选择最简单贴合的，保证展开/收起两端精确、单调）。
   - `pub fn current_radius(cur_w: f32, cur_h: f32) -> f32`（圆角 = `min(cur_h * 0.5, 22)` 或液态胶囊大圆角 `cur_h/2`）。
2. **绘制函数（Smooth 视觉：深烟玻璃卡内组件、圆角 14–18 卡内行、`card_bg/track_bg` token、矢量图标、无 emoji 乱码）**：
   - 入口建议（你在契约给出精确签名，主循环每次重绘调用）：
     `pub fn draw(x: f32, y: f32, w: f32, h: f32, p: tidebar.palette.Palette, pill: tidebar.pill.Pill, mins: i32, accent_override: u32) -> ... needs { tidebar.bridge.Win, std.mem.Arena }`（w/h 为当前弹簧动画中的尺寸；绘制内容根据 `pill` 当前 kind 与 `pill_expand` 显示胶囊态或卡片态；**为避免展开过程中文字换行跳动，胶囊态与卡片态分明**：当 `w < 240` 且 `h < 64` 画胶囊态，否则画卡片态并按当前 `(w, h)` 自适应裁剪居中；所有绘制中心落在 `(x..x+w, y..y+h)` 之内，因为 surface 13 就是当前 `(w, h)`！）。
   - **胶囊态（收起）**：
     - Idle：小圆点/极简符号 + 当前时间 `HH:MM`（从 `mins` 算）+ 下一个小日程或倒计时小字（若 `pill_pending > 0` 显示数字徽标）；
     - Music：左侧小音符圆标 + 歌名/文本（`pill_text` 截断 ~12 字）+ 右侧小播放条或圆点；
     - Timer：小圆环进度（用 `draw.arc` 画环形进度，比例 = `pill_remaining_ms / max(pill_show_ms, 1)`）+ 倒计时 `mm:ss`（用 `tidebar.media.fmt_ms` 或自写格式化）；
     - Volume / Clipboard / Notification / Code：对应小图标 + 主文本截断 + 微提示。
   - **展开卡片态**：
     - Music 卡：大标题（`pill_text`）+ 副行（`pill_sub` 歌手）+ 进度条（剩余/总时长比例）+ 播放暂停/上一首/下一首**动作按钮 id**（music 控制 id `300/301/302` 或 `10/11/12` 写清由宿主调 `bridge_media.control`）；
     - Timer 卡：大倒计时数字 `mm:ss`（22–28pt Bold `p.text`）+ 进度环/进度条 + `暂停/重置` 或 `+5 分` / `跳过` 芯片（对应 id 表）；
     - Clipboard 卡：内容预览（截断 2 行）+「复制」主按钮（accent 实心）；
     - Code 卡（验证码）：**大号等宽感数字间距展示 `text`**（28–32pt Bold `p.accent` 或 `p.text`）+ accent 主按钮「复制验证码」（id `10` 或专用 `CODE_COPY`）——这是 PRD C-05 联动入口；
     - Notification 卡：左侧 app 圆标 + 标题 `p.text` + 正文 `p.dim` 截断 2 行 + 右上 `×` 关闭芯片（`dismiss`）；
     - Volume 卡：大号音量百分比 + 横向填充胶囊条；
     - 多事件排队角标：当 `pill_pending > 0` 在右上角画小计数 `+N`；底部一行极淡提示或进度剩余条。
3. **命中与动作（纯函数）**：`pub fn hit(x: f32, y: f32, w: f32, h: f32, p: tidebar.pill.Pill) -> i32`（返回元素 id 与 `draw` 的几何完全对齐）+ `pub fn click_action(id: i32, mut p: tidebar.pill.Pill) -> i32`（本地动作如 `dismiss` 在模块内调 `pill_dismiss` 完成，返回给宿主的指令码：`ACT_NONE=0, ACT_OPEN_HOME=1, ACT_COPY_TEXT=2（宿主从 `pill_text(p)` 取文本写剪贴板）, ACT_MEDIA_TOGGLE=3, ACT_MEDIA_PREV=4, ACT_MEDIA_NEXT=5, ACT_DISMISS=6` —— 代码里 `dismiss` 本地处理好后返回 `ACT_DISMISS` 给宿主提示重绘即可，语义写清并测试）。
4. **≥ 15 条测试**：每种 kind 在收起/展开两态下 `hit`/`draw` 坐标映射一致、几何中心全在 `[0,w]×[0,h]` 内（写成纯 helper 检查矩形）、按钮 id 不冲突、`click_action` 对复制码返回 `ACT_COPY_TEXT`、对 dismiss 调 `pill_dismiss` 后当前项变化、排队角标逻辑、圆角/尺寸单调。

## 验证与交付
- `blood check` ok、`blood test -k panel_pill` 全绿、全量 `blood test` 绿（禁止 GUI/build）。
- `CONTRACT-S4-PILL.md` 写**给 integrator 的完整可粘贴接线说明与代码片段**：
  - 如何在 `main.blood` 实例化 `let mut pill_st = tidebar.pill.pill_new()`（按实际 Blood 声明写法 `let pill_st = ...`）；`main()` 无需新 extern service（只用已 provide 的 `bridge.Win`/`bridge_media.Native`/`bridge_clip.Native`）——核对 `needs`；
  - 如何驱动 `pill_st`：主循环用 `dt_ms` 调 `pill_tick`（返回位掩码决定是否 `repaint = true` 与 `wait_ms` 16ms）；事件源建议最小接入（①媒体曲目变化：`bridge_media.title` 与上次比对且非空 → `pill_push` Music；②计时器完成：`timer.consume_signal`/`pomo_consume_signal` 已返回非 0 处 → `pill_push` Timer；③剪贴板新增文本（可选默认关防打扰）：仅当开关开启时 push；④未来通知 hook 留一行示例）；DND 状态变量可先用 `pomo` 专注态联动（`pomo` 运行中设 `pill_set_dnd(true)`，测试好语义）；
  - 如何用 `surface 13` 渲染（关键：surface 13 位于窗口内，参照 G3 的 `panel_frame`/`set_window`/`set_surface` 流程：当 pill 活跃（当前非 Idle 或正在收起/hover）时，把 surface 13 几何 `set_surface(13, px, py, cur_w, cur_h, r, 1)` 设在 bar 上方居中，主窗口若高度不够要在 `panel_frame` 之外按 pill 高度扩窗或放在 bar 上方预留空间——**给出最简不破坏现有 bar 几何/宽度的方案**：例如独立悬浮小胶囊使用现有窗口在顶部/底部上方扩窗方式容易和 bar 弹簧冲突；推荐**先以独立小窗口/或主窗口 surface 13 悬浮在 bar 上方**？为避免复杂冲突，给出具体一个推荐落地方案，比如像 Home 面板那样放进现有 `panel_frame` 空间或直接复用 `surface 11`? 不，surface 11 被面板占用；请读 `main.blood` 的 `set_window` 调用与 G3 逻辑后给一个**不与面板开关冲突**的最稳方案（例如：仅当 `panel_id == 0` 时 Pill 在 bar 正上方居中浮出、窗口向上扩展 `cur_h + 16` DIP，面板打开时收起让位——逻辑清晰好写也好看！），把精确 Blood 片段写进契约供 integrator 直接贴）；
  - `hover` 判定（指针进入当前 pill 矩形 `pill_set_hover`）、点击执行 `click_action`、菜单开关项（建议在 Hub 的「安全与任务栏」之外，用顶级菜单或 Bar 菜单命令？契约给 cmd `313` 建议让 integrator 放顶级菜单「中央胶囊 开/关」勾选，不进「面板与工具」）。
- commit 仅 `src/panel_pill.blood`，worker_done 简明回报。目标 40 分钟。
