# 补缺 Worker W1：AI Agents 联动（F-03）+ AI Smooth schema 与自定义 HTTPS URL（F-01 部分）

先读并严格遵守：`E:/CodingXM/Tidebar/.collab/prd-wave/MODULE-WORKER-RULES.md`（全部规则适用）。
再读 PRD 原文验收（在 `E:/CodingXM/Tidebar/.collab/prd-wave/PRD-MODULE-ACCEPTANCE.md` 搜 `## F-03` 与 `## F-01`，逐字理解验收标准）。

## 允许新建的文件（仅此 2 个 + 契约/status）
1. `src/ai_agents.blood`（纯模型，≥ 22 个单测，测试名全部含子串 `ai_agents`）
2. `src/ai_custom.blood`（纯模型，≥ 20 个单测，测试名全部含子串 `ai_custom`）

**严禁修改任何已有文件**（包括 `src/ai_usage.blood`、`src/ai_accounts.blood`、`src/pill.blood`、`src/privacy_cfg.blood`——只读学习 API）。本任务无需写 C++ 或 bridge 文件（网络读取/文件轮询由未来宿主执行；你可先读 `win/net_winhttp.cpp` 确认已有 `tb_http_get` 通用导出签名写进契约供宿主复用，若它是 host 自由 GET 则提醒宿主注意 F-01 自定义 URL 必须 HTTPS+无 Cookie+禁内网？按 PRD 原文对自定义 URL 的要求执行）。

## 模块 1：`src/ai_agents.blood`（PRD F-03 — T3 Code Agents 状态联动，默认关闭）
- **先读** `src/pill.blood`（找真实事件 kind 常量、`event_new` 或 push 结构、`ACT_*` 动作常量）与 `src/ai_usage.blood`（看项目如何解析 JSON 文本、是否有 `std.json` 或自带 JSON 扫描函数——**直接复用项目已在用的 JSON 解析 API，不要自造脆弱正则**）。同时检查 `src/settings.blood` 是否已有字符串/布尔读取模式供契约参考。
- 设计配置结构 `AgentsCfg`：`enabled: bool`（**默认 false**）、`state_dir: str` / `export_file: str`、`poll_active_ms: i32`（默认 2000）、`poll_idle_ms: i32`（例如 15000）。提供 `cfg_default() -> AgentsCfg`（默认关）与 `poll_interval_ms(cfg, active_agents_count, foreground_active) -> i64`（未开启时返回 0 表示宿主零轮询零读取；开启时按 PRD「低频如 2s，仅在前台存在活跃 agent 时提高频率」节流）。
- 支持解析两类真实世界常见状态输入（全部用纯字符串参数传入）：
  a) **T3 Code 多线程状态快照 JSON**（对象数组或 `{threads:[...]}` / `{sessions:[...]}` 包装，字段容错兼容 `id`/`thread_id`/`session_id`、`title`/`name`、`project`/`projectName`/`cwd`（取末级目录名做 project 名）、`status`/`state`（映射 `completed`/`done`/`finished`→`STATUS_DONE`，`question`/`needs_input`/`awaiting_input`/`waiting_question`→`STATUS_QUESTION`，`permission`/`permission_request`/`needs_permission`/`approval`/`awaiting_permission`→`STATUS_PERMISSION`，其余 `running`/`idle` 等映射为 `STATUS_OTHER` 不产生提醒）、`updated_at`/`updatedAt`/`timestamp`（兼容秒或毫秒 epoch，>1e12 视为毫秒自动换算））。提供 `parse_threads_json(text: str) -> Vec<AgentItem>`。
  b) **Claude Code / Agent Hook 事件 JSON 单条**（如 `hook_event_name`: `"Notification"`、`"Stop"`、`"SubagentStop"`、`"PermissionRequest"`，或 `notification_type` 含 `permission` / `idle_prompt` / `auth` 等，含 `session_id`、`cwd`、`message`/`title`）。提供 `parse_hook_event(text: str) -> Option<AgentItem>`：把 `Stop`/`SubagentStop` 映射 done，`PermissionRequest` 或 permission 类 Notification 映射 permission，`idle_prompt`/question 类映射 question；**普通 assistant 文本/工具调用绝不误判为「需要权限」**（防误报测试必须覆盖！）。
- 去抖与去重 `Dedup` 状态机：`observe(mut d: Dedup, item, now_ms) -> Option<AgentEvent>`——只有状态**新进入** done/question/permission（或离开该状态后又重新进入）才发出一次事件；同一 `(thread_id, status)` 在冷却窗口内（如 60s）不重复轰炸；`enabled=false` 一律返回空。线程恢复为 `running` 后再次触发 `permission` 允许再次提醒。
- 胶囊文案与点击计划：产出 `to_pill_text(ev, max_title_chars) -> (str, str)`（中文「`<project>` · 向你提问」「`<project>` · 等待批准权限」「`<project>` · 已完成」或英文国际化输入 lang 参数二选一，截断超长标题，**绝不把原始 message 全文无截断塞入**）；以及 `open_plan(ev, window_found: bool) -> OpenPlan`：描述点击后宿主动作优先级（1. 若 `window_found` 且宿主支持深链 `deep_link` 非空 → 激活 T3 Code 窗口并打开 deep-link；2. 否则激活已打开的 T3 Code 窗口并返回 `copy_text = thread_id` 供宿主复制到剪贴板 + 提示文案「线程标识已复制」；3. 若无窗口 → 返回空动作不报错）。**安全红线在代码结构与注释里写明：模型只产出导航/复制意图，没有任何「自动批准权限」「自动回复」函数或字段**。
- 单测覆盖：JSON 各种包装/字段别名/毫秒时间戳、三种状态映射、其它状态不报、Hook 各事件映射与普通文本防误报、Dedup 同状态去重与状态迁移再报、`enabled=false` 零事件零轮询间隔、超长 CJK 标题安全截断（不劈开 UTF-8 码点——读 `src/search_keys.blood` 的 `safe_drop_cp` 或按 UTF-8 continuation byte 边界截断！）、OpenPlan 三分支选择正确、空/坏 JSON 不崩返回空。

## 模块 2：`src/ai_custom.blood`（PRD F-01 中的 Smooth 统一 schema + 自定义 https URL）
- **先读** `src/ai_usage.blood` 和 `src/ai_accounts.blood` 全部公开类型与解析函数（看现有 `Usage`/`AccountUsage` struct 字段名，尽量让你的解析结果直接产出或转换为它们已有的 struct，方便后续宿主合并进 `panel_ai` 三行圆环与 `ai_accounts` 多账号合并！契约里给出类型转换函数）。再读 `src/privacy_cfg.blood` 确认网络权限枚举与 `is_net_allowed` 真实签名（在契约里写出精确的隐私门调用方式；纯模型函数可以把 `net_allowed: bool` 作为参数传入，由宿主查 `privacy_cfg` 后传入，这样单测不依赖 bridge）。
- `valid_https_url(s: str) -> bool`：
  - 仅允许 `https://` 开头（**严格拒绝 `http://`**，拒绝大小写绕过如 `HTTPS://` 也统一接受或规范拒绝——选定明确规则并测），无用户名密码内嵌 `user:pass@`（防凭据外泄）、无空白/控制字符、host 非空、端口若写仅 443 或合法 1..65535、拒绝纯 IP 内网地址/localhost（`127.x`、`10.x`、`192.168.x`、`169.254.x`、`172.16-31.x`、`localhost`、`[::1]`、`0.0.0.0`）以防 SSRF 打到本机服务！PRD 若允许用户自定义本机 URL 请在契约注明此保守默认与开关理由。
- Smooth 统一 schema 解析 `parse_smooth_one(text: str, now_sec: i64) -> Option<CustomQuota>`：
  - 兼容 Smooth 常见限额 JSON 结构（窗口数组含 `name`/`label`/`window`/`model`、使用率百分比 `used_percent`/`utilization`/`percent`（或 `used`+`limit` 推算）、重置时间 `resets_at`/`reset_at`/`reset`（epoch 秒/毫秒或 ISO-8601 `YYYY-MM-DDTHH:MM:SSZ` 字符串——写一个纯 Blood 的 ISO-8601 UTC 转 epoch 解析并单测闰年/月末边界，不依赖系统时区！）、账户/供应商字段可选）。超 100% 或负值按合理规则 clamp 到 0..100，重置时间已过视为可刷新。
- 自定义 URL 抓取配置模型 `CustomUrlCfg`：`enabled: bool`（默认 false）、`url: str`、`interval_s: i64`（下限 60s 防打爆对方）、`account_label: str`；`should_fetch(cfg, net_allowed, last_fetch_sec, now_sec) -> bool`：默认关/URL 不合法/`net_allowed=false` 一律 false，节流间隔不满足 false。
- 与现有 AI 用量合并函数 `merge_custom(...)`：把 `CustomQuota` 合并进 AI 展示行（若三行已满按已有多账户合并规则或独立行 ID 处理，契约写明）。
- 单测覆盖：https/http/凭据/userinfo/localhost/127.0.0.1/192.168/10.x/172.16/边界 172.15 与 172.32/空白字符/IPv6 环回、Smooth JSON 多字段别名与 `used`+`limit` 计算、ISO8601 转 epoch（`1970-01-01T00:00:00Z`=0、`2000-03-01T00:00:00Z`=951782400、`2024-02-29T12:00:00Z` 闰日正确）、坏 JSON/缺字段 None、节流与隐私门（默认 false 全部拦截）、合并逻辑正确。

完成后按公共规则写 `E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-M01-M02-AI.md` 与 `status/mod-ai-agents.md`，commit 到你自己分支。最终回复报告 commit hash、`blood test -k ai_agents` 与 `-k ai_custom` 的精确 `picked/passed` 数字。
