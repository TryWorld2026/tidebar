这是你（motion+pill 原 worker）的后续小任务：把代码级提取出的 **Smooth motion tokens 与 `bloom`/`hop` 曲线**补充进你已有的 `src/motion.blood`（只追加新 pub 函数/常量与测试，不改已有函数签名与语义）。

## 工作位置
- 沿用你的旧工作树：`C:/Users/18225/orca/workspaces/Tidebar/motion-pill`（分支 `TryWorld2026/motion-pill`，基线 commit `2627ce5` 之上新增一个独立 commit，不要 amend/rebase）。先确认 `git status` 干净（把之前未提交的多余改动 `git checkout --` 还原；只保留已提交的 `src/motion.blood` 与 `src/pill.blood`）。
- **只允许修改** `src/motion.blood`。不改 `pill.blood`、不改 `main.blood`、不跑 GUI、不 `taskkill`、不 `blood build`。
- 参考文档：`E:/CodingXM/Tidebar/docs/QUALITY-TOKENS.md`（协调者刚整理，含全部精确数值与来源）与 Smooth MIT 源码 `E:/tmp/smooth-repo/crates/motion/src/lib.rs`、`E:/tmp/smooth-repo/crates/compose/src/play.rs`（保留文件头已有 `// Motion ideas ported from Smooth (MIT/Apache-2.0, fursonek/smooth)` 署名）。

## 要追加的内容（`namespace tidebar.motion` 内）
1. **速度/手感映射 + token `(ω, ζ)`**：
   - `pub struct OmegaZeta { omega: f32, zeta: f32 }`（`@derive(Copy)`）。
   - 速度系数 `pub fn motion_k(speed: i32) -> f32`（对齐 Tidebar F-04：`speed==0` 快 → `1.4`、`speed==1` 标准 → `1.0`、`speed==2` 慢 → `0.72`，其它夹到 0.72..1.4 默认 1.0；写注释说明与 `physics.speed_scale` 区别：这里直接缩放 ω）。
   - `pub fn tok_apply(omega: f32, zeta: f32, speed: i32, calm: bool, reduced: bool) -> OmegaZeta`（`reduced` 时返回 `{omega: 0.0, zeta: 1.0}` 表示立即到位——同时在契约写 `is_instant(tok) -> bool`（`omega <= 0`）让宿主直接 `Spring{pos:target}`；否则 `ω·k`，`calm` 强制 `zeta=1.0`）。
   - 各 token 基础值（Normal 下、calm=false 时）：`tok_panel()` `(15.0, 0.78)`、`tok_retreat()` `(19.0, 1.0)`、`tok_follow()` `(22.0, 0.82)`、`tok_emerge(near: f32)` `(23.0 + 4.0*clamp(near,0,1), 0.78 - 0.24*clamp(near,0,1))`、`tok_sink()` `(24.0, 1.0)`、`tok_bounce()` `(25.0, 0.42)`、`tok_swing()` `(13.0, 0.5)`、`tok_feedback()` `(32.0, 1.0)`（可先给无参/带参基础函数返回 OmegaZeta，再加 `tok_scaled(base, speed, calm, reduced)` 应用 k/calm/reduced）。
   - **step_zeta 桥接换算**：`pub fn step_period_for(omega: f32) -> f32` 返回 `6.2831853 / max(omega, 1.0)`（因为 Tidebar `physics.step_zeta` 的 period_s 对应振荡周期 `2π/ω`，而 Smooth 的 `1/ω` 是 Windows 合成器约定）。加单测证明：把 `tok_panel()` 用 `step_period_for(tok.omega)` 喂给 `tidebar.physics.step_zeta`（模块内可调用 `tidebar.physics`，或只测周期换算值 = `2π/15 ≈ 0.418879s`，**不要**调 `physics` 以免新耦合，纯断言 `step_period_for(15) ≈ 0.41888`）积分到 0.4s 与解析解接近——纯测换算值即可。
2. **时长常量与 `wave_delay_ms`**：
   - `pub fn dur_content_in_ms(speed: i32, reduced: bool) -> i32`（`reduced`→0，否则 `(150/k)` 四舍五入；同样 `dur_content_out_ms`(80)、`dur_popover_ms`(140)、`dur_bloom_ms`(420)、`dur_hop_ms(speed, calm, reduced)`（Calm 或 reduced → 0，否则 `520/k`）、`dur_flight_ms(...)`（Calm/reduced → 0，否则 `560/k`））。
   - `pub fn wave_delay_ms(far_dip: f32, speed: i32, reduced: bool) -> i32`：`reduced`→0，否则 `clamp(far_dip / 8.0, 0, 120)` 再除以 `k` 取整（far<0 夹 0）。
3. **PressGlow `bloom` 精确曲线（追加纯函数，不改旧 `press_glow_*` 签名）**：
   - `pub fn bloom_reach(w: f32, h: f32, x: f32, y: f32) -> f32`：`dx = max(x, w - x)`，`dy = max(y, h - y)`，`hypot(dx, dy) * 1.35`（用已有的 `sqrtf` 或自写牛顿迭代，返回非负）。
   - `pub fn bloom_opacity(t: f32) -> f32`：关键帧线性插值 `[(0,0.7),(0.15,1.0),(0.4,0.75),(1.0,0.0)]`（t 夹到 0..1；t<=0→0.7、t>=1→0）。
   - `pub fn bloom_scale(t: f32) -> f32`：`0.12 + 0.88 * ease_out_fast(1, t)` 或对 `t01` 先过 `bezier_y(0.16, 1.0, 0.3, 1.0, t01)`（用下面的 cubic-bezie 求解器）再映射 `0.12 → 1.0`。
4. **三段跳 `hop` 精确关键帧曲线**：
   - 写一个纯 `fn bezier_y(p1x: f32, p1y: f32, p2x: f32, p2y: f32, t: f32) -> f32`（标准三次贝塞尔 x(t) 二分或牛顿解 10–12 次迭代求参数 u 再代 y(u)，t 夹 0..1）。
   - `pub fn hop_y(t: f32, up: f32) -> f32`：返回向上为正的高度（调用方自己取负做屏幕 y 偏移，注释写清）：关键帧 `t=[0,0.08,0.36,0.64,0.80,1.0]` 对应 `y=[0,0,up,0,0.16*up,0]`；第 0 段 `[0,0.08]` 恒 0；第 1 段 `[0.08,0.36]` 用 ease `(0.2,0.75,0.45,1)` 从 0 到 up；第 2 段 `[0.36,0.64]` 用 `(0.55,0,0.8,0.25)` 从 up 到 0；第 3 段 `[0.64,0.80]` 用 `(0.2,0.75,0.45,1)` 从 0 到 `0.16*up`；第 4 段 `[0.80,1]` 用 `(0.55,0,0.8,0.25)` 从 `0.16*up` 到 0。
   - `pub fn hop_sx(t: f32) -> f32`：`sx` 关键帧 `[1,1.08,0.95,0.98,1.10,1]` 在 `t=[0,0.08,0.24,0.60,0.70,1.0]` 按源码（`play.rs` 中 `Scale.X` 的关键帧 t 为 `0.08, 0.24, 0.60, 0.70, 1.0`（外加隐式起点 0 处为 1），缓动分别为 fall, rise, fall, rise, rise；精确读 `E:/tmp/smooth-repo/crates/compose/src/play.rs` 第 71–73 行照抄数值，分段缓动 rise=`(0.2,0.75,0.45,1)`、fall=`(0.55,0,0.8,0.25)`）。
   - `pub fn hop_sy(t: f32) -> f32`：同上，`Scale.Y` 关键帧 `[(0,1),(0.08,0.88),(0.24,1.07),(0.60,1.02),(0.70,0.88),(1.0,1.0)]`（以 play.rs 原文数值为准）。
5. **测试**：追加 ≥ 12 条 `test "motion token ..."` / `test "motion bloom ..."` / `test "motion hop ..."`：各 token 基础 ω/ζ 精确值与速度缩放、calm ζ=1、reduced instant；`step_period_for` 数值；`wave_delay` 单调与 120ms 封顶/负值归零；bloom reach（角点距离对称性、1.35 倍）、bloom_opacity 端点与峰值、单调段；bloom_scale 起点 ≈0.12 终点=1；hop_y 在 t=0/0.08/1 为 0、t≈0.36 接近峰值 up（±2%）、t≈0.80 有小峰 `0.16*up`（±10%）且小于主峰；hop_sx/sy 端点=1、0.08 处 sx>1 且 sy<1（压扁）、空中 sy 伸长（在 0.12..0.24 间 sy>1.0 或峰值 >1.05）。

## 验证与交付
- 只跑 `blood test -k motion`、`blood check`、全量 `blood test`（禁止 GUI/build/taskkill）。全绿后 commit 仅 `src/motion.blood` 到 `motion-pill` 分支（新 commit 在 2627ce5 之上）。
- 把精确函数签名表写进 `E:/CodingXM/Tidebar/.collab/wave2/status/motion-tokens.md`（供 integrator 接入面板/图标/按压光时直接引用）；更新 `E:/CodingXM/Tidebar/.collab/wave2/CONTRACT-MOTION.md` 末尾追加一小节。
- worker_done 简明回报（新 commit hash、新增测试数、全量 test 数字）。目标 30 分钟内完成。
