# S1d 状态 — 隐私与联网权限矩阵、一键全关总闸、逐项数据去向说明 + 剪贴板排除名单（F-05 / F-03 / X-10）

- 负责人：S1（s1-home-data）
- 工作树：`C:\Users\18225\orca\workspaces\Tidebar\s1-home-data`，分支 `TryWorld2026/s1-home-data`，已 `git merge main` 对齐 `04567e2`
- Commit：**`d2046f1`**（仅新建 `src/privacy_cfg.blood` 1 个 repo 文件；另追加主工作树共享 `MENU-IDS.md` 一行 cmd 500 登记；未改任何现有 repo 文件；未 push、未 merge main）
- 契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-PRIVACY.md`（API 表、JSON 回退规则、`main.blood` 6 段精确接线片段、剪贴板排除双方案、`comp_host` 菜单 A/B 方案、设置页接线指引、诚实边界）

## 当前状态：完成（已 commit，待 integrator 应用 main/comp_host 片段与设置页 UI 接线）

### 交付：`src/privacy_cfg.blood`（914 行，纯 Blood，零 extern service，26 条测试全绿）

- **联网矩阵（8 项，全部默认关闭 0）**：`NET_UPDATE_CHECK`(0)、`NET_WEATHER`(1)、`NET_GITHUB_FEED`(2)、`NET_ICS_SUB`(3)、`NET_AI_CUSTOM_URL`(4)、`NET_WEB_SEARCH`(5)、`NET_AI_ONLINE_QUOTA`(6，预留)、`NET_CRASH_REPORT`(7，预留)；`NET_COUNT=8`、`net_valid`、`net_title`、`net_description`（逐项明确「发什么数据→发往哪个域名/服务器」；预留项如实写「当前不发送数据」）。
- **`PrivacyCfg`**（`@derive(std.Json)`）：`master_block: i32`（默认 `1` 总闸拦截一切联网；`0` 子开关生效）、`flags: Vec<i32>`（按 id，默认全 0）、`clip_persist: i32`（默认 0 仅内存）、`exclusions: Vec<str>`（默认 `["keepass","1password","bitwarden"]`）。
- **纯函数**：`cfg_default`、`default_exclusions`、`is_net_allowed`（总闸非零恒 false；未知 id/短 flags 恒 false）、`set_master_block`（只改总闸、**保留子开关记忆**，任意非零归一 1）、`set_net`（只改目标项，非法 id 无操作）、`all_blocked_now`、`should_exclude_clip`（ASCII 大小写不敏感子串；非 ASCII 精确；空/空白 pattern 忽略永不当通配符）、`contains_ci`/`ci_equal`、`add_exclusion`（trim、空忽略、ci 去重、上限 64）、`remove_exclusion`（ci 移除、空/未知忽略、可清空为合法空列表）、`sanitize`（钳制/补齐/截断）、`to_json` / `from_json`（**损坏/缺字段/错类型→保守默认：master_block=1、子项全 0、clip_persist=0、保留默认排除**）。
- 26 条测试覆盖：默认、id/标题、逐项数据去向、总闸压过全开、开总闸不擅自全开、总闸规范化、set_net 隔离、all_blocked_now、未知 id/短 flags、排除匹配（KeePassXC/1Password/Bitwarden、大小写、路径、中文目录/模式）、空 pattern 不屏蔽全部、add/remove 细节、上限 64、JSON 默认/自定义往返、14 种损坏输入回退、sanitize 钳制、短 flags 补齐、完整用户旅程、**2^8 全组合不变量**、`contains_ci` 边界、JSON 四键稳定且幂等。

### 验证结果（无 GUI、未运行 `tidebar.exe`；遵守 CPU 静默窗只跑模块级）

- `blood check` → `ok: check`
- `blood test -k privacy_cfg` → **26/26 passed**
- 仓库外临时副本（基线 `04567e2` 拷贝）套用契约 §2 全部 `main.blood` 片段（`privacy_path/load/save`、`priv_cfg`、`menu_priv_off`、内联 watcher 排除、cmd 500 切换、菜单镜像调用）+ 临时 `bridge.blood` 的 `set_priv_net_off` + `clip_poll_guarded`（包装 S2 `poll_and_capture` 的备选接法）→ **`blood check` ok**（临时副本已清理）。
- 未跑 `blood build` / 全量 `blood test`（按协调者 CPU 静默窗通知）；C++ `comp_host.cpp` 4 行菜单片段未在 scratch 编译（与既有 `tb_set_taskbar_mode` 同构，随集成 build 验证）。
- `E:/CodingXM/Tidebar/.collab/prd-wave/MENU-IDS.md` 已追加：`| **500** | 隐私：一键关闭联网总闸开关（顶级菜单，不进「面板与工具」；privacy_cfg.master_block 总闸镜像） | S1d | 待接 |`（追加在 `492–499 / 500+` 行之后，未覆盖他人条目）。

### 给 integrator 要点（详见契约）

1. `main.blood`（纯模块，无新 `provide`/`needs`）：
   - 加 `privacy_path`/`privacy_load`/`privacy_save`（`%APPDATA%\Tidebar\privacy.json`，`Win.write_atomic`）；
   - 状态加 `let priv_cfg = privacy_load()`（settings load 之后）与 `let menu_priv_off: i32 = -1`（`menu_task_mode` 旁）；
   - Dock 菜单 cmd 处理在 `cmd == 160` 前加 `cmd == 500` 切换总闸 + `privacy_save` + `repaint`；
   - 剪贴板排除二选一：当前内联 watcher（`04567e2` 形态）先读 `source_exe` 再判 `should_exclude_clip` 跳过 `read_text`；若已切 S2 `poll_and_capture`，用 `clip_poll_guarded` 包装（排除命中只推进 `cl_seq` 不捕获）；
   - 方案 B 勾选镜像：`task_mode != menu_task_mode` 块后加 `priv_mirror` 同步 `Win.set_priv_net_off`。
2. `comp_host.cpp`：方案 A 零状态一行 `AppendMenuW(m, MF_STRING, 500, L"隐私：一键关闭联网总闸");`（在 `安全与任务栏` 子菜单之后、`恢复隐藏的应用` 之前）；方案 B 带勾选（`g_priv_net_off` + `tb_set_priv_net_off` + `bridge.blood set_priv_net_off` + 菜单 `MF_CHECKED` 镜像）。
3. 设置页「隐私与联网」：按 `net_title/net_description/is_net_allowed` 列 8 项 + 总闸 + `clip_persist` + 排除名单增删（`add_exclusion`/`remove_exclusion`）+ 一键清空（`clipboard.clear_all` + 删除未来持久化文件）；本轮**未改** `panel_settings.blood`，仅契约指引。
4. `clip_persist` 持久化与一键清空 UI 本轮**未实现**（字段默认 0 与现状纯内存一致），契约 §2.5 描述了未来接入约定；所有未来联网调用点必须自行判断 `is_net_allowed(priv_cfg, NET_*)`（总闸生效时零请求）。
5. 未运行 `tidebar.exe`/GUI；未跑全量测试（CPU 静默窗）；`clip_session.blood` / `main.blood` / `comp_host.cpp` / `bridge.blood` 均未改。
