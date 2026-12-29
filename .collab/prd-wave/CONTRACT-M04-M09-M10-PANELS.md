# CONTRACT — M-04 / M-09 / M-10：天气面板（E-02）+ Home 后三卡片（C-06）+ 壁纸面板（E-03 / X-10）

> 工作树：`C:/Users/18225/orca/workspaces/Tidebar/mod-home-weather-wall`（分支 `TryWorld2026/mod-home-weather-wall`，基线 `5612171`）
> **commit `808a65de44b71fbd845a53a3f41ca302158a5a41`**（仅 5 个新文件，未改任何已有源码；未 push / 未 merge main / 未开 PR；工作树干净）
> 本契约写于主工作树 `E:/CodingXM/Tidebar/.collab/prd-wave/`（未对主工作树运行任何 git 命令）。

## 0. 新建文件清单

| 文件 | 行数 | 作用 |
|---|---|---|
| `src/panel_weather.blood` | ~2100（含 25 单测） | 天气面板纯状态 + hit/click + draw；`namespace tidebar.panel_weather` |
| `src/panel_home_extra.blood` | ~950（含 16 单测） | Home 后三张卡片（便签 / 天气 / 系统状态）；`namespace tidebar.panel_home_extra` |
| `src/panel_wallpaper.blood` | ~1500（含 21 单测） | 壁纸面板纯状态 + 文件名校验 + hex 解析 + hit/click + draw；`namespace tidebar.panel_wallpaper` |
| `win/wallpaper_ext.cpp` | ~240 | 只读 / 纯内存 C ABI：`tb_wpx_list_images` / `tb_wpx_parse_color` / `tb_wpx_current`；**绝不写壁纸** |
| `src/wallpaper_ext_bridge.blood` | ~45 | 纯 FFI 声明（`tidebar.bridge_wpx.Native`）；**不被 `panel_wallpaper.blood` import**，仅供未来宿主 `main.blood` `needs` |

## 0.1 验证结果（零 GUI、零外网、零壁纸写入）

- `PYTHONUTF8=1 blood check` → **`ok: check`**
- `PYTHONUTF8=1 blood test -k panel_weather` → **`picked=25 executed=25 passed=25 failed=0`**（要求 ≥ 20）
- `PYTHONUTF8=1 blood test -k panel_home_extra` → **`picked=16 executed=16 passed=16 failed=0`**（要求 ≥ 15）
- `PYTHONUTF8=1 blood test -k panel_wallpaper` → **`picked=21 executed=21 passed=21 failed=0`**（要求 ≥ 16）
- `cl` 独立探针（`D:/18225/Temp/home-wall/probe_wpx.cpp` + `win/wallpaper_ext.cpp`，`/std:c++20 /O2 /EHsc /utf-8`，链接 `user32.lib`）→ **49 / 49 PASS，exit 0**；
  - 临时目录（`D:/18225/Temp/home-wall/mk_<pid>`）合成 `.png/.JPG/.jpeg/.bmp/.WEBP/.txt`、子目录含图片、隐藏文件、系统文件、中文文件名、205 个图片文件；
  - `tb_wpx_list_images`：只返回图片、大小写不敏感排序、跳过子目录/隐藏/系统/非图片、非递归、最多 200 项、`out_cap` 不足返回 `-3` 且原缓冲未写、`dir_len==0`/null → `-1`、不存在目录/文件当目录 → `-2`、空目录 → `0`；
  - `tb_wpx_parse_color`：黑色 `"000000"`/`"#000000"` → `0`、白色 → `0xFFFFFF`、大小写混合、非法字符/长度/空格/0x 前缀/UTF-8 → `-1`；
  - `tb_wpx_current`：只读 `SPI_GETDESKWALLPAPER` 返回非负且非空路径（本次实测 `C:\Windows\Web\Wallpaper\ThemeA\img20.jpg`），探针内在前后两次读取 + 独立只读 API 对比路径完全未变；全程未调用任何写壁纸 API。

---

## 1. 关键事实与设计决定（先看，避免接线猜错）

### 1.1 PRD C-06 的 8 张卡与 `home_cards_cfg` 槽位（已核实源码）

`src/home_cards_cfg.blood` 定义 8 张卡（`CARD_*` = id 1..8），`MASK_*` 位图如下：

| card_id | 卡片（PRD C-06 序号） | `MASK_*` | 默认 `cfg_default()` | 现有绘制 |
|---|---|---|---|---|
| 1 | 日历月视图 | `MASK_WEEK` = 8 (bit3) | 开 | `panel_home` 周历条（HMASK_WEEK） |
| 2 | 日程列表 | `MASK_AGENDA` = 16 (bit4) | 开 | `panel_home` 今日议程（HMASK_AGENDA） |
| 3 | 待办事项 | `MASK_LIST` = 4 (bit2) | 开 | `panel_home` tabs+列表（HMASK_LIST） |
| 4 | 媒体大卡片 | `MASK_MUSIC` = 1 (bit0) | 开 | `panel_home` 媒体卡（HMASK_MUSIC） |
| 5 | 番茄钟与专注 | `MASK_TIMER` = 2 (bit1) | 开 | `panel_home` 计时芯片行（HMASK_TIMER） |
| **6** | **快捷笔记** | **`MASK_NOTES` = 32 (bit5)** | **开（1）** | **本模块 `panel_home_extra`** |
| **7** | **天气** | **`MASK_WEATHER` = 64 (bit6)** | **关（0）** | **本模块 `panel_home_extra`** |
| **8** | **系统状态摘要** | **`MASK_SYS` = 128 (bit7)** | **开（1）** | **本模块 `panel_home_extra`** |

因此「后三张」= **notes(6) / weather(7) / sys(8)**，对应 bit5/6/7。`mask_for(cfg_default()) == 191 (0xBF)`：bit6 天气为 0，bit5/bit7 为 1；`extra_mask_for(cfg_default()) == 160`。`panel_home.blood` 的 `HMASK_DEFAULT` 同为 191，且 `home_hit_cfg` 忽略 bits 5..7（已读源码 + 测试确认）：本模块的 `hit_extra` 与 `panel_home` 的 id 区间完全不相交（900..921 vs 100..710）。

### 1.2 天气模块对现有 `weather.blood` 的复用与必要补充

- **直接复用**：`tidebar.weather.parse_forecast`（current + daily；`set_forecast_json` 第一关）、`tidebar.weather.parse_geo`（测试中与候选解析结果交叉校验）、`icon_id`、`desc_zh`、`format_temp`、`round_temp`、`format_coord`、`is_fresh`、`CACHE_TTL_S`、`url_encode`、`ATTRIBUTION`、`Geo` / `Current` / `Day` / `Forecast` 类型。**没有重写**这些解析器。
- **现有源码缺口（已读全文确认）**：
  1. `weather.forecast_url(lat, lon)` 固定 `forecast_days=3` 且**没有 `hourly=` 参数**；PRD E-02 要求未来 24 小时逐时 + 7 天，因此 `panel_weather` 提供 `forecast_url_full(lat, lon)`（同一 Open-Meteo 端点，`current=...&hourly=temperature_2m,weather_code&daily=temperature_2m_max,temperature_2m_min,weather_code&timezone=auto&forecast_days=7`）。**宿主请用 `panel_weather.forecast_url_full`**；旧 `weather.forecast_url` 保持不动。
  2. `weather.parse_geo(text)` 只读 `results[0]`；`weather.geocode_url` 固定 `count=1`。面板需要城市候选列表，因此提供 `geocode_url_full(city)`（`count=5`）与 `parse_geo_list(text)`（最多 5 条，字段与 `weather.Geo` 一致；宿主也可继续用 `weather.geocode_url`，仅得到 1 条候选）。`set_geo_results` 对两者都兼容。
  3. `weather.Forecast` 只存 current + days（`Day` 没有日期/时间字段）；`set_forecast_json` 在调用 `weather.parse_forecast` 成功后，再用 `std.json.Cursor`（与 `weather.blood` 同款手写扫描，无新依赖）从同一 JSON 中解析 `hourly.time/temperature_2m/weather_code`、`daily.time` 与 `utc_offset_seconds`，填充 `hours`（从当前本地小时起的 24 条，日期无法解析时回退前 24 条）与 `day_labels`（第 1/2 天为「今天」「明天」，其后按 `calendar.format_weekday_zh(days_from_civil(...))` 计算星期）。解析失败不影响主解析；完整响应解析失败则**保留旧 forecast/hours** 并写友好错误。
- **天气默认关闭**：`state_new().enabled == false`；未开启时 draw 只画隐私卡 + 大号「开启天气」按钮（`ID_ENABLE`）+ 署名；`click(ID_ENABLE)` 是唯一开启入口，返回 `ACT_TOGGLE_ENABLE`；`should_auto_fetch` 在 `!enabled / !net_allowed / 无坐标 / 缓存仍新鲜（weather.is_fresh）` 时一律 false。
- **手动刷新节流**：`click(ID_REFRESH)` 在距上次请求 < `MIN_REFRESH_GAP_S`（60 s）时返回 `ACT_NONE` 并写「刷新太频繁，请稍候再试」；`last_request_at` 在搜索/选城/刷新时更新。
- **隐私门禁**：宿主必须用 `tidebar.privacy_cfg.is_net_allowed(priv_cfg, tidebar.privacy_cfg.NET_WEATHER)` 门控实际联网，并在用户显式 `ACT_TOGGLE_ENABLE` 时用 `privacy_cfg.set_net(mut priv_cfg, NET_WEATHER, on)` 持久化；未开启时零请求。`net_winhttp.cpp` 的 `tb_http_get` 为**同步**调用，请只在用户显式动作（搜索/选城/刷新/开启后）或打开面板且缓存过期时调用，**不要每帧调用**（建议后续再迁到后台线程）。
- **署名**：`draw()` 无论开启/禁用都绘制 `weather.ATTRIBUTION`（「天气数据：Open-Meteo (CC BY 4.0)」）；`attribution_text()` / `attribution_rect()` 暴露给单测间接锁定。

### 1.3 Home 后三张卡片的组合方式

- 全部以**卡片左上角 + 宽高**为参数：`draw_xxx(cx, cy, w, h, p, ...)` 与 `hit_xxx(cx, cy, w, h, ..., x, y)`，不改 `panel_home` 现有 5 区固定坐标；`panel_home.W/H` 不变。
- 额外提供默认「Home 扩展条」布局（600 x 200，20 边距，10 间距，三卡各 180 x 168）：`notes_card_rect()` / `weather_card_rect()` / `sys_card_rect()`，以及使用该默认布局的 `hit_extra(mask, weather_enabled, x, y)`。
- 紧凑/标准密度：draw/hit 接受 `dense: bool`；宿主传 `tidebar.home_cards_cfg.density_of(cfg, CARD_*) == DENSITY_COMPACT`。`hit_extra` 固定标准密度（默认扩展条）；自定义布局/紧凑请直接调各 `hit_xxx`。
- 天气卡未开启时**只**让「开启天气」按钮命中 `ID_WEATHER_ENABLE`（显式用户动作），开启后整卡命中 `ID_WEATHER_OPEN` 打开天气面板。
- 系统卡数值全由宿主传入（`cpu_pct/mem_pct/battery_pct/online_min`），draw 内不调任何系统 API；`battery_pct < 0` 视为台式机无电池并隐藏电池行。`online_min` 可用 `screentime` 今日总秒数 / 60 或系统运行时长，由宿主决定。

### 1.4 壁纸模块（只读 / 不改系统）

- `win/wallpaper_ext.cpp` **只读 / 纯内存**：源码中不出现 `SPI_SETDESKWALLPAPER`、`IDesktopWallpaper::SetWallpaper`、`SetBackgroundColor`；`tb_wpx_current` 仅用 `SystemParametersInfoW(SPI_GETDESKWALLPAPER, ...)` 读取当前路径；枚举用 `FindFirstFileW/FindNextFileW`（非递归），跳过目录、`.`/`..`、隐藏/系统文件，仅保留 `.jpg/.jpeg/.png/.bmp/.webp`（大小写不敏感），按文件名升序（`_wcsicmp`，平局按序号），最多 200 项。
- `panel_wallpaper` 是纯模型 + draw/hit，不 import 任何 bridge。`click(mut st, id)` 中**只有**点「应用壁纸」（`ID_APPLY`）才返回 `ACT_APPLY`；选择色块/图片、翻页、改适配/屏幕范围都只是本地状态。宿主需在 `ACT_APPLY` 后（可选确认框）调用**已有** `tidebar.bridge_wp.Native.set_file / fit / next`。
- **适配枚举映射（重要）**：`panel_wallpaper` 的 `FIT_FILL=0 / FIT_ADAPT=1 / FIT_CENTER=2 / FIT_SOLID=3`；现有 `tb_wp_fit` 的 0 fill / 1 fit / 2 stretch / 3 center。宿主调用 `tb_wp_fit` 时须把 `FIT_CENTER(2)` 映射为 `3`（见 §7.5 片段），且 `FIT_SOLID` 不应传给 `tb_wp_fit`。
- **纯色壁纸缺口（诚实说明）**：现有 `win/wallpaper.cpp` 没有纯色壁纸导出（只有 `set_file / next / current / fit`），本任务的 `wallpaper_ext.cpp` 被要求只读，因此**选择纯色后的真正应用**需要宿主后续补一个原生 helper（如 `IDesktopWallpaper::SetBackgroundColor` 或等价方式）。模型已返回 `ACT_APPLY` + `apply_kind == APPLY_SOLID` + `apply_color`；宿主可先实现图片应用，纯色在未补 helper 前应如实提示不可用，**不得伪称已应用**。
- **多显示器**：`apply_scope` 默认 `SCOPE_PRIMARY=0`（U-07 安全口径），与现有 `tb_wp_set_file`（SPI 单屏）一致；`SCOPE_ALL` 已建模并返回给宿主，但现有 `tb_wp_set_file` 不支持 all-monitor，需要宿主用 `IDesktopWallpaper::SetWallpaper` 扩展，本只读模块未实现。
- 文件名安全：`filter_images_text` 逐行 `trim`（兼容 CRLF）、`valid_image_name` 拒绝空/首尾空白/`..`/`/`/`\`/`:`/控制字符/Windows 保留字符/非图片扩展名；`safe_join` 只接受通过校验的纯文件名，构造 `folder\name`；`apply_path` 永远走 `safe_join`。`MAX_IMAGES=60` 是面板保留上限（C++ 最多返回 200，面板取安全过滤后的前 60 个；每页 18 个，支持翻页）。
- hex 解析规则在 Blood（`parse_hex_color`）与 C++（`tb_wpx_parse_color`）两侧一致：恰好 `RRGGBB` 或 `#RRGGBB`，成功返回 `0..0xFFFFFF`（黑色 `0` 合法），非法 `-1`。

### 1.5 `wallpaper_ext_bridge.blood` 的 ABI 说明（raw address ↔ `[u8]`）

C++ 导出按要求使用 `uint64_t` 地址：

```c
int32_t tb_wpx_list_images(uint64_t dir_addr, uint64_t dir_len, uint64_t out_addr, uint64_t out_cap);
int32_t tb_wpx_parse_color(uint64_t hex_addr, uint64_t hex_len);
int32_t tb_wpx_current(uint64_t out_addr, uint64_t out_cap);
```

Blood 侧 `extern service Native` 声明为：

```blood
fn list_images(dir_addr: u64, dir_len: u64, mut out: [u8]) -> i32 = "tb_wpx_list_images";
fn parse_color(hex_addr: u64, hex_len: u64) -> i32 = "tb_wpx_parse_color";
fn current(mut out: [u8]) -> i32 = "tb_wpx_current";
```

`mut out: [u8]` 降为 `(uint8_t* ptr, size_t cap)`，在 64 位 Windows 上正好是 `(u64 out_addr, u64 out_cap)` 两个寄存器参数，与 C++ 签名逐参数一致（验证方式：`blood check` 通过 + C++ 探针按同 ABI 直连通过；宿主按 §7.5 使用 `std.ffi.CStr` 传输入、`std.bytes.Bytes` 传输出缓冲）。若未来改为非 Windows 目标，需要相应调整声明。

---

## 2. `src/panel_weather.blood`（`namespace tidebar.panel_weather`）

### 2.1 状态与数据 struct（逐字）

```blood
pub struct Hour {
    time: str   // "2026-12-28T10:00"
    label: str  // "10:00"
    temp_c: f64
    code: i32
}

pub struct WeatherUi {
    city_query: str
    searching: bool
    geo_candidates: Vec<tidebar.weather.Geo>
    geo_sel: i32
    geo_open: bool
    forecast: Option<tidebar.weather.Forecast>
    hours: Vec<Hour>
    day_labels: Vec<str>
    fetched_at: i64
    last_request_at: i64
    city_label: str
    lat: f64
    lon: f64
    enabled: bool
    hover: i32
    error_msg: str
    hour_scroll: i32
    sel_hour: i32
}
```

`state_new()`：`enabled=false`、`forecast=None`、`hours=[]`、`sel_hour=-1`、`hour_scroll=0`、`geo_sel=-1`、`hover=ID_NONE`。

### 2.2 关键行为速查

| API | 行为 |
|---|---|
| `city_input_append(mut st, text)` / `city_input_backspace(mut st)` | UTF-8 安全追加 / 删整码点（按 `0b10xxxxxx` 回退，绝不劈开中文/emoji）；`drop_last_cp(s)` 为纯函数版本 |
| `click(mut st, ID_ENABLE, now)` | 翻转 `enabled`，清 error；关闭时同时清 `searching/geo_open`；返回 `ACT_TOGGLE_ENABLE` |
| `click(mut st, ID_SEARCH, now)` | 要求 enabled；空输入 → error「请输入城市名称」+ `ACT_NONE`；否则 `searching=true, geo_open=true, candidates=[]`、更新 `last_request_at`，返回 `ACT_GEOCODE_QUERY` |
| `set_geo_results(mut st, json)` | 解析最多 5 个候选；成功 `geo_sel=0, geo_open=true, searching=false` 返回 true；失败清空候选、`geo_open=false`、error「未找到匹配的城市，请换个名称试试」返回 false |
| `click(mut st, ID_GEO_BASE+i, now)` | 选中候选：`geo_sel=i`、`lat/lon/city_label=geo_label(g)`、`geo_open=false`、更新 `last_request_at`，返回 `ACT_PICK_GEO`（宿主随后拉 `forecast_url_full(st.lat, st.lon)`） |
| `set_forecast_json(mut st, text, now)` | `weather.parse_forecast` + 逐时/日期标签补充；成功更新 `forecast/hours/day_labels/fetched_at`、清 error/searching/geo_open、钳制 `sel_hour/hour_scroll`，返回 true；失败保留旧数据、error「天气数据解析失败，请稍后重试」，返回 false |
| `should_auto_fetch(st, net_allowed, now)` | 仅当 `enabled && net_allowed && has_coords(st) && !weather.is_fresh(st.fetched_at, now, CACHE_TTL_S)` 为 true（时钟回退也视为过期） |
| `click(mut st, ID_REFRESH, now)` | 需 enabled + 有坐标；距 `last_request_at` < 60 s → `ACT_NONE` + error「刷新太频繁，请稍候再试」；否则更新 `last_request_at`、清 error，返回 `ACT_REFRESH` |
| `click(mut st, ID_HOUR_PREV/NEXT, now)` | 本地滚动 `hour_scroll`（0..max(total-6,0)），返回 `ACT_NONE` |
| `click(mut st, ID_HOUR_BASE+slot, now)` | 实际小时 = `hour_scroll + slot`；存在则 `sel_hour=hour`，返回 `ACT_SELECT_HOUR` |
| `click(mut st, ID_CLOSE, now)` | 返回 `ACT_CLOSE` |
| `hit(x, y)` | **无状态**预测视图（header/搜索行/小时条/翻页箭头）；不包含候选区 |
| `hit_disabled(x, y)` | 默认关闭布局：header `ID_ENABLE`/`ID_CLOSE` + 隐私卡大按钮 `ID_ENABLE` |
| `hit_ui(st, x, y)` | **宿主应调用的状态感知命中**：`!enabled` → `hit_disabled`；`searching` 或 `geo_open && 候选非空` → header + 搜索行 + 候选行（110..114）；否则 `hit(x, y)` |
| `click(..., ID_CITY_INPUT)` | 返回 `ACT_NONE`（宿主聚焦输入框 / 保持 key_mode=1） |

图标：`draw_weather_icon(cx, cy, size, code, p)` 按 `weather.icon_id(code)` 分支出 8 种原创矢量图形（太阳圆+8 光点、晴间多云、云、雾、雨、雪、雷、风），只用 `tidebar.draw.circle/rr/rrs/glow/label`。`icon_variant(code)` / `icon_kind_label(icon)` 为纯函数用于单测。

### 2.3 完整 `pub` 签名（逐字，供集成照抄）

```blood
pub const W: f32 = 420.0
pub const H: f32 = 480.0
pub const PAD: f32 = 20.0
pub const INNER_W: f32 = W - PAD * 2.0
pub const MIN_REFRESH_GAP_S: i64 = 60
pub const MAX_GEO: i32 = 5
pub const VISIBLE_HOURS: i32 = 6
pub const DAYS_VISIBLE: i32 = 7
pub const ID_NONE: i32 = -1
pub const ID_ENABLE: i32 = 100
pub const ID_CITY_INPUT: i32 = 101
pub const ID_SEARCH: i32 = 102
pub const ID_GEO_BASE: i32 = 110 // 110..114
pub const ID_REFRESH: i32 = 120
pub const ID_HOUR_PREV: i32 = 121
pub const ID_HOUR_NEXT: i32 = 122
pub const ID_CLOSE: i32 = 210
pub const ID_HOUR_BASE: i32 = 300 // 300..305 visible slots
pub const ACT_NONE: i32 = 0
pub const ACT_TOGGLE_ENABLE: i32 = 1
pub const ACT_GEOCODE_QUERY: i32 = 2
pub const ACT_PICK_GEO: i32 = 3
pub const ACT_REFRESH: i32 = 4
pub const ACT_CLOSE: i32 = 5
pub const ACT_SELECT_HOUR: i32 = 6
pub const ICON_SUN: i32 = 0
pub const ICON_PARTLY: i32 = 1
pub const ICON_CLOUD: i32 = 2
pub const ICON_FOG: i32 = 3
pub const ICON_RAIN: i32 = 4
pub const ICON_SNOW: i32 = 5
pub const ICON_THUNDER: i32 = 6
pub const ICON_WIND: i32 = 7
pub const TITLE_X: f32 = 22.0
pub const TITLE_Y: f32 = 12.0
pub const TITLE_W: f32 = 180.0
pub const TITLE_H: f32 = 30.0
pub const ENABLE_X: f32 = 246.0
pub const ENABLE_Y: f32 = 14.0
pub const ENABLE_W: f32 = 62.0
pub const ENABLE_H: f32 = 26.0
pub const REFRESH_X: f32 = 314.0
pub const REFRESH_Y: f32 = 14.0
pub const REFRESH_W: f32 = 52.0
pub const REFRESH_H: f32 = 26.0
pub const CLOSE_X: f32 = 372.0
pub const CLOSE_Y: f32 = 14.0
pub const CLOSE_W: f32 = 28.0
pub const CLOSE_H: f32 = 28.0
pub const HERO_X: f32 = 20.0
pub const HERO_Y: f32 = 50.0
pub const HERO_W: f32 = 380.0
pub const HERO_H: f32 = 92.0
pub const HERO_R: f32 = 16.0
pub const STATUS_X: f32 = 24.0
pub const STATUS_Y: f32 = 144.0
pub const STATUS_W: f32 = 376.0
pub const STATUS_H: f32 = 13.0
pub const SEARCH_X: f32 = 20.0
pub const SEARCH_Y: f32 = 160.0
pub const SEARCH_W: f32 = 286.0
pub const SEARCH_H: f32 = 30.0
pub const SEARCH_BTN_X: f32 = 314.0
pub const SEARCH_BTN_Y: f32 = 160.0
pub const SEARCH_BTN_W: f32 = 86.0
pub const SEARCH_BTN_H: f32 = 30.0
pub const MAIN_TITLE_Y: f32 = 194.0
pub const MAIN_TITLE_H: f32 = 14.0
pub const STRIP_Y: f32 = 212.0
pub const STRIP_H: f32 = 54.0
pub const STRIP_X: f32 = 44.0
pub const STRIP_W: f32 = 332.0
pub const HOUR_COL_W: f32 = 332.0 / 6.0
pub const HOUR_ARROW_X_LEFT: f32 = 20.0
pub const HOUR_ARROW_X_RIGHT: f32 = 382.0
pub const HOUR_ARROW_Y: f32 = 214.0
pub const HOUR_ARROW_W: f32 = 18.0
pub const HOUR_ARROW_H: f32 = 48.0
pub const HOUR_DETAIL_Y: f32 = 270.0
pub const HOUR_DETAIL_H: f32 = 14.0
pub const DIVIDER_Y: f32 = 289.0
pub const DAYS_TITLE_Y: f32 = 293.0
pub const DAYS_TITLE_H: f32 = 14.0
pub const DAY_ROW_X: f32 = 20.0
pub const DAY_ROW_Y: f32 = 310.0
pub const DAY_ROW_W: f32 = 380.0
pub const DAY_ROW_H: f32 = 18.0
pub const DAY_ROW_PITCH: f32 = 19.0
pub const DAY_LABEL_X: f32 = 24.0
pub const DAY_LABEL_W: f32 = 54.0
pub const DAY_ICON_X: f32 = 84.0
pub const DAY_TMIN_X: f32 = 96.0
pub const DAY_TMIN_W: f32 = 38.0
pub const DAY_BAR_X: f32 = 140.0
pub const DAY_BAR_Y_OFF: f32 = 6.5
pub const DAY_BAR_W: f32 = 190.0
pub const DAY_BAR_H: f32 = 5.0
pub const DAY_TMAX_X: f32 = 336.0
pub const DAY_TMAX_W: f32 = 38.0
pub const GEO_TITLE_Y: f32 = 194.0
pub const GEO_ROW_X: f32 = 20.0
pub const GEO_ROW_Y: f32 = 218.0
pub const GEO_ROW_W: f32 = 380.0
pub const GEO_ROW_H: f32 = 26.0
pub const GEO_ROW_PITCH: f32 = 30.0
pub const GEO_HINT_Y: f32 = 384.0
pub const GEO_HINT_H: f32 = 16.0
pub const PRIV_X: f32 = 20.0
pub const PRIV_Y: f32 = 60.0
pub const PRIV_W: f32 = 380.0
pub const PRIV_H: f32 = 300.0
pub const PRIV_R: f32 = 16.0
pub const PRIV_TITLE_Y: f32 = 136.0
pub const PRIV_LINE1_Y: f32 = 170.0
pub const PRIV_LINE2_Y: f32 = 192.0
pub const PRIV_LINE3_Y: f32 = 214.0
pub const PRIV_SETTINGS_Y: f32 = 242.0
pub const PRIV_BTN_X: f32 = 110.0
pub const PRIV_BTN_Y: f32 = 292.0
pub const PRIV_BTN_W: f32 = 200.0
pub const PRIV_BTN_H: f32 = 40.0
pub const PRIV_HINT_Y: f32 = 340.0
pub const FOOT_SEP_Y: f32 = 446.0
pub const ATTRIBUTION_X: f32 = 20.0
pub const ATTRIBUTION_Y: f32 = 449.0
pub const ATTRIBUTION_W: f32 = 380.0
pub const ATTRIBUTION_H: f32 = 14.0
pub const SIZE_TITLE: f32 = 16.0
pub const SIZE_PILL: f32 = 10.5
pub const SIZE_CLOSE: f32 = 15.0
pub const SIZE_CITY: f32 = 12.5
pub const SIZE_TEMP: f32 = 36.0
pub const SIZE_DESC: f32 = 14.0
pub const SIZE_META: f32 = 10.5
pub const SIZE_STATUS: f32 = 10.0
pub const SIZE_INPUT: f32 = 12.5
pub const SIZE_HOUR: f32 = 9.5
pub const SIZE_HOUR_TEMP: f32 = 11.0
pub const SIZE_DETAIL: f32 = 10.5
pub const SIZE_DAY: f32 = 11.0
pub const SIZE_DAY_TEMP: f32 = 10.5
pub const SIZE_ATTRIB: f32 = 9.5
pub const SIZE_PRIV_TITLE: f32 = 15.0
pub const SIZE_PRIV_BODY: f32 = 11.0
pub const SIZE_PRIV_BTN: f32 = 13.0
pub const PRIVACY_TITLE: str = "天气默认关闭"
pub const PRIVACY_LINE_1: str = "天气默认关闭，开启前不会联网，也不会读取位置。"
pub const PRIVACY_LINE_2: str = "开启后仅将所选城市的坐标发送给 Open-Meteo，"
pub const PRIVACY_LINE_3: str = "用于获取当前天气与 24 小时 / 7 天预报。"
pub const PRIVACY_SETTINGS_HINT: str = "可在 设置 → 隐私与联网 中随时关闭"
pub const PRIVACY_CARD_HINT: str = "点击开启即表示同意仅向 Open-Meteo 发送城市坐标"
pub const ENABLE_LABEL: str = "开启天气"
pub const DISABLE_LABEL: str = "已开启"
pub const DISABLED_LABEL: str = "已关闭"
@derive(Copy) pub struct Rect { x: f32, y: f32, w: f32, h: f32 }
pub fn state_new() -> WeatherUi {
pub fn drop_last_cp(s: str) -> str {
pub fn city_input_append(mut st: WeatherUi, text: str) {
pub fn city_input_backspace(mut st: WeatherUi) {
pub fn city_input_clear(mut st: WeatherUi) {
pub fn valid_coords(lat: f64, lon: f64) -> bool {
pub fn has_coords(st: WeatherUi) -> bool {
pub fn geocode_url_full(city: str) -> str {
pub fn forecast_url_full(lat: f64, lon: f64) -> str {
pub fn parse_geo_list(text: str) -> Vec<tidebar.weather.Geo> {
pub fn set_geo_results(mut st: WeatherUi, text: str) -> bool {
pub fn set_forecast_json(mut st: WeatherUi, text: str, now_sec: i64) -> bool {
pub fn should_auto_fetch(st: WeatherUi, net_allowed: bool, now_sec: i64) -> bool {
pub fn geo_label(g: tidebar.weather.Geo) -> str {
pub fn attribution_text() -> str {
pub fn attribution_rect() -> Rect {
pub fn icon_variant(code: i32) -> i32 {
pub fn icon_kind_label(icon: i32) -> str {
pub fn format_wind(kmh: f64) -> str {
pub fn temp_range_label(d: tidebar.weather.Day) -> str {
pub fn temp_frac(temp_c: f64, lo: f64, hi: f64) -> f32 {
pub fn day_bar(d: tidebar.weather.Day, lo: f64, hi: f64, track_w: f32) -> (f32, f32) {
pub fn current_of(st: WeatherUi) -> Option<tidebar.weather.Current> {
pub fn day_of(st: WeatherUi, i: i32) -> Option<tidebar.weather.Day> {
pub fn day_count(st: WeatherUi) -> i32 {
pub fn day_label_for(st: WeatherUi, i: i32) -> str {
pub fn week_range(st: WeatherUi) -> (f64, f64) {
pub fn freshness_text(fetched_at: i64, now_sec: i64) -> str {
pub fn status_text(st: WeatherUi, now_sec: i64) -> str {
pub fn hour_scroll_max(total_hours: i32) -> i32 {
pub fn clamp_hour_scroll(v: i32, total_hours: i32) -> i32 {
pub fn hour_detail_text(st: WeatherUi) -> str {
pub fn enable_pill_label(enabled: bool) -> str {
pub fn search_button_label(st: WeatherUi) -> str {
pub fn privacy_body() -> str {
pub fn rect(x: f32, y: f32, w: f32, h: f32) -> Rect {
pub fn inside(r: Rect, x: f32, y: f32) -> bool {
pub fn enable_rect() -> Rect { rect(ENABLE_X, ENABLE_Y, ENABLE_W, ENABLE_H) }
pub fn refresh_rect() -> Rect { rect(REFRESH_X, REFRESH_Y, REFRESH_W, REFRESH_H) }
pub fn close_rect() -> Rect { rect(CLOSE_X, CLOSE_Y, CLOSE_W, CLOSE_H) }
pub fn hero_rect() -> Rect { rect(HERO_X, HERO_Y, HERO_W, HERO_H) }
pub fn status_rect() -> Rect { rect(STATUS_X, STATUS_Y, STATUS_W, STATUS_H) }
pub fn search_rect() -> Rect { rect(SEARCH_X, SEARCH_Y, SEARCH_W, SEARCH_H) }
pub fn search_btn_rect() -> Rect { rect(SEARCH_BTN_X, SEARCH_BTN_Y, SEARCH_BTN_W, SEARCH_BTN_H) }
pub fn hour_prev_rect() -> Rect { rect(HOUR_ARROW_X_LEFT, HOUR_ARROW_Y, HOUR_ARROW_W, HOUR_ARROW_H) }
pub fn hour_next_rect() -> Rect { rect(HOUR_ARROW_X_RIGHT, HOUR_ARROW_Y, HOUR_ARROW_W, HOUR_ARROW_H) }
pub fn hour_strip_rect() -> Rect { rect(STRIP_X, STRIP_Y, STRIP_W, STRIP_H) }
pub fn divider_rect() -> Rect { rect(PAD, DIVIDER_Y, INNER_W, 1.0) }
pub fn footer_rect() -> Rect { rect(ATTRIBUTION_X, ATTRIBUTION_Y, ATTRIBUTION_W, ATTRIBUTION_H) }
pub fn privacy_card_rect() -> Rect { rect(PRIV_X, PRIV_Y, PRIV_W, PRIV_H) }
pub fn privacy_btn_rect() -> Rect { rect(PRIV_BTN_X, PRIV_BTN_Y, PRIV_BTN_W, PRIV_BTN_H) }
pub fn hour_slot_rect(slot: i32) -> Rect {
pub fn geocode_row_rect(i: i32) -> Rect {
pub fn day_row_rect(i: i32) -> Rect {
pub fn hit(x: f32, y: f32) -> i32 {
pub fn hit_disabled(x: f32, y: f32) -> i32 {
pub fn hit_ui(st: WeatherUi, x: f32, y: f32) -> i32 {
pub fn click(mut st: WeatherUi, id: i32, now_sec: i64) -> i32 {
pub fn with_alpha(argb: u32, alpha: i32) -> u32 {
pub fn card_bg(p: tidebar.palette.Palette) -> u32 {
pub fn raised_bg(p: tidebar.palette.Palette) -> u32 {
pub fn line_bg(p: tidebar.palette.Palette) -> u32 {
pub fn draw_weather_icon(cx: f32, cy: f32, size: f32, code: i32, p: tidebar.palette.Palette) needs { tidebar.bridge.Win } {
pub fn draw(px: f32, py: f32, p: tidebar.palette.Palette, st: WeatherUi, now_sec: i64) needs { tidebar.bridge.Win, std.mem.Arena } {
pub fn draw_with_hover(px: f32, py: f32, p: tidebar.palette.Palette, st: WeatherUi, now_sec: i64, hover: i32) needs { tidebar.bridge.Win, std.mem.Arena } {
```

> 说明：上表 `pub fn name(...) ... {` 中的 `{` 是函数体起始（一体式定义原文逐字复制）；接入时只需调用，无需重新声明。所有几何常量与 `panel_calendar` 的 420x480 面板同尺寸。

---

## 3. `src/panel_home_extra.blood`（`namespace tidebar.panel_home_extra`）

### 3.1 卡片 ID 与元素 ID

- 掩码：`XMASK_NOTES=32`（bit5，card 6）、`XMASK_WEATHER=64`（bit6，card 7）、`XMASK_SYS=128`（bit7，card 8）、`XMASK_ALL=224`、`XMASK_DEFAULT=160`（notes+sys；天气默认关）。`extra_mask_for(cfg) = home_cards_cfg.mask_for(cfg) & 224`。`default_enabled(card_id)` 直接委托 `home_cards_cfg.is_enabled(cfg_default(), id)`。
- 元素 id（**900..921，不与 `panel_home` 100..710 冲突**）：
  - `900 ID_NOTE_ADD`：便签卡「＋ 新建」
  - `901..904 ID_NOTE_BASE + r`：便签行（标准可见 3 行；`HOME_NOTE_MAX=4` 预留）
  - `910 ID_WEATHER_ENABLE`：天气卡「开启天气」（**仅未开启时命中**，显式授权）
  - `911 ID_WEATHER_OPEN`：天气卡正文（开启后整卡命中，打开天气面板）
  - `920 ID_SYS_SCREEN`：「屏幕时间」chip（打开屏幕时间面板）
  - `921 ID_SYS_OPEN`：系统卡其余区域（打开系统详情）
- 默认扩展条（600 x 200）：`notes_card_rect()=(20,16,180,168)`、`weather_card_rect()=(210,16,180,168)`、`sys_card_rect()=(400,16,180,168)`；`hit_extra(mask, weather_enabled, x, y)` 使用这组矩形（标准密度）。

### 3.2 完整 `pub` 签名（逐字）

```blood
pub const XMASK_NOTES: i32 = 32
pub const XMASK_WEATHER: i32 = 64
pub const XMASK_SYS: i32 = 128
pub const XMASK_ALL: i32 = 224
pub const XMASK_DEFAULT: i32 = 160
pub const CARD_NOTES: i32 = 6
pub const CARD_WEATHER: i32 = 7
pub const CARD_SYS: i32 = 8
pub const ID_NONE: i32 = -1
pub const ID_NOTE_ADD: i32 = 900
pub const ID_NOTE_BASE: i32 = 901 // 901..904
pub const ID_WEATHER_ENABLE: i32 = 910
pub const ID_WEATHER_OPEN: i32 = 911
pub const ID_SYS_SCREEN: i32 = 920
pub const ID_SYS_OPEN: i32 = 921
pub const EXT_W: f32 = 600.0
pub const EXT_H: f32 = 200.0
pub const EXT_PAD: f32 = 20.0
pub const EXT_GAP: f32 = 10.0
pub const EXT_CARD_W: f32 = (EXT_W - EXT_PAD * 2.0 - EXT_GAP * 2.0) / 3.0
pub const EXT_CARD_Y: f32 = 16.0
pub const EXT_CARD_H: f32 = 168.0
pub const EXT_R: f32 = 16.0
pub const PAD: f32 = 14.0
pub const HEAD_Y: f32 = 9.0
pub const HEAD_H: f32 = 22.0
pub const ROW_TOP: f32 = 40.0
pub const NOTE_ROW_GAP: f32 = 4.0
pub const NOTE_ROW_H: f32 = 26.0
pub const NOTE_ROW_PITCH: f32 = 30.0
pub const NOTE_DENSE_H: f32 = 20.0
pub const NOTE_DENSE_PITCH: f32 = 24.0
pub const NOTE_ADD_W: f32 = 54.0
pub const NOTE_ADD_H: f32 = 22.0
pub const WEATHER_ENABLE_H: f32 = 30.0
pub const WEATHER_BOTTOM: f32 = 12.0
pub const SYS_SCREEN_W: f32 = 54.0
pub const SYS_SCREEN_H: f32 = 22.0
pub const SYS_ROW_Y: f32 = 42.0
pub const SYS_ROW_PITCH: f32 = 24.0
pub const SYS_BAR_H: f32 = 5.0
pub const SYS_LABEL_W: f32 = 34.0
pub const SYS_VAL_W: f32 = 38.0
pub const SIZE_TITLE: f32 = 12.5
pub const SIZE_CHIP: f32 = 9.5
pub const SIZE_BODY: f32 = 11.0
pub const SIZE_META: f32 = 9.5
pub const SIZE_NOTE: f32 = 11.0
pub const SIZE_BIG_TEMP: f32 = 26.0
pub const SIZE_SYS_VAL: f32 = 10.0
@derive(Copy) pub struct Rect { x: f32, y: f32, w: f32, h: f32 }
pub fn extra_mask_for(c: tidebar.home_cards_cfg.Cfg) -> i32 {
pub fn default_enabled(card_id: i32) -> bool {
pub fn rect(x: f32, y: f32, w: f32, h: f32) -> Rect {
pub fn inside(r: Rect, x: f32, y: f32) -> bool {
pub fn notes_card_rect() -> Rect {
pub fn weather_card_rect() -> Rect {
pub fn sys_card_rect() -> Rect {
pub fn extra_card_rect(card_id: i32) -> Rect {
pub fn note_add_rect(cx: f32, cy: f32, w: f32, h: f32) -> Rect {
pub fn notes_visible(h: f32, dense: bool) -> i32 {
pub fn note_row_rect(cx: f32, cy: f32, w: f32, h: f32, row: i32) -> Rect {
pub fn note_row_rect_dense(cx: f32, cy: f32, w: f32, h: f32, row: i32, dense: bool) -> Rect {
pub fn weather_enable_rect(cx: f32, cy: f32, w: f32, h: f32) -> Rect {
pub fn sys_screen_rect(cx: f32, cy: f32, w: f32, h: f32) -> Rect {
pub fn notes_title() -> str {
pub fn note_add_label() -> str {
pub fn notes_empty_title() -> str {
pub fn notes_empty_hint() -> str {
pub fn note_preview(text: str, max_width: f32, size: f32) -> str {
pub fn note_age_text(updated_min: i32, now_min: i32) -> str {
pub fn notes_summary(notes: Vec<tidebar.notes.Note>, now_min: i32) -> str {
pub fn weather_title() -> str {
pub fn weather_disabled_title() -> str {
pub fn weather_disabled_hint() -> str {
pub fn weather_enable_label() -> str {
pub fn weather_open_hint() -> str {
pub fn weather_temp_text(has_data: bool, temp_c: f64) -> str {
pub fn weather_desc_text(has_data: bool, code: i32) -> str {
pub fn weather_summary(has_data: bool, temp_c: f64, code: i32) -> str {
pub fn sys_title() -> str {
pub fn sys_screen_label() -> str {
pub fn clamp_pct(pct: f32) -> f32 {
pub fn pct_int(pct: f32) -> i32 {
pub fn cpu_text(pct: f32) -> str {
pub fn mem_text(pct: f32) -> str {
pub fn battery_text(pct: i32) -> str {
pub fn online_text(minutes: i32) -> str {
pub fn meter_w(pct: f32, track_w: f32) -> f32 {
pub fn sys_summary(cpu_pct: f32, mem_pct: f32, battery_pct: i32, online_min: i32) -> str {
pub fn hit_notes(cx: f32, cy: f32, w: f32, h: f32, dense: bool, x: f32, y: f32) -> i32 {
pub fn hit_weather(cx: f32, cy: f32, w: f32, h: f32, enabled: bool, x: f32, y: f32) -> i32 {
pub fn hit_sys(cx: f32, cy: f32, w: f32, h: f32, dense: bool, x: f32, y: f32) -> i32 {
pub fn hit_extra(mask: i32, weather_enabled: bool, x: f32, y: f32) -> i32 {
pub fn draw_notes(cx: f32, cy: f32, w: f32, h: f32, p: tidebar.palette.Palette, notes: Vec<tidebar.notes.Note>, now_min: i32, dense: bool) needs { tidebar.bridge.Win, std.mem.Arena } {
pub fn draw_weather(cx: f32, cy: f32, w: f32, h: f32, p: tidebar.palette.Palette, enabled: bool, has_data: bool, temp_c: f64, code: i32, city: str, dense: bool) needs { tidebar.bridge.Win, std.mem.Arena } {
pub fn draw_sys(cx: f32, cy: f32, w: f32, h: f32, p: tidebar.palette.Palette, cpu_pct: f32, mem_pct: f32, battery_pct: i32, online_min: i32, dense: bool) needs { tidebar.bridge.Win, std.mem.Arena } {
pub fn with_alpha_local(argb: u32, alpha: i32) -> u32 {
```

行为补充：
- `notes_visible(h, dense)`：标准最多 3 行、紧凑最多 2 行，按高度自动收缩；`note_row_rect_dense` 为 draw/hit 共用几何。
- 便签摘要：`notes_summary(home_notes(board), now_min)` → 「共 N 条 · 刚刚更新」/「暂无便签」；单行 `note_age_text` 用 `panel_home.relative_time_zh`（注意 60 分钟显示「1 小时前」）。
- 天气卡：未开启画「天气默认关闭」+「开启后仅将城市坐标发送给 Open-Meteo」+ 底部「开启天气」按钮；开启后标准密度画大温度 + 图标 + 描述 + 城市 + 「点击查看 24 小时与 7 天预报」，紧凑密度画单行。
- 系统卡：标准密度 CPU/内存/电池三行进度条 + 在线时长；紧凑密度两行文本；`battery_pct < 0` 隐藏电池；`online_text` 用 `tidebar.battery_alert.fmt_minutes`（80 分钟 → 「1 小时 20 分」）。
- 卡片高度较小时（<150 天气 / <140 系统）自动切紧凑排版，避免与底部按钮重叠。

---

## 4. `src/panel_wallpaper.blood`（`namespace tidebar.panel_wallpaper`）

### 4.1 状态 struct（逐字）

```blood
pub struct WallpaperUi {
    current_path: str
    folder: str
    images: Vec<str>
    sel: i32           // 0..7 solid colour; 8.. image (sel - 8)
    fit_mode: i32      // FIT_*
    apply_scope: i32   // SCOPE_*
    hover: i32
    error_msg: str
    grid_page: i32
    next_index: i32
    preview_path: str  // preview image path ("" for a solid colour)
    preview_rgb: i32   // preview solid RGB (0..0xFFFFFF)
}
```

`state_new()`：`sel=0`、`fit_mode=FIT_SOLID`、`apply_scope=SCOPE_PRIMARY`（U-07 默认主屏）、`preview_rgb=solid_rgb(0)`、`preview_path=""`、`images=[]`、`grid_page=0`。

### 4.2 关键行为速查

| API | 行为 |
|---|---|
| `solid_rgb(i)` / `solid_argb(i)` / `solid_name(i)` | 8 个原创协调纯色（`#1E2A44 #24403B #4A3B5C #5C3A36 #2F4858 #6B5B3E #3D3B40 #7A4E5C`），越界钳制 0..7；`solid_argb` 为不透明 `0xFF......` |
| `parse_hex_color(s)` | 与 C++ 同规则：恰好 `RRGGBB` 或 `#RRGGBB`，大小写皆可；成功 `0..0xFFFFFF`（黑=0），非法 `-1` |
| `hex_text(rgb)` | `#RRGGBB` 大写；越界 → `#000000` |
| `valid_image_name(name)` | 严格纯文件名：拒绝空/首尾空白/`..`/`/`/`\`/`:`/控制字符/`* ? " < > \|`/隐藏点文件/非 `.jpg .jpeg .png .bmp .webp`（大小写不敏感） |
| `filter_images_text(text)` | 按 `\n` 分割、`trim`（兼容 CRLF）、过滤+去重保序、最多 `MAX_IMAGES=60` 条 |
| `safe_join(folder, name)` | 非法名返回 `""`；去掉 folder 末尾分隔符后拼接 `folder\name`；空 folder 返回 name |
| `set_folder_list(mut st, folder, list_text)` | 设置 folder/images、钳制页与越界选择（越界重置为纯色 0）；返回保留的图片数 |
| `set_current_path(mut st, path)` | trim 后写入 `current_path` |
| `select_item(mut st, idx)` | 仅更新预览/选择：纯色 → `fit_mode=FIT_SOLID` + `preview_rgb`；图片 → 若原为 `FIT_SOLID` 改 `FIT_FILL` + `preview_path=safe_join(...)`；**不应用** |
| `set_fit_mode(mut st, mode)` | `FIT_SOLID` 时若选着图片则改选纯色 0；选非纯色模式且当前是纯色且有图片时选中第一张图片 |
| `click(mut st, id)` | `ID_CLOSE→ACT_CLOSE`；`ID_NEXT→ACT_NEXT`（`next_index+1`）；`ID_PICK_FOLDER→ACT_PICK_FOLDER`；翻页本地 `ACT_NONE`；适配 chip → `set_fit_mode` + `ACT_SET_FIT`；屏幕 chip → `ACT_SET_SCOPE`；`ID_APPLY→ACT_APPLY`（仅清 error，不改任何状态）；`ID_CELL_BASE+cell` → 选 `grid_page*18+cell`（越界忽略）+ `ACT_NONE` |
| `apply_kind(st)` | `APPLY_SOLID`（纯色选中或 `fit_mode==FIT_SOLID` 或缺数据）、`APPLY_IMAGE`（选中有效图片且非纯色模式）、`APPLY_NONE`（仅无效 sel） |
| `apply_color(st)` / `apply_path(st)` | 纯色 RGB / 经 `safe_join` 的完整图片路径（非对应类型为空 / 0） |
| `next_image_name(images, current, step)` / `next_wallpaper_name(st)` | 正向/反向轮换并回绕；未知当前值：正向取第一张、反向取最后一张；空列表 → `""` |
| `current_summary(st)` / `selection_title(st)` / `page_label(st)` | 当前壁纸 basename 或「未读取到当前壁纸」；选择标题（纯色名+hex / 图片名）；「当前页/总页」 |
| `hit(x, y)` | 110/101/210、分页 123/124、适配 110..113、屏幕 120..121、应用 130、网格 300..317；预览/提示/页脚不命中 |
| `draw(px, py, p, st)` / `draw_with_hover(..., hover)` | `needs { tidebar.bridge.Win, std.mem.Arena }`；只绘制，不改任何状态/系统 |

### 4.3 完整 `pub` 签名（逐字）

```blood
pub const W: f32 = 440.0
pub const H: f32 = 420.0
pub const PAD: f32 = 18.0
pub const INNER_W: f32 = W - PAD * 2.0
pub const PALETTE_COUNT: i32 = 8
pub const SOLID_0: i32 = 0x1E2A44 // deep navy
pub const SOLID_1: i32 = 0x24403B // pine
pub const SOLID_2: i32 = 0x4A3B5C // dusk violet
pub const SOLID_3: i32 = 0x5C3A36 // warm clay
pub const SOLID_4: i32 = 0x2F4858 // slate blue
pub const SOLID_5: i32 = 0x6B5B3E // olive sand
pub const SOLID_6: i32 = 0x3D3B40 // graphite
pub const SOLID_7: i32 = 0x7A4E5C // dusty rose
pub const MAX_IMAGES: i32 = 60
pub const GRID_COLS: i32 = 6
pub const GRID_ROWS: i32 = 3
pub const GRID_VISIBLE: i32 = GRID_COLS * GRID_ROWS
pub const FIT_FILL: i32 = 0
pub const FIT_ADAPT: i32 = 1
pub const FIT_CENTER: i32 = 2
pub const FIT_SOLID: i32 = 3
pub const FIT_COUNT: i32 = 4
pub const SCOPE_PRIMARY: i32 = 0
pub const SCOPE_ALL: i32 = 1
pub const SCOPE_COUNT: i32 = 2
pub const APPLY_NONE: i32 = 0
pub const APPLY_SOLID: i32 = 1
pub const APPLY_IMAGE: i32 = 2
pub const ACT_NONE: i32 = 0
pub const ACT_APPLY: i32 = 1
pub const ACT_CLOSE: i32 = 2
pub const ACT_NEXT: i32 = 3
pub const ACT_PICK_FOLDER: i32 = 4
pub const ACT_SET_FIT: i32 = 5
pub const ACT_SET_SCOPE: i32 = 6
pub const ID_NONE: i32 = -1
pub const ID_NEXT: i32 = 100
pub const ID_PICK_FOLDER: i32 = 101
pub const ID_FIT_BASE: i32 = 110 // 110..113
pub const ID_SCOPE_BASE: i32 = 120 // 120..121
pub const ID_PAGE_PREV: i32 = 123
pub const ID_PAGE_NEXT: i32 = 124
pub const ID_APPLY: i32 = 130
pub const ID_CLOSE: i32 = 210
pub const ID_CELL_BASE: i32 = 300 // 300..317
pub const TITLE_X: f32 = 20.0
pub const TITLE_Y: f32 = 12.0
pub const TITLE_W: f32 = 190.0
pub const TITLE_H: f32 = 28.0
pub const NEXT_X: f32 = 248.0
pub const NEXT_Y: f32 = 14.0
pub const NEXT_W: f32 = 56.0
pub const NEXT_H: f32 = 26.0
pub const FOLDER_X: f32 = 310.0
pub const FOLDER_Y: f32 = 14.0
pub const FOLDER_W: f32 = 64.0
pub const FOLDER_H: f32 = 26.0
pub const CLOSE_X: f32 = 382.0
pub const CLOSE_Y: f32 = 14.0
pub const CLOSE_W: f32 = 28.0
pub const CLOSE_H: f32 = 28.0
pub const PV_X: f32 = 18.0
pub const PV_Y: f32 = 46.0
pub const PV_W: f32 = 404.0
pub const PV_H: f32 = 84.0
pub const PV_R: f32 = 14.0
pub const PV_SW_X: f32 = 28.0
pub const PV_SW_Y: f32 = 54.0
pub const PV_SW_S: f32 = 68.0
pub const PV_SW_R: f32 = 12.0
pub const PV_TEXT_X: f32 = 108.0
pub const PV_TEXT_W: f32 = 300.0
pub const GRID_TITLE_Y: f32 = 137.0
pub const GRID_TITLE_H: f32 = 16.0
pub const PAGE_PREV_X: f32 = 358.0
pub const PAGE_PREV_Y: f32 = 137.0
pub const PAGE_PREV_W: f32 = 18.0
pub const PAGE_PREV_H: f32 = 16.0
pub const PAGE_LABEL_X: f32 = 378.0
pub const PAGE_LABEL_W: f32 = 24.0
pub const PAGE_NEXT_X: f32 = 404.0
pub const PAGE_NEXT_Y: f32 = 137.0
pub const PAGE_NEXT_W: f32 = 18.0
pub const PAGE_NEXT_H: f32 = 16.0
pub const GRID_X: f32 = 18.0
pub const GRID_Y: f32 = 156.0
pub const GRID_W: f32 = 404.0
pub const GRID_GAP: f32 = 6.0
pub const CELL_W: f32 = (GRID_W - GRID_GAP * 5.0) / 6.0
pub const CELL_H: f32 = 40.0
pub const CELL_STRIDE_X: f32 = (GRID_W + GRID_GAP) / 6.0
pub const ROW_PITCH: f32 = CELL_H + GRID_GAP
pub const GRID_H: f32 = CELL_H * 3.0 + GRID_GAP * 2.0
pub const CTRL_Y: f32 = 296.0
pub const CTRL_H: f32 = 24.0
pub const FIT_LABEL_X: f32 = 18.0
pub const FIT_LABEL_W: f32 = 34.0
pub const FIT_X0: f32 = 54.0
pub const FIT_W: f32 = 50.0
pub const FIT_GAP: f32 = 5.0
pub const SCOPE_LABEL_X: f32 = 280.0
pub const SCOPE_LABEL_W: f32 = 34.0
pub const SCOPE_X0: f32 = 316.0
pub const SCOPE_W: f32 = 46.0
pub const SCOPE_GAP: f32 = 4.0
pub const APPLY_X: f32 = 110.0
pub const APPLY_Y: f32 = 332.0
pub const APPLY_W: f32 = 220.0
pub const APPLY_H: f32 = 40.0
pub const HINT_Y: f32 = 380.0
pub const HINT_H: f32 = 14.0
pub const FOOT_SEP_Y: f32 = 398.0
pub const FOOT_Y: f32 = 402.0
pub const FOOT_H: f32 = 14.0
pub const SIZE_TITLE: f32 = 16.0
pub const SIZE_PILL: f32 = 10.5
pub const SIZE_CLOSE: f32 = 15.0
pub const SIZE_PV_TITLE: f32 = 13.0
pub const SIZE_PV_META: f32 = 10.5
pub const SIZE_SECTION: f32 = 12.5
pub const SIZE_CELL_INITIAL: f32 = 13.0
pub const SIZE_CELL_NAME: f32 = 7.5
pub const SIZE_CHIP: f32 = 10.0
pub const SIZE_APPLY: f32 = 13.0
pub const SIZE_HINT: f32 = 9.5
pub const SIZE_FOOT: f32 = 9.5
@derive(Copy) pub struct Rect { x: f32, y: f32, w: f32, h: f32 }
pub fn state_new() -> WallpaperUi {
pub fn solid_rgb(i: i32) -> i32 {
pub fn solid_argb(i: i32) -> u32 {
pub fn solid_name(i: i32) -> str {
pub fn fit_label(mode: i32) -> str {
pub fn scope_label(scope: i32) -> str {
pub fn parse_hex_color(s: str) -> i32 {
pub fn hex_text(rgb: i32) -> str {
pub fn valid_image_name(name: str) -> bool {
pub fn filter_images_text(list_text: str) -> Vec<str> {
pub fn safe_join(folder: str, name: str) -> str {
pub fn path_basename(path: str) -> str {
pub fn next_image_name(images: Vec<str>, current: str, step: i32) -> str {
pub fn item_count(st: WallpaperUi) -> i32 {
pub fn page_count(total: i32) -> i32 {
pub fn clamp_page(page: i32, total: i32) -> i32 {
pub fn item_at_cell(st: WallpaperUi, cell: i32) -> i32 {
pub fn item_of_index(st: WallpaperUi, idx: i32) -> str {
pub fn select_item(mut st: WallpaperUi, idx: i32) {
pub fn set_fit_mode(mut st: WallpaperUi, mode: i32) {
pub fn set_folder_list(mut st: WallpaperUi, folder: str, list_text: str) -> i32 {
pub fn set_current_path(mut st: WallpaperUi, path: str) {
pub fn apply_kind(st: WallpaperUi) -> i32 {
pub fn apply_color(st: WallpaperUi) -> i32 {
pub fn apply_path(st: WallpaperUi) -> str {
pub fn next_wallpaper_name(st: WallpaperUi) -> str {
pub fn current_summary(st: WallpaperUi) -> str {
pub fn selection_title(st: WallpaperUi) -> str {
pub fn page_label(st: WallpaperUi) -> str {
pub fn rect(x: f32, y: f32, w: f32, h: f32) -> Rect {
pub fn inside(r: Rect, x: f32, y: f32) -> bool {
pub fn next_rect() -> Rect { rect(NEXT_X, NEXT_Y, NEXT_W, NEXT_H) }
pub fn folder_rect() -> Rect { rect(FOLDER_X, FOLDER_Y, FOLDER_W, FOLDER_H) }
pub fn close_rect() -> Rect { rect(CLOSE_X, CLOSE_Y, CLOSE_W, CLOSE_H) }
pub fn preview_rect() -> Rect { rect(PV_X, PV_Y, PV_W, PV_H) }
pub fn page_prev_rect() -> Rect { rect(PAGE_PREV_X, PAGE_PREV_Y, PAGE_PREV_W, PAGE_PREV_H) }
pub fn page_next_rect() -> Rect { rect(PAGE_NEXT_X, PAGE_NEXT_Y, PAGE_NEXT_W, PAGE_NEXT_H) }
pub fn grid_rect() -> Rect { rect(GRID_X, GRID_Y, GRID_W, GRID_H) }
pub fn apply_rect() -> Rect { rect(APPLY_X, APPLY_Y, APPLY_W, APPLY_H) }
pub fn footer_rect() -> Rect { rect(PAD, FOOT_Y, INNER_W, FOOT_H) }
pub fn fit_chip_rect(i: i32) -> Rect {
pub fn scope_chip_rect(i: i32) -> Rect {
pub fn cell_rect(cell: i32) -> Rect {
pub fn cell_at_point(x: f32, y: f32) -> i32 {
pub fn hit(x: f32, y: f32) -> i32 {
pub fn click(mut st: WallpaperUi, id: i32) -> i32 {
pub fn draw(px: f32, py: f32, p: tidebar.palette.Palette, st: WallpaperUi) needs { tidebar.bridge.Win, std.mem.Arena } {
pub fn draw_with_hover(px: f32, py: f32, p: tidebar.palette.Palette, st: WallpaperUi, hover: i32) needs { tidebar.bridge.Win, std.mem.Arena } {
pub fn with_alpha(argb: u32, alpha: i32) -> u32 {
```

---

## 5. `win/wallpaper_ext.cpp` + `src/wallpaper_ext_bridge.blood`

### 5.1 C ABI（逐字）

```c
int32_t tb_wpx_list_images(uint64_t dir_addr, uint64_t dir_len, uint64_t out_addr, uint64_t out_cap);
int32_t tb_wpx_parse_color(uint64_t hex_addr, uint64_t hex_len);
int32_t tb_wpx_current(uint64_t out_addr, uint64_t out_cap);
```

| 函数 | 参数 | 返回值 / 错误码 |
|---|---|---|
| `tb_wpx_list_images` | `dir_addr/dir_len` = UTF-8 目录路径（无 NUL）；`out_addr/out_cap` = 输出缓冲（相对文件名，`\n` 分隔，无尾随换行，**不含 NUL**） | 条目数 `0..200`；`-1` 参数非法/UTF-8 非法/路径过长/含 NUL；`-2` 目录不存在/不可读/路径是文件；`-3` 输出缓冲不足（**不写入、不溢出**，可先清空缓冲区再读到首个 NUL 计算长度） |
| `tb_wpx_parse_color` | `hex_addr/hex_len` = `RRGGBB` 或 `#RRGGBB` | `0x000000..0xFFFFFF`（黑色 `0` 合法）；`-1` 长度/字符/前缀非法或空/null |
| `tb_wpx_current` | `out_addr/out_cap` = 输出缓冲 | 写入字节数 `>= 0`（无壁纸路径返回 `0`）；`-1` 参数非法/缓冲不足/编码失败；`-2` `SystemParametersInfoW(SPI_GETDESKWALLPAPER)` 查询失败；**只读，绝不写壁纸** |

排序：`_wcsicmp` 大小写不敏感升序，同值按序号；枚举只处理目录直接子项（非递归），跳过 `FILE_ATTRIBUTE_DIRECTORY / HIDDEN / SYSTEM` 与 `.`/`..`；扩展名仅 `.jpg .jpeg .png .bmp .webp`（大小写不敏感），隐藏点文件（如 `.png`）不算图片。

### 5.2 构建配置

- **`package.blood` `c_sources` 末尾追加 `"win/wallpaper_ext.cpp"`**（例如在 `"win/power.cpp"` 后加 `, "win/wallpaper_ext.cpp"`）。
- `libs` **无需新增**：仅使用 `user32`（已有）。
- `ffi.symbols: ["tb_*"]` 已覆盖 `tb_wpx_*`；已 grep 确认 `win/` 内无其它 `tb_wpx` 导出冲突，且 `win/wallpaper_ext.cpp` 不含任何写壁纸 API。

### 5.3 `src/wallpaper_ext_bridge.blood`（逐字）

```blood
namespace tidebar.bridge_wpx

extern service Native {
    // C: int32_t tb_wpx_list_images(uint64_t dir_addr, uint64_t dir_len,
    //                              uint64_t out_addr, uint64_t out_cap)
    fn list_images(dir_addr: u64, dir_len: u64, mut out: [u8]) -> i32 = "tb_wpx_list_images";
    // C: int32_t tb_wpx_parse_color(uint64_t hex_addr, uint64_t hex_len)
    fn parse_color(hex_addr: u64, hex_len: u64) -> i32 = "tb_wpx_parse_color";
    // C: int32_t tb_wpx_current(uint64_t out_addr, uint64_t out_cap)
    fn current(mut out: [u8]) -> i32 = "tb_wpx_current";
}
```

`mut out: [u8]` 降为 `(ptr, cap)`，对应 C++ 的两个 `uint64_t`（x64 Windows 同 ABI）；详细说明见 §1.5。该文件不被 `panel_wallpaper.blood` 或任何测试 import。

---

## 6. 安全红线

1. **天气默认关闭**：`WeatherUi.enabled` 默认 false，未开启时 `should_auto_fetch` 恒 false、draw 只显示隐私说明与「开启天气」按钮。只有用户点击 `ID_ENABLE`（`ACT_TOGGLE_ENABLE`）才能开启；宿主必须同步 `privacy_cfg.set_net(..., NET_WEATHER, true)`，并在每次实际联网前检查 `privacy_cfg.is_net_allowed(..., NET_WEATHER)`。总闸 `master_block` 生效时不得请求。
2. **坐标最小化**：只向 Open-Meteo 发送所选城市坐标（`geocode_url_full` 只发送用户输入的城市名；`forecast_url_full` 只含 lat/lon 与字段列表），不带账号/token/设备信息；不读取定位、不监听剪贴板/通知。URL 全部为 `https://*.open-meteo.com`。
3. **署名不可省略**：面板开启/关闭/加载/出错所有分支都绘制 `weather.ATTRIBUTION`（CC BY 4.0）。
4. **壁纸只读**：`win/wallpaper_ext.cpp` 绝不调用 `SPI_SETDESKWALLPAPER` / `IDesktopWallpaper::SetWallpaper` / `SetBackgroundColor`；`panel_wallpaper.click` 只有 `ID_APPLY` 返回 `ACT_APPLY`，宿主必须由该显式点击触发（建议二次确认）才调用现有壁纸 API；其余任何点击只改预览。测试与探针不得改变用户真实壁纸（本次验证前后仅做只读对比）。
5. **零外网 / 零 GUI 单测**：所有 Blood 测试只用本地 JSON fixture 字符串，不调用 `draw`、不调 `http_get`、不启动 `tidebar.exe`、不发真实网络请求；C++ 探针只在 `D:/18225/Temp/home-wall/` 合成临时文件，无窗口、无外网。
6. **文件路径安全**：`filter_images_text` / `valid_image_name` / `safe_join` 拒绝任何路径穿越与非图片文件；宿主不得绕过模型把未校验的列表直接拼路径。
7. **Home 天气卡开启是显式动作**：未开启时只让「开启天气」按钮命中 `ID_WEATHER_ENABLE`，不得把整卡当作隐式同意；点击后同样要写 `privacy_cfg.NET_WEATHER`。

---

## 7. 宿主接线指导（`package.blood` / `src/main.blood`）

> 以下片段按当前 `main.blood`（基线 `5612171`）锚点写成，集成 worker 按实际分支合并。`panel_id` 逻辑编号：**19 天气、21 壁纸**（复用现有弹窗 surface 11，不占新 surface 槽位）；菜单 cmd：**508 天气、510 壁纸**（顶级菜单）。Home 扩展卡片不占新 `panel_id`（并入 Home 面板 `panel_id = 8`）。

### 7.1 `package.blood`

```blood
c_sources: [..., "win/power.cpp", "win/wallpaper_ext.cpp"]
```

### 7.2 `main()` provide / `run_app` needs

在 `provide` 链内层新增（两者都只是 extern service，不引入新 lib）：

```blood
provide { tidebar.bridge_weather.Native } {
    provide { tidebar.bridge_wpx.Native } {
        return run_app()
    }
}
```

`run_app` 的 `needs` 追加：

```blood
priv fn run_app() -> u8 needs { tidebar.bridge.Win, std.sys.Env, std.mem.Arena, std.sys.Fs, tidebar.bridge_launcher.Native, tidebar.bridge_keys.Native, tidebar.bridge_clip.Native, tidebar.bridge_sysext.Native, tidebar.bridge_media.Native, tidebar.bridge_img.Native, tidebar.bridge_shot.Native, tidebar.bridge_wp.Native, tidebar.bridge_surv.Native, tidebar.bridge_sw.Native, tidebar.bridge_tray.Native, tidebar.bridge_notify.Native, tidebar.bridge_na.Native, tidebar.bridge_clip_paste.Native, tidebar.bridge_power.Native, tidebar.bridge_weather.Native, tidebar.bridge_wpx.Native } {
```

### 7.3 天气（`panel_id=19` / cmd `508`）

**(a) 状态**（`home_state` 附近）：

```blood
let weather_ui = tidebar.panel_weather.state_new()
// 可选：从 config/privacy_cfg 恢复上次开启状态、城市 lat/lon/city_label、缓存文本后
// weather_ui.enabled = ...; weather_ui.lat = ...; weather_ui.lon = ...; weather_ui.city_label = ...
// let _ = tidebar.panel_weather.set_forecast_json(mut weather_ui, cached_json, now_s)
```

**(b) 联网 helper**（只做同步 HTTP GET，纯 utf8 响应；放 `run_app` 之前）：

```blood
priv fn weather_http_get(url: str) -> str needs { tidebar.bridge_weather.Native, std.mem.Arena } {
    let ub = std.bytes.of_str(url)
    let nb = std.bytes.Bytes.zeroed(16384)
    let n = tidebar.bridge_weather.Native.http_get(ub.view_of(), mut nb, 6000)
    if n <= 0 { return "".clone() }
    let len = if n.to_u64() > 16384 { 16384 } else { n.to_u64() }
    std.text.from_utf8_lossy(nb.view_range(0, len))
}
```

> 注意：`tb_http_get` 同步阻塞，只在用户动作/打开面板且缓存过期时调用，绝不能放进每帧 draw。

**(c) 打开命令**（在 `} else if cmd == 160 {` 之前并列）：

```blood
} else if cmd == 508 {
    panel_id = 19
    panel_w = tidebar.panel_weather.W
    panel_h = tidebar.panel_weather.H
    prev_on = false
    ov_on = false
    weather_ui.hover = tidebar.panel_weather.ID_NONE
    tidebar.bridge.Win.set_key_mode(if weather_ui.enabled { 1 } else { 0 })
    repaint = true
    // 如已开启、有坐标、隐私允许且缓存过期，可按 §(e) 触发一次自动获取
}
```

**(d) draw 分派**（`if pf_vis.active {` 链中，`pan_vis == 12` 之后并列）：

```blood
} else if pan_vis == 19 {
    let now_w = tidebar.bridge.Win.unix_now()
    tidebar.panel_weather.draw(pf_vis.rect.x, pf_vis.rect.y, p, weather_ui, now_w)
}
```

**(e) 命中/点击/键盘**（弹窗事件处理链，`} else if panel_id == 12 {` 之后并列；`priv_cfg` 替换为宿主现有的 `PrivacyCfg` 变量，并按现有方式持久化 `privacy.json`）：

```blood
} else if panel_id == 19 {
    let now_w = tidebar.bridge.Win.unix_now()
    if ev.kind == 9 && weather_ui.enabled {
        // 字符输入（ev.wheel 为码点）；复用 panel_start.push_cp 转成 UTF-8 str
        tidebar.panel_weather.city_input_append(mut weather_ui, tidebar.panel_start.push_cp("", ev.wheel))
        repaint = true
    } else if ev.kind == 8 {
        let vk = ev.pad
        if vk == 8 && weather_ui.enabled {
            tidebar.panel_weather.city_input_backspace(mut weather_ui)
            repaint = true
        } else if vk == 13 && weather_ui.enabled {
            let wact = tidebar.panel_weather.click(mut weather_ui, tidebar.panel_weather.ID_SEARCH, now_w)
            if wact == tidebar.panel_weather.ACT_GEOCODE_QUERY {
                let txt = weather_http_get(tidebar.panel_weather.geocode_url_full(weather_ui.city_query))
                let _ = tidebar.panel_weather.set_geo_results(mut weather_ui, txt)
                repaint = true
            }
        }
    } else if ev.kind == 1 && in_panel {
        let wx = ev.x - pf_ev.rect.x
        let wy = ev.y - pf_ev.rect.y
        let wid = tidebar.panel_weather.hit_ui(weather_ui, wx, wy)
        let wact = tidebar.panel_weather.click(mut weather_ui, wid, now_w)
        if wact == tidebar.panel_weather.ACT_CLOSE {
            panel_id = 0
            tidebar.bridge.Win.set_key_mode(0)
        } else if wact == tidebar.panel_weather.ACT_TOGGLE_ENABLE {
            // 显式用户开关：写 privacy_cfg（NET_WEATHER）+ 保存 privacy.json
            priv_cfg = tidebar.privacy_cfg.set_net(mut priv_cfg, tidebar.privacy_cfg.NET_WEATHER, weather_ui.enabled)
            privacy_save(priv_cfg) // 宿主现有保存函数
            tidebar.bridge.Win.set_key_mode(if weather_ui.enabled { 1 } else { 0 })
        } else if wact == tidebar.panel_weather.ACT_GEOCODE_QUERY {
            if tidebar.privacy_cfg.is_net_allowed(priv_cfg, tidebar.privacy_cfg.NET_WEATHER) {
                let txt = weather_http_get(tidebar.panel_weather.geocode_url_full(weather_ui.city_query))
                let _ = tidebar.panel_weather.set_geo_results(mut weather_ui, txt)
            }
        } else if wact == tidebar.panel_weather.ACT_PICK_GEO || wact == tidebar.panel_weather.ACT_REFRESH {
            if tidebar.privacy_cfg.is_net_allowed(priv_cfg, tidebar.privacy_cfg.NET_WEATHER) {
                let txt = weather_http_get(tidebar.panel_weather.forecast_url_full(weather_ui.lat, weather_ui.lon))
                let _ = tidebar.panel_weather.set_forecast_json(mut weather_ui, txt, now_w)
            }
        }
        repaint = true
    }
    if weather_ui.enabled
        && tidebar.panel_weather.should_auto_fetch(weather_ui,
            tidebar.privacy_cfg.is_net_allowed(priv_cfg, tidebar.privacy_cfg.NET_WEATHER), now_w) {
        let txt = weather_http_get(tidebar.panel_weather.forecast_url_full(weather_ui.lat, weather_ui.lon))
        let _ = tidebar.panel_weather.set_forecast_json(mut weather_ui, txt, now_w)
        repaint = true
    }
}
```

> 上述自动获取放在点击分支里仅作示例：建议只在**打开面板 / 用户动作**时触发（或由低频定时器以 `should_auto_fetch` 门控），不要在 `repaint` 每次为 true 时重复发同步请求；`should_auto_fetch` 在成功写入 `fetched_at` 后会因子缓存 TTL 返回 false。移动端/后台线程化属于后续增强。
> 关闭天气面板时（`panel_id = 0` 的通用路径）记得 `tidebar.bridge.Win.set_key_mode(0)`。
> 可选持久化：宿主可把 `weather_ui.city_label/lat/lon/enabled` 与上次 forecast JSON 文本存入 `%LOCALAPPDATA%\Tidebar\weather-cache.json`，启动时 `set_forecast_json` 恢复；本模块不读写文件。

### 7.4 Home 后三卡片（`panel_id=8` / cmd `288`）

宿主需持有 `home_cards_cfg.Cfg`（可为 `home_cards_cfg.from_json(...)`/`cfg_default()`，与 P2A 已接入的掩码保持一致）；`mask = tidebar.home_cards_cfg.mask_for(home_cfg)`（默认 191）。若按默认扩展条排布：

**(a) 打开 Home 时扩展面板高度**（仅当 notes/weather/sys 任一开启）：

```blood
} else if cmd == 288 {
    panel_id = 8
    panel_w = tidebar.panel_home.W
    let extra_on = (mask & tidebar.panel_home_extra.XMASK_ALL) != 0
    panel_h = tidebar.panel_home.H + (if extra_on { tidebar.panel_home_extra.EXT_H } else { 0.0 })
    prev_on = false
    ov_on = false
    tidebar.bridge.Win.set_key_mode(0)
    repaint = true
}
```

**(b) draw（`pan_vis == 8` 分支）**：先画现有 Home（`home_draw` / 未来 `home_draw_cfg`，占 0..560），再在 `py2 = pf_vis.rect.y + tidebar.panel_home.H` 画扩展条：

```blood
} else if pan_vis == 8 {
    let hc = tidebar.panel_home.clips_from_history(cl_hist, mins, 4)
    let he: Vec<tidebar.panel_home.HomeEvent> = Vec.new()
    tidebar.panel_home.home_draw(pf_vis.rect.x, pf_vis.rect.y, p, home_state, home_board, today_day,
        mins, home_timer_label(tm, pm, mono_ms), hc, he)
    // C-06 后三张卡片（扩展条，标准 Home 600x560 之下再占 200 DIP）
    let ex2 = tidebar.panel_home_extra
    // 便签（card 6，bit5，默认开）
    if (mask & ex2.XMASK_NOTES) != 0 {
        let nr = ex2.notes_card_rect()
        let nn = tidebar.notes.home_notes(home_board)
        ex2.draw_notes(pf_vis.rect.x + nr.x, py2 + nr.y, nr.w, nr.h, p, nn, mins,
            tidebar.home_cards_cfg.density_of(home_cfg, tidebar.home_cards_cfg.CARD_NOTES) == tidebar.home_cards_cfg.DENSITY_COMPACT)
    }
    // 天气（card 7，bit6，默认关）
    if (mask & ex2.XMASK_WEATHER) != 0 {
        let wr = ex2.weather_card_rect()
        let wc = tidebar.panel_weather.current_of(weather_ui)
        let wdata = wc.is_some()
        let wtmp = if wc is .Some(c) { c.temp_c } else { 0.0 }
        let wcode = if wc is .Some(c) { c.code } else { 0 }
        ex2.draw_weather(pf_vis.rect.x + wr.x, py2 + wr.y, wr.w, wr.h, p,
            weather_ui.enabled, wdata, wtmp, wcode, weather_ui.city_label,
            tidebar.home_cards_cfg.density_of(home_cfg, tidebar.home_cards_cfg.CARD_WEATHER) == tidebar.home_cards_cfg.DENSITY_COMPACT)
    }
    // 系统状态（card 8，bit7，默认开）
    if (mask & ex2.XMASK_SYS) != 0 {
        let sr = ex2.sys_card_rect()
        let bpresent = tidebar.bridge.Win.bat_present()
        let bpct: i32 = if bpresent == 1 { tidebar.bridge.Win.bat_pct() } else { -1 }
        ex2.draw_sys(pf_vis.rect.x + sr.x, py2 + sr.y, sr.w, sr.h, p,
            tidebar.bridge.Win.sys_cpu().to_f32(), tidebar.bridge.Win.sys_mem().to_f32(), bpct,
            today_min, // 宿主已有的今日屏幕使用分钟数（screentime）或系统运行分钟
            tidebar.home_cards_cfg.density_of(home_cfg, tidebar.home_cards_cfg.CARD_SYS) == tidebar.home_cards_cfg.DENSITY_COMPACT)
    }
}
```

> `py2 = pf_vis.rect.y + tidebar.panel_home.H` 需在分支内先声明；`today_min` 用宿主现有 screentime 今日分钟数（参考 `panel_screen` 的 `today_min`）。
> 不扩展 Home 高度时，也可把这三张卡放到宿主自选的任意坐标（例如新的“Home 扩展页”或弹窗），只需传入对应 `(cx, cy, w, h)`，并用 `hit_notes/hit_weather/hit_sys` 同坐标命中。

**(c) 命中/动作（`panel_id == 8` 事件分支）**：在现有 `home_hit` 之前先判扩展条（y ≥ `tidebar.panel_home.H`）：

```blood
let hx = ev.x - pf_ev.rect.x
let hy = ev.y - pf_ev.rect.y
let extra_y = hy - tidebar.panel_home.H
if extra_y >= 0.0 {
    // 标准密度默认扩展条命中（如宿主用自定义布局/紧凑密度，改用 hit_notes/hit_weather/hit_sys）
    let eid = tidebar.panel_home_extra.hit_extra(mask, weather_ui.enabled, hx, extra_y)
    if eid == tidebar.panel_home_extra.ID_NOTE_ADD {
        // 打开笔记面板 / 触发现有新建便签流程（例如 notes 面板或 add 输入）
    } else if eid >= tidebar.panel_home_extra.ID_NOTE_BASE && eid < tidebar.panel_home_extra.ID_NOTE_BASE + 4 {
        // 打开该便签：r = eid - ID_NOTE_BASE；note = home_notes(home_board)[r]
    } else if eid == tidebar.panel_home_extra.ID_WEATHER_ENABLE {
        // 用户显式开启：写 privacy_cfg NET_WEATHER + 打开天气面板（privacy 卡/搜索）
        weather_ui.enabled = true
        priv_cfg = tidebar.privacy_cfg.set_net(mut priv_cfg, tidebar.privacy_cfg.NET_WEATHER, true)
        privacy_save(priv_cfg)
        panel_id = 19
        panel_w = tidebar.panel_weather.W
        panel_h = tidebar.panel_weather.H
        tidebar.bridge.Win.set_key_mode(1)
    } else if eid == tidebar.panel_home_extra.ID_WEATHER_OPEN {
        panel_id = 19
        panel_w = tidebar.panel_weather.W
        panel_h = tidebar.panel_weather.H
        tidebar.bridge.Win.set_key_mode(1)
    } else if eid == tidebar.panel_home_extra.ID_SYS_SCREEN {
        panel_id = 17
        panel_w = tidebar.panel_screen.W
        panel_h = tidebar.panel_screen.H
    } else if eid == tidebar.panel_home_extra.ID_SYS_OPEN {
        panel_id = 15
        panel_w = tidebar.panel_sys.W
        panel_h = tidebar.panel_sys.H
    }
    repaint = true
} else {
    // 现有 home_hit / home_click 路径不变
}
```

> 实际接入时，请把 `panel_screen` / `panel_sys` 的打开分支与宿主现有面板状态初始化逻辑对齐（如 `panel_screen` 需 snapshot screentime），并确认 `home_draw` 是否已升级到 `home_draw_cfg`（窗口高度变化时需要对应 `pf_ev` 计算一致；`layout.panel_frame` 使用 `panel_h`）。

### 7.5 壁纸（`panel_id=21` / cmd `510`）

**(a) 状态**（`home_state` 附近）：

```blood
let wp_ui = tidebar.panel_wallpaper.state_new()
```

**(b) helper**：

```blood
// 读取当前壁纸路径（只读，tb_wpx_current）
priv fn wp_read_current() -> str needs { tidebar.bridge_wpx.Native, std.mem.Arena } {
    let buf = std.bytes.Bytes.zeroed(32768)
    let n = tidebar.bridge_wpx.Native.current(mut buf)
    if n <= 0 { return "".clone() }
    std.text.from_utf8_lossy(buf.view_range(0, n.to_u64()))
}

// 枚举文件夹图片（只读）并喂给面板模型；返回 C ABI 码（>=0 成功，负码见 §5.1）
priv fn wp_load_folder(mut st: tidebar.panel_wallpaper.WallpaperUi, folder: str) -> i32
    needs { tidebar.bridge_wpx.Native, std.mem.Arena } {
    let cs = std.ffi.CStr.from_str(folder) catch { std.Malformed {} => { return -1 } }
    let buf = std.bytes.Bytes.zeroed(65536) // 200 个长文件名 + 分隔符的安全上限
    let n = tidebar.bridge_wpx.Native.list_images(cs.as_ptr(), cs.len(), mut buf)
    if n < 0 { return n }
    let used: u64 = 0
    while used < 65536 && buf.byte(used) != 0 { used += 1 }
    let text = std.text.from_utf8_lossy(buf.view_range(0, used))
    let _ = tidebar.panel_wallpaper.set_folder_list(mut st, folder, text)
    n
}
```

> `list_images` 返回条目数而非字节数；输出缓冲用 `Bytes.zeroed(65536)` 后按首个 NUL 截断即是列表文本。若返回 `-3`（条目很多/名字很长），可增大缓冲重试。`set_folder_list` 会再做一次安全过滤（拒绝穿越/非图片）并去重。`folder` 建议由宿主持久化（如 `%LOCALAPPDATA%\Tidebar\wallpaper.json`）；本模块不读写文件。

**(c) 打开命令**（`cmd == 508` 分支后并列）：

```blood
} else if cmd == 510 {
    panel_id = 21
    panel_w = tidebar.panel_wallpaper.W
    panel_h = tidebar.panel_wallpaper.H
    prev_on = false
    ov_on = false
    tidebar.panel_wallpaper.set_current_path(mut wp_ui, wp_read_current())
    // 读取上次选择的文件夹（宿主配置）；若存在则 wp_load_folder(mut wp_ui, folder)
    if std.text.len(wp_ui.folder) > 0 { let _ = wp_load_folder(mut wp_ui, wp_ui.folder) }
    tidebar.bridge.Win.set_key_mode(0)
    repaint = true
}
```

**(d) draw 分派**：

```blood
} else if pan_vis == 21 {
    tidebar.panel_wallpaper.draw(pf_vis.rect.x, pf_vis.rect.y, p, wp_ui)
}
```

**(e) 命中/点击**（`panel_id == 21` 分支）：

```blood
} else if panel_id == 21 {
    if ev.kind == 1 && in_panel {
        let wx = ev.x - pf_ev.rect.x
        let wy = ev.y - pf_ev.rect.y
        let wid = tidebar.panel_wallpaper.hit(wx, wy)
        let wac = tidebar.panel_wallpaper.click(mut wp_ui, wid)
        if wac == tidebar.panel_wallpaper.ACT_CLOSE {
            panel_id = 0
        } else if wac == tidebar.panel_wallpaper.ACT_NEXT {
            // 现有原生：Windows 幻灯片下一张 / %APPDATA%\Tidebar\wallpapers 轮换
            let _ = tidebar.bridge_wp.Native.next()
            tidebar.panel_wallpaper.set_current_path(mut wp_ui, wp_read_current())
        } else if wac == tidebar.panel_wallpaper.ACT_PICK_FOLDER {
            // 宿主打开选择文件夹/图片对话框（GetOpenFileNameW / IFileOpenDialog）后：
            // let f = picked_folder; wp_ui.folder = f; let _ = wp_load_folder(mut wp_ui, f)
        } else if wac == tidebar.panel_wallpaper.ACT_SET_FIT {
            // 仅本地选择；真正应用在 ACT_APPLY（见下）
        } else if wac == tidebar.panel_wallpaper.ACT_SET_SCOPE {
            // 持久化 wp_ui.apply_scope
        } else if wac == tidebar.panel_wallpaper.ACT_APPLY {
            // 用户显式点击：建议此处可加一个确认框（可选）
            if tidebar.panel_wallpaper.apply_kind(wp_ui) == tidebar.panel_wallpaper.APPLY_IMAGE {
                let path = tidebar.panel_wallpaper.apply_path(wp_ui)
                let cs = std.ffi.CStr.from_str(path) catch { std.Malformed {} => c"" }
                let _ = tidebar.bridge_wp.Native.set_file(cs.as_ptr(), cs.len())
                // 枚举映射：FIT_FILL(0)->fill(0)，FIT_ADAPT(1)->fit(1)，FIT_CENTER(2)->center(3)
                let wpf: i32 = if wp_ui.fit_mode == tidebar.panel_wallpaper.FIT_ADAPT { 1 }
                    else if wp_ui.fit_mode == tidebar.panel_wallpaper.FIT_CENTER { 3 }
                    else { 0 }
                let _ = tidebar.bridge_wp.Native.fit(wpf)
                tidebar.panel_wallpaper.set_current_path(mut wp_ui, wp_read_current())
                // 现有 tb_wallpaper_sync / 调色板联动（F-04）请按宿主现有刷新路径触发
            } else {
                // 纯色壁纸：现有 wallpaper.cpp 无纯色写接口；需宿主补原生 helper 后，
                // 用 tidebar.panel_wallpaper.apply_color(wp_ui) 应用。未实现前如实提示。
            }
        }
        repaint = true
    }
}
```

> `hit` 无状态包含分页箭头区域；页数 ≤ 1 时点该区域 `click` 只会把 `grid_page` 钳制在 0，无副作用。
> `ACT_NEXT` 也可改为使用 `panel_wallpaper.next_wallpaper_name(wp_ui)` 在面板列表内轮换后走 `set_file`；`tb_wp_next` 保持现有行为。

---

## 8. 诚实覆盖说明（已覆盖 vs 仍需宿主 / 实机）

### 8.1 模型 + 单测已覆盖
- **E-02 天气**：默认关闭状态机与隐私说明/开关；城市输入 UTF-8（中文/emoji/ASCII）安全编辑；多候选地理编码解析与选择；预报 JSON 解析（current + 24h hourly + 7d daily）与失败保留旧数据；缓存 TTL 自动获取判定；60 s 刷新节流；Open-Meteo URL（含 24h/7d 字段）与署名常量/绘制矩形；原创 8 类矢量图标分支与映射；未来 24 小时横向条（滚动/选中/详情）、7 天行（今天/明天/星期标签、min~max 色带、周温度范围）；状态/新鲜度/错误文案；420x480 几何与命中。
- **C-06 后三卡片**：notes/weather/sys 掩码与默认值（与 `home_cards_cfg` 逐一核对）；任意 `(cx,cy,w,h)` 的独立 draw/hit；标准/紧凑密度；便签预览/时间/空态/新建与行 id；天气卡默认关提示与开启/打开命中；系统卡 CPU/内存/电池/在线文案、进度条宽度、无电池隐藏；900..921 id 不与 `panel_home` 冲突；默认 600x200 扩展条与 `hit_extra` 掩码门控。
- **E-03 / X-10 壁纸**：8 色原创纯色板；hex 解析/格式化（与 C++ 一致）；严格文件名安全与 `safe_join`；列表清洗/去重/上限；当前壁纸摘要；选择预览（纯色/图片）；适配 4 模式 + 屏幕范围（默认主屏）；分页（60 张内每页 18）；`ACT_APPLY` 只由「应用壁纸」按钮返回；`apply_kind/color/path`；440x420 几何与命中；C++ 三个只读导出由探针覆盖（目录枚举、排序、跳过规则、容量/错误码、颜色解析、只读当前路径）。

### 8.2 仍需宿主接线 / 原生扩展 / 实机验证（本任务边界外，未声称完成）
- **天气实际联网与缓存落盘**：`main.blood` 还未接线；`tb_http_get` 同步；天气缓存文件（如 `%LOCALAPPDATA%\Tidebar\weather-cache.json`）读写、`privacy_cfg` 的 `weather enabled/city` 持久化、时钟旁的天气岛（E-02 岛面部分）及 About 页署名均需宿主/其它模块完成。
- **天气城市输入框焦点/IME**：模型提供 `city_input_append/backspace` 与 `hit_ui`；`main.blood` 的 `set_key_mode(1)`、字符（kind 9）/退格（vk 8）/回车（vk 13）事件路由需按 §7.3 接入；IME 组字后的最终文本上屏行为需实机验证。
- **Home 后三卡片集成**：`Home` 面板的 `home_cards_cfg` 配置加载/持久化、拖动排序、`home_draw_cfg` 切换、扩展条高度与 `layout.panel_frame` 的 `panel_h` 协同、以及 Notes 新建/打开、`panel_screen` / `panel_sys` 初始化均需集成 worker 完成；本模块不修改 `panel_home.blood`，实测像素外观需实机/GUI 验证。
- **壁纸应用的原生缺口**：纯色壁纸写入（现有 `wallpaper.cpp` 无对应导出）未实现；多显示器 `SCOPE_ALL` 应用（需 `IDesktopWallpaper::SetWallpaper`）未实现；当前 `tb_wp_set_file` 走 SPI 单屏（与默认 `SCOPE_PRIMARY` 一致）；文件夹/图片选择对话框（`GetOpenFileNameW`）由宿主实现（`wallpaper_ext.cpp` 不含 GUI/COM 对话框）；壁纸主色→玻璃调色板联动沿用宿主现有 F-04/`tb_wallpaper_sync`，本模块只返回选择与颜色；壁纸岛（Bar 上可开关玻璃岛，X-10）未绘制。
- **探针与真实环境**：C++ 只通过独立探针（临时目录 + 只读当前路径）验证，未在全量 `blood build` 下链接；未运行任何 GUI/像素门禁（按规则禁止）；`tb_wpx_current` 路径依赖当前桌面壁纸，若机器使用纯色/无壁纸路径会返回 0（探针已按 `>= 0` 兼容，本次实测非空）。
- **数据细节**：daily 标签把第 1/2 天固定显示「今天/明天」，其后的星期由 `daily.time` 日期计算；hourly 以响应中的 `utc_offset_seconds` + `hourly.time` 对齐当前本地小时，日期不可解析时回退前 24 条（不丢数据）；Open-Meteo 响应字段若上游改名会影响逐时/日期标签（主解析仍由 `weather.parse_forecast` 决定成功与否）。
- **常量上限**：`panel_wallpaper.MAX_IMAGES=60`（面板保留/翻页上限），C++ 枚举上限 200；如需展示全部 200 张需提高模型上限或客户端二次分页；当前按 PRD「6×N 网格」以 6×3/页展示。
