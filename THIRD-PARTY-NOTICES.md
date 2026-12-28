# Third-Party Notices

Tidebar is licensed under the MIT License (see `LICENSE`). Tidebar links against Windows operating-system components at runtime and compiles in C++/WinRT header declarations. It does **not** vendor, statically link, or redistribute GPL-3.0 Smooth shell/platform code, blood-bar source code, or the Blood compiler/runtime sources.

## 1. Smooth — `compose` / `motion` design references (MIT OR Apache-2.0)

Tidebar's per-island visual tree decomposition (property-set expression bindings for rounded-rectangle geometry offset/size/corner radius, nine-grid soft shadow, tint and specular rim layers) was written independently in C++ informed by the architecture described for Smooth's `compose` crate. Tidebar's `src/motion.blood` (analytic interruptible springs, carrier stagger, two-layer icon motion, press glow, five-parameter glass growth) is an independent Blood-language reimplementation of the behaviour described in Smooth's `motion` crate and `compose` (`play.rs`). No Rust code is vendored or translated line-by-line.

Smooth's workspace is GPL-3.0-only, with `crates/motion`, `crates/shapes` and `crates/compose` dual-licensed **MIT OR Apache-2.0**; Smooth's `shell`, `platform`, and `core` crates are **GPL-3.0-only** and are **not** used in Tidebar (read as behaviour specifications only).

- Project: Smooth (`motion`, `shapes`, `compose` crates)
- Copyright (c) 2026 Smooth contributors
- License: MIT OR Apache-2.0
- Repository: `https://github.com/fursonek/smooth`

MIT License text:

```
Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

Apache License 2.0 (dual-license alternative for Smooth `compose`): full text at `https://www.apache.org/licenses/LICENSE-2.0`.

## 2. blood-bar (GPL-3.0-only — behaviour and UX benchmark only, no source code vendored)

blood-bar (`https://github.com/tuancookiez-hub/blood-bar`) is a GPL-3.0-only Blood-language dock/launcher project. It is referenced in `docs/PRD.md` and `docs/SMOOTH-PARITY.md` as a functional/UX benchmark only; Tidebar does not vendor, copy, or derive source code from it. Tidebar's implementation is written for its own `Windows.UI.Composition` multi-island architecture.

## 3. Blood programming language toolchain (MIT — build tool only)

Tidebar is built with the Blood compiler (`https://github.com/AnomalyDetector/Blood` / local `D:\Blood` toolchain):

- `LICENSE` in the Blood toolchain: MIT License, `Copyright (c) 2026 Anomaly`.
- Blood's own `THIRD-PARTY-NOTICES.md` (Unicode License v3, Apache-2.0 for notcurses/Wycheproof, BSD for Zstandard, MIT for libdeflate) applies to the Blood toolchain distribution itself, not vendored into Tidebar's source tree.

## 4. Microsoft C++/WinRT and Windows SDK (MIT for C++/WinRT headers; Windows SDK licenses for SDK headers/import libraries)

- C++/WinRT headers (`winrt/*.h`, SDK `cppwinrt/`): MIT License, `Copyright (c) Microsoft Corporation`.
- Windows SDK headers and system import libraries (`User32`, `Gdi32`, `DwmApi`, `Ole32`, `Shell32`, `Propsys`, `D3D11`, `DXGI`, `DComp`, `D2D1`, `DWrite`, `CoreMessaging`, `Advapi32`, `Kernel32`, `MSVCRT`/`UCRT` headers): used under the Microsoft Windows SDK license terms. Only Windows inbox DLLs are loaded at runtime; no MSVC runtime DLL (`VCRUNTIME140*.dll`, `MSVCP140*.dll`) is required or redistributed.
- LLVM / clang (`lld-link`, `libc`/`compiler-rt` static builtins where linked by the toolchain): Apache License v2.0 with LLVM Exception (`https://llvm.org/LICENSE.txt`).

## 5. Open-Meteo (planned optional weather module E-02 / X-10, offline-by-default)

Weather data, when the user explicitly enables online weather (default **off**), is sourced from Open-Meteo (`https://open-meteo.com/`), licensed under **CC BY 4.0** (`https://creativecommons.org/licenses/by/4.0/`). Attribution to Open-Meteo is shown alongside weather UI when enabled.
