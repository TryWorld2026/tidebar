// PRD-ID: X-10
// Host-locked GitHub public Atom feed helper (standalone C++20 TU, plain C ABI).
//
//   int32_t tb_gh_valid_user(uint64_t user_addr, uint64_t user_len);
//   int32_t tb_gh_build_url(uint64_t user_addr, uint64_t user_len,
//                           uint64_t out_addr, uint64_t out_cap);
//   int32_t tb_gh_fetch(uint64_t user_addr, uint64_t user_len,
//                       uint64_t out_addr, uint64_t out_cap);
//
// The PRD X-10 data source is the public Atom feed `https://github.com/<user>.atom`
// (also named in docs/PRD.md privacy table and tidebar.privacy_cfg NET_GITHUB_FEED).
//
// Username rules (GitHub account name rules, checked before any network call):
//   1..39 bytes, only [A-Za-z0-9-], must not start or end with '-', no "--" run.
//   Any other byte (including NUL, '/', space, '.', multi-byte UTF-8) is rejected.
//
// tb_gh_build_url: requires a valid username; writes the URL plus a trailing NUL into
//   out[0..need] and returns need (bytes without the NUL). Errors:
//     -1 invalid username or user pointer/length (out is not touched)
//     -2 out_addr is null or out_cap is 0
//     -3 out_cap < need + 1 (out is not touched)
//
// tb_gh_fetch: gets the public feed over HTTPS only. Host/scheme/path are built here from
//   the validated username and then re-checked with WinHttpCrackUrl (INTERNET_SCHEME_HTTPS,
//   port 443, host exactly "github.com", path exactly "/<user>.atom"). It sends no
//   credentials and no extra headers beyond Accept; automatic redirects are disabled and
//   any 3xx response is refused. Each WinHTTP timeout is 3000 ms. The response body is
//   capped at 262144 bytes and the output is NUL-terminated (out_cap must hold at least
//   the body plus one NUL). Returns body bytes (without the NUL), or a negative code:
//     -1 invalid username (no WinHTTP call is made)
//     -2 out_addr is null or out_cap < 2
//     -3 WinHTTP session open failed
//     -4 connect failed
//     -5 request creation failed
//     -6 send/receive failed
//     -7 HTTP status is not 200 (and not a 3xx redirect)
//     -8 body read failed
//     -9 timed out
//     -10 URL/host/scheme/path validation failed
//     -11 internal failure
//     -12 3xx redirect refused
//     -13 response exceeds 262144 bytes (header or streamed)
//     -14 output buffer too small
//
// Self-contained TU (does not include native.h). Requires winhttp.lib, already linked by
// package.blood. No credentials and no automatic redirects are used.

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#include <winhttp.h>

#include <cstddef>
#include <cstdint>
#include <cstring>

#ifndef WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY
#define WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY 4
#endif
#ifndef WINHTTP_OPTION_REDIRECT_POLICY_NEVER
#define WINHTTP_OPTION_REDIRECT_POLICY_NEVER 3
#endif

namespace {

enum : int32_t {
    kErrUser = -1,
    kErrOutArgs = -2,
    kErrOpen = -3,
    kErrConnect = -4,
    kErrRequest = -5,
    kErrSend = -6,
    kErrStatus = -7,
    kErrRead = -8,
    kErrTimeout = -9,
    kErrUrl = -10,
    kErrInternal = -11,
    kErrRedirect = -12,
    kErrTooLarge = -13,
    kErrTooSmall = -14,
};

// tb_gh_build_url shares -1 for an invalid username and uses these two output codes.
enum : int32_t {
    kBuildErrOutArgs = -2,
    kBuildErrTooSmall = -3,
};

constexpr uint64_t kMaxUserBytes = 39;
constexpr uint64_t kMaxBodyBytes = 262144;
constexpr DWORD kTimeoutMs = 3000;
constexpr wchar_t kHost[] = L"github.com";
constexpr size_t kHostChars = 10;
constexpr char kUrlPrefix[] = "https://github.com/";
constexpr size_t kUrlPrefixLen = 19;
constexpr char kUrlSuffix[] = ".atom";
constexpr size_t kUrlSuffixLen = 5;

struct WinHttpHandle {
    HINTERNET h = nullptr;
    explicit WinHttpHandle(HINTERNET handle = nullptr) noexcept : h(handle) {}
    ~WinHttpHandle() {
        if (h) WinHttpCloseHandle(h);
    }
    WinHttpHandle(const WinHttpHandle&) = delete;
    WinHttpHandle& operator=(const WinHttpHandle&) = delete;
};

bool is_alpha_num(unsigned char c) {
    return (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9');
}

bool valid_user_bytes(const uint8_t* data, uint64_t len) {
    if (!data || len == 0 || len > kMaxUserBytes) return false;
    for (uint64_t i = 0; i < len; ++i) {
        const unsigned char c = data[i];
        if (!is_alpha_num(c) && c != '-') return false;
    }
    if (data[0] == '-' || data[len - 1] == '-') return false;
    for (uint64_t i = 1; i < len; ++i) {
        if (data[i] == '-' && data[i - 1] == '-') return false;
    }
    return true;
}

bool host_matches_github(const wchar_t* host, DWORD len) {
    if (!host || len != kHostChars) return false;
    for (DWORD i = 0; i < len; ++i) {
        wchar_t c = host[i];
        if (c >= L'A' && c <= L'Z') c = static_cast<wchar_t>(c + (L'a' - L'A'));
        if (c != kHost[i]) return false;
    }
    return true;
}

bool path_matches_user(const wchar_t* path, DWORD len, const uint8_t* user, uint64_t user_len) {
    const uint64_t want_len = 1 + user_len + kUrlSuffixLen;
    if (!path || static_cast<uint64_t>(len) != want_len) return false;
    if (path[0] != L'/') return false;
    for (uint64_t i = 0; i < user_len; ++i) {
        if (path[1 + i] != static_cast<wchar_t>(user[i])) return false;
    }
    const size_t base = static_cast<size_t>(1 + user_len);
    for (size_t i = 0; i < kUrlSuffixLen; ++i) {
        if (path[base + i] != static_cast<wchar_t>(kUrlSuffix[i])) return false;
    }
    return true;
}

bool parse_content_length(const wchar_t* text, uint64_t* out) {
    if (!text || !out) return false;
    uint64_t value = 0;
    size_t digits = 0;
    for (size_t i = 0; text[i] != L'\0'; ++i) {
        const wchar_t c = text[i];
        if (c < L'0' || c > L'9') return false;
        if (digits > 18) return false;
        value = value * 10 + static_cast<uint64_t>(c - L'0');
        ++digits;
    }
    if (digits == 0) return false;
    *out = value;
    return true;
}

int32_t last_error_as(int32_t fallback) {
    return GetLastError() == ERROR_WINHTTP_TIMEOUT ? kErrTimeout : fallback;
}

int32_t fetch_impl(const uint8_t* user, uint64_t user_len, uint8_t* out, uint64_t out_cap) {
    if (!valid_user_bytes(user, user_len)) return kErrUser;
    if (!out || out_cap < 2) return kErrOutArgs;

    // Build the fixed URL: https://github.com/<user>.atom
    char url[96];
    size_t pos = 0;
    std::memcpy(url + pos, kUrlPrefix, kUrlPrefixLen);
    pos += kUrlPrefixLen;
    for (uint64_t i = 0; i < user_len; ++i) url[pos++] = static_cast<char>(user[i]);
    std::memcpy(url + pos, kUrlSuffix, kUrlSuffixLen);
    pos += kUrlSuffixLen;
    url[pos] = '\0';

    wchar_t wurl[96];
    for (size_t i = 0; i <= pos; ++i) wurl[i] = static_cast<wchar_t>(static_cast<unsigned char>(url[i]));

    // Re-validate the parsed components before touching WinHTTP state.
    wchar_t host_buf[64] = {};
    wchar_t path_buf[128] = {};
    wchar_t extra_buf[16] = {};
    URL_COMPONENTS uc{};
    uc.dwStructSize = sizeof(uc);
    uc.lpszHostName = host_buf;
    uc.dwHostNameLength = static_cast<DWORD>(sizeof(host_buf) / sizeof(host_buf[0]));
    uc.lpszUrlPath = path_buf;
    uc.dwUrlPathLength = static_cast<DWORD>(sizeof(path_buf) / sizeof(path_buf[0]));
    uc.lpszExtraInfo = extra_buf;
    uc.dwExtraInfoLength = static_cast<DWORD>(sizeof(extra_buf) / sizeof(extra_buf[0]));
    if (!WinHttpCrackUrl(wurl, static_cast<DWORD>(pos), 0, &uc)) return kErrUrl;
    if (uc.nScheme != INTERNET_SCHEME_HTTPS) return kErrUrl;
    // WinHttpCrackUrl reports the default port (0 or 443) when the URL has no explicit port.
    if (uc.nPort != 0 && uc.nPort != 443) return kErrUrl;
    if (!host_matches_github(uc.lpszHostName, uc.dwHostNameLength)) return kErrUrl;
    if (uc.dwExtraInfoLength != 0) return kErrUrl;
    if (!path_matches_user(uc.lpszUrlPath, uc.dwUrlPathLength, user, user_len)) return kErrUrl;

    WinHttpHandle session(WinHttpOpen(L"Tidebar/0.1 (github-feed)", WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY,
                                      WINHTTP_NO_PROXY_NAME, WINHTTP_NO_PROXY_BYPASS, 0));
    if (!session.h) {
        session.h = WinHttpOpen(L"Tidebar/0.1 (github-feed)", WINHTTP_ACCESS_TYPE_DEFAULT_PROXY,
                                WINHTTP_NO_PROXY_NAME, WINHTTP_NO_PROXY_BYPASS, 0);
    }
    if (!session.h) return last_error_as(kErrOpen);

    if (!WinHttpSetTimeouts(session.h, kTimeoutMs, kTimeoutMs, kTimeoutMs, kTimeoutMs)) {
        return last_error_as(kErrOpen);
    }

    WinHttpHandle connect(WinHttpConnect(session.h, kHost, 443, 0));
    if (!connect.h) return last_error_as(kErrConnect);

    WinHttpHandle request(WinHttpOpenRequest(connect.h, L"GET", path_buf, nullptr, WINHTTP_NO_REFERER,
                                             WINHTTP_DEFAULT_ACCEPT_TYPES, WINHTTP_FLAG_SECURE));
    if (!request.h) return last_error_as(kErrRequest);

    DWORD redirect_policy = WINHTTP_OPTION_REDIRECT_POLICY_NEVER;
    if (!WinHttpSetOption(request.h, WINHTTP_OPTION_REDIRECT_POLICY, &redirect_policy,
                          sizeof(redirect_policy))) {
        return last_error_as(kErrInternal);
    }

    static const wchar_t kAccept[] = L"Accept: application/atom+xml\r\n";
    WinHttpAddRequestHeaders(request.h, kAccept, static_cast<DWORD>(-1),
                             WINHTTP_ADDREQ_FLAG_ADD | WINHTTP_ADDREQ_FLAG_REPLACE);
    WinHttpSetTimeouts(request.h, kTimeoutMs, kTimeoutMs, kTimeoutMs, kTimeoutMs);

    if (!WinHttpSendRequest(request.h, WINHTTP_NO_ADDITIONAL_HEADERS, 0, WINHTTP_NO_REQUEST_DATA, 0, 0, 0)) {
        return last_error_as(kErrSend);
    }
    if (!WinHttpReceiveResponse(request.h, nullptr)) return last_error_as(kErrSend);

    DWORD status = 0;
    DWORD status_size = static_cast<DWORD>(sizeof(status));
    if (!WinHttpQueryHeaders(request.h, WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER,
                             WINHTTP_HEADER_NAME_BY_INDEX, &status, &status_size,
                             WINHTTP_NO_HEADER_INDEX)) {
        return last_error_as(kErrStatus);
    }
    if (status >= 300 && status <= 399) return kErrRedirect;
    if (status != 200) return kErrStatus;

    wchar_t cl_buf[32] = {};
    DWORD cl_size = static_cast<DWORD>(sizeof(cl_buf));
    if (WinHttpQueryHeaders(request.h, WINHTTP_QUERY_CONTENT_LENGTH, WINHTTP_HEADER_NAME_BY_INDEX,
                            cl_buf, &cl_size, WINHTTP_NO_HEADER_INDEX)) {
        uint64_t declared = 0;
        if (parse_content_length(cl_buf, &declared)) {
            if (declared > kMaxBodyBytes) return kErrTooLarge;
            if (declared + 1 > out_cap) return kErrTooSmall;
        }
    }

    uint64_t total = 0;
    for (;;) {
        DWORD avail = 0;
        if (!WinHttpQueryDataAvailable(request.h, &avail)) return last_error_as(kErrRead);
        if (avail == 0) break;
        if (static_cast<uint64_t>(avail) > kMaxBodyBytes - total) return kErrTooLarge;
        if (total >= out_cap - 1) return kErrTooSmall;
        const uint64_t room = out_cap - 1 - total;
        if (static_cast<uint64_t>(avail) > room) return kErrTooSmall;
        DWORD got = 0;
        if (!WinHttpReadData(request.h, out + total, avail, &got)) return last_error_as(kErrRead);
        if (got == 0) break;
        if (got > avail) return last_error_as(kErrRead);
        total += got;
        if (total > kMaxBodyBytes) return kErrTooLarge;
    }
    out[total] = '\0';
    return static_cast<int32_t>(total);
}

} // namespace

extern "C" {

__declspec(dllexport) int32_t tb_gh_valid_user(uint64_t user_addr, uint64_t user_len) {
    const auto* user = reinterpret_cast<const uint8_t*>(user_addr);
    return valid_user_bytes(user, user_len) ? 1 : 0;
}

__declspec(dllexport) int32_t tb_gh_build_url(uint64_t user_addr, uint64_t user_len,
                                              uint64_t out_addr, uint64_t out_cap) {
    const auto* user = reinterpret_cast<const uint8_t*>(user_addr);
    if (!valid_user_bytes(user, user_len)) return kErrUser;
    auto* out = reinterpret_cast<uint8_t*>(out_addr);
    if (!out || out_cap == 0) return kBuildErrOutArgs;
    const uint64_t need = kUrlPrefixLen + user_len + kUrlSuffixLen;
    if (out_cap < need + 1) return kBuildErrTooSmall;
    std::memcpy(out, kUrlPrefix, kUrlPrefixLen);
    std::memcpy(out + kUrlPrefixLen, user, static_cast<size_t>(user_len));
    std::memcpy(out + kUrlPrefixLen + user_len, kUrlSuffix, kUrlSuffixLen);
    out[need] = '\0';
    return static_cast<int32_t>(need);
}

__declspec(dllexport) int32_t tb_gh_fetch(uint64_t user_addr, uint64_t user_len,
                                          uint64_t out_addr, uint64_t out_cap) {
    try {
        return fetch_impl(reinterpret_cast<const uint8_t*>(user_addr), user_len,
                          reinterpret_cast<uint8_t*>(out_addr), out_cap);
    } catch (...) {
        return kErrInternal;
    }
}

} // extern "C"
