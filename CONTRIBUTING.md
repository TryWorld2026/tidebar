# 参与贡献

感谢考虑为 Tidebar 做贡献。本项目是用 [Blood](https://github.com/anomalyco/blood) 编写的 Windows 11 桌面外壳与任务栏移植版（上游为 [Smooth](https://github.com/fursonek/smooth)），仍处于移植阶段。

[English contributing guide](#english-contributing-guide) · 正文为中文

## 开始之前

- 先搜索已有的 [Issues](https://github.com/TryWorld2026/tidebar/issues) 与 [Pull Requests](https://github.com/TryWorld2026/tidebar/pulls)，避免重复。
- 小型修复和文档改进可以直接提交 PR；涉及任务栏接管、外壳状态机、全局钩子、权限模型或大范围架构调整的改动，请先开 Issue 讨论方案。
- **安全漏洞不要公开提交 Issue**，请按 [SECURITY.md](SECURITY.md) 使用 GitHub 私密漏洞报告。
- 参与本项目即表示同意遵守 [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)。
- 在公开 Issue、PR、截图和日志中隐去个人路径、用户名、剪贴板内容、通知正文、文件内容、令牌等敏感信息。

## 开发环境

- Windows 11 x64，以及交互式桌面会话（运行桌面程序、UIA 冒烟和基准测试需要）。
- [Blood](https://github.com/anomalyco/blood/releases) **`0.0.28`** 工具链（`package.blood` 中的 `toolchain: "0.0.28"` 已固定版本；`blood` 会自动按该版本运行或提示切换）。
- LLVM 工具链（≥ 16）：`clang`、`llvm-objcopy`（转换 GUI 子系统）与 `llvm-rc`（编译图标、清单与版本资源），通常位于 `C:\Program Files\LLVM\bin`，需加入 `PATH`。
- Python 3。运行 `tools/smoke.py`、`tools/reference.py` 等脚本前安装开发依赖：

```powershell
python -m pip install -r requirements-dev.txt
```

## 构建与本地运行

在仓库根目录运行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools/build.ps1
```

脚本依次执行 `blood build --release`、转换 Windows GUI 子系统并校验 PE 头、嵌入图标/清单/版本资源，最终输出 `dist/Tidebar.exe`，并把许可证与归属文件复制到 `dist/`。

首次体验建议使用 `--try` 并配合临时数据目录，避免触碰真实配置或系统外壳状态：

```powershell
$env:TIDEBAR_HOME = Join-Path $env:TEMP ('tidebar-dev-' + [guid]::NewGuid().ToString('N'))
.\dist\Tidebar.exe --try --no-media
```

> **注意**：`--try` 会禁用任务栏接管、全局键盘钩子、登录自启写入、首次引导写盘和在线歌词等自动行为，**但不是完整的临时沙箱**——你主动修改的偏好、固定项或日程仍会写入 `TIDEBAR_HOME` 指向的目录。请使用临时 `TIDEBAR_HOME` 并在测试后清理。

## 提交前验证

离线验证（CI 也会在 `windows-latest` 上运行）：

```powershell
blood check --frozen
blood test                 # 默认引擎；提交前建议两个引擎各跑一次
blood test --engine native
python -X utf8 tools/smoke.py --self-test
python -X utf8 -m unittest discover -s tools -p test_reference.py
powershell -NoProfile -ExecutionPolicy Bypass -File tools/build.ps1
.\dist\Tidebar.exe --version
.\dist\Tidebar.exe --render bar build/render-check/bar.png framed
```

参考耗时（开发机实测）：`blood check` 约 30 秒，默认引擎 `blood test` 约 3 分钟（1100+ 用例），`--engine native` 约 1.5 分钟；`test_reference.py` 含计时/像素用例，约 1.5 分钟。不要用明显偏小的 CI 超时强行截断测试。

**CI 与本地测试差异**：`src/launcher_tests.blood` 中测试 `native catalog and icons enumerate real start apps` 带有 `@tag("host_catalog")`，它会枚举真实 Windows 开始菜单应用并断言中文本地化名称（如 `记事本`）存在，依赖开发者本机已安装应用与中文 MUI 环境。GitHub 托管的英文精简 `windows-latest` 虚拟机上该断言会失败，因此 CI 使用 `blood test --skip-tag host_catalog`（默认引擎调度）与 `blood test --engine native --skip-tag host_catalog` 跳过这一个用例（其余 1131 个用例均执行）。CI 不单独强制纯 `--engine vm` 模式，因为纯 VM 会拒绝 245 个带宿主效果的测试（README 的标准测试命令也是默认 `blood test` 与 `blood test --engine native`）；在本机开发环境中不带 `--skip-tag` 运行 `blood test` 仍会执行全部用例。

以下测试需要真实交互桌面，不在无桌面 CI 中默认执行；涉及对应功能时请在本机补跑并在 PR 中如实写明：

```powershell
# 桌面 UIA / 像素冒烟（严格限制在脚本自建背景板窗口内，自动隔离临时 TIDEBAR_HOME）
python -X utf8 tools/smoke.py --exe dist/Tidebar.exe --out outputs/smoke

# 与参考程序做离屏像素与图层对照（需要 Smooth.exe 基线）
python -X utf8 tools/reference.py compare --reference build/reference --candidate-exe dist/Tidebar.exe --out build/compare --smoke

# 实机资源与启动基准（测试期间不要并行编译或跑重型任务）
python -X utf8 tools/bench.py --exe dist/Tidebar.exe --rounds 3 --out outputs/bench.json
```

补充要求：

- **界面或交互变更**：附上本机截图或录屏（也可用 `.\dist\Tidebar.exe --render <view> out.png framed` 离屏渲染），说明受影响的语言与 DPI 缩放范围。
- **多语言文案**：界面语言资源位于 `res/lang/*.txt`，新增或修改用户可见文案时同步所有 16 个语言文件，或说明哪些为占位英文并在 PR 中标明；打包脚本见 `tools/pack_languages.py`。
- **任务栏接管 / 恢复**：修改 `src/shellbar.blood`、接管状态机、`--restore` / `--guard` / `--watch` 恢复路径时，必须覆盖异常退出与手动恢复场景，并在 PR 中单独说明验证过程。绝不能削弱默认安全回退。
- **FFI 与原生边界**：`package.blood` 的 `ffi.symbols`、`libs` 或 `src/abi.blood` 变更需要核对字符串编码、`(ptr, len)` 切片生命周期与句柄释放。
- **生成物与依赖**：不要提交 `build/`、`dist/`、`outputs/`、本地 `Tidebar-Blood/` 数据目录、`.blood/` 或密钥。`package.lock` 与 `package.blood` 变更需保持 `blood check --frozen` 通过。
- **版本号与 CHANGELOG**：普通功能 PR 不要修改 `package.blood` 的版本号；用户可见变更请在 PR 中说明，维护者发布前统一整理到 [CHANGELOG.md](CHANGELOG.md)。版本号升级与标签发布由维护者执行（标签形如 `v0.3.0` 或 `v0.3.0-test.1`，核心版本需与 `package.blood` 一致）。

## 代码风格与提交规范

- 从最新 `main` 创建主题分支，例如 `fix/switcher-dpi`、`feat/home-card`、`docs/contributing`。
- 提交信息采用 Conventional Commits 风格，常用前缀：`fix:`、`feat:`、`docs:`、`test:`、`refactor:`、`ci:`、`chore:`。一条提交聚焦一个主题，避免把大规模机械重构与行为修复混在一起。
- Blood 源码文件保留 `// SPDX-License-Identifier: GPL-3.0-only` 及上游归属注释；`/`、`build`、`dist` 等行尾遵循仓库 `.editorconfig`（UTF-8、LF）。
- 贡献按项目 [GPL-3.0-only](LICENSE) 许可证发布；涉及 Smooth `motion` / `shapes` / `compose` 派生代码时保留现有 [LICENSE-Smooth-MIT](LICENSE-Smooth-MIT) 声明，具体见 [NOTICE.md](NOTICE.md)。

## 审查与发布流程

1. 通过 Pull Request 提交到 `main`，不要直接推送到 `main`。
2. PR 需通过 CI（Blood 默认与 `native` 引擎测试、离线 Python 测试、Windows GUI 构建与离屏渲染冒烟）及 `blood-scan.yml` 安全检查。
3. 维护者审查代码、边界行为与安全影响后合入。
4. 发布时维护者更新 `package.blood` 版本与 `CHANGELOG.md` 后推送匹配的 `v*` 标签；CI 自动构建便携包、生成 `SHA256SUMS.txt` 并创建 GitHub Release。发布前也可手动推送与标签对应的构建或检查产物完整性。

## Blood 生态说明

Tidebar 在仓库根目录包含 Blood 清单（`package.blood`）、固定的编译器版本（`toolchain: "0.0.28"`）与机器可读的生态元数据（[`blood-resource.json`](blood-resource.json)）。`blood-scan.yml` 使用 HOL `blood-scanner` 做静态安全扫描并向 HOL 上报（不上报源码内容，只上报路径、行号与规则结果）。它采用官方 report-only 模式（`min_score: 0`、不设 `fail_on_severity` 门禁）：Tidebar 是大量依赖 Win32/COM/WinRT FFI 与 `std.Unsafe` 原生桥接的外壳程序，且项目规模会触达扫描器的固定行为追踪预算（`behavior-limit`），因此扫描结果、告警与工作流摘要会完整公开，而不把原生边界规则当作 CI 失败门禁。Blood 目前处于 `0.0.x` 预发布阶段，语法与包管理行为可能随版本变化，升级 `toolchain` 时请单独开 PR 并跑完整测试。

---

## English contributing guide

Thanks for helping improve Tidebar! Please read the Chinese sections above for the full command reference; the essentials are:

- **Prerequisites**: Windows 11 x64, Blood `0.0.28` (pinned in `package.blood`), LLVM `clang` / `llvm-objcopy` / `llvm-rc` on `PATH`, and Python 3 with `python -m pip install -r requirements-dev.txt`.
- **Build**: `powershell -NoProfile -ExecutionPolicy Bypass -File tools/build.ps1` produces `dist/Tidebar.exe`.
- **Before opening a PR**, run from the repository root:
  - `blood check --frozen`
  - `blood test` and `blood test --engine native`
  - `python -X utf8 tools/smoke.py --self-test`
  - `python -X utf8 -m unittest discover -s tools -p test_reference.py`
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/build.ps1` and `./dist/Tidebar.exe --version`
- **Test safely**: prefer `--try` together with a temporary `TIDEBAR_HOME`. `--try` disables taskbar takeover, global keyboard hooks and login-startup changes, but still persists settings you deliberately change.
- **Process**: branch from `main`, use Conventional Commits, open a Pull Request, and keep `package.blood` version bumps for maintainers. UI changes should include screenshots or offscreen `--render` captures. Never weaken taskbar recovery (`--restore`, guard/watch) or commit build outputs, local data directories or secrets.
- **License**: contributions are licensed under `GPL-3.0-only`; keep existing SPDX and Smooth attribution headers intact. Report security issues privately via [GitHub Security Advisories](https://github.com/TryWorld2026/tidebar/security/advisories/new).
