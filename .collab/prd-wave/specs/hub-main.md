你是 PRD 全量冲刺（目标今天中午前交付成熟、美观、惊艳的 PRD 级 Tidebar）的并行子工作树 worker。
仓库：Tidebar（Windows 11 液态玻璃 Dock，Blood 0.0.25 写逻辑 `src/*.blood` + C++20 WinRT/D2D 薄原生层 `win/*.cpp`，MIT）。
基线：`main` @ `7886c88`。进入工作树先 `git log -1 --oneline`；若不是 `7886c88` 且你还没改文件，先 `git reset --hard 7886c88`。
当前 main 已实机验证：`blood check` ok、`blood test` 482/482、`m0_gate` 19/19、11 个面板全部接线可用（Home 600x560、Start 640x460 真实图标、Quick 400x468 胶囊滑条、Clipboard 720x500 双栏、Tray 288x344、Notify 460x500，panel_id 已用到 11，surface 已用到 12）。

# 铁律（违反会毁掉并行协作，必须遵守）
1. **严格单写者**：只改/新建「你的文件清单」里的文件。绝不动 `src/main.blood`、`win/comp_host.cpp`、`win/native.h`、`package.blood`、`src/bridge.blood` 等共享文件（除非清单明确包含）。需要宿主配合，写进你的契约文件，给出**精确可直接粘贴的 Blood 补丁片段**。
2. **绝不 push、绝不 merge main**。在自己子工作树分支 commit 你的文件，回报 commit hash。
3. **GUI 隔离**：除 Hub worker 外，**禁止运行 `tidebar.exe`、禁止任何 GUI verify、禁止 `taskkill`、禁止模拟鼠标/键盘、禁止修改用户系统状态**（不要真连/断 Wi-Fi、不要改系统音量或电源计划、不要清除真实通知、不要隐藏任务栏、绝不触发锁屏/睡眠/关机/重启！）。验证只用 `blood check`、`blood test -k <你的模块>`（临近交付可跑一次全量 `blood test`），C++ 独立模块可编译**只读探针**运行验证。
4. **Blood 语法/FFI**：`let` 可重赋值，无 `let mut`，`mut` 参数就地改，无分号，`while` 循环，顶层 `test "name" { assert ... }`；`str` 拼接用 `out.push` 或 `"${x}"`；带 `str` 字段的 struct **不能** `@derive(Copy)`。字符串跨 FFI 用 `(ptr_addr: u64, byte_len: u64)`（`std.ffi.CStr.from_str(s) catch { std.Malformed {} => c"" }`）；`[u8]` / `mut [u8]` 展开为 `(ptr, len)`；`needs { ... }` 用到的 extern service 必须已在 `main` 顶层 `provide`（`main` 已 provide：`bridge.Win`、`bridge_launcher.Native`、`bridge_keys.Native`、`bridge_clip.Native`、`bridge_sysext.Native`、`bridge_media.Native`、`bridge_img.Native`、`bridge_shot.Native`、`bridge_wp.Native`、`bridge_surv.Native`、`bridge_sw.Native`、`bridge_tray.Native`、`bridge_notify.Native` —— 以 `main.blood` 顶部 `provide` 实际为准）。若新增 service 桥，写契约让 integrator 在 `main` 加 `provide`（如 `tidebar.bridge_net_audio.Native` 或 `bridge_clip_paste.Native`）。
5. **质感 Token**：读 `docs/QUALITY-TOKENS.md`（card=6.5% 暗白 / track=12% / raised=17%，浅色 card=white 46% / track=black 8%；`p.faint` 不当外框；面板内每个形状/文字中心必须在 `[0,W]×[0,H]` 内）。参考 `src/panel_home.blood`、`src/panel_quick.blood`、`src/panel_clipboard.blood` 的最新写法。
6. **协作与沟通**：共享板 `E:/CodingXM/Tidebar/.collab/prd-wave/BOARD.md`（用绝对路径读写主工作树下的共享目录，不要只写你工作树里的同名目录！）；你的进度写 `E:/CodingXM/Tidebar/.collab/prd-wave/status/<你的状态文件>.md`。需要问同伴或 lead 时用 `orca orchestration send --to dispatch:<id> --type question --subject '...' --body '...'`（lead 也可 `orca orchestration ask --question '...'`）。不阻塞等待，假设写进契约继续推进。
7. **预留资源编号（防冲突，严格用分配给你的号）**：
   - 现有 `panel_id` 已用 0..11（10=托盘, 11=通知），**新分配**：`panel_id = 12` 音频混音器、`13` 日历月视图、`14` Stash 暂存架；
   - 菜单命令 `cmd`：已用到 291，**分配段**：Hub 用 292–309；音频混音器菜单 `cmd = 310`；日历月视图菜单 `cmd = 311`；Stash 菜单 `cmd = 312`；
   - surface 索引：`TB_MAX_SURFACES = 16`，0..12 已用，**surface 13 预留给中央胶囊 Pill（S4）**，14、15 备用。

# 你的角色：主线 Hub worker（omp）——唯一拥有共享文件的 worker，独占 GUI 测试权
你的状态文件：`E:/CodingXM/Tidebar/.collab/prd-wave/status/hub-main.md`
你的契约文件：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-HUB.md`

## 你拥有的文件（可改/新建）
`src/main.blood`、`win/comp_host.cpp`、`win/native.h`、`win/win_enum.cpp`、`win/input.cpp`、`src/bridge.blood`、`src/hotkeys.blood`、`src/survival.blood`、`src/survival_bridge.blood`、`win/survival.cpp`、`src/switcher.blood`、`src/switcher_bridge.blood`，以及新建 `tools/verify-x07-parity.py`、`tools/verify-survival-cli.py`（新建自己的验证脚本）。**不要改任何 `src/panel_*.blood`**（其他并行 worker 正在写面板模块！若现有面板 API 不需要你改，就完全别碰它们——所有面板 public API 本轮保持不变）。

## 任务（严格按 PRD 行与 §6 门禁）
### 1. X-07 / D-01 / B-04：Alt+Tab 选中框弹簧滑动（gliding frame）+ Esc 焦点归还 + 点击直切
- 先读 `src/main.blood` 的 `switcher_run` / `draw_switcher`（~224–530 行附近）与 `src/switcher.blood`（`card_rect` 等）、`win/win_enum.cpp` 的 switcher FFI（`tb_sw_*`）。
- **选中框弹簧滑动**：维护选中高亮框的几何弹簧（x、y，或直接 px,py,w,h 用 `tidebar.physics.step2_zeta`/`step_zeta` + `feel_period_of/feel_zeta_of` 或参考 `docs/QUALITY-TOKENS.md` 的 `follow` 参数 `ω=22, ζ=0.82` 换算 `period_s=2π/ω`），每次选中变化从当前值平滑滑到新卡片矩形（开启第一帧直接 snap 到位不滑入；reduced/`--no-anim` 立即到位）。绘制清晰的选中环（accent 细环 + 柔光/淡底，Smooth 质感，不改变卡片本身布局矩形，避免 DWM 缩略图抖动）。缩略图仍贴 `thumb_rect`，过滤/Delete 后网格变化时选中框跟随新卡片滑动。
- **Esc 取消归还焦点**：打开 switcher 前在 C++ 记录当前 `GetForegroundWindow()` 的 HWND（存 `win/win_enum.cpp` 静态变量，新导出 `tb_sw_record_foreground()` 与 `tb_sw_restore_foreground() -> i32`：取消时若是有效窗口 `ShowWindow(SW_RESTORE 若最小化) + SetForegroundWindow`（需要时 `AttachThreadInput` 标准做法，保持简洁安全）；commit（Enter/松开 Alt/点击卡片）走正常激活目标窗口逻辑，不归还旧焦点。注意 Esc 键被钩子拦截时路径也要能走到 restore（检查 `win/hotkeys.cpp` 与 `switcher_run` 的 Esc 分支；如 `win/hotkeys.cpp` 需加事件可改，但改完在报告列出）。
- **点击卡片直接切换**：确认鼠标点击卡片主区立即激活该窗口并关闭切换器（`switcher.blood` `hit_card` + close 按钮 `hit_close` 先判），点卡片右上 × 只关闭窗口保持打开（已有，回归别破坏）。
- 单测：`src/switcher.blood` 若有纯逻辑补充加测试；新建 `tools/verify-x07-parity.py`（参考 `tools/verify-switcher.py` 的自动化方式）实机验证：打开 → 切换选中 → 采样选中环/内部状态或截图中间位置（可用像素定位 accent 选中框中心 x/y 证明中间帧位置介于两张卡片之间！）→ 收敛到目标卡片；Esc 取消后 `GetForegroundWindow()` 回到打开前的窗口（测试先用 dummy 窗口置前再开 switcher）；点击卡片激活对应窗口。运行前最小化 Orca 主窗口（标题 `"Orca"`、类 `"Chrome_WidgetWin_1"`），跑完恢复；先 `taskkill /F /IM tidebar.exe` 再 build。

### 2. A-03 / X-11 / PRD M2：生存闭环主程序安全接线（默认不隐藏任务栏！）
- 先读 `src/survival.blood`、`win/survival.cpp`、`src/survival_bridge.blood`、`docs/PRD.md` 的 A-03、X-11、M2 行与 PRD §2/§7（默认关闭隐藏、恢复优先、taskbar.txt/recovery.json）。**严格对照模块里已有的解析函数与 FFI 名称接线，不要重写已测模块**。
- 在 `run_app` 开头（进入主循环 / 创建窗口之前，在单实例互斥之后处理 `--quit` 注意顺序：`--quit`/`--restore` 不应被单实例 Mutex 挡住而失效——看 `win/comp_host.cpp` `tb_init` 的互斥位置，确保 `--restore`/`--quit` 在任何互斥检查前完成恢复动作！必要时在 Blood `main()` 入口或 `run_app` 最前通过 `bridge_surv` 处理并 `return 0`，若互斥在 C++ `tb_init` 里返回 0 阻止启动，也让 `--restore` 先执行再退出）。
  - `--restore`：执行 `survival` 恢复（把隐藏的任务栏恢复、删除恢复标记文件、还原 explorer 状态按模块已有函数），恢复完成后**不启动 Dock UI**，干净退出 0。
  - `--quit`：找到正在运行的 Tidebar 并发送 `WM_CLOSE`（或发约定的恢复+关闭消息 `WM_APP+x` 让运行中的实例先恢复任务栏再退出 0），自身退出。
  - `--trial [分钟]`（PRD 试用模式，默认 10 分钟若参数省略——看 `survival.blood` 的默认解析）：以**共存模式**运行（**绝不隐藏任务栏、不接管 Win 键除非默认已开**），到时间自动恢复并退出 0。
  - 隐藏任务栏开关：新增 Dock 菜单「任务栏替代（安全）」子菜单或菜单项 cmd 300..304（`win/comp_host.cpp` AppendMenuW）：`共存模式（默认）` / `隐藏系统任务栏（需确认）` / `立即恢复系统任务栏`。**默认关闭且每次启动默认共存**（或按 settings `taskbar_mode` 且首次默认 0）。
    - **安全铁律**：隐藏前必须先把恢复记录（`recovery.json` / `taskbar.txt`，按 `survival.blood` 模块的接口）写盘并确认写盘成功，然后才调用隐藏；监听 `TaskbarCreated`（Explorer 重启）在替代模式下重新隐藏（模块里已有逻辑）；`--restore`、`Ctrl+Alt+Shift+R` 保底恢复热键、Dock 菜单「立即恢复系统任务栏」、正常退出（`WM_CLOSE`）**四条路径都必须恢复任务栏**。
    - **自动测试绝不在用户真实桌面隐藏任务栏**！加环境变量 `TIDEBAR_SURVIV_MOCK=1`（或参数）走 mock 路径（状态文件照写临时目录或内存、C++ 隐藏调用替换为记录日志而不动真 `Shell_TrayWnd`），用 `tools/verify-survival-cli.py` 验证：①`--restore` 在无实例时 exit 0 并清 mock 标记；②mock 隐藏后 `taskkill /F` 强杀，再运行 `--restore` 标记清除且恢复动作执行；③mock 模式下退出码与状态文件校验；④`--trial` 到期（传极小分钟数或测试秒数参数）自动退出并恢复。**不得调用真任务栏隐藏函数跑测试**。
  - 保底热键 `Ctrl+Alt+Shift+R`（`win/hotkeys.cpp` 已有钩子表或新增组合）：即使其他热键被关也响应，触发「立即恢复系统任务栏 + 关闭所有面板」。

### 3. 为后续接线预铺（轻量）
- 确认 `tidebar.bridge.Win.set_surface(13, ...)` 对 surface 13（`TB_MAX_SURFACES=16` 范围内）直接可用（若 `comp_host.cpp` 的 surface 创建循环覆盖了 0..15 就不用改；在 `CONTRACT-HUB.md` 写明结论）。
- 菜单里给后续面板预留你拥有的 cmd 292–309 段不要与 310/311/312 冲突（本轮你可以只用 300–304 做任务栏子菜单，留出 290/291 现有菜单不动，`verify-panels.py` 与 `verify-startmenu.py` 对「面板与工具」子菜单条目数量有硬编码断言——**不要在「面板与工具」子菜单里新增条目**！新菜单项放 Dock 顶级菜单的新子菜单「安全与任务栏」下，避免破坏现有 verify；若你确改了顶级菜单注意 `verify-x02.py` 只检查 `Bar 上显示的内容` 子菜单、不受影响）。

## 验证与交付
- `blood check` ok、`blood test` 全绿、`blood build -o dist/tidebar.exe`（先杀旧 exe）。
- 实机（你是唯一可跑 Tidebar GUI 的人；跑之前用 ctypes `EnumWindows` 找到标题为 `"Orca"` 的 `Chrome_WidgetWin_1` 窗口 `ShowWindow(h, 6)` 最小化，跑完 `finally` `ShowWindow(h, 9)` 恢复）：`tools/verify-switcher.py`（18/18）、新 `tools/verify-x07-parity.py`、`tools/verify-survival-cli.py`（mock）、`tools/verify-taskbar.py`（14/14）、`tools/verify-panels.py`（43/43 不回归）。`python tools/tests/m0_gate.py` 在最小化 Orca 下跑一次（19/19）。
- 提交你的分支（只 commit 你拥有的代码/测试脚本，截图 `git checkout -- design docs/verify/m1` 还原测试重写噪音，或保留 verify-x07 新截图）。写 `CONTRACT-HUB.md`（改动点、新 FFI、新菜单 cmd、给 integrator 后续合并的注意事项）与 `status/hub-main.md`。不 push、不 merge main，完成后 worker_done 简明回报。
