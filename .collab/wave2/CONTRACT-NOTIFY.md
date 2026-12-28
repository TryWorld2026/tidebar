# CONTRACT — C-04 通知中心（host + model + panel，未接线）owner: omp

> 工作树：`C:/Users/18225/orca/workspaces/Tidebar/g6-tray-host`，分支 `TryWorld2026/g6-tray-host`。
> 基础：`da3edb1`（G6 托盘交付）之上的独立 commit（不 amend/rebase）。
> 单写者新文件：`win/notify_host.cpp`、`src/notify.blood`、`src/notify_bridge.blood`、`src/panel_notify.blood`、`tools/notify_probe.cpp`、`tools/verify-notify.py`、`docs/verify/m2/verify-notify.log`；`package.blood` 仅 `c_sources` 追加 `win/notify_host.cpp`。
> 不碰：`src/main.blood`、`win/comp_host.cpp`、`win/native.h`、已有 `win/*.cpp`、其它 panel/worker 文件、`docs/PRD-STATUS.md`。
> Spike 依据：`docs/verify/spikes/notify.md`（本机 `Allowed`、7 条 toast、`GetNotificationsAsync(Toast)` ~180 ms、`wpndatabase.db` 仅只读可开且不推荐）。

## 0. 交付验证结果（最终代码）

- `blood test -k panel_notify` → 10/10；`blood test -k notify` → 22/22（12 `notify.blood` + 10 `panel_notify.blood`）；`blood test` 全量 → 见 `status/omp-notify.md`。
- `blood check` → ok；`blood build -o dist/tidebar.exe` → ok（导出 11 个 `tb_notify_*`；PE 仍无 `VCRUNTIME*`/`MSVCP*` 导入）。
- `python tools/verify-notify.py` → 15/15 PASS → `docs/verify/m2/verify-notify.log`（只打印 app + title 截断 20 字 + 时间/id/body 长度，不落正文）。

## 1. C ABI — `win/notify_host.cpp`（WinRT `UserNotificationListener`，独立 TU）

SDK 事实（Windows SDK 10.0.26100.0 cppwinrt）：`UserNotificationListener` 的 `ClearNotifications()` / `RemoveNotification(uint32_t)` 在 C++/WinRT 投影里是**同步**方法（没有 `ClearNotificationsAsync`/`RemoveNotificationAsync`）；`UserNotification.Id()`（uint32）就是 `RemoveNotification` 与 `tb_notify_id` 用的通知中心 id；`Notification.Id()` 是 toast 自身 id，不用。

```c
int32_t tb_notify_avail(void);
int32_t tb_notify_status(void);
int32_t tb_notify_request_access(void);
int32_t tb_notify_poll(void);
int32_t tb_notify_count(void);
int32_t tb_notify_app(int32_t i, uint8_t* out, size_t cap);
int32_t tb_notify_title(int32_t i, uint8_t* out, size_t cap);
int32_t tb_notify_body(int32_t i, uint8_t* out, size_t cap);
int64_t tb_notify_time_ms(int32_t i);
int32_t tb_notify_id(int32_t i);
int32_t tb_notify_clear_one(int32_t i);
int32_t tb_notify_clear_all(void);
int32_t tb_notify_open_settings(void);
```

| 导出 | 语义 / 返回值 / 单位 |
|---|---|
| `tb_notify_avail()` | `1` = `UserNotificationListener::Current()` 可用（首次成功后缓存 listener）；`0` = 不可用（异常/无 shell 会话）。 |
| `tb_notify_status()` | `GetAccessStatus()` 即时读：`0` Unspecified，`1` Allowed，`2` Denied；`-1` listener 不可用/读取失败且无缓存值。 |
| `tb_notify_request_access()` | 一次性**非阻塞** `RequestAccessAsync` 流程（仅 `status==0` 时真正发起；`1/2` 直接返回该状态，绝不弹窗）：`0` = 请求进行中（可稍后再轮询；系统同意对话框可能正在屏幕上；**进行中重复调用返回 0 不会再次弹窗**）；`1` = Allowed；`2` = Denied；`3` = 操作已结束但仍 Unspecified（用户关掉对话框，未授权；此时才允许之后再显式调用发起新的请求）；`-1` = 不可用/异步操作失败。操作被保存在进程级 holder 中（泄漏到进程退出）；不取消系统对话框。 |
| `tb_notify_poll()` | 同步刷新缓存：`status != 1` 或 listener 不可用 → 清空缓存返回 `0`（不崩、不弹窗）；否则 `GetNotificationsAsync(NotificationKinds::Toast).get()`，逐条读 `AppInfo().DisplayInfo().DisplayName()`、`Notification().Visual().GetBinding(KnownNotificationBindings::ToastGeneric()).GetTextElements()`（元素 0 = title，其余以单空格连接成 body）、`CreationTime()`、`Id()`。返回条数 `0..=32`（上限 32）。本机实测首次调用含 WinRT 初始化 ~420 ms，之后 ~180 ms（Spike 同量级）。**不要在渲染帧调用**；打开面板时调一次即可。 |
| `tb_notify_count()` | 上次 `poll()` 的缓存条数。 |
| `tb_notify_app/title/body(i, out, cap)` | 与 `tb_media_title` 同约定：返回**完整 UTF-8 字节长度**（可能 > `cap-1`），`out && cap>0` 时写 `min(len, cap-1)` 字节（不拆多字节码点）+ NUL；`-1` = 越界索引（同时 `out[0]=0`）；`0` = 合法条目但字段为空。建议 buffer：app 512、title 1024、body 2048 字节。 |
| `tb_notify_time_ms(i)` | `CreationTime` 转 **Unix 毫秒**（DateTime 100 ns ticks 自 1601-01-01）；越界/缺失 → `0`。 |
| `tb_notify_id(i)` | `UserNotification.Id()`（"通知中心 id"，供 `clear_one`）；越界/无 id → `0`（int32 截断，正常值如 6535/6680）。 |
| `tb_notify_clear_one(i)` | `1` = `RemoveNotification(id)` 成功且缓存中该条已移除（后续条目左移、count 减 1）；`0` = 越界 / id 为 0 / 非 Allowed / listener 不可用 / 调用抛异常（缓存不变）。注意：API 为同步 void，只能以"未抛异常"作成功判据；调用方随后应再 `poll()` 对账。 |
| `tb_notify_clear_all()` | `ClearNotifications()` 成功 → 清空缓存返回 `1`；否则 `0`（缓存不变）。仅 `Allowed` 时尝试。 |
| `tb_notify_open_settings()` | `ShellExecuteW("open", "ms-settings:notifications")`：返回值 > 32 → `1`，否则 `0`。降级路径（Unspecified/Denied/Unavailable 的"打开 Windows 通知设置"按钮）。 |

**线程 / COM / WinRT**：照 `win/media.cpp` 写法——`winrt::init_apartment(multi_threaded)` 每线程一次（已有 STA/MTA 被接受，`RPC_E_CHANGED_MODE` 吞掉）；`UserNotificationListener::Current()` 首次成功后放入泄漏的 holder（C++/WinRT 对象禁 `new`），`RequestAccessAsync` 的 `IAsyncOperation` 同样 holder；所有导出 `try/catch (...)`，绝不跨 C 边界抛异常；除 `request_access` 的轮询与 `clear` 外不阻塞（`poll` 为同步 ~180 ms）。缓存用 `SRWLOCK` 保护，getter 拷贝条目后解锁。建议只从 UI 线程调用（Tidebar `comp_host` 的 MTA 线程即可，和 `media.cpp` 相同）。

**字段/缓存限制**：`kMaxItems = 32`；app 128 / title 256 / body 768 UTF-16 单元（body 最多合并 8 个文本元素；超出截断）。body 文本元素间的空格由 host 拼接，`notify.item_snippet` 再折叠空白。

**隐私红线**：通知正文只存在进程内存（`Entry` 数组）；本 TU 不写文件、不写日志、不 `OutputDebugString`；`tools/notify_probe.cpp` 只打印 `body_len`，从不打印正文；`docs/verify/m2/verify-notify.log` 同样只有长度。

**构建**：`package.blood` c_sources 追加 `win/notify_host.cpp`（`windowsapp`/`ole32`/`shell32`/`user32` 已在 libs；`<winrt/Windows.UI.Notifications.Management.h>` 由 Blood 使用的 Windows SDK cppwinrt 提供；Blood 构建已实测通过，PE 无新增第三方 DLL）。独立 probe 用 MSVC 14.44 + SDK cppwinrt 编译（MinGW 无 C++/WinRT 也没有 `UserNotificationListener` ABI 头）：`cl /nologo /std:c++20 /O2 /EHsc /utf-8 /I "<SDK>\Include\<ver>\cppwinrt" tools\notify_probe.cpp win\notify_host.cpp /link windowsapp.lib ole32.lib shell32.lib user32.lib`。

## 2. Blood bridge — `src/notify_bridge.blood`

`namespace tidebar.bridge_notify`，`extern service Native`（服务名 `tidebar.bridge_notify.Native`，**未接线**）：
`avail() -> i32`, `status() -> i32`, `request_access() -> i32`, `poll() -> i32`, `count() -> i32`, `app(i, mut out: [u8]) -> i32`, `title(i, mut out: [u8]) -> i32`, `body(i, mut out: [u8]) -> i32`, `time_ms(i) -> i64`, `id(i) -> i32`, `clear_one(i) -> i32`, `clear_all() -> i32`, `open_settings() -> i32` — 与 §1 一一对应；`mut out: [u8]` → `(uint8_t*, size_t)`。

## 3. `src/notify.blood`（`namespace tidebar.notify`，纯模型）

- 常量：`STATUS_UNSPECIFIED=0`, `STATUS_ALLOWED=1`, `STATUS_DENIED=2`, `STATUS_UNAVAILABLE=-1`；`MAX_ITEMS=32`；`LIST_ROWS=6`。
- 值结构 `NotifyItem { app: str, title: str, body: str, time_ms: i64 }`（time_ms = Unix 毫秒）。
- 文本/数字：`int_str(n: i32) -> str`；`fit_text(s, max_width, size) -> str`（trim + 折叠换行/制表/连续空格为单空格 + "…" 截断，CJK 1em、ASCII 0.56em）；`text_width(s, size) -> f32`；`truncate_chars(s, max_chars) -> str`（按码点）。
- 时间：`tz_offset_min(local_minutes, unix_s) -> i32`（本地 UTC 偏移分钟，[-720,720]）；`relative_time_tz(now_ms, time_ms, tz_min) -> str`：
  `time_ms<=0` → `""`；未来/`<60s` → `"刚刚"`；`<60min` → `"N 分钟前"`；同一本地日 → `"N 小时前"`；前一本地日 → `"昨天"`；更早 → `"M月D日"`（用 `tidebar.calendar.civil_from_days`）。`relative_time(now_ms, time_ms)` = `relative_time_tz(..., 0)`（UTC，纯函数）。
- 列表：`newest_first(items: Vec<NotifyItem>) -> Vec<i32>`（按 `time_ms` 降序，稳定；显示顺序应使用它）；`clamp_scroll(scroll, total)`；`visible_rows(total)`；`row_of(index, scroll, total)`；`index_at_row(r, scroll, total)`；`move_sel(sel, delta, total)`（边界 clamp，不回绕）；`scroll_for(sel, scroll, total)`。
- 条目访问：`item_app(it)`（空 → `"通知"`）；`item_title(it)`（空 → `"（无标题）"`）；`item_snippet(it)`（折叠空白后的正文，可空）；`app_monogram(app)`（a-z 大写 / CJK 首字 / 其它首标量 / 空 → `"?"`）；`app_color(app) -> u32`（确定性 FNV 风格哈希取 6 色盘之一，alpha 0xFF，无 32 位溢出）。
- 空态/降级：`empty_state(status, total) -> i32`（0 = 显示列表；1 = Allowed 且空；2 = Unspecified；3 = Denied；4 = 不可用）；`empty_title(status)` / `empty_hint(status)`。
- 测试：12 条 `test "notify ..."`。

## 4. `src/panel_notify.blood`（`namespace tidebar.panel_notify`，Smooth 风格面板）

尺寸：**`W = 460.0`、`H = 500.0` DIP**（`PAD = 16.0`）。

布局常量（DIP，panel-local）：标题 `TITLE_Y=14`；关闭 × `CLOSE_X=416, CLOSE_Y=14, 28×28`；「清除全部」`CLEAR_X=324, CLEAR_Y=14, 84×28`；列表 `LIST_Y=96`，`ROW_H=62`，`ROW_VIS_H=58`，`ROWS=6`，`ROW_RADIUS=14`；行内：徽标圆 `BADGE_R=16`（圆心 x = `badge_cx()=44`，y = 行中心）、文字列 `TEXT_X=54`、单条清除 × 圆心 `x_cx()=422`、`x_cy(r)=row_top(r)+29`、命中半径 `X_R=14`（≥10）；底部提示 `FOOT_H=26`；空态：图标圆 `(W/2, 196)` r=24、标题 y=232、说明 y=264、主按钮 `BTN1_X=120, BTN1_Y=312, 220×42`、次按钮 `BTN2_X=98, BTN2_Y=362, 264×38`。列表底边 464 < 页脚 470，全部在 460×500 内（有测试）。

视觉：标题「通知」+ 计数徽标（accent 胶囊，cap 99）；右上「清除全部」（仅 `Allowed && count>0`）+ 关闭 ×；行：圆角 14 底 `with_alpha(p.text,14)`，选中 `with_alpha(p.text,24)` + accent 描边，悬停 `with_alpha(p.text,18)`；左侧应用首字母圆标（`with_alpha(app_color,46)` 底 + 原色字母）；应用名（11.5 dim）+ 相对时间（10.5 dim 右对齐）；标题 13.5 semibold `p.text` 截断；正文摘要 11.0 `p.dim` 单行截断（无正文则不画）；右侧 ×（悬停圆底）。空态/降级（诚实）：Allowed 空 → 「暂无通知 / 新通知到达后会显示在这里」；Unspecified → 「需要读取通知的权限」+ 主按钮 **300 授权读取通知** + 次按钮 **310 打开 Windows 通知设置**；Denied → 「通知读取已被系统拒绝」+ 主按钮 **310**；Unavailable → 「通知服务暂不可用」+ 次按钮 **310**。

元素 id 契约（`hit()` / `click()` 返回值）：

| id | 含义 | 宿主动作 |
|---|---|---|
| `100..105` | 屏幕行 `r = id-100` 的单条清除 × | `clear_one(scroll + r)` 成功后再 `poll()`（失败也建议 `poll()` 对账） |
| `200` | 清除全部（仅 Allowed 且 count>0 可命中） | `clear_all()` 后再 `poll()` |
| `210` | 关闭面板 × | `panel_id = 0` |
| `300` | 授权读取通知（仅 Unspecified 主按钮） | 调 `request_access()`，返回 `0` 时以 ~200–300 ms 节流轮询直到非 0（1/2/3/-1），然后刷新 `status`；1 → 再 `poll()` |
| `310` | 打开 Windows 通知设置（Unspecified 次按钮 / Denied 主按钮 / Unavailable 次按钮） | `open_settings()` |
| `400..405` | 屏幕行 `r = id-400` 的行点击 | 可选：打开对应应用 / 先 no-op（不做任何事也合法） |

> 行 id 携带**屏幕行号**（0..5）；绝对索引 = `scroll + (id % 100)`（`click` 已按此更新本地 `sel`/`scroll`）。

API：

```blood
pub fn hit(x: f32, y: f32, status: i32, count: i32, scroll: i32) -> i32
pub fn click(id: i32, status: i32, count: i32, mut sel: i32, mut scroll: i32) -> i32
pub fn draw(px: f32, py: f32, p: tidebar.palette.Palette, status: i32,
            items: Vec<tidebar.notify.NotifyItem>, sel: i32, scroll: i32, hover: i32)
    needs { tidebar.bridge.Win, std.mem.Arena }
```
- `hit`：先判页眉（关闭 × → 清除全部），再判行（行内先判 × 圆 `X_R=14` 再行体），最后空态按钮；未知/空白返回 `-1`。
- `click`：`100+r` 返回 `100+r` 并把本地 `sel`（若在删除行之后则 -1）与 `scroll` 收敛到 `count-1` 条；`200` 重置 `sel=0, scroll=0` 返回 `200`；`300/310/210` 原样返回；`400+r` 设 `sel = scroll + r`（越界返回 0）并 `scroll_for` 保可见，返回 `400+r`；其它返回 `0`。
- `draw`：`items` 必须是**显示顺序**（调用方先 `notify.newest_first(names_items)`）；`sel` = 绝对索引（`scroll..scroll+5` 之一，`-1` 无选中）；`hover` = `hit()` 得到的 id（或 -1）；内部用 `tidebar.bridge.Win.unix_now()/local_minutes()` + `notify.tz_offset_min/relative_time_tz` 计算相对时间。
- 纯几何/状态辅助（可单测）：`inner_w()`, `row_top(r)`, `x_cx()`, `x_cy(r)`, `badge_cx()`, `badge_cy(r)`, `close_hit(x,y)`, `clear_all_hit(x,y)`, `row_x_hit(r,x,y)`, `btn1_id(status,count)`, `btn2_id(status,count)`, `shows_request(status,count)`, `shows_settings(status,count)`, `badge_text(count)`, `with_alpha(argb, alpha)`。
- 测试：10 条 `test "panel_notify ..."`（常量/边界、页眉 hit、行 hit/×、空态分支与按钮、click 状态与动作、滚动保可见、hit/click 一致、徽标与行标签截断、显示顺序/颜色、样例相对时间与首字母）。

## 5. 接入 `main.blood` 的步骤（Wave 2.5，由 integrator 实施）

1. **面板 id / 尺寸**：`panel_id = 11`（`10` 留给托盘岛/弹层，`1..9` 已用）；进入时
   ```blood
   panel_id = 11
   panel_w = tidebar.panel_notify.W
   panel_h = tidebar.panel_notify.H
   prev_on = false
   ov_on = false
   nt_sel = 0
   nt_scroll = 0
   nt_status = tidebar.bridge_notify.Native.status()
   nt_after = tidebar.bridge_notify.Native.poll()   // ~180-420 ms, once on open
   nt_items = ...                                    // 见下方读取循环
   repaint = true
   tidebar.bridge.Win.set_key_mode(1)               // 如需 Esc/方向键，同 clipboard panel
   ```
2. **读取条目**（一次性 4 次 FFI/条，n ≤ 32）：
   ```blood
   let nt_names: Vec<tidebar.notify.NotifyItem> = Vec.new()
   let i: i32 = 0
   while i < nt_after {
       let ab = std.bytes.Bytes.zeroed(512)
       let an = tidebar.bridge_notify.Native.app(i, mut ab)
       let tb = std.bytes.Bytes.zeroed(1024)
       let tn = tidebar.bridge_notify.Native.title(i, mut tb)
       let bb = std.bytes.Bytes.zeroed(2048)
       let bn = tidebar.bridge_notify.Native.body(i, mut bb)
       nt_names.push(tidebar.notify.NotifyItem {
           app: if an > 0 { std.text.from_utf8_lossy(ab.view_range(0, an.to_u64())) } else { "" },
           title: if tn > 0 { std.text.from_utf8_lossy(tb.view_range(0, tn.to_u64())) } else { "" },
           body: if bn > 0 { std.text.from_utf8_lossy(bb.view_range(0, bn.to_u64())) } else { "" },
           time_ms: tidebar.bridge_notify.Native.time_ms(i),
       })
       i += 1
   }
   let nt_order = tidebar.notify.newest_first(nt_names)   // Vec<i32> 显示顺序
   ```
   显示/命中统一用显示槽位 `s` ↔ 绝对缓存索引 `idx = nt_order[s]`；**注意**：`hit`/`click` 的 `400+r`/`100+r` 里的 `scroll + r` 是**显示槽位**，宿主收到 id 后先 `slot = nt_scroll + (id % 100)`，再 `idx = nt_order[slot]`，再 `clear_one(idx)`；`draw` 前把 `nt_names` 按 `nt_order` 重排成 `nt_items`（或直接用 `nt_items` 向量 + `nt_order` 重映射）。
3. **cmd / 菜单**：`comp_host.cpp`（§2059 之后）追加 `AppendMenuW(mpn, MF_STRING, 291, L"通知中心");`；`main.blood` 的 cmd 分发（§289 分支之后）增加 `else if cmd == 291 { ... }` 进入面板（代码同上）；`290` 留给托盘。
4. **draw**（`pf.active` 分支 §2753 附近）：`else if panel_id == 11 { tidebar.panel_notify.draw(pf.rect.x, pf.rect.y, p, nt_status, nt_items, nt_sel, nt_scroll, nt_hover) }`（`nt_hover` 可由 `hover_x`/指针位置 + `panel_notify.hit` 算出，或传 -1）。
5. **点击**（`ev.kind == 1 && in_panel`）：
   ```blood
   let nid = tidebar.panel_notify.hit(ev.x - pf_ev.rect.x, ev.y - pf_ev.rect.y, nt_status, nt_items.len().to_i32(), nt_scroll)
   if nid >= 0 {
       let act = tidebar.panel_notify.click(nid, nt_status, nt_items.len().to_i32(), mut nt_sel, mut nt_scroll)
       if act == 200 { let _ = tidebar.bridge_notify.Native.clear_all(); nt_sel = 0; nt_scroll = 0; /* re-poll */ }
       else if act >= 100 && act < 106 { let idx = nt_order[(nt_scroll + (act - 100)).to_u64()]; let _ = tidebar.bridge_notify.Native.clear_one(idx); /* re-poll */ }
       else if act == 300 { /* 见 6 */ }
       else if act == 310 { let _ = tidebar.bridge_notify.Native.open_settings() }
       else if act == 210 { panel_id = 0 }
       else if act >= 400 && act < 406 { /* 可选：聚焦该 app 或 no-op */ }
       // clear_one / clear_all 后重新 poll（~180 ms）并重读条目、clamp nt_sel/nt_scroll
       repaint = true
   }
   ```
   键盘（可选，参考 clipboard panel）：`vk==38/40` 用 `notify.move_sel(nt_sel, ±1, n)` + `notify.scroll_for`；`vk==46`(Delete) 清当前选中；`vk==13` 打开应用/no-op；Esc 已有通用关闭。
6. **授权流程（status == Unspecified，点击 300）**：先 `let r0 = bridge_notify.Native.request_access()`；若 `r0 == 0`（对话框已弹出）→ 不要立刻重试：记录 `nt_req_pending = true` 与时间戳，在事件循环里以 **≥250 ms 间隔**轮询 `request_access()` 直到返回非 0（1/2/3/-1），随后刷新 `nt_status = status()`，若 1 则 `poll()` 条目；非 0 时清除 pending。禁止在 `poll`/draw 里自动调用 `request_access()`（避免反复弹窗）。返回 `3` 表示用户关掉对话框仍未授权：UI 保持 Unspecified 视图即可。
7. **status 缓存**：每次打开面板时读一次 `status()`（<1 ms）；`request_access` 完成后、`poll()` 后读一次；其余时间用缓存 `nt_status`。`status == -1` 时 `poll()` 返回 0（不会抛异常），显示 Unavailable 空态。
8. **尺寸期望**：`tools/verify-panels.py` 若含面板尺寸断言，为通知面板新增 `(460, 500)`（surface 11 由 `layout.panel_frame(..., panel_w, panel_h, ...)` 得出；`set_surface(11, prect...)` 现有逻辑对任何 panel_id 通用）。集成后由 integrator 补 `docs/verify/m2/notify-panel-*.png` 截图。
9. **（可选）异步优化**：`poll()` 同步 ~180 ms、首次 ~420 ms；若不能接受打开面板时的一次短阻塞，可后续在 `notify_host.cpp` 增加"后台线程轮询 + `tb_notify_ready()` 标志"（WinRT MTA 线程独立 `init_apartment`，缓存已有 `SRWLOCK`，改动局限本 TU）。当前实现按 contract 保持同步。

## 6. 隐私说明

- 通知 app 名/标题/正文仅存于 `win/notify_host.cpp` 进程内 `Entry` 缓存（上限 32 条）与 `main.blood` 面板内存；不写盘、不写日志、不写 `settings.json`、不上传。
- `tools/notify_probe.cpp` 与 `verify-notify.py` 只输出 app 名、标题前 20 码点、Unix 毫秒、通知 id、字段字节长度；从不输出正文文本；verify 脚本另有断言确保日志中不出现 `body=` 文本字段。
- 日志 `docs/verify/m2/verify-notify.log` 含本机通知的 app 名与标题前 20 字（用户本机验证产物，与 `verify-tray.log` 同类；`.gitignore` 的 `*.log` 使其不入 git）。

## 7. 未验证项 / 已知限制（诚实声明）

| 项 | 状态 |
|---|---|
| `GetAccessStatus()==Unspecified` 的首次授权弹窗流程（`RequestAccessAsync` → 系统对话框 → Allow/Deny） | **未实机验证**：本机已是 `Allowed`。`tb_notify_request_access()` 的三态机（0 进行中 / 1 / 2 / 3 未改 / -1 失败）已实现且幂等（进行中不重复发起），但弹窗 UI、超时、用户取消后的返回值未在真实 Unspecified 会话上跑过。 |
| `Denied` 状态行为 | 未实机观测（代码按 `status != 1 → poll 清空返回 0` 处理，空态显示 310 按钮）。 |
| `tb_notify_clear_one` / `clear_all` | **未实机调用**（避免改动用户 Action Center；探针不提供该子命令）。签名按 SDK 10.0.26100.0 同步 `RemoveNotification`/`ClearNotifications` 实现，成功判据 = 未抛异常且缓存条目移除；实际移除效果需集成后手测。 |
| `tb_notify_open_settings` | 实现为 `ShellExecuteW("ms-settings:notifications")`；未实机调用（避免弹设置窗口打扰并行 GUI 验证）。 |
| Toast 文本覆盖 | 仅 `ToastGeneric` binding 的 `GetTextElements()`（元素 0 = title，其余空格连接 = body）；图片、按钮、进度条、旧式模板正文不可得；某些 toast 正文只有空白（观测到 `\n\t\t\t`）。 |
| 应用身份 | 用 `AppInfo().DisplayInfo().DisplayName()`（本地化显示名）；UWP 可能显示包显示名；无图标位图（用首字母圆标 + 颜色）。 |
| 行点击（400..405）"打开应用" | 面板只返回 id；宿主打开/聚焦对应 app 的动作未实现（当前建议 no-op，诚实不承诺）。 |
| 实时更新 | 未订阅 `NotificationChanged`；刷新只在打开面板 / 清除后 `poll()`（节流由调用方保证）。新通知在面板已开期间不会自动出现。 |
| WinRT 线程模型 | 假设 UI 线程已/可 `init_apartment(multi_threaded)`（与 `media.cpp` 相同）；未测试 STA 调用（`RPC_E_CHANGED_MODE` 被吞，理论可用）。 |
| `verify-notify.py` 依赖 MSVC | 探测 exe 用 MSVC `cl` + SDK cppwinrt 编译（MinGW 不可）；脚本自动定位 `vswhere`/BuildTools `vcvars64.bat` 与 `Windows Kits\10\Include\10.0.*\cppwinrt`，找不到即 FAIL 并说明。 |
| 面板截图 / 实机布局 | 未接线故未截图；布局像素级外观待 Wave 2.5 集成截图验证（几何/命中/截断由单测覆盖）。 |
