# 更新日志

本项目的显著变更记录在此文件中。格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)（当前为测试阶段预发布版本）。

## [Unreleased]

### Added

- **标准开源社区文件**：新增 `CONTRIBUTING.md`、`CODE_OF_CONDUCT.md`、`SECURITY.md`、`CHANGELOG.md`、`.editorconfig`、`.gitattributes` 与 `requirements-dev.txt`。
- **GitHub 协作与社区模板**：新增 `CODEOWNERS`、Dependabot（GitHub Actions 与 pip 月度更新）、结构化 Bug / 功能 Issue 表单（含安全漏洞私密渠道链接）与 PR 模板。
- **持续集成与发布流水线**：新增 `.github/workflows/ci.yml`——在 Windows CI 上固定安装并校验 Blood `0.0.28` SHA-256，运行 `blood check --frozen`、`blood test`（默认与 `native` 双引擎）、Python 离线自检、`tools/build.ps1` 与离屏渲染冒烟，上传便携包构件；推送匹配 `package.blood` 版本的 `v*` 标签时自动创建 GitHub Release 并附带 `SHA256SUMS.txt`。
- **Blood 生态接入**：
  - `package.blood` 固定 `toolchain: "0.0.28"`，提交 `package.lock`（零外部依赖）；
  - 新增 `blood-resource.json`（Blood Resource Manifest `v1.2.0`）与根目录截图资源；
  - 新增 `.github/workflows/blood-scan.yml`（HOL `blood-scanner` 静态安全扫描与向 HOL 上报）；
  - GitHub 仓库补充 `blood`、`blood-lang` 等主题标签、英文描述与 Blood 官方链接；新增 `.bloodpkg.json`（BloodPkg 分类提示 `User interface`），供 BloodPkg 自动索引收录使用。
- **英文 README 与界面截图**：新增英文 `README.md`（原中文说明迁移至 `README.zh-CN.md` 并保持同步链接），补充由 `--render` 离屏生成的真实界面截图。
- **Wave 1 批 1 纯逻辑对齐**：搜索 `fold`/`accent` 对齐 Smooth v0.7.1（拉丁/希腊/阿拉伯/波斯映射、阿拉伯-印度数字、Tatweel/短元音/ZWNJ）；日期新增 `week_start_on`（保留旧 `week_start`）、`layout` 新增 `follow_room`、`shapes` 新增 `Rect.mirror`、新增只读区域参数 `sysregion` 模块（`zero_digit`/`first_day`）；ICS 新增支持非线性 `to_local` 回调的 `parse_to_local` 及上游月度规则/DST 平价测试向量（保留原 4 参 `parse` 签名）。上述新接口暂未全部接入生产 UI。
- **Wave 1 批 2 纯逻辑新模块**：新增 `reading`（RTL 阅读方向与数字方向显示，内置精确 Rust `is_alphabetic`/`is_alphanumeric` 区间表）、`calendars`（历算 locale 标签、`Day` 解析格式化及越南农历天文计算）、`vault`（DPAPI 非交互密封/解封、`MARK` 信封与 `ours` 路径判定）与 `place`（粗粒度坐标舍入）、`disks`（驱动器合并分组、`free` 汇总、外置判定 `outside` 与纯弹出预检 `eject_precheck`，不含任何真实弹出/卸载 FFI）。均未接入生产 UI，留待 Wave 3 接线。

### Changed

- 修正文档中“仓库为私有”“不存在公开 Release”等过期描述；仓库现已公开，已有预发布版本可通过 GitHub Releases 获取。
- 更新 GitHub Release `v0.3.0-test.1` 的公开说明并补充 `SHA256SUMS.txt` 校验文件。

### Fixed

- **修复 `word_score` 负分子序列分被吞掉**：`best_sub` 选择改为 `!has_sub || sc > best_sub`，与上游 `.max()` 一致——折叠后长度 >= 14 且 `gaps = 14`（`sc = -10`）等负分匹配不再被误判为不匹配或触发 `+80` slip 回退。`std` 的 Unicode 表版本漂移（`is_alphanumeric`/`is_alphabetic` 与 `is_upper`/`is_lower`）仍为独立已知边界。

- **Wave 0 纯逻辑对齐收尾**：
  - 对齐 Smooth v0.7.1 的 `removal` 卸载解析/匹配（Unicode 空白分词与 trim、30 个 `VERSION` 词、33 个新 `fold` 映射及 Unicode 17 小写码点差异修正）；
  - 对齐 Smooth v0.7.1 的 `jumps`（含 Rust 完整 `to_lowercase`/`to_uppercase` 语义）、`edit` 的 `is_accent`、`looks`（移除 `quiet`）并新增 `blink` 纯逻辑模块；
  - 修复旧基线 `quickadd`/`datesum`/`eventparse` 的本地化复数日单位、`tonight`/整点 `said` 门控与词表重复解析性能问题（默认参数 `sum`/`parse` 保留确定性全 16 语言口径，精确按语言口径可用 `*_for` 接口）。

## [0.3.0-test.1] - 2026-12-30

### Added

- 首个公开的阶段性测试检查点（Pre-release，`package.blood` 版本 `0.3.0`），包含 Windows 11 x64 便携包（`Tidebar-0.3.0-Windows-x64.zip`）与源码快照。
- 原生移植自 Smooth（上游提交见 `UPSTREAM`）的 Blood 任务栏与浮层外壳：任务栏条带与岛屿、Start 搜索与固定磁贴、Quick 快速设置与设备详情、主页/日历/待办/提醒、剪贴板历史（默认关闭、仅内存）、媒体控制与本地/在线歌词、DWM 窗口切换器与虚拟桌面、性能与进程监控、UIA 托盘图标面板、Wi-Fi/蓝牙/VPN/移动热点管理、OCR 与二维码、隐私指示器、16 种界面语言资源。
- 离线验证入口：`blood test`（默认与 `native` 引擎均覆盖 1100+ 用例）、`tools/smoke.py --self-test`、`tools/test_reference.py`、`--render` 离屏 PNG 导出与 `--try` 非接管试用模式。

### Known limitations

- 仍在持续移植中，尚未与上游 Smooth 完整 1:1 对齐（逐模块进度见 [PORT.md](PORT.md)）；未代理完整 `Shell_TrayWnd` 消息流，不与 Windows 系统固定项/磁贴同步，界面内“检查更新”只打开 Releases 页面而不自动下载替换。
- 当前预发布构建未做 Authenticode 代码签名，Windows SmartScreen 可能提示未知发布者。

[Unreleased]: https://github.com/TryWorld2026/tidebar/compare/v0.3.0-test.1...HEAD
[0.3.0-test.1]: https://github.com/TryWorld2026/tidebar/releases/tag/v0.3.0-test.1
