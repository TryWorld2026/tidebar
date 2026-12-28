// PRD-ID: E-03
// Wallpaper changer native backend (plain C ABI, see src/wallpaper_bridge.blood):
//  - set a specific image file as the desktop wallpaper;
//  - advance to the next wallpaper (IDesktopWallpaper slideshow advance, with a
//    rotation fallback over %APPDATA%\Tidebar\wallpapers);
//  - query the current wallpaper path as UTF-8;
//  - set the wallpaper fit mode (fill / fit / stretch / center) through the
//    HKCU\Control Panel\Desktop WallpaperStyle + TileWallpaper values.
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
// IDesktopWallpaper / CLSID_DesktopWallpaper live behind the WIN8+ SDK guard in mingw's
// shobjidl.h, so request the Win10 target before including any Windows header.
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00
#endif
#ifndef NTDDI_VERSION
#define NTDDI_VERSION 0x0A000000
#endif
#include "native.h"

#include <shobjidl.h>
#include <objbase.h>

#include <algorithm>
#include <cstring>
#include <cwchar>
#include <string>
#include <vector>

namespace {

template <class T>
struct Com {
    T* p = nullptr;
    ~Com() {
        if (p) p->Release();
    }
    T** put() { return &p; }
    T* get() const { return p; }
    T* operator->() const { return p; }
    explicit operator bool() const { return p != nullptr; }
};

struct CoScope {
    bool uninit = false;
    CoScope() {
        HRESULT hr = CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED | COINIT_DISABLE_OLE1DDE);
        uninit = (hr == S_OK || hr == S_FALSE);
    }
    ~CoScope() {
        if (uninit) CoUninitialize();
    }
};

bool utf8_to_wide(const uint8_t* data, size_t len, std::wstring& out) {
    if (!data || len == 0) return false;
    int n = MultiByteToWideChar(CP_UTF8, 0, reinterpret_cast<const char*>(data), static_cast<int>(len), nullptr, 0);
    if (n <= 0) return false;
    out.assign(static_cast<size_t>(n), L'\0');
    return MultiByteToWideChar(CP_UTF8, 0, reinterpret_cast<const char*>(data), static_cast<int>(len), out.data(), n) == n;
}

bool wide_to_utf8(const std::wstring& in, std::string& out) {
    if (in.empty()) return false;
    int n = WideCharToMultiByte(CP_UTF8, 0, in.data(), static_cast<int>(in.size()), nullptr, 0, nullptr, nullptr);
    if (n <= 0) return false;
    out.assign(static_cast<size_t>(n), '\0');
    return WideCharToMultiByte(CP_UTF8, 0, in.data(), static_cast<int>(in.size()), out.data(), n, nullptr, nullptr) == n;
}

bool spi_set_wallpaper(const std::wstring& path) {
    if (path.empty()) return false;
    return SystemParametersInfoW(SPI_SETDESKWALLPAPER, 0, const_cast<wchar_t*>(path.c_str()),
                                 SPIF_UPDATEINIFILE | SPIF_SENDCHANGE) != FALSE;
}

std::wstring wallpaper_from_com(IDesktopWallpaper* wp) {
    std::wstring out;
    if (!wp) return out;
    LPWSTR p = nullptr;
    HRESULT hr = wp->GetWallpaper(nullptr, &p);
    if (SUCCEEDED(hr) && p && p[0]) out.assign(p);
    if (p) CoTaskMemFree(p);
    return out;
}

std::wstring current_wallpaper_w() {
    std::wstring cur;
    {
        CoScope co;
        Com<IDesktopWallpaper> wp;
        HRESULT hr = CoCreateInstance(CLSID_DesktopWallpaper, nullptr, CLSCTX_INPROC_SERVER, IID_PPV_ARGS(wp.put()));
        if (SUCCEEDED(hr) && wp) cur = wallpaper_from_com(wp.get());
    }
    if (cur.empty()) {
        wchar_t buf[32768];
        buf[0] = L'\0';
        if (SystemParametersInfoW(SPI_GETDESKWALLPAPER, static_cast<UINT>(std::size(buf)), buf, 0) != FALSE) {
            cur.assign(buf);
        }
    }
    return cur;
}

std::wstring wallpaper_dir() {
    wchar_t buf[32768];
    DWORD n = GetEnvironmentVariableW(L"APPDATA", buf, static_cast<DWORD>(std::size(buf)));
    if (n == 0 || n >= std::size(buf)) return L"";
    std::wstring d(buf, n);
    while (!d.empty() && (d.back() == L'\\' || d.back() == L'/')) d.pop_back();
    d += L"\\Tidebar\\wallpapers";
    return d;
}

bool has_image_ext(const std::wstring& name) {
    const size_t dot = name.find_last_of(L'.');
    if (dot == std::wstring::npos) return false;
    std::wstring ext = name.substr(dot);
    for (wchar_t& c : ext) {
        if (c >= L'A' && c <= L'Z') c = static_cast<wchar_t>(c - L'A' + L'a');
    }
    return ext == L".jpg" || ext == L".jpeg" || ext == L".jfif" || ext == L".png" ||
           ext == L".bmp" || ext == L".gif" || ext == L".webp";
}

std::vector<std::wstring> list_wallpapers(const std::wstring& dir) {
    std::vector<std::wstring> out;
    if (dir.empty()) return out;
    const std::wstring pattern = dir + L"\\*";
    WIN32_FIND_DATAW fd{};
    HANDLE h = FindFirstFileW(pattern.c_str(), &fd);
    if (h == INVALID_HANDLE_VALUE) return out;
    do {
        if ((fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) != 0) continue;
        std::wstring name(fd.cFileName);
        if (!has_image_ext(name)) continue;
        out.push_back(dir + L"\\" + name);
    } while (FindNextFileW(h, &fd) != FALSE);
    FindClose(h);
    std::sort(out.begin(), out.end(), [](const std::wstring& a, const std::wstring& b) {
        return _wcsicmp(a.c_str(), b.c_str()) < 0;
    });
    return out;
}

bool reg_set_sz(HKEY key, const wchar_t* name, const wchar_t* value) {
    const DWORD bytes = static_cast<DWORD>((wcslen(value) + 1) * sizeof(wchar_t));
    return RegSetValueExW(key, name, 0, REG_SZ, reinterpret_cast<const BYTE*>(value), bytes) == ERROR_SUCCESS;
}

} // namespace

extern "C" {

// Sets the given UTF-8 image file as the desktop wallpaper. Returns 1 on success.
__declspec(dllexport) int32_t tb_wp_set_file(const uint8_t* path_utf8, size_t len) {
    try {
        if (!path_utf8 || len == 0) return 0;
        std::wstring path;
        if (!utf8_to_wide(path_utf8, len, path)) return 0;
        const DWORD attr = GetFileAttributesW(path.c_str());
        if (attr == INVALID_FILE_ATTRIBUTES || (attr & FILE_ATTRIBUTE_DIRECTORY) != 0) return 0;
        return spi_set_wallpaper(path) ? 1 : 0;
    } catch (...) {
        return 0;
    }
}

// Advances the desktop wallpaper: IDesktopWallpaper::AdvanceWallpaper first (Windows
// slideshow), otherwise rotates through the images in %APPDATA%\Tidebar\wallpapers.
// Returns 1 when a wallpaper change was made, 0 otherwise.
__declspec(dllexport) int32_t tb_wp_next() {
    try {
        bool advanced = false;
        {
            CoScope co;
            Com<IDesktopWallpaper> wp;
            HRESULT hr = CoCreateInstance(CLSID_DesktopWallpaper, nullptr, CLSCTX_INPROC_SERVER, IID_PPV_ARGS(wp.put()));
            if (SUCCEEDED(hr) && wp) {
                const std::wstring before = wallpaper_from_com(wp.get());
                hr = wp->AdvanceSlideshow(nullptr, DSD_FORWARD);
                if (SUCCEEDED(hr)) {
                    const std::wstring after = wallpaper_from_com(wp.get());
                    if (!after.empty() && _wcsicmp(after.c_str(), before.c_str()) != 0) advanced = true;
                }
            }
        }
        if (advanced) return 1;

        const std::vector<std::wstring> files = list_wallpapers(wallpaper_dir());
        if (files.empty()) return 0;
        const std::wstring cur = current_wallpaper_w();
        size_t pick = 0;
        if (!cur.empty()) {
            for (size_t i = 0; i < files.size(); ++i) {
                if (_wcsicmp(files[i].c_str(), cur.c_str()) == 0) {
                    pick = (i + 1) % files.size();
                    break;
                }
            }
        }
        return spi_set_wallpaper(files[pick]) ? 1 : 0;
    } catch (...) {
        return 0;
    }
}

// Writes the current wallpaper path as UTF-8 (no NUL). With out == nullptr or cap == 0
// returns the required byte count; returns 0 when no wallpaper path is available and -1
// on failure (including a too-small buffer).
__declspec(dllexport) int32_t tb_wp_current(uint8_t* out, size_t cap) {
    try {
        const std::wstring cur = current_wallpaper_w();
        if (cur.empty()) return 0;
        std::string utf8;
        if (!wide_to_utf8(cur, utf8)) return -1;
        const size_t need = utf8.size();
        if (need > static_cast<size_t>(INT32_MAX)) return -1;
        if (!out || cap == 0) return static_cast<int32_t>(need);
        if (cap < need) return -1;
        std::memcpy(out, utf8.data(), need);
        return static_cast<int32_t>(need);
    } catch (...) {
        return -1;
    }
}

// Sets the wallpaper fit mode: 0 fill, 1 fit, 2 stretch, 3 center. Writes WallpaperStyle
// and TileWallpaper under HKCU\Control Panel\Desktop, then refreshes the current wallpaper
// with SPI_SETDESKWALLPAPER. Returns 1 on success.
__declspec(dllexport) int32_t tb_wp_fit(int32_t mode) {
    try {
        const wchar_t* style = nullptr;
        switch (mode) {
            case 0: style = L"10"; break; // fill
            case 1: style = L"6"; break;  // fit
            case 2: style = L"2"; break;  // stretch
            case 3: style = L"0"; break;  // center
            default: return 0;
        }
        HKEY key = nullptr;
        LONG rc = RegCreateKeyExW(HKEY_CURRENT_USER, L"Control Panel\\Desktop", 0, nullptr, 0, KEY_SET_VALUE, nullptr, &key, nullptr);
        if (rc != ERROR_SUCCESS || !key) return 0;
        const bool ok = reg_set_sz(key, L"WallpaperStyle", style) && reg_set_sz(key, L"TileWallpaper", L"0");
        RegCloseKey(key);
        if (!ok) return 0;
        const std::wstring cur = current_wallpaper_w();
        if (!cur.empty()) {
            // Best-effort refresh so the new fit mode applies immediately; the registry
            // values persist even when the refresh call cannot run (e.g. no wallpaper set).
            (void)spi_set_wallpaper(cur);
        }
        return 1;
    } catch (...) {
        return 0;
    }
}

} // extern "C"
