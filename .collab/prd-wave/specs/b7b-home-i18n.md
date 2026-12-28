你是 Tidebar PRD 冲刺的并行子工作树 worker（续作任务，沿用你当前工作树）。**Integration Pass 1 integrator 正在独占运行 Tidebar GUI 测试 —— 你绝对禁止运行 `tidebar.exe`、禁止 GUI verify、禁止 `taskkill`、禁止模拟鼠标/键盘到系统！** 验证只用 `blood check`、`blood test -k <你的模块>`（优先 -k，除非临时无冲突否则不跑全量血 test）以及纯内存/纯文件/纯注册的只读探针。
先在工作树 `git status` 确认干净后 `git merge main`（与最新 main 干净合并对齐）。
只改/新建分配给你的文件；绝不 push/merge main。共享契约/status 写主工作树绝对路径 `E:/CodingXM/Tidebar/.collab/prd-wave/...`。Blood：`let` 可重赋值、无 `let mut`、`mut` 参数、无分号、`while`、顶层 `test`；含 `str` 的 struct 不加 `@derive(Copy)`。

# B7b：G-03 面板内部文案多语言落地第一块 —— Home 面板多语言渲染入口 `home_draw_lang`（问候语/标签/空态/按钮随语言切换）
状态文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/status/b7b-home-i18n.md`
契约文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-HOME-I18N.md`

## 你的文件边界（只允许这两个；不改 `i18n.blood`、`main.blood` 或其它任何 `panel_*`）
- 新建 `src/panel_i18n.blood`（namespace `tidebar.panel_i18n`：Home/通用面板文案双语/多语查表纯模块 + 测试）
- 修改 `src/panel_home.blood`（允许改它：新增 `home_draw_lang` 支持传入 `lang: i32`，保持现有 `home_draw` 与所有旧签名**完全兼容不变**（旧 `home_draw` 内部调 `home_draw_lang` 传默认中文语言 id，保证 Integrator 现有 `home_draw` 调用不受影响，且视觉与之前像素级一致！））
共享：`CONTRACT-HOME-I18N.md`、`status/b7b-home-i18n.md`（绝对路径写主工作树共享目录）。

## 先读
- 你自己的 `src/i18n_menu.blood`、`src/i18n_store.blood` 与 `src/i18n.blood`（i18n 语言索引 0..15 分别对应哪门语言、中文和英文分别是哪个索引——在测试与代码里用命名常量 `LANG_ZH`、`LANG_EN` 等映射到真实索引，先读 `i18n.blood` 里的语言表顺序确认，不要假设 0 是中文还是英文！）；
- `src/panel_home.blood`（你自己的上一版交付：找出所有硬编码中文显示字符串的位置：`greeting_for_min` 五档问候（深夜好/早上好/中午好/下午好/晚上好）、音乐卡空态「暂无正在播放的媒体」与提示、计时芯片「计时中 」/「计时器 · 未在计时」与 `5 min/15 min/Focus 25`（英文国际通用可保持或本地化）、三个 tab 名「剪贴板」「待办」「日程」、待办空态「待办已清空/暂无待办」与提示、剪贴板空态、日程空态「这一天还没有安排」/「今天还没有日程」、添加行占位「添加到今天：例如「午餐 13:00」」、周历周头 `一..日`（英文 Mon..Sun 等）和月份标题格式）。
- `src/notes.blood` / `src/panel_home` 自己的 `date_line`（日期行中文化，英文语言时用英文星期/月格式或统一简洁格式）。

## 交付 A：`src/panel_i18n.blood`（纯文案函数 + ≥ 16 条测试）
不依赖 `i18n.blood` 里可能缺的 key（i18n.blood 是 119 个固定 key，Home 很多短语不一定在 119 key 里），采用**内置多语言表 + 按 lang 索引取词**：至少覆盖 **中文（zh）、英文（en）、日文（ja）、韩文（ko）、德文（de）、法文（fr）、西班牙文（es）**（其余语言索引回退英文；若你方便支持 i18n 的 16 种全做表更佳，但优先保证这 7 种翻译自然地道不出错——自己用准确的常用 UI 翻译，例如德文「Guten Abend / Guten Morgen / Guten Tag」、法文「Bonsoir / Bonjour」、西班牙文「Buenas noches / Buenos días」）。
函数示例（命名一致写进契约）：
- `is_zh_like(lang)` 或 `lang_idx_of(lang)` 映射：`lang` 参数接受 `settings.lang` 的 0..15 索引（-1 表示跟随系统中文默认按中文或英文——默认 `-1` 走现有中文以保证 `home_draw` 原行为不变！）。
- `greet(hour, lang) -> str`（五档问候语在对应语言下的地道翻译）、`music_empty_title(lang)`、`music_empty_sub(lang)`、`timer_idle(lang)`、`tab_clip(lang)`、`tab_todo(lang)`、`tab_cal(lang)`、`todo_empty(lang)`、`todo_hint(lang)`、`clip_empty(lang)`、`cal_empty(lang)`、`add_placeholder(lang)`、`weekday_abbr(wd_iso: i32, lang)`（wd_iso 1..7 周一..周日 → 中文 `一`..`日` 或 `Mon`/`Tue` 等）、`month_title(y, m, lang)`（中文 `2026年12月`，英文 `December 2026` 或 `Dec 2026`，其他 `2026-12` 国际格式）、`date_line_lang(month, day, wd_iso, lang)`。
- ≥ 16 条测试：7 种语言问候语非空且互不串（抽查德/法/日/中各自含特征字符或相等预期字符串）、`lang=-1` 与默认中文 `LANG_ZH` 返回与旧函数完全一致（保证旧像素不变！）、未知语言回退英文、所有 weekday_abbr 在 1..7 非空 0/8 越界安全回退、month_title 各语言非空。

## 交付 B：`panel_home.blood` 加 `home_draw_lang`
- 新增 `pub fn home_draw_lang(px, py, p, state, board, today, mins, timer_label, clips, events, lang: i32)`（**参数表与现有 `home_draw` 前 10 个参数完全同序，末尾追加 `lang: i32`**）——内部绘制逻辑与 `home_draw` 相同，只是把上面那些硬编码中文串换成 `tidebar.panel_i18n` 对应函数（传 `lang`）；`draw` 内部子函数（`draw_music_card`/`draw_clip_list`/周历/agenda 等私有绘制函数）按需加 `lang` 参数传递（全部 priv 内部函数随便改签名！）。**特别注意性能/不变性**：当 `lang` 为默认中文（`-1` 或 `LANG_ZH`）时，所有字符串必须与现有硬编码中文**逐字相同**（这样旧测试与当前 `home_draw` 视觉完全不变！）。
- 旧 `pub fn home_draw(...10参数)` 保留原签名，内部改为 `home_draw_lang(..., -1)` 调用；兼容旧 `draw(...8参数)` 继续调 `home_draw` 不动。旧 29 条测试必须全数通过不改动其断言（除非纯私有内部签名变化）。
- ≥ 6 条新测试验证 `home_draw_lang` 的英文分支文案函数与几何仍在 `[0,W]×[0,H]`（可用纯布局检查或 helper）。

## 契约与验证
- `blood check` ok、`blood test -k panel_home`（旧测试全过 + 新测试全过）与 `-k panel_i18n` 全绿。
- `CONTRACT-HOME-I18N.md` 给 integrator 精确的 `main.blood` 最小替换片段：在 `panel_home.home_draw(...)` 调用处把 `tidebar.panel_home.home_draw(...)` 换成 `tidebar.panel_home.home_draw_lang(..., lang_var)`（给出 `lang_var` 来源：main 里的语言设置变量——如果 S7b/B7 的语言推送还没接线，`lang_var` 暂用从 `settings` 读到的 `set_lang` 或 `-1`，写明如何让默认 `-1` 时像素 100% 不变）。commit 你的两个文件，worker_done 简明回报。目标 30 分钟。
