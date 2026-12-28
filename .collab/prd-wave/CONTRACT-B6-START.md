# CONTRACT B6 — 开始菜单 Pinned / Recent / A–Z 分区 + 只读卸载注册表枚举

日期：2026-12-29 · 工作树 `C:/Users/18225/orca/workspaces/Tidebar/b6-start-plus`（分支 `TryWorld2026/b6-start-plus`，基线源码同 `main@7886c88`）
交付文件（仅这些，均未触碰 `main.blood` / `package.blood` / `win_enum.cpp`）：

| 文件 | 说明 |
|---|---|
| `src/start_sections.blood` | 新增，纯模型：MRU、Pinned、A–Z 分组、`build_home`、Pinned/Recent 网格几何 + 17 条测试（`-k start_sections` 17 条） |
| `src/panel_start.blood` | 仅追加 `start_draw2` / `start_hit2` 与 id/几何常量；旧 `draw` / `row_at` / 所有 public 签名原样保留 |
| `win/uninstall.cpp` | 新增，只读注册表枚举 C ABI（`extern "C" tb_uninst_*`），不 include `native.h`，无执行/写注册表 API |
| `src/uninstall_bridge.blood` | 新增，`tidebar.bridge_uninst` 的 `Native` 服务声明 + UTF-8 字符串 helper |
| `tools/probe_uninstall.cpp` | 新增，只读控制台探针（编译独立 exe 调 `refresh/count/name`，断言 ≥5、无空名、无重复） |
| `tools/verify-uninstall.py` | 新增，`clang++`/`g++` 编译并运行探针 + 源码安全审计，当前 8/8 PASS（本机 90 条） |

验证状态见 `status/b6-start-plus.md`。

---

## 1. 卸载枚举 C ABI（`win/uninstall.cpp`）

只读枚举三处根（`RegOpenKeyExW` + `KEY_READ | view`，子键继承同 view）：

1. `HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall` · `KEY_WOW64_64KEY`
2. 同上 · `KEY_WOW64_32KEY`（实际落在 `WOW6432Node`）
3. `HKCU\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall` · `KEY_WOW64_64KEY`

过滤：`DisplayName` 缺失/空 → 跳过；`SystemComponent == 1`（DWORD/QWORD/字符串 `"1"`）→ 跳过；`ParentKeyName` 非空（更新/语言包）→ 跳过；`UninstallString` 缺失/空 → 跳过。去重键 = 大小写不敏感的 `DisplayName + "\x1f" + UninstallString`（先到先得：HKLM64 → HKLM32 → HKCU）；按 `DisplayName` 升序（ASCII 大小写不敏感、tie 再比 UninstallString）；上限 512 条。全部输出 UTF-8，不带终止符。

| 导出 | 签名 | 语义 |
|---|---|---|
| `tb_uninst_refresh` | `int32_t (void)` | 重读三处根并替换缓存，返回条数（本机实测 cold 15–47 ms / warm 31–32 ms）；异常返回 -1 并清空 |
| `tb_uninst_count` | `int32_t (void)` | 当前缓存条数（未 refresh 时为 0） |
| `tb_uninst_name` | `int32_t (int32_t i, uint8_t* out, size_t cap)` | `DisplayName` |
| `tb_uninst_uninstall_cmd` | 同上 | 原始 `UninstallString`（**仅返回字符串，绝不调用**） |
| `tb_uninst_quiet_cmd` | 同上 | `QuietUninstallString`，不存在时写 0 字节并返回 0 |
| `tb_uninst_icon` | 同上 | `DisplayIcon` 原值（可能含 `,0` 图标序号） |
| `tb_uninst_version` | 同上 | `DisplayVersion` |
| `tb_uninst_publisher` | 同上 | `Publisher` |
| `tb_uninst_install_location` | 同上 | **扩展导出**：`InstallLocation`（供 S3 `shortcuts` 共享目录规则使用） |

Buffer 约定（与 `launcher.cpp` 一致）：`out == nullptr` → -1；`cap < 字节数` → -1（不截断）；否则写入并返回字节数（空字符串返回 0）；`i` 越界 → -1。

`src/uninstall_bridge.blood`（`namespace tidebar.bridge_uninst`）声明 `extern service Native` 映射以上 9 个符号，并提供 `app_name/uninstall_cmd/quiet_cmd/icon/version/publisher/install_location(index) -> str`（`TEXT_CAP = 4096`）。

### 探针与验证

```sh
python tools/verify-uninstall.py
# PASS: 8/8 checks; probe: count=90, empty names=0, duplicate pairs=0, duplicate name pairs=1 (1.1%), sorted, warm 32 ms
```

探针只调用 `tb_uninst_refresh/count/name/uninstall_cmd/quiet_cmd/icon/version/publisher/install_location`，从不执行卸载；`verify-uninstall.py` 还会扫描 `win/uninstall.cpp` 源码确认不含 `ShellExecute/CreateProcess/WinExec/system/popen/RegSetValue/RegDeleteKey` 等。

---

## 2. 开始菜单模型（`src/start_sections.blood`）

`namespace tidebar.start_sections`，无 `needs`/无 extern/无 I/O。

- **MRU**：`Mru { items: Vec<MruItem> }`，`MruItem { app_key: str, count: i32, last_min: i32 }`（`@derive(std.Json)`）。
  - `mru_new()`；`mru_record(mut m, key, now_min)`：trim 后空 key 忽略；同 key（ASCII 大小写不敏感）累加 `count+1`、更新 `last_min` 并移到最前；新 key 插到最前；尾部裁剪到 50 条。
  - `mru_top(m, n) -> Vec<str>`：按 `last_min` 降序取 key（相等保持存储顺序）；`n<=0` 返回空。
  - `mru_to_json(m)` / `mru_from_json(text)`：`{ "items": [...] }`；非对象 / 坏 JSON / 缺字段返回空 `Mru`；加载时丢弃空 key、大小写不敏感去重、`count<1` 钳到 1、上限 50。
- **Pinned**：`pins_add(mut pins, key)`（trim、空忽略、CI 去重）、`pins_remove(mut pins, key) -> bool`、`pins_has(pins, key) -> bool`、`pins_move(mut pins, from, to) -> bool`（目标钳到 `[0,len-1]`，源非法返回 false）。`default_pin_keys(apps, n)` 取前 `n` 个非空应用名，用于首次启动播种。
- **分区**：`build_home(apps, pinned_keys, mru_keys) -> HomeLayout { pinned_indices: Vec<i32>, recent_indices: Vec<i32>, letter_buckets: Vec<i32> }`
  - `find_app(apps, key)`：先精确匹配（trim 后），再 ASCII 大小写不敏感回退；未找到 -1。
  - `pinned_indices`：按 `pinned_keys` 顺序映射到 `apps` 下标；未匹配/重复跳过；上限 10（`PIN_MAX`，2 行 × 5 列）。
  - `recent_indices`：按 `mru_keys` 顺序映射；跳过未匹配、重复、**以及已在 Pinned 中出现的应用**（两区不重复展示）；上限 6（`RECENT_MAX`，2 列 × 3 行）。
  - `letter_buckets(apps)`：并行数组，`0..25` = A–Z（首字节 ASCII 大小写不敏感），`26` = `#`（数字/符号/CJK/空名）。另有 `letter_bucket_of`、`letter_label(0..25 -> "A".."Z", 其它 -> "#")`、`letter_groups(apps) -> Vec<LetterGroup>`（A–Z/# 非空组，组内按名字 ASCII CI 排序）。
- **迁移持久化**（推荐单文件 `%APPDATA%\Tidebar\recent.json`，通过 `Win.write_atomic`）：
  - `state_to_json(pins, mru)` / `state_from_json(text) -> (Vec<str>, Mru)`；JSON 形状：
    ```json
    {"pins":["Calculator","Edge"],"mru":{"items":[{"app_key":"Notes","count":3,"last_min":30512345}]}}
    ```
    坏数据安全回 `(空 Vec, 空 Mru)`；pins 去重 trim，mru 按 `mru_from_json` 规则清洗。

### 几何常量（panel-local DIP，与 `panel_start.W/H` 一致 640×460）

- 搜索框沿用旧值：`SEARCH_Y=14, SEARCH_H=46`（结束 60）。
- Pinned：`PIN_HEAD_Y=72, SECTION_HEAD_H=18, PIN_Y=92`；5 列，`PIN_CELL_W = W/5 = 128`，`PIN_CELL_H=78`，最多 2 行（92..248）。图标 40×40，中心 `(cell.x+64, cell.y+26)`；标签条 `y=cell.y+52, h=16, x=cell.x+8, w=112`（文字 10.5 DIP，居中截断）。
- Recent：`RECENT_HEAD_Y=258`，`RECENT_Y=278`；2 列 × 3 行，列宽 `RECENT_COL_W=302`、列间距 8、行高 `RECENT_ROW_H=40`（278..398）。图标 26×26，中心 `(cell.x+24, cell.y+20)`；标签 `x=cell.x+44, w=cell.w-56`，12.5 DIP。
- 页脚：`FOOT_Y=426`（沿用 `H-PAD-KEYCAP_H`），高 20，底边 = `H-PAD = 446`。
- 纯函数：`pin_cell_rect(i)`、`pin_icon_rect(i)`、`pin_label_rect(i)`、`pin_cell_at(lx,ly)`、`recent_row_rect(i)`、`recent_row_at(lx,ly)`、`rect_contains/rects_overlap/rect_inside`。

---

## 3. `panel_start` 新 API + id 编码（旧 API 零破坏）

旧 `W/H`、`draw`、`build`、`row_at`、`row_at` 系列全部原样保留（`main.blood` 在 integrator 切换前行为不变）。

```blood
// 纯函数（无 needs，可单测）
pub fn start_hit2(px: f32, py: f32, query: str,
                  res: Vec<tidebar.search.SearchResult>, rank: Vec<i32>, apps: Vec<str>,
                  pinned: Vec<str>, mru_keys: Vec<str>, scroll: i32, x: f32, y: f32) -> i32

pub fn start_draw2(px: f32, py: f32, p: tidebar.palette.Palette, query: str,
                   res: Vec<tidebar.search.SearchResult>, rank: Vec<i32>, apps: Vec<str>,
                   pinned: Vec<str>, mru_keys: Vec<str>, sel: i32, scroll: i32)
    needs { tidebar.bridge.Win, std.mem.Arena, tidebar.bridge_launcher.Native }
```

行为：
- `query` trim 后为空 → 绘制/命中 Smooth 首页：搜索框（放大镜 + 占位提示）、`Pinned` 标题 + 项数、最多 10 个 5 列图标格（真实图标 `bridge_launcher.Native.icon(app_index, cx, cy, 40)`，失败回退 accent 字母圆角格）+ 截断名称、`Recent` 标题 + 项数、最多 6 个 2 列行（真实图标 26 + 名称）、空状态文案、左下键帽 `↑↓ 选择 / Enter 打开 / Esc 关闭`、右下动作 chip `电源` / `卸载`。
- `query` 非空 → `start_draw2` 直接委托旧 `draw(...)`（真实图标搜索结果列表、特殊行、选中 pill、滚动、页脚计数全部保持原样）。
- 坐标：`px,py` 是面板左上角（window DIP）；`start_hit2` 接收 window 坐标 `x,y`，内部转 panel-local；面板外返回 0。
- `sel`：`-1` 无选中；首页模式下 `0..pinned_count-1` = Pinned 槽位，`pinned_count..pinned_count+recent_count-1` = Recent 槽位；搜索模式下沿用旧语义（绝对结果行，旧 `draw` 使用）。

### `start_hit2` id 编码表（互不重叠）

| id 范围 | 常量 | 含义 |
|---|---|---|
| `0` | `ID_NONE` | 无命中 / 面板外 / 装饰区（搜索框、标题、键帽） |
| `100..109` | `ID_PIN_BASE + slot` | Pinned 槽位 `slot`（`PIN_MAX=10`；是 `pinned_indices` 的位置，不是 app 下标） |
| `200..205` | `ID_RECENT_BASE + slot` | Recent 槽位 `slot`（`RECENT_MAX=6`，row-major：`row=slot/2, col=slot%2`） |
| `300..307` | `ID_SEARCH_BASE + slot` | 搜索模式可见行 `slot`（`ROWS=8`）；绝对行 = `scroll + slot` |
| `900` | `ID_POWER` | 首页页脚 `电源` chip（仅空 query 可命中；接 S3 电源菜单/桥） |
| `901` | `ID_UNINSTALL` | 首页页脚 `卸载` chip（仅空 query 可命中；接 S3 卸载匹配，见 §5） |

辅助纯函数：`is_pin_id`、`is_recent_id`、`is_search_id`、`pin_slot_of`、`recent_slot_of`、`search_row_of(id, scroll)`、`power_chip_rect()`、`uninstall_chip_rect()`。
已测不变量：`100+10 <= 200`、`200+6 <= 300`、`300+8 <= 900 < 901`；搜索模式不命中 footer chip；首页标题/键帽/搜索框不命中；空格 query 走首页。

---

## 4. Integrator 精确补丁（`package.blood` + `main.blood` + `win/uninstall.cpp`）

> 说明：以下基于 `main@7886c88`（本地分支 `4d6e933` 仅多 docs 提交）的 `src/main.blood`。若其他 worker（尤其 S3）已改同一段，按行号定位后合并语义。

### ① `package.blood` — 把 `win/uninstall.cpp` 加入 C 源

把 `c_sources` 最后一项 `"win/notify_host.cpp"` 改为：

```blood
                "win/notify_host.cpp", "win/uninstall.cpp"]
```

无需新增 libs（`advapi32` 已在 `libs` 列表；`uninstall.cpp` 只用 `advapi32` 的 Reg* API）。

### ② `main()` provide + `run_app` needs

完整替换 `src/main.blood:24-48` 的 `pub fn main()` 为：

```blood
pub fn main() -> u8 {
    provide { tidebar.bridge.Win } {
        provide { std.sys.Host } {
            provide { std.mem.Arena } {
                provide { tidebar.bridge_launcher.Native } {
                    provide { tidebar.bridge_keys.Native } {
                        provide { tidebar.bridge_clip.Native } {
                            provide { tidebar.bridge_sysext.Native } {
                                provide { tidebar.bridge_media.Native } {
                                    provide { tidebar.bridge_img.Native } {
                                        provide { tidebar.bridge_shot.Native } {
                                            provide { tidebar.bridge_wp.Native } {
                                                provide { tidebar.bridge_surv.Native } {
                                                    provide { tidebar.bridge_sw.Native } {
                                                        provide { tidebar.bridge_tray.Native } {
                                                            provide { tidebar.bridge_notify.Native } {
                                                                provide { tidebar.bridge_uninst.Native } {
                                                                    return run_app()
                                                                }
                                                            }
                                                        }
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
```

`run_app` 的 `needs` 末尾补 `tidebar.bridge_uninst.Native`（整行替换为）：

```blood
priv fn run_app() -> u8 needs { tidebar.bridge.Win, std.sys.Env, std.mem.Arena, std.sys.Fs, tidebar.bridge_launcher.Native, tidebar.bridge_keys.Native, tidebar.bridge_clip.Native, tidebar.bridge_sysext.Native, tidebar.bridge_media.Native, tidebar.bridge_img.Native, tidebar.bridge_shot.Native, tidebar.bridge_wp.Native, tidebar.bridge_surv.Native, tidebar.bridge_sw.Native, tidebar.bridge_tray.Native, tidebar.bridge_notify.Native, tidebar.bridge_uninst.Native } {
```

### ③ `main.blood` — 首页状态、持久化 helper 与 `sm_activate`

在 `sm_activate`（当前 `main.blood:145`）之前加入以下 helper，并把 `sm_activate` 替换为带 MRU 记录的新版（若 S3 已扩展特殊行分支，保留其分支，只替换 app 分支的 `Native.open` 为 `sm_home_open`）：

```blood
// B-06: %APPDATA%\Tidebar\recent.json (pins + MRU).
priv fn sm_home_path() -> str needs { std.sys.Env } {
    match std.sys.Env.var("APPDATA") {
        .Some(base) => "$base\\Tidebar\\recent.json",
        .None => "",
    }
}

priv fn sm_home_load(mut pins: Vec<str>, mut m: tidebar.start_sections.Mru)
    needs { std.sys.Env, std.sys.Fs } {
    let p = sm_home_path()
    if p == "" { return }
    if !(std.sys.Fs.exists(p) ?? false) { return }
    let text = std.sys.Fs.read_text(p) ?? ""
    let (loaded_pins, loaded_mru) = tidebar.start_sections.state_from_json(text)
    let i: u64 = 0
    while i < loaded_pins.len() {
        tidebar.start_sections.pins_add(mut pins, loaded_pins[i])
        i += 1
    }
    m.items.clear()
    let j: u64 = 0
    while j < loaded_mru.items.len() {
        m.items.push(loaded_mru.items[j].clone())
        j += 1
    }
}

priv fn sm_home_save(pins: Vec<str>, m: tidebar.start_sections.Mru)
    needs { std.sys.Env, std.sys.Fs, std.mem.Arena, tidebar.bridge.Win } {
    let p = sm_home_path()
    if p == "" { return }
    let dir = match std.sys.Env.var("APPDATA") {
        .Some(base) => "$base\\Tidebar",
        .None => "",
    }
    if dir != "" { let _ = std.sys.Fs.make_dir_all(dir) ?? () }
    let text = tidebar.start_sections.state_to_json(pins, m)
    let cp = std.ffi.CStr.from_str(p) catch { std.Malformed {} => c"" }
    let ct = std.ffi.CStr.from_str(text) catch { std.Malformed {} => c"" }
    let _ = tidebar.bridge.Win.write_atomic(cp.as_ptr(), cp.len(), ct.as_ptr(), ct.len())
}

priv fn sm_seed_pins(mut pins: Vec<str>, apps: Vec<str>) {
    if pins.len() > 0 { return }
    let seeds = tidebar.start_sections.default_pin_keys(apps, 10)
    let i: u64 = 0
    while i < seeds.len() {
        tidebar.start_sections.pins_add(mut pins, seeds[i])
        i += 1
    }
}

// Opens a launcher entry, records the launch in MRU and writes recent.json atomically.
priv fn sm_home_open(app_index: i32, mut m: tidebar.start_sections.Mru,
                     pins: Vec<str>, apps: Vec<str>)
    needs { tidebar.bridge_launcher.Native, std.mem.Arena, std.sys.Env, std.sys.Fs, tidebar.bridge.Win } {
    if app_index < 0 || app_index.to_u64() >= apps.len() { return }
    let _ = tidebar.bridge_launcher.Native.open(app_index)
    let now_min = tidebar.bridge.Win.local_minutes()
    tidebar.start_sections.mru_record(mut m, apps[app_index.to_u64()], now_min)
    sm_home_save(pins, m)
}

// B-01/B-02: open the selected search row — special links via ShellExecute, apps via launcher.
priv fn sm_activate(sel: i32, res: Vec<tidebar.search.SearchResult>, rank: Vec<i32>, n_spec: i32,
                    mut sm_mru: tidebar.start_sections.Mru, sm_pinned: Vec<str>, apps: Vec<str>)
    needs { tidebar.bridge_launcher.Native, std.mem.Arena, std.sys.Env, std.sys.Fs, tidebar.bridge.Win } {
    if sel < n_spec {
        let sr = tidebar.panel_start.special_at(res, sel)
        if sr.kind == tidebar.search.KIND_URL || sr.kind == tidebar.search.KIND_PATH || sr.kind == tidebar.search.KIND_DEEPLINK {
            let cp = std.ffi.CStr.from_str(sr.value) catch { std.Malformed {} => c"" }
            let _ = tidebar.bridge_launcher.Native.open_target(cp.as_ptr(), cp.len())
        }
        return
    }
    let ri = sel - n_spec
    if ri >= 0 && ri.to_u64() < rank.len() {
        sm_home_open(rank[ri.to_u64()], mut sm_mru, sm_pinned, apps)
    }
}
```

在 `run_app` 的 `let sm_scroll: i32 = 0` 之后加入：

```blood
    let sm_pinned: Vec<str> = Vec.new()
    let sm_mru = tidebar.start_sections.mru_new()
    let sm_mru_keys: Vec<str> = Vec.new()
    sm_home_load(mut sm_pinned, mut sm_mru)
    sm_mru_keys = tidebar.start_sections.mru_top(sm_mru, 32)
```

在 **两处** 扫描应用之后（WinTap 分支 `main.blood:1454` 与 `cmd == 280` 分支 `main.blood:1991`，均在 `let (r0, k0) = tidebar.panel_start.build(...)` 之前）插入同样两行：

```blood
                            sm_seed_pins(mut sm_pinned, sm_apps)
                            sm_mru_keys = tidebar.start_sections.mru_top(sm_mru, 32)
```

（`cmd == 280` 分支缩进少 4 空格，缩进对齐即可。）

### ④ `main.blood` — 切换 `start_draw2` / `start_hit2`

1. `draw_frame` 签名（`main.blood:562`）在 `sm_sel: i32, sm_scroll: i32` 后加两个参数：

```blood
                   sm_rank: Vec<i32>, sm_apps: Vec<str>, sm_sel: i32, sm_scroll: i32,
                   sm_pinned: Vec<str>, sm_mru_keys: Vec<str>)
```

2. `draw_frame` 内 `panel_id == 1` 的绘制调用（`main.blood:867`）替换为：

```blood
        if panel_id == 1 {
            tidebar.panel_start.start_draw2(pr.x, pr.y, p, sm_query, sm_res, sm_rank, sm_apps, sm_pinned, sm_mru_keys, sm_sel, sm_scroll)
        }
```

3. `draw_frame` 调用处（`main.blood:3252`）末尾 `pan_vis, sm_query, sm_res, sm_rank, sm_apps, sm_sel, sm_scroll)` 改为：

```blood
                pan_vis, sm_query, sm_res, sm_rank, sm_apps, sm_sel, sm_scroll, sm_pinned, sm_mru_keys)
```

4. 把输入处理里 `if panel_id == 1 { ... } else if panel_id == 2 {` 的 `panel_id == 1` 分支（`main.blood:2148–2193`，从 `if panel_id == 1 {` 到 `} else if panel_id == 2 {` 之前）整段替换为：

```blood
                if panel_id == 1 {
                    let sm_home_live = tidebar.start_sections.build_home(sm_apps, sm_pinned, sm_mru_keys)
                    let sm_pn = sm_home_live.pinned_indices.len().to_i32()
                    let sm_rn = sm_home_live.recent_indices.len().to_i32()
                    let sm_home_total = sm_pn + sm_rn
                    let sm_home_mode = std.text.len(std.text.trim(sm_query)) == 0
                    if ev.kind == 9 {
                        if ev.wheel >= 32 {
                            sm_query = tidebar.panel_start.push_cp(sm_query, ev.wheel)
                            let (r1, k1) = tidebar.panel_start.build(sm_query, sm_apps)
                            sm_res = r1
                            sm_rank = k1
                            tidebar.panel_start.file_append(mut sm_res)
                            sm_sel = 0
                            sm_scroll = 0
                            repaint = true
                        }
                    } else if ev.kind == 8 {
                        let vk = ev.pad
                        if vk == 8 {
                            if std.text.len(sm_query) > 0 {
                                sm_query = tidebar.panel_start.drop_last_cp(sm_query)
                                let (r1, k1) = tidebar.panel_start.build(sm_query, sm_apps)
                                sm_res = r1
                                sm_rank = k1
                                tidebar.panel_start.file_append(mut sm_res)
                                sm_sel = 0
                                sm_scroll = 0
                                repaint = true
                            }
                        } else if vk == 38 || vk == 40 {
                            if sm_home_mode {
                                sm_sel = tidebar.panel_start.move_sel(sm_sel, if vk == 38 { -1 } else { 1 }, sm_home_total, 0)
                                sm_scroll = 0
                            } else {
                                let ns = tidebar.panel_start.move_sel(sm_sel, if vk == 38 { -1 } else { 1 }, sm_total, sm_scroll)
                                sm_sel = ns
                                sm_scroll = tidebar.panel_start.scroll_for(sm_sel, sm_scroll, sm_total)
                            }
                            repaint = true
                        } else if vk == 13 {
                            if sm_home_mode {
                                if sm_home_total > 0 {
                                    let hs = tidebar.panel_start.clamp_sel(sm_sel, sm_home_total)
                                    let ai = if hs < sm_pn {
                                        sm_home_live.pinned_indices[hs.to_u64()]
                                    } else {
                                        sm_home_live.recent_indices[(hs - sm_pn).to_u64()]
                                    }
                                    sm_home_open(ai, mut sm_mru, sm_pinned, sm_apps)
                                    sm_mru_keys = tidebar.start_sections.mru_top(sm_mru, 32)
                                    sm_close = true
                                }
                            } else if sm_total > 0 {
                                sm_activate(sm_sel, sm_res, sm_rank, sm_nspec, mut sm_mru, sm_pinned, sm_apps)
                                sm_mru_keys = tidebar.start_sections.mru_top(sm_mru, 32)
                                sm_close = true
                            }
                        }
                    } else if ev.kind == 1 && in_panel {
                        let hid = tidebar.panel_start.start_hit2(pf_ev.rect.x, pf_ev.rect.y, sm_query,
                            sm_res, sm_rank, sm_apps, sm_pinned, sm_mru_keys, sm_scroll, ev.x, ev.y)
                        if sm_home_mode {
                            if tidebar.panel_start.is_pin_id(hid) {
                                let slot = tidebar.panel_start.pin_slot_of(hid)
                                if slot >= 0 && slot < sm_pn {
                                    let ai = sm_home_live.pinned_indices[slot.to_u64()]
                                    sm_sel = slot
                                    sm_home_open(ai, mut sm_mru, sm_pinned, sm_apps)
                                    sm_mru_keys = tidebar.start_sections.mru_top(sm_mru, 32)
                                    sm_close = true
                                }
                            } else if tidebar.panel_start.is_recent_id(hid) {
                                let slot = tidebar.panel_start.recent_slot_of(hid)
                                if slot >= 0 && slot < sm_rn {
                                    let ai = sm_home_live.recent_indices[slot.to_u64()]
                                    sm_sel = sm_pn + slot
                                    sm_home_open(ai, mut sm_mru, sm_pinned, sm_apps)
                                    sm_mru_keys = tidebar.start_sections.mru_top(sm_mru, 32)
                                    sm_close = true
                                }
                            } else if hid == tidebar.panel_start.ID_POWER {
                                // Hook: S3 power menu / power_bridge (see CONTRACT-S3-SHORTCUTS.md).
                                repaint = true
                            } else if hid == tidebar.panel_start.ID_UNINSTALL {
                                // Hook: uninstall matching for the selected home app (see §5).
                                repaint = true
                            }
                        } else if tidebar.panel_start.is_search_id(hid) {
                            let ri = tidebar.panel_start.search_row_of(hid, sm_scroll)
                            if ri >= 0 && ri < sm_total {
                                sm_sel = ri
                                sm_activate(sm_sel, sm_res, sm_rank, sm_nspec, mut sm_mru, sm_pinned, sm_apps)
                                sm_mru_keys = tidebar.start_sections.mru_top(sm_mru, 32)
                                sm_close = true
                            }
                        }
                    } else if ev.kind == 5 && in_panel {
                        if !sm_home_mode {
                            sm_scroll = tidebar.panel_start.clamp_scroll(sm_scroll + (if ev.wheel < 0 { 1 } else { -1 }), sm_total)
                            repaint = true
                        }
                    }
```

要点：
- 点击 Pinned/Recent 槽位：`start_hit2` 返回 `100+slot` / `200+slot` → 取 `pinned_indices[slot]` / `recent_indices[slot]` 的 **app 下标** → `sm_home_open` 调 `bridge_launcher.Native.open(app_index)`，成功后 `mru_record` + `sm_home_save`（`Win.write_atomic` 写 `recent.json`）。
- 点击搜索结果行：`start_hit2` 返回 `300+visible_slot` → `search_row_of(hid, sm_scroll)` 得绝对行 → `sm_activate`（内部改为 `sm_home_open`，同样记录 MRU）。
- `sm_close = true` 沿用原关闭路径；`sm_mru_keys` 在每次 `mru_record` 后刷新，下一次开面板 `start_draw2` 的 Recent 立即反映最新一次启动。
- `ID_POWER` / `ID_UNINSTALL` 两个 chip 的点击已命中并保留 hook；`ID_UNINSTALL` 可按 §5 接入 S3 `shortcuts.plan_uninstall`（先用 `sm_sel` 映射到选中首页应用；无选中可用 Pin 第 0 个或忽略）。
- 若 integrator 希望先不接 `recent.json`：删除 `sm_home_load/sm_home_save` 调用即可，`sm_pinned` 由 `sm_seed_pins` 播种，MRU 仅内存生效；其余不变。

---

## 5. 卸载入口与 S3 `shortcuts` 对接

`CONTRACT-S3-SHORTCUTS.md` §1.4 已交付纯模型 `tidebar.shortcuts.InstalledApp / UninstallPlan / plan_uninstall(...)`；S3 契约 §7 预留的 `tb_uninstall_enum` 行文本导出由本 B6 的 `tb_uninst_*` 缓存接口替代（字段更全、无行解析）。对接方式：

1. **刷新时机**：启动时或首次打开卸载确认/右键卸载菜单时调用一次 `tidebar.bridge_uninst.Native.refresh()`（返回条数；本机 ~15–47 ms，warm ~32 ms；不要把 `refresh` 放进每帧绘制）。
2. **构造 `InstalledApp` 列表**（`main.blood` 里按需组装，缓存到变量 `uninst_apps: Vec<tidebar.shortcuts.InstalledApp>`）：

```blood
let uninst_cnt = tidebar.bridge_uninst.Native.refresh()
let uninst_apps: Vec<tidebar.shortcuts.InstalledApp> = Vec.new()
let ui: i32 = 0
while ui < uninst_cnt {
    uninst_apps.push(tidebar.shortcuts.InstalledApp {
        name: tidebar.bridge_uninst.app_name(ui),
        display_icon: tidebar.bridge_uninst.icon(ui),
        uninstall_string: tidebar.bridge_uninst.uninstall_cmd(ui),
        install_location: tidebar.bridge_uninst.install_location(ui),
    })
    ui += 1
}
```

3. **匹配与确认（完全复用 S3，绝不自动执行）**：

```blood
let plan = tidebar.shortcuts.plan_uninstall(app_name, source_icon_dir, uninst_apps, steam_apps)
if plan.kind == tidebar.shortcuts.UN_UNINSTALLER {
    let msg = "确认卸载 ${plan.confirm_text}？"
    if tidebar.bridge_power.confirm_text(msg) != 0 {
        let _ = tidebar.bridge_power.uninstall_run(plan.target)
    }
} else if plan.kind == tidebar.shortcuts.UN_STEAM {
    let msg = "确认卸载 ${plan.confirm_text}？"
    if tidebar.bridge_power.confirm_text(msg) != 0 {
        let _ = tidebar.bridge_launcher.open_target(plan.target)
    }
} else if plan.kind == tidebar.shortcuts.UN_SETTINGS {
    let _ = tidebar.bridge_launcher.open_target(plan.target) // ms-settings:appsfeatures
}
```

- `app_name`：右键/首页选中的应用显示名；`source_icon_dir` 可用 `tidebar.bridge_launcher.app_exe(app_index)` 经 `tidebar.shortcuts.dir_of(...)` 得到（未知传 `""`）。
- 若 S3 尚未合入 `src/shortcuts.blood` / `bridge_power`，先只保留 `ID_UNINSTALL` hook 与本文档接口；合入后按上面 10 行接入即可。
- `QuietUninstallString` 通过 `tidebar.bridge_uninst.quiet_cmd(i)` 可取；默认用 S3 的 `uninstall_string`（即 `plan.target`），静默模式仅作为显式 UI 选项，仍必须二次确认。
- **安全红线**：`win/uninstall.cpp` 只读注册表；`src/uninstall_bridge.blood` 只读缓存；真正执行只发生在用户确认后由 S3 的 `bridge_power.uninstall_run` 完成，本 B6 不新增任何执行入口。

### 右键菜单备注

`win/win_enum.cpp` 属于 Hub，不在本 worker 修改范围。建议在应用右键菜单（或开始面板应用右键）新增「卸载…」项时调用上述 `plan_uninstall`；若菜单原生层需要应用名，可将 `bridge_launcher.Native` 的 `name/exe` 或 `bridge_uninst` 的匹配结果作为输入，保留确认框默认取消。此部分留待 integrator / Hub 接线。

---

## 6. 测试与验证摘要

- `blood check` → `ok: check`（本工作树 + 隔离副本按本契约粘贴全部补丁后各一次）
- `blood test -k start_sections` → `17 picked / 17 passed`
- `blood test -k panel_start` → `28 picked / 28 passed`（含 12 条新 `hit2` / 几何 / id 区间测试；旧 16 条全绿）
- 全量 `blood test` → `511 picked / 511 passed / 0 failed / 0 refused`（基线 482 + B6 新增 29 条）
- `python tools/verify-uninstall.py` → `8/8 checks passed`（probe `count=90`, no empty, no duplicate pairs, sorted, warm refresh 32 ms < 200 ms）
