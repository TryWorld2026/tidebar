# CONTRACT — C-04 通知点击安全链接/动作解析 + 按应用静音 + 正文空白折叠（`src/notify_rules.blood`）

- Worktree: `TryWorld2026/b2-code-spike`（已 `git merge main` 对齐最新 main）
- 唯一新增文件：`src/notify_rules.blood`（namespace `tidebar.notify_rules`，纯 Blood、零 extern service、零 I/O）
- 测试：同文件 **35 条**；`blood check` → `ok: check`；`blood test -k notify_rules` → **35/35 全绿**
- 共享：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-NOTIFY-RULES.md`、`status/b2c-notify-rules.md`

## 1. API（`src/notify_rules.blood`）

```blood
pub const ACT_NONE: i32 = 0
pub const ACT_OPEN_URL: i32 = 1
pub const ACT_FOCUS_APP: i32 = 2
pub const MAX_URL_LEN: u64 = 2048
pub const BODY_MAX_CHARS: i32 = 160

pub struct Plan {
    action: i32
    url: str    // ACT_FOCUS_APP / ACT_NONE 时恒为 ""；绝不填私有/危险 scheme
    app: str
}

pub fn extract_http_url(text: str) -> str
pub fn click_plan(text: str, app: str) -> Plan
pub fn is_muted(mutes: Vec<str>, app: str) -> bool
pub fn add_mute(mut mutes: Vec<str>, app: str)
pub fn remove_mute(mut mutes: Vec<str>, app: str) -> bool
pub fn visible_indices(apps: Vec<str>, mutes: Vec<str>) -> Vec<i32>
pub fn mutes_to_json(mutes: Vec<str>) -> str
pub fn mutes_from_json(json: str) -> Vec<str>
pub fn clean_body(text: str) -> str
pub fn app_name_matches(want: str, candidate: str) -> bool
pub fn contains_ci(hay: str, needle: str) -> bool
```

### 1.1 `extract_http_url` / `click_plan`

- 只识别 `http://` 与 `https://`（ASCII 大小写不敏感判 scheme，返回原文大小写）；`://` 后至少 2 个非分隔字符；总长上限 2048 字节（超出按 UTF-8 码点安全截断）。
- 终止字符：ASCII 空白/换行/`\t`、`< > " '`、中文标点（`，。；：！？）（】【》》「」` 等全角/CJK 标点、`“”‘’…`、全角空格）；**`)]}` 保留在 URL 内，再按括号配对截断尾部**（`(https://a/x)` → `https://a/x`；`https://a/x(b)?q=1` 完整保留；`...Foo_(bar)` 配对保留）。
- 尾部句读 `. , ; : ! ?` 自动裁掉（`https://a/x.` → `https://a/x`）。
- 非 http(s) 协议一律不返回 URL：`ftp://`、`file://`、`javascript:`、`data:`、`mailto:`、`tel:`、`slack://`、`ms-teams://`；对以 `javascript:`/`vbscript:`/`data:`/`file:` 开头的文本整段拒绝（防止 `javascript:alert('https://…')`、`data:text/html,http://…` 内嵌 http 泄漏）。
- scheme 前一字节若是 ASCII 字母/数字则跳过（`xhttps://…` 不算 URL）；`http:// 和 https://ok` 会跳过无效首个并找到后面的有效 URL。
- `click_plan(text, app)`：
  - 有合法 http(s) URL → `ACT_OPEN_URL`，`url` = 该 URL，`app` = trim 后的输入 app；
  - 否则 `app` trim 后非空 → `ACT_FOCUS_APP`，`url == ""`，`app` = trim 后 app；
  - 否则 → `ACT_NONE`，`url == ""`，`app == ""`。
- Smooth「Limits and faces」规则落地：只有任何人都能打开的 http(s) 链接才用浏览器打开；`slack://`、`ms-teams:` 等私有 scheme 绝不猜测执行，改为激活对应应用。

### 1.2 按应用静音

- `is_muted(mutes, app)`：`app` trim 后非空；对每个 trim 后非空的 mute pattern 做 ASCII 大小写不敏感子串匹配（`"Slack"` 命中 `"Slack Technologies"`；`"微信"` 命中 `"微信桌面版"`）；空 pattern 忽略。
- `add_mute(mut mutes, app)`：trim、忽略空、ASCII 大小写不敏感去重（不会把 `slack` 再加到 `Slack`）。
- `remove_mute(mut mutes, app) -> bool`：trim 后大小写不敏感移除所有等值项；返回是否移除过。
- `visible_indices(apps, mutes) -> Vec<i32>`：保持输入顺序返回未静音项的原下标。
- `mutes_to_json` / `mutes_from_json`：紧凑 JSON 字符串数组（`["Slack","Teams"]`）；转义 `\" \\ \n \r \t \b \f` 与 `\u00XX` 控制字符，UTF-8 原样输出；解析支持空白、`\/`、`\uXXXX` 与代理对（`\ud83d\ude00` → 😀）；任何损坏（非数组、非字符串、尾逗号、坏转义、尾部垃圾、裸控制字符）**整段回空 `Vec`**。
- `app_name_matches(want, candidate)`：trim 后双向 ASCII 大小写不敏感子串（`"Slack"`↔`"Slack Technologies"`、`"Microsoft Teams"`↔`"Teams"`）；空值 false。供「激活发送者应用」回退使用。

### 1.3 正文清洗 `clean_body`

- 把 `\r \n \t`（及空格、VT/FF）连续串折叠为单个空格，并 trim 首尾；整串只有空白 → `""`（修复 Spike 里 toast body 仅 `\n\t\t\t` 的空行问题）。
- 超过 160 个 Unicode 码点时截断为前 160 个码点 + `…`（结果 ≤ 161 字符 / ≤ 164 字节视内容而定）；按 UTF-8 码点边界切，不切断中文/emoji；200 个中文字符 → 160×3 + 3 = 483 字节、161 字符、有效 UTF-8。
- 实测：200 中文字符、emoji 边界、160 整、161 截断、纯空白、混合换行/制表符均有测试。

---

## 2. 接线补丁（给 integrator；已在仓库外临时副本贴入全部片段后 `blood check` → `ok: check`）

> 临时副本：`C:/Users/18225/AppData/Local/Temp/b2c_contract_check`（复制 `src/`、`win/`、`package.blood`）。以下按当前 `src/main.blood` 的 `notify_fetch` / `notify_reload` / `panel_id == 11` 锚点编写。

### 2.1 必选：`notify_fetch` 组装 body 时包一层 `clean_body`

`src/main.blood` `notify_fetch()` 内（当前 `body: std.text.from_utf8_lossy(bb.view_range(0, clamp_len(bn, 2048))),` 一行）：

```diff
-            body: std.text.from_utf8_lossy(bb.view_range(0, clamp_len(bn, 2048))),
+            body: tidebar.notify_rules.clean_body(std.text.from_utf8_lossy(bb.view_range(0, clamp_len(bn, 2048)))),
```

### 2.2 必选：行点击 `act >= 400` 接 `click_plan`（替换 no-op 注释）

**(a) 在 `src/main.blood` `notify_reload` 之后、`run_app` 之前新增 helper**（`needs` 只需 `tidebar.bridge_launcher.Native`，`scan/name/open` 均为现有导出）：

```blood
// C-04: open the launcher entry that owns a notification app name (case-insensitive
// substring either way). Returns true when a shortcut was opened; never guesses private
// URL schemes. The caller closes the notification panel either way.
priv fn notify_focus_app(app: str) -> bool needs { tidebar.bridge_launcher.Native } {
    let want = std.text.trim(app)
    if std.text.len(want) == 0 { return false }
    let cnt = tidebar.bridge_launcher.Native.scan()
    if cnt <= 0 { return false }
    let i: i32 = 0
    while i < cnt {
        let nb = std.bytes.Bytes.zeroed(256)
        let bn = tidebar.bridge_launcher.Native.name(i, mut nb)
        if bn > 0 {
            let nm = std.text.from_utf8_lossy(nb.view_range(0, bn.to_u64()))
            if tidebar.notify_rules.app_name_matches(want, nm) {
                let _ = tidebar.bridge_launcher.Native.open(i)
                return true
            }
        }
        i += 1
    }
    false
}
```

**(b) `panel_id == 11` 点击分支：在 `act == 210` 后（`repaint = true` 前）把原 400..405 no-op 注释替换为**：

当前原文（约 2700 行附近）：

```blood
                            } else if act == 310 {
                                let _ = tidebar.bridge_notify.Native.open_settings()
                            } else if act == 210 {
                                sm_close = true
                            }
                            // 400..405 row body click: opening the owning app is not implemented
                            // yet; keeping it a no-op avoids surprising window switches.
                            repaint = true
```

替换为：

```blood
                            } else if act == 310 {
                                let _ = tidebar.bridge_notify.Native.open_settings()
                            } else if act == 210 {
                                sm_close = true
                            } else if act >= 400 && act < 406 {
                                // C-04: row body click. Only a plain http(s) URL is opened in
                                // the browser; private/dangerous schemes fall back to focusing
                                // the owning app (never passed to ShellExecute).
                                let slot = pre_scroll + (act - 400)
                                if slot >= 0 && slot.to_u64() < nt_items.len() {
                                    let item = nt_items[slot.to_u64()]
                                    let plan = tidebar.notify_rules.click_plan("${item.title}\n${item.body}", item.app)
                                    if plan.action == tidebar.notify_rules.ACT_OPEN_URL {
                                        let ucs = std.ffi.CStr.from_str(plan.url) catch { std.Malformed {} => c"" }
                                        let _ = tidebar.bridge_launcher.Native.open_url(ucs.as_ptr(), ucs.len())
                                    } else if plan.action == tidebar.notify_rules.ACT_FOCUS_APP {
                                        let _ = notify_focus_app(plan.app)
                                    }
                                    sm_close = true
                                }
                            }
                            repaint = true
```

说明（重要，避免索引写错）：
- 当前 main 的 `nt_items` **已经是显示顺序**（`notify_display(names, order)` 重排后的结果）；`nt_order[slot]` 只是「显示槽位 → 宿主缓存索引」（`clear_one(idx)` 用）。因此取被点击项用 `nt_items[slot]`；`nt_order` 不用于取 item。如果后续重构把 `nt_items` 改回缓存顺序，请改成 `nt_items[nt_order[slot].to_u64()]`。
- `slot = pre_scroll + (act - 400)`：`click()` 可能微调 `nt_scroll`，与现有 clear 分支一样使用点击前快照 `pre_scroll`（行点击时通常不变；边界 `slot` 校验同样保护）。
- `click_plan` 的输入为 `title + "\n" + body`（标题里也常带链接；`clean_body` 已在 fetch 层处理过 body）。`Plan.url` 在 `ACT_FOCUS_APP/ACT_NONE` 恒为空，**只有 `ACT_OPEN_URL` 才调用 `Native.open_url`**。
- `Native.open_url(ptr_addr, byte_len)` 真实签名是 `(u64, u64)`，字符串需经 `std.ffi.CStr.from_str(...)`（与现有 `sm_activate` 的 `open_target` 写法一致）；`tidebar.bridge_launcher.open_url(url: str)` 是同一 C 符号的便捷包装，但直接 `Native.open_url` 与现有 main 风格一致。
- `ACT_FOCUS_APP`：`notify_focus_app` 调 `launcher.Native.scan()` → 遍历 `name(i)` 比较 `app_name_matches` → `open(i)`；找不到只关闭面板（`sm_close = true` 仍会执行）；不把任何私有 scheme 传给 ShellExecute。
- `sm_close = true` 走现有通用收尾（`panel_id = 0` + `set_key_mode(0)` + `repaint`），等价于任务要求的关面板。

### 2.3 可选：按应用静音过滤通知列表（已临时副本编译通过）

不改菜单/设置也可以先只接模型；若本轮接静音列表，按下面三处改（需全部改，否则 `notify_reload` 签名不匹配）：

**(a) 状态（`let nt_order: Vec<i32> = Vec.new()` 之后）**：

```blood
    // Optional C-04 per-app mute list (JSON string array, e.g. loaded from settings).
    let nt_mutes: Vec<str> = Vec.new()
```

（可选用 `tidebar.notify_rules.mutes_from_json(<settings mutes 文本>)` 初始化；增删用 `add_mute(mut nt_mutes, app)` / `remove_mute(mut nt_mutes, app)`；持久化用 `mutes_to_json(nt_mutes)`。）

**(b) `notify_reload` 签名与过滤逻辑**（把 `let items = notify_display(names, order)` 后的部分改为）：

```blood
priv fn notify_reload(mut sel: i32, mut scroll: i32, mutes: Vec<str>) -> (Vec<tidebar.notify.NotifyItem>, Vec<i32>)
    needs { tidebar.bridge_notify.Native } {
    let _ = tidebar.bridge_notify.Native.poll()
    let names = notify_fetch()
    let order = tidebar.notify.newest_first(names)
    let display = notify_display(names, order)
    // C-04 per-app mute filter: keep display-order items whose app is not muted, and
    // rebuild the slot -> host cache index map so clear_one() still removes the right toast.
    let disp_apps: Vec<str> = Vec.new()
    let di: u64 = 0
    while di < display.len() {
        disp_apps.push(display[di].app.clone())
        di += 1
    }
    let keep = tidebar.notify_rules.visible_indices(disp_apps, mutes)
    let items: Vec<tidebar.notify.NotifyItem> = Vec.new()
    let order2: Vec<i32> = Vec.new()
    let ki: u64 = 0
    while ki < keep.len() {
        let slot = keep[ki].to_u64()
        items.push(display[slot].clone())
        order2.push(order[slot])
        ki += 1
    }
    let total = items.len().to_i32()
    let s = tidebar.notify.move_sel(sel, 0, total)
    sel = s
    scroll = tidebar.notify.scroll_for(s, scroll, total)
    (items, order2)
}
```

**(c) 全部 6 处调用点**（cmd 291 打开面板处 + 面板内 clear/refresh 等）：

```diff
- notify_reload(mut nt_sel, mut nt_scroll)
+ notify_reload(mut nt_sel, mut nt_scroll, nt_mutes)
```

> 过滤后 `nt_items` 与 `nt_order` 保持同长同序：点击行取 `nt_items[slot]`，清除行取 `nt_order[slot]` 映射到宿主缓存索引，仍然正确。

---

## 3. 安全与诚实边界

- **不执行私有 scheme**：只有 `extract_http_url` 返回非空（必为 `http://`/`https://`）时 `Plan.action == ACT_OPEN_URL` 并调用 `open_url`；其余情况 `Plan.url == ""`，只走 launcher 名称匹配或关闭面板。`javascript:`/`data:`/`file:`/`vbscript:` 即使开头文本里内嵌 `https://…` 也被整段拒绝（测试覆盖）。
- **URL 解析是保守启发式**，不是完整 RFC 3986：只按空白/引号/尖括号/中文标点终止 + 尾部句读/括号配对裁剪；不验证域名/IDN/端口合法性；`https://ab` 这类 2 字符主机按任务最低规则接受；不解析相对链接/裸域名（`example.com` 不打开）。
- **`clean_body` 仅折叠 ASCII 空白**（空格、`\t\r\n\v\f`），不折叠全角空格/不删其它控制字符；超过 160 码点截断并加 `…`；已在 `notify_fetch` 层统一生效，面板绘制与 `item_snippet` 都会拿到干净正文。
- **静音列表**：`is_muted` 是子串匹配（如 pattern `"Teams"` 会静音 `"Microsoft Teams"`），这是有意宽松；pattern 为空忽略。`mutes_from_json` 对损坏输入回空列表（不保留部分数据）；不校验重复项。
- **未做 GUI/运行时验证**（任务仅允许 `blood check` + `blood test -k notify_rules`）：contract 片段在仓库外临时副本 `blood check` 通过；集成后由 integrator 在安静会话手测：点带 https 通知 → 浏览器打开且面板关闭；点 `ms-teams://` 通知 → 不调用 ShellExecute 私有 scheme、尝试打开 Teams 或仅关面板；`javascript:` 通知不打开任何 URL；`\n\t\t` body 不再出现空行。
- 仅新增 `src/notify_rules.blood`，未改 `notify.blood` / `main.blood` / 任何现有文件。

## 4. 验证记录

- `blood check` → `ok: check`
- `blood test -k notify_rules` → `picked=35 executed=35 passed=35 failed=0`
- 临时副本贴入 §2.1 + §2.2 + §2.3 全部片段 → `blood check` → `ok: check`
- 未跑全量 `blood test` / 未构建（按协调者安静窗口要求；只跑本模块 `-k`）
