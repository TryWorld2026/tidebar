你是 Tidebar PRD 冲刺的并行子工作树 worker（续作任务，沿用你当前工作树）。**Integration Pass 1 integrator 正在独占运行 Tidebar GUI 测试 —— 你绝对禁止运行 `tidebar.exe`、禁止 GUI verify、禁止 `taskkill`、禁止模拟鼠标/键盘！** 验证用 `blood check`、`blood test -k <你的模块>`（优先 -k）以及你自己的独立探针 exe（只在临时目录操作、不碰真实程序与用户设置）。
先在工作树 `git status` 确认干净后 `git merge main` 对齐最新 main。只改/新建分配给你的文件；绝不 push/merge main。共享契约/status 写主工作树绝对路径 `E:/CodingXM/Tidebar/.collab/prd-wave/...`。Blood：`let` 可重赋值、无 `let mut`、`mut` 参数、无分号、`while`、顶层 `test`；含 `str` 的 struct 不加 `@derive(Copy)`。

# S1c：PRD `X-11` ④ / M7 自更新原生安全原语（SHA-256、原子替换、`.old` 回滚、`--version`/健康检查原语）
状态文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/status/s1c-update-aux.md`
契约文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-UPDATE-AUX.md`

## 你的文件（全部新建；不改任何现有文件）
- `win/update_aux.cpp`（独立 C++20 TU，纯 C ABI `tb_up_*`；SHA-256 用 Windows CNG `BCrypt*`（`bcrypt` 库）或**纯 C++ 手写 SHA-256 60 行标准算法**（推荐手写纯 C++ SHA-256：不用加 `bcrypt.lib` 到 `package.blood`，零新库、无任何导入负担，标准 FIPS 180-2 常数测试向量验证正确性！））
- `src/update_aux_bridge.blood`（namespace `tidebar.bridge_upd`，声明 `Native` 服务）
- 新建 `src/update_flow.blood`（namespace `tidebar.update_flow`：纯更新状态机：检查→下载中→待校验→已就绪→交接→观察心跳→提交/回滚，防并发重复、超时阈值、版本号比较，≥ 14 条测试；纯模块零 bridge）
- 新建 `tools/verify-update-aux.py`（独立探针，**只在 `tempfile.mkdtemp()` 临时目录的假文件上操作**，绝不碰 `dist/tidebar.exe`！）
共享：`CONTRACT-UPDATE-AUX.md`、`status/s1c-update-aux.md`。

## 先读
- `docs/PRD.md` 的 M7 自更新门禁（「模拟坏签名更新包拒绝替换、模拟新版启动崩溃 30s 内自动回滚」）与 Smooth `DESIGN.md` Updating 行为（下载写 `.new.exe` → 校验 SHA-256 → 运行中 exe 改名 `.old.exe`、`.new` 换正式名 → 观察健康心跳 20–30s，异常改回名重启旧版；成功删 `.old`；任何一步失败恢复旧文件——行为思想自研实现）；
- 你的 `tools/package_release.py`（B4 已写 release manifest 的 sha256/size/version 格式，保持字段一致方便整套闭环！读 `tools/package_release.py` 里 `release-manifest.json` 字段名）。

## 交付 A：`win/update_aux.cpp`
1. **纯 C++ SHA-256**（标准公开算法实现，自己写 `sha256_bytes`/`sha256_file`；验证 NIST 标准向量：`""` → `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`、`"abc"` → `ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad`、56 字节 `"abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq"` → `248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1` 硬编码进探针断言逐字节一致！）：
   - 导出 `int32_t tb_up_sha256_file(uint64_t path_addr, uint64_t path_len, uint8_t* out_hex, size_t cap)`：计算文件 SHA-256 写 64 个小写 hex 字符 + NUL，成功返回 64，文件打不开返回 -1（参数校验防崩溃）。文件读取用 `CreateFileW`/`ReadFile` 分块读（支持大 exe）或一次性读进 vector（exe ~几 MB 一次读入内存最简单）。
2. **原子换名交接与回滚（全部基于显式传入的 exe 路径前缀操作，函数内加保护：目标文件名必须非空且不以 `.old`/`.new` 结尾防套娃）**：
   - `int32_t tb_up_stage_ready(uint64_t exe_addr, uint64_t exe_len)`：检查 `<exe>.new`（若命名规则为 `<exe>.new.exe` 与 B4 `package_release` 约定统一——直接采用 `<exe_path> + ".new"` 作为 staging 路径、`<exe_path> + ".old"` 作为备份路径，简单一致并在契约写明：`dist/tidebar.exe.new` / `dist/tidebar.exe.old`）存在且非空 → 返回 1，否则 0；
   - `int32_t tb_up_swap(uint64_t exe_addr, uint64_t exe_len)`：把 `<exe>` 改名到 `<exe>.old`（用 `MoveFileExW` 覆盖旧 `.old`：`MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH`），再把 `<exe>.new` 改名到 `<exe>`；**若第二步失败（新文件改名失败）立即把 `.old` 改回 `<exe>` 恢复原名**（回滚原子性！），返回 1 成功、0 失败（失败时保证原 `<exe>` 仍存在且内容未变！）；
   - `int32_t tb_up_rollback(uint64_t exe_addr, uint64_t exe_len)`：若 `<exe>.old` 存在：删除（或先移到 `.bad`）当前 `<exe>` 并把 `<exe>.old` 改名回 `<exe>`，成功返回 1，无 `.old` 返回 0；
   - `int32_t tb_up_commit(uint64_t exe_addr, uint64_t exe_len)`：新版本确认健康后删除 `<exe>.old` 返回 1；
   - `int32_t tb_up_copy_new(uint64_t src_addr, uint64_t src_len, uint64_t exe_addr, uint64_t exe_len)`：把下载的源文件复制为 `<exe>.new`（`CopyFileW` 不覆盖/覆盖均可显式 `TRUE/FALSE` 写清），成功 1。
   - 写路径用 `WideCharToMultiByte`/`MultiByteToWideChar(CP_UTF8)` 转换 UTF-8 参数（支持中文目录）。无 C++ 抛异常跨 C 边界（函数体包 `try { ... } catch (...) { return 0; }`）。
3. 另导出 `int32_t tb_up_launch_detached(uint64_t exe_addr, uint64_t exe_len)`（`CreateProcessW` 独立启动指定 exe 不等待，用于回滚后拉起旧版或更新后重启；**探针测试绝不调用它启动真实 exe**——只测试空路径/不存在路径返回 0 的安全失败分支！）。

## 交付 B：探针 `tools/verify-update-aux.py`（临时目录假文件实测，安全）
编译 `win/update_aux.cpp` 链接成探针 exe（纯 `kernel32`，无新库），在 Python `tempfile.mkdtemp()` 临时目录里：
1. SHA-256 测试：空文件、`abc` 文件、含中文内容的二进制文件的 SHA-256 与 Python `hashlib.sha256` 计算结果**完全一致**！不存在文件返回 -1。
2. 交接与回滚文件测试：假 `app.exe`（内容 `"OLD_VERSION"`）+ 假 `app.exe.new`（内容 `"NEW_VERSION"`）：
   - `swap` 成功 → `app.exe` 内容为 NEW、`app.exe.old` 内容为 OLD；
   - 模拟新版启动崩溃 → `rollback` → `app.exe` 内容恢复为 `"OLD_VERSION"`、`.old` 已不存在（或已改名移走，断言原 exe 内容恢复为准）；
   - 再造一组正常更新：`swap` 成功 → 健康确认 `commit` → `.old` 被清理删除且 `app.exe` 为 NEW；
   - **失败原子恢复测试**：只有 `app.exe`（无 `.new`）时调用 `swap` → 返回失败且原 `app.exe` 内容仍完好是 `"OLD_VERSION"`；
   - 路径含中文与空格目录重复上述 `swap`/`rollback` 测试全通过。
全部断言 PASS 后清理临时目录。

## 交付 C：`src/update_flow.blood`（纯状态机 + 测试）
`UpdateState`：`idle / checking / downloading / staged / handover / observing / failed` 阶段常量，`UpdateCfg { interval_h: i32, observe_ms: i64 }`（默认 6 小时检查间隔、观察 30s，默认**自动下载关闭只手动/检查提示不自动替换**，PRD「绝不自动静默安装重启外壳」安全原则！写注释说明）；纯函数 `can_transition(from, to) -> bool`、`is_newer_version(cur: str, cand: str) -> bool`（点分数字版本比较 `0.2.0` > `0.1.9`、`1.0.0` == `1.0`，非法段回退字符串字典序安全处理，测试边界）、`observe_deadline_reached(elapsed_ms, cfg) -> bool`、`should_auto_restart(cfg, user_approved) -> bool`（**只有 `user_approved == true` 且下载校验过才返回 true，绝不未经用户同意自动重启**）。≥ 14 条测试。

## 契约（给 integrator / 后续自更新功能接入）
写清：①`package.blood` `c_sources` 加 `win/update_aux.cpp`（无需新 lib 纯 kernel32）；②`main()` `provide` **合并**加 `tidebar.bridge_upd.Native` 与 `run_app` `needs`；③如何在后续实现真正 `--handover` 守护重启流程（说明当前已具备哪些安全原语，以及完整自更新还需下载网络层（PRD F-03 联网默认关）与用户确认界面，故本轮主程序默认仅提供原语与设置页手动「检查更新（联网默认关）」入口说明，不假装自动更新已全开）。在仓库外临时副本把 bridge 与一个测试 Blood 调用片段跑 `blood check` 验证。commit 你的新文件，worker_done 简明回报。目标 30 分钟。
