# CONTRACT-UPDATE-AUX — S1c 自更新原生安全原语（SHA-256 / 原子换名 / `.old` 回滚 / 健康判定）与纯更新状态机

基线：`main` @ `d3f1221`（工作树 `C:/Users/18225/orca/workspaces/Tidebar/s1-home-data` 已 `git merge main` 对齐；分支 `TryWorld2026/s1-home-data`），commit **`15dd07f`**。**只新增 4 个自有文件，未改任何现有文件**（`main.blood` / `package.blood` / `win/comp_host.cpp` / `tools/package_release.py` 均未动）：

| 文件 | 状态 | 说明 |
|---|---|---|
| `win/update_aux.cpp` | 新增（436 行） | 独立 C++20 TU，纯 `kernel32`（无 `bcrypt.lib`、无 COM、无资源、不 include `native.h`）：手写 FIPS 180-2 SHA-256 + `<exe>.new/.old/.bad` 原子换名/回滚/提交/独立启动，7 个 `tb_up_*` C ABI 导出，全部 `try/catch(...)` 兜底 |
| `src/update_aux_bridge.blood` | 新增（55 行） | `namespace tidebar.bridge_upd`，`extern service Native`：7 个 FFI 声明 + ABI/命名/返回约定注释 |
| `src/update_flow.blood` | 新增（684 行，**20 条测试**） | `namespace tidebar.update_flow`：纯更新状态机（检查→下载→待校验→交接→观察心跳→提交/回滚）+ 防并发/同意门控 + 30 s 观察窗 + 6 h 检查间隔 + 版本比较 + `--version`/健康判定 helper；**零 bridge、零 IO** |
| `tools/verify-update-aux.py` | 新增（487 行） | 独立探针：在 `tempfile.mkdtemp()` 的假文件上实测全部原语（probe main 生成在临时目录，不落仓库）；绝不触碰/启动 `dist/tidebar.exe` |

## 0. 验证结果（无 GUI、未运行 `tidebar.exe`、未触碰 `dist/`；仅临时目录假文件）

工作树 `15dd07f`：

- `blood check` → `ok: check`
- `blood test -k update_flow` → **`passed=20 failed=0`**（19 条状态机/版本/观察/门控/仿真流 + 1 条 `version_line`/健康心跳 helper）
- `python tools/verify-update-aux.py` → **`RESULT: PASS (46/46 checks passed)`**（exit 0）：
  - 静态审计：无 `native.h`、无 BCrypt 依赖（纯 C++ SHA-256，FIPS 初始常数 `0x6a09e667`/`0x5be0cd19`）、7 个导出齐全、C ABI `catch (...)` ≥7、仅 kernel32（无 ShellExecute/WinExec）
  - **NIST 向量逐字节一致（硬编码期望值 + `hashlib.sha256` 双比对）**：
    - `""` → `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`
    - `"abc"` → `ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad`
    - 56 字节 `"abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq"` → `248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1`
  - 200003 字节多分块文件、中文/空格路径 + UTF-8/二进制混合负载：与 `hashlib.sha256` 一致；缺失文件 `-1`；`cap<65` 与 null 参数 `-1`
  - 生命周期：无 `.new` 时 `swap=0` 且原字节不变；`copy_new→stage_ready=1→swap=1`（`app.exe`=NEW、`.old`=OLD）→`rollback=1`（`app.exe`=OLD、`.old/.bad` 消失）；`copy_new→swap→commit=1`（`.old` 删除、`app.exe`=NEW）；重复 commit/rollback 幂等返回 0；过期 `.new`/`.old` 被覆盖/替换
  - 失败原子性：仅 `app.exe` 时 `swap=0` 内容完好；空源/缺失源 `copy_new=0` 且不产生 `.new`
  - 中文 + 空格目录（`中文 目录\应用 程序.exe` / `下载 包.bin`）：hash、`copy→stage→swap→rollback`、`copy→swap→commit` 全通过
  - 路径守卫：`.old`/`.new`/`.old.exe`/`.new.exe` 结尾的 exe 路径被全部文件原语拒绝（均 0）；空/0 地址全部 0
  - `launch_detached` 仅测试安全失败分支：空路径 → 0、不存在路径 → 0（**从未对真实 exe 调用**）
- 编译检查：`clang++ -std=c++20 -O2 -Wall -Wextra -fsyntax-only win/update_aux.cpp` → 无告警；MSVC `cl /std:c++20 /O2 /EHsc /utf-8 /c` → 编译通过（仅 Windows SDK 自身 C5039 提示，与本文件无关）
- 仓库外临时副本（`../chat-scratch/.../tb-upd-patch`，基线 `d3f1221` 的 `src/win/package.blood` 拷贝）：
  - 按 §2 加 `"win/update_aux.cpp"`，按 §3 在 `main()` 加 `provide { tidebar.bridge_upd.Native }`、`run_app` `needs` 加 `tidebar.bridge_upd.Native`，并放入一个调用全部 7 个 `tb_up_*` + `update_flow` 的 scratch-only helper（由 `run_app` 可达地调用；该 helper 不属于交付，仅验证用）
  - `blood check` → **`ok: check`**（bridge 声明、provide、needs、调用签名全部类型正确）
  - `blood build` → **`ok: built tidebar.main.main -> main.exe`**（完整编译 + 链接，证明 `win/update_aux.cpp` 在 blood 工具链下编译且 `tb_up_*` 符号无缺失；**未运行 exe**）
  - 临时副本已清理出工作树。

## 1. `win/update_aux.cpp` ABI（固定，勿改）

**文件布局**（`<exe>` 为安装的 exe 完整路径，如 `C:\...\dist\tidebar.exe`）：

| 路径 | 角色 |
|---|---|
| `<exe>.new` | 已下载的候选（`copy_new` 写入；`swap` 消费；要求非空普通文件） |
| `<exe>.old` | `swap` 创建的旧版备份（PRD X-11 文字中的 `.bak`）；`rollback` 消费；`commit` 删除 |
| `<exe>.bad` | `rollback` 把坏的新 exe 挪到这里后尽力删除（残留无害） |

**导出函数**（`extern "C" __declspec(dllexport)`；路径入参为 `(uint64_t addr, uint64_t len)` UTF-8，内部 `MultiByteToWideChar(CP_UTF8)` 转 UTF-16，支持中文/空格目录；参数/路径守卫失败均安全返回；全部 `try/catch(...)` 不跨 C 边界抛异常）：

| C 符号 | 行为 | 返回 |
|---|---|---|
| `int32_t tb_up_sha256_file(uint64_t path_addr, uint64_t path_len, uint8_t* out_hex, size_t cap)` | 纯 C++ FIPS 180-2 SHA-256，`CreateFileW` + 64 KiB 分块 `ReadFile` 流式计算；写 64 个小写 hex + NUL 到 `out_hex`（要求 `out_hex != NULL && cap >= 65`，失败时 `out_hex[0]=0`） | `64`；文件打不开/参数非法 → `-1` |
| `int32_t tb_up_stage_ready(uint64_t exe_addr, uint64_t exe_len)` | `<exe>.new` 是否是非空普通文件 | `1` / `0` |
| `int32_t tb_up_copy_new(uint64_t src_addr, uint64_t src_len, uint64_t exe_addr, uint64_t exe_len)` | 把 `src`（非空普通文件）复制为 `<exe>.new`；`CopyFileW(src, dst, FALSE)`（**覆盖**过期 `.new`）；拒绝空/缺失/目录源与 `src == <exe>.new` | `1` / `0` |
| `int32_t tb_up_swap(uint64_t exe_addr, uint64_t exe_len)` | ① 先校验 `<exe>` 与 `<exe>.new` 都存在且 `.new` 非空才动文件；② `MoveFileExW(exe → .old, REPLACE_EXISTING \| WRITE_THROUGH)`；③ `MoveFileExW(.new → exe, WRITE_THROUGH)`；③ 失败立即 `MoveFileExW(.old → exe, REPLACE_EXISTING \| WRITE_THROUGH)` 恢复（若 rename 仍失败再 `CopyFileW(.old, exe, FALSE)` 兜底） | `1` 成功；`0` 失败（原 `<exe>` 仍存在且字节未变） |
| `int32_t tb_up_rollback(uint64_t exe_addr, uint64_t exe_len)` | 无 `.old` → 0（不动）；否则把当前 `<exe>` 挪到 `<exe>.bad`（先尽力删旧 `.bad`），再把 `<exe>.old` 改名回 `<exe>`，成功后尽力删 `.bad`；若改名回失败则把 `.bad` 挪回 | `1` 已恢复；`0` 无备份/失败 |
| `int32_t tb_up_commit(uint64_t exe_addr, uint64_t exe_len)` | 删除 `<exe>.old`（失败先清只读属性重试）+ 尽力删残留 `.bad` | `1` 已删除；`0` 无 `.old`/删除失败 |
| `int32_t tb_up_launch_detached(uint64_t exe_addr, uint64_t exe_len)` | `CreateProcessW(exe, "\"exe\"", …, DETACHED_PROCESS \| CREATE_NEW_PROCESS_GROUP, 工作目录=exe 所在目录)`，不等待；关闭 `hThread/hProcess` | `1` 已启动；`0` 失败（空/不存在/CreateProcess 失败） |

**路径守卫**（`valid_exe_path`）：exe 路径必须非空、不以 `\` `/` `.` 结尾、且**不以 `.old` / `.new` / `.old.exe` / `.new.exe` 结尾**（不区分大小写），防止对备份文件再套备份；`len > 32768` 或非法 UTF-8 拒绝。未加 `\\?\` 长路径前缀（普通安装路径足够；如需超长路径后续再加）。

**SHA-256**：纯 C++ FIPS 180-2（`kSha256K[64]` 标准常数、`0x6a09e667…0x5be0cd19` 初始值、增量 `update/final`、大端填充），**不依赖 `bcrypt.lib`**，`package.blood` 无需新增 `libs`。已由 NIST 三组标准向量逐字节比对（§0）。

## 2. `src/update_aux_bridge.blood`（`tidebar.bridge_upd.Native`）

```blood
namespace tidebar.bridge_upd

extern service Native {
    fn sha256_file(path_addr: u64, path_len: u64, mut out: [u8]) -> i32 = "tb_up_sha256_file";
    fn stage_ready(exe_addr: u64, exe_len: u64) -> i32 = "tb_up_stage_ready";
    fn copy_new(src_addr: u64, src_len: u64, exe_addr: u64, exe_len: u64) -> i32 = "tb_up_copy_new";
    fn swap(exe_addr: u64, exe_len: u64) -> i32 = "tb_up_swap";
    fn rollback(exe_addr: u64, exe_len: u64) -> i32 = "tb_up_rollback";
    fn commit(exe_addr: u64, exe_len: u64) -> i32 = "tb_up_commit";
    fn launch_detached(exe_addr: u64, exe_len: u64) -> i32 = "tb_up_launch_detached";
}
```

Blood 调用约定（与 `tidebar.bridge.Win.write_atomic` / `tb_tin_run` 同款）：
- 路径：`let cs = std.ffi.CStr.from_str(path) catch { std.Malformed {} => c"" }` → `cs.as_ptr(), cs.len()`。
- 哈希输出：`let out = std.bytes.Bytes.zeroed(96)` → `sha256_file(cs.as_ptr(), cs.len(), mut out)` → `std.text.from_utf8_lossy(out.view_range(0, 64u64))`。
- `mut out: [u8]` 展开为 `(uint8_t* out_hex, size_t cap)`；`cap >= 65`。
- `launch_detached` 会启动真实进程：只允许对已通过 SHA-256 校验的候选调用；测试里只允许空/不存在路径（验证返回 0）。

## 3. `package.blood` 补丁（S1c 未改 `package.blood`）

`c_sources` 末尾加 `"win/update_aux.cpp"`（与其它 worker 的 C++ 文件一起合入）：

```diff
-                "win/notify_host.cpp"]
+                "win/notify_host.cpp", "win/update_aux.cpp"]
```

**无需新增 `libs`**：本 TU 只用 `kernel32`（`CreateFileW/ReadFile/MoveFileExW/CopyFileW/DeleteFileW/CreateProcessW/GetFileAttributesExW/MultiByteToWideChar` 等，`kernel32` 为默认链接库）；不用 `bcrypt`、`shell32`、`comctl32`。`symbols: ["tb_*"]` 已覆盖 `tb_up_*`。

## 4. `main.blood` 补丁（合并 `provide` 与 `run_app` `needs`）

基线 `d3f1221` 的 `main()` / `run_app` 尚无任何 worker 的 `provide` 合并；本补丁只需加 `tidebar.bridge_upd.Native`（与 S1b 的 `bridge_tin`、S5 的 `bridge_na` 等一起嵌套即可，顺序无关）。

### 4.1 `main()` 完整替换文本（含 `provide { tidebar.bridge_upd.Native }`；与 S1b 合并时把两层 `provide` 都包在 `bridge_notify` 内即可）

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
                                                                provide { tidebar.bridge_upd.Native } {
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

### 4.2 `run_app` needs（约 1182 行）

```diff
-priv fn run_app() -> u8 needs { tidebar.bridge.Win, std.sys.Env, std.mem.Arena, std.sys.Fs, tidebar.bridge_launcher.Native, tidebar.bridge_keys.Native, tidebar.bridge_clip.Native, tidebar.bridge_sysext.Native, tidebar.bridge_media.Native, tidebar.bridge_img.Native, tidebar.bridge_shot.Native, tidebar.bridge_wp.Native, tidebar.bridge_surv.Native, tidebar.bridge_sw.Native, tidebar.bridge_tray.Native, tidebar.bridge_notify.Native } {
+priv fn run_app() -> u8 needs { tidebar.bridge.Win, std.sys.Env, std.mem.Arena, std.sys.Fs, tidebar.bridge_launcher.Native, tidebar.bridge_keys.Native, tidebar.bridge_clip.Native, tidebar.bridge_sysext.Native, tidebar.bridge_media.Native, tidebar.bridge_img.Native, tidebar.bridge_shot.Native, tidebar.bridge_wp.Native, tidebar.bridge_surv.Native, tidebar.bridge_sw.Native, tidebar.bridge_tray.Native, tidebar.bridge_notify.Native, tidebar.bridge_upd.Native } {
```

> 说明：本轮只加 `provide` / `needs` 与模块本身，不接线任何 UI 或后台自动更新；`run_app` 未直接调用 `bridge_upd` 时，多出的 `provide` 不会产生行为变化（已在 scratch 副本用可达调用验证 `blood check` + `blood build`；实际合入后不加调用也可通过，`needs` 仅声明可用 service）。

## 5. `src/update_flow.blood` API（`tidebar.update_flow`，纯模块零 bridge）

### 5.1 常量 / 类型

```blood
pub const ST_IDLE = 0; ST_CHECKING = 1; ST_DOWNLOADING = 2; ST_STAGED = 3
pub const ST_HANDOVER = 4; ST_OBSERVING = 5; ST_FAILED = 6
pub const DEFAULT_INTERVAL_H: i32 = 6          // 每 6 小时检查（联网默认关，仅用户开启后）
pub const DEFAULT_OBSERVE_MS: i64 = 30000      // 新版 30 s 健康观察窗
pub const AUTO_DOWNLOAD_DEFAULT: bool = false   // 默认不自动下载，只提示
pub const SILENT_INSTALL_DEFAULT: bool = false  // 绝不静默安装/重启
pub const MAX_VERSION_PARTS: u64 = 8
pub const OBSERVE_WAIT: i32 = 0               // 继续观察
pub const OBSERVE_COMMIT: i32 = 1             // 健康 → 提交（删 .old）
pub const OBSERVE_ROLLBACK: i32 = 2           // 超时/崩溃 → 回滚（恢复 .old）

@derive(Copy) pub struct UpdateCfg { interval_h: i32, observe_ms: i64 }
```

### 5.2 函数

| 函数 | 行为 |
|---|---|
| `default_cfg() -> UpdateCfg` | `{ interval_h: 6, observe_ms: 30000 }` |
| `valid_phase(p) -> bool` / `phase_name(p) -> str` | 0..6 合法；中文阶段名（`空闲` / `检查更新中` / `下载中` / `待校验 / 待安装` / `交接中` / `观察新版本健康状态` / `更新失败（已回滚）`），未知 `""` |
| `is_busy(p) -> bool` | CHECKING / DOWNLOADING / HANDOVER / OBSERVING 为 true |
| `can_transition(from, to) -> bool` | 精确转移表：`IDLE→CHECKING`；`CHECKING→DOWNLOADING\|IDLE\|FAILED`；`DOWNLOADING→STAGED\|FAILED\|IDLE`；`STAGED→HANDOVER\|FAILED\|IDLE`；`HANDOVER→OBSERVING\|FAILED`；`OBSERVING→IDLE\|FAILED`；`FAILED→IDLE\|CHECKING`；自环与未知阶段一律 false |
| `can_start_check(phase)` | 仅 IDLE / FAILED（防并发重复检查；STAGED 已有待装更新时不再查） |
| `can_start_download(phase)` | 仅 CHECKING |
| `can_start_handover(phase, verified)` | `verified == true && phase == STAGED` |
| `should_auto_download(user_approved)` | 仅 `user_approved`（默认策略 `AUTO_DOWNLOAD_DEFAULT=false`，下载必须用户显式同意） |
| `should_auto_restart(cfg, user_approved)` | `user_approved && cfg.observe_ms > 0`（无用户同意恒 false；调用方须传 SHA-256 校验过的 STAGED 会话或改用 `can_auto_restart`） |
| `can_auto_restart(phase, verified, cfg, user_approved)` | `can_start_handover(phase, verified) && should_auto_restart(cfg, user_approved)` —— 四重门控 |
| `after_download(sha_ok, size_ok) -> i32` | 两者皆真 → `ST_STAGED`，否则 `ST_FAILED`（哈希不匹配立即失败，不执行候选） |
| `after_handover(swap_ok, launch_ok) -> i32` | 两者皆真 → `ST_OBSERVING`，否则 `ST_FAILED` |
| `observe_deadline_reached(elapsed_ms, cfg)` | `observe_ms <= 0` → true；负 elapsed → false；`elapsed >= observe_ms` → true |
| `observe_verdict(healthy, elapsed_ms, cfg) -> i32` | healthy → `OBSERVE_COMMIT`（立即，不等窗口）；不健康且到截止 → `OBSERVE_ROLLBACK`；否则 `OBSERVE_WAIT` |
| `verdict_phase(verdict) -> i32` | COMMIT→IDLE；WAIT→OBSERVING；ROLLBACK/未知→FAILED |
| `interval_ms(cfg) -> i64` | `interval_h <= 0` → 0（关闭定时检查）；否则 `* 3600000` |
| `check_due(elapsed_since_last_ms, cfg)` | 间隔启用、elapsed ≥0 且 ≥ `interval_ms` |
| `compare_versions(a, b) -> i32` | 数字点分版本按段数值比较（缺尾段补 0：`1.0 == 1.0.0`；最多 8 段、每段 ≤12 位；可选前导 `v/V`、trim）；任一侧非纯数字 → 去 `v`/trim/ASCII 小写字典序回退（确定性、永不崩） |
| `is_newer_version(cur, cand) -> bool` | `cand` 严格更新；空候选恒 false；空当前版本接受任意非空候选 |
| `version_line(version) -> str` | `--version` stdout 文本：`Tidebar 0.1.0`（空白 → `Tidebar unknown`） |
| `is_healthy_heartbeat(healthy, elapsed_ms, cfg) -> bool` | `observe_verdict == OBSERVE_COMMIT`（健康心跳判定 helper） |

**与 `tools/package_release.py` 的 manifest 字段对应**：`version`（`is_newer_version(current, manifest.version)`）、`sha256`（`bridge_upd.sha256_file(<exe>.new)` 结果小写比对）、`size_bytes`（与候选文件大小比对；SHA-256 一致时大小必然一致，B4 Python `verify_candidate` 先比 size 再比 hash）、`unsigned: true`（本仓库当前无 Authenticode，信任链为 `sha256_gh`，见 PRD §6）、`files[]` / `artifact{}`（ZIP 与清单完整性，仍由 B4 Python 工具/发布流程校验）。

### 5.3 测试（20 条，`blood test -k update_flow` 20/20）

默认策略常量；阶段合法性与中文名/busy；完整合法链路；非法跳转与自环/未知阶段拒绝；数字版本排序（`0.2.0 > 0.1.9`、`1.10.0 > 1.9.9`、`1.0.1 > 1.0`、`10.0.0 > 9.9.9`）；相等与缺尾段（`1.0.0 == 1.0`、`v` 前缀、trim）；非数字回退（空输入、`1.0.0-beta`、`abc/abd` 大小写、`1.x.0`、超长数字溢出、负号/空段）；观察截止边界（29999/30000、自定义 5000、`observe_ms<=0`、负 elapsed）；观察判定（健康立即 commit、不健康 29999 wait / 30000 rollback、自定义 1000、窗口 0）；verdict→phase 映射；下载门控（sha/size 四种组合）；交接门控（swap/launch 四种组合）；并发守卫（check/download/handover 各阶段）；**无用户同意绝不自动重启**（全 7 阶段 × 未同意/未校验/未 approv 组合）；定时检查间隔与 due；compare_versions 符号约定；健康流仿真（含 12 s 心跳提交）；崩溃回滚流仿真（5 s wait → 30 s rollback → FAILED → 允许重试）；失败下载不进入 staged/handover；`version_line` 与健康心跳 helper。

## 6. 后续真正自更新 / `--handover` 守护重启流程（本轮**仅提供原语与模型**，不假装已全开）

**当前已具备的安全原语**：`sha256_file`（纯 kernel32 哈希校验）、`copy_new`（落 `<exe>.new`）、`stage_ready`、`swap`（原子换名 + 失败恢复）、`rollback`（`.old` 还原）、`commit`（删 `.old`）、`launch_detached`（回滚后/更新后拉起）、以及纯状态机 `update_flow`（阶段/门控/同意/观察窗/版本比较/manifest 字段对齐）。

**尚未实现（诚实边界）**：

1. **网络下载层**：PRD F-03 / §9 #8 规定联网默认关、开启需明示发送内容；GitHub Releases 资产/清单的 WinHTTP 下载、限速/超时/取消、`SHA256SUMS.txt` 获取均未实现。已有 `win/net_winhttp.cpp`（天气/GitHub 贡献等）可作为后续实现基础，但需要在设置页加入显式开关与隐私说明。
2. **用户确认界面 & 设置页「检查更新」入口**：本轮不改 `panel_settings.blood` / `main.blood` UI；设置页尚未有「检查更新（默认关闭）」行、版本提示、更新日志、立即下载/稍后/跳过版本按钮。建议后续：设置页「关于」分类加一行（默认关闭的联网开关 + 手动「检查更新」按钮 + 当前版本 `update_flow.version_line("0.1.0")`），仅当用户点击才发起网络请求，默认状态下零外连（符合 PRD 抓包断言）。
3. **`--version` / `--apply-update` / `--handover` CLI 子命令**：`main.blood` 尚未解析这些参数（B4 `package_release.py` 注释亦如此记录）。后续 `--version` 分支可 2 行落地：`if arg_has(args, "--version") { print(update_flow.version_line("0.1.0")); return 0 }`（版本常量需与 `package.blood` `version:` 保持单一来源，建议由构建/发布脚本注入或在 main 维护常量并加测试）。`--handover` 守护器需在**主 GUI 退出后**由独立进程执行 `swap` → `launch_detached` → 观察健康心跳/首帧标记（30 s，`observe_ms`）→ `commit` 或 `rollback`+`launch_detached(old)`，涉及：单实例锁释放、退出码/健康标记文件、旧版重启后的二次清理（`.bad`）、守护进程自身崩溃恢复（下次启动检测 `.old` 残留并提示/自动恢复）。本轮不创建该 subcommand，避免半成品。
4. **命名约定差异（重要！）**：B4 `tools/package_release.py` 的 Python 预言机使用 **`<stem>.new.exe` / `<stem>.old.exe`**（如 `tidebar.new.exe` / `tidebar.old.exe`，`new_exe_path()`/`old_exe_path()`），而本 TU 按任务约定使用 **`<exe>.new` / `<exe>.old`**（`dist/tidebar.exe.new` / `dist/tidebar.exe.old`）。接线前必须统一（推荐把 B4 两处 helper 改为后缀式以对齐本原语与 PRD 的 `tidebar.exe.bak` 风格）：

   ```python
   # tools/package_release.py（建议后续小补丁；S1c 未改）
   def new_exe_path(exe_path) -> Path:
       p = Path(exe_path)
       return p.with_name(p.name + ".new")

   def old_exe_path(exe_path) -> Path:
       p = Path(exe_path)
       return p.with_name(p.name + ".old")
   ```
   （`handover_swap_verbose` / `finalize_or_rollback` 及 `tools/test_release_manifest.py` 的断言随之按新路径跑；若决定保留 B4 的 `.new.exe`/`.old.exe`，则需把本 TU 的 `kSuffixNew`/`kSuffixOld` 改为对应命名并重跑 `tools/verify-update-aux.py`，二选一即可，但不可两套并存。）
5. **信任边界**：无 Authenticode 签名（PRD §7/§6）；SHA-256 清单与安装包同通道分发，防传输损坏/单点包损坏，不等同独立签名信任根；`unsigned: true` 必须保留在 manifest 中（B4 校验强制要求）。

## 7. 合入后的验证清单（integrator / lead）

1. 合入 §3 `package.blood` 一行 + §4 `main()`/`run_app` 补丁（与其它 worker 的 `provide`/`needs` 合并）；`blood check` ok；`blood test`（全量，既有测试不受影响）；`blood build` 链接通过。
2. `python tools/verify-update-aux.py` 在任何时候都可独立跑（临时目录假文件，安全，不启动 Tidebar）；`blood test -k update_flow` 20/20。
3. 若要演示 PRD M7「模拟新版启动崩溃 30s 内自动回滚」：使用 `tools/verify-update-aux.py` 的临时目录假 exe 断言（已覆盖 `swap→rollback`、`copy→swap→commit`、坏 `.new` 缺失原子恢复）；**不要**对 `dist/tidebar.exe` 做真实换名或启动——真正 `--handover` 守护器落地后，再按 §6 用受控测试 harness 对测试副本 exe 验证。
4. 合入后不要声称「自动更新已全开」：当前仅安全原语 + 纯状态机 + 验证脚本；`--version`/`--apply-update`/设置页入口/网络层均待后续里程碑（§6）。

## 8. 诚实边界汇总

- **未运行 `tidebar.exe` / GUI / `dist/` 任何真实文件**：所有文件操作都在 `tempfile.mkdtemp()` 假文件上进行，`launch_detached` 仅空/不存在路径安全失败测试。
- `swap` 第二步失败后的自动恢复路径已实现（rename 恢复 + Copy 兜底），但未能用便携方式注入「`.new` 改名失败」做实测；缺失 `.new`、空 `.new`、目录冲突等前置失败路径已实测（原 exe 字节不变）。
- `.bad` 删除为尽力而为（若坏 exe 仍被占用，`rollback` 仍返回 1 并保留 `.bad` 供下次清理）。
- 路径未加 `\\?\` 前缀，超过 MAX_PATH 的目录需后续扩展。
- `UpdateCfg` 仅含 `interval_h` / `observe_ms`（按任务定义）；自动下载/静默安装策略以常量与 `should_auto_download` / `should_auto_restart` / `can_auto_restart` 表达，默认全关。
- `compare_versions` 对非数字版本采用字典序回退（如 `1.0.0-beta` 视为比 `1.0.0` 新——非 semver 等价，仅用于异常版本号的确定性比较；正式版本号约定为纯点分数字，见 `VERSION_RE`）。
