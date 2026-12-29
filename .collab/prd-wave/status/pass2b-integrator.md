# Pass 2B 集成状态报告（integrator / Claude Code）

- 工作树：`C:/Users/18225/orca/workspaces/Tidebar/pass2b-int`
- 分支：`TryWorld2026/pass2b-int`
- 基线 hash：`3a27b4489a8f5b830b599661129de5bc74f669d6`（`Merge pull request #4 from TryWorld2026/pr/pass2a-int`）
- 最终 commit hash：`abe8e5d30c8414a5f8521b5918dfee5c975b36c3`（`feat(prd): Integration Pass 2B — Start Pinned/Recent+UWP, B-04 custom, uninstall chain, Stash, sys/screen/Wi-Fi panels`）
- 交接契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-PASS2B-RESULT.md`（含最终 c_sources、provide 链、needs、helper/panel_id/菜单与沙箱注意事项）；`MENU-IDS.md` 已同步更新（主工作树 + 仓库 `.collab/prd-wave/`，登记 541–543，标注 311/312/314/316/317/511）。

## 交付内容（已提交到分支，未 push / 未 merge main / 未开 PR）

- **开始菜单 Pinned/Recent + MRU + UWP**：`main.blood` 接 `panel_start.start_draw2/start_hit2`（空查询 Pinned 5 列 + Recent 2 列；非空查询保持旧搜索绘制）；`start_pins.json`（`start_custom.PinnedList` 稳定 key，默认种子前 10）+ `recent.json`（`start_sections` MRU）；`sm_combine_apps`（UTF-8 安全等价合并，规避 `uwp_model.dup` 对中文名 `push_byte` trap）+ `sm_route` 按 combined index 路由 `.lnk`→`bridge_launcher.Native.open` / UWP→`bridge_uwp.Native.launch`；6 条纯单测锁定不串位。`win/uwp_apps.cpp` 已入包并实测枚举运行（本机冷刷新约 1s）；**UWP 窗口启动未做自动实机点击验收**（按执行令避免启动计算器等被看门狗最小化）。
- **B-04**：自绘应用右键菜单（固定/取消固定、打开文件位置、以管理员运行、卸载→确认卡→仅打开 `ms-settings:appsfeatures`；`固定到任务栏` 无原生导出暂不显示）；Pinned 拖动 >8 DIP 重排并持久化 `start_pins.json`；顶级「开始菜单自定义」子菜单 541/542/543 持久化 `start_custom.json`，`show_most_used` 实测控制 Recent 显隐；`show_recently_added`/`show_recommended` 仅持久化（无独立区块），B-04 标 `进行中`。
- **卸载安全链**：`win/uninstall.cpp`（只读注册表）→ `bridge_uninst.Native` → `shortcuts.plan_uninstall_name`；`卸载 xxx` / `uninstall xxx` 搜索结果行 + 自绘确认卡，测试只点「取消」；`main.blood` 无 `uninstall_run` 调用，`win/uninstall.cpp` 去注释静态审计无执行/写注册表 API。
- **Stash 暂存架（C-09）**：`panel_id=14` / cmd 312（「面板与工具」第 14 项，480×460）；U-09 默认仅会话（不读不写 `stash.json`、旧文件保留不删）；`stash_cfg.json` + 安全与任务栏 cmd 511；开启时把旧 `stash.json` 合并进会话并落盘；`win/drop_target.cpp` 仅子类化 Tidebar 自身窗口（无 RegisterDragDrop/Progman 钩子），WM_DROPFILES 拖入到 Stash/剪贴板历史；`win/drag_out.cpp` 接文件行按住 >8 DIP 的 copy-only OLE 拖出（自动化只验证 `tb_drag_out_selftest` 与阈值，未做真实拖出）。
- **系统详情（E-01）**：`panel_id=15` / cmd 314 **顶级菜单**，460×520；`win/procs.cpp` 只读 Top 32 进程 + 每 ~2s 刷新，无终止导出；排序切换/磁盘页/存储入口接线。
- **屏幕使用时间（E-03）**：`panel_id=17` / cmd 316 顶级菜单，520×440；主循环 30s 采样 / 5min 脏写 `%LOCALAPPDATA%\Tidebar\data\screentime.json` / 面板 10s 刷新；`battery_alert.check` 每 60s 检查（缓存 `bat_alert_lvl`，不弹窗）。
- **Wi-Fi 网络（D-02/X-08）**：`panel_id=18` / cmd 317 顶级菜单，420×500；只读列表，点击行/按钮仅打开 `ms-settings:network-wifi`。
- `package.blood` 追加 6 个 TU；provide 链累加 `bridge_uwp/uninst/procs/dt/launch_ext/drag`；`run_app` needs 同步；`set_menu_state` 未改；新增 `tb_set_start_custom_mask` / `tb_set_stash_persist`；docs `PRD-STATUS.md`、`SMOOTH-PARITY.md` 已如实更新。

## 验证数字（最终构建 `dist/tidebar.exe`，全部真实运行）

| 项目 | 结果 |
|---|---|
| `blood check` | ok |
| `blood test --timeout 20` | **1929/1929** passed（failed=0 skipped=0 refused=0；基线 1923 + 6 条 Pass 2B 纯逻辑测试；最终二进制日志重跑于 14:42–14:47） |
| `blood build -o dist/tidebar.exe` | 成功；PE 无 VCRUNTIME/MSVCP 导入（m0 gate 校验） |
| `tools/verify-pass2b-panels.py` | **70/70**（沙箱 `APPDATA`/`LOCALAPPDATA` + 真实配置/剪贴板备份恢复 + manifest 比对；真实临时 `.lnk`→未分组 dummy 窗口；19 张 p2b 截图） |
| `tools/verify-pass2b-drag.py` | **5/5**（`tb_drag_out_selftest(1)=0` + 阈值与 `drag_model.DRAG_START_DIST` 一致） |
| `tools/probe_drag_compile.py` | PASS（`drag_obj_link_ok`，仅链接/自测，不进入拖放循环） |
| `tools/verify-panels.py` | **52/52**（14 项 + Stash 面板 480×460） |
| `tools/verify-startmenu.py` | **15/15**（14 项 + 首页 Pinned 网格） |
| `tools/verify-wave2-panels.py` | **23/23** |
| `tools/verify-prd-p1.py` | **29/29** |
| `tools/verify-pass2a-home.py` | **74/74** |
| `tools/verify-panel-motion.py` | **51/51** |
| `tools/verify-taskbar.py` | **14/14** |
| `tools/verify-x02.py` | **36/36** |
| `tools/verify-switcher.py` | **18/18** |
| `tools/verify-prd-wave.py` | **19 passed / 1 skipped / 0 failed**（SKIP 为其旧 C-06 探测；Stash / 系统详情面板实际打开并通过） |
| `tools/run_quiet_gate.py` → `tools/tests/m0_gate.py` | **19/19**（共享锁 `gui_run.py --owner pass2b`，wall 478s；`docs/verify/m0/m0-gate-results.json`、`gate-runs.json` 为最终事实） |
| `tools/check-license.py` | PASS（189 源文件 / 24 系统库） |
| `tools/check-prd-coverage.py` | PASS（50 ID 1:1；已完成=2、进行中=38、未开始=10；无悬空引用） |

所有 GUI/verify/m0 运行均包在 `E:/CodingXM/Tidebar/.collab/gui_run.py --owner pass2b` 共享锁内（`run_quiet_gate.py` 用于多脚本/m0 批次）；`verify-pass2b-drag.py` 与 `probe_drag_compile.py` 不启动 tidebar，可锁外运行。

## 截图路径列表（`docs/verify/m2/`，19 张 `p2b-*`）

`p2b-start-pinned.png`、`p2b-start-recent.png`（MRU 行）、`p2b-start-pinned-drag.png`、`p2b-start-pinned-restart.png`、`p2b-start-restart.png`、`p2b-start-context.png`（固定项右键菜单）、`p2b-start-context-pin.png`（搜索结果右键「固定」）、`p2b-start-most-used-off.png`（开关隐藏 Recent）、`p2b-uninstall-match.png`、`p2b-uninstall-confirm.png`、`p2b-stash-empty.png`、`p2b-stash-items.png`、`p2b-stash-persist-merged.png`、`p2b-stash-persist-items.png`、`p2b-stash-reloaded.png`、`p2b-sys-top.png`、`p2b-sys-disk.png`、`p2b-screen-time.png`、`p2b-wifi.png`。

另：`docs/verify/m1/panel-stash.png`（verify-panels 新面板产物）；`docs/verify/prd-wave/`（verify-prd-wave 运行日志与面板截图）；`docs/verify/m0/*` 与 `gate-runs.json` 已由最终 m0 gate 更新。

## 未完成项 / 已知风险（诚实清单）

1. **UWP 启动未自动实机验收**：只验证了 UWP 枚举（非空）、合并索引路由（纯单测）、搜索候选合并不崩溃与开始菜单渲染；没有点击 UWP 条目启动窗口（执行令要求避免启动计算器等被看门狗最小化）。UWP 条目使用字母磁贴图标，UWP 名与 `.lnk` 重名时 `.lnk` 优先。
2. **B-04 未全满足**：`显示「最近添加」`/`显示「推荐文件」` 仅持久化，面板无对应独立区块；「固定到任务栏」因无原生导出没显示；「打开文件位置/以管理员运行」已接线但自动化未点击（避免拉起资源管理器 / UAC）。B-04 保持 `进行中`。
3. **C-09 Stash**：默认仅会话持久化（U-09）与 cmd 511 已实测；桌面拖入仅文件/目录（WM_DROPFILES），纯文本拖入需 OLE IDropTarget 未做；OLE 拖出只通过 `tb_drag_out_selftest` + 阈值，未做真实鼠标拖出验收；点击行仍立即复制（拖出是附加动作）。C-09 保持 `进行中`。
4. **E-03 屏幕时间**：空闲判定用「前台应用变化/光标 X 移动」代理（纯看视频可能误判空闲）；面板 10s 刷新与 5min 落盘未在自动化中等待实测；`battery_alert` 仅每 60s 检查并缓存电平，未接 C-01 胶囊弹窗（Pass 2C 接 pill 时替换 main 注释处，勿重复初始化 `bat_st`）。
5. **E-01 系统详情**：首次 CPU 采样全 0 时按内存/名称并列排序（模块既定）；测试不点「任务管理器」「打开存储感知」，不结束任何进程。
6. **Wi-Fi**：仍只读列表，不连接/不输密码/不自动测试打开设置窗口；本机实测显示当前已连接网络。
7. **测试环境依赖**：`verify-pass2b-panels.py` 需 `clang++`/`g++`（编译临时 dummy exe）并在用户 Start Menu Programs 临时创建 2 个 `.lnk`（finally 删除；本次运行后已确认无残留 `.lnk`/dummy 进程）；首次开始菜单会同步做 UWP 冷扫描，相关脚本等待超时已调到 8s（慢机 1.5–4s）。
8. **`uwp_model.dup` 模块缺陷**：未改该模块；在 main 提供 `sm_combine_apps` 等价实现替代。后续若修复 `uwp_model.dup`（改为 `std.text.from_utf8_lossy` 或直接返回 slice）可切回模块调用。
