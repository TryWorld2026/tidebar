你是 Tidebar PRD 冲刺的续作 worker（沿用你当前工作树 `C:/Users/18225/orca/workspaces/Tidebar/s7-settings-edit`，先 `git status` 确认干净后 `git merge main` 对齐最新 main——若仅 `src/panel_i18n.blood` 或分支合并有冲突（你自己的 B7b/B7c 都已合入 main，merge main 应干净快进合并），确保合并后你的 B7c 新函数都在）。
**现在处于 CPU 静默窗口（约 10 分钟）**：禁止运行全量 `blood test`/`blood build`；只跑 `blood check`（轻量检查一次）和 `blood test -k <你的模块>`（小范围）。禁止 `tidebar.exe`、GUI verify、`taskkill`、模拟鼠标键盘。
只改分配给你的文件；绝不 push/merge main。共享契约/status 写主工作树绝对路径 `E:/CodingXM/Tidebar/.collab/prd-wave/...`。Blood：`let` 可重赋值、无 `let mut`、`mut` 参数、无分号、`while`、顶层 `test`；含 `str` 的 struct 不加 `@derive(Copy)`。

# 任务：`Timer` 与 `AI 用量` 面板多语言 `draw_lang` 变体（G-03 面板文案第三块，与 B7b/B7c 同模式）
状态文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/status/b7d-timer-ai-i18n.md`
契约文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-TIMER-AI-I18N.md`

## 严格文件边界（只允许这三个文件；不碰 `main.blood` 或任何其它文件）
- `src/panel_i18n.blood`（你自己的模块：追加 `tm_*`（timer）与 `ai_*`（AI 用量）文案函数，保留你已交付的 Home/Quick/Notify 全部函数与测试不变！）
- `src/panel_timer.blood`（新增多语言绘制入口，旧 `draw`/`hit`/`click` 签名与 id 完全不变）
- `src/panel_ai.blood`（新增 `draw_lang`，旧 `draw`/`hit`/`click` 签名与 id 完全不变）
已核实当前没有任何其他 worker 在写 `panel_timer.blood` 和 `panel_ai.blood`（Pass 1 只调用它们现有 draw 不改文件）。

## 先读
- 你自己的 `src/panel_i18n.blood`（语言索引与回退规则：`lang=-1` 中文默认且所有字符串逐字等于原硬编码中文！）
- `src/panel_timer.blood`（`draw` 精确签名与 `needs`、`tm_tab` 标签如「倒计时」「番茄钟」、按钮文字「开始」「暂停」「继续」「重置」「+5 分」「跳过」、预设标签「1 分钟」等——把固定 UI 文字列出并翻译，**时间数字 `mm:ss` 和进度比例不翻译**）；
- `src/panel_ai.blood`（`draw` 精确签名与 `needs`、标题「AI 用量」、空态文字（「暂无数据/未找到用量数据」之类，读代码看实际中文串）、账户/窗口标签「5 小时」「本周/每周」、预测标签 `forecast_label`（在 `ai_usage.blood` 外部模块不改——固定 UI 标题/标签/页脚提示翻译，预测状态词若来自 `ai_usage.forecast_label` 就在 `panel_i18n` 写自己的多语言映射函数 `ai_forecast_label_for(status_or_pct, lang)` 或保持预测词原样并在契约诚实注明，选最简单且不破坏 `panel_ai` 内部判断逻辑的：`draw` 内部调用 `ai_usage.forecast_label` 显示状态词时改为调你自己的 `panel_i18n.ai_forecast_label(forecast_status_code, lang)`——读 `panel_ai` 怎么调 `forecast_label` 看它是传 status 码还是字符串，按真实类型传！））。

## 交付要求
1. `panel_i18n.blood` 追加 `tm_*`（约 12–15 个）与 `ai_*`（约 8–12 个）七语言文案函数（zh/en/ja/ko/de/fr/es，规则与 B7b 相同：`-1` 或中文返回与原硬编码串逐字一致的值，未知 lang 回退英文）。≥ 8 条纯函数测试（`-1` 与原中文相等、英文等语言非空且关键标签确实切换）。
2. `panel_timer.blood`：
   - 新增 `draw_lang`（参数表在原 `draw` 末尾追加 `lang: i32`，其余参数顺序类型与 `draw` 完全一致；`needs` 与 `draw` 完全一致）；内部绘制标签替换为 `panel_i18n.tm_*`；新增内部 `draw_lang` 时所有按钮/控件的 **rect 和 id 一字不改**（`hit`/`click` 不动！）；
   - 旧 `draw` 改为调 `draw_lang(..., -1)`。
3. `panel_ai.blood`：
   - 新增 `draw_lang`（原 `draw` 参数末尾加 `lang: i32`，`needs` 一致；若 `draw` 需要 AI 数据 bridge 读盘，`needs` 不变）；标签替换为 `panel_i18n.ai_*`；
   - 旧 `draw` 委托 `draw_lang(..., -1)`。
4. 测试：保持原有测试全部通过；新增 ≥ 8 条测试验证中文默认分支标签与字面中文相同、英文分支采用英文标签、几何/命中参数未变。
5. 验证（遵守静默窗口）：`blood check` ok；`blood test -k panel_i18n`、`-k panel_timer`、`-k panel_ai` 全绿。**不跑全量 test/build**。
6. `CONTRACT-TIMER-AI-I18N.md`：给出 integrator 把 `main.blood` 中 `panel_timer.draw`（看是否多参数 `tm_tab, tm, pm, mono_ms` 等）与 `panel_ai.draw` 调用替换为 `draw_lang` 的精确片段（`lang` 传 `-1` 像素不变，接上 B7 `cur_lang` 后传 `set_lang`）；列明诚实边界（未翻译的子模块标签）。commit 你的 3 个文件，worker_done 简明回报。目标 25 分钟。
