# Pass 1 integrator status（2026-12-29）

- 角色：Integration Pass 1 integrator（Claude Code，独立子工作树 `C:/Users/18225/orca/workspaces/Tidebar/prd-pass1-int`）
- 分支：`TryWorld2026/prd-pass1-int`
- 基线 commit：`75be9fc`（docs(collab): lock Integration Pass 1 scope and save follow-up specs；已含 Hub X-07/生存 CLI、S2/S3/S5/S7/B5 模块文件与全部契约）
- 集成 commit：`bab0512`（未 push / 未 merge main）
- 契约来源：`CONTRACT-S5-AUDIO.md`（S5 `098850c`）、`CONTRACT-S2-CLIP.md`（S2 `74fdea6`）、`CONTRACT-S7-SETTINGS.md`（S7 `9fca6e3`）、`CONTRACT-S3-SHORTCUTS.md` 含顶部 S3b 更新（S3 `a481bb1` / S3b `c1eb82d`）、`CONTRACT-B5-TRAY.md`（B5 `b5-tray-plus` 交付）；均以主工作树 `.collab/prd-wave/` 最终版为准。

## 完成内容（严格 6 项）

1. **S5 音频混音器**：`package.blood` 加 `win/net_audio.cpp`；`bridge_na.Native` provide/needs；`audio_fetch_sessions/outputs`；`cmd 310` / `panel_id 12` 440×500（打开快照、点击/键盘、1s 刷新、`pan_vis==12` 绘制）；Dock 菜单 `音频混音器`（第 12 项）；`verify-panels.py` 12 项与尺寸/亮度阈值、`verify-startmenu.py` 12 项。
2. **S2 剪贴板富会话**：`package.blood` 加 `win/clip_paste.cpp`；`bridge_clip_paste.Native` provide/needs；watcher → `poll_and_capture`（文本/图片/文件仅内存）；Win+V/菜单/Quick 记录 `cl_prev_hwnd`；`panel_id==3` 走 `resolve_key`（Ctrl+P/Ctrl+Enter/Enter/Ctrl+Tab/Del）；`PasteSession` 主循环 tick + `idle_ms`；`panel_clipboard.draw2`。
3. **S7 设置就地编辑**：`set_hover`；`panel_id==5` `SetState/hit_ex/click_ex` + 逐项 live/副作用 + `persist`；`draw_ex`；三处打开清 hover。未引入未合入的 `lang` 字段。
4. **S3 词义快捷 + 电源**：`sm_activate` bool（timer/focus/web/power，确认后才执行）；4 处 `append_to_results`；`panel_start` S3 标签/图标（可选视觉补丁）；`win/power.cpp` 加入 `package.blood`；`bridge_power.Native` provide/needs；Dock 顶级「电源」子菜单 350–354 经 `confirm_text/power_do`。
5. **B5 托盘真实图标**：`panel_tray.draw2`（`tb_tray_hicon` 真图标 + 字母回退）；`panel_id==10` `ev.kind==7` → `right_icon_index/invoke_right`。
6. **新验证脚本**：`tools/verify-prd-p1.py`（29 项黑盒，截图 `docs/verify/m2/p1-*.png`）与 `docs/verify/m1/panel-audio.png`。

未接（留给后续批次，未动其入口/代码）：S5b 麦克风/`quick_ext`、`panel_sys` 314、calendar 311、stash 312、pill 313、`start_draw2`/B6、UWP、onboarding、S3 卸载/Steam 接线。

## 验证（Orca 主窗口最小化，临时 `D:/18225/Temp/quiet-run.py` 包装）

- `blood check` → `ok: check`
- `blood test --timeout 15` → **715/715 passed**（failed=0 skipped=0 refused=0）
- `blood build -o dist/tidebar.exe` → `ok: built tidebar.main.main`（1.4 MB，PE 无 VCRUNTIME/MSVCP）
- `tools/verify-panels.py` → **46/46**
- `tools/verify-wave2-panels.py` → **23/23**
- `tools/verify-panel-motion.py` → **51/51**（仅 lift 段 park 后先 `wait_region` 等 region 回静置，等待窗口 1.8s；未删断言，Home 弹簧核心断言未改）
- `tools/verify-startmenu.py` → **15/15**
- `tools/verify-taskbar.py` → **14/14**（首次 13/14 为 `idle_cpu_near_zero` 0.078s 并发抖动；安静重跑 0.031s 通过）
- `tools/verify-switcher.py` → **18/18**
- `tools/verify-x07-parity.py` → **13/13**
- `tools/verify-prd-p1.py` → **29/29**（音频面板；设置强度 48%/圆角 14 写 settings.json 且热重载不回退；`timer 5` 特殊行；Ctrl+P 保持打开且列表更新；Ctrl+Enter 复制选中行并关面板不粘贴；托盘真图标多色桶；电源「关机」确认框 + IDCANCEL；干净退出）
- `tools/tests/m0_gate.py` → **18/19**（首次安静运行；唯一失败 `verify_taskbar_regression` idle CPU 0.094s 并发负载抖动；其余 18 项全过：x01/a06/a05/x02/a04/motion/accent/palette/strength/sysinfo、license、PE、单实例、200 周期零 GDI/USER 泄漏、3 预设像素）。随后单独安静重跑 `verify-taskbar.py` 14/14（0.031s）、`verify-x01.py` 52/52（补齐 `docs/verify/m0/verify-x01.log`），并按 M0 记录到 `docs/verify/gate-runs.json`；`m0-gate-results.json` 保留首次 18/19 事实。
- `tools/check-license.py` → PASS（101 文件 / 24 系统库）
- `tools/check-prd-coverage.py` → PASS（50 ID 1:1；已完成=2，进行中=36，未开始=12）
- 环境注意：`m0_gate.py` 子进程 `text=True` 默认 GBK 解码会让中文输出日志落成 0 字节，设 `PYTHONUTF8=1` 可避免；已在 `quiet-run.py` 子环境加 `PYTHONUTF8=1`。

## 文档更新

- `docs/PRD-STATUS.md`：B-02 / C-08 / D-02 / D-03 / F-05 / X-09 备注追加 Pass 1 接线事实与验证数字；X-08 由「未开始」改「进行中」（S5 音频桥与混音面板已接，Wi-Fi 连接/S5b 仍缺）。未新增 `已完成`（仍为原 2 项）。`check-prd-coverage.py` PASS。
- `docs/SMOOTH-PARITY.md`：追加「8. PRD Pass 1 集成记录」。
- 共享摘要：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-PASS1-RESULT.md`。

## 已知遗留

- 音频：自动化不点真实系统音量/静音/默认输出切换（只读打开 + 画面断言）；S5b 未接；Wi-Fi 只读 API 未做 UI。
- 剪贴板：图片/文件仅入历史可查看/固定/删除，写回剪贴板仍仅文本；自动化走菜单打开（`cl_prev_hwnd=0` 诚实仅复制），未实机触发跨窗 Ctrl+V；Watcher 在粘贴会话期间暂停。
- 设置：语言 `set_lang` 不落盘、自启初值无回读、语言未覆盖全部菜单/面板文案。
- 电源：不点锁定/睡眠/重启/关机/注销确认（确认框默认取消）；仅验证「关机」弹确认框并取消。
- 托盘：屏幕像素裁剪真图标（非资源原图），遮挡/隐藏任务栏回退字母标；右键转发入口已接但未实机点右键菜单。
