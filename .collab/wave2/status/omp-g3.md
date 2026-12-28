# G3 面板弹簧 + 岛悬停抬升 — omp（子工作树 g3-panel-spring）

状态：**已完成并提交**。Commit `52da197`（分支 `TryWorld2026/g3-panel-spring`，base `main@37268a0`），工作树干净，tidebar/dummy 进程与 ovnfs 基线已清理。完整契约/实现细节见 `CONTRACT-G3.md` 末尾「实现契约」。

## 改动与关键决定
- 面板弹簧：`layout.panel_grow_frame`（纯函数）把动画宽高映射成窗口/玻璃布局（底部向上长、顶部向下长、水平居中于 bar 中心），打开 period=cur_period、zeta=max(cur_zeta,0.76)（Springy 轻过冲 ~2%），关闭 period*0.78、zeta≥0.92 收回至 ≤0.6 DIP 隐藏；reduced/`--no-anim` 立即到位。最终尺寸精确等于静态 `panel_frame`（单测+实机验证）。
- 内容与命中：panel 内容仍画在最终 `pf_vis.rect`（`pan_vis` 分支），通过新 host API `tb_set_surface_bounds` 把最终矩形内绘制命令映射到 surface 11 由 body clip 裁剪露出；`set_surface_bounds` 打开时预分配固定 atlas 尺寸避免每帧 Resize。命中/输入完全未改（仍用 `panel_id` 与最终 `panel_frame`）。
- panel 6（截图遮罩）：关闭收回期间延迟释放捕获资源（`pan_release_shot`），收回结束/切走/重开时释放。
- 岛 hover 抬升：apps/clock/desk/sys 四弹簧，`lift_target` 56 DIP 距离衰减，`island_lift` 抬 2.5 DIP、高+3.5、宽+2，内容随胶囊上移。lift 帧用 `tb_set_surface_lift`（不动 region/不触发 D2D 重绘，atlas 随表面移动），settle/snap 时一次 `request_region()`。

## 遇到的坑（给 integrator 提示）
1. lift 每帧改 `SetWindowRgn` 会在指针下合成额外 WM_MOUSEMOVE，按下后被误判为拖拽（曾 6-9/24 掉 desk 点击、bar 被拖动 -773px）。改为 `set_surface_lift` + settle 一次 region 后，24 连点 0 失败，verify-x02 36/36。
2. `panel_quick.draw` 每次调用硬件探针 ~60-90ms，导致 quick 面板动画 ~11fps（home 等其它面板 16ms 帧正常）。所有权外未改，已在契约 §4 写明建议缓存方案。
3. `verify-panel-motion.py` 中 ImageGrab 单次约 400-500ms，各时刻截图用独立打开采集。

## 最终数字
- `blood check` ok；`blood test` **348/348**（345+3 新增）；`blood build` ok。
- `verify-panel-motion.py` **49/49**（2 轮 49/49）；`verify-panels.py` **37/37**（2 轮）；`verify-taskbar.py` **14/14**（2 轮，idle CPU 通过）。
- `verify-motion.py` **31/31**；`verify-a06.py` **22/22**；`verify-x02.py` 最终 **36/36**（1 次完整通过）。
- 截图：已提交 `docs/verify/m2/panel-spring-*.png`（15 张）；日志：`docs/verify/m2/verify-panel-motion.log`（在子工作树磁盘上，`.log` 按协调者指令未提交）。
