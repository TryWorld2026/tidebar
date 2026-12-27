// Minimal Win32 test window used by tools/verify-taskbar.py.
// Provides a real taskbar-eligible window with an explicit shell icon and standard close behavior.

#include <windows.h>
#include <shellapi.h>
#include <cstdlib>

static HICON g_icon = nullptr;

static LRESULT CALLBACK DummyProc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
    if (msg == WM_GETICON) {
        return (LRESULT)g_icon;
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
    const wchar_t* title = (argc > 1) ? argv[1] : L"DummyWindow";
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
    RegisterClassExW(&wc);

    ExtractIconExW(L"C:\\Windows\\System32\\shell32.dll", iconIndex, &g_icon, nullptr, 1);

    HWND hwnd = CreateWindowExW(0, L"DockProbeWindowClass", title,
                                WS_OVERLAPPEDWINDOW | WS_VISIBLE,
                                posX, posY, 360, 260, nullptr, nullptr, hInst, nullptr);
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
