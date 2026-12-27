# Tidebar

A liquid-glass dock for Windows 11, written in **Blood** with a thin native C++ Win32 / DWM Acrylic / DirectComposition / Direct2D shim.

> **Current milestone:** two separated floating glass capsules (an app capsule and a clock capsule) with real-time desktop blur, optical rim highlights, soft drop shadows, real high-resolution app icons that float directly on the glass, spring magnification, and a 4-preset glass switcher.

| LiquidDark (default) | LiquidLight (click the clock once, or pass `--light`) |
| --- | --- |
| ![Tidebar LiquidDark liquid glass](design/liquid-glass-dark.png) | ![Tidebar LiquidLight pearl glass](design/liquid-glass-light.png) |

*Unedited live desktop screen captures of `dist/tidebar.exe` on Windows 11 at 150% DPI scaling. The blur inside each capsule comes from Windows Acrylic blurring whatever windows are behind it — it is not a static screenshot.*

**Scope boundary:** this is a working glass dock prototype, **not yet a full taskbar replacement**. It shows 3 app slots (File Explorer, Terminal, Edge/Browser) and a clock; it does not yet track open windows, the system tray, or system flyouts (see [Roadmap](#roadmap)).

---

## Why it looks like glass instead of a tinted rectangle

1. **Two-HWND sandwich — Acrylic blur below, D2D optical glass above**
   - Back window (`TidebarBlur`): `SetWindowCompositionAttribute` enables `ACCENT_ENABLE_ACRYLICBLURBEHIND`. `SetWindowRgn` restricts the Acrylic region to the **union of the two rounded capsule shapes**, so the 14 DIP breathing gap between capsules stays completely clear (no frosted bar connecting them).
   - Front window (`TidebarGlassWnd`): `WS_EX_NOREDIRECTIONBITMAP` + DirectComposition + Direct2D premultiplied swapchain (`Clear` fully transparent). It draws a 16-ring soft drop-shadow halo around each capsule, a multi-stop smoky/pearl tint gradient, a glossy top sheen band, a 4-stop gradient rim highlight, a subtle hover glow, and crisp DirectWrite text with a soft drop shadow. Clicks go to the front window; Acrylic blur sits directly underneath it in Z-order.
   - Why two HWNDs instead of one? In-process experiments showed that putting `SetWindowRgn` directly on a `WS_EX_NOREDIRECTIONBITMAP` DComp window interferes with per-pixel transparent shadow rendering and Acrylic edge behaviour; separating the Acrylic backdrop from the D2D visual layer keeps both clean and crisp.
   - Why not `ICompositor3::CreateHostBackdropBrush`? On this Windows 11 build we measured `HostBackdropBrush` sampling the desktop wallpaper rather than sibling application windows behind our overlay. `SWCA` Acrylic reliably blurs live application windows.

2. **Icons float on glass — no backing boxes at idle**
   - App icons are extracted at 128×128 via `PrivateExtractIconsW` (real Explorer yellow folder, Terminal blue, Edge teal icons), converted once to premultiplied BGRA `ID2D1Bitmap`s and cached. Idle `tile_fill` alpha is `0`; a soft rounded pill appears only under the hovered icon.

3. **Spring physics in pure Blood**
   - Each icon runs a sub-stepped damped harmonic oscillator (`physics.step(spring, target, dt, stiffness, damping)`), giving overshoot and settle on hover and an upward impulse kick on click. Frame-time spikes are clamped and sub-stepped so springs never diverge.

4. **Idle means zero rendering**
   - Rendering happens only on input events, a clock-minute tick, theme change, or while a spring has not settled. When idle, the loop sleeps 100 ms and never touches D2D or presents a swapchain frame.

## Architecture

```mermaid
flowchart LR
    subgraph Blood["Blood (src/*.blood)"]
        M["main.blood<br/>event loop, demo &amp; self-test"]
        P["physics.blood<br/>sub-stepped springs + tests"]
        L["layout.blood<br/>capsule geometry, hit test, magnify + tests"]
        T["theme.blood<br/>4 glass presets &amp; ARGB tokens + tests"]
        C["clock.blood<br/>12h/24h formatting + tests"]
        B["bridge.blood<br/>C FFI declarations + needs Win"]
        M --> P & L & T & C
        M --> B
    end
    subgraph Native["Native shim (win/shim.cpp)"]
        BL["TidebarBlur HWND<br/>SWCA Acrylic + capsule SetWindowRgn"]
        FR["TidebarGlassWnd HWND<br/>DComp + D2D sheen/rim/shadow/icons + DWrite clock"]
    end
    B -- extern "C" tb_* --> Native
```

Blood owns policy and state (theme tokens, hit-testing, magnification curve, spring integration, 12/24h time formatting, event dispatch). The C++ shim only handles Win32 HWNDs, DWM/Acrylic attributes, Direct3D/DXGI/DirectComposition plumbing, Direct2D drawing, DirectWrite text, and icon extraction.

## Build, test, run

Requires the Blood toolchain (`blood` 0.0.25+) on Windows 10/11.

Note on Blood 0.0.25 entry naming: `package.blood` sets `entry: "tidebar.main.main"` (the dot-qualified symbol name). Passing module name `tidebar.main` to `blood build` fails with `expected exactly one build entry: tidebar.main`. `blood build` also rejects packages with unwired/dead exports, so keep `blood lint --dead --entry tidebar.main.main` clean.

```bash
# Unit tests (pure logic: clock, hit-testing, magnification, springs, theme)
blood test

# Build standalone GUI executable (compiles win/shim.cpp via c_sources and links statically)
blood build -o dist/tidebar.exe

# Run interactive LiquidDark dock
./dist/tidebar.exe

# Run interactive LiquidLight dock
./dist/tidebar.exe --light

# Automated hover sweep for preview
./dist/tidebar.exe --demo

# Smoke self-test: runs demo frames then closes cleanly with exit code 0
./dist/tidebar.exe --self-test
```

### Interactive controls

| Action | Result |
| --- | --- |
| Move mouse over icons | Magnification (`scale_target`) + spring lift & overshoot + soft hover pill |
| Click an app icon | Spring impulse + launches File Explorer (slot 0), Windows Terminal with fallback (slot 1), or default browser (slot 2) |
| Click the clock capsule | Cycles presets `LiquidDark → LiquidLight → Dark → Light → LiquidDark`, updating both Acrylic tint and D2D glass tint/rim/text together |
| Close window (`Alt+F4` / `WM_CLOSE`) | Clean exit with code `0` (~0.04s) |

### Flags

| Flag | Effect |
| --- | --- |
| *(none)* | Starts in `LiquidDark` liquid glass |
| `--light` | Starts in `LiquidLight` pearl glass |
| `--smoked` | Starts in classic `Dark` smoked glass |
| `--demo` | Deterministic cursor sweep across app icons for hands-free preview |
| `--self-test` | Implies `--demo`, closes after 61 rendered frames with exit code `0` |

## Measured numbers (this build, Windows 11, 2560×1600 @ 150% DPI)

- Unit tests: **9 / 9 passing** (`blood test`). `blood lint --dead --entry tidebar.main.main`: **0 lint findings, 0 dead definitions**.
- Idle CPU (mouse away, no `--demo`): **`0.000` CPU-seconds over 4.01s wall time** measured via `GetProcessTimes` (`0.00%` of one core).
- Memory: Working Set **~63–70 MB** (two layered HWNDs, D3D11/D2D context, cached 128px icon bitmaps).
- Clean shutdown: `WM_CLOSE` exits with code `0` in **~0.04s**.
- Clock theme cycle verified by real mouse-button messages (`WM_LBUTTONDOWN`/`WM_LBUTTONUP` on clock capsule): clock capsule mean RGB moved from dark `(34.8, 38.9, 44.9)` to light pearl `(183.3, 183.7, 184.0)`.

## Regenerate the preview screenshot

`tools/capture-preview.ps1` launches the binary, locates the front window by class `TidebarGlassWnd`, captures physical-pixel bounds, closes via `WM_CLOSE` and verifies exit code 0:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools/capture-preview.ps1 `
  -OutPng design/liquid-glass-dark.png -LaunchArgs "--demo"
```

## Roadmap

- **M1 — Real taskbar shell:** open-window enumeration (`ITaskbarList` / AppUserModelID), running-app icons and active indicator states, click-to-activate/minimize, docking & auto-hide of the built-in taskbar, multi-monitor placement.
- **M2 — System surface & tray:** system tray flyout, clock/calendar flyout, network / volume / battery indicators, settings & hotkeys.

See [`docs/ENGINEERING-NOTES.md`](docs/ENGINEERING-NOTES.md) for Blood FFI, entry, and Windows glass rendering pitfalls.

## License

MIT — see [LICENSE](LICENSE). Independent clean-room implementation; shares no source code with `blood-bar`.
