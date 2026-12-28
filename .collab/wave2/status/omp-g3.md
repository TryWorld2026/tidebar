# G3 面板弹簧 + 岛悬停抬升 — omp（子工作树 g3-panel-spring）

状态：实现完成，正在跑第 2 轮稳定性复测与收尾提交。

## 计划与关键决定（摘要）
- 面板：在 Blood 侧用 `pan_aw/pan_ah` 两个尺寸弹簧驱动 `layout.panel_grow_frame`（最终几何精确等于 `panel_frame`）；内容始终按最终 `pf_vis.rect` 画，借助新 host API `tb_set_surface_bounds` 把最终矩形内的绘制命令映射到 surface 11，由圆角 body clip 逐帧露出；`pan_vis` 控制绘制、`panel_id` 控制输入（收回期间不响应面板操作）。
- 面板参数：打开 period=cur_period、zeta=max(cur_zeta,0.76)（Springy 轻过冲 ~2%，Calm/reduced 不过冲）；关闭 period*0.78、zeta≥0.92，aw/ah≤0.6 DIP 隐藏；收敛 snap 精确目标；`--no-anim`/reduced 直接到位。
- 岛 lift：apps/clock/desk/sys 四个弹簧（`cur_period*0.9`、`cur_zeta`），`lift_target` 按指针距离 56 DIP 衰减；胶囊抬 2.5 DIP、高 +3.5、宽 +2，内容同步整体上移。为避免每帧 SetWindowRgn 合成鼠标消息导致 desk 点击被误判为拖拽（曾复现掉点击、拖动 bar），lift 动画帧使用 `set_surface_lift`（不改 region、不触发 D2D 重绘，atlas 随玻璃整体移动），settle/snap 时一次 `request_region()`。

## 遇到的坑
1. quick 面板每次 draw 做硬件查询 ~60-90ms → quick 动画 ~11fps；同管线 home 16ms 帧正常。非 G3 代码可修（所有权限制），已在契约与报告写明，verify 脚本对 quick 按几何断言、时长断言放在 home。
2. `tb_set_window` 原每帧 `rebuild_all_surfaces()` 多余（place_windows 已更新尺寸），已去掉。
3. lift 每帧改 region 的合成鼠标消息导致 body drag 误判 → 改为 `set_surface_lift` + settle 一次性 region。
4. verify 脚本的 ImageGrab 单次约 400-500ms，30/90/180/450ms 截图改为每个时刻独立一次打开采集，文件以名义时刻命名、日志记录实际采集时刻。

## 测试数字
- `blood check`: ok；`blood test`: 348/348 passed（基线 345 + 3 个新 layout test）；`blood build`: ok。
- 第 1 轮：`verify-taskbar.py` 14/14（idle CPU 通过），`verify-panels.py` 37/37，`verify-panel-motion.py` 49/49。
- 第 2 轮：进行中（稍后更新）。
- `verify-motion.py` 31/31、`verify-a06.py` 22/22；`verify-x02.py` 在 region 修复前偶发 desk 点击丢失误拖（详见契约 §4/§2），修复后第 2 轮补测中。
- `verify-taskbar` 空闲 CPU：曾有一次 0.062s/3s（阈值 0.05），独立 A/B 稳态 ours/base 均 ~0.0156s/s（sum 0.047），第 1 轮实跑通过（协调者确认属环境抖动）。
