# CONTRACT — Home 卡片模块显示开关 / 顺序 / 密度纯配置模型（PRD C-06 剩余）

## ⚠️ S6e 更新（2026-12-29，覆盖本文件下方旧版「画面过滤待 wrapper」表述）

**`panel_home.blood` 已交付掩码绘制/命中层：`home_draw_cfg` + `home_hit_cfg` 已落地，掩码关闭的区块不绘制、不可点。**
下方 §1（`home_cards_cfg` 模型/掩码/JSON）、§2.1–2.3（持久化 helper、菜单号）、§4（23 条模型测试）仍然有效；§2.4 的「待下一 Pass 加 wrapper」已被本节取代，请以本节为准接线。

### S6e.1 `src/panel_home.blood` 新增内容（原有全部 pub 函数签名不变）
```blood
// 位布局与 tidebar.home_cards_cfg.MASK_* 完全一致
pub const HMASK_MUSIC: i32 = 1    // bit0 媒体大卡片      ← CARD_MUSIC(4)
pub const HMASK_TIMER: i32 = 2    // bit1 计时芯片行      ← CARD_TIMER(5)
pub const HMASK_LIST: i32 = 4     // bit2 标签轨+列表区   ← CARD_TODO(3)
pub const HMASK_WEEK: i32 = 8     // bit3 周历条          ← CARD_CALENDAR(1)
pub const HMASK_AGENDA: i32 = 16  // bit4 今日议程行      ← CARD_AGENDA(2)
pub const HMASK_ALL_DRAWN: i32 = 31
pub const HMASK_DEFAULT: i32 = 191 // == home_cards_cfg.mask_for(cfg_default())（仅天气位为 0）

pub fn region_on(mask: i32, bit: i32) -> bool

pub fn home_draw_cfg(px: f32, py: f32, p, state: HomeState, board: tidebar.notes.Board,
                     today: i32, mins: i32, timer_label: str, clips: Vec<HomeClip>,
                     events: Vec<HomeEvent>, mask: i32, lang: i32)
pub fn home_hit_cfg(mask: i32, state: HomeState, x: f32, y: f32) -> i32
```
- **绘制门控**（`home_draw_cfg`，固定坐标、不重排）：`HMASK_MUSIC`→媒体卡；`HMASK_TIMER`→计时芯片行；`HMASK_LIST`→`draw_tabs` + `draw_list`（标签轨与列表区整块）；`HMASK_WEEK`→`draw_calendar`（周历标题+翻页+7 天）；`HMASK_AGENDA`→`draw_agenda`（今日议程行）。**顶部问候/时钟/齿轮 与 底部「添加到今天」行始终绘制**（面板骨架，全部卡片关闭仍可用）。位 5..7（笔记/天气/系统）本面板不画，忽略。
- **像素一致性**：`home_draw` 未改签名 → `home_draw_lang(..., lang)` → 现在委托 `home_draw_cfg(..., HMASK_DEFAULT, lang)`；`HMASK_DEFAULT == home_cards_cfg.mask_for(cfg_default()) == 191`，五位全开 → 调用顺序/坐标/子函数与原版逐像素一致（测试锁定掩码常量与位映射；`home_hit` 现在就是 `home_hit_cfg(HMASK_DEFAULT, ...)`，逐点等价）。
- **命中保护**：`home_hit_cfg(mask, state, x, y)` 对关闭位对应的控件直接返回 `ID_NONE`（音乐 300..302、计时 400..403、标签 200..202、列表行 100..103/600..603/700..703、周历 500/501/510..516、议程 700..701）；齿轮 450 与添加行 710 始终可点；越界恒 `ID_NONE`；位 5..7 不启用任何区域。`home_hit(state, x, y)` 保留并委托 `home_hit_cfg(HMASK_DEFAULT, ...)`。
- **关闭即不渲染**：mask 位为 0 的区块完全不调用对应 draw 子函数（无占位框、无文字）；其余区块保留原固定坐标（**本期不做空洞回填/重排**，固定槽位重排留后续；PRD 验收「禁用某卡片后断言不再渲染」满足）。
- 映射口径（诚实）：`CARD_TODO` 控制整个标签+列表区（bit2，含 剪贴板/待办/日程 三个 tab）；若后续要按 tab 细分可再扩展，本 pass 按契约旧表 bit2=列表区。

### S6e.2 接线片段（三段均已在当前 main 基线 `9326e6d` 的仓库外临时副本贴入并跑 `blood check` → `ok: check`；**合并进现有文件，勿整文件覆盖**）

**① `src/main.blood`**（4 处）：
```blood
// (a) helper —— 插在 `priv fn run_app()` 之前（cards_dir/path/load/save 与下方 §2.2 完全相同）
priv fn cards_dir() -> str needs { std.sys.Env } {
    match std.sys.Env.var("APPDATA") {
        .Some(base) => "$base\\Tidebar",
        .None => "",
    }
}
priv fn cards_path() -> str needs { std.sys.Env } {
    let d = cards_dir()
    if d == "" { return "" }
    "$d\\home_cards.json"
}
priv fn cards_load() -> tidebar.home_cards_cfg.Cfg needs { std.sys.Env, std.sys.Fs } {
    let p = cards_path()
    if p == "" { return tidebar.home_cards_cfg.cfg_default() }
    if !(std.sys.Fs.exists(p) ?? false) { return tidebar.home_cards_cfg.cfg_default() }
    tidebar.home_cards_cfg.from_json(std.sys.Fs.read_text(p) ?? "")
}
priv fn cards_save(c: tidebar.home_cards_cfg.Cfg) needs { std.sys.Env, std.sys.Fs, std.mem.Arena, tidebar.bridge.Win } {
    let d = cards_dir()
    let p = cards_path()
    if p == "" { return }
    let _ = std.sys.Fs.make_dir_all(d) ?? ()
    let text = tidebar.home_cards_cfg.to_json(c)
    let cp = std.ffi.CStr.from_str(p) catch { std.Malformed {} => c"" }
    let ct = std.ffi.CStr.from_str(text) catch { std.Malformed {} => c"" }
    let _ = tidebar.bridge.Win.write_atomic(cp.as_ptr(), cp.len(), ct.as_ptr(), ct.len())
}
```
```blood
// (b) 状态（`let home_state = tidebar.panel_home.state_new()` 之后）：
    let home_cards_st = cards_load()
    tidebar.bridge.Win.set_home_cards_mask(tidebar.home_cards_cfg.mask_for(home_cards_st))
```
```blood
// (c) 点击分支（panel_id == 8，原 home_hit 调用处替换）：
                        // C-06: mask-aware hit — hidden cards cannot be clicked.
                        let hid = tidebar.panel_home.home_hit_cfg(tidebar.home_cards_cfg.mask_for(home_cards_st), home_state, ev.x - pf_ev.rect.x, ev.y - pf_ev.rect.y)
```
```blood
// (d) 绘制分支（pan_vis == 8，原 home_draw 调用处替换）：
                    // C-06: draw only enabled card regions (mask_for(home_cards_st)); lang -1
                    // keeps the original Chinese copy = the old home_draw output.
                    tidebar.panel_home.home_draw_cfg(pf_vis.rect.x, pf_vis.rect.y, p, home_state, home_board, today_day,
                        mins, home_timer_label(tm, pm, mono_ms), hc, he,
                        tidebar.home_cards_cfg.mask_for(home_cards_st), -1)
```
```blood
// (e) 菜单命令（接在 `cmd == 291` 分支之后、`cmd == 160` 之前）：
                    } else if cmd >= 326 && cmd <= 333 {
                        // C-06: toggle one Home card (cmd = 325 + card_id, 326..333 = cards 1..8).
                        // set_enabled mutates home_cards_st in place and returns a copy.
                        let cid: i32 = cmd - 325
                        let cur = tidebar.home_cards_cfg.is_enabled(home_cards_st, cid)
                        let _ = tidebar.home_cards_cfg.set_enabled(mut home_cards_st, cid, !cur)
                        cards_save(home_cards_st)
                        tidebar.bridge.Win.set_home_cards_mask(tidebar.home_cards_cfg.mask_for(home_cards_st))
                        repaint = true
                    } else if cmd == 160 {
```
> `lang` 传 `-1` = 原中文文案（当前 main 调 `home_draw` 即中文，像素/文案不变）。若以后把 Home 接入 B7b 的 i18n，把 `-1` 换成解析后的语言索引（0..15）即可。若 S1 之后 Home 绘制调用有改动，按同一签名替换（前 10 参 + `mask, lang`）。

**② `src/bridge.blood`**（`Win` service，`fn write_atomic ...` 之后加一行）：
```blood
    // C-06: checkmark mask for the "Home 卡片显示开关" dock submenu (mask_for(home_cards)).
    fn set_home_cards_mask(mask: i32) = "tb_set_home_cards_mask";
```

**③ `win/comp_host.cpp`**（3 处；C++ 片段在静默窗口未编译，仅 blood check 验证了 Blood 侧调用签名）：
```cpp
// (a) 全局（`int g_task_mode = 0;` 之后）：
int g_home_cards_mask = 191; // default: all cards on except weather (bit6)

// (b) 导出（`tb_set_taskbar_mode` 之后）：
__declspec(dllexport) void tb_set_home_cards_mask(int32_t mask) {
    g_home_cards_mask = mask;
}

// (c) tb_menu() dock 分支：`... L"安全与任务栏");` 之后加顶级子菜单（不进「面板与工具」，
//     不影响 verify-panels / verify-startmenu 的 12 项断言）：
        {
            struct { int id; int bit; const wchar_t* name; } hc[] = {
                {326, 8,   L"日历月视图"},
                {327, 16,  L"日程列表"},
                {328, 4,   L"待办事项"},
                {329, 1,   L"媒体大卡片"},
                {330, 2,   L"番茄钟与专注"},
                {331, 32,  L"快捷笔记"},
                {332, 64,  L"天气"},
                {333, 128, L"系统状态"},
            };
            HMENU mhc = CreatePopupMenu();
            for (const auto& h : hc) {
                AppendMenuW(mhc, MF_STRING | ((g_home_cards_mask & h.bit) ? MF_CHECKED : MF_UNCHECKED), h.id, h.name);
            }
            AppendMenuW(m, MF_POPUP | MF_STRING, reinterpret_cast<UINT_PTR>(mhc), L"Home 卡片显示开关");
        }
```
> 编号：父菜单无 cmd，子项 `326..333 = 325 + card_id`（326 日历…333 系统状态），与当前 `MENU-IDS.md` 已登记 100–324、350–459 不冲突；**请 lead 在 `MENU-IDS.md` 登记 `325–333 Home 卡片显示开关（S6d/S6e）`**。若该表被更新后占用，按表末预留段 `491 + card_id`（492..499）平移：`comp_host` 的 8 个 id 与 main 的 `cmd >= 326 && cmd <= 333` / `cmd - 325` 同步改即可。

### S6e.3 S6e 验证
```
blood check                       -> ok: check
blood test -k panel_home          -> 47/47（原 36 + 新增 11：掩码常量与 home_cards_cfg 默认一致、region_on/区块不相交、home_hit_cfg 与 home_hit 控制点/20 点网格×3 tab 一致、音乐/计时/列表+标签/周历/议程 各位关闭后命中 -1、全关仅齿轮+添加行、cfg 切换经 mask_for 驱动 home_hit_cfg；首次 46/47 修正了最后一测里对已禁用 CALENDAR 的错误断言）
blood test -k home_cards_cfg      -> 24/24（23 条 home_cards_cfg 模型测试 + panel_home 里 1 条引用 home_cards_cfg 的掩码一致性测试；未改 home_cards_cfg.blood）
临时副本 D:/18225/Temp/s6e-check（当前 main 9326e6d + §S6e.2 ①main②bridge③comp_host 片段）:
  blood check                     -> ok: check（comp_host.cpp 为 C++ 片段未编译）
```
未跑全量 `blood test` / `blood build` / 任何 GUI verify（遵守 CPU 静默窗口与 GUI 独占）。S6e commit：`5f23c0e` on `TryWorld2026/s6-stash-shot`（基线 `9326e6d`，仅改 `src/panel_home.blood`）。

---


基线：`main` @ `6524af5`（本工作树先 `git merge main` 快进对齐）。新增唯一文件：
- `src/home_cards_cfg.blood`（namespace `tidebar.home_cards_cfg`，纯函数、零 bridge 依赖，**23 条测试**）

**未修改** `panel_home.blood` / `main.blood` / `settings.blood` / `win/*` / 任何现有文件；未跑 GUI / `blood build` / `taskkill`。

---

## 1. 交付 API（直接可用的纯模型）

### 1.1 卡片常量与字段
```blood
pub const CARD_CALENDAR: i32 = 1   // 日历月视图
pub const CARD_AGENDA: i32 = 2     // 日程列表
pub const CARD_TODO: i32 = 3       // 待办事项
pub const CARD_MUSIC: i32 = 4      // 媒体大卡片
pub const CARD_TIMER: i32 = 5      // 番茄钟与专注
pub const CARD_NOTES: i32 = 6      // 快捷笔记
pub const CARD_WEATHER: i32 = 7    // 天气（默认关）
pub const CARD_SYS: i32 = 8        // 系统状态摘要
pub const CARD_COUNT: i32 = 8
pub const DENSITY_STD: i32 = 0
pub const DENSITY_COMPACT: i32 = 1
pub const ORDER_MIN: i32 = 0
pub const ORDER_MAX: i32 = 7

@derive(Copy, std.Json) pub struct CardCfg { id: i32, enabled: i32, order: i32, density: i32 }
@derive(std.Json) pub struct Cfg { cards: Vec<CardCfg> }   // 规范化后：每张卡恰好一条，按 id 升序存储
```
`order` 是显示顺序号（`0..7`，越小越靠上）；规范化后恒为 `0..7` 的一个排列。

### 1.2 默认配置
`cfg_default() -> Cfg`：8 张卡全部存在；`enabled = 1`，**仅 `CARD_WEATHER` 默认 `enabled = 0`**（PRD C-06「天气默认关、本地优先」）；`order = id - 1`（即 1..8 顺序）；`density = DENSITY_STD`。默认 `mask_for(cfg_default()) == 191 (0xBF)`。

### 1.3 查询
| 函数 | 语义 |
|---|---|
| `is_enabled(c, card_id) -> bool` | `enabled != 0`；**未知 id → false**（禁用/未知卡片不进渲染的判定依据） |
| `density_of(c, card_id) -> i32` | `DENSITY_STD/COMPACT`；未知 id → 0 |
| `ordered_ids(c) -> Vec<i32>` | 按 `order` 升序、同 order 以 id 升序兜底的 8 个 id（规范化后无重复 id） |
| `only_enabled_order(c) -> Vec<i32>` | 按显示顺序只含 `enabled == 1` 的 id —— **面板只渲染这个列表即可满足「禁用某卡片后不再渲染」** |
| `card_count(c)` / `enabled_count(c)` | 8 / 启用数（默认 7） |
| `card_title(id)` / `density_label(d)` | 设置/菜单文案（日历月视图…系统状态；标准/紧凑） |
| `valid_card_id(id)` | 1..8 |

### 1.4 变更（`mut c` 就地修改并返回一份 owned 拷贝，便于链式/赋值两种写法）
> 说明：Blood 不允许把 `mut` 借用按值返回（`view_escapes`），所以这三个函数**同时**原地修改 `c` 并返回克隆的 `Cfg`：`let c2 = set_enabled(mut c, ...)` 与 `let _ = set_enabled(mut c, ...)` 都成立（后者靠原地生效）。

| 函数 | 语义 |
|---|---|
| `set_enabled(mut c, card_id, on: bool) -> Cfg` | 找 id 置 `enabled=0/1`；未知 id 原样返回不崩、不动其它卡 |
| `toggle_density(mut c, card_id) -> Cfg` | `0 ↔ 1` 翻转；未知 id 忽略 |
| `move_card(mut c, card_id, dir: i32) -> Cfg` | 在**已排序**序列中上移（`dir < 0`）/下移（`dir > 0`）一步并重排所有 `order = 0..7`；第 0 个上移、最后一个下移、`dir == 0`、未知 id 均为 no-op；反方向再移一次精确复原 |

### 1.5 JSON 持久化（仿 `settings.blood` / `clipboard.blood` 的 `@derive(std.Json)` + sanitize 范式；`CardCfg` 无字符串字段，无需手写转义）
- `to_json(c) -> str`；`from_json(s) -> Cfg`；`cfg_sanitize(c) -> Cfg`。
- 容错规则（均有测试）：
  1. 非 `{...}` / 坏 JSON / 缺 `cards` 字段 / 字段类型错 → `cfg_default()`（天气关）；
  2. 缺某卡片 id → 用默认配置补齐（共 8 张，按 id 顺序存储）；
  3. 重复 id 保留第一条；未知 id（如 99）丢弃；
  4. `enabled` 非 0 → 1，否则 0；`density` 仅 1 视为紧凑，其余 → 标准；
  5. `order` 夹到 `0..7`，再按 `(order, id)` 排名重写为 `0..7` 排列 —— 保证 `ordered_ids` 永不重复、`move_card` 稳定；
  6. 部分缺失 + 越界混合的文件同样修复（例：只存 id4/id7 两条也会补齐成 8 张、重排 0..7）。

### 1.6 区域掩码（给未来 `panel_home.home_draw_cfg(..., mask)`）
```blood
pub const MASK_MUSIC: i32 = 1      // bit0 媒体卡            ← CARD_MUSIC(4)
pub const MASK_TIMER: i32 = 2      // bit1 计时芯片行        ← CARD_TIMER(5)
pub const MASK_LIST: i32 = 4       // bit2 列表区（待办 tab/list）← CARD_TODO(3)
pub const MASK_WEEK: i32 = 8       // bit3 周历条            ← CARD_CALENDAR(1)
pub const MASK_AGENDA: i32 = 16    // bit4 今日议程          ← CARD_AGENDA(2)
pub const MASK_NOTES: i32 = 32     // bit5 快捷笔记          ← CARD_NOTES(6)（当前 Home 未画）
pub const MASK_WEATHER: i32 = 64   // bit6 天气              ← CARD_WEATHER(7)（当前 Home 未画）
pub const MASK_SYS: i32 = 128      // bit7 系统状态          ← CARD_SYS(8)（当前 Home 未画）
```
- `card_mask(card_id) -> i32`（卡 → 单 bit，未知 0）；`mask_for(c) -> i32`（所有启用卡的 bit 或）；`mask_enabled(mask, card_id) -> bool`。
- 恒等式（已测，256 种启停组合全扫）：`mask_enabled(mask_for(c), id) == is_enabled(c, id)`；默认 `mask_for(cfg_default()) == 191`（仅天气位为 0）；8 个 bit 互不相同且并集 255。

---

## 2. 落地路径（给 integrator 的建议）

### 2.1 纯模块，直接可用
`src/home_cards_cfg.blood` 没有任何 `needs`/bridge/service 依赖，也不需要 `package.blood` 改动（Blood 自动加载 `src/`）。不触碰 `panel_home.blood`。

### 2.2 持久化 + 状态（`main.blood`，独立 `%APPDATA%\Tidebar\home_cards.json`，不碰共享 `settings.Config`）
沿用 `stash`/`modes` 已验证的 `Win.write_atomic` 模式（默认值 = 天气关、其余开 = 与当前 Home 渲染一致，因为当前 Home 并未画天气卡）：

```blood
// C-06: Home card module config at %APPDATA%\Tidebar\home_cards.json (atomic write).
priv fn cards_dir() -> str needs { std.sys.Env } {
    match std.sys.Env.var("APPDATA") {
        .Some(base) => "$base\\Tidebar",
        .None => "",
    }
}

priv fn cards_path() -> str needs { std.sys.Env } {
    let d = cards_dir()
    if d == "" { return "" }
    "$d\\home_cards.json"
}

priv fn cards_load() -> tidebar.home_cards_cfg.Cfg needs { std.sys.Env, std.sys.Fs } {
    let p = cards_path()
    if p == "" { return tidebar.home_cards_cfg.cfg_default() }
    if !(std.sys.Fs.exists(p) ?? false) { return tidebar.home_cards_cfg.cfg_default() }
    tidebar.home_cards_cfg.from_json(std.sys.Fs.read_text(p) ?? "")
}

priv fn cards_save(c: tidebar.home_cards_cfg.Cfg) needs { std.sys.Env, std.sys.Fs, std.mem.Arena, tidebar.bridge.Win } {
    let d = cards_dir()
    let p = cards_path()
    if p == "" { return }
    let _ = std.sys.Fs.make_dir_all(d) ?? ()
    let text = tidebar.home_cards_cfg.to_json(c)
    let cp = std.ffi.CStr.from_str(p) catch { std.Malformed {} => c"" }
    let ct = std.ffi.CStr.from_str(text) catch { std.Malformed {} => c"" }
    let _ = tidebar.bridge.Win.write_atomic(cp.as_ptr(), cp.len(), ct.as_ptr(), ct.len())
}
```
状态（`let sh_hist: ...` 附近，run_app 内）：
```blood
    // C-06: Home card module config (weather off by default; persisted to home_cards.json).
    let home_cards = cards_load()
```
（`run_app` 的 `needs` 已有 `std.sys.Env / std.sys.Fs / std.mem.Arena / tidebar.bridge.Win`，无需新增。）

### 2.3 菜单入口：顶级子菜单「Home 卡片显示开关」（cmd 325 + card_id = 326..333）
遵循 `.collab/prd-wave/MENU-IDS.md`：当前表中 100–324 已分配、350+ 属其它子菜单；**325–333 未占用**（325 为子菜单父项，326..333 = `325 + card_id` 对应 8 张卡）。请 lead 在 `MENU-IDS.md` 登记：`325–333 Home 卡片显示开关子菜单（S6d）`；若该表随后被占用，退路是表末预留的 `492–499`（父项 491 + `491 + card_id`），契约语义不变。**不进「面板与工具」**，不影响 `verify-panels` / `verify-startmenu` 的 12 项断言。

`win/comp_host.cpp`：
1. 文件内加菜单状态与导出（值 = `mask_for(cfg)`，bit 布局见 §1.6）：
```cpp
static int g_home_cards_mask = 191; // default: all except weather (bit6)
```
```cpp
extern "C" __declspec(dllexport) void tb_home_cards_menu(int32_t mask) {
    g_home_cards_mask = mask;
}
```
（`tb_home_cards_menu` 放在 `tb_menu` 附近任意 extern "C" 区域；`symbols: ["tb_*"]` 已覆盖，无需改 package.blood。）
2. `tb_menu()` kind 0（dock 菜单）在 `面板与工具` popup 之后加（顶级，不进子菜单）：
```cpp
        // C-06: Home card module toggles, cmd = 325 + card_id (326..333). Checkmark = enabled bit.
        {
            struct { int id; int bit; const wchar_t* name; } hc[] = {
                {326, 8,   L"日历月视图"},   // CARD_CALENDAR -> MASK_WEEK
                {327, 16,  L"日程列表"},     // CARD_AGENDA   -> MASK_AGENDA
                {328, 4,   L"待办事项"},     // CARD_TODO     -> MASK_LIST
                {329, 1,   L"媒体大卡片"},   // CARD_MUSIC    -> MASK_MUSIC
                {330, 2,   L"番茄钟与专注"}, // CARD_TIMER    -> MASK_TIMER
                {331, 32,  L"快捷笔记"},     // CARD_NOTES    -> MASK_NOTES
                {332, 64,  L"天气"},         // CARD_WEATHER  -> MASK_WEATHER
                {333, 128, L"系统状态"},     // CARD_SYS      -> MASK_SYS
            };
            HMENU mhc = CreatePopupMenu();
            for (const auto& h : hc) {
                AppendMenuW(mhc, MF_STRING | ((g_home_cards_mask & h.bit) ? MF_CHECKED : MF_UNCHECKED), h.id, h.name);
            }
            AppendMenuW(m, MF_POPUP | MF_STRING, reinterpret_cast<UINT_PTR>(mhc), L"Home 卡片显示开关");
        }
```
`src/bridge.blood` `Win` service 加一行：
```blood
    // C-06: checkmark mask for the Home card toggles submenu (mask_for(home_cards)).
    fn home_cards_menu(mask: i32) = "tb_home_cards_menu";
```
`src/main.blood`：
- 启动后（`home_cards` 初始化处）同步一次：`tidebar.bridge.Win.home_cards_menu(tidebar.home_cards_cfg.mask_for(home_cards))`（放在 run_app 内、首次 `Win` 可用之后，如 `persist(...)` 首次调用附近或主循环前）。
- 菜单命令分支（`cmd == 291` 之后 / 任意 cmd 分支链尾部）：
```blood
                    } else if cmd >= 326 && cmd <= 333 {
                        // C-06: toggle one Home card module (cmd = 325 + card_id); persisted to
                        // home_cards.json and reflected in the submenu checkmarks.
                        let cid = cmd - 325
                        let cur = tidebar.home_cards_cfg.is_enabled(home_cards, cid)
                        let _ = tidebar.home_cards_cfg.set_enabled(mut home_cards, cid, !cur)
                        cards_save(home_cards)
                        tidebar.bridge.Win.home_cards_menu(tidebar.home_cards_cfg.mask_for(home_cards))
                        repaint = true
                    } else if cmd == 160 {
```
（若不想给 `bridge.blood`/`comp_host` 加状态导出，可退化为静态标签子菜单：8 个 `AppendMenuW(mhc, MF_STRING, 326..333, …)` 不带勾选，main 的菜单分支照旧，仅去掉 `home_cards_menu(...)` 一行。）

### 2.4 渲染过滤（⚠️ 已被顶部 S6e 更新取代：`home_draw_cfg` / `home_hit_cfg` 已交付；以下保留为历史设计说明）
当前 `panel_home.home_draw` 是固定坐标分区（header → 媒体卡 → 计时芯片行 → 分段标签+列表 → 周历条 → 今日议程 + add 行；尚无 天气/便签/系统状态 区域）。本契约交付 `mask_for(cfg)` 与 `only_enabled_order(cfg)` 作为唯一数据源；**在 integrator 给 `panel_home` 加掩码前，开关只会正确持久化/勾选，Home 画面不会变化**（诚实：本 pass 不假装 UI 已生效）。

下一 Pass 在 `panel_home.blood` 新增（约 10 行包装思路，不改现有 `home_draw` 签名）：
```blood
// New wrapper: callers pass mask = tidebar.home_cards_cfg.mask_for(home_cards).
// Bits: 1 music, 2 timer row, 4 tabbed list, 8 week strip, 16 today's agenda.
pub fn home_draw_cfg(px: f32, py: f32, p: ... , state, board, today, mins, timer_label, clips, events, mask: i32) {
    // 1) 全开快路径：mask & 0x1F == 0x1F -> 直接调用现有 home_draw(...)（默认行为不变）。
    // 2) 否则逐区跳过：draw_header 始终画；music 区仅当 mask & 1；timer 行仅当 mask & 2；
    //    列表区仅当 mask & 4；周历条仅当 mask & 8；今日议程仅当 mask & 16。
    //    "不画" 即满足 PRD 验收"禁用某卡片后断言不再渲染"（固定坐标下该区留空；
    //    若要重排/上移，可后续改用 only_enabled_order 遍历卡片堆叠，本 pass 不做）。
}
```
- `mask` 与卡片对应：`CARD_MUSIC→bit0`、`CARD_TIMER→bit1`、`CARD_TODO→bit2`、`CARD_CALENDAR→bit3`、`CARD_AGENDA→bit4`；`CARD_NOTES/WEATHER/SYS` 的 bit5..7 已预留（当前 Home 无这些区域，待卡片实现时按位接入）。
- 若 integrator 只想先做「待办卡开关」：bit2 控制列表区（标签行+列表）即可；若想更细（仅隐藏 待办 tab，保留 剪贴板/日程 tab），可在 wrapper 内部读 `is_enabled(cfg, CARD_TODO)` 处理 tab 可见性（`CLICK` 侧 `panel_home.home_hit` 也要按同 mask 裁剪对应 id，避免隐藏区域仍可点；建议 wrapper 同时导出 `home_hit_cfg(state, x, y, mask)` 或在 main 里当 mask bit 关闭时把命中 id 置 `ID_NONE`）。
- 设置面板「Home 卡片」分类（可选，非本 pass 必须）：用 `card_title(id)` / `density_label(density)` 做行标签，点击 `set_enabled` / `toggle_density` / `move_card`（+1/-1 按钮），每次改完 `cards_save` + `home_cards_menu(mask_for(...))`；`panel_settings.blood` 不在本契约文件范围内，Dock 子菜单 325–333 已满足"设置勾选"入口。

### 2.5 与当前 Home 的语义映射（诚实表）

| CARD_* | PRD 卡片 | 当前 `panel_home` 对应区域 | mask bit | 本 pass 后 |
|---|---|---|---|---|
| CARD_CALENDAR (1) | 日历月视图 | 周历条（`ID_CAL_DAY_BASE`）+ 月历 tab | bit3 `MASK_WEEK` | 开关/持久化/勾选生效；绘制待 wrapper |
| CARD_AGENDA (2) | 日程列表 | 日程 tab 列表 + 今日议程行 | bit4 `MASK_AGENDA` | 同上 |
| CARD_TODO (3) | 待办事项 | 待办 tab 列表（与剪贴板/日程共用列表区） | bit2 `MASK_LIST` | 同上 |
| CARD_MUSIC (4) | 媒体大卡片 | 顶部媒体卡（`MUSIC_*`） | bit0 `MASK_MUSIC` | 同上 |
| CARD_TIMER (5) | 番茄钟与专注 | 计时芯片行（`TIMER_*`） | bit1 `MASK_TIMER` | 同上 |
| CARD_NOTES (6) | 快捷笔记 | （尚无可视卡） | bit5 `MASK_NOTES` | 配置/bit 就绪，待卡片 |
| CARD_WEATHER (7) | 天气（默认关） | （尚无可视卡） | bit6 `MASK_WEATHER` | 默认 off，可开，待卡片 |
| CARD_SYS (8) | 系统状态摘要 | （尚无可视卡） | bit7 `MASK_SYS` | 配置/bit 就绪，待卡片 |

---

## 3. 验证

```
blood check                       -> ok: check
blood test -k home_cards_cfg      -> 23/23（见 §4）
```
未跑全量 `blood test` / `blood build` / 任何 GUI verify；未用 `tidebar.exe` / `taskkill`。`main.blood` / `comp_host.cpp` 片段为接线建议，未在临时副本编译验证（本任务仅交付纯模型 + 契约）。commit：`fb9bed1` on `TryWorld2026/s6-stash-shot`（基线 `6524af5`）。

## 4. 测试覆盖（23 条）
1. 默认 8 卡：天气唯一关闭、其它 7 开、order=id-1、密度全标准、未知 id 读 false/标准、`valid_card_id`。
2. 默认 `only_enabled_order` = [1,2,3,4,5,6,8]，不含天气，相对顺序正确。
3. `set_enabled(TODO,false)`：enabled_count 7→6、渲染列表不含 3/7、其它卡不受影响；重新启用恢复默认列表；启用天气 → 8 项；幂等 set。
4. `set_enabled` 未知 id（0/99/-5）不崩、卡数/启停不变。
5. `toggle_density`：单卡 0↔1 且不影响其它卡；全卡全紧凑；未知 id 忽略；密度不影响顺序/启用；`set_enabled` 保留密度。
6. `move_card` 边界 no-op：第 0 个上移、最后下移、`dir=0`、未知 id；顺序与 order 仍为 0..7。
7. `move_card` 相邻交换并重排 order（TODO 上/下、天气（禁用）上移：全序含它、渲染列表跳过它、order 为 0..7 排列）。
8. 反方向再移一次精确复原（上后下、下后上）。
9. 连续多步移动（日历下移 3 步、`dir=-9` 只一步、最后一个上移到中间）。
10. `mask_for` 与 `is_enabled` 对 8 卡逐项一致；默认 191；`card_mask` 位布局 1/2/4/8/16/32/64/128；未知 id 位 0。
11. `mask_for` 随启停同步（禁用 TODO 清 bit2；禁用 日历/议程 + 启用天气；密度/移动不改 mask）。
12. JSON 往返：启停、密度、移动后的顺序/order/mask 全保持；再编码稳定。
13. 部分缺失 JSON（仅 id4/id7）→ 补齐 8 张、保留存储值、按 (order,id) 重排为 [1,4,2,3,5,6,7,8]、无重复、渲染列表跳禁用卡但保留启用的天气。
14. 坏 JSON（""/"not json"/"[1,2,3]"/`{"bogus":1}`/`{"cards":"nope"}`/截断）→ 默认、天气关、mask 191。
15. `cfg_sanitize` 修复：越界 enabled/density/order、重复 id（首条胜出）、未知 id 丢弃、缺失补齐、order 0..7 排列、渲染列表对应。
16. 空 `cards` 的 cfg → 默认 8 卡（天气关、mask 191）。
17. 手改越界全量 JSON（enabled 9/5、density 7/-1、order -3/99/8）→ 夹取后重排为 [1,8,3,4,5,2,6,7]、每卡 order = 其在有序列表中的位置、二次往返稳定。
18. `card_title` 8 条 + 未知 "卡片"；`density_label`；`card_count/enabled_count`。
19. 天气默认关在移动/密度翻转后仍不进渲染列表；移到最前仍隐藏，启用后显示在首位且保持紧凑密度。
20. `ordered_ids` 对重复 order → 用 id 升序兜底且不重复；sanitize 后序为 1..8。
21. 256 种启停组合全扫：`enabled_count == only_enabled_order.len() == mask 位数`，且 `mask_enabled == is_enabled`。
22. 8 个 card_mask 互异单 bit、并集 255；空 mask 全 false。
23. 变更组合（密度→禁用→下移）保留无关字段、JSON 往返一致、`to_json` 规范化（再编码字节相同）。
