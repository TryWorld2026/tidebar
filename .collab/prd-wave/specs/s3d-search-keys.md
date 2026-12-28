你是 Tidebar PRD 冲刺的并行子工作树 worker（续作任务，沿用你当前工作树）。**Integration Pass 1 integrator 正在独占运行 Tidebar GUI 测试 —— 你绝对禁止运行 `tidebar.exe`、禁止 GUI verify、禁止 `taskkill`、禁止模拟鼠标/键盘到系统！** 验证只用 `blood check`、`blood test -k <你的模块>`（优先 -k，除非临时无冲突否则不跑全量血 test）以及纯内存/纯文件/纯注册的只读探针。
先在工作树 `git status` 确认干净后 `git merge main`（与最新 main 干净合并对齐）。
只改/新建分配给你的文件；绝不 push/merge main。共享契约/status 写主工作树绝对路径 `E:/CodingXM/Tidebar/.collab/prd-wave/...`。Blood：`let` 可重赋值、无 `let mut`、`mut` 参数、无分号、`while`、顶层 `test`；含 `str` 的 struct 不加 `@derive(Copy)`。

# S3d：PRD `X-06` 搜索 / 启动器键盘交互矩阵（纯模型 `src/search_keys.blood`）
状态文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/status/s3d-search-keys.md`
契约文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-X06-SEARCH-KEYS.md`

## 你的文件（只新建这一个；不改 `search.blood`、`panel_start.blood`、`main.blood`）
- `src/search_keys.blood`（namespace `tidebar.search_keys`，纯函数无 extern service + ≥ 24 条测试）

## 先读（只读）
- `src/main.blood` 里 `panel_id == 1`（开始菜单搜索）的键盘分支（`ev.kind == 9` 字符输入、`ev.kind == 8` vk 处理：vk 8 backspace、38/40 上下、13 Enter 激活，读现状支持哪些键）；`src/panel_start.blood`（`move_sel`、`total_rows`、`special_count`、`special_at`、`app_query`）；`src/search.blood`（`SearchResult` 字段 kind/title/subtitle/value）与 `src/hotkeys.blood`（`MOD_SHIFT/MOD_CTRL` 等修饰位名——或契约直接用 `Win.key_down(vk)` 查询 Ctrl/Shift/Alt 状态：`Win.key_down` 在 `bridge.blood` 里返回按住状态！）。

## 交付：`src/search_keys.blood`
设计一个纯键盘动作解析函数 `resolve(vk: i32, ctrl: bool, shift: bool, alt: bool, tab_idx: i32, total: i32) -> i32` 返回**动作码**（整数常量表，注释清晰且互不重叠）：
- 输入编辑：`VK_BACK(8)` → `SK_BACKSPACE`（若无文本时由宿主决定是否忽略；Alt+Backspace 返回 `SK_DELETE_WORD`（删上一个词——血 bar/Smooth 常见习惯，纯函数 `drop_word(s: str) -> str` 实现：去掉末尾空白再去掉末尾连续非空白直到遇到空白，测试「hello world」→「hello」、尾部多空格、纯中文词删除一个汉字块？中文字符逐字删安全用现有 `drop_last_cp` 思路写自己的 UTF-8 尾字符删除助手 `drop_last_cp_local`））。
- 选择移动：
  - `Up(38)/Down(40)` → `SK_PREV`/`SK_NEXT`（循环还是夹取与现有 `move_sel` 一致——读 `panel_start.move_sel` 实现，保持一致并在测试对齐）；
  - `PageUp(33)/PageDown(34)` → `SK_PAGE_UP`/`SK_PAGE_DOWN`（一次移动一页（8 行），纯函数 `page_sel(sel, page_size, total, forward)`）；
  - `Home(36)/End(35)` → `SK_FIRST`/`SK_LAST`（跳到当前可见/全部结果第 0 个或最后一个：`home_end_sel(is_end, total)`）；
  - `Tab(9)` 无 Shift → `SK_TAB_NEXT`（在 4 个分类过滤 tab 间循环（若 `tab_idx` 0..3）或循环选中项？定规则写清：Ctrl+Tab 切换过滤分类 `SK_FILTER_NEXT`、Shift+Tab `SK_FILTER_PREV`、裸 Tab `SK_TAB_COMPLETE` 补全选中项文本到查询框（补全字符串由宿主提供候选 title，你写纯函数 `complete_query(query, candidate_title) -> str`：若 `query` 为空或非路径且 candidate 非空返回 candidate；若 query 是路径含 `\` 则拼接路径补全文件名部分——纯函数测试））；
  - `Right(39)` 且输入为空 → `SK_OPEN_DETAIL`；`Left(37)` 且过滤非默认 → `SK_CLEAR_FILTER`（或在搜索框无左移光标概念时 Left/Right 映射为翻页/分类切换：定义 `Left/Right` 在搜索框不编辑光标时切上/下一个过滤分类（与 Ctrl+Tab 同类）并写明规则——选择最实用且不意外删文本的映射，写清并测试）。
- 激活动作（回车族）：
  - `Enter(13)` 无修饰 → `SK_RUN`（正常打开）；
  - `Ctrl+Enter` → `SK_RUN_ADMIN`（以管理员身份运行——返回动作码让宿主调 `group_action`/ShellExecute runas 对应机制，写清宿主映射）；
  - `Shift+Enter` → `SK_RUN_NEW_INSTANCE`（新窗口打开）；
  - `Alt+Enter` → `SK_OPEN_LOCATION`（打开所在位置 / 属性）；
  - `Ctrl+Shift+Enter` → `SK_RUN_ADMIN`（同管理员）。
- 关闭与清空：`Esc(27)` → `SK_ESC`（宿主规则：若 query 非空先清空 query 再按一次才关面板 vs 直接关面板——选「Esc 优先清空非空 query 后第二次关闭」并给纯函数 `esc_action(query_len) -> i32` 返回 `ESC_CLEAR=1` 或 `ESC_CLOSE=2`，写进契约给宿主片段；测试有 query 返回清、空 query 返回关）。
- 快捷过滤数字：`Ctrl+1..4`（vk `0x31..0x34` 且 ctrl）→ 返回 `SK_SET_FILTER_BASE + (vk - 0x31)`（编码 base 常量导出，区间与所有上述动作码不重叠！写一个区间布局表在文件头注释并测试所有键组合返回值两两不相撞）。
- 补全与词删除纯助手：`drop_last_cp_local(s)`、`drop_word_local(s)`、`complete_query(query, candidate)`、`page_sel`、`esc_action` 全部有测试（含 UTF-8 中文不断字节测试）。

## 契约（给 integrator）
给出 `src/panel_start.blood` 的 `move_sel` 与 `main.blood` `panel_id == 1` 键盘分支的集成方案（在 `main.blood` 分支里用 `Win.key_down(17)`（Ctrl）、`key_down(16)`（Shift）、`key_down(18)`（Alt）调 `resolve` 分发动作码——写出完整的替换 `else if ev.kind == 8 { ... }`（start 面板那段）Blood 代码块，包含 `SK_RUN` 调现有 `sm_activate` + `sm_close=true`、`SK_RUN_ADMIN` 怎么调现有启动管理员机制（读 `group_action` 或 `open_target` 是否有 runas——若没有 runas FFI 则对 `SK_RUN_ADMIN` 用 `ShellExecute runas` 建议加一个 3 行小导出或直接映射到已有 `bridge_launcher` 能力，读 `launcher_bridge.blood` 确认是否有管理员打开接口再写）、`SK_RUN_NEW_INSTANCE` 与 `SK_OPEN_LOCATION` 若宿主无对应 API 返回 `SK_FALLBACK_RUN` 安全回退普通打开并注释写清诚实降级）。在仓库外临时副本跑 `blood check` 验证片段可编译。commit 仅你的新文件，worker_done 简明回报。目标 30 分钟。
