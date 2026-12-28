# Tidebar 展示素材（Showcase）

由 `tools/capture-showcase.py` 无人值守采集的展示级截图与动效 GIF。

> 当前状态：Wave 2.5 集成期间按协调者指令只先提交采集脚本与本说明；`*.png` / `*.gif` 产物将在 Home / 托盘 / 通知接线与 G3 面板弹簧进入 `main` 并由 lead 构建 `dist/tidebar.exe` 后，由 lead 在独占桌面的环境下运行脚本统一生成并提交。

## 生成方式

先确保当前工作树已构建 `dist/tidebar.exe`（脚本不负责 `blood build`），并关闭其它正在运行的 Tidebar（单实例互斥锁会让第二次启动直接退出）：

```bash
python tools/capture-showcase.py                 # 全量采集（默认输出到本目录）
python tools/capture-showcase.py --fast          # 快速重跑：更短等待、更少 GIF 帧
python tools/capture-showcase.py --only home,quick,gif
python tools/capture-showcase.py --only bar,alt-tab
python tools/capture-showcase.py --out docs/verify/showcase
```

要求：Python 3 + Pillow（`pip install pillow`）、`clang++` 或 `g++`（编译 `tools/dummy_window.cpp` 生成 4 个 dummy 应用窗口）、可用的 `dist/tidebar.exe`。

脚本行为与隔离：

- 备份 `%APPDATA%\Tidebar` 与 `%LOCALAPPDATA%\Tidebar`（notes / screentime 等），以 `--reset` + `TIDEBAR_NO_IMPORT=1` + `TIDEBAR_TEST_CLASS=DockProbeWindowClass` + `TIDEBAR_TEST_KEYS=1` 启动干净配置；结束（含异常）在 `finally` 中关闭自己启动的 Tidebar、清理 dummy 进程与临时目录，并恢复用户配置（同时避免把用户本地便签/截图数据带进展示图）。
- 只清理本工作树 `dist/tidebar.exe` 与本次 dummy 进程（按路径 / PID），不会 `taskkill /IM tidebar.exe` 误杀其它工作树的实例；若检测到其它 `tidebar.exe` 正在运行（单实例互斥锁），会在改动任何配置之前直接报错退出。
- 采集期间会铺一张生成的全屏深色渐变壁纸（静态位图窗口，位于 topmost 的 Tidebar 之下）以呈现玻璃质感；结束后自动销毁。
- `--only` 场景名：`bar-rest, bar-hover, home-panel, quick-panel, start-panel, clipboard-panel, media-panel, ai-panel, alt-tab, gif`；别名 `bar`、`panels`、`gif`、`all`，面板场景可省略 `-panel` 后缀。
- 退出码：任一场景 FAIL 时为 1；SKIP（例如当前构建的「面板与工具」子菜单缺少某项、Alt+Tab 未触发）不计为失败。

## 产物清单（运行后生成）

| 文件 | 内容 |
| --- | --- |
| `bar-rest.png` | bar 静置全景（4 个 dummy 应用槽 + 时钟 + 桌面按钮 + 系统信息胶囊），带壁纸留白 |
| `bar-hover.png` | 鼠标悬停在应用图标上（hover pill / 放大） |
| `home-panel.png` | 「主页 / 待办与便签」面板 + 下方 bar（对标 Smooth `dark.jpg` 构图） |
| `quick-panel.png` | 快捷设置面板 |
| `start-panel.png` | 开始菜单面板 |
| `clipboard-panel.png` | 剪贴板历史面板 |
| `media-panel.png` | 媒体控制面板 |
| `ai-panel.png` | AI 用量面板 |
| `alt-tab.png` | Alt+Tab 实时缩略图切换器（`TIDEBAR_TEST_KEYS=1` 按键注入，失败则 SKIP） |
| `panel-spring.gif` | 面板打开弹簧动画序列（`capture_spring_sequence()`：打开面板后每 ~40ms 抓 1 帧、默认 18 帧 + 静置起始帧，`duration=80ms`、`loop=0`、宽 ≤ 1100px）。**仅当检测到窗口中间几何帧（G3 弹簧已接线）时生成**；无弹簧的基线会 SKIP 并提示 |
| `tidebar-showcase.gif` | bar 悬停巡检序列（指针滑入应用槽 → hover 放大/胶囊 → 停留触发实时预览 → 切换到相邻应用 → 离开复位），始终生成，作为无 G3 弹簧时的动效兜底 |

GIF 使用全帧共享调色板并 `optimize=True`；若单文件仍超过 9 MB，会自动降宽/减帧重存（1100→960→800px，24→16→14 帧）。
