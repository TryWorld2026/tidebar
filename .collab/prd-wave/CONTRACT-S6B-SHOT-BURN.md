# CONTRACT — S6b：涂鸦标注真正烧录进保存的 PNG（`win/shot_burn.cpp`）+ Stash 文件拖入导入助手

基线：`main` @ `a054aa8`（已含 S6 的 3 个模块与 `merge(s6)`）。本工作树新增：
- `win/shot_burn.cpp`（独立 C++20 TU，纯 C ABI：`tb_shot_burn_png`）
- `src/shot_burn_bridge.blood`（`tidebar.bridge_shot_burn.Native`）
- `tools/verify-shot-burn.py`（纯文件像素探针，25/25 PASS）
- 修改自己的文件（保持已交付函数不变、只新增）：
  - `src/shot_annotate.blood`：新增 `pack_for_png` / `fmt_f2` / `hex6` + 5 条测试（共 16 条）
  - `src/stash.blood`：新增 `stash_import_paths` 拖入导入助手 + 1 条测试（共 8 条）

**未修改** `win/screenshot.cpp`、`src/main.blood`、`package.blood`、`src/bridge*.blood`；下面给出 integrator 可直接粘贴的补丁，并已在仓库外临时副本（`D:/18225/Temp/s6b-check`）应用后跑过 `blood check`（`ok: check`）。

---

## 1. 坐标系推导与数据格式（先看这段）

### 1.1 三层坐标
1. **覆盖层/涂鸦模型（`shot_annotate.Doc`）**：capture-local **物理像素**（0 基、非负）= 虚拟屏物理像素 − `(origin_x, origin_y)`。录入：`panel_shot.to_phys(panel DIP)` → `shot_annotate.to_capture(mx, my, ox, oy, vw, vh)`；预览：`to_panel_local(cx, cy, vw, vh)` 得 panel-local DIP（`= image_rect.x + cx / vw * ir.w`）。
2. **保存的 PNG（`tb_shot_save_png`）**：`win/screenshot.cpp` 的 `clip_region(sh_src.x, sh_src.y, sh_src.w, sh_src.h)` 从抓屏 DIB（`vw × vh` 物理像素，`origin (ox, oy)`）裁剪并 encode。`sh_src` 在 `screenshot.region_of`（拖拽）与 `screenshot.pick`（窗口悬停）里已经 `clamp_rect(..., ox, oy, vw, vh)`，所以 `clip_region` 得到的正是 `sh_src` 本身，PNG 像素格 = 抓屏物理像素，**1:1**。
3. **换算**（`main.blood` 的 Enter 保存分支）：
   ```
   crop_origin_capture = (sh_src.x - ox, sh_src.y - oy)      // capture-local px
   px_png = (x_capture - crop_origin_capture.x) * scale      // scale = 1.0
   ```
   等价于 `px_png = x_screen_virtual - sh_src.x`。若将来保存路径做了缩放（`saved_w != sh_src.w`），把 `scale = saved_w / sh_src.w` 传入 `pack_for_png` 即可（宽度也会按同一 `scale` 缩放）。

### 1.2 C++ 接受的文本格式（与 `shot_annotate.pack_for_png` 完全一致）
- UTF-8 文本，一行一段：`x0,y0,x1,y1,width,RRGGBB\n`
  - `x/y`：PNG 像素坐标（相对 PNG 左上角，**浮点**，`pack_for_png` 输出固定 2 位小数，如 `12.50`；负数允许，GDI 自动裁剪）；
  - `width`：笔宽（PNG 像素，浮点，C++ `lround` 后夹到 `1..255`）；
  - `RRGGBB`：6 位十六进制 RGB（大小写均可，容忍可选 `#`/`0x` 前缀；alpha 忽略，笔画按不透明合成）；
  - 空行/首尾空白/`\r\n` 忽略；空文档 → `""`；最多 4096 段。
- 颜色取 `Seg.argb & 0xFFFFFF`；`shot_annotate` 的默认色 `0xFFFF5A5F` → `FF5A5F`。
- 矩形在 `segments()` 里已展开为 4 条边、箭头为杆 + 2 翼、自由笔为多段；`pack_for_png` 直接打包 `segments(doc)`（含未结束的活动笔画预览）。

### 1.3 C ABI（`src/shot_burn_bridge.blood`）
```blood
extern service Native {
    fn burn_png(path_addr: u64, path_len: u64, data_addr: u64, data_len: u64) -> i32 = "tb_shot_burn_png";
}
```
- 返回烧录的线段数（≥ 0；空白数据返回 0 且**不改文件**）；
- 负错误码：`-1` 参数非法、`-2` 文件不存在/不可读/过大（>64 MiB）、`-3` PNG 解码失败（或尺寸 >16384 / 像素 >32M）、`-4` 文本格式错误或超 4096 段、`-5` 编码/临时文件写失败、`-6` 原子替换失败；
- 实现细节：WIC 解码 PNG → `GUID_WICPixelFormat32bppBGRA`（非预乘）→ 32bpp 顶向下 DIB Section → GDI `ExtCreatePen(PS_GEOMETRIC | PS_SOLID | PS_ENDCAP_ROUND | PS_JOIN_ROUND)` + `MoveToEx`/`LineTo`（零长段用 `Ellipse` 画圆点）→ `GdiFlush` → **把所有 alpha 字节强制 255**（GDI 会清掉第 4 字节，否则 PNG 透明）→ `CreateBitmapFromMemory` → WIC PNG 编码到 `<path>.tmp` → 释放全部 COM/文件句柄 → `MoveFileExW(tmp, path, REPLACE_EXISTING | WRITE_THROUGH)` 原子替换；失败时删除 `.tmp`；
- 仅用现有 `libs`：`windowscodecs` + `gdi32` + `ole32`（无 GDI+、无新库）；`CoInitializeEx(nullptr, COINIT_MULTITHREADED)`，`RPC_E_CHANGED_MODE`（主线程已是 STA）时沿用现有 apartment 不 `CoUninitialize`（同 `win/net_audio.cpp` 的 `ComInit`）；
- 重编码后 PNG 为 32bpp RGBA（alpha 全 255），与 `tb_shot_save_png` 现有输出一致；笔画像素之外逐像素无损（WIC PNG 无损往返，探针已验证）。

---

## 2. `package.blood` 补丁（1 行）

`c_sources` 末尾加 `"win/shot_burn.cpp"`：

```blood
            c_sources: ["win/comp_host.cpp", "win/win_enum.cpp", "win/input.cpp", "win/content.cpp", "win/sysinfo.cpp", "win/crt_min.cpp",
                "win/clipboard.cpp",         "win/hotkeys.cpp",
        "win/draw_extra.cpp", "win/launcher.cpp", "win/media.cpp", "win/net_winhttp.cpp", "win/screenshot.cpp",
                "win/survival.cpp", "win/sys_ext.cpp", "win/wallpaper.cpp", "win/draw_img.cpp", "win/tray_host.cpp",
                "win/notify_host.cpp", "win/shot_burn.cpp"]
```

`libs` 已有 `windowscodecs` / `gdi32` / `ole32`，**无需新增**。

---

## 3. `main()` 完整替换 + `run_app` `needs`

### 3.1 `main()`（`src/main.blood` 顶部整块替换）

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
                                                                provide { tidebar.bridge_shot_burn.Native } {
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

### 3.2 `run_app` 的 `needs`（约 1073 行）

```blood
priv fn run_app() -> u8 needs { tidebar.bridge.Win, std.sys.Env, std.mem.Arena, std.sys.Fs, tidebar.bridge_launcher.Native, tidebar.bridge_keys.Native, tidebar.bridge_clip.Native, tidebar.bridge_sysext.Native, tidebar.bridge_media.Native, tidebar.bridge_img.Native, tidebar.bridge_shot.Native, tidebar.bridge_wp.Native, tidebar.bridge_surv.Native, tidebar.bridge_sw.Native, tidebar.bridge_tray.Native, tidebar.bridge_notify.Native, tidebar.bridge_shot_burn.Native } {
```

---

## 4. `main.blood` 涂鸦 + 烧录补丁（当前 main @ a054aa8 仍无 S6 涂鸦接线，故给完整补丁）

> 说明：当前 `main.blood` 的 `panel_id == 6` 只有框选/保存原逻辑（没有 `shot_annotate` 引用）。因此本补丁 = S6 契约 §2 的涂鸦接入（状态/重置/事件/HUD/预览）**加上** S6b 的保存后烧录；已在临时副本整体应用并 `blood check` 通过。
> 若 integrator 已按 `CONTRACT-S6-STASH-SHOT.md` §2 接入过涂鸦：只需应用 §4.2（state）外的三处小改：§3（provide/needs）、§4.4 的 save hunk、§4.5 的 `ann_k` 缩放替换（保证预览宽度与烧录一致）。

### 4.1 状态变量（`let sh_hist: ...` 之后，约 1344 行）

```blood
    let sh_hist: tidebar.screenshot.History = tidebar.screenshot.history_new()

    // E-04 annotation layer for the screenshot overlay (doc coords = capture-local px).
    let ann = tidebar.shot_annotate.new()
    let ann_on = false
    let ann_drag = false
    let ann_hover: i32 = -1
    let ann_kind: i32 = tidebar.shot_annotate.KIND_LINE
```

### 4.2 进入截图面板时重置（两处：菜单 `cmd == 285` 约 2051 行、快捷设置 `qid == 902` 约 2229 行）

两处都在 `sh_hy = -1.0` 与 `tidebar.bridge.Win.set_key_mode(1)` 之间插入（第二处缩进多 4 空格）：

```blood
                            tidebar.shot_annotate.clear(mut ann)
                            ann_on = false
                            ann_drag = false
                            ann_hover = -1
                            ann_kind = tidebar.shot_annotate.KIND_LINE
```

### 4.3 面板 6 事件分支（整块替换 `} else if panel_id == 6 { ... }`，约 2523-2595 行）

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
                                    if tidebar.bridge_shot.Native.save_png(sh_src.x, sh_src.y, sh_src.w, sh_src.h, cp.as_ptr(), cp.len()) != 0 {
                                        // E-04: burn the annotation strokes into the saved PNG. Doc
                                        // coordinates are capture-local physical px; sh_src is already
                                        // clamped to the captured desktop (screenshot.region_of / pick),
                                        // so the crop origin in capture-local px is (sh_src.x - ox,
                                        // sh_src.y - oy) and the PNG pixel grid matches capture pixels
                                        // 1:1 (scale = 1.0).
                                        let seg_txt = tidebar.shot_annotate.pack_for_png(ann, (sh_src.x - ox).to_f32(), (sh_src.y - oy).to_f32(), 1.0)
                                        if std.text.len(seg_txt) > 0 {
                                            let cd = std.ffi.CStr.from_str(seg_txt) catch { std.Malformed {} => c"" }
                                            let _ = tidebar.bridge_shot_burn.Native.burn_png(cp.as_ptr(), cp.len(), cd.as_ptr(), cd.len())
                                        }
                                        tidebar.screenshot.history_push(mut sh_hist, full, now_u)
                                        sm_close = true
                                    }
                                }
                            } else if vk == 27 && sh_src.w > 0 {
                                sh_src = tidebar.screenshot.Rect { x: 0, y: 0, w: 0, h: 0 }
                                sh_sel = tidebar.screenshot.selection_none()
                                repaint = true
                            } else if ann_on && (vk == 49 || vk == 50 || vk == 51 || vk == 52) {
                                ann_kind = vk - 48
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

### 4.4 若已应用 S6 契约 §2.4：仅替换保存成功块（独立 save hunk）

把 `save_png(...) != 0 {` 成功分支改成：

```blood
                                    if tidebar.bridge_shot.Native.save_png(sh_src.x, sh_src.y, sh_src.w, sh_src.h, cp.as_ptr(), cp.len()) != 0 {
                                        let seg_txt = tidebar.shot_annotate.pack_for_png(ann, (sh_src.x - ox).to_f32(), (sh_src.y - oy).to_f32(), 1.0)
                                        if std.text.len(seg_txt) > 0 {
                                            let cd = std.ffi.CStr.from_str(seg_txt) catch { std.Malformed {} => c"" }
                                            let _ = tidebar.bridge_shot_burn.Native.burn_png(cp.as_ptr(), cp.len(), cd.as_ptr(), cd.len())
                                        }
                                        tidebar.screenshot.history_push(mut sh_hist, full, now_u)
                                        sm_close = true
                                    }
```

> 保存先 `save_png`、成功后再 `burn_png`；burn 的返回值目前忽略：即使烧录失败，原始截图仍已落盘（不会因标注失败丢失截图）。若需要提示失败，可将返回值 `!= 0` 记为状态显示。

### 4.5 面板 6 绘制追加（`panel_shot.draw_chrome(...)` 之后、`if vw > 0 && vh > 0` 块内，约 3307 行）

```blood
                        tidebar.panel_shot.draw_chrome(pf_vis.rect.x, pf_vis.rect.y, p, selw, cur_src, sh_hx, sh_hy, show_mag, sh_drag)
                        // E-04 annotation layer: live strokes (preview) + HUD. Stroke widths are
                        // capture pixels; ann_k converts them to panel DIPs so the overlay matches
                        // the burned PNG (same geometry as pack_for_png).
                        let ann_k = ir.w / vw.to_f32()
                        let ann_segs = tidebar.shot_annotate.segments(ann)
                        let ai: u64 = 0
                        while ai < ann_segs.len() {
                            let sg = ann_segs[ai]
                            let (pax, pay) = tidebar.shot_annotate.to_panel_local(sg.ax, sg.ay, vw, vh)
                            let (pbx, pby) = tidebar.shot_annotate.to_panel_local(sg.bx, sg.by, vw, vh)
                            let step0 = sg.width * ann_k * 0.35
                            let step = if step0 < 1.0 { 1.0 } else { step0 }
                            let pts = tidebar.shot_annotate.line_points(pax, pay, pbx, pby, step)
                            let pi: u64 = 0
                            while pi < pts.len() {
                                tidebar.draw.circle(pf_vis.rect.x + pts[pi].x, pf_vis.rect.y + pts[pi].y, sg.width * 0.5 * ann_k + 0.5, sg.argb)
                                pi += 1
                            }
                            ai += 1
                        }
                        // HUD: 标注/框选 toggle, then 撤销 / 重做 / 清空 while annotating.
                        let hud_y = pf_vis.rect.y + tidebar.shot_annotate.HUD_Y
                        let hx0 = pf_vis.rect.x + tidebar.shot_annotate.hud_x(0)
                        let hw = tidebar.shot_annotate.HUD_W
                        let hh = tidebar.shot_annotate.HUD_H
                        tidebar.draw.rr(hx0, hud_y, hw, hh, 13.0, if ann_on { p.accent } else { p.tile })
                        tidebar.draw.label(if ann_on { "框选" } else { "标注" }, hx0, hud_y, hw, hh, 11.0, if ann_on { p.on_accent } else { p.text }, 1, 1)
                        if ann_on {
                            let hx1 = pf_vis.rect.x + tidebar.shot_annotate.hud_x(1)
                            let hx2 = pf_vis.rect.x + tidebar.shot_annotate.hud_x(2)
                            let hx3 = pf_vis.rect.x + tidebar.shot_annotate.hud_x(3)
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
```

> 与 S6 契约 §2.5 的唯一差别：预览线宽/步长乘 `ann_k = ir.w / vw`（panel DIP / capture px），1280×720→960×600 或 1920×1080→960×540 的遮罩上所见线宽与烧录 PNG 的像素宽度一致。

### 4.6 交互速查（补丁内置）
- 进入截图遮罩：`标注` HUD（左上第 1 个胶囊）→ 进入标注模式（按钮变 `框选`）；`撤销/重做/清空` 出现；
- 标注模式左键拖动 = 画当前工具；`1` 直线 `2` 矩形 `3` 箭头 `4` 自由笔；`Ctrl+Z` 撤销、`Ctrl+Y` 重做；`Esc` 沿用现有全局关闭（下次进入自动 `clear`）；
- 非标注模式 = 原框选 / 悬停窗口 / 放大镜 / `Enter` 保存；
- 保存：`Enter` 成功后把 `pack_for_png(ann, sh_src.x - ox, sh_src.y - oy, 1.0)` 交给 `tb_shot_burn_png`；无笔画（`seg_txt == ""`）时完全不调用 burn。

---

## 5. Stash 文件拖入导入助手（`src/stash.blood`，本任务标题项）

新增纯函数（已交付函数未改）：

```blood
// Imports a newline-separated list of dropped paths (HDROP / clipboard file lists; "\r\n"
// and blank lines are tolerated). Each path is classified with stash_kind_of_path and
// added/refreshed through stash_add (dedupe, 60-entry cap, oldest-unpinned eviction apply).
// Returns the number of non-empty paths imported (0 for a blank list).
pub fn stash_import_paths(mut s: Stash, paths_nl: str, now_min: i32) -> i32
```

宿主用法（可选，接 `WM_DROPFILES`/OLE drop 时一行）：

```blood
let _ = tidebar.stash.stash_import_paths(mut sa_stash, dropped_paths_nl, mins)
stash_save(sa_stash) // CONTRACT-S6-STASH-SHOT.md §1.2 的 helper
```

说明：`stash_import_paths` 只是导入助手；把拖到窗口的文件/文本送进 Blood 仍需要 C++ 侧 `DragAcceptFiles` + `WM_DROPFILES`（或 `IDropTarget`）把路径推入事件 ring（新增事件 kind，例如 10 = drop）。该 C++ 桥**不在本次文件边界内**（本任务只允许新建 `win/shot_burn.cpp`），未实现、未声称已接线；`panel_stash.draw(..., drop_ready)` 继续保持 `false`，直到 drop 桥落地。若 drop 桥能 `GetFileAttributesW` 判定目录，建议直接 `stash_add(mut s, exact_kind, "", path, mins)` 以区别无扩展名文件与文件夹。

---

## 6. 探针验证结果（`tools/verify-shot-burn.py`，纯文件 + 像素，无 GUI）

命令：`python tools/verify-shot-burn.py` → **RESULT: PASS (25/25 checks passed)**（log 写入 `docs/verify/m1/verify-shot-burn.log`，`*.log` 已被 .gitignore 忽略）。

探针做了什么：在临时目录内嵌生成 `probe_shot_burn.cpp`（`GetCommandLineW`+`CommandLineToArgvW` 取 UTF-16 参数 → 转 UTF-8 → 调 `tb_shot_burn_png`，与 Blood FFI 完全同形），用 `cl /std:c++20 /O2 /EHsc` 与 `win/shot_burn.cpp` 链接成 `probe_shot_burn.exe`（`windowscodecs.lib gdi32.lib ole32.lib user32.lib shell32.lib uuid.lib`）。

关键断言（全部 PASS）：
```
[build] build probe + win/shot_burn.cpp (MSVC cl)                     PASS
burn returns segment count 5 (red line + green rect x4)              PASS  burn_rc=5
PNG stays 120x90 and opaque                                          PASS  size=(120, 90) mode=RGBA
red line centre (50,10) is red                                       PASS  (255, 0, 0, 255)
red line near its start (20,10) is red                               PASS  (255, 0, 0, 255)
stroke width bounded: (50,14) stays background                       PASS  (30, 40, 50, 255)
green rect left edge (20,50) is green                                PASS  (0, 200, 0, 255)
green rect top edge (50,30) / right (80,50) / bottom (50,70) / corner (20,30) PASS  (0, 200, 0, 255)
rect interior (50,50) untouched                                      PASS  (30, 40, 50, 255)
far corner (115,85) is still (30,40,50)                              PASS  (30, 40, 50, 255)
top-left corner (2,2) still (30,40,50)                               PASS  (30, 40, 50, 255)
successful burn leaves no .tmp residue                               PASS  []
second burn on same PNG returns 5 and keeps pixels                   PASS  rc=5
CJK + space PNG path burns a blue line (UTF-8→UTF-16)                PASS  rc=1 px=(0, 0, 255)
zero-length segment draws a white dot at (40,40)                     PASS  rc=1 px=(255, 255, 255)
blank segment list returns 0 and leaves PNG byte-identical           PASS  rc=0
missing PNG returns a negative code (-2)                             PASS  rc=-2
missing PNG leaves no missing.png.tmp behind                         PASS
malformed colour token returns a negative code (-4), PNG unchanged   PASS  rc=-4
no .tmp residue in temp dir after all cases                          PASS  []
```

数据文件与 `shot_annotate.pack_for_png` 字节一致（由 `shot_annotate` 测试 "pack_for_png matches the C++ shot_burn text format" 锁定同一字符串）：
```
10.00,10.00,100.00,10.00,6.00,FF0000
20.00,30.00,80.00,30.00,3.00,00C800
80.00,30.00,80.00,70.00,3.00,00C800
80.00,70.00,20.00,70.00,3.00,00C800
20.00,70.00,20.00,30.00,3.00,00C800
```

---

## 7. Blood 侧验证

```
blood check                          -> ok: check
blood test -k shot_annotate          -> 16/16（原 11 + 新增 5：fmt_f2/hex6、pack 格式与形状、原点/缩放、活动笔画+箭头、负偏移）
blood test -k stash                  -> 15/15（`-k stash` 同时匹配 tidebar.stash 8 条 + tidebar.panel_stash 7 条；
                                                 stash 新增 1 条：stash_import_paths 拖入列表/CRLF/去重刷新/空列表）
临时副本（D:/18225/Temp/s6b-check，应用本契约 §2-§4 的 package.blood + main.blood 全补丁）:
  blood check                        -> ok: check
```

未做（本 worker 环境限制）：全量 `blood test`、`blood build`、任何 GUI verify。合入后建议 integrator 跑一次全量 `blood test`（本工作树在 S6 合并后单测数：stash +1、shot_annotate +5）与 `verify-panels`；截图标注的 GUI 实测依赖 §4 接线（`verify-panels.py` 的 shot 分支可后续扩展成「标注后 Enter 保存 → 像素断言」）。

---

## 8. 已知限制（诚实清单）

1. **GDI 笔画无抗锯齿**：`ExtCreatePen(PS_GEOMETRIC|PS_ENDCAP_ROUND|PS_JOIN_ROUND)` 硬边缘（探针像素在几何中心纯色、边缘按 GDI 覆盖规则）。圆头/圆角端点保证形状自然，但斜线边缘会有像素锯齿；若后续要抗锯齿，可改为超采样 DIB 再 `StretchBlt(HALFTONE)` 或 C++ 距离场光栅化，不影响本契约的数据格式/API。
2. **重编码改变文件字节**：`tb_shot_burn_png` 用 WIC PNG 无损重编码并原子替换原文件（像素不变，PNG 压缩字节/体积可能变化）；输出为 32bpp RGBA（alpha 全 255），与 `tb_shot_save_png` 现有 32bpp 输出一致。
3. **同步调用**：`burn_png` 在保存后同步执行（解码+绘制+编码一张选区 PNG，通常几十毫秒）；一次保存只调用一次，主线程可接受；若将来大图卡顿，可在 `burn_png` 内部优化或改后台队列。
4. **burn 失败不阻断保存**：`main.blood` 忽略 `burn_png` 返回值（负错误码时原 PNG 无标注但截图已保存，`.tmp` 已清理）；如需 UI 提示请用返回值。
5. **C++ 仅探针编译验证**：`win/shot_burn.cpp` 已用 MSVC `cl /std:c++20 /O2 /EHsc` 与探针编译链接验证；**未在完整 `blood build`（package.blood c_sources + 现有 libs）下构建**（CPU 静默窗口/时间约束）。它只用 `windowscodecs`/`gdi32`/`ole32` 与标准 C++，编译方式与 `win/screenshot.cpp` 同套路；若 Blood 构建器用 clang-cl，如遇 `IID_PPV_ARGS` 之类的兼容告警可按 `win/screenshot.cpp` 改 `__uuidof` 显式写法。
6. **Stash 拖入仅助手**：`stash_import_paths` 已完成并测试，但把 `WM_DROPFILES`/OLE drop 送入 Blood 的 C++ 桥未实现（超出本次文件边界）；`drop_ready` 仍为 `false`。
7. **未实测 GUI**：标注绘制/保存体验未在真实 `tidebar.exe` 上跑；本 worker 遵守 GUI 隔离，未启动应用、未 taskkill。
