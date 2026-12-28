你是 Tidebar PRD 冲刺的子工作树 worker（B5 托盘增强）。仓库 Tidebar（Blood 0.0.25 + C++20，MIT），基线 `main@7886c88`（先 `git log -1` 确认，未改前不符则 `git reset --hard 7886c88`）。
铁律：只改你名下文件；绝不 push/merge main；**禁止运行 `tidebar.exe`、禁止 GUI verify、禁止 `taskkill`（你的托盘验证只能用独立 `tray_fixture.exe` + 独立 `tray_probe.exe` 通过 UIA 测试，不启动 Tidebar）**；绝不移动用户真实鼠标（右键测试用消息/受控方式，见下）。验证用 `blood check`、`blood test -k tray`（全量 `blood test` 交付前一次）、以及 `python tools/verify-tray.py`（独立探针，确认脚本里不启动 `tidebar.exe`）。

# B5 托盘增强：真实图标位图 + 右键菜单转发 + 稳定性（D-03 / X-09 / M6）
状态文件：`E:/CodingXM/Tidebar/.collab/prd-wave/status/b5-tray-plus.md`（绝对路径写主工作树共享目录）
契约文件：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-B5-TRAY.md`

## 你的文件（只允许这些）
- `win/tray_host.cpp`（修改）
- `win/content.cpp`（**只在文件末尾追加新函数与必要缓存**，绝不动任何现有函数）
- `src/tray_host_bridge.blood`（修改：新增 extern 声明）
- `src/tray.blood`（修改：补充纯逻辑，不破坏现有 API 和 11 条测试）
- `src/panel_tray.blood`（修改：补充真实图标支持 + 右键提示 + 新测试；保持 `main.blood` 当前调用的所有 public 签名可用——先读 `main.blood` 的 `panel_id == 10` 绘制/点击/打开分支确认它调用 `panel_tray` 哪些函数）
- `tools/tray_probe.cpp`（修改：加子命令）
- `tools/verify-tray.py`（修改/扩展：保持原有 20 项断言通过并新增断言）
禁止改 `package.blood`（不要加新 TU——全部加在现有 TU 上）、`src/main.blood`、`win/native.h`。

## 先读代码（必须）
1. `win/tray_host.cpp` 现状（10 个 `tb_tray_*` 导出、Entry 缓存结构、溢出枚举与 `refresh` 的 flyout 打开/稳定/关闭流程、UIA `Invoke` 实现）与 `docs/verify/spikes/tray.md`；
2. `win/content.cpp` 里 `vis-start` 刚加的 **`tb_l_icon` / `cached_icon` / `create_icon_bitmap` / `SurfaceMap`**（读文件末尾 100 行学习现成图标位图缓存与绘制模式——你的 `tb_tray_icon` 照它写，几行就能画到当前面板 surface 11！）；在 `win/tray_host.cpp` 非匿名命名空间导出 `extern "C" __declspec(dllexport) int64_t tb_tray_hicon(int32_t i)` 返回 `HICON` 地址（与 `tb_l_hicon` 一样返回地址整数，`content.cpp` 里 `extern "C" int64_t tb_tray_hicon(int index);` 声明后 reinterpret_cast）。
3. `src/main.blood` 里 `panel_id == 10` 的 `open cmd 290` / `draw` / `click` 分支（只读）以及 `src/panel_tray.blood` 当前 API。

## 交付 1：真实托盘图标位图（零注入，从屏幕像素合成 HICON）
思路（简单可靠、不注入 Explorer）：
- 在 `tray_host.cpp` `refresh()` 流程里，当溢出 flyout **已打开且图标 rect 已稳定**（现有代码已等待 rect 稳定）时、关闭 flyout **之前**：对每个溢出图标 `i` 取其屏幕物理像素中心周围正方形区域（例如从 cell `rect` 居中裁 `24×24` 或按 DPI `32×32` 物理像素；注意溢出图标 cell 是 60×60 物理像素，里面真实图标约 24×24 居中——按 `rect` 中心取 `min(rect.w, 36)` 物理像素宽高的正方形，避免把 cell 灰底或邻近图标裁进来；为去底，把接近透明外圈/背景色的像素保留也可直接保留圆角底，Smooth/blood-bar 托盘图标在圆底上也自然）用 `GetDC(NULL)` + `CreateCompatibleDC` + 创建 32bpp BGRA top-down DIB Section + `BitBlt(..., SRCCOPY)` 把屏幕该方块拷下来 → 用这个 32bpp 像素构造 mask + `CreateIconIndirect` 创建 `HICON`（或直接给 `content.cpp` 缓存 HICON；**注意 flyout 有透明背景色**，最简单直接裁成正方形画在 16 圆角底里即可，诚实是「从 Explorer 溢出截图提取的真实图标像素」）。
- 对**可见区系统/任务栏按钮**（kind 1）：它们的 rect 是整条按钮（宽 36–81、高 48 物理像素），同样取 rect 中心 `min(h, 36)` 物理像素正方形截图合成 HICON（例如音量喇叭、网络图标能截出来！如果截出来不理想可在测试里检查非空像素多样性，不强求每个都完美）。若截图全为纯单色/全透明 → 记 `icon_hicon = 0` 降级用首字母圆标。
- 清理旧 `HICON`（`DestroyIcon`）在每次 `refresh` 重建缓存时与进程退出前；记录 `entry.icon = hicon`；`tb_tray_hicon(i)` 越界返回 0。
- `win/content.cpp` 末尾加 `tb_tray_icon(int index, float cx, float cy, float size)`：HICON 缓存数组（大小 64，按 `index` + HICON 值变化刷新 bitmap，参考 `draw_sw_icon`/`tb_l_icon` 写法），`SurfaceMap m(cx, cy)` 后 `m.dc->DrawBitmap(...)`。

## 交付 2：右键激活（真实触发右键菜单回调，不永久移动用户光标）
- 新导出 `int32_t tb_tray_invoke_right(int32_t i)`：
  - 对可见区按钮（kind 1/2）：不能简单乱点屏幕（可见区 UIA rect 就在屏幕上）→ 保存当前光标位置 `GetCursorPos`，临时 `SetCursorPos(center_x, center_y)` → `mouse_event(MOUSEEVENTF_RIGHTDOWN/UP)` → 恢复光标位置。注意：托盘可见按钮一般直接响应右键坐标 `WM_CONTEXTMENU`。
  - 对溢出图标（kind 0）：溢出 flyout 若关着需先打开并等动画稳定（复用现有 `invoke` 的定位逻辑）→ 把光标移到该图标屏幕 rect 中心 → 右键 down/up → 等 80ms → **不要强行立刻关闭 flyout**（右键菜单弹出后点别处会自动收 flyout，或者主程序收到菜单后处理；probe 测试验证完 fixture 收到 `WM_CONTEXTMENU` 后由测试清理关闭菜单 `Esc` 与 flyout）→ 恢复光标位置。若 UIA `LegacyIAccessiblePattern::DoDefaultAction` 不支持右键，可尝试 `PostMessage` 不可取（跨进程 XAML），鼠标右键方案最真。
  - 在 `tools/tray_probe.cpp` 加 `invoke-right <i>` 子命令；`tools/verify-tray.py` 用 `tools/tray_fixture.cpp`（**只读别改 fixture 源码**，看 fixture 是否记录 `WM_CONTEXTMENU` —— 读 fixture 源码确认：若 fixture 日志记录 `WM_CONTEXTMENU` 事件名则直接断言日志出现 `WM_CONTEXTMENU`；若 fixture 只在 `--click --right` 模式下模拟则改用真实 UIA 触发并检查 stdout 回调日志含 `WM_RBUTTONDOWN`/`WM_CONTEXTMENU`/`NIN_SELECT` 等真实回调——读 fixture 源码看 `WM_RBUTTONUP`/`WM_CONTEXTMENU` 有没有写日志再写断言！）。**只在运行 `verify-tray.py` 的几秒内动光标并立即恢复**，保证测试间隔跑（整个 verify 在 <15s 内跑完）。
  - 原有 20 项断言必须全部保留通过，加 ≥ 4 项新断言（图标 HICON 非空计数 >0、至少一个溢出 fixture 图标有图标像素、`panel_tray` 图标绘制 API 可用等纯代码/探针断言）。

## 交付 3：`src/panel_tray.blood` + bridge 更新
- `src/tray_host_bridge.blood`：新增 `fn icon(i: i32, cx: f32, cy: f32, size: f32) = "tb_tray_icon"`（返回 void）与 `fn invoke_right(i: i32) -> i32 = "tb_tray_invoke_right"`（服务名 `tidebar.bridge_tray.Native` 不变，`main.blood` 已 provide）。
- `src/panel_tray.blood`：因为 `main.blood` 目前没有 provide 额外新 service（`bridge_tray` 已 provide！**注意**：`panel_tray.draw` 若调 `bridge_tray.Native.icon`，`draw` 需 `needs { tidebar.bridge_tray.Native }`，而 `main.blood` 调用 `draw` 处 `draw_frame`/`run_app` 的 `needs` 里有没有 `tidebar.bridge_tray.Native`？读 `main.blood` 检查——如果调用方 `needs` 不含 `bridge_tray.Native` 会 `blood check` 失败！**两种做法**：A) 把 `icon` 画函数放在独立包装 `draw_icon_at(...)` 供 main 在已有 needs 的地方调，但 main 的 needs 也要加；B) 最简单：在 `panel_tray.blood` 新增 `draw_ex(..., draw_icons: bool)` 或新 `draw2` 带 `needs { tidebar.bridge_tray.Native, tidebar.bridge.Win, std.mem.Arena }`，**旧 `draw` 签名保持原样不带新 needs**（旧 `draw` 仍画字母圆标），契约让 integrator 在 `main.blood` 调用处把旧 `draw` 换成 `draw2` 并给调用函数 `needs` 加 `bridge_tray.Native`（`main()` 已 provide，只需 `needs` 一行！）——选 B，保证工作树里 `blood check` 直接通过）。
- `draw2`：每个 cell 若对应 index 有真实图标则调 `tidebar.bridge_tray.Native.icon(orig_idx, cx, cy, size)` 画真实图标（圆形柔底衬底），fallback 字母标；行/格双击或右键动作在契约说明（宿主收到鼠标右键事件 `ev.kind == 7` 时调用 `invoke_right` 不关面板或先收面板）。保留原有纯函数与测试并新增 ≥ 5 条测试（draw2 调用映射纯函数、icon 存在判断、右键 id 编码）。

## 验证与交付
- `blood check` ok、`blood test -k tray` 全绿、全量 `blood test` 绿；`python tools/verify-tray.py` 全过（≥ 24/24，原 20 + 新 ≥4），确认 `verify-tray.py` **没有**启动 `tidebar.exe`。若有真键盘 `Esc` 清理菜单，使用 `keybd_event` 后立即清理，测试结束恢复光标且没有残留 popup（测试脚本结束时确保关闭 fixture 和飞出的菜单：向 fixture 窗口 post `WM_CLOSE` 前先发一次 Esc）。
- 写 `CONTRACT-B5-TRAY.md`：新增 FFI 签名、`panel_tray` 新旧 draw 签名差异与 `main.blood` 精确替换片段（open cmd 290 处如需 `invoke_right` 接右键 `ev.kind == 7` 的代码片段也给出）、图标提取方式与已知限制。commit 你的文件，worker_done 简明回报。目标 40 分钟内。
