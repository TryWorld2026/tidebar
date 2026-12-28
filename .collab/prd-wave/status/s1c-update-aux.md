# S1c 状态 — 自更新原生安全原语（SHA-256 / 原子换名 / `.old` 回滚 / 健康判定）与纯更新状态机（X-11 ④ / M7）

- 负责人：S1（s1-home-data）
- 工作树：`C:\Users\18225\orca\workspaces\Tidebar\s1-home-data`，分支 `TryWorld2026/s1-home-data`，已 `git merge main` 对齐 `d3f1221`
- Commit：**`15dd07f`**（仅 4 个新建自有文件；未改任何现有文件；未 push、未 merge main）
- 契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-UPDATE-AUX.md`（含 ABI 表、`package.blood` 一行、`main()` 完整替换文本 + `run_app` needs、update_flow API、后续 `--handover` 流程、B4 命名差异与统一建议、验证清单、诚实边界）

## 当前状态：完成（已 commit，待 integrator 合入 provide/needs/package 补丁 + 后续自更新功能接线）

### 新文件

- `win/update_aux.cpp`（新，436 行）：独立 C++20 TU，纯 `kernel32`（无 `bcrypt.lib`、无 COM/资源、不 include `native.h`），7 个 `tb_up_*` C ABI 导出，全部 `try/catch(...)` 兜底：
  - **纯 C++ FIPS 180-2 SHA-256**（标准 `K[64]` + 初始常数，64 KiB 分块流式读文件）：`tb_up_sha256_file(path, out_hex, cap)` → 64 个小写 hex + NUL；打不开/参数非法 → -1。
  - 交接：`tb_up_stage_ready`（`<exe>.new` 非空普通文件）、`tb_up_copy_new`（`src → <exe>.new`，覆盖过期 `.new`，拒绝空/缺失源）、`tb_up_swap`（先校验 exe/.new 再 `exe→.old`（REPLACE_EXISTING|WRITE_THROUGH）→ `.new→exe`；第二步失败立即 `.old→exe` 恢复，必要时 CopyFile 兜底）、`tb_up_rollback`（exe→`.bad`，`.old→exe`，删 `.bad`；无 `.old` → 0）、`tb_up_commit`（删 `.old` + 清 `.bad`；无 `.old` → 0）、`tb_up_launch_detached`（`CreateProcessW`，`DETACHED_PROCESS|CREATE_NEW_PROCESS_GROUP`，工作目录=exe 目录，不等待）。
  - 路径：UTF-8 `(addr,len)` → `MultiByteToWideChar(CP_UTF8)`（支持中文/空格目录）；守卫拒绝空/以 `\` `/` `.` 结尾/以 `.old`/`.new`/`.old.exe`/`.new.exe` 结尾（防套娃）。
- `src/update_aux_bridge.blood`（新，55 行）：`namespace tidebar.bridge_upd`，`extern service Native` 7 个声明 + ABI/命名/返回值注释。
- `src/update_flow.blood`（新，684 行，**20 条测试**）：`namespace tidebar.update_flow`，零 bridge 零 IO：
  - `UpdateCfg { interval_h: i32, observe_ms: i64 }`、`default_cfg()` = 6 h / 30000 ms；`AUTO_DOWNLOAD_DEFAULT=false`、`SILENT_INSTALL_DEFAULT=false`。
  - 阶段 `ST_IDLE(0)..ST_FAILED(6)`、`phase_name` 中文标签、`is_busy`、`can_transition` 精确转移表。
  - 门控：`can_start_check` / `can_start_download` / `can_start_handover(phase, verified)` / `should_auto_download` / `should_auto_restart(cfg, user_approved)` / `can_auto_restart(phase, verified, cfg, user_approved)`（无用户同意恒 false）。
  - 结果：`after_download(sha_ok, size_ok)`（两者皆真才 STAGED）、`after_handover(swap_ok, launch_ok)`、`observe_deadline_reached`、`observe_verdict(healthy, elapsed, cfg)`（healthy→COMMIT；unhealthy 到 30 s→ROLLBACK；否则 WAIT）、`verdict_phase`、`is_healthy_heartbeat`。
  - 计划/版本：`interval_ms`、`check_due`、`compare_versions`、`is_newer_version`（数字段比较，缺尾补 0，`v` 前缀/trim，非数字字典序安全回退，超大段溢出回退）、`version_line(version)`（`Tidebar 0.1.0`）。
- `tools/verify-update-aux.py`（新，487 行）：在 `tempfile.mkdtemp()` 里生成临时 probe main 并编译 `win/update_aux.cpp`（clang++/g++，MSVC 回退，纯 `kernel32`），对假文件实测，绝不碰 `dist/tidebar.exe`；日志写 `%TEMP%\tidebar-verify-update-aux.log`（不落仓库）。

### 验证结果（无 GUI、未运行 `tidebar.exe`、无真实 exe 换名/启动）

- `blood check` → `ok: check`
- `blood test -k update_flow` → **20/20 passed**
- `python tools/verify-update-aux.py` → **PASS 46/46**：
  - NIST 三向量（空、`abc`、56 字节）与硬编码期望值 + `hashlib.sha256` 逐字节一致；200003 字节多分块；中文/空格路径 + UTF-8/二进制负载一致；缺失文件 -1；cap<65/null 参数 -1
  - 生命周期：无 `.new` swap=0 原文件不变；`copy_new→stage_ready→swap→rollback` 恢复 OLD 且 `.old/.bad` 消失；`copy_new→swap→commit` 删 `.old`、保留 NEW；重复 commit/rollback=0；过期 `.new`/`.old` 被替换
  - 失败原子：仅 `app.exe` 时 swap=0 字节完好；空/缺失源 copy_new=0 不产生 `.new`
  - 中文 + 空格目录全链路通过；`.old/.new/.old.exe/.new.exe` 后缀守卫全部拒绝（0）；空路径全部 0
  - `launch_detached` 仅空/不存在路径 → 0（从未对真实 exe 调用）
- `clang++ -std=c++20 -O2 -Wall -Wextra -fsyntax-only win/update_aux.cpp` 无告警；MSVC `cl /std:c++20 /O2 /EHsc /utf-8 /c` 编译通过
- 仓库外临时副本（基线 `d3f1221` 拷贝）：加 `"win/update_aux.cpp"` 到 `package.blood`、`main()` 加 `provide { tidebar.bridge_upd.Native }`、`run_app` needs 加 `tidebar.bridge_upd.Native`，并用 scratch-only helper 可达地调用全部 7 个 `tb_up_*` + `update_flow` → `blood check` **ok**、`blood build` → **`ok: built tidebar.main.main -> main.exe`**（未运行 exe）。临时副本已清理。

### 契约要点 / 待办（给 integrator）

- [ ] `package.blood` `c_sources` 加 `"win/update_aux.cpp"`（**无需新 lib**，纯 `kernel32`，不引入 `bcrypt`）。
- [ ] `main()` 合并加 `provide { tidebar.bridge_upd.Native }`（契约含完整替换 `main()` 文本；与 S1b `bridge_tin`、S5 `bridge_na` 等嵌套合并，顺序无关）；`run_app` `needs` 加 `tidebar.bridge_upd.Native`。
- [ ] **命名统一**：B4 `tools/package_release.py` 用 `<stem>.new.exe`/`<stem>.old.exe`，S1c 原生原语按任务用 `<exe>.new`/`<exe>.old`（`dist/tidebar.exe.new` / `.old`，PRD 的 `.bak` 对应 `.old`）。接线前需二选一统一（契约 §6.4 给了把 B4 `new_exe_path`/`old_exe_path` 改为后缀式的 2 行建议补丁；S1c 未改该文件）。
- [ ] 后续真正自更新仍需实现（本轮**未做**、不假装已全开）：网络下载层（F-03 联网默认关 + 用户同意 + 隐私说明）、设置页手动「检查更新（默认关闭）」入口与更新确认 UI、`--version`/`--apply-update`/`--handover` 守护重启流程与健康标记（单实例释放、退出码/首帧健康标记、`.old` 残留下次启动兜底）。契约 §6 已给出完整流程设计，§7 给了合入后验证清单。

### 诚实边界

- 未运行 `tidebar.exe`/GUI；所有文件操作在 `tempfile.mkdtemp()` 假文件上；`dist/tidebar.exe` 从未被触碰/启动/换名。
- `swap` 第二步失败自动恢复路径已实现（rename 恢复 + Copy 兜底），但未做失败注入实测；前置失败（缺 `.new`、空 `.new` 等）已实测且原 exe 字节不变。
- `.bad` 删除为 best-effort（被占用时 rollback 仍返回 1 并保留 `.bad`）；路径未加 `\\?\` 长路径前缀。
- `compare_versions` 非数字版本走字典序回退（`1.0.0-beta` 视为 > `1.0.0`，非 semver 语义；正式版本号为纯数字点分）。
- 无 Authenticode 签名；信任链为 PRD §6 `sha256_gh`（manifest `unsigned: true` 必保留）。
