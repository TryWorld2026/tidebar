你是 Tidebar Wave 3「视觉质感精修」的 **Start 真实图标 + 开始菜单精修** worker（Claude Code，独立子工作树，基于当前 main）。用户要求做到 Smooth 级质感，不要塑料感。你的目标：消灭开始菜单的「紫色字母 A 方块假图标」，换成**真实 exe/快捷方式图标**，并把开始菜单面板做成 Smooth 级的干净玻璃视觉。

## 严格文件边界（只改/新建以下文件；不碰其它任何文件）
- `win/launcher.cpp`（只追加图标提取与缓存 + `extern "C" __declspec(dllexport)` 函数，不破坏现有 `tb_launch_*`）
- `win/content.cpp`（只在文件内追加新函数/新缓存 + 末尾 `extern "C"` 块里加 `tb_l_icon`；**不改**任何现有 `tbcontent::*` 函数逻辑与 `tb_draw_win_icon`/`tb_sw_icon`）
- `src/launcher_bridge.blood`（只在 `Native` 块追加 `icon` 声明 + 模块末尾 `pub fn` 包装；不动已有声明）
- `src/panel_start.blood`（重写视觉与内部几何，保持下方列出的旧公共 API 签名可用）
- 共享契约文件：`E:/CodingXM/Tidebar/.collab/wave2/CONTRACT-VIS-START.md`（新建/追加你的最终交付契约）
- 状态文件：`E:/CodingXM/Tidebar/.collab/wave2/status/vis-start.md`
**禁止**改 `src/main.blood`、`src/bridge.blood`、`win/comp_host.cpp`、`win/native.h`、`package.blood`、`tools/*`、`docs/*`；禁止 `git push` / merge main；**禁止运行任何 `tidebar.exe` / dummy GUI / `taskkill`**（另一个 integrator 正在独占 GUI 跑门禁）。

## 背景与现有接口（先读代码确认）
1. `src/launcher_bridge.blood`：`tidebar.bridge_launcher.Native` 已有 `scan()`、`name(index, mut out)`、`exe`、`path`、`open(index)`、`open_target` 等；`main.blood` 已 `provide { tidebar.bridge_launcher.Native }`。面板里 `rank`（`Vec<i32>`）存的是 **launcher 缓存索引 `ai`**（`panel_start.blood` 第 240 行附近 `let ai = rank[...]` 后取 `apps[ai]`）。所以 `Native.icon(ai, cx, cy, size)` 直接按 `ai` 画图标即可！
2. `win/content.cpp` 已有现成内部助手（在匿名/named `tbcontent` 命名空间内，读代码确认可见性）：`SurfaceMap m(cx, cy)`（构造时自动路由到包含 `(cx,cy)` 的当前打开 surface 的 `m.dc`、换算物理像素 `m.x/m.y/m.s`）、`create_icon_bitmap(m.dc, hicon)` → `ID2D1Bitmap1*`（缓存复用，释放旧指针），参考 `draw_sw_icon`（`content.cpp:297-317`）与 `draw_win_icon`（`285-295`）。你的新函数 `tb_l_icon(int index, float cx, float cy, float size)` 完全照 `draw_sw_icon` 写法（索引上限放宽到 1024，缓存数组 `g_launchIconBitmap[1024]` / `g_launchIconHandle[1024]` 静态数组 + 记录 generation，`scan` 或 `epoch` 变化时释放重建——可在 `launcher.cpp` 加 `int32_t tb_launch_gen()` 返回 scan 代数，content.cpp 每次 `tb_l_icon` 对比代数不同就清该槽位缓存；bitmap 绑定 `m.dc` 的 device，参考 `cached_icon`/`create_icon_bitmap` 实现注意多 dc 兼容——SurfaceMap 所有 surface 共用同一 device context，同 draw_sw_icon 一致即可）。
3. `win/launcher.cpp`：`AppEntry { name, exe, lnk, desc }` 在匿名命名空间的 `std::vector<AppEntry> g_apps`。新增：
   - 图标缓存 `std::vector<HICON> g_lhicons`（与 `g_apps` 同步 resize/清理，注意 `DestroyIcon`；或 static map<index, HICON> 按 (index,exe/lnk path) 缓存并在 `tb_launch_scan` 末尾清空旧 HICON）。
   - `extern "C" __declspec(dllexport) int64_t tb_l_hicon(int32_t index)`（或 `void* __declspec(dllexport)`；返回 HICON 的地址值，`content.cpp` 里 `extern "C" int64_t tb_l_hicon(int index);` 再 `reinterpret_cast<HICON>`，跨 TU 最稳避免头文件共享）：越界/空返回 0。提取顺序：`SHGetFileInfoW`（`SHGFI_ICON | SHGFI_LARGEICON`）对 `exe`（若非空且存在/或 `.exe` 结尾）→ 失败再对 `lnk` → 再 `ExtractIconExW`；缓存成功 HICON（失败不缓存 0 或只缓存一次避免每次卡；`SHGetFileInfoW` 单个 ~几 ms，首帧几十个图标可能 ~100ms，只在非激活/首绘逐帧加载也可——做 `cached` 一次加载即可，建议每次 draw 只给可见 8–12 行调 `icon` 已控制数量）。注意调用线程 COM：`SHGetFileInfoW` 非 COM 也可，要求简单。
4. `src/panel_start.blood` 必须保留且语义一致的旧 API（main.blood 会调用）：
   - `pub const W: f32`、`pub const H: f32`（**保持 `W=640.0, H=460.0`** 或如果改尺寸必须在契约醒目标注让 integrator 改 verify-panels——强烈建议保持 `640×460` 减少集成风险，内部排布精细做）；
   - `pub fn draw(px: f32, py: f32, p: tidebar.palette.Palette, query: str, res: Vec<tidebar.search.SearchResult>, rank: Vec<i32>, apps: Vec<str>, sel: i32, scroll: i32)`（签名与 `needs { tidebar.bridge.Win, std.mem.Arena }` 保持；内部如需 `Native.icon` 直接调 `tidebar.bridge_launcher.Native.icon` 并加 `needs { ..., tidebar.bridge_launcher.Native }`——Blood 的 `needs` 参数是模块级上下文声明，加 service 允许：参考 `panel_home` 加 `bridge_media` 的做法；若 `main.blood` 顶层已 `provide` `bridge_launcher.Native`，`blood check` 应直接通过）
   - `build(query, apps) -> (Vec<SearchResult>, Vec<i32>)`、`file_append(mut res)`、`special_count`、`special_at`、`is_special_row`、`total_rows`、`row_at(...)`（保持现有 4 参数签名与语义，和 `draw` 的行几何完全一致）、`clamp_scroll`、`clamp_sel`、`move_sel`、`scroll_for`、`push_cp`、`drop_last_cp`、`letter_of`、`app_query`、`visible_rows`（若有）。
   - `row_at` 语义要和 `draw` 的行 y 区间对齐（`draw` 画第 `r` 行在 `y`，`row_at` 点击该 `y` 必须返回同一行）。

## 视觉要求（Smooth `light.jpg`/`dark.jpg` 右侧 Start + 精致列表）
1. **真实图标**：应用行左侧画**真实 exe/lnk 图标**（`tidebar.bridge_launcher.Native.icon(ai, sx + 26.0, cy, 26.0)`，尺寸 ~26 DIP，圆角行内左 padding 合适）；若返回 0/无图标，再画柔和的字母 fallback（但 C++ 正常应返回真实 HICON）。特殊结果行（算式/单位/网址/深链/文件）画简洁矢量/符号小图标（圆角 `p.tile` 底 + 小符号 `=`/`⌘`/链环形状/`≡` 等，干净不塑料）。
2. **搜索框**：圆角输入框 `p.tile` 底（细圆角 13–14），左侧画**放大镜矢量图标**（一个细圆环 + 右下斜线，`rrs`+`circle` 组合，`p.dim` 色），文字左移留出图标位（`sx + 44`）；placeholder 与输入文字层级清晰，细 accent 光标；右侧有内容时可画小清除提示。
3. **行与选中态**：行高 40–42 DIP，选中行用柔和圆角 pill 底（`p.tile` 叠加或 `with_alpha(p.accent, 0.16)`）+ 极淡 hairline（或干脆 Smooth 式柔和底不加粗描边），文字标题 13.5–14.5 `p.text`，右侧类型小字（`应用`/`设置`/`网页` 等，`p.dim` 10.5–11）；去掉现在那种明显的亮紫描边外框（太塑料）。
4. **页脚（keycap 键帽风格）**：底部左侧画 2–3 组「键帽」提示（小圆角灰底矩形画 `Enter`、`Esc` 或 `↑↓`，键帽内文字 9.5pt `p.text`，旁边 `p.dim` 小字「打开」「关闭」——只画真实支持的功能，见 `main.blood` 已支持 Enter/Esc/方向键/滚轮，画 `Enter 打开` 与 `↑↓ 选择` 即可）；右侧 `p.dim` 写 `共 N 项`。不要只是干巴巴一行文字。
5. 几何边界：所有形状中心必须落在面板 `[0,W]×[0,H]` 内（surface 路由依赖中心点）；文字用你现有的 `fit_text`/宽度截断保证不溢出。
6. 若你有精力，可另外提供纯函数 `pinned_suggestions(apps: Vec<str>, n: i32) -> Vec<i32>` 之类纯辅助给后续 Pinned 网格，但**优先把真实图标 + 列表质感做扎实**，不要为花哨双视图破坏现有键盘/鼠标流程。

## 验证与交付
- `blood check` 必须 `ok`；`blood test` 全绿；`panel_start.blood` 内写/更新 ≥ 10 条 `test "panel_start ..."`（行几何与 `row_at` 对齐、截断、特殊行类型标签等）。
- C++ 编译验证：允许在你自己的子工作树执行 **一次** `blood build -o dist/tidebar.exe`（只是编译链接证明 `tb_l_icon`/`tb_l_hicon` 与 package.blood 符号解析成功，绝不运行 `dist/tidebar.exe`、绝不 `taskkill`、绝不跑任何 GUI verify）。如果因同一时间 integrator 占用导致锁失败可重试一次。若 `blood build` 通过，记下结果；PE 导入检查可选（`python` 调 `tools/tests/m0_gate.py` 的 `pe_imported_dlls`? 不跑 m0_gate，只需确认没引入新 DLL 导入——`shell32` 已在 libs，不用新库）。
- 写 `E:/CodingXM/Tidebar/.collab/wave2/CONTRACT-VIS-START.md`：C++ 新增导出签名、icon 缓存与生命周期说明、`launcher_bridge.blood` 新增项、面板 W/H、视觉改动说明、对 integrator 的接线要求（理想为 **0 行 main.blood 改动**，如确需改动写明具体行与代码）。
- 在你自己的子工作树分支 commit（只 commit 你的 4 个仓库文件；`.collab` 写在共享主工作树路径不入 git），worker_done 简明回报（commit、test/build 数字、契约路径、限制）。目标 35 分钟内完成。
