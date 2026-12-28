这是你（B7 i18n worker）的后续小任务（同一工作树 `C:/Users/18225/orca/workspaces/Tidebar/s7-settings-edit`）。你的 B7b 已合入 main。先 `git status` 确认干净，`git merge main` 对齐最新 main（快进/干净合并）。

# B7c：把 `Quick` 与 `Notify` 面板也接上多语言 `*_draw_lang`（G-03 面板文案第二块，与 B7b 完全同一模式）
状态文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/status/b7c-panels-i18n.md`
契约文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-PANELS-I18N2.md`

## 严格文件边界（只允许这 3 个文件；不碰 `main.blood`、`panel_home.blood` 或任何其它模块）
- 修改 `src/panel_i18n.blood`（你自己的模块：追加 `quick`/`notify` 所需文案函数，**不破坏你已交付的 Home 函数和 17 条测试**）
- 修改 `src/panel_quick.blood`（已核实当前没有其他并行 worker 在写它：Pass 1 integrator 只调用 `panel_quick.draw` 不改它内部；S5c 已合并完成。新增 `draw_page_lang` / `draw_lang` 保留旧 `draw`、`draw_page` 签名不变）
- 修改 `src/panel_notify.blood`（已核实当前无人写它：新增 `draw_lang` 保留旧 `draw` 签名不变）
**注意 `panel_quick` 的 `hit`/`click` 行为与 id 绝不能改！只改显示文字标签，几何/坐标/按钮 id 一字不动**（这样 `verify-panels.py` 点击 `(293,155)` 剪贴板磁贴、`verify-panel-motion.py` 都 100% 不回归）。

## 先读
- 你自己的 `src/panel_i18n.blood`（语言索引常量与回退约定：`lang=-1` 默认中文原字符串不变，en/ja/ko/de/fr/es 七语言表风格）；
- `src/panel_quick.blood`：找出所有硬编码中文显示串（标题「快捷设置」、静音药丸「静音」/「已静音」、Wi-Fi/蓝牙/电源/剪贴板磁贴标题与副标题（副标题含 SSID/开关状态文字如「已关闭」「平衡」「历史记录」——**SSID 和电源计划名属于系统数据不要翻译**，只翻译 UI 固定词如「已开启/已关闭」「电源」等）、滑条「音量」标签、宫格「截图」「计时」「静音」「设置」、页脚「充电中」/「电源计划 · 」、第 2 页标题/返回「返回」等）。注意 `quick_ext.blood` 的 `tile_title`/`tile_subtitle` 是另一个模块（你不改它——第 2 页若调 `quick_ext.tile_title` 中文就保留并在契约诚实写明第 2 页磁贴标题由 quick_ext 提供暂未翻译，或者你自己为 9 个扩展磁贴写多语言标题表传入——**选简单诚实的：第 2 页标题和「返回」翻译，扩展磁贴内文字保留 quick_ext 原函数并在契约诚实记录**）。
- `src/panel_notify.blood`：找出硬编码中文（标题「通知」、「清除全部」、四态空态标题/说明、「授权读取通知」/「打开 Windows 通知设置」按钮、页脚「点击行打开应用 · × 清除单条」、`N 条` 计数后缀、「刚刚/N 分钟前」相对时间（读 `src/notify.blood` 的 `relative_time` 是外部模块不改它——若面板里调用 `notify.relative_time` 生成中文时间，就在 `panel_i18n` 写自己的 `rel_minutes_ago(diff_min, lang)` 或直接传已格式化的字符串保留中文时间并在契约注明；选简单：UI 固定标签翻译，时间字符串若来自 `notify` 模块就保持并在契约诚实注明限制））。

## 交付
1. 在 `src/panel_i18n.blood` 追加纯函数（7 语言与 Home 同一 `lang` 索引映射与回退规则）：`q_title/q_mute/q_unmute/q_bt/q_power/q_clip/q_history/q_on/q_off/q_vol/q_shot/q_timer/q_settings/q_charging/q_ext_title/q_back` 与 `n_title/n_clear_all/n_auth/n_open_settings/n_close/n_empty_title/n_empty_sub/n_unspec_title/n_unspec_sub/n_denied_title/n_denied_sub/n_unavail_title/n_foot` 等（名字简洁统一，参数写清）。≥ 12 条新测试（7 语言非空、`-1` 与中文默认串逐字相同、未知 lang 回退英文）。
2. `src/panel_quick.blood`：
   - 新增 `pub fn draw_lang(px: f32, py: f32, p: tidebar.palette.Palette, lang: i32)`（画第 1 页与 `draw` 相同布局但标签用 `panel_i18n`）和 `pub fn draw_page_lang(px, py, p, page: i32, mic_muted: i32, dark: bool, lang: i32)`（`page==0` 画第 1 页多语言含 `ID_MORE` 标签或「更多」翻译，`page!=0` 画第 2 页标签按你的范围处理）；
   - 旧 `draw(px,py,p)` 改为调 `draw_lang(px,py,p,-1)`（保证像素与之前一致——所有 `-1` 字符串严格等于原硬编码中文串，写测试断言中文默认串与字面字符串相等！）；旧 `draw_page` 同样委托 `draw_page_lang(..., -1)`（`page` 参数保留）。`needs` 保持与旧 `draw` 完全一致（不引入新 extern service！）。
3. `src/panel_notify.blood`：
   - 新增 `pub fn draw_lang(px, py, p, status, items, sel, scroll, hover, lang: i32)`（参数前 N 个与原 `draw` 完全同序末尾加 `lang`——先读 `panel_notify.blood` 的 `pub fn draw` 精确参数列表照抄再追加 `lang`）；旧 `draw(...)` 委托 `draw_lang(..., -1)`。`needs` 与旧 `draw` 完全一致。
4. ≥ 8 条面板侧测试（可放在各 panel 文件里，验证中文默认与旧文本一致、英文模式下 `panel_i18n` 标签已替换而几何 rect 不变）。
5. `blood check` ok、`blood test -k panel_i18n`、`-k panel_quick`、`-k panel_notify` 全绿（不跑全量/build/GUI）。
6. `CONTRACT-PANELS-I18N2.md`：给 integrator 把 `main.blood` 里的 `panel_quick.draw`（或 `draw_page`）与 `panel_notify.draw` 调用替换为多语言 `draw_lang` 的精确行（未接 B7 菜单语言变量时传 `set_lang` 或 `-1`，说明 `-1` 像素不变），并列明诚实边界（哪些副标题来自系统或子模块未翻）。commit 你的 3 个文件，worker_done 简明回报。目标 30 分钟。
