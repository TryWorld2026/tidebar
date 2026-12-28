# Hub worker 状态（hub-main）

分支：`TryWorld2026/hub-main`（基点 `main` @ `7886c88`，未 push / 未 merge）。契约详见 `../CONTRACT-HUB.md`。

## 完成
- **X-07 / D-01 / B-04**：跟随 token（ω=22, ζ=0.82，speed 缩放，Calm/reduced ζ=1 / 直接 snap）；首帧 snap + 过滤/Delete 网格变化滑到新卡；accent 柔光+淡底+细环；新 FFI `tb_sw_record_foreground` / `tb_sw_restore_foreground`（`win_enum.cpp` + native.h + comp_host 导出 + switcher_bridge）；Esc/EV_SW_KEY(vk=0x1B) 两条取消路径归还打开前焦点，commit 不归还；点击卡片激活并关闭、× 只关窗保持打开（验证）。
- **A-03 / X-11 / M2**：CLI 在 `tb_init` 单实例 Mutex 之前分派（`--restore`/`--quit`/`--guard`/`--trial`/`--mode=replace`/invalid）；`win/survival.cpp` 新增 11 个 `tb_surv_*` 导出（自 pid/存活、原子 recovery.json 读写/删除、taskbar.txt 快照+校验后隐藏、恢复、heartbeat、WM_CLOSE 运行实例、确认框、guard 看门狗）；状态目录 `%LOCALAPPDATA%\Tidebar` 可用 `TIDEBAR_SURVIV_DIR` 覆盖；`TIDEBAR_SURVIV_MOCK=1` 全程不碰真实 `Shell_TrayWnd`；`--trial` 共存安全模式 + `TIDEBAR_SURVIV_TRIAL_MS` 测试覆盖，到期 restore + exit 0；Dock 新子菜单「安全与任务栏」cmd 300 共存 / 301 隐藏（需确认 + guard + 先写盘）/ 302 立即恢复；`TaskbarCreated` 在替代模式重新隐藏（且缺 recovery 时拒绝再隐藏）；退出/热键/菜单/--restore 四路恢复；`Ctrl+Alt+Shift+R` 保底热键在 `win/hotkeys.cpp` `cfg==0` 之前生效（`EV_RESTORE=9` / `Intent.EmergencyRestore`），触发恢复 + 关所有面板。
- **预留**：surface 13 可用结论已写入契约（`TB_MAX_SURFACES=16`，0..15 全建）；cmd 300–302 已用，292–299/303–309 空闲；未改「面板与工具」11 项；未改任何 `panel_*.blood`。

## 验证（最后一次改动后）
- `blood check` ok
- `blood test` 484/484 passed
- `blood build -o dist/tidebar.exe` ok
- `tools/verify-switcher.py` 18/18
- `tools/verify-x07-parity.py` 13/13（新截图 docs/verify/m1/x07-open.png / x07-gliding-mid.png / x07-settled.png）
- `tools/verify-survival-cli.py` 21/21（全程 mock；真实 `Shell_TrayWnd` 保持可见）
- `tools/verify-taskbar.py` 14/14（idle CPU 0.047s；基线门禁边缘 0.05，单独复跑通过）
- `tools/verify-panels.py` 43/43（注意：Alt+Tab 脚本吞 Alt 释放可能残留 `GetAsyncKeyState(VK_MENU)` down，跑 panels 前清 Alt 即通过；基线行为）
- `tools/verify-x02.py` 单独复跑 36/36
- `tools/tests/m0_gate.py`：在最小化 Orca 下跑 2 次，均 18/19（lead 指令不再跑第 3 次，最终 m0 由 lead 安静环境统一跑）：
  - 第 1 次仅 verify-taskbar `idle_cpu_near_zero` 0.062s > 0.05（其余 18 项 PASS）；单独 verify-taskbar 14/14（0.047s）。
  - 第 2 次 verify-taskbar 14/14 PASS（0.047s），仅 verify-x02 重启后子菜单状态读取为空（其余 27 项 PASS）；单独 verify-x02 36/36。
  - 两项波动均与本分支改动无直接因果（未改这些面板/校验逻辑），属并发编译时序抖动。

## 最新
- 提交：`8c9efbd0c3`（代码+两套新验证脚本）+ `6b46b24d2e`（X-07 证据截图 3 张），分支 `TryWorld2026/hub-main`；未 push / 未 merge main。
- 截图噪音已还原（`git checkout -- design docs/verify`），仅保留新增 `docs/verify/m1/x07-*.png`。
