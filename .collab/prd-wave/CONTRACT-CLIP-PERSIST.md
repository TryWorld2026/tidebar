# CONTRACT-CLIP-PERSIST — S1e 剪贴板持久化开关与一键清空（F-05 / C-08）

基线：`main` @ `d6a5b2e`（工作树 `C:/Users/18225/orca/workspaces/Tidebar/s1-home-data` 已 `git merge main` 对齐；分支 `TryWorld2026/s1-home-data`），commit **`3bebb89`**。

**只新建 1 个 repo 文件**：`src/clip_persist.blood`（668 行，**纯 Blood、零 extern service、零 IO**，25 条测试）。另在共享 `E:/CodingXM/Tidebar/.collab/prd-wave/MENU-IDS.md` 追加一行 `502 = 剪贴板：一键清空历史`（共享文件不在 git 工作树，未随 commit）。**未改任何现有 repo 文件**（`clipboard.blood` / `privacy_cfg.blood` / `main.blood` / `comp_host.cpp` / `panel_settings.blood` / `package.blood` 均未动）。

## 0. 验证结果（无 GUI、未运行 `tidebar.exe`；遵守 CPU 静默窗：只跑模块测试 + 一次 `blood check`）

工作树 `3bebb89`：

- `blood check` → `ok: check`
- `blood test -k clip_persist` → **`passed=25 failed=0`**
- 覆盖：常量与 `privacy_cfg` 字段对齐（`PERSIST_OFF/ON == CLIP_MEMORY_ONLY/CLIP_PERSIST_ON == 0/1`）、`encode_empty` 往返 0 条、`persist_enabled` 仅精确 `1` 为真、**`maybe_serialize` 在 off / 2 / -1 时恒返回 `""`（非空且含 pinned 历史也不落盘）**、on 时等于 `clipboard.encode(h)`、**`restore_startup` 在 off 时忽略磁盘上的有效旧历史（含 pinned）回空历史**、on 时恢复文本/中文/pinned/图片/文件/颜色/链接/id/next_id 且等于 `sanitize(original)`、11 种损坏/截断/缺字段磁盘文本回空不崩、手工坏条目被 sanitize（坏 kind 钳制、空文本/超 20MB 图片丢弃、pinned 保留、next_id 修正）、首尾空白 JSON 容忍、`on_turn_off_write_text == encode_empty()` 且 decode 0 条、`on_turn_on_write_text == encode(h)`、`toggle_action` 全转移矩阵（含 2/-1 异常值 fail-closed）、`toggle_plan` 文本正确、**完整生命周期：默认关→开启写盘→重启恢复→关闭擦盘→关时重启空→再开启仍空（旧内容不复活）**、`clear_all_now` / `clear_all_and_disk_text` 清内存+恒返回擦盘文本（off 也擦）、清空后 live `next_id` 不损坏、`should_flush` 2 s 节流矩阵、`sync_action` / `sync_plan`、`prune_old`（pinned 永不过期、边界 `minute == now-max` 保留、过期丢弃、未来时间保留、`max_age<=0` 不修剪、混合 kind、幂等、next_id 不降、空历史、190 条往返/修剪）。
- 仓库外临时副本（`../chat-scratch/.../tb-clipp-patch`，基线 `d6a5b2e` 拷贝）：套用 S1d 的 `priv_cfg`/`privacy_load` 前置片段 + 本契约 §3 全部 `main.blood` 片段（`clips_path/read/write`、启动 `restore_startup`、`cl_dirty/cl_save_ms`、watcher/面板脏标记、2 s 节流写盘、cmd 502 清空、toggle/prune 类型检查）→ **`blood check` → `ok: check`**（临时副本已清理）。
- 未跑 `blood build` / 全量 `blood test`（CPU 静默窗）；未运行 `tidebar.exe`/GUI；`comp_host.cpp` 的 1 行菜单片段未编译（与既有 `AppendMenuW` 完全同构）。
- `MENU-IDS.md` 追加：`| **502** | 剪贴板：一键清空历史（内存 + 磁盘 clips.json 持久化文件一起清空；顶级菜单，不进「面板与工具」） | S1e | 待接 |`（读取最新表确认 501 归 S3f、502 未被占用；追加在 500/501 之后，未覆盖他人条目）。

## 1. `tidebar.clip_persist` API（`src/clip_persist.blood`）

> 复用 `tidebar.clipboard` 的 `encode` / `decode -> Option<History>` / `sanitize` / `clear_all` / `new_history`，**没有第二套 JSON 编解码器**；磁盘格式就是 `clipboard.History` 的 JSON（`{"next_id":N,"items":[...]}`）。
> 开关值来源：`tidebar.privacy_cfg.PrivacyCfg.clip_persist`（**默认 0 = 仅内存**；`1` = 允许持久化）。**只有精确等于 1 才开启**；`0 / 2 / -1` 等一律按关闭处理（fail-closed 隐私）。

### 1.1 常量与类型

```blood
pub const ACTION_NONE: i32 = 0        // 本周期不写盘
pub const ACTION_WRITE: i32 = 1       // 将 plan.text 写入 clips.json；空历史编码 = 擦除
pub const CLIP_DISK_NONE: i32 = ACTION_NONE
pub const CLIP_DISK_WRITE: i32 = ACTION_WRITE
pub const PERSIST_OFF: i32 = tidebar.privacy_cfg.CLIP_MEMORY_ONLY  // 0
pub const PERSIST_ON: i32  = tidebar.privacy_cfg.CLIP_PERSIST_ON   // 1
pub const DEFAULT_MAX_AGE_MIN: i32 = 30 * 24 * 60                   // 43200（30 天）
pub const FLUSH_INTERVAL_MS: i32 = 2000                             // 脏写节流建议 2 s

pub struct DiskPlan { action: i32, text: str }
```

统一约定：**只有一种写盘动作 `ACTION_WRITE`**；清空 / 关闭持久化 = 写入「空历史编码」`encode_empty()`（decode 后 0 条），因此宿主只需一个 `write_atomic` 写函数。无单独的「删除文件」动作。

### 1.2 函数

| 函数 | 规则 |
|---|---|
| `persist_enabled(persist_on) -> bool` | 仅 `== 1` 为 true |
| `encode_empty() -> str` | `clipboard.encode(clipboard.new_history())`；decode/sanitize 后 0 条、`next_id == 1` |
| `maybe_serialize(h, persist_on) -> str` | **未开启（≠1）→ `""`（绝不写盘，即使历史非空/含 pinned）**；开启 → `clipboard.encode(h)` |
| `should_flush(dirty, elapsed_ms, persist_on) -> bool` | `dirty && persist_on == 1 && elapsed_ms >= 2000`（建议宿主每 ~2 s 检查刷新） |
| `sync_action(persist_on) -> i32` | 开启 → `ACTION_WRITE`；否则 `ACTION_NONE` |
| `sync_plan(h, persist_on) -> DiskPlan` | 关闭 → `{NONE, ""}`；开启 → `{WRITE, encode(h)}` |
| `restore_startup(saved_text, persist_on) -> History` | **关闭 → 一律 `new_history()` 空历史，完全忽略 `saved_text`（即使磁盘有之前开启时留下的有效历史，防止关开关重启后旧剪贴板复活）**；开启 → `clipboard.decode` + `sanitize`；空/截断/坏 JSON/错类型/缺字段 → 空历史不崩 |
| `on_turn_off_write_text() -> str` | 用户 开→关：返回 `encode_empty()`，宿主必须写盘覆盖以**擦除**旧文件（不是仅仅停止未来写盘） |
| `on_turn_on_write_text(h) -> str` | 用户 关→开：返回 `maybe_serialize(h, 1)`（立即把当前内存历史写入） |
| `toggle_action(was_on, now_on) -> i32` | `now_on == 1` → WRITE；否则 `was_on == 1` → WRITE（擦盘）；否则 NONE（含 2/-1 异常值按 off 处理） |
| `toggle_plan(h, was_on, now_on) -> DiskPlan` | 开启→`{WRITE, encode(h)}`；开→关/异常→`{WRITE, encode_empty()}`；关→关→`{NONE, ""}` |
| `clear_all_and_disk_text(mut h) -> str` | 调 `clipboard.clear_all(mut h)` 清空内存（含 pinned）并返回 `encode_empty()`（**总是擦盘文本**，不依赖持久化开关） |
| `clear_all_now(mut h, persist_on) -> str` | 同上；`persist_on` 仅为调用对称，结果恒为 `encode_empty()`（清空一律覆盖磁盘，即使当前开关为关，以擦除历史遗留文件） |
| `prune_old(h, now_min, max_age_min) -> History` | `max_age_min <= 0` → 仅 `sanitize`（不按时间删）；否则保留 `pinned` 或 `minute >= now_min - max_age_min`（边界相等保留；未来时间保留）→ `sanitize`（pinned 置顶、清理无效项、200 上限、`next_id` 不降低） |

**磁盘文件**：`%APPDATA%\Tidebar\clips.json`（UTF-8 JSON，明文；开启持久化时设置页需提示「剪贴板内容将明文保存到本机」）。当前 `privacy_cfg.clip_persist` 默认 0 → **Tidebar 默认从不写 `clips.json`**；即使用户手工把磁盘文件放到那里，`restore_startup(..., 0)` 也会忽略它。

## 2. 前置条件（`privacy_cfg` 与 `priv_cfg`）

`src/privacy_cfg.blood` 已合入 main（`d6a5b2e`），其 `PrivacyCfg.clip_persist` 默认 0。若 `main.blood` 尚未套用 `CONTRACT-PRIVACY.md` §2（`privacy_path/load/save`、`let priv_cfg = privacy_load()`），请先套用该 §2.1/§2.2 片段（本契约 §3 使用 `priv_cfg`、`privacy_save`、`clips_read/write`）。两契约互不重复：S1d 管总闸/联网矩阵/来源排除名单；S1e 管「剪贴板历史落盘与一键清空」。

## 3. `main.blood` 接线片段（已在一份临时副本连同 S1d 前置片段 `blood check` 通过）

> 全部为纯 Blood、无新 `provide`/`needs`（只用既有 `std.sys.Env`、`std.sys.Fs`、`tidebar.bridge.Win`、`tidebar.bridge_clip.Native`）。行号为 `d6a5b2e` 参考，按锚点粘贴。

### 3.1 路径与读写 helpers（放在 `privacy_path/load/save` 附近，或 `priv fn persist` 之前）

```blood
// S1e (F-05): clipboard persistence file (%APPDATA%\Tidebar\clips.json). Only written when
// priv_cfg.clip_persist == 1, or to erase/clear the file (empty-history encoding).
priv fn clips_path() -> str needs { std.sys.Env } {
    match std.sys.Env.var("APPDATA") {
        .Some(base) => "$base\\Tidebar\\clips.json",
        .None => "",
    }
}

priv fn clips_read() -> str needs { std.sys.Env, std.sys.Fs } {
    let p = clips_path()
    if p == "" { return "" }
    if !(std.sys.Fs.exists(p) ?? false) { return "" }
    std.sys.Fs.read_text(p) ?? ""
}

priv fn clips_write(text: str)
    needs { tidebar.bridge.Win, std.sys.Env, std.sys.Fs, std.mem.Arena } {
    let p = clips_path()
    if p == "" { return }
    let d = match std.sys.Env.var("APPDATA") {
        .Some(base) => "$base\\Tidebar",
        .None => "",
    }
    if d != "" { let _ = std.sys.Fs.make_dir_all(d) ?? () }
    let cp = std.ffi.CStr.from_str(p) catch { std.Malformed {} => c"" }
    let ct = std.ffi.CStr.from_str(text) catch { std.Malformed {} => c"" }
    let _ = tidebar.bridge.Win.write_atomic(cp.as_ptr(), cp.len(), ct.as_ptr(), ct.len())
}
```

### 3.2 启动恢复（替换 `let cl_hist = tidebar.clipboard.new_history()`，约 1315 行）

```blood
    // F-05: clipboard history is memory-only unless the user opted in (priv_cfg.clip_persist == 1);
    // when off, restore_startup ignores any clips.json left from an earlier enabled session.
    let cl_hist = tidebar.clip_persist.restore_startup(clips_read(), priv_cfg.clip_persist)
    let cl_seq: i64 = tidebar.bridge_clip.Native.seq()
    let cl_ms: i32 = 0
    let cl_dirty = false
    let cl_save_ms: i32 = 0
```

（`priv_cfg` 来自 S1d §2.2，在 `settings.load()` 之后、此处之前。）

### 3.3 脏标记（历史变更后置 `cl_dirty = true`）

1) 剪贴板 watcher（约 1577 行，`add_text` 处）：

```blood
                        let added = tidebar.clipboard.add_text(mut cl_hist, ttxt, ssrc, mins)
                        if added != 0 { cl_dirty = true }
```

2) 剪贴板面板删除（`vk == 46` 分支，约 2497 行）：

```blood
                                let dret = tidebar.panel_clipboard.click(tidebar.panel_clipboard.ID_DEL_BASE + cl_sel, mut cl_hist, cl_query, cl_filter, mins)
                                if dret == tidebar.panel_clipboard.CLICK_MUTATED { cl_dirty = true }
```

3) 剪贴板面板点击（固定/删除，约 2513 行）：

```blood
                            let cl_ret = tidebar.panel_clipboard.click(cid, mut cl_hist, cl_query, cl_filter, mins)
                            if cl_ret == tidebar.panel_clipboard.CLICK_MUTATED { cl_dirty = true }
                            if cl_ret == tidebar.panel_clipboard.CLICK_COPIED { sm_close = true }
```

### 3.4 节流写盘（插在 watcher 块之后、`// Global hotkeys` 之前）

```blood
        // F-05: throttled clipboard persistence (~2 s) only while the user enabled it.
        cl_save_ms += dt_ms
        if cl_save_ms >= tidebar.clip_persist.FLUSH_INTERVAL_MS {
            if tidebar.clip_persist.should_flush(cl_dirty, cl_save_ms, priv_cfg.clip_persist) {
                let plan = tidebar.clip_persist.sync_plan(cl_hist, priv_cfg.clip_persist)
                if plan.action == tidebar.clip_persist.ACTION_WRITE {
                    clips_write(plan.text)
                    cl_dirty = false
                }
            }
            cl_save_ms = 0
        }
```

（关闭持久化时 `should_flush` 恒 false → 零写盘；`cl_dirty` 仍保留，若之后通过 §3.5 打开开关会立即整份写入并清零。）

### 3.5 开关切换（设置页 / 未来 UI 调用；S1d 的 `set_net` 之外新增的 `clip_persist` 行）

```blood
// 用户把「剪贴板持久化」从 was 切到 now（now: 0=关 1=开）时：
let was_persist = priv_cfg.clip_persist
priv_cfg.clip_persist = if now_persist != 0 { tidebar.clip_persist.PERSIST_ON } else { tidebar.clip_persist.PERSIST_OFF }
let toggled = tidebar.clip_persist.toggle_plan(cl_hist, was_persist, priv_cfg.clip_persist)
if toggled.action == tidebar.clip_persist.ACTION_WRITE {
    clips_write(toggled.text)   // 开：写入当前历史；开→关：写入空历史（擦除旧文件）
    cl_dirty = false
}
privacy_save(priv_cfg)
repaint = true
```

等价单步写法：开→关可直接 `clips_write(tidebar.clip_persist.on_turn_off_write_text())`；关→开 `clips_write(tidebar.clip_persist.on_turn_on_write_text(cl_hist))`。**关闭必须写一次空历史覆盖，不能只停止未来写盘**（否则旧 `clips.json` 残留；即使用户之后重新开启，文件也已被擦除，旧内容不会复活）。

### 3.6 一键清空（`cmd == 502`；插在 `} else if cmd == 160 {` 前，约 2338 行）

```blood
                    } else if cmd == 502 {
                        // F-05: clear clipboard history in memory AND scrub the persisted file
                        // (always writes the empty-history encoding, even when persistence is off).
                        let cleared = tidebar.clip_persist.clear_all_now(mut cl_hist, priv_cfg.clip_persist)
                        clips_write(cleared)
                        cl_dirty = false
                        repaint = true
```

设置面板「一键清空剪贴板历史」按钮（未来 `panel_settings` 接线）复用同三行逻辑即可（`clear_all_now` + `clips_write` + `cl_dirty = false`）。

### 3.7 弹出菜单（`win/comp_host.cpp`，顶级项）

插入位置：`AppendMenuW(m, MF_POPUP | MF_STRING, reinterpret_cast<UINT_PTR>(mtb), L"安全与任务栏");` 之后、`恢复隐藏的应用` 之前（若 S1d 的 cmd 500 项已在同处，放在其下一行即可）：

```cpp
        // F-05: one-click clear of clipboard history (memory + clips.json; main.blood cmd 502).
        AppendMenuW(m, MF_STRING, 502, L"剪贴板：一键清空历史");
```

- 顶级菜单不影响「面板与工具」项数（`verify-panels` / `verify-startmenu` 不涉及）；`verify-x02` 顶级开关黑名单只匹配既有 4 个标签，不受影响。
- `MENU-IDS.md` 已登记 502；若集成时最终表有变动，以表为准顺延到下一个空号并同步两处。

## 4. 关于 `prune_old` 的时间戳约定（重要，避免误删）

`prune_old(h, now_min, max_age_min)` 假定 `Item.minute` 与 `now_min` 使用**同一分钟单位**。当前 `main.blood` 把 `local_minutes()`（当天 00:00 起的分钟数 0..1439）作为 `minute` 传给 `add_text`/`add_files`/`add_image`，而 `panel_home.clips_from_history(cl_hist, mins, 4)` 也按「同一天分钟差」计算相对时间。**因此本轮 main 片段不启用自动 `prune_old`**（若用绝对 epoch 分钟 `today_day * 1440 + mins` 作 `now_min`，会把全部 `minute < 1440` 的条目误判过期）。`prune_old` 已实现并用绝对分钟单测通过（25/25），供后续统一时间戳时启用：

- 可选后续迁移：在 watcher/面板写历史时改用绝对本地 epoch 分钟 `let clip_now_min = today_day * 1440 + mins`（`today_day` 约 1465 行、循环内可用；`clips_from_history` 与 `panel_clipboard.click/draw` 的相对时间也同步传该值），然后在启动恢复后调用
  `cl_hist = tidebar.clip_persist.prune_old(cl_hist, today_day * 1440 + mins, tidebar.clip_persist.DEFAULT_MAX_AGE_MIN)` 并把结果按 §3.4 写回。此迁移会改变 Home 剪贴板卡与剪贴板面板的相对时间显示，需另行回归；本轮不做。

## 5. 诚实边界

1. **纯模块 + 契约片段**：`src/clip_persist.blood` 无 IO/桥接；`main.blood`、`comp_host.cpp`、`panel_settings.blood` 均未改，§3 片段待 integrator 套用；`main.blood` 片段（含 S1d 前置）已在仓库外临时副本 `blood check` 通过；C++ 1 行菜单未编译验证。
2. **默认零落盘**：`privacy_cfg.clip_persist` 默认 0 → `maybe_serialize` 返回 `""`、`should_flush` false、`restore_startup` 忽略旧文件；只有用户显式开启（`privacy.json` 的 `clip_persist: 1`，由设置页/未来 UI 写入）后才会在 `%APPDATA%\Tidebar\clips.json` 写明文历史。设置页尚未有该开关 UI 与「明文落盘」警告文案——契约 §3.5 给出切换逻辑，UI 留待设置页接线（PRD F-05 要求开启时明示风险）。
3. **明文存储**：`clips.json` 为明文 UTF-8 JSON（无加密）；图片项只保存 digest/bytes（不落图像像素数据，与 `clipboard` 模型一致）；文本上限由 `clipboard` 自身控制（200 条、单条 8KB 读取上限、20MB 图像元数据校验）。
4. **清空语义**：`clear_all_now` / `clear_all_and_disk_text` 恒返回空历史编码（即使 `persist_on == 0`），宿主总是写一次 `clips.json`（文件不存在时创建一个空历史文件，无害）；这保证历史上曾开启过快照后残留的旧文件也被擦除。若产品希望关闭状态下连空文件都不保留，可在设置页关闭时额外 `Fs.remove(clips_path())`（可选，本模块不涉及 IO）。
5. **`prune_old` 暂不接入 main**：时间戳单位差异见 §4；模型本身已单测通过（pinned 永不过期、边界/未来/异常参数安全）。
6. **坏文件处理**：`clips.json` 损坏/截断/缺字段 → `restore_startup` 返回空历史（不会复活半截数据）；`clipboard.decode` 已 sanitize（坏 kind 钳制、空文本/超限图片丢弃、200 上限、next_id 修复）。`restore_startup` 不自动删除坏文件；未来启用写盘后 §3.4/§3.5 会覆盖它。
7. **未跑全量测试/GUI**：遵守 CPU 静默窗，只跑 `blood check`（一次）+ `blood test -k clip_persist`；未运行 `tidebar.exe`，未做 GUI 验收。
