You are omp, working in the git worktree E:/CodingXM/Tidebar-omp (branch feat/omp-switcher-model) of Tidebar, a Blood-language Windows 11 glass dock shell. You are pairing with pi, who is implementing the C++ host + main.blood integration for the Alt+Tab live-thumbnail switcher (PRD B-04 / D-01 / X-07) in E:/CodingXM/Tidebar.

Read first (in this order):
1. E:/CodingXM/Tidebar/.collab/CONTRACT.md — the exact shared contract. Follow every name and signature exactly; if something is truly impossible in Blood, report the minimal deviation in your final message.
2. src/hotkeys.blood (existing pure tests style; TabCycle already models open/advance/select/remove/commit/cancel — you may reuse/ignore it, but do not edit it)
3. src/layout.blood bottom tests and src/draw.blood for Blood idioms (no `let mut`, `loop` via while, `@derive(Copy)`, etc.)
4. blood skill guidance: run `blood test -k switcher` and `blood check` from this worktree; no `pub` dead code (pub items are fine if used by tests? follow existing modules: pub fns are used by main/tests).

Your deliverables (only these two new files, plus optional test-only additions inside them):
A. src/switcher.blood — namespace tidebar.switcher, pure model exactly per CONTRACT.md: Rect, Layout, layout_for, card_rect, thumb_rect, title_rect, close_cx, close_cy, hit_card, hit_close, initial_sel, step, grid_move, jump_digit, clamp_sel, lower_ascii, matches, filter_indices, push_filter, drop_filter. Add thorough `test "switcher ..."` blocks at the bottom (layout bounds for n=1,2,3,4,5,9,16 and small/large screens; non-overlap; hit tests incl. close button; selection wrap/grid/digits; filter case-insensitivity, CJK passthrough, push/drop).
B. src/switcher_bridge.blood — namespace tidebar.bridge_sw, `extern service Native { ... }` declarations exactly per CONTRACT.md.

Constraints:
- Do NOT edit any existing file. Do NOT edit src/main.blood, win/*, package.blood, src/bridge.blood, src/hotkeys.blood.
- Blood 0.0.25 rules: `let` is reassignable; `mut` params for mutation; `Vec<T>` is prelude; `str` concatenation via push; `while` loops; tests are top-level `test "name" { ... }`; no trailing semicolons; `//` comments only.
- Run `blood test -k switcher` (must pass), then `blood check` (whole repo must stay green; note: if check complains about pub fns unused from main, tell me — do not work around by editing main).
- Write a short report to E:/CodingXM/Tidebar/.collab/omp-report-1.md: files changed, test counts, any contract deviation, and notes for pi's integration (e.g. coordinate conventions, hit_close radius).

Work autonomously until tests pass, then reply with a concise summary (<=150 words).
