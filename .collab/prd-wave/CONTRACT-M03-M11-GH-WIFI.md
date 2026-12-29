# CONTRACT-M03-M11-GH-WIFI — 补缺 Worker W3：GitHub 公开贡献/活动 feed（X-10）+ Wi-Fi 安全计划模型（D-02/X-08 部分）

- 日期：2026-12-29
- 分支：`TryWorld2026/mod-gh-wifi`（子工作树 `C:\Users\18225\orca\workspaces\Tidebar\mod-gh-wifi`）
- 基线：`main @ 5612171`
- Commits：
  - `565a5f2` feat(x10): GitHub public Atom feed host-locked fetcher and heat model
  - `a23098c` feat(x08): Wi-Fi profile XML builder and safe connect/Bluetooth plan model
  - `6a9593f` fix(bridge): lower output buffers as mut [u8] slices for host calls
- 新建文件（6 个，**未修改任何已有文件，未改 `package.blood`**）：
  1. `win/github_feed.cpp`
  2. `src/github_feed_bridge.blood`
  3. `src/github_feed.blood`
  4. `win/wifi_connect.cpp`
  5. `src/wifi_connect_bridge.blood`（任务书允许的可选纯 FFI 声明文件）
  6. `src/wifi_connect.blood`

---

## 0. 数据源与口径决策（X-10 GitHub）

- **PRD 原文依据**：`docs/PRD.md` X-10 行（第 160 行）明确写「从 GitHub 公开个人主页贡献图（公开 Atom 动态 feed `https://github.com/<user>.atom` 或公开 contributions 页面）获取公开贡献活动」；隐私矩阵（第 171 行）写数据去向为 `github.com/<user>.atom`。`src/privacy_cfg.blood` 的 `NET_GITHUB_FEED` 说明也写 `github.com/<用户名>.atom`。
- **本模块选定端点**：**仅 `https://github.com/<user>.atom`**，host 严格锁死 `github.com`，不使用 `api.github.com`（U-11 推荐口径，且不需要任何凭据/限流头）。
- **诚实口径**：Atom feed 是**最近公开活动流**（GitHub 只返回最近少量 entry），不是 GitHub 官方 contributions 日历/总数。因此热力格展示的是「公开动态按 UTC 日的条数分布（0..4 强度）」，摘要文案用「公开动态」而非「贡献」，`tidebar.github_feed.honesty_note()` 给出明确说明。`heat_cells` 默认 30 天、上限 90 天；空数据返回「近 7 天暂无公开动态」。
- **无任何明文凭据**：请求仅 `Accept: application/atom+xml` 头 + 固定 User-Agent `Tidebar/0.1 (github-feed)`；不发送 token/cookie/Authorization；不跟随重定向（3xx 拒绝）。源码与二进制静态字面量扫描已由临时探针脚本验证（见 §5）。

---

## 1. `src/github_feed.blood`（纯模型，无 FFI / 无 I/O，23 个单测）

namespace `tidebar.github_feed`

### 1.1 完整逐字公开签名

```blood
pub const FEED_HOST: str = "github.com"
pub const FEED_URL_PREFIX: str = "https://github.com/"
pub const FEED_URL_SUFFIX: str = ".atom"
pub const PROFILE_URL_PREFIX: str = "https://github.com/"
pub const PRODUCT_USER_AGENT: str = "Tidebar/0.1 (github-feed)"

pub const MAX_USER_BYTES: i32 = 39
pub const MAX_ITEMS: i32 = 50
pub const MAX_RESPONSE_BYTES: i64 = 262144
pub const DEFAULT_HEAT_DAYS: i32 = 30
pub const MAX_HEAT_DAYS: i32 = 90
pub const LEVEL_MAX: i32 = 4
pub const INVALID_DAY_SEC: i64 = -1
pub const SECS_PER_DAY: i64 = 86400

pub struct FeedItem {
    title: str
    updated: str   // trimmed ISO/RFC3339 timestamp as found in the feed
    link: str      // decoded href
    id: str
}

pub struct HeatGrid {
    counts: Vec<i32>   // activity items per UTC day, oldest first, today last
    levels: Vec<i32>   // 0..4 intensity per day (same length/order as counts)
}

pub fn valid_username(s: str) -> bool
pub fn feed_url(user: str) -> str
pub fn profile_url(user: str) -> str
pub fn parse_iso_day(s: str) -> i64
pub fn parse_atom(xml: str) -> Vec<FeedItem>
pub fn clamp_heat_days(days: i32) -> i32
pub fn heat_level(count: i32) -> i32
pub fn heat_cells(items: Vec<FeedItem>, now_epoch_sec: i64, days: i32) -> HeatGrid
pub fn count_today(items: Vec<FeedItem>, now_epoch_sec: i64) -> i32
pub fn total_last_days(items: Vec<FeedItem>, now_epoch_sec: i64, days: i32) -> i32
pub fn total_7d(items: Vec<FeedItem>, now_epoch_sec: i64) -> i32
pub fn summary_text(count_today: i32, total_7d: i32) -> str
pub fn honesty_note() -> str
```

### 1.2 行为要点

- `valid_username`：1..39 字节，仅 `[A-Za-z0-9-]`，不以 `-` 开头/结尾，不含 `--`；非法返回 false（与 C++ 规则镜像）。
- `feed_url`：非法用户名返回 `""`；合法返回 `https://github.com/<user>.atom`。`profile_url`：`https://github.com/<user>`（点击打开用）。
- `parse_iso_day`：接受 `YYYY-MM-DD`，或 `YYYY-MM-DD[Tt ]HH:MM...`（后续时间/时区不校验），转 **UTC 午夜 epoch 秒**；非法/越界/1970 年前返回 `-1`（`INVALID_DAY_SEC`）。
- `parse_atom`：
  - 大小写不敏感扫描 `<entry>`/`</entry>`；自闭合 `<entry/>` 忽略；最多返回 50 条；
  - 每条要求非空 `<title>`、`<updated>`、`<id>`、`<link href>`，且 `<updated>` 能通过 `parse_iso_day`；缺字段/坏日期整条跳过；
  - 内容解码：`&amp;` `&lt;` `&gt;` `&quot;` `&apos;`、十进制/十六进制数字字符引用（`&#39;` `&#x4E2D;` 等）、`<![CDATA[...]]>`（支持与普通文本混排）、`<!-- comment -->`；未知实体原样保留；
  - `<link>` 属性顺序/单双引号不敏感；优先 `rel="alternate"` 或省略 `rel`，否则取第一个非空 `href`；
  - 只解析 `<entry>` 内部，feed 级 `<link>` 不会混入。
- `heat_cells`：`days <= 0` → 30；`> 90` → 90；`counts`/`levels` 长度 = days，索引 0 为最早一天，最后一项为 `now_epoch_sec` 所在 UTC 日；窗口外/无法解析日期的项被忽略；`now_epoch_sec <= 0` 返回全 0。
- `heat_level`：`<=0`→0，`1`→1，`2..3`→2，`4..6`→3，`>=7`→4。
- `summary_text(count_today, total_7d)`：负数按 0；两者都 0 返回 `近 7 天暂无公开动态`；否则 `今日 N 条公开动态 · 近 7 天 M 条`。
- `honesty_note()`：说明 Atom 动态流不是官方贡献总数。

### 1.3 单测

- 23 个 test，全部以 `"github_feed ..."` 开头；`PYTHONUTF8=1 blood test -k github_feed` → `ok listed=0 picked=23 executed=23 passed=23 failed=0 skipped=0 refused=0`。

---

## 2. `win/github_feed.cpp` + `src/github_feed_bridge.blood`

### 2.1 C++ `extern "C"` 签名（独立自包含 TU，不 include `native.h`）

```cpp
__declspec(dllexport) int32_t tb_gh_valid_user(uint64_t user_addr, uint64_t user_len);
__declspec(dllexport) int32_t tb_gh_build_url(uint64_t user_addr, uint64_t user_len,
                                              uint64_t out_addr, uint64_t out_cap);
__declspec(dllexport) int32_t tb_gh_fetch(uint64_t user_addr, uint64_t user_len,
                                          uint64_t out_addr, uint64_t out_cap);
```

- 参数约定：`*_addr` 是内存地址、`*_len` 是**字节长度**（不是字符数）；`out_addr/out_cap` 是调用方缓冲区地址与容量（含尾部 NUL 预留）。
- `tb_gh_valid_user`：合法返回 1，非法返回 0（含空、>39、`-` 开头/结尾、`--`、`/`、空格、`.`、`%`、非 ASCII、控制字节、嵌入 NUL；`addr==0` 且 `len>0` 返回 0）。
- `tb_gh_build_url`：
  - 成功：仅当用户名合法；写入 `https://github.com/<user>.atom` 并在 `out[need] = 0`，返回字节数 `need`（不含 NUL）；要求 `out_cap >= need + 1`。
  - 错误：`-1` 用户名/指针非法（不写 out）；`-2` `out_addr==0` 或 `out_cap==0`；`-3` 容量不足（不写 out，调用方缓冲完全不动）。
- `tb_gh_fetch`：
  - 先校验用户名与输出参数，**非法用户名/空指针直接返回，绝不发起任何 WinHTTP 连接**；
  - 内部构造 URL 并用 `WinHttpCrackUrl` 复核：`INTERNET_SCHEME_HTTPS`、端口 443（允许 WinHttpCrackUrl 对无显式端口返回 0 或 443）、host 精确 `github.com`、path 精确 `/<user>.atom`、无 query/fragment；
  - `WinHttpOpen`（UA `Tidebar/0.1 (github-feed)`）+ `WinHttpSetTimeouts` 连接/发送/接收各 3000ms（session 与 request 均设置）；
  - 请求头仅 `Accept: application/atom+xml`；**不携带任何凭据/授权头**；
  - `WinHttpSetOption(WINHTTP_OPTION_REDIRECT_POLICY_NEVER)` 关闭自动重定向；状态码 3xx → 特定负码 `-12`（不跟随）；仅接受 200；
  - `Content-Length` 若存在且 `> 262144` → `-13`；若 `Content-Length + 1 > out_cap` → `-14`；无 Content-Length（chunked）时循环 `WinHttpQueryDataAvailable`/`WinHttpReadData` 累计限制 `<= 262144`，超出 → `-13`；超过 `out_cap - 1` → `-14`；
  - 成功：`out[total] = 0`，返回 body 字节数（不含 NUL）；所有 WinHTTP 句柄 RAII `WinHttpCloseHandle` 零泄漏。
  - 错误码全表：
    | 码 | 含义 |
    |---:|---|
    | `-1` | 用户名非法（未发网络请求） |
    | `-2` | `out_addr==0` 或 `out_cap < 2` |
    | `-3` | WinHTTP session open 失败 |
    | `-4` | connect 失败 |
    | `-5` | request 创建失败 |
    | `-6` | send/receive 失败 |
    | `-7` | HTTP 状态非 200（且非 3xx） |
    | `-8` | 读 body 失败 |
    | `-9` | 超时 |
    | `-10` | URL/host/scheme/path 复核失败 |
    | `-11` | 内部错误（如重定向策略设置失败） |
    | `-12` | 3xx 重定向被拒绝 |
    | `-13` | 响应超过 262144 字节 |
    | `-14` | 输出缓冲区不足 |
- 静态字面量：仅出现 `https://github.com/` 前缀与 `github.com` host；无 `http://`、无 `Authorization`、无 `token`、无 `Cookie`（`win/github_feed.cpp` 全 ASCII）。

### 2.2 `src/github_feed_bridge.blood` 原文（可整段复制）

```blood
namespace tidebar.bridge_gh

extern service Native {
    fn valid_user(user_addr: u64, user_len: u64) -> i32 = "tb_gh_valid_user";
    fn build_url(user_addr: u64, user_len: u64, mut out: [u8]) -> i32 = "tb_gh_build_url";
    fn fetch(user_addr: u64, user_len: u64, mut out: [u8]) -> i32 = "tb_gh_fetch";
}
```

- 语法依据：现有 `src/shot_burn_bridge.blood` / `src/net_audio_bridge.blood` / `src/weather_bridge.blood` 均为 `namespace tidebar.bridge_*` + `extern service Native { fn ... = "tb_..." }`；**没有独立 lib 字段**——C 源通过 `package.blood` 的 `c_sources` 编入同一个 exe，`.lib` 通过 `package.blood` 的 `libs` 列表提供。
- 输入字符串用 `u64 (addr,len)`（宿主由 `std.ffi.CStr.from_str(...)` 的 `as_ptr()/len()` 取得）；输出缓冲用 `mut out: [u8]`，Blood 降低为 `(out_addr, out_cap)` 两个 u64，与 C ABI 匹配，宿主可传 `std.bytes.Bytes.zeroed(cap)` / `Vec.zeroed_u8(cap)`。

### 2.3 `package.blood` 需要追加（协调者/集成 worker 执行）

- `c_sources` 追加两项：`"win/github_feed.cpp"`、`"win/wifi_connect.cpp"`。
- `libs` **无需新增**：`winhttp` 已在现有 `libs` 中（`"winhttp"`，即 `winhttp.lib`）；`win/wifi_connect.cpp` 只用 C++ 标准头 `<cstdint>/<cstddef>/<cstring>/<string>`，不调用任何 Windows API，无需新 `.lib`。`ffi.symbols: ["tb_*"]` 已覆盖 `tb_gh_*` / `tb_wfc_*`。
- 两个 `*_bridge.blood` 不被任何纯模型或单测 import；测试不会因 `package.blood` 尚未编入新 `.cpp` 而链接失败。

### 2.4 宿主接线指导（GitHub，建议直接粘贴；未改 `main.blood`）

1. `main()` `provide` 链最内层（`tidebar.bridge_power.Native` 之后）加一层：

```blood
provide { tidebar.bridge_gh.Native } {
    return run_app()
}
```

2. `run_app` 的 `needs { ... }` 追加：`tidebar.bridge_gh.Native`（以及已有的 `std.mem.Arena`）。

3. 刷新 helper（仅当用户显式开启且隐私门禁允许时调用；默认关闭零请求）：

```blood
priv fn github_feed_refresh(user: str) -> str
    needs { tidebar.bridge_gh.Native, std.mem.Arena } {
    if !tidebar.github_feed.valid_username(user) { return "" }
    let cu = std.ffi.CStr.from_str(user) catch { std.Malformed {} => c"" }
    if tidebar.bridge_gh.Native.valid_user(cu.as_ptr(), cu.len()) != 1 { return "" }
    // 262144 body + 1 NUL
    let buf = std.bytes.Bytes.zeroed(262145)
    let n = tidebar.bridge_gh.Native.fetch(cu.as_ptr(), cu.len(), mut buf)
    if n <= 0 { return "" }
    std.text.from_utf8_lossy(buf.view_range(0, n.to_u64()))
}
```

4. 调用处必须同时满足三个条件（缺一不可）：

```blood
// cfg: settings.json 新增 github_enabled: bool（默认 false）、github_user: str
// priv: privacy_cfg 从 privacy.json 加载（NET_GITHUB_FEED 默认 0）
if cfg.github_enabled
    && tidebar.privacy_cfg.is_net_allowed(priv, tidebar.privacy_cfg.NET_GITHUB_FEED)
    && tidebar.github_feed.valid_username(cfg.github_user) {
    // 仅在开启且合法时、按低频（建议 10–15 分钟）刷新；关闭时绝不调用 fetch
    let xml = github_feed_refresh(cfg.github_user)
    if std.text.len(xml) > 0 {
        let items = tidebar.github_feed.parse_atom(xml)
        // now = 现有时间来源（如 tidebar.bridge.Win.unix_now()）
        let now = tidebar.bridge.Win.unix_now()
        let grid = tidebar.github_feed.heat_cells(items, now, tidebar.github_feed.DEFAULT_HEAT_DAYS)
        let summary = tidebar.github_feed.summary_text(
            tidebar.github_feed.count_today(items, now),
            tidebar.github_feed.total_7d(items, now))
        // island 画微型热力格 grid.levels/grid.counts + summary；空态显示引导开启文字
    }
}
```

5. 点击岛：仅用户点击时用既有浏览器/URL 打开器打开 `tidebar.github_feed.profile_url(cfg.github_user)`（`https://github.com/<user>` 即公开主页/贡献图页）；无用户名/非法时不打开。悬停/设置页显示 `honesty_note()`。
6. 默认关闭约束：`github_enabled` 默认 false、`NET_GITHUB_FEED` 默认 0，且 `privacy_cfg.master_block` 默认 1；**默认状态不得调用 `fetch`**，不得在 Bar 上渲染 GitHub 岛（避免破坏 `m0_gate` 19/19 基线）。本 worker 未登记任何新 `panel_id` / 菜单 cmd；建议新增设置项名 `github_enabled` / `github_user` 由协调者分配 UI。

---

## 3. `src/wifi_connect.blood`（纯模型，无 FFI / 无 I/O，25 个单测）

namespace `tidebar.wifi_connect`

### 3.1 完整逐字公开签名

```blood
pub const AUTH_WPA2PSK: i32 = 0
pub const AUTH_WPA3SAE: i32 = 1
pub const AUTH_OPEN: i32 = 2
pub const AUTH_UNKNOWN: i32 = -1

pub const AUTH_STR_WPA2PSK: str = "WPA2PSK"
pub const AUTH_STR_WPA3SAE: str = "WPA3SAE"
pub const AUTH_STR_OPEN: str = "open"

pub const SSID_MAX_BYTES: i32 = 32
pub const SSID_MIN_BYTES: i32 = 1
pub const PASS_MIN_LEN: i32 = 8
pub const PASS_MAX_LEN: i32 = 63

pub const PASS_OK: i32 = 0
pub const PASS_ERR_SHORT: i32 = 1
pub const PASS_ERR_LONG: i32 = 2
pub const PASS_ERR_CHAR: i32 = 3
pub const PASS_ERR_NOT_EMPTY: i32 = 4
pub const PASS_ERR_AUTH: i32 = 5

pub const PLAN_NONE: i32 = 0
pub const PLAN_PROFILE_CONNECT: i32 = 1
pub const PLAN_OPEN_SETTINGS: i32 = 2
pub const PLAN_DISCONNECT_CONFIRM: i32 = 3
pub const PLAN_REJECT: i32 = 4

pub const WIFI_SETTINGS_URI: str = "ms-settings:network-wifi"
pub const BT_SETTINGS_URI: str = "ms-settings:bluetooth"

pub const BT_ACTION_PAIR: i32 = 0
pub const BT_ACTION_CONNECT: i32 = 1
pub const BT_ACTION_DISCONNECT: i32 = 2
pub const BT_ACTION_REMOVE: i32 = 3
pub const BT_ACTION_TOGGLE_RADIO: i32 = 4
pub const BT_ACTION_SETTINGS: i32 = 5

pub struct Plan {
    action: i32
    requires_user_confirm: bool
    settings_uri: str
    message: str
}

pub struct PassBox {
    secret: str
    revealed: bool   // temporary plaintext view flag (session memory only)
}

pub fn auth_from_str(auth: str) -> i32
pub fn auth_name(kind: i32) -> str
pub fn is_enterprise_auth(auth: str) -> bool
pub fn ssid_valid(ssid: str) -> bool
pub fn pass_valid_for_auth(pass: str, auth: str) -> bool
pub fn pass_validate_by_auth(pass: str, auth: str) -> i32
pub fn pass_validate(pass: str, auth_kind: i32) -> i32
pub fn passbox_new() -> PassBox
pub fn passbox_display(b: PassBox) -> str
pub fn passbox_append(mut b: PassBox, text: str) -> PassBox
pub fn passbox_backspace(mut b: PassBox) -> PassBox
pub fn passbox_toggle_reveal(mut b: PassBox, on: bool) -> PassBox
pub fn passbox_secret(b: PassBox) -> str
pub fn clear_secret(mut b: PassBox) -> PassBox
pub fn passbox_submit(mut b: PassBox, auth: str) -> i32
pub fn plan_connect(ssid: str, auth_kind: str, open_network_only: bool) -> Plan
pub fn plan_disconnect() -> Plan
pub fn bt_plan(action_kind: i32) -> Plan
pub fn bt_status_text(connected: bool) -> str
pub fn bt_radio_text(radio_on: i32) -> str
pub fn bt_battery_text(pct: i32) -> str
pub fn bt_row_subtitle(connected: bool, battery_pct: i32) -> str
```

### 3.2 行为要点

- `auth_from_str` / `auth_name`：精确映射 `"WPA2PSK"`↔0、`"WPA3SAE"`↔1、`"open"`↔2；其它（含大小写不同、带空格、企业认证）→ `AUTH_UNKNOWN` / `""`。
- `is_enterprise_auth`：大小写不敏感识别 `WPA2ENT`、`WPA3ENT`、`802.1X`、`EAP`、含 `enterprise` / `wpa2-e` / `wpa3-e` 等 → true。
- `ssid_valid`：1..32 UTF-8 字节，无 ASCII 控制字节（`<0x20`、`0x7F`）；中文 SSID 按 UTF-8 字节数限制（10 个汉字=30 字节通过，11 个=33 字节拒绝）。
- `pass_valid_for_auth` / `pass_validate` / `pass_validate_by_auth`：
  - `WPA2PSK`/`WPA3SAE`：长度 8..63 的可打印 ASCII（0x20..0x7E），无控制/非 ASCII；
  - `open`：必须空密码（长度 0）；
  - 其它 auth：`PASS_ERR_AUTH`；
  - 详细码：`PASS_OK=0`、`PASS_ERR_SHORT=1`、`PASS_ERR_LONG=2`、`PASS_ERR_CHAR=3`、`PASS_ERR_NOT_EMPTY=4`、`PASS_ERR_AUTH=5`。
- `PassBox`：`secret` 仅会话内存；`passbox_display` 默认每 Unicode 标量输出一个 `•`（U+2022），`revealed=true` 时临时显示明文；`passbox_append`/`passbox_backspace` 支持 UTF-8 边界；`passbox_secret` 取副本；`clear_secret` 清空 `secret` 与 `revealed`；`passbox_submit` 校验后**无论结果都清空**并返回校验码。
- `plan_connect(ssid, auth_kind, open_network_only)`：
  - 非法 SSID → `PLAN_REJECT`（`requires_user_confirm=false`, `settings_uri=""`）；
  - 企业认证（`is_enterprise_auth`）→ `PLAN_OPEN_SETTINGS`（`requires_user_confirm=true`、`settings_uri="ms-settings:network-wifi"`、提示企业认证需在 Windows 设置完成）；
  - `WPA2PSK` / `WPA3SAE`：`open_network_only==true` → `PLAN_REJECT`（仅允许开放网络提示）；否则 → `PLAN_PROFILE_CONNECT`（`requires_user_confirm=true`、`settings_uri=""`，提示文案含 WPA2-PSK / WPA3-SAE 且密码不写入日志/配置）；
  - `open` → `PLAN_PROFILE_CONNECT`（`requires_user_confirm=true`，无需密码）；
  - 未知 auth → `PLAN_OPEN_SETTINGS`（降级跳 `ms-settings:network-wifi`）。
- `plan_disconnect()`：`PLAN_DISCONNECT_CONFIRM`、`requires_user_confirm=true`、`settings_uri=""`、提示需确认，绝不自动断开。
- `bt_plan(action_kind)`：配对/连接/断开/移除/开关/设置/未知一律 `PLAN_OPEN_SETTINGS`、`requires_user_confirm=true`、`settings_uri="ms-settings:bluetooth"`、各自中文提示；绝不自动配对/连接/断开。
- 蓝牙展示：`bt_status_text`（已连接/未连接）、`bt_radio_text`（>0 已开启 / 0 已关闭 / <0 未知）、`bt_battery_text`（<0 电量未知、>100 钳到 100%）、`bt_row_subtitle`（连接时「已连接 · 电量 x% / 电量未知」，未连接只显示「未连接」）。

### 3.3 单测

- 25 个 test，全部以 `"wifi_connect ..."` 开头；`PYTHONUTF8=1 blood test -k wifi_connect` → `ok listed=0 picked=25 executed=25 passed=25 failed=0 skipped=0 refused=0`。

---

## 4. `win/wifi_connect.cpp` + `src/wifi_connect_bridge.blood`

### 4.1 C++ `extern "C"` 签名（纯内存构建 TU，零系统调用）

```cpp
__declspec(dllexport) int32_t tb_wfc_build_profile_xml(
    uint64_t ssid_addr, uint64_t ssid_len,
    uint64_t pass_addr, uint64_t pass_len,
    uint64_t auth_addr, uint64_t auth_len,
    uint64_t out_addr, uint64_t out_cap);
```

- 参数约定：`*_addr`/`*_len` 为字节切片地址/长度（`addr==0 && len>0` → `-1`；`addr==0 && len==0` 仅允许空的 `pass` 用于 `open`）。
- `auth` 仅精确接受 `"WPA2PSK"`（7 字节）、`"WPA3SAE"`（7 字节）、`"open"`（4 字节）；**WPA2ENT / WPA3ENT / 802.1X / EAP / 大小写不同 / 带空格 / 嵌入 NUL 一律拒绝 `-2`**（不做企业认证 profile）。
- `ssid`：1..32 字节，无控制字节（`<0x20`、`0x7F`）；UTF-8 原样保留，`<name>` 元素与 SSID `<name>` 做 XML 转义，`<hex>` 为 SSID 字节的大写十六进制。
- `pass`：
  - `WPA2PSK`/`WPA3SAE`：8..63 字节，全部 `0x20..0x7E`；控制字节 → `-5`；长度不符/非 ASCII → `-4`；
  - `open`：必须 `pass_len == 0`（非空 → `-4`）；生成的 profile 不含 `<sharedKey>` / `<keyMaterial>`，`<authentication>open</authentication>`、`<encryption>none</encryption>`。
- XML 转义：`&`→`&amp;`、`<`→`&lt;`、`>`→`&gt;`、`"`→`&quot;`、`'`→`&apos;`；用于 `<name>`（profile 名与 SSID 名）和 `<keyMaterial>`。
- 输出：UTF-8 `WLANProfile` XML（`xmlns="http://www.microsoft.com/networking/WLAN/profile/v1"`，`connectionType=ESS`，`connectionMode=manual`，`useOneX=false`，WPA2/WPA3 用 `encryption=AES` + `sharedKey`/`keyType=passPhrase`/`protected=false`）；要求 `out_cap >= bytes + 1`，成功写入 NUL 结尾并返回字节数（不含 NUL）；**任何失败不写 out**。
- 错误码全表：
  | 码 | 含义 |
  |---:|---|
  | `-1` | 参数非法（指针为空但 len>0，或 out 空 / out_cap==0） |
  | `-2` | auth 不支持/格式错误（仅三种值） |
  | `-3` | SSID 非法（空或 >32 字节） |
  | `-4` | 密码非法（长度或非可打印 ASCII / open 却带密码） |
  | `-5` | SSID 或密码含 ASCII 控制字节 |
  | `-6` | 输出容量不足（需 bytes+1，out 原样不动） |
  | `-7` | 内部错误（异常兜底） |
- 安全约束：源码不含 `WlanConnect`/`WlanDisconnect`/`WlanSetProfile`/`ShellExecute`/`CreateProcess`/`WinExec`/`system(`/`netsh`/`wlanapi`/`windows.h` 等任何系统调用或执行路径（探针静态扫描 0 命中）。

### 4.2 `src/wifi_connect_bridge.blood` 原文（可整段复制）

```blood
namespace tidebar.bridge_wfc

extern service Native {
    fn build_profile_xml(ssid_addr: u64, ssid_len: u64, pass_addr: u64, pass_len: u64, auth_addr: u64, auth_len: u64, mut out: [u8]) -> i32 = "tb_wfc_build_profile_xml";
}
```

- 宿主 `std.ffi.CStr.from_str(ssid/pass/auth)` 取 `as_ptr()/len()`；输出用 `std.bytes.Bytes.zeroed(4096)` 传入 `mut out`。

### 4.3 宿主接线指导（Wi-Fi/蓝牙，未改 `main.blood` / `panel_wifi.blood`）

1. `main()` provide 链追加（可紧邻 `tidebar.bridge_gh.Native`）：

```blood
provide { tidebar.bridge_wfc.Native } {
    return run_app()
}
```

2. `run_app` 的 `needs { ... }` 追加 `tidebar.bridge_wfc.Native`（`std.mem.Arena` 已有）。
3. 现有 Wi-Fi 只读面板为 `panel_id = 18`（`src/panel_wifi.blood`，菜单 cmd 317，420×500）；**不新增 panel_id/菜单 cmd**，建议在面板/快捷设置中把点击网络的分支改为先调纯模型计划：

```blood
// 用户选中网络后：
let plan = tidebar.wifi_connect.plan_connect(ssid, auth_kind, false)
if plan.action == tidebar.wifi_connect.PLAN_OPEN_SETTINGS {
    // 仅用户点击后跳转；测试不得真的打开设置
    let _ = tidebar.bridge_launcher.Native.open_url(plan.settings_uri)
} else if plan.action == tidebar.wifi_connect.PLAN_PROFILE_CONNECT {
    // requires_user_confirm = true：显示确认 + 密码框，不在未确认时构建/应用 profile
    // box = tidebar.wifi_connect.passbox_new()；编辑用 passbox_append/backspace/toggle_reveal
    // 确认后（且 pass_valid_for_auth(box.secret, auth_kind) 为真）：
    let cs = std.ffi.CStr.from_str(tidebar.wifi_connect.passbox_secret(box)) catch { std.Malformed {} => c"" }
    let ss = std.ffi.CStr.from_str(ssid) catch { std.Malformed {} => c"" }
    let au = std.ffi.CStr.from_str(auth_kind) catch { std.Malformed {} => c"" }
    let out = std.bytes.Bytes.zeroed(4096)
    let n = tidebar.bridge_wfc.Native.build_profile_xml(
        ss.as_ptr(), ss.len(), cs.as_ptr(), cs.len(), au.as_ptr(), au.len(), mut out)
    let _ = tidebar.wifi_connect.clear_secret(mut box) // 提交后立即清空会话缓冲
    if n > 0 {
        // 宿主受控 WLAN 流程（WlanSetProfile + WlanConnect 等）由后续集成 worker 实现；
        // 绝不能打印密码或 out 内容；失败/取消也必须已 clear_secret。
    }
}
```

4. 断开入口：`let p = tidebar.wifi_connect.plan_disconnect()`；仅当 `p.action == PLAN_DISCONNECT_CONFIRM` 且用户二次确认后，宿主才可调用其受控 WLAN 断开流程（本 worker 不提供任何断开执行函数；测试绝不执行）。
5. 蓝牙入口：`let p = tidebar.wifi_connect.bt_plan(tidebar.wifi_connect.BT_ACTION_PAIR)`；`p.settings_uri` 为 `ms-settings:bluetooth`（同样仅在用户点击后打开）；面板行文本用 `bt_row_subtitle(connected, battery_pct)`、磁贴用 `bt_radio_text(radio_on)`。
6. 密码输入：UI 用 `passbox_display(box)` 显示（默认圆点掩码），仅临时查看开关 `passbox_toggle_reveal`；`passbox_submit(mut box, auth)` 或 `clear_secret(mut box)` 后缓冲为空。绑定/配置中绝不保存密码。

---

## 5. 验证证据

### 5.1 Blood

- `PYTHONUTF8=1 blood check` → `ok: check`
- `PYTHONUTF8=1 blood test -k github_feed` → `ok listed=0 picked=23 executed=23 passed=23 failed=0 skipped=0 refused=0`
- `PYTHONUTF8=1 blood test -k wifi_connect` → `ok listed=0 picked=25 executed=25 passed=25 failed=0 skipped=0 refused=0`

### 5.2 C++ 探针（`D:/18225/Temp/gh-wifi/`，独立 console 探针，未联网、未启动 Tidebar、零系统副作用）

- `gh_probe.cpp` + `win/github_feed.cpp`（`cl /std:c++20 /O2 /EHsc /utf-8 ... /link winhttp.lib`）：
  - `PASS_COUNT=49 FAIL_COUNT=0`，退出码 0。
  - 覆盖 `tb_gh_valid_user` 合法/非法（含 39/40 边界、`a--b`、`-ab`、`ab-`、`/`、空格、`..`、`%2e%2e`、中文、嵌入/尾随 NUL）；`tb_gh_build_url` 精确字符串/NUL/前后 canary/容量不足不写；`tb_gh_fetch` 仅测非法用户名与参数错误（均不建连，`-1` / `<0` 且缓冲不变，合法用户名 fetch 不访问外网）。
- `wfc_probe.cpp` + `win/wifi_connect.cpp`（无附加 lib）：
  - `PASS_COUNT=77 FAIL_COUNT=0`，退出码 0。
  - 覆盖 WPA2/WPA3/open XML 内容、`&<>"'` 转义、hex SSID、中文 SSID（30/33 字节边界）、密码长度 8/63 边界、控制字符/非 ASCII/空格/符号、WPA2ENT/WPA3ENT/802.1X/EAP/大小写/空格/NUL auth 拒绝、open 空密码与带密码拒绝、null 指针、canary 保护（cap=need 拒绝且缓冲全不动、cap=need+1 成功仅写 need+1）、精确返回长度与 NUL。
- 静态扫描（`run_probe.py`）：`CHECKS_TOTAL=60 CHECKS_PASS=60 CHECKS_FAIL=0`
  - `win/github_feed.cpp` 源码：无 `http://`、`authorization`、`cookie`、`token`（大小写不敏感）；唯一 `://` host 为 `github.com`；含 `WinHttpSetTimeouts`、`WINHTTP_OPTION_REDIRECT_POLICY_NEVER`、`INTERNET_SCHEME_HTTPS`、`WinHttpCrackUrl`、`WINHTTP_FLAG_SECURE`、`262144`；
  - `github_feed.obj`：无 `http://`、`authorization`、`cookie:`、`token`，宽字符无 `http://`/`authorization`/`cookie`/`token`/`api.github.com`/`evil`/`example.com`，含宽字符 `github.com`。说明：MSVC `/GS` 会在 obj 符号表生成 `__security_check_cookie` 符号名（不是字符串字面量/请求头），源码扫描证明不存在任何 cookie 字面量；
  - `win/wifi_connect.cpp` 源码：无 `WlanConnect`/`WlanDisconnect`/`WlanSetProfile`/`ShellExecute`/`CreateProcess`/`WinExec`/`system(`/`netsh`/`wlanapi`/`windows.h`/`CreateRemoteThread`/`LoadLibrary`；含 `WLANProfile`/`WPA2PSK`/`WPA3SAE`/`open` 与五个 XML 转义序列；`wifi_connect.obj` 无上述敏感符号。
- 生产风格编译检查：`cl /c /std:c++20 /O2 /DNDEBUG /DWINRT_LEAN_AND_MEAN` 两 TU 均通过（仅 MSVC C4530 异常展开提示，与现有 `net_winhttp.cpp` 同类）。
- 探针源码与 `probe_report.txt` 保留在 `D:/18225/Temp/gh-wifi/`；已清理 exe/obj/lib/exp 等大体积产物。

---

## 6. 安全红线（宿主/测试必须遵守）

### GitHub（X-10）
- 默认关闭：`privacy_cfg.NET_GITHUB_FEED` 默认 0 + `master_block` 默认 1；未显式开启并填写合法用户名时**零请求**、岛隐藏/仅引导；不得在默认启动时连接任何外网。
- 只允许 `github.com` 公有 HTTPS 端点；不发送任何 token/Authorization/cookie；不跟随重定向；3xx 拒绝；响应上限 262144 字节；单阶段超时 3000ms。
- 用户名先由 `valid_username` / `tb_gh_valid_user` 校验，非法绝不建连（防 SSRF/路径穿越）。
- 点击打开 `profile_url` 仅在用户主动点击时执行；自动化测试不得打开真实浏览器。
- Atom 数据不是官方贡献总数，UI 必须保留 `honesty_note()` 口径。

### Wi-Fi / 蓝牙（D-02/X-08）
- `win/wifi_connect.cpp` 只做字符串/内存/XML 构建，**绝不**调用 `WlanConnect`/`WlanDisconnect`/`WlanSetProfile`/`ShellExecute`/`system`/`CreateProcess`/shell 或 netsh；无任何系统副作用。
- 企业 802.1X（WPA2ENT/WPA3ENT/802.1X/EAP）绝不本地构建 profile，只返回跳 `ms-settings:network-wifi` 的计划与提示。
- 连接/断开/蓝牙配对/连接/断开/移除/开关全部 `requires_user_confirm = true`；未经用户显式点击确认不得执行任何真实 WLAN/蓝牙操作；蓝牙配对/连接绝不模拟、一律引导系统 `ms-settings:bluetooth`。
- 密码只在会话 `PassBox` 内存中：默认圆点掩码，临时明文查看仅会话标志；提交后立即 `clear_secret`/`passbox_submit` 清空；绝不写日志/配置/磁盘；C++ 与宿主都不得打印密码或 `keyMaterial`/profile XML。
- 测试红线：探针不得调用合法用户的 `tb_gh_fetch` 访问外网；不得真实连接/断开 Wi-Fi、不得配对/连接蓝牙、不得打开 `ms-settings:`；不得启动 `tidebar.exe`/`blood build`/不带 `-k` 的全量测试/GUI 验收脚本。

---

## 7. 诚实覆盖与遗留（需宿主原生支持/实机验证）

### 已由本 worker 覆盖
- X-10 GitHub：用户名校验、严格锁定 URL 构建、host-locked HTTPS 拉取（含重定向拒绝/超时/大小上限/无凭据）、Atom XML 解析（实体/CDATA/大小写/属性顺序/缺字段跳过/50 条上限）、UTC 日期解析、30 天热力格计数与 0..4 等级、摘要文案、诚实说明、C++ 探针与静态扫描。
- D-02/X-08 部分：SSID/密码校验模型、密码输入掩码/临时显示/提交清空状态机、连接/断开计划、企业认证降级、蓝牙安全计划与状态/电量文案、WPA2PSK/WPA3SAE/open 的 WLAN profile XML 生成与转义、C++ 探针（77 断言）。

### 仍需宿主/后续集成（本 worker 未实现）
- **X-10**：`main.blood` 接线（`provide`、`needs`、privacy 门禁、配置字段与设置页、低频刷新调度、缓存/失败降级、GitHub 岛绘制/命中/点击打开、默认不渲染）；F-05 设置页的 GitHub 用户名与联网开关；真实 `github.com` 网络抓取未在自动化中执行（探针明确禁止外网），需用户显式开启后实机验证真实 Atom 响应（本地 fixture 单测已覆盖 GitHub Atom 形态）。Atom 只提供最近公开活动，不等价于 contributions 日历（已由 `honesty_note` 标注）。
- **D-02/X-08**：真正的 `WlanSetProfile`/`WlanConnect`/`WlanDisconnect` 受控宿主流程、系统凭据/安全输入框与错误恢复；蓝牙设备枚举（`Windows.Devices.Enumeration`）与配对/连接/断开/电量读取；`panel_wifi`/快捷设置 UI 接入（密码框绘制、确认弹窗、结果提示）；真实 Wi-Fi/蓝牙硬件验收未执行。Windows 11 对各认证类型 profile 字段的实机兼容性仍需在有硬件环境验证（当前 XML 遵循 WLANProfile v1 schema，`connectionMode=manual`）。
- M3 已登记的口径（亮度 DDC/CI 不可用、IPolicyConfig 回退、单电源方案/无电池隐藏、Wi-Fi 只读/连接降级）不受本模块影响；`win/net_audio.cpp` 的只读 Wi-Fi 扫描与 `panel_wifi` 既有行为未被修改。
