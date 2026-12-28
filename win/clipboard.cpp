// PRD-ID: C-08, X-05
// Polling-based clipboard access for Tidebar's clipboard history. No window or hook is
// registered here: the host polls tb_clip_seq() (GetClipboardSequenceNumber) and reads
// whatever changed. Plain C ABI (see src/clipboard_bridge.blood):
//   read:  (uint8_t* out, size_t cap) -> int32 bytes written, < 0 on error
//   write: (const uint8_t* data, size_t len) -> int32 bytes accepted, -1 fail
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include "native.h"

#include <objbase.h>
#include <shellapi.h>
#include <wincodec.h>

#include <cstdint>
#include <cstring>
#include <string>
#include <vector>

namespace {

// Local GUID copies keep the translation unit free of uuid/import-library symbol lookups.
const GUID kClsidWicImagingFactory = {0xcacaf262, 0x9370, 0x4615, {0xa1, 0x3b, 0x9f, 0x55, 0x39, 0xda, 0x4c, 0x0a}};
const GUID kIidWicImagingFactory = {0xec5ec8a9, 0xc395, 0x4314, {0x9c, 0x77, 0x54, 0xd7, 0xa9, 0x35, 0xff, 0x70}};
const GUID kGuidContainerFormatPng = {0x1b7cfaf4, 0x713f, 0x473c, {0xbb, 0xcd, 0x61, 0x37, 0x42, 0x5f, 0xae, 0xaf}};
// WIC pixel format GUIDs share the first fields and differ in the final byte.
const GUID kWicFormatsBase = {0x6fddc324, 0x4e03, 0x4bfe, {0xb1, 0x85, 0x3d, 0x77, 0x76, 0x8d, 0xc9, 0x00}};

GUID wic_format(uint8_t last) {
    GUID g = kWicFormatsBase;
    g.Data4[7] = last;
    return g;
}

// GUID_WICPixelFormat24bppBGR / 24bppRGB / 32bppBGR take the low byte 0x0c / 0x0d / 0x0e.
constexpr uint8_t kWicFmt24bppBgr = 0x0c;
constexpr uint8_t kWicFmt24bppRgb = 0x0d;
constexpr uint8_t kWicFmt32bppBgr = 0x0e;

// Waits briefly for another process to release the clipboard and always closes it on exit.
struct ClipOpen {
    bool open = false;
    ClipOpen() {
        for (int i = 0; i < 10; ++i) {
            if (OpenClipboard(nullptr)) {
                open = true;
                return;
            }
            Sleep(4);
        }
    }
    ~ClipOpen() {
        if (open) CloseClipboard();
    }
    ClipOpen(const ClipOpen&) = delete;
    ClipOpen& operator=(const ClipOpen&) = delete;
};

struct ComScope {
    bool uninit = false;
    ComScope() {
        HRESULT hr = CoInitializeEx(nullptr, COINIT_MULTITHREADED);
        if (hr == S_OK || hr == S_FALSE) uninit = true;
    }
    ~ComScope() {
        if (uninit) CoUninitialize();
    }
    ComScope(const ComScope&) = delete;
    ComScope& operator=(const ComScope&) = delete;
};

std::string to_utf8(const wchar_t* w, size_t wlen) {
    if (!w || wlen == 0 || wlen > 0x7FFFFFFF) return {};
    int n = WideCharToMultiByte(CP_UTF8, 0, w, static_cast<int>(wlen), nullptr, 0, nullptr, nullptr);
    if (n <= 0) return {};
    std::string s(static_cast<size_t>(n), '\0');
    WideCharToMultiByte(CP_UTF8, 0, w, static_cast<int>(wlen), s.data(), n, nullptr, nullptr);
    return s;
}

std::wstring from_utf8(const uint8_t* data, size_t len) {
    if (!data || len == 0 || len > 0x7FFFFFFF) return {};
    int n = MultiByteToWideChar(CP_UTF8, 0, reinterpret_cast<const char*>(data), static_cast<int>(len), nullptr, 0);
    if (n <= 0) return {};
    std::wstring w(static_cast<size_t>(n), L'\0');
    MultiByteToWideChar(CP_UTF8, 0, reinterpret_cast<const char*>(data), static_cast<int>(len), w.data(), n);
    return w;
}

template <typename T>
T* com_release(T* p) {
    if (p) p->Release();
    return nullptr;
}

// Encodes an arbitrary bitmap source to PNG through a growable HGlobal stream.
bool encode_png(IWICImagingFactory* factory, IWICBitmapSource* src, std::vector<uint8_t>& out) {
    if (!factory || !src) return false;
    IStream* stream = nullptr;
    IWICBitmapEncoder* enc = nullptr;
    IWICBitmapFrameEncode* frame = nullptr;
    bool ok = false;
    do {
        if (FAILED(CreateStreamOnHGlobal(nullptr, TRUE, &stream))) break;
        if (FAILED(factory->CreateEncoder(kGuidContainerFormatPng, nullptr, &enc))) break;
        if (FAILED(enc->Initialize(stream, WICBitmapEncoderNoCache))) break;
        if (FAILED(enc->CreateNewFrame(&frame, nullptr))) break;
        if (FAILED(frame->Initialize(nullptr))) break;
        UINT w = 0, h = 0;
        if (FAILED(src->GetSize(&w, &h)) || w == 0 || h == 0 || w > 32768 || h > 32768) break;
        if (FAILED(frame->SetSize(w, h))) break;
        GUID pf = wic_format(kWicFmt24bppRgb);
        if (FAILED(frame->SetPixelFormat(&pf))) break;
        if (FAILED(frame->WriteSource(src, nullptr))) break;
        if (FAILED(frame->Commit())) break;
        if (FAILED(enc->Commit())) break;
        STATSTG st{};
        if (FAILED(stream->Stat(&st, STATFLAG_NONAME))) break;
        const ULONGLONG sz = st.cbSize.QuadPart;
        if (sz == 0 || sz > (1ull << 28)) break;
        LARGE_INTEGER zero{};
        if (FAILED(stream->Seek(zero, STREAM_SEEK_SET, nullptr))) break;
        std::vector<uint8_t> png(static_cast<size_t>(sz));
        ULONG read = 0;
        if (FAILED(stream->Read(png.data(), static_cast<ULONG>(sz), &read)) || read != sz) break;
        out.swap(png);
        ok = true;
    } while (false);
    com_release(frame);
    com_release(enc);
    com_release(stream);
    return ok;
}

// Converts a CF_DIB / CF_DIBV5 packed DIB into a WIC bitmap and encodes it.
// Returns false when the DIB layout is unsupported (caller falls back to CF_BITMAP).
bool encode_dib_png(IWICImagingFactory* factory, const uint8_t* base, size_t size, std::vector<uint8_t>& out) {
    if (!base || size < sizeof(BITMAPINFOHEADER)) return false;
    uint32_t header_size = 0, compression = 0, clr_used = 0;
    int32_t bw = 0, bh = 0;
    uint16_t bpp = 0;
    std::memcpy(&header_size, base + 0, 4);
    std::memcpy(&bw, base + 4, 4);
    std::memcpy(&bh, base + 8, 4);
    std::memcpy(&bpp, base + 14, 2);
    std::memcpy(&compression, base + 16, 4);
    std::memcpy(&clr_used, base + 32, 4);
    if (header_size < sizeof(BITMAPINFOHEADER) || header_size > size || bw <= 0 || bh == 0) return false;
    if (bw > 32768) return false;
    const int64_t abs_h = bh < 0 ? -static_cast<int64_t>(bh) : static_cast<int64_t>(bh);
    if (abs_h <= 0 || abs_h > 32768) return false;
    if (!(bpp == 32 || bpp == 24)) return false;
    if (!(compression == BI_RGB || (compression == BI_BITFIELDS && bpp == 32))) return false;

    size_t offset = header_size;
    if (compression == BI_BITFIELDS && header_size == sizeof(BITMAPINFOHEADER)) offset += 12;
    if (bpp <= 8) {
        if (clr_used == 0) clr_used = 1u << bpp;
        offset += static_cast<size_t>(clr_used) * 4;
    }
    if (offset > size) return false;

    const uint32_t w = static_cast<uint32_t>(bw);
    const uint32_t h = static_cast<uint32_t>(abs_h);
    const uint32_t row = bpp == 32 ? w * 4u : ((w * 3u + 3u) & ~3u);
    const uint64_t need = static_cast<uint64_t>(row) * static_cast<uint64_t>(h);
    if (need == 0 || need > (1ull << 29) || offset + need > size) return false;

    // WIC bitmaps are top-down; a positive biHeight means the DIB rows are bottom-up.
    std::vector<uint8_t> flipped;
    const uint8_t* pixels = base + offset;
    if (bh > 0) {
        flipped.resize(static_cast<size_t>(need));
        for (uint32_t y = 0; y < h; ++y) {
            std::memcpy(flipped.data() + static_cast<size_t>(y) * row,
                        pixels + static_cast<size_t>(h - 1 - y) * row, row);
        }
        pixels = flipped.data();
    }

    GUID fmt = wic_format(bpp == 32 ? kWicFmt32bppBgr : kWicFmt24bppBgr);
    IWICBitmap* bmp = nullptr;
    HRESULT hr = factory->CreateBitmapFromMemory(w, h, fmt, row, static_cast<UINT>(need),
                                                 const_cast<BYTE*>(pixels), &bmp);
    if (FAILED(hr) || !bmp) return false;
    bool ok = encode_png(factory, bmp, out);
    com_release(bmp);
    return ok;
}

bool encode_clipboard_image(std::vector<uint8_t>& out) {
    ClipOpen clip;
    if (!clip.open) return false;
    ComScope com;
    IWICImagingFactory* factory = nullptr;
    HRESULT hr = CoCreateInstance(kClsidWicImagingFactory, nullptr, CLSCTX_INPROC_SERVER,
                                  kIidWicImagingFactory, reinterpret_cast<void**>(&factory));
    if (FAILED(hr) || !factory) return false;
    bool ok = false;
    bool handled = false;

    HANDLE hdib = GetClipboardData(CF_DIBV5);
    if (!hdib) hdib = GetClipboardData(CF_DIB);
    if (hdib) {
        SIZE_T sz = GlobalSize(hdib);
        const uint8_t* base = static_cast<const uint8_t*>(GlobalLock(hdib));
        if (base && sz > 0) {
            ok = encode_dib_png(factory, base, static_cast<size_t>(sz), out);
            handled = true;
        }
        if (base) GlobalUnlock(hdib);
    }
    if (!handled) {
        HBITMAP hbm = static_cast<HBITMAP>(GetClipboardData(CF_BITMAP));
        if (hbm) {
            IWICBitmap* bmp = nullptr;
            if (SUCCEEDED(factory->CreateBitmapFromHBITMAP(hbm, nullptr, WICBitmapIgnoreAlpha, &bmp)) && bmp) {
                ok = encode_png(factory, bmp, out);
                com_release(bmp);
            }
        }
    }
    com_release(factory);
    return ok;
}

// Last encoded clipboard image, keyed by the clipboard sequence number so polling
// tb_clip_image_bytes() only encodes once per clipboard change.
uint32_t g_img_seq = 0;
bool g_img_valid = false;
std::vector<uint8_t> g_img_png;

void ensure_image() {
    const uint32_t seq = static_cast<uint32_t>(GetClipboardSequenceNumber());
    if (g_img_valid && g_img_seq == seq) return;
    g_img_valid = true;
    g_img_seq = seq;
    g_img_png.clear();
    std::vector<uint8_t> png;
    if (encode_clipboard_image(png)) g_img_png.swap(png);
}

} // namespace

extern "C" {

__declspec(dllexport) int64_t tb_clip_seq() {
    return static_cast<int64_t>(GetClipboardSequenceNumber());
}

__declspec(dllexport) int32_t tb_clip_read_text(uint8_t* out, size_t cap) {
    ClipOpen clip;
    if (!clip.open) return -1;
    if (!IsClipboardFormatAvailable(CF_UNICODETEXT)) return -1;
    HANDLE h = GetClipboardData(CF_UNICODETEXT);
    if (!h) return -1;
    SIZE_T sz = GlobalSize(h);
    if (sz < sizeof(wchar_t)) return -1;
    const wchar_t* w = static_cast<const wchar_t*>(GlobalLock(h));
    if (!w) return -1;
    size_t wlen = sz / sizeof(wchar_t);
    size_t n = 0;
    while (n < wlen && w[n] != L'\0') ++n;
    if (n > 0x7FFFFFFF) n = 0x7FFFFFFF;
    int need = WideCharToMultiByte(CP_UTF8, 0, w, static_cast<int>(n), nullptr, 0, nullptr, nullptr);
    int32_t rc = -1;
    if (need >= 0 && out && static_cast<size_t>(need) <= cap) {
        if (need == 0) {
            rc = 0;
        } else if (WideCharToMultiByte(CP_UTF8, 0, w, static_cast<int>(n), reinterpret_cast<char*>(out), need,
                                       nullptr, nullptr) == need) {
            rc = static_cast<int32_t>(need);
        }
    }
    GlobalUnlock(h);
    return rc;
}

__declspec(dllexport) int32_t tb_clip_write_text(const uint8_t* data, size_t len) {
    if (!data && len > 0) return -1;
    if (len > (1u << 28)) return -1;
    std::wstring w = from_utf8(data, len);
    ClipOpen clip;
    if (!clip.open) return -1;
    if (!EmptyClipboard()) return -1;
    HGLOBAL h = GlobalAlloc(GMEM_MOVEABLE, (w.size() + 1) * sizeof(wchar_t));
    if (!h) return -1;
    void* p = GlobalLock(h);
    if (!p) {
        GlobalFree(h);
        return -1;
    }
    std::memcpy(p, w.c_str(), (w.size() + 1) * sizeof(wchar_t));
    GlobalUnlock(h);
    if (!SetClipboardData(CF_UNICODETEXT, h)) {
        GlobalFree(h);
        return -1;
    }
    g_img_valid = false;
    g_img_png.clear();
    return static_cast<int32_t>(len);
}

__declspec(dllexport) int32_t tb_clip_has_image() {
    if (IsClipboardFormatAvailable(CF_DIBV5) || IsClipboardFormatAvailable(CF_DIB) ||
        IsClipboardFormatAvailable(CF_BITMAP)) {
        return 1;
    }
    return 0;
}

__declspec(dllexport) int32_t tb_clip_image_bytes() {
    ensure_image();
    if (g_img_png.empty() || g_img_png.size() > 0x7FFFFFFFu) return -1;
    return static_cast<int32_t>(g_img_png.size());
}

__declspec(dllexport) int32_t tb_clip_read_image_png(uint8_t* out, size_t cap) {
    ensure_image();
    if (g_img_png.empty()) return -1;
    if (g_img_png.size() > cap || !out) return -2;
    std::memcpy(out, g_img_png.data(), g_img_png.size());
    return static_cast<int32_t>(g_img_png.size());
}

__declspec(dllexport) int32_t tb_clip_has_files() {
    return IsClipboardFormatAvailable(CF_HDROP) ? 1 : 0;
}

__declspec(dllexport) int32_t tb_clip_read_files(uint8_t* out, size_t cap) {
    ClipOpen clip;
    if (!clip.open) return -1;
    if (!IsClipboardFormatAvailable(CF_HDROP)) return -1;
    HDROP hd = static_cast<HDROP>(GetClipboardData(CF_HDROP));
    if (!hd) return -1;
    const UINT count = DragQueryFileW(hd, 0xFFFFFFFFu, nullptr, 0);
    if (count == 0) return -1;
    std::string joined;
    std::vector<wchar_t> buf(32768);
    for (UINT i = 0; i < count; ++i) {
        UINT n = DragQueryFileW(hd, i, buf.data(), static_cast<UINT>(buf.size()));
        if (n == 0 || n >= buf.size()) continue;
        std::string p = to_utf8(buf.data(), n);
        if (p.empty()) continue;
        if (!joined.empty()) joined.push_back('\n');
        joined += p;
    }
    if (joined.empty() || !out || joined.size() > cap) return -1;
    std::memcpy(out, joined.data(), joined.size());
    return static_cast<int32_t>(joined.size());
}

__declspec(dllexport) int32_t tb_clip_source_exe(uint8_t* out, size_t cap) {
    HWND fg = GetForegroundWindow();
    if (!fg) return -1;
    DWORD pid = 0;
    GetWindowThreadProcessId(fg, &pid);
    if (pid == 0) return -1;
    HANDLE proc = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pid);
    if (!proc) return -1;
    wchar_t buf[32768];
    DWORD len = static_cast<DWORD>(sizeof(buf) / sizeof(buf[0]));
    BOOL ok = QueryFullProcessImageNameW(proc, 0, buf, &len);
    CloseHandle(proc);
    if (!ok || len == 0) return -1;
    std::string s = to_utf8(buf, len);
    if (s.empty() || !out || s.size() > cap) return -1;
    std::memcpy(out, s.data(), s.size());
    return static_cast<int32_t>(s.size());
}

__declspec(dllexport) int32_t tb_clip_clear() {
    ClipOpen clip;
    if (!clip.open) return 0;
    if (!EmptyClipboard()) return 0;
    g_img_valid = false;
    g_img_png.clear();
    return 1;
}

} // extern "C"
