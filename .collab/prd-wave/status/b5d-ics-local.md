# b5d ics-local status (PRD C-07 字面验收：写入 Tidebar-local.ics)

- Worktree: `C:/Users/18225/orca/workspaces/Tidebar/b5-tray-plus` (merged main @ 04567e2; clean)
- State: **new file `src/ics_local.blood` complete + committed; main.blood snippets validated via temp-copy `blood check`; GUI verify pending lead**
- Contract: `E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-ICS-LOCAL.md`
- Local file name (PRD literal): **`Tidebar-local.ics`** at `%APPDATA%\Tidebar\Tidebar-local.ics` (home_store.ics_candidates()[0]); external candidate files read-only.

## Delivered
1. `src/ics_local.blood` (namespace `tidebar.ics_local`, 0 extern services, no existing file changed):
   - `escape_text` (\\, \;, \,, newline→\n, CRLF normalized), `fold_line` (≤75 UTF-8 bytes per physical line incl. continuation space; UTF-8 codepoint boundary cuts; CRLF+space; `calendar.unfold(fold_line(x)) == x`).
   - `basic_date`, `basic_datetime` (floating local yyyyMMddTHHmmss), `utc_stamp` (basic UTC Z).
   - `make_vevent` (UID/DTSTAMP/DTSTART/DTEND/SUMMARY; all-day `VALUE=DATE` + next-day DTEND; timed with cross-midnight/day/year DTEND rollover), `wrap_calendar` (VERSION:2.0/PRODID:-//Tidebar//Local//CN/CALSCALE:GREGORIAN), `new_uid` (`tidebar-local-<now>-<day>-<start_min>-<existing_count>@tidebar.local`).
   - `append_vevent` (wrap when no BEGIN:VCALENDAR; insert before last END:VCALENDAR preserving all existing bytes incl. VALARM/X- props; close malformed calendar), `build_local_with_new`.
   - `events_from_sources(local_text, external_texts)` + `expand_sources(local, externals, start_day, days)` using real `tidebar.calendar.parse_ics` / `expand`.
   - **35 tests**, all round-trip through real `calendar.parse_ics` / `calendar.unfold` / `calendar.expand`.
2. Contract with copy-paste `main.blood` patches (validated in temp copy): `ics_local_path` / `ics_sources` / `ics_range_occs` / `ics_home_events` / `ics_add_quick_line` helpers; state vars; 2 s throttled poll before style block; Home click/draw `home_events_cache` replacement; quick-add hook (`KIND_EVENT` -> build_local_with_new + `home_store.write_home_file`, todo/note stay S1 board); calendar grid `ics_range_occs(start_day, 42)`; field mapping table AddPlan -> ics_local; verify-prd-wave black-box assertions.

## Verification run (Pass 1 CPU quiet window: module tests only)
- `blood check` -> `ok: check`
- `blood test -k ics_local` -> 35/35 (picked=35 executed=35 passed=35 failed=0)
- temp copy `D:/18225/Temp/ics-int` with all contract main.blood patches -> `blood check` -> `ok: check`
- Did NOT run full `blood test` / `blood build` (coordinator CPU quiet window) and did NOT run tidebar.exe / GUI verify / taskkill.

## Pending / notes for lead
- Merge `src/ics_local.blood`; apply contract §2 patches when Home quick-add input (S1) and/or calendar panel are wired in main.blood.
- Known limits: parse_ics trims trailing spaces on content lines; local VEVENTs have no RRULE/LOCATION/DESCRIPTION/VALARM; floating local wall-clock (no TZID); UID uniqueness via now+existing_count under single-threaded UI appends.
