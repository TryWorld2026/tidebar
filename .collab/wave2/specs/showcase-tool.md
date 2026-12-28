你是 Tidebar Wave 2.5 的「展示采集工具」worker（Claude Code，独立子工作树）。你的任务：写一个可重复运行、无人值守的展示级截图 + 动效 GIF 采集脚本 `tools/capture-showcase.py`，先针对当前基线的 Tidebar 跑通，证明脚本可靠并产出第一版展示素材。协调者随后会在 Home/托盘/通知接线完成后让你（或自己）重跑一遍出最终素材。

## 严格文件边界（单写者；只拥有以下新文件/目录）
- 新建 `tools/capture-showcase.py`
- 新建目录 `docs/verify/showcase/` 及其产物（png/gif）
- 可写共享状态文件 `E:/CodingXM/Tidebar/.collab/wave2/status/showcase-tool.md`
**不要改任何其它文件**（尤其 `src/*`、`win/*`、`package.blood`、`tools/verify-*.py`、`docs/PRD-STATUS.md`、`README*`）。不 push、不合并 main。

## 先读（学习现有自动化与截图工具）
1. `tools/verify-panels.py`（如何用 `importlib` 复用 `verify-x02.py` / `verify-taskbar.py` 的辅助对象 X、V、u，菜单自动化如何打开面板、关闭面板、读窗口 rect、找 dummy、截图像素；PIL `ImageGrab` 用法；`CFG_DIR` 与 `--reset` 隔离配置）。
2. `tools/verify-x02.py`、`tools/verify-taskbar.py`（理解 `V`/`X`/`u` 提供哪些函数：start_tidebar、菜单、post mouse、dock menu 打开、close、dummy 编译等——读代码确认）。
3. `src/layout.blood` 的 `panel_frame`（或运行态 GetWindowRect）以计算面板在屏幕上的物理像素 rect（窗口 client 原点：用 `ClientToScreen` 或参考现有 verify 的换算；150% DPI 注意物理像素 vs DIP，参考 `verify-taskbar.py` 里 `scale` 的处理）。

## 脚本要求：`tools/capture-showcase.py`
1. 运行真实 `dist/tidebar.exe`（若不存在先报错并退出；脚本不负责 blood build）。独立临时配置：参考 `verify-panels.py` 如何备份/设置 `%APPDATA%\Tidebar`（`--reset` + 必要环境变量 `TIDEBAR_NO_IMPORT=1`、`TIDEBAR_TEST_CLASS`、`TIDEBAR_TEST_KEYS=1`），并在 finally 中恢复/清理，不污染用户配置。用 `SetProcessDPIAware` 保证截图像素对齐。
2. 启动若干 dummy 窗口（复用 `tools/dummy_window.cpp`，参考 `verify-taskbar.py`/`verify-x01.py` 的 dummy 启动，命名友好，比如「Notepad」「Explorer」「Music」——不过 dummy 标题就是窗名，直接起 4-6 个像真实应用的 dummy 窗口标题），截图后清理 dummy 进程。
3. 采集以下场景（每一步等动画/绘制稳定后再截；用 `ImageGrab.grab(bbox=...)` 截窗口区域，带少量桌面背景 padding 让玻璃质感可见——参考现有 `m1` 截图裁剪方式）：
   - `bar-rest.png`：bar 静置全景（含系统信息胶囊、时钟、桌面按钮），可带桌面背景上下文。
   - `bar-hover.png`：鼠标悬停在某个应用图标或时钟上（触发 hover pill/放大）后截图。
   - `home-panel.png`：打开「主页 / 待办与便签」面板，截完整面板 + 下方 bar（对标 Smooth `dark.jpg` 构图：面板在上方、bar 在下方）。
   - `quick-panel.png`、`start-panel.png`、`clipboard-panel.png`、`media-panel.png`、`ai-panel.png`：分别打开对应面板截图（`面板与工具` 菜单项参考 `verify-panels.py` 的 `ITEMS`）。若某菜单项在当前基线不存在，跳过并打印 SKIP（脚本不要崩）。
   - `alt-tab.png`：若 `TIDEBAR_TEST_KEYS=1` 下可用现有 `verify-switcher.py` 的按键注入方式打开 Alt+Tab overlay（读 `tools/verify-switcher.py` 怎么发 Alt+Tab 并截图；复用它的函数最好），截实时缩略图切换器；失败则打印 SKIP 不崩。
   - 动效 GIF（`docs/verify/showcase/`）：当前基线没有面板弹簧（G3 未合），所以 GIF 可用「面板打开序列」或「bar hover 变化序列」录多帧生成 `tidebar-showcase.gif`（PIL 保存 GIF，`duration≈80ms`，`loop=0`）；用 `--fast` 选项支持以后快速重跑。代码里预留 `capture_spring_sequence()` 之类函数，若运行时有 G3 的 `verify-panel-motion` 或面板中间帧就采面板开合序列，没有就退化为面板打开/hover 序列并如实打印。GIF 宽度建议 ≤ 1100px（太大可用 `resize`），帧数 12–24 帧，文件大小控制在 ~2–5MB 内以便 README 加载。
4. CLI 参数：`--out <dir>`（默认仓库 `docs/verify/showcase`）、`--only a,b`（可选过滤场景）、`--fast`。每次结束清理 tidebar.exe / dummy；退出码：若有场景失败则打印失败摘要并返回非 0（SKIP 不算 FAIL）。
5. 先验证脚本在当前基线 `dist/tidebar.exe` 可跑通（当前 `dist/tidebar.exe` 是托盘 worker 合并前 build 的；它含 9 个面板 + Alt+Tab，足够验证脚本骨架）。注意：集成 worker 也在另一工作树跑它自己的 GUI 验证，可能短时间撞 GUI。因此：
   - 你的验证尝试限定在**尽量 2–3 次短跑**（脚本自己加快扫描间隔/减少无谓 sleep，单次全流程尽量 < 90s）；
   - 若发现偶发 `tidebar` 窗口找不到或超时（可能对方正在 taskkill），隔几秒重跑一次即可；**绝不 `taskkill /IM tidebar.exe` 后不重启直接交付**（结束前确认没有遗留你的进程）。可以记录到 status 文件说明你跑了几次、哪些场景 PASS/SKIP。
6. 在 `docs/verify/showcase/README.md`（允许在该目录内）写一句产物说明；写 `E:/CodingXM/Tidebar/.collab/wave2/status/showcase-tool.md` 汇报用法与限制。
7. 提交 `tools/capture-showcase.py` 和 `docs/verify/showcase/` 下产物（png/gif/README，注意根 `.gitignore` 忽略 `*.log` 不影响 png；GIF 可能较大若 >10MB 缩小尺寸/帧数）。然后 worker_done 简明汇报。

## 时间预算
目标 20–30 分钟内完成并提交；优先脚本可重复运行与零污染清理。
