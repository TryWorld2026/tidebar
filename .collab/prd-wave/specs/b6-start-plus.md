你是 Tidebar PRD 冲刺的子工作树 worker（B6 开始菜单分区 + 注册表卸载枚举）。仓库 Tidebar（Blood 0.0.25 + C++20，MIT），基线 `main@7886c88`（先 `git log -1` 确认，未改前不符则 `git reset --hard 7886c88`）。
铁律：只改你名下文件；绝不 push/merge main；**禁止运行 `tidebar.exe`、禁止 GUI verify、禁止 `taskkill`**；**绝不执行任何卸载程序**（只读注册表 HKLM/HKCU Uninstall 键！）。验证用 `blood check`、`blood test -k panel_start`（优先 `-k`）、以及独立只读注册表探针。

# B6：开始菜单分区（Pinned / Recent / A–Z）+ 卸载注册表只读枚举（B-01 / B-02 / blood-bar 卸载）
状态文件：`E:/CodingXM/Tidebar/.collab/prd-wave/status/b6-start-plus.md`（绝对路径写主工作树共享目录）
契约文件：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-B6-START.md`

## 你的文件（只允许这些）
- `src/panel_start.blood`（独占修改；**保持 `main.blood` 当前调用的所有 public 签名和语义兼容**：先 grep `panel_start` `src/main.blood` 看全部调用：`W/H`（保持 640×460 不变）、`draw(px,py,p,query,res,rank,apps,sel,scroll)`（保持签名与现有行几何语义，或把新分区做成独立 `draw2/hit2` 给 integrator 切换——推荐新 `draw2` 系列 + 旧 `draw` 原样/小改进，零破坏）、`build`、`file_append`、`special_count`、`special_at`、`is_special_row`、`total_rows`、`row_at`、`clamp_scroll`、`clamp_sel`、`move_sel`、`scroll_for`、`push_cp`、`drop_last_cp`、`letter_of`、`app_query`）
- 新建 `src/start_sections.blood`（namespace `tidebar.start_sections`：Pinned / Recent / A–Z / 常用分区纯模型 + MRU 记录与 JSON 持久化，测试同文件）
- 新建 `win/uninstall.cpp`（独立只读注册表枚举 C++ TU，`extern "C" tb_uninstall_*`，自包含不 include native.h）
- 新建 `src/uninstall_bridge.blood`（namespace `tidebar.bridge_uninst`，声明 `Native` 服务）
共享：`CONTRACT-B6-START.md`、`status/b6-start-plus.md`。

## 交付 A：`win/uninstall.cpp` + `src/uninstall_bridge.blood`（只读注册表，绝不执行卸载）
- 枚举三处 Uninstall 根：
  1. `HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall`（64 位视图 `KEY_WOW64_64KEY`）
  2. `HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall`（32 位视图 `KEY_WOW64_32KEY`）
  3. `HKCU\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall`（`KEY_WOW64_64KEY`）
- 每个子键读 `DisplayName`（非空且**不含** `DisplayName` 缺省跳过，跳过 `SystemComponent == 1` 的系统组件、`ParentKeyName` 非空的更新补丁可选跳过以减少噪音——跳过 `SystemComponent=1` 必做）、`UninstallString`、`DisplayIcon`、`InstallLocation`、`DisplayVersion`、`Publisher`、`QuietUninstallString`。
- 去重：同一 `UninstallString` + 同名去重（大小写不敏感）；排序按 `DisplayName` 字母升序；过滤空 `UninstallString`；上限 512 条。
- C ABI 导出：
  - `int32_t tb_uninst_refresh(void)` → 重读注册表并缓存，返回条数（纯只读，<200ms）；
  - `int32_t tb_uninst_count(void)`；
  - `int32_t tb_uninst_name(int32_t i, uint8_t* out, size_t cap)`（UTF-8 字节数，`mut out` 约定）；
  - `int32_t tb_uninst_uninstall_cmd(int32_t i, uint8_t* out, size_t cap)`（原始卸载串，仅字符串返回，**绝不调用**）；
  - `int32_t tb_uninst_quiet_cmd(int32_t i, uint8_t* out, size_t cap)`（静默卸载串若存在否则空）；
  - `int32_t tb_uninst_icon(int32_t i, uint8_t* out, size_t cap)`（DisplayIcon 路径）；
  - `int32_t tb_uninst_version(int32_t i, uint8_t* out, size_t cap)`；
  - `int32_t tb_uninst_publisher(int32_t i, uint8_t* out, size_t cap)`。
- 写一个 `tools/probe_uninstall.cpp`? 若需要可新建（允许额外新建 `tools/probe_uninstall.cpp` 与 `tools/verify-uninstall.py`），编译独立 exe 调 `refresh/count/name` 打印前 5 项名与总条数并断言 `count >= 5`（本机装了大量软件）且不含空名、重复率低——纯只读安全验证。C++ 用 clang++ 或 MSVC 编译（`win` 只用 `advapi32`、`ole32`）。

## 交付 B：`src/start_sections.blood`（纯模型）
- **MRU 最近启动**：`Mru { items: Vec<MruItem> }`（`MruItem { app_key: str, count: i32, last_min: i32 }`）`mru_new()`、`mru_record(mut m, key, now_min)`（同 key 更新 `count+1`/`last_min` 并移到最前；上限 50 条）、`mru_top(m, n) -> Vec<str>`（按 `last_min` 降序取 key）与 JSON `mru_to_json`/`mru_from_json`（坏数据安全回空，参考 `clipboard` JSON 编码范式）。
- **Pinned 置顶应用**：存 `Vec<str>` key（应用名或路径），`pins_add/pins_remove/pins_has/pins_move` 纯操作。
- **分区构建 `build_home(apps: Vec<str>, pinned_keys: Vec<str>, mru_keys: Vec<str>) -> HomeLayout`**（或直接给纯函数返回各分区的应用索引列表）：
  - `pinned_indices`：把 `pinned_keys` 匹配到 `apps` 的下标（精确优先、大小写不敏感回退）；
  - `recent_indices`：按 `mru_keys` 匹配到 `apps` 下标（去重、不与 pinned 重复或允许重复都行——Smooth Pinned 与 Recent 可重叠或跳过 pinned 写明并测试，建议跳过已在 pinned 出现的避免重复展示）；
  - `letter_buckets(apps) -> Vec<i32>` 或 `letter_groups`：按 A–Z/# 分组排序（复用 `panel_start.letter_of` 思路）；
  - 网格几何：Pinned 5 列图标格（格宽 `W/5`，图标中心 y、标签下方），Recent 2 列行（每行高 40 DIP），所有纯 rect 计算与 hit 函数（`pin_cell_rect(i)`、`recent_row_rect(i)` 等返回简单 rect struct），测试覆盖边界与不重叠。

## 交付 C：`src/panel_start.blood` 新增 `draw2`（保留旧 API）
- 新增 `start_hit2(...)` / `start_draw2(...)`：当 `query` 为空时展示 Smooth 开始菜单分区（顶部搜索框带放大镜 + **Pinned** 标题 + 最多 5–10 个图标格显示真实图标——图标绘制若调 `bridge_launcher.Native.icon` 需 `needs { tidebar.bridge_launcher.Native, tidebar.bridge.Win, std.mem.Arena }`（main 已 provide `bridge_launcher.Native`，integrator 给调用处 `needs` 加即可），格子下方应用名截断小字 + **Recent** 标题 + 最近 2–4 行（图标 + 名称）+ 底部页脚键帽；当 `query` 非空时退化成你现有的真实图标搜索结果列表）。
- 给 `hit2` 设计清晰 id 编码（Pinned 格 id、Recent 行 id、搜索行 id、卸载/电源入口 id 不冲突），返回结构或编码表写进契约；同时保留旧 `draw/hit/row_at` 不动（或 `draw` 继续用现有实现），保证当前 `main.blood` 在 integrator 切换前一切如旧且 `blood check` ok。
- ≥ 10 条新测试（空 query Pinned/Recent 映射、非空 query 回退列表、几何在面板内、id 区间互不重叠）。

## 契约与验证
- `blood check` ok、`blood test -k start_sections`、`-k panel_start` 全绿、全量 `blood test` 绿；只读卸载探针 `verify-uninstall.py` 运行 PASS。
- `CONTRACT-B6-START.md` 写 integrator 精确补丁：①`package.blood` 加 `win/uninstall.cpp`；②`main()` `provide` 加 `tidebar.bridge_uninst.Native` 与 `run_app` `needs` 同步（给出完整替换后的 `main()` 文本防止大括号错位）；③开始面板切 `start_draw2`/`start_hit2` 的 `main.blood` 片段（把 `pinned`/`mru` 存在 main 的变量与加载/保存 `recent.json` 接 `Win.write_atomic`；点击 Pinned 启动 `bridge_launcher.Native.open(app_index)`；启动应用后调 `mru_record` 并写盘）；④卸载入口建议：在应用右键菜单（`win/win_enum.cpp` 或菜单）留待后续接 S3 `shortcuts` 卸载匹配——这里先给 integrator 说明卸载枚举缓存接口与 S3 `shortcuts` 的对接约定（S3 `shortcuts` 的 `UninstallPlan` 读其契约，若还没出来就先给接口说明）。
- commit 你的文件，worker_done 简明回报。目标 40 分钟。
