# B5 tray-plus status

- Branch/worktree: `TryWorld2026/b5-tray-plus` (HEAD `4d6e933`, docs-only commits on top of baseline `7886c88`; not reset so shared `.collab/prd-wave` docs stay intact)
- State: **code complete, committed; real-machine `verify-tray.py` pending lead on quiet desktop**
- Contract: `E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-B5-TRAY.md`

## Delivered
1. Real icon pixels (zero injection): `win/tray_host.cpp` `capture_icon()` crops `min(w,h,36)` physical px around each icon rect via screen `BitBlt` (visible taskbar buttons always; overflow cells while flyout is settled/open before close), rejects flat crops (<3 5-bit RGB buckets), builds 32bpp circular-alpha `HICON` + matching 1bpp mask (`CreateIconIndirect`), frees on every `refresh()`. Exports `tb_tray_hicon(i)`, `tb_tray_icon_gen()`; `Entry.icon`. `win/content.cpp` appends `tb_tray_icon(index, cx, cy, size)` with a 64-slot D2D bitmap cache keyed by HICON + generation.
2. Right-click forwarding: `tb_tray_invoke_right(i)` moves cursor to settled icon centre, sends real right click (`mouse_event`), restores cursor; visible buttons re-read taskbar layout; overflow icons open flyout when needed and leave it open on success (close on failure). `tray_probe.exe invoke-right <i>`; `verify-tray.py` asserts real `WM_CONTEXTMENU`/`WM_RBUTTON*` callback at fixture + cursor restored + cleanup.
3. Blood: `tray_host_bridge.blood` adds `invoke_right` / `hicon` / `icon`; `tray.blood` adds `kind_supports_icon` / `kind_label` + test; `panel_tray.blood` adds pure helpers (`slot_cache_index`, `slot_icon_intent`, `icon_draw_size`, `icon_base_radius`, `cell_icon_rect`, `EV_RIGHT_CLICK`, `right_action`, `right_icon_index`) + `draw2` / `draw_cell_icon` (real icon over soft circle, monogram fallback) + 5 tests. Old `draw` signature/behavior and all 11 tray tests untouched.
4. `tools/tray_probe.cpp`: `list` adds `hicon=0|1` per icon + `icons_ok/icons_sys_ok/icons_overflow_ok/invalid_hicon`; new `invoke-right <i>`. `tools/verify-tray.py`: original 20 checks preserved + 9 new = **29 checks** (build adds `-lgdi32`); py_compile ok; parsers self-tested offline.

## Verification run (per coordinator: no flyout, no cursor movement)
- `blood check` -> `ok: check`
- `blood test -k tray` -> 23/23 passed
- `blood test -k panel_tray` -> 11/11 passed
- full `blood test` -> 488/488 passed
- standalone C++ compile: `win/tray_host.cpp` (-Wall -Wextra) 0 warnings, `win/content.cpp` 0 warnings, `tray_probe.cpp + tray_host.cpp -lgdi32` links
- `blood build -o D:/18225/Temp/tidebar_b5_build.exe` -> `ok: built tidebar.main.main` (compile/link only, not run)
- `tray_probe.exe avail` -> `avail=1` (only non-invasive probe command run)
- read-only visible-taskbar capture harness (temp, outside repo): 7/7 visible buttons -> 36x36 (18x18) HICONs with non-zero alpha/RGB

## Pending (lead, quiet desktop)
- `python tools/verify-tray.py` -> expected `RESULT: PASS (29/29 checks passed)` (<15s; briefly moves cursor and opens overflow flyout; cleans with Esc + close-overflow; never launches tidebar.exe)
- Then integrate `main.blood` per CONTRACT-B5-TRAY.md §4.3 (swap `panel_tray.draw` -> `draw2` at ~3276; optional right-click branch in `panel_id == 10` at ~2411).

## Notes / known limits
- Icon crop is a real Explorer screen capture on a circular alpha chip (includes ~6px flyout background ring), not app resource extraction; fallback to monogram when flat/off-screen/occluded.
- `verify-tray.py` new checks include `sys_ok >= 1`; validated on this machine's current visible taskbar (7/7 buttons captured).
- No changes to `package.blood`, `src/main.blood`, `win/native.h`, `tools/tray_fixture.cpp`.
