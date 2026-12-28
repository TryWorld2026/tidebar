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

# 你的角色：S7 — 设置中心就地编辑（F-05）与运行时应用映射（Claude Code）
你的状态文件：`E:/CodingXM/Tidebar/.collab/prd-wave/status/s7-settings-edit.md`
你的契约文件：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-S7-SETTINGS.md`
PRD 目标行：`F-05`（设置中心：外观/Bar/Home/AI/快捷键/隐私分类，所有设置修改即时生效并持久化）。当前 `src/panel_settings.blood` 左侧 6 分类基本只读（只有语言 16 选/壁纸下一张/自启注册表开关能点）。

## 你的文件（只允许这些）
- 修改 `src/panel_settings.blood`（独占它；可以重写外观/Bar/动效等页为可交互控件，但必须保留 `main.blood` 当前调用的全部 public 签名可用，读 `grep panel_settings src/main.blood` 确认：`W/H`、`draw(px,py,p, set_lang, set_page, set_autostart)`、`hit`/`click`/`page` 相关函数——读代码确认全部调用点；为传更多实时状态值（strength、radius、gap、size、position、autohide、show_clock/show_apps 等），新增 `draw_ex`/`hit_ex`/`click_ex`（或 `SetState` struct 参数版本），并让旧签名包装到默认状态，保证当前 main `blood check` 通过）。
- 新建 `src/settings_map.blood`（namespace `tidebar.settings_map`：纯设置元数据与 `settings.json` 读写补丁映射，含测试）。不要改 `src/settings.blood`（只读它，学它的 JSON 原子持久化与字段名）。
共享：`CONTRACT-S7-SETTINGS.md`、`status/s7-settings-edit.md`（绝对路径写主工作树共享目录）。

## 先读代码
- `src/settings.blood`（`Settings` struct 全部字段名与类型、默认值、编码/解析到 `settings.json` 的函数名与 JSON 键名、`clamp`/迁移逻辑）；
- `src/main.blood`：①`persist(...)` 函数签名与作用（保存所有当前 live 变量到 settings.json）；②现有 `settings` 热重载块（每 600ms 读 `settings.json` 应用到 `preset_id/dark_ov/material/strength/tier/pos_flag/...` 的逻辑——读它在主循环的位置与条件，**重点避免冲突：当设置面板正在操作/刚刚写入时热重载要用正确方向同步，不要面板改完又被旧文件覆盖！**看热重载怎么判 mtime/内容变化再写入——把这一点写进契约让 integrator 正确处理，或利用现有 `persist()` 写盘后热重载自然幂等：因为 `persist` 把 live 值写进文件，热重载读回同样的值不会回退——只要保证点击修改时**先更新 live 变量再调 `persist`** 就天然一致！确认这一点后在契约给出直接更新 live 变量 + `persist` 的方案，最简单可靠）；③`panel_settings` 当前 draw/hit/click 分支（搜索 `panel_settings` 在 main.blood 的 4–5 处调用）。

## 交付 A：`src/settings_map.blood`（纯元数据 + 测试）
- 定义可编辑设置项（20–30 项真实对应 `main.blood` live 变量与 `settings.json` 字段）：
  - 外观类：预设 preset（0/1/2 三选）、外观 dark_ov（0 跟随系统/1 深/2 浅 按现有映射读 settings.blood）、材质 material（0 Live/1 Wallpaper/2 Solid）、玻璃强度 strength（35/48/64/80/92 或 0.35..0.92 浮点档位，读 `persist` 参数类型 `strength: f32`）、强调色 accent（0..5 模式选择）、圆角 radius（8/14/20/自动）；
  - Bar 与布局类：尺寸 tier（0..3 四档）、位置 pos（底部/顶部）、自动隐藏 autohide（0 从不/1 智能/2 始终）、显示时钟 show_clock、24 小时制 use_24h、显示应用岛 show_apps、显示桌面按钮 show_desk、显示系统信息 show_sys；
  - 动效类：手感 motion（0 Springy/1 Calm）、速度 speed（0 快/1 标准/2 慢）；
  - 通用类：自启 autostart（bool）、语言 set_lang（0..15 索引）。
- 纯数据结构 `Item { id: i32, cat: i32, kind: i32, label: str, opt0: str, opt1: str, opt2: str, opt3: str, n_opts: i32, min_v: i32, max_v: i32, step: i32 }`（选项名称字符串字段 plain struct 不带 Copy）或更简洁的 `opts_label(id, index) -> str` 纯函数——选测试最方便、代码不臃肿的表示。
- 提供纯函数：
  - `items_for_cat(cat: i32) -> Vec<i32>`（返回该分类下的设置 id 列表）；
  - `value_label(id: i32, cur_value: i32) -> str`（如 `标准 64%`、`跟随系统`、`深色`、`快捷`、`LiquidGlass` 等中文标签）；
  - `next_value(id: i32, cur_value: i32) -> i32`（布尔翻转 / 枚举循环回绕）；
  - `set_option_value(id: i32, opt_idx: i32) -> i32`（点直接选某档时取对应值）；
  - `strength_float_of(pct: i32) -> f32`（`pct.to_f32() / 100.0`）。
- ≥ 12 条纯测试（id 唯一、循环边界、标签非空、strength 映射、分类列表非空且互不重叠 id）。

## 交付 B：`src/panel_settings.blood` 交互升级
- 新增 `SetState`（含当前各项 live 值的 struct：`preset, dark_ov, material, strength_pct, tier, pos, autohide, show_clock, use_24h, show_apps, show_desk, show_sys, motion, speed, lang, autostart` 等字段）和：
  - `draw_ex(px, py, p, st: SetState, page: i32, hover_id: i32)`：左侧 6 分类导航（`外观`、`Bar 与布局`、`动效`、`语言与区域`、`启动与壁纸`、`快捷键与隐私` 或沿用现有分类名保持兼容，重排美观），右侧**真实可点控件行**：
    * 布尔项：右侧 Smooth 风格**拨动开关**（圆角胶囊 track：开 = `p.accent` 底 + 右侧白圆，关 = `track_bg` + 左圆 `p.dim` 圆点）；
    * 多档枚举项：右侧**分段选项按钮**（如 `液态玻璃` `平静` `血液` 或 `35%` `48%` `64%` `80%` `92%`，选中档 `raised` 底 + `p.text`，未选 `p.dim`；最多 5 档直接横排，超过则当前值按钮点击循环 + 显示 `‹ 当前值 ›`）；
    * 语言项保留现有语言选择体验或给出前 8 常用语言快捷 + 循环全部 16。
  - `hit_ex(st, x, y, page) -> i32`（返回元素 id：导航分类 `100 + cat`、设置项值控件 `1000 + item_id`、语言按钮 `2000 + lang_idx`、壁纸下一张/自启沿用现有 id 与语义不冲突）。
  - `next_for_id(id) -> i32` 或把 `click_ex` 设计为纯计算返回「(target_id, next_value)」让 main 执行？Blood 不方便返回复杂结构就返回编码：`click_ex(id, cur_val) -> next_val`（纯）——main 根据 `id` 更新对应的 live 变量然后调 `persist`。把每个 id 对应 main 哪个变量、更新后还需做什么副作用（比如改 preset 要更新 `accent`/`t.sidebar`？`material` 要调 `set_style`？读 main 菜单 cmd 100–250 怎么处理同样的设置切换——**契约里直接给出每个 id 对应 main.blood 现成菜单 cmd 或代码块**，最省事且绝对一致：例如改预设直接等价于菜单 `cmd 100+preset` 的处理块！让 integrator 把 `panel_settings` 的点击复用 main 现有的菜单 cmd 分支或提取小函数，杜绝不一致！）。
  - 保留旧 `draw(px,py,p, set_lang, set_page, set_autostart)` 等全部旧函数签名包装（比如内部构造一个 `SetState` 默认填充），保证未接线前 `blood check` 和旧测试通过；更新/新增 ≥ 10 条测试覆盖新几何与点击映射。

## 验证与契约
- `blood check` ok、`blood test -k panel_settings`、`-k settings_map` 全绿、全量 `blood test` 绿。
- `CONTRACT-S7-SETTINGS.md` 给 integrator 精确可粘贴的 `main.blood` 补丁：①构造 `SetState` 的代码（从 run_app 现有 live 变量读取）；②`panel_id == 5` 绘制分支替换为 `draw_ex`（注意 G3 的 `pan_vis`/`pf_vis` 结构，读当前 main.blood 确认行位置）；③点击分支替换为 `hit_ex` → 处理每个控件 id（**给出每个 id 映射到现有 cmd 值**（如预设→100/101/102、材质→110/111/112、位置→140/141、自动隐藏→172/173/174 等——去读 `main.blood` 菜单 cmd 分支真实命令号列表再填表！如果复用 `cmd` 分支最干净，就建议 integrator 把菜单 `cmd` 处理块抽成或提取成 `priv fn apply_menu_cmd(cmd: i32, ...)`？不抽大函数也行：给出设置面板直接设 `let menu_cmd = ...` 后进入与菜单命令相同的处理路径的具体最小补丁——读 main.blood 菜单 cmd 处理块的结构，选择最短的正确接线方式写清楚）；④`W/H` 若改变同步 `verify-panels.py` 的 settings 行（最好保持原 W/H 不变免得改 verify——尽量保持 `W/H` 不变！）。
- commit 仅 `src/panel_settings.blood` 与 `src/settings_map.blood`，worker_done 简明回报。目标 40 分钟。
