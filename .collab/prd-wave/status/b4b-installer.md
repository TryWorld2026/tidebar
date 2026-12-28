# B4b status — A-10 安装器 / 卸载器（卸载前恢复确认 + Uninstall 注册表）+ 自启 / 开始菜单快捷方式

状态：**实现、纯 Python 沙箱测试与真实后端安全探针完成**（2026-12-29）；未执行真实模式安装/卸载。
分支：`TryWorld2026/b4-soak-release`（`git merge main` 快进到 `601902c`，本任务提交 `05e7c46` + `afce0be`）。
契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-B4B-INSTALLER.md`

## 交付文件（仅这 2 个新文件；未改 src / win / package.blood / docs / README / package_release.py）
- `tools/install_tidebar.py` — A-10 纯 Python（stdlib）安装/卸载 CLI：
  - `--install`：复制 `tidebar.exe` + `LICENSE` + `THIRD-PARTY-NOTICES.md` + `installer.py` 到 `%LOCALAPPDATA%\Programs\Tidebar\`（沙箱 `<root>/Programs/Tidebar`）；真实模式 PowerShell `WScript.Shell` 生成 `Tidebar.lnk`（沙箱写 JSON 占位 + `backend.write_shortcut(ShortcutSpec)` 可 mock）；写 `HKCU\...\Uninstall\Tidebar`（`DisplayName=Tidebar`, `DisplayVersion`, `Publisher="Tidebar contributors (MIT)"`, `InstallLocation`, `DisplayIcon=<exe>,0`, `UninstallString="<exe>" --uninstall`, `QuietUninstallString="<exe>" --uninstall --quiet`, `NoModify=1`, `NoRepair=1`, `EstimatedSize`；不写 `SystemComponent`）；`--autostart` 写 `HKCU\...\Run\Tidebar = "<exe>" --minimized`（与 `win/survival.cpp` 一致）；幂等；stdout 输出摘要 JSON。
  - `--uninstall`：**先恢复**（真实 `installed_exe --restore` 8s + `Shell_TrayWnd` 可见性复核；沙箱可注入 `restore_hook`）→ 失败无 `--force` 退出 2 且零删除 → 仅关闭安装目录 exe 路径的进程（`WM_CLOSE` → 匹配 PID 终止；沙箱 `close_hook`）→ 删 Run 值/快捷方式/已知文件 → 最后删 Uninstall 键（文件删除失败时保留重试项）→ 默认保留用户数据，`--purge-data` 才删（roaming+local）。
  - `--restore-only`、`--dry-run`、`--root` 沙箱、真实模式修改动作必须 `--yes`（缺失退出 3）。
- `tools/test_installer.py` — 62 项检查，全部 `tempfile.mkdtemp()` + `SandboxBackend`/`--root`，零真实副作用。

## 验证记录
- `python -m py_compile tools/install_tidebar.py tools/test_installer.py` → OK
- `python tools/test_installer.py` → **`SUMMARY 62/62 checks passed`**，退出码 0
  - 覆盖：首次安装文件/快捷方式参数/Uninstall JSON 键/无 SystemComponent；重复安装幂等；`--autostart` 写 Run 且卸载清除；带空格路径引号；坏版本（显式 & 坏 package.blood）拒绝零写入；卸载顺序 `restore → close → remove`（hooks + events 双重）；restore 失败中止（退出 2，文件/键/快捷方式仍在）与 `--force` 继续；`--restore-only` 成功/失败；默认保留用户数据 / `--purge-data` / `--keep-user-data`；第二次卸载幂等；卸载 `--dry-run` 零副作用；被锁 exe 保留 Uninstall 键；release zip 来源；CLI `--root` 端到端；真实模式 `--help`/非法参数/缺 `--yes` 退出码校验。
- 真实后端安全探针（均在临时目录/只读，临时产物已删除）：
  - `RealBackend.write_shortcut` 在临时目录生成真实 COM `.lnk`（1078 字节），PowerShell 读回 `TargetPath/Arguments/IconLocation/WorkingDirectory` 正确（含空格路径）。
  - `find_pids_by_image_path(sys.executable)` 命中同路径进程且排除自身；`close_instances(<不存在 exe>)` → `ok=True`；`get_reg_value` 不存在测试子键 → `None`；`native_taskbar_visible()` → `True`。
- **未执行**：真实模式安装/卸载（任务要求；留给 lead 在 Hub 接线 `--restore` 后执行）。

## 关键决策 / 对接
- 注册表与 `win/survival.cpp` 完全同名同格式：Run 值 `Tidebar` = `"<exe>" --minimized`；Uninstall 子键 `...\Uninstall\Tidebar`，并在其现有值上补 `Publisher`、`QuietUninstallString`；不写 `SystemComponent`（B6 `tb_uninst_*` 可见，S3 卸载匹配器可按 `Tidebar` 强匹配）。
- `UninstallString` 用 `"<exe>" --uninstall`（与 survival.cpp 一致）；安装器同时复制自身为 `<install_dir>\installer.py`；契约 §6 给出 Hub 在 `main.blood` 顶部转发 `--uninstall` 到 `installer.py --uninstall --yes` 的建议代码与 `tb_surv_run_installer_script` / `tb_surv_restore_native` 草图。当前 `main.blood` 尚未接 `survival.parse_args`；恢复钩子未接线时真实卸载会因 `--restore` 未就绪而**安全中止（退出 2，零删除）**。
- 卸载顺序：先恢复 → 关进程 → 删 Run/快捷方式/文件 → **最后**删 Uninstall 键（文件删不掉则保留重试入口）。沙箱事件顺序与测试断言一致。
- 沙箱：`registry-sim.json` 键为完整 `HKCU\...` 路径；快捷方式写 JSON 占位；用户数据映射到 `<root>/AppData/Roaming|Local/Tidebar`；restore/close 可注入。
- 额外安全网：真实 `--restore` 返回 0 后仍检查 `Shell_TrayWnd` 可见性（存在但隐藏则最多轮询 2.5s 再判失败），呼应 PRD「卸载后确认 Shell_TrayWnd 可见」。

## 已知限制 / 待办（lead / Hub）
1. 真实卸载前需 Hub 在 `main.blood` 接线 `--restore`（及可选 `--uninstall` 委托）；接线前请先跑 `--restore-only --yes` 验证恢复返回 0 且任务栏可见，不要直接 `--force`。
2. 真实快捷方式依赖 PowerShell 5.1（Win11 自带），已用临时目录探针验证可用。
3. `--purge-data` 同时删除 `%APPDATA%\Tidebar`（实际 settings/recovery）与 `%LOCALAPPDATA%\Tidebar`（PRD 文案路径）。
4. 重复安装未带 `--autostart` 时不删除既有 Run 值（保留用户选择）；卸载总会删。
