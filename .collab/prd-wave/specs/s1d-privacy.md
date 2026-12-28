你是 Tidebar PRD 冲刺的续作 worker（沿用你当前工作树 `C:/Users/18225/orca/workspaces/Tidebar/s1-home-data`，先 `git status` 确认干净后 `git merge main` 对齐最新 main）。
**Integration Pass 1 integrator 正在独占 Tidebar GUI —— 禁止运行 `tidebar.exe`、禁止 GUI verify、禁止 `taskkill`、禁止模拟鼠标键盘！** 只跑 `blood check` 与 `blood test -k privacy_cfg`。
只新建一个文件；绝不 push/merge main。共享契约/status 写主工作树绝对路径 `E:/CodingXM/Tidebar/.collab/prd-wave/...`。Blood：`let` 可重赋值、无 `let mut`、`mut` 参数、无分号、`while`、顶层 `test`；含 `str` 的 struct 不加 `@derive(Copy)`。

# 任务：PRD `F-05` 隐私与联网权限矩阵、一键全关总闸、逐项数据去向说明 + 剪贴板排除名单（`src/privacy_cfg.blood`）
状态文件：`E:/CodingXM/Tidebar/.collab/prd-wave/status/s1d-privacy.md`
契约文件：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-PRIVACY.md`

## 你的文件（只新建这一个纯 Blood 文件；零 extern service）
- `src/privacy_cfg.blood`（namespace `tidebar.privacy_cfg`，测试同文件）

## 先读（只读）
`docs/PRD.md` 的 `F-05` 行与「联网与隐私矩阵（统一受设置 → 隐私 → 全部关闭联网总闸控制）」节（约 163 行附近）：要求「每一项联网开关独立列出并说明它会把什么数据发到哪里，提供全部关闭联网一键总闸」「剪贴板持久化开关与一键清空、剪贴板排除规则名单」。

## 交付内容（≥ 22 条测试）
1. 联网开关常量（≥ 7 项，**默认全部关闭 0**）：`NET_WEATHER`（天气 Open-Meteo）、`NET_GITHUB_FEED`（GitHub 公开贡献 feed）、`NET_ICS_SUB`（在线 `.ics` URL 订阅）、`NET_AI_CUSTOM_URL`（自定义 AI 额度 URL）、`NET_UPDATE_CHECK`（GitHub Releases 更新检查）、`NET_WEB_SEARCH`（在线搜索建议/网页补全）等；每项配 `net_title(id)` 和 `net_description(id)`（**明确写出会把什么数据发到哪个域名/服务器**，如 `向 api.open-meteo.com 发送城市经纬度坐标`；未使用/预留项如实写）。
2. 配置 struct `PrivacyCfg`（普通 struct 含 Vec/str 不 Copy）：
   - `master_block: i32`（**联网总闸：默认 `1` 表示「全部关闭联网」总闸生效拦截一切联网**；`0` 表示允许各子开关独立生效）；
   - `flags: Vec<i32>`（各子开关 0/1 状态，按常量 id 索引）；
   - `clip_persist: i32`（剪贴板历史是否持久化，默认 `0` 仅内存）；
   - `exclusions: Vec<str>`（剪贴板排除来源模式列表，默认内置 `["keepass", "1password", "bitwarden"]` 保护密码管理器）。
3. 纯函数：
   - `cfg_default() -> PrivacyCfg`；
   - `is_net_allowed(c: PrivacyCfg, net_id: i32) -> bool`：**当 `master_block == 1` 时无条件返回 false（总闸压过一切子开关）**；`master_block == 0` 时返回对应子开关状态（未知 id 返回 false）；
   - `set_master_block(mut c, block: i32) -> PrivacyCfg`：切换总闸，**不改变各子开关原值**（一键全关后再打开总闸，用户原先勾选的子开关恢复记忆而不是被擅自全打开——写测试钉死这条安全行为！）；
   - `set_net(mut c, net_id: i32, on: bool) -> PrivacyCfg`（只改子开关）；
   - `all_blocked_now(c) -> bool`（当前实际没有任何联网被允许）；
   - `should_exclude_clip(source_exe: str, patterns: Vec<str>) -> bool`（ASCII 大小写不敏感子串匹配；**空字符串 pattern 忽略**防止用户误加空串把所有剪贴板全屏蔽；测试 `KeePassXC.exe` 命中 `keepass`、路径含中文/大小写）；
   - `add_exclusion(mut c, pat: str) -> PrivacyCfg` / `remove_exclusion(mut c, pat: str) -> PrivacyCfg`（trim 后为空不添加、去重、移除大小写不敏感匹配）；
   - JSON 持久化 `to_json(c) -> str` / `from_json(s: str) -> PrivacyCfg`：**隐私配置损坏/无法解析时必须回退到最保守的全关默认值（`master_block=1`、子项全 0、保留默认排除名单）**（写注释与测试！）；往返保持总闸/子项/剪贴板持久化开关/排除名单一致。
4. ≥ 22 条测试覆盖以上全部规则（尤其：总闸压过单项、打开总闸不擅自打开子开关、损坏 JSON 回全关、空排除模式被忽略不屏蔽全部、持久化往返一致）。

## 契约
写 integrator 接线片段（纯模块无新 provide）：
1. `main.blood` 持有 `priv_cfg` 状态，启动从 `%APPDATA%\Tidebar\privacy.json` 读取 `from_json` 加载，保存用 `Win.write_atomic` 写 `to_json`（参考 main 里现有读/写配置文件方式）；
2. **剪贴板排除接入**：读当前仓库 `src/clip_session.blood` 的 `poll_and_capture` 签名（S2 已合入 main）：若它内部调 `read_text` 入历史，给出在 main 调用 `poll_and_capture` 之前先检查来源 exe（剪贴板 `source_exe` bridge）是否命中 `should_exclude_clip` —— 若命中则跳过本次捕获只更新 `cl_seq`（写出 main 层最小包裹代码片段，不修改 `clip_session.blood`！）；`clip_persist` 若未来接剪贴板历史写盘也在契约说明。
3. 菜单快捷总闸：按 `MENU-IDS.md` 从 **cmd 500** 起登记（在 `MENU-IDS.md` 你写主工作树该文件时追加登记 `500 = 隐私：一键关闭联网总闸开关` 顶级菜单项——注意追加编辑不要覆盖别人新加的条目），给出 `comp_host` 顶级菜单加一项（勾选状态可简单无勾或用 `g_priv_net_off` 静态变量参考 `g_volkey_menu_checked` 模式）与 `main.blood` cmd 500 切换 `master_block` 持久化片段。在仓库外临时副本跑 `blood check` 验证片段。commit 仅 `src/privacy_cfg.blood`（以及 `MENU-IDS.md` 的追加一行如果做了），worker_done 简明回报。目标 30 分钟。
