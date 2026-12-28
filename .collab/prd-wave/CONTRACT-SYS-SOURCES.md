# CONTRACT — B-02 系统源聚合（`src/system_sources.blood`）

- Worktree: `TryWorld2026/b2-code-spike`（已 `git merge main` 对齐最新 main）
- 唯一新增文件：`src/system_sources.blood`（namespace `tidebar.system_sources`，纯 Blood、零 extern service、零 I/O）
- 测试同文件 **20 条**；`blood check` → `ok: check`；`blood test -k system_sources` → **20/20 全绿**
- 共享：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-SYS-SOURCES.md`、`status/b2d-sys-src.md`

## 1. 关键结论（读码确认，零 `sm_activate` 改动）

- `src/main.blood` 现有 `sm_activate`（约 237 行）：
  ```blood
  if sel < n_spec {
      let sr = tidebar.panel_start.special_at(res, sel)
      if sr.kind == KIND_URL || sr.kind == KIND_PATH || sr.kind == KIND_DEEPLINK {
          let cp = std.ffi.CStr.from_str(sr.value) catch { std.Malformed {} => c"" }
          let _ = tidebar.bridge_launcher.Native.open_target(cp.as_ptr(), cp.len())
      }
      return
  }
  ```
  → `KIND_DEEPLINK`、`KIND_PATH`、`KIND_URL` 都直接 `open_target(sr.value)`（`ShellExecuteW("open", value)`）。本模块所有条目使用 **`tidebar.search.KIND_DEEPLINK`**，`value` 为完整 `C:\Windows\System32\...` 路径或 `ms-settings:` URI，**无需改 `sm_activate`**。
- `src/panel_start.blood`：`is_special_row` = `kind != KIND_APPS && kind != KIND_QUERY`；`special_count` 统计所有特殊行；`special_at(res, k)` 按 `res` 顺序取第 k 个特殊行；`draw` 中 `idx < n_spec` 走 `special_at(res, idx)`，`idx >= n_spec` 走 `rank[idx - n_spec]`；`kind_label(KIND_DEEPLINK)` = `"设置"`，`special_glyph` = `"⚙"`，`special_subtitle` 直接显示条目的 subtitle（`管理控制台`/`控制面板`/`系统工具`/`系统设置`）。
- 传入 `panel_start.build` 的 `res` 对所有 `idx >= n_spec` 行都走 `rank`（`res` 中的 `KIND_QUERY`/`KIND_APPS` 行不参与应用行 index）；因此只要把系统结果作为特殊行插入，并保持 `rank` 原样，应用行索引完全不变。

## 2. API（`src/system_sources.blood`）

```blood
pub const DEFAULT_HITS: i32 = 5
pub const MIN_HITS: i32 = 1
pub const MAX_HITS: i32 = 12

pub fn catalog_count() -> i32                              // 40
pub fn search_sources(query: str, max_hits: i32) -> Vec<tidebar.search.SearchResult>
pub fn merge_system_into_start(
    mut res: Vec<tidebar.search.SearchResult>,
    sys: Vec<tidebar.search.SearchResult>,
    k: Vec<i32>,
) -> (Vec<tidebar.search.SearchResult>, Vec<i32>)
```

### 2.1 静态目录（40 条，全部 `KIND_DEEPLINK`，值唯一、全为固定路径/`ms-settings:`）

- **10 个管理控制台 `.msc`**：设备管理器 `devmgmt.msc`、磁盘管理 `diskmgmt.msc`、计算机管理 `compmgmt.msc`、服务 `services.msc`、本地用户和组 `lusrmgr.msc`（subtitle `管理控制台（专业版）`）、任务计划程序 `taskschd.msc`、性能监视器 `perfmon.msc`、事件查看器 `eventvwr.msc`、打印管理 `printmanagement.msc`、本地组策略编辑器 `gpedit.msc`（`管理控制台（专业版）`）
- **系统工具 / 控制面板 / 经典工具**：资源监视器 `resmon.exe`、系统配置 `msconfig.exe`、控制面板 `control.exe`、网络连接 `ncpa.cpl`、声音 `mmsys.cpl`（subtitle `控制面板 · 扬声器和麦克风`）、系统属性 `sysdm.cpl`、Windows 防火墙 `firewall.cpl`、用户账户 `netplwiz.exe`、任务管理器 `taskmgr.exe`、系统信息 `msinfo32.exe`、DirectX 诊断工具 `dxdiag.exe`
- **附件与命令工具**：记事本 `notepad.exe`、画图 `mspaint.exe`、截图工具 `SnippingTool.exe`、命令提示符 `cmd.exe`、Windows PowerShell `WindowsPowerShell\v1.0\powershell.exe`
- **14 个 `ms-settings:` 深链**：`bluetooth`、`network-status`、`network-wifi`、`display`、`sound`、`powersleep`、`storagesense`、`appsfeatures`、`defaultapps`、`windowsupdate`、`privacy-microphone`、`privacy-webcam`、`time-language`、`windowssecurity`
- 所有 `.msc/.cpl/.exe` 值均为 `C:\Windows\System32\<file>` 完整路径（PowerShell 为 `C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe`）；不收录 `format`/`diskpart`/注册表删除脚本；**未收录 `regedit`**（按任务允许选择更安全的常规 40 项）。
- 诚实说明：当前测试 VM 的 `System32` 下 `mspaint.exe` 与 `SnippingTool.exe` 实际缺失（其余 38 个路径模板与 `ms-settings:` 值均按规则构造；`msc/cpl/exe` 已用 `Test-Path` 核对存在）。标准 Windows 11 常规存在；若目标机缺失，`open_target` 会走 ShellExecute 失败（不崩溃），后续可将这两项改为 `mspaint.exe`/`ms-screensketch:` 或在集成时按环境调整，本模块值数量/唯一性测试不受影响。

### 2.2 匹配与打分 `search_sources(query, max_hits)`

- `query` `std.text.trim` 后为空 → 空 `Vec`；且 **`>` 开头（apps-only）、`=` 开头（计算器）、`file ` 前缀（文件搜索）、`ms-settings:` 开头（现有精确深链 passthrough）直接返回空 `Vec`**，避免与 `search.evaluate` 的现有路由重复。
- 大小写不敏感（ASCII）匹配 `title` / `subtitle` / `keywords`（含中文名、英文别名、常见 URI 后缀 token，如 `devmgmt`、`taskmgr`、`storagesense`）：
  ```
  title 完全相等 1000
  title 前缀     900
  keyword 完全相等（整串或空格分隔 token）800
  keyword 子串   700
  title 子串     600
  subtitle 子串  500
  ```
  每条取各字段最高分；按 score 降序 **稳定插入排序**（同分保持目录顺序）；`max_hits` 夹取 `1..12` 后截断。
- 每条结果：`kind = tidebar.search.KIND_DEEPLINK`（`!= KIND_APPS`，`panel_start.is_special_row` 为 true）、`title` 中文名、`subtitle` 分类说明、`value` 完整路径或 URI、`score > 0`。
- 无重复 `value`（目录唯一；测试覆盖宽查询结果内两两不等）。

### 2.3 合并 `merge_system_into_start(mut res, sys, k) -> (res, k)`

- **不变量**：保留 `k`（`rank` 应用下标表）完全不变；只把 `sys` 中 `kind` 非 `KIND_APPS/KIND_QUERY`、`value` 非空、且 `value` 未在原 `res` / 已接纳 `sys` 中出现的特殊行，插入到 **最后一个原有特殊行之后**（无原有特殊行时 index 0，即 `[KIND_QUERY]` 之前；全特殊结果时追加到末尾）。原特殊行顺序不变、新系统行紧随其后；`KIND_QUERY`/`KIND_APPS` 行与 `rank` 相对关系不变 → `special_at(res,i)`、`special_count`、`total_rows`、`draw` 的 `idx < n_spec` / `rank[idx - n_spec]` 完全兼容。
- 空 `sys` 或过滤后为空：返回原 `res` 的等价副本 + 原 `k`。
- `res` 为 `mut` 参数：函数内会同步写回 `res`（并返回合并后的 owned `Vec`，调用方使用返回值即可；`mut` 参数不能直接 move out，故返回独立副本）。
- 专测（6 条）：`[KIND_QUERY]` 正常查询插入；已有特殊行保持在系统行之前；空 `sys` no-op；过滤 APPS/QUERY/空 value/重复 value；全特殊结果末尾追加；用真实 `panel_start.build` + `search_sources` 验证 `special_count/special_at/total_rows/rank` 兼容（含 `[special_at(res, n_spec)].kind == -1` 与 `is_special_row(res, n_spec) == false`）。

---

## 3. 接线补丁（给 integrator；仅 4 处 `panel_start.build` 调用点；已在仓库外临时副本 `blood check` → `ok: check`）

> 临时副本：`C:/Users/18225/AppData/Local/Temp/b2d_contract_check`（复制 `src/`、`win/`、`package.blood`，贴入以下 4 处修改后 `blood check` 通过）。
> 当前 `src/main.blood` 中共有 **4 处** `tidebar.panel_start.build(sm_query, sm_apps)`（grep 确认无其他调用点）；每处都是把返回的 `r*` / `k*` 赋给 `sm_res` / `sm_rank`。**每处只需在 `build` 之后加两行，把返回的 `r0m/k0m` 赋给 `sm_res/sm_rank`**，不改 `sm_activate`、不改 `sm_nspec` 计算、不改 `file_append`。

### 3.1 Win 键打开开始菜单（约 1616 行；`tidebar.hotkeys.Intent.WinTap`）与 3.2 菜单 `cmd == 280`（约 2206 行）

两处原块（缩进分别为 28/24 空格）：
```blood
let (r0, k0) = tidebar.panel_start.build(sm_query, sm_apps)
sm_res = r0
sm_rank = k0
```
替换为（注意保持各自原有缩进）：
```blood
let (r0, k0) = tidebar.panel_start.build(sm_query, sm_apps)
let sys0 = tidebar.system_sources.search_sources(sm_query, 5)
let (r0m, k0m) = tidebar.system_sources.merge_system_into_start(mut r0, sys0, k0)
sm_res = r0m
sm_rank = k0m
```
（打开时 `sm_query` 被重置为 `""`，`search_sources` 返回空 → `merge` 等价 no-op；保留调用使四处逻辑一致。）

### 3.3 输入字符 `push_cp`（约 2363 行）与 3.4 退格 `drop_last_cp`（约 2376 行）

两处原块（缩进分别为 28/32 空格）：
```blood
let (r1, k1) = tidebar.panel_start.build(sm_query, sm_apps)
sm_res = r1
sm_rank = k1
tidebar.panel_start.file_append(mut sm_res)
```
替换为（保持各自原有缩进）：
```blood
let (r1, k1) = tidebar.panel_start.build(sm_query, sm_apps)
let sys1 = tidebar.system_sources.search_sources(sm_query, 5)
let (r1m, k1m) = tidebar.system_sources.merge_system_into_start(mut r1, sys1, k1)
sm_res = r1m
sm_rank = k1m
tidebar.panel_start.file_append(mut sm_res)
```
说明：
- `file_append` 只对 `res[0].kind == KIND_FILE`（`file ` 查询）生效；该查询下 `search_sources` 返回空、`merge` 原样保留 `KIND_FILE` 在首位，`file_append` 行为不变。其它查询 `file_append` 提前返回。
- 后续 `sm_nspec = tidebar.panel_start.special_count(sm_res)` / `sm_total = total_rows(sm_nspec, sm_rank.len())`（约 2356 行）自动把系统行算入特殊行；`sm_activate`（约 237 行）用 `special_at(res, sel)` 直接对系统行调用 `open_target(value)`；点击/回车后 `sm_close = true`。
- `panel_start.draw` 对系统行显示 `special_glyph(KIND_DEEPLINK)="⚙"`、右侧 `kind_label="设置"`、副标题为条目 `subtitle`。
- 选择行为：输入后 `sm_sel=0` 指向第一个特殊行（系统源）；若希望默认仍选第一个应用行可后续调整（本任务不改行为）。

**无需修改**：`sm_activate`、`panel_start.*`、`search.blood`、`panel_start.build` 的返回结构（`rank` 不变）、`file_append`。

---

## 4. 验证记录

- `blood check` → `ok: check`
- `blood test -k system_sources` → `picked=20 executed=20 passed=20 failed=0`
- 仓库外临时副本贴入 §3 四处补丁（全部 `panel_start.build` 调用点）→ `blood check` → `ok: check`
- 未跑全量 `blood test`/`blood build` / 未运行 `tidebar.exe`（遵循 CPU 静默窗口与 GUI 独占约束）

## 5. 诚实边界 / 未验证

- 未做 GUI 实机搜索验收；`C:\Windows\System32\mspaint.exe` 与 `SnippingTool.exe` 在当前 VM 缺失（见 §2.1），其余路径按标准 Windows 11 构造；`ms-settings:` URI 依赖目标系统设置注册；`.msc`/`.cpl` 依赖文件关联 `ShellExecute` 打开。
- 关键词匹配为大小写不敏感子串（无拼音/模糊拼写）；`>`/`=`/`file `/`ms-settings:` 前缀不返回系统源（由现有 `search.evaluate` 处理）。
- 目录为静态本地数据，零联网、无破坏性命令；`regedit` 未收录。
