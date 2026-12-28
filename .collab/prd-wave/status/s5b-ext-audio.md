# S5b — 麦克风静音 + 默认输出切换 + X-08 扩展磁贴模型

状态：**DONE**（2026-12-29 约 03:10），基线 `1f3542f`（合并后的 main），分支 `TryWorld2026/s5-audio-net`，commit 见文末。

## 交付 / 文件
- 修改 `win/net_audio.cpp`：
  - 麦克风（eCapture）：`tb_na_mic_avail()`、`tb_na_mic_vol()`（0..100/-1）、`tb_na_mic_muted()`（0/1/-1）、`tb_na_mic_set_mute(on)`（SetMute + 回读校验）、`tb_na_mic_set_vol(pct)`（夹取 + 回读校验）；`IMMDeviceEnumerator::GetDefaultAudioEndpoint(eCapture, eConsole)` → `Activate(IAudioEndpointVolume)`；无麦克风诚实返回 0/-1。
  - 输出：`tb_na_output_set_default(i)`（与 `tb_na_output_switch` 共用 `switch_output_impl`：缓存 device id → `IPolicyConfig::SetDefaultEndpoint` Console/Multimedia/Communications → 回读 `GetDefaultAudioEndpoint` 比对 → 更新 `is_default` 缓存；越界/空 id 返回 0）。
- 修改 `src/net_audio_bridge.blood`：追加 `output_set_default` + `mic_avail/mic_vol/mic_muted/mic_set_mute/mic_set_vol` 6 个声明。
- 修改 `src/panel_audio.blood`：
  - **旧 `hit`/`draw` 签名与行为完全不变**（S5 接线兼容）；新增 `hit2(x,y,n,scroll,out_n,mic_avail)`、`draw2(..., master_vol, mic_avail, mic_muted, sel, scroll, hover)`；header 麦克风药丸 `ID_MIC_MUTE = 240` → `ACT_MIC_TOGGLE (=8)`，几何 `MIC_X=292, MIC_Y=15, MIC_W=90, MIC_H=26`（不移动任何既有元素）；+2 测试（共 15）。
  - 输出切换行沿用既有 230/231 `ACT_OUT_PREV/NEXT`，宿主改调 `output_set_default` 即可。
- 新建 `src/quick_ext.blood`：`tidebar.quick_ext` 纯模型（无 bridge 依赖）：9 个 X-08 磁贴（`QE_MIC_MUTE/QE_AUDIO_MIX/QE_OUTPUT_SWITCH/QE_WIFI_SETTINGS/QE_BT_SETTINGS/QE_DARK_TOGGLE/QE_COLOR_PICKER/QE_NIGHT_LIGHT/QE_ACCESS_SETTINGS`）、动作枚举（`QEA_MIC_TOGGLE=1, QEA_OPEN_PANEL_AUDIO=2, QEA_CYCLE_OUTPUT=3, QEA_OPEN_SETTINGS_URI=4, QEA_CYCLE_DARK=5, QEA_EYEDROPPER=6`）、`tile_count/tile_valid/tile_title/tile_subtitle/tile_action_kind/tile_uri/action_uri/tile_panel_id`；夜灯/辅助功能/Wi-Fi/蓝牙副标题诚实写「系统设置」（只打开系统设置页）；13 条测试。
- 修改 `tools/probe_audio.cpp`：新增 `--readonly` 开关；默认可逆自测（记录原值→翻转/切换→回读→**总是恢复原值**→断言 `restored=1`）；输出切换在 ≥2 端点时切到另一端点再切回，本机 1 端点时验证幂等自切 + 越界返回 0。
- 修改 `tools/verify-audio.py`：加入麦克风/输出切换断言（19 项）；新建 `tools/verify-audio-mic.py`（9 项，独立构建同一探针，日志 `docs/verify/m2/verify-audio-mic.log`）。
- 契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-S5B-EXT-AUDIO.md`（bridge 新函数、panel_audio 新签名 + main.blood 增量接线片段、quick_ext API 表 + `quick_ext_run` 分发 helper、接线方案 A/B）；`CONTRACT-S5-AUDIO.md` 末尾已加 S5b 指针。

## 验证结果（最后一次编辑后实跑）
- `python tools/verify-audio.py` → **PASS 19/19**（`docs/verify/m2/verify-audio.log`）：
  - `mic avail=1 vol=97 muted=0`；`mic_test tested=1 orig=0 target=1 toggle_set=1 toggle_read=1 restore_set=1 restore_read=0 end=0 restored=1` → **麦克风静音翻转生效并已恢复为原值 0（未静音）**；
  - `output_switch_test tested=0 endpoints=1 self_set=1 self_default=0 invalid=0 restored=1` → 本机仅 1 个活跃输出端点，验证幂等自切成功、越界返回 0、默认状态不变；**≥2 端点分支代码已实现并带回读/恢复校验，但本机无第二端点，无法实测，诚实记录**；
  - 会话 3 个 / 输出「扬声器 (Realtek(R) Audio)」/ Wi-Fi 1 网卡 1 已连接 / 边界全过。
- `python tools/verify-audio-mic.py` → **PASS 9/9**（同上数字，`docs/verify/m2/verify-audio-mic.log`）。
- `blood check` → `ok: check`。
- `blood test -k panel_audio` → **15/15 passed**。
- `blood test -k quick_ext` → **13/13 passed**。
- 全量 `blood test` → 见下方补充（受协调者 CPU 静默窗 03:06 后执行）。

## 诚实边界
- 本机只有 1 个输出端点：默认输出「切换另一设备再切回」路径未能在本机实测；幂等自切 + 越界 + 状态不变已验证，切换代码与 S5 已验证 `switch_supported=1` 的 `IPolicyConfig` 同一实现。
- `quick_ext` 本轮只交付纯模型 + 测试（推荐方案 A）；未改 `panel_quick.blood` / 未给 `panel_audio` 再变签名来做磁贴 UI，接线片段见契约 §4.1。
- 探针不调 `WlanScan`/`WlanConnect`/`WlanSetProfile`，不改任何应用音量。

## 全量测试补记
- 全量 `blood test`（CPU 静默窗后 03:11 实跑）：**510/510 passed**（基线 495 + panel_audio 新增 2 + quick_ext 13）。

## Commit
- 分支 `TryWorld2026/s5-audio-net`：`aab97466fd`（parent `1f3542f`），仅含 7 个自有文件；未 push、未 merge main。
