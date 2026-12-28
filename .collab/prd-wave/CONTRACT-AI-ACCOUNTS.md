# CONTRACT-AI-ACCOUNTS — PRD F-01 剩余「多账户拆分」纯模型

分支：`TryWorld2026/hub-main`（已 merge main 到 `e96a97b`；未 push、未 merge main）。
唯一新增文件：`src/ai_accounts.blood`（namespace `tidebar.ai_accounts`，纯 Blood，零 `extern service`、零 I/O、测试同文件 29 条）。未改任何现有文件。

---

## 1. 模块 API（`src/ai_accounts.blood`）

常量：
- `SRC_CLAUDE_STATUSLINE=1`、`SRC_CLAUDE_FILE=2`、`SRC_CODEX=3`、`SRC_T3=4`
- `DEFAULT_MAX_AGE_SEC: i64 = 86400`（T3 遗留源截止，1 天）

结构：
```blood
pub struct SourceBlob {
    source_kind: i32
    account_hint: str   // "" = 该 provider 的默认账户；"work"/"personal" = 拆分账户
    raw: str            // 已由宿主读入的原始用量文本（模块不读磁盘）
    stamp_sec: i64      // 0 = 当前新鲜度(now_sec)；>0 = 来源时间戳（秒）
}

pub struct AcctEntry {
    key_str: str        // "0" / "0:work" / "1:personal" / "2:账户 甲"
    label: str          // "Claude Code" 或 "Claude Code · work"
    source_kind: i32    // 胜出来源的 SRC_*（同 stamp 取输入靠前的来源）
    provider: i32       // 0 Claude Code / 1 Codex / 2 T3 Code
    used_5h: i32        // 已用百分比 0..100（= AccountUsage.window_5h_pct，不是剩余！）
    used_week: i32      // 已用百分比 0..100（= AccountUsage.window_week_pct，不是剩余！）
    reset_5h: i32       // 距离重置分钟数，-1 未知（= AccountUsage.reset_5h_min）
    reset_week: i32     // 距离重置分钟数，-1 未知（= AccountUsage.reset_week_min）
}
```

函数：
| 函数 | 语义 |
|---|---|
| `parse_blob(blob, now_sec) -> Option<AccountUsage>` | 按 source_kind 分发：1→`parse_claude_statusline`（严格）；2→`parse_for_provider(PROVIDER_CLAUDE)`（statusline 优先再 transcript 回退）；3→`parse_codex_usage`；4→`parse_t3_usage`；未知 kind/空/坏 JSON/`valid=false` → None |
| `has_5h(u)` / `has_week(u)` | 窗口存在启发式：`window_5h_pct > 0` / `window_week_pct > 0`（`AccountUsage` 的 pct 是纯 i32 无 Option，且平铺 reset 键可能串到另一个窗口的 reset，故只以 pct>0 判定“有值”；0% 窗口允许被同 key 其它来源补齐） |
| `effective_stamp(stamp_sec, now_sec)` | `stamp_sec == 0 ? now_sec : stamp_sec` |
| `key_of(provider, hint)` | hint trim 后为空 → `"${provider}"`；否则 `"${provider}:${ascii-lower(trim(hint))}"`（非 ASCII 字节原样保留，CJK 安全） |
| `label_of(provider, hint)` | hint 空 → `provider_label(provider)`；否则 `"${provider_label(provider)} · ${trim(hint)}"`（hint 保留胜出来源原始大小写） |
| `provider_for_source(kind)` / `source_kind_for_provider(provider)` | 互转（provider 0↔SRC_CLAUDE_FILE、1↔SRC_CODEX、2↔SRC_T3；未知→-1/0） |
| `is_stale_source(blob, newest_stamp_of_others, now_sec, max_age_sec) -> bool` | 见下 |
| `collect(blobs, now_sec) -> Vec<AcctEntry>` | 默认 `max_age_sec=86400` 的主入口 |
| `collect_with(blobs, now_sec, max_age_sec)` | 可配过期阈值（<0 关闭剔除） |
| `to_usage(e: AcctEntry) -> AccountUsage` | 回填 `provider/label/window_5h_pct=used_5h/window_week_pct=used_week/reset_*_min/valid=true`，供 `panel_ai.usage_line`、`ai_remind` 等旧调用 |
| `decode_accounts_config(text) -> Vec<AccountSourceCfg>` | 解析 `%APPDATA%\Tidebar\ai-accounts.json`：接受 JSON 数组 `[{provider,label,path}]` 或 `{"accounts":[...]}`；坏文本/未知 provider/空 path → 过滤掉（不 trap） |
| `pub struct AccountSourceCfg { provider: i32, label: str, path: str }` | 自定义账户来源配置条目（label 即 account_hint，path 由宿主读文件） |

### 合并与过期规则（已测试）
1. 每个 blob 先 `parse_blob`，失败/空/未知 kind 跳过（绝不显示假数据）。
2. 归并 key：同 provider 不同 hint 拆成独立账户；同 provider 空 hint 的所有来源（如 Claude statusline + Claude 文件）归入默认账户；不同 provider 即使 hint 相同也独立。
3. 同 key 合并：`effective_stamp` 大者胜；相等时输入靠前者胜（其数值/label/source_kind 保留）。胜出者缺少某窗口（`!has_5h` 或 `!has_week`）而旧/其它同 key 来源有该窗口时，用后者补齐该窗口的 pct+reset；胜出者已有的窗口不被旧数据覆盖（相等 stamp 的后来源也可补齐缺失窗口）。`source_kind` 始终是胜出来源的 kind。
4. 遗留过期源剔除：`is_stale_source` 仅当 blob `stamp_sec > 0`、存在至少一个其它已解析来源（`newest_stamp_of_others > 0`，0/负=无对比对象）、且落后其他来源最新有效 stamp 严格超过 `max_age_sec` 时返回 true。因此**唯一来源永不因过期被剔除**；`stamp_sec == 0` 视为新鲜不会被剔除；解析失败的来源不参与“最新其它来源”的计算；`max_age_sec < 0` 关闭剔除。过期 blob 在合并前丢弃（旧 T3 遗留缓存不能补齐新来源窗口）。
5. 排序：`source_kind` 升序 → `label` 字典序（UTF-8 字节序）→ `key_str` 升序，完全确定；同输入重复 collect 结果一致。

---

## 2. AccountUsage 数值语义 vs `panel_ai`（务必不要弄反）

- `AccountUsage.window_5h_pct` / `window_week_pct` 是 **已用百分比 0..100**（`ai_usage.blood` 字段注释确认；claude/codex/t3 解析器的 used_percentage/used_percent/tokens_used 都写入这里）。
- `AccountUsage.reset_5h_min` / `reset_week_min` 是 **距重置分钟数**，`-1` 未知。
- `panel_ai` 的用法：`tightest_remaining(u)` = `100 - max(used)` 驱动环形剩余弧（`ring_sweep_permille(rem)`），`usage_line(u)` 直接打印“5 小时 ${used}% · 本周 ${used}%”（已用）；`reset_line` / `forecast_status` 消费 reset 分钟数。
- `AcctEntry.used_5h/used_week` **原样映射已用百分比**（不是剩余）；`to_usage` 回传后 `usage_line`/`tightest_remaining` 行为与现有 `load_local` 结果完全一致（单测断言 `usage_line(u) == "5 小时 23% · 本周 41%"`、`tightest_remaining(u) == 59`）。

---

## 3. 给 integrator 的低风险接入路径（诚实标注边界）

**零接线成本部分**：`src/ai_accounts.blood` 纯 Blood 模块，无 bridge、无需 `package.blood`/`provide`/`needs` 服务改动；随包编译即可。

**当前限制（已读 `src/panel_ai.blood` / `src/main.blood`）**：`panel_ai.draw(px, py, p, u0, u1, u2)` 固定 3 行（`W=420, H=320, ROW_Y0=48, ROW_PITCH=88, ROW_H=80`），不接受外部账户列表；`main.draw_frame` 的 `pan_vis == 9` 行仍是
`tidebar.panel_ai.draw(pf_vis.rect.x, pf_vis.rect.y, p, load_local(0, now), load_local(1, now), load_local(2, now))`。
因此本轮给出两条路径：

### 路径 A（推荐先行、已在 ovnfs 副本 `blood check` 通过）：多账户提醒接线
`ai_remind` 已支持多账户（`update_all` + `acct_key_of` + `effective_pct` + `alert_text`），`collect` 的结果可直接喂它；面板行保持现状 3 行（不回归），提醒已按多账户独立生效。精确片段：

1) `src/main.blood` 顶部（`period_of` 之前）加 helper：
```blood
// F-01 multi-account helper: first candidate file for `provider` that parses at `now_s`.
priv fn ai_pick_raw(provider: i32, now_s: i64) -> str needs { std.sys.Env, std.sys.Fs } {
    let paths = tidebar.ai_usage.candidate_paths(provider)
    let i: u64 = 0
    while i < paths.len() {
        let t = tidebar.ai_usage.read_text_or_empty(paths[i])
        if std.text.len(t) > 0 && tidebar.ai_usage.parse_for_provider(provider, t, now_s).is_some() {
            return t
        }
        i += 1
    }
    ""
}
```
2) `run_app` 状态区（`let trial_exit = false` 附近）加：
```blood
    // F-01 multi-account usage rows + reminder states (updated every 5 minutes).
    let ai_rows: Vec<tidebar.ai_accounts.AcctEntry> = Vec.new()
    let ai_alert_states: Vec<tidebar.ai_remind.AcctAlert> = Vec.new()
    let ai_refresh_ms: i32 = 300001   // fire immediately once, then every 300000 ms
```
3) 主循环 `let idle_ms: i32 = ...` 之前加（`dt_ms` 已在循环作用域）：
```blood
        // ---- F-01 multi-account usage collect + reminder update (5-minute throttle) ----
        ai_refresh_ms += dt_ms
        if ai_refresh_ms >= 300000 {
            ai_refresh_ms = 0
            let ai_now = tidebar.bridge.Win.unix_now()
            let ai_blobs: Vec<tidebar.ai_accounts.SourceBlob> = Vec.new()
            let r0 = ai_pick_raw(tidebar.ai_usage.PROVIDER_CLAUDE, ai_now)
            if std.text.len(r0) > 0 {
                ai_blobs.push(move tidebar.ai_accounts.SourceBlob { source_kind: tidebar.ai_accounts.SRC_CLAUDE_FILE, account_hint: "", raw: r0, stamp_sec: 0 })
            }
            let r1 = ai_pick_raw(tidebar.ai_usage.PROVIDER_CODEX, ai_now)
            if std.text.len(r1) > 0 {
                ai_blobs.push(move tidebar.ai_accounts.SourceBlob { source_kind: tidebar.ai_accounts.SRC_CODEX, account_hint: "", raw: r1, stamp_sec: 0 })
            }
            let r2 = ai_pick_raw(tidebar.ai_usage.PROVIDER_T3, ai_now)
            if std.text.len(r2) > 0 {
                ai_blobs.push(move tidebar.ai_accounts.SourceBlob { source_kind: tidebar.ai_accounts.SRC_T3, account_hint: "", raw: r2, stamp_sec: 0 })
            }
            let cfg_path = "${env_text("APPDATA")}\\Tidebar\\ai-accounts.json"
            let cfg_text = tidebar.ai_usage.read_text_or_empty(cfg_path)
            if std.text.len(cfg_text) > 0 {
                let cfgs = tidebar.ai_accounts.decode_accounts_config(cfg_text)
                let ci: u64 = 0
                while ci < cfgs.len() {
                    let cfg = cfgs[ci]
                    let txt = tidebar.ai_usage.read_text_or_empty(cfg.path)
                    if std.text.len(txt) > 0 {
                        ai_blobs.push(move tidebar.ai_accounts.SourceBlob {
                            source_kind: tidebar.ai_accounts.source_kind_for_provider(cfg.provider),
                            account_hint: cfg.label.clone(),
                            raw: txt,
                            stamp_sec: 0,
                        })
                    }
                    ci += 1
                }
            }
            ai_rows = tidebar.ai_accounts.collect(ai_blobs, ai_now)
            let ai_keys: Vec<u32> = Vec.new()
            let ai_p5: Vec<i32> = Vec.new()
            let ai_pw: Vec<i32> = Vec.new()
            let ri: u64 = 0
            while ri < ai_rows.len() {
                let row = ai_rows[ri]
                ai_keys.push(tidebar.ai_remind.acct_key_of(row.label))
                ai_p5.push(row.used_5h)
                ai_pw.push(row.used_week)
                ri += 1
            }
            let (ns, evs) = tidebar.ai_remind.update_all(ai_alert_states, ai_keys, ai_p5, ai_pw, ai_now * 1000)
            ai_alert_states = ns
            // evs[j] holds ACT_WARN / ACT_EXHAUSTED / ACT_RECOVER for ai_rows[j]; copy via
            // tidebar.ai_remind.alert_text(evs[j], ai_rows[j].label,
            //     tidebar.ai_remind.effective_pct(ai_rows[j].used_5h, ai_rows[j].used_week)).
            let _ = evs.len()
        }
```
说明：默认 3 个 provider 各用一个 `ai_pick_raw` 命中文件（与 `load_local` 选源一致），`account_hint=""` → 保持默认 3 个账户不拆分；额外账户来自 `%APPDATA%\Tidebar\ai-accounts.json`（宿主自己创建，示例）：
```json
[{"provider":0,"label":"work","path":"C:\\Users\\me\\.claude\\work-statusline.json"},
 {"provider":1,"label":"personal","path":"C:\\Users\\me\\.codex\\personal-usage.json"}]
```
每个额外文件读入为 `SourceBlob`（`source_kind_for_provider` + `account_hint=label`）→ `collect` 得 N 行 → 每行用 `acct_key_of(row.label)` 独立提醒（`AI 额度提醒` 文案里带 label）。`evs` 目前仅算出（未接推送管线），接现有本地 pill/toast 时用 `alert_text(ev, row.label, effective_pct(row.used_5h, row.used_week))` 即可；`stamp_sec=0` 表示新鲜；未来若宿主能拿到文件 mtime，可传 mtime 秒让 T3 遗留过期源（>1 天落后于其它来源）自动剔除。
该片段已在独立 ovnfs 副本应用后 `blood check` ok（未改本工作树现有文件）。

### 路径 B（下一步，需改 `panel_ai.blood`）：面板按 N 行展示多账户
`panel_ai.draw` 固定 3 行、`H=320` 写死；多账户（custom label）面板行展示本轮未落地（诚实标注：`panel_ai.blood` 不在本 worker 名下，且本阶段禁止 GUI 验证）。最小扩展建议：
- 在 `panel_ai.blood` 增加 `pub fn height_for(rows_n: i32) -> f32 { ROW_Y0 + rows_n * ROW_PITCH + PAD }`（或 `H + (rows_n-3)*ROW_PITCH`）与 `pub fn draw_rows(px, py, p, rows: Vec<AccountUsage>, sel: i32, scroll: i32)`，复用现有 `draw_row_data/draw_row_none` 循环 `scroll..min(rows,scroll+visible)`；标题保持“AI 用量 · 多账户”。
- `main.blood` 面板 9 打开时用 `to_usage` 把 `ai_rows` 转 `Vec<AccountUsage>` 存入 `ai_panel_rows`，设置 `panel_h = panel_ai.height_for(n)`，绘制调 `draw_rows`；无数据时回退现有 3 行 `load_local` 占位（保持“未检测到本地用量数据”）。
- 若不想改面板，也可先保持 3 行默认账户，仅用路径 A 的多账户提醒（当前 `ai_remind` 已合入但 `main.blood` 尚未接线的部分由上述片段补齐）。

---

## 4. 验证（最终状态）
- `blood check` ok
- `blood test -k ai_accounts`：29/29 passed（覆盖：拆户/跨 provider 独立/空 hint 合并/新者胜/平局取前/缺窗补齐/已用 vs 剩余方向与 `panel_ai.usage_line` 联测/0 时间戳=当前/坏源跳过/label/T3 过期剔除与唯一源保留/边界 86400/关闭剔除/过期源不得补窗/稳定排序/配置 JSON 解析等）
- 路径 A 提醒接线片段在独立 ovnfs 副本 `blood check` ok。
- Commit：`72214ab262`（仅新增 `src/ai_accounts.blood`；父 `e96a97b`）。
