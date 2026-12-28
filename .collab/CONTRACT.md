# Alt+Tab Switcher (B-04 / D-01 / X-07) — shared contract (pi <-> omp)

Goal: Smooth-parity Alt+Tab live-thumbnail window switcher, built on Tidebar's existing
single main HWND + WinRT Composition glass + D2D surfaces + DWM thumbnail host.

## Architecture (decided)
- Overlay reuses the MAIN Tidebar HWND in a new "overlay mode" (`tb_set_overlay`): window is
  moved/resized to a centered overlay on the monitor work area, bar surfaces hidden, surface 12
  hosts the whole switcher glass panel. No new HWND, no new C++ TU.
- DWM live thumbnails registered on the main HWND for arbitrary window HWNDs (`tb_sw_thumb`).
- Window enumeration + activation/close/icons live in win/win_enum.cpp.
- Keyboard events: win/hotkeys.cpp hook emits Alt+Tab (kind 3), Alt release (kind 7),
  switcher keydown while open (kind 8, vk + mods). Hook swallows Alt+Tab / Alt release / keys.
- Blood: `src/switcher.blood` = pure model + tests (omp). `src/switcher_bridge.blood` = FFI
  declarations (omp). `src/main.blood` owns overlay loop + drawing + integration (pi).

## FFI (exact names/signatures; service `tidebar.bridge_sw.Native`)

```
extern service Native {
    fn set_overlay(w: f32, h: f32, on: i32) = "tb_set_overlay";
    fn scan() -> i32 = "tb_sw_scan";              // rescan windows, returns count (0..=16)
    fn hwnd(i: i32) -> u64 = "tb_sw_hwnd";        // raw HWND for entry i, 0 if invalid
    fn title_text(i: i32, mut out: [u8]) -> i32 = "tb_sw_title_text"; // UTF-8 bytes written
    fn icon(i: i32, cx: f32, cy: f32, size: f32) = "tb_sw_icon";
    fn activate(i: i32) -> i32 = "tb_sw_activate"; // restore + foreground, 1 ok
    fn close_win(i: i32) -> i32 = "tb_sw_close";   // post close to entry i
    fn remove(i: i32) -> i32 = "tb_sw_remove";     // drop entry i from C++ list, returns new count
    fn thumb(slot: i32, hwnd_addr: u64, x: f32, y: f32, w: f32, h: f32) -> i32 = "tb_sw_thumb";
    fn clear_thumbs() = "tb_sw_clear";
}
```
`mut out: [u8]` expands to `(uint8_t* out, size_t cap)` in C. Coordinates are window DIPs.

Hotkey event kinds (16-byte records, existing `tidebar.hotkeys.HotkeyEvent`):
- 3 = Alt+Tab / Shift+Alt+Tab (flags bit0 = shift)
- 7 = Alt fully released (commit)
- 8 = keydown while switcher open: vk = VK_*, flags = MOD_* (1 shift, 2 ctrl, 4 alt)
- 6 = Esc (existing observer)

## src/switcher.blood — pure model API (pi will call exactly these)

```
namespace tidebar.switcher

pub const MAX_CARDS: i32 = 16

@derive(Copy) pub struct Rect { x: f32, y: f32, w: f32, h: f32 }

@derive(Copy) pub struct Layout {
    w: f32, h: f32,        // overlay size DIP
    pad: f32, header_h: f32,
    cols: i32, rows: i32,
    card_w: f32, card_h: f32, gap: f32,
    thumb_h: f32, title_h: f32, radius: f32,
}

pub fn layout_for(n: i32, screen_w: f32, screen_h: f32) -> Layout
pub fn card_rect(l: Layout, i: i32) -> Rect
pub fn thumb_rect(l: Layout, i: i32) -> Rect
pub fn title_rect(l: Layout, i: i32) -> Rect
pub fn close_cx(l: Layout, i: i32) -> f32
pub fn close_cy(l: Layout, i: i32) -> f32
pub fn hit_card(l: Layout, n: i32, x: f32, y: f32) -> i32
pub fn hit_close(l: Layout, n: i32, x: f32, y: f32) -> i32

pub fn initial_sel(n: i32) -> i32
pub fn step(sel: i32, delta: i32, n: i32) -> i32
pub fn grid_move(sel: i32, dx: i32, dy: i32, cols: i32, n: i32) -> i32
pub fn jump_digit(sel: i32, digit: i32, n: i32) -> i32
pub fn clamp_sel(sel: i32, n: i32) -> i32

pub fn lower_ascii(s: str) -> str
pub fn matches(title: str, query: str) -> bool
pub fn filter_indices(titles: Vec<str>, query: str) -> Vec<i32>
pub fn push_filter(q: str, cp: u32) -> str
pub fn drop_filter(q: str) -> str
```

Layout rules:
- Overlay <= 78% of screen_w x screen_h; n<=0 behaves like 1.
- cols = ceil(sqrt(n)) clamped 1..4; rows = ceil(n/cols); cards row-major.
- Thumb area ~16:10; title row below thumb (~30 DIP). Cards as large as possible within budget.
- card_rect/thumb_rect/title_rect all inside overlay bounds; grid cells non-overlapping.
- hit_close: circular/rect target radius >= 10 DIP around (close_cx, close_cy); hit_card covers card.
- selection: initial_sel = 1 if n>=2 else 0; step wraps; grid_move moves by dx/dy over cols with
  clamping (not wrapping vertically; horizontal wrap optional — document in test); jump_digit
  digit 1..9 -> digit-1 if < n else sel; clamp_sel returns 0 when n<=0.
- filter: case-insensitive ASCII substring; empty query matches all; filter_indices returns
  indices in original order; push_filter appends printable ASCII 32..126 (cp), ignores rest;
  drop_filter removes last byte if non-empty.

Deliverable (omp, in worktree E:/CodingXM/Tidebar-omp, branch feat/omp-switcher-model):
1. src/switcher.blood with the API above + `test "..."` blocks covering layout/hit/nav/filter.
2. src/switcher_bridge.blood with the extern service declarations above.
3. Run `blood test -k switcher` and `blood check` (or `blood test`) and report results.
Do NOT edit main.blood, win/*, package.blood, bridge.blood. Report the exact final API if any
signature had to differ, plus test counts.
