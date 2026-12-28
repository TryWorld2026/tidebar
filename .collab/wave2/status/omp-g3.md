# G3 — 面板开/合弹簧 + Bar 岛 hover 抬升 (omp)

工作树：`C:/Users/18225/orca/workspaces/Tidebar/g3-panel-spring`，分支 `TryWorld2026/g3-panel-spring`，基线 `37268a0`。

## 计划
1. layout.blood：新增纯函数 `panel_grow_frame`（动画中面板几何，最终与 `panel_frame` 完全一致）+ `island_lift` / `lift_target`（岛 hover 抬升几何与目标）+ 单测。
2. comp_host.cpp：`tb_set_surface_bounds`（动画期间面板内容仍按最终矩形映射到 surface 11，由圆角几何裁剪逐帧露出）；surface 11 atlas 按最终内容范围分配；`surface_at` 对 surface 11 优先使用 bounds。
3. main.blood：
   - 面板：`pan_vis/pan_pw/pan_ph/pan_aw/pan_ah`；打开/切换/关闭由 `step_zeta` + motion feel 驱动；reduced/--no-anim 直达；关闭时先收回再隐藏；`panel_id` 输入语义不变，绘制使用 `pan_vis`。
   - 岛抬升：apps/clock/desk/sys 四个 `lift_*` 弹簧（step_zeta + cur_period/cur_zeta；reduced 直达），surface 几何 `island_lift`，draw_frame 内容按中心位移同步抬升。
4. bridge.blood：声明 `set_surface_bounds`。
5. tools/verify-panel-motion.py：实机采样窗口 rect + 截图证明打开中间态/收敛/关闭收回/--no-anim 直达/岛抬升。
6. 回归：blood check/test/build、verify-panels、verify-taskbar、verify-motion、verify-a06 等。

## 设计要点 / 假设
- 窗口 rect 跟面板弹簧同步变化（锚点=bar 内边缘：底部停靠面板上边缘固定于 window y=pady、窗口向上长；顶部停靠 bar 固定、窗口向下长），最终几何逐位等于 `panel_frame`（`pan_aw=pan_pw, pan_ah=pan_ph` 时同一公式）。
- 命中/输入（`panel_frame`/`panel_hit`）始终用最终矩形；动画中间帧的绘制内容也始终画在最终坐标，靠 surface 11 的圆角裁剪 + 窗口 region 逐步露出。
- 与 Smooth 相同：尚未长出来的区域不属于窗口（点击穿透到后方可见内容），已露出部分点击坐标与最终几何一致；关闭收回期间 `panel_id=0` 不响应面板操作。
- 岛抬升：抬起 2.5 DIP、总高 +3.5 DIP、宽 +2.0 DIP，内容上移 0.75 DIP（保持居中对齐），悬停时 springy 有阻尼回弹；reduced 直达。区域仍在 pady=30 DIP 窗口预算内。

## 里程碑
- [x] 读取协作板/契约/文档/代码
- [ ] layout.blood + 单测
- [ ] comp_host.cpp + bridge.blood
- [ ] main.blood 接线
- [ ] blood check / test / build
- [ ] verify-panel-motion.py + 截图
- [ ] 回归 verify-panels / verify-taskbar / ...
- [ ] 契约「实现契约」+ commit + worker_done
