# B2c — C-04 通知规则（安全链接/动作解析 + 按应用静音 + 正文空白折叠）状态

- Worker: b2-code-spike / task_aafa27b68da8 / dispatch ctx_35020975bf1e
- Worktree: `C:\Users\18225\orca\workspaces\Tidebar\b2-code-spike`（已 `git merge main` 对齐最新 main）
- 契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-NOTIFY-RULES.md`（已写）
- 严格边界：仅新建 `src/notify_rules.blood`（纯 Blood，零 extern service）；未改现有文件、未 push/merge main、未运行 `tidebar.exe`/GUI/模拟键鼠。

## 已完成

- [x] `src/notify_rules.blood`（namespace `tidebar.notify_rules`）：
  - `extract_http_url`：只认 `http://`/`https://`（大小写不敏感判 scheme、保留原文），`://` 后 ≥2 字符，
    URL 终止于 ASCII 空白/换行/`<>"'`/中文标点（`，。；：！？）（】【》》「」“”‘’…` 等），尾部句读
    `. , ; : ! ?` 与不配对 `)]}` 裁剪（`a(b)?x=1` 完整保留、`(url)` 去外层括号），上限 2048 字节且
    UTF-8 码点安全；`ftp/file/javascript/data/mailto/tel/slack/ms-teams` 不返回 URL；以
    `javascript:/vbscript:/data:/file:` 开头的文本整段拒绝（防内嵌 http 泄漏）。
  - `click_plan(text, app) -> Plan{action,url,app}`：http(s) → `ACT_OPEN_URL`；否则 app 非空 →
    `ACT_FOCUS_APP` 且 `url == ""`；否则 `ACT_NONE`；私有/危险 scheme 永不进 `url` 字段。
  - mutes：`is_muted`（ASCII 大小写不敏感子串、忽略空 pattern）、`add_mute`（trim/忽略空/去重）、
    `remove_mute`（大小写不敏感移除，返回 bool）、`visible_indices`（保序原下标）、
    `mutes_to_json`/`mutes_from_json`（转义/解析、`\uXXXX`+代理对、损坏回空 Vec）。
  - `clean_body`：`\r\n\t`/空格/VT/FF 折叠为单空格 + trim；>160 码点截断 + `…`（UTF-8 边界安全）。
  - `app_name_matches`（双向大小写不敏感子串，供宿主激活应用）与 `contains_ci`。
  - 测试 **35 条**全绿。
- [x] 契约：`notify_fetch` 包 `clean_body`、`notify_focus_app` helper、`panel_id == 11` 的 `act 400..405`
  真实替换片段（`pre_scroll` + `nt_items[slot]`、`Native.open_url(ptr,len)`、`launcher.scan/name/open`、
  `sm_close`）、可选静音过滤 `notify_reload` + 6 处调用点；临时副本
  `C:/Users/18225/AppData/Local/Temp/b2c_contract_check` 贴入全部片段后 `blood check` → `ok: check`。
- [x] commit 仅 `src/notify_rules.blood`：`0bd2dac feat(c04): safe notification click rules, per-app mutes and body cleanup`
- [x] 契约/状态已写主工作树 `.collab/prd-wave/`；未 push、未改现有文件

## 验证记录

- `blood check` → `ok: check`
- `blood test -k notify_rules` → `picked=35 executed=35 passed=35 failed=0`
- 临时副本全片段 `blood check` → `ok: check`
- 未跑全量 `blood test`/`blood build`（遵循协调者安静窗口要求）

## 备注

- 当前 main 中 `nt_items` 已是显示顺序，`nt_order[slot]` 仅映射宿主缓存索引（clear_one 用）；契约明确
  点击取 `nt_items[slot]`，避免误用 `nt_order` 取 item。
- 未做 GUI 验证；集成后由 integrator 手测 https 打开/私有 scheme 回退应用/危险 scheme 不打开/空 body 折叠。
