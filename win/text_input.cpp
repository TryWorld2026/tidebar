// PRD-ID: C-06, C-07, A-10
// Generic native single-line text-input dialog for Tidebar (tb_tin_run).
// Standalone Win32 TU: no resources, no native.h, no global heap state; user32 + gdi32 only.
//
//   int32_t tb_tin_run(uint64_t title_addr, uint64_t title_len,
//                      uint64_t prompt_addr, uint64_t prompt_len,
//                      uint64_t init_addr, uint64_t init_len,
//                      uint8_t* out, size_t cap);
//     title/prompt/init : UTF-8 byte slices (addr 0 / len 0 = empty)
//     out / cap         : UTF-8 result, always NUL-terminated when cap > 0
//     returns > 0  = bytes written (non-empty confirm)
//             0   = confirmed with empty input
//             -1   = cancelled (Cancel button, Esc, window close, or creation failure)
//
// The dialog is a WS_POPUP | WS_CAPTION | WS_SYSMENU owner-kept window (WS_EX_TOOLWINDOW,
// no taskbar button) centred on the owner (when the foreground window belongs to this
// process) or the cursor monitor's work area. Controls: STATIC prompt, single-line EDIT
// (focused, prefilled, fully selected, Enter = confirm, Esc = cancel, Tab moves focus),
// 确定 (BS_DEFPUSHBUTTON) and 取消 buttons, Segoe UI 14 pt created per call and deleted
// before returning. The message loop is the same non-blocking PeekMessage/DispatchMessage
// loop as tb_prompt_hex_color so it never leaves WM_QUIT in the Tidebar UI thread queue.
//
// Automation hook (tests only, see tools/verify-text-input.py): when TIDEBAR_TIN_AUTO is
// present the window is created with its controls but never shown or waited on; the EDIT
// is filled with the variable's value and the normal confirm path runs. TIDEBAR_TIN_AUTO_
// EMPTY=1 confirms an empty EDIT (returns 0); TIDEBAR_TIN_AUTO_CANCEL=1 runs the cancel
// path (returns -1). Without those variables the dialog behaves interactively.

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

namespace {

constexpr UINT kMaxChars = 1024;
constexpr UINT_PTR kEditId = 1001;
constexpr wchar_t kClassName[] = L"TidebarTextInput";

struct TinCtx {
    HWND dlg = nullptr;
    HWND edit = nullptr;
    HWND ok = nullptr;
    HWND cancel = nullptr;
    WNDPROC old_edit_proc = nullptr;
    uint8_t* out = nullptr;
    size_t cap = 0;
    int32_t result = -1;
    bool finished = false;
};

std::wstring to_wide(const uint8_t* p, size_t n) {
    if (!p || n == 0) return std::wstring();
    const int need = MultiByteToWideChar(CP_UTF8, 0, reinterpret_cast<const char*>(p),
                                         static_cast<int>(n), nullptr, 0);
    if (need <= 0) return std::wstring();
    std::wstring s(static_cast<size_t>(need), L'\0');
    MultiByteToWideChar(CP_UTF8, 0, reinterpret_cast<const char*>(p), static_cast<int>(n),
                        s.data(), need);
    return s;
}

std::string from_wide(const std::wstring& w) {
    if (w.empty()) return std::string();
    const int need = WideCharToMultiByte(CP_UTF8, 0, w.c_str(), static_cast<int>(w.size()),
                                         nullptr, 0, nullptr, nullptr);
    if (need <= 0) return std::string();
    std::string s(static_cast<size_t>(need), '\0');
    WideCharToMultiByte(CP_UTF8, 0, w.c_str(), static_cast<int>(w.size()), s.data(), need,
                        nullptr, nullptr);
    return s;
}

// Reads an environment variable: `present` is true when the variable exists (even empty).
bool read_env(const wchar_t* name, std::wstring& value, bool& present) {
    value.clear();
    present = false;
    wchar_t buf[4096];
    SetLastError(ERROR_SUCCESS);
    const DWORD n = GetEnvironmentVariableW(name, buf, 4096);
    if (n == 0) {
        // Missing -> ERROR_ENVVAR_NOT_FOUND; existing-but-empty leaves no error.
        present = (GetLastError() != ERROR_ENVVAR_NOT_FOUND);
        return present;
    }
    const size_t len = n >= 4096 ? 4095u : static_cast<size_t>(n);
    value.assign(buf, len);
    present = true;
    return true;
}

std::wstring edit_text(HWND edit) {
    if (!edit || !IsWindow(edit)) return std::wstring();
    const int len = GetWindowTextLengthW(edit);
    if (len <= 0) return std::wstring();
    std::wstring w(static_cast<size_t>(len) + 1, L'\0');
    const int got = GetWindowTextW(edit, w.data(), len + 1);
    if (got <= 0) return std::wstring();
    w.resize(static_cast<size_t>(got));
    return w;
}

void finish(TinCtx* c, int32_t res) {
    if (!c || c->finished) return;
    c->result = res;
    c->finished = true;
    HWND h = c->dlg;
    c->dlg = nullptr;
    if (h && IsWindow(h)) DestroyWindow(h);
}

// Confirm path shared by the 确定 button, Enter, and the automation hook.
void commit_text(TinCtx* c) {
    if (!c || c->finished) return;
    const std::string u = from_wide(edit_text(c->edit));
    int32_t res = 0;
    if (!u.empty()) {
        size_t keep = u.size();
        const size_t room = c->cap > 1 ? c->cap - 1 : 0;
        if (keep > room) {
            keep = room;
            // Never split a UTF-8 scalar: back off while the byte after the kept prefix is a
            // continuation byte (10xxxxxx).
            while (keep > 0 && (static_cast<unsigned char>(u[keep]) & 0xC0) == 0x80) --keep;
        }
        if (c->out && c->cap > 0) {
            if (keep > 0) std::memcpy(c->out, u.data(), keep);
            c->out[keep] = 0;
        }
        res = static_cast<int32_t>(keep);
    } else if (c->out && c->cap > 0) {
        c->out[0] = 0;
    }
    finish(c, res);
}

// Cancel path shared by the 取消 button, Esc, window close, and the automation hook.
void cancel_input(TinCtx* c) {
    if (!c || c->finished) return;
    if (c->out && c->cap > 0) c->out[0] = 0;
    finish(c, -1);
}

// EDIT subclass: Enter confirms, Esc cancels, Tab walks the tab order (never beeps).
LRESULT CALLBACK edit_sub_proc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
    TinCtx* c = reinterpret_cast<TinCtx*>(GetWindowLongPtrW(hwnd, GWLP_USERDATA));
    if (msg == WM_NCDESTROY) {
        WNDPROC old = c ? c->old_edit_proc : nullptr;
        if (c) {
            c->old_edit_proc = nullptr;
            SetWindowLongPtrW(hwnd, GWLP_USERDATA, 0);
        }
        SetWindowLongPtrW(hwnd, GWLP_WNDPROC, reinterpret_cast<LONG_PTR>(old));
        if (old) return CallWindowProcW(old, hwnd, msg, wp, lp);
        return 0;
    }
    if (c && msg == WM_KEYDOWN) {
        if (wp == VK_RETURN) {
            if (c->dlg && IsWindow(c->dlg)) {
                SendMessageW(c->dlg, WM_COMMAND, MAKEWPARAM(IDOK, BN_CLICKED), 0);
            }
            return 0;
        }
        if (wp == VK_ESCAPE) {
            if (c->dlg && IsWindow(c->dlg)) {
                SendMessageW(c->dlg, WM_COMMAND, MAKEWPARAM(IDCANCEL, BN_CLICKED), 0);
            }
            return 0;
        }
        if (wp == VK_TAB) {
            if (c->dlg && IsWindow(c->dlg)) {
                const BOOL back = (GetKeyState(VK_SHIFT) & 0x8000) != 0;
                HWND next = GetNextDlgTabItem(c->dlg, hwnd, back);
                if (next) SetFocus(next);
            }
            return 0;
        }
    }
    if (msg == WM_CHAR && (wp == L'\r' || wp == L'\n' || wp == 27 || wp == 9)) {
        // Swallow the queued character for Enter/Esc/Tab so the EDIT never beeps.
        return 0;
    }
    if (c && c->old_edit_proc) return CallWindowProcW(c->old_edit_proc, hwnd, msg, wp, lp);
    return DefWindowProcW(hwnd, msg, wp, lp);
}

LRESULT CALLBACK dlg_proc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
    TinCtx* c = nullptr;
    if (msg == WM_NCCREATE) {
        auto* cs = reinterpret_cast<CREATESTRUCTW*>(lp);
        c = static_cast<TinCtx*>(cs->lpCreateParams);
        SetWindowLongPtrW(hwnd, GWLP_USERDATA, reinterpret_cast<LONG_PTR>(c));
        return DefWindowProcW(hwnd, msg, wp, lp);
    }
    c = reinterpret_cast<TinCtx*>(GetWindowLongPtrW(hwnd, GWLP_USERDATA));
    if (!c) return DefWindowProcW(hwnd, msg, wp, lp);
    switch (msg) {
        case WM_COMMAND: {
            const int id = LOWORD(wp);
            const int code = HIWORD(wp);
            if (code == BN_CLICKED) {
                if (id == IDOK) {
                    commit_text(c);
                    return 0;
                }
                if (id == IDCANCEL) {
                    cancel_input(c);
                    return 0;
                }
            }
            return 0;
        }
        case WM_CLOSE:
            cancel_input(c);
            return 0;
        case WM_DESTROY:
            c->dlg = nullptr;
            c->edit = nullptr;
            c->ok = nullptr;
            c->cancel = nullptr;
            return 0;
        case WM_CTLCOLORSTATIC: {
            HDC hdc = reinterpret_cast<HDC>(wp);
            SetBkMode(hdc, TRANSPARENT);
            SetBkColor(hdc, GetSysColor(COLOR_BTNFACE));
            return reinterpret_cast<LRESULT>(GetSysColorBrush(COLOR_BTNFACE));
        }
        default:
            break;
    }
    return DefWindowProcW(hwnd, msg, wp, lp);
}

template <typename Fn>
Fn win32_proc(HMODULE mod, const char* name) {
    if (!mod) return nullptr;
    return reinterpret_cast<Fn>(reinterpret_cast<void*>(GetProcAddress(mod, name)));
}

int32_t run_impl(const uint8_t* title, size_t title_len, const uint8_t* prompt, size_t prompt_len,
                 const uint8_t* init, size_t init_len, uint8_t* out, size_t cap) {
    if (out && cap > 0) out[0] = 0;
    TinCtx ctx;
    ctx.out = out;
    ctx.cap = cap;
    ctx.result = -1;

    static bool registered = false;
    static HINSTANCE inst = nullptr;
    if (!registered) {
        HINSTANCE hi = GetModuleHandleW(nullptr);
        WNDCLASSW wc{};
        wc.style = CS_HREDRAW | CS_VREDRAW;
        wc.lpfnWndProc = dlg_proc;
        wc.hInstance = hi;
        wc.hCursor = LoadCursorW(nullptr, MAKEINTRESOURCEW(32512)); // IDC_ARROW
        wc.hbrBackground = reinterpret_cast<HBRUSH>(COLOR_BTNFACE + 1);
        wc.lpszClassName = kClassName;
        if (!RegisterClassW(&wc) && GetLastError() != ERROR_CLASS_ALREADY_EXISTS) return -1;
        inst = hi;
        registered = true;
    }

    // Owner: the foreground window when it belongs to this process (Tidebar panel), so the
    // dialog stays above the dock and centres over it. Otherwise the cursor's monitor.
    HMODULE u32 = GetModuleHandleW(L"user32.dll");
    using GetDpiForWindowFn = UINT(WINAPI*)(HWND);
    using AdjustForDpiFn = BOOL(WINAPI*)(LPRECT, DWORD, BOOL, DWORD, UINT);
    const auto get_dpi_for_window = win32_proc<GetDpiForWindowFn>(u32, "GetDpiForWindow");
    const auto adjust_for_dpi = win32_proc<AdjustForDpiFn>(u32, "AdjustWindowRectExForDpi");

    HWND owner = GetForegroundWindow();
    if (owner) {
        DWORD pid = 0;
        GetWindowThreadProcessId(owner, &pid);
        if (pid != GetCurrentProcessId()) owner = nullptr;
    }
    UINT dpi = 96;
    if (get_dpi_for_window && owner) {
        const UINT d = get_dpi_for_window(owner);
        if (d >= 48 && d <= 600) dpi = d;
    } else {
        HDC sdc = GetDC(nullptr);
        if (sdc) {
            const int d = GetDeviceCaps(sdc, LOGPIXELSX);
            ReleaseDC(nullptr, sdc);
            if (d >= 48 && d <= 600) dpi = static_cast<UINT>(d);
        }
    }
    const auto S = [dpi](int v) -> int { return MulDiv(v, static_cast<int>(dpi), 96); };

    // Client area 520 x 210 DIP, framed as a compact caption dialog.
    RECT frame{0, 0, S(520), S(210)};
    const DWORD style = WS_POPUP | WS_CAPTION | WS_SYSMENU | WS_BORDER;
    const DWORD exstyle = WS_EX_TOOLWINDOW | WS_EX_DLGMODALFRAME;
    if (adjust_for_dpi) {
        adjust_for_dpi(&frame, style, FALSE, exstyle, dpi);
    } else {
        AdjustWindowRectEx(&frame, style, FALSE, exstyle);
    }
    const int ww = frame.right - frame.left;
    const int wh = frame.bottom - frame.top;

    RECT wa{};
    if (owner && IsWindow(owner)) {
        RECT orc{};
        GetWindowRect(owner, &orc);
        const POINT mid{(orc.left + orc.right) / 2, (orc.top + orc.bottom) / 2};
        MONITORINFO mi{};
        mi.cbSize = sizeof(mi);
        if (GetMonitorInfoW(MonitorFromPoint(mid, MONITOR_DEFAULTTONEAREST), &mi)) {
            wa = mi.rcWork;
        }
    } else {
        POINT pt{};
        GetCursorPos(&pt);
        MONITORINFO mi{};
        mi.cbSize = sizeof(mi);
        if (GetMonitorInfoW(MonitorFromPoint(pt, MONITOR_DEFAULTTONEAREST), &mi)) {
            wa = mi.rcWork;
        }
    }
    if (wa.right <= wa.left || wa.bottom <= wa.top) {
        SystemParametersInfoW(SPI_GETWORKAREA, 0, &wa, 0);
    }
    const int px = wa.left + ((wa.right - wa.left) - ww) / 2;
    const int py = wa.top + ((wa.bottom - wa.top) - wh) / 2;

    std::wstring wtitle = to_wide(title, title_len);
    if (wtitle.empty()) wtitle = L"Tidebar";
    const std::wstring wprompt = to_wide(prompt, prompt_len);
    const std::wstring winit = to_wide(init, init_len);

    HWND hw = CreateWindowExW(exstyle, kClassName, wtitle.c_str(), style, px, py, ww, wh,
                              owner, nullptr, inst, &ctx);
    if (!hw) return -1;
    ctx.dlg = hw;

    HFONT font = CreateFontW(-MulDiv(14, static_cast<int>(dpi), 72), 0, 0, 0, FW_NORMAL, FALSE,
                             FALSE, FALSE, DEFAULT_CHARSET, OUT_DEFAULT_PRECIS,
                             CLIP_DEFAULT_PRECIS, CLEARTYPE_QUALITY,
                             DEFAULT_PITCH | FF_DONTCARE, L"Segoe UI");
    const bool own_font = font != nullptr;
    if (!font) font = static_cast<HFONT>(GetStockObject(DEFAULT_GUI_FONT));

    RECT cr{};
    GetClientRect(hw, &cr);
    const int cw = cr.right - cr.left;
    const int ch = cr.bottom - cr.top;
    const int m = S(20);
    const int lbl_h = S(44);
    const int edit_h = S(34);
    const int btn_h = S(34);
    const int btn_w = S(92);
    const int gap = S(10);
    const int edit_y = S(64);
    int btn_y = ch - S(18) - btn_h;
    if (btn_y < edit_y + edit_h + S(12)) btn_y = edit_y + edit_h + S(12);

    HWND lbl = CreateWindowExW(0, L"STATIC", wprompt.c_str(),
                               WS_CHILD | WS_VISIBLE | SS_LEFT | SS_NOPREFIX,
                               m, S(16), cw - 2 * m, lbl_h, hw, nullptr, inst, nullptr);
    HWND ed = CreateWindowExW(WS_EX_CLIENTEDGE, L"EDIT", winit.c_str(),
                              WS_CHILD | WS_VISIBLE | WS_TABSTOP | ES_LEFT | ES_AUTOHSCROLL,
                              m, edit_y, cw - 2 * m, edit_h, hw,
                              reinterpret_cast<HMENU>(static_cast<INT_PTR>(kEditId)), inst,
                              nullptr);
    HWND ok = CreateWindowExW(0, L"BUTTON", L"确定",
                              WS_CHILD | WS_VISIBLE | WS_TABSTOP | BS_DEFPUSHBUTTON,
                              cw - m - 2 * btn_w - gap, btn_y, btn_w, btn_h, hw,
                              reinterpret_cast<HMENU>(static_cast<INT_PTR>(IDOK)), inst, nullptr);
    HWND ca = CreateWindowExW(0, L"BUTTON", L"取消", WS_CHILD | WS_VISIBLE | WS_TABSTOP,
                              cw - m - btn_w, btn_y, btn_w, btn_h, hw,
                              reinterpret_cast<HMENU>(static_cast<INT_PTR>(IDCANCEL)), inst,
                              nullptr);
    ctx.edit = ed;
    ctx.ok = ok;
    ctx.cancel = ca;

    if (!lbl || !ed || !ok || !ca) {
        finish(&ctx, -1);
        if (own_font) DeleteObject(font);
        return -1;
    }

    HWND ctrls[4] = {lbl, ed, ok, ca};
    for (HWND ctl : ctrls) {
        SendMessageW(ctl, WM_SETFONT, reinterpret_cast<WPARAM>(font), TRUE);
    }
    SendMessageW(ed, EM_LIMITTEXT, kMaxChars, 0);
    SendMessageW(ed, EM_SETSEL, 0, -1);
    SetWindowLongPtrW(ed, GWLP_USERDATA, reinterpret_cast<LONG_PTR>(&ctx));
    ctx.old_edit_proc = reinterpret_cast<WNDPROC>(
        SetWindowLongPtrW(ed, GWLP_WNDPROC, reinterpret_cast<LONG_PTR>(edit_sub_proc)));

    std::wstring auto_val;
    std::wstring auto_cancel_val;
    std::wstring auto_empty_val;
    bool has_auto = false;
    bool has_auto_cancel = false;
    bool has_auto_empty = false;
    read_env(L"TIDEBAR_TIN_AUTO", auto_val, has_auto);
    read_env(L"TIDEBAR_TIN_AUTO_CANCEL", auto_cancel_val, has_auto_cancel);
    read_env(L"TIDEBAR_TIN_AUTO_EMPTY", auto_empty_val, has_auto_empty);
    const bool auto_cancel_on = has_auto_cancel && !auto_cancel_val.empty() && auto_cancel_val != L"0";
    const bool auto_empty_on = has_auto_empty && !auto_empty_val.empty() && auto_empty_val != L"0";

    // Automation hook: fill the real EDIT, then drive the same keyboard path a user would
    // (EDIT subclass WM_KEYDOWN -> WM_COMMAND -> dialog proc -> confirm/cancel -> destroy).
    // The window is never shown and no messages are pumped from other threads.
    if (auto_cancel_on) {
        SendMessageW(ed, WM_KEYDOWN, VK_ESCAPE, 0);
    } else if (auto_empty_on) {
        SetWindowTextW(ed, L"");
        SendMessageW(ed, WM_KEYDOWN, VK_RETURN, 0);
    } else if (has_auto) {
        SetWindowTextW(ed, auto_val.c_str());
        SendMessageW(ed, WM_KEYDOWN, VK_RETURN, 0);
    } else {
        ShowWindow(hw, SW_SHOW);
        SetForegroundWindow(hw);
        SetFocus(ed);
        SendMessageW(ed, EM_SETSEL, 0, -1);
        MSG msg{};
        while (ctx.dlg) {
            while (PeekMessageW(&msg, nullptr, 0, 0, PM_REMOVE)) {
                // Never let a stray WM_QUIT end Tidebar's own UI loop (same rule as
                // tb_prompt_hex_color); the dialog closes by destroying its window.
                if (msg.message == WM_QUIT) continue;
                if (!IsDialogMessageW(hw, &msg)) {
                    TranslateMessage(&msg);
                    DispatchMessageW(&msg);
                }
                if (!ctx.dlg) break;
            }
            if (!ctx.dlg) break;
            Sleep(4);
        }
    }

    if (ctx.dlg && IsWindow(ctx.dlg)) {
        HWND h = ctx.dlg;
        ctx.dlg = nullptr;
        DestroyWindow(h);
    }
    if (own_font) DeleteObject(font);
    return ctx.result;
}

} // namespace

extern "C" __declspec(dllexport) int32_t tb_tin_run(uint64_t title_addr, uint64_t title_len,
                                                    uint64_t prompt_addr, uint64_t prompt_len,
                                                    uint64_t init_addr, uint64_t init_len,
                                                    uint8_t* out, size_t cap) {
    const auto* title = reinterpret_cast<const uint8_t*>(static_cast<uintptr_t>(title_addr));
    const auto* prompt = reinterpret_cast<const uint8_t*>(static_cast<uintptr_t>(prompt_addr));
    const auto* init = reinterpret_cast<const uint8_t*>(static_cast<uintptr_t>(init_addr));
    return run_impl(title, static_cast<size_t>(title_len), prompt, static_cast<size_t>(prompt_len),
                    init, static_cast<size_t>(init_len), out, cap);
}
