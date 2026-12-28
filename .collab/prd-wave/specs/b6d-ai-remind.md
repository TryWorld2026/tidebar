这是你（B6 系列 worker）的下一棒（同一工作树 `C:/Users/18225/orca/workspaces/Tidebar/b6-start-plus`）。你的 B6c 已合入 main。先 `git status` 确认干净，`git merge main` 对齐最新 main（干净合并）。

# B6d：PRD `F-01`/`F-02` 剩余 —— AI 用量「快用完主动提醒一次 + 恢复提醒」与多账户标签纯模型（`src/ai_remind.blood`）
状态文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/status/b6d-ai-remind.md`
契约文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-AI-REMIND.md`

## 严格文件边界（只新建这一个纯 Blood 文件；零 extern service；不改任何现有文件！）
- `src/ai_remind.blood`（namespace `tidebar.ai_remind`，测试同文件；**不跑 GUI/tidebar.exe/taskkill/build**，只跑 `blood check` 与 `blood test -k ai_remind`）
共享：`CONTRACT-AI-REMIND.md`、`status/b6d-ai-remind.md`（绝对路径写主工作树共享目录）。

## 先读（只读）
1. `docs/PRD.md` 的 `F-01`、`F-02` 行（`F-01` 剩余：多账户拆分与快用完提醒；`F-02` 剩余：按阈值主动提醒一次与恢复提醒/动画）；
2. `src/ai_usage.blood`：读 `pub struct AccountUsage` 的全部字段（字段名！例如 provider/account 标识、5h 百分比、周百分比、重置时间、预测 verdict/标签函数名）、以及 `panel_ai.blood` 里「撑得住/有点紧/撑不到重置/已用尽」预测标签是怎么计算的（grep `撑` 在 `src/` 里找现成预测函数直接复用，别自己另发明不一致的预测算法！）。
3. 你自己的 `focus_link.blood` 里的 `once_reminder_due` 节流风格（保持一致）。

## 交付：`src/ai_remind.blood`
1. 纯状态 `AcctAlert { acct_key: u32, used_warn_armed: bool, exhausted_armed: bool, recover_armed: bool, last_warn_ms: i64 }`（每个账户一份独立状态，host 用 `Vec<AcctAlert>` 按账户 key 平行管理）+ 纯策略常量（默认阈值：已用 `>= 85%` 触发预警 `warn`、`>= 100%` 触发耗尽 `exhausted`、回落到 `< 75%`（窗口重置后用量下降）时若之前预警过触发「已恢复」提示一次 `recover` 并重新武装全部——**三档阈值做成可传参 `check_with_cfg(..., warn_pct: i32, rec_pct: i32)`，默认包装函数 `check` 传 85/75**）：
   - `check_one(mut st, five_pct: i32, week_pct: i32, now_ms: i64, warn_pct: i32, rec_pct: i32) -> i32`（5h 窗口和每周窗口取更紧急者判断 `max` 用量百分比（若 `week_pct < 0` 表示无数据忽略只用 5h）：返回动作码 `0=无, 1=快用完预警（达到 warn 档）, 2=已用尽紧急（达到 100/95 档）, 3=已恢复提醒（用量窗口重置回落）`）：
     - 优先级：`已用尽(2)` > `快用完(1)` > `已恢复(3)`；
     - 触发预警后置 `used_warn_armed=false`（**同一窗口只提醒一次，不轰炸**），直到用量回落 `< rec_pct`（如 <75%）才重新武装 `used_warn_armed=true`；
     - 触发已用尽（`>=95%` 或 `>=100` 自定阈值写清并测试）置 `exhausted_armed=false`，用量回落 `< 90` 重新武装；耗尽状态下若同时达到预警不重复报 1；
     - 恢复提醒只在「之前触发过预警或耗尽（对应 armed 为 false）且现在用量回落 `< rec_pct`」时触发一次（`3`），然后重新武装 —— 测试「没报过预警的普通用量回落不触发恢复提醒」（避免误报）；
     - 附带 `min_interval_ms` 防重保护（例如两次提醒间最少间隔 60s，可配置参数写清）。
   - 账户 key 稳定哈希 `acct_key_of(label: str) -> u32`（纯 FNV-1a 哈希字符串标签稳定映射到 `u32`，测试同字符串同 key、不同账户字符串不同 key）。
   - 多账户并行管理纯函数 `check_all(marks: ...)` 若 Vec struct 所有权麻烦，就提供 `upsert_state` 或让宿主每个账户持有一个状态（`Vec<AcctAlert>` 用 `@derive(Copy)` 的 `AcctAlert`（全 i32/i64 字段可 Copy！）存进 `Vec<AcctAlert>` 按 `acct_key` 查找更新 —— 写 `update_all(mut states: Vec<AcctAlert>, keys: Vec<u32>, p5: Vec<i32>, pw: Vec<i32>, now_ms: i64) -> (Vec<AcctAlert>, Vec<i32>)` 返回更新后的 states 与每个账户对应的事件码 Vec（0/1/2/3）——一次性测 3 个账户各自独立触发互不影响！）。验证 Blood 返回两个 Vec 的元组与可变性语法通过 `blood test`。
   - 提醒文案 `alert_text(kind: i32, label: str, pct: i32) -> (str, str)` 返回 `(title, body)`：如 `kind=1` → `("AI 额度提醒", "<账户> 5小时/周窗口已用 86%")` 等中文文案（标注只有本地内存使用，供中央胶囊 Notification 或本地提示）。
2. ≥ 20 条测试覆盖：阈值边界 84/85%、一次只报一次、持续超阈值不轰炸、窗口重置回落触发恢复一次且重新武装、未报过预警回落不报恢复、已用尽档优先级、无周数据 `week=-1` 处理、多账户 `update_all` 各自独立、静音/阈值自定义（例如 `warn_pct=70, rec_pct=50`）、最小间隔节流、acct_key 稳定。

## 契约（给 integrator）
写 `CONTRACT-AI-REMIND.md`：①纯模块无 bridge、无新 provide，直接把模块函数片段复制可用；②`main.blood` 现有 AI 用量缓存刷新/读取的位置（grep `ai_usage` 或 `panel_ai` 在 `src/main.blood` 的位置——读代码看 main 是否已经缓存了账户列表和用量值，还是只在打开 `panel_ai` 时才解析；若只在打开面板时解析，则给出「设置/主循环每 5 分钟节流调用一次 `ai_usage` 解析或在打开面板时顺手喂给 `ai_remind.check`」的轻量方案片段，不引入每帧 IO）；③触发返回 1/2/3 时如何接入中央胶囊（若 `pill` 已接线用 `tidebar.pill.event_new(tidebar.pill.KIND_NOTIFICATION, title, sub, 6000)` + `pill_push`，给出读 `src/pill.blood` 后写准签名的片段；未接线前留注释禁用自动弹）。在仓库外临时副本套片段跑 `blood check` 验证。commit 仅你的新文件，worker_done 简明回报。目标 25 分钟。
