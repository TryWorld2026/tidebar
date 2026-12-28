# CONTRACT — S5 音频混音器 / 输出设备 / Wi-Fi 只读列表（D-02 / X-08）

作者：S5（worker `s5-audio-net`，dispatch `ctx_7c98649e2919`）
基线：`main` @ `7886c88`
新增文件（可独立 cherry-pick / 直接合并，互不依赖）：

| 文件 | 作用 |
|---|---|
| `win/net_audio.cpp` | 独立 C++20 TU，纯 C ABI `tb_na_*`；**不包含 native.h** |
| `src/net_audio_bridge.blood` | `namespace tidebar.bridge_na`，`extern service Native` |
| `src/panel_audio.blood` | `namespace tidebar.panel_audio`，面板绘制/命中/解码 + 13 条测试（**不引用任何 bridge**） |
| `tools/probe_audio.cpp` + `tools/verify-audio.py` | 只读探针 + 验证脚本（实机已跑，13/13 PASS，日志 `docs/verify/m2/verify-audio.log`） |

本契约需要 integrator 修改的共享文件只有 4 处：`package.blood`、`src/main.blood`、`win/comp_host.cpp`、`tools/verify-panels.py`。以下片段均已对齐 `7886c88` 的上下文。

---

## 0. 资源编号与尺寸

- `panel_id = 12`（音频混音器），`cmd = 310`，尺寸 `W = 440.0`、`H = 500.0`（`tidebar.panel_audio.W/H`）。
- 宿主面板仍使用 surface **11**（`set_surface(11, ...)`，无需新 surface）。
- 菜单标签：`音频混音器`。

---

## 1. `package.blood`

`c_sources` 数组末尾加一项 `"win/net_audio.cpp"`（现有 `libs` 已含 `ole32` `oleaut32` `propsys` `user32` `shell32` `wlanapi`，**不需要新 lib**；`net_audio.cpp` 内用本地 GUID 常量 + `__uuidof`，不引用 `uuid.lib` 符号；已用 `ole32 oleaut32 propsys user32 shell32 wlanapi` 链接探针验证通过）：

```blood
            c_sources: ["win/comp_host.cpp", "win/win_enum.cpp", "win/input.cpp", "win/content.cpp", "win/sysinfo.cpp", "win/crt_min.cpp",
                "win/clipboard.cpp",         "win/hotkeys.cpp",
        "win/draw_extra.cpp", "win/launcher.cpp", "win/media.cpp", "win/net_winhttp.cpp", "win/screenshot.cpp",
        "win/survival.cpp", "win/sys_ext.cpp", "win/wallpaper.cpp", "win/draw_img.cpp", "win/tray_host.cpp",
        "win/notify_host.cpp", "win/net_audio.cpp"]
```

（不要复制 `std::_Xbad_alloc` 等 CRT shim；`net_audio.cpp` 只含 `<cstdint> <cstddef> <algorithm> <cstring> <string> <vector>` + Win32/COM/WLAN 头，不碰 `<chrono>/<format>/<winrt>`。）

---

## 2. `src/main.blood` — 一次性替换 `main()`（最稳，不会破坏配对大括号）

当前 `main()`（行 24–56）整体替换为：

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
                                                                provide { tidebar.bridge_na.Native } {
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

并给 `run_app` 的 `needs` 列表（行 1073）末尾加 `, tidebar.bridge_na.Native`：

```blood
priv fn run_app() -> u8 needs { tidebar.bridge.Win, std.sys.Env, std.mem.Arena, std.sys.Fs, tidebar.bridge_launcher.Native, tidebar.bridge_keys.Native, tidebar.bridge_clip.Native, tidebar.bridge_sysext.Native, tidebar.bridge_media.Native, tidebar.bridge_img.Native, tidebar.bridge_shot.Native, tidebar.bridge_wp.Native, tidebar.bridge_surv.Native, tidebar.bridge_sw.Native, tidebar.bridge_tray.Native, tidebar.bridge_notify.Native, tidebar.bridge_na.Native } {
```

### 2.1 快照 helper（插在 `notify_reload` 结束之后、`run_app` 之前，约行 1072）

```blood
// S5 (D-02/X-08): snapshot win/net_audio.cpp caches into plain vectors for panel_audio.draw().
// Never called from draw: sessions_refresh/outputs_refresh re-enumerate COM (~50 ms).
priv fn audio_fetch_sessions() -> (Vec<str>, Vec<i32>, Vec<i32>)
    needs { tidebar.bridge_na.Native, std.mem.Arena } {
    let _ = tidebar.bridge_na.Native.sessions_refresh()
    let n = tidebar.bridge_na.Native.session_count()
    let names: Vec<str> = Vec.new()
    let vols: Vec<i32> = Vec.new()
    let mutes: Vec<i32> = Vec.new()
    let i: i32 = 0
    while i < n {
        let b = std.bytes.Bytes.zeroed(256)
        let bn = tidebar.bridge_na.Native.session_name(i, mut b)
        names.push(if bn > 0 { std.text.from_utf8_lossy(b.view_range(0, clamp_len(bn, 256))) } else { "应用".clone() })
        vols.push(tidebar.bridge_na.Native.session_vol(i))
        mutes.push(if tidebar.bridge_na.Native.session_mute(i) > 0 { 1 } else { 0 })
        i += 1
    }
    (names, vols, mutes)
}

priv fn audio_fetch_outputs() -> (Vec<str>, i32)
    needs { tidebar.bridge_na.Native, std.mem.Arena } {
    let _ = tidebar.bridge_na.Native.outputs_refresh()
    let n = tidebar.bridge_na.Native.output_count()
    let outs: Vec<str> = Vec.new()
    let i: i32 = 0
    while i < n {
        let b = std.bytes.Bytes.zeroed(256)
        let bn = tidebar.bridge_na.Native.output_name(i, mut b)
        outs.push(if bn > 0 { std.text.from_utf8_lossy(b.view_range(0, clamp_len(bn, 256))) } else { "输出设备".clone() })
        i += 1
    }
    (outs, tidebar.bridge_na.Native.output_default())
}
```

### 2.2 面板状态（插在 `let nt_req_ms: i32 = 0` 之后，约行 1330）

```blood
    // S5 audio mixer state (panel_id = 12): snapshot from tidebar.bridge_na.Native taken on
    // open / after each action / ~1 s while visible; draw only reads these vectors.
    let au_names: Vec<str> = Vec.new()
    let au_vols: Vec<i32> = Vec.new()
    let au_mutes: Vec<i32> = Vec.new()
    let au_outs: Vec<str> = Vec.new()
    let au_out_sel: i32 = -1
    let au_master: i32 = -1
    let au_sel: i32 = 0
    let au_scroll: i32 = 0
    let au_hover: i32 = -1
    let au_refresh_ms: i32 = 0
```

### 2.3 菜单命令 `cmd == 310` 打开（插在 `cmd == 291` 分支结束、`} else if cmd == 160 {` 之前，约行 2130）

```blood
                    } else if cmd == 310 {
                        // S5 (D-02/X-08): audio mixer panel (panel_id 12). Snapshot audio
                        // sessions + render endpoints + master volume once on open.
                        let (an, av, am) = audio_fetch_sessions()
                        au_names = an
                        au_vols = av
                        au_mutes = am
                        let (ao, aos) = audio_fetch_outputs()
                        au_outs = ao
                        au_out_sel = aos
                        au_master = tidebar.bridge_sysext.Native.audio_volume()
                        au_sel = tidebar.panel_audio.move_sel(0, 0, au_names.len().to_i32())
                        au_scroll = 0
                        au_hover = -1
                        au_refresh_ms = 0
                        panel_id = 12
                        panel_w = tidebar.panel_audio.W
                        panel_h = tidebar.panel_audio.H
                        prev_on = false
                        ov_on = false
                        tidebar.bridge.Win.set_key_mode(0)
                        repaint = true
```

（接在现有 `cmd == 291` 块之后时，请把上面的开头的 `} else if cmd == 160 {` 保留在块尾：即把 `} else if cmd == 310 { ... repaint = true` 插在 `cmd == 291 { ... }` 与 `} else if cmd == 160 {` 之间。）

### 2.4 绘制分支（G3 `if pf_vis.active` 链内，插在 `pan_vis == 11` 分支之后，约行 3176）

```blood
                } else if pan_vis == 12 {
                    tidebar.panel_audio.draw(pf_vis.rect.x, pf_vis.rect.y, p, au_names, au_vols,
                        au_mutes, au_outs, au_out_sel, au_master, au_sel, au_scroll, au_hover)
```

（在 `main.blood` 现有链里写成 `} else if pan_vis == 12 { ... }`，与 `pan_vis == 11` 的结尾 `}` 衔接。）

### 2.5 点击 / 键盘分支（`panel_id == 11` 块结束、`} else if panel_id == 5 {` 之前，约行 2513）

```blood
                } else if panel_id == 12 {
                    // S5 audio mixer: hit() -> decode_action() -> bridge setters -> cache read-back.
                    let au_n = au_names.len().to_i32()
                    let au_on = au_outs.len().to_i32()
                    if ev.kind == 8 {
                        let vk = ev.pad
                        if vk == 38 || vk == 40 {
                            au_sel = tidebar.panel_audio.move_sel(au_sel, if vk == 38 { -1 } else { 1 }, au_n)
                            au_scroll = tidebar.panel_audio.scroll_for(au_sel, au_scroll, au_n)
                            repaint = true
                        } else if vk == 46 && au_n > 0 && au_sel >= 0 && au_sel < au_n {
                            let cur = au_mutes[au_sel.to_u64()]
                            let tgt = if cur != 0 { 0 } else { 1 }
                            if tidebar.bridge_na.Native.session_set_mute(au_sel, tgt) != 0 {
                                au_mutes[au_sel.to_u64()] = if tidebar.bridge_na.Native.session_mute(au_sel) > 0 { 1 } else { 0 }
                            }
                            repaint = true
                        }
                    } else if ev.kind == 3 {
                        let hov = if in_panel { tidebar.panel_audio.hit(ev.x - pf_ev.rect.x, ev.y - pf_ev.rect.y, au_n, au_scroll, au_on) } else { -1 }
                        if hov != au_hover {
                            au_hover = hov
                            repaint = true
                        }
                    } else if ev.kind == 1 && in_panel {
                        let aid = tidebar.panel_audio.hit(ev.x - pf_ev.rect.x, ev.y - pf_ev.rect.y, au_n, au_scroll, au_on)
                        if aid >= 0 {
                            let act = tidebar.panel_audio.decode_action(aid)
                            if act.kind == tidebar.panel_audio.ACT_CLOSE {
                                sm_close = true
                            } else if act.kind == tidebar.panel_audio.ACT_OUT_PREV || act.kind == tidebar.panel_audio.ACT_OUT_NEXT {
                                if au_on > 1 && tidebar.bridge_na.Native.output_switch_supported() != 0 {
                                    let d = if act.kind == tidebar.panel_audio.ACT_OUT_NEXT { 1 } else { au_on - 1 }
                                    let base = if au_out_sel < 0 { 0 } else { au_out_sel }
                                    let nxt = (base + d) % au_on
                                    if tidebar.bridge_na.Native.output_switch(nxt) != 0 {
                                        au_out_sel = tidebar.bridge_na.Native.output_default()
                                        let (an2, av2, am2) = audio_fetch_sessions()
                                        au_names = an2
                                        au_vols = av2
                                        au_mutes = am2
                                    }
                                } else {
                                    let _ = tidebar.bridge_launcher.open_url("ms-settings:sound")
                                }
                            } else if act.kind == tidebar.panel_audio.ACT_OUT_SETTINGS {
                                // Honest fallback: the system sound settings page.
                                let _ = tidebar.bridge_launcher.open_url("ms-settings:sound")
                            } else if act.kind == tidebar.panel_audio.ACT_MASTER_SET {
                                if tidebar.bridge_sysext.Native.audio_set_volume(act.value) != 0 {
                                    au_master = act.value
                                }
                            } else if act.kind == tidebar.panel_audio.ACT_ROW_VOL_SET {
                                let abs = au_scroll + act.row
                                if abs >= 0 && abs < au_n && tidebar.bridge_na.Native.session_set_vol(abs, act.value) != 0 {
                                    au_vols[abs.to_u64()] = tidebar.bridge_na.Native.session_vol(abs)
                                    au_sel = abs
                                }
                            } else if act.kind == tidebar.panel_audio.ACT_ROW_MUTE {
                                let abs = au_scroll + act.row
                                if abs >= 0 && abs < au_n {
                                    let cur = au_mutes[abs.to_u64()]
                                    let tgt = if cur != 0 { 0 } else { 1 }
                                    if tidebar.bridge_na.Native.session_set_mute(abs, tgt) != 0 {
                                        au_mutes[abs.to_u64()] = if tidebar.bridge_na.Native.session_mute(abs) > 0 { 1 } else { 0 }
                                    }
                                    au_sel = abs
                                }
                            }
                            repaint = true
                        }
                    }
```

说明：
- `M` 键（vk 46）静音当前选中行；`↑/↓`（vk 38/40）移动选中并滚动；Esc 由现有 `if ev.kind == 8 && ev.pad == 27 { sm_close = true }` 统一处理。
- 行 inner id 用 **screen row**；绝对索引 = `au_scroll + act.row`。
- 主音量走既有 `bridge_sysext.Native.audio_volume/audio_set_volume`，保证与快捷设置面板一致。
- 输出切换：`output_switch_supported()` 只做只读 `CoCreateInstance` 探测；返回 1 时 `output_switch(nxt)` 用隔离的 `IPolicyConfig`（与 `win/sys_ext.cpp` 同一 CLSID/IID 与回读校验）切换默认 Console/Multimedia/Communications 角色；返回 0 时诚实打开 `ms-settings:sound`，不做假开关。
- 面板内没有 Wi-Fi 开关：Wi-Fi 只读列表 API（`wifi_*`）已导出但本面板不展示 Wi-Fi（PRD X-08 的 Wi-Fi 连接准备归快捷设置，见 §5）。

### 2.6 打开期间 ~1 s 刷新（插在 `if nt_req_pending { ... }` 块之后、`// ---- style ----` 之前，约行 2921）

```blood
        // S5: while the audio mixer panel is open, re-snapshot sessions every ~1 s so external
        // volume/mute changes and new apps appear. Never inside draw.
        if panel_id == 12 {
            au_refresh_ms += dt_ms
            if au_refresh_ms >= 1000 {
                au_refresh_ms = 0
                let (an3, av3, am3) = audio_fetch_sessions()
                au_names = an3
                au_vols = av3
                au_mutes = am3
                let (ao3, aos3) = audio_fetch_outputs()
                au_outs = ao3
                au_out_sel = aos3
                au_master = tidebar.bridge_sysext.Native.audio_volume()
                let au_n3 = au_names.len().to_i32()
                au_sel = tidebar.panel_audio.move_sel(au_sel, 0, au_n3)
                au_scroll = tidebar.panel_audio.scroll_for(au_sel, au_scroll, au_n3)
                repaint = true
            }
        }
```

---

## 3. 菜单入口 `cmd = 310`（推荐方案 A；备选方案 B）

### 方案 A（推荐）：加入「面板与工具」子菜单，同步更新 `tools/verify-panels.py`

理由：12 个面板统一入口，用户最直观，也与 HOME/日历/Stash 等后续面板的扩展路径一致。

1. `win/comp_host.cpp`：在 `AppendMenuW(mpn, MF_STRING, 291, L"通知中心");`（约行 2135）之后加一行：

```cpp
        AppendMenuW(mpn, MF_STRING, 310, L"音频混音器");
```

2. `tools/verify-panels.py`：
   - 行 48 `ITEMS` 末尾加 `"音频混音器"`（12 项）：
     ```python
     ITEMS = ["开始菜单", "快捷设置", "剪贴板历史", "计时器 / 番茄钟", "设置", "截图", "媒体控制", "主页 / 待办与便签", "AI 用量", "系统托盘", "通知中心", "音频混音器"]
     ```
   - `PANELS`（行 50–62）末尾加：
     ```python
         ("音频混音器", "audio", 440.0, 500.0),
     ```
   - 行 ~68 超时/亮度阈值：
     ```python
     OPEN_TIMEOUT = {"tray": 5.0, "notify": 5.0, "audio": 3.0}
     BRIGHT_MIN = {"tray": 350, "notify": 900, "audio": 1000}
     ```
     （打开面板时会同步做两次 COM 枚举（会话+端点，实测探针全量 ~250 ms），3.0 s 余量足够；`audio` 面板空态/少会话时亮像素约为 1000–3000，比默认 1500 宽松一点。）
   - 行 238 断言文案 `"面板与工具 submenu lists eleven tools"` 改为 `"面板与工具 submenu lists twelve tools"`（仅日志/检查名，逻辑比的是 `labs == ITEMS`，无硬编码数量）。

### 方案 B（不想动 `verify-panels.py` 的 11 项断言时）

不放进 `mpn`，改为在「面板与工具」之后加一个顶级菜单项（`win/comp_host.cpp` 约行 2137，`面板与工具` popup 之后、`hidden_n` 行之前）：

```cpp
        AppendMenuW(m, MF_STRING, 310, L"音频混音器");
```

代价：菜单多一行顶级项，`verify-panels.py` 的 `dock_menu()` 仍能通过（它只查子菜单），但入口不在统一面板列表内，**推荐方案 A**。

---

## 4. `win/net_audio.cpp` ABI 摘要（`src/net_audio_bridge.blood` 已包裹）

会话（默认渲染端点 `IAudioSessionManager2`，按会话逐条列出，`pid == 0` 系统音与无 `ISimpleAudioVolume` 的会话跳过，上限 64；名称 = exe 基名去 `.exe`，`OpenProcess` 失败时 `"应用 <pid>"`）：
`tb_na_sessions_refresh() -> n`、`tb_na_session_count()`、`tb_na_session_name(i, out, cap)`、`tb_na_session_vol(i) 0..100/-1`、`tb_na_session_mute(i) 0/1/-1`、`tb_na_session_pid(i)`、`tb_na_session_set_vol(i, v) 1/0`、`tb_na_session_set_mute(i, on) 1/0`。
- setter 重新枚举会话并按 `(pid, 上次 slot)` 匹配，写入后 `GetMasterVolume/GetMute` 回读进缓存再返回 1；顺序在两次 refresh 之间按枚举器稳定。
- 缓存用 `SRWLOCK` 保护；所有导出 `try/catch(...)`，异常不跨边界。

输出设备：`tb_na_outputs_refresh() -> n/-1`、`tb_na_output_count()`、`tb_na_output_name(i, out, cap)`（`PKEY_Device_FriendlyName`）、`tb_na_output_is_default(i)`、`tb_na_output_default()`、`tb_na_output_switch_supported()`（只读实例化 `IPolicyConfig` 后立即释放）、`tb_na_output_switch(i)`（`SetDefaultEndpoint` Console/Multimedia/Communications + 回读校验，更新缓存 `is_default`）。

Wi-Fi（**只读**，绝不 `WlanConnect` / `WlanSetProfile` / 处理密码）：`tb_na_wifi_available()`、`tb_na_wifi_scan()`（仅 `WlanScan` 触发射频扫描，不改连接状态）、`tb_na_wifi_refresh() -> n`（`WlanQueryInterface(current_connection)` + `WlanGetAvailableNetworkList`，按 connected 降序→signal 降序→SSID 升序稳定排序，SSID 去重，上限 32）、`tb_na_wifi_count()`、`tb_na_wifi_ifaces()`、`tb_na_wifi_ssid(i, out, cap)`（原始 SSID 字节，通常 UTF-8）、`tb_na_wifi_signal(i) 0..100`、`tb_na_wifi_secured(i)`、`tb_na_wifi_connected(i)`。无无线网卡/服务未启动 → 0，不报错。

### 诚实降级 / X-08 边界

| 能力 | 本轮状态 |
|---|---|
| 每应用音量 / 静音 读写 | 已实现（Core Audio `ISimpleAudioVolume`，写后回读） |
| 输出设备列表 + 当前默认标记 | 已实现 |
| 默认输出切换 | 已实现（隔离 `IPolicyConfig`，探测返回 1 时启用；返回 0 时面板按钮/名称点击打开 `ms-settings:sound`；本机实测 `switch_supported=1`，探针**未**调用切换） |
| Wi-Fi 可用网络列表 / 信号 / 加密 / 已连接标记 | 已实现只读；`wifi_scan()` 由宿主在用户点刷新时调用 |
| 带密码连接 Wi-Fi / 切换 Wi-Fi | **不实现**：需要 `WlanSetProfile` XML 与用户明文密码确认（密码内存临时构造零落盘），列入 X-08 后续；面板不提供假开关，Wi-Fi 入口沿用 `ms-settings:network-wifi`（`bridge_launcher.open_url`） |

---

## 5. 只读验证（已在 S5 工作树实跑）

```sh
python tools/verify-audio.py
```

结果：`RESULT: PASS (13/13 checks passed)`，日志写入 `docs/verify/m2/verify-audio.log`（未入 git）。
覆盖：MSVC `cl /std:c++20 /O2 /EHsc /utf-8` 编译 `probe_audio.cpp + net_audio.cpp`（链接 `ole32 oleaut32 propsys user32 shell32 wlanapi uuid`）；探针只读枚举（本机 3 个音频会话、1 个输出设备「扬声器 (Realtek(R) Audio)」为默认、1 个 Wi-Fi 网卡/1 个已连接网络且当前 SSID 与可用列表一致、`switch_supported=1`）；非法索引/空缓冲边界（`session_name(-1/9999)= -1`、`session_vol/mute/pid(9999) = -1`、`session_set_vol(9999,50)=0`、`session_set_mute(9999,1)=0`、`output_name/-is_default(9999) = -1`、`output_switch(9999)=0`、`wifi_* (9999) = -1`）。
探针**不**调用任何会改状态的有效写入，不调 `WlanConnect`/`WlanSetProfile`/`WlanScan`。

Blood 侧：`blood check` ok；`blood test -k panel_audio` 13/13；全量 `blood test` 结果见 status 文件（交付时附）。

---

## 6. `panel_audio` 元素 id 表（供其它面板/测试引用）

| id | 含义 |
|---|---|
| `-1` | 无 |
| `210` | 关闭面板 |
| `230` / `231` | 上一输出 / 下一输出（仅当 `out_n > 1` 命中） |
| `232` | 点击输出设备名称区域 → 打开系统声音设置 |
| `500..600` | 主音量：`500 + pct`（pct 以 5 为步进） |
| `1000+r*32+step` | 第 r 屏幕行音量：`step = pct/5`（0..20），r = 0..63，最大 `3036` |
| `5000+r` | 第 r 屏幕行静音按钮，r = 0..63（最大 `5063`） |

`decode_action(id) -> Action { kind, row, value }`：`ACT_NONE=0, ACT_CLOSE=1, ACT_OUT_PREV=2, ACT_OUT_NEXT=3, ACT_OUT_SETTINGS=4, ACT_MASTER_SET=5, ACT_ROW_VOL_SET=6, ACT_ROW_MUTE=7`；`row` 为屏幕行（host 加 `au_scroll`），`value` 为夹取后的百分比（toggle 为 0）。行 mute 目标由宿主按当前 `au_mutes[abs]` 取反。

---

## 7. S5b 补充（麦克风静音 / 默认输出切换 / quick_ext 扩展磁贴）

见 `CONTRACT-S5B-EXT-AUDIO.md`：新增 `bridge_na` 的 `output_set_default` / `mic_*` 6 个声明；`panel_audio.hit/draw` 签名不变，新增 `hit2/draw2`（麦克风药丸 id 240 → `ACT_MIC_TOGGLE`）；`src/quick_ext.blood` 为纯模型（9 磁贴、13 测试）。
