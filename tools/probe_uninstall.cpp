// PRD-ID: B-01, B-02
// Read-only console probe for win/uninstall.cpp. It NEVER executes an uninstall command:
// only tb_uninst_refresh/count/name and the string accessors are called.
//
// Build:
//   clang++ -std=c++20 -O2 -DNDEBUG -DWIN32_LEAN_AND_MEAN tools/probe_uninstall.cpp \
//     win/uninstall.cpp -ladvapi32 -o %TEMP%/probe_uninstall.exe
#include <windows.h>

#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

extern "C" {
int32_t tb_uninst_refresh();
int32_t tb_uninst_count();
int32_t tb_uninst_name(int32_t i, uint8_t* out, size_t cap);
int32_t tb_uninst_uninstall_cmd(int32_t i, uint8_t* out, size_t cap);
int32_t tb_uninst_quiet_cmd(int32_t i, uint8_t* out, size_t cap);
int32_t tb_uninst_icon(int32_t i, uint8_t* out, size_t cap);
int32_t tb_uninst_version(int32_t i, uint8_t* out, size_t cap);
int32_t tb_uninst_publisher(int32_t i, uint8_t* out, size_t cap);
int32_t tb_uninst_install_location(int32_t i, uint8_t* out, size_t cap);
}

namespace {

int failures = 0;

void check(const char* label, bool ok, const std::string& detail = std::string()) {
    if (!ok) ++failures;
    std::printf("%s %s%s%s\n", ok ? "PASS" : "FAIL", label, detail.empty() ? "" : " :: ", detail.c_str());
}

std::string fetch(int32_t (*fn)(int32_t, uint8_t*, size_t), int32_t i) {
    std::vector<uint8_t> buf(8192, 0);
    const int32_t n = fn(i, buf.data(), buf.size());
    if (n < 0) return std::string();
    return std::string(reinterpret_cast<const char*>(buf.data()), static_cast<size_t>(n));
}

unsigned char low(unsigned char c) {
    return (c >= 'A' && c <= 'Z') ? static_cast<unsigned char>(c - 'A' + 'a') : c;
}

bool ci_equal(const std::string& a, const std::string& b) {
    if (a.size() != b.size()) return false;
    for (size_t i = 0; i < a.size(); ++i) {
        if (low(static_cast<unsigned char>(a[i])) != low(static_cast<unsigned char>(b[i]))) return false;
    }
    return true;
}

int ci_compare(const std::string& a, const std::string& b) {
    const size_t n = std::min(a.size(), b.size());
    for (size_t i = 0; i < n; ++i) {
        const unsigned char ca = low(static_cast<unsigned char>(a[i]));
        const unsigned char cb = low(static_cast<unsigned char>(b[i]));
        if (ca < cb) return -1;
        if (ca > cb) return 1;
    }
    if (a.size() < b.size()) return -1;
    if (a.size() > b.size()) return 1;
    return 0;
}

} // namespace

int main() {
    SetConsoleOutputCP(CP_UTF8);
    SetConsoleCP(CP_UTF8);
    std::printf("Tidebar uninstall registry probe (read-only)\n");
    std::printf("===========================================\n");

    const ULONGLONG t0 = GetTickCount64();
    const int32_t n = tb_uninst_refresh();
    const ULONGLONG elapsed0 = GetTickCount64() - t0;
    const ULONGLONG t1 = GetTickCount64();
    const int32_t n2 = tb_uninst_refresh();
    const ULONGLONG elapsed1 = GetTickCount64() - t1;

    std::printf("tb_uninst_refresh (cold) = %d in %llu ms\n", static_cast<int>(n), static_cast<unsigned long long>(elapsed0));
    std::printf("tb_uninst_refresh (warm) = %d in %llu ms\n", static_cast<int>(n2), static_cast<unsigned long long>(elapsed1));
    std::printf("tb_uninst_count          = %d\n", static_cast<int>(tb_uninst_count()));

    check("refresh count >= 5", n >= 5, "count=" + std::to_string(n));
    check("refresh count <= 512", n <= 512, "count=" + std::to_string(n));
    check("refresh is deterministic", n == n2);
    check("count matches refresh", tb_uninst_count() == n);
    check("warm refresh under 200 ms", elapsed1 < 200, "ms=" + std::to_string(static_cast<unsigned long long>(elapsed1)));

    std::vector<std::string> names;
    std::vector<std::string> cmds;
    names.reserve(static_cast<size_t>(n > 0 ? n : 0));
    cmds.reserve(static_cast<size_t>(n > 0 ? n : 0));
    int empty_names = 0;
    int empty_cmds = 0;
    int duplicate_pairs = 0;
    int duplicate_names = 0;
    int out_of_order = 0;

    for (int32_t i = 0; i < n; ++i) {
        const std::string name = fetch(tb_uninst_name, i);
        const std::string cmd = fetch(tb_uninst_uninstall_cmd, i);
        if (name.empty()) ++empty_names;
        if (cmd.empty()) ++empty_cmds;
        // Every accessor must answer for a valid index (empty string is a valid answer).
        std::vector<uint8_t> buf(256, 0);
        if (tb_uninst_quiet_cmd(i, buf.data(), buf.size()) < 0) ++empty_names;
        if (tb_uninst_icon(i, buf.data(), buf.size()) < 0) ++empty_names;
        if (tb_uninst_version(i, buf.data(), buf.size()) < 0) ++empty_names;
        if (tb_uninst_publisher(i, buf.data(), buf.size()) < 0) ++empty_names;
        if (tb_uninst_install_location(i, buf.data(), buf.size()) < 0) ++empty_names;
        if (!names.empty() && ci_compare(names.back(), name) > 0) ++out_of_order;
        // Duplicate pair = same case-insensitive name AND uninstall command.
        for (size_t j = 0; j < names.size(); ++j) {
            if (ci_equal(names[j], name) && ci_equal(cmds[j], cmd)) {
                ++duplicate_pairs;
            }
        }
        names.push_back(name);
        cmds.push_back(cmd);
    }
    // Case-insensitive duplicate display names (different uninstall strings can still collide).
    for (size_t i = 0; i < names.size(); ++i) {
        for (size_t j = i + 1; j < names.size(); ++j) {
            if (ci_equal(names[i], names[j])) ++duplicate_names;
        }
    }

    const double dup_rate = names.empty() ? 0.0 : static_cast<double>(duplicate_names) / static_cast<double>(names.size());
    std::printf("empty names=%d empty uninstall=%d duplicate pairs=%d duplicate name pairs=%d (%.1f%%) out-of-order=%d\n",
                empty_names, empty_cmds, duplicate_pairs, duplicate_names, dup_rate * 100.0, out_of_order);

    check("no empty DisplayName", empty_names == 0);
    check("no empty UninstallString", empty_cmds == 0);
    check("no duplicate name+uninstall pairs", duplicate_pairs == 0);
    check("low duplicate name rate", dup_rate <= 0.25, "rate=" + std::to_string(dup_rate));
    check("sorted by DisplayName ascending", out_of_order == 0);

    // Boundary / buffer contract.
    uint8_t small[2] = {0};
    check("index -1 rejected", tb_uninst_name(-1, small, sizeof(small)) == -1);
    check("index n rejected", tb_uninst_name(n, small, sizeof(small)) == -1);
    check("null buffer rejected", tb_uninst_name(0, nullptr, 0) == -1);
    if (n > 0) {
        check("short buffer rejected", tb_uninst_name(0, small, sizeof(small)) == -1);
        const std::string first = fetch(tb_uninst_name, 0);
        std::vector<uint8_t> exact(first.size(), 0);
        check("exact buffer fits", tb_uninst_name(0, exact.data(), exact.size()) == static_cast<int32_t>(first.size()));
        check("invalid index for cmd rejected", tb_uninst_uninstall_cmd(n + 10, small, sizeof(small)) == -1);
    }

    const int32_t show = n < 5 ? n : 5;
    for (int32_t i = 0; i < show; ++i) {
        const std::string name = fetch(tb_uninst_name, i);
        const std::string version = fetch(tb_uninst_version, i);
        const std::string publisher = fetch(tb_uninst_publisher, i);
        std::printf("  [%d] %s%s%s\n", static_cast<int>(i), name.c_str(),
                    version.empty() ? "" : "  v", version.c_str());
        if (!publisher.empty()) std::printf("      publisher: %s\n", publisher.c_str());
    }

    if (failures == 0) {
        std::printf("RESULT: PASS (count=%d)\n", static_cast<int>(n));
        return 0;
    }
    std::printf("RESULT: FAIL (%d check(s) failed)\n", failures);
    return 1;
}
