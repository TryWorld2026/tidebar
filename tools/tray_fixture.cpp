// PRD-ID: D-03 (Spike)
// Tidebar tray-host feasibility fixture.
//
// A console/GUI-less Win32 program that registers a notification-area icon through
// Shell_NotifyIconW (NOTIFYICON_VERSION_4) owned by this process, logs every callback
// message it receives (event code, icon id, coordinates, modifier keys, timestamp),
// and can synthesize the documented v4 callback sequence through its own window so the
// callback protocol can be tested without a human clicking the real tray.
//
// It also has read-only probes used by docs/verify/spikes/tray.md:
//   --probe      : Shell_NotifyIconGetRect on our own icon + tray window handle lookup
//   --probe-uia  : dump the UI Automation tree under the taskbar / overflow windows
//   --probe-overflow : open the tray overflow flyout via UIA Toggle/Invoke on the chevron,
//                  dump its UIA tree (looking for this fixture's icon), then close it
//
// Usage:
//   tray_fixture.exe [--seconds N] [--log PATH] [--name TEXT] [--uid ID]
//                    [--click [DELAY_MS] [--right] [--double]]
//                    [--probe] [--probe-uia] [--help]
//
// Build:
//   clang++ -std=c++20 -O2 -mwindows tools/tray_fixture.cpp -lshell32 -luser32 -lole32 -loleaut32 -luuid -o %TEMP%/tray_fixture.exe
//
// Original code for Tidebar (MIT).

#ifndef UNICODE
#define UNICODE
#endif
#ifndef _UNICODE
#define _UNICODE
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#include <shellapi.h>
#include <uiautomation.h>

#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cwchar>
#include <string>
#include <vector>

namespace {

constexpr UINT WM_TRAY_CALLBACK = WM_APP + 1;
constexpr UINT_PTR TIMER_CLICK = 1;
constexpr UINT_PTR TIMER_QUIT = 2;
constexpr UINT_PTR TIMER_SEQ = 3;

FILE* g_log = nullptr;
std::wstring g_log_path;
IUIAutomation* g_uia = nullptr;
bool g_stdout_ok = false;
ULONGLONG g_start_tick = 0;
UINT g_taskbar_created = 0;
HWND g_hwnd = nullptr;
HICON g_icon = nullptr;
NOTIFYICONDATAW g_nid{};
bool g_added = false;
bool g_quit = false;
bool g_click_done = false;

int g_seconds = 4;
int g_click_delay = 600;
bool g_click = false;
bool g_right = false;
bool g_double = false;
bool g_probe = false;
bool g_probe_uia = false;
bool g_probe_overflow = false;
UINT g_uid = 1;
std::wstring g_name = L"Tidebar tray fixture";

struct PendingPost {
    UINT msg;
    WPARAM wp;
    LPARAM lp;
    DWORD delay_ms;
};

std::vector<PendingPost> g_seq;

std::string to_utf8(const std::wstring& w) {
    if (w.empty()) return {};
    int n = WideCharToMultiByte(CP_UTF8, 0, w.c_str(), (int)w.size(), nullptr, 0, nullptr, nullptr);
    std::string s((size_t)(n > 0 ? n : 0), '\0');
    if (n > 0) WideCharToMultiByte(CP_UTF8, 0, w.c_str(), (int)w.size(), s.data(), n, nullptr, nullptr);
    return s;
}

void emit_line(const char* text) {
    if (g_log) {
        fputs(text, g_log);
        fputc('\n', g_log);
        fflush(g_log);
    }
    if (g_stdout_ok) {
        DWORD written = 0;
        size_t len = strlen(text);
        std::string out(text, len);
        out.push_back('\n');
        WriteFile(GetStdHandle(STD_OUTPUT_HANDLE), out.data(), (DWORD)out.size(), &written, nullptr);
    }
}

void logf(const char* fmt, ...) {
    char body[2048];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(body, sizeof(body), fmt, ap);
    va_end(ap);

    SYSTEMTIME st{};
    GetLocalTime(&st);
    ULONGLONG elapsed = GetTickCount64() - g_start_tick;
    char line[2400];
    snprintf(line, sizeof(line), "[%02u:%02u:%02u.%03u] +%llu.%03llus %s",
             st.wHour, st.wMinute, st.wSecond, st.wMilliseconds,
             elapsed / 1000, elapsed % 1000, body);
    emit_line(line);
}

const char* event_name(WORD ev) {
    switch (ev) {
    case NIN_SELECT: return "NIN_SELECT";
    case NIN_KEYSELECT: return "NIN_KEYSELECT";
    case NIN_BALLOONSHOW: return "NIN_BALLOONSHOW";
    case NIN_BALLOONHIDE: return "NIN_BALLOONHIDE";
    case NIN_BALLOONTIMEOUT: return "NIN_BALLOONTIMEOUT";
    case NIN_BALLOONUSERCLICK: return "NIN_BALLOONUSERCLICK";
    case NIN_POPUPOPEN: return "NIN_POPUPOPEN";
    case NIN_POPUPCLOSE: return "NIN_POPUPCLOSE";
    case WM_CONTEXTMENU: return "WM_CONTEXTMENU";
    case WM_MOUSEMOVE: return "WM_MOUSEMOVE";
    case WM_LBUTTONDOWN: return "WM_LBUTTONDOWN";
    case WM_LBUTTONUP: return "WM_LBUTTONUP";
    case WM_LBUTTONDBLCLK: return "WM_LBUTTONDBLCLK";
    case WM_RBUTTONDOWN: return "WM_RBUTTONDOWN";
    case WM_RBUTTONUP: return "WM_RBUTTONUP";
    case WM_RBUTTONDBLCLK: return "WM_RBUTTONDBLCLK";
    case WM_MBUTTONDOWN: return "WM_MBUTTONDOWN";
    case WM_MBUTTONUP: return "WM_MBUTTONUP";
    case WM_MBUTTONDBLCLK: return "WM_MBUTTONDBLCLK";
    default: return nullptr;
    }
}

std::string mods_string() {
    std::string s;
    auto add = [&](const char* name) {
        if (!s.empty()) s += "|";
        s += name;
    };
    if (GetKeyState(VK_SHIFT) & 0x8000) add("Shift");
    if (GetKeyState(VK_CONTROL) & 0x8000) add("Ctrl");
    if (GetKeyState(VK_MENU) & 0x8000) add("Alt");
    if ((GetKeyState(VK_LWIN) & 0x8000) || (GetKeyState(VK_RWIN) & 0x8000)) add("Win");
    if (GetKeyState(VK_LBUTTON) & 0x8000) add("LButton");
    if (GetKeyState(VK_RBUTTON) & 0x8000) add("RButton");
    if (GetKeyState(VK_MBUTTON) & 0x8000) add("MButton");
    return s.empty() ? "none" : s;
}

void log_point(const char* what, int x, int y) {
    POINT cur{};
    GetCursorPos(&cur);
    logf("%s x=%d y=%d cursor=(%ld,%ld) mods=%s", what, x, y, cur.x, cur.y, mods_string().c_str());
}

// Logs a callback message received on uCallbackMessage. In NOTIFYICON_VERSION_4:
//   LOWORD(lParam) = notification event (NIN_*, WM_CONTEXTMENU, mouse message)
//   HIWORD(lParam) = icon id (uID)
//   wParam         = packed screen x,y (GET_X_LPARAM / GET_Y_LPARAM)
// Legacy (pre-v4) layout: wParam = icon id, lParam = event, coords from GetCursorPos.
void log_callback(WPARAM wp, LPARAM lp) {
    WORD ev = LOWORD(lp);
    WORD id = HIWORD(lp);
    int x = (short)LOWORD(wp);
    int y = (short)HIWORD(wp);
    const char* name = event_name(ev);
    char evbuf[48];
    if (name) snprintf(evbuf, sizeof(evbuf), "%s", name);
    else snprintf(evbuf, sizeof(evbuf), "0x%04X", ev);
    logf("callback event=%s(0x%04X) id=%u raw.wParam=0x%08llX raw.lParam=0x%08llX",
         evbuf, ev, id, (unsigned long long)wp, (unsigned long long)lp);
    log_point("  coords", x, y);
}

void add_icon() {
    ZeroMemory(&g_nid, sizeof(g_nid));
    g_nid.cbSize = sizeof(NOTIFYICONDATAW);
    g_nid.hWnd = g_hwnd;
    g_nid.uID = g_uid;
    g_nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP | NIF_SHOWTIP;
    g_nid.uCallbackMessage = WM_TRAY_CALLBACK;
    g_nid.hIcon = g_icon;
    wcsncpy_s(g_nid.szTip, g_name.c_str(), _TRUNCATE);
    BOOL ok = Shell_NotifyIconW(NIM_ADD, &g_nid);
    DWORD err = GetLastError();
    logf("NIM_ADD ok=%d lastError=%lu hwnd=%p uID=%u callback=0x%X(WM_APP+%u) name=\"%s\"",
         ok ? 1 : 0, err, (void*)g_hwnd, g_uid, WM_TRAY_CALLBACK, WM_TRAY_CALLBACK - WM_APP,
         to_utf8(g_name).c_str());
    if (ok) {
        NOTIFYICONDATAW v = g_nid;
        v.uVersion = NOTIFYICON_VERSION_4;
        BOOL vok = Shell_NotifyIconW(NIM_SETVERSION, &v);
        logf("NIM_SETVERSION version=4 ok=%d lastError=%lu", vok ? 1 : 0, GetLastError());
        g_added = true;
    }
}

void remove_icon() {
    if (!g_added) return;
    BOOL ok = Shell_NotifyIconW(NIM_DELETE, &g_nid);
    logf("NIM_DELETE ok=%d lastError=%lu", ok ? 1 : 0, GetLastError());
    g_added = false;
}

void probe_rect() {
    NOTIFYICONIDENTIFIER id{};
    id.cbSize = sizeof(id);
    id.hWnd = g_hwnd;
    id.uID = g_uid;
    RECT rc{};
    HRESULT hr = Shell_NotifyIconGetRect(&id, &rc);
    logf("Shell_NotifyIconGetRect(own icon) hr=0x%08lX rect=(%ld,%ld)-(%ld,%ld) size=%ldx%ld",
         (unsigned long)hr, rc.left, rc.top, rc.right, rc.bottom,
         rc.right - rc.left, rc.bottom - rc.top);
    if (SUCCEEDED(hr)) {
        HMONITOR mon = MonitorFromRect(&rc, MONITOR_DEFAULTTONEAREST);
        MONITORINFO mi{};
        mi.cbSize = sizeof(mi);
        GetMonitorInfoW(mon, &mi);
        logf("  monitor=(%ld,%ld)-(%ld,%ld) primary=%d", mi.rcMonitor.left, mi.rcMonitor.top,
             mi.rcMonitor.right, mi.rcMonitor.bottom,
             (mi.dwFlags & MONITORINFOF_PRIMARY) ? 1 : 0);
    }
}

void probe_windows() {
    struct Target { const wchar_t* cls; };
    const Target targets[] = {
        {L"Shell_TrayWnd"},
        {L"Shell_SecondaryTrayWnd"},
        {L"NotifyIconOverflowWindow"},
        {L"TopLevelWindowForOverflowXamlIsland"},
        {L"Windows.UI.Core.CoreWindow"},
    };
    for (const auto& t : targets) {
        int count = 0;
        HWND h = nullptr;
        for (;;) {
            h = FindWindowExW(nullptr, h, t.cls, nullptr);
            if (!h) break;
            ++count;
            if (count <= 4) {
                RECT rc{};
                GetWindowRect(h, &rc);
                wchar_t title[128] = L"";
                GetWindowTextW(h, title, 128);
                wchar_t cls[128] = L"";
                GetClassNameW(h, cls, 128);
                logf("window class=%s hwnd=%p visible=%d rect=(%ld,%ld)-(%ld,%ld) title=\"%s\"",
                     to_utf8(cls).c_str(), (void*)h, IsWindowVisible(h) ? 1 : 0,
                     rc.left, rc.top, rc.right, rc.bottom, to_utf8(title).c_str());
            }
        }
        logf("window class=%s count=%d", to_utf8(t.cls).c_str(), count);
    }
}

const char* control_type_name(CONTROLTYPEID t) {
    switch (t) {
    case UIA_ButtonControlTypeId: return "Button";
    case UIA_TextControlTypeId: return "Text";
    case UIA_ImageControlTypeId: return "Image";
    case UIA_PaneControlTypeId: return "Pane";
    case UIA_WindowControlTypeId: return "Window";
    case UIA_GroupControlTypeId: return "Group";
    case UIA_ToolBarControlTypeId: return "ToolBar";
    case UIA_CustomControlTypeId: return "Custom";
    case UIA_EditControlTypeId: return "Edit";
    case UIA_ListControlTypeId: return "List";
    case UIA_ListItemControlTypeId: return "ListItem";
    case UIA_MenuControlTypeId: return "Menu";
    case UIA_MenuItemControlTypeId: return "MenuItem";
    case UIA_SplitButtonControlTypeId: return "SplitButton";
    default: return "Other";
    }
}

void dump_element(IUIAutomationElement* el, int depth, int& budget) {
    if (!el || budget <= 0) return;
    --budget;
    BSTR name = nullptr, autoid = nullptr, cls = nullptr, lct = nullptr;
    el->get_CurrentName(&name);
    el->get_CurrentAutomationId(&autoid);
    el->get_CurrentClassName(&cls);
    el->get_CurrentLocalizedControlType(&lct);
    CONTROLTYPEID ct = 0;
    el->get_CurrentControlType(&ct);
    RECT rc{};
    el->get_CurrentBoundingRectangle(&rc);
    BOOL offscreen = FALSE;
    el->get_CurrentIsOffscreen(&offscreen);
    BOOL enabled = FALSE;
    el->get_CurrentIsEnabled(&enabled);
    std::string indent((size_t)depth * 2, ' ');
    logf("uia %s%s(%u) name=\"%s\" autoid=\"%s\" class=\"%s\" lct=\"%s\" rect=(%ld,%ld)-(%ld,%ld) offscreen=%d enabled=%d",
         indent.c_str(), control_type_name(ct), (unsigned)ct,
         name ? to_utf8(name).c_str() : "",
         autoid ? to_utf8(autoid).c_str() : "",
         cls ? to_utf8(cls).c_str() : "",
         lct ? to_utf8(lct).c_str() : "",
         rc.left, rc.top, rc.right, rc.bottom, offscreen ? 1 : 0, enabled ? 1 : 0);
    if (name) SysFreeString(name);
    if (autoid) SysFreeString(autoid);
    if (cls) SysFreeString(cls);
    if (lct) SysFreeString(lct);
    if (depth >= 6 || budget <= 0) return;

    IUIAutomationTreeWalker* walker = nullptr;
    if (FAILED(g_uia->get_ControlViewWalker(&walker)) || !walker) return;
    IUIAutomationElement* child = nullptr;
    HRESULT hr = walker->GetFirstChildElement(el, &child);
    while (SUCCEEDED(hr) && child && budget > 0) {
        dump_element(child, depth + 1, budget);
        IUIAutomationElement* next = nullptr;
        hr = walker->GetNextSiblingElement(child, &next);
        child->Release();
        child = next;
    }
    if (child) child->Release();
    walker->Release();
}

void dump_window_uia(const wchar_t* cls, int budget) {
    HWND h = FindWindowW(cls, nullptr);
    if (!h) {
        logf("uia class=%s hwnd=null (not found)", to_utf8(cls).c_str());
        return;
    }
    logf("uia dump begin class=%s hwnd=%p visible=%d budget=%d",
         to_utf8(cls).c_str(), (void*)h, IsWindowVisible(h) ? 1 : 0, budget);
    IUIAutomationElement* root = nullptr;
    HRESULT hr = g_uia->ElementFromHandle(h, &root);
    if (FAILED(hr) || !root) {
        logf("uia ElementFromHandle class=%s hr=0x%08lX", to_utf8(cls).c_str(), (unsigned long)hr);
        return;
    }
    int left = budget;
    dump_element(root, 0, left);
    root->Release();
    logf("uia dump end class=%s elements_logged=%d", to_utf8(cls).c_str(), budget - left);
}

void probe_uia() {
    HRESULT hr = CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED);
    logf("CoInitializeEx hr=0x%08lX", (unsigned long)hr);
    hr = CoCreateInstance(CLSID_CUIAutomation, nullptr, CLSCTX_INPROC_SERVER,
                          IID_IUIAutomation, (void**)&g_uia);
    logf("CoCreateInstance(CUIAutomation) hr=0x%08lX", (unsigned long)hr);
    if (SUCCEEDED(hr) || hr == RPC_E_CHANGED_MODE) {
        if (!g_uia && FAILED(CoCreateInstance(CLSID_CUIAutomation, nullptr, CLSCTX_INPROC_SERVER,
                                              IID_IUIAutomation, (void**)&g_uia))) {
            logf("uia unavailable");
            return;
        }
        dump_window_uia(L"Shell_TrayWnd", 90);
        dump_window_uia(L"NotifyIconOverflowWindow", 60);
        dump_window_uia(L"TopLevelWindowForOverflowXamlIsland", 60);
        if (!g_probe_overflow) {
            g_uia->Release();
            g_uia = nullptr;
        }
    }
}


void dump_overflow_and_find(const wchar_t* needle_wide) {
    HWND h = FindWindowW(L"TopLevelWindowForOverflowXamlIsland", nullptr);
    if (!h) h = FindWindowW(L"NotifyIconOverflowWindow", nullptr);
    if (!h) {
        logf("overflow: window not found");
        return;
    }
    wchar_t cls[128] = L"";
    GetClassNameW(h, cls, 128);
    logf("overflow: window class=%s hwnd=%p visible=%d", to_utf8(cls).c_str(), (void*)h,
         IsWindowVisible(h) ? 1 : 0);
    IUIAutomationElement* root = nullptr;
    HRESULT hr = g_uia->ElementFromHandle(h, &root);
    if (FAILED(hr) || !root) {
        logf("overflow: ElementFromHandle hr=0x%08lX", (unsigned long)hr);
        return;
    }
    int budget = 120;
    dump_element(root, 0, budget);
    // Search descendants for our fixture tooltip name.
    VARIANT v{};
    v.vt = VT_BSTR;
    v.bstrVal = SysAllocString(needle_wide);
    IUIAutomationCondition* cond = nullptr;
    hr = g_uia->CreatePropertyCondition(UIA_NamePropertyId, v, &cond);
    VariantClear(&v);
    if (SUCCEEDED(hr) && cond) {
        IUIAutomationElement* found = nullptr;
        hr = root->FindFirst(TreeScope_Descendants, cond, &found);
        if (SUCCEEDED(hr) && found) {
            RECT rc{};
            found->get_CurrentBoundingRectangle(&rc);
            CONTROLTYPEID ct = 0;
            found->get_CurrentControlType(&ct);
            BSTR cls2 = nullptr, lct = nullptr;
            found->get_CurrentClassName(&cls2);
            found->get_CurrentLocalizedControlType(&lct);
            logf("overflow: FOUND fixture icon by name \"%s\" type=%s(%u) class=\"%s\" lct=\"%s\" rect=(%ld,%ld)-(%ld,%ld)",
                 to_utf8(needle_wide).c_str(), control_type_name(ct), (unsigned)ct,
                 cls2 ? to_utf8(cls2).c_str() : "", lct ? to_utf8(lct).c_str() : "",
                 rc.left, rc.top, rc.right, rc.bottom);
            if (cls2) SysFreeString(cls2);
            if (lct) SysFreeString(lct);
            // Which UIA patterns does a Win11 third-party overflow icon button expose?
            struct Pat { PROPERTYID id; const char* name; };
            const Pat pats[] = {
                {UIA_InvokePatternId, "Invoke"},
                {UIA_TogglePatternId, "Toggle"},
                {UIA_ExpandCollapsePatternId, "ExpandCollapse"},
                {UIA_LegacyIAccessiblePatternId, "LegacyIAccessible"},
                {UIA_SelectionItemPatternId, "SelectionItem"},
            };
            for (const auto& pat : pats) {
                IUnknown* unk = nullptr;
                HRESULT phr = found->GetCurrentPattern(pat.id, &unk);
                logf("overflow: pattern %s hr=0x%08lX %s", pat.name, (unsigned long)phr,
                     (SUCCEEDED(phr) && unk) ? "available" : "absent");
                if (unk) unk->Release();
            }
            // Invoke our own fixture icon via UIA to see if the shell forwards a callback
            // to its owner window (no cursor injection).
            IUnknown* unk = nullptr;
            if (SUCCEEDED(found->GetCurrentPattern(UIA_InvokePatternId, &unk)) && unk) {
                logf("overflow: invoking fixture icon via UIA InvokePattern...");
                HRESULT ihr = ((IUIAutomationInvokePattern*)unk)->Invoke();
                logf("overflow: Invoke returned hr=0x%08lX", (unsigned long)ihr);
                unk->Release();
                Sleep(600);
            }
            found->Release();
        } else {
            logf("overflow: fixture icon \"%s\" NOT found in overflow UIA tree (hr=0x%08lX)",
                 to_utf8(needle_wide).c_str(), (unsigned long)hr);
        }
        cond->Release();
    }
    root->Release();
}

bool toggle_overflow_via_uia() {
    HWND tray = FindWindowW(L"Shell_TrayWnd", nullptr);
    if (!tray || !g_uia) return false;
    IUIAutomationElement* root = nullptr;
    if (FAILED(g_uia->ElementFromHandle(tray, &root)) || !root) return false;
    IUIAutomationCondition* cond = nullptr;
    bool ok = false;
    VARIANT av{};
    av.vt = VT_BSTR;
    av.bstrVal = SysAllocString(L"SystemTrayIcon");
    HRESULT chr = g_uia->CreatePropertyCondition(UIA_AutomationIdPropertyId, av, &cond);
    VariantClear(&av);
    if (SUCCEEDED(chr) && cond) {
        IUIAutomationElementArray* arr = nullptr;
        if (SUCCEEDED(root->FindAll(TreeScope_Descendants, cond, &arr)) && arr) {
            int len = 0;
            arr->get_Length(&len);
            IUIAutomationElement* best = nullptr;
            long best_left = 0x7FFFFFFF;
            for (int i = 0; i < len; ++i) {
                IUIAutomationElement* el = nullptr;
                if (FAILED(arr->GetElement(i, &el)) || !el) continue;
                // Chevron is the leftmost SystemTray.AccentButton in the tray.
                BSTR cls = nullptr;
                el->get_CurrentClassName(&cls);
                bool accent = cls && wcscmp(cls, L"SystemTray.AccentButton") == 0;
                if (cls) SysFreeString(cls);
                RECT rc{};
                el->get_CurrentBoundingRectangle(&rc);
                if (accent && rc.left < best_left) {
                    best_left = rc.left;
                    if (best) best->Release();
                    best = el;
                } else {
                    el->Release();
                }
            }
            arr->Release();
            if (best) {
                BSTR nm = nullptr;
                best->get_CurrentName(&nm);
                logf("overflow: chevron candidate name=\"%s\" left=%ld", nm ? to_utf8(nm).c_str() : "", best_left);
                if (nm) SysFreeString(nm);
                IUIAutomationTogglePattern* tp = nullptr;
                IUIAutomationInvokePattern* ip = nullptr;
                if (SUCCEEDED(best->GetCurrentPattern(UIA_TogglePatternId, (IUnknown**)&tp)) && tp) {
                    ToggleState st = ToggleState_Off;
                    tp->get_CurrentToggleState(&st);
                    logf("overflow: using TogglePattern (state=%d)", (int)st);
                    ok = SUCCEEDED(tp->Toggle());
                    tp->Release();
                } else if (SUCCEEDED(best->GetCurrentPattern(UIA_InvokePatternId, (IUnknown**)&ip)) && ip) {
                    logf("overflow: using InvokePattern");
                    ok = SUCCEEDED(ip->Invoke());
                    ip->Release();
                } else {
                    logf("overflow: chevron has no Toggle/Invoke pattern");
                }
                best->Release();
            }
        }
    }
    if (cond) cond->Release();
    root->Release();
    return ok;
}

void probe_overflow() {
    if (!g_uia) {
        logf("overflow: UIA unavailable");
        return;
    }
    HWND ov = FindWindowW(L"TopLevelWindowForOverflowXamlIsland", nullptr);
    if (!ov) ov = FindWindowW(L"NotifyIconOverflowWindow", nullptr);
    logf("overflow: before toggle visible=%d", (ov && IsWindowVisible(ov)) ? 1 : 0);
    bool opened = toggle_overflow_via_uia();
    logf("overflow: toggle invoke ok=%d", opened ? 1 : 0);
    if (opened) {
        Sleep(700);
        dump_overflow_and_find(g_name.c_str());
        bool closed_ok = toggle_overflow_via_uia();
        logf("overflow: toggle close ok=%d", closed_ok ? 1 : 0);
        Sleep(400);
        ov = FindWindowW(L"TopLevelWindowForOverflowXamlIsland", nullptr);
        if (!ov) ov = FindWindowW(L"NotifyIconOverflowWindow", nullptr);
        logf("overflow: after toggle visible=%d", (ov && IsWindowVisible(ov)) ? 1 : 0);
    }
    if (g_uia) {
        g_uia->Release();
        g_uia = nullptr;
    }
}

void simulate_click() {
    RECT rc{};
    int x = 960, y = 1040;
    NOTIFYICONIDENTIFIER id{};
    id.cbSize = sizeof(id);
    id.hWnd = g_hwnd;
    id.uID = g_uid;
    if (SUCCEEDED(Shell_NotifyIconGetRect(&id, &rc))) {
        x = (rc.left + rc.right) / 2;
        y = (rc.top + rc.bottom) / 2;
    }
    WPARAM pt = MAKEWPARAM((short)x, (short)y);
    g_seq.clear();
    if (g_right) {
        // v4: right click / keyboard context menu is delivered as WM_CONTEXTMENU event.
        g_seq.push_back({WM_TRAY_CALLBACK, pt, MAKELPARAM((WORD)WM_CONTEXTMENU, (WORD)g_uid), 0});
    } else if (g_double) {
        // v4 documented events: NIN_SELECT for selection, WM_LBUTTONDBLCLK for double click.
        g_seq.push_back({WM_TRAY_CALLBACK, pt, MAKELPARAM((WORD)NIN_SELECT, (WORD)g_uid), 0});
        g_seq.push_back({WM_TRAY_CALLBACK, pt, MAKELPARAM((WORD)WM_LBUTTONDOWN, (WORD)g_uid), 40});
        g_seq.push_back({WM_TRAY_CALLBACK, pt, MAKELPARAM((WORD)WM_LBUTTONUP, (WORD)g_uid), 40});
        g_seq.push_back({WM_TRAY_CALLBACK, pt, MAKELPARAM((WORD)WM_LBUTTONDBLCLK, (WORD)g_uid), 60});
        g_seq.push_back({WM_TRAY_CALLBACK, pt, MAKELPARAM((WORD)WM_LBUTTONUP, (WORD)g_uid), 40});
    } else {
        g_seq.push_back({WM_TRAY_CALLBACK, pt, MAKELPARAM((WORD)WM_LBUTTONDOWN, (WORD)g_uid), 0});
        g_seq.push_back({WM_TRAY_CALLBACK, pt, MAKELPARAM((WORD)WM_LBUTTONUP, (WORD)g_uid), 40});
        g_seq.push_back({WM_TRAY_CALLBACK, pt, MAKELPARAM((WORD)NIN_SELECT, (WORD)g_uid), 60});
        g_seq.push_back({WM_TRAY_CALLBACK, pt, MAKELPARAM((WORD)WM_LBUTTONUP, (WORD)g_uid), 40});
    }
    const char* kind = g_right ? "right" : (g_double ? "double" : "left");
    logf("simulate click kind=%s anchor=(%d,%d) messages=%zu (PostMessage to callback 0x%X)",
         kind, x, y, g_seq.size(), WM_TRAY_CALLBACK);
    for (size_t i = 1; i < g_seq.size(); ++i) {
        if (g_seq[i].delay_ms == 0) continue;
        // Cumulative schedule handled by TIMER_SEQ; store cumulative in delay_ms.
        g_seq[i].delay_ms += g_seq[i - 1].delay_ms;
    }
    SetTimer(g_hwnd, TIMER_SEQ, 1, nullptr);
}

void pump_sequence() {
    static size_t next = 0;
    static ULONGLONG started = 0;
    if (next == 0) started = GetTickCount64();
    ULONGLONG now = GetTickCount64();
    while (next < g_seq.size()) {
        DWORD due = g_seq[next].delay_ms;
        if (now - started < due) break;
        PostMessageW(g_hwnd, g_seq[next].msg, g_seq[next].wp, g_seq[next].lp);
        ++next;
    }
    if (next >= g_seq.size()) {
        KillTimer(g_hwnd, TIMER_SEQ);
        next = 0;
        g_click_done = true;
        logf("simulate sequence posted");
    }
}

LRESULT CALLBACK wnd_proc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
    if (g_taskbar_created && msg == g_taskbar_created) {
        logf("msg TaskbarCreated (0x%04X) - shell restarted, icon was removed", g_taskbar_created);
        g_added = false;
        add_icon();
        return 0;
    }
    switch (msg) {
    case WM_TRAY_CALLBACK:
        log_callback(wp, lp);
        return 0;
    case WM_CONTEXTMENU:
        // Only log direct arrivals if not the callback (callback carries wParam=pt, lParam=event|id).
        logf("msg WM_CONTEXTMENU direct wParam=0x%08llX lParam=0x%08llX",
             (unsigned long long)wp, (unsigned long long)lp);
        return 0;
    case WM_COMMAND:
        logf("msg WM_COMMAND id=%u code=%u lParam=0x%08llX", LOWORD(wp), HIWORD(wp), (unsigned long long)lp);
        return 0;
    case WM_LBUTTONDOWN:
    case WM_LBUTTONUP:
    case WM_LBUTTONDBLCLK:
    case WM_RBUTTONDOWN:
    case WM_RBUTTONUP:
    case WM_RBUTTONDBLCLK:
    case WM_MOUSEMOVE:
        logf("msg direct mouse 0x%04X wParam=0x%08llX lParam=0x%08llX",
             msg, (unsigned long long)wp, (unsigned long long)lp);
        return 0;
    case WM_TIMER:
        if (wp == TIMER_CLICK) {
            KillTimer(hwnd, TIMER_CLICK);
            if (!g_click_done) simulate_click();
        } else if (wp == TIMER_SEQ) {
            pump_sequence();
        } else if (wp == TIMER_QUIT) {
            KillTimer(hwnd, TIMER_QUIT);
            logf("timer seconds=%d elapsed - closing", g_seconds);
            PostMessageW(hwnd, WM_CLOSE, 0, 0);
        }
        return 0;
    case WM_CLOSE:
        logf("msg WM_CLOSE");
        DestroyWindow(hwnd);
        return 0;
    case WM_DESTROY:
        logf("msg WM_DESTROY");
        g_hwnd = nullptr;
        PostQuitMessage(0);
        return 0;
    default:
        return DefWindowProcW(hwnd, msg, wp, lp);
    }
}

void usage() {
    const char* text =
        "tray_fixture.exe [--seconds N] [--log PATH] [--name TEXT] [--uid ID]\n"
        "                 [--click [DELAY_MS] [--right] [--double]]\n"
        "                 [--probe] [--probe-uia] [--probe-overflow] [--help]\n"
        "  --seconds N     run duration before NIM_DELETE + exit (default 4)\n"
        "  --log PATH      also write the log to PATH (truncated)\n"
        "  --click [MS]    after MS ms (default 600) post synthetic v4 callback messages\n"
        "  --right         right click (WM_CONTEXTMENU) instead of left\n"
        "  --double        double click sequence instead of single\n"
        "  --probe         log Shell_NotifyIconGetRect + tray window classes\n"
        "  --probe-uia     dump UIA tree of taskbar/overflow windows (reads only)\n"
        "  --probe-overflow  toggle the overflow chevron via UIA, dump its tree, close it\n";
    emit_line(text);
}

bool parse_args(int argc, wchar_t** argv) {
    for (int i = 1; i < argc; ++i) {
        std::wstring a = argv[i];
        auto next_int = [&](int def) -> int {
            if (i + 1 < argc) {
                wchar_t* end = nullptr;
                long v = wcstol(argv[i + 1], &end, 10);
                if (end && *end == 0 && end != argv[i + 1]) {
                    ++i;
                    return (int)v;
                }
            }
            return def;
        };
        if (a == L"--help" || a == L"-h") { usage(); return false; }
        else if (a == L"--seconds") g_seconds = next_int(4);
        else if (a == L"--log") { if (i + 1 < argc) { g_log_path = argv[++i]; } }
        else if (a == L"--name") { if (i + 1 < argc) g_name = argv[++i]; }
        else if (a == L"--uid") g_uid = (UINT)next_int(1);
        else if (a == L"--click") { g_click = true; g_click_delay = next_int(600); }
        else if (a == L"--right") g_right = true;
        else if (a == L"--double") g_double = true;
        else if (a == L"--probe") g_probe = true;
        else if (a == L"--probe-uia") g_probe_uia = true;
        else if (a == L"--probe-overflow") { g_probe_uia = true; g_probe_overflow = true; }
        else {
            emit_line(("unknown argument: " + to_utf8(a)).c_str());
            usage();
            return false;
        }
    }
    return true;
}

} // namespace

int WINAPI WinMain(HINSTANCE inst, HINSTANCE, LPSTR, int) {
    // Match physical-pixel coordinates across GetRect, taskbar and UIA (probe only).
    SetProcessDPIAware();
    int argc = 0;
    wchar_t** argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    g_start_tick = GetTickCount64();
    if (argc <= 0 || !argv) return 2;
    if (!parse_args(argc, argv)) { LocalFree(argv); return 0; }
    LocalFree(argv);

    // stdout is only usable when redirected (e.g. by a test harness); check validity without
    // spamming a dialog in a -mwindows build.
    HANDLE out = GetStdHandle(STD_OUTPUT_HANDLE);
    if (out && out != INVALID_HANDLE_VALUE && GetFileType(out) != FILE_TYPE_UNKNOWN) {
        g_stdout_ok = true;
    }
    if (!g_log_path.empty()) {
        g_log = _wfopen(g_log_path.c_str(), L"wb");
        if (!g_log) logf("failed to open log path \"%s\"", to_utf8(g_log_path).c_str());
    }

    logf("tray_fixture start pid=%lu seconds=%d click=%d delay=%d right=%d double=%d probe=%d probe_uia=%d",
         GetCurrentProcessId(), g_seconds, g_click ? 1 : 0, g_click_delay, g_right ? 1 : 0,
         g_double ? 1 : 0, g_probe ? 1 : 0, g_probe_uia ? 1 : 0);

    WNDCLASSEXW wc{};
    wc.cbSize = sizeof(wc);
    wc.lpfnWndProc = wnd_proc;
    wc.hInstance = inst;
    wc.lpszClassName = L"TidebarTrayFixtureWnd";
    if (!RegisterClassExW(&wc)) {
        logf("RegisterClassEx failed err=%lu", GetLastError());
        return 3;
    }
    g_hwnd = CreateWindowExW(0, wc.lpszClassName, L"TidebarTrayFixture", WS_OVERLAPPED,
                             0, 0, 0, 0, nullptr, nullptr, inst, nullptr);
    if (!g_hwnd) {
        logf("CreateWindowEx failed err=%lu", GetLastError());
        return 3;
    }
    g_icon = LoadIconW(nullptr, IDI_APPLICATION);
    g_taskbar_created = RegisterWindowMessageW(L"TaskbarCreated");

    add_icon();
    if (g_probe) {
        probe_rect();
        probe_windows();
    }
    if (g_probe_uia) probe_uia();
    if (g_probe_overflow) probe_overflow();

    if (g_click) SetTimer(g_hwnd, TIMER_CLICK, (UINT)(g_click_delay < 1 ? 1 : g_click_delay), nullptr);
    if (g_seconds > 0) SetTimer(g_hwnd, TIMER_QUIT, (UINT)g_seconds * 1000u, nullptr);

    MSG m{};
    while (GetMessageW(&m, nullptr, 0, 0) > 0) {
        TranslateMessage(&m);
        DispatchMessageW(&m);
    }

    remove_icon();
    logf("tray_fixture exit");
    if (g_log) fclose(g_log);
    return 0;
}
