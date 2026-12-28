# CONTRACT — G3：面板开/合弹簧动画 + Bar 岛 hover 抬升（owner: omp）

> 子工作树：`g3-panel-spring`（基于 main@37268a0）。单写者文件：`src/main.blood`、`src/layout.blood`、
> `win/comp_host.cpp`、`win/native.h`、`src/bridge.blood`（非必要不动）、新建 `tools/verify-panel-motion.py`、
> 新建 `docs/verify/m2/panel-spring-*.png`。**不碰** `src/panel_*.blood`、`package.blood`、`src/panel_home.blood`、
> 其它 worker 的新文件。`docs/verify/m2/` 目录如不存在就创建。

## 1. 目标（Smooth 对标：面板从 bar 锚点弹簧展开，不是突然出现；弹簧可打断）

现状（main.blood）：
- 面板状态：`panel_id`（0 关；1 start / 2 quick / 3 clipboard / 4 timer / 5 settings / 6 shot / 7 media / 8 home / 9 ai）、`panel_w`、`panel_h`（~1165-1172）。
- 每帧（~2559-2600）：`let pf = tidebar.layout.panel_frame(sp, arr, padx, pady, pos_flag, panel_id != 0, panel_w, panel_h, arr.bar_w * 0.5)`；随后 `set_window(win_w, win_h, ...)`、`set_surface(11, prect.x, prect.y, prect.w, prect.h, 18.0, 1)`；draw_frame 画 surf 11 的 hairline 与面板内容（~835-841，以及 2741-2790 各 `panel_*.draw(pf.rect.x, pf.rect.y, ...)`）。关闭时 `panel_id = 0` 立即恢复 bar。
- 已有弹簧：`tidebar.physics.step_zeta/step2_zeta`、`feel_period_of/feel_zeta_of(preset_id, motion_mode, speed_mode, reduced)`、`--no-anim`/`reduced`（`tidebar.bridge.Win.animations_enabled()`）。`frame_dt_ms()` 每帧 dt；事件循环有 `repaint` 与 settle 判断（`tidebar.physics.settled`）控制 16ms/120ms 等待。

要求（行为契约）：
1. **打开动画**：任一面板打开时，面板玻璃（surface 11）从 bar 锚点（底部停靠=下边缘、顶部停靠=上边缘，水平居中于 bar 中心）以弹簧展开到最终 `panel_w × panel_h`：
   - 用 `tidebar.physics`（步进引擎）+ `feel_period_of/feel_zeta_of`（受 Springy/Calm、速度档、reduced-motion/--no-anim 控制）；reduced 时无过冲（可直接直达或极短淡入，文档说明）。
   - 视觉上必须能感知「从 bar 处生长」：建议面板几何（x/y/w/h 或其中 y/h 与轻微 scale）由弹簧驱动；内容仍由现有 `panel_*.draw(pf.rect.x, pf.rect.y, ...)` 画在最终尺寸/位置（随 surface 裁剪逐帧露出），或你选更优方案（若需 transform/alpha，优先在 main.blood/comp_host 最小改动实现，不得改面板模块）。
   - 允许轻微过冲（Smooth 风格），最终精确落在 `panel_frame` 原几何（验收：动画结束后窗口/面板矩形与修改前完全一致）。
2. **关闭动画**：`panel_id` 置 0 时面板弹簧收回 bar（或快速反向收回）后再隐藏；收回期间点击/键盘不应误触发已关闭面板操作（输入语义保持正确）。切换面板（A→B）时从当前几何平滑重定向（可打断），不闪回。
3. **可打断 / 不卡顿**：动画中收到输入立即重定向（`step_zeta` 天然支持）；动画期间事件循环不得忙等（保持 16ms 帧，settle 后恢复 120ms；空闲 CPU 门禁不回归）；`--no-anim`/reduced 下立即完成。
4. **命中与输入不变**：所有 panel 的 hit/click 逻辑仍使用最终面板矩形（`panel_frame`，而非动画中间值），保证动画刚开始点击也落在正确位置；面板关闭后恢复原有 bar 交互（不触发预设循环等既有语义）。
5. **Bar 岛 hover 抬升**（Smooth 的「bar 在指针附近最饱满/岛抬升」）：给 bar 的玻璃岛（apps/clock/desk/sys）做克制的 hover 抬升/放大弹簧反馈（例如离指针越近向上抬升 1–3 DIP + 轻微 scale 或高度 +2–4 DIP，带阻尼回弹；仍用现有 hover 弹簧体系与 motion feel）。注意 ENGINEERING-NOTES §4：soft shadow 会被 `SetWindowRgn` 裁剪，抬升必须留在窗口/区域预算内（可适当加高 pill 区域或只改动表面几何，不改 `SetWindowRgn` 语义导致点击穿透回归）。必须不破坏：hover preview（A-06）、拖拽重排（A-05）、自动隐藏（A-09）、右键菜单、Alt+Tab overlay（`switcher_run` 独立路径）。
6. 不改任何 `panel_*.blood` 模块；不改 `package.blood`（不要新增 TU；g3 不改 `win/tray_host.cpp` 等）。
7. `layout.blood` 的 `panel_frame` 等纯函数若新增纯逻辑（如锚点插值），加 `test` 单测。

## 2. 必须交付的证据

- `blood check` ok；`blood test` 全绿（基线 345；新增测试计入）；`blood build -o dist/tidebar.exe` OK（先 `taskkill //F //IM tidebar.exe`）。
- 既有实机回归：`python tools/verify-panels.py`（基线 37/37）、`python tools/verify-taskbar.py`（基线 14/14）；如时间允许加 `verify-a06.py`、`verify-a09` 相关（可跑 `tools/verify-x02.py`）。
- 新增 `tools/verify-panel-motion.py`：真实 `dist/tidebar.exe` + dummy 窗口，自动打开面板（参考 `verify-panels.py` 的菜单打开/检测方式）：
  - 采样窗口 rect（`GetWindowRect`）与截图（0/30/90/180/450 ms 级别）：证明打开过程中存在中间几何（非瞬间到位），最终几何 == 关闭前的静态预期；关闭亦然；`--no-anim` 时直接到位。
  - 覆盖至少 2 个面板（建议 quick 400×468、home 640×440——注意 Home 面板 W/H 之后会由另一切片改为新尺寸，脚本尺寸尽量从运行态/配置推导或容忍）。
  - 截图保存 `docs/verify/m2/panel-spring-open-<ms>.png`、`panel-spring-closed.png` 等；日志 `docs/verify/m2/verify-panel-motion.log`。
  - 断言稳定（容忍 ±1px/±1帧抖动，测试完清理 dummy 与 tidebar 进程）。
- 在 `CONTRACT-G3.md` 末尾补「实现契约」：新增状态变量、布局/渲染改动点（file:line）、对后续集成（Home 新 API 接线、tray 岛、motion 内核）的影响与注意点；`status/omp-g3.md` 记录里程碑与最终摘要；子工作树分支上 commit。

## 3. 约束提醒

- 单写者：`src/main.blood` 本波只有你写；Home 面板新 API、托盘、motion 内核都在别的子工作树，不会与你冲突；集成阶段由你（或指定 integrator）在合并后接线。
- 保持 `main.blood` 现有代码风格（`let`、`while`、`priv fn`、`needs { ... }`）；不要顺手重构无关代码。
- 注意主工作树文档 `.collab/wave2/` 是共享路径，用绝对路径写你的 `status/omp-g3.md` 和本契约末尾。
