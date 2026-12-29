# PRD Pass 2A — 集成结果摘要（Pass 2B–2E 必读）

- 工作树：`C:/Users/18225/orca/workspaces/Tidebar/pass2a-int`，分支 `TryWorld2026/pass2a-int`
- 基线 commit：`40beec0`（`test(m0): official 19/19 M0 gate evidence, quiet gate runner, evidence runner hardening & Pass 2 specs`）
- 集成 commit：见 `status/pass2a-integrator.md`（最终 HEAD）
- 范围：Home 持久化 + 原生文本输入对话框（S1b）+ `Tidebar-local.ics` 写入与合并（C-07 字面）+ 日历月视图面板（`panel_id 13` / cmd 311）+ 便签 `.md` 镜像（`notes_files`）+ Home 卡片开关菜单与掩码（S6e）。

## 1. `package.blood` `c_sources` 完整列表（最终顺序）

```text
["win/comp_host.cpp", "win/win_enum.cpp", "win/input.cpp", "win/content.cpp", "win/sysinfo.cpp", "win/crt_min.cpp",
 "win/clipboard.cpp", "win/hotkeys.cpp", "win/draw_extra.cpp", "win/launcher.cpp", "win/media.cpp", "win/net_winhttp.cpp", "win/screenshot.cpp",
 "win/survival.cpp", "win/sys_ext.cpp", "win/wallpaper.cpp", "win/draw_img.cpp", "win/tray_host.cpp",
 "win/notify_host.cpp", "win/net_audio.cpp", "win/clip_paste.cpp", "win/power.cpp", "win/text_input.cpp"]
```

Pass 2A 只追加 `"win/text_input.cpp"`；`libs` / `c_flags` / `ld_flags` 未改。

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
                                      return run_app()
```

`run_app` `needs` 在末尾追加 `, tidebar.bridge_tin.Native`；其余 20 个 service / host 依赖全部原样保留。

## 3. `src/bridge.blood`

`Win` service 在 `set_taskbar_mode` 后新增：

```blood
fn set_home_cards_mask(mask: i32) = "tb_set_home_cards_mask";
```

## 4. `win/comp_host.cpp`

- 全局 `int g_home_cards_mask = 191;`（紧跟 `g_task_mode`）。
- `__declspec(dllexport) void tb_set_home_cards_mask(int32_t mask)`（紧跟 `tb_set_taskbar_mode`）。
- 「面板与工具」子菜单现为 **13 项**（顺序即菜单顺序）：`280 开始菜单`、`281 快捷设置`、`282 剪贴板历史`、`283 计时器 / 番茄钟`、`284 设置`、`285 截图`、`287 媒体控制`、`288 主页 / 待办与便签`、`289 AI 用量`、`290 系统托盘`、`291 通知中心`、`310 音频混音器`、**`311 日历月视图`**。
- 新增顶级子菜单 **「Home 卡片显示开关」**（位于「安全与任务栏」之后、`恢复隐藏的应用` 之前；**不进「面板与工具」**）。每次 `tb_menu()` 打开时按 `g_home_cards_mask` 生成 `MF_CHECKED`/`MF_UNCHECKED`：

| cmd | 卡片 | 位 |
|---|---|---|
| 326 | 日历月视图 | 8 (`CARD_CALENDAR`→`MASK_WEEK`) |
| 327 | 日程列表 | 16 (`CARD_AGENDA`→`MASK_AGENDA`) |
| 328 | 待办事项 | 4 (`CARD_TODO`→`MASK_LIST`) |
| 329 | 媒体大卡片 | 1 (`CARD_MUSIC`→`MASK_MUSIC`) |
| 330 | 番茄钟与专注 | 2 (`CARD_TIMER`→`MASK_TIMER`) |
| 331 | 快捷笔记 | 32 (`CARD_NOTES`→`MASK_NOTES`) |
| 332 | 天气 | 64 (`CARD_WEATHER`→`MASK_WEATHER`，默认关) |
| 333 | 系统状态 | 128 (`CARD_SYS`→`MASK_SYS`) |

（`MENU-IDS.md` 已登记 325–333 与 311，本批未改 MENU-IDS。）

## 5. `src/main.blood` 新增 helper / 状态 / 处理结构（Pass 2B–2E 不要覆盖）

### 5.1 新增 `priv fn`（全部在 `home_timer_label` 之后、`clamp_len` 之前）

| helper | 作用 / needs |
|---|---|
| `cards_dir() -> str` | `%APPDATA%\Tidebar`（home_cards.json 目录）；`Env` |
| `cards_path() -> str` | `%APPDATA%\Tidebar\home_cards.json`；`Env` |
| `cards_load() -> tidebar.home_cards_cfg.Cfg` | 缺文件/坏 JSON 回退 `cfg_default()`；`Env, Fs` |
| `cards_save(c)` | `to_json` + `make_dir_all` + `Win.write_atomic`；`Env, Fs, Arena, Win` |
| `notes_md_dir() -> str` | `%LOCALAPPDATA%\Tidebar\notes`（`LOCALAPPDATA` 缺失 → `""`）；`Env` |
| `notes_md_existing(dir) -> Vec<str>` | `Fs.list` 取现有文件名（启动孤儿基线）；`Fs` |
| `notes_md_sync(notes, mut written) -> i32` | `notes_files.files_to_write` → 原子写 `<stem>_<id>.md` → 删 `orphan_tidebar_files` 返回的旧文件；`Win, Env, Fs, Arena` |
| `ics_local_path() -> str` | `%APPDATA%\Tidebar\Tidebar-local.ics`；`Env` |
| `ics_sources() -> (str, Vec<str>)` | `ics_candidates()[0]` 为可写本地文本，其余存在候选只读拼接为 external；`Env, Fs` |
| `occ_before_home(a, b) -> bool` | 排序键：绝对开始分钟 → all_day 优先 → 时长升序 |
| `sort_occs_home(mut v)` | 对合并列表做稳定插入排序 |
| `ics_merged_occs(local_text, ext_texts, custom, start_day, days) -> Vec<Occ>` | `ics_local.expand_sources` → `home_store.day_occs` 按日拆分；若 `custom`（legacy events.json）非空则追加 `custom_day_occs` 并排序；纯内存 |
| `ics_home_events(local_text, ext_texts, custom, today_day) -> Vec<HomeEvent>` | 今日 `ics_merged_occs(..., today_day, 1)` 截断到 `HOME_EVENTS_MAX` → `panel_home.events_from_occs` |
| `ics_append_plan(plan) -> bool` | `KIND_EVENT`：`ics_local.build_local_with_new` + `home_store.write_home_file` 原子写 `Tidebar-local.ics`；`Env, Fs, Arena, Win` |
| `prompt_and_add_home(title, prompt, ref_day, now_min, mut board, today_day) -> i32` | 调 `bridge_tin.Native.run`（512 B 缓冲，CStr `(addr,len)`）；`parse_add(txt, ref_day, now_min)`；`KIND_EVENT`→`ics_append_plan`；todo/note→`apply_add` + `save_board`；返回 added kind 或 0；`Win, bridge_tin.Native, Env, Fs, Arena` |

### 5.2 `run_app` 新增状态变量（位于 `home_state`/`today_day` 附近）

```blood
let home_board = tidebar.home_store.load_board(tidebar.home_store.board_path())
let home_state = tidebar.panel_home.state_new()
let today_day = tidebar.calendar.days_from_civil(...)
let home_custom: Vec<tidebar.home_store.CustomEvent> = tidebar.home_store.load_events(tidebar.home_store.events_path())
let ics_local_text = ""
let ics_ext_texts: Vec<str> = Vec.new()
let ics_poll_ms: i32 = 0
let home_events_cache: Vec<tidebar.panel_home.HomeEvent> = Vec.new()
let cal_state = tidebar.panel_calendar.state_new(today_day)
let cal_occs: Vec<tidebar.calendar.Occ> = Vec.new()
let cal_hover: i32 = -1
let notes_md_written: Vec<str> = Vec.new()
let notes_md_dirty = false
let notes_md_ms: i32 = 0
let home_cards_st = cards_load()
tidebar.bridge.Win.set_home_cards_mask(tidebar.home_cards_cfg.mask_for(home_cards_st))
```

启动 seed：`ics_sources()` 初始化 `ics_local_text/ics_ext_texts/home_events_cache`；`notes_md_written = notes_md_existing(notes_md_dir())`；`if home_board.notes.len() > 0 { notes_md_dirty = true }`（预写便签启动 1.5 s 后自动镜像）。

### 5.3 主循环节流块（位置：clipboard watcher `cl_ms >= 400` 之后、`// Global hotkeys` 之前）

- **C-07 2 s poll**：`ics_poll_ms += dt_ms; if >= 2000 { ics_poll_ms = 0; let (ltext, etexts) = ics_sources(); compare ltext/etexts 变化; 更新 ics_local_text/ics_ext_texts; home_events_cache = ics_home_events(...); if changed { repaint = true }; if panel_id == 13 && changed { cal_occs = ics_merged_occs(..., grid_start(cal_state), GRID_DAYS) } }`。**绝不在 draw 读盘**。
- **C-06 notes debounce**：紧随其后 `if notes_md_dirty { notes_md_ms += dt_ms; if notes_md_ms >= 1500 { notes_md_ms = 0; notes_md_dirty = false; let _ = notes_md_sync(home_board.notes, mut notes_md_written) } }`。

### 5.4 菜单 cmd 处理（在 `cmd` 链内，位于 `cmd == 310` 之前）

- `cmd == 311`：`cal_state = state_new(today_day)`；`cal_occs = ics_merged_occs(ics_local_text, ics_ext_texts, home_custom, grid_start(cal_state), GRID_DAYS)`；`cal_hover = -1`；`panel_id = 13`；`panel_w/h = panel_calendar.W/H (420×480)`；`prev_on = ov_on = false`；**`set_key_mode(1)`**（键盘导航/ Esc 需要）；`repaint = true`。
- `cmd >= 326 && cmd <= 333`：`cid = cmd - 325`；`is_enabled(home_cards_st, cid)`；`set_enabled(mut home_cards_st, cid, !cur)`；`cards_save(home_cards_st)`；`set_home_cards_mask(mask_for(home_cards_st))`；`repaint = true`。

### 5.5 Home `act` 处理结构现况（`panel_id == 8`，仅 `ev.kind == 1 && in_panel`）

```text
hid = panel_home.home_hit_cfg(home_cards_cfg.mask_for(home_cards_st), home_state, x, y)
hc  = panel_home.clips_from_history(cl_hist, mins, 4)
he  = home_events_cache
act = panel_home.home_click(hid, mut home_state, mut home_board, today_day, hc, he)

act == 0 && hid in [TODO_ID_BASE(100), TODO_ID_BASE+TODO_VISIBLE(5)) -> save_board + notes_md_dirty=true, notes_md_ms=0
act 300..302 -> bridge_media.control(music_cmd_for_id(act))
act 400     -> panel_id = 4 (timer)
act 401/402 -> panel_timer.click_preset(1/2, mut tm, mono_ms)
act 403     -> timer.pomo_start(mut pm, mono_ms)
act 450     -> panel_id = 5 (settings, set_hover = -1)
act 600..603 -> bridge_clip.write_text(hc[ri].text)
act 710     -> prompt_and_add_home("添加到今天", prompt, today_day, mins, mut home_board, today_day)
               KIND_TODO  -> home_state.tab = TAB_TODOS; notes_md_dirty=true, notes_md_ms=0
               KIND_NOTE  -> notes_md_dirty=true, notes_md_ms=0
               KIND_EVENT -> home_state.tab = TAB_CAL; re-read ics_sources -> update ics_local_text/ext_texts/home_events_cache; ics_poll_ms=0
```

没有 `home_add_on/home_add_q` 行内胶囊，也没有 `home_add_esc`；Esc 逻辑保持原样（`if ev.kind == 8 && ev.pad == 27 { sm_close = true }`）。
绘制（`pan_vis == 8`）：`he = home_events_cache`；`panel_home.home_draw_cfg(pf_vis.rect.x, pf_vis.rect.y, p, home_state, home_board, today_day, mins, home_timer_label(...), hc, he, home_cards_cfg.mask_for(home_cards_st), -1)`。

### 5.6 日历面板如何开关（`panel_id == 13` / cmd 311）

- **打开**：菜单「面板与工具 → 日历月视图」（cmd 311）→ 见 §5.4。
- **键鼠分支**（位于 `panel_id == 11` 与 `panel_id == 5` 之间）：
  - `ev.kind == 8`：
    - `vk == 113 (F2)` 或 `vk == 13 (Enter)`：`civil_from_days(cal_state.sel_day)` 生成标题 `添加到 M月D日`，`prompt_and_add_home(ctitle, cprompt, cal_state.sel_day, -1, mut home_board, today_day)`；`KIND_EVENT` → 重读 `ics_sources`、刷新 `home_events_cache` + `cal_occs`、`ics_poll_ms = 0`；todo/note → `notes_md_dirty = true, notes_md_ms = 0`。
    - `vk == 37/39/38/40`（←/→/↑/↓）：`select_day(mut cal_state, cal_state.sel_day + step)`（`-1/+1/-7/+7`）；月份变化时重算 `cal_occs`。
    - `vk == 33/34`（PageUp/PageDown）：`shift_month(mut cal_state, -1/+1)`；月份变化时重算 `cal_occs`。
  - `ev.kind == 3`：`hit()` → `cal_hover`。
  - `ev.kind == 1 && in_panel`：`hit()` → `panel_calendar.click(cid, mut cal_state, today_day)`；`ID_CLOSE (210)` → `sm_close = true`；月份变化重算 `cal_occs`。
  - **Esc**：沿用全局 `ev.kind == 8 && ev.pad == 27 → sm_close = true`；`sm_close` 收尾现有逻辑执行 `panel_id = 0; set_key_mode(0)`。
- **绘制**：`pan_vis == 13`（位于 `pan_vis == 11` 与 `pan_vis == 12` 之间）→ `panel_calendar.draw_with_hover(pf_vis.rect.x, pf_vis.rect.y, p, cal_state, today_day, cal_occs, cal_hover)`。
- **Stash（panel_id 14 / cmd 312）未接**，留 Pass 2B+；`MENU-IDS.md` 保留 312 登记。

## 6. 测试脚本与期望值同步

- `tools/verify-panels.py`：`ITEMS` 加第 13 项 `日历月视图`；`PANELS` 加 `("日历月视图", "calendar", 420.0, 480.0)`；`OPEN_TIMEOUT["calendar"]=3.0`；`BRIGHT_MIN["calendar"]=700`；文案/断言改 thirteen；实机 **49/49**。
- `tools/verify-startmenu.py`：`PANEL_ITEMS` 加 `日历月视图`；断言改 thirteen；实机 **15/15**。
- `tools/verify-wave2-panels.py`、`tools/verify-prd-p1.py`、`tools/verify-panel-motion.py`：**未改**（按标签查找面板，不依赖子菜单项数/索引）；回归分别 23/23、29/29、51/51。
- 全局检查过 `tools/`：无其它 12 项硬编码断言（`verify-prd-wave.py` 的菜单树仅自测模糊匹配，不依赖真实菜单项数）。
- 新增 `tools/verify-pass2a-home.py`（**74/74**）：全部实机操作使用临时沙箱 `APPDATA`/`LOCALAPPDATA`（子进程环境变量重定向，用户真实配置与剪贴板不写；结束时核对真实目录 manifest 未变）。截图 `docs/verify/m2/p2a-*.png`（home-persist、home-persist-restart、home-schedule、home-quickadd-todo、home-quickadd-event、home-note-add、home-mask-todo-off、calendar、dialog）。覆盖：Home todo 跨关闭重启（像素 diff=0 + 文件）、勾选落盘、2 便签 `.md` 镜像、`.ics` 本地+外部展示与 2 s 轮询删除/恢复、Home 710 TIN_AUTO 待办/日程/便签与真实对话框 Esc 取消、日历面板尺寸/翻月/今天/选日/PageDown/PageUp/F2/Esc、卡片菜单 8 项 cmd id + 默认 MF_CHECKED + 待办开关落盘/绘制消失不可点/恢复、外部 `calendar.ics` 始终未改。

## 7. 与契约的偏差 / 决策（Pass 2B–2E 注意）

1. **`prompt_and_add_home` 签名**：不含 `mut custom`（S1b 原签名有）。事件类快速添加（Home 710 与日历 F2/Enter）**只写 `Tidebar-local.ics`**（`ics_append_plan`），不写 `events.json`，避免本地 `.ics` 与 legacy `events.json` 合并时重复；`home_custom` 仍在启动时从 `events.json` 读入并只读合并（兼容旧数据）。`events.json` 仍存在于 `home_store.blood`，只是 main 不再写它。
2. **日历 Enter**：`panel_calendar` 没有键盘焦点游标；Enter 与 F2 同义（对当前选中日打开「在选中日添加」），方向键改变选中日。`PageUp/PageDown` 翻月后 `shift_month` 会把选中日落到新月 1 日（模块既定行为），F2/Enter 以当时选中日为准。
3. **Home 卡片菜单**：放在「安全与任务栏」之后（顶级，不进「面板与工具」）；`tb_menu()` 每次打开重建勾选状态，无需额外菜单刷新导出。`g_home_cards_mask` 默认 191。
4. **Home 状态/默认**：Home 通过 cmd 288 打开仍 `set_key_mode(0)`（无键盘捕获；Esc 不保证生效，既有测试用 bar 点击关闭）；`panel_id == 13` 改为 `set_key_mode(1)` 以支持键盘与 Esc。
5. **`home_draw_cfg` lang 参数** 固定 `-1`（保持原中文文案）；若 Pass 2B+ 接 i18n，把 `-1` 换成解析语言索引。
6. **`--reset` 语义**：只重置 settings + `suppress_ghosts`；不影响 `home.json/events.json/Tidebar-local.ics/home_cards.json/notes\` 读取（黑盒重启测试仍用 `--reset` 以保持空 bar 尺寸稳定）。
7. **`win_enum.cpp` 的 `pins.txt`** 仍使用真实 `%APPDATA%`（`SHGetFolderPathW`），`TIDEBAR_NO_IMPORT=1` + `--reset` 下不会读写；其它新增路径全部读 env，沙箱重定向有效。`settings_dir()`（仅 `tb_open_settings_folder`）同样用 real APPDATA。

## 8. 门禁数字（本批最终构建 `blood build -o dist/tidebar.exe`）

- `blood check` ok；`blood test --timeout 15` **1557/1557**（failed=0 skipped=0 refused=0）；`dist/tidebar.exe` 1.7 MB，PE 无 VCRUNTIME/MSVCP（m0 gate 校验）。
- `tools/verify-pass2a-home.py` **74/74**；`tools/verify-panels.py` **49/49**；`tools/verify-wave2-panels.py` **23/23**；`tools/verify-prd-p1.py` **29/29**；`tools/verify-panel-motion.py` **51/51**；`tools/verify-startmenu.py` **15/15**；`tools/verify-taskbar.py` **14/14**；`tools/verify-switcher.py` **18/18**。
- `tools/tests/m0_gate.py`：**见 `status/pass2a-integrator.md` / `docs/verify/m0/m0-gate-results.json`**（本批在共享锁 `gui_run.py --owner pass2a` 下跑 `tools/run_quiet_gate.py`）。
- `tools/check-license.py` PASS；`tools/check-prd-coverage.py` PASS（50 ID）。
