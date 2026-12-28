# screen-battery status (B5c / E-03 面板 + E-02 低电提醒纯模型)

- Worktree: `C:/Users/18225/orca/workspaces/Tidebar/b5-tray-plus` (merged main @ f3f3eb7; clean)
- State: **2 new files complete + committed; integration snippets validated via temp-copy blood check; GUI verify pending lead**
- Contract: `E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-SCREEN-BATTERY.md`

## Delivered (only new files; no existing file touched)
1. `src/battery_alert.blood` — `tidebar.battery_alert`: pure low-battery state machine `new_alert()/check(mut st, pct, present, charging) -> 0|20|10` (current-level priority: <=10 fires 10 and consumes both arms; 11..20 fires 20 once; charging or >25% re-arms; 21..25 hysteresis; no-battery / unknown pct silent; `plugged_prev`), `battery_line()` ("78% · 充电中"/"78% · 电池供电"/"电量未知"/"未检测到电池"), `fmt_minutes()` ("45 分钟"/"1 小时 23 分"), `alert_title()/alert_sub()`. **15 tests**.
2. `src/panel_screen.blood` — `tidebar.panel_screen`: 520x440 pure panel (`draw(px,py,p,today_min,week_vals,apps_names,apps_min,bat_line)`, `hit(x,y)` -> 20 wallpaper-next / 210 close). Hero big "今日屏幕使用" label + battery line + 7-day total; 7 rounded bars normalized to week max (today accent, others track; max=0 -> soft baseline + empty hint, no divide by zero; relative labels 今天/昨天/N 天前); Top-4 apps with name/progress bar/duration or soft empty state; read-only footer. **13 tests**.
3. Contract with exact snippets for `win/comp_host.cpp` top-level Dock menu (`316 屏幕使用时间…`, NOT in 面板与工具), `src/main.blood` helpers (load/save via `std.sys.Fs` + `Win.write_atomic` + `screentime.decode/encode/data_path`; foreground app via existing `bridge_clip.Native.source_exe` + `normalize_app`; snapshot from `total_for/week_totals/top_apps_n`), state vars, `cmd == 316`, 30s sampling / 5min atomic save / 10s panel refresh / 60s battery check, `panel_id == 17` event branch (close + `bridge_wp.Native.next()`), `pan_vis == 17` draw branch, and the C-01 pill_push follow-up snippet.
4. No `package.blood` change (no new C++), no new provide/needs (uses already-provided Win / bridge_clip / bridge_wp / std.sys.Fs / Env / Arena). No changes needed to verify-panels/verify-startmenu lists (top-level menu item; submenu lists unchanged).

## Verification run
- `blood check` -> `ok: check`
- `blood test -k battery_alert` -> 15/15 passed
- `blood test -k panel_screen` -> 13/13 passed
- full `blood test` -> 753/753 passed
- temp copy `D:/18225/Temp/scr-bat-int` with all contract patches applied -> `blood check` -> `ok: check`
- No `tidebar.exe`, no GUI verify, no `taskkill` (Integration Pass 1 rules respected).

## Known limits
- No `GetLastInputInfo` FFI: activity proxy = foreground exe change or cursor X change; 60s without change counts idle (video-watching static cursor may be under-counted; pure Y mouse movement may be missed).
- 30s sampling granularity: elapsed seconds attributed to the app foreground at sample time.
- Battery alert UI: pill (C-01) not wired into main yet, so alert only repaints; contract provides exact `pill_push` replacement once pill exists.
- Week labels are relative (今天/昨天/N 天前) because panel is pure and has no date; no weekday guessing.
- No clear/wipe button in panel (screentime.wipe() exists in model; future settings item).
