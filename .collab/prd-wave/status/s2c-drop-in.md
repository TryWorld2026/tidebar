# S2c 状态 — 桌面文件拖入接收 TU（非破坏性子类化）+ 拖入路由模型

- 负责人：S2（s2-clip-session），后续任务 `task_274a419f3afb` / dispatch `ctx_075195dc6e49`
- 工作树：`C:\Users\18225\orca\workspaces\Tidebar\s2-clip-session`，分支 `TryWorld2026/s2-clip-session`，已 `git merge main` 到 `8bdd81d`
- 契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-S2C-DROP-IN.md`（含 package.blood / main.blood 精确补丁、S6 衔接、验收清单与诚实边界）

## 当前状态：完成（已 commit `37fc004`，待 integrator 合入契约补丁与 Hub 实机验收）

### 新增文件（全部新建，未改任何现有文件）
- `win/drop_target.cpp`：非破坏性 `SetWindowLongPtrW(GWLP_WNDPROC)` 子类化（保存原 proc、只吞 `WM_DROPFILES`、其余 `CallWindowProcW` 转发、`WM_NCDESTROY` 自动清理）；`tb_dt_attach` / `tb_dt_attach_found`（按 `TidebarGlassWnd`/`Tidebar` 找主窗口，零 comp_host 依赖）/ `tb_dt_detach` / `tb_dt_seq` / `tb_dt_count` / `tb_dt_path` / `tb_dt_x` / `tb_dt_y`；`DragAcceptFiles` + `ChangeWindowMessageFilterEx(WM_DROPFILES, WM_COPYGLOBALDATA)`；`DragQueryFileW` + `DragQueryPoint` + `DragFinish`；SRWLOCK 保护缓存、Interlocked seq（不引入 std::mutex，保持零 MSVCP 导入）；坐标=屏幕物理像素。
- `src/drop_target_bridge.blood`：`tidebar.bridge_dt.Native`（attach / attach_found / detach / seq / count / path / x / y）。
- `src/drop_route.blood`：`RoutePlan { target, paths, note }`、`TARGET_STASH=1/TARGET_CLIP=2/TARGET_IGNORE=3`、`plan_for_paths(paths, drop_on_stash)`（清洗 trim/去空/去重、Unicode 保留）、`plan_default`、`to_newline_list`；**13 条测试全绿**。
- `tools/verify-drop-target.py`：真实 Windows `WM_DROPFILES` 协议测试（ctypes `GlobalAlloc` + `DROPFILES` 20B + 双 NUL UTF-16LE；隐藏 WS_POPUP fixture 不显示/不激活；同步消息 dump；23 项断言）。

### 验证记录
- `blood check` → `ok: check`
- `blood test -k drop_route` → `13/13 passed`
- `python tools/verify-drop-target.py` → **`drop_target 23/23 PASS`**（exit 0）：attach 幂等 1,1；drop 两条中文/空格路径 → `seq=1 count=2 x=640.0 y=360.0`，UTF-8 字节完全一致，越界/短缓冲 -1；`DETACH ret=1` 后再发 HDROP → `seq=1 count=2` 缓存不变（原 WndProc 已恢复）
- clang++ `-fsyntax-only -Wall -Wextra`（MinGW 目标）与 `--target=x86_64-pc-windows-msvc -DNDEBUG -DWINRT_LEAN_AND_MEAN` 均通过
- 契约补丁自检（临时副本）：S6 Stash 宿主补丁 + S2c → `blood check` ok；S2 + S2b + S6 + S2c 全叠加 → `blood check` ok（并发现 S6 面板片段需给 `picked` 加 `Option<tidebar.stash.StashItem>` 类型标注，已写入本契约备注）
- 全量 `blood test` → `699/699 passed, 0 failed`（2026-12-29，工作树）
- commit：`37fc004`（分支 `TryWorld2026/s2-clip-session`，仅 4 个新文件）

### 待办
- [x] 全量 `blood test` 绿（699/699）并 commit `37fc004`，回报 worker_done
- [ ] integrator 合入契约 §2/§3 补丁（package.blood + main.blood + S6 draw `drop_ready=true`）后由 Hub 实机验收（资源管理器拖文件到 Stash 面板/Dock）

### 诚实边界
- 仅 `WM_DROPFILES`（CF_HDROP 文件/目录）；纯文本拖入需 OLE `IDropTarget`，不在 S2c 范围。
- 整窗接收，按 `panel_id == 14` 路由到 Stash，否则剪贴板历史；未按拖放坐标做 Dock 热区命中（坐标已缓存备用）。
- 空闲轮询延迟 ≤ ~0.3s；超长路径（>2048 UTF-8 字节缓冲）跳过不崩。
- 按铁律未运行 `tidebar.exe`、未做真实鼠标拖拽；实机拖放验收待 Hub。
