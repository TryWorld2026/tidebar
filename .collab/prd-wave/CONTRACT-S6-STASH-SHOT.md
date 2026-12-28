# CONTRACT — S6：Stash 暂存架（C-09）+ 截图涂鸦标注（E-04 标注部分 / X-05 数据准备）

基线：`main` @ `7886c88`。本工作树只新增 3 个文件（`src/stash.blood`、`src/panel_stash.blood`、`src/shot_annotate.blood`），**未修改** `main.blood` / `win/*` / `package.blood` / `bridge*.blood`。需要 integrator 落地的内容全部在本文件给出可直接粘贴的补丁。

分配资源：`panel_id = 14`（Stash）、菜单 `cmd = 312`（Stash）、surface 沿用 11（面板宿主）。

---

## 0. 交付内容速览

| 文件 | namespace | 内容 | 测试 |
|---|---|---|---|
| `src/stash.blood` | `tidebar.stash` | `StashItem` / `Stash`（最长 60）、`stash_add` 去重刷新并移到最新、pin / remove / clear_unpinned、`stash_order`、`stash_kind_of_path`、`stash_name_for`、`drag_payload` / `drag_is_file`、`to_json` / `from_json` / `stash_sanitize` | 7 条 |
| `src/panel_stash.blood` | `tidebar.panel_stash` | 480×460 面板：标题+计数胶囊、`添加剪贴板文本`(id 20)、`清空未固定`(id 21)、关闭 ×(210)、7 行列表（座位/名称/摘要/pin/×）、滚动条、底部 keycap + 计数、空态；`hit` / `click` / `slot_item` 共用几何 | 7 条 |
| `src/shot_annotate.blood` | `tidebar.shot_annotate` | 直线/矩形/自由笔/箭头扁平 `Op` 模型、按笔画批 Undo/Redo、`segments()` 展开、`line_points()` 离散（`MAX_PTS=40`）、capture↔panel 坐标映射、`pack_segs()` 烧录打包、HUD 按钮几何（`hud_hit`） | 11 条 |

验证（本工作树）：`blood check` ok；`blood test -k stash` 7/7；`blood test -k panel_stash` 7/7；`blood test -k shot_annotate` 11/11。全部纯函数，不碰系统文件/剪贴板/窗口。

编号契约（无冲突）：
- `panel_stash.hit()` id：`20` 添加剪贴板文本、`21` 清空未固定、`100..106` 行点击（复制）、`210` 关闭、`1000..1006` pin、`2000..2006` 删除 ×、`3000..3006` 文件/文件夹/图片行的图标座（打开路径）。
- `panel_stash.click(id, mut s, mut scroll)` 返回动作码：`SA_NONE=0, SA_COPY=1, SA_OPEN_PATH=2, SA_ADD_CLIP=3, SA_CLEAR=4, SA_PIN=5, SA_REMOVE=6, SA_CLOSE=7`。其中 `SA_CLEAR/SA_PIN/SA_REMOVE` 已在 `click` 内改完 `s`（宿主只需存盘）；`SA_COPY/SA_OPEN_PATH/SA_ADD_CLIP` 是宿主指令（用 `slot_item(s, scroll, slot)` 取点击前的条目）。
- `shot_annotate` 坐标：**capture-local 物理像素**（0 基、非负、等于虚拟屏坐标减去 `origin_x/origin_y`）；输入用 `to_capture()`，叠加预览用 `to_panel_local()`，烧录打包用 `pack_segs(segs, crop_x - ox, crop_y - oy)`。

---

## 1. Stash 接入（panel_id 14 / cmd 312）

### 1.1 `win/comp_host.cpp` — 「面板与工具」子菜单加一项

在 `tb_menu()` 的 kind 0 分支（`win/comp_host.cpp` 约 2135 行，`... 291, L"通知中心");` 之后）加一行：

```cpp
        AppendMenuW(mpn, MF_STRING, 312, L"Stash 暂存架");
```

### 1.2 `src/main.blood` — 持久化助手（放在 `notify_reload` 之后，约 1071 行）

`%APPDATA%\Tidebar\stash.json`，与 `settings.save()` 同一 `Win.write_atomic` 模式；读取失败/坏 JSON 回空 Stash（`from_json` 已兜底）。

```blood
// C-09: Stash shelf persistence at %APPDATA%\Tidebar\stash.json (atomic write via Win).
priv fn stash_dir() -> str needs { std.sys.Env } {
    match std.sys.Env.var("APPDATA") {
        .Some(base) => "$base\\Tidebar",
        .None => "",
    }
}

priv fn stash_path() -> str needs { std.sys.Env } {
    let d = stash_dir()
    if d == "" { return "" }
    "$d\\stash.json"
}

priv fn stash_load() -> tidebar.stash.Stash needs { std.sys.Env, std.sys.Fs } {
    let p = stash_path()
    if p == "" { return tidebar.stash.stash_new() }
    if !(std.sys.Fs.exists(p) ?? false) { return tidebar.stash.stash_new() }
    tidebar.stash.from_json(std.sys.Fs.read_text(p) ?? "")
}

priv fn stash_save(s: tidebar.stash.Stash) needs { std.sys.Env, std.sys.Fs, std.mem.Arena, tidebar.bridge.Win } {
    let d = stash_dir()
    let p = stash_path()
    if p == "" { return }
    let _ = std.sys.Fs.make_dir_all(d) ?? ()
    let text = tidebar.stash.to_json(s)
    let cp = std.ffi.CStr.from_str(p) catch { std.Malformed {} => c"" }
    let ct = std.ffi.CStr.from_str(text) catch { std.Malformed {} => c"" }
    let _ = tidebar.bridge.Win.write_atomic(cp.as_ptr(), cp.len(), ct.as_ptr(), ct.len())
}
```

### 1.3 `src/main.blood` — 状态变量（`let nt_req_ms: i32 = 0` 之后，约 1331 行）

```blood
    // C-09 Stash shelf (panel_id = 14): loaded once from %APPDATA%\Tidebar\stash.json.
    let sa_stash = stash_load()
    let sa_scroll: i32 = 0
    let sa_hover: i32 = -1
```

### 1.4 `src/main.blood` — 菜单命令 `cmd == 312`（接在 `cmd == 291` 分支之后，约 2127 行）

```blood
                    } else if cmd == 312 {
                        panel_id = 14
                        panel_w = tidebar.panel_stash.W
                        panel_h = tidebar.panel_stash.H
                        prev_on = false
                        ov_on = false
                        sa_scroll = 0
                        sa_hover = -1
                        tidebar.bridge.Win.set_key_mode(1)
                        repaint = true
```

### 1.5 `src/main.blood` — 面板事件分支（插在 `} else if panel_id == 5 {` 之前，约 2500 行）

```blood
                } else if panel_id == 14 {
                    // C-09 Stash shelf: row click copies the payload, the icon seat opens paths,
                    // pin / delete / clear mutate locally and persist to stash.json.
                    let sa_n = tidebar.stash.stash_count(sa_stash)
                    if ev.kind == 3 {
                        let hov = if in_panel { tidebar.panel_stash.hit(sa_stash, sa_scroll, ev.x - pf_ev.rect.x, ev.y - pf_ev.rect.y) } else { -1 }
                        if hov != sa_hover {
                            sa_hover = hov
                            repaint = true
                        }
                    } else if ev.kind == 5 && in_panel {
                        let want = sa_scroll + (if ev.wheel < 0 { 1 } else { -1 })
                        let next = tidebar.panel_stash.clamp_scroll(want, sa_n)
                        if next != sa_scroll {
                            sa_scroll = next
                            sa_hover = -1
                            repaint = true
                        }
                    } else if ev.kind == 1 && in_panel {
                        let cid = tidebar.panel_stash.hit(sa_stash, sa_scroll, ev.x - pf_ev.rect.x, ev.y - pf_ev.rect.y)
                        if cid >= 0 {
                            // Resolve the clicked slot's item BEFORE click() reorders / removes.
                            let slot = if cid >= tidebar.panel_stash.ID_OPEN_BASE { cid - tidebar.panel_stash.ID_OPEN_BASE }
                                else if cid >= tidebar.panel_stash.ID_ROW_BASE && cid < tidebar.panel_stash.ID_ROW_BASE + tidebar.panel_stash.ROWS { cid - tidebar.panel_stash.ID_ROW_BASE }
                                else { -1 }
                            let picked = if slot >= 0 { tidebar.panel_stash.slot_item(sa_stash, sa_scroll, slot) } else { Option.None }
                            let act = tidebar.panel_stash.click(cid, mut sa_stash, mut sa_scroll)
                            if act == tidebar.panel_stash.SA_COPY {
                                if picked is .Some(it) {
                                    let raw = std.bytes.of_str(tidebar.stash.drag_payload(it))
                                    let _ = tidebar.bridge_clip.Native.write_text(raw.view_of())
                                }
                            } else if act == tidebar.panel_stash.SA_OPEN_PATH {
                                if picked is .Some(it) {
                                    let cp = std.ffi.CStr.from_str(tidebar.stash.drag_payload(it)) catch { std.Malformed {} => c"" }
                                    let _ = tidebar.bridge_launcher.Native.open_target(cp.as_ptr(), cp.len())
                                }
                            } else if act == tidebar.panel_stash.SA_ADD_CLIP {
                                let tb = std.bytes.Bytes.zeroed(8192)
                                let tn = tidebar.bridge_clip.Native.read_text(mut tb)
                                if tn > 0 {
                                    let txt = std.text.from_utf8_lossy(tb.view_range(0, tn.to_u64()))
                                    let k = tidebar.stash.stash_kind_of_path(txt)
                                    let _ = tidebar.stash.stash_add(mut sa_stash, k, "", txt, mins)
                                    stash_save(sa_stash)
                                }
                            } else if act == tidebar.panel_stash.SA_CLEAR || act == tidebar.panel_stash.SA_PIN || act == tidebar.panel_stash.SA_REMOVE {
                                stash_save(sa_stash)
                                sa_hover = -1
                            } else if act == tidebar.panel_stash.SA_CLOSE {
                                sm_close = true
                            }
                            repaint = true
                        }
                    }
```

### 1.6 `src/main.blood` — 绘制分派（`pan_vis == 11` 之后，约 3281 行）

```blood
                } else if pan_vis == 14 {
                    // drop_ready = false: no WM_DROPFILES / OLE drop target is wired yet, so the
                    // empty state shows the clipboard hint instead of claiming drag-in works.
                    tidebar.panel_stash.draw(pf_vis.rect.x, pf_vis.rect.y, p, sa_stash, sa_scroll, sa_hover, false)
```

**拖入（可选，未实现，不伪造）**：`stash_kind_of_path` / `stash_add` 已就绪，但把拖进窗口的文件/文本送进 Stash 需要 C++ 侧 `DragAcceptFiles(hwnd, TRUE)` + `WM_DROPFILES`（或 `IDropTarget`）把路径推入事件 ring（新增事件 kind，例如 10 = drop），再在 main 里调用 `stash_add(mut sa_stash, stash_kind_of_path(p), "", p, mins)` 并 `stash_save`，然后把 `drop_ready` 传 `true`。在该桥完成前，面板空态如实显示「点击右上角『添加剪贴板文本』暂存当前剪贴板」，`EMPTY_DRAG_HINT`（「把文件或文字拖到这里暂存」）仅在 `drop_ready == true` 时出现。

**拖出（OLE，可选，未实现）**：`tidebar.stash.drag_payload(item)` / `drag_is_file(item)` 已给出 C-09/X-05 所需的数据（文件/文件夹/图片 → 路径，供 `CF_HDROP`；文本 → 文本，供 `CF_UNICODETEXT`）。真正的 `IDropSource`/`IDataObject` + `DoDragDrop` 需要在 `win/` 新增桥（`tb_ole_drag_out(path_or_text, is_file)`），由宿主在行按下并拖动超过阈值时调用；本次交付不含 `win/` 修改，行点击复制是已可用路径。

### 1.7 verify 脚本同步（两个脚本都要改，推荐把 Stash 作为第 12 项追加在末尾）

`tools/verify-panels.py`（完整更新后列表，保持现有顺序 + Stash）：

```python
ITEMS = ["开始菜单", "快捷设置", "剪贴板历史", "计时器 / 番茄钟", "设置", "截图", "媒体控制", "主页 / 待办与便签", "AI 用量", "系统托盘", "通知中心", "Stash 暂存架"]
PANELS = [
    ("开始菜单", "start", 640.0, 460.0),
    ("快捷设置", "quick", 400.0, 468.0),
    ("剪贴板历史", "clip", 720.0, 500.0),
    ("计时器", "timer", 384.0, 420.0),
    ("媒体控制", "media", 420.0, 252.0),
    ("主页", "home", 600.0, 560.0),
    ("设置", "settings", 640.0, 440.0),
    ("AI 用量", "ai", 420.0, 320.0),
    ("截图", "shot", 960.0, 600.0),
    ("系统托盘", "tray", 288.0, 344.0),
    ("通知中心", "notify", 460.0, 500.0),
    ("Stash 暂存架", "stash", 480.0, 460.0),
]
OPEN_TIMEOUT = {"tray": 5.0, "notify": 5.0}
BRIGHT_MIN = {"tray": 350, "notify": 900, "stash": 500}   # 空态只有标题/按钮/提示；如需更稳可先种 3 条 stash.json
```

其余同步行：
- 第 5 行 docstring：`1. 面板与工具 submenu lists all eleven tools.` → `... all twelve tools.`
- 第 7-8 行尺寸注释末尾补 `, 540x588 Stash（480x460 panel）`（可选，仅注释）。
- 第 238 行断言：`check("面板与工具 submenu lists eleven tools", ...)` → `check("面板与工具 submenu lists twelve tools", labs == ITEMS, labs)`。
- 若想让截图更饱满，可在 `open_panel("Stash 暂存架")` 前写入 `%APPDATA%\Tidebar\stash.json`（测试第 228 行已删过 `CFG_DIR`，可随后 `os.makedirs(CFG_DIR, exist_ok=True)` 写 3 条 `to_json` 形状的记录），此时 `"stash"` 的 `BRIGHT_MIN` 可保持 1500 默认值。**该项需实机调一次阈值；本 worker 禁止 GUI，未实测。**

`tools/verify-startmenu.py`：

```python
PANEL_ITEMS = ["开始菜单", "快捷设置", "剪贴板历史", "计时器 / 番茄钟", "设置", "截图", "媒体控制", "主页 / 待办与便签", "AI 用量", "系统托盘", "通知中心", "Stash 暂存架"]
```

- 第 5 行 docstring 与第 194 行断言文案：`lists eleven tools` → `lists twelve tools`（断言本身是 `sub_labs == PANEL_ITEMS`，列表更新即可）。

---

## 2. 截图涂鸦标注接入（`panel_id == 6`）

### 2.1 坐标与数据流（已核对 `src/main.blood` 与 `win/screenshot.cpp`）

- 现有截图流程：`panel_shot.to_phys(panel DIP)` → 虚拟屏物理像素；`sh_src` 是虚拟屏物理像素选区；`tb_shot_save_png(sh_src.x, sh_src.y, sh_src.w, sh_src.h, ...)` 在 C++ 里按虚拟屏坐标裁剪内存 DIB 并 WIC 编码 PNG。
- 标注模型存 **capture-local 物理像素**（= 虚拟屏 px − `(origin_x, origin_y)`，0 基、非负）。录入：`to_phys` → `to_capture(...)`；预览：`to_panel_local(cx, cy, vw, vh)` 得到 panel-local DIP，加 `pf_vis.rect.x/y` 后用 `draw.circle` 画一串点；烧录：`pack_segs(segs, sh_src.x - ox, sh_src.y - oy)` 得到裁剪局部坐标的 28 字节记录。
- **诚实边界**：D2D 叠加层上的笔画（`tidebar.draw.circle`）**不会**进入 `tb_shot_save_png` 的 PNG（它只编码抓屏 DIB）。因此：
  - 无 C++ 桥时：标注在遮罩上实时可见、可撤销/重做，但**保存的 PNG 不含标注**；契约不宣称已烧录。
  - 要真正烧录：见 2.5 的 `tb_shot_save_png_ann` 桥（C++ + `screenshot_bridge.blood` 两处，本 worker 无权改 `win/`，由 integrator 落地）。

### 2.2 `src/main.blood` — 状态变量（紧接 1.3 的 Stash 状态之后）

```blood
    // E-04 annotation layer for the screenshot overlay (panel_id = 6).
    let ann = tidebar.shot_annotate.new()
    let ann_on = false        // 标注模式（false = 框选/悬停窗口）
    let ann_drag = false      // 标注笔画拖动中
    let ann_hover: i32 = -1   // HUD 按钮悬停 id
    let ann_kind: i32 = tidebar.shot_annotate.KIND_LINE
```

### 2.3 进入截图面板时重置（两处：菜单 `cmd == 285` 约 2051 行；快捷设置磁贴 `qid == 902` 约 2229 行）

在各自 `sh_hx = -1.0` / `sh_hy = -1.0` 之后加：

```blood
                            tidebar.shot_annotate.clear(mut ann)
                            ann_on = false
                            ann_drag = false
                            ann_hover = -1
                            ann_kind = tidebar.shot_annotate.KIND_LINE
```

### 2.4 `src/main.blood` — 面板 6 事件分支替换（替换现有 `} else if panel_id == 6 { ... }` 整块，约 2523-2595 行）

保留原有框选/窗口悬停/Enter 保存/Esc 逻辑；新增 HUD 点击、标注模式下左键拖动画笔、数字键 1-4 切工具、Ctrl+Z / Ctrl+Y。Esc 仍走文件末尾的统一 `if ev.kind == 8 && ev.pad == 27 { sm_close = true }`（退出标注并关闭；下次进入自动清空）。

```blood
                } else if panel_id == 6 {
                    let vw = tidebar.bridge_shot.Native.width()
                    let vh = tidebar.bridge_shot.Native.height()
                    let ox = tidebar.bridge_shot.Native.origin_x()
                    let oy = tidebar.bridge_shot.Native.origin_y()
                    if vw > 0 && vh > 0 {
                        if ev.kind == 1 && in_panel {
                            let ah = tidebar.shot_annotate.hud_hit(ev.x - pf_ev.rect.x, ev.y - pf_ev.rect.y, ann_on)
                            if ah == tidebar.shot_annotate.HUD_TOGGLE {
                                ann_on = !ann_on
                                ann_drag = false
                                ann_hover = -1
                                repaint = true
                            } else if ah == tidebar.shot_annotate.HUD_UNDO {
                                if tidebar.shot_annotate.undo(mut ann) { repaint = true }
                            } else if ah == tidebar.shot_annotate.HUD_REDO {
                                if tidebar.shot_annotate.redo(mut ann) { repaint = true }
                            } else if ah == tidebar.shot_annotate.HUD_CLEAR {
                                tidebar.shot_annotate.clear(mut ann)
                                repaint = true
                            } else if ann_on {
                                let (mx, my) = tidebar.panel_shot.to_phys(ev.x - pf_ev.rect.x, ev.y - pf_ev.rect.y, vw, vh, ox, oy)
                                let (cx, cy) = tidebar.shot_annotate.to_capture(mx.to_f32(), my.to_f32(), ox, oy, vw, vh)
                                let _ = tidebar.shot_annotate.begin_stroke(mut ann, ann_kind, tidebar.shot_annotate.DEFAULT_COLOR, tidebar.shot_annotate.DEFAULT_WIDTH, cx, cy)
                                ann_drag = true
                                sh_hx = ev.x
                                sh_hy = ev.y
                                repaint = true
                            } else {
                                let (mx, my) = tidebar.panel_shot.to_phys(ev.x - pf_ev.rect.x, ev.y - pf_ev.rect.y, vw, vh, ox, oy)
                                sh_sel = tidebar.screenshot.drag_start(mx, my)
                                sh_drag = true
                                sh_src = tidebar.screenshot.Rect { x: 0, y: 0, w: 0, h: 0 }
                                sh_hx = ev.x
                                sh_hy = ev.y
                                repaint = true
                            }
                        } else if ev.kind == 3 {
                            if ann_drag {
                                let (mx, my) = tidebar.panel_shot.to_phys(ev.x - pf_ev.rect.x, ev.y - pf_ev.rect.y, vw, vh, ox, oy)
                                let (cx, cy) = tidebar.shot_annotate.to_capture(mx.to_f32(), my.to_f32(), ox, oy, vw, vh)
                                tidebar.shot_annotate.add_point(mut ann, cx, cy)
                                sh_hx = ev.x
                                sh_hy = ev.y
                                repaint = true
                            } else {
                                let hov = tidebar.layout.panel_hit(pf_ev, ev.x, ev.y)
                                let ah2 = if hov { tidebar.shot_annotate.hud_hit(ev.x - pf_ev.rect.x, ev.y - pf_ev.rect.y, ann_on) } else { -1 }
                                if ah2 != ann_hover {
                                    ann_hover = ah2
                                    repaint = true
                                }
                                if hov {
                                    sh_hx = ev.x
                                    sh_hy = ev.y
                                    let (mx, my) = tidebar.panel_shot.to_phys(ev.x - pf_ev.rect.x, ev.y - pf_ev.rect.y, vw, vh, ox, oy)
                                    if sh_drag {
                                        sh_sel = tidebar.screenshot.drag_update(sh_sel, mx, my)
                                        repaint = true
                                    } else if sh_src.w == 0 && ah2 < 0 {
                                        sh_sel = tidebar.screenshot.window_hover(mx, my)
                                        let wh = tidebar.bridge_shot.Native.window_at(mx, my)
                                        if wh != 0 {
                                            let rb = std.bytes.Bytes.zeroed(16)
                                            if tidebar.bridge_shot.Native.window_rect(wh, mut rb) != 0 {
                                                let vb = rb.view_of()
                                                sh_win = tidebar.screenshot.Rect { x: rd_i32_le(vb, 0), y: rd_i32_le(vb, 4), w: rd_i32_le(vb, 8), h: rd_i32_le(vb, 12) }
                                            }
                                        }
                                        repaint = true
                                    }
                                }
                            }
                        } else if ev.kind == 2 {
                            if ann_drag {
                                tidebar.shot_annotate.end_stroke(mut ann)
                                ann_drag = false
                                repaint = true
                            } else if sh_drag {
                                sh_drag = false
                                let src = tidebar.screenshot.pick(sh_sel, sh_win, ox, oy, vw, vh)
                                if !tidebar.screenshot.rect_is_empty(src) {
                                    sh_src = src
                                }
                                sh_sel = tidebar.screenshot.selection_none()
                                repaint = true
                            }
                        } else if ev.kind == 8 {
                            let vk = ev.pad
                            if vk == 13 && sh_src.w > 0 {
                                let now_u: i64 = tidebar.bridge.Win.unix_now()
                                let fname = tidebar.screenshot.filename_for(now_u)
                                let home = match std.sys.Env.var("USERPROFILE") {
                                    .Some(h) => h,
                                    .None => "",
                                }
                                if std.text.len(home) > 0 {
                                    let dir = "${home}\\Pictures\\Tidebar"
                                    let _ = std.sys.Fs.make_dir_all(dir) ?? ()
                                    let full = "${dir}\\${fname}"
                                    let cp = std.ffi.CStr.from_str(full) catch { std.Malformed {} => c"" }
                                    // Until the 2.5 burn-in bridge lands, save_png writes raw pixels
                                    // only; annotations stay preview-only (see CONTRACT 2.5).
                                    if tidebar.bridge_shot.Native.save_png(sh_src.x, sh_src.y, sh_src.w, sh_src.h, cp.as_ptr(), cp.len()) != 0 {
                                        tidebar.screenshot.history_push(mut sh_hist, full, now_u)
                                        sm_close = true
                                    }
                                }
                            } else if vk == 27 && sh_src.w > 0 {
                                sh_src = tidebar.screenshot.Rect { x: 0, y: 0, w: 0, h: 0 }
                                sh_sel = tidebar.screenshot.selection_none()
                                repaint = true
                            } else if ann_on && (vk == 49 || vk == 50 || vk == 51 || vk == 52) {
                                ann_kind = vk - 48 // 1 直线 · 2 矩形 · 3 箭头 · 4 自由笔
                                repaint = true
                            } else if ann_on && vk == 90 && tidebar.bridge.Win.key_down(17) != 0 {
                                if tidebar.shot_annotate.undo(mut ann) { repaint = true }
                            } else if ann_on && vk == 89 && tidebar.bridge.Win.key_down(17) != 0 {
                                if tidebar.shot_annotate.redo(mut ann) { repaint = true }
                            }
                        }
                    }
                }
```

### 2.5 `src/main.blood` — 面板 6 绘制追加（`panel_shot.draw_chrome(...)` 之后、`if vw > 0 && vh > 0` 块内，约 3307 行）

```blood
                        // E-04 annotation layer: live strokes (preview) + HUD.
                        let ann_segs = tidebar.shot_annotate.segments(ann)
                        let ai: u64 = 0
                        while ai < ann_segs.len() {
                            let sg = ann_segs[ai]
                            let (pax, pay) = tidebar.shot_annotate.to_panel_local(sg.ax, sg.ay, vw, vh)
                            let (pbx, pby) = tidebar.shot_annotate.to_panel_local(sg.bx, sg.by, vw, vh)
                            let step0 = sg.width * 0.35
                            let step = if step0 < 1.0 { 1.0 } else { step0 }
                            let pts = tidebar.shot_annotate.line_points(pax, pay, pbx, pby, step)
                            let pi: u64 = 0
                            while pi < pts.len() {
                                tidebar.draw.circle(pf_vis.rect.x + pts[pi].x, pf_vis.rect.y + pts[pi].y, sg.width * 0.5 + 0.5, sg.argb)
                                pi += 1
                            }
                            ai += 1
                        }
                        // HUD: 标注/框选 toggle, then 撤销 / 重做 / 清空 in annotation mode.
                        let hud_y = pf_vis.rect.y + tidebar.shot_annotate.HUD_Y
                        let hx0 = pf_vis.rect.x + tidebar.shot_annotate.hud_x(0)
                        tidebar.draw.rr(hx0, hud_y, tidebar.shot_annotate.HUD_W, tidebar.shot_annotate.HUD_H, 13.0, if ann_on { p.accent } else { p.tile })
                        tidebar.draw.label(if ann_on { "框选" } else { "标注" }, hx0, hud_y, tidebar.shot_annotate.HUD_W, tidebar.shot_annotate.HUD_H, 11.0, if ann_on { p.on_accent } else { p.text }, 1, 1)
                        if ann_on {
                            let hx1 = pf_vis.rect.x + tidebar.shot_annotate.hud_x(1)
                            let hx2 = pf_vis.rect.x + tidebar.shot_annotate.hud_x(2)
                            let hx3 = pf_vis.rect.x + tidebar.shot_annotate.hud_x(3)
                            let hw = tidebar.shot_annotate.HUD_W
                            let hh = tidebar.shot_annotate.HUD_H
                            let h1 = ann_hover == tidebar.shot_annotate.HUD_UNDO
                            let h2 = ann_hover == tidebar.shot_annotate.HUD_REDO
                            let h3 = ann_hover == tidebar.shot_annotate.HUD_CLEAR
                            tidebar.draw.rr(hx1, hud_y, hw, hh, 13.0, if h1 { p.accent } else { p.tile })
                            tidebar.draw.label("撤销", hx1, hud_y, hw, hh, 11.0, if h1 { p.on_accent } else { p.text }, 1, 1)
                            tidebar.draw.rr(hx2, hud_y, hw, hh, 13.0, if h2 { p.accent } else { p.tile })
                            tidebar.draw.label("重做", hx2, hud_y, hw, hh, 11.0, if h2 { p.on_accent } else { p.text }, 1, 1)
                            tidebar.draw.rr(hx3, hud_y, hw, hh, 13.0, if h3 { p.accent } else { p.tile })
                            tidebar.draw.label("清空", hx3, hud_y, hw, hh, 11.0, if h3 { p.on_accent } else { p.text }, 1, 1)
                        }
                        let _ = hx0
```

> 性能上限：`segments()` 最多 800 条 op（矩形 4 边、箭头 3 段）；`line_points()` 每条 ≤ 40 点；每帧最多约 3.2 万次 `draw_circle` 的极端情况（全屏长线 × 800），实际自由笔短段为 1–3 点、直线/矩形每条 40 点上限，常规 10–30 笔远低于此。`MAX_SEGS_PER_SHAPE = 240` 限制单笔自由笔段数。

### 2.6 真正把标注烧录进 PNG（建议补丁；**本次未应用到 `win/`**）

`win/screenshot.cpp`（需 `#include <cmath>` 与 `<algorithm>`）：加一个 28 字节记录光栅化器 + 导出函数；其余裁剪/编码逻辑与 `tb_shot_save_png` 相同。

```cpp
namespace {
struct AnnRec { float ax, ay, bx, by, width; uint32_t argb; uint32_t flags; }; // 28 bytes, LE

void blend_capsule(uint8_t* px, int w, int h, const AnnRec& r) {
    const float rad = r.width * 0.5f + 0.5f;
    int x0 = int(std::floor(std::min(r.ax, r.bx) - rad)), x1 = int(std::ceil(std::max(r.ax, r.bx) + rad));
    int y0 = int(std::floor(std::min(r.ay, r.by) - rad)), y1 = int(std::ceil(std::max(r.ay, r.by) + rad));
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 > w - 1) x1 = w - 1;
    if (y1 > h - 1) y1 = h - 1;
    const float dx = r.bx - r.ax, dy = r.by - r.ay;
    const float len2 = dx * dx + dy * dy;
    const float sa = ((r.argb >> 24) & 255) / 255.0f;
    const float sr = ((r.argb >> 16) & 255) / 255.0f;
    const float sg = ((r.argb >> 8) & 255) / 255.0f;
    const float sb = (r.argb & 255) / 255.0f;
    for (int y = y0; y <= y1; ++y) {
        for (int x = x0; x <= x1; ++x) {
            const float qx = (x + 0.5f) - r.ax, qy = (y + 0.5f) - r.ay;
            float t = len2 > 1e-6f ? (qx * dx + qy * dy) / len2 : 0.0f;
            if (t < 0.0f) t = 0.0f;
            else if (t > 1.0f) t = 1.0f;
            const float ex = qx - dx * t, ey = qy - dy * t;
            float cov = r.width * 0.5f + 0.5f - std::sqrt(ex * ex + ey * ey);
            if (cov <= 0.0f) continue;
            if (cov > 1.0f) cov = 1.0f;
            const float a = sa * cov;
            uint8_t* p = px + (size_t(y) * size_t(w) + size_t(x)) * 4u; // BGRA, top-down
            p[0] = uint8_t(p[0] * (1.0f - a) + sb * 255.0f * a);
            p[1] = uint8_t(p[1] * (1.0f - a) + sg * 255.0f * a);
            p[2] = uint8_t(p[2] * (1.0f - a) + sr * 255.0f * a);
            p[3] = 255;
        }
    }
}
} // namespace

// Same crop/encode as tb_shot_save_png, after alpha-blending annotation records (28 bytes
// each, crop-local physical px; see shot_annotate.pack_segs).
__declspec(dllexport) int32_t tb_shot_save_png_ann(int32_t x, int32_t y, int32_t w, int32_t h,
                                                   const uint8_t* path, uint64_t path_len,
                                                   const uint8_t* recs, uint64_t rec_bytes) {
    try {
        std::wstring wpath;
        if (!utf8_to_wide(path, static_cast<size_t>(path_len), wpath)) return 0;
        int sx = 0, sy = 0, sw = 0, sh = 0;
        if (!clip_region(x, y, w, h, sx, sy, sw, sh)) return 0;
        const size_t row = static_cast<size_t>(sw) * 4u;
        std::string crop(static_cast<size_t>(sw) * static_cast<size_t>(sh) * 4u, '\0');
        const int src_y = sy - g_oy, src_x = sx - g_ox;
        for (int r = 0; r < sh; ++r) {
            const uint8_t* s = g_px + (static_cast<size_t>(src_y + r) * static_cast<size_t>(g_w) + static_cast<size_t>(src_x)) * 4u;
            std::memcpy(crop.data() + static_cast<size_t>(r) * row, s, row);
        }
        const uint64_t n = rec_bytes / 28u;
        for (uint64_t i = 0; i < n && recs; ++i) {
            AnnRec rec{};
            std::memcpy(&rec, recs + i * 28u, 28u);
            blend_capsule(reinterpret_cast<uint8_t*>(crop.data()), sw, sh, rec);
        }
        return encode_png(reinterpret_cast<const uint8_t*>(crop.data()), sw, sh, wpath);
    } catch (...) {
        return 0;
    }
}
```

`src/screenshot_bridge.blood` 增加（`[u8]` 展开为 `(ptr,len)`）：

```blood
    // Saves the crop with annotation records (28 B each, see shot_annotate.pack_segs).
    fn save_png_ann(x: i32, y: i32, w: i32, h: i32, path_addr: u64, path_len: u64, recs: [u8]) -> i32 = "tb_shot_save_png_ann";
```

`src/main.blood` Enter 分支的 `save_png(...)` 调用替换为（`sh_src` 为虚拟屏 px）：

```blood
                                    let segs_v = tidebar.shot_annotate.segments(ann)
                                    let packed = tidebar.shot_annotate.pack_segs(segs_v, (sh_src.x - ox).to_f32(), (sh_src.y - oy).to_f32())
                                    let saved = if packed.len() > 0 {
                                        tidebar.bridge_shot.Native.save_png_ann(sh_src.x, sh_src.y, sh_src.w, sh_src.h, cp.as_ptr(), cp.len(), packed.view_of())
                                    } else {
                                        tidebar.bridge_shot.Native.save_png(sh_src.x, sh_src.y, sh_src.w, sh_src.h, cp.as_ptr(), cp.len())
                                    }
                                    if saved != 0 {
```

`stash` 与 `annotate` 的上述 2.6 均未应用；在应用前，E-04「涂鸦预览 + 撤销/重做」就绪，**「烧录进保存 PNG」明确标为待 C++ 桥**。

---

## 3. 关键行为与测试覆盖（供 integrator 核对）

### 3.1 `tidebar.stash`
- `stash_add(mut s, kind, name, payload, now_min)`：空 payload → 0；同 kind+payload 已存在 → 更新 `added_min`、保留 pin、非空 `name` 覆盖、移到最新（存储顺序 oldest→newest），不重复、不增 `next_id`；新条目 `next_id++`；满 60 条时淘汰**最老未固定**条目，全固定时拒绝（返回 0）。
- `stash_order`：pin 块（新→旧）→ 非 pin（新→旧）。
- `stash_kind_of_path`：有分隔符 + 扩展名 → 1（图片后缀 `.png/.jpg/.jpeg/.gif/.webp/.bmp` 不分大小写 → 4）；有分隔符无扩展名/尾分隔符/根 → 2；无分隔符 → 3（文本）。`.gitignore` 视为文件；`C:\dir.v2\folder` 视为文件夹。无扩展名文件（如 `C:\dir\Makefile`）按规则判为文件夹（启发式，已注释）。
- `stash_toggle_pin` 返回「找到并翻转」；新状态用 `stash_is_pinned` / `stash_get` 读。
- JSON：`@derive(std.Json)` + `std.json.encode/decode`（与 main 现版 `clipboard.blood`/`notes.blood` 一致，已验证中文/引号/反斜杠/换行往返）；`from_json` 非对象或坏 JSON → 空 Stash；`stash_sanitize` 修复未知 kind、空 name、重复 id（丢弃后出现者）、重复 kind+payload（保留较新）、裁剪后 60 上限（先丢最老未固定）。

### 3.2 `tidebar.panel_stash`
- 几何：`W=480, H=460, PAD=16, LIST_Y=58, ROW_H=52, ROW_VIS_H=48, ROWS=7, FOOT_Y=430`；行右缘 464；滚动条在 `x=470..473`（行外右侧留白，面板内）。
- 行内：图标座 `x=26..58`、文本列 `x=68..376`、pin 圆心 `x=402`、删除 × 圆心 `x=440`，半径 13 DIP（≥10 契约）。
- `hit(s, scroll, x, y)`：头部 210/20/21 优先；行内先删后 pin 再座位；文件/文件夹/图片行的座位返回 `3000+slot`，文本行座位归行主体 `100+slot`。`scroll` 内部 `clamp_scroll`。
- `click(id, mut s, mut scroll)`：`SA_COPY` / `SA_OPEN_PATH` / `SA_ADD_CLIP` 不改模型；`SA_PIN` 就地翻 pin；`SA_REMOVE` 就地删除并把 scroll 夹到新上限；`SA_CLEAR` 就地 `stash_clear_unpinned` 并夹 scroll（归 0）；`SA_CLOSE` 交宿主关面板。越界/未知 id → `SA_NONE`。
- 绘制：卡片 `card_bg`（暗白 6.5% / 浅白 47%）、hover `raised_bg`+accent 描边、固定行 accent 细环、删/pin 悬停圆底、按钮胶囊、keycap（`点击 复制 · 点图标 打开 · × 移除` + 右侧 `N 项 · M 固定`）、滚动条；空态柔和三层「搁架」图标 + `EMPTY_TITLE` + `empty_hint(drop_ready)` + `EMPTY_SUB_HINT`。`p.faint` 仅用于禁用的「清空未固定」文字，不作外框。

### 3.3 `tidebar.shot_annotate`
- `begin_stroke` → `add_point` → `end_stroke`：直线/矩形/箭头 1 个 op（实时改终点）；自由笔每移动 ≥0.5px 追加一段（同 `shape_id`），单笔上限 240 段。零长度 line/rect/arrow、无移动 freehand 不提交、不产生 undo 步、**不清空 redo**。
- `undo` 移除最新 shape 的全部 op 到 redo 栈；`redo` 按 LIFO 恢复（多笔画顺序已验证 line→freehand→rect）；任何活动笔画期间 `undo`/`redo` 返回 false；新提交的笔画清空 redo 分支；`begin_stroke` 会先 `end_stroke` 上一个活动笔画。
- `segments(d)`：矩形 4 边（归一化）、箭头 = 杆 + 2 翼（25°，翼长 `min(28, 8+1.6*width)`）、自由笔 1 段/op（`dot=true`）；**所有段坐标经 `nonneg` 钳制**（箭头贴近画布上边缘时翼尖不出现负值）。活动笔画也在结果内（预览）。
- `line_points(ax,ay,bx,by,max_step)`：含两端点，间距 ≤ `max(max_step,0.5)`，点数 `2..MAX_PTS(40)`（零长 1 点；5000px 长线封顶 40 点且尾点精确落在终点）。
- `pack_segs(segs, dx, dy)`：28 B/段（`ax,ay,bx,by,width` 的 f32 小端位、`argb`、`flags`）；测试覆盖位移、位序、ARGB 字节序、自由笔 flags=1。
- HUD：`HUD_X=12, HUD_Y=10, HUD_W=58, HUD_H=26, HUD_GAP=6`，4 个按钮占 `12..262`（960 宽面板内）；`hud_hit(x,y,annotating)` 非标注模式只响应 toggle（1），标注模式响应 1..4。

---

## 4. 已知限制（诚实清单）

1. **截图标注不烧录进 PNG**：无 C++ 桥时仅遮罩预览 + 撤销/重做；2.6 给出可落地桥与 Blood 侧调用，未修改 `win/`。
2. **Stash 拖入未实现**：`drop_ready` 传 `false`，空态显示剪贴板添加提示；接入方式见 1.6。
3. **Stash 拖出（OLE）未实现**：只有数据准备（`drag_payload` / `drag_is_file`）与行点击复制；OLE `DoDragDrop` 需新增 `win/` 桥。
4. **Stash 持久化默认全量落盘 `%APPDATA%\Tidebar\stash.json`**（不是 PRD 的「默认仅会话保留 + 可配置」）：`stash_load/save` 在 1.2 中；若要严格默认仅会话，可将 `stash_load` 换成 `stash_new()` 并只保留显式开关下的落盘（模型/接口不变）。
5. **未做 GUI 验证**：本 worker 按铁律只跑 `blood check` + 模块单测；`verify-panels.py` 的 `"stash"` 亮度阈值（建议 500）需 integrator 实机调一次；文案「面板与工具」12 项的两处 Python 列表已在上文给全。
6. **`stash_kind_of_path` 启发式**：无扩展名文件（`Makefile` 等）会被判为文件夹；如需更准，拖入桥落地时应由 C++ 侧（`GetFileAttributesW`）校正 kind 再调用 `stash_add`。

---

## 5. 验证命令与结果

```
blood check                          -> ok: check
blood test -k stash                  -> listed=0 picked=7 executed=7 passed=7 failed=0
blood test -k panel_stash            -> listed=0 picked=7 executed=7 passed=7 failed=0
blood test -k shot_annotate          -> listed=0 picked=11 executed=11 passed=11 failed=0
blood test（全量，03:06 静默窗口后）-> listed=0 picked=507 executed=507 passed=507 failed=0 skipped=0 refused=0
```

合并后总数 482 + 25 = 507（`blood test` 实测 507/507）；`README.md` / `README.zh-CN.md` 里的 `482/482` 数字与 `docs/SMOOTH-PARITY.md` 的验证行可由 lead 一并刷新。本工作树仅新增 3 个互不冲突的 namespace 文件、25 条测试，未改动任何既有测试或共享文件。commit：`dcd524d`（分支 `TryWorld2026/s6-stash-shot`，未 push、未 merge main）。
