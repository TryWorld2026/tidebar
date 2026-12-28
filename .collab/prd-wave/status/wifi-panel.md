# Wi-Fi 列表可视化面板（`src/panel_wifi.blood`，D-02 / X-08）

状态：**DONE**（2026-12-29），基线 `main` @ `f3f3eb7`，提交见文末（仅 `src/panel_wifi.blood`，新文件）。

## 交付
- 新建 `src/panel_wifi.blood`（`namespace tidebar.panel_wifi`，W=420/H=500，`panel_id=18`，菜单 `cmd=317` 顶级 `Wi-Fi 网络…`，不进「面板与工具」）：
  - 纯绘制/命中/动作解析模块，**不调用任何 bridge**（`needs` 仅 `tidebar.bridge.Win` + `std.mem.Arena`）；数据由宿主传 `names: Vec<str>, signals: Vec<i32>, secured: Vec<i32>, connected: Vec<i32>, scroll, hover`。
  - 顶部：标题 `Wi-Fi 网络` + `刷新列表` 药丸（id `10`）+ 关闭 ×（id `210`）。
  - 列表：最多 7 行（行高 50，可滚 `scroll`），每行：3 弧扇形信号图标（`arc`，已连接 `p.accent`、强 `>=60` `p.text`、弱 `p.dim`，未点亮弧用 40α 轨道；段数 `signal_segments`: -1→0 / <40→1 / 40..69→2 / >=70→3）+ SSID（`fit_text` 截断，列宽 180）+ 加密小锁（`arc` 锁梁 + `rr` 锁体）+ 状态文字（`已连接` accent / 加密未连只画锁 / 开放 `p.dim`）+ 右侧信号百分比（`—` 当 -1）；已连接行 accent 淡底+1px accent 描边，hover `30α` 抬升。
  - 行点击 id = `100 + screen_row`（100..106）；`hit` 先按钮（10 → 210 → 20）后行；`hit_scrolled(x,y,count,scroll)` 支持滚动视口，`hit(x,y,count)` 为 scroll=0 便捷版；边界半开。
  - 动作码 `WA_NONE=0, WA_REFRESH=1, WA_OPEN_SETTINGS=2, WA_CLOSE=3, WA_PICK_NET=4`；`click_action(id)`、`pick_row(id)`、`row_id(r)`。
  - 空态：圆底信号图标 + `未发现可用 Wi-Fi 网络` + 提示；底部主按钮 id `20`（accent 实心，`p.on_accent` 文字）`打开 Windows Wi-Fi 设置以连接/输密码` + 诚实说明行（`只读列表 · 密码输入在 Windows Wi-Fi 面板完成`；滚动时显示可见窗口 `第 a–b 项 / 共 n 个 · 密码在 Windows 面板输入`）。
  - 滚动纯函数：`clamp_scroll` / `visible_rows` / `scroll_for`。
- 15 条测试：几何全在面板内互不重叠（含行内部列不重叠）、按钮命中与优先级、行 id/count 限制/边界半开与相邻连续性、`click_action` 全映射、id 区间不相交、`signal_segments` 单调、`signal_color`（已连接/强弱/dark+light palette）、`signal_text` 夹取、`row_status`/`row_shows_lock`、空态控件仍活、滚动窗口与 clamp/`scroll_for`/`hit_scrolled` 映射、footer 滚动文案、palette token、SSID `fit_text` 截断。
- 契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-WIFI-PANEL.md`：comp_host.cpp 顶级菜单 `AppendMenuW(m, MF_STRING, 317, L"Wi-Fi 网络…");`（紧跟「面板与工具」之后；verify-panels/verify-x02 无顶级顺序断言，无需改脚本）；main.blood 的 `wifi_snapshot()` helper、`wf_*` 状态、`cmd == 317` 打开、`panel_id == 18` 点击/滚轮分支、`pan_vis == 18` 绘制分支（均给整段可粘贴代码）；`bridge_na` Wi-Fi 真实 API（`wifi_refresh/wifi_count/wifi_ssid/wifi_signal(0..100)/wifi_secured/wifi_connected/wifi_scan`）；Quick Wi-Fi 磁贴跳转本面板的可选建议。

## 验证（最后一次编辑后实跑）
- `blood check` → `ok: check`。
- `blood test -k panel_wifi` → **15/15 passed**。
- 契约补丁实测：`ovnfs new --name wifi-patch` 仓库外副本套用契约 §2（含 `provide { tidebar.bridge_na.Native }` + `run_app` needs）→ `blood check` `ok: check`；`ovnfs rm wifi-patch` 已清理（未提交、未推送）。
- 未运行 `tidebar.exe`、未做 Tidebar GUI verify、未 `taskkill`；未改动任何用户系统状态（纯 Blood 模块，无 bridge 调用）。

## Commit
- 分支 `TryWorld2026/s5-audio-net`：follow-up commit（仅 `src/panel_wifi.blood`；parent `f3f3eb7`）；未 push、未 merge main。

- Commit: `7336a98603`（parent `f3f3eb7`），仅 `src/panel_wifi.blood`。
