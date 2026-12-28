// PRD-ID: G-02 — stand-alone UI Automation fixture for verify-uia.py.
//
// A tiny Win32 window (class `TidebarUiaFixture`) that hosts the real win/uia.cpp provider:
//   * responds to WM_GETOBJECT (lParam == UiaRootObjectId) with UiaReturnRawElementProvider;
//   * pushes four sample nodes through tb_uia_set_nodes (button 101 "音量，按钮", slider 102
//     "音量滑条" value 42, toggle 103 "勿扰模式" off, text 104 "CPU 占用 42%");
//   * polls tb_uia_take_action() every ~15 ms and applies Invoke / SetValue / Toggle to its
//     own state, then republishes the node table and mirrors the state into the window title
//     and an optional `--state <path>` file so the black-box .NET UIA client can assert it.
//
// Safety: WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW, shown without activation in the bottom-right
// corner, never calls SetForegroundWindow, auto-exits after 30 s or on WM_CLOSE. Never touches
// Tidebar itself.
//
// Build (throw-away probe, never part of Tidebar):
//   cl /nologo /std:c++20 /O2 /EHsc /utf-8 win\uia.cpp tools\uia_host_fixture.cpp ^
//      /Fe:fixture.exe /link uiautomationcore.lib ole32.lib oleaut32.lib user32.lib gdi32.lib

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif

#include <cstdint>
#include <cstddef>
#include <cstdio>
#include <cstring>

#include <windows.h>
#include <objbase.h>
#include <UIAutomationCore.h>
#include <UIAutomationCoreApi.h>

extern "C" {
void tb_uia_attach_hwnd(uint64_t hwnd_addr);
int32_t tb_uia_set_nodes(const uint8_t* data, size_t len);
int64_t tb_uia_take_action(void);
int32_t tb_uia_take_value(uint8_t* out, size_t cap);
void tb_uia_shutdown(void);
void* tb_uia_provider(void);
}

namespace {

constexpr wchar_t kClass[] = L"TidebarUiaFixture";
constexpr int32_t kNodeButton = 101;
constexpr int32_t kNodeSlider = 102;
constexpr int32_t kNodeToggle = 103;
constexpr int32_t kNodeText = 104;

constexpr int32_t kActInvoke = 1;
constexpr int32_t kActSetValue = 2;
constexpr int32_t kActToggle = 3;
constexpr int32_t kActSelect = 4;

uint64_t g_clicks = 0;
int32_t g_val = 42;
int32_t g_toggle = 0;
int32_t g_selected = 0;
wchar_t g_state_path[MAX_PATH] = L"";
HWND g_hwnd = nullptr;

void write_state_file() {
    if (g_state_path[0] == 0) return;
    HANDLE h = CreateFileW(g_state_path, GENERIC_WRITE, FILE_SHARE_READ, nullptr, CREATE_ALWAYS,
                           FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) return;
    char buf[256];
    int n = _snprintf_s(buf, sizeof(buf), _TRUNCATE, "clicks=%llu val=%d toggle=%d selected=%d\n",
                        static_cast<unsigned long long>(g_clicks), g_val, g_toggle, g_selected);
    DWORD wrote = 0;
    if (n > 0) WriteFile(h, buf, static_cast<DWORD>(n), &wrote, nullptr);
    CloseHandle(h);
}

void push_nodes() {
    char buf[1024];
    int n = _snprintf_s(buf, sizeof(buf), _TRUNCATE,
                        "101\t0\t1\t音量，按钮\t\t20\t20\t120\t36\t17\t0\t0\n"
                        "102\t0\t4\t音量滑条\t%d\t20\t64\t220\t30\t11\t0\t0\n"
                        "103\t0\t6\t勿扰模式\t\t20\t102\t140\t32\t5\t%d\t0\n"
                        "104\t0\t7\tCPU 占用 42%%\t\t20\t142\t200\t22\t0\t0\t0\n",
                        g_val, g_toggle);
    if (n > 0) tb_uia_set_nodes(reinterpret_cast<const uint8_t*>(buf), static_cast<size_t>(n));
}

void refresh_title_and_state() {
    if (g_hwnd) {
        wchar_t title[192];
        _snwprintf_s(title, _countof(title), _TRUNCATE,
                     L"Tidebar UIA Fixture clicks=%llu val=%d toggle=%d",
                     static_cast<unsigned long long>(g_clicks), g_val, g_toggle);
        SetWindowTextW(g_hwnd, title);
    }
    write_state_file();
}

void apply_pending_actions() {
    bool changed = false;
    for (;;) {
        const int64_t ev = tb_uia_take_action();
        if (ev == 0) break;
        const int32_t kind = static_cast<int32_t>((static_cast<uint64_t>(ev) >> 32) & 0xFFFFFFFFu);
        const int32_t nid = static_cast<int32_t>(static_cast<uint64_t>(ev) & 0xFFFFFFFFu);
        if (kind == kActInvoke && nid == kNodeButton) {
            g_clicks += 1;
            changed = true;
        } else if (kind == kActSetValue && nid == kNodeSlider) {
            char vb[128]{};
            const int32_t vn = tb_uia_take_value(reinterpret_cast<uint8_t*>(vb), sizeof(vb));
            if (vn >= 0) {
                int v = 0;
                if (sscanf_s(vb, "%d", &v) == 1) {
                    if (v < 0) v = 0;
                    if (v > 100) v = 100;
                    g_val = v;
                    changed = true;
                }
            }
        } else if (kind == kActToggle && nid == kNodeToggle) {
            g_toggle = g_toggle == 1 ? 0 : 1;
            changed = true;
        } else if (kind == kActSelect) {
            g_selected = nid;
            changed = true;
        }
    }
    if (changed) {
        push_nodes();
        refresh_title_and_state();
    }
}

LRESULT CALLBACK FixtureProc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
    switch (msg) {
        case WM_GETOBJECT: {
            // WM_GETOBJECT: wParam = client id, lParam = object id; UIA root requests
            // (LONG)lParam == UiaRootObjectId.
            if (static_cast<LONG>(lp) == static_cast<LONG>(UiaRootObjectId)) {
                auto* prov = static_cast<IRawElementProviderSimple*>(tb_uia_provider());
                if (prov) {
                    const LRESULT r = UiaReturnRawElementProvider(hwnd, wp, lp, prov);
                    prov->Release();
                    return r;
                }
            }
            break;
        }
        case WM_CLOSE:
            DestroyWindow(hwnd);
            return 0;
        case WM_DESTROY:
            PostQuitMessage(0);
            return 0;
        default:
            break;
    }
    return DefWindowProcW(hwnd, msg, wp, lp);
}

} // namespace

int main(int argc, char** argv) {
    for (int i = 1; i + 1 < argc; ++i) {
        if (strcmp(argv[i], "--state") == 0) {
            const char* p = argv[i + 1];
            MultiByteToWideChar(CP_UTF8, 0, p, -1, g_state_path, _countof(g_state_path));
        }
    }

    const HRESULT hr_co = CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED);

    WNDCLASSEXW wc{};
    wc.cbSize = sizeof(wc);
    wc.lpfnWndProc = FixtureProc;
    wc.hInstance = GetModuleHandleW(nullptr);
    wc.lpszClassName = kClass;
    wc.hCursor = LoadCursorW(nullptr, MAKEINTRESOURCEW(32512));
    RegisterClassExW(&wc);

    const int sw = GetSystemMetrics(SM_CXSCREEN);
    const int sh = GetSystemMetrics(SM_CYSCREEN);
    const int w = 420;
    const int h = 260;
    const int x = sw > w + 60 ? sw - w - 40 : 20;
    const int y = sh > h + 160 ? sh - h - 120 : 20;
    g_hwnd = CreateWindowExW(WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW, kClass, L"Tidebar UIA Fixture",
                             WS_OVERLAPPED | WS_VISIBLE, x, y, w, h, nullptr, nullptr,
                             wc.hInstance, nullptr);
    if (!g_hwnd) {
        printf("ERROR create_window=0\n");
        fflush(stdout);
        return 2;
    }
    ShowWindow(g_hwnd, SW_SHOWNOACTIVATE);
    UpdateWindow(g_hwnd);

    tb_uia_attach_hwnd(static_cast<uint64_t>(reinterpret_cast<uintptr_t>(g_hwnd)));
    push_nodes();
    refresh_title_and_state();

    const unsigned long long hwnd_val = static_cast<unsigned long long>(reinterpret_cast<uintptr_t>(g_hwnd));
    printf("READY hwnd=%llu\n", hwnd_val);
    fflush(stdout);

    const ULONGLONG start = GetTickCount64();
    bool running = true;
    while (running) {
        MSG msg;
        while (PeekMessageW(&msg, nullptr, 0, 0, PM_REMOVE)) {
            if (msg.message == WM_QUIT) {
                running = false;
                break;
            }
            TranslateMessage(&msg);
            DispatchMessageW(&msg);
        }
        if (!running) break;
        apply_pending_actions();
        if (GetTickCount64() - start > 30000) break;
        Sleep(15);
    }

    tb_uia_shutdown();
    if (g_hwnd) {
        DestroyWindow(g_hwnd);
        g_hwnd = nullptr;
    }
    if (SUCCEEDED(hr_co)) CoUninitialize();
    return 0;
}
