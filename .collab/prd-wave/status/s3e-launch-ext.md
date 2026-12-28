# S3e — launcher 扩展正式落地（`win/launch_ext.cpp` + `launch_ext_bridge.blood`）+ UTF-8 退格安全修复

工作树：`C:/Users/18225/orca/workspaces/Tidebar/s3-shortcuts`（分支 `TryWorld2026/s3-shortcuts`，已 `git merge main` 到 `0b09041`）
契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-S3E-LAUNCH-EXT.md`（新）+ `CONTRACT-X06-SEARCH-KEYS.md` 顶部「⚠️ S3e 更新」（已插入）
PRD：`X-06`（搜索/启动器键盘：Enter 族修饰键 + 中文退格安全）
安全：全程未运行 `tidebar.exe`、未 GUI verify、未 taskkill、未模拟输入；探针只传不存在/空/超长路径，绝不传真实程序路径、不触发 UAC/弹窗。

## 状态：实现与验证全部完成（2026-12-29 03:42）— commit `8fed581cd8c45319949da4b100c686cd7feeb58e`

提交：`8fed581`（分支 `TryWorld2026/s3-shortcuts`，基于已 `git merge main` 的 `0b09041`；4 文件：`win/launch_ext.cpp`、`src/launch_ext_bridge.blood`、`tools/probe_launch_ext.py`、`src/search_keys.blood`；未 push、未 merge main）。干跑副本 `D:/18225/Temp/s3e-dry/` 未提交。

### 交付文件
- **`win/launch_ext.cpp`**（新，独立 C++20 TU，纯 C ABI `tb_launch_*`，不 include `native.h`、不含 `MessageBox`）
  - `tb_launch_open_as(ptr,len)`：UTF-8 路径 → trim/去引号 → `GetFileAttributesW` 必须存在且非目录 → `ShellExecuteExW`（`runas` + `SEE_MASK_FLAG_NO_UI`）；1=接受/启动，0=缺失/目录/取消/失败
  - `tb_launch_open_new(ptr,len)`：存在校验 → `ShellExecuteW("open")`
  - `tb_launch_reveal(ptr,len)`：存在校验 → `explorer.exe /select,"<path>"`
  - 空指针/len=0/len>4096/空串/空白/宽字符>1024 → 直接 0，**任何 `ShellExecute*` 之前必过 `existing_path()` 守卫**
- **`src/launch_ext_bridge.blood`**（新，`namespace tidebar.bridge_launch_ext`，`extern service Native`）
  - `open_as(ptr,len) -> tb_launch_open_as`、`open_new -> tb_launch_open_new`、`reveal -> tb_launch_reveal`；包装 `open_as(path)` / `open_new(path)` / `reveal(path)`（`needs { Native, std.mem.Arena }`）
  - 服务名：`tidebar.bridge_launch_ext.Native`
- **`tools/probe_launch_ext.py`**（新，安全探针：静态审计 + 独立 exe 编译链接 + `--selftest`）
- **`src/search_keys.blood`**（改）：新增 `pub fn safe_drop_cp(s: str) -> str`（转发 `drop_last_cp_local`；两者均 `pub`），新增 3 条测试（ASCII/中文/Emoji）→ 共 27 条；其余不变

### 契约要点（integrator 只需 4 步）
1. `package.blood` `c_sources` 追加 `"win/launch_ext.cpp"`（`libs` 已有 shell32/user32/ole32）
2. `main()` `provide` 链**嵌套合并** `provide { tidebar.bridge_launch_ext.Native }`（不要覆盖 Pass 1 已有 `bridge_na`/`bridge_clip_paste`/`bridge_power`/`bridge_uninst` 等）
3. `run_app` `needs` 追加 `, tidebar.bridge_launch_ext.Native`
4. Enter 族分支按 `CONTRACT-S3E-LAUNCH-EXT.md` §3.4：`lidx → app_exe/app_path → bridge_launch_ext.open_as/open_new/reveal`，失败/UAC 取消/特殊行 → `SK_FALLBACK_RUN` 普通 `sm_activate`；旧 §2.5 索引版 launcher.cpp/launcher_bridge 补丁作废
5. 中文退格：`src/main.blood:2375`（开始面板）与 `:2473`（剪贴板）的 `tidebar.panel_start.drop_last_cp(...)` → `tidebar.search_keys.safe_drop_cp(...)`（S3d 新键盘块已直接用 `safe_drop_cp`）；`panel_start.blood:368` 定义不改

### 验证
- [x] `python tools/probe_launch_ext.py` → **17/17 checks passed**（`launch_ext_link_ok`；3 导出 × 7 种失败安全输入 = 21 次调用全返回 0；构建 `clang++ … -lshell32 -lole32 -luser32`）
- [x] 仓库 `blood check` → `ok: check`
- [x] 仓库 `blood test -k search_keys` → `listed=0 picked=27 executed=27 passed=27 failed=0 skipped=0 refused=0`
- [x] 仓库外干跑 `D:/18225/Temp/s3e-dry/repo`（当前 main + S3d §2.1–§2.4 + S3e §3.1–§3.5）：`blood check` → `ok: check`
- [x] 干跑 `blood build -o dist/tidebar.exe` → **`ok: built tidebar.main.main -> dist/tidebar.exe`**（03:40，exit 0，1,379,840 字节，只构建未启动；PE 导出表含 `tb_launch_open_as` / `tb_launch_open_new` / `tb_launch_reveal`）
- [ ] 全量 `blood test`：未跑（仅模块测试；避免干扰 Integration Pass 1 GUI 测试）
