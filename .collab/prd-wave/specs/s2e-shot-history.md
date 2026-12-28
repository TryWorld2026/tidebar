你是 Tidebar PRD 冲刺的续作 worker（沿用你当前工作树 `C:/Users/18225/orca/workspaces/Tidebar/s2-clip-session`，先 `git status` 确认干净后 `git merge main` 对齐最新 main）。
**Integration Pass 1 integrator 正在独占 Tidebar GUI —— 禁止运行 `tidebar.exe`、禁止 GUI verify、禁止 `taskkill`、禁止模拟鼠标键盘！** 只跑 `blood check` 与 `blood test -k shot_history`。
只新建一个纯 Blood 文件；绝不 push/merge main。共享契约/status 写主工作树绝对路径 `E:/CodingXM/Tidebar/.collab/prd-wave/...`。Blood：`let` 可重赋值、无 `let mut`、`mut` 参数、无分号、`while`、顶层 `test`；含 `str` 的 struct 不加 `@derive(Copy)`。

# 任务：PRD `E-04` 截图自动收起存历史 + 飞入状态模型（`src/shot_history.blood`）
状态文件：`E:/CodingXM/Tidebar/.collab/prd-wave/status/s2e-shot-history.md`
契约文件：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-SHOT-HISTORY.md`

## 你的文件（只新建这一个纯 Blood 文件；零 extern service；不改 `screenshot.blood`/`main.blood`）
- `src/shot_history.blood`（namespace `tidebar.shot_history`，测试同文件）

## 先读（只读）
1. `docs/PRD.md` 的 `E-04` 行（原文包含：「截图框选/窗口识别/**飞入胶囊**/涂鸦标注/**自动收起存历史**/拖进聊天与文件夹」，M5 门禁有截图相关像素/自动收起要求）；
2. `src/screenshot.blood`（读它的 `History` / `history_new` / `history_push` 等现有历史结构——**`src/screenshot.blood` 已经有 History 模型！** 先读它有什么字段、上限、函数，若它已有基础历史记录，你的模块定位为「最近截图持久化目录索引（跨重启记住已保存 PNG 路径/时间/尺寸/来源方式）+ 自动收起状态机 + 飞入动画目标插值纯模型」，与 `screenshot.History` 互补不重复！写清分工：内存历史 vs 跨重启 PNG 索引历史）。
3. `src/clipboard.blood` 的 JSON 字符串数组/记录持久化写法与 `motion.blood` 的 `growth_lerp`/缓动曲线（飞入缩放插值可参考缓动曲线数学——本模块只写纯数字插值函数，不调用别的模块减少耦合）。

## 交付（≥ 22 条测试）
1. **截图索引条目与持久化 `ShotEntry`**：`{ id: i32, path: str, w: i32, h: i32, saved_min: i32, tag: str }`（`tag` 来源标记：`region` 框选 / `window` 窗口 / `fullscreen` 全屏）；`Hist { items: Vec<ShotEntry>, next_id: i32, max_keep: i32 }`（`max_keep` 默认 60，上限夹 1..500）：
   - `hist_new(max_keep) -> Hist`；
   - `push(mut h, path: str, w: i32, h: i32, min: i32, tag: str) -> i32`：忽略空 `path` 或非法宽高 `<=0` 返回 0；若相同 `path` 已存在则更新其时间/尺寸并移到最前（不重复）；返回分配的 id（自增从 1 起）；超过 `max_keep` 时**从最旧（末尾非置顶项）淘汰**保证列表长度 ≤ `max_keep`；
   - `remove(mut h, id: i32) -> bool`（**只删除索引记录，不删除磁盘 PNG 文件**——安全原则写注释并说明磁盘文件保留在 `Pictures\Tidebar` 由用户管理）；`pin_path` 不需要 pin 字段就不加，保持精简；
   - `recent_paths(h, n: i32) -> Vec<str>`（取最近 n 条路径）；
   - JSON `to_json(h) -> str` / `from_json(s: str) -> Hist`（坏 JSON 回空 Hist；路径含中文/反斜杠/空格/引号转义 round-trip 测试，超出 `max_keep` 截断）。
2. **飞入胶囊动画纯状态机（用于截图保存后缩略图从屏幕指针/选区位置飞入中央胶囊或角标位置）**：
   - `FlyAnim { active: bool, elapsed_ms: i64, dur_ms: i64, from_x: f32, from_y: f32, to_x: f32, to_y: f32, start_w: f32 }`（`@derive(Copy)`）；
   - `fly_start(fx, fy, tx, ty, start_w: f32, reduced: bool) -> FlyAnim`（`reduced=true` 时 `dur_ms=0` 立即结束到位、`active=false`）；
   - `fly_pos(f: FlyAnim, now_ms: i64) -> (f32, f32, f32, i32)` 返回 `(cur_x, cur_y, cur_scale, done: i32)`：进度 `t = clamp((now_ms - start?)` —— struct 里加 `start_ms: i64` 字段记录起始时间戳，`t = (now_ms - f.start_ms) / dur_ms`（dur<=0 时 t=1）夹取 0..1；用三次缓动（标准 ease out cubic `1-(1-t)^3` 或 Smooth 的 `(0.16,1,0.3,1)` 近似——自写三次贝塞尔小函数或 ease_out cubic 简单准确）插值 x/y，`scale` 从 `1.0` 插值到目标缩小比例（例如固定缩到 `48 DIP` 宽：`scale_target = 48.0 / max(start_w, 1.0)` 最小 0.1）并返回 `t>=1` 时 `done=1`；
   - 自动收起模型：`AutoHide { open_ms: i64, started_ms: i64, active: bool }`：`auto_start(now_ms, duration_ms)`（截图卡/飞入完成卡片展示 `duration_ms` 后自动收起）、`auto_tick(mut a, now_ms) -> bool`（到点返回 `true` 并置 `active=false` 一次，后续重复 tick 不再返回 true）、`auto_cancel(mut a)`。测试到时触发一次且只触发一次、手动取消后不到期不触发、reduced 模式立即完成。
3. ≥ 22 条测试覆盖上述所有规则（路径去重移前、上限淘汰最旧、remove 只改索引、JSON 往返与损坏回空、飞入起点终点精确/中间帧单调向目标靠近/尺寸缩小/reduced 立即到位、自动收起单次触发）。

## 契约（给 integrator）
写 `CONTRACT-SHOT-HISTORY.md`：
1. 纯模块无 bridge；持久化到 `%APPDATA%\Tidebar\shot-history.json`（用 `Win.write_atomic` 写 `to_json`、读文件加载 `from_json`，给出片段）。
2. 在 `main.blood` 截图保存成功的位置（读当前 `main.blood` 里截图 `save` 分支——grep `Pictures` / `save_png` / `shot` 保存相关 FFI 调用，找到保存成功后获得 PNG 路径或文件名的地方，若保存桥只返回成功码不返回路径则在契约写明如何拼出目标路径或后续给 `screenshot` 加路径返回导出；先用现有可拿的信息写出可编译的接入片段，并把诚实边界写明）。飞入与自动收起给在 `pill` 已接线时的接入建议（未接线时保留模块与状态机备用），写明「飞入视觉目前未自动展示在本批 UI，模块已就绪」诚实表述。
在仓库外临时副本跑 `blood check` 验证片段可编译。commit 仅你的新文件，worker_done 简明回报。目标 25 分钟。
