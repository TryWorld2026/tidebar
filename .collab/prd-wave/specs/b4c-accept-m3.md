这是你（B4 系列工具 worker）的下一棒（同一工作树 `C:/Users/18225/orca/workspaces/Tidebar/b4-soak-release`）。你的安装/卸载器已合入 main。先 `git status` 确认干净，执行 `git merge main` 对齐最新 main（干净合并；若冲突只在 `.collab` 文件可直接取 theirs，绝不碰代码冲突因为你不改代码）。

# B4c：M3 四 Spike 汇总报告（PRD M3 硬门禁指定路径）+ 新增功能实机验收黑盒脚本 `tools/verify-prd-wave.py`
状态文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/status/b4c-accept-m3.md`
契约文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-B4C-ACCEPT-M3.md`

## 你的文件（只允许这些）
- 新建 `tools/make_m3_report.py` 与生成产物 `docs/verify/M3/spike-report.md`（注意目录是 `docs/verify/M3/` 大写 M3，PRD 原文写 `docs/verify/M3/spike-report.md`）
- 新建 `tools/verify-prd-wave.py`
禁止改任何 `src/`、`win/`、`package.blood`、`main.blood`、已有 `tools/verify-*.py` 或 `docs/PRD-STATUS.md`。

## 交付 A：M3 Spike 汇总报告（严格按 PRD M3 硬门禁）
读 `docs/PRD.md` M3 行（硬门禁原文：「输出 `docs/verify/M3/spike-report.md`：每项给出『原生可用 / 受限可用（附限制） / 不可行（附替代交互方案）』结论与实测日志；向用户逐项汇报并确认替代交互后锁定 D-02、D-03、C-04、X-04 最终验收口径，未经用户确认不得静默降级为仅打开设置页」）。
先读现有四份实测报告（都在仓库或主工作树里，用绝对路径读主工作树 `E:/CodingXM/Tidebar/docs/verify/spikes/` 下最新文件，确保 B2 刚写的 `vol-osd.md` 若已生成则读最新内容）：
1. `tray.md`（D-03 托盘托管 Spike）；
2. `sys-ext.md`（D-02 / X-08 硬件与接口实测：Wi-Fi/蓝牙/音量/电源/DDC 亮度结论）；
3. `notify.md`（C-04 `UserNotificationListener` 权限与读取 Spike）；
4. `vol-osd.md`（X-04 硬件音量键 OSD Spike —— B2 正在写；若你运行时 `E:/CodingXM/Tidebar/docs/verify/spikes/vol-osd.md` 已存在则完整读取总结；若还没生成，在你的 `make_m3_report.py` 里设计为**运行时读取四份源文件自动提取关键结论/原始证据段落**，先基于已有内容生成 `vol-osd` 小节写「待 vol-osd.md 实测数据更新（生成脚本会在源文件出现后自动纳入）」，这样 lead 在 B2 落地后只需跑一条 `python tools/make_m3_report.py` 就能自动重生成完整报告！）。
`make_m3_report.py` 必须确定性生成 `docs/verify/M3/spike-report.md`（读上述文件 → 汇总四项结论表（结论分类/实测证据/当前 Tidebar 实现状态/限制与降级方案/待用户确认的替代口径）+ 每项原始日志关键摘录 + PRD「未经用户确认不得静默降级为仅打开设置页」合规检查清单：指出当前哪些菜单项是「诚实跳转系统设置」并标为待用户确认锁定，而不是谎称用户已确认）。生成一次 `docs/verify/M3/spike-report.md` 提交（非空、结构清晰）。

## 交付 B：`tools/verify-prd-wave.py` — 本轮新接功能的实机黑盒验收套件
写一套**模块化、容错（未接线的项报 SKIP 而非 FAIL，接线后自动 PASS）**的实机黑盒脚本，供 lead 在每批集成完成后在安静桌面统一跑（**你自己绝对不要运行它启动 `tidebar.exe`**，只做 `py_compile` 与 `--selftest`（纯参数/逻辑自检，不启动 Tidebar））。
参考 `tools/verify-wave2-panels.py`（刚加的，读它学如何复用 `verify-x02.py` / `verify-panels.py` 辅助、点 Dock 菜单、发键盘/鼠标点击、测窗口 DIP 尺寸、截图到 `docs/verify/m2/`、最小化 Orca 包装）。
覆盖以下验收场景（每个写成独立 check 函数；若对应面板/菜单项/命令在当前运行版本里找不到菜单项或尺寸不出现时打印 `SKIP` 并继续，真正打开了但行为错误才 `FAIL`）：
1. **Home 待办持久化跨重启（PRD C-06 验收核心：Todo 本地 JSON 持久化）**：
   - 隔离配置环境（备份 `%APPDATA%\\Tidebar` 与 `%APPDATA%\\Tidebar\\home.json` 在 finally 恢复），用干净配置启动 `dist/tidebar.exe --reset`；
   - 若实现了持久化（通过检测 `%APPDATA%\\Tidebar\\home.json` 文件是否存在来判定该功能已接线——未接线则 `SKIP("home.json not written by build")`）：预写一个包含 2 个已知中文待办文本（用契约里 S1 `board_from_json` 的真实 JSON schema——去读 `src/home_store.blood` 在仓库里是否已合入，已合入就读它的 `board_to_json` 格式在 Python 生成匹配的 JSON！）的 `home.json` → 启动 Tidebar → 打开 Home 面板 → 截图断言待办文字区域非空/像素差 → 关闭并重启 Tidebar → 再打开 Home 断言持久化内容仍在（或读回 `home.json` 在勾选/添加后字段变化）→ 报告真实 PASS。脚本里注释写明依赖的 `home.json` 路径与 schema 来源。
2. **新面板打开与尺寸检查**（按菜单名打开，尺寸从仓库对应 `src/panel_*.blood` 正则解析 `pub const W/H` 动态计算窗口期望 DIP = `max(bar_w, W)+80` 宽、`56 + 60 + H + 12` 高——读 `layout.blood` 或 `verify-panels.py` 的窗口公式对齐）：若菜单「面板与工具」或顶级菜单里存在这些项则验证打开/关闭：
   - 「音频混音」或含「音量」/「混音」的菜单项（`panel_audio` W/H → 音频混音器面板打开与亮度像素、Esc 关闭）；
   - 「日历」/「月历」菜单项（`panel_calendar` → 月视图面板）；
   - 「Stash」或「暂存」菜单项（`panel_stash` → Stash 面板）；
   - 「系统详情」/「Top」菜单项（`panel_sys` → Top 进程面板）。
   - 搜索菜单方式要稳健：打开 Dock 右键菜单列出所有顶级/子菜单标签（用 `verify-panels` 的 menu dump 辅助），在候选关键词列表里 fuzzy 匹配子菜单项，找不到就 SKIP。
3. **设置就地编辑回写持久化（PRD F-05 验收）**：打开「设置」面板 → 若尺寸或菜单项支持 → 点击一个外观选项（例如玻璃强度子区域或材质分段按钮位置——读仓库当前 `src/panel_settings.blood` 的新 `draw_ex/hit_ex` 常量若已在仓库则按真实几何点，未合入则 SKIP）→ 读 `%APPDATA%\\Tidebar\\settings.json` 断言对应字段变化并落盘 → 恢复。
4. **Alt+Tab 弹簧选中框与 Esc 焦点归还（PRD M4 / X-07 门禁补充）**：前置窗口为 dummy（设为 foreground），用现有 `verify-switcher.py` 的按键注入打开 Alt+Tab → 按 Tab 切换选中 → 按 Esc 取消 → 断言 `GetForegroundWindow()` 回到打开前的 dummy HWND（对应 Hub 正在做的 `Esc 焦点归还`；若当前构建还没合入则 FAIL 或 SKIP？对于门禁型检查：当 `--strict-new` 参数传入时才把 SKIP 算失败，默认 SKIP 不失败方便分批跑，写清楚）。
5. 结束时清理 dummy 与 `tidebar.exe`、恢复 `%APPDATA%\\Tidebar` 和用户原剪贴板内容（如有读写），输出 `SUMMARY x passed, y skipped, z failed`（SKIPPED 存在时默认退出码 0，`--strict-new` 时非 0）。

## 验证与提交
- 跑 `python tools/make_m3_report.py` 生成 `docs/verify/M3/spike-report.md`；跑 `python tools/verify-prd-wave.py --selftest`（确认不启动 Tidebar）与 `python -m py_compile` 全部通过。
- commit 你的文件，worker_done 简明回报。目标 30 分钟。
