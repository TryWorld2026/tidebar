# B6 — 开始菜单分区（Pinned / Recent / A–Z）+ 只读卸载注册表枚举

工作树：`C:/Users/18225/orca/workspaces/Tidebar/b6-start-plus`（分支 `TryWorld2026/b6-start-plus`；基线源码同 `main@7886c88`，本地 HEAD `4d6e933` 仅多 docs 提交，未 reset）
契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-B6-START.md`

## 状态：实现与验证完成（2026-12-29 02:56）

### 交付
- [x] `src/start_sections.blood`（新，`tidebar.start_sections`，纯模型，无 needs/FFI）
  - MRU `Mru/MruItem`：`mru_new/mru_record`（同 key CI 累加 count+1/last_min 移最前，上限 50）、`mru_top`（last_min 降序）、`mru_to_json/mru_from_json`（坏数据回空、清洗重复/空 key/上限）
  - Pinned：`pins_add/pins_remove/pins_has/pins_move`、`default_pin_keys`、`find_app`（精确优先、CI 回退）
  - 分区：`build_home`（Pinned 上限 10、Recent 上限 6 且跳过已在 Pinned 的应用、`letter_buckets`）
  - A–Z/#：`letter_bucket_of`、`letter_label`、`letter_buckets`、`letter_groups`（组内 CI 排序）
  - 持久化：`state_to_json/state_from_json`（pins + mru 合并写 `recent.json`）
  - 几何：`pin_cell_rect/pin_icon_rect/pin_label_rect/pin_cell_at`、`recent_row_rect/recent_row_at`、`rect_contains/rects_overlap/rect_inside`
  - 17 条测试全绿
- [x] `src/panel_start.blood`（仅追加，旧 API 零改动）
  - `start_hit2(px,py,query,res,rank,apps,pinned,mru_keys,scroll,x,y)` 纯命中：空 query → Pinned 100+slot / Recent 200+slot / footer 电源 900 / 卸载 901；非空 query → 搜索可见行 300+slot（绝对行 = scroll+slot）
  - `start_draw2(px,py,p,query,res,rank,apps,pinned,mru_keys,sel,scroll)`：空 query 画 5 列 Pinned 图标格（真实图标 + 截断标签）+ 2 列 Recent 行 + 搜索框/标题/空状态/键帽 + 电源/卸载 chip；非空 query 委托旧 `draw(...)` 返回真实图标搜索结果列表
  - 辅助：`is_pin_id/is_recent_id/is_search_id/pin_slot_of/recent_slot_of/search_row_of/power_chip_rect/uninstall_chip_rect`
  - 新增 12 条测试（id 区间互斥、空 query Pinned/Recent 映射、空格 query 首页、非空 query 回退列表、scroll 映射、footer chips、面板外/装饰区、几何在面板内、未匹配 key 无幻影命中、special+app 行）
- [x] `win/uninstall.cpp`（新，自包含 C++20，不 include native.h）
  - 只读枚举 HKLM 64 / HKLM 32 / HKCU Uninstall；过滤空 DisplayName、SystemComponent=1、ParentKeyName、空 UninstallString；按 CI 名称+UninstallString 去重；按 DisplayName 升序；上限 512
  - `tb_uninst_refresh/count/name/uninstall_cmd/quiet_cmd/icon/version/publisher` + 扩展 `tb_uninst_install_location`
  - 无 ShellExecute/CreateProcess/system/注册表写 API（`verify-uninstall.py` 静态审计通过）
- [x] `src/uninstall_bridge.blood`（新，`tidebar.bridge_uninst.Native` 9 个函数 + UTF-8 helper）
- [x] `tools/probe_uninstall.cpp` + `tools/verify-uninstall.py`（只读探针与验证脚本）
  - 运行结果：`8/8 checks passed`；`tb_uninst_refresh` cold 15–47 ms / warm 32 ms（<200 ms），`count=90`，空名 0、空卸载串 0、重复 pair 0、重复名称对 1（1.1%）、排序正确
- [x] `CONTRACT-B6-START.md`：C ABI 表、id 编码表、几何常量、持久化 JSON 形状、`package.blood` + `main()`/`run_app needs` 完整文本、`main.blood` 开始面板切换全套补丁（`sm_home_*` helper、状态变量、两处播种、`draw_frame` 签名/调用、`panel_id==1` 输入块）、S3 `shortcuts.plan_uninstall` 对接与卸载 chip hook
- [x] 契约补丁在隔离副本实测：`b6-verify` 按契约粘贴后 `blood check` → `ok: check`

### 验证记录
- `blood check`（本工作树）→ `ok: check`
- `blood test -k start_sections` → `17 picked / 17 passed`
- `blood test -k panel_start` → `28 picked / 28 passed`（旧 16 + 新 12）
- `python tools/verify-uninstall.py` → `8/8 checks passed`
- 全量 `blood test` → `511 picked / 511 passed / 0 failed`（基线 482 + B6 新增 29 条）

### 备注 / 留给 integrator
- 提交：`02e9493`（分支 `TryWorld2026/b6-start-plus`，6 个文件 `src/panel_start.blood` `src/start_sections.blood` `src/uninstall_bridge.blood` `win/uninstall.cpp` `tools/probe_uninstall.cpp` `tools/verify-uninstall.py`；未 push / 未 merge main）。
- `win/win_enum.cpp` 右键菜单「卸载…」未改（Hub 所有）；对接约定见契约 §5，复用 S3 `shortcuts.plan_uninstall`，卸载器仅在二次确认后由 S3 `bridge_power.uninstall_run` 执行。
- 与 S3 契约差异：S3 §7 预留 `tb_uninstall_enum` 行文本，本 B6 交付结构化的 `tb_uninst_*` 缓存接口；契约已给出 8 行构造 `Vec<InstalledApp>` 的适配片段。
- `ID_POWER`（900）/ `ID_UNINSTALL`（901）chip 已绘制并命中；点击 hook 在原 `main.blood` 中保留 `repaint = true`，待 integrator 接 S3 电源菜单/卸载匹配。
