# G4 Home 面板重写 — Claude Code 状态

- 工作树：`C:/Users/18225/orca/workspaces/Tidebar/g4-home-panel`，分支 `TryWorld2026/g4-home-panel`，基线 `37268a0`（已确认）。
- 单写者：仅 `src/panel_home.blood`（测试同文件）。共享：本文件 + `CONTRACT-HOME.md` 末尾「最终集成契约」。
- 状态：**已提交（`e188d4d` `feat(home): Smooth-parity home panel (G4)`），契约与状态已更新，准备回报**。

## 最终结果

- 文件：`src/panel_home.blood`（1635 行，唯一改动文件）
- 尺寸：`W = 600.0`，`H = 560.0`（窗口 688 DIP 高，本机 150% 缩放 711 DIP 内可容纳）。
- 验证：
  - `blood test -k panel_home` → **21/21** 通过（`listed=0 picked=21 executed=21 passed=21 failed=0`）
  - `blood check` → **`ok: check`**
  - 全量 `blood test` → **358/358** 通过
- 集成契约：已写入 `E:/CodingXM/Tidebar/.collab/wave2/CONTRACT-HOME.md` 末尾「最终集成契约（G4 Home 面板，Claude Code 交付）」：W/H、新 API 精确签名、HomeState/数据字段、id 表与宿主动作、main.blood 接线片段、`poll()` 约定、兼容层说明、视觉取舍与遗留。

## 实现摘要

- 头部：`greeting_for_min` 五档问候（0–5 深夜好 / 5–11 早上好 / 11–13 中午好 / 13–18 下午好 / 18–24 晚上好）、`clock_label` 31pt bold、`date_line`（`12月28日 周一`）、齿轮 id 450。
- 音乐卡：`home_draw` → `draw_music_card` 每次 `Native.poll()` 一次；状态/标题/歌手/pos/dur；封面占位（首字/♪ + accent 叠层）、进度条+knob、已播/状态/总时长、上一首/播放暂停/下一首圆按钮；空态；map 到 300..302 + `music_cmd_for_id`（prev=4/toggle=2/next=3）。
- 计时芯片：当前计时（`计时中 <label>` / `计时器 · 未在计时`）+ `5 min`（401）/`15 min`（402）/`Focus 25`（403，accent 填充）；`timer_preset_min/focus` 纯映射。
- 分段标签：`剪贴板 N` / `待办 N` / `日程 N`；选中 accent 14% 底 + accent 描边 + p.text；默认 `TAB_TODOS=1`（兼容旧路径），新宿主可设 `TAB_CLIPS`。
- 列表：待办 5 行（`home_todos` + `TODO_ID_BASE` + `todo_toggle` + 到期小字）；剪贴板 4 行（`HomeClip` + `clips_from_history(cl_hist, mins, 4)` + `clip_meta` 中文相对时间）；日程 4 行（`HomeEvent` + `event_from_occ/events_from_occs`）；各有空态/截断。
- 周历条：`cal_title`（`2026年12月`）、`<`/`>` 翻周（500/501，±520 周）、`一..日` 周头、7 天（`cal_week_days` 周一起始）、今天 accent 圆、选中 accent 描边、非当月 dim、今天有日程时小点；`<`/`>` 与日格在 `home_click` 直接改状态（510..516）。
- 今日议程：2 行（左侧 accent 细条 + 时间点 + 标题），空态提示；id 700..701（按 `events.len()` 校验）。
- 底部添加行：`＋ 添加到今天：例如「午餐 13:00」`，id 710。
- 视觉：水平 padding 20，卡片圆角 16 / 行 10 / 芯片 15；p.tile + p.faint hairline；字号层级 31 / 15.5 / 14.5 / 12.5 / 11 / 10 / 9.5；accent 仅用于 Focus 25、主播放键、选中标签、今天、议程细条、进度条、高优先/到期提示与齿轮旁极淡层；所有 rect/中心经测试在面板内。
- 兼容层：旧 `W/H`、`hit`（新待办几何 100..104）、`click`（100..107，返回 1/0 不变）、`draw`（默认状态渲染完整新 Home、空 clips/events、真实媒体 bridge、`Win.local_minutes()`；`media_title/screentime_min` 忽略并写入契约）、旧 helpers 全部保留（`day_sub` 仍 `12/28 周一`）。`blood check` 验证 main.blood 旧调用点可编译。

## 关键决定/坑

- 屏幕适配：本机 1707×1067 @150% ≈ 1138×711 DIP；若取 640×520/600×560 上限，600×560 的窗口高 688 可放；`H` 不宜再大。
- 旧 `draw` 默认待办页是为了让 main 旧接线（只调 `hit/click`）在未接新 API 时仍有可见、可点的列表；新 API 下宿主可自由切换默认 tab。
- 音乐点击通过 `home_click` 返回 id + `music_cmd_for_id`，不在纯函数内调 bridge，保证 21 条单测（含点击状态机）可纯跑；契约已给出宿主 2 行接线。
- 周历 `<`/`>` 按周偏移而非整月偏移：符合 Smooth 截图「当前周 7 天」；标题随锚点日所在年月更新（跨月周按 anchor 所在月，非当月日期 dim）。
- `clips_from_history` 只筛 `KIND_TEXT` 且非空白文本（图片/文件不进 Home 剪贴板页），与契约「最近文本条目」一致。
- 空态下 music 命中区仍返回 300..302（几何固定），宿主 `control` 返回 0 即无害；已在契约注明。
- 未做：列表滚动（固定展示 4–5 行）、clipboard 删除/固定、议程删除、按日事件点（仅今天事件源）、月视图展开、底部添加行输入 UI（仅返回 710）。

## 进度

- 2026-12-28：调研 → 布局/API 定稿 → 重写 `src/panel_home.blood` → 21 测试全绿 + 全仓 `blood check` ok + 全量 358/358 → 补完契约 → commit `e188d4d` → 回报。
