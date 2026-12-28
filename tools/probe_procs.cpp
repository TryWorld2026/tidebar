// PRD-ID: E-01
// Read-only console probe for win/procs.cpp. It NEVER calls the two navigation exports
// (Task Manager / storage settings would open windows) and there is no kill/terminate
// export to call at all.
//
// Build:
//   clang++ -std=c++20 -O2 -DNDEBUG -DWIN32_LEAN_AND_MEAN tools/probe_procs.cpp \
//     win/procs.cpp -luser32 -lshell32 -o %TEMP%/probe_procs.exe
//
// Output (stdout UTF-8, one record per line):
//   phase=prime sort=mem count=<n> count_check=<n>
//   row phase=prime i=<i> pid=<pid> mem_mb=<mb> cpu_pct=<pct> name=<exe>
//   busy_ms=<ms> wait_ms=<ms>
//   phase=cpu sort=cpu count=<n> count_check=<n> own_pid=<pid> own_found=<0|1> own_cpu=<pct>
//   row phase=cpu ...
//   phase=mem2 sort=mem count=<n> count_check=<n>   (re-sort of the same cached sample)
//   row phase=mem2 ...
//   invalid_name=<a>/<b> invalid_mem=<a>/<b> invalid_cpu=<a>/<b> invalid_pid=<a>/<b>
//   null_name_ok=<0|1> trunc_ok=<0|1> trunc_full=<len>
#include <windows.h>

#include <cstdint>
#include <cstdio>
#include <string>

extern "C" {
int32_t tb_pt_refresh(int32_t by_cpu);
int32_t tb_pt_count(void);
int32_t tb_pt_name(int32_t i, uint8_t* out, size_t cap);
int32_t tb_pt_mem_mb(int32_t i);
int32_t tb_pt_cpu_pct(int32_t i);
int32_t tb_pt_pid(int32_t i);
}

namespace {

void out(const std::string& line) {
    std::string s = line;
    s.push_back('\n');
    DWORD written = 0;
    HANDLE h = GetStdHandle(STD_OUTPUT_HANDLE);
    if (h && h != INVALID_HANDLE_VALUE) WriteFile(h, s.data(), static_cast<DWORD>(s.size()), &written, nullptr);
}

std::string fetch_name(int32_t i) {
    uint8_t buf[1024];
    const int32_t n = tb_pt_name(i, buf, sizeof(buf));
    if (n <= 0) return std::string();
    size_t len = static_cast<size_t>(n) < sizeof(buf) ? static_cast<size_t>(n) : sizeof(buf) - 1;
    return std::string(reinterpret_cast<const char*>(buf), len);
}

void emit_rows(const char* phase, int32_t n) {
    for (int32_t i = 0; i < n; ++i) {
        char head[256];
        std::snprintf(head, sizeof(head), "row phase=%s i=%d pid=%d mem_mb=%d cpu_pct=%d name=",
                      phase, (int)i, (int)tb_pt_pid(i), (int)tb_pt_mem_mb(i), (int)tb_pt_cpu_pct(i));
        out(std::string(head) + fetch_name(i));
    }
}

} // namespace

int main() {
    SetConsoleOutputCP(CP_UTF8);
    const DWORD own_pid = GetCurrentProcessId();

    // 1. Prime sample: memory-sorted; no previous CPU sample yet -> all cpu_pct = 0.
    const int32_t n0 = tb_pt_refresh(0);
    out("phase=prime sort=mem count=" + std::to_string(n0) + " count_check=" + std::to_string(tb_pt_count()));
    emit_rows("prime", n0);

    // 2. Burn ~0.8 s on one core so this probe process shows a non-zero CPU share, then
    //    wait past the 1 s rescan throttle. (CPU used only to make the delta observable.)
    const ULONGLONG t0 = GetTickCount64();
    volatile uint64_t acc = 1;
    while (GetTickCount64() - t0 < 800) {
        for (int k = 0; k < 2000; ++k) acc = acc * 6364136223846793005ull + 1442695040888963407ull;
    }
    const ULONGLONG busy = GetTickCount64() - t0;
    while (GetTickCount64() - t0 < 1100) Sleep(20);
    const ULONGLONG wait = GetTickCount64() - t0;
    out("busy_ms=" + std::to_string((unsigned long long)busy) + " wait_ms=" + std::to_string((unsigned long long)wait));

    // 3. CPU-sorted rescan: per-process CPU % now reflects the sample window.
    const int32_t n1 = tb_pt_refresh(1);
    int32_t own_found = 0;
    int32_t own_cpu = -1;
    for (int32_t i = 0; i < n1; ++i) {
        if (tb_pt_pid(i) == static_cast<int32_t>(own_pid)) {
            own_found = 1;
            own_cpu = tb_pt_cpu_pct(i);
            break;
        }
    }
    out("phase=cpu sort=cpu count=" + std::to_string(n1) + " count_check=" + std::to_string(tb_pt_count())
        + " own_pid=" + std::to_string((unsigned long long)own_pid)
        + " own_found=" + std::to_string(own_found) + " own_cpu=" + std::to_string(own_cpu));
    emit_rows("cpu", n1);

    // 4. Switch back to memory sort immediately (inside the throttle): cached rows re-sort
    //    without rescanning, so CPU percents are preserved.
    const int32_t n2 = tb_pt_refresh(0);
    out("phase=mem2 sort=mem count=" + std::to_string(n2) + " count_check=" + std::to_string(tb_pt_count()));
    emit_rows("mem2", n2);

    // 5. Boundary probes: invalid indices must fail cleanly, never crash.
    out("invalid_name=" + std::to_string(tb_pt_name(-1, nullptr, 0)) + "/" + std::to_string(tb_pt_name(n2, nullptr, 0)));
    out("invalid_mem=" + std::to_string(tb_pt_mem_mb(-1)) + "/" + std::to_string(tb_pt_mem_mb(n2)));
    out("invalid_cpu=" + std::to_string(tb_pt_cpu_pct(-1)) + "/" + std::to_string(tb_pt_cpu_pct(n2)));
    out("invalid_pid=" + std::to_string(tb_pt_pid(-1)) + "/" + std::to_string(tb_pt_pid(n2)));

    int32_t null_ok = 0;
    int32_t trunc_ok = 0;
    int32_t trunc_full = -1;
    if (n2 > 0) {
        null_ok = tb_pt_name(0, nullptr, 0) >= 0 ? 1 : 0;
        uint8_t small[4] = {0xAA, 0xAA, 0xAA, 0xAA};
        trunc_full = tb_pt_name(0, small, sizeof(small));
        trunc_ok = (small[3] == 0 && trunc_full >= 0) ? 1 : 0;
    }
    out("null_name_ok=" + std::to_string(null_ok) + " trunc_ok=" + std::to_string(trunc_ok)
        + " trunc_full=" + std::to_string(trunc_full));
    return 0;
}
