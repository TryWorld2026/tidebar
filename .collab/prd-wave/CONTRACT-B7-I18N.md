# CONTRACT-B7-I18N — G-03 i18n 菜单文案映射 + C++ 菜单本地化推送 + `settings.lang` 持久化

基线：`main` @ `794636f`（已 merge 进 `TryWorld2026/s7-settings-edit`）。交付 commit 见文末（仅 3 个源码文件：`src/i18n_menu.blood`（新）、`src/i18n_store.blood`（新）、`src/settings.blood`（改））。

验证记录（工作树）：
- `blood check` → `ok: check`
- `blood test -k i18n` → **22/22**（含既有 i18n 测试 + `i18n_menu` 12 条 + `i18n_store` 5 条）
- `blood test -k settings` → **36/36**（`settings` 9 条含新增 3 条 + `settings_map` 12 + `panel_settings` 15）
- 临时目录 `D:/18225/Temp/s7b-patchcheck`：复制本工作树源码 → 套用本契约 §3/§4 的全部补丁 → `blood check` → **`ok: check`**；`cl /Zs`（MSVC 14.44, `/std:c++20 /utf-8`）编译打过补丁的 `win/comp_host.cpp` → **EXIT=0**
- 临时目录 `D:/18225/Temp/s7b-combined`：先套用 `CONTRACT-S7-SETTINGS.md` §3 的全部 `main.blood` 补丁，再套用本契约 §3（含 S7 语言分支变体与 persist 追加 `cur_lang`）→ `blood check` → **`ok: check`**（S7 + B7 同时集成无编译冲突）
- 全量 `blood test`：交付前跑一次（结果见状态文件）

---

## 1. 交付概览

### `src/i18n_menu.blood`（namespace `tidebar.i18n_menu`）

| 符号 | 说明 |
|---|---|
| `menu_key_for_cmd(cmd: i32) -> str` | 菜单 cmd（真实 100..309）或伪 id（900..920）→ `i18n.blood` 里**真实存在**的 key；无诚实对应时返回 `""` |
| `menu_label(cmd, lang, fallback_zh) -> str` | `lang` 必须在 `0..15`（`i18n.lang_count()`）且映射到真实 key 时用 `i18n.t(lang, key)`；否则返回 `fallback_zh`。`cmd == 283` 特例拼 `t("timer") + " / " + t("pomodoro")` |
| `lang_from_tag(s) -> i32` | BCP-47 入口（`i18n.lang_from_tag` 封装） |
| `menu_ids() -> Vec<i32>` | 打包的全部 id（91 = 70 真实 cmd + 21 伪 id），顺序稳定 |
| `mapped_key_count() -> i32` | 有 key 的 id 数（91） |
| `pack_menu_table(lang) -> str` | 生成 `id\tlabel\n` 行文本（经 `i18n_store.sanitize_label` 压掉 `\t\n\r`，永不破行） |

### `src/i18n_store.blood`（namespace `tidebar.i18n_store`）

| 符号 | 说明 |
|---|---|
| `LANG_SYSTEM: i32 = -1` | 设置值 -1 = 跟随系统 |
| `resolve_lang(setting_lang, tags_str) -> i32` | `0..15` 优先；`-1` 或越界走系统 tag 列表首匹配；失败回退 `LANG_EN = 0`（i18n.blood 的默认语言） |
| `first_known_tag(tags_str) -> str` | 在 `; , |` 空白 / NUL 分隔的 BCP-47 列表中找第一个已知语言（跳过 `xx-YY` 未知 tag，不会把未知误判成英文） |
| `system_lang_from_tags(tags_str) -> i32` | 上述结果 → i18n 索引，无匹配回 0 |
| `tag_for_lang(lang) -> str` / `lang_from_tag(tag) -> i32` / `tag_is_known(tag) -> bool` | 索引 ↔ BCP-47 |
| `sanitize_label(s) -> str` / `encode_menu_row(id, label) -> str` | C++ 推送行编码（`"<id>\t<label>\n"`） |

### `src/settings.blood`（修改）

- `Config` 增加字段：`lang: i32 = -1`（**带 struct 字段默认值**：未改 `main.blood` 前也能通过 `blood check`；但要真正落盘必须按 §3 让 `persist` 传 `lang: cur_lang`）。
- `defaults()`：`lang: -1`。
- `decode_text()` 迁移：缺 `"lang"` 时在 JSON 根部注入 `"lang":-1`，旧 `settings.json` 不 quarantine。
- `sanitize()`：`lang` 夹取 `-1..15`（`<-1 → -1`，`>15 → 15`）。
- `encode`（`std.json.encode`）自动输出 `"lang"`；`save/load/quarantine/raw_hash` 签名未变。
- 新增 3 条测试：默认 -1 + 编码含 `"lang":-1` / 设 3 编码含 `"lang":3` 且解码回 3；旧 JSON（无 lang）解码成功、`lang == -1`、`decode_text(v1) is .Some`；超范围夹取。

---

## 2. 菜单 cmd ↔ i18n key 映射（如实覆盖报告）

`win/comp_host.cpp` 的 `tb_menu()` 共出现 **83 个数值型真实 cmd id**（app 菜单 14 + dock 菜单 69），另有 `300 + i` 动态「切换到 — <窗口标题>」一组。映射结果：

- **70 / 83** 个数值 cmd 有真实 key（app 13/14 + dock 57/69）；
- **13 个**数值 cmd 未静态映射：`180`（恢复隐藏的应用 (N)）、`210`（固定/取消固定，状态相关）、`233`（自定义色值 #RRGGBB）、`250..254`（壁纸主色 n，含采样/无采样两种格式）、`287 媒体控制`、`288 主页 / 待办与便签`、`289 AI 用量`、`290 系统托盘`、`291 通知中心`；
- 动态类（`180 / 210 / 233 / 250..254 / 300+i`）+ **14 个弹窗标题**由 **21 个伪 id（900..920）** 提供模板 key（见下表），`pack_menu_table` 共 **91 行**；
- 重叠率说明：i18n.blood 的 119 个 key 与菜单高度重合（菜单命名 key 原本就是为此准备的），未硬凑：`287..291` 五条确实无 key，保留中文默认；「面板与工具」弹窗标题无 key，保留默认。

### 2.1 已映射真实 cmd（70）

| 菜单组 | cmd → i18n key |
|---|---|
| app 菜单 | 200 app_open · 201 app_new_window · 202 app_close_window · 203 app_run_admin · 204 app_minimize · 206 app_min_all · 207 app_close_all · 211 app_open_location · 212 app_hide_on_bar · 215 app_end_task · 216 app_properties · 217 app_change_icon · 218 app_reset_icon |
| 预设 | 100 preset_liquid · 101 preset_calm · 102 preset_blood |
| 材质 | 110 mat_live · 111 mat_wallpaper · 112 mat_solid |
| 外观(明暗) | 125 appear_system · 126 appear_dark · 127 appear_light |
| 自动隐藏 | 121 autohide_never · 122 autohide_smart · 123 autohide_always |
| 尺寸 | 130 size_compact · 131 size_standard · 132 size_comfortable · 133 size_large |
| 位置 | 140 pos_bottom · 141 pos_top |
| Bar 内容 | 150 bar_show_clock · 151 bar_24h · 152 bar_show_apps · 153 bar_show_desktop · 154 bar_show_sys |
| 文件夹/退出 | 160 open_settings_folder · 161 menu_exit |
| 圆角 | 170 radius_auto · 171 radius_small · 172 radius_medium · 173 radius_large |
| 图标间距 | 175 gap_0 · 176 gap_4 · 177 gap_8 |
| 动效 | 190 motion_springy · 191 motion_calm · 195 speed_fast · 196 speed_normal · 197 speed_slow |
| 强调色 | 230 accent_wallpaper · 231 accent_windows · 232 accent_pick · 240 color_indigo · 241 color_teal · 242 color_amber · 243 color_rose · 244 color_violet · 245 color_emerald |
| 玻璃强度 | 260 strength_35 · 261 strength_48 · 262 strength_64 · 263 strength_80 · 264 strength_92 |
| 面板/工具 | 280 start · 281 quick_settings · 282 clipboard · 283 timer（`menu_label` 拼 ` / pomodoro`）· 284 settings · 285 screenshot |

### 2.2 未映射真实 cmd（13，保留中文默认）

`180`、`210`、`233`、`250`–`254`、`287`、`288`、`289`、`290`、`291`；动态 `300 + i`（由伪 id 920 模板覆盖）。

### 2.3 伪 id（900..920，21 个；`pack_menu_table` 一并打包）

| 伪 id | key | 用途（C++ 处） |
|---|---|---|
| 900 | app_all_windows | 「所有窗口」弹窗标题 |
| 901..913 | menu_preset / menu_material / menu_appearance / menu_autohide / menu_size / menu_position / menu_bar_content / menu_radius / menu_strength / menu_gap / menu_motion / menu_speed / menu_accent | 13 个弹窗标题（「面板与工具」无 key，保留默认） |
| 914 / 915 | app_pin / app_unpin | cmd 210 的两态标签（按 `pin` 选择） |
| 916 | restore_hidden_apps | cmd 180 基础串，C++ 拼 ` (N)` |
| 917 | accent_custom | cmd 233 基础串，C++ 拼 ` (#RRGGBB)` |
| 918 / 919 | accent_palette_n / accent_palette_none | cmd 250..254 格式串（`%d` + `%s`/无） |
| 920 | app_switch_to | cmd 300+i 前缀，C++ 拼 `title` |

> 伪 id 只在标签表中使用，不会传给 `TrackPopupMenuEx`；真实 cmd 目前到 309（309 留给 Hub），与 900+ 无冲突。
> 注意 918/919 是 `swprintf` 格式串（`%d`/`%s`，i18n 的 16 语言表均保留这两个占位符；若后续改 i18n 文案需保持）。

---

## 3. `src/settings.blood` → `main.blood` 补丁（**必打**，否则 `lang` 永远写 -1）

> 行号按 `main @ 794636f`；`Config.lang` 有默认值 -1，所以不打此补丁也能 `blood check`，但 `persist` 构造 `Config` 时不填 `lang` 就会恒写 -1。
> **顺序建议**：若同时应用 `CONTRACT-S7-SETTINGS.md`，先打 S7 再打本节（本节第 2 步的全局替换会覆盖 S7 §3.2 新增的那次 `persist(...)` 调用）。

### 3.1 `persist` 增加 `cur_lang` 参数 + 写 `lang`（约 line 878–916）

1) 函数签名末尾加参数（原文最后一行）：
```blood
                show_apps: bool, xoff: i32, show_desk: bool, radius_dip: i32, gap_dip: i32, imported: bool, show_sys: bool, accent_hex: i32)
```
改为：
```blood
                show_apps: bool, xoff: i32, show_desk: bool, radius_dip: i32, gap_dip: i32, imported: bool, show_sys: bool, accent_hex: i32, cur_lang: i32)
```
2) `Config { ... }` 字面量在 `speed: speed_mode,` 后加一行：
```blood
        speed: speed_mode,
        lang: cur_lang,
        imported: imported,
```
3) **全部 28 处 `persist(...)` 调用**（均在 `run_app` 内，且都以 `, imported_flag, show_sys, accent_hex)` 结尾）统一把结尾替换为 `, imported_flag, show_sys, accent_hex, cur_lang)`。可直接全局替换：
```text
查找： , imported_flag, show_sys, accent_hex)
替换： , imported_flag, show_sys, accent_hex, cur_lang)
```
> 若已应用 CONTRACT-S7-SETTINGS.md §3.2，请确认其新增的那一次 `persist(...)` 也已被替换（同样以该后缀结尾，全局替换会自动覆盖）。

### 3.2 `cur_lang` 变量（约 line 1079，紧接 `cfg` 加载之后）

```blood
    let cfg = if reset_flag { tidebar.settings.defaults() } else { tidebar.settings.load() }
    let cur_lang: i32 = cfg.lang
```
`cur_lang` = 持久化偏好（`-1` 跟随系统 / `0..15` 显式语言）；`refresh` 时由热重载同步。

### 3.3 `push_menu_labels` 辅助函数（加在 `persist` 定义之前，约 line 877）

```blood
// G-03: push the localized menu table (i18n key -> label) to the native host so the next
// tb_menu call builds its popup with the active language, with no C++ -> Blood callback.
priv fn push_menu_labels(lang: i32) needs { tidebar.bridge.Win, std.mem.Arena } {
    let text = tidebar.i18n_menu.pack_menu_table(lang)
    let cs = std.ffi.CStr.from_str(text) catch { std.Malformed {} => c"" }
    tidebar.bridge.Win.set_menu_labels(cs.as_ptr(), cs.len())
}
```

### 3.4 启动时初始化 `set_lang` + 首推菜单标签（约 line 1332–1335）

原文：
```blood
    // F-05 settings panel state: active category page, language id, autostart toggle.
    let set_page: i32 = 0
    let set_lang: i32 = 0
    let set_autostart = false
```
改为：
```blood
    // F-05/G-03 settings panel state: active category page, language, autostart toggle.
    // settings.lang = -1 follows the Windows UI language list; an explicit 0..15 wins.
    let lang_tags_buf = std.bytes.Bytes.zeroed(256)
    let lang_tags_n = tidebar.bridge.Win.user_locale(mut lang_tags_buf)
    let lang_tags = if lang_tags_n > 0 { std.text.from_utf8_lossy(lang_tags_buf.view_range(0, lang_tags_n.to_u64())) } else { "" }
    let set_page: i32 = 0
    let set_lang: i32 = tidebar.i18n_store.resolve_lang(cur_lang, lang_tags)
    let set_autostart = false
    push_menu_labels(set_lang)
```
说明：`set_lang` 现在是**解析后的生效语言（0..15）**，供 `panel_settings` 显示/网格选中、`pack_menu_table` 与后续 `i18n.t` 使用；`cur_lang` 是写回 `settings.json` 的偏好（可为 -1）。此处在 `Win.init()` 之后，`tb_user_locale` 无窗口依赖，安全。

### 3.5 热重载同步（约 line 2843，`let c = tidebar.settings.load()` 之后）

```blood
                // load() migrates older files, quarantines corrupt ones and falls back to defaults.
                let c = tidebar.settings.load()
                if c.lang != cur_lang {
                    cur_lang = c.lang
                    set_lang = tidebar.i18n_store.resolve_lang(cur_lang, lang_tags)
                    push_menu_labels(set_lang)
                }
```
外部手改 `settings.json` 的 `lang` → 600ms 内同步 `cur_lang`/`set_lang` 并刷新 C++ 菜单标签；`persist` 写入的 `lang` 与 `cur_lang` 相等，因此面板改语言后热重载不会回退。

### 3.6 设置面板语言切换 hook

**当前 main（未应用 S7 §3.2，旧分支，约 line 2518）**：
```blood
                        } else if sid >= 300 && sid < 316 && set_page == 1 {
                            set_lang = sid - 300
                            cur_lang = set_lang
                            push_menu_labels(set_lang)
                            persist(preset_id, dark_ov, material, strength, tier, pos_flag, show_clock, use_24h, accent_mode, middle_mode, motion_mode, speed_mode, auto_hide, n, show_apps, xoff.to_i32(), show_desk, radius_dip, gap_dip, imported_flag, show_sys, accent_hex, cur_lang)
                            repaint = true
                        }
```
**若已应用 CONTRACT-S7-SETTINGS.md §3.2（新分支 `sid >= 2000 && sid < 2016`，约在该块内）**：
```blood
                        } else if sid >= 2000 && sid < 2016 {
                            // 16 种语言格子：立即生效、写盘并刷新右键菜单文案
                            set_lang = sid - 2000
                            cur_lang = set_lang
                            push_menu_labels(set_lang)
                            persist(preset_id, dark_ov, material, strength, tier, pos_flag, show_clock, use_24h, accent_mode, middle_mode, motion_mode, speed_mode, auto_hide, n, show_apps, xoff.to_i32(), show_desk, radius_dip, gap_dip, imported_flag, show_sys, accent_hex, cur_lang)
                            repaint = true
                        }
```
（把上面 S7 块里的语言分支整段替换成这段；S7 的 `SetState { ... lang: set_lang ... }` 无需改动。）

---

## 4. `bridge.blood` + `win/comp_host.cpp` 补丁

### 4.1 `src/bridge.blood`（`extern service Win { ... }` 内，`cursor_x` 之前插入）

```blood
    // G-03: localized menu labels pushed from Blood (pack_menu_table) and the Windows UI
    // language tag list (BCP-47, ';'-separated) for settings.lang = -1.
    fn set_menu_labels(ptr_addr: u64, byte_len: u64) = "tb_set_menu_labels";
    fn user_locale(mut out: [u8]) -> i32 = "tb_user_locale";
```
（`mut out: [u8]` 按 ABI 规则展开为 C++ `(uint8_t* out, size_t cap)`，与 `tb_exe_path` 同形式。）

### 4.2 `win/comp_host.cpp`：标签表 + 两个导出（插在 `g_menu_state[23] = ...;` 声明之后，约 line 245）

> 编译注意：`comp_host.cpp` 是 UTF-8 无 BOM 源码；用 clang（项目默认）或 `cl /utf-8`，C++20。

```cpp
// G-03: localized menu labels pushed from Blood by tb_set_menu_labels. Rows are
// "<id>\t<label>\n" (ids 100..309 = real cmds, 900..920 = popup/template pseudo ids from
// src/i18n_menu.blood). All calls happen on the UI thread (Blood event loop -> tb_menu),
// so the table needs no lock.
static constexpr int32_t TB_LOC_MAX = 256;
int32_t g_loc_ids[TB_LOC_MAX]{};
std::wstring g_loc_labels[TB_LOC_MAX];
int32_t g_loc_count = 0;

const std::wstring* tb_loc_find(int32_t id) {
    for (int32_t i = 0; i < g_loc_count; ++i) {
        if (g_loc_ids[i] == id) return &g_loc_labels[i];
    }
    return nullptr;
}

__declspec(dllexport) void tb_set_menu_labels(const uint8_t* data, size_t len) {
    g_loc_count = 0;
    if (!data || len == 0) return;
    size_t p = 0;
    while (p < len && g_loc_count < TB_LOC_MAX) {
        size_t eol = p;
        while (eol < len && data[eol] != '\n') ++eol;
        size_t e = eol;
        if (e > p && data[e - 1] == '\r') --e;
        size_t tab = p;
        while (tab < e && data[tab] != '\t') ++tab;
        if (tab < e && tab > p && tab + 1 < e) {
            int32_t id = 0;
            bool ok = true;
            for (size_t q = p; q < tab; ++q) {
                if (data[q] < '0' || data[q] > '9') { ok = false; break; }
                id = id * 10 + static_cast<int32_t>(data[q] - '0');
            }
            if (ok && id >= 100 && id < 4096) {
                int src_len = static_cast<int>(e - tab - 1);
                int wlen = MultiByteToWideChar(CP_UTF8, 0, reinterpret_cast<const char*>(data + tab + 1), src_len, nullptr, 0);
                if (wlen > 0) {
                    std::wstring w(static_cast<size_t>(wlen), L'\0');
                    MultiByteToWideChar(CP_UTF8, 0, reinterpret_cast<const char*>(data + tab + 1), src_len, w.data(), wlen);
                    g_loc_ids[g_loc_count] = id;
                    g_loc_labels[g_loc_count] = w;
                    ++g_loc_count;
                }
            }
        }
        p = (eol < len) ? eol + 1 : len;
    }
}

// G-03: preferred Windows UI languages as ';'-joined BCP-47 tags (UTF-8), most preferred
// first. Falls back to the regional locale when the UI-language list is unavailable.
__declspec(dllexport) int32_t tb_user_locale(uint8_t* out, size_t cap) {
    if (!out || cap < 2) return -1;
    std::wstring joined;
    wchar_t wbuf[256]{};
    ULONG nlang = 0;
    ULONG chars = 256;
    if (GetUserPreferredUILanguages(MUI_LANGUAGE_NAME, &nlang, wbuf, &chars)) {
        ULONG i = 0;
        while (i < chars && wbuf[i] != L'\0') {
            if (!joined.empty()) joined.push_back(L';');
            while (i < chars && wbuf[i] != L'\0') {
                joined.push_back(wbuf[i]);
                ++i;
            }
            ++i; // skip the NUL after this tag
        }
    }
    if (joined.empty()) {
        wchar_t loc[LOCALE_NAME_MAX_LENGTH]{};
        if (GetUserDefaultLocaleName(loc, LOCALE_NAME_MAX_LENGTH) > 0) joined = loc;
    }
    if (joined.empty()) return -1;
    int m = WideCharToMultiByte(CP_UTF8, 0, joined.c_str(), static_cast<int>(joined.size()),
                                reinterpret_cast<char*>(out), static_cast<int>(cap), nullptr, nullptr);
    return m > 0 ? m : -1;
}
```

### 4.3 `win/comp_host.cpp`：`tb_menu` 内的 `loc_append` / `loc_str` 包装

在 `tb_menu` 开头 `if (!m) return 0;` 之后插入：

```cpp
    auto loc_str = [](int32_t id, const wchar_t* def) -> const wchar_t* {
        const std::wstring* s = tb_loc_find(id);
        return (s && !s->empty()) ? s->c_str() : def;
    };
    auto loc_append = [](HMENU menu, UINT flags, UINT_PTR id, const wchar_t* def) -> BOOL {
        if ((flags & MF_POPUP) == 0 && id >= 100 && id < 4096) {
            const std::wstring* s = tb_loc_find(static_cast<int32_t>(id));
            if (s && !s->empty()) return AppendMenuW(menu, flags, id, s->c_str());
        }
        return AppendMenuW(menu, flags, id, def);
    };
```

**替换规则**（只需替换 `tb_menu` 函数体中、`loc_append` 定义**之后**的调用）：

1. 所有 `AppendMenuW(` → `loc_append(`。真实 cmd id 的静态项自动命中标签表；`MF_POPUP` 行的 id 是 HMENU 指针，`loc_append` 只查 `(flags & MF_POPUP)==0` 的 100..4095 int id，因此弹窗行安全走默认参数；`MF_SEPARATOR` id=0 同理。
2. 14 个弹窗标题把默认文本参数改成 `loc_str(<伪id>, L"<默认>")`：
   - `所有窗口` → 900；`预设` → 901；`材质` → 902；`外观` → 903；`自动隐藏` → 904；`尺寸` → 905；`位置` → 906；`Bar 上显示的内容` → 907；`圆角` → 908；`玻璃强度` → 909；`图标间距` → 910；`动效手感` → 911；`速度` → 912；`强调色` → 913。
   - 「面板与工具」无 key，**保持默认**（不包 `loc_str`）。
3. 动态项（5 处，逐行替换）：
   - 300+i：
     ```cpp
     std::wstring label = std::wstring(loc_str(920, L"切换到 — ")) + title;
     loc_append(mw, f, 300 + i, label.c_str());
     ```
   - 210：
     ```cpp
     loc_append(m, MF_STRING | (pin ? MF_CHECKED : MF_UNCHECKED), 210, pin ? loc_str(915, L"取消固定") : loc_str(914, L"固定到 Bar"));
     ```
   - 180：
     ```cpp
     std::wstring hidden_label = std::wstring(loc_str(916, L"恢复隐藏的应用")) + L" (" + std::to_wstring(hidden_n) + L")";
     loc_append(m, MF_STRING | (hidden_n > 0 ? 0 : MF_GRAYED), 180, hidden_label.c_str());
     ```
   - 233：
     ```cpp
     std::wstring custom_label = std::wstring(loc_str(917, L"自定义色值…")) + L" (" + hexbuf + L")";
     loc_append(mac, MF_STRING | (amode == 4 ? MF_CHECKED : MF_UNCHECKED), 233, custom_label.c_str());
     ```
   - 250..254（整段替换 for 循环体）：
     ```cpp
     for (int i = 0; i < 5; ++i) {
         int col = g_menu_state[16 + i] & 0xFFFFFF;
         wchar_t lb[128]{};
         if (col != 0) {
             wchar_t hx[16]{};
             swprintf(hx, 16, L"#%06X", static_cast<unsigned>(col));
             swprintf(lb, 128, loc_str(918, L"壁纸主色 %d（%s）"), i + 1, hx);
         } else {
             swprintf(lb, 128, loc_str(919, L"壁纸主色 %d（无采样）"), i + 1);
         }
         bool won = amode == 5 && col != 0 && ahex == col;
         loc_append(mac, MF_STRING | (won ? MF_CHECKED : MF_UNCHECKED) | (col == 0 ? MF_GRAYED : 0), 250 + i, lb);
     }
     ```
   - 283 无需特殊处理：`loc_append(mpn, MF_STRING, 283, L"计时器 / 番茄钟")` 会自动取到打包好的组合标签。
4. **排除规则**：`287..291`、`面板与工具` 无 key，保持默认中文；`pl.name`（240..245）与 `pl.id` 传的是 `wchar_t*`，替换成 `loc_append(..., pl.id, pl.name)` 后仍按 id 命中；`loc_append(m, MF_STRING | schk(35), 260, L"轻薄 35%")` 等同样直接替换即可。
5. 首次推送前（`tb_set_menu_labels` 从未调用或改为空表）：`g_loc_count == 0` → 所有标签回退默认中文，行为与现在完全一致。

---

## 5. 启动/切换完整闭环（时序）

1. 启动：`settings.load()` → `cur_lang = cfg.lang` → `Win.init` → `Win.user_locale()` 取系统 BCP-47 列表 → `set_lang = i18n_store.resolve_lang(cur_lang, tags)` → `push_menu_labels(set_lang)`（`i18n_menu.pack_menu_table` → `Win.set_menu_labels`）。
2. 右键菜单：`tb_menu` 在 C++ 内直接查 `g_loc_ids/g_loc_labels` 构建菜单，无回调；未命中 → 默认中文。
3. 用户在设置面板点语言格：`set_lang = idx`、`cur_lang = idx`、`push_menu_labels(idx)`、`persist(... cur_lang)`（写 `settings.json` 的 `lang`）→ `repaint`；下一次右键即新语言。
4. 外部改 `settings.json lang`：600ms 热重载 `c.lang != cur_lang` → 同步两个变量 + `push_menu_labels` + `repaint`。
5. 设回跟随系统：目前 UI 没有「跟随系统」格子（16 格为显式语言）；手改 `settings.json` 为 `"lang":-1` 或删字段（迁移注入 -1）即跟随系统，热重载生效。契约不新增 UI 项以免改动 S7 几何/测试（后续可选加一个「跟随系统」选项）。

---

## 6. 已知边界（如实）

- `lang` 只影响 **C++ 右键菜单标签** 与 `set_lang`/`panel_settings` 已有语言状态；面板内部文案（设置中心静态中文等）仍是硬编码中文，未在本次范围（B7 原任务只做菜单映射）。
- 语言切换后仅菜单即时刷新；`panel_settings` 的语言格选中态通过 `set_lang` 在下一帧重绘。
- `resolve_lang(-1, "")` 回退 `LANG_EN (0)`：这是 `i18n.blood` 的默认语言（`lang_from_tag`/`clamp_lang` 均回 0）；Windows 上正常会有 `tb_user_locale` 的 UI 语言列表，不会落空。
- 系统语言运行中改变不会即时重解析（仅启动时取一次 `lang_tags`）；可通过重开程序或把手改 `lang` 触发。
- `i18n.blood` 未修改；若后续给 287..291 补 key，只需在 `i18n.blood` 加 key 并在 `i18n_menu.menu_key_for_cmd` 加映射，`menu_ids()`/`pack_menu_table` 自动带上（同时把对应 cmd 加进 `menu_ids()`）。
- `Config.lang` 使用 struct 字段默认值 `= -1`：这让未打 §3 补丁的 `main.blood` 仍可编译（不阻塞其他 worker），但**不落盘真实语言**——integrator 务必按 §3 打补丁并实测「面板选语言 → 重开 → 菜单仍为该语言」。

---

## 7. 本次交付 commit

- 文件：`src/i18n_menu.blood`（新）、`src/i18n_store.blood`（新）、`src/settings.blood`（改）
- 分支：`TryWorld2026/s7-settings-edit`；commit：**`57528cd`**（未 push、未 merge main）
- 全量 `blood test` → **552/552 passed**（failed=0 skipped=0 refused=0）
