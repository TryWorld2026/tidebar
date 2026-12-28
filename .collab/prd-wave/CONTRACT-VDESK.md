# CONTRACT — PRD D-01/X-07 剩余「虚拟桌面过滤」：`win/vdesk.cpp` + `vdesk_filter` 策略模型

> 工作树：`C:/Users/18225/orca/workspaces/Tidebar/s3-shortcuts`（分支 `TryWorld2026/s3-shortcuts`，已 `git merge main` 到 `8772b33`；**commit `6f68f15ad05a2fbb872d3dc3f364129debbd845c`**，仅 4 个新文件，未 push/未 merge）
> 本任务全部**新建**文件（未改任何现有文件）：
> - `win/vdesk.cpp`（独立 C++20 TU，纯 C ABI `tb_vd_*`，只读查询 `IVirtualDesktopManager`）
> - `src/vdesk_bridge.blood`（`namespace tidebar.bridge_vdesk`，`extern service Native`）
> - `src/vdesk_filter.blood`（`namespace tidebar.vdesk_filter`，纯过滤/策略模型，18 条测试）
> - `tools/verify-vdesk.py`（独立只读探针）
> 共享：本契约、`status/s3f-vdesk.md`
> 安全：全程未运行 `tidebar.exe`、未 GUI verify、未 taskkill、未模拟输入；**绝不创建/切换/移动虚拟桌面**（探针只读查询 + 自建隐藏窗口，不改前台窗口）。

## 0. 验证结果

- `python tools/verify-vdesk.py` → **16/16 checks passed**：静态审计（无 `native.h`、无 STL 容器、导出恰为 2 个、只用 `IsWindowOnCurrentVirtualDesktop`、无 `MoveWindowToDesktop`/`SwitchDesktop`/`CreateDesktop`）；独立 exe 构建链接 `-lole32 -luser32`；PE 导入表**无 `VCRUNTIME140`/`MSVCP140`**；运行 `--selftest`：`available=1`、自建隐藏窗口 `is_on_current=1`、`hwnd=0`/非法 HWND 返回 `-1`、**`GetForegroundWindow` 查询前后不变**、输出 `vdesk_probe_ok`。
- 仓库 `blood check` → `ok: check`
- 仓库 `blood test -k vdesk` → **18/18 全绿**（`picked=18 executed=18 passed=18 failed=0`）
- 仓库外干跑副本 `D:/18225/Temp/s3f-dry/repo`（当前 main + 本契约 §4 全套补丁）：`blood check` → `ok: check`
- 干跑 `blood build`：**按协调者 CPU 静默纪律（Pass 1 m0_gate 窗口）未发起**；`win/vdesk.cpp` 的编译/链接/CRT 导入已由 `verify-vdesk.py` 独立 exe 完整验证（与 `win/wallpaper.cpp` 同款 `_WIN32_WINNT` 头守卫）。

## 1. `win/vdesk.cpp`（独立 TU，纯 C ABI）

| 导出 | 签名 | 语义 / 返回值 |
|---|---|---|
| `tb_vd_available` | `int32_t tb_vd_available(void)` | 只读：`1` = `IVirtualDesktopManager` 已创建缓存，`0` = 老系统/COM 失败（优雅回退）。 |
| `tb_vd_is_on_current` | `int32_t tb_vd_is_on_current(uint64_t hwnd_addr)` | 只读查询 `IsWindowOnCurrentVirtualDesktop`：`1` = 当前虚拟桌面；`0` = **确定**在别的虚拟桌面；`-1` = 未知（接口不可用 / `hwnd=0` / 非窗口 / HRESULT 失败）。全程 `try/catch` 不跨 C 边界抛异常。 |

实现要点：
- `#define _WIN32_WINNT 0x0A00` / `#define NTDDI_VERSION 0x0A000000`（mingw `shobjidl.h` 的 WINTHRESHOLD 守卫；与 `win/wallpaper.cpp` 同款），`#include <windows.h>` `<shobjidl.h>` `<objbase.h>` `<cstddef>` `<cstdint>`（无 `<vector>`/`<string>`/`<iostream>`）。
- 首次调用 `CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED)`（接受 `S_OK/S_FALSE/RPC_E_CHANGED_MODE`）后 `CoCreateInstance(__uuidof(VirtualDesktopManager), nullptr, CLSCTX_INPROC_SERVER, __uuidof(IVirtualDesktopManager), &p)` 创建一次并进程级缓存；不调 `CoUninitialize`。
- **只读**：仅调用 `IsWindowOnCurrentVirtualDesktop`，不引用 `MoveWindowToDesktop`/`SwitchDesktop`/`CreateDesktop`。
- 链接库：`ole32`（`CoInitializeEx`/`CoCreateInstance`）、`user32`（`IsWindow`）——`package.blood` `libs` 已有，无需新增。

## 2. `src/vdesk_bridge.blood`（`namespace tidebar.bridge_vdesk`）

```blood
extern service Native {
    fn available() -> i32 = "tb_vd_available";
    fn is_on_current(hwnd_addr: u64) -> i32 = "tb_vd_is_on_current";
}
pub fn available() -> i32 needs { Native }
pub fn is_on_current(hwnd_addr: u64) -> i32 needs { Native }
```
服务名：**`tidebar.bridge_vdesk.Native`**（须加入 `main()` 顶层 `provide` 与 `run_app` / `switcher_run` `needs`）。

## 3. `src/vdesk_filter.blood`（纯模型，无 extern）

| 常量 / 函数 | 说明 |
|---|---|
| `VD_ALL = 0`（默认） | 显示所有虚拟桌面窗口（**与现有 Alt+Tab 行为完全一致**，不破坏现有测试） |
| `VD_CURRENT_ONLY = 1` | 仅当前虚拟桌面（隐藏「确定在别的桌面」的窗口） |
| `VD_CURRENT = 1` / `VD_OTHER = 0` / `VD_UNKNOWN = -1` | 与 `tb_vd_is_on_current` 返回状态对应 |
| `clamp_policy(p) -> i32` | 仅 `1` 合法，其余 → `VD_ALL` |
| `should_include(vd_state, policy) -> bool` | `VD_ALL`（或未知 policy）→ **恒 true**（含未知 -1）；`VD_CURRENT_ONLY` → `vd_state != 0`（**1 与 -1 都保留**；只有确定 `0` 才隐藏） |
| `filter_indices(vd_states, policy) -> Vec<i32>` | 保留的原下标（升序、原序） |
| `vdesk_keep_indices(vd_states, policy) -> Vec<i32>` | `filter_indices` 的同义别名（契约/宿主命名） |
| `policy_to_json(p)` / `policy_from_json(s)` | `"0"` / `"1"`；非法输入夹取为 `"0"` / `VD_ALL`（trim 后仅 `"1"` 为当前桌面） |
| `policy_label(p)` | `"所有虚拟桌面"` / `"仅当前虚拟桌面"` |

**安全规则**：`-1`（未知）在 `VD_CURRENT_ONLY` 下仍保留显示——COM 失败/老系统不会让用户窗口从 Alt+Tab 消失；只有明确返回 `0` 才过滤。

**与文本过滤组合顺序**（不改 `switcher.filter_indices`）：
1. `kept = vdesk_keep_indices(vd_states, policy)` —— 保留的**原始下标**（原序）。
2. 再对每个 `oi ∈ kept` 用 `tidebar.switcher.matches(titles[oi], query)` 过滤，输出仍为**原始下标**列表。
宿主里 `filtered` 的每个元素始终是原始 `0..n-1` 下标，`titles[entry]` 与 `bridge_sw.Native.hwnd(entry)` 完全对齐，不移动/复制 `Vec<str>`。

测试 18 条：常量与默认、`VD_ALL` 全保留含 -1、`CURRENT_ONLY` 隐藏 0 保留 1/-1、空列表、单窗口、原序与下标、全他桌面→空、全当前→全保留、非法 policy 当 `VD_ALL`、异常 state 值保留、JSON 往返/非法回退/夹取、别名一致、混合运行序列与删窗后重算、state×policy 安全表、全未知保留等。

## 4. integrator 接线（当前 main `8772b33` 锚点；已干跑 `blood check` 通过）

### 4.1 `package.blood`：`c_sources` 末尾追加 `"win/vdesk.cpp"`

```blood
                "win/notify_host.cpp", "win/vdesk.cpp"]
```
（若 Pass 1 已加 `"win/power.cpp"` / `"win/launch_ext.cpp"` 等，并入同一列表末尾，不动已有项。`libs` 已有 `ole32`/`user32`，**无需新增**。）

### 4.2 `src/main.blood`：`provide` 与 `needs`

- **`main()` provide 链**：在 `provide { tidebar.bridge_notify.Native } { ... }` 内层**嵌套合并**加入（勿覆盖/删除 Pass 1 已加的 `bridge_na` / `bridge_clip_paste` / `bridge_power` / `bridge_launch_ext` / `bridge_uninst` 等）：
```blood
provide { tidebar.bridge_notify.Native } {
    // …Pass 1 的其它 provide 保留…
    provide { tidebar.bridge_vdesk.Native } {
        return run_app()
    }
}
```
- **`run_app()` `needs`** 末尾追加 `, tidebar.bridge_vdesk.Native`。
- **`switcher_run` `needs`** 末尾追加 `, tidebar.bridge_vdesk.Native`（原 `{ tidebar.bridge.Win, tidebar.bridge_sw.Native, tidebar.bridge_keys.Native, std.mem.Arena }`）。
- **`switcher_run` 参数表末尾追加 `, vd_policy: i32`**（其 `p` 参数行保持原样，仅在 `sel_zeta: f32` 后追加）。

### 4.3 菜单开关 `cmd = 501`（按 `MENU-IDS.md` 500+ 区段，请 lead 在表末登记：`501 = Alt+Tab 仅显示当前虚拟桌面窗口（S3f）`）

**`win/comp_host.cpp`**：

(a) 在 `int g_task_mode = 0;` 之后加：
```cpp
// X-07/S3f: Alt+Tab virtual desktop filter (0 = all desktops default, 1 = current only).
// Checkmark state for cmd 501 in the 安全与任务栏 submenu; toggled when 501 is chosen.
int g_vd_only = 0;
```

(b) 在「安全与任务栏」子菜单 `AppendMenuW(mtb, MF_STRING, 302, L"立即恢复系统任务栏");` 之后、`AppendMenuW(m, MF_POPUP | ... mtb, L"安全与任务栏");` 之前加：
```cpp
        AppendMenuW(mtb, MF_STRING | (g_vd_only ? MF_CHECKED : MF_UNCHECKED), 501, L"Alt+Tab 仅显示当前虚拟桌面窗口");
```

(c) 在 `TrackPopupMenuEx(...)` 返回赋值之后、`if (owner) PostMessageW(...)` 之前加：
```cpp
    if (cmd == 501) g_vd_only = g_vd_only ? 0 : 1;
```
（不进「面板与工具」子菜单，不影响 `verify-panels` / `verify-startmenu` 数量断言；`cmd` 501 在 `main.blood` 由 `ev.kind == 7` 的 `Win.menu(0,0)` 分支处理。）

**`src/main.blood` `cmd` 处理**（在 `} else if cmd == 160 {` 之前插入）：
```blood
                    } else if cmd == 501 {
                        // X-07/S3f: Alt+Tab only current virtual desktop (menu checkmark in comp_host).
                        vd_policy = tidebar.vdesk_filter.clamp_policy(1 - vd_policy)
                        repaint = true
                    } else if cmd == 160 {
```
并在 `run_app` 状态区（`let sm_scroll: i32 = 0` 之后或任意 run_app 顶部状态处）加：
```blood
    // X-07/S3f: Alt+Tab virtual desktop filter (0 所有虚拟桌面 default, 1 仅当前).
    let vd_policy: i32 = tidebar.vdesk_filter.VD_ALL
```
默认 `VD_ALL`（不持久化，每次启动为全部桌面 = 现有行为；若需持久化后续可写 settings 字段 `alt_tab_current_desktop`）。

### 4.4 `src/main.blood`：Alt+Tab 过滤接入

**(a) 在 `// Modal Alt+Tab loop: ...` 注释之前加入两个 helper**（`switcher_run` 上方）：
```blood
// X-07/S3f: desktop-kept ORIGINAL window indices for the Alt+Tab switcher.
// VD_ALL (default) never calls COM and returns every index 0..n-1 (identical to before);
// VD_CURRENT_ONLY queries each window's HWND via tidebar.bridge_vdesk and keeps current (1)
// and unknown (-1) windows, hiding only windows definitely on another desktop (0).
priv fn sw_vdesk_kept(n: i32, vd_policy: i32) -> Vec<i32>
    needs { tidebar.bridge_sw.Native, tidebar.bridge_vdesk.Native } {
    let states: Vec<i32> = Vec.new()
    let i: i32 = 0
    while i < n {
        let st: i32 = tidebar.vdesk_filter.VD_UNKNOWN
        if vd_policy == tidebar.vdesk_filter.VD_CURRENT_ONLY {
            st = tidebar.bridge_vdesk.is_on_current(tidebar.bridge_sw.Native.hwnd(i))
        }
        states.push(st)
        i += 1
    }
    tidebar.vdesk_filter.vdesk_keep_indices(states, vd_policy)
}

// X-07/S3f: combine desktop-kept original indices with the text filter; every returned
// index is still an original 0..n-1 index into titles/hwnd (original order preserved).
priv fn sw_filter(titles: Vec<str>, query: str, vd_kept: Vec<i32>) -> Vec<i32> {
    let out: Vec<i32> = Vec.new()
    let i: u64 = 0
    while i < vd_kept.len() {
        let oi = vd_kept[i]
        if oi >= 0 && oi.to_u64() < titles.len() && tidebar.switcher.matches(titles[oi.to_u64()], query) {
            out.push(oi)
        }
        i += 1
    }
    out
}
```

**(b) `switcher_run` 初始化（原 `let titles = sw_read_titles(n)` / `let query = ""` / `let filtered = ...` 三行）替换为**：
```blood
    let titles = sw_read_titles(n)
    let query = ""
    let vd_kept = sw_vdesk_kept(n, vd_policy)
    let filtered = sw_filter(titles, query, vd_kept)
```

**(c) 两处删除窗口分支（`titles = sw_read_titles(nn)`）**：紧随其后加 `vd_kept = sw_vdesk_kept(nn, vd_policy)`，并把该分支内的 `filtered = tidebar.switcher.filter_indices(titles, query)` 换成 `filtered = sw_filter(titles, query, vd_kept)`：
```blood
                            titles = sw_read_titles(nn)
                            vd_kept = sw_vdesk_kept(nn, vd_policy)
                            filtered = sw_filter(titles, query, vd_kept)
```
（鼠标 × 关闭分支同理，缩进 20 空格。）

**(d) 其余 query 变更处（退格 1 处、字符输入 1 处）**：把 `filtered = tidebar.switcher.filter_indices(titles, query)` 替换为 `filtered = sw_filter(titles, query, vd_kept)`（`titles` 未变，`vd_kept` 无需重算；`switcher_run` 其余逻辑、`draw_switcher`、`commit`/`cancel` 全部不变）。

**(e) 调用处**（`AltTab` 热键分支，约 1630 行）：`switcher_run(swp, reduced, sw_p, sw_z)` → `switcher_run(swp, reduced, sw_p, sw_z, vd_policy)`。

行为核对：
- `VD_ALL`（默认）：`sw_vdesk_kept` 不调 COM、返回 `[0..n-1]`；`sw_filter(titles, query, kept)` 按原序保留所有 `matches(titles[oi], query)` 的下标 = 原 `switcher.filter_indices(titles, query)` 的精确等价（现有 switcher 行为/测试零变化）。
- `VD_CURRENT_ONLY`：只在 `sw_vdesk_kept` 阶段丢弃 `state == 0` 的窗口；`state == 1` 与 `-1` 保留；若全部窗口在别的桌面 → `filtered` 为空 → 现有空态「没有可切换的窗口」；关闭窗口后 `nn` 变化 → 重新 `sw_vdesk_kept(nn, vd_policy)` 保持索引对齐。
- 新 CLI/测试开关（可选）：如需黑盒脚本切换，可加 `--alt-tab-current=1` 启动参数把 `vd_policy` 初值设为 `VD_CURRENT_ONLY`（契约不强制）。

## 5. 测试清单（18 条 `test "vdesk_filter …"`）

策略常量/默认；`VD_ALL` 含 -1 全保留；`CURRENT_ONLY` 隐藏 0 保留 1/-1；未知状态安全保留；空列表；单窗口；原序与下标；全他桌面→空；全当前→全保留；非法 policy 当 `VD_ALL`；异常 state 保留；JSON 往返；JSON 非法回退；JSON 夹取；别名一致；混合序列 + 删窗重算；state×policy 安全表；全未知保留。
