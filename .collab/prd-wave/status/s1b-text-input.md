# S1b 状态 — 通用原生文本输入对话框 TU（`win/text_input.cpp` / `tb_tin_run`）

- 负责人：S1（s1-home-data）
- 工作树：`C:\Users\18225\orca\workspaces\Tidebar\s1-home-data`，分支 `TryWorld2026/s1-home-data`，已 `git merge main` 对齐 `b9fd849`
- Commit：**`45c0126`**（仅 4 个新建自有文件，未改任何现有文件；未 push、未 merge main）
- 契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-S1B-TEXT-INPUT.md`（含 `package.blood` 一行、`main()` 完整替换文本、合并 S1+S1b 的 `main.blood` 完整补丁、F2 日历添加入口、实机验收清单）

## 当前状态：完成（已 commit，待 integrator 合入补丁 + 实机验收）

### 新文件

- `win/text_input.cpp`（新，~470 行）：独立 C++20 Win32 TU，导出 `tb_tin_run(title_addr,title_len,prompt_addr,prompt_len,init_addr,init_len,out,cap)`；无资源文件、不 include `native.h`、无全局状态。`CreateWindowExW` 模态单行输入框（`WS_POPUP|WS_CAPTION|WS_SYSMENU|WS_BORDER`, `WS_EX_TOOLWINDOW|WS_EX_DLGMODALFRAME`），客户区 520×210 DIP 按 DPI 缩放、居中于 owner（同进程前台窗）或光标显示器工作区；STATIC 提示 + 单行 EDIT（聚焦、预填全选、`EM_LIMITTEXT 1024`）+ 确定(BS_DEFPUSHBUTTON)/取消；Segoe UI 14pt（`CreateFontW` 自建、返回前 `DeleteObject`）；EDIT 子类化（`VK_RETURN` 确认 / `VK_ESCAPE` 取消 / `VK_TAB` 焦点轮转 / `WM_CHAR` 吞铃），`WM_NCDESTROY` 恢复旧 proc；`WM_CLOSE` → 取消；`PeekMessage`/`DispatchMessage` 模态循环（忽略 `WM_QUIT`，不污染 Tidebar 主循环，与 `tb_prompt_hex_color` 同款）。返回：`>0` = UTF-8 字节数（NUL 结尾、按 UTF-8 标量边界截断）、`0` = 确定但空、`-1` = 取消/Esc/关窗/创建失败。自动化钩子：`TIDEBAR_TIN_AUTO`（填 EDIT 后向 EDIT 发 `WM_KEYDOWN VK_RETURN` 走真实键盘子类→`WM_COMMAND`→确认→销毁，不显示窗口）、`TIDEBAR_TIN_AUTO_EMPTY=1`、`TIDEBAR_TIN_AUTO_CANCEL=1`（发 `VK_ESCAPE`）。
- `src/text_input_bridge.blood`（新）：`namespace tidebar.bridge_tin`，`extern service Native { fn run(title_addr: u64, title_len: u64, prompt_addr: u64, prompt_len: u64, init_addr: u64, init_len: u64, mut out: [u8]) -> i32 = "tb_tin_run"; }`（注释含 ABI/返回值/钩子说明）。
- `tools/probe_text_input.cpp`（新）：控制台探针，模式 `auto|ascii|empty|cancel|cap|loop|all`；`loop` 量 `GetGuiResources` GDI/USER 句柄增量。
- `tools/verify-text-input.py`（新）：静态审计（无 native.h/无资源/导出 `tb_tin_run`/`CreateFontW`+`DeleteObject`/`WS_EX_TOOLWINDOW`/钩子）+ 编译（clang++/g++，MSVC vcvars 回退）+ 6 项功能 check + 20 次循环句柄检查；日志写临时目录（`%TEMP%\tidebar-verify-text-input.log`，不落仓库文件）。

### 验证结果（无 GUI、未运行 `tidebar.exe`）

- 工作树 `blood check` → `ok: check`
- `python tools/verify-text-input.py` → **PASS 20/20**（exit 0）：
  - `auto_zh_utf8`：`rc=26 want_bytes=26 match=1 nul=1`
  - `ascii`：`rc=8 text="buy milk" nul=1`
  - `empty_confirm_zero`：`rc=0 out0=0`
  - `cancel_minus_one`：`rc=-1 out0=0`
  - `cap_ascii`：cap=5 → `rc=4 "abcd"` + NUL
  - `cap_zh_scalar_boundary`：中文 cap=5 → 保留完整首字 `明`（3 字节）
  - `loop20_handles`：`runs=20 all_ok=1 gdi_before=0 gdi_after=0 gdi_delta=0 user_before=1 user_after=1 user_delta=0`
- MSVC 交叉编译（`cl /std:c++20 /O2 /EHsc /utf-8`，临时目录）通过；`probe all` 6/6、`probe loop` 增量 0。
- 仓库外临时副本（`../chat-scratch/.../tb-s1b-patch`，基线 `b9fd849` 拷贝）套用 §2 `package.blood` + §3 合并 `main.blood` 补丁 + 新文件：
  - `blood check` → ok
  - `blood build` → `ok: built tidebar.main.main -> main.exe`（**未运行 exe**）
  - 补丁对当前工作树 `b9fd849` 的 `src/main.blood` `git apply --check` 通过
- 临时副本已清理。

### main.blood 补丁要点（契约 §3，相对 `b9fd849`）

- 合并 `CONTRACT-S1-HOME-DATA.md` §3 的全部 S1 接线（启动加载 `home.json`/`events.json`/`.ics`、5 s `.ics` 节流、Home 勾选落盘、`cmd 311`/`panel_id 13`/`pan_vis 13` 月历），**并替代 S1 §3 的行内输入方案**（删除 `home_commit_add` / `home_add_on` / `home_add_q` / `home_add_esc` / 行内叠画），不会留下死代码。
- 新增 `priv fn prompt_and_add_home(title, prompt, ref_day, now_min, mut board, mut custom, today_day) -> i32`（`needs { Win, bridge_tin.Native, Env, Fs, Arena }`）：调 `bridge_tin.Native.run` → `home_store.parse_add(txt, ref_day, now_min)` → `KIND_EVENT` 走 `apply_event` + `save_events`，`TODO/NOTE` 走 `apply_add` + `save_board`；返回 kind（1/2/3）或 0。
- Home `act == 710`：弹标题「添加到今天」+ 提示「输入待办或日程，如「午餐 13:00」「买牛奶」「明天下午3点 看牙医」」→ 根据 kind 切 `home_state.tab`（TODO→待办、EVENT→日程）并 `repaint`。
- 日历 `panel_id == 13`：新增 **F2**（`ev.kind == 8 && ev.pad == 113`）→ 弹标题 `添加到 M月D日`，`ref_day = cal_state.sel_day`、`now_min = -1`（未带时间词不滚到次日）→ 新增事件后重算 `cal_occs` 并重绘。
- `main()` 加 `provide { tidebar.bridge_tin.Native }`，`run_app` needs 加 `tidebar.bridge_tin.Native`（契约含完整 `main()` 文本）。
- `package.blood` `c_sources` 加 `"win/text_input.cpp"`（无需新 lib；user32/gdi32 已在 libs；不用 `comctl32`）。
- `comp_host.cpp` **无需改动**（未加菜单项；F2 是日历添加入口，因 `panel_calendar.blood` 无添加按钮 id 且 S1b 不改既有文件）。

### 待办 / 给 integrator

- [ ] 合入 §2 `package.blood` 一行 + §3 `main.blood` 补丁（若尚未应用 S1 §3：一次 `git apply` 本补丁即可；若已应用：按 §3.2 的 11 处锚点增量替换或 `--3way`）。
- [ ] 合入后 `blood check` + `blood test`（期望 507/507）+ 实机验收契约 §4（弹窗显示/输入法/鼠标/DPI、Home 710、日历 F2、`home.json`/`events.json` 落盘）。
- [ ] 可选后续：日历面板页脚加「F2 添加」提示或添加按钮 id；`comp_host.cpp` 菜单 `cmd 314`「在选中日添加」。

### 诚实边界

- 交互式显示/消息循环/输入法组字/鼠标点击未自动验证（按铁律无 GUI）；自动探针走真实窗口创建 + EDIT 键盘子类 + `WM_COMMAND` + 销毁路径（不 `ShowWindow`、不泵消息）。
- 取消/Esc/取消按钮/关窗统一 `-1`；`0` 仅「确定但空」（按任务后文明确契约；调用方 `<= 0` 忽略）。
- GDI 增量 0 为增量判定（两次调用间进程 GDI 计数为 0，字体/窗口已释放）；USER 稳定 1。
