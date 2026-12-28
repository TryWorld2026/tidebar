# omp report — switcher pure model + FFI (PRD B-04 / D-01 / X-07)

## Files changed (new only; no existing files touched)
- `src/switcher.blood` — `namespace tidebar.switcher`, pure model + 6 tests.
- `src/switcher_bridge.blood` — `namespace tidebar.bridge_sw`, `extern service Native { ... }`.

## Verification
- `blood test -k switcher`: executed=6 passed=6 failed=0 (native).
- `blood check`: `ok: check` (whole repo green, no unused-pub complaints).

## Contract deviations
None. Every name/signature matches CONTRACT.md exactly. Extra public constants:
`MAX_CARDS = 16`, `CLOSE_R = 14.0`.

## Model details for integration (main.blood)
- **Layout**: `layout_for(n, sw, sh)` caps n to 1..16. Chrome scales with
  `k = clamp(min(sw/1280, sh/720), 0.2, 1.0)`: pad=16k, header_h=36k, gap=12k,
  title_h=30k, radius=12k, inner card pad=8k. Overlay `w,h` = grid + 2*pad (+header_h on h),
  always <= 78% of screen. Grid is top-left anchored at `(0,0)` of overlay; cards start at
  `(pad, pad + header_h)`; overlay is exactly `w x h`, so center the window on the work area
  and `set_overlay(l.w, l.h, 1)`.
- **Rect coords**: window DIPs relative to overlay origin; `card_rect` row-major
  (`col = i % cols`, `row = i / cols`), returns zero rect for out-of-grid indices.
  `thumb_rect` = card inset by inner pad on left/right/top with 16:10 (`w/h = 1.6`)
  `thumb_h`; `title_rect` = below thumb, height `title_h`, same left/right insets.
  Inner pad is recoverable as `card_h - thumb_h - title_h` (not a Layout field).
- **Close button**: center at `(card right - inset, card top + inset)`,
  `inset = max(14, radius + 4)` (=14 at k<=~0.83), hit radius `CLOSE_R = 14.0` DIP (>=10).
  Circle stays inside the card. **Test `hit_close` before `hit_card`** — the close target is
  inside the card so `hit_card` also returns that index at the close center.
- **hit_card/hit_close**: return card index or -1; ignore entries >= n; n clamped to 16.
- **Selection**: `initial_sel(n) = 1` if n>=2 else 0. `step` wraps both directions.
  `grid_move(sel, dx, dy, cols, n)`: dx wraps **inside the current row** (last partial row
  wraps by its own length; cols<1 treated as 1); dy clamps at top/bottom rows (no vertical
  wrap); a column missing on the last row clamps to `n-1`. `jump_digit(sel, digit, n)`:
  digit 1..9 -> digit-1 if < n else sel; out-of-range digits keep sel; n<=0 -> 0.
  `clamp_sel(sel, n)` -> 0 when n<=0 else clamp to [0, n-1].
- **Filter**: `lower_ascii` folds ASCII A-Z only, all other bytes pass through (CJK safe).
  `matches` is ASCII-case-insensitive substring; empty query matches all.
  `filter_indices(titles, query)` returns original-order indices.
  `push_filter(q, cp)` appends only cp in 32..126, ignores others. `drop_filter(q)` removes
  the last **byte** (backspace on a multibyte char drops one UTF-8 byte — same as contract;
  callers may prefer codepoint-aware deletion if needed).
- **FFI**: service `tidebar.bridge_sw.Native`; call as `tidebar.bridge_sw.Native.scan()` etc.
  Coordinates passed to `icon` / `thumb` are the overlay-local DIP rects from the model.
