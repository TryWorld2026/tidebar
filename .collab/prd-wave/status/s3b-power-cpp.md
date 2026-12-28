# S3b — power.cpp / power_bridge 落地 + 安全链接自检 + 卸载映射适配

工作树：`C:/Users/18225/orca/workspaces/Tidebar/s3-shortcuts`（分支 `TryWorld2026/s3-shortcuts`，已 `git merge main` 到 `920486e`，含 S3 `a481bb1`）
契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-S3-SHORTCUTS.md`（顶部已插入「⚠️ S3b 更新」）

## 状态：实现与验证全部完成（2026-12-29 03:09）— commit `c1eb82dc9c73ad8cf4514045260f91240e3a70bc`

提交：`c1eb82d`（分支 `TryWorld2026/s3-shortcuts`，基于已 `git merge main` 的 `920486e`；4 文件：`win/power.cpp`、`src/power_bridge.blood`、`tools/probe_power.py`、`src/shortcuts.blood`；未 push、未 merge main）。干跑副本 `D:/18225/Temp/s3b-dry/` 未提交。

### 交付文件（本分支新增/修改）
- `win/power.cpp`（新，纯 C ABI `tb_pw_*`，不 include `native.h`，无 WinRT）
  - `tb_pw_supported(kind)`：只读；1..5 → 1，其余 → 0
  - `tb_pw_battery_pct()`：只读 `GetSystemPowerStatus`；0..100 或 -1（无电池/未知）
  - `tb_pw_confirm_text(ptr, len)`：`MessageBoxW` OK/Cancel（`MB_DEFBUTTON2` 默认取消）；1=确定，0=取消/空/过长/异常
  - `tb_pw_power(kind)`：**函数第一行越界直接 `return 0`（零 OS 调用）**；1 `LockWorkStation()`、2 `SetSuspendState(FALSE,FALSE,FALSE)`、3/4/5 `ExitWindowsEx`（先启用 `SeShutdownPrivilege`，用宽字面量不依赖 UNICODE 宏）
  - `tb_pw_uninstall_run(ptr, len)`：已确认的注册表 `UninstallString` → `CreateProcessW`（不经 cmd.exe）；1=已启动
- `src/power_bridge.blood`（新，`namespace tidebar.bridge_power`，`extern service Native`）
  - 包装：`power_supported` / `battery_pct` / `confirm_text` / `power_do` / `uninstall_run`（后三者名字与原契约 `main.blood` 补丁一致）
- `tools/probe_power.py`（新，安全自检）
  - 静态审计：`native.h` 未引入、导出恰为 5 个 `tb_pw_*`、bridge 符号与导出一一对应、`tb_pw_power` 的越界 guard 在 `LockWorkStation()` 之前、探针只传 9999
  - 编译链接：`clang++ -std=c++20 -O2 -DNDEBUG -DWIN32_LEAN_AND_MEAN` + `-luser32 -lpowrprof -ladvapi32`
  - `--selftest`：只调只读（`tb_pw_supported(0..5,9999)`、`tb_pw_battery_pct()`、空输入 `tb_pw_confirm_text(0,0)` / `tb_pw_uninstall_run(0,0)`）→ 输出 `power_link_ok`，exit 0
  - `--bad-kind`：**只调 `tb_pw_power(9999)`** → 0，输出 `bad_kind_ok`，exit 0；从未传 1..5
- `src/shortcuts.blood`：新增纯适配 `app_from_registry(name, display_icon, uninstall_cmd, install_location) -> InstalledApp` + 1 条测试（旧 25 条不变）

### 验证
- [x] `python tools/probe_power.py` → **15/15 checks passed**（`power_link_ok`；`battery_pct=98`；`power_9999_zero=0`；`bad_kind_ok`）
- [x] 仓库 `blood check` → `ok: check`
- [x] 仓库 `blood test -k shortcuts` → `listed=0 picked=28 executed=28 passed=28 failed=0 skipped=0 refused=0`（原 26 + 新增 1 条 shortcuts 测试 + hotkeys 1）
- [x] 仓库外干跑副本 `D:/18225/Temp/s3b-dry/repo`（当前 main + 全套 contract 补丁：`package.blood` 加 `win/power.cpp`、`main()` provide、`run_app needs`、`sm_activate`、4 处 `append_to_results`、`cmd 350–354`、`panel_start` 标签/图标、`comp_host` 电源子菜单）：`blood check` → `ok: check`
- [x] 干跑副本 `blood build -o dist/tidebar.exe` → **`ok: built tidebar.main.main -> dist/tidebar.exe`**（03:08，exit 0，1,305,600 字节；只构建，未启动 exe）；PE 导出表含全部 5 个符号：`tb_pw_supported` / `tb_pw_battery_pct` / `tb_pw_confirm_text` / `tb_pw_power` / `tb_pw_uninstall_run` —— 证明 `win/power.cpp` 在 `package.blood` 现有 libs（user32/advapi32/powrprof）下可编译链接

### 备注
- `package.blood` `libs` 已有 `user32` / `shell32` / `powrprof`，`\x61dvapi32`（advapi32）也在；无需新增 libs。
- integrator 接线只需：`package.blood` 加 `"win/power.cpp"`、`main()` provide 加 `tidebar.bridge_power.Native`、`run_app` needs 加同名；原契约 §3–§6 的 `main.blood` / `panel_start` / `comp_host` 补丁**保持不变**。
- B6 卸载映射：`tidebar.bridge_uninst` 的 `app_name/icon/uninstall_cmd/install_location` 与 S3 `InstalledApp` 字段一一对应，用 `app_from_registry(...)` 组装 6 行循环即可；契约 S3b 顶部已给出片段。
