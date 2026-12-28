// win/launch_ext.cpp — PRD-ID X-06 (S3e): launcher extended actions (standalone TU).
// Self-contained Win32 C++20, pure C ABI (`tb_launch_*`), no `native.h`, no WinRT.
//
// Exports (UTF-8 path in (ptr_addr, byte_len)):
//   tb_launch_open_as  -> ShellExecuteExW("runas")  (UAC elevation on an existing file)
//   tb_launch_open_new -> ShellExecuteW("open")     (new instance of an existing file)
//   tb_launch_reveal   -> explorer.exe /select,"<path>" (reveal in Explorer)
//
// SAFETY: every export trims/validates the path with GetFileAttributesW BEFORE calling
// any shell API. Missing files, empty strings, whitespace and over-long paths return 0
// immediately — no system error dialog, no UAC prompt, no shell call. open_as additionally
// rejects directories and sets SEE_MASK_FLAG_NO_UI so a failed elevation never pops a box.
// Nothing runs on load; no file is created or modified; no process is waited on.
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#include <shellapi.h>
#include <cstddef>
#include <cstdint>
#include <string>

namespace {

std::wstring from_utf8(const uint8_t* p, size_t n) {
    if (!p || n == 0) return {};
    const int need = MultiByteToWideChar(CP_UTF8, 0, reinterpret_cast<const char*>(p), static_cast<int>(n), nullptr, 0);
    if (need <= 0) return {};
    std::wstring w(static_cast<size_t>(need), L'\0');
    MultiByteToWideChar(CP_UTF8, 0, reinterpret_cast<const char*>(p), static_cast<int>(n), w.data(), need);
    return w;
}

// Trim ASCII spaces/tabs/CR/LF and strip one pair of surrounding double quotes.
std::wstring trim_path(std::wstring s) {
    size_t a = 0, b = s.size();
    while (a < b && (s[a] == L' ' || s[a] == L'\t' || s[a] == L'\r' || s[a] == L'\n')) ++a;
    while (b > a && (s[b - 1] == L' ' || s[b - 1] == L'\t' || s[b - 1] == L'\r' || s[b - 1] == L'\n')) --b;
    s = s.substr(a, b - a);
    if (s.size() >= 2 && s.front() == L'"' && s.back() == L'"') s = s.substr(1, s.size() - 2);
    return s;
}

// Decodes and validates a UTF-8 path argument. *ok = false for empty / too-long / invalid.
std::wstring decode_path(uint64_t ptr_addr, uint64_t len, bool* ok) {
    *ok = false;
    if (ptr_addr == 0 || len == 0 || len > 4096) return {};
    std::wstring p = trim_path(from_utf8(reinterpret_cast<const uint8_t*>(static_cast<uintptr_t>(ptr_addr)),
                                         static_cast<size_t>(len)));
    if (p.empty() || p.size() > 1024) return {};
    *ok = true;
    return p;
}

// Guard: returns true only for an existing filesystem path. Missing paths must never
// reach ShellExecute* (would pop a system error dialog or a UAC prompt for a fake file).
bool existing_path(const std::wstring& p, bool require_file) {
    if (p.empty()) return false;
    const DWORD a = GetFileAttributesW(p.c_str());
    if (a == INVALID_FILE_ATTRIBUTES) return false;
    if (require_file && (a & FILE_ATTRIBUTE_DIRECTORY) != 0) return false;
    return true;
}

} // namespace

extern "C" {

// Elevated open (UAC "runas") on an existing file. 1 = accepted/started, 0 = missing path,
// directory, user cancelled UAC or shell failure. Never shows a system error dialog.
__declspec(dllexport) int32_t tb_launch_open_as(uint64_t ptr_addr, uint64_t len) {
    try {
        bool ok = false;
        const std::wstring p = decode_path(ptr_addr, len, &ok);
        if (!ok) return 0;
        if (!existing_path(p, true)) return 0;
        SHELLEXECUTEINFOW sei{};
        sei.cbSize = sizeof(sei);
        sei.fMask = SEE_MASK_FLAG_NO_UI;
        sei.lpVerb = L"runas";
        sei.lpFile = p.c_str();
        sei.nShow = SW_SHOWNORMAL;
        return ShellExecuteExW(&sei) ? 1 : 0;
    } catch (...) {
        return 0;
    }
}

// New instance of an existing file via ShellExecuteW("open"). 1 = started, 0 = missing/error.
__declspec(dllexport) int32_t tb_launch_open_new(uint64_t ptr_addr, uint64_t len) {
    try {
        bool ok = false;
        const std::wstring p = decode_path(ptr_addr, len, &ok);
        if (!ok) return 0;
        if (!existing_path(p, false)) return 0;
        const HINSTANCE r = ShellExecuteW(nullptr, L"open", p.c_str(), nullptr, nullptr, SW_SHOWNORMAL);
        return reinterpret_cast<INT_PTR>(r) > 32 ? 1 : 0;
    } catch (...) {
        return 0;
    }
}

// Reveal an existing file/folder in Explorer with /select,"path". 1 = started, 0 = missing/error.
__declspec(dllexport) int32_t tb_launch_reveal(uint64_t ptr_addr, uint64_t len) {
    try {
        bool ok = false;
        const std::wstring p = decode_path(ptr_addr, len, &ok);
        if (!ok) return 0;
        if (!existing_path(p, false)) return 0;
        const std::wstring args = L"/select,\"" + p + L"\"";
        const HINSTANCE r = ShellExecuteW(nullptr, L"open", L"explorer.exe", args.c_str(), nullptr, SW_SHOWNORMAL);
        return reinterpret_cast<INT_PTR>(r) > 32 ? 1 : 0;
    } catch (...) {
        return 0;
    }
}

} // extern "C"
