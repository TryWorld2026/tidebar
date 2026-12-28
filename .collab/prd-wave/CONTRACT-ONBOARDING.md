# CONTRACT — A-10 首启向导（`tidebar.onboarding` + `tidebar.panel_onboarding`）

> 子工作树：`TryWorld2026/b4-soak-release`（`git merge main` 对齐 `f3f3eb7`）
> 提交：`1691991 feat(onboarding): A-10 first-run wizard model + smooth glass onboarding panel`
> 仅新建 2 个文件（未改任何现有文件）：`src/onboarding.blood`（17 测试）、`src/panel_onboarding.blood`（13 测试）
> 状态文件：`E:/CodingXM/Tidebar/.collab/prd-wave/status/onboarding.md`
> 对应 PRD：A-10（首启欢迎/引导）、F-05（重播首次欢迎）、X-02（Bar 岛开关/排序）、blood-bar §6「首启逐项勾选岛屿→排序；右键菜单可重开 Onboarding」

---

## 0. 验证记录

- `blood test -k onboarding` → `passed=30 failed=0`（`-k` 子串同时命中 `tidebar.onboarding` 17 条 + `tidebar.panel_onboarding` 13 条）
- `blood check`（工作树）→ `ok: check`
- 仓库外临时副本（`D:/18225/Temp/tb-onboard-patch`，仅 `src/ + win/ + package.blood`）套用 §2 集成补丁后 `blood check` → **`ok: check`**（临时副本已删）
- 未运行 `tidebar.exe` / GUI verify（按铁律留给 integrator/lead）。

---

## 1. 交付 A：`src/onboarding.blood`（`namespace tidebar.onboarding`，纯模型）

### 1.1 常量

| 常量 | 值 | 说明 |
|---|---|---|
| `STEP_WELCOME/ISLANDS/ORDER/TAKEOVER/DONE` | 0/1/2/3/4 | 5 步状态机；`STEP_COUNT=5`；`PROGRESS_COUNT=4`（进度条 4 个指示覆盖 0..3，DONE 全亮） |
| `ISLAND_COUNT` | 5 | 可勾选岛数量 |
| `ISLE_APPS/CLOCK/DESK/SYS/EXTRA` | 0/1/2/3/4 | 应用岛 → `apps`；时钟 → `clock`；显示桌面按钮 → `show_desk`；系统信息 → `sys`；`ISLE_EXTRA`=中央胶囊/托盘占位（默认关，无 settings 字段） |
| `MODE_COEXIST/MODE_REPLACE` | 0/1 | 任务栏模式；默认共存 |
| `PRIVACY_LOCAL_FIRST` | 1 | 本地优先、联网默认关 |
| `ONBOARD_VERSION` | 1 | `onboarding.json` 版本 |

### 1.2 类型

```blood
pub struct Wizard {
    step: i32
    enabled: Vec<bool>      // len 5, 默认 [true,true,true,true,false]
    order: Vec<i32>         // 已勾选岛的顺序，默认 [0,1,2,3]
    mode: i32               // 0 共存 / 1 替代
    confirm_takeover: bool  // 替代模式二次确认，默认 false
    privacy_offline: i32    // 默认 1
    done: bool              // 进入 STEP_DONE 后为 true
}
pub struct Plan {
    show_clock: bool, show_apps: bool, show_desk: bool, show_sys: bool,
    taskbar_mode: i32,      // 默认强制 0（除非 mode==1 且 confirm_takeover==true）
    privacy_offline: i32,   // 默认 1
    extra_island: bool,     // 占位岛（宿主可忽略）
    order: Vec<i32>,        // 已勾选岛顺序（独立拷贝）
}
```
（`Plan` 含 `Vec` 故不加 `@derive(Copy)`；`Wizard` 同理。）

### 1.3 函数语义

| 函数 | 语义 |
|---|---|
| `state_new() -> Wizard` | 初始：step=WELCOME，4 个真实岛开、EXTRA 关，order=[0,1,2,3]，mode=0，confirm=false，privacy_offline=1，done=false |
| `toggle_island(mut w, idx) -> bool` | 切换岛；开启时 append 到 `order`，关闭时从 `order` 移除；非法 idx 无变化返回 false |
| `move_island(mut w, pos, dir) -> bool` | 在 `order` 中上移(dir<0)/下移(dir>0)一格；越界（pos 0 上移 / 末位下移 / 非法 pos / dir==0）夹取为 no-op 返回 false |
| `enabled_count(w) -> i32` / `island_enabled(w, idx)` | 当前开启岛数量 / 单岛状态 |
| `can_next(w) -> bool` | welcome/order 恒 true；**islands 要求 ≥1 岛开启**；**takeover 若 mode==REPLACE 要求 confirm_takeover==true**；done 恒 false |
| `next(mut w) -> bool` | `can_next` 为假或已在 DONE 时拒绝（返回 false，不前进）；进入 DONE 时 `done=true` |
| `back(mut w) -> bool` | WELCOME 拒绝；从 DONE 后退清除 `done` |
| `set_mode(mut w, mode) -> bool` | 0 共存 / 1 替代（其它值夹到 0）；切换时**总是复位 `confirm_takeover=false`**；同模式调用 no-op（保留当前确认状态） |
| `set_confirm_takeover(mut w, on) -> bool` / `toggle_confirm_takeover(mut w) -> bool` | 仅 mode==1 时生效；mode==0 时强制 false 并返回 false |
| `finish_plan(w) -> Plan` | 导出配置；`taskbar_mode = (mode==1 && confirm_takeover) ? 1 : 0`（安全强制）；`privacy_offline` 0/1 归一；`order` 为拷贝 |
| `wizard_done_json(done, lang) -> str` | 确定性标记 JSON：`{"version":1,"onboarded":true|false,"lang":N}`（lang<0 归 0） |
| `auto_open_allowed(settings_json_exists, reset_flag, env_no_onboard) -> bool` | **首启自动弹出策略（纯函数）**：仅 `!settings_json_exists && !reset_flag && !env_no_onboard` 返回 true |
| 文案/helper | `island_label/desc/config_key(idx)`、`step_valid/step_count` 等；5 个岛均有非空中文标签/说明，非法 idx 返回 `""` |

### 1.4 17 条测试覆盖

默认值安全（welcome/4 岛/共存/offline）；happy path 五步；welcome 不后退 & DONE 不前进 & 从 DONE 后退清 done；toggle 同步 enabled/order；全取消禁下一步并可恢复；move 交换与上下边界夹取；仅启用岛在 order 中移动与重开 append；takeover 默认共存、替代需确认才能 next；切换模式复位确认、同模式 no-op、非法模式夹 0、共存下不能设确认；toggle_confirm 仅替代模式；finish_plan 默认；finish_plan 反映勾选/排序；finish_plan 未确认强制共存（含 stale confirm）；order 独立拷贝；5 岛标签/配置键/非法索引；`wizard_done_json` 4 例；`auto_open_allowed` 6 组合。

---

## 2. 交付 B：`src/panel_onboarding.blood`（`namespace tidebar.panel_onboarding`，玻璃向导面板）

- 尺寸：`W=560.0, H=460.0`，`PAD=28`，`INNER_W=504`（surface 11 面板宿主；`panel_id = 16`；菜单 `cmd = 315`）。
- 视觉：顶部 4 个进度胶囊（`progress_rect(i)`，当前步 accent）；标题 `18pt semibold p.text`（`SIZE_TITLE=18`）+ 副说明 `12pt p.dim` + `n / 4`；内容区按步骤；底部「上一步」（welcome 禁用）与 accent 实心「下一步 / 完成」（不可用 → `disabled_bg(p)` 淡灰 + `p.faint` 文字；`Palette` 无 `well_bg` 字段，用 `with_alpha(p.text,14/30)` 等价实现，契约注明）。卡片/描边/勾选/圆形徽章全部用 `tidebar.draw.{rr,rrs,circle,label}` + Smooth token（`card_bg`/`raised_bg`/`line_bg`/`accent_wash`/`disabled_bg`，与 `panel_calendar.blood` 同款）。所有形状/命中在 `[0,W]×[0,H]` 内，按钮与行互不重叠（测试断言）。

### 2.1 元素 id（`hit(x, y, w)` / `click(id, mut w)`）

| id | 区域 | 说明 |
|---|---|---|
| `ID_NONE=-1` | — | 空白/非命中 |
| `ID_BACK=10` | 底部左按钮（28,398,108,42） | `back(mut w)`；welcome 时 no-op |
| `ID_NEXT=11` | 底部右主按钮（368,398,164,42） | `can_next` 时 `next`；进入 DONE 或已在 DONE → **返回 `OB_FINISHED=100`** |
| `ID_ISLAND_BASE+0..4 = 20..24` | `STEP_ISLANDS` 5 行（28,108+i*52,504,44） | `toggle_island(i)`（整行可点，checkbox 22×22 在 x=44） |
| `ID_UP_BASE+pos = 30..34` / `ID_DOWN_BASE+pos = 40..44` | `STEP_ORDER` 各已启用岛行右侧 30×30 `↑`/`↓` 按钮（x=466 / 502） | `move_island(pos, ±1)`；边界由模型夹取为 no-op |
| `ID_MODE_COEXIST=50` | `STEP_TAKEOVER` 共存卡（28,108,504,86） | `set_mode(COEXIST)`（推荐 · 零风险，默认选中 accent 边） |
| `ID_MODE_REPLACE=51` | `STEP_TAKEOVER` 替代卡（28,204,504,96） | `set_mode(REPLACE)`（需谨慎；选中后显示两行安全提示 + 确认框） |
| `ID_CONFIRM_TAKEOVER=52` | 替代模式下确认行（28,356,504,32）/ 20×20 勾选框 | `toggle_confirm_takeover`；仅 `mode==1` 时命中（共存模式下该区域 `hit=ID_NONE`） |
| `OB_FINISHED=100` | `click` 返回值 | 仅当「完成」点击使向导进入 `STEP_DONE`（或已在 DONE 再点「完成」）时返回；宿主据此 `finish_plan(w)`→应用→persist→关闭 |

- `draw(px, py, p: <palette>, w: tidebar.onboarding.Wizard)`，`hit(x, y, w) -> i32`，`click(id, mut w) -> i32`（与任务指定签名一致；其余返回 0）。
- 各步内容：
  * `WELCOME`：3 张信息卡（本地优先·默认离线 / 权限与接管默认关闭 / 随时恢复原生任务栏，含 `--restore` 与托盘/菜单提示）。
  * `ISLANDS`：5 行岛开关（checkbox + 中文名称 + 说明；`ISLE_EXTRA` 标注「即将推出…默认不启用」）；全关时底部中央提示「至少保留 1 个岛开启才能继续」且主按钮禁用。
  * `ORDER`：当前 `w.order` 列表（序号圆徽 + 岛名 + `↑`/`↓`；边界按钮淡灰但仍可点，模型 no-op）。
  * `TAKEOVER`：两张选项卡；替代选中时显示安全提示两行（`recovery.json` + 崩溃/强杀/重启自动恢复 + `--restore`/托盘/菜单恢复）与确认复选框「我了解风险，仍要替代任务栏（可随时恢复）」；未确认时主按钮禁用 + 提示「已选择替代任务栏：请勾选下方确认框后再点击「完成」」。
  * `DONE`：accent ✓ 徽章 + 「已选择 N 个岛…」+「任务栏模式：…」+ 说明卡（本地保存 / 未选择替代不会隐藏任务栏 / 可重开向导）。
- 13 条测试：常量/进度/标签；footer 几何+命中+启用态；5 岛行几何/不相交/命中；WELCOME 流转与不可点；ISLANDS 切换与全关禁用；ORDER 几何/上下移/边界/命中；TAKEOVER 几何/安全行/确认行命中（mode 0/1）；替代确认门（未确认拒 next、取消确认、切回共存复位、共存下忽略）；默认共存完成返回 `OB_FINISHED` 且 plan 安全；完整流程（关时钟+开占位岛+上移+替代+确认）plan 字段逐项断言；DONE 卡与未知 id no-op；跨步点击隔离；checkbox 几何与 `fit_text` 边界。

---

## 3. 集成补丁（integrator / Hub；已在仓库外临时副本 `blood check ok`）

> 锚点基于当前 `main@f3f3eb7`（`src/main.blood` 7700+ 行、`win/comp_host.cpp`）。若行号漂移按锚点文本匹配。`run_app` 的 `needs` 已含 `tidebar.bridge.Win, std.sys.Env, std.sys.Fs, std.mem.Arena`，无需改 `provide`/`needs`。

### ① `win/comp_host.cpp` — Dock **顶级**菜单加 cmd 315（不进「面板与工具」）

在 `AppendMenuW(m, MF_POPUP | MF_STRING, reinterpret_cast<UINT_PTR>(mpn), L"面板与工具");` 之后插入：

```cpp
        // A-10: first-run onboarding wizard in the dock top-level menu (NOT 面板与工具).
        AppendMenuW(m, MF_STRING, 315, L"首启向导…");
```

- 不改 `mpn` 子菜单顺序：`verify-panels.py` / `verify-startmenu.py` 的 `面板与工具` 11 项逐项断言不受影响；`verify-startmenu` 只断言顶级菜单包含「面板与工具」，多一项无害。
- 菜单文字唯一：`首启向导…`（右键菜单可随时重开 Onboarding）。

### ② `src/main.blood` — 首启判定（`run_app` 开头，cfg 加载前）

锚点 `let reset_flag = arg_has(args, "--reset")` 段，在 `let cfg = ...` 之前插入：

```blood
    // A-10: first-run wizard pops only for a brand-new install (no settings.json yet), never
    // with --reset (keeps verify-panels / verify-taskbar quiet) and never with TIDEBAR_NO_ONBOARD=1.
    let had_settings_file = std.sys.Fs.exists(tidebar.settings.path()) ?? false
    let onboard_env_off = match std.sys.Env.var("TIDEBAR_NO_ONBOARD") {
        .Some(v) => v == "1",
        .None => false,
    }
    let onboard_auto = tidebar.onboarding.auto_open_allowed(had_settings_file, reset_flag, onboard_env_off)
```

### ③ `src/main.blood` — 向导状态 + 首启自动打开（主循环前，`while tidebar.bridge.Win.is_open() != 0 {` 之前）

在 `let cur_zeta = feel_zeta_of(...)` 之后、`while tidebar.bridge.Win.is_open() != 0 {` 之前插入：

```blood
    // A-10 onboarding wizard state (panel_id 16) + first-run auto-open (see onboard_auto).
    let wiz = tidebar.onboarding.state_new()
    let onboard_pending = onboard_auto
    if onboard_pending {
        panel_id = 16
        panel_w = tidebar.panel_onboarding.W
        panel_h = tidebar.panel_onboarding.H
        prev_on = false
        ov_on = false
        tidebar.bridge.Win.set_key_mode(0)
        repaint = true
        onboard_pending = false
    }
```

- 自动弹窗**只看** `!settings.json_exists && !--reset && TIDEBAR_NO_ONBOARD!="1"`：全新安装/首次运行才弹；已有配置用户永远不被打扰；`verify-panels.py`、`verify-taskbar.py` 等脚本全部通过 `--reset` 启动 → **永不因首启向导弹窗失败**；其它自己清空配置且不带 `--reset` 的采集脚本（如后续 capture 工具）请设环境变量 `TIDEBAR_NO_ONBOARD=1`。
- 重播入口（F-05 设置 › 通用 › 重播首次欢迎）：设置里点击时执行 `wiz = tidebar.onboarding.state_new()` + 上述 7 行打开 panel 16；右键菜单「首启向导…」(cmd 315) 直接重开（可选重置：`wiz = state_new()`）。

### ④ `src/main.blood` — cmd 315 打开（cmd 分派 `} else if cmd == 160 {` 之前插入）

```blood
                    } else if cmd == 315 {
                        // A-10: 首启向导… (dock top-level menu). Replays the wizard at any time.
                        panel_id = 16
                        panel_w = tidebar.panel_onboarding.W
                        panel_h = tidebar.panel_onboarding.H
                        prev_on = false
                        ov_on = false
                        tidebar.bridge.Win.set_key_mode(0)
                        repaint = true
```

### ⑤ `src/main.blood` — `panel_id == 16` 点击分支（`} else if panel_id == 5 {` 之前插入）

```blood
                } else if panel_id == 16 {
                    // A-10 onboarding wizard: local state machine + OB_FINISHED host action.
                    if ev.kind == 1 && in_panel {
                        let oid = tidebar.panel_onboarding.hit(ev.x - pf_ev.rect.x, ev.y - pf_ev.rect.y, wiz)
                        let act = tidebar.panel_onboarding.click(oid, mut wiz)
                        if act == tidebar.panel_onboarding.OB_FINISHED {
                            let plan = tidebar.onboarding.finish_plan(wiz)
                            show_clock = plan.show_clock
                            show_apps = plan.show_apps
                            show_desk = plan.show_desk
                            show_sys = plan.show_sys
                            // Never hide/replace the taskbar from the wizard itself: replace mode
                            // still goes through the existing 安全与任务栏 confirmation + guard.
                            if plan.taskbar_mode == tidebar.onboarding.MODE_REPLACE {
                                task_mode = 0
                            }
                            persist(preset_id, dark_ov, material, strength, tier, pos_flag, show_clock, use_24h,
                                    accent_mode, middle_mode, motion_mode, speed_mode, auto_hide, n, show_apps,
                                    xoff.to_i32(), show_desk, radius_dip, gap_dip, imported_flag, show_sys, accent_hex)
                            cfg_hash = tidebar.settings.raw_hash()
                            // A-10 marker (optional): %APPDATA%\Tidebar\onboarding.json
                            let od = tidebar.settings.dir()
                            if std.text.len(od) > 0 {
                                let _ = std.sys.Fs.make_dir_all(od) ?? ()
                                let obp = "${od}\\onboarding.json"
                                let obj = tidebar.onboarding.wizard_done_json(true, set_lang)
                                let cp = std.ffi.CStr.from_str(obp) catch { std.Malformed {} => c"" }
                                let ct = std.ffi.CStr.from_str(obj) catch { std.Malformed {} => c"" }
                                let _ = tidebar.bridge.Win.write_atomic(cp.as_ptr(), cp.len(), ct.as_ptr(), ct.len())
                            }
                            sm_close = true
                        }
                        repaint = true
                    }
```

- 应用：把 `finish_plan` 的 `show_clock/show_apps/show_desk/show_sys` 写回 live 变量并调用现有 `persist(...)`（注意当前 `run_app` 的 `xoff` 是 f32，必须 `xoff.to_i32()`，临时副本曾验证否则 type_mismatch）。
- **绝不自动隐藏任务栏**：`taskbar_mode == REPLACE` 时只记录意图（此处强制 `task_mode = 0`），真正的替代仍走既有「安全与任务栏」确认流程（`recovery.json` + 守护进程）；`privacy_offline` 已在模型默认 1，联网开关保持默认关闭。
- `sm_close = true` 复用既有面板关闭动画；Esc/点击 bar 亦可关闭（向导状态保留在 `wiz`，重开时继续；如需每次重开从头，可在 cmd 315/重播入口重置 `wiz = state_new()`）。
- `onboarding.json` 为可选完成标记（当前无读取方；下次启动因 `settings.json` 已存在也不再自动弹）。可延伸为 `settings.json` 字段或读取它决定「重播首次欢迎」徽标。

### ⑥ `src/main.blood` — `pan_vis == 16` 绘制分支（`} else if pan_vis == 5 {` 之前插入）

```blood
                } else if pan_vis == 16 {
                    tidebar.panel_onboarding.draw(pf_vis.rect.x, pf_vis.rect.y, p, wiz)
```

---

## 4. 安全与诚实边界

- **首次启动不静默替用户选择任务栏模式**：默认共存卡选中（「推荐 · 零风险」）；替代卡必须点击卡片 + 勾选确认框 + 点「完成」三动作，`finish_plan` 才返回 `taskbar_mode=1`；即便返回 1，本补丁的宿主也强制 `task_mode=0`，替代由既有安全流程执行。
- **不弹窗打扰老用户**：`auto_open_allowed` 要求 `settings.json` 不存在；`--reset` 或 `TIDEBAR_NO_ONBOARD=1` 不弹；`verify-panels/taskbar/startmenu` 全部 `--reset` → 零干扰。
- **3 模式（共存/替代/试用）**：PRD §9 `wizard` 的三卡片模式选择仍由既有「安全与任务栏」菜单（cmd 300 共存 / 301 隐藏任务栏（需确认）/ 302 立即恢复）与 `--trial`/`--try` 承载；本向导按任务规格聚焦 5 步「欢迎/勾选岛/排序/任务栏模式(共存默认/替代需确认)/完成」，未新增试用分钟数 UI，避免与 A-03 双入口冲突。
- `Plan.order` 岛顺序数组目前 `settings.Config` 无对应字段（`Config.order` 是应用分组 hash 顺序），宿主可暂存到 `onboarding.json` 或后续配置扩展；当前 `finish_plan` 的 4 个 `show_*` 开关即时生效并落盘。
- `ISLE_EXTRA`（中央胶囊/托盘）仅占位（默认关）：`finish_plan.extra_island` 供未来接线，不写入任何不存在字段。
- 面板高度 560×460 与现有宿主窗口公式一致：`max(bar_w, 560)+80` 宽、`56+60+460+12 = 588` 高（有 app 槽时按 bar 宽度取 max）；`hit`/`click` 全部本地，无任何 I/O/FFI 副作用。
