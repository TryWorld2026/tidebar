# CONTRACT-PRIVACY — S1d 隐私与联网权限矩阵、一键全关总闸、逐项数据去向说明与剪贴板排除名单（F-05 / F-03 / X-10）

基线：`main` @ `04567e2`（工作树 `C:/Users/18225/orca/workspaces/Tidebar/s1-home-data` 已 `git merge main` 对齐；分支 `TryWorld2026/s1-home-data`），commit **`d2046f1`**。

**只新建 1 个 repo 文件**：`src/privacy_cfg.blood`（914 行，**纯 Blood、零 extern service、零 IO**，含 26 条测试）。另按任务要求在主工作树共享登记表 `E:/CodingXM/Tidebar/.collab/prd-wave/MENU-IDS.md` 追加了一行 `500 = 隐私：一键关闭联网总闸开关`（共享文件不在 git 工作树，未随 commit）。**未改任何现有 repo 文件**（`main.blood` / `comp_host.cpp` / `bridge.blood` / `settings.blood` / `panel_settings.blood` / `clip_session.blood` / `package.blood` 均未动）。

## 0. 验证结果（无 GUI、未运行 `tidebar.exe`；按 CPU 静默窗约定只跑模块级验证）

工作树 `d2046f1`：

- `blood check` → `ok: check`
- `blood test -k privacy_cfg` → **`passed=26 failed=0`**
- 测试覆盖：默认全关（总闸 ON / 8 项子开关全 0 / 剪贴板仅内存 / 默认 3 个密码管理器排除）；id 唯一性与标题；**每项数据去向说明**（`api.github.com`/`api.open-meteo.com`/`github.com/`/`订阅 URL`/`GET`/`Google`/`Bing`/`DuckDuckGo`，预留项写明「预留」「不发送数据」）；**总闸压过全部子开关**；**打开总闸只恢复原先勾选、不擅自全开**；总闸规范化（任意非零→1）；`set_net` 只改目标项、非法 id 忽略；`all_blocked_now` 状态机；未知 id / 短 flags 向量永远拒绝；排除匹配（`KeePassXC.exe`/`1Password.exe`/`Bitwarden.exe`、大小写、路径、中文目录、中文模式）；**空/空白排除模式被忽略、绝不当通配符屏蔽全部**；`add_exclusion` trim/去重/空忽略/上限 64；`remove_exclusion` 大小写不敏感/未知与空忽略/清空到合法空列表；JSON 默认往返；自定义（flags+master+clip_persist+中文排除）往返稳定；**14 种损坏/缺字段/错类型输入全部回退保守默认（master_block=1、全 0、保留默认排除）**；`sanitize` 钳制与补齐/截断；短 flags JSON 补 0；完整用户旅程（启用→持久化→一键全关→重开只恢复记忆的两项）；**2^8 全组合不变量枚举**（总闸 ON 恒拒绝 / OFF 精确按位 / 再 ON 仍拒绝且不改子位）；排除上限；`contains_ci`/`ci_equal` 边界；JSON 输出四键稳定且 `to_json(from_json)=to_json`。
- 仓库外临时副本（`../chat-scratch/.../tb-priv-patch`，基线 `04567e2` 拷贝）：套用本契约 §3 的 `main.blood` 片段（`privacy_path/load/save`、`priv_cfg` 状态、`menu_priv_off`、内联剪贴板排除、cmd 500 切换、菜单镜像调用）+ 临时 `bridge.blood` 的 `set_priv_net_off` 声明 + 另两种剪贴板接法（`clip_poll_guarded` 包装 `clip_session.poll_and_capture`）→ **`blood check` → `ok: check`**（类型/借用/签名全部通过；临时副本已清理）。未跑 `blood build`/全量 `blood test`（遵守 Pass 1 m0_gate 的 CPU 静默窗；C++ 的 `comp_host.cpp` 4 行片段未在 scratch 编译，与既有 `tb_set_taskbar_mode` 同构）。
- `MENU-IDS.md` 追加：`| **500** | 隐私：一键关闭联网总闸开关（顶级菜单，不进「面板与工具」；privacy_cfg.master_block 总闸镜像） | S1d | 待接 |`。

## 1. `tidebar.privacy_cfg` API（`src/privacy_cfg.blood`）

### 1.1 联网项常量（全部默认关闭 0）

| id | 常量 | 标题 `net_title` | 数据去向（`net_description` 摘要，完整文案见源码） |
|---|---|---|---|
| 0 | `NET_UPDATE_CHECK` | 应用更新检查 | 当前版本号 + 通用 User-Agent → `api.github.com` 检查 GitHub Releases 清单 + GitHub 下载 CDN；默认关闭，关闭时手动检查也不发请求 |
| 1 | `NET_WEATHER` | 天气与天气预报 | 城市经纬度 → `api.open-meteo.com`（预报）与 `geocoding-api.open-meteo.com`（城市名→坐标）；默认关闭 |
| 2 | `NET_GITHUB_FEED` | GitHub 活动 / 贡献 | 你填写的公开 GitHub 用户名 → `github.com`（`github.com/<用户名>.atom` 公开 feed）；不发送 token/邮箱；默认关闭 |
| 3 | `NET_ICS_SUB` | 在线 .ics 日历订阅 | 你填写的完整订阅 URL（可能含私人令牌，仅本机配置）→ 该 https 服务器；默认关闭，关闭时只读本地 `.ics` |
| 4 | `NET_AI_CUSTOM_URL` | AI 用量自定义 URL | 向你的 https 地址发 GET（不带 Cookie，除非显式粘贴自定义 Header）；默认关闭 |
| 5 | `NET_WEB_SEARCH` | Start 网页搜索 / 特殊词搜索 | 仅在你主动选择网页搜索或点击 `yt/gh/wiki` 结果时，把搜索词交系统默认浏览器发往 Google / Bing / DuckDuckGo；无键入后台请求；默认关闭可隐藏 |
| 6 | `NET_AI_ONLINE_QUOTA` | AI 在线额度接口（预留） | **预留项：当前不访问任何在线 AI 额度接口、不发送数据**；未来若接入将发送账户标识/令牌与用量查询参数 |
| 7 | `NET_CRASH_REPORT` | 崩溃与反馈上传（预留） | **预留项：当前不实现崩溃/反馈上传、不发送数据**；未来仅在你确认后发送崩溃摘要/反馈文本+版本到指定 https 端点 |

- `NET_COUNT = 8`，`net_valid(id)`，未知 id：`net_title` → `"未知联网项"`、`net_description` → `""`。
- 永不联网数据（注释与设置页文案口径，强制项）：剪贴板文本/图片、登录验证码、通知正文/头像、截图画面、屏幕时间、窗口标题、搜索历史、本地文件索引——不发往任何服务器。

### 1.2 配置模型

```blood
@derive(std.Json) pub struct PrivacyCfg {
    master_block: i32      // 联网总闸：默认 1 = 全部关闭联网（拦截一切）；0 = 各子开关独立生效
    flags: Vec<i32>        // 按 NET_* id 索引（0/1），sanitize 后长度恒为 NET_COUNT
    clip_persist: i32      // 剪贴板历史持久化：默认 0 仅内存；1 允许落盘（未来接入）
    exclusions: Vec<str>   // 剪贴板排除来源模式（默认 ["keepass","1password","bitwarden"]）
}
```

常量：`MASTER_BLOCK_ON=1`、`MASTER_BLOCK_OFF=0`、`MAX_EXCLUSIONS=64`、`CLIP_MEMORY_ONLY=0`、`CLIP_PERSIST_ON=1`。

### 1.3 纯函数

| 函数 | 规则 |
|---|---|
| `cfg_default() -> PrivacyCfg` | `master_block=1`、`flags` 全 0（长度 8）、`clip_persist=0`、默认排除 `["keepass","1password","bitwarden"]` |
| `default_exclusions() -> Vec<str>` | 上述 3 条 |
| `is_net_allowed(c, net_id) -> bool` | **`master_block != 0` 恒 false**；否则 id 合法且 `flags[id] != 0`；未知 id / flags 缺失越界 → false |
| `set_master_block(mut c, block) -> PrivacyCfg` | 只改 `master_block`（任意非零→1，0→0）；**不改任何 `flags`**（原样记忆）；返回快照值（同时就地修改 `c`） |
| `set_net(mut c, net_id, on) -> PrivacyCfg` | 只改目标子开关（必要时补齐 flags 至 `id+1`；0/1）；非法 id 无操作；不动 `master_block`；返回快照 |
| `all_blocked_now(c) -> bool` | 总闸 ON，或 8 项均不允许 → true |
| `should_exclude_clip(source_exe, patterns) -> bool` | 对每个 pattern trim 后非空才参与匹配；**ASCII 大小写不敏感子串**（非 ASCII 字节精确匹配，中文路径/模式可用）；空 source / 空 pattern / 纯空白 pattern 永不命中 |
| `contains_ci(hay, needle)` / `ci_equal(a, b)` | ASCII 大小写不敏感子串 / 相等（辅助纯函数） |
| `add_exclusion(mut c, pat) -> PrivacyCfg` | trim；空串忽略；大小写不敏感去重（已有 `keepass` 时 `KEEPASS`/`Keepass` 不重复添加）；上限 `MAX_EXCLUSIONS=64` |
| `remove_exclusion(mut c, pat) -> PrivacyCfg` | trim；空串/未命中无操作；大小写不敏感移除（`KEEPASS` 可删 `keepass`）；允许删到空列表（合法用户选择） |
| `sanitize(raw) -> PrivacyCfg` | `master_block`→0/1；`flags` 补齐/截断到恰好 `NET_COUNT`、每项非零→1；`clip_persist`→0/1；`exclusions` trim/去空/去重（ci）/上限 64 |
| `to_json(c) -> str` | `std.json.encode(sanitize(c))`：`{"master_block":1,"flags":[0,0,0,0,0,0,0,0],"clip_persist":0,"exclusions":["keepass","1password","bitwarden"]}` |
| `from_json(s) -> PrivacyCfg` | **缺文件/空白/非 `{...}`/截断/字段缺失/错类型 → `cfg_default()`（最保守全关 + 保留默认排除）**；合法 JSON → `sanitize(decoded)`（短 flags 补 0；用户合法的空排除列表保留为空） |

> `mut` 参数不能直接返回（Blood `view_escapes`），四个 setter 就地修改 `c` 并返回 `snapshot(c)` 的拥有副本；调用方通常 `let _ = set_net(mut c, id, true)` 后继续用 `c`（也可 `let c2 = set_net(mut c, ...)` 得到独立副本）。

## 2. `main.blood` 接线片段（已在一份临时副本 `blood check` 通过）

> 当前 `main.blood`（`04567e2`）仍为内联剪贴板 watcher（未接 S2 `poll_and_capture`）；§2.5 给出两种接法，按 integrator 的现状选其一。所有片段不新增 `provide`/`needs`（只用既有 `std.sys.Env`、`std.sys.Fs`、`tidebar.bridge.Win`、`tidebar.bridge_clip.Native`）。

### 2.1 辅助函数（插在 `priv fn persist(...)` 注释 `// Write the current shell state...` 之前）

```blood
// F-05: privacy.json path/load/save (%APPDATA%\Tidebar\privacy.json). Missing or corrupt
// files fall back to privacy_cfg.cfg_default() (master cut-off ON, every network switch OFF,
// clipboard memory-only, built-in password-manager exclusions kept).
priv fn privacy_path() -> str needs { std.sys.Env } {
    match std.sys.Env.var("APPDATA") {
        .Some(base) => "$base\\Tidebar\\privacy.json",
        .None => "",
    }
}

priv fn privacy_load() -> tidebar.privacy_cfg.PrivacyCfg needs { std.sys.Env, std.sys.Fs } {
    let p = privacy_path()
    if p == "" { return tidebar.privacy_cfg.cfg_default() }
    if !(std.sys.Fs.exists(p) ?? false) { return tidebar.privacy_cfg.cfg_default() }
    let text = std.sys.Fs.read_text(p) ?? ""
    tidebar.privacy_cfg.from_json(text)
}

priv fn privacy_save(c: tidebar.privacy_cfg.PrivacyCfg)
    needs { tidebar.bridge.Win, std.sys.Env, std.sys.Fs, std.mem.Arena } {
    let p = privacy_path()
    if p == "" { return }
    let d = match std.sys.Env.var("APPDATA") {
        .Some(base) => "$base\\Tidebar",
        .None => "",
    }
    if d != "" { let _ = std.sys.Fs.make_dir_all(d) ?? () }
    let text = tidebar.privacy_cfg.to_json(c)
    let cp = std.ffi.CStr.from_str(p) catch { std.Malformed {} => c"" }
    let ct = std.ffi.CStr.from_str(text) catch { std.Malformed {} => c"" }
    let _ = tidebar.bridge.Win.write_atomic(cp.as_ptr(), cp.len(), ct.as_ptr(), ct.len())
}
```

### 2.2 状态初始化

紧接 `let cfg = if reset_flag { tidebar.settings.defaults() } else { tidebar.settings.load() }`（约 1209 行）之后：

```blood
    // F-05: privacy & network permissions (default: master cut-off ON, all switches OFF).
    let priv_cfg = privacy_load()
```

紧接 `let menu_task_mode: i32 = -1`（约 1357 行）之后：

```blood
    let menu_priv_off: i32 = -1
```

### 2.3 cmd 500 切换总闸（插在 `} else if cmd == 160 {` 之前，约 2338 行）

```blood
                    } else if cmd == 500 {
                        // F-05: one-click "block all networking" master cut-off. Only toggles
                        // master_block; child switches stay remembered (privacy_cfg contract).
                        let next_off: i32 = if priv_cfg.master_block != 0 { 0 } else { 1 }
                        let _ = tidebar.privacy_cfg.set_master_block(mut priv_cfg, next_off)
                        privacy_save(priv_cfg)
                        repaint = true
```

### 2.4 菜单勾选镜像（仅采用 §3 方案 B 带勾选菜单时需要；插在 `if task_mode != menu_task_mode { ... }` 块之后，约 3155 行）

```blood
        let priv_mirror: i32 = if priv_cfg.master_block != 0 { 1 } else { 0 }
        if priv_mirror != menu_priv_off {
            menu_priv_off = priv_mirror
            tidebar.bridge.Win.set_priv_net_off(priv_mirror)
        }
```

### 2.5 剪贴板排除接入（`should_exclude_clip`）

**方案 A — 当前 `main.blood` 内联 watcher（`04567e2` 形态，约 1560–1580 行）**：把整块替换为（先读来源 exe，命中排除则跳过 `read_text`/`add_text`；`cl_seq = ns` 已在前面更新，跳过时不会反复重读）：

```blood
                if tidebar.bridge_clip.Native.has_files() == 0 && tidebar.bridge_clip.Native.has_image() == 0 {
                    // F-05 privacy: identify the source exe BEFORE reading the clipboard; excluded
                    // apps (password managers etc.) are skipped entirely (cl_seq already advanced).
                    let ssb = std.bytes.Bytes.zeroed(260)
                    let ssn = tidebar.bridge_clip.Native.source_exe(mut ssb)
                    let ssrc = if ssn > 0 { std.text.from_utf8_lossy(ssb.view_range(0, ssn.to_u64())) } else { "" }
                    if !tidebar.privacy_cfg.should_exclude_clip(ssrc, priv_cfg.exclusions) {
                        let ttb = std.bytes.Bytes.zeroed(8192)
                        let ttn = tidebar.bridge_clip.Native.read_text(mut ttb)
                        if ttn > 0 {
                            let ttxt = std.text.from_utf8_lossy(ttb.view_range(0, ttn.to_u64()))
                            let _ = tidebar.clipboard.add_text(mut cl_hist, ttxt, ssrc, mins)
                        }
                    }
                }
```

**方案 B — 若 integrator 已按 S2 契约把 watcher 切到 `clip_session.poll_and_capture`**：新增包装 helper（放在 `privacy_load` 附近即可）并在 `cl_ms >= 400` 块调用（不改 `clip_session.blood`）：

```blood
// F-05 x S2 variant: guard clip_session.poll_and_capture with the privacy exclusion list.
// Returns (new_seq, captured_id); an excluded source advances cl_seq and captures nothing.
priv fn clip_poll_guarded(mut h: tidebar.clipboard.History, last_seq: i64, now_min: i32, exclusions: Vec<str>) -> (i64, i32)
    needs { tidebar.bridge_clip.Native } {
    let ns = tidebar.bridge_clip.Native.seq()
    if ns == last_seq { return (last_seq, 0) }
    let ssb = std.bytes.Bytes.zeroed(260)
    let ssn = tidebar.bridge_clip.Native.source_exe(mut ssb)
    let ssrc = if ssn > 0 { std.text.from_utf8_lossy(ssb.view_range(0, ssn.to_u64())) } else { "" }
    if tidebar.privacy_cfg.should_exclude_clip(ssrc, exclusions) { return (ns, 0) }
    tidebar.clip_session.poll_and_capture(mut h, last_seq, now_min, ssrc)
}
```

```blood
        cl_ms += dt_ms
        if cl_ms >= 400 {
            cl_ms = 0
            let (ns2, cid2) = clip_poll_guarded(mut cl_hist, cl_seq, mins, priv_cfg.exclusions)
            cl_seq = ns2
            if cid2 != 0 { repaint = true }
        }
```

- 说明：`poll_and_capture(mut h, last_seq, now_min, src_name) -> (i64, i32)`（S2 `src/clip_session.blood`，已合入 main）会读 `seq()` 并在变化时按 文件→图片→文本 落入内存 `History`；传入非空 `src_name` 时不再自读来源 exe。我们的包装在排除命中时只推进 `cl_seq`（等价「丢弃本次剪贴板变更」），所有类型（文本/图片/文件）都被排除。
- **`clip_persist` 说明（本轮不实现持久化，仅字段与约定）**：默认 `0` = `cl_hist` 纯内存（PRD §9 #8：重启清空）。未来若接入：仅当 `priv_cfg.clip_persist != 0` 才在条目变化（新增/固定/删除/清空）后把 `cl_hist` 以 `std.json.encode` 写入 `%APPDATA%\Tidebar\clip_history.json`（`Win.write_atomic`），启动时仅在开关为 1 时载入；开关切回 0 时**不写盘且删除该文件**；设置页「一键清空」按钮（未来 UI）调用 `clipboard.clear_all(mut cl_hist)` + `std.sys.Fs.remove(路径)` + `privacy_save(priv_cfg)` + `privacy_save` 同样保存 `clip_persist` 新值。当前主程序从未写剪贴板历史到磁盘，`clip_persist` 默认 0 与现状一致。

## 3. 菜单：`comp_host.cpp` 顶级项 + `bridge.blood`（可选勾选镜像）

`MENU-IDS.md` 已追加：`| **500** | 隐私：一键关闭联网总闸开关（顶级菜单…） | S1d | 待接 |`。放在 Dock **顶级菜单**，不进「面板与工具」，不影响 `verify-panels.py` / `verify-startmenu.py` 的子菜单项数；`verify-x02.py` 的顶级开关黑名单只含既有 4 个标签，我们的标签 `隐私：一键关闭联网总闸` 不会命中。不要动顶级菜单既有项的先后顺序（在 `安全与任务栏` 子菜单之后、`恢复隐藏的应用` 之前插入）。

### 方案 A（推荐；零 C++ 状态/零 bridge 改动，菜单无勾选）

`win/comp_host.cpp` 约 2158 行，在 `AppendMenuW(m, MF_POPUP | MF_STRING, reinterpret_cast<UINT_PTR>(mtb), L"安全与任务栏");` 之后加一行：

```cpp
        // F-05: one-click privacy cut-off (main.blood cmd 500 toggles master_block).
        AppendMenuW(m, MF_STRING, 500, L"隐私：一键关闭联网总闸");
```

### 方案 B（带勾选镜像；参考既有 `g_task_mode` / `tb_set_taskbar_mode` 模式）

1. `win/comp_host.cpp` 约 247 行 `int g_task_mode = 0;` 附近：
   ```cpp
   int g_priv_net_off = 1; // F-05: 1 = 一键关闭联网总闸生效（菜单勾选镜像）
   ```
2. `win/comp_host.cpp` 约 2053 行 `tb_set_taskbar_mode` 之后：
   ```cpp
   // F-05: checkmark state for the privacy master cut-off (1 = all networking blocked).
   __declspec(dllexport) void tb_set_priv_net_off(int32_t off) {
       g_priv_net_off = off ? 1 : 0;
   }
   ```
3. 菜单行（§3 方案 A 同位置）：
   ```cpp
   AppendMenuW(m, MF_STRING | (g_priv_net_off ? MF_CHECKED : MF_UNCHECKED), 500, L"隐私：一键关闭联网总闸");
   ```
4. `src/bridge.blood`（`extern service Win` 内，`set_taskbar_mode` 之后）：
   ```blood
   // F-05: mirror the privacy master cut-off (1 = all networking blocked) for the menu checkmark.
   fn set_priv_net_off(off: i32) = "tb_set_priv_net_off";
   ```
5. `main.blood` 加 §2.2 的 `menu_priv_off` 与 §2.4 的镜像循环（已随 §3 一起在 scratch `blood check` 通过；C++ 4 行未在 scratch 编译，是与 `tb_set_taskbar_mode` 完全同构的纯 Win32 片段，随集成 `blood build` 验证）。

## 4. 设置页「隐私与联网」分类接线指引（F-05；本轮不改 `panel_settings.blood`）

- 主开关：`priv_cfg.master_block` → 文案「全部关闭联网总闸（当前拦截所有联网）」；切换用 `set_master_block(mut priv_cfg, next)` + `privacy_save(priv_cfg)`，**不触碰子开关**。
- 子项列表：`i` 从 `0..NET_COUNT-1`：标题 `net_title(i)`、说明 `net_description(i)`（逐项显示「发什么数据→发往哪里」）、状态 `is_net_allowed(priv_cfg, i)`（总闸开启时全部显示为关闭/被总闸拦截，但保留 `flags[i]` 原值）；点击时 `set_net(mut priv_cfg, i, on)` + `privacy_save(priv_cfg)`；总闸开启时点击子项可提示「先关闭总闸」或仅更新记忆位（由 UI 决定，模型两种都安全）。
- 剪贴板：`clip_persist` 开关（默认关，开启时提示「剪贴板内容将明文保存到本机 `%APPDATA%\Tidebar`，剪贴板历史不受联网影响」）；排除名单增删用 `add_exclusion` / `remove_exclusion` + `privacy_save`，空串输入由模型忽略；「一键清空剪贴板历史」按 §2.5 说明。
- 联网调用点必须统一检查：天气/GitHub/ICS/AI 自定义 URL/更新检查/网页搜索在发请求前各自判断 `is_net_allowed(priv_cfg, NET_*)`（总闸生效时一律零请求；PRD「关闭时零请求」）；本轮其他 worker 的网络功能接入时以本模型为准。

## 5. 诚实边界

1. **纯模型**：`src/privacy_cfg.blood` 不含任何 IO/网络/UI；`main.blood`、`comp_host.cpp`、`panel_settings.blood` 均未改，§2/§3 是待 integrator 应用的片段（`main.blood` 片段已在仓库外临时副本 `blood check` 通过；C++ 菜单 4 行未编译验证）。
2. **剪贴板排除只在契约给到的 main 片段中生效**：当前 main 内联 watcher 只捕获文本；若后续切换到 S2 `poll_and_capture`，用 §2.5 方案 B 的 `clip_poll_guarded`（同样不改 `clip_session.blood`）。未来所有剪贴板写入路径都应先过 `should_exclude_clip`（含文件/图片）。
3. **剪贴板持久化与一键清空未实现**：`clip_persist` 字段默认 0（与现状纯内存一致），契约 §2.5 仅描述未来接入约定，未写任何持久化代码；当前主程序不会把剪贴板历史写到磁盘。
4. **联网开关本身不阻止网络**：Tidebar 目前只有天气/GitHub/AI 等模块的本地/网络原语，实际 HTTP 调用点需在接线时全部调用 `is_net_allowed`；`net_description` 中对预留项如实写了「当前不发送数据」。
5. **JSON 损坏回退**：`from_json` 对缺字段/错类型/截断/非对象全部回退 `cfg_default()`（master_block=1、全 0、默认排除）；合法 JSON 中用户主动清空的 `exclusions: []` 按空列表保留（不会被重新塞回默认名单），只有损坏时保留默认名单。
6. **排除匹配语义**：ASCII 大小写不敏感子串（非 ASCII 精确字节）；pattern 是随意子串，可能因过短误伤（如 `1pass` 会匹配更多路径），由用户自行管理；空串/纯空白被忽略，永不当通配符；列表上限 64。
7. **总闸语义**：`master_block` 为整数（任务指定），任意非零均视为拦截（`sanitize` 归一为 1）；`set_master_block` 永不改写子开关记忆。
8. **未跑全量测试/GUI**：按 CPU 静默窗约定只跑 `blood check` + `blood test -k privacy_cfg`；未运行 `tidebar.exe`，未做 GUI 验证。
