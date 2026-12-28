# B4c status — M3 Spike 汇总报告 + 新功能实机验收 `tools/verify-prd-wave.py`

状态：**交付完成**（2026-12-29）；未运行 `verify-prd-wave.py` 实机套件（按铁律不启动 Tidebar）；`vol-osd.md` 尚不存在，报告已将 X-04 标为待实测并支持 B2 落地后一键自动重生成。
分支：`TryWorld2026/b4-soak-release`（`git merge main` 快进到 `51540cc`；本任务提交 `46f02af`）。
契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-B4C-ACCEPT-M3.md`

## 交付文件（仅此 3 个新文件；未改 src / win / package.blood / main.blood / 已有 verify 脚本 / PRD-STATUS.md）
- `tools/make_m3_report.py` — 确定性 M3 汇总报告生成器（读 tray.md / sys-ext.md / notify.md / vol-osd.md；无时间戳；源哈希 + 原文/日志代码块摘录 + 实现状态 + `ms-settings:` 兜底合规扫描 + 用户确认清单；`--out` / `--spikes-dir` / `--repo-root`）。
- `docs/verify/M3/spike-report.md` — PRD M3 硬门禁指定路径产物（342 行，sha256 `f2a7025a3ffbeb06f989b5043a0a1626cb609b942070bb64b472b93f52cae761`，两次生成一致）。
- `tools/verify-prd-wave.py` — 本轮新接功能实机黑盒验收套件（模块化、容错 SKIP 非 FAIL，`--strict-new` 让 SKIP 变失败，`--selftest` 纯逻辑 13/13 PASS，`--skip-home/--skip-panels/--skip-settings/--skip-alt-tab`，产物到 `docs/verify/prd-wave/`）。

## 验证记录
- `python -m py_compile tools/make_m3_report.py tools/verify-prd-wave.py` → OK
- `python tools/make_m3_report.py` ×2 → 同 SHA-256 `f2a7025a3ffbeb06f989b5043a0a1626cb609b942070bb64b472b93f52cae761`；`--spikes-dir` 临时伪 `vol-osd.md` 测试通过（自动分类「不可行（附替代交互方案，待用户确认）」+ 提取 `baseline_osd…` 日志块；临时文件已删）
- `python tools/verify-prd-wave.py --selftest` → **`SELFTEST PASS 13/13`**；`--help` → OK
- **未运行** 实机 `verify-prd-wave.py`（不启动 tidebar.exe；留给 lead 安静桌面执行）

## 报告结论摘要（当前 docs/verify/M3/spike-report.md）
- D-03 托盘托管：**受限可用（附限制）** — NIM_ADD/v4 回调可用；UIA 枚举/开合溢出/Invoke 真实 NIN_SELECT 可用；无法无注入拦截第三方回调/无像素/无第三方右键悬浮。
- X-04 音量键/原生 OSD：**待实测（vol-osd.md 尚未生成）** — 不预判、不静默降级；B2 落地后 `python tools/make_m3_report.py` 自动纳入。
- D-02/X-08：**原生可用（部分受限）** — Wi-Fi 读取/蓝牙 Radio round-trip/音量静音/端点枚举/电源计划可用；亮度 `tb_brightness_get()=-1`（本机无 DDC/CI）；`IPolicyConfig` 仅单端点同设备回读验证。
- C-04 通知：**受限可用（附限制）** — 未打包进程 `UserNotificationListener` Allowed、172ms 读 7 条；`RequestAccessAsync`/Denied 未实测；仅当前 Action Center Toast + ToastGeneric 文本。
- 合规扫描：8 处真实 `ms-settings:`/`open_settings` 入口（C-04 通知设置明确授权引导 3 处；S3 卸载兜底 2 处；`open_settings_folder` 非系统设置降级 3 处）；**无「仅打开设置页冒充功能完成」**；M3 四项在 `docs/verify/decisions.md` 均无确认记录 → 全部标「未确认（待用户确认）」；已过滤 i18n 键、search 深链、测试断言。
- 报告明确写「本报告不代用户确认」；§7 给出逐项 checkbox 与确认后重跑流程（脚本仅在 `decisions.md` 出现“已确认 + 项 ID”才标记已确认）。

## verify-prd-wave 设计要点
- 环境：`TIDEBAR_NO_IMPORT=1`、`TIDEBAR_TEST_CLASS=DockProbeWindowClass`、`TIDEBAR_TEST_KEYS=1`；4 个 dummy 副本（DPI 逻辑坐标换算，150% 屏幕不越界）；备份/恢复 `%APPDATA%\Tidebar`；最小化/恢复 Orca；不读写剪贴板。
- Dock 菜单：自研 `dock_menu_ours()`（右键时钟中心 `w-350 DIP`，兼容多 app 槽位；`verify-panels.P.open_panel` 的固定 x 在有 dummy 时会点到应用槽）+ `GetSubMenu` 递归 dump 全部顶级/子菜单标签 + fuzzy（exact→prefix→substring）匹配 + 逐级 hover/点击。
- A Alt+Tab：复用 `verify-switcher.py`（`layout_for/wait_overlay/wait_bar/sw_list/focus/key_*`）；未打开 SKIP、Tab 无变化 FAIL、Esc 后焦点未归还 SKIP（`--strict-new` 算失败）。
- B Home C-06：点 id 710 输入 `verifytodo`+Enter → 无 `home.json` 则 SKIP("home.json not written by build")；接线后按 `notes.Board` schema 预写 2 条中文待办（`买牛奶`/`写周报`）→ 重启截图差异/亮像素 → 点首行 → `home.json` `done=true` 落盘 → 再重启仍保留 `写周报` 且界面有差异。
- C 新面板：音频混音器 / 日历月视图 / Stash 暂存架 / 系统详情-Top；尺寸从 `src/panel_*.blood` `pub const W/H` 解析，期望窗口 `(max(bar_content,W)+80) × (56+60+H+12)`；菜单缺失或未展开 SKIP，展开后尺寸/亮度/关闭错误 FAIL。
- D F-05 设置：按 `panel_settings.blood`（`CTRL_X/CTRL_W/SEG_PAD/ROW_Y0/ROW_H`）+ `settings_map.blood`（`IT_PRESET` 首行 3 档）计算 `seg_rect(0,1,3)` 中心≈(483,94)；点后 `settings.json preset` 0→1→0；文件无变化 SKIP（S7 宿主接线未合入）。
- 当前 main@51540cc 预期：A 打开/Tab PASS（Esc 焦点视 Hub 合入情况 PASS/SKIP）；B/C/D 各 SKIP（S1/S7/S5/S6/panel_sys 尚未合入）；无 FAIL → 默认退出 0；`--strict-new` 退出 1。

## 待办（lead）
1. 跑 `python tools/verify-prd-wave.py --selftest` 后，在安静桌面执行 `python tools/verify-prd-wave.py`（产物 `docs/verify/prd-wave/`）；最终门禁用 `--strict-new`。
2. B2 交付 `vol-osd.md` 后重跑 `python tools/make_m3_report.py` 并复核 §3 自动提取结果。
3. 用户逐项确认 M3 四口径后，把用户原话与时间写入 `docs/verify/decisions.md`（含“已确认 D-03/D-02/C-04/X-04”）并重跑 `make_m3_report.py`。
