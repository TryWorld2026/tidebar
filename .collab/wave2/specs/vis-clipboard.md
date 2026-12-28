你是 Tidebar Wave 3「视觉质感精修」的 **剪贴板面板 Smooth 化** worker（Claude Code，独立子工作树）。目标：把现在的朴素列表剪贴板升级成 **Smooth 剪贴板质感**（参考 `E:/tmp/smooth-repo/docs/images/clipboard.jpg`——先 Read 看图：顶部搜索框 + 右侧分段过滤 track（All/Pictures/Texts/Files），Kept/Recent 分组行（类型图标座 / 色块 / 链接图标 / pin 标记 / × 关闭），右侧详情预览面板（大图标/预览 + 主色说明 + 底部实心 accent 主按钮 + 图标动作），底部 keycap 键帽提示 + 计数）。

## 严格文件边界
- 只允许修改：`src/panel_clipboard.blood`（测试同文件）。若确实需要一个纯 helper，优先写在本文件内，**不改 `clipboard.blood`**、不改 `main.blood`、不改其它任何文件。
- 可写共享文件：`E:/CodingXM/Tidebar/.collab/wave2/CONTRACT-VIS-CLIPBOARD.md`、`E:/CodingXM/Tidebar/.collab/wave2/status/vis-clipboard.md`。
- 禁止运行 GUI / `dist/tidebar.exe` / `taskkill` / `blood build`。只用 `blood check`、`blood test -k panel_clipboard`、全量 `blood test`。

## 先读代码（必须）
1. `src/panel_clipboard.blood`（现有 W=460 H=520，draw/hit/click 签名与现有 `click` 已调 `tidebar.bridge_clip.Native.write_text`、id 约定）。
2. `src/clipboard.blood`（`Item { id, kind, text, source, pinned, minute, bytes, digest, color, link }`、`FILTER_ALL=0/FILTER_IMAGE=1/FILTER_TEXT=2/FILTER_FILES=3`、`color_hex(text) -> i32`（#RRGGBB 解析成 0xRRGGBB/ARGB? 读代码看返回格式与 `tile_swatch_color` 用法）、`normalize_color`、`detect_link`、`filter_ids(h, query, filter)`、`toggle_pin(mut h, id)`、`kind_matches`、`next_filter`）。
3. `src/main.blood` 中 `panel_id == 3` 的键盘/点击/滚轮分支（约 2085–2138 行，读最新合并 G3 后的 main.blood）：main 目前逻辑：
   - `cl_n` 与 `cl_vr` 怎么算（读代码确认是 `filter_ids(...).len()` 还是别的）、Enter 键调 `panel_clipboard.click(100 + cl_sel, ...)` 后 `sm_close = true`；
   - 鼠标点击：`cid = panel_clipboard.hit(...)`；`cid == 1` 时 main 自己 `next_filter` 切过滤且不关面板；`cid >= 100` 时 main 调 `click(cid, ...)` 然后 `sm_close = true` 关面板；其它 `cid` main 不动。
   - `draw` 收到 `(px, py, p, cl_hist, cl_query, cl_filter, mins, cl_sel, cl_scroll)`，`cl_sel` 与 `cl_scroll` 可用于详情预览与选中行高亮！

## 兼容性 + 最小接线原则
- `panel_clipboard.blood` 必须保持以下公共签名可用（签名不变、不破坏 main 编译）：`W`、`H`、`draw(px, py, p, h: tidebar.clipboard.History, query: str, filter: i32, mins: i32, sel: i32, scroll: i32)`、`hit(x: f32, y: f32, h: tidebar.clipboard.History, query: str, filter: i32, scroll: i32) -> i32`、`click(id: i32, mut h: tidebar.clipboard.History, query: str, filter: i32, mins: i32) -> i32`、`visible_rows()` 及原有被 main 引用的其他 pub（grep `panel_clipboard.` 看 main 全部引用，全部保留）。
- 推荐设计（兼顾「旧 main 直接能用」与「集成后最顺」）：
  - `hit` 返回值体系：
    * 行复制主区：`100 + slot_or_index`（**严格沿用你读到的现有 `hit`/`click`/`main` 行 id 映射语义**，保证 main 的 `100 + cl_sel` Enter 路径和你画的选中行一致——读现有 `hit`/`click` 实现，确认它现在把 `id` 映射到 `filter_ids` 的第几项，不要改成会错位的新含义）。
    * 过滤分段 track：可以返回 `1`（触发 main 的 `next_filter` 循环，零接线可用），**更好**是返回 `50 + k`（k=0..3 对应固定 filter，写进契约让 integrator 在 main 里加 4 行直接设 `cl_filter = k`）。为安全，未接线时 `click` 对 `50+k` 也本地执行正确切换或无操作返回，绝不误复制。请在契约里给 integrator **精确的 main.blood 小补丁**（预计 5–10 行）：让固定过滤 tab 点击直接选对应 `filter`、让 pin 点击不关闭面板、让 Enter 复制后关闭。
    * pin 按钮：`200 + slot`（`click` 里调用 `tidebar.clipboard.toggle_pin(mut h, 对应item.id)` 直接翻转 pin，返回 `2` 表示「已修改历史但不要关面板」；普通复制行返回 `1` 表示「已复制，关闭面板」）。在契约要求 integrator 把 main 里 `let _ = panel_clipboard.click(cid, ...)` 改为按返回值决定是否 `sm_close`（返回 `1` → 关，返回 `2` → 保持打开）。旧 Enter 路径 main 已经显式 `sm_close = true`，不受影响。
- W/H 建议：做 **Smooth 双栏布局**（左列表 + 右详情预览）时把 `W = 720.0`、`H = 500.0`（或 `700×480`），视觉上限高、接近 `clipboard.jpg`；若做双栏会让行宽过窄或集成复杂，也可做「单栏 + 底部预览卡」`W = 560 H = 560`。**强烈推荐双栏 `W=720 H=500`**（屏幕 @150% 1138×711 DIP 完全放得下：窗口约 800×628 DIP），在契约显著位置写明最终 `W/H` 供 integrator 更新 `verify-panels.py` 的 `PANELS` 期望尺寸。

## 视觉要求（Smooth `clipboard.jpg` 还原要点）
1. **顶部行**：左侧搜索框（宽 ~52–58% 面板宽，`p.tile` 圆角底，左画放大镜矢量图标（细圆环+斜线），placeholder `搜索剪贴板内容…` 或当前 query + accent 光标）；右侧**分段过滤轨道**（`全部` `图片` `文本` `文件` 四段，连续 `p.tile` 圆角胶囊底，选中段内嵌滑块 `with_alpha(p.text, 32)` 或 accent 20% 底 + `p.text` 文字，未选 `p.dim`，无描边）。
2. **列表区（左栏）**：小标题 `固定`（`pinned` 项数 >0 时显示 `固定 N`）/ `最近` 分组小字（11pt `p.dim`）；行（行高 ~52，圆角行底柔和，选中行有清晰但不刺眼的 accent 1px 细环或柔底 + 左侧强调）：左侧 **34×34 圆角图标座**——
   - 纯色色值条目（`it.color != ""`）：画**真实颜色方块**（`tile_swatch_color` / `color_hex` 转成 `0xFF000000 | hex` ARGB，`rr` 圆角填该色）！这是 Smooth 剪贴板的标志性细节；
   - 链接条目（`it.link != ""`）：画链接符号（两段小椭圆环或干净字符 `🔗` 不用 emoji 用几何/简单符号 `≡`/`链` 字符，或画两个小 `rrs` 环交叠）+ 柔和 accent 淡底；
   - 图片条目（kind==1）：画相框小图标（圆角外框 + 小太阳圆 + 折角山形三角）；
   - 文件条目（kind==2）：画文件/文件夹小矩形图标 + 文件名（取首行 path 的 basename）；
   - 普通文本：柔和底块 + `Aa`（13pt semibold `p.dim`）。
   - 中间列：标题/预览第一行 `12.5–13pt p.text` 截断；第二行 `10pt p.dim` 来源名（basename）+ ` · ` + 相对时间（`刚刚`/`N 分钟前`/`N 小时前`，本文件写纯 helper `rel_minute(now, stamp)`）。
   - 右侧：`pinned` 时画一个小 pin 标记（accent 小圆点或菱形）+ × 关闭圆钮（或固定 pin 可点热区 `200+slot` 与 ×（若有删除 bridge/`remove`）——`clipboard.remove(mut h, id)` 已存在！所以 `×` 可以直接调 `remove` 并返回 `2` 不关闭面板！把 pin 和 × 两个动作区都做进一行右侧，互不重叠，hit 先判按钮再判行）。
3. **详情预览面板（右栏，跟随 `sel`/`cl_sel` 对应过滤列表第 sel 项）**：
   - 大卡底（`p.tile` 或 `with_alpha(p.text, 14)`，圆角 16）；中央大号类型图标/色块（色值条目画大色块 `64×64` + 下方 `#RRGGBB` 文字 `14pt bold p.text` 可复制；链接条目画大链接圆标 + 域名/链接 `13pt p.text` + 复制提示；文本条目画 `Aa` 大图标 + 预览正文 2–4 行自动折行/截断；图片画相框大图标 + 尺寸字节 KB/MB 标签；空列表画柔和空态图标 + `暂无剪贴板记录`）。
   - 底部主按钮：一整块 accent 实心圆角按钮（高 34，圆角 12），文字「复制」或「粘贴 / 复制」`p.on_accent` 13pt semibold 居中 → 点击就是复制该行（返回复制 id）。旁边或下方 2 个小图标按钮：`固定/取消固定`（对应该行 `200+slot`）和 `删除`（对应 `remove` id）。所有按钮命中区与绘制对齐、写测试验证。
4. **底部 keycap 键帽条**：左侧画 3–4 个「键帽」（小圆角灰底矩形高 18、内文字 9pt `p.text`，如 `Enter` `Esc`）+ 右侧 `p.dim` 标签（只写真正生效的：`Enter 复制`、`Esc 关闭`；如果你的 `Ctrl+P`/`Delete` 需要 integrator 补键盘分支，可以在契约里写可选补丁并在未接线时不画那个键帽，避免假提示）。右侧 `N 项`（`p.dim`）。
5. 所有绘制元素中心在 `[0,W]×[0,H]` 内；`fit_text`（本文件已有）截断不越界；浅深色都协调（用 `p.tile/p.text/p.dim/p.faint/p.accent/p.on_accent` 不硬编码白黑）。

## 测试与交付
- ≥ 14 条 `test "panel_clipboard ..."`：整体布局各分区 bbox 不重叠且在面板内；搜索与过滤轨道点击区分离；行主区/pin/×/主按钮 `hit` 与绘制对齐且 `click` 对 pin（`toggle_pin` 后 `h` 的 pin 状态翻转）与 ×（`remove` 后 item 消失）语义正确；复制行仍调 bridge 的逻辑拆成纯 id→目标映射测试（**单测里绝不真写系统剪贴板**——把「选择哪一项 item_id」与 bridge 写分离成纯函数 `action_item_id(...)` 供测试，复制动作测试只验证映射不执行 bridge 写）；颜色方块色值解析（`#FF0000` → `0xFFFF0000` 或模块既定格式）、空态、相对时间。
- `blood test -k panel_clipboard` 全绿、`blood check` ok、全量 `blood test` 全绿（现有测试若依赖旧几何/id，按合理方式更新但保持 main 兼容签名）。
- 写 `E:/CodingXM/Tidebar/.collab/wave2/CONTRACT-VIS-CLIPBOARD.md`：最终 `W/H`、所有 `hit` 返回 id 与 `click` 返回值语义、给 integrator 的精确 `main.blood` 小补丁片段（过滤分段直接选 k、pin/删除 `ret==1` 才关面板、可选键盘 Ctrl+P/Delete）、对 `verify-panels.py` 的同步项；`status/vis-clipboard.md` 记录；子工作树分支 commit 仅 `src/panel_clipboard.blood`；worker_done 简明回报。目标 40 分钟内。
