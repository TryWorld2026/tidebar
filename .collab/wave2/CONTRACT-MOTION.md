# CONTRACT — 运动内核 `src/motion.blood` + 中央胶囊状态机 `src/pill.blood`（owner: opencode2）

> 子工作树：`motion-pill`（基于 main@37268a0）。单写者文件：新建 `src/motion.blood`、`src/pill.blood`（测试写在同一文件内）。
> **不改任何其它仓库文件**。共享协作：`E:/CodingXM/Tidebar/.collab/wave2/status/opencode-motion.md`、本契约末尾「最终 API 契约」段。

## 背景

- 此前 chiton 认领的 `src/motion.blood`（Smooth 运动内核）+ `src/pill.blood`（中央胶囊状态机 C-01）**未交付**（仓库中不存在这两个文件），现由本切片补齐。
- 无重叠边界：现有 `src/physics.blood`（半隐式欧拉步进引擎）继续服务 hover/ripple 与 G3 面板弹簧（omp 的切片）；`src/motion.blood` 只做 **Smooth 专属**的解析解可打断弹簧 + carrier 错峰 + 图标两层 + 按压光 + 五参数成长，供集成阶段接入/替换增强，不改写 `physics.blood`。
- 参考（许可）：`E:/tmp/smooth-repo/crates/motion` 与 `crates/compose/src/play.rs`（MIT/Apache-2.0，**可移植思路并在文件头署名** `// Motion ideas ported from Smooth (MIT/Apache-2.0, fursonek/smooth)`；不要整段复制 Rust 代码，用 Blood 重写）。GPL 的 `crates/shell` 只读行为。
- `docs/DESIGN.md` 关键事实（Smooth 实测）：Windows spring animation 的 `Period = 1/ω`（不是一次振荡时间）；解析解弹簧中断时给新目标提供当前 x 与 v，无跳变；「同目标不重启」；「put 立即到位」用 1ms 动画；`settle(eps)`、`overshoot()`。

## 1. `src/motion.blood`（namespace `tidebar.motion`）要求

纯 Blood、值语义、确定性、无 FFI 依赖（测试可在任何环境跑）。建议 API（命名可微调，但须覆盖以下语义并在契约写明）：

### 1.1 解析解弹簧（1D）
```blood
@derive(Copy) pub struct Spring { x: f32, v: f32, target: f32, omega: f32, zeta: f32 } // 或带 x0/v0 起始
pub fn omega_for_period(period_s: f32) -> f32      // Smooth 实测：omega = 1/period_s（clamp 下限保护）
pub fn spring_new(x: f32, target: f32, period_s: f32, zeta: f32) -> Spring
pub fn spring_retarget(s: Spring, t: f32, now_s: f32) -> Spring // 保留当前 x、v，换目标（可打断）；同目标直接原样返回（不重启）
pub fn spring_sample(s: Spring, t: f32) -> f32     // 闭式解：欠阻尼/临界/过阻尼三支；t 从 0 起
pub fn spring_velocity(s: Spring, t: f32) -> f32
pub fn spring_settle(s: Spring, now_s: f32, eps_pos: f32, eps_vel: f32) -> f32  // 预计 settle 时间（闭式或解析估算）
pub fn spring_overshoot(s: Spring) -> f32          // 解析最大过冲（zeta>=1 => 0）
pub fn spring_settled(s: Spring, t: f32) -> bool
```
验收（测试）：欠阻尼 ζ=0.62/T=0.5s 的 sample 与数值积分（子步 ≤1/240s 的步进引擎）在 0..2s 内误差 < 1e-3；临界/过阻尼不过冲；retarget 在 t 处位置/速度连续（与中断前 sample 一致，偏差 < 1e-4），从新目标继续收敛；同目标 retarget 不重置相位（sample 连续）；settle/overshoot 与采样吻合（ζ=1 过冲=0；ζ=0.62 过冲≈ exp(-πζ/√(1-ζ²)) 且 >0）。

### 1.2 五参数成长（Glass 成长）
```blood
@derive(Copy) pub struct Growth { x: f32, y: f32, w: f32, h: f32, r: f32 }
pub fn growth_new(x: f32, y: f32, w: f32, h: f32, r: f32) -> Growth
pub fn growth_lerp(a: Growth, b: Growth, t: f32) -> Growth   // t 可为过冲值（外推，r/w/h 下限保护）
pub fn growth_put(a: Growth, b: Growth) -> Growth            // 立即到位（等价 put）
```
验收：t=0/1 精确回到端点；过冲 t=1.06 外推正确且 w/h/r 不为负；全部五参数同源。

### 1.3 Carrier 错峰（岛从指针处扩散出场）
```blood
@derive(Copy) pub struct Carrier { delay_s: f32, zeta_scale: f32, start_scale: f32 } // 或等价
pub fn carrier_for(dist: f32, max_dist: f32, base_delay_s: f32) -> Carrier
```
语义（Smooth：delay 随到指针距离增大；近的 start scale 更小、阻尼更小/摆幅更大）：dist=0 → delay=0；dist 增大 → delay 单调增（上限 max_delay）；近 → `zeta_scale < 1`（更弹，如 0.75..1.0）、`start_scale` 更小（如 0.86..1.0）；远 → scale→1、zeta_scale→1。测试覆盖单调性与边界（dist<0、dist>max_dist）。

### 1.4 图标两层（外层悬停放大 / 内层按压挤压 + 打开跳动）
```blood
pub fn icon_outer_scale(influence: f32, max_grow: f32) -> f32  // 1 + max_grow * clamp(influence,0,1)
pub fn icon_inner_press(down: f32) -> f32                      // down 0..1 → 挤压（如 1 - 0.12*down），带缓动
pub fn icon_open_hop(age_s: f32) -> f32                        // 打开后跳一下的位移（s>0 抛物线+衰减，有限时长后为 0）
```
测试：边界值、hop 在 age=0 与结束时为 0、峰值合理（>0 且 < max）、非负衰减。

### 1.5 按压光（press glow）
```blood
@derive(Copy) pub struct PressGlow { age_s: f32, life_s: f32 }
pub fn press_glow_new(hit_x: f32, hit_y: f32, now_s: f32) -> PressGlow  // 或仅以 age 驱动
pub fn press_glow_progress(g: PressGlow) -> f32  // 0..1 半径扩张进度（clamp）
pub fn press_glow_alpha(g: PressGlow) -> f32     // 先亮后淡出到 0
pub fn press_glow_done(g: PressGlow) -> bool
```
测试：progress 单调到 1、alpha 在结束点为 0、done 边界正确。

### 1.6 reduced-motion / feel 映射
- 提供 `pub fn reduced(zeta: f32) -> f32` / 或 `spring_new(...)` 的可选 `reduced: bool`（reduced 时 ζ=1 且周期缩短，参考 `physics.blood` 的 `feel_period/feel_zeta` 语义）；测试。

## 2. `src/pill.blood`（namespace `tidebar.pill`）要求 — PRD C-01 中央胶囊状态机

纯状态机 + 几何目标，不画图、不碰 `panel_*.blood`/`main.blood`；由集成阶段接入。

### 2.1 状态与事件
- 事件种类 `Kind`：`Idle`、`Music`、`Volume`、`Timer`、`Clipboard`、`Code`（验证码）、`Notification`（可用整数常量 + 对应 `pub const`，Blood enum 支持见现有代码：`hotkeys.blood` 的 `Intent` 枚举可参考；若 enum 不便用于 FFI/存储，用 i32 常量）。
- 优先级（Smooth/PRD：验证码与计时器高优先；普通通知低优先且 DND 下不弹）：`Code > Timer > Volume > Music > Clipboard > Notification`（或合理顺序，测试钉死）。
- 事件结构：`Event { kind, text: str, sub: str, show_ms: i32, ... }`（纯值类型/可 Copy 字段 + str 需注意所有权，参考现有模块 struct 风格；或存字符串表由宿主传）。
- 队列与轮播：多个事件同时到达按优先级排队；高优先抢占/或先播完当前再按优先级轮播（选一种并测试：建议「当前未结束则入队；结束/关闭后按优先级取下一个」；同 kind+text 去重）；`dnd: bool` 时 `Notification` 不入队直接丢弃（`Code`/`Timer` 仍可入队）；每个事件有 `show_ms`（0 用默认，默认常量给出）；悬停时暂停自动收起（`hover` 标志）。
- 状态机 API 建议：
```blood
pub struct Pill { ... } // 当前事件、剩余时间、队列、展开进度/目标、dnd、hover
pub fn pill_new() -> Pill
pub fn pill_push(mut p: Pill, ev: Event) -> i32      // 返回是否入队/替换（语义钉死）
pub fn pill_tick(mut p: Pill, dt_ms: i32) -> i32     // 返回状态变化位（如 1=内容变, 2=收起, 4=展开进度变）
pub fn pill_current(p: Pill) -> i32                  // 当前 kind（Idle 无）
pub fn pill_expanded(p: Pill) -> bool                // 是否展开成富内容卡片
pub fn pill_geom(p: Pill, base_w: f32, base_h: f32, card_w: f32, card_h: f32) -> (f32, f32) // 目标宽高：胶囊↔卡片按展开进度插值
pub fn pill_dismiss(mut p: Pill) -> i32              // 手动关闭当前 → 取下一个
pub fn pill_set_hover(mut p: Pill, on: bool)
pub fn pill_set_dnd(mut p: Pill, on: bool)
pub fn pill_pending(p: Pill) -> i32
pub fn pill_click_intent(p: Pill) -> i32             // 例如 1=展开 Home（宿主接线用；文档写明）
```
（最终签名/语义可微调，但必须写进契约末尾「最终 API 契约」+ 完整测试。）

### 2.2 测试（≥ 12 条 `test "pill ..."` / `test "motion ..."`）
覆盖：优先级排队与轮播顺序；同级按到达顺序；去重；DND 丢弃普通通知但保留高优先；show_ms 到期自动收起并切下一个；hover 暂停收起；几何插值（展开/收起两端精确、进度单调）；空队列 Idle 几何=基础胶囊；dismiss 切下一个；tick 状态位；边界（dt<=0、show_ms=0、负值保护）。

## 3. 验证与交付

- `blood check` ok；`blood test -k motion`、`blood test -k pill` 全绿；`blood test` 整体全绿（基线 345 + 新增）。
- 注意：新文件不被 main 引用也可通过 `blood check`（已实测）；不必也不许改 main.blood 接线。
- 交付：`status/opencode-motion.md`（进度/决定/最终摘要）；`CONTRACT-MOTION.md` 末尾补「最终 API 契约」（精确结构体/函数签名、语义、接入方式建议：main.blood 如何用 motion 驱动 panel open/icon/press glow、pill 如何与中央胶囊几何/事件源绑定）；子工作树分支提交两个新文件。
- 风格：`let` 可重赋值、无 `let mut`、`mut` 参数、无分号、`while`、顶层 `test`；与 `src/physics.blood` / `src/switcher.blood` 的简洁风格一致；每函数职责单一。
