# Tidebar

[![CI](https://github.com/TryWorld2026/tidebar/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/TryWorld2026/tidebar/actions/workflows/ci.yml)
[![Blood scan](https://github.com/TryWorld2026/tidebar/actions/workflows/blood-scan.yml/badge.svg?branch=main)](https://github.com/TryWorld2026/tidebar/actions/workflows/blood-scan.yml)
[![Release](https://img.shields.io/github/v/release/TryWorld2026/tidebar?include_prereleases&label=release)](https://github.com/TryWorld2026/tidebar/releases)
[![Written in Blood](https://img.shields.io/badge/written%20in-Blood%200.0.28-B3121F.svg)](https://github.com/anomalyco/blood)
[![Platform: Windows 11 x64](https://img.shields.io/badge/platform-Windows%2011%20x64-0078D6.svg)](#requirements)
[![License: GPL-3.0-only](https://img.shields.io/badge/license-GPL--3.0--only-blue.svg)](LICENSE)

**English** | [简体中文](README.zh-CN.md)

A Windows 11 taskbar and desktop shell written in [Blood](https://github.com/anomalyco/blood), ported from [Smooth](https://github.com/fursonek/smooth).

Tidebar (`0.3.0`, pre-release) recreates Smooth's native desktop shell on Windows 11 in Blood, with native Win32, Direct2D/DirectWrite, DWM thumbnail and WinRT bridges. The Blood toolchain is pinned to `0.0.28` in [`package.blood`](package.blood), and upstream Smooth is pinned to commit `1f8b2cc07c88b0a524974bae6487ce537c1d9786` (see [`UPSTREAM`](UPSTREAM) and [`NOTICE.md`](NOTICE.md)).

![Tidebar dock rendered offscreen](docs/screenshots/bar.png)

> [!IMPORTANT]
> **Tidebar is an unfinished port and depends on pre-alpha Blood (`0.0.x`).** It is not a 1:1 feature- or pixel-complete replacement for Smooth yet. By default Tidebar coexists with the Windows taskbar; replacing/hiding Explorer's taskbar requires explicitly enabling shell takeover in settings. Test new builds with `--try` and a temporary `TIDEBAR_HOME` first.

## Screenshots

Rendered directly by Tidebar's offscreen `--render` mode (no desktop window opened):

| Home | Start menu |
| --- | --- |
| ![Home panel](docs/screenshots/home.png) | ![Start menu](docs/screenshots/start.png) |
| **Quick settings** | **Window switcher** |
| ![Quick settings](docs/screenshots/quick.png) | ![Window switcher](docs/screenshots/switcher.png) |

## Port status

[`PORT.md`](PORT.md) tracks all 139 non-`film` `.rs` modules from upstream Smooth (`crates/`):

| Status | Ported (logic + tests) | Partial | Not wired | Total |
|---|---|---|---|---|
| Files | 15 | 95 | 29 | 139 |

"Ported" in the matrix means the pure-logic behavior and test vectors are covered in Blood with tests; it does **not** mean the whole upstream feature is wired into the production desktop UI or pixel-identical. Check `PORT.md` for per-module details.

Known boundaries verified in the source:

- **Shell taskbar & tray proxy**: does not proxy the full `Shell_TrayWnd` message flow. The tray panel enumerates icons via UI Automation with generic glyphs and names rather than real icon bitmaps, badges or push updates. The system Start menu and Tidebar Start coexist; upstream's `Theirs` compensation state machine is not wired.
- **Pins & tiles**: Tidebar keeps its own taskbar pins (`taskbar.json`, max 6) and Start tiles/folders (`favorites.json`); it does not sync with Windows system taskbar pins or Start layout. Start tile context menus have no rename input yet, and app uninstall opens the system app list rather than running the uninstaller directly.
- **Update flow**: clicking "check for updates" queries the latest formal GitHub Release and opens the project Release page only after confirmation. It does not download binaries or self-replace; the replacement/handoff logic in `src/update_flow.blood` and `src/install_flow.blood` is not wired into the UI auto-update path.
- **Media motion**: the media capsule draws cover art and static local lyric lines (or title/artist), without upstream's live `Wave` / `Marquee` / `Verse` composition components wired into the drawing layer.
- **Clipboard, notifications & devices**: clipboard history stays in memory and is off by default. Windows notification reading lacks action-button callbacks, protocol activation and a persistent push session. Bluetooth row clicks open system settings; Wi-Fi reads cached profiles/known networks rather than full raw scans; privacy indicators poll on a timer.

## Download

Pre-built test packages are published on [GitHub Releases](https://github.com/TryWorld2026/tidebar/releases) (currently pre-release `v0.3.0-test.1`, with CI-generated releases on version tags):

- Download `Tidebar-<version>-Windows-x64.zip` and extract it to a folder.
- **Current builds are not Authenticode-signed**: Windows SmartScreen may show "Windows protected your PC". Verify the archive against the release's `SHA256SUMS.txt` first, then choose "More info" → "Run anyway" if you trust the checksum.

```powershell
# Verify a downloaded zip against the SHA256SUMS.txt from the same release
Get-FileHash .\Tidebar-0.3.0-Windows-x64.zip -Algorithm SHA256
```

First launch with an isolated, non-takeover trial directory (PowerShell):

```powershell
$env:TIDEBAR_HOME = Join-Path $env:TEMP ('tidebar-try-' + [guid]::NewGuid().ToString('N'))
.\Tidebar.exe --try --no-media
# Afterwards, close Tidebar and delete the temporary folder if you no longer need it:
# Remove-Item -LiteralPath $env:TIDEBAR_HOME -Recurse -Force
```

## Features

Defaults come from `src/prefs.blood` and `src/sources.blood`; many capabilities are off by default until you enable them.

- **Taskbar & islands**: top/bottom/left/right edges and vertical bars, floating panels, three auto-hide modes, multi-monitor bars (on by default), drag-to-reorder islands, hover icon magnification and live DWM window previews (on by default), own pinned items merged with running windows, jump lists, optional Show Desktop and AI / GitHub / wallpaper status islands (all off by default), touch long-press and inertial scrolling.
- **Start & search**: fuzzy and typo-tolerant app search with alternate keyboard layout retry, whitelisted system settings and System32 tools, calculator, time/date math, web bangs and URL recognition, local file search (on by default via Everything IPC when available, Windows Search index and common folders fallback), initial-letter jump, Program folder browsing, and a 6-column pinned tile grid with drag-to-group folders and full keyboard navigation. Recent-files and habit weighting are opt-in (off by default).
- **Quick settings**: Wi-Fi and Bluetooth radio toggles, brightness/volume sliders, output device selection and per-app volume, microphone mute with restore, night light and light/dark theme, screenshot shortcut, color-picker hex copy, lock and power options, plus network, sound, power and Bluetooth detail panels.
- **Clipboard history** (opt-in, off by default): up to 30 in-memory text, file or image items; filter tabs (All / Images / Text / Files), search, pin and clear-unpinned, copy or write-back with optional paste, safe-link confirmation and QR preview, local Windows OCR on image items, and drag-out copy. Never persisted to disk.
- **Home, calendar, todos, reminders & weather**: month/week calendar, local todos and events, local or HTTPS/Webcal ICS import with meeting links, timers and lead-time reminders; configurable Open-Meteo weather/air quality and GitHub contribution graph (network fetches only happen once you fill in a city or username).
- **Media & lyrics**: multi-player enumeration and switching, transport controls and seek, master volume, cover art, local `.lrc` file loading with highlighted scrolling lyrics, and optional online LRCLIB lookup (off by default; local `.lrc` takes priority).
- **Window switcher & virtual desktops**: DWM live-thumbnail grid with title filtering, arrow/Tab/number/Enter navigation, virtual desktop list/switch/create/close and Task View entry.
- **Performance & processes**: CPU, memory, disk, GPU load/VRAM and network throughput sampling, process list and detail rings/graphs.
- **Tray icon panel**: UIA-based enumeration of visible and overflow notification-area icons with left/right invocation and snapshot reuse.
- **Network, VPN & mobile hotspot**: known Wi-Fi profile connect/disconnect, hotspot status/toggle, saved VPN connect/disconnect via WinRT management APIs.
- **OCR & QR codes**: on-device Windows OCR on clipboard image items (result returned to stash) and QR generation for validated clipboard links.
- **Privacy indicators** (opt-in, off by default): camera, microphone and screen-share in-use icons on the bar, Quick footer mic indicator, and detail panel listing processes using devices with jump to system privacy settings.
- **16 UI languages**: `en`, `cs`, `de`, `es`, `fr`, `it`, `hu`, `pl`, `pt`, `vi`, `tr`, `ru`, `ja`, `zh-cn`, `zh-tw`, `ko` (embedded from `src/i18n_data.blood`).

## Privacy and network defaults

- **Taskbar takeover & autostart are opt-in**: Tidebar does not write a Run registry key at startup. Login startup (`HKCU\Software\Microsoft\Windows\CurrentVersion\Run` value `Tidebar.Blood`, plus `StartupApproved` sync) is only changed when you toggle "start at login" (`src/startup.blood`), and is suppressed in `--try`.
- **Network requests are minimal**: `city`, `github` and `calendar` default to empty strings (`src/sources.blood`), and weather, GitHub contribution and ICS requests are only made when the corresponding field is non-empty. `src/web.blood` only requests `https://` URLs and rejects URLs containing user credentials (`@`). LRCLIB is queried only if online lyrics are enabled; update checks never contact the network on their own (`src/update.blood`).
- **AI data sources require explicit selection**: AI usage and agent session reads only touch file, folder or SQLite paths you explicitly select in the usage panel; `agent_paths` defaults to empty and session reminders default to off (`src/sources.blood`). Account credential files are not read. External Claude / Codex quota prompts run only when you click their button, have a 10-minute cooldown, and are disabled (`allow_run = false`) in `--try` or `--notice-test` (`src/ask_wire.blood`).
- **Clipboard is memory-only**: clipboard history is capped at 30 items within an image byte budget, is cleared on exit or when the toggle is switched off, and is never written to disk. `skip_secrets` filters likely secret-shaped text by default, though it cannot replace discretion when enabling the stash.
- **Settings import/export**: portable export (`Prefs.portable`) strips machine-local flags (timers, takeover, hotkeys, download alerts, notifications, clipboard, habit learning, simulated paste, recent files); import (`Prefs.imported`) preserves this machine's security-sensitive switches and current timers (`src/prefs.blood`).

## Build from source

Compiled artifacts are not committed (`/build/`, `/dist/`, `/outputs/` are git-ignored). Build it yourself on Windows 11 or download from [Releases](https://github.com/TryWorld2026/tidebar/releases).

### Requirements

- Windows 11 x64 with an interactive desktop session (for running the shell and desktop tests).
- **Blood `0.0.28`** toolchain on `PATH` (pinned via `toolchain: "0.0.28"` in [`package.blood`](package.blood); see [Blood install instructions](https://github.com/anomalyco/blood#install)). On Windows, native builds need Clang 16+, `lld-link` and MSVC/Windows SDK headers per Blood's Windows bootstrap docs.
- LLVM tools **`llvm-objcopy`** (converts PE subsystem to Windows GUI) and **`llvm-rc`** (compiles icon, manifest and version resources) on `PATH` — normally `C:\Program Files\LLVM\bin`.
- Python 3 with NumPy and Pillow (`python -m pip install -r requirements-dev.txt`) for `tools/smoke.py`, `tools/reference.py` and the reference unit tests.

### Build

In PowerShell from the repository root:

```powershell
python -m pip install -r requirements-dev.txt
powershell -NoProfile -ExecutionPolicy Bypass -File tools/build.ps1
```

[`tools/build.ps1`](tools/build.ps1) runs these steps:

1. `blood --db build/blood-db build --release -o build/Tidebar-console.exe` (release build).
2. `llvm-objcopy --subsystem=windows` to convert to a Windows GUI executable, verifying PE subsystem field `2`.
3. Copies to `dist/Tidebar.exe` and calls [`tools/embed-resources.ps1`](tools/embed-resources.ps1), which reads the version from `package.blood` and embeds [`res/smooth.ico`](res/smooth.ico), a versioned [`res/tidebar.manifest`](res/tidebar.manifest) and version info with `llvm-rc` + Win32 `UpdateResource`, followed by a read-only resource self-check.
4. Copies `LICENSE`, `LICENSE-Smooth-MIT`, `NOTICE.md` and `UPSTREAM` into `dist/`.

The result is `dist/Tidebar.exe` (Windows GUI subsystem; the manifest requests `asInvoker`, PerMonitorV2 DPI awareness and `longPathAware`). To re-embed resources after editing only resources or manifest metadata, run `powershell -NoProfile -ExecutionPolicy Bypass -File tools/embed-resources.ps1 -ExePath dist/Tidebar.exe`.

## Running and CLI

### Data directory and single instance

- Default data directory: `%LOCALAPPDATA%\Tidebar-Blood` (falls back to `./Tidebar-Blood` in the current directory if `LOCALAPPDATA` is unset). Override with environment variable `TIDEBAR_HOME` (`src/main.blood:30-31`).
- Data files include `settings.json` (preferences), `agenda.json` (events/todos), `favorites.json` (Start tiles), `taskbar.json` (own taskbar pins) and `sources.json` (weather city, GitHub user, ICS feeds, local AI source paths), plus `habits.json` when habit tracking is enabled.
- Single-instance mutex: `Local\Tidebar.Blood.Overlay` (shared across `TIDEBAR_HOME` values, `src/instance.blood:44`). Launching a second copy forwards the request to the running window and exits: panel flags open that panel; no panel flag opens Settings; `--quit` tells the running instance to exit. Close existing instances before testing a new build or `--try`.
- On first normal launch (not `--try` / `--notice-test`, and no existing `settings.json`) a three-step welcome wizard opens (`src/welcome.blood`).

### Trial mode `--try` — what it does and does not isolate

Example: `.\dist\Tidebar.exe --try --no-media`

`--try` sets `trial = true` (`src/main.blood:77`) and disables:
- taskbar takeover (even if `settings.json` has `takeover = true`, and blocks enabling it while running),
- global keyboard hooks (`src/shortcuts.blood:93`),
- login-startup toggling (`src/main.blood:1442`),
- automatic first-run welcome wizard and its completion write (`src/main.blood:662,1542`),
- startup restore of saved AI source scans (`src/main.blood:721`) and online lyrics fetches (`src/main.blood:271`, `hands_off`),
- taskbar, hotkey, login-startup and wallpaper toggles in Settings/Welcome (`src/settings.blood:155,186-188`, `src/welcome.blood:56-58`).

It is **not a full disposable sandbox**: it still reads the active data directory and **still saves changes you explicitly make** (`settings.json` is only excluded for `notice_test`), as well as `taskbar.json`, `favorites.json`, `agenda.json` and `sources.json` when you edit them. Point `TIDEBAR_HOME` at a fresh temporary folder and delete it afterwards if you want zero writes to real data.

### Selected CLI flags

All flags below are implemented in `src/main.blood`, `src/instance.blood`, `src/shellbar.blood` and `src/render.blood`. For the full parameter-by-parameter code-reference table (in Chinese), see [README.zh-CN.md](README.zh-CN.md#cli-参数清单).

| Flag | Behavior |
|---|---|
| `--version` | Prints `Tidebar 0.3.0` (stdout first, stderr fallback) and exits `0` (exit `1` only if both writes fail). Takes precedence over `--help`. |
| `--help`, `-h`, `/?` | Prints usage and exits `0`. `-h` / `/?` recognized as first argument. |
| `--try` | Non-takeover trial mode (see above; still writes deliberate preference edits to the active data directory). |
| `--no-media` | Disables media display/control for this run only. |
| `--no-anim` | Forces reduced motion / instant expand-collapse for this run. |
| `--light` | Forces light appearance for this run. |
| `--diagnostics` | Writes one `Ready <width>x<height> DPI <DPI>` line to stderr once the window is ready. |
| `--notice-test` | Shows local demo notification card and 20-second countdown capsule without notification permission; implies trial mode and skips `settings.json` saving. Best used as `--try --notice-test`. |
| `--quit` | Sends `WM_CLOSE` to a running instance and waits up to 10 s for exit; returns immediately if none is running. |
| 21 panel flags | `--home`, `--start`, `--quick`, `--switcher`, `--clips`, `--settings`, `--audio`, `--power`, `--tray`, `--tools`, `--weather`, `--github`, `--network`, `--bluetooth`, `--players`, `--desks`, `--layouts`, `--performance`, `--welcome`, `--privacy`, `--usage` — open the given panel directly (or forward to the running instance). Fixed internal priority if multiple are passed. |
| `--restore` (first arg) | Restores the Explorer taskbar from recovery records in the active data directory and exits `0`. If you customized `TIDEBAR_HOME` while running takeover, set the same `TIDEBAR_HOME` when restoring. |
| `--guard <pid>` / `--watch <pid>` | Internal arguments (first position) used by takeover to watch a non-zero PID and restore the taskbar when it exits; returns `2` on invalid PID. Normally spawned automatically. |
| `--render ...` (first arg) | Renders offscreen fixture views to PNG without creating a desktop window or reading settings/clipboard. See below. |

### Offscreen rendering (`--render`)

`--render` must be the first argument and does not open a desktop window. Output paths should be relative paths or valid Windows paths inside an existing directory.

```powershell
# Static view: <view> <out.png> [light] [12h] [scale=1.5] [accent=#7aa2f7] [framed]
New-Item -ItemType Directory -Force -Path build/shots | Out-Null
.\dist\Tidebar.exe --render bar build/shots/bar.png framed
.\dist\Tidebar.exe --render home build/shots/home-light.png light scale=1.5 accent=#7aa2f7 framed
.\dist\Tidebar.exe --render quick build/shots/quick-zh.png zh-cn framed
```

- Static views (when `<view>` omitted defaults to `bar`; `<out.png>` defaults to `out.png`): `bar`, `home`, `player`, `todos`, `month`, `quick`, `start`, `search`, `calc`, `letters`, `clips`, `menu`, `menu-bar`, `tools`, `welcome0`/`welcome1`/`welcome2` (`welcome` = `welcome0`), `settings` and its `settings-*` tabs (`look`, `bar`, `home`, `layout`, `system`, `feeds`, `search`, `about`), `widget-cpu` (`performance` alias), `widget-memory`, `widget-disk`, `privacy`, `usage`, `network` (`wifi` alias), `bluetooth`, `desks`, `layouts`, `switcher`.
- Notification previews: `notice` (card + capsule on wallpaper), `notice-card`, `notice-pill` (also accept `light`, `scale=`, `accent=` and language codes).
- Modifiers: default dark, 24-hour clock, `scale=1.0` (valid `0.25..4.0`); `light`, `12h`, `scale=`, `accent=#RRGGBB`. Bare language codes (`en`, `zh-cn`, etc.) or `lang=<code>` set the UI language of the render (default `zh-cn`); `framed` or a bare language code enables the wallpaper+glass composite background. Non-framed `bar` also supports `bar-islands` or `bar-islands=ai,github,wallpaper`.
- Layer batch export: `.\dist\Tidebar.exe --render layers <output-dir> <part...> [light] [12h] [scale=1.5] [accent=#...]` writes transparent PNGs plus `layers.json`. Parts include `bar` (default with 3 extra islands), `bar:legacy` / `bar:none`, `bar:all`, `bar:ai,github`, `pill-volume:<0..1>`, `pill-timer:<sec>`, `search:<keyword>`, `switcher:<index>` and static view names. Filtered runs skip tokens containing `=` and bare language codes.

## Testing

All commands run from the repository root. CI (`.github/workflows/ci.yml`) runs `blood check --frozen`, both test engines, offline Python self-tests, `tools/build.ps1` and `--render` smoke checks on `windows-latest` for every pull request.

### Blood unit & module tests

Tests live in `src/*_tests.blood` (auto-discovered) plus inline `test` blocks. Run both engines before submitting:

```powershell
blood check --frozen
blood --all-errors test
blood --all-errors test --engine native
```

### Offline Python checks

Require NumPy and Pillow from `requirements-dev.txt`. Neither opens a window or launches `Tidebar.exe`:

```powershell
python -X utf8 tools/smoke.py --self-test
python -X utf8 -m unittest discover -s tools -p test_reference.py
```

### Interactive desktop checks (local machines only)

`tools/smoke.py` (desktop mode) and `tools/bench.py` require a real interactive Windows desktop; `smoke.py` and `reference.py` import `PIL`.

```powershell
# Desktop UIA / pixel smoke on an isolated stripe backdrop (refuses to run if a Tidebar instance exists)
python -X utf8 tools/smoke.py --exe dist/Tidebar.exe --out outputs/smoke
```

- `smoke.py` launches only the binary you pass with `--try --diagnostics --no-media`, a synthetic `USERNAME` and a fresh temporary `TIDEBAR_HOME`, restricts screenshots to its backdrop client area, and sends `WM_CLOSE` only to its own child window at the end. Exits `2` during preflight if `Tidebar.Blood.Overlay` already exists.
- Offscreen pixel/layer comparison against upstream Smooth via [`tools/reference.py`](tools/reference.py) (uses `--render` only, no desktop mode or network):

```powershell
# 1. Export baseline (add --smoke for the 6-scene quick subset; full default is 144 cases)
python -X utf8 tools/reference.py export --exe C:\path\to\Smooth.exe --out build/reference --smoke

# 2. Compare candidate binary
python -X utf8 tools/reference.py compare --reference build/reference --candidate-exe dist/Tidebar.exe --out build/compare --smoke
```

- Real-machine resource/startup benchmark via [`tools/bench.py`](tools/bench.py):

```powershell
python -X utf8 tools/bench.py --exe dist/Tidebar.exe --smooth C:\path\to\Smooth.exe --rounds 3 --out outputs/bench.json
```

`bench.py` measures startup readiness, idle CPU, working set and exit time in `--try` mode with temporary `TIDEBAR_HOME`s, then closes via `--quit`. Ensure no Tidebar or Smooth instance is running beforehand, and do not run builds or heavy jobs in parallel. Results describe only your machine's sample run and are not a basis for fixed speedup claims.

## Repository layout

- [`package.blood`](package.blood): Blood package definition (`name: "tidebar"`, `version: "0.3.0"`, `toolchain: "0.0.28"`, `entry: "tidebar.main.main"`), Win32/WinRT/D2D/COM/SQLite FFI symbol list and link libraries. [`package.lock`](package.lock) records zero external package dependencies.
- [`blood-resource.json`](blood-resource.json): machine-readable [Blood Resource Manifest](https://github.com/hashgraph-online/awesome-blood) describing the project for Blood catalogs and registries.
- `src/*.blood`: feature modules in namespace `tidebar.<module>` (or main namespace UI modules). `src/*_tests.blood` are auto-discovered module tests.
- `res/`: 16 language source tables (`res/lang/*.txt`, packed into `src/i18n_data.blood` by [`tools/pack_languages.py`](tools/pack_languages.py)), `res/smooth.ico` and `res/tidebar.manifest`.
- `tools/`: build/resource scripts (`build.ps1`, `embed-resources.ps1`, `pack_languages.py`) and verification scripts (`smoke.py`, `reference.py`, `bench.py`, `test_reference.py`).
- `.github/workflows/`: `ci.yml` (Windows build, dual-engine tests, portable zip + `SHA256SUMS.txt`, tag releases) and `blood-scan.yml` (HOL `blood-scanner` static security checks and HOL reporting).
- [`PORT.md`](PORT.md), [`UPSTREAM`](UPSTREAM), [`NOTICE.md`](NOTICE.md), [`LICENSE`](LICENSE), [`LICENSE-Smooth-MIT`](LICENSE-Smooth-MIT): port matrix, pinned upstream revision, attribution and license texts.
- Docs & governance: [`CONTRIBUTING.md`](CONTRIBUTING.md), [`SECURITY.md`](SECURITY.md), [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md), [`CHANGELOG.md`](CHANGELOG.md).

## Built with Blood

Tidebar is written in [Blood](https://github.com/anomalyco/blood) ([blood-lang.org](https://blood-lang.org)), Anomaly's pre-alpha memory-safe language with typed effects and native compilation. The repository is tagged with the GitHub topics `blood` and `blood-lang`, pins `toolchain: "0.0.28"` in `package.blood`, and runs [`blood-scanner`](https://github.com/hashgraph-online/blood-scanner) on every push and PR.

Blood is early pre-alpha and its APIs and crypto/TLS packages are not production-audited; this project uses only its own local/FFI bridges and `std` facilities rather than third-party TLS dependencies. Tidebar is a community port and is not an official Blood or Anomaly project.

## Contributing & security

- Contributions are welcome — see [`CONTRIBUTING.md`](CONTRIBUTING.md) and our [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md).
- Report bugs and feature requests through [GitHub Issues](https://github.com/TryWorld2026/tidebar/issues) using the provided forms.
- **Report security vulnerabilities privately** through [GitHub Security Advisories](https://github.com/TryWorld2026/tidebar/security/advisories/new), following [`SECURITY.md`](SECURITY.md). Never disclose shell-takeover recovery or data-leak vulnerabilities in public issues.

## License & acknowledgements

- Tidebar and the Smooth core port are distributed under **GPL-3.0-only**; see [`LICENSE`](LICENSE) and [`NOTICE.md`](NOTICE.md).
- Smooth's `motion`, `shapes` and `compose` components are available under MIT OR Apache-2.0; their MIT notice is reproduced in [`LICENSE-Smooth-MIT`](LICENSE-Smooth-MIT) (`Copyright (c) 2026 Smooth contributors`).
- Application icon [`res/smooth.ico`](res/smooth.ico) is reused byte-for-byte from upstream Smooth and treated as GPL-3.0-only artwork (see the header comment of [`tools/embed-resources.ps1`](tools/embed-resources.ps1)).
- Upstream project: [Smooth by fursonek and contributors](https://github.com/fursonek/smooth), pinned at commit `1f8b2cc07c88b0a524974bae6487ce537c1d9786` (Smooth `0.6.1`).
