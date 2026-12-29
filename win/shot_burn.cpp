// PRD-ID: E-04
// PNG annotation burn-in for the screenshot overlay (standalone C++20 TU, plain C ABI).
//
// tb_shot_burn_png(path, path_len, data, data_len):
//   1. reads the existing PNG at `path` (UTF-8) into memory;
//   2. decodes it with WIC into a 32bpp BGRA DIB section (top-down, non-premultiplied);
//   3. draws every annotation segment with GDI geometric round-cap pens (ExtCreatePen +
//      MoveToEx / LineTo, zero-length segments as round dots) directly on the DIB, so only
//      stroke pixels change and the rest of the screenshot stays bit-identical;
//   4. re-encodes the DIB as PNG through WIC into "<path>.tmp", then atomically replaces the
//      original file with MoveFileExW(REPLACE_EXISTING | WRITE_THROUGH) — a failed burn
//      never leaves a half-written PNG behind.
//
// `data` is UTF-8 text, one segment per line:
//     x0,y0,x1,y1,width,RRGGBB
//   * coordinates are PNG pixel coordinates relative to the image top-left (floats, e.g.
//     "12.50"); the overlay host packs them via tidebar.shot_annotate.pack_for_png();
//   * width is the stroke diameter in PNG pixels (clamped to 1..255, rounded);
//   * colour is 6 hex digits RRGGBB (an optional leading '#' or "0x" is tolerated); strokes
//     are composited opaque (the alpha byte is forced to 255 before re-encoding);
//   * blank lines / surrounding spaces / CRLF are ignored.
//
// Returns the number of segments drawn (>= 0; blank data returns 0 and leaves the file
// untouched), or a negative error code:
//   -1 bad arguments, -2 file missing/unreadable/too large, -3 PNG decode failed,
//   -4 segment text malformed (or > 4096 segments), -5 PNG encode / temp write failed,
//   -6 atomic replace failed.
//
// M06 addition: tb_shot_burn_copy_png(src, dst, data) burns into a NEW output file and never
// touches the source:
//   * both paths are normalized to absolute paths with GetFullPathNameW and compared
//     case-insensitively; src == dst returns -7 without reading or writing anything;
//   * an existing `dst` returns -8 without overwriting it;
//   * the PNG is decoded from `src`, drawn, encoded to "<dst>.tmp", then moved with
//     MoveFileExW(..., MOVEFILE_WRITE_THROUGH) WITHOUT MOVEFILE_REPLACE_EXISTING;
//   * returns the burned segment count (>= 0; blank data returns 0 and creates no file),
//     or the same negative codes above plus -7 same path / -8 destination exists.
// tb_shot_burn_png keeps its exact original behaviour (decode `path`, temp "<path>.tmp",
// atomic replace of `path`) and signature.
//
// Self-contained TU (does not include native.h) so it compiles both into dist/tidebar.exe
// (package.blood c_sources) and into the standalone probe built by tools/verify-shot-burn.py.
// Uses only libraries already linked by Tidebar: windowscodecs (WIC), gdi32, ole32.

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif

#include <windows.h>
#include <objbase.h>
#include <wincodec.h>

#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

namespace {

constexpr int32_t E_ARG = -1;
constexpr int32_t E_IO = -2;
constexpr int32_t E_DECODE = -3;
constexpr int32_t E_PARSE = -4;
constexpr int32_t E_ENCODE = -5;
constexpr int32_t E_REPLACE = -6;
constexpr int32_t E_SAME = -7;
constexpr int32_t E_EXISTS = -8;

constexpr uint64_t MAX_PATH_BYTES = 32767;
constexpr uint64_t MAX_DATA_BYTES = 8u * 1024u * 1024u;
constexpr uint64_t MAX_FILE_BYTES = 64u * 1024u * 1024u;
constexpr size_t MAX_SEGMENTS = 4096;
constexpr uint64_t MAX_PIXELS = 32u * 1024u * 1024u;
constexpr UINT MAX_DIM = 16384;
constexpr int PEN_MIN = 1;
constexpr int PEN_MAX = 255;
constexpr int COORD_MIN = -32768;
constexpr int COORD_MAX = 32767;

// Balances CoInitializeEx only when this call initialized COM; an existing STA thread
// (RPC_E_CHANGED_MODE) keeps working without an unbalanced CoUninitialize.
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

struct Seg {
    float ax = 0.0f;
    float ay = 0.0f;
    float bx = 0.0f;
    float by = 0.0f;
    float width = 1.0f;
    uint32_t rgb = 0;
};

// Top-down 32bpp BGRA DIB section selected into a memory DC. Released on destruction.
struct MemDib {
    HDC dc = nullptr;
    HBITMAP bmp = nullptr;
    HGDIOBJ old = nullptr;
    void* bits = nullptr;
    UINT w = 0;
    UINT h = 0;

    bool create(UINT width, UINT height) {
        w = width;
        h = height;
        dc = CreateCompatibleDC(nullptr);
        if (!dc) return false;
        BITMAPINFO bmi{};
        bmi.bmiHeader.biSize = sizeof(BITMAPINFOHEADER);
        bmi.bmiHeader.biWidth = static_cast<LONG>(w);
        bmi.bmiHeader.biHeight = -static_cast<LONG>(h); // top-down
        bmi.bmiHeader.biPlanes = 1;
        bmi.bmiHeader.biBitCount = 32;
        bmi.bmiHeader.biCompression = BI_RGB;
        bmp = CreateDIBSection(dc, &bmi, DIB_RGB_COLORS, &bits, nullptr, 0);
        if (!bmp || !bits) return false;
        old = SelectObject(dc, bmp);
        return old != nullptr && old != HGDI_ERROR;
    }

    ~MemDib() {
        if (dc) {
            if (old && old != HGDI_ERROR) SelectObject(dc, old);
            if (bmp) DeleteObject(bmp);
            DeleteDC(dc);
        }
    }
    MemDib() = default;
    MemDib(const MemDib&) = delete;
    MemDib& operator=(const MemDib&) = delete;
};

bool utf8_to_wide(const uint8_t* data, size_t len, std::wstring& out) {
    if (!data || len == 0) return false;
    const int n = MultiByteToWideChar(CP_UTF8, 0, reinterpret_cast<const char*>(data),
                                      static_cast<int>(len), nullptr, 0);
    if (n <= 0) return false;
    out.assign(static_cast<size_t>(n), L'\0');
    return MultiByteToWideChar(CP_UTF8, 0, reinterpret_cast<const char*>(data),
                               static_cast<int>(len), out.data(), n) == n;
}

// True when `path` exists (file or directory); only attributes are read.
bool path_exists_w(const std::wstring& path) {
    if (path.empty()) return false;
    return GetFileAttributesW(path.c_str()) != INVALID_FILE_ATTRIBUTES;
}

// Normalizes to an absolute path (collapses "." / ".." and separators) with GetFullPathNameW.
bool normalize_abs(const std::wstring& path, std::wstring& out) {
    if (path.empty() || path.size() > MAX_PATH_BYTES) return false;
    const DWORD need = GetFullPathNameW(path.c_str(), 0, nullptr, nullptr);
    if (need == 0) return false;
    std::wstring buf(static_cast<size_t>(need), L'\0');
    const DWORD got = GetFullPathNameW(path.c_str(), need, buf.data(), nullptr);
    if (got == 0 || got >= need) return false;
    buf.resize(static_cast<size_t>(got));
    out.swap(buf);
    return true;
}

// Case-insensitive Windows path equality on already-normalized absolute paths.
bool same_path(const std::wstring& a, const std::wstring& b) {
    return CompareStringOrdinal(a.c_str(), -1, b.c_str(), -1, TRUE) == CSTR_EQUAL;
}

bool read_file(const std::wstring& path, std::vector<uint8_t>& out) {
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING,
                           FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) return false;
    LARGE_INTEGER sz{};
    bool ok = false;
    if (GetFileSizeEx(h, &sz) && sz.QuadPart > 0 && static_cast<uint64_t>(sz.QuadPart) <= MAX_FILE_BYTES) {
        out.resize(static_cast<size_t>(sz.QuadPart));
        size_t off = 0;
        ok = true;
        while (off < out.size()) {
            const size_t left = out.size() - off;
            const DWORD want = static_cast<DWORD>(left > 0x40000000u ? 0x40000000u : left);
            DWORD got = 0;
            if (!ReadFile(h, out.data() + off, want, &got, nullptr) || got == 0) {
                ok = false;
                break;
            }
            off += got;
        }
        ok = ok && off == out.size();
    }
    CloseHandle(h);
    return ok;
}

bool is_ws(char c) { return c == ' ' || c == '\t' || c == '\r' || c == '\n'; }

// Parses one coordinate / width token (whole token must be consumed, finite value).
bool tok_float(const char* s, size_t n, float& out) {
    char buf[64];
    if (n == 0 || n >= sizeof(buf)) return false;
    std::memcpy(buf, s, n);
    buf[n] = '\0';
    char* end = nullptr;
    const float v = std::strtof(buf, &end);
    if (end != buf + n || !std::isfinite(v)) return false;
    out = v;
    return true;
}

// Parses RRGGBB (optional '#' or "0x" prefix, 1..8 hex digits; low 24 bits kept).
bool tok_hex(const char* s, size_t n, uint32_t& out) {
    if (n >= 2 && s[0] == '0' && (s[1] == 'x' || s[1] == 'X')) {
        s += 2;
        n -= 2;
    } else if (n >= 1 && s[0] == '#') {
        s += 1;
        n -= 1;
    }
    if (n == 0 || n > 8) return false;
    uint32_t v = 0;
    for (size_t i = 0; i < n; ++i) {
        const char c = s[i];
        uint32_t d = 0;
        if (c >= '0' && c <= '9') d = static_cast<uint32_t>(c - '0');
        else if (c >= 'a' && c <= 'f') d = static_cast<uint32_t>(c - 'a' + 10);
        else if (c >= 'A' && c <= 'F') d = static_cast<uint32_t>(c - 'A' + 10);
        else return false;
        v = (v << 4) | d;
    }
    out = v & 0xFFFFFFu;
    return true;
}

// Parses a single non-empty line: x0,y0,x1,y1,width,RRGGBB (6 comma-separated fields).
bool parse_line(const char* line, size_t len, Seg& out) {
    const char* tok[6];
    size_t tlen[6];
    int nt = 0;
    const char* p = line;
    const char* end = line + len;
    for (;;) {
        const char* s = p;
        while (p < end && *p != ',') ++p;
        const char* e = p;
        while (s < e && is_ws(*s)) ++s;
        while (e > s && is_ws(e[-1])) --e;
        if (nt < 6) {
            tok[nt] = s;
            tlen[nt] = static_cast<size_t>(e - s);
        }
        ++nt;
        if (p >= end) break;
        ++p; // skip ','
    }
    if (nt != 6) return false;
    float v[5];
    for (int i = 0; i < 5; ++i) {
        if (!tok_float(tok[i], tlen[i], v[i])) return false;
    }
    uint32_t rgb = 0;
    if (!tok_hex(tok[5], tlen[5], rgb)) return false;
    out.ax = v[0];
    out.ay = v[1];
    out.bx = v[2];
    out.by = v[3];
    out.width = v[4];
    out.rgb = rgb;
    return true;
}

bool parse_segments(const std::string& text, std::vector<Seg>& out) {
    size_t pos = 0;
    while (pos <= text.size()) {
        size_t nl = text.find('\n', pos);
        if (nl == std::string::npos) nl = text.size();
        const char* line = text.data() + pos;
        size_t len = nl - pos;
        // skip blank / whitespace-only lines
        size_t a = 0;
        while (a < len && is_ws(line[a])) ++a;
        size_t b = len;
        while (b > a && is_ws(line[b - 1])) --b;
        if (b > a) {
            if (out.size() >= MAX_SEGMENTS) return false;
            Seg s;
            if (!parse_line(line + a, b - a, s)) return false;
            out.push_back(s);
        }
        if (nl == text.size()) break;
        pos = nl + 1;
    }
    return true;
}

int clamp_coord(float v) {
    if (!std::isfinite(v)) return 0;
    long long r = static_cast<long long>(std::lround(v));
    if (r < COORD_MIN) r = COORD_MIN;
    if (r > COORD_MAX) r = COORD_MAX;
    return static_cast<int>(r);
}

int pen_width(float w) {
    if (!std::isfinite(w)) return PEN_MIN;
    long long r = static_cast<long long>(std::lround(w));
    if (r < PEN_MIN) r = PEN_MIN;
    if (r > PEN_MAX) r = PEN_MAX;
    return static_cast<int>(r);
}

// Draws one segment on `dib` with a round-cap / round-join geometric pen. Zero-length
// segments become a filled round dot of the same diameter.
void draw_segment(MemDib& dib, const Seg& s) {
    const int x0 = clamp_coord(s.ax);
    const int y0 = clamp_coord(s.ay);
    const int x1 = clamp_coord(s.bx);
    const int y1 = clamp_coord(s.by);
    const int pw = pen_width(s.width);
    const COLORREF col = RGB((s.rgb >> 16) & 0xFFu, (s.rgb >> 8) & 0xFFu, s.rgb & 0xFFu);
    if (x0 == x1 && y0 == y1) {
        HBRUSH br = CreateSolidBrush(col);
        if (!br) return;
        HGDIOBJ ob = SelectObject(dib.dc, br);
        HGDIOBJ op = SelectObject(dib.dc, GetStockObject(NULL_PEN));
        const int r = pw / 2;
        Ellipse(dib.dc, x0 - r, y0 - r, x0 - r + pw + 1, y0 - r + pw + 1);
        SelectObject(dib.dc, op);
        SelectObject(dib.dc, ob);
        DeleteObject(br);
        return;
    }
    LOGBRUSH lb{};
    lb.lbStyle = BS_SOLID;
    lb.lbColor = col;
    lb.lbHatch = 0;
    HPEN pen = ExtCreatePen(PS_GEOMETRIC | PS_SOLID | PS_ENDCAP_ROUND | PS_JOIN_ROUND,
                            static_cast<DWORD>(pw), &lb, 0, nullptr);
    if (!pen) return;
    HGDIOBJ oldPen = SelectObject(dib.dc, pen);
    MoveToEx(dib.dc, x0, y0, nullptr);
    LineTo(dib.dc, x1, y1);
    SelectObject(dib.dc, oldPen);
    DeleteObject(pen);
}

// Decodes `src`, draws `segs` on the DIB, re-encodes to "<dst>.tmp" and moves it to `dst`.
// replace_dst = true: overwrite `dst` atomically (the original in-place tb_shot_burn_png).
// replace_dst = false: refuse an existing `dst` (-8) and move WITHOUT MOVEFILE_REPLACE_EXISTING.
// All COM objects live inside this function and are released before it returns, so the temp
// file handle is closed before MoveFileExW.
int32_t burn_png_file(const std::wstring& src, const std::wstring& dst, const std::vector<Seg>& segs,
                      bool replace_dst) {
    if (!replace_dst && path_exists_w(dst)) return E_EXISTS;
    Com<IWICImagingFactory> fac;
    HRESULT hr = CoCreateInstance(CLSID_WICImagingFactory2, nullptr, CLSCTX_INPROC_SERVER,
                                  IID_PPV_ARGS(fac.put()));
    if (FAILED(hr)) hr = CoCreateInstance(CLSID_WICImagingFactory, nullptr, CLSCTX_INPROC_SERVER,
                                          IID_PPV_ARGS(fac.put()));
    if (FAILED(hr) || !fac) return E_DECODE;

    std::vector<uint8_t> file;
    if (!read_file(src, file)) return E_IO;

    UINT w = 0;
    UINT h = 0;
    uint32_t rc = 0;
    std::wstring tmp = dst + L".tmp";
    {
        Com<IWICStream> inStream;
        Com<IWICBitmapDecoder> dec;
        Com<IWICBitmapFrameDecode> frame;
        Com<IWICFormatConverter> conv;
        hr = fac->CreateStream(inStream.put());
        if (SUCCEEDED(hr)) {
            hr = inStream->InitializeFromMemory(file.data(), static_cast<DWORD>(file.size()));
        }
        if (SUCCEEDED(hr)) {
            hr = fac->CreateDecoderFromStream(inStream.get(), nullptr, WICDecodeMetadataCacheOnDemand,
                                              dec.put());
        }
        if (SUCCEEDED(hr)) hr = dec->GetFrame(0, frame.put());
        if (SUCCEEDED(hr)) hr = frame->GetSize(&w, &h);
        if (SUCCEEDED(hr) && (w == 0 || h == 0 || w > MAX_DIM || h > MAX_DIM ||
                              static_cast<uint64_t>(w) * h > MAX_PIXELS)) {
            hr = E_FAIL;
        }
        if (SUCCEEDED(hr)) hr = fac->CreateFormatConverter(conv.put());
        if (SUCCEEDED(hr)) {
            hr = conv->Initialize(frame.get(), GUID_WICPixelFormat32bppBGRA, WICBitmapDitherTypeNone,
                                  nullptr, 0.0, WICBitmapPaletteTypeCustom);
        }
        if (FAILED(hr) || !conv) return E_DECODE;

        MemDib dib;
        if (!dib.create(w, h)) return E_DECODE;
        const UINT stride = w * 4u;
        hr = conv->CopyPixels(nullptr, stride, stride * h, static_cast<BYTE*>(dib.bits));
        if (FAILED(hr)) return E_DECODE;

        for (const Seg& s : segs) draw_segment(dib, s);
        GdiFlush();

        // Screenshots are opaque: GDI resets the unused 4th byte while drawing, so force
        // every alpha byte to 255 before handing the buffer back to WIC.
        BYTE* px = static_cast<BYTE*>(dib.bits);
        const size_t npix = static_cast<size_t>(w) * static_cast<size_t>(h);
        for (size_t i = 0; i < npix; ++i) px[i * 4u + 3u] = 255;

        Com<IWICBitmap> bmp;
        hr = fac->CreateBitmapFromMemory(w, h, GUID_WICPixelFormat32bppBGRA, stride, stride * h, px,
                                         bmp.put());
        if (SUCCEEDED(hr) && bmp) {
            Com<IWICStream> outStream;
            Com<IWICBitmapEncoder> enc;
            Com<IWICBitmapFrameEncode> outFrame;
            Com<IPropertyBag2> props;
            hr = fac->CreateStream(outStream.put());
            if (SUCCEEDED(hr)) hr = outStream->InitializeFromFilename(tmp.c_str(), GENERIC_WRITE);
            if (SUCCEEDED(hr)) hr = fac->CreateEncoder(GUID_ContainerFormatPng, nullptr, enc.put());
            if (SUCCEEDED(hr)) hr = enc->Initialize(outStream.get(), WICBitmapEncoderNoCache);
            if (SUCCEEDED(hr)) hr = enc->CreateNewFrame(outFrame.put(), props.put());
            if (SUCCEEDED(hr)) hr = outFrame->Initialize(props.get());
            if (SUCCEEDED(hr)) hr = outFrame->SetSize(w, h);
            WICPixelFormatGUID fmt = GUID_WICPixelFormat32bppBGRA;
            if (SUCCEEDED(hr)) hr = outFrame->SetPixelFormat(&fmt);
            if (SUCCEEDED(hr)) hr = outFrame->WriteSource(bmp.get(), nullptr);
            if (SUCCEEDED(hr)) hr = outFrame->Commit();
            if (SUCCEEDED(hr)) hr = enc->Commit();
        } else {
            hr = E_FAIL;
        }
        rc = SUCCEEDED(hr) ? 0u : static_cast<uint32_t>(E_ENCODE);
    }
    if (rc != 0) {
        DeleteFileW(tmp.c_str());
        return static_cast<int32_t>(rc);
    }
    const DWORD flags = replace_dst ? (MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)
                                    : MOVEFILE_WRITE_THROUGH;
    if (!MoveFileExW(tmp.c_str(), dst.c_str(), flags)) {
        const bool dst_now_exists = !replace_dst && path_exists_w(dst);
        DeleteFileW(tmp.c_str());
        return dst_now_exists ? E_EXISTS : E_REPLACE;
    }
    return static_cast<int32_t>(segs.size());
}

} // namespace

extern "C" {

__declspec(dllexport) int32_t tb_shot_burn_png(uint64_t path_addr, uint64_t path_len,
                                               uint64_t data_addr, uint64_t data_len) {
    try {
        if (path_addr == 0 || path_len == 0 || path_len > MAX_PATH_BYTES) return E_ARG;
        if (data_len > MAX_DATA_BYTES || (data_len > 0 && data_addr == 0)) return E_ARG;

        std::string text;
        if (data_len > 0) {
            text.assign(reinterpret_cast<const char*>(data_addr), static_cast<size_t>(data_len));
        }
        std::vector<Seg> segs;
        if (!parse_segments(text, segs)) return E_PARSE;
        if (segs.empty()) return 0; // nothing to draw: leave the PNG untouched

        std::wstring wpath;
        if (!utf8_to_wide(reinterpret_cast<const uint8_t*>(path_addr), static_cast<size_t>(path_len),
                          wpath)) {
            return E_ARG;
        }
        ComInit com;
        return burn_png_file(wpath, wpath, segs, true);
    } catch (...) {
        return E_ARG; // never let an exception cross the C ABI
    }
}

// Burns `data` segments from `src` PNG into a NEW file `dst` without modifying `src`.
// Refuses (and never reads/writes the PNG) when normalized absolute paths are equal (-7) or
// when `dst` already exists (-8). Temp file is "<dst>.tmp", moved without REPLACE_EXISTING.
__declspec(dllexport) int32_t tb_shot_burn_copy_png(uint64_t src_addr, uint64_t src_len,
                                                    uint64_t dst_addr, uint64_t dst_len,
                                                    uint64_t data_addr, uint64_t data_len) {
    try {
        if (src_addr == 0 || src_len == 0 || src_len > MAX_PATH_BYTES) return E_ARG;
        if (dst_addr == 0 || dst_len == 0 || dst_len > MAX_PATH_BYTES) return E_ARG;
        if (data_len > MAX_DATA_BYTES || (data_len > 0 && data_addr == 0)) return E_ARG;

        std::wstring wsrc;
        std::wstring wdst;
        if (!utf8_to_wide(reinterpret_cast<const uint8_t*>(src_addr), static_cast<size_t>(src_len),
                          wsrc)) {
            return E_ARG;
        }
        if (!utf8_to_wide(reinterpret_cast<const uint8_t*>(dst_addr), static_cast<size_t>(dst_len),
                          wdst)) {
            return E_ARG;
        }
        std::wstring nsrc;
        std::wstring ndst;
        if (!normalize_abs(wsrc, nsrc) || !normalize_abs(wdst, ndst)) return E_ARG;
        if (same_path(nsrc, ndst)) return E_SAME; // never touch src when dst == src
        if (path_exists_w(ndst)) return E_EXISTS; // never overwrite an existing file

        std::string text;
        if (data_len > 0) {
            text.assign(reinterpret_cast<const char*>(data_addr), static_cast<size_t>(data_len));
        }
        std::vector<Seg> segs;
        if (!parse_segments(text, segs)) return E_PARSE;
        if (segs.empty()) return 0; // nothing to draw: leave src untouched, create no dst

        ComInit com;
        return burn_png_file(nsrc, ndst, segs, false);
    } catch (...) {
        return E_ARG; // never let an exception cross the C ABI
    }
}

} // extern "C"
