# CONTRACT-S2-CLIP — S2 剪贴板图片/文件入历史、Ctrl+P 固定、Ctrl+Enter 仅复制与“回粘贴”会话

基线：`main` @ `7886c88`。S2 工作树只新增/修改了下面 4 个自有文件，**未改** `main.blood`、`package.blood`、`clipboard.blood`、`clipboard_bridge.blood`、`bridge.blood`、`comp_host.cpp`、`native.h`。

## 0. 交付文件与验证结果

| 文件 | 状态 | 说明 |
|---|---|---|
| `win/clip_paste.cpp` | 新增 | 纯 Win32 `user32.dll` 小 TU（无 CRT 堆、无 `native.h`、无状态），导出 `tb_cp_*` |
| `src/clip_paste_bridge.blood` | 新增 | `namespace tidebar.bridge_clip_paste`，`extern service Native` |
| `src/clip_session.blood` | 新增 | `namespace tidebar.clip_session`：`PasteSession` 状态机、`resolve_key`、`fnv1a_hex`/`image_digest`/`route_kind`、`poll_and_capture` |
| `src/panel_clipboard.blood` | 修改 | 新增 `draw2`（完整键帽条）、`slot_of_id`；旧 `draw` 签名/视觉/`hit_sel`/`click`/id 语义完全不变 |

已跑验证（本工作树，未运行 `tidebar.exe`、未做任何 GUI/系统状态操作）：

- `blood check` → `ok: check`
- `blood test -k clip_session` → `passed=14 failed=0`
- `blood test -k panel_clipboard` → `passed=22 failed=0`
- `blood test -k clip`（clipboard + clipboard_bridge + panel_clipboard + clip_session）→ `passed=59 failed=0`
- `clang++ -std=c++20 -O2 -fsyntax-only -Wall -Wextra win/clip_paste.cpp` → 通过（exit 0，无告警）
- `clang++ -std=c++20 -O2 -fsyntax-only --target=x86_64-pc-windows-msvc win/clip_paste.cpp` → 通过（exit 0）
- 全量 `blood test` 见文末“交付记录”一节。

## 1. 固定 ABI 契约（勿改）

### 1.1 `tidebar.bridge_clip_paste.Native`（`src/clip_paste_bridge.blood`）

| Blood 声明 | C 符号 | 行为 |
|---|---|---|
| `fn foreground() -> u64` | `uint64_t tb_cp_foreground(void)` | `GetForegroundWindow()` 的 HWND 地址；无前台窗口为 0 |
| `fn set_foreground(hwnd: u64) -> i32` | `int32_t tb_cp_set_foreground(uint64_t)` | `IsWindow` 校验、最小化则 `SW_RESTORE`、`AttachThreadInput`（当前线程/前台线程/目标线程）后 `SetForegroundWindow` + `BringWindowToTop` + `SetActiveWindow`，再 detach。**不发送任何按键**。成功 1，失败 0 |
| `fn keys_idle() -> i32` | `int32_t tb_cp_keys_idle(void)` | `GetAsyncKeyState & 0x8000` 检查 `VK_CONTROL/SHIFT/MENU/RETURN/ESCAPE` 及 L/R 变体，全部松开返回 1，否则 0 |
| `fn send_ctrl_v() -> i32` | `int32_t tb_cp_send_ctrl_v(void)` | `SendInput`：Ctrl down、`'V'` down、`'V'` up、Ctrl up（`KEYEVENTF_KEYUP`），返回实际插入事件数（正常 4） |
| `fn app_msg() -> i32` | `int32_t tb_cp_app_msg(void)` | `WM_APP + 0x61`（`0x8061`，不与现有 `WM_APP+0x51` 冲突），可选供宿主私有消息用 |

### 1.2 `tidebar.clip_session`（`src/clip_session.blood`）

- `PasteSession`（`@derive(Copy)`）：`active: bool, target_hwnd: u64, stage: i32, tries_left: i32, waited_ms: i32, fail_reason: i32`。
- `stage`：`ST_IDLE=0 → ST_COPYING=1 → ST_FOCUSING=2 → ST_WAIT_KEYS=3 → ST_SENDING=4 → ST_DONE=5`；异常为 `ST_ABORT_COPY_ONLY=6`。
- `fail_reason`：`0` 无；`1` 窗口无效/无前窗/写入未完成；`2` 焦点正确但按键按住超时；`3` 前台窗口未切回目标。
- 动作码（`step()` 返回值）：`ACT_NONE=0, ACT_SET_FG=1, ACT_CTRL_V=2, ACT_DONE=3, ACT_ABORT=4`。
- 纯函数：`idle_session()`, `start_paste(prev_hwnd)`, `on_written(mut s)`, `abort_copy(mut s, reason)`, `step(mut s, now_fg, keys_idle, dt_ms) -> i32`（`is_active`/`finished` 为模块内测试辅助，`priv`）。
- 时序：`start_paste` → 宿主 `write_text` → `on_written` → 第一次 `step` 返回 `ACT_SET_FG`（仅一次，进入 `ST_WAIT_KEYS`）；仅当 `now_fg == target_hwnd && keys_idle && tries_left > 0` 才返回 `ACT_CTRL_V`（进入 `ST_SENDING`，`tries_left` 归 0）；下一 tick 返回 `ACT_DONE`（`active=false`）。`waited_ms` 超过 `PASTE_TIMEOUT_MS=2000` 时返回 `ACT_ABORT`（`active=false`，剪贴板内容保留）。`start_paste(0)`、写入失败 `abort_copy`、COPYING 阶段卡住 >2000ms 都降级为 `ACT_ABORT`。
- 键位解析：`resolve_key(vk, ctrl, shift)` → `K_NONE=0, K_COPY_PASTE=1（Enter 无 Ctrl）, K_COPY_ONLY=2（Ctrl+Enter）, K_PIN=3（Ctrl+P，vk=80）, K_FILTER_NEXT=4（Tab/Ctrl+Tab，vk=9）, K_DELETE=5（vk=46）, K_UP=6（vk=38）, K_DOWN=7（vk=40）`。**Ctrl+Enter 只返回 `K_COPY_ONLY`，绝不进入粘贴会话**。
- 摄入：`poll_and_capture(mut h: tidebar.clipboard.History, last_seq: i64, now_min: i32, src_name: str) -> (i64, i32)`，`needs { tidebar.bridge_clip.Native }`。读 `seq()`，未变返回 `(last_seq, 0)`；变了按 `route_kind(has_files, has_image, 1)` 路由：文件（`read_files` 32768B → `add_files`）→ 图片（`image_bytes` → `image_allowed` 20MB 上限 → `read_image_png` → `image_digest` = `"<字节数>-<fnv1a64 16位小写hex>"` → `add_image`）→ 文本（`read_text` 8192B → `add_text`）。返回 `(new_seq, captured_id)`，`captured_id=0` 表示未新增/被拒。`src_name` 为空时自动读 `source_exe()`（260B）。图片/文件只在内存，不落盘；`clipboard.add_*` 已自带 200 条上限与去重。
- 面板辅助：`panel_clipboard.slot_of_id(h, query, filter, id) -> i32`（`action_item_id` 的逆映射，Ctrl+P 后保持选中项）。
- 绘制：`panel_clipboard.draw(...)` 保持原签名与原页脚（`↑↓ 选择 · Enter 复制 · Esc 关闭`，与未打补丁的 main 一致，**不假承诺**）；新增 `panel_clipboard.draw2(...)` 同签名，页脚为 `↑↓ 选择 · Enter 粘贴 · Ctrl+Enter 复制 · Ctrl+P 固定 · Del 删除 · Esc 关闭`（单元测试断言不与右侧 “N 项” 重叠，最右端 < 580 DIP）。

## 2. `package.blood` 补丁（S2 未改 package.blood，由 lead/integrator 合并）

在 `c_sources` 数组末尾加入 `"win/clip_paste.cpp"`（只加这一项，其它 worker 的 C++ 文件由整合者一起合入）：

```diff
-                "win/notify_host.cpp"]
+                "win/notify_host.cpp", "win/clip_paste.cpp"]
```

无需新增 `libs`（`user32` 已在 `libs`），`symbols: ["tb_*"]` 已覆盖 `tb_cp_*`。

## 3. `src/main.blood` 精确补丁（按锚点文本粘贴；行号为基线 7886c88）

> 若其它 worker（Hub）已改 `main.blood`，请按锚点文本套用，不要按行号硬贴。所有补丁都放在 `run_app()` 内，除 ② 外。

### ② 顶部 `provide` 与 `run_app` 的 `needs`

`main()`（约 39-41 行）最深层 `bridge_notify` 内再嵌套一层：

```diff
                                                             provide { tidebar.bridge_notify.Native } {
-                                                                return run_app()
+                                                                provide { tidebar.bridge_clip_paste.Native } {
+                                                                    return run_app()
+                                                                }
                                                             }
```

`run_app` 签名（约 1073 行）末尾追加 `, tidebar.bridge_clip_paste.Native`：

```diff
-priv fn run_app() -> u8 needs { tidebar.bridge.Win, std.sys.Env, std.mem.Arena, std.sys.Fs, tidebar.bridge_launcher.Native, tidebar.bridge_keys.Native, tidebar.bridge_clip.Native, tidebar.bridge_sysext.Native, tidebar.bridge_media.Native, tidebar.bridge_img.Native, tidebar.bridge_shot.Native, tidebar.bridge_wp.Native, tidebar.bridge_surv.Native, tidebar.bridge_sw.Native, tidebar.bridge_tray.Native, tidebar.bridge_notify.Native } {
+priv fn run_app() -> u8 needs { tidebar.bridge.Win, std.sys.Env, std.mem.Arena, std.sys.Fs, tidebar.bridge_launcher.Native, tidebar.bridge_keys.Native, tidebar.bridge_clip.Native, tidebar.bridge_sysext.Native, tidebar.bridge_media.Native, tidebar.bridge_img.Native, tidebar.bridge_shot.Native, tidebar.bridge_wp.Native, tidebar.bridge_surv.Native, tidebar.bridge_sw.Native, tidebar.bridge_tray.Native, tidebar.bridge_notify.Native, tidebar.bridge_clip_paste.Native } {
```

### 状态变量（约 1295-1299 行 `cl_query/cl_filter/cl_sel/cl_scroll` 之后）

```diff
     let cl_query = ""
     let cl_filter: i32 = 0
     let cl_sel: i32 = 0
     let cl_scroll: i32 = 0
+    let cl_prev_hwnd: u64 = 0
+    let cl_paste = tidebar.clip_session.idle_session()
```

### ③ 替换 400ms watcher（约 1404-1423 行）

```diff
-        // C-08 clipboard watcher: new text clips land in the in-memory history.
+        // C-08 clipboard watcher: text, image and file clips land in the in-memory history.
+        // poll_and_capture() returns (new_seq, captured_id) and resolves the source exe itself.
+        // Skipped while a paste-back session is in flight so our own write is not re-ingested.
         cl_ms += dt_ms
-        if cl_ms >= 400 {
+        if cl_ms >= 400 && !cl_paste.active {
             cl_ms = 0
-            let ns = tidebar.bridge_clip.Native.seq()
-            if ns != cl_seq {
-                cl_seq = ns
-                if tidebar.bridge_clip.Native.has_files() == 0 && tidebar.bridge_clip.Native.has_image() == 0 {
-                    let ttb = std.bytes.Bytes.zeroed(8192)
-                    let ttn = tidebar.bridge_clip.Native.read_text(mut ttb)
-                    if ttn > 0 {
-                        let ttxt = std.text.from_utf8_lossy(ttb.view_range(0, ttn.to_u64()))
-                        let ssb = std.bytes.Bytes.zeroed(260)
-                        let ssn = tidebar.bridge_clip.Native.source_exe(mut ssb)
-                        let ssrc = if ssn > 0 { std.text.from_utf8_lossy(ssb.view_range(0, ssn.to_u64())) } else { "" }
-                        let _ = tidebar.clipboard.add_text(mut cl_hist, ttxt, ssrc, mins)
-                    }
-                }
+            let (cl_seq2, cl_id2) = tidebar.clip_session.poll_and_capture(mut cl_hist, cl_seq, mins, "")
+            if cl_seq2 != cl_seq {
+                cl_seq = cl_seq2
+                if cl_id2 != 0 { repaint = true }
             }
         }
```

### 面板打开处记录“先前窗口”

**A. Win+V 全局热键**（约 1476-1488 行）：必须在 `set_key_mode(1)` **之前**取前台窗口，`set_key_mode(1)` 会把 Tidebar 设为前台；把 `set_key_mode(1)` 之后的新前台与之前比较，相等则说明没有可回粘贴的目标（置 0，Enter 仍复制但不发键）。

```diff
                     tidebar.hotkeys.Intent.WinV => {
+                        // X-05: remember the window the user was in before Tidebar takes focus.
+                        // set_key_mode(1) makes Tidebar foreground, so pre_fg == own_fg means
+                        // there is no other window to paste back into (copy-only fallback).
+                        let pre_fg = tidebar.bridge_clip_paste.Native.foreground()
+                        cl_paste = tidebar.clip_session.idle_session()
                         panel_id = 3
                         panel_w = tidebar.panel_clipboard.W
                         panel_h = tidebar.panel_clipboard.H
                         prev_on = false
                         ov_on = false
                         cl_query = ""
                         cl_filter = 0
                         cl_sel = 0
                         cl_scroll = 0
                         tidebar.bridge.Win.set_key_mode(1)
+                        let own_fg = tidebar.bridge_clip_paste.Native.foreground()
+                        cl_prev_hwnd = if pre_fg != 0 && pre_fg != own_fg { pre_fg } else { 0 }
                         repaint = true
                     }
```

**B. 菜单 `cmd == 282`**（约 2007-2018 行）与 **C. Quick 面板 `qid == 900`**（约 2198-2207 行）：这两条是鼠标点击打开，前台只能是 Tidebar 自己，明确置 0（复制仍正常，Enter 降级为仅复制）。

`cmd == 282`：

```diff
                     } else if cmd == 282 {
                         panel_id = 3
                         panel_w = tidebar.panel_clipboard.W
                         panel_h = tidebar.panel_clipboard.H
                         prev_on = false
                         ov_on = false
                         cl_query = ""
                         cl_filter = 0
                         cl_sel = 0
                         cl_scroll = 0
+                        cl_prev_hwnd = 0
+                        cl_paste = tidebar.clip_session.idle_session()
                         tidebar.bridge.Win.set_key_mode(1)
                         repaint = true
```

`qid == 900`：

```diff
                         if qid == 900 {
                             panel_id = 3
                             panel_w = tidebar.panel_clipboard.W
                             panel_h = tidebar.panel_clipboard.H
                             cl_query = ""
                             cl_filter = 0
                             cl_sel = 0
                             cl_scroll = 0
+                            cl_prev_hwnd = 0
+                            cl_paste = tidebar.clip_session.idle_session()
                             tidebar.bridge.Win.set_key_mode(1)
                             repaint = true
```

### ④ 替换 `panel_id == 3` 键盘分支（约 2248-2316 行，整段替换）

保持 `ev.kind == 9` 文本输入、`ev.kind == 1` 鼠标点击与 `ev.kind == 5` 滚轮逻辑不变；键盘分支改为 `resolve_key` 分发：`Ctrl+Enter` 仅复制并关面板（绝不启动粘贴会话）；`Enter` 复制后启动 `PasteSession` 并关面板；`Ctrl+P` 固定并保持选中项；`Tab/Ctrl+Tab` 切过滤；`Del` 删除；`↑↓` 选择；`Backspace` 删搜索字符。

```diff
                 } else if panel_id == 3 {
                     let cl_n = tidebar.clipboard.filter_ids(cl_hist, cl_query, cl_filter).len().to_i32()
                     let cl_vr = tidebar.panel_clipboard.visible_rows()
                     if ev.kind == 9 {
                         if ev.wheel >= 32 {
                             cl_query = tidebar.panel_start.push_cp(cl_query, ev.wheel)
                             cl_sel = 0
                             cl_scroll = 0
                             repaint = true
                         }
                     } else if ev.kind == 8 {
                         let vk = ev.pad
-                        if vk == 8 {
-                            if std.text.len(cl_query) > 0 {
-                                cl_query = tidebar.panel_start.drop_last_cp(cl_query)
-                                cl_sel = 0
-                                cl_scroll = 0
-                                repaint = true
-                            }
-                        } else if vk == 38 {
-                            if cl_n > 0 {
-                                if cl_sel > 0 { cl_sel -= 1 } else { cl_sel = cl_n - 1 }
-                                if cl_sel < cl_scroll { cl_scroll = cl_sel }
-                                repaint = true
-                            }
-                        } else if vk == 40 {
-                            if cl_n > 0 {
-                                if cl_sel + 1 < cl_n { cl_sel += 1 } else { cl_sel = 0 }
-                                if cl_sel >= cl_scroll + cl_vr { cl_scroll = cl_sel - cl_vr + 1 }
-                                repaint = true
-                            }
-                        } else if vk == 13 {
-                            if cl_n > 0 {
-                                let _ = tidebar.panel_clipboard.click(100 + cl_sel, mut cl_hist, cl_query, cl_filter, mins)
-                                sm_close = true
-                            }
-                        } else if vk == 46 {
-                            if cl_n > 0 {
-                                let _ = tidebar.panel_clipboard.click(tidebar.panel_clipboard.ID_DEL_BASE + cl_sel, mut cl_hist, cl_query, cl_filter, mins)
-                                let cl_n2 = tidebar.clipboard.filter_ids(cl_hist, cl_query, cl_filter).len().to_i32()
-                                let cl_cs = tidebar.panel_clipboard.detail_index(cl_sel, cl_n2)
-                                cl_sel = if cl_cs < 0 { 0 } else { cl_cs }
-                                cl_scroll = tidebar.panel_clipboard.clamp_scroll(cl_scroll, cl_n2)
-                                repaint = true
-                            }
-                        }
+                        let cl_ctrl = tidebar.bridge.Win.key_down(17) != 0
+                        let cl_shift = tidebar.bridge.Win.key_down(16) != 0
+                        let kact = tidebar.clip_session.resolve_key(vk, cl_ctrl, cl_shift)
+                        if kact == tidebar.clip_session.K_UP {
+                            if cl_n > 0 {
+                                if cl_sel > 0 { cl_sel -= 1 } else { cl_sel = cl_n - 1 }
+                                if cl_sel < cl_scroll { cl_scroll = cl_sel }
+                                repaint = true
+                            }
+                        } else if kact == tidebar.clip_session.K_DOWN {
+                            if cl_n > 0 {
+                                if cl_sel + 1 < cl_n { cl_sel += 1 } else { cl_sel = 0 }
+                                if cl_sel >= cl_scroll + cl_vr { cl_scroll = cl_sel - cl_vr + 1 }
+                                repaint = true
+                            }
+                        } else if kact == tidebar.clip_session.K_FILTER_NEXT {
+                            cl_filter = tidebar.clipboard.next_filter(cl_filter)
+                            cl_sel = 0
+                            cl_scroll = 0
+                            repaint = true
+                        } else if kact == tidebar.clip_session.K_PIN {
+                            if cl_n > 0 {
+                                let pid = tidebar.panel_clipboard.action_item_id(cl_hist, cl_query, cl_filter, cl_sel)
+                                if pid != 0 {
+                                    let _ = tidebar.panel_clipboard.toggle_pin_at(mut cl_hist, cl_query, cl_filter, cl_sel)
+                                    let cl_n2 = tidebar.clipboard.filter_ids(cl_hist, cl_query, cl_filter).len().to_i32()
+                                    let nslot = tidebar.panel_clipboard.slot_of_id(cl_hist, cl_query, cl_filter, pid)
+                                    cl_sel = if nslot < 0 { 0 } else if nslot >= cl_n2 { cl_n2 - 1 } else { nslot }
+                                    cl_scroll = tidebar.panel_clipboard.clamp_scroll(cl_scroll, cl_n2)
+                                    repaint = true
+                                }
+                            }
+                        } else if kact == tidebar.clip_session.K_DELETE {
+                            if cl_n > 0 {
+                                let _ = tidebar.panel_clipboard.click(tidebar.panel_clipboard.ID_DEL_BASE + cl_sel, mut cl_hist, cl_query, cl_filter, mins)
+                                let cl_n2 = tidebar.clipboard.filter_ids(cl_hist, cl_query, cl_filter).len().to_i32()
+                                let cl_cs = tidebar.panel_clipboard.detail_index(cl_sel, cl_n2)
+                                cl_sel = if cl_cs < 0 { 0 } else { cl_cs }
+                                cl_scroll = tidebar.panel_clipboard.clamp_scroll(cl_scroll, cl_n2)
+                                repaint = true
+                            }
+                        } else if kact == tidebar.clip_session.K_COPY_ONLY {
+                            // Ctrl+Enter: copy only, never paste back into another window.
+                            if cl_n > 0 {
+                                let cret = tidebar.panel_clipboard.click(100 + cl_sel, mut cl_hist, cl_query, cl_filter, mins)
+                                if cret == tidebar.panel_clipboard.CLICK_COPIED { sm_close = true }
+                            }
+                        } else if kact == tidebar.clip_session.K_COPY_PASTE {
+                            // Enter: copy, close the panel, then paste into the previous window.
+                            if cl_n > 0 {
+                                cl_paste = tidebar.clip_session.start_paste(cl_prev_hwnd)
+                                let cret = tidebar.panel_clipboard.click(100 + cl_sel, mut cl_hist, cl_query, cl_filter, mins)
+                                if cret == tidebar.panel_clipboard.CLICK_COPIED {
+                                    tidebar.clip_session.on_written(mut cl_paste)
+                                    sm_close = true
+                                } else {
+                                    tidebar.clip_session.abort_copy(mut cl_paste, tidebar.clip_session.FAIL_BAD_WINDOW)
+                                    cl_paste = tidebar.clip_session.idle_session()
+                                }
+                            }
+                        } else if vk == 8 {
+                            if std.text.len(cl_query) > 0 {
+                                cl_query = tidebar.panel_start.drop_last_cp(cl_query)
+                                cl_sel = 0
+                                cl_scroll = 0
+                                repaint = true
+                            }
+                        }
                     } else if ev.kind == 1 && in_panel {
                         ... （原样保留鼠标点击整段，不改） ...
                     } else if ev.kind == 5 && in_panel {
                         ... （原样保留滚轮整段，不改） ...
                     }
```

> 说明：`Enter` 在图片/文件（`click` 返回 `CLICK_NONE`，不可复制）时不再像旧代码那样无条件关面板，而是保持打开（诚实反馈）；文本条目行为与旧版一致：写入剪贴板 + 关面板。`Ctrl+Enter` 完全不会调用 `start_paste`。

### 主循环每 tick 驱动粘贴会话（插在 `if sm_close { ... }` 之后、`// Drag-out cancel (A-06)` 之前，约 2627 行）

```diff
                 if sm_close {
                     ...
                     panel_id = 0
                     tidebar.bridge.Win.set_key_mode(0)
                     repaint = true
                 }
             }
         }
 
+        // X-05 paste-back session tick: one focus request, wait until keys are released and
+        // the previous window owns the foreground, then send Ctrl+V. Timeout => copy only.
+        if cl_paste.active {
+            let cp_fg = tidebar.bridge_clip_paste.Native.foreground()
+            let cp_idle = tidebar.bridge_clip_paste.Native.keys_idle() != 0
+            let cp_act = tidebar.clip_session.step(mut cl_paste, cp_fg, cp_idle, dt_ms)
+            if cp_act == tidebar.clip_session.ACT_SET_FG {
+                let _ = tidebar.bridge_clip_paste.Native.set_foreground(cl_paste.target_hwnd)
+            } else if cp_act == tidebar.clip_session.ACT_CTRL_V {
+                let _ = tidebar.bridge_clip_paste.Native.send_ctrl_v()
+            }
+        }
+
         // Drag-out cancel (A-06): Esc restores the pulled window to its original rectangle.
```

### 主循环等待时间（约 3322 行）：粘贴会话期间 16ms 轮询键松开

```diff
-        let idle_ms: i32 = if animating || repaint || lift_moving { 16 } else if prev_on || ov_on || panel_id != 0 { 50 } else if auto_hide != 0 { if shown { 90 } else { 60 } } else if rnear { 120 } else { 250 }
+        let idle_ms: i32 = if animating || repaint || lift_moving || cl_paste.active { 16 } else if prev_on || ov_on || panel_id != 0 { 50 } else if auto_hide != 0 { if shown { 90 } else { 60 } } else if rnear { 120 } else { 250 }
```

### ⑤ `draw2` 切换点（约 3261 行）

**必须在 ③④ 补丁全部生效后再切**；未打补丁前保持 `draw`（旧键帽与旧行为一致，不假承诺）。

```diff
                 } else if pan_vis == 3 {
-                    tidebar.panel_clipboard.draw(pf_vis.rect.x, pf_vis.rect.y, p, cl_hist, cl_query, cl_filter, mins, cl_sel, cl_scroll)
+                    tidebar.panel_clipboard.draw2(pf_vis.rect.x, pf_vis.rect.y, p, cl_hist, cl_query, cl_filter, mins, cl_sel, cl_scroll)
```

## 4. 整合后验收清单（Hub / lead 在安静环境执行）

1. `blood check` 通过；`blood test` 全量通过（预期在原 482 基础上 +16 条：clip_session 14 条 + panel_clipboard 新增 2 条）。
2. 构建成功且 PE 导入不含新增第三方 DLL（`clip_paste.cpp` 仅用 `user32` 的 `GetForegroundWindow/IsWindow/IsIconic/ShowWindow/GetCurrentThreadId/GetWindowThreadProcessId/AttachThreadInput/SetForegroundWindow/BringWindowToTop/SetActiveWindow/GetAsyncKeyState/MapVirtualKeyW/SendInput`）。
3. 实机（只读观察即可，勿破坏用户状态）：
   - 在记事本/浏览器复制一段文本 → 等 ≥400ms 打开剪贴板历史，可见新条目；复制一张截图 → 历史出现 “图片 · N KB” 条目；在资源管理器复制文件 → 历史出现文件名条目。
   - `Win+V` 打开面板 → `Ctrl+Enter`：条目关闭、剪贴板为该文本、**原窗口不出现粘贴**。
   - `Win+V` 打开面板 → `Ctrl+P`：固定圆点变亮且条目浮到“固定 N”分组，选中跟随；再按取消固定。
   - `Win+V` 打开面板 → `Tab` / `Ctrl+Tab`：过滤在 全部→图片→文本→文件 间循环。
   - `Win+V` 打开面板 → `Enter`（文本条目）：面板关闭，先前窗口回到前台并收到一次 Ctrl+V（若用户仍按住 Enter/Ctrl 则等全部松开后再发；2 秒内未满足则只保留剪贴板内容、不发送）。
   - 通过点击打开面板再按 `Enter`：等同旧行为，仅复制并关闭，不发送按键（`cl_prev_hwnd == 0` 的诚实降级）。
   - 面板页脚显示 `↑↓ 选择 · Enter 粘贴 · Ctrl+Enter 复制 · Ctrl+P 固定 · Del 删除 · Esc 关闭` 且不压住右侧 “N 项”。

## 5. 已知边界与诚实说明

- **无键盘驱动的“先前窗口”**：Tidebar 没有向外暴露自身 HWND 的 FFI，Win+V 路径用“`set_key_mode(1)` 前后 `foreground()` 是否变化”判定目标；若 Tidebar 本就在前台（用户刚点过 Dock 又按 Win+V），目标判为 0，Enter 自动降级为仅复制（不误粘贴回 Tidebar 自身）。鼠标点击打开面板同理只复制。
- **Enter 抬起键**：焦点切换发生在 Enter keydown 时被 Tidebar 消费之后，目标窗口最多看到 Enter 的 keyup（多数应用不处理单独 keyup）；`keys_idle()` 仍把 `VK_RETURN`/`VK_ESCAPE`/Ctrl/Shift/Alt 纳入等待，避免 Ctrl 卡键导致 `Ctrl+V` 变成 `V`。
- **粘贴会话期间 watcher 暂停**：`!cl_paste.active` 跳过 400ms 摄入，避免把回粘贴写回剪贴板的同一文本再次入历史；会话结束（最长约 2s 或下一次 tick）后恢复正常轮询。
- **图片/文件粘贴回剪贴板**：现有 `bridge_clip` 只有 `write_text`，因此图片/文件条目仍不可写回（`panel_clipboard.can_copy` 维持仅文本），图片/文件仅“入历史并可查看/固定/删除”。如需写回图片/文件，请另开 `win/clipboard.cpp` 任务（不在 S2 写权限内）。
- **不写 package.blood**：遵守单写者规则，`win/clip_paste.cpp` 未加入 `c_sources` 时，`clip_paste_bridge.blood` 仅停留在声明层，`blood check`/现有测试不受影响；但若执行 `blood build` 且 main 已引用 `tidebar.bridge_clip_paste.Native` 而漏加 `c_sources`，链接会缺 `tb_cp_*` 符号 —— 请确保 ① 与 ② 同时合入。
- **`blood lint --dead`**：`clip_session.blood` 的 `poll_and_capture`、`panel_clipboard.draw2` 等 pub 入口在 main 补丁合入前对入口不可达；合入 ③④⑤ 后即全部可达。若只跑 `blood check`/`blood test` 无影响。

## 6. 交付记录

- 分支：`TryWorld2026/s2-clip-session`，commit `74fdea6` —— 只含 `win/clip_paste.cpp`、`src/clip_paste_bridge.blood`、`src/clip_session.blood`、`src/panel_clipboard.blood`（未改 `package.blood`、`main.blood`；未 push、未 merge main）。
- 工作树全量 `blood test`：`498/498 passed, 0 failed`（基线 482 + 本任务新增 16 条：clip_session 14 + panel_clipboard 2）。
- 契约自检：把 §2、§3 全部补丁套用到基线的临时副本（不在工作树、未运行 GUI）后，`blood check` → `ok: check`，`blood test` → `498/498 passed`，`blood test -k clip` → `59/59`。
- 剩余：等待 integrator/Hub 合入 §2/§3 补丁并由 Hub 在安静环境按 §4 实机验收。
