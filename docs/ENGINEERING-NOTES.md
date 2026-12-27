# Engineering notes (M0 — as-built)

Practical lessons discovered while building Tidebar M0 with Blood + a C++20 / `Windows.UI.Composition` + Win32/DWM native layer on Windows 11 (tested on 2560×1600 @ 150% DPI, `g_dpi = 144`).

## 1. Blood build, CRT linking and package config

- `package.blood` builds four C++ sources into the binary:
  `win/comp_host.cpp`, `win/win_enum.cpp`, `win/input.cpp`, `win/content.cpp` (plus `win/crt_min.cpp` as a placeholder TU).
  - `entry` must be the fully-qualified entry function (`tidebar.main.main`, not `tidebar.main`).
  - `c_flags` whitelist allows `-std=c++20`, `-O2`, `-DNDEBUG`, `-DWINRT_LEAN_AND_MEAN`, `-Wno-...`. It **rejects** `-fno-exceptions`, `-fno-rtti`, `-ffast-math`, `/MT`, `--dependent-lib`.
  - `ld_flags` whitelist on Windows rejects `-Wl,/NODEFAULTLIB:...` and `.lib` file paths. Keep `ld_flags: ["-Wl,/SUBSYSTEM:WINDOWS"]` and express CRT choices via C++ `#pragma comment(linker, ...)` and `libs` entries.
- **Zero `VCRUNTIME140` / `MSVCP140` imports** (PRD §5.2 / §6 gate): Blood's default link line passes `-lmsvcrt -lucrt -lvcruntime` (MSVC dynamic CRT import libraries). Our fix (all in `win/comp_host.cpp` at the top before any include):
  - `#pragma comment(linker, "/nodefaultlib:msvcprt")`, `/nodefaultlib:msvcprt.lib`, `/nodefaultlib:vcruntime`, `/nodefaultlib:vcruntime.lib`, `/DEFAULTLIB:.../libvcruntime.lib` (MSVC static vcruntime — resolved via full/short path to `MSVC/14.44.35207/lib/x64/libvcruntime.lib` or `libvcruntime.lib` in `package.blood` `libs`).
  - Avoid `std::to_wstring` / `std::stoi` / `<locale>` facets (`_Locinfo` pulls `msvcprt.lib`). Use a tiny integer-to-wchar helper (`append_u64`).
  - Provide minimal C++ runtime symbols that MSVC STL headers reference under `-std=c++20` + `_HAS_EXCEPTIONS` defaults: `crtimpl_xlength_error`/`crtimpl_xout_of_range` mapped via `/alternatename:?_Xlength_error@std@@YAXPEBD@Z=...`, `std::_Xbad_alloc`, and `__std_find_last_*` shims. Pre-include `<chrono>` with `_HAS_CXX20=0` (undefine immediately after) so `<chrono>` doesn't instantiate C++20 `<format>` locale tables.
  - Result: PE import directory contains only Windows inbox system DLLs (`KERNEL32`, `USER32`, `GDI32`, `DWM`, `OLE32`, `SHELL32`, `MSVCP` none, `api-ms-win-*` UCRT — all built into Windows 11; zero third-party DLLs to bundle).
- **Locked output file**: `blood build ... -o dist/tidebar.exe` fails with `errno 13` (Permission denied) if a previous `tidebar.exe` instance is still running. Always kill stale test instances (`taskkill /IM tidebar.exe /F`) before rebuilding.

## 2. Blood language and C FFI boundary rules

- **No `import`**: use fully qualified names (`tidebar.layout.app_cap_w(n)`).
- `let` bindings are reassignable (no `let mut`); non-`Copy` values (`Vec`, struct without `Copy`) follow ownership/move rules — pass `move row` into functions returning the updated value and rebind, or add `@derive(Copy)` to small value structs like `Spring` / `Spring2`.
- `blood build` and `blood lint --dead --entry tidebar.main.main` reject unwired `pub` functions: every `pub` export must be reachable from `main` (including test-only helpers — either call them in the runtime path or keep them `priv` if only used by tests). Tests are top-level `test "name" { ... }` blocks with `assert`, not `pub fn test_...`.
- Capabilities are explicit:
  ```blood
  pub fn main() -> u8 {
      provide { tidebar.bridge.Win } {
          provide { std.sys.Host } {
              provide { std.mem.Arena } {
                  return run_app()
              }
          }
      }
  }
  ```
  Functions using `std.os.args()` need `needs { std.sys.Env }` (`Host` is needed at the top-level `provide`). Handle fallible calls with `expr catch { _ => fallback }` (e.g. `std.ffi.CStr.from_str(s) catch { _ => c"" }`, where `c"..."` is a static `std.ffi.CStr`).
- **String FFI ABI — the invisible clock text root cause**:
  - Blood `str` is a **24-byte value type** (`<=23` bytes stored inline/SSO). Passing a `str` directly to an `extern` parameter typed `[u8]` does **not** hand C a valid `(utf8_ptr, len)` pair — C reads bytes from the struct header/inline tag, producing control/NUL characters that `DrawText` renders as nothing while returning success.
  - `[T]` / `mut [T]` parameters expand to **two C arguments `(ptr, size_t)`** (`@ptr x: [T]` is the single flat pointer form).
  - Non-`move` struct parameter `s: S` is passed as **`const S *`** (`mut s: S` as `S *`).
  - **Recommended unambiguous pattern**: take `ptr_addr: u64, byte_len: u64` in `extern service`, pass `cstr.as_ptr()` and `cstr.len()` from a `std.ffi.CStr` created inside `provide { std.mem.Arena }` (`CStr.from_str(label) catch { _ => c"" }`), and cast back in C++ (`reinterpret_cast<const uint8_t*>(ptr_addr)`). Apply the same rule to every future string parameter crossing FFI.

## 3. Windows.UI.Composition + DWM Acrylic architecture

- **Visual tree** (`win/comp_host.cpp`, two islands: `0` = apps capsule, `1` = clock capsule):
  `g_rootVisual` (`ContainerVisual` under `DesktopWindowTarget`) → per island `L.root` → children bottom-to-top: `shadow` (NineGrid `ID2D1Bitmap` shadow sprite stretched outside capsule), `body` (`GeometricClip` on `CompositionRoundedRectangleGeometry` → children `backdrop`, `tint` gradient `SpriteVisual`, `content` `ContainerVisual` holding `surfaceVisual` `SpriteVisual` bound to `CompositionDrawingSurface`), `rim` (`ShapeVisual` + `SpriteShape` rounded-rect stroke with linear gradient brush), `above`.
  - `props` (`CompositionPropertySet`) holds `px, py, w, h, r, ax, ay` and drives `Offset`/`Size`/`CornerRadius` via `ExpressionAnimation` (`g.px - g.w*g.ax`, etc.).
  - **Coordinate units in our setup**: because `props` stores `left_dip * g_scale`, `base_w_dip * g_scale`, `CAP_Y * g_scale` and `SetWindowRgn` uses physical-pixel coords, visual coordinates in `L.root` correspond to **physical pixels relative to the window client** (verified by pixel diff of screen captures against expected `SetWindowRgn` rectangles at 150% DPI: clock `Offset` center matched capsule center to <1 px). `win/content.cpp` converts global bar DIPs `(x, y)` to capsule-local DIPs via `local_x = x - (TB_APP_CAP_X or clock_x_dip())`, `local_y = y - TB_CAP_Y`, and `SurfaceMap` maps them to atlas pixel coordinates as `draw_off_x + local_x * s`, `draw_off_y + local_y * s` (`s = tbhost::scale()`) while leaving the device context transform at identity (1 D2D unit = 1 pixel on the surface). Do not mix DIP and `* g_scale` values on half the tree only — change them together and re-verify pixel bounds.
- **Drawing surface contract** (`ICompositionDrawingSurfaceInterop`) — two non-negotiable rules verified by pixel capture:
  1. **One session per graphics device at a time**: Composition shares a single `ID2D1DeviceContext` (on a 1024×1024 backing atlas) across all `CompositionDrawingSurface`s. Opening island 1 while island 0 is still inside `BeginDraw` fails with `COR_E_INVALIDOPERATION` (`0x80131509`). Our `open_island_session` / `end_open_island` opens sessions lazily via `draw_context_for(island)` and ends the previously open island's session before opening another (`draw_bar` draws all island-0 content then all island-1 content, so a frame opens each island at most once). Never call `dc->BeginDraw()` / `dc->EndDraw()` yourself.
  2. **Atlas offset mapping (identity transform, explicit offset arithmetic)**: `BeginDraw(&fullRc, __uuidof(ID2D1DeviceContext), (void**)&L.dc, &off)` (where `fullRc = {0, 0, L.last_surf_w, L.last_surf_h}`) returns a `dc` rendering into Composition's shared backing atlas (observed 1024×1024); `off` is this surface's origin inside that atlas and moves to new atlas slots across draws. `open_island_session` saves `L.draw_off_x/y = (float)off.x/y`, leaves `dc`'s transform at identity (do **not** call `SetTransform` — verified that on this Composition interop `dc`, `SetTransform` and `BeginDraw` did not compose the way normal render targets do, whereas explicit `off + local_dip * scale` pixel coordinates placed 30×30 test rects to the exact pixel), and `SurfaceMap::x/y/rect` compute `ox + local_x(island, x) * s`, `oy + local_y(y) * s` using `draw_origin(island, ox, oy)`. Clear this surface every session (rule 3 below).
  - **Clean teardown order** in `end_open_island`: set `g_open_island = -1` and `L.drawing = false`, release `L.brush` (set to `nullptr`), call `L.interop->EndDraw()`, then `dc->Release()` and set `L.dc = nullptr`. `draw_session_end()` just calls `end_open_island()` so whichever island was touched last in `draw_bar` gets closed before Composition commits.
  3. **Always `L.dc->Clear(D2D1::ColorF(0,0,0,0))` at the start of every session** (`open_island_session`, before drawing content; `BeginDraw`'s dirty-rect clip restricts `Clear` to this surface). Without clearing, `tb_draw_capsule`'s `0.14`-alpha white sheen and lifted hover icons accumulate across redraws into an ~90% opaque milky-white layer that hides SWCA Acrylic, preset `tint` colors, and clock legibility (symptoms: `redBand`/`blueBand` washout `R-B` shift ~38 instead of ~137, clock band color drifting toward `(236,230)` over 25 redraws, preset clicks appearing not to switch). With `Clear` in `open_island_session`, 30 forced redraws give `drift = 0.00` and preset cycling `0→1→2→0` returns to `rest` with `d_back ≈ 0.0`.
  - D2D drawing uses explicit `D2D1::PixelFormat(DXGI_FORMAT_B8G8R8A8_UNORM, D2D1_ALPHA_MODE_PREMULTIPLIED)` everywhere (default `UNKNOWN` fails silently). Never take the address of a temporary D2D helper struct (`-Waddress-of-temporary` is an error).
  - DWrite text format: `Segoe UI` (`DWRITE_FONT_WEIGHT_SEMI_BOLD`, size `size * m.s`, `NO_WRAP`, centered horizontally/vertically for clock, cached up to 24 entries in `text_format`). `Segoe UI Variable Text` failed to produce glyphs on this machine; `Segoe UI` rendered crisp text (588+ bright pixels in the clock band). Convert UTF-8 via `MultiByteToWideChar(CP_UTF8, ...)`.

- **Live sibling-window backdrop (`F-04` Live Glass)**:
  - `ICompositor3::CreateHostBackdropBrush` on this Windows 11 build samples the **desktop wallpaper**, not sibling application windows. `GlassEffect` (`D2D1Saturation` `CompositionEffectBrush`) over it does not change that limitation.
  - Production recipe that actually blurs sibling windows behind the glass: `user32!SetWindowCompositionAttribute` (SWCA, attribute `19`) with `AccentState = 4` (`ACCENT_ENABLE_ACRYLICBLURBEHIND`), `AccentFlags = 0` (non-zero flags paint 1px borders), `GradientColor` in `0xAABBGGRR` byte order (low byte = Red), plus `SetWindowRgn` on the main HWND.
  - Preset Acrylic base colors are defined in `apply_accent_preset()` (LiquidGlass dark `(alpha<<24)|(0x18<<16)|(0x12<<8)|0x0E` with alpha `0x78`, CalmGlass dark alpha `0xAA` cool slate `(R=0x22,G=0x26,B=0x2C)`, Blood dark alpha `0xA6` smoked ruby `(R=0x62,G=0x14,B=0x26)`, light variants similarly tuned). `tint` linear gradient + 1px specular rim + D2D top sheen are layered on top by Composition.

- **Idle CPU / message pump** (`win/input.cpp` `tb_wait_event`): wait with `MsgWaitForMultipleObjectsEx(0, nullptr, ms, QS_POSTMESSAGE | QS_TIMER | QS_PAINT | QS_MOUSEBUTTON | QS_MOUSEMOVE | QS_KEY, MWMO_INPUTAVAILABLE)`. Never include `QS_ALLINPUT` with `MWMO_INPUTAVAILABLE`: `QS_SENDMESSAGE`/`QS_RAWINPUT` stay set after a plain `PeekMessage` loop and spin the loop at 100% of one core (`3.59s` CPU per `3.0s` wall, breaking the `<0.05s` idle gate). With the narrow mask plus a `120ms` settled spring wait and `500ms` window-list refresh, idle CPU measured `0.000s` over `3.0s` wall.
- **String FFI error handling**: `std.ffi.CStr.from_str(s)` fails only with `std.Malformed`; write `catch { std.Malformed {} => c"" }` rather than `catch { _ => c"" }` so `blood lint --dead --entry tidebar.main.main` reports `0 lint findings` and exits `0`.

## 4. Hit-testing, click pass-through, single instance

- **Why `SetWindowRgn` is kept in addition to `WM_NCHITTEST`**:
  - PRD §5 mentions `WM_NCHITTEST -> HTTRANSPARENT` without `SetWindowRgn`. Cross-thread `WindowFromPoint` (and mouse clicks into the gap when another window owns the foreground) did not skip our `WS_POPUP` window without `WS_EX_TRANSPARENT`. `WM_NCHITTEST` returning `HTTRANSPARENT` alone caused `pass_through_gap` black-box tests to fail.
  - With `SetWindowRgn` set to the union of two `CreateRoundRectRgn` capsules (`apply_window_region`, rebuilt on layout/DPI change), `WindowFromPoint` cross-thread skips the gap and margins, DWM Acrylic is clipped strictly to the two rounded capsules (so shadows/gaps never show a rectangular blur halo), and `WM_NCHITTEST` additionally checks `tbinput::in_round_rect` per rounded corner. This tradeoff is recorded in `docs/verify/decisions.md` and PRD 变更记录.
  - Note: soft drop-shadow outside the `SetWindowRgn` rect is clipped by the kernel region. Hover feedback therefore animates **icon scale/lift and hover rim/tint brightness inside the capsule** rather than growing capsule `h` beyond its `SetWindowRgn` bounds (which would clip).
- **Per-user single-instance Mutex**: `Local\Tidebar.SingleInstance.<UserSID>` (SID string via `GetTokenInformation` + `ConvertSidToStringSidW`), released in `destroy_resources()`. Second instance exits non-zero before touching any window, preventing test scripts from messaging the wrong `TidebarGlassWnd`.
- `WM_APP + 0x51` (`0x8051`) triggers a clean island teardown/rebuild cycle (`cycle_islands_once`) used by the 200-cycle leak test. Verified GDI delta = 0, USER delta = 0.

## 5. Verification & oracle hygiene

- Main scripts:
  - `tools/verify-taskbar.py` — window grouping, elastic width, cross-thread pass-through, live sibling blur (`R-B` shift > 80 over red vs blue behind glass), left-click activate/minimize, wheel group cycle, middle-click new instance default and `--middle=close` mode, idle CPU (<0.05s/3s), clean `WM_CLOSE` exit 0.
  - `tools/tests/m0_gate.py` — orchestrates `blood test`, `check-license.py`, PE import parser, single-instance mutex check, 200 island rebuild leak test, 3 presets × (rest / hover) 6 screenshots into `docs/verify/m0/`, clock click preset cycling, and clock text pixel assertions. Writes `docs/verify/gate-runs.json` used by `tools/check-prd-coverage.py`.
  - `tools/check-prd-coverage.py` — asserts all 50 PRD IDs (`A-01`..`X-11`) appear exactly once in `docs/PRD-STATUS.md`, zero dangling `X-nn` cross-references in PRD, `已完成` IDs have existing test scripts + non-empty artifacts + `exit_code == 0` in the latest `M0` gate run.
- **Pixel oracle pitfalls**:
  - Never use a "median color of crop, count pixels > 28 away" test over a split red/blue backdrop — a color boundary crossing the crop creates hundreds of false-positive pixels. For white clock glyphs on dark frosted glass over saturated red/blue props, count **neutral bright pixels** (`r,g,b >= 180` and `max-min <= 36`) strictly inside the clock interior.
  - `ImageGrab.grab(bbox=(L - pad_px, ...))` uses physical pixel coordinates: keep `pad_px` outside `* scale` when converting back into DIP positions (`pad_px + int(round(dip * scale))`).
  - Run long Python gate scripts with `python -u` so logs flush promptly when observed via background jobs.
