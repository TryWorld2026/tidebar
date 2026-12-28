// PRD-ID: C-06, C-07, A-10
// Console probe for win/text_input.cpp (tb_tin_run).
//
// Drives the real dialog creation + confirm/cancel code path through the documented
// automation hook (TIDEBAR_TIN_AUTO / TIDEBAR_TIN_AUTO_EMPTY / TIDEBAR_TIN_AUTO_CANCEL):
// the window and all controls are created, the EDIT is filled through SetWindowTextW and
// read back through GetWindowTextW, then the window is destroyed. In auto mode the window
// is never shown and never waits for input, so no mouse/keyboard events are synthesised and
// nothing on the desktop changes. The probe never starts tidebar.exe.
//
// Modes (argv[1]): auto | ascii | empty | cancel | cap | loop | all (default)
//   auto    Chinese UTF-8 round-trip ("明天下午3点 看牙医"), byte-exact + NUL terminated
//   ascii   ASCII round-trip ("buy milk")
//   empty   TIDEBAR_TIN_AUTO_EMPTY=1 -> confirm with empty EDIT -> returns 0
//   cancel  TIDEBAR_TIN_AUTO_CANCEL=1 -> returns -1, buffer cleared
//   cap     small output buffer -> UTF-8 scalar-boundary truncation + NUL kept
//   loop    20 auto-mode runs; prints GDI / USER handle deltas (must stay <= 2)
// Build: tools/verify-text-input.py (clang++/g++ or MSVC; user32 + gdi32).
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>

#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>

extern "C" int32_t tb_tin_run(uint64_t title_addr, uint64_t title_len, uint64_t prompt_addr,
                              uint64_t prompt_len, uint64_t init_addr, uint64_t init_len,
                              uint8_t* out, size_t cap);

namespace {

// "明天下午3点 看牙医" (universal character names keep this source encoding-independent).
constexpr wchar_t kZh[] = L"\u660E\u5929\u4E0B\u53483\u70B9 \u770B\u7259\u533B";
constexpr wchar_t kAscii[] = L"buy milk";

constexpr char kTitle[] = "\u6DFB\u52A0\u5230\u4ECA\u5929"; // 添加到今天
constexpr char kPrompt[] =
    "\u8F93\u5165\u5F85\u529E\u6216\u65E5\u7A0B\uFF0C\u5982" " \u300C\u5348\u9910 13:00\u300D"
    "\u300C\u4E70\u725B\u5976\u300D\u300C\u660E\u5929\u4E0B\u53483\u70B9 \u770B\u7259\u533B\u300D";

std::string to_utf8(const wchar_t* w) {
    if (!w || !*w) return std::string();
    const int n = WideCharToMultiByte(CP_UTF8, 0, w, -1, nullptr, 0, nullptr, nullptr);
    if (n <= 1) return std::string();
    std::string s(static_cast<size_t>(n - 1), '\0');
    WideCharToMultiByte(CP_UTF8, 0, w, -1, s.data(), n - 1, nullptr, nullptr);
    return s;
}

void clear_env() {
    SetEnvironmentVariableW(L"TIDEBAR_TIN_AUTO", nullptr);
    SetEnvironmentVariableW(L"TIDEBAR_TIN_AUTO_EMPTY", nullptr);
    SetEnvironmentVariableW(L"TIDEBAR_TIN_AUTO_CANCEL", nullptr);
}

struct Call {
    int32_t rc = -1;
    std::string text;
    bool nul_ok = false;
    bool sentinel_ok = false;
};

Call call_with(const char* init_utf8, uint8_t* buf, size_t cap) {
    Call r;
    std::memset(buf, 0x5A, cap); // sentinel: the callee must write its own NUL
    const char* init = init_utf8 ? init_utf8 : "";
    r.rc = tb_tin_run(static_cast<uint64_t>(reinterpret_cast<uintptr_t>(kTitle)),
                      std::strlen(kTitle),
                      static_cast<uint64_t>(reinterpret_cast<uintptr_t>(kPrompt)),
                      std::strlen(kPrompt),
                      static_cast<uint64_t>(reinterpret_cast<uintptr_t>(init)),
                      std::strlen(init), buf, cap);
    if (r.rc > 0 && static_cast<size_t>(r.rc) < cap) {
        r.text.assign(reinterpret_cast<const char*>(buf), static_cast<size_t>(r.rc));
        r.nul_ok = buf[r.rc] == 0;
    } else if (r.rc >= 0 && cap > 0) {
        r.nul_ok = buf[0] == 0;
    }
    r.sentinel_ok = true;
    return r;
}

int failures = 0;
int checks = 0;

void report(const char* name, bool ok, const std::string& detail) {
    ++checks;
    if (!ok) ++failures;
    std::printf("check=%s ok=%d %s\n", name, ok ? 1 : 0, detail.c_str());
    std::fflush(stdout);
}

bool mode_auto() {
    clear_env();
    const std::string want = to_utf8(kZh);
    SetEnvironmentVariableW(L"TIDEBAR_TIN_AUTO", kZh);
    uint8_t buf[512];
    const Call r = call_with("", buf, sizeof(buf));
    const bool ok = r.rc == static_cast<int32_t>(want.size()) && r.text == want && r.nul_ok;
    char detail[256];
    std::snprintf(detail, sizeof(detail), "rc=%d want_bytes=%zu match=%d nul=%d",
                  static_cast<int>(r.rc), want.size(), r.text == want ? 1 : 0, r.nul_ok ? 1 : 0);
    report("auto_zh_utf8", ok, detail);
    return ok;
}

bool mode_ascii() {
    clear_env();
    SetEnvironmentVariableW(L"TIDEBAR_TIN_AUTO", kAscii);
    uint8_t buf[512];
    const Call r = call_with("", buf, sizeof(buf));
    const bool ok = r.rc == 8 && r.text == "buy milk" && r.nul_ok;
    char detail[128];
    std::snprintf(detail, sizeof(detail), "rc=%d text=\"%s\" nul=%d", static_cast<int>(r.rc),
                  r.text.c_str(), r.nul_ok ? 1 : 0);
    report("ascii", ok, detail);
    return ok;
}

bool mode_empty() {
    clear_env();
    SetEnvironmentVariableW(L"TIDEBAR_TIN_AUTO_EMPTY", L"1");
    uint8_t buf[512];
    const Call r = call_with("", buf, sizeof(buf));
    const bool ok = r.rc == 0 && buf[0] == 0;
    char detail[128];
    std::snprintf(detail, sizeof(detail), "rc=%d out0=%d", static_cast<int>(r.rc),
                  static_cast<int>(buf[0]));
    report("empty_confirm_zero", ok, detail);
    return ok;
}

bool mode_cancel() {
    clear_env();
    SetEnvironmentVariableW(L"TIDEBAR_TIN_AUTO_CANCEL", L"1");
    uint8_t buf[512];
    const Call r = call_with("", buf, sizeof(buf));
    const bool ok = r.rc == -1 && buf[0] == 0;
    char detail[128];
    std::snprintf(detail, sizeof(detail), "rc=%d out0=%d", static_cast<int>(r.rc),
                  static_cast<int>(buf[0]));
    report("cancel_minus_one", ok, detail);
    return ok;
}

bool mode_cap() {
    clear_env();
    // ASCII into cap 5 -> 4 bytes + NUL.
    SetEnvironmentVariableW(L"TIDEBAR_TIN_AUTO", L"abcdefghij");
    uint8_t buf[5];
    const Call r1 = call_with("", buf, sizeof(buf));
    const bool ok1 = r1.rc == 4 && r1.text == "abcd" && r1.nul_ok;
    char d1[160];
    std::snprintf(d1, sizeof(d1), "rc=%d text=\"%s\" nul=%d", static_cast<int>(r1.rc),
                  r1.text.c_str(), r1.nul_ok ? 1 : 0);
    report("cap_ascii", ok1, d1);

    // Chinese into cap 5 (room 4): "明" is 3 bytes, "天" would need 6 -> keep "明" only.
    SetEnvironmentVariableW(L"TIDEBAR_TIN_AUTO", kZh);
    const std::string want = to_utf8(kZh);
    uint8_t buf2[5];
    const Call r2 = call_with("", buf2, sizeof(buf2));
    const std::string want_cut = want.substr(0, 3);
    const bool ok2 = r2.rc == 3 && r2.text == want_cut && r2.nul_ok;
    char d2[160];
    std::snprintf(d2, sizeof(d2), "rc=%d bytes_match=%d nul=%d", static_cast<int>(r2.rc),
                  r2.text == want_cut ? 1 : 0, r2.nul_ok ? 1 : 0);
    report("cap_zh_scalar_boundary", ok2, d2);
    return ok1 && ok2;
}

bool mode_loop() {
    clear_env();
    SetEnvironmentVariableW(L"TIDEBAR_TIN_AUTO", kZh);
    uint8_t buf[512];
    // Warm-up: class registration / lazy user32 allocations are not leaks.
    const Call warm = call_with("", buf, sizeof(buf));
    const DWORD gdi_before = GetGuiResources(GetCurrentProcess(), GR_GDIOBJECTS);
    const DWORD user_before = GetGuiResources(GetCurrentProcess(), GR_USEROBJECTS);
    bool all_ok = warm.rc > 0;
    const int runs = 20;
    for (int i = 0; i < runs; ++i) {
        const Call r = call_with("", buf, sizeof(buf));
        if (r.rc <= 0 || static_cast<size_t>(r.rc) != to_utf8(kZh).size()) all_ok = false;
    }
    const DWORD gdi_after = GetGuiResources(GetCurrentProcess(), GR_GDIOBJECTS);
    const DWORD user_after = GetGuiResources(GetCurrentProcess(), GR_USEROBJECTS);
    const long long gdi_delta = static_cast<long long>(gdi_after) - static_cast<long long>(gdi_before);
    const long long user_delta =
        static_cast<long long>(user_after) - static_cast<long long>(user_before);
    char detail[256];
    std::snprintf(detail, sizeof(detail),
                  "runs=%d all_ok=%d gdi_before=%lu gdi_after=%lu gdi_delta=%lld "
                  "user_before=%lu user_after=%lu user_delta=%lld",
                  runs, all_ok ? 1 : 0, static_cast<unsigned long>(gdi_before),
                  static_cast<unsigned long>(gdi_after), gdi_delta,
                  static_cast<unsigned long>(user_before), static_cast<unsigned long>(user_after),
                  user_delta);
    // A console process can legitimately hold 0 GDI objects between dialogs (the font is
    // created per call and deleted before returning), so the check is on the delta, not on
    // an absolute count.
    const bool leaks_ok = all_ok && gdi_delta <= 2 && user_delta <= 2;
    report("loop20_handles", leaks_ok, detail);
    return leaks_ok;
}

} // namespace

int main(int argc, char** argv) {
    SetConsoleOutputCP(CP_UTF8);
    const char* mode = argc > 1 ? argv[1] : "all";
    std::printf("probe_text_input mode=%s\n", mode);
    bool ok = true;
    if (std::strcmp(mode, "auto") == 0) ok = mode_auto();
    else if (std::strcmp(mode, "ascii") == 0) ok = mode_ascii();
    else if (std::strcmp(mode, "empty") == 0) ok = mode_empty();
    else if (std::strcmp(mode, "cancel") == 0) ok = mode_cancel();
    else if (std::strcmp(mode, "cap") == 0) ok = mode_cap();
    else if (std::strcmp(mode, "loop") == 0) ok = mode_loop();
    else if (std::strcmp(mode, "all") == 0) {
        ok = mode_auto();
        ok = mode_ascii() && ok;
        ok = mode_empty() && ok;
        ok = mode_cancel() && ok;
        ok = mode_cap() && ok;
        std::printf("RESULT: %s (%d/%d checks passed)\n", ok ? "PASS" : "FAIL",
                    checks - failures, checks);
    } else {
        std::printf("unknown mode: %s\n", mode);
        return 2;
    }
    return ok ? 0 : 1;
}
