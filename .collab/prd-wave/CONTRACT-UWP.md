# CONTRACT-UWP — PRD B-01 剩余 UWP 应用支持

分支：`TryWorld2026/hub-main`（已 merge main 到 `f3f3eb7`；未 push、未 merge main）。
新增文件（全部本 worker 名下，未改动任何现有文件）：
- `win/uwp_apps.cpp` — 独立 C++20/WinRT TU（纯 C ABI `tb_uwp_*`）
- `src/uwp_bridge.blood` — `tidebar.bridge_uwp.Native`（+ `app_name/app_aumid` 辅助）
- `src/uwp_model.blood` — 纯模型/合并/去重/评分 `tidebar.uwp_model` + 16 条测试
- `tools/probe_uwp.cpp` + `tools/verify-uwp.py` — 只读探针与验证（不调用有效索引的 launch）

---

## 1. win/uwp_apps.cpp（C ABI，链接无需新增库）

枚举：`Windows.Management.Deployment.PackageManager.FindPackagesForUser(L"")`（当前用户），过滤
`IsFramework()` / `IsResourcePackage()` / `IsStub()`；读取每包 `Package.InstalledLocation().Path()\AppxManifest.xml`，标准库字符串解析每个 `<Application ...>` 开标签提取 `Id`、`Executable`、`EntryPoint`、`DisplayName`（无 Id 或 Executable 与 EntryPoint 皆空则跳过）。AUMID = `<Package.Id().FamilyName()>!<Application Id>`。显示名优先级：`AppListEntry.DisplayInfo().DisplayName()`（仅多应用包/包名为空时按需查询，避免全量 1.7s 开销）→ 清单 `Application DisplayName` → `Package.DisplayName()` → 去除 `ms-resource:` 前缀的清单/包名回退 → `Package.Id().Name()`。按显示名排序、按名称/AUMID 去重、上限 256。Manifest 读取用最多 6 个 Win32 线程并行（WinRT 对象只在调用线程使用；冷刷新实测 ~1.5s，之前串行 ~4.6s）。
启动：本地镜像 `CLSID_ApplicationActivationManager` / `IID_IApplicationActivationManager`（不依赖 uuid.lib；`shell32/ole32` 已在 `package.blood` libs 中），`CoCreateInstance(CLSCTX_LOCAL_SERVER)` + `ActivateApplication(aumid, nullptr, AO_NONE, &pid)`。

| 导出 | 语义 |
|---|---|
| `int32_t tb_uwp_refresh(void)` | 重新枚举并缓存，返回条数（<=256，异常/不可用返回 0，不抛跨边界）。冷调用阻塞 ~1.5–4s，只应在开始菜单懒扫描时调用一次，禁止在绘制帧调用 |
| `int32_t tb_uwp_count(void)` | 最近一次 refresh 的缓存条数 |
| `int32_t tb_uwp_name(int32_t i, uint8_t* out, size_t cap)` | UTF-8 显示名；返回写入字节数（无 NUL）；越界或 cap 不足返回 -1；建议 cap>=512 |
| `int32_t tb_uwp_aumid(int32_t i, uint8_t* out, size_t cap)` | UTF-8 AUMID（`Family!AppId`）；同上 |
| `int32_t tb_uwp_launch(int32_t i)` | `ActivateApplication(AO_NONE)`；1 成功 / 0 失败或越界；越界不触碰 COM |

线程/并发：缓存由 SRWLOCK 保护；`refresh` 可重复调用。探针/测试未调用有效索引的 `launch`（避免弹窗/抢前台），仅验证越界返回 0；集成后由 GUI 测试点选。

---

## 2. 纯模型 `src/uwp_model.blood`（`tidebar.uwp_model`）

- `pub const KIND_UWP: i32 = 8`（现有 search kind 0..7 之外；不改 `search.blood`）。
- `pub fn combine_apps(lnk_names, uwp_names, uwp_aumids) -> (Vec<str>, Vec<i32>)`：**推荐接线路径**。
  返回 `(combined_names, uwp_map)`：`combined_names[0..lnk_n-1]` 保持 launcher 顺序/索引不变；其后追加合法（名称非空、AUMID 含唯一 `!`）且与 `.lnk` 及已收 UWP 名称大小写不敏感去重的 UWP 显示名。`uwp_map[k]` 把 combined 下标 `lnk_n + k` 映射回原始 `tb_uwp` 索引。
- `pub fn uwp_index_for(combined_index, lnk_count, uwp_map) -> i32`：combined 下标 → 原始 tb_uwp 索引（-1 表示 launcher 条目/越界）。
- `pub fn is_uwp_aumid(s) -> bool`、`pub fn query_score(name, aumid, query) -> i32`（空查询 0；名称走 `search.score_name`；AUMID 子串匹配 `AUMID_MATCH_SCORE=50000`，低于任何名称匹配）。queries 大小写不敏感。
- `pub fn merge_uwp_into_results(query, uwp_names, uwp_aumids, existing) -> Vec<SearchResult>`：独立 SearchResult 合并路径（`kind=KIND_UWP`, `title=name`, `subtitle="UWP 应用"`, `value=AUMID`, `score`），保留 existing 顺序、按标题去重、按分数降序+名称升序、最多加 256 条。**注意**：`panel_start.is_special_row` 会把非 `KIND_APPS/KIND_QUERY` 的 kind 当特殊行排到顶部且用特殊行样式/无真实图标；因此主线采用 `combine_apps`（下述），`merge_uwp_into_results` 仅给直接渲染 SearchResult 列表或后续 UI 用。
- 测试：`blood test -k uwp_model` 16/16（kind 唯一、AUMID 校验/trim、combine 顺序与 source map、与 lnk 去重、UWP 内去重、非法/短数组、query 评分 tier、merge 保留 existing/排序/去重/AUMID 子串/MAX_RESULTS 截断）。

---

## 3. 给 integrator 的精确接线（已在外置 ovnfs 副本预演 `blood check` ok）

### 3.1 `package.blood`：`c_sources` 增加 `"win/uwp_apps.cpp"`
```blood
c_sources: [..., "win/notify_host.cpp", "win/uwp_apps.cpp"]
```
libs 无需改动（`windowsapp`/`ole32`/`shell32`/`user32` 已在 `libs`；`IApplicationActivationManager` 的 CLSID/IID 本地镜像，不需要 `uuid`）。

### 3.2 `src/main.blood`：`main()` 的 `provide` 链最内层增加
```blood
provide { tidebar.bridge_notify.Native } {
    provide { tidebar.bridge_uwp.Native } {
        return run_app()
    }
}
```
`run_app()` 的 `needs { ... }` 末尾加 `, tidebar.bridge_uwp.Native`。

### 3.3 `src/main.blood`：开始菜单状态区（`let sm_scanned = false` 附近）增加
```blood
    let sm_lnk_n: i32 = 0
    let sm_uwp_map: Vec<i32> = Vec.new()
```
放在 `let sm_apps: Vec<str> = Vec.new()` 之前/附近即可。

### 3.4 `src/main.blood`：两处懒扫描（Win 点击开面板 & Dock 菜单 `cmd == 280`）
两处原 `if !sm_scanned { ... }` 里，在收集完 launcher `sm_apps` 之后追加下面这段（缩进随所在位置调整；逻辑相同）：
```blood
                                // UWP (PRD B-01 remainder): append deduped packaged apps after
                                // the launcher entries so existing .lnk indices stay valid.
                                sm_lnk_n = sm_apps.len().to_i32()
                                let uwp_n = tidebar.bridge_uwp.Native.refresh()
                                let uwp_cap: u64 = if uwp_n > 0 { uwp_n.to_u64() } else { 0 }
                                let uwp_names: Vec<str> = Vec.with_capacity(uwp_cap)
                                let uwp_aumids: Vec<str> = Vec.with_capacity(uwp_cap)
                                let wi: i32 = 0
                                while wi < uwp_n {
                                    let wnb = std.bytes.Bytes.zeroed(512)
                                    let wn = tidebar.bridge_uwp.Native.name(wi, mut wnb)
                                    if wn > 0 {
                                        uwp_names.push(std.text.from_utf8_lossy(wnb.view_range(0, wn.to_u64())))
                                    } else {
                                        uwp_names.push("")
                                    }
                                    let wab = std.bytes.Bytes.zeroed(512)
                                    let wa = tidebar.bridge_uwp.Native.aumid(wi, mut wab)
                                    if wa > 0 {
                                        uwp_aumids.push(std.text.from_utf8_lossy(wab.view_range(0, wa.to_u64())))
                                    } else {
                                        uwp_aumids.push("")
                                    }
                                    wi += 1
                                }
                                let (merged_apps, uwp_map) = tidebar.uwp_model.combine_apps(sm_apps, uwp_names, uwp_aumids)
                                sm_apps = merged_apps
                                sm_uwp_map = uwp_map
```
（`sm_apps` 必须是可重赋值的 `let`——当前已是；`panel_start.build(sm_query, sm_apps)` 的 `rank` 是 combined 下标，不需改 `panel_start`。）
冷刷新 ~1.5–4s 会发生在首次打开开始菜单；如想更顺滑可在 `run_app` 启动早期后台/空闲时预热点，但不要放进 `draw_frame`。默认 `sm_scanned` 已保证每会话只一次。

### 3.5 `src/main.blood`：`sm_activate` 精确改造（保证点击 UWP 走 `tb_uwp_launch`，绝不启动错 `.lnk`）
```blood
priv fn sm_activate(sel: i32, res: Vec<tidebar.search.SearchResult>, rank: Vec<i32>, n_spec: i32,
                   uwp_map: Vec<i32>, lnk_n: i32)
    needs { tidebar.bridge_launcher.Native, tidebar.bridge_uwp.Native, std.mem.Arena } {
    if sel < n_spec {
        let sr = tidebar.panel_start.special_at(res, sel)
        if sr.kind == tidebar.search.KIND_URL || sr.kind == tidebar.search.KIND_PATH || sr.kind == tidebar.search.KIND_DEEPLINK {
            let cp = std.ffi.CStr.from_str(sr.value) catch { std.Malformed {} => c"" }
            let _ = tidebar.bridge_launcher.Native.open_target(cp.as_ptr(), cp.len())
        }
        return
    }
    let ri = sel - n_spec
    if ri >= 0 && ri.to_u64() < rank.len() {
        let ai = rank[ri.to_u64()]
        if ai >= 0 && ai < lnk_n {
            let _ = tidebar.bridge_launcher.Native.open(ai)
        } else if ai >= lnk_n {
            // UWP entries are appended after the launcher list; uwp_map maps the combined
            // index back to the original tb_uwp index (never launches a .lnk entry).
            let wi = tidebar.uwp_model.uwp_index_for(ai, lnk_n, uwp_map)
            if wi >= 0 {
                let _ = tidebar.bridge_uwp.Native.launch(wi)
            }
        }
    }
}
```
两处调用点（panel 1 `vk == 13` 与点击行）改为：
```blood
sm_activate(sm_sel, sm_res, sm_rank, sm_nspec, sm_uwp_map, sm_lnk_n)
```
**索引映射正确性**：`rank` 来自 `tidebar.search.rank_names(sm_apps, aq)`，即 combined 下标。`0..sm_lnk_n-1` → `launcher.open(ai)`（与以前完全一致）；`>=sm_lnk_n` → `uwp_index_for` → `uwp_map[k]` = 原始 `tb_uwp` 索引 → `tb_uwp_launch(wi)`。`combine_apps` 不会改动原 launcher 段顺序/长度，因此 `launcher.icon(ai)`、pin/mru 等既有索引不变；UWP 行 `launcher.icon(ai)` 返回 0，`panel_start.draw` 自动回退为字母 accent 磁贴（如需 UWP 图标，可后续用 `SHGetFileInfo(shell:AppsFolder\<AUMID>)` 扩展 `win/uwp_apps.cpp` 并让 `panel_start` 在 `ai >= lnk_n` 时调用，非本轮必需）。

### 3.6 可选：单独读取缓存（避免每次刷新）
`tidebar.bridge_uwp.app_name(i)` / `app_aumid(i)` 为 Blood 侧 512 字节安全包装；`Native.count()` 可读缓存数。

---

## 4. 验证（本工作树最终状态）
- `python tools/verify-uwp.py`：9/9 PASS（MSVC + SDK cppwinrt 临时探针；本机 `count=90`；首 16 条全部 `valid=1`、AUMID 单 `!`、名称非空、名称/AUMID 唯一；越界 name/aumid=-1、launch(-1/count+7)=0；`probe_ok=1`；`refresh_ms` 优化后约 1.5s）。
- 探针绝不调用有效索引的 `tb_uwp_launch`，只读枚举，不改系统状态/不抢焦点/不动鼠标键盘。
- `blood check` ok；`blood test -k uwp_model` 16/16。
- 外置 ovnfs 副本按 §3 片段打补丁后 `blood check` ok（未改动本工作树任何现有文件）。
- Commit：`bb0ffd70aa`（新文件 5 个；父 `f3f3eb7`）。
