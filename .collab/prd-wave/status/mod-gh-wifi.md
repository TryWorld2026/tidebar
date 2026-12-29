# status/mod-gh-wifi — 补缺 Worker W3（X-10 GitHub feed + D-02/X-08 Wi-Fi 安全计划模型）

- 日期：2026-12-29
- 工作树：`C:\Users\18225\orca\workspaces\Tidebar\mod-gh-wifi`
- 分支：`TryWorld2026/mod-gh-wifi`
- 基线：`main @ 5612171`
- Commits：
  - `565a5f2` feat(x10): GitHub public Atom feed host-locked fetcher and heat model
  - `a23098c` feat(x08): Wi-Fi profile XML builder and safe connect/Bluetooth plan model
  - `6a9593f` fix(bridge): lower output buffers as mut [u8] slices for host calls
- 工作树状态：`git status --short` 为空；未修改 `package.blood`、`src/main.blood`、任何已有源码文件；未触碰主工作树 git。

## 交付文件（6 个新文件）

1. `win/github_feed.cpp` — 独立自包含 TU；`tb_gh_valid_user` / `tb_gh_build_url` / `tb_gh_fetch`；仅 `winhttp.lib`；锁定 `https://github.com/<user>.atom`（PRD X-10 原文），HTTPS/443/host/path 复核，无凭据、禁重定向、3s 超时、256KB 上限、句柄 RAII。
2. `src/github_feed_bridge.blood` — `tidebar.bridge_gh.Native` FFI 声明（u64 输入；`mut out: [u8]` 输出；不被测试 import）。
3. `src/github_feed.blood` — 纯模型：用户名/URL 镜像、Atom XML 解析（实体/CDATA/大小写/属性顺序/缺字段跳过/50 条上限）、`parse_iso_day`、30 天热力格 `heat_cells`（0..4 等级）、`summary_text`、`honesty_note`；23 个单测。
4. `win/wifi_connect.cpp` — 纯内存 WLANProfile XML 构建 TU；`tb_wfc_build_profile_xml`；仅 WPA2PSK/WPA3SAE/open，企业认证拒绝；XML 转义；控制字节拒绝；canary 安全；零系统调用（源码无 Wlan*/ShellExecute/CreateProcess/system/netsh）。
5. `src/wifi_connect_bridge.blood` — `tidebar.bridge_wfc.Native` FFI 声明（u64 输入；`mut out: [u8]` 输出；不被测试 import）。
6. `src/wifi_connect.blood` — 纯模型：SSID/密码校验、掩码 `PassBox` + `clear_secret`/`passbox_submit`、`plan_connect`/`plan_disconnect`、`bt_plan` 安全跳转、蓝牙状态/电量文案；25 个单测。

契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-M03-M11-GH-WIFI.md`（含全部逐字 pub 签名、C++ ABI/错误码、`package.blood` 追加项、宿主接线片段、安全红线、诚实覆盖）。

## 验证结果

### Blood

- `PYTHONUTF8=1 blood check` → `ok: check`
- `PYTHONUTF8=1 blood test -k github_feed` →
  `ok listed=0 picked=23 executed=23 passed=23 failed=0 skipped=0 refused=0`（要求 ≥18，测试名全部含 `github_feed`）
- `PYTHONUTF8=1 blood test -k wifi_connect` →
  `ok listed=0 picked=25 executed=25 passed=25 failed=0 skipped=0 refused=0`（要求 ≥20，测试名全部含 `wifi_connect`）

### C++ 探针（`D:/18225/Temp/gh-wifi/`，无外网、无 GUI、无系统副作用）

- `gh_probe.cpp` + `win/github_feed.cpp`（`cl /std:c++20 /O2 /EHsc /utf-8 ... /link winhttp.lib`）：
  **`PASS_COUNT=49 FAIL_COUNT=0`**，退出码 0。
  - 覆盖 valid_user 合法/非法（39/40 边界、`a--b`、`-ab`、`ab-`、`/`、空格、`..`、`%2e%2e`、中文、嵌入/尾随 NUL、空/null）；build_url 精确字符串 + NUL + 前后 canary + 容量不足不写；fetch 仅测非法用户名/参数错误（均不建连，合法用户名不访问外网）。
- `wfc_probe.cpp` + `win/wifi_connect.cpp`（无附加 lib）：
  **`PASS_COUNT=77 FAIL_COUNT=0`**，退出码 0。
  - 覆盖 WPA2/WPA3/open XML 内容与 schema 头、`&<>"'` 转义、hex SSID、中文 SSID 30/33 字节边界、密码长度 8/63 边界、控制字符/非 ASCII/空格/符号、WPA2ENT/WPA3ENT/802.1X/EAP/大小写/空格/NUL auth 拒绝、open 空密码与带密码拒绝、null 指针、canary 保护（cap=need 拒绝且整缓冲不动；cap=need+1 仅写 need+1）、精确返回字节数与 NUL。
- 静态扫描（`run_probe.py`）：**`CHECKS_TOTAL=60 CHECKS_PASS=60 CHECKS_FAIL=0`**
  - `win/github_feed.cpp`：无 `http://` / `authorization` / `cookie` / `token`；唯一 `://` host 是 `github.com`；含 `WinHttpSetTimeouts`、`WINHTTP_OPTION_REDIRECT_POLICY_NEVER`、`INTERNET_SCHEME_HTTPS`、`WinHttpCrackUrl`、`WINHTTP_FLAG_SECURE`、`262144`。
  - `github_feed.obj`：无 ASCII/宽字符 `http://`/`authorization`/`cookie:`/`token`；宽字符无 `api.github.com`/`evil`/`example.com`；含宽字符 `github.com`。备注：MSVC `/GS` 符号表含 `__security_check_cookie` 符号名（非字符串字面量/请求头，源码无任何 cookie 字面量）。
  - `win/wifi_connect.cpp`：无 `WlanConnect`/`WlanDisconnect`/`WlanSetProfile`/`ShellExecute`/`CreateProcess`/`WinExec`/`system(`/`netsh`/`wlanapi`/`windows.h`/`CreateRemoteThread`/`LoadLibrary`；`wifi_connect.obj` 无相关符号。
- 生产风格编译检查：`cl /c /std:c++20 /O2 /DNDEBUG /DWINRT_LEAN_AND_MEAN` 两 TU 通过（仅 C4530 异常展开提示，与现有 `net_winhttp.cpp` 同类）。
- 探针源码 + `probe_report.txt` / `probe_run.log` 保留在 `D:/18225/Temp/gh-wifi/`；exe/obj/lib/exp/bat 已清理。

## 需要协调者/集成 worker 处理

1. `package.blood` `c_sources` 追加：`"win/github_feed.cpp"`、`"win/wifi_connect.cpp"`；`libs` **无需新增**（`winhttp` 已在现有 libs；wifi TU 无 Windows API/额外 lib）。
2. 按契约 §2.4 / §4.3 接线 `main.blood`（`provide` + `needs` + 隐私门禁 + 配置字段/设置页 + UI）；本 worker 未登记新 `panel_id` 或菜单 cmd。
3. X-10：GitHub 岛默认隐藏/不联网；`github_enabled` 默认 false，`privacy_cfg.NET_GITHUB_FEED` 默认 0；仅显式开启+合法用户名+低频刷新时调用 fetch；点击打开 `profile_url` 仅在用户点击时。
4. D-02/X-08：受控 `WlanSetProfile/WlanConnect/WlanDisconnect`、蓝牙枚举/配对/连接真实实现、`panel_wifi`/快捷设置 UI 接入由后续集成完成；测试绝不真实连断网络/蓝牙/打开设置。

## 遗留风险 / 诚实边界

- GitHub：自动化未访问真实 `github.com`（探针明确禁止外网）；真实 Atom 响应形态仅用本地 fixture 验证（已模拟 GitHub feed 级 link、entry、content HTML 转义、media:thumbnail、author）；真实联网需用户开启后实机确认。Atom 是最近公开活动流，**不是官方 contributions 总数**，已用 `honesty_note()` 与摘要「公开动态」口径诚实标注。
- Wi-Fi：`win/wifi_connect.cpp` 只生成 XML，不执行连接；Windows 对各认证类型 profile 的实机兼容性（WPA2/WPA3/open、`connectionMode=manual`、`WlanSetProfile(..., WLAN_PROFILE_USER, ...)` 叠加已有 profile 时的覆盖策略）需在有硬件环境由宿主流程验证。企业 802.1X 刻意不做本地 profile，统一跳 `ms-settings:network-wifi`。
- 蓝牙：仅安全计划与文案模型，未做 `Windows.Devices.Enumeration` 设备/电量读取与 WinRT Radio 开关（既有 `win/sys_ext.cpp` 已有 Radio 能力，可复用）。
- 静态扫描备注：obj 符号名 `__security_check_cookie` 会被朴素 `grep cookie` 命中，属于编译器 /GS 符号而非字符串字面量；如需 CI 扫描请筛 `Cookie:`/宽字符或仅扫描源码/`.rdata` 字符串，避免误报。
- 未触碰 M3 D-02/X-08 既有受限口径（亮度 DDC/CI、IPolicyConfig、电源方案、无电池等）；未运行 `blood build`、未启动 `tidebar.exe`、未跑 GUI 门禁。
