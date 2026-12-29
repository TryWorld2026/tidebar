# S2f 状态 — A-06 预览延迟可配 + 液态桥几何纯模型（`src/preview_fluid.blood`）

- 负责人：S2（s2-clip-session），后续任务 `task_de6a87ceb388` / dispatch `ctx_5b9a41a54218`
- 工作树：`C:\Users\18225\orca\workspaces\Tidebar\s2-clip-session`，分支 `TryWorld2026/s2-clip-session`，已 `git merge main` 到 `70de988`
- 契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-PREVIEW-FLUID.md`

## 当前状态：完成（已 commit `2c7218e`，待 integrator 接线与 Hub 验收）

### 新增文件（只此一个；未改任何现有文件；未运行 tidebar.exe / GUI / 输入模拟）
- `src/preview_fluid.blood`（namespace `tidebar.preview_fluid`，纯 Blood、零 extern service、**19 条测试**）：
  - 预览延迟可配：实读 `main.blood` 现状阈值 `if dwell_ms >= 320 {` → `DELAY_DEFAULT_MS = 320`；`DELAY_FAST_MS=120`、`DELAY_SLOW_MS=600`、`DELAY_MIN_MS=50`、`DELAY_MAX_MS=1500`；`clamp_delay_ms`；`delay_ms_for_pref(pref, default_ms)`（0/非法→default_ms，1→120，2→600，结果夹 50..1500）；`delay_from_pref`；`dwell_ready(elapsed, delay, enabled)`（enabled==0 永不触发、负 elapsed 不触发、边界精确、delay 夹取）；`pref_to_json`/`pref_from_json`（`{"hover_preview_delay":N}`，夹 0..2，坏 JSON→0）。
  - 液态桥几何：`@derive(Copy) BridgeSeg { x, y, w, h, r }`；`bridge_rects(slot_cx, slot_top_y, slot_w, prev_cx, prev_bottom_y, prev_w, open_t, n_segs)`：按 delta 符号自动处理底部停靠（向上生长）与顶部停靠（向下生长）；gap < 2 / open_t<=0 / 非正宽 → 空 Vec；`n = clamp(n_segs,1,16)`；k=0 槽位端→k=n-1 预览端，高度 `cur_h/n` 连续相接、t=1 精确覆盖两锚点之间；宽度剖面 `slot_w*0.55 → min(slot_w,prev_w)*0.72 → prev_w*0.55`、中心 `lerp(slot_cx,prev_cx,f)`、`r=w*0.25`；n=3 精确对应任务三层次公式。
- 任务中两处档位表冲突（bullet1 pref2 标准/pref3 慢550 vs bullet2 0 标准/1 快120/2 慢600/非法回默认）：采用更具体的 `delay_ms_for_pref` 规格（0=默认320/1=120/2=600/其余=默认），契约 §1.1 写明。

### 验证记录
- `blood check` → `ok: check`（一次）
- `blood test -k preview_fluid` → **`19/19 passed`**（`picked=19 executed=19 passed=19 failed=0`）
- 契约补丁自检（临时副本）：§2 片段（state vars + dwell 阈值替换 + draw_frame 新增 `liquid_bridge` 参数/调用点/桥绘制块）套入 `main.blood` 后 `blood check` → **ok**
- CPU 静默窗口：未跑全量 `blood test` / `blood build`；未触碰 `tidebar.exe`/GUI/输入

### 待办
- [x] commit `2c7218e`（分支 `TryWorld2026/s2-clip-session`，仅新增 `src/preview_fluid.blood`）并回报 worker_done
- [ ] integrator 应用契约 §2 后由 Hub 验收（默认无像素变化；`--liquid-bridge` 开桥视觉；延迟档位 120/600ms；`preview_enabled=0` 关闭）

### 诚实边界
- 纯模型 + 可选接线；未画界面。液态桥默认关闭（`liquid_bridge=0`），开启需 `--liquid-bridge` 或未来设置开关；不新增菜单 cmd（如需菜单项按 MENU-IDS.md 502+ 选空号，503 空闲）。
- 桥接线 `open_t` 静态用 1.0（预览激活即整桥），动画生长需宿主传预览展开弹簧；颜色 30% solid。
- 延迟偏好持久化（`preview-pref.json`）为契约 §2.4 可选片段，未改 `settings.blood`。
- 未实机 GUI/截图验证，视觉验收待 Hub。
