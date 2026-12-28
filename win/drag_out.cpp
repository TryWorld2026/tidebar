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
//   * SHDoDragDrop runs Windows' standard drag loop on the calling thread until the button
//     is released or Esc is pressed; the host calls this when its gesture crosses the
//     8-DIP threshold and treats the return value with tidebar.drag_model.drop_outcome().
//     Returns:
//       > 0  DROPEFFECT_COPY accepted (effect bits)  -> keep the source row
//         0  cancelled or target refused the copy     -> keep the source row, fly back
//        -1  invalid arguments (null / empty / > 1 MiB)
//        -2  OLE/COM could not be initialized on this thread
//        -3  no existing path to drag (stale entries are skipped)
//        -4  shell item array / IDataObject construction failed
//        -5  SHDoDragDrop returned a failed HRESULT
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
#include <string>
#include <vector>

namespace {

// Local interface/handler GUID copies keep this TU free of uuid.lib (like win/clipboard.cpp).
const GUID kIIDUnknown = {0x00000000, 0x0000, 0x0000, {0xC0, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x46}};
const GUID kIIDIDropSource = {0x00000121, 0x0000, 0x0000, {0xC0, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x46}};
const GUID kIIDIDataObject = {0x0000010E, 0x0000, 0x0000, {0xC0, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x46}};
const GUID kIIDIShellItem = {0x43826D1E, 0xE718, 0x42EE, {0xBC, 0x55, 0xA1, 0xE2, 0x61, 0xC3, 0x7B, 0xFE}};
const GUID kIIDIShellItemArray = {0xB63EA76D, 0x1F85, 0x456F, {0xA1, 0x9C, 0x48, 0x15, 0x9E, 0xFA, 0x85, 0x8B}};
// BHID_DataObject: the shell item array handler that returns a multi-item IDataObject.
const GUID kBHIDDataObject = {0xB8C0BD9F, 0xED24, 0x455C, {0x83, 0xE6, 0xD5, 0x39, 0x0C, 0x4F, 0xE8, 0xC4}};

constexpr uint64_t kMaxInputBytes = 1u << 20; // 1 MiB of newline-separated paths is plenty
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

// OLE apartment for the call: OleInitialize (S_OK -> pair OleUninitialize, S_FALSE -> already
// initialized, keep). RPC_E_CHANGED_MODE is tried once with CoInitializeEx(STA); if that also
// fails the drag is refused with -2 instead of misbehaving inside another apartment.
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

} // namespace

extern "C" {

// 1: the shell drag source is available in this build.
__declspec(dllexport) int32_t tb_do_available(void) {
    return 1;
}

// UTF-8 newline-separated paths (ptr_addr, byte_len) -> one COPY-only OLE drag. Blocks while
// Windows runs the drag loop; never deletes/moves source files. See the return table above.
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

    ComApartment apt;
    if (!apt.ok) return -2;

    IDataObject* obj = make_data_object(paths);
    if (!obj) return -4;

    FileDropSource source;
    DWORD effect = DROPEFFECT_COPY;
    const HRESULT hr = SHDoDragDrop(nullptr, obj, &source, DROPEFFECT_COPY, &effect);
    obj->Release();
    InterlockedExchange(&g_last_effect, static_cast<LONG>(effect));

    if (hr == DRAGDROP_S_CANCEL) return 0;
    if (hr == DRAGDROP_S_DROP || SUCCEEDED(hr)) {
        if ((effect & DROPEFFECT_COPY) != 0) return static_cast<int32_t>(effect);
        return 0; // dropped/ended without the copy effect: not accepted
    }
    return -5;
}

// Effect bits of the most recent tb_do_drag_files call (0 before any call or after a
// cancelled/failed one). Useful for diagnostics; tb_do_drag_files already returns the result.
__declspec(dllexport) int32_t tb_do_last_effect(void) {
    return static_cast<int32_t>(InterlockedCompareExchange(&g_last_effect, 0, 0));
}

} // extern "C"
