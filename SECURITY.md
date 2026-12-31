# 安全策略

Tidebar 是一个运行在 Windows 11 桌面与外壳边界的原生程序：它可以访问窗口、剪贴板、通知、系统媒体与网络状态，并在用户显式开启后接管或隐藏 Explorer 任务栏、注册全局快捷键。我们欢迎安全研究者报告相关问题。

## 支持的版本

安全修复面向最新代码分支与最新预发布版本。Tidebar 尚未发布正式稳定版（`0.3.x` 为测试阶段）。

| 版本 | 是否接收安全修复 |
|---|---|
| `main` 分支最新提交与最新 Release（`0.3.x` 测试版） | ✅ |
| 更旧的预发布版本或历史提交 | ❌（请先升级到最新版本复现） |

## 报告漏洞

**不要通过公开 Issue、公开 PR 或公开评论报告安全漏洞。**

请使用 GitHub 私密漏洞报告：

<https://github.com/TryWorld2026/tidebar/security/advisories/new>

报告中请尽量包含：

- 受影响的 Tidebar 版本（`Tidebar.exe --version` 输出或 commit SHA）、Windows 11 版本与构建号、运行方式（便携版 / 源码构建、是否开启任务栏接管、启动参数如 `--try` 或自定义 `TIDEBAR_HOME`）。
- 漏洞类型与影响（例如任务栏恢复失效、越权执行、内存破坏、剪贴板或通知内容外泄、未经确认的联网、配置注入等）。
- 最小复现步骤或概念验证代码。**请只在虚拟机或临时测试环境中复现外壳接管与注册表改动**，避免影响主力系统的桌面可用性。
- 相关配置与日志片段；提交前请删除个人路径、用户名、剪贴板原文、通知正文、窗口标题中的隐私信息及任何令牌。
- 你希望如何在安全公告中署名（或要求匿名）。

这是个人维护的开源项目，维护者会尽力在 **7 天内确认收到**、**30 天内给出初步评估或修复计划**，不承诺固定 SLA。修复发布后会通过 GitHub Security Advisory 致谢（除非你要求匿名）。

## 安全边界与重点范围

以下问题属于重点范围：

- **外壳接管与恢复安全**：`takeover` 开启后无法恢复 Explorer 任务栏、`--restore` / `--guard` / `--watch` 恢复路径失效、Tidebar 崩溃或被杀死后遗留无任务栏状态、伪造恢复记录导致错误隐藏或修改第三方窗口。
- **全局输入与模拟输入**：全局键盘钩子（`src/shortcuts.blood` 等）泄露或劫持按键、热键录制越界、`SendInput` 模拟粘贴或快捷键在错误目标窗口执行、非预期的提权路径（`asInvoker` 边界）。
- **FFI / COM / WinRT / D3D 内存与句柄安全**：`src/abi.blood` 与 `package.blood` 声明的原生 ABI 边界中，因字符串编码、切片长度、指针生命周期、回调线程模型或 COM/D3D 句柄释放错误导致的越界读写、释放后使用或崩溃。这类崩溃若可被外部数据（窗口标题、通知、剪贴板、网页/歌词文本、ICS 文件、图片或 SVG 图标）触发，优先级更高。
- **解析不可信内容**：配置 TOML / JSON 导入（`src/config_toml.blood`、设置导入导出）、ICS 日历订阅解析、LRC 歌词、二维码/OCR 输入、本地文件搜索结果等解析器中的越界、死循环、资源耗尽或路径穿越。
- **网络与数据外泄**：未经用户显式配置或点击就发起的联网；`src/web.blood` HTTPS 与 URL 凭据限制被绕过；天气城市、GitHub 用户名、ICS 订阅 URL、LRCLIB 歌词查询、更新检查（`src/update.blood` / `src/update_flow.blood`）向非预期主机发送敏感数据；HTTP 重定向绕过主机或协议限制。
- **本地数据与隐私**：剪贴板历史（默认关闭、仅内存）或通知正文被写入磁盘或日志；`skip_secrets` 过滤被明显绕过导致疑似密钥文本外发；`Prefs.portable` 导出时未清除声明的本机隐私选项；`TIDEBAR_HOME` / 数据目录文件权限或可执行路径劫持（例如在当前目录或配置目录放置恶意 DLL / 子进程可执行文件被加载执行）。
- **发布与 CI 供应链**：Release 便携包被替换、`SHA256SUMS.txt` 校验绕过、GitHub Actions 工作流注入或未授权写入仓库内容、Blood 依赖或 LLVM/Blood 工具链下载未校验完整性。

以下通常**不在范围内**（欢迎按普通 Issue 提出改进）：

- Blood 语言编译器或标准库自身的漏洞（请同时报告给 [anomalyco/blood](https://github.com/anomalyco/blood)，本项目跟进工具链升级）。
- 攻击者已拥有本机管理员/SYSTEM 权限时才能实施的本地攻击，且不跨越 Tidebar 的额外安全边界。
- 用户主动在设置中开启某个联网数据源（天气、GitHub 贡献、日历订阅、在线歌词）后，对应服务看到该请求本身包含的查询参数（例如查询的城市名或歌词名）。
- Windows SmartScreen 对未签名二进制的提示或杀毒软件误报：当前测试构建**未做 Authenticode 代码签名**，请通过 GitHub Release 页面与随附的 `SHA256SUMS.txt` 校验下载文件完整性。
- 上游 Smooth 的已知功能缺失或行为差异本身（功能边界见 [README](README.md)、[README.zh-CN.md](README.zh-CN.md) 与 [PORT.md](PORT.md)）。

## 用户安全使用建议

- 首次试用优先使用 `TIDEBAR_HOME` 指向临时目录并加 `--try`：`.\Tidebar.exe --try --no-media`。若曾开启接管并遇到异常，可用 `Tidebar.exe --restore`（自定义过 `TIDEBAR_HOME` 时需保持同一环境变量）恢复 Explorer 任务栏。
- 只从本仓库的 [Releases](https://github.com/TryWorld2026/tidebar/releases) 或自己从源码构建获取可执行文件，并用 `SHA256SUMS.txt` 核对哈希：

```powershell
Get-FileHash .\Tidebar.exe -Algorithm SHA256
# 便携包内核对整个包的 SHA256SUMS.txt（如有）或对下载 zip 使用：
(Get-FileHash .\Tidebar-0.3.0-Windows-x64.zip -Algorithm SHA256).Hash.ToLower()
```

## 协调披露

请在修复发布前保持漏洞细节非公开，给维护者合理的修复与发布窗口。若漏洞已被公开或正在被利用，请在私密报告中注明，维护者会优先评估并协调披露时间。

---

## Security Policy (English summary)

Report vulnerabilities **privately** via [GitHub Security Advisories](https://github.com/TryWorld2026/tidebar/security/advisories/new), never in public issues. Include the affected commit or `--version` output, Windows 11 build, whether taskbar takeover was enabled, minimal reproduction steps, and impact. Redact personal paths, window titles, clipboard/notification contents and tokens. We aim to acknowledge within 7 days and give an initial assessment within 30 days (best effort, no fixed SLA).

In scope: Explorer taskbar takeover/recovery failures (`--restore`, guard/watch), global hotkey or simulated-input abuse, memory/handle safety across the Win32/COM/WinRT/D3D FFI boundary, parsing of untrusted settings/ICS/LRC/image inputs, unexpected network requests or data exfiltration, local clipboard/notification privacy leaks, DLL/executable planting in data directories, and release/CI supply-chain integrity. Pre-alpha Blood compiler bugs belong upstream at [anomalyco/blood](https://github.com/anomalyco/blood) (we also appreciate a heads-up here). Builds are currently not Authenticode-signed; verify downloads against release `SHA256SUMS.txt` and test with `--try` plus a temporary `TIDEBAR_HOME`.
