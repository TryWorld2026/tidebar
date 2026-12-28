# G6 托盘宿主 + C-04 通知权限 Spike — 进度 (omp / g6-tray-host)

> 基线：`main@37268a0`。分支工作树 `C:/Users/18225/orca/workspaces/Tidebar/g6-tray-host`。
> 文件名按最终 roster 用 `status/omp-tray.md`（旧名 `codex-tray.md` 未创建）。

## 状态：全部完成（待协调者合并）

- [x] 必读材料（BOARD / CONTRACT-TRAY / tray.md / ENGINEERING-NOTES / 参考代码）
- [x] `win/tray_host.cpp` — 10 个 `tb_tray_*` 导出（avail/refresh/count/kind/name/rect/rect4/invoke/overflow_open/overflow_close）
- [x] `package.blood` — 仅 `c_sources` 追加 `win/tray_host.cpp`（libs 未改，`__uuidof` 不依赖 uuid.lib）
- [x] `src/tray.blood` — 纯模型 + 11 条 `tray ...` 测试
- [x] `src/tray_host_bridge.blood` — `tidebar.bridge_tray.Native` 声明（未接线）
- [x] `tools/tray_probe.cpp` + `tools/verify-tray.py`
- [x] `tools/probe_notify.cpp` + `docs/verify/spikes/notify.md`
- [x] `CONTRACT-TRAY.md` §5「最终 API 契约」
- [x] 验证 + commit

## 验证结果（最终代码，最后一次编辑之后）

- `blood check` → `ok: check`（exit 0）
- `blood test -k tray` → picked 11 / executed 11 / passed 11 / failed 0
- `blood test` → picked 355 / executed 355 / passed 355 / failed 0
- `blood build -o dist/tidebar.exe` → `ok: built tidebar.main.main -> dist/tidebar.exe`；dumpbin：导出 10 个 `tb_tray_*`；依赖表无 `MSVCP*`/`VCRUNTIME*`（仅系统 DLL + api-ms-win-crt-*）
- `python tools/verify-tray.py` → 20/20 PASS；日志 `docs/verify/m2/verify-tray.log`（注意 `.gitignore` 含 `*.log`，日志在磁盘但不入 git —— 与仓库现状一致：`git ls-files docs/verify | grep .log` 为 0）
- `tools/probe_notify.cpp`（MSVC 14.44 + SDK 10.0.26100.0 cppwinrt）→ 输出见 `docs/verify/spikes/notify.md`

## 关键决定 / 实现备注

1. **可见区按钮搜索范围**：Win11 26300 上 `SystemTrayIcon` 按钮不在 `TrayNotifyWnd` pane 下（实测 `FindAll` 在 `TrayNotifyWnd` 下返回 0），所以直接在 `Shell_TrayWnd` 根上 `FindAll`（2 次：`autoid=SystemTrayIcon`、`autoid=NotifyItemIcon`）。
2. **溢出 rect 要等打开动画**：flyout 打开动画期间按钮 rect 被裁剪（y=48/h=41），稳定后才 60×60（如 `2131,73,60,60`）。`refresh()` 用「首图标 rect 连续两次采样一致（25 ms 间隔）」判定稳定（kSettleWaitMs=450）。
3. **关闭逻辑**：`!was_open` 时必关（即使 `overflow_open_impl` 超时返回 0 而 flyout 稍后才出现——用 `!was_open` 而不是 `opened_by_us` 判定，避免残留打开）；关闭失败 30 ms 后重试一次。原本已打开则保持打开。
4. **溢出 invoke 必须先等打开动画结束**：动画中途 Invoke 虽返回 S_OK，但点击落在动画位移后的坐标/可能丢点击（verify 第一轮观测到 result=1 但 fixture 无回调）；稳定后 Invoke 收到真实 `WM_LBUTTONDOWN/UP + NIN_SELECT`（图标 id 正确，坐标 = 图标中心）。Invoke 后等 40 ms 再关闭（kClickSettleMs）。
5. **耗时（实测本机）**：冷 `refresh()` 0.78–0.94 s（打开动画 ~250 ms + 关闭动画 ~250 ms 是 Explorer 固有）；flyout 已开时 ~0.15–0.2 s；溢出 invoke ~0.6–0.65 s；可见按钮 invoke ~0.15 s；`open-overflow` ~50–200 ms；`close-overflow` ~250–420 ms。新图标刚注册时观测到一次 UIA provider 阻塞导致 list 5.5 s（一次性）→ 文档建议调用方节流、不要放渲染帧。
6. **GUID**：MSVC/clang-cl 用 `__uuidof(CUIAutomation)`/`__uuidof(IUIAutomation)`（Blood 链接无 uuid.lib）；MinGW probe 用 `libuuid` 的 `CLSID_/IID_` 符号。`tray_host.cpp` 无 C++ stdlib 依赖（只用 Win32/COM + 固定数组），两套编译器都能编。
7. **bridge 声明**：Blood 侧 `rect` 用 `rect4(i, mut out: [u8])`（16 字节 f32×4），避免 `mut x: f32` 之类的标量出参 FFI 未验证写法；C 侧仍保留契约里的 `tb_tray_rect(i, float*...)`。
8. **probe `invoke <i>` 自动 refresh**：probe 每次调用是新进程，缓存在进程内；`invoke` 在 `tb_tray_count()<=0` 时先 `refresh()`（打印 `refreshed=N`）。

## C-04 结论摘要（详见 docs/verify/spikes/notify.md）

- 本机（未打包普通权限会话）`UserNotificationListener::Current().GetAccessStatus()` = **Allowed (1)**，无需 manifest；`GetNotificationsAsync(Toast)` ~180 ms 返回 7 条（app 显示名、title、body 文本元素、CreationTime）。
- `wpndatabase.db` 只读可打开（`GENERIC_READ` + share RW/Delete；SQLite 3，page 4096，1 MiB + 3 MB WAL）；不推荐作为实现路径。
- `--request`（RequestAccessAsync 超时 8 s + 1.5 s 后发一次 Esc 关闭未决弹窗）已实现；因状态已是 Allowed 未触发弹窗，`Unspecified` 首次授权路径未实机验证。
- 建议：`win/notify_host.cpp`（C++/WinRT，同 `win/media.cpp` 写法，`windowsapp` 已在 libs）+ `tb_notify_*`。

## 问题 / 风险（交接协调者）

- 冷 `refresh()` 0.8 s（偶发数秒）无法再降：跨进程 UIA 调用无调用方超时；Wave 2.5 若不能接受 UI 线程一次性卡顿，需 worker 线程 + 异步结果（宿主 `g_uia` 目前非线程安全，需加锁或限定单线程）。
- 溢出 invoke 期间 Explorer flyout 会短暂弹出；若 Tidebar 弹层仍置顶可能抢焦点导致 flyout 自动关闭（未做 Tidebar 内实测，因为本次不接 main.blood）——契约建议先关 Tidebar popup 再 invoke。
- 可见区 pinned 第三方图标（kind 2）、系统按钮 Invoke 的实际后果：未实机验证。
