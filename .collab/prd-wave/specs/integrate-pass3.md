# Pass 3 集成任务书（全新上下文集成 worker）

你是 Tidebar PRD 冲刺的**集成 worker（Pass 3，全新上下文）**。基线是协调者已把 **Pass 2A–2E** 全部合并到 `main` 后的版本（若某批尚未执行/未合并，先读 `E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-PASS2A-RESULT.md` … `CONTRACT-PASS2E-RESULT.md` 判断现状，并在报告写明缺失依赖，不要假设它们已存在）。本批负责收尾 **Pass 2 五份任务书没有明确覆盖、或只有条件/软覆盖的模块**：

1. **多显示器（A-11 / A-09 / X-02）**：`win/monitors.cpp` + `monitor_bridge` + `monitor_policy`；`--screen=N`、菜单 321、`set_monitor_rect`；**默认单屏行为必须 100% 不变**。
2. **首启向导（A-10 / F-05 重播）**：`onboarding` + `panel_onboarding`；菜单 315；仅全新安装无 `settings.json` 自动弹（`--reset` / `TIDEBAR_NO_ONBOARD=1` 不弹）；绝不自动隐藏任务栏。
3. **E-04 截图涂鸦/烧录/历史数据闭环**：`win/shot_burn.cpp` + `shot_burn_bridge` + `shot_annotate` + `shot_history`；截图 → 标注预览/HUD → **对新保存的唯一文件名**烧录 PNG → `shot-history.json`（PRD 默认 50）→ 自动收起/飞入状态；**绝不覆盖用户原图/历史原图**。
4. **X-04 实验性硬件音量键接管（默认关）+ 胶囊音量条事件**：`win/volkey_hook.cpp` + `volkey_hook_bridge` + `volkey_ctrl`；菜单 320；**必须先落实 M3 口径（默认 OFF、不承诺 OSD 抑制）**；若 Pass 2C 的 pill 已上屏，则把音量变化推成 `pill.KIND_VOLUME` 卡片。
5. **C-03 专注联动补缺**：`focus_link`（DND 引导/恢复、提醒/睡眠时钟）接进 main；复用/补 `focus_aux` 与 `cmd 319`。
6. **F-01 多账户合并数据层**：`ai_accounts` + `ai-accounts.json` 5 分钟 collect/remind（CONTRACT-AI-ACCOUNTS 路径 A）；可选扩展 `panel_ai` N 行（只做加法，不改旧输出）。
7. **兜底检查（仅当 Pass 2 没做）**：`home_cards_cfg` 菜单 325–333（P2A 必做；这里只兜底）、`kbd_nav` 焦点环（P2E 软覆盖）、`preview_fluid`（P2E 可选）、`drag_out`/`drag_model` OLE 拖出（P2B 条件项）。
8. **明确不在本批直接接线、只在本任务书 §7 给接口草案/交接的缺口**：F-03 Agents（`src/ai_agents.blood` 未建）、X-10 GitHub contributions（缺 C++/Blood 模块）、F-01 自定义 https URL/Smooth schema、E-02 天气 UI、F-05 完整设置分类、G-01 热键录制 UI、X-09 Pin icons、C-06 后三卡片、E-03 壁纸面板等。**不要伪造它们已完成，也不要为它们写假开关。**

> 本文件所有签名均按基线 `40beec0` 的 `src/*.blood` / `win/*.cpp` 原文核对；Pass 2 合并后行号会漂移，一律按**文本锚点**查找，不要照抄旧行号。

---

## 0. 严格纪律（与 Pass 2A 相同）

### 0.1 文件所有权与合并铁律

- 你拥有本工作树的：`src/main.blood`、`package.blood`、`win/comp_host.cpp`、`src/bridge.blood`（需要时）、`docs/PRD-STATUS.md`、`docs/SMOOTH-PARITY.md`、`tools/verify-pass3-*.py`、`tools/verify-panels.py` / `verify-startmenu.py`（仅在菜单项数真变化时同步）、Pass 3 截图/日志、共享 `.collab/prd-wave/CONTRACT-PASS3-RESULT.md` 与 `status/pass3-integrator.md`（写主工作树绝对路径）。
- **不要改已验证模块内部逻辑**：`src/pill.blood`、`panel_pill.blood`、`shot_annotate.blood`、`shot_history.blood`、`monitor_policy.blood`、`volkey_ctrl.blood`、`onboarding.blood`、`panel_onboarding.blood`、`focus_link.blood`、`ai_accounts.blood`、`ai_remind.blood`、`home_cards_cfg.blood` 等只按现有 public 接口调用。
  - 唯一允许的「加法式」模块扩展（可选 Step 7b）：`src/panel_ai.blood` 增加 N 行绘制入口；**不得改变现有 `draw` / `draw_lang` 的 3 行输出**。
- **`main()` provide 链、`run_app` `needs`、`package.blood` `c_sources` 只能累加/嵌套，绝不整段覆盖前批！**
  - 先 `git log -1 --oneline` 记录基线；读 `CONTRACT-PASS1-RESULT.md` 与所有已存在的 `CONTRACT-PASS2A..2E-RESULT.md`，列清当前 `main()` 最内层 `provide`、`run_app needs`、`c_sources` 完整清单再动手。
  - 每个新 service 只在**现有最内层 `provide { ... } { return run_app() }` 内再嵌套一层**；例如：
    ```blood
    provide { tidebar.bridge_existing.Native } {
        provide { tidebar.bridge_mon.Native } {
            provide { tidebar.bridge_shot_burn.Native } {
                provide { tidebar.bridge_vk.Native } {
                    return run_app()
                }
            }
        }
    }
    ```
    实际嵌套顺序任意，只要全部保留；`run_app` 的 `needs { ... }` 同步追加同一批 service。若前批已 provide（如 `bridge_fa`/`bridge_drag`/`bridge_tin`），**不要重复声明/重复追加**。
  - `package.blood` 的 `c_sources` 只在现有数组末尾追加当前**尚未包含**的 `.cpp`；`libs` 本批**不需要新增**（见 §2）。
- **不 push、不 merge main**；提交到你的分支；最终工作树 `git status` 干净（`git checkout -- design` 还原像素测试背景抖动；新增证据/log 按需 `git add -f`）。

### 0.2 共享菜单编号（先读 `MENU-IDS.md`）

- 本批只使用 `MENU-IDS.md` **已登记**的编号（执行前协调者确认是否需新增）：
  - `cmd 315`：首启向导…（**顶级**，不进「面板与工具」）
  - `cmd 320`：实验：接管音量键（默认关）（**顶级**，不进「面板与工具」）
  - `cmd 321`：移到下一显示器（**顶级**，不进「面板与工具」）
  - `cmd 325`（父菜单）/ `326..333`：Home 卡片显示开关（**顶级子菜单**，不进「面板与工具」；P2A 必做，Pass 3 仅兜底）
- **「面板与工具」项数**：Pass 2A 后 = **13 项**（+日历 311），Pass 2B 后 = **15 项**（+Stash 312、系统详情 314）。**Pass 3 核心不往「面板与工具」加任何项**，应保持 **15 项**；不要改 `tools/verify-panels.py` 的 `ITEMS`/`PANELS`、`tools/verify-startmenu.py` 的 `PANEL_ITEMS`，除非发现前批少/多了项需修正（修正在报告写清）。
- 若 Pass 3 执行前 **M-05 截图历史面板模块**已交付并要接：建议 `cmd = 508`、`panel_id = 19`，**先由协调者写进 `MENU-IDS.md`**；推荐放**顶级菜单**「截图历史…」，不进「面板与工具」（保持 15 项）；若产品决定放进「面板与工具」，则子菜单 **15 → 16 项**，必须同步 `tools/verify-panels.py`（`ITEMS` 加「截图历史」、`PANELS` 加尺寸）、`tools/verify-startmenu.py`（`PANEL_ITEMS` 16 项与文案断言）以及 `tools/verify-wave2-panels.py`（如有列表断言）。本批核心不要接它。
- 其它已登记但**不由本批改**：`313`（pill，P2C）、`500/501/502/503–507`（P2D/P2E）、`360–459`（Steam，P2D）、`318/322/323`（P2E）。若发现 Pass 2 未接而本批兜底，先确认不与现有 `comp_host.cpp` 冲突。

### 0.3 GUI 互斥锁（最高优先级，违反会毁掉并行 worker）

- 这台电脑所有工作树共享同一物理桌面与 `tidebar.exe` 进程名。**严禁在 GUI 锁之外启动 `tidebar.exe`、运行任何会启动它的 `tools/verify-*.py` 或 `m0_gate.py`、或 `taskkill /F /IM tidebar.exe`。**
- 所有实机测试一律用 `E:/CodingXM/Tidebar/.collab/gui_run.py` 包装（它自动获取原子目录锁、每 0.2s 最小化 Orca/大 UWP 窗口、结束只恢复运行前可见窗口；**默认 cwd 为调用时目录**，请在你自己工作树根目录执行）：
  ```powershell
  # 单个 verify
  $env:PYTHONUTF8="1"; python E:/CodingXM/Tidebar/.collab/gui_run.py --owner pass3 -- python tools/verify-pass3-shot.py
  # 官方 M0（19 项）
  $env:PYTHONUTF8="1"; python E:/CodingXM/Tidebar/.collab/gui_run.py --owner pass3 -- python tools/run_quiet_gate.py
  # 等价：... -- python tools/tests/m0_gate.py
  ```
- **禁止嵌套 `gui_run.py`**（会等自己死锁）。`tools/run_quiet_gate.py` 本身不加锁，`gui_run.py -- python tools/run_quiet_gate.py` 是安全的。
- 等锁最长 45 分钟；拿到锁后机器上只有你自己的 `tidebar.exe`。进入 `gui_run.py` 前若看到 `E:/CodingXM/Tidebar/.collab/GUI_MUTEX` 存在（别人在跑像素测试），跑重型 `blood build` 前每 ~15s 让一次，避免抢 CPU 导致弹簧漏采样。
- Python 子进程捕获文本统一 `encoding="utf-8", errors="replace"`，环境带 `PYTHONUTF8=1`；`m0_gate.py` 子进程 GBK 问题由 `PYTHONUTF8=1` 规避。

### 0.4 安全红线（测试绝不能违反）

- 绝不隐藏用户真实任务栏（所有生存/任务栏相关测试 `TIDEBAR_SURVIV_MOCK=1` + `TIDEBAR_SURVIV_DIR=<临时>`）；绝不执行电源动作（锁屏/睡眠/重启/关机/注销）；绝不执行真实卸载；绝不点 Win+L。
- **X-04**：测试绝不 `SendInput`/`keybd_event` 模拟真实音量键，绝不永久改用户主音量/静音，绝不长期安装钩子；只测 `volkey_ctrl` 纯模型、`tools/probe_volkey.py`（`tb_vk_test_inject` + 0.5s 启停）、菜单 320 勾选与进程退出无残留。若确实要测试 hook 安装，测完必须 `set_enabled(0)` 并确认 `enabled()==0`。
- **E-04**：保存前生成**唯一新路径**；`tb_shot_burn_png` 会原子替换输入路径，**只能对刚保存的新 PNG 调用**；绝不把用户历史/原图路径传给它。测试把 `USERPROFILE`/`APPDATA`/`LOCALAPPDATA` 重定向到临时沙箱（见 §5），不碰真实 `Pictures\Tidebar`；测后清理沙箱。
- **A-10 / Onboarding**：`finish_plan` 的 `taskbar_mode==REPLACE` 强制 `task_mode = 0`，**绝不从向导直接隐藏任务栏**；替代仍走既有「安全与任务栏」确认 + `recovery.json` + guard；测试不点真实隐藏确认。
- **多显示器**：默认 `g_mon_override=false`，单屏菜单 321 是 no-op；测试绝不移动真实窗口到屏幕外；若做双屏实机，记录原位置并恢复。
- **AI/隐私**：不访问外网、不读取/打印真实用户通知/剪贴板/账号正文；F-01 fixture 只放临时沙箱；`ai-accounts.json` 只本地。验证码、剪贴板正文、通知正文不得写入任何日志/截图文件名。
- **配置保护**：所有写配置的测试优先重定向 `APPDATA`/`LOCALAPPDATA`/`USERPROFILE` 到临时目录（见 §5）；不能重定向的路径（如真实开始菜单/注册表/任务栏）只做只读或 MOCK；必要时完整备份并在 `finally` 恢复。
- 不打印 API key；不修改/删除无关 `design/` 之外的文件；测试结束清理自起 dummy 进程与 `tidebar.exe`。

---

## 1. 函数签名速查（原样核对，禁止猜名）

### 1.1 多显示器：`tidebar.bridge_mon.Native`（`src/monitor_bridge.blood`）

```blood
namespace tidebar.bridge_mon
extern service Native {
    fn refresh() -> i32 = "tb_mon_refresh";
    fn count() -> i32 = "tb_mon_count";
    fn x(i: i32) -> f32 = "tb_mon_x";
    fn y(i: i32) -> f32 = "tb_mon_y";
    fn w(i: i32) -> f32 = "tb_mon_w";
    fn h(i: i32) -> f32 = "tb_mon_h";
    fn work_x(i: i32) -> f32 = "tb_mon_work_x";
    fn work_y(i: i32) -> f32 = "tb_mon_work_y";
    fn work_w(i: i32) -> f32 = "tb_mon_work_w";
    fn work_h(i: i32) -> f32 = "tb_mon_work_h";
    fn is_primary(i: i32) -> i32 = "tb_mon_is_primary";
    fn scale(i: i32) -> f32 = "tb_mon_scale";
    fn index_for_point(px: i32, py: i32) -> i32 = "tb_mon_index_for_point";
    fn current_index() -> i32 = "tb_mon_current_index";
    fn move_window(x: f32, y: f32, w: f32, h: f32) -> i32 = "tb_mon_move_window";
    fn set_monitor_rect(left: f32, top: f32, right: f32, bottom: f32, scale: f32) = "tb_set_monitor_rect";
}
```

`src/monitor_policy.blood`（`tidebar.monitor_policy`）关键签名与常量：

```blood
pub const MON_ONLY_PRIMARY: i32 = 0
pub const MON_ALL_SCREENS: i32 = 1
pub const POLICY_ALL_WINDOWS: i32 = 0
pub const POLICY_SCREEN_ONLY: i32 = 1
pub const XOFF_LIMIT: i32 = 2000
pub const TIER_NONE: i32 = -1
pub const TIER_MAX: i32 = 2
@derive(Copy) pub struct DockTarget { x: f32, y: f32, w: f32, h: f32 }
@derive(Copy) pub struct MonRect { x: i32, y: i32, w: i32, h: i32 }
@derive(Copy, std.Json) pub struct PerMonOverride { mon_key: i32, xoff_dip: i32, tier: i32, has_override: i32 }
@derive(std.Json) pub struct OverrideList { version: i32, items: Vec<PerMonOverride> }
@derive(Copy) pub struct WindowMonitor { center_x: i32, center_y: i32, monitor_id: i32 }
pub fn dock_rect_for_monitor(work_x: f32, work_y: f32, work_w: f32, work_h: f32, scale: f32,
                             bar_w_dip: f32, bar_h_dip: f32, pos_top: i32, margin_dip: f32) -> DockTarget
pub fn dock_screen_indices(count: i32, primary_index: i32, policy: i32) -> Vec<i32>
pub fn clean_overrides(overrides: Vec<PerMonOverride>) -> Vec<PerMonOverride>
pub fn xoff_for_override(overrides: Vec<PerMonOverride>, mon_id: i32, fallback_xoff: i32) -> i32
pub fn tier_for_override(overrides: Vec<PerMonOverride>, mon_id: i32, fallback_tier: i32) -> i32
pub fn apply_xoff_override(mut list: Vec<PerMonOverride>, mon_id: i32, xoff: i32) -> Vec<PerMonOverride>
pub fn to_json(overrides: Vec<PerMonOverride>) -> str
pub fn from_json(text: str) -> Vec<PerMonOverride>
pub fn monitor_of_point(px: i32, py: i32, rects: Vec<MonRect>) -> i32
pub fn window_monitor_for_rect(rc: MonRect, rects: Vec<MonRect>, fallback_id: i32) -> WindowMonitor
pub fn visible_for_screen(wm: WindowMonitor, screen_mon_id: i32, policy: i32) -> bool
```

`win/monitors.cpp` 导出（`extern "C"`，只 `user32`，无 `native.h`、无 `WinMain/main`）：`tb_mon_refresh`、`tb_mon_count`、`tb_mon_x/y/w/h`、`tb_mon_work_x/y/w/h`、`tb_mon_is_primary`、`tb_mon_scale`、`tb_mon_index_for_point`、`tb_mon_current_index`、`tb_mon_move_window`（16 个函数，均 `__declspec(dllexport)`）。
**注意**：`set_monitor_rect` 的 C 符号 `tb_set_monitor_rect` **不在 `monitors.cpp` 内**，必须按 §3.1 在 `win/comp_host.cpp` 中新增，否则 link 失败。

### 1.2 首启向导：`tidebar.onboarding` / `tidebar.panel_onboarding`

```blood
// 常量
pub const STEP_WELCOME: i32 = 0
pub const STEP_ISLANDS: i32 = 1
pub const STEP_ORDER: i32 = 2
pub const STEP_TAKEOVER: i32 = 3
pub const STEP_DONE: i32 = 4
pub const STEP_COUNT: i32 = 5
pub const PROGRESS_COUNT: i32 = 4
pub const ISLAND_COUNT: i32 = 5
pub const ISLE_APPS: i32 = 0
pub const ISLE_CLOCK: i32 = 1
pub const ISLE_DESK: i32 = 2
pub const ISLE_SYS: i32 = 3
pub const ISLE_EXTRA: i32 = 4
pub const MODE_COEXIST: i32 = 0
pub const MODE_REPLACE: i32 = 1
pub const PRIVACY_LOCAL_FIRST: i32 = 1
pub const ONBOARD_VERSION: i32 = 1
// 函数
pub fn state_new() -> Wizard
pub fn step_valid(step: i32) -> bool
pub fn island_valid(idx: i32) -> bool
pub fn island_enabled(w: Wizard, idx: i32) -> bool
pub fn enabled_count(w: Wizard) -> i32
pub fn toggle_island(mut w: Wizard, idx: i32) -> bool
pub fn move_island(mut w: Wizard, pos: i32, dir: i32) -> bool
pub fn set_mode(mut w: Wizard, mode: i32) -> bool
pub fn set_confirm_takeover(mut w: Wizard, on: bool) -> bool
pub fn toggle_confirm_takeover(mut w: Wizard) -> bool
pub fn can_next(w: Wizard) -> bool
pub fn next(mut w: Wizard) -> bool
pub fn back(mut w: Wizard) -> bool
pub fn finish_plan(w: Wizard) -> Plan
pub fn wizard_done_json(done: bool, lang: i32) -> str
pub fn auto_open_allowed(settings_json_exists: bool, reset_flag: bool, env_no_onboard: bool) -> bool
```

```blood
// tidebar.panel_onboarding
pub const W: f32 = 560.0
pub const H: f32 = 460.0
pub const ID_BACK: i32 = 10
pub const ID_NEXT: i32 = 11
pub const ID_ISLAND_BASE: i32 = 20
pub const ID_UP_BASE: i32 = 30
pub const ID_DOWN_BASE: i32 = 40
pub const ID_MODE_COEXIST: i32 = 50
pub const ID_MODE_REPLACE: i32 = 51
pub const ID_CONFIRM_TAKEOVER: i32 = 52
pub const OB_FINISHED: i32 = 100
pub fn hit(x: f32, y: f32, w: tidebar.onboarding.Wizard) -> i32
pub fn click(id: i32, mut w: tidebar.onboarding.Wizard) -> i32
pub fn draw(px: f32, py: f32, p: tidebar.palette.Palette, w: tidebar.onboarding.Wizard)
```

### 1.3 E-04 截图标注、烧录与历史

```blood
// tidebar.shot_annotate（src/shot_annotate.blood）
pub const KIND_LINE: i32 = 1
pub const KIND_RECT: i32 = 2
pub const KIND_FREE: i32 = 3
pub const KIND_ARROW: i32 = 4
pub const MIN_WIDTH: f32 = 1.0
pub const MAX_WIDTH: f32 = 32.0
pub const DEFAULT_WIDTH: f32 = 6.0
pub const DEFAULT_COLOR: u32 = 0xFFFF5A5F
pub const DEFAULT_KIND: i32 = KIND_LINE
pub const HUD_TOGGLE: i32 = 1
pub const HUD_UNDO: i32 = 2
pub const HUD_REDO: i32 = 3
pub const HUD_CLEAR: i32 = 4
pub fn new() -> Doc
pub fn clamp_kind(kind: i32) -> i32
pub fn clamp_width(w: f32) -> f32
pub fn swatch_color(i: i32) -> u32
pub fn brush_width(i: i32) -> f32
pub fn count(d: Doc) -> i32
pub fn op_count(d: Doc) -> i32
pub fn is_drawing(d: Doc) -> bool
pub fn begin_stroke(mut d: Doc, kind: i32, color: u32, width: f32, x: f32, y: f32) -> i32
pub fn add_point(mut d: Doc, x: f32, y: f32)
pub fn end_stroke(mut d: Doc)
pub fn undo(mut d: Doc) -> bool
pub fn redo(mut d: Doc) -> bool
pub fn clear(mut d: Doc)
pub fn segments(d: Doc) -> Vec<Seg>
pub fn line_points(ax: f32, ay: f32, bx: f32, by: f32, max_step: f32) -> Vec<P2>
pub fn to_capture(vx: f32, vy: f32, ox: i32, oy: i32, vw: i32, vh: i32) -> (f32, f32)
pub fn to_panel_local(cx: f32, cy: f32, vw: i32, vh: i32) -> (f32, f32)
pub fn pack_segs(segs: Vec<Seg>, dx: f32, dy: f32) -> Vec<u8>
pub fn hex6(v: u32) -> str
pub fn fmt_f2(x: f32) -> str
pub fn pack_for_png(d: Doc, origin_x: f32, origin_y: f32, scale: f32) -> str
pub fn hud_x(i: i32) -> f32
pub fn hud_hit(x: f32, y: f32, annotating: bool) -> i32
```

```blood
// tidebar.shot_history（src/shot_history.blood）
pub const MAX_KEEP_DEFAULT: i32 = 60   // PRD 写 50：Pass 3 初始化显式 hist_new(50)
pub const MAX_KEEP_MAX: i32 = 500
pub const TAG_REGION: str = "region"
pub const TAG_WINDOW: str = "window"
pub const TAG_FULLSCREEN: str = "fullscreen"
pub const FLY_DUR_MS: i64 = 380
pub const FLY_TARGET_W: f32 = 48.0
pub const FLY_MIN_SCALE: f32 = 0.1
pub const AUTO_HIDE_MS: i64 = 6000
@derive(std.Json) pub struct ShotEntry { id: i32, path: str, w: i32, h: i32, saved_min: i32, tag: str }
@derive(std.Json) pub struct Hist { items: Vec<ShotEntry>, next_id: i32, max_keep: i32 }
pub fn clamp_keep(k: i32) -> i32
pub fn clamp_tag(tag: str) -> str
pub fn hist_new(max_keep: i32) -> Hist
pub fn count(h: Hist) -> i32
pub fn find_path(h: Hist, path: str) -> i64
pub fn push(mut h: Hist, path: str, w: i32, h_px: i32, min: i32, tag: str) -> i32
pub fn remove(mut h: Hist, id: i32) -> bool
pub fn recent_paths(h: Hist, n: i32) -> Vec<str>
pub fn sanitize(h: Hist) -> Hist
pub fn to_json(h: Hist) -> str
pub fn from_json(s: str) -> Hist
@derive(Copy) pub struct FlyAnim { active: bool, start_ms: i64, elapsed_ms: i64, dur_ms: i64, from_x: f32, from_y: f32, to_x: f32, to_y: f32, start_w: f32 }
pub fn fly_start(fx: f32, fy: f32, tx: f32, ty: f32, start_w: f32, reduced: bool) -> FlyAnim
pub fn fly_start_at(fx: f32, fy: f32, tx: f32, ty: f32, start_w: f32, reduced: bool, now_ms: i64) -> FlyAnim
pub fn ease_out_cubic(t: f32) -> f32
pub fn fly_target_scale(start_w: f32) -> f32
pub fn fly_pos(f: FlyAnim, now_ms: i64) -> (f32, f32, f32, i32)
pub fn fly_tick(mut f: FlyAnim, now_ms: i64) -> i32
@derive(Copy) pub struct AutoHide { open_ms: i64, started_ms: i64, active: bool }
pub fn auto_start(now_ms: i64, duration_ms: i64) -> AutoHide
pub fn auto_tick(mut a: AutoHide, now_ms: i64) -> bool
pub fn auto_cancel(mut a: AutoHide)
pub fn auto_remaining_ms(a: AutoHide, now_ms: i64) -> i64
```

```blood
// tidebar.bridge_shot_burn（src/shot_burn_bridge.blood）
extern service Native {
    fn burn_png(path_addr: u64, path_len: u64, data_addr: u64, data_len: u64) -> i32 = "tb_shot_burn_png";
}
```

`win/shot_burn.cpp`：`tb_shot_burn_png`（`__declspec(dllexport)`，无 `WinMain/main`、自包含，含 `windowscodecs`/`gdi32`/`ole32`）；返回烧录线段数 `>=0`（空数据返回 0 不动文件）或负码 `-1..-6`。**它会原地原子替换输入 PNG**，所以只能传新文件。`win/screenshot.cpp` 的 `tb_shot_save_png` 使用 `GENERIC_WRITE`、无独占创建，文件名来自 `screenshot.filename_for(unix_secs)`（秒级 UTC），**Pass 3 保存前必须自己检查冲突生成唯一新文件名**。

```blood
// tidebar.panel_shot（当前已有；draw_chrome 签名）
pub fn draw_chrome(px: f32, py: f32, p: tidebar.palette.Palette, sel: tidebar.layout.Rect,
                   src: tidebar.screenshot.Rect, cx: f32, cy: f32, mag_on: bool, handles: bool)
    needs { tidebar.bridge.Win, std.mem.Arena }
```

### 1.4 X-04 音量键：`win/volkey_hook.cpp` / `bridge_vk` / `volkey_ctrl`

```blood
// tidebar.volkey_ctrl（src/volkey_ctrl.blood）
pub const STEP: i32 = 2
pub const THROTTLE_MS: i64 = 20
@derive(Copy) pub struct VkState { enabled: bool, muted_cache: i32, vol_cache: i32, accum_step: i32, last_apply_ms: i64 }
pub fn new_state() -> VkState
pub fn set_enabled(mut st: VkState, on: bool)
pub fn pending_step(st: VkState) -> i32
pub fn plan_apply(mut st: VkState, ev: i32, now_ms: i64, cur_vol: i32, cur_mute: i32) -> (i32, i32, i32)
pub fn flush(mut st: VkState, now_ms: i64, cur_vol: i32, cur_mute: i32) -> (i32, i32, i32)
```

```blood
// tidebar.bridge_vk（src/volkey_hook_bridge.blood）
extern service Native {
    fn supported() -> i32 = "tb_vk_supported";
    fn enabled() -> i32 = "tb_vk_enabled";
    fn set_enabled(on: i32) -> i32 = "tb_vk_set_enabled";
    fn poll() -> i32 = "tb_vk_poll";
    fn set_menu_checked(on: i32) = "tb_set_volkey_checked";
}
```

`win/volkey_hook.cpp` 导出：`tb_vk_supported`（恒 1）、`tb_vk_enabled`、`tb_vk_set_enabled`、`tb_vk_poll`、`tb_vk_test_inject`（仅测试）；**不定义 `WinMain`/`main`**，自包含、无 `native.h`；`tb_set_volkey_checked` 当前**不存在**，必须在 `win/comp_host.cpp` 加。若 Pass 2C 已接 pill，使用其实际变量名（见 `CONTRACT-PASS2C-RESULT.md`）；音量模型语义见 CONTRACT-X04 §1/§2。

### 1.5 C-03 `focus_link` / `focus_aux`

```blood
// tidebar.focus_link（src/focus_link.blood，22 tests）
pub const PHASE_IDLE: i32 = 0
pub const PHASE_FOCUS: i32 = 1
pub const PHASE_BREAK: i32 = 2
pub const ACT_NONE: i32 = 0
pub const ACT_DND_REQUEST_ENABLE: i32 = 1
pub const SIG_CHIME: i32 = 1
pub const SIG_PILL_TIMER: i32 = 2
pub const SIG_DND_RESTORE: i32 = 4
pub const BEEP_ASTERISK: i32 = 0
pub const BEEP_OK: i32 = 1
pub const BEEP_EXCLAMATION: i32 = 2
pub const REMINDER_INTERVAL_MS: i64 = 30 * 60 * 1000
pub const REMINDER_THRESHOLD_PCT: i32 = 15
pub const MAX_FRAME_DT_MS: i32 = 5000
@derive(Copy) pub struct LinkCfg { auto_dnd: bool, sound_on: bool, toast_pill: bool }
@derive(Copy) pub struct LinkState { phase: i32, dnd_active_by_us: bool, prior_dnd: i32, signal_latched: bool, chime_played: bool }
pub fn cfg_default() -> LinkCfg
pub fn cfg_from_ints(auto_dnd: i32, sound_on: i32, toast_pill: i32) -> LinkCfg
pub fn cfg_toggle_auto_dnd(c: LinkCfg) -> LinkCfg
pub fn cfg_toggle_sound(c: LinkCfg) -> LinkCfg
pub fn cfg_toggle_toast(c: LinkCfg) -> LinkCfg
pub fn state_new() -> LinkState
pub fn phase_name(phase: i32) -> str
pub fn signal_has(mask: i32, bit: i32) -> bool
pub fn pomo_focus_begin(mut s: LinkState, prior_dnd: i32, cfg: LinkCfg) -> i32
pub fn on_pomo_signal(mut s: LinkState, is_focus_finished: bool, cfg: LinkCfg) -> i32
pub fn pomo_break_begin(mut s: LinkState)
pub fn on_pomo_pause(mut s: LinkState)
pub fn on_pomo_reset(mut s: LinkState) -> i32
pub fn sync_pomo_state(mut s: LinkState, pomo_phase: i32, running: bool, prior_dnd: i32, cfg: LinkCfg) -> i32
pub fn on_timer_signal(cfg: LinkCfg) -> i32
pub fn elapsed_real(prev_mono: i64, now_mono: i64) -> i64
pub fn sanitize_dt_ms(dt_ms: i32) -> i64
pub fn once_reminder_due(last_ms: i64, now_ms: i64, interval_ms: i64) -> bool
pub fn reminder_key(account: i32, window_i: i32, threshold_pct: i32) -> str
```

```blood
// tidebar.bridge_fa（src/focus_aux_bridge.blood；若 Pass 2C 已 provide 则不重复）
extern service Native {
    fn supported() -> i32 = "tb_fa_supported";
    fn beep(style: i32) -> i32 = "tb_fa_beep";
    fn dnd_query() -> i32 = "tb_fa_dnd_query";
    fn open_focus_settings() -> i32 = "tb_fa_open_focus_settings";
}
pub const BEEP_ASTERISK: i32 = 0
pub const BEEP_OK: i32 = 1
pub const BEEP_EXCLAMATION: i32 = 2
```

`win/focus_aux.cpp`：`tb_fa_supported/beep/dnd_query/open_focus_settings`，无 `WinMain/main`、无 `native.h`；`tb_fa_beep` 在 `TIDEBAR_SILENT_BEEP=1`/`TIDEBAR_TEST_SILENT=1` 时静默返回 1；`dnd_query` 只读注册表；**绝不写系统 DND**。

### 1.6 F-01 多账户：`tidebar.ai_accounts` / `ai_usage` / `ai_remind`

```blood
// tidebar.ai_accounts（src/ai_accounts.blood，29 tests）
pub const SRC_CLAUDE_STATUSLINE: i32 = 1
pub const SRC_CLAUDE_FILE: i32 = 2
pub const SRC_CODEX: i32 = 3
pub const SRC_T3: i32 = 4
pub const DEFAULT_MAX_AGE_SEC: i64 = 86400
pub struct SourceBlob { source_kind: i32, account_hint: str, raw: str, stamp_sec: i64 }
pub struct AcctEntry { key_str: str, label: str, source_kind: i32, provider: i32, used_5h: i32, used_week: i32, reset_5h: i32, reset_week: i32 }
@derive(std.Json) pub struct AccountSourceCfg { provider: i32, label: str, path: str }
pub fn provider_for_source(source_kind: i32) -> i32
pub fn key_of(provider: i32, account_hint: str) -> str
pub fn label_of(provider: i32, account_hint: str) -> str
pub fn source_kind_for_provider(provider: i32) -> i32
pub fn decode_accounts_config(text: str) -> Vec<AccountSourceCfg>
pub fn parse_blob(blob: SourceBlob, now_sec: i64) -> Option<tidebar.ai_usage.AccountUsage>
pub fn has_5h(u: tidebar.ai_usage.AccountUsage) -> bool
pub fn has_week(u: tidebar.ai_usage.AccountUsage) -> bool
pub fn effective_stamp(stamp_sec: i64, now_sec: i64) -> i64
pub fn is_stale_source(blob: SourceBlob, newest_stamp_of_others: i64, now_sec: i64, max_age_sec: i64) -> bool
pub fn to_usage(e: AcctEntry) -> tidebar.ai_usage.AccountUsage
pub fn collect(blobs: Vec<SourceBlob>, now_sec: i64) -> Vec<AcctEntry>
pub fn collect_with(blobs: Vec<SourceBlob>, now_sec: i64, max_age_sec: i64) -> Vec<AcctEntry>
```

```blood
// tidebar.ai_usage（已有；关键签名/常量）
pub const PROVIDER_CLAUDE: i32 = 0
pub const PROVIDER_CODEX: i32 = 1
pub const PROVIDER_T3: i32 = 2
pub fn candidate_paths(provider: i32) -> Vec<str> needs { std.sys.Env }
pub fn read_text_or_empty(path: str) -> str needs { std.sys.Fs }
pub fn load_local(provider: i32, now_sec: i64) -> Option<AccountUsage> needs { std.sys.Env, std.sys.Fs }
pub fn parse_for_provider(provider: i32, src: str, now_sec: i64) -> Option<AccountUsage>
// tidebar.ai_remind
pub const ACT_NONE: i32 = 0
pub const ACT_WARN: i32 = 1
pub const ACT_EXHAUSTED: i32 = 2
pub const ACT_RECOVER: i32 = 3
@derive(Copy) pub struct AcctAlert { acct_key: u32, used_warn_armed: bool, exhausted_armed: bool, recover_armed: bool, last_warn_ms: i64 }
pub fn acct_key_of(label: str) -> u32
pub fn alert_new(acct_key: u32) -> AcctAlert
pub fn update_all(states: Vec<AcctAlert>, keys: Vec<u32>, p5: Vec<i32>, pw: Vec<i32>, now_ms: i64) -> (Vec<AcctAlert>, Vec<i32>)
pub fn alert_text(kind: i32, label: str, pct: i32) -> (str, str)
pub fn effective_pct(five_pct: i32, week_pct: i32) -> i32
```

`panel_ai`（已有）：`W: f32 = 420.0`、`H: f32 = 320.0`、`ROW_Y0=48.0`、`ROW_PITCH=88.0`、`ROW_H=80.0`；`draw_lang(px, py, p, u0: Option<AccountUsage>, u1: Option<AccountUsage>, u2: Option<AccountUsage>, lang: i32)`；`draw(...)` 同 3 行。

### 1.7 兜底模块签名（仅当前批依赖仍缺失时用）

- Home 卡片（P2A 必做，兜底）：
  ```blood
  // tidebar.home_cards_cfg
  pub const CARD_CALENDAR: i32 = 1; pub const CARD_AGENDA: i32 = 2; pub const CARD_TODO: i32 = 3; pub const CARD_MUSIC: i32 = 4
  pub const CARD_TIMER: i32 = 5; pub const CARD_NOTES: i32 = 6; pub const CARD_WEATHER: i32 = 7; pub const CARD_SYS: i32 = 8
  pub const CARD_COUNT: i32 = 8
  pub const MASK_MUSIC: i32 = 1; pub const MASK_TIMER: i32 = 2; pub const MASK_LIST: i32 = 4; pub const MASK_WEEK: i32 = 8
  pub const MASK_AGENDA: i32 = 16; pub const MASK_NOTES: i32 = 32; pub const MASK_WEATHER: i32 = 64; pub const MASK_SYS: i32 = 128
  pub fn cfg_default() -> Cfg
  pub fn is_enabled(c: Cfg, card_id: i32) -> bool
  pub fn set_enabled(mut c: Cfg, card_id: i32, on: bool) -> Cfg
  pub fn mask_for(c: Cfg) -> i32
  pub fn to_json(c: Cfg) -> str
  pub fn from_json(s: str) -> Cfg
  // tidebar.panel_home
  pub fn home_draw_cfg(px: f32, py: f32, p: tidebar.palette.Palette, state: HomeState, board: tidebar.notes.Board,
                       today: i32, mins: i32, timer_label: str, clips: Vec<HomeClip>, events: Vec<HomeEvent>, mask: i32, lang: i32)
  pub fn home_hit_cfg(mask: i32, state: HomeState, x: f32, y: f32) -> i32
  ```
  菜单 `cmd 326..333`（`card_id = cmd - 325`）；`bridge.blood` 的 `Win` service 加 `fn set_home_cards_mask(mask: i32) = "tb_set_home_cards_mask";`；`comp_host.cpp` 加 `int g_home_cards_mask = 191;`、`tb_set_home_cards_mask` 导出、`tb_menu` 顶级子菜单「Home 卡片显示开关」（8 项，按位 `MF_CHECKED`）。**若 `CONTRACT-PASS2A-RESULT.md` 显示已接，不重复。**
- `kbd_nav` / UIA（P2E 软覆盖）：见 `CONTRACT-S4B-G02.md` §2.3/§2.4；若 P2E 未接，Pass 3 只负责在 main 接 `kbd_nav.ring_*`/`keyboard_activity` 与焦点环绘制；相关签名：`ring_new()`, `ring_with(ids)`, `ring_set_ids(mut r, ids)`, `ring_reset(mut r)`, `focus_node(mut r, id)`, `tab_next(mut r, shift)`, `arrow_move(mut r, vk)`, `activate_key(vk)`, `current_id(r)`, `ring_count(r)`, `focus_ring_rect(x,y,w,h)`（以 `src/kbd_nav.blood` 实际为准）。
- `preview_fluid`：`CONTRACT-PREVIEW-FLUID.md`；默认 `liquid_bridge=0`、`preview_delay_pref=0`（默认仍 320ms，零像素变化）；若前批未接且时间不足，记录到报告留后续，不伪造。
- `drag_out` / `drag_model`（P2B 未做时）：`src/drag_model.blood` 的 `idle_gesture/press/r#move/up/cancel/armed/dragging/drop_outcome/outcome_fly_back`；`src/drag_out_bridge.blood` 的 `available/drag_files/last_effect`；`win/drag_out.cpp` 的 `tb_do_available/tb_do_drag_files/tb_do_last_effect`。仅 COPY，绝不删/改源文件；`SHDoDragDrop` 同步会阻塞主循环，只做 `SRC_STASH`/`SRC_SHOT` 单行按拖，不在 hover/frame 调用。

---

## 2. `package.blood` 追加清单与构建要点

先读当前 `package.blood` 的 `c_sources`（Pass 1 基线 22 项，Pass 2 可能已追加 `text_input.cpp`/`drop_target.cpp`/`uninstall.cpp`/`focus_aux.cpp`/`launch_ext.cpp`/`statusline_host.cpp`/`update_aux.cpp`/`uwp_apps.cpp`/`uia.cpp`/`vdesk.cpp`/`snap_place.cpp` 等）。**只追加尚未存在的以下项**（全部在 `win/` 下，路径带 `win/` 前缀、双引号）：

| 本批必须追加（若尚未存在） | 为何需要 | 依赖 / 编译性质 |
|---|---|---|
| `"win/monitors.cpp"` | 多显示器枚举 `tb_mon_*` | 仅 `user32`；无 `native.h`；无 `WinMain/main`；无同名符号 |
| `"win/shot_burn.cpp"` | 标注烧录 `tb_shot_burn_png` | 仅 `windowscodecs`/`gdi32`/`ole32` + C++ 标准库；**不在现有 `blood build` 验证过**，首次加入后必须 `blood build`；无 `WinMain/main` |
| `"win/volkey_hook.cpp"` | 音量键钩子 `tb_vk_*` | 仅 `user32` + 标准库；无 `WinMain/main`、无 `native.h`；不得有 `SendInput`/Core Audio 调用 |
| `"win/focus_aux.cpp"`（仅 P2C 未加） | 专注提示音/DND 只读查询 | `user32/advapi32/shell32` 已在 libs；无 `native.h`；无 `WinMain/main` |
| `"win/drag_out.cpp"`（仅 P2B 条件未做） | OLE 拖出 `tb_do_*` | `shell32/ole32/user32` 已在 libs；无 `native.h`；无 `WinMain/main` |

- **`libs` 本批不需要新增任何库**（`user32`、`gdi32`、`ole32`、`shell32`、`windowscodecs`、`winhttp`、`advapi32` 均已在 `package.blood:15`）。**特例提醒**：若 Pass 2E 未执行而本批要兜底 UIA（`win/uia.cpp`），必须在 `libs` 追加 `"uiautomationcore"`（`CONTRACT-S4B-G02.md` 要求，当前 `libs` 没有；本批核心不接 UIA）。若新 GitHub HTTP TU（§7）使用 `winhttp`，也已在 libs。
- `c_sources` 追加必须保持原数组与顺序，追加在后；不能覆盖 Pass 2 已加项；每加一个 `.cpp` 跑一次 `blood check`，全部加完后跑 `blood build -o dist/tidebar.exe` 并检查 PE 导入表无 `VCRUNTIME140*`/`MSVCP140*`/`MSVCR*`（`m0_gate.py` 也会查）。
- **符号冲突核对（已读源码）**：`tb_mon_*`、`tb_vk_*`、`tb_shot_burn_png`、`tb_do_*`、`tb_fa_*`、`tb_pb_*` 均唯一；`shot_burn.cpp` 与 `screenshot.cpp` 的内部 helper 均在匿名 namespace，无链接冲突；`monitors.cpp`/`volkey_hook.cpp`/`shot_burn.cpp`/`focus_aux.cpp`/`drag_out.cpp` 均无 `WinMain`/`main`/`DllMain`。`tb_set_monitor_rect`、`tb_set_volkey_checked`、`tb_set_home_cards_mask` 需在 `comp_host.cpp` 新增（当前不存在；`bridge_mon`/`bridge_vk` 直接引它们会链接失败）。
- **注意 `win/comp_host.cpp` 的 `tb_set_monitor_rect` 补丁引用 `tbhost::rebuild_all_surfaces()`、`place_windows(true)`、`g_scale`/`g_dpi`/`g_inited`/`g_hwnd`/`g_region_dirty`/`g_dirty_flag`**：先在当前 comp_host 确认这些符号名仍在（基线在）；若 Pass 2 改动导致名字漂移，按等价逻辑适配并跑 `blood check`/`blood build`。

---

## 3. 逐项接线步骤（小步快跑，每步 `blood check`）

> 每一步结束后立即 `blood check`；**不要一次性改完多个模块再查编译**。每个补丁都基于当时实际 `main.blood`/`comp_host.cpp` 的文本锚点，不要照抄旧行号。

### Step 0 — 读前批交接（必做）

1. `git log -1 --oneline` 记录基线；读 `CONTRACT-PASS1-RESULT.md`、已存在的 `CONTRACT-PASS2A-RESULT.md`…`CONTRACT-PASS2E-RESULT.md`、`MENU-IDS.md`、`docs/verify/decisions.md`（尤其 M3 口径是否已被用户确认；若未确认，X-04 仍按默认 OFF 接但报告中写待确认）。
2. 检查当前 `src/main.blood` 的 `main()` 最内层 `provide`、`run_app` `needs`、`cmd` 分派、`panel_id` 分支、`pan_vis` 绘制、`set_menu_state` 调用、`package.blood` `c_sources`、`win/comp_host.cpp` `tb_menu` 位置与已有静态全局（`g_*_menu_checked`、`g_home_cards_mask`、`g_mon_override` 等）。
3. 检查前批是否已提供：`bridge_fa`（P2C）、`bridge_tin`/`home_cards`（P2A）、`bridge_drag`（P2B）、`bridge_vd`/`uia`（P2E）、`bridge_na`/`bridge_clip_paste`/`bridge_power`（Pass 1）。将需新增的 service 列成清单，用嵌套追加。

### Step 1 — 多显示器（A-11 / A-09 / X-02）

1. `package.blood` 追加 `"win/monitors.cpp"`（若未含）。
2. `win/comp_host.cpp` 按 `CONTRACT-MONITORS.md` §3 应用（15 行 + 菜单 321）：
   - 在全局状态区（`int g_task_mode = 0;` 附近）加 `bool g_mon_override = false; RECT g_mon_work{};`（若当前已有同类变量则合并，不重复定义）。
   - `place_windows()` 的 mon 选择改为 `if (g_mon_override) { mi.rcMonitor = g_mon_work; mi.rcWork = g_mon_work; } else { existing }`。
   - `tb_work_w()`/`tb_work_h()` 开头加 `if (g_mon_override) return (g_mon_work.right - g_mon_work.left) / g_scale; ...`。
   - 新增导出 `__declspec(dllexport) void tb_set_monitor_rect(float left, float top, float right, float bottom, float scale)`：参数 NaN 防护；`right > left+1 && bottom > top+1` 启用覆盖；合法 `scale` 更新 `g_scale`/`g_dpi`；`if (!g_inited || !g_hwnd) return; place_windows(true); tbhost::rebuild_all_surfaces(); g_region_dirty = true; g_dirty_flag = true;`。
   - 在 `tb_menu()` 的 `安全与任务栏` 子菜单之后、`打开设置文件夹` 之前加顶级 `AppendMenuW(m, MF_STRING, 321, L"移到下一显示器");`。
3. `src/main.blood`：
   - `main()` 最内层 provide 内嵌套 `provide { tidebar.bridge_mon.Native } { ... }`；`run_app` `needs` 追加 `, tidebar.bridge_mon.Native`。
   - 在 `parse_i64_str` 之后加 `arg_after_eq_i32(args, prefix)` 助手（见 CONTRACT-MONITORS §4.2；若 Pass 2 已有同名 helper 则复用）。
   - `Win.init` 成功后、`set_middle_mode` 之前：`refresh()` → `current_index()` → `mon_idx` → 处理 `--screen=N`（仅当 `mon_n0 > 1 && mon_init 合法 && mon_init != mon_idx` 时 `xoff=0.0`、`Win.set_xoff(0.0)`、读 `work_x/y/w/h`/`scale` → `set_monitor_rect(...)`）。**单屏 `mon_n0<=1` 时绝不调用 `set_monitor_rect`**。
   - 事件 `cmd` 分派（`cmd == 160` 之前）加 `cmd == 321`：`refresh()`，`mcnt > 1` 才环回 `(mon_idx + 1) % mcnt`，`xoff=0.0` + `Win.set_xoff(0.0)` + `set_monitor_rect(...)` + `repaint=true`；单屏 no-op。
   - 可选 P3 每屏持久化：`monitors.json` 用 `monitor_policy.xoff_for_override/apply_xoff_override/to_json/from_json`，失败回空；**默认不改布局**；若做，必须把 `main` 的 `xoff` 读写路径与拖拽结束处接好。不做则报告标注「PerMonOverride 模型已备未接」。
   - **不要改 `layout.arrange_full`、默认 bar 尺寸、`WIN0` 或 `set_menu_state` 参数**。
   - **不要用 `tb_mon_move_window` 做默认路径**：它内部用 `HWND_TOPMOST` 移动玻璃/阴影窗，可能改变 Z 序并影响 `m0_gate`/像素基线；优先 `set_monitor_rect`（`place_windows` 重排）；单屏默认不调用任何移动。
4. 验证：`blood check`；`blood test -k monitor_policy`（24）；`python tools/verify-monitors.py`（17/17，非 GUI）；后续 `verify-pass3-monitors.py` 在锁内跑单屏 no-op + `--screen=0`。

### Step 2 — 首启向导（A-10 / F-05 重播）

1. `win/comp_host.cpp`：在 `tb_menu()` 顶层 `面板与工具` 之后插：
   ```cpp
   // A-10: first-run onboarding wizard in the dock top-level menu (NOT 面板与工具).
   AppendMenuW(m, MF_STRING, 315, L"首启向导…");
   ```
   （只加顶级项，不改 `mpn` 子菜单，`verify-panels`/`verify-startmenu` 项数不变。）
2. `src/main.blood`（按 `CONTRACT-ONBOARDING.md` §3 适配当前 main；**不要照抄旧 `persist` 参数**）：
   - `run_app` 开头、`cfg` 加载前：
     ```blood
     let had_settings_file = std.sys.Fs.exists(tidebar.settings.path()) ?? false
     let onboard_env_off = match std.sys.Env.var("TIDEBAR_NO_ONBOARD") {
         .Some(v) => v == "1",
         .None => false,
     }
     let onboard_auto = tidebar.onboarding.auto_open_allowed(had_settings_file, reset_flag, onboard_env_off)
     ```
   - `while tidebar.bridge.Win.is_open() != 0 {` 之前：`let wiz = tidebar.onboarding.state_new()`；`let onboard_pending = onboard_auto`；若 `onboard_pending`：`panel_id = 16`、`panel_w = tidebar.panel_onboarding.W`、`panel_h = tidebar.panel_onboarding.H`、`prev_on=false`、`ov_on=false`、`tidebar.bridge.Win.set_key_mode(0)`、`repaint=true`、`onboard_pending=false`。
   - `cmd == 160` 之前：`cmd == 315` 重开（重置 `wiz = state_new()` 可选；推荐重置）；设置同样 6 行打开逻辑。
   - `panel_id == 5` 分支之前加 `panel_id == 16` 点击分支：`if ev.kind == 1 && in_panel { let oid = tidebar.panel_onboarding.hit(ev.x - pf_ev.rect.x, ev.y - pf_ev.rect.y, wiz); let act = tidebar.panel_onboarding.click(oid, mut wiz); if act == tidebar.panel_onboarding.OB_FINISHED { ... } repaint=true }`。
     - `OB_FINISHED` 内：`let plan = tidebar.onboarding.finish_plan(wiz)`；写回 `show_clock/show_apps/show_desk/show_sys`；**`if plan.taskbar_mode == MODE_REPLACE { task_mode = 0 }`**（强制不自动隐藏）；调用当前 `persist(...)`（以当前 main 的签名/参数为准，含 `xoff.to_i32()` 等）；`cfg_hash = tidebar.settings.raw_hash()`；可选写 `%APPDATA%\Tidebar\onboarding.json`（`wizard_done_json(true, cur_lang)`，用 `Win.write_atomic`）；`sm_close = true`。
   - `pan_vis == 5` 之前加 `pan_vis == 16` 绘制分支：`tidebar.panel_onboarding.draw(pf_vis.rect.x, pf_vis.rect.y, p, wiz)`。
   - `TIDEBAR_NO_ONBOARD` 的默认值/测试保护：所有既有测试若未传 `--reset` 但清空配置，需在测试包装里设 `TIDEBAR_NO_ONBOARD=1`（Pass 3 新增脚本与新文档写明）；m0 使用的 `verify-taskbar.py` 等带 `--reset` 不弹。
3. 验证：`blood check`；`blood test -k onboarding`（17 + 13 = 30）；后续 `verify-pass3-onboarding.py`（沙箱全新无 settings → 自动弹；`--reset` 不弹；完成写 settings；重启不弹；cmd 315 重开；不隐藏任务栏）。

### Step 3 — E-04 截图标注 / 烧录 / 历史数据闭环

> 先读 `CONTRACT-S6B-SHOT-BURN.md` §3–§4、`CONTRACT-SHOT-HISTORY.md` §3、当前 `main.blood` 的 `panel_id == 6`（基线 3045-3117）与 `pan_vis == 6`（基线 3868-3893）。**只对保存后的新文件 burn**。

1. `package.blood` 追加 `"win/shot_burn.cpp"`（若未含）。
2. `main()` provide 内嵌套 `provide { tidebar.bridge_shot_burn.Native } { ... }`；`run_app needs` 追加 `tidebar.bridge_shot_burn.Native`。
3. 状态（`let sh_hist: tidebar.screenshot.History = tidebar.screenshot.history_new()` 之后）：
   ```blood
   let ann = tidebar.shot_annotate.new()
   let ann_on = false
   let ann_drag = false
   let ann_hover: i32 = -1
   let ann_kind: i32 = tidebar.shot_annotate.KIND_LINE
   let sh_idx = shot_hist_load()          // 建议内部 hist_new(50)，对齐 PRD E-04「默认最近 50 张」
   let sh_fly = tidebar.shot_history.fly_start(0.0, 0.0, 0.0, 0.0, 1.0, true)
   let sh_card = tidebar.shot_history.AutoHide { open_ms: 0, started_ms: 0, active: false }
   ```
   在 `run_app` 之前加 `shot_hist_dir/path/load/save` 四个 helper（照 `CONTRACT-SHOT-HISTORY.md` §3.1；`shot_hist_load` 无文件时返回 `tidebar.shot_history.hist_new(50)`，不是 `hist_new(0)`）。
4. 进入截图面板的两处重置：`cmd == 285`（基线 2343-2364）与快捷设置 `qid == 902`（基线 2558-2579）在 `sh_hy = -1.0` 与 `set_key_mode(1)` 之间加：
   ```blood
   tidebar.shot_annotate.clear(mut ann)
   ann_on = false
   ann_drag = false
   ann_hover = -1
   ann_kind = tidebar.shot_annotate.KIND_LINE
   ```
5. `panel_id == 6` 事件分支：按 `CONTRACT-S6B-SHOT-BURN.md` §4.3 的**替换块**（HUD 点击开关/撤销/重做/清空；标注模式左键 `begin_stroke`；移动 `add_point`；抬起 `end_stroke`；数字 `1..4` 切工具；`Ctrl+Z`/`Ctrl+Y` 撤销重做；非标注模式保留原有框选/窗口悬停/放大镜/Enter）。
   - 注意当前保存分支（基线 3093-3109）：**保存前生成唯一新文件名**：`let base = tidebar.screenshot.filename_for(now_u)`，若 `std.sys.Fs.exists(full)` 则循环后缀 `_2`、`_3`…（如 `${dir}\\${stem}_${n}.png`，用 `std.text` 简单拼接，保持 `.png`），确保绝不覆盖已有文件；先确保目录 `make_dir_all(dir)`。
   - `save_png(...) != 0` 后：`let seg_txt = tidebar.shot_annotate.pack_for_png(ann, (sh_src.x - ox).to_f32(), (sh_src.y - oy).to_f32(), 1.0)`；若 `std.text.len(seg_txt) > 0`，构造 CStr 调 `tidebar.bridge_shot_burn.Native.burn_png(cp.as_ptr(), cp.len(), cd.as_ptr(), cd.len())`；**burn 失败不阻断保存**，可记录 `burn_rc` 到本地状态/后续 UI，但不要对已有原图重试覆盖。
   - 历史：`let sh_tag = if tidebar.screenshot.is_window_hover(sh_sel) { "window" } else { "region" }`；**必须在 `history_push(mut sh_hist, full, now_u)` 之前**做 `let _ = tidebar.shot_history.push(mut sh_idx, full.clone(), sh_src.w, sh_src.h, mins, sh_tag)` + `shot_hist_save(sh_idx)`；`history_push` 会 move `full`。
   - 飞入/自动收起：`let sh_cx = sh_src.x.to_f32() + sh_src.w.to_f32() * 0.5; let sh_cy = ...`；`sh_fly = tidebar.shot_history.fly_start_at(sh_cx, sh_cy, sh_cx, sh_cy, sh_src.w.to_f32(), reduced, mono_ms)`；`sh_card = tidebar.shot_history.auto_start(mono_ms, tidebar.shot_history.AUTO_HIDE_MS)`（PRD 允许时长可配；P2C 若已有消息停留配置可复用；默认 6000ms）。
   - 每帧在 `mono_ms` 累计/计时器 tick 后推进 `fly_tick`/`auto_tick`（仅 active 时 repaint）；**不伪造飞入/历史视觉**：当前无 pill shot kind/历史面板，飞入目标仍用选区中心（或 Pass 2C pill 已接时用 capsule 锚点），在报告中诚实写「状态机已接、无可见卡片 UI」。
6. `pan_vis == 6` 绘制：按 `CONTRACT-S6B-SHOT-BURN.md` §4.5 在 `panel_shot.draw_chrome(...)` 之后追加标注线段预览（**线宽/步长必须乘 `ann_k = ir.w / vw.to_f32()`**，与 `pack_for_png` 一致）与 HUD（标注/框选、撤销/重做/清空）。`segments` 返回的 `Seg` 有 `ax/ay/bx/by/width/argb`；绘制用 `tidebar.shot_annotate.to_panel_local` + `line_points` + `draw.circle`。
7. **不要误改** `sh_sel/sh_src/sh_drag` 的框选主流程；Esc 行为沿用现有全局 `ev.kind==8 && pad==27`（会关闭面板）；若产品要 Esc 仅取消选区，先记录到风险清单，不在本批擅自改全局行为。
8. 验证：`blood check`；`blood test -k shot_annotate/shot_history`（16/28）；`python tools/verify-shot-burn.py`（25/25 非 GUI）；`blood build`；后续 `verify-pass3-shot.py`（锁内）：开截图 → 切 HUD 标注画一笔/撤销 → 保存 → 断言新 PNG 存在且非空、像素与无标注对比有差异、`shot-history.json` 出现在沙箱 `APPDATA`、无原文件覆盖；`USERPROFILE` 指向沙箱。**不测不存在的 History UI/剪贴板图片复制**，在报告列为剩余。

### Step 4 — X-04 音量键接管（默认 OFF，实验性）

> **前置（必须读）**：`docs/verify/M3/spike-report.md §3` 与 `docs/verify/spikes/vol-osd.md`。结论是「硬件音量键被 LL 钩子吞掉 + Core Audio 自调已验证可用；原生 OSD 抑制观测受干扰/无法判定」。**不得宣称接管后不弹系统 OSD**；`decisions.md` 未确认前保持默认关/实验性；若协调者带来用户确认结果，按确认文案改菜单/文档。永远不要 `SendInput` 音量键做测试。

1. `package.blood` 追加 `"win/volkey_hook.cpp"`（若未含）。
2. `win/comp_host.cpp` 按 `CONTRACT-X04-VOLKEY.md` §3.2：
   - 全局 `int g_volkey_menu_checked = 0;`（`int g_task_mode = 0;` 之后；不放进 `tb_set_menu_state`）。
   - 导出：
     ```cpp
     __declspec(dllexport) void tb_set_volkey_checked(int32_t on) { g_volkey_menu_checked = on ? 1 : 0; }
     ```
   - `tb_menu()` 的 `安全与任务栏` 子菜单之后、`hidden_label`/`打开设置文件夹` 之前：
     ```cpp
     AppendMenuW(m, MF_STRING | (g_volkey_menu_checked ? MF_CHECKED : MF_UNCHECKED), 320, L"实验：接管音量键（默认关）");
     ```
3. `src/main.blood`：
   - `main()` provide 内嵌套 `provide { tidebar.bridge_vk.Native } { ... }`；`run_app needs` 追加 `, tidebar.bridge_vk.Native`。**必须有 Step 2 的 comp_host 导出，否则符号解析失败。**
   - 状态（`let cl_ms: i32 = 0` 附近）：`let vk_st = tidebar.volkey_ctrl.new_state()`；`let vk_menu_on: i32 = 0`。
   - 主循环 tick（`mono_ms += dt_ms.to_i64()` 之后、`timer.tick` 之前）：按 CONTRACT-X04 §3.3(d) 片段的轮询逻辑：若 `bridge_vk.Native.enabled() != 0`，最多 8 次 `poll()`；用 `bridge_sysext.Native.audio_volume()` / `audio_muted()` 读当前值（`>=0` 才处理）；`volkey_ctrl.plan_apply(mut vk_st, ev_vk, mono_ms, cv, cm)` → `act==1` 调 `audio_set_volume(nv)`，`act==2` 调 `audio_set_muted(nm)`；`pending_step != 0` 时 `flush` 同理。**若 P2C 已接 pill（读 `CONTRACT-PASS2C-RESULT.md` 实际变量名），在成功写入后推音量事件**：
     ```blood
     let vs = "${nv}%"
     let cap = if nm != 0 { "静音" } else { "音量" }
     let _ = tidebar.pill.pill_push(mut pill_st, tidebar.pill.event_new(tidebar.pill.KIND_VOLUME, vs, cap, 1500))
     ```
     （`pill_st` 用 Pass 2C 实际名；`panel_pill.volume_value` 从 text 解析 `NN%`，`volume_caption` 用 sub；mute 时 text 可仍为当前音量百分比、sub「静音」；mute 事件 `nm` 为 0/1，`nv` 用当前 `cv`）。
   - `cmd == 320` 分派（`cmd == 160` 之前）：切换 `let vk_want = if bridge_vk.Native.enabled() != 0 { 0 } else { 1 }; let _ = bridge_vk.Native.set_enabled(vk_want); repaint = true`。
   - 菜单同步（`set_menu_state(...)` 调用之后）：若 `enabled()` 变化，更新 `vk_menu_on`，调 `bridge_vk.Native.set_menu_checked(vk_on)` 与 `volkey_ctrl.set_enabled(mut vk_st, vk_on == 1)`。
   - 退出清理（`cmd == 161` 退出前与 `run_app` 末尾 `Win.close()` 之前）：`let _ = tidebar.bridge_vk.Native.set_enabled(0)`。
   - `idle_ms`：若 `bridge_vk.Native.enabled() != 0`，在原有分支中加一档 `32`（避免 250ms 拖慢音量键）；未启用时保持原值。
   - **不持久化开关**：每次启动默认关闭（若产品确认要记忆，必须设置专门字段并默认关；本批不做）。
   - **阻塞注意**：`tb_vk_set_enabled(0)` 内部 `PostThreadMessage(WM_QUIT)` + `UnhookWindowsHookEx` + `WaitForSingleObject`（最长约 1.5s + 0.5s 重试），启用/停用不可在 draw/frame/高频 tick 中调用；只在 `cmd 320` 事件/退出清理调用。
4. 验证：`blood check`；`blood test -k volkey_ctrl`（27）；`python tools/probe_volkey.py`（21/21，非 GUI，不按键）；后续 `verify-pass3-volkey.py`：菜单 320 默认未勾、点选后菜单勾选/状态（可关闭）、退出后进程结束；**不按真实音量键/不改用户音量/不长期装钩子**；若启用了 hook，测试结束前关闭并在报告写清。

### Step 5 — C-03 专注联动 `focus_link` 补缺

> 若 Pass 2C 已 provide `bridge_fa` 并接 `focus_aux` 提示音，跳过 service/包/菜单重复，只接 `focus_link` 状态与信号；若前批未做，本步一并补齐（`win/focus_aux.cpp` 加 `package.blood`、provide `bridge_fa`、`cmd 319` 按 `MENU-IDS` 与 CONTRACT-B6C）。

1. 缺则：`package.blood` 追加 `"win/focus_aux.cpp"`；provide `tidebar.bridge_fa.Native`；`run_app needs` 追加；`comp_host` `cmd 319` 若未存在（见 `CONTRACT-B6C-FOCUS.md`：独立 `g_sound_menu_checked` + setter，不增大 `tb_set_menu_state` 参数；若 Pass 2C 已实现则复用）。
2. `main.blood` 状态：`let fl_state = tidebar.focus_link.state_new()`；`let fl_cfg = tidebar.focus_link.cfg_from_ints(auto_dnd, sound_on, toast_pill)`（**默认 `auto_dnd=false`**；`sound_on` 默认 true、`toast_pill` 默认 true；`auto_dnd` 只能由用户显式设置开启，默认不可从配置意外打开）；`let fl_last_ms: i64 = 0` 如需。
3. 在 `timer.tick` / `timer.pomo_tick` 后（接在 P2C 已有信号处理处，**不要重复 consume 信号**：若 P2C 已消费 `tm_sig`/`pm_sig`，把 `focus_link` 调用插在消费信号之前或同一变量分支内；先读当前代码）：
   - 当 `pm.running && pm.phase == WORK`（或 `tidebar.focus_link.sync_pomo_state(mut fl_state, if pm.phase == ... { 0 } else { 1 }, pm.running, bridge_fa.Native.dnd_query(), fl_cfg)`）→ 返回 `ACT_DND_REQUEST_ENABLE` 时，**仅当用户开启 auto_dnd 才引导**（调用 `bridge_fa.Native.open_focus_settings()` 或本地提示；**测试环境绝不调用 open_focus_settings**）。
   - 番茄到点：`let sig = tidebar.focus_link.on_pomo_signal(mut fl_state, is_focus_finished, fl_cfg)`；若 `signal_has(sig, SIG_CHIME)` → `bridge_fa.Native.beep(BEEP_OK)`（`TIDEBAR_SILENT_BEEP` 下静默）；若 `SIG_PILL_TIMER` 且 P2C pill 已接 → `pill_push(KIND_TIMER, ...)`；若 `SIG_DND_RESTORE` → 本地轻提示/清 DND 占有，**不写系统注册表**。
   - 普通倒计时到点：`on_timer_signal(fl_cfg)` → chime + pill toast；无 DND 位。
   - 重置/退出：`on_pomo_reset(mut fl_state)` 返回 `SIG_DND_RESTORE` 时记录/提示；退出不写系统设置。
   - 睡眠/回拨：`elapsed_real(prev_mono, now_mono)` 与 `sanitize_dt_ms(dt_ms)` 只用于 UI/物理步进；计时器剩余时间按当前 `timer.blood` 的真实经过时间校正逻辑核对（不要给 `dt_ms` 做会导致睡眠少计时的截断）。若现有 `main` 的 `mono_ms += dt_ms` 已在 `frame_dt_ms` 中失真，需在报告中记录并用 `Win.frame_dt_ms()`/`elapsed_real` 核对；不擅自改 `timer.blood` 内部。
4. 验证：`blood check`；`blood test -k focus_link/focus_aux`（22 + 18）；`python tools/verify-focus-aux.py`（18/18）；P3 `verify-pass3-focus.py`：`TIDEBAR_SILENT_BEEP=1`/`TIDEBAR_TEST_SILENT=1`，验证默认 `auto_dnd=false`、到点不打开设置页、不写系统 DND 键、计时器 2 秒完成无异常；测试绝不触发真实系统提示音（环境静默）。

### Step 6 — F-01 多账户 `ai_accounts`（CONTRACT-AI-ACCOUNTS 路径 A）

1. 在 `run_app` 前加 helper（`period_of`/`env_text` 已有则复用，精确匹配现有签名）：
   ```blood
   // F-01 multi-account helper: first candidate file for `provider` that parses at `now_s`.
   priv fn ai_pick_raw(provider: i32, now_s: i64) -> str needs { std.sys.Env, std.sys.Fs } {
       let paths = tidebar.ai_usage.candidate_paths(provider)
       let i: u64 = 0
       while i < paths.len() {
           let t = tidebar.ai_usage.read_text_or_empty(paths[i])
           if std.text.len(t) > 0 && tidebar.ai_usage.parse_for_provider(provider, t, now_s).is_some() {
               return t
           }
           i += 1
       }
       ""
   }
   ```
   （若当前 main 已有同名 helper，合并复用，不重复定义。）
2. `run_app` 状态：`let ai_rows: Vec<tidebar.ai_accounts.AcctEntry> = Vec.new()`、`let ai_alert_states: Vec<tidebar.ai_remind.AcctAlert> = Vec.new()`、`let ai_refresh_ms: i32 = 300001`（首帧立即收集一次，之后 5 分钟一次）。
3. 主循环 `idle_ms` 前参照 CONTRACT-AI-ACCOUNTS §3 路径 A：
   - 每 `>=300000` ms：`ai_now = Win.unix_now()`；默认三 provider 用 `ai_pick_raw` 得 raw 构造 `SourceBlob`（`source_kind=SRC_CLAUDE_FILE/SRC_CODEX/SRC_T3`、`account_hint: ""`、`stamp_sec: 0`）；读 `${env_text("APPDATA")}\Tidebar\ai-accounts.json`，`decode_accounts_config` 得额外 `AccountSourceCfg`，按 `cfg.path` 读文本、`source_kind_for_provider(cfg.provider)`、`account_hint: cfg.label.clone()` 构造 blob；`ai_rows = tidebar.ai_accounts.collect(ai_blobs, ai_now)`。
   - 构造 `keys/p5/pw`：`keys.push(tidebar.ai_remind.acct_key_of(row.label))`、`p5.push(row.used_5h)`、`pw.push(row.used_week)`；`let (ns, evs) = tidebar.ai_remind.update_all(ai_alert_states, ai_keys, ai_p5, ai_pw, ai_now * 1000)`；`ai_alert_states = ns`；对 `evs[j] != ACT_NONE`，`let (title, body) = tidebar.ai_remind.alert_text(evs[j], ai_rows[j].label, tidebar.ai_remind.effective_pct(ai_rows[j].used_5h, ai_rows[j].used_week))`；若 P2C pill 已接 → `pill_push(KIND_NOTIFICATION, title, body, 0)`（若 P2C 已对默认 3 源做提醒，避免重复推送：读前批代码，将默认 3 源提醒改为 `ai_accounts` 统一路径或去重）。
   - **不在 `draw_frame` 内做文件 IO**；`ai_rows` 可缓存给面板。
4. 可选 Step 6b（只有时间允许）：在 `src/panel_ai.blood` 追加（不改旧 `draw/draw_lang` 输出）：
   ```blood
   pub fn height_for(rows_n: i32) -> f32
   pub fn draw_rows(px: f32, py: f32, p: tidebar.palette.Palette, rows: Vec<tidebar.ai_usage.AccountUsage>, lang: i32, scroll: i32)
   ```
   用 `to_usage` 把 `ai_rows` 转为 `Vec<AccountUsage>`；`panel_id == 9` 打开时无数据回退现有 3 行 `load_local`；`panel_h = height_for(rows_n)`；`scroll` 支持方向键/滚轮（或至少展示前 N 行并可滚动）；更新 `verify-panels.py` 仅在默认空数据/3 源时尺寸不变（`H=320`）。**若不做，保持 3 行默认账户，在报告如实写「多账户数据/提醒已接，面板 N 行留后续」。**
5. 验证：`blood check`；`blood test -k ai_accounts/ai_remind/panel_ai`；P3 `verify-pass3-ai.py`（沙箱写 3 份 fixture + `ai-accounts.json` 额外账户；打开 AI 面板不崩/截图；若有 N 行则断言行数/高度；无外网请求；默认无文件时不显示假数据）；`verify-panels.py` 不回归（420×320 默认）。

### Step 7 — 兜底检查（仅当 Pass 2 结果表显示未做）

先检查 `CONTRACT-PASS2A..2E-RESULT.md`：
- **7a `home_cards_cfg`（P2A 必做）**：若 `main.blood` 仍用 `home_draw/home_hit`，按 §1.7/`CONTRACT-HOME-CARDS.md` S6e 接线（`cards_load/save`、`home_cards_st`、`home_hit_cfg`、`home_draw_cfg(..., mask, -1)`、cmd 325–333、`bridge Win.set_home_cards_mask`、`comp_host` `g_home_cards_mask`/导出/顶级子菜单）；若 P2C 已接 `home_draw_lang`，最后 `lang` 参数用当前语言解析值（默认 `-1` 像素不变）。注意 `comp_host` `g_home_cards_mask` 默认 `191`，菜单 325–333 不得放进「面板与工具」。
- **7b `kbd_nav`（P2E 软覆盖）**：若 `CONTRACT-PASS2E-RESULT.md` 显示仅做模型/节点，未接焦点环，按 `CONTRACT-S4B-G02.md` 补 main 的 `nav_ring`/Tab/方向/Enter/Esc 与焦点环绘制；若已接，不重复。
- **7c `preview_fluid`（P2E 可选）**：默认关闭；若未接且时间不足，记录为剩余，不接假开关。
- **7d `drag_out`/`drag_model`（P2B 条件项）**：若 `CONTRACT-PASS2B-RESULT.md` 显示未做，且本批有余量，按 `CONTRACT-S2B-DRAG.md` 接 `drag_out.cpp` + `bridge_drag` + `drag_model`；至少可接 Stash 行拖出；`SHDoDragDrop` 同步阻塞，仅用户拖动触发；不删/改源文件；不强行在测试中真实拖拽到未知程序。**高风险（C++ 审计实测）**：`win/comp_host.cpp:1323` 在主线程 `winrt::init_apartment(multi_threaded)`，而 `win/drag_out.cpp:105-120` 在主线程做 `OleInitialize`/`CoInitializeEx(APARTMENTTHREADED)` 会因 `RPC_E_CHANGED_MODE` 失败 → `tb_do_drag_files` 在主线程恒返回 `-2`，`drag_model` 映射为 `OUT_FAILED`。因此**在未改为专用 STA 工作线程（或等价 COM 修复）前，不要把 OLE 拖出当作可用功能**；可只接模型/提供桥 API，并在报告中明确标注「MTA 阻塞，拖出未可用」，不要写假 PASS；测试不真实调用 `tb_do_drag_files`（`probe_drag_compile.py` 只验证链接与 selftest，不拖拽）。

### Step 8 — 可选修复（先确认，不默认扩大范围）

- **A-03 / A-10 `--uninstall` 分派**：当前 `main.blood` 1266-1283 只处理 `restore/quit/guard/invalid`，`action_code=="uninstall"` 会落入正常 GUI。若协调者批准，增加 `uninstall` 分支：先 `surv_restore_all()`，再按 B4b 方案委托安装目录 `installer.py`（需新增 `tb_surv_run_installer_script`/`tb_surv_restore_native` 导出与 bridge 声明；或改用 `ShellExecute` 调用安装目录脚本；失败返回 2，不静默退出 0）。若不做，报告中明确列为 A-10/X-11 剩余，**测试绝不执行真实 `--uninstall`**。
- **A-03 `--trial` 语义**：`main` 当前 `--trial` 只计时不隐藏；是否改为「替代+守护+到点恢复」需用户/协调者先拍板（见覆盖图 U-08）；未拍板前**不要擅自改**（会破坏 `verify-survival-cli.py` 的现有断言），只在 PRD-STATUS/报告记录。
- **A-10/X-11 安装器真实闭环**：本批只跑 `tools/test_installer.py`（62/62 沙箱）；真实安装/卸载需用户在场授权，不默认执行。另：`tools/install_tidebar.py` 当前未被打进 release zip、`onboarding` 仅支持共存/替代两模式（无 PRD 的三模式/三风格/语言卡片），这些需用户确认扩展范围（覆盖图 U-16）；未确认前只接现有向导并在报告/PRD-STATUS 如实标注。
- **A-03/X-11 其余未闭环**：`--minimized`/`--keep-data` 分派、启动陈旧 `recovery.json` 评估（PreviousCrash/MissingGuard）、Explorer 重启先显示 2 秒再隐藏、`SHAppBarMessage` 工作区预留、右键/设置里的「重启 Explorer/试用 15 分钟/恢复原生任务栏/退出」UI 入口；这些不是 Pass 3 核心范围，但不得在报告中把 A-03/X-11 写成完整交付（覆盖图 U-08/U-16/U-17）。

---

## 4. `main()` / `needs` / `comp_host` / 菜单逐项清单

### 4.1 provide / needs 累加清单（按实际前批去重）

| Service | 本批新增条件 | 用途 |
|---|---|---|
| `tidebar.bridge_mon.Native` | 总是（若前批未加） | 多显示器 enumerate/set_monitor_rect |
| `tidebar.bridge_shot_burn.Native` | 总是（若前批未加） | `burn_png` |
| `tidebar.bridge_vk.Native` | 总是（若前批未加） | volkey hook |
| `tidebar.bridge_fa.Native` | 仅 P2C 未加 | focus_aux beep/dnd_query |
| `tidebar.bridge_drag.Native` | 仅 P2B 条件项未加且 Step 7d 接 | OLE 拖出 |
| `tidebar.bridge_tin.Native` / `bridge_uninst` / `bridge_uwp` / `bridge_procs` / `bridge_dt` / `bridge_launch_ext` / `bridge_sl` / `bridge_upd` / `bridge_uia` / `bridge_vdesk` / `bridge_sp` | **前批应已有；本批不改/不覆盖，发现缺失按前批契约补** | P2A-E |
| `tidebar.bridge_weather.Native` / `tidebar.bridge_gh.Native` | **本批核心不接**（仅在 §7 草案交付并获准后另批接） | E-02/X-10 |

- `run_app` `needs` 同步追加表中实际新增 service；不要重复追加已存在的（Blood 重复 needs 项可能报错/冗余）；按当前 main `run_app` 签名末尾追加。
- `main()` 最内层嵌套示例见 §0.1；保持所有旧 `provide` 原样。
- 本批**不修改 `switcher_run` / `draw_frame` 的 `needs`**，除非 Step 7b 的焦点环/Step 6b 面板 N 行需要（它们可复用 `run_app` 已有 `Win`/`Arena`）。若在 `switcher_run` 新增调用（如 vdesk）属 P2E 范围，不重复。

### 4.2 `win/comp_host.cpp` 补丁清单

- [必做] `bool g_mon_override` / `RECT g_mon_work`、`place_windows` 覆盖、`tb_work_w/h` 覆盖、`tb_set_monitor_rect` 导出、顶级菜单 **321**。
- [必做] `int g_volkey_menu_checked`、`tb_set_volkey_checked` 导出、顶级菜单 **320**。
- [必做] 顶级菜单 **315**「首启向导…」。
- [仅兜底] `int g_home_cards_mask = 191`、`tb_set_home_cards_mask`、顶级子菜单「Home 卡片显示开关」**326..333**。
- [仅 P2C 未做] `g_sound_menu_checked` / setter / `cmd 319`（按 CONTRACT-B6C-FOCUS；不增大 `set_menu_state` 参数）。
- 不改 `tb_set_menu_state` 参数数量/顺序；不改 `mpn`「面板与工具」现有项与顺序；所有新增顶级项在 `打开设置文件夹`/`退出 Tidebar` 前；插入后按文本标签核对 `verify-taskbar.py`/`verify-x02.py`/`verify-panels.py`/`verify-startmenu.py` 全部通过（若有按硬编码索引定位顶级菜单的脚本，改为按标签查找或同步索引，但不要删断言）。

### 4.3 `src/main.blood` 变量/helper 命名建议（避免与 Pass 2 冲突）

- 多显示器：`mon_idx: i32`、`arg_after_eq_i32`（若已有同名则复用/改名 `p3_arg_after_eq_i32`）；`mon_ov`（可选）。
- 向导：`wiz`、`onboard_pending`、`onboard_env_off`、`had_settings_file`。
- 截图：`ann`、`ann_on`、`ann_drag`、`ann_hover`、`ann_kind`、`sh_idx`、`sh_fly`、`sh_card`、`shot_hist_dir/path/load/save`（若 Pass 2 经其他批次已定义这些名字？Pass 2 没有 E-04，按此命名即可；不要覆盖已有 `sh_sel/sh_src/sh_hist`）。
- X-04：`vk_st`、`vk_menu_on`（若 Pass 2C 已有 pill 变量用其名，不重复 `pill_st`）。
- Focus：`fl_state`、`fl_cfg`；与 Pass 2C 的 `sound_on` 等变量合并，不重复 consume 信号。
- AI：`ai_rows`、`ai_alert_states`、`ai_refresh_ms`、`ai_pick_raw`；若 Pass 2C 已有 `ai_r_states`/`ai_refresh_ms` 等，读结果后合并，避免双 5 分钟循环/双提醒。
- **写 `CONTRACT-PASS3-RESULT.md` 时列出最终所有变量名/helper/分支位置，供后续批次读取。**

---

## 5. 实机验收脚本清单、沙箱与安全

### 5.1 新增/复用脚本清单

| 脚本 | 类型 | 必须验证/断言 | 证据 |
|---|---|---|---|
| `tools/verify-pass3-monitors.py`（新建） | GUI 锁内 | 菜单有「移到下一显示器」；单屏点击 321 窗口矩形/尺寸不变（no-op）；`--screen=0` 正常启动（若主屏非 0 索引先读 `monitor_bridge`）；默认 `g_mon_override` 不改变 bar 尺寸（`WIN0` 456×116 或当前基线）；如有多屏（本机没有则 SKIP 并记录）验证切换后位置/DPI 合理并恢复；`verify-monitors.py` 17/17 | 截图 `docs/verify/m3/pass3-monitors.png`（或 `m2/`；按仓库当前证据目录约定，先看 `docs/verify/` 现有结构） |
| `tools/verify-pass3-onboarding.py`（新建） | GUI 锁内 | 全新沙箱（APPDATA/LOCALAPPDATA/USERPROFILE 临时目录、无 settings.json、无 `--reset`、无 `TIDEBAR_NO_ONBOARD`）→ 窗口自动为 560×460 面板、亮像素非空、截图；点「下一步」逐步、岛切换/排序/模式确认逻辑；完成写 `settings.json` 并可关闭；退出重启不再自动弹；`--reset` 不弹；`TIDEBAR_NO_ONBOARD=1` 不弹；菜单 315 重开；**整个过程不隐藏任务栏（`Shell_TrayWnd` 可见）** | 截图 3-4 张 + 日志 |
| `tools/verify-pass3-shot.py`（新建） | GUI 锁内 | 沙箱重定向 `USERPROFILE`/`APPDATA`；开截图（cmd 285 或 qid 902）；框选测试区域；点 HUD 切「标注」，画 1-4 种笔画、撤销/重做/清空；等待/截图对比标注前后像素变化；`Enter` 保存；断言 `USERPROFILE\Pictures\Tidebar\*.png` 新文件非空、与无标注对照像素有差异、无 `.tmp` 残留、旧文件未被覆盖（预放一个同名/已有文件测试唯一命名）；断言 `APPDATA\Tidebar\shot-history.json` 新增一条且路径/w/h/tag 正确；重启读取 `shot_history.from_json` 或重新打开验证索引保留；`--no-anim` 下 `fly` 状态不卡；**不假设存在历史面板/剪贴板图片复制**（若 M-05 未交付，在报告写缺口） | 截图 `p3-shot-annot.png`、`p3-shot-history.json` 日志 |
| `tools/verify-pass3-volkey.py`（新建） | GUI 锁内 | 默认启动 `tb_vk_enabled()` 不可从外部直接调时通过菜单勾选态/进程行为间接断言；菜单 320 文本存在、默认未勾；点击后菜单勾选变勾、再次点击取消；退出 Tidebar 后进程结束（无 hook 线程残留）；**不按任何音量键、不改系统音量**；`probe_volkey.py` 21/21 另跑（非 GUI）；如 P2C pill 已接：仅打开菜单/观察音量卡需通过纯模型或允许的安全测试（不真改音量），不做假 PASS | 截图 `p3-volkey-menu.png`；报告写明 OSD 未测/待用户确认 |
| `tools/verify-pass3-focus.py`（新建） | GUI 锁内 | `TIDEBAR_SILENT_BEEP=1`、`TIDEBAR_TEST_SILENT=1`；默认 `auto_dnd=false`；2 秒计时器完成后不弹系统设置页、不写 `NOC_GLOBAL_SETTING_TOASTS_ENABLED`（读前后值对比或用 MOCK 日志）；若 P2C pill 已接可截图计时卡；番茄钟/暂停/重置走纯模型单测 + 黑盒不崩；检查 `ms-settings` 未被启动（可监控进程/设置页窗口） | 日志 `p3-focus.log` |
| `tools/verify-pass3-ai.py`（新建） | GUI 锁内 | 临时沙箱写 Claude/Codex/T3 fixture（临时构造，**不读真实用户账户**）与 `ai-accounts.json` 额外账户；启动并打开 AI 面板（cmd 289）截图 `p3-ai-multi.png`；断言不崩、面板亮像素、默认 3 行尺寸 420×320（若未做 N 行扩展）；若做 6b：断言行数/高度按 `height_for` 且空数据回 3 行；断言 5 分钟节流前不重复 IO/提醒（可在 fixture 改值后不等待或只测单次）；`app` 无外网请求（不调用 `http`/无网络）；不打印真实账户数据 | 截图 + `p3-ai.log` |
| `tools/verify-pass3-homecards.py`（仅 Step 7a 兜底） | GUI 锁内 | 菜单「Home 卡片显示开关」8 项 + 勾选；关闭某卡片后 Home 对应区域不再绘制（截图像素差）；重启/配置 persist；默认全部开启（除天气）时 Home 输出与旧版无变化（像素/尺寸）；`home_cards.json` 沙箱 | 截图 `p3-homecards.png` |
| 既有脚本回归 | GUI 锁内（除纯探针） | `verify-panels.py`（应为 15 项；若 7a 兜底或 optional M-05 未加仍 15）、`verify-startmenu.py`（15）、`verify-wave2-panels.py`、`verify-prd-p1.py`（29/29）、`verify-panel-motion.py`（51/51）、`verify-taskbar.py`（14/14）、`verify-x01.py`（52/52）、`verify-a06.py`（22/22）、`verify-switcher.py`（18/18）、`verify-x07-parity.py`（13/13）、`verify-tray.py`（非 GUI 29/29）、`verify-notify.py`、`verify-a04-badge.py`、`verify-a05-overflow.py`、`verify-x02.py`、`verify-motion.py`、`verify-accent.py`、`verify-palette.py`、`verify-strength.py`、`verify-sysinfo.py`、`verify-pass2a-home.py`…`verify-pass2e-uia.py`（存在则跑） | 全部日志 + `gate-runs.json` |
| 官方门禁 | GUI 锁内 | `python tools/tests/m0_gate.py`（`gui_run.py -- python tools/run_quiet_gate.py`）目标 **19/19**；若仅 CPU 抖动导致单项失败，安静重跑该项确认，最多整门重跑 2 次，如实记录 | `docs/verify/m0/m0-gate-results.json`、`gate-runs.json` |
| 文档/合规 | 无 GUI | `python tools/check-license.py`、`python tools/check-prd-coverage.py`；`blood check`；`blood test --timeout 15`（全绿，记录数字）；`blood build -o dist/tidebar.exe`（PE 无 VC 运行时）；`python tools/verify-shot-burn.py`、`verify-monitors.py`、`probe_volkey.py`、`verify-focus-aux.py`、`verify-uninstall.py`、`test_installer.py`（均非 GUI 探针，缺编译器会 exit 1 而非 SKIP，如实记录） | 日志 |
| 按键/最终验收补 | GUI 锁内/无 GUI | `python tools/verify-m4-keys.py` 默认仅 selftest；实机注入必须 `gui_run.py -- python tools/verify-m4-keys.py --run`（**绝不传 `--allow-win-l`**，除非单次专项授权）；`python tools/verify-prd-wave.py --strict-new` 作为最终宽容套件（默认缺功能会 SKIP 且 exit 0，不能当完成证据）；`verify-m7-statusline-gate.py` 若前批未跑需指向正式 `dist/tidebar.exe` 并提交报告 | `docs/verify/m7-statusline-report.json` 等 |

### 5.2 沙箱与保护（写进脚本）

- **双保险（强制）**：子进程 env 覆盖 `APPDATA=<sandbox>\AppData\Roaming`、`LOCALAPPDATA=<sandbox>\AppData\Local`、`USERPROFILE=<sandbox>\UserProfile`（必要时 `HOME`、`TEMP`、`PATH` 沿用）。但**不能只靠 env**：`src/settings.blood`/`home_store`/`stash`/`shot_history` 等 Blood 路径读 `APPDATA`/`LOCALAPPDATA` 环境变量（已核实 `settings.blood:68-79`、`home_store:63-82`、`screentime:421-425`、`notes`/`shot_history` 契约 helper），而 `win/comp_host.cpp:261-274 settings_dir()` 优先 `SHGetKnownFolderPath(FOLDERID_RoamingAppData)`、`win/win_enum.cpp:193-199 appdata_dir()` 用 `SHGetFolderPathW(CSIDL_APPDATA)`（只读 env 兜底），**不认 env 沙箱**。因此所有写配置的 GUI 测试在启动前还必须对**真实** `%APPDATA%\Tidebar` 与 `%LOCALAPPDATA%\Tidebar` 做 `shutil.copytree` 完整备份（存在才备份），在 `finally` 先结束自己启动的 `tidebar.exe`、再恢复原目录，最后删沙箱。不要点击「打开设置文件夹」；只结束自己启动的 PID；`m0_gate.py` 自身不备份 APPDATA，必须依赖外层 `gui_run.py` 与各子脚本 `finally` 恢复。
- 环境变量：`PYTHONUTF8=1`、`TIDEBAR_NO_ONBOARD=1`（不需要测首启弹窗的脚本）、`TIDEBAR_NO_IMPORT=1`、`TIDEBAR_SILENT_BEEP=1`、`TIDEBAR_TEST_SILENT=1`、`TIDEBAR_TEST_KEYS=1`（只对需要按键的脚本）、`TIDEBAR_SURVIV_MOCK=1` + `TIDEBAR_SURVIV_DIR=<sandbox>`（涉及任务栏/生存时）。
- 所有 GUI 测试前先 `taskkill /F /IM tidebar.exe` 只能在锁内做（或让 `gui_run.py`/脚本自己在拿锁后做）；测试后清理自起 dummy、`tidebar.exe`、截图后台窗口；`finally` 恢复窗口/剪贴板（若测试写剪贴板，写入前备份原文本、测后恢复；不打印正文）。
- `gui_run.py` 用法（推荐统一入口）：
  ```powershell
  $env:PYTHONUTF8="1"
  python E:/CodingXM/Tidebar/.collab/gui_run.py --owner pass3 -- python tools/verify-pass3-shot.py
  python E:/CodingXM/Tidebar/.collab/gui_run.py --owner pass3 -- python tools/tests/m0_gate.py
  ```
  不要嵌套 `gui_run.py`；`--cwd` 可省略（默认调用时目录=工作树根）；运行中的 `verify` 脚本自己不再加锁。

---

## 6. 文档、门禁与交接

1. **先跑非 GUI 门禁**：`blood check`、`blood test --timeout 15`（全绿；记录数字）、`blood build -o dist/tidebar.exe`（PE 导入零 VC 运行时）、上述无 GUI 探针；再在 `gui_run.py` 锁内跑 `verify-pass3-*.py` 与全量回归、`m0_gate.py`（以 `run_quiet_gate.py`）。
2. **更新 `docs/PRD-STATUS.md`**（只改本批真实影响的 ID，不夸大）：
   - `A-10`：首启向导/菜单 315 已接；真实安装/卸载与 `--uninstall` 若未做如实保留剩余；仍保持 `进行中`。
   - `A-11`：`--screen=N`/cmd 321/单屏默认不变已验证；每屏独立 HWND/Open apps 跨屏过滤仍缺，保持 `进行中`。
   - `C-03`：`focus_link` DND 引导/恢复/提醒/睡眠校正已接（默认 auto_dnd=false，绝不写系统 DND）；若 DND 真机联动未测如实写；保持 `进行中`（若整行验收未满）。
   - `E-04`：标注/烧录/`shot-history.json` 已接；历史列表 UI、剪贴板写图片、飞入视觉、全屏遮罩/马赛克/文字仍缺，保持 `进行中`（不新标已完成）。
   - `F-01`：`ai_accounts` 多账户收集/提醒已接（或仅路径 A）；Smooth schema/自定义 URL/Settings AI 页仍缺，保持 `进行中`。
   - `X-04`：音量键默认关闭实验开关 + 控制模型已接（若执行）；**OSD 抑制未验证、待用户确认**，`PRD-STATUS` 写清，状态仍 `进行中`（或如实受限交付）。
   - `X-10`：仅列出本批实际完成的开关/能力；GitHub/壁纸岛等缺项如实留缺，不把未建标完成。
   - `X-11`：若只做本地更新原语/未做联网闭环，保持 `进行中`。
   - 如修正 B-04/F-03 备注错写，单独在备注说明「状态备注校正」而不是替代功能完成。
   - 改完 `python tools/check-prd-coverage.py` 必须 PASS（若用新脚本补记证据，按 `tools/run_prd_evidence.py --only` 在锁内、脚本真 PASS 后补记；不得伪造）。
3. **`docs/SMOOTH-PARITY.md`** 末尾追加「PRD Pass 3 集成记录」：模块、门禁数字、截图/日志路径、未完成项诚实清单。
4. **共享交接文件（写主工作树绝对路径）**：
   - `E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-PASS3-RESULT.md`：记录最终 `main()` provide 链完整 service 列表、`run_app needs`、`c_sources` 完整列表、新增变量/helper 名、`panel_id`/`cmd` 分支位置、菜单项当前完整列表与「面板与工具」项数、改过期望值的测试脚本与原因、未完成/待用户确认项。
   - `E:/CodingXM/Tidebar/.collab/prd-wave/status/pass3-integrator.md`：基线 commit、最终 commit hash、`blood test` 数、`m0_gate` 19/19、各 verify 结果、截图路径、已知边界。
5. **提交**：提交到你的分支（源码、脚本、`docs/verify/**` 证据、文档；`git checkout -- design` 还原无关背景波动；`git status` 最终干净）；不 push、不 merge main；`worker_done` 简洁回报（commit hash、各门禁数字、截图清单、未完成/待确认项）。注意 `.gitignore` 忽略 `docs/verify/m1|m2/*.log`（仅 `docs/verify/m0/*.log` 放行）：若某日志是 PRD-STATUS 登记证据，用 `git add -f` 提交，或改用已跟踪的 PNG/JSON 作证据，避免 fresh checkout 缺文件导致 `check-prd-coverage.py` FAIL。

---

## 7. 附录：需要用户/协调者确认与后续模块对接的接口草案（纯文档，不在本批核心接线）

### 7.1 X-10 GitHub 公开贡献/活动 feed 草案（需先做 M-03 worker）

**口径冲突必须先定**：`docs/PRD.md` X-10/隐私矩阵写 `github.com/<user>.atom` 或公开 contributions 页面；本次任务约束写「仅 HTTPS `api.github.com`、超时 ≤3s」。未认证 `api.github.com` 没有官方 contributions 日历（GraphQL 需 token），REST `/users/<login>/events/public` 只是公开活动近似。**建议**：若按 PRD 文本用 `https://github.com/<user>.atom`（无 API 限流、无需 token，仍强制 HTTPS/host-locked/≤3s）；若产品坚持 `api.github.com`，固定用 `/users/<login>/events/public` 并在 UI 如实写「公开活动摘要（非贡献热力图）」。两者都必须满足：默认关闭、用户显式开启 + 输入公开用户名、校验失败不请求、失败静默降级、不发送 Cookie/token/Authorization、不跟随重定向到非 HTTPS/非固定 host、响应大小上限（建议 256 KiB）。

**C++ 草案（独立自包含 TU，不建议直接改/复用 `win/net_winhttp.cpp` 的通用 `tb_http_get`）**：

```cpp
// 建议新建 win/github_feed.cpp（自包含 C++20，不含 native.h，纯 C ABI，仅链接已有 winhttp.lib）
// 固定端点常量（按上面口径二选一）：
//   #define TB_GH_HOST L"github.com"      // GET https://github.com/<user>.atom
//   #define TB_GH_PATH_FMT L"/%S.atom"   // 或 api.github.com: L"/users/%S/events/public"
// 导出：
extern "C" {
// user_utf8/user_len: 公开用户名，仅允许 [A-Za-z0-9-]，长度 1..39，不允许空白/斜杠/点/控制字符
// out/out_cap: 响应体（UTF-8），调用方建议 65536..262144；不接受 0 容量
// timeout_ms: 5..3000（超过 3000 强制夹到 3000；<=0 用 3000）
// 返回写入字节数 >=0；负码：-1 参数/用户名非法，-2 WinHTTP open，-3 connect，-4 request，
// -5 send/receive，-6 非 2xx HTTP，-7 read，-8 out_cap 不足，-9 timeout，-10 URL/redirect 不合法，-11 internal。
__declspec(dllexport) int32_t tb_gh_contrib_get(const uint8_t* user_utf8, size_t user_len,
                                                uint8_t* out, size_t out_cap, int32_t timeout_ms);
}
```

实现要点：`WinHttpOpen(L"Tidebar/0.1 (github-feed)", WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY, ...)`（失败回退 `DEFAULT_PROXY`）；`WinHttpSetTimeouts` 每次操作按剩余预算（连接/发送/接收 ≤3000ms）；`WinHttpOpenRequest(GET, target, ..., WINHTTP_FLAG_SECURE)`；`WINHTTP_OPTION_REDIRECT_POLICY_NEVER`（或仅允许固定 HTTPS host）；请求头只加 `Accept: application/vnd.github+json`（atom 用 `application/atom+xml`）与 `User-Agent`；**绝不** `WinHttpAddRequestHeaders` Cookie/Authorization；检查 `STATUS_CODE == 200`；读满 `out_cap` 上限后若仍有数据返回 `-8`；不要在主 UI 线程启动时自动调用，只在用户开启/手动刷新且 `privacy_cfg.is_net_allowed(c, NET_GITHUB_FEED)` 为真时调用；失败静默保留上次缓存/显示空态。

**Blood bridge 草案（`src/github_feed_bridge.blood`）**：

```blood
namespace tidebar.bridge_gh
// PRD-ID: X-10
// FFI over win/github_feed.cpp. Only call when privacy is_net_allowed(NET_GITHUB_FEED)
// and the user explicitly enabled GitHub feed + entered a public username.
extern service Native {
    // user: UTF-8 public username; out: response body; timeout_ms <= 3000.
    fn contrib_get(user_ptr: u64, user_len: u64, mut out: [u8], timeout_ms: i32) -> i32 = "tb_gh_contrib_get";
}
```

**Blood 纯模型草案（`src/github_feed.blood`）**：

```blood
namespace tidebar.github_feed
// PRD-ID: X-10; pure parser/validator, no I/O.
pub const MAX_DAYS: i32 = 7
pub const DEFAULT_TIMEOUT_MS: i32 = 3000
pub const MAX_RESPONSE_BYTES: u64 = 262144
pub struct FeedEvent {
    id: str          // atom <id> or events API id
    kind: str        // "PushEvent" / "CreateEvent" / atom title prefix etc.
    repo: str        // repository name (best effort)
    created_sec: i64
}
pub fn valid_username(u: str) -> bool          // trim 后 1..39, [A-Za-z0-9-], 不以 '-' 结尾
pub fn profile_url(user: str) -> str           // "https://github.com/<user>"
pub fn parse_atom(text: str, now_sec: i64) -> Vec<FeedEvent>
pub fn parse_public_events(text: str, now_sec: i64) -> Vec<FeedEvent>  // 按选定端点使用其一
pub fn heatmap(events: Vec<FeedEvent>, now_sec: i64, days: i32) -> Vec<i32> // 每格计数，days 1..7
pub fn summary_text(events: Vec<FeedEvent>, now_sec: i64) -> str           // 如 "近 7 天 12 次公开活动"
```

测试：≥ 16 条纯函数单测（用户名边界/Atom 解析/events JSON 解析/坏数据回空/时区/热力格分桶/无事件）；C++ 探针只做静态审计（源码不得出现 `http://`、除固定 host 外域名、`Cookie:`、`Authorization`、`token`），用本地 fixture 验证解析；**不访问外网**。接入时：新增 `win/github_feed.cpp` 进 `package.blood`、`bridge_gh` provide/needs、`settings`/`privacy` 开关与用户名（默认关）、Bar 岛（默认不显示，开启且成功才显示；不得破坏 m0 静态基线）、点击用 `bridge_launcher.Native.open_target` 打开 `profile_url`。

### 7.2 F-03 T3 Code Agents 草案（需先做 M-01 worker；依赖 P2C pill）

```blood
// src/ai_agents.blood（纯 Blood，零 extern/I/O；PRD F-03）
pub const STATUS_DONE: i32 = 1
pub const STATUS_QUESTION: i32 = 2
pub const STATUS_PERMISSION: i32 = 3
pub const POLL_IDLE_MS: i32 = 2000
pub const POLL_ACTIVE_MS: i32 = 500
pub struct AgentEvent {
    thread_id: str
    project: str
    title: str
    status: i32
    updated_sec: i64
}
pub fn parse_state(text: str, now_sec: i64) -> Vec<AgentEvent>
pub fn diff_new(prev: Vec<AgentEvent>, cur: Vec<AgentEvent>) -> Vec<AgentEvent>
pub fn dedup_key(e: AgentEvent) -> str
pub fn pill_text(e: AgentEvent) -> (str, str)       // (title, sub: 项目/线程名 + 状态)
pub fn click_plan(e: AgentEvent, has_t3_window: bool) -> i32 // 0 none,1 deep-link,2 activate window,3 copy id
pub fn poll_interval_ms(foreground_active: bool) -> i32
pub fn should_poll(enabled: bool, allowed: bool, now_ms: i64, last_ms: i64, foreground_active: bool) -> bool
```

- **默认关闭**：`agents_enabled` 配置默认 0；未开启时**零文件读取/零监听**；仅在用户显式开启并填写 T3 路径/状态文件后才读。
- `pill_push(tidebar.pill.KIND_NOTIFICATION, title, sub, 0)`；点击胶囊：`click_plan` 返回 deep-link 时用 `open_target` 打开 URL scheme/本地 deep-link；否则优先激活已有 T3 窗口（`bridge_launcher`/win_enum 现有能力）并复制 `thread_id` 到剪贴板，提示「已复制线程标识」；**永不自动批准权限/自动发送回复**。
- 验收 fixture：本地状态文件（沙箱）→ 开启开关 → 胶囊文案截图；关闭开关后 fixture 改动不触发任何读取/事件；无真实 T3 登录/窗口时按用户确认以 mock 口径验收。

### 7.3 F-01 自定义 https URL / Smooth schema 草案（需先做 M-02 worker；依赖 P2D `privacy_cfg`）

```blood
// src/ai_custom.blood（纯 Blood）
pub const SRC_CUSTOM_URL: i32 = 5
pub const SRC_CUSTOM_JSON: i32 = 6
pub const DEFAULT_FETCH_INTERVAL_MS: i64 = 300000
pub fn valid_https_url(s: str) -> bool       // 仅 https://，host 非空，无空白/控制符/用户信息注入；长度上限
pub fn parse_smooth_accounts(text: str, now_sec: i64) -> Vec<tidebar.ai_usage.AccountUsage>
// 兼容 {"name":"...","windows":[{"label":"Session"/"Tokens"/"Week","used":40,"of":200,"resets_at":"...","minutes":43200}]}
// 以及数组 / {"accounts":[...]}；used+of 为数量，无 of 为百分比；resets_at 支持日期字符串/Unix 秒；
// minutes 推算周期（300=5h，10080=周）；label 识别 session/week 大小写不敏感；坏数据/缺项跳过不 trap。
pub fn due(last_ms: i64, now_ms: i64, interval_ms: i64) -> bool
```

- 宿主：每 5 分钟（与 ai_accounts 同节流）在 `privacy_cfg.is_net_allowed(priv_cfg, NET_AI_CUSTOM_URL)==true` 且 URL 合法时，用 `weather_bridge` 同风格的 `tb_http_get(url, out, 16384, 8000)` 拉取（**仅 https、无 Cookie；若用户要自定义 Header 必须扩 C++ export 并做安全评审**，见覆盖图 U-12）；响应交给 `parse_smooth_accounts`；失败静默保留上次/空态，不写日志正文。默认关，关闭时零请求；测试用本地文件/本地 mock，不访问外网。
- `ai-accounts.json` 的本地 JSON 路径（F-01⑤）可由 M-02 扩展 `AccountSourceCfg` 语义或由 Settings 直接维护；本地文件每 5 分钟重读，已在 Step 6 用 `decode_accounts_config` 接入。

### 7.4 其它缺口的接口草案指针

见 `PRD-50-COVERAGE-MAP.md` §3 的 M-04…M-12（天气 UI、截图历史/剪贴板写图/马赛克、F-05 设置扩展、热键录制、托盘 Pin、Home 后三卡、壁纸面板、Wi-Fi/蓝牙、桌面全局菜单）。**Pass 3 核心不要直接实现这些模块；若协调者已并行交付，再按各自契约追加接线并跑全量门禁。**
