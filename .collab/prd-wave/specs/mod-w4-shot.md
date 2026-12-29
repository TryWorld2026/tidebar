# 补缺 Worker W4：截图历史面板 + 批注扩展（马赛克/文字/图形）+ 新文件烧录 + PNG→剪贴板纯内存编码（E-04）

先读并严格遵守：`E:/CodingXM/Tidebar/.collab/prd-wave/MODULE-WORKER-RULES.md`。
再读 `E:/CodingXM/Tidebar/.collab/prd-wave/PRD-MODULE-ACCEPTANCE.md` 中 `## E-04` 与 `## X-05` 原文。
先读现有模块了解真实接口（**只读不改**）：`src/shot_history.blood`、`src/shot_annotate.blood`、`src/panel_shot.blood`、`win/shot_burn.cpp`、`win/clipboard.cpp`、`src/clipboard.blood`、`tools/verify-shot-burn.py`。

## 允许新建的文件（严格只这些，禁止修改任何已有文件）
1. `src/panel_shot_history.blood`（面板模型 + draw/hit，≥ 15 单测，测试名含 `panel_shot_history`）
2. `src/shot_annotate_ext.blood`（纯模型：扩展图形/马赛克/文字与 undo/redo 文档模型，≥ 16 单测，测试名含 `shot_annotate_ext`）
3. `src/shot_burn_ext_bridge.blood`（仅新 C 导出 FFI 声明，不被测试 import）
4. `win/shot_burn_ext.cpp`（自包含 TU，支持图形/马赛克/文字烧录到**全新目标文件**，绝不覆盖原图；导出前缀 `tb_shot_burnx_`）
5. `win/clip_image.cpp`（自包含 TU，PNG→DIB 纯内存编码 + 剪贴板写入函数分离；导出前缀 `tb_clip_img_`）

（可选 `src/clip_image_bridge.blood` 纯 FFI 声明，同样不被测试 import。）

## 1. `src/shot_annotate_ext.blood`（批注文档扩展模型）
先读 `src/shot_annotate.blood` 的 struct/段格式（它用 `pack_for_png()` 打包 `"x0,y0,x1,y1,width,RRGGBB"` 线段给 `tb_shot_burn_png`）。
- 定义统一 `Op` 模型：`kind`（`OP_PEN=1`（多段自由笔，展开为线段）、`OP_LINE=2`、`OP_RECT=3`、`OP_ARROW=4`（含两端点与箭头头部夹角计算，输出两条翼线端点坐标）、`OP_MOSAIC=5`（矩形区域马赛克）、`OP_TEXT=6`（x, y, size, color, text））、`color: i32`（RGB 整数或你现有 `shot_annotate` 一致格式——先读 `shot_annotate.blood` 颜色表示保持一致！）、`width: f32`、`x0/y0/x1/y1: f32`、`text: str`、`size: f32`。
- 文档状态 `Doc`：`ops: Vec<Op>` + `redo_stack: Vec<Op>`（或快照栈，限制最大 200 步防内存膨胀）；`push_op`（清 redo 栈）、`undo`、`redo`、`can_undo/can_redo`、`clear`；提供 `to_lines_v2(doc, scale) -> str` 输出给新烧录器 C ABI 的文本协议（每行带类型前缀，见下方 C 协议；文字内容先把 `\n`/`\r` 替换为空格防破坏行协议，`|`,`\` 等分隔冲突字符要转义或选用安全分隔编码并在 C++ 解析中一一对应）。
- 文字 UTF-8 安全截断与马赛克区域 clamp（钳到画布 `w×h` 内，宽/高 ≤0 忽略）。

## 2. `win/shot_burn_ext.cpp`（烧录到新文件，绝不覆盖原图）
导出：
- `int32_t tb_shot_burnx_png(uint64_t src_addr, uint64_t src_len, uint64_t dst_addr, uint64_t dst_len, uint64_t data_addr, uint64_t data_len)`：
  - 参数校验；把 `src` 与 `dst` UTF-8 转 UTF-16（`MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, ...)`），用 `GetFullPathNameW` 规范化后 `_wcsicmp`/`CompareStringOrdinal` 不区分大小写比较：**若规范化路径相同直接返回专用负错误码（如 `-7`），绝不修改 `src` 或任何已有文件**。
  - 若 `dst` 已存在（`GetFileAttributesW != INVALID_FILE_ATTRIBUTES`）：**也拒绝返回专用错误码（如 `-8`）**，保证永不覆盖任何已有图片！（宿主每次保存传唯一新文件名，例如带毫秒或随机后缀；契约写明命名规则）。可在文档注释写清此「只写全新文件」安全契约。
  - 用 WIC 从 `src` 解码到 32bpp BGRA top-down DIB section（直接照 `win/shot_burn.cpp` 的 WIC + DIB 流程写，可复用同风格代码但符号/函数名独立——同仓库 MIT 代码复用完全允许）。
  - 解析 `data` 行协议（UTF-8 文本，CRLF/LF 均可）：
    * `L,x0,y0,x1,y1,w,RRGGBB` 线段（round cap pen）
    * `R,x0,y0,x1,y1,w,RRGGBB` 矩形描边（空心矩形用 4 条线段或 GDI Rectangle+圆角笔，保持非标注像素不动）
    * `A,x0,y0,x1,y1,w,RRGGBB` 箭头（线段 + 两侧箭头翼线，纯几何计算）
    * `M,x,y,w,h` 马赛克：在 DIB 像素缓冲上对矩形区域按块大小（如 8×8 像素或区域 1/8 边长，取合理块尺寸）做**每块平均色填充**（直接读写 DIB `bits` 内存指针，`BGRA` 字节序注意 alpha 保持 255 或原 alpha；clamp 到图片边界，区域为空跳过）
    * `T,x,y,size,RRGGBB,<text>` 文字批注：`<text>` 为该行第 5 个逗号后的**剩余全部内容**（这样文字里含逗号也不会截断！写进协议并测试带逗号中文文字）；用 GDI 内存 DC 兼容位图或直接在已选入 DIB 的内存 DC 上 `SetBkMode(TRANSPARENT)` + `SetTextColor` + 按 size 创建字体（`CreateFontW`，`lfHeight = -MulDiv(size, ...)` 简单像素高度）`TextOutW` 绘制（绘制到内存 DC 对应像素后像素就在 DIB 里；注意 `ExtCreatePen`/画笔与 GDI 对象每次用完 `DeleteObject` 零 GDI 句柄泄漏）。
    * 空行跳过；格式错误的行计入错误（返回 `-4` 且不写目标文件——先全部解析校验再画，或画在内存 DIB 上失败直接丢弃，只有全部成功才编码输出）。
  - 编码 PNG 到临时文件 `<dst>.tmp.<pid>`，成功后 `MoveFileExW(tmp, dst, MOVEFILE_WRITE_THROUGH)`（**不带 `REPLACE_EXISTING`**！若 tmp 到 dst 之间出现同名目标则移动失败返回错误，绝不覆盖已有文件）；失败清理临时文件。
  - 返回绘制的操作数（≥0）或负错误码。只用 `windowscodecs`、`gdi32`、`user32`、`ole32`（都已在 `package.blood` `libs`）。

## 3. `win/clip_image.cpp`（PNG 转剪贴板 DIB 字节，纯内存可测）
导出：
- `int64_t tb_clip_img_png_to_dib(uint64_t png_addr, uint64_t png_len, uint64_t out_addr, uint64_t out_cap)`：
  - 用 WIC 把内存 PNG（`SHCreateMemStream` 或 `CreateStreamOnHGlobal`——需要 `shlwapi`？`package.blood` 没有 `shlwapi`！用 `CreateStreamOnHGlobal`（`ole32`，已在 libs）+ `GlobalAlloc`/`GlobalLock` 内存流，完全在 `ole32` 内）解码为 32bpp 图像；
  - 手动打包标准 `BITMAPINFOHEADER`（40 字节，`biBitCount=32`，`biCompression=BI_RGB`，`biHeight` 正值 bottom-up 或负值 top-down 写明——剪贴板 `CF_DIB` 兼容起见用正值 bottom-up）+ 每像素 BGRA 字节（转 bottom-up 行序，行 stride = `width*4` 已是 4 字节对齐）；
  - 总字节数 = `40 + width*height*4`；若 `out_cap` 足够则复制并返回总字节数，否则返回**所需字节数的正值或约定的负数？** 简单明确约定：`out_cap==0 || out_addr==0` 时返回所需总字节数（供调用者先问长度再分配），实际写入时若 `out_cap < needed` 返回 `-2`（不写入）并保证 canary 字节不变。错误返回负码（`-1` 参数坏，`-3` PNG 解码失败）。
- `int32_t tb_clip_img_write_dib(uint64_t dib_addr, uint64_t dib_len)`：
  - 真正的剪贴板写入包装（内部 `OpenClipboard(NULL)` → `EmptyClipboard()` → `GlobalAlloc(GMEM_MOVEABLE)` + 复制 → `SetClipboardData(CF_DIB, h)` → `CloseClipboard()`，任何一步失败清理 HGLOBAL 并 `CloseClipboard`）。
  - **在文件头注释显著写明：此函数会覆盖系统剪贴板，只能由宿主在用户点击「复制图片」时调用，自动测试严禁调用！**
- `win/clip_image.cpp` 需要的 lib：`ole32`（流与 GlobalAlloc，`GlobalAlloc` 在 kernel32）+ `windowscodecs` + `user32`（剪贴板）——全在 `package.blood` `libs` 里，无需新 lib！

## 4. `src/panel_shot_history.blood`（截图历史面板，逻辑 `panel_id` 已由协调者分配为 `20`，cmd `509`）
先读 `src/shot_history.blood` 的真实 API 与记录 struct（路径/时间戳/尺寸等字段），以及 `src/panel_calendar.blood` 的 draw 风格。
- 常量 `W: f32 = 520.0`、`H: f32 = 460.0`（也可按 PRD 调整但导出常量）。
- 纯状态 `HistUi`：`sel: i32`、`scroll: i32`、`items: Vec<HistEntryLite>`（自己定义轻量 struct `{ id: i32, path: str, w: i32, h: i32, ts: i64 }`，由宿主从 `shot_history` 映射填入，避免耦合内部 struct 变化）、`confirm_clear: bool`、`hover: i32`。
- 导出 `hit(x: f32, y: f32, n: i32, scroll: i32) -> i32`、`click(st, id) -> i32`（动作枚举：`ACT_NONE`、`ACT_COPY`、`ACT_SAVE_AS`、`ACT_OPEN`、`ACT_DELETE_INDEX`（**默认只从索引移除不删磁盘文件**，删除磁盘需单独二次确认模型字段——读 PRD E-04 原文看「历史」验收怎么写再定）、`ACT_CLEAR_REQUEST`/`ACT_CLEAR_CONFIRM`、`ACT_CLOSE`、`ACT_COPY_OK` 等）、`draw(px, py, p, st, thumbs_note)`（`needs { tidebar.bridge.Win, std.mem.Arena }`，缩略图若不加载像素用精致占位色块 + 文件名/尺寸/时间文本绘制，注释说明宿主后续可通过现有 `draw_img` 绘制真实缩略图并在契约给出挂点）。

## 验证要求（全部零 GUI、零真实剪贴板写入、零覆盖原图）
- `blood test -k shot_annotate_ext` ≥16 全过；`blood test -k panel_shot_history` ≥15 全过；`blood check` ok。
- `cl` 在 `D:/18225/Temp/shot-suite/` 编译一个 probe.exe 链接 `shot_burn_ext.cpp` 与 `clip_image.cpp`（`/link windowscodecs.lib gdi32.lib user32.lib ole32.lib`）：
  * 探针先用 WIC 或 GDI 在 Temp 生成一张合成小 PNG（如 64×48 带已知底色像素），**不要引入额外 lib**（直接用 `clip_image`/`shot_burn` 的 WIC 编码或 GDI+？GDI+ 需 `gdiplus.lib` 不在 libs！改用 WIC `CoCreateInstance(CLSID_WICImagingFactory)` 创建 encoder 写合成 PNG——几十行标准代码，只用 `windowscodecs`+`ole32`）。
  * 测 `tb_shot_burnx_png`：同路径拒绝（返回负码且源文件 sha/字节完全不变）、目标已存在拒绝（原目标字节不变）、全新目标写入成功且返回操作数 == 输入条数、文字含逗号与中文字符正确绘制后目标 PNG 非空且像素有变化、马赛克区域内像素方差显著下降而区域外像素与原图一致、非法行返回错误且不生成目标文件。
  * 测 `tb_clip_img_png_to_dib`：问长度返回 `40+w*h*4`、实际转换返回相同字节数且 `biSize==40`、`biWidth==w`、`biHeight==h`、越界 cap 拒绝且 canary 不变、坏 PNG 返回负码。**绝不调用 `tb_clip_img_write_dib`**（可在探针源码里仅声明不调用，或根本不调它）。确认测试前后用户剪贴板不受任何影响（探针从不碰剪贴板 API）。

完成后写 `E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-M05-SHOT-SUITE.md` 与 `status/mod-shot-suite.md`，commit 自己分支（只 add 允许清单内文件）。契约写明 `package.blood` `c_sources` 需追加 `"win/shot_burn_ext.cpp"`、`"win/clip_image.cpp"`，libs 无需新增。
