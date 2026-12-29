# 补缺 Worker W5：天气面板（E-02 天气部分）+ Home 后三卡片（C-06）+ 壁纸面板（E-03 壁纸部分）

先读并严格遵守：`E:/CodingXM/Tidebar/.collab/prd-wave/MODULE-WORKER-RULES.md`。
再读 `E:/CodingXM/Tidebar/.collab/prd-wave/PRD-MODULE-ACCEPTANCE.md` 中 `## E-02`（重点看天气/Open-Meteo/24 小时 + 7 天预报/署名/隐私段落）、`## C-06`（看 8 张卡片具体是哪 8 张及后三张的验收要求！先读 PRD 原文确认后三张到底是什么，别凭猜）、`## E-03`（壁纸相关原文）与 `## X-10`（壁纸调色板/开关相关原文）。

## 允许新建的文件（严格只这些，禁止改任何已有源码）
1. `src/panel_weather.blood`（≥ 20 单测，测试名含 `panel_weather`）
2. `src/panel_home_extra.blood`（≥ 15 单测，测试名含 `panel_home_extra`）
3. `src/panel_wallpaper.blood`（≥ 16 单测，测试名含 `panel_wallpaper`）
4. `win/wallpaper_ext.cpp`（自包含 TU，只读/纯内存导出，**绝不写用户真实壁纸**；导出前缀 `tb_wpx_`）
5. 如需声明 `wallpaper_ext` FFI，可加 `src/wallpaper_ext_bridge.blood`（纯 FFI 声明，**不被 `panel_wallpaper.blood` import**，由未来宿主 `main.blood` `needs`）

## 先读的现有文件（只读，学习 API）
- `src/panel_calendar.blood`（draw 签名 `needs { tidebar.bridge.Win, std.mem.Arena }`、`tidebar.draw.*` 原语与颜色 `tidebar.palette.Palette` 的用法）
- `src/weather.blood`（**已有** `ATTRIBUTION`、`Current`、`Day`、`Forecast`、`Geo`、`icon_id`、`desc_zh`/`desc_en`、`parse_forecast`、`parse_geo`、`geocode_url`、`forecast_url`、`format_temp`、`is_fresh`、`CACHE_TTL_S` 等，先读全文理解 struct 字段名！直接 `use tidebar.weather` 或项目对应 import 语法复用，不要重复造解析器）。
- `win/weather.cpp` 是否存在（`Glob win/*weather*` / 看 `src/weather_bridge.blood` 或 `win/net_winhttp.cpp` 里的天气拉取导出）——契约里告诉宿主用哪个已有函数拉 `forecast_url`/`geocode_url`，不要在测试里真发网络请求。
- `src/home_cards_cfg.blood` 与 `src/panel_home.blood` 顶部的 `HMASK_*` 常量与 `home_cards_cfg` 卡片 ID（1..8 分别是什么卡——PRD C-06 8 张卡与 `home_cards_cfg` 的 8 个槽位对应关系要读清楚！S6e 目前只画了 5 个区块，bit 位已定义但尚未画的卡片位是哪些，读 `src/home_cards_cfg.blood` 源码确认）。
- `win/wallpaper.cpp`（现有壁纸取色/设置函数签名，只读当前壁纸路径等导出）、`src/screentime.blood`（系统摘要数据如在线时长可用字段）、`src/sysinfo.blood`（系统摘要）。

## 1. `src/panel_weather.blood`（天气面板，逻辑 `panel_id=19`，菜单 cmd `508` 顶级）
- `pub const W: f32 = 420.0`、`pub const H: f32 = 480.0`（若按 PRD 需微调允许，但导出 `W`/`H` 供宿主读取）。
- 纯 UI 状态 `WeatherUi`：`city_query: str`（输入框文本）、`searching: bool`、`geo_candidates: Vec<tidebar.weather.Geo>`（或自定义轻量候选 struct 含名称/纬度/经度/行政区，`Geo` 若字段合适直接用 `weather.Geo`）、`geo_sel: i32`、`forecast: Option<tidebar.weather.Forecast>`、`fetched_at: i64`、`city_label: str`、`lat: f64`、`lon: f64`、`enabled: bool`（**默认 false，未开启时不自动联网**）、`tab_hourly: bool`（或 24h 横向条 + 7 天列表同屏显示，按 PRD 要求排）、`hover: i32`、`error_msg: str`。
- `hit(x, y) -> i32` / `click(st, id) -> i32`（或 `apply_action` 纯状态转移返回要宿主执行的副作用枚举）：区分 `ACT_TOGGLE_ENABLE`（用户显式开启天气开关）、`ACT_GEOCODE_QUERY`（触发城市搜索，由宿主调 `weather.geocode_url(city_query)` 拉取后喂回 `set_geo_results(st, json_text)`）、`ACT_PICK_GEO`（选中城市候选，设置 `lat/lon/city_label` 并触发预报刷新）、`ACT_REFRESH`（手动刷新，受最小节流间隔如 60s 限制）、`ACT_CLOSE`、左右/上下滚或点选某个小时详情。
- 纯辅助：`city_input_append` / `city_input_backspace`（**UTF-8 安全删除整码点，绝不劈开中文 UTF-8 continuation byte**——参考 UTF-8 尾字节 `0b10xxxxxx` 规则写，单测中文「北京」逐字退格与混合 emoji/ASCII）、`set_forecast_json(st, text, now_sec) -> bool`（调用 `weather.parse_forecast`，成功更新 `forecast` 与 `fetched_at`，失败保留旧数据并写友好错误提示）、`should_auto_fetch(st, net_allowed, now_sec) -> bool`（未开启/无坐标/`net_allowed=false`/缓存未过 `weather.CACHE_TTL_S` 均 false）。
- `draw(px, py, p, st, now_sec)`（严格 `needs { tidebar.bridge.Win, std.mem.Arena }`，配色风格与 `panel_calendar`/`panel_home` 一致：卡片 `card` 背景、圆角、弱分割线、Smooth 质感 token）：
  - 头部：城市名 + 当前温度大字（`weather.format_temp`）+ 天气描述（`weather.desc_zh`）+ **原创矢量天气图标**（用 `tidebar.draw` 基础圆/线/圆角矩形组合画晴天（圆+光芒短线）、多云（圆角矩形+圆云团）、雨（云+斜短线雨滴）、雪（云+圆点/十字雪花）等至少 4 种按 `weather.icon_id(code)` 分支绘制——先读 `tidebar.draw` 真实原语函数名，如 `circle`/`rr`/`line`/`text` 是否存在以源码为准！）。
  - 未来 24 小时横向滚动条（时间标签、小图标、温度）+ 未来 7 天逐日行（星期标签用纯 Blood 计算日期或索引标签、图标、最低~最高温、温度条色带）。
  - 底部**必须绘制 `weather.ATTRIBUTION` 署名**（CC BY 4.0 要求，测试里断言署名常量非空且代码路径绘制它——可把署名 y 坐标或绘制封装成小 helper 供测试间接覆盖）。
  - 未开启时画清晰的「天气默认关闭，点击开启后仅将城市坐标发送给 Open-Meteo」隐私说明卡片与开启按钮（隐私说明文字可从 `hit` 区域测试到开关按钮）。

## 2. `src/panel_home_extra.blood`（Home 后三卡片绘制与命中，新文件不改 `panel_home.blood`）
- 先读 PRD `C-06` 原文与 `src/home_cards_cfg.blood` 的 8 卡定义（看 card_id 1..8 名字与现有 5 区映射），明确你负责哪三张卡（大概率是笔记/天气/系统或 PRD 指定的后三张，**以源码与 PRD 原文核实为准并在契约写清 card_id 对应表**）。
- 导出扩展掩码位常量（用 `home_cards_cfg` 中对应 card_id 的掩码位，或若 `home_cards_cfg` 已有 8 位常量直接定义别名 `pub const XMASK_*` 引用同一 bit 值；确保 `default_enabled` 语义与 `home_cards_cfg` 的默认值一致——注意 Pass 2A 接的 `home_draw_cfg` 里天气位默认关，你要核对天气位在 `home_cards_cfg.mask_for(cfg_default())` 里到底是 1 还是 0 并在契约写清楚）。
- 每张卡独立的 `rect` 常量/函数（坐标可放在 Home 面板内预留扩展区或作为独立可组合卡片局部坐标 `(cx, cy, cw, ch)` 参数传入——**推荐 `draw_xxx(cx: f32, cy: f32, w: f32, h: f32, ...)` 以卡片左上角和宽高为参数绘制 + `hit_xxx(cx, cy, w, h, x, y) -> i32`**，这样既能嵌入 Home 板扩展布局又能单独放进弹窗测试，不强行改现有 5 区固定坐标！契约给出宿主在主弹窗或 Home 扩展模式下如何排布调用）。
- `draw_notes`（便签列表摘要+新增按钮）、`draw_weather`（紧凑天气卡：温度/图标/城市/未开启提示）、`draw_sys`（系统摘要：CPU/内存/在线时长或 `sysinfo` 摘要字段，输入参数用纯数值如 `cpu_pct: f32, mem_pct: f32, battery_pct: i32` 由宿主喂入，不在 draw 里调系统 API）。`draw` 均 `needs { tidebar.bridge.Win, std.mem.Arena }`。
- `hit_extra` / `hit_xxx` 返回各自 `ID_*` 常量区间（选用不与 `panel_home` 已占用 100..710 冲突的新 ID 区间如 `900..960` 并在契约列表给出，`MENU-IDS` 不管面板内部 `hit` id，只查代码避免与 `panel_home` id 混淆）。

## 3. `win/wallpaper_ext.cpp` + `src/panel_wallpaper.blood`（壁纸面板，逻辑 `panel_id=21`，菜单 cmd `510` 顶级）
`win/wallpaper_ext.cpp` **只提供只读与纯计算能力**（绝不调用 `SystemParametersInfoW(SPI_SETDESKWALLPAPER, ...)` 或 `IDesktopWallpaper::SetWallpaper` 改壁纸！真正设置壁纸沿用仓库 `win/wallpaper.cpp` 已有实现由宿主在用户点击后调用）：
- `int32_t tb_wpx_list_images(uint64_t dir_addr, uint64_t dir_len, uint64_t out_addr, uint64_t out_cap)`：用 `FindFirstFileW`/`FindNextFileW` 枚举指定目录下的常规文件（跳过 `.`/`..` 与目录与隐藏系统文件，非递归防扫爆磁盘；若文件名以 `.jpg/.jpeg/.png/.bmp/.webp` 结尾，扩展名大小写不敏感），按文件名升序排序（最多 200 项），以 `\n` 分隔拼成 UTF-8 相对文件名列表写入 `out`（容量不足返回负码不溢出），返回条目数；目录不存在/不可读返回 `-2`。`dir_len` 为 0 视为非法返回 `-1`。
- `int32_t tb_wpx_parse_color(uint64_t hex_addr, uint64_t hex_len)`：解析 `#RRGGBB` 或 `RRGGBB`（6 位十六进制），返回 `0xRRGGBB`（0..0xFFFFFF，注意 `0` 是纯黑合法——**约定成功返回 `0x000000..0xFFFFFF`，非法返回负值 -1**！黑色 `0` 与负数可区分）；非法字符/长度错返回 -1。
- `int32_t tb_wpx_current(uint64_t out_addr, uint64_t out_cap)`：**只读**当前壁纸路径（用 `SystemParametersInfoW(SPI_GETDESKWALLPAPER, ...)` 只读查询！）转 UTF-8 写入 `out`，返回字节数，失败负码。绝不写壁纸。
- `src/panel_wallpaper.blood`（纯模型 + draw/hit，不 import bridge）：
  - `W: f32 = 440.0`、`H: f32 = 420.0`；纯状态含当前预览路径/颜色索引（内置 8 个原创协调纯色色板常量）、文件列表 `Vec<str>`、`sel: i32`、`fit_mode`（填充/适应/居中/纯色，纯枚举）、`apply_scope`（当前主屏/所有屏——U-07 默认主屏安全口径）等。
  - `filter_images_text(list_text: str) -> Vec<str>` 与文件名校验（拒绝 `..`、`/`、`\` 路径穿越，只允许纯文件名；从 `tb_wpx_list_images` 拿到的 `\n` 列表转 `Vec<str>`）。
  - `parse_hex_color(s: str) -> i32` 纯 Blood 实现（与 C++ 规则一致，测黑/白/越界/非法字符）。
  - `hit`/`click` 与 `draw`（`needs { tidebar.bridge.Win, std.mem.Arena }`：顶部当前壁纸信息、6×N 纯色/缩略图网格占位（色板直接画真实颜色圆角块）、适配方式选择按钮、底部「应用壁纸」按钮——按钮点击只返回 `ACT_APPLY` 由宿主用户确认后调用现有壁纸 API）。

## 验证（零 GUI、零外网、零壁纸写入）
- `blood test -k panel_weather` ≥20、`blood test -k panel_home_extra` ≥15、`blood test -k panel_wallpaper` ≥16 全过（`picked` 必须 >0 且 ≥ 目标数）；`blood check` ok。
- `cl` 在 `D:/18225/Temp/home-wall/` 独立编译 `wallpaper_ext.cpp` + Temp 探针 `.cpp` 运行：在 `mkdtemp` 临时目录造若干假 `.png`/`.JPG`/`.txt`/子目录文件测 `tb_wpx_list_images`（只返回图片文件且排序正确、无子目录、`out_cap` 小时负码不越界、不存在目录返 -2）；测 `tb_wpx_parse_color`（黑色 `0`、白色 `0xFFFFFF`、大小写、非法字符返 -1）；测 `tb_wpx_current` 只读返回非负且路径非空（**测试前后用 PowerShell 或只读 API 对比壁纸路径完全未变**，探针不调用任何写壁纸函数）。

完成后写 `E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-M04-M09-M10-PANELS.md` 与 `status/mod-home-weather-wall.md`，commit 自己分支（只 add 允许清单内文件）。契约写明 `package.blood` `c_sources` 需追加 `"win/wallpaper_ext.cpp"`，libs 无需新增（`user32` 已在）。
