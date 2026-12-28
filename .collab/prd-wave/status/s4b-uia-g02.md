# S4b — PRD G-02：UI Automation Provider（win/uia.cpp）+ 键盘焦点环模型（kbd_nav）

状态：**已完成，待 integrator 按契约接线**（S4 已在 main；本任务未改任何现有文件；commit 2997abf）

- 基线：main @ 51540cc（已 `git merge main` 对齐）
- 新增文件（工作树，均在本分支 commit 2997abf）：
  - `win/uia.cpp` — 独立 C++20 UIA Provider TU（不 include native.h）：IRawElementProviderSimple + Fragment + FragmentRoot + Invoke/Value/Toggle/SelectionItem；导出 tb_uia_*；动作队列 i64 编码；结构/焦点/属性变更事件；DIP→屏幕像素换算（GetDpiForWindow + GetWindowRect）
  - `src/uia_bridge.blood` — namespace `tidebar.bridge_uia`，extern service Native（attach_hwnd/set_origin/set_nodes/node_count/take_action/take_value/set_focus/shutdown）
  - `src/uia_tree.blood` — 节点表模型 + pack_nodes/pack_line/sanitize/decode_action/encode_action/parse_set_value + 朗读标签 + **12 单测**
  - `src/kbd_nav.blood` — FocusRing 焦点环模型（ring_*/tab_next/arrow_move/page_move/mouse_move/keyboard_activity/activate_key/action_id/focus_ring_rect）+ **15 单测**
  - `tools/uia_host_fixture.cpp` + `tools/verify-uia.py` — 独立 fixture（WS_EX_NOACTIVATE，右下角，≤30s 或 WM_CLOSE 退出）与 .NET UIAutomationClient 黑盒验证脚本
- 共享文档：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-S4B-G02.md`（package.blood / comp_host / main.blood / kbd_nav 逐行可粘贴补丁）

## 验证结果（最终代码）
- `blood check` → ok
- `blood test -k uia_tree` → **12/12**；`blood test -k kbd_nav` → **15/15**
- 全量 `blood test`（工作树）→ **644/644**
- `python tools/verify-uia.py` → **PASS 27/27**（真实 PowerShell + .NET UIA：FromHandle → 4 节点 Name/ControlType/AutomationId；BoundingRectangle 在窗口屏幕 rect 内；ValuePattern 42→SetValue 75；InvokePattern→fixture clicks=1；TogglePattern Off→On→toggle=1；SetFocus→HasKeyboardFocus=True；结构变更后重新查询仍 4 节点且值=75/On；WM_CLOSE exit 0）。日志：`docs/verify/m2/verify-uia.log`（*.log 已 gitignore）
- 契约补丁在仓库外隔离副本（chat-scratch/.../s4b-check4）应用：`blood check` ok；副本全量 `blood test` **643/643**（副本拷贝早于第 12 条 uia_tree 测试）；补丁后 `win/comp_host.cpp` 用 `cl /std:c++20 /O2 /DNDEBUG /DWINRT_LEAN_AND_MEAN /utf-8 /EHsc /c` 编译通过（0 error/0 warning）；`win/uia.cpp` 用 `/NODEFAULTLIB:msvcprt` + 静态 `libvcruntime.lib` 链接探针通过（无未解析 STL 符号，兼容 M0 零 MSVCP140/VCRUNTIME140 门禁）；Blood 默认 flags（无 /EHsc）单编译仅 C4530 警告

## 备注
- WM_GETOBJECT：lParam == UiaRootObjectId（-25 / 0xFFFFFFE7）命中；UiaReturnRawElementProvider 之后 Release tb_uia_provider() 的引用；只挂 GlassWndProc，不挂 ShadowWndProc。
- package.blood 需加 c_source `win/uia.cpp` + lib `uiautomationcore`（契约 §3.1）。
- 节点表示例覆盖：bar 槽位(100+i)/时钟(150)/显示桌面(151)/系统信息 CPU(152)/快捷设置音量滑条(200)+勿扰开关(201)；动作映射 Invoke→槽位/桌面、SetValue→audio_set_volume、Toggle→番茄钟专注。真实应用名可补 tb_group_name 后用 label_slot 生成「记事本，3 个窗口，运行中」。
- 菜单为 Win32 原生菜单（系统自带键盘/UIA），节点表只覆盖自绘部分。
- 未 push/merge、未运行 tidebar.exe（仅编译并运行独立 fixture 窗口）。
