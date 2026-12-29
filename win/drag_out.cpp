// PRD-ID: X-05, C-09
// OLE file drag source for Tidebar's dragged-out rows (clipboard KIND_FILES, Stash files,
// screenshot files). Plain C ABI (src/drag_out_bridge.blood, service tidebar.bridge_drag.Native).
//
// Design notes:
//   * Self-contained TU: only Win32/OLE/shell headers, no native.h, no UI, no global window.
//   * COPY ONLY. dwEffect passed to SHDoDragDrop is DROPEFFECT_COPY and the drop source
//     never removes, moves or rewrites any source file; a cancelled/unaccepted drag returns 0
//     and leaves the caller's list untouched.
//   * Data object: each path -> IShellItem (SHCreateItemFromParsingName); one item uses
//     SHCreateShellItemArrayFromShellItem, several use SHGetIDListFromObject + absolute
//     PIDLs + SHCreateShellItemArrayFromIDLists; the array's BHID_DataObject handler is the
//     IDataObject exposed to targets (verified to serve CF_HDROP with every path). This is
//     the public shell path that works for files from different folders.
//   * STA worker (M06 fix): the Tidebar host main thread is initialized as MTA by WinRT/COM, so
//     calling OleInitialize / SHDoDragDrop on the caller thread fails with RPC_E_CHANGED_MODE
//     (0x80010106) and the drag used to return -2 every time. Every real drag now runs on a
//     dedicated worker thread created with CreateThread: the worker calls OleInitialize(NULL)
//     (fresh STA), builds the shell IDataObject + IDropSource, enters SHDoDragDrop there, and
//     calls OleUninitialize on exit. The caller only waits on a done event (bounded timeout)
//     and collects the result. No old export signature changed.
//   * Returns:
//       > 0  DROPEFFECT_COPY accepted (effect bits)  -> keep the source row
//         0  cancelled or target refused the copy     -> keep the source row, fly back
//        -1  invalid arguments (null / empty / > 1 MiB)
//        -2  OLE/COM could not be initialized on the worker thread (or Thread/Event alloc)
//        -3  no existing path to drag (stale entries are skipped)
//        -4  shell item array / IDataObject construction failed
//        -5  SHDoDragDrop returned a failed HRESULT
//        -6  STA worker did not finish within the timeout (real drag fallback; worker keeps
//            running until the drag ends and releases itself)
//   * tb_drag_out_selftest(host_must_be_mta) is a pure, non-GUI, non-clipboard STA-worker
//     round-trip used by the M06 probe: it verifies that an MTA caller gets RPC_E_CHANGED_MODE
//     from OleInitialize (when host_must_be_mta != 0), then spawns the STA worker, builds an
//     in-memory CF_HDROP + minimal IDataObject, checks QueryInterface / QueryGetData /
//     EnumFormatEtc / GetData(DragQueryFileW) and IDropSource, cleans up and returns 0.
//     Selftest never calls SHDoDragDrop / DoDragDrop and never touches the clipboard.
//     Selftest error codes: -2 host was not MTA / worker OLE init failed, -3 dummy HDROP
//     allocation failed, -4 IDataObject/format/GetData check failed, -5 IDropSource check
//     failed, -6 worker timeout.
//   * No key logging, no clipboard use, no file deletion, no shell link creation.
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <objbase.h>
#include <ole2.h>
#include <shtypes.h>
#include <shellapi.h>
#include <shlobj.h>
#include <shobjidl.h>

#include <cstdint>
#include <cstring>
#include <new>
#include <string>
#include <vector>

namespace {

// Local interface/handler GUID copies keep this TU free of uuid.lib (like win/clipboard.cpp).
const GUID kIIDUnknown = {0x00000000, 0x0000, 0x0000, {0xC0, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x46}};
const GUID kIIDIDropSource = {0x00000121, 0x0000, 0x0000, {0xC0, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x46}};
const GUID kIIDIDataObject = {0x0000010E, 0x0000, 0x0000, {0xC0, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x46}};
const GUID kIIDIEnumFORMATETC = {0x00000103, 0x0000, 0x0000, {0xC0, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x46}};
const GUID kIIDIShellItem = {0x43826D1E, 0xE718, 0x42EE, {0xBC, 0x55, 0xA1, 0xE2, 0x61, 0xC3, 0x7B, 0xFE}};
const GUID kIIDIShellItemArray = {0xB63EA76D, 0x1F85, 0x456F, {0xA1, 0x9C, 0x48, 0x15, 0x9E, 0xFA, 0x85, 0x8B}};
// BHID_DataObject: the shell item array handler that returns a multi-item IDataObject.
const GUID kBHIDDataObject = {0xB8C0BD9F, 0xED24, 0x455C, {0x83, 0xE6, 0xD5, 0x39, 0x0C, 0x4F, 0xE8, 0xC4}};

constexpr uint64_t kMaxInputBytes = 1u << 20; // 1 MiB of newline-separated paths is plenty
constexpr DWORD kDragTimeoutMs = 10u * 60u * 1000u; // real drag: user holds the mouse; 10 min cap
constexpr DWORD kSelftestTimeoutMs = 30u * 1000u;   // selftest: pure object round-trip
volatile LONG g_last_effect = 0;

// Minimal IDropSource: the OS asks every drag loop tick and we answer "keep going, drop on
// left-button release, cancel on Esc", with the default system cursors (no custom picture).
class FileDropSource final : public IDropSource {
public:
    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID riid, void** ppv) override {
        if (!ppv) return E_POINTER;
        if (IsEqualGUID(riid, kIIDUnknown) || IsEqualGUID(riid, kIIDIDropSource)) {
            *ppv = static_cast<IDropSource*>(this);
            AddRef();
            return S_OK;
        }
        *ppv = nullptr;
        return E_NOINTERFACE;
    }
    ULONG STDMETHODCALLTYPE AddRef() override {
        return static_cast<ULONG>(InterlockedIncrement(&refs_));
    }
    ULONG STDMETHODCALLTYPE Release() override {
        const LONG n = InterlockedDecrement(&refs_);
        return n > 0 ? static_cast<ULONG>(n) : 0UL; // stack lifetime: never delete this
    }
    HRESULT STDMETHODCALLTYPE QueryContinueDrag(BOOL fEscapePressed, DWORD grfKeyState) override {
        if (fEscapePressed || (GetAsyncKeyState(VK_ESCAPE) & 0x8000) != 0) {
            return DRAGDROP_S_CANCEL;
        }
        if ((grfKeyState & MK_LBUTTON) == 0) {
            return DRAGDROP_S_DROP;
        }
        return S_OK;
    }
    HRESULT STDMETHODCALLTYPE GiveFeedback(DWORD dwEffect) override {
        (void)dwEffect;
        return DRAGDROP_S_USEDEFAULTCURSORS;
    }

private:
    volatile LONG refs_ = 1;
};

// OLE apartment for the worker thread: OleInitialize (S_OK -> pair OleUninitialize, S_FALSE ->
// already initialized, keep). RPC_E_CHANGED_MODE means the thread is not an STA (e.g. MTA);
// we try CoInitializeEx(STA) once and if that also fails the caller refuses with -2 instead of
// misbehaving inside another apartment. The worker thread is fresh, so OleInitialize returns
// S_OK there even when the host main thread is MTA.
struct ComApartment {
    bool ole_owned = false;
    bool com_owned = false;
    bool ok = false;
    ComApartment() {
        const HRESULT hr = OleInitialize(nullptr);
        if (hr == S_OK) {
            ole_owned = true;
            ok = true;
        } else if (hr == S_FALSE) {
            ok = true;
        } else {
            const HRESULT hr2 = CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED | COINIT_DISABLE_OLE1DDE);
            if (hr2 == S_OK) {
                com_owned = true;
                ok = true;
            } else if (hr2 == S_FALSE) {
                ok = true;
            }
        }
    }
    ~ComApartment() {
        if (ole_owned) OleUninitialize();
        else if (com_owned) CoUninitialize();
    }
    ComApartment(const ComApartment&) = delete;
    ComApartment& operator=(const ComApartment&) = delete;
};

// UTF-8 newline-separated paths -> trimmed lines (CR/tab/space at both ends dropped,
// interior spaces kept). Invalid bytes are rejected later by MultiByteToWideChar.
std::vector<std::string> split_lines(const uint8_t* data, size_t len) {
    std::vector<std::string> out;
    size_t start = 0;
    for (size_t i = 0; i <= len; ++i) {
        if (i != len && data[i] != '\n') continue;
        size_t a = start;
        size_t b = i;
        while (a < b && (data[a] == ' ' || data[a] == '\t' || data[a] == '\r')) ++a;
        while (b > a && (data[b - 1] == ' ' || data[b - 1] == '\t' || data[b - 1] == '\r')) --b;
        if (b > a) out.emplace_back(reinterpret_cast<const char*>(data + a), b - a);
        start = i + 1;
    }
    return out;
}

std::wstring to_wide(const std::string& s) {
    if (s.empty() || s.size() > 0x7FFFFFFF) return {};
    const int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), static_cast<int>(s.size()), nullptr, 0);
    if (n <= 0) return {};
    std::wstring w(static_cast<size_t>(n), L'\0');
    if (MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), static_cast<int>(s.size()), w.data(), n) != n) {
        return {};
    }
    return w;
}

// Stale entries (file moved/deleted since it was copied) are skipped; only attributes are read.
bool path_exists(const std::wstring& w) {
    if (w.empty() || w.size() >= 32768) return false;
    return GetFileAttributesW(w.c_str()) != INVALID_FILE_ATTRIBUTES;
}

// Builds the IDataObject shell offers for the given absolute paths, or nullptr on failure.
// Returns an AddRef'd object the caller releases.
IDataObject* make_data_object(const std::vector<std::wstring>& paths) {
    std::vector<IShellItem*> items;
    items.reserve(paths.size());
    for (const auto& w : paths) {
        IShellItem* si = nullptr;
        const HRESULT hr = SHCreateItemFromParsingName(w.c_str(), nullptr, kIIDIShellItem,
                                                       reinterpret_cast<void**>(&si));
        if (SUCCEEDED(hr) && si) items.push_back(si);
    }
    if (items.empty()) return nullptr;

    IShellItemArray* arr = nullptr;
    if (items.size() == 1) {
        SHCreateShellItemArrayFromShellItem(items[0], kIIDIShellItemArray, reinterpret_cast<void**>(&arr));
    } else {
        std::vector<PIDLIST_ABSOLUTE> pidls;
        pidls.reserve(items.size());
        for (IShellItem* si : items) {
            PIDLIST_ABSOLUTE pidl = nullptr;
            if (SUCCEEDED(SHGetIDListFromObject(si, &pidl)) && pidl) pidls.push_back(pidl);
        }
        if (!pidls.empty()) {
            // The shell API takes PCIDLIST_ABSOLUTE_ARRAY (const items); the PIDLs are cloned
            // and owned here and only read by SHCreateShellItemArrayFromIDLists.
            SHCreateShellItemArrayFromIDLists(static_cast<UINT>(pidls.size()),
                                              (PCIDLIST_ABSOLUTE_ARRAY)pidls.data(), &arr);
        }
        for (PIDLIST_ABSOLUTE p : pidls) ILFree(p);
    }
    for (IShellItem* si : items) si->Release();
    if (!arr) return nullptr;

    IDataObject* obj = nullptr;
    const HRESULT hr = arr->BindToHandler(nullptr, kBHIDDataObject, kIIDIDataObject,
                                          reinterpret_cast<void**>(&obj));
    arr->Release();
    if (FAILED(hr) || !obj) {
        if (obj) obj->Release();
        return nullptr;
    }
    return obj;
}

// ---------------------------------------------------------------------------
// In-memory CF_HDROP data object used only by tb_drag_out_selftest. Never touches the
// clipboard or the filesystem: a DROPFILES + wide dummy path lives in one HGLOBAL.

HGLOBAL make_mem_hdrop(const std::wstring& path) {
    if (path.empty() || path.size() > 32766) return nullptr;
    const size_t bytes = sizeof(DROPFILES) + (path.size() + 2) * sizeof(wchar_t);
    HGLOBAL h = GlobalAlloc(GHND | GMEM_SHARE, bytes);
    if (!h) return nullptr;
    void* mem = GlobalLock(h);
    if (!mem) {
        GlobalFree(h);
        return nullptr;
    }
    DROPFILES df{};
    df.pFiles = sizeof(DROPFILES);
    df.fWide = TRUE;
    std::memcpy(mem, &df, sizeof(DROPFILES));
    wchar_t* dst = reinterpret_cast<wchar_t*>(static_cast<BYTE*>(mem) + sizeof(DROPFILES));
    std::memcpy(dst, path.c_str(), path.size() * sizeof(wchar_t));
    dst[path.size()] = L'\0';
    dst[path.size() + 1] = L'\0';
    GlobalUnlock(h);
    return h;
}

class FormatEtcEnum final : public IEnumFORMATETC {
public:
    explicit FormatEtcEnum(FORMATETC fmt) : fmt_(fmt) {}
    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID riid, void** ppv) override {
        if (!ppv) return E_POINTER;
        if (IsEqualGUID(riid, kIIDUnknown) || IsEqualGUID(riid, kIIDIEnumFORMATETC)) {
            *ppv = static_cast<IEnumFORMATETC*>(this);
            AddRef();
            return S_OK;
        }
        *ppv = nullptr;
        return E_NOINTERFACE;
    }
    ULONG STDMETHODCALLTYPE AddRef() override {
        return static_cast<ULONG>(InterlockedIncrement(&refs_));
    }
    ULONG STDMETHODCALLTYPE Release() override {
        const LONG n = InterlockedDecrement(&refs_);
        if (n == 0) {
            delete this;
            return 0;
        }
        return static_cast<ULONG>(n);
    }
    HRESULT STDMETHODCALLTYPE Next(ULONG celt, FORMATETC* rgelt, ULONG* pceltFetched) override {
        if (!rgelt || celt == 0) {
            if (pceltFetched) *pceltFetched = 0;
            return S_FALSE;
        }
        ULONG fetched = 0;
        while (fetched < celt && idx_ < 1) {
            rgelt[fetched] = fmt_;
            ++fetched;
            ++idx_;
        }
        if (pceltFetched) *pceltFetched = fetched;
        return fetched == celt ? S_OK : S_FALSE;
    }
    HRESULT STDMETHODCALLTYPE Skip(ULONG celt) override {
        idx_ += celt;
        return idx_ <= 1 ? S_OK : S_FALSE;
    }
    HRESULT STDMETHODCALLTYPE Reset() override {
        idx_ = 0;
        return S_OK;
    }
    HRESULT STDMETHODCALLTYPE Clone(IEnumFORMATETC** ppenum) override {
        if (!ppenum) return E_POINTER;
        FormatEtcEnum* c = new (std::nothrow) FormatEtcEnum(fmt_);
        if (!c) {
            *ppenum = nullptr;
            return E_OUTOFMEMORY;
        }
        c->idx_ = idx_;
        *ppenum = c;
        return S_OK;
    }

private:
    volatile LONG refs_ = 1;
    FORMATETC fmt_{};
    ULONG idx_ = 0;
};

// Minimal read-only IDataObject serving one CF_HDROP (TYMED_HGLOBAL). Owns the original
// HGLOBAL until the first GetData transfers it to the STGMEDIUM; later GetData calls rebuild
// it from the stored path. Stack/heap lifetime by the caller; Release never deletes.
class HdropDataObject final : public IDataObject {
public:
    HdropDataObject(HGLOBAL hdrop, std::wstring path)
        : hdrop_(hdrop), path_(std::move(path)) {}
    ~HdropDataObject() {
        if (hdrop_) GlobalFree(hdrop_);
    }
    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID riid, void** ppv) override {
        if (!ppv) return E_POINTER;
        if (IsEqualGUID(riid, kIIDUnknown) || IsEqualGUID(riid, kIIDIDataObject)) {
            *ppv = static_cast<IDataObject*>(this);
            AddRef();
            return S_OK;
        }
        *ppv = nullptr;
        return E_NOINTERFACE;
    }
    ULONG STDMETHODCALLTYPE AddRef() override {
        return static_cast<ULONG>(InterlockedIncrement(&refs_));
    }
    ULONG STDMETHODCALLTYPE Release() override {
        const LONG n = InterlockedDecrement(&refs_);
        return n > 0 ? static_cast<ULONG>(n) : 0UL; // caller-owned lifetime
    }
    HRESULT STDMETHODCALLTYPE GetData(FORMATETC* pformatetcIn, STGMEDIUM* pmedium) override {
        if (!pformatetcIn || !pmedium) return E_POINTER;
        pmedium->pUnkForRelease = nullptr;
        if (!matches_hdrop(pformatetcIn)) {
            pmedium->tymed = TYMED_NULL;
            pmedium->hGlobal = nullptr;
            return DV_E_FORMATETC;
        }
        HGLOBAL h = nullptr;
        if (hdrop_) {
            h = hdrop_;
            hdrop_ = nullptr; // ownership moves to the caller's STGMEDIUM
        } else {
            h = make_mem_hdrop(path_);
        }
        if (!h) {
            pmedium->tymed = TYMED_NULL;
            pmedium->hGlobal = nullptr;
            return STG_E_MEDIUMFULL;
        }
        pmedium->tymed = TYMED_HGLOBAL;
        pmedium->hGlobal = h;
        return S_OK;
    }
    HRESULT STDMETHODCALLTYPE GetDataHere(FORMATETC*, STGMEDIUM*) override {
        return E_NOTIMPL;
    }
    HRESULT STDMETHODCALLTYPE QueryGetData(FORMATETC* pformatetc) override {
        if (!pformatetc) return E_POINTER;
        return matches_hdrop(pformatetc) ? S_OK : DV_E_FORMATETC;
    }
    HRESULT STDMETHODCALLTYPE GetCanonicalFormatEtc(FORMATETC*, FORMATETC* pformatetcOut) override {
        if (pformatetcOut) pformatetcOut->ptd = nullptr;
        return DATA_S_SAMEFORMATETC;
    }
    HRESULT STDMETHODCALLTYPE SetData(FORMATETC*, STGMEDIUM*, BOOL) override {
        return E_NOTIMPL;
    }
    HRESULT STDMETHODCALLTYPE EnumFormatEtc(DWORD dwDirection, IEnumFORMATETC** ppenumFormatEtc) override {
        if (!ppenumFormatEtc) return E_POINTER;
        *ppenumFormatEtc = nullptr;
        if (dwDirection != DATADIR_GET) return E_NOTIMPL;
        FORMATETC fmt{};
        fmt.cfFormat = static_cast<CLIPFORMAT>(CF_HDROP);
        fmt.ptd = nullptr;
        fmt.dwAspect = DVASPECT_CONTENT;
        fmt.lindex = -1;
        fmt.tymed = TYMED_HGLOBAL;
        FormatEtcEnum* e = new (std::nothrow) FormatEtcEnum(fmt);
        if (!e) return E_OUTOFMEMORY;
        *ppenumFormatEtc = e;
        return S_OK;
    }
    HRESULT STDMETHODCALLTYPE DAdvise(FORMATETC*, DWORD, IAdviseSink*, DWORD*) override {
        return OLE_E_ADVISENOTSUPPORTED;
    }
    HRESULT STDMETHODCALLTYPE DUnadvise(DWORD) override {
        return OLE_E_ADVISENOTSUPPORTED;
    }
    HRESULT STDMETHODCALLTYPE EnumDAdvise(IEnumSTATDATA**) override {
        return OLE_E_ADVISENOTSUPPORTED;
    }

private:
    static bool matches_hdrop(const FORMATETC* f) {
        return f->cfFormat == static_cast<CLIPFORMAT>(CF_HDROP)
            && (f->tymed & TYMED_HGLOBAL) != 0
            && f->dwAspect == DVASPECT_CONTENT;
    }
    volatile LONG refs_ = 1;
    HGLOBAL hdrop_ = nullptr;
    std::wstring path_;
};

// Selftest body, executed inside the STA worker (OLE already initialized there).
int32_t run_selftest_in_sta() {
    const std::wstring dummy = L"C:\\Tidebar\\selftest-dummy.txt";
    HGLOBAL h = make_mem_hdrop(dummy);
    if (!h) return -3;
    HdropDataObject obj(h, dummy); // takes ownership of h

    IDataObject* q = nullptr;
    HRESULT hr = obj.QueryInterface(kIIDIDataObject, reinterpret_cast<void**>(&q));
    if (FAILED(hr) || !q) return -4;
    q->Release();

    FORMATETC fmt{};
    fmt.cfFormat = static_cast<CLIPFORMAT>(CF_HDROP);
    fmt.ptd = nullptr;
    fmt.dwAspect = DVASPECT_CONTENT;
    fmt.lindex = -1;
    fmt.tymed = TYMED_HGLOBAL;
    if (obj.QueryGetData(&fmt) != S_OK) return -4;

    IEnumFORMATETC* en = nullptr;
    if (obj.EnumFormatEtc(DATADIR_GET, &en) != S_OK || !en) return -4;
    FORMATETC got{};
    ULONG fetched = 0;
    hr = en->Next(1, &got, &fetched);
    en->Release();
    if (hr != S_OK || fetched != 1 || got.cfFormat != fmt.cfFormat) return -4;

    STGMEDIUM sm{};
    if (obj.GetData(&fmt, &sm) != S_OK) return -4;
    if (sm.tymed != TYMED_HGLOBAL || sm.hGlobal == nullptr) {
        ReleaseStgMedium(&sm);
        return -4;
    }
    HDROP hd = reinterpret_cast<HDROP>(sm.hGlobal);
    const UINT count = DragQueryFileW(hd, 0xFFFFFFFFu, nullptr, 0);
    wchar_t buf[260];
    const UINT len = DragQueryFileW(hd, 0, buf, 260);
    const bool data_ok = count == 1 && len > 0 && std::wstring(buf) == dummy;
    ReleaseStgMedium(&sm);
    if (!data_ok) return -4;

    FileDropSource source;
    IDropSource* ds = nullptr;
    hr = source.QueryInterface(kIIDIDropSource, reinterpret_cast<void**>(&ds));
    if (FAILED(hr) || !ds) return -5;
    ds->Release();
    return 0;
}

// ---------------------------------------------------------------------------
// STA worker thread plumbing.

struct DragJob {
    volatile LONG refs = 0;
    std::vector<std::wstring> paths;
    int32_t mode = 0; // 0 = real SHDoDragDrop, 1 = selftest (no drag loop)
    int32_t result = -2;
    LONG effect = 0;
    HANDLE done = nullptr;
};

void job_release(DragJob* j) {
    if (!j) return;
    if (InterlockedDecrement(&j->refs) == 0) {
        if (j->done) CloseHandle(j->done);
        delete j;
    }
}

int32_t run_worker(DragJob* job) {
    ComApartment apt; // fresh STA thread: OleInitialize returns S_OK here
    if (!apt.ok) return -2;
    if (job->mode == 1) return run_selftest_in_sta();

    IDataObject* obj = make_data_object(job->paths);
    if (!obj) return -4;

    FileDropSource source;
    DWORD effect = DROPEFFECT_COPY;
    const HRESULT hr = SHDoDragDrop(nullptr, obj, &source, DROPEFFECT_COPY, &effect);
    obj->Release();
    job->effect = static_cast<LONG>(effect);

    if (hr == DRAGDROP_S_CANCEL) return 0;
    if (hr == DRAGDROP_S_DROP || SUCCEEDED(hr)) {
        if ((effect & DROPEFFECT_COPY) != 0) return static_cast<int32_t>(effect);
        return 0; // dropped/ended without the copy effect: not accepted
    }
    return -5;
}

DWORD WINAPI drag_worker_proc(LPVOID param) {
    DragJob* job = static_cast<DragJob*>(param);
    job->result = run_worker(job);
    if (job->done) SetEvent(job->done);
    job_release(job); // release the worker's reference
    return 0;
}

// Runs `job` on a dedicated STA thread and waits (bounded) for it to signal `done`.
// The job is ref-counted (host + worker), so a timeout never frees memory the worker still
// uses: the worker releases itself after it eventually finishes.
int32_t run_job(DragJob* job, DWORD timeout_ms, int32_t* out_effect) {
    if (out_effect) *out_effect = 0;
    if (!job) return -2;
    job->done = CreateEventW(nullptr, TRUE, FALSE, nullptr);
    if (!job->done) return -2;
    job->refs = 2; // host + worker
    HANDLE th = CreateThread(nullptr, 0, drag_worker_proc, job, 0, nullptr);
    if (!th) {
        job->refs = 1;
        job_release(job);
        return -2;
    }
    const DWORD w = WaitForSingleObject(job->done, timeout_ms);
    int32_t res = -6;
    LONG eff = 0;
    if (w == WAIT_OBJECT_0) {
        res = job->result;
        eff = job->effect;
    }
    CloseHandle(th);
    if (out_effect) *out_effect = eff;
    job_release(job); // release host reference; worker deletes it if still running
    return res;
}

} // namespace

extern "C" {

// 1: the shell drag source is available in this build.
__declspec(dllexport) int32_t tb_do_available(void) {
    return 1;
}

// UTF-8 newline-separated paths (ptr_addr, byte_len) -> one COPY-only OLE drag executed on a
// dedicated STA worker thread. Blocks until the drag ends or the timeout (-6); never deletes,
// moves or rewrites source files. See the return table above.
__declspec(dllexport) int32_t tb_do_drag_files(uint64_t ptr_addr, uint64_t byte_len) {
    InterlockedExchange(&g_last_effect, 0);
    if (ptr_addr == 0 || byte_len == 0 || byte_len > kMaxInputBytes) return -1;
    const uint8_t* data = reinterpret_cast<const uint8_t*>(static_cast<uintptr_t>(ptr_addr));
    const std::vector<std::string> lines = split_lines(data, static_cast<size_t>(byte_len));
    std::vector<std::wstring> paths;
    paths.reserve(lines.size());
    for (const auto& line : lines) {
        std::wstring w = to_wide(line);
        if (!path_exists(w)) continue;
        paths.push_back(std::move(w));
    }
    if (paths.empty()) return -3;

    DragJob* job = new (std::nothrow) DragJob();
    if (!job) return -2;
    job->paths = std::move(paths);
    job->mode = 0;
    int32_t eff = 0;
    const int32_t rc = run_job(job, kDragTimeoutMs, &eff);
    InterlockedExchange(&g_last_effect, static_cast<LONG>(eff));
    return rc;
}

// Effect bits of the most recent tb_do_drag_files call (0 before any call or after a
// cancelled/failed one). Useful for diagnostics; tb_do_drag_files already returns the result.
__declspec(dllexport) int32_t tb_do_last_effect(void) {
    return static_cast<int32_t>(InterlockedCompareExchange(&g_last_effect, 0, 0));
}

// Pure STA-worker round-trip selftest (no drag loop, no clipboard, no filesystem writes).
// When host_must_be_mta != 0 the calling thread must already be MTA (OleInitialize returns
// RPC_E_CHANGED_MODE); the worker still initializes its own STA and completes the OLE object
// chain. Returns 0 on success, negative otherwise (see the header table).
__declspec(dllexport) int32_t tb_drag_out_selftest(uint32_t host_must_be_mta) {
    if (host_must_be_mta != 0) {
        const HRESULT h = OleInitialize(nullptr);
        if (h == S_OK) {
            OleUninitialize();
            return -2; // caller was not MTA (uninitialized COM); probe must set MTA first
        }
        if (h != RPC_E_CHANGED_MODE) {
            // S_FALSE -> caller is already STA; other errors -> OLE unavailable.
            return -2;
        }
    }
    DragJob* job = new (std::nothrow) DragJob();
    if (!job) return -2;
    job->mode = 1;
    return run_job(job, kSelftestTimeoutMs, nullptr);
}

} // extern "C"
