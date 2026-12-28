# S2e 状态 — E-04 截图自动收起存历史 + 飞入状态模型（`src/shot_history.blood`）

- 负责人：S2（s2-clip-session），后续任务 `task_a0af73b6187a` / dispatch `ctx_763884a7bf2d`
- 工作树：`C:\Users\18225\orca\workspaces\Tidebar\s2-clip-session`，分支 `TryWorld2026/s2-clip-session`，已 `git merge main` 到 `04567e2`
- 契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-SHOT-HISTORY.md`

## 当前状态：完成（已 commit `4395f98`，待 integrator 接线与 Hub 实机验收）

### 新增文件（只此一个；未改任何现有文件；未运行 tidebar.exe / GUI / 输入模拟）
- `src/shot_history.blood`（namespace `tidebar.shot_history`，纯 Blood、零 extern service、28 条测试）：
  - `ShotEntry { id, path, w, h, saved_min, tag }` / `Hist { items, next_id, max_keep }`（最新在前；`hist_new(0)` 默认 60，夹 1..500）；
  - `push`（trim/拒绝空路径与非正尺寸且不耗 id；同 path 更新尺寸/时间/标签并移前保留原 id；超 `max_keep` 从末尾淘汰最旧；`next_id` 单调不复用；不碰磁盘 PNG）、`remove`（只删索引行，绝不删磁盘 PNG）、`recent_paths`、`find_path`、`count`、`clamp_keep`、`clamp_tag`、`sanitize`、`to_json`/`from_json`（坏 JSON 回空默认 Hist；中文/反斜杠/空格/引号路径 round-trip；超限截断、去重、next_id 修复）；
  - `FlyAnim { active, start_ms, elapsed_ms, dur_ms, from_x, from_y, to_x, to_y, start_w }`：`ease_out_cubic`（`1-(1-t)^3`）、`fly_target_scale`（48/start_w 夹 0.1..1.0）、`fly_start`（start_ms=0；reduced→dur 0/active false）、`fly_start_at(..., now_ms)`、`fly_pos -> (x, y, scale, done)`、`fly_tick`；
  - `AutoHide { open_ms（展示时长）, started_ms（起点时间戳）, active }`：`auto_start`、`auto_tick`（到点返回 true 恰好一次）、`auto_cancel`、`auto_remaining_ms`；`AUTO_HIDE_MS=6000`。
- 与现有 `tidebar.screenshot.History`（进程内环形 cap50 path+time）互补：本模块是跨重启 PNG 索引 + 飞入/自动收起状态机，不重复。

### 验证记录
- `blood check` → `ok: check`
- `blood test -k shot_history` → **`28/28 passed`**（`picked=28 executed=28 passed=28 failed=0`）
- commit：`4395f98`（分支 `TryWorld2026/s2-clip-session`，仅新增 `src/shot_history.blood`）
- 契约补丁自检（临时副本）：§3 片段（helpers/state/save block/tick block）套入 `main.blood` 后 `blood check` → **ok**（注意 `shot_history.push(..., full.clone(), ...)` 必须在 `screenshot.history_push(mut sh_hist, full, now_u)` **之前**，否则 Blood 报 use_after_move）
- 安静窗口 + Integration Pass 1 GUI 隔离：未发起全量 `blood test` / `blood build`；仅 `blood check` 与 `-k shot_history`

### 待办
- [x] `blood test -k shot_history` 全绿（28/28）→ commit `4395f98`，回报 worker_done
- [ ] integrator 按契约 §3 接线后 Hub 实机验收（shot-history.json 落盘/重启回读/6s 自动收起/索引删除不删 PNG）；飞入视觉待 pill（surface 13）接线后按 §4 显示

### 诚实边界
- 纯模型 + main 数据接入片段；不画 UI；`panel_pill` 未接线，**飞入视觉目前未自动展示**（状态机已启动但目标=选区中心，不可见），契约已写明。
- 当前保存路径 tag 仅区分 window-hover→`window` 与其它→`region`；`fullscreen` 预留。
- 默认上限 60（任务指定）；PRD 原文 50 可通过 `hist_new(50)` 对齐。
- `AutoHide.open_ms` 为展示时长、`started_ms` 为起点时间戳；`fly_start` start_ms=0，宿主用 `fly_start_at`。
