# CONTRACT B6d — PRD F-01/F-02 剩余：AI 用量「快用完主动提醒一次 + 恢复提醒」多账户纯模型

日期：2026-12-29 · 工作树 `C:/Users/18225/orca/workspaces/Tidebar/b6-start-plus`（分支 `TryWorld2026/b6-start-plus`，已 `git merge main` 对齐）
交付文件（仅新增 1 个纯 Blood 文件；**零 extern service、无需任何 bridge/provide 改动、不改任何现有文件**）：
- `src/ai_remind.blood`（`namespace tidebar.ai_remind`，24 条同文件测试）
- 共享：`CONTRACT-AI-REMIND.md`、`status/b6d-ai-remind.md`

---

## 0. 模型 API 速查

```blood
pub const ACT_NONE = 0; pub const ACT_WARN = 1; pub const ACT_EXHAUSTED = 2; pub const ACT_RECOVER = 3
pub const WARN_PCT = 85; pub const RECOVER_PCT = 75
pub const EXHAUSTED_PCT = 100; pub const EXHAUSTED_REARM_PCT = 90
pub const DEFAULT_MIN_INTERVAL_MS = 60 * 1000

@derive(Copy) pub struct AcctAlert {
    acct_key: u32, used_warn_armed: bool, exhausted_armed: bool, recover_armed: bool, last_warn_ms: i64
}
```

| 函数 | 语义 |
|---|---|
| `alert_new(acct_key)` | 新账户状态：`used_warn_armed=true`、`exhausted_armed=true`、`recover_armed=false`、`last_warn_ms=-1` |
| `acct_key_of(label) -> u32` | 字符串标签的 FNV-1a 32-bit 稳定 key（已知向量 `""=0x811C9DC5`、`"a"=0xE40C292C`、`"foobar"=0xBF9CF968`；同标签同 key） |
| `effective_pct(five_pct, week_pct) -> i32` | 5h / 周窗口取更紧急（较大）者；`week_pct < 0` 只算 5h，`five_pct < 0` 只算周；两者皆无 → `-1` |
| `check(mut st, five_pct, week_pct, now_ms)` | 默认阈值包装：`check_with_cfg(..., 85, 75)` |
| `check_with_cfg(mut st, five_pct, week_pct, now_ms, warn_pct, rec_pct)` | 自定义 warn / recover 阈值（exhausted 固定 100、节流 60 s） |
| `check_one(...)`（同上签名） | `check_with_cfg` 的别名 |
| `check_one_cfg(mut st, five_pct, week_pct, now_ms, warn_pct, rec_pct, exhausted_pct, min_interval_ms)` | 完整参数：自定义 exhausted 阈值与最小间隔 |
| `alert_due(last_ms, now_ms, min_interval_ms)` | 与 `focus_link.once_reminder_due` 一致的节流：`last<0` true；回拨 false；interval<=0 true；否则 `now-last >= interval` |
| `update_all(states, keys, p5, pw, now_ms) -> (Vec<AcctAlert>, Vec<i32>)` | 多账户并行：按 `keys` 查找/创建状态，每个账户独立 `check`，返回更新后的 states 与每账户事件码（0/1/2/3）。**`states` 是只读入参（Blood 规则：mut 参数不能又返回），宿主用 `let (states, evs) = update_all(states, ...)` 重赋值**；重复 key 复用同一状态，顺序保留，缺省 p5/pw 视为 -1 |
| `update_all_cfg(..., warn_pct, rec_pct)` | 同上，自定义 warn/recover |
| `index_of(states, key) -> i32` | 按 key 查状态下标，-1 不存在 |
| `alert_text(kind, label, pct) -> (str, str)` | `(title, body)` 本地中文文案：1 `("AI 额度提醒", "<label> 5 小时/周窗口已用 86%，请留意剩余额度")`；2 `("AI 额度已用尽", ...)`；3 `("AI 额度已恢复", ...已重置...)`；未知 kind → `("","")`；空 label 回退 `"AI 账户"` |

### 状态机规则（已测边界）

- **预警**：`pct >= warn_pct(85)` → 返回 `1`，`used_warn_armed=false`（同一窗口只报一次，持续超阈值不轰炸），`recover_armed=true`。
- **耗尽**：`pct >= exhausted_pct(100)` 且 `exhausted_armed` → 返回 `2`（优先级高于 warn）；同时 `used_warn_armed=false`，耗尽期间不会降级重复报 `1`。
  - 阈值口径：默认 **100%** 触发耗尽（`EXHAUSTED_PCT=100`；任务允许 95/100 自选，这里取 100 与 PRD「已用尽」及 `FORECAST_EXHAUSTED` 一致）；耗尽后**回落 `< 90%`**（`EXHAUSTED_REARM_PCT`）重新武装 `exhausted_armed=true`（此时 `used_warn_armed` 仍为 false，不会立刻报 1）。
- **恢复**：已经报过预警或耗尽（`recover_armed=true`）且用量回落 **`< rec_pct(75)`** → 返回 `3` 一次，随后 `used_warn_armed=true`、`exhausted_armed=true`、`recover_armed=false`（全部重新武装）；普通用量回落（从未报过）**不**触发 `3`。
- **节流**：`min_interval_ms`（默认 60 s）对所有提醒类型生效（1/2/3 都要求 `alert_due(last_warn_ms, now_ms, min_interval_ms)`）；被节流时不消耗 armed 标记，条件持续则间隔到后仍可触发。`last_warn_ms` 记录最近一次已发出提醒（任意 kind）的时间。时钟回拨时不刷屏且不丢 pending 状态。
- **边界**：84 → 0，85 → 1；99 → 1（默认阈值 100 下），100 → 2；75 → 不恢复，74 → 恢复；90 → 不重装 exhausted，89 → 重装；`week=-1` 只看 5h；`update_all` 3 账户互不影响。
- 文案仅用于**本地**胶囊/本地 toast，不含系统通知或联网。

---

## 1. 纯模块接入（无 bridge / 无 provide）

`src/ai_remind.blood` 无 extern、无 `needs`、无 I/O；`blood check` 后可直接在 `main.blood` 调用。**不需要修改 `package.blood`、`main()` provide 链或 `bridge*.blood`。**

最小直接调用示例：

```blood
let st = tidebar.ai_remind.alert_new(tidebar.ai_remind.acct_key_of("Claude Code · work"))
let ev = tidebar.ai_remind.check(mut st, 86, 40, now_ms) // 1
let (title, body) = tidebar.ai_remind.alert_text(ev, "Claude Code · work", 86)
```

多账户：

```blood
let states: Vec<tidebar.ai_remind.AcctAlert> = Vec.new()
let keys: Vec<u32> = Vec.new()
let p5: Vec<i32> = Vec.new()
let pw: Vec<i32> = Vec.new()
keys.push(tidebar.ai_remind.acct_key_of("Claude Code · work")); p5.push(86); pw.push(40)
keys.push(tidebar.ai_remind.acct_key_of("Codex")); p5.push(20); pw.push(30)
let (states, evs) = tidebar.ai_remind.update_all(states, keys, p5, pw, now_ms)
// evs[i] = 0/1/2/3 per account; states persists across calls.
```

---

## 2. `main.blood` 接线（轻量轮询，绝不每帧 IO）

### 2.1 现状

当前 `main.blood` **没有** AI 用量缓存：只在绘制 AI 面板时每帧调用 `tidebar.ai_usage.load_local(provider, now_s)`（约 `main.blood:3487-3489`，3 个 provider：`PROVIDER_CLAUDE/CODEX/T3`）。`load_local` 每个 provider 返回**首个匹配账户**（`Option<AccountUsage>`），字段 `window_5h_pct` / `window_week_pct` 可直接喂给 `ai_remind`。真正的多账户来源（T3 `accounts[]` / 自定义多账户）待 F-01 多账户 loader 落地后，把下面的 3-provider 收集循环替换为账户列表即可；`update_all` 已按任意 `acct_key_of(label)` 并行管理，无需改本模块。

### 2.2 状态变量（加在 `run_app` 的 `let cl_ms: i32 = 0` 或计时器状态附近）

```blood
    // B6d F-01/F-02: local AI usage reminder state (polled every 5 minutes, never per frame).
    let ai_r_states: Vec<tidebar.ai_remind.AcctAlert> = Vec.new()
    let ai_r_ms: i32 = 300000       // fire on the first loop, then every 5 min
    let ai_r_notify = true          // local pill/toast switch (set false to disable auto pop)
    let ai_r_notify_warn = true     // "快用完提醒" toggle (PRD F-02)
    let ai_r_notify_recover = true  // "恢复提醒" toggle (PRD F-02)
```

### 2.3 主循环轮询块（放在 `let m_now = tidebar.bridge.Win.local_minutes()` 之前或计时块之后；需在 `dt_ms`、`repaint` 作用域内）

```blood
        // B6d F-01/F-02: poll local AI usage every 5 minutes (3 local reads; no network) and
        // feed tidebar.ai_remind. Never called from draw_frame.
        ai_r_ms += dt_ms
        if ai_r_ms >= 300000 {
            ai_r_ms = 0
            let ai_now_s = tidebar.bridge.Win.unix_now()
            let ai_keys: Vec<u32> = Vec.new()
            let ai_p5: Vec<i32> = Vec.new()
            let ai_pw: Vec<i32> = Vec.new()
            let ai_labels: Vec<str> = Vec.new()
            let ai_pi: i32 = 0
            while ai_pi < 3 {
                match tidebar.ai_usage.load_local(ai_pi, ai_now_s) {
                    .Some(u) => {
                        if u.valid {
                            let label = tidebar.panel_ai.provider_title(u.provider, u.label)
                            ai_keys.push(tidebar.ai_remind.acct_key_of(label))
                            ai_p5.push(u.window_5h_pct)
                            ai_pw.push(u.window_week_pct)
                            ai_labels.push(label)
                        }
                    }
                    .None => {}
                }
                ai_pi += 1
            }
            if ai_keys.len() > 0 {
                let (ai_ns, ai_evs) = tidebar.ai_remind.update_all(ai_r_states, ai_keys, ai_p5, ai_pw, ai_now_s * 1000)
                ai_r_states = ai_ns
                let ai_ri: u64 = 0
                while ai_ri < ai_evs.len() {
                    let kind = ai_evs[ai_ri]
                    if kind != tidebar.ai_remind.ACT_NONE {
                        let pct = tidebar.ai_remind.effective_pct(ai_p5[ai_ri], ai_pw[ai_ri])
                        let (title, body) = tidebar.ai_remind.alert_text(kind, ai_labels[ai_ri], pct)
                        let allow = if kind == tidebar.ai_remind.ACT_RECOVER { ai_r_notify_recover } else { ai_r_notify_warn }
                        if ai_r_notify && allow {
                            // §3 pill hookup: uncomment once S4's pill_st is wired in main.blood.
                            // let _ = tidebar.pill.pill_push(mut pill_st,
                            //     tidebar.pill.event_new(tidebar.pill.KIND_NOTIFICATION, title, body, 6000))
                            // Before pill wiring: keep disabled so nothing pops automatically.
                        }
                        repaint = true
                    }
                    ai_ri += 1
                }
            }
        }
```

说明：
- 每 5 分钟才调用 `load_local`（最多 3 次本地文件读取）；`panel_ai.draw` 现有的每帧读取保持不变（仅面板打开时，属既有实现）。
- 若希望打开 AI 面板时立刻更新提醒状态：在 `cmd == 289` 分支加一行 `ai_r_ms = 300000`（下一帧触发轮询，不在 draw 里做 IO）。
- `ai_r_notify_warn` / `ai_r_notify_recover` 就是 PRD F-02 的「快用完提醒 / 恢复提醒」开关；也可以把开关接到设置面板（S7）或菜单命令；关闭只抑制本地提示，状态机仍正确武装/回落。
- 多账户扩展：当 F-01 多账户 loader 产出 `Vec<AccountUsage>` 时，把收集循环替换为
  ```blood
  // for acc in accounts: label = provider_title(acc.provider, acc.label);
  // keys.push(acct_key_of(label)); p5.push(acc.window_5h_pct); pw.push(acc.window_week_pct)
  ```
  `update_all` 自动按 `acct_key` 并行保存状态；同一 label 不同账户请确保 label 唯一（`provider_title` 会拼 `Provider · label`）。
- `alert_text` 只生成中文文案；若需要 i18n，可后续接 G-03 / i18n key。

---

## 3. 接入中央胶囊（S4 `pill`）

`src/pill.blood` 已提供（纯模型）：
```blood
let pill_st = tidebar.pill.pill_new()
let _ = tidebar.pill.pill_push(mut pill_st, tidebar.pill.event_new(tidebar.pill.KIND_NOTIFICATION, title, body, 6000))
```
- `event_new(kind, move text, move sub, show_ms)`：`text` 标题、`sub` 正文、`show_ms=6000`；`pill_push` 返回 `PUSH_STARTED/QUEUED/IGNORED/DROPPED`；`KIND_NOTIFICATION` 优先级最低，且当胶囊 DND 开启时自动 `PUSH_DROPPED`（符合「勿扰时不打扰」）。
- **仅当 `main.blood` 已按 `CONTRACT-S4-PILL.md` 接入 `pill_st` / `pill_tick` / `panel_pill.draw` 时**，把 §2.3 的注释块打开：
  ```blood
  if ai_r_notify && allow {
      let _ = tidebar.pill.pill_push(mut pill_st,
          tidebar.pill.event_new(tidebar.pill.KIND_NOTIFICATION, title, body, 6000))
  }
  ```
  并确保主循环已有 `pill_st = tidebar.pill.pill_new()` 状态与 `let pill_bits = tidebar.pill.pill_tick(mut pill_st, dt_ms)`（S4 契约 §主循环接线）。
- **未接线前保持注释禁用自动弹**（上面的默认代码即如此），不会产生未定义 `pill_st` 的编译错误，也不会弹系统通知；`alert_text` 可用于后续自绘 toast / 面板内提示。
- 文案示例（`alert_text` 输出）：
  - 1：`AI 额度提醒` / `Claude Code · work 5 小时/周窗口已用 86%，请留意剩余额度`
  - 2：`AI 额度已用尽` / `Codex 5 小时/周窗口已用 100%，已用尽或即将耗尽`
  - 3：`AI 额度已恢复` / `T3 Code 额度窗口已重置（当前已用 10%），可继续使用`

---

## 4. 验收对照与测试

| 要求 | 落点 |
|---|---|
| 默认 85 预警、100 耗尽、<75 恢复，可传参 warn/rec | `WARN_PCT/RECOVER_PCT/EXHAUSTED_PCT`、`check`、`check_with_cfg`、`check_one_cfg`；84/85、74/75 边界已测 |
| 同一窗口只提醒一次、不轰炸 | `used_warn_armed=false`、`exhausted_armed=false`；二次调用返回 0 已测 |
| 恢复提醒仅对曾预警/耗尽窗口触发一次并重新武装 | `recover_armed`；普通回落不报 3 已测；恢复后再次 85 可再报 1 已测 |
| 耗尽优先于预警、耗尽期间不降级报 1 | `pct >= 100` 分支先判、`used_warn_armed=false`；90 不重装 / 89 重装已测 |
| 无周数据 `week=-1` | `effective_pct`；周缺失/5h 缺失/两者缺失已测 |
| 多账户 `update_all` 各自独立 | 3 账户测试：1/0/2，再测单独回落；重复 key、缺失数组、空输入已测 |
| `min_interval_ms` 节流可配置 | `alert_due` + `check_one_cfg(..., min_interval_ms)`；60s 默认、10s 自定义、0 关闭、回拨已测 |
| `acct_key` 稳定 | FNV-1a 32 已知向量 + 同串稳定/异串不同已测 |
| 静音/阈值自定义 | `check_with_cfg(70, 50)` 已测；host 侧 `ai_r_notify*` 开关抑制本地提示 |
| 本地文案（无网络/系统通知） | `alert_text` 1/2/3/未知/空 label 已测；`pill_push(KIND_NOTIFICATION)` 仅本地胶囊 |

**验证记录**：`blood check` ok；`blood test -k ai_remind` 24/24；契约 main 片段在隔离副本 `b6d-verify` 粘贴后 `blood check` 复核（见 status）。未运行 GUI/build/全量测试（按任务边界）。
