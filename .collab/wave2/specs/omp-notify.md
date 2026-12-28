# C-04 通知中心（follow-up · owner: omp · 同一工作树 g6-tray-host）

> 你的托盘交付已验收（da3edb1，verify-tray 20/20，Spike 结论 Allowed/7 toasts 可读）。
> 这是紧接着的第二个任务：把 **C-04 通知中心** 做成可集成的完整切片（新文件，不碰 main.blood）。
> 工作树与分支沿用 `C:/Users/18225/orca/workspaces/Tidebar/g6-tray-host`（分支 `TryWorld2026/g6-tray-host`）：
> **在 da3edb1 之上新增一个独立 commit**（不要 amend/rebase da3edb1，方便协调者按需 cherry-pick）。
> 共享文件：`E:/CodingXM/Tidebar/.collab/wave2/status/omp-notify.md`、新建 `E:/CodingXM/Tidebar/.collab/wave2/CONTRACT-NOTIFY.md`。

## 1. 目标（PRD C-04：通知中心与历史）

按 `docs/verify/spikes/notify.md` §4 的实现建议落地：

### A. `win/notify_host.cpp`（新独立 TU，C ABI `tb_notify_*`，WinRT UserNotificationListener）
- 照 `win/media.cpp` 的 C++/WinRT 写法（`#include <winrt/Windows.UI.Notifications.h>` + `<winrt/Windows.UI.Notifications.Management.h>` + `winrt/base.h`、`ensure_winrt()`、`_HAS_CXX20=0` 包 `<chrono>`、捕获 `winrt::hresult_error`，绝不跨 C 边界抛异常）；加入 `package.blood` c_sources（顺带确认有 `win/notify_host.cpp`；`windowsapp` 已在 libs）。
- 导出（可微调，最终写进 CONTRACT-NOTIFY.md）：
```c
int32_t tb_notify_avail(void);                    // Current() 可用 = 1
int32_t tb_notify_status(void);                   // 0 Unspecified, 1 Allowed, 2 Denied, -1 unavailable（GetAccessStatus，缓存/即时读）
int32_t tb_notify_request_access(void);           // 仅 Unspecified 有意义：启动/轮询 RequestAccessAsync 一次（非阻塞或带短超时；失败/超时安全返回当前状态；不要弹窗死等）
int32_t tb_notify_poll(void);                     // GetNotificationsAsync(Toast) 刷新缓存（~180ms；同步可接受，由调用方在打开面板时调一次）；返回条数 0..=32
int32_t tb_notify_count(void);
int32_t tb_notify_app(int32_t i, uint8_t* out, size_t cap);    // UTF-8 字节数（与 tb_media_title 同约定）
int32_t tb_notify_title(int32_t i, uint8_t* out, size_t cap);
int32_t tb_notify_body(int32_t i, uint8_t* out, size_t cap);
int64_t tb_notify_time_ms(int32_t i);             // Unix 毫秒（CreationTime 1601→Unix）
int32_t tb_notify_id(int32_t i);                  // 该通知的 Notification.Id（用于单条清除；无则 0）
int32_t tb_notify_clear_one(int32_t i);           // RemoveNotificationAsync(Id)（best-effort，成功 1；注意缓存失效/重 poll）
int32_t tb_notify_clear_all(void);                // ClearNotificationsAsync()（best-effort 1）
int32_t tb_notify_open_settings(void);            // ShellExecute "ms-settings:notifications"（降级路径）
```
- 约束：列表缓存按 `i` 索引；文本 UTF-8 输出缓冲安全截断；`Status=Unspecified/Denied` 时 `poll` 返回 0 不崩；`avail` 不可用时全部安全降级；不写盘、不写日志正文（隐私红线：通知正文只在内存）；`clear_one/clear_all` 失败要安全返回 0。
- 若 `Notification.Id()` / `RemoveNotificationAsync` / `ClearNotificationsAsync` 在 SDK 头中签名不同，按实际 SDK 调整并在契约说明；编译不过时先保底 list/status/settings，再逐项补 clear，如实报告。

### B. `src/notify.blood`（namespace `tidebar.notify`，纯模型 + 测试）
- 结构：`NotifyItem { app: str, title: str, body: str, time_ms: i64 }`（字符串按值；注意 Blood `Copy` 限制）；工具：
  - `relative_time(now_ms: i64, time_ms: i64) -> str`：`刚刚` / `N 分钟前` / `N 小时前` / `昨天` / `M月D日`（测试边界：负值/0/59 秒/60 秒/59 分/60 分/24h/跨天）。
  - 截断助手（CJK 宽度感知，参考 `tray.blood` 的 truncate 风格或 `panel_home.fit_text`——不要 import 其它 panel，模块自包含）。
  - 列表选取/分页/滚动（如 `visible(items, scroll, rows)`、`clamp_scroll`、`move_sel`）与计数标签。
  - 应用色/首字母（如 `app_monogram(app) -> str`：首字母大写或 CJK 首字）。
  - 测试 ≥ 10 条 `test "notify ..."`。

### C. `src/notify_bridge.blood`（namespace `tidebar.bridge_notify`）
- `extern service Native { ... }` 按 A 的最终 C ABI 声明（字符串 out-buffer 用 `mut out: [u8]`；`time_ms` 用 `i64`）。不接线。

### D. `src/panel_notify.blood`（Smooth 风格通知中心面板 + 测试）
- 尺寸建议 `W = 460.0`、`H = 500.0`（可微调；写进契约）；纯 draw/hit/click + 状态参数（不调 bridge；数据由宿主传入；`status`、`items`、`sel`、`scroll`、`dnd_visual` 等）。
- 视觉（Smooth 风格）：标题行「通知」+ 计数徽标；右上「清除全部」小按钮（有通知时）及关闭 ×；列表行（最多 6 行）：圆角行底 `p.tile`/`with_alpha(p.text,14)`、左侧应用首字母圆标（accent 淡底）、应用名 + 相对时间小字、标题（13–14 semibold `p.text` 截断）、正文摘要 1–2 行 `p.dim` 截断、右侧 × 单条清除（命中半径 ≥10）；选中/悬停描边（如有 hover 参数可加）；底部提示行（「点击应用打开／× 清除单条」等）；滚动条可选。
- 空态/降级（**诚实**）：
  - `status == 1 (Allowed)` 且 0 条：居中柔和空态「暂无通知」。
  - `status == 0 (Unspecified)`：说明「Tidebar 需要读取通知的权限」+ 主按钮「授权读取通知」 (id 300) + 次按钮「打开 Windows 通知设置」 (id 310)。
  - `status == 2 (Denied)`：说明「通知读取已被系统拒绝」+「打开 Windows 通知设置」按钮 (id 310)。
  - `status == -1`：不可用提示 + 设置入口。
- 元素 id 契约（建议）：`100..105` 行 × 关闭；`200` 清除全部；`300` 授权；`310` 打开系统通知设置；`400..405` 行点击（宿主可打开对应应用/无操作先 no-op）；行/× 的 hit 注意先判 ×。
- `draw(px, py, p, status, items: Vec<NotifyItem>, hover: i32, scroll: i32)`（可加 `sel`）；`hit(x, y, count) -> i32` 纯几何；`click(id, ...)` 对本地状态（如滚动/选中）可直接改，宿主动作返回 id（参考 Home/panel_tray 风格）。测试 ≥ 10 条 `test "panel_notify ..."`：布局全在面板内、hit（×/行/清除全部/授权/设置）、空态分支、截断、相对时间与 app_monogram。

### E. 验证
- `tools/notify_probe.cpp`（独立小 exe，直接编译含 `win/notify_host.cpp` 或 CLI 调 `dist/tidebar.exe`? 独立 exe 最稳）：`status` / `list`（打印 status、count、app 名、title 截断 20 字、时间；**不打印完整正文**）→ 证明 `tb_notify_*` 与 Spike 结果一致（Allowed、count≈7、poll ~200ms 内）；不调用 clear_all / open_settings（避免破坏用户 Action Center/弹系统设置）。
- `tools/verify-notify.py`：编译 probe → 运行 `list` → 断言 status ∈ {0,1,2,-1}、若 status==1 则 count>=0 且字段非空可读；记录到 `docs/verify/m2/verify-notify.log`（不落正文）。再跑 `blood test -k notify`、`-k panel_notify`、`blood test` 全量、`blood check`、`blood build -o dist/tidebar.exe`（确认 `tb_notify_*` 已导出且 PE 仍无 VCRUNTIME/MSVCP 导入）。
- `CONTRACT-NOTIFY.md`：最终 API（`tb_notify_*` 精确签名/单位/语义、`notify.blood` / `panel_notify.blood` API、id 表）、main.blood 接线步骤（建议 panel_id = 11、cmd 291「通知中心」→ `panel_w/h = panel_notify.W/H`；打开时 `tb_notify_poll()` 一次（可延迟/异步优化留注）；点击映射：× → `clear_one(i)` 后重新 `poll`；清除全部 → `clear_all()` 再 `poll`；授权 → `request_access()`（非阻塞/轮询）；设置 → `open_settings()`；`status` 缓存）、comp_host 菜单追加一行建议、verify-panels 期望尺寸、隐私说明、未验证项（Unspecified 同意流程等）。
- `docs/verify/m2/` 下无需 GUI 截图（面板未接线）；集成后由 integrator 截图。
- 提交：`git add <你的新文件> package.blood && git commit -m "feat(notify): C-04 notification host + model + panel (unwired)"`（在 da3edb1 之上）；更新 `status/omp-notify.md`；最终回复简明（commit、文件、测试/探针数字、限制）。

## 2. 约束
- 只改/新建：`win/notify_host.cpp`、`src/notify.blood`、`src/notify_bridge.blood`、`src/panel_notify.blood`、`tools/notify_probe.cpp`、`tools/verify-notify.py`、`docs/verify/m2/verify-notify.log`、`package.blood`（仅 c_sources 追加 notify TU）；以及共享的 `CONTRACT-NOTIFY.md`、`status/omp-notify.md`。
- 不碰 `main.blood`、`comp_host.cpp`、`native.h`、已有 `win/*.cpp`、`src/panel_home.blood`、`src/panel_tray` 相关、`docs/PRD-STATUS.md`（集成阶段统一更新）。
- 不要启动 `dist/tidebar.exe`（GUI 正被 G3 的实机验证占用）；探针 exe 独立运行即可。
- 隐私：通知正文绝不写日志/文件；探针输出只打 app + title 截断 + 时间。
