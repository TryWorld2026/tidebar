你是 Tidebar PRD 冲刺的并行子工作树 worker。仓库 Tidebar（Blood 0.0.25 + C++20，MIT）。
铁律：只改/新建你名下的文件；绝不 push、绝不 merge main；**禁止运行 `tidebar.exe`、禁止 Tidebar GUI verify、禁止 `taskkill`**（Integration Pass 1 integrator 正在独占 Tidebar GUI 测试！只允许你自己的独立只读探针 exe 运行且不动鼠标键盘、不抢前台）；绝不修改用户系统状态。验证优先 `blood test -k <你的模块>` 与 `blood check`（全量 `blood test` 跑前注意若收到 CPU 静默广播则暂缓）。你在同一工作树 `C:/Users/18225/orca/workspaces/Tidebar/b5-tray-plus`，先 `git status` 确认干净再 `git merge main` 对齐最新 main。
Blood 规则：`let` 可重赋值、无 `let mut`、`mut` 参数、无分号、`while`、顶层 `test`；含 `str` 的 struct 不加 `@derive(Copy)`；字符串跨 FFI 用 `u64 ptr_addr + u64 byte_len` 或 `mut out: [u8]`。共享文件写绝对路径 `E:/CodingXM/Tidebar/.collab/prd-wave/...`。菜单编号分配：不得与「面板与工具」子菜单冲突，你的菜单项放 Dock 顶级菜单（不进「面板与工具」）。

# 任务 E-03/E-02：屏幕使用时间面板（`E-03` 模型接线用面板）+ 电池 20%/10% 低电量提醒纯模型（`E-02`）
状态文件：`E:/CodingXM/Tidebar/.collab/prd-wave/status/screen-battery.md`
契约文件：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-SCREEN-BATTERY.md`

## 你的文件（只允许新建这两个；不改 `screentime.blood`、`main.blood` 或任何现有文件）
- `src/battery_alert.blood`（namespace `tidebar.battery_alert`：纯电池低电提醒状态机 + 格式化 + 测试）
- `src/panel_screen.blood`（namespace `tidebar.panel_screen`：屏幕使用时间 + 电池状态展示面板，纯绘制参数传入不调 `screentime` bridge，测试同文件；`W=520, H=440`，`panel_id = 17` 预留给你，菜单 `cmd = 316` **放 Dock 顶级菜单（不进「面板与工具」）**，菜单文字 `屏幕使用时间…`）
共享：`CONTRACT-SCREEN-BATTERY.md`、`status/screen-battery.md`（绝对路径写主工作树共享目录）。

## 先读（只读）
- `src/screentime.blood`（`screentime.blood` 已有 659 行按日/app 聚合模型、7 日趋势、空闲判定、JSON 存储、30 天保留——通读它的 public struct 和函数签名：宿主采样事件应该调用哪个 `record`/`add`/`tick` 函数、怎么取 `7 日趋势` 数组和 `今日各应用时长` 列表、怎么编码 JSON 持久化！你的契约直接给出调用 `screentime` 现有函数的 `main.blood` 接线片段，而你的面板只负责画！）。
- `src/bridge.blood` 的 `bat_present/bat_pct/bat_charging`（E-02 电池状态 FFI 已存在，`main` 已 provide `bridge.Win`）与 `src/widgets.blood`（环形/进度几何）。

## 交付 A：`src/battery_alert.blood`（纯状态机 + ≥ 10 条测试）
- `AlertState { armed20: bool, armed10: bool, plugged_prev: bool }`：`new_alert()` 初始 `armed20=true, armed10=true`；`check(mut st, pct: i32, present: i32, charging: i32) -> i32`（返回 `0` 无 / `20` 首次跌破 20% / `10` 首次跌破 10%）：`present != 1` 返回 0；插入电源充电中（`charging == 1`）或电量回升 >25% 重新武装 `armed20=true, armed10=true`；电量 `<=20 && >10` 且 `armed20` 且未插电时触发一次 20 并置 `armed20=false`；电量 `<=10` 且 `armed10` 且未插电时触发 10 并同时置两个 false。测试覆盖：一次只报一次不重复轰炸、低于 20 不报 20 直接低于 10 时两档都不误重复（定义清晰：低于 10 时若尚未报过 20 可只报最严重的 10 或依序报 20——选「当前档优先，报 10 即消费 20 标记」写清测试）、插电恢复后重新武装、拔电再降再次提醒、无电池设备不触发。
- `battery_line(pct, charging, present) -> str`（`78% · 充电中` 等）与格式化时长 `fmt_minutes(m) -> str`（`1 小时 23 分` / `45 分钟`）。

## 交付 B：`src/panel_screen.blood`（纯绘制面板）
- `draw(px, py, p, today_min: i32, week_vals: Vec<i32>, apps_names: Vec<str>, apps_min: Vec<i32>, bat_line: str)` 与 `hit(x, y) -> i32`（右上关闭 id `210` 和「壁纸下一张」小按钮 id `20` 可选——`wallpaper` bridge 已在 main provide 可对接）：上半「今日屏幕使用」大数字（`X 小时 Y 分钟`）+ 电池状态小字；中部**7 日柱状趋势图**（7 根圆角柱：用 `draw.rr` 按高度比例画，今天那根 accent、其余淡 `track` 色，下方星期/日小字；max=0 时不除零画空态基线）；下部「使用最多应用」Top 4 行（应用名 + 时长 + 细进度条）。所有元素在 `[0,W]×[0,H]` 内互不重叠，空数据有柔和空态。
- ≥ 10 条测试：柱高比例与最大归一化、max=0 不崩、`hit` 与绘制对齐、空应用列表空态、电池行格式。

## 契约（给 integrator）
写精确 `main.blood` 接线片段：①如何调用 `src/screentime.blood` 的采样/记录函数在主循环每 ~30s（单调时钟节流）采样前台应用与使用时长、并定期写 `screentime` JSON（按 `screentime.blood` 自己的存储/编码 API 写——先读清楚它是否自带 `save/load` 路径函数，`settings.blood` 用 `std.sys.Fs`）；②`cmd == 316` 顶级菜单打开 `panel_id = 17`（从 `screentime` 模型读今日分钟、7 日 `Vec<i32>`、Top app `Vec<str>`/`Vec<i32>` 填充 main 缓存 Vec，面板打开时刷新一次并每 10s 刷新缓存）；③`pan_vis == 17` 绘制分支与点击（关闭 id 210 设 `panel_id = 0`；壁纸按钮 id 20 调 `bridge_wp` 下一张壁纸）；④电池提醒接入：主循环每 60s 读 `Win.bat_pct()` 等调 `battery_alert.check` → 返回 20/10 时用中央胶囊或 `Win` 提示（若 `pill` 尚未接线就先调系统托盘气泡不可用则 `repaint` 并在契约说明接 `pill_push` 片段）。在仓库外临时副本套好补丁跑 `blood check` 验证片段可编译（若 `screentime` 真实函数签名与片段不符务必改到编译通过再提交！）。commit 你的两个新文件，worker_done 简明回报。目标 35 分钟。
