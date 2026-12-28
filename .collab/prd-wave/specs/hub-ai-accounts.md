你是 Tidebar PRD 冲刺的续作 worker（沿用你当前工作树 `C:/Users/18225/orca/workspaces/Tidebar/hub-main`，先 `git status` 确认干净后 `git merge main` 对齐最新 main——干净合并，若仅 `.collab` 文档冲突取 theirs 保留你的文件即可）。
**Integration Pass 1 integrator 正在独占 Tidebar GUI —— 禁止运行 `tidebar.exe`、禁止 GUI verify、禁止 `taskkill`、禁止模拟鼠标键盘！** 只跑 `blood check` 与 `blood test -k ai_accounts`。
只新建一个纯 Blood 文件；绝不 push/merge main。共享契约/status 写主工作树绝对路径 `E:/CodingXM/Tidebar/.collab/prd-wave/...`。Blood：`let` 可重赋值、无 `let mut`、`mut` 参数、无分号、`while`、顶层 `test`；含 `str` 的 struct 不加 `@derive(Copy)`。

# 任务：PRD `F-01` 剩余「多账户拆分」—— AI 用量多来源合并去重模型（`src/ai_accounts.blood`）
状态文件：`E:/CodingXM/Tidebar/.collab/prd-wave/status/hub-ai-accounts.md`
契约文件：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-AI-ACCOUNTS.md`

## 你的文件（只新建这一个纯 Blood 文件；零 extern service）
- `src/ai_accounts.blood`（namespace `tidebar.ai_accounts`，测试同文件）

## 先读（只读）
1. `src/ai_usage.blood`（`AccountUsage` struct 完整字段名、`parse_claude_statusline`、`parse_codex_usage`、`parse_t3_usage`、`parse_for_provider(provider, src, now_sec)` 各自返回什么、`with_label`/`provider_label` 函数、字段里是否带更新时间戳或只有窗口 reset 时间——把 `AccountUsage` 字段逐个列清后再设计合并规则！）以及 `src/panel_ai.blood`（当前 `panel_ai.draw` 怎么调 `load_local(0/1/2)` 渲染 3 个 provider 行的——读它的调用方式，让你的多账户合并结果也能被宿主方便地画成 N 行）；
2. 你自己的 `uwp_model.blood` 合并去重写法（保持简洁函数风格）与 Smooth `DESIGN.md`「Limits and faces」的账户合并行为思想（行为规格只读不抄代码：同一账户来自两个来源时合并为一个账户取更可信/更新的数据；T3 长时间未刷新的遗留源不显示；每个账户可标 provider/来源标签）。

## 交付：`src/ai_accounts.blood`（纯字符串输入解析与合并，**不在模块里直接读磁盘**，方便测试任意构造输入）
1. 定义「原始来源片段」输入：`SourceBlob { source_kind: i32, account_hint: str, raw: str, stamp_sec: i64 }`（`source_kind`：`SRC_CLAUDE_STATUSLINE=1, SRC_CLAUDE_FILE=2, SRC_CODEX=3, SRC_T3=4` 映射到你解析时调 `parse_for_provider` 的 provider id 或各自的 parse 函数——选择直接调用 `ai_usage.parse_claude_statusline(raw, now_sec)` / `parse_codex_usage` / `parse_t3_usage` 或 `parse_for_provider` 按返回类型一致的方式（它们都返回 `Option<AccountUsage>` 最整齐！读签名确认后用一个 `parse_blob(blob, now_sec) -> Option<AccountUsage>` 辅助分发））。
2. **合并去重规则**：
   - 每个 `SourceBlob` 解析出 `AccountUsage`（解析失败/无有效数据跳过不显示假数据）；
   - 归并 key：若 `blob.account_hint` 非空（例如显式账户名 `work`、`personal`），以 `provider_kind + ":" + lower(account_hint)` 作为账户唯一 key（**同一 provider 下不同 account_hint 就是拆分的多账户，必须分成两行！**）；若 `account_hint` 为空，用 `provider_kind` 作为默认 key（同 provider 未标账户名的合并为一行）；
   - 同 key 多来源合并：优先取 `stamp_sec` **更新**的那份数据（`stamp_sec == 0` 视为 `now_sec` 当前鲜度除非另有说明），若新的那份缺少 5h 或周窗口（按 `AccountUsage` 字段是否有值判定，读字段类型）而旧的里面有则用旧的补齐——保持简单：**取 `stamp_sec` 大者，若相等取排在前面的**（写清规则并测试）；
   - 每个合并后的行生成一个展示标签 `label`：有 `account_hint` 时用 `<provider_label> · <hint>`，否则用 `ai_usage.provider_label(...)`；
   - 返回 `Vec<AcctEntry>`（struct `AcctEntry { key_str: str, label: str, source_kind: i32, provider: i32, used_5h: i32, used_week: i32, reset_5h: i32, reset_week: i32 }` —— **字段全部从真实 `AccountUsage` 对应数值字段映射**！读准 `AccountUsage` 的字段名和含义（可能是已用百分比 used_5h_pct 或剩余百分比，**务必读 `AccountUsage` 字段注释确认是「已用」还是「剩余」**，别弄反了导致 AI 面板显示反的！在注释里明确标出你的字段是已用还是剩余并与 `AccountUsage` 对齐））。排序按 `source_kind` 升序再 `label` 字典序（稳定确定性输出）。
   - `collect(blobs: Vec<SourceBlob>, now_sec: i64) -> Vec<AcctEntry>` 主函数。
3. **T3 过期源剔除纯函数**：`is_stale_source(blob: SourceBlob, newest_stamp_of_others: i64, now_sec: i64, max_age_sec: i64) -> bool`（若某来源 `stamp_sec > 0` 且比同组最新来源落后超过 `max_age_sec`（默认一天 `86400` 秒）则视为遗留缓存不显示——封装进 `collect` 或单独函数让调用方清楚，测试：早于最新来源 2 天的源被忽略、但**只有这一个来源**时仍显示（不能因为没有对比对象把唯一数据源杀掉）！）。
4. ≥ 20 条测试：同 provider 不同 hint 拆成 2 个账户、不同 provider 独立、同账户两个来源合并取更新者并正确映射字段（验证「已用 vs 剩余」方向没有反！）、解析失败源跳过、label 包含 hint、排序稳定、过期 T3 遗留源剔除且唯一源保留、空输入返回空列表。

## 契约（给 integrator）
写 `CONTRACT-AI-ACCOUNTS.md`：①纯模块无 bridge、无新 provide；②说明 `AccountUsage` 数值语义（已用/剩余百分比）与 `panel_ai` 显示方式的差异，给 integrator 一个**低风险接入路径**：提供 `main.blood` 在 AI 面板刷新处（每 5 分钟节流 + 打开 `cmd 289` 面板时）调用 `ai_usage.load_local(0/1/2)`（现有路径）构造 3 个 provider 的默认 `SourceBlob`（无 hint 时不拆分保持现状 3 行）+ 额外读 `%APPDATA%\Tidebar\ai-accounts.json`（若存在：用户可配置的自定义账户来源列表 `[{provider, label, path}]` 逐个读文件 parse 成额外账户）→ 用 `ai_accounts.collect` 汇总成账户列表传给面板展示（如果 `panel_ai` 当前只支持固定 3 行不接收外部列表，就给出最小 `panel_ai` 参数扩展建议或直接说明 AI 提醒 (`ai_remind` 已合入) 用 `collect` 结果做多账户提醒而面板行扩展列为下一步——诚实标注，给出在仓库外临时副本验证过 `blood check` 的提醒接线片段）。commit 仅你的新文件，worker_done 简明回报。目标 30 分钟。
