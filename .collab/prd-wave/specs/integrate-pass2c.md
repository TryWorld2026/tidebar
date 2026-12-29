你是 Tidebar PRD 冲刺的**集成 worker（Pass 2C，全新上下文）**。基线是 Pass 2B 已由协调者合并到 `main` 的版本（已含 Pass 1、Pass 2A、Pass 2B 的所有已接线成果）。本批接线四大块：
1. **中央液态胶囊 Pill（PRD `C-01`）** 上屏 + 各事件源接入（验证码识别 `C-05`、电池低电 `E-02`、计时到点、AI 额度提醒 `F-02` 接进胶囊队列轮播）；
2. **i18n 多语言落地（`G-03`）**：`settings.lang` 持久化 + 右键菜单文案本地化推送 + Home/Quick/Notify/Timer/AI 面板 `*_draw_lang` 联动语言；
3. **G-01 快捷键表与“交还 Windows”**：`hotkey_table` 过滤与 per-key 钩子放行 + `hotkeys.json` 持久化（紧急恢复键 `Ctrl+Alt+Shift+R` 永远不可禁用）；
4. **音频与 Quick 扩展收尾**：S5b `panel_audio` 麦克风静音/输出设备切换（`hit2/draw2`）+ S5c Quick 第 2 页 X-08 扩展磁贴接入（`quick_page` 与 `qid 920..928` 分发）。

## 严格纪律
1. 先读主工作树共享绝对路径下的前批结果契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-PASS1-RESULT.md`、`CONTRACT-PASS2A-RESULT.md`、`CONTRACT-PASS2B-RESULT.md`（若某文件不存在说明该批还没交接，读 status/ 与 `src/main.blood` 实际代码确认现状即可）。**不要覆盖前面批次已接好的变量、helper、菜单项和分支**（只追加/精确替换指定的调用点）。
2. 你拥有本工作树的 `src/main.blood`、`package.blood`、`win/comp_host.cpp`、`win/hotkeys.cpp`、`win/native.h`、`src/bridge.blood`、`src/hotkeys.blood`、`src/hotkeys_bridge.blood`（需要 per-key 桥声明时）、`tools/verify-*.py`（同步菜单/尺寸断言）、`docs/PRD-STATUS.md`、`docs/SMOOTH-PARITY.md` 与新建测试脚本/截图。不改 `pill.blood`、`motion.blood`、`panel_pill.blood`、`i18n*.blood`、`hotkey_table.blood` 等已验证模块的内部逻辑（按真实源码 public 签名调用）。
3. **合并铁律**：`package.blood` `c_sources` 只追加新 TU（`win/statusline_host` 属下一批本批别加；本批如接 `focus_aux.cpp` 则加 `"win/focus_aux.cpp"`），`libs` 不动；`main()` 的 `provide` 链与 `run_app`/`switcher_run` `needs` **只合并追加不整段覆盖**（保留 `bridge_na`/`bridge_clip_paste`/`bridge_power`/`bridge_tin`/`bridge_uninst`/`bridge_uwp`/`bridge_dt`/`bridge_procs` 等所有前批 service！）。每加一处跑 `blood check` 通过再继续。
4. **安全与测试保护**：
   - `Ctrl+Alt+Shift+R`（紧急恢复热键）永远保持启用，`hotkey_table` 已强制拒绝禁用，验证它始终存在。
   - 定时器/提示音：`focus_aux` 的 `MessageBeep` 支持环境变量 `TIDEBAR_SILENT_BEEP` / `TIDEBAR_TEST_SILENT` 抑制——所有测试启动 Tidebar 时设置 `TIDEBAR_SILENT_BEEP=1`，**绝不让测试响铃或弹系统专注设置窗口**；DND 联动默认 `auto_dnd=false` 保持关，不打开专注设置页！
   - 验证码只驻留内存展示，**测试里写入假验证码文本（如 `测试验证码 654321`）到临时剪贴板后断言胶囊出现 Code 卡或 `verify_code` 被触发，测试日志中不要打印真实用户通知/隐私文本，测完恢复原剪贴板文本**。
   - 电源/隐藏任务栏/卸载绝不在测试中执行破坏性确认（电源只测菜单存在和确认框取消；隐藏任务栏走 `TIDEBAR_SURVIV_MOCK` 由已有脚本测）。
5. **GUI 与编码纪律**：你是本批唯一运行 `tidebar.exe` GUI 的人；所有 verify/m0 用 `PYTHONUTF8=1` 并在包装脚本里最小化标题 `"Orca"` 类 `"Chrome_WidgetWin_1"` 窗口（`finally` 恢复）；Python `subprocess` 用 `encoding="utf-8", errors="replace"`；测试前清理旧 `tidebar.exe`；用户配置通过临时环境 `APPDATA`/`LOCALAPPDATA` 沙箱或备份恢复保护（先读 `src/settings.blood` 路径获取方式确认沙箱方式有效）。

## 必读契约（主工作树 `E:/CodingXM/Tidebar/.collab/prd-wave/`）
- `CONTRACT-S4-PILL.md`（中央胶囊 `panel_pill` 上屏 surface 13、7 处接线位置；**注意菜单开关简化**：S4 契约若建议改 `set_menu_state` 第 24 个参数，**不要改 `set_menu_state` 签名**（调用点太多容易漏改），改为在 `win/comp_host.cpp` 加一个独立的 `static int g_pill_menu_checked = 0;` + 导出 `tb_set_pill_menu_checked(int)` + 菜单项（cmd **313**，顶级或外观子菜单，不进「面板与工具」）用 `g_pill_menu_checked` 控制 `MF_CHECKED`，并在 `src/bridge.blood` `Win` service 加 `fn set_pill_menu_checked(on: i32) = "tb_set_pill_menu_checked";` 一行声明——与 `g_volkey_menu_checked` 模式相同！）。surface 13 窗口高度/位置扩展按契约推荐方案（`panel_id == 0` 时 pill 在 bar 上方居中浮出；面板打开时 pill 收起或让位，避免和面板弹簧打架）。打开/关闭 cmd 313 切换开关持久化（可存 `settings.json` 若无字段就独立小 json 或会话状态默认**开启极简胶囊还是默认关**？**默认开启胶囊状态常显还是只在有事件时弹出**：PRD C-01 是常驻极简主岛——但避免默认改变现有 bar 截图测试，默认行为选**默认开启「事件弹出胶囊」（无事件时 Idle 常显极简胶囊会改变 bar 外观与 m0 截图！）**——为了 `m0_gate` 三张预设截图门禁和 `verify-panels` 456×116 基线 bar 尺寸断言 100% 不回归：**默认 `pill_enabled` 设为「事件驱动模式」（平时无活跃事件时不额外扩窗画胶囊，有事件（验证码/计时/音乐/提醒）才浮出，点菜单 cmd 313 可切「常显极简胶囊」）**——给菜单 cmd 313 做三态或两档开关：在契约/代码里明确选一种**默认不影响现有静态 bar 几何（窗口在 `panel_id == 0` 且无事件时保持 `WIN0` 尺寸）**的实现，保证现有所有 bar 尺寸和 m0 截图门禁不回归！写清测试验证「默认无事件时窗口尺寸 == 原 bar 尺寸」！
  - **事件源接入（胶囊接好后一起接上，全在 `main.blood`）**：
    * **验证码（`C-05`）**：读 `src/verify_code.blood` 的 `find_code`/`Dedup`/`should_push`/`format_spaced` API 签名，在剪贴板新文本捕获处（Pass 1 的 `clip_session.poll_and_capture` 附近）拿到新文本或 `bridge_clip.Native.read_text` 读最新文本 → `find_code` 非空且 `dedup` 允许 → `pill_push` 高优先 Code 事件（读 `src/pill.blood` `event_new(kind, text, sub, show_ms)` 与 `KIND_CODE` 精确签名；`text` 传验证码原文（便于点击复制），副标题 `sub` 传「登录验证码 · 点击复制」）。验证 `panel_pill` 的 `ACT_COPY_TEXT` 分支（点击胶囊时把验证码写回剪贴板 `bridge_clip.Native.write_text` 并 `pill_dismiss`）。**隐私：绝不把验证码写文件或日志**。
    * **电池低电（`E-02`）**：若 Pass 2B 已接了 `battery_alert` 检测保留其调用并改/加 `pill_push(KIND_NOTIFICATION, ...)`；若还没接，按 `CONTRACT-SCREEN-BATTERY.md` 的 `battery_alert` 状态机每 60s 检查一次，返回 20/10 时 `pill_push`（`battery_line` 文案），同样注意测试默认环境电池电量 98% 不会误触发。
    * **计时到点（`C-03`）**：主循环现有 `timer.consume_signal` / `pomo_consume_signal` 分支处（Pass 1 未改此处，按当前代码找）在触发时 `pill_push(KIND_TIMER, ...)`，并接入 `focus_aux` 的提示音（`TIDEBAR_SILENT_BEEP` 下静音，默认 `sound_on` 用户运行时可用，或者菜单 cmd **319**（`MENU-IDS.md` 已登记 319=到时提示音开关）切换 `sound_on`）。若 `win/focus_aux.cpp` 已在 main 仓库则加进 `package.blood` `c_sources` 与 `tidebar.bridge_fa.Native` provide。
    * **AI 额度提醒（`F-02`）**：`ai_remind.blood` 已合入（`CONTRACT-AI-REMIND.md` 给了 5 分钟节流 `ai_usage.load_local` + `update_all` 补丁）——接进 main 5 分钟节流，事件码 1/2/3 用 `alert_text` 转成 `pill_push` Notification（`CONTRACT-AI-REMIND.md` 有预验证过的 `pill_push` 片段，把 `pill_st` 变量名改成你本批实际的 `pill` 状态变量名即可）。测试环境不伪造触发弹窗（除非测试专门写临时 AI 缓存文件到沙箱测，可选）。
- `CONTRACT-B7-I18N.md`（菜单本地化：`win/comp_host.cpp` 的 `tb_set_menu_labels` 静态 map 与 `loc_append` 替换 `AppendMenuW`（排除动态标签如恢复隐藏应用 `(N)` 和已加的新中文菜单项若无映射保持中文默认）；`Win.set_menu_labels` bridge 声明；`main.blood` 启动与语言切换时 `i18n_menu.pack_menu_table(lang)` 推送 + `settings.blood` 的 `Config.lang` 读写持久化（`cur_lang`/`set_lang` 变量与 `persist` 联动——读当前 `src/settings.blood` 的 `Config` 定义看 `persist` 构造 `Config` 处是否已有 `lang` 字段（Pass 1 编译过了说明当前 `Config` 构造合法），把保存值从 `lang: -1` 改成实际 `lang` 变量！））。
- 面板 `*_draw_lang` 契约（都很简单，只换 `main.blood` 里 `panel_*.draw` 的调用为 `*_draw_lang` 并传语言索引变量）：
  - `CONTRACT-HOME-I18N.md`（`panel_home.home_draw_lang(..., lang)`；若 Home 已接 `home_draw_cfg`（S6e 在 Pass 2A 可能接了 `home_draw_cfg(..., mask, lang)`——看当前 `src/main.blood` 和 `src/panel_home.blood` 实际调的是哪个，把最后一个 `lang` 参数传当前语言变量即可！默认 `-1` 像素不变））
  - `CONTRACT-PANELS-I18N2.md`（`panel_quick.draw_lang` 或 `draw_page_lang`（若 S5c 已接 `draw_page` 则换成 `draw_page_lang(..., lang)`）与 `panel_notify.draw_lang`）
  - `CONTRACT-TIMER-AI-I18N.md`（`panel_timer.draw_lang` 与 `panel_ai.draw_lang`）
  - 语言值来源：`settings.blood` `Config.lang`（`-1` 跟随系统 → 用 `i18n_store.resolve_lang` 或中文默认索引；读 `src/i18n_store.blood` `resolve_lang` 签名计算实际 `lang_idx` 传给各 `*_draw_lang`；语言下拉切换在 `panel_settings` 的 `SetState` / `click_ex` 点击语言网格 id 分支（读当前 main 里 `panel_id == 5` 处理 `set_lang` 更新的位置）更新语言变量 → 立即 `Win.set_menu_labels` + `persist` + `repaint`）。
  - 验证：测试里把语言切到英文（通过设置面板语言网格点击英文项或改临时配置 `settings.json` 的 `"lang"` 字段对应英文索引——读 `src/i18n.blood` 确认英文索引值，写测试用临时配置改 `"lang": <英文索引>` 启动 → 打开 Home 或 Quick 截图，断言英文标签渲染（像素非空且与中文版本截图差异显著 + 菜单勾选项标签变成英文！可用菜单项文本读取检查某个映射过的菜单项含英文单词或不再是原中文字符串）→ 切回中文恢复 `lang=-1` 或中文索引。**注意默认 `lang=-1` 时菜单与面板必须与中文原样一致，保证 `verify-panels` 中文菜单标签断言全部不回归**！
- `CONTRACT-B6B-HOTKEYS.md`（`hotkey_table.blood` + `win/hotkeys.cpp` per-key `tb_hotkeys_allow` 掩码补丁 + `hotkeys.json` 读写 + `main` 分发热键事件过滤）：
  - 仔细读 `win/hotkeys.cpp` 与 `src/hotkeys_bridge.blood` 确认现有粗粒度掩码与 per-key 放行怎么接，**保证默认配置（全部默认热键开启，`ACT_RESTORE_ALL` 不可禁用）下现有热键行为完全不变**（`verify-startmenu.py` 的 Win 单按、`verify-panels` 的 Win+V、switcher 的 Alt+Tab 钩子全部 100% 不回归！）。
  - `Alt+Tab` 与 `Win+V` 交还测试（小心安全：只测试把 `Win+V` 在 `hotkey_table` 设 `enabled=false` 后通过 `should_handle` 纯判定或菜单开关切换，再测真实钩子是否放行——若钩子放行会导致按 `Win+V` 弹出 Windows 原生剪贴板历史窗口！**若测试按了放行的 `Win+V` 弹出 Windows 原生剪贴板，测试结束必须按 `Esc` 关闭系统剪贴板历史浮窗并确认它关闭了，不要干扰后续测试！** 更稳的黑盒：只切换开关并断言菜单勾选与 `hotkeys.json` 持久化值写入正确 + 在纯 `hotkey_table` 单测里已覆盖 `should_handle==0` 放行判定，黑盒只做菜单开关与持久化不断言弹系统原生面板，降低副作用风险）。
- `CONTRACT-S5B-EXT-AUDIO.md` 与 `CONTRACT-S5C-QUICK-EXT.md`：
  - `panel_audio` 绘制/命中从 Pass 1 的 `draw`/`hit` 升级为 S5b 的 `draw2`/`hit2`（加麦克风静音药丸 id `240` → `ACT_MIC_TOGGLE` 调 `bridge_na` 的 `mic_set_mute`（真实函数名读 `src/net_audio_bridge.blood` 确认））与输出设备切换按钮；
  - Quick 第 2 页：按 `CONTRACT-S5C-QUICK-EXT.md` §2 接 `quick_page: i32`（打开 cmd 281 与关闭面板时重置 `quick_page = 0` 保证每次打开默认第 1 页——`verify-panels.py` 的 `(293,155)` 剪贴板点击才永远命中第 1 页！），`panel_id == 2` 点击处理 `410`/`411` 与 `920..928`（`quick_ext` 动作：麦克风静音、跳音频混音面板、输出设备切换、Wi-Fi/蓝牙设置 `open_target`、深色切换 `dark_ov` 循环 + persist、取色 `pick_screen_color`），绘制按契约调 `draw_page`（若 i18n 接了语言传 `draw_page_lang` 同时带 `quick_page` 和 `lang`——以 `src/panel_quick.blood` 实际 `draw_page_lang` 参数顺序为准！）。**测试点击验证第 1 页 `(293,155)` 跳剪贴板、点击「更多 ›」`410` 后截图第 2 页（像素差证明切页），再点 `411` 返回第 1 页**。

## 执行顺序与门禁
1. 小步接线，每步 `blood check`：先 Quick 扩展页 + 音频 `draw2/hit2`（较小）→ i18n 菜单推送与 `settings.lang` + 面板 `*_draw_lang` → `hotkey_table` 与钩子 per-key 交还 → 中央胶囊 `panel_pill` 上屏与菜单 cmd 313 → 验证码/计时/电池/AI 提醒事件源接进胶囊。
2. `blood check` ok；`blood test --timeout 15` 全绿（记录数字）；`blood build -o dist/tidebar.exe` 成功（PE 零 VC 运行时）。
3. 写 `tools/verify-pass2c-parity.py`（黑盒实机，参考 `verify-wave2-panels.py` / `verify-prd-p1.py`，临时沙箱配置 + `TIDEBAR_SILENT_BEEP=1` + `TIDEBAR_NO_ONBOARD=1`（若首启逻辑接了则防自动弹））：
   - **Quick 第 2 页切换**：打开快捷设置 → 点 `410` 位置（按 `src/panel_quick.blood` 常量算 panel-local 坐标）→ 截图 `p2c-quick-ext.png` 断言画面与第 1 页显著差异且窗口尺寸不变 → 点返回 `411` 恢复；第 1 页点 `(293,155)` 仍跳剪贴板面板；
   - **音频混音器麦克风与切换**：菜单打开音频混音器（现 `panel_audio` 若用 `draw2`）→ 截图 `p2c-audio-mixer.png` 非空亮像素，**不真点麦克风静音按钮**（避免改用户系统麦克风状态！只验证渲染与打开关闭）→ Esc 关闭；
   - **i18n 菜单与面板语言切换**：默认启动菜单「面板与工具」为中文（不回归）→ 通过临时 `settings.json` `"lang": <英文索引>` 启动（用沙箱 APPDATA 或备份恢复）→ 读 Dock 菜单标签断言至少一个已映射项变成英文/非原中文标签，且 Home 或 Quick 面板英文标签渲染（截图 `p2c-home-en.png`）→ 恢复；
   - **中央胶囊验证码与计时/事件弹出**：默认无事件时 bar 窗口尺寸仍为基线 `WIN0`（不扩窗！验证防回归）→ 通过环境/菜单 cmd 313 开启胶囊 → 往剪贴板写测试验证码文本（含「验证码 482913」）触发 watcher → 等 ≤ 2s 断言窗口/surface 13 可见区域像素变化（胶囊弹出卡片）→ 截图 `p2c-pill-code.png` → 点击胶囊复制动作或等自动收回验证缩回/消失 → 恢复剪贴板原文本！
   - **快捷键表持久化**：切某非关键热键交还开关（若有菜单入口按菜单；若无菜单 UI 则验证默认 `hotkeys.json` 保存与 `hotkey_table` 集成在运行无报错、`Ctrl+Alt+Shift+R` 恢复逻辑未被破坏）；
   - 输出 `SUMMARY x passed, y failed`（PASS 全过返回 0）。
4. 全量回归（Orca 最小化、`PYTHONUTF8=1`）：
   - `verify-panels.py`、`verify-wave2-panels.py`、`verify-prd-p1.py`、`verify-pass2a-home.py`（若已合并存在）、`verify-pass2b-panels.py`（若已合并存在）、`verify-panel-motion.py`、`verify-startmenu.py`、`verify-taskbar.py`、`verify-x02.py`、`verify-switcher.py`、`verify-x07-parity.py`
   - 你的新 `verify-pass2c-parity.py` 与 `python tools/verify-m7-statusline-gate.py`（如果 statusline 还没接则 SKIP 说明留给 Pass 2D，别强跑失败）
   - `python tools/tests/m0_gate.py`（完整跑一次，目标 19/19；默认 bar 尺寸未因胶囊改变才保证 m0 预设截图与像素门禁全过！）
   - `python tools/check-license.py`、`python tools/check-prd-coverage.py`
5. 更新 `docs/PRD-STATUS.md` 备注（C-01 中央胶囊状态机已接上屏与多事件源轮播（备注写清默认事件驱动防干扰或常显行为、实测验证数字）；C-05 验证码识别已接入胶囊与防误报（状态 `进行中`，剩余零落盘跨环境测试注明）；G-03 菜单与 5 个面板多语言已接线（语言持久化，剩余其余静态面板文案注明）；G-01 `hotkey_table` 交还与持久化已接（快捷键录制自定义 UI 未做完注明保持进行中）；F-02 AI 阈值提醒已接胶囊、C-03 到时提示音与弹胶囊已接、D-02/X-08 音频扩展与麦克风磁贴已接——全部如实写，改完 `check-prd-coverage.py` PASS）。`docs/SMOOTH-PARITY.md` 追加 Pass 2C 集成记录。
6. 在主工作树写 `E:/CodingXM/Tidebar/.collab/prd-wave/status/pass2c-integrator.md` 与 `CONTRACT-PASS2C-RESULT.md`（记录 `pill` 变量名、`cur_lang`/`lang_idx` 变量名、`quick_page` 等，供 Pass 2D 参考）。
7. 提交到分支（代码、脚本、`docs/verify/m2/p2c-*.png`、文档、m0 官方门禁产物；`git checkout -- design` 还原无关背景图；工作树干净），worker_done 简明回报（commit hash、门禁数字、截图清单、已知边界）。
