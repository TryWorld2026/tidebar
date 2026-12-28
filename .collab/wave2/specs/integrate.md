你是 Tidebar Wave 2.5 的 **integrator**（Claude Code，沿用你的 `g4-home-panel` 工作树与分支 `TryWorld2026/g4-home-panel`，其 HEAD 为你的 G4 Home 提交 `e188d4d`）。你的任务：把另外三个子工作树的成果合并进来，按契约接线到 `main.blood`/`comp_host.cpp`，实机构建验证、截图，并把文档与 PRD 状态收尾。协调者（lead）在完成后审查并合并到 main。

## 0. 基线/合并步骤（先做）

工作树：`C:/Users/18225/orca/workspaces/Tidebar/g4-home-panel`（branch `TryWorld2026/g4-home-panel`）。
将以下分支 merge 进来（都基于 `37268a0`，文件互不重叠，理论上无冲突；如冲突按语义合并并记录）：

```
git merge --no-ff TryWorld2026/g3-panel-spring     # omp：G3 面板弹簧 + 岛抬升（src/main.blood, src/layout.blood, win/comp_host.cpp, win/native.h, src/bridge.blood, tools/verify-panel-motion.py, docs/verify/m2/panel-spring-*.png）
git merge --no-ff TryWorld2026/motion-pill          # 2627ce5：src/motion.blood, src/pill.blood（纯模块，未接线）
git merge --no-ff TryWorld2026/g6-tray-host         # da3edb1 托盘 + e9cacfd 通知中心（win/tray_host.cpp, win/notify_host.cpp, package.blood, src/tray*.blood, src/notify*.blood, src/panel_notify.blood, tools/*, docs/verify/spikes/notify.md）
```

合并后立刻 `blood check`（应 ok）与 `blood test`（应 345+ 新增全绿，约 390+）。然后按下面任务开始接线。

## 1. 必读

- `E:/CodingXM/Tidebar/.collab/wave2/CONTRACT-INTEGRATION.md`（主任务书 + 质量门槛）
- `E:/CodingXM/Tidebar/.collab/wave2/CONTRACT-HOME.md` 末尾「最终集成契约」（§D 有 main.blood 接线片段）
- `E:/CodingXM/Tidebar/.collab/wave2/CONTRACT-G3.md` 末尾「实现契约」（omp 写的改动点/状态；**注意 G3 已改 main.blood 面板绘制/动画与 hover lift，务必在它的基础上改，不要覆盖**）
- `E:/CodingXM/Tidebar/.collab/wave2/CONTRACT-TRAY.md` §5（tray API + 接入建议）、`CONTRACT-NOTIFY.md` §5（通知面板接线步骤/id 表/授权状态机）
- `E:/CodingXM/Tidebar/.collab/wave2/CONTRACT-MOTION.md` 末尾（motion/pill API；可选）
- 合并后的 `src/main.blood`、`src/panel_home.blood`、`src/tray.blood`、`src/panel_notify.blood`、`src/notify.blood`、`src/panel_tray.blood`（若存在）、`win/comp_host.cpp` 菜单段（~2045-2065）、`tools/verify-panels.py`。

## 2. 接线任务

### T1 · Home 新 API（必须，最高优先）
按 `CONTRACT-HOME.md` §D 完整接线 `panel_id == 8`：
- 状态：`home_state = tidebar.panel_home.state_new()`（建议跨开合保留；如需每次重置可在 cmd 288 里重置）；数据用 `clips_from_history(cl_hist, mins, 4)`；`events` 传空 `Vec.new()`（无日历数据源，诚实空态）；`timer_label` 用 `tidebar.timer.timer_remaining_text(tm, mono_ms)` / `pomo_remaining_text(pm, mono_ms)`（运行中才有值，否则 ""）。
- 打开 cmd 288：`panel_w = panel_home.W`、`panel_h = panel_home.H`（600×560），`panel_id = 8`，其余同现有面板打开逻辑（关闭预览/溢出、`set_key_mode(0)`、`repaint`）。
- 绘制分支（原 `main.blood:2753` 附近）：改调 `home_draw(px, py, p, home_state, home_board, today_day, mins, home_timer_label, home_clips, home_events)`（`mins` 用循环内已有的本地分钟变量；看 main.blood 里 `mins` 的来源）。
- 点击分支（原 `main.blood:2127-2134`）：`home_hit` + `home_click`，按契约处理：300..302 → `bridge_media.Native.control(music_cmd_for_id(act))`；400 → 打开计时器面板（或忽略，二选一并写明）；401/402/403 → 按契约启动计时/专注（`panel_timer.click_preset(1/2, mut tm, mono_ms)` / `pomo_start(mut pm, mono_ms)` 或 click_preset(3)；选最稳的方式并在集成结果注明；启动后 `repaint`）；450 → 打开设置面板（`panel_id=5`, `panel_w/h=panel_settings.W/H`）；600..603 → 复制 `clips[act-600].text` 到剪贴板（`std.bytes.of_str` + `bridge_clip.Native.write_text`，参考 panel_clipboard:183-186）；500..516 由 `home_click` 直接改 state 无需宿主；710/700..703 可 no-op（或 710 打开……无输入框，no-op 即可）；无论 `act` 是否 >=0 都 `repaint = true`。
- 确保面板关闭/切换/Esc/点 bar 语义不变；`home_hit` 用 `pf_ev.rect` 相对坐标（与现有 hit 一致）。
- `tools/verify-panels.py`：Home 期望尺寸改 `(600.0, 560.0)`（`PANELS` 表与窗口尺寸断言/公式按脚本逻辑更新）；若脚本有写死 640×440 的地方全部同步。跑通 `python tools/verify-panels.py`。

### T2 · 托盘面板（必须；用面板形式，复用 surface 11 + panel 框架 + G3 弹簧）
- 新建 `src/panel_tray.blood`（若你判断放在别的文件更合适可调整，但保持单文件新模块 + 测试），或直接在 main.blood 用 `tidebar.tray` + `tidebar.bridge_tray.Native` 拉取数据；推荐：cmd 290 打开时在 main.blood 里同步调一次 `bridge_tray.Native.refresh()`（冷 ~0.8s，可接受一次；在打开动作里同步调用，注意先 `repaint` 或直接设状态），然后用 `tray.blood` 的 `layout_for(n)` 设 `panel_w/h`（动态；n=0 时用固定空态尺寸如 360×200），收集 `names/kinds/order`，纯绘制（`panel_tray.draw(px, py, p, names, kinds, order, sel, hover)`）+ `hit` 用 `layout_for(n).cols` 的 cell；点击：`idx = order[slot]` → 先 `panel_id = 0` 关闭面板，再 `bridge_tray.Native.invoke(idx)`（契约建议：先隐藏自己避免抢焦点；invoke 返回后 `repaint`）。`avail()==0 || refresh()==0` 显示诚实空态（"系统托盘暂不可用"/"未发现托盘图标"）。多行 tooltip 用 `tray.display_name/label` 截断。
- 菜单：`win/comp_host.cpp` 的 `面板与工具` 子菜单追加 `AppendMenuW(mpn, MF_STRING, 290, L"系统托盘");`（放在「AI 用量」之后或合适位置）；`main.blood` cmd 分发加 `else if cmd == 290 { ... }`。
- `tools/verify-panels.py`：`ITEMS` / `PANELS` 加「系统托盘」（尺寸动态——脚本按实测或跳过尺寸断言，按脚本结构合理处理：比如给 PANELS 留可选/动态尺寸；确保能打开并检测到面板内容/关闭）。截图 `docs/verify/m2/tray-panel.png`（真实）。

### T2b · 通知中心面板（必须；C-04）
按 `CONTRACT-NOTIFY.md` §5 接线：
- 状态：`nt_status`、`nt_items: Vec<tidebar.notify.NotifyItem>`、`nt_order: Vec<i32>`、`nt_sel`、`nt_scroll`、`nt_hover`、`nt_req_pending`（+时间戳/轮询节流）等；打开 cmd 291：`nt_status = bridge_notify.Native.status()`；`let n = bridge_notify.Native.poll()`（首次 ~0.4s 同步可接受）；按契约读 app/title/body/time_ms 组 `NotifyItem`，`newest_first` 排序；`panel_w/h = panel_notify.W/H`（460×500）；`panel_id = 11`；`set_key_mode(0)`（或 1 若要键盘导航；Esc 通用关闭已生效，建议 0 与其它非输入面板一致）。
- 菜单：`comp_host.cpp` 追加 `AppendMenuW(mpn, MF_STRING, 291, L"通知中心");`；`main.blood` cmd 291 分支。
- 绘制：`panel_notify.draw(pf.rect.x, pf.rect.y, p, nt_status, nt_items, nt_sel, nt_scroll, nt_hover)`（按最终函数签名；hover 可由指针位置 + hit 计算或传 -1）。
- 点击：`panel_notify.hit(...)` + `click(...)` 按契约处理 200/100..105/300/310/210/400..405；clear 后重新 `poll()` 并重读/clamp；300 授权：`request_access()`，若返回 0 设 `nt_req_pending` 并在主循环每 ≥250ms 轮询 `request_access()` 直到非 0，再刷新 status/items（禁止在 draw 里调用）；310 → `open_settings()`。
- `tools/verify-panels.py`：加「通知中心」(460×500) 项并验证能打开/内容像素/关闭；截图 `docs/verify/m2/notify-panel.png`（真实；如内容含用户通知标题，截图可接受——这是本机验证产物；如你想避免暴露可挑空态/权限态截图，但正常应展示列表）。
- 注意：`panel_id` 现用到 11；确认 `draw_frame`/打开/closing 逻辑对所有 panel_id 通用（G3 改造后）。

### T3 · motion / pill 首批采用（可选；时间不够就跳过并如实记录）
- 不要为接线而冒回归风险：G3 的弹簧动画若已稳定用 physics，可保持不动；`motion.blood`/`pill.blood` 作为已交付、已单测的 Wave 3 接入基础（在 PRD-STATUS/README 如实说明）。
- 如有把握，可做最低风险的一种：例如把 `motion.icon_open_hop` 或 `press_glow` 用于现有交互的一小块，必须配 `blood test`/verify 回归与截图证明无回归。否则跳过。

### T4 · 验证、截图、文档、提交（按顺序做完）

1. `blood check` ok；`blood test` 全绿；`blood build -o dist/tidebar.exe`（先 `taskkill //F //IM tidebar.exe`）。
2. 全量回归（每次前先杀旧 tidebar.exe；结果记录/日志存 `docs/verify/m2/`）：
   - `python tools/verify-panels.py`（更新后；记录通过数）
   - `python tools/verify-panel-motion.py`（G3 新增；应通过）
   - `python tools/verify-taskbar.py`（14/14）
   - `python tools/verify-switcher.py`（18/18）
   - `python tools/verify-a06.py`（22/22）
   - `python tools/verify-x02.py`（36/36）
   - `python tools/verify-sysinfo.py`、`python tools/verify-startmenu.py`
   - `python tools/tests/m0_gate.py`（18/18；若某项因新面板/新动画失败，先修再跑）
   - `python tools/check-license.py`、`python tools/check-prd-coverage.py`
   - （独立探针，不改 GUI）`python tools/verify-tray.py`、`python tools/verify-notify.py`
3. 截图（真实运行截屏，不修图）存 `docs/verify/m2/`：
   - `home-default.png`（待办页）、`home-clips.png`（剪贴板页，带内容）、`home-todos.png` 或 `home-cal.png`（至少 2 个 tab 态；用鼠标点击标签切换后截）
   - `tray-panel.png`、`notify-panel.png`
   - 一张最终 bar 图 `bar-rest.png`（可选 `bar-light.png`）、以及（来自 verify-panel-motion）`panel-spring-*.png`
   - 截图存 `docs/verify/m2/`（若 verify-panels 已自动存 m1 截图，把新的存 m2）。
4. 文档：
   - `docs/PRD-STATUS.md` 更新相关行备注（不破坏 `check-prd-coverage.py`）：C-06（Home 600×560 新布局 + 新 API + tests/截图）、D-03/X-09（托盘宿主 + 托盘面板接线；限制）、C-04（从「Spike 待定」改为「进行中」，备注 Spike 结论 Allowed/7 条/未验证 Unspecified 授权 + 面板已接线）、C-01（pill 纯状态机已交付、UI 未接线）、A-01/A-02（面板弹簧开合 + 岛抬升 + tests）。保持状态值合法（未开始/进行中/Spike 待定/已完成/受限交付）；`已完成` 只能给满足门禁条件的项（别乱改 X-01 之外已完成项）。
   - `docs/SMOOTH-PARITY.md` 追加「Wave 2 协作日志」小节（各方交付、commit、验证数字、集成结果、已知遗留）。
   - 不要大改 README（协调者会做最终 README/Showcase）。
   - `E:/CodingXM/Tidebar/.collab/wave2/CONTRACT-INTEGRATION.md` 末尾补「集成结果」：接线点 file:line、门禁数字、截图清单、未完成/风险；`E:/CodingXM/Tidebar/.collab/wave2/status/integrator.md` 记录进度。
5. 提交：在 `g4-home-panel` 工作树分支 commit（含 merge commits + 接线 commit；message 如 `feat(wave2): integrate G3 spring, G4 home, tray + notify panels, gate updates`）。**不 push、不 merge main**。确认工作树干净（无未跟踪杂物；docs/verify/m2 的日志 `.log` 被 gitignore 可忽略，但截图 png 与脚本需提交）。
6. 最终回复（简明）：merge 结果、接线点、各门禁数字、截图路径、已知限制/未完成项。

## 3. 重要提醒

- G3 已修改 `main.blood` 的面板绘制/动画窗口与 hover 抬升：在它之上接线 Home/tray/notify 时，面板绘制分支（`if pf.active { ... }` 与 27xx 处 `if panel_id == ...`）要按 G3 改后的结构插入；打开 cmd 分支（280..289 之后加 290/291）；点击分发（`panel_id == 8` 原分支替换 Home 新 API；新增 `panel_id == 10/11`）。
- 任何一步的失败都是结果：先修再继续；修不动就在 status 写清楚并用 ask 问协调者，同时推进其它项。
- 时间预算：优先 T1 → T2b → T2 → T4 门禁/截图/文档；T3 可选。
- 质量门槛详见 `CONTRACT-INTEGRATION.md` §2（视觉/动效/交互/代码/版本库）。
