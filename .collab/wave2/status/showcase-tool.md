# 展示采集工具（showcase-tool）状态

- 工作树：`C:/Users/18225/orca/workspaces/Tidebar/showcase-tool`，分支 `TryWorld2026/showcase-tool`，基线 `7477038`。
- 交付文件（单写者边界内）：
  - `tools/capture-showcase.py`（新建）
  - `docs/verify/showcase/README.md`（新建；按协调者指令先提交说明，截图/GIF 由 lead 在集成完成后运行生成）
  - 本状态文件
- 状态：**代码已完成并提交（`98cbbf7 feat(tools): add unattended showcase capture script`，工作树干净）**；按协调者 23:4x 的 CODE-ONLY 指令，**未启动 `dist/tidebar.exe`、未跑任何 GUI verify、未 taskkill 任何进程**。仅做 `python -m py_compile tools/capture-showcase.py`、`python tools/capture-showcase.py --help`、`--only` 参数校验以及纯函数（`select_scenes` / `match_label` / `build_wallpaper` / `save_gif` 帧数与调色板 / CreateDIBSection 像素写入）的无窗口自测，全部通过。曾启动一个只读静态复核 workflow，因耗时过长已停止，未产生改动。

## 用法

```bash
# 在已构建 dist/tidebar.exe 的工作树根目录运行（先关闭其它正在运行的 Tidebar 实例）
python tools/capture-showcase.py
python tools/capture-showcase.py --fast
python tools/capture-showcase.py --only home,quick,gif
python tools/capture-showcase.py --only bar,alt-tab
python tools/capture-showcase.py --out docs/verify/showcase
```

依赖：Python 3 + Pillow、`clang++`/`g++`（编译 `tools/dummy_window.cpp`）、当前工作树 `dist/tidebar.exe`（脚本不负责 blood build）。

## 场景与产物

- `bar-rest.png`：bar 静置全景（4 个 dummy 应用：Notepad / Explorer / Music / Calendar + 时钟 + 桌面按钮 + 系统信息胶囊），带少量生成壁纸背景。
- `bar-hover.png`：指针悬停应用槽（hover pill / 放大；0.18–0.21s 内截取，避开 320ms 预览停留）。
- `home-panel.png`、`quick-panel.png`、`start-panel.png`、`clipboard-panel.png`、`media-panel.png`、`ai-panel.png`：通过右键时钟岛 → 「面板与工具」子菜单打开；窗口尺寸运行态自适应，不硬编码面板尺寸。菜单项缺失时打印 `SKIP`（非 FAIL）。
- `alt-tab.png`：复用 `verify-switcher.py` 的 `key_down/key_tap` 注入 Alt+Tab（`TIDEBAR_TEST_KEYS=1`），等待 overlay 高度 >300 DIP 后截图；未打开则 Esc/松开 Alt/恢复并 `SKIP`。
- `panel-spring.gif`：`capture_spring_sequence()` 在打开「主页」（缺失则「快捷设置」）后每 ~40ms 抓 1 帧，默认 18 帧（`--fast` 12 帧）+ 起始静置 bar 帧；通过窗口高度/宽度的中间几何帧数（≥2）判断 G3 面板弹簧是否生效。检测到则输出 `panel-spring.gif`（`duration=80ms`、`loop=0`、宽 ≤1100px，9MB 上限内自动降宽/减帧）；否则 SKIP 并删除可能过期的旧文件。注：当前 `main` 源码的 `main.blood` 尚未看到 G3 的 `pan_aw/pan_ah` 接线（`g3-panel-spring` 分支有 `52da197`），因此若 lead 构建时 G3 仍未接线会如实 SKIP。
- `tidebar-showcase.gif`：`capture_hover_sequence()` 始终生成的兜底动效——指针滑入 slot0（hover 放大/胶囊）→ 停留触发实时预览 → 滑到 slot1/slot2 → 离开复位；默认 22 帧（`--fast` 16 帧），同上 GIF 参数。

## 隔离与清理

- 启动前备份 `%APPDATA%\Tidebar` 与 `%LOCALAPPDATA%\Tidebar`（notes/screentime，防止用户私有数据进入展示图）；启动时 `--reset` + `TIDEBAR_NO_IMPORT=1` + `TIDEBAR_TEST_CLASS=DockProbeWindowClass` + `TIDEBAR_TEST_KEYS=1`；`finally` 中关闭自身 Tidebar（WM_CLOSE→超时 kill 自身 Popen）、终止 4 个 dummy、按自身 `dist/tidebar.exe` 路径清理残留窗口、销毁壁纸静态窗口、删除临时配置并恢复备份（恢复失败时保留临时备份并在日志提示路径）。
- 不执行 `taskkill /IM tidebar.exe`；只关闭本工作树 `dist/tidebar.exe` 路径对应的旧实例。若检测到其它 `tidebar.exe` 仍在运行（单实例互斥锁），会在清空/备份配置与启动 dummy **之前**打印明确 FAIL 并返回 1（需等对方结束再跑）。
- 采集期间会创建一个覆盖主屏的生成渐变壁纸窗口（静态位图，tool window，位于 topmost Tidebar 之下，用于玻璃采样与截图留白），结束即销毁；请独占桌面运行。
- 退出码：有 FAIL → 1（并打印 `FAILED scenes: ...`）；SKIP 不算 FAIL；`--only` 未知场景 → 2。

## 限制 / 待 lead 运行确认

1. 由于本轮未运行 GUI，壁纸视觉观感（`build_wallpaper` 深靛蓝渐变 + 3 个低亮度光斑）、静态位图窗口在真实桌面/DWM 下的呈现、以及 G3 弹簧帧采样节奏需在首次实跑时确认；若壁纸过亮/过暗可调 `build_wallpaper` 中 `tl/tr/bl/br` 与 `glows`。
2. `panel-spring.gif` 的检测依赖 G3 弹簧在 `main` / 构建产物中生效；若弹簧极快（<~40ms）或未接线会走 `tidebar-showcase.gif` 兜底。
3. `bar-hover.png` 在慢机上 0.21s 内若触发 320ms 预览停留，窗口会向上生长但 bar 贴底不变；裁切使用预先记录的 bar rect，因此截图仍只含 bar 区域。
4. Home 面板尺寸/菜单标签采用运行态读取与 `主页` 前缀匹配；`剪贴板历史` 兼容 `剪贴板` 前缀。若集成后菜单文案大改，`--only` 可单独重跑对应场景并据实 SKIP/FAIL。
5. `docs/verify/showcase/` 下 PNG/GIF 尚未生成（等 lead 在集成完成后运行脚本统一产出并提交）。
