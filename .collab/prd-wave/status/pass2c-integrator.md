# Pass 2C integrator 交付报告

- 工作树：`C:/Users/18225/orca/workspaces/Tidebar/pass2c-int`（分支 `TryWorld2026/pass2c-int`，无 push / 无 merge main / 无 PR）
- 基线 commit：`5c29191`（`Merge pull request #5 from TryWorld2026/pr/pass2b-int`）
- 集成 commit：`753dfef`（代码 + 文档 + M0 证据 + p2c 截图 + 新测试脚本，49 文件）
- 交付日期：2026-12-29

## 1. 本批完成范围（四大块）

1. **中央液态胶囊 C-01 + 事件源**：surface 13 上屏（`panel_pill.placement/target_size_h/latched_card_h/draw_state/hit/click_action` + `pill` 状态机 tick）；默认**事件驱动**（无事件 `WIN0` 456×116，实测）；Dock 顶级 `cmd 313` 三态（1 事件 / 2 常显极简 / 0 关）+ `pill.json` + 独立勾选 `g_pill_menu_checked`；C-05 验证码剪贴板识别 → Code 卡（点击复制原文并 dismiss，Dedup 10 分钟抑制、零落盘/零日志）；C-03 计时/番茄完成 → Timer 卡 + `focus_aux` 提示音 + `cmd 319` 开关；E-02 复用 60 s `battery_alert` 20/10 → Timer 优先级卡；F-02 每 5 分钟本地 AI 用量 → `ai_remind`（85/100/75，60 s 节流）→ Notification 卡（DND 丢弃）。
2. **G-03 i18n**：`settings.lang` 持久化（`persist` 增 `cur_lang` / 设置面板语言格 / 600 ms 热重载）；`Win.user_locale → i18n_store.resolve_lang → push_menu_labels`（`tb_set_menu_labels` 标签表 + C++ `loc_append/loc_str`）；zh-CN 清空表保持旧中文逐字符一致；Home/Quick/Notify/Timer/AI 五面板 `*_draw_lang(..., set_lang)`。
3. **G-01 快捷键表**：`tb_hotkeys_allow` per-vk allow mask + `K_PLAIN_COMBO=10` + `CFG_PLAIN_TABLE=128`；`hk_load/hk_save/hk_apply/hk_event_combo` + 启动加载 `hotkeys.json`；主循环 `hotkey_table.should_handle` 分发 32 个默认动作；`switcher_run(..., hk_table) -> bool` 模态内恢复键 + 退出 `hk_apply`；`ACT_RESTORE_ALL` 模型/文件不可禁用。
4. **S5b/S5c 音频与 Quick 扩展**：`panel_audio.draw2/hit2` + 新增 `panel_id == 12` 完整事件分支（麦克风药丸 240、输出默认切换、主/行音量、行静音、↑↓/M/Esc，`cmd 310` 改 `set_key_mode(1)`）；Quick 第 2 页（`quick_page`、`hit_page/draw_page_lang`）+ `quick_ext` 9 磁贴 qid 920..928；452 项子菜单仍 14 项。

## 2. 门禁精确数字（最终 `dist/tidebar.exe`，2.45 MB，PE 无 VCRUNTIME/MSVCP/MSVCR）

- `blood check` → `ok: check`
- `blood test --timeout 30` → **1934/1934**（listed=0 picked=1934 executed=1934 passed=1934 failed=0 skipped=0 refused=0；基线 1929 + 5 条 Pass 2C 纯逻辑测试）
- `blood build -o dist/tidebar.exe` → ok
- 新测试（GUI 锁 `gui_run.py --owner pass2c` 内）：
  - `tools/verify-pass2c-parity.py` → **33 passed, 0 failed**
  - `tools/verify-pass2c-i18n.py` → **16 passed, 0 failed**
  - `tools/verify-pass2c-hotkeys.py` → **15 passed, 0 failed**
- 回归（GUI 锁内）：
  - `tools/verify-panels.py` **52/52**
  - `tools/verify-startmenu.py` **15/15**
  - `tools/verify-wave2-panels.py` **23/23**
  - `tools/verify-prd-p1.py` **29/29**
  - `tools/verify-pass2a-home.py` **74/74**
  - `tools/verify-pass2b-panels.py` **70/70**
  - `tools/verify-panel-motion.py` **51/51**
  - `tools/verify-motion.py` **31/31**
  - `tools/verify-taskbar.py` **14/14**（idle CPU 0.016 s / 3 s）
  - `tools/verify-x02.py` **36/36**
  - `tools/verify-switcher.py` **18/18**
  - `tools/verify-x07-parity.py` **13/13**
  - `tools/verify-prd-wave.py` **19 passed / 1 skipped / 0 failed**（旧 C-06 探测 SKIP，与 2B 相同）
- 官方 M0：`tools/run_quiet_gate.py` → `tools/tests/m0_gate.py` **19/19**（`docs/verify/m0/m0-gate-results.json` / `gate-runs.json` 已更新）
- `tools/check-license.py` PASS（189 源文件 / 24 系统库）
- `tools/check-prd-coverage.py` PASS（50 ID；已完成=2、进行中=41、未开始=7、受限交付=0、Spike 待定=0；0 dangling）
- `tools/verify-m7-statusline-gate.py`：**未跑**（`--statusline` 快路径未接，直接运行会落入 GUI 启动挂起；按执行令留 Pass 2D）

## 3. 截图清单（`docs/verify/m2/`）

`p2c-pill-idle.png`（cmd 313 always 空闲胶囊 456×176）、`p2c-pill-code.png`（验证码 Code 卡 460×260）、`p2c-quick-main.png` / `p2c-quick-ext.png`（Quick 第 1/2 页）、`p2c-quick-zh.png` / `p2c-quick-en.png`（Quick 中英基线）、`p2c-audio-mixer.png`（音频 `draw2`）、`p2c-home-zh.png` / `p2c-home-en.png`（Home 中英基线）、`p2c-hotkey-focus.png`（Ctrl+Alt+F 打开计时面板）。官方 M0 产物 `docs/verify/m0/*`（含 3 预设 rest/hover）已随本批更新提交。无关的 `design/`、`docs/verify/m1/`、旧 `m2`/`prd-wave` 截图经 `git checkout --` 还原，未混入提交。

## 4. 未完成 / 风险 / 留给后续

- **胶囊**：默认事件驱动（非常驻主岛；常显仅 cmd 313 第二档，PRD 常驻形态口径差已记录）；媒体曲目变化与音量 OSD 事件源未接（800 ms GSMTC `poll()` 影响 idle CPU 门禁）；`pill_tick` 为线性 180 ms（未换 Spring）；多屏/多显示器胶囊未做。
- **C-05**：仅剪贴板文本来源（通知中心文本未接）；未做多验证码并发/跨环境零落盘压力测试；实机测试用合成文本，隐私断言覆盖本次日志与沙箱目录。
- **G-01**：设置页 36 项快捷键表与录制 UI（`hotkey_record`）未接，留 Pass 3B；`hk_save` 尚无 UI 调用（`hotkeys.json` 由启动读取，热改需重启）；`ACT_ALTTAB_ALL` 暂复用普通切换器；`ACT_CUSTOM_*` 无动作；若用户把恢复键改到其它组合，旧 `Ctrl+Alt+Shift+R` 在钩子顶部仍被吞（边界）。
- **G-03**：菜单本地化覆盖 70 真实 cmd + 21 伪 id，面板覆盖 Home/Quick/Notify/Timer/AI；设置中心、剪贴板、截图、Stash、系统详情、音频、日历等面板静态文案与对话框仍未本地化；Quick 扩展页 9 磁贴标题/副标题仍中文；`i18n` 8..15 回退英文；系统 UI 语言运行中变更需重启解析；zh-CN 使用宿主内建中文串（与旧菜单逐字一致）。
- **音频**：自动测试不真实点击麦克风静音/输出切换（不改用户系统音频状态）；本机仅 1 个输出端点，多端点切换未实测；`verify-panels.py` 音频期望尺寸保持 440×500。
- **测试环境**：`win_enum.cpp` ghost 固定项读真实 `%APPDATA%\Tidebar\pins.txt`（不认 env）；不带 `--reset` 的测试需临时移开真实配置目录并原样恢复（`verify-pass2c-i18n.py` 已内置，真实配置按内容哈希比对）。
