# PRD Pass 2C — 集成结果摘要（Pass 2D–2E / Pass 3 必读）

- 工作树：`C:/Users/18225/orca/workspaces/Tidebar/pass2c-int`，分支 `TryWorld2026/pass2c-int`
- 基线 commit：`5c29191`（`Merge pull request #5 from TryWorld2026/pr/pass2b-int`；Pass 1 + 2A + 2B 已接线，`面板与工具` 14 项）
- 集成 commit：见 `git log -1` / `status/pass2c-integrator.md`（无 push / 无 merge main / 无 PR）
- 范围：中央液态胶囊 C-01（surface 13 + 事件驱动默认 + cmd 313 三态 + `pill.json`）与事件源（C-05 验证码 / C-03 计时完成+提示音+cmd 319 / E-02 电池低电 / F-02 AI 额度提醒）；i18n G-03（`settings.lang` 持久化 + 菜单标签推送 + Home/Quick/Notify/Timer/AI `*_draw_lang`）；G-01 快捷键表（per-vk allow mask + `hotkeys.json` + 恢复键保护）；S5b `panel_audio.draw2/hit2` + `panel_id 12` 事件分支；S5c Quick 第 2 页 X-08 `quick_ext` 9 磁贴。

## 1. `package.blood` `c_sources` 完整列表（最终顺序）

```text
["win/comp_host.cpp", "win/win_enum.cpp", "win/input.cpp", "win/content.cpp", "win/sysinfo.cpp", "win/crt_min.cpp",
 "win/clipboard.cpp", "win/hotkeys.cpp", "win/draw_extra.cpp", "win/launcher.cpp", "win/media.cpp", "win/net_winhttp.cpp", "win/screenshot.cpp",
 "win/survival.cpp", "win/sys_ext.cpp", "win/wallpaper.cpp", "win/draw_img.cpp", "win/tray_host.cpp",
 "win/notify_host.cpp", "win/net_audio.cpp", "win/clip_paste.cpp", "win/power.cpp", "win/text_input.cpp",
 "win/uwp_apps.cpp", "win/uninstall.cpp", "win/procs.cpp", "win/drop_target.cpp", "win/launch_ext.cpp", "win/drag_out.cpp",
 "win/focus_aux.cpp"]
```

Pass 2C 只追加 `"win/focus_aux.cpp"`；`libs` / `c_flags` / `ld_flags` 未改。PE 无 VCRUNTIME/MSVCP 导入（m0 gate 校验）。

## 2. `main()` provide 链与 `run_app` needs（完整，外→内）

```text
tidebar.bridge.Win
  std.sys.Host
    std.mem.Arena
      tidebar.bridge_launcher.Native
        tidebar.bridge_keys.Native
          tidebar.bridge_clip.Native
            tidebar.bridge_sysext.Native
              tidebar.bridge_media.Native
                tidebar.bridge_img.Native
                  tidebar.bridge_shot.Native
                    tidebar.bridge_wp.Native
                      tidebar.bridge_surv.Native
                        tidebar.bridge_sw.Native
                          tidebar.bridge_tray.Native
                            tidebar.bridge_notify.Native
                              tidebar.bridge_na.Native
                                tidebar.bridge_clip_paste.Native
                                  tidebar.bridge_power.Native
                                    tidebar.bridge_tin.Native
                                      tidebar.bridge_uwp.Native
                                        tidebar.bridge_uninst.Native
                                          tidebar.bridge_procs.Native
                                            tidebar.bridge_dt.Native
                                              tidebar.bridge_launch_ext.Native
                                                tidebar.bridge_drag.Native
                                                  tidebar.bridge_fa.Native
                                                    return run_app()
```

`run_app` `needs` 在 Pass 2B 末尾（`..., tidebar.bridge_drag.Native`）之后追加：`, tidebar.bridge_fa.Native`（Pass 1/2A/2B 全部 26 个 service/host 依赖原样保留）。

## 3. `win/comp_host.cpp` / `src/bridge.blood` 新增

- 全局（紧跟 `g_stash_persist`）：`int g_pill_menu_checked = 1;`（cmd 313 勾选，默认开=事件驱动）、`int g_sound_menu_checked = 1;`（cmd 319 勾选，默认开）。`set_menu_state` 23 参签名**未改**。
- 导出（紧跟 `tb_set_stash_persist`）：`tb_set_pill_menu_checked(int32_t)`、`tb_set_sound_menu_checked(int32_t)`、`tb_set_menu_labels(const uint8_t*, size_t)`、`tb_user_locale(uint8_t*, size_t)`；另新增 `tb_hotkeys_allow(int32_t vk, int32_t mask16)`（`win/hotkeys.cpp`）。
- G-03 本地化表：`g_loc_ids[256]` / `g_loc_labels[256]` / `g_loc_count` + `tb_loc_find`；`tb_menu` 开头定义 `loc_str(id, def)` / `loc_append(menu, flags, id, def)`，函数体内 123 处 `AppendMenuW` 全部改 `loc_append`；14 个弹窗标题改 `loc_str(900..913)`、动态项 300+i→920、210→914/915、180→916、233→917、250..254→918/919。未映射/无 key 的项（含「面板与工具」标题与 287..291、310..317、313/319）保持内建中文。
- `bridge.blood` `Win` service 追加：`set_menu_labels(ptr_addr: u64, byte_len: u64)`、`user_locale(mut out: [u8]) -> i32`、`set_pill_menu_checked(on: i32)`、`set_sound_menu_checked(on: i32)`。
- 菜单（`tb_menu` kind 0）：`面板与工具` 保持 **14 项**不变；在顶级 `317 Wi-Fi 网络…` 之后新增：
  - **`313 中央液态胶囊`**（`MF_CHECKED` 镜像 `g_pill_menu_checked`）
  - **`319 到时提示音`**（`MF_CHECKED` 镜像 `g_sound_menu_checked`）
  两者均为**顶级**（不进「面板与工具」）。`MENU-IDS.md` 同步标注 313/319 已接。

## 4. `win/hotkeys.cpp` / `src/hotkeys_bridge.blood` / `src/hotkeys.blood`

- 新常量：`K_PLAIN_COMBO = 10`、`CFG_PLAIN_TABLE = 128`；`g_allow[256]`（atomic `LONG`）+ `win_allowed(vk, mods)` / `plain_allowed(vk, mods)`；`owns_win_combo` 改为 `win_allowed`。
- `ll_proc`：Alt+Tab 两个分支加 `&& !g_win_down`（Win+Alt+Tab 走 Win 分支由掩码决定）；非 Win 分支在 `CFG_SWITCHER` 之前插入 plain 掩码分支（push `K_PLAIN_COMBO`，`g_swallowed[vk]=true`，`return 1`）；旧 `own_v/own_shot/Alt+Shift+S/PrintScreen` 分支加掩码防御判定；`Ctrl+Alt+Shift+R` 仍由顶部 `K_RESTORE = 9` 块永远优先（与 cfg/掩码无关）。
- 导出 `tb_hotkeys_allow(vk, mask16)`（bits 0..7 plain，bit=mods&7；bits 8..15 Win+key，bit=8+(mods&7)）；`hotkeys_bridge.blood` 加 `fn allow(vk: i32, mask16: i32) -> i32`。
- `src/hotkeys.blood` 加 `pub const EV_PLAIN: i32 = 10`（既有 `EV_RESTORE = 9` 不变）。
- `hotkeys.json`：`%APPDATA%\Tidebar\hotkeys.json`，格式 `{"version":1,"bindings":[{"act":1,"enabled":1,"mods":8,"vk":91,"tap":1}, ...]}`（`hotkey_table.to_json/from_json`，`act`=动作 id，`mods` 位 1 Shift/2 Ctrl/4 Alt/8 Win，`tap`=1 仅 Win 单按）。**读写 helper 名（Pass 3B 热键录制复用）**：`priv fn hk_path() -> str needs { std.sys.Env }`、`priv fn hk_load() -> tidebar.hotkey_table.Table needs { std.sys.Env, std.sys.Fs }`、`priv fn hk_save(t: tidebar.hotkey_table.Table) needs { std.sys.Env, std.sys.Fs, std.mem.Arena, tidebar.bridge.Win }`（原子写 `write_file_atomic`；当前只在启动读取，**尚未有 UI 调用 hk_save**，Pass 3B 设置页录制/开关调用它即可）、`priv fn hk_apply(t) needs { tidebar.bridge_keys.Native }`、`priv fn hk_event_combo(he: tidebar.hotkeys.HotkeyEvent) -> tidebar.hotkey_table.KeyCombo`。
- `main.blood` 启动：`let hk_table = hk_load()`（在 `let cur_lang` 之后）；`install()` 后用 `hk_apply(hk_table)` 替代旧 `config(11)`。`hk_apply` 输出 config 位：bit1 Win 单按（`ACT_START` 仍 `tap_only` 且启用）、bit2 Alt+Tab、bit16 任意 Win 组合、bit128 任意 plain 组合；`CFG_WIN_V/CFG_SHOT/CFG_PRINTSCREEN` 恒 0（全部走掩码）。
- 主循环热键事件改为 `let act = tidebar.hotkey_table.should_handle(hk_table, hk_event_combo(he))` 分发：`ACT_START/START_ESC/SEARCH_S`→开始菜单；`ACT_SLOT_1..9`→`group_action(i,1)`；`ACT_SLOT_NEW_1..9`→`group_action(i,6)`；`ACT_QUICK`→Quick（`quick_page=0`）；`ACT_HOME_NOTIF`→通知中心；`ACT_VOLUME_MIX`→音频混音器（含 `au_mic_*` 快照）；`ACT_TRAY_KB`→托盘；`ACT_CLIP`→剪贴板（原 WinV 含 `cl_prev_hwnd`）；`ACT_ALTTAB/ACT_ALTTAB_ALL`→`switcher_run(..., hk_table) -> bool`（返回 true 时执行恢复动作）；`ACT_FOCUS`→计时器面板 `tm_tab=1`；`ACT_SHOT`→截图 overlay；`ACT_EYEDROP`→取色 + accent persist；`ACT_RESTORE_ALL`→原恢复块；`ACT_CUSTOM_*` 忽略。`should_handle` 拒绝禁用项（返回 `ACT_NONE` = 钩子已不吞键）。
- `switcher_run` 签名：`priv fn switcher_run(p, reduced, sel_period, sel_zeta, hk_table: tidebar.hotkey_table.Table) -> bool`；进入 `config(75 | 128)`，模态循环内遇 `EV_RESTORE/EV_PLAIN` 且 `should_handle == ACT_RESTORE_ALL` 置 `restore_req` 退出，清理时 `hk_apply(hk_table)`。
- 恢复键保护：`hotkey_table.set_enabled(ACT_RESTORE_ALL, false)` 返回 false 且保持启用；`from_json/sanitize_table` 强制 `enabled=1` 并保证合法组合。

## 5. 中央胶囊（C-01）状态与 helper 锚点

`run_app` 新增状态（`cl_ms` 之后，约 2460 行）：
```blood
let pill_st = tidebar.pill.pill_new()
let pill_last_kind: i32 = 0
let pill_hover_on = false
let pill_cfg: (i32, i32) = if reset_flag { (1, 1) } else { pill_cfg_load() }
let pill_mode: i32 = pill_cfg.0            // 0 off / 1 events(default) / 2 always
let sound_on: bool = pill_cfg.1 != 0       // cmd 319
let pill_menu_on: i32 = -1
let sound_menu_on: i32 = -1
let pill_code_dedup = tidebar.verify_code.new_dedup()
let pill_dnd_prev = false
let ai_r_states: Vec<tidebar.ai_remind.AcctAlert> = Vec.new()
let ai_r_ms: i32 = 300000
let ai_r_notify = true
let ai_r_notify_warn = true
let ai_r_notify_recover = true
```
helper（`pill_cfg_path/load/save` 在 `persist` 之前，`app_tidebar_file` 后向引用）：`%APPDATA%\Tidebar\pill.json` 形如 `{"mode":1,"sound":1}`；`--reset` 忽略文件用默认 `(1,1)`。

- **事件驱动默认**：渲染 `pill_vis_on = pill_mode != 0 && panel_id == 0 && pan_vis == 0 && !prev_on && !ov_on && (pill_mode == 2 || panel_pill.should_show(pill_st))`；无事件 `should_show=false` → `f_draw` 仍取 `f` → 窗口保持 `WIN0` 456×116（实测）。事件帧同条件（`pill_ev_on`，不含 `pan_vis`，与契约 §2.3 一致）。
- 渲染（`// ---- window + surfaces ----` 之前/内部）：`pill_cur_ch = latched_card_h(pill_st, pill_last_kind)`、`target_size_h(..., BASE_W/BASE_H/CARD_W, ch)`、`placement(pos_flag, padx, pady, sp.pill_h, arr.bar_w, arr.bar_w*0.5, w, h)`；`f_draw` 链在 `pfa.active` 后新增 `pill_vis_on` 分支（`PrevFrame` 带 `extra_h/win_w/ox/pill_y`）；surface 13 `set_surface(13, pl.x, pl.y, pl.w, pl.h, current_radius(w,h), 1/0)`；draw 块在 `pf_vis` 之后、`draw_end` 之前 `panel_pill.draw_state(pl.x, pl.y, pl.w, pl.h, p, pill_st, mins, 0, media.is_playing(media.status()))`；`repaint = animating || pill_vis_on`。
- 事件循环：`pill_ev_pl` 计算后 `eff_ox/eff_py` 纳入 pill 帧；`ev.kind == 1` 首分支 `pill_ev_on && pill_in` → `panel_pill.hit/click_action`：`ACT_OPEN_HOME` 开 Home（panel 8）；`ACT_COPY_TEXT` 写剪贴板（`pill_text` 原文），若当前 kind == `KIND_CODE` 则 `pill_dismiss` + `pill_hover_on=false` + `pill_set_hover(false)`；`ACT_MEDIA_TOGGLE/PREV/NEXT` → `bridge_media.Native.control(CMD_*)`；`ACT_TIMER_PLUS5` → `pm.phase_done ? pomo_skip : add_minutes(5)` + dismiss。面板块守卫 `if panel_id != 0 && !(pill_ev_on && pill_in && ev.kind == 1)`。`ev.kind == 3` 首行更新 `pill_set_hover(pill_in)`；`ev.kind == 4` 清 hover。
- 主循环：计时完成块写 `pill_push(KIND_TIMER, "00:00", timer_finished_text/pomo_finished_text, 6000)` + `sound_on` 时 `bridge_fa.Native.beep(0)`；`pill_dnd = pm.running` 同步 `pill_set_dnd`；面板/预览/溢出打开时清 hover；`pill_tick(mut pill_st, dt_ms)`。
- C-05：剪贴板 watcher `poll_and_capture` 新增文本（`find_index(cl_hist, cl_id2)` → `KIND_TEXT`）→ `verify_code.find_code(text)` 非空且 `should_push(mut pill_code_dedup, code, mins)` → `pill_push(KIND_CODE, copy_payload(code), "登录验证码 · 点击复制", 8000)`。验证码仅内存，不入日志/磁盘。
- E-02：既有 60s `bat_ms` 块里 `lvl != ALERT_NONE` → `pill_push(KIND_TIMER, alert_title(lvl), alert_sub(lvl), 8000)`（Timer 不被 DND 丢弃；未新增第二套轮询）。
- F-02：主循环每 300000 ms 读 `ai_usage.load_local(0..2)` → `ai_remind.update_all(ai_r_states, keys, p5, pw, now_ms)` → 非 0 且开关允许 → `pill_push(KIND_NOTIFICATION, title, body, 6000)`（DND 自动丢弃）。
- cmd 313：`pill_mode = 1→2→0→1`、清 hover、`pill_cfg_save`、`set_pill_menu_checked(pill_mode != 0)`；cmd 319：翻转 `sound_on`、`pill_cfg_save`、`set_sound_menu_checked`。菜单勾选在 style 段 `pm_i/sm_i != pill_menu_on/sound_menu_on` 时推送（初始也推）。

## 6. i18n（G-03）变量与调用锚点

- `let cur_lang: i32 = cfg.lang`（`cfg` 加载后）；`persist(..., accent_hex: i32, cur_lang: i32)` 新增末参，`Config { ..., lang: cur_lang, ... }`；全部 30 处调用（含新加的 `QEA_CYCLE_DARK`/`ACT_EYEDROP`/面板语言格）已带 `, cur_lang`。
- 语言解析（原 `set_page/set_lang` 块替换）：`lang_tags_buf = Bytes.zeroed(256)`、`lang_tags_n = Win.user_locale(mut lang_tags_buf)`、`lang_tags = ...`、`set_lang = i18n_store.resolve_lang(cur_lang, lang_tags)`、`push_menu_labels(set_lang)`。
- `priv fn push_menu_labels(lang: i32) needs { tidebar.bridge.Win, std.mem.Arena }`：`lang == 1` → `set_menu_labels(0, 0)`（清空表，宿主内建中文逐字符一致）；其它 → `i18n_menu.pack_menu_table(lang)` → CStr → `set_menu_labels`。
- 热重载（600 ms `settings.load()` 后）：`if c.lang != cur_lang { cur_lang = c.lang; set_lang = resolve_lang(cur_lang, lang_tags); push_menu_labels(set_lang) }`。
- 设置面板语言格（`sid >= 2000 && sid < 2016`）：`set_lang = sid-2000; cur_lang = set_lang; push_menu_labels(set_lang); persist(..., cur_lang); repaint=true`。
- 面板绘制：`pan_vis == 8` → `home_draw_cfg(..., mask_for(home_cards_st), set_lang)`；`pan_vis == 2` → `panel_quick.draw_page_lang(..., quick_page, qmic, dark, set_lang)`；`pan_vis == 4` → `panel_timer.draw_lang(..., mono_ms, set_lang)`；`pan_vis == 9` → `panel_ai.draw_lang(..., set_lang)`；`pan_vis == 11` → `panel_notify.draw_lang(..., set_lang)`。zh-like（1）与 -1 逐字一致。

## 7. 音频 / Quick 扩展

- `let quick_page: i32 = 0`（面板状态区）；cmd 281 / `ACT_QUICK` 置 0；`sm_close` 统一 `quick_page = 0`。
- `panel_id == 2`：`hit_page(quick_page, ...)`；新增 `ID_MORE(410)`→`quick_page=1`、`ID_BACK(411)`→0、`EXT_QID_BASE..+9`（920..928）按 `quick_ext.tile_action_kind` 分发：`QEA_MIC_TOGGLE`（`mic_muted→mic_set_mute`，-1 不动作）、`QEA_OPEN_PANEL_AUDIO`（同 cmd 310 的 `au_*` 快照含 `au_mic_*`，开 panel 12）、`QEA_CYCLE_OUTPUT`（>1 且 supported 时 `output_set_default((base+1)%n)`，否则 `open_target(ms-settings:sound)`）、`QEA_OPEN_SETTINGS_URI`（`launcher.open_target(tile_uri)`）、`QEA_CYCLE_DARK`（`dark_ov 1↔2`、`dark`、`persist`）、`QEA_EYEDROPPER`（`pick_screen_color`）。其余 qid 仍 `panel_quick.click`。
- 音频状态：`au_mic_avail: i32 = 0`、`au_mic_muted: i32 = -1`。cmd 310 与 panel 12 每秒刷新块均更新；cmd 310 `set_key_mode(1)`。
- **新增 `panel_id == 12` 事件分支**（位于 `panel_id == 11` 与 `13` 间）：hover `hit2`、离开清 hover；`ev.kind == 8`：`Esc`→`sm_close`、↑↓ 移动 `au_sel`/`au_scroll`、`M` 切换选中行静音；`ev.kind == 1 && in_panel`：`hit2` → `decode_action`：`ACT_CLOSE`/`ACT_MIC_TOGGLE`/`ACT_OUT_PREV/NEXT`（`output_set_default` + 重新 `audio_fetch_sessions`；否则 `open_target("ms-settings:sound")`）/`ACT_OUT_SETTINGS`/`ACT_MASTER_SET`/`ACT_ROW_VOL_SET`/`ACT_ROW_MUTE`。
- `pan_vis == 12` 改 `panel_audio.draw2(..., au_outs, au_out_sel, au_master, au_mic_avail, au_mic_muted, au_sel, au_scroll, au_hover)`。面板尺寸仍 440×500（`verify-panels.py` 无需改）。

## 8. 测试脚本与期望值同步

- 既有脚本**未改**：`verify-panels.py`（52/52）、`verify-startmenu.py`（15/15）、`verify-wave2-panels.py`（23/23）、`verify-prd-p1.py`（29/29）、`verify-pass2a-home.py`（74/74）、`verify-pass2b-panels.py`（70/70）、`verify-panel-motion.py`（51/51）、`verify-motion.py`（31/31）、`verify-taskbar.py`（14/14）、`verify-x02.py`（36/36）、`verify-switcher.py`（18/18）、`verify-x07-parity.py`（13/13）、`verify-prd-wave.py`（19 passed / 1 skipped）。
- 新增：
  - `tools/verify-pass2c-parity.py`（**33/33**）：14 项子菜单回归 + 顶级 313/319；Quick 页 2 像素差 158k / 窗口不变 / `‹ 返回` 两种路径 diff=0 / `(293,155)` 剪贴板；页 2 槽位 1（qid 921）开音频混音器；音频 `draw2` 渲染 8632 亮像素 + Esc；默认 idle WIN0 456×116；cmd 313 三态（456×176 always / 456×116 off / events，勾选同步与 `pill.json`）；空闲无随机弹窗；合成验证码剪贴板 → Code 卡 460×260 → 点击复制按钮 → 剪贴板原文相等 + 窗口回 456×116；日志/沙箱零明文断言。
  - `tools/verify-pass2c-i18n.py`（**16/16**）：默认中文菜单/14 项 + `settings.json lang:0` 英文菜单/子菜单 + Home/Quick 英文像素差（diff 55859 / 24962）+ 热重载回 `lang:-1` 精确恢复中文 + 真实配置哈希一致。
  - `tools/verify-pass2c-hotkeys.py`（**15/15**）：默认 Ctrl+Alt+F 开计时 464×548 → Ctrl+Alt+Shift+R 回 456×116；`hotkeys.json` act 37 enabled 0 → Ctrl+Alt+F 交还 Windows（仍 456×116）且 Win+A 仍开 Quick；文件写 act 40 enabled 0 仍恢复。截图 `p2c-hotkey-focus.png`。
- 新增 5 条 `main.blood` 纯逻辑测试（`-k pass2c` 5/5；全量 1929→**1934/1934**）：hotkey_table 恢复键不可禁用 + `hotkeys.json` 尊重 + 事件解码；ai_remind 模拟百分比阈值/节流/恢复/耗尽 + 文案；verify_code 手机号/订单号长数字/金额防误报 + Dedup；pill Code 卡原文 + 队列优先级 + dismiss + `panel_pill.hit(297,101)==ID_COPY`；pill placement 事件增窗/WIN0 帧。
- 截图 `docs/verify/m2/`：`p2c-pill-idle.png`、`p2c-pill-code.png`、`p2c-quick-main.png`、`p2c-quick-ext.png`、`p2c-quick-zh.png`、`p2c-quick-en.png`、`p2c-audio-mixer.png`、`p2c-home-zh.png`、`p2c-home-en.png`、`p2c-hotkey-focus.png`。

## 9. 与契约的偏差 / 决策（Pass 2D–2E 注意）

1. **胶囊默认事件驱动**（`pill_mode=1`），cmd 313 三态循环 1→2→0→1；常显极简胶囊为第二档；默认无事件窗口 == 原 bar（`WIN0`）。`pill.json` 存 `{"mode":N,"sound":M}`；`--reset` 忽略该文件。
2. **媒体曲目/音量事件源未接**：800 ms GSMTC `poll()` 会威胁 `verify-taskbar` idle CPU 0.05 s 门禁与现有测试稳定性；`KIND_MUSIC/CLIPBOARD/VOLUME` 可由未来事件源直接 `pill_push`。`draw_state(..., pill_playing)` 已传真实 `media.is_playing`。
3. **Code 卡点击复制后 dismiss**：`panel_pill.click_action(ACT_COPY_TEXT)` 本身不 dismiss（模块契约），宿主在 CODE kind 下额外 `pill_dismiss` + 清 hover，保证回 `WIN0`。
4. **恢复键事件 kind 9 沿用**：契约 B6B 建议 plain 也复用 kind 9；本批保留 `/win/hotkeys.cpp K_RESTORE=9` 语义，新 plain 组合用 `K_PLAIN_COMBO=10`（`hotkeys.blood EV_PLAIN=10`），`hk_event_combo` 两者都解码 `combo(flags, vk)`。
5. **默认热键表全启用**：Win+S/A/N/B/1..9/Shift+1..9/Win+Ctrl+V/Win+Alt+Tab/Ctrl+Esc/Ctrl+Alt+F/Win+Shift+S/Ctrl+Alt+Shift+R 均被钩子接管并分发（`verify-m4-keys` 未在本批门禁内；其 Win+1 仍不会误开开始菜单）。旧 `CFG_WIN_V/CFG_SHOT/CFG_PRINTSCREEN` 子位恒 0。
6. **`ACT_ALTTAB_ALL`** 暂复用普通切换器；`ACT_CUSTOM_*` 无动作；`hk_save` 尚无 UI 调用（录制/开关 UI 留 Pass 3B）。
7. **zh-CN 菜单不推表**：`push_menu_labels(1)` 清空 C++ 标签表，保证默认中文与旧菜单逐字符一致（i18n zh 表 3 个预设标签措辞与 comp_host 内建不同，故不用于 zh-CN）；显式英文/其它语言走 `i18n_menu`。
8. **音频面板补全事件分支**：接线前 main 无 `panel_id==12` 交互；本批按 S5b 补齐并 `set_key_mode(1)` 以支持 Esc 关闭（`verify-panels` 的 close_panel 依旧兼容）。
9. **`quick_page` 复位**：cmd 281、热键 `ACT_QUICK`、`sm_close` 统一复位 0。
10. **F-02** 仍是 3-provider 首个匹配账户（`ai_usage.load_local(0..2)`），多账户 loader 待后续；`ai_r_notify*` 开关 UI 未做。

## 10. 门禁数字（最终构建 `dist/tidebar.exe`）

- `blood check` ok；`blood test --timeout 30` **1934/1934**（failed=0 skipped=0 refused=0）；PE 无 VCRUNTIME/MSVCP/MSVCR 导入。
- 新脚本 33/33、16/16、15/15；回归全绿（见 §8）；`tools/run_quiet_gate.py` → `m0_gate.py` **19/19**（`gui_run.py --owner pass2c`）。
- `check-license.py` PASS（189 源文件 / 24 系统库）；`check-prd-coverage.py` PASS（50 ID；已完成=2、进行中=41、未开始=7）。`verify-m7-statusline-gate.py` 未跑（`--statusline` 未接，留 Pass 2D）。

## 11. 沙箱测试注意事项（Pass 2D–2E 照做）

- 新测试都在沙箱 `APPDATA`/`LOCALAPPDATA` 下运行，真实 `%APPDATA%\Tidebar`、`%LOCALAPPDATA%\Tidebar` 备份并恢复（内容哈希 manifest 比对）；剪贴板备份恢复且不打印内容；`TIDEBAR_SILENT_BEEP=1`、`TIDEBAR_NO_IMPORT=1`、`TIDEBAR_TEST_CLASS=DockProbeWindowClass`。
- **`win_enum.cpp` 的 ghost 固定项读真实 `%APPDATA%\Tidebar\pins.txt`（不认 env）**：凡是不带 `--reset` 启动 Tidebar 的测试（如 i18n 测试要加载 settings.json），须先临时移开真实配置目录（备份后 rmtree，finally 原样 copy 回）否则真实 pins 会让 bar 变宽；`verify-pass2c-i18n.py` 已内置。
- `verify-pass2c-hotkeys.py` 用 `TIDEBAR_TEST_KEYS=1` + `keybd_event` 驱动钩子；测试用 Ctrl+Alt+F（无系统原生副作用）验证热键表与交还，禁用该项后不触发系统弹窗；恢复键 `Ctrl+Alt+Shift+R` 在钩子顶部永远优先。
- 胶囊显示时窗口向上增高（底栏锚定）：bar 行在窗口内移动到 `win_h - 58 DIP`；测试点击 Dock 菜单/bar 需按当前 `win_h` 计算（`verify-pass2c-parity.py` 的 `dock_menu(hwnd)` 已按几何计算）。
- 所有 GUI 运行在 `E:/CodingXM/Tidebar/.collab/gui_run.py --owner <name>` 锁内；绝不嵌套、绝不在锁外 `taskkill /IM tidebar.exe`。
