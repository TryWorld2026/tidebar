你是 Tidebar PRD 冲刺的续作 worker（沿用你当前工作树 `C:/Users/18225/orca/workspaces/Tidebar/b2-code-spike`，先 `git status` 确认干净后 `git merge main` 对齐最新 main）。
**Integration Pass 1 integrator 正在独占 Tidebar GUI —— 禁止运行 `tidebar.exe`、禁止 GUI verify、禁止 `taskkill`、禁止模拟鼠标键盘！** 只跑 `blood check` 与 `blood test -k notify_rules`。
只新建一个文件；绝不 push/merge main。共享契约/status 写主工作树绝对路径 `E:/CodingXM/Tidebar/.collab/prd-wave/...`。Blood：`let` 可重赋值、无 `let mut`、`mut` 参数、无分号、`while`、顶层 `test`；含 `str` 的 struct 不加 `@derive(Copy)`。

# 任务：PRD `C-04` 通知点击安全链接/动作解析 + 按应用静音 + 正文空白折叠（`src/notify_rules.blood`）
状态文件：`E:/CodingXM/Tidebar/.collab/prd-wave/status/b2c-notify-rules.md`
契约文件：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-NOTIFY-RULES.md`

## 你的文件（只新建这一个纯 Blood 文件；零 extern service）
- `src/notify_rules.blood`（namespace `tidebar.notify_rules`，测试同文件）

## 先读（只读）
1. `src/notify.blood`（`NotifyItem { app, title, body, time_ms }` 字段）与 `src/main.blood` 当前 `panel_id == 11` 通知点击分支（找 `act >= 400` 那块现在是 no-op，契约给精确替换补丁让行点击可用！）；`src/launcher_bridge.blood` 的 `open_url`/`open_target` 精确签名（`(url: str)` 字符串直接传还是 CStr 指针，读准！）。
2. Smooth `DESIGN.md`「Limits and faces」行为规则（只读行为不抄代码）：**只有任何人都能打开的 `http://`/`https://` 地址才用浏览器打开；只有发送者懂的私有 scheme（`slack://`、`ms-teams:` 等）绝不乱猜执行，改为激活对应应用**。非 http(s) 的协议（含 `javascript:`、`file://`、`data:`）一律不返回 URL！

## 交付（≥ 24 条测试）
1. `extract_http_url(text: str) -> str`：找出文本中第一个完整的 `http://` 或 `https://` URL（大小写敏感 `http`/`https` 或兼容小写转换后判断；遇到空白、换行、中文标点 `，。；：！？）】》」"`、英文 `<>"'` 或尾部 `)`/`]`/`}` 合理截断（简单规则：遇到空白或上述分隔字符停止；URL 必须 `://` 后至少 2 个非分隔字符才认；长度上限 2048）。只匹配 `http://` 与 `https://` 开头，`ftp://`/`file://`/`javascript:`/`data:` 一律不匹配！
2. `click_plan(text: str, app: str) -> Plan`（`Plan { action: i32, url: str, app: str }` 普通 struct）：
   - `ACT_NONE=0, ACT_OPEN_URL=1, ACT_FOCUS_APP=2`；
   - 有合法 http(s) URL → `ACT_OPEN_URL`（url 字段填该 URL）；
   - 无 http(s) URL → 若 `app` 非空返回 `ACT_FOCUS_APP`（url 字段恒为 `""` —— **绝不把私有 scheme 字符串塞进 url 字段！**），`app` 为空返回 `ACT_NONE`。
   - 测试专项：`javascript:alert(1)` → 非 OPEN_URL；`ms-teams://channel/123` → `ACT_FOCUS_APP` 且 `url==""`；`slack://open` → `ACT_FOCUS_APP`；`https://example.com/a(b)?x=1` → 合理提取；中文包裹 `链接：https://github.com/a，点击` → url 不含中文逗号。
3. 按应用静音 `mutes`（`Vec<str>` 模式）：`is_muted(mutes, app)`（大小写不敏感 ASCII 子串，忽略空模式）、`add_mute`（trim、忽略空、去重）、`remove_mute`（大小写不敏感移除）、`visible_indices(apps: Vec<str>, mutes: Vec<str>) -> Vec<i32>`（返回未静音项原下标）、JSON `mutes_to_json`/`mutes_from_json`（字符串数组转义与解析，损坏回空 Vec）。
4. 正文清洗 `clean_body(text: str) -> str`：把 `\r`/`\n`/`\t` 与连续空格折叠为单个空格并 trim 首尾空白（解决 Spike 里 toast body 只有 `\n\t\t` 空白导致空行的问题）；超长截断为前 160 个 Unicode 码点加 `…`（UTF-8 码点边界安全不切断中文/emoji，测试全 `\n\t` 变空串、200 个中文字符截断后 UTF-8 字节有效且字符数 ≤ 161）。
5. ≥ 24 条测试全绿，`blood check` ok。

## 契约（给 integrator 精确补丁）
1. `main.blood` `panel_id == 11` 点击分支中处理 `act >= 400` 的位置（读当前代码看是 integrator Pass 1 前的原通知分支，当前变量名 `nt_items`/`nt_order`/`nt_scroll`/`cl_ret` 等按实际写）：取被点击项的 `NotifyItem`（写清索引计算 `slot = nt_scroll + (act - 400)` 再用 `nt_order` 映射到缓存索引——按 main 里现有变量名给出准确 Blood 代码）→ 调 `click_plan`：`ACT_OPEN_URL` 调真实签名的 `bridge_launcher.Native.open_url/open_target` 并 `panel_id = 0` 关面板；`ACT_FOCUS_APP` 则调 `launcher` 扫描匹配 `item.app` 名称的应用 `open(index)` 尝试打开（遍历 `sm_apps` 或 `launcher.Native.count()` 比较名字包含 app 名：写一个简单循环片段，找不到只关闭面板）；
2. 组装 `NotifyItem` 的 `body` 处包一层 `notify_rules.clean_body(...)` 过滤空行；
3. 若接按应用静音：给出在通知列表数据准备处用 `visible_indices` 过滤已静音 app 的片段（可选 `cmd` 菜单项不必需）。
在仓库外临时副本跑 `blood check` 验证片段可编译。commit 仅你的新文件，worker_done 简明回报。目标 25 分钟。
