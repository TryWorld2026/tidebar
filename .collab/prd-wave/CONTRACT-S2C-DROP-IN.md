# CONTRACT-S2C-DROP-IN — 桌面文件拖入接收 TU（非破坏性子类化）+ 拖入路由模型

作者：S2（worker `s2-clip-session`，后续任务 `task_274a419f3afb` / dispatch `ctx_075195dc6e49`）
基线：`main` @ `8bdd81d`（已 merge S2 / S2b / S6 文件与其它 wave；`main.blood`/`package.blood` 仍未套用各契约的宿主补丁）。
本任务**只新增 4 个文件**，未改任何现有文件、未 push、未 merge main、未启动 `tidebar.exe`、未做真实鼠标拖拽（测试通过真实 Windows `WM_DROPFILES` 消息协议完成，fixture 窗口从不显示/激活/抢焦点）。

## 0. 交付文件与验证结果

| 文件 | 说明 |
|---|---|
| `win/drop_target.cpp` | 独立 C++20 TU，纯 Win32 `shell32`/`user32`，无 `native.h`；`SetWindowLongPtrW(GWLP_WNDPROC)` 非破坏性子类化 Tidebar 主窗口，只消费 `WM_DROPFILES`，其余消息 `CallWindowProcW` 转发；`WM_NCDESTROY` 自动清原 proc；导出 `tb_dt_*` |
| `src/drop_target_bridge.blood` | `namespace tidebar.bridge_dt`，`extern service Native`（服务名 `tidebar.bridge_dt.Native`） |
| `src/drop_route.blood` | `namespace tidebar.drop_route`：`RoutePlan`/`plan_for_paths`/`plan_default`/`to_newline_list`，纯决策零 bridge 依赖；**13 条测试** |
| `tools/verify-drop-target.py` | 实协议验证：编译 `win/drop_target.cpp` + 内嵌隐藏窗口 fixture；Python `ctypes` `GlobalAlloc` + `DROPFILES`(20 字节、`fWide=1`) + 双 NUL 结尾 UTF-16LE 路径列表，`PostMessageW(hwnd, WM_DROPFILES, hdrop, 0)`；断言 seq/count/paths/坐标/attach 幂等/detach 后不再接收 |

已跑验证（无 GUI、无真实拖拽、不抢焦点）：

- `blood check` → `ok: check`
- `blood test -k drop_route` → `13/13 passed`
- `python tools/verify-drop-target.py` → **`drop_target 23/23 PASS`**（exit 0）。关键实测输出：
  - `READY hwnd=... attach=1,1`（重复 attach 幂等）
  - `INIT seq=0 count=0`
  - 发送 `["C:\\Users\\Test\\我的 文件.txt", "D:\\Data\\photo.png"]` 坐标 (640, 360) → `STATE1 seq=1 count=2 x=640.0 y=360.0`，两条 UTF-8 字节完全一致，越界索引与 0 容量缓冲返回 `-1`
  - `tb_dt_detach` → `DETACH ret=1`；再发 HDROP 后 `STATE2 seq=1 count=2`（原 WndProc 已恢复，不再接收但缓存保留）
- 契约补丁自检（临时副本，非工作树）：
  - 仅 `CONTRACT-S6` Stash 宿主补丁 + 本契约 → `blood check` **ok**
  - `CONTRACT-S2-CLIP` + `CONTRACT-S2B-DRAG` + `CONTRACT-S6` + 本契约 全部叠加 → `blood check` **ok**
  - 注：套用 `CONTRACT-S6` §1.5 面板 14 片段时，`let picked = if ... { slot_item(...) } else { Option.None }` 需补显式类型 `let picked: Option<tidebar.stash.StashItem> = ...`，否则 `blood check` 报 `type_argument`（S6 原文片段在本次 scratch 中按此修正后通过；供 integrator 参考）。
- clang++ `-std=c++20 -O2 -fsyntax-only -Wall -Wextra win/drop_target.cpp`（MinGW 目标）与 `--target=x86_64-pc-windows-msvc -DNDEBUG -DWINRT_LEAN_AND_MEAN` 均通过。
- 全量 `blood test` → `699/699 passed, 0 failed`（2026-12-29，工作树）

## 1. 固定契约

### 1.1 `win/drop_target.cpp` → `tidebar.bridge_dt.Native`（`src/drop_target_bridge.blood`）

| Blood 声明 | C 符号 | 行为 |
|---|---|---|
| `fn attach(hwnd_addr: u64) -> i32` | `int32_t tb_dt_attach(uint64_t)` | 对 `hwnd_addr` 子类化（保存原 WndProc）、`DragAcceptFiles(hwnd, TRUE)`、`ChangeWindowMessageFilterEx` 放行 `WM_DROPFILES` 与 `WM_COPYGLOBALDATA(0x0049)`（失败忽略）。同一窗口重复调用幂等返回 1；非法窗口/失败返回 0 |
| `fn attach_found() -> i32` | `int32_t tb_dt_attach_found(void)` | `FindWindowW(L"TidebarGlassWnd", L"Tidebar")`（失败回退按类名）找到主窗口并 `attach`；**零 main HWND 依赖**，成功 1 / 未找到 0 |
| `fn detach(hwnd_addr: u64) -> i32` | `int32_t tb_dt_detach(uint64_t)` | 仅当当前挂着 `dt_proc` 时恢复原 WndProc 并 `DragAcceptFiles(hwnd, FALSE)`；幂等，恒返回 1 |
| `fn seq() -> i32` | `int32_t tb_dt_seq(void)` | 每收到一批含 ≥1 条路径的 `WM_DROPFILES` 自增 1（初始 0；空批次不增） |
| `fn count() -> i32` | `int32_t tb_dt_count(void)` | 最近一批路径条数 |
| `fn path(i: i32, mut out: [u8]) -> i32` | `int32_t tb_dt_path(int32_t, uint8_t*, size_t)` | 第 i 条路径 UTF-8 写入 out（无 NUL），返回字节数；索引非法或 cap 不足返回 -1 |
| `fn x() -> f32` / `fn y() -> f32` | `float tb_dt_x(void)` / `tb_dt_y(void)` | 最近拖放点，**屏幕物理像素**（`DragQueryPoint` / `DROPFILES.pt` 原值；由 `DragQueryPoint` 实测等于构造的 pt） |

实现要点：`WM_DROPFILES` 中 `wParam` 是 `HDROP`；`DragQueryFileW(hd, 0xFFFFFFFF, nullptr, 0)` 取数量、逐条 `DragQueryFileW` 取宽串→UTF-8、`DragQueryPoint` 取坐标、无论成功与否都 `DragFinish(hd)` 释放；非空批次在互斥锁下替换缓存并 `InterlockedIncrement` seq。`WM_NCDESTROY` 清空 `g_old_proc`/`g_attached` 后转发原 proc，窗口销毁后不会悬挂调用。单窗口 attach；attach 到另一窗口会先 detach 旧窗口。无文件读写/剪贴板/输入注入。

### 1.2 `tidebar.drop_route`（`src/drop_route.blood`）

- 常量：`TARGET_STASH=1`（加入 Stash 暂存架）、`TARGET_CLIP=2`（加入剪贴板历史）、`TARGET_IGNORE=3`（空输入忽略）。
- `RoutePlan { target: i32, paths: Vec<str>, note: str }`（不可 Copy）。
- `plan_for_paths(paths: Vec<str>, drop_on_stash: bool) -> RoutePlan`：
  - 先清洗：两端 `std.text.trim`、去空项、去完全重复（首次出现保留；不区分大小写不去重），内部空格与中文/Emoji/UNC 原样保留；
  - `drop_on_stash == true` → `TARGET_STASH`，`note = "已暂存 N 项"`；
  - `drop_on_stash == false` → `TARGET_CLIP`，`note = "已加入剪贴板历史 · N 项"`；
  - 清洗后为空 → `TARGET_IGNORE`，`paths` 空，`note = "没有可加入的路径"`。
- `plan_default(paths)`：等价 `plan_for_paths(paths, true)`（Stash 为 Dock 默认投放架）。
- `to_newline_list(paths) -> str`：同样清洗后以 `\n` 连接（空则 `""`），可直接喂 `tidebar.clipboard.add_files`；Stash 逐条 `stash_add`（每条路径单独一项）。
- 纯函数、零 extern service，`blood test -k drop_route` 13/13。

## 2. `package.blood` 补丁（S2c 未改 package.blood）

`c_sources` 末尾追加 `"win/drop_target.cpp"`；`shell32`/`user32` 已在 `libs`，**无需新增库**，无新 GUID/uuid 依赖：

```diff
-                "win/notify_host.cpp"]
+                "win/notify_host.cpp", "win/drop_target.cpp"]
```

若已合入 S2 / S2b 的 c_sources 补丁，按同样方式在现有数组尾部追加：

```diff
-                "win/notify_host.cpp", "win/clip_paste.cpp", "win/drag_out.cpp"]
+                "win/notify_host.cpp", "win/clip_paste.cpp", "win/drag_out.cpp", "win/drop_target.cpp"]
```

## 3. `src/main.blood` 精确补丁（基于 `8bdd81d` 锚点；已与 S2/S2b/S6 补丁叠加验证）

> `main.blood` 的 `provide` 链与 `needs` 已有多人改动，**不要整段覆盖**；下面 3.1 的嵌套写法对任意现有深度都成立（只需找到最深层 `return run_app()` 那一行）。
> 本补丁的 3.5/3.7 要求 `CONTRACT-S6-STASH-SHOT.md` §1.2–1.6 已合入（`stash_load/stash_save` 助手与 `sa_stash`/`sa_scroll`/`sa_hover` 状态）。

### 3.1 `main()` 的 `provide` 链：只包裹最深层 `return run_app()`

**当前基线（最深为 `bridge_notify.Native`）**：

```diff
                                                             provide { tidebar.bridge_notify.Native } {
-                                                                return run_app()
+                                                                provide { tidebar.bridge_dt.Native } {
+                                                                    return run_app()
+                                                                }
                                                             }
```

**若已合入 S2/S2b（最深已是 `bridge_clip_paste.Native` 或 `bridge_drag.Native`）**：保持别人的 `provide` 不动，只把最深的 `return run_app()` 再包一层，例如：

```blood
                                                                provide { tidebar.bridge_drag.Native } {
                                                                    provide { tidebar.bridge_dt.Native } {
                                                                        return run_app()
                                                                    }
                                                                }
```

（等价规则：找到 `return run_app()` 行，设其缩进为 `I`，改为三行：`I + "provide { tidebar.bridge_dt.Native } {"`、`I + "    return run_app()"`、`I + "}"`。）

### 3.2 `run_app` 的 `needs`：在结尾 `} {` 前追加 `, tidebar.bridge_dt.Native`

```diff
-priv fn run_app() -> u8 needs { tidebar.bridge.Win, std.sys.Env, std.mem.Arena, std.sys.Fs, tidebar.bridge_launcher.Native, tidebar.bridge_keys.Native, tidebar.bridge_clip.Native, tidebar.bridge_sysext.Native, tidebar.bridge_media.Native, tidebar.bridge_img.Native, tidebar.bridge_shot.Native, tidebar.bridge_wp.Native, tidebar.bridge_surv.Native, tidebar.bridge_sw.Native, tidebar.bridge_tray.Native, tidebar.bridge_notify.Native } {
+priv fn run_app() -> u8 needs { tidebar.bridge.Win, std.sys.Env, std.mem.Arena, std.sys.Fs, tidebar.bridge_launcher.Native, tidebar.bridge_keys.Native, tidebar.bridge_clip.Native, tidebar.bridge_sysext.Native, tidebar.bridge_media.Native, tidebar.bridge_img.Native, tidebar.bridge_shot.Native, tidebar.bridge_wp.Native, tidebar.bridge_surv.Native, tidebar.bridge_sw.Native, tidebar.bridge_tray.Native, tidebar.bridge_notify.Native, tidebar.bridge_dt.Native } {
```

（若已含 `bridge_clip_paste.Native` / `bridge_drag.Native`，在现有列表末尾再加 `, tidebar.bridge_dt.Native` 即可。）

### 3.3 启动时 attach（`Win.init` 成功之后、`set_middle_mode` 之前，约 1150 行）

此时 `tb_init()` 已创建好 `TidebarGlassWnd`/`Tidebar` 主窗口，`attach_found()` 直接按类名/标题找到它并子类化；无需 comp_host 提供 HWND getter：

```diff
     let init_rc = tidebar.bridge.Win.init(init_w, sp.pill_h + pady * 2.0)
     if init_rc <= 0 {
         return 1
     }
+    // C-09/X-05: accept files dropped onto the Dock. attach_found() finds the main window
+    // by class "TidebarGlassWnd" / title "Tidebar" and subclasses it without touching comp_host.
+    let _ = tidebar.bridge_dt.Native.attach_found()
     tidebar.bridge.Win.set_middle_mode(middle_mode)
```

### 3.4 状态变量（S6 §1.3 的 `let sa_hover: i32 = -1` 之后）

```diff
     let sa_stash = stash_load()
     let sa_scroll: i32 = 0
     let sa_hover: i32 = -1
+    let dt_seq: i32 = 0
```

### 3.5 主循环轮询 drop-in（插在 `// Global hotkeys: Win tap -> start menu, Win+V -> clipboard panel.` 之前，约 1424 行）

每 tick 读 `seq()`；变化时读出 `count()`/`path(i)` 组成 `Vec<str>`，交给 `drop_route.plan_for_paths(dt_paths, panel_id == 14)`：**Stash 面板打开（`panel_id == 14`）时全部路径逐条 `stash_add` 并 `stash_save(sa_stash)` 落盘 `%APPDATA%\Tidebar\stash.json`**；否则打包 `to_newline_list` 调 `tidebar.clipboard.add_files(mut cl_hist, dnl, "拖入", mins)` 进入剪贴板历史。任何目标都不阻塞主循环，`repaint = true`。

```diff
+        // C-09/X-05 drop-in (WM_DROPFILES): win/drop_target.cpp caches each batch and bumps
+        // seq(); poll it here, route via drop_route (Stash panel open -> Stash shelf,
+        // otherwise clipboard history), persist Stash and repaint.
+        let dt_s = tidebar.bridge_dt.Native.seq()
+        if dt_s != dt_seq {
+            dt_seq = dt_s
+            let dt_c = tidebar.bridge_dt.Native.count()
+            let dt_paths: Vec<str> = Vec.new()
+            let dti: i32 = 0
+            while dti < dt_c {
+                let dtb = std.bytes.Bytes.zeroed(2048)
+                let dtn = tidebar.bridge_dt.Native.path(dti, mut dtb)
+                if dtn > 0 {
+                    dt_paths.push(std.text.from_utf8_lossy(dtb.view_range(0, dtn.to_u64())))
+                }
+                dti += 1
+            }
+            let dt_plan = tidebar.drop_route.plan_for_paths(dt_paths, panel_id == 14)
+            if dt_plan.target == tidebar.drop_route.TARGET_STASH {
+                let dpi: u64 = 0
+                while dpi < dt_plan.paths.len() {
+                    let spp = dt_plan.paths[dpi].clone()
+                    let spk = tidebar.stash.stash_kind_of_path(spp)
+                    let _ = tidebar.stash.stash_add(mut sa_stash, spk, "", spp, mins)
+                    dpi += 1
+                }
+                stash_save(sa_stash)
+                sa_scroll = 0
+                sa_hover = -1
+                repaint = true
+            } else if dt_plan.target == tidebar.drop_route.TARGET_CLIP {
+                let dnl = tidebar.drop_route.to_newline_list(dt_plan.paths)
+                if std.text.len(dnl) > 0 {
+                    let _ = tidebar.clipboard.add_files(mut cl_hist, dnl, "拖入", mins)
+                    if panel_id == 3 {
+                        cl_sel = 0
+                        cl_scroll = 0
+                    }
+                    repaint = true
+                }
+            }
+        }
+
         // Global hotkeys: Win tap -> start menu, Win+V -> clipboard panel.
```

> 依赖说明：`stash_save` / `stash_load` / `sa_stash` / `sa_scroll` / `sa_hover` 来自 `CONTRACT-S6-STASH-SHOT.md` §1.2–1.3；`cl_hist` 为现有剪贴板历史；`cl_sel`/`cl_scroll` 为现有剪贴板面板状态；`mins` 为现有分钟戳。若暂未合入 S6 主补丁，可只保留 `TARGET_CLIP` 分支，把 `TARGET_STASH` 分支替换为 `clipboard.add_files` 或在 S6 合入后再启用（`drop_on_stash` 传 `false` 即可全走剪贴板历史）。
> 坐标 `bridge_dt.Native.x()/y()` 为屏幕物理像素，本路由按“Stash 面板是否打开”决定目标、不依赖坐标；如未来想做 Dock 上的 Stash 热区，可用 `(x, y)` 除以窗口 DPI scale 后与面板矩形比较，再传给 `plan_for_paths(..., drop_on_stash)`。

### 3.6 Stash 面板空态提示改为真实（`CONTRACT-S6` §1.6 的 `drop_ready` 参数 `false` → `true`）

S6 原注释写明 `drop_ready = false` 是因为没有 WM_DROPFILES 桥；S2c 已接线，改为 `true` 后空态会如实显示「把文件或文字拖到这里暂存」：

```diff
-                    tidebar.panel_stash.draw(pf_vis.rect.x, pf_vis.rect.y, p, sa_stash, sa_scroll, sa_hover, false)
+                    tidebar.panel_stash.draw(pf_vis.rect.x, pf_vis.rect.y, p, sa_stash, sa_scroll, sa_hover, true)
```

> 若 S6 §1.6 尚未合入，新增该 `pan_vis == 14` 绘制分派时直接传 `true`；若 S6 已合入，仅改这一个布尔值。

### 3.7 退出清理

无需显式 `detach`：`tb_close()` 销毁主窗口时 `WM_NCDESTROY` 已自动清空 `g_old_proc`/`g_attached`（见 `win/drop_target.cpp`），窗口销毁后不会悬挂调用原 proc；主循环退出处不需要额外代码。

## 4. 验收清单（Hub/lead 实机，安静环境）

1. `blood check` 通过；`blood test -k drop_route` 13/13；`python tools/verify-drop-target.py` → `drop_target 23/23 PASS`；全量 `blood test` 绿。
2. 构建成功且无新增第三方 DLL（`win/drop_target.cpp` 只用 `shell32`/`user32` 既有导入：`SetWindowLongPtrW`/`CallWindowProcW`/`DragAcceptFiles`/`DragQueryFileW`/`DragQueryPoint`/`DragFinish`/`ChangeWindowMessageFilterEx`/`FindWindowW`/`IsWindow`）。
3. 实机（只读/可回滚：在临时目录放 2 个测试文件，验收后删除）：
   - 打开 Stash 面板（菜单 312 或 `cmd == 312`）→ 从资源管理器拖 2 个文件（含中文/空格名）到 Dock 上松手：`stash.json`（`%APPDATA%\Tidebar\stash.json`）出现 2 条记录（图片为 `kind=4`、普通文件 `kind=1`、目录 `kind=2`），面板列表刷新，空态提示不再出现；重启后仍在（持久化）。
   - 关闭 Stash 面板（Dock 上无面板或其它面板）→ 从资源管理器拖 1 个文件到 Dock：剪贴板面板（`Win+V`）出现 `KIND_FILES` 条目，文本为路径，可继续按 S2b 拖出/复制。
   - 拖放一个目录：Stash 中出现“文件夹”类型条目（`stash_kind_of_path` 依据无扩展名路径判定）。
   - 管理员权限的资源管理器向非提权 Tidebar 投放：本 TU 已调用 `ChangeWindowMessageFilterEx(WM_DROPFILES / WM_COPYGLOBALDATA, ALLOW)`；若仍被系统拦截则属已知 UIPI 边界（不崩溃）。
   - 拖放时窗口不抢焦点、不崩溃；`verify-panels.py` 等既有门禁不受影响（attach 只多子类化，非 drop 消息原样转发）。

## 5. 已知边界与诚实说明

- **仅文件/目录（CF_HDROP）拖入**：`WM_DROPFILES` 只承载文件列表；从浏览器/编辑器拖来的纯文本（`CF_UNICODETEXT`，无 HDROP）不会触发 `WM_DROPFILES`——需要未来实现 OLE `IDropTarget`（`RegisterDragDrop` + `IDropTarget::Drop` 读取 `CF_UNICODETEXT`），不在 S2c 范围；`drop_route.plan_for_paths` 已按通用路径列表设计，未来文本可复用 `TARGET_STASH`。
- **整窗接收、无热区坐标判定**：`DragAcceptFiles` 挂在 Dock 主窗口（栏 + 面板同一 HWND），整个窗口都接收拖放；路由仅用 `panel_id == 14` 判断是否进 Stash，不按拖放点 `(x, y)` 做 Dock 上的 Stash 热区命中（坐标已缓存为屏幕物理像素供未来使用）。
- **轮询延迟**：主循环每 tick 查 `seq()`；空闲 `wait_event` 最长约 250ms，拖入后最迟约 0.3s 内反映（面板打开时为 50ms）。不阻塞、不丢批（seq 每次都自增，缓存保留最近一批）。
- **长路径**：`tb_dt_path` 需要缓冲 ≥ 路径 UTF-8 字节数（契约代码用 2048 字节，覆盖所有常规 `MAX_PATH`=260 路径，含中文最坏约 780 字节）；超长扩展路径会返回 -1 并被跳过，不会崩。
- **同名/重复**：一批内完全相同的路径去重；`stash_add` 自身按 kind+payload 去重；剪贴板 `add_files` 仅连续去重——与现有模型一致。
- **未实机拖拽**：按铁律（非 Hub 禁止真实鼠标拖拽/GUI），本任务以真实 `WM_DROPFILES` 消息协议 + 隐藏窗口 fixture 自动化验证；真实资源管理器拖拽待 Hub 按 §4 验收。

## 6. 资源与冲突检查

- 未新增 `panel_id` / 菜单 `cmd` / surface；不触碰 `comp_host.cpp`、`input.cpp`、`native.h`、`bridge.blood`、`package.blood`（补丁由 integrator 合入）。
- 子类化只保留一个 `g_old_proc`/`g_attached`（单主窗口）；多个 worker 若都改 `main.blood`，本契约只新增独立状态变量 `dt_seq` 与独立块，不重命名/不覆盖现有符号。
- 命名前缀：C ABI `tb_dt_*`（`package.blood` 的 `symbols: ["tb_*"]` 已覆盖）；Blood 模块 `tidebar.drop_route` / `tidebar.bridge_dt`，无冲突。

## 7. 交付记录

- 分支：`TryWorld2026/s2-clip-session`，commit `37fc004` —— 只含 4 个新文件：`win/drop_target.cpp`、`src/drop_target_bridge.blood`、`src/drop_route.blood`、`tools/verify-drop-target.py`（未改任何现有文件；未 push / 未 merge main）。
- 验证：`blood check` ok；`blood test -k drop_route` 13/13；`python tools/verify-drop-target.py` → `drop_target 23/23 PASS`；全量 `blood test` → `699/699 passed, 0 failed`；clang++ MinGW/MSVC 目标语法检查均通过；S6+S2c 与 S2+S2b+S6+S2c 契约补丁在临时副本均 `blood check` ok。
- 剩余：integrator 合入 §2/§3 补丁（package.blood + main.blood + S6 draw `drop_ready=true`），随后 Hub 按 §4 实机验收。
