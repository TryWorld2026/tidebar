# CONTRACT — Wave 3 VIS-START：Start 真实图标 + 开始菜单精修（owner: claude / Claude Code）

> 子工作树：`vis-start`（分支 `TryWorld2026/vis-start`，基于 `main@80905e3`）。任务源：`specs/vis-start.md`。
> 仓库内改动（已提交）：`win/launcher.cpp`、`win/content.cpp`、`src/launcher_bridge.blood`、`src/panel_start.blood`。
> 共享路径：本契约 + `status/vis-start.md`。
> **集成必读：需要 integrator 在 `src/main.blood` 加 1 行 `needs`（见 §6，不可省略，否则 `blood check` 拒绝）。**

## 1. 目标与结果

- 消灭开始菜单应用行上的「紫色字母方块假图标」：应用行现在画 **真实 exe / .lnk 图标**（`tidebar.bridge_launcher.Native.icon(ai, sx+26, cy, 26)`，经 `tb_l_icon` → `tb_l_hicon` → Shell 提取 + D2D 位图缓存）；仅当 C++ 返回 0（无图标/越界/离 surface）时画柔和的 accent 淡底字母 fallback。
- 开始菜单面板重写为 Smooth 级干净玻璃视觉：glass well 搜索框 + 矢量放大镜 + 细 accent 光标、section 标题、40 DIP 行高、柔和 raised/淡 accent 选中药丸 + 1px 淡线（去掉亮紫描边外框）、特殊结果矢量/符号图标、右侧类型小字、键帽页脚、空态。
- 主题色完全采用 `docs/QUALITY-TOKENS.md` 的 `card` / `track` / `line` / `raised` token（见 §5）。

## 2. C++ 新增导出（`extern "C" __declspec(dllexport)`）

### `win/launcher.cpp`（只追加；现有 `tb_launch_*` 语义未改）

| 符号 | 签名 | 说明 |
| --- | --- | --- |
| `tb_launch_gen` | `int32_t tb_launch_gen(void)` | 扫描代数：每次 `tb_launch_scan` 入口自增（含失败路径）。供 content.cpp 判断是否丢弃旧图标缓存。 |
| `tb_l_hicon` | `int64_t tb_l_hicon(int32_t index)` | 返回 launcher 条目 `index` 的 `HICON` 地址（`reinterpret_cast<intptr_t>`）；越界/提取失败返回 `0`。 |

图标提取与缓存：
- 缓存：`std::vector<AppIconSlot> g_appIcons` 与 `g_apps` 等长（`struct AppIconSlot { HICON hicon; bool tried; }`）。**懒提取**：首次 `tb_l_hicon(index)` 时提取并缓存；`tried=true` 也记录失败，避免每帧重复 Shell 调用。每帧只对可见 8 行调用，首帧最多 ~8 次 `SHGetFileInfoW`（通常几十 ms），之后命中缓存。
- 生命周期：`scan_apps()` 开头 `clear_app_icons()`（`DestroyIcon`）并 `++g_appGen`，结尾 `g_appIcons.resize(g_apps.size())`；`tb_launch_scan` 的 `catch` 路径同样 `clear_app_icons()`。**HICON 归 launcher.cpp 所有**，content.cpp 只借用、不 Destroy。
- 提取顺序（`extract_app_icon`）：解析出的目标 `exe`（与 lnk 不同时）→ `lnk` 本身（覆盖 UWP/advertised 快捷方式与带嵌入图标位置的 .lnk）→ 仅 exe 时再试 exe。每条路径 `shell_icon_from_path`：
  1. `SHGetFileInfoW(path, 0, &sfi, sizeof(sfi), SHGFI_SYSICONINDEX)` + `SHGetImageList(SHIL_EXTRALARGE, __uuidof(IImageList), ...)` → `IImageList::GetIcon(sfi.iIcon, ILD_TRANSPARENT, &hicon)`：取 **48 px** 图标，26 DIP 行在 125–175% DPI 下仍清晰；
  2. 回退 `SHGetFileInfoW(..., SHGFI_ICON | SHGFI_LARGEICON)`（32 px）；
  3. 回退 `ExtractIconExW(path, 0, &large, nullptr, 1)`。
  所有返回的 HICON 均为调用方所有（`DestroyIcon`），由 `clear_app_icons()` 统一释放。
- COM：`tb_l_hicon` 内每次首次提取用 `CoGuard`（STA；若线程已是 STA 返回 `S_FALSE` 安全配对，若 MTA 则不改状态）。`SHGetImageList` 失败自动走 32 px 回退。
- 头文件：新增 `<commctrl.h>`、`<commoncontrols.h>`（仅编译期声明；`SHGetImageList` 由已链接的 `shell32` 导出，**未新增任何 DLL 导入/库**，`package.blood` 未改）。

### `win/content.cpp`（只追加；未改任何现有 `tbcontent::*`、`tb_draw_win_icon`、`tb_sw_icon`）

| 符号 | 签名 | 说明 |
| --- | --- | --- |
| `tb_l_icon` | `int32_t tb_l_icon(int32_t index, float cx, float cy, float size)` | 在 `(cx, cy)` 窗口 DIP 居中绘制 `index` 的 launcher 图标，`size` DIP。**返回 `1` 已绘制，`0` 未绘制**（越界、无图标、点位不在任何打开 surface、`size<=0`）——Blood 侧据返回值决定是否画字母 fallback。 |

- 内部新增 `tbcontent::draw_launch_icon(index, cx, cy, size)`（与 `draw_sw_icon` 同构）：`SurfaceMap m(cx, cy)` 路由到面板 surface 11 的 `m.dc`；`create_icon_bitmap(m.dc, hicon)` → `ID2D1Bitmap1*`；`DrawBitmap` 线性采样。
- 位图缓存：`g_launchIconBitmap[1024]` / `g_launchIconHandle[1024]`，槽位上限 1024，按 `(handle, dc, gen)` 校验：`tb_launch_gen()` 变化（重新扫描，索引语义改变）或 `m.dc` 变化（surface/设备重建）时整体 `Release` 重建；其余情况复用。缓存仅由 `tb_l_icon` 使用（开始面板固定在 surface 11，同一 `m.dc`；全部 surface 共享同一 D2D device，位图跨 surface 可用，与 `draw_sw_icon` 一致）。
- 与 G3 面板弹簧兼容：`draw_launch_icon` 用 `SurfaceMap(cx, cy)`，G3 的 panel bounds 映射会把 `pf_vis.rect` 内的点路由到 surface 11，展开/收回过程中图标随面板一起被裁剪露出，无需特判。

## 3. `src/launcher_bridge.blood` 新增项

```blood
// in extern service Native
fn icon(index: i32, cx: f32, cy: f32, size: f32) -> i32 = "tb_l_icon";

// module-level wrapper (end of file)
pub fn app_icon(index: i32, cx: f32, cy: f32, size: f32) -> i32 needs { Native } {
    Native.icon(index, cx, cy, size)
}
```

- 未改动任何已有声明/函数。
- 注意：`tb_l_icon` 返回 `int32_t`（1 已画 / 0 未画），与 `tb_sw_icon` 的 void 不同；C ABI 上返回 int32 对忽略返回值的调用方也安全。

## 4. `src/panel_start.blood`（`tidebar.panel_start`）

### 尺寸与几何（**W/H 不变：640 × 460**，`verify-panels.py` 无需改期望）

| 常量 | 旧 | 新 | 备注 |
| --- | --- | --- | --- |
| `W` / `H` | 640 / 460 | **640 / 460** | 不变 |
| `PAD` | 14 | 14 | 不变 |
| `SEARCH_H` | 46 | 46 | `SEARCH_Y = 14`，圆角 `SEARCH_R = 14` |
| `LIST_Y` | 70 | **88** | 88 + 8×40 = 408；上方留 section 标题（`HEADER_Y=66, H=18`） |
| `ROW_H` | 40 | 40 | 选中药丸高 34（`PILL_DY=3`，`PILL_R=10.5`） |
| `ROWS` | 8 | 8 | 不变 |
| `FOOT_H` | 26 | 26 | 保留导出；新页脚 `FOOT_Y = H - PAD - KEYCAP_H = 426`，键帽高 `KEYCAP_H=20` |
| `FOOT_Y` | — | **426** | 键帽 426..446，底部留白 14 |

- `LIST_Y` 从 70 改为 88：`draw` 与 `row_at` 共用同一常量，`main.blood:2029` 直接调用 `row_at(pf_ev.rect.y, ev.y, total, scroll)`，**main.blood 无需任何几何改动**。
- 行内列：图标中心 `sx + 26`（26 DIP 图标，左距药丸 13）；标题 `sx + 50`，宽 `inner_w - 50 - 64 - 12 - 12 = 474`；右侧类型标签 `sx + 536..600`（`p.dim` 10.5）。所有形状/文字中心均在 `[0, 640] × [0, 460]` 内（有单测断言）。

### 旧公共 API（全部保留，签名/语义不变）

- `W`, `H`, `PAD`, `SEARCH_H`, `LIST_Y`, `ROW_H`, `ROWS`, `FOOT_H`
- `draw(px, py, p, query, res, rank, apps, sel, scroll)` —— 签名不变，`needs` 增加 `tidebar.bridge_launcher.Native`（见 §6）
- `build`, `file_append`, `app_query`, `is_special_row`, `special_count`, `special_at`, `total_rows`
- `row_at(y_rel, y_panel, total, scroll)` —— 4 参数语义不变；行带 `[row_top(r), row_top(r)+ROW_H)` 与 `draw` 完全一致；现在与 `draw` 一样先 `clamp_scroll(scroll, total)`（越界 scroll 不再漂移）。
- `clamp_scroll`, `clamp_sel`, `move_sel`, `scroll_for`, `push_cp`, `drop_last_cp`, `letter_of`
- 逐字核对了 `main.blood` 的全部调用点（`special_count/total_rows/row_at/move_sel/scroll_for/clamp_scroll/push_cp/drop_last_cp/build/file_append/special_at/W/H/draw`），签名全部兼容。

### 新增纯函数（供测试与后续 Pinned 网格）

```blood
pub const SEARCH_Y, SEARCH_R, SEARCH_ICON_X, SEARCH_TEXT_X, HEADER_Y, HEADER_H, PILL_DY, PILL_R,
           ICON_S, ICON_X, ICON_R, TEXT_X, TYPE_W, TYPE_GAP, TYPE_SIZE, TITLE_SIZE,
           SPECIAL_TITLE_SIZE, SUB_SIZE, KEYCAP_H, KEYCAP_R, KEYCAP_SIZE, HINT_SIZE, HINT_GAP, FOOT_Y

pub fn text_width(s: str, size: f32) -> f32
pub fn fit_text(s: str, max_width: f32, size: f32) -> str      // 截断加 "…"，CJK/拉丁宽度估计
pub fn caret_x(query: str, size: f32) -> f32
pub fn row_top(r: i32) -> f32                                   // LIST_Y + r*ROW_H（panel-local）
pub fn row_cy(r: i32) -> f32
pub fn kind_label(kind: i32) -> str                             // 应用/计算/换算/网页/文件/设置/搜索
pub fn special_glyph(kind: i32) -> str                          // = / ↔ / ⚙ / ≡ / ↗；URL 用矢量链环，返回 ""
pub fn special_subtitle(sr: SearchResult) -> str               // 空 subtitle 按 kind 回退
pub fn list_header(query: str, total: i32) -> str              // 全部应用 / 搜索结果 / ""
pub fn pinned_suggestions(apps: Vec<str>, n: i32) -> Vec<i32>  // 前 n 个应用索引（<=apps.len()）
pub fn count_text(total: i32) -> str                            // "共 N 项"
pub fn keycap_w(label: str) -> f32
pub fn hint_group_w(key: str, hint: str) -> f32
pub fn card_bg(p) / track_bg(p) / line_bg(p) / row_sel_bg(p) -> u32   // 主题 token 助手（§5）
```

`private` 绘制助手：`glyph_w`, `with_alpha`, `draw_magnifier`, `draw_keycap`, `draw_hint_group`。

### 视觉改动（对照 `E:/tmp/smooth-repo/docs/images/{dark,light}.jpg` 右侧 Start）

1. **搜索框**：`track_bg(p)` glass well（圆角 14）+ 1px `line_bg(p)` 淡线；左侧矢量放大镜（`rrs` 圆环 + 3 个重叠圆点组成的 45° 手柄，`p.dim`）；占位文案「搜索应用 · 计算 · 换算 · 网址 · 文件」14.5 `p.dim`；输入文字 15 `p.text`，文字从 `sx + 44` 起；有内容时在文字后画 1.6×18 圆角细 accent 光标（超长时夹在框内右缘 14 DIP）。
2. **Section 标题**：列表上方 `sx + 6, y=66`，11pt `p.dim` semibold；空查询「全部应用」，有查询「搜索结果」，`total == 0` 不画。
3. **应用行**：`Native.icon(ai, sx + 26, cy, 26)` 真实 Shell 图标（48px 源缩到 26 DIP）；返回 0 才画 `with_alpha(p.accent, 44)` 圆角 8 字母 fallback；标题 14pt semibold `p.text`（`fit_text` 截断）；右侧「应用」10.5 `p.dim`。
4. **特殊行**：`card_bg(p)` 圆角 8 图标座（26 DIP）+ accent 符号：`=` 计算 / `↔` 换算 / 两枚交错圆环矢量链环 网页 / `⚙` 设置 / `≡` 文件搜索 / `↗` 路径；两行文字：标题 13.5 semibold + subtitle 10.5 `p.dim`（空则按 kind 回退）；右侧类型标签（计算/换算/网页/文件/设置）。
5. **选中态**：行内圆角 pill（`sx..sx+612`，高 34，r=10.5）：暗色 `row_sel_bg = with_alpha(p.text, 30)`（raised ≈12% 白），浅色 `with_alpha(p.accent, 26)`（≈10% accent 淡底）+ 1px `line_bg = with_alpha(p.text, 22)` 淡线。**完全去掉旧版 `p.tile + p.accent 1px` 亮紫描边外框**。
6. **空态**：居中 24 DIP `card_bg` 圆 + 放大镜、「没有找到结果」14.5 `p.dim`、「试试应用名称、= 算式、网址，或 file 关键词」11.5 `p.faint`。
7. **页脚**：左侧 3 组键帽（`track_bg` 圆角 6 键帽 + 1px `line_bg` + 9.5pt `p.text` 居中）：`↑↓` 选择 / `Enter` 打开 / `Esc` 关闭（三者均为 `main.blood` 真实支持的交互：`vk 38/40/13/27` + 点击）；右侧 `共 N 项` 11pt `p.dim` 右对齐（`sx + inner_w - 124`, 宽 120）。
8. **图标/滚动**：只画可见 8 行；`Native.icon` 每帧最多 8 次（有缓存，首帧后 O(1)）。

## 5. 质感 token（`docs/QUALITY-TOKENS.md`，panel_start 内局部助手，未改 `draw.blood`）

| 助手 | 暗色 (`p.dark`) | 浅色 | 用途 |
| --- | --- | --- | --- |
| `card_bg(p)` | `with_alpha(p.text, 16)`（6.3% 白） | `0x78FFFFFF`（47% 白） | 特殊行图标座、空态圆 |
| `track_bg(p)` | `with_alpha(p.text, 30)`（12% 白） | `with_alpha(p.text, 20)`（8% 黑） | 搜索框 well、键帽 |
| `line_bg(p)` | `with_alpha(p.text, 22)`（8.6% 白） | `with_alpha(p.text, 22)`（8.6% 黑） | 1px 淡线（搜索框/选中药丸/键帽），**不用 `p.faint`** |
| `row_sel_bg(p)` | `with_alpha(p.text, 30)`（raised） | `with_alpha(p.accent, 26)`（10% accent 淡底） | 选中行药丸 |

`accent` 仅用于：放大镜旁细光标、特殊行小符号、fallback 淡底（44/255）——面积克制。

## 6. 对 integrator 的接线要求（**必做 1 行，其余 0 行**）

1. **`src/main.blood` 唯一必改**：`priv fn draw_frame(...)` 的 `needs`（本工作树基线在 **`src/main.blood:558`**）：
   ```blood
   // 之前
   needs { tidebar.bridge.Win, std.mem.Arena } {
   // 改为
   needs { tidebar.bridge.Win, std.mem.Arena, tidebar.bridge_launcher.Native } {
   ```
   **原因**：`panel_start.draw` 为画真实图标现在调用 `tidebar.bridge_launcher.Native.icon`，因此其 `needs` 多了 `tidebar.bridge_launcher.Native`；`draw_frame` 是 `panel_start.draw` 的唯一调用者（`src/main.blood:856`，`main` 顶层已 `provide { tidebar.bridge_launcher.Native }`），而 Blood 的能力模型要求**调用链上每个函数**都在 `needs` 中声明该 service（cannot be satisfied by a local `provide`）。不改这行时 `blood check` 报：
   `[check] rejected service_wiring: this call needs tidebar.bridge_launcher.Native, which the enclosing definition does not hold ... (tidebar.main.draw_frame) at src/main.blood:856`.
   - 该 1 行已在本 worker 工作树本地应用并通过 `blood check` / `blood test` / `blood build` 验证，但按任务文件边界（禁止改/提交 `src/main.blood`）**有意未提交**，由 integrator 合并时补上。
   - 若集成后的 `draw_frame` 行号已漂移，按函数名 `draw_frame` 的 `needs { tidebar.bridge.Win, std.mem.Arena }` 定位即可。
2. **无需**改 `src/bridge.blood`、`win/native.h`、`win/comp_host.cpp`、`package.blood`、`tools/*`、`docs/*`。
3. `package.blood` 的 `ffi.symbols: ["tb_*"]` 自动覆盖新导出 `tb_l_icon` / `tb_l_hicon` / `tb_launch_gen`；未新增 Windows 库（`shell32`、`gdi32`、`user32` 均为既有）。
4. `tools/verify-panels.py`：面板仍为 `640 × 460`，无需更新尺寸期望；截图会因新视觉变化（真实图标/键帽页脚/无紫框）。
5. `main.blood` 的 start 面板输入/键盘流程（Enter/Esc/↑↓/滚轮/点击 `row_at`/`sm_activate`）零改动；仅 `draw_frame` needs 一行。
6. 可选（未接线，供后续 Pinned 网格）：`tidebar.panel_start.pinned_suggestions(apps, n)`。

## 7. 验证记录

- `blood check` → `ok: check`（含本地临时 1 行 `draw_frame` needs；见 §6）。
- `blood test -k panel_start` → **16/16**（`panel_start ...` 测试 16 条：查询解析、特殊行、行几何与 `row_at` 对齐、选择/滚动、Unicode 输入、字母 fallback、类型标签、特殊图标、subtitle 回退、`fit_text` 截断、宽/光标测量、布局边界、键帽页脚、section 标题、Pinned 辅助、主题 token）。
- `blood test` 全量 → 见下「交付时数字」。
- `blood build -o dist/tidebar.exe` → 见下「交付时数字」（证明 `tb_l_icon`/`tb_l_hicon`/`tb_launch_gen` 与 `commctrl.h`/`commoncontrols.h`/`IImageList` 编译链接成功，且未新增 DLL 导入；**未运行** `dist/tidebar.exe`，**未** `taskkill`，**未** 跑任何 GUI verify）。

### 交付时数字（commit `f220749`，分支 `TryWorld2026/vis-start`，仅 4 个文件）

- 全量 `blood test`：**434/434**（基线 424；旧 6 条 panel_start 测试替换为 16 条，净 +10）。
- `blood build -o dist/tidebar.exe`：**成功**（`ok: built tidebar.main.main -> dist/tidebar.exe`；C++ 编译/链接通过，证明 `tb_l_icon`/`tb_l_hicon`/`tb_launch_gen` 与 `commctrl.h`/`commoncontrols.h`/`IImageList` 无问题；未新增 DLL 导入/库）。
- 未运行任何 GUI / dummy / `taskkill` / `verify-*`（遵循 Wave 3 约束，GUI 门禁由 integrator 独占）。
- 工作树内 `src/main.blood` 保留了 §6 的 1 行临时改动（未提交），使本地 `blood check`/`blood test`/`blood build` 通过；合并后需 integrator 把同一行加到 `draw_frame`。

## 8. 限制与未做项

- 真实图标质量的视觉验收需要 integrator 实机截图（本 worker 禁止运行 GUI）；逻辑上已保证：`SHGetFileInfoW` 成功即画 48px 源图标，单测覆盖返回 0 的 fallback 路径与面板几何。
- 首次打开开始菜单时，可见行的图标需首次 `SHGetFileInfoW`（最多 8 个，约几十 ms，只发生一次）；之后命中缓存；重新 `scan()` 后重建。
- 未实现 Pinned 网格/双视图（按任务「优先把真实图标 + 列表质感做扎实，不要破坏现有键盘/鼠标流程」），只提供 `pinned_suggestions` 纯辅助。
- 搜索框右侧清除提示未画：当前鼠标模型只支持按行点击（`row_at`），画不可点的 `×` 会造成错误的可点击暗示；清除通过 Backspace（`drop_last_cp`）完成。
- `fit_text` 宽度为启发式估算（与 `panel_home` 同款），长英文/全角混排可能在极窄处留 1–2 字符余量或略早截断，但不会溢出 `name_w`。
