# 协调者已应用的 PRD 口径与安全决策（Pass 2B–2E、Pass 3 与补缺接线必读）

生效基线：2026-12-29，main `5612171`。以下不阻塞并行开发；标注【待用户最终确认】的项在用户回复前按本文件默认执行，若用户改判再按 PRD-CHANGELOG 调整。

1. **U-09 Stash 持久化默认关**：严格按 `PRD.md`「默认仅会话保留，可配置跨重启」——接 Stash（Pass 2B `panel_stash` `panel_id=14` cmd 312）时**新增/接入 `stash_persist` 开关默认 `false`**：关闭时不读取也不写入 `stash.json`（退出/切换即清空），开启后才读写持久化并兼容已有模块。不得无条件写 `stash.json`。
2. **U-11 GitHub feed 端点**：按 `PRD.md` X-10 原文采用 `https://github.com/<user>.atom`（host 硬锁 `github.com`、强制 HTTPS 443、不跟跨域重定向、≤3s 超时、≤256KB、零 token/Cookie/Authorization；默认关、仅用户显式填公开用户名并开启后拉取）。若 PRD 同时允许公开 contribution 页面口径，如实注明 Atom 代表「公开活动流」而非完整贡献热力总数。
3. **U-12 F-01 自定义 URL**：本期只做**无自定义 Header 的 GET**（仅 HTTPS、禁内嵌 user:pass、禁 localhost/内网 IP 的保守默认、≤3s 超时、无 Cookie、默认关、受 `privacy_cfg` 联网门禁约束）；自定义 Header 列为后续项。
4. **U-13 硬件/账号/联网验收口径**：无硬件（多屏/电池/DDC-CI/第二音频端点/蓝牙外设）或无账号项用 fixture/mock + 真实代码路径验证，并在 `PRD-STATUS.md` 备注如实写「未在对应硬件实机验证」；绝不伪造硬件存在。联网测试默认用本地 fixture/mock，不外连第三方服务。
5. **U-14 破坏性测试禁令维持不变**：自动/CI 测试一律 `TIDEBAR_SURVIV_MOCK=1`、沙箱 `APPDATA`/`LOCALAPPDATA` + 真实 `%APPDATA%\Tidebar`/`%LOCALAPPDATA%\Tidebar` 备份恢复双保险（因为 `win/comp_host.cpp settings_dir()` 用 `SHGetKnownFolderPath` 不认 env 重定向）；**绝不隐藏用户真实任务栏、绝不重启/杀真实 Explorer、绝不执行电源动作（锁屏/睡眠/重启/关机/注销）、绝不执行真实卸载、绝不点 Win+L、绝不自动改用户壁纸或真实连接/断开 Wi-Fi**。真实任务栏替换/安装卸载演练仅在用户明确在场并单独授权时才可另做。
6. **U-15 术语与错误备注修正**：配置主文件以代码实际 `settings.json` 为准（PRD 写 `config.json` 属术语差异，在 PRD-STATUS 备注说明，不强行改名破坏现有脚本）；`PRD-STATUS.md` 中 **B-04 是「开始菜单自定义与固定/卸载/右键」**（不是 Alt+Tab，Alt+Tab 完整交互在 D-01/X-07），**F-03 是「T3 Code Agents 状态联动（默认关闭）」**（自定义额度 URL 属 F-01 一部分），后续批次更新 PRD-STATUS 时一并纠正。
7. **A-03 / `--uninstall` / Trial 安全边界**：
   - `--trial` 与 PRD「进入替代并倒计时」的语义分歧（U-08）【待用户最终确认】：在用户确认前**保持现有不隐藏任务栏的安全行为**（`verify-survival-cli.py` MOCK 断言不动），把 PRD 差异记录到备注，绝不自动开启隐藏任务栏分支。
   - `--uninstall` 当前未分派会落入正常 GUI 启动：Pass 3 可修 `--uninstall` 分派，但**只能打开受控卸载说明/确认界面或安装器卸载入口并需用户明确确认，绝不静默执行卸载或删文件**；测试只验证参数分派分支命中预览（用 `--uninstall --dry-run` 或测试专用钩子断言，不真卸载）。
8. **U-04 X-04 音量键接管**：M3 实测结论「观测受干扰/无法判定原生 OSD 抑制」。因此 X-04 **默认关闭、实验性 opt-in**（菜单 cmd 320 已登记），允许「胶囊音量条与系统 OSD 并存」，**不得宣称「接管后无系统 OSD」**；测试绝不修改用户真实主音量/静音状态或禁用键盘。
9. **U-07 多显示器架构**【待用户最终确认】：本版交付采用「单主 HWND + 移到下一显示器（cmd 321）+ 每屏 overrides/全屏避让策略」，保持 `m0_gate` 单屏像素基线不变；PRD「每屏独立 HWND 多 Dock」写入后续里程碑说明。不为此重写宿主 HWND 架构。
10. **U-10 E-04 截图遮罩形态**【待用户最终确认】：本版保留现有面板形态并如实标注与「全屏半透明遮罩」的 PRD 表述差异，不临时改全屏遮罩破坏 `verify-panels` 与 m0 尺寸断言；Pass 3 先补截图历史/涂鸦烧录/飞入胶囊与剪贴板闭环。
11. **U-16 首启向导与安装器**：Pass 3 先接现有 `onboarding` + `panel_onboarding`（`panel_id=16`、cmd 315）并如实说明覆盖步骤数与模式卡片范围；「首次启动自动弹出」由独立配置标记控制，测试一律走沙箱与命令行手动打开，绝不默认在用户下次启动突然弹窗遮挡。
12. **U-17 自更新**：仓库地址已知为 `https://github.com/TryWorld2026/tidebar`，但**联网检查/下载默认关闭且默认零外网请求**；Pass 2D 只接 `update_flow`/`update_aux` 本地校验、SHA-256、`.bak` 原子替换与回滚原语模型及开关 UI（开关默认关），测试全用本地 fixture/模拟签名与本地目录，不连 GitHub Releases。
13. **X-04/设置菜单与「面板与工具」项数**：除明确说明的日历（Pass 2A 后 13 项）与 Stash（Pass 2B 后 14 项，若 Pass 2B 放「面板与工具」——**统一规定：Stash 与日历进「面板与工具」，其余新面板天气/截图历史/壁纸/系统详情/Wi-Fi/首启向导/设置扩展页入口一律放顶级菜单或现有面板内部入口，不进「面板与工具」**）外，不再往「面板与工具」加项，减少测试基线漂移。Pass 2B 若已按契约把 Stash cmd 312 放「面板与工具」，则同步把 `verify-panels.py`/`verify-startmenu.py` 更新为 **14 项**并在 `CONTRACT-PASS2B-RESULT.md` 写明。
14. **所有实机 GUI 测试**：必须包在 `E:/CodingXM/Tidebar/.collab/gui_run.py` 互斥锁内（禁止锁外 `taskkill /IM tidebar.exe`、禁止锁外启动 `tidebar.exe`、禁止嵌套 `gui_run.py`）。
