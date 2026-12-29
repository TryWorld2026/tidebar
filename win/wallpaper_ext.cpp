// PRD-ID: E-03, X-10
// Read-only / pure-memory helpers for the wallpaper panel (standalone C++20 TU, plain C ABI).
// This translation unit NEVER changes the desktop wallpaper: it only enumerates image file
// names in a folder, parses hex colours and queries the current wallpaper path read-only
// (SystemParametersInfoW(SPI_GETDESKWALLPAPER)). Applying a wallpaper stays in the existing
// write path (win/wallpaper.cpp: tb_wp_set_file / tb_wp_fit / tb_wp_next).
//
// All exports take raw address/length pairs (uint64_t) so Blood can pass (ptr_addr, len)
// for strings and an output buffer's (ptr, cap) without ever passing a Blood `str` directly:
//
//   int32_t tb_wpx_list_images(uint64_t dir_addr, uint64_t dir_len,
//                              uint64_t out_addr, uint64_t out_cap);
//     - `dir_addr`/`dir_len`: UTF-8 folder path (no NUL).
//     - `out_addr`/`out_cap`: output buffer; receives the relative file names joined by '\n'
//       (no trailing newline).
//     - Enumerates regular files directly inside `dir` (non-recursive), skips directories,
//       "." / ".." and hidden/system files, keeps only .jpg/.jpeg/.png/.bmp/.webp
//       (case-insensitive), sorts by file name ascending (case-insensitive, ordinal
//       tie-break) and keeps at most 200 entries.
//     - Returns the number of names written (0..200), or a negative code:
//         -1 bad arguments / invalid UTF-8 / path too long,
//         -2 folder missing or unreadable,
//         -3 output buffer too small (nothing is written; no overflow).
//
//   int32_t tb_wpx_parse_color(uint64_t hex_addr, uint64_t hex_len);
//     - Accepts exactly "RRGGBB" or "#RRGGBB" (6 hex digits, upper or lower case).
//     - Returns 0x000000..0xFFFFFF on success (0 is valid pure black), -1 on malformed input.
//
//   int32_t tb_wpx_current(uint64_t out_addr, uint64_t out_cap);
//     - Read-only SPI_GETDESKWALLPAPER query; writes the current wallpaper path as UTF-8
//       (no NUL) into out. Returns the byte count written (>= 0; 0 when no path is set),
//       -1 for bad arguments / insufficient capacity / conversion failure, -2 when the
//       SPI query itself failed.
//
// Self-contained TU (does not include native.h, no iostream/locale, no global non-trivial
// objects) so it compiles both into dist/tidebar.exe (package.blood c_sources) and into the
// standalone probe. Requires only user32 (already linked by Tidebar).

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>

#include <algorithm>
#include <cstdint>
#include <cstring>
#include <cwchar>
#include <string>
#include <vector>

namespace {

constexpr int32_t kErrArgs = -1;
constexpr int32_t kErrDir = -2;
constexpr int32_t kErrSmall = -3;
constexpr int32_t kErrQuery = -2;

constexpr size_t kMaxEntries = 200;
constexpr size_t kMaxDirChars = 32000;
constexpr size_t kWallpaperBufChars = 32768;

bool has_nul(const uint8_t* data, size_t len) {
    for (size_t i = 0; i < len; ++i) {
        if (data[i] == 0) return true;
    }
    return false;
}

bool utf8_to_wide(const uint8_t* data, size_t len, std::wstring& out) {
    if (!data || len == 0) return false;
    if (len > 0x7FFFFFFF) return false;
    const int n = MultiByteToWideChar(CP_UTF8, 0, reinterpret_cast<const char*>(data),
                                      static_cast<int>(len), nullptr, 0);
    if (n <= 0) return false;
    out.assign(static_cast<size_t>(n), L'\0');
    return MultiByteToWideChar(CP_UTF8, 0, reinterpret_cast<const char*>(data),
                               static_cast<int>(len), out.data(), n) == n;
}

bool wide_to_utf8(const std::wstring& in, std::string& out) {
    if (in.empty()) return false;
    const int n = WideCharToMultiByte(CP_UTF8, 0, in.data(), static_cast<int>(in.size()),
                                      nullptr, 0, nullptr, nullptr);
    if (n <= 0) return false;
    out.assign(static_cast<size_t>(n), '\0');
    return WideCharToMultiByte(CP_UTF8, 0, in.data(), static_cast<int>(in.size()),
                               out.data(), n, nullptr, nullptr) == n;
}

wchar_t lower_w(wchar_t c) {
    if (c >= L'A' && c <= L'Z') return static_cast<wchar_t>(c - L'A' + L'a');
    return c;
}

bool has_image_ext(const std::wstring& name) {
    const size_t dot = name.find_last_of(L'.');
    if (dot == std::wstring::npos || dot == 0 || dot + 1 >= name.size()) return false;
    std::wstring ext = name.substr(dot + 1);
    for (wchar_t& c : ext) c = lower_w(c);
    return ext == L"jpg" || ext == L"jpeg" || ext == L"png" || ext == L"bmp" || ext == L"webp";
}

bool is_skipped_attr(DWORD attr) {
    if ((attr & FILE_ATTRIBUTE_DIRECTORY) != 0) return true;
    if ((attr & FILE_ATTRIBUTE_HIDDEN) != 0) return true;
    if ((attr & FILE_ATTRIBUTE_SYSTEM) != 0) return true;
    return false;
}

int32_t list_images_impl(const uint8_t* dir, size_t dir_len, uint8_t* out, size_t out_cap) {
    if (!dir || dir_len == 0 || !out || out_cap == 0) return kErrArgs;
    if (has_nul(dir, dir_len)) return kErrArgs;
    std::wstring wdir;
    if (!utf8_to_wide(dir, dir_len, wdir)) return kErrArgs;
    while (wdir.size() > 1 && (wdir.back() == L'\\' || wdir.back() == L'/')) {
        // keep a drive root like "C:\" intact; strip trailing separators elsewhere
        if (wdir.size() == 3 && wdir[1] == L':') break;
        wdir.pop_back();
    }
    if (wdir.size() > kMaxDirChars) return kErrArgs;

    const DWORD attr = GetFileAttributesW(wdir.c_str());
    if (attr == INVALID_FILE_ATTRIBUTES) return kErrDir;
    if ((attr & FILE_ATTRIBUTE_DIRECTORY) == 0) return kErrDir;

    std::wstring pattern = wdir;
    if (pattern.empty() || pattern.back() != L'\\') pattern.push_back(L'\\');
    pattern.push_back(L'*');

    WIN32_FIND_DATAW fd{};
    HANDLE h = FindFirstFileW(pattern.c_str(), &fd);
    if (h == INVALID_HANDLE_VALUE) return kErrDir;

    std::vector<std::wstring> names;
    do {
        if (is_skipped_attr(fd.dwFileAttributes)) continue;
        const wchar_t* fn = fd.cFileName;
        if (!fn || fn[0] == L'\0') continue;
        if (wcscmp(fn, L".") == 0 || wcscmp(fn, L"..") == 0) continue;
        std::wstring name(fn);
        if (!has_image_ext(name)) continue;
        names.push_back(std::move(name));
    } while (FindNextFileW(h, &fd) != FALSE);
    FindClose(h);

    std::sort(names.begin(), names.end(), [](const std::wstring& a, const std::wstring& b) {
        const int c = _wcsicmp(a.c_str(), b.c_str());
        if (c != 0) return c < 0;
        return a < b;
    });
    if (names.size() > kMaxEntries) names.resize(kMaxEntries);

    std::string joined;
    for (size_t i = 0; i < names.size(); ++i) {
        std::string utf8;
        if (!wide_to_utf8(names[i], utf8)) return kErrArgs;
        if (i > 0) joined.push_back('\n');
        joined.append(utf8);
    }
    if (joined.size() > out_cap) return kErrSmall;
    if (!joined.empty()) std::memcpy(out, joined.data(), joined.size());
    return static_cast<int32_t>(names.size());
}

int32_t parse_color_impl(const uint8_t* hex, size_t len) {
    if (!hex || len == 0) return kErrArgs;
    size_t start = 0;
    if (len == 7) {
        if (hex[0] != '#') return -1;
        start = 1;
    } else if (len != 6) {
        return -1;
    }
    int32_t value = 0;
    for (size_t i = 0; i < 6; ++i) {
        const uint8_t c = hex[start + i];
        int32_t d = -1;
        if (c >= '0' && c <= '9') d = c - '0';
        else if (c >= 'a' && c <= 'f') d = c - 'a' + 10;
        else if (c >= 'A' && c <= 'F') d = c - 'A' + 10;
        if (d < 0) return -1;
        value = value * 16 + d;
    }
    return value;
}

int32_t current_impl(uint8_t* out, size_t out_cap) {
    if (!out || out_cap == 0) return kErrArgs;
    wchar_t buf[kWallpaperBufChars];
    buf[0] = L'\0';
    if (SystemParametersInfoW(SPI_GETDESKWALLPAPER, static_cast<UINT>(kWallpaperBufChars),
                              buf, 0) == FALSE) {
        return kErrQuery;
    }
    buf[kWallpaperBufChars - 1] = L'\0';
    if (buf[0] == L'\0') return 0;
    std::wstring path(buf);
    std::string utf8;
    if (!wide_to_utf8(path, utf8)) return kErrArgs;
    if (utf8.size() > out_cap) return kErrArgs;
    std::memcpy(out, utf8.data(), utf8.size());
    return static_cast<int32_t>(utf8.size());
}

} // namespace

extern "C" {

__declspec(dllexport) int32_t tb_wpx_list_images(uint64_t dir_addr, uint64_t dir_len,
                                                 uint64_t out_addr, uint64_t out_cap) {
    try {
        return list_images_impl(reinterpret_cast<const uint8_t*>(dir_addr),
                                static_cast<size_t>(dir_len),
                                reinterpret_cast<uint8_t*>(out_addr),
                                static_cast<size_t>(out_cap));
    } catch (...) {
        return kErrArgs;
    }
}

__declspec(dllexport) int32_t tb_wpx_parse_color(uint64_t hex_addr, uint64_t hex_len) {
    try {
        return parse_color_impl(reinterpret_cast<const uint8_t*>(hex_addr),
                                static_cast<size_t>(hex_len));
    } catch (...) {
        return kErrArgs;
    }
}

__declspec(dllexport) int32_t tb_wpx_current(uint64_t out_addr, uint64_t out_cap) {
    try {
        return current_impl(reinterpret_cast<uint8_t*>(out_addr),
                            static_cast<size_t>(out_cap));
    } catch (...) {
        return kErrArgs;
    }
}

} // extern "C"
