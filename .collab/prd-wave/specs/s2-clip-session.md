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

# 你的角色：S2 — 剪贴板图片/文件入历史、Ctrl+P 固定、Ctrl+Enter 仅复制与“回粘贴”会话（Claude Code）
你的状态文件：`E:/CodingXM/Tidebar/.collab/prd-wave/status/s2-clip-session.md`
你的契约文件：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-S2-CLIP.md`
PRD 目标行：`C-08`（剪贴板全部快捷键 Ctrl+Enter 仅复制、Ctrl+P 固定、Ctrl+Tab 过滤、图片/文件条目写入历史）与 `X-05` 前置（粘贴回先前窗口的干净动作）。

## 你的文件（只允许这些；不要改 `clipboard.blood`（只读）、`main.blood`、`package.blood`、`clipboard_bridge.blood`、`bridge.blood`）
- 新建 `win/clip_paste.cpp`（小独立 TU，只导出下面列的新 C ABI 函数，不依赖 native.h，纯 Win32 `user32.dll`）
- 新建 `src/clip_paste_bridge.blood`（namespace `tidebar.bridge_clip_paste`，声明 `Native` 服务）
- 新建 `src/clip_session.blood`（namespace `tidebar.clip_session`，纯会话状态机 + 动作解析 + 测试）
- 修改 `src/panel_clipboard.blood`（你已拥有的模块：给它加可选增强绘制/按钮，但**保持 `main.blood` 当前正在调用的所有签名与 id 行为兼容**：读当前 `main.blood` 的 `panel_id == 3` 分支，`hit_sel`、`click` 返回值 0/1/2 语义、`ID_FILTER_BASE`/`ID_DEL_BASE`、`100+idx`/`1000+idx`/`1200+idx` 不得破坏！当前 `main.blood` 已接好它们，别改坏。要加 `Ctrl+P` 等键帽提示必须等契约里的宿主补丁生效才有意义，可以新增 `draw_with_shortcuts` 或参数说明，保证兼容路径不假提示）。

## 先读
`src/clipboard.blood`（`add`/`add_text`/`add_image`/`add_files`/`toggle_pin`/`filter_ids`/`item_matches`/`MAX_ITEMS`/`MAX_IMAGE_BYTES`/`Item` 字段含义、`KIND_*`）、`src/clipboard_bridge.blood`（`read_image_png`、`has_image`、`has_files`、`read_files`、`image_bytes` 等现成 FFI）、`src/main.blood` 的剪贴板 watcher（约 `if cl_ms >= 400` 那段：目前只处理纯文本，`if has_files()==0 && has_image()==0` 跳过——你要在契约里给出替换这段 watcher 的补丁，让图片和文件也进历史）以及 `src/main.blood` 的 `panel_id == 3` 键盘分支。

## 交付 A：`win/clip_paste.cpp` + bridge（精确小 TU）
导出纯 C ABI（在 `src/clip_paste_bridge.blood` 以 `extern service Native` 声明，服务名 `tidebar.bridge_clip_paste.Native`）：
- `int64_t tb_cp_foreground(void)` → `GetForegroundWindow()` 的 HWND 地址（u64/i64 与 `switcher_bridge` `hwnd` 的 `u64` 风格一致——用 `u64` 最统一：`fn foreground() -> u64`）。
- `int32_t tb_cp_set_foreground(uint64_t hwnd)` → 用稳妥标准 Win32 方式激活指定窗口（`IsWindow` 检查、`ShowWindow` 若最小化则 `SW_RESTORE`、`AttachThreadInput` 当前线程与目标线程输入后 `SetForegroundWindow` + `BringWindowToTop`、再 detach；成功 1 失败 0；**不发送任何按键**）。
- `int32_t tb_cp_keys_idle(void)` → 检查 Ctrl/Shift/Alt/Enter/Esc（VK_CONTROL/SHIFT/MENU/RETURN/ESCAPE 与左右 L/R 变体）通过 `GetAsyncKeyState(vk) & 0x8000` 是否**全部松开**：全部松开返回 1，仍有按住返回 0。
- `int32_t tb_cp_send_ctrl_v(void)` → 用 `SendInput` 发送干净的 `Ctrl` down + `V` down + `V` up + `Ctrl` up（`KEYEVENTF_KEYUP`；`VK_CONTROL` + `'V'` 虚拟键码；发送前确认键盘空闲由调用方保证）。返回成功插入的事件数（4）。
- `int32_t tb_cp_app_msg(void)` → 返回一个专用窗口消息号（如 `WM_APP + 0x61`）供 `--quit`/热键用（可选，不需要就不加）。
C++ 只做 Win32 输入，不碰其他 TU。用 `clang++ -std=c++20 -O2 -fsyntax-only win/clip_paste.cpp` 或带 `--target=x86_64-pc-windows-msvc`（按 `docs/ENGINEERING-NOTES.md` 环境）做语法检查通过（不要跑 `blood build`）。

## 交付 B：`src/clip_session.blood`（纯状态机 + 测试，所有 Windows 调用抽象成动作输出，宿主执行）
模仿 Smooth `DESIGN.md`「Pasting is a short wait rather than an action」与 clipboard 行为规格（行为级自研实现）：
1. **粘贴回先前窗口状态机 `PasteSession`**：
   - 字段：`active: bool, target_hwnd: u64, stage: i32`（`ST_IDLE=0` → `ST_COPYING` → `ST_FOCUSING` → `ST_WAIT_KEYS` → `ST_SENDING` → `ST_DONE` / `ST_ABORT_COPY_ONLY`）、`tries_left: i32, waited_ms: i32, fail_reason: i32`（0 无 / 1 窗口失效 / 2 键盘超时 / 3 权限或焦点未切换）。状态变化由纯函数驱动：
     - `start_paste(prev_hwnd: u64) -> PasteSession`（把「要复制的文本写入剪贴板」作为返回动作 `ACT_WRITE_CLIP` 或调用方先做 write_text 再 `start`——采用**纯状态机**：`start_paste` 返回初始 session，宿主执行 write 后 `on_written(mut s)` 推进）。
     - `step(mut s: PasteSession, now_fg: u64, keys_idle: bool, dt_ms: i32) -> i32`：返回**动作码** `0=无, 1=调用 set_foreground(target), 2=发送 Ctrl+V, 3=结束（已粘贴成功）, 4=放弃粘贴仅保留已复制内容（调用方提示/仅复制）`。
     - 时序规则：先 `set_foreground` 一次后进入 `WAIT_KEYS`，**只有当 `keys_idle == true` 且 `now_fg == target_hwnd`** 才允许发出 `send_ctrl_v`（发送后进入短完成确认 `DONE`）；若窗口一直抢不到焦点或键盘 2000ms 未松开，放弃粘贴返回 `4`（保留剪贴板内容，诚实降级——Smooth 的安全规则）。
     - 测试（≥ 8 条）完整覆盖：正常拿到焦点+键松开 → 发送 Ctrl+V → 完成；焦点被别的窗口抢走 → 不发 Ctrl+V；用户还按着 Enter/Ctrl → 等待不发送；超时放弃仅复制。
2. **面板键盘动作解析（纯函数）**：`resolve_key(vk: i32, ctrl: bool, shift: bool) -> i32`：定义动作常量 `K_NONE=0, K_COPY_PASTE=1（Enter 且无 Ctrl）, K_COPY_ONLY=2（Ctrl+Enter）, K_PIN=3（Ctrl+P）, K_FILTER_NEXT=4（Ctrl+Tab 或 Tab）, K_DELETE=5（Delete）, K_UP/K_DOWN`；**Ctrl+Enter 不触发回粘贴只复制**，明确测试区分。
3. **富剪贴板历史摄入助手（纯函数，包装 `tidebar.clipboard` 现有 pub 函数）**：`capture_step(mut h: History, seq: i64, ...)` 或拆成无副作用逻辑 + `needs` 包装函数：
   - 提供 `pub fn poll_and_capture(mut h: tidebar.clipboard.History, last_seq: i64, now_min: i32, src_name: str) -> (i64, i32)`（`needs { tidebar.bridge_clip.Native }`）：读 `seq()`，变了才处理；若 `has_files() != 0` 读 `read_files` → `clipboard.add_files`；若 `has_image() != 0` 读 `image_bytes`/`read_image_png`（先查 `bytes` 不超过 `MAX_IMAGE_BYTES`）→ 计算简易摘要（字节长度+FNV-1a 散列成 hex str 作 `digest`）→ `clipboard.add_image`；否则纯文本 `read_text` → `add_text`（保持现有 `cl_hist` 类型 `tidebar.clipboard.History` 完全兼容 main！注意单测里不能真的读用户剪贴板做断言——单测只测纯辅助 `fnv1a_hex(bytes: [u8]) -> str` 与分类决策纯函数 `route_kind(has_f, has_i, has_t) -> i32`）。

## 交付 C：面板快捷键提示与可选绘制小补充（不改坏现有契约）
- 在 `src/panel_clipboard.blood` 页脚或 tooltip 区：如果你新增一个 `draw_v2`/`draw2` 显示完整键帽（`Enter 粘贴`、`Ctrl+Enter 复制`、`Ctrl+P 固定`、`Del 删除`），保留旧 `draw(...)` 签名不变并让它继续画现有已生效的键帽（不假承诺），契约写明让 integrator 切换 `draw2` 后即可展示完整快捷键。

## 契约与验证
- `blood check` ok、`blood test -k clip_session` 全绿（≥ 14 条）、全量 `blood test` 绿；`win/clip_paste.cpp` 用 clang++ `-fsyntax-only` 通过（记录命令与结果）。
- `CONTRACT-S2-CLIP.md` 给 integrator **精确可粘贴的 `main.blood` / `package.blood` 补丁**：①`package.blood` `c_sources` 加 `win/clip_paste.cpp`（告知 lead 添加或合并时你未改 package.blood）；②`main()` `provide` 加 `tidebar.bridge_clip_paste.Native`（嵌套层级注明加在哪一层、`run_app` `needs` 同步加）；③替换 400ms watcher 那几行为调用 `tidebar.clip_session` 的捕获函数（图片/文件只入内存、`add_image` 已自带 20MB 上限与 200 条上限）；④替换 `panel_id == 3` 键盘分支支持 `Ctrl+Enter`（查 `Win.key_down(17)` 判断 Ctrl 按住，现成 FFI `Win.key_down(vk)` 在 `bridge.blood`！）、`Ctrl+P` pin（`clip_session.resolve_key`）、`Ctrl+Tab` 切过滤（Tab vk=9），以及 Enter 触发 `PasteSession` 回粘贴（主循环每 tick 驱动 `clip_session.step` 推进，切面板/关面板不阻塞 UI）；⑤`draw2` 切换点。
- commit 你的文件（不含 package.blood，它没改），worker_done 简明回报。目标 40 分钟内。
