# B5b sys-top status

- Worktree: `C:/Users/18225/orca/workspaces/Tidebar/b5-tray-plus` (merged main @ c69f1f5; clean)
- State: **code complete + committed; integration snippets validated in temp copy; GUI verify-panels/verify-startmenu pending lead**
- Contract: `E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-B5B-SYS-TOP.md`

## Delivered (all new files, no existing file touched)
1. `win/procs.cpp` — read-only process Top host (`tb_pt_refresh/count/name/mem_mb/cpu_pct/pid` + `open_taskmgr`/`open_storage` via ShellExecuteW). `K32EnumProcesses` / `K32GetProcessMemoryInfo` (kernel32, no psapi.lib), `QueryFullProcessImageNameW` basename, `GetProcessTimes`/`GetSystemTimes` CPU delta % of total system capacity, skips pid 0/4 and unreadable protected processes, 32-row cap, >=1 s rescan throttle (host polls ~2 s), sort switch re-sorts cached rows. No terminate/kill export at all.
2. `src/procs_bridge.blood` — `tidebar.bridge_procs.Native` FFI declarations for all 8 tb_pt_*.
3. `src/panel_sys.blood` — `panel_id 15` / `cmd 314`, 460x520 DIP system-details panel: header (title/subtitle, sort chip id 10, Task Manager chip id 11, close 210), segmented tabs (20 进程榜 / 21 磁盘与存储), 10-row leaderboard (rank badges with Top-3 accent, truncated names, CPU mini bar + %, mem MB, empty state, ~2 s sampling note), disk page (C: free GB card from sys_disk_gb(), id 30 storage-sense entry, 3 read-only hints), `decode_action(id, by_cpu)` -> SA_* codes, `hit(x, y, tab)` geometry identical to draw; no bridge dependency (only `tidebar.bridge.Win` + Arena). **12 tests**.
4. `tools/probe_procs.cpp` — read-only probe (prime mem sort -> busy ~0.8 s on own process -> CPU sort -> cached mem re-sort; never calls open exports).
5. `tools/verify-procs.py` — compiles + runs probe, 21 checks (static read-only/API audit, memory & CPU ordering, CPU range/nonzero, cache-preserved CPU on re-sort, own exe name, boundary ABI). Writes `docs/verify/m2/verify-procs.log` (ignored).
6. Contract with exact one-shot integration snippets: `package.blood` + `win/procs.cpp` (no new libs), `comp_host.cpp` menu 314, `main()` provide `tidebar.bridge_procs.Native`, `run_app` needs, `procs_snapshot` helper, state vars, `cmd == 314`, 2 s throttled refresh, `panel_id == 15` event branch, `pan_vis == 15` draw branch, `verify-panels.py`/`verify-startmenu.py` list + label updates.

## Verification run
- `blood check` -> `ok: check`
- `blood test -k panel_sys` -> 12/12 passed
- full `blood test` -> 604/604 passed
- `python tools/verify-procs.py` -> `RESULT: PASS (21/21 checks passed)` (real run on this machine: count=32 with mem & CPU ordering, CPU nonzero rows present, own probe process listed with real name/cpu, boundary -1/-1)
- `python -m py_compile tools/verify-procs.py` ok
- Temp copy `D:/18225/Temp/b5b-int` with every contract snippet applied: `blood check` -> `ok: check`; `blood build` -> `ok: built tidebar.main.main` (1.3M, compile/link only, NOT run)

## Pending (lead, quiet desktop, after merge)
- `python tools/verify-procs.py` (already green here; read-only, ~2 s, no windows/cursor)
- `python tools/verify-panels.py` (expects 12 submenu items incl. 系统详情 460x520 -> panel-sys.png)
- `python tools/verify-startmenu.py` (12 submenu items)

## Known limits
- CPU % is share of total system capacity over the last window (not per-core); 0 on first sample/new or reused PID.
- pid 0 (System Idle) / pid 4 (System) skipped; elevated-protected processes skipped when name/memory unreadable.
- Disk page shows only C: free GB (sys_disk_gb has no total -> no fake usage bar); storage button opens `ms-settings:storagesense`; Tidebar never deletes files. No kill/terminate API.
- Temp artifacts (`D:/18225/Temp/b5b-int`, `b5b_int_build.exe`) are outside the repo; will be removed after status is written.
