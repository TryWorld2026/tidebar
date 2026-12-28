# S4 — 中央液态胶囊 UI 模块 (panel_pill.blood)

状态：**已完成，待 integrator 接线**（契约已给出完整可粘贴补丁，且已在隔离副本上实测补丁后 blood check ok）

- 基线：`7886c88`
- 交付文件：`src/panel_pill.blood`（新建，namespace `tidebar.panel_pill`，含 25 条单测）
- 契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-S4-PILL.md`
- 验证：
  - `blood check` → ok
  - `blood test -k panel_pill` → 25/25
  - 全量 `blood test` → 507/507（482 + 25 新增）
  - 把契约里 main/bridge/comp_host 的全部补丁贴到仓库外的隔离副本上再跑 `blood check` → ok（契约片段类型/语法已实测）

## 模块内容速览
- 几何：`BASE_W=196, BASE_H=48, CARD_W=380`；`card_h`：Idle 96 / Music 150 / Volume 110 / Timer 130 / Clipboard 128 / Code 132 / Notification 122；`current_radius = min(h/2, 22)`；`is_capsule = w<240 && h<64`。
- 视图模型：`target_size` / `target_size_h` / `latched_card_h`（收起沿用上次卡片高度防跳变）/ `should_show` / `progress_ratio` / `placement`（窗口向上扩 `cur_h+12`，顶栏自动挂下）/ `surface_rect`。
- 绘制：`draw(x,y,w,h,p,pill,mins,accent_override)` / `draw_state(..., media_playing)`；胶囊态 + 7 种卡片态（Music 封面占位+进度+⏮/⏸/⏭、Timer 环+28pt 倒计时+`+5 分`/`跳过`、Volume 32pt%+胶囊条、Clipboard 2 行预览+`N 字`+accent 复制、Code 32pt 间距码+复制验证码、Notification 铃铛圆标+2 行+×、Idle 时钟详情）；统一右上 ×、`+N` 队列徽标、底部剩余时间线；所有形状/文字中心 clamp 在 surface 内。
- 交互：`hit(x,y,w,h,p)`（与 draw 共用同一套纯几何函数）+ `click_action(id, mut p)`（ACT_NONE=0 / OPEN_HOME=1 / COPY_TEXT=2 / MEDIA_TOGGLE=3 / MEDIA_PREV=4 / MEDIA_NEXT=5 / DISMISS=6（本地已 pill_dismiss）/ TIMER_PLUS5=7）。
- 编号：surface 13；菜单 `cmd=313`「中央液态胶囊」（契约给了 main + bridge + comp_host 三处补丁）；无新 extern service / 无新 panel_id。

## 契约要点（给 integrator）
- main.blood 7 处改动：状态变量（~1344）、tick+事件源（1375-1380 替换）、事件帧 eff_ox/eff_py 纳入 pill 帧（1502-1503）、点击首分支（1513）+ 2137 面板块守卫、hover 进入/离开（1685/1758）、pill 帧/f_draw 覆盖/surface13/draw（3050/3063/3108/3310）、菜单 313 + set_menu_state 勾选。
- 事件源：计时器/番茄钟完成→Timer 卡 `00:00`+说明；媒体标题变化（每 800ms poll，首个样本只做基线）→Music 卡；剪贴板可选默认关；DND 跟随 `pm.running`；通知 hook 留示例。
- 常用：`draw_state(..., tidebar.media.is_playing(status))`。

## 备注 / 未决
- 未改任何共享文件；未 push/merge；未运行 GUI/exe。
- 常显极简胶囊（PRD 平时状态）为契约 §4 的可选 2 行改法，默认按事件驱动（最稳，与任务建议一致）。
- 菜单勾选状态需要 integrator 给 `set_menu_state` 增加第 24 参（契约已给逐行补丁）。
