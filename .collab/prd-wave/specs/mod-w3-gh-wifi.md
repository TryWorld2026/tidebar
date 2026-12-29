# 补缺 Worker W3：GitHub 公开贡献 feed（X-10）+ Wi-Fi 安全计划模型（D-02/X-08 部分）

先读并严格遵守：`E:/CodingXM/Tidebar/.collab/prd-wave/MODULE-WORKER-RULES.md`。
再读 `E:/CodingXM/Tidebar/.collab/prd-wave/PRD-MODULE-ACCEPTANCE.md` 中 `## X-10`、`## D-02`、`## X-08` 原文。也读 `E:/CodingXM/Tidebar/docs/verify/decisions.md` 和 `E:/CodingXM/Tidebar/.collab/prd-wave/PRD-50-COVERAGE-MAP.md` 中 U-11、U-05、U-13 建议口径。

## 允许新建的文件（严格只这 5 个，禁止改任何已有文件，禁止改 `package.blood`）
1. `win/github_feed.cpp`（独立自包含 TU，只用 `winhttp`（已在 `package.blood` `libs` 里）+ `kernel32` 等基础库）
2. `src/github_feed_bridge.blood`（仅 FFI 声明，不被纯模型/测试 import）
3. `src/github_feed.blood`（纯模型：Atom XML 解析 + 贡献热力格/摘要，≥ 18 单测，测试名含 `github_feed`）
4. `win/wifi_connect.cpp`（独立自包含 TU，只用 `kernel32`/`user32`/`ole32` 等基础库，**只做字符串与内存构建，绝不执行网络命令**）
5. `src/wifi_connect.blood`（纯模型：SSID/profile 校验、XML 转义、命令计划、蓝牙安全计划模型，≥ 20 单测，测试名含 `wifi_connect`）

（可选需要的话再加 `src/wifi_connect_bridge.blood` 纯 FFI 声明，同样不被测试 import。）

## 模块 1：GitHub 公开活动 feed（X-10，按 PRD 原文与 U-11 推荐用 Atom `https://github.com/<user>.atom`）
先读 `docs/PRD.md` 里 X-10 行全文（也在 `PRD-MODULE-ACCEPTANCE.md`）确认 PRD 写的是 `.atom` 还是 `api.github.com`：如果 PRD 原文明确提 `.atom` 或两者之一，以 PRD 原文列出的端点为准，host 严格锁死在 PRD 允许的 GitHub 域（`github.com` 或 `api.github.com`），在契约里写明依据。
- `win/github_feed.cpp` 导出（`extern "C"`，Blood 参数用 `u64 ptr_addr, u64 byte_len` 风格，参考 `win/net_winhttp.cpp` 写法先读它）：
  - `int32_t tb_gh_valid_user(uint64_t user_addr, uint64_t user_len)`：GitHub 用户名严格规则 `1..39` 字符、仅 `[A-Za-z0-9-]`、不以 `-` 开头或结尾、不含连续 `--`（GitHub 规则），合法返回 1，非法返回 0。返回 0 时上层绝不发网络请求。
  - `int32_t tb_gh_build_url(uint64_t user_addr, uint64_t user_len, uint64_t out_addr, uint64_t out_cap)`：仅当 `tb_gh_valid_user` 为 1 时写入 `https://github.com/<user>.atom`（或按 PRD 的固定 host 路径）到 out buffer，返回字节长度；非法参数或容量不足返回负数错误码。**源码字符串与二进制静态字面量中禁止出现 `http://`、非 GitHub host、`Authorization`、`token`、Cookie**（自己写脚本 grep 验证）。
  - `int32_t tb_gh_fetch(uint64_t user_addr, uint64_t user_len, uint64_t out_addr, uint64_t out_cap)`：先校验 user；用 WinHTTP `WinHttpOpen`（超时 `WinHttpSetTimeouts` connect/send/recv 均 ≤ 3000ms）、`WinHttpCrackUrl` 强制 `INTERNET_SCHEME_HTTPS` 且端口 443、host 精确等于 `"github.com"`（或选定 GitHub host）否则拒绝；请求头**不带任何 Authorization/Cookie**；禁用自动跨域重定向（`WinHttpSetOption` 关 `WINHTTP_OPTION_REDIRECT_POLICY` 或在重定向时拒绝非 200）——简单做法：对 3xx 状态码直接返回特定负码（不重定向跟随）以防跳到外站；`WinHttpQueryHeaders` 检查状态码必须 200；`Content-Length` 若 > 262144 拒绝；循环 `WinHttpReadData` 累计超过 262144 字节立即停止并返回错误（防内存撑爆）；写满 `out_cap` 留 NUL 结尾；用完句柄全部 `WinHttpCloseHandle` 零泄漏。返回读到的字节数，失败返回负错误码。
- `src/github_feed_bridge.blood`：读 `src/*_bridge.blood` 现有语法（如 `src/net_audio_bridge.blood`），声明上述 `tb_gh_*` 的 Blood 外部函数（库名 `"github_feed"` 或与项目 bridge 库名惯例一致——**务必先读 2 个现有 bridge 文件确认 `extern` 声明格式与 lib 字段含义**，写进契约）。
- `src/github_feed.blood`（纯模型，不 import bridge）：
  - 解析 Atom `<entry>` 列表（`title`、`updated` ISO 时间、`link href`、`id`）为纯结构列表 `parse_atom(xml: str) -> Vec<FeedItem>`（处理 XML 转义 `&amp;` `&lt;` `&gt;` `&quot;` `&#39;`、CDATA `<![CDATA[...]]>`、大小写/属性顺序、缺字段跳过；限制最多解析 50 条防异常大输入）。
  - 从公开事件/Atom 文本聚合最近 N 天（默认 30 天格子或 PRD 指定）的贡献热力格模型 `heat_cells(items, now_epoch_sec, days)` → 每天计数桶与 0..4 强度等级（注意 Atom 是活动流而非贡献日历：契约里**诚实注明** Atom feed 给出的是最近公开活动条数与日期分布，非 GitHub 官方 contributions 总数；若 PRD 写的是「公开贡献 feed」请读 PRD X-10 验收列允许的数据源再对齐）。提供 `summary_text(count_today, total_7d)` 文案。
  - `parse_iso_day(s: str) -> i64`（UTC 日期转 epoch 日或秒，纯 Blood 实现并测已知日期）。
- C++ 探针（放 `D:/18225/Temp/gh-wifi/`）：
  - **绝不联网调用 `tb_gh_fetch` 真实 GitHub URL**（若测 `tb_gh_fetch` 网络失败分支，只测非法用户名直接返回参数错误码 `rc<0` 且不建连！合法用户名的 fetch 不测外网）。
  - 测 `tb_gh_valid_user`（合法 `"octocat"`、单字符 `"a"`、非法空、40 字符超长、`"a--b"` 连续双连字符、`"-ab"`、`"ab-"`、含 `/` 或空格或 `..` 路径穿越 `"%2e%2e"`、中文用户名返回 0、含 NUL 字节边界）。
  - 测 `tb_gh_build_url` 输出精确字符串、容量不足返回负码不溢出（前后写 canary 字节校验缓冲保护）。
  - 静态扫描 `win/github_feed.cpp` 源码确认无 `http://`、无 `Authorization` 请求头名、无 `Cookie:`。
  - 链接 `winhttp.lib` 编译运行探针全绿。

## 模块 2：Wi-Fi 安全计划模型（D-02 / X-08 中的 Wi-Fi 密码加入与断开；蓝牙只读/安全跳转）
先读 `src/panel_wifi.blood`、`src/net_audio_bridge.blood` 或 `win/sys_ext.cpp` 里现有 WLAN 扫描能力（避免重复造扫描，宿主可直接用已有 WLAN 扫描结果；M3 结论要求「企业 802.1X 不做跳设置；测试绝不真实连断用户网络」）。
- `win/wifi_connect.cpp` 只导出纯内存构建函数（**绝不调用 `WlanConnect`、`WlanDisconnect`、`ShellExecute` 或 `system`/`CreateProcess` 执行 netsh**）：
  - `int32_t tb_wfc_build_profile_xml(uint64_t ssid_addr, uint64_t ssid_len, uint64_t pass_addr, uint64_t pass_len, uint64_t auth_addr, uint64_t auth_len, uint64_t out_addr, uint64_t out_cap)`：输入 SSID、密码（可空=开放网络）、认证类型（仅允许 `"WPA2PSK"`、`"WPA3SAE"`、`"open"`，其它字符串一律拒绝返回负码——**不支持 802.1X/企业认证**）；做 XML 特殊字符转义（`&` `<` `>` `"` `'`）与非法控制字符拒绝；WPA2/WPA3 密码长度必须为 8..63 ASCII 字符（否则返回特定错误码）；生成合法 WLAN profile XML（`WLANProfile` schema，hex SSID 可选）写入 `out`，返回字节数。
  - `int32_t tb_wfc_escape_xml(...)` 或内部测试经 profile XML 验证转义正确性。
- `src/wifi_connect.blood`（纯模型，不 import 新 bridge）：
  - `ssid_valid(ssid)`（UTF-8 非空、≤ 32 字节按 Wi-Fi 规范或 1..32 字符保守规则写明并测试中文 SSID）、`pass_valid_for_auth(pass, auth_kind)`。
  - 密码框输入状态机（掩码显示、明文临时查看标志仅在会话内存、提交后立即清空密码缓冲模型 `clear_secret` 把字符串字段置空）。
  - 连接计划 `plan_connect(ssid, auth_kind, open_network_only)`：企业认证（`WPA2ENT`/`WPA3ENT`/802.1X）返回 `PLAN_OPEN_SETTINGS`（跳转 `ms-settings:network-wifi` 并给提示文案），普通 WPA2/WPA3/开放返回 `PLAN_PROFILE_CONNECT`（profile XML 由 C++ 生成，宿主在用户点击确认后调用受控流程；plan 里 `requires_user_confirm = true`）。
  - 断开计划 `plan_disconnect()`：返回 `PLAN_DISCONNECT_CONFIRM`（必须用户确认，测试绝不执行）。
  - 蓝牙安全计划 `bt_plan(action_kind)`：读 PRD X-08 蓝牙配对要求，配对/连接需要系统确认的动作一律返回打开 Windows 蓝牙设置 `ms-settings:bluetooth`（或系统「添加蓝牙设备」向导 URI）的安全计划，绝不模拟未经授权配对；提供状态/电量文案格式化模型供面板展示。
- C++ 探针在 Temp 目录编译 `wifi_connect.cpp`（纯内存 buffer 断言 XML 内容含转义后的 SSID、密码长度 7 位拒绝、9 位通过、`<>&"` 转义、非法 auth 拒绝、canary 越界保护、密码长度 0 配合开放网络模式合法）；全绿退出码 0，零系统调用副作用。

完成后写 `E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-M03-M11-GH-WIFI.md` 与 `status/mod-gh-wifi.md`，commit 自己分支。契约中写清 `package.blood` `c_sources` 需要追加 `"win/github_feed.cpp"` 和 `"win/wifi_connect.cpp"`（libs 已全在现有 `libs` 列表内，无需新增——核实后写明）。
