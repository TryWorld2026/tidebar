# Tidebar × Smooth parity — collaboration board

## Current wave: Alt+Tab live-thumbnail switcher (B-04 / D-01 / X-07)

| Owner | Scope | Files |
|---|---|---|
| pi | C++ host + hotkeys + main integration + live verification | win/comp_host.cpp, win/win_enum.cpp, win/content.cpp, win/hotkeys.cpp, win/native.h, src/main.blood, tools/verify-switcher.py |
| omp | Blood pure model + tests + FFI bridge (worktree E:/CodingXM/Tidebar-omp, branch feat/omp-switcher-model) | src/switcher.blood, src/switcher_bridge.blood |

Contract: .collab/CONTRACT.md
Rules: one writer per file; no edits to the other owner's files; message via this board / omp -c.

## Status log
- 2026-12-28: recon done (334 tests green). Split agreed: pi owns C++/overlay/main; omp owns Blood model + bridge.
- 2026-12-28 · pi: Alt+Tab 接入完成（main HWND overlay surface 12 + tb_sw_thumb DWM 缩略图 + hotkeys kind 3/7/8）。修复 hook 修饰键别名不同步导致 Alt-up 不触发 K_ALT_UP 的问题；switcher 循环补 `tb_take_dirty()` 让窗口区域切到 overlay；卡片玻璃底/选中 accent 环/标题行（序号徽标+图标+标题+关闭）/筛选占位行/页脚提示按 Smooth 视觉打磨，鼠标关闭命中在标题行右侧（缩略图上方 DWM 会遮挡，故未用模型 close_cx/cy 作为可见按钮）。验证：`blood check` ok；`blood test` 344/344；`blood build -o dist/tidebar.exe` ok；`python3 tools/verify-switcher.py` 18/18（截图 docs/verify/m1/alt-tab-*.png）。改动文件：win/comp_host.cpp、win/win_enum.cpp、win/content.cpp、win/hotkeys.cpp、win/native.h、src/hotkeys.blood、src/main.blood、tools/verify-switcher.py、.collab/BOARD.md。
