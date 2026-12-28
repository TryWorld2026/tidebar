这是你（S3 词义快捷 worker）的后续小任务（同一工作树 `C:/Users/18225/orca/workspaces/Tidebar/s3-shortcuts`）。你的 S3 已合入 main。先 `git status` 确认干净，执行 `git merge main` 对齐最新 main（干净合并到含你 S3 的最新 main）。

# S3b：把电源 C++ 原生层 `win/power.cpp` + `src/power_bridge.blood` 正式落地并做安全链接自检 + 卸载匹配桥接助手
状态文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/status/s3b-power-cpp.md`
契约文件（更新你自己的契约）：在 `E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-S3-SHORTCUTS.md` **顶部插入一节「⚠️ S3b 更新：power.cpp/power_bridge 已直接交付，契约接线以本节为准」**（写清楚 integrator 现在**只需要** `package.blood` 加 `win/power.cpp`、`main()` `provide` 加 `tidebar.bridge_power.Native`、`run_app` `needs` 加同名——**不要再让 integrator 手工抄写 C++ 代码**；把 `win/power.cpp` 实际最终导出签名列表列全，其余原契约里的 `main.blood` 补丁如与 `power_bridge.blood` 实际函数名一致就写「保持不变」，不一致就给出修正后的精确片段，并照旧在仓库外临时副本跑 `blood check` 预演通过！）。

## 你的文件（只允许这些）
- 新建 `win/power.cpp`（按你自己在 `CONTRACT-S3-SHORTCUTS.md` 里写的 C++ 设计落地为正式文件，纯 C ABI `tb_pw_*`；不 include `native.h` 避免跨 TU 符号冲突）
- 新建 `src/power_bridge.blood`（namespace `tidebar.bridge_power`，`extern service Native`）
- 新建 `tools/probe_power.py`（编译并运行**安全自检**）
禁止改 `main.blood`、`package.blood`、`comp_host.cpp`、`shortcuts.blood`（除发现 bug 才改，改后跑测试）等现有文件。

## 安全铁律（违反会造成严重事故）
1. `win/power.cpp` 里锁屏/睡眠/重启/关机导出函数**绝不在自检探针里被调用**。探针自检模式 `--selftest` **只做**：验证 DLL 符号链接成功、调只读函数（例如 `tb_pw_battery_pct` 若你实现了只读电池查询，返回 >= -1 合理值）并 `return 0`，**绝不调用锁屏/睡眠/关机/重启任何导出**。
2. 如果你实现了 `tb_pw_power(kind)`（执行锁屏/睡眠/重启/关机的原生调用）：要求 `kind` 越界直接返回 `0`（边界安全），且导出 `tb_pw_supported(kind)` 只读查询能力不执行动作。测试只调用 `tb_pw_supported(...)` 和 `tb_pw_power(9999)`（非法 kind 必须安全返回 0 且不执行任何动作）。

## 交付与验证
1. 按你原契约把 `win/power.cpp` 与 `src/power_bridge.blood` 写到仓库对应位置（与原契约里的命名空间/服务名/函数名保持一致，这样原 `main.blood` 补丁改动最小；若你修正了函数名就在契约顶部显著列出新表）。确认 `ShellExecuteW`/`ExitWindowsEx`/`SetSuspendState`/`LockWorkStation` 用到的库 `user32`/`shell32`/`powrprof` 在 `package.blood` `libs` 中已有（已有 `powrprof`）。
2. `python tools/probe_power.py`：用 clang++ 或 MSVC 编译 `win/power.cpp` + 内嵌 `--selftest` main 链接成临时 exe → 运行 `--selftest` 断言 exit 0 且打印 `power_link_ok` → 再跑非法 kind 安全探针 `tb_pw_power(9999) == 0`（再次强调：**只测 9999 非法值，绝不在测试里传 1..5**！）。
3. 卸载联调纯 helper（可选加在 `shortcuts.blood` 里不破坏旧测试，或在契约给出 10 行 Blood 适配函数片段）：integrator 会把 B6 的 `win/uninstall.cpp` 枚举结果（`name/version/uninstall_cmd/icon` 列表）喂给你的卸载匹配器——在契约顶部写明输入结构映射片段（如果你的 `InstalledApp` 字段名与 B6 输出有差异，给出纯转换函数完整代码片段）。
4. `blood check` ok、`blood test -k shortcuts` 全绿（不必跑全量，留给集成）；在仓库外临时副本应用「更新后的契约全套 main.blood/package.blood/comp_host 补丁 + 新增 `win/power.cpp`」跑一次 `blood build`? 临时副本 `blood build` 可以（不启动 exe！构建只编译链接），若临时副本 `blood build` 链接成功（证明 `power.cpp` 符号全部在 `package.blood` libs 内可链！），那 integrator 合并时几乎零风险！把临时目录放 `D:/18225/Temp/s3b-dry/`，验证完报告链接结果，不要 commit 临时目录。
5. commit 你在仓库里的新文件与 `shortcuts.blood`（若改了），worker_done 简明回报（commit、探针与链接自检结果）。目标 25 分钟内。
