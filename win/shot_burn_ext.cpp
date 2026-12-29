// PRD-ID: E-04
// Extended PNG annotation burn-in for the screenshot editor (standalone C++20 TU, plain C ABI).
// Symbols are prefixed tb_shot_burnx_ so they never collide with win/shot_burn.cpp.
//
// tb_shot_burnx_png(src, src_len, dst, dst_len, data, data_len):
//   1. src/dst are UTF-8 paths passed as (ptr_addr, byte_len); both are converted with
//      MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS), normalized with GetFullPathNameW
//      and compared case-insensitively with CompareStringOrdinal.
//        * SAME normalized path  -> -7 (src is never opened for writing, nothing changes)
//        * dst already exists    -> -8 (this bridge NEVER overwrites any existing file)
//      SAFETY CONTRACT: the destination must be a BRAND-NEW file name chosen by the host
//      (e.g. Tidebar_YYYYMMDD_HHMMSS_mmm_<rand>.png or an annotated-variant suffix). The only
//      write to `dst` is MoveFileExW(tmp, dst, MOVEFILE_WRITE_THROUGH) WITHOUT REPLACE_EXISTING,
//      so even a race that creates dst after the pre-check fails with -6 and leaves the
//      existing file untouched. The original `src` is only ever read.
//   2. decodes src with WIC into a 32bpp BGRA top-down DIB section (same flow as shot_burn.cpp);
//   3. draws every line of `data` (UTF-8 text, LF or CRLF, blank lines skipped):
//        L,x0,y0,x1,y1,w,RRGGBB    segment, round-cap pen (zero length = round dot)
//        R,x0,y0,x1,y1,w,RRGGBB    hollow rectangle outline (normalized, 4 round-cap edges)
//        A,x0,y0,x1,y1,w,RRGGBB    arrow: shaft + two 25-degree head wings, same geometry
//                                  as tidebar.shot_annotate_ext.arrow_wings
//        M,x,y,w,h                 mosaic: rectangular area averaged in 8x8 px blocks
//                                  (block clamped to the region), written straight into the
//                                  DIB pixel buffer; clamped to the image, empty skipped
//        T,x,y,size,RRGGBB,<text>  text: <text> is ALL remaining bytes after the 5th comma
//                                  (commas, spaces and CJK survive); GDI TextOutW on the DIB
//                                  memory DC, transparent background, CreateFontW height = -size
//      All lines are parsed and validated first; any malformed line returns -4 and no output
//      file is created. All GDI objects (pens, brushes, fonts) are deleted on every path.
//   4. encodes the DIB as PNG through WIC into "<dst>.tmp.<pid>" (fails with -5 if that tmp
//      already exists), then MoveFileExW(tmp, dst, MOVEFILE_WRITE_THROUGH) (no replace), and
//      deletes the tmp on any failure.
//
// Returns the number of parsed operations drawn (>= 0; empty data returns 0 and creates no
// dst), or a negative error code:
//   -1 bad arguments, -2 src missing/unreadable/too large, -3 PNG decode failed,
//   -4 annotation text malformed, -5 PNG encode / temp write failed, -6 move failed,
//   -7 dst resolves to the same path as src, -8 dst already exists.
//
// Self-contained TU (does not include native.h) using only windowscodecs, gdi32, ole32.
// Local GUID copies avoid any uuid.lib dependency (same pattern as win/clipboard.cpp).

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif

#include <windows.h>
#include <objbase.h>
#include <wincodec.h>

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <string>
#include <utility>
#include <vector>

namespace {

constexpr int32_t E_ARG = -1;
constexpr int32_t E_IO = -2;
constexpr int32_t E_DECODE = -3;
constexpr int32_t E_PARSE = -4;
constexpr int32_t E_ENCODE = -5;
constexpr int32_t E_MOVE = -6;
constexpr int32_t E_SAME = -7;
constexpr int32_t E_EXISTS = -8;

constexpr uint64_t MAX_PATH_BYTES = 32767;
constexpr uint64_t MAX_DATA_BYTES = 8u * 1024u * 1024u;
constexpr uint64_t MAX_FILE_BYTES = 64u * 1024u * 1024u;
constexpr size_t MAX_OPS = 4096;
constexpr uint64_t MAX_PIXELS = 32u * 1024u * 1024u;
constexpr UINT MAX_DIM = 16384;
constexpr int PEN_MIN = 1;
constexpr int PEN_MAX = 255;
constexpr int COORD_MIN = -32768;
constexpr int COORD_MAX = 32767;
constexpr int FONT_MIN = 4;
constexpr int FONT_MAX = 512;
constexpr int MOSAIC_BLOCK = 8;

// Local GUID copies (values from wincodec.h) keep the TU free of uuid.lib symbol lookups.
const GUID kClsidWicImagingFactory2 = {0x317d06e8, 0x5f24, 0x433d, {0xbd, 0xf7, 0x79, 0xce, 0x68, 0xd8, 0xab, 0xc2}};
const GUID kIidWicImagingFactory = {0xec5ec8a9, 0xc395, 0x4314, {0x9c, 0x77, 0x54, 0xd7, 0xa9, 0x35, 0xff, 0x70}};
const GUID kGuidContainerFormatPng = {0x1b7cfaf4, 0x713f, 0x473c, {0xbb, 0xcd, 0x61, 0x37, 0x42, 0x5f, 0xae, 0xaf}};
// WIC pixel format GUIDs share the base below and differ in Data4[7]:
// 24bppBGR 0x0c, 24bppRGB 0x0d, 32bppBGR 0x0e, 32bppBGRA 0x0f.
const GUID kWicFormatsBase = {0x6fddc324, 0x4e03, 0x4bfe, {0xb1, 0x85, 0x3d, 0x77, 0x76, 0x8d, 0xc9, 0x00}};

GUID wic_format(uint8_t last) {
    GUID g = kWicFormatsBase;
    g.Data4[7] = last;
    return g;
}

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

enum Kind { K_LINE = 0, K_RECT = 1, K_ARROW = 2, K_MOSAIC = 3, K_TEXT = 4 };

struct XOp {
    int kind = K_LINE;
    float ax = 0.0f;
    float ay = 0.0f;
    float bx = 0.0f;
    float by = 0.0f;
    float width = 1.0f;
    uint32_t rgb = 0;
    float tx = 0.0f;
    float ty = 0.0f;
    float tsize = 12.0f;
    std::wstring text;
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
    if (!data || len == 0 || len > 0x7FFFFFFFu) return false;
    const int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, reinterpret_cast<const char*>(data),
                                      static_cast<int>(len), nullptr, 0);
    if (n <= 0) return false;
    out.assign(static_cast<size_t>(n), L'\0');
    return MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, reinterpret_cast<const char*>(data),
                               static_cast<int>(len), out.data(), n) == n;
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

std::wstring full_path(const std::wstring& p) {
    const DWORD need = GetFullPathNameW(p.c_str(), 0, nullptr, nullptr);
    if (need == 0) return p;
    std::wstring out(static_cast<size_t>(need), L'\0');
    const DWORD n = GetFullPathNameW(p.c_str(), need, out.data(), nullptr);
    if (n == 0 || n >= need) return p;
    out.resize(static_cast<size_t>(n));
    return out;
}

bool same_path(const std::wstring& a, const std::wstring& b) {
    return CompareStringOrdinal(a.c_str(), -1, b.c_str(), -1, TRUE) == CSTR_EQUAL;
}

bool is_ws(char c) { return c == ' ' || c == '\t' || c == '\r' || c == '\n'; }

// Parses one float token (surrounding whitespace tolerated, whole token consumed, finite).
bool tok_float(const char* s, size_t n, float& out) {
    while (n > 0 && is_ws(*s)) {
        ++s;
        --n;
    }
    while (n > 0 && is_ws(s[n - 1])) --n;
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
    while (n > 0 && is_ws(*s)) {
        ++s;
        --n;
    }
    while (n > 0 && is_ws(s[n - 1])) --n;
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

// Splits `s` into `n` comma-separated fields; `rest_at` receives the byte offset right after
// the comma that follows field n-1 (== len when the line ends there). Returns false when
// fewer than n fields exist. Exact-record callers reject rest_at != len; text uses the rest.
bool split_head(const char* s, size_t len, int n, const char* st[], size_t ln[], size_t& rest_at) {
    size_t p = 0;
    int idx = 0;
    while (idx < n) {
        const size_t a = p;
        while (p < len && s[p] != ',') ++p;
        st[idx] = s + a;
        ln[idx] = p - a;
        ++idx;
        if (p >= len) {
            rest_at = len;
            return idx == n;
        }
        ++p; // skip ','
    }
    rest_at = p;
    return true;
}

bool parse_one(const char* s, size_t len, XOp& op) {
    if (len < 3 || s[1] != ',') return false;
    const char type = s[0];
    const char* p = s + 2;
    const size_t plen = len - 2;
    const char* f[6];
    size_t fl[6];
    size_t rest = 0;
    if (type == 'L' || type == 'R' || type == 'A') {
        if (!split_head(p, plen, 6, f, fl, rest) || rest != plen) return false;
        float v[5];
        for (int i = 0; i < 5; ++i) {
            if (!tok_float(f[i], fl[i], v[i])) return false;
        }
        uint32_t rgb = 0;
        if (!tok_hex(f[5], fl[5], rgb)) return false;
        op.kind = type == 'L' ? K_LINE : (type == 'R' ? K_RECT : K_ARROW);
        op.ax = v[0];
        op.ay = v[1];
        op.bx = v[2];
        op.by = v[3];
        op.width = v[4];
        op.rgb = rgb;
        return true;
    }
    if (type == 'M') {
        if (!split_head(p, plen, 4, f, fl, rest) || rest != plen) return false;
        float v[4];
        for (int i = 0; i < 4; ++i) {
            if (!tok_float(f[i], fl[i], v[i])) return false;
        }
        op.kind = K_MOSAIC;
        op.ax = v[0];
        op.ay = v[1];
        op.bx = v[2]; // width
        op.by = v[3]; // height
        return true;
    }
    if (type == 'T') {
        // T,x,y,size,RRGGBB,<text> — 5 fields before the payload, the payload is the rest.
        if (!split_head(p, plen, 4, f, fl, rest)) return false;
        float v[3];
        for (int i = 0; i < 3; ++i) {
            if (!tok_float(f[i], fl[i], v[i])) return false;
        }
        uint32_t rgb = 0;
        if (!tok_hex(f[3], fl[3], rgb)) return false;
        if (rest >= plen) return false; // empty text payload
        std::wstring w;
        if (!utf8_to_wide(reinterpret_cast<const uint8_t*>(p + rest), plen - rest, w)) return false;
        if (w.empty()) return false;
        op.kind = K_TEXT;
        op.tx = v[0];
        op.ty = v[1];
        op.tsize = v[2];
        op.rgb = rgb;
        op.text = std::move(w);
        return true;
    }
    return false;
}

bool parse_ops(const std::string& text, std::vector<XOp>& out) {
    size_t pos = 0;
    while (pos <= text.size()) {
        size_t nl = text.find('\n', pos);
        if (nl == std::string::npos) nl = text.size();
        const char* line = text.data() + pos;
        size_t len = nl - pos;
        if (len > 0 && line[len - 1] == '\r') --len;
        size_t a = 0;
        while (a < len && is_ws(line[a])) ++a;
        if (a < len) {
            if (out.size() >= MAX_OPS) return false;
            XOp op;
            if (!parse_one(line + a, len - a, op)) return false;
            out.push_back(std::move(op));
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

COLORREF rgb_of(uint32_t rgb) {
    return RGB((rgb >> 16) & 0xFFu, (rgb >> 8) & 0xFFu, rgb & 0xFFu);
}

// Draws one segment on `dib` with a round-cap / round-join geometric pen. Zero-length
// segments become a filled round dot of the same diameter. All GDI objects are released.
void draw_segment(MemDib& dib, float ax, float ay, float bx, float by, float width, uint32_t rgb) {
    const int x0 = clamp_coord(ax);
    const int y0 = clamp_coord(ay);
    const int x1 = clamp_coord(bx);
    const int y1 = clamp_coord(by);
    const int pw = pen_width(width);
    const COLORREF col = rgb_of(rgb);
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

void draw_rect_op(MemDib& dib, const XOp& op) {
    const float x0 = std::min(op.ax, op.bx);
    const float x1 = std::max(op.ax, op.bx);
    const float y0 = std::min(op.ay, op.by);
    const float y1 = std::max(op.ay, op.by);
    draw_segment(dib, x0, y0, x1, y0, op.width, op.rgb);
    draw_segment(dib, x1, y0, x1, y1, op.width, op.rgb);
    draw_segment(dib, x1, y1, x0, y1, op.width, op.rgb);
    draw_segment(dib, x0, y1, x0, y0, op.width, op.rgb);
}

// Arrow head geometry, identical to tidebar.shot_annotate_ext.arrow_wings:
// head length = clamp(8 + width * 1.6, max 28), wings open 25 degrees off the shaft.
void draw_arrow_op(MemDib& dib, const XOp& op) {
    draw_segment(dib, op.ax, op.ay, op.bx, op.by, op.width, op.rgb);
    const float dx = op.ax - op.bx;
    const float dy = op.ay - op.by;
    const float len = std::sqrt(dx * dx + dy * dy);
    if (!(len > 0.0001f)) return;
    const float ux = dx / len;
    const float uy = dy / len;
    float w = op.width;
    if (!std::isfinite(w) || w < 1.0f) w = 1.0f;
    if (w > 32.0f) w = 32.0f;
    float hl = 8.0f + w * 1.6f;
    if (hl > 28.0f) hl = 28.0f;
    const float px = -uy;
    const float py = ux;
    const float c = 0.9063f; // cos 25 deg
    const float s = 0.4226f; // sin 25 deg
    const float w1x = op.bx + hl * (ux * c + px * s);
    const float w1y = op.by + hl * (uy * c + py * s);
    const float w2x = op.bx + hl * (ux * c - px * s);
    const float w2y = op.by + hl * (uy * c - py * s);
    draw_segment(dib, op.bx, op.by, w1x, w1y, op.width, op.rgb);
    draw_segment(dib, op.bx, op.by, w2x, w2y, op.width, op.rgb);
}

// Pixelates the clamped rectangle directly in the DIB buffer: each block (up to 8x8 px,
// clamped to the region size) is filled with the average BGRA colour of its pixels.
// Must not run while GDI has pending drawing: the caller calls GdiFlush first.
void apply_mosaic(MemDib& dib, float fx, float fy, float fw, float fh) {
    if (!std::isfinite(fx) || !std::isfinite(fy) || !std::isfinite(fw) || !std::isfinite(fh)) return;
    const int iw = static_cast<int>(dib.w);
    const int ih = static_cast<int>(dib.h);
    const long long rx0 = static_cast<long long>(std::lround(std::min(fx, fx + fw)));
    const long long rx1 = static_cast<long long>(std::lround(std::max(fx, fx + fw)));
    const long long ry0 = static_cast<long long>(std::lround(std::min(fy, fy + fh)));
    const long long ry1 = static_cast<long long>(std::lround(std::max(fy, fy + fh)));
    const int x0 = static_cast<int>(std::max<long long>(0, std::min<long long>(rx0, iw)));
    const int x1 = static_cast<int>(std::max<long long>(0, std::min<long long>(rx1, iw)));
    const int y0 = static_cast<int>(std::max<long long>(0, std::min<long long>(ry0, ih)));
    const int y1 = static_cast<int>(std::max<long long>(0, std::min<long long>(ry1, ih)));
    const int rw = x1 - x0;
    const int rh = y1 - y0;
    if (rw <= 0 || rh <= 0) return; // empty region: skipped
    int block = MOSAIC_BLOCK;
    if (rw < block) block = rw;
    if (rh < block) block = rh;
    if (block < 1) return;
    BYTE* px = static_cast<BYTE*>(dib.bits);
    for (int by = y0; by < y1; by += block) {
        const int ey = std::min(by + block, y1);
        for (int bx = x0; bx < x1; bx += block) {
            const int ex = std::min(bx + block, x1);
            uint64_t sb = 0, sg = 0, sr = 0, sa = 0;
            uint64_t cnt = 0;
            for (int y = by; y < ey; ++y) {
                const BYTE* row = px + static_cast<size_t>(y) * static_cast<size_t>(iw) * 4u;
                for (int x = bx; x < ex; ++x) {
                    const BYTE* q = row + static_cast<size_t>(x) * 4u;
                    sb += q[0];
                    sg += q[1];
                    sr += q[2];
                    sa += q[3];
                    ++cnt;
                }
            }
            if (cnt == 0) continue;
            const BYTE ab = static_cast<BYTE>(sb / cnt);
            const BYTE ag = static_cast<BYTE>(sg / cnt);
            const BYTE ar = static_cast<BYTE>(sr / cnt);
            const BYTE aa = static_cast<BYTE>(sa / cnt);
            for (int y = by; y < ey; ++y) {
                BYTE* row = px + static_cast<size_t>(y) * static_cast<size_t>(iw) * 4u;
                for (int x = bx; x < ex; ++x) {
                    BYTE* q = row + static_cast<size_t>(x) * 4u;
                    q[0] = ab;
                    q[1] = ag;
                    q[2] = ar;
                    q[3] = aa;
                }
            }
        }
    }
}

// Draws one text op with GDI on the DIB memory DC (transparent background, antialiased,
// pixel height = -size). The font is deleted right after the call (zero GDI leak).
void draw_text_op(MemDib& dib, const XOp& op) {
    int h = 12;
    if (std::isfinite(op.tsize)) h = static_cast<int>(std::lround(op.tsize));
    if (h < FONT_MIN) h = FONT_MIN;
    if (h > FONT_MAX) h = FONT_MAX;
    const int x = clamp_coord(op.tx);
    const int y = clamp_coord(op.ty);
    if (op.text.empty()) return;
    HFONT font = CreateFontW(-h, 0, 0, 0, FW_SEMIBOLD, FALSE, FALSE, FALSE, DEFAULT_CHARSET,
                             OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS, ANTIALIASED_QUALITY,
                             DEFAULT_PITCH | FF_SWISS, L"Microsoft YaHei UI");
    if (!font) {
        font = CreateFontW(-h, 0, 0, 0, FW_NORMAL, FALSE, FALSE, FALSE, DEFAULT_CHARSET,
                           OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS, ANTIALIASED_QUALITY,
                           DEFAULT_PITCH | FF_SWISS, L"Segoe UI");
    }
    if (!font) return;
    HGDIOBJ oldFont = SelectObject(dib.dc, font);
    const int oldMode = SetBkMode(dib.dc, TRANSPARENT);
    const COLORREF oldColor = SetTextColor(dib.dc, rgb_of(op.rgb));
    TextOutW(dib.dc, x, y, op.text.c_str(), static_cast<int>(op.text.size()));
    SetTextColor(dib.dc, oldColor);
    SetBkMode(dib.dc, oldMode);
    SelectObject(dib.dc, oldFont);
    DeleteObject(font);
}

// Decodes `src_w`, draws every op in order on a DIB, encodes to "<dst_w>.tmp.<pid>" and moves
// it to `dst_w` WITHOUT replacing an existing file. All COM objects are released before the
// move so the temp stream handle is closed.
int32_t burn_to_new_file(const std::wstring& src_w, const std::wstring& dst_w, const std::vector<XOp>& ops) {
    Com<IWICImagingFactory> fac;
    HRESULT hr = CoCreateInstance(kClsidWicImagingFactory2, nullptr, CLSCTX_INPROC_SERVER,
                                  kIidWicImagingFactory, reinterpret_cast<void**>(fac.put()));
    if (FAILED(hr) || !fac) return E_DECODE;

    std::vector<uint8_t> file;
    if (!read_file(src_w, file)) return E_IO;

    UINT w = 0;
    UINT h = 0;
    int32_t rc = 0;
    wchar_t suffix[48];
    wsprintfW(suffix, L".tmp.%lu", static_cast<unsigned long>(GetCurrentProcessId()));
    const std::wstring tmp = dst_w + suffix;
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
        const GUID fmt32 = wic_format(0x0f); // GUID_WICPixelFormat32bppBGRA
        if (SUCCEEDED(hr)) hr = fac->CreateFormatConverter(conv.put());
        if (SUCCEEDED(hr)) {
            hr = conv->Initialize(frame.get(), fmt32, WICBitmapDitherTypeNone, nullptr, 0.0,
                                  WICBitmapPaletteTypeCustom);
        }
        if (FAILED(hr) || !conv) return E_DECODE;

        MemDib dib;
        if (!dib.create(w, h)) return E_DECODE;
        const UINT stride = w * 4u;
        hr = conv->CopyPixels(nullptr, stride, stride * h, static_cast<BYTE*>(dib.bits));
        if (FAILED(hr)) return E_DECODE;

        // Draw in document order; mosaic edits the DIB bytes directly, so flush GDI around it.
        for (const XOp& op : ops) {
            if (op.kind == K_LINE) {
                draw_segment(dib, op.ax, op.ay, op.bx, op.by, op.width, op.rgb);
            } else if (op.kind == K_RECT) {
                draw_rect_op(dib, op);
            } else if (op.kind == K_ARROW) {
                draw_arrow_op(dib, op);
            } else if (op.kind == K_MOSAIC) {
                GdiFlush();
                apply_mosaic(dib, op.ax, op.ay, op.bx, op.by);
                GdiFlush();
            } else if (op.kind == K_TEXT) {
                draw_text_op(dib, op);
            }
        }
        GdiFlush();

        // Screenshots are opaque: GDI resets the unused 4th byte while drawing, so force
        // every alpha byte to 255 before handing the buffer back to WIC.
        BYTE* px = static_cast<BYTE*>(dib.bits);
        const size_t npix = static_cast<size_t>(w) * static_cast<size_t>(h);
        for (size_t i = 0; i < npix; ++i) px[i * 4u + 3u] = 255;

        Com<IWICBitmap> bmp;
        hr = fac->CreateBitmapFromMemory(w, h, fmt32, stride, stride * h, px, bmp.put());
        if (SUCCEEDED(hr) && bmp) {
            Com<IWICStream> outStream;
            Com<IWICBitmapEncoder> enc;
            Com<IWICBitmapFrameEncode> outFrame;
            Com<IPropertyBag2> props;
            hr = fac->CreateStream(outStream.put());
            if (SUCCEEDED(hr)) hr = outStream->InitializeFromFilename(tmp.c_str(), GENERIC_WRITE);
            if (SUCCEEDED(hr)) hr = fac->CreateEncoder(kGuidContainerFormatPng, nullptr, enc.put());
            if (SUCCEEDED(hr)) hr = enc->Initialize(outStream.get(), WICBitmapEncoderNoCache);
            if (SUCCEEDED(hr)) hr = enc->CreateNewFrame(outFrame.put(), props.put());
            if (SUCCEEDED(hr)) hr = outFrame->Initialize(props.get());
            if (SUCCEEDED(hr)) hr = outFrame->SetSize(w, h);
            GUID outFmt = fmt32;
            if (SUCCEEDED(hr)) hr = outFrame->SetPixelFormat(&outFmt);
            if (SUCCEEDED(hr)) hr = outFrame->WriteSource(bmp.get(), nullptr);
            if (SUCCEEDED(hr)) hr = outFrame->Commit();
            if (SUCCEEDED(hr)) hr = enc->Commit();
        } else {
            hr = E_FAIL;
        }
        rc = SUCCEEDED(hr) ? static_cast<int32_t>(ops.size()) : E_ENCODE;
    }
    if (rc < 0) {
        DeleteFileW(tmp.c_str());
        return rc;
    }
    // Never REPLACE_EXISTING: a file appearing at dst after the pre-check fails the move.
    if (!MoveFileExW(tmp.c_str(), dst_w.c_str(), MOVEFILE_WRITE_THROUGH)) {
        DeleteFileW(tmp.c_str());
        return E_MOVE;
    }
    return rc;
}

} // namespace

extern "C" {

__declspec(dllexport) int32_t tb_shot_burnx_png(uint64_t src_addr, uint64_t src_len,
                                                uint64_t dst_addr, uint64_t dst_len,
                                                uint64_t data_addr, uint64_t data_len) {
    try {
        if (src_addr == 0 || src_len == 0 || dst_addr == 0 || dst_len == 0) return E_ARG;
        if (src_len > MAX_PATH_BYTES || dst_len > MAX_PATH_BYTES) return E_ARG;
        if (data_len > MAX_DATA_BYTES || (data_len > 0 && data_addr == 0)) return E_ARG;

        std::wstring wsrc;
        std::wstring wdst;
        if (!utf8_to_wide(reinterpret_cast<const uint8_t*>(src_addr), static_cast<size_t>(src_len), wsrc)) {
            return E_ARG;
        }
        if (!utf8_to_wide(reinterpret_cast<const uint8_t*>(dst_addr), static_cast<size_t>(dst_len), wdst)) {
            return E_ARG;
        }
        const std::wstring fsrc = full_path(wsrc);
        const std::wstring fdst = full_path(wdst);
        // Safety: never let the destination alias the source, and never touch an existing file.
        if (same_path(fsrc, fdst)) return E_SAME;
        if (GetFileAttributesW(fdst.c_str()) != INVALID_FILE_ATTRIBUTES) return E_EXISTS;

        std::string text;
        if (data_len > 0) {
            text.assign(reinterpret_cast<const char*>(data_addr), static_cast<size_t>(data_len));
        }
        std::vector<XOp> ops;
        if (!parse_ops(text, ops)) return E_PARSE;
        if (ops.empty()) return 0; // nothing to draw: do not create dst

        // Refuse to encode over a stale temp file left by a crashed process with the same pid.
        wchar_t suffix[48];
        wsprintfW(suffix, L".tmp.%lu", static_cast<unsigned long>(GetCurrentProcessId()));
        if (GetFileAttributesW((fdst + suffix).c_str()) != INVALID_FILE_ATTRIBUTES) return E_ENCODE;

        ComInit com;
        return burn_to_new_file(fsrc, fdst, ops);
    } catch (...) {
        return E_ARG; // never let an exception cross the C ABI
    }
}

} // extern "C"
