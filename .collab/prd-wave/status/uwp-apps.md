# UWP worker 状态（uwp-apps）

- 基线：merge main 到 `f3f3eb7`（同一工作树 `hub-main`，未 push / 未 merge main）。
- 新文件（只新建这些，未碰现有文件）：
  - `win/uwp_apps.cpp`：WinRT PackageManager 枚举当前用户 UWP 包 + 并行读取 AppxManifest.xml 解析 `<Application Id/Executable/EntryPoint/DisplayName>` → AUMID `<Family>!<AppId>`；过滤 IsFramework/IsResourcePackage/IsStub、无 Id 或无入口项；显示名按 AppListEntry→manifest→Package.DisplayName→去 ms-resource 前缀→包名回退；按名排序去重上限 256；`tb_uwp_refresh/count/name/aumid/launch`（IApplicationActivationManager，本地 CLSID/IID 免 uuid.lib）。
  - `src/uwp_bridge.blood`：`tidebar.bridge_uwp.Native` 声明 + `app_name/app_aumid` 包装。
  - `src/uwp_model.blood`：`KIND_UWP=8`、`combine_apps`（launcher 索引不变 + 追加去重 UWP + `uwp_map` 源映射）、`uwp_index_for`、`is_uwp_aumid`、`query_score`、`merge_uwp_into_results`（保留 existing + 去重 + 排序 + AUMID 子串匹配 + 上限 256）；16 条测试。
  - `tools/probe_uwp.cpp` + `tools/verify-uwp.py`：MSVC/cppwinrt 只读探针，不调用有效索引 launch。
- 验证：
  - `python tools/verify-uwp.py`：9/9 PASS，`refreshed=count=90`，AUMID 格式/唯一性/边界全 PASS，`refresh_ms≈1.5s`。
  - `blood check` ok；`blood test -k uwp_model` 16/16。
  - 外置 ovnfs 副本应用 `CONTRACT-UWP.md` §3 片段后 `blood check` ok。
- Commit：`bb0ffd70aa`（父 `f3f3eb7`），未 push / 未 merge main。
- 契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-UWP.md`（含 package.blood/main.blood 精确片段、索引映射保证、冷刷新提示）。
- 待办：integrator 应用 §3 接线并做 GUI 点击 UWP 验证（launch 未 live 测试，按禁令不弹应用）。
