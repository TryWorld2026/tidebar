# S5f — C-06 便签 Markdown 自动保存模型（`src/notes_files.blood`）

状态：**DONE**（2026-12-29），基线 `main` @ `5e478ed`（先 `git merge main` 对齐），提交见文末（仅新建 `src/notes_files.blood`，零现有文件改动）。

## 交付
- 新建 `src/notes_files.blood`（`namespace tidebar.notes_files`，零 extern service，纯文本模型，29 条测试）：
  - 文件名：`safe_stem(text)`（第一行 ≤24 Unicode scalar、`\ / : * ? " < > |` 与控制字符→`-`、tab→空格、去首尾空格与 `.`、全空→`note`、UTF-8 标量边界安全）；`file_name_for(id, text)` = `<stem>_<id>.md`（同名不同 id 不冲突、重命名保留 `_id.md`）；`is_tidebar_filename(name)` 严格 `<非空stem>_<纯数字id>.md` 形状门。
  - Markdown：`note_title_line`（首行去 `#` 与空格、≤48 scalar 加 `…`、空行 `# 便签`）、`meta_line(id,color,updated_min)`、`note_to_markdown(n, updated_label)`（`# 标题` + 空行 + 正文原文 + 空行 + `---` + `<!-- tidebar:id=.. color=.. updated_min=.. -->` + 可选人类行 `更新于 …`）。
  - 解析：`parse_note_md(text, fallback_id) -> ParsedNote{id, body, color, updated_min, ok}`：识别最后一行首元数据注释并往返恢复（含负值/CRLF/正文含 `---` 或 `<!-- ... -->`）；剥去自动 `# ` 标题且正文首行不丢不重；外部 `.md` 无元数据 → `fallback_id/0/0`、剥首行 `# ` 标题（无标题整篇为正文）；空白无元数据 → `ok=0`；畸形元数据回退为外部导入。
  - 预览：`md_preview(text, max_chars)` 去行首 `#`/`>`/`- `/`* `/`+ `、去 `**`/`__`/反引号（保留词内单 `*`/`_`，如 `file_name`）、折叠换行与空白为单空格、按 scalar 截断到 `max_chars` 加 `…`；`max_chars<=0` → 空。
  - 同步：`files_to_write(items, updated_label)` 每便签一个 `FileBlob{filename, content}`（脏数据重复 id 只留首条，filename 唯一）；`orphan_tidebar_files(old_names, new_names)` / `orphan_files_for_blobs(old, blobs)` 仅返回消失的 `<stem>_<id>.md`，用户文件（`我的草稿.md`/`notes.md`/`abc_.md`/`_5.md`/`abc_1a.md`/`abc_12.md.bak` 等）绝不返回。
- 契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-NOTES-FILES.md`：模块 API、磁盘格式、诚实核查 `std.sys.Fs` 无 write_text 故沿用 `bridge.Win.write_atomic` + `std.sys.Fs.make_dir_all`/`remove`/`list`（无需新 C++ 导出）、`main.blood` 完整片段（`notes_md_dir/notes_md_existing/notes_md_sync` helper、`notes_md_written/notes_md_dirty/notes_md_ms` 状态、启动种子、保存 Board 时置脏、循环 1.5 s 防抖落盘）、`md_preview` 用于 Home 便签卡片、外部 `.md` 导入可选片段、孤儿删除安全说明。

## 验证（最后一次编辑后实跑）
- `blood check` → `ok: check`。
- `blood test -k notes_files` → **29/29 passed**（safe_stem/file_name_for 规则、UTF-8 标量截断、Markdown 布局与往返（多行/负值/正文含 `---`/CRLF）、外部 `.md` 导入与畸形元数据回退、`meta_line`/键解析防误匹配、`md_preview` 全规则与边界、`files_to_write` 唯一/去重/空表、`orphan_tidebar_files` 安全规则与用户文件保护、`is_tidebar_filename` 形状表、与 `tidebar.notes` `note_add/note_edit/note_remove` 集成同步场景）。
  - 过程记录：首次实现用 `Builder.push_byte` / `std.text.push_byte` 逐字节拼子串触发 `requires_violation`（必须是 ASCII）；改为 `std.bytes.Bytes.with_capacity` + `push_byte` + `std.text.from_utf8_lossy` 后通过。
- 契约补丁实测：`ovnfs new --name notes-files-check` 仓库外副本套用 §2.1–2.3 + §2.5（helpers、状态、启动种子、循环 1.5 s 防抖调用 `notes_md_sync`）→ `blood check` `ok: check`；随后 `ovnfs rm notes-files-check` 清理（未提交、未推送）。
- 未启动 `tidebar.exe`、未运行 GUI verify/build/`taskkill`；仅 `blood check` 与 `blood test -k notes_files`。

## Commit
- 分支 `TryWorld2026/s5-audio-net`：follow-up commit（仅 `src/notes_files.blood`）；未 push、未 merge main。

- Commit: `26a7e0ccee`（parent `5e478ed` = merged main），仅 `src/notes_files.blood`。
