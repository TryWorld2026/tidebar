你是 Tidebar PRD 冲刺的续作 worker（沿用你当前工作树 `C:/Users/18225/orca/workspaces/Tidebar/s1-home-data`，先 `git status` 确认干净后 `git merge main` 对齐最新 main）。
**当前处于 CPU 静默窗口（至约 04:25）**：禁止全量 `blood test`、`blood build`；只跑 `blood check`（一次）与 `blood test -k clip_persist`。**禁止** `tidebar.exe`、GUI verify、`taskkill`、模拟鼠标键盘！
只新建一个纯 Blood 文件；绝不 push/merge main。共享契约/status 写主工作树绝对路径 `E:/CodingXM/Tidebar/.collab/prd-wave/...`。Blood：`let` 可重赋值、无 `let mut`、`mut` 参数、无分号、`while`、顶层 `test`；含 `str` 的 struct 不加 `@derive(Copy)`。

# 任务 S1e：PRD `F-05`「剪贴板持久化开关与一键清空」（`src/clip_persist.blood`）—— 默认仅内存、显式开启才持久化、隐私安全默认
状态文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/status/s1e-clip-persist.md`
契约文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-CLIP-PERSIST.md`

## 你的文件（只新建这一个纯 Blood 文件；零 extern service；不改 `clipboard.blood` 或任何现有文件）
- `src/clip_persist.blood`（namespace `tidebar.clip_persist`，测试同文件）

## 先读（只读）
1. `docs/PRD.md` 的 `F-05`（「剪贴板持久化开关与一键清空、剪贴板排除规则名单」）与 `C-08`（剪贴板历史内存存储不落盘默认）；
2. `src/clipboard.blood` 的 **`pub fn encode(h: History) -> str`、`pub fn decode(s: str) -> History`（或实际函数名）、`pub fn sanitize(h: History) -> History`、`pub fn clear_all(mut h)`、`new_history()`、`Item` 字段**——直接复用 `clipboard` 自带的 JSON `encode`/`decode`/`sanitize`（不要自己重新发明一套 JSON 编解码器！测试你的包装后 `decode` 出来的 History 与 `sanitize` 后一致即可）；再读你自己的 `privacy_cfg.blood` 的 `clip_persist` 字段约定（默认 0 关）。

## 交付（≥ 18 条测试）
1. **纯决策与包装函数（零 bridge、不直接读写磁盘——磁盘 IO 由宿主用 `Win.write_atomic`/Fs 执行，你的函数只生成「该写什么文本 / 是否写 / 恢复什么 History」便于全量纯测试）**：
   - 常量：`CLIP_DISK_NONE=0`（本周期不写盘/跳过）、`CLIP_DISK_WRITE=1`（将返回的编码文本写入磁盘）、`CLIP_DISK_CLEAR_FILE=2`（清空磁盘持久化文件：写入空历史编码或删除标记——选统一「写入空历史 `clear` 编码」让宿主只调一种 write 函数最简单！统一约定：返回编码文本 + 动作码 `ACTION_NONE=0, ACTION_WRITE=1`（写入内容 = 空历史编码即等于清空持久化文件），再加独立纯函数给清空决策）。
   - `maybe_serialize(h: tidebar.clipboard.History, persist_on: i32) -> str`：`persist_on == 0`（默认未开启持久化）时**返回空字符串 `""` 表示绝不写盘**；`persist_on == 1` 时返回 `tidebar.clipboard.encode(h)`。测试 `persist_on=0` 即使历史非空也返回 `""`（隐私核心保证！）。
   - `restore_startup(saved_text: str, persist_on: i32) -> tidebar.clipboard.History`：`persist_on == 0` 时**一律返回 `tidebar.clipboard.new_history()` 空历史（忽略磁盘旧文件内容！）**；`persist_on == 1` 时调用 `clipboard.decode` + `sanitize` 解析恢复（空串/坏 JSON 安全回空历史不崩——若 `decode` 返回 Option 按实际返回类型处理写准）。测试：`persist_on=0` 时即使 `saved_text` 是有效历史 JSON 也返回空历史（防止用户关掉开关重启后仍看到旧剪贴板！关键隐私规则）。
   - `on_toggle_persist(mut cur: tidebar.clipboard.History, was_on: i32, now_on: i32) -> (tide..., str, i32)`（返回元组若三元组带 struct+str 语法麻烦就拆两个函数）：拆开写最简单：`on_turn_off_write_text() -> str`（用户把开关从开→关时返回 `encode(new_history())` 供宿主写入覆盖磁盘旧文件，确保关掉开关同时**擦除磁盘历史文件内容**，而不只是以后不写！测试 `persist_on=0` 的 `restore_startup(on_turn_off_write_text(), 1)` 恢复为空历史！）和 `on_turn_on_write_text(h) -> str`（用户打开开关时立即把当前内存历史写入文件返回 `maybe_serialize(h, 1)`）。拆成三个清晰纯函数比元组稳得多。
   - **一键清空**：`clear_all_now(h: tidebar.clipboard.History, persist_on: i32) -> str`（调用 `tidebar.clipboard.clear_all(mut h)` 清空内存历史，并返回**应立即写入磁盘的字符串**（`persist_on==1` 写清空后的空历史编码；`persist_on==0` 返回 `""` 不写盘——但如果磁盘本来有旧文件呢？统一返回清空后的空历史编码文本让宿主总是写盘覆盖一次，保证磁盘也不残留旧剪贴板内容！约定：**`clear_all_and_disk_text(mut h)` 清空内存并返回空历史编码字符串供宿主写盘覆盖**，宿主对 `persist_on==0` 的情况只在磁盘文件已存在时写（契约写清：直接总是写一次空历史覆盖最干净最隐私，磁盘即使原来没文件也只是建一个空的 `[]`/空历史文件无害——就选「总是写空历史覆盖」，测试覆盖后 `decode` 为空历史）。给出 `encode_empty() -> str` 常量/函数返回空历史的编码文本，测试 `decode(encode_empty())` 经 sanitize 后 `item_count == 0`！）。
   - `prune_old(h, now_min, max_age_min) -> History`（若 `clipboard.blood` 已有时间修剪函数就包装它，没有就写纯过滤保留 `pinned` 或 `minute >= now_min - max_age_min` 项——**保留 pinned 项不受过期清理**，测试固定项保留、旧非固定清除）。
2. ≥ 18 条测试全部用真实 `clipboard.encode`/`decode`/`item_count` 做 round-trip 断言：默认 `persist_on=0` 序列化为空串且恢复为空历史、关开关擦盘文本恢复为空、开开关恢复旧历史且 pinned/text 保留、一键清空内存与磁盘文本双清空（恢复后 0 条）、坏磁盘文本恢复不崩回空、过期修剪保留 pin、空历史编码可往返。

## 契约
写 `CONTRACT-CLIP-PERSIST.md`（纯模块无 bridge 直接可用，引用你自己的 `privacy_cfg.blood` 的 `clip_persist` 字段作为开关值来源）：
给 integrator 精确可编译的 `main.blood` 片段：①磁盘路径常量（`%APPDATA%\Tidebar\clips.json`）；②启动时 `cl_hist` 初始化替换（读文件文本 → `restore_startup(text, priv_cfg.clip_persist)`）；③当 `priv_cfg.clip_persist == 1` 时（且历史有变更后，用 `cl_seq`/脏标记节流 ~2s 写一次）调 `Win.write_atomic` 写 `maybe_serialize`；④开关从开→关切换时立即用 `on_turn_off_write_text()` 写盘擦除旧文件；⑤设置面板/菜单加「一键清空剪贴板」按钮或菜单项（按 `MENU-IDS.md` 在 **cmd 502+** 选一个未占用号并登记到 `MENU-IDS.md` 末尾——比如 **502** 若未被 island_order 占用！**先读 `MENU-IDS.md` 最新内容查 502 是否已被 S3g 的 island_order 登记，选下一个空号并写进登记表**，给出菜单与 main 分支清空片段）。在仓库外临时副本跑 `blood check` 验证片段。commit 仅你的新文件，worker_done 简明回报。目标 25 分钟。
