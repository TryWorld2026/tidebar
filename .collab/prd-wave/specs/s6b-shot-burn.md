这是你（S6 Stash/涂鸦 worker）的后续任务（同一工作树 `C:/Users/18225/orca/workspaces/Tidebar/s6-stash-shot`）。你的 S6 已合入 main。先 `git status` 确认干净，执行 `git merge main` 对齐最新 main（快进/干净合并）。

# S6b：把涂鸦标注真正烧录进保存的 PNG（独立新 TU `win/shot_burn.cpp`），并给 Stash 提供简单文件拖入导入助手
状态文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/status/s6b-shot-burn.md`
契约文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-S6B-SHOT-BURN.md`

## 严格文件边界（只允许这些新文件/你自己的文件；不改 `win/screenshot.cpp`、`main.blood`、`package.blood`）
- 新建 `win/shot_burn.cpp`（独立 C++20 TU，纯 C ABI 导出；使用 Windows Imaging Component `IWICImagingFactory`（`windowscodecs` 已在 `package.blood` `libs`）读 PNG → DIB/GDI 画笔画 → WIC 写回 PNG，或直接用 GDI+ `GdiplusStartup`? **别用 GDI+**（`gdiplus` 库不在 libs 里），用 WIC + GDI `CreatePen`/`MoveToEx`/`LineTo`/`Rectangle`（`gdi32` 已在 libs）100% 不用新库）
- 新建 `src/shot_burn_bridge.blood`（namespace `tidebar.bridge_shot_burn`，声明 `Native` 服务）
- 新建 `tools/verify-shot-burn.py`（独立探针验证：生成已知底图 PNG → 调烧录 → Python PIL 读回像素断言位置颜色准确 → 非目标区域像素不变）
- 可修改你自己的 `src/shot_annotate.blood`（如需要补一个与 C++ 入参完全匹配的打包函数/测试，**保持已交付函数不变**）
共享：`CONTRACT-S6B-SHOT-BURN.md`、`status/s6b-shot-burn.md`（绝对路径写主工作树共享目录）。

## 坐标与打包格式（必须与你 `shot_annotate` 现有的 `pack_segs` / `segments` 对齐）
先读你自己的 `src/shot_annotate.blood` 的 `segments`/`pack_segs`/`HUD` 坐标语义，并在契约写清楚 **C++ 接受的坐标空间是「截屏位图像素坐标」（PNG 像素坐标）还是屏幕虚拟坐标**：
- 最稳：**C++ 入参全部使用 PNG 图像内像素坐标**（相对 PNG 左上角 `(0,0)`）。宿主在保存截图后调用时，把 overlay 上的标注坐标减去选区/图像原点后缩放到位图像素，再传给 `pack_burn_lines`；你在 `shot_annotate.blood` 里提供一个纯函数 `pub fn pack_for_png(d: Doc, origin_x: f32, origin_y: f32, scale: f32) -> str`（把每条线段的 `(ax, ay, bx, by, width)` 转换 `(ax-origin_x)*scale` 等并打包成简单文本行：`x0,y0,x1,y1,width,color_rgb_int\n`，颜色 `color` 用 ARGB/0xRRGGBB 写清具体解析），≥ 4 条新测试验证打包数值与原点换算。C++ 解析该 UTF-8 文本逐行 `sscanf`/手工解析整数浮点数（纯 C `strtof`/`strtol` 不用 `<sstream>` 避免 locale 库负担！）。
- C++ 入参路径用 `(path_addr: u64, path_len: u64)`（UTF-8 转 UTF-16 用 `MultiByteToWideChar`），笔画数据用 `(data_addr: u64, data_len: u64)`（UTF-8 字节直接按文本读）；导出 `int32_t tb_shot_burn_png(uint64_t path_addr, uint64_t path_len, uint64_t data_addr, uint64_t data_len)`：返回烧录的笔画线段数（成功 ≥ 0；文件不存在/解码失败返回负错误码）。在 bridge 里声明为 `fn burn_png(path_addr: u64, path_len: u64, data_addr: u64, data_len: u64) -> i32`。
- WIC 解码细节：读 PNG → `IWICBitmapDecoder` → `GetFrame(0)` → `Convert(WICPixelFormat32bppBGRA)`（或 `GUID_WICPixelFormat32bppPBGRA` 注意 GDI 不预乘会轻微偏色，用 **`WICPixelFormat32bppBGRA`** 非预乘配 `CreateDIBSection` 最干净）→ 创建 32bpp DIB Section `HBITMAP` → `SelectObject` 到内存 DC → 按线段创建 `CreatePen(PS_SOLID, max(1, round(width)), RGB(r,g,b))`（圆头几何：`ExtCreatePen` with `PS_SOLID | PS_GEOMETRIC | PS_ENDCAP_ROUND | PS_JOIN_ROUND` 画圆角笔头更好看！）画每条线段 `MoveToEx`+`LineTo`（或矩形 4 条线段自然闭合）→ `GdiFlush()` → 把 DIB 的 32bpp BGRA 字节重新包成 `IWICBitmap`（`CreateBitmapFromMemory` 注意 stride = w*4）→ WIC PNG Encoder 写回原文件（先写到同目录临时文件 `<png>.tmp` 再 `MoveFileExW` 替换原 PNG，防止写坏半张图！原子替换安全）。
- COM 初始化：`CoInitializeEx(nullptr, COINIT_MULTITHREADED)`（`S_OK`/`S_FALSE` 需要 `CoUninitialize`，`RPC_E_CHANGED_MODE` 沿用现有 apartment 不 uninit——标准处理）。

## 探针验证 `tools/verify-shot-burn.py`（纯文件像素测试，无 GUI）
1. Python 用 PIL 在临时目录生成一张 `120×90` 纯背景色 `(30, 40, 50)` 的测试 PNG；
2. 编译探针 exe（C++ main 接收命令行 `burn <png路径> <数据文件路径>`，内部读参数文件调 `tb_shot_burn_png`，不在 main 里写死中文乱码——所有路径/参数文件 UTF-8）；
3. 用 Python 生成一份笔画数据文件（用与你 `pack_for_png` 完全一致的格式，比如画一条从 `(10,10)` 到 `(100,10)` 宽 6 的红色线 `(r=255,g=0,b=0)`，和矩形框 `(20,30)-(80,70)` 宽 3 的绿色线 `(0,200,0)`）；
4. 运行探针烧录，PIL 读回 PNG 断言：①目标线段中心像素 `(50,10)` 变红（R>220,G<40,B<40）；②绿框边像素 `(20,50)` 变绿；③远角像素 `(115,85)` 仍是原背景色 `(30,40,50)` 未被污染；④探针返回值 == 传入线段数；⑤连续对同一 PNG 烧录失败路径（不存在路径）返回负码且不产生 `.tmp` 残留。
跑通后把探针 stdout 和 PASS 数写进报告（本探针纯文件操作，可安全运行）。

## 契约（给 integrator 的接线片段）
写精确可粘贴片段：
1. `package.blood` `c_sources` 加 `"win/shot_burn.cpp"`（libs 已含 `windowscodecs`/`gdi32`/`ole32` 无需新增）。
2. `main()` `provide` 加 `tidebar.bridge_shot_burn.Native` 的完整替换 `main()` 文本 + `run_app` `needs` 同步。
3. 在 `main.blood` 截图保存成功的位置（grep `save_png` 或 `panel_shot` 保存分支读代码找到准确的保存调用点与文件路径变量）：保存成功后若涂鸦非空（`shot_annotate` 的笔画数 >0）则调用 `bridge_shot_burn.Native.burn_png`（传 PNG 路径 CStr 的 ptr/len + `pack_for_png` 转换后的坐标数据——写清楚坐标系换算：截图遮罩里你涂鸦画在屏幕上的坐标如何换算成保存 PNG 的坐标，读 `src/screenshot.blood` 的 `selection`/`sel_window` 保存裁剪区域逻辑确保公式正确：`px_png = (x_screen_sel - sel_x_virtual) * (saved_w / sel_w_virtual)` 或 1:1 像素比，按代码真实逻辑推导并写注释，配合你的 `pack_for_png` 参数实现）。
4. 把上面这段完整 `main.blood` 补丁应用在仓库外临时副本跑一次 `blood check` 确认通过（`blood build` 可选，若当前 CPU 静默窗口就跳过 build 因为探针已编译链接验证 `shot_burn.cpp` 所有符号）。
- commit 你的文件，worker_done 简明回报（探针像素断言结果、契约片段）。目标 35 分钟。
