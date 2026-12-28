// PRD-ID: F-01 (Claude Code statusLine), M7 gate (`--statusline` fast path)
// Minimal native helpers for `tidebar.exe --statusline`: bounded stdin read, raw stdout write
// and a monotonic millisecond clock. Self-contained C++20 TU (does not include native.h), pure
// kernel32 with zero CRT/STL usage so it links under the project's static-CRT model
// (/NODEFAULTLIB:msvcprt + libvcruntime) and imports no VCRUNTIME140*/MSVCP140* DLL.
//
// Exports (plain C ABI, never throw, safe without tb_init / any GUI state):
//   int64_t tb_sl_now_ms(void)                                   GetTickCount64()
//   int32_t tb_sl_read_stdin(uint8_t* out, size_t cap, int32_t timeout_ms)
//   int32_t tb_sl_write_stdout(const uint8_t* data, size_t len)
//
// tb_sl_read_stdin contract:
//   * Invalid / absent stdin handle (GUI subsystem launched without redirection) -> 0.
//   * FILE_TYPE_CHAR (interactive console TTY or NUL device): never waits for a human -> 0.
//   * FILE_TYPE_DISK (redirected file): reads to EOF (a file read never blocks) -> byte count.
//   * FILE_TYPE_PIPE: polls PeekNamedPipe every 5 ms up to `timeout_ms` (clamped to 2000 ms).
//     Once bytes arrive, drains everything currently queued; when the pipe is closed right
//     after the write it returns immediately, otherwise it waits at most 15 ms of quiet to
//     aggregate a multi-chunk write (so a large JSON written in pieces is read completely).
//     Bytes are copied verbatim (UTF-8, no transcoding); `cap` is clamped to 1 MiB.
//     Empty / EOF / timeout all return 0 (PRD: "no TTY stdin EOF must not hang").
//
// tb_sl_write_stdout writes the bytes verbatim (binary-safe, no newline/encoding translation)
// with a loop for short writes; returns the byte count written or -1 for a bad handle.

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif

#include <cstdint>
#include <cstddef>

#include <windows.h>

namespace {

constexpr size_t kMaxInput = 1u << 20;      // hard cap for one statusline payload
constexpr DWORD kPollStepMs = 5;            // PeekNamedPipe poll interval
constexpr DWORD kAggregateGraceMs = 15;     // quiet window to collect a multi-chunk write
constexpr DWORD kMaxTimeoutMs = 2000;       // defensive clamp for timeout_ms

} // namespace

extern "C" {

__declspec(dllexport) int64_t tb_sl_now_ms(void) {
    return static_cast<int64_t>(GetTickCount64());
}

__declspec(dllexport) int32_t tb_sl_read_stdin(uint8_t* out, size_t cap, int32_t timeout_ms) {
    if (!out || cap == 0) return -1;
    if (cap > kMaxInput) cap = kMaxInput;

    HANDLE h = GetStdHandle(STD_INPUT_HANDLE);
    if (!h || h == INVALID_HANDLE_VALUE) return 0;

    const DWORD ftype = GetFileType(h);
    if (ftype == FILE_TYPE_UNKNOWN) return 0; // no real stdin (including stale error state)
    if (ftype == FILE_TYPE_CHAR) return 0;    // interactive console / NUL: never wait for a human

    if (ftype == FILE_TYPE_DISK) {
        size_t total = 0;
        while (total < cap) {
            DWORD got = 0;
            const DWORD want = static_cast<DWORD>(cap - total > 0x40000000u ? 0x40000000u : (cap - total));
            if (!ReadFile(h, out + total, want, &got, nullptr)) break;
            if (got == 0) break;
            total += got;
        }
        return static_cast<int32_t>(total);
    }

    // FILE_TYPE_PIPE: bounded wait + aggregate.
    DWORD timeout = 0;
    if (timeout_ms > 0) {
        timeout = timeout_ms > static_cast<int32_t>(kMaxTimeoutMs)
                      ? kMaxTimeoutMs
                      : static_cast<DWORD>(timeout_ms);
    }
    const ULONGLONG t0 = GetTickCount64();
    size_t total = 0;
    bool got_any = false;
    ULONGLONG last_data = 0;

    for (;;) {
        DWORD avail = 0;
        const BOOL peek_ok = PeekNamedPipe(h, nullptr, 0, nullptr, &avail, nullptr);
        if (peek_ok && avail > 0) {
            DWORD want = static_cast<DWORD>(cap - total > 0x40000000u ? 0x40000000u : (cap - total));
            if (want > avail) want = avail;
            DWORD got = 0;
            if (ReadFile(h, out + total, want, &got, nullptr) && got > 0) {
                total += got;
                got_any = true;
                last_data = GetTickCount64();
                if (total >= cap) break;
                continue; // drain whatever else is queued right now
            }
            break; // broken pipe / read error: return what we have
        }
        if (!peek_ok) break; // writer closed the pipe (with or without data)
        const ULONGLONG now = GetTickCount64();
        if (got_any) {
            if (now - last_data >= static_cast<ULONGLONG>(kAggregateGraceMs)) break;
        } else if (now - t0 >= static_cast<ULONGLONG>(timeout)) {
            break; // timeout with nothing received: EOF semantics
        }
        Sleep(kPollStepMs);
    }
    return static_cast<int32_t>(total);
}

__declspec(dllexport) int32_t tb_sl_write_stdout(const uint8_t* data, size_t len) {
    if (!data || len == 0) return 0;
    HANDLE h = GetStdHandle(STD_OUTPUT_HANDLE);
    if (!h || h == INVALID_HANDLE_VALUE) return -1;
    size_t total = 0;
    while (total < len) {
        DWORD wrote = 0;
        const DWORD chunk = static_cast<DWORD>(len - total > 0x40000000u ? 0x40000000u : (len - total));
        if (!WriteFile(h, data + total, chunk, &wrote, nullptr) || wrote == 0) break;
        total += wrote;
    }
    return static_cast<int32_t>(total);
}

} // extern "C"
