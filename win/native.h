#pragma once
// PRD-ID: A-01

// Internal shared C++ contracts between win/*.cpp translation units.
// Pure Win32 / Direct2D headers only — C++/WinRT headers stay isolated in comp_host.cpp.
// All geometry constants are logical DIPs and must mirror src/layout.blood.

#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <d2d1_3.h>
#include <d2d1helper.h>
#include <dwrite.h>

#include <cstddef>
#include <cstdint>
#include <string>

constexpr float TB_BAR_H_DIP = 104.0f;
constexpr float TB_CAP_Y = 18.0f;
constexpr float TB_CAP_H = 68.0f;
constexpr float TB_CAP_R = 34.0f;
constexpr float TB_APP_CAP_X = 24.0f;
constexpr float TB_CLOCK_CAP_W = 102.0f;
constexpr int TB_MAX_GROUPS = 14;

namespace tbhost {

HWND hwnd();
float scale();
int dpi();
float app_w_dip();
float clock_x_dip();
float bar_w_dip();
bool is_open_flag();
void set_open_flag(bool v);
void push_event(int32_t kind, float x, float y, int32_t wheel);

// Lifecycle helpers owned by comp_host.cpp.
void reposition_window();
void rebuild_island_layout(bool animate);
void apply_palette(uint32_t t0, uint32_t t1, uint32_t r0, uint32_t r1, float sat, int dark);
void set_hover_state(int apps_hover, int clock_hover);

// Content drawing session (implemented in comp_host.cpp, driven from content.cpp).
bool draw_session_begin();
ID2D1DeviceContext* draw_context_for(int island); // 0 = apps capsule, 1 = clock capsule
ID2D1SolidColorBrush* draw_brush_for(int island);
void draw_origin(int island, float& ox, float& oy);
void draw_session_end();

} // namespace tbhost

namespace tbenum {

int refresh();
int epoch();
int flags(int index);
int action(int index, int action);
HICON icon(int index);
int group_count();
void set_middle_mode(int mode);
int middle_mode();
void cleanup();

} // namespace tbenum

namespace tbcontent {

void init_resources(ID2D1Factory1* d2d, IDWriteFactory* dw);
void release_resources();

// All geometry arguments are global bar DIPs (matching src/layout.blood).
void draw_island_sheen(int island, float x, float y, float w, float h, float r, uint32_t argb);
void draw_round_rect(float x, float y, float w, float h, float radius, uint32_t argb);
void draw_round_stroke(float x, float y, float w, float h, float radius, float thickness, uint32_t argb);
void draw_circle(float cx, float cy, float r, uint32_t argb);
void draw_win_icon(int index, float cx, float cy, float size);
void draw_text_utf8(const uint8_t* data, size_t len, float x, float y, float w, float h,
                    float size, uint32_t argb, int align);

} // namespace tbcontent
