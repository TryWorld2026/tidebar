// PRD-ID: E-04
// PNG -> clipboard DIB conversion (pure memory) + clipboard write for the screenshot editor.
// Standalone C++20 TU, plain C ABI, symbols prefixed tb_clip_img_ (no collision with
// win/clipboard.cpp / win/clip_paste.cpp). Uses only windowscodecs + ole32 + user32.
//
// tb_clip_img_png_to_dib(png_addr, png_len, out_addr, out_cap) -> int64_t:
//   Decodes the PNG bytes at (png_addr, png_len) with WIC to 32bpp BGRA, then packs a classic
//   40-byte BITMAPINFOHEADER + bottom-up BGRA rows (biBitCount = 32, biCompression = BI_RGB,
//   biHeight = +height, row stride = width * 4 already 4-byte aligned) — the exact byte layout
//   of CF_DIB understood by every Windows clipboard consumer (Paint, Word, chat apps, ...).
//   Total size = 40 + width * height * 4 bytes.
//   Two-phase contract:
//     * out_addr == 0 || out_cap == 0 : nothing is written, returns the required byte count
//       (> 0) so the caller can allocate first;
//     * out_cap < needed             : returns -2 and writes NOTHING (buffer + canary intact);
//     * out_cap >= needed            : writes the DIB and returns its byte count.
//   Errors: -1 bad arguments (null/zero/oversize input), -2 buffer too small, -3 PNG decode
//   failed (or image too large). Pure memory, never touches the clipboard.
//
// tb_clip_img_write_dib(dib_addr, dib_len) -> int32_t:
//   *** WARNING: THIS FUNCTION OVERWRITES THE USER'S SYSTEM CLIPBOARD. ***
//   It calls OpenClipboard(NULL) -> EmptyClipboard() -> GlobalAlloc(GMEM_MOVEABLE) + copy ->
//   SetClipboardData(CF_DIB) -> CloseClipboard(). It MUST only be called by the host in
//   response to an explicit user action ("复制图片" / "复制截图" click, Ctrl+C in the editor).
//   Automated tests and probes MUST NEVER call it (it would destroy whatever the user has on
//   the clipboard). Returns 1 on success, or a negative code: -1 bad arguments,
//   -2 OpenClipboard failed, -3 EmptyClipboard failed, -4 allocation failed,
//   -5 SetClipboardData failed. Any failing path frees its HGLOBAL and closes the clipboard.

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif

#include <windows.h>
#include <objbase.h>
#include <wincodec.h>

#include <cstdint>
#include <cstring>
#include <vector>

namespace {

constexpr int64_t E_ARG = -1;
constexpr int64_t E_TOO_SMALL = -2;
constexpr int64_t E_DECODE = -3;

constexpr uint64_t MAX_PNG_BYTES = 64u * 1024u * 1024u;
constexpr uint64_t MAX_PIXELS = 32u * 1024u * 1024u;
constexpr UINT MAX_DIM = 16384;
constexpr uint64_t DIB_HEADER_BYTES = 40;
constexpr uint64_t MAX_DIB_BYTES = 1ull << 30;

// Local GUID copies (values from wincodec.h) keep the TU free of uuid.lib symbol lookups.
const GUID kClsidWicImagingFactory2 = {0x317d06e8, 0x5f24, 0x433d, {0xbd, 0xf7, 0x79, 0xce, 0x68, 0xd8, 0xab, 0xc2}};
const GUID kIidWicImagingFactory = {0xec5ec8a9, 0xc395, 0x4314, {0x9c, 0x77, 0x54, 0xd7, 0xa9, 0x35, 0xff, 0x70}};
const GUID kWicFormatsBase = {0x6fddc324, 0x4e03, 0x4bfe, {0xb1, 0x85, 0x3d, 0x77, 0x76, 0x8d, 0xc9, 0x00}};
constexpr uint8_t kWicFmt32bppBgra = 0x0f;

GUID wic_format(uint8_t last) {
    GUID g = kWicFormatsBase;
    g.Data4[7] = last;
    return g;
}

struct ComInit {
    bool owned = false;
    ComInit() {
        const HRESULT hr = CoInitializeEx(nullptr, COINIT_MULTITHREADED);
        owned = SUCCEEDED(hr);
    }
    ~ComInit() {
        if (owned) CoUninitialize();
    }
    ComInit(const ComInit&) = delete;
    ComInit& operator=(const ComInit&) = delete;
};

template <class T>
struct Com {
    T* p = nullptr;
    ~Com() {
        if (p) p->Release();
    }
    T** put() { return &p; }
    T* get() const { return p; }
    T* operator->() const { return p; }
    explicit operator bool() const { return p != nullptr; }
};

// Opens the clipboard with a short retry (another process may hold it for a few ms) and
// always closes it on scope exit.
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

// Decodes PNG bytes to a top-down 32bpp BGRA pixel buffer. Returns false on any failure.
bool decode_png_bgra(const uint8_t* png, size_t png_len, std::vector<uint8_t>& pixels, UINT& out_w, UINT& out_h) {
    if (!png || png_len == 0) return false;
    Com<IWICImagingFactory> fac;
    HRESULT hr = CoCreateInstance(kClsidWicImagingFactory2, nullptr, CLSCTX_INPROC_SERVER,
                                  kIidWicImagingFactory, reinterpret_cast<void**>(fac.put()));
    if (FAILED(hr) || !fac) return false;

    Com<IWICStream> stream;
    Com<IWICBitmapDecoder> dec;
    Com<IWICBitmapFrameDecode> frame;
    Com<IWICFormatConverter> conv;
    hr = fac->CreateStream(stream.put());
    if (SUCCEEDED(hr)) {
        hr = stream->InitializeFromMemory(const_cast<BYTE*>(png), static_cast<DWORD>(png_len));
    }
    if (SUCCEEDED(hr)) {
        hr = fac->CreateDecoderFromStream(stream.get(), nullptr, WICDecodeMetadataCacheOnDemand, dec.put());
    }
    if (SUCCEEDED(hr)) hr = dec->GetFrame(0, frame.put());
    UINT w = 0;
    UINT h = 0;
    if (SUCCEEDED(hr)) hr = frame->GetSize(&w, &h);
    if (SUCCEEDED(hr) && (w == 0 || h == 0 || w > MAX_DIM || h > MAX_DIM ||
                          static_cast<uint64_t>(w) * h > MAX_PIXELS)) {
        hr = E_FAIL;
    }
    const GUID fmt = wic_format(kWicFmt32bppBgra);
    if (SUCCEEDED(hr)) hr = fac->CreateFormatConverter(conv.put());
    if (SUCCEEDED(hr)) {
        hr = conv->Initialize(frame.get(), fmt, WICBitmapDitherTypeNone, nullptr, 0.0,
                              WICBitmapPaletteTypeCustom);
    }
    if (FAILED(hr) || !conv) return false;

    const size_t stride = static_cast<size_t>(w) * 4u;
    const size_t bytes = stride * static_cast<size_t>(h);
    pixels.resize(bytes);
    hr = conv->CopyPixels(nullptr, static_cast<UINT>(stride), static_cast<UINT>(bytes), pixels.data());
    if (FAILED(hr)) {
        pixels.clear();
        return false;
    }
    out_w = w;
    out_h = h;
    return true;
}

} // namespace

extern "C" {

// See the file header for the two-phase length/buffer contract. Pure memory: never touches
// the Windows clipboard.
__declspec(dllexport) int64_t tb_clip_img_png_to_dib(uint64_t png_addr, uint64_t png_len,
                                                     uint64_t out_addr, uint64_t out_cap) {
    try {
        if (png_addr == 0 || png_len == 0 || png_len > MAX_PNG_BYTES) return E_ARG;
        const uint8_t* png = reinterpret_cast<const uint8_t*>(png_addr);
        std::vector<uint8_t> pixels;
        UINT w = 0;
        UINT h = 0;
        {
            ComInit com;
            if (!decode_png_bgra(png, static_cast<size_t>(png_len), pixels, w, h)) return E_DECODE;
        }
        const uint64_t stride = static_cast<uint64_t>(w) * 4u;
        const uint64_t needed = DIB_HEADER_BYTES + stride * static_cast<uint64_t>(h);
        if (needed <= DIB_HEADER_BYTES || needed > MAX_DIB_BYTES) return E_DECODE;

        // Query mode: caller only wants the required length.
        if (out_addr == 0 || out_cap == 0) return static_cast<int64_t>(needed);
        if (out_cap < needed) return E_TOO_SMALL; // leave the caller's buffer untouched

        BITMAPINFOHEADER bi{};
        bi.biSize = static_cast<DWORD>(DIB_HEADER_BYTES);
        bi.biWidth = static_cast<LONG>(w);
        bi.biHeight = static_cast<LONG>(h); // positive: bottom-up rows (CF_DIB classic layout)
        bi.biPlanes = 1;
        bi.biBitCount = 32;
        bi.biCompression = BI_RGB;
        bi.biSizeImage = static_cast<DWORD>(stride * static_cast<uint64_t>(h));
        bi.biXPelsPerMeter = 0;
        bi.biYPelsPerMeter = 0;
        bi.biClrUsed = 0;
        bi.biClrImportant = 0;

        BYTE* dst = reinterpret_cast<BYTE*>(out_addr);
        std::memcpy(dst, &bi, sizeof(BITMAPINFOHEADER));
        // WIC gives top-down rows; CF_DIB with positive biHeight stores the bottom row first.
        for (UINT y = 0; y < h; ++y) {
            const BYTE* src_row = pixels.data() + static_cast<size_t>(h - 1 - y) * static_cast<size_t>(stride);
            std::memcpy(dst + DIB_HEADER_BYTES + static_cast<size_t>(y) * static_cast<size_t>(stride),
                        src_row, static_cast<size_t>(stride));
        }
        return static_cast<int64_t>(needed);
    } catch (...) {
        return E_ARG; // never let an exception cross the C ABI
    }
}

// *** OVERWRITES THE SYSTEM CLIPBOARD *** — host-only, explicit user "copy image" action.
// Automated tests / probes must never call this function.
__declspec(dllexport) int32_t tb_clip_img_write_dib(uint64_t dib_addr, uint64_t dib_len) {
    try {
        if (dib_addr == 0 || dib_len < DIB_HEADER_BYTES || dib_len > MAX_DIB_BYTES) return -1;
        const BYTE* src = reinterpret_cast<const BYTE*>(dib_addr);

        ClipOpen clip;
        if (!clip.open) return -2;
        if (!EmptyClipboard()) return -3;
        HGLOBAL h = GlobalAlloc(GMEM_MOVEABLE, static_cast<SIZE_T>(dib_len));
        if (!h) return -4;
        void* p = GlobalLock(h);
        if (!p) {
            GlobalFree(h);
            return -4;
        }
        std::memcpy(p, src, static_cast<size_t>(dib_len));
        GlobalUnlock(h);
        if (!SetClipboardData(CF_DIB, h)) {
            GlobalFree(h);
            return -5;
        }
        // On success the clipboard owns `h`; ClipOpen's destructor closes the clipboard.
        return 1;
    } catch (...) {
        return -1;
    }
}

} // extern "C"
