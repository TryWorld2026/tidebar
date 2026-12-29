# mod-shot-suite (W4) status — E-04 截图历史面板 + 批注扩展 + 新文件烧录 + PNG→剪贴板纯内存编码

- Worktree: `C:/Users/18225/orca/workspaces/Tidebar/mod-shot-suite`
- Branch: `TryWorld2026/mod-shot-suite` @ **`a803fad`**（基线 `5612171`，工作树干净 `git status --short` 为空）
- Contract: `E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-M05-SHOT-SUITE.md`
- 未修改任何已有文件；未 import 任何新 bridge 进被测试的纯模型；未运行 `blood build` / 全量 `blood test` / 任何 GUI 或 `tidebar.exe` / taskkill。

## Delivered（6 个新文件）
1. `src/shot_annotate_ext.blood`（namespace `tidebar.shot_annotate_ext`，0 extern）：统一 `Op`（PEN/LINE/RECT/ARROW/MOSAIC/TEXT，颜色与 `shot_annotate` 同款不透明 ARGB）+ `Doc { ops, redo_stack, next_group }`；`push_op`/`push_pen`（整笔一组 undo）/`undo`/`redo`/`can_undo`/`can_redo`/`clear`；`MAX_STEPS=200` 组（超限丢最旧组）、`MAX_OPS=2000`；`arrow_wings`（25°，与 shot_annotate / C++ 同公式）；`mosaic_rect` clamp；`truncate_utf8`/`sanitize_text`（CR/LF→空格，UTF-8 边界截断 ≤256B）；`to_lines_v2(doc, scale)` / `to_lines_v2_at` 输出 `L/R/A/M/T` 协议（`T` 文本=第 5 逗号后全部内容，保留逗号/中文）。
2. `src/panel_shot_history.blood`（namespace `tidebar.panel_shot_history`）：520×460 DIP，`panel_id=20`、cmd `509`；`HistEntryLite`/`HistUi`；`from_shot_history` 映射；`hit(x,y,n,scroll)` + `hit_dialog` + `hit_panel`；`click` 动作表（`ACT_COPY/SAVE_AS/OPEN/DELETE_INDEX/DELETE_REQUEST/DELETE_DISK_CONFIRM/CLEAR_REQUEST/CLEAR_CONFIRM/CLOSE`）；`notify_copied -> ACT_COPY_OK`；默认删除仅移索引（`delete_disk=false`），磁盘删除需 `delete_disk=true` + 二次确认；清空两层确认；`draw(px,py,p,st,thumbs_note)`（含精致占位缩略图、已复制徽标、确认弹层；真实缩略图挂点 `thumb_rect(slot)` + `draw_img_bridge`）。
3. `src/shot_burn_ext_bridge.blood`：仅 `burnx_png` FFI 声明（未被测试 import）。
4. `src/clip_image_bridge.blood`：仅 `clip_png_to_dib` / `clip_write_dib` FFI 声明（未被测试 import）。
5. `win/shot_burn_ext.cpp`：`tb_shot_burnx_png` — UTF-8→UTF-16 + `GetFullPathNameW` + `CompareStringOrdinal` 同路径 `-7`；目标已存在 `-8`；WIC 解码 32bpp BGRA DIB；`L/R/A/M(8×8 块均值)/T(CreateFontW+TextOutW 透明底)`；全部解析后才画，坏行 `-4`；编码到 `<dst>.tmp.<pid>` 后 `MoveFileExW`（无 REPLACE_EXISTING）失败 `-6` 并清理；空 data 返回 0 不建文件；零 GDI 泄漏；无 uuid.lib。
6. `win/clip_image.cpp`：`tb_clip_img_png_to_dib`（WIC 内存 PNG→40B `BITMAPINFOHEADER` + bottom-up BGRA；问长返回 `40+w*h*4`；cap 不足 `-2` 不动缓冲；坏 PNG `-3`；纯内存不碰剪贴板）；`tb_clip_img_write_dib`（显著警告：覆盖剪贴板，仅用户显式“复制图片”可调；OpenClipboard→EmptyClipboard→GlobalAlloc→SetClipboardData(CF_DIB)→CloseClipboard，失败清理）。

## Verification（全部串行 CPU 静默窗口内完成）
- `PYTHONUTF8=1 blood test -k shot_annotate_ext` → **`picked=16 executed=16 passed=16 failed=0`**
- `PYTHONUTF8=1 blood test -k panel_shot_history` → **`picked=19 executed=19 passed=19 failed=0`**
- `PYTHONUTF8=1 blood check` → **`ok: check`**
- C++ 探针（`D:/18225/Temp/shot-suite/`，`cl /nologo /std:c++20 /O2 /EHsc /utf-8` 只 link `windowscodecs.lib gdi32.lib user32.lib ole32.lib`）：**`RESULT: PASS (63 passed, 0 failed)`**，exit 0；报告 `D:/18225/Temp/shot-suite/probe_report.txt`，源码 `probe_suite.cpp` + `build_probe.bat` 保留（obj/exe/work 已清）。
  - 合成 160×64 PNG（底 RGB(20,40,60)，124..152×4..28 噪声块）；`L,R,A,M,T`（文字 `你好, 标注, 测试!`）烧录到全新目标 rc=5；
  - 同路径（含 `.\\`、大小写变体）`-7`；目标已存在 `-8`；两者均保证源/已存在文件字节不变；
  - 像素：红线/绿框/黄箭头杆与双翼命中、文字 577 像素/最右 x=101（逗号后中文完整）、马赛克方差 5455.8 → 20.5（<0.25×）、8×8 块内一致、操作框外 4702 像素 0 变化；
  - 非法行/坏 hex/空文本/短 M 行 `-4` 且不生成目标、无 tmp 残留；空 data `0` 不建目标；CJK+空格路径成功；
  - `clip_png_to_dib`：need=41000、写入=41000、canary 0xAB 不变、`biSize/biWidth/biHeight(+64)/biPlanes/biBitCount(32)/biCompression(0)/biSizeImage` 正确、bottom-up BGRA 像素与源一致、cap 不足 `-2` 且缓冲+canary 原样、junk/截断 PNG `-3`、零长/空指针 `-1`；
  - **探针从不调用 `tb_clip_img_write_dib`，不引用任何剪贴板 API**。

## 遗留 / 待集成（详见契约 §5、§7）
- `package.blood`：`c_sources` 追加 `"win/shot_burn_ext.cpp", "win/clip_image.cpp"`；`libs` 无需新增（已验证不需 uuid.lib）。
- `main.blood`：面板 `panel_id=20`/cmd `509` 分派、`sh_idx: shot_history.Hist` 持久化（当前仅有内存环 `sh_hist: screenshot.History`）、burnx 保存调用（唯一新文件名；遇 `-8` 换名）、另存为对话框、打开查看器、`clip_png_to_dib` 所需的 PNG 文件二进制读取通路（Blood 侧暂无统一 read_bytes）、真实缩略图 blit、胶囊 History 飞入动画与拖出等。
- 剪贴板写入与另存为覆盖属系统副作用，必须由用户显式点击触发并另行 GUI 黑盒验证；本次未触碰系统剪贴板。
