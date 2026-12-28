# integrator status — Wave 2.5 集成（wave2-integrate，基于 main@0ccf88a）

## 状态：完成（已提交分支，不 push / 不合并 main）

## 完成内容
- T1 Home 新 API（panel_id 8）：home_state/home_hit/home_click/home_draw，宿主动作 300..302/400/401/402/403/450/600..603 全部接线；G3 `pan_vis` 分发 + `pf_vis.rect`。
- T2b 通知中心（panel_id 11 / cmd 291）：status+poll、`nt_order` 显示顺序与 slot→host 索引映射、clear 后重 poll+clamp、300 三态授权轮询（≥250 ms，事件循环）、310/210、键盘 ↑↓/Delete/Esc。
- T2 托盘面板（panel_id 10 / cmd 290）：新 `src/panel_tray.blood`（288×344 固定 4×4 网格 + 溢出提示 + 空态/不可用态 + 6 单测）；打开同步 avail+refresh 一次，cell 先关面板再 invoke；方向键/Esc/Enter/hover。
- T-extra：`win/sys_ext.cpp` 硬件读缓存（~1 s TTL，写后立即更新/失效）→ quick 面板开关 380–418 ms / 235–256 ms、帧间隔中位 ~13 ms（此前 ~0.8–1.0 s、~11 fps）。`verify-panel-motion.py` 增加 quick 时长断言；重定向点击改为跟随移动中的 tile。
- 修复：G3 下从高面板点击切换到矮面板（Home 齿轮→设置）时，底锚窗口收缩使同一 click 的 mouse-up 落点在新面板外触发 `sm_close` → 记录按下时的 `pan_press_id/w/h`，仅同面板释放才按“点外面”关闭（`verify-wave2-panels.py` 主页齿轮用例发现）。
- 面板 rim：按 Smooth glass.rs 改为 1.0 DIP / 内缩 0.5 / 圆角 18 / 暗色 8.6% 白（`main.blood draw_frame`）。
- 工具：`verify-panels.py`（43 项）、`verify-panel-motion.py`（51 项，quick 缓存断言）、`verify-startmenu.py`（11 项菜单）、`check-license.py`（允许 wlanapi/dxva2/imm32 系统库）、新 `tools/verify-wave2-panels.py`（23 项 + m2 截图）。
- 文档：PRD-STATUS（C-04 进行中，D-03/X-09/C-06/D-02/A-01/C-01 备注）、SMOOTH-PARITY §7、m2/m0 截图与 gate-runs。

## 门禁结果（最终构建）
- blood check ok；blood test 430/430；blood build ok（无 VCRUNTIME/MSVCP）。
- verify-panels 43/43；verify-panel-motion 51/51；verify-wave2-panels 23/23；verify-taskbar 14/14（一次 13/14 为 idle CPU 0.062–0.109 s 抖动，重跑 0.016 s）；verify-switcher 18/18；verify-a06 22/22；verify-x02 36/36；verify-sysinfo 15/15；verify-startmenu 15/15；verify-tray 20/20；verify-notify 15/15；check-license PASS；check-prd-coverage PASS。
- m0_gate：**19/19**（用临时包装器最小化最大化覆盖整屏的 Orca 主窗口后；跑完已恢复；基线 0ccf88a 为 14/19）。
  - 定位结论：Orca 主窗口 (-11,37,2571,1611) 被激活置顶时盖住非 topmost 的测试条纹/哑窗 → verify-accent 吸管采到白/青色、verify-motion `--no-anim click` 被挡；单跑/慢间隔时通过，紧凑 m0 序列中反复失败。另：此前测试残留的 Alt 按下态会吞掉键盘输入（已用 keybd_event up 释放；verify-startmenu 随后 15/15）。

## 已知限制 / 交接
- motion/pill（`src/motion.blood` `src/pill.blood`）已单测未接线（C-01）。
- 托盘：冷刷新 ~0.8–1.0 s（仅打开一次）、无位图/右键、pinned 分组未实机、多显示器副栏未支持。
- 通知：clear_one/clear_all 为不删用户真实通知未实机点击；Unspecified 授权弹窗未实机；行点击 no-op；无实时订阅。
- quick 读缓存 TTL ~1 s：外部改硬件状态最多 ~1 s 延迟。
- 验证环境：屏幕采样类脚本（m0_gate/strength/accent）需无最大化窗口遮挡；若 Orca 窗口置顶需先最小化。
