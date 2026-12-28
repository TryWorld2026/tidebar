你是 Tidebar PRD 冲刺的并行子工作树 worker。仓库 Tidebar（Blood 0.0.25 + C++20，MIT）。
铁律：只改/新建你名下的文件；绝不 push、绝不 merge main；**禁止运行 `tidebar.exe`、禁止 Tidebar GUI verify、禁止 `taskkill`**（Integration Pass 1 integrator 正在独占 Tidebar GUI 测试！只允许你自己的独立只读探针 exe 运行且不动鼠标键盘、不抢前台）；绝不修改用户系统状态。验证优先 `blood test -k <你的模块>` 与 `blood check`（全量 `blood test` 跑前注意若收到 CPU 静默广播则暂缓）。你在同一工作树 `C:/Users/18225/orca/workspaces/Tidebar/s5-audio-net`（你的 S5c 刚合入 main），先 `git status` 确认干净再 `git merge main` 对齐最新 main。
Blood 规则：`let` 可重赋值、无 `let mut`、`mut` 参数、无分号、`while`、顶层 `test`；含 `str` 的 struct 不加 `@derive(Copy)`；字符串跨 FFI 用 `u64 ptr_addr + u64 byte_len` 或 `mut out: [u8]`。共享文件写绝对路径 `E:/CodingXM/Tidebar/.collab/prd-wave/...`。菜单编号分配：不得与「面板与工具」子菜单冲突，你的菜单项放 Dock 顶级菜单（不进「面板与工具」）。

# 任务 Wi-Fi 列表可视化面板：`src/panel_wifi.blood`（D-02 / X-08 Wi-Fi 列表展示与系统设置连接入口）
状态文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/status/wifi-panel.md`
契约文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-WIFI-PANEL.md`

## 严格文件边界（只新建这一个文件；不改 `net_audio.cpp`、`panel_quick.blood`、`main.blood` 或任何现有文件）
- 新建 `src/panel_wifi.blood`（namespace `tidebar.panel_wifi`，测试同文件；纯绘制/命中/动作解析，**不在面板内直接调 `bridge_na.Native`**——数据由宿主传入 `names: Vec<str>, signals: Vec<i32>, secured: Vec<i32>, connected: Vec<i32>`，这样 `needs` 只需要 `tidebar.bridge.Win` 和 `std.mem.Arena`，不依赖 integrator 的 provide 顺序）。
尺寸 `W = 420.0, H = 500.0`；`panel_id` 分配 **18**（避免与 12..17 冲突），菜单 `cmd` 分配 **317**（**放 Dock 顶级菜单（不进「面板与工具」）**，菜单文字 `Wi-Fi 网络…`）。

## 先读（只读）
- 你自己的 `src/net_audio_bridge.blood` 里 Wi-Fi 相关桥函数名（`wifi_count`、`wifi_ssid`、`wifi_signal`、`wifi_secured`、`wifi_connected` 精确名称与返回值单位——信号 0..100 还是 0..1 读你 C++ `tb_na_*` 代码确认！）；
- `src/panel_tray.blood` 或 `src/panel_home.blood` 的最新 `card_bg/track_bg` token 写法与几何测试风格；`tidebar.draw` 的原语（`rr/rrs/circle/arc/label`）。

## 交付：`src/panel_wifi.blood`
1. 视觉（Smooth Wi-Fi 子页质感）：
   - 顶部返回/标题「Wi-Fi 网络」+ 右上「刷新列表」按钮（id `10`）+ 右上关闭 ×（id `210`）；
   - 网络列表（最多 8 行可滚，行高 ~50 DIP）：左侧**扇形 Wi-Fi 信号图标**（用 3 条 `arc` 弧或 3 个同心圆环/弧段按信号强弱着色：已连接 `p.accent`，其它强信号 `p.text`、弱信号 `p.dim`）+ SSID 名称（截断）+ 右侧状态文字（已连接显示 `已连接` accent 色，加密网络画小锁形状小矩形+弧，开放网络画 `开放` `p.dim` 小字）+ 信号强度百分比/格数；
   - 点击某一行 → `hit` 返回 `100 + row`（行点击），点击「连接」动作返回给宿主：宿主对**已连接网络**点击提示已连接、对其它网络**诚实跳转系统 Wi-Fi 设置页连接密码**（PRD M3 允许的回退且必须诚实说明「密码输入在 Windows Wi-Fi 面板完成」，不做假连接输入框！）；
   - 底部一行主按钮「打开 Windows Wi-Fi 设置以连接/输密码」（id `20`，accent 实心按钮 `p.on_accent` 文字）+ 小字说明（诚实写明 Wi-Fi 密码连接由 Windows 原生面板处理）；空列表空态「未发现可用 Wi-Fi 网络」。
2. `hit(x, y, count) -> i32`、`click_action(id) -> i32`（返回宿主动作码：`WA_NONE=0, WA_REFRESH=1, WA_OPEN_SETTINGS=2, WA_CLOSE=3, WA_PICK_NET=4`，行点击配合索引编码或 `sel` 参数 —— 定义清楚 id 编码并在测试与契约里写全，宿主拿到 `WA_PICK_NET` 时直接用点击的 row 打开系统 Wi-Fi 设置并刷新）。
3. ≥ 12 条测试：所有几何在面板内不重叠、`hit` 先判按钮后判行、不同行 id 映射正确、`WA_*` 动作映射、信号弧颜色/段数纯函数、空态与滚动。

## 契约（给 integrator 的接线片段）
1. 菜单 cmd **317** 加在 `win/comp_host.cpp` 顶级菜单（紧跟「面板与工具」之后的顶级项或加进一个顶级「网络与设备」项——最简单：`AppendMenuW(m, MF_STRING, 317, L"Wi-Fi 网络…");` 直接放顶级菜单，确认现有顶级菜单索引断言脚本（读 `tools/verify-x02.py`/`verify-panels.py` 是否断言顶级菜单顺序或只找子菜单——若有索引断言在契约给出同步更新片段））。**不要加进「面板与工具」子菜单**。
2. `main.blood`：打开 cmd 317 时调你的 `bridge_na.Native` Wi-Fi 函数刷新列表并填进 main 缓存 `Vec<str>/Vec<i32>`（写出调用的真实 bridge 函数名与 buffer 读取代码——先 `refresh` 或调你 `net_audio` 里触发 Wi-Fi 列表刷新的导出（读 `net_audio_bridge.blood` 看 Wi-Fi 列表是自动包含在 `refresh()` 里还是单独函数！按真实 API 写））；`panel_id = 18, panel_w/h = panel_wifi.W/H`；`pan_vis == 18` 绘制分支（坐标 `pf_vis.rect`）、`panel_id == 18` 点击分支（刷新重读缓存、打开设置用 `bridge_launcher.Native.open_target` 打开 `ms-settings:network-wifi`（或 `ms-settings:wifi` 写最通用的 `ms-settings:network-wifi`）、关闭设 `panel_id = 0`）。
3. 给 Quick 面板 Wi-Fi 磁贴点击可跳转此面板（可选建议写契约，不动 `panel_quick` 代码）。
4. 在仓库外临时副本套补丁跑 `blood check` 验证可编译。commit 你的 `src/panel_wifi.blood`，worker_done 简明回报。目标 25 分钟。
