# S6b 状态 — 涂鸦标注烧录进 PNG（`win/shot_burn.cpp`）+ Stash 拖入导入助手

更新时间：2026-12-29 03:18（Worker：S6 / Claude Code，task `task_c42f689e893d`，dispatch `ctx_6c865fc5c068`）

## 状态：完成（已 commit，待 integrator 合入；未 push）

基线：已 `git merge main` 对齐 `a054aa8`（含 S6 的 3 个模块）；未 push、未 merge main。

### 交付文件
- **新建 `win/shot_burn.cpp`**（独立 C++20 TU，纯 C ABI `tb_shot_burn_png`）：
  WIC 解码 PNG → 32bpp BGRA 顶向下 DIB Section → GDI `ExtCreatePen(PS_GEOMETRIC|PS_ENDCAP_ROUND|PS_JOIN_ROUND)` + `MoveToEx/LineTo`（零长段 `Ellipse` 圆点）→ `GdiFlush` → alpha 全强制 255 → WIC `CreateBitmapFromMemory` + PNG 编码到 `<png>.tmp` → `MoveFileExW(REPLACE_EXISTING|WRITE_THROUGH)` 原子替换；失败清理 `.tmp`。只用 `windowscodecs/gdi32/ole32`，无 GDI+、无新库。
  错误码：`-1` 参数、`-2` 文件缺失/不可读、`-3` 解码、`-4` 文本格式、`-5` 编码/临时文件、`-6` 原子替换；空白文本返回 0 且不改文件。
- **新建 `src/shot_burn_bridge.blood`**（`tidebar.bridge_shot_burn.Native.burn_png(path_addr, path_len, data_addr, data_len) -> i32`）。
- **新建 `tools/verify-shot-burn.py`**（纯文件+像素探针，内嵌探针 main 用 `GetCommandLineW/CommandLineToArgvW` 取 UTF-16 → UTF-8 调 `tb_shot_burn_png`，MSVC cl 与 `win/shot_burn.cpp` 链接）。**实跑 PASS 25/25**（log：`docs/verify/m1/verify-shot-burn.log`，已 gitignore）。
- **修改 `src/shot_annotate.blood`**（保持已交付函数不变，只新增）：
  `fmt_f2(x)`（定点 2 位小数，无 `-0.00`）、`hex6(argb)`（低 24 位 6 位大写 hex）、`pack_for_png(d, origin_x, origin_y, scale) -> str`（每段一行 `x0,y0,x1,y1,width,RRGGBB\n`，坐标 `(x-origin)*scale`、宽度 `*scale`、颜色 `argb & 0xFFFFFF`；含活动笔画；空文档 `""`；`scale<=0` 回退 1.0）+ **5 条新测试**（共 16 条）。
- **修改 `src/stash.blood`**（自己的 S6 文件，只新增）：`stash_import_paths(mut s, paths_nl, now_min) -> i32`——把 `WM_DROPFILES`/文件列表（`\n` 分隔、容忍 `\r\n`/空行）逐条 `stash_kind_of_path` + `stash_add` 导入（去重刷新/60 上限/淘汰规则复用）；+ 1 条测试（共 8 条）。
- 共享：
  - `E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-S6B-SHOT-BURN.md`（坐标推导、数据格式、错误码、`package.blood` 1 行、`main()` 完整替换、`run_app needs`、`main.blood` 状态/两处重置/panel 6 事件分支整块（含保存后 `pack_for_png`+`burn_png`）/绘制整块（预览+HUD，`ann_k` 缩放与烧录线宽一致）/已接 S6 时的独立 save hunk、`stash_import_paths` 接线、探针结果、诚实限制）
  - `E:/CodingXM/Tidebar/.collab/prd-wave/status/s6b-shot-burn.md`（本文件）

### 验证结果
- `python tools/verify-shot-burn.py` → **PASS 25/25**：红线中心 `(50,10)`=(255,0,0,255)、绿框四边+角 (0,200,0,255)、框内 `(50,50)` 与远角 `(115,85)`/`(2,2)` 保持 (30,40,50)、`(50,14)` 背景（线宽有界）、返回段数 5、连续二次烧录 5、CJK+空格文件名蓝线、零长段白点、空数据 0 且字节不变、缺失路径 `-2` 且无 `.tmp`、坏颜色 `-4` 且 PNG 字节不变无 `.tmp`、无残留 `.tmp`。
- `blood check` → ok
- `blood test -k stash` → **15/15**（stash 8 + panel_stash 7）
- `blood test -k shot_annotate` → **16/16**（首次 15/16：`fmt_f2(999999.0)` 超出 f32 百分位精确范围，测试值改为 99999.0/16384.0 后全绿；f32 百分位精确到 167772 px，远超 16384 抓屏上限）
- 仓库外临时副本 `D:/18225/Temp/s6b-check`（复制 src/win/package.blood/tools 后应用 §2-§4 全补丁）：`blood check` → **ok: check**

### 提交与清理
- commit：`677d411` on `TryWorld2026/s6-stash-shot`（基线 `a054aa8`；只含 5 个文件：新增 `win/shot_burn.cpp`、`src/shot_burn_bridge.blood`、`tools/verify-shot-burn.py`；修改 `src/shot_annotate.blood`、`src/stash.blood`）
- 临时验证副本 `D:/18225/Temp/s6b-check` 已清理（patch 脚本 `D:/18225/Temp/s6b_apply_patch.py` 保留在 Temp 供复核）
- 未运行全量 `blood test` / `blood build` / 任何 GUI verify。

### 走查提醒（写进契约）
- 当前 `main.blood` 尚未接入 S6 涂鸦（只有原框选/保存），所以 S6b 契约 §4 给的是「涂鸦接入 + 烧录」完整补丁；若 integrator 先贴了 S6 契约 §2，只需用 §4.4 的 save hunk + §4.5 的 `ann_k` 缩放版预览。
- 坐标：`px_png = (x_capture - (sh_src.x - ox)) * 1.0`（`sh_src` 已在 `region_of`/`pick` 夹到抓屏范围，`tb_shot_save_png` 1:1 裁剪物理像素，故 scale=1.0）。
- GDI 笔画无抗锯齿（硬边），形状为圆头圆角胶囊；输出 PNG 为 32bpp RGBA alpha 全 255（与 `tb_shot_save_png` 一致）。
- 未在完整 `blood build` 下构建 `win/shot_burn.cpp`（仅 MSVC 探针编译链接验证 + 临时副本 `blood check`）；未做任何 GUI 验证。
