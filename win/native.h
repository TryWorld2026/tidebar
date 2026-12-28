#pragma once
// PRD-ID: A-01, A-02, A-06, X-02

// Internal shared C++ contracts between win/*.cpp translation units.
// Pure Win32 / Direct2D headers only — C++/WinRT headers stay isolated in comp_host.cpp.
// All geometry arguments are logical DIPs (matching src/layout.blood); the host scales them by DPI.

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

constexpr int TB_MAX_GROUPS = 32;
constexpr int TB_MAX_SURFACES = 16;
constexpr int TB_WP_W = 48;
constexpr int TB_WP_H = 27;

struct TbSurfSpec {
    float x = 0.0f, y = 0.0f, w = 0.0f, h = 0.0f, r = 0.0f;
    bool visible = false;
};

namespace tbhost {

HWND hwnd();
float scale();
int dpi();
bool is_open_flag();
void set_open_flag(bool v);
void push_event(int32_t kind, float x, float y, int32_t wheel);
void push_event_pad(int32_t kind, float x, float y, int32_t wheel, int32_t pad);

// Surface table (logical DIPs) shared between comp_host.cpp and content.cpp.
int surface_at(float x, float y);
const TbSurfSpec* surface_spec(int index);

// Host-side lifecycle helpers owned by comp_host.cpp.
void reposition_window();
void apply_window_region();
void request_region_rebuild();
void rebuild_all_surfaces();

// Content drawing session (implemented in comp_host.cpp, driven from content.cpp).
bool draw_session_begin();
ID2D1DeviceContext* draw_context_for(int surface);
ID2D1SolidColorBrush* draw_brush_for(int surface);
void draw_origin(int surface, float& ox, float& oy);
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
int key_hash(int index);
int pinned(int index);
int set_pin(int index, bool on);
int move(int from, int to);
void cleanup();
int window_count(int index);
HWND window_hwnd(int index, int wi);
int window_action(int index, int wi, int act);
std::wstring window_title(int index, int wi);
// A-05 overflow island: human-readable label for any group (exe basename, AUMID or window title).
std::wstring group_label(int index);
// A-06 quick window arrangements: mode 0 cascade, 1 side-by-side, 2 grid, 3 quadrants.
int arrange(int index, int mode);
// A-06 drag-out: move one group window with the cursor; cancel restores the original rect.
int pull_start(int index, int wi);
int pull_move();
int pull_end(bool cancel);
int show_desktop();
int dock_covered();
int import_taskbar_pins(const std::wstring& dir_override);
void suppress_ghosts();
int hide_group(int index);
int unhide_all();
int hidden_count();
int has_custom_icon(int index);
int pick_icon(int index);
int reset_icon(int index);
int flashing(int index);
void flash_note(HWND h);
void flash_clear(HWND h);
// D-01/B-04 Alt+Tab switcher window list (z-order, visible top-level windows).
int sw_scan();
uint64_t sw_hwnd(int i);
int sw_title_text(int i, uint8_t* out, size_t cap);
HICON sw_icon(int i);
int sw_activate(int i);
int sw_close(int i);
int sw_remove(int i);
// X-07 / D-01: record the pre-switcher foreground HWND and restore it on Esc cancel.
void sw_record_foreground();
int sw_restore_foreground();
// F-04 accent sources: DWM colorization colour, screen eyedropper, hex input dialog.
int win_accent_color();
int pick_screen_color();
int prompt_hex_color(int initial);

} // namespace tbenum

namespace tbcontent {

void init_resources(ID2D1Factory1* d2d, IDWriteFactory* dw);
void release_resources();

// All geometry arguments are window DIPs; each call is mapped onto the surface under the point.
void draw_round_rect(float x, float y, float w, float h, float radius, uint32_t argb);
void draw_round_stroke(float x, float y, float w, float h, float radius, float thickness, uint32_t argb);
void draw_circle(float cx, float cy, float r, uint32_t argb);
void draw_glow(float cx, float cy, float radius, uint32_t argb);
void draw_win_icon(int index, float cx, float cy, float size);
void draw_sw_icon(int slot, float cx, float cy, float size);
void draw_text_utf8(const uint8_t* data, size_t len, float x, float y, float w, float h,
                    float size, uint32_t argb, int align, int weight);

} // namespace tbcontent
