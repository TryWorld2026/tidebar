# Tidebar

A calm, translucent liquid-glass dock for Windows 11 — written in Blood with a thin native C++ Win32 / DWM / DirectComposition / Direct2D shim.

> **Milestone M0 (working glass & physics core).** Tidebar M0 proves the hard part: real Windows Acrylic blur + D2D premultiplied glass drawing, single-transform per-monitor DPI scaling, spring magnification, crisp vector icons and a pure Blood state/clock/layout core with unit tests — at **~0.02% total-machine CPU when idle** and **~52 MB working set**.
> It is **not yet a full taskbar replacement** (no open-window tracking, system tray, or system flyouts yet — see [Roadmap](#roadmap)).

| LiquidDark (`--demo --liquid`) | LiquidLight (`--demo --liquid --light`) |
| --- | --- |
| ![Tidebar LiquidDark glass bar over a browser](design/m0-glass-dark.png) | ![Tidebar LiquidLight frosted glass bar over a browser](design/m0-glass-light.png) |

*Both images above are unedited screen captures of `dist/tidebar.exe` running on Windows 11 at 150% DPI scaling over a live browser window — note the blurred text and avatars inside the glass.*

---

## Why it feels different from "paste a blur on a rectangle"

1. **Two-layer glass, not a flat overlay**
   - Layer 1 (DWM / shell backdrop): real `ACCENT_ENABLE_ACRYLICBLURBEHIND` desktop blur behind the window, with dark/light tint swapped to match the active glass preset (`DWMWA_SYSTEMBACKDROP_TYPE = DWMSBT_NONE`, so DWM doesn't fight the custom capsule shape).
   - Layer 2 (Direct2D over the transparent swapchain): rounded capsule fill, 1.3px specular rim stroke, top highlight bar, hover capsule tiles, spring-driven icons, running indicators, and clock text — all alpha-composited *over* the live blurred backdrop via premultiplied BGRA DirectComposition swapchain.
2. **Spring physics in pure Blood, not linear lerp**
   - Each icon runs a damped harmonic oscillator (`step(spring, target, dt, stiffness, damping)`), so hovering and clicking produce overshoot and settle, and frame-time spikes are clamped and sub-stepped so springs never explode.
3. **Idle means idle**
   - Rendering only happens when input arrives, a theme/clock minute changes, or a spring hasn't settled. When idle, the loop sleeps 16ms and never touches D2D or DWM.

## Architecture

```mermaid
flowchart LR
    subgraph Blood["Blood (src/*.blood)"]
        M["main.blood<br/>event loop, demo &amp; self-test"]
        P["physics.blood<br/>sub-stepped springs + tests"]
        L["layout.blood<br/>hit test, magnify curve + tests"]
        T["theme.blood<br/>4 glass presets &amp; ARGB tokens + tests"]
        C["clock.blood<br/>12h/24h formatting + tests"]
        B["bridge.blood<br/>C FFI declarations + needs Win"]
        M --> P & L & T & C
        M --> B
    end
    subgraph Native["Native shim (win/shim.cpp via package.blood c_sources)"]
        S["Win32 popup (WS_EX_NOREDIRECTIONBITMAP)<br/>DWM Acrylic + message pump"]
        D["D3D11 + DXGI + DirectComposition<br/>D2D1 premultiplied render target<br/>vector icons + DirectWrite clock"]
        S --> D
    end
    B -- extern "C" tb_* --> S
```

Blood owns **all policy and state** (theme tokens, hit-testing, spring physics, time formatting, event dispatch). The C++ shim only does what C/COM does best on Windows: HWND/message pump, DWM attributes, D3D11/DXGI/DComp swapchain plumbing, and Direct2D/DirectWrite drawing primitives. `package.blood` compiles and links `win/shim.cpp` directly into the executable (`c_sources` + `libs`), producing a standalone GUI binary (`/SUBSYSTEM:WINDOWS`).

## Build, test, run

Requires the Blood toolchain (`blood` on `PATH`) on Windows 10/11. `package.blood` links: `user32 gdi32 dwmapi ole32 shell32 d3d11 dxgi dcomp d2d1 dwrite` with C++17.

```bash
# Run pure unit tests (clock, hit-test, magnification curve, springs, theme)
blood test --all-errors

# Build standalone GUI executable (compiles win/shim.cpp and links statically)
blood build -o dist/tidebar.exe

# Run LiquidDark glass dock with an automated hover sweep
./dist/tidebar.exe --demo --liquid

# Run LiquidLight frosted glass variant
./dist/tidebar.exe --demo --liquid --light

# Headless-ish CI smoke test: runs 90 demo frames and closes with exit code 0
./dist/tidebar.exe --self-test
```

### Interactive controls

| Action | Result |
| --- | --- |
| Move mouse over icons | Gaussian falloff magnification (`layout.scale_target`) + spring lift & overshoot |
| Click an app icon | Spring impulse kick + launches File Explorer (slot 0), Windows Terminal with `cmd.exe` fallback (slot 1), Microsoft Edge (slot 2) |
| Click the clock pill | Cycles all 4 presets: `Dark → Light → LiquidLight → LiquidDark`, updating Acrylic tint, rim, tile fill and text colors together |
| Close window (`Alt+F4` / `WM_CLOSE`) | Clean exit with code `0` |

### Flags

| Flag | Effect |
| --- | --- |
| *(none)* | `Dark` glass preset over dark Acrylic |
| `--light` | `Light` glass preset over light Acrylic |
| `--liquid` | Use liquid glass (`LiquidDark` by default, `LiquidLight` when combined with `--light`) |
| `--demo` | Deterministic cursor sweep across icons for hands-free preview & benchmarking |
| `--self-test` | Implies `--demo`, closes after 90 rendered frames; used as a binary smoke test |

## Measured numbers (M0, Windows 11, 16 logical cores, 2560×1600 @ 150% DPI)

Measured with mouse parked away from the bar after 2s warmup, sampled over 5 seconds (`Get-Process` CPU delta):

| Metric | Idle (mouse away, no `--demo`) | Active (`--demo --liquid` continuous sweep) |
| --- | --- | --- |
| CPU (% of total 16-core machine) | **0.0195%** (~0.31% of one core) | **0.62%** (~10% of one core) |
| Working Set | **51.62 MB** | **53.32 MB** |
| Private Bytes | **55.69 MB** | **57.29 MB** |
| `WM_CLOSE` (`CloseMainWindow`) | **Exits cleanly (code 0)** | **Exits cleanly (code 0)** |

Unit tests: **8 / 8 passing** (`blood test --all-errors`). The tests caught a real production bug before window rendering ever shipped: 12-hour formatting routed two-digit hours `10` and `11` through a single-digit `digit_char()` lookup, which would have rendered `10:00 AM` and `11:59 PM` as `9:00 AM` and `9:59 PM`.

## Regenerate the preview screenshots

`tools/capture-preview.ps1` launches a build, sets `SetProcessDPIAware()` so `GetWindowRect` and `CopyFromScreen` share physical pixel coordinates, captures the live composited window, closes it cleanly and verifies exit code 0 + idle metrics:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools/capture-preview.ps1 `
  -OutPng design/m0-glass-dark.png -LaunchArgs "--demo --liquid"

powershell -NoProfile -ExecutionPolicy Bypass -File tools/capture-preview.ps1 `
  -OutPng design/m0-glass-light.png -LaunchArgs "--demo --liquid --light"
```

## Roadmap

- **M0 — Glass & motion foundation (this release):** Acrylic + D2D premultiplied glass, DPI-correct single-scale transform, pure Blood physics/layout/theme/clock modules with tests, native icon vector drawing, `--self-test` and screenshot benchmark tooling.
- **M1 — Real taskbar shell:** Shell_TrayWnd / taskbar window enumeration (`ITaskbarList` / AppUserModelID), real running-app icons and active indicator states, click-to-activate/minimize, minimize animation hooks, docking & auto-hide of the built-in taskbar, multi-monitor placement.
- **M2 — System surface & tray:** system tray icons in a flyout, clock/date/calendar flyout, network / volume / battery indicators and flyouts, settings & hotkeys.

See [`docs/ENGINEERING-NOTES.md`](docs/ENGINEERING-NOTES.md) for the Blood FFI ownership pitfalls, DPI scaling rules, and DWM/DComp glass lessons learned while building M0.

## License

MIT — see [LICENSE](LICENSE). Independent clean-room implementation inspired by the idea of a calm Windows glass dock; shares no source code with `blood-bar`.
