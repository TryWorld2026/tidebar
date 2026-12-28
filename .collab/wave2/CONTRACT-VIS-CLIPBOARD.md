# CONTRACT — Wave 3 VIS-CLIPBOARD：剪贴板面板 Smooth 化（owner: claude / Claude Code）

> 子工作树：`vis-clipboard`（分支 `TryWorld2026/vis-clipboard`，基线 `main@80905e3`，commit **`5cb7945`**）。
> **仓库内唯一改动**：`src/panel_clipboard.blood`（测试同文件）。共享路径：本契约 + `status/vis-clipboard.md`。
> 参考：`E:/tmp/smooth-repo/docs/images/clipboard.jpg`、`docs/QUALITY-TOKENS.md`（代码级质感 token）。
>
> **集成必读（3 件事）**
> 1. **面板 W/H 变化**：`460 × 520` → **`720 × 500`**（窗口 `540 × 648` → **`800 × 628` DIP**）。`verify-panels.py` 有 5 处硬编码尺寸需要同步（§6）。
> 2. **`src/main.blood` 需要一小段补丁**（§5，替换 `panel_id == 3` 鼠标点击分支约 6 行）：启用「点过滤段直接选对应 filter」、「pin/删除/详情按钮不关面板」、「详情卡主按钮/图标动作」。不补丁时旧 main 仍可编译运行：行复制与 Enter 路径照旧，过滤段与详情按钮暂时无响应，pin/× 会先修改历史再被旧逻辑关闭面板（不会误复制）。
> 3. `panel_clipboard` 的 `needs` **未新增**（`draw` 仍只需 `tidebar.bridge.Win, std.mem.Arena`；`click` 仍只需 `tidebar.bridge_clip.Native, std.mem.Arena`），main 现有 `provide` 无需改动。

## 1. 目标与结果

把朴素单栏列表升级为 Smooth 双栏剪贴板质感（对照 `clipboard.jpg` + `QUALITY-TOKENS.md`）：

- **顶部行**：左侧搜索框（`well_bg` 圆角底 + 矢量放大镜 + 占位「搜索剪贴板内容…」/ 当前 query + accent 光标）；右侧**分段过滤轨道**（`全部 / 图片 / 文本 / 文件` 四段连续 `track_bg` 胶囊底 + 选中段内嵌 `slider_bg` 滑块，无描边）。
- **左栏列表（404 DIP）**：`固定 N` / `最近` 分组小标题（随滚动进入/离开视野）+ 50 DIP 行（柔和 `card_bg` 行底；选中行 `with_alpha(p.accent, 26)` + 1px `with_alpha(p.accent, 90)` 细环）。每行：34×34 圆角图标座 —— **纯色条目画真实颜色方块**（`tile_swatch_color`/`color_hex` → `0xFF000000 | rgb`）、链接条目 accent 淡底 + 双胶囊链环矢量、图片条目 `well_bg` + 相框/小太阳/阶梯山形、文件条目 `well_bg` + 文件夹矢量、普通文本 `well_bg` + `Aa`（13pt semibold `p.dim`）；中间两行：标题 13pt semibold `p.text` + 副行 `来源 basename · 相对时间`（10.5pt `p.dim`，中文 `rel_minute`）；右侧 **pin 圆点**（未固定 faint 环 / 已固定 accent 实心点 + 柔光）与 **× 删除圆钮**（柔和圆底 + `×`）。
- **右栏详情预览卡（264 DIP）**：`card_bg` 圆角 18 大卡 + 1px `line_bg` 淡线；顶部 64×64 大预览（色块 + accent 柔光 / 链环 / 相框 / 文件夹 / `Aa`）；其下为 `#RRGGBB`（14pt bold）+ `R/G/B` 行、或域名（14pt semibold）+ 完整 URL、或「图片 + 大小」、或文件名 + 文件数、或**最多 4 行自动折行**正文（`wrap_text`，按空格回退换行，末行截断加 `…`）；`来源 · 时间` 元信息行；**底部实心 accent 主按钮**（236×36，r12，「复制」/「复制色值」/「复制链接」`p.on_accent` 13pt semibold；图像/文件显示禁用态「仅文本可复制」，`well_bg` + `p.dim`，不可点）；下方 2 个 32×32 图标按钮：**固定/取消固定**（`well_bg` / `with_alpha(p.accent, 40)` + pin 标记）与**删除**（垃圾桶矢量）。
- **底部**：3 组键帽（`↑↓` 选择 / `Enter` 复制 / `Esc` 关闭，`well_bg` 圆角键帽 + 1px `line_bg` + 9pt `p.text`）+ 右侧 `N 项`（10.5pt `p.dim`）。只画 main 真实生效的按键（未接线的不画，避免假提示）。
- **空态**：左栏（无记录 / 搜索无结果）与右栏详情卡各有柔和图标座 + 「暂无剪贴板记录」/「没有匹配的记录」+ 提示。
- 所有形状/文字中心在 `[0, 720] × [0, 500]` 内；全部颜色走 `p.text / p.dim / p.faint / p.accent / p.on_accent / p.dark` + token 助手，浅深色通用。

## 2. 尺寸与几何（**W/H 已变更**）

`W = 720.0`，`H = 500.0`，`PAD = 20.0`。窗口约 `800 × 628` DIP（`max(fit 376, 720) + 80` × `56 + 60 + 500 + 12`），在 @150% `1138 × 711` DIP 屏幕内完整显示。

| 区块 | 常量（panel-local DIP） | 值 / 说明 |
| --- | --- | --- |
| 顶栏 | `HEAD_Y=16, HEAD_H=36` | 搜索框 `x 20..428`（`SEARCH_W=408`）；过滤轨道 `x 440..700`（`TRACK_X=440, TRACK_W=260`，`SEG_W=65 ×4`，滑块内缩 `SEG_INSET=3`） |
| 左栏列表 | `PAD=20, LIST_Y=68, LIST_W=404, LIST_BOTTOM=456` | 列间隙 `COL_GAP=12` |
| 分组标题 / 行 | `GROUP_H=22, ROW_H=50, ROW_PITCH=55, ROWS=6` | `visible_rows() == 6`；最坏（2 个分组标题 + 6 行）`68 + 44 + 5×55 + 50 = 437 ≤ 456` |
| 行内 | 图标座 `x+10, 34×34`；文字 `x+56, 宽 264` | pin 热区 `x∈[348,384)`（图标中心 `ROW_PIN_CX=366`）；× 热区 `x∈[384,424]`（中心 `ROW_DEL_CX=404`） |
| 详情卡 | `CARD_X=436, CARD_W=264, CARD_Y=68, CARD_H=388` | 底 `456` |
| 详情内容 | 预览 64×64 @ `y=96..160`；分隔线 `y=314`；元信息 `y=322` | 主按钮 `PRIMARY_X=450, PRIMARY_Y=350, 236×36`；动作按钮 `ACT_Y=400, 32×32`：pin `x=520..552`（中心 536），delete `x=584..616`（中心 600） |
| 页脚 | `FOOT_Y=462, FOOT_H=26, KEYCAP_H=18` | 键帽 + 标签左对齐，`N 项` 右对齐（`x = W - PAD - 120`, 宽 120） |

**分组标题流**（`item_top` / `row_at` / `draw` 三处严格一致，纯函数可测）：
- 过滤后 id 列表头部连续的 pinned 项构成前缀 `pfx`（`h.items` 固定项永远浮在最前）。
- `scroll == 0`：列表顶部先画一个 22 DIP 标题带 —— `pfx > 0` 画 `固定 N`，`pfx == 0` 画 `最近`；行 0 从 `LIST_Y + 22` 开始。
- 第一个未固定行（`pfx`，当 `0 < pfx < total`）前再插一个 22 DIP 的 `最近` 标题带（`scroll == pfx` 时它在顶部；`scroll < pfx` 时随行流出现在视口中间）。
- `pfx == total`（全部固定）只有 `固定 N`；分组标题带不是行（`row_at` 返回 -1）。
- `cl_scroll` 仍以**绝对过滤索引**计；由于 `ROWS=6` 固定且最坏也能容纳 6 行，main 现有 `cl_n / cl_vr / maxs` 滚动算法不用改。

## 3. 公共 API（兼容性清单）

**签名/语义保持不变（main 现有调用零改动可编译）：**

- `W`, `H`（值变为 720 / 500）, `PAD`
- `visible_rows() -> i32`（= `ROWS` = 6）
- `draw(px, py, p, h, query, filter, now_min, sel, scroll)` —— 9 参不变，`needs { tidebar.bridge.Win, std.mem.Arena }` 不变；`sel` 用于选中行高亮 + 详情卡跟随，`scroll` 以绝对过滤索引计（内部 `clamp_scroll`）。
- `hit(x, y, h, query, filter, scroll) -> i32` —— 6 参不变；**详情卡按钮在此路径下恒为 -1（inert）**，行/过滤段/pin/× 正常。
- `click(id, mut h, query, filter, now_min) -> i32` —— 5 参不变，`needs { tidebar.bridge_clip.Native, std.mem.Arena }` 不变；复制仍调用 `bridge_clip.Native.write_text`。
- 既有纯 helper 保留：`filter_name`, `kind_glyph`, `tile_swatch_color`, `basename`, `preview_text`, `preview_dim`, `preview_of`, `clamp_scroll`。
- 旧 `row_top(r)` / `row_at(y, scroll, total)` 被「分组标题感知」的版本替换（仅本文件测试引用，main 无引用）：`item_top(h, ids, idx, scroll)`、`row_at(h, ids, y_local, scroll)`。

**新增公共 helper（供接线、测试与后续模块复用）：**

- 交互：`hit_sel(x, y, h, query, filter, sel, scroll) -> i32`（带选中态命中，含详情卡按钮）、`action_item_id(h, query, filter, idx) -> u64`（纯 slot→item.id 映射）、`toggle_pin_at(mut h, query, filter, idx) -> i32`、`remove_at(mut h, query, filter, idx) -> i32`（纯历史变更，测试用，**不写系统剪贴板**）、`detail_index(sel, total) -> i32`（详情卡选中项夹取，空列表 -1）、`can_copy(kind, text) -> bool`。
- 常量：`ID_FILTER_BASE=50`, `ID_COPY_BASE=100`, `ID_PIN_BASE=1000`, `ID_DEL_BASE=1200`, `CLICK_NONE=0`, `CLICK_COPIED=1`, `CLICK_MUTATED=2`；几何常量见 §2（`segment_x(k)` 取第 k 段左缘）。
- 文本/标签：`fit_text`, `text_width`, `keycap_w`, `wrap_text`, `link_display`, `link_host`, `first_line`, `file_count`, `rel_minute(now, stamp)`（「刚刚 / N 分钟前 / N 小时前 / 昨天 / N 天前 / N 个月前」）、`rgb_text`, `row_title`, `row_subtitle`, `primary_label`。
- 主题 token 助手（不改 `draw.blood`）：`with_alpha(argb, alpha)`, `card_bg(p)`, `track_bg(p)`, `well_bg(p)`, `slider_bg(p)`, `line_bg(p)`, `swatch_argb(rgb)`。

## 4. 元素 id 与 `click` 返回值语义

行槽位 `idx` 一律是**绝对过滤索引**（`tidebar.clipboard.filter_ids(h, query, filter)` 的下标，与 main 的 `cl_sel` / `cl_scroll` 同义，0..199）。

| 元素 id | 命中区域 | 说明 | `click(id, ...)` 行为 / 返回 |
| --- | --- | --- | --- |
| `50 + k`（k=0..3） | 顶部过滤轨道第 k 段（`segment_x(k) .. +65`，y 16..52） | k = `FILTER_ALL=0` 全部 / `FILTER_IMAGE=1` 图片 / `FILTER_TEXT=2` 文本 / `FILTER_FILES=3` 文件 | 固定返回 `0`（不复制、不改历史；host 直接设 `cl_filter = k`） |
| `100 + idx` | 行主区（`x ∈ [20, 348)`，行 y 带内）；**详情主按钮**（仅 `hit_sel`，`sel ≥ 0`）命中时返回 `100 + sel`（仅在选中项可复制时命中） | 复制过滤列表第 idx 项 | 仅 `KIND_TEXT` 且 trim 后非空 → `write_text` 成功返回 `1`（`CLICK_COPIED`），否则 `0`（图像/文件/空文本不复制；桥失败也 `0`） |
| `1000 + idx` | 行 pin 热区（`x ∈ [348, 384)`）；**详情 pin 按钮**（`hit_sel` → `1000 + sel`，命中区 `x 520..552, y 400..432`） | 固定/取消固定 | `toggle_pin` 成功返回 `2`（`CLICK_MUTATED`，历史已改、**不要关面板**），无效返回 `0` |
| `1200 + idx` | 行 × 热区（`x ∈ [384, 424]`）；**详情垃圾桶按钮**（`hit_sel` → `1200 + sel`，命中区 `x 584..616, y 400..432`） | 删除条目 | `remove` 成功返回 `2`（`CLICK_MUTATED`），无效返回 `0` |

**为什么 pin/删除用 1000+/1200+ 而不是任务建议的 200+/300+**：`clipboard.MAX_ITEMS = 200`，行复制 `100 + idx` 的 id 域是 `100..299`；若 pin 用 `200 + idx` 会与 idx ≥ 100 的复制行冲突。改为 `100..299` / `1000..1199` / `1200..1399` 三段互不重叠（单测 `element id ranges stay disjoint` 断言）。

**`hit()` vs `hit_sel()`：**
- `hit(...)` = `hit_sel(..., sel = -1, ...)`：无选中态信息，**详情卡区域（含主按钮/pin/删除）全部返回 -1**，绝不猜测选中项（旧 main 直接安全：点详情卡无动作；行/过滤/pin/× 照常）。
- `hit_sel(...)` 额外接收 `cl_sel`，详情卡按钮精确解析为 `100+sel` / `1000+sel` / `1200+sel`（`sel` 越界时由 `detail_index` 夹到 `total-1`；`total == 0` 时全部 -1；`sel < 0` 等同 `hit`）。

**`click` 返回码：** `0` 无动作；`1` 已写入剪贴板（host 可关闭面板）；`2` 历史已变更（pin/删除，host 保持面板打开）。

## 5. 给 integrator 的 `main.blood` 精确小补丁（必做）

基线 `src/main.blood`（`main@80905e3`）的 `panel_id == 3` 分支在 **L2084–2138**（合并 wave2-integrate 后按 `else if panel_id == 3` 定位，结构相同）。`cl_n` 已用 `filter_ids(...).len()`、`cl_vr = visible_rows()`，Enter 路径 `click(100 + cl_sel, ...)` 的 id 映射**未变**——**这两处零改动**。

### 5.1 必改：鼠标点击分支（替换 L2121–2131 的 11 行为下列 17 行）

```blood
                    } else if ev.kind == 1 && in_panel {
                        let cid = tidebar.panel_clipboard.hit_sel(ev.x - pf_ev.rect.x, ev.y - pf_ev.rect.y, cl_hist, cl_query, cl_filter, cl_sel, cl_scroll)
                        if cid >= tidebar.panel_clipboard.ID_FILTER_BASE && cid < tidebar.panel_clipboard.ID_FILTER_BASE + 4 {
                            cl_filter = cid - tidebar.panel_clipboard.ID_FILTER_BASE
                            cl_sel = 0
                            cl_scroll = 0
                            repaint = true
                        } else if cid >= 0 {
                            let cl_ret = tidebar.panel_clipboard.click(cid, mut cl_hist, cl_query, cl_filter, mins)
                            if cl_ret == tidebar.panel_clipboard.CLICK_COPIED { sm_close = true }
                            let cl_n2 = tidebar.clipboard.filter_ids(cl_hist, cl_query, cl_filter).len().to_i32()
                            let cl_cs = tidebar.panel_clipboard.detail_index(cl_sel, cl_n2)
                            cl_sel = if cl_cs < 0 { 0 } else { cl_cs }
                            cl_scroll = tidebar.panel_clipboard.clamp_scroll(cl_scroll, cl_n2)
                            repaint = true
                        }
```

行为：
- `50..53` → 固定选 `cl_filter`（不再循环 `next_filter`），重置 `cl_sel/cl_scroll`，保持面板打开。
- `100+idx`（行主区或详情主按钮）→ `click` 尝试复制；**仅 `ret == 1` 关面板**；`ret == 0`（图像/文件不可复制、或选中项已是旧索引）不关面板。
- `1000+idx` / `1200+idx`（行 pin/× 或详情 pin/垃圾桶）→ `click` 修改历史返回 `2`，**保持面板打开**；随后夹取 `cl_sel` 到新列表范围并 `clamp_scroll`。
- 其余 `cid == -1`（搜索框/卡片空白/行间隙/标题带）→ 无动作。

### 5.2 Enter 路径（L2115–2119）：**保持原样，不用改**

```blood
} else if vk == 13 {
    if cl_n > 0 {
        let _ = tidebar.panel_clipboard.click(100 + cl_sel, mut cl_hist, cl_query, cl_filter, mins)
        sm_close = true
    }
}
```
`100 + cl_sel` 仍是行复制 id；`sm_close = true` 保持原语义（Enter 复制后关闭；`verify-panels.py` 的「Enter copies selection and closes」继续通过）。

### 5.3 可选：Delete 键删除（在 Enter 分支之后插入，`vk == 46`）

```blood
                        } else if vk == 46 {
                            if cl_n > 0 {
                                let _ = tidebar.panel_clipboard.click(tidebar.panel_clipboard.ID_DEL_BASE + cl_sel, mut cl_hist, cl_query, cl_filter, mins)
                                let cl_n2 = tidebar.clipboard.filter_ids(cl_hist, cl_query, cl_filter).len().to_i32()
                                let cl_cs = tidebar.panel_clipboard.detail_index(cl_sel, cl_n2)
                                cl_sel = if cl_cs < 0 { 0 } else { cl_cs }
                                cl_scroll = tidebar.panel_clipboard.clamp_scroll(cl_scroll, cl_n2)
                                repaint = true
                            }
                        }
```
说明：`vk 46` 当前剪贴板面板未占用；搜索输入走 `ev.kind == 9` 字符流，不与 Delete 冲突。**Ctrl+P 未提供**：`TbEvent { kind, x, y, wheel, pad }` 没有修饰键位，且 `P` 会被输入进搜索词；因此页脚也**不画** `Del`/`Ctrl+P` 键帽（仅 `↑↓ 选择 / Enter 复制 / Esc 关闭`，都与现有 main 行为一致）。若 integrator 接 `vk == 46`，可自行决定是否另加键帽（当前不画不算假提示）。

### 5.4 不补丁时的降级行为（供排期参考）

- 旧 main 的 `cid == 1` 分支永远不会命中（过滤段返回 50..53），点击过滤段无反应（不误触其他动作）；行复制（`100+idx`）与 Enter 正常；点 pin/× 会先被执行（历史确实变化）再被旧 `cid >= 100` 逻辑关闭面板；详情卡按钮返回 -1 无动作。**因此 §5.1 合并前不要直接发布剪贴板面板。**

## 6. `tools/verify-panels.py` 同步项（integrator）

面板尺寸变为 `720 × 500` → 期望窗口 `800 × 628` DIP（`PAD_X=40, PAD_Y=30, PILL_H=56, PREV_GAP=12`）。需改 5 处（本工作树按文件边界未改 `tools/`）：

1. 文件头 docstring（L7）：`540x648 clipboard` → `800x628 clipboard`。
2. `PANELS`（L53）：`("剪贴板历史", "clip", 460.0, 520.0),` → `("剪贴板历史", "clip", 720.0, 500.0),`。
3. 快捷设置跳转断言（L263）：`hit_jump = abs(w - 540.0) < 3.0 and abs(h - 648.0) < 4.0` → `hit_jump = abs(w - 800.0) < 3.0 and abs(h - 628.0) < 4.0`。
4. 同段 `close_panel(520.0)`（L266）→ `close_panel(500.0)`（`close_panel(panel_h)` 只在 Esc 失败时用高度算 bar 行位置；else 分支的 `468.0` 是快捷设置，保持）。
5. 剪贴板专项（L293/L295）：`wait_dip(540.0, 56.0 + 60.0 + 520.0 + 12.0)` → `wait_dip(800.0, 56.0 + 60.0 + 500.0 + 12.0)`；`bright_count(rc_c, X.scale_of(g_hwnd), 540.0, 648.0)` → `(..., 800.0, 628.0)`。

其余无需改：
- `tools/verify-panel-motion.py`：L378 `panel_dims("src/panel_clipboard.blood", 460.0, 520.0)` 会从源码正则解析 `pub const W/H`（自动得到 720/500）；可选把 fallback 默认值也改成 720/500。
- `tools/capture-showcase.py`：动态读取窗口尺寸，不改。
- `verify-panels.py` 的剪贴板流程（先 `clip` 一段探测文本 → 打开面板 → 断言亮像素 > 2000 → Enter 复制并关闭）语义不变；新双栏细节更多，亮像素只会更多。
- 面板截图后续变化：`panel-pad`/`docs/verify/m1/panel-clip.png` 等由 integrator 重拍。

## 7. 质感 token 对照（`docs/QUALITY-TOKENS.md`）

| 用途 | 暗色 | 浅色 | 代码 |
| --- | --- | --- | --- |
| 普通行底 / 详情大卡 | white 6.5%（alpha 16） | white ~47% 亮白卡 | `card_bg(p)`：`with_alpha(p.text, 16)` / `0x78FFFFFF` |
| 搜索框底 | white 6.5%（alpha 16，well） | black 8% | `well_bg(p)`：`with_alpha(p.text, 16)` / `with_alpha(p.text, 20)` |
| 行图标座（`Aa`/图片/文件夹）、详情图标块/空态图标座、动作按钮底、禁用主按钮、空态圆、键帽 | white 12%（alpha 30） | black 8% | `track_bg(p)`：`with_alpha(p.text, 30)` / `with_alpha(p.text, 20)`（在 `card_bg` 之上留一层对比，避免与卡片同值不可见） |
| 分段过滤轨道（含底部键帽/轨道同源） | white 12% | black 8% | `track_bg(p)` |
| 过滤选中滑块（实底，无描边） | white 16.5%（alpha 42） | white 88% | `slider_bg(p)`：`with_alpha(p.text, 42)` / `0xE0FFFFFF` |
| 分隔线 / 卡片淡线 / 键帽淡线 | white 9%（alpha 23） | black 8% | `line_bg(p)`：`with_alpha(p.text, 23)` / `with_alpha(p.text, 20)` |
| 选中行 | 10% accent 淡底 + 1px 35% accent 细环 | 同左 | `with_alpha(p.accent, 26)` + `rrs 1.0 with_alpha(p.accent, 90)` |
| 链接图标座 / 大链接块 | accent 42/44 | 同左 | `with_alpha(p.accent, 42)`（行）/ `44`（详情） |
| 主按钮 | 实心 accent | 实心 accent | `p.accent` + `p.on_accent` |
| 行 × 圆钮底 | white 9.4%（alpha 24） | 同左 | `with_alpha(p.text, 24)` |
| 颜色色块 | 真实色 | 真实色 | `swatch_argb(color_hex)` + 1px `with_alpha(p.text, 46)` 轻环 |

没有使用 `p.tile` 作普通行底/大卡底/轨道底；没有用 `p.faint` 画外框（`p.faint` 仅用于未固定 pin 环、未选中 × 与空态辅助文字/图标装饰）。`p.accent` 仅用于选中行/链接/主按钮/pin 激活/光标/选中分段外的少量焦点面积。因 `card_bg` 暗色 = alpha 16，卡片内部的块/按钮统一用 `track_bg`（alpha 30）而不是 `well_bg`，保证暗色下仍有层次。

## 8. 测试与验证（本 worker 范围：`blood check` / `blood test`，不跑 GUI/build）

- `blood check` → `ok: check`
- `blood test -k panel_clipboard` → **20/20**（`listed=0 picked=20 executed=20 passed=20 failed=0`）
- 全量 `blood test` → **439/439**（基线 424 − 旧 5 条 + 新 20 条；`listed=0 picked=439 executed=439 passed=439 failed=0`；最终对号见 `status/vis-clipboard.md`）
- 新增 20 条单测覆盖：整体布局分区不重叠/在面板内与最坏行容量；过滤分段命中 `50+k`、搜索框/轨道外 inert；行主区/pin 区/× 区命中与间隔/标题带不命中、过滤与滚动下绝对索引映射；`item_top`/`row_at` 分组标题流（固定/最近、滚动进圈、全固定）；pin/删除纯 helper 的 `toggle_pin`/`remove` 历史变化与返回码 `2`；`action_item_id` 过滤/关键词/越界映射（**不触发剪贴板写入**）与 `can_copy`；详情按钮经 `hit_sel` 映射 `100+/1000+/1200+sel`、旧 `hit` 下 inert、禁用态、夹取与空列表；颜色解析（`#rgba`/hex/rgb/hsl → `0xRRGGBB` → `0xFFRRGGBB`）与 `rgb_text`；相对时间中文；链接/文件标题与 `rows_title`/`row_subtitle`/`primary_label`；`fit_text`/`preview_*`/`text_width`/`keycap_w`；`wrap_text` 空格回退换行/硬切/最大行省略；`with_alpha` 与 token 助手（暗/浅 Palette）；`detail_index`/`clamp_scroll`；页脚键帽总宽不与计数重叠；id 区间互不重叠；`filter_name`/`kind_glyph`/`basename`。

## 9. 已知限制 / 说明

- **复制能力边界**：`bridge_clip` 只有 `write_text`；`KIND_IMAGE` / `KIND_FILES` 行与详情主按钮不复制（返回 0 / 主按钮禁用态「仅文本可复制」）。旧版对图像/文件行的点击行为也是返回 0；差异只在旧 main 会无条件关面板，新补丁下保持打开（更诚实）。
- **详情卡按钮依赖 `hit_sel`**：旧 6 参 `hit` 无 `sel`，故详情卡整体 inert；main 按 §5.1 换用 `hit_sel` 后全部可用。
- **分组标题不改变滚动容量**：`ROWS=6` 为最坏情况（两个标题 + 6 行 = 356 < 388）设计；`cl_vr=6` 与 `visible_rows()` 保持一致，main 的 `maxs = cl_n - cl_vr` 不需要改。
- **长英文单词折行**：`wrap_text` 优先在最近空格断行（不会把 "world" 拆成 "worl/d"），单 token 超过行宽才硬切字符。
- **光标宽度**：搜索栏光标位置用 `text_width` 的 CJK/拉丁近似宽度（无字体度量接口）。
- **`p.dark` 读取**：token 助手直接读 `p.dark` 区分浅深色（`blood check` 已通过）。
- 未运行任何 GUI / `dist/tidebar.exe` / `taskkill` / `blood build`（遵循 Wave 3 约束，实机截图与 `verify-panels` 由 integrator 执行）。
