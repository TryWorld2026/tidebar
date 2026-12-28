# CONTRACT — S5b：麦克风静音 + 默认输出切换落地 + X-08 扩展磁贴模型（D-02 / X-08）

作者：S5（worker `s5-audio-net`，dispatch `ctx_b99d99c2ebe8`）
基线：`main` @ 同分支合并后的 `1f3542f`（已含 S5）
提交：本分支 `TryWorld2026/s5-audio-net` 上的 follow-up commit（见 status 文件）

> 兼容性总览
> - `panel_audio.hit(...)` / `panel_audio.draw(...)` **签名完全不变**，S5 契约 §2 的接线可原样保留。
> - 新增 `hit2` / `draw2`（多一个/两个参数）用于麦克风药丸按钮（id **240**）。现有 230/231 `ACT_OUT_PREV/NEXT` 输出切换按钮保持不变，宿主只需把 `output_switch(nxt)` 换成 `output_set_default(nxt)`（等价别名）。
> - `bridge_na` 新增 6 个函数；`quick_ext` 为纯模型，不影响现有任何面板。

---

## 1. `tidebar.bridge_na.Native` 新增声明（`src/net_audio_bridge.blood` 已加）

```blood
fn output_set_default(i: i32) -> i32 = "tb_na_output_set_default";  // 同 output_switch 的验证切换，1 成功 0 失败
fn mic_avail() -> i32 = "tb_na_mic_avail";        // 1 有默认麦克风（eCapture），0 无
fn mic_vol() -> i32 = "tb_na_mic_vol";            // 0..100，不可用 -1
fn mic_muted() -> i32 = "tb_na_mic_muted";        // 0/1，不可用 -1
fn mic_set_mute(on: i32) -> i32 = "tb_na_mic_set_mute";  // SetMute + 回读校验，1 成功 0 失败
fn mic_set_vol(pct: i32) -> i32 = "tb_na_mic_set_vol";   // 夹取 0..100 + 回读校验，1 成功
```

`win/net_audio.cpp` 实现要点：`IMMDeviceEnumerator::GetDefaultAudioEndpoint(eCapture, eConsole)` → `IMMDevice::Activate(IAudioEndpointVolume)` → `GetMute` / `SetMute(..., nullptr)` / `GetMasterVolumeLevelScalar` / `SetMasterVolumeLevelScalar(..., nullptr)`；`mic_avail()` 仅在 `GetMute` 成功时返回 1；`mic_set_mute` 以回读值等于目标值作为成功条件。无麦克风时 `mic_avail()=0`、`mic_vol()=-1`、`mic_muted()=-1`、setter 返回 0。
`tb_na_output_set_default(i)` 与 `tb_na_output_switch(i)` 共用 `switch_output_impl`：按缓存 index 取 device id → `IPolicyConfig::SetDefaultEndpoint(Console/Multimedia/Communications)` → `GetDefaultAudioEndpoint` 回读 id 比对 → 成功后更新缓存 `is_default` 位。越界/空 id 返回 0。

---

## 2. 麦克风与输出切换验证数字（实机，`tools/verify-audio.py` / `tools/verify-audio-mic.py`）

本机（Windows 11 26300，Realtek(R) Audio，1 个活跃输出端点 + 1 个默认麦克风）最后一次实跑：

- `python tools/verify-audio.py` → **PASS 19/19**（日志 `docs/verify/m2/verify-audio.log`）
  - `mic avail=1 vol=97 muted=0`
  - `mic_test tested=1 orig=0 target=1 toggle_set=1 toggle_read=1 restore_set=1 restore_read=0 end=0 restored=1`（**开关一次并已恢复原值 0**）
  - `output_switch_test tested=0 endpoints=1 self_set=1 self_default=0 invalid=0 restored=1`（本机仅 1 个输出端点：验证幂等自切成功、越界返回 0、状态不变；多端点分支代码已实现但本机无法实测，诚实记录）
  - 会话/输出/Wi-Fi/边界全部沿用 S5 断言通过
- `python tools/verify-audio-mic.py` → **PASS 9/9**（日志 `docs/verify/m2/verify-audio-mic.log`），同上数字。
- 探针每次退出前都恢复麦克风静音原值与默认输出原值（`restored=1`）；不改变任何应用音量；不调 `WlanConnect`/`WlanSetProfile`/`WlanScan`。

---

## 3. `panel_audio` 新签名与宿主接线（新增麦克风按钮 id 240）

**旧签名不变**：`draw(px, py, p, names, vols, mutes, out_names, out_sel, master_vol, sel, scroll, hover)` 与 `hit(x, y, n, scroll, out_n)` 保留，行为与 S5 完全一致（不显示麦克风药丸）。

新增（仅当 `mic_avail != 0` 时绘制/命中）；`hit2`、`draw2` 与旧函数几何完全相同，只在 header 增加麦克风药丸（`MIC_X=292, MIC_Y=15, MIC_W=90, MIC_H=26`）：

```blood
pub fn hit2(x: f32, y: f32, n: i32, scroll: i32, out_n: i32, mic_avail: i32) -> i32
pub fn draw2(px: f32, py: f32, p: tidebar.palette.Palette, names: Vec<str>, vols: Vec<i32>,
             mutes: Vec<i32>, out_names: Vec<str>, out_sel: i32, master_vol: i32,
             mic_avail: i32, mic_muted: i32, sel: i32, scroll: i32, hover: i32)
```

新元素 id：`ID_MIC_MUTE = 240` → `decode_action(240) = Action { kind: ACT_MIC_TOGGLE (=8), row: -1, value: 0 }`。
`draw2` 视觉：`mic_avail != 0` 时标题右侧显示药丸——未静音为 `麦克风`（中性底、矢量话筒图标），静音为 `静音中`（accent 底）；hover 抬升。

### 3.1 宿主状态（在 S5 契约 §2.2 的 `au_*` 状态块末尾追加）

```blood
    let au_mic_avail: i32 = 0
    let au_mic_muted: i32 = -1
```

### 3.2 打开面板 `cmd == 310`（在 S5 契约 §2.3 的 `au_refresh_ms = 0` 之后、`panel_id = 12` 之前追加）

```blood
                        au_mic_avail = tidebar.bridge_na.Native.mic_avail()
                        au_mic_muted = if au_mic_avail != 0 { tidebar.bridge_na.Native.mic_muted() } else { 0 - 1 }
```

### 3.3 周期刷新（S5 契约 §2.6 的 `au_master = ...` 之后追加）

```blood
                au_mic_avail = tidebar.bridge_na.Native.mic_avail()
                au_mic_muted = if au_mic_avail != 0 { tidebar.bridge_na.Native.mic_muted() } else { 0 - 1 }
```

### 3.4 绘制分支（把 S5 契约 §2.4 的 `panel_audio.draw(...)` 替换为 `draw2`）

```blood
                } else if pan_vis == 12 {
                    tidebar.panel_audio.draw2(pf_vis.rect.x, pf_vis.rect.y, p, au_names, au_vols,
                        au_mutes, au_outs, au_out_sel, au_master, au_mic_avail, au_mic_muted,
                        au_sel, au_scroll, au_hover)
```

### 3.5 命中与动作（S5 契约 §2.5 的 `panel_id == 12` 块：`hit` 改 `hit2`，补 `ACT_MIC_TOGGLE`，输出切换改 `output_set_default`）

```blood
                    } else if ev.kind == 3 {
                        let hov = if in_panel { tidebar.panel_audio.hit2(ev.x - pf_ev.rect.x, ev.y - pf_ev.rect.y, au_n, au_scroll, au_on, au_mic_avail) } else { -1 }
```
```blood
                        let aid = tidebar.panel_audio.hit2(ev.x - pf_ev.rect.x, ev.y - pf_ev.rect.y, au_n, au_scroll, au_on, au_mic_avail)
                        if aid >= 0 {
                            let act = tidebar.panel_audio.decode_action(aid)
                            if act.kind == tidebar.panel_audio.ACT_CLOSE {
                                sm_close = true
                            } else if act.kind == tidebar.panel_audio.ACT_MIC_TOGGLE {
                                if au_mic_avail != 0 {
                                    let target = if au_mic_muted > 0 { 0 } else { 1 }
                                    if tidebar.bridge_na.Native.mic_set_mute(target) != 0 {
                                        au_mic_muted = tidebar.bridge_na.Native.mic_muted()
                                    }
                                }
                            } else if act.kind == tidebar.panel_audio.ACT_OUT_PREV || act.kind == tidebar.panel_audio.ACT_OUT_NEXT {
                                if au_on > 1 && tidebar.bridge_na.Native.output_switch_supported() != 0 {
                                    let d = if act.kind == tidebar.panel_audio.ACT_OUT_NEXT { 1 } else { au_on - 1 }
                                    let base = if au_out_sel < 0 { 0 } else { au_out_sel }
                                    let nxt = (base + d) % au_on
                                    if tidebar.bridge_na.Native.output_set_default(nxt) != 0 {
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
```

（若 integrator 还没接 S5 的 `panel_id == 12` 块，直接按上面整块粘贴即可；`M` 键静音选中行逻辑不变。）

---

## 4. `src/quick_ext.blood` — X-08 扩展磁贴纯模型

`namespace tidebar.quick_ext`，无 bridge 依赖。9 个磁贴（id 0..8，稳定顺序）：

| id | 常量 | 标题 | 副标题（`tile_subtitle(id, mic_muted, dark_is_dark)`） | 动作 `tile_action_kind` | `tile_uri` |
|---|---|---|---|---|---|
| 0 | `QE_MIC_MUTE` | 麦克风静音 | `mic_muted > 0` → `开`，否则 `关` | `QEA_MIC_TOGGLE` (1) | `""` |
| 1 | `QE_AUDIO_MIX` | 音频混音器 | `每应用音量` | `QEA_OPEN_PANEL_AUDIO` (2) | `""` |
| 2 | `QE_OUTPUT_SWITCH` | 输出设备 | `切换输出设备` | `QEA_CYCLE_OUTPUT` (3) | `ms-settings:sound`（不支持切换时的回退） |
| 3 | `QE_WIFI_SETTINGS` | Wi-Fi 设置 | `系统设置` | `QEA_OPEN_SETTINGS_URI` (4) | `ms-settings:network-wifi` |
| 4 | `QE_BT_SETTINGS` | 蓝牙配对 | `系统设置` | `QEA_OPEN_SETTINGS_URI` (4) | `ms-settings:bluetooth` |
| 5 | `QE_DARK_TOGGLE` | 深色模式 | `dark_is_dark > 0` → `当前：深色`，否则 `当前：浅色` | `QEA_CYCLE_DARK` (5) | `""` |
| 6 | `QE_COLOR_PICKER` | 屏幕取色 | `屏幕取色` | `QEA_EYEDROPPER` (6) | `""` |
| 7 | `QE_NIGHT_LIGHT` | 夜灯 | `系统设置`（诚实：只开系统设置页） | `QEA_OPEN_SETTINGS_URI` (4) | `ms-settings:nightlight` |
| 8 | `QE_ACCESS_SETTINGS` | 辅助功能 | `系统设置`（诚实：只开系统设置页） | `QEA_OPEN_SETTINGS_URI` (4) | `ms-settings:easeofaccess` |

其它纯函数：`tile_count() = 9`、`tile_valid(id)`、`action_uri(id)`（= `tile_uri`）、`tile_panel_id(id)`（仅 `QE_AUDIO_MIX` → `12`）。
未知 id 全部软失败：标题/副标题/uri 为 `""`，动作 `QEA_NONE`(0)，panel 0。13 条单元测试（`blood test -k quick_ext` 全绿）。

### 4.1 宿主分发建议（`main.blood` 片段，可加在 `run_app` 前的 helper 区）

```blood
// X-08 extended quick tiles: dispatch one tile id. Returns 1 when a panel switch was
// requested (caller sets panel_id = tile_panel_id(id)), 0 otherwise.
priv fn quick_ext_run(id: i32, mut dark_ov: i32) -> i32 needs { tidebar.bridge_na.Native, tidebar.bridge_launcher.Native, tidebar.bridge.Win, std.mem.Arena } {
    let k = tidebar.quick_ext.tile_action_kind(id)
    if k == tidebar.quick_ext.QEA_OPEN_PANEL_AUDIO {
        return tidebar.quick_ext.tile_panel_id(id)
    }
    if k == tidebar.quick_ext.QEA_MIC_TOGGLE {
        let m = tidebar.bridge_na.Native.mic_muted()
        if m >= 0 { let _ = tidebar.bridge_na.Native.mic_set_mute(if m > 0 { 0 } else { 1 }) }
    } else if k == tidebar.quick_ext.QEA_CYCLE_OUTPUT {
        let oc = tidebar.bridge_na.Native.output_count()
        if oc > 1 && tidebar.bridge_na.Native.output_switch_supported() != 0 {
            let cur = tidebar.bridge_na.Native.output_default()
            let base = if cur < 0 { 0 } else { cur }
            let _ = tidebar.bridge_na.Native.output_set_default((base + 1) % oc)
        } else {
            let _ = tidebar.bridge_launcher.open_url(tidebar.quick_ext.tile_uri(id))
        }
    } else if k == tidebar.quick_ext.QEA_OPEN_SETTINGS_URI {
        let _ = tidebar.bridge_launcher.open_url(tidebar.quick_ext.tile_uri(id))
    } else if k == tidebar.quick_ext.QEA_CYCLE_DARK {
        dark_ov = if dark_ov == 1 { 2 } else { 1 }
    } else if k == tidebar.quick_ext.QEA_EYEDROPPER {
        let _ = tidebar.bridge.Win.pick_screen_color()
    }
    0
}
```

### 4.2 接线方式（二选一，推荐 A）

**A（最干净，零新 UI 风险，本轮推荐）**：`quick_ext` 先作为纯模型交付，不在本轮硬塞进 `panel_quick`/`panel_audio`（避免改 `panel_quick.blood` 与 `panel_audio` 再次变签名）。宿主只需保留 `quick_ext_run` helper 供后续 Quick 扩展行/设置页调用；或把其中 3 个动作分别挂到现有菜单（例如「面板与工具」外新增顶级项 `深色模式切换`/`麦克风静音` 由 `cmd` 分发，`cmd` 段 292–309 归 Hub，需与 Hub 协调分配后再用，本轮**不**抢占）。

**B（音频面板页脚快捷按钮，需要 integrator 在 `panel_audio` 之后加一次小改）**：页脚当前只画提示文字；如需直接把 `quick_ext` 磁贴放进音频面板，需再扩一次 `draw2` 签名（加磁贴行），不推荐在交付前做。
若只想给音频面板页脚加 2 个快捷动作（不改签名也可用 `decode_action` 新增 id，例如 250/251 → `ACT_...`），同样需要改 `panel_audio`；当前版本**未**加入，保持 S5b 范围稳定。

**结论**：按 A 接 `quick_ext_run` 即可满足 X-08「扩展磁贴模型 + 动作映射」；UI 展示留给下一轮 Quick 扩展行（模型已就绪，测试 13 条）。

---

## 5. 回归与文件清单

- 修改：`win/net_audio.cpp`（+`tb_na_mic_*` 5 个导出、+`tb_na_output_set_default`、`switch_output_impl` 复用）、`src/net_audio_bridge.blood`（+6 声明）、`src/panel_audio.blood`（+药丸 id 240、`hit2`/`draw2`、旧签名包装不变、+2 测试）、`tools/probe_audio.cpp`（`--readonly` 与可逆自测、恢复校验）、`tools/verify-audio.py`（mic/output_switch 断言，19 项）。
- 新建：`src/quick_ext.blood`（13 测试）、`tools/verify-audio-mic.py`（9 项）。
- 未改任何共享文件；`package.blood`/`main.blood`/`comp_host.cpp`/`verify-panels.py` 接线仍按 S5 契约 + 本契约 §1–4。
- 验证数字见 status：`E:/CodingXM/Tidebar/.collab/prd-wave/status/s5b-ext-audio.md`。
