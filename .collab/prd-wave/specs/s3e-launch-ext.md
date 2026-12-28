这是你（S3 系列 worker）的后续小任务（同一工作树 `C:/Users/18225/orca/workspaces/Tidebar/s3-shortcuts`）。你的 S3d 已合入 main。先 `git status` 确认干净，`git merge main` 对齐最新 main（快进/干净合并）。

# S3e：把 X-06 契约里的 launcher 扩展 `tb_launch_open_as`/`open_new`/`reveal` 正式落地为独立新 TU（`win/launch_ext.cpp`）并修复 UTF-8 删除助手的纯函数支持
状态文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/status/s3e-launch-ext.md`
契约文件（更新你自己的契约 + 新契约）：更新主工作树 `E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-X06-SEARCH-KEYS.md` **顶部插入「⚠️ S3e 更新：launcher 扩展已正式交付」节**（让 integrator 只需 `package.blood` 加 `win/launch_ext.cpp`、`main()` `provide` 合并加你的新 bridge service、`run_app` `needs` 加即可，**不要**再让 integrator 手抄 C++；同时写清 `drop_last_cp_local` 在 `search_keys` 里是 pub 还是 priv——若是 priv，在 `search_keys.blood` 或新模块提供 `pub fn safe_drop_cp(s: str) -> str` 供 integrator 替换 `panel_start.drop_last_cp` 和剪贴板 `drop_last_cp` 的中文 trap 隐患！给出精确替换调用点列表：grep 仓库里 `drop_last_cp` 的全部调用位置（`src/main.blood` 中 start 面板与剪贴板面板 backspace 分支）写进契约！）

## 你的文件（只允许这些）
- 新建 `win/launch_ext.cpp`（独立 C++20 TU，自包含 Win32 头，不 include `native.h`，把你干跑副本里验证过 `blood build` 的三个导出实现原样放进去）
- 新建 `src/launch_ext_bridge.blood`（按你契约 §2.5 的 bridge 服务名与函数签名声明，保持一致）
- 修改 `src/search_keys.blood`（仅在需要时加一个 `pub fn safe_drop_cp(s: str) -> str` 包装暴露安全的 UTF-8 尾字符删除；保持已交付的 `drop_last_cp_local` 等不变）
- 新建 `tools/probe_launch_ext.py`（编译链接与**安全失败分支**探针测试）
共享：更新后的 `CONTRACT-X06-SEARCH-KEYS.md` 和 `status/s3e-launch-ext.md`（绝对路径写主工作树共享目录）。

## 安全测试要求（绝不真打开程序/文件夹/弹 UAC！）
- `probe_launch_ext.py` 编译 `win/launch_ext.cpp` 为独立探针 exe（链接 `shell32 ole32 user32`，验证链接符号与 `package.blood` 库匹配），只运行探针 `--selftest` 模式：
  - 测试 `tb_launch_open_as`（或 `open_new`/`reveal` 里你的实际函数名）传入**不存在的伪造路径** `L"Z:\\__no_such_dir__\\nope_missing_9999.exe"` 时返回 0/失败码、**不会弹错误对话框卡死**（若 `ShellExecuteExW` 对不存在文件会弹系统错误框——**在 C++ 实现里先用 `GetFileAttributesW` 检查文件是否存在，不存在直接返回 0 不调用 ShellExecute，从根本上杜绝弹窗与误执行！**）；
  - 测试空字符串路径返回 0 安全；
  - 断言三个导出符号都存在可链接（通过直接调用它们的空/不存在分支覆盖链接），探针 exit 0，无窗口弹出。
- **绝不传真实存在程序路径**给 `open_as`（避免弹 UAC！）——只传不存在路径与空串测试失败安全返回，链接与代码路径已由编译+调用验证。

## 契约与验证
- 在契约顶部写清：①`package.blood` `c_sources` 加 `"win/launch_ext.cpp"`（libs 无需新增说明）；②`main()` `provide` **合并**加入新 service 的说明（强调不要覆盖 Pass 1 已加的 `bridge_na`/`bridge_clip_paste`/`bridge_power`）；③`SK_RUN_ADMIN`、`SK_RUN_NEW_INSTANCE`、`SK_OPEN_LOCATION` 三个动作调用新桥的真实函数名与成功/失败处理（失败回退普通 `sm_activate` 或提示）；④中文退格安全修复：把 `src/main.blood` 里所有 `tidebar.panel_start.drop_last_cp` 调用替换为 `tidebar.search_keys.safe_drop_cp`（在 `search_keys.blood` 导出这个 pub 函数并在测试里加 3 条中文/Emoji/ASCII 测试！注意 `search_keys` 是 pub 模块 main 可引用）。
- 验证：`blood check` ok、`blood test -k search_keys` 全绿、`python tools/probe_launch_ext.py` PASS。commit 你的文件，worker_done 简明回报。目标 25 分钟。
