// PRD-ID: E-02
// Synchronous WinHTTP GET helper for the optional weather island.
// Plain C ABI (see src/weather_bridge.blood):
//   int32_t tb_http_get(const uint8_t* url, size_t url_len,
//                       uint8_t* out, size_t out_cap, int32_t timeout_ms);
//   int32_t tb_http_status_code(void);
// Returns bytes written (>= 0), or a negative error code:
//   -1 invalid arguments, -2 WinHTTP open failed, -3 connect failed,
//   -4 request creation failed, -5 send/receive failed, -6 HTTP status failed
//   (non-2xx; the status is still readable through tb_http_status_code()),
//   -7 read failed, -8 response does not fit in out_cap, -9 timed out,
//   -10 malformed/unsupported URL, -11 internal failure.
// Requires winhttp.lib.

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include "native.h"

#include <winhttp.h>

#include <cstdint>
#include <cstddef>
#include <string>

#ifndef WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY
#define WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY 4
#endif

namespace {

enum : int32_t {
    kErrArgs = -1,
    kErrOpen = -2,
    kErrConnect = -3,
    kErrRequest = -4,
    kErrSend = -5,
    kErrStatus = -6,
    kErrRead = -7,
    kErrTooSmall = -8,
    kErrTimeout = -9,
    kErrUrl = -10,
    kErrInternal = -11,
};

constexpr DWORD kDefaultTimeoutMs = 8000;

int32_t g_last_status = 0;

struct WinHttpHandle {
    HINTERNET h = nullptr;
    explicit WinHttpHandle(HINTERNET handle = nullptr) noexcept : h(handle) {}
    ~WinHttpHandle() {
        if (h) WinHttpCloseHandle(h);
    }
    WinHttpHandle(const WinHttpHandle&) = delete;
    WinHttpHandle& operator=(const WinHttpHandle&) = delete;
};

DWORD clamp_timeout(int32_t timeout_ms) {
    if (timeout_ms <= 0) return kDefaultTimeoutMs;
    if (timeout_ms > 60000) return 60000;
    return static_cast<DWORD>(timeout_ms);
}

bool is_timeout_error() {
    return GetLastError() == ERROR_WINHTTP_TIMEOUT;
}

int32_t last_error_as(int32_t fallback) {
    return is_timeout_error() ? static_cast<int32_t>(kErrTimeout) : fallback;
}

// Shrinks every WinHTTP operation timeout to the remaining overall budget.
bool apply_remaining_timeout(HINTERNET handle, ULONGLONG deadline) {
    const ULONGLONG now = GetTickCount64();
    if (now >= deadline) return false;
    ULONGLONG rem = deadline - now;
    if (rem > 60000) rem = 60000;
    const int ms = static_cast<int>(rem < 1 ? 1 : rem);
    if (!WinHttpSetTimeouts(handle, ms, ms, ms, ms)) return false;
    return true;
}

std::wstring utf8_to_wide(const uint8_t* data, size_t len) {
    if (!data || len == 0 || len > static_cast<size_t>(0x7FFFFFFF)) return std::wstring();
    const auto* chars = reinterpret_cast<const char*>(data);
    const int in_len = static_cast<int>(len);
    const int need = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, chars, in_len, nullptr, 0);
    if (need <= 0) return std::wstring();
    std::wstring out(static_cast<size_t>(need), L'\0');
    const int got = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, chars, in_len, out.data(), need);
    if (got <= 0) return std::wstring();
    out.resize(static_cast<size_t>(got));
    return out;
}

int32_t http_get_impl(const uint8_t* url_data, size_t url_len, uint8_t* out, size_t out_cap,
                      int32_t timeout_ms) {
    if (!url_data || url_len == 0) return kErrArgs;
    if (out_cap > 0 && !out) return kErrArgs;

    const ULONGLONG start = GetTickCount64();
    const DWORD total_ms = clamp_timeout(timeout_ms);
    const ULONGLONG deadline = start + static_cast<ULONGLONG>(total_ms);

    std::wstring url = utf8_to_wide(url_data, url_len);
    if (url.empty()) return kErrUrl;

    wchar_t host_buf[512];
    wchar_t path_buf[2048];
    wchar_t extra_buf[2048];
    URL_COMPONENTS uc{};
    uc.dwStructSize = sizeof(uc);
    uc.lpszHostName = host_buf;
    uc.dwHostNameLength = static_cast<DWORD>(sizeof(host_buf) / sizeof(host_buf[0]));
    uc.lpszUrlPath = path_buf;
    uc.dwUrlPathLength = static_cast<DWORD>(sizeof(path_buf) / sizeof(path_buf[0]));
    uc.lpszExtraInfo = extra_buf;
    uc.dwExtraInfoLength = static_cast<DWORD>(sizeof(extra_buf) / sizeof(extra_buf[0]));
    if (!WinHttpCrackUrl(url.c_str(), static_cast<DWORD>(url.size()), 0, &uc)) return kErrUrl;

    if (uc.dwHostNameLength == 0) return kErrUrl;
    const bool secure = uc.nScheme != INTERNET_SCHEME_HTTP;
    if (uc.nScheme != INTERNET_SCHEME_HTTP && uc.nScheme != INTERNET_SCHEME_HTTPS) return kErrUrl;

    std::wstring host(uc.lpszHostName, uc.dwHostNameLength);
    std::wstring target(uc.lpszUrlPath, uc.dwUrlPathLength);
    if (uc.dwExtraInfoLength > 0) target.append(uc.lpszExtraInfo, uc.dwExtraInfoLength);
    if (target.empty()) target = L"/";
    if (target[0] != L'/') target.insert(target.begin(), L'/');

    const INTERNET_PORT port = uc.nPort != 0 ? static_cast<INTERNET_PORT>(uc.nPort)
                                             : static_cast<INTERNET_PORT>(secure ? INTERNET_DEFAULT_HTTPS_PORT
                                                                                 : INTERNET_DEFAULT_HTTP_PORT);

    WinHttpHandle session(WinHttpOpen(L"Tidebar/0.1 (weather)", WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY,
                                      WINHTTP_NO_PROXY_NAME, WINHTTP_NO_PROXY_BYPASS, 0));
    if (!session.h) {
        session.h = WinHttpOpen(L"Tidebar/0.1 (weather)", WINHTTP_ACCESS_TYPE_DEFAULT_PROXY,
                                WINHTTP_NO_PROXY_NAME, WINHTTP_NO_PROXY_BYPASS, 0);
    }
    if (!session.h) return last_error_as(kErrOpen);

    if (!apply_remaining_timeout(session.h, deadline)) return kErrTimeout;

    WinHttpHandle connect(WinHttpConnect(session.h, host.c_str(), port, 0));
    if (!connect.h) return last_error_as(kErrConnect);

    DWORD flags = secure ? WINHTTP_FLAG_SECURE : 0;
    WinHttpHandle request(WinHttpOpenRequest(connect.h, L"GET", target.c_str(), nullptr, WINHTTP_NO_REFERER,
                                             WINHTTP_DEFAULT_ACCEPT_TYPES, flags));
    if (!request.h) return last_error_as(kErrRequest);

    static const wchar_t kAccept[] = L"Accept: application/json\r\n";
    WinHttpAddRequestHeaders(request.h, kAccept, static_cast<DWORD>(-1),
                             WINHTTP_ADDREQ_FLAG_ADD | WINHTTP_ADDREQ_FLAG_REPLACE);

    if (!apply_remaining_timeout(request.h, deadline)) return kErrTimeout;
    if (!WinHttpSendRequest(request.h, WINHTTP_NO_ADDITIONAL_HEADERS, 0, WINHTTP_NO_REQUEST_DATA, 0, 0, 0)) {
        return last_error_as(kErrSend);
    }
    if (!apply_remaining_timeout(request.h, deadline)) return kErrTimeout;
    if (!WinHttpReceiveResponse(request.h, nullptr)) return last_error_as(kErrSend);

    DWORD status = 0;
    DWORD status_size = static_cast<DWORD>(sizeof(status));
    if (!WinHttpQueryHeaders(request.h, WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER,
                             WINHTTP_HEADER_NAME_BY_INDEX, &status, &status_size, WINHTTP_NO_HEADER_INDEX)) {
        return last_error_as(kErrStatus);
    }
    g_last_status = static_cast<int32_t>(status);
    if (status < 200 || status >= 300) return kErrStatus;

    size_t total = 0;
    for (;;) {
        if (!apply_remaining_timeout(request.h, deadline)) return kErrTimeout;
        DWORD avail = 0;
        if (!WinHttpQueryDataAvailable(request.h, &avail)) return last_error_as(kErrRead);
        if (avail == 0) break;
        if (total >= out_cap) return kErrTooSmall;
        const size_t remain = out_cap - total;
        const DWORD want = remain < static_cast<size_t>(avail) ? static_cast<DWORD>(remain) : avail;
        if (want == 0) return kErrTooSmall;
        if (avail > want) return kErrTooSmall;
        DWORD got = 0;
        if (!WinHttpReadData(request.h, out + total, want, &got)) return last_error_as(kErrRead);
        if (got == 0) break;
        total += got;
        if (total > 2147483647u) return kErrTooSmall;
    }
    return static_cast<int32_t>(total);
}

} // namespace

extern "C" {

__declspec(dllexport) int32_t tb_http_get(const uint8_t* url_utf8, size_t url_len, uint8_t* out,
                                          size_t out_cap, int32_t timeout_ms) {
    g_last_status = 0;
    try {
        return http_get_impl(url_utf8, url_len, out, out_cap, timeout_ms);
    } catch (...) {
        return kErrInternal;
    }
}

__declspec(dllexport) int32_t tb_http_status_code() {
    return g_last_status;
}

} // extern "C"
