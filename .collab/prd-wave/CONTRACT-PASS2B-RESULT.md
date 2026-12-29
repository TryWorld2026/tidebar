# PRD Pass 2B — 集成结果摘要（Pass 2C–2E / Pass 3 必读）

- 工作树：`C:/Users/18225/orca/workspaces/Tidebar/pass2b-int`，分支 `TryWorld2026/pass2b-int`
- 基线 commit：`3a27b44`（`Merge pull request #4 from TryWorld2026/pr/pass2a-int`；Pass 1 + Pass 2A 已接线，`面板与工具` 13 项）
- 集成 commit：见 `status/pass2b-integrator.md`（本批唯一代码/文档 commit；无 push / 无 merge main / 无 PR）
- 范围：开始菜单 Pinned/Recent + MRU + UWP 入搜索与启动路由 + 卸载安全链 + B-04 开始菜单自定义（三开关/固定拖拽重排/右键菜单）+ Stash 暂存架（U-09 持久化默认关 + cmd 511 + 桌面拖入 + OLE 拖出钩子）+ 系统详情 Top 进程（顶级）+ 屏幕使用时间（顶级，主循环采样）+ Wi-Fi 列表（顶级）+ 电池 60s 检查。

## 1. `package.blood` `c_sources` 完整列表（最终顺序）

```text
["win/comp_host.cpp", "win/win_enum.cpp", "win/input.cpp", "win/content.cpp", "win/sysinfo.cpp", "win/crt_min.cpp",
 "win/clipboard.cpp", "win/hotkeys.cpp", "win/draw_extra.cpp", "win/launcher.cpp", "win/media.cpp", "win/net_winhttp.cpp", "win/screenshot.cpp",
 "win/survival.cpp", "win/sys_ext.cpp", "win/wallpaper.cpp", "win/draw_img.cpp", "win/tray_host.cpp",
 "win/notify_host.cpp", "win/net_audio.cpp", "win/clip_paste.cpp", "win/power.cpp", "win/text_input.cpp",
 "win/uwp_apps.cpp", "win/uninstall.cpp", "win/procs.cpp", "win/drop_target.cpp", "win/launch_ext.cpp", "win/drag_out.cpp"]
```

Pass 2B 只追加后 6 个 TU；`libs` / `c_flags` / `ld_flags` 未改（`windowsapp`/`ole32`/`shell32`/`advapi32` 均已在 libs）。PE 无 VCRUNTIME/MSVCP 导入（m0 gate 校验）。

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
                                                  return run_app()
```

`run_app` `needs` 在 Pass 2A 末尾（`..., tidebar.bridge_tin.Native`）之后追加：
`, tidebar.bridge_uwp.Native, tidebar.bridge_uninst.Native, tidebar.bridge_procs.Native, tidebar.bridge_dt.Native, tidebar.bridge_launch_ext.Native, tidebar.bridge_drag.Native`
（Pass 1/2A 的 20 个 service/host 依赖全部原样保留；`src/main.blood` 约第 2173 行）。

## 3. `win/comp_host.cpp` / `src/bridge.blood` 新增

- 全局：`int g_start_custom_mask = 7;`（bit0 显示「最近添加」/bit1 显示「最常用」/bit2 显示「推荐文件」）、`int g_stash_persist = 0;`（默认关），紧跟 `g_home_cards_mask`。
- 导出：`__declspec(dllexport) void tb_set_start_custom_mask(int32_t mask)`、`__declspec(dllexport) void tb_set_stash_persist(int32_t on)`（紧跟 `tb_set_home_cards_mask`，约 2073/2078 行）。`set_menu_state` 签名**未改**。
- `bridge.blood` 的 `Win` service 追加：`fn set_start_custom_mask(mask: i32) = "tb_set_start_custom_mask";`、`fn set_stash_persist(on: i32) = "tb_set_stash_persist";`（约 79/81 行）。
- 菜单（`tb_menu` kind 0，`win/comp_host.cpp` 约 2178–2207 行）：
  - **「面板与工具」14 项（顺序严格如下）**：`280 开始菜单`、`281 快捷设置`、`282 剪贴板历史`、`283 计时器 / 番茄钟`、`284 设置`、`285 截图`、`287 媒体控制`、`288 主页 / 待办与便签`、`289 AI 用量`、`290 系统托盘`、`291 通知中心`、`310 音频混音器`、`311 日历月视图`、**`312 Stash 暂存架`**。
  - **顶级菜单**（紧跟「面板与工具」后，**不进面板与工具**）：`314 系统详情`、`316 屏幕使用时间…`、`317 Wi-Fi 网络…`，以及子菜单 **「开始菜单自定义」**（`541 显示「最近添加」`、`542 显示「最常用」`、`543 显示「推荐文件」`，`MF_CHECKED` 镜像 `g_start_custom_mask`）。
  - 「安全与任务栏」子菜单末尾新增：分隔线 + `511 Stash 跨重启持久化`（`MF_CHECKED` 镜像 `g_stash_persist`，默认未勾选）。
- `MENU-IDS.md`（主工作树 + 仓库 `.collab/prd-wave/` 均同步）：登记 541–543、标注 311/312/314/316/317/511 为 Pass 2B 已接。

## 4. `src/main.blood` 新增 helper / 状态 / 处理结构（Pass 2C–2E 不要覆盖）

全部新增 helper 位于 `audio_fetch_outputs` 结束之后、`run_app()` 之前（约 1533–2170 行）；顶部新增常量 `SM_CTX_W=200.0`、`SM_CTX_ITEM_H=30.0`、`SM_CTX_PAD=6.0`、`SM_CONFIRM_W=400.0`、`SM_CONFIRM_H=160.0`。

### 4.1 主要 helper（精确签名，约行号）

| 行 | 签名 / 作用 |
|---|---|
| 1533 | `priv fn app_tidebar_dir() -> str needs { std.sys.Env }`（`%APPDATA%\Tidebar`） |
| 1540 | `priv fn app_tidebar_file(name: str) -> str needs { std.sys.Env }` |
| 1546 | `priv fn write_file_atomic(dir: str, path: str, text: str) needs { std.sys.Fs, std.mem.Arena, tidebar.bridge.Win }` |
| 1559 | `pub fn sm_stable_key(ai, apps, lnk_n, lnk_paths, uwp_map, uwp_aumids) -> str`（.lnk 全路径 / UWP AUMID） |
| 1600 | `pub fn sm_combine_apps(lnk_names, uwp_names, uwp_aumids) -> (Vec<str>, Vec<i32>)`（等价 `uwp_model.combine_apps` 的 UTF-8 安全实现；中文名不再触发 push_byte 违规） |
| 1632 | `priv fn sm_scan_all() -> (Vec<str>, Vec<str>, Vec<i32>, Vec<str>, i32)`（launcher 扫描 + `tb_uwp_refresh` + 合并；返回 apps/paths/uwp_map/uwp_aumids/lnk_n） |
| 1679 | `pub fn sm_route(ai, lnk_n, uwp_map) -> (i32, i32)`（0=launcher 索引 / 1=UWP 原始索引 / -1；纯逻辑） |
| 1687–1763 | `sm_custom_load/save/mask`、`sm_pins_path/exists/load/save/seed_pins/pin_names/after_scan` |
| 1776–1795 | `sm_home_save(pins_display, mru)`（`recent.json`）、`sm_home_load_mru()`、`sm_gated_recent(mru, custom)`（`show_most_used=false` → 空） |
| 1798 | `priv fn sm_open_ai(ai, apps, lnk_n, uwp_map, mut mru, pins_display) -> bool`（按 `sm_route` 调 launcher.open / bridge_uwp.launch，成功记 MRU 写 `recent.json`） |
| 1841–1906 | `sm_uninst_query_name`（`卸载 ` / `uninstall ` 前缀）、`uninst_fetch_apps`（`bridge_uninst.Native.refresh` + `shortcuts.app_from_registry`）、`sm_uninst_tip`（TIP 行 value=`tbuninst:<name>`）、`sm_uninst_of_row` |
| 1908 | `priv fn sm_rebuild_results(query, apps, mut uninst_apps, mut uninst_loaded) -> (Vec<SearchResult>, Vec<i32>)`（build + shortcuts + 卸载提示行置顶） |
| 1933–2024 | `sm_ctx_items_for`（过滤 `CTX_PIN_TASKBAR`）、`sm_ctx_origin`、`sm_ctx_item_at`、`sm_draw_ctx`、`sm_confirm_hit`、`sm_draw_confirm` |
| 2026–2065 | `stash_dir/path/load/save`、`stash_cfg_path/load/save`（`stash_cfg.json` `{"persist":true/false}`） |
| 2069 | `procs_snapshot(by_cpu) -> (Vec<str>, Vec<i32>, Vec<i32>)` |
| 2089–2145 | `screentime_dir/load/save/fg_app`、`screen_bat_line`、`screen_snapshot(s, date)` |
| 2148 | `wifi_snapshot() -> (Vec<str>, Vec<i32>, Vec<i32>, Vec<i32>)` |

`sm_activate`（约 247 行）签名已扩展：`(sel, res, rank, n_spec, mut tm, mut pm, now_ms, sm_apps, sm_lnk_n, sm_uwp_map, mut sm_mru, sm_pin_display) -> bool`，app 分支改调 `sm_open_ai`；特殊行保持原样（TIP 行返回 false）。

`draw_frame` 签名末尾新增 `sm_pinned: Vec<str>, sm_mru_keys: Vec<str>`；`panel_id == 1` 改调 `panel_start.start_draw2(pr.x, pr.y, p, sm_query, sm_res, sm_rank, sm_apps, sm_pinned, sm_mru_keys, sm_sel, sm_scroll)`。

### 4.2 `run_app` 新增状态变量（约 2450–2605 行）

```blood
// Start menu (panel 1)
let sm_lnk_n: i32 = 0
let sm_lnk_paths: Vec<str> = Vec.new()
let sm_uwp_map: Vec<i32> = Vec.new()
let sm_uwp_aumids: Vec<str> = Vec.new()
let sm_pins = sm_pins_load()                 // start_pins.json
let sm_pin_display: Vec<str> = Vec.new()      // 派生显示名（build_home/start_draw2 用）
let sm_mru = sm_home_load_mru()               // recent.json
let sm_custom = sm_custom_load()              // start_custom.json
let sm_recent_keys: Vec<str> = sm_gated_recent(sm_mru, sm_custom)
let sm_ctx_open = false; let sm_ctx_app: i32 = -1; let sm_ctx_sel: i32 = -1
let sm_ctx_x: f32 = 0.0; let sm_ctx_y: f32 = 0.0
let sm_ctx_items: Vec<tidebar.start_custom.CtxItem> = Vec.new()
let sm_pin_press: i32 = -1; let sm_pin_press_x: f32 = 0.0; let sm_pin_press_y: f32 = 0.0; let sm_pin_drag = false
let sm_uninst_pending = false; let sm_uninst_name = ""; let sm_uninst_hover: i32 = -1
let sm_uninst_loaded = false; let sm_uninst_apps: Vec<tidebar.shortcuts.InstalledApp> = Vec.new()
// Stash / drop-in
let sa_persist = stash_cfg_load()             // 默认 false
let sa_stash = tidebar.stash.stash_new(); if sa_persist { sa_stash = stash_load() }
let sa_scroll: i32 = 0; let sa_hover: i32 = -1
let sa_drag_cid: i32 = -1; let sa_drag_x: f32 = 0.0; let sa_drag_y: f32 = 0.0
let sa_drag_started = false; let sa_drag_payload = ""
let dt_seq: i32 = 0
// System / screen / battery / wifi
let ps_tab: i32 = 0; let ps_by_cpu: i32 = 1; let ps_names/ps_cpus/ps_mems; let ps_hover: i32 = -1; let ps_ms: i32 = 0
let sc = screentime_load(); let sc_app = ""; let sc_last_ms: i64 = mono_ms; let sc_active_ms: i64 = mono_ms
let sc_cx: f32 = -9999.0; let sc_sample_ms: i32 = 0; let sc_save_ms: i32 = 0; let sc_dirty = false
let scr_today_min: i32 = 0; let scr_week: Vec<i32>; let scr_names: Vec<str>; let scr_mins: Vec<i32>
let scr_bat_line = ""; let scr_ms: i32 = 0
let bat_st = tidebar.battery_alert.new_alert(); let bat_ms: i32 = 0; let bat_alert_lvl: i32 = 0
let wf_names/wf_signals/wf_secured/wf_connected; let wf_sel: i32 = 0; let wf_scroll: i32 = 0; let wf_hover: i32 = -1
```

另外 `let dt_ok = false` 在 `let init_vis` 之前（约 2208 行），`Win.init` 后 `dt_ok = bridge_dt.Native.attach_found() != 0`（约 2276 行）；启动时推送 `set_start_custom_mask(sm_custom_mask(sm_custom))`、`set_stash_persist(...)`。

### 4.3 扫描/打开路径与主循环新块

- WinTap（约 2688 行）与 cmd 280（约 3290 行）两处：重置 overlay/pin 状态 → 首次 `sm_scan_all()` + `sm_after_scan(mut sm_pins, mut sm_pin_display, ...)`（缺 `start_pins.json` 时播种前 10 个稳定 key）→ `sm_recent_keys = sm_gated_recent(...)` → `sm_rebuild_results(...)`。
- 主循环 drop-in（约 2736 行，`// Global hotkeys` 之前）：`bridge_dt.Native.seq()` 变化 → `drop_route.plan_for_paths(paths, panel_id == 14)` → Stash（`stash_add` 逐条；仅 `sa_persist` 时 `stash_save`）或剪贴板历史（`clipboard.add_files`）。
- 主循环刷新（约 5238–5315 行，`// ---- style ----` 之前）：系统详情 `panel_id==15` 每 2000ms `procs_snapshot`；screentime 每 30000ms 采样、每 300000ms 脏写、`panel_id==17` 每 10000ms 刷新快照；电池 `bat_ms>=60000` 调 `battery_alert.check(mut bat_st, ...)`，仅缓存 `bat_alert_lvl`（C-01 胶囊未接，无弹窗；Pass 2C 接 pill 时替换此处注释即可，勿重复初始化 `bat_st`）。

### 4.4 菜单 cmd 处理（`cmd` 链，约 3568–3665 行，位于 `cmd == 311` 之后、`cmd >= 326` 之前）

- `cmd == 312`：重置 `sa_scroll/sa_hover/sa_drag_*`；`panel_id=14`；`panel_w/h = panel_stash.W/H (480×460)`；`set_key_mode(1)`。
- `cmd == 314`：重置 `ps_*`；`procs_snapshot(1)`；`panel_id=15`；`panel_w/h = panel_sys.W/H (460×520)`；`set_key_mode(1)`。
- `cmd == 316`：`screen_snapshot(sc, date_num)` + `screen_bat_line()`；`panel_id=17`；`panel_w/h = panel_screen.W/H (520×440)`；`set_key_mode(1)`。
- `cmd == 317`：`wifi_snapshot()`；`panel_id=18`；`panel_w/h = panel_wifi.W/H (420×500)`；`set_key_mode(1)`（契约原写 0；本批统一为 1 以便 Esc 关闭）。
- `cmd == 511`：翻转 `sa_persist` → `stash_cfg_save` + `set_stash_persist`；开启时把已有 `stash.json` 合并进内存 `sa_stash` 并落盘（不丢弃旧数据）；关闭不删文件。
- `cmd == 541/542/543`：翻转 `sm_custom` 对应布尔 → `sm_custom_save` + `set_start_custom_mask` + 刷新 `sm_recent_keys`。

### 4.5 面板事件分支（`panel_id != 0` 块）

- `panel_id == 1`（约 3629 行起，整段重写）：overlay 优先（`sm_uninst_pending` 确认卡：取消/打开系统设置/点卡外/ Esc 仅关 overlay；`sm_ctx_open` 右键菜单：hover/点击执行 `start_custom.ctx_plan`：PIN_LIST_CHANGE → pin_add/remove + `sm_pins_save` + 重算显示名；OPEN_FOLDER_SELECT → `bridge_launch_ext.reveal`；RUN_AS → `open_as`；OPEN_SETTINGS_URI → 打开确认卡）；普通事件：字符/Backspace 重建结果、`↑↓` 在首页 Pinned+Recent 槽位间移动、Enter 打开选中槽/搜索结果、Pinned 按下记 `sm_pin_press`、移动 >8 DIP 进入拖拽重排（`pin_move` + 立即落盘）、释放未拖动才启动 Pinned；Recent 行按即启动；搜索行支持卸载提示行；`ev.kind == 7 && in_panel` 打开右键菜单；`ev.kind == 2` 结束 Pinned 手势。Esc 对 overlay 的拦截通过新局部 `sm_ctx_esc_block` 传入全局关闭判断（约 4574 行改为 `&& !sm_ctx_esc_block`）。
- `panel_id == 14`（约 4450 行）：hover/滚轮；按下行时若为文件类（`drag_is_file`）记录 `sa_drag_*`，移动 >8 DIP 调用 `bridge_drag.Native.drag_files`（copy-only，阻塞至拖放结束）；点击处理沿用 S6 契约（SA_COPY 写剪贴板、SA_OPEN_PATH、SA_ADD_CLIP、SA_PIN/REMOVE/CLEAR 仅 `sa_persist` 时 `stash_save`、SA_CLOSE）。
- `panel_id == 15`（约 4550 行）：hover、关闭、页签切换、排序切换（重新 snapshot）、任务管理器/存储按钮（测试不点）。
- `panel_id == 17`（约 4583 行）：关闭 × 与壁纸下一张 chip（测试不点）。
- `panel_id == 18`（约 4594 行）：hover、关闭、刷新（`wifi_scan` + snapshot）、打开 Wi-Fi 设置、点行（已连接仅选中；未连接打开 `ms-settings:network-wifi`）、滚轮。

### 4.6 绘制分支（`if pf_vis.active` 内，约 5648–5700 行）

- `pan_vis == 1`：在 `draw_frame` 的 `start_draw2` 之后叠画 `sm_draw_ctx` / `sm_draw_confirm`。
- `pan_vis == 14`：`panel_stash.draw(x, y, p, sa_stash, sa_scroll, sa_hover, dt_ok)`。
- `pan_vis == 15`：`panel_sys.draw(x, y, p, ps_tab, ps_by_cpu, ps_names, ps_cpus, ps_mems, Win.sys_disk_gb(), ps_hover)`。
- `pan_vis == 17`：`panel_screen.draw(x, y, p, scr_today_min, scr_week, scr_names, scr_mins, scr_bat_line)`。
- `pan_vis == 18`：`panel_wifi.draw(x, y, p, wf_names, wf_signals, wf_secured, wf_connected, wf_scroll, wf_hover)`。

### 4.7 新增纯逻辑测试（main.blood 末尾，约 5799–5950 行，6 条）

`pass2b sm_route maps .lnk and UWP combined indices without crossover`、`pass2b combine_apps + sm_route keeps click N pointing at the right backend`（含中文 UWP 名与非法 AUMID）、`pass2b uninstall query prefix parser accepts 卸载 and uninstall forms`、`pass2b start-menu context menu geometry clamps inside the 640x460 panel`、`pass2b uninstall confirmation card hit zones (cancel vs settings)`、`pass2b show_most_used gates the Recent MRU rows`。

## 5. 测试脚本与期望值同步

- `tools/verify-panels.py`：`ITEMS`/`PANELS` 14 项（末尾 `("Stash 暂存架","stash",480,460)`）；`OPEN_TIMEOUT["start"]=8.0`（首次开始菜单触发 UWP 冷扫描）；`BRIGHT_MIN["start"]=1200`、`["stash"]=500`；文案 fourteen；实机 **52/52**。
- `tools/verify-startmenu.py`：`PANEL_ITEMS` 14 项；文案 fourteen；开始菜单两次打开 `wait_width` 超时 3→8s；实机 **15/15**（首页 Pinned 网格替换旧列表后，原断言 `paints search box + app list + footer` / `typing cal filters` / `backspace restores` 仍全部通过）。
- `tools/verify-prd-p1.py`：仅把开始菜单打开后的 `wait_dip` 超时 3→8s（UWP 冷扫描），其余不动；实机 **29/29**。
- 新增 `tools/verify-pass2b-panels.py`（**70/70**）：构造未分组 dummy 窗口类 `TidebarP2BDummyWnd` 的临时 exe + 2 个临时 `.lnk`（用户 Start Menu Programs，finally 删除），真实点击/拖拽/右键/WM_DROPFILES/SendInput 风格按键验证本批全部特性；沙箱 `APPDATA`/`LOCALAPPDATA` + 真实配置目录/剪贴板备份恢复 + manifest 比对；截图 `docs/verify/m2/p2b-*.png`（19 张）。
- 新增 `tools/verify-pass2b-drag.py`（**5/5**）：编译 `win/drag_out.cpp` + MTA host 运行 `tb_drag_out_selftest(1)`（不进入拖放循环、不碰剪贴板/文件），并校验 main 的 8 DIP 阈值与 `drag_model.DRAG_START_DIST` 一致。
- 其它回归未改脚本：`verify-wave2-panels.py` 23/23、`verify-pass2a-home.py` 74/74、`verify-panel-motion.py` 51/51、`verify-taskbar.py` 14/14、`verify-x02.py` 36/36、`verify-switcher.py` 18/18；`verify-prd-wave.py` 19 passed / 1 skipped / 0 failed（其旧 C-06 探测 SKIP 与本批无关；面板模糊查找已实际打开 Stash 与 系统详情并通过）。

## 6. 与契约的偏差 / 决策（Pass 2C–2E 注意）

1. **「面板与工具」= 14 项**（仅追加 Stash 312；系统详情 314 按协调者执行令/DECISIONS U-13 放**顶级菜单**，未进子菜单）。`verify-panels`/`verify-startmenu`/`verify-prd-wave` 均按 14 项/模糊查找验证通过。
2. **`sm_combine_apps` 替代 `uwp_model.combine_apps`**：`uwp_model.dup()` 逐字节 `std.text.push_byte` 在中文/非 ASCII 应用名上触发 Blood 运行时 `requires_violation`（实测本机系统语言下 UWP 名含中文直接 trap 退出 101）。未改模块内部，改在 main.blood 提供等价 UTF-8 安全实现（并保留 `uwp_model.uwp_index_for`/`is_uwp_aumid`），新增 6 条单测锁定映射；后续若修模块可切回。
3. **B-04 三开关的显隐实现程度**：`show_recently_added` / `show_most_used` / `show_recommended` 均入 `start_custom.json` 且菜单勾选镜像；其中 `show_most_used` 实测控制首页 Recent(MRU) 行显隐，另两项暂无对应独立面板区块（仅持久化）。B-04 仍为 `进行中`。
4. **B-04 右键「固定到任务栏」**：`start_custom.ctx_items` 会给出该项，但宿主无原生 `taskbarpin` 导出，本批从自绘菜单中过滤掉，避免死入口；右键「打开文件位置」「以管理员运行」已接线（自动化不点击，避免拉起资源管理器/UAC）。
5. **卸载**：统一走自绘确认卡；确认只打开 `ms-settings:appsfeatures`，**不执行 UninstallString**（main 无 `uninstall_run`；测试静态断言锁定）。`uninstall xxx` 行标题取计划匹配名（`plan_uninstall_name`，steam 列表本批为空）。
6. **Stash 持久化（U-09）**：默认不读不写 `stash.json`；开启 cmd 511 时把磁盘旧条目合并进会话（不覆盖丢数据）并落盘；关闭不删旧文件。`stash_cfg.json` 用简写 JSON `{"persist":true/false}`。
7. **面板键盘模式**：新增 14/15/17/18 四个面板（Wifi 契约原写 0）统一 `set_key_mode(1)` 以便 Esc 关闭；关闭统一回 `set_key_mode(0)`。
8. **UWP 启动**：未做自动实机点击验收（看门狗每 0.2s 最小化 ApplicationFrameWindow，避免启动计算器等）；`.lnk` 启动与 MRU 已用真实临时快捷方式 + dummy 窗口验证。UWP 条目不分组到 Dock（图标为字母磁贴），仅出现在开始菜单 Pinned/Recent/搜索。
9. **OLE 拖出**：`win/drag_out.cpp` 已入 c_sources + provide；仅 Stash 文件/文件夹/图片行按住移动 >8 DIP 触发 `drag_files`（点击行仍立即复制）。自动化只跑 selftest/阈值，不模拟真实拖出。
10. **屏幕/电池**：`sc_last_ms/sc_active_ms` 初值取启动时 `mono_ms`；`bat_alert_lvl` 仅缓存未弹窗；screentime 采样 30s / 写 5min / 面板 10s 均为常量硬编码，便于 Pass 2C 复用。

## 7. 沙箱测试注意事项（Pass 2C–2E 照做）

- 任何写配置/`stash*.json`/`recent.json`/`start_pins.json`/`start_custom.json`/`screentime.json` 的测试：子进程环境变量 `APPDATA`/`LOCALAPPDATA` 指向临时目录（新增路径全部读 env）；同时备份恢复真实 `%APPDATA%\Tidebar`、`%LOCALAPPDATA%\Tidebar` 并最终比对 manifest（`verify-pass2b-panels.py` 已内置；`win/comp_host.cpp settings_dir()` 仍用真实 APPDATA，仅 `tb_open_settings_folder` 用到）。
- 剪贴板测试前后备份/恢复文本（不打印内容）。
- 启动临时 Start Menu `.lnk` 的测试请用唯一文件名、测试完删除；并使用**不在 `TIDEBAR_TEST_CLASS` 里的窗口类**的 dummy exe，否则会被分组进 Dock 改变 bar 几何使菜单坐标失效。
- 首次打开开始菜单会同步做 `launcher.scan` + `tb_uwp_refresh`（本机 ~1s，慢机 1.5–4s）：`verify-panels`/`verify-startmenu`/`verify-prd-p1` 均已把开始菜单等待超时调到 8s；新脚本请照做。
- 所有启动 `tidebar.exe` / `taskkill /IM tidebar.exe` 必须在 `E:/CodingXM/Tidebar/.collab/gui_run.py --owner <name>` 锁内；`verify-pass2b-drag.py` 不启动 tidebar、可锁外跑。

## 8. 门禁数字（最终构建）

- `blood check` ok；`blood test --timeout 20` **1929/1929**（failed=0 skipped=0 refused=0）；`dist/tidebar.exe` 构建成功，PE 无 VCRUNTIME/MSVCP。
- `tools/verify-pass2b-panels.py` **70/70**；`tools/verify-pass2b-drag.py` **5/5**。
- `tools/verify-panels.py` **52/52**；`tools/verify-startmenu.py` **15/15**；`tools/verify-wave2-panels.py` **23/23**；`tools/verify-prd-p1.py` **29/29**；`tools/verify-pass2a-home.py` **74/74**；`tools/verify-panel-motion.py` **51/51**；`tools/verify-taskbar.py` **14/14**；`tools/verify-x02.py` **36/36**；`tools/verify-switcher.py` **18/18**；`tools/verify-prd-wave.py` 19 passed / 1 skipped / 0 failed。
- `tools/run_quiet_gate.py` → `tools/tests/m0_gate.py` **19/19**（共享锁 `gui_run.py --owner pass2b`）。
- `tools/check-license.py` PASS（189 源文件 / 24 系统库）；`tools/check-prd-coverage.py` PASS（50 ID；未新增已完成）。
