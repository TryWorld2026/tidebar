// PRD-ID: B-01, B-02
// Read-only installed-application enumerator for the Start menu / uninstall matcher.
//
// SECURITY: this translation unit only opens registry keys for reading. It never calls
// ShellExecute, CreateProcess, WinExec or any uninstall executable; the uninstall command
// string is returned as data for the UI to confirm and the S3 matcher to plan.
//
// Three roots are read:
//   HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall      (64-bit view)
//   HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall      (32-bit view)
//   HKCU\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall      (64-bit view)
// Entries without a non-empty DisplayName or UninstallString are skipped, as are
// SystemComponent=1 components and update patches carrying a ParentKeyName. Duplicates
// (same case-insensitive DisplayName + UninstallString) are dropped, the list is sorted by
// DisplayName ascending and capped at 512. Strings cross the ABI as UTF-8 via
// (uint8_t* out, size_t cap) -> bytes written, or -1 on failure / out-of-range index.
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#include <winreg.h>

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <string>
#include <utility>
#include <vector>

namespace {

constexpr int32_t kMaxEntries = 512;
constexpr size_t kMaxRawEntries = 4096;
constexpr DWORD kMaxValueBytes = 64 * 1024;

struct Entry {
    std::string name;
    std::string uninstall;
    std::string quiet;
    std::string icon;
    std::string install_location;
    std::string version;
    std::string publisher;
};

// Single UI thread, same as the rest of the host statics; no lock needed.
std::vector<Entry> g_entries;

std::string to_utf8(const std::wstring& w) {
    if (w.empty()) return std::string();
    const int n = WideCharToMultiByte(CP_UTF8, 0, w.data(), static_cast<int>(w.size()), nullptr, 0, nullptr, nullptr);
    if (n <= 0) return std::string();
    std::string s(static_cast<size_t>(n), '\0');
    WideCharToMultiByte(CP_UTF8, 0, w.data(), static_cast<int>(w.size()), s.data(), n, nullptr, nullptr);
    return s;
}

bool is_ws(wchar_t c) {
    return c == L' ' || c == L'\t' || c == L'\r' || c == L'\n' || c == 0x3000;
}

void trim_ws(std::wstring& s) {
    size_t a = 0;
    size_t b = s.size();
    while (a < b && is_ws(s[a])) ++a;
    while (b > a && is_ws(s[b - 1])) --b;
    if (a > 0 || b < s.size()) s = s.substr(a, b - a);
}

// Reads REG_SZ / REG_EXPAND_SZ as raw text (no environment expansion: the UI shows and the
// matcher compares the value exactly as stored). Missing / other types return false.
bool read_string(HKEY key, const wchar_t* value_name, std::wstring& out) {
    out.clear();
    DWORD type = 0;
    DWORD bytes = 0;
    LONG r = RegQueryValueExW(key, value_name, nullptr, &type, nullptr, &bytes);
    if (r != ERROR_SUCCESS) return false;
    if (bytes == 0) return true;
    if (type != REG_SZ && type != REG_EXPAND_SZ) return false;
    if (bytes > kMaxValueBytes) return false;
    std::wstring buf;
    buf.resize(static_cast<size_t>(bytes) / sizeof(wchar_t) + 1);
    DWORD sz = static_cast<DWORD>(buf.size() * sizeof(wchar_t));
    r = RegQueryValueExW(key, value_name, nullptr, &type, reinterpret_cast<LPBYTE>(buf.data()), &sz);
    if (r != ERROR_SUCCESS) return false;
    buf.resize(static_cast<size_t>(sz) / sizeof(wchar_t));
    while (!buf.empty() && buf.back() == L'\0') buf.pop_back();
    out = std::move(buf);
    trim_ws(out);
    return true;
}

bool string_is_one(const std::wstring& s) {
    std::wstring t = s;
    trim_ws(t);
    if (t.empty()) return false;
    size_t i = 0;
    while (i < t.size() && t[i] >= L'0' && t[i] <= L'9') ++i;
    if (i == 0) return false;
    while (i < t.size() && (t[i] == L' ' || t[i] == L'\t')) ++i;
    if (i != t.size()) return false;
    long long v = 0;
    for (size_t k = 0; k < t.size() && t[k] >= L'0' && t[k] <= L'9'; ++k) {
        v = v * 10 + (t[k] - L'0');
        if (v > 1000000) return false;
    }
    return v == 1;
}

// SystemComponent can be stored as a DWORD (1) or a string ("1").
bool flag_is_one(HKEY key, const wchar_t* value_name) {
    DWORD type = 0;
    DWORD bytes = 0;
    if (RegQueryValueExW(key, value_name, nullptr, &type, nullptr, &bytes) != ERROR_SUCCESS) return false;
    if (type == REG_DWORD && bytes >= sizeof(DWORD)) {
        DWORD v = 0;
        DWORD sz = sizeof(v);
        if (RegQueryValueExW(key, value_name, nullptr, &type, reinterpret_cast<LPBYTE>(&v), &sz) == ERROR_SUCCESS) {
            return v == 1;
        }
        return false;
    }
    if (type == REG_QWORD && bytes >= sizeof(uint64_t)) {
        uint64_t v = 0;
        DWORD sz = sizeof(v);
        if (RegQueryValueExW(key, value_name, nullptr, &type, reinterpret_cast<LPBYTE>(&v), &sz) == ERROR_SUCCESS) {
            return v == 1;
        }
        return false;
    }
    if (type == REG_SZ || type == REG_EXPAND_SZ) {
        std::wstring s;
        if (read_string(key, value_name, s)) return string_is_one(s);
    }
    return false;
}

unsigned char lower_ascii(unsigned char c) {
    return (c >= 'A' && c <= 'Z') ? static_cast<unsigned char>(c - 'A' + 'a') : c;
}

int compare_ci(const std::string& a, const std::string& b) {
    const size_t n = a.size() < b.size() ? a.size() : b.size();
    for (size_t i = 0; i < n; ++i) {
        const unsigned char ca = lower_ascii(static_cast<unsigned char>(a[i]));
        const unsigned char cb = lower_ascii(static_cast<unsigned char>(b[i]));
        if (ca < cb) return -1;
        if (ca > cb) return 1;
    }
    if (a.size() < b.size()) return -1;
    if (a.size() > b.size()) return 1;
    return 0;
}

std::string lower_copy(const std::string& s) {
    std::string out = s;
    for (char& c : out) c = static_cast<char>(lower_ascii(static_cast<unsigned char>(c)));
    return out;
}

std::string dedup_key(const std::string& name, const std::string& uninstall) {
    std::string k = lower_copy(name);
    k.push_back('\x1f');
    k += lower_copy(uninstall);
    return k;
}

void collect_root(HKEY root, REGSAM view, std::vector<Entry>& out, std::vector<std::string>& seen) {
    HKEY uninstall = nullptr;
    if (RegOpenKeyExW(root, L"SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall", 0,
                      KEY_READ | view, &uninstall) != ERROR_SUCCESS) {
        return;
    }
    DWORD idx = 0;
    while (out.size() < kMaxRawEntries) {
        wchar_t sub_name[512];
        DWORD cch = 512;
        const LONG er = RegEnumKeyExW(uninstall, idx, sub_name, &cch, nullptr, nullptr, nullptr, nullptr);
        if (er == ERROR_NO_MORE_ITEMS) break;
        if (er != ERROR_SUCCESS) {
            if (er == ERROR_MORE_DATA) {
                ++idx;
                continue;
            }
            break;
        }
        ++idx;
        HKEY sub = nullptr;
        if (RegOpenKeyExW(uninstall, sub_name, 0, KEY_READ | view, &sub) != ERROR_SUCCESS || !sub) continue;

        std::wstring disp;
        bool keep = read_string(sub, L"DisplayName", disp) && !disp.empty();
        if (keep && flag_is_one(sub, L"SystemComponent")) keep = false;
        if (keep) {
            // Update patches / language packs point at a parent product; skip the noise.
            std::wstring parent;
            if (read_string(sub, L"ParentKeyName", parent) && !parent.empty()) keep = false;
        }
        std::wstring un;
        if (keep) {
            keep = read_string(sub, L"UninstallString", un) && !un.empty();
        }
        if (keep) {
            std::wstring quiet;
            std::wstring icon;
            std::wstring loc;
            std::wstring ver;
            std::wstring pub;
            read_string(sub, L"QuietUninstallString", quiet);
            read_string(sub, L"DisplayIcon", icon);
            read_string(sub, L"InstallLocation", loc);
            read_string(sub, L"DisplayVersion", ver);
            read_string(sub, L"Publisher", pub);

            Entry e;
            e.name = to_utf8(disp);
            e.uninstall = to_utf8(un);
            e.quiet = to_utf8(quiet);
            e.icon = to_utf8(icon);
            e.install_location = to_utf8(loc);
            e.version = to_utf8(ver);
            e.publisher = to_utf8(pub);

            if (!e.name.empty() && !e.uninstall.empty()) {
                const std::string key = dedup_key(e.name, e.uninstall);
                bool dup = false;
                for (const std::string& s : seen) {
                    if (s == key) {
                        dup = true;
                        break;
                    }
                }
                if (!dup) {
                    seen.push_back(key);
                    out.push_back(std::move(e));
                }
            }
        }
        RegCloseKey(sub);
    }
    RegCloseKey(uninstall);
}

int32_t refresh_cache() {
    std::vector<Entry> all;
    std::vector<std::string> seen;
    all.reserve(256);
    seen.reserve(256);
    collect_root(HKEY_LOCAL_MACHINE, KEY_WOW64_64KEY, all, seen);
    collect_root(HKEY_LOCAL_MACHINE, KEY_WOW64_32KEY, all, seen);
    collect_root(HKEY_CURRENT_USER, KEY_WOW64_64KEY, all, seen);

    std::sort(all.begin(), all.end(), [](const Entry& a, const Entry& b) {
        const int c = compare_ci(a.name, b.name);
        if (c != 0) return c < 0;
        const int u = compare_ci(a.uninstall, b.uninstall);
        if (u != 0) return u < 0;
        return a.name < b.name;
    });
    if (all.size() > static_cast<size_t>(kMaxEntries)) {
        all.resize(static_cast<size_t>(kMaxEntries));
    }
    g_entries.swap(all);
    return static_cast<int32_t>(g_entries.size());
}

int32_t write_raw(const std::string& s, uint8_t* out, size_t cap) {
    if (!out) return -1;
    if (cap < s.size()) return -1;
    if (!s.empty()) std::memcpy(out, s.data(), s.size());
    return static_cast<int32_t>(s.size());
}

int32_t write_field(int32_t index, int which, uint8_t* out, size_t cap) {
    if (index < 0 || static_cast<size_t>(index) >= g_entries.size()) return -1;
    const Entry& e = g_entries[static_cast<size_t>(index)];
    switch (which) {
        case 0: return write_raw(e.name, out, cap);
        case 1: return write_raw(e.uninstall, out, cap);
        case 2: return write_raw(e.quiet, out, cap);
        case 3: return write_raw(e.icon, out, cap);
        case 4: return write_raw(e.version, out, cap);
        case 5: return write_raw(e.publisher, out, cap);
        case 6: return write_raw(e.install_location, out, cap);
        default: return -1;
    }
}

} // namespace

extern "C" {

// Re-reads the three Uninstall roots into the cache. Read-only; returns the entry count.
__declspec(dllexport) int32_t tb_uninst_refresh() {
    try {
        return refresh_cache();
    } catch (...) {
        g_entries.clear();
        return -1;
    }
}

__declspec(dllexport) int32_t tb_uninst_count() {
    try {
        return static_cast<int32_t>(g_entries.size());
    } catch (...) {
        return -1;
    }
}

__declspec(dllexport) int32_t tb_uninst_name(int32_t index, uint8_t* out, size_t cap) {
    try {
        return write_field(index, 0, out, cap);
    } catch (...) {
        return -1;
    }
}

// Raw UninstallString as data. This function never executes it.
__declspec(dllexport) int32_t tb_uninst_uninstall_cmd(int32_t index, uint8_t* out, size_t cap) {
    try {
        return write_field(index, 1, out, cap);
    } catch (...) {
        return -1;
    }
}

__declspec(dllexport) int32_t tb_uninst_quiet_cmd(int32_t index, uint8_t* out, size_t cap) {
    try {
        return write_field(index, 2, out, cap);
    } catch (...) {
        return -1;
    }
}

__declspec(dllexport) int32_t tb_uninst_icon(int32_t index, uint8_t* out, size_t cap) {
    try {
        return write_field(index, 3, out, cap);
    } catch (...) {
        return -1;
    }
}

__declspec(dllexport) int32_t tb_uninst_version(int32_t index, uint8_t* out, size_t cap) {
    try {
        return write_field(index, 4, out, cap);
    } catch (...) {
        return -1;
    }
}

__declspec(dllexport) int32_t tb_uninst_publisher(int32_t index, uint8_t* out, size_t cap) {
    try {
        return write_field(index, 5, out, cap);
    } catch (...) {
        return -1;
    }
}

// Extension for the S3 uninstall matcher (rule 3: shared install folder check).
__declspec(dllexport) int32_t tb_uninst_install_location(int32_t index, uint8_t* out, size_t cap) {
    try {
        return write_field(index, 6, out, cap);
    } catch (...) {
        return -1;
    }
}

} // extern "C"
