# CONTRACT — S3e：launcher 扩展正式落地（`win/launch_ext.cpp` + `src/launch_ext_bridge.blood`）+ 中文退格安全修复（`search_keys.safe_drop_cp`）

> 工作树：`C:/Users/18225/orca/workspaces/Tidebar/s3-shortcuts`（分支 `TryWorld2026/s3-shortcuts`，已 `git merge main` 到 `0b09041`；**commit `8fed581cd8c45319949da4b100c686cd7feeb58e`**，未 push/未 merge）
> PRD 行：`X-06`（搜索/启动器键盘交互：`Enter` 族修饰键 + UTF-8 退格安全）
> 本任务交付文件（commit 见 `status/s3e-launch-ext.md`）：
> - `win/launch_ext.cpp`（新，独立 C++20 TU，纯 C ABI `tb_launch_*`，不 include `native.h`）
> - `src/launch_ext_bridge.blood`（新，`namespace tidebar.bridge_launch_ext`，`extern service Native`）
> - `tools/probe_launch_ext.py`（新，安全链接/失败分支探针）
> - `src/search_keys.blood`（修改：新增 `pub fn safe_drop_cp(s: str) -> str` + 3 条测试；其余不变）
> 共享：本契约、`CONTRACT-X06-SEARCH-KEYS.md` 顶部「⚠️ S3e 更新」、`status/s3e-launch-ext.md`
> 安全：全程未运行 `tidebar.exe`、未 GUI verify、未 taskkill、未模拟输入；探针只传不存在路径/空串/超长串，绝不传真实程序路径、绝不触发 UAC 或弹窗。

## 0. 验证结果

- `python tools/probe_launch_ext.py` → **17/17 checks passed**（`launch_ext_link_ok`；21 次失败安全调用全部返回 0；静态审计：无 `native.h`、无 `MessageBox`、导出恰为 3 个、每个导出的 `existing_path()` 守卫在 `ShellExecute*` 之前）
- 仓库 `blood check` → `ok: check`
- 仓库 `blood test -k search_keys` → `picked=27 executed=27 passed=27 failed=0`（原 24 + `safe_drop_cp` 3 条）
- 仓库外干跑副本 `D:/18225/Temp/s3e-dry/repo`（当前 main + S3d §2.1–§2.4 补丁 + 本契约 §3 全部改动）：`blood check` → `ok: check`；**`blood build -o dist/tidebar.exe` → `ok: built tidebar.main.main -> dist/tidebar.exe`**（03:40，exit 0，1,379,840 字节，只构建未启动 exe；PE 导出表含 `tb_launch_open_as` / `tb_launch_open_new` / `tb_launch_reveal`）——**独立新 TU 与 bridge 在 `package.blood` 现有 libs 下可编译链接**。

## 1. `win/launch_ext.cpp` 导出（纯 C ABI，`extern "C"` + `__declspec(dllexport)`）

与旧 X-06 契约 §2.5 的区别：旧方案把 3 个函数写在 `win/launcher.cpp` 里按 **launcher 索引** 操作 `g_apps`；正式落地改为**独立 TU + UTF-8 路径入参**（`(ptr_addr, byte_len)`），不依赖 `launcher.cpp` 内部状态；main 侧先用 `bridge_launcher.app_exe(lidx)` / `app_path(lidx)` 取路径再调用本桥。

| 导出 | 签名 | 语义 / 返回值 |
|---|---|---|
| `tb_launch_open_as` | `int32_t tb_launch_open_as(uint64_t ptr_addr, uint64_t len)` | UTF-8 路径 → trim 空白 + 去一对引号 → **`GetFileAttributesW` 必须存在且非目录** → `ShellExecuteExW`（`lpVerb=L"runas"`，`fMask=SEE_MASK_FLAG_NO_UI`）；`1`=已接受/启动，`0`=路径缺失/目录/取消 UAC/失败。**缺失路径绝不调 ShellExecute，不会弹错误框或 UAC**。 |
| `tb_launch_open_new` | `int32_t tb_launch_open_new(uint64_t ptr_addr, uint64_t len)` | 同上路径校验（存在即可）→ `ShellExecuteW(NULL, L"open", path, ...)`；`>32 → 1`，否则 `0`。 |
| `tb_launch_reveal` | `int32_t tb_launch_reveal(uint64_t ptr_addr, uint64_t len)` | 同上路径校验 → `ShellExecuteW(NULL, L"open", L"explorer.exe", L"/select,\"<path>\"", ...)`；`>32 → 1`，否则 `0`。 |

共同约束（已实现并被探针静态/动态验证）：
- 空指针 / `len==0` / `len>4096` / trim 后为空 / 宽字符 >1024 → 直接 `0`（无任何 shell 调用）。
- 每个导出内部 **`existing_path()`（`GetFileAttributesW`）调用一定在 `ShellExecute*` 之前**；`open_as` 额外拒绝目录。
- 无 `MessageBox`、无 UI 错误对话框；不等待进程、不写文件、不在加载期执行任何东西；全导出 `try/catch(...)`。
- `package.blood` 现有 `libs` 已含 `shell32` / `user32` / `ole32`，**无需新增 libs**。

## 2. `src/launch_ext_bridge.blood`（`namespace tidebar.bridge_launch_ext`）

```blood
extern service Native {
    fn open_as(ptr_addr: u64, byte_len: u64) -> i32 = "tb_launch_open_as";
    fn open_new(ptr_addr: u64, byte_len: u64) -> i32 = "tb_launch_open_new";
    fn reveal(ptr_addr: u64, byte_len: u64) -> i32 = "tb_launch_reveal";
}
pub fn open_as(path: str) -> i32 needs { Native, std.mem.Arena }
pub fn open_new(path: str) -> i32 needs { Native, std.mem.Arena }
pub fn reveal(path: str) -> i32 needs { Native, std.mem.Arena }
```
服务名：**`tidebar.bridge_launch_ext.Native`**（必须加进 `main()` 顶层 `provide` 与 `run_app` `needs`）。

## 3. integrator 接线（只需 4 步；不再手抄 C++ 或 bridge 文件）

### 3.1 `package.blood`：`c_sources` 末尾追加 `"win/launch_ext.cpp"`

```blood
                "win/notify_host.cpp", "win/launch_ext.cpp"]
```
（若 Pass 1 已加过别的 TU 如 `"win/power.cpp"` 等，直接在列表末尾追加 `"win/launch_ext.cpp"`，保持已有项不动。）

### 3.2 `src/main.blood` `main()`：**合并**加入新 service（勿覆盖 Pass 1 已加的 `bridge_na` / `bridge_clip_paste` / `bridge_power` / `bridge_uninst` 等）

在 `provide` 链最内层（`return run_app()` 外面）再加一层 `provide { tidebar.bridge_launch_ext.Native }`；如果 Pass 1 已在同一层加了 `provide { tidebar.bridge_power.Native }`，则在其内层再嵌套：
```blood
provide { tidebar.bridge_notify.Native } {
    provide { tidebar.bridge_power.Native } {          // 例：Pass 1 已有（如未加则省略此行）
        provide { tidebar.bridge_launch_ext.Native } {
            return run_app()
        }
    }
}
```
（`provide` 链只是逐层绑定，顺序无依赖；务必只做嵌套追加，不要替换/删除其它 worker 的 `provide` 行。）

### 3.3 `src/main.blood` `run_app()` `needs` 末尾追加 `, tidebar.bridge_launch_ext.Native`

```blood
priv fn run_app() -> u8 needs { ..., tidebar.bridge_notify.Native, tidebar.bridge_launch_ext.Native } {
```

### 3.4 `src/main.blood` Enter 族分支（替换 X-06 契约 §2.3 里的 `SK_RUN || SK_RUN_ADMIN || SK_RUN_NEW_INSTANCE || SK_OPEN_LOCATION` 分支；旧 §2.5(a)(b) 的 launcher.cpp / launcher_bridge.blood 索引版**作废，不要应用**）

```blood
                        } else if sk_act == tidebar.search_keys.SK_RUN || sk_act == tidebar.search_keys.SK_RUN_ADMIN
                            || sk_act == tidebar.search_keys.SK_RUN_NEW_INSTANCE || sk_act == tidebar.search_keys.SK_OPEN_LOCATION {
                            if sm_total > 0 {
                                if sk_act == tidebar.search_keys.SK_RUN {
                                    sm_activate(sm_sel, sm_res, sm_rank, sm_nspec)
                                } else {
                                    let ri_sel = sm_sel - sm_nspec
                                    let lidx = if ri_sel >= 0 && ri_sel.to_u64() < sm_rank.len() { sm_rank[ri_sel.to_u64()] } else { -1 }
                                    // X-06 (S3e): resolve the launcher entry to a real path; win/launch_ext.cpp
                                    // validates existence before ShellExecute (missing -> 0, no dialog/UAC).
                                    let exe_path = if lidx >= 0 { tidebar.bridge_launcher.app_exe(lidx) } else { "".clone() }
                                    let lnk_path = if lidx >= 0 { tidebar.bridge_launcher.app_path(lidx) } else { "".clone() }
                                    let target = if std.text.len(exe_path) > 0 { exe_path } else { lnk_path }
                                    let done = if std.text.len(target) == 0 {
                                        false
                                    } else if sk_act == tidebar.search_keys.SK_RUN_ADMIN {
                                        tidebar.bridge_launch_ext.open_as(target) != 0
                                    } else if sk_act == tidebar.search_keys.SK_RUN_NEW_INSTANCE {
                                        tidebar.bridge_launch_ext.open_new(target) != 0
                                    } else {
                                        tidebar.bridge_launch_ext.reveal(target) != 0
                                    }
                                    if !done {
                                        // SK_FALLBACK_RUN (== SK_RUN): safe normal open.
                                        sm_activate(sm_sel, sm_res, sm_rank, sm_nspec)
                                    }
                                }
                                sm_close = true
                            }
                        }
```
- 成功：`open_as` UAC 接受 / `open_new` 启动新进程 / `reveal` 打开资源管理器定位；失败（含特殊行 `lidx<0`、无路径、UAC 取消、UWP 无 exe 被 open_as 拒绝）→ **`SK_FALLBACK_RUN` 普通打开**（`sm_activate`），不静默失败、不重复弹窗。
- 若 S3 契约 §3.3 已应用：`sm_activate` 调用改为 7 参版 `sm_activate(sm_sel, sm_res, sm_rank, sm_nspec, mut tm, mut pm, mono_ms)` 并把 `sm_close` 由返回值决定。
- `run_app` 现有 `needs` 已含 `tidebar.bridge_launcher.Native` 与 `std.mem.Arena`（`app_exe`/`app_path` 包装可用），无需额外项。

### 3.5 中文/Emoji 退格安全修复：把所有 `tidebar.panel_start.drop_last_cp(...)` 调用替换为 `tidebar.search_keys.safe_drop_cp(...)`

`drop_last_cp_local` 在 `src/search_keys.blood` 里**已经是 `pub`**；S3e 另加同义 `pub fn safe_drop_cp(s: str) -> str`（经 `drop_last_cp_local`）作为对外修复入口，并补 3 条测试（ASCII / 中文 / Emoji）。

当前 main（`0b09041`）全部外部调用点（`grep -n "drop_last_cp" src/*.blood`）：

| 位置 | 现状代码 | 替换为 |
|---|---|---|
| `src/main.blood:2375`（开始面板退格） | `sm_query = tidebar.panel_start.drop_last_cp(sm_query)` | `sm_query = tidebar.search_keys.safe_drop_cp(sm_query)`（若 S3d §2.3 新键盘块已应用，其 `SK_BACKSPACE` 分支已直接用 `safe_drop_cp`） |
| `src/main.blood:2473`（剪贴板面板退格） | `cl_query = tidebar.panel_start.drop_last_cp(cl_query)` | `cl_query = tidebar.search_keys.safe_drop_cp(cl_query)` |
| `src/panel_start.blood:368` | 定义处（内部实现含 trap 隐患，本任务不改该文件） | 无需改；外部不再调用后该 trap 路径不再被触发 |

剪贴板面板精确替换：
```blood
                            if std.text.len(cl_query) > 0 {
                                cl_query = tidebar.search_keys.safe_drop_cp(cl_query)
                                cl_sel = 0
                                cl_scroll = 0
                                repaint = true
                            }
```
（说明：`panel_start.drop_last_cp` 对 ≥2 个 CJK 字符的输入会经 `std.text.push_byte` 推送非 ASCII 字节而触发 `requires_violation` trap；`safe_drop_cp` 经 `std.text.from_utf8_lossy` 返回合法 UTF-8，空串安全。）

## 4. `tools/probe_launch_ext.py`（安全自检，17/17）

- 静态：`win/launch_ext.cpp` 不含 `native.h` / `MessageBox`；导出恰为 3 个 `tb_launch_*`；每个导出的 `existing_path(` 在 `ShellExecute*` 之前；`GetFileAttributesW` + `SEE_MASK_FLAG_NO_UI` 存在；`launch_ext_bridge.blood` 符号一一对应且 namespace/service 正确；探针只含伪造缺失路径。
- 编译：`clang++ -std=c++20 -O2 -DNDEBUG -DWIN32_LEAN_AND_MEAN probe_main.cpp win/launch_ext.cpp -lshell32 -lole32 -luser32`。
- 运行 `--selftest`（timeout 30s，无弹窗/无 UAC）：对 3 个导出各测试 7 种失败安全输入（`Z:\__no_such_dir__\nope_missing_9999.exe`、`C:\__tidebar_no_such__\x.exe`、带引号的缺失路径、空串、空白、4200 字节超长串、NULL/0,0）→ 21 次调用全部返回 0，打印 `launch_ext_link_ok`，exit 0。
- **绝不传真实存在的程序路径**（不触发 UAC/打开任何程序/文件夹）。

## 5. `src/search_keys.blood` 变更

- 新增 `pub fn safe_drop_cp(s: str) -> str { drop_last_cp_local(s) }`（紧随 `drop_last_cp_local`）。
- 新增 3 条测试：`safe_drop_cp deletes ascii tail one char at a time`、`...deletes one chinese code point without trapping`、`...deletes one emoji code point and keeps ascii prefix`（与 `drop_last_cp_local` 结果一致）。
- 其余 API/常量/测试（24 条）完全不变；现共 27 条全绿。

## 6. 干跑验证（`D:/18225/Temp/s3e-dry/repo`）

在隔离副本（当前 main + S3d §2.1–§2.4 + 本契约 §3.1–§3.5 + 新 `win/launch_ext.cpp`/`src/launch_ext_bridge.blood`）：
- `blood check` → `ok: check`
- `blood build -o dist/tidebar.exe` → **`ok: built tidebar.main.main -> dist/tidebar.exe`**（03:40，exit 0，1,379,840 字节；只构建未启动；PE 导出表含 `tb_launch_open_as` / `tb_launch_open_new` / `tb_launch_reveal`）
