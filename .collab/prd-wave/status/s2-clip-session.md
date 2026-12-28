# S2 状态 — 剪贴板图片/文件入历史、Ctrl+P、Ctrl+Enter 仅复制、回粘贴会话

- 负责人：S2（s2-clip-session）
- 工作树：`C:\Users\18225\orca\workspaces\Tidebar\s2-clip-session`，分支 `TryWorld2026/s2-clip-session`，基线 `7886c88`
- 契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-S2-CLIP.md`（含 `package.blood` + `main.blood` 精确可粘贴补丁，已在一份临时副本上整套套用并 `blood check` 通过、全量 `blood test` 498/498 通过）

## 当前状态：完成（已 commit，待 integrator 合入 main 补丁）

- Commit：`74fdea6`（分支 `TryWorld2026/s2-clip-session`，仅 4 个自有文件，未改 package.blood / main.blood）
- 工作树全量 `blood test`：`498/498 passed`（基线 482 + 新增 16）；`blood check` ok
- 临时副本套用契约全部补丁（package.blood + main.blood）后：`blood check` ok、`blood test -k clip` 59/59；此前整套套用后全量 `blood test` 498/498
- 尚未做（按铁律）：未运行 `tidebar.exe`、未做 GUI/真实剪贴板验证——等待 integrator 合入补丁后由 Hub/lead 实机验收（清单见契约 §4）

### 已完成
- `win/clip_paste.cpp`（新）：`tb_cp_foreground` / `tb_cp_set_foreground` / `tb_cp_keys_idle` / `tb_cp_send_ctrl_v` / `tb_cp_app_msg`；纯 `user32`。
  - clang++ `-std=c++20 -O2 -fsyntax-only -Wall -Wextra` 通过；`--target=x86_64-pc-windows-msvc` 通过。
- `src/clip_paste_bridge.blood`（新）：`tidebar.bridge_clip_paste.Native`。
- `src/clip_session.blood`（新，14 条测试全绿）：
  - `PasteSession` 状态机（`start_paste/on_written/abort_copy/step/finished`），2000ms 超时诚实降级仅复制，`fail_reason` 1/2/3。
  - `resolve_key`：Enter=回粘贴、Ctrl+Enter=仅复制（互斥测试明确覆盖）、Ctrl+P=固定、Tab/Ctrl+Tab=切过滤、Del=删除、↑↓=选择。
  - `poll_and_capture` + `route_kind` + `fnv1a_hex`（标准 FNV-1a 64 向量断言）+ `image_digest`（`<len>-<hex>`）：文件→图片（20MB 上限）→文本，图片/文件仅内存。
- `src/panel_clipboard.blood`（改，+2 测试共 22 条全绿）：新增 `draw2`（页脚 `↑↓ 选择 · Enter 粘贴 · Ctrl+Enter 复制 · Ctrl+P 固定 · Del 删除 · Esc 关闭`，测试断言不压住右侧计数）、`slot_of_id`；旧 `draw` 签名/页脚/`hit`/`hit_sel`/`click`/id 区间与返回码完全兼容，未动任何既有断言。

### 验证记录（工作树）
- `blood check` → `ok: check`
- `blood test -k clip_session` → 14/14
- `blood test -k panel_clipboard` → 22/22
- `blood test -k clip` → 59/59
- 全量 `blood test` → 498/498 passed（2026-12-29）
- clang++ `-std=c++20 -O2 -fsyntax-only -Wall -Wextra win/clip_paste.cpp` → 通过
- clang++ 同参数 `--target=x86_64-pc-windows-msvc` → 通过
- 临时副本（非工作树、无 GUI）套用契约 ①②③④⑤ 全部补丁：`blood check` ok、`blood test` 498/498；`blood lint --dead` 仅剩仓库基线既有条目 + `resolve_key` 的 `bool_param_flag` advice（spec 指定签名）与测试专用 `is_active/finished`（priv）

### 待办
- [x] 工作树全量 `blood test` + `git commit`（`74fdea6`，只含 4 个自有文件）
- [ ] integrator 合入 `CONTRACT-S2-CLIP.md` 的 `package.blood` + `main.blood` 补丁后实机验收

### 给 integrator 的要点（详见契约）
1. `package.blood` `c_sources` 加 `"win/clip_paste.cpp"`（S2 未改 package.blood）。
2. `main()` 最深层加 `provide { tidebar.bridge_clip_paste.Native }`，`run_app` needs 同步加。
3. 400ms watcher 换成 `tidebar.clip_session.poll_and_capture(...)`，粘贴会话期间跳过。
4. 三处打开面板处记录 `cl_prev_hwnd`（Win+V 在 `set_key_mode(1)` 前后比较前台窗口，点击打开置 0）；替换 `panel_id == 3` 键盘分支；`if sm_close { ... }` 后插入 `cl_paste.active` 驱动 tick；`idle_ms` 16ms 分支加 `|| cl_paste.active`。
5. 最后把 `panel_clipboard.draw` 切到 `draw2`。
