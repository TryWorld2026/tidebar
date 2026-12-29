# S1e 状态 — 剪贴板持久化开关与一键清空（F-05 / C-08）

- 负责人：S1（s1-home-data）
- 工作树：`C:\Users\18225\orca\workspaces\Tidebar\s1-home-data`，分支 `TryWorld2026/s1-home-data`，已 `git merge main` 对齐 `d6a5b2e`
- Commit：**`3bebb89`**（仅新建 `src/clip_persist.blood` 1 个 repo 文件；另在共享 `MENU-IDS.md` 追加 cmd 502 一行；未改任何现有 repo 文件；未 push、未 merge main）
- 契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-CLIP-PERSIST.md`（API 表、磁盘路径、`main.blood` 7 段接线、`comp_host` 菜单 502、`prune_old` 时间戳约定、诚实边界）

## 当前状态：完成（已 commit，待 integrator 应用 main/comp_host 片段与设置页开关 UI）

### 交付：`src/clip_persist.blood`（668 行，纯 Blood，零 bridge，25 条测试全绿）

- **复用 `tidebar.clipboard`**：`encode` / `decode -> Option<History>` / `sanitize` / `clear_all` / `new_history`（无第二套 JSON 编解码器）；磁盘格式 = `clipboard.History` JSON。
- **统一动作**：`ACTION_NONE=0`（不写盘）、`ACTION_WRITE=1`（写 `plan.text`；空历史编码即擦除）；别名 `CLIP_DISK_NONE/WRITE`；`DiskPlan { action, text }`；`PERSIST_OFF/ON` 对齐 `privacy_cfg.CLIP_MEMORY_ONLY/CLIP_PERSIST_ON`（0/1）；**只有精确 `== 1` 才开启持久化**（2/-1 等 fail-closed）。
- **默认仅内存**：`maybe_serialize(h, off) == ""`（含 pinned 非空历史也绝不产出写盘文本）；`sync_plan(off)` = `{NONE, ""}`；`should_flush` off 恒 false；**`restore_startup(saved, off)` 恒返回空历史并忽略磁盘上有效旧历史**（关开关重启不复活旧剪贴板）。
- **开关切换**：`on_turn_off_write_text() == encode_empty()`（开→关必须写空历史覆盖擦除旧文件）；`on_turn_on_write_text(h) == encode(h)`；`toggle_action` / `toggle_plan` 覆盖 关→关、关→开、开→关、开→开 及异常值。
- **一键清空**：`clear_all_now(mut h, persist_on)` / `clear_all_and_disk_text(mut h)` → 清空内存（含 pinned），**恒返回 `encode_empty()`**（off 也擦盘，清除历史遗留文件）；`encode_empty()` decode/sanitize 后 0 条、`next_id == 1`。
- **清理**：`prune_old(h, now_min, max_age_min) -> History`：保留 pinned（永不过期）+ `minute >= now_min - max_age_min`（边界保留、未来保留），`max_age_min <= 0` 不修剪；经 `clipboard.sanitize`（pinned 置顶/清理无效/200 上限/next_id 不降）；`DEFAULT_MAX_AGE_MIN = 43200`（30 天）。
- 25 条测试含 round-trip（真实 encode/decode/item_count）、11 种坏磁盘文本、手工坏条目 sanitize、完整 开启→恢复→关闭擦盘→重启空→再开仍空 生命周期、清空双擦、190 条往返/修剪、`should_flush` 2 s 节流矩阵。

### 验证结果（无 GUI、未运行 `tidebar.exe`；遵守 CPU 静默窗）

- `blood check` → `ok: check`
- `blood test -k clip_persist` → **25/25 passed**
- 仓库外临时副本（基线 `d6a5b2e` 拷贝）套用 S1d 前置（`privacy_load/priv_cfg`）+ 契约 §3 全部 `main.blood` 片段（`clips_path/read/write`、启动 `restore_startup`、`cl_dirty/cl_save_ms`、watcher 与剪贴板面板脏标记、2 s 节流写盘、cmd 502 清空、toggle/prune 类型检查）→ **`blood check` ok**（临时副本已清理）。
- 未跑 `blood build` / 全量 `blood test`（CPU 静默窗）；C++ 菜单 1 行未编译（与既有 `AppendMenuW` 同构）。
- `MENU-IDS.md` 追加：`| **502** | 剪贴板：一键清空历史（内存 + 磁盘 clips.json 持久化文件一起清空；顶级菜单，不进「面板与工具」） | S1e | 待接 |`（先读了最新表：501 归 S3f，502 空号；追加在 500/501 后未覆盖他人条目）。

### 给 integrator 要点（详见契约）

1. 前置：套用 `CONTRACT-PRIVACY.md` §2（`priv_cfg`、`privacy_load/save`）；`src/privacy_cfg.blood` 已合入 main。
2. `main.blood`：加 `clips_path/clips_read/clips_write`；`let cl_hist = tidebar.clip_persist.restore_startup(clips_read(), priv_cfg.clip_persist)` + `cl_dirty/cl_save_ms`；watcher `add_text` 与面板 3 删除/点击 `CLICK_MUTATED` 置脏；watcher 后每 2 s `should_flush` → `sync_plan` → `clips_write`；`cmd == 502` 清空（`clear_all_now` + `clips_write` + `cl_dirty = false`）。
3. 设置页开关（未来 UI）：`was = priv_cfg.clip_persist; priv_cfg.clip_persist = now; let p = toggle_plan(cl_hist, was, now); if p.action == ACTION_WRITE { clips_write(p.text); cl_dirty = false }; privacy_save(priv_cfg)`；开启时 UI 必须提示明文落盘风险。
4. `comp_host.cpp` 顶级菜单：`AppendMenuW(m, MF_STRING, 502, L"剪贴板：一键清空历史");`（放在 `安全与任务栏` 子菜单之后、`恢复隐藏的应用` 之前；S1d cmd 500 项下一行）。
5. `prune_old` 暂不接入 main：当前 main 的 `Item.minute` 是 `local_minutes()`（当天分钟 0..1439），不是绝对 epoch 分钟；用绝对 `now_min` 会误删全部。契约 §4 给了后续统一绝对分钟的可选迁移步骤；模型已用绝对分钟单测通过。
6. 未运行 `tidebar.exe`/GUI；未改任何现有 repo 文件；`clips.json` 为明文 JSON（无加密），默认 0 开关下主程序从不写该文件。
