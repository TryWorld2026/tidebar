// PRD-ID: E-01
// Read-only process Top list for the system-details panel (win/procs.cpp, tb_pt_*).
//
// SECURITY: this translation unit only enumerates processes and reads their image name,
// working-set size and CPU times. It NEVER requests PROCESS_TERMINATE and exposes no
// kill / terminate / suspend / priority-change function. The only side effects are the two
// explicit navigation helpers (open Task Manager / Windows storage settings) that the UI
// calls on an intentional button click.
//
// Sampling model (single UI thread, same as the rest of the host statics; no locks):
//   * K32EnumProcesses lists PIDs. pid 0 (System Idle Process) and pid 4 (System) are
//     skipped (their counters are idle/kernel pseudo-values, not user-visible apps).
//     Each remaining PID is opened with PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_VM_READ
//     (falling back to PROCESS_QUERY_LIMITED_INFORMATION); protected processes whose image
//     name or memory cannot be read are skipped.
//   * Name = UTF-8 exe basename from QueryFullProcessImageNameW.
//   * Memory = working set in MB from K32GetProcessMemoryInfo (kernel32, no psapi.lib).
//   * CPU % = (pid kernel+user delta from GetProcessTimes) / (system kernel+user delta from
//     GetSystemTimes) * 100, rounded 0..100 = share of TOTAL system CPU capacity over the
//     last sample window (Task Manager style). First sample, unseen PIDs and reused PIDs
//     (different creation time) report 0.
//   * Rescans are throttled to >= 1 s (kScanThrottleMs) so repeated calls inside a frame
//     reuse the cache; switching the sort order re-sorts the cached rows without rescanning.
//     The panel host additionally polls at a ~2 s cadence while the panel is open and never
//     calls refresh() inside draw().
// ABI: UTF-8 names into (uint8_t* out, size_t cap), returning the full byte length (>= 0),
// or -1 for an invalid index; numeric getters return -1 for an invalid index.
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#ifndef PSAPI_VERSION
#define PSAPI_VERSION 2 // kernel32 K32* exports; no psapi.lib needed
#endif
#include <psapi.h>
#include <shellapi.h>

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <string>
#include <vector>

namespace {

constexpr int32_t kTopN = 32;            // cached rows exposed to Blood (contract 0..=32)
constexpr DWORD kMaxPids = 2048;         // raw PID buffer per scan
constexpr ULONGLONG kScanThrottleMs = 1000; // min spacing between rescans (host polls ~2 s)

struct ProcRow {
    int32_t pid = 0;
    int32_t mem_mb = 0;
    int32_t cpu_pct = 0;
    std::string name;
};

struct TimeSample {
    int32_t pid = 0;
    uint64_t creation = 0;
    uint64_t total = 0; // kernel + user, 100 ns units
};

// Single UI thread owns all state (matching tray_host.cpp / notify_host.cpp).
std::vector<ProcRow> g_raw;         // latest scan (all accessible processes, unsorted)
std::vector<ProcRow> g_view;        // sorted Top <= kTopN shown through the getters
std::vector<TimeSample> g_prev;     // previous per-PID CPU samples, sorted by pid
uint64_t g_prev_sys = 0;            // previous system-wide kernel+user total
bool g_have_prev = false;
ULONGLONG g_last_scan = 0;

uint64_t ft_u64(const FILETIME& ft) {
    ULARGE_INTEGER u{};
    u.LowPart = ft.dwLowDateTime;
    u.HighPart = ft.dwHighDateTime;
    return static_cast<uint64_t>(u.QuadPart);
}

const TimeSample* find_prev(int32_t pid) {
    auto it = std::lower_bound(g_prev.begin(), g_prev.end(), pid,
                               [](const TimeSample& s, int32_t p) { return s.pid < p; });
    if (it != g_prev.end() && it->pid == pid) return &*it;
    return nullptr;
}

// UTF-8 basename of the process image; empty when the name cannot be read.
std::string exe_basename(HANDLE h) {
    wchar_t path[1024];
    DWORD len = static_cast<DWORD>(sizeof(path) / sizeof(path[0]));
    if (!QueryFullProcessImageNameW(h, 0, path, &len) || len == 0) return std::string();
    const wchar_t* base = path;
    for (DWORD i = 0; i < len; ++i) {
        if (path[i] == L'\\' || path[i] == L'/') base = path + i + 1;
    }
    const int need = WideCharToMultiByte(CP_UTF8, 0, base, -1, nullptr, 0, nullptr, nullptr);
    if (need <= 0) return std::string();
    std::string s(static_cast<size_t>(need), '\0');
    WideCharToMultiByte(CP_UTF8, 0, base, -1, s.data(), need, nullptr, nullptr);
    if (!s.empty() && s.back() == '\0') s.pop_back();
    return s;
}

void rescan() {
    g_last_scan = GetTickCount64();

    FILETIME fi{}, fk{}, fu{};
    uint64_t sys_total = 0;
    if (GetSystemTimes(&fi, &fk, &fu)) sys_total = ft_u64(fk) + ft_u64(fu);
    const bool have_sys = g_have_prev && sys_total > g_prev_sys;
    const uint64_t sys_delta = have_sys ? sys_total - g_prev_sys : 0;

    DWORD pids[kMaxPids];
    DWORD needed = 0;
    if (!K32EnumProcesses(pids, static_cast<DWORD>(sizeof(pids)), &needed)) return;
    DWORD count = needed / static_cast<DWORD>(sizeof(DWORD));
    if (count > kMaxPids) count = kMaxPids;

    std::vector<ProcRow> raw;
    std::vector<TimeSample> snap;
    raw.reserve(count);
    snap.reserve(count);

    for (DWORD k = 0; k < count; ++k) {
        const DWORD pid = pids[k];
        if (pid == 0 || pid == 4) continue; // System Idle / System pseudo-processes
        HANDLE h = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_VM_READ, FALSE, pid);
        if (!h) h = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pid);
        if (!h) continue; // protected / elevated process: not readable from this user

        std::string name = exe_basename(h);
        PROCESS_MEMORY_COUNTERS pmc{};
        pmc.cb = sizeof(pmc);
        const bool mem_ok = K32GetProcessMemoryInfo(h, &pmc, sizeof(pmc)) != 0;
        FILETIME fcreate{}, fexit{}, fkern{}, fuser{};
        const bool time_ok = GetProcessTimes(h, &fcreate, &fexit, &fkern, &fuser) != 0;
        CloseHandle(h);
        if (name.empty() || !mem_ok) continue;

        ProcRow row;
        row.pid = static_cast<int32_t>(pid);
        row.mem_mb = static_cast<int32_t>(pmc.WorkingSetSize / (1024ull * 1024ull));
        row.cpu_pct = 0;
        row.name = std::move(name);

        if (time_ok) {
            const uint64_t creation = ft_u64(fcreate);
            const uint64_t total = ft_u64(fkern) + ft_u64(fuser);
            const TimeSample* prev = find_prev(row.pid);
            if (have_sys && prev && prev->creation == creation && total >= prev->total) {
                const uint64_t pdelta = total - prev->total;
                uint64_t pct = (pdelta * 100ull + sys_delta / 2ull) / sys_delta;
                if (pct > 100ull) pct = 100ull;
                row.cpu_pct = static_cast<int32_t>(pct);
            }
            snap.push_back(TimeSample{row.pid, creation, total});
        }
        raw.push_back(std::move(row));
    }

    std::sort(snap.begin(), snap.end(),
              [](const TimeSample& a, const TimeSample& b) { return a.pid < b.pid; });
    g_prev.swap(snap);
    if (sys_total > 0) {
        g_prev_sys = sys_total;
        g_have_prev = true;
    }
    g_raw.swap(raw);
}

void build_view(int32_t by_cpu) {
    g_view = g_raw;
    if (by_cpu != 0) {
        // CPU desc, memory desc, name asc, pid asc for deterministic ties.
        std::sort(g_view.begin(), g_view.end(), [](const ProcRow& a, const ProcRow& b) {
            if (a.cpu_pct != b.cpu_pct) return a.cpu_pct > b.cpu_pct;
            if (a.mem_mb != b.mem_mb) return a.mem_mb > b.mem_mb;
            if (a.name != b.name) return a.name < b.name;
            return a.pid < b.pid;
        });
    } else {
        // Working-set memory desc, CPU desc, name asc, pid asc.
        std::sort(g_view.begin(), g_view.end(), [](const ProcRow& a, const ProcRow& b) {
            if (a.mem_mb != b.mem_mb) return a.mem_mb > b.mem_mb;
            if (a.cpu_pct != b.cpu_pct) return a.cpu_pct > b.cpu_pct;
            if (a.name != b.name) return a.name < b.name;
            return a.pid < b.pid;
        });
    }
    if (g_view.size() > static_cast<size_t>(kTopN)) g_view.resize(static_cast<size_t>(kTopN));
}

bool valid_index(int32_t i) {
    return i >= 0 && static_cast<size_t>(i) < g_view.size();
}

} // namespace

extern "C" {

// Rescan (throttled to >= 1 s) and sort the cached Top list: by_cpu 0 = working-set memory
// descending, non-zero = CPU percent descending. Returns the cached row count (0..=32).
__declspec(dllexport) int32_t tb_pt_refresh(int32_t by_cpu) {
    const ULONGLONG now = GetTickCount64();
    if (g_last_scan == 0 || now - g_last_scan >= kScanThrottleMs) rescan();
    build_view(by_cpu);
    return static_cast<int32_t>(g_view.size());
}

__declspec(dllexport) int32_t tb_pt_count(void) {
    return static_cast<int32_t>(g_view.size());
}

// Full UTF-8 byte length of row i's exe basename (>= 0), or -1 for an invalid index. When
// out != nullptr and cap > 0: writes min(len, cap - 1) bytes plus a NUL terminator.
__declspec(dllexport) int32_t tb_pt_name(int32_t i, uint8_t* out, size_t cap) {
    if (!valid_index(i)) return -1;
    const std::string& s = g_view[static_cast<size_t>(i)].name;
    if (out && cap > 0) {
        const size_t copy = s.size() < cap - 1 ? s.size() : cap - 1;
        if (copy > 0) memcpy(out, s.data(), copy);
        out[copy] = 0;
    }
    return static_cast<int32_t>(s.size());
}

// Working-set memory in MB (>= 0), or -1 for an invalid index.
__declspec(dllexport) int32_t tb_pt_mem_mb(int32_t i) {
    if (!valid_index(i)) return -1;
    return g_view[static_cast<size_t>(i)].mem_mb;
}

// CPU percent 0..100 over the last sample window, or -1 for an invalid index.
__declspec(dllexport) int32_t tb_pt_cpu_pct(int32_t i) {
    if (!valid_index(i)) return -1;
    return g_view[static_cast<size_t>(i)].cpu_pct;
}

// Process id of row i, or -1 for an invalid index.
__declspec(dllexport) int32_t tb_pt_pid(int32_t i) {
    if (!valid_index(i)) return -1;
    return g_view[static_cast<size_t>(i)].pid;
}

// Open Task Manager (read-only navigation; the user can inspect details there). 1 on
// success, 0 when the shell refused. Never called by the probe / tests.
__declspec(dllexport) int32_t tb_pt_open_taskmgr(void) {
    const HINSTANCE r = ShellExecuteW(nullptr, L"open", L"taskmgr.exe", nullptr, nullptr, SW_SHOWNORMAL);
    return reinterpret_cast<INT_PTR>(r) > 32 ? 1 : 0;
}

// Open Windows Settings -> System -> Storage (ms-settings:storagesense), where Storage Sense,
// temporary files and large-file cleanup live. Tidebar itself never deletes files. 1 ok.
__declspec(dllexport) int32_t tb_pt_open_storage(void) {
    const HINSTANCE r = ShellExecuteW(nullptr, L"open", L"ms-settings:storagesense", nullptr, nullptr, SW_SHOWNORMAL);
    return reinterpret_cast<INT_PTR>(r) > 32 ? 1 : 0;
}

} // extern "C"
