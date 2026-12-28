# X-04 Spike — 硬件音量键接管与 Windows 11 原生音量 OSD 抑制（M3）

- **日期**: 2026-12-29T03:18:33
- **机器**: Windows-11-10.0.26300-SP0 · AMD64 · build 10.0.26300 · 普通非管理员用户会话
- **探针**: `tools/probe_volume_osd.cpp`（自包含 Win32 C++20，不启动 Tidebar、不写文件、不改系统持久设置；进入时读取默认渲染端点音量的 scalar + mute，退出前无条件恢复并读回断言）。
- **驱动脚本**: `tools/verify-volume-osd.py`（MSVC 编译 → 运行 → 解析 stdout → 生成本报告）
- **编译命令**:
  ```
  cl /nologo /std:c++20 /O2 /EHsc /utf-8 "C:\Users\18225\orca\workspaces\Tidebar\b2-code-spike\tools\probe_volume_osd.cpp" /Fe:"D:\18225\Temp\tidebar-volosd-uj1farzj\probe_volume_osd.exe" /Fo:"D:\18225\Temp\tidebar-volosd-uj1farzj\\" /link ole32.lib user32.lib uuid.lib
  ```

## 1. 探针做了什么

1. 在专用消息循环线程安装 `WH_KEYBOARD_LL`（与 `win/hotkeys.cpp` 同结构）：`g_swallow != 0` 且 `vk ∈ {VK_VOLUME_UP, VK_VOLUME_DOWN, VK_VOLUME_MUTE}` 时吞掉 keydown 与 keyup，并通过 `PostThreadMessage` 把被吞事件交给主线程；主线程收到后调用 `IAudioEndpointVolume::SetMasterVolumeLevelScalar(±0.02)`。
2. **A 组基线**（`g_swallow=0`）：`SendInput` 按一次 `VK_VOLUME_DOWN`，在 800 ms 内每 ~8 ms `EnumWindows` 记录新出现的可见顶层窗口（类名、标题、进程名），判断原生 OSD 是否弹出；随后 `SetMasterVolumeLevelScalar` 恢复原音量。
3. 至少等待 2 s（并等待基线 OSD 窗口消失，最长 5 s）后进入 **B 组**（`g_swallow=1`）：`SendInput` 按一次 `VK_VOLUME_UP`，钩子吞键后由探针自己调音量；观测 1500 ms 内是否有原生 OSD 窗口、以及系统音量是否只按探针的增量变化；随后恢复原音量。
4. 退出前再次恢复原音量 + 静音状态并读回校验；两组总时长 < 15 s。

## 2. 关键原始输出（stdout 逐字，已剔除仅用于构建的日志）

```
probe_volume_osd: X-04 M3 spike (WH_KEYBOARD_LL swallow vs Windows 11 volume OSD)
orig_scalar=0.140 orig_mute=0
hook_ok=1
group=A swallow=0 vk=VK_VOLUME_DOWN duration_ms=800 send_ok=1
groupA_vol_before=0.140 groupA_vol_after=0.120 groupA_delta=-0.020 groupA_osd_windows=0
baseline_osd=0
groupA_restore=1
group=B swallow=1 vk=VK_VOLUME_UP duration_ms=1500 send_ok=1
our_adjust vk=0xAF delta=0.020 from=0.140 to=0.160 ok=1
groupB_vol_before=0.140 groupB_vol_after=0.160 groupB_expected_delta=0.020 groupB_actual_delta=0.020 groupB_native_extra=-0.000 groupB_osd_windows=0
swallowed_down=1 swallowed_up=1 our_adjust_count=1
suppressed_osd=0
our_audio_changed=1
restored=1 orig_scalar=0.140 final_scalar=0.140 orig_mute=0 final_mute=0
elapsed_ms=4938
```


## 3. 判定字段

| 字段 | 值 | 说明 |
|---|---|---|
| `baseline_osd` | `0` | A 组（未吞键）是否观测到原生 OSD 窗口 |
| `suppressed_osd` | `0` | B 组（钩子吞键 + 自调 Core Audio）是否仍观测到 OSD 窗口 |
| `our_audio_changed` | `1` | B 组系统音量是否只按探针的 ±0.02 增量变化（`groupB_actual_delta=0.020`，`native_extra=-0.000`） |
| `restored` | `1` | 退出前音量/静音是否恢复成功（`0.140` → `0.140`，mute `0` → `0`） |
| `groupA_delta` | `-0.020` | A 组注入音量键后系统实际音量变化（证明 SendInput 键被系统处理） |
| 钩子吞键计数 | down=`1` up=`1`，自调次数 `1` | B 组 LL 钩子与探针音频路径的工作证据 |
| `elapsed_ms` | `4938` | 探针总耗时（要求 < 15000 ms） |

## 4. 观测到的窗口

测试窗口期内未观测到任何新出现的可见顶层窗口。

## 5. 结论

**结论：观测受干扰 / 无法判定原生 OSD 抑制（音量键接管 + Core Audio 自调已验证：受限可用）**

基线组送入了 VK_VOLUME_DOWN，系统音量确实变化（groupA_delta=-0.020），证明注入的硬件音量键被系统处理；但 800 ms（及额外诊断 1.5 s）内没有观测到任何新的可见顶层 OSD 窗口（本机 ShellExperienceHost 无顶层窗口、无新窗口属主），因此无法判定原生 OSD 是否出现，也就无法判定 LL 钩子能否抑制它。B 组钩子成功吞掉音量键（swallowed_down=1 / swallowed_up=1），探针自调 ±0.02 精确生效（our_audio_changed=1），且退出前后音量已恢复。当前桌面同时存在其他并行的 GUI 测试进程（例如其他 PRD worker 的 tidebar.exe 窗口），属于不安静的受干扰会话。

### M3 判定口径（原生可用 / 受限可用 / 不可行）

- 本轮为 **观测受干扰 / 无法判定 OSD 抑制**；其中「硬件音量键被 LL 钩子吞掉 + 探针自调 Core Audio」已实测可用（受限可用），但「原生 OSD 抑制」未得到有效验证。
- 因此不得把「接管后不弹系统 OSD」当作已验证能力宣发或写死为默认承诺。

### Tidebar 接入建议

本轮不得声称「原生 OSD 已被抑制」：推荐默认保留系统 OSD 默认行为（不吞硬件音量键），胶囊仅在检测到音量变化时被动显示音量条；若实现接管开关，默认关闭并标为实验性，如实提示原生 OSD 可能仍会弹出（blood-bar 式保留系统默认交互）。待安静会话（无其他并行 GUI 测试与第三方 OSD 工具）复测基线组能稳定观测到原生 OSD 后，再锁定是否承诺抑制。

## 6. 局限与未验证 / 诚实说明

- **基线未观测到原生 OSD 的原因未定**：本机 build 26300 上 `SendInput` 音量键确实改变了系统音量（`groupA_delta=-0.020`），但 `EnumWindows` 未发现任何新的可见顶层窗口；可能原因包括本机/该 Windows 版本的原生 OSD 未通过新顶层窗口暴露、系统或第三方音频/热键工具（本机存在 Lenovo FnHotkeyUtility / Realtek 等后台进程）接管了 OSD、或本轮会话被其他并行 PRD worker 的 GUI 进程干扰。未修改任何系统设置/注册表/服务，也未注入 Shell 或使用未公开接口。
- **观测方法局限**：只用 `EnumWindows` + `IsWindowVisible`（按 PRD Spike 要求），不做屏幕像素比对；若某系统版本把 OSD 渲染在既有窗口内部或无常驻 HWND 的合成层上，本探针无法观测。
- **只测了默认渲染端点**（`eRender`/`eConsole`）主音量，未测每应用音量、静音键 `VK_VOLUME_MUTE`、多显示器/独占模式、蓝牙/USB 耳机切换。
- **注入方式**：`SendInput` 合成键，不等同于真实硬件 HID 音量键（例如键盘 Fn 行可能走厂商驱动）；真实硬件键下 OSD 行为可能不同，需在安静物理会话复测。
- **干扰**：测试期间同一桌面有其他 PRD 并行 worker 的 `tidebar.exe` / 探针进程在运行（本轮窗口观测期内未捕获到它们的新窗口，但外部诊断可见其存在），本报告已如实标注「观测受干扰」，未伪造 `baseline_osd=1` 或抑制成功。

