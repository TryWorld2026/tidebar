# Tidebar

<p>
  <b>A liquid-glass dock for Windows 11, written in Blood</b><br/>
  Smooth-grade glass and interruptible springs, plus a real taskbar's window management.
</p>

<p>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-blue.svg"></a>
  <img alt="Platform" src="https://img.shields.io/badge/platform-Windows%2011-0078D6">
  <img alt="Language" src="https://img.shields.io/badge/core-Blood%200.0.25-8B5CF6">
  <img alt="Native" src="https://img.shields.io/badge/shim-C%2B%2B20%20%C2%B7%20WinRT-555555">
</p>

[中文说明 (Chinese README)](README.zh-CN.md) · [PRD status](docs/PRD-STATUS.md) · [PRD](docs/PRD.md) · [Smooth parity notes](docs/SMOOTH-PARITY.md) · [Quality tokens](docs/QUALITY-TOKENS.md)

![Tidebar panel spring motion](docs/verify/showcase/panel-spring.gif)

*Unedited captures of `dist/tidebar.exe` in motion. The blur inside the glass is Windows Acrylic blurring live sibling windows behind it — not a static wallpaper.*

| LiquidGlass (default) | CalmGlass (Smooth's native palette) | Blood |
| --- | --- | --- |
| ![LiquidGlass](docs/verify/m0/liquid-rest.png) | ![CalmGlass](docs/verify/m0/calm-rest.png) | ![Blood](docs/verify/m0/blood-rest.png) |

---

## Highlights

- **Blood owns the policy; C++20 stays a thin shim.** Layout, hit-testing, springs, palette/HSL/contrast math, wallpaper palettes, panel models, search ranking and JSON settings persistence are all written in **Blood** (`src/*.blood`). The native layer (`win/*.cpp`) owns the HWND, DWM/SWCA Acrylic backdrop, WinRT Composition visual trees, D2D/DirectWrite drawing, window enumeration/AUMID grouping and system bridges.
- **Glass that feels like glass.** Live Acrylic blur of sibling windows, independent rounded glass islands with nine-grid shadows and specular rims, three material modes (Live / Wallpaper / Solid), three presets (LiquidGlass, CalmGlass, Blood), 5 glass-strength levels and wallpaper-derived accents (greedy seed + Lloyd clustering).
- **Smooth-style motion.** Panels spring open and closed from the dock anchor, interruptible mid-flight, never overshooting on retreat, snapping instantly under `--no-anim` or Windows "show animations" off; bar islands lift on hover. An analytic spring kernel, carrier stagger, bloom/hop curves and central-pill state machine are implemented and unit-tested in `src/motion.blood` and `src/pill.blood`.
- **Eleven glass panels and tools**, opened from the dock's `面板与工具` menu (with spring transitions):
  - **Home** (600×560): hour-aware greeting, big clock, GSMTC music card with vector transport controls and progress, timer/focus chips, continuous-track segmented tabs (Clipboard / To-dos / Schedule), week calendar strip with chevron seats, agenda rows and a bottom add bar.
  - **Start & omni-search** (640×460): **real executable shortcut icons**, magnifier well with caret, fuzzy ranking, `=` calculator, unit conversions (length/mass/temperature/data/speed/time), `ms-settings:` deep links, URLs, bounded local file search, keycap footer.
  - **Quick settings** (400×468): 2×2 icon-disc tiles (Wi-Fi info, Bluetooth toggle, power-plan cycle, clipboard), full-width **capsule volume/brightness sliders you click directly to set**, quick-action icon grid, vector battery footer, cached hardware reads so spring animations stay smooth.
  - **Two-column clipboard** (720×500): search + segmented filter track, Pinned/Recent sections with real colour swatch squares, link/photo/folder/`Aa` icon seats, pin/delete buttons, detail preview card with an accent copy button and keycap footer. Text history stays in memory only.
  - **System tray** (UIA mirror, zero injection): enumerates Explorer's tray buttons structurally via UI Automation and activates them with `InvokePattern` (real `WM_LBUTTONDOWN/UP` + `NIN_SELECT` to owners). No hooks into Explorer.
  - **Notification center** (WinRT `UserNotificationListener`): app, title, body and relative time for Action Center toasts, single/all clear, honest permission-denied/unavailable states with a Settings shortcut. Text is kept in memory only — never logged or written to disk.
  - Plus **timer / pomodoro**, **media** (GSMTC transport + WASAPI peak bars), **AI usage** (Claude Code / Codex / T3 rings and pace prediction), **screenshot overlay** (window snap, 4× magnifier, PNG save to Pictures) and **settings**.
- **Alt+Tab live-thumbnail switcher.** DWM live thumbnails on one overlay surface, hold-Alt cycling, Shift reverse, arrow grid navigation, number jump, type-to-filter titles, `Delete` to close a window while staying open, Alt-release/Enter commit, `Esc` cancel.
- **Dock window management.** AUMID grouping, click to focus/minimise, middle-click new instance (configurable), wheel group cycle, DWM live hover previews with **cascade / side-by-side / 3×2 grid / quadrant arrange** and drag-out windows with `Esc` restore, pin/unpin with ghost launch slots and first-run taskbar pin import, drag reorder with spring reflow, hide apps & restore, custom `.ico/.png/.exe/.dll` icons, multi-window badges, launch bounce, `HSHELL_FLASH` amber highlight, full context menus (Run as administrator, end-task confirmation, properties), 14-slot overflow island, tri-state auto-hide with a 3 DIP glass peek strip.

## Gallery

| Home | Quick settings |
| --- | --- |
| ![Home](docs/verify/showcase/home-panel.png) | ![Quick](docs/verify/showcase/quick-panel.png) |
| **Start menu (real icons)** | **Two-column clipboard** |
| ![Start](docs/verify/showcase/start-panel.png) | ![Clipboard](docs/verify/showcase/clipboard-panel.png) |
| **Alt+Tab switcher** | **Tray panel (UIA mirror)** |
| ![Alt+Tab](docs/verify/showcase/alt-tab.png) | ![Tray](docs/verify/m2/tray-panel.png) |
| **Notification center** | **Media / AI usage** |
| ![Notify](docs/verify/m2/notify-panel.png) | ![Media](docs/verify/showcase/media-panel.png) |

![Dock hover magnification and live preview tour](docs/verify/showcase/tidebar-showcase.gif)

## Quick start

### Requirements
- Windows 11
- **Blood 0.0.25+** toolchain on `PATH`
- MSVC 2022 Build Tools + Windows SDK (Blood invokes clang to compile the C++ shim; the resulting `.exe` links only inbox Windows DLLs — **no `VCRUNTIME140` or `MSVCP140` redistributables needed**)

### Build, test, run

```powershell
blood check                        # whole-repo type & capability check
blood test                         # pure-logic unit tests (482/482 passing)
blood build -o dist/tidebar.exe    # build the executable (close any running tidebar.exe first)

./dist/tidebar.exe                 # LiquidGlass dark (default)
./dist/tidebar.exe --light         # light appearance
./dist/tidebar.exe --preset=1      # CalmGlass (Smooth's low-saturation dark palette)
./dist/tidebar.exe --preset=2      # Blood (smoked ruby)
```

Kill stale builds before rebuilding (`taskkill /F /IM tidebar.exe`) — Windows locks a running `.exe` and the linker will fail with `Permission denied`. A per-user Mutex enforces single instance.

### Flags (selected)

`--preset=0..2`, `--light` / `--dark`, `--material=live|wallpaper|solid`, `--strength=low|mid|high`, `--accent=auto|indigo|windows`, `--accent-color=#RRGGBB`, `--motion=springy|calm`, `--speed=fast|normal|slow`, `--no-anim`, `--top` / `--bottom`, `--size=0..3`, `--autohide=never|smart|always`, `--sys` / `--no-sys`, `--clock` / `--no-clock`, `--apps` / `--no-apps`, `--middle=new|close|cycle`, `--reset` (do not read saved `settings.json` on this run).

Settings persist to `%APPDATA%\Tidebar\settings.json` with atomic writes, `.corrupt` quarantine on parse failure and ~600 ms hot reload. **Quit** from the dock's right-click menu (`退出 Tidebar`) exits cleanly with code 0.

## Architecture

See `docs/ENGINEERING-NOTES.md` for the D2D session/atlas rules, Acrylic recipe, and FFI ABI notes.

- **FFI**: string arguments cross as `(ptr_addr, byte_len)` built from `std.ffi.CStr` (a Blood `str` is a 24-byte value type and must not be passed as a raw C pointer); `[T]` parameters expand to `(ptr, len)`; non-`move` structs pass as `const S*`.
- **Surfaces**: one main HWND with Composition surfaces — 0 apps, 1 clock, 2..5 preview cards, 6 Show desktop, 7 auto-hide peek strip, 8 overflow island, 9 overflow popup, 10 system info capsule, 11 active panel (with content mapped to its final rect and revealed by a rounded body clip while springing), 12 Alt+Tab overlay.
- **License boundary**: Tidebar is MIT. Ideas from Smooth's `motion`, `shapes` and `compose` crates (MIT OR Apache-2.0) are ported with attribution in `THIRD-PARTY-NOTICES.md`; Smooth's GPL-3.0 `core`/`platform`/`shell` and blood-bar (GPL-3.0-only) were read as behaviour specifications only, with **no code copied**.

## Verification

| Check | Command |
| --- | --- |
| Pure-logic tests | `blood test` |
| M0 hard gate (19 checks) | `python tools/tests/m0_gate.py` |
| Panels & spring motion | `python tools/verify-panels.py`, `python tools/verify-wave2-panels.py`, `python tools/verify-panel-motion.py` |
| Feature suites | `python tools/verify-{taskbar,x01,a06,a05-overflow,x02,a04-badge,motion,accent,palette,strength,sysinfo,switcher,startmenu,tray,notify}.py` |
| Showcase captures + GIFs | `python tools/capture-showcase.py` |
| License & PRD tracking | `python tools/check-license.py`, `python tools/check-prd-coverage.py` |

> Black-box suites drive real windows, cursor injection and pixel sampling. Minimize other large windows covering the desktop test area (such as a maximized IDE or browser) before running them.

## Honest scope and roadmap

Of the **50 PRD IDs**, `docs/PRD-STATUS.md` currently records **2 complete, 35 in progress, 13 not started**, each with code paths, test scripts and screenshot/log evidence.

- **Modules built and unit-tested but not yet wired into runtime UI**: `motion.blood`/`pill.blood` central capsule UI (C-01), full `i18n.blood` string wiring into native menus and dialogs (G-03), and `survival.blood` `--guard/--trial/--restore` taskbar replacement loop (A-03/X-11). Default mode **coexists with the Windows taskbar**.
- **Known limits**: tray mirror shows letter/monogram placeholders rather than third-party icon bitmaps, supports left-click invoke (no right-click forwarding) and briefly toggles Explorer's overflow flyout on cold refresh (~0.8 s); notification first-run consent dialog and clear calls were intentionally not auto-tested against real user notifications; rich clipboard images/files in history, screenshot fly-in capsule, per-app volume mixer, multi-monitor per-screen config and UIA Provider (G-02) remain on the roadmap.
- **Local-first by default**: online weather and GitHub features are off by default.

## License & acknowledgements

MIT — see [LICENSE](LICENSE) and [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).

Special thanks to **Smooth** (design and motion research; `motion`/`shapes`/`compose` under MIT OR Apache-2.0), **blood-bar** (feature and UX benchmark, GPL-3.0-only, no code used), and the **Blood** language authors (MIT).
