# Tidebar

A liquid-glass dock for Windows 11, written in **Blood** with a thin native C++ Win32 / DWM Acrylic / WinRT Compositor / Direct2D shim.

> **Current milestone: M1 — X-01 launch bounce, attention flash and PNG icon slice.** Up to three separated floating glass capsules — a dynamic app capsule, a clock capsule, and a Show desktop button (right end of the bar) — with live desktop blur, specular rim highlights, soft drop shadows, real app icons floating directly on the glass, distance-based spring magnification, drag-to-reorder slots with spring reflow, pinned apps (pins/order persisted to `%APPDATA%\Tidebar\settings.json`; a pinned app with no open window stays as a launchable ghost slot whose icon comes from its exe, clicking it relaunches the app, and unpinning removes the slot; first launch imports the Windows taskbar pinned shortcuts through `%APPDATA%\Tidebar\pins.txt`, overridable with `--import-pins` or `--import-pins-dir <dir>`), native right-click menus for apps and the dock (including per-island visibility: show apps island toggle, show desktop button toggle, corner radius and icon spacing overrides), live settings hot reload (the bar re-reads `settings.json` every ~600 ms; a corrupt file is quarantined to `settings.json.corrupt` and defaults are restored; older files without the new fields migrate in place), drag the bar horizontally to move it (offset persisted as `xoff`), 4 size tiers, bottom/top placement, tri-state auto-hide (never / smart when a maximized or near-fullscreen window covers the dock / always; the bar springs past the screen edge to a 3 DIP glass peek strip and returns on edge hover, bottom or top), hover preview cards with live DWM thumbnails (click to focus, × to close), and dock-menu switching of presets **LiquidGlass** (default) / **CalmGlass** / **Blood**, materials Live / Wallpaper / Solid, and appearance System / Dark / Light. The app context menu can hide an app from the bar (kept in `%APPDATA%\Tidebar\hidden.txt`, restored from the dock menu's 恢复隐藏的应用 entry) or pick a custom icon through the system file dialog (source path kept in `%APPDATA%\Tidebar\icons\<hash>.src`, reset with 重置图标; `.ico`, `.png`, `.exe` and `.dll` sources are accepted). Launching a closed or unfocused app bounces its slot icon until the window appears; windows that request attention (`HSHELL_FLASH`) get an amber slot highlight until they are focused or closed. The app context menu's 结束任务… asks for confirmation before terminating the app's process, and 属性 opens the shell property sheet for the executable.

| LiquidGlass (default) | CalmGlass | Blood |
| --- | --- | --- |
| ![LiquidGlass](docs/verify/m0/liquid-rest.png) | ![CalmGlass](docs/verify/m0/calm-rest.png) | ![Blood](docs/verify/m0/blood-rest.png) |

*Unedited live captures of `dist/tidebar.exe` on Windows 11 at 150% DPI. The blur inside each capsule is Windows Acrylic blurring whatever is behind the window — not a static screenshot.*

**Scope boundary:** M0 is a usable lightweight taskbar, not a complete shell yet: up to `MAX_GROUPS = 14` groups (up to 32 windows each, no `+N` overflow badge), no system tray, no calendar / network / volume flyouts, no auto-hide, no start menu / search / Alt-Tab. Full backlog and status: [`docs/PRD-STATUS.md`](docs/PRD-STATUS.md), [`docs/PRD.md`](docs/PRD.md).

---

## Why it looks like glass

1. **One pass-through HWND: DWM Acrylic live backdrop + WinRT Compositor glass islands**
   - Live sibling-window blur comes from `user32!SetWindowCompositionAttribute` (`ACCENT_ENABLE_ACRYLICBLURBEHIND = 4`) on the HWND; `SetWindowRgn` clips it to the union of the two rounded capsules so the 16 DIP gap and outer margins stay clear.
   - Each island is a `Windows.UI.Composition` `DesktopWindowTarget` visual tree: nine-grid SDF drop shadow, rounded-rect `GeometricClip` body (vertical tint gradient over a D2D content surface), and a 1 px gradient specular rim. Geometry lives in a `CompositionPropertySet` and drives expression animations (spring-backed on width changes).
   - Why not `HostBackdropBrush`? On this Windows 11 build it samples the desktop wallpaper, not sibling application windows behind our window; `SWCA` Acrylic blurs live windows. Recorded as `D-M0-1` in [`docs/verify/decisions.md`](docs/verify/decisions.md).
   - Click pass-through: `WM_NCHITTEST` returns `HTTRANSPARENT` outside each capsule's rounded-corner SDF; the region (rebuilt only on layout/DPI changes) also keeps cross-thread `WindowFromPoint` correct (`D-M0-2`).

2. **Icons float on glass — no idle backing boxes**
   - Group icons resolved via `WM_GETICON` (`ICON_BIG`, then `ICON_SMALL2`, 35 ms timeout), class icon, then `SHGetFileInfoW` on the exe; cached per group as premultiplied D2D bitmaps. Idle tile alpha is 0; hover shows a soft rounded pill.

3. **Spring physics in pure Blood** — sub-stepped damped harmonic oscillators (`physics.step_row`) with real `GetTickCount64()` frame dt clamped to 4–50 ms: hover magnification/lift with overshoot, click kick, clock-hover indicator.

4. **Idle means zero rendering** — redraw only on pointer events, minute tick, preset change, group change or unsettled springs; the loop blocks in `MsgWaitForMultipleObjectsEx` (`tb_wait_event`) — 16 ms while animating, 120 ms once settled — with a window rescan every 500 ms.

## Architecture

```mermaid
flowchart LR
    subgraph Blood["Blood (src/*.blood)"]
        M["main.blood<br/>event loop, input policy"]
        P["physics.blood<br/>sub-stepped springs"]
        L["layout.blood<br/>capsule geometry & hit test"]
        T["theme.blood<br/>glass styles & tokens"]
        R["preset.blood<br/>Liquid / Calm / Blood palettes"]
        C["clock.blood<br/>12h/24h formatting"]
        B["bridge.blood<br/>C FFI declarations"]
        M --> P & L & T & R & C
        M --> B
    end
    subgraph Native["Native shim (win/*.cpp)"]
        CH["comp_host.cpp<br/>HWND, SWCA Acrylic, WinRT Compositor"]
        CN["content.cpp<br/>D2D surface: icons, pills, dots, DirectWrite clock"]
        WE["win_enum.cpp<br/>EnumWindows + AUMID grouping, icons, actions"]
        IN["input.cpp<br/>messages, hit test, wait_event"]
        CH --- CN & WE & IN
    end
    B -- "extern \"C\" tb_*" --> Native
```

Blood owns state and policy (layout geometry, hit testing, springs, presets/theme tokens, 12/24h formatting, event dispatch). The C++ shim owns Win32 window / region / WM_NCHITTEST, the DWM Acrylic attribute, the WinRT Compositor visual tree, D2D/DirectWrite content, window enumeration/AUMID grouping and icon extraction.

FFI rules: strings cross as `(ptr_addr, byte_len)` built from `std.ffi.CStr` (Blood `str` is a 24-byte value type and must never be passed directly as a C string); `[T]` / `mut [T]` parameters expand to `(ptr, len)`; non-`move` structs pass as `const S*`. See [`docs/ENGINEERING-NOTES.md`](docs/ENGINEERING-NOTES.md).

## Build, test, run

Requires the Blood toolchain (`blood` 0.0.25+) on Windows 11.

```bash
blood test          # pure logic unit tests
blood build -o dist/tidebar.exe
./dist/tidebar.exe              # LiquidGlass, interactive
./dist/tidebar.exe --light      # LiquidGlass light variant
./dist/tidebar.exe --preset=1   # CalmGlass
./dist/tidebar.exe --preset=2   # Blood
```

`package.blood` sets `entry: "tidebar.main.main"` (dot-qualified symbol). Keep `blood lint --dead --entry tidebar.main.main` clean.

### Interactive controls

Icons are **real open top-level windows** grouped by AppUserModelID (fallback: process exe path). The dock uses `WS_EX_NOACTIVATE` and never steals focus.

| Action | Result |
| --- | --- |
| Hover an app icon | Distance-based spring magnification + lift + soft hover pill |
| Left-click an app icon | Activates the group's representative window; clicking again while it is foreground minimizes it |
| Middle-click an app icon | Opens a new instance (default; `--middle=close` closes the window, `--middle=cycle` cycles the group) |
| Mouse wheel over a group | Cycles windows in the group |
| Click the clock capsule | Cycles presets LiquidGlass → CalmGlass → Blood |
| Mouse wheel over the clock | Toggles 12h / 24h |
| Right-click the clock capsule | Quits Tidebar cleanly (exit code 0) |
| Left-drag an app icon | Reorders slots across groups with live spring reflow; drop commits `order` to settings |
| Right-click an app icon | Native menu: Activate / New instance / Close window / Pin–Unpin (checked) / Open file location |
| Click the Show desktop button (right end of the bar) | Minimizes every open app window; click again to restore only the windows this button minimized |
| Left-drag the bar background (not a slot) | Moves the bar horizontally; offset persisted as `xoff` |
| Right-click any island background or the gap | Dock menu: preset, material, appearance, auto-hide, size, position, show clock, 24-hour clock, show apps island, open settings folder, quit |
| Capsule gap / outer margins | Click-through: `WindowFromPoint` returns what is underneath |

### Flags

| Flag | Effect |
| --- | --- |
| *(none)* | LiquidGlass dark |
| `--light` | LiquidGlass light |
| `--preset=0..2` | 0 LiquidGlass, 1 CalmGlass, 2 Blood |
| `--material=live\|wallpaper\|solid` (or `0..2`) | Overview material |
| `--size=0..3` | Size tier 1..4 (default 2) |
| `--top` / `--bottom` | Dock at screen top / bottom |
| `--autohide=never\|smart\|always` (legacy `on`/`off` still accepted) | Auto-hide: never / only under maximized windows / always |
| `--strength=low\|mid\|high` | Surface opacity 0.42 / 0.64 / 0.84 |
| `--light` / `--dark` | Force light / dark appearance (default follows system) |
| `--clock` / `--no-clock`, `--24h` / `--12h` | Clock capsule visibility and format |
| `--apps` / `--no-apps` | Show / hide the app capsule (clock and Show desktop stay) |
| `--accent=auto\|indigo` | Accent source (Windows accent or Indigo) |
| `--middle=new\|close\|cycle` | Middle-click action |
| `--reset` | Ignore saved `settings.json` for this launch (CLI flags still apply) |

## Verified checks (Windows 11, 2560×1600 @ 150% DPI)

| Check | Command | Result |
| --- | --- | --- |
| Blood tests / check / lint | `blood check` / `blood test` | check ok; `blood test` 27 / 27 passed (the earlier preview-grid clamp failure was a stale anchor in the test after X-02 widened the bar; test anchored at the edge again) |
| M1 S2 live functional suite | `python E:/tmp/tbcap/s2func.py` (stripes + dummy windows) | 27 / 27 PASS — menus, persistence, size, position, auto-hide, pin, drag reorder, `--reset` |
| M1 S2 hover preview suite | `python E:/tmp/tbcap/prev.py <open\|hover\|click\|close\|leave>` + `python E:/tmp/tbcap/prev_multi.py` | PASS — dwell opens preview (174→489px), card hover/close-hover states, card click activates window and closes preview, × closes dummy window (process exits), pointer leave collapses, 2-window group grid 804×422px |
| M1 S2 full app menu suite | `python E:/tmp/tbcap/menu12.py` | 18 / 18 PASS — 10 top-level items + 所有窗口 submenu, minimize all, per-window activate, close all, end-task confirm terminating the process |
| M1 X-02 islands suite | `python E:/tmp/tbcap/x02.py` | 29 / 29 PASS — three-island bar 503.3 DIP, Show desktop minimizes/restores the dummy windows without touching the preset, apps-island toggle via dock menu (503 → 284 DIP clock+desk, clock off auto-re-enables apps 355 DIP), right-click menu on desk button, drag bar +120 DIP → `xoff` 119 persisted and restored on relaunch, drag back, `--no-apps`, ESC closes menu |
| M1 F-05 settings suite | `python E:/tmp/tbcap/f05.py` | 24 / 24 PASS — dock menu toggles show-desktop button (503 → 431 DIP), radius 14 and gap 8 submenus persist (bar 519 DIP), hot reload applies file edits live, corrupt `settings.json` quarantined to `.corrupt` with defaults restored (503 DIP), legacy v1 file migrates without quarantine, save writes v2 fields atomically with no `.tmp` left, drag offset persisted and restored on relaunch |
| M1 F-05 captures | `docs/verify/m1/f05-*.png` | 2 live captures: dock menu with the new entries, radius-14 bar |
| M1 A-09 auto-hide suite | `python E:/tmp/tbcap/a09.py` | 20 / 20 PASS — always mode tucks to a 3 DIP peek at the bottom edge (window stays visible, top = work bottom − 3 DIP), edge hover springs it back to the original rect, leaving tucks again; dock menu 自动隐藏 is a 3-row submenu persisting 2/1/0; smart mode stays shown normally, hides only while a maximized probe window is up, pops on edge hover, returns when that window closes; legacy `autohide:true` boots in always mode; top dock tucks to the top edge and returns |
| M1 A-09 captures | `docs/verify/m1/a09-*.png` | 6 live captures: shown bar, bottom peek strip, top peek strip, top shown, auto-hide submenu, smart over a maximized window |
| M1 A-05/X-01 pinned apps suite | `python E:/tmp/tbcap/pins.py` | 23 / 23 PASS — 固定到 Bar 写入 `settings.json` pins 与 `pins.txt`（key + exe 两列）；关闭被固定应用后幽灵槽保留、右键菜单出现「取消固定」、点击幽灵槽重新启动 exe；取消固定清空 pins 并移除槽位（宽度 503 → 451 DIP）；`--reset --import-pins-dir <dir>` 导入 2 个 .lnk（跳过非 exe、`imported:true`、pins.txt 两行）、关闭应用后导入幽灵槽保留并可点击启动；重启保留导入固定项；`imported:true` 且 pins.txt 删除时不重导；无 `TIDEBAR_NO_IMPORT` 首启自动导入真实任务栏固定项（本机 17 个 .lnk） |
| M1 A-05/X-01 captures | `docs/verify/m1/x01-*.png` | 3 live captures: 幽灵固定槽、应用菜单「取消固定」项、任务栏导入固定项 |
| M1 X-01 hide + custom icon suite | `python E:/tmp/tbcap/x01b.py` | 22 / 22 PASS — 应用菜单含「更改图标… / 重置图标（无自定义时置灰）/ 在 Bar 上隐藏此应用」；隐藏后 bar 收窄一槽（503 → 451 DIP）、`hidden.txt` 记入 key 哈希、应用进程仍存活，重启后保持隐藏，Dock 菜单「恢复隐藏的应用 (1)」点击后恢复两槽并清空 hidden.txt；「更改图标…」弹出系统文件对话框写入 `icons/<hash>.src`（内容为所选路径）且「重置图标」变为可用，重启后自定义图标保留，重置后 `.src` 删除且该项重新置灰 |
| M1 X-01 hide + custom icon capture | `docs/verify/m1/x01-custom-icon.png` | 1 live capture: 应用槽位使用自定义图标 |
| M1 X-01 FLASH / bounce / PNG icon suite | `python E:/tmp/tbcap/x01c.py` | 21 / 21 PASS — PNG 图标经系统对话框写入 icons/<hash>.src 并解码渲染（洋红像素 1137）；点击幽灵槽启动应用弹跳抬升 8 px 后回落；`FlashWindowEx` 触发 HSHELL_FLASH 在槽位绘制 432 像素琥珀高亮，窗口获得焦点后 0 残留，再次闪烁后 WM_CLOSE 销毁窗口高亮清零且栏宽不变（755 px） |
| M1 X-01 FLASH / bounce captures | `docs/verify/m1/x01-bounce.png` `docs/verify/m1/x01-flash.png` `docs/verify/m1/x01-png-icon.png` | 3 live captures: 弹跳最高帧、琥珀高亮、PNG 自定义图标 |
| M1 X-01 end-task confirm + properties suite | `python E:/tmp/tbcap/x01d.py` | 18 / 18 PASS — 「结束任务…」弹 Tidebar 确认框（含目标 exe 名与未保存数据警告）；选「否」两应用存活、栏宽 503 px 不变；选「是」终止 beta.exe、槽位消失（503 → 451 px）、alpha 不受影响；「属性」打开 Shell 属性页「alpha 属性」，取消可关闭 |
| M1 X-01 end-task + properties captures | `docs/verify/m1/x01-endtask-confirm.png` `docs/verify/m1/x01-properties.png` | 2 live captures: 结束任务确认框、exe 属性页 |
| X-01 black-box suite (repo) | `python tools/verify-x01.py` | 52 / 52 PASS — real `dist/tidebar.exe` against two dummy apps: menu items, properties sheet, end-task confirm/yes/no, `.png` custom icon via system dialog + sidecar, reset icon, click bounce (lift 9 px), `FlashWindowEx` amber highlight + focus clear, hide app (`hidden.txt` lowercased key hash, persists restart, restore via dock menu), restart persistence, kill target. Log: `docs/verify/m0/verify-x01.log` |
| A-06 quick-arrange + drag-out suite (repo) | `python tools/verify-a06.py` | 22 / 22 PASS — real `dist/tidebar.exe` against five 5-window dummies: preview frame 536×442 DIP, card toolbar buttons lay the five windows out as cascade / side-by-side / 3×2 grid / 2×3 quadrants on the work area (all rect-checked, preview stays open, windows survive), small jitter ignored, drag-out past 8 DIP moves exactly that window with the pointer and drops in place with no accidental activation, Esc mid-drag restores the pre-drag rect. Log: `docs/verify/m0/verify-a06.log`, captures `docs/verify/m1/a06-*.png` |
| A-05 overflow island suite (repo) | `python tools/verify-a05-overflow.py` | 26 / 26 PASS — real `dist/tidebar.exe` against sixteen dummies: bar widens to 1199×116 DIP with 14 visible slots plus the `»` island (count badge), clicking the island opens the 1199×188 DIP popup over the live backdrop, popup cells activate both folded windows and close, a folded cell's context menu carries the full app menu (`在 Bar 上隐藏此应用` / `属性` / `结束任务…`), hiding one folded app collapses the popup while width stays 1199 DIP and `hidden.txt` records the hidden key, and the remaining single-cell popup activates the last folded window. Log: `docs/verify/m0/verify-a05-overflow.log`, captures `docs/verify/m1/a05-overflow-*.png` |
| X-02 bar-content submenu suite (repo) | `python tools/verify-x02.py` | 36 / 36 PASS — real `dist/tidebar.exe` against two dummy apps: dock menu carries one `Bar 上显示的内容` submenu holding 显示时钟 / 24 小时制 / 显示应用岛 / 显示桌面按钮 (all checked initially, none left at top level); each toggle persists to `settings.json` and resizes the bar (503.3 → 355.3 → 284.0 → 212.0 DIP), survives restart, restores 431.3 / 503.3 DIP, and the desktop button minimizes and restores both dummy windows. Log: `docs/verify/m0/verify-x02.log` |
| A-04 multi-window badge suite (repo) | `python tools/verify-a04-badge.py` | 9 / 9 PASS — real `dist/tidebar.exe --accent=indigo` against three dummies (two windows of one exe + one solo exe): bar 503.3×116 DIP, the two-window slot's icon corner shows 414 indigo badge pixels while the single-window slot shows 0; closing one of the pair clears the badge with width unchanged, and launching a second instance again restores it on exactly one slot. Log: `docs/verify/m0/verify-a04-badge.log`, captures `docs/verify/m1/a04-badge-*.png` |
| F-04 motion feel suite (repo) | `python tools/verify-motion.py` | 31 / 31 PASS — real `dist/tidebar.exe` against two dummies: dock menu carries `动效手感` (弹跳 Springy / 平静 Calm) and `速度` (快 / 标准 / 慢) submenus, defaults are Springy + 标准; picking Calm and 慢 persists `motion=1` / `speed=2` in `settings.json`, moves the radio checks, and leaves the 503 DIP bar width unchanged; both survive a restart without `--reset`; hand-editing the file to `motion=0 speed=0` hot-reloads to Springy + 快; `--motion=calm --speed=slow` overrides the file without rewriting it; `--no-anim` still starts, activates slots on click, and leaves persisted settings untouched. Log: `docs/verify/m0/verify-motion.log` |
| F-04 accent sources suite (repo) | `python tools/verify-accent.py` | 59 / 59 PASS — real `dist/tidebar.exe` against a two-window dummy group whose slot badge is sampled for hue: dock 强调色 submenu carries 壁纸取色（自动）/ 跟随 Windows / 从屏幕取色… / 自定义色值…（#RRGGBB）and six presets with radio checks; 琥珀 / 玫红 / 跟随 Windows (DWM) / 壁纸取色 / 取色吸管（全屏浮层点击已知色块，accent_hex 与屏幕像素一致）/ 自定义 #FF00AA（非法输入弹提示框不关框，取消不改）/ 热重载 teal 均驱动徽标色相跟随并持久化；重启不回退，`--accent=indigo` 与 `--accent-color #FF00AA` 覆盖显示且不改写 settings.json。Log: `docs/verify/m0/verify-accent.log`, captures `docs/verify/m1/accent-*.png` |
| F-04 wallpaper palette suite (repo) | `python tools/verify-palette.py` | 30 / 30 PASS — real `dist/tidebar.exe` with a clean config against a two-window dummy group whose slot badge is sampled for hue: dock 强调色 submenu lists five `壁纸主色 1..5（#RRGGBB）` swatches enabled and ordered by population, matching an independent Python port of `palette.blood`'s greedy-seed + 2×Lloyd clustering within ≤2 per channel; clicking swatch 1/3 persists `accent=5` + the raw sampled hex, checks that item, unchecks 壁纸取色（自动）, and paints the badge in `vivid(swatch)`; the choice survives a restart, switches cleanly to 青绿 Teal (accent=4, 0x14B8A6) and hot-reloads back to swatch 2 from `settings.json`. Log: `docs/verify/m0/verify-palette.log` |
| M1 S2 captures | `docs/verify/m1/s2-*.png` | 15 live captures: blood/light, size3, top, 3 menus, drag-mid, pinned, relaunch, auto-hide, 4 hover-preview |
| Black-box taskbar suite | `python tools/verify-taskbar.py` | 14 / 14 PASS |
| A-01 glass strength suite (repo) | `python tools/verify-strength.py` | 26 / 26 PASS — real `dist/tidebar.exe` over a striped backdrop: dock 玻璃强度 submenu lists 轻薄 35% / 清透 48% / 标准 64% / 醇厚 80% / 浓墨 92% with 标准 checked on a clean start; picking 浓墨/轻薄 persists `strength=92/35`, moves the radio check, and visibly changes the sampled island glass colour (mean RGB shift ≥ 1.5); strength=35 survives a restart with the light glass re-rendered; hot-reloading `strength=80` checks 醇厚 80% and deepens the glass; `--strength=mid` checks 标准 64% while the saved file stays at 80. Log: `docs/verify/m0/verify-strength.log` |
| M0 gate | `python tools/tests/m0_gate.py` | 18 / 18 PASS — verify-taskbar, verify-x01, verify-a06, verify-a05-overflow, verify-x02, verify-a04-badge, verify-motion, verify-accent, verify-palette, verify-strength, license, PE imports, single instance, 200-cycle leak, clock cycling, 3 preset rest+hover pixel checks |
| License check | `python tools/check-license.py` | PASS |
| PRD coverage | `python tools/check-prd-coverage.py` | PASS (50 IDs 1:1) |

Highlights: live blur shift over red/blue sibling windows `R-B = 63.4` (red band +2.2 vs blue band −61.2 through the default Acrylic material, gate > 40); idle CPU `< 0.05 s` over 3.0 s wall; 200 island open/close cycles leak `GDI 0 / USER 0`; PE imports contain no `VCRUNTIME140`/`MSVCP140`; single-instance mutex; 3-preset rest+hover screenshots with non-empty clock text pixels.

## Docs

- [`docs/PRD.md`](docs/PRD.md) — product requirements, 50 feature IDs, milestones M0–M8
- [`docs/PRD-STATUS.md`](docs/PRD-STATUS.md) — per-ID status registry
- [`docs/ENGINEERING-NOTES.md`](docs/ENGINEERING-NOTES.md) — Blood FFI, compositor/D2D pitfalls
- [`docs/verify/decisions.md`](docs/verify/decisions.md) — recorded decisions & deviations
- [`THIRD-PARTY-NOTICES.md`](THIRD-PARTY-NOTICES.md) — attribution & license notes

## Roadmap

- **M0 (done)** — glass skeleton, FFI contract, license gates.
- **M1** — core dock & appearance engine: multi-island layout, opacity/radius controls, three materials (Live / Wallpaper / Solid), accent and wallpaper palette, full spring wiring, drag reordering, pins, overflow, 4 size tiers, custom icons, DWM live thumbnails, context menus, auto-hide, multi-monitor, settings storage, blood-bar inherited items.
- **M2–M8** — survival modes & guard, high-risk spikes (tray, media keys, audio, notifications), start / search / Alt-Tab, central pill / media / home / clipboard / screenshot, quick settings / tray, AI usage / agents / online opt-ins, accessibility / i18n / updater, polish & release. See PRD §6.

## License

MIT — see [LICENSE](LICENSE). Independent clean-room implementation; behavior-level comparison with Smooth and blood-bar only (see THIRD-PARTY-NOTICES.md).
