这是你（S2 剪贴板 worker）的后续任务（同一工作树 `C:/Users/18225/orca/workspaces/Tidebar/s2-clip-session`）。你的 S2 已合入 main。先确认 `git status` 干净（`.collab` 共享文件你写在了主工作树路径不影响本工作树），执行 `git merge main`（应为快进/干净合并到含你 S5 和 S2 的最新 main）对齐基线。

# 后续任务 S2b：X-05 拖出与文件拖入联动 —— OLE 文件拖源 TU + 拖拽状态机模型
状态文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/status/s2b-drag-out.md`
契约文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-S2B-DRAG.md`

## 严格文件边界（全部新建；不改任何现有文件！）
- 新建 `win/drag_out.cpp`（独立 C++ TU，纯 C ABI `tb_do_*`，自包含 Win32/OLE 头，不 include `native.h`）
- 新建 `src/drag_out_bridge.blood`（namespace `tidebar.bridge_drag`，声明 `Native` 服务）
- 新建 `src/drag_model.blood`（namespace `tidebar.drag_model`：纯拖拽手势/会话/投放目标模型 + 测试）
- 新建 `tools/probe_drag_compile.py`（可选：只编译独立测试代码证明 C++ 可编译链接，**绝不执行拖拽或启动 `tidebar.exe`**）
共享状态/契约写在上述主工作树绝对路径。

## 先读（只读）
- `docs/PRD.md` 的 `X-05`、`C-09` 行（拖进拖出联动）与 Smooth `DESIGN.md`「Stash/拖」段（行为：Windows 拖循环在独立线程或当前线程进行；**只提供 `DROPEFFECT_COPY`**，不让外部程序把文件从你的暂存列表里「剪切拿走」；拖动画面/图标由自己绘制、拖动结束若未被接收飞回原位；列表只在真正 drop 且效果为 copy 时保留原项）。
- `src/bridge.blood` 与 `win/` 里现有 `SHCreateItemFromParsingName` / shell32 用法（grep `SHCreateItem` / `SHDoDragDrop` 看项目里有没有现成代码可参考；`package.blood` `libs` 已有 `shell32`、`ole32`、`user32`、`propsys`，通常 `SHDoDragDrop`/`SHCreateDataObject` 都在 `shell32`，单测/语法检查确认）。
- `src/s2` 相关的 `src/drag_model` 独立写不依赖别人未交付的 `stash.blood`（S6 的 `stash.blood` 由别人写，你只定义通用输入 `paths: Vec<str>` 或 `payload: str` 即可，零跨切片耦合！）。

## 交付 A：`win/drag_out.cpp`（OLE 文件拖源，公开 Win32 API 标准实现）
1. 实现极简 `IDropSource`（COM 类内自实现 `IUnknown` 三件套 + `QueryContinueDrag` + `GiveFeedback`；`QueryContinueDrag`: `grfKeyState & MK_LBUTTON` 已松开 → `DRAGDROP_S_DROP`，按了 `VK_ESCAPE`（通过消息参数或 `GetAsyncKeyState`）→ `DRAGDROP_S_CANCEL`，否则 `S_OK`；`GiveFeedback` 返回 `DRAG_S_USEDEFAULTCURSORS`）。
2. 用 `SHCreateItemFromParsingName`（每个文件路径转 `IShellItem`）收集成数组，调 `SHCreateShellItemArrayFromShellItem`（单个 item）或用 `SHCreateDataObject`（pidl 数组方式）构造 `IDataObject`；**最稳的公开方式**：对每个路径 `SHCreateItemFromParsingName` 拿 `IShellItem`，若只有单个路径用 `SHCreateShellItemArrayFromShellItem`，多个路径用 PIDL（`ILCreateFromPathW`）数组 + `SHCreateDataObject(pidlParent, ...)` 或直接只支持多路径公共 API 组合（查 SDK 头 `shobjidl_core.h` 里 `SHCreateShellItemArrayFromShellItems`（已装 shell32 导出）把 `IShellItem*` 数组包成 `IShellItemArray`——`SHCreateDataObject` 与 `SHCreateShellItemArrayFromShellItems` 都是标准公开导出，`shell32` 可链）。选一个你能在本机编译链接通过的干净实现（通过探针编译验证链接符号！）。
3. 导出 C ABI：
   - `int32_t tb_do_available(void)` → 返回 1（或检查 OLE 可用性）；
   - `int32_t tb_do_drag_files(uint64_t ptr_addr, uint64_t byte_len)` → 输入 UTF-8 文本（多个路径用 `\n` 分隔），解析成行，转成宽串，在调用线程确保 `OleInitialize`（`S_OK`/`S_FALSE` 可继续，`RPC_E_CHANGED_MODE` 尝试不崩则失败返回 -2）后调用 `SHDoDragDrop(nullptr, data_obj, &drop_src, DROPEFFECT_COPY, &effect)`，结束时释放 COM 对象（若本线程做了 OleInitialize 配对 `OleUninitialize`）。返回：`>0` 且 `effect & DROPEFFECT_COPY` 表示投放成功 copy（返回 effect），`DRAGDROP_S_CANCEL` 返回 `0`（取消/未接收，列表不删原项！），负数表示初始化或构造失败。
   - `int32_t tb_do_last_effect(void)` 可选缓存上次 effect。
   - **绝不在导出函数里删除源文件**！只传 copy 语义。
4. **编译与链接验证（不运行拖拽）**：写一个小命令行测试程序源码在临时目录或用 `tools/probe_drag_compile.py` 用 clang++ / MSVC `cl` 编译 `win/drag_out.cpp` 并链接 `shell32 ole32 user32` 生成一个 exe，但**只运行 `exe --selftest`**：让探针 `main` 识别 `--selftest` 只打印 `drag_obj_link_ok` 并 `return 0`（**不调 `tb_do_drag_files`**，绝不弹拖拽循环！）。`python tools/probe_drag_compile.py` 验证编译链接成功且 `--selftest` exit 0。

## 交付 B：`src/drag_model.blood`（纯手势/会话/拖入目标模型 + ≥ 16 条测试）
1. **拖出手势判定（与 PRD A-06 的 8 DIP 阈值一致）**：
   - `DragGesture { active: bool, started: bool, start_x: f32, start_y: f32, cur_x: f32, cur_y: f32, source_kind: i32, src_id: i32 }`（`source_kind`：1 剪贴板行, 2 Stash 行, 3 截图缩略图/选区）；
   - `press(x, y, kind, id) -> DragGesture`、`move(mut g, x, y) -> i32`（未超 `DRAG_START_DIST = 8.0` 返回 `0` 未开始；刚超过阈值首次返回 `1` 触发开始 OLE 拖出；已 started 返回 `2` 进行中）、`up(mut g) -> i32`（未开始则返回 `3` 视为普通点击、已开始返回 `4` 结束手势并清理）、`cancel(mut g)`（Esc 取消清理不触发动作）。测试阈值正好 7.9/8.0/8.1、斜向距离平方判定（欧氏距离 `sqrt(dx²+dy²) > 8`）、cancel 不触发 click。
2. **投放结果决策 `drop_outcome(drag_ret: i32) -> i32`**：`drag_ret > 0`（copy 成功）→ `OUT_COPY_DONE=1`（宿主可提示但**保留原列表项**——只复制！）；`drag_ret == 0`（取消）→ `OUT_CANCELLED=2`（不改变列表）；负数 → `OUT_FAILED=3`（宿主提示降级复制到剪贴板）。
3. **桌面文件拖入 `WM_DROPFILES` 解析的纯辅助**：定义拖入事件模型 `DropInput { paths: Vec<str>, x: f32, y: f32 }`，提供 `paths_from_newline_text(raw: str) -> Vec<str>`（把 C++ 传来的换行分隔路径拆成 `Vec<str>` 并 trim 去空行）以及 `classify_drop_targets`（`classify_drop_path(p) -> i32`：1 文件夹、2 图片文件、3 普通文件/文本——纯字符串规则，测试中文路径/多扩展名）供 C++ 拖入桥接后 Blood 分类入 Stash/剪贴板。

## 契约（给 integrator 的精确接线补丁）
`CONTRACT-S2B-DRAG.md` 写明：①`package.blood` `c_sources` 加 `win/drag_out.cpp`（确认 libs 无需新增或写明需加的系统库名）；②`main()` 的 `provide` 链加 `tidebar.bridge_drag.Native` 与 `run_app` `needs` 同步（给出替换后的完整 `main()` 文本防大括号错位）；③Stash/剪贴板行 `ev.kind == 3`（鼠标移动）时驱动 `drag_model` 手势、触发 `Native.drag_files(paths)` 并据 `drop_outcome` 提示（给具体代码片段，说明剪贴板 `KIND_FILES` 行 `item.text` 是 `\n` 分隔文件路径可直接传给 `drag_files`！）；④若要接收桌面文件拖入 `WM_DROPFILES`（可选增强项），给出 C++ 侧建议（在 `comp_host` `WndProc` 处理 `WM_DROPFILES` 需 Hub/comp_host owner 添加，作为后续可选步骤写清，不在本契约要求必须改 comp_host）。

## 验证与提交
- `blood check` ok、`blood test -k drag_model` 全绿、全量 `blood test` 一次绿；`python tools/probe_drag_compile.py` 编译链接通过且 `--selftest` exit 0（未启动拖拽）。
- commit 你的新文件，worker_done 简明回报。目标 30 分钟。
