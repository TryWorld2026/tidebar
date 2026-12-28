// PRD-ID: B-01 (UWP remainder)
// UWP / MSIX packaged-app host for Tidebar's Start menu.
//
// Enumerates the current user's installed packages through WinRT
// Windows.Management.Deployment.PackageManager, reads each package's AppxManifest.xml from
// Package.InstalledLocation().Path() with a small string parser to collect its
// <Application Id="..."> entries, builds AUMIDs `<PackageFamilyName>!<ApplicationId>` and
// exposes them over a plain C ABI (`tb_uwp_*`):
//   * tb_uwp_refresh()  re-enumerates and caches (sorted by display name, deduped, cap 256)
//   * tb_uwp_count()    cached entry count
//   * tb_uwp_name(i, out, cap)   UTF-8 display name, bytes written (>=0) or -1
//   * tb_uwp_aumid(i, out, cap)  UTF-8 AUMID, bytes written (>=0) or -1
//   * tb_uwp_launch(i)  launches entry i via IApplicationActivationManager::ActivateApplication
//                        (AO_NONE), returns 1 on success, 0 on failure / out of range
//
// C++/WinRT projected types delete operator new, so the PackageManager is created on the
// stack inside refresh() and WinRT objects never outlive the call; the cache is plain
// std::wstring data guarded by an SRWLOCK. Every export is noexcept-safe across the boundary.
//
// IApplicationActivationManager's CLSID/IID are mirrored locally (uuid.lib-free, same pattern
// as win/launcher.cpp's shell-link GUIDs) so no extra link library is required.

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif

#include <cstdint>
#include <cstddef>
#include <yvals_core.h>
#include <algorithm>
#include <cwctype>
#include <memory>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <vector>
#pragma push_macro("_HAS_CXX20")
#undef _HAS_CXX20
#define _HAS_CXX20 0
#include <chrono>
#include <cwchar>
#include <cstring>
#pragma pop_macro("_HAS_CXX20")

#include <windows.h>
#include <objbase.h>
#include <shobjidl.h>

#include <version>
#ifdef __cpp_lib_format
#undef __cpp_lib_format
#endif
#include <winrt/base.h>
#include <winrt/Windows.Foundation.h>
#include <winrt/Windows.Foundation.Collections.h>
#include <winrt/Windows.ApplicationModel.h>
#include <winrt/Windows.ApplicationModel.Core.h>
#include <winrt/Windows.Storage.h>
#include <winrt/Windows.Management.Deployment.h>

namespace {

constexpr int32_t kMaxEntries = 256;
constexpr size_t kMaxManifestBytes = 4u * 1024u * 1024u;

// Local GUID mirrors (no uuid.lib dependency): ApplicationActivationManager / interface.
const CLSID kClsidApplicationActivationManager = {
    0x45ba127d, 0x10a8, 0x46ea, {0x8a, 0xb7, 0x56, 0xea, 0x90, 0x78, 0x94, 0xfc}};
const IID kIidApplicationActivationManager = {
    0x2e941141, 0x7f97, 0x4756, {0xba, 0x1d, 0x9d, 0xec, 0xde, 0x89, 0x4a, 0x3d}};

struct Entry {
    std::wstring name;
    std::wstring aumid;
};

SRWLOCK g_lock = SRWLOCK_INIT;
std::vector<Entry> g_entries;

struct SrwGuard {
    SRWLOCK* lock;
    explicit SrwGuard(SRWLOCK* l) : lock(l) { AcquireSRWLockExclusive(lock); }
    ~SrwGuard() { ReleaseSRWLockExclusive(lock); }
    SrwGuard(const SrwGuard&) = delete;
    SrwGuard& operator=(const SrwGuard&) = delete;
};

struct SrwSharedGuard {
    SRWLOCK* lock;
    explicit SrwSharedGuard(SRWLOCK* l) : lock(l) { AcquireSRWLockShared(lock); }
    ~SrwSharedGuard() { ReleaseSRWLockShared(lock); }
    SrwSharedGuard(const SrwSharedGuard&) = delete;
    SrwSharedGuard& operator=(const SrwSharedGuard&) = delete;
};

thread_local bool t_winrt_ready = false;

// Joins a WinRT apartment once. Existing MTA/STA (comp_host initializes WinRT) is accepted.
void ensure_winrt() {
    if (t_winrt_ready) return;
    try {
        winrt::init_apartment(winrt::apartment_type::multi_threaded);
    } catch (winrt::hresult_error const&) {
        // RPC_E_CHANGED_MODE and friends: the thread already has an apartment.
    } catch (...) {
    }
    t_winrt_ready = true;
}

// ---- string helpers (UTF-8 <-> UTF-16, ASCII lowercase, trimming) ----

std::string to_utf8(const std::wstring& w) {
    if (w.empty()) return {};
    const int n = WideCharToMultiByte(CP_UTF8, 0, w.data(), static_cast<int>(w.size()), nullptr, 0, nullptr, nullptr);
    if (n <= 0) return {};
    std::string s(static_cast<size_t>(n), '\0');
    WideCharToMultiByte(CP_UTF8, 0, w.data(), static_cast<int>(w.size()), s.data(), n, nullptr, nullptr);
    return s;
}

std::wstring from_utf8(const std::string& s) {
    if (s.empty()) return {};
    const int n = MultiByteToWideChar(CP_UTF8, 0, s.data(), static_cast<int>(s.size()), nullptr, 0);
    if (n <= 0) return {};
    std::wstring w(static_cast<size_t>(n), L'\0');
    MultiByteToWideChar(CP_UTF8, 0, s.data(), static_cast<int>(s.size()), w.data(), n);
    return w;
}

std::wstring trim_ws(const std::wstring& s) {
    size_t a = 0;
    size_t b = s.size();
    while (a < b && (s[a] == L' ' || s[a] == L'\t' || s[a] == L'\r' || s[a] == L'\n')) ++a;
    while (b > a && (s[b - 1] == L' ' || s[b - 1] == L'\t' || s[b - 1] == L'\r' || s[b - 1] == L'\n')) --b;
    return s.substr(a, b - a);
}

std::wstring lower_wide(const std::wstring& s) {
    std::wstring r = s;
    for (wchar_t& c : r) c = static_cast<wchar_t>(std::towlower(c));
    return r;
}

bool starts_with_ci_w(const std::wstring& s, const wchar_t* prefix) {
    const size_t n = std::wcslen(prefix);
    if (s.size() < n) return false;
    return _wcsnicmp(s.c_str(), prefix, n) == 0;
}

// Unresolved resource markers are not user-facing names.
bool unresolved_resource(const std::wstring& s) {
    if (s.empty()) return true;
    return starts_with_ci_w(s, L"ms-resource:") || starts_with_ci_w(s, L"@");
}

// Resolve a WinRT / manifest display string to a clean user-facing name, or empty.
std::wstring clean_name(const std::wstring& raw) {
    std::wstring t = trim_ws(raw);
    if (unresolved_resource(t)) return {};
    return t;
}

// Last-resort fallback for manifests whose DisplayName is an unresolved resource key:
// strip the `ms-resource:` prefix / URI path and use the trailing key when it is readable.
std::wstring stripped_resource_name(const std::wstring& raw) {
    std::wstring t = trim_ws(raw);
    if (t.empty()) return {};
    if (starts_with_ci_w(t, L"ms-resource:")) {
        t = trim_ws(t.substr(12));
        while (!t.empty() && t.front() == L'/') t.erase(t.begin());
        const size_t slash = t.find_last_of(L'/');
        if (slash != std::wstring::npos) t = t.substr(slash + 1);
    }
    // Reject leftover URI-ish / empty keys.
    if (t.empty() || t.find(L':') != std::wstring::npos || t.find(L'/') != std::wstring::npos) return {};
    if (unresolved_resource(t)) return {};
    return t;
}

bool valid_aumid(const std::wstring& aumid) {
    const size_t bang = aumid.find(L'!');
    if (bang == std::wstring::npos || bang == 0 || bang + 1 >= aumid.size()) return false;
    for (size_t i = 0; i < aumid.size(); ++i) {
        const wchar_t c = aumid[i];
        if (c == L'!') {
            if (i != bang) return false;  // only one separator
        } else if (c <= L' ') {
            return false;
        }
    }
    return true;
}

std::string lower_ascii(std::string s) {
    for (char& c : s) {
        if (c >= 'A' && c <= 'Z') c = static_cast<char>(c - 'A' + 'a');
    }
    return s;
}

// Decode the five XML entities that can appear inside manifest attribute values.
std::string decode_entities(const std::string& in) {
    std::string out;
    out.reserve(in.size());
    for (size_t i = 0; i < in.size();) {
        if (in[i] == '&') {
            if (in.compare(i, 5, "&amp;") == 0) { out.push_back('&'); i += 5; continue; }
            if (in.compare(i, 4, "&lt;") == 0) { out.push_back('<'); i += 4; continue; }
            if (in.compare(i, 4, "&gt;") == 0) { out.push_back('>'); i += 4; continue; }
            if (in.compare(i, 6, "&quot;") == 0) { out.push_back('"'); i += 6; continue; }
            if (in.compare(i, 6, "&apos;") == 0) { out.push_back('\''); i += 6; continue; }
        }
        out.push_back(in[i]);
        ++i;
    }
    return out;
}

// Reads the value of attribute `want` (case-insensitive) from one start tag body, or "".
// Handles single/double quotes and whitespace around '='. Never matches substrings of
// longer attribute names because the name must start after whitespace.
std::string attr_value(const std::string& tag, const char* want) {
    const size_t wlen = std::strlen(want);
    size_t i = 1;  // skip '<'
    while (i < tag.size()) {
        while (i < tag.size() && (tag[i] == ' ' || tag[i] == '\t' || tag[i] == '\r' || tag[i] == '\n')) ++i;
        if (i >= tag.size()) break;
        if (tag[i] == '>' || tag[i] == '/') break;
        const size_t name_start = i;
        while (i < tag.size() && tag[i] != '=' && tag[i] != ' ' && tag[i] != '\t'
               && tag[i] != '\r' && tag[i] != '\n' && tag[i] != '>' && tag[i] != '/') {
            ++i;
        }
        const std::string name = tag.substr(name_start, i - name_start);
        while (i < tag.size() && (tag[i] == ' ' || tag[i] == '\t' || tag[i] == '\r' || tag[i] == '\n')) ++i;
        if (i >= tag.size() || tag[i] != '=') {
            // Valueless attribute (rare); move on.
            if (i < tag.size() && tag[i] == '>') break;
            if (i == name_start) ++i;
            continue;
        }
        ++i;  // '='
        while (i < tag.size() && (tag[i] == ' ' || tag[i] == '\t' || tag[i] == '\r' || tag[i] == '\n')) ++i;
        if (i >= tag.size()) break;
        std::string value;
        if (tag[i] == '"' || tag[i] == '\'') {
            const char q = tag[i];
            ++i;
            const size_t vs = i;
            while (i < tag.size() && tag[i] != q) ++i;
            value = tag.substr(vs, i - vs);
            if (i < tag.size()) ++i;
        } else {
            const size_t vs = i;
            while (i < tag.size() && tag[i] != ' ' && tag[i] != '\t' && tag[i] != '\r' && tag[i] != '\n'
                   && tag[i] != '>' && tag[i] != '/') {
                ++i;
            }
            value = tag.substr(vs, i - vs);
        }
        if (name.size() == wlen && _stricmp(name.c_str(), want) == 0) {
            return decode_entities(value);
        }
    }
    return {};
}

struct ManifestApp {
    std::string id;
    std::string executable;
    std::string entrypoint;
    std::string display_name;
};

// Finds every `<Application ...>` open tag in AppxManifest.xml and extracts its attributes.
// Pure string parsing: avoids any XML library; ignores `<Applications>` (plural).
std::vector<ManifestApp> parse_manifest_apps(const std::string& xml) {
    std::vector<ManifestApp> apps;
    size_t pos = 0;
    while (pos < xml.size()) {
        const size_t hit = xml.find("<Application", pos);
        if (hit == std::string::npos) break;
        const size_t after = hit + 12;  // len("<Application")
        if (after >= xml.size()) break;
        const char nc = xml[after];
        if (!(nc == ' ' || nc == '\t' || nc == '\r' || nc == '\n' || nc == '>' || nc == '/')) {
            pos = after;
            continue;
        }
        // Find the end of the start tag (respecting quotes) so a '>' inside an attribute is safe.
        size_t i = after;
        char quote = 0;
        while (i < xml.size()) {
            const char c = xml[i];
            if (quote) {
                if (c == quote) quote = 0;
            } else if (c == '"' || c == '\'') {
                quote = c;
            } else if (c == '>') {
                break;
            }
            ++i;
        }
        if (i >= xml.size()) break;
        const std::string tag = xml.substr(hit, i - hit + 1);
        pos = i + 1;
        ManifestApp app;
        app.id = attr_value(tag, "Id");
        app.executable = attr_value(tag, "Executable");
        app.entrypoint = attr_value(tag, "EntryPoint");
        app.display_name = attr_value(tag, "DisplayName");
        if (app.id.empty()) continue;
        // No entry point at all (resource-only / extension-only <Application>): skip.
        if (app.executable.empty() && app.entrypoint.empty()) continue;
        apps.push_back(std::move(app));
    }
    return apps;
}

std::string read_file_utf8(const std::wstring& path, size_t max_bytes) {
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) return {};
    LARGE_INTEGER sz{};
    if (!GetFileSizeEx(h, &sz) || sz.QuadPart <= 0 || sz.QuadPart > static_cast<LONGLONG>(max_bytes)) {
        CloseHandle(h);
        return {};
    }
    std::string out(static_cast<size_t>(sz.QuadPart), '\0');
    size_t got_total = 0;
    while (got_total < out.size()) {
        DWORD got = 0;
        if (!ReadFile(h, out.data() + got_total, static_cast<DWORD>(out.size() - got_total), &got, nullptr) || got == 0) {
            break;
        }
        got_total += got;
    }
    CloseHandle(h);
    out.resize(got_total);
    // Strip a UTF-8 BOM if present.
    if (out.size() >= 3 && static_cast<unsigned char>(out[0]) == 0xEF
        && static_cast<unsigned char>(out[1]) == 0xBB && static_cast<unsigned char>(out[2]) == 0xBF) {
        out.erase(0, 3);
    }
    return out;
}

std::wstring app_display_from_manifest(const ManifestApp& app) {
    std::string d = app.display_name;
    if (d.empty()) return {};
    return clean_name(from_utf8(d));
}

// Package descriptor collected on the WinRT thread; its AppxManifest.xml is read + parsed
// on worker threads (WinRT objects are never touched off the calling thread).
struct PkgInfo {
    std::wstring family;
    std::wstring id_name;
    std::wstring loc_path;
    std::wstring pkg_raw;
    std::wstring pkg_disp;
    std::vector<ManifestApp> apps;
    std::vector<std::wstring> loc_names;
};

struct ManifestJob {
    PkgInfo* infos;
    size_t begin;
    size_t end;
};

DWORD WINAPI manifest_worker(LPVOID param) {
    const ManifestJob* job = static_cast<const ManifestJob*>(param);
    for (size_t i = job->begin; i < job->end; ++i) {
        PkgInfo& info = job->infos[i];
        if (info.loc_path.empty()) continue;
        const std::string xml = read_file_utf8(info.loc_path + L"\\AppxManifest.xml", kMaxManifestBytes);
        if (xml.empty()) continue;
        info.apps = parse_manifest_apps(xml);
    }
    return 0;
}

// Reads + parses manifests for every descriptor in parallel (up to 6 worker threads); falls
// back to an inline loop for small batches. Reading ~100 packaged AppxManifest.xml files
// serially costs >1 s due to WindowsApps I/O; 6 threads cut it to ~a few hundred ms.
void read_manifests_parallel(std::vector<PkgInfo>& infos) {
    const size_t n = infos.size();
    if (n == 0) return;
    if (n < 12) {
        ManifestJob job{infos.data(), 0, n};
        manifest_worker(&job);
        return;
    }
    const size_t workers = n < 48 ? 3 : 6;
    std::vector<HANDLE> threads;
    std::vector<ManifestJob> jobs;
    threads.reserve(workers);
    jobs.reserve(workers);
    const size_t chunk = (n + workers - 1) / workers;
    for (size_t w = 0; w < workers; ++w) {
        const size_t b = w * chunk;
        if (b >= n) break;
        const size_t e = (b + chunk < n) ? (b + chunk) : n;
        jobs.push_back(ManifestJob{infos.data(), b, e});
    }
    for (size_t i = 0; i < jobs.size(); ++i) {
        HANDLE h = CreateThread(nullptr, 0, manifest_worker, &jobs[i], 0, nullptr);
        if (h) threads.push_back(h);
    }
    if (threads.empty()) {
        // Thread creation failed: do everything inline.
        ManifestJob job{infos.data(), 0, n};
        manifest_worker(&job);
        return;
    }
    WaitForMultipleObjects(static_cast<DWORD>(threads.size()), threads.data(), TRUE, INFINITE);
    for (HANDLE h : threads) CloseHandle(h);
}

bool pkg_is_candidate(const winrt::Windows::ApplicationModel::Package& pkg) {
    try {
        if (pkg.IsFramework()) return false;
        if (pkg.IsResourcePackage()) return false;
        bool stub = false;
        try {
            stub = pkg.IsStub();
        } catch (...) {
            stub = false;
        }
        if (stub) return false;
    } catch (...) {
        return false;
    }
    return true;
}

// Collects every launchable UWP entry; pure WinRT + manifest parsing, never throws.
std::vector<Entry> enumerate_uwp() {
    std::vector<Entry> out;
    try {
        ensure_winrt();
        winrt::Windows::Management::Deployment::PackageManager pm;
        winrt::Windows::Foundation::Collections::IIterable<winrt::Windows::ApplicationModel::Package> packages =
            pm.FindPackagesForUser(L"");

        // Pass 1: filter packages and collect path + display metadata (WinRT on this thread only).
        std::vector<PkgInfo> infos;
        infos.reserve(128);
        for (auto const& pkg : packages) {
            try {
                if (!pkg_is_candidate(pkg)) continue;
                const std::wstring family = std::wstring(pkg.Id().FamilyName().c_str());
                if (family.empty()) continue;
                std::wstring loc_path;
                try {
                    loc_path = std::wstring(pkg.InstalledLocation().Path().c_str());
                } catch (...) {
                    loc_path.clear();
                }
                if (loc_path.empty()) continue;
                PkgInfo info;
                info.family = family;
                info.id_name = std::wstring(pkg.Id().Name().c_str());
                info.loc_path = std::move(loc_path);
                try {
                    info.pkg_raw = std::wstring(pkg.DisplayName().c_str());
                } catch (...) {
                    info.pkg_raw.clear();
                }
                info.pkg_disp = clean_name(info.pkg_raw);
                infos.push_back(std::move(info));
            } catch (...) {
                // One bad package must not stop enumeration.
            }
        }
        if (infos.empty()) return out;

        // Pass 2: read + parse all manifests on worker threads (no WinRT calls off-thread).
        read_manifests_parallel(infos);

        // Pass 3: localized AppListEntry names only for packages whose other names are blank.
        std::unordered_map<std::wstring, size_t> needs_localized;
        for (size_t i = 0; i < infos.size(); ++i) {
            const PkgInfo& info = infos[i];
            if (info.apps.empty()) continue;
            // Only multi-app packages (need distinct names) or packages whose own display
            // name is unresolved need the slower AppListEntry localized-name lookup.
            if (info.pkg_disp.empty() || info.apps.size() > 1) needs_localized[info.family] = i;
        }
        if (!needs_localized.empty()) {
            for (auto const& pkg : packages) {
                try {
                    std::wstring family = std::wstring(pkg.Id().FamilyName().c_str());
                    auto it = needs_localized.find(family);
                    if (it == needs_localized.end()) continue;
                    PkgInfo& info = infos[it->second];
                    std::vector<std::wstring> localized;
                    try {
                        auto list = pkg.GetAppListEntries();
                        const uint32_t n = list.Size();
                        localized.reserve(n);
                        for (uint32_t i = 0; i < n; ++i) {
                            try {
                                localized.push_back(clean_name(std::wstring(list.GetAt(i).DisplayInfo().DisplayName().c_str())));
                            } catch (...) {
                                localized.push_back(L"");
                            }
                        }
                    } catch (...) {
                        localized.clear();
                    }
                    // Best-effort positional alignment with the manifest's <Application> order.
                    info.loc_names = std::move(localized);
                } catch (...) {
                }
            }
        }

        // Pass 4: build AUMIDs + display names.
        for (PkgInfo& info : infos) {
            if (info.apps.empty()) continue;
            for (size_t i = 0; i < info.apps.size(); ++i) {
                const ManifestApp& app = info.apps[i];
                if (app.id.empty()) continue;
                std::wstring aumid = info.family + L"!" + from_utf8(app.id);
                if (!valid_aumid(aumid)) continue;

                std::wstring name;
                if (i < info.loc_names.size() && !info.loc_names[i].empty()) name = info.loc_names[i];
                if (name.empty()) name = app_display_from_manifest(app);
                if (name.empty()) name = info.pkg_disp;
                if (name.empty()) name = stripped_resource_name(from_utf8(app.display_name));
                if (name.empty()) name = stripped_resource_name(info.pkg_raw);
                if (name.empty()) name = info.id_name;
                if (name.empty()) name = from_utf8(app.id);
                if (name.empty()) continue;
                out.push_back(Entry{name, aumid});
            }
        }
    } catch (...) {
        // WinRT / PackageManager unavailable: return whatever was collected (usually empty).
    }

    std::sort(out.begin(), out.end(), [](const Entry& a, const Entry& b) {
        const std::wstring la = lower_wide(a.name);
        const std::wstring lb = lower_wide(b.name);
        const int c = la.compare(lb);
        if (c != 0) return c < 0;
        return _wcsicmp(a.aumid.c_str(), b.aumid.c_str()) < 0;
    });

    std::vector<Entry> uniq;
    uniq.reserve(out.size());
    std::unordered_set<std::wstring> seen_names;
    std::unordered_set<std::wstring> seen_ids;
    for (Entry& e : out) {
        const std::wstring nl = lower_wide(e.name);
        const std::wstring il = lower_wide(e.aumid);
        if (nl.empty() || seen_names.count(nl) || seen_ids.count(il)) continue;
        seen_names.insert(nl);
        seen_ids.insert(il);
        uniq.push_back(std::move(e));
        if (uniq.size() >= static_cast<size_t>(kMaxEntries)) break;
    }
    return uniq;
}

int32_t write_utf8(const std::wstring& w, uint8_t* out, size_t cap) {
    if (!out) return -1;
    const std::string s = to_utf8(w);
    if (s.size() > cap) return -1;
    if (!s.empty()) std::memcpy(out, s.data(), s.size());
    return static_cast<int32_t>(s.size());
}

} // namespace

extern "C" {

// Re-enumerates the current user's UWP apps into the cache. Returns the entry count (<=256).
__declspec(dllexport) int32_t tb_uwp_refresh() {
    try {
        std::vector<Entry> fresh = enumerate_uwp();
        SrwGuard guard(&g_lock);
        g_entries = std::move(fresh);
        return static_cast<int32_t>(g_entries.size());
    } catch (...) {
        return 0;
    }
}

// Number of entries from the last tb_uwp_refresh().
__declspec(dllexport) int32_t tb_uwp_count() {
    SrwSharedGuard guard(&g_lock);
    return static_cast<int32_t>(g_entries.size());
}

// UTF-8 display name of entry i; returns bytes written (>=0), -1 for invalid index / small cap.
__declspec(dllexport) int32_t tb_uwp_name(int32_t i, uint8_t* out, size_t cap) {
    if (i < 0) return -1;
    SrwSharedGuard guard(&g_lock);
    if (static_cast<size_t>(i) >= g_entries.size()) return -1;
    return write_utf8(g_entries[static_cast<size_t>(i)].name, out, cap);
}

// UTF-8 AUMID (`<FamilyName>!<AppId>`) of entry i; bytes written (>=0) or -1.
__declspec(dllexport) int32_t tb_uwp_aumid(int32_t i, uint8_t* out, size_t cap) {
    if (i < 0) return -1;
    SrwSharedGuard guard(&g_lock);
    if (static_cast<size_t>(i) >= g_entries.size()) return -1;
    return write_utf8(g_entries[static_cast<size_t>(i)].aumid, out, cap);
}

// Launches cached entry i through IApplicationActivationManager::ActivateApplication(AO_NONE).
// Returns 1 when the activation call succeeded, 0 on failure / invalid index.
__declspec(dllexport) int32_t tb_uwp_launch(int32_t i) {
    try {
        if (i < 0) return 0;
        std::wstring aumid;
        {
            SrwSharedGuard guard(&g_lock);
            if (static_cast<size_t>(i) >= g_entries.size()) return 0;
            aumid = g_entries[static_cast<size_t>(i)].aumid;
        }
        if (!valid_aumid(aumid)) return 0;

        bool uninit = false;
        const HRESULT co = CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED | COINIT_DISABLE_OLE1DDE);
        uninit = (co == S_OK || co == S_FALSE);
        IApplicationActivationManager* mgr = nullptr;
        HRESULT hr = CoCreateInstance(kClsidApplicationActivationManager, nullptr, CLSCTX_LOCAL_SERVER,
                                      kIidApplicationActivationManager, reinterpret_cast<void**>(&mgr));
        int32_t ok = 0;
        if (SUCCEEDED(hr) && mgr) {
            DWORD pid = 0;
            hr = mgr->ActivateApplication(aumid.c_str(), nullptr, AO_NONE, &pid);
            ok = SUCCEEDED(hr) ? 1 : 0;
            mgr->Release();
        }
        if (uninit) CoUninitialize();
        return ok;
    } catch (...) {
        return 0;
    }
}

} // extern "C"
