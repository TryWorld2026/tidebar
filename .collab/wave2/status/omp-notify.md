# C-04 通知中心（follow-up）— 进度与交付 (omp / g6-tray-host)

> 工作树：`C:/Users/18225/orca/workspaces/Tidebar/g6-tray-host`，分支 `TryWorld2026/g6-tray-host`。
> 前一交付：`da3edb1`（G6 托盘，verify-tray 20/20）。本次在其之上新增独立 commit（不 amend/rebase）。
> 契约：`E:/CodingXM/Tidebar/.collab/wave2/CONTRACT-NOTIFY.md`。

## 状态：全部完成（未接线，待协调者合并 / Wave 2.5 接线）

- [x] `win/notify_host.cpp` — 13 个 `tb_notify_*` 导出（WinRT `UserNotificationListener`）
- [x] `package.blood` — 仅 `c_sources` 追加 `win/notify_host.cpp`（libs 未改）
- [x] `src/notify.blood` — 纯模型 + 12 条 `notify ...` 测试
- [x] `src/notify_bridge.blood` — `tidebar.bridge_notify.Native`（未接线）
- [x] `src/panel_notify.blood` — Smooth 风格面板（460×500）+ 10 条 `panel_notify ...` 测试
- [x] `tools/notify_probe.cpp` + `tools/verify-notify.py`
- [x] `docs/verify/m2/verify-notify.log`（`*.log` 被 .gitignore，磁盘有、不入 git）
- [x] `CONTRACT-NOTIFY.md` + 本 status + commit
- [x] commit：`feat(notify): C-04 notification host + model + panel (unwired)`（在 `da3edb1` 之上）

## 验证结果（最终代码，最后一次编辑之后）

- `blood test -k panel_notify` → picked 10 / passed 10 / failed 0
- `blood test -k notify` → picked 22 / passed 22 / failed 0（12 notify + 10 panel_notify）
- `blood check` → `ok: check`
- `blood test` 全量 → picked 377 / executed 377 / passed 377 / failed 0（基线 355 + 本次 22）
- `blood build -o dist/tidebar.exe` → `ok: built tidebar.main.main -> dist/tidebar.exe`；dumpbin 导出 13 个 `tb_notify_*`（app/avail/body/clear_all/clear_one/count/id/open_settings/poll/request_access/status/time_ms/title）；依赖表 `MSVCP|VCRUNTIME` 计数 0（仅系统 DLL + api-ms-win-*）
- `python tools/verify-notify.py` → **15/15 PASS**；探针实测：`avail=1`，`status=1 (Allowed)`，
  `poll_ms=422`（首次含 WinRT 初始化），`count=7`（Antigravity / magpie ×2 / Windows Hello ×2 / 腾讯视频 ×2；
  distinct_apps=4，distinct_ids=7），`time_ms` 为 Unix 毫秒、`id` 6xxx、`body_len` 4..131；
  边界探针 `invalid_app/title/body=-1/-1`、`invalid_time/id=0/0`。

## 关键实现决定

1. **SDK 事实**：`UserNotificationListener.ClearNotifications()` / `RemoveNotification(uint32_t)` 在 C++/WinRT 投影里是**同步**方法（无 `*Async`）；`UserNotification.Id()` 为通知中心 id（`RemoveNotification`/`tb_notify_id` 用），`Notification.Id()` 不用。契约 ABI 名保持 `tb_notify_clear_one/clear_all`，实现按同步 API + 未抛异常判定成功，成功后同步更新缓存（移除条目 / 清空）。
2. **request_access 状态机**：`0` = 进行中（重复调用返回 0、不重新弹窗）；`1/2` = 结算；`3` = 结算但仍 Unspecified（用户关掉对话框）；`-1` = 失败/不可用。仅 `status==0` 才真正调用 `RequestAccessAsync`；holder 泄漏到进程退出（C++/WinRT 对象禁 new）。`g_request` 在结算后清空 → 只允许之后显式（用户点击）再次请求，不会自动重试。
3. **缓存**：`kMaxItems=32`，`SRWLOCK` 保护；app 128 / title 256 / body 768 UTF-16 单元；body = 第 2..8 个文本元素空格连接；`tb_notify_poll` 在 `status != 1` 或 listener 不可用时清空缓存返回 0（不崩、不弹窗）。
4. **时间**：`CreationTime`（100ns 自 1601）→ Unix ms；`relative_time_tz(now_ms, time_ms, tz_min)` 按**本地日**判定 `刚刚/N 分钟前/N 小时前/昨天/M月D日`，tz 由 `tz_offset_min(tidebar.bridge.Win.local_minutes(), unix_now())` 得出；`relative_time(now, t)` = tz 0（UTC，纯测试基准）。
5. **app_color 溢出**：Blood 的 u32 运算是有检查的（溢出 trap），FNV 乘法溢出 → 改为 `(h*131 + byte) % 65521` 滚动哈希，测试覆盖确定性/色盘/分散度。
6. **面板 id**：遵循任务书 `panel_id = 11`、`cmd = 291`（`10` 留给托盘；`1..9` 已用；comp_host 菜单当前到 289）。`panel_notify` 行 id 用**屏幕行号**（100+r / 400+r，r 0..5），宿主以 `scroll + r` 映射到显示槽位再映射到缓存索引（`notify.newest_first`）。
7. **`shows_settings` 修正**：Unspecified（es==2）同时显示 300 主按钮与 310 次按钮，故 `shows_settings = es >= 2`；Denied（es==3）只有 BTN1 上的 310；Unavailable（es==4）只有 BTN2 上的 310。
8. **短列表不滚动**：`clamp_scroll` 对 total ≤ 6 恒为 0（测试按此对齐：部分行只在 count < 6 时出现下界）。

## 隐私

- 通知正文仅在 `notify_host.cpp` 的 `Entry` 缓存与面板内存；不写盘/不写日志。
- `notify_probe` / `verify-notify.py` 只打印 app、title 前 20 码点、time_ms、id、各字段字节长度；verify 断言日志不含 `body=` 文本。
- `docs/verify/m2/verify-notify.log`（磁盘，gitignored）含本机通知 app 名与标题前 20 字。

## 未验证 / 风险（交接协调者 / integrator）

- `Unspecified` 首次授权弹窗流程未实机验证（本机已 Allowed）；`--request` 等价逻辑在 `tb_notify_request_access`，集成后需在有真实弹窗的会话手测一次。
- `clear_one`/`clear_all`/`open_settings` 未在探针中调用（避免改动用户 Action Center / 弹设置窗口）；实现按 SDK 同步签名，需集成后手测移除效果。
- 面板未接线 → 无截图；外观/布局像素级验证留待 Wave 2.5 `verify-panels.py` + 截图。
- 探针实测数字（本机 2026-12-29）：`avail=1`、`status=1 (Allowed)`、`count=7`、`poll_ms=422`（首次含 WinRT init；后续 `-k` 轮询 ~180 ms 量级，与 Spike 一致）、distinct_apps=4、distinct_ids=7；`verify-notify.py` 15/15。
- 未订阅 `NotificationChanged`（新通知在面板已开期间不会自动出现；打开时 `poll()` 一次）。
- 行点击（400..405）打开应用仅为 id 契约，宿主侧动作未实现（可 no-op）。
- `tools/verify-notify.py` 需要 MSVC + SDK cppwinrt（自动定位 vswhere/BuildTools vcvars64 与 `Windows Kits\10\Include\10.0.*\cppwinrt`）。
