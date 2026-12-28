这是你（B4 长稳/发布打包 worker）的后续任务（同一工作树 `C:/Users/18225/orca/workspaces/Tidebar/b4-soak-release`）。你的 B4 已提交（`2bd4ebb`）并被 lead 合并进 main。先 `git status` 确认干净，执行 `git merge main` 把最新 main（含你的 B4）合并进你当前分支（干净合并后在其上继续写代码；不要用 `--hard` 丢提交）。

# 后续任务 B4b：A-10 安装器、卸载器（卸载前恢复确认 + 标准 Uninstall 注册表）与自启/开始菜单快捷方式
状态文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/status/b4b-installer.md`（绝对路径写主工作树共享目录）
契约文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-B4B-INSTALLER.md`

## 你的文件（只允许这些）
- 新建 `tools/install_tidebar.py`
- 新建 `tools/test_installer.py`（纯 Python 测试，**全部在临时目录 + `--dry-run`/mock 环境执行，绝不写真实注册表、绝不碰真实开始菜单、绝不运行安装后的程序**！）
- 修改 `docs/SMOOTH-PARITY.md`? **不要改 docs 公共文件**——如需安装说明写在契约和 `tools/install_tidebar.py --help` 里。
不改 `tools/package_release.py`（或只读调用它已生成的 zip/exe 路径）。

## 先读（只读）
- `docs/PRD.md` 的 `A-10`、`X-11`、`A-03` 行（自启与卸载注册表读写、安装包/卸载程序、卸载前恢复确认；PRD M2 门禁要求卸载前恢复任务栏、还原自启、卸载清理）。同时读 `src/survival.blood` 与 `win/survival.cpp` 看项目现有的注册表自启键名/路径约定（HKCU Run 项叫什么、`settings.blood` 的自启值叫什么，保持一致），以及 `tools/package_release.py` 里 zip 内的 exe 名。

## 交付 A：`tools/install_tidebar.py`（完整可用 CLI + 完全可测的 `--root`/`--dry-run` 隔离）
设计为纯 Python（只用 stdlib），所有文件与注册表操作通过可替换的 `Backend` 类或 `--root <临时目录>` 沙箱映射执行——**默认绝不带 `--root` 时若误触危险动作也加显式确认门 `--yes`**：
1. **安装 `--install`**：
   - 输入来源：优先取 `--src <tidebar.exe 路径>`（默认仓库 `dist/tidebar.exe` 或指定 release zip 解压出的 `Tidebar.exe`；不执行任何二进制）；
   - 安装目录（真实默认 `%LOCALAPPDATA%\Programs\Tidebar\`，沙箱模式映射到 `<root>/Programs/Tidebar/`）：复制 exe + `LICENSE` + `THIRD-PARTY-NOTICES.md`（后两个从仓库根读取）；
   - 创建**开始菜单快捷方式**：`Tidebar.lnk`（真实模式用 PowerShell `WScript.Shell.CreateShortcut` 生成；沙箱/测试模式写等价的 `.lnk` 占位描述文件记录 TargetPath/Arguments 便于断言，提供 `backend.write_shortcut(...)` 接口让测试 mock 断言调用参数——测试断言传给快捷方式的数据含正确 exe 路径与图标位置，不要求测试里真的生成 COM `.lnk` 二进制，但 `--root` 非沙箱真实安装路径在 Windows 上要能写出可用的 `.lnk`）；
   - 写**标准 Windows Uninstall 注册表项**（真实模式 `winreg`；沙箱模式写入 `<root>/registry-sim.json` 模拟键值，测试直接读这个 JSON 断言）：路径 `HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\Tidebar`，值包含：
     `DisplayName="Tidebar"`, `DisplayVersion=<版本>`, `Publisher="Tidebar contributors (MIT)"`, `DisplayIcon=<exe 路径>,0`, `UninstallString="<python/installer 或 exe 路径> --uninstall"`（设计成 **exe 自身支持 `--uninstall` 或直接指向 `install_tidebar.py`? 发布包只有一个 exe 时，最佳方案是安装器把自身脚本也复制为 `uninstall.py` 或写入一个小 exe 包装；为了让未打包 Python 的用户也能用，推荐默认把 `install_tidebar.py` 一并复制到安装目录 `installer.py`，`UninstallString` 指向 `"<pythonw.exe 或 py> ..."`？简洁方案：`UninstallString` 写成 `"<exe 路径>" --uninstall` 并给主程序建议支持 `--uninstall` 委托调用安装目录的 `installer.py --uninstall --yes`；同时提供 `QuietUninstallString`；在契约注明 Hub 可在 `main.blood` 把 `--uninstall` 转发调用 `installer.py`，并在 README 契约写清）**。
     **标准 Uninstall 键的意义**：写入后 Windows 设置「安装的应用」能看到 Tidebar，B6 的 `tb_uninst_*` 枚举也能枚举到（`DisplayName=Tidebar`、`UninstallString` 匹配，`SystemComponent` 不写默认 0），S3 卸载匹配器可测试匹配 `Tidebar` 命中真实注册表项！
   - 可选自启：`--autostart`（写 `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` 的 `Tidebar` 值，沙箱模式进 `registry-sim.json`）；默认不加自启（与 PRD 自启开关由用户选择一致）。
   - 幂等：重复安装覆盖 exe 与快捷方式、不重复写多个卸载键；输出安装摘要 JSON（`installed, dir, uninstall_key, start_menu_lnk, version`）。
2. **卸载 `--uninstall`**：
   - **卸载前恢复任务栏（安全铁律）**：先执行恢复钩子（真实模式调用已安装 exe 的 `--restore` 若存在，带 `timeout=8s` 且不弹窗；沙箱模式调用可注入的 mock restore 函数并断言被调用）。如果恢复失败：在**未加 `--force`** 时**中止卸载**并返回非 0 错误码（PRD「卸载前恢复确认」）——测试必须覆盖「恢复失败中止卸载」与「`--force` 强制继续」两个分支。
   - 结束正在运行的已安装实例（仅对安装目录下的 exe 路径发 `WM_CLOSE`/终止匹配 PID；沙箱模式用 mock 记录器，测试断言关闭调用发生在删除文件之前）。
   - 删除 HKCU Run 自启值（若存在）、删除 Uninstall 注册表键、删除开始菜单快捷方式、删除安装目录文件（`--keep-user-data` 默认保留 `%APPDATA%\Tidebar` 用户配置，明确写日志不删用户配置！除非显式 `--purge-data`）。
   - 输出卸载结果 JSON。
3. **CLI 防呆**：任何修改性动作在未提供 `--root`（沙箱）时都需要 `--yes`（真实使用要显式确认）；`--restore-only` 只执行恢复检查。`--help` 清晰。

## 交付 B：`tools/test_installer.py`（≥ 20 个断言，全部在 `tempfile.mkdtemp()` 沙箱运行，秒级、零外部副作用）
测试用例至少覆盖：首次安装产生文件/快捷方式记录/Uninstall JSON 键；重复安装幂等；`DisplayName/DisplayVersion/UninstallString/DisplayIcon` 符合 Windows Uninstall 惯例；带空格路径正确加引号；`--autostart` 写入 Run 键且卸载清除；卸载先调 restore（记录调用顺序 restore → close → remove files）；restore 失败无 `--force` 中止且文件仍在；restore 失败加 `--force` 卸载完成；默认保留用户配置目录、`--purge-data` 才清；从开始菜单卸载记录删除；坏版本号路径处理；在真实模式下（**只测试 `--help` / 非法参数退出码**，不执行真实安装）参数校验。

## 验证与交付
- `python tools/test_installer.py` 全绿（exit 0），`python -m py_compile tools/install_tidebar.py`。
- 写 `CONTRACT-B4B-INSTALLER.md`：真实安装/卸载命令示例（供用户或 lead 使用，**你自己不要在真实模式执行安装/卸载**！）、Uninstall 键名/值与 B6 `tb_uninst_*` 枚举及 S3 `shortcuts` 卸载匹配器的对接说明、`--uninstall` 主程序委托建议代码片段。commit 你的两个新 `.py` 文件，worker_done 简明回报。目标 30 分钟。
