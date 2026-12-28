# CONTRACT — B4c：M3 四 Spike 汇总报告（PRD M3 硬门禁）+ 新功能实机验收 `tools/verify-prd-wave.py`

> 子工作树：`TryWorld2026/b4-soak-release`（先 `git merge main` 对齐到 `51540cc`，本任务提交 `46f02af`）
> 提交：`46f02af feat(m3-accept): deterministic M3 spike report + PRD-wave black-box acceptance suite`
> 新增文件（仅此 3 个，未改 src / win / package.blood / main.blood / 已有 verify 脚本 / docs/PRD-STATUS.md）：
> - `tools/make_m3_report.py`（M3 汇总报告确定性生成器）
> - `docs/verify/M3/spike-report.md`（PRD M3 指定路径，由上面脚本生成；sha256 `f2a7025a3ffbeb06f989b5043a0a1626cb609b942070bb64b472b93f52cae761`）
> - `tools/verify-prd-wave.py`（新功能实机黑盒验收套件，容错 SKIP / `--selftest`）
> 状态文件：`E:/CodingXM/Tidebar/.collab/prd-wave/status/b4c-accept-m3.md`

---

## 0. 交付 A：M3 汇总报告

### 0.1 生成命令

```powershell
python tools/make_m3_report.py
# 可选：
python tools/make_m3_report.py --out docs/verify/M3/spike-report.md --spikes-dir E:/CodingXM/Tidebar/docs/verify/spikes
```

- 输出固定为 `docs/verify/M3/spike-report.md`（大写 M3，PRD M3 原文路径）。
- **确定性**：无时间戳；内容由源文件内容（含 SHA-256[:16]/行数）与仓库文件存在性决定；同输入两次生成 SHA-256 完全一致（实测 `f2a7025a…` 两次相同）。
- 四份源查找顺序：`--spikes-dir`（若指定）→ 主工作树 `E:/CodingXM/Tidebar/docs/verify/spikes/` → 本仓库 `docs/verify/spikes/` → B2 工作树 `.../b2-code-spike/docs/verify/spikes/`；多副本取最新 mtime。当前 `tray.md / sys-ext.md / notify.md` 已读取；`vol-osd.md` 尚不存在。
- **B2 的 `vol-osd.md` 落地后**：只需重跑 `python tools/make_m3_report.py`，§0/§1/§3 自动更新（已用临时伪 `vol-osd.md` 实测：脚本可自动识别「不可行/受限可用/原生可用」分类、提取 `baseline_osd=… suppressed_osd=… restored=…` 日志块与结论行；当前提交的报告如实写「待 vol-osd.md 实测数据更新」，不预判结果）。

### 0.2 报告结构（`docs/verify/M3/spike-report.md`，342 行）

1. 头部：PRD M3 硬门禁原文 + 用户确认总状态（当前 **未确认**）。
2. §0 数据源与确定性信息（存在性/行数/sha256/采用路径）。
3. §1 汇总结论表：D-03 / X-04 / D-02·X-08 / C-04 四行 ×（结论分类 / 关键实测证据 / 当前 Tidebar 实现状态 / 限制与降级方案 / 待用户确认的替代口径）。
   - **D-03 托盘托管**：受限可用（附限制）— `NIM_ADD`/v4 回调可用；UIA 枚举/打开关闭溢出窗口/`Invoke` 真实 `NIN_SELECT` 可用；无注入无法拦截第三方回调、无图标像素、第三方右键/悬停未暴露。
   - **X-04 音量键/原生 OSD**：当前「待实测（`vol-osd.md` 尚未生成）」；PRD §7.2 待选方案已列，不预判、不静默降级。
   - **D-02 / X-08**：原生可用（部分受限：本机无 DDC/CI 亮度 `tb_brightness_get()=-1`；`IPolicyConfig` 仅单端点同设备回读验证；仅 1 个电源方案）。
   - **C-04 通知**：受限可用（本机未打包进程 `UserNotificationListener` Allowed、172ms 读 7 条；`RequestAccessAsync` 授权弹窗/Denied 未实测；仅当前 Action Center Toast + ToastGeneric 文本）。
4. §2–§5 每项细节：结论/证据/当前实现状态/限制/降级方案/待确认口径 + 从源文档自动提取的关键原文行 + 原始 probe 日志代码块摘录（tray: `NIM_ADD ok=1` / `NIN_SELECT` / UIA 日志；sys-ext: probe 输出 + BT round-trip；notify: `access_status` / `notifications: count`）。
5. §6 **PRD「未经用户确认不得静默降级为仅打开设置页」合规检查清单**：
   - §6.1 生成时扫描 `src/`、`win/` 得到 8 处真实入口（已过滤 `i18n.blood` 翻译键、`search.blood` 用户输入深链、测试断言）：`win/notify_host.cpp:567` + `src/main.blood:2488` + `src/notify_bridge.blood:50`（C-04 未授权/被拒时的诚实授权引导 `ms-settings:notifications`，标「待用户确认」）；`src/shortcuts.blood:54/601`（卸载兜底 `ms-settings:appsfeatures`，标「待用户确认（A-10/S3）」）；`open_settings_folder` 三处（打开本机配置文件夹，非系统设置降级，标「无需确认（如实说明）」）。
   - §6.2 各 M3 项的允许降级方案表，全部标「否（未以跳设置页替代）」。
   - §6.3 合规结论：未出现「仅打开设置页冒充功能完成」；但 M3 四项均未获用户确认，保持「待用户确认」。
6. §7 向用户逐项汇报与确认清单（4 个 checkbox；确认后把用户原话写进 `docs/verify/decisions.md` 并重跑脚本；脚本会保守检测 `decisions.md` 中「已确认 + 项 ID」才标记为已确认）。
7. §8 复现命令。

**诚实声明**：本报告**没有**声称用户已确认任何替代交互；`docs/verify/decisions.md` 当前无 M3 确认记录，全部项保持未确认状态。lead/用户逐项确认后需在 `decisions.md` 追加确认原话与时间并重跑 `make_m3_report.py`。

---

## 1. 交付 B：`tools/verify-prd-wave.py`（实机黑盒验收）

### 1.1 命令

```powershell
python tools/verify-prd-wave.py --selftest        # 纯逻辑自检，不启动 Tidebar（13/13 PASS）
python tools/verify-prd-wave.py                   # 实机全套（安静桌面；自动最小化/恢复 Orca）
python tools/verify-prd-wave.py --strict-new      # 最终门禁：SKIP 也算失败（非 0 退出）
python tools/verify-prd-wave.py --skip-home       # 可单独跳过 A/B/C/D 任一组
```

- 产物：截图与 `verify-prd-wave.log` 默认写 `docs/verify/prd-wave/`（`--out-dir` 可改；当前仓库尚未运行，无产物目录）。
- 退出码：`failed == 0` → 0（默认容忍 SKIP 便于分批跑）；`--strict-new` 时存在 SKIP 或 FAIL → 1；任何 FAIL 始终 → 1。
- 输出：`SUMMARY {passed} passed, {skipped} skipped, {failed} failed`。
- 环境：`TIDEBAR_NO_IMPORT=1`、`TIDEBAR_TEST_CLASS=DockProbeWindowClass`、`TIDEBAR_TEST_KEYS=1`；启动 `dist/tidebar.exe --reset`；备份并在 finally 还原 `%APPDATA%\Tidebar`；dummy 为 4 个 `dummy_window.cpp` 副本（`PRDWaveAlpha..Delta`，DPI 逻辑坐标换算同 soak_stability，150% 屏不越界）；不读写剪贴板；Orca 窗口最小化/恢复（同 soak_stability，`--no-minimize-orca` 可关）。

### 1.2 检查项（独立函数，容错 SKIP，打开后行为错误才 FAIL）

| 组 | 检查 | 判定 |
|---|---|---|
| A `check_alt_tab` | M4/X-07：聚焦 dummy → `key_down(Alt)+Tab` 打开 overlay（复用 `verify-switcher.py` 的 `layout_for/wait_overlay/wait_bar/sw_list/focus/key_*`）→ Tab 切换选中（前后截图整窗像素差 > 150）→ Esc 取消 + 松开 Alt → `GetForegroundWindow() == 打开前 dummy` | overlay 未打开 → SKIP；Tab 帧不变 → FAIL；Esc 后 overlay 未收 → FAIL；Esc 后焦点未归还 → **SKIP**（标注“Esc focus-return not yet merged”，`--strict-new` 时算失败） |
| B `check_home_persistence` | C-06：清空配置启动 → 打开 Home → 点底部「添加到今天」（`panel_home.ADD_*`，id 710）输入 `verifytodo`+Enter → 关 Tidebar；若 `home.json` 不存在 → **SKIP("home.json not written by build")**。存在则用 `notes.Board` 真实 schema 预写 2 条中文待办（`买牛奶`/`写周报`，字段 `next_todo_id,next_note_id,todos[{id,text,done,priority,due_day,created_day}],notes`；来源 `src/notes.blood:22-44` + S1 `CONTRACT-S1-HOME-DATA.md §1.3`/`src/home_store.blood::board_to_json`）→ 重启打开 Home：列表区域亮像素 > 200 且与空态截图差异 > 250 → 点第一行（id 1，priority 1 排首）→ 关 Tidebar 读 `home.json`：`id 1 done=true` 且文本仍在 → 再重启打开 Home：`写周报` 仍在 `home.json` 且列表仍亮/与勾选前截图有差 | 未写 `home.json` → SKIP 整组；已接线但勾选不落盘/重启丢失/列表空白 → FAIL（逐条 check） |
| C `check_new_panels` | 打开 Dock 右键菜单（时钟中心 `w-350 DIP`，兼容多 app 槽位）→ `GetSubMenu` 递归 dump 全部顶级/子菜单标签 → 关键词 fuzzy 匹配：音频混音器(`panel_audio.blood`, 440×500)、日历月视图(`panel_calendar.blood`, 420×480)、Stash 暂存架(`panel_stash.blood`, 480×460)、系统详情/Top(`panel_sys.blood`；无源文件时 SKIP) → 点击打开 → 期望窗口 `(max(bar_content, W)+80) × (56+60+H+12) DIP`（随空闲 bar 实际宽度动态计算）→ 面板区域亮像素阈值（audio 500 / calendar 900 / stash 500 / sys 350）→ Esc/点击 bar 收起 | 菜单项/panel 源缺失 → SKIP；点击后窗口未展开（尺寸未出现）→ SKIP；展开但尺寸偏差 > 4 DIP、亮度不足、关不掉 → FAIL |
| D `check_settings_inplace` | F-05/S7：打开 设置（640×440）→ 点击外观预设第 1 段（`settings_map IT_PRESET` 为外观首行、3 选项；`seg_rect(0,opt,3)` 中心 = `CTRL_X+SEG_PAD+(opt+0.5)*(CTRL_W-2*SEG_PAD)/3` ≈ (483, 94)，从 `panel_settings.blood` 常量解析）→ 读 `%APPDATA%\Tidebar\settings.json` 断言 `preset` 从 0→1 → 点回段 0 断言回写 0 | 打开后 `settings.json` 缺失或 `preset` 未变（S7 宿主接线未合入）→ SKIP；已写入但值不符/回写失败 → FAIL |

### 1.3 `--selftest`（实测 13/13 PASS，未启动任何 GUI）

覆盖：从仓库源码解析 `panel_audio=(440,500)`、`panel_settings=(640,440)`、`panel_home=(600,560)`；窗口尺寸公式 `(440x500, bar 376) -> (520, 628)`；菜单 fuzzy 匹配 exact/prefix/substring/miss；`home_fixture_board` 与 `notes.Board` schema 一致含 2 条中文待办；`home_geometry()` 解析（`LIST_Y=222, ADD_Y=518, TODO_VISIBLE=5`）；settings 预设 opt=1 点击点 ≈(483,94) 在面板内；退出码策略（默认容忍 SKIP、`--strict-new` SKIP→1、FAIL→1）；argparse 标志。

### 1.4 当前构建上的预期（尚未运行 GUI，按已合并源码判断）

当前 `main@51540cc` 尚未合入 S1（`home_store`/`panel_calendar`/main 补丁）、S7 宿主接线（main 仍调旧 `panel_settings.hit/draw`）、S5/S6 面板菜单项与 `panel_sys`。因此首次实机跑预计：
- A Alt+Tab：打开/Tab 移动应 PASS；Esc 焦点归还若 Hub 未合入则 SKIP。
- B Home：`home.json not written by build` → SKIP。
- C 新面板：菜单项不存在（或存在但未接线）→ 各 SKIP。
- D 设置：`settings.json` 未变化 → SKIP。
- 全套无 FAIL → 默认退出 0；`--strict-new` 退出 1（提示尚未全接线）。S1/S7/S5/S6/系统详情 合入后重跑自动转为 PASS。

---

## 2. 本 worker 验证记录（遵守不运行 Tidebar 铁律）

- `python -m py_compile tools/make_m3_report.py tools/verify-prd-wave.py` → OK。
- `python tools/make_m3_report.py` 两次 → 相同 SHA-256 `f2a7025a3ffbeb06f989b5043a0a1626cb609b942070bb64b472b93f52cae761`（342 行，24 KB）；`--spikes-dir` 临时伪 `vol-osd.md` 测试 → 自动识别「不可行（附替代交互方案，待用户确认）」并提取 `baseline_osd=…` 日志；临时目录已删。
- `python tools/verify-prd-wave.py --selftest` → `SELFTEST PASS 13/13`；`--help` → OK。
- **未执行** `python tools/verify-prd-wave.py`（会启动 `tidebar.exe` + 模拟输入/Alt+Tab；按铁律留给 lead 在独占 GUI 环境运行）。

---

## 3. 给 lead 的执行顺序

1. **现在**：`python tools/verify-prd-wave.py --selftest`；安静桌面跑 `python tools/verify-prd-wave.py`（查看哪些 SKIP 对应未合入批次；无 FAIL 即退出 0）。产物在 `docs/verify/prd-wave/`。
2. **B2 的 `vol-osd.md` 落地后**：`python tools/make_m3_report.py` → `docs/verify/M3/spike-report.md` 自动更新 §0/§1/§3（检查 X-04 自动分类与日志摘录，按需人工核对措辞后提交）。
3. **S1/S7/S5/S6/系统详情 合入并重新 `blood build` 后**：重跑 `python tools/verify-prd-wave.py`（期望 Home/面板/设置转 PASS；若某面板或设置失败按 FAIL 项定位）。
4. **最终门禁**：`python tools/verify-prd-wave.py --strict-new`（任何 SKIP/FAIL 非 0）。
5. **用户逐项确认 M3 四口径**后：在 `docs/verify/decisions.md` 追加用户原话+时间（含“已确认 D-03 / D-02 / C-04 / X-04”），重跑 `make_m3_report.py` 使 §6/§7 标记为已确认。

## 4. 已知限制

- Home 持久化检测依赖 S1 的「添加到今天」(id 710) 输入流写 `home.json`；若 S1 改了 id 710/输入方式，需同步更新 `check_home_persistence` 的检测段（fixture 断言部分仍适用）。
- Home 像素断言阈值（亮像素/差异像素）按深色主题默认字体估计；如主题默认改为浅色或面板尺寸大改，请按 `home-empty.png / home-fixture.png / home-after-toggle.png` 调整阈值（阈值都在 `check_home_persistence` 内显式写出）。
- 面板期望尺寸从源文件 `pub const W/H` 解析；`panel_calendar`/`panel_stash` 尚未合入源码时用契约回退尺寸（420×480 / 480×460）；`panel_sys` 无源码时 SKIP 以先确认菜单项是否已出现。
- Settings 检查假定外观页第一项为 `IT_PRESET`（3 档）且页 0；随 `settings_map.blood` 常量变化会自动重算点坐标，但若行顺序改变需更新 `settings_click_point` 的 `row k=0`。
- `verify-prd-wave.py` 的 Alt+Tab skip/fail 语义：未打开=SKIP，打开后 Tab 不动/关不掉=FAIL，Esc 焦点未归还=SKIP（`--strict-new` 算失败）。
