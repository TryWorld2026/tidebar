这是你（S5 系列 worker）的后续小任务（同一工作树 `C:/Users/18225/orca/workspaces/Tidebar/s5-audio-net`）。你的 S5b 已合入 main。先 `git status` 确认干净，执行 `git merge main` 对齐最新 main（干净合并）。

# S5c：把 `quick_ext`（X-08 扩展磁贴）接进 `src/panel_quick.blood` 成为可切换的扩展页（保留全部兼容与测试稳定坐标）
状态文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/status/s5c-quick-ext.md`
契约文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-S5C-QUICK-EXT.md`

## 严格文件边界（只允许这一个仓库文件；其他全共享路径）
- 修改 **`src/panel_quick.blood`**（只改它，不改 `quick_ext.blood`、`main.blood`、`sys_ext` 或任何其它文件！）
- 共享：`CONTRACT-S5C-QUICK-EXT.md`、`status/s5c-quick-ext.md`（绝对路径写主工作树共享目录）。

## 先读（只读或读你自己写的）
- 你刚交付的 `src/quick_ext.blood`（9 个磁贴的 `tile_count/tile_title/tile_subtitle/tile_action_kind/tile_uri` 和动作常量 `QEA_*` 的精确签名与枚举值）；
- 当前 `src/panel_quick.blood`（S5b 刚交付的 `draw`/`draw2`/`hit`/`hit2`/`click` 等所有签名与 id 约定：现有主音量 id `500+pct`、亮度 `700+pct`、蓝牙 `20`、电源 `30`、静音 `12`、宿主 `900`/`901`/`902`/`903` 等）；
- `src/main.blood` 里 `panel_id == 2` 的点击分支（只读：看宿主目前处理哪些 `qid`——`900` 跳剪贴板、`901` 跳计时器、`902` 截图、`903` 设置、其它 `qid >= 0` 调 `panel_quick.click(qid)`）。
- `tools/verify-panels.py` 中 quick 面板期望：窗口尺寸（面板 `W=400, H=468` 对应窗口 DIP）和剪贴板跳转点击坐标（读 `QUICK_CLIP_X/Y` 或脚本里 quick 测试段——确认当前脚本是否点击固定坐标 `(293,155)`！如果是，**你必须保证第 1 页默认视图里「剪贴板」磁贴仍在原来的 `(293,155)` 命中范围内**，这样 `verify-panels.py` 43/43 完全不回归！同时保持 `W=400, H=468` 不变！）。

## 交付设计（零破坏现有第 1 页、新增第 2 页 X-08 扩展磁贴）
1. 给 Quick 面板增加一个**页签/翻页切换机制**（例如右上角在静音药丸旁或标题行右侧加一个小翻页按钮 id `30` 的旁区或新 id `410` —— 确保新 id 不与现有任何 id（`12,20,30,500..600,700..800,900..903`）冲突！选 `410` 作「更多扩展 ›」切换按钮，点击在 `quick_ext` 页面与主页间切换）：
   - **关键兼容约束**：`hit(x, y)` / `click(id)` / `draw(px, py, p)` 旧签名内部维护**模块级状态不允许**（Blood 模块纯状态由参数或 bridge 决定；不要加全局 mutable state）。最简单干净的方案：
     - **默认 `hit(x, y)` 与 `draw(px, py, p)` 仍画第 1 页**（保持 `verify-panels` 100% 通过，剪贴板磁贴在 `(293,155)` 不动）；新增 **`draw_ext(px, py, p, mic_muted: i32, out_name: str)` 与 `hit_ext(x, y) -> i32`** 画第 2 页 X-08 扩展磁贴视图（标题 `扩展工具` + 右上角「返回 ‹」按钮 id `410` + 2×4 或 3×3 网格排布 `quick_ext` 的 8–9 个磁贴，显示 `tile_title(id)` 与 `tile_subtitle(id, mic_muted, dark)`）。
     - 或者更简单：**把第 1 页的「翻页按钮 410」放出来**（第 1 页底部/标题画小按钮 `更多 ›` id `410`），点击时由 **main.blood** 的 `else if qid == 410` 分支切换一个 main 变量 `quick_page`（0/1）并调 `panel_quick.draw_page(px, py, p, page, mic_muted)` —— 这样状态全部在 main.blood 管理，符合项目纯模块规范，彻底无全局状态！
   - 采用后者（main 管 `quick_page: i32`）：
     - `panel_quick.blood` 提供：
       - `pub const ID_MORE: i32 = 410`（主页切到扩展页的按钮 id，放在主页一个空闲角落不覆盖现有任何磁贴与滑条——读现有布局选一个空白位如标题右侧或页脚电源行旁，保证 hit 区不与现有磁贴重叠，写测试断言！）；
       - `pub const ID_BACK: i32 = 411`（扩展页返回主页按钮 id）；
       - `pub fn draw_page(px: f32, py: f32, p: tidebar.palette.Palette, page: i32, mic_muted: i32, dark: bool)`（`page==0` 时直接调你现有的 `draw(px, py, p)` 并在空闲角画 `更多 ›` 按钮，或把主页 `draw` 本身在右上/页脚空白加画 `ID_MORE` 按钮——**注意若改原 `draw` 布局要保证 `(293,155)` 剪贴板磁贴位置完全不变**；`page != 0` 时画 X-08 扩展网格：2 列 × 4 行 或 3 列 × 3 行大磁贴（参考 quick 现有圆盘图标风格：圆图标座 + 标题 + 动态副标题），8–9 个磁贴排列在 `[0,W]×[0,H]` 内，底部返回 `‹ 返回` 按钮 `ID_BACK`）；
       - `pub fn hit_page(page: i32, x: f32, y: f32) -> i32`（`page==0` 返回现有 `hit(x, y)` 结果并加上 `ID_MORE` 区域命中；`page!=0` 返回扩展磁贴编码 id 或 `ID_BACK`）。
     - 扩展磁贴点击后返回给 main 的 `qid` 编码：直接把扩展磁贴槽位映射到 **`qid = 920 + slot_index`（slot 0..8 → `920..928`）** —— 这些区间不与现有任何 id 冲突（现有最大 903 和 `700..800` 亮度段）。提供纯函数 `decode_ext_qid(qid) -> i32`（若是 `920..928` 返回 `quick_ext` 的第 `slot` 个动作种类 `QEA_*`，否则返回 `0`）方便 main 直接分发。
2. ≥ 10 条新测试：默认第 1 页剪贴板磁贴 hit 点 `(293,155)` 仍为原剪贴板动作、`ID_MORE`/`ID_BACK` 不与任何旧 id 冲突且不在主页任何旧磁贴 hit 区内、第 2 页 8–9 格全部在面板内互不重叠、`decode_ext_qid(920+s)` 与 `quick_ext` 第 s 个动作一一对应。

## 契约（给 integrator 精确补丁）
写进 `CONTRACT-S5C-QUICK-EXT.md`：
1. `main.blood` 新增变量 `let quick_page: i32 = 0`；`panel_id == 2` 点击分支补充：`qid == 410` → `quick_page = 1; repaint = true`；`qid == 411` → `quick_page = 0; repaint = true`；`qid >= 920` → 调你提供的 `quick_ext_run(qid, ...)`（在契约里给出完整可编译的 Blood 函数片段 `priv fn quick_ext_run(qid: i32, quick_page_reset: ...)` 或直接 inline `else if qid >= 920` 分支代码，处理所有 `QEA_*` 动作：麦克风静音调 `bridge_na.Native.mic_set_mute`（名字按 `net_audio_bridge.blood` 实际桥函数名写！）、打开音频混音器面板设 `panel_id = 12; panel_w/h = panel_audio.W/H` 并刷新 `tr`/`na` 缓存（按 Pass 1 已接好的音频面板变量名给清晰说明，若 Pass 1 变量名不同请 integrator 对照改名）、打开系统设置 URI 用 `bridge_launcher.Native.open_target`（uri 字符串转 CStr）、切深色调现有 `dark_ov` 循环与 `persist`、`QEA_EYEDROPPER` 调现有 `Win.pick_screen_color`）。
2. 绘制分支把 `panel_quick.draw(pf_vis.rect.x, pf_vis.rect.y, p)` 换成 `panel_quick.draw_page(pf_vis.rect.x, pf_vis.rect.y, p, quick_page, mic_muted_val, !p_dark)`（给出取 `mic_muted` 的 bridge 调用片段）。
3. 在仓库外临时副本套用补丁跑 `blood check` 验证通过（重点确认 `bridge_na` 函数名与 `quick_ext` 常量名完全对应真实模块！）。
- 验证：`blood check` ok、`blood test -k panel_quick` 全绿。commit 仅 `src/panel_quick.blood`，worker_done 简明回报。目标 25 分钟。
