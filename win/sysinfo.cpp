// PRD-ID: E-01
// System telemetry for the bar's system-info island: CPU load, memory load, system-drive
// free space and network throughput. Sampling is throttled (~0.5 s windows) and cached so
// the UI thread can poll every second without heavy syscalls.
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <winsock2.h>
#include <ws2tcpip.h>
#include "native.h"

#include <iphlpapi.h>

namespace {

ULONGLONG ft_u64(const FILETIME& ft) {
    ULARGE_INTEGER u{};
    u.LowPart = ft.dwLowDateTime;
    u.HighPart = ft.dwHighDateTime;
    return u.QuadPart;
}

int g_cpu_pct = 0;
ULONGLONG g_cpu_idle = 0, g_cpu_total = 0, g_cpu_tick = 0;
bool g_cpu_have = false;

void sample_cpu(ULONGLONG now) {
    if (g_cpu_have && now - g_cpu_tick < 900) return;
    FILETIME fi{}, fk{}, fu{};
    if (!GetSystemTimes(&fi, &fk, &fu)) return;
    ULONGLONG idle = ft_u64(fi);
    ULONGLONG kernel = ft_u64(fk); // kernel time includes idle time
    ULONGLONG user = ft_u64(fu);
    ULONGLONG total = kernel + user;
    if (!g_cpu_have) {
        g_cpu_have = true;
        g_cpu_idle = idle;
        g_cpu_total = total;
        g_cpu_tick = now;
        return;
    }
    ULONGLONG d_idle = idle >= g_cpu_idle ? idle - g_cpu_idle : 0;
    ULONGLONG d_total = total >= g_cpu_total ? total - g_cpu_total : 0;
    g_cpu_idle = idle;
    g_cpu_total = total;
    g_cpu_tick = now;
    if (d_total > 0) {
        ULONGLONG busy = d_total > d_idle ? d_total - d_idle : 0;
        int pct = static_cast<int>((busy * 100 + d_total / 2) / d_total);
        if (pct < 0) pct = 0;
        if (pct > 100) pct = 100;
        g_cpu_pct = pct;
    }
}

int g_net_down = 0, g_net_up = 0;
ULONGLONG g_net_in = 0, g_net_out = 0, g_net_tick = 0;
bool g_net_have = false;

void sample_net(ULONGLONG now) {
    if (g_net_have && now - g_net_tick < 900) return;
    PMIB_IF_TABLE2 table = nullptr;
    if (GetIfTable2(&table) != NO_ERROR || !table) return;
    ULONGLONG in_oct = 0, out_oct = 0;
    for (ULONG i = 0; i < table->NumEntries; ++i) {
        const MIB_IF_ROW2& row = table->Table[i];
        if (row.Type == IF_TYPE_SOFTWARE_LOOPBACK) continue;
        if (row.OperStatus != IfOperStatusUp) continue;
        if (row.InterfaceAndOperStatusFlags.HardwareInterface == 0) continue;
        in_oct += row.InOctets;
        out_oct += row.OutOctets;
    }
    FreeMibTable(table);
    if (!g_net_have) {
        g_net_have = true;
        g_net_in = in_oct;
        g_net_out = out_oct;
        g_net_tick = now;
        return;
    }
    ULONGLONG dt = now - g_net_tick;
    if (dt == 0) return;
    ULONGLONG d_in = in_oct >= g_net_in ? in_oct - g_net_in : 0;
    ULONGLONG d_out = out_oct >= g_net_out ? out_oct - g_net_out : 0;
    g_net_in = in_oct;
    g_net_out = out_oct;
    g_net_tick = now;
    g_net_down = static_cast<int>((d_in * 1000 / dt) / 1024);
    g_net_up = static_cast<int>((d_out * 1000 / dt) / 1024);
}

} // namespace

extern "C" {

__declspec(dllexport) int32_t tb_sys_cpu() {
    sample_cpu(GetTickCount64());
    return g_cpu_pct;
}

int g_mem_pct = 0;
ULONGLONG g_mem_tick = 0;

__declspec(dllexport) int32_t tb_sys_mem() {
    ULONGLONG now = GetTickCount64();
    if (g_mem_tick != 0 && now - g_mem_tick < 900) return g_mem_pct;
    g_mem_tick = now;
    MEMORYSTATUSEX ms{};
    ms.dwLength = sizeof(ms);
    if (!GlobalMemoryStatusEx(&ms)) return g_mem_pct;
    g_mem_pct = static_cast<int32_t>(ms.dwMemoryLoad);
    return g_mem_pct;
}

int g_disk_gb = 0;
ULONGLONG g_disk_tick = 0;

__declspec(dllexport) int32_t tb_sys_disk_gb() {
    ULONGLONG now = GetTickCount64();
    if (g_disk_tick != 0 && now - g_disk_tick < 5000) return g_disk_gb;
    g_disk_tick = now;
    ULARGE_INTEGER free_bytes{}, total{}, total_free{};
    if (!GetDiskFreeSpaceExW(L"C:\\", &free_bytes, &total, &total_free)) return g_disk_gb;
    g_disk_gb = static_cast<int32_t>(free_bytes.QuadPart / (1024ull * 1024ull * 1024ull));
    return g_disk_gb;
}

__declspec(dllexport) int32_t tb_sys_net_down() {
    sample_net(GetTickCount64());
    return g_net_down;
}

__declspec(dllexport) int32_t tb_sys_net_up() {
    sample_net(GetTickCount64());
    return g_net_up;
}

// E-02 battery: 0 = no battery (desktop), 1 = present. 0..100 percent, 1 = charging.
__declspec(dllexport) int32_t tb_bat_present() {
    SYSTEM_POWER_STATUS sps{};
    if (!GetSystemPowerStatus(&sps)) return 0;
    if (sps.BatteryFlag == 128 || sps.BatteryFlag == 255) return 0;
    return 1;
}
__declspec(dllexport) int32_t tb_bat_pct() {
    SYSTEM_POWER_STATUS sps{};
    if (!GetSystemPowerStatus(&sps)) return -1;
    if (sps.BatteryLifePercent > 100) return -1;
    return static_cast<int32_t>(sps.BatteryLifePercent);
}
__declspec(dllexport) int32_t tb_bat_charging() {
    SYSTEM_POWER_STATUS sps{};
    if (!GetSystemPowerStatus(&sps)) return 0;
    return sps.ACLineStatus == 1 ? 1 : 0;
}

} // extern "C"
