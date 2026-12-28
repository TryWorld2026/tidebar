# D-03 Spike — Native system-tray icon hosting feasibility

- **Date**: 2026-12-28
- **Machine**: Windows 11 (build 26300), single 2560×1600 display @150% scaling, zh-CN UI, ordinary non-elevated user session.
- **Fixture**: `tools/tray_fixture.cpp` (new; console/GUI-less Win32 program, original code, MIT).
- **Build (verified)**:
  ```
  clang++ -std=c++20 -O2 -mwindows tools/tray_fixture.cpp -lshell32 -luser32 -lole32 -loleaut32 -luuid -o %TEMP%/tray_fixture.exe
  ```
  No `native.h`, no Blood code: this spike produces no `tb_*` symbols yet (wiring sketch in §5).

## 1. What the fixture does

- Creates a hidden window `TidebarTrayFixtureWnd`, calls `Shell_NotifyIconW(NIM_ADD)` then
  `NIM_SETVERSION(NOTIFYICON_VERSION_4)`; logs every callback message (event name/code, icon id,
  screen x/y, cursor, modifier keys, timestamp) to stdout and `--log PATH`.
- Handles `TaskbarCreated` (re-adds the icon), `WM_CLOSE`/`WM_DESTROY`, `NIM_DELETE` on exit.
- `--click [delay_ms] [--right] [--double]` posts synthetic v4 callback messages to its own
  `uCallbackMessage` (`WM_APP+1`) so the handler/protocol can be tested without a human click.
- `--probe`: `Shell_NotifyIconGetRect` on its own icon + tray window class lookup.
- `--probe-uia`: read-only UI Automation dump of `Shell_TrayWnd` / overflow windows.
- `--probe-overflow`: toggles the overflow chevron through UIA, dumps the overflow UIA tree,
  checks whether the fixture's own icon is listed by tooltip name, probes its UIA patterns,
  invokes its own icon via UIA, then closes the flyout again.

## 2. Verified findings (all from the fixture runs below)

### 2.1 `Shell_NotifyIcon` from a non-Explorer process — works, shell owns the icon

- `NIM_ADD ok=1`, `NIM_SETVERSION version=4 ok=1`, `NIM_DELETE ok=1`, no elevation.
- The icon lands in Explorer's notification area; on Win11 a new icon defaults to the **overflow**
  flyout. It appeared there with our tooltip text: `Button name="Tidebar tray fixture"
  autoid="NotifyItemIcon" class="SystemTray.NormalButton" rect=(2131,73)-(2191,133)` (60×60 hit
  target, 24×24 icon image inside).
- Real callbacks from Explorer arrive at the owning window in the documented v4 layout (proven by
  UIA-invoking our own icon, 2.3):
  - `wParam` = packed **screen** x,y (`GET_X_LPARAM`/`GET_Y_LPARAM` / `LOWORD`/`HIWORD`).
  - `LOWORD(lParam)` = event (`NIN_SELECT`, `WM_CONTEXTMENU`, `WM_LBUTTONDOWN/UP`, …),
    `HIWORD(lParam)` = icon id (`uID`).
  - A left activation delivered `WM_LBUTTONDOWN` → `WM_LBUTTONUP` → `NIN_SELECT`, all with
    `id=1` and coords `x=2162 y=104` (center of the icon button), ~600 ms after `Invoke()`.

### 2.2 `Shell_NotifyIconGetRect`

- Own icon (in overflow): `hr=S_OK`, rect `(2262,0)-(2298,48)` (physical px).
- That rect is **not the icon** — it equals the taskbar's overflow chevron button
  (UIA chevron rect `(2263,0)-(2299,48)`). So for an icon sitting in overflow, `GetRect` returns
  the chevron rect (expected/known shell behavior), usable as "anchor at the tray" only.
- The API requires a `NOTIFYICONIDENTIFIER` (hWnd+uID or GUID). There is **no API to enumerate
  other processes' `NOTIFYICONDATA` registrations**, so `GetRect` can never be used to locate
  third-party icons.

### 2.3 UI Automation (unprivileged, read + activate) — the workable path

Windows on this build:

| Class | Found | Notes |
|---|---|---|
| `Shell_TrayWnd` | 1, visible, `(0,0)-(2560,48)` | main taskbar |
| `Shell_SecondaryTrayWnd` | 0 | single monitor |
| `NotifyIconOverflowWindow` | 0 | legacy class **not present** on Win11 26300 |
| `TopLevelWindowForOverflowXamlIsland` | 1, hidden, title `系统托盘溢出窗口。` | Win11 XAML overflow flyout |

`Shell_TrayWnd` UIA tree (excerpt, physical px):

```
Pane name="任务栏" class="Shell_TrayWnd" rect=(0,0)-(2560,48)
  Pane class="Windows.UI.Input.InputSite.WindowClass"
    Pane autoid="TaskbarFrame" class="Taskbar.TaskbarFrameAutomationPeer"
      Button name="开始" autoid="StartButton" ...
      Button name="显示隐藏的图标" autoid="SystemTrayIcon" class="SystemTray.AccentButton" rect=(2263,0)-(2299,48)
      Button name="任务栏输入指示 中文模式..." autoid="SystemTrayIcon" class="SystemTray.AccentButton" rect=(2299,0)-(2335,48)
      Button name="网络 ..." autoid="SystemTrayIcon" class="SystemTray.AccentButton" rect=(2335,0)-(2371,48)
      Button name="音量 扬声器 (Realtek(R) Audio): 20%" autoid="SystemTrayIcon" class="SystemTray.AccentButton" rect=(2371,0)-(2407,48)
      Button name="电源 电池状态: 98% 剩余" autoid="SystemTrayIcon" class="SystemTray.AccentButton" rect=(2407,0)-(2488,48)
      Button name="时钟 20:38 2026/12/28" autoid="SystemTrayIcon" class="SystemTray.AccentButton" rect=(2488,0)-(2542,48)
      Button name="显示桌面" autoid="SystemTrayIcon" class="SystemTray.ShowDesktopButton" rect=(2542,0)-(2560,48)
  Pane class="TrayNotifyWnd" rect=(2263,0)-(2560,48)
```

- Names of system buttons are **localized** (`显示隐藏的图标`, `网络`, `音量`, `电源`, `时钟`).
  Identify structurally instead: `ClassName`/`AutomationId` + position — the overflow chevron is
  the **leftmost** `Button` with `AutomationId="SystemTrayIcon"` and
  `ClassName="SystemTray.AccentButton"` (first child of `TrayNotifyWnd`).
- Chevron reacts to `IUIAutomationInvokePattern::Invoke()` (no `TogglePattern`).
  → overflow window becomes `visible=1`; a second `Invoke()` closes it (`visible=0`). Verified.
- While hidden, `TopLevelWindowForOverflowXamlIsland`'s UIA tree contains only its root pane.
  When open, its children are all third-party/system overflow icons:

```
Pane name="系统托盘溢出窗口。" class="TopLevelWindowForOverflowXamlIsland" rect=(2106,48)-(2457,219)
  Pane class="Windows.UI.Input.InputSite.WindowClass" rect=(2106,48)-(2340,162)
    Button name="Tidebar tray fixture"      autoid="NotifyItemIcon" class="SystemTray.NormalButton" rect=(2131,73)-(2191,133)
      Image rect=(2150,92)-(2174,116)
    Button name=" Orca"                     autoid="NotifyItemIcon" class="SystemTray.NormalButton" rect=(2192,73)-(2252,133)
    Button name=" OpenCode Go ..."          autoid="NotifyItemIcon" class="SystemTray.NormalButton" rect=(2252,73)-(2312,133)
    Button name="联想电脑管家"              autoid="NotifyItemIcon" class="SystemTray.NormalButton" rect=(2312,73)-(2372,133)
    Button name=" Clash Verge 2.6.0 ..."    autoid="NotifyItemIcon" class="SystemTray.NormalButton" rect=(2372,73)-(2432,133)
    Button name="Windows 安全中心 - ..."    autoid="NotifyItemIcon" class="SystemTray.NormalButton" rect=(2131,134)-(2191,194)
    ...
```

- `Name` = the icon's tooltip text (`szTip`, which apps update dynamically — e.g. Clash Verge's
  tooltip carries proxy/TUN status). List order = visual order in the flyout grid; 60×60 cells.
- Third-party overflow icon button patterns (verified): `Invoke` available, `LegacyIAccessible`
  available; `Toggle` / `ExpandCollapse` / `SelectionItem` absent.
- **`Invoke()` on a third-party icon sends real input to its owner**: Explorer delivered
  `WM_LBUTTONDOWN`, `WM_LBUTTONUP`, `NIN_SELECT` to our window with the icon's real center
  coordinates. This works from an unprivileged process, without cursor movement or injection.
- Practical consequence: with the flyout open you can enumerate **all** third-party icons in
  overflow (name + rect) and left-activate any of them. Opening the flyout is itself UIA-only.
  The visible (non-overflow) tray buttons in `Shell_TrayWnd` are exposed the same way
  (`SystemTray.AccentButton` for system items; pinned third-party items were not present on this
  machine to test — see §3).

### 2.4 What is NOT reachable / unverified

| Item | Status |
|---|---|
| Enumerating other processes' `Shell_NotifyIcon` registrations / intercepting their callback messages without injecting explorer | **Not possible** via any documented API. No global message; callbacks are posted to each owner's own `hwnd`. In-process hooking of explorer is out of scope (requires code injection into a protected process; not attempted, not recommended). |
| WinRT tray-icon enumeration API | **None documented / none found** in the Windows SDK surface; WinRT has no notification-area API. All working data came from Win32 `Shell_NotifyIcon` + `IUIAutomation`. (Stated from API surface knowledge; no WinRT probe was written.) |
| Real foreign icon `HICON` / pixel image | Not available via UIA. Only `Name` + rect + tooltip; icon pixels would need screen capture of the rect or a name→app heuristic. |
| Right-click / context menu (`WM_CONTEXTMENU`) / hover popup (`NIN_POPUPOPEN`) on a **foreign** icon via UIA | **Unverified / not exposed**. Overflow buttons expose only `Invoke` (left activation). Sending right-click would need `SendInput` cursor movement (hijacks the user's pointer) — not tested. |
| Live shell `WM_CONTEXTMENU` callback format | The `--right` run below is the fixture's synthetic message matching the documented v4 layout; a real right-click on the tray was not performed (requires GUI interaction). Documented layout matches the live `NIN_SELECT` observations. |
| Double-click detection through v4 | Real shell behavior not observed; the fixture's `--double` sequence (`NIN_SELECT`, down/up, `WM_LBUTTONDBLCLK`, up) is synthetic. Treat double-click as app-side timing of two `NIN_SELECT`s unless verified. |
| Icon pinned to the taskbar (non-overflow): `GetRect` value and `Shell_TrayWnd` UIA properties | **Unverified** (requires the user to drag our test icon to the taskbar; not done). |
| Taskbar hidden / Explorer restart (`TaskbarCreated`) | Handler implemented and logged, but not exercised live (did not kill explorer.exe). |
| Explorer not running at all (Tidebar as true alternative shell) | Not tested. `Shell_NotifyIcon` is served by Explorer; a third-party shell cannot register as the `Shell_NotifyIcon` server through any supported API, so other apps' icons would be unroutable. |

### 2.5 PRD D-03 sub-questions

- **Can we "redirect/hook" `Shell_NotifyIcon` messages to capture third-party icons?** No. The
  callback is per-registration; there is no shared queue. What *is* possible is the UIA path in
  2.3 (enumerate + left-activate real icons of Explorer's tray/overflow).
- **Pin-icons grouping & overflow count:** feasible via UIA. Overflow items = buttons with
  `AutomationId="NotifyItemIcon"` under the overflow window (8 items on this machine when open);
  visible system/tray items = `SystemTray.AccentButton` under `TrayNotifyWnd`. Grouping is
  "visible in tray" vs "in overflow"; there is no API to move an icon between them (user setting).
- **Our own icon in the tray:** `NIM_ADD` from Tidebar's process puts Tidebar's own icon in
  Explorer's tray (owned by shell) — proven. That is unrelated to drawing icons inside Tidebar's
  own island UI; for Tidebar's own items the island can just draw its own entries, no `NIM_ADD`
  needed unless we also want a real tray presence.

## 3. Actual `--click` run log (verbatim)

Command: `tray_fixture.exe --seconds 3 --click 300 --probe --log <temp>\final_click.log`
(stdout and log file identical; exit code 0).

```
[20:39:17.366] +0.000s tray_fixture start pid=25504 seconds=3 click=1 delay=300 right=0 double=0 probe=1 probe_uia=0
[20:39:17.413] +0.047s NIM_ADD ok=1 lastError=0 hwnd=00000000009D0A6A uID=1 callback=0x8001(WM_APP+1) name="Tidebar tray fixture"
[20:39:17.415] +0.047s NIM_SETVERSION version=4 ok=1 lastError=0
[20:39:17.419] +0.047s Shell_NotifyIconGetRect(own icon) hr=0x00000000 rect=(2262,0)-(2298,48) size=36x48
[20:39:17.422] +0.047s   monitor=(0,0)-(2560,1600) primary=1
[20:39:17.422] +0.047s window class=Shell_TrayWnd hwnd=0000000000010160 visible=1 rect=(0,0)-(2560,48) title=""
[20:39:17.422] +0.047s window class=Shell_TrayWnd count=1
[20:39:17.422] +0.047s window class=Shell_SecondaryTrayWnd count=0
[20:39:17.422] +0.047s window class=NotifyIconOverflowWindow count=0
[20:39:17.422] +0.047s window class=TopLevelWindowForOverflowXamlIsland hwnd=0000000000030462 visible=0 rect=(2106,48)-(2457,219) title="系统托盘溢出窗口。"
[20:39:17.422] +0.047s window class=TopLevelWindowForOverflowXamlIsland count=1
[20:39:17.422] +0.047s window class=Windows.UI.Core.CoreWindow count=15
[20:39:17.728] +0.359s simulate click kind=left anchor=(2280,24) messages=4 (PostMessage to callback 0x8001)
[20:39:17.743] +0.375s callback event=WM_LBUTTONDOWN(0x0201) id=1 raw.wParam=0x001808E8 raw.lParam=0x00010201
[20:39:17.743] +0.375s   coords x=2280 y=24 cursor=(129,191) mods=none
[20:39:17.796] +0.422s callback event=WM_LBUTTONUP(0x0202) id=1 raw.wParam=0x001808E8 raw.lParam=0x00010202
[20:39:17.796] +0.422s   coords x=2280 y=24 cursor=(128,191) mods=none
[20:39:17.860] +0.484s callback event=NIN_SELECT(0x0400) id=1 raw.wParam=0x001808E8 raw.lParam=0x00010400
[20:39:17.861] +0.484s   coords x=2280 y=24 cursor=(128,191) mods=none
[20:39:17.893] +0.531s simulate sequence posted
[20:39:17.893] +0.531s callback event=WM_LBUTTONUP(0x0202) id=1 raw.wParam=0x001808E8 raw.lParam=0x00010202
[20:39:17.893] +0.531s   coords x=2280 y=24 cursor=(128,191) mods=none
[20:39:20.423] +3.047s timer seconds=3 elapsed - closing
[20:39:20.423] +3.047s msg WM_CLOSE
[20:39:20.424] +3.063s msg WM_DESTROY
[20:39:20.427] +3.063s NIM_DELETE ok=1 lastError=0
[20:39:20.427] +3.063s tray_fixture exit
```

(`mods=none` because no modifier keys were held; the fixture logs Shift/Ctrl/Alt/Win/mouse buttons
from `GetKeyState`. `--right` logged `callback event=WM_CONTEXTMENU(0x007B) id=1 raw.wParam=0x001808E8 raw.lParam=0x0001007B`
with `coords x=2280 y=24`; `--double` logged the 5-message sequence in order. Those are synthetic.)

### Real shell delivery (from `--probe-overflow` + UIA Invoke of our own icon), verbatim excerpt

```
[20:38:59.228] +1.125s uia     Button(50000) name="Tidebar tray fixture" autoid="NotifyItemIcon" class="SystemTray.NormalButton" lct="按钮" rect=(2131,73)-(2191,133)
[20:38:59.293] +1.188s overflow: pattern Invoke hr=0x00000000 available
[20:38:59.293] +1.188s overflow: pattern LegacyIAccessible hr=0x00000000 available
[20:38:59.295] +1.188s overflow: invoking fixture icon via UIA InvokePattern...
[20:38:59.300] +1.204s overflow: Invoke returned hr=0x00000000
[20:38:59.915] +1.813s callback event=WM_LBUTTONDOWN(0x0201) id=1 raw.wParam=0x00680872 raw.lParam=0x00010201
[20:38:59.916] +1.813s   coords x=2162 y=104 cursor=(1239,921) mods=none
[20:38:59.916] +1.813s callback event=WM_LBUTTONUP(0x0202) id=1 raw.wParam=0x00680872 raw.lParam=0x00010202
[20:38:59.916] +1.813s   coords x=2162 y=104 cursor=(1239,921) mods=none
[20:38:59.916] +1.813s callback event=NIN_SELECT(0x0400) id=1 raw.wParam=0x00680872 raw.lParam=0x00010400
[20:38:59.916] +1.813s   coords x=2162 y=104 cursor=(1239,921) mods=none
[20:38:59.986] +1.875s overflow: chevron candidate name="显示隐藏的图标" left=2263
[20:38:59.987] +1.891s overflow: using InvokePattern
[20:39:00.008] +1.907s overflow: toggle close ok=1
[20:39:00.411] +2.313s overflow: after toggle visible=0
```

## 4. Options for Tidebar — recommendation table

| Option | What it actually gives | Verified | Limits | Verdict |
|---|---|---|---|---|
| **(a) Own tray-host window owning `NIM_ADD` for our items** | Tidebar can publish its own icons into Explorer's tray (or hold its own item list in its island) and receive v4 callbacks (`NIN_SELECT`, `WM_CONTEXTMENU`, coords, modifiers). | Yes (`NIM_ADD`/`NIM_SETVERSION`/`NIM_DELETE`/own callbacks). | Only Tidebar's own icons; cannot host or receive callbacks for third-party apps. In "taskbar hidden" mode, Explorer's tray is invisible, so NIM_ADD icons wouldn't be seen by the user. | **Use for Tidebar's own status/icons and as the callback plumbing for anything Tidebar registers.** |
| **(b) UIA mirror + activate of Explorer's tray/overflow** | Enumerate visible tray buttons (`TrayNotifyWnd` → `SystemTray.AccentButton`) and overflow icons (`NotifyItemIcon` buttons with tooltip `Name` + 60×60 rects) by toggling the overflow chevron via `InvokePattern`; left-activate any item via `InvokePattern` (real `NIN_SELECT` reaches the app, verified). Opens/closes overflow fully programmatically. | Yes (enumeration + open/close + left activation). | No `HICON` pixels via UIA (needs screen capture or name→app mapping); right-click / hover popups not available through UIA; localized names; toggling the flyout is a visible UI action (must be brief and user-initiated on hover/click); if taskbar is hidden/explorer gone, unverified/unavailable; cross-process UIA can be slow (~0.3–1 s for the flyout). | **Primary path for the "system tray island" — read-only mirror with left-click forwarding.** |
| **(c) Mirror-only / own-items fallback** | Tidebar's tray island shows only Tidebar's own items (or a static hint) when Explorer's tray is unreachable or when the taskbar is replaced. | Trivially safe. | No third-party icons. | **Fallback when UIA probe fails or taskbar is hidden/unavailable — label it honestly in UI.** |
| (d) Message hook / redirect `Shell_NotifyIcon` callbacks from Explorer | Would capture third-party icons directly. | **Not possible** without injecting explorer.exe. | Protected process, unsupported, violates "no injection". | **Reject.** |

**Recommended architecture**: (a) for Tidebar-owned icons + (b) UIA mirror for third-party icons
with left-click forwarding, and (c) as an automatic fallback. Expose capability level in state so
the UI never pretends to have third-party capture when UIA fails. For the island visuals, icons
can be rendered from a capturable 24×24 crop of the button's `Image` rect via screen capture of the
taskbar/overflow (only when visible) or replaced with name-initial badges for overflow-only items
on hover/expand; do not claim native icon fidelity without that capture.

## 5. Integration sketch (to wire later; no files created by this spike)

Proposed new files later: `win/tray_host.cpp` (C++ exports) + `src/tray_bridge.blood`
(`namespace tidebar.bridge_tray`, `extern service Native { ... }`). All strings UTF-8
read `(const uint8_t* data, size_t len)` / write `(uint8_t* out, size_t cap)` returning int32
bytes written or -1; no C++ types across the ABI. Link libs: `shell32 user32 ole32 oleaut32 uuid`.

### 5.1 Own icons / callback queue (option a)

```cpp
// Call once on the UI thread, after CoInitializeEx(COINIT_APARTMENTTHREADED).
// Creates the module's hidden message window (class TidebarTrayHost) and hooks TaskbarCreated.
extern "C" __declspec(dllexport) int32_t tb_tray_init(intptr_t owner_hwnd_unused);
//   returns 0 ok, -1 fail (creates hidden window, registers TaskbarCreated, starts callback queue).

// Add/update/remove Tidebar's own tray icon (NIF_TIP|NIF_ICON|NIF_MESSAGE, NIM_SETVERSION 4).
extern "C" __declspec(dllexport) int32_t tb_tray_add(const uint8_t* tip, size_t len, int32_t icon_kind);
//   returns new icon id >= 1 (stock icon by icon_kind for now), -1 on failure/NIM_ADD false.
extern "C" __declspec(dllexport) int32_t tb_tray_update(int32_t id, const uint8_t* tip, size_t len);
//   NIM_MODIFY tooltip; returns 0/-1.
extern "C" __declspec(dllexport) int32_t tb_tray_remove(int32_t id); // NIM_DELETE; 0/-1.

// Poll one queued callback (v4 decoded). Returns 1 if an event was written, 0 if queue empty.
// out_event: 1=NIN_SELECT (left click), 2=WM_CONTEXTMENU (right click), 3=NIN_KEYSELECT,
//            4=WM_LBUTTONDBLCLK, 5=other mouse, 6=balloon/popup.
// out_id = icon id; out_x/out_y = packed screen coords from wParam.
extern "C" __declspec(dllexport) int32_t tb_tray_poll(int32_t* out_event, int32_t* out_id,
                                                       int32_t* out_x, int32_t* out_y);

// Anchor of one of our icons: out_xywh gets physical screen rect. 0 ok, -1 fail.
// Note: when the icon is in overflow, the shell returns the chevron rect, not the icon rect.
extern "C" __declspec(dllexport) int32_t tb_tray_own_rect(int32_t id, int32_t* out_xywh);
```

Callback queue semantics: hidden window's WNDPROC maps v4 layout
`event=LOWORD(lParam); id=HIWORD(lParam); x=LOWORD(wParam); y=HIWORD(wParam)` into a small
SPSC ring (e.g. 64 entries); `tb_tray_poll` drains it from Blood. Modifiers via
`GetKeyState(VK_SHIFT/CONTROL/MENU)` at callback time stored in a 5th `out_mods` field if
Shift/Ctrl right-click menus (X-09) need them. On `TaskbarCreated`, re-add all ids and emit a
`tray_reset` event so Blood re-registers.

### 5.2 UIA mirror of Explorer's tray (option b)

```cpp
// Enumerate tray + (if open) overflow icons. Writes UTF-8 JSON array to out:
// [{"name":"Clash Verge 2.6.0\n系统代理: on","zone":"overflow","x":2372,"y":73,"w":60,"h":60},
//  {"name":"网络 ...","zone":"tray","x":2335,"y":0,"w":36,"h":48}]
// returns bytes written, -1 on error, -2 if UIA unavailable.
extern "C" __declspec(dllexport) int32_t tb_tray_system_list(uint8_t* out, size_t cap);

// Show/hide the Win11 overflow flyout (UIA Invoke on the chevron). 0 ok, -1 fail.
// Must only run on the UI thread (COM STA).
extern "C" __declspec(dllexport) int32_t tb_tray_overflow_set(int32_t open);

// Left-activate a foreign tray/overflow icon by its UIA Name (or zone+index):
// opens overflow if needed, finds the button, calls InvokePattern.Invoke() (real NIN_SELECT).
// Returns 0 ok, -1 not found, -2 unavailable. Right-click (action=1) is NOT supported (returns -2).
extern "C" __declspec(dllexport) int32_t tb_tray_system_invoke(const uint8_t* name, size_t len,
                                                               int32_t zone); // 0=tray,1=overflow
```

Semantics/notes for the integrator:

- Run all UIA calls on the UI/STA thread with `CoInitializeEx(COINIT_APARTMENTTHREADED)`; reuse one
  `IUIAutomation` instance; UIA calls are cross-process and can take hundreds of ms — do the list
  refresh asynchronously (e.g. on hover) and cache the JSON; never call from a tight frame loop.
- Locate the chevron structurally: descendants of `Shell_TrayWnd` where
  `AutomationId=="SystemTrayIcon" && ClassName=="SystemTray.AccentButton"`, minimum `left`.
  Do not match localized names.
- Overflow window: try `TopLevelWindowForOverflowXamlIsland`, fall back to
  `NotifyIconOverflowWindow`; only enumerate when `IsWindowVisible`.
- The flyout auto-closes on focus loss; `tb_tray_overflow_set(1)` then `(0)` after capture/activate
  keeps it clean. Do not leave it open.
- Capability flag for Blood: `tb_tray_capabilities()` → bit0 own-icons (always after init),
  bit1 UIA mirror (probe once: `Shell_TrayWnd` UIA tree non-empty), bit2 overflow open (window
  exists). UI labels degrade: "真实系统托盘（左键可转发）" vs "仅显示 Tidebar 图标".
- For X-09 Shift/Ctrl right-click menus: our own icons get modifiers directly in callbacks;
  foreign icons only get left Invoke through UIA (right-click on foreign icons unsupported — be
  honest in acceptance).

## 6. Honest runtime coverage summary

- Verified at runtime: `NIM_ADD/SETVERSION/NIM_DELETE`, own-icon callback handler with synthetic
  v4 messages, `Shell_NotifyIconGetRect` (returns chevron rect when icon is in overflow), window
  class inventory, UIA read of `Shell_TrayWnd` tree, UIA `Invoke` on the overflow chevron (open and
  close), UIA read of overflow tree including our fixture's tooltip name, UIA `Invoke` on our own
  overflow icon producing real shell `WM_LBUTTONDOWN`/`WM_LBUTTONUP`/`NIN_SELECT` with real coords.
- Not verified at runtime: real human clicks/right-clicks/hover/double-click sequences on the real
  tray; pinned-to-taskbar icon UIA/GetRect behavior; Explorer restart/`TaskbarCreated`;
  `NotifyIconOverflowWindow` legacy class; right-click on foreign icons; hiding the taskbar /
  explorer-not-running; multi-monitor secondary taskbar; non-zh-CN locales; icon pixel capture.
- The fixture itself creates no visible windows; the only visible side effect during probing was
  the shell's own overflow flyout opening for ~1.5 s and closing again (verified `visible=0` after).
