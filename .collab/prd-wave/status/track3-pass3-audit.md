# Track 3 — Pass 3 归属审计结果摘要

- 日期：2026-12-29
- 基线：`E:/CodingXM/Tidebar` `main @ 40beec0`（只读审计；未启动 `tidebar.exe`、未运行任何 `verify`/`m0_gate`/`blood build`/`blood test`，未改动 `src/**`、`win/**`、`package.blood`、`tools/**`）
- 交付物（主工作树共享绝对路径）：
  1. `E:/CodingXM/Tidebar/.collab/prd-wave/PRD-50-COVERAGE-MAP.md`
  2. `E:/CodingXM/Tidebar/.collab/prd-wave/specs/integrate-pass3.md`
  3. 本文件

## 盘点数字

- **`src/*.blood` 模块**：122 个（58 个传递可达 `main`，其中 `home_cards_cfg` 仅被 `panel_home` 测试引用、运行时未接；**64 个完全未接线** = 17 个 `bridge_*` 声明文件 + 47 个业务/面板模型）。
- **`win/` 文件**：38 个 `.cpp` + 2 个头文件（`native.h`、`ffi_ring.h`）。`package.blood` 已编 22 个 `.cpp`；**16 个 `.cpp` 未编入**：`drag_out.cpp`、`drop_target.cpp`、`focus_aux.cpp`、`launch_ext.cpp`、`monitors.cpp`、`procs.cpp`、`shot_burn.cpp`、`snap_place.cpp`、`statusline_host.cpp`、`text_input.cpp`、`uia.cpp`、`uninstall.cpp`、`update_aux.cpp`、`uwp_apps.cpp`、`vdesk.cpp`、`volkey_hook.cpp`。
- **未排期接线模块（未排期/软覆盖）**：Pass 2A–2E 五份任务书均未执行；64 个未接线模块中：
  - Pass 2A：5 个（`home_store`、`panel_calendar`、`ics_local`、`notes_files`、`text_input_bridge`）+ `home_cards_cfg`（`run-pass2a.md` 强制，P2E 兜底）。
  - Pass 2B：13 个 + 2 个条件项（`drag_out_bridge`、`drag_model`）。
  - Pass 2C：8 个（`pills`/`verify_code`/`focus_aux` 等；`battery_alert` 与 2B 重叠）。
  - Pass 2D：12 个。
  - Pass 2E：10 个（含条件/软覆盖 `preview_fluid`、`kbd_nav`）。
  - **Pass 3 明确接手：14 个模块**（`ai_accounts`、`monitor_bridge`、`monitor_policy`、`shot_burn_bridge`、`shot_annotate`、`shot_history`、`volkey_ctrl`、`volkey_hook_bridge`、`weather`、`weather_bridge`、`onboarding`、`panel_onboarding`、`focus_link`、`motion`），对应 `win/monitors.cpp`、`win/shot_burn.cpp`、`win/volkey_hook.cpp` 三个原生 TU。
- **软覆盖 / 条件覆盖（需 Pass 3 兜底或明确记录）**：`home_cards_cfg`（P2A 必做；P2E 兜底）、`preview_fluid`（P2E 可选）、`kbd_nav`（P2E 软覆盖）、`drag_out_bridge`/`drag_model`（P2B 条件）、`focus_link`（P2C 正文未点名）、`motion`（仅被点名未接线）。
- **需独立补代码的 PRD 缺口**：**12 组主缺口 + 2 项长尾**（见覆盖图 §3：F-03 Agents、F-01 Smooth schema/自定义 URL、X-10 GitHub feed、E-02 天气 UI、E-04 历史面板/剪贴板写图/马赛克文字、F-05 设置扩展、G-01 热键录制、X-09 托盘 Pin、C-06 后三卡片、E-03 壁纸面板、D-02 Wi-Fi/蓝牙、A-07 桌面全局菜单；长尾 B-02 Windows Search、C-04 通知实时订阅）。
- **需用户拍板/确认项**：**17 项**（覆盖图 §2 U-01..U-17，含 D-M0-1/D-M0-2、M3 四项、单主 HWND 多屏架构、A-03 `--trial` 语义、C-09 Stash 默认持久化、E-04 全屏遮罩 vs 面板、X-10 GitHub 端点域名、F-01 自定义 Header、硬件/账号/联网验收口径、破坏性测试授权、文档术语统一）。
- **PRD-STATUS**：当前 已完成 2 / 进行中 36 / 未开始 12；审计发现多处状态/备注滞后或错写（B-04 备注写成 Alt+Tab、F-03 备注写成联网扩展/自定义额度 URL、X-07/D-01 gliding/Esc 已实现但状态未更新、C-01/C-09/X-05/X-06/X-08 已有模块但标未开始等）。

## 关键风险提醒（交给协调者/Pass 3）

1. **`win/volkey_hook.cpp` 的 M3 结论是「观测受干扰/无法判定 OSD 抑制」**（`docs/verify/M3/spike-report.md` §3 归为不可行/待确认）；X-04 必须默认关、实验性，不得宣称「接管后无系统 OSD」。
2. **`home_cards_cfg` / `home_draw_cfg` 已交付但 main 仍调用 legacy `home_draw`/`home_hit`**；`run-pass2a.md` 已强制 P2A 接，若 Pass 2A 跳过必须由 Pass 3 兜底（否则 C-06 卡片开关不成立）。
3. **截图烧录会原地替换输入 PNG**：Pass 3 必须先保存唯一新文件、只对新文件 burn，绝不覆盖用户原图/历史原图；`tb_shot_save_png` 秒级命名且无独占创建，需自行防冲突；`shot_history.MAX_KEEP_DEFAULT=60` 与 PRD 默认 50 需用 `hist_new(50)` 对齐。
4. **沙箱双保险**：`settings.blood`/`home_store` 等 Blood 路径读 `APPDATA`/`LOCALAPPDATA` 环境变量，但 `win/comp_host.cpp settings_dir()` 用 `SHGetKnownFolderPath`、`win/win_enum.cpp appdata_dir()` 用 `SHGetFolderPathW`，**不认 env 重定向**；Pass 3 GUI 测试必须同时对真实 `%APPDATA%\Tidebar` 与 `%LOCALAPPDATA%\Tidebar` 做备份/恢复（copytree 于 `finally`），且 `m0_gate.py` 自身不备份，统一包在 `gui_run.py` 锁内。
5. **`run_prd_evidence.py` 不能传参**（`verify-m4-keys.py --run` 只会跑 selftest；`probe_volkey.py` 因 `probe_` 前缀不在白名单）；Pass 3 新脚本命名用 `tools/verify-pass3-*.py`，实机按键测试直接 `gui_run.py -- python tools/verify-m4-keys.py --run`（绝不 `--allow-win-l`）。
6. **A-03 `--trial` 当前不隐藏任务栏，`--uninstall` 未分派**：属真实功能/合约偏差，需用户/协调者拍板后再改，不要静默改坏 `verify-survival-cli.py`。
7. **所有 GUI 运行必须持 `E:/CodingXM/Tidebar/.collab/gui_run.py` 锁**（禁止嵌套）；`PYTHONUTF8=1`；日志被 `.gitignore` 忽略的 `m2/m1` 文件需 `git add -f` 或改用已跟踪 PNG/JSON 作证据。

## 子工具自检

- 本审计工作树 `git status` 保持干净；产出仅写主工作树 `.collab/prd-wave/` 共享路径，未在主工作树执行 `git add`/`git commit`。
