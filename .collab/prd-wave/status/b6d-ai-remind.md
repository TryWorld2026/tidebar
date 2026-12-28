# B6d — PRD F-01/F-02 剩余：AI 用量「快用完主动提醒一次 + 恢复提醒」多账户纯模型

工作树：`C:/Users/18225/orca/workspaces/Tidebar/b6-start-plus`（分支 `TryWorld2026/b6-start-plus`，已 `git merge main` 对齐）
契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-AI-REMIND.md`

## 状态：实现完成，验证完成（2026-12-29 03:58）

### 交付（仅新增 1 个纯 Blood 文件；零 extern / 零 bridge / 零 provide / 未改任何现有文件）
- [x] `src/ai_remind.blood`（`tidebar.ai_remind`，24 条测试全绿）
  - 状态 `@derive(Copy) AcctAlert { acct_key: u32, used_warn_armed, exhausted_armed, recover_armed, last_warn_ms }` + `alert_new`
  - 常量：`ACT_NONE/WARN/EXHAUSTED/RECOVER = 0/1/2/3`；`WARN_PCT=85`、`RECOVER_PCT=75`、`EXHAUSTED_PCT=100`、`EXHAUSTED_REARM_PCT=90`、`DEFAULT_MIN_INTERVAL_MS=60s`
  - `acct_key_of(label)`：FNV-1a 32-bit（已知向量 `""=0x811C9DC5`、`"a"=0xE40C292C`、`"foobar"=0xBF9CF968`）
  - `effective_pct(five, week)`：取更紧急窗口；`week<0` 忽略周、`five<0` 忽略 5h、两者无 → -1
  - `check`（85/75 默认包装）、`check_with_cfg(..., warn_pct, rec_pct)`、`check_one` 别名、`check_one_cfg(..., exhausted_pct, min_interval_ms)`、`alert_due`（与 focus_link `once_reminder_due` 同节流语义）
  - 规则：85 预警一次（armed 置 false）；100 耗尽优先（不降级报 1；`<90` 重装 exhausted）；`<75` 且此前报过（`recover_armed`）→ 恢复一次并重装全部；普通回落不报恢复；60s 节流（可配，被节流不丢 armed）；时钟回拨不刷屏不丢 pending
  - 多账户 `update_all(states, keys, p5, pw, now_ms) -> (Vec<AcctAlert>, Vec<i32>)`（+ `update_all_cfg`、`index_of`）：按 key 复用/创建状态，账户独立，缺失窗口=-1，重复 key 不重复状态
  - 文案 `alert_text(kind, label, pct) -> (title, body)`：1/2/3 中文标题+正文，未知 kind → 空，空 label → "AI 账户"
- [x] `CONTRACT-AI-REMIND.md`
  - §0 API/状态机/边界；§1 纯模块直接调用示例（无 package/provide 改动）
  - §2 现状说明：`main.blood` 无 AI 缓存，仅 `panel_ai.draw`（约 3487-3489）每帧 `load_local(0/1/2)`；给出**每 5 分钟节流轮询**精确片段（`ai_r_ms += dt_ms`、`unix_now` 仅轮询时调用、`update_all`、`alert_text`、`ai_r_notify*` 开关）；打开面板可通过 `cmd == 289` 设 `ai_r_ms = 300000` 触发；多账户 loader 落地后的替换点
  - §3 中央胶囊接线：S4 已提供 `tidebar.pill.event_new(KIND_NOTIFICATION, title, body, 6000)` + `pill_push(mut pill_st, ev)`；给出 S4 接线后启用片段，**未接线前默认注释禁用自动弹**（不引用未定义 `pill_st`）；胶囊 DND 开启时自动丢弃 Notification
  - §4 验收对照
- [x] 契约片段隔离实测：`b6d-verify` 副本粘贴 main 状态 + 5 分钟轮询块后 `blood check` → `ok: check`；再额外添加 `pill_st` 并取消注释 pill_push 后再次 `blood check` → `ok: check`

### 验证记录
- `git merge main`：已对齐最新 main（含 B6c `5428cea`），工作树干净起步
- `blood check`（本工作树）→ `ok: check`
- `blood test -k ai_remind` → `24 picked / 24 passed`
- 未运行 GUI/build/全量 `blood test`（按任务边界只跑 check 与 -k）

### 备注 / 留给 integrator
- 提交：`9a5065f`（分支 `TryWorld2026/b6-start-plus`，仅新增 `src/ai_remind.blood`；未改任何现有文件；未 push / 未 merge main 远端）。
- 默认耗尽阈值取 100%（与 PRD「已用尽」/`FORECAST_EXHAUSTED` 一致）；任务允许 95/100 自选，已在契约与测试写清；`check_one_cfg` 可传自定义 exhausted 阈值。
- 节流（60s）对所有提醒 kind 生效；被节流时 armed 保持，条件持续会在间隔后触发。
- 当前 `load_local` 每 provider 只返回首个账户 → 接入 3 个 provider（最多 3 账户）；`update_all` 已支持任意多账户 key，待多账户 loader 落地后直接替换收集循环即可。
- 提醒仅为本地胶囊/本地 toast 文案；不写系统通知、不联网；`pill_push` 前用 `ai_r_notify` / `ai_r_notify_warn` / `ai_r_notify_recover` 控制开关。
