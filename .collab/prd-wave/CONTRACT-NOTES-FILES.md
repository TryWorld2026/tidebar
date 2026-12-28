# CONTRACT — C-06 便签 Markdown 自动保存模型（`src/notes_files.blood`）

作者：worker `s5-audio-net`（task `task_2f65be28a745`）
基线：`main` @ `5e478ed`（已 `git merge main` 对齐）
改动：**仅新建 `src/notes_files.blood`**（`namespace tidebar.notes_files`，零 extern service，纯文本/几何逻辑，测试同文件）。未改任何现有文件。

> PRD C-06 原文字项：「多便签、本地纯文本/Markdown 预览、自动保存到 `%LOCALAPPDATA%\Tidebar\notes\`」。本模块交付**文件名映射 + Markdown 序列化/解析（往返恢复 id/color/updated_min）+ 预览纯函数 + 写入 blob 列表 + 孤儿清理安全规则**；实际磁盘 I/O 由 `main.blood` 现有 `std.sys.Fs` / `bridge.Win.write_atomic` 完成（见 §2）。

---

## 1. `notes_files` API（已交付）

```blood
pub const STEM_MAX_CHARS: u64 = 24
pub const MD_TITLE_MAX_CHARS: i32 = 48
pub const META_PREFIX: str = "<!-- tidebar:"
pub const META_CLOSE: str = " -->"
pub const MD_RULE: str = "---"

pub struct ParsedNote { id: i32, body: str, color: i32, updated_min: i32, ok: i32 }
pub struct FileBlob   { filename: str, content: str }

pub fn safe_stem(text: str) -> str            // 第一行 ≤24 个 Unicode scalar；\ / : * ? " < > | 与控制字符 → '-'，tab → 空格；去首尾空格与 '.'；空则 "note"
pub fn file_name_for(note_id: i32, text: str) -> str        // "<safe_stem>_<id>.md"
pub fn is_tidebar_filename(name: str) -> bool // 严格 "<非空stem>_<纯数字id>.md"
pub fn note_title_line(text: str) -> str      // "# <第一行去 # 前缀，≤48 scalar 否则 …>"；空行 "# 便签"
pub fn meta_line(id: i32, color: i32, updated_min: i32) -> str
pub fn note_to_markdown(n: tidebar.notes.Note, updated_label: str) -> str
pub fn parse_note_md(text: str, fallback_id: i32) -> ParsedNote
pub fn md_preview(text: str, max_chars: i32) -> str
pub fn files_to_write(items: Vec<tidebar.notes.Note>, updated_label: str) -> Vec<FileBlob>
pub fn orphan_tidebar_files(old_names: Vec<str>, new_names: Vec<str>) -> Vec<str>
pub fn orphan_files_for_blobs(old_names: Vec<str>, blobs: Vec<FileBlob>) -> Vec<str>
```

### 1.1 磁盘文件格式（每便签一个文件 `<safe_stem>_<id>.md`）

```markdown
# 第一行标题（≤48 scalar，超出 …）

<便签正文原文，逐字节保留>

---
<!-- tidebar:id=3 color=2 updated_min=20816 -->
更新于 2026-12-29 03:20
```

- id 后缀保证同名便签互不覆盖、重命名只换 stem、id 部分不变。
- 元数据尾行 `<!-- tidebar:id=<id> color=<color> updated_min=<updated_min> -->` 精确往返（含负值 id / updated_min）；改色/改文本/时间戳全部从文件恢复。`pinned` 不进 Markdown（`home.json` 保存）。
- `更新于 …` 是可选人类可读行（`updated_label == ""` 时省略），解析时忽略；解析同时容忍 `\r\n`、正文内含 `---` 行或 `<!-- ... -->`、无尾注的外部 `.md`。
- **外部 `.md` 导入**（`parse_note_md` 找不到 `id=` 元数据时）：`id = fallback_id`、`color = 0`、`updated_min = 0`；首行 `# ` 一级标题被剥去，其余全文为 `body`（无一级标题则整篇为 `body`）；空白无元数据 → `ok = 0`。有 `# ` 标题的生成文件解析时只剥标题行，正文首行不丢不重。
- `md_preview(text, max_chars)`：剥离行首 `#`/`>`/`- ` `* ` `+ `、`**`、`__`、反引号（保留单词内单个 `*`/`_`，如 `file_name`），折叠换行/空白为单空格，按 Unicode scalar 截断到 `max_chars` 加 `…`；`max_chars <= 0` 返回空。
- `files_to_write`：每便签一个 `FileBlob`；脏数据里重复 `id` 只保留第一条，保证 filename 唯一。
- **孤儿清理安全规则**：`orphan_tidebar_files(old_names, new_names)` 只返回「在 `old_names` 中、不在 `new_names` 中、且严格匹配 `<非空stem>_<纯数字id>.md`」的名字（去重）。用户自己放进 `notes\` 的文件（如 `我的草稿.md`、`notes.md`、`abc_.md`、`_5.md`、`abc_1a.md`、`abc_12.md.bak`）**绝不返回**。

---

## 2. 契约：`main.blood` 自动保存到 `%LOCALAPPDATA%\Tidebar\notes\`

> 核查结论：`std.sys.Fs` 只有 `exists/list/make_dir_all/read_text/remove/rename`，**没有 write_text**；写入沿用现有 `home_store.write_home_file` 模式：`tidebar.bridge.Win.write_atomic(path_ptr, path_len, data_ptr, data_len)`（`tb_write_atomic`，临时文件 + flush + MoveFileEx，主工作树已有且 `run_app` 已 provide `bridge.Win` / `std.sys.Env` / `std.sys.Fs` / `std.mem.Arena`）。目录创建用 `std.sys.Fs.make_dir_all`（已存在，无需新 C++ 导出）；删除用 `std.sys.Fs.remove`（`settings.blood` 已在用）。

### 2.1 helper（插在 `home_store` 相关 helper 旁边 / `notify_fetch` 之前即可）

```blood
// ---- C-06: note Markdown mirror under %LOCALAPPDATA%\Tidebar\notes\ ----

priv fn notes_md_dir() -> str needs { std.sys.Env } {
    match std.sys.Env.var("LOCALAPPDATA") {
        .Some(base) => "$base\\Tidebar\\notes",
        .None => "",
    }
}

// Existing file names in the notes folder (used as the orphan baseline on startup).
priv fn notes_md_existing(dir: str) -> Vec<str> needs { std.sys.Fs } {
    let out: Vec<str> = Vec.new()
    if dir == "" { return out }
    let entries: Vec<std.sys.DirEntry> = std.sys.Fs.list(dir) ?? Vec.new()
    let i: u64 = 0
    while i < entries.len() {
        out.push(entries[i].name.clone())
        i += 1
    }
    out
}

// One Markdown file per note (atomic write via bridge.Win.write_atomic), then delete
// orphans from the previous sync (only `<stem>_<id>.md` shaped names, see
// tidebar.notes_files.orphan_tidebar_files). `written` becomes the new file set.
// Returns the number of blobs written (0 when LOCALAPPDATA is unset).
priv fn notes_md_sync(notes: Vec<tidebar.notes.Note>, mut written: Vec<str>) -> i32
    needs { tidebar.bridge.Win, std.sys.Env, std.sys.Fs, std.mem.Arena } {
    let dir = notes_md_dir()
    if dir == "" { return 0 }
    let _ = std.sys.Fs.make_dir_all(dir) ?? ()
    let blobs = tidebar.notes_files.files_to_write(notes, "")
    let new_names: Vec<str> = Vec.new()
    let i: u64 = 0
    while i < blobs.len() {
        let path = "$dir\\${blobs[i].filename}"
        let cp = std.ffi.CStr.from_str(path) catch { std.Malformed {} => c"" }
        let ct = std.ffi.CStr.from_str(blobs[i].content) catch { std.Malformed {} => c"" }
        let _ = tidebar.bridge.Win.write_atomic(cp.as_ptr(), cp.len(), ct.as_ptr(), ct.len())
        new_names.push(blobs[i].filename.clone())
        i += 1
    }
    let orphans = tidebar.notes_files.orphan_tidebar_files(written, new_names)
    let j: u64 = 0
    while j < orphans.len() {
        let _ = std.sys.Fs.remove("$dir\\${orphans[j]}") ?? ()
        j += 1
    }
    written = new_names
    blobs.len().to_i32()
}
```

### 2.2 状态变量（紧接 `let home_board = tidebar.notes.board_new()` 之后，约行 1463；若 S1 已把 `home_board` 改成 `home_store.load_board(...)` 直接放在其后）

```blood
    let home_board = tidebar.notes.board_new()
    let home_state = tidebar.panel_home.state_new()
    // C-06: notes Markdown mirror (%LOCALAPPDATA%\Tidebar\notes\): dirty flag + 1.5 s debounce.
    let notes_md_written: Vec<str> = Vec.new()
    let notes_md_dirty = false
    let notes_md_ms: i32 = 0
```

### 2.3 启动种子（S1 接好 `home_store.load_board(home_store.board_path())` 后，在其下一行加）

```blood
    notes_md_written = notes_md_existing(notes_md_dir())
    if home_board.notes.len() > 0 { notes_md_dirty = true }
```

### 2.4 变更触发（在保存 Board 的同一处，例如 `tidebar.home_store.save_board(home_store.board_path(), home_board)` 之后，以及 home 面板便签新增/编辑/改色/删除、编辑框自动保存提交处）

```blood
                            let _ = tidebar.home_store.save_board(home_store.board_path(), home_board)
                            notes_md_dirty = true
                            notes_md_ms = 0
```

### 2.5 定时落盘（主循环中 `refresh_ms += dt_ms` 附近，约行 2973，`dt_ms` 已在循环顶部取得）

```blood
        // C-06: debounce note edits -> rewrite the notes\ markdown mirror at most every 1.5 s.
        if notes_md_dirty {
            notes_md_ms += dt_ms
            if notes_md_ms >= 1500 {
                notes_md_ms = 0
                notes_md_dirty = false
                let _ = notes_md_sync(home_board.notes, mut notes_md_written)
            }
        }
```

### 2.6 其他说明

- **纯文本 / Markdown 预览**：Home 便签卡片渲染预览时可用 `tidebar.notes_files.md_preview(note.text, 48)`（纯函数，替换直接画 `note.text` 单行）。
- **外部 `.md` 导入（可选后续）**：启动时对 `notes_md_existing(notes_md_dir())` 里 `is_tidebar_filename == false` 的文件（用户自己放进来的 `我的草稿.md`）可 `std.sys.Fs.read_text` → `parse_note_md(text, fallback_id)` → 若 `ok == 1` 且 `note_get` 无同 id，则 `note_add(mut home_board, parsed.body, parsed.color, parsed.updated_min)` 并 `notes_md_dirty = true` 归一化为 `<stem>_<id>.md`（导入后由孤儿规则以外的新文件名管理，原用户文件不会被删）。本批未在 `main.blood` 实现，契约给出可选片段。
- **卸载/清空**：`%LOCALAPPDATA%\Tidebar\notes\` 下仅删除 `orphan_tidebar_files` 返回的名字（即曾由本模块写入的旧 `<stem>_<id>.md`），用户文件永不触及。
- **本批未接 `main.blood`**（零共享文件改动）；接线后行为变化仅在便签变更后 1.5 s 内写 `notes\`，不影响任何现有面板/热键/拖出流程。

---

## 3. 验证

- `blood check` → `ok: check`。
- `blood test -k notes_files` → 结果见 status 文件（29 条测试：safe_stem/file_name_for 规则、UTF-8 标量截断、Markdown 布局、往返一致（含负值/多行/正文含 `---` 与 `<!-- not meta -->`/CRLF）、外部 `.md` 导入与畸形元数据回退、`meta_line`/`key_i32` 解析、`md_preview` 标记剥离/保留单 `_`/折叠空白/标量截断与边界、`files_to_write` 唯一与脏数据去重、`orphan_tidebar_files` 安全规则与用户文件保护、`is_tidebar_filename` 形状表、与 `tidebar.notes` 的 `note_add/note_edit/note_remove` 集成同步场景）。
- 契约片段实测：`ovnfs new --name notes-files-check` 仓库外副本套用 §2.1–2.5 → `blood check` `ok: check`（随后删除副本）。
- 未启动 `tidebar.exe`、未运行 GUI verify / `taskkill`（Integration Pass 1 独占 GUI）；仅 `blood check` 与 `blood test -k notes_files`。
