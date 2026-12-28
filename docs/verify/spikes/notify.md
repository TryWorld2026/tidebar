# C-04 Spike — UserNotificationListener (Windows toast access) from an unpackaged desktop app

- **Date**: 2026-12-28 (22:50 local)
- **Machine**: Windows 11 (build 26300), 2560×1600 @150%, zh-CN, ordinary non-elevated user session
  (same machine as `docs/verify/spikes/tray.md`).
- **Probe**: `tools/probe_notify.cpp` (new; read-only by default, prints to stdout, writes nothing to
  disk). C++/WinRT over `Windows.UI.Notifications.Management.UserNotificationListener`.
- **Build (verified)**: MinGW clang++ cannot build this probe (no C++/WinRT and no
  `UserNotificationListener` ABI header in llvm-mingw). Built with MSVC 14.44 + Windows SDK
  10.0.26100.0:
  ```
  call "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat"
  cl /nologo /std:c++20 /O2 /EHsc ^
     /I "C:\Program Files (x86)\Windows Kits\10\Include\10.0.26100.0\cppwinrt" ^
     tools\probe_notify.cpp /Fe:build\probe_notify.exe /Fo:build\ ^
     /link windowsapp.lib ole32.lib user32.lib
  ```

## 1. What the probe does

1. `%LOCALAPPDATA%\Microsoft\Windows\Notifications\wpndatabase.db` (+ `-wal` / `-shm`): existence,
   size, `CreateFileW(GENERIC_READ, FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE, OPEN_EXISTING)`,
   read the first 100 bytes and check the SQLite magic/page size. Never writes.
2. `CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED)` → `UserNotificationListener::Current()` →
   `GetAccessStatus()` (0 Unspecified, 1 Allowed, 2 Denied).
3. `--request[=MS]` (opt-in) → `RequestAccessAsync()` polled with a timeout (default 8000 ms); if the
   operation is still pending after 1500 ms the probe sends one `Esc` to dismiss the consent dialog
   and waits out the remaining time. Skipped when the status is already set (RequestAccessAsync then
   only echoes the status and never shows a dialog). Attempted at most once per run.
4. When the status is Allowed: `GetNotificationsAsync(NotificationKinds::Toast)` (timeout 5000 ms) →
   count + for up to 20 toasts: `AppInfo().DisplayInfo().DisplayName()`, `CreationTime()`,
   `Notification().Visual().GetBinding(KnownNotificationBindings.ToastGeneric()).GetTextElements()`
   (`[0]` = title, rest = body). Text is printed only, never persisted.

## 2. Raw output (verbatim, personal toast bodies trimmed)

`build\probe_notify.exe --request=2000`:

```
probe_notify: UserNotificationListener + wpndatabase.db (read-only)
request_mode=1 timeout_ms=2000
wpndatabase: C:\Users\18225\AppData\Local\Microsoft\Windows\Notifications\wpndatabase.db-wal exists=1 size=3065312
wpndatabase: C:\Users\18225\AppData\Local\Microsoft\Windows\Notifications\wpndatabase.db-shm exists=1 size=32768
wpndatabase: path=C:\Users\18225\AppData\Local\Microsoft\Windows\Notifications\wpndatabase.db exists=1 size=1048576
wpndatabase: CreateFileW(GENERIC_READ, share RW+Delete) ok
wpndatabase: read ok bytes=100 header="SQLite format 3" page_size=4096
CoInitializeEx(COINIT_APARTMENTTHREADED) hr=0x00000000
listener: UserNotificationListener::Current() ok
access_status: 1 (Allowed)
request_access: skipped (status already Allowed)
access_status_after: 1 (Allowed)
notifications: GetNotificationsAsync(Toast) status=1 after 172 ms
notifications: count=7
  toast[0] app="Antigravity" time_unix=1798215501 title="Antigravity" body="Agent finished: Remove Installed Appearance Plugin"
  toast[1] app="magpie" time_unix=1798326585 title="WorkBuddy AI · tryworld2026" body="Extra credits还剩 30 积分，…（略）"
  toast[2] app="magpie" time_unix=1798329885 title="OpenCode Go" body="7 天窗口还剩 62%，明天 08:00 重置，…（略）"
  toast[3] app="Windows Hello" time_unix=1798348182 title="不能使用 Windows Hello 登录吗?" body="再次进行设置，…（略）"
  toast[4] app="Windows Hello" time_unix=1798377828 title="帮助 Windows 认出你。" body="更好的光线或更清晰的人脸视图…（略）"
  toast[5] app="腾讯视频" time_unix=1798417456 title="你正在追的《仙逆》更新至173集，点击立刻观看" body="\n\t\t\t"
  toast[6] app="腾讯视频" time_unix=1798431264 title="…（个人内容，略）" body="…（个人内容，略）"
probe_notify done
```

(A plain `build\probe_notify.exe` without `--request` printed the same read-only results; the
`request_mode=0` run had `GetNotificationsAsync` completing in 187 ms.)

Notes on the data:
- Timestamps are `CreationTime` converted from 100 ns units since 1601 to Unix seconds
  (`time_unix`); e.g. `1798431264` = 2026-12-28 12:14:24 local.
- `toast[5]` shows a body of only `\n\t\t\t` — some toasts carry no real second text element.
- `GetNotificationsAsync(Toast)` took ~170-190 ms.

## 3. Findings

1. **`UserNotificationListener::Current()` works from an unpackaged desktop process.** No package
   identity / manifest capability was needed; `GetAccessStatus()` returned **`Allowed`** (1) on this
   machine out of the box (per-user notification access state, not per-process).
2. **`GetNotificationsAsync(NotificationKinds::Toast)` lists the current Action Center toasts**:
   app display name, title, body text elements, creation time. 7 toasts were present.
3. **`RequestAccessAsync` was not exercised live** because the status was already `Allowed` (calling
   it would only echo the status). The probe implements the bounded/one-shot path for machines
   whose status is `Unspecified`, but the consent-dialog behaviour itself is **unverified** here —
   see §5.
4. **`wpndatabase.db` is readable as a plain SQLite 3 database**: `CreateFileW(GENERIC_READ)` with
   full share modes succeeded, 1 MiB main file, header `SQLite format 3`, page size 4096, plus a
   ~3 MB WAL and 32 KB SHM file. This is an undocumented storage detail; reading live WAL DBs
   without SQLite locking is fragile and unsupported — not recommended as an implementation path.
5. WinRT exceptions (`winrt::hresult_error`) are caught around every call; the probe never hangs
   (`GetNotificationsAsync` and `RequestAccessAsync` are polled with timeouts) and exits 0 on both
   read-only and `--request` runs.

## 4. Implementation recommendation (PC-04 / C-04)

**Feasible; proceed with `UserNotificationListener` as the primary source**, wrapped in a new
`win/notify_host.cpp` in the same style as `win/media.cpp` (C++/WinRT, plain C ABI `tb_notify_*`,
state cached in C++, UTF-8 out-buffers `mut out: [u8]` for Blood):

```c
int32_t tb_notify_avail(void);                         // 1 when UserNotificationListener::Current() works
int32_t tb_notify_status(void);                        // 0 Unspecified, 1 Allowed, 2 Denied, -1 unavailable
int32_t tb_notify_request_access(void);                // starts RequestAccessAsync once; 0 pending, 1 allowed, 2 denied
int32_t tb_notify_poll(void);                          // refresh cache (GetNotificationsAsync); returns count 0..=32 (changed flag optional)
int32_t tb_notify_count(void);
int32_t tb_notify_app(int32_t i, uint8_t* out, size_t cap);
int32_t tb_notify_title(int32_t i, uint8_t* out, size_t cap);
int32_t tb_notify_body(int32_t i, uint8_t* out, size_t cap);
int64_t tb_notify_time_ms(int32_t i);                  // Unix milliseconds (CreationTime)
int32_t tb_notify_open_settings(void);                 // ShellExecute "ms-settings:notifications" (degrade path)
```

- **Build**: `win/media.cpp` already compiles C++/WinRT under Blood (`windowsapp` is in
  `package.blood` libs and `cppwinrt` headers ship with the Windows SDK used by the Blood build).
  The management header is `<winrt/Windows.UI.Notifications.Management.h>` (exists in SDK
  10.0.26100.0 `cppwinrt/`). Apply the same `_HAS_CXX20` / `_cpp_lib_format` suppression as
  `win/media.cpp`. If the Blood toolchain ever lacks that header, the SDK ABI header
  `winrt/Windows.UI.Notifications.Management.h` + `RoGetActivationFactory` is the fallback.
- **Threading / cost**: WinRT STA, call from the UI thread; a `GetNotificationsAsync` round trip is
  ~180 ms and blocking `.get()` on the UI thread for that long is borderline — cache the list and
  refresh only when the notification panel opens or on a >= 5 s throttle (or poll on a worker
  thread and hand results over through the existing ring-buffer pattern in `win/ffi_ring.h`).
  `NotificationListener.NotificationChanged` exists for push updates but was not tested (needs an
  event handler + message pump); polling is the boring option.
- **UI contract**: show app name + title + local time + body snippet (reuse
  `tidebar.tray.truncate_name` style width truncation); an honest empty state when `count == 0`;
  when status is `Denied` show an explicit "打开通知设置" row calling `tb_notify_open_settings()`
  instead of silently showing nothing.
- **Privacy**: notification text stays in memory; do not persist titles/bodies to disk or logs
  (matches the probe; log only counts/status).

## 5. Honest limits / unverified

| Item | Status |
|---|---|
| Consent flow when `GetAccessStatus()` is `Unspecified` (`RequestAccessAsync` dialog, user choice, timeout/Esc dismissal) | **Not exercised live** — this machine is already `Allowed`. Code path exists (`probe_notify.exe --request`), unverified on a fresh profile. |
| `Denied` state behaviour | Not observed; probe prints it and skips listing. |
| Toast list scope | Only toasts currently sitting in Action Center; dismissed/expired toasts and the per-app history beyond the retained ~20 are not visible. |
| Text extraction coverage | Only `KnownNotificationBindings.ToastGeneric` → `GetTextElements()` (text[0] = title, rest = body); legacy/protocol-activated templates, images, buttons, actions, and progress bars were not extracted (a toast with only `\n\t\t\t` body was observed). |
| `NotificationChanged` event / real-time push | Not tested. |
| `ClearNotifications()` / `RemoveNotification()` (dismiss from Tidebar) | Not tested. |
| Other machines / accounts | Access status is per-user state; a machine that never granted access will be `Unspecified` (prompt) or `Denied` and needs the degraded path. `wpndatabase.db` schema/querying was not explored (unsupported). |
| Packaged (MSIX) builds | Not tested; an MSIX package can declare the `userNotificationListener` restricted capability, unpackaged apps rely on the user access status observed here. |

**Bottom line for PRD C-04**: the user's notifications are readable from an unpackaged desktop app on
this machine with no manifest, via `UserNotificationListener` (≈180 ms list refresh, no disk writes).
The notification capsule can be implemented as a thin WinRT host (`win/notify_host.cpp`) plus a pure
Blood list model; the only unverified path is first-run consent on a profile whose status is not
`Allowed` (`--request` is provided to test it once on such a machine).
