// PRD-ID: E-01 — extra drawing primitives (ring gauge arcs) for Smooth-parity bar infographics.
// Self-contained TU: talks to the host through the tbhost namespace in native.h so it never
// touches the shared drawing code in win/content.cpp.
#include "native.h"

#include <d2d1.h>
#include <cmath>

namespace {

struct Surf {
    ID2D1DeviceContext* dc = nullptr;
    ID2D1SolidColorBrush* brush = nullptr;
    float ox = 0.0f, oy = 0.0f, s = 1.0f;
    float lx = 0.0f, ly = 0.0f;

    Surf(float refx, float refy) {
        s = tbhost::scale();
        int surface = tbhost::surface_at(refx, refy);
        if (surface < 0) return;
        const TbSurfSpec* spec = tbhost::surface_spec(surface);
        if (!spec) return;
        lx = spec->x;
        ly = spec->y;
        dc = tbhost::draw_context_for(surface);
        if (!dc) return;
        brush = tbhost::draw_brush_for(surface);
        tbhost::draw_origin(surface, ox, oy);
    }
    float x(float wx) const { return ox + (wx - lx) * s; }
    float y(float wy) const { return oy + (wy - ly) * s; }
};

} // namespace

extern "C" {

// Ring gauge arc: angles in degrees, 0 = 12 o'clock, clockwise. Rounded caps.
__declspec(dllexport) void tb_draw_arc(float cx, float cy, float r, float a0, float a1, float thickness, uint32_t argb) {
    if (r <= 0.5f || thickness <= 0.2f || (argb >> 24) == 0) return;
    if (a1 <= a0) return;
    Surf m(cx, cy);
    if (!m.dc || !m.brush) return;
    const float al = ((argb >> 24) & 0xFF) / 255.0f;
    const float rd = ((argb >> 16) & 0xFF) / 255.0f;
    const float gr = ((argb >> 8) & 0xFF) / 255.0f;
    const float bl = (argb & 0xFF) / 255.0f;
    m.brush->SetColor(D2D1::ColorF(rd, gr, bl, al));

    const float k = 0.01745329252f;
    const float rp = r * m.s;
    const float cxp = m.x(cx);
    const float cyp = m.y(cy);
    auto px = [&](float deg) { return cxp + rp * std::sin(deg * k); };
    auto py = [&](float deg) { return cyp - rp * std::cos(deg * k); };

    ID2D1Factory* factory = nullptr;
    ID2D1PathGeometry* geo = nullptr;
    ID2D1GeometrySink* sink = nullptr;
    m.dc->GetFactory(&factory);
    if (!factory) return;
    const HRESULT phr = factory->CreatePathGeometry(&geo);
    if (FAILED(phr) || !geo) {
        factory->Release();
        return;
    }
    if (FAILED(geo->Open(&sink)) || !sink) {
        geo->Release();
        factory->Release();
        return;
    }
    sink->BeginFigure(D2D1::Point2F(px(a0), py(a0)), D2D1_FIGURE_BEGIN_FILLED);
    const float sweep = a1 - a0;
    if (sweep >= 359.5f) {
        const float mid = a0 + 180.0f;
        sink->AddArc(D2D1::ArcSegment(D2D1::Point2F(px(mid), py(mid)), D2D1::SizeF(rp, rp), 0.0f,
                                      D2D1_SWEEP_DIRECTION_CLOCKWISE, D2D1_ARC_SIZE_LARGE));
        sink->AddArc(D2D1::ArcSegment(D2D1::Point2F(px(a0), py(a0)), D2D1::SizeF(rp, rp), 0.0f,
                                      D2D1_SWEEP_DIRECTION_CLOCKWISE, D2D1_ARC_SIZE_LARGE));
    } else {
        sink->AddArc(D2D1::ArcSegment(D2D1::Point2F(px(a1), py(a1)), D2D1::SizeF(rp, rp), 0.0f,
                                      D2D1_SWEEP_DIRECTION_CLOCKWISE,
                                      sweep > 180.0f ? D2D1_ARC_SIZE_LARGE : D2D1_ARC_SIZE_SMALL));
    }
    sink->EndFigure(D2D1_FIGURE_END_OPEN);
    sink->Close();
    sink->Release();

    D2D1_STROKE_STYLE_PROPERTIES sp(D2D1_CAP_STYLE_ROUND, D2D1_CAP_STYLE_ROUND, D2D1_CAP_STYLE_ROUND, D2D1_LINE_JOIN_ROUND);
    ID2D1StrokeStyle* ss = nullptr;
    if (SUCCEEDED(factory->CreateStrokeStyle(&sp, nullptr, 0, &ss)) && ss) {
        m.dc->DrawGeometry(geo, m.brush, thickness * m.s, ss);
        ss->Release();
    } else {
        m.dc->DrawGeometry(geo, m.brush, thickness * m.s, nullptr);
    }
    factory->Release();
    geo->Release();
}

} // extern "C"
