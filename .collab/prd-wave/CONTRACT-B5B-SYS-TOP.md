# CONTRACT-B5B-SYS-TOP — E-01 剩余：CPU/内存 Top 进程榜 + 磁盘清理入口（系统详情面板）

工作树：`TryWorld2026/b5-tray-plus`（已 merge main @ c69f1f5）；全部**新增文件**，未改任何现有文件。
新增文件：
- `win/procs.cpp`（独立 C++20 TU，纯 C ABI `tb_pt_*`，只读；无 kill/terminate）
- `src/procs_bridge.blood`（`tidebar.bridge_procs.Native` FFI 声明）
- `src/panel_sys.blood`（`tidebar.panel_sys`：系统详情面板 `panel_id = 15` / `cmd = 314`，460×520 DIP，12 条测试）
- `tools/probe_procs.cpp`、`tools/verify-procs.py`（独立只读探针 + 校验，不启动 `tidebar.exe`）
- 本契约 + `status/b5b-sys-top.md`

---

## 1. `win/procs.cpp`（TB 导出，`kernel32` K32* 导出即可，**无需新增 lib**）

| 导出 | 签名 | 语义 |
|---|---|---|
| `tb_pt_refresh` | `int32_t tb_pt_refresh(int32_t by_cpu)` | 重新采样（内部节流 ≥1s）并按 `by_cpu` 排序：`0` = 工作集内存降序，非 0 = CPU% 降序（并列按另一指标再按名称/PID）；返回缓存条数 `0..=32`。节流期内再次调用只重排缓存不重扫（切换排序即时生效）。 |
| `tb_pt_count` | `int32_t tb_pt_count(void)` | 当前缓存条数（`0..=32`）。 |
| `tb_pt_name` | `int32_t tb_pt_name(int32_t i, uint8_t* out, size_t cap)` | 第 i 条进程的 exe 基名 UTF-8；返回完整字节长度（≥0），越界返回 `-1`；写出 `min(len, cap-1)` 字节 + NUL（与 `tb_tray_name` 同约定，建议 512 字节缓冲）。 |
| `tb_pt_mem_mb` | `int32_t tb_pt_mem_mb(int32_t i)` | 工作集内存 MB（≥0）；越界返回 `-1`。 |
| `tb_pt_cpu_pct` | `int32_t tb_pt_cpu_pct(int32_t i)` | 最近采样区间内该进程 CPU 占**系统总容量**的百分比 `0..100` 整数（`proc_delta / sys_delta * 100`）；首次采样 / 新 PID / PID 复用（创建时间不同）给 `0`；越界 `-1`。 |
| `tb_pt_pid` | `int32_t tb_pt_pid(int32_t i)` | 进程 PID；越界 `-1`。 |
| `tb_pt_open_taskmgr` | `int32_t tb_pt_open_taskmgr(void)` | `ShellExecuteW("open", "taskmgr.exe")`；`1` 成功、`0` 失败。仅由 UI 显式点击调用，探针/测试**不调用**。 |
| `tb_pt_open_storage` | `int32_t tb_pt_open_storage(void)` | `ShellExecuteW("open", "ms-settings:storagesense")`；`1` 成功、`0` 失败。诚实跳转 Windows 存储设置（存储感知/临时文件/大文件），Tidebar 不删除任何文件。 |

实现要点：
- 枚举：`K32EnumProcesses`（`<psapi.h>`，`PSAPI_VERSION 2`，链接 kernel32；**无需 psapi.lib**）。
- 过滤：`pid == 0`（System Idle）与 `pid == 4`（System 内核伪进程）跳过；`OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_VM_READ)` 失败回退 `PROCESS_QUERY_LIMITED_INFORMATION`；取不到进程名（`QueryFullProcessImageNameW`）或内存（`K32GetProcessMemoryInfo`）的受保护/提权进程跳过。**绝不请求 `PROCESS_TERMINATE`，没有任何 kill/terminate/suspend 导出**。
- CPU：`GetProcessTimes`（kernel+user）与 `GetSystemTimes`（kernel+user 总时间）两次采样差分；单线程 UI 调用，无锁（与 tray_host/notify_host 相同约定），注释已写明。
- 节流：内部 `kScanThrottleMs = 1000`（最小重扫间隔 1 s，避免每帧重算）；**面板宿主约定按 ~2 s 节流调用 `refresh`**（面板打开时），绝不在 draw 中调用。
- 缓存上限 32 条；面板只绘制前 10 条（`panel_sys.ROWS`），footer 显示完整缓存计数（最多 32）。

`src/procs_bridge.blood`（新）声明全部 8 个 `tb_pt_*`，服务名 `tidebar.bridge_procs.Native`：

```blood
extern service Native {
    fn refresh(by_cpu: i32) -> i32 = "tb_pt_refresh";
    fn count() -> i32 = "tb_pt_count";
    fn name(i: i32, mut out: [u8]) -> i32 = "tb_pt_name";
    fn mem_mb(i: i32) -> i32 = "tb_pt_mem_mb";
    fn cpu_pct(i: i32) -> i32 = "tb_pt_cpu_pct";
    fn pid(i: i32) -> i32 = "tb_pt_pid";
    fn open_taskmgr() -> i32 = "tb_pt_open_taskmgr";
    fn open_storage() -> i32 = "tb_pt_open_storage";
}
```

---

## 2. `src/panel_sys.blood`（纯面板模型，**不依赖任何 bridge service**）

- 尺寸 `W = 460.0`, `H = 520.0`, `PAD = 18.0`, `INNER_W = 424.0`。
- `needs { tidebar.bridge.Win, std.mem.Arena }`（main 已 provide，无需给面板额外能力）。
- 纯签名：
```blood
pub fn draw(px: f32, py: f32, p: tidebar.palette.Palette, tab: i32, by_cpu: i32,
            names: Vec<str>, cpus: Vec<i32>, mems: Vec<i32>, disk_gb_free: i32, hover: i32)
    needs { tidebar.bridge.Win, std.mem.Arena }
pub fn hit(x: f32, y: f32, tab: i32) -> i32
pub fn decode_action(id: i32, by_cpu: i32) -> i32
```
- 元素 id：
  - `10` = 排序切换按钮（显示当前排序 `sort_label(by_cpu)`：`按 CPU` / `按内存`；点击切换）
  - `11` = 任务管理器按钮
  - `20` = 页签「进程榜」（`TAB_PROCS = 0`），`21` = 页签「磁盘与存储」（`TAB_DISK = 1`）
  - `30` = 「打开存储感知 / 磁盘清理」入口（仅磁盘页命中）
  - `210` = 关闭 ×；行/列头/卡片/提示行**不可点击**（只读）
- `decode_action(id, by_cpu)` 返回指令码（宿主直接 switch）：
  `SA_CLOSE = 1`、`SA_SORT_CPU = 2`（当前按内存 → 切到 CPU）、`SA_SORT_MEM = 3`（当前按 CPU → 切到内存）、`SA_OPEN_TASKMGR = 4`、`SA_OPEN_STORAGE = 5`、`SA_TAB_PROCS = 6`、`SA_TAB_DISK = 7`、`SA_NONE = 0`。
  辅助：`toggle_sort(by_cpu)`、`tab_after_action(tab, act)`、`tab_id(tab)`、`visible_rows(n)`、`cpu_text/mem_text/disk_value_text/disk_sub_text/procs_count_text/sort_note/fit_text`。
- 视觉：`card_bg(p)`（dark `with_alpha(text,16)` / light `0x75FFFFFF`）、`track_bg(p)`（dark `text×30` / light `text×20`）、`raised_bg(p)`（选中页签 thumb，dark `text×44`≈`p.tile` / light `0xE0FFFFFF`）、`line_col`、`accent_fill`、Top-3 序号圆标 accent 淡标（`rank_bg/rank_fg`）——遵循 `docs/QUALITY-TOKENS.md`。
- 进程页：列头 `名称 | CPU | 内存 MB`；最多 10 行（`ROW_H=31`, `ROW_PITCH=35`, `LIST_Y=118`，最后一行底 464 < footer 478）：序号圆标（`RANK_CX=34`）、进程名截断（`NAME_X=52, NAME_W=176`, 12pt）、CPU 迷你条（`CPU_BAR_X=236, W=44, H=5`）+ 百分比（`CPU_VAL_X=286`）、内存 `NNN MB`（`MEM_VAL_X=340, W=96`）；空态：圆底 + `—` + 「暂无进程数据」/「稍后重试，或打开任务管理器查看全部进程」；footer：`按 CPU/内存降序 · 约每 2 秒采样` + `${n} 个进程`。
- 磁盘页：`系统盘 · C:` 卡片显示 `disk_value_text(disk_gb_free)`（`≥0` → `${n} GB`，`<0` → `不可用`；无假进度条，`sys_disk_gb()` 只有可用 GB）；入口按钮 id 30（`打开存储感知 / 磁盘清理` / `跳转到 Windows 存储设置` / `›`）；三条只读提示（存储感知 / 临时文件与大文件 / 只读入口不删除任何文件）；footer：`跳转系统设置 · 不自动清理`。

---

## 3. 一次性接线片段（全部已在仓库外临时副本套用并 `blood check` 通过）

### 3.1 `package.blood` — `c_sources` 追加 `"win/procs.cpp"`
当前 `c_sources` 末项为 `"win/notify_host.cpp"]`（若 integrator 已合并其它 TU 则追加在末项之后即可）：
```blood
                "win/notify_host.cpp", "win/procs.cpp"]
```
**无需新增 lib**：`K32EnumProcesses` / `K32GetProcessMemoryInfo` / `GetProcessTimes` / `GetSystemTimes` / `QueryFullProcessImageNameW` 均在 kernel32；`ShellExecuteW` 在 `shell32`（已在 `libs` 列表）；无 `<psapi.lib>`、无 `<advapi32>`、无 `<uuid>` 需求。

### 3.2 `win/comp_host.cpp` — 菜单项（`面板与工具` 子菜单）
在 `AppendMenuW(mpn, MF_STRING, 291, L"通知中心");` 之后追加一行（若 Wave A 的 310..313 已合入，追加在其后）：
```cpp
        AppendMenuW(mpn, MF_STRING, 314, L"系统详情");
```

### 3.3 `src/main.blood` — `main()` provide（嵌套在 notify 之后）
```blood
                                                            provide { tidebar.bridge_notify.Native } {
                                                                provide { tidebar.bridge_procs.Native } {
                                                                    return run_app()
                                                                }
                                                            }
```

### 3.4 `src/main.blood` — `run_app` needs 末尾追加 `tidebar.bridge_procs.Native`
```blood
priv fn run_app() -> u8 needs { tidebar.bridge.Win, std.sys.Env, std.mem.Arena, std.sys.Fs, tidebar.bridge_launcher.Native, tidebar.bridge_keys.Native, tidebar.bridge_clip.Native, tidebar.bridge_sysext.Native, tidebar.bridge_media.Native, tidebar.bridge_img.Native, tidebar.bridge_shot.Native, tidebar.bridge_wp.Native, tidebar.bridge_surv.Native, tidebar.bridge_sw.Native, tidebar.bridge_tray.Native, tidebar.bridge_notify.Native, tidebar.bridge_procs.Native } {
```

### 3.5 `src/main.blood` — 新增快照 helper（放在 `priv fn run_app()` 之前，`clamp_len` / `notify_reload` 附近）
```blood
// B5b/E-01: snapshot the read-only process Top host into the system-details panel vectors.
priv fn procs_snapshot(by_cpu: i32) -> (Vec<str>, Vec<i32>, Vec<i32>)
    needs { tidebar.bridge_procs.Native } {
    let names: Vec<str> = Vec.new()
    let cpus: Vec<i32> = Vec.new()
    let mems: Vec<i32> = Vec.new()
    let n = tidebar.bridge_procs.Native.refresh(by_cpu)
    let i: i32 = 0
    while i < n {
        let nb = std.bytes.Bytes.zeroed(512)
        let bn = tidebar.bridge_procs.Native.name(i, mut nb)
        names.push(std.text.from_utf8_lossy(nb.view_range(0, clamp_len(bn, 512))))
        cpus.push(tidebar.bridge_procs.Native.cpu_pct(i))
        mems.push(tidebar.bridge_procs.Native.mem_mb(i))
        i += 1
    }
    (names, cpus, mems)
}
```

### 3.6 `src/main.blood` — 面板状态（放在 `nt_req_ms` 声明之后）
```blood
    // B5b/E-01 system-details panel state (panel_id = 15): snapshot from the read-only process
    // host; refreshed on open and every ~2 s while the panel stays open (never in draw).
    let ps_tab: i32 = 0
    let ps_by_cpu: i32 = 1
    let ps_names: Vec<str> = Vec.new()
    let ps_cpus: Vec<i32> = Vec.new()
    let ps_mems: Vec<i32> = Vec.new()
    let ps_hover: i32 = -1
    let ps_ms: i32 = 0
```

### 3.7 `src/main.blood` — 菜单 `cmd == 314` 打开（接在 `cmd == 291` 分支的 `} else if cmd == 160 {` 之前；若已有 310..313 分支则放在其后）
```blood
                    } else if cmd == 314 {
                        // B5b/E-01: system details panel (read-only process Top + disk entry).
                        ps_tab = 0
                        ps_by_cpu = 1
                        ps_hover = -1
                        ps_ms = 0
                        let (pn0, pc0, pm0) = procs_snapshot(ps_by_cpu)
                        ps_names = pn0
                        ps_cpus = pc0
                        ps_mems = pm0
                        panel_id = 15
                        panel_w = tidebar.panel_sys.W
                        panel_h = tidebar.panel_sys.H
                        prev_on = false
                        ov_on = false
                        tidebar.bridge.Win.set_key_mode(1)
                        repaint = true
```
（`set_key_mode(1)` 让 Esc 走通用 `ev.kind == 8 && ev.pad == 27 → sm_close` 关闭，与托盘/通知中心一致。）

### 3.8 `src/main.blood` — 面板打开期间 ~2 s 节流刷新（接在 C-04 `if nt_req_pending { ... }` 之后、`// ---- style ----` 之前）
```blood
        // B5b/E-01: refresh the system-details panel snapshot every ~2 s while it is open.
        // win/procs.cpp throttles rescans to >= 1 s; never called from draw.
        if panel_id == 15 {
            ps_ms += dt_ms
            if ps_ms >= 2000 {
                ps_ms = 0
                let (pn1, pc1, pm1) = procs_snapshot(ps_by_cpu)
                ps_names = pn1
                ps_cpus = pc1
                ps_mems = pm1
                repaint = true
            }
        }
```

### 3.9 `src/main.blood` — `panel_id == 15` 事件分支（插在 `panel_id == 11` 分支结束、`} else if panel_id == 5 {` 之前）
```blood
                } else if panel_id == 15 {
                    // B5b/E-01 system details: hover feedback + tab/sort/launcher clicks.
                    if ev.kind == 3 {
                        let hov = if in_panel { tidebar.panel_sys.hit(ev.x - pf_ev.rect.x, ev.y - pf_ev.rect.y, ps_tab) } else { -1 }
                        if hov != ps_hover {
                            ps_hover = hov
                            repaint = true
                        }
                    } else if ev.kind == 1 && in_panel {
                        let sid = tidebar.panel_sys.hit(ev.x - pf_ev.rect.x, ev.y - pf_ev.rect.y, ps_tab)
                        let act = tidebar.panel_sys.decode_action(sid, ps_by_cpu)
                        if act == tidebar.panel_sys.SA_CLOSE {
                            sm_close = true
                        } else if act == tidebar.panel_sys.SA_TAB_PROCS || act == tidebar.panel_sys.SA_TAB_DISK {
                            ps_tab = tidebar.panel_sys.tab_after_action(ps_tab, act)
                            ps_hover = -1
                            repaint = true
                        } else if act == tidebar.panel_sys.SA_SORT_CPU || act == tidebar.panel_sys.SA_SORT_MEM {
                            ps_by_cpu = if act == tidebar.panel_sys.SA_SORT_CPU { 1 } else { 0 }
                            ps_ms = 0
                            let (pn2, pc2, pm2) = procs_snapshot(ps_by_cpu)
                            ps_names = pn2
                            ps_cpus = pc2
                            ps_mems = pm2
                            repaint = true
                        } else if act == tidebar.panel_sys.SA_OPEN_TASKMGR {
                            let _ = tidebar.bridge_procs.Native.open_taskmgr()
                            repaint = true
                        } else if act == tidebar.panel_sys.SA_OPEN_STORAGE {
                            let _ = tidebar.bridge_procs.Native.open_storage()
                            repaint = true
                        }
                    }
```
（Esc 与点击面板外由通用逻辑关闭：`ev.kind == 8 && ev.pad == 27`、`ev.kind == 2/1 && !in_panel` → `sm_close`。）

### 3.10 `src/main.blood` — `pan_vis == 15` 绘制分支（插在 `pan_vis == 11` 分支之后、`pan_vis == 5` 之前）
```blood
                } else if pan_vis == 15 {
                    tidebar.panel_sys.draw(pf_vis.rect.x, pf_vis.rect.y, p, ps_tab, ps_by_cpu,
                        ps_names, ps_cpus, ps_mems, tidebar.bridge.Win.sys_disk_gb(), ps_hover)
```
（`draw_frame` 的 panel rim 与 surface 11 对任意 `pan_vis != 0` 通用，无需改 `draw_frame`/`layout`。）

### 3.11 测试同步（若不改会因菜单项数量变化失败）
- `tools/verify-panels.py`
  - `ITEMS` 末尾追加 `"系统详情"`：
    ```python
    ITEMS = ["开始菜单", "快捷设置", "剪贴板历史", "计时器 / 番茄钟", "设置", "截图", "媒体控制", "主页 / 待办与便签", "AI 用量", "系统托盘", "通知中心", "系统详情"]
    ```
  - `PANELS` 末尾追加：
    ```python
        ("系统详情", "sys", 460.0, 520.0),
    ```
  - 断言文案 `面板与工具 submenu lists eleven tools` → `panel lists twelve tools`（改 `check("面板与工具 submenu lists twelve tools", ...)`）；docstring 的 eleven 可同步改 twelve。
  - 新增面板默认 `BRIGHT_MIN=1500` 足够（卡片+10 行文字+副本页）。面板打开时 `cmd 314` 会同步做一次冷 `refresh()`（枚举 ~200 进程约 20–60 ms），远小于 `OPEN_TIMEOUT` 默认 2.5 s；`close_panel(520.0)` 走 Esc（`set_key_mode(1)`）→ 关闭。
- `tools/verify-startmenu.py`
  - `PANEL_ITEMS` 末尾追加 `"系统详情"`；
  - 断言文案 `panel submenu lists eleven tools in order` → `panel submenu lists twelve tools in order`。
- 无其它列表同步点（`verify-panel-motion.py` / `verify-wave2-panels.py` 不校验菜单项清单）。

---

## 4. 已知限制（如实标注）
- CPU% 是**整机总容量**占比（`proc_delta / sys_delta * 100`，Task Manager 口径，多核不会被放大到 100%×核数）；首次采样、新出现 PID、PID 复用（创建时间不同）显示 0%；采样间隔受内部 ≥1 s 节流与宿主 ~2 s 轮询影响。
- `pid 0`（System Idle）与 `pid 4`（System）跳过；提权/受保护进程在本用户下取不到名称或内存，直接跳过（不显示假数据）。
- 进程榜只读：没有结束进程/调整优先级/挂起功能；「任务管理器」仅 `ShellExecuteW("taskmgr.exe")`。
- 磁盘页只显示 `Win.sys_disk_gb()` 的 C: 可用 GB（5 s 缓存），没有总量因此**不画使用率进度条**（不造假数据）；清理入口诚实跳转 `ms-settings:storagesense`，Tidebar 不删除文件。
- `tb_pt_open_taskmgr` / `tb_pt_open_storage` 只在用户点击按钮时由宿主调用；`verify-procs.py` 与探针**从不调用**（静态检查断言探针源码不引用这两个导出）。

---

## 5. 验证结果（本工作树）
- `blood check` → `ok: check`（本工作树，仅新增文件）
- `blood test -k panel_sys` → `12/12`；全量 `blood test` → `604/604`
- `python tools/verify-procs.py` → **`RESULT: PASS (21/21 checks passed)`**（编译 `probe_procs.cpp + win/procs.cpp -luser32 -lshell32`，本机两次采样：内存/CPU 排序、CPU 非零进程、缓存重排保留 CPU、边界与静态只读审计均通过；日志 `docs/verify/m2/verify-procs.log`，`.gitignore` 已忽略 `*.log`）
- 仓库外临时副本（`D:/18225/Temp/b5b-int`，全量复制 + 应用 §3.1–3.11 全部补丁）：
  - `blood check` → `ok: check`（证明所有接线片段与 `panel_sys` / `bridge_procs` / `package.blood` 一致）
  - `blood build -o D:/18225/Temp/b5b_int_build.exe` → `ok: built tidebar.main.main`（1.3 MB；仅编译链接、**未运行 GUI**；验证 `win/procs.cpp` 在 Blood 工具链下全量链接通过，无缺符号）
- `py_compile tools/verify-procs.py` 通过；探针独立 exe 编译参数 `clang++ -std=c++20 -O2 -DNDEBUG -DWIN32_LEAN_AND_MEAN tools/probe_procs.cpp win/procs.cpp -luser32 -lshell32` 已实测通过。

### 待 lead 合并后在安静桌面执行
```
python tools/verify-procs.py          # 只读探针，~2 s，不弹窗、不动鼠标
python tools/verify-panels.py         # 需 dist/tidebar.exe；菜单 12 项 + 系统详情面板截图 panel-sys.png
python tools/verify-startmenu.py      # 菜单 12 项
```
若 `verify-panels.py` 中系统详情面板尺寸/内容有出入，优先核对 `cmd 314` 的 `panel_w/h = panel_sys.W/H` 与 `pan_vis == 15` 绘制分支是否套用；`panel-sys.png` 应看到「系统详情」标题、排序/任务管理器按钮、两页签与 Top 进程行。
