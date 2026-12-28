# status — motion tokens + bloom/hop 曲线（commit `2bb03c4`，位于 `2627ce5` 之上）

> 追加于 `src/motion.blood`（namespace `tidebar.motion`；只追加新 pub 常量/函数与测试，未改已有函数签名/语义）。
> 署名保留：`// Motion ideas ported from Smooth (MIT/Apache-2.0, fursonek/smooth)`。
> 参考：`E:/CodingXM/Tidebar/docs/QUALITY-TOKENS.md` §2/§3、Smooth `motion/src/lib.rs`、`compose/src/play.rs`、`compose/src/glass.rs`。

## 精确签名表（integrator 直接引用）

### 1. 速度/手感映射 + token

```blood
@derive(Copy) pub struct OmegaZeta { omega: f32, zeta: f32 }

pub fn motion_k(speed: i32) -> f32                 // speed 0=快 1.4; 1=标准 1.0; 2=慢 0.72; 其它 1.0
pub fn tok_apply(omega: f32, zeta: f32, speed: i32, calm: bool, reduced: bool) -> OmegaZeta
pub fn is_instant(tok: OmegaZeta) -> bool          // tok.omega <= 0
pub fn tok_scaled(base: OmegaZeta, speed: i32, calm: bool, reduced: bool) -> OmegaZeta

pub fn tok_panel() -> OmegaZeta                    // (15.0, 0.78)
pub fn tok_retreat() -> OmegaZeta                  // (19.0, 1.0)
pub fn tok_follow() -> OmegaZeta                   // (22.0, 0.82)
pub fn tok_emerge(near: f32) -> OmegaZeta          // n=clamp(near,0,1) -> (23+4n, 0.78-0.24n)
pub fn tok_sink() -> OmegaZeta                     // (24.0, 1.0)
pub fn tok_bounce() -> OmegaZeta                   // (25.0, 0.42)
pub fn tok_swing() -> OmegaZeta                    // (13.0, 0.5)
pub fn tok_feedback() -> OmegaZeta                 // (32.0, 1.0)

pub fn step_period_for(omega: f32) -> f32          // 6.2831853 / max(omega, 1.0) = 2π/ω
```

语义：
- `tok_apply`：`reduced` → `{omega: 0.0, zeta: 1.0}`（立即到位，`is_instant` true）；否则 `omega' = omega * motion_k(speed)`，`calm` 强制 `zeta = 1.0`，其它保留原 ζ。
- `tok_scaled(base, ...)` = `tok_apply(base.omega, base.zeta, ...)`；例如 `tok_scaled(tok_panel(), speed, calm, reduced)`。
- 与 `tidebar.physics.speed_scale` 的区别：physics 的 fast/normal/slow 是**周期** 0.80/1.0/1.25；motion token 的 k 直接乘 **ω**（1.4/1.0/0.72，对应周期 ÷1.4/×1/÷0.72）；不要两处叠加（宿主二选一驱动同一属性）。
- **给本模块 `spring_new`**：`period_s = 1.0 / tok.omega`（因为 `spring_new` 的 `omega_for_period` 用 ω=1/period）。
- **给 `physics.step_zeta`**：`period_s = step_period_for(tok.omega)`（physics 用 ω=2π/period_s）；instant 时不要调 physics，直接贴目标。
- `tok_emerge`: `near=0` → (23, 0.78)；`near=1` → (27, 0.54)；越界夹取。

### 2. 时长与错峰延迟

```blood
pub fn dur_content_in_ms(speed: i32, reduced: bool) -> i32             // round(150/k)，reduced 0
pub fn dur_content_out_ms(speed: i32, reduced: bool) -> i32            // round(80/k)，reduced 0
pub fn dur_popover_ms(speed: i32, reduced: bool) -> i32                // round(140/k)，reduced 0
pub fn dur_bloom_ms(speed: i32, reduced: bool) -> i32                  // round(420/k)，reduced 0
pub fn dur_hop_ms(speed: i32, calm: bool, reduced: bool) -> i32        // round(520/k)；calm 或 reduced → 0
pub fn dur_flight_ms(speed: i32, calm: bool, reduced: bool) -> i32     // round(560/k)；calm 或 reduced → 0
pub fn wave_delay_ms(far_dip: f32, speed: i32, reduced: bool) -> i32   // round(clamp(far_dip/8, 0, 120)/k)；reduced → 0；far<0 → 0
```

数值表（ms）：

| 时长 | 快 (speed=0, k=1.4) | 标准 (1, k=1.0) | 慢 (2, k=0.72) | Calm | reduced |
|---|---|---|---|---|---|
| `dur_content_in_ms` | 107 | 150 | 208 | — | 0 |
| `dur_content_out_ms` | 57 | 80 | 111 | — | 0 |
| `dur_popover_ms` | 100 | 140 | 194 | — | 0 |
| `dur_bloom_ms` | 300 | 420 | 583 | — | 0 |
| `dur_hop_ms` | 371 | 520 | 722 | 0 | 0 |
| `dur_flight_ms` | 400 | 560 | 778 | 0 | 0 |
| `wave_delay_ms(far≥960)` | 86 | 120 | 167 | — | 0 |

- 取整：全部四舍五入到毫秒（`+0.5` 截断）。
- `wave_delay_ms`：`clamp(far/8.0, 0, 120)` 先封顶再 `/k`；Normal 下 8 DIP→1ms、100→13ms、400→50ms、≥960→120ms。

### 3. 曲线（`compose/play.rs` / `glass.rs`）

```blood
pub fn hop_y(t: f32, up: f32) -> f32      // 向上为正的高度（调用方取负做屏幕 y 偏移）
pub fn hop_sx(t: f32) -> f32              // 横向 scale
pub fn hop_sy(t: f32) -> f32              // 纵向 scale
pub fn bloom_reach(w: f32, h: f32, x: f32, y: f32) -> f32   // 到最远角距离 * 1.35
pub fn bloom_opacity(t: f32) -> f32       // 关键帧线性 (0,0.7)(0.15,1.0)(0.4,0.75)(1.0,0.0)
pub fn bloom_scale(t: f32) -> f32         // 0.12 -> 1.0（ease bezier(0.16,1.0,0.3,1.0)）
```

内部 helper（`priv fn`）：`bezier_y(p1x,p1y,p2x,p2y,t)`（CSS cubic-bezier，24 步二分求 x(u)=t 再取 y(u)）；`bezier_y(1/3,1/3,2/3,2/3,t) ≈ t`。

**hop_y**（`t` 归一化 0..1；`up` 为跳高 DIP，如 9–10）：
- 关键帧 `t=[0, 0.08, 0.36, 0.64, 0.80, 1.0]` → `height=[0, 0, up, 0, 0.16·up, 0]`
- 段：`[0,0.08]` 恒 0；`[0.08,0.36]` rise 0→up；`[0.36,0.64]` fall up→0；`[0.64,0.80]` rise 0→0.16·up；`[0.80,1]` fall 0.16·up→0
- rise = `bezier_y(0.2, 0.75, 0.45, 1.0, p)`；fall = `bezier_y(0.55, 0.0, 0.8, 0.25, p)`
- 宿主要屏幕上移则在 y 偏移上减 `hop_y(u, up)`；`dur_hop_ms == 0`（Calm/reduced）跳过。

**hop_sx / hop_sy**（`t` 归一化 0..1；同 rise/fall）：
- 关键帧 `t=[0, 0.08, 0.24, 0.60, 0.70, 1.0]`
- `hop_sx`: `[1, 1.08, 0.95, 0.98, 1.10, 1]`；`hop_sy`: `[1, 0.88, 1.07, 1.02, 0.88, 1]`
- 段缓动：`[0,0.08]` fall、`[0.08,0.24]` rise、`[0.24,0.60]` fall、`[0.60,0.70]` rise、`[0.70,1]` rise（按 play.rs 原样）
- 解读：0.08 起跳压扁（sx 1.08 > 1，sy 0.88 < 1）；0.24 腾空拉长（sy 1.07）；0.60 回正；0.70 落地压扁（sx 1.10，sy 0.88）；1.0 回 1。

**bloom**（与既有 age 驱动 `PressGlow` 配合）：
- `PressGlow` 生命周期 = `dur_bloom_ms(speed, reduced) / 1000.0` 秒（reduced → 0 直接跳过/`press_glow_new_life(x, y, 0.0)`）
- 归一化时间 `u = press_glow_progress(g)`（= age/life，线性 0..1）
- 半径 = `bloom_reach(button_w, button_h, hit_x, hit_y) * bloom_scale(u)`（注意 `bloom_scale` 已含 0.12 起点，不要在外部再乘 0.12；中心固定为点击点，裁剪到按钮圆角矩形）
- 不透明度 = `bloom_opacity(u)`（0.7 → 1.0@15% → 0.75@40% → 0@100%）
- `bloom_reach` 的 `x,y` 是点击点相对按钮左上角 DIP；`reach` 已含 1.35 过冲余量。

## 接入示例

```blood
// 面板/图标弹簧（本模块解析解）
let tok = tidebar.motion.tok_scaled(tidebar.motion.tok_panel(), speed, calm, reduced)
if tidebar.motion.is_instant(tok) {
    // 直接贴目标
} else {
    let sp = tidebar.motion.spring_new(x, target, 1.0 / tok.omega, tok.zeta)
    let x = tidebar.motion.spring_sample(sp, age)
}

// 或喂 tidebar.physics.step_zeta
let per = tidebar.motion.step_period_for(tok.omega)   // 2π/ω
s = tidebar.physics.step_zeta(s, target, dt_s, per, tok.zeta)

// hop（0.52s/k）
let dur = tidebar.motion.dur_hop_ms(speed, calm, reduced)
if dur > 0 {
    let u = age_ms.to_f32() / dur.to_f32()
    let dy = 0.0 - tidebar.motion.hop_y(u, 9.0)       // 屏幕 y 偏移
    let sx = tidebar.motion.hop_sx(u)
    let sy = tidebar.motion.hop_sy(u)
}

// bloom（0.42s/k）
let u = tidebar.motion.press_glow_progress(glow)
let r = tidebar.motion.bloom_reach(w, h, gx, gy) * tidebar.motion.bloom_scale(u)
let a = tidebar.motion.bloom_opacity(u)
```

## 验证（2026-12-29）

- `blood check` ok。
- `blood test -k motion`：**29/29**（14 旧 + 13 新 + 2 既有 physics 测试名含 "motion"）。
- `blood test` 全量：**389/389**（基线 345 + motion/pill 31 + 本次追加 13）。
- `blood lint`：本文件除 `unwired_export`（未接线，非门禁）外仅有 4 条 `bool_param_flag` **advice**（`tok_apply` / `tok_scaled` / `dur_hop_ms` / `dur_flight_ms` 的 `calm`/`reduced` 布尔参数，任务契约指定签名），无 warning（测试/内部 helper 均为 `priv fn`）。
- 注：追加期间同机多 worker 并发 `blood build/test` 抢 Blood 全局编译锁，`-k motion` 首次运行曾等待超时；锁释放后 native 复跑 29/29、全量 389/389 全绿（VM engine 亦 29/29）。
