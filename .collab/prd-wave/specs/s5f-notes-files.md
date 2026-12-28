你是 Tidebar PRD 冲刺的续作 worker（沿用你当前工作树 `C:/Users/18225/orca/workspaces/Tidebar/s5-audio-net`，先 `git status` 确认干净后 `git merge main` 对齐最新 main）。
**Integration Pass 1 integrator 正在独占 Tidebar GUI —— 禁止运行 `tidebar.exe`、禁止 GUI verify、禁止 `taskkill`、禁止模拟鼠标键盘！** 只跑 `blood check` 与 `blood test -k notes_files`。
只新建一个纯 Blood 文件；绝不 push/merge main。共享契约/status 写主工作树绝对路径 `E:/CodingXM/Tidebar/.collab/prd-wave/...`。Blood：`let` 可重赋值、无 `let mut`、`mut` 参数、无分号、`while`、顶层 `test`；含 `str` 的 struct 不加 `@derive(Copy)`。

# 任务：PRD `C-06` 便签字面项补齐 —— 多便签本地纯文本/Markdown 自动保存到 `%LOCALAPPDATA%\Tidebar\notes\` 与 Markdown 预览纯模型（`src/notes_files.blood`）
状态文件：`E:/CodingXM/Tidebar/.collab/prd-wave/status/s5f-notes-files.md`
契约文件：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-NOTES-FILES.md`

## 你的文件（只新建这一个纯 Blood 文件；零 extern service；不改 `notes.blood` 或任何现有文件）
- `src/notes_files.blood`（namespace `tidebar.notes_files`，测试同文件）

## 先读（只读）
1. `docs/PRD.md` 的 `C-06` 行（原文便签项：「⑥快捷笔记/便签（**多便签、本地纯文本/Markdown 预览、自动保存到 `%LOCALAPPDATA%\Tidebar\notes\`**、托盘/胶囊快速新建便签）」）；
2. `src/notes.blood`（`Note` struct 的字段名与含义：`id, text, color, updated_min` 等，`note_add`/`note_edit`/`note_get`/`note_remove` 签名，`NOTE_TEXT_MAX` 上限）与 `src/home_store.blood`（S1 的 `board_to_json`/`board_from_json` 用的转义方式）。

## 交付（≥ 22 条测试）
1. **文件名安全与稳定映射**：
   - `safe_stem(text: str) -> str`：取文本第一行前 24 个字符作为可读名，把 Windows 文件名非法字符 `\ / : * ? " < > |` 以及换行/制表/控制字符替换为 `-` 或空格，去掉首尾空格和 `.`（Windows 不允许以点结尾的文件名！测试以 `.` 结尾被去掉、含 `/:*?` 被替换），全被替换空时用 `note` 兜底；UTF-8 码点边界安全不切中文字符；
   - `file_name_for(note_id: i32, text: str) -> str`：格式 `<safe_stem>_<note_id>.md`（**带 id 后缀保证不同便签即使同名也绝不互相覆盖！** 测试两条文本相同但 id 不同的便签生成不同文件名，重命名便签后 id 部分不变）；
   - `note_to_markdown(n: tidebar.notes.Note, updated_label: str) -> str`：生成 Markdown 文件内容：首行一级标题（取便签第一行截断）+ 空行 + 正文原文 + 末尾分隔与元数据注释行（`<!-- tidebar:id=<id> color=<color> updated_min=<updated_min> -->` 机器可读元数据尾行，保证**改色/更新分钟也能从文件往返恢复**！）。
2. **解析与同步模型（自动保存与双向同步所需纯逻辑）**：
   - `parse_note_md(text: str, fallback_id: i32) -> ParsedNote`（`ParsedNote { id: i32, body: str, color: i32, updated_min: i32, ok: i32 }` 普通 struct）：识别 `<!-- tidebar:id=... color=... updated_min=... -->` 尾注释恢复元数据；正文提取：去掉自动生成的首行 `# 标题`（当存在且与正文首行重复时不重复计入正文）与末尾元数据注释块，还原正文原文；无元数据尾注的外部 `.md` 文件也可导入：`id = fallback_id`、`color = 0`（默认色）、`updated_min = 0`（外部导入默认）、正文为去掉首行一级标题后的内容（若用户外部 `.md` 没有一级标题则全文作为正文）——测试外部 Markdown 文件导入、元数据往返一致。
   - `md_preview(text: str, max_chars: i32) -> str`：把 Markdown 转成干净的单行预览文本：去掉行首 `#`/`##`/`- `/`* `/`> ` 标记、去掉 `**`/`__` 强调符与反引号 `` ` ``（简单字符串替换/扫描实现即可，不需要完整 MD 引擎！）、多行折叠为空格、UTF-8 码点安全截断到 `max_chars` 加 `…`（测试含 `**粗体**` `` `代码` `` `### 标题` 的文本预览干净、中文截断不断字节、max_chars<=0 返回空串）。
   - `files_to_write(items: Vec<tidebar.notes.Note>, updated_label: str) -> Vec<FileBlob>`（`FileBlob { filename: str, content: str }` 普通 struct）：为每个 Note 生成一个 `FileBlob`（`filename` 唯一性测试：故意传入两个同 `id` 的脏数据也不重复文件名或保证同 id 不重复——测试不同 id 全部文件名唯一）。
   - `stale_files_to_delete(old_filenames: Vec<str>, new_blobs: Vec<FileBlob>, known_ids_from_stems: ...)` 简化版：提供纯函数 `orphan_tidebar_files(old_names: Vec<str>, new_names: Vec<str>) -> Vec<str>`（对比旧文件名列表与新列表，返回「带 `_<id>.md` 格式且不再在新列表里」的旧文件名，供宿主删除因重命名或删除便签产生的孤儿旧 `.md` 文件——**非本格式命名的用户文件（如用户自己放进 `notes\` 的 `我的草稿.md`）绝不返回在删除列表里**！测试这条安全保护规则！）。
3. ≥ 22 条测试覆盖所有上述规则与 `notes.blood` 的 Note 构造。

## 契约（给 integrator 接线）
写 integrator 在 `main.blood` 如何自动保存到 `%LOCALAPPDATA%\Tidebar\notes\` 的片段：读取 `settings.blood` 里 `%LOCALAPPDATA%` 目录拼接方式（或环境变量 `LOCALAPPDATA` 经 `std.sys.Env`），在 Board 变更保存（S1 的 `save_board` 持久化处一起触发）与定时 10s 检查脏标记时把 `notes_files.files_to_write(board.notes, ...)` 逐个写入 `%LOCALAPPDATA%\Tidebar\notes\<filename>`（先确保目录存在：`CreateDirectoryW` 递归创建建议加 4 行小 C++ 导出 `tb_mkdir_p`? 若 `std.sys.Fs` 有 create_dir 函数就读代码确认 `std.sys.Fs` 里有什么目录 API 用标准库，没有就在契约里给出 `comp_host.cpp` 或独立小 TU 的 `tb_mkdir_p` 建议并标为后续 integrator 可选项；孤儿清理用 `orphan_tidebar_files` 只在明确传入旧文件名列表时删且**只删精确匹配 `<stem>_<id>.md` 格式的文件**）。在仓库外临时副本跑 `blood check` 验证片段。commit 仅你的新文件，worker_done 简明回报。目标 30 分钟。
