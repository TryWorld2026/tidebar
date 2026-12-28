// PRD-ID: G-02 (UI Automation Provider)
// Self-contained C++20 TU (does not include native.h) implementing an in-process UI Automation
// provider for Tidebar's custom-drawn window:
//
//   Blood (tidebar.uia_tree) -> pack_nodes() -> tb_uia_set_nodes(UTF-8 table)
//        v
//   C++ UiaProvider tree (IRawElementProviderSimple + IRawElementProviderFragment [+Root] +
//   IInvokeProvider / IValueProvider / IToggleProvider / ISelectionItemProvider)
//        v
//   Windows UIA core (WM_GETOBJECT / UiaReturnRawElementProvider) -> Narrator, NVDA, .NET
//   System.Windows.Automation clients
//        v
//   UIA pattern calls (Invoke / SetValue / Toggle / Select) -> action queue
//        v
//   Blood polls tb_uia_take_action() (packed kind<<32 | node_id) + tb_uia_take_value()
//
// Line format pushed by Blood (one node per line, LF-terminated, tab-separated, no tabs or
// newlines inside name/value - uia_tree sanitises them):
//   node_id \t parent_id \t ctype \t name \t value \t x \t y \t w \t h \t flags \t toggle \t selected
// ctype: 1 Button, 2 ListItem, 3 MenuItem, 4 Slider, 5 Edit, 6 ToggleButton, 7 Text, 8 CheckBox
// flags: 1 focusable/enabled, 2 ValuePattern, 4 TogglePattern, 8 SelectionItemPattern, 16 InvokePattern
// x/y/w/h: window-local DIPs (the same coordinate space as Blood's draw calls; rounded to
// integers by uia_tree.pack_nodes). win/uia.cpp converts to UIA's screen space by multiplying
// with GetDpiForWindow(hwnd) / 96 (1.0 in a DPI-unaware process, the real scale in Tidebar's
// per-monitor-v2 process) and adding the window origin from GetWindowRect(attached hwnd)
// (or tb_uia_set_origin() when explicitly overridden).
//
// Action encoding (i64): (kind << 32) | (node_id & 0xFFFFFFFF); kinds match tidebar.uia_tree:
//   1 INVOKE, 2 SET_VALUE (value via tb_uia_take_value), 3 TOGGLE, 4 SELECT.
//
// Safety: every export is defensive (0/-1 on bad args, never throws across the ABI); the once
// allocated root provider is kept alive until tb_uia_shutdown(). Single-threaded use from the UI
// thread; UIA calls that arrive on another thread are serialised by a recursive critical section.

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif

#include <cstdint>
#include <cstddef>
#include <cstring>
#include <new>
#include <string>
#include <utility>
#include <vector>

#include <windows.h>
#include <objbase.h>
#include <oleauto.h>
#include <UIAutomationCore.h>
#include <UIAutomationCoreApi.h>

namespace {

// ---- logical ctype -> UIA ControlType ids (TidebarUiaWindow=50032, Button=50000, ...) ----
// ToggleButton (6) reports Button + TogglePattern (UIA has no ToggleButton control type; WinUI
// ToggleButton behaves the same way). CheckBox (8) reports 50002.
constexpr int32_t kCtButton = 1;
constexpr int32_t kCtListItem = 2;
constexpr int32_t kCtMenuItem = 3;
constexpr int32_t kCtSlider = 4;
constexpr int32_t kCtEdit = 5;
constexpr int32_t kCtToggle = 6;
constexpr int32_t kCtText = 7;
constexpr int32_t kCtCheckBox = 8;

constexpr int32_t kUiaWindow = 50032;
constexpr int32_t kUiaButton = 50000;
constexpr int32_t kUiaListItem = 50007;
constexpr int32_t kUiaMenuItem = 50011;
constexpr int32_t kUiaSlider = 50015;
constexpr int32_t kUiaEdit = 50004;
constexpr int32_t kUiaText = 50020;
constexpr int32_t kUiaCheckBox = 50002;

int32_t uia_control_type(int32_t ctype) {
    switch (ctype) {
        case kCtButton: return kUiaButton;
        case kCtListItem: return kUiaListItem;
        case kCtMenuItem: return kUiaMenuItem;
        case kCtSlider: return kUiaSlider;
        case kCtEdit: return kUiaEdit;
        case kCtToggle: return kUiaButton;
        case kCtText: return kUiaText;
        case kCtCheckBox: return kUiaCheckBox;
        default: return kUiaText;
    }
}

// ---- flags ----
constexpr int32_t kFlFocusable = 1;
constexpr int32_t kFlValue = 2;
constexpr int32_t kFlToggle = 4;
constexpr int32_t kFlSelect = 8;
constexpr int32_t kFlInvoke = 16;

// ---- action kinds shared with tidebar.uia_tree ----
constexpr int32_t kActInvoke = 1;
constexpr int32_t kActSetValue = 2;
constexpr int32_t kActToggle = 3;
constexpr int32_t kActSelect = 4;

// ---- UIA pattern / property / event ids (values from UIAutomationClient.h, kept local so the
//      TU only needs the core headers) ----
constexpr PATTERNID kPatInvoke = 10000;
constexpr PATTERNID kPatValue = 10002;
constexpr PATTERNID kPatSelectionItem = 10010;
constexpr PATTERNID kPatToggle = 10015;

constexpr PROPERTYID kPropControlType = 30003;
constexpr PROPERTYID kPropName = 30005;
constexpr PROPERTYID kPropHasKeyboardFocus = 30008;
constexpr PROPERTYID kPropIsKeyboardFocusable = 30009;
constexpr PROPERTYID kPropIsEnabled = 30010;
constexpr PROPERTYID kPropAutomationId = 30011;
constexpr PROPERTYID kPropIsControlElement = 30016;
constexpr PROPERTYID kPropIsContentElement = 30017;
constexpr PROPERTYID kPropIsOffscreen = 30022;
constexpr PROPERTYID kPropValueValue = 30045;
constexpr PROPERTYID kPropSelectionItemIsSelected = 30079;
constexpr PROPERTYID kPropToggleState = 30086;

constexpr EVENTID kEventAutomationFocusChanged = 20005;
constexpr EVENTID kEventInvokeInvoked = 20009;
constexpr EVENTID kEventSelectionItemSelected = 20012;

// ---------------------------------------------------------------------------
// UTF helpers
// ---------------------------------------------------------------------------

std::wstring utf8_to_wide(const char* p, size_t n) {
    if (!p || n == 0) return std::wstring();
    const int need = MultiByteToWideChar(CP_UTF8, 0, p, static_cast<int>(n), nullptr, 0);
    if (need <= 0) return std::wstring();
    std::wstring out(static_cast<size_t>(need), L'\0');
    MultiByteToWideChar(CP_UTF8, 0, p, static_cast<int>(n), out.data(), need);
    return out;
}

std::string wide_to_utf8(const wchar_t* p, size_t n) {
    if (!p || n == 0) return std::string();
    const int need = WideCharToMultiByte(CP_UTF8, 0, p, static_cast<int>(n), nullptr, 0, nullptr, nullptr);
    if (need <= 0) return std::string();
    std::string out(static_cast<size_t>(need), '\0');
    WideCharToMultiByte(CP_UTF8, 0, p, static_cast<int>(n), out.data(), need, nullptr, nullptr);
    return out;
}

// ---------------------------------------------------------------------------
// State (recursive critical section: UIA callbacks may re-enter on the same thread)
// ---------------------------------------------------------------------------

INIT_ONCE g_init_once = INIT_ONCE_STATIC_INIT;
CRITICAL_SECTION g_cs;

BOOL CALLBACK init_cs_once(PINIT_ONCE, PVOID, PVOID*) {
    InitializeCriticalSection(&g_cs);
    return TRUE;
}

void lock_state() {
    InitOnceExecuteOnce(&g_init_once, init_cs_once, nullptr, nullptr);
    EnterCriticalSection(&g_cs);
}
void unlock_state() { LeaveCriticalSection(&g_cs); }

struct StateGuard {
    StateGuard() { lock_state(); }
    ~StateGuard() { unlock_state(); }
    StateGuard(const StateGuard&) = delete;
    StateGuard& operator=(const StateGuard&) = delete;
};

struct NodeData {
    int32_t id = 0;
    int32_t parent = 0;
    int32_t ctype = 0;
    int32_t control_type = kUiaText;
    std::wstring name;
    std::wstring value;
    int32_t x = 0;
    int32_t y = 0;
    int32_t w = 0;
    int32_t h = 0;
    int32_t flags = 0;
    int32_t toggle = 0;
    int32_t selected = 0;
};

struct Action {
    int32_t kind = 0;
    int32_t node_id = 0;
    std::string value; // UTF-8 (SET_VALUE only)
};

class UiaProvider;

void raise_event_safe(UiaProvider* prov, EVENTID id);
void set_focus_and_raise(UiaProvider* prov);

HWND g_hwnd = nullptr;
bool g_origin_explicit = false;
int32_t g_origin_x = 0;
int32_t g_origin_y = 0;
int32_t g_focus_id = 0;
std::wstring automation_id_of(int32_t id) {
    std::wstring s = L"tb-";
    wchar_t tmp[16];
    int n = 0;
    uint32_t v = 0;
    if (id < 0) {
        s.push_back(L'-');
        v = static_cast<uint32_t>(-(id + 1)) + 1u;
    } else {
        v = static_cast<uint32_t>(id);
    }
    do {
        tmp[n++] = static_cast<wchar_t>(L'0' + (v % 10u));
        v /= 10u;
    } while (v > 0 && n < 15);
    while (n > 0) s.push_back(tmp[--n]);
    return s;
}

// Fixed ring buffer (no <deque>): the action queue holds at most 256 pending UIA calls.
constexpr size_t kMaxActions = 256;
Action g_actions[kMaxActions];
size_t g_action_head = 0;
size_t g_action_count = 0;
std::string g_last_value;
UiaProvider* g_root = nullptr; // owned baseline reference; see ensure_root()

// ---------------------------------------------------------------------------
// UiaProvider: root + every node share one class; QueryInterface exposes the pattern
// interfaces per node flags, and the fragment-root interface on the root only.
// ---------------------------------------------------------------------------

class UiaProvider final : public IRawElementProviderSimple,
                          public IRawElementProviderFragment,
                          public IRawElementProviderFragmentRoot,
                          public IInvokeProvider,
                          public IValueProvider,
                          public IToggleProvider,
                          public ISelectionItemProvider {
public:
    UiaProvider() : m_ref(1) {}
    ~UiaProvider() {
        StateGuard g;
        detach_children_locked();
    }

    UiaProvider(const UiaProvider&) = delete;
    UiaProvider& operator=(const UiaProvider&) = delete;

    // ---- data (accessed under the state lock) ----
    LONG m_ref;
    bool m_is_root = false;
    NodeData m_data;
    UiaProvider* m_parent = nullptr;        // raw: cleared on detach before the parent releases us
    std::vector<UiaProvider*> m_children;   // owning references

    void detach_children_locked() {
        for (UiaProvider* c : m_children) {
            if (!c) continue;
            c->m_parent = nullptr;
            c->detach_children_locked();
            c->Release();
        }
        m_children.clear();
    }

    void set_data(const NodeData& d) {
        m_data = d;
        m_data.control_type = m_is_root ? kUiaWindow : uia_control_type(d.ctype);
    }

    // ---- IUnknown ----
    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID riid, void** ppv) override {
        if (!ppv) return E_POINTER;
        *ppv = nullptr;
        if (riid == __uuidof(IUnknown) || riid == __uuidof(IRawElementProviderSimple)) {
            *ppv = static_cast<IRawElementProviderSimple*>(this);
        } else if (riid == __uuidof(IRawElementProviderFragment)) {
            *ppv = static_cast<IRawElementProviderFragment*>(this);
        } else if (riid == __uuidof(IRawElementProviderFragmentRoot)) {
            if (!m_is_root) return E_NOINTERFACE;
            *ppv = static_cast<IRawElementProviderFragmentRoot*>(this);
        } else if (riid == __uuidof(IInvokeProvider)) {
            if (m_is_root || (m_data.flags & kFlInvoke) == 0) return E_NOINTERFACE;
            *ppv = static_cast<IInvokeProvider*>(this);
        } else if (riid == __uuidof(IValueProvider)) {
            if (m_is_root || (m_data.flags & kFlValue) == 0) return E_NOINTERFACE;
            *ppv = static_cast<IValueProvider*>(this);
        } else if (riid == __uuidof(IToggleProvider)) {
            if (m_is_root || (m_data.flags & kFlToggle) == 0) return E_NOINTERFACE;
            *ppv = static_cast<IToggleProvider*>(this);
        } else if (riid == __uuidof(ISelectionItemProvider)) {
            if (m_is_root || (m_data.flags & kFlSelect) == 0) return E_NOINTERFACE;
            *ppv = static_cast<ISelectionItemProvider*>(this);
        } else {
            return E_NOINTERFACE;
        }
        AddRef();
        return S_OK;
    }

    ULONG STDMETHODCALLTYPE AddRef() override {
        return static_cast<ULONG>(InterlockedIncrement(&m_ref));
    }

    ULONG STDMETHODCALLTYPE Release() override {
        const LONG v = InterlockedDecrement(&m_ref);
        if (v == 0) delete this;
        return static_cast<ULONG>(v);
    }

    // ---- IRawElementProviderSimple ----
    HRESULT STDMETHODCALLTYPE get_ProviderOptions(ProviderOptions* pRetVal) override {
        if (!pRetVal) return E_POINTER;
        *pRetVal = ProviderOptions_ServerSideProvider;
        return S_OK;
    }

    HRESULT STDMETHODCALLTYPE GetPatternProvider(PATTERNID patternId, IUnknown** pRetVal) override {
        if (!pRetVal) return E_POINTER;
        *pRetVal = nullptr;
        if (m_is_root) return S_OK;
        const int32_t f = m_data.flags;
        if (patternId == kPatInvoke && (f & kFlInvoke)) *pRetVal = static_cast<IInvokeProvider*>(this);
        else if (patternId == kPatValue && (f & kFlValue)) *pRetVal = static_cast<IValueProvider*>(this);
        else if (patternId == kPatToggle && (f & kFlToggle)) *pRetVal = static_cast<IToggleProvider*>(this);
        else if (patternId == kPatSelectionItem && (f & kFlSelect)) *pRetVal = static_cast<ISelectionItemProvider*>(this);
        if (*pRetVal) AddRef();
        return S_OK;
    }

    HRESULT STDMETHODCALLTYPE GetPropertyValue(PROPERTYID propertyId, VARIANT* pRetVal) override {
        if (!pRetVal) return E_POINTER;
        VariantInit(pRetVal);
        StateGuard g;
        switch (propertyId) {
            case kPropName: {
                std::wstring nm;
                if (m_is_root) {
                    if (g_hwnd) {
                        wchar_t buf[256]{};
                        const int n = GetWindowTextW(g_hwnd, buf, 256);
                        if (n > 0) nm.assign(buf, static_cast<size_t>(n));
                    }
                    if (nm.empty()) nm = L"Tidebar";
                } else {
                    nm = m_data.name;
                }
                pRetVal->vt = VT_BSTR;
                pRetVal->bstrVal = SysAllocString(nm.c_str());
                return S_OK;
            }
            case kPropControlType:
                pRetVal->vt = VT_I4;
                pRetVal->lVal = m_is_root ? kUiaWindow : m_data.control_type;
                return S_OK;
            case kPropIsEnabled:
                pRetVal->vt = VT_BOOL;
                pRetVal->boolVal = m_is_root ? VARIANT_TRUE : ((m_data.flags & kFlFocusable) ? VARIANT_TRUE : VARIANT_FALSE);
                return S_OK;
            case kPropIsKeyboardFocusable:
                pRetVal->vt = VT_BOOL;
                pRetVal->boolVal = (!m_is_root && (m_data.flags & kFlFocusable)) ? VARIANT_TRUE : VARIANT_FALSE;
                return S_OK;
            case kPropHasKeyboardFocus:
                pRetVal->vt = VT_BOOL;
                pRetVal->boolVal = (!m_is_root && g_focus_id != 0 && m_data.id == g_focus_id) ? VARIANT_TRUE : VARIANT_FALSE;
                return S_OK;
            case kPropAutomationId: {
                const std::wstring aid = m_is_root ? std::wstring(L"tb-root") : automation_id_of(m_data.id);
                pRetVal->vt = VT_BSTR;
                pRetVal->bstrVal = SysAllocString(aid.c_str());
                return S_OK;
            }
            case kPropIsControlElement:
            case kPropIsContentElement:
                pRetVal->vt = VT_BOOL;
                pRetVal->boolVal = VARIANT_TRUE;
                return S_OK;
            case kPropIsOffscreen:
                pRetVal->vt = VT_BOOL;
                pRetVal->boolVal = (!m_is_root && (m_data.w <= 0 || m_data.h <= 0)) ? VARIANT_TRUE : VARIANT_FALSE;
                return S_OK;
            case kPropValueValue:
                if (!m_is_root && (m_data.flags & kFlValue)) {
                    pRetVal->vt = VT_BSTR;
                    pRetVal->bstrVal = SysAllocString(m_data.value.c_str());
                    return S_OK;
                }
                return S_OK;
            case kPropToggleState:
                if (!m_is_root && (m_data.flags & kFlToggle)) {
                    pRetVal->vt = VT_I4;
                    pRetVal->lVal = toggle_state_of(m_data.toggle);
                    return S_OK;
                }
                return S_OK;
            case kPropSelectionItemIsSelected:
                if (!m_is_root && (m_data.flags & kFlSelect)) {
                    pRetVal->vt = VT_BOOL;
                    pRetVal->boolVal = m_data.selected ? VARIANT_TRUE : VARIANT_FALSE;
                    return S_OK;
                }
                return S_OK;
            default:
                return S_OK; // VT_EMPTY = not supported by this provider
        }
    }

    HRESULT STDMETHODCALLTYPE get_HostRawElementProvider(IRawElementProviderSimple** pRetVal) override {
        if (!pRetVal) return E_POINTER;
        *pRetVal = nullptr;
        if (m_is_root && g_hwnd) return UiaHostProviderFromHwnd(g_hwnd, pRetVal);
        return S_OK;
    }

    // ---- IRawElementProviderFragment ----
    HRESULT STDMETHODCALLTYPE Navigate(NavigateDirection direction, IRawElementProviderFragment** pRetVal) override {
        if (!pRetVal) return E_POINTER;
        *pRetVal = nullptr;
        StateGuard g;
        UiaProvider* target = nullptr;
        switch (direction) {
            case NavigateDirection_Parent:
                target = m_parent;
                break;
            case NavigateDirection_FirstChild:
                if (!m_children.empty()) target = m_children.front();
                break;
            case NavigateDirection_LastChild:
                if (!m_children.empty()) target = m_children.back();
                break;
            case NavigateDirection_NextSibling:
            case NavigateDirection_PreviousSibling: {
                if (!m_parent) break;
                const auto& sib = m_parent->m_children;
                for (size_t i = 0; i < sib.size(); ++i) {
                    if (sib[i] != this) continue;
                    if (direction == NavigateDirection_NextSibling && i + 1 < sib.size()) target = sib[i + 1];
                    if (direction == NavigateDirection_PreviousSibling && i > 0) target = sib[i - 1];
                    break;
                }
                break;
            }
            default:
                break;
        }
        if (target) {
            *pRetVal = static_cast<IRawElementProviderFragment*>(target);
            target->AddRef();
        }
        return S_OK;
    }

    HRESULT STDMETHODCALLTYPE GetRuntimeId(SAFEARRAY** pRetVal) override {
        if (!pRetVal) return E_POINTER;
        *pRetVal = nullptr;
        SAFEARRAY* psa = SafeArrayCreateVector(VT_I4, 0, 2);
        if (!psa) return E_OUTOFMEMORY;
        LONG idx = 0;
        int v0 = UiaAppendRuntimeId;
        int v1 = m_is_root ? 0 : m_data.id;
        SafeArrayPutElement(psa, &idx, &v0);
        idx = 1;
        SafeArrayPutElement(psa, &idx, &v1);
        *pRetVal = psa;
        return S_OK;
    }

    HRESULT STDMETHODCALLTYPE get_BoundingRectangle(UiaRect* pRetVal) override {
        if (!pRetVal) return E_POINTER;
        pRetVal->left = 0.0;
        pRetVal->top = 0.0;
        pRetVal->width = 0.0;
        pRetVal->height = 0.0;
        StateGuard g;
        if (m_is_root) {
            if (g_hwnd) {
                RECT r{};
                if (GetWindowRect(g_hwnd, &r)) {
                    pRetVal->left = static_cast<double>(r.left);
                    pRetVal->top = static_cast<double>(r.top);
                    pRetVal->width = static_cast<double>(r.right - r.left);
                    pRetVal->height = static_cast<double>(r.bottom - r.top);
                }
            }
            return S_OK;
        }
        int32_t ox = 0;
        int32_t oy = 0;
        current_origin_locked(ox, oy);
        const float sc = current_scale_locked();
        pRetVal->left = static_cast<double>(ox) + static_cast<double>(m_data.x) * sc;
        pRetVal->top = static_cast<double>(oy) + static_cast<double>(m_data.y) * sc;
        pRetVal->width = static_cast<double>(m_data.w) * sc;
        pRetVal->height = static_cast<double>(m_data.h) * sc;
        return S_OK;
    }

    HRESULT STDMETHODCALLTYPE GetEmbeddedFragmentRoots(SAFEARRAY** pRetVal) override {
        if (!pRetVal) return E_POINTER;
        *pRetVal = nullptr;
        return S_OK;
    }

    HRESULT STDMETHODCALLTYPE SetFocus() override {
        if (m_is_root) return S_OK;
        AddRef();
        set_focus_and_raise(this);
        Release();
        return S_OK;
    }

    HRESULT STDMETHODCALLTYPE get_FragmentRoot(IRawElementProviderFragmentRoot** pRetVal) override {
        if (!pRetVal) return E_POINTER;
        *pRetVal = nullptr;
        StateGuard g;
        if (!g_root) return S_OK;
        *pRetVal = static_cast<IRawElementProviderFragmentRoot*>(g_root);
        g_root->AddRef();
        return S_OK;
    }

    // ---- IRawElementProviderFragmentRoot ----
    HRESULT STDMETHODCALLTYPE ElementProviderFromPoint(double x, double y, IRawElementProviderFragment** pRetVal) override {
        if (!pRetVal) return E_POINTER;
        *pRetVal = nullptr;
        StateGuard g;
        if (!m_is_root) return S_OK;
        int32_t ox = 0;
        int32_t oy = 0;
        current_origin_locked(ox, oy);
        const float sc = current_scale_locked();
        const double lx = (x - static_cast<double>(ox)) / static_cast<double>(sc);
        const double ly = (y - static_cast<double>(oy)) / static_cast<double>(sc);
        UiaProvider* hit = find_at_locked(static_cast<int32_t>(lx), static_cast<int32_t>(ly));
        if (hit) {
            *pRetVal = static_cast<IRawElementProviderFragment*>(hit);
            hit->AddRef();
        }
        return S_OK;
    }

    HRESULT STDMETHODCALLTYPE GetFocus(IRawElementProviderFragment** pRetVal) override {
        if (!pRetVal) return E_POINTER;
        *pRetVal = nullptr;
        StateGuard g;
        if (!m_is_root || g_focus_id == 0) return S_OK;
        UiaProvider* f = find_by_id_locked(g_focus_id);
        if (f) {
            *pRetVal = static_cast<IRawElementProviderFragment*>(f);
            f->AddRef();
        }
        return S_OK;
    }

    // ---- IInvokeProvider ----
    HRESULT STDMETHODCALLTYPE Invoke() override {
        if (m_is_root || (m_data.flags & kFlInvoke) == 0) return E_FAIL;
        AddRef();
        {
            StateGuard g;
            enqueue_locked(kActInvoke, m_data.id, std::string());
        }
        raise_event_safe(this, kEventInvokeInvoked);
        Release();
        return S_OK;
    }

    // ---- IValueProvider ----
    HRESULT STDMETHODCALLTYPE SetValue(LPCWSTR val) override {
        if (m_is_root || (m_data.flags & kFlValue) == 0) return E_FAIL;
        if (!val) return E_INVALIDARG;
        AddRef();
        std::wstring oldv;
        std::string utf8;
        bool changed = false;
        {
            StateGuard g;
            oldv = m_data.value;
            const std::wstring nv(val);
            changed = (nv != oldv);
            m_data.value = nv;
            utf8 = wide_to_utf8(nv.c_str(), nv.size());
            enqueue_locked(kActSetValue, m_data.id, utf8);
        }
        if (changed) {
            VARIANT vo;
            VARIANT vn;
            VariantInit(&vo);
            VariantInit(&vn);
            vo.vt = VT_BSTR;
            vo.bstrVal = SysAllocString(oldv.c_str());
            vn.vt = VT_BSTR;
            vn.bstrVal = SysAllocString(val);
            UiaRaiseAutomationPropertyChangedEvent(static_cast<IRawElementProviderSimple*>(this), kPropValueValue, vo, vn);
            VariantClear(&vo);
            VariantClear(&vn);
        }
        Release();
        return S_OK;
    }

    HRESULT STDMETHODCALLTYPE get_Value(BSTR* pRetVal) override {
        if (!pRetVal) return E_POINTER;
        StateGuard g;
        *pRetVal = SysAllocString(m_data.value.c_str());
        return S_OK;
    }

    HRESULT STDMETHODCALLTYPE get_IsReadOnly(BOOL* pRetVal) override {
        if (!pRetVal) return E_POINTER;
        *pRetVal = FALSE;
        return S_OK;
    }

    // ---- IToggleProvider ----
    HRESULT STDMETHODCALLTYPE Toggle() override {
        if (m_is_root || (m_data.flags & kFlToggle) == 0) return E_FAIL;
        AddRef();
        int32_t old_t = 0;
        int32_t new_t = 0;
        {
            StateGuard g;
            old_t = toggle_state_of(m_data.toggle);
            m_data.toggle = (m_data.toggle == 1) ? 0 : 1;
            new_t = toggle_state_of(m_data.toggle);
            enqueue_locked(kActToggle, m_data.id, std::string());
        }
        VARIANT vo;
        VARIANT vn;
        VariantInit(&vo);
        VariantInit(&vn);
        vo.vt = VT_I4;
        vo.lVal = old_t;
        vn.vt = VT_I4;
        vn.lVal = new_t;
        UiaRaiseAutomationPropertyChangedEvent(static_cast<IRawElementProviderSimple*>(this), kPropToggleState, vo, vn);
        Release();
        return S_OK;
    }

    HRESULT STDMETHODCALLTYPE get_ToggleState(ToggleState* pRetVal) override {
        if (!pRetVal) return E_POINTER;
        StateGuard g;
        *pRetVal = static_cast<ToggleState>(toggle_state_of(m_data.toggle));
        return S_OK;
    }

    // ---- ISelectionItemProvider ----
    HRESULT STDMETHODCALLTYPE Select() override {
        if (m_is_root || (m_data.flags & kFlSelect) == 0) return E_FAIL;
        AddRef();
        {
            StateGuard g;
            m_data.selected = 1;
            enqueue_locked(kActSelect, m_data.id, std::string());
        }
        raise_event_safe(this, kEventSelectionItemSelected);
        Release();
        return S_OK;
    }

    HRESULT STDMETHODCALLTYPE AddToSelection() override { return Select(); }

    HRESULT STDMETHODCALLTYPE RemoveFromSelection() override {
        if (m_is_root || (m_data.flags & kFlSelect) == 0) return E_FAIL;
        StateGuard g;
        m_data.selected = 0;
        return S_OK;
    }

    HRESULT STDMETHODCALLTYPE get_IsSelected(BOOL* pRetVal) override {
        if (!pRetVal) return E_POINTER;
        StateGuard g;
        *pRetVal = m_data.selected ? TRUE : FALSE;
        return S_OK;
    }

    HRESULT STDMETHODCALLTYPE get_SelectionContainer(IRawElementProviderSimple** pRetVal) override {
        if (!pRetVal) return E_POINTER;
        *pRetVal = nullptr;
        return S_OK;
    }

    // ---- helpers ----
    static int32_t toggle_state_of(int32_t t) {
        return t == 1 ? 1 : (t == 0 ? 0 : 2); // ToggleState_Off/On/Indeterminate
    }

    static void current_origin_locked(int32_t& ox, int32_t& oy) {
        if (g_origin_explicit) {
            ox = g_origin_x;
            oy = g_origin_y;
            return;
        }
        if (g_hwnd) {
            RECT r{};
            if (GetWindowRect(g_hwnd, &r)) {
                ox = r.left;
                oy = r.top;
                return;
            }
        }
        ox = 0;
        oy = 0;
    }

    static float current_scale_locked() {
        if (g_hwnd) {
            const UINT dpi = GetDpiForWindow(g_hwnd);
            if (dpi > 0) return static_cast<float>(dpi) / 96.0f;
        }
        return 1.0f;
    }

    static void enqueue_locked(int32_t kind, int32_t node_id, const std::string& value) {
        if (g_action_count >= kMaxActions) {
            g_actions[g_action_head].value.clear();
            g_action_head = (g_action_head + 1) % kMaxActions;
            --g_action_count;
        }
        const size_t tail = (g_action_head + g_action_count) % kMaxActions;
        Action& a = g_actions[tail];
        a.kind = kind;
        a.node_id = node_id;
        a.value = value;
        ++g_action_count;
    }

    UiaProvider* find_by_id_locked(int32_t id) {
        if (!m_is_root && m_data.id == id) return this;
        for (UiaProvider* c : m_children) {
            if (!c) continue;
            UiaProvider* r = c->find_by_id_locked(id);
            if (r) return r;
        }
        return nullptr;
    }

    UiaProvider* find_at_locked(int32_t px, int32_t py) {
        if (!m_is_root) {
            if (px >= m_data.x && px < m_data.x + m_data.w && py >= m_data.y && py < m_data.y + m_data.h) return this;
        }
        for (UiaProvider* c : m_children) {
            if (!c) continue;
            UiaProvider* r = c->find_at_locked(px, py);
            if (r) return r;
        }
        return nullptr;
    }
};

void raise_event_safe(UiaProvider* prov, EVENTID id) {
    if (!prov) return;
    try {
        UiaRaiseAutomationEvent(static_cast<IRawElementProviderSimple*>(prov), id);
    } catch (...) {
    }
}

void set_focus_and_raise(UiaProvider* prov) {
    {
        StateGuard g;
        g_focus_id = (prov && !prov->m_is_root) ? prov->m_data.id : 0;
    }
    raise_event_safe(prov, kEventAutomationFocusChanged);
}

UiaProvider* ensure_root_locked() {
    if (!g_root) {
        g_root = new (std::nothrow) UiaProvider();
        if (g_root) g_root->m_is_root = true;
    }
    return g_root;
}

// ---------------------------------------------------------------------------
// Node table parsing + tree rebuild
// ---------------------------------------------------------------------------

int32_t parse_i32(const std::wstring& s) {
    if (s.empty()) return 0;
    wchar_t* end = nullptr;
    const long v = wcstol(s.c_str(), &end, 10);
    return static_cast<int32_t>(v);
}

void rebuild_tree_locked(const std::vector<NodeData>& nodes) {
    UiaProvider* root = ensure_root_locked();
    if (!root) return;
    root->detach_children_locked();

    struct Pending {
        UiaProvider* prov;
        int32_t parent;
    };
    std::vector<Pending> pending;
    pending.reserve(nodes.size());
    for (const NodeData& nd : nodes) {
        if (nd.id <= 0) continue;
        UiaProvider* p = new (std::nothrow) UiaProvider();
        if (!p) continue;
        p->m_is_root = false;
        p->set_data(nd);
        pending.push_back(Pending{p, nd.parent});
    }
    // Attach in input order; parents may appear after their children, so resolve via a lookup.
    auto find_prov = [&pending](int32_t id) -> UiaProvider* {
        for (const Pending& e : pending) {
            if (e.prov->m_data.id == id) return e.prov;
        }
        return nullptr;
    };
    for (const Pending& e : pending) {
        UiaProvider* parent = nullptr;
        if (e.parent > 0) parent = find_prov(e.parent);
        if (!parent || parent == e.prov) parent = root;
        e.prov->m_parent = parent;
        parent->m_children.push_back(e.prov);
    }
}

std::vector<NodeData> parse_nodes(const uint8_t* data, size_t len) {
    std::vector<NodeData> out;
    std::string text;
    if (data && len > 0) {
        if (len > (4u << 20)) len = (4u << 20);
        text.assign(reinterpret_cast<const char*>(data), len);
    }
    size_t pos = 0;
    while (pos < text.size()) {
        size_t end = text.find('\n', pos);
        if (end == std::string::npos) end = text.size();
        std::string line = text.substr(pos, end - pos);
        pos = end + 1;
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (line.empty()) continue;
        // Split into fields on '\t' (need 12).
        std::vector<std::string> f;
        size_t s = 0;
        while (s <= line.size()) {
            size_t t = line.find('\t', s);
            if (t == std::string::npos) {
                f.push_back(line.substr(s));
                break;
            }
            f.push_back(line.substr(s, t - s));
            s = t + 1;
        }
        if (f.size() < 12) continue;
        NodeData nd;
        nd.id = parse_i32(utf8_to_wide(f[0].c_str(), f[0].size()));
        nd.parent = parse_i32(utf8_to_wide(f[1].c_str(), f[1].size()));
        nd.ctype = parse_i32(utf8_to_wide(f[2].c_str(), f[2].size()));
        nd.name = utf8_to_wide(f[3].c_str(), f[3].size());
        nd.value = utf8_to_wide(f[4].c_str(), f[4].size());
        nd.x = parse_i32(utf8_to_wide(f[5].c_str(), f[5].size()));
        nd.y = parse_i32(utf8_to_wide(f[6].c_str(), f[6].size()));
        nd.w = parse_i32(utf8_to_wide(f[7].c_str(), f[7].size()));
        nd.h = parse_i32(utf8_to_wide(f[8].c_str(), f[8].size()));
        nd.flags = parse_i32(utf8_to_wide(f[9].c_str(), f[9].size()));
        nd.toggle = parse_i32(utf8_to_wide(f[10].c_str(), f[10].size()));
        nd.selected = parse_i32(utf8_to_wide(f[11].c_str(), f[11].size()));
        nd.control_type = uia_control_type(nd.ctype);
        if (nd.id > 0) out.push_back(std::move(nd));
    }
    return out;
}

} // namespace

// ---------------------------------------------------------------------------
// C ABI exports (plain C, no exceptions across the boundary)
// ---------------------------------------------------------------------------

extern "C" {

__declspec(dllexport) void tb_uia_attach_hwnd(uint64_t hwnd_addr) {
    try {
        StateGuard g;
        g_hwnd = reinterpret_cast<HWND>(static_cast<uintptr_t>(hwnd_addr));
        g_origin_explicit = false;
    } catch (...) {
    }
}

__declspec(dllexport) void tb_uia_set_origin(int32_t left_px, int32_t top_px) {
    try {
        StateGuard g;
        g_origin_x = left_px;
        g_origin_y = top_px;
        g_origin_explicit = true;
    } catch (...) {
    }
}

__declspec(dllexport) int32_t tb_uia_set_nodes(const uint8_t* data, size_t len) {
    try {
        std::vector<NodeData> nodes = parse_nodes(data, len);
        UiaProvider* root = nullptr;
        {
            StateGuard g;
            rebuild_tree_locked(nodes);
            root = g_root;
            if (root) root->AddRef();
        }
        if (root) {
            try {
                UiaRaiseStructureChangedEvent(static_cast<IRawElementProviderSimple*>(root),
                                              StructureChangeType_ChildrenInvalidated, nullptr, 0);
            } catch (...) {
            }
            root->Release();
        }
        return static_cast<int32_t>(nodes.size());
    } catch (...) {
        return -1;
    }
}

__declspec(dllexport) int32_t tb_uia_node_count(void) {
    try {
        StateGuard g;
        if (!g_root) return 0;
        int32_t n = 0;
        std::vector<UiaProvider*> stack;
        for (UiaProvider* c : g_root->m_children) {
            if (c) stack.push_back(c);
        }
        while (!stack.empty()) {
            UiaProvider* c = stack.back();
            stack.pop_back();
            ++n;
            for (UiaProvider* k : c->m_children) {
                if (k) stack.push_back(k);
            }
        }
        return n;
    } catch (...) {
        return -1;
    }
}

__declspec(dllexport) int64_t tb_uia_take_action(void) {
    try {
        StateGuard g;
        if (g_action_count == 0) return 0;
        Action& front = g_actions[g_action_head];
        const int32_t kind = front.kind;
        const int32_t node_id = front.node_id;
        g_last_value = front.value;
        front.value.clear();
        g_action_head = (g_action_head + 1) % kMaxActions;
        --g_action_count;
        const uint64_t hi = static_cast<uint64_t>(static_cast<uint32_t>(kind)) << 32;
        const uint64_t lo = static_cast<uint32_t>(node_id);
        const int64_t ev = static_cast<int64_t>(hi | lo);
        return ev == 0 ? 1 : ev; // never return 0 for a real action
    } catch (...) {
        return 0;
    }
}

__declspec(dllexport) int32_t tb_uia_take_value(uint8_t* out, size_t cap) {
    try {
        if (!out || cap == 0) return -1;
        StateGuard g;
        const size_t n = g_last_value.size();
        const size_t copy = n < cap - 1 ? n : cap - 1;
        if (copy > 0) memcpy(out, g_last_value.data(), copy);
        out[copy] = 0;
        return static_cast<int32_t>(n);
    } catch (...) {
        return -1;
    }
}

__declspec(dllexport) int32_t tb_uia_set_focus(int32_t node_id) {
    try {
        UiaProvider* prov = nullptr;
        {
            StateGuard g;
            if (g_root) {
                if (node_id == 0) {
                    g_focus_id = 0;
                } else {
                    prov = g_root->find_by_id_locked(node_id);
                    if (prov) {
                        g_focus_id = node_id;
                        prov->AddRef();
                    }
                }
            }
        }
        if (prov) {
            raise_event_safe(prov, kEventAutomationFocusChanged);
            prov->Release();
            return 1;
        }
        return node_id == 0 ? 1 : 0;
    } catch (...) {
        return 0;
    }
}

__declspec(dllexport) void tb_uia_shutdown(void) {
    try {
        StateGuard g;
        if (g_root) {
            g_root->detach_children_locked();
            UiaProvider* r = g_root;
            g_root = nullptr;
            r->Release();
        }
        for (size_t i = 0; i < kMaxActions; ++i) g_actions[i].value.clear();
        g_action_head = 0;
        g_action_count = 0;
        g_last_value.clear();
        g_hwnd = nullptr;
        g_focus_id = 0;
    } catch (...) {
    }
}

// Returns the root provider with an added reference (Release() it after handing it to
// UiaReturnRawElementProvider). nullptr when allocation failed.
__declspec(dllexport) void* tb_uia_provider(void) {
    try {
        StateGuard g;
        UiaProvider* root = ensure_root_locked();
        if (!root) return nullptr;
        root->AddRef();
        return static_cast<IRawElementProviderSimple*>(root);
    } catch (...) {
        return nullptr;
    }
}

} // extern "C"
