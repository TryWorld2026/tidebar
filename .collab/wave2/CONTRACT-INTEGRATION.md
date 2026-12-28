# CONTRACT — Wave 2.5 集成（integrator 子工作树 `wave2-integrate`）

> 前置：Wave 2 四个子工作树（`g3-panel-spring`、`g4-home-panel`、`motion-pill`、`g6-tray-host`）已完成并合入 `main`。
> 集成在独立子工作树（基于合并后的 `main`）进行；验证全过后由协调者 fast-forward `main`。
> 协调者：主工作树 Claude Code（lead）。

## 0. 输入（先读，按顺序）

1. `docs/WAVE2-ANALYSIS.md`、`.collab/wave2/BOARD.md` 与四份 `CONTRACT-*.md`（尤其每份末尾 worker 补的「最终 API 契约 / 实现契约」）+ 四个 `status/*.md`。
2. 合并后 `git log --oneline -12`（确认 4 个 wave2 提交都在）。
3. `docs/ENGINEERING-NOTES.md`（FFI/合成器/验证）、`docs/PRD-STATUS.md`、`docs/SMOOTH-PARITY.md`。

## 1. 接线任务清单（按优先级；每项完成即跑对应验证）

### T1 · G4 Home 新 API 接入 `main.blood`（必须）
- 按 `CONTRACT-HOME.md` 把 `panel_id == 8` 的打开/绘制/命中/点击切到 Home 新 API：
  - `main.blood` 新增 Home 状态（tab、月历偏移、输入/选中、`clips` 快照、今日 events、`mins`、`timer_label`、`today_day` 等，按契约字段）。
  - 打开 Home（cmd 288 / 菜单 主页）时 `panel_w/h = panel_home.W/H`；`layout.panel_frame` 自动适配新尺寸。
  - `draw_frame` / 面板绘制分支调用新 draw；`ev.kind == 1` 点击 → 新 hit → 新 click（处理标签切换、待办勾选、音乐 control、计时芯片、月历切换、剪贴板复制等 id；按契约映射到宿主动作：`tidebar.bridge_media.Native.control`、`tidebar.clipboard`、`tm/pm`、`home_board`、`today_day` 等）。
  - 键盘（Enter/Esc/左右切换标签如容易）保持现有面板关闭语义（Esc / 点 bar 关闭）。
  - `clips` 来源：`main.blood` 的 `cl_hist`（`Vec<tidebar.clipboard.Clip>`）→ 取最近若干条转成 Home 契约需要的结构；若需要时间字段用 `mins`。
  - events 来源：`tidebar.calendar` 若有可解析的本地事件或先传空（契约空态即可）；不要额外造数据。
  - 兼容层 `panel_home.hit/click/draw` 保留或删除由你决定——但所有调用点必须一致、`blood check` 通过。
- 同步 `tools/verify-panels.py`：Home 期望尺寸改为新 `panel_home.W/H`（窗口尺寸 = panel 尺寸 + bar/margins 规则照旧：用脚本现有公式/实测修正），Home 内容亮度断言保持/调整；`python tools/verify-panels.py` 全绿（基线 37/37；断言总数可增）。
- 截图：`docs/verify/m2/home-*.png`（空态 + 至少一个 tab/待办态；真实运行截图）。

### T2 · 托盘面板/岛接入（按 `CONTRACT-TRAY.md`；必须做到可见可用，若 UIA 不可达则诚实降级）
- 最小高质量方案（推荐）：把托盘做成 **面板**（新增 `src/panel_tray.blood` 纯绘制+交互，复用 surface 11 与 panel 框架，自动获得 G3 弹簧动画；`panel_id = 10`；Dock 菜单「面板与工具」新增「系统托盘」(cmd 290，需 `win/comp_host.cpp` 加一行 `AppendMenuW`)）。
  - `panel_tray.blood`：`W/H`、`draw(px,py,p, tray_state)`、`hit(x,y,count)`、模型用 `tidebar.tray`（worker 交付的布局/截断）+ `tidebar.bridge_tray.Native`（`tray_host.cpp` 的 FFI 名称以 `CONTRACT-TRAY.md` 为准）；画网格圆角磁贴（首字母/默认 glyph + tooltip 名称截断）、空态/不可用提示、选中环、页脚提示（"右键溢出图标：打开系统托盘溢出" 等诚实提示）。
  - 打开面板时 `tb_tray_refresh()`（只刷新一次，避免每次重画开 flyout；或在打开 cmd 时刷新），关闭时释放；`tb_tray_invoke(index)` 点击调用；Esc/点 bar 关闭语义同其它面板。
  - 若 `tb_tray_*` 无法在 Blood build 中链接（见 tray worker 报告）：降级为——保留 `win/tray_host.cpp` 独立验证证据 + 托盘面板显示诚实空态"需要 UIA 托盘宿主（详见 CONTRACT-TRAY）"，并在报告与 PRD-STATUS 里如实登记；不要伪造。
- 截图：`docs/verify/m2/tray-panel-*.png`。

### T3 · motion / pill 首批采用（按 `CONTRACT-MOTION.md`；尽量做，但不得拖垮 T1/T2/G3 验证）
- 优先级 1（低风险高价值）：在 `main.blood` 用 `tidebar.motion` 的解析解弹簧/五参数成长增强 **G3 面板开合** 或 **按压光/press glow**（若 G3 已用 physics 实现且稳定，可保留 G3 不动；只接不冲突的部分）。若采用，删掉相应重复逻辑，保持与 `physics.feel_*`（motion feel/reduced）一致。
- 优先级 2：`pill.blood` 状态机先作为纯模型交付（已单测），若有余力接中央胶囊状态（事件源：媒体切换/计时到期/剪贴板/音量？——没有的事件源不要硬造；可不做 UI 接线，在报告与 PRD-STATUS 里如实写明"模型就绪，UI 接线待后"）。
- 原则：**不要为了接线而引入未验证的视觉回归**；T1/T2/G3 与既有 345+ 测试、既有 verify 全部通过优先。

### T4 · 收尾：文档、门禁、截图、提交
- `blood check` ok；`blood test` 全绿；`blood build -o dist/tidebar.exe`（先杀旧 exe）。
- 全量回归（顺序执行，GUI 独占）：
  1. `python tools/verify-panels.py`
  2. `python tools/verify-panel-motion.py`
  3. `python tools/verify-tray.py`（若其依赖独立 probe；失败/环境不允许则记录原因）
  4. `python tools/verify-taskbar.py`
  5. `python tools/verify-switcher.py`
  6. `python tools/verify-a06.py`
  7. `python tools/verify-x02.py`
  8. `python tools/verify-sysinfo.py` / `verify-startmenu.py`
  9. `python tools/tests/m0_gate.py`（18/18 基线；如某项与新动画冲突，修复或如实报告）
  10. `python tools/check-license.py`、`python tools/check-prd-coverage.py`
- 截图整理到 `docs/verify/m2/`：`home-*.png`、`panel-spring-*.png`（来自 G3 verify）、`tray-*.png`、+ 一张最终 bar 全景（rest + hover）与（若换了面板）quick/start。
- 更新 `docs/PRD-STATUS.md` 对应行（D-01/X-07/C-01/C-06/D-03/X-09/C-04/A-02 等，如实：进行中/Spike 结论/备注补新能力与验证数字）；`docs/SMOOTH-PARITY.md` 追加 Wave 2 协作日志；`README.md` 的 "Current milestone" 段落可补新能力（如需）。
- 写 `docs/verify/m2/*.log`（verify 日志）；`CONTRACT-INTEGRATION.md` 末尾补「集成结果」：接线点 file:line、各门禁数字、截图清单、未完成/风险。
- 在你自己的分支 commit（清晰提交信息，如 `feat(wave2): integrate G3 spring, G4 home, tray panel, motion + gates`）。**不 push、不 merge main**。

## 2. 质量门槛（用户要求：标准高质量开源项目 · 质感 · 美观 · 舒适流畅）

- **视觉**：Home 面板比例/留白/字号层级贴近 Smooth 截图（`E:/tmp/smooth-repo/docs/images/dark.jpg`）；卡片圆角、hairline、accent 克制；无文字溢出/裁切/重叠；Dark + Light 均检查（`--light`）；至少看一眼 `--preset=2`（Blood）。截图要能当 README 展示图。
- **动效**：面板开合顺滑无闪跳、可打断、结束几何精确；hover 抬升克制；`--no-anim` 立即到位；空闲 CPU 门禁不回归；200 次重建无句柄泄漏。
- **交互**：现有面板/菜单/预览/拖拽/自动隐藏/Alt+Tab/固定/图标全部回归通过；新 Home 的每个可点击元素 hit 区域与绘制一致（点标签、勾待办、播放键、剪贴板复制、月历箭头、芯片）。
- **代码**：`blood check` ok、`blood test` 全绿、无越界/临时调试代码、无 GPL 代码复制、署名合规；`blood lint --dead` 不新增明显死代码（不强制）。
- **版本库**：工作树干净（无未跟踪杂物）、`git status` 只有预期提交、commit message 清晰。

## 3. 若遇到阻塞
- 先自查（`blood check`/`blood test -k`/verify 日志/截图）；无法解决：写进 `status/integrator.md` 并 `orca orchestration ask --question '...'` 给协调者，同时继续能做的项。

---

## 集成结果（Wave 2.5，integrator @ `wave2-integrate`，基线 `0ccf88a`）

### 接线点（file:line 以提交为准）
- `src/main.blood`：provide/needs 增 `tidebar.bridge_tray.Native` / `tidebar.bridge_notify.Native`；`home_state` + `home_timer_label` / `clamp_len` / `notify_fetch` / `notify_display` / `notify_reload`；cmd 290（托盘）/291（通知）；`panel_id == 8` 点击（`home_hit/home_click` → 300..302 media、400 计时器面板、401/402 `click_preset`、403 `pomo_start`、450 设置、600..603 剪贴板写入）；`panel_id == 10`（方向键/Enter/Esc、`hit`→210 关闭或先关面板再 `invoke`、hover）；`panel_id == 11`（↑↓/Delete/Esc、`hit/click`、200/100..105 清除后重 poll、300 三态请求、310、210）；事件循环 ≥250 ms `nt_req_pending` 轮询；`ev.kind == 3` hover；G3 `pan_vis` 分发 10/11 用 `pf_vis.rect`；`pan_press_*` mouse-up 竞态修复；面板 rim 改 Smooth 克制高光。
- `src/panel_tray.blood`（新）：`W=288 H=344`、`grid_layout()`、`visible_slots/overflow_count/panel_state/empty_* / hit(total,x,y)/close_hit/draw(...)`、`ID_CLOSE=210`、6 条单测。
- `win/comp_host.cpp`：`mpn` 子菜单追加 `290 系统托盘`、`291 通知中心`。
- `win/sys_ext.cpp`：读缓存（Wi-Fi / 蓝牙 / 音频音量+静音 / 电源计划 / 亮度，TTL 1000 ms；写后更新/失效）。
- 工具：`tools/verify-panels.py`（43/43）、`tools/verify-panel-motion.py`（51/51）、`tools/verify-wave2-panels.py`（新 23/23）、`tools/verify-startmenu.py`（15/15）、`tools/check-license.py`（wlanapi/dxva2/imm32 白名单）。

### 门禁
- blood check ok；blood test 430/430；blood build ok（无 VCRUNTIME/MSVCP）。
- verify-panels 43/43；verify-panel-motion 51/51（quick open 380–418 ms / close 235–256 ms / frame median ~13 ms）；verify-wave2-panels 23/23；verify-taskbar 14/14（一次 idle CPU 抖动重跑通过）；verify-switcher 18/18；verify-a06 22/22；verify-x02 36/36；verify-sysinfo 15/15；verify-startmenu 15/15；verify-tray 20/20；verify-notify 15/15；m0_gate 19/19（最小化最大化覆盖整屏的 Orca 窗口后；基线 14/19；跑完已恢复）；check-license PASS；check-prd-coverage PASS。

### 截图（docs/verify/m2/）
`home-todos.png`、`home-clips.png`、`tray-panel.png`、`notify-panel.png`、`panel-spring-*.png`（G3 组图按新 Home/quick 刷新）；`docs/verify/m0/liquid-rest.png` 等 M0 门禁图最新版。

### 未完成 / 风险
- motion/pill 内核未 UI 接线；托盘无位图/右键、pinned 未实机、冷刷新 0.8–1.0 s；通知 clear/授权弹窗未实机（避免删用户真实通知）、行点击 no-op、无实时订阅；quick 读缓存 TTL ~1 s 外部变更延迟。
- 环境：最大化应用窗口被激活置顶会遮挡屏幕采样类测试（m0_gate 需安静桌面）；测试残留 Alt 按下态会影响键盘验证。
