# 质感基准 Token（代码级提取自 Smooth 源码与 blood-bar 行为规格）

> 来源（只取许可允许的部分，标注准确）：
> - **Smooth `shapes` / `motion` / `compose`**：MIT OR Apache-2.0（`E:/tmp/smooth-repo/crates/{shapes,color.rs; motion,lib.rs; compose,glass.rs; compose,play.rs}`），其常量/公式/算法可移植，本文与代码保留署名（另见 `THIRD-PARTY-NOTICES.md`）。
> - **Smooth `shell` / `platform` / `core`**（GPL-3.0-only）：只读行为规格，不复制代码。
> - **blood-bar**（`E:/tmp/bb-ref`，GPL-3.0-only，Blood 0.0.25 实现）：只取行为与交互规格（如液体拉伸回滴、双击心跳、静置凝暗、岛为通知分开让位、菜单行/页选择器交互），绝不复制代码。

## 1. Palette Token（Smooth `shapes/src/color.rs` `Palette::new`）

### 暗色（dark）
| Token | 值 | 用途 | Tidebar 错误用法（需避免） |
|---|---|---|---|
| `text` | `#F6F6F8`（≈`0xFFF6F6F8`） | 主文字 | — |
| `dim` | `white × 0.66`（`0xA8FFFFFF`） | 副标题/次要说明 | — |
| `faint` | `white × 0.42`（`0x6BFFFFFF`） | **仅占位/禁用微标**，**不要拿来画外框描边** | `main.blood` 用 `p.faint` 画 surface 11 外框（42% 白亮框）→ 太亮！ |
| `card` | `white × 0.065`（≈16/255，`with_alpha(p.text, 16)`） | 普通内层卡/列表行底 | 用 `p.tile`（17.3%）当普通行底 → 过白 2.7 倍 |
| `track` | `white × 0.12`（`with_alpha(p.text, 30)`） | 滑条空轨、分段标签轨道、搜索框底 | — |
| `well` | `white × 0.065`（`with_alpha(p.text, 16)`） | 输入框/选择器底 | — |
| `raised` | `white × 0.17`（≈`p.tile`） | 选中标签滑块、hover 抬升层、激活药丸 | — |
| `glow` | `white × 0.065`（`with_alpha(p.text, 16)`） | 指针下方柔光 | — |
| `line` | `white × 0.09`（`with_alpha(p.text, 23)`） | 极淡分隔线（若需描边，最多用这个，且仅 1px 淡线） | — |
| `rim` | 顶部 `white × 0.16`，底部 `white × 0.048`（`0.16 × 0.3`），线宽 1.0，内缩 0.5（`r - 0.5`） | 玻璃外缘镜面高光（垂直渐变） | 实色 `p.faint` 均匀描边 |
| `glass tint` | 顶 `HSL(h_accent, 0.16, 0.075)` α=strength，底 `HSL(h, 0.20, 0.055)` α=min(0.97, strength+0.08) | 玻璃底 tint 渐变（低饱和深烟色） | — |
| `good / warn / bad` | `#4ADE80` / `#FBBF24` / `#F87171` | 状态色 | — |

### 浅色（light）
- `text = #16161A`、`dim = black × 0.62`、`faint = black × 0.44`；
- **`card = white × 0.46`**（浅色内卡是亮白！不是叠灰！≈`0x75FFFFFF`）、**`track = black × 0.08`（`with_alpha(p.text, 20)`）**、`well = black × 0.055`、`raised = white × 0.88`、`glow = black × 0.045`、`line = black × 0.08`、`rim = white × 0.7`（底 `×0.3`）；
- `accent` 在浅底下要混黑加深到对白对比度 ≥ 4.5（`0.06` 步进最多 8–12 次）。
- **判断规则（写进各面板小助手 `card_bg(p)` / `track_bg(p)`）**：优先用 `if p.dark { with_alpha(p.text, 16) } else { ... white 46% }` ——Blood 里可用 `p.tile` 近似 `card` 的 light 版本（`p.tile` light 在现有 palette 为 `0x66FFFFFF`≈40%），用 `with_alpha(p.text, 20)` 作 light 的 `track`/`well`。

### 玻璃 backdrop / 阴影（Smooth `compose/src/glass.rs`）
- backdrop 饱和度：暗色 `1.55`、浅色 `1.35`（把实时模糊的颜色“提回来”一点，不发灰）。
- 九宫格阴影 SDF（reach = 34 DIP × scale，corner = 22 DIP × scale，inset = reach + corner）：
  `soft = (1 - clamp(d/reach + 0.12, 0, 1))^3 × 0.62` + `tight = (1 - clamp(d/(reach*0.22), 0, 1))^2 × 0.30`，阴影 offset 向下 `round(reach*0.18)`，尺寸外扩 `2*reach`。
- 同窗口叠层菜单（`Glass::over`）：需在 backdrop 与 tint 之间加第二层 backdrop blur（blurradius `reach*0.6`），否则下层文字透出。

## 2. 运动 Token（Smooth `motion/src/lib.rs`，`ω` 为角频率 rad/s）

> **关键换算（代码级）**：Windows 合成器 `SetPeriod` 的 period = `1/ω`；Tidebar `physics.blood` 的 `step_zeta(s, target, dt, period_s, zeta)` 里 `omega_for(period_s) = 2π / period_s`，所以若用 `physics.step_zeta` 复现 Smooth 的 `ω`，必须传 **`period_s = 2π / ω`**（不能传 `1/ω`，否则频率快 `2π` 倍、周期变成 ~0.067s 抖一下！）。

### 速度 / 手感 / 减少动画映射
- 速度倍率 `k`（作用在 `ω` 上：`ω' = ω·k`；作用在时长上：`t' = t / k`）：Relaxed=0.72，Normal=1.0，Snappy=1.4。Tidebar 现有 `speed`（0 快 / 1 标准 / 2 慢）映射：`speed==0 → k≈1.4`、`speed==1 → 1.0`、`speed==2 → 0.72`（与现有 `speed_scale` 协调，不双重叠加）。
- `Style::Calm`：所有弹簧 `ζ = 1.0`（不过冲）；`hop`、`flight` 时长为 0。
- `reduced`（`--no-anim` 或系统关动画）：全部弹簧为 instant（直达目标），时长为 0。

### 弹簧清单 `(ω, ζ)`
| Token | `(ω, ζ)` | 用途 |
|---|---|---|
| `panel` | `(15.0, 0.78)` | 胶囊长成面板 / 岛打开（过冲 ≈2.0%） |
| `retreat` | `(19.0, 1.0)` | 收回（绝不过冲，收回反弹会被看作 bug） |
| `follow` | `(22.0, 0.82)` | 选中环滑动（Frame gliding）、拖动归位、图标放大 |
| `emerge(near)` | `(23.0 + 4.0·near, 0.78 − 0.24·near)`，`near∈[0,1]` | 越过屏幕边缘入场；越靠近指针摆幅越大（离指针 1 → ω27/ζ0.54） |
| `wave_delay_ms(far)` | `(far / 8.0).clamp(0, 120)` ms | 从指针向外扩散出场的延迟（`far` 为到指针距离 DIP） |
| `sink` | `(24.0, 1.0)` | 退回屏幕边缘（无过冲） |
| `bounce` | `(25.0, 0.42)` | 小物件松手/出现弹跳 |
| `swing` | `(13.0, 0.5)` | 挂在指针上的拖拽物摆动 |
| `feedback` | `(32.0, 1.0)` | 应用自绘的 hover/按压反馈 |

### 时长（Normal 下 ms，除以 k）
`content_in = 150`、`content_out = 80`、`popover = 140`、`hop = 520`（Calm 0）、`bloom = 420`、`flight = 560`（Calm 0）。

## 3. 运动曲线（Smooth `compose/src/play.rs` 与 `glass.rs`）

### 图标 `hop`（520ms 三段起落，中心点为脚底）
- `t` 关键帧位置：`[0.00, 0.08, 0.36, 0.64, 0.80, 1.00]`；
- `Offset.Y`（相对值，`up` 为正高度，向上为负偏移）：`[0, 0, -up, 0, -0.16·up, 0]`，段落缓动分别为起始→fall `(0.55,0,0.8,0.25)` / rise `(0.2,0.75,0.45,1)`（第 0 段 0→0.08 为静止段，第 1 段 0.08→0.36 rise，第 2 段 0.36→0.64 fall，第 3 段 0.64→0.80 rise 小跳，第 4 段 0.80→1 fall）；
- `Scale.X`：`[1, 1.08, 0.95, 0.98, 1.10, 1]`；`Scale.Y`：`[1, 0.88, 1.07, 1.02, 0.88, 1]`（起跳压扁、腾空拉长、落地再压扁）；
- `dip`（消失/取消）：给弹簧初速度 `v0 = down · ω · 1.7` 回到 0。

### 按压光 `bloom`（点击处扩散圆形光，420ms，随后丢弃）
- 半径可达最远距离：`reach = hypot(max(x, w-x), max(y, h-y)) × 1.35`（`x,y` 为点击点相对圆角矩形左上角，需裁剪在圆角矩形内）；
- 径向渐变（从点击点外扩）颜色 stop alpha 倍率：`(0.0 → 1.0), (0.35 → 0.62), (0.7 → 0.18), (1.0 → 0.0)`；
- 缩放：`0.12 → 1.0`（ease `(0.16, 1.0, 0.3, 1.0)`，glass.rs 的 `ease` 统一曲线 = **快起慢落**）；
- 不透明度关键帧：`[(0.0, 0.7), (0.15, 1.0), (0.4, 0.75), (1.0, 0.0)]`（线性插值 keyframe 即可）。

### 其它 Glass 交互
- 玻璃按下 `press`：整体 scale `0.955`（松手回 `1.0`，走 spring）；
- `lift(dy)`：Offset.Y 平移 `-dy`；
- `pop_in(from)`：从离属主最近点 `zoom 0.93→1` + `fade 0→1`（popover 140ms，ease `(0.16,1,0.3,1)`）；
- `pop_out`：`fade →0` + `zoom →0.96`；
- `Animated::go`：同目标时不重启；instant 条件 `|x-target|<1e-4 && |v|<1e-3`；包络 `settle(0.0005)` 判 settled。

## 4. blood-bar 行为规格（只取交互行为，GPL 不抄代码）

从 `looks.blood` / `FEATURES.md` / `fluid.blood` / `parts.blood` 的行为归纳（Blood 自研重写）：
1. **运动模式三档**：`lively`（有活力）/ `quick`（快）/ `calm`（平静无溅射）；速度档 slow `0.75×` / normal `1.0×` / fast `1.35×`；`calm` 下按住缩放 `hold=0.45` 不弹、开启 Windows 关动画时所有弹簧立即到位（`lo_stand`：拉伸/心跳/液膜等全部归零，面板立即出现）。
2. **液态核心行为**（blood-bar 特色，Smooth 没有）：
   - 指针按住岛向外拉：拉出“脖颈”拉伸丝，拉到阈值断裂并滴落回弹，留下湿痕薄膜再收回；松手回滴带一次阻尼回摆；
   - 点击传递为**双心跳**（沿 bar 传递两次脉冲衰减，不是普通圆波一次扩散）；
   - 静置“凝暗”（clot 慢速渐暗，指针接近再亮起）；
   - **通知/消息到来时，相邻岛向两侧分开让出空隙（parting 弹簧），血液填充空隙；右键消息可单独静音该应用**。
   - 这些属于可选项（默认不开启，放在 Blood 预设或菜单开关里），不要破坏现有液体玻璃默认交互与 m0 门禁。
3. **面板交互范式**：列表行分节标题（Kept / Recent 或分区小标题）、选择行右侧有 `×` 移除与 pin（pin 图标淡化，选中 hover 出现）、每行左 34–40pt 图标座、底部键帽条、设置页选择行（`pick`：一行多个选项按钮，选中项高亮，行右小注记 note）。
