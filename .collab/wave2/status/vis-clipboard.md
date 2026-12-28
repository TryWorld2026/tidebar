# Wave 3 · 剪贴板面板 Smooth 化 — Claude Code 状态

- 工作树：`C:/Users/18225/orca/workspaces/Tidebar/vis-clipboard`，分支 `TryWorld2026/vis-clipboard`，基线 `main@80905e3`。
- 单写者：仅 `src/panel_clipboard.blood`（测试同文件）。共享：`CONTRACT-VIS-CLIPBOARD.md`、本文件。
- 状态：**已提交（`5cb7945` `feat(clipboard): Smooth two-column clipboard panel (720x500)`），工作树干净，准备回报**。`blood check` ok、`blood test -k panel_clipboard` 20/20、全量 `blood test` 439/439；未跑任何 GUI / `dist/tidebar.exe` / `taskkill` / `blood build`。

## 改动摘要

- 文件：`src/panel_clipboard.blood`（唯一改动，约 1529 行；旧 368 行）。
- 尺寸：**`W = 720.0`，`H = 500.0`**（原 460×520；窗口 540×648 → 800×628 DIP，@150% 1138×711 屏幕可完整显示）。
- 布局：顶部搜索框（`x 20..428`）+ 分段过滤轨道（`x 440..700`，`全部/图片/文本/文件` 四段各 65）；左栏列表 `404`（`固定 N` / `最近` 标题带 + 6 行 × 50 高、行距 55）；右栏详情卡 `264 × 388`（64 预览块、`#RRGGBB`/域名/文件/4 行折行正文、元信息、236×36 accent 主按钮、2 个 32×32 图标动作）；页脚 3 组键帽 + `N 项`。
- token：按协调者补充与 `docs/QUALITY-TOKENS.md` 新增 `card_bg / track_bg / well_bg / slider_bg / line_bg`（读 `p.dark` 区分浅深）；普通行底/详情大卡用 `card_bg`（不再用 `p.tile` 铺底），分段轨道 `track_bg` + 选中滑块 `slider_bg`，选中行 `with_alpha(p.accent, 26)` + 1px `with_alpha(p.accent, 90)` 细环，主按钮实心 `p.accent` + `p.on_accent`。
- 行图标座（34×34）：纯色真实色块（`color_hex` → `0xFF000000|rgb`）、链接 accent 淡底 + 双胶囊链环、图片相框+太阳+阶梯山、文件文件夹、文本 `well_bg` + `Aa`。
- 交互 id：过滤段 `50+k`；行复制/详情主按钮 `100+idx`；pin `1000+idx`；删除 `1200+idx`（避开 `100..299` 与 `MAX_ITEMS=200` 的碰撞）。`click` 返回 `0/1/2`（无动作/已复制可关/历史已改勿关）。
- 兼容：`W/H/visible_rows/draw/hit/click` 签名与 `needs` 全部未变（main 现有调用零改动可编译）；新增 `hit_sel(...)` 供接线后启用详情卡按钮；新增纯 helper `action_item_id / toggle_pin_at / remove_at / detail_index / can_copy / rel_minute / wrap_text / link_display / link_host / first_line / file_count / rgb_text / row_title / row_subtitle / primary_label / fit_text / text_width / keycap_w` 及布局/ID 常量。

## 关键决定 / 取舍（均写入契约）

- **pin/删除 id 用 1000+/1200+ 而非 200+/300+**：`clipboard.MAX_ITEMS = 200`，复制 id `100+idx` 最大到 299，200+ 会冲突。
- **`hit` 保持 6 参兼容、详情按钮 inert；`hit_sel` 新增 `sel` 参数**：旧 `hit` 不知道 `cl_sel`，若在详情区猜测选中项会复制错行；contract §5.1 给 integrator 精确 6 行替换补丁（过滤段直接选 k、hit_sel、ret==1 才关、pin/删除后夹取 sel/scroll）。
- **Enter 路径不改**：`100 + cl_sel` 语义保持；旧 main 的 `sm_close = true` 保留（`verify-panels` 的 Enter 复制并关闭继续通过）。
- **分组标题在行流内**：`item_top / row_at / draw` 共用同一规则（`固定 N` 在 scroll=0 顶部，`最近` 在首个未固定行前）；`ROWS=6` 保证最坏（2 标题 + 6 行 = 356 < 388）不挤掉行，main 的 `cl_n / cl_vr` 滚动数学不用改。
- **图像/文件不可复制**：`bridge_clip` 只有 `write_text`；详情主按钮显示禁用态「仅文本可复制」，`hit_sel` 返回 -1；行点击 `click` 返回 0（补丁后不关面板）。
- **Delete 键可选**：`TbEvent` 无修饰键位、`P` 会进搜索词 → 不提供 Ctrl+P；可选 `vk==46` 删除补丁写在契约 §5.3；页脚不画未接线的键帽（只 `↑↓/Enter/Esc`）。
- **折行**：`wrap_text` 优先最近空格回退（避免 "worl/d"），超长 token 硬切，超过最大行数末行加 `…`；详情正文最多 4 行。

## 验证

- `blood check` → `ok: check`
- `blood test -k panel_clipboard` → **20/20**（`listed=0 picked=20 executed=20 passed=20 failed=0`）
- 全量 `blood test` → **439/439**（`listed=0 picked=439 executed=439 passed=439 failed=0`；基线 424 − 旧 5 + 新 20）
- 未运行 GUI / `verify-*` / `blood build`（遵循 Wave 3 约束；实机截图与 `verify-panels.py` 更新由 integrator 负责，清单见契约 §6）。

## 交付物

- `src/panel_clipboard.blood`（子工作树分支 commit `5cb7945`，仅此文件：+1375 / −214）
- `E:/CodingXM/Tidebar/.collab/wave2/CONTRACT-VIS-CLIPBOARD.md`
- `E:/CodingXM/Tidebar/.collab/wave2/status/vis-clipboard.md`（本文件）
