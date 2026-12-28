# CONTRACT — B2b: X-04 硬件音量键接管可选开关宿主（`win/volkey_hook.cpp`）+ 控制模型（`src/volkey_ctrl.blood`）

- Worktree: `TryWorld2026/b2-code-spike`（已 `git merge main` @ `4aadf06`）
- 新增文件（只含这 4 个；未改任何现有文件）：
  1. `win/volkey_hook.cpp` — 自包含 C++20 TU，纯 C ABI `tb_vk_*`（默认不安装钩子、不 include `native.h`）
  2. `src/volkey_hook_bridge.blood` — namespace `tidebar.bridge_vk`，`extern service Native`
  3. `src/volkey_ctrl.blood` — namespace `tidebar.volkey_ctrl`，纯状态机/步进/节流/防残留模型 + 27 条测试
  4. `tools/probe_volkey.py` — MSVC 编译 + 内嵌 test main；**不 SendInput、不写 Core Audio**，验证判定缝与钩子线程启停零泄漏
- 共享契约/状态：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-X04-VOLKEY.md`、`status/b2b-volkey.md`

## 0. 设计原则（基于 `docs/verify/spikes/vol-osd.md` 的诚实结论）

- M3 Spike 结论：**硬件音量键被 LL 钩子吞掉 + 探针自调 Core Audio ±0.02 已验证可用；原生 Windows 11 音量 OSD 抑制在 Spike 机上「观测受干扰 / 无法判定」**——不得声称「接管后不弹系统 OSD」。
- 因此本功能是 **默认关闭、实验性 opt-in**：进程启动时绝不 `SetWindowsHookEx`；只有用户在 Dock 菜单 `cmd = 320` 显式勾选「实验：接管音量键（默认关）」才启用；不持久化（每次启动都回到关闭，与 `task_mode` 同样不写配置）。
- **无临时虚拟音量、无需 restore 流程**：每个按键事件在宿主主循环里通过 `volkey_ctrl` 转成真实的 Core Audio `audio_set_volume` / `audio_set_muted` 写入；关开关/进程退出只是停止拦键，系统音量保持真实值，不存在恢复残留。
- 钩子回调只做：原子 `enabled` 判定 → 音量三键过滤 → 无锁环形缓冲 push；其余键（含修饰键、字母键、Win/Tab）一律 `CallNextHookEx`，不碰任何修饰键状态。**回调内不查管理员/锁屏**（避免 `OpenProcess`/token 往返触发 `LowLevelHooksTimeout`；LL 钩子在安全桌面不触发，UIPI 只约束跨完整性注入）。
- 钩子回调节流：每次 `WM_KEYDOWN`（含自动重复，长按连续步进）push 一个事件码，吞掉 keydown 与 keyup；keyup 不重复入队。
- `volkey_ctrl` 20 ms 合并窗口：首个事件立即应用；窗口内事件累加到 `accum_step` 并返回 `apply_flag=0`；窗口到期后下一事件合并应用，或宿主每 tick 调 `flush()` 应用尾包（**不丢步**）。Mute 立即翻转（`apply_flag=2`），不清空挂起的音量累加。
- 未改 `win/hotkeys.cpp`（独立低层钩子线程，与全局热键钩子互不干扰；两者都只对各自 key 集合返回 1）。

---

## 1. `tidebar.volkey_ctrl`（纯模型，27 tests 全绿）

```blood
pub const STEP: i32 = 2            // ±2% per volume step (blood-bar / Smooth 细步进)
pub const THROTTLE_MS: i64 = 20    // merge window

@derive(Copy) pub struct VkState {
    enabled: bool           // opt-in latch (default false)
    muted_cache: i32        // last known mute (0/1)
    vol_cache: i32          // last known volume (0..100)
    accum_step: i32         // pending merged volume delta in percentage points (default 0)
    last_apply_ms: i64      // -1 = no command applied yet
}

pub fn new_state() -> VkState
pub fn set_enabled(mut st: VkState, on: bool)   // idempotent; transition clears accum & resets last=-1
pub fn pending_step(st: VkState) -> i32
pub fn plan_apply(mut st: VkState, ev: i32, now_ms: i64, cur_vol: i32, cur_mute: i32) -> (i32, i32, i32)
pub fn flush(mut st: VkState, now_ms: i64, cur_vol: i32, cur_mute: i32) -> (i32, i32, i32)
```

`plan_apply` / `flush` 返回 `(new_vol, new_mute, apply_flag)`：

| `apply_flag` | 含义 | 宿主动作 |
|---|---|---|
| `0` | 忽略 / 节流中暂缓 | 不写系统音量；若有 pending 由 `flush` 处理 |
| `1` | 写音量 `new_vol`（0..100） | `bridge_sysext.Native.audio_set_volume(new_vol)`（返回 1 成功） |
| `2` | 写静音 `new_mute`（0/1） | `bridge_sysext.Native.audio_set_muted(new_mute)`（返回 1 成功） |

- `st.enabled == false`：原样返回 `(cur_vol, cur_mute, 0)` 且不修改任何 state 字段（`plan_apply` 与 `flush` 都如此）。
- `ev=1` → `min(100, cur_vol + STEP)`；`ev=-1` → `max(0, cur_vol - STEP)`；`ev=2` → `(cur_vol, 1 - cur_mute, 2)`；其他事件码忽略。
- 合并窗口：`last_apply_ms < 0`（首次）或 `now_ms < last_apply_ms`（回拨）或 `now_ms - last_apply_ms >= 20` 视为到期；否则累加 `accum_step` 返回 `apply_flag=0`。到期时把 `accum_step`（含本次）一次性加到 `cur_vol` 并夹取 0..100；净增量为 0（快速上下抵消）时不写音量返回 `apply_flag=0`。
- Mute 立即应用并更新 `last_apply_ms`，但不清空 `accum_step`；挂起的音量步进在 20 ms 后由下一次事件或 `flush` 应用。
- 边界：`cur_vol=99/100` 向上夹 100；`cur_vol=0/1` 向下夹 0；`vol_cache`/`muted_cache` 在应用时更新。
- 开关幂等：`set_enabled(true)` 重复调用不会清掉挂起桶；`set_enabled(false)` 清桶并 `last=-1`，重复关闭无副作用；重新开启后首事件立即应用。
- 无恢复语义（`restore_none`）：调整直接作用于真实 Core Audio，停用即停，无临时虚拟音量需要恢复——见文件头注释。

## 2. `tidebar.bridge_vk`（FFI，新文件）

```blood
namespace tidebar.bridge_vk

extern service Native {
    fn supported() -> i32 = "tb_vk_supported";
    fn enabled() -> i32 = "tb_vk_enabled";
    fn set_enabled(on: i32) -> i32 = "tb_vk_set_enabled";       // 1/0, -1 on failure (state forced 0)
    fn poll() -> i32 = "tb_vk_poll";                            // 1 up, -1 down, 2 mute, 0 empty
    fn set_menu_checked(on: i32) = "tb_set_volkey_checked";     // menu checkmark (comp_host export below)
}
```

> `tb_set_volkey_checked` 由 `win/comp_host.cpp` 新导出（见 §3.2），不是 `win/volkey_hook.cpp` 的符号；声明放在本 service 便于 Blood 端统一调用，无需改 `src/bridge.blood`。

### `win/volkey_hook.cpp` 导出（已编译/实测）

| 导出 | 行为 |
|---|---|
| `int32_t tb_vk_supported(void)` | 恒 `1` |
| `int32_t tb_vk_enabled(void)` | 当前钩子状态 0/1（默认 0） |
| `int32_t tb_vk_set_enabled(int32_t on)` | `on!=0`：起专用消息循环线程 + `SetWindowsHookExW(WH_KEYBOARD_LL)`，成功置 enabled=1 返回 1；`on==0`：先置 0，`PostThreadMessage(WM_QUIT)` + `UnhookWindowsHookEx` + `WaitForSingleObject`（1500 ms + 500 ms 重试），清空 ring，返回 0；重复调用幂等；失败返回 -1 且内部状态强制 0 |
| `int32_t tb_vk_poll(void)` | 从 64 槽无锁 SPSC ring 弹一个事件：`1`=up、`-1`=down、`2`=mute、`0`=空 |
| `int32_t tb_vk_test_inject(int32_t vk, int32_t is_down)` | **仅测试**：直接调用钩子判定函数 `should_swallow_and_queue`，返回是否吞掉；不装钩子、不动系统音量。探针用它验证 enabled=0/1 吞键与排队；生产代码不要调用 |

---

## 3. 接线补丁（给 integrator；已在仓库外临时副本实测 `blood check` → `ok: check`）

> 临时副本：`C:/Users/18225/AppData/Local/Temp/b2b_contract_check`（复制 `src/`、`win/`、`package.blood`，贴入下面全部补丁后 `blood check` 通过）。**未触碰真实工作树现有文件。**

### 3.1 `package.blood`（`c_sources` 追加 1 项；无需新 libs，已有 user32/ole32/kernel32 默认）

```diff
- "win/notify_host.cpp"]
+ "win/notify_host.cpp", "win/volkey_hook.cpp"]
```

### 3.2 `win/comp_host.cpp`（3 处小改，~15 行；不改 `tb_set_menu_state` 参数数量）

**(a) 全局（`int g_task_mode = 0;` 之后，约 246 行）**：

```cpp
// X-04 (B2b): experimental hardware volume-key takeover checkmark (cmd 320, default off).
// Set from Blood via tb_set_volkey_checked(); kept out of tb_set_menu_state so the existing
// 23-argument menu-state ABI stays untouched (S4 may add its own parameter later).
int g_volkey_menu_checked = 0;
```

**(b) 导出（`tb_set_taskbar_mode` 之后、`tb_menu` 之前，`extern "C"` 内）**：

```cpp
// X-04 (B2b): checkmark state for the experimental volume-key takeover item (cmd 320).
__declspec(dllexport) void tb_set_volkey_checked(int32_t on) {
    g_volkey_menu_checked = on ? 1 : 0;
}
```

**(c) `tb_menu` kind==0：`安全与任务栏` 子菜单之后、`hidden_label` / `打开设置文件夹` 之前插入（顶级项，绝不放进「面板与工具」）**：

```cpp
        // X-04 (B2b): experimental hardware volume-key takeover (cmd 320, default off).
        // Top-level item, not inside 面板与工具 (verify-panels.py asserts that submenu count).
        AppendMenuW(m, MF_STRING | (g_volkey_menu_checked ? MF_CHECKED : MF_UNCHECKED), 320, L"实验：接管音量键（默认关）");
```

> 锚点原文：`AppendMenuW(m, MF_POPUP | MF_STRING, reinterpret_cast<UINT_PTR>(mtb), L"安全与任务栏");`
> `cmd = 320` 与现有菜单 ID 不冲突：300–302（安全与任务栏）、310–314（面板/系统/日历/胶囊/系统详情）、350–354（S3 电源）、360–459（S3c 游戏）；应用菜单（kind 1）的 `300+i` 是另一套返回值。若后续 `tb_set_menu_state` 被 S4 加参数，本勾选走独立静态量，无需再动它。
> 菜单文案为硬编码中文（现有 `comp_host.cpp` 菜单风格）；B7 i18n 若纳入菜单标签可在后续统一替换。

### 3.3 `src/main.blood`

**(a) `main()` `provide` 链（现有最内层 `provide { tidebar.bridge_notify.Native } { return run_app() }`）**：

```blood
                                                            provide { tidebar.bridge_notify.Native } {
                                                                provide { tidebar.bridge_vk.Native } {
                                                                    return run_app()
                                                                }
                                                            }
```

**(b) `run_app` 的 `needs`（约 1182 行）**：在 `tidebar.bridge_notify.Native` 之后加 `, tidebar.bridge_vk.Native`：

```blood
priv fn run_app() -> u8 needs { tidebar.bridge.Win, std.sys.Env, std.mem.Arena, std.sys.Fs, tidebar.bridge_launcher.Native, tidebar.bridge_keys.Native, tidebar.bridge_clip.Native, tidebar.bridge_sysext.Native, tidebar.bridge_media.Native, tidebar.bridge_img.Native, tidebar.bridge_shot.Native, tidebar.bridge_wp.Native, tidebar.bridge_surv.Native, tidebar.bridge_sw.Native, tidebar.bridge_tray.Native, tidebar.bridge_notify.Native, tidebar.bridge_vk.Native } {
```

**(c) 状态（`let cl_ms: i32 = 0` 之后，约 1317 行）**：

```blood
    // X-04 (B2b): experimental volume-key takeover (default off). vk_st mirrors the C++
    // hook latch in the pure throttle/step model; nothing is installed until cmd 320.
    let vk_st = tidebar.volkey_ctrl.new_state()
    let vk_menu_on: i32 = 0
```

**(d) 主循环 tick 轮询（`mono_ms += dt_ms.to_i64()` 之后、`// C-03: advance timers` 之前）**：

```blood
        // X-04 (B2b): experimental volume-key takeover (default OFF). Only poll while the
        // host hook is enabled; apply steps through the pure model to the real Core Audio.
        if tidebar.bridge_vk.Native.enabled() != 0 {
            let k: i32 = 0
            while k < 8 {
                let ev_vk = tidebar.bridge_vk.Native.poll()
                if ev_vk == 0 { break }
                let cv = tidebar.bridge_sysext.Native.audio_volume()
                let cm = tidebar.bridge_sysext.Native.audio_muted()
                if cv >= 0 && cm >= 0 {
                    let (nv, nm, act) = tidebar.volkey_ctrl.plan_apply(mut vk_st, ev_vk, mono_ms, cv, cm)
                    if act == 1 {
                        let _ = tidebar.bridge_sysext.Native.audio_set_volume(nv)
                    } else if act == 2 {
                        let _ = tidebar.bridge_sysext.Native.audio_set_muted(nm)
                    }
                    repaint = true
                }
                k += 1
            }
            if tidebar.volkey_ctrl.pending_step(vk_st) != 0 {
                let cv2 = tidebar.bridge_sysext.Native.audio_volume()
                let cm2 = tidebar.bridge_sysext.Native.audio_muted()
                if cv2 >= 0 && cm2 >= 0 {
                    let (fv, fm, fact) = tidebar.volkey_ctrl.flush(mut vk_st, mono_ms, cv2, cm2)
                    if fact == 1 {
                        let _ = tidebar.bridge_sysext.Native.audio_set_volume(fv)
                    } else if fact == 2 {
                        let _ = tidebar.bridge_sysext.Native.audio_set_muted(fm)
                    }
                }
            }
        }
```

> `audio_volume()/audio_muted()/audio_set_volume(v)/audio_set_muted(m)` 为现有 `src/sys_ext_bridge.blood` 精确名字：`tb_audio_volume` / `tb_audio_muted` / `tb_audio_set_volume` / `tb_audio_set_muted`；volume 0..100，mute 0/1，set 成功返回 1（`audio_set_volume` 越界返回 0；读取失败返回 -1）。

**(e) Dock 菜单 `cmd == 320`（在 `} else if cmd == 160 {` 之前插入，约 2338 行）**：

```blood
                    } else if cmd == 320 {
                        // X-04 (B2b): toggle the experimental volume-key takeover. Default OFF.
                        // C++ owns the latch; the loop sync below mirrors it into vk_st/menu.
                        let vk_want: i32 = if tidebar.bridge_vk.Native.enabled() != 0 { 0 } else { 1 }
                        let _ = tidebar.bridge_vk.Native.set_enabled(vk_want)
                        repaint = true
```

**(f) 菜单勾选 + 模型同步（紧跟 `if mk != menu_key || spct != menu_spct || pal_dirty == 1 { ... set_menu_state(...) }` 之后，约 3161 行）**：

```blood
        // X-04 (B2b): mirror the C++ hook latch into the menu checkmark and the pure model.
        let vk_on_i: i32 = if tidebar.bridge_vk.Native.enabled() != 0 { 1 } else { 0 }
        if vk_on_i != vk_menu_on {
            vk_menu_on = vk_on_i
            tidebar.bridge_vk.Native.set_menu_checked(vk_on_i)
            tidebar.volkey_ctrl.set_enabled(mut vk_st, vk_on_i == 1)
        }
```

**(g) 启用时压低等待上限（避免 250 ms 空转轮询拖慢音量键响应；`let idle_ms` 行，约 3552 行）**：

```blood
        let idle_ms: i32 = if animating || repaint || lift_moving { 16 } else if prev_on || ov_on || panel_id != 0 { 50 } else if tidebar.bridge_vk.Native.enabled() != 0 { 32 } else if auto_hide != 0 { if shown { 90 } else { 60 } } else if rnear { 120 } else { 250 }
```

**(h) 退出清理（两处）**：

- `cmd == 161`（退出菜单）分支，`Win.close()` 前：
  ```blood
                        let _ = tidebar.bridge_vk.Native.set_enabled(0)
  ```
- `run_app` 末尾正常退出路径（`tidebar.bridge.Win.close()` 之前，约 3567 行）：
  ```blood
    // X-04 (B2b): always unhook on the normal exit path (WM_CLOSE / trial / emergency).
    let _ = tidebar.bridge_vk.Native.set_enabled(0)
  ```
  （`WM_CLOSE` / trial 到期 / 紧急热键退出循环后都会走到这里；即使漏掉，OS 在进程结束也会销毁 LL 钩子，但显式停更干净。`--quit` CLI 在 `tb_init` 前返回，从未装钩子。）

### 3.4 不需要改 `src/bridge.blood`、`win/hotkeys.cpp`、`win/sys_ext.cpp`

- `set_menu_checked` 走 `bridge_vk.Native`；`audio_*` 复用现有 `sys_ext_bridge`。
- 与 `win/hotkeys.cpp` 并存：两个独立 LL 钩子线程；音量三键只在 `g_enabled==1` 时被本钩子吞掉，其余键全部放行；`hotkeys` 的 win tap/Alt+Tab/Win+V 逻辑不受影响（各自只对自身 key 集合返回 1）。建议集成后手测一次两钩子同时启用（本任务禁止 GUI 验证，未做）。

### 3.5 可选后续（本任务不做）

- **胶囊音量条**：主循环应用 `act==1` 后如已接入中央胶囊，可推 `tidebar.pill.event_new(tidebar.pill.KIND_VOLUME, ...)`（当前 main 尚未接 pill；等 S4/I 集成后再加）。
- **持久化**：当前每次启动默认关闭（同 `task_mode` 不落盘）；若产品决定记住开关，可在 `settings.blood` 增加字段并在启动时仅当配置为开才调 `set_enabled(1)`——但在 M3 Spike 结论为「OSD 抑制未验证」前，建议继续保持默认关闭/实验性。
- **空闲唤醒优化**：目前启用时靠 `idle_ms=32` 轮询 `< 32 ms` 延迟；若要更低延迟可让钩子线程 `PostMessage` 唤醒主窗口事件环（本 TU 未做，保持 `tb_vk_*` 无窗口依赖）。

---

## 4. 隐私 / 安全 / 诚实边界

- **默认完全不接管**：`g_enabled` 静态初值 0；未调用 `tb_vk_set_enabled(1)` 前不创建线程、不装钩子、不拦任何键（探针 runtime 断言 `initial enabled == 0`）。
- **只拦音量三键**：`VK_VOLUME_UP(0xAF)/DOWN(0xAE)/MUTE(0xAD)`；A / TAB / LWIN 等即使 enabled=1 也返回 0 放行（探针已断言）。不读写修饰键，不拦截 Win/Alt/Ctrl 组合。
- **不注入、不改音量**：`win/volkey_hook.cpp` 不含 `SendInput`/`keybd_event`/`mouse_event`/`IAudioEndpointVolume`/`SendMessage`/`PostMessageW`；`tools/probe_volkey.py` 仅通过 `tb_vk_test_inject` 验证判定缝，真实钩子只短暂安装 ~0.5 s 且不发送任何键、不写 Core Audio（探针 wall≈1.4 s，handle 61→61，线程回到基线）。
- **无临时音量**：关闭开关/崩溃/强杀都不会留下虚假音量状态；没有 restore 步骤。
- **实验性与 OSD 诚实口径**：M3 Spike 未证明原生 OSD 可单靠 LL 钩子抑制；菜单文案明确「实验：接管音量键（默认关）」。不得在 UI/文档宣称「接管即不弹系统 OSD」；如用户开启后遇到双显示（原生 OSD + 未来胶囊），属已知未验证项。
- **未做 GUI 验证**：本任务严格禁止运行 `tidebar.exe` / GUI verify / 模拟键鼠；已用 `blood check` + 临时副本 `blood check` + 纯逻辑单测 + 独立 C++ 探针验证。集成后由 integrator 在安静会话验收：菜单勾选切换、`tb_vk_enabled` 勾选状态、按音量键时系统音量按 ±2% 变化且 keyup 不重触发、退出后钩子卸载（可查 `tb_vk_enabled()==0`）。
- **已知取舍**：ring 64 槽满时丢最新事件（防止回调阻塞，宿主每 tick 最多取 8 个，正常长按远未满）；自动重复 keydown 每次入队（长按连续步进）；无管理员/锁屏判定（见 §0）；仅默认渲染端点（沿用 `sys_ext.cpp` 现有 `audio_*`）。

---

## 5. 验证记录

- `blood check` → `ok: check`
- `blood test -k volkey_ctrl` → `picked=27 executed=27 passed=27 failed=0`
- `python tools/probe_volkey.py` → exit 0，**21/21 checks passed**（内嵌 C++ 自测 `SUMMARY checks=53 failed=0`：默认 enabled=0、幂等开关、enabled=0/1 判定、非音量键放行、up/down/mute 事件顺序 1/-1/2、keyup 吞而不入队、ring 跨开关清空、真钩子线程 0.5 s hold + 5 轮启停、线程/handle 无增长）
- 仓库外临时副本贴入 §3 全部补丁 → `blood check` → `ok: check`
- 机器：Windows 11 build 26300，MSVC 2022 BuildTools；未运行 Tidebar / 未模拟任何真实音量键。
