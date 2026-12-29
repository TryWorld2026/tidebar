# CONTRACT-M05-SHOT-SUITE — W4 补缺：截图历史面板 + 批注扩展（马赛克/文字/图形）+ 新文件烧录 + PNG→剪贴板纯内存编码（PRD E-04 / X-05）

**分支 / commit**：`TryWorld2026/mod-shot-suite` @ **`a803fad`**（`feat(shot-suite): screenshot history panel, extended annotation model & burnx/clip-image C bridges (E-04)`），`git status --short` 为空。未修改任何已有文件，未触碰 `.collab`（主工作树由协调者独占）。

**新建文件（6 个，全部在允许清单内）**：

| 文件 | 作用 |
|---|---|
| `src/shot_annotate_ext.blood` | namespace `tidebar.shot_annotate_ext`：扩展批注文档模型（笔/线/矩形/箭头/马赛克/文字 + undo/redo + v2 文本协议），纯 Blood，0 extern，**16 个单测** |
| `src/panel_shot_history.blood` | namespace `tidebar.panel_shot_history`：截图历史面板（520×460 DIP，逻辑 `panel_id = 20`，菜单 `cmd = 509`），纯状态 + `draw`，**19 个单测** |
| `src/shot_burn_ext_bridge.blood` | namespace `tidebar.bridge_shot_burnx`：仅 FFI 声明 `tb_shot_burnx_png`（**不被任何纯模型/测试 import**） |
| `src/clip_image_bridge.blood` | namespace `tidebar.bridge_clip_image`：仅 FFI 声明 `tb_clip_img_png_to_dib` / `tb_clip_img_write_dib`（**不被任何纯模型/测试 import**） |
| `win/shot_burn_ext.cpp` | 自包含 C++20 TU：图形/马赛克/文字烧录到**全新目标文件**（永不覆盖原图/已有文件），导出前缀 `tb_shot_burnx_` |
| `win/clip_image.cpp` | 自包含 C++20 TU：PNG→CF_DIB 纯内存编码 + 剪贴板写入（写入函数仅限用户显式“复制”），导出前缀 `tb_clip_img_` |

**需要协调者修改的宿主/打包文件（本 worker 严禁改）**：
1. `package.blood` → `ffi.windows.c_sources` **追加两个路径**：
   `"win/shot_burn_ext.cpp", "win/clip_image.cpp"`
2. `package.blood` → `libs` **无需新增**：两个 TU 只用到 `windowscodecs`、`gdi32`、`user32`、`ole32`（均已存在）。**不使用 `uuid.lib`**（WIC CLSID/IID/像素格式 GUID 全部用 TU 内本地常量副本，与 `win/clipboard.cpp` 同款写法；已用 `cl` 只链接 `windowscodecs.lib gdi32.lib user32.lib ole32.lib` 验证通过）。
3. 无新增 `panel_id`（用已分配逻辑 `20`）、无新增 cmd（用已登记 `509`）、无新 surface 槽位。

---

## 1. `src/shot_annotate_ext.blood` — 扩展批注文档模型

颜色格式与 `tidebar.shot_annotate` **完全一致**：`u32` 不透明 ARGB `0xFFRRGGBB`；协议中取低 24 位为 6 位大写 hex（`FF0000`）。坐标是画布像素；`to_lines_v2(doc, scale)` 把画布像素乘 `scale` 后写成输出 PNG 像素坐标（宿主传 `1.0` 或与裁剪缩放一致的比例）。

### 1.1 完整公开 API（逐字）

```blood
pub const OP_PEN: i32 = 1
pub const OP_LINE: i32 = 2
pub const OP_RECT: i32 = 3
pub const OP_ARROW: i32 = 4
pub const OP_MOSAIC: i32 = 5
pub const OP_TEXT: i32 = 6

pub const MIN_WIDTH: f32 = 1.0
pub const MAX_WIDTH: f32 = 32.0
pub const DEFAULT_WIDTH: f32 = 6.0
pub const MIN_TEXT_SIZE: f32 = 8.0
pub const MAX_TEXT_SIZE: f32 = 240.0
pub const DEFAULT_TEXT_SIZE: f32 = 20.0
pub const MAX_TEXT_BYTES: u64 = 256

pub const MAX_STEPS: i32 = 200
pub const MAX_OPS: i32 = 2000

pub const ARROW_HEAD_BASE: f32 = 8.0
pub const ARROW_HEAD_WID: f32 = 1.6
pub const ARROW_HEAD_MAX: f32 = 28.0
pub const ARROW_COS25: f32 = 0.9063
pub const ARROW_SIN25: f32 = 0.4226

@derive(Copy) pub struct P2 { x: f32, y: f32 }

pub struct Op {
    kind: i32      // OP_PEN..OP_TEXT
    color: u32     // 不透明 ARGB (0xFFRRGGBB)
    width: f32     // 线宽（画布 px）；MOSAIC/TEXT 为 0
    x0: f32
    y0: f32
    x1: f32
    y1: f32
    size: f32      // 仅 OP_TEXT 字号（px 高）
    text: str      // 仅 OP_TEXT 内容（已清洗 CR/LF 并按 UTF-8 截断）
    group: i32     // 内部 undo 组号（0 = 由 push_op/push_pen 分配；契约调用方无需设置）
}

pub struct Doc {
    ops: Vec<Op>        // 已提交栈（底 -> 顶）
    redo_stack: Vec<Op> // 已撤销栈（重放顺序）
    next_group: i32
}

pub fn new() -> Doc
pub fn op_new(kind: i32, color: u32, width: f32, x0: f32, y0: f32, x1: f32, y1: f32,
              size: f32, text: str) -> Op
pub fn text_op(x: f32, y: f32, size: f32, color: u32, text: str) -> Op
pub fn clamp_kind(kind: i32) -> i32
pub fn clamp_width(w: f32) -> f32
pub fn clamp_size(sz: f32) -> f32
pub fn opaque_argb(c: u32) -> u32
pub fn truncate_utf8(s: str, max_bytes: u64) -> str
pub fn sanitize_text(s: str, max_bytes: u64) -> str
pub fn mosaic_rect(x0: f32, y0: f32, x1: f32, y1: f32, cw: f32, ch: f32) -> (f32, f32, f32, f32)
pub fn arrow_wings(op: Op) -> (f32, f32, f32, f32)
pub fn count(d: Doc) -> i32
pub fn redo_count(d: Doc) -> i32
pub fn step_count(d: Doc) -> i32
pub fn can_undo(d: Doc) -> bool
pub fn can_redo(d: Doc) -> bool
pub fn push_op(mut d: Doc, op: Op, canvas_w: f32, canvas_h: f32) -> bool
pub fn push_pen(mut d: Doc, pts: Vec<P2>, color: u32, width: f32,
                canvas_w: f32, canvas_h: f32) -> i32
pub fn undo(mut d: Doc) -> bool
pub fn redo(mut d: Doc) -> bool
pub fn clear(mut d: Doc)
pub fn to_lines_v2(d: Doc, scale: f32) -> str
pub fn to_lines_v2_at(d: Doc, origin_x: f32, origin_y: f32, scale: f32) -> str
```

### 1.2 语义要点

- **Op 模型**：`OP_PEN`（多段自由笔：一段一个 Op，`push_pen` 让整笔共享同一 `group`，一次 `undo` 撤整笔）、`OP_LINE`、`OP_RECT`（推入时归一化 + clamp 到画布，零宽或零高被拒绝）、`OP_ARROW`（翼长 `clamp(8 + width*1.6, max 28)`、25° 角，公式与 `tidebar.shot_annotate.segments` 与 `win/shot_burn_ext.cpp` 三处逐位一致）、`OP_MOSAIC`（矩形 clamp 到 `canvas_w × canvas_h`，归一化后 `w<=0 || h<=0` 忽略返回 false）、`OP_TEXT`（`x0/y0` = 左上锚点，`size` clamp 8..240，`<=0` 取 20；文本先 `sanitize_text` 把 `\n`/`\r` 变空格并按 UTF-8 码点边界截到 256 字节；空白文本拒绝）。
- **push_op**：未知 kind 直接 false；成功时清空 `redo_stack`，分配新 group；文档超过 `MAX_STEPS=200` 组时从底部丢弃最旧组（保留最新编辑）；总 Op 数上限 `MAX_OPS=2000`；满时返回 false 且文档不变。
- **push_pen**：`pts.len() < 2`、全重复点、或文档已满 → 返回 0 且不消耗 group/不清 redo；否则返回提交的线段数，整笔一个 group。
- **undo/redo**：按 group 整组撤销/重放（`ops` 顶组 ↔ `redo_stack` 顶组，保持组内原顺序）。新 push 清空 redo。`redo_stack` 天然受 200 组上限约束。
- **关键测试锁定**：`to_lines_v2` 输出与 `win/shot_burn_ext.cpp` 解析互为契约（含带逗号 + 中文文本 `T,12.00,24.00,18.00,FFFFFF,你好, Tidebar, 标注!`）。

### 1.3 v2 文本协议（`to_lines_v2(doc, scale)`；`tb_shot_burnx_png` 的 `data`）

每行一条，LF 结尾；数字用 `tidebar.shot_annotate.fmt_f2`（两位小数定点，`-0.00` 不出现，非正数 `scale` 回退 `1.0`；负偏移允许，交给 C++ 裁剪）：

```
L,x0,y0,x1,y1,width,RRGGBB          OP_PEN / OP_LINE（圆头笔）
R,x0,y0,x1,y1,width,RRGGBB          OP_RECT（归一化 x0<=x1, y0<=y1；空心矩形描边）
A,x0,y0,x1,y1,width,RRGGBB          OP_ARROW（箭杆；翼线由 C++ 同公式重算）
M,x,y,w,h                           OP_MOSAIC（归一化，w/h 恒正；C++ 按 8×8 块均值像素化）
T,x,y,size,RRGGBB,<text>            OP_TEXT；<text> = 第 5 个逗号之后的全部字节
```

`<text>` 原样保留逗号、空格、中文（C++ 只在此行最前面解析 5 个逗号字段；`\r`/`\n` 已在模型侧变空格，故一行一条永不被破坏）。`to_lines_v2_at(doc, origin_x, origin_y, scale)` 先减 crop 原点再乘 scale（用于截图裁剪后 1:1 偏移）；空文档输出 `""`。

---

## 2. `win/shot_burn_ext.cpp` — 烧录到全新目标文件（`tb_shot_burnx_png`）

```c
int32_t tb_shot_burnx_png(uint64_t src_addr, uint64_t src_len,
                          uint64_t dst_addr, uint64_t dst_len,
                          uint64_t data_addr, uint64_t data_len);
```

- **ABI**：`src` / `dst` 为 UTF-8 路径 `(ptr_addr, byte_len)`（≤ 32767 字节）；`data` 为 UTF-8 协议文本 `(ptr_addr, byte_len)`（≤ 8 MiB；`data_len==0` 时 `data_addr` 可为 0）。
- **只写全新文件安全契约（红线）**：
  1. 路径用 `MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS)` 转 UTF-16 → `GetFullPathNameW` 规范化 → `CompareStringOrdinal(..., TRUE)` 大小写不敏感比较；**规范化后与 `src` 相同 → `-7`**（不读不写任何文件）。
  2. `dst` 已存在（`GetFileAttributesW != INVALID_FILE_ATTRIBUTES`）→ **`-8`**，绝不覆盖任何已有图片。
  3. 编码先写临时文件 `<dst>.tmp.<pid>`（该临时名已存在则 `-5`，不覆盖），成功后 `MoveFileExW(tmp, dst, MOVEFILE_WRITE_THROUGH)` **不带 `REPLACE_EXISTING`**；若 tmp→dst 之间出现同名文件则移动失败 `-6` 并删除 tmp。任何失败都清理 tmp。
  4. `src` 全程只读（`GENERIC_READ`），字节不变。
  - **宿主命名规则**：每次保存必须传**唯一新文件名**，例如在 `%USERPROFILE%\Pictures\Tidebar` 下生成 `Tidebar_<YYYYMMDD>_<HHMMSS>_<毫秒或递增序号>[_anno].png`；收到 `-8` 时换下一个序号重试（历史里已有同名文件时也走新名）。「另存为」若用户在保存对话框里确认覆盖已有文件：先让 burnx 写到用户所选路径旁的**新临时名**（如 `<chosen>.<pid>.new.png`），成功后由宿主用自身的文件 API / `MoveFileExW(REPLACE_EXISTING)` 完成用户已确认的覆盖——burnx 自身永不覆盖。
- **返回值**：烧录的操作数（`>= 0`；空 `data` 返回 `0` 且**不创建** `dst`）。错误码：

| 码 | 含义 |
|---|---|
| `-1` | 参数非法（空指针/长度超限/UTF-8 路径或文本非法） |
| `-2` | `src` 不存在/不可读/过大（>64 MiB） |
| `-3` | PNG 解码失败或尺寸越界（> 16384 或 > 32M 像素） |
| `-4` | 协议文本格式错误（未知前缀、字段数不对、数字/hex/UTF-8 非法、文本为空、>4096 条）；**先全部解析校验再画，不创建目标文件** |
| `-5` | PNG 编码 / 临时文件写入失败（含 `<dst>.tmp.<pid>` 已存在） |
| `-6` | `MoveFileExW` 失败（含竞态出现同名目标），tmp 已清理 |
| `-7` | `dst` 规范化路径与 `src` 相同 |
| `-8` | `dst` 已存在（永不覆盖） |

- **绘制语义**（全部在 WIC 解码出的 32bpp BGRA top-down DIB 上进行，GDI 对象全部成对删除）：
  - `L`：圆头圆角几何笔 `ExtCreatePen(PS_GEOMETRIC|PS_SOLID|PS_ENDCAP_ROUND|PS_JOIN_ROUND)` + `MoveToEx/LineTo`；零长度画圆点；线宽 round 后 clamp 1..255。
  - `R`：归一化后 4 条圆头边（与 `win/shot_burn.cpp` 同款）；内部像素不动。
  - `A`：箭杆 + 两条翼（`hl = min(8 + clamp(width,1,32)*1.6, 28)`，`c=0.9063, s=0.4226`；与 `arrow_wings` 相同）；零长度只画圆点。
  - `M`：在 DIB 像素缓冲上按 **8×8 像素块**（区域更小时块收缩到区域边长）求平均色回填（B/G/R/A 四通道均值），区域先按整图四舍五入 clamp，空区域跳过；GDI 绘制前后 `GdiFlush`。
  - `T`：`CreateFontW(-size, 0, 0, 0, FW_SEMIBOLD, ..., ANTIALIASED_QUALITY, DEFAULT_PITCH|FF_SWISS, L"Microsoft YaHei UI")`（失败回退 `Segoe UI`）→ `SetBkMode(TRANSPARENT)` + `SetTextColor` + `TextOutW`（锚点左上角，`size` clamp 4..512，`<text>` 按 UTF-8→UTF-16 严格转换）；读完恢复并 `DeleteObject(font)`。
  - 结束时把所有像素 alpha 置 255（截图不透明，同 `shot_burn.cpp`），WIC 重编码为 PNG。
- **零 GDI 泄漏**：Pen/Brush/Font 每次 `SelectObject` 还原后 `DeleteObject`；DIB/DC 在 `MemDib` 析构还原删除；COM 对象在 `MoveFileExW` 前全部 Release（临时流句柄已关闭）。
- **GUID**：TU 内本地常量副本（`CLSID_WICImagingFactory2`、`IID_IWICImagingFactory`、`GUID_ContainerFormatPng`、`32bppBGRA=0x0f`），不链接 `uuid.lib`。

### 2.1 FFI bridge（逐字，`src/shot_burn_ext_bridge.blood`）

```blood
namespace tidebar.bridge_shot_burnx

extern service Native {
    fn burnx_png(src_addr: u64, src_len: u64, dst_addr: u64, dst_len: u64,
                 data_addr: u64, data_len: u64) -> i32 = "tb_shot_burnx_png";
}
```

---

## 3. `win/clip_image.cpp` — PNG→CF_DIB 纯内存编码 + 剪贴板写入

```c
int64_t tb_clip_img_png_to_dib(uint64_t png_addr, uint64_t png_len,
                               uint64_t out_addr, uint64_t out_cap);
int32_t tb_clip_img_write_dib(uint64_t dib_addr, uint64_t dib_len);
```

### 3.1 `tb_clip_img_png_to_dib`

- 用 WIC 从内存 PNG（`IWICStream::InitializeFromMemory`，仅 `windowscodecs`+`ole32`，无需 `shlwapi`）解到 32bpp BGRA，再手动打包 **40 字节 `BITMAPINFOHEADER` + bottom-up BGRA 行**：
  `biSize=40, biWidth=w, biHeight=+h`（**正值 bottom-up，经典 CF_DIB**）, `biPlanes=1, biBitCount=32, biCompression=BI_RGB, biSizeImage=w*h*4`；行 stride = `w*4`（天然 4 字节对齐）。**总字节数 = `40 + w*h*4`**。
- **两阶段契约**：
  - `out_addr == 0 || out_cap == 0` → 不写任何字节，返回**所需总字节数**（>0，供先问长度再分配）；
  - `out_cap < needed` → 返回 **`-2`**，不写入任何字节（buffer 与 canary 保持不变）；
  - `out_cap >= needed` → 写入并返回写入字节数（`== needed`）。
- 错误：`-1` 参数坏（空/零长/>64 MiB）；`-2` 输出缓冲不足；`-3` PNG 解码失败或像素数越界（>16384 边长 / >32M 像素）。
- **纯内存，永不触碰剪贴板**；可在任何线程/测试中调用。

### 3.2 `tb_clip_img_write_dib`

> **警告：此函数会覆盖用户系统剪贴板。** 只能由宿主在用户**显式点击「复制 / 复制图片」**（或编辑器 Ctrl+C 类动作）时调用；**自动测试/探针严禁调用**。
> 实现：`OpenClipboard(NULL)`（短重试）→ `EmptyClipboard()` → `GlobalAlloc(GMEM_MOVEABLE, dib_len)` + 复制 → `SetClipboardData(CF_DIB, h)` → `CloseClipboard()`；任一步失败释放 HGLOBAL 并关闭剪贴板。
> 返回 `1` 成功；`-1` 参数坏；`-2` OpenClipboard 失败；`-3` EmptyClipboard 失败；`-4` 分配失败；`-5` SetClipboardData 失败。

### 3.3 FFI bridge（逐字，`src/clip_image_bridge.blood`）

```blood
namespace tidebar.bridge_clip_image

extern service Native {
    fn clip_png_to_dib(png_addr: u64, png_len: u64, out_addr: u64, out_cap: u64) -> i64 = "tb_clip_img_png_to_dib";
    fn clip_write_dib(dib_addr: u64, dib_len: u64) -> i32 = "tb_clip_img_write_dib";
}
```

---

## 4. `src/panel_shot_history.blood` — 截图历史面板（`panel_id = 20`，`cmd = 509`）

### 4.1 完整公开 API（逐字）

```blood
pub const W: f32 = 520.0
pub const H: f32 = 460.0
pub const PAD: f32 = 20.0
pub const INNER_W: f32 = W - PAD * 2.0

pub const ID_NONE: i32 = -1
pub const ID_ROW_BASE: i32 = 200
pub const ID_COPY: i32 = 300
pub const ID_SAVE_AS: i32 = 301
pub const ID_OPEN: i32 = 302
pub const ID_DELETE: i32 = 303
pub const ID_CLEAR: i32 = 304
pub const ID_CLOSE: i32 = 310
pub const ID_CONFIRM_YES: i32 = 330
pub const ID_CONFIRM_NO: i32 = 331

pub const ACT_NONE: i32 = 0
pub const ACT_COPY: i32 = 1
pub const ACT_COPY_OK: i32 = 2
pub const ACT_SAVE_AS: i32 = 3
pub const ACT_OPEN: i32 = 4
pub const ACT_DELETE_INDEX: i32 = 5
pub const ACT_DELETE_REQUEST: i32 = 6
pub const ACT_DELETE_DISK_CONFIRM: i32 = 7
pub const ACT_CLEAR_REQUEST: i32 = 8
pub const ACT_CLEAR_CONFIRM: i32 = 9
pub const ACT_CLOSE: i32 = 10

// 几何常量（draw / hit 共用，均有单测锁定）
pub const HEAD_Y: f32 = 14.0
pub const HEAD_H: f32 = 32.0
pub const TITLE_X: f32 = 22.0
pub const TITLE_W: f32 = 96.0
pub const COUNT_X: f32 = 126.0
pub const COUNT_W: f32 = 254.0
pub const CLEAR_X: f32 = 390.0
pub const CLEAR_Y: f32 = 15.0
pub const CLEAR_W: f32 = 72.0
pub const CLEAR_H: f32 = 28.0
pub const CLOSE_X: f32 = 472.0
pub const CLOSE_Y: f32 = 15.0
pub const CLOSE_W: f32 = 28.0
pub const CLOSE_H: f32 = 28.0
pub const LIST_X: f32 = 20.0
pub const LIST_Y: f32 = 62.0
pub const LIST_W: f32 = 480.0
pub const ROWS: i32 = 4
pub const ROW_H: f32 = 72.0
pub const ROW_GAP: f32 = 8.0
pub const ROW_PITCH: f32 = 80.0
pub const LIST_H: f32 = 312.0
pub const LIST_BOTTOM: f32 = 374.0
pub const THUMB_X_OFF: f32 = 10.0
pub const THUMB_W: f32 = 96.0
pub const THUMB_H: f32 = 54.0
pub const THUMB_Y_OFF: f32 = 9.0
pub const TEXT_X_OFF: f32 = 120.0
pub const TITLE_Y_OFF: f32 = 14.0
pub const TITLE_H: f32 = 20.0
pub const META_Y_OFF: f32 = 40.0
pub const META_H: f32 = 18.0
pub const COPIED_W: f32 = 50.0
pub const COPIED_H: f32 = 20.0
pub const DIVIDER_Y: f32 = 384.0
pub const BTN_Y: f32 = 394.0
pub const BTN_H: f32 = 36.0
pub const BTN_GAP: f32 = 8.0
pub const BTN_COUNT: i32 = 4
pub const BTN_W: f32 = (INNER_W - BTN_GAP * 3.0) / 4.0
pub const HINT_Y: f32 = 437.0
pub const HINT_H: f32 = 16.0
pub const HINT_DEFAULT: str = "滚轮浏览 · 选中后复制/另存 · 删除默认仅移出索引"
pub const DLG_W: f32 = 340.0
pub const DLG_H: f32 = 148.0
pub const DLG_X: f32 = 90.0
pub const DLG_Y: f32 = 156.0
pub const DLG_BTN_W: f32 = 136.0
pub const DLG_BTN_H: f32 = 34.0
pub const DLG_BTN_Y: f32 = 246.0
pub const DLG_NO_X: f32 = 118.0
pub const DLG_YES_X: f32 = 266.0
pub const SIZE_TITLE: f32 = 17.5
pub const SIZE_COUNT: f32 = 11.0
pub const SIZE_CLEAR: f32 = 11.5
pub const SIZE_CLOSE: f32 = 15.0
pub const SIZE_ROW_TITLE: f32 = 12.5
pub const SIZE_META: f32 = 10.5
pub const SIZE_BTN: f32 = 11.5
pub const SIZE_HINT: f32 = 10.0
pub const SIZE_EMPTY: f32 = 12.5
pub const SIZE_EMPTY_SUB: f32 = 10.5
pub const SIZE_DIALOG_TITLE: f32 = 14.5
pub const SIZE_BODY: f32 = 10.5

pub struct Rect { x: f32, y: f32, w: f32, h: f32 }

pub struct HistEntryLite {
    id: i32
    path: str
    w: i32
    h: i32
    ts: i64 // unix 秒（shot_history saved_min * 60）
}

pub struct HistUi {
    sel: i32          // 选中行下标（空列表 -1）
    scroll: i32       // 首个可见行下标
    items: Vec<HistEntryLite> // 新 -> 旧
    confirm_clear: bool
    confirm_del: bool
    pending_id: i32   // 待确认删磁盘文件的条目 id（0 = 无）
    delete_disk: bool // 用户显式开启后才允许模型请求删磁盘文件；默认 false
    hover: i32
    last_id: i32      // 最近一次行动作/选中的条目 id
    copied_id: i32    // 刚复制成功的条目 id（显示“已复制”徽标；0 = 无）
}

pub fn new() -> HistUi
pub fn entry_new(id: i32, path: str, w: i32, h: i32, ts: i64) -> HistEntryLite
pub fn entry_from_shot(e: tidebar.shot_history.ShotEntry) -> HistEntryLite
pub fn from_shot_history(h: tidebar.shot_history.Hist) -> Vec<HistEntryLite>
pub fn with_items(items: Vec<HistEntryLite>) -> HistUi
pub fn count(st: HistUi) -> i32
pub fn index_of(st: HistUi, id: i32) -> i32
pub fn selected_id(st: HistUi) -> i32
pub fn in_modal(st: HistUi) -> bool
pub fn set_items(mut st: HistUi, items: Vec<HistEntryLite>)
pub fn remove_id(mut st: HistUi, id: i32) -> bool
pub fn scroll_by(mut st: HistUi, delta: i32)
pub fn visible_rows(st: HistUi) -> i32
pub fn format_ts(ts: i64) -> str
pub fn file_name(path: str) -> str
pub fn count_label(n: i32) -> str
pub fn size_meta(w: i32, h: i32, ts: i64) -> str
pub fn rect(x: f32, y: f32, w: f32, h: f32) -> Rect
pub fn inside(r: Rect, x: f32, y: f32) -> bool
pub fn nav_rect(id: i32) -> Rect
pub fn title_rect() -> Rect
pub fn count_rect() -> Rect
pub fn row_rect(slot: i32) -> Rect
pub fn thumb_rect(slot: i32) -> Rect
pub fn divider_rect() -> Rect
pub fn btn_rect(i: i32) -> Rect
pub fn btn_id(i: i32) -> i32
pub fn btn_label(i: i32) -> str
pub fn hint_rect() -> Rect
pub fn dlg_rect() -> Rect
pub fn confirm_no_rect() -> Rect
pub fn confirm_yes_rect() -> Rect
pub fn hit(x: f32, y: f32, n: i32, scroll: i32) -> i32
pub fn hit_dialog(x: f32, y: f32) -> i32
pub fn hit_panel(x: f32, y: f32, st: HistUi) -> i32
pub fn click(mut st: HistUi, id: i32) -> i32
pub fn notify_copied(mut st: HistUi, id: i32) -> i32
pub fn with_alpha(argb: u32, alpha: i32) -> u32
pub fn card_bg(p: tidebar.palette.Palette) -> u32
pub fn card_hover_bg(p: tidebar.palette.Palette) -> u32
pub fn raised_bg(p: tidebar.palette.Palette) -> u32
pub fn line_bg(p: tidebar.palette.Palette) -> u32
pub fn dialog_bg(p: tidebar.palette.Palette) -> u32
pub fn draw(px: f32, py: f32, p: tidebar.palette.Palette, st: HistUi, thumbs_note: str)
    needs { tidebar.bridge.Win, std.mem.Arena }
```

### 4.2 行为契约

- **数据映射**：`from_shot_history(shot_history.Hist)` 保持“新→旧”顺序，`ts = saved_min * 60`；`entry_from_shot` 单条映射；`set_items` 重新载入并修复 `sel/scroll`、清理失效的 `copied_id/pending_id`、空列表自动关闭确认弹层。`format_ts` 为 **UTC** `MM-DD HH:MM`（与 `screenshot.filename_for` 同款 civil 算法，单测锁定 `1798466712 -> "12-28 14:05"`）。
- **hit / hit_panel**：`hit(x,y,n,scroll)` 纯函数：表头 `ID_CLEAR`/`ID_CLOSE`、可见行槽 `ID_ROW_BASE+slot`（仅当 `scroll+slot < n`）、底部四按钮 `ID_COPY/ID_SAVE_AS/ID_OPEN/ID_DELETE`；行槽是**槽位**不是下标，宿主用 `click` 按 `scroll` 还原。`hit_dialog` 只命中弹层两按钮。**宿主统一用 `hit_panel(x, y, st)`**：弹层打开时自动只走 `hit_dialog`，否则委派 `hit(x,y,st.items.len(),st.scroll)`。
- **click 动作表**（入参 id 来自 `hit_panel`；`st` 原地变更；`last_id` 为受影响条目 id）：

| 场景 | 返回 | 模型变化 |
|---|---|---|
| 空列表 / 未知 id | `ACT_NONE` | 无 |
| 行槽点击（有效） | `ACT_NONE` | `sel = scroll+slot`；`last_id = 该行 id`；换行清 `copied_id`（重复点当前行保留徽标） |
| `ID_COPY` / `ID_SAVE_AS` / `ID_OPEN` | `ACT_COPY` / `ACT_SAVE_AS` / `ACT_OPEN` | `last_id = 选中行 id`（无选中则 `ACT_NONE`） |
| `ID_DELETE`（默认 `delete_disk=false`） | `ACT_DELETE_INDEX` | 仅把该行从 `items` 移除并修复 `sel/scroll`；**磁盘文件不动** |
| `ID_DELETE`（`delete_disk=true`） | `ACT_DELETE_REQUEST` | `confirm_del=true, pending_id=选中 id`；行仍在 |
| `ID_CLEAR`（有行） | `ACT_CLEAR_REQUEST` | `confirm_clear=true` |
| `ID_CLEAR`（空列表） | `ACT_NONE` | 无 |
| 弹层+`ID_CONFIRM_YES`（清空） | `ACT_CLEAR_CONFIRM` | `items.clear()`，关闭弹层，`sel=-1, scroll=0, copied_id=0`；`delete_disk` 保留给宿主读取 |
| 弹层+`ID_CONFIRM_YES`（删磁盘） | `ACT_DELETE_DISK_CONFIRM` | 移除该行并修复；`last_id=被删 id`（pending 行已消失则 `ACT_NONE`） |
| 弹层+`ID_CONFIRM_NO` 或 `ID_CLOSE` | `ACT_NONE` | 关闭弹层（取消），数据不动；**弹层打开期间其它 id 一律忽略**（`ID_CLOSE` 不关闭面板） |
| `ID_CLOSE`（非弹层） | `ACT_CLOSE` | 无 |

- **`notify_copied(mut st, id) -> i32`**：宿主剪贴板写入成功后调用；命中列表 → `copied_id = id, last_id = id`，返回 `ACT_COPY_OK`（该行右侧显示“已复制”徽标）；id 不在列表 → `ACT_NONE`。
- **删除/清空安全模型（PRD E-04“历史”+ 默认可逆）**：
  - 默认 `delete_disk = false`：删除只移出索引（对应 `tidebar.shot_history.remove()` 的既有安全语义，磁盘 PNG 不动）；清空确认后宿主只清索引（`shot_history` 索引清空、内存环清空，文件保留）。
  - 只有宿主在用户显式打开“同时删除磁盘文件”偏好后才设 `st.delete_disk = true`：单条删除变为两段确认（`ACT_DELETE_REQUEST` → 确认 → `ACT_DELETE_DISK_CONFIRM`），宿主收到后才 `std.sys.Fs.remove(path)` + 移索引；清空收到 `ACT_CLEAR_CONFIRM` 后读 `st.delete_disk` 决定是否连同删除 PNG。任何情况下模型本身不碰磁盘。
- **draw**：`thumbs_note` 非空时覆盖底部提示行（否则用 `HINT_DEFAULT`）。缩略图是精致占位（圆角 accent 底 + 太阳/山形几何块）；**真实缩略图挂点**：宿主在 `draw()` 之前对每个可见槽位 `s = 0..visible_rows-1`，用 `tidebar.panel_shot_history.thumb_rect(s)` 得到面板局部 DIP 矩形（加面板原点），通过现有 `tidebar.bridge_img.image_bgra(ptr, w, h, x, y, dw, dh)` 或 `draw_img_bridge` 把缓存缩略图（BGRA）画进去即可覆盖占位（占位底色同区域，未加载时也美观）；行文字/徽标/选中环不受影响。
- **视觉**：沿用 `panel_calendar` 的表面配方（`card_bg`/`raised_bg`/`line_bg`、palette 的 `accent/text/dim/faint/on_accent`），选中行抬升底 + accent 描边 + 左侧 accent 条；弹层全屏压暗 + 340×148 圆角卡片（深 `#232329` / 浅 `#F7F7FA`）。

---

## 5. `src/main.blood` 接线指导（可直接粘贴/照改）

> 所有片段只需在集成批次落进 `main.blood`，本 worker 未改 `main.blood`。
> **注意现有命名**：当前 `main.blood:1597` 的 `sh_hist` 是**内存环** `tidebar.screenshot.History`（只有 `path` + `time`，无尺寸，`history_push` 在 line 3106 保存 PNG 后调用）；持久化的 `tidebar.shot_history.Hist`（带 `w/h/saved_min/tag`，跨重启 JSON 索引）当前尚未接线，下文用 **`sh_idx`** 指代它（由集成 worker 在启动时 `from_json` 读入、保存后 `push` 并 `to_json` 写回）。若集成批次决定暂不接 `shot_history`，可直接用现有 `sh_hist` 手工映射：`entry_new(id, path, 0, 0, time)`（`size_meta` 会显示 `0 × 0`，能工作但尺寸缺失）。

### 5.1 新增状态变量（与 `cl_hist` / `nt_scroll` 等同区）

```blood
// E-04/W4: screenshot history panel (logical panel_id 20, menu cmd 509)
let sh_hist_ui = tidebar.panel_shot_history.new()
// 持久化索引（若集成批次尚未接线，可先保留现有 sh_hist 内存环）
let sh_idx: tidebar.shot_history.Hist = tidebar.shot_history.hist_new(tidebar.shot_history.MAX_KEEP_DEFAULT)
```

### 5.2 打开面板（菜单 cmd 509 或中央胶囊 History 入口 处）

```blood
sh_hist_ui = tidebar.panel_shot_history.with_items(
    tidebar.panel_shot_history.from_shot_history(sh_idx))
// 若只用内存环 sh_hist：把 history_path(i)/history_time(i) 映射成 Vec<HistEntryLite> 再 with_items。
sh_hist_ui.delete_disk = false // 默认安全：删除仅移出索引；仅在用户设置开启“同时删除磁盘文件”时置 true
sh_hist_ui.hover = tidebar.panel_shot_history.ID_NONE
panel_id = 20
panel_w = tidebar.panel_shot_history.W
panel_h = tidebar.panel_shot_history.H
repaint = true
```

### 5.3 事件分派（放在 `else if panel_id == ...` 链里，紧邻其它弹窗面板）

```blood
} else if panel_id == 20 {
    if ev.kind == 3 && in_panel {
        // hover (optional)
        let hv = tidebar.panel_shot_history.hit_panel(ev.x - pf_ev.rect.x, ev.y - pf_ev.rect.y, sh_hist_ui)
        if hv != sh_hist_ui.hover { sh_hist_ui.hover = hv; repaint = true }
    } else if ev.kind == 5 && in_panel {
        tidebar.panel_shot_history.scroll_by(mut sh_hist_ui, if ev.wheel < 0 { 1 } else { -1 })
        repaint = true
    } else if ev.kind == 1 && in_panel {
        let hid = tidebar.panel_shot_history.hit_panel(ev.x - pf_ev.rect.x, ev.y - pf_ev.rect.y, sh_hist_ui)
        let act = tidebar.panel_shot_history.click(mut sh_hist_ui, hid)
        if act == tidebar.panel_shot_history.ACT_CLOSE {
            panel_id = 0
        } else if act == tidebar.panel_shot_history.ACT_COPY {
            // 显式用户点击：把该条目 PNG 拷到剪贴板。先按 5.5 的步骤取 PNG 字节 → clip_png_to_dib → clip_write_dib；
            // 写入成功后：
            // let _ = tidebar.panel_shot_history.notify_copied(mut sh_hist_ui, sh_hist_ui.last_id)
            // 并可触发胶囊“已复制”提示。
        } else if act == tidebar.panel_shot_history.ACT_SAVE_AS {
            // 打开另存为对话框；默认名取该条目文件名（或新唯一名），见 §5.4
        } else if act == tidebar.panel_shot_history.ACT_OPEN {
            // 用系统默认图片查看器打开该条目 PNG（ShellExecuteW "open" / 现有启动封装），仅用户点击触发
        } else if act == tidebar.panel_shot_history.ACT_DELETE_INDEX {
            let _ = tidebar.shot_history.remove(mut sh_idx, sh_hist_ui.last_id)
            // 同时从内存环移除或整环重建（screenshot.History 无按 id 删除 API）；磁盘 PNG 保留
            sh_hist_ui = tidebar.panel_shot_history.with_items(
                tidebar.panel_shot_history.from_shot_history(sh_idx))
        } else if act == tidebar.panel_shot_history.ACT_DELETE_DISK_CONFIRM {
            let del_id = sh_hist_ui.last_id
            // 用户已二次确认：按 id 找回 path → std.sys.Fs.remove(path) ?? () → 再移索引
            let _ = tidebar.shot_history.remove(mut sh_idx, del_id)
            sh_hist_ui = tidebar.panel_shot_history.with_items(
                tidebar.panel_shot_history.from_shot_history(sh_idx))
        } else if act == tidebar.panel_shot_history.ACT_CLEAR_CONFIRM {
            let del_files = sh_hist_ui.delete_disk
            if del_files {
                // 对清空前的每个 path 调 std.sys.Fs.remove(path) ?? ()（仅 delete_disk=true 时）
            }
            sh_idx = tidebar.shot_history.hist_new(tidebar.shot_history.MAX_KEEP_DEFAULT)
            // 将清空后的索引写回 shot-history.json（沿用现有持久化调用）；并 sh_hist = screenshot.history_new()
        }
        repaint = true
    }
}
```

> 说明：`ACT_DELETE_INDEX` / `ACT_DELETE_DISK_CONFIRM` 时模型已把行移除；上面用 `from_shot_history(sh_idx)` 重建会丢 `sel`（复位 0），若要保持选区请用 `tidebar.panel_shot_history.remove_id(mut sh_hist_ui, id)` 保持同步（模型已删则返回 false 但仍可用 `set_items`）。`sh_hist_ui.last_id` 在 `click` 返回时即已写入。

**保存新截图时的索引补齐（现有 line ~3100 的 `history_push` 之后）**：

```blood
// 现有: tidebar.bridge_shot.Native.save_png(...) != 0 后
//   tidebar.screenshot.history_push(mut sh_hist, full, now_u)
// 新增（若接持久化索引）：
let _ = tidebar.shot_history.push(mut sh_idx, full, sh_src.w, sh_src.h,
                                   (now_u / 60).to_i32(), "region")
//   -> 随后 to_json(sh_idx) 写 %APPDATA%\Tidebar\shot-history.json
```
注意现有 `filename_for(now_u)` 精确到秒，同秒两次截图会同名：`tb_shot_save_png` 会覆盖；而 `tb_shot_burnx_png` 遇同名会返回 `-8`，集成时为标注/另存生成带毫秒或递增序号的唯一新名（例如 `Tidebar_YYYYMMDD_HHMMSS_<ms>.png` / `_anno.png`）。

### 5.4 绘制分派（与其它面板同处的 draw 分支）

```blood
} else if panel_id == 20 {
    tidebar.panel_shot_history.draw(pf_vis.rect.x, pf_vis.rect.y, p, sh_hist_ui, "")
}
```

### 5.5 新文件烧录 + 复制图片（宿主调用顺序）

**烧录（批注保存 / 新截图标注后保存）**：

```blood
// 1) 记录批注：doc = tidebar.shot_annotate_ext.new()
//    push_op / push_pen / undo / redo / clear（Ctrl+Z）；
// 2) 生成协议文本：let payload = tidebar.shot_annotate_ext.to_lines_v2(doc, 1.0)
// 3) 选一个全新文件名（绝不与 src / 已有文件重名）：
let dst = "<Pictures\\Tidebar>\\Tidebar_${stamp}_${seq}_anno.png"
let rc = tidebar.bridge_shot_burnx.Native.burnx_png(csrc_ptr, csrc_len, cdst_ptr, cdst_len, cpay_ptr, cpay_len)
// rc == 烧录条数（>=0）；-7 说明 dst 撞了 src；-8 说明目标已存在 → 换 seq 重试；-4 协议错误
// 4) 成功后才把新文件路径 push 进 shot_history.Hist 并写索引 / 重新 set_items。
```

**复制图片（仅用户点击 `ACT_COPY` / 编辑器“复制”）**：

```blood
// 1) 取该条目 PNG 字节（宿主提供二进制读取；Blood 侧现无统一 read_bytes 时，
//    建议集成时在同一 TU 增加一个只读小导出或沿用宿主已有的文件读取路径）；
// 2) let need = tidebar.bridge_clip_image.Native.clip_png_to_dib(p_ptr, p_len, 0, 0)
//    if need > 40 { 分配 need 字节缓冲; let n = clip_png_to_dib(p_ptr, p_len, buf_addr, need) }
// 3) if n == need { let ok = tidebar.bridge_clip_image.Native.clip_write_dib(buf_addr, n) }
//    ok == 1 → tidebar.panel_shot_history.notify_copied(mut sh_hist_ui, id)
```
**`clip_write_dib` 会在用户点击时清空并重写系统剪贴板——只能在显式用户动作分支里调用，启动/定时器/测试一律不得调用。**

---

## 6. 验证记录（全部零 GUI、零真实剪贴板写入、零覆盖原图）

| 项 | 命令 | 结果 |
|---|---|---|
| 批注扩展单测 | `blood test -k shot_annotate_ext` | `picked=16 executed=16 passed=16 failed=0` |
| 历史面板单测 | `blood test -k panel_shot_history` | `picked=19 executed=19 passed=19 failed=0` |
| 整仓检查 | `blood check` | `ok: check` |
| C++ 探针 | `D:/18225/Temp/shot-suite/probe.exe`（`cl /std:c++20 /O2 /EHsc /utf-8` 链接 `windowscodecs.lib gdi32.lib user32.lib ole32.lib`） | **PASS (63/63)**, exit 0；报告 `D:/18225/Temp/shot-suite/probe_report.txt` |

探针覆盖：合成 160×64 PNG（纯 bg + 124..152×4..28 高方差噪声块）→ 同路径(-7，含 `.\\` 归一化、大小写变体)/目标已存在(-8) 均不改任何字节 → 5 条 L/R/A/M/T（文字 `你好, 标注, 测试!` 带逗号中文、马赛克 28×24）烧录成功 rc=5、目标非空、真实文本像素 577/最右 x=101、红/绿/黄线像素命中、双翼命中、马赛克方差 5455.8 → 20.5（<0.4%）、8×8 块内一致、区域外 4702 像素 0 变化、src 字节始终一致、无 `.tmp.<pid>` 残留、CJK+空格路径成功；非法行/坏 hex/空文本/短 M 行均 -4 且不生成目标；空 data 返回 0 且不生成目标；`clip_png_to_dib` 问长度 41000、精确容量写入 41000、canary 0xAB 不变、`biSize=40/biWidth=160/biHeight=+64/biBitCount=32/biCompression=0/biSizeImage=40960`、bottom-up BGRA 像素与源一致、容量不足 -2 且缓冲+canary 原样、junk/截断 PNG -3、零长/空指针 -1。**探针从不调用 `tb_clip_img_write_dib`，不引用任何剪贴板 API**（源码可 grep 确认）。

---

## 7. PRD E-04 / X-05 覆盖与诚实边界

**模型/桥接已覆盖**：
- E-04 涂鸦标注：画笔/直线/矩形/箭头/马赛克/文字、颜色/线宽/字号、多步 undo/redo（含 `Ctrl+Z` 语义的整笔撤销）、新文件烧录不覆盖原图、文字含逗号中文、马赛克读取真实像素均均值化；
- E-04 截图历史：列表（四行窗口+滚动+选中+“已复制”徽标）、复制/另存/打开/删除/清空确认、默认保留语义（索引由现有 `shot_history` 管理，面板只映射）、默认“删索引不删盘”+ 显式 opt-in 的二次确认删盘；
- X-05 相关：PNG→标准 CF_DIB（40 字节头 + bottom-up BGRA）纯内存编码，以及显式用户动作的剪贴板写入函数（可支撑“一键复制/复制图片”）。

**仍需宿主原生支持 / 实机验证（本 worker 未做也禁止做）**：
1. `main.blood` 集成（§5）：面板挂 `panel_id=20` / cmd `509`、持久化索引 `sh_idx: tidebar.shot_history.Hist` 的启动读取/保存写回（当前 main.blood 只有内存环 `sh_hist: tidebar.screenshot.History`）、`burnx_png` 保存调用、`Pictures\Tidebar` 目录与唯一文件名生成、另存为对话框（`comdlg32` 已在 libs）、打开图片查看器；
2. 真实缩略图：需宿主读图/缓存并用 `draw_img_bridge` 覆盖 `thumb_rect(slot)`（当前为精致占位，见 §4.2）；PRD“胶囊 History 区”里的飞入胶囊动画（`shot_history.FlyAnim` 已有，历史面板为独立弹窗面板）；
3. 复制动作的 PNG 文件字节读取：Blood 侧目前无统一二进制读文件封装，集成时需补一条只读小通路（或由集成 worker 将 `clip_image` 另加 path 版薄封装——本文件不允许扩导出，故未加）；
4. 拖出（`DoDragDrop` PNG/CF_HDROP）、全屏遮罩/放大镜/标注实时预览（`panel_shot` + D2D 已有）不在本模块范围；
5. 剪贴板写入与另存为覆盖确认属系统副作用，必须由用户点击触发并另做 GUI 黑盒测试；本次仅用不触碰剪贴板的探针验证 DIB 编码。
