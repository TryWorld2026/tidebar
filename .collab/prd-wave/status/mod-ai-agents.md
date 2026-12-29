# mod-ai-agents — 补缺 Worker W1：F-03 AI Agents 联动 + F-01 Smooth schema / 自定义 https URL（状态）

- Worker: mod-ai-agents / task_cdbeb0e8b94e / dispatch ctx_8ef2f92f773c
- Worktree: `C:\Users\18225\orca\workspaces\Tidebar\mod-ai-agents`（分支 `TryWorld2026/mod-ai-agents`）
- 基线：`5612171`；commit：`c7f7bcf`
- 契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-M01-M02-AI.md`
- 新建文件：`src/ai_agents.blood`（1283 行，35 单测）、`src/ai_custom.blood`（1500 行，28 单测）
- 未修改任何已有文件；未新增 C++/bridge；`git status --short` 为空（工作树干净）；未 push / 未 merge main / 未开 PR。

## 已完成

- [x] `src/ai_agents.blood`（`tidebar.ai_agents`，纯模型）
  - `AgentsCfg`（enabled 默认 false）+ `cfg_default()` + `poll_interval_ms()`（disabled=0；active 2000ms / idle 15000ms；前台+活跃条件；clamp）。
  - `parse_threads_json`：数组 / `{threads}` / `{sessions}` / `{items}`；id/title/project/cwd 末级目录/status/updated_at 别名；秒与毫秒（>1e12）换算；done/question/permission 映射；running/idle 等 → STATUS_OTHER；坏 JSON/缺 id 跳过。
  - `parse_hook_event`：Stop/SubagentStop→done；PermissionRequest/Notification permission→permission；idle_prompt/question/elicitation→question；auth_success 与普通 assistant/工具调用（含文本里写 permission 字样）→None（防误报）；cwd basename；message 标题限 80 码点。
  - `Dedup`：新进入才发；同状态持续不重复；回到 running/OTHER 清空冷却，再次 permission 可立即提醒；冷却 60s 抑制 alert↔alert 抖动；disabled 恒 None；无 session_id 用 project+title key。
  - `to_pill_text`/`to_pill_text_lang`：中文三态文案 + 英文；`truncate_cp` 码点安全截断（CJK/emoji 不劈开，含省略号计入上限）；绝不使用原始 message。
  - `open_plan`：无窗口空动作；有窗口+thread id → deep-link（percent-encode）并保留 copy_text/toast 降级；有窗口无 id → 仅激活；代码注释与结构明确无自动批准/自动回复字段或函数。
  - 35 条单测全部通过。
- [x] `src/ai_custom.blood`（`tidebar.ai_custom`，纯模型）
  - `valid_https_url`：严格小写 https、ASCII 可打印、无 userinfo@、无 IPv6 字面量、无单标签/localhost、私网/环回/链路本地/0.0.0.0 拒绝、172.15/172.32 公网边界允许、端口 1..65535、长度上限。
  - `iso8601_to_epoch`：纯 Blood，UTC/偏移/闰年/月末正确，不依赖系统时区。
  - `parse_smooth_one` / `parse_smooth_accounts`：单对象、数组、`{"accounts":[]}`；windows 字段别名；used/of 数量与 used 百分比；used_percent/utilization/percent 优先级；clamp 0..100；Session/Week 标签与 minutes(300/10080) 归类；resets_at/reset_at/reset 秒/毫秒/字符串/ISO 解析；过期 reset→0；坏数据跳过/None。
  - `CustomUrlCfg` + `cfg_default`（默认关）+ `effective_interval_s`（下限 60s）+ `should_fetch`（enabled/隐私 bool/URL 合法/节流/时钟回拨）。
  - `to_account_usage`、`entry_from_quota`、`merge_custom`（按 key 原位合并补窗、追加、max_rows 截断并返回 dropped；max_rows<=0 不限量）。
  - 28 条单测全部通过。

## 验证证据（精确输出）

- `PYTHONUTF8=1 blood test -k ai_agents` → `ok listed=0 picked=35 executed=35 passed=35 failed=0 skipped=0 refused=0`
- `PYTHONUTF8=1 blood test -k ai_custom` → `ok listed=0 picked=28 executed=28 passed=28 failed=0 skipped=0 refused=0`
- `PYTHONUTF8=1 blood check` → `ok: check`
- 本轮无 `.cpp`，未运行 `cl` 探针；未运行 `blood build`、全量 `blood test`、任何 `tools/verify-*.py` 或 `tidebar.exe`。

## 关键结论 / 笔记

- 任务书中的 ISO 算例 `2000-03-01T00:00:00Z = 951782400` 与公历事实不符：`951782400` 实际是 `2000-02-29T00:00:00Z`；`2000-03-01T00:00:00Z` 是 `951868800`。实现按正确历法，单测同时断言两者并在契约中注明。
- `win/net_winhttp.cpp` 的 `tb_http_get` 接受 `http://` 与任意 host，且 WinHTTP 会话未显式禁 Cookie（UA 仍是 weather 字样）。契约已显著提醒宿主：必须先经 `should_fetch`/`valid_https_url`，并建议后续 C++ 层补 https-only + `WINHTTP_DISABLE_COOKIES` 再上线自定义 URL 拉取（本 worker 未改 C++）。
- `main.blood` 当前未接 `tidebar.pill`（无 pill state/push），也未接 `privacy_cfg`/`ai_accounts`；契约中的宿主接线片段已如实标注这些前提，不假设既有变量名。

## 遗留风险 / 待集成

- F-03：Pill 上屏与点击路由（panel_pill 点击目前只回 CLICK_OPEN_HOME）、真实 T3 Code 状态文件 schema 与窗口激活 helper、真实 T3 deep-link scheme 核实（未核实前一律走「激活窗口+复制 thread_id+提示」）、设置 UI 开关（默认关）、黑盒 fixture 验收。
- F-01：URL 拉取接入与 C++ Cookie/https 硬化、设置页 URL 列表/说明 UI、本地自定义 JSON 选择 UI、面板固定 3 行下自定义行的展示策略（`merge_custom` 已返回 dropped 供 `+N`）、`PROVIDER_CUSTOM=3` 在 panel_ai 前缀显示为 `AI ·` 的 cosmetic 边界。
