你是 Tidebar PRD 冲刺的续作 worker（沿用你当前工作树 `C:/Users/18225/orca/workspaces/Tidebar/b5-tray-plus`，先 `git status` 确认干净后 `git merge main` 对齐最新 main）。
**Integration Pass 1 integrator 正在独占 Tidebar GUI —— 禁止运行 `tidebar.exe`、禁止 GUI verify、禁止 `taskkill`、禁止模拟鼠标键盘！** 只跑 `blood check` 与 `blood test -k ics_local`。
只新建一个文件；绝不 push/merge main。共享契约/status 写主工作树绝对路径 `E:/CodingXM/Tidebar/.collab/prd-wave/...`。Blood：`let` 可重赋值、无 `let mut`、`mut` 参数、无分号、`while`、顶层 `test`；含 `str` 的 struct 不加 `@derive(Copy)`。

# 任务：PRD `C-07` 字面验收补齐 —— 快速添加日程真正写入本地 `Tidebar-local.ics`（RFC 5545 序列化与多源合并）
状态文件：`E:/CodingXM/Tidebar/.collab/prd-wave/status/b5d-ics-local.md`
契约文件：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-ICS-LOCAL.md`

## 你的文件（只新建这一个纯 Blood 文件；零 extern service；不改 `calendar.blood` 或 `home_store.blood`）
- `src/ics_local.blood`（namespace `tidebar.ics_local`，测试同文件）

## 先读（只读）
1. `docs/PRD.md` 的 `C-07` 行：要求「快速添加日程（自然语言解析如『明天下午3点 看牙医』）**写入本地 `.ics` 文件 `Tidebar-local.ics` 不污染外部订阅只读日历**」。
2. `src/calendar.blood`（**必须读透它的 `parse_ics` 对以下格式的真实解析规则**：`DTSTART`/`DTEND` 的日期时间格式 `yyyyMMddTHHmmss` 与带 `Z` 的处理、`VALUE=DATE` 全天事件格式、续行 `unfold` 对 `\r\n ` 的处理、SUMMARY 转义 `\n` `\;` `\,` 的 unescape、跨午夜 `DTEND` 处理；以及 `Event`/`Occ` struct 字段、`expand(events, start_day, days)` 签名）——你的序列化必须能被真实的 `calendar.parse_ics` **无损解析回来**，用 round-trip 测试证明！
3. `src/home_store.blood`（S1 的 `AddPlan` 字段与 `parse_add`/`apply_add`——契约写清 integrator 如何把 `kind == 2` 日程类 `AddPlan` 交给你的函数生成 VEVENT 并写入 `Tidebar-local.ics`）。

## 交付（≥ 24 条测试，全部调用真实 `calendar.parse_ics` / `expand` 做 round-trip 断言！）
1. **转义与 75 字节折行**：
   - `escape_text(s)`：`\`→`\\`、`;`→`\;`、`,`→`\,`、换行→`\n`；
   - `fold_line(line)`：每物理行 ≤ 75 个 **UTF-8 字节**（在完整码点边界切分，绝不在中文字符 3 字节中间断），续行格式 `\r\n `（CRLF + 单空格，RFC 5545），**测试用 `calendar` 的 unfold/`parse_ics` 把折行结果还原后字符串与原串逐字相等**！
2. **VEVENT 生成**：
   - `make_vevent(uid, summary, day, start_min, dur_min, all_day, now_unix)`：生成 `BEGIN:VEVENT ... END:VEVENT\r\n`（含 `UID:`、`DTSTAMP:`（合法基本格式 `yyyyMMddTHHmmssZ` 或按 parse_ics 支持的 DTSTAMP 格式）、`DTSTART`/`DTEND`（全天用 `;VALUE=DATE:` 按 parse_ics 支持格式，非全天用 `yyyyMMddTHHMMSS` 浮点本地时间不带 Z 以保证 parse_ics 按本地解析——**先读 parse_ics 代码确认**）、`SUMMARY:`（escape+fold））。跨午夜（`start_min + dur_min >= 1440`）`DTEND` 日期正确进位到次日且时间 `% 1440`（用 `civil_from_days` 计算次日日期）。
   - `wrap_calendar(body)`：完整 `BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//Tidebar//Local//CN\r\nCALSCALE:GREGORIAN\r\n` + body + `END:VCALENDAR\r\n`。
3. **追加到本地 `.ics`（不动外部文件）**：
   - `append_vevent(existing_ics: str, vevent: str) -> str`：若 `existing_ics` 不含 `BEGIN:VCALENDAR` 则包成新日历；否则把 `vevent` 插入到最后一个 `END:VCALENDAR` 之前（保留已有 VEVENT/其他内容不变）。测试原有 2 个事件追加第 3 个后 `calendar.parse_ics` 解析出 3 个事件且原有 summary 不变。
   - `build_local_with_new(existing_ics, summary, day, start_min, dur_min, all_day, now_unix) -> str`（自动生成含 day/minute/now 的 UID）。
4. **多源合并展开**：`events_from_sources(local_text: str, external_texts: Vec<str>) -> Vec<tidebar.calendar.Event>`（分别 `calendar.parse_ics` 解析本地与各外部文本后把 `Event` 元素 append 合并成一个 Vec，测试 `Vec<Event>` 合并语法在 Blood 可编译）以及 `expand_sources(local_text, external_texts, start_day, days) -> Vec<tidebar.calendar.Occ>`（合并后调 `calendar.expand` 展开，测试本地+外部日程同日出现数量正确、空文本安全）。
5. ≥ 24 条测试：ASCII/中文/逗号分号换行转义往返、长中文 >75 字节折行每段 ≤75 且完整码点 + `parse_ics` 还原一致、全天事件往返、跨午夜 23:30+60min 进位次日、追加不破坏旧事件、UID 区分、空/畸形输入不崩、多源合并展开正确。

## 契约（给 integrator 精确补丁）
1. 文件名固定为 **`Tidebar-local.ics`**（存放于 `%APPDATA%\Tidebar\Tidebar-local.ics`，写契约顶部显著标出满足 PRD 字面要求；外部订阅文件只读从不写）。
2. `main.blood` 接线片段（衔接 S1 的 `prompt_and_add_home` / Home 快速添加分支，或你独立给 integrator 的通用片段）：用户输入解析出日程（day/minute/dur_min/all_day 从 `AddPlan` 或 `calendar` 字段取，写明字段映射）→ 读现有 `Tidebar-local.ics` 文件文本（无则 `""`）→ 调 `ics_local.build_local_with_new` → 用 `Win.write_atomic`（UTF-8 字节用 `std.bytes.of_str`，参考 `main.blood` 现有写文件调用）原子写入该路径 → Home `events` 与日历月视图 `occs` 的数据合并改用 `expand_sources(local_ics_text, external_texts, today_day, days)` 让写入的日程**立刻在 Home 日程 tab 与月历上出现**（给出 5–10 行可粘贴的数据获取片段，注明缓存节流 2s 不要每帧读文件）。在仓库外临时副本跑 `blood check` 验证片段可编译。
3. 给出后续黑盒断言片段（追加进 `verify-prd-wave` 的逻辑说明：添加后磁盘存在非空 `Tidebar-local.ics` 且含 `SUMMARY:` 文本）。commit 仅你的新文件，worker_done 简明回报。目标 30 分钟。
