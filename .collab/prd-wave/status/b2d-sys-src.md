# B2d — B-02 更多系统源聚合（`src/system_sources.blood`）状态

- Worker: b2-code-spike / task_6061f858f6dc / dispatch ctx_14cdcf20d5ab
- Worktree: `C:\Users\18225\orca\workspaces\Tidebar\b2-code-spike`（已 `git merge main` 对齐最新 main）
- 契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-SYS-SOURCES.md`（已写）
- 严格边界：仅新建 `src/system_sources.blood`（纯 Blood、零 extern）；未改现有文件、未 push/merge main、未运行 `tidebar.exe`/GUI/键鼠模拟；遵循 CPU 静默窗口（只跑一次 `blood check` + `blood test -k system_sources`，未跑全量 test/build）。

## 已完成

- [x] `src/system_sources.blood`（namespace `tidebar.system_sources`）：
  - 静态目录 **40 条**（10 `.msc` + 系统工具/控制面板 11 + 附件/命令工具 5 + 14 `ms-settings:` 深链），
    全部 `KIND_DEEPLINK`（`sm_activate` 现有分支直接 `open_target(value)`，零 `sm_activate` 改动）；
    value 唯一、全部为 `C:\Windows\System32\...` 完整路径或 `ms-settings:` URI；无 `format`/`diskpart`/
    注册表删除脚本，未收录 `regedit`。
  - `search_sources(query, max_hits)`：trim 空返回空；`>`/`=`/`file `/`ms-settings:` 路由不重复返回；
    大小写不敏感匹配 title/subtitle/keywords；打分 `title exact 1000 > title prefix 900 >
    keyword exact 800 > keyword substring 700 > title substring 600 > subtitle substring 500`；
    稳定插入排序降序；`max_hits` 夹取 1..12；结果 `kind == KIND_DEEPLINK != KIND_APPS`。
  - `merge_system_into_start(mut res, sys, k) -> (Vec<SearchResult>, Vec<i32>)`：过滤非特殊/空/重复值，
    插入到最后一个原有特殊行之后（`[KIND_QUERY]` 时 index 0；全特殊时末尾），`rank` 不变 → 与
    `panel_start.special_at/special_count/total_rows/draw` 索引完全兼容（6 条 merge 专测）。
  - `catalog_count()` = 40；测试 **20 条**全绿。
- [x] 契约：`main.blood` 全部 **4 处** `panel_start.build` 调用点（WinTap、cmd 280、push_cp、drop_last_cp）
    各加 2 行合并调用；已在仓库外临时副本 `C:/Users/18225/AppData/Local/Temp/b2d_contract_check`
    贴入全部 4 处并 `blood check` → `ok: check`；注明 `kind_label("设置")`/`special_glyph("⚙")`、
    `file_append` 顺序安全、`sm_activate` 无需改动。
- [x] commit 仅 `src/system_sources.blood`：`9c34d54 feat(search): aggregate Windows management consoles and system settings sources`
- [x] 契约/状态已写主工作树 `.collab/prd-wave/`；未 push、未改现有文件

## 验证记录

- `blood check` → `ok: check`
- `blood test -k system_sources` → `picked=20 executed=20 passed=20 failed=0`
- 临时副本 4 处补丁 → `blood check` → `ok: check`

## 诚实边界

- 未做 GUI 搜索验收（任务禁止）；当前 VM `System32` 缺 `mspaint.exe`/`SnippingTool.exe`（其余路径已核对存在），
  契约已如实注明；目标机缺失时 `open_target` 走 ShellExecute 失败不崩溃。
- 目录静态本地、零联网；关键词为子串匹配（无拼音/模糊拼写）。
