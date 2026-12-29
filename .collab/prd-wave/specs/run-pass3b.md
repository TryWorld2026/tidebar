# Pass 3B 集成执行令：补缺模块全面上屏（协调者下发，全新上下文集成 worker）

你是 Pass 3B 集成 worker。前面所有批次（Pass 1、2A–2E、Pass 3A）已合入 `main`，**全部补缺模块源码（W1–W6 交付）与契约也已合入 `main`**。你的任务是把这批已经写好并通过单测的模块**真正接进 `main.blood` / `win/comp_host.cpp` 上屏**，跑全量门禁、留真实截图与证据、如实更新 `docs/PRD-STATUS.md`。你是本批唯一修改 `main.blood` 的人。

## 第一步：完整阅读（全部在主工作树绝对路径下）
1. `E:/CodingXM/Tidebar/.collab/prd-wave/DECISIONS-APPLIED.md` 与 `E:/CodingXM/Tidebar/.collab/prd-wave/MENU-IDS.md`（菜单 cmd 唯一准绳；**优先使用协调者已为你预登记的 cmd 508–510 和 512–527 号段**，用哪个具体子号前先在 `MENU-IDS.md` 把对应行写清用途，不要与 Pass 2B–3A 已占用的 511/508–510 冲突——508 天气、509 截图历史（Pass 3A 已用）、510 壁纸、511 Stash 持久化均已登记）。**所有本批新菜单项放顶级菜单或现有面板内部控件/子菜单，绝不进「面板与工具」**（保持「面板与工具」**14 项**不变！）。
2. 前批交接契约（读最后几批结果契约了解最终 `main()` provide 链、`c_sources`、`libs`、Pill 状态变量与 push helper、统一联网门禁 helper、设置面板结构）：
   - `E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-PASS3A-RESULT.md`
   - `E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-PASS2E-RESULT.md`、`CONTRACT-PASS2C-RESULT.md`（Pill）、`CONTRACT-PASS2D-RESULT.md`（隐私总闸/联网门禁）
   - 若某契约不存在，直接读 `src/main.blood` 与 `package.blood` 确认现状，绝不覆盖已有代码。
3. **你负责接线的 6 份模块契约（必读，里面有逐字复制的真实 `pub fn` 签名和可直接改用的 `main.blood` 片段——签名以模块源码为最终准，先读源码确认）**：
   - `E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-M01-M02-AI.md`（`ai_agents`、`ai_custom`）
   - `E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-M03-M11-GH-WIFI.md`（`github_feed` + `win/github_feed.cpp`、`wifi_connect` + `win/wifi_connect.cpp`）
   - `E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-M04-M09-M10-PANELS.md`（`panel_weather`、`panel_home_extra`、`panel_wallpaper` + `win/wallpaper_ext.cpp`）
   - `E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-M06-DRAG-SHOT.md`（`settings_ext`、`panel_settings_ai`、`panel_settings_privacy`）
   - `E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-M07-M08-M12-B04.md`（`start_custom`、`hotkey_record`、`tray_pins`、`desk_menu`）

## 合并铁律（每批只累加，小步 `blood check`）
- `package.blood` `c_sources` 在现有末尾**追加**你本批用到的 `.cpp`（如 `"win/github_feed.cpp"`、`"win/wallpaper_ext.cpp"`，以及下面第 2 条若新建的安全 HTTP 文件；不需要的不加——`wifi_connect.cpp` 若只提供 XML 构建供手动 Wi-Fi 加入确认功能也可接上 `wifi_connect` 模型，自己权衡范围后决定并在报告写明）。`libs` 保持不动（所需 `winhttp`/`windowscodecs`/`ole32`/`user32` 已全部在现有 `libs` 里——若你加的文件需要额外 lib 先停下在契约核实，绝不引入 MSVC DLL）。PE 零 VC 运行时导入必须 PASS。
- `main()` `provide` 链与 `run_app` `needs` 只嵌套追加你的新 bridge `Native`（如 `tidebar.bridge_gh.Native`、`tidebar.bridge_wpx.Native`——**先从对应 `src/*_bridge.blood` 源码里复制真实命名空间名，别照我括号里的猜测写！**），前批所有 service 一个不能丢。
- 新面板逻辑 `panel_id`（`MENU-IDS.md` 已预分配，已用勿改）：**天气 `panel_id=19`**（cmd `508`）、**壁纸 `panel_id=21`**（cmd `510`）。截图历史 `20` 归 Pass 3A。打开时按现有模式设置 `panel_id` 与 `panel_w = 模块.W`、`panel_h = 模块.H`、加进弹窗 draw 分支与 `hit`/`click` 分支（`needs` 与函数签名同步），`Esc` 走现有统一关闭弹窗逻辑。

## 十项接线任务（按序小步推进，每项跑 `blood check` 并可写独立断言）
### 1. F-03 T3 Code Agents 联动（`src/ai_agents.blood`）
- 默认关闭；设置开关菜单 **cmd 512**（先在 `MENU-IDS.md` 登记行备注：F-03 Agents 状态联动开关，默认关）或 `settings_ext` 开关持久化，未开启时**零文件轮询零读取**（主循环节流块判断 `if agents_enabled` 才每 `poll_interval_ms` 读状态目录/导出文件——测试只用沙箱临时 JSON 文件路径，绝不扫描真实用户目录）。
- 用 `ai_agents` 的 `Dedup`/`observe` 与 `to_pill_text` 产出胶囊事件，push 进前批已接好的 Pill 队列（读 `CONTRACT-PASS2C-RESULT.md` 找真实 `pill_push` 变量/helper 名）。点击该 Agents 胶囊事件时按 `open_plan` 执行：优先激活匹配的 T3 Code 窗口（可用现有窗口枚举激活函数）并把 `thread_id` 写入剪贴板（测试前备份用户剪贴板文本，`finally` 恢复）+ 显示提示；**绝不自动批准权限、绝不自动发送回复**（代码与测试都不存在此路径）。
- 实机测试：在沙箱目录写模拟 T3 线程状态 JSON fixture（question → permission → done 状态迁移）验证胶囊依次出现对应文案、去重不重复弹、关闭开关后立刻停止轮询。截图存 `docs/verify/m2/p3b-agents-*.png`（截图不得含敏感数据，fixture 全用虚构项目名 `"demo-app"`）。

### 2. F-01 自定义 HTTPS URL / Smooth schema（`src/ai_custom.blood`）
- 默认关闭，受 `privacy_cfg` 联网权限与 Pass 2D 的统一联网门禁/总闸双重约束；设置开关菜单 **cmd 513**（登记用途：F-01 AI 自定义 HTTPS 额度源开关，默认关）或 AI 面板内开关。
- **HTTP 层安全修正**：W1 发现 `win/net_winhttp.cpp` 的旧 `tb_http_get` 接受 `http://` 且未显式禁 Cookie。**不要改变旧 `tb_http_get` 行为影响现有调用方**；新建一个小型自包含 TU `win/http_clean.cpp` 导出 `tb_httpc_get_https`（只用 `winhttp`（已在 libs）：强制 `https://` 443、禁 Cookie/凭据（`WinHttpSetOption` 或手动请求不加 `WINHTTP_OPTION_COOKIES` 自动 Cookie——查 WinHTTP 文档：默认 WinHTTP 不启用 Cookie jar，显式不加任何 Cookie 头即可，并禁用自动跨 host 重定向返回 3xx 错误）、超时 ≤3s、响应 ≤256KB），配新文件 `src/http_clean_bridge.blood`（命名空间照项目 bridge 惯例，不 import 进纯模型测试）接入 `provide`。先用 `ai_custom.valid_https_url(url)` 校验（拒绝 `http://`、内嵌 `user:pass@` 凭据、localhost/内网 IP）再允许发起请求。
- **自动测试零外网**：测试用本地 JSON fixture 字符串直接喂 `ai_custom.parse_smooth_one` / 合并函数验证 Smooth schema（多窗口百分比、ISO8601 重置时间）与 `panel_ai` 展示合并；验证 `http://` / `127.0.0.1` / 总闸关闭时 `should_fetch` 返回 false 不发请求；对 `tb_httpc_get_https` 只测非法非 HTTPS 参数直接返回负错误码（不触网）或离线参数校验，不访问真实外网 URL。

### 3. X-10 GitHub 公开活动 feed（`src/github_feed.blood` + `win/github_feed.cpp`）
- `package.blood` `c_sources` 加 `"win/github_feed.cpp"`；`github_feed_bridge` 的 `Native` 加进 provide/needs（签名读源码确认）。
- 默认关闭（隐私门 `privacy_cfg` + 统一联网总闸），用户在设置/菜单 **cmd 514**（登记：X-10 GitHub 公开活动 feed 开关，默认关）开启并配置公开用户名后才按低频节流（如 15 分钟）调用 `tb_gh_fetch` 拉取 `https://github.com/<user>.atom`（`tb_gh_valid_user` 先校验）。新岛默认**不新增常驻岛槽位**——feed 摘要/热力格显示在**系统信息面板/AI 或 Home 扩展子页或点击天气/时钟扩展区**（选一个现有可安全承载区域绘制或在顶级菜单「GitHub 活动预览」打开独立小弹窗绘制 `github_feed` 的摘要/格子模型文本——若需新建 draw 可用 `Win` 文本绘制在现有面板里，**绝不改变默认 bar 几何或岛像素**）。
- 自动测试零外网：把本地 Atom XML fixture 字符串直接喂 `github_feed` 的 `parse_atom` 与热力/摘要函数，断言解析条数、XML 实体解码、日期分桶正确；验证默认关时不发起 `tb_gh_fetch`、非法用户名（含 `--`、路径斜杠、超长）被拒。若接了 UI 显示截图验证渲染。

### 4. E-02 天气面板 `panel_weather`（`panel_id=19`、cmd `508` 顶级菜单）
- 菜单 cmd `508`（`MENU-IDS.md` 已登记）放顶级菜单：打开时 `panel_id = 19`、`panel_w/h = panel_weather.W/H`、绘制分支调 `panel_weather.draw`（`needs` 与源码签名对齐）并接 `hit`/`click` 动作。
- 默认 `enabled=false` 画隐私说明与开启按钮；联网受 `privacy_cfg` 和总闸约束。联网拉取 URL 用 `panel_weather` 自带的完整 URL 构造函数（W5 在 `panel_weather.blood` 里新增了带 hourly/7 天的 `forecast_url_full` 与 `geocode_url_full`——**读源码确认真实函数名**），拉取后喂回 `panel_weather` 的解析/设置函数更新 state（缓存节流 `weather.CACHE_TTL_S`）。
- **自动测试零外网**：通过调用 `panel_weather` 的本地 JSON 注入函数（如 `set_forecast_json` / `set_geo_results` 真实函数名读源码）喂 Open-Meteo 格式本地 fixture JSON，验证 24 小时 + 7 天渲染、温度格式化、`weather.ATTRIBUTION` 署名存在、图标绘制非空（截图 `p3b-weather.png`），并断言 `should_auto_fetch` 在默认关与总闸关闭时不拉取。在 PRD-STATUS E-02 备注如实写「面板与渲染/fixture 已实机验证；真实外网 Open-Meteo 拉取默认关未在自动测试连外网」。

### 5. C-06 Home 后三卡片 `panel_home_extra`（笔记/天气/系统，card_id 6/7/8）
- 先读 `src/panel_home_extra.blood`（`CONTRACT-M04-M09-M10-PANELS.md`）真实 `draw_*`/`hit_*` 签名（参数化 `cx, cy, w, h`）与 `src/panel_home.blood` 的 `home_draw_cfg`/`home_hit_cfg`。
- **不改变默认 Home 尺寸与首屏像素（铁律）**：Home 窗口 `panel_w`/`panel_h` 与 `verify-panels.py`/`verify-wave2-panels.py` 的期望尺寸保持一致！实现方式推荐：在 Home 面板增加一个**内部扩展子页切换入口**（例如利用现有标签轨道末尾新增一个小「更多」标签或齿轮旁小按钮，若担心改变首屏像素则**在顶级菜单「Home 卡片显示开关」里加一项「查看附加卡片（笔记/天气/系统）」或复用现有 Home tab 循环键**——选一个默认首屏像素 100% 不变、尺寸不变的方案并在契约写清）。切到「附加卡片」子页时绘制开启的额外卡片（`mask_for(home_cards_st)` 对应 bit 32/64/128，与菜单 `331/332/333` 开关联动：关掉天气卡则不画也不响应命中），并在该子页用 `panel_home_extra` 的 hit 处理点击（如打开对应主面板 `panel_weather`/`panel_id=9` 等安全跳转，不弹系统应用）。
- 截图验证：默认 Home 首屏截图与基线一致；切到附加卡片子页能看到笔记摘要与系统摘要（天气卡默认关显示关闭提示或按掩码不画）、菜单切换 cmd `332` 后天气卡出现/消失且命中不串位。若首屏为容纳 tab 增减 1 个标签像素必须改布局，先证明 `verify-panels` 不受影响并写明原因，优先零首屏变化方案。

### 6. E-03 壁纸面板 `panel_wallpaper`（`panel_id=21`、cmd `510` 顶级菜单）+ `win/wallpaper_ext.cpp`
- `c_sources` 追加 `"win/wallpaper_ext.cpp"`，`wallpaper_ext_bridge` 的 `Native` 加进 provide/needs。`panel_wallpaper.blood` 本身不 import bridge（纯模型/draw），由宿主调用 `tb_wpx_*`（按 bridge 文件真实函数名）获取当前壁纸路径/目录图片列表/解析颜色后传给 `panel_wallpaper` 状态。
- 壁纸来源目录用用户图片目录（只读枚举 `Pictures` 下常见图片，若不存在则回退内置纯色色板）；**「应用壁纸」按钮**：调用现有 `win/wallpaper.cpp` 的壁纸设置导出（读 `wallpaper_bridge.blood` 确认函数名）——**自动测试绝不点击「应用壁纸」、绝不调用任何写壁纸原生函数**（只测目录枚举/颜色解析/选中态切换/适配模式切换与面板渲染截图 `p3b-wallpaper.png`，并用只读 `tb_wpx_current` 断言测试前后用户真实壁纸路径字符串完全相等！）。在 PRD-STATUS 备注诚实说明「壁纸应用执行仅用户手动触发，自动测试验证模型与只读接口且确认原壁纸未变」。

### 7. F-05 设置中心扩展页（`settings_ext` + `panel_settings_ai` + `panel_settings_privacy`）
- 先读 `src/panel_settings.blood` 页签结构、`src/main.blood` 中 `panel_id == 5` 的设置绘制与 `SetState`/`draw_ex` 调用处（Pass 1 已接就地编辑，**严禁破坏 Pass 1 `draw_ex`/`SetState` 的就地编辑测试与签名**）。
- 在设置面板**内部**新增页签/入口（如「AI」与「隐私」扩展页，或在现有页签条增加标签并同步设置面板尺寸期望——优先不改变设置面板默认首屏标签与首屏像素，或若必须扩展页签条宽度/高度，则同步更新 `tools/verify-panels.py` 的 `PANELS` 尺寸期望并保证 `verify-panels` 通过！选哪个方案由你读代码后评估，契约写明）。
- 持久化：`settings_ext.json` 放 `%APPDATA%\Tidebar\` 下（宿主用 `Env`/`Fs` + `Win.write_atomic` 读写，调 `settings_ext.to_json`/`from_json`）。开关切换立即保存并同步运行时状态（如 `ai_agents` 开关、自定义 URL 开关、联网权限矩阵映射到 `privacy_cfg` 或对应功能开关；隐私总闸状态联动显示 Pass 2D 的总闸）。
- 「导入配置」「恢复默认」必须走 `panel_settings_privacy` 内置的 `confirm_pending` 二次确认流（第一次点击进入待确认态，第二次确认才应用 `import_merge`/`reset_defaults`），文件选择路径在测试环境用参数/沙箱固定测试文件而非弹模态系统文件对话框阻塞自动化（用户手动点击可用文件选择，测试钩子走预设路径分支）。在沙箱测试导入合法 JSON 合并、非法 JSON 不破坏现有配置、恢复默认后联网项全 false。

### 8. G-01 热键录制 `hotkey_record` 接入快捷键设置（复用 Pass 2C 的 `hotkey_table` 持久化）
- **先读 `CONTRACT-PASS2C-RESULT.md`** 找到 Pass 2C 怎么存 `hotkeys.json`、变量名与读写 helper（`hotkey_table` 15 键模型）——**必须写同一套存储格式与变量**，绝不另起互不兼容的第二份 `hotkeys.json`！
- 在快捷键设置列表（Pass 2C 接的位置）提供「点击项进入录制」交互：录制态把面板收到的 `ev.kind` 键盘按下事件（`vk` 与 Ctrl/Shift/Alt/Win 修饰状态）喂给 `hotkey_record.key_down`；Esc 取消返回原绑定；`Ctrl+Alt+Shift+R` 任何方向尝试都拒绝并显示原因；与现有绑定冲突显示冲突提示；`REC_VALID` 后确认写入 `hotkey_table` 并保存 `hotkeys.json`、刷新全局热键注册（调用 Pass 2C 的刷新函数）。
- 测试用 `TIDEBAR_TEST_KEYS` 或面板 `hit`/`key` 内部事件入口合成（不要往全局键盘钩子注入真实按键拦截用户打字）：验证录制 `"Ctrl+Alt+T"` 成功并持久化到沙箱 `hotkeys.json`、录制裸字母 `A` 判无效（防吞打字）、尝试把普通键绑成 `Ctrl+Alt+Shift+R` 被拒、紧急恢复键本身不可改、Esc 取消不改原值。测试后退出录制模式并恢复沙箱/真实配置原状。

### 9. X-09 托盘 Pin（`tray_pins`）与 A-07 `desk_menu` 菜单模型接入
- `tray_pins`：读 `CONTRACT-M07-M08-M12-B04.md` 与 `src/tray_pins.blood` 签名，在托盘面板（`panel_id=10`）或托盘右键菜单提供 Pin/取消 Pin 与 Pin 优先排序展示（宿主维护 `TrayPinCfg` 存独立 `tray_pins.json`，用 `tray_pins.apply_pins` 把 pinned 项排前面并计算 `show_overflow_count` 徽章——注意**不要破坏 Pass 1/2 托盘面板真实图标 `draw2` 与 `verify-tray.py`**！`verify-tray.py` 若对排序有特定预期，把 Pin 功能做成默认 `pinned_names` 为空时 `apply_pins` 结果与原列表顺序**逐元素完全一致**，这样默认零回归）。测试：默认空 Pin 顺序不变；Pin 某个 fixture 名称后提升顺序与持久化 JSON 往返正确。对于契约指出 `tray_host` 缺的原生导出（双击/新窗口/PID 等）诚实写进备注不伪造。
- `desk_menu`：把 `src/desk_menu.blood` 的 `items(...)`/`action_of(...)` 接到一个安全入口——推荐在 Dock 顶级菜单新增一个**「桌面与系统」子菜单**（cmd 父菜单或直接用 `MENU-IDS.md` 里预留给你的 `516–525` 号段登记具体子项 cmd，每个菜单项 cmd 与 `desk_menu` 菜单 id 在宿主处做显式映射表），显示深色/浅色勾选等状态。子项动作通过 `action_of` 分发：显示设置/个性化可只在用户手动点击时打开 `ms-settings:` URI（自动测试**不打开**系统设置窗口以免遮挡，改测 `action_of` 返回 URI 字符串与菜单构建数量/`ids_unique` 正确）；「任务管理器」「文件资源管理器」「终端」自动测试只验证映射目标字符串不启动进程；「恢复任务栏」只调用现有 `survival` 恢复函数（测试走 `TIDEBAR_SURVIV_MOCK=1` 或仅验证映射分支不执行隐藏/恢复真实任务栏）。

### 10. 收尾一致性
- 若 Pass 2B 未接完 B-04 `start_custom` 的三显示开关或 `wifi_connect` 的 Wi-Fi 密码加入安全计划入口，在本批补齐（卸载仍然只跳 `ms-settings:appsfeatures` 或确认取消，绝不执行真实卸载；Wi-Fi 连接只生成计划 XML/命令预览与确认取消或跳 `ms-settings:network-wifi`，**绝不自动连接/断开用户 Wi-Fi**）。

## GUI 互斥锁、沙箱与配置保护
- 所有 `tidebar.exe` / `verify-*.py` / `m0_gate` 必须在 `E:/CodingXM/Tidebar/.collab/gui_run.py` 锁内（自带全量后台窗口隔离，**不嵌套**）：
  - 官方 M0：`PYTHONUTF8=1 python E:/CodingXM/Tidebar/.collab/gui_run.py --owner pass3b -- python tools/run_quiet_gate.py`
  - 单脚本：`PYTHONUTF8=1 python E:/CodingXM/Tidebar/.collab/gui_run.py --owner pass3b -- python tools/verify-panels.py`
- 配置双保险：临时 `APPDATA`/`LOCALAPPDATA` + **真实 `%APPDATA%\Tidebar` 与 `%LOCALAPPDATA%\Tidebar` 测试前完整备份、`finally` 恢复**（C++ `SHGetKnownFolderPath` 不读 env！）；剪贴板若测 Agents 点击复制则先备份文本后恢复；`PYTHONUTF8=1`。
- 全程默认关闭的功能在测试结束后恢复为默认关（包括沙箱与真实目录配置里的开关——这样后续跑 `m0_gate` 或用户双击 `tidebar.exe` 时，默认界面与 `m0_gate` 像素基线完全一致，不会冒出天气卡、GitHub 卡或 Agents 弹窗！）。**在跑官方 `m0_gate` 前务必确认真实配置目录是干净默认配置**（先备份真实目录→用一个干净的默认配置环境跑 `m0_gate` 确保它 19/19 过→再恢复用户原配置目录）。

## 完成交付标准
1. 门禁：`blood check`、`blood test`（基线只增不减全绿）、`blood build`（PE 零 VC 导入）、官方 `m0_gate` **19/19**（锁内、干净默认配置环境）、`tools/verify-panels.py`（14 项尺寸核对）/`verify-startmenu.py`/`verify-wave2-panels.py`/`verify-tray.py` 回归通过（锁内）、新增 `tools/verify-pass3b-*.py`（覆盖上述 10 块的真实状态切换与绘制像素/文本断言、安全拒绝分支与沙箱隔离验证）全过、`check-license.py` 与 `check-prd-coverage.py` PASS。截图存 `docs/verify/m2/p3b-*.png`（清晰美观，能看清面板真实内容）。
2. `docs/PRD-STATUS.md`：更新 F-03、F-01、X-10、E-02、E-03、C-06、F-05、G-01、X-09、A-07、B-04、D-02 等涉及行的代码位置（补全真实文件）、测试脚本（含新增 `verify-pass3b-*.py`）与截图路径；严格按 `docs/PRD.md` 验收列与「已完成」定义评估（有未做原生支持的子项就保持 `进行中` 或标 `受限交付` 并写清具体缺口，**绝不虚标已完成**）。`docs/SMOOTH-PARITY.md` 追加 Pass 3B 记录。
3. Commit 到你自己分支，`git status` 干净（必要时 `git add -f` 被忽略的 `.log` 证据，或优先使用 png/json 证据路径）；不 push、不 merge main、不开 PR。
4. 写主工作树绝对路径：
   - `E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-PASS3B-RESULT.md`（最终 `c_sources`/`libs`/provide 链、菜单 cmd 表、新增 `panel_id` 分支位置、各开关默认状态与配置文件名、给最终全量验收 worker 的注意事项）。
   - `E:/CodingXM/Tidebar/.collab/prd-wave/status/pass3b-integrator.md`（基线、最终 commit、各项精确测试数字、截图清单、未完成/受限项与原因）。
