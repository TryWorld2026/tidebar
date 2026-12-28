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

---

## 最终 API 契约（owner: claude-motion / worktree `motion-pill`, 2026-12-28）

> 实现：`src/motion.blood`（namespace `tidebar.motion`，14 tests）+ `src/pill.blood`（namespace `tidebar.pill`，17 tests）。
> 验证：`blood check` ok；`blood test -k motion` 16/16（14 新增 + 2 既有 physics 测试名含 "motion"）；`blood test -k pill` 24/24（17 新增 + 7 既有 layout/panel_shot/panel_timer 测试名含 "pill"）；`blood test` **376/376**（基线 345 + 31 新增）。
> 进度与设计取舍：`E:/CodingXM/Tidebar/.collab/wave2/status/claude-motion.md`。**未改** `src/physics.blood`、`main.blood` 或任何其它仓库文件；未接线（待集成阶段）。
> 独立审查已执行：端点 1-ULP 精确性、`spring_settle` 已 settle 归零、近临界分支阈值、`start_next` 失败路径、测试缺口均已修复/补测（见 §C）。

### A. `src/motion.blood` — namespace `tidebar.motion`

文件头署名：`// Motion ideas ported from Smooth (MIT/Apache-2.0, fursonek/smooth)`（Smooth `crates/motion/src/lib.rs` + `crates/compose/src/play.rs` 思路移植，Blood 重写，未复制 Rust 代码）。

#### A.1 常量

| 常量 | 值 | 含义 |
|---|---|---|
| `MIN_PERIOD_S` | `0.02` | `omega_for_period` 的周期下限（ω ≤ 50 rad/s） |
| `SETTLE_EPS_POS` | `0.001` | `spring_settled` 默认位置容差 |
| `SETTLE_EPS_VEL` | `0.01` | `spring_settled` 默认速度容差 |
| `REDUCED_PERIOD_SCALE` | `0.6` | reduced-motion 周期缩放（同 `physics.feel_period`） |
| `CARRIER_ZETA_NEAR` | `0.75` | dist=0 处 `zeta_scale` |
| `CARRIER_START_NEAR` | `0.86` | dist=0 处 `start_scale` |
| `ICON_PRESS_SQUASH` | `0.12` | 内层按压最大挤压比例 |
| `HOP_DURATION_S` | `0.52` | 图标打开跳动总时长（Smooth hop 520 ms） |
| `HOP_HEIGHT` | `9.0` | 主跳动峰高 DIP（Tidebar X-01 既有弹跳高度） |
| `PRESS_GLOW_LIFE_S` | `0.42` | 按压光默认寿命（Smooth bloom 420 ms） |

#### A.2 结构体（字段可读；均为值语义）

```blood
@derive(Copy) pub struct Spring { x: f32, v: f32, target: f32, omega: f32, zeta: f32 }
// x/v/target：age = 0 时刻的位置、速度、目标；omega=1/period_s；zeta>=0（构造时夹取）
@derive(Copy) pub struct Growth { x: f32, y: f32, w: f32, h: f32, r: f32 }
// Glass 五参数成长 (x, y, w, h, r)
@derive(Copy) pub struct Carrier { delay_s: f32, zeta_scale: f32, start_scale: f32 }
@derive(Copy) pub struct PressGlow { age_s: f32, life_s: f32, x: f32, y: f32 }
// x/y = 点击点（相对按钮的 DIP）；age_s 由 press_glow_advance 推进
```

#### A.3 解析解弹簧（`omega = 1 / Period`，Smooth 实测）

```blood
pub fn omega_for_period(period_s: f32) -> f32                 // period <= MIN_PERIOD_S 时夹到 0.02（ω<=50）
pub fn spring_new(x: f32, target: f32, period_s: f32, zeta: f32) -> Spring   // v=0
pub fn spring_at(x: f32, v: f32, target: f32, period_s: f32, zeta: f32) -> Spring // 显式初速度（retarget 等价状态）
pub fn spring_target(s: Spring) -> f32
pub fn spring_sample(s: Spring, age_s: f32) -> f32           // 闭式位置；欠阻尼 / 临界(|ζ-1|<1e-4) / 过阻尼；age<=0 返回 s.x
pub fn spring_velocity(s: Spring, age_s: f32) -> f32         // 闭式速度（sample 的导数）；age<=0 返回 s.v
pub fn spring_retarget(s: Spring, age_s: f32, target: f32) -> Spring
pub fn spring_overshoot(s: Spring) -> f32                    // ζ>=1 → 0；否则 exp(-πζ/√(1-ζ²))（只依赖 ζ，同 Smooth）
pub fn spring_settle(s: Spring, age_s: f32, eps_pos: f32, eps_vel: f32) -> f32 // 从 age_s 起剩余 settle 秒数
pub fn spring_settled_eps(s: Spring, age_s: f32, eps_pos: f32, eps_vel: f32) -> bool
pub fn spring_settled(s: Spring, age_s: f32) -> bool         // 默认容差 SETTLE_EPS_POS / SETTLE_EPS_VEL
```

语义要点：

- **age 由调用方累加**（不读系统时钟）。`spring_sample(s, age_s)` 的 `age_s` 从弹簧启动（或上一次 retarget 重定基）起算。
- **`spring_retarget(s, age_s, target)`**：
  - `target != s.target`：在 `age_s` 处求当前 x、v，返回一个 age=0 的新 `Spring`（目标改为 `target`，omega/zeta 不变）。位置/速度连续（无跳变），从新目标继续收敛。
  - `target == s.target`：**原样返回 `s`**（不重启、不重置相位；调用方继续用原 age）。
  - 接入范式（main.blood 每个动画标量）：
    ```blood
    if target != tidebar.motion.spring_target(sp) {
        sp = tidebar.motion.spring_retarget(sp, age, target)
        age = 0.0
    }
    age += dt_s
    let x = tidebar.motion.spring_sample(sp, age)   // 与 spring_velocity(sp, age) 成对使用
    ```
  - 与建议签名的差异：契约建议 `spring_retarget(s, t, now_s)`；最终为 `(s, age_s, target)`，参数顺序/命名更明确。
- **`spring_settle`**：返回**从 `age_s` 起到「此后一直满足 |x−target|≤eps_pos 且 |v|≤eps_vel」还需的秒数**（`age_s=0` 即总 settle 时间；已 settle → 0）。
  - 包络法：欠阻尼用位置/速度振幅闭式；临界/过阻尼用包络（临界解根，过阻尼慢模态）。
  - 零值判定用原始 `eps_pos/eps_vel`：若包络从 launch 起就全程在容差内（如初始残差 ≤ eps 的临界/单调弹簧），直接返回 0；仅当确实需要正时间时，才对根使用 `eps * 0.998` 安全系数（返回时刻保证严格 settled）；`age_s >= plain_settle` 时返回 0。
  - `eps<1e-6` 夹到 `1e-6`；`zeta<=0` 返回 `1e9`（永不 settle）。
  - 实测保守度：DIP 尺度（0→300, ω=15）比真实最后越界点晚 0–0.12 s（样本最大约 19%，绝对量很小）。
- **`spring_settled`** 用闭式采样判定（非包络）；`spring_settled_eps` 可自定义容差。
- **`spring_overshoot`** 只依赖 ζ，不依赖初始距离/速度（同 Smooth `Spring::overshoot`）。
- 数值验收（`test "motion closed-form spring matches 240 Hz RK4 integration"`）：ζ=0.62、period=0.5s（ω=2）、0..2s，对比 RK4 h=1/240 位置误差实测 ~3e-11（<1e-3）；Smooth 尺度 period=1/15、ζ=0.78 同样 <1e-3；临界 ζ=1.0 与过阻尼 ζ=1.6 亦有 RK4 对照；另以半隐式 Euler 子步 h=1/1920（仍 ≤1/240）对比慢弹簧误差 ~4e-4（<1e-3）。
  - 近临界缝（`test "motion closed-form stays accurate across the near-critical seam"`）：ζ=0.999 / 1.001 / 1.00005 / 0.99995 与 RK4 对照位置误差 <1e-3（实测 f32 最大 ~2.3e-5）。临界专支阈值由 1e-3 收紧到 `ZETA_EPS = 1e-4`：ζ=0.999 时误差从 ~0.135 DIP（幅度 300）降到 ~7e-3 DIP（幅度 300）。
  - 备注：若用半隐式 Euler h 恰为 1/240，ω=2 的慢弹簧误差 ~3.2e-3（步长相对周期过粗），所以单元测试用 RK4(1/240) + 细子步 Euler 两种数值积分验证。

#### A.4 reduced-motion 映射（同 `physics.blood` 的 feel 语义）

```blood
pub fn reduced(zeta: f32) -> f32                 // 恒返回 1.0（临界阻尼，无过冲）
pub fn reduced_period(period_s: f32) -> f32      // max(MIN_PERIOD_S, period * 0.6)
pub fn spring_feel(x: f32, target: f32, period_s: f32, zeta: f32, reduced_motion: bool) -> Spring
```

- `reduced_motion=true` → `zeta=1.0`、`period*0.6`（与 `physics.feel_zeta/feel_period(reduced=true)` 一致）；`false` → 原参数 `spring_new`。
- 测试：reduced 无过冲、峰值 ≤1.0005、比 springy 更快 settle；plain 保留原 zeta/omega。

#### A.5 五参数成长（Glass）

```blood
pub fn growth_new(x: f32, y: f32, w: f32, h: f32, r: f32) -> Growth
pub fn growth_lerp(a: Growth, b: Growth, t: f32) -> Growth
pub fn growth_put(a: Growth, b: Growth) -> Growth
```

- 五参数用同一个 `t` 线性插值；`t=0/1` 精确回到 `a`/`b`（代码对 `t == 0.0 / 1.0` 短路返回端点，避免 `a + (b-a)` 的 1-ULP 舍入）。
- `t` 可取其它值（弹簧过冲外推）：x/y 不夹取；**w/h/r 下限 0**（绝不出现负尺寸/负圆角）。
- `growth_put(a,b)` 等价 Smooth 的 `put`（立即到位）：返回 `b`。

#### A.6 Carrier 错峰

```blood
pub fn carrier_for(dist: f32, max_dist: f32, base_delay_s: f32) -> Carrier
```

- `u = clamp(dist / max_dist, 0, 1)`；`dist<=0 → u=0`；`dist>=max_dist → u=1`；`max_dist<=0` 时 `dist>0 → u=1`。
- `delay_s = max(base_delay_s,0) * u`（dist=0 → 0；远处最大 `base_delay_s`）。
- `zeta_scale = 0.75 + 0.25*u`（近处更弹 <1，远处 1.0）。
- `start_scale = 0.86 + 0.14*u`（近处起始更小，远处 1.0）。
- 使用：`let c = carrier_for(|cursor_x - island_cx|, max_dist, 0.12); let zeta = base_zeta * c.zeta_scale; let start_scale = base_scale * c.start_scale;` 延迟用 `sample(sp, max(0, age - c.delay_s))` 实现（或到 delay 后启动）。

#### A.7 图标两层

```blood
pub fn icon_outer_scale(influence: f32, max_grow: f32) -> f32   // 1 + max_grow * clamp(influence,0,1)
pub fn icon_inner_press(down: f32) -> f32                      // down 0..1 → 1 - 0.12 * ease_out(down)
pub fn icon_open_hop(age_s: f32) -> f32                        // 打开后向上跳的位移（DIP，>=0）
```

- 外层：`influence` 为指针影响 0..1（可复用 `physics.scale_target` 的距离衰减）；`max_grow` 如 0.25–0.30。
- 内层按压：`ease_out(d)=1-(1-d)^2`；`down=0→1.0`，`down=1→1-0.12=0.88`；越界夹取。
- 打开跳动：`age_s<=0` 或 `>=0.52s` 返回 0；主抛物线峰高 9 DIP（u=0.31 处），u∈[0.62,1] 为幅度 0.22（≈2 DIP）的衰减回弹；全程非负。
- 使用：`icon_y -= motion.icon_open_hop(age_s)`（或宿主按需缩放）；reduced/calm 时宿主跳过此位移（与 Smooth calm `hop=0` 一致）；触发时机 = 点击启动应用/后台弹出。

#### A.8 按压光（age 驱动）

```blood
pub fn press_glow_new(hit_x: f32, hit_y: f32) -> PressGlow            // 默认 life 0.42s
pub fn press_glow_new_life(hit_x: f32, hit_y: f32, life_s: f32) -> PressGlow
pub fn press_glow_advance(g: PressGlow, dt_s: f32) -> PressGlow       // dt<=0 原样返回；age 饱和到 life
pub fn press_glow_progress(g: PressGlow) -> f32                       // 0..1 半径扩张进度
pub fn press_glow_alpha(g: PressGlow) -> f32                          // 0 → 1（前 15% 寿命）→ 线性淡出到 0
pub fn press_glow_done(g: PressGlow) -> bool                          // age>=life 或 life<=0
```

- 与契约建议差异：采用「仅以 age 驱动」变体（契约允许）：`new(hit_x, hit_y)`（默认 life）/`new_life` + 每帧 `press_glow_advance(g, dt_s)`；`now_s` 参数不需要。
- 结束点：`progress=1.0`、`alpha=0.0`、`done=true`；`life<=0` 立即 done；负 dt 忽略。
- 渲染建议：圆形径向光，圆心 `(g.x, g.y)`，半径 `reach * (0.12 + 0.88 * progress)`（`reach` 到按钮最远角距离，参考 Smooth `bloom`），透明度 `alpha`；裁剪到按钮圆角矩形；`done` 后丢弃。reduced 时可不显示或 `new_life(x,y,0.0)`。

#### A.9 main.blood 接入建议（集成阶段）

1. **面板开/合（G3 已用 `physics` 步进；motion 作为可替换增强，**不要同时驱动同一属性**）**：
   - 打开：`period = 1.0/15.0 ≈ 0.0667`（ω=15）、`zeta=0.78`（Smooth `panel`）；关闭回退：`period = 1.0/19.0 ≈ 0.0526`、`zeta=1.0`（Smooth `retreat`，不反弹）；选中框/跟随：`period=1.0/22.0`、`zeta=0.82`。
   - 每帧：`age += dt_ms * 0.001`；目标变化时按 A.3 范式 retarget+age=0；`let t = spring_sample(sp, age)`（过冲时 t 可 >1，`growth_lerp` 会按 t 外推）；`let g = growth_lerp(from_growth, to_growth, t)`；用 `g.x/g.y/g.w/g.h/g.r` 统一驱动玻璃底/tint/rim/阴影/内容表面。
   - settle 判定：归一化 0..1 尺度可直接 `spring_settled(sp, age)`；DIP 尺度用 `spring_settled_eps(sp, age, 0.25, 1.0)` 或 `spring_settle(sp, age, eps_pos, eps_vel) <= 0.0` → 精确贴到目标几何并恢复 120ms 空闲等待。
   - reduced：用 `spring_feel(0.0, 1.0, period, zeta, reduced)`（或 `--no-anim`/系统关动画时直接 `growth_put` 到位）。
2. **岛屿出场 / hover 抬升**：
   - 出场：`let c = carrier_for(abs(cursor_x - cx), max_dist, 0.12)`；`let sp = spring_feel(start_scale, 1.0, 1.0/23.0, 0.78 * c.zeta_scale, reduced)`；延迟 `c.delay_s`。
   - hover 放大：外层 `icon_outer_scale(influence, 0.30)`（或继续用 `physics.step_row`；两者二选一）。
3. **图标**：外层 scale 用 `icon_outer_scale`；内层按压用 `icon_inner_press(down)`（down 由按键/鼠标按下 0→1 过渡）；打开跳动 `icon_open_hop(age_s)` 从点击启动/出现新窗口起计（reduced 跳过）。
4. **按压光**：点击时创建 `PressGlow`（局部坐标），每帧 advance、绘制、`done` 丢弃；每个按钮一个活动 glow 或全局单个即可。
5. **避免重复驱动**：现有 `physics.blood` 的 hover/ripple/G3 继续可用；motion 只用于上述新效果/替换时逐步切换，不要把 `physics.step_zeta` 与 `motion.spring_sample` 同时写同一玻璃参数。

### B. `src/pill.blood` — namespace `tidebar.pill`（PRD C-01 中央胶囊状态机）

#### B.1 常量

```blood
pub const KIND_IDLE: i32 = 0
pub const KIND_MUSIC: i32 = 1
pub const KIND_VOLUME: i32 = 2
pub const KIND_TIMER: i32 = 3
pub const KIND_CLIPBOARD: i32 = 4
pub const KIND_CODE: i32 = 5
pub const KIND_NOTIFICATION: i32 = 6

pub const DEFAULT_SHOW_MS: i32 = 3000   // show_ms <= 0 时使用（PRD 默认 3s）
pub const EXPAND_MS: i32 = 180          // 胶囊↔卡片几何过渡时长

pub const CHG_NONE: i32 = 0
pub const CHG_CONTENT: i32 = 1          // 当前事件内容变化（切下一个或回 Idle）
pub const CHG_COLLAPSE: i32 = 2         // 最后一个事件到期且无待播 → 进入 Idle/收起
pub const CHG_GEOM: i32 = 4             // expand_t 本次 tick 变化

pub const PUSH_IGNORED: i32 = 0         // 重复（同 kind+text 已在当前/队列）
pub const PUSH_STARTED: i32 = 1         // 接受并立即成为当前（原为 Idle）
pub const PUSH_QUEUED: i32 = 2          // 接受并排队
pub const PUSH_DROPPED: i32 = 3         // 拒绝（无效 kind / DND 下 Notification）

pub const CLICK_OPEN_HOME: i32 = 1      // 点击胶囊 → 打开 Home 面板（0 未定义，保留给「无动作」）
```

优先级（`priority(kind)`，数值越大越优先）：**Code 6 > Timer 5 > Volume 4 > Music 3 > Clipboard 2 > Notification 1**；Idle/未知 = 0。测试钉死该顺序。

#### B.2 结构体

```blood
pub struct Event { kind: i32, text: str, sub: str, show_ms: i32 } // 用 event_new 构造
pub struct Pill { ... }  // 不透明：cur/left_ms/hover/dnd/expand_t/queue
```

- `pub fn event_new(kind: i32, move text: str, move sub: str, show_ms: i32) -> Event`
- `Pill` 含 `Vec<Event>` 与字符串，仅用于 Blood 宿主侧状态；**不要跨 FFI 按值传递**；FFI 只需传 `pill_geom` 得到的 w/h 与 `pill_current` 等数值。

#### B.3 函数与语义

```blood
pub fn priority(kind: i32) -> i32
pub fn pill_new() -> Pill

pub fn pill_push(mut p: Pill, move ev: Event) -> i32
```
- 顺序：无效 kind → `PUSH_DROPPED`；`dnd && Notification` → `PUSH_DROPPED`；与当前或队列同 `kind+text` → `PUSH_IGNORED`；当前为 Idle → 成为当前（`left_ms=eff_show_ms(ev.show_ms)`）→ `PUSH_STARTED`；否则 `queue.push(ev)` → `PUSH_QUEUED`。
- 非抢占：新事件不会打断正在显示的事件。
- DND 只做准入控制（`pill_push` 丢弃 Notification）；代码/计时器等其它 kind 照常；已排队事件不因开启 DND 被清除。
- 去重比较 `kind` + `text`（忽略 `sub`/`show_ms`）；当前事件结束后同事件可再次显示。

```blood
pub fn pill_tick(mut p: Pill, dt_ms: i32) -> i32
```
- `dt_ms <= 0`：原样返回 `CHG_NONE`（不改动任何字段）。
- 倒计时：当前非 Idle 且 `!hover` 时 `left_ms -= dt_ms`；`<=0` 时：有队列 → 按优先级取下一个（同级到达顺序，严格 `>`），`CHG_CONTENT`；无队列 → 当前变 Idle、`left_ms=0`、`CHG_CONTENT|CHG_COLLAPSE`。每 tick **最多切换一次**当前事件；过期后剩余 dt 不扣给下一事件（下一事件从完整 `show_ms` 开始）。
- 展开进度：`want = (当前非 Idle || hover) ? 1.0 : 0.0`；`expand_t` 以 `dt_ms/EXPAND_MS` 线性向目标移动并夹到 `[0,1]`；有变化则 `CHG_GEOM`。
- 组合返回值按位 OR（例如最后事件到期且未完全收起时为 `CHG_CONTENT|CHG_COLLAPSE|CHG_GEOM` = 7）。

```blood
pub fn pill_current(p: Pill) -> i32          // 当前 kind（KIND_IDLE 无事件）
pub fn pill_expanded(p: Pill) -> bool        // = 当前非 Idle || hover（详见下）
pub fn pill_expand(p: Pill) -> f32           // expand_t 0..1
pub fn pill_geom(p: Pill, base_w: f32, base_h: f32, card_w: f32, card_h: f32) -> (f32, f32)
pub fn pill_dismiss(mut p: Pill) -> i32      // 关闭当前，按优先级取下一个；返回新当前 kind
pub fn pill_set_hover(mut p: Pill, on: bool)
pub fn pill_set_dnd(mut p: Pill, on: bool)
pub fn pill_pending(p: Pill) -> i32          // 待播数量（不含当前）
pub fn pill_click_intent(p: Pill) -> i32     // 恒 CLICK_OPEN_HOME (1)
pub fn pill_text(p: Pill) -> str             // 当前 text（clone；Idle 为 ""）
pub fn pill_sub(p: Pill) -> str              // 当前 sub
pub fn pill_remaining_ms(p: Pill) -> i32     // 当前剩余显示毫秒（Idle 0；hover 冻结时保持剩余值）
pub fn pill_show_ms(p: Pill) -> i32          // 当前事件有效总时长（Idle 0）；进度环 elapsed = show_ms - remaining_ms
```

- **`pill_expanded`**：表示「是否应以富内容卡片呈现」= 当前有事件 **或** hover。hover 空闲胶囊时也展开 idle 详情卡（PRD：悬停胶囊展开详情）；离开 hover 后下一次 tick 起 `expand_t` 收回。收起动画期间（已回 Idle、hover=false）`pill_expanded` 立即为 false，但 `pill_expand`/`pill_geom` 仍在回落，宿主可据此做过渡。
- **`pill_geom`**：`t = clamp(expand_t,0,1)`；`t<=0` 直接返回 `(base_w, base_h)`、`t>=1` 直接返回 `(card_w, card_h)`（任意 f32 尺寸精确相等，无 1-ULP 偏差）；中间值线性插值。Idle 且无 hover 时精确等于 `(base_w, base_h)`，完全展开时精确等于 `(card_w, card_h)`。
- **`pill_dismiss`**：当前 Idle → 返回 `KIND_IDLE`（无变化）；否则结束当前并从队列取最高优先（同级先到）→ 返回新 kind；队列空 → 当前 Idle、返回 `KIND_IDLE`，几何在后续 tick 中按 `EXPAND_MS` 收回到 base。dismiss 不改变 hover/dnd；hover 仍开着时 idle 详情卡保持展开。
- **hover**：`pill_set_hover(true)` 暂停倒计时（`left_ms` 不变，事件不会到期）；空闲时使展开目标变 1；`false` 后恢复倒计时/收回。
- **`show_ms`**：`<=0` 一律按 `DEFAULT_SHOW_MS=3000`；自定义值按值生效；队列中事件各自的 `show_ms` 保留到其成为当前时生效。
- **click**：`pill_click_intent` 恒为 `CLICK_OPEN_HOME (1)`（PRD：点击胶囊展开 Home 面板）；未来验证码「点击复制」等可按 kind 扩展而不改宿主调用点。
- 队列不设上限（最小实现；宿主可自行限流）。

#### B.4 建议的状态机视图

```
Idle --push(now idle)--> Active(expanded target=1)
Idle --hover on-------> IdleDetail(card, no countdown)
Active --push----------> Active + Queue (PUSH_QUEUED)
Active --tick left<=0--> [queue nonempty] Active(next highest priority, CHG_CONTENT)
Active --tick left<=0--> [queue empty]   Idle (CHG_CONTENT|CHG_COLLAPSE; expand 1→0, CHG_GEOM)
Active --dismiss-------> Active(next) 或 Idle (返回值 = 新 kind; 后续 tick 收起)
Active --hover on------> countdown paused (expand stays 1)
```

#### B.5 宿主接线建议（集成阶段，不改 panel_*/main.blood 语义）

- 在应用状态里放 `let pill = tidebar.pill.pill_new()`；每帧取 `dt_ms`（复用现有 `frame_dt_ms()`，clamp ≥0）调用 `let bits = pill_tick(mut pill, dt_ms)`。
- **所有权**：`event_new(kind, move text, move sub, show_ms)` 与 `pill_push(mut pill, move ev)` 按值接收事件；字面量可直接传（`event_new(KIND_MUSIC, "Title", "Artist", 0)`），动态字符串/已有 `Event` 变量在调用点加 `move`（如 `event_new(k, move title, move sub, 0)`、`pill_push(mut pill, move ev)`）。
- **事件源 → `event_new` + `pill_push`**（示例 show_ms=0 用默认 3000）：
  - 媒体切换（GSMTC）：`event_new(KIND_MUSIC, title, artist, 0)`。
  - 音量变化（X-04 接管后）：`event_new(KIND_VOLUME, "Volume 42%", "", 1500)`。
  - 计时器完成（`timer.consume_signal`）：`event_new(KIND_TIMER, label, "Done", 0)`。
  - 验证码识别（C-05）：`event_new(KIND_CODE, code, "Click to copy", 0)`（text 只在内存，不落盘/不日志）。
  - 剪贴板/瞬时提示（Copied/已固定/已截图）：`event_new(KIND_CLIPBOARD, msg, "", 1800)`（DND 也显示；若希望可被 DND 拦截则用 Notification）。
  - Windows 通知（C-04）：`event_new(KIND_NOTIFICATION, title, app, 0)`。
  - 去重天然生效：同一媒体曲目/同一验证码重复推送只保留一条。
- **绑定宿主输入**：
  - 命中外层胶囊区域 ↔ `pill_set_hover(mut pill, on)`（进入/离开）。
  - 设置里的免打扰 ↔ `pill_set_dnd(mut pill, on)`。
  - 点击胶囊 → `let intent = pill_click_intent(pill)`；`1` → 打开 Home 面板（`panel_id = 8` 或既有 Home 开关）。
  - 右键/Esc/滑动手势关闭当前 → `pill_dismiss(mut pill)`。
  - 推入新事件后，如返回 `PUSH_STARTED` 且主循环在休眠，立即重绘并唤醒（同 panel 打开逻辑）。
- **几何绑定**（每帧）：
  ```blood
  let (pw, ph) = tidebar.pill.pill_geom(pill, pill_base_w, pill_base_h, pill_card_w, pill_card_h)
  // 用 (pw, ph) 驱动中央胶囊/卡片的玻璃 surface（五参数 x,y,w,h,r；锚点由宿主选：
  // 底部停靠时底边固定/居中展开，或与 G3 面板同一锚点策略）。
  // 内容：pill_expanded(pill) 为 true 时画富卡片（icon + pill_text + pill_sub +
  //       剩余时间环 pill_remaining_ms / 待播角标 pill_pending）；否则画空闲极简状态
  //       （时间/媒体小图标/日程/AI 环等由宿主从现有模块取数）。
  // 动画：pill_expand(pill) 可驱动内容交叉淡入/裁剪；bits 用于决定重绘哪些表面：
  //   CHG_CONTENT → 内容刷新；CHG_GEOM → 几何/表面尺寸更新；CHG_COLLAPSE → 收起完成路径。
  // 注意：倒计时本身不产生状态位（bits 可能为 0）；只要 pill_current(pill) != KIND_IDLE
  // 或 pill_expand(pill) 在 0..1 之间，宿主应按 16ms 帧继续重绘（进度环/几何动画）。
  ```
- **空闲态**：`pill_current(pill) == KIND_IDLE` 时状态机不承载常驻内容（时间/媒体小图标/AI 用量小环等由宿主绘制）；hover 空闲时用现有数据填进展开卡片即可。
- **确定性**：模块不读系统时间；测试/回放只需喂 dt 序列（`pill_tick` 对 `dt<=0` 免疫；大 dt 只推进一个事件）。

### C. 已知取舍与遗留

- `motion.blood` 与 `physics.blood` 并存（契约要求）：`motion` 是解析解/新效果内核，`physics` 继续服务既有 G3/hover/ripple；集成时按属性二选一，不要同时驱动同一玻璃参数。
- `spring_settle` 为包络估算（保守、保证不早于真实 settle；DIP 尺度样本最多晚 ~0.12 s / ~19%），不是逐点精确 last-exceedance；已满足容差（包络从 launch 起全程在 eps 内）返回 0。
- `spring_retarget` 同目标返回原 `s`：宿主**只在目标变化时**将 age 归 0（见 A.3 范式），否则会回到旧初值。
- 近临界 `ZETA_EPS = 1e-4`：临界专支在 ζ∈[0.9999,1.0001] 使用临界公式，f32 实测误差 ≤2.3e-5（归一化幅度）；再收紧收益极小且增加 f32 舍入风险。`spring_overshoot` 仍按 ζ>=1 → 0 / 公式（近临界过冲趋近 0）。
- 独立审查（15 条发现归并为 5 项，全部处理）：① `growth_lerp`/`pill_geom` 端点短路保证精确（补非二进制可表示尺寸测试）；② `spring_settle` 先按原始 eps 判零、仅正时间根乘 0.998（补已 settle/负方向/非零初速度测试）；③ `ZETA_EPS` 1e-3→1e-4 并补 0.999/1.001/临界带内 RK4 对照；④ `start_next` 的 `NotFound` 分支改为 `return false`（不再伪造 Idle 成功态）；⑤ 补临界/过阻尼 RK4、长字符串队列生命周期测试。
- `pill_expanded` 含 hover（空闲 hover 也展开详情卡）；`CHG_COLLAPSE` 在「最后事件到期/无队列」的 tick 报出，geometry 回落由 `CHG_GEOM` 描述至 `pill_expand==0`；DND 只做准入拦截；队列无上限。以上均可用一行调整，测试已钉死当前语义。
- `icon_open_hop` 含 0.22 幅度小回弹（Smooth hop 形状）；reduced/calm 时由宿主跳过。
- lint：两个新模块未接线，`blood lint` 的 `unwired_export` 警告与仓库既有未接线模块一致，非门禁；其余 lint 0 警告（测试/内部 helper 已用 `priv fn`，消除 `silent_catch`）。
- 未做：2D 向量弹簧（宿主用两个 `Spring` 即可）、pill 队列容量上限/清理策略、`pill_click_intent` 的按 kind 扩展（Copied/OpenMedia）、motion→main.blood 实际接线与实机验证（属集成阶段）。

---

### D. Smooth motion tokens + bloom / hop 精确曲线（追加，2026-12-29）

> 追加入 `src/motion.blood`（只追加新 pub 结构/常量/函数与 13 条测试；**未改**既有函数签名/语义；`src/pill.blood` 未动）。
> 精确签名表、数值表与接入示例见 `E:/CodingXM/Tidebar/.collab/wave2/status/motion-tokens.md`；来源：`docs/QUALITY-TOKENS.md` §2/§3、Smooth `motion/src/lib.rs` + `compose/src/play.rs` + `compose/src/glass.rs`（MIT/Apache-2.0）。

#### D.1 速度/手感映射 + token `(ω, ζ)`

```blood
@derive(Copy) pub struct OmegaZeta { omega: f32, zeta: f32 }

pub fn motion_k(speed: i32) -> f32                       // speed 0=快 1.4; 1=标准 1.0; 2=慢 0.72; 其它 1.0
pub fn tok_apply(omega: f32, zeta: f32, speed: i32, calm: bool, reduced: bool) -> OmegaZeta
pub fn is_instant(tok: OmegaZeta) -> bool                // tok.omega <= 0
pub fn tok_scaled(base: OmegaZeta, speed: i32, calm: bool, reduced: bool) -> OmegaZeta

pub fn tok_panel() -> OmegaZeta          // (15.0, 0.78)
pub fn tok_retreat() -> OmegaZeta        // (19.0, 1.0)
pub fn tok_follow() -> OmegaZeta         // (22.0, 0.82)
pub fn tok_emerge(near: f32) -> OmegaZeta // n=clamp(near,0,1) -> (23.0+4.0*n, 0.78-0.24*n)
pub fn tok_sink() -> OmegaZeta           // (24.0, 1.0)
pub fn tok_bounce() -> OmegaZeta         // (25.0, 0.42)
pub fn tok_swing() -> OmegaZeta          // (13.0, 0.5)
pub fn tok_feedback() -> OmegaZeta       // (32.0, 1.0)

pub fn step_period_for(omega: f32) -> f32 // 6.2831853 / max(omega, 1.0) = 2*pi / omega
```

- `tok_apply`：`reduced` → `{omega: 0.0, zeta: 1.0}`（立即到位，`is_instant` true）；否则 `omega' = omega * motion_k(speed)`，`calm` 强制 `zeta = 1.0`，其余保留原 ζ。
- 与 `physics.speed_scale` 区别：physics 的 fast/normal/slow 缩**周期**（0.80/1.0/1.25）；token 的 k 直接乘 **ω**（1.4/1.0/0.72）。同一属性只选一套驱动，不叠加。
- **给本模块 `spring_new`**：`period_s = 1.0 / tok.omega`（本模块约定 ω = 1/period）。
- **给 `physics.step_zeta`**：`period_s = step_period_for(tok.omega)`（physics 约定 ω = 2π/period_s；`step_period_for(15) = 0.418879`）。instant 时直接贴目标，不调 physics。

#### D.2 时长与 `wave_delay_ms`

```blood
pub fn dur_content_in_ms(speed: i32, reduced: bool) -> i32            // round(150/k); reduced->0
pub fn dur_content_out_ms(speed: i32, reduced: bool) -> i32           // round(80/k); reduced->0
pub fn dur_popover_ms(speed: i32, reduced: bool) -> i32               // round(140/k); reduced->0
pub fn dur_bloom_ms(speed: i32, reduced: bool) -> i32                 // round(420/k); reduced->0
pub fn dur_hop_ms(speed: i32, calm: bool, reduced: bool) -> i32       // round(520/k); calm || reduced ->0
pub fn dur_flight_ms(speed: i32, calm: bool, reduced: bool) -> i32    // round(560/k); calm || reduced ->0
pub fn wave_delay_ms(far_dip: f32, speed: i32, reduced: bool) -> i32  // round(clamp(far_dip/8,0,120)/k); reduced->0; far<0->0
```

数值（ms）：快(0)/标准(1)/慢(2) 分别为 content_in 107/150/208、content_out 57/80/111、popover 100/140/194、bloom 300/420/583、hop 371/520/722、flight 400/560/778；hop/flight 在 Calm 或 reduced 下为 0；`wave_delay_ms` 在 far≥960 时为 86/120/167（先按 120 ms 封顶再 /k），全为四舍五入取整。

#### D.3 `bloom` / `hop` 精确曲线

```blood
pub fn bloom_reach(w: f32, h: f32, x: f32, y: f32) -> f32   // hypot(max(x,w-x), max(y,h-y)) * 1.35
pub fn bloom_opacity(t: f32) -> f32                         // 线性关键帧 (0,0.7)(0.15,1.0)(0.4,0.75)(1.0,0.0)
pub fn bloom_scale(t: f32) -> f32                           // 0.12 -> 1.0（bezier(0.16,1.0,0.3,1.0)，端点精确）

pub fn hop_y(t: f32, up: f32) -> f32                        // 向上为正高度；段 [0,0.08] 0；[0.08,0.36] rise 0->up；
                                                            // [0.36,0.64] fall up->0；[0.64,0.80] rise 0->0.16up；
                                                            // [0.80,1] fall 0.16up->0
pub fn hop_sx(t: f32) -> f32                                // 关键帧 t=[0,0.08,0.24,0.60,0.70,1] -> [1,1.08,0.95,0.98,1.10,1]
pub fn hop_sy(t: f32) -> f32                                // 关键帧同上 -> [1,0.88,1.07,1.02,0.88,1]
```

- 内部 `priv fn bezier_y(p1x,p1y,p2x,p2y,t)`：CSS cubic-bezier，24 步二分解 `x(u)=t` 再取 `y(u)`；`bezier_y(1/3,1/3,2/3,2/3,t) ≈ t`。
- rise = `(0.2, 0.75, 0.45, 1.0)`；fall = `(0.55, 0.0, 0.8, 0.25)`；hop 段缓动：`[0,0.08]`（恒 0）、`[0.08,0.36]` rise、`[0.36,0.64]` fall、`[0.64,0.80]` rise、`[0.80,1]` fall；scale 段缓动：fall, rise, fall, rise, rise。
- `bloom` 与既有 `PressGlow` 配合：`life = dur_bloom_ms/k / 1000`，`u = press_glow_progress(g)`，半径 = `bloom_reach(...) * bloom_scale(u)`，透明度 = `bloom_opacity(u)`（reduced 时跳过或 life=0）。
- `hop`：`u = age_ms / dur_hop_ms(...)`，屏幕 y 偏移 `-hop_y(u, up)`，图标缩放 `hop_sx(u)` / `hop_sy(u)`；`dur_hop_ms == 0` 跳过。

#### D.4 验证

- `blood check` ok；`blood test -k motion` **29/29**（14 旧 + 13 新 + 2 既有 physics）；`blood test` 全量 **389/389**（基线 345 + 31 + 13 新增）。
- `blood lint`：新增代码除 `unwired_export`（未接线）外仅有 `bool_param_flag` advice（`tok_apply` / `tok_scaled` / `dur_hop_ms` / `dur_flight_ms` 的 `calm`/`reduced` 布尔参数为契约指定签名），无 warning。

