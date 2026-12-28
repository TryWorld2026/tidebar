# CONTRACT — X-06：搜索 / 启动器键盘交互矩阵（`src/search_keys.blood`）

> ## ⚠️ S3e 更新：launcher 扩展已正式交付（`win/launch_ext.cpp` + `src/launch_ext_bridge.blood`），中文退格安全入口 `safe_drop_cp`
>
> **状态（2026-12-29 03:42，commit `8fed581cd8c45319949da4b100c686cd7feeb58e`）**：原 §2.5 的可选 launcher 扩展已正式落地为**独立新 TU**，**integrator 不要再手抄任何 C++ / bridge 代码**；原 §2.5(a)(b)（在 `win/launcher.cpp`/`src/launcher_bridge.blood` 里加索引版导出）**作废，不要应用**。详细 ABI、探针、干跑结果见 **`CONTRACT-S3E-LAUNCH-EXT.md`**。
>
> ### S3e 已交付文件
> - `win/launch_ext.cpp`（独立 C++20 TU，纯 C ABI `tb_launch_open_as` / `tb_launch_open_new` / `tb_launch_reveal`，**UTF-8 路径入参 `(ptr_addr, byte_len)`**；每个导出先用 `GetFileAttributesW` 校验存在再 `ShellExecute*`，缺失/空/超长路径直接 0，不弹窗不 UAC；`open_as` 带 `SEE_MASK_FLAG_NO_UI` 并拒绝目录）
> - `src/launch_ext_bridge.blood`（`namespace tidebar.bridge_launch_ext`，`extern service Native`；包装 `open_as(path)` / `open_new(path)` / `reveal(path)`）
> - `tools/probe_launch_ext.py`（安全探针：17/17；21 次缺失/空/超长路径调用全部返回 0，`launch_ext_link_ok`；绝不传真实程序路径）
> - `src/search_keys.blood` 新增 `pub fn safe_drop_cp(s: str) -> str`（`drop_last_cp_local` 本就已是 `pub`，`safe_drop_cp` 作为对外修复入口）+ 3 条测试 → `blood test -k search_keys` **27/27**
>
> ### integrator 仅需 4 步
> 1. **`package.blood`** `c_sources` 末尾追加 `"win/launch_ext.cpp"`（`libs` 已有 `shell32`/`user32`/`ole32`，无需新增）。
> 2. **`src/main.blood` `main()` provide 链**：**嵌套合并**加入 `provide { tidebar.bridge_launch_ext.Native } { ... }`（放在 `return run_app()` 外层；若 Pass 1 已加 `bridge_na` / `bridge_clip_paste` / `bridge_power` / `bridge_uninst` 等，只在其内层/外层追加，**绝不覆盖删除**其它 service）。
> 3. **`run_app()` `needs`** 末尾追加 `, tidebar.bridge_launch_ext.Native`。
> 4. **Enter 族分支**：用 `CONTRACT-S3E-LAUNCH-EXT.md` §3.4 的精确片段替换原 §2.3 的 `SK_RUN || SK_RUN_ADMIN || SK_RUN_NEW_INSTANCE || SK_OPEN_LOCATION` 分支（`lidx → bridge_launcher.app_exe/app_path → bridge_launch_ext.open_as/open_new/reveal`；成功完成动作，失败/特殊行/UAC 取消 → `SK_FALLBACK_RUN` 普通 `sm_activate`）。
>
> ### 中文/Emoji 退格修复（`safe_drop_cp`）
> `src/main.blood` 里两处 `tidebar.panel_start.drop_last_cp(...)` 替换为 `tidebar.search_keys.safe_drop_cp(...)`：
> - `src/main.blood:2375`（开始面板退格；若 S3d §2.3 键盘块已应用，其 `SK_BACKSPACE` 分支直接写 `safe_drop_cp`）
> - `src/main.blood:2473`（剪贴板面板退格：`cl_query = tidebar.search_keys.safe_drop_cp(cl_query)`）
> （`panel_start.blood:368` 定义与内部测试不改；外部不再调用后中文 trap 失效。`drop_last_cp_local` 与 `safe_drop_cp` 均为 `pub` 且等价。）
>
> 原 §2.1–§2.4 其余内容与 §1/§3 测试清单保持有效；原 §2.5(c) 以 S3e 契约 §3.4 为准。

> 工作树：`C:/Users/18225/orca/workspaces/Tidebar/s3-shortcuts`（分支 `TryWorld2026/s3-shortcuts`，已 `git merge main` 到 `4aadf06`；**commit `99e7116f6b88e7651c69b119ae6aac6563cd917e`** 仅 1 文件 `src/search_keys.blood`，754 行，未 push/未 merge）
> 单写者新文件：**仅 `src/search_keys.blood`**（`namespace tidebar.search_keys`，纯函数无 extern/无 I/O；未改 `search.blood` / `panel_start.blood` / `main.blood`）
> PRD 行：`X-06`（搜索/启动器键盘交互：Esc 清空/关闭、Enter 族修饰键、上下翻页/Home/End、Tab 补全、过滤分类、词删除）
> GUI 隔离：本任务全程未运行 `tidebar.exe` / 未做 GUI verify / 未 taskkill / 未模拟输入；验证仅 `blood check`、`blood test -k search_keys`、仓库外临时副本 `blood check`。

## 0. 交付验证

- `blood check` → `ok: check`
- `blood test -k search_keys` → **24/24 全绿**（`picked=24 executed=24 passed=24 failed=0`）
- 仓库外干跑副本 `D:/18225/Temp/s3d-dry/repo`（当前 main + §2.1–§2.4 全套补丁）：`blood check` → `ok: check`；再叠加 §2.5 可选 launcher 扩展后 `blood check` → `ok: check`，且 **`blood build -o dist/tidebar.exe` → `ok: built tidebar.main.main -> dist/tidebar.exe`**（03:34，exit 0，1,342,976 字节，只构建未启动 exe；PE 导出表含 `tb_launch_open_as` / `tb_launch_open_new` / `tb_launch_reveal`）——**主补丁与可选扩展均可直接编译链接**。
- **发现并规避一个既有隐患**：`panel_start.drop_last_cp(s)` 对非 ASCII 字节调用 `std.text.push_byte`，在中文/Emoji 查询上会触发 `requires_violation`（测试复现：`drop_last_cp("咖啡x")` 直接 trap）。本契约的新键盘块用 `tidebar.search_keys.drop_last_cp_local`（经 `std.text.from_utf8_lossy`，UTF-8 安全）替换，顺带修复。

## 1. `src/search_keys.blood` 公共 API（`namespace tidebar.search_keys`）

### 1.1 动作码区间布局（互不重叠）

| 区间 | 常量 | 值 | 触发（`resolve`） | 宿主映射 |
|---|---|---|---|---|
| — | `SK_NONE` | 0 | 未映射键 / `total<=0` 时的结果相关键 | 忽略 |
| 1..14 | `SK_BACKSPACE` | 1 | `Backspace`（无 Ctrl/Alt；Shift 仍为普通删除） | `sm_query = drop_last_cp_local(sm_query)`（空串忽略） |
| | `SK_DELETE_WORD` | 2 | `Ctrl+Backspace` / `Alt+Backspace` | `sm_query = drop_word_local(sm_query)`（空串忽略） |
| | `SK_PREV` / `SK_NEXT` | 3 / 4 | `Up` / `Down`（忽略修饰；`total>0`） | `step_sel(sm_sel, ±1, sm_total)`（与 `panel_start.move_sel` 逐值一致，循环） |
| | `SK_PAGE_UP` / `SK_PAGE_DOWN` | 5 / 6 | `PageUp` / `PageDown`（`total>0`） | `page_sel(sm_sel, PAGE_SIZE, sm_total, ±)`（一页 8 行，夹取不循环） |
| | `SK_FIRST` / `SK_LAST` | 7 / 8 | `Home` / `End`（`total>0`） | `home_end_sel(is_end, sm_total)` |
| | `SK_TAB_COMPLETE` | 9 | 裸 `Tab`（`total>0`） | 取选中行 title → `complete_query(sm_query, cand)` 并重建 |
| | `SK_FILTER_PREV` / `SK_FILTER_NEXT` | 10 / 11 | `Shift+Tab` / `Left`（前）；`Ctrl+Tab` / `Right`（后） | `sm_filter = filter_step(sm_filter, fwd, FILTER_COUNT)` 并重建 |
| | `SK_OPEN_DETAIL` / `SK_CLEAR_FILTER` | 12 / 13 | **保留，`resolve` 永不返回**（宿主可作上下文手势） | — |
| | `SK_ESC` | 14 | `Esc`（任意修饰） | 全局 Esc 块：`esc_action(len(sm_query))` → `ESC_CLEAR` 清空 / `ESC_CLOSE` 关闭 |
| 20..23 | `SK_RUN` | 20 | `Enter`（`total>0`） | `sm_activate(...)` + `sm_close = true` |
| | `SK_RUN_ADMIN` | 21 | `Ctrl+Enter` / `Ctrl+Shift+Enter`（`total>0`） | 可选 §2.5 `bridge_launcher.open_as(lidx)`，失败/未接线 → `SK_FALLBACK_RUN` 普通打开 |
| | `SK_RUN_NEW_INSTANCE` | 22 | `Shift+Enter`（`total>0`） | 可选 §2.5 `bridge_launcher.open_new(lidx)`，失败/未接线 → 回退普通打开 |
| | `SK_OPEN_LOCATION` | 23 | `Alt+Enter`（`total>0`） | 可选 §2.5 `bridge_launcher.reveal(lidx)`，失败/未接线 → 回退普通打开 |
| | `SK_FALLBACK_RUN` | = `SK_RUN` (20) | 无触发键；安全降级别名 | 宿主对无 API 的修饰键动作按普通打开处理（诚实降级） |
| 40..43 | `SK_SET_FILTER_BASE + k` | 40..43 | `Ctrl+1..4`（`k = vk - 49`，可无结果时用） | `sm_filter = sk_act - SK_SET_FILTER_BASE` 并重建 |

规则（已全部测试）：
- `Enter` 优先级 `Alt > Ctrl > Shift`：`Ctrl+Alt+Enter` → `SK_OPEN_LOCATION`；`Ctrl+Shift+Enter` → `SK_RUN_ADMIN`。
- `Tab`：`Alt+Tab` → `SK_NONE`（保留给全局窗口切换器）；`Shift+Tab`（含 Ctrl+Shift）→ 上一分类；`Ctrl+Tab` → 下一分类；裸 `Tab` 且 `total<=0` → `SK_NONE`。
- `Left/Right` 不移动文本光标（搜索框无横向光标）：`Left` = 上一分类、`Right` = 下一分类；`Alt+Left/Right` → `SK_NONE`（保留）。
- `total <= 0` 时禁用结果相关键（上下/翻页/Home/End/Enter 族/裸 Tab 补全）；编辑、Esc、Tab 分类切换、Left/Right、Ctrl+1..4 始终可用。
- `resolve` 只返回上表动作码（保留码 12/13 永不出现）；`tab_idx` 参数为调用现场稳定性保留（无状态，宿主可用 `filter_step` 算新分类）。
- Esc 决策单独域：`esc_action(query_len)`：`>0 → ESC_CLEAR (1)`，`<=0 → ESC_CLOSE (2)`。

### 1.2 纯助手

```blood
pub fn resolve(vk: i32, ctrl: bool, shift: bool, alt: bool, tab_idx: i32, total: i32) -> i32
pub fn step_sel(sel: i32, delta: i32, total: i32) -> i32          // == panel_start.move_sel(sel, ±1, total)
pub fn page_sel(sel: i32, page_size: i32, total: i32, forward: bool) -> i32
pub fn home_end_sel(is_end: bool, total: i32) -> i32
pub fn esc_action(query_len: i32) -> i32                          // ESC_CLEAR=1 / ESC_CLOSE=2
pub fn drop_last_cp_local(s: str) -> str                          // UTF-8 安全删尾字符
pub fn drop_word_local(s: str) -> str                             // 去尾空白 + 删尾 token（"hello world"→"hello"；"咖啡 拿铁"→"咖啡"；"咖啡拿铁"→""）
pub fn complete_query(query: str, candidate: str) -> str          // 空/非路径→candidate；含 \ 或 / → 保留前缀到最后一个分隔符再拼 candidate；candidate 自带路径→原样
pub fn filter_name(filter: i32) -> str                            // 全部 / 应用 / 快捷 / 网页/文件
pub fn filter_shows_apps(filter: i32) -> bool                     // 0 全部、1 应用 → true；2 快捷、3 网页/文件 → false；越界 → true
pub fn filter_keep_kind(filter: i32, kind: i32) -> bool
pub fn filter_results(filter: i32, res: Vec<tidebar.search.SearchResult>) -> Vec<tidebar.search.SearchResult>
pub fn filter_rank(filter: i32, rank: Vec<i32>) -> Vec<i32>
pub fn filter_step(tab_idx: i32, forward: bool, n: i32) -> i32    // 循环；n<=0 → 0
```
- 过滤分类：`0 全部`（同现状）；`1 应用`（仅 `KIND_APPS`/`KIND_QUERY` 非特殊行，保留应用排名）；`2 快捷`（仅特殊行：计算/换算/网页/路径/设置/文件 + S3 快捷 kind 8..12，隐藏应用）；`3 网页/文件`（`KIND_URL/PATH/DEEPLINK/FILE` + `tidebar.shortcuts.KIND_WEB`，隐藏应用）。
- 测试 24 条：区间布局/键解析/与 `move_sel` 逐值一致/翻页/Home End/Enter 族优先级/Tab/Left Right/Esc/词删/路径补全/分类过滤/全键矩阵值域/空结果行为等。

## 2. `src/main.blood` 接线（当前 main `4aadf06` 锚点；已干跑 `blood check` 通过）

### 2.1 状态变量（`let sm_scroll: i32 = 0` 之后，约 1451 行）

```blood
    // X-06 (S3d): active result filter tab (0 全部, 1 应用, 2 快捷, 3 网页/文件).
    let sm_filter: i32 = 0
```

### 2.2 4 处结果生成点应用过滤（保持原锚点文本不变，只包一层 helper）

**(a) Win 热键打开开始菜单（约 1616–1618 行）**：
```blood
                            let (r0, k0) = tidebar.panel_start.build(sm_query, sm_apps)
                            sm_res = tidebar.search_keys.filter_results(sm_filter, r0)
                            sm_rank = tidebar.search_keys.filter_rank(sm_filter, k0)
```
**(b) Dock 菜单 `cmd == 280` 打开开始菜单（约 2206–2208 行）**：同上三行（缩进 24 空格）。

**(c) 字符输入 `ev.kind == 9`（约 2362–2366 行，`file_append` 先跑再过滤）**：
```blood
                            sm_query = tidebar.panel_start.push_cp(sm_query, ev.wheel)
                            let (r1, k1) = tidebar.panel_start.build(sm_query, sm_apps)
                            tidebar.panel_start.file_append(mut r1)
                            sm_res = tidebar.search_keys.filter_results(sm_filter, r1)
                            sm_rank = tidebar.search_keys.filter_rank(sm_filter, k1)
                            sm_sel = 0
                            sm_scroll = 0
                            repaint = true
```
**(d) 退格**由 §2.3 的新键盘块整体替换（`SK_BACKSPACE` 分支同样 `build → file_append → filter_results/filter_rank`）。

> 若 S3 契约（`append_to_results`）已接入：把 `file_append(mut r1)` 前后顺序保持为 `build → append_to_results → file_append → filter_results/filter_rank`、`sm_rank = filter_rank(sm_filter, k1)`；其余不变。

### 2.3 替换 `panel_id == 1` 的整个 `} else if ev.kind == 8 { ... }` 块（约 2371–2394 行）

```blood
                    } else if ev.kind == 8 {
                        let vk = ev.pad
                        // X-06 (S3d): live modifier state (17 Ctrl, 16 Shift, 18 Alt).
                        let kctrl = tidebar.bridge.Win.key_down(17) != 0
                        let kshift = tidebar.bridge.Win.key_down(16) != 0
                        let kalt = tidebar.bridge.Win.key_down(18) != 0
                        let sk_act = tidebar.search_keys.resolve(vk, kctrl, kshift, kalt, sm_filter, sm_total)
                        if sk_act == tidebar.search_keys.SK_BACKSPACE {
                            if std.text.len(sm_query) > 0 {
                                sm_query = tidebar.search_keys.drop_last_cp_local(sm_query)
                                let (r1, k1) = tidebar.panel_start.build(sm_query, sm_apps)
                                tidebar.panel_start.file_append(mut r1)
                                sm_res = tidebar.search_keys.filter_results(sm_filter, r1)
                                sm_rank = tidebar.search_keys.filter_rank(sm_filter, k1)
                                sm_sel = 0
                                sm_scroll = 0
                                repaint = true
                            }
                        } else if sk_act == tidebar.search_keys.SK_DELETE_WORD {
                            if std.text.len(sm_query) > 0 {
                                sm_query = tidebar.search_keys.drop_word_local(sm_query)
                                let (r1, k1) = tidebar.panel_start.build(sm_query, sm_apps)
                                tidebar.panel_start.file_append(mut r1)
                                sm_res = tidebar.search_keys.filter_results(sm_filter, r1)
                                sm_rank = tidebar.search_keys.filter_rank(sm_filter, k1)
                                sm_sel = 0
                                sm_scroll = 0
                                repaint = true
                            }
                        } else if sk_act == tidebar.search_keys.SK_PREV || sk_act == tidebar.search_keys.SK_NEXT {
                            let delta = if sk_act == tidebar.search_keys.SK_PREV { -1 } else { 1 }
                            sm_sel = tidebar.search_keys.step_sel(sm_sel, delta, sm_total)
                            sm_scroll = tidebar.panel_start.scroll_for(sm_sel, sm_scroll, sm_total)
                            repaint = true
                        } else if sk_act == tidebar.search_keys.SK_PAGE_UP || sk_act == tidebar.search_keys.SK_PAGE_DOWN {
                            let fwd = sk_act == tidebar.search_keys.SK_PAGE_DOWN
                            sm_sel = tidebar.search_keys.page_sel(sm_sel, tidebar.search_keys.PAGE_SIZE, sm_total, fwd)
                            sm_scroll = tidebar.panel_start.scroll_for(sm_sel, sm_scroll, sm_total)
                            repaint = true
                        } else if sk_act == tidebar.search_keys.SK_FIRST || sk_act == tidebar.search_keys.SK_LAST {
                            sm_sel = tidebar.search_keys.home_end_sel(sk_act == tidebar.search_keys.SK_LAST, sm_total)
                            sm_scroll = tidebar.panel_start.scroll_for(sm_sel, sm_scroll, sm_total)
                            repaint = true
                        } else if sk_act == tidebar.search_keys.SK_TAB_COMPLETE {
                            if sm_total > 0 {
                                // Candidate: selected special row title, or selected ranked app name.
                                let sk_cand = "".clone()
                                if sm_sel < sm_nspec {
                                    let sk_sr = tidebar.panel_start.special_at(sm_res, sm_sel)
                                    sk_cand = sk_sr.title.clone()
                                } else {
                                    let sk_ri = sm_sel - sm_nspec
                                    let sk_ai = if sk_ri >= 0 && sk_ri.to_u64() < sm_rank.len() { sm_rank[sk_ri.to_u64()] } else { -1 }
                                    if sk_ai >= 0 && sk_ai.to_u64() < sm_apps.len() {
                                        sk_cand = sm_apps[sk_ai.to_u64()].clone()
                                    }
                                }
                                sm_query = tidebar.search_keys.complete_query(sm_query, sk_cand)
                                let (r1, k1) = tidebar.panel_start.build(sm_query, sm_apps)
                                tidebar.panel_start.file_append(mut r1)
                                sm_res = tidebar.search_keys.filter_results(sm_filter, r1)
                                sm_rank = tidebar.search_keys.filter_rank(sm_filter, k1)
                                sm_sel = 0
                                sm_scroll = 0
                                repaint = true
                            }
                        } else if sk_act == tidebar.search_keys.SK_FILTER_PREV || sk_act == tidebar.search_keys.SK_FILTER_NEXT {
                            sm_filter = tidebar.search_keys.filter_step(sm_filter, sk_act == tidebar.search_keys.SK_FILTER_NEXT, tidebar.search_keys.FILTER_COUNT)
                            let (r1, k1) = tidebar.panel_start.build(sm_query, sm_apps)
                            tidebar.panel_start.file_append(mut r1)
                            sm_res = tidebar.search_keys.filter_results(sm_filter, r1)
                            sm_rank = tidebar.search_keys.filter_rank(sm_filter, k1)
                            sm_sel = 0
                            sm_scroll = 0
                            repaint = true
                        } else if sk_act >= tidebar.search_keys.SK_SET_FILTER_BASE && sk_act <= tidebar.search_keys.SK_SET_FILTER_BASE + tidebar.search_keys.FILTER_COUNT - 1 {
                            sm_filter = sk_act - tidebar.search_keys.SK_SET_FILTER_BASE
                            let (r1, k1) = tidebar.panel_start.build(sm_query, sm_apps)
                            tidebar.panel_start.file_append(mut r1)
                            sm_res = tidebar.search_keys.filter_results(sm_filter, r1)
                            sm_rank = tidebar.search_keys.filter_rank(sm_filter, k1)
                            sm_sel = 0
                            sm_scroll = 0
                            repaint = true
                        } else if sk_act == tidebar.search_keys.SK_RUN || sk_act == tidebar.search_keys.SK_RUN_ADMIN
                            || sk_act == tidebar.search_keys.SK_RUN_NEW_INSTANCE || sk_act == tidebar.search_keys.SK_OPEN_LOCATION {
                            if sm_total > 0 {
                                // X-06 Enter family. launcher_bridge currently exposes only
                                // open(index); the three modified variants safely degrade to
                                // SK_FALLBACK_RUN (== SK_RUN, normal open). Apply §2.5 to unlock
                                // admin / new-instance / reveal.
                                sm_activate(sm_sel, sm_res, sm_rank, sm_nspec)
                                sm_close = true
                            }
                        }
                        // SK_ESC is handled once by the global Esc block below (clear -> close).
                    } else if ev.kind == 1 && in_panel {
```
> 若 S3 契约 §3.3 已应用（`sm_activate` 新增 `mut tm, mut pm, now_ms` 并返回 bool），把上面的调用改为
> `if sm_activate(sm_sel, sm_res, sm_rank, sm_nspec, mut tm, mut pm, mono_ms) { sm_close = true }`，其余不变。

### 2.4 全局 Esc 块（约 2807–2808 行）改为「开始面板先清空 query，再按才关」

把
```blood
                if ev.kind == 8 && ev.pad == 27 {
                    sm_close = true
                } else if ev.kind == 2 && !in_panel {
```
改为
```blood
                if ev.kind == 8 && ev.pad == 27 {
                    // X-06 (S3d): start panel Esc clears a non-empty query first (and returns
                    // to 全部 filter); a second Esc on an empty query closes the panel.
                    let sk_esc_clear = panel_id == 1
                        && tidebar.search_keys.esc_action(std.text.len(sm_query).to_i32()) == tidebar.search_keys.ESC_CLEAR
                    if sk_esc_clear {
                        sm_query = ""
                        sm_filter = 0
                        let (r1, k1) = tidebar.panel_start.build(sm_query, sm_apps)
                        tidebar.panel_start.file_append(mut r1)
                        sm_res = tidebar.search_keys.filter_results(sm_filter, r1)
                        sm_rank = tidebar.search_keys.filter_rank(sm_filter, k1)
                        sm_sel = 0
                        sm_scroll = 0
                        repaint = true
                    } else {
                        sm_close = true
                    }
                } else if ev.kind == 2 && !in_panel {
```

### 2.5 可选：解锁 `SK_RUN_ADMIN` / `SK_RUN_NEW_INSTANCE` / `SK_OPEN_LOCATION`（3 个小导出）

现状核实：`win/launcher.cpp` / `src/launcher_bridge.blood` 只有 `open(index)`（`ShellExecuteW("open")`），**没有**按 launcher 索引的 runas / 新实例 / 资源管理器定位接口（`bridge.Win.group_action(index, 6/7/8)` 的 index 是 Dock 分组而非搜索结果的 launcher 索引，不能直接复用）。可选补丁：

**(a) `win/launcher.cpp` 在 `tb_launch_open` 之后追加**：
```cpp
__declspec(dllexport) int32_t tb_launch_open_as(int32_t index) {
    try {
        if (index < 0 || static_cast<size_t>(index) >= g_apps.size()) return 0;
        const AppEntry& e = g_apps[static_cast<size_t>(index)];
        if (e.exe.empty()) return 0; // UWP / advertised shortcuts cannot be elevated; host falls back.
        SHELLEXECUTEINFOW sei{};
        sei.cbSize = sizeof(sei);
        sei.fMask = SEE_MASK_FLAG_NO_UI;
        sei.lpVerb = L"runas";
        sei.lpFile = e.exe.c_str();
        sei.nShow = SW_SHOWNORMAL;
        return ShellExecuteExW(&sei) ? 1 : 0;
    } catch (...) { return 0; }
}

__declspec(dllexport) int32_t tb_launch_open_new(int32_t index) {
    try {
        if (index < 0 || static_cast<size_t>(index) >= g_apps.size()) return 0;
        const AppEntry& e = g_apps[static_cast<size_t>(index)];
        // Prefer the resolved exe so single-instance .lnk shortcuts still start a new process.
        if (!e.exe.empty()) return shell_open(e.exe);
        if (!e.lnk.empty()) return shell_open(e.lnk);
        return 0;
    } catch (...) { return 0; }
}

__declspec(dllexport) int32_t tb_launch_reveal(int32_t index) {
    try {
        if (index < 0 || static_cast<size_t>(index) >= g_apps.size()) return 0;
        const AppEntry& e = g_apps[static_cast<size_t>(index)];
        if (e.exe.empty()) return 0;
        std::wstring args = L"/select,\"" + e.exe + L"\"";
        HINSTANCE r = ShellExecuteW(nullptr, L"open", L"explorer.exe", args.c_str(), nullptr, SW_SHOWNORMAL);
        return reinterpret_cast<INT_PTR>(r) > 32 ? 1 : 0;
    } catch (...) { return 0; }
}
```

**(b) `src/launcher_bridge.blood` `extern service Native` 追加**：
```blood
    // X-06: elevated open / new instance / reveal in Explorer for launcher entry `index`.
    fn open_as(index: i32) -> i32 = "tb_launch_open_as";
    fn open_new(index: i32) -> i32 = "tb_launch_open_new";
    fn reveal(index: i32) -> i32 = "tb_launch_reveal";
```
包装（文件末尾）：
```blood
pub fn open_as(index: i32) -> i32 needs { Native } { Native.open_as(index) }
pub fn open_new(index: i32) -> i32 needs { Native } { Native.open_new(index) }
pub fn reveal(index: i32) -> i32 needs { Native } { Native.reveal(index) }
```

**(c) 把 §2.3 Enter 族的最后一个分支（`SK_RUN || SK_RUN_ADMIN || SK_RUN_NEW_INSTANCE || SK_OPEN_LOCATION`）替换为**（已干跑 `blood check` + `blood build` 通过）：
```blood
                        } else if sk_act == tidebar.search_keys.SK_RUN || sk_act == tidebar.search_keys.SK_RUN_ADMIN
                            || sk_act == tidebar.search_keys.SK_RUN_NEW_INSTANCE || sk_act == tidebar.search_keys.SK_OPEN_LOCATION {
                            if sm_total > 0 {
                                if sk_act == tidebar.search_keys.SK_RUN {
                                    sm_activate(sm_sel, sm_res, sm_rank, sm_nspec)
                                } else {
                                    let ri_sel = sm_sel - sm_nspec
                                    let lidx = if ri_sel >= 0 && ri_sel.to_u64() < sm_rank.len() { sm_rank[ri_sel.to_u64()] } else { -1 }
                                    let done = if lidx >= 0 && sk_act == tidebar.search_keys.SK_RUN_ADMIN {
                                        tidebar.bridge_launcher.open_as(lidx) != 0
                                    } else if lidx >= 0 && sk_act == tidebar.search_keys.SK_RUN_NEW_INSTANCE {
                                        tidebar.bridge_launcher.open_new(lidx) != 0
                                    } else if lidx >= 0 && sk_act == tidebar.search_keys.SK_OPEN_LOCATION {
                                        tidebar.bridge_launcher.reveal(lidx) != 0
                                    } else {
                                        false
                                    }
                                    if !done {
                                        // SK_FALLBACK_RUN (== SK_RUN): honest safe fallback.
                                        sm_activate(sm_sel, sm_res, sm_rank, sm_nspec)
                                    }
                                }
                                sm_close = true
                            }
                        }
```
（若 S3 契约已应用：`sm_activate(...)` 调用改为带 `mut tm, mut pm, mono_ms` 的 7 参版本。）
未应用 §2.5 时：`SK_RUN_ADMIN / SK_RUN_NEW_INSTANCE / SK_OPEN_LOCATION` 一律按 `SK_FALLBACK_RUN` 普通打开（§2.3 已如此实现，注释写明诚实降级）；特殊行（calc/url/file 等，`lidx < 0`）同样回退普通打开。

### 2.6 `panel_start.blood` 说明（不需改）

- `panel_start.move_sel` 保持原样；`search_keys.step_sel` 与其在 `sel 0..total-1, delta ±1` 上逐值一致（测试断言）。
- `page_sel` 用 `PAGE_SIZE = 8 == panel_start.ROWS`；`scroll_for` 继续由 `panel_start` 负责滚动窗口。
- **`panel_start.drop_last_cp` 的既有 bug**（非 ASCII 字节 → `std.text.push_byte` trap）：不修改该文件；新键盘块改用 `search_keys.drop_last_cp_local` 后失效路径被绕过（开始面板中文/Emoji 退格不再 trap）。其它面板若仍调用 `panel_start.drop_last_cp`（如剪贴板搜索 `cl_query`），建议 integrator 顺手替换为 `tidebar.search_keys.drop_last_cp_local`。
