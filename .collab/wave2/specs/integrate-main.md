你是 Tidebar Wave 2.5 的 **integrator**（Claude Code，独立子工作树 `wave2-integrate`，由 Orca 基于最新 `main` 创建）。你的任务：把已经合并进 `main` 的三批新成果——G4 Home 新 API（`src/panel_home.blood`，600×560）、UIA 托盘宿主（`win/tray_host.cpp` + `src/tray.blood` + `tidebar.bridge_tray.Native`）、C-04 通知中心（`win/notify_host.cpp` + `src/notify.blood` + `src/panel_notify.blood` + `tidebar.bridge_notify.Native`）——接线到 `main.blood` 与 `win/comp_host.cpp`，完成全量验证、实机截图与文档收尾。协调者（lead）在完成后合并你的分支到 main。

**注意**：G3（面板弹簧动画）切片未完成、**不在本次集成基线里**——你的基线面板逻辑是原版的静态 `panel_frame` 弹窗（直接出现）。不要去找/合并 `TryWorld2026/g3-panel-spring` 分支（它仍在原 worker 处修复）。motion/pill 模块已在 `src/motion.blood`、`src/pill.blood`（已单测，未接线）。

## 0. 基线检查
先 `git log -1 --oneline` 确认基于最新 main（含 `86f8862`（G4 merge）、`e3f69ce`（motion merge）、`efe92a9`（tray/notify merge），HEAD 不应早于 `efe92a9`）。若不是，执行 `git reset --hard efe92a9`（之后自己的提交不受影响——你是在开始工作前检查）。`git status` 应干净。
先跑一次 `blood check`（ok）确认工具链可用。

## 1. 必读（按顺序）
1. `E:/CodingXM/Tidebar/.collab/wave2/CONTRACT-INTEGRATION.md`（主任务书 + 质量门槛 §2）。
2. `E:/CodingXM/Tidebar/.collab/wave2/CONTRACT-HOME.md` 末尾「最终集成契约」（§A 尺寸、§B API、§C id 表、§D main.blood 接线片段与事件循环变量名提示、§F 布局取舍）。
3. `E:/CodingXM/Tidebar/.collab/wave2/CONTRACT-TRAY.md` §5（`tb_tray_*` 精确签名与语义、`tidebar.tray` 纯 API、§5.4 接入建议：冷 refresh 0.8s 只在打开时调一次、invoke 前先隐藏弹层、`display_name/label` 截断）。
4. `E:/CodingXM/Tidebar/.collab/wave2/CONTRACT-NOTIFY.md` §5（notify 接线步骤：cmd 291、panel_id 11、status 缓存、items/order 映射、点击/清除后重 poll、300 授权三态轮询流程）+ `src/panel_notify.blood`（看精确 `draw`/`hit`/`click` 签名）。
5. 代码：`src/main.blood`（`grep panel_id` / `grep panel_home` / 打开命令 `cmd == 280..289` / 点击 `panel_id == 8` 原分支 / 绘制 `panel_id == ...` 分支 / 主循环局部变量 `mins`、`mono_ms`、`tm`、`pm`、`today_day`、`cl_hist`、`home_board`、`p`、`pf`、`pf_ev`、`in_panel`）、`src/tray.blood`、`src/panel_tray`（尚无此文件——你可以新建 `src/panel_tray.blood`）、`src/tray_host_bridge.blood`、`src/panel_notify.blood`、`src/notify_bridge.blood`、`win/comp_host.cpp`（~2049-2061 `面板与工具` 子菜单 AppendMenuW 280..289）、`tools/verify-panels.py`（全文读懂它的菜单自动化、窗口尺寸断言、截图与清理逻辑）。

## 2. 接线任务（按顺序；每接完一个跑 `blood check` 确认编译绿）

### T1 · Home 新 API（panel_id = 8）
- 状态变量（放在 `home_board` 附近）：`let home_state = tidebar.panel_home.state_new()`（跨开合保留）。
- 数据 helper（建议加一个 `priv fn home_timer_label(tm, pm, mono_ms) -> str` 与 `priv fn home_clips_vec(cl_hist, mins) -> Vec<tidebar.panel_home.HomeClip>` 或直接在调用处写）：`timer_label` 运行中（`tidebar.timer.timer_running(tm, mono_ms)` 或看 timer.blood 的 `status`/running 判断函数，grep `pub fn.*running`）取 `tidebar.timer.timer_remaining_text(tm, mono_ms)`；若 pomo 在运行取 `pomo_remaining_text(pm, mono_ms)`（看 panel_timer.blood 里已有怎么显示 tm/pm 标签，复用同样逻辑最一致）；`events` 传空 `Vec.new()`。
- 打开 `cmd == 288`：现有已设 `panel_w = panel_home.W; panel_h = panel_home.H`（自动 600×560），保持其它重置/模式代码，可选 `set_key_mode(0)`。
- 绘制（原 `tidebar.panel_home.draw(pf.rect.x, pf.rect.y, p, home_board, today_day, "", "", 0)` 处）：替换为 `tidebar.panel_home.home_draw(pf.rect.x, pf.rect.y, p, home_state, home_board, today_day, mins, home_timer_label, home_clips, home_events)`（注意 `mins` 在 main.blood 循环内是否每帧更新——grep `mins =` 确认来源，若为 `Win.local_minutes()` 或派生变量确保传当前本地分钟）。
- 点击（原 `panel_id == 8` 分支，~2127）：`let hid = tidebar.panel_home.home_hit(home_state, ev.x - pf_ev.rect.x, ev.y - pf_ev.rect.y)` → `home_click(hid, mut home_state, mut home_board, today_day, hc, he)`（注意 `home_click` 的 `mut state` 语义与返回：契约说明状态改动直接返回 0，宿主动作返回 id 本身）。处理：
  - `300..302`：`let _ = tidebar.bridge_media.Native.control(tidebar.panel_home.music_cmd_for_id(act))`
  - `401`/`402`：`let _ = tidebar.panel_timer.click_preset(1/2, mut tm, mono_ms)`（先看 `panel_timer.click_preset` 返回类型再决定是否要 `let _ =`）；`403`：`tidebar.timer.pomo_start(mut pm, mono_ms)`
  - `400`：切到计时器面板（`panel_id = 4; panel_w = tidebar.panel_timer.W; panel_h = tidebar.panel_timer.H`）或保持——选「切换面板到计时器」更贴心（Smooth 点击 timer 芯片打开计时器）；也可保持 no-op，写明取舍。
  - `450`：打开设置面板（`panel_id = 5; panel_w = tidebar.panel_settings.W; panel_h = tidebar.panel_settings.H`）
  - `600..603`：若 `ri < hc.len()` 则 `let raw = std.bytes.of_str(hc[ri.to_u64()].text)` + `let _ = tidebar.bridge_clip.Native.write_text(raw.view_of())`
  - 最后 `repaint = true`。
- 单测/辅助：需要时在 `src/panel_home.blood` 补小 helper 也可以（但优先不改已验收的 Home 模块）。
- `tools/verify-panels.py`：把 Home 的期望改 `("主页", "home", 600.0, 560.0)`（窗口尺寸公式按脚本现有计算更新；脚本若有写死 640/440 的一并更新）。跑 `python tools/verify-panels.py` 确认通过后再继续（此时只有 Home 尺寸变了）。

### T2 · 托盘面板（panel_id = 10，cmd 290，新建 `src/panel_tray.blood`）
要求：做一个精致、诚实的「系统托盘」面板模块（Smooth 玻璃风格），数据由宿主传入，不在 `draw` 里调 `refresh()`：
- `pub const W/H` 默认（如 `W = 320.0`、`H` 动态或固定 `360` 高度适配网格）。由于 `tidebar.tray.layout_for(n)` 是动态尺寸（16 图标 288×320；17 图标 272×368），最简单：**main.blood 在打开时根据 refresh 到的 n 用 `tidebar.tray.layout_for(max(n,1))` 计算 `panel_w/panel_h`**；面板绘制按 `(px, py, p, layout, names, kinds, order, sel, hover)` 自适应 `layout.w/layout.h`。
- `src/panel_tray.blood`（namespace `tidebar.panel_tray`）：
  - `draw(px, py, p, l: tidebar.tray.Layout, names: Vec<str>, kinds: Vec<i32>, order: Vec<i32>, sel: i32, hover: i32, avail: bool)`：顶部标题「系统托盘」+ 数量小字 + 右上关闭按钮（id 210）；网格用 `tidebar.tray.cell_rect(l, slot)`（每个 cell 60/56 DIP）：悬停/选中圆角底 + 首字母/首字符圆标（用 `tidebar.draw.circle` 或 `rr` + `draw.label` 居中字符，来自 `tidebar.tray.truncate_name(display_name(name), 1)` 或首字符）+ 下方/右侧名称标签（`tidebar.tray.label`）；无图标/不可用空态（居中柔和提示「系统托盘暂不可用」或「未发现托盘图标」）；底部一行提示 `点击图标激活 · Esc 关闭`。
  - `hit(l: tidebar.tray.Layout, n: i32, x: f32, y: f32) -> i32`：返回 cell 索引（0..n-1），或按钮 id（210 关闭；其它元素 -1）。
  - 测试 ≥ 6 条 `test "panel_tray ..."`：布局内几何、hit 边界、空态分支、标签截断。
  - 你可以在 `panel_tray.blood` 里设计简洁签名（宿主组装 names/kinds/order 传入；绘制用 `tidebar.tray` 的 API），写进契约。
- `main.blood` 打开 `cmd == 290`：
  - `tidebar.bridge_tray.Native.avail()`；`let tn = tidebar.bridge_tray.Native.refresh()`（打开动作里同步调用一次，0.8s 可接受；只在这里调，绝不在 draw/每帧调）；收集 `tr_names: Vec<str>`、`tr_kinds: Vec<i32>`（`name(i, mut buf1024)` 按返回长度 view_range 取 UTF-8；buffer 每次循环新建）；`tr_order = tidebar.tray.group_order(tr_kinds)`；`tr_sel = 0`；`let trl = tidebar.tray.layout_for(if tn > 0 { tn } else { 4 })`；`panel_w = trl.w`；`panel_h = trl.h`（`panel_id = 10` 绘制分支按 `panel_w/h` 与 `tray.layout_for(len)` 保持一致——简单做法：把 `trl` 的 `w/h` 存进 `panel_w/panel_h` 并在 draw/hit 都用 `panel_w` 对应的 layout，或用固定 `W/H` 常量简化：`panel_tray` 定义固定 `W=300 H=360`、固定 4 列最多 16 格 + 溢出提示，更简单！**推荐固定尺寸 W=300、H 按固定行数（如 4 行 16 格 → 约 320）**，这样与 G3 静态框架、`verify-panels` 尺寸断言完全兼容）。
  - 即：**固定面板尺寸**（如 `W=300, H=324`），最多显示 16 个 cell（4×4），超出显示「还有 N 个」提示；`tray.blood` 的 `cell_rect` 可按固定 `Layout` 调用或模块内自己算 4 列网格。写 ≥6 单测。
- 点击 `panel_id == 10`：`hit` → 若是关闭 210 → `panel_id = 0`；若是 cell `s`（< `tr_order.len()`）→ `let idx = tr_order[s.to_u64()]` → **先 `panel_id = 0` 关闭面板（避免抢焦点）**，再 `let _ = tidebar.bridge_tray.Native.invoke(idx)`，`repaint = true`。
- 菜单：`win/comp_host.cpp` 在 `AppendMenuW(mpn, MF_STRING, 289, ...)` 之后加 `AppendMenuW(mpn, MF_STRING, 290, L"系统托盘");`；`main.blood` cmd 分发加 `else if cmd == 290`（在 `cmd == 289` 之后、`cmd == 160` 之前）。

### T2b · 通知中心面板（panel_id = 11，cmd 291）
严格按 `CONTRACT-NOTIFY.md` §5（含显示顺序 `nt_order` 与 `slot → idx` 重映射、清除后重 poll、`300` 授权 pending 状态机）。要点：
- `panel_w = tidebar.panel_notify.W; panel_h = tidebar.panel_notify.H`（460×500）；`panel_id = 11`；打开时 `nt_status = bridge_notify.Native.status()` + `poll()` 一次并重读 items/order。
- 菜单 `comp_host.cpp` 加 `AppendMenuW(mpn, MF_STRING, 291, L"通知中心");`（`291` 紧跟 `290`）；`main.blood` cmd 291。
- `nt_hover`：用 `-1` 即可（面板已支持无 hover 绘制），或计算指针相对面板坐标的 hit id（简单起见 `-1`，也可后续补）。
- `nt_req_pending` 授权轮询：在 main 事件循环里若 `nt_req_pending` 且距上次轮询 ≥250ms，调 `request_access()`，非 0 则清 pending、重读 `status()`，若 `status==1` 重新 `poll()`+重读 items。禁止在 draw 里调用。
- 清除 `clear_one`/`clear_all` 后重新 `poll()`+重读 `nt_items`/`nt_order` 并 `nt_sel`/`nt_scroll` clamp（用 `tidebar.notify` 的 clamp 函数，看 `src/notify.blood`）。
- 注意 `notify_host.cpp` 首次 poll ~420ms：放在打开动作里同步调用（面板打开后约半秒内出现内容，用户可接受；记录已知限制）。不要加进每帧绘制。

### T3 · `tools/verify-panels.py` 与新增 `tools/verify-wave2-panels.py`（实机门禁）
1. 更新 `tools/verify-panels.py`：
   - `ITEMS` 加 `"系统托盘"` 与 `"通知中心"`（顺序与 `comp_host` 菜单追加顺序一致）；`PANELS` 表加托盘 `(tag "tray", W, H)` 与通知 `(tag "notify", 460.0, 500.0)`；Home 尺寸改 `(600.0, 560.0)`。
   - 若脚本 `ITEMS` 断言数量（9 → 11）与关闭方式（Esc/点击 bar）兼容新面板（`set_key_mode(0)` 的托盘/通知面板可能靠点 bar 或 Esc 关闭——看脚本关闭每面板的逻辑，保证全部面板打开后都能干净关闭并恢复到基线 bar 尺寸）。
   - 托盘 refresh 会让打开 `系统托盘` 菜单项后约 1s 才扩窗：确认脚本等待窗口尺寸稳定的超时足够（必要时为托盘加额外等待/轮询）。
2. 新建 `tools/verify-wave2-panels.py`（可 import `verify-panels.py` 或 `verify-x02.py` 的辅助模块，风格与现有脚本一致）做针对性实机验证，输出 PASS/FAIL 计数（目标 ≥ 12 项）并保存截图到 `docs/verify/m2/`：
   - Home 打开尺寸 600×560 窗口匹配；
   - Home 分段标签点击切换：点击「剪贴板」标签（panel-local 坐标按契约常量/几何算：读 `src/panel_home.blood` 的 TAB/几何常量，把 panel 内坐标 + `pf.rect.x/y` 换算成屏幕坐标 post mouse；方法参考现有 verify 脚本如何给面板内按钮发点击——学习 `verify-panels.py` 里 quick tile / timer 的点击实现）→ 截图 `home-clips.png` 且面板仍在/尺寸不变；再切回「待办」→ 截图 `home-todos.png`；
   - Home 齿轮或 chip 点击不崩溃（可选）；
   - 托盘菜单项打开托盘面板（等待 refresh 完成）→ 窗口尺寸匹配、非空内容/空态绘制 → 截图 `tray-panel.png` → Esc/点击 bar 关闭；
   - 通知中心打开（本机 status=Allowed，应有通知列表或空态）→ 窗口尺寸 460×500 匹配、内容非空 → 截图 `notify-panel.png` → Esc 关闭恢复 bar；
   - 全部结束后 `tidebar` 干净退出，dummy 清理。
   - 将结果日志写 `docs/verify/m2/verify-wave2-panels.log`（脚本 stdout tee 到日志或直接写）。

## 3. 全量验证与门禁（GUI 独占：你是本机唯一跑 Tidebar GUI 验证的人；G3 在自己子工作树跑它自己的，结束前互不影响，但若偶发冲突重跑一次即可）

1. `taskkill //F //IM tidebar.exe` → `blood check` → `blood test`（全绿，记录数字）→ `blood build -o dist/tidebar.exe`。
2. 依次跑（记录每项通过数，FAIL 必须查清；若环境抖动重跑确认）：
   - `python tools/verify-panels.py`
   - `python tools/verify-wave2-panels.py`（新增）
   - `python tools/verify-taskbar.py`
   - `python tools/verify-switcher.py`
   - `python tools/verify-a06.py`
   - `python tools/verify-x02.py`
   - `python tools/verify-sysinfo.py`
   - `python tools/verify-startmenu.py`
   - `python tools/verify-tray.py`
   - `python tools/verify-notify.py`
   - `python tools/tests/m0_gate.py`（18/18；注意它会写 `docs/verify/m0/`、`docs/verify/gate-runs.json`、`docs/verify/m1` 部分日志——这是门禁正常产物，保留并在 PRD-STATUS 允许范围内提交）
   - `python tools/check-license.py`、`python tools/check-prd-coverage.py`

## 4. 文档与截图收尾

- 真实截图整理到 `docs/verify/m2/`（png 要提交；`.log` 不入 git 正常）：至少包含 `home-todos.png`、`home-clips.png`、`tray-panel.png`、`notify-panel.png`（可从 `verify-wave2-panels` 产出的清晰截图拷贝/命名），外加一张最终 bar 全景（如 `docs/verify/m0/liquid-rest.png` 最新版或 m2 新存）。确保截图真实清晰、能看清内容。
- `docs/PRD-STATUS.md`：更新对应行备注（保持 50 行结构、状态值合法；`已完成` 仅允许原本就已完成且有门禁的，别新造；`C-04` 由 `Spike 待定` 改 `进行中`，代码位置/测试脚本/截图路径填新文件与截图，`docs/verify/m2/...png` 存在非空；D-03、X-09、C-06、C-01、A-01/A-02 备注更新事实）。改完跑 `python tools/check-prd-coverage.py` 确认 PASS。
- `docs/SMOOTH-PARITY.md` 末尾追加「Wave 2 集成记录（2026-12-28/29）」小节：四路合并 commit、接线点、验证门禁数字、截图清单、遗留（G3 未合并待并入；motion/pill 模块已单测待 UI 接线；托盘 UIA 冷刷新延迟、无右键/位图；通知 clear/授权弹窗未实机、行点击打开应用为 no-op）。
- 不要大改 README（协调者处理）。
- 写 `E:/CodingXM/Tidebar/.collab/wave2/status/integrator.md`（绝对路径，共享路径可写），并在 `E:/CodingXM/Tidebar/.collab/wave2/CONTRACT-INTEGRATION.md` 末尾追加「集成结果」段。
- 在你自己的子工作树分支 commit（代码 + 新模块 + 更新的脚本 + `docs/verify/m2/*.png` + `docs/PRD-STATUS.md` + `docs/SMOOTH-PARITY.md` + `m0_gate` 正常产物；不提交 `.collab` 内你的临时记录可不提交）。不 push、不合并 main。

## 5. 时间预算与优先级
优先顺序：T1 Home → T2b 通知 → T2 托盘 → T3 门禁/截图 → 文档。每个小步就跑 `blood check` 尽早发现编译问题。遇到问题先自查 5 分钟，卡住就在 `status/integrator.md` 写明并用 `orca orchestration ask --question '...'` 问协调者，同时继续别的项。完成后 `worker_done`（简明汇报：commit hash、各 verify 数字、截图清单、已知限制）。
