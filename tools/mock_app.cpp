// Mock application window for showcase screenshots and Alt+Tab / preview thumbnails.
// Same contract as tools/dummy_window.cpp (class DockProbeWindowClass, argv: title icon x y),
// but paints a simulated modern app UI so DWM live thumbnails look like real windows.

#include <windows.h>
#include <shellapi.h>
#include <cstdlib>

static HICON g_icon = nullptr;

static void fill_round(HDC dc, int x, int y, int w, int h, int r, COLORREF col) {
    HBRUSH br = CreateSolidBrush(col);
    HRGN rg = CreateRoundRectRgn(x, y, x + w, y + h, r, r);
    FillRgn(dc, rg, br);
    DeleteObject(rg);
    DeleteObject(br);
}

static void paint_mock(HWND hwnd, HDC dc) {
    RECT rc;
    GetClientRect(hwnd, &rc);
    int w = rc.right - rc.left;
    int h = rc.bottom - rc.top;

    // Deterministic per-window palette from window title.
    wchar_t title[128]{};
    GetWindowTextW(hwnd, title, 127);
    unsigned hash = 0;
    for (const wchar_t* p = title; *p; ++p) hash = hash * 131u + (unsigned)*p;
    const COLORREF accents[6] = {0xB8644F, 0xC78B3C, 0x3A8AD8, 0xA85CD4, 0x3AA88B, 0xD85A7C};
    COLORREF acc = accents[hash % 6];
    COLORREF bg = RGB(28, 30, 40);
    COLORREF side = RGB(21, 23, 31);
    COLORREF card = RGB(42, 45, 58);

    fill_round(dc, -8, -8, w + 16, h + 16, 1, bg);
    // Top bar.
    fill_round(dc, 0, 0, w, 42, 2, RGB(32, 35, 47));
    // Sidebar.
    fill_round(dc, 0, 42, 132, h - 42, 2, side);
    for (int i = 0; i < 5; ++i) {
        int y = 64 + i * 34;
        if (i == 0) {
            fill_round(dc, 12, y - 5, 108, 26, 8, RGB(56, 50, 86));
            fill_round(dc, 20, y + 3, 8, 8, 4, acc);
        }
        fill_round(dc, (i == 0 ? 34 : 24), y + 4, (i == 0 ? 64 : 72), 9, 4,
                   (i == 0 ? RGB(230, 230, 240) : RGB(110, 114, 130)));
    }
    // Main heading + accent pill.
    fill_round(dc, 154, 62, 170, 14, 5, RGB(225, 226, 235));
    fill_round(dc, w - 128, 56, 96, 26, 13, acc);

    // Two-column card grid.
    int card_w = (w - 154 - 28 - 16) / 2;
    if (card_w < 120) card_w = 120;
    for (int r = 0; r < 2; ++r) {
        for (int c = 0; c < 2; ++c) {
            int cx = 154 + c * (card_w + 16);
            int cy = 100 + r * ((h - 122) / 2 + 8);
            int ch = (h - 122) / 2 - 12;
            if (ch < 70) ch = 70;
            fill_round(dc, cx, cy, card_w, ch, 12, card);
            // Colored accent strip on top of card.
            fill_round(dc, cx + 14, cy + 14, 40, 8, 4, acc);
            fill_round(dc, cx + 14, cy + 32, card_w - 48, 10, 4, RGB(205, 208, 220));
            fill_round(dc, cx + 14, cy + 50, card_w - 70, 8, 4, RGB(120, 126, 145));
            int barw = (card_w - 28) * (45 + ((hash + r * 7 + c * 13) % 50)) / 100;
            if (barw < 30) barw = 30;
            fill_round(dc, cx + 14, cy + ch - 22, barw, 6, 3, acc);
        }
    }
}

static LRESULT CALLBACK DummyProc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
    if (msg == WM_GETICON) {
        return (LRESULT)g_icon;
    }
    if (msg == WM_ERASEBKGND) {
        return 1;
    }
    if (msg == WM_PAINT) {
        PAINTSTRUCT ps;
        HDC dc = BeginPaint(hwnd, &ps);
        paint_mock(hwnd, dc);
        EndPaint(hwnd, &ps);
        return 0;
    }
    if (msg == WM_CLOSE) {
        DestroyWindow(hwnd);
        return 0;
    }
    if (msg == WM_DESTROY) {
        PostQuitMessage(0);
        return 0;
    }
    return DefWindowProcW(hwnd, msg, wp, lp);
}

int WINAPI WinMain(HINSTANCE hInst, HINSTANCE, LPSTR, int) {
    int argc = 0;
    LPWSTR* argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    const wchar_t* title = (argc > 1) ? argv[1] : L"MockApp";
    int iconIndex = (argc > 2) ? _wtoi(argv[2]) : 13;
    int posX = (argc > 3) ? _wtoi(argv[3]) : 360;
    int posY = (argc > 4) ? _wtoi(argv[4]) : 240;

    WNDCLASSEXW wc = {};
    wc.cbSize = sizeof(wc);
    wc.lpfnWndProc = DummyProc;
    wc.hInstance = hInst;
    wc.lpszClassName = L"DockProbeWindowClass";
    wc.hCursor = LoadCursor(nullptr, IDC_ARROW);
    wc.hIcon = nullptr;
    wc.hbrBackground = CreateSolidBrush(RGB(28, 30, 40));
    RegisterClassExW(&wc);

    ExtractIconExW(L"C:\\Windows\\System32\\shell32.dll", iconIndex, &g_icon, nullptr, 1);

    HWND hwnd = CreateWindowExW(0, L"DockProbeWindowClass", title,
                                WS_OVERLAPPEDWINDOW | WS_VISIBLE,
                                posX, posY, 560, 360, nullptr, nullptr, hInst, nullptr);
    if (!hwnd) return 2;
    ShowWindow(hwnd, SW_SHOW);
    UpdateWindow(hwnd);

    MSG msg;
    while (GetMessageW(&msg, nullptr, 0, 0) > 0) {
        TranslateMessage(&msg);
        DispatchMessageW(&msg);
    }
    if (argv) LocalFree(argv);
    return 0;
}
