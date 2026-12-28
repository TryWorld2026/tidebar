# Hub AI accounts 状态（hub-ai-accounts）

- 分支：`TryWorld2026/hub-main`，已 merge main 到 `e96a97b`（未 push / 未 merge main）。
- 唯一新文件：`src/ai_accounts.blood`（namespace `tidebar.ai_accounts`，纯 Blood，零 extern service / 零 I/O），未改动任何现有文件。
- 功能：
  - `SourceBlob {source_kind, account_hint, raw, stamp_sec}`（SRC_CLAUDE_STATUSLINE=1 / CLAUDE_FILE=2 / CODEX=3 / T3=4），`parse_blob` 按 kind 分发到 `ai_usage` 解析器；失败/空/未知 kind 跳过。
  - `AcctEntry {key_str,label,source_kind,provider,used_5h,used_week,reset_5h,reset_week}`：used_* 严格映射 `AccountUsage.window_*_pct` 的**已用**百分比（不是剩余）；reset_* 映射 reset_*_min；`to_usage` 可回传 `panel_ai` / `ai_remind`。
  - key：空 hint → `<provider>`；非空 → `<provider>:<lower(trim(hint))>`（同 provider 多 hint 拆行；同 provider 空 hint 多来源合并；不同 provider 独立）。
  - 同 key：有效 stamp 大者胜（相等取靠前）；胜者缺 5h/周窗时用其它来源补齐（按 pct>0 判存在）；label 带 hint 或回退 provider_label；输出按 source_kind→label→key_str 稳定排序。
  - `is_stale_source`：正 stamp 且存在其它已解析来源、落后最新其它来源 > max_age_sec（默认 86400）→ 遗留源剔除；唯一来源/0 stamp/无对比对象/关闭阈值永不误杀；过期源不参与补齐。
  - `decode_accounts_config`：解析 `[{provider,label,path}]` 或 `{"accounts":[...]}` 自定义账户配置。
- 验证：`blood check` ok；`blood test -k ai_accounts` 29/29 passed；`CONTRACT-AI-ACCOUNTS.md` 路径 A 的 main.blood 提醒接线片段（5 分钟节流 + 默认 3 源 + ai-accounts.json 额外账户 + ai_remind.update_all）在外置 ovnfs 副本 `blood check` ok。
- 契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-AI-ACCOUNTS.md`（含 AccountUsage 已用/剩余语义对照、路径 A 精确片段、路径 B panel_ai N 行扩展建议与诚实限制）。
- Commit：`72214ab262`（父 `e96a97b`），未 push / 未 merge main。
