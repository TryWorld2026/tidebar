# Pass 2A integrator status（2026-12-29）

- 角色：PRD Integration Pass 2A integrator（Claude Code，独立子工作树 `C:/Users/18225/orca/workspaces/Tidebar/pass2a-int`）
- 分支：`TryWorld2026/pass2a-int`
- 基线 commit：`40beec0`（`test(m0): official 19/19 M0 gate evidence, quiet gate runner, evidence runner hardening & Pass 2 specs`；已含 S6e `home_draw_cfg/home_hit_cfg` `5f23c0e`、`notes_files` `26a7e0c`、`home_store`/`ics_local`/`panel_calendar`/`text_input`/`home_cards_cfg` 全部模块源码与契约）
- 集成 commit（最终 HEAD）：`0d64f71`（未 push / 未 merge main；46 files changed, 1796 insertions(+), 135 deletions(-)）
- 主工作树交接：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-PASS2A-RESULT.md`、本文件

## 完成内容

1. **Home 持久化（`home_store`）**：启动 `load_board(%APPDATA%\Tidebar\home.json)` / `load_events(events.json, legacy 只读)` / `ics_sources()` 缓存；Home 待办勾选与快速添加即 `save_board`；`--reset` 仅重置 settings 与 suppress_ghosts，不影响 home/events/ics/home_cards/notes 读取；`home.json` 2 待办跨完整 WM_CLOSE→重启后列表区像素 diff=0、文件未清空。
2. **原生文本输入（S1b）**：`package.blood` 追加 `win/text_input.cpp`；`main()` provide 链在 `bridge_power.Native` 内嵌 `tidebar.bridge_tin.Native`（保留 `bridge_na`/`bridge_clip_paste`/`bridge_power` 等全部 Pass 1 service）；`run_app` needs 追加；`prompt_and_add_home` 接 Home 添加行 710 与日历 F2/Enter；真实对话框弹出、Esc 取消不写盘均实机验证。
3. **C-07 字面 `.ics`**：新增 `ics_local_path/ics_sources/ics_merged_occs/ics_home_events/ics_append_plan`；日程类快速添加原子写 `%APPDATA%\Tidebar\Tidebar-local.ics`（`ics_local.build_local_with_new`，VEVENT + SUMMARY/DTSTART/DTEND/DTSTAMP/UID，物理行 ≤75 UTF-8 字节，追加保留旧事件）；Home 日程 tab 与日历月视图改用 `ics_local.expand_sources` 合并本地+外部只读候选（`calendar.ics` 永不改；叠加 legacy `events.json` 只读合并），主循环 2 s 节流轮询，绝不在 draw 读盘；实测删除/恢复 `.ics` 3 s 内列表清空/恢复。
4. **日历月视图面板（cmd 311 / `panel_id 13`）**：`win/comp_host.cpp`「面板与工具」末尾追加 `311 日历月视图`（13 项）；420×480 / 窗口 500×608；‹ ›/今天/选日/× 点击、方向键/PageUp/PageDown/F2/Enter/Esc、悬停；`pan_vis == 13` 用 `pf_vis.rect` 绘制；Esc 关闭回 456×116 bar。
5. **便签 `.md` 镜像（`notes_files`）**：`%LOCALAPPDATA%\Tidebar\notes\<stem>_<id>.md`，启动 seed + Board 保存点 dirty + 1.5 s debounce，`orphan_tidebar_files` 安全清理；预写 2 便签启动生成 2 文件，新增便签后 3 文件且含正文与元数据。
6. **Home 卡片开关/掩码（S6e）**：`home_cards.json`（默认 mask 191）；顶级「Home 卡片显示开关」子菜单（不占「面板与工具」；cmd 326–333，bit 与 `home_cards_cfg.card_mask` 一致，`MF_CHECKED` 镜像 `g_home_cards_mask`）；`tb_set_home_cards_mask` + `bridge.Win.set_home_cards_mask`；Home 命中/绘制切 `home_hit_cfg`/`home_draw_cfg(..., -1)`；实测关闭待办事项后标签+列表区 0 亮像素且点击无响应，重启/重开恢复。
7. **测试与证据**：新增 `tools/verify-pass2a-home.py`（74 项黑盒；子进程沙箱 `APPDATA`/`LOCALAPPDATA`，不碰用户真实配置/剪贴板，结束时核对真实目录 manifest 未变）；`verify-panels.py` / `verify-startmenu.py` 同步 13 项；`design/`、`m1/`、`m2/` 无关截图抖动已还原，`m0/` 官方门禁产物保留。

## 验证数字（本批最终构建 `blood build -o dist/tidebar.exe`，1.7 MB，PE 无 VCRUNTIME/MSVCP）

- `blood check` → `ok: check`
- `blood test --timeout 15` → **1557/1557 passed**（failed=0 skipped=0 refused=0）
- `tools/verify-pass2a-home.py` → **74/74**
- `tools/verify-panels.py` → **49/49**（13 项菜单 + 日历月视图 500×608 / bright=7919）
- `tools/verify-wave2-panels.py` → **23/23**
- `tools/verify-prd-p1.py` → **29/29**（Pass 1 不回归）
- `tools/verify-panel-motion.py` → **51/51**
- `tools/verify-startmenu.py` → **15/15**
- `tools/verify-taskbar.py` → **14/14**（安静单跑 idle CPU 0.031s；M0 第二次内 0.047s）
- `tools/verify-switcher.py` → **18/18**
- `tools/run_quiet_gate.py` → `tools/tests/m0_gate.py`：
  - 第一次：**18/19** — 唯一失败 `verify_taskbar_regression`（`idle_cpu_near_zero` 0.078s，当时其它 worker 并发 `blood test -k` 把 CPU 打到 99%）。
  - 第二次（等待其它 worker CPU 负载回落后，共享锁内）：**19/19** — taskbar 14/14（idle CPU 0.047s）、x01 52/52、a06 22/22、a05 26/26、x02 36/36、a04 9/9、motion 31/31、accent 59/59、palette 30/30、strength 26/26、sysinfo 15/15、license、PE、无 VC 运行时、单实例、200 周期零 GDI/USER 泄漏、3 预设像素全过。`docs/verify/m0/m0-gate-results.json`、`docs/verify/m0/m0-gate.log`、`docs/verify/gate-runs.json` 为第二次 19/19 事实（首次 18/19 如实记录于此）。
- `tools/check-license.py` → PASS（163 源文件 / 24 系统库白名单）
- `tools/check-prd-coverage.py` → PASS（50 ID 1:1；已完成=2，进行中=36，未开始=12，0 dangling）
- 所有实机测试均经共享 GUI 锁 `E:/CodingXM/Tidebar/.collab/gui_run.py --owner pass2a`，未在锁外启动/杀 `tidebar.exe`。

## 截图 / 证据

- `docs/verify/m2/p2a-home-persist.png`、`p2a-home-persist-restart.png`（跨完整重启同一列表，diff=0）
- `docs/verify/m2/p2a-home-schedule.png`（Home 日程 tab：本地 `Tidebar-local.ics` 12:30 午餐测试1230 + 外部 `calendar.ics` 09:00 外部订阅测试）
- `docs/verify/m2/p2a-home-quickadd-todo.png`、`p2a-home-quickadd-event.png`、`p2a-home-note-add.png`
- `docs/verify/m2/p2a-home-mask-todo-off.png`（关闭待办事项后标签+列表区不绘制）
- `docs/verify/m2/p2a-calendar.png`（日历月视图 420×480，选中今天：2 项日程；30 日事件圆点）
- `docs/verify/m2/p2a-dialog.png`（真实原生 `TidebarTextInput` 对话框「添加到今天」）
- `docs/verify/m1/panel-calendar.png`（verify-panels 13 项面板巡览）
- 官方门禁产物：`docs/verify/m0/`（m0-gate.log / m0-gate-results.json / verify-*.log / 预设与 backdrop 图更新）；`docs/verify/gate-runs.json`

## 文档更新

- `docs/PRD-STATUS.md`：C-06 / C-07 备注追加 Pass 2A 接线事实、真实文件/测试/截图清单与剩余缺口；两项保持「进行中」，未新增「已完成」；A-10 未动。`check-prd-coverage.py` PASS。
- `docs/SMOOTH-PARITY.md`：追加「9. PRD Pass 2A 集成记录」。
- 工作树 `.collab/prd-wave/CONTRACT-PASS2A-RESULT.md`（并复制到主工作树）与主工作树 `status/pass2a-integrator.md`（本文件）。

## 剩余 / 风险 / 诚实边界

- **C-06 仍缺**：Home 内便签/待办编辑、改色、删除 UI（数据层 `notes`/`todo_edit`/`note_edit` 已备）；快捷笔记/天气/系统状态卡片本体与禁用后空位回填（S6e 固定槽位）；多便签 Markdown 预览 UI；Home 日程行宿主动作 700–703。
- **C-07 仍缺**：日历事件点击/编辑/删除、提醒通知、周视图；`Tidebar-local.ics` 仅基础 VEVENT（无 RRULE/VALARM/TZID），外部订阅沿用 `calendar.parse_ics` 限制（忽略 TZID/Z）；日历 Enter 与 F2 同义（无独立键盘光标）；`PageUp/PageDown` 翻月后选中日落到新月 1 日（模块行为）。
- **设计决定**：快速添加日程仅写 `Tidebar-local.ics`（不再写 `events.json`），避免与 legacy `events.json` 只读合并重复；`prompt_and_add_home` 因而不含 `mut custom` 参数（与 S1b 原签名略异，详见 `CONTRACT-PASS2A-RESULT.md` §7）。
- **未接**：Stash（cmd 312 / panel_id 14）、pill 313、system 314、onboarding 315 等后续编号均未动；`MENU-IDS.md` 无需修改（311 与 325–333 已登记）。
- **测试环境**：并发 worker 的 `blood test -k` 会把 CPU 打满并导致 `verify-taskbar` idle CPU 抖动（首次 m0 18/19）；最终 19/19 是在负载回落后取得。`win_enum.cpp` 的 `pins.txt` 与 `tb_open_settings_folder` 仍用真实 `%APPDATA%`（`TIDEBAR_NO_IMPORT=1` + `--reset` 下无读写），其它新增路径全部读 env，沙箱重定向有效。
