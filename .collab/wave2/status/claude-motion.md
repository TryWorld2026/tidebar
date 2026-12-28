# status — motion + pill (Claude Code, worktree `motion-pill`)

- Branch: `TryWorld2026/motion-pill`（基线 `main@37268a0`）
- Owned files (new): `src/motion.blood`, `src/pill.blood`（测试同文件）
- Shared writes: 本 status、`CONTRACT-MOTION.md` 末尾「最终 API 契约」
- Status: 实现 + 单测 + 独立审查 + 修复完成并已提交（commit `2627ce5`）。

## 进度

- 2026-12-28 开工：读完 BOARD / CONTRACT-MOTION / SMOOTH-PARITY / PRD-STATUS(C-01,C-02) / PRD C-01 / ENGINEERING-NOTES §2 / Smooth `motion/lib.rs` + `compose/play.rs` + DESIGN「Movement」；基线 `blood check` ok、`blood test` 345/345。
- 2026-12-28 完成 `src/motion.blood`（14 tests）：解析解弹簧（三阻尼支 + 近临界缝）、retarget、settle/overshoot、reduced、五参数 Growth、Carrier、图标两层、PressGlow。
- 2026-12-28 完成 `src/pill.blood`（17 tests）：事件队列/优先级/去重/DND/轮播/到期/hover 暂停与空闲展开/dismiss/几何插值/状态位/click 意图/长字符串生命周期。
- 2026-12-28 验证：`blood check` ok；`blood test -k motion` 16/16（14 新增 + 2 既有 physics 含 "motion"）；`blood test -k pill` 24/24（17 新增 + 7 既有 layout/panel_shot/panel_timer 含 "pill"）；`blood test` **376/376**（345 + 31 新增）；`blood lint` 本两文件除 `unwired_export`（未接线，非门禁）外 0 警告。
- 2026-12-28 独立审查（子代理）5 项发现全部处理并补测：① `growth_lerp`/`pill_geom` t=0/1 短路返回端点（修 1-ULP 误差，补 30.3/94.6 等非二进制精确值测试）；② `spring_settle` 先按原始 eps 判「已 settle → 0」，仅正时间根乘 0.998（补已 settle 残差/负方向/非零初速度测试）；③ `ZETA_EPS` 1e-3→1e-4 并补 ζ=0.999/1.001/临界带内 RK4 对照（实测 f32 误差 <2.3e-5，幅度 300 时从 ~0.135 DIP 降到 ~0.007 DIP）；④ `start_next` catch `NotFound` 改 `return false`；⑤ 补临界/过阻尼 RK4、pill 长字符串队列生命周期测试。

## 关键设计决定 / 假设（写入契约末尾）

### motion
- `omega = 1 / period_s`（Smooth 实测），`period_s` 下限 `MIN_PERIOD_S = 0.02` → `omega <= 50`。
- `Spring { x, v, target, omega, zeta }` 是 **age=0 的快照**；`spring_sample/velocity(s, age_s)` 的 age 由调用方累加。`spring_new` 由静止释放；`spring_at` 显式初速度。
- `spring_retarget(s, age_s, target)`：目标不同 → 取 age 处 x/v 重定基（age 归 0）；目标相同 → 原样返回 `s`（调用方保留原 age，不重启、不重置相位）。**接入范式**：`if tgt != spring_target(sp) { sp = spring_retarget(sp, age, tgt); age = 0 }`。
- `spring_overshoot(s)` 仅依赖 ζ（同 Smooth）：ζ>=1 → 0，否则 `exp(-πζ/√(1-ζ²))`。
- `spring_settle(s, age_s, eps_pos, eps_vel)` 返回**从 age_s 起还需多少秒**（`age_s=0` 即总 settle 时间）：欠阻尼用振幅/速度包络闭式；临界/过阻尼包络求根；先用**原始 eps** 判「已 settle → 0」（从 launch 起全程在容差内也为 0），仅对正时间根乘 0.998 安全系数；ζ<=0 返回 `1e9`（实际永不 settle）；eps 下限 `1e-6`。
- 数值对比测试：ζ=0.62、period=0.5s（ω=2）、0..2s 与 **RK4 h=1/240** 位置误差 <1e-3（实测 ~3e-11）；Smooth 尺度 period=1/15、ζ=0.78 + 临界 ζ=1.0 + 过阻尼 ζ=1.6 均 <1e-3；近临界缝 ζ=0.999/1.001/临界带内对照 RK4 <1e-3（`ZETA_EPS=1e-4`，f32 最大 ~2.3e-5）；另加半隐式 Euler `h=1/1920`（子步 ≤1/240）误差 <1e-3（实测 ~4e-4）。注：Euler 在 h=1/240 时误差 ~3.2e-3，因为 ω=2 的步长太粗，所以用更细子步/RK4。
- reduced：`reduced(zeta)=1.0`、`reduced_period(p)=max(MIN_PERIOD, p*0.6)`、`spring_feel(..., reduced_motion)`（与 `physics.feel_zeta/feel_period(reduced)` 语义一致）。
- `growth_lerp`：五参数同 t 线性外推；x/y 不夹取（允许过冲外推），w/h/r 下限 0；`t == 0.0 / 1.0` 短路返回端点（任意 f32 精确相等）；`growth_put(a,b)=b`。
- `carrier_for(dist, max_dist, base_delay_s)`：`u=clamp(dist/max_dist,0,1)`（dist<=0→0；max_dist<=0 且 dist>0→1）；`delay=base*u`；`zeta_scale=0.75+0.25u`；`start_scale=0.86+0.14u`。
- 图标：`icon_outer_scale=1+max_grow*clamp(influence)`；`icon_inner_press=1-0.12*ease_out(down)`；`icon_open_hop(age)`：0.52s 内主抛物线（9 DIP）+ 0.22 幅度小回弹，两端为 0。
- PressGlow **age 驱动**（契约允许）：`press_glow_new(x,y)`（默认 0.42s）/ `press_glow_new_life(x,y,life)` + `press_glow_advance(g,dt)`；progress 线性 0..1；alpha 0→1（前 15%）→线性淡出 0；life<=0 立即 done；负 dt 忽略。

### pill
- 事件类型用 i32 常量 `KIND_IDLE=0, KIND_MUSIC=1, KIND_VOLUME=2, KIND_TIMER=3, KIND_CLIPBOARD=4, KIND_CODE=5, KIND_NOTIFICATION=6`（便于 host/FFI/比较，与 timer/media 常量风格一致）。
- 优先级（数值越大越优先）：`Code 6 > Timer 5 > Volume 4 > Music 3 > Clipboard 2 > Notification 1`（Idle/未知 0）。
- **非抢占**队列（契约建议方案）：当前事件播完/被 dismiss 后，才从队列取优先级最高者；同级按到达顺序（严格 `>` 扫描）；同 `kind+text` 与当前或队列重复 → `PUSH_IGNORED`。无效 kind → `PUSH_DROPPED`；DND 时 `Notification` 在入队入口丢弃（`PUSH_DROPPED`），Code/Timer/其它仍可入队；DND 只做准入控制，不清空已排队事件。
- `pill_push` 返回：`PUSH_IGNORED=0`（重复）、`PUSH_STARTED=1`（立即成为当前）、`PUSH_QUEUED=2`（排队）、`PUSH_DROPPED=3`（无效 kind / DND 通知）。
- `pill_tick(dt_ms)`：`dt<=0` 原样返回 `0`；每 tick 最多发生一次当前事件切换，过期不把剩余 dt 转嫁给下一个事件；`show_ms<=0` 用 `DEFAULT_SHOW_MS=3000`。返回位：`CHG_CONTENT=1`（当前内容变：切下一个或回到 Idle）、`CHG_COLLAPSE=2`（最后一个事件到期且无待播，进入 Idle/收起）、`CHG_GEOM=4`（expand_t 变化）。注：hover 离开后的收起只报 `CHG_GEOM`；`pill_dismiss` 本身返回新当前 kind，不返回位。
- 展开：`EXPAND_MS=180` 线性 progress `expand_t`；`pill_expanded = (当前非 Idle) || hover`（PRD：悬停展开详情；空闲且 hover 也会展开 idle 详情卡）。`pill_geom` 线性插值 base↔card，`t<=0`/`t>=1` 短路返回端点（任意 f32 精确相等）；`pill_expand(p)` 暴露进度；收起后 `pill_expand==0` 且 geom 精确回 base。
- hover：暂停倒计时（`left_ms` 不变）；空闲时 hover 使展开目标=1（详情卡），离开后收回。
- `pill_dismiss`：当前 Idle → 返回 `KIND_IDLE`；否则结束当前、按优先级取下一个（返回新 kind；无则 `KIND_IDLE`，下次 tick 开始收起）。
- `pill_click_intent` 恒返回 `CLICK_OPEN_HOME=1`（PRD：点击展开 Home 面板；0 保留给「无动作」，未定义常量）。
- 额外 accessors：`pill_text` / `pill_sub`（clone 返回）、`pill_remaining_ms`、`pill_show_ms`（当前有效总时长，进度环用）、`pill_expand`；`event_new(kind, move text, move sub, show_ms)`。
- 队列无上限（未做容量裁剪，保持最小实现；host 可按需限流）。

## 假设 / 待协调者裁决

- `pill_expanded` 在空闲+hover 时为 true（PRD "悬停胶囊展开详情"）；如集成希望 hover 仅暂停倒计时，可改为仅 `cur != Idle`（一行）。
- `CHG_COLLAPSE` 定义在「最后事件结束 → Idle」的 tick；若 host 更希望它在几何完全收回到 0 时触发，也可调整（测试会同步）。
- DND 只拦准入、不清队列（契约文字 "不入队直接丢弃"）；如需开启 DND 时清除已排队通知，可在 `pill_set_dnd` 加一行过滤。
- motion 的 `spring_retarget` 同目标原样返回（不重置相位），host 需按契约范式仅在目标变化时重置 age。

## 最终 API 契约

见 `E:/CodingXM/Tidebar/.collab/wave2/CONTRACT-MOTION.md` 末尾「最终 API 契约」。
