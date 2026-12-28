# CONTRACT — B4b：A-10 安装器 / 卸载器（卸载前恢复确认 + 标准 Uninstall 注册表）与自启 / 开始菜单快捷方式

> 子工作树：`TryWorld2026/b4-soak-release`（`git merge main` 干净快进到 `601902c`，含 B4；在其上新增本任务）
> 提交：`05e7c46 feat(installer): A-10 per-user installer/uninstaller with restore gate, Uninstall registry & Start Menu shortcut` + `afce0be fix(installer): poll Shell_TrayWnd visibility briefly after --restore before judging restore failure`
> 单写者文件（全部新建，未改 src / win / package.blood / docs / README / package_release.py）：
> `tools/install_tidebar.py`、`tools/test_installer.py`
> 状态文件：`E:/CodingXM/Tidebar/.collab/prd-wave/status/b4b-installer.md`
> 对应 PRD：A-10（安装/卸载/自启）、X-11（恢复确认）、A-03（安全恢复）；B6 `tb_uninst_*` 枚举与 S3 卸载匹配器对接

---

## 0. 交付与验证总览

| 文件 | 作用 | 本工作树验证 |
|---|---|---|
| `tools/install_tidebar.py` | 纯 Python（仅 stdlib）安装/卸载 CLI：`--install` / `--uninstall` / `--restore-only`，支持真实模式（`winreg` + PowerShell `WScript.Shell` .lnk + Win32 进程控制）与 `--root` 沙箱（`registry-sim.json` + 占位快捷方式 + 可注入 restore/close 钩子）；`--dry-run` 只出计划 | `py_compile`；真实后端安全探针（见 §4）；**未在真实模式执行安装/卸载** |
| `tools/test_installer.py` | 纯 Python 测试（**62 项检查**）：全部在 `tempfile.mkdtemp()` + `SandboxBackend`/`--root` 内运行；真实模式只测 `--help` 与缺失 `--yes`/非法参数退出码 | `python tools/test_installer.py` → **62/62 PASS，退出码 0** |

**本 worker 遵守红线**：没有在真实模式执行安装/卸载，没有写真实 HKCU 注册表、没有碰真实开始菜单、没有运行安装后的程序。真实模式捷径仅做了一次"目标为临时目录假 exe、.lnk 写到临时目录并读回"的探针（见 §4）。

---

## 1. CLI 用法

### 1.1 真实模式（修改性动作必须 `--yes`；未提供 `--yes` 返回退出码 3 且零改动）

```powershell
# 安装（默认来源 dist/tidebar.exe，其次 dist/release/Tidebar.exe；也可 --src 指定 exe 或 release zip）
python tools/install_tidebar.py --install --yes
python tools/install_tidebar.py --install --yes --src dist/release/Tidebar-0.1.0-win64.zip --autostart
python tools/install_tidebar.py --install --yes --version 0.2.0

# 卸载（先恢复原生任务栏，失败中止；--force 才强制继续）
python tools/install_tidebar.py --uninstall --yes
python tools/install_tidebar.py --uninstall --yes --force
python tools/install_tidebar.py --uninstall --yes --purge-data        # 同时删用户配置
python tools/install_tidebar.py --uninstall --yes --keep-user-data    # 显式保留（默认行为）

# 只做恢复检查（不删任何东西）
python tools/install_tidebar.py --restore-only --yes

# 预演（真实模式 + --dry-run 不改任何东西，无需 --yes）
python tools/install_tidebar.py --install --dry-run
python tools/install_tidebar.py --uninstall --yes --dry-run
```

### 1.2 沙箱模式（`--root <dir>`，无需 `--yes`，绝不触碰真实注册表/开始菜单/安装目录/用户数据）

```powershell
python tools/install_tidebar.py --install --root C:\temp\tb-sb --src dist\tidebar.exe --version 1.2.3 --autostart
python tools/install_tidebar.py --install --root C:\temp\tb-sb --dry-run
python tools/install_tidebar.py --uninstall --root C:\temp\tb-sb
python tools/install_tidebar.py --restore-only --root C:\temp\tb-sb
```

沙箱映射：
| 真实位置 | `--root R` 下的位置 |
|---|---|
| `%LOCALAPPDATA%\Programs\Tidebar\` | `R\Programs\Tidebar\` |
| `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Tidebar.lnk` | `R\StartMenu\Programs\Tidebar.lnk`（JSON 占位：`TargetPath/Arguments/IconLocation/IconIndex/WorkingDirectory`） |
| `HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\Tidebar` 等 | `R\registry-sim.json`（键为完整 `HKCU\...` 路径，值为 JSON 对象；DWORD 存 int） |
| `%APPDATA%\Tidebar`、`%LOCALAPPDATA%\Tidebar` | `R\AppData\Roaming\Tidebar`、`R\AppData\Local\Tidebar` |
| `<installed exe> --restore` | `SandboxBackend.restore_hook(exe) -> RestoreResult/bool/(ok, detail)`（默认成功 no-op） |
| 关闭/终止已安装实例 | `SandboxBackend.close_hook(exe) -> CloseResult/bool/tuple`（默认成功 no-op） |

### 1.3 参数表

| 参数 | 说明 |
|---|---|
| `--install` / `--uninstall` / `--restore-only` | 三选一（argparse 互斥，缺省退出 2） |
| `--src PATH` | 仅 `--install`。可为 exe、release zip（内含 `Tidebar.exe`/`tidebar.exe` + `LICENSE` + `THIRD-PARTY-NOTICES.md`）或目录；不执行任何来源二进制，zip 用 `zipfile` 解到临时目录并在结束后清理 |
| `--version STR` | 仅 `--install`。`[0-9A-Za-z][0-9A-Za-z._+-]*`（≤64 字符）；缺省解析 `package.blood`，无该文件时 `0.0.0`；非法值直接失败且零写入 |
| `--root DIR` | 沙箱根目录；启用后无需 `--yes` |
| `--yes` | 真实模式下任何修改性动作（install/uninstall/restore-only，非 `--dry-run`）必须显式提供，否则退出 3 |
| `--dry-run` | 只校验输入并输出计划（`dry_run_plan`），不写文件/注册表/快捷方式、不调用 restore/close 钩子 |
| `--autostart` | 仅 `--install`。写 `HKCU\...\Run\Tidebar = "<quoted exe>" --minimized` |
| `--force` | 仅 `--uninstall`。restore 失败仍继续 |
| `--purge-data` | 仅 `--uninstall`。额外删除 `%APPDATA%\Tidebar` 与 `%LOCALAPPDATA%\Tidebar` |
| `--keep-user-data` | 仅 `--uninstall`。显式保留用户数据（默认行为；与 `--purge-data` 互斥） |
| `--quiet` | 抑制 stderr 进度日志；stdout 仍输出 JSON 摘要 |

输出约定：**stdout 仅输出 JSON 摘要**（`json.dumps(..., ensure_ascii=False, indent=2)`），进度/警告写 stderr。退出码：`0` ok；`1` 一般错误/参数校验错误；`2` 卸载因任务栏恢复失败被中止（或 `--restore-only` 恢复失败）；`3` 真实模式缺少 `--yes`。

---

## 2. 安装语义（`--install`）

1. 解析版本与来源（先校验，失败零写入）：`--version` → `package.blood` → `0.0.0`；来源优先级 `--src` → `dist/tidebar.exe` → `dist/release/Tidebar.exe`。
2. 真实安装目录 `%LOCALAPPDATA%\Programs\Tidebar\`（沙箱 `R\Programs\Tidebar\`），写入：
   - `tidebar.exe`（来源 exe 字节拷贝；**不执行**）
   - `LICENSE`、`THIRD-PARTY-NOTICES.md`（zip 来源优先取 zip 内同名文件，否则仓库根）
   - `installer.py`（复制本脚本自身；供 `UninstallString` 委托与后续卸载）
3. 开始菜单快捷方式 `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Tidebar.lnk`（沙箱为 JSON 占位）：
   - `TargetPath = <install_dir>\tidebar.exe`，`Arguments = ""`（普通启动；开机自启才加 `--minimized`），`WorkingDirectory = <install_dir>`，`Description = "Tidebar — calm Windows 11 glass dock"`，`IconLocation = <exe>,0`；
   - 真实模式通过 PowerShell 5.1 `WScript.Shell.CreateShortcut` 生成（路径/参数经环境变量传入，避免注入；脚本临时文件用后删除），创建后校验 `.lnk` 存在，失败报错；
   - 沙箱写 `R\StartMenu\Programs\Tidebar.lnk` JSON 占位，且 `backend.write_shortcut(ShortcutSpec)` 是显式接口，测试通过子类 mock 断言传入的 `target/arguments/icon_location/icon_index/working_dir`。
4. 标准 Windows Uninstall 注册表项 `HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\Tidebar`（真实 `winreg`；沙箱写 `registry-sim.json` 同路径键）：

| 值名 | 类型 | 值 |
|---|---|---|
| `DisplayName` | REG_SZ | `Tidebar` |
| `DisplayVersion` | REG_SZ | `<version>` |
| `Publisher` | REG_SZ | `Tidebar contributors (MIT)` |
| `InstallLocation` | REG_SZ | `<install_dir>` |
| `DisplayIcon` | REG_SZ | `<exe>,0` |
| `UninstallString` | REG_SZ | `"<exe>" --uninstall`（路径含空格时带引号，转义规则同 `win/survival.cpp::quote_arg`） |
| `QuietUninstallString` | REG_SZ | `"<exe>" --uninstall --quiet` |
| `NoModify` | REG_DWORD | `1` |
| `NoRepair` | REG_DWORD | `1` |
| `EstimatedSize` | REG_DWORD | 安装文件总字节数向上取整 KB（≥1） |

- **不写** `SystemComponent`（默认 0）——B6 `tb_uninst_*` 会跳过 `SystemComponent == 1` 的系统组件，本项必须可见。
- 与 `win/survival.cpp::tb_surv_reg_uninstall_info` 的 `DisplayName/DisplayVersion/InstallLocation/DisplayIcon/UninstallString/NoModify/NoRepair/EstimatedSize` 完全一致，并补齐 PRD/任务要求的 `Publisher` 与 `QuietUninstallString`；路径与子键名完全相同（`Software\Microsoft\Windows\CurrentVersion\Uninstall\Tidebar`）。
5. 可选自启（仅 `--autostart`）：`HKCU\Software\Microsoft\Windows\CurrentVersion\Run` 值名 `Tidebar`，数据 `"<exe>" --minimized`，与 `win/survival.cpp::tb_surv_reg_autostart_enable` 及 `src/main.blood` 设置页自启开关写入的格式**逐字一致**（两处互不冲突）。未传 `--autostart` 时不写也不删除已有 Run 值（保留用户先前选择；卸载总会删除）。
6. 幂等：重复安装覆盖 exe / 文档 / `installer.py` / 快捷方式 / Uninstall 键值（同一键、无重复项），Run 值同名覆盖；`already_installed` 表示安装前 exe 已存在。

安装 JSON 摘要关键字段：`ok, action:"install", result:"installed"|"dry_run"|"error"|"source_error", dry_run, sandbox, installed, already_installed, version, dir, exe, source, uninstall_key, uninstall_string, quiet_uninstall_string, registry_values, start_menu_lnk, shortcut{target,arguments,description,icon_location,icon_index,working_dir}, autostart, autostart_command, autostart_key, files[], installer_copy, dry_run_plan, errors[], messages[]`。

---

## 3. 卸载语义（`--uninstall` / `--restore-only`）

### 3.1 顺序（安全铁律）

1. **恢复钩子（先于一切删除/关进程）**：真实模式 `subprocess.run([installed_exe, "--restore"], timeout=8s, CREATE_NO_WINDOW)`：
   - 安装的 exe 不存在 → 视为跳过成功（`skipped: true`）；
   - 超时 / 启动失败 / 退出码非 0 → `ok: false`；
   - 退出码 0 后再做一次独立保险：`FindWindowW("Shell_TrayWnd")` 存在但 `IsWindowVisible == false` → 判 `ok: false`（防止 `--restore` 未接线却返回 0）；找不到 `Shell_TrayWnd` 时放行并在 detail 注明未验证。
   - **失败且未传 `--force` → 立即中止**：退出码 `2`，`result:"aborted_restore_failed"`，不调用 close、不删任何文件/注册表/快捷方式，`errors/messages` 明确告知。
   - 失败但传 `--force` → `restore.forced: true`，写入 WARNING 继续。
   - 沙箱：调用 `backend.restore_taskbar(installed_exe)` → 记录 `events ("restore", exe)` 与 `restore_calls`；`restore_hook` 可注入（返回 `RestoreResult`/bool/`(ok, detail)` 或抛异常 → 视为失败）。
2. **关闭已安装实例**：真实模式仅匹配**完整镜像路径等于安装目录 `tidebar.exe`** 的 PID（`CreateToolhelp32Snapshot` + `QueryFullProcessImageNameW`，排除自身）：枚举顶层窗口发 `WM_CLOSE`，等待 `CLOSE_TIMEOUT_S=4s`；仍存活则 `OpenProcess(PROCESS_TERMINATE|SYNCHRONIZE)` → `TerminateProcess`。绝不按镜像名误杀其它目录的 `tidebar.exe` 或用户进程。沙箱记录 `("close_instances", exe)` 与 `close_calls`；失败记入 errors（不阻断后续清理尝试）。
3. 删除 Run 自启值 `Tidebar`（存在才删，`removed.autostart_value`）。
4. 删除开始菜单快捷方式（存在才删，`removed.start_menu_lnk`）。
5. 删除安装目录已知文件：`tidebar.exe`、`installer.py`、`LICENSE`、`THIRD-PARTY-NOTICES.md`、`RELEASE-NOTES.txt`（缺省记入 `files_missing`）；目录为空时 `rmdir`（`removed.install_dir`），有未知残留文件则保留目录并提示。
6. **最后**删除 Uninstall 注册表键（仅当没有文件删除错误）：若某文件被占用/权限不足导致删除失败，保留 Uninstall 键作为 Windows 设置里的重试入口，`result:"uninstall_errors"`、退出码 1。
7. 用户数据：默认**保留** `%APPDATA%\Tidebar` 与 `%LOCALAPPDATA%\Tidebar`（实际设置/恢复记录两处都可能有），在 `messages` 明确写 `User data kept: ... Pass --purge-data to delete ...`；仅 `--purge-data` 删除二者并记 `user_data.removed`。
8. 再次卸载（幂等）：全部不存在时退出 0，`removed.*` 全 false、`errors: []`。

`--restore-only`：只执行步骤 1 并输出 `action:"restore_only", restored, restore{...}`；不关闭进程、不删任何东西；成功退出 0，失败退出 2。

### 3.2 卸载 JSON 摘要字段

`ok, action:"uninstall", result:"uninstalled"|"aborted_restore_failed"|"uninstall_errors"|"dry_run", dry_run, sandbox, install_dir, installed_exe, installed_exe_exists, restore{ok,detail,forced,skipped[,dry_run]}, closed{ok,closed_pids,forced_pids,detail}, removed{autostart_value,uninstall_key,start_menu_lnk,files[],files_missing[],install_dir}, user_data{purged,kept[],removed[]}, errors[], messages[], dry_run_plan`。

---

## 4. 验证记录

- `python -m py_compile tools/install_tidebar.py tools/test_installer.py` → OK
- `python tools/test_installer.py` → **`SUMMARY 62/62 checks passed`**，退出码 0。覆盖：
  - 首次安装：文件（exe/LICENSE/NOTICES/installer.py 字节一致）、快捷方式 JSON 占位与 `RecordingBackend.write_shortcut` 参数断言、registry-sim 全部 Uninstall 值、无 `SystemComponent`；
  - 重复安装幂等（单键、单 Run 值、文件更新、快捷方式覆盖）；
  - `--autostart` 写 Run 键且卸载清除；
  - 带空格安装路径：`UninstallString`/`QuietUninstallString`/`Run` 值正确加引号、`DisplayIcon`/快捷方式正确；
  - 坏版本：显式非法 `--version` 与坏 `package.blood` 均拒绝且零写入；
  - 卸载顺序 `restore → close_instances → delete/remove`（hooks 与 events 双重断言），restore 失败无 `--force` 中止退出 2 且文件/注册表/快捷方式完好；`--force` 完成卸载；`--restore-only` 成功/失败；
  - 默认保留用户数据（roaming+local）、`--purge-data` 清除、`--keep-user-data` 保留；
  - 第二次卸载幂等；卸载 `--dry-run` 零副作用；文件被锁时保留 Uninstall 键并报错；
  - release zip 来源安装；`--root` CLI 端到端（install/uninstall/restore-only/dry-run/keep/purge）；参数冲突与真实模式 `--yes` 门禁（退出 3）/`--help`（0）/非法参数（2）。
- 真实后端安全探针（只读/临时目录，不改真实系统位置）：
  - `RealBackend.write_shortcut` 在临时目录生成真实 COM `.lnk`（1078 字节），经 PowerShell 读回 `TargetPath` / `Arguments` / `IconLocation` / `WorkingDirectory` 全部正确（含空格路径）→ 真实模式快捷方式生成路径已实测可行；临时目录已删除。
  - `find_pids_by_image_path(sys.executable)` 正确返回同路径进程且排除自身；`close_instances(<不存在的 exe>)` 返回 `ok=True` 无副作用；`get_reg_value` 对不存在的测试子键只读返回 `None`；`native_taskbar_visible()` 当前返回 `True`。
- **未执行**：真实模式安装/卸载（按任务要求）；真实模式安装/卸载的黑盒验证留给 lead（见 §7）。

---

## 5. 与 B6 `tb_uninst_*` 及 S3 `shortcuts` 卸载匹配器的对接

- **B6 `win/uninstall.cpp` `tb_uninst_refresh()`**：枚举 `HKCU\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall`（64 位视图）时看到子键 `Tidebar`：`DisplayName="Tidebar"`（非空、非系统组件）、`UninstallString="<exe>" --uninstall`（非空）、`QuietUninstallString` 非空、`DisplayIcon="<exe>,0"`、`InstallLocation=<dir>`、`DisplayVersion=<版本>`、`Publisher="Tidebar contributors (MIT)"`、`NoModify=1`、`NoRepair=1`，未写 `SystemComponent`。因此会被正常列出，`tb_uninst_name` 返回 `Tidebar`，`tb_uninst_uninstall_cmd` 返回带引号的 exe + `--uninstall`，`tb_uninst_quiet_cmd` 返回 `--uninstall --quiet`。
- **S3 `src/shortcuts.blood` 安全卸载匹配器**：输入 `InstalledApp { name, display_icon, uninstall_string, install_location }` 时，`name = "Tidebar"` 规范化为 `tidebar`，`display_icon` 目录 = 安装目录 = `InstallLocation`，与 Tidebar 自身条目（name `Tidebar`、图标在安装目录）逐条强匹配，不会与其它应用歧义；返回 `UninstallPlan` kind=2（needs_confirm=true，confirm_text 用条目正式名称 `Tidebar`），由宿主在用户确认后才执行 `UninstallString`（S3 自身绝不调用）。
- **自启一致**：设置页 `src/main.blood` → `tidebar.bridge_surv.Native.reg_autostart_enable(exe, len, 1)` 写入的 Run 值（`win/survival.cpp`）与本安装器 `--autostart` 完全相同（值名 `Tidebar`，数据 `"<exe>" --minimized`）；卸载删除同一值。
- **UninstallString 执行链**：`UninstallString = "<install_dir>\tidebar.exe" --uninstall`（与 `tb_surv_reg_uninstall_info` 已有写法一致）。当前 `main.blood` 尚未把 `tidebar.survival.parse_args` 的 `Restore/Quit/Uninstall` 动作接到宿主，**卸载器的恢复钩子依赖已安装 exe 实现 `--restore`（行为：恢复原生任务栏后退出 0）**；在 Hub 接线之前，真实卸载会因 `--restore` 未就绪而安全中止（退出 2、零删除），这正是安全门的设计目的。接线后即可正常卸载。

---

## 6. 给 Hub / integrator 的主程序委托建议（不占本 worker 文件）

目标：让 `UninstallString = "<exe>" --uninstall` 真正走安装目录里的 `installer.py`，并让恢复钩子可靠。

### 6.1 `src/main.blood` 顶部（`run_app()` 最前面，尚未创建窗口/Compositor/单实例之前）

```blood
// A-10: --uninstall / --restore / --quit 由 survival CLI 状态机解析；
// --uninstall 委托给安装目录的 installer.py（安装时已随 exe 复制）。
let surv_cli = tidebar.survival.parse_argv(args)
match surv_cli.action {
    tidebar.survival.Action.Uninstall => {
        // 优先调用安装目录的 installer.py；若不存在（例如未安装直接运行 dist/tidebar.exe），
        // 退回本 exe 自带的恢复检查/卸载逻辑或提示用户。
        let started = tidebar.bridge_surv.Native.run_installer_script(0) // 0 = --uninstall --yes
        if started == 0 {
            // 兜底：至少恢复任务栏并写日志；不要默默退出 0。
            let _ = tidebar.bridge_surv.Native.restore_native(1)
            return 2
        }
        return 0
    }
    tidebar.survival.Action.Restore => {
        let _ = tidebar.bridge_surv.Native.restore_native(1)
        return 0
    }
    tidebar.survival.Action.Quit => {
        let _ = tidebar.bridge_surv.Native.restore_native(1)
        return 0
    }
    _ => {}
}
```

（模块名/函数名为建议；`tidebar.survival.parse_argv` 已存在（`src/survival.blood:567`），`Action` 枚举含 `Uninstall/Restore/Quit/Guard/Trial/Run/Invalid`。需要 Hub 在 `win/survival.cpp` 增加两个导出并声明到 `survival_bridge.blood`：

```cpp
// 运行安装目录下的 installer.py（与当前 exe 同目录）。kind: 0 = "--uninstall --yes --quiet".
// 依次尝试 pythonw.exe、python.exe（PATH）与 py.exe；CreateProcessW 分离启动，返回 1 已启动。
__declspec(dllexport) int32_t tb_surv_run_installer_script(int32_t kind) {
    // dir = self_exe_path() 的父目录; script = dir + L"\\installer.py"
    // args  = L"\"" + script + L"\" --uninstall --yes --quiet"
    // spawn_detached(L"pythonw.exe", args) || spawn_detached(L"python.exe", args) || spawn_detached(L"py.exe", args)
}
// 恢复原生任务栏（ShowWindow(Shell_TrayWnd, SW_SHOW) + 清除 recovery.json + 退出守护）；返回 1。
__declspec(dllexport) int32_t tb_surv_restore_native(int32_t confirmed) { ... }
```

若不想加 C++ 导出，替代方案：把 `UninstallString` 改为直接调用 `pythonw.exe "<install_dir>\installer.py" --uninstall --yes` 与 `QuietUninstallString` 为 `pythonw.exe "<install_dir>\installer.py" --uninstall --yes --quiet`（安装器一行可改）；但当前选用的 `<exe> --uninstall` 与 `win/survival.cpp` 既有注册值一致，且让主程序能先自行恢复任务栏再委托，推荐保留。）

### 6.2 恢复确认的可靠性

- `tb_surv_reg_uninstall_info(..., enable=0)` 仍可由主程序/设置页独立删除卸载键；本安装器的 `--uninstall` 也会删，二者幂等。
- 安装器的真实 `restore_taskbar` 在 `--restore` 返回 0 后还会检查 `Shell_TrayWnd` 可见性（若存在但隐藏则判失败）；如 Hub 的 `--restore` 先短暂显示 2 秒（X-11 Explorer 重启策略）请注意应在退出前同步完成 `ShowWindow(SW_SHOW)`，以免被误判。
- 卸载由已安装 exe 的 `--uninstall` 启动 `installer.py` 时，主进度窗口可能短暂出现控制台（`pythonw.exe` 无控制台；若落到 `python.exe` 会闪一次）。`--quiet` 下只在 stdout 输出最终 JSON。

---

## 7. 交接检查单（lead）

1. 沙箱预演（无需真实安装，零系统副作用）：
   ```powershell
   python tools/test_installer.py
   python tools/install_tidebar.py --install --root C:\temp\tb-demo --src dist\tidebar.exe --version 0.1.0 --autostart
   python tools/install_tidebar.py --uninstall --root C:\temp\tb-demo
   ```
2. 真实模式（先合入 Hub 的 `--restore` 接线；确认没有其它 worker 依赖 GUI 时）：依次 `--restore-only --yes`（确认返回 `restored:true`）、`--install --yes`、检查 Windows 设置「安装的应用」出现 Tidebar / B6 枚举命中 / 开始菜单 `Tidebar.lnk` 可启动 / 可选 `--autostart` 后 Run 键；`tidebar.exe --restore` 正常后执行 `--uninstall --yes`，确认文件、快捷方式、Uninstall 键、Run 值消失且 `Shell_TrayWnd` 可见；`--purge-data` 仅删用户配置。
3. 若 `--restore-only --yes` 失败（退出 2）：说明 `--restore` 尚未接线或任务栏仍隐藏，**不要**直接 `--force`；先把 Hub 的恢复逻辑接好（§6），或在确认任务栏已可见后使用 `--force`。
4. 已知限制：
   - 真实快捷方式依赖 PowerShell 5.1（Windows 11 自带）；COM 创建失败会报安装错误（不静默）。
   - 卸载仅停止安装目录下的 `tidebar.exe` 进程；从源码/其它路径运行的 Tidebar 不会被误杀。
   - `--purge-data` 同时删 `%APPDATA%\Tidebar`（实际设置/恢复记录位置）与 `%LOCALAPPDATA%\Tidebar`（PRD 文案位置）。
   - 卸载主程序委托（§6）需 Hub 接线后才完整；未接线时 `UninstallString` 会安全中止而非误删。

## 8. 自更新 / 安装交互备注

- 自更新（B4 `package_release.py` 的 `<stem>.new.exe` / `<stem>.old.exe`）与安装器互不冲突：安装器卸载时只删已知文件；若未来在安装目录出现 `.new.exe`/`.old.exe`，会在 `leftover` 提示中保留目录，不误删用户数据。
- 发布包（`Tidebar-<ver>-win64.zip`）内 `Tidebar.exe` 可被 `--src` 直接支持：安装到 `tidebar.exe`（PRD A-10 约定的小写名，Windows 大小写不敏感），并从 zip 取 `LICENSE`/`THIRD-PARTY-NOTICES.md`。
