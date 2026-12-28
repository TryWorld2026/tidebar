# S2b 状态 — X-05 拖出联动：OLE 文件拖源 TU + 拖拽状态机模型

- 负责人：S2（s2-clip-session），后续任务 `task_459b0c88e1a1` / dispatch `ctx_c7365768d4e7`
- 工作树：`C:\Users\18225\orca\workspaces\Tidebar\s2-clip-session`，分支 `TryWorld2026/s2-clip-session`，已 `git merge main` 到 `36324ac`
- 契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-S2B-DRAG.md`（含 `package.blood`/`main.blood` 精确补丁、Stash 通用模式、可选 `WM_DROPFILES` 建议）

## 当前状态：完成（已 commit `357ef8b`，待 integrator 合入契约补丁与 Hub 实机验收）

### 新增文件（全部新建，未改任何现有文件）
- `win/drag_out.cpp`：自包含 OLE 文件拖源 TU，导出 `tb_do_available` / `tb_do_drag_files` / `tb_do_last_effect`；`IDropSource` 最小实现（Esc→CANCEL、松开左键→DROP、`GiveFeedback`→默认光标）；`SHCreateItemFromParsingName` → 单文件 `SHCreateShellItemArrayFromShellItem` / 多文件 `SHGetIDListFromObject` + `SHCreateShellItemArrayFromIDLists` → `BindToHandler(BHID_DataObject)` → `SHDoDragDrop(..., DROPEFFECT_COPY, &effect)`；本地 GUID 不依赖 `uuid.lib`；只 COPY、绝不删改源文件；返回码 >0 成功 copy / 0 取消 / 负数为 -1..-5 各类失败。
- `src/drag_out_bridge.blood`：`tidebar.bridge_drag.Native`（`available` / `drag_files(ptr_addr, byte_len)` / `last_effect`）。
- `src/drag_model.blood`：`DragGesture`（8 DIP 严格欧氏阈值）、`press` / `r#move`（Blood 关键字 `move` → raw 标识符）/ `up` / `cancel` / `armed` / `dragging`、`drop_outcome`（>0→1 保留原项、0→2 取消、<0→3 失败降级）、`outcome_fly_back`、`paths_from_newline_text`、`DropInput`/`drop_input`、`classify_drop_path`（文件夹/图片/普通文件，纯字符串、大小写不敏感、多扩展名/中文/空格/正反斜杠）、`classify_drop_targets`；**18 条测试全绿**。
- `tools/probe_drag_compile.py`：clang++ 编译链接 `win/drag_out.cpp` + 生成 selftest main（链接 shell32 ole32 user32，引用 `tb_do_drag_files` 地址但**不调用**），只运行 `probe_drag.exe --selftest`，打印 `drag_obj_link_ok` exit 0；不启动 Tidebar、不初始化 OLE、不弹拖拽。

### 验证记录
- `blood check` → `ok: check`
- `blood test -k drag_model` → `18/18 passed`
- `python tools/probe_drag_compile.py` → `PASS build: probe_drag.exe` + `drag_obj_link_ok` + `PASS --selftest exit=0`
- clang++ `-std=c++20 -O2 -fsyntax-only -Wall -Wextra win/drag_out.cpp`（MinGW 目标）→ 通过
- clang++ `--target=x86_64-pc-windows-msvc -std=c++20 -O2 -fsyntax-only -DNDEBUG -DWINRT_LEAN_AND_MEAN win/drag_out.cpp` → 通过
- 只读 COM 探针（临时目录，未提交、不拖拽）：`SHCreateShellItemArrayFromIDLists` + `BindToHandler(BHID_DataObject)` 对跨文件夹 2 文件返回 CF_HDROP 且枚举两条完整路径；`SHCreateDataObject(NULL,n,abs)` 本机不提供 CF_HDROP（故不采用）；`SHCreateShellItemArrayFromShellItems` 不在 shell32 导出（故不采用）
- 契约补丁自检（临时副本）：仅套用 S2b → `blood check` ok；先套用 CONTRACT-S2-CLIP 再套用 S2b → `blood check` ok
- 全量 `blood test` → `529/529 passed, 0 failed`（2026-12-29 03:14，工作树）
- commit：`357ef8b`（分支 `TryWorld2026/s2-clip-session`，仅 4 个新文件）

### 待办
- [x] 全量 `blood test` 绿（529/529）并 commit `357ef8b`，回报 worker_done
- [ ] integrator 合入契约补丁后由 Hub 实机验收（拖出到资源管理器/记事本/聊天框、Esc 取消、失效路径降级）

### 诚实边界
- 同步 `SHDoDragDrop` 阻塞调用线程（标准模态拖循环）；默认系统拖拽光标，无自定义拖拽图/飞回动画（模型预留 `outcome_fly_back`）。
- 仅文件拖出（CF_HDROP COPY-only）；文本/图片拖出不在 S2b 范围。
- 接收桌面拖入（`WM_DROPFILES`）需 `comp_host.cpp` owner 后续添加，契约 §4 给出方案，不在本任务改 `comp_host`。
- 按铁律未运行 `tidebar.exe`、未做真实拖拽/GUI；实机验收待 Hub。
