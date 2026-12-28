// PRD-ID: D-03, X-09
// Tidebar tray host — UI Automation mirror of the Windows 11 notification area.
//
// Windows has no API to enumerate other processes' Shell_NotifyIcon registrations, and
// hooking explorer.exe is out of scope (see docs/verify/spikes/tray.md). What is reachable
// from an ordinary unprivileged process is Explorer's own UIA tree:
//   * visible tray-area buttons under Shell_TrayWnd  (AutomationId="SystemTrayIcon",
//     ClassName="SystemTray.AccentButton" / "SystemTray.ShowDesktopButton"; the overflow
//     chevron is the leftmost AccentButton, localized names are never matched);
//   * third-party overflow icons inside the flyout window
//     TopLevelWindowForOverflowXamlIsland (AutomationId="NotifyItemIcon",
//     ClassName="SystemTray.NormalButton", Name = tooltip text, 60x60 physical-px cells).
// The flyout is opened and closed by invoking the chevron through IUIAutomationInvokePattern;
// invoking a third-party overflow icon delivers a real left click (WM_LBUTTONDOWN/UP +
// NIN_SELECT) to its owner. No cursor movement, no injection, no hooks.
//
// Plain C ABI (`tb_tray_*`), UTF-8 names, physical-pixel screen rects. Single-threaded:
// call from the UI thread only (COM is initialized on demand; an existing STA/MTA is reused).
// Every export is defensive: 0 / -1 when Explorer, the taskbar or UIA is unavailable.
// No C++ stdlib is used so the TU builds both inside Blood's static-CRT exe and standalone
// (tools/tray_probe.cpp, mingw clang++).
//
// Timing (Windows 11 26300, measured): a cold tb_tray_refresh() costs ~0.6-0.75 s because
// Explorer animates the overflow flyout (open ~125 ms, layout settle ~260 ms, close ~300 ms).
// When the flyout is already open only the UIA scan runs (~0.1 s). Callers must throttle
// and never run refresh() inside a render frame (see CONTRACT-TRAY.md).

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif

#include <windows.h>
#include <objbase.h>
#include <oleauto.h>
#include <uiautomation.h>

#include <cstdint>
#include <cstddef>
#include <cstring>
#include <cwchar>

namespace {

constexpr int32_t kMaxIcons = 64;      // cached icon cap (contract 0..=64)
constexpr int32_t kMaxNodes = 96;      // raw UIA button cap per scan
constexpr size_t kNameCap = 256;       // UTF-16 name buffer (tooltip max is 127 + NUL)
constexpr size_t kAttrCap = 64;        // class buffer
constexpr UINT kOpenWaitMs = 320;      // wait for the overflow flyout to become visible
constexpr UINT kSettleWaitMs = 450;    // wait for the open animation to finish (layout stable)
constexpr UINT kCloseWaitMs = 320;     // wait for the close animation to hide the flyout
constexpr DWORD kClickSettleMs = 40;   // let Explorer dispatch Invoke's click before closing

// CUIAutomation coclass / IUIAutomation interface GUIDs. MSVC and clang-cl resolve them from
// the header attributes (no uuid.lib in the Blood link); MinGW-w64 defines IID_/CLSID_
// symbols in libuuid for the standalone probe build.
#if defined(_MSC_VER)
#define TB_UIA_CLSID (&__uuidof(CUIAutomation))
#define TB_UIA_IID (&__uuidof(IUIAutomation))
#else
#define TB_UIA_CLSID (&CLSID_CUIAutomation)
#define TB_UIA_IID (&IID_IUIAutomation)
#endif

enum Kind : int32_t {
    KIND_OVERFLOW = 0, // third-party icon inside the overflow flyout
    KIND_SYSTEM = 1,   // visible taskbar tray button (clock, network, volume, power, ...)
    KIND_PINNED = 2,   // visible third-party icon pinned to the taskbar
};

struct Entry {
    int32_t kind;
    RECT rc;
    wchar_t name[kNameCap];
};

struct Found {
    int32_t kind;
    RECT rc;
    wchar_t name[kNameCap];
};

struct FoundList {
    Found items[kMaxNodes];
    int32_t n;
};

struct ElemList {
    IUIAutomationElement* items[kMaxNodes];
    int32_t n;
};

struct TrayNode {
    IUIAutomationElement* el;
    int32_t kind;
    RECT rc;
};

Entry g_entries[kMaxIcons];
int32_t g_count = 0;
IUIAutomation* g_uia = nullptr;
bool g_com_attempted = false;

// ---------- small helpers ----------

void copy_wide(wchar_t* dst, size_t cap, const wchar_t* src) {
    if (!dst || cap == 0) return;
    dst[0] = 0;
    if (!src) return;
    size_t n = wcslen(src);
    if (n >= cap) n = cap - 1;
    if (n > 0) wmemcpy(dst, src, n);
    dst[n] = 0;
}

int32_t iabs32(int32_t v) { return v < 0 ? -v : v; }

bool rect_eq(const RECT& a, const RECT& b) {
    return a.left == b.left && a.top == b.top && a.right == b.right && a.bottom == b.bottom;
}

void release_list(ElemList& l) {
    for (int32_t i = 0; i < l.n; ++i) {
        if (l.items[i]) l.items[i]->Release();
        l.items[i] = nullptr;
    }
    l.n = 0;
}

IUIAutomation* uia_instance() {
    if (g_uia) return g_uia;
    if (!g_com_attempted) {
        g_com_attempted = true;
        // S_OK / S_FALSE / RPC_E_CHANGED_MODE (thread already STA or MTA): all usable for
        // the in-proc CUIAutomation client, so the caller's apartment is left untouched.
        CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED);
    }
    IUIAutomation* p = nullptr;
    HRESULT hr = CoCreateInstance(*TB_UIA_CLSID, nullptr, CLSCTX_INPROC_SERVER,
                                  *TB_UIA_IID, (void**)&p);
    if (FAILED(hr) || !p) return nullptr;
    g_uia = p;
    return g_uia;
}

// Copy one string property (Name / AutomationId / ClassName) of `el` into `out`.
void get_str_prop(IUIAutomationElement* el, PROPERTYID pid, wchar_t* out, size_t cap) {
    if (!out || cap == 0) return;
    out[0] = 0;
    if (!el) return;
    BSTR b = nullptr;
    HRESULT hr = E_FAIL;
    if (pid == UIA_NamePropertyId) hr = el->get_CurrentName(&b);
    else if (pid == UIA_AutomationIdPropertyId) hr = el->get_CurrentAutomationId(&b);
    else if (pid == UIA_ClassNamePropertyId) hr = el->get_CurrentClassName(&b);
    if (SUCCEEDED(hr) && b) copy_wide(out, cap, b);
    if (b) SysFreeString(b);
}

// Append every non-empty Button descendant of `root` whose property `pid` equals `value`.
// Elements stay AddRef'd in `out`.
void find_elements(IUIAutomation* uia, IUIAutomationElement* root, PROPERTYID pid,
                   const wchar_t* value, ElemList& out) {
    if (!uia || !root || !value || !value[0] || out.n >= kMaxNodes) return;
    BSTR bv = SysAllocString(value);
    if (!bv) return;
    VARIANT v;
    VariantInit(&v);
    v.vt = VT_BSTR;
    v.bstrVal = bv;
    IUIAutomationCondition* cond = nullptr;
    HRESULT hr = uia->CreatePropertyCondition(pid, v, &cond);
    VariantClear(&v); // also frees bv
    if (FAILED(hr) || !cond) return;
    IUIAutomationElementArray* arr = nullptr;
    hr = root->FindAll(TreeScope_Descendants, cond, &arr);
    cond->Release();
    if (FAILED(hr) || !arr) return;
    int len = 0;
    arr->get_Length(&len);
    for (int i = 0; i < len && out.n < kMaxNodes; ++i) {
        IUIAutomationElement* e = nullptr;
        if (FAILED(arr->GetElement(i, &e)) || !e) continue;
        CONTROLTYPEID ct = 0;
        RECT rc{};
        bool ok = SUCCEEDED(e->get_CurrentControlType(&ct)) && ct == UIA_ButtonControlTypeId
                  && SUCCEEDED(e->get_CurrentBoundingRectangle(&rc))
                  && rc.right > rc.left && rc.bottom > rc.top;
        if (ok) out.items[out.n++] = e;
        else e->Release();
    }
    arr->Release();
}

// Visible taskbar tray-area buttons, overflow chevron removed, sorted left->right then
// top->bottom. `nodes` holds AddRef'd elements with their KIND_* and physical-pixel rects;
// caller must release each `nodes[i].el`.
// Note: on Windows 11 26300 the SystemTrayIcon buttons live under the TaskbarFrame automation
// peer, not under the TrayNotifyWnd pane (measured: FindAll under TrayNotifyWnd returns 0,
// so the search runs on the Shell_TrayWnd element itself).
bool tray_elements(IUIAutomation* uia, TrayNode* nodes, int32_t& nn, int32_t cap) {
    nn = 0;
    if (!uia) return false;
    HWND tray = FindWindowW(L"Shell_TrayWnd", nullptr);
    if (!tray) return false;
    IUIAutomationElement* root = nullptr;
    if (FAILED(uia->ElementFromHandle(tray, &root)) || !root) return false;

    // Both queries are needed; `origin` tells which automation id matched (saves a getter).
    ElemList raw;
    raw.n = 0;
    const int32_t origin_tray = 0;
    const int32_t origin_notify = 1;
    find_elements(uia, root, UIA_AutomationIdPropertyId, L"SystemTrayIcon", raw);
    int32_t split_tray = raw.n;
    find_elements(uia, root, UIA_AutomationIdPropertyId, L"NotifyItemIcon", raw);
    root->Release();

    TrayNode all[kMaxNodes];
    bool accent[kMaxNodes];
    int32_t an = 0;
    for (int32_t i = 0; i < raw.n && an < kMaxNodes; ++i) {
        IUIAutomationElement* e = raw.items[i];
        if (!e) continue;
        RECT rc{};
        if (FAILED(e->get_CurrentBoundingRectangle(&rc))) continue;
        bool dup = false;
        for (int32_t j = 0; j < an; ++j) {
            if (rect_eq(all[j].rc, rc)) {
                dup = true;
                break;
            }
        }
        if (dup) continue;
        const int32_t origin = i < split_tray ? origin_tray : origin_notify;
        bool is_accent = false;
        bool third_party = origin == origin_notify;
        if (origin == origin_tray) {
            wchar_t cls[kAttrCap];
            get_str_prop(e, UIA_ClassNamePropertyId, cls, kAttrCap);
            is_accent = wcscmp(cls, L"SystemTray.AccentButton") == 0;
            if (wcscmp(cls, L"SystemTray.NormalButton") == 0) third_party = true;
        }
        all[an].el = e;
        all[an].kind = third_party ? KIND_PINNED : KIND_SYSTEM;
        all[an].rc = rc;
        accent[an] = is_accent && !third_party;
        raw.items[i] = nullptr; // transfer ownership
        ++an;
    }
    release_list(raw);

    // The overflow chevron is the leftmost SystemTrayIcon + SystemTray.AccentButton.
    int32_t chev = -1;
    LONG best_left = 0;
    for (int32_t i = 0; i < an; ++i) {
        if (!accent[i]) continue;
        if (chev < 0 || all[i].rc.left < best_left) {
            chev = i;
            best_left = all[i].rc.left;
        }
    }

    // Insertion sort the remaining buttons by (left, top): tray buttons sit left to right.
    TrayNode sorted[kMaxNodes];
    int32_t sn = 0;
    for (int32_t i = 0; i < an; ++i) {
        if (i == chev) continue;
        TrayNode key = all[i];
        int32_t j = sn - 1;
        while (j >= 0 && (sorted[j].rc.left > key.rc.left
                          || (sorted[j].rc.left == key.rc.left && sorted[j].rc.top > key.rc.top))) {
            sorted[j + 1] = sorted[j];
            --j;
        }
        sorted[j + 1] = key;
        ++sn;
    }
    for (int32_t i = 0; i < sn && nn < cap; ++i) nodes[nn++] = sorted[i];
    for (int32_t i = nn; i < sn; ++i) {
        if (sorted[i].el) sorted[i].el->Release();
    }
    return true;
}

// Overflow flyout window: Win11 XAML island first, legacy class second. Prefers a visible one.
HWND find_overflow_window() {
    static const wchar_t* const kClasses[2] = {
        L"TopLevelWindowForOverflowXamlIsland",
        L"NotifyIconOverflowWindow",
    };
    for (int c = 0; c < 2; ++c) {
        HWND first = nullptr;
        HWND h = nullptr;
        for (int guard = 0; guard < 8; ++guard) {
            h = FindWindowExW(nullptr, h, kClasses[c], nullptr);
            if (!h) break;
            if (IsWindowVisible(h)) return h;
            if (!first) first = h;
        }
        if (first) return first;
    }
    return nullptr;
}

bool overflow_visible(HWND h) { return h && IsWindow(h) && IsWindowVisible(h); }

// First overflow icon button's bounding rect (cheap stability probe; does not allocate a
// full element list). Returns false while the flyout has no buttons yet.
bool overflow_first_rect(IUIAutomation* uia, HWND ov, RECT& out) {
    if (!uia || !ov) return false;
    IUIAutomationElement* root = nullptr;
    if (FAILED(uia->ElementFromHandle(ov, &root)) || !root) return false;
    BSTR bv = SysAllocString(L"NotifyItemIcon");
    if (!bv) {
        root->Release();
        return false;
    }
    VARIANT v;
    VariantInit(&v);
    v.vt = VT_BSTR;
    v.bstrVal = bv;
    IUIAutomationCondition* cond = nullptr;
    HRESULT hr = uia->CreatePropertyCondition(UIA_AutomationIdPropertyId, v, &cond);
    VariantClear(&v);
    IUIAutomationElement* el = nullptr;
    if (SUCCEEDED(hr) && cond) {
        hr = root->FindFirst(TreeScope_Descendants, cond, &el);
        cond->Release();
    }
    root->Release();
    bool ok = SUCCEEDED(hr) && el && SUCCEEDED(el->get_CurrentBoundingRectangle(&out))
              && out.right > out.left && out.bottom > out.top;
    if (el) el->Release();
    return ok;
}

// The XAML flyout populates its buttons asynchronously and animates its layout in; the icon
// rects are clipped until the open animation finishes. Wait until the first icon's rect is
// identical across two consecutive samples (25 ms apart).
bool wait_overflow_settled(IUIAutomation* uia, UINT timeout_ms) {
    ULONGLONG start = GetTickCount64();
    RECT prev{0, 0, 0, 0};
    bool has_prev = false;
    for (;;) {
        HWND ov = find_overflow_window();
        RECT rc{};
        if (ov && overflow_first_rect(uia, ov, rc)) {
            if (has_prev && rect_eq(prev, rc)) return true;
            prev = rc;
            has_prev = true;
        } else {
            has_prev = false;
        }
        if (GetTickCount64() - start >= (ULONGLONG)timeout_ms) return false;
        Sleep(25);
    }
}

IUIAutomationElement* find_chevron(IUIAutomation* uia) {
    if (!uia) return nullptr;
    HWND tray = FindWindowW(L"Shell_TrayWnd", nullptr);
    if (!tray) return nullptr;
    IUIAutomationElement* root = nullptr;
    if (FAILED(uia->ElementFromHandle(tray, &root)) || !root) return nullptr;
    ElemList els;
    els.n = 0;
    find_elements(uia, root, UIA_AutomationIdPropertyId, L"SystemTrayIcon", els);
    root->Release();
    IUIAutomationElement* best = nullptr;
    LONG best_left = 0;
    for (int32_t i = 0; i < els.n; ++i) {
        wchar_t cls[kAttrCap];
        get_str_prop(els.items[i], UIA_ClassNamePropertyId, cls, kAttrCap);
        if (wcscmp(cls, L"SystemTray.AccentButton") != 0) continue;
        RECT rc{};
        if (FAILED(els.items[i]->get_CurrentBoundingRectangle(&rc))) continue;
        if (!best || rc.left < best_left) {
            if (best) best->Release();
            best = els.items[i];
            els.items[i] = nullptr; // transfer
            best_left = rc.left;
        }
    }
    release_list(els);
    return best;
}

int32_t invoke_pattern(IUIAutomationElement* el) {
    if (!el) return 0;
    IUIAutomationInvokePattern* ip = nullptr;
    HRESULT hr = el->GetCurrentPattern(UIA_InvokePatternId, (IUnknown**)&ip);
    if (FAILED(hr) || !ip) return 0;
    hr = ip->Invoke();
    ip->Release();
    return SUCCEEDED(hr) ? 1 : 0;
}

int32_t invoke_chevron(IUIAutomation* uia) {
    IUIAutomationElement* chev = find_chevron(uia);
    if (!chev) return 0;
    int32_t ok = invoke_pattern(chev);
    chev->Release();
    return ok;
}

bool wait_overflow_state(bool want_open, UINT timeout_ms) {
    ULONGLONG start = GetTickCount64();
    for (;;) {
        HWND h = find_overflow_window();
        if (overflow_visible(h) == want_open) return true;
        if (GetTickCount64() - start >= (ULONGLONG)timeout_ms) return false;
        Sleep(10);
    }
}

int32_t overflow_open_impl(IUIAutomation* uia) {
    if (!uia) return 0;
    HWND ov = find_overflow_window();
    if (!ov) return 0;
    if (IsWindowVisible(ov)) return 1;
    if (!invoke_chevron(uia)) return 0;
    return wait_overflow_state(true, kOpenWaitMs) ? 1 : 0;
}

int32_t overflow_close_impl(IUIAutomation* uia) {
    if (!uia) return 0;
    HWND ov = find_overflow_window();
    if (!ov) return 1; // no flyout window at all: nothing is open
    if (!IsWindowVisible(ov)) return 1;
    if (!invoke_chevron(uia)) return 0;
    return wait_overflow_state(false, kCloseWaitMs) ? 1 : 0;
}

// Overflow icon buttons inside `ov` (caller ensures the flyout is open and settled).
// Returns the count; rects and tooltip names are physical/UTF-16 copies.
int32_t scan_overflow(IUIAutomation* uia, HWND ov, FoundList& out) {
    out.n = 0;
    if (!uia || !ov) return 0;
    IUIAutomationElement* root = nullptr;
    if (FAILED(uia->ElementFromHandle(ov, &root)) || !root) return 0;
    ElemList els;
    els.n = 0;
    find_elements(uia, root, UIA_AutomationIdPropertyId, L"NotifyItemIcon", els);
    if (els.n == 0) {
        // Fallback when the automation id differs but the class is still the tray button.
        find_elements(uia, root, UIA_ClassNamePropertyId, L"SystemTray.NormalButton", els);
    }
    root->Release();
    for (int32_t i = 0; i < els.n && out.n < kMaxNodes; ++i) {
        Found f;
        f.kind = KIND_OVERFLOW;
        f.rc.left = f.rc.top = f.rc.right = f.rc.bottom = 0;
        f.name[0] = 0;
        if (FAILED(els.items[i]->get_CurrentBoundingRectangle(&f.rc))) continue;
        get_str_prop(els.items[i], UIA_NamePropertyId, f.name, kNameCap);
        bool dup = false;
        for (int32_t j = 0; j < out.n; ++j) {
            if (rect_eq(out.items[j].rc, f.rc)) {
                dup = true;
                break;
            }
        }
        if (!dup) out.items[out.n++] = f;
    }
    release_list(els);
    return out.n;
}

// Find the overflow element for cached entry (position `pos` in flyout order, tooltip
// `name`). Caller ensures the flyout is open. Returns an AddRef'd element or nullptr.
IUIAutomationElement* find_overflow_target(IUIAutomation* uia, HWND ov, int32_t pos,
                                           const wchar_t* name) {
    if (!uia || !ov) return nullptr;
    IUIAutomationElement* root = nullptr;
    if (FAILED(uia->ElementFromHandle(ov, &root)) || !root) return nullptr;
    ElemList els;
    els.n = 0;
    find_elements(uia, root, UIA_AutomationIdPropertyId, L"NotifyItemIcon", els);
    if (els.n == 0) find_elements(uia, root, UIA_ClassNamePropertyId, L"SystemTray.NormalButton", els);
    root->Release();
    IUIAutomationElement* pick = nullptr;
    if (pos >= 0 && pos < els.n) {
        wchar_t nm[kNameCap];
        get_str_prop(els.items[pos], UIA_NamePropertyId, nm, kNameCap);
        if (!name || name[0] == 0 || wcscmp(nm, name) == 0) {
            pick = els.items[pos];
            els.items[pos] = nullptr;
        }
    }
    if (!pick && name && name[0] != 0) {
        for (int32_t i = 0; i < els.n; ++i) {
            wchar_t nm[kNameCap];
            get_str_prop(els.items[i], UIA_NamePropertyId, nm, kNameCap);
            if (wcscmp(nm, name) == 0) {
                pick = els.items[i];
                els.items[i] = nullptr;
                break;
            }
        }
    }
    if (!pick && pos >= 0 && pos < els.n) {
        pick = els.items[pos];
        els.items[pos] = nullptr;
    }
    release_list(els);
    return pick;
}

int32_t visible_count() {
    int32_t n = 0;
    while (n < g_count && g_entries[n].kind != KIND_OVERFLOW) ++n;
    return n;
}

} // namespace

extern "C" {

// 1 when Shell_TrayWnd exists and UI Automation can read it; 0 when Explorer/taskbar/UIA
// is unavailable. Cheap enough to poll (one FindWindow + one ElementFromHandle).
__declspec(dllexport) int32_t tb_tray_avail(void) {
    HWND tray = FindWindowW(L"Shell_TrayWnd", nullptr);
    if (!tray) return 0;
    IUIAutomation* uia = uia_instance();
    if (!uia) return 0;
    IUIAutomationElement* root = nullptr;
    HRESULT hr = uia->ElementFromHandle(tray, &root);
    if (FAILED(hr) || !root) return 0;
    root->Release();
    return 1;
}

// Re-enumerate the tray mirror. Cache order: visible tray buttons (left->right, overflow
// chevron excluded) then overflow flyout icons (flyout order), capped at 64.
// When the overflow flyout exists and is closed it is opened via UIA, read after its open
// animation settles, and closed again; if it was already open it is left open.
// Returns the cached icon count (0..=64); 0 when UIA/Explorer is unavailable.
__declspec(dllexport) int32_t tb_tray_refresh(void) {
    g_count = 0;
    IUIAutomation* uia = uia_instance();
    if (!uia) return 0;

    TrayNode nodes[kMaxNodes];
    int32_t nn = 0;
    if (!tray_elements(uia, nodes, nn, kMaxNodes)) return 0;
    for (int32_t i = 0; i < nn && g_count < kMaxIcons; ++i) {
        Entry& e = g_entries[g_count++];
        e.kind = nodes[i].kind;
        e.rc = nodes[i].rc;
        get_str_prop(nodes[i].el, UIA_NamePropertyId, e.name, kNameCap);
    }
    for (int32_t i = 0; i < nn; ++i) {
        if (nodes[i].el) nodes[i].el->Release();
    }

    HWND ov = find_overflow_window();
    if (ov) {
        const bool was_open = IsWindowVisible(ov) != 0;
        const bool is_open = was_open || overflow_open_impl(uia) != 0;
        if (is_open) {
            wait_overflow_settled(uia, kSettleWaitMs);
            FoundList items;
            items.n = 0;
            HWND cur = find_overflow_window();
            if (cur) scan_overflow(uia, cur, items);
            for (int32_t i = 0; i < items.n && g_count < kMaxIcons; ++i) {
                Entry& e = g_entries[g_count++];
                e.kind = KIND_OVERFLOW;
                e.rc = items.items[i].rc;
                copy_wide(e.name, kNameCap, items.items[i].name);
            }
        }
        // Close when WE opened it (or when the open landed just after our visibility wait
        // timed out: !was_open but visible now). An already-open flyout is left untouched.
        if (!was_open) {
            if (!overflow_close_impl(uia)) {
                Sleep(30);
                overflow_close_impl(uia);
            }
        }
    }
    return g_count;
}

// Count from the last tb_tray_refresh().
__declspec(dllexport) int32_t tb_tray_count(void) { return g_count; }

// 0 = overflow third-party, 1 = visible system button, 2 = visible pinned third-party;
// -1 for an out-of-range index.
__declspec(dllexport) int32_t tb_tray_kind(int32_t i) {
    if (i < 0 || i >= g_count) return -1;
    return g_entries[i].kind;
}

// Full UTF-8 byte length of icon i's tooltip/Name (>= 0), or -1 for an invalid index.
// When out != nullptr and cap > 0: writes min(len, cap - 1) bytes plus a NUL terminator,
// so the returned length may exceed the bytes actually stored.
__declspec(dllexport) int32_t tb_tray_name(int32_t i, uint8_t* out, size_t cap) {
    if (i < 0 || i >= g_count) return -1;
    const wchar_t* src = g_entries[i].name;
    int wlen = (int)wcslen(src);
    int need = 0;
    if (wlen > 0) {
        need = WideCharToMultiByte(CP_UTF8, 0, src, wlen, nullptr, 0, nullptr, nullptr);
        if (need < 0) need = 0;
    }
    if (out && cap > 0) {
        char tmp[kNameCap * 3 + 4];
        int conv = 0;
        if (wlen > 0) {
            conv = WideCharToMultiByte(CP_UTF8, 0, src, wlen, tmp, (int)sizeof(tmp), nullptr, nullptr);
            if (conv < 0) conv = 0;
        }
        size_t copy = (size_t)conv < cap - 1 ? (size_t)conv : cap - 1;
        if (copy > 0) memcpy(out, tmp, copy);
        out[copy] = 0;
    }
    return need;
}

// Physical-pixel screen rect of icon i; 1 when written, 0 for an invalid index or when all
// four pointers are null. Individual null pointers are skipped.
__declspec(dllexport) int32_t tb_tray_rect(int32_t i, float* x, float* y, float* w, float* h) {
    if (i < 0 || i >= g_count) return 0;
    if (!x && !y && !w && !h) return 0;
    const RECT& r = g_entries[i].rc;
    if (x) *x = (float)r.left;
    if (y) *y = (float)r.top;
    if (w) *w = (float)(r.right - r.left);
    if (h) *h = (float)(r.bottom - r.top);
    return 1;
}

// Same rect as tb_tray_rect packed as 4 little-endian f32 (x, y, w, h) into a >= 16 byte
// buffer (`mut out: [u8]` friendly for Blood). 1 when written, 0 on invalid index or cap.
__declspec(dllexport) int32_t tb_tray_rect4(int32_t i, uint8_t* out, size_t cap) {
    if (i < 0 || i >= g_count || !out || cap < 16) return 0;
    const RECT& r = g_entries[i].rc;
    float v[4];
    v[0] = (float)r.left;
    v[1] = (float)r.top;
    v[2] = (float)(r.right - r.left);
    v[3] = (float)(r.bottom - r.top);
    memcpy(out, v, 16);
    return 1;
}

// Left-activate icon i through IUIAutomationInvokePattern (real NIN_SELECT at the owner).
// Overflow icons briefly open the flyout when it is closed, invoke, then close it again.
// Returns 1 when Invoke succeeded, 0 for an invalid index / missing element / UIA failure.
__declspec(dllexport) int32_t tb_tray_invoke(int32_t i) {
    if (i < 0 || i >= g_count) return 0;
    IUIAutomation* uia = uia_instance();
    if (!uia) return 0;
    const Entry& e = g_entries[i];

    if (e.kind == KIND_OVERFLOW) {
        const int32_t pos = i - visible_count();
        HWND ov = find_overflow_window();
        if (!ov) return 0;
        const bool was_open = IsWindowVisible(ov) != 0;
        if (!was_open) {
            if (!overflow_open_impl(uia)) return 0;
            // Let the open animation finish so the click carries the icon's real center
            // coordinates and lands on the settled button.
            wait_overflow_settled(uia, kSettleWaitMs);
        }
        IUIAutomationElement* target = nullptr;
        ULONGLONG start = GetTickCount64();
        for (;;) {
            ov = find_overflow_window();
            if (!ov) break;
            target = find_overflow_target(uia, ov, pos, e.name);
            if (target) break;
            if (GetTickCount64() - start >= (ULONGLONG)kSettleWaitMs) break;
            Sleep(20);
        }
        int32_t ok = 0;
        if (target) {
            ok = invoke_pattern(target);
            target->Release();
            // Give Explorer a moment to dispatch the click to the icon owner before the
            // flyout we opened is toggled shut again.
            Sleep(kClickSettleMs);
        }
        if (!was_open) {
            if (!overflow_close_impl(uia)) {
                Sleep(30);
                overflow_close_impl(uia);
            }
        }
        return ok;
    }

    // Visible tray button: match the cached rect first (robust against tray layout drift),
    // then fall back to the cached left->right position.
    TrayNode nodes[kMaxNodes];
    int32_t nn = 0;
    if (!tray_elements(uia, nodes, nn, kMaxNodes)) return 0;
    IUIAutomationElement* pick = nullptr;
    for (int32_t k = 0; k < nn; ++k) {
        if (iabs32((int32_t)(nodes[k].rc.left - e.rc.left)) <= 1
            && iabs32((int32_t)(nodes[k].rc.top - e.rc.top)) <= 1
            && iabs32((int32_t)(nodes[k].rc.right - e.rc.right)) <= 1
            && iabs32((int32_t)(nodes[k].rc.bottom - e.rc.bottom)) <= 1) {
            pick = nodes[k].el;
            nodes[k].el = nullptr;
            break;
        }
    }
    if (!pick && i < nn) {
        pick = nodes[i].el;
        nodes[i].el = nullptr;
    }
    for (int32_t k = 0; k < nn; ++k) {
        if (nodes[k].el) nodes[k].el->Release();
    }
    if (!pick) return 0;
    int32_t ok = invoke_pattern(pick);
    pick->Release();
    return ok;
}

// Open the overflow flyout (no-op when already open). 1 when the flyout is visible
// afterwards, 0 when it could not be opened (Explorer/taskbar/UIA unavailable).
__declspec(dllexport) int32_t tb_tray_overflow_open(void) {
    return overflow_open_impl(uia_instance());
}

// Close the overflow flyout (no-op when already closed / no flyout window exists).
// 1 when the flyout is hidden afterwards, 0 when it could not be closed.
__declspec(dllexport) int32_t tb_tray_overflow_close(void) {
    return overflow_close_impl(uia_instance());
}

} // extern "C"
