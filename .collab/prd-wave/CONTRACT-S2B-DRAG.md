# CONTRACT-S2B-DRAG — X-05 拖出联动：OLE 文件拖源 TU + 拖拽手势/投放模型

作者：S2（worker `s2-clip-session`，dispatch `ctx_c7365768d4e7`）
基线：`main` @ `36324ac`（已 merge S2 文件与 S5；注意 `main.blood`/`package.blood` 尚未套用 `CONTRACT-S2-CLIP.md` 的宿主补丁——本契约补丁对「未套用 S2 补丁」与「已套用 S2 补丁」**两种状态都验证通过**）。
本任务**只新增 4 个文件**，未改任何现有文件、未 push、未 merge main、未运行 `tidebar.exe` 或任何拖拽/GUI。

## 0. 交付文件与验证结果

| 文件 | 说明 |
|---|---|
| `win/drag_out.cpp` | 独立 C++20 TU，纯 Win32/OLE/shell，只 include 系统头，不 include `native.h`；导出 `tb_do_available` / `tb_do_drag_files` / `tb_do_last_effect` |
| `src/drag_out_bridge.blood` | `namespace tidebar.bridge_drag`，`extern service Native`（服务名 `tidebar.bridge_drag.Native`） |
| `src/drag_model.blood` | `namespace tidebar.drag_model`：拖出手势、投放结果决策、拖入路径解析/分类；**18 条测试**；不依赖任何 panel/Stash 模块 |
| `tools/probe_drag_compile.py` | 编译+链接 `win/drag_out.cpp` 并只运行 `--selftest`（打印 `drag_obj_link_ok`），**不调用 `tb_do_drag_files`** |

已跑验证（全部非 GUI、未启动拖拽）：

- `blood check` → `ok: check`
- `blood test -k drag_model` → `18/18 passed`；全量 `blood test` → `529/529 passed, 0 failed`
- `python tools/probe_drag_compile.py` → 编译链接 `shell32 ole32 user32` 成功；`--selftest` 输出 `drag_obj_link_ok`，exit 0（clang++ LLVM-MinGW UCRT，`-std=c++20 -O2 -Wall -Wextra` 无告警）
- `clang++ --target=x86_64-pc-windows-msvc -std=c++20 -O2 -fsyntax-only -DNDEBUG -DWINRT_LEAN_AND_MEAN win/drag_out.cpp` → 通过（MSVC/Windows SDK 10.0.26100.0 头文件）
- 契约补丁自检（临时副本，非工作树）：
  - 仅套用本契约（当前 main 状态）→ `blood check` **ok**
  - 套用 `CONTRACT-S2-CLIP.md` 后**再**套用本契约 → `blood check` **ok**
- 只读数据对象探针（临时目录、未提交、不弹窗/不拖拽/不改系统状态）：确认下面 §1.1 采用的构造方式 `SHCreateItemFromParsingName` → `SHGetIDListFromObject` → `SHCreateShellItemArrayFromIDLists` → `IShellItemArray::BindToHandler(BHID_DataObject)` 对**跨不同文件夹的 2 个文件**返回 `CF_HDROP` 且 `DragQueryFileW` 枚举出两条完整路径（含空格）；同时实测 `SHCreateDataObject(NULL, n, 绝对 PIDL)` 在本机 **不提供** `CF_HDROP`（QueryGetData=S_FALSE），因此**不要**采用该路径。

> 说明：系统 `shell32.dll` **没有导出** `SHCreateShellItemArrayFromShellItems`（已用 `llvm-readobj --coff-exports` 核实），所以多文件采用 `SHCreateShellItemArrayFromIDLists` + `BindToHandler(BHID_DataObject)`；单文件沿用 `SHCreateShellItemArrayFromShellItem`。

## 1. 固定契约

### 1.1 `win/drag_out.cpp` → `tidebar.bridge_drag.Native`（`src/drag_out_bridge.blood`）

| Blood 声明 | C 符号 | 行为 |
|---|---|---|
| `fn available() -> i32` | `int32_t tb_do_available(void)` | 返回 1（本构建内置拖源可用） |
| `fn drag_files(ptr_addr: u64, byte_len: u64) -> i32` | `int32_t tb_do_drag_files(uint64_t, uint64_t)` | 输入 UTF-8、`\n` 分隔路径（C++ 自己 trim 两侧空格/`\t`/`\r`、跳过空行与不存在的路径，单次上限 1 MiB）；`OleInitialize`（`S_OK` 配对 `OleUninitialize`、`S_FALSE` 复用；`RPC_E_CHANGED_MODE` 会再试 `CoInitializeEx(STA)`，仍失败返回 -2）→ 构造 shell `IDataObject`（`SHCreateItemFromParsingName` 每个路径 → 单个用 `SHCreateShellItemArrayFromShellItem`，多个用 `SHGetIDListFromObject` + `SHCreateShellItemArrayFromIDLists` → `BindToHandler(BHID_DataObject)`）→ `SHDoDragDrop(nullptr, obj, &drop_source, DROPEFFECT_COPY, &effect)` → 释放全部 COM 对象与 PIDL。**只提供 COPY**；**绝不删除/移动/改写源文件**。 |
| `fn last_effect() -> i32` | `int32_t tb_do_last_effect(void)` | 最近一次 `drag_files` 的 effect 位（未调用/取消为 0），可选诊断用 |

`tb_do_drag_files` 返回码：

| 返回 | 含义 | 宿主动作 |
|---|---|---|
| `> 0`（`effect & DROPEFFECT_COPY`） | 目标接受复制投放 | 保留源列表项；可提示“已复制” |
| `0` | 取消 / 目标未接受 / `effect` 不含 COPY | 保留源列表项；未接收时图标飞回原位 |
| `-1` | 参数非法（空/超长） | `OUT_FAILED` |
| `-2` | 本线程 OLE/COM 初始化失败 | `OUT_FAILED`（降级复制文本） |
| `-3` | 没有仍存在的路径（条目已失效） | `OUT_FAILED` |
| `-4` | Shell item/array/`IDataObject` 构造失败 | `OUT_FAILED` |
| `-5` | `SHDoDragDrop` 返回失败 HRESULT | `OUT_FAILED` |

实现细节：`QueryContinueDrag` 中 `fEscapePressed` 或 `GetAsyncKeyState(VK_ESCAPE)` 按下 → `DRAGDROP_S_CANCEL`；`(grfKeyState & MK_LBUTTON) == 0` → `DRAGDROP_S_DROP`；否则 `S_OK`。`GiveFeedback` 返回 `DRAGDROP_S_USEDEFAULTCURSORS`（系统默认拖拽光标，不绘制自定义拖拽图）。所有 GUID（`IID_IUnknown/IDropSource/IDataObject/IShellItem/IShellItemArray`、`BHID_DataObject`）为 TU 内本地常量，**不需要 `uuid.lib`**。

### 1.2 `tidebar.drag_model`（`src/drag_model.blood`）

- 常量：`DRAG_START_DIST = 8.0`；源类型 `SRC_CLIP=1, SRC_STASH=2, SRC_SHOT=3`；`r#move` 返回 `MOVE_NONE=0, MOVE_STARTED=1, MOVE_DRAGGING=2`；`up` 返回 `UP_NONE=0, UP_CLICK=3, UP_DRAGGED=4`；投放结果 `OUT_COPY_DONE=1, OUT_CANCELLED=2, OUT_FAILED=3`；拖入分类 `DROP_NONE=0, DROP_FOLDER=1, DROP_IMAGE=2, DROP_FILE=3`。
- `@derive(Copy) DragGesture { active, started, start_x, start_y, cur_x, cur_y, source_kind, src_id }`。
- `idle_gesture() -> DragGesture`；`press(x, y, kind, id) -> DragGesture` 只“上膛”不开始拖拽；`r#move(mut g, x, y) -> i32`：
  - **注意 Blood 把 `move` 保留为关键字**，函数声明为 `pub fn r#move(...)`，宿主调用写 **`tidebar.drag_model.r#move(mut cl_drag, ev.x, ev.y)`**。
  - 欧氏距离严格 `> 8.0` 才开始（7.9 / 8.0 返回 0；8.1 返回 1；斜向 (6,6)=8.49 返回 1、(5,6)=7.81 返回 0；任意方向）；首次越界返回 `MOVE_STARTED=1`，之后每次 `MOVE_DRAGGING=2`。
- `up(mut g) -> i32`：未开始返回 `UP_CLICK=3`（普通点击），已开始返回 `UP_DRAGGED=4`，无活动返回 0；清 `active/started`，保留 `source_kind/src_id/cur_x/cur_y` 供宿主事后读取。
- `cancel(mut g)`：清 `active/started`，**之后 `up()` 返回 0，不产生点击**；Esc / 关面板 / 拖拽结束都用它。
- `armed(g)` / `dragging(g)` 谓词。
- `drop_outcome(drag_ret: i32) -> i32`：`>0 → OUT_COPY_DONE=1`（保留原项）；`0 → OUT_CANCELLED=2`（保留原项）；`<0 → OUT_FAILED=3`（宿主提示并降级复制路径文本到剪贴板）。`outcome_fly_back(outcome) -> i32`：非 `OUT_COPY_DONE` 返回 1（供飞回动画使用，可选）。
- `paths_from_newline_text(raw) -> Vec<str>`：按 `\n` 拆、trim、去空行（CRLF、中文路径、内部空格/制表符保留）。
- `DropInput { paths: Vec<str>, x: f32, y: f32 }`；`drop_input(raw, x, y) -> DropInput`。
- `classify_drop_path(p) -> i32`（纯字符串，不碰文件系统）：末尾 `/` 或 `\`，或 basename 无 `.` → `DROP_FOLDER=1`；扩展名（basename 最后一个 `.`，大小写不敏感）为 `png jpg jpeg gif bmp webp tif tiff ico svg heic avif` → `DROP_IMAGE=2`；其它（含 `archive.tar.gz`、`.gitignore`、`file.png.txt`）→ `DROP_FILE=3`；空白 → 0。父目录名里的点不影响（`C:\v1.2\notes` → 文件夹）。
- `classify_drop_targets(paths) -> Vec<i32>`：逐项分类，与输入顺序对齐。

## 2. `package.blood` 补丁（S2b 未改 package.blood）

`c_sources` 末尾加 `"win/drag_out.cpp"`；`libs` **无需新增**（`shell32`/`ole32`/`user32` 已在 `libs`，本地 GUID 不需要 `uuid`）：

```diff
-                "win/notify_host.cpp"]
+                "win/notify_host.cpp", "win/drag_out.cpp"]
```

若 `CONTRACT-S2-CLIP.md` 的 `package.blood` 补丁已合入，则：

```diff
-                "win/notify_host.cpp", "win/clip_paste.cpp"]
+                "win/notify_host.cpp", "win/clip_paste.cpp", "win/drag_out.cpp"]
```

## 3. `src/main.blood` 精确补丁

> 行号基于 `36324ac`。若其它补丁改动了锚点，按文本套用。③ 的两段代码在 **S2 补丁前/后** 位置与文本相同，可直接套用。

### 3.1 `main()` 完整替换（防大括号错位）

**A. 当前基线（尚未加 `bridge_clip_paste`）**——完整替换 `pub fn main() -> u8 { ... }`：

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
                                                                provide { tidebar.bridge_drag.Native } {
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

**B. 若已套用 `CONTRACT-S2-CLIP.md` ②（含 `bridge_clip_paste.Native`）**——完整替换为：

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
                                                                provide { tidebar.bridge_clip_paste.Native } {
                                                                    provide { tidebar.bridge_drag.Native } {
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
}
```

`run_app` 签名（约 1073 行）在结尾 `} {` 前追加 `, tidebar.bridge_drag.Native`：

```diff
-priv fn run_app() -> u8 needs { tidebar.bridge.Win, std.sys.Env, std.mem.Arena, std.sys.Fs, tidebar.bridge_launcher.Native, tidebar.bridge_keys.Native, tidebar.bridge_clip.Native, tidebar.bridge_sysext.Native, tidebar.bridge_media.Native, tidebar.bridge_img.Native, tidebar.bridge_shot.Native, tidebar.bridge_wp.Native, tidebar.bridge_surv.Native, tidebar.bridge_sw.Native, tidebar.bridge_tray.Native, tidebar.bridge_notify.Native } {
+priv fn run_app() -> u8 needs { tidebar.bridge.Win, std.sys.Env, std.mem.Arena, std.sys.Fs, tidebar.bridge_launcher.Native, tidebar.bridge_keys.Native, tidebar.bridge_clip.Native, tidebar.bridge_sysext.Native, tidebar.bridge_media.Native, tidebar.bridge_img.Native, tidebar.bridge_shot.Native, tidebar.bridge_wp.Native, tidebar.bridge_surv.Native, tidebar.bridge_sw.Native, tidebar.bridge_tray.Native, tidebar.bridge_notify.Native, tidebar.bridge_drag.Native } {
```

（若已套用 S2 补丁，则原行已有 `, tidebar.bridge_clip_paste.Native`，在它后面再加 `, tidebar.bridge_drag.Native` 即可。）

### 3.2 状态变量（`run_app` 内，`let tm = tidebar.panel_timer.fresh_countdown(0)` 前插入；S2 补丁前后都唯一）

```diff
+    let cl_drag = tidebar.drag_model.idle_gesture()
     let tm = tidebar.panel_timer.fresh_countdown(0)
```

### 3.3 剪贴板 `panel_id == 3` 鼠标：文件行拖出（替换 `ev.kind == 1 && in_panel` 块并在 `ev.kind == 5` 前插入 `ev.kind == 3` / `ev.kind == 2`）

说明：剪贴板 `KIND_FILES` 条目的 `item.text` 就是 `\n` 分隔的原始文件路径（见 `panel_clipboard.blood` 文件头），可直接喂给 `drag_files`。非文件行（文本/图片/颜色/链接）保持原有行为完全不变（文本按下即复制并关面板；图片/文件详情按钮不变）。文件行按下改为“选中 + 上膛手势”，移动超过 8 DIP 触发 OLE 拖出；未超过则松手只保持选中（与旧行为一致：文件行本就不可复制）。

```diff
                     } else if ev.kind == 1 && in_panel {
                         let cid = tidebar.panel_clipboard.hit_sel(ev.x - pf_ev.rect.x, ev.y - pf_ev.rect.y, cl_hist, cl_query, cl_filter, cl_sel, cl_scroll)
-                        if cid >= tidebar.panel_clipboard.ID_FILTER_BASE && cid < tidebar.panel_clipboard.ID_FILTER_BASE + 4 {
+                        let cl_copy_zone = cid >= tidebar.panel_clipboard.ID_COPY_BASE && cid < tidebar.panel_clipboard.ID_COPY_BASE + 200
+                        let cl_didx = cid - tidebar.panel_clipboard.ID_COPY_BASE
+                        let cl_did = if cl_copy_zone { tidebar.panel_clipboard.action_item_id(cl_hist, cl_query, cl_filter, cl_didx) } else { 0 }
+                        let cl_dii = if cl_did != 0 { tidebar.clipboard.find_index(cl_hist, cl_did) } else { -1 }
+                        let cl_file_row = cl_dii >= 0 && cl_hist.items[cl_dii.to_u64()].kind == tidebar.clipboard.KIND_FILES
+                            && std.text.len(std.text.trim(cl_hist.items[cl_dii.to_u64()].text)) > 0
+                        if cl_file_row {
+                            // X-05 drag-out: file rows arm a gesture; releasing under 8 DIP only selects.
+                            cl_drag = tidebar.drag_model.press(ev.x, ev.y, tidebar.drag_model.SRC_CLIP, cl_didx)
+                            cl_sel = cl_didx
+                            if cl_sel >= cl_scroll + cl_vr { cl_scroll = cl_sel - cl_vr + 1 }
+                            repaint = true
+                        } else if cid >= tidebar.panel_clipboard.ID_FILTER_BASE && cid < tidebar.panel_clipboard.ID_FILTER_BASE + 4 {
                             cl_filter = cid - tidebar.panel_clipboard.ID_FILTER_BASE
                             cl_sel = 0
                             cl_scroll = 0
                             repaint = true
                         } else if cid >= 0 {
                             let cl_ret = tidebar.panel_clipboard.click(cid, mut cl_hist, cl_query, cl_filter, mins)
                             if cl_ret == tidebar.panel_clipboard.CLICK_COPIED { sm_close = true }
                             let cl_n2 = tidebar.clipboard.filter_ids(cl_hist, cl_query, cl_filter).len().to_i32()
                             let cl_cs = tidebar.panel_clipboard.detail_index(cl_sel, cl_n2)
                             cl_sel = if cl_cs < 0 { 0 } else { cl_cs }
                             cl_scroll = tidebar.panel_clipboard.clamp_scroll(cl_scroll, cl_n2)
                             repaint = true
                         }
+                    } else if ev.kind == 3 {
+                        // X-05 drag-out: crossing 8 DIP from a pressed file row starts the OLE drag.
+                        if cl_drag.active {
+                            let dg_act = tidebar.drag_model.r#move(mut cl_drag, ev.x, ev.y)
+                            if dg_act == tidebar.drag_model.MOVE_STARTED {
+                                let dg_id = tidebar.panel_clipboard.action_item_id(cl_hist, cl_query, cl_filter, cl_drag.src_id)
+                                let dg_i = tidebar.clipboard.find_index(cl_hist, dg_id)
+                                if dg_i >= 0 && cl_hist.items[dg_i.to_u64()].kind == tidebar.clipboard.KIND_FILES
+                                    && tidebar.bridge_drag.Native.available() != 0 {
+                                    let dg_paths = cl_hist.items[dg_i.to_u64()].text.clone()
+                                    let dg_cp = std.ffi.CStr.from_str(dg_paths) catch { std.Malformed {} => c"" }
+                                    let dg_ret = tidebar.bridge_drag.Native.drag_files(dg_cp.as_ptr(), dg_cp.len())
+                                    let dg_out = tidebar.drag_model.drop_outcome(dg_ret)
+                                    // COPY only: the row stays in the list on every outcome.
+                                    // Bridge failure degrades honestly to copying the paths text.
+                                    if dg_out == tidebar.drag_model.OUT_FAILED {
+                                        let dg_raw = std.bytes.of_str(dg_paths)
+                                        let _ = tidebar.bridge_clip.Native.write_text(dg_raw.view_of())
+                                    }
+                                    tidebar.drag_model.cancel(mut cl_drag)
+                                    repaint = true
+                                }
+                            }
+                        }
+                    } else if ev.kind == 2 && in_panel {
+                        if cl_drag.active {
+                            let _ = tidebar.drag_model.up(mut cl_drag)
+                            repaint = true
+                        }
                     } else if ev.kind == 5 && in_panel {
```

### 3.4 关面板时取消手势（`if sm_close { ... }` 内加一行）

```diff
                     if panel_id == 6 { pan_release_shot = true }
+                    tidebar.drag_model.cancel(mut cl_drag)
                     panel_id = 0
                     tidebar.bridge.Win.set_key_mode(0)
                     repaint = true
```

> 说明：`SHDoDragDrop` 在 `ev.kind == 3` 处理器内**同步**运行 Windows 拖循环直到松手或 Esc；期间主循环暂停（与现有同步菜单/对话框调用类似）。拖拽返回后 `cancel` 清手势；OLE 通常已消费本次 `WM_LBUTTONUP`，若事件仍入队，`ev.kind == 2` 看到 `cl_drag.active == false` 不做任何事；若指针在面板外松手，现有“面板外松开关闭面板”逻辑照常生效。

### 3.5 Stash / 截图行（通用模式；待 S6 `stash.blood`/面板合入后由 integrator 套用）

`drag_model` 与任何模块零耦合；对 Stash 面板行（文件条目）与剪贴板完全同构，只是 `source_kind` 用 `SRC_STASH`（截图文件用 `SRC_SHOT`）：

```blood
// 面板状态：let st_drag = tidebar.drag_model.idle_gesture()
// 按下文件行 idx（ev.kind == 1）：
//   st_drag = tidebar.drag_model.press(ev.x, ev.y, tidebar.drag_model.SRC_STASH, idx)
// 移动（ev.kind == 3）：
if st_drag.active {
    if tidebar.drag_model.r#move(mut st_drag, ev.x, ev.y) == tidebar.drag_model.MOVE_STARTED {
        let paths = /* 该行文件路径，'\n' 分隔 */ ""
        let cp = std.ffi.CStr.from_str(paths) catch { std.Malformed {} => c"" }
        let dret = tidebar.bridge_drag.Native.drag_files(cp.as_ptr(), cp.len())
        let out = tidebar.drag_model.drop_outcome(dret)
        if out == tidebar.drag_model.OUT_FAILED {
            let raw = std.bytes.of_str(paths)
            let _ = tidebar.bridge_clip.Native.write_text(raw.view_of())
        }
        tidebar.drag_model.cancel(mut st_drag)
        repaint = true
    }
}
// 松开（ev.kind == 2）：if st_drag.active { let _ = tidebar.drag_model.up(mut st_drag) }
// 关面板/Esc：tidebar.drag_model.cancel(mut st_drag)
```

规则：任何结果都**不删除源条目**（COPY-only）；`OUT_CANCELLED` / `OUT_FAILED` 可用 `outcome_fly_back(out) != 0` 驱动未来的“飞回原位”视觉；`OUT_FAILED` 降级把路径文本写入剪贴板。

## 4. 可选增强：接收桌面文件拖入（`WM_DROPFILES`，需 `comp_host` owner/Hub 后续实施，本契约**不要求**改 `comp_host`）

当前主窗口未调用 `DragAcceptFiles`，因此从资源管理器拖文件进 Dock 不会被接收。建议后续由 `comp_host.cpp` owner 增加（不改动本 TU）：

1. 主窗口创建时 `DragAcceptFiles(g_hwnd, TRUE)`（注意 `SetWindowLongPtr` 的 `WS_EX_ACCEPTFILES` 或直接调用均可；只在需要接收时开启更安全）。
2. `GlassWndProc` 加：
   ```cpp
   case WM_DROPFILES: {
       HDROP hd = reinterpret_cast<HDROP>(wParam);
       UINT n = DragQueryFileW(hd, 0xFFFFFFFFu, nullptr, 0);
       std::string joined;
       for (UINT i = 0; i < n; ++i) {
           wchar_t buf[1024];
           UINT len = DragQueryFileW(hd, i, buf, 1024);
           if (len == 0 || len >= 1024) continue;
           // UTF-16 -> UTF-8, append '\n' separated (see win/clipboard.cpp to_utf8)
       }
       // store joined in a small ring/static between C++ and Blood, then push event kind 10
       // with the drop point in client DIPs (GET_X_LPARAM/GET_Y_LPARAM -> / g_scale).
       DragFinish(hd);
       return 0;
   }
   ```
   新增一对小 FFI（放 `drag_out.cpp` 或 comp_host）：`tb_drop_take_text(mut out: [u8]) -> i32`（取走并清空最近一次 drop 的 UTF-8 文本）与事件格式（如 `kind = 10`，`x/y` 为 drop 点 DIP，`pad` 为本次文本长度或序号）。
3. Blood 侧接线示意（无需改 `drag_model`；`drop_take_text` 是未来需新增的 FFI，**本任务未实现**）：
   ```blood
   // ev.kind == 10 且 panel/Stash 打开时：
   let db = std.bytes.Bytes.zeroed(32768)
   let dn = tidebar.bridge_drag.Native.drop_take_text(mut db)
   if dn > 0 {
       let raw = std.text.from_utf8_lossy(db.view_range(0, dn.to_u64()))
       let di = tidebar.drag_model.drop_input(raw, ev.x, ev.y)
       let kinds = tidebar.drag_model.classify_drop_targets(di.paths)
       // 将 paths 交给 Stash（文件全部入 Stash）或按 kinds 分流到剪贴板历史（DROP_IMAGE 可 add_image 等）
       repaint = true
   }
   ```
4. 诚实边界：Windows UIPI 禁止从管理员权限窗口向非提权 Tidebar 投放（`WM_DROPFILES` 被拦截，无解，需同权限）；拖放点如落在面板外按“非面板区域”处理。

## 5. 验收清单（Hub/lead 实机，安静环境）

1. `blood check` 通过；`blood test -k drag_model` 18/18；`python tools/probe_drag_compile.py` 输出 `PASS build` + `drag_obj_link_ok` + `PASS --selftest`。
2. 构建（`blood build`）成功且 PE 导入无新增第三方 DLL（仅系统 `shell32/ole32/user32` 原有导入）。
3. 实机（只读观察，不修改用户文件）：
   - 复制真实存在的文件（资源管理器 Ctrl+C）→ 打开剪贴板面板 → 在文件行按住拖动超过 8 DIP：出现系统拖拽光标；拖到记事本/聊天输入框/资源管理器文件夹松手 → 目标收到文件副本；
   - 原地松开（<8 DIP）：仅选中该行，不开始拖拽、不报错；
   - 拖出后按 Esc 取消：返回 `0`，剪贴板历史中的文件行仍保留；
   - 拖动条目源文件已被删除/移动：返回 `-3`，不会崩溃、不弹拖拽循环（面板保持原样，剪贴板被写入路径文本作为降级提示）；
   - 文本/图片/颜色/链接行行为与之前完全一致；
   - 拖动期间 UI 暂停属预期（同步 `SHDoDragDrop`），拖动结束恢复；Esc 仍可关闭面板并取消手势。
4. 回归：`blood test` 全量（含 `drag_model` 18 条）通过。

## 6. 已知边界（诚实说明）

- **同步拖循环**：`tb_do_drag_files` 内 `SHDoDragDrop` 阻塞调用线程（Windows 标准模态拖拽）。宿主在事件处理中直接调用即可；拖动期间面板不重绘/不响应其他输入，拖完恢复。若未来要求拖动时 Dock 仍动画，需要把调用放到独立线程（Smooth 的做法），本 TU 的 COM 公寓初始化已支持在工作线程调用（`OleInitialize` 成功即配对卸载），但 Blood 侧结果回传需另行设计。
- **无自定义拖拽图 / 飞回动画**：`GiveFeedback` 返回 `DRAGDROP_S_USEDEFAULTCURSORS`，由系统/目标绘制拖拽提示（多数目标只显示复制光标，不显示缩略图）；`drag_model.outcome_fly_back` 已为未来飞回动画预留判定，但本任务不做新 surface 绘制。
- **仅文件拖出**：`win/drag_out.cpp` 只导出 `tb_do_drag_files`（CF_HDROP，COPY-only）；文本 `CF_UNICODETEXT` / 图片拖出（X-05 提到的文本/图片条目拖进任意程序）不在 S2b 范围，需在 `win/drag_out.cpp` 追加 `tb_do_drag_text` / `tb_do_drag_image`（或扩展 `IDataObject`），契约留出接口位但未实现，避免夸大。
- **不存在的路径被跳过**：`drag_files` 先 `GetFileAttributesW` 过滤掉已失效路径；全部失效返回 `-3`（宿主据 `OUT_FAILED` 降级写入路径文本）。这满足“原文件被移动时提示失效而非崩溃”。
- **`r#move` 命名**：Blood 关键字 `move` 不能直接用作函数名；委托要求的行为由 `pub fn r#move` 实现，调用需带 raw 前缀（已验证 `blood check`/测试通过）。
- **鼠标捕获**：`win/input.cpp` 在 `WM_LBUTTONDOWN` 时对 Dock 窗口调用了 `SetCapture`，`WM_LBUTTONUP` 才释放。标准 OLE `DoDragDrop` 自身维护拖管循环与目标枚举，预期不受影响；若实机发现拖拽期间目标高亮异常，可由 `comp_host` owner 暴露一个 `ReleaseCapture` 小 FFI 并在调用 `drag_files` 前调用（属可选微调，不改本契约签名）。
- **未实机拖拽**：按铁律（非 Hub 禁止 GUI/模拟输入/真实拖放），本任务只做了编译链接、`--selftest`、纯函数单测与只读 COM 探针验证；真实拖放循环等待 Hub 实机验收。

## 7. 交付记录

- 分支：`TryWorld2026/s2-clip-session`，commit `357ef8b` —— 只含 4 个新文件：`win/drag_out.cpp`、`src/drag_out_bridge.blood`、`src/drag_model.blood`、`tools/probe_drag_compile.py`（未改任何现有文件，未 push / 未 merge main）。
- 全量 `blood test`：`529/529 passed, 0 failed`（工作树，2026-12-29 03:14）；`blood check` ok；`python tools/probe_drag_compile.py` → `PASS build` + `drag_obj_link_ok` + `PASS --selftest exit=0`。
- 剩余：integrator 合入 §2/§3 补丁（package.blood + main.blood）；S6 Stash 面板合入后按 §3.5 通用模式接入 `SRC_STASH`；可选 §4 `WM_DROPFILES` 由 comp_host owner 后续实施；最后 Hub 按 §5 实机验收。
