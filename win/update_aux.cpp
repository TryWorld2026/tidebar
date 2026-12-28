// PRD-ID: X-11 ④, M7
// Self-update native safety primitives for Tidebar (tb_up_*).
// Standalone C++20 TU: pure Win32 kernel32 only (no COM, no resources, no native.h, no new
// link libraries). Every function catches all C++ exceptions at the C ABI boundary.
//
// File layout beside the installed executable `<exe>` (a full path like
// `C:\...\dist\tidebar.exe`):
//   <exe>.new   staged, fully downloaded + SHA-256 verified candidate
//   <exe>.old   backup created by swap() (PRD wording: `.bak`)
//   <exe>.bad   rolled-back bad binary, deleted best-effort after a successful rollback
//
// Exports:
//   tb_up_sha256_file(path, out_hex, cap) -> 64 (lower-case hex + NUL) | -1
//   tb_up_stage_ready(exe)                -> 1 when <exe>.new is a non-empty regular file
//   tb_up_copy_new(src, exe)              -> 1 copied src -> <exe>.new (overwrites stale .new)
//   tb_up_swap(exe)                       -> 1 swapped <exe>->.old, .new-><exe>; 0 untouched/restored
//   tb_up_rollback(exe)                   -> 1 when <exe>.old restored over <exe>; 0 when no backup
//   tb_up_commit(exe)                     -> 1 when <exe>.old deleted; 0 when no backup
//   tb_up_launch_detached(exe)            -> 1 new detached process started; 0 failed
//
// Paths are UTF-8 (addr, len) and converted with MultiByteToWideChar(CP_UTF8). Paths ending
// in `.old` / `.new` (or `.old.exe` / `.new.exe`) are rejected so primitives can never nest
// backups of backups. An optional leading `\\?\` long-path prefix is not added automatically.
//
// SHA-256 is a plain FIPS 180-2 implementation (no BCrypt / bcrypt.lib dependency) verified
// against the NIST vectors in tools/verify-update-aux.py.

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>

#include <cstdint>
#include <cstring>
#include <string>
#include <vector>

namespace {

constexpr wchar_t kSuffixNew[] = L".new";
constexpr wchar_t kSuffixOld[] = L".old";
constexpr wchar_t kSuffixBad[] = L".bad";
constexpr DWORD kIoChunk = 64 * 1024;
constexpr size_t kMaxPathBytes = 32768;
constexpr size_t kSha256HexLen = 64;
constexpr size_t kSha256HexCap = kSha256HexLen + 1;

// ---- UTF-8 <-> UTF-16 path helpers ----

bool path_to_wide(uint64_t addr, uint64_t len, std::wstring& out) {
    out.clear();
    if (addr == 0 || len == 0 || len > kMaxPathBytes) return false;
    const char* p = reinterpret_cast<const char*>(static_cast<uintptr_t>(addr));
    const int need = MultiByteToWideChar(CP_UTF8, 0, p, static_cast<int>(len), nullptr, 0);
    if (need <= 0) return false;
    out.resize(static_cast<size_t>(need));
    if (MultiByteToWideChar(CP_UTF8, 0, p, static_cast<int>(len), out.data(), need) != need) {
        out.clear();
        return false;
    }
    return !out.empty();
}

wchar_t lower_w(wchar_t c) {
    return (c >= L'A' && c <= L'Z') ? static_cast<wchar_t>(c + (L'a' - L'A')) : c;
}

bool ends_with_ci(const std::wstring& s, const wchar_t* suffix) {
    const size_t n = wcslen(suffix);
    if (s.size() < n) return false;
    const size_t off = s.size() - n;
    for (size_t i = 0; i < n; ++i) {
        if (lower_w(s[off + i]) != lower_w(suffix[i])) return false;
    }
    return true;
}

// Validates an installed-exe path: non-empty, a file path (no trailing separator/dot), and
// never one of our own staging/backup suffixes.
bool valid_exe_path(uint64_t addr, uint64_t len, std::wstring& out) {
    if (!path_to_wide(addr, len, out)) return false;
    const wchar_t last = out.back();
    if (last == L'\\' || last == L'/' || last == L'.') return false;
    if (ends_with_ci(out, kSuffixOld) || ends_with_ci(out, kSuffixNew)) return false;
    if (ends_with_ci(out, L".old.exe") || ends_with_ci(out, L".new.exe")) return false;
    return true;
}

// True when `path` is an existing regular file; `size` receives its byte length.
bool regular_file(const std::wstring& path, uint64_t& size) {
    size = 0;
    WIN32_FILE_ATTRIBUTE_DATA info{};
    if (!GetFileAttributesExW(path.c_str(), GetFileExInfoStandard, &info)) return false;
    if ((info.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) != 0) return false;
    size = (static_cast<uint64_t>(info.nFileSizeHigh) << 32) | static_cast<uint64_t>(info.nFileSizeLow);
    return true;
}

// ---- SHA-256 (FIPS 180-2) ----

constexpr uint32_t kSha256K[64] = {
    0x428a2f98u, 0x71374491u, 0xb5c0fbcfu, 0xe9b5dba5u, 0x3956c25bu, 0x59f111f1u, 0x923f82a4u,
    0xab1c5ed5u, 0xd807aa98u, 0x12835b01u, 0x243185beu, 0x550c7dc3u, 0x72be5d74u, 0x80deb1feu,
    0x9bdc06a7u, 0xc19bf174u, 0xe49b69c1u, 0xefbe4786u, 0x0fc19dc6u, 0x240ca1ccu, 0x2de92c6fu,
    0x4a7484aau, 0x5cb0a9dcu, 0x76f988dau, 0x983e5152u, 0xa831c66du, 0xb00327c8u, 0xbf597fc7u,
    0xc6e00bf3u, 0xd5a79147u, 0x06ca6351u, 0x14292967u, 0x27b70a85u, 0x2e1b2138u, 0x4d2c6dfcu,
    0x53380d13u, 0x650a7354u, 0x766a0abbu, 0x81c2c92eu, 0x92722c85u, 0xa2bfe8a1u, 0xa81a664bu,
    0xc24b8b70u, 0xc76c51a3u, 0xd192e819u, 0xd6990624u, 0xf40e3585u, 0x106aa070u, 0x19a4c116u,
    0x1e376c08u, 0x2748774cu, 0x34b0bcb5u, 0x391c0cb3u, 0x4ed8aa4au, 0x5b9cca4fu, 0x682e6ff3u,
    0x748f82eeu, 0x78a5636fu, 0x84c87814u, 0x8cc70208u, 0x90befffau, 0xa4506cebu, 0xbef9a3f7u,
    0xc67178f2u};

struct Sha256 {
    uint32_t h[8];
    uint64_t total;
    uint8_t buf[64];
    size_t buf_len;
};

uint32_t rotr(uint32_t x, unsigned n) { return (x >> n) | (x << (32u - n)); }

void sha256_init(Sha256& s) {
    s.h[0] = 0x6a09e667u;
    s.h[1] = 0xbb67ae85u;
    s.h[2] = 0x3c6ef372u;
    s.h[3] = 0xa54ff53au;
    s.h[4] = 0x510e527fu;
    s.h[5] = 0x9b05688cu;
    s.h[6] = 0x1f83d9abu;
    s.h[7] = 0x5be0cd19u;
    s.total = 0;
    s.buf_len = 0;
}

void sha256_transform(Sha256& s, const uint8_t block[64]) {
    uint32_t w[64];
    for (int i = 0; i < 16; ++i) {
        w[i] = (static_cast<uint32_t>(block[i * 4]) << 24) |
               (static_cast<uint32_t>(block[i * 4 + 1]) << 16) |
               (static_cast<uint32_t>(block[i * 4 + 2]) << 8) |
               static_cast<uint32_t>(block[i * 4 + 3]);
    }
    for (int i = 16; i < 64; ++i) {
        const uint32_t s0 = rotr(w[i - 15], 7) ^ rotr(w[i - 15], 18) ^ (w[i - 15] >> 3);
        const uint32_t s1 = rotr(w[i - 2], 17) ^ rotr(w[i - 2], 19) ^ (w[i - 2] >> 10);
        w[i] = w[i - 16] + s0 + w[i - 7] + s1;
    }
    uint32_t a = s.h[0], b = s.h[1], c = s.h[2], d = s.h[3];
    uint32_t e = s.h[4], f = s.h[5], g = s.h[6], h = s.h[7];
    for (int i = 0; i < 64; ++i) {
        const uint32_t s1 = rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25);
        const uint32_t ch = (e & f) ^ (~e & g);
        const uint32_t t1 = h + s1 + ch + kSha256K[i] + w[i];
        const uint32_t s0 = rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22);
        const uint32_t maj = (a & b) ^ (a & c) ^ (b & c);
        const uint32_t t2 = s0 + maj;
        h = g;
        g = f;
        f = e;
        e = d + t1;
        d = c;
        c = b;
        b = a;
        a = t1 + t2;
    }
    s.h[0] += a;
    s.h[1] += b;
    s.h[2] += c;
    s.h[3] += d;
    s.h[4] += e;
    s.h[5] += f;
    s.h[6] += g;
    s.h[7] += h;
}

void sha256_update(Sha256& s, const uint8_t* data, size_t len) {
    s.total += static_cast<uint64_t>(len);
    size_t off = 0;
    if (s.buf_len > 0) {
        const size_t take = (64 - s.buf_len) < len ? (64 - s.buf_len) : len;
        std::memcpy(s.buf + s.buf_len, data, take);
        s.buf_len += take;
        off += take;
        if (s.buf_len == 64) {
            sha256_transform(s, s.buf);
            s.buf_len = 0;
        }
    }
    while (len - off >= 64) {
        sha256_transform(s, data + off);
        off += 64;
    }
    if (off < len) {
        s.buf_len = len - off;
        std::memcpy(s.buf, data + off, s.buf_len);
    }
}

void sha256_final(Sha256& s, uint8_t out[32]) {
    const uint64_t bits = s.total * 8u;
    uint8_t pad[72];
    size_t pad_len = 0;
    pad[pad_len++] = 0x80;
    while ((s.buf_len + pad_len) % 64 != 56) pad[pad_len++] = 0;
    for (int i = 7; i >= 0; --i) {
        pad[pad_len++] = static_cast<uint8_t>((bits >> (i * 8)) & 0xFFu);
    }
    sha256_update(s, pad, pad_len);
    for (int i = 0; i < 8; ++i) {
        out[i * 4] = static_cast<uint8_t>(s.h[i] >> 24);
        out[i * 4 + 1] = static_cast<uint8_t>(s.h[i] >> 16);
        out[i * 4 + 2] = static_cast<uint8_t>(s.h[i] >> 8);
        out[i * 4 + 3] = static_cast<uint8_t>(s.h[i] & 0xFFu);
    }
}

bool sha256_file_hex(const std::wstring& path, uint8_t* out_hex, size_t cap) {
    if (!out_hex || cap < kSha256HexCap) return false;
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ,
                           FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL | FILE_FLAG_SEQUENTIAL_SCAN,
                           nullptr);
    if (h == INVALID_HANDLE_VALUE) return false;
    std::vector<uint8_t> chunk(kIoChunk);
    Sha256 s;
    sha256_init(s);
    bool ok = true;
    for (;;) {
        DWORD got = 0;
        if (!ReadFile(h, chunk.data(), static_cast<DWORD>(chunk.size()), &got, nullptr)) {
            ok = false;
            break;
        }
        if (got == 0) break;
        sha256_update(s, chunk.data(), static_cast<size_t>(got));
    }
    CloseHandle(h);
    if (!ok) return false;
    uint8_t digest[32];
    sha256_final(s, digest);
    static const char kHex[] = "0123456789abcdef";
    for (size_t i = 0; i < 32; ++i) {
        out_hex[i * 2] = static_cast<uint8_t>(kHex[digest[i] >> 4]);
        out_hex[i * 2 + 1] = static_cast<uint8_t>(kHex[digest[i] & 0x0Fu]);
    }
    out_hex[kSha256HexLen] = 0;
    return true;
}

// ---- handover primitives ----

int32_t do_stage_ready(uint64_t exe_addr, uint64_t exe_len) {
    std::wstring exe;
    if (!valid_exe_path(exe_addr, exe_len, exe)) return 0;
    uint64_t size = 0;
    if (!regular_file(exe + kSuffixNew, size)) return 0;
    return size > 0 ? 1 : 0;
}

int32_t do_copy_new(uint64_t src_addr, uint64_t src_len, uint64_t exe_addr, uint64_t exe_len) {
    std::wstring src;
    if (!path_to_wide(src_addr, src_len, src)) return 0;
    std::wstring exe;
    if (!valid_exe_path(exe_addr, exe_len, exe)) return 0;
    uint64_t src_size = 0;
    if (!regular_file(src, src_size) || src_size == 0) return 0;
    const std::wstring dst = exe + kSuffixNew;
    if (_wcsicmp(src.c_str(), dst.c_str()) == 0) return 0;
    // bFailIfExists = FALSE: a stale staging file from an interrupted attempt is replaced.
    if (!CopyFileW(src.c_str(), dst.c_str(), FALSE)) return 0;
    return 1;
}

int32_t do_swap(uint64_t exe_addr, uint64_t exe_len) {
    std::wstring exe;
    if (!valid_exe_path(exe_addr, exe_len, exe)) return 0;
    const std::wstring old_path = exe + kSuffixOld;
    const std::wstring new_path = exe + kSuffixNew;
    uint64_t exe_size = 0;
    uint64_t new_size = 0;
    // Require both the installed exe and a non-empty staged candidate BEFORE touching anything.
    if (!regular_file(exe, exe_size)) return 0;
    if (!regular_file(new_path, new_size) || new_size == 0) return 0;
    // 1) exe -> .old (a stale backup is replaced atomically).
    if (!MoveFileExW(exe.c_str(), old_path.c_str(),
                     MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) {
        return 0; // original exe untouched
    }
    // 2) .new -> exe.
    if (MoveFileExW(new_path.c_str(), exe.c_str(), MOVEFILE_WRITE_THROUGH)) {
        return 1;
    }
    // Step 2 failed: put the original exe back so a failed swap never leaves it missing.
    if (!MoveFileExW(old_path.c_str(), exe.c_str(),
                     MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) {
        // Rename could not be undone (e.g. an external file appeared): restore the bytes.
        CopyFileW(old_path.c_str(), exe.c_str(), FALSE);
    }
    return 0;
}

int32_t do_rollback(uint64_t exe_addr, uint64_t exe_len) {
    std::wstring exe;
    if (!valid_exe_path(exe_addr, exe_len, exe)) return 0;
    const std::wstring old_path = exe + kSuffixOld;
    const std::wstring bad_path = exe + kSuffixBad;
    uint64_t old_size = 0;
    if (!regular_file(old_path, old_size)) return 0; // no backup -> nothing to roll back to
    uint64_t exe_size = 0;
    const bool had_exe = regular_file(exe, exe_size);
    if (had_exe) {
        DeleteFileW(bad_path.c_str()); // best effort: drop an older rolled-back bad binary
        if (!MoveFileExW(exe.c_str(), bad_path.c_str(),
                         MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) {
            return 0; // couldn't move the bad exe aside; backup untouched
        }
    }
    if (!MoveFileExW(old_path.c_str(), exe.c_str(),
                     MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) {
        if (had_exe) {
            MoveFileExW(bad_path.c_str(), exe.c_str(),
                        MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH);
        }
        return 0;
    }
    if (had_exe) DeleteFileW(bad_path.c_str()); // best effort cleanup of the bad binary
    return 1;
}

int32_t do_commit(uint64_t exe_addr, uint64_t exe_len) {
    std::wstring exe;
    if (!valid_exe_path(exe_addr, exe_len, exe)) return 0;
    const std::wstring old_path = exe + kSuffixOld;
    uint64_t old_size = 0;
    if (!regular_file(old_path, old_size)) return 0; // nothing to commit
    if (!DeleteFileW(old_path.c_str())) {
        SetFileAttributesW(old_path.c_str(), FILE_ATTRIBUTE_NORMAL);
        if (!DeleteFileW(old_path.c_str())) return 0;
    }
    DeleteFileW((exe + kSuffixBad).c_str()); // best effort leftover cleanup
    return 1;
}

int32_t do_launch_detached(uint64_t exe_addr, uint64_t exe_len) {
    std::wstring exe;
    if (!valid_exe_path(exe_addr, exe_len, exe)) return 0;
    uint64_t exe_size = 0;
    if (!regular_file(exe, exe_size)) return 0;
    STARTUPINFOW si{};
    si.cb = sizeof(si);
    si.dwFlags = STARTF_USESHOWWINDOW;
    si.wShowWindow = SW_SHOWNORMAL;
    PROCESS_INFORMATION pi{};
    std::wstring cmdline = L"\"" + exe + L"\"";
    std::wstring cwd;
    const size_t slash = exe.find_last_of(L"\\/");
    if (slash != std::wstring::npos && slash > 0) cwd = exe.substr(0, slash);
    const BOOL ok = CreateProcessW(exe.c_str(), cmdline.data(), nullptr, nullptr, FALSE,
                                   DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP, nullptr,
                                   cwd.empty() ? nullptr : cwd.c_str(), &si, &pi);
    if (!ok) return 0;
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    return 1;
}

} // namespace

extern "C" {

__declspec(dllexport) int32_t tb_up_sha256_file(uint64_t path_addr, uint64_t path_len,
                                                uint8_t* out_hex, size_t cap) {
    try {
        if (!out_hex || cap < kSha256HexCap) return -1;
        out_hex[0] = 0;
        std::wstring path;
        if (!path_to_wide(path_addr, path_len, path)) return -1;
        return sha256_file_hex(path, out_hex, cap) ? static_cast<int32_t>(kSha256HexLen) : -1;
    } catch (...) {
        return -1;
    }
}

__declspec(dllexport) int32_t tb_up_stage_ready(uint64_t exe_addr, uint64_t exe_len) {
    try {
        return do_stage_ready(exe_addr, exe_len);
    } catch (...) {
        return 0;
    }
}

__declspec(dllexport) int32_t tb_up_copy_new(uint64_t src_addr, uint64_t src_len,
                                             uint64_t exe_addr, uint64_t exe_len) {
    try {
        return do_copy_new(src_addr, src_len, exe_addr, exe_len);
    } catch (...) {
        return 0;
    }
}

__declspec(dllexport) int32_t tb_up_swap(uint64_t exe_addr, uint64_t exe_len) {
    try {
        return do_swap(exe_addr, exe_len);
    } catch (...) {
        return 0;
    }
}

__declspec(dllexport) int32_t tb_up_rollback(uint64_t exe_addr, uint64_t exe_len) {
    try {
        return do_rollback(exe_addr, exe_len);
    } catch (...) {
        return 0;
    }
}

__declspec(dllexport) int32_t tb_up_commit(uint64_t exe_addr, uint64_t exe_len) {
    try {
        return do_commit(exe_addr, exe_len);
    } catch (...) {
        return 0;
    }
}

__declspec(dllexport) int32_t tb_up_launch_detached(uint64_t exe_addr, uint64_t exe_len) {
    try {
        return do_launch_detached(exe_addr, exe_len);
    } catch (...) {
        return 0;
    }
}

} // extern "C"
