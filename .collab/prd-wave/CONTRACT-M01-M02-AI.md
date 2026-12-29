# CONTRACT-M01-M02-AI — PRD F-03 Agents 联动 + F-01 Smooth schema / 自定义 https URL

- 分支：`TryWorld2026/mod-ai-agents`（worktree `C:/Users/18225/orca/workspaces/Tidebar/mod-ai-agents`）
- 基线：`5612171`；commit：`c7f7bcf`（`feat(f03+f01): AI agents linkage model + Smooth custom quota schema and https URL gate`）
- 新建文件（仅 2 个，未改任何已有文件，未新增 `.cpp` / `*_bridge.blood`）：
  - `src/ai_agents.blood` — namespace `tidebar.ai_agents`，纯 Blood，35 条单测（测试名全部以 `ai_agents ` 开头）
  - `src/ai_custom.blood` — namespace `tidebar.ai_custom`，纯 Blood，28 条单测（测试名全部以 `ai_custom ` 开头）
- 验证：`blood test -k ai_agents` → `picked=35 executed=35 passed=35 failed=0`；`blood test -k ai_custom` → `picked=28 executed=28 passed=28 failed=0`；`blood check` → `ok: check`
- 两个模块均不 `needs` 任何 service、不调用 FFI、不做文件/网络/剪贴板/窗口 IO；无新增 C 导出符号、`package.blood` 无需改动。

---

## 1. `src/ai_agents.blood`（PRD F-03 — T3 Code Agents 状态联动，默认关闭）

### 1.1 公开常量 / 结构 / 函数（逐字复制，可直接照抄）

```blood
pub const STATUS_OTHER: i32 = 0
pub const STATUS_DONE: i32 = 1
pub const STATUS_QUESTION: i32 = 2
pub const STATUS_PERMISSION: i32 = 3

// Poll intervals (milliseconds). Idle polling is low-frequency; active foreground agents
// raise it to the PRD's ~2 s cadence. Disabled => poll_interval_ms() returns 0.
pub const DEFAULT_POLL_ACTIVE_MS: i32 = 2000
pub const DEFAULT_POLL_IDLE_MS: i32 = 15000
pub const MIN_POLL_MS: i32 = 500
pub const MAX_POLL_MS: i32 = 3600000

// Per (thread, status) cooldown before the same signal may toast again after leaving and
// re-entering the state.
pub const DEFAULT_COOLDOWN_MS: i64 = 60000

// Hook-derived titles from `message` are stored bounded (code points, ellipsis included).
pub const MAX_HOOK_TITLE_CP: i32 = 80

// OpenPlan actions: model-level priority. OPEN_DEEP_LINK means plan.deep_link is non-empty;
// the host should use it when it supports that scheme, otherwise fall back to
// activate_window + copy_text + toast (same OpenPlan fields, always populated).
pub const OPEN_NONE: i32 = 0
pub const OPEN_DEEP_LINK: i32 = 1
pub const OPEN_ACTIVATE_COPY: i32 = 2

// Proposed deep-link prefix. NOTE: T3 Code's real URL scheme must be verified by the host;
// if it differs, the host may ignore deep_link and use the copy fallback fields.
pub const DEEP_LINK_PREFIX: str = "t3code://thread/"
pub const COPY_TOAST_ZH: str = "线程标识已复制"
pub const COPY_TOAST_EN: str = "Thread ID copied"

pub struct AgentsCfg {
    enabled: bool          // DEFAULT false; host must do zero reads/polling while false
    state_dir: str         // T3 Code data/state directory (host reads it; model never does)
    export_file: str       // optional local export/state JSON file
    poll_active_ms: i32    // interval when foreground has active agents (default 2000)
    poll_idle_ms: i32      // interval otherwise (default 15000)
}

pub fn cfg_default() -> AgentsCfg
pub fn poll_interval_ms(cfg: AgentsCfg, active_agents_count: i32, foreground_active: bool) -> i64

pub struct AgentItem {
    thread_id: str
    project: str
    title: str
    status: i32          // STATUS_*
    updated_sec: i64     // epoch seconds, 0 when absent
    message: str         // raw hook message (kept for host/debug; NEVER emitted in pill text)
}

pub struct AgentEvent {
    thread_id: str
    project: str
    title: str
    status: i32
    updated_sec: i64
    emitted_ms: i64
}

pub fn truncate_cp(s: str, max_cp: i32) -> str
pub fn map_status(raw: str) -> i32
pub fn is_alert_status(status: i32) -> bool
pub fn parse_threads_json(text: str) -> Vec<AgentItem>
pub fn parse_hook_event(text: str) -> Option<AgentItem>

pub struct DedupEntry {
    key_str: str
    last_status: i32
    last_ms_done: i64      // last emitted ms for this (thread, status), -1 = never
    last_ms_question: i64
    last_ms_perm: i64
}

pub struct Dedup {
    enabled: bool
    cooldown_ms: i64
    entries: Vec<DedupEntry>
}

pub fn dedup_new(enabled: bool) -> Dedup
pub fn dedup_with_cooldown(enabled: bool, cooldown_ms: i64) -> Dedup
pub fn observe(mut d: Dedup, item: AgentItem, now_ms: i64) -> Option<AgentEvent>

pub fn to_pill_text(ev: AgentEvent, max_title_chars: i32) -> (str, str)
pub fn to_pill_text_lang(ev: AgentEvent, max_title_chars: i32, lang: i32) -> (str, str)

pub struct OpenPlan {
    action: i32             // OPEN_NONE / OPEN_DEEP_LINK / OPEN_ACTIVATE_COPY
    activate_window: bool   // host should activate the T3 Code window when true
    deep_link: str          // suggested deep-link; non-empty only when a thread id exists
    copy_text: str          // thread id for clipboard fallback (window_found only)
    toast: str              // honest toast when the host copies copy_text
}

pub fn deep_link_for(thread_id: str) -> str
pub fn open_plan(ev: AgentEvent, window_found: bool) -> OpenPlan
```

### 1.2 行为语义（已由单测锁定）

- **默认关闭 / 零轮询**：`cfg_default().enabled == false`；`poll_interval_ms` 在 `enabled == false` 时恒返回 `0`（宿主据此跳过一切文件读取/监听/定时器）。开启后：仅当 `foreground_active == true` 且 `active_agents_count > 0` 时使用 active 间隔（默认 2000 ms），否则 idle 间隔（默认 15000 ms）；active 不会慢于 idle；间隔夹在 `[500, 3600000]`；`<= 0` 的配置回退默认值。
- **`parse_threads_json(text)`**：接受顶层对象数组，或 `{"threads":[...]}` / `{"sessions":[...]}` / `{"items":[...]}` 包装；字段别名：
  - id：`id` / `thread_id` / `threadId` / `session_id` / `sessionId`（取首个非空；缺 id 的条目跳过）
  - 标题：`title` / `name` / `thread_title` / `threadTitle` / `subject`
  - 项目：`project` / `projectName` / `project_name` / `workspace`，否则取 `cwd` 末级目录名（兼容 `\` 与 `/` 及尾随分隔符）
  - 状态：`status` / `state`：`completed|done|finished`→`STATUS_DONE`；`question|needs_input|awaiting_input|waiting_question|waiting_input`→`STATUS_QUESTION`；`permission|permission_request|needs_permission|approval|awaiting_permission|permission_prompt`→`STATUS_PERMISSION`；其余（`running`/`idle` 等）→`STATUS_OTHER`。比较前 trim + ASCII 小写 + `-`/空格→`_`。
  - 时间：`updated_at` / `updatedAt` / `timestamp` / `updated` / `ts`（JSON 数字或数字字符串；`> 1e12` 视为毫秒自动 `/1000`；缺失/非法→0）
  - 空/坏 JSON、空对象、非对象元素、缺 id 条目：不崩溃，返回空 Vec / 跳过该条。
- **`parse_hook_event(text)`**（单条 JSON 对象）：只返回三种信号之一，其它一律 `None`。
  - `hook_event_name`（忽略大小写与 `_`/`-`）：`Stop`/`SubagentStop` → DONE；`PermissionRequest` → PERMISSION。
  - `hook_event_name` 为 `Notification`（或缺失但带 `notification_type`）时仅看 `notification_type`（trim/小写/下划线化）：含 `permission` → PERMISSION；含 `idle_prompt` / `question` / `elicitation` / `needs_input` / `awaiting_input` / `waiting_question` / `waiting_input` → QUESTION；`auth_success` 等其它 → `None`。
  - **防误报**：分类绝不读取 `message`/工具调用文本；`PreToolUse`/`PostToolUse`/`assistant_response`/`UserPromptSubmit` 等事件即使文本里出现 `permission_request`/`needs_permission`/`approval` 也返回 `None`；`Notification` + `notification_type: auth_success` + 含 permission 的 message 也返回 `None`（单测覆盖）。
  - 字段：`session_id`/`sessionId`/`thread_id`/`threadId`/`conversation_id`；`cwd`/`working_directory`/`project_dir` → 末级目录名，`project`/`project_name`/`workspace` 优先；`title`/`name`/`subject`，否则由 `message` 截取至 `MAX_HOOK_TITLE_CP=80` 码点（带省略号）作为标题；原始 `message` 仅保留在 `AgentItem.message`，永不进入胶囊文案。缺失 session_id 仍可解析（dedup key 见下），空/坏 JSON → `None`。
- **`Dedup` 状态机**：
  - `enabled == false`：`observe` 恒返回 `None` 且不记录。
  - 线程身份 key：非空 `thread_id`；否则 `hook:<project>:<title>`。
  - 只有**新进入** done/question/permission 才发出 `AgentEvent`；同一状态持续观测永不重复（即使远超冷却时间）。
  - **回到非告警态（`STATUS_OTHER`，如 running/idle）**：不发事件，同时清空该线程三个信号的冷却时间 → 之后再次进入 permission/question/done **立即可再次提醒**（PRD「线程恢复为 running 后再次触发 permission 允许再次提醒」）。
  - **冷却窗口**（默认 `60000 ms`，可 `dedup_with_cooldown` 覆盖；`DEFAULT_COOLDOWN_MS`）：在**未经过 running 重置**的情况下，同一 `(thread_id, status)` 于冷却窗口内不重复提醒；不同告警状态之间切换（permission↔question）在各自冷却期外可再次提醒；倒退时钟（`now_ms < last_emit_ms`）按仍在冷却处理。
  - `STATUS_OTHER`/未知状态永不产生事件；`AgentEvent` 不含 `message`，`emitted_ms = now_ms`。
- **胶囊文案 `to_pill_text(ev, max_title_chars)`**（默认中文；`to_pill_text_lang(ev, max_title_chars, lang)`：`lang == 0` 英文，其余中文）：
  - 返回 `(line1, line2)`：`line1 = "<project> · 向你提问 | 等待批准权限 | 已完成"`（英文 `asks a question | waiting for permission | finished`），`project` 为空回退 `"T3 Code"`；非告警状态返回 `("", "")`。
  - `line2` = `title`（为空时回退 `thread_id`）按 `max_title_chars` 个 **UTF-8 码点**截断；截断时末码点为 `…`（计入上限），绝不劈开多字节码点（CJK/emoji 单测覆盖）。**绝不使用 `AgentItem.message`**，解析期 hook 标题也已被限制到 80 码点。
- **点击计划 `open_plan(ev, window_found)`**：
  1. `window_found == true` 且 `deep_link_for(thread_id)` 非空 → `action = OPEN_DEEP_LINK`、`activate_window = true`、`deep_link = "t3code://thread/<percent-encoded thread_id>"`，同时**总是**填充 `copy_text = thread_id`、`toast = "线程标识已复制"` 作为宿主不支持该 deep-link 时的降级字段。
  2. `window_found == true` 且无 thread_id → `action = OPEN_ACTIVATE_COPY`、`activate_window = true`、`deep_link/copy_text/toast` 为空。
  3. `window_found == false` → `action = OPEN_NONE`、所有字段空/false，宿主不做任何动作、不报错。
  - **重要（诚实边界）**：`DEEP_LINK_PREFIX = "t3code://thread/"` 是**建议格式**，真实 T3 Code deep-link/URL scheme 需宿主/实机核实；若真实 scheme 不同或宿主未具备处理能力，必须走降级：激活 T3 Code 窗口 + 写剪贴板 `copy_text` + 提示 `toast`。`thread_id` 仅做路径段 percent-encode（RFC 3986 unreserved 原样），测试断言 `a b/c?d#e%f` → `t3code://thread/a%20b%2Fc%3Fd%23e%25f`。
- **安全红线（代码结构与注释明确）**：模块只产出导航/复制意图（thread 身份、建议 deep-link、待复制 thread_id），**没有任何“自动批准权限”“自动回复/发送”函数或字段**；`AgentEvent` 也不携带原始 message。宿主不得向 T3 Code / agent 进程发送批准、回复或键盘输入。

### 1.3 宿主接线（`src/main.blood` 片段，按当前代码实际 API 写）

**当前事实（已读 `main.blood`）**：`main.blood` 目前没有任何 `tidebar.pill` 状态/`pill_push` 调用（P2C pill 尚未接线），也没有 T3 Code 窗口查找/激活 helper。以下片段中 `pill_state: tidebar.pill.Pill`、`t3_window_found`、`agent_pending_ev` 为宿主需新增的状态/查询；本模块不依赖它们即可独立编译。

1) 建议的 `settings.Config` 字段（需 integrator 添加，本 worker 不改 `settings.blood`）：
`agents_enabled: bool = false`、`agents_state_dir: str = ""`、`agents_export_file: str = ""`、`agents_poll_active_ms: i32 = 2000`、`agents_poll_idle_ms: i32 = 15000`。构造 `AgentsCfg` 时直接映射。

2) 轮询（宿主定时循环；未开启时 `poll_interval_ms` 返回 0，必须直接跳过读取）：
```blood
let acfg = tidebar.ai_agents.AgentsCfg {
    enabled: agents_enabled,
    state_dir: agents_state_dir,
    export_file: agents_export_file,
    poll_active_ms: agents_poll_active_ms,
    poll_idle_ms: agents_poll_idle_ms,
}
let interval_ms = tidebar.ai_agents.poll_interval_ms(acfg, active_agent_count, foreground_active)
if interval_ms > 0 && now_ms - last_agents_poll_ms >= interval_ms {
    last_agents_poll_ms = now_ms
    // 宿主只读：优先 export_file，否则 state_dir 下状态快照（std.sys.Fs，错误/不存在按空串处理）
    let raw = read_agents_snapshot_text(acfg) // 返回已读文本或 ""
    let items = tidebar.ai_agents.parse_threads_json(raw)
    let i: u64 = 0
    while i < items.len() {
        let ev_opt = tidebar.ai_agents.observe(mut agents_dedup, items[i], now_ms)
        if ev_opt is .Some(ev) {
            let (l1, l2) = tidebar.ai_agents.to_pill_text(ev, 40)
            if std.text.len(l1) > 0 {
                agents_pending_ev = ev // 保留最近事件供胶囊点击时调用 open_plan
                let pev = tidebar.pill.event_new(tidebar.pill.KIND_NOTIFICATION, l1, l2, 0)
                let _ = tidebar.pill.pill_push(mut pill_state, pev)
            }
        }
        i += 1
    }
}
```
（`agents_dedup` 初始化：`let agents_dedup = tidebar.ai_agents.dedup_new(agents_enabled)`；开关切换时重建或保证 enabled 与设置一致。`active_agent_count` 可由最近一次解析中 `status == STATUS_OTHER ? 0 : 计数` 或线程状态自行统计；`foreground_active` 由宿主前台窗口判断。）

3) Hook 路径（若宿主接收 Claude Code hook stdin/文件）：`let it_opt = tidebar.ai_agents.parse_hook_event(raw_hook_text)` → 若 `Some(item)` 同样喂 `observe(mut agents_dedup, item, now_ms)`。

4) 胶囊点击（必须由用户显式点击触发；当前 `panel_pill` 点击仅回 `CLICK_OPEN_HOME`，宿主需新增 agent 分流并保留 `agents_pending_ev`）：
```blood
let plan = tidebar.ai_agents.open_plan(agents_pending_ev, t3_window_found)
if plan.action != tidebar.ai_agents.OPEN_NONE {
    if plan.activate_window {
        // 激活已打开的 T3 Code 窗口：用宿主现有窗口枚举/激活能力（win_enum.cpp / 现有 main 逻辑）
    }
    let used_deep_link = plan.action == tidebar.ai_agents.OPEN_DEEP_LINK && host_t3_supports_deep_link
    if used_deep_link {
        let _ = tidebar.bridge_launcher.open_url(plan.deep_link) // ShellExecuteW；真实 scheme 核实后才可用
    } else if std.text.len(plan.copy_text) > 0 {
        let raw = std.bytes.of_str(plan.copy_text)
        let _ = tidebar.bridge_clip.Native.write_text(raw.view_of())
        if std.text.len(plan.toast) > 0 { /* 胶囊/本地提示 plan.toast（如 "线程标识已复制"） */ }
    }
}
```
`host_t3_supports_deep_link` 未核实前请传 `false`（即一律走「激活窗口 + 复制 thread_id + 提示」），避免把未知 scheme 交给 ShellExecute。

5) 黑盒验收建议（未来）：临时目录写 synthetic state JSON fixture（`agents_export_file`），开启开关 → 断言胶囊出现 `Line1/Line2`；关闭开关修改 fixture → 断言零读取/无事件；点击胶囊按 `open_plan` 断言激活/剪贴板；**不连接真实 T3、不启动真实审批/回复**。

---

## 2. `src/ai_custom.blood`（PRD F-01 — Smooth 统一 schema + 自定义 https URL 模型）

### 2.1 公开常量 / 结构 / 函数（逐字复制）

```blood
pub const SRC_CUSTOM_URL: i32 = 5
pub const SRC_CUSTOM_JSON: i32 = 6

// Provider id used in AccountUsage / AcctEntry for custom quotas (0 Claude, 1 Codex, 2 T3
// are taken by tidebar.ai_usage; 3 is not used there and provider_label(3) returns "AI").
pub const PROVIDER_CUSTOM: i32 = 3

pub const WINDOW_OTHER: i32 = 0
pub const WINDOW_SESSION: i32 = 1
pub const WINDOW_WEEK: i32 = 2

pub const DEFAULT_CUSTOM_LABEL: str = "Custom"
pub const MAX_URL_LEN: u64 = 2048
pub const MIN_FETCH_INTERVAL_S: i64 = 60
pub const DEFAULT_FETCH_INTERVAL_S: i64 = 300
pub const MAX_RESET_MIN: i32 = 99999

pub fn valid_https_url(s: str) -> bool
pub fn iso8601_to_epoch(s: str) -> Option<i64>

pub struct CustomWindow {
    label: str          // original label/name/window/model text (trimmed), "" if absent
    kind: i32           // WINDOW_OTHER / WINDOW_SESSION / WINDOW_WEEK
    used_val: f64       // raw used value (quantity when of_val > 0, otherwise percent)
    of_val: f64         // raw limit/quantity; 0 means percentage mode
    used_pct: i32       // used percent clamped 0..100
    reset_at_sec: i64   // absolute reset epoch seconds, 0 unknown (may be in the past)
    reset_min: i32      // minutes until reset at parse-time now_sec; -1 unknown; 0 past/due
    minutes: i64        // window duration minutes from JSON, 0 unknown
}

pub struct CustomQuota {
    name: str
    windows: Vec<CustomWindow>
    session_pct: i32
    week_pct: i32
    reset_session_min: i32
    reset_week_min: i32
    reset_session_sec: i64
    reset_week_sec: i64
    has_session: bool
    has_week: bool
    valid: bool
}

pub fn parse_smooth_accounts(text: str, now_sec: i64) -> Vec<CustomQuota>
pub fn parse_smooth_one(text: str, now_sec: i64) -> Option<CustomQuota>

pub struct CustomUrlCfg {
    enabled: bool           // DEFAULT false: host makes zero requests while disabled
    url: str                // must pass valid_https_url
    interval_s: i64         // seconds between fetches; floor 60 (effective_interval_s)
    account_label: str      // optional display label override for this URL's account
}

pub fn cfg_default() -> CustomUrlCfg
pub fn effective_interval_s(interval_s: i64) -> i64
pub fn should_fetch(cfg: CustomUrlCfg, net_allowed: bool, last_fetch_sec: i64, now_sec: i64) -> bool

pub fn to_account_usage(q: CustomQuota, label_override: str) -> tidebar.ai_usage.AccountUsage
pub fn entry_from_quota(q: CustomQuota, label_override: str) -> tidebar.ai_accounts.AcctEntry
pub fn merge_custom(rows: Vec<tidebar.ai_accounts.AcctEntry>, quotas: Vec<CustomQuota>, max_rows: i32) -> (Vec<tidebar.ai_accounts.AcctEntry>, i32)
```

### 2.2 `valid_https_url` 规则（明确选定，逐条测试）

- **仅 `https://` 且大小写严格小写**：`HTTPS://` / `Https://` / `http://` / `ftp://` / 无 scheme 一律拒绝（`https://` 前缀精确匹配）。
- 总长 `9 <= len <= 2048`；**整串仅允许可打印 ASCII 0x21..0x7E**（拒绝空白、控制字符、`DEL`、非 ASCII/IDN）；额外拒绝反斜杠、双引号、单引号、`<`、`>`、`^`、反引号、`{`、`|`、`}`。
- 权威段（`https://` 后到首个 `/`、`?`、`#`）不得含 `@`、`[`、`]`：拒绝 `user:pass@` / `user@` / 任意嵌入凭据；**保守拒绝全部 IPv6 字面量（含 `[::1]`、`[fe80::1]`）**。
- host 非空；lowercase 后允许一个尾随点（去掉后再校验）。
  - 全数字/点形态按点分十进制 IPv4 严格解析：四段 1..3 位、每段 <=255、不允许前导零；拒绝 `0.x.x.x`、`10.x`、`127.x`、`169.254.x`、`192.168.x`、`172.16..31.x`；**允许公网 IPv4（含边界 `172.15.x`、`172.32.x`、`8.8.8.8`）**。`127.1`、`2130706433` 等非四段数字形态拒绝。
  - 否则按域名校验：>=2 个标签、每标签 1..63、`[a-z0-9-]`、标签首尾不得 `-`、总长 <=253、**最后标签不得全数字**；`localhost` 与 `*.localhost` 拒绝；单标签主机（如 `intranet`）拒绝（防内网解析）。
- 端口：可选，只能出现一个 `:`；端口为纯数字、长度 <=5、数值 1..65535（`443`、`8443`、`65535` 可用；`0`/`65536`/`abc`/空/多个冒号拒绝）。
- **不提供 localhost/局域网白名单开关**：这是保守默认（SSRF 防护优先）。若产品未来确实需要用户自定义本机地址，必须新增显式 opt-in 开关 + 安全评审 + C++ 侧限制（本轮不做，且 PRD 自定义 URL 是联网例外项，默认关）。
- 测试覆盖：`https://example.com`、带路径/查询/fragment、`:443`/`:65535`/`:8443`、`8.8.8.8`、`172.15.0.1`、`172.32.0.1`、`my-host.example.com` 为真；其余上述反例及超长 URL、`user:pass@`、`https://example.com@evil.com`、`https://[::1]/q`、`https://example.com/\tx`、反斜杠/引号/竖线/非 ASCII 全部为假。

### 2.3 Smooth schema 解析

- 输入形态：单账户对象 `{"name": "...", "windows": [...]}`、账户数组 `[ {...}, ... ]`、`{"accounts": [...]}`；`parse_smooth_one` 对单对象返回该账户，对数组/accounts 包装返回第一个有效账户；`parse_smooth_accounts` 返回全部有效账户（跳过缺 `windows`/空 windows/无可用 used 的条目）；空/坏 JSON/非对象/无 windows → 空 / `None`。
- `windows` 键别名：`windows` / `limits` / `quotas` / `windowsList` / `window_list`。
- 账户名别名：`name` / `account` / `account_name` / `accountName` / `label` / `provider` / `title` / `email`；无则 `""`。
- 窗口标签别名：`label` / `name` / `window` / `model` / `title` / `id`；`minutes` 别名：`minutes` / `window_minutes` / `windowMinutes` / `period_minutes` / `duration_minutes` / `window_min`（>0 才存储，仅作时长，不推导重置）。
- **used 计算优先级**：
  1. 直接百分比：`used_percent`/`used_percentage`/`used_pct`/`percent`/`percentage`/`usage_percent`/`usage_pct`/`pct` → 值即百分比；`used_val = 原值`, `of_val = 0`。
  2. `utilization`/`usage_ratio`/`used_ratio`/`ratio`：`<= 1.0` 视 0..1 比例 ×100，否则按百分比；`of_val = 0`。
  3. `used`/`consumed`/`spent`/`current` + `of`/`limit`/`total`/`max`/`cap`/`quota`/`allowance` → 数量比值 `used/of*100`；`used_val`/`of_val` 保留原始数量。
  4. `used` 无 `of` → 百分比（`of_val = 0`）。
  - `used_pct` 四舍五入并 clamp `0..100`（如 1/3→33、40/200→20、250/200→100、负值→0）；`used_val/of_val` 保留原始数值以便展示。
  - 窗口无任何可用 used → 该窗口跳过（全部跳过则账户无效）。
- **窗口归类 `classify_window(label, minutes)`**：label 小写后含 `session`/`5h`/`5-hour`/`5_hour`/`5 hour`/`5小时`/`5 小时`/`five_hour`/`five hour` → `WINDOW_SESSION`；含 `week`/`7d`/`7-day`/`7_day`/`7天`/`周` → `WINDOW_WEEK`；否则 `minutes == 300` → SESSION、`minutes == 10080` → WEEK；其余（如 `Tokens`）→ `WINDOW_OTHER`（保留在 `windows` 列表但映射不占 session/week 槽）。`session_pct`/`week_pct` 取各自类别**首个**窗口；缺失时为 0、reset -1、has_* false。
- **重置时间**：字段 `resets_at`/`reset_at`/`resetsAt`/`resetAt`/`reset_time`/`reset_epoch`/`reset`；接受 epoch 秒 / epoch 毫秒（数字或数字字符串，`> 1e12` 自动 `/1000`；`<= 0` 或 >1e14 视为未知）/ ISO-8601 字符串。`reset_at_sec` 保留解析后的绝对 epoch；`reset_min = ceil((reset_at_sec - now_sec) / 60)`、上限 99999；`reset_at_sec <= now_sec` → `reset_min = 0`（已过，视为可刷新）；缺失或非法 → `reset_at_sec = 0, reset_min = -1`。
- **纯 Blood ISO-8601 UTC 解析 `iso8601_to_epoch(s)`**：接受 `YYYY-MM-DD[T|t| ]HH:MM[:SS][.frac][Z|z|±HH:MM|±HHMM]`；无时区按 UTC，**绝不使用系统时区**；校验闰年/月天数/时分秒；拒绝尾随垃圾。已验证算例：
  - `1970-01-01T00:00:00Z` = `0`
  - `2000-02-29T00:00:00Z` = `951782400`
  - `2000-03-01T00:00:00Z` = `951868800`
  - `2024-02-29T12:00:00Z` = `1709208000`（闰日正确）
  - `2024-03-01T00:00:00Z` = `1709251200`
  - `2024-02-29T12:00:00+02:00` = `1709200800`；`2024-02-29T12:00:00-0500` = `1709226000`
  - 反例：`2023-02-29`、`1900-02-29`、`2024-04-31`、`2024-13-01`、`24:00`、`12:60`、尾随 `x`、`not-a-date`、空串 → `None`。
  - **注意（任务书笔误更正）**：任务书写的「`2000-03-01T00:00:00Z=951782400`」与公历事实不符；`951782400` 实际是 **`2000-02-29T00:00:00Z`**，`2000-03-01T00:00:00Z` 是 `951868800`。本实现与单测按正确时间戳断言，两个值均已覆盖。

### 2.4 URL 配置与节流

- `cfg_default()`：`enabled=false`、`url=""`、`interval_s=300`、`account_label=""`。
- `effective_interval_s`：`< 60`（含 0/负数）一律提升为 `MIN_FETCH_INTERVAL_S = 60`。
- `should_fetch(cfg, net_allowed, last_fetch_sec, now_sec)`：以下全部满足才 true：
  1. `cfg.enabled`；
  2. `net_allowed`（宿主传入的隐私门结果）；
  3. `valid_https_url(cfg.url)`；
  4. `last_fetch_sec <= 0`（从未拉取）或 `now_sec >= last_fetch_sec + effective_interval_s(cfg.interval_s)`。
  时钟回拨（`now_sec < last_fetch_sec`）返回 false。
- **隐私门精确调用（宿主必须执行）**：
  ```blood
  let net_ok = tidebar.privacy_cfg.is_net_allowed(priv_cfg, tidebar.privacy_cfg.NET_AI_CUSTOM_URL)
  // privacy_cfg.is_net_allowed(c: PrivacyCfg, net_id: i32) -> bool（master_block 总闸优先；默认全关 false）
  let ok = tidebar.ai_custom.should_fetch(url_cfg, net_ok, last_fetch_sec, now_sec)
  ```
  `NET_AI_CUSTOM_URL = 4`（已在 `src/privacy_cfg.blood` 定义）；纯模型不读隐私配置。

### 2.5 与现有 AI 行合并（类型转换 + merge 规则）

- `to_account_usage(q, label_override) -> tidebar.ai_usage.AccountUsage`：`provider = PROVIDER_CUSTOM(3)`、`label = trim(label_override) 非空 ? 之 : (q.name 非空 ? q.name : "Custom")`、`window_5h_pct = q.session_pct`、`window_week_pct = q.week_pct`、`reset_5h_min = q.reset_session_min`、`reset_week_min = q.reset_week_min`、`valid = true`。数值语义与 `ai_accounts`/`panel_ai` 一致（used 百分比 0..100、reset 分钟 -1 未知）。单测验证 `panel_ai.usage_line(u) == "5 小时 23% · 本周 41%"`。
- `entry_from_quota(q, label_override) -> tidebar.ai_accounts.AcctEntry`：`key_str = "custom:<ascii-lower(label)>"`、`label = 显示名`、`source_kind = SRC_CUSTOM_JSON(6)`、`provider = PROVIDER_CUSTOM(3)`、`used_5h/used_week` 同 used 百分比、`reset_5h/reset_week` 同 reset 分钟。`SRC_CUSTOM_URL(5)` 供宿主对 URL 来源做来源标记（本函数默认用 SRC_CUSTOM_JSON；如需区分可在宿主侧改 source_kind）。
- **显示前缀注意**：`panel_ai.provider_title(provider, label)` 用 `ai_usage.provider_label(provider)` 生成前缀；`provider=3` 现返回 `"AI"`，因此面板标题会显示 `AI · <label>`（不改 `ai_usage.blood` 的前提下 cosmetic 边界；宿主若需 "Custom" 前缀，应在面板层自行标题化或另开集成小改）。
- `merge_custom(rows, quotas, max_rows) -> (Vec<AcctEntry>, i32)`：
  - 保留 `rows` 原顺序；`valid=false` 的 quota 跳过；
  - 每个 quota 转成 row（key `custom:<lower label>`）；同 key 已存在则原位合并：新 quota **有值的窗口**（`used > 0 || reset >= 0`）覆盖旧窗口，缺失窗口保留旧值；新 key 追加到末尾（同批重复 key 同样合并）；
  - `max_rows > 0`：只返回前 `max_rows` 行（既有行优先，其后按 quota 顺序），第二返回值 = 被截掉的行数（面板 3 行已满时 = 自定义溢出数，宿主可显示「还有 N 个」或改用不限量列表）；`max_rows <= 0`：不截断，返回全部，第二值 0。
  - 单测覆盖：追加/保序、同 key 合并补窗、3 行已满 `dropped=2`、`max_rows=0` 返回 5 行、空槽位填充、无效 quota 跳过。

### 2.6 宿主接线（F-01 自定义 URL / 本地 JSON 文件）

- **http 能力现状（已读 `win/net_winhttp.cpp`）**：已有导出
  `int32_t tb_http_get(const uint8_t* url_utf8, size_t url_len, uint8_t* out, size_t out_cap, int32_t timeout_ms)`
  （`src/weather_bridge.blood` 已封装为 `tidebar.bridge_weather.Native.http_get(url: [u8], mut out: [u8], timeout_ms: i32)` 与 `http_status_code()`；返回字节数 >=0，负值为错误，-8=缓冲区不足，-9=超时，-10=bad URL）。
- **⚠️ 必须提醒宿主的安全缺口**：`tb_http_get` 本身接受 `http://` 与任意 host（含内网），且 `WinHttpOpen` 使用默认会话（WinHTTP 会话级 Cookie 行为未显式禁用，虽未主动设置 Cookie/Authorization 头，UA 仍是 `Tidebar/0.1 (weather)`）。因此：
  1. **调用前必须先 `valid_https_url(cfg.url)` / `should_fetch`**，绝不可把未经校验的 URL 直接交给 `tb_http_get`（`should_fetch` 已内含 `valid_https_url` 门；不要绕过它另调 http_get）；
  2. 为严格满足 PRD「自定义 URL 必须 HTTPS、无 Cookie」，建议后续在 `win/net_winhttp.cpp` 增加 https-only/`WINHTTP_DISABLE_COOKIES` 的专用导出或参数，并在 C++ 层再次拒绝 `http://` 与私网 host（本 worker 未改 C++/package 文件，此项需宿主/后续集成处理）；
  3. 响应不写日志正文；非 2xx/解析失败静默保留上一份 quota，不清空已有数据。
- **宿主拉取片段（需要 `provide { tidebar.bridge_weather.Native }` 并把 service 加进 `run_app needs`；`package.blood` 已有 `win/net_winhttp.cpp` 与 `winhttp` lib，无需追加）**：
  ```blood
  let net_ok = tidebar.privacy_cfg.is_net_allowed(priv_cfg, tidebar.privacy_cfg.NET_AI_CUSTOM_URL)
  if tidebar.ai_custom.should_fetch(url_cfg, net_ok, ai_url_last_fetch_sec, now_sec) {
      ai_url_last_fetch_sec = now_sec
      let ub = std.bytes.of_str(url_cfg.url)
      let buf = Vec.zeroed_u8(16384)
      let n = tidebar.bridge_weather.Native.http_get(ub.view_of(), mut buf, 8000)
      if n >= 0 {
          let taken = if n.to_u64() > 16384u64 { 16384u64 } else { n.to_u64() }
          let body = buf.to_str_range(0, taken) catch { std.Malformed {} => "" }
          let q_opt = tidebar.ai_custom.parse_smooth_one(body, now_sec)
          if q_opt is .Some(q) {
              let row = tidebar.ai_custom.entry_from_quota(q, url_cfg.account_label)
              // 写入 ai_url_q / ai_url_success_sec；失败时保留旧值
          }
      }
  }
  ```
- **接入 `panel_ai` 的 3 行**：当前 `main.blood` 直接传 `ai_usage.load_local(0..2)` 三个 `AccountUsage`。宿主两选一：
  - 若已接 `ai_accounts.collect(blobs, now)`：`let (merged, dropped) = tidebar.ai_custom.merge_custom(rows, quotas, 3)`，再对前三行 `ai_accounts.to_usage(merged[i])` 喂 `panel_ai.draw`；`dropped > 0` 可显示「还有 N 个自定义账户」，或另用 `merge_custom(rows, quotas, 0)` 做完整列表；
  - 未接 `ai_accounts` 时：可在 `load_local` 返回空/占位时用 `to_account_usage(q, "")` 填入空槽位，自定义行会以 `AI · <label>` 标题呈现。
- **F-01⑤ 自定义本地 JSON 文件**：宿主用 `std.sys.Fs` 读用户指定路径文本 → 直接喂 `tidebar.ai_custom.parse_smooth_one` / `parse_smooth_accounts`（与 URL 响应同一解析器），按宿主节流（如 5 分钟）重读；无需新 C++。
- 建议 settings 字段（需 integrator 添加）：`ai_url_enabled: bool = false`、`ai_url: str = ""`、`ai_url_interval_s: i64 = 300`、`ai_url_label: str = ""`；UI 文案须说明会把用户填写的完整 URL 发送到该地址（与 `NET_AI_CUSTOM_URL` 的 `net_description` 一致），默认关闭。

---

## 3. 安全红线（模型 + 宿主共同遵守）

- **F-03**：模型只输出导航/复制意图；**任何情况下不得自动批准权限、不得自动回复/发送消息/模拟键盘输入**。只有用户点击胶囊后才允许激活窗口/打开已核实的 deep-link/复制 thread_id。未核实 T3 Code 真实 URL scheme 前一律使用「激活已有窗口 + 复制 thread_id + 提示」降级。`deep_link` 已对 `thread_id` 做 percent-encode，避免路径注入。
- **F-01**：自定义 URL 默认关闭且受 `privacy_cfg` 总闸与 `NET_AI_CUSTOM_URL` 子开关双重约束；仅允许公网 https（拒绝 http、 credentialed URL、localhost/环回/私网/IPv6 字面量）；不发送 Cookie/Authorization；不在日志或错误消息中输出完整响应/URL 凭据；解析失败静默处理；本地 JSON 路径与响应内容只在本机内存/配置中。
- **验证边界**：本轮仅纯 CPU 单测（无 GUI、无外网、无真实 T3/Claude/Codex、无剪贴板/窗口副作用）；不运行 `blood build`、不启动 `tidebar.exe`、不 `taskkill`、不接触真实登录态。

---

## 4. 诚实边界：已覆盖 vs 仍需宿主/实机

**模型已覆盖（单测锁定）**
- F-03：默认关零轮询间隔信号；2s/15s 节流；thread 快照与 hook 双输入解析（字段/状态/毫秒时间戳容错）；防误报分类；去重/状态迁移/running 重武装/冷却；中文+英文胶囊文案；安全 UTF-8 码点截断；三分支点击计划与 percent-encode；失败输入不崩。
- F-01（部分）：Smooth 单/多账户解析（used/of 与百分比别名、clamp、session/week 归类、minutes 回退、epoch 秒/毫秒/数字字符串与纯 Blood ISO-8601 闰年/偏移解析、过期重置=0）；严格 https URL/SSRF/凭据校验；URL 配置默认关、60s 下限、`should_fetch`（含隐私 bool 与时钟回拨）；`AccountUsage`/`AcctEntry` 转换与 `merge_custom` 三行/不限量/溢出计数。

**仍需宿主或后续批次（本 worker 按规则未改任何既有文件/未写 C++）**
- F-03：`main.blood` 的 Pill 上屏与点击路由（当前 main 未接 `tidebar.pill`；`panel_pill` 点击仅 `CLICK_OPEN_HOME`，需保留 `AgentEvent` 并在点击分支调用 `open_plan`）；T3 Code 状态目录/导出文件真实格式与读取（当前为容错 fixture 驱动，真实 T3 schema 未实机确认）；T3 窗口查找/激活 helper；真实 T3 deep-link scheme 核实（未核实前应走复制降级）；设置 → 通知/Agents 开关 UI（默认关）；黑盒 fixture 写入测试与胶囊截图验收。
- F-01：自定义 URL 实际 WinHTTP 拉取接线（需要 `bridge_weather.Native` provide/needs；建议 C++ 增补 https-only/禁 Cookie，当前 `tb_http_get` 自身允许 http/任意 host 且未显式禁 Cookie）；设置页自定义 URL 列表/标签/开关 UI 与隐私说明；本地自定义 JSON 路径选择 UI；自定义账户在 `panel_ai` 的正式多账户呈现（当前面板固定 3 行，`PROVIDER_CUSTOM` 前缀显示为 `AI ·`，`merge_custom` 的 `dropped` 可供宿主显示 `+N`）；其它 F-01 来源（T3/Claude/Codex/statusLine）由已有模块/其它批次负责。
