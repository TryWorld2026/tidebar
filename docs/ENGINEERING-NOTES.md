# Engineering notes (M0)

Practical lessons discovered while building Tidebar M0 with Blood + a native Win32/DWM/DComp shim on a **2560×1600 display at 150% DPI scaling (`g_dpi = 144`)**.

## 1. Blood ↔ native shim boundary

- `package.blood` compiles C/C++ sources directly into the Blood binary:
  ```blood
  ffi: Ffi {
      symbols: ["tb_*"]
      windows: Link {
          c_sources: ["win/shim.cpp"]
          c_flags: ["-std=c++17"]
          libs: ["user32", "gdi32", "dwmapi", "ole32", "shell32", "d3d11", "dxgi", "dcomp", "d2d1", "dwrite"]
          ld_flags: ["-Wl,/SUBSYSTEM:WINDOWS"]
      }
  }
  ```
  LLVM-MinGW (clang) handles `shim.cpp` cleanly. Two C++ gotchas on this compiler:
  - `-Waddress-of-temporary` is an error by default — never take `&D2D1::RenderTargetProperties()`. Bind to a local `auto props = D2D1::RenderTargetProperties(...);` first.
  - Always pass explicit `D2D1::PixelFormat(DXGI_FORMAT_B8G8R8A8_UNORM, D2D1_ALPHA_MODE_PREMULTIPLIED)` to `CreateRenderTargetFromDxgiSurface` / `CreateDxgiSurfaceRenderTarget`; leaving `PixelFormat` at default `UNKNOWN` can make D2D/DComp composition fail silently or crash at device creation.
- GUI executables built with `-Wl,/SUBSYSTEM:WINDOWS` do not pop a console window when launched. During debugging, log failures with `OutputDebugStringA` (or `log` in Blood during dev) rather than leaving file-append logs in production.
- The `Win` capability in `src/bridge.blood` is provided with `provide { tidebar.bridge.Win } { ... }` in `main()`, and functions touching FFI declare `needs { tidebar.bridge.Win }` (plus `std.sys.Env` where `std.os.args()` is used). `main()` returns `u8`.

### Blood language semantics that bit us (and their fixes)

1. **Move semantics on non-`Copy` structs and closures**
   - Passing a struct like `Spring` by value into a helper function moves it; using the original binding afterwards fails ownership checking. Return the updated struct (`Spring` with `pos`/`vel`) and rebind (`s0 = step(s0, ...)`).
   - Mutable parameters are written `mut s: str` and mutated in place (`s.push(...)`), then returned by name at the end of the block.
2. **String interpolation with custom structs**
   - Blood's string interpolation doesn't automatically `to_str()` arbitrary structs/enums (`cannot convert value of type ...` style errors). Write explicit formatters or log primitive fields.
3. **`match` arms and blocks**
   - In `match` arms, a multi-statement block must yield its last expression explicitly, and early `return` inside nested closures/functions behaves per-function. For simple token lookups, sequential `if x == ... { return ... }` guards are boring and compiler-friendly.
4. **Inline `test "name" { ... }` blocks**
   - Blood discovers `test "..."` blocks right inside `src/*.blood` modules and runs them via `blood test`. Assertions use plain `assert expr == expr`.
   - Cold-start `blood test` compiles the runtime once (~2–3 min cold, ~18s warm on this machine). Inline unit tests are worth it: `clock.blood` tests caught `digit_char(h12 % 10)` missing a leading `"1"` for hours 10–12 (`"9:59 PM" != "11:59 PM"`).

## 2. Windows 11 glass that actually blurs (DWM Acrylic + D2D overlay)

What did **not** work:
- Only setting `DWMWA_SYSTEMBACKDROP_TYPE` (`DWMSBT_TRANSIENTWINDOW` / Mica-like values) on a `WS_POPUP` with `WS_EX_NOREDIRECTIONBITMAP` produced little or no visible backdrop blur on our DComp swapchain.
- Clearing the D2D swapchain to an opaque color hides Acrylic completely (obviously), and `DwmExtendFrameIntoClientArea` alone without Acrylic/BlurBehind or backdrop type doesn't blur a custom popup.

What **does** work (`win/shim.cpp`):
1. Window style: `WS_POPUP` with exstyle `WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOREDIRECTIONBITMAP`.
2. DWM window attributes:
   - `DWMWA_WINDOW_CORNER_PREFERENCE = DWMWCP_ROUND`
   - `DWMWA_SYSTEMBACKDROP_TYPE = DWMSBT_NONE` (we supply blur ourselves via Acrylic so it follows the capsule and theme)
   - `DWMWA_USE_IMMERSIVE_DARK_MODE` toggled with the active theme's `is_dark`.
3. Acrylic via `SetWindowCompositionAttribute`:
   - `AccentState = ACCENT_ENABLE_ACRYLICBLURBEHIND` (4)
   - `AccentFlags = 0` (avoid forced 1px window border lines)
   - `GradientColor` in `AABBGGRR` (ABGR) format: e.g. `0x38243032` for dark tint, `0x46EEF4FA` for light tint (alpha controls how much of the blurred desktop shows through).
4. Composition swapchain over Acrylic:
   - D3D11 device with `D3D11_CREATE_DEVICE_BGRA_SUPPORT`.
   - `DXGI_SWAP_CHAIN_DESC1`: `Format = DXGI_FORMAT_B8G8R8A8_UNORM`, **`Width` and `Height` explicitly set to physical pixel size (never `0` — `0` returns `DXGI_ERROR_INVALID_CALL 0x887A0001` for composition swapchains)**, `BufferCount = 2`, `SwapEffect = DXGI_SWAP_EFFECT_FLIP_SEQUENTIAL`, `AlphaMode = DXGI_ALPHA_MODE_PREMULTIPLIED`, flags `0` (not `DXGI_SWAP_CHAIN_FLAG_FRAME_LATENCY_WAITABLE_OBJECT`).
   - `IDCompositionDevice::CreateTargetForHwnd(hwnd, TRUE, ...)` → `CreateVisual` → `visual->SetContent(swapchain)` → `target->SetRoot(visual)` → `Commit()`.
   - Per frame: `BeginDraw` → `Clear((0,0,0,0))` (transparent! lets Acrylic shine through) → draw translucent fills/strokes/text → `EndDraw` → `Present(1, 0)` (vsync-paced) → `g_dcomp->Commit()`.

## 3. The DPI double-scaling trap (why everything looked invisible / wrong)

Symptoms we chased:
- Window `GetWindowRect` looked like `346×76` from PowerShell, while the swapchain was `519×114` physical pixels. That's not a contradiction — the screen is at 150% scaling.
- Screenshots looked empty or showed only a flat dark color.

Causes and fixes:
1. **Never combine `ID2D1RenderTarget::SetDpi(dpi)` with an extra `SetTransform(Scale(dpi/96))` on top.**
   - D2D's `SetDpi` already scales DIP coordinates to physical pixels. Adding a scale transform doubles it: at 150% DPI everything is drawn at `1.5 × 1.5 = 2.25×` size — our capsule filled the clip and pushed icons off-surface.
   - Clean rule used in Tidebar: keep render target DPI at **`SetDpi(96, 96)`** and apply **exactly one** `SetTransform(D2D1::Matrix3x2F::Scale(dpi / 96.0f, dpi / 96.0f))` in `tb_draw_begin()`. All Blood layout coordinates are logical DIPs (`76 DIP` tall), and the shim converts once to physical pixels.
2. **Swapchain resize must happen in physical pixels.**
   - `GetClientRect` on a `SetProcessDPIAware()` process returns physical pixels (`cw`, `ch`). Call `swap->ResizeBuffers(2, cw, ch, ...)` when `desc.Width != cw || desc.Height != ch`, release/recreate the D2D render target from the new back buffer, and preserve `SetTransform` each frame (`BeginDraw` resets transform to identity or DPI base — set it explicitly every frame).
3. **PowerShell screenshots must call `SetProcessDPIAware()` FIRST.**
   - Without it, PowerShell's `System.Windows.Forms.SystemInformation::VirtualScreen` and `GetWindowRect` return virtualized logical coords (`1707×1067`), while `Graphics.CopyFromScreen` reads raw physical pixels — you crop the wrong area of the screen and think the app drew nothing.
   - `tools/capture-preview.ps1` calls `[TbWin32]::SetProcessDPIAware()` before any rect queries or screen capture.
4. **`D2D1::ColorF(r, g, b, a)` is RGBA order**, not `ARGB` — `ColorF(1, 1, 0, 1)` is yellow, not magenta.

## 4. Idle CPU discipline

- In `src/main.blood`, drawing only happens if `dirty || moving`:
  - `dirty` is set by pointer events, button clicks, theme switches, minute rollover, or startup.
  - `moving` checks `physics.settled(s, target)` on all springs.
  - When neither is true, the loop calls `sleep_ms(16)` and skips D2D/DComp entirely.
- Result: idle CPU drops to **~0.0195% of total 16-core machine capacity** and Working Set stays around **51.6 MB**.

## Liquid glass two-HWND architecture & Blood 0.0.25 notes (2026-12-27)

- **Blood 0.0.25 build entry**: `package.blood` `entry` must be the dot-qualified symbol (`"tidebar.main.main"`). Using module name `"tidebar.main"` fails with `error: expected exactly one build entry: tidebar.main` even when `blood check` and `blood test` pass. Symbols in `--entry` for `lint` / `build` use dots, not colons (`tidebar.main:main` returns `not found`).
- **Build-time dead/unwired gate**: `blood build` fails when public exports are unreachable from the entry closure (`lint[unwired_export]`) or dead definitions exist. Keep `blood lint --dead --entry tidebar.main.main` at zero findings before building.
- **Two-HWND liquid glass**: back `TidebarBlur` (`WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_TRANSPARENT`) uses `SetWindowCompositionAttribute` Acrylic with `SetWindowRgn` union of `CreateRoundRectRgn` capsules. Front `TidebarGlassWnd` (`WS_EX_NOREDIRECTIONBITMAP | WS_EX_TOPMOST | WS_EX_TOOLWINDOW`) uses classic DComp `CreateTargetForHwnd` + `IDCompositionVisual::SetContent` on a `CreateSwapChainForComposition` swapchain with `D2D` premultiplied transparent clear. Re-assert Z-order so front sits above back (`SetWindowPos(..., HWND_TOPMOST)` front after back). `SWCA` `GradientColor` is `0xAABBGGRR` (low byte = Red).
- **`HostBackdropBrush` limitation**: on this Windows 11 build `ICompositor3::CreateHostBackdropBrush` sampled desktop wallpaper colors rather than sibling app windows, whereas `SWCA` Acrylic reliably blurred sibling windows.
- **PowerShell interop pitfalls**:
  - Never name a script parameter `$Args` (shadows automatic variable `$Args`, silently becomes empty).
  - `[string]` P/Invoke parameter converts PowerShell `$null` to `""` — `FindWindowW("Cls", $null)` searches for an empty window title and fails. Pass literal title (`FindWindowW("TidebarGlassWnd", "Tidebar")`) or declare `[IntPtr]` and pass `[IntPtr]::Zero`.
  - In a multi-HWND process `$proc.MainWindowHandle` may return a window that ignores `WM_CLOSE` — locate the front window explicitly and use `GetWindowRect` after `SetProcessDPIAware()`.
