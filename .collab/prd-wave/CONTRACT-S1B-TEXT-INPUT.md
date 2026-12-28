# CONTRACT-S1B-TEXT-INPUT — S1b 通用原生文本输入对话框 TU（`win/text_input.cpp`，`tb_tin_run`）

基线：`main` @ `b9fd849`（工作树 `C:/Users/18225/orca/workspaces/Tidebar/s1-home-data` 已 `git merge main` 对齐，分支 `TryWorld2026/s1-home-data`），commit **`45c0126`**。**只新增 4 个自有文件，未改任何现有文件**（`main.blood` / `package.blood` / `win/comp_host.cpp` / `src/bridge.blood` 全部未动）：

| 文件 | 状态 | 说明 |
|---|---|---|
| `win/text_input.cpp` | 新增（~470 行） | 独立 C++20 Win32 TU：自绘/自建模态单行文本输入对话框，导出 `tb_tin_run`（user32+gdi32，无资源文件、不 include `native.h`、无全局堆状态） |
| `src/text_input_bridge.blood` | 新增 | `namespace tidebar.bridge_tin`，`extern service Native { fn run(title_addr, title_len, prompt_addr, prompt_len, init_addr, init_len, mut out: [u8]) -> i32 = "tb_tin_run"; }` |
| `tools/probe_text_input.cpp` | 新增 | 独立控制台探针：经 `TIDEBAR_TIN_AUTO*` 钩子驱动真实窗口/EDIT/键盘子类路径（不显示窗口、不注入鼠标键盘、不启动 `tidebar.exe`） |
| `tools/verify-text-input.py` | 新增 | 静态审计 + 编译探针（clang++/g++，MSVC 回退）+ 6 项功能检查 + 20 次循环 GDI/USER 句柄增量；日志写临时目录，不在仓库落文件 |

## 0. 验证结果

本工作树 `45c0126`（未运行 `tidebar.exe`、无可见窗口、无 GUI verify / 系统状态改动）：

- `blood check` → `ok: check`
- `python tools/verify-text-input.py` → **`RESULT: PASS (20/20 checks passed)`**（exit 0）：
  - `auto_zh_utf8`：`明天下午3点 看牙医` → `rc=26 want_bytes=26 match=1 nul=1`（中文 UTF-8 往返逐字节一致 + NUL 结尾）
  - `ascii`：`buy milk` → `rc=8 text="buy milk" nul=1`
  - `empty_confirm_zero`：`TIDEBAR_TIN_AUTO_EMPTY=1` → `rc=0 out0=0`（确定但空）
  - `cancel_minus_one`：`TIDEBAR_TIN_AUTO_CANCEL=1` → `rc=-1 out0=0`
  - `cap_ascii`：`"abcdefghij"` 写入 cap=5 → `rc=4 "abcd"` + NUL
  - `cap_zh_scalar_boundary`：中文写入 cap=5（room=4）→ 只保留完整首字 `明`（3 字节，不在 UTF-8 标量中间截断）
  - `loop20_handles`：自动模式 20 次 → `runs=20 all_ok=1 gdi_before=0 gdi_after=0 gdi_delta=0 user_before=1 user_after=1 user_delta=0`（GDI 增量 0 ≤ 2；控制台进程在两次对话框之间不持有 GDI 对象，故绝对值可为 0，判定看增量）
- MSVC 额外交叉验证（临时目录 `cl /nologo /std:c++20 /O2 /EHsc /utf-8` 编译 `tools/probe_text_input.cpp + win/text_input.cpp`）：编译链接通过；`probe all` 6/6、`probe loop` `gdi_delta=0 user_delta=0`。
- 仓库外临时副本（`../chat-scratch/.../tb-s1b-patch`，基线 `b9fd849` 的 `src/win/package.blood` 拷贝）：加入本契约 §3 的 `package.blood` + `main.blood` 组合补丁与 2 个新源文件后：
  - `blood check` → `ok: check`
  - `blood build` → **`ok: built tidebar.main.main -> main.exe`**（完整编译 + 链接全部 C++/Blood 通过，证明 `tb_tin_run` 符号、`provide`、`needs`、调用代码均无缺失；**未运行 exe**）
  - `git apply --check` 对当前工作树 `b9fd849` 的 `src/main.blood` 通过；`blood test` 未重跑（本任务不新增 Blood 测试、不改既有逻辑；既有 507/507 只受 `main.blood` 补丁影响，已由 `blood check` + `blood build` 验证编译链接）。
- 临时副本已清理出工作树。

## 1. `win/text_input.cpp` ABI（固定，勿改）

```c
extern "C" __declspec(dllexport) int32_t tb_tin_run(
    uint64_t title_addr, uint64_t title_len,       /* UTF-8 标题；addr 0 / len 0 -> "Tidebar" */
    uint64_t prompt_addr, uint64_t prompt_len,     /* UTF-8 提示（STATIC 两行内） */
    uint64_t init_addr, uint64_t init_len,         /* UTF-8 初始文本（预填并全选） */
    uint8_t* out, size_t cap);                     /* UTF-8 结果缓冲，cap>0 时恒以 NUL 结尾 */
```

| 返回值 | 含义 |
|---|---|
| `> 0` | 用户确定后的 UTF-8 字节数（已写入 `out`，`out[n] == 0`；超过 `cap-1` 时按 UTF-8 标量边界截断） |
| `0` | 用户点了确定但输入为空（`out[0] == 0`，调用方应忽略） |
| `-1` | 取消：点「取消」/ Esc / 关闭窗口（× / Alt+F4 → `WM_CLOSE`）/ 窗口创建失败；`out[0] == 0` |

> 说明：任务描述里 `WM_CLOSE` 处曾写「视为取消结果 0」，与后文明确的返回值定义及测试 #2（`TIDEBAR_TIN_AUTO_CANCEL=1 → -1`）冲突；实现按**后文明确契约**统一：取消/Esc/取消按钮/关窗/创建失败一律 `-1`，`0` 仅表示「确定但空」。调用方两种都按「无输入/不添加」处理即可。

**Blood 侧声明**（`src/text_input_bridge.blood`）：

```blood
namespace tidebar.bridge_tin
extern service Native {
    fn run(title_addr: u64, title_len: u64, prompt_addr: u64, prompt_len: u64,
           init_addr: u64, init_len: u64, mut out: [u8]) -> i32 = "tb_tin_run";
}
```

- 字符串入参用 `(addr, len)`：`let cs = std.ffi.CStr.from_str(s) catch { std.Malformed {} => c"" }` → `cs.as_ptr(), cs.len()`（与 `tidebar.bridge.Win.write_atomic` 同款）。
- 输出缓冲 `let tb = std.bytes.Bytes.zeroed(512)` → `run(..., mut tb)` → `std.text.from_utf8_lossy(tb.view_range(0, ul))`（`ul` 为返回值截到 512）。
- **阻塞**：在 UI 线程内跑自己的 `PeekMessage`/`DispatchMessage` 模态循环直到窗口销毁（与 `tb_prompt_hex_color` 相同的非阻塞轮询，`WM_QUIT` 被忽略，绝不向 Tidebar 主循环泄漏退出消息）。**禁止在 draw 过程中调用**；只在点击/按键事件分支里调用。

**对话框行为**（与 `prompt_hex_color` 一致的 Win32 自建风格并增强）：

- 窗口：`CreateWindowExW`，类 `TidebarTextInput`，`WS_POPUP | WS_CAPTION | WS_SYSMENU | WS_BORDER`，`WS_EX_TOOLWINDOW | WS_EX_DLGMODALFRAME`（不占任务栏按钮）；客户区 `520×210` DIP，按 DPI 缩放（优先 `GetDpiForWindow(owner)`，经 `GetProcAddress` 取 `AdjustWindowRectExForDpi`/`GetDpiForWindow`，缺失回退 `GetDeviceCaps` + `AdjustWindowRectEx`，最低 96 DPI）；owner 为前台窗口且属于当前进程（Tidebar 面板）时以其为 owner 并居中于其所在显示器工作区，否则居中于光标显示器工作区（`MonitorFromPoint` + `SPI_GETWORKAREA` 回退）。
- 控件：`STATIC` 提示（`SS_LEFT | SS_NOPREFIX`，`WM_CTLCOLORSTATIC` 用 `COLOR_BTNFACE` 系统刷、透明底）；单行 `EDIT`（`ES_AUTOHSCROLL`，`EM_LIMITTEXT 1024`，预填 `init`，默认聚焦并 `EM_SETSEL 0,-1` 全选）；`确定`（`IDOK`，`BS_DEFPUSHBUTTON`）与 `取消`（`IDCANCEL`）按钮。字体：`CreateFontW(-MulDiv(14, dpi, 72), …, L"Segoe UI")`（14 pt，失败回退 `DEFAULT_GUI_FONT`），`WM_SETFONT` 应用到 4 个控件；结束前 `DeleteObject` 仅删除自建字体。
- 键盘：子类化 `EDIT`（`SetWindowLongPtrW(GWLP_WNDPROC)`，旧 proc 存于上下文，`WM_NCDESTROY` 恢复并清 `GWLP_USERDATA`，无长期悬挂指针）：`VK_RETURN` → `WM_COMMAND(IDOK, BN_CLICKED)` 走与点「确定」完全相同的确认路径；`VK_ESCAPE` → `WM_COMMAND(IDCANCEL, BN_CLICKED)` 走取消；`VK_TAB`/Shift+Tab → `GetNextDlgTabItem` 焦点轮转；`WM_CHAR` 吞掉 `\r`/`\n`/ESC/Tab 防响铃。`IsDialogMessageW` 先于 `TranslateMessage/DispatchMessage` 处理，提供默认 Tab/默认按钮行为（无论走哪条都汇入 `dlg_proc` 的 `WM_COMMAND` → `commit_text`/`cancel_input`）。
- `WM_CLOSE` → `cancel_input`（写 `out[0]=0`，`-1`，销毁窗口）；`WM_COMMAND` 带 `BN_CLICKED` 的 `IDOK`/`IDCANCEL` → 确认/取消；其它通知忽略。窗口销毁由父窗口自动销毁全部子控件；`WM_DESTROY` 清空上下文句柄。
- **自动化测试钩子（仅测试用）**：`TIDEBAR_TIN_AUTO`（存在时：正常创建窗口与全部控件（不 `ShowWindow`、不进消息循环、不等待输入）→ `SetWindowTextW(EDIT, 值)` → `SendMessageW(EDIT, WM_KEYDOWN, VK_RETURN)` 走真实键盘子类 → `WM_COMMAND` → 确认/销毁路径）；`TIDEBAR_TIN_AUTO_EMPTY=1`（置空 EDIT 后回车，返回 `0`）；`TIDEBAR_TIN_AUTO_CANCEL=1`（向 EDIT 发 `WM_KEYDOWN VK_ESCAPE`，返回 `-1`）；`TIDEBAR_TIN_AUTO_CANCEL` 优先于 `AUTO_EMPTY`/`AUTO`。无这些变量时完全正常交互弹窗。

## 2. `package.blood` 补丁（S1b 未改 `package.blood`，由 integrator 合入）

`c_sources` 数组末尾加 `"win/text_input.cpp"`（与其它 worker 的 C++ 文件一起合入；当前 `main` 的 `package.blood` 仍为原始列表）：

```diff
-                "win/notify_host.cpp"]
+                "win/notify_host.cpp", "win/text_input.cpp"]
```

无需新增 `libs`：`user32`、`gdi32` 已在 `libs` 列表；本 TU 不使用通用控件库（`STATIC`/`EDIT`/`BUTTON` 为 user32 内建类，无需 `comctl32` / `InitCommonControls`）。`symbols: ["tb_*"]` 已覆盖 `tb_tin_run`。**无需任何 `comp_host.cpp` / `native.h` 改动。**

## 3. `src/main.blood` 精确补丁（相对当前 `main` @ `b9fd849`，**合并 S1 + S1b**）

> 重要：本补丁**合并了 `CONTRACT-S1-HOME-DATA.md` §3 的 `main.blood` 全部改动**（启动加载 `home.json`/`events.json`/`.ics`、5 s `.ics` 节流、Home 勾选落盘、`cmd 311` / `panel_id 13` / `pan_vis 13` 月历接线），并**把 Home 底部输入从行内胶囊升级为原生对话框**（不再包含 S1 §3 的 `home_commit_add` / `home_add_on` / `home_add_q` / `home_add_esc` / 行内叠画代码）。**若尚未应用 S1 §3：直接 `git apply` 本补丁一次即可（替代 S1 §3 的 main.blood 部分，S1 契约其余内容不变）。** 若已应用 S1 §3：按 §3.1 的 11 处锚点做增量替换，或 `git apply --3way`。

已在仓库外临时副本上整套验证：`git apply --check` 通过、`blood check` ok、`blood build` → `ok: built tidebar.main.main -> main.exe`。

```diff
--- a/src/main.blood
+++ b/src/main.blood
@@ -37,7 +37,9 @@
                                                     provide { tidebar.bridge_sw.Native } {
                                                         provide { tidebar.bridge_tray.Native } {
                                                             provide { tidebar.bridge_notify.Native } {
-                                                                return run_app()
+                                                                provide { tidebar.bridge_tin.Native } {
+                                                                    return run_app()
+                                                                }
                                                             }
                                                         }
                                                     }
@@ -1012,6 +1014,44 @@
     ""
 }
 
+// S1b: native text-input dialog shared by Home ("添加到今天") and the calendar month panel
+// ("在选中日添加"). `ref_day` anchors relative dates in the text ("明天" = ref_day + 1);
+// pass today_day for Home and the selected day for the calendar. `now_min` is the local
+// minute used by parse_add (pass -1 on the calendar so an undated "15:00 x" never rolls to
+// tomorrow). Returns the added kind (KIND_TODO / KIND_EVENT / KIND_NOTE), or 0 when the
+// dialog was cancelled, the input was blank, or persistence failed.
+priv fn prompt_and_add_home(title: str, prompt: str, ref_day: i32, now_min: i32,
+                            mut board: tidebar.notes.Board, mut custom: Vec<tidebar.home_store.CustomEvent>,
+                            today_day: i32) -> i32
+    needs { tidebar.bridge.Win, tidebar.bridge_tin.Native, std.sys.Env, std.sys.Fs, std.mem.Arena } {
+    let tb = std.bytes.Bytes.zeroed(512)
+    let tcs = std.ffi.CStr.from_str(title) catch { std.Malformed {} => c"" }
+    let pcs = std.ffi.CStr.from_str(prompt) catch { std.Malformed {} => c"" }
+    let ics = std.ffi.CStr.from_str("") catch { std.Malformed {} => c"" }
+    let n = tidebar.bridge_tin.Native.run(tcs.as_ptr(), tcs.len(), pcs.as_ptr(), pcs.len(),
+                                          ics.as_ptr(), ics.len(), mut tb)
+    if n <= 0 { return 0 }
+    let ul = if n.to_u64() > 512u64 { 512u64 } else { n.to_u64() }
+    let txt = std.text.from_utf8_lossy(tb.view_range(0, ul))
+    let plan = tidebar.home_store.parse_add(txt, ref_day, now_min)
+    let kind = plan.kind
+    if kind == tidebar.home_store.KIND_NONE { return 0 }
+    if kind == tidebar.home_store.KIND_EVENT {
+        let eid = tidebar.home_store.apply_event(plan, mut custom, today_day)
+        if eid > 0 {
+            let _ = tidebar.home_store.save_events(tidebar.home_store.events_path(), custom)
+            return kind
+        }
+        return 0
+    }
+    let id = tidebar.home_store.apply_add(plan, mut board, today_day)
+    if id > 0 {
+        let _ = tidebar.home_store.save_board(tidebar.home_store.board_path(), board)
+        return kind
+    }
+    0
+}
+
 // UTF-8 byte count clamped to the NUL-terminated payload of a `cap`-byte host buffer.
 priv fn clamp_len(n: i32, cap: i32) -> u64 {
     if n <= 0 { 0 } else if n > cap - 1 { (cap - 1).to_u64() } else { n.to_u64() }
@@ -1070,7 +1110,7 @@
     (items, order)
 }
 
-priv fn run_app() -> u8 needs { tidebar.bridge.Win, std.sys.Env, std.mem.Arena, std.sys.Fs, tidebar.bridge_launcher.Native, tidebar.bridge_keys.Native, tidebar.bridge_clip.Native, tidebar.bridge_sysext.Native, tidebar.bridge_media.Native, tidebar.bridge_img.Native, tidebar.bridge_shot.Native, tidebar.bridge_wp.Native, tidebar.bridge_surv.Native, tidebar.bridge_sw.Native, tidebar.bridge_tray.Native, tidebar.bridge_notify.Native } {
+priv fn run_app() -> u8 needs { tidebar.bridge.Win, std.sys.Env, std.mem.Arena, std.sys.Fs, tidebar.bridge_launcher.Native, tidebar.bridge_keys.Native, tidebar.bridge_clip.Native, tidebar.bridge_sysext.Native, tidebar.bridge_media.Native, tidebar.bridge_img.Native, tidebar.bridge_shot.Native, tidebar.bridge_wp.Native, tidebar.bridge_surv.Native, tidebar.bridge_sw.Native, tidebar.bridge_tray.Native, tidebar.bridge_notify.Native, tidebar.bridge_tin.Native } {
     let args = std.os.args()
 
     // ---- settings: load file first, then let CLI flags override (E-02) ----
@@ -1302,9 +1342,18 @@
     let tm_tab: i32 = 0
     let mono_ms: i64 = 0
     let md_frame: i32 = 0
-    let home_board = tidebar.notes.board_new()
-    let home_state = tidebar.panel_home.state_new()
     let today_day = tidebar.calendar.days_from_civil(date_num / 10000, (date_num / 100) % 100, date_num % 100)
+    // S1 (C-06/C-07): Board + local events load from %APPDATA%\Tidebar; .ics sources are read
+    // once here and refreshed at most every 5 s in the main loop (never in draw).
+    let home_board = tidebar.home_store.load_board(tidebar.home_store.board_path())
+    let home_state = tidebar.panel_home.state_new()
+    let home_custom: Vec<tidebar.home_store.CustomEvent> = tidebar.home_store.load_events(tidebar.home_store.events_path())
+    let ics_text = tidebar.home_store.load_ics_text()
+    let ics_ms: i32 = 0
+    // S1 calendar month panel (panel_id = 13): view state + cached per-day occurrences.
+    let cal_state = tidebar.panel_calendar.state_new(today_day)
+    let cal_occs: Vec<tidebar.calendar.Occ> = Vec.new()
+    let cal_hover: i32 = -1
 
     // D-03/X-09 tray panel state (panel_id = 10): snapshot from the UIA tray host taken once
     // when the panel opens (never inside draw); `tr_order[s]` maps a display slot to the
@@ -1422,6 +1471,22 @@
             }
         }
 
+        // S1 (C-07): throttled local .ics refresh (one read per 5 s; never in draw).
+        ics_ms += dt_ms
+        if ics_ms >= 5000 {
+            ics_ms = 0
+            let nt = tidebar.home_store.load_ics_text()
+            if nt != ics_text {
+                ics_text = nt
+                if panel_id == 13 {
+                    cal_occs = tidebar.home_store.occs_range_with_custom(ics_text, home_custom,
+                        tidebar.panel_calendar.grid_start(cal_state), tidebar.panel_calendar.GRID_DAYS)
+                    repaint = true
+                }
+                if panel_id == 8 { repaint = true }
+            }
+        }
+
         // Global hotkeys: Win tap -> start menu, Win+V -> clipboard panel.
         let hk_buf = std.bytes.Bytes.zeroed(128)
         let hk_n = tidebar.bridge_keys.Native.poll(mut hk_buf)
@@ -2124,6 +2189,19 @@
                         nt_order = no
                         tidebar.bridge.Win.set_key_mode(1)
                         repaint = true
+                    } else if cmd == 311 {
+                        // S1 (C-06/C-07): calendar month panel, panel_id = 13.
+                        cal_state = tidebar.panel_calendar.state_new(today_day)
+                        cal_occs = tidebar.home_store.occs_range_with_custom(ics_text, home_custom,
+                            tidebar.panel_calendar.grid_start(cal_state), tidebar.panel_calendar.GRID_DAYS)
+                        cal_hover = -1
+                        panel_id = 13
+                        panel_w = tidebar.panel_calendar.W
+                        panel_h = tidebar.panel_calendar.H
+                        prev_on = false
+                        ov_on = false
+                        tidebar.bridge.Win.set_key_mode(0)
+                        repaint = true
                     } else if cmd == 160 {
                         tidebar.bridge.Win.open_settings_folder()
                     } else if cmd == 161 {
@@ -2346,15 +2424,18 @@
                         }
                     }
                 } else if panel_id == 8 {
-                    // G4 Home new API: local changes (tab, todo toggle, calendar) return 0;
-                    // host actions come back as the element id. Events have no local source yet.
+                    // S1/S1b (C-06/C-07): events come from the local .ics cache merged with
+                    // quick-add events; todo toggles persist to home.json; 710 opens the native
+                    // text-input dialog and writes the parsed todo/note/event back to disk.
                     if ev.kind == 1 && in_panel {
                         let hid = tidebar.panel_home.home_hit(home_state, ev.x - pf_ev.rect.x, ev.y - pf_ev.rect.y)
                         if hid >= 0 {
                             let hc = tidebar.panel_home.clips_from_history(cl_hist, mins, 4)
-                            let he: Vec<tidebar.panel_home.HomeEvent> = Vec.new()
+                            let he = tidebar.home_store.events_today_with_custom(ics_text, home_custom, today_day)
                             let act = tidebar.panel_home.home_click(hid, mut home_state, mut home_board, today_day, hc, he)
-                            if act >= 300 && act <= 302 {
+                            if act == 0 && hid >= tidebar.panel_home.TODO_ID_BASE && hid < tidebar.panel_home.TODO_ID_BASE + tidebar.panel_home.TODO_VISIBLE {
+                                let _ = tidebar.home_store.save_board(tidebar.home_store.board_path(), home_board)
+                            } else if act >= 300 && act <= 302 {
                                 let _ = tidebar.bridge_media.Native.control(tidebar.panel_home.music_cmd_for_id(act))
                             } else if act == 400 {
                                 // Timer chip opens the timer panel (Smooth parity).
@@ -2377,6 +2458,16 @@
                                     let raw = std.bytes.of_str(hc[ri].text)
                                     let _ = tidebar.bridge_clip.Native.write_text(raw.view_of())
                                 }
+                            } else if act == 710 {
+                                // S1b: native text-input dialog -> parse -> persist -> show the tab.
+                                let added = prompt_and_add_home("添加到今天",
+                                    "输入待办或日程，如「午餐 13:00」「买牛奶」「明天下午3点 看牙医」",
+                                    today_day, mins, mut home_board, mut home_custom, today_day)
+                                if added == tidebar.home_store.KIND_TODO {
+                                    home_state.tab = tidebar.panel_home.TAB_TODOS
+                                } else if added == tidebar.home_store.KIND_EVENT {
+                                    home_state.tab = tidebar.panel_home.TAB_CAL
+                                }
                             }
                             repaint = true
                         }
@@ -2497,6 +2588,42 @@
                         nt_scroll = tidebar.notify.clamp_scroll(nt_scroll + (if ev.wheel < 0 { 1 } else { -1 }), nt_n)
                         repaint = true
                     }
+                } else if panel_id == 13 {
+                    // S1/S1b: calendar month panel — F2 opens the native add dialog anchored on
+                    // the selected day; local month/day changes update cal_state; the cached
+                    // occurrences refresh only when the shown month changes or an event is added.
+                    if ev.kind == 8 && ev.pad == 113 {
+                        let sc = tidebar.calendar.civil_from_days(cal_state.sel_day)
+                        let ctitle = "添加到 ${sc.month}月${sc.day}日"
+                        let cprompt = "输入日程或待办，如「15:00 看牙医」「明天下午3点 开会」「买牛奶」（相对日期以 ${sc.month}月${sc.day}日 为今天）"
+                        let added = prompt_and_add_home(ctitle, cprompt, cal_state.sel_day, -1,
+                                                        mut home_board, mut home_custom, today_day)
+                        if added == tidebar.home_store.KIND_EVENT {
+                            cal_occs = tidebar.home_store.occs_range_with_custom(ics_text, home_custom,
+                                tidebar.panel_calendar.grid_start(cal_state), tidebar.panel_calendar.GRID_DAYS)
+                        }
+                        if added > 0 { repaint = true }
+                    } else if ev.kind == 3 {
+                        let hov = if in_panel { tidebar.panel_calendar.hit(ev.x - pf_ev.rect.x, ev.y - pf_ev.rect.y) } else { -1 }
+                        if hov != cal_hover {
+                            cal_hover = hov
+                            repaint = true
+                        }
+                    } else if ev.kind == 1 && in_panel {
+                        let cid = tidebar.panel_calendar.hit(ev.x - pf_ev.rect.x, ev.y - pf_ev.rect.y)
+                        if cid >= 0 {
+                            let vy0 = cal_state.y
+                            let vm0 = cal_state.m
+                            let cact = tidebar.panel_calendar.click(cid, mut cal_state, today_day)
+                            if cact == tidebar.panel_calendar.ID_CLOSE {
+                                sm_close = true
+                            } else if cal_state.y != vy0 || cal_state.m != vm0 {
+                                cal_occs = tidebar.home_store.occs_range_with_custom(ics_text, home_custom,
+                                    tidebar.panel_calendar.grid_start(cal_state), tidebar.panel_calendar.GRID_DAYS)
+                            }
+                            repaint = true
+                        }
+                    }
                 } else if panel_id == 5 {
                     if ev.kind == 1 && in_panel {
                         let sid = tidebar.panel_settings.hit(ev.x - pf_ev.rect.x, ev.y - pf_ev.rect.y)
@@ -3265,7 +3392,7 @@
                     tidebar.panel_media.draw(pf_vis.rect.x, pf_vis.rect.y, p, md_frame)
                 } else if pan_vis == 8 {
                     let hc = tidebar.panel_home.clips_from_history(cl_hist, mins, 4)
-                    let he: Vec<tidebar.panel_home.HomeEvent> = Vec.new()
+                    let he = tidebar.home_store.events_today_with_custom(ics_text, home_custom, today_day)
                     tidebar.panel_home.home_draw(pf_vis.rect.x, pf_vis.rect.y, p, home_state, home_board, today_day,
                         mins, home_timer_label(tm, pm, mono_ms), hc, he)
                 } else if pan_vis == 9 {
@@ -3278,6 +3405,9 @@
                 } else if pan_vis == 11 {
                     tidebar.panel_notify.draw(pf_vis.rect.x, pf_vis.rect.y, p, nt_status, nt_items,
                                               nt_sel, nt_scroll, nt_hover)
+                } else if pan_vis == 13 {
+                    tidebar.panel_calendar.draw_with_hover(pf_vis.rect.x, pf_vis.rect.y, p, cal_state, today_day,
+                                                           cal_occs, cal_hover)
                 } else if pan_vis == 5 {
                     tidebar.panel_settings.draw(pf_vis.rect.x, pf_vis.rect.y, p, set_lang, set_page, set_autostart)
                 } else if pan_vis == 6 {
```

### 3.1 `main()` 完整替换文本（`provide { tidebar.bridge_tin.Native }` 已加入；与补丁 hunk 1 等价）

```blood
pub fn main() -> u8 {
    provide { tidebar.bridge.Win } {
        provide { std.sys.Host } {
            provide { std.mem.Arena } {
                provide { tidebar.bridge_launcher.Native } {
                    provide { tidebar.bridge_keys.Native } {
                        provide { tidebar.bridge_clip.Native } {
                            provide { tidebar.bridge_sysext.Native } {
                                provide { tidebar.bridge_media.Native } {
                                    provide { tidebar.bridge_img.Native } {
                                        provide { tidebar.bridge_shot.Native } {
                                            provide { tidebar.bridge_wp.Native } {
                                                provide { tidebar.bridge_surv.Native } {
                                                    provide { tidebar.bridge_sw.Native } {
                                                        provide { tidebar.bridge_tray.Native } {
                                                            provide { tidebar.bridge_notify.Native } {
                                                                provide { tidebar.bridge_tin.Native } {
                                                                    return run_app()
                                                                }
                                                            }
                                                        }
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
```

`run_app` 的 `needs` 行末尾加 `, tidebar.bridge_tin.Native`（见补丁 hunk 3）。

### 3.2 若已应用 `CONTRACT-S1-HOME-DATA.md` §3：S1b 的增量替换清单（按锚点文本）

1. `main()`：`provide { tidebar.bridge_notify.Native } {` 内包一层 `provide { tidebar.bridge_tin.Native } { ... }`。
2. `run_app` needs：`tidebar.bridge_notify.Native }` → `tidebar.bridge_notify.Native, tidebar.bridge_tin.Native }`。
3. 用 §3 的 `prompt_and_add_home(...)` 整体替换 S1 的 `home_commit_add(...)` 函数（含注释）。
4. 状态初始化：删除 `home_add_on` / `home_add_q` 两行。
5. `cmd == 288` 分支：删除 `home_add_on = false` / `home_add_q = ""` 两行。
6. `panel_id == 8` 块：删除 `home_add_on && ev.kind == 9` / `home_add_on && ev.kind == 8` 两个输入分支（保留 `if ev.kind == 1 && in_panel { ... }`），并把 `act == 710` 分支体替换为 §3 中的 `prompt_and_add_home("添加到今天", ...)` + tab 切换。
7. 删除 `let home_add_esc = false` 行；Esc 守卫恢复为 `if ev.kind == 8 && ev.pad == 27 {`。
8. `sm_close` 收尾：删除 `home_add_on = false` / `home_add_q = ""` 两行。
9. `pan_vis == 8`：删除 `if home_add_on { ... 行内叠画 ... }` 整块（保留 `he = ...` 与 `home_draw`）。
10. `panel_id == 13` 块：在 `if ev.kind == 3 {` 之前插入 `if ev.kind == 8 && ev.pad == 113 { ... F2 添加 ... } else ` 分支（§3 完整片段）。
11. 其余 S1 改动保持不变（ics 节流、`cmd == 311`、`panel_id == 13` 的 hover/click、`pan_vis == 13` 绘制）。

### 3.3 交互行为说明

- **Home 底部「添加到今天」**（`act == 710`，`panel_id == 8`）：
  1. `prompt_and_add_home("添加到今天", "输入待办或日程，如「午餐 13:00」「买牛奶」「明天下午3点 看牙医」", today_day, mins, mut home_board, mut home_custom, today_day)`；
  2. 对话框返回文本 → `tidebar.home_store.parse_add(txt, today_day, mins)`（`home_store` 既有签名）；
  3. `KIND_EVENT` → `apply_event(plan, mut home_custom, today_day)` + `save_events(events_path(), home_custom)`（`events.json`），并把 `home_state.tab` 切到 `TAB_CAL`；
  4. `KIND_TODO`（含 `待办 ` 前缀/普通文本）→ `apply_add(plan, mut home_board, today_day)` + `save_board(board_path(), home_board)`（`home.json`），`home_state.tab = TAB_TODOS`；
  5. `KIND_NOTE`（`便签 ` 前缀）→ `apply_add` → `home.json` 的 `notes`；
  6. 取消/空输入/空前缀 → 返回 0，不写盘；`repaint = true` 已在点击分支尾部。
- **日历月视图面板「在选中日添加」**（`panel_id == 13`，**F2**，`VK_F2 = 113`）：
  - `panel_calendar.blood` 没有「添加」按钮 id（S1b 不改既有文件），且未改 C++ 菜单；因此用 **F2** 快捷键作为入口（`ev.kind == 8 && ev.pad == 113`，检查过 `src/` 与 `comp_host.cpp` 无其它 F2 绑定）。
  - 对话框标题 `添加到 <月>月<日>日`，提示说明相对日期以选中日为今天；解析用 `parse_add(txt, cal_state.sel_day, -1)`：`ref_day = sel_day`，`now_min = -1` 使未带日期的「15:00 看牙医」落在选中日而不会因当前时刻已过滚到次日；带「明天」的文本落选中日 + 1。
  - 新增事件后重算 `cal_occs = occs_range_with_custom(ics_text, home_custom, grid_start(cal_state), GRID_DAYS)` 并 `repaint = true`（小圆点/下半区立即出现）；待办/便签写入 `home.json`（`created_day/updated_min` 用真实 `today_day`）。
  - 可选后续（不阻塞）：在 `panel_calendar.blood` 页脚/标题加「F2 添加」提示或新增一个添加按钮 id（需改 `panel_calendar.blood` + 本补丁对应分支），或在 `comp_host.cpp` 菜单加 `cmd = 314`「在选中日添加」。

## 4. 合入后的实机验收清单（由 Hub / lead 执行；S1b 按铁律未做 GUI/交互式弹窗验证）

自动探针已覆盖：真实创建窗口与 4 个控件、EDIT 文本设置/读取（中文 UTF-8）、EDIT 子类 `WM_KEYDOWN VK_RETURN/VK_ESCAPE` → `WM_COMMAND` → `dlg_proc` → 确认/取消 → 销毁 + 子类恢复、输出截断/NUL、20 次循环 GDI/USER 句柄增量 0；MSVC 与 clang++ 双编译器通过；scratch 全套 `blood check` + `blood build` 通过。
**未自动覆盖**（需实机）：`ShowWindow`/焦点/`PeekMessage` 循环下的真实交互（中文输入法组字、鼠标点按钮、Tab 焦点轮转、窗口 ×/Alt+F4、DPI 125%/150% 下的尺寸与居中等）。

1. 合入 §2 `package.blood` + §3 `main.blood` 补丁；`blood check` → ok；`blood test`（既有 507 条不受影响）。
2. `blood build` 后运行 Tidebar：打开 Home（菜单 288）→ 点底部「添加到今天：例如「午餐 13:00」」行：
   - 弹出独立对话框（标题「添加到今天」、提示文案、输入框聚焦、确定/取消按钮；Segoe UI 14pt；居中；无任务栏按钮）；
   - 用中文输入法输入 `明天下午3点 看牙医` → 回车（或点确定）→ 对话框关闭；`%APPDATA%\Tidebar\events.json` 新增事件，Home 切到「日程」tab 并显示「15:00 看牙医」（次日）；月历面板对应日期出现小圆点；
   - 输入 `买牛奶` → 回车 → `home.json` todo 新增并切到「待办」tab；多按一次回车/普通点击无残留；
   - 输入 `便签 记住带伞` → 回车 → `home.json` notes 新增；
   - 点「取消」/按 Esc / 点窗口 × → 无新增、不写盘、面板保持打开；
   - 初始文本预填测试：手动调用 `tb_tin_run(..., init="hello", ...)` 应预填并全选（可选）；Tab 在 EDIT/确定/取消间切换；Enter 不响铃。
3. 日历月视图（菜单 311，panel 13）→ 选一天 → 按 **F2**：
   - 标题显示 `添加到 12月28日`；输入 `15:00 看牙医` → 回车 → 该日行出现 `15:00 - 16:00 看牙医` 且网格该日出现小圆点；`events.json` 新增；
   - 输入 `明天下午3点 开会` → 落在选中日 + 1；输入 `买牛奶` → 写入 `home.json`；
   - 取消/Esc → 无变化。
4. 回归：其它面板键盘输入（开始菜单/剪贴板搜索）不受影响（补丁仅新增 `panel_id == 13` 的 F2 分支与 `panel_id == 8` 的 `act == 710` 分支；未改 Esc 全局逻辑）。

## 5. 诚实边界 / 已知事项

1. **交互式弹窗未实机验证**（按铁律）：`ShowWindow`/焦点/`PeekMessage` 消息泵/输入法组字/鼠标点击未由自动探针覆盖；自动钩子走的是真实窗口创建 + EDIT 键盘子类 + `WM_COMMAND` + 销毁路径，但跳过显示与消息循环。验收清单见 §4。
2. **返回值语义**：取消/Esc/取消按钮/关窗/创建失败统一 `-1`，`0` 仅表示确定但空（任务描述中 `WM_CLOSE` 处的「视为取消结果 0」与后文明确契约冲突，按后文实现；调用方对 `<= 0` 一律忽略即可）。
3. **`GDI delta = 0` 的读法**：`GetGuiResources(GR_GDIOBJECTS)` 在两次对话框之间为 0（字体每次创建并在返回前删除、窗口已销毁）；`USER` 计数稳定为 1。判定看增量（0 ≤ 2），不依赖绝对值。
4. **`panel_calendar.blood` 未加可见 F2 提示**（S1b 文件边界为全新建，不改既有文件）；F2 入口已在契约 §3.3/§4 记录；如需可视化按钮/提示或菜单项，留给后续小改动。
5. **中文/UTF-8 编译**：`tools/verify-text-input.py` 对 clang++/g++ 传 `-finput-charset=UTF-8 -fexec-charset=UTF-8`，MSVC 回退传 `/utf-8`；`win/text_input.cpp` 自身在运行时做 UTF-8↔UTF-16 转换（`MultiByteToWideChar`/`WideCharToMultiByte`），无源码编码依赖。
6. **未运行 `tidebar.exe`**（仅 scratch `blood build` 生成 `main.exe`，未执行）。
