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

---

## 实现契约（G3，omp，子工作树 `g3-panel-spring`，基于 main@37268a0）

### 1. 改动点（file:line）

- `src/layout.blood`
  - L246-290 岛 hover 抬升纯函数/常量：`LIFT_UP = 2.5`、`LIFT_GROW = 3.5`、`LIFT_WIDE = 2.0`、`LIFT_SHIFT = LIFT_UP`（内容随胶囊整体上移，保持内容相对 surface 原点不变）；`IslandLift { x, y, w, h, r, content_dy }`；`island_lift(x,y,w,h,r,lift)`（lift 夹取 0..1.25 防过冲越界）；`lift_target(ix,iw,hover_x,hover_y,pill_h)`（岛内 1.0，向两侧 56 DIP 线性衰减，超出 pill 纵向 ±8 DIP 为 0，宽 ≤0 返回 0）。
  - L566 起 `panel_grow_frame(sp, arr, padx, pady, pos, active, pw, ph, anchor_x, aw, ah) -> PanelFrame`：把动画中的面板宽高 `aw/ah`（DIP，允许轻微过冲 >pw/ph）映射成窗口/玻璃布局。水平居中于 `anchor_x`，`win_w = max(bar_w, aw) + 2*padx`；底部停靠 `pill_y = pady + extra`、`py = pady`（窗口向上长，bar 锚在窗口底部），顶部停靠 `pill_y = pady`、`py = pady + pill_h + gap`（窗口向下长）；`extra = ah + PREV_GAP*clamp(ah/ph,0,1)`。当 `aw==pw && ah==ph` 时与 `panel_frame` 逐项精确相等；`!active || aw<=0 || ah<=0` 返回 inactive bar frame。
  - 单测：L920 起 3 个 test（panel grow 最终==静态 frame、岛 lift 尺寸/预算、lift_target 衰减）。
- `src/main.blood`
  - L16-21 `LiftSet { apps, clock, desk, sys }`；L642-835 `draw_frame` 新增参数 `lv: LiftSet`，apps/desk/clock/sys 内容按 `-LIFT_SHIFT*lift` 上移（`apy/dpy/cpy/spy`）。
  - L1170-1175 岛 lift 状态：`lift_apps/clock/desk/sys`（`physics.Spring` 0..1）、`lv_prev`。
  - L1194-1202 面板弹簧状态：`pan_vis`（当前绘制的面板 id，收回期间保留；0=已隐藏）、`pan_pw/pan_ph`（当前绘制面板的静态最终宽高）、`pan_aw/pan_ah`（动画宽高弹簧）、`pan_release_shot`（panel 6 延迟释放截图资源）。
  - L1930/2058：打开 panel 6 前先释放延迟释放中的旧截图资源。
  - L2295：关闭 panel 6 时 `pan_release_shot = true`（不立即 release，收回结束或切走/重开时释放）。
  - L2601-2701 G3 主循环块（在事件/hover 处理之后、`---- window + surfaces ----` 之前）：
    - 面板：retarget（`panel_id != 0` 时同步 `pan_vis/pan_pw/pan_ph` 与目标尺寸，A→B 平滑改目标不闪回）；`reduced` 直接 `spring(target)`；否则 `step_zeta`。
    - 岛 lift：计算 `lt_*`（门控 `lift_ok = hover_on && panel_id == 0 && pan_vis == 0 && !prev_on && !ov_on && !drag_active && !body_active && shown`），`step_zeta`，settled 即 snap 到精确目标，用 `lift_moving` 标志控制 16ms 帧（不触发 D2D 重绘）。
    - `lift_mode = lift_moving || lv_changed`：动画中/刚 snap 时用 `set_surface_lift` 应用岛玻璃几何（不动 region、不动 dirty），并在 `lv_changed && !lift_moving`（settle/reduced 直达）时调一次 `request_region()` 采纳最终岛矩形进 `SetWindowRgn`。
  - L2703-2762 帧与表面：`pan_draw = pan_vis != 0`；`pf_vis` = 最终静态 `panel_frame`（内容/命中）；`pfa` = `panel_grow_frame`（驱动窗口尺寸、`f_draw.pill_y/ox/win_w`、surface 11 几何）；`pan_draw` 时抑制 hover preview 与 overflow 表面；岛 0/1/6/10 用 `island_lift(...)`；surface 11 用 `pfa.rect` + `set_surface_bounds(11, pf_vis.rect, 1)`（非激活清 bounds）。
  - L2905 起绘制块：`draw_frame(..., lv, pf_vis, pan_vis, ...)`；各 `panel_*.draw` 在 `if pf_vis.active` 下按 `pan_vis == 2..9` 分支，坐标仍用 `pf_vis.rect.x/y`。媒体/计时面板持续重绘仍判 `panel_id`。
  - **输入/命中逻辑零改动**：事件循环内 `pf_ev`、面板 `in_panel` 与所有 `panel_*.hit` 仍按 `panel_id` + `panel_w/panel_h` 的静态 `panel_frame`；收回期间 `panel_id` 已为 0，不响应已关闭面板；`set_key_mode` 立即复位；`SetWindowRgn` 语义（可见表面圆角并集）与 `WM_NCHITTEST` 均未改。
- `src/bridge.blood` L25-29：`Win.set_surface_bounds`（L26）、`Win.set_surface_lift`（L28）、`Win.request_region`（L29）。`set_surface_quiet` 已移除。
- `win/comp_host.cpp`
  - L220-226 `g_surf_bounds_on`/`g_surf_bounds`；`tb_init` 重置（L1464）。
  - L779-793 `apply_surface`：开启 bounds 的 surface（即 panel 11）atlas 预分配为 `bounds.w+64 × bounds.h+64`（含过冲头寸），动画全程尺寸恒定，避免每帧 `CompositionDrawingSurface.Resize`。
  - L995-1002 `surface_at`：bounds on 时，落在最终 panel 矩形内的绘制命令直接映射到 surface 11（使 panel 内容在收回/展开时被圆角 `L.geo` body clip 逐帧裁剪露出），不影响其它 surface、region 或 `WM_NCHITTEST`。
  - L1522-1529 `tb_set_window`：去掉每帧 `rebuild_all_surfaces()`（`place_windows` 已更新全部 root/body/rim 尺寸并在 material=1 重建壁纸 surface）。
  - L1675-1685 `tb_set_surface_bounds`；L1715-1724 `tb_set_surface_lift`（应用几何但不动 `g_dirty_flag`/`g_region_dirty`）；L1727-1729 `tb_request_region_rebuild`。
  - `SetWindowRgn(..., TRUE)` 与 `WM_NCHITTEST` 保持原样；`win/input.cpp` 最终未改（调试日志已撤掉并 `git checkout`）。
- 新增 `tools/verify-panel-motion.py`、`docs/verify/m2/panel-spring-*.png`、`docs/verify/m2/verify-panel-motion.log`。

### 2. 动画参数与几何约定

| 项 | 面板打开 | 面板关闭 | reduced / `--no-anim` |
| --- | --- | --- | --- |
| 弹簧 | `physics.step_zeta`（内部子步 1/240s，dt 夹 0.05） | 同左 | 直接 `spring(target)`（到位） |
| period | `cur_period`（= `feel_period_of(preset, motion_mode, speed, reduced)`，Springy 基准 0.34s） | `cur_period * 0.78` | — |
| zeta | Springy `max(cur_zeta, 0.76)`（~1.9% 高度过冲）；Calm/reduced `cur_zeta=1.0` 无过冲 | `max(pan_zeta, 0.92)`（基本无回弹） | 1.0 |
| 收敛 | `\|pos-target\|≤0.2 DIP 且 \|vel\|≤1.2 DIP/s` → snap 精确目标 | `aw≤0.6 且 ah≤0.6 DIP` → 隐藏 `pan_vis=0`、弹簧归零 | 立即 |
| 帧率/CPU | `animating` 驱动 16ms 帧；settle 后 `repaint=animating=false` 回到原有 idle（250/120/50ms） | 同左 | 立即，无额外帧 |

- 几何（`panel_grow_frame`）：底部停靠 `py=pady` 固定于窗口内、窗口高度 `win_h = pill_h + 2*pady + extra` 向上增长，面板屏幕位置从 bar 上边缘长出；顶部停靠窗口向下长、面板顶部 `pady+pill_h+gap`；水平中心恒为 `anchor_x`（bar 中心）。`aw=pw, ah=ph` 时与静态 `panel_frame` 完全一致（单测精确相等断言 + 实机最终 DIP 尺寸匹配）。
- 岛 hover 抬升：全抬升（lift=1）时 `y` 上移 2.5 DIP、总高 +3.5（底部外扩 1 DIP）、总宽 +2、圆角 +1.75，内容随胶囊整体上移 2.5 DIP；Springy `cur_zeta≈0.65` 有 ~7% 回弹（峰值约 2.67 DIP），Calm/reduced 无过冲（reduced 直达）。目标用 `lift_target`（指针所在岛全抬、向两侧 56 DIP 线性衰减；相邻岛间隙中相邻岛也会部分抬升——“离指针越近”）。
- 岛 lift 工程要点（坑）：最初每帧 `set_surface` 触发 `SetWindowRgn` 导致窗口区域在指针下方高频变化，系统合成额外 WM_MOUSEMOVE；这些鼠标移动在 button down 后处理，`body_on` 逻辑拿当前 `GetCursorPos` 与按下基准比较误判为拖拽（`body_active`、拖动 bar、吞掉 desk 点击，复现到 6~9/24 次掉点击、bar 被拖动）。改为 `set_surface_lift`（lift 期间不改 region、不重绘 D2D；内容相对 surface 原点不变所以 atlas 随表面整体移动）+ settle/snap 时一次 `request_region()` 后，24 次连续 desk 点击 0 失败、bar 位置不变。

### 3. 对后续集成的影响

1. Home 新 API 接线：G4 若新增面板子视图/弹层，只需照旧设置 `panel_id/panel_w/panel_h` 与 `pan_vis`（由主循环自动同步），绘制分支放在 `if pf_vis.active` 内按 `pan_vis` 分发、坐标用 `pf_vis.rect.x/y`（最终矩形，不要传 `pfa.rect` 给 `panel_*.draw`，否则内容会被二次缩放错位）。输入判断继续用 `panel_id`。
2. Home 尺寸变化：G4 改 Home W/H 后，`verify-panel-motion.py` 运行时从 `src/panel_home.blood` 正则解析 `pub const W/H` 自动适配（解析失败退化为只断言高度增长）。`tools/verify-panels.py` 的 `PANELS` 列表若 Home 尺寸变需 integrator 更新（本工作树按契约要求未改）。
3. 托盘岛（若新增 bar 岛 surface）：可复用 `layout.lift_target` + `layout.island_lift` 与 `set_surface_lift` 流程，或不动现有岛逻辑；`surface_at` 的 bounds 映射目前只对显式开启 bounds 的 surface（当前仅 11）生效，不影响新岛。
4. motion 内核（motion-pill）：G3 用 `src/physics.blood` 的 `step_zeta` + `cur_period/cur_zeta`（motion feel 已内含 preset/speed/motion/reduced）。若换 motion 内核解析解弹簧，只需替换 G3 块里两组 `step_zeta` 调用；`panel_grow_frame`/`island_lift` 纯几何接口不变。注意 `motion.zeta/period` 若与 `feel_*` 语义重叠需对齐，避免二次叠加速度档。
5. 预览/DWM 缩略图：动画期间 `pan_draw` 抑制 hover preview 与 overflow 框（面板关闭收回完成后再允许预览）；A-06 verify-a06 22/22 无回归。若后续希望“收回时也能预览”，只需把 `ov_act_f`/预览门控里的 `pan_draw` 换成 `panel_id != 0`。

### 4. 已知限制 / 风险

- **快捷设置面板自身绘制慢**：`panel_quick.draw` 每次调用做 WiFi/蓝牙/WASAPI 音量/电源/亮度硬件查询（`win/sys_ext.cpp`），本机实测每次 ~60-90ms（注入 debug 打点 M3→M4 段耗时 62-94ms，draw 本身 0ms）。因此 quick 面板动画帧率被拖到 ~11fps、约 0.8-1.0s 收尾（非 G3 弹簧/渲染管线问题；同管线 home 面板 16ms 帧、~0.36-0.55s 收敛）。`panel_quick.blood`/`win/sys_ext.cpp` 不在 G3 单写者范围，未改；建议后续给硬件读取加 ~1s 缓存或移入 `sysinfo` 主循环节流。`verify-panel-motion.py` 对 quick 只断言几何（中间态/过冲/最终尺寸，时长窗口放宽到 1.5s），帧率时长断言放在 home（16ms 帧）上。
- **早期未长出区域**：动画前 ~100ms 窗口与 `SetWindowRgn` 只覆盖当前玻璃（从 bar 边缘长出），尚未长出的最终矩形区域属于桌面（点击穿透到后方应用，视觉一致）；Blood 内面板命中矩形始终是最终 `panel_frame`（实机在 ~60% 高度/未收敛时点击 quick 剪贴板磁贴成功切到 clipboard，见 verify 日志）。
- **收回期间点击位置**：收回中点击若落在仍可见的玻璃/区域内不会触发面板操作（`panel_id=0`）；落在玻璃外且不在 bar 上的点按窗口区域规则穿透。
- **顶部停靠**：几何在 `panel_grow_frame` 分支 + layout 单测覆盖（`pos==1`），`verify-panel-motion.py` 实机只测底部停靠。
- **壁纸材质（material=1）**：窗口每帧尺寸变化会调 `place_windows` 内的 `rebuild_wallpaper_surface()`（CPU 逐像素映射），动画期额外 CPU；默认 Live 材质无此开销。
- **截图遮罩 panel 6**：关闭收回期间保留截图捕获资源（`pan_release_shot` 延迟释放），收回结束/切走/重开时释放；若应用在收回瞬间强杀进程由系统回收 GDI/图像资源（桥接 RAII 未做改动）。
- **岛 lift 期间的 region**：抬升动画进行中 `SetWindowRgn` 仍是旧的（静止态）矩形，胶囊向外多出 ≤2.5 DIP 的部分在这 ~0.5s 内不拦截点击（点击其它位置按旧 region 判定），settle 后一次性对齐；hover 岛中心区域始终有效，Island 间隙点击穿透保持通过。
- **hover lift 与邻近岛**：`lift_target` 的 56 DIP 衰减半径会让相邻岛在悬停某岛时也部分抬升（岛间距 16 DIP），属“离指针越近抬得越高”的有意设计；不想要可把衰减常量改小或只取 `hover` 的岛。
- `tools/verify-panels.py` 与本波其它 verify 会重写 `design/verify-backdrop-*.png` 与 `docs/verify/m1/panel-*.png`，这些已跟踪文件的改动已 `git checkout` 还原、未提交。

### 5. 实机验证结果（提交 commit `52da197`，分支 `TryWorld2026/g3-panel-spring`）

- `blood check`: ok；`blood test`: **348/348 passed**（基线 345 + 3 个新增 layout 测试）；`blood build -o dist/tidebar.exe`: ok。
- `tools/verify-panel-motion.py`: **49/49 passed**（两轮均 49/49；日志 `docs/verify/m2/verify-panel-motion.log` 在工作树磁盘上、按协调者要求未提交 `.log`；15 张 PNG 已提交于 `docs/verify/m2/panel-spring-*.png`）。覆盖：quick/home 打开有中间几何与轻过冲、最终等于静态 `panel_frame`、收回回到 bar、收回点击不误触预设、~60% 高度未收敛时点击剪贴板磁贴切换成功且 A→B 不闪回、`--no-anim` 开/合均直达无中间态、clock/sys 岛 hover region 抬升/回落与间隙点击穿透、reduced 下岛 lift 直达。
- `tools/verify-panels.py`: **37/37**（两轮均 37/37）。
- `tools/verify-taskbar.py`: **14/14**（两轮均 14/14；idle CPU 分别为 0.031s/3s 与 <0.05s 通过）。
- `tools/verify-motion.py`: **31/31**；`tools/verify-a06.py`: **22/22**（悬停预览无回归）。
- `tools/verify-x02.py`: 修复前（lift 每帧改 region 阶段）出现 desk 点击偶发被误拖；改用 `set_surface_lift` + settle 时一次 `request_region()` 后，单独 24 次连续 desk 点击测试 0 失败/bar 不动，最终一轮整跑 **36/36 passed**（修复后该套件仅完整跑过这 1 次，此前基数不足时另有一次 verify-a06 前的版本为 35/36 与 34/36）。
- 验证用 dummy 窗口、tidebar 进程与临时 `ovnfs` 基线目录均已清理；`design/` 与 `docs/verify/m1/` 已 `git checkout` 还原，工作树干净。
