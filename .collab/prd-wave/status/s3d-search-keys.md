# S3d — PRD X-06 搜索 / 启动器键盘交互矩阵

工作树：`C:/Users/18225/orca/workspaces/Tidebar/s3-shortcuts`（分支 `TryWorld2026/s3-shortcuts`，已 `git merge main` 到 `4aadf06`）
单写者新文件：`src/search_keys.blood`（`namespace tidebar.search_keys`，纯函数无 extern/无 I/O，754 行，24 条 `test "search_keys …"`）
契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-X06-SEARCH-KEYS.md`
GUI 隔离：全程未运行 `tidebar.exe`、未做 GUI verify、未 taskkill、未模拟输入；仅 `blood check`、`blood test -k search_keys`、仓库外临时副本 `blood check`/`blood build`。

## 状态：实现与验证全部完成（2026-12-29 03:36）— commit `99e7116f6b88e7651c69b119ae6aac6563cd917e`

提交：`99e7116`（分支 `TryWorld2026/s3-shortcuts`，基于已 `git merge main` 的 `4aadf06`；仅 1 文件 `src/search_keys.blood`，754 行；未 push、未 merge main）。干跑副本 `D:/18225/Temp/s3d-dry/` 未提交。

### 交付内容
- 动作码区间（互不重叠，见文件头布局表）：
  - `0` `SK_NONE`
  - `1..14`：`SK_BACKSPACE(1)`、`SK_DELETE_WORD(2)`、`SK_PREV(3)`、`SK_NEXT(4)`、`SK_PAGE_UP(5)`、`SK_PAGE_DOWN(6)`、`SK_FIRST(7)`、`SK_LAST(8)`、`SK_TAB_COMPLETE(9)`、`SK_FILTER_PREV(10)`、`SK_FILTER_NEXT(11)`、保留 `SK_OPEN_DETAIL(12)`/`SK_CLEAR_FILTER(13)`（resolve 不返回）、`SK_ESC(14)`
  - `20..23`：`SK_RUN(20)`、`SK_RUN_ADMIN(21)`、`SK_RUN_NEW_INSTANCE(22)`、`SK_OPEN_LOCATION(23)`；`SK_FALLBACK_RUN = SK_RUN`（安全降级别名）
  - `40..43`：`SK_SET_FILTER_BASE + k`（Ctrl+1..4）
  - Esc 独立域：`ESC_CLEAR=1` / `ESC_CLOSE=2`
- `resolve(vk, ctrl, shift, alt, tab_idx, total)` 规则：Enter 族 Alt>Ctrl>Shift；Alt+Tab/Alt+Left/Alt+Right → `SK_NONE`（保留全局手势）；Left/Right 不碰文本，切过滤分类；`total<=0` 禁用结果相关键但保留编辑/Esc/分类切换/Ctrl+1..4。
- 纯助手：`step_sel`（与 `panel_start.move_sel` 逐值一致，测试断言）、`page_sel`（`PAGE_SIZE=8` 夹取）、`home_end_sel`、`esc_action`、`drop_last_cp_local`（UTF-8 安全）、`drop_word_local`、`complete_query`（普通/路径前缀/自带路径 candidate）、`filter_name`/`filter_shows_apps`/`filter_keep_kind`/`filter_results`/`filter_rank`/`filter_step`（4 分类：全部/应用/快捷/网页/文件）。
- **顺带发现既有 bug**：`panel_start.drop_last_cp` 对非 ASCII 字节调用 `std.text.push_byte` 触发 `requires_violation`（`drop_last_cp("咖啡x")` trap）；未改 `panel_start.blood`，但契约新键盘块改用 `drop_last_cp_local` 绕过并修复开始面板中文/Emoji 退格；建议 integrator 把其它面板（剪贴板 `cl_query`）的 `panel_start.drop_last_cp` 一并替换。

### 契约（CONTRACT-X06-SEARCH-KEYS.md）
- §2.1 `main.blood` 新增 `let sm_filter: i32 = 0`
- §2.2 4 处结果生成点 `build → file_append → filter_results/filter_rank`
- §2.3 `panel_id == 1` 的 `else if ev.kind == 8 { ... }` 完整替换块（`Win.key_down(17/16/18)` → `resolve` 分发；`SK_RUN` 等走现有 `sm_activate` + `sm_close`；无 API 的管理员/新实例/定位按 `SK_FALLBACK_RUN` 普通打开并注释诚实降级）
- §2.4 全局 Esc 块：`esc_action(len.to_i32())` 先清空 query（并回 `全部` 过滤），空 query 再按才关闭（其它面板行为不变）
- §2.5 可选：`win/launcher.cpp` 3 个小导出（`tb_launch_open_as` / `tb_launch_open_new` / `tb_launch_reveal`）+ `launcher_bridge.blood` 3 个包装 + Enter 族增强分支（失败回退普通打开）
- §2.6 `panel_start` 不需改；`move_sel` 等价性说明；`drop_last_cp` bug 说明

### 验证
- [x] 仓库 `blood check` → `ok: check`
- [x] 仓库 `blood test -k search_keys` → `listed=0 picked=24 executed=24 passed=24 failed=0 skipped=0 refused=0`
- [x] 仓库外干跑副本 `D:/18225/Temp/s3d-dry/repo`（当前 main + §2.1–§2.4 全套补丁）：`blood check` → `ok: check`
- [x] 同副本再应用 §2.5 可选 launcher 扩展：`blood check` → `ok: check`；`blood build -o dist/tidebar.exe` → **`ok: built tidebar.main.main -> dist/tidebar.exe`**（03:34，exit 0，1,342,976 字节，只构建未启动；PE 导出表含 `tb_launch_open_as` / `tb_launch_open_new` / `tb_launch_reveal`）
- [ ] 全量 `blood test`：按协调者 CPU 静默/Integration Pass 1 纪律未跑，仅模块测试
