# B2 — C-05 验证码识别 + X-04 音量 OSD Spike（状态）

- Worker: b2-code-spike / task_5cba930bef74 / dispatch ctx_dc40722aea35
- Worktree: `C:\Users\18225\orca\workspaces\Tidebar\b2-code-spike`（`TryWorld2026/b2-code-spike`）
- 基线：`7886c88`（入树 HEAD 为 `73c9baa`，仅 `.collab/` 文档；未改任何现有文件）
- 契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-B2-CODE-SPIKE.md`（已写）

## 已完成

- [x] `src/verify_code.blood` — `tidebar.verify_code` 纯模型（`find_code` / `Dedup`/`should_push` /
      `format_spaced` / `copy_payload`）+ 31 tests；`blood check` ok，`blood test -k verify_code` 31/31 全绿。
      纯内存零落盘零日志（仅 `std.text`，无 fs/log/ffi）。
- [x] `tools/probe_volume_osd.cpp` — 自包含 Win32 探针：WH_KEYBOARD_LL 吞音量三键 + PostThreadMessage
      主线程自调 `IAudioEndpointVolume±0.02`；RAII + 退出前恢复并读回；A 基线 800ms / B 抑制 1500ms /
      间隔 ≥2s；实测总时长 4.9–5.1s；stdout 含 `baseline_osd/suppressed_osd/our_audio_changed/restored`。
- [x] `tools/verify-volume-osd.py` — MSVC(`vcvars64.bat` + `cl`, link ole32/user32/uuid) 编译 → 运行 →
      断言 exit 0 / restored=1 / 三判定字段 / elapsed<15s / 钩子吞键与自调一致 → 写报告。
      `python tools/verify-volume-osd.py` → **exit 0，10/10 checks passed**。
- [x] `docs/verify/spikes/vol-osd.md` — 实测报告（6964 bytes，含日期/机器/编译命令/原始日志/判定字段/
      窗口观测/结论/接入建议/局限）；已由脚本生成。
- [x] `CONTRACT-B2-CODE-SPIKE.md` — API、`main.blood` 片段（含 `pill.blood` 精确签名 `event_new` /
      `pill_push` / `KIND_CODE`，已用临时 test 验证可编译）、隐私红线、剪贴板自动复制边界、Spike 结论与接入建议。
- [x] 全量 `blood test` 一次绿：`picked=513 executed=513 passed=513 failed=0`（2026-12-29 03:21，exit 0）
- [x] commit 4 个新文件：`dd47c07 feat(c05+x04): verification-code model (zero-disk) + volume OSD M3 spike probe & report`
- [x] 契约/状态文件已更新；未 push、未 merge、未改现有文件

## Spike 实测结论（一句话）

`baseline_osd=0 suppressed_osd=0 our_audio_changed=1 restored=1`（`orig_scalar=0.140→final=0.140`，mute 0→0，
`elapsed_ms≈5000`）：**硬件音量键被 LL 钩子吞掉 + 探针自调 Core Audio ±0.02 已验证可用（受限可用）；原生 OSD
抑制本轮「观测受干扰 / 无法判定」**——A 组注入 `VK_VOLUME_DOWN` 使系统音量 `-0.020` 证明键被系统处理，但
800ms（另做诊断 1.5s）内 `EnumWindows` 未发现任何新可见顶层 OSD 窗口（ShellExperienceHost 无顶层窗口，桌面
有其他 worker 的 tidebar.exe 干扰）。报告如实写「观测受干扰」，未伪造成功；建议默认保留系统 OSD 默认行为、
接管开关默认关闭/标实验性，待安静会话复测。

## 备注 / 诚实边界

- 探针运行前后已恢复音量/静音（`0.140 / mute=0`）；诊断阶段曾临时改动音量，已恢复回原始 `0.140 / unmute`。
- 测试数据用合成号码；未运行 `tidebar.exe`、未 GUI verify、未 taskkill、未改系统持久状态。
