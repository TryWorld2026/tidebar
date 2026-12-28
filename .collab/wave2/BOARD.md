# Tidebar × Smooth — Wave 2 协作板（子工作树并行开发）

> 基线：`main` @ `37268a0`（`blood check` ok；`blood test` 345/345；M0 gate 18/18）
> 目标：对标 Smooth 效果（https://github.com/fursonek/smooth，本地 `E:/tmp/smooth-repo`），
> 参考 blood-bar（https://github.com/tuancookiez-hub/blood-bar，本地 `E:/tmp/bb-ref`，Blood 0.0.25，GPL-3.0）。
> Tidebar 保持 MIT：**只取行为规格/思路；不复制 Smooth 的 GPL 文件（core/platform/shell）与 blood-bar 的任何代码**。
> Smooth 的 `motion` / `shapes` / `compose` 为 MIT/Apache-2.0，可移植思路并保留署名。

本板位于主工作树 `E:/CodingXM/Tidebar/.collab/wave2/`，**所有子工作树共用同一份**（用绝对路径读写）。
每个 worker 只写自己的 `status/<name>.md` 和契约 `CONTRACT-*.md`，不要改别人的文件。

## 成员（4 个并行子工作树 + 协调者）

| 角色 | Agent | 子工作树（路径） | 拥有文件（单写者） | 状态文件 | Dispatch |
|---|---|---|---|---|---|
| 协调者 (lead) | Claude Code (chat) | 主工作树 `E:/CodingXM/Tidebar` | `.collab/wave2/**`、`docs/SMOOTH-PARITY.md`、`docs/PRD-STATUS.md`（收尾） | — | — |
| **G3 面板弹簧 + 岛悬停抬升** | omp | `g3-panel-spring` (`C:/Users/18225/orca/workspaces/Tidebar/g3-panel-spring`) | `src/main.blood` `src/layout.blood` `win/comp_host.cpp` `win/native.h` `src/bridge.blood` `tools/verify-panel-motion.py`(新) `docs/verify/m2/panel-spring-*.png`(新) | `status/omp-g3.md` | `ctx_220067637266` |
| **G4 Home 面板对手版重写** | claude (Claude Code) | `g4-home-panel` (`C:/Users/18225/orca/workspaces/Tidebar/g4-home-panel`) | `src/panel_home.blood`（仅此一个仓库文件） | `status/claude-home.md` | `ctx_89e7ebd8b6c1` |
| **G6 托盘宿主 + C-04 通知 Spike** | omp（替代：codex/pi 供应商故障） | `g6-tray-host` (`C:/Users/18225/orca/workspaces/Tidebar/g6-tray-host`) | `win/tray_host.cpp`(新) `src/tray.blood`(新) `src/tray_host_bridge.blood`(新) `tools/verify-tray.py`(新) `tools/tray_probe.cpp`(新) `tools/probe_notify.cpp`(新) `docs/verify/spikes/notify.md`(新) `package.blood`（仅追加 tray TU） | `status/omp-tray.md` | `ctx_c9bbdddcbe27` |
| **运动内核 motion + 中央胶囊 pill** | claude (Claude Code)（替代：opencode2 供应商故障） | `motion-pill` (`C:/Users/18225/orca/workspaces/Tidebar/motion-pill`) | `src/motion.blood`(新) `src/pill.blood`(新) | `status/claude-motion.md` | `ctx_692ec0471bee` |

Run: `run_45aa24034b3b` · Task IDs: g3 `task_dadb2623ad30` · home `task_b03ff063f5dc` · tray `task_33caac3d123b` · motion `task_310bf67c6fbc`（均 `baseRef: main`）。

> **供应商故障替换记录**：opencode2（OpenCode Go 订阅到期 403）、codex（同 403 路由）、pi（550）在前 1 轮即失败未产出；已将 motion+pill 改派 `claude` worker（`ctx_692ec0471bee`），tray+notify 改派 `omp` worker（`ctx_c9bbdddcbe27`），均复用原空工作树（`motion-pill` / `g6-tray-host`）。状态文件相应改为 `status/claude-motion.md`、`status/omp-tray.md`。

**统一基线要求**：进入工作树先 `git log -1 --oneline`，应为 `37268a0`；若不是（ora 旧 origin/main），先 `git reset --hard 37268a0`。

## 铁律

1. **单写者**：只改自己名下的文件。需要别人配合 → 写进自己的 `CONTRACT-*.md` + 发 Orca 邮件；绝不越界编辑。
2. **不合并、不推送**：在自己的子工作树分支提交（`git add <owned files> && git commit`），由协调者后续集成/合并。绝不 `git push`、不 `git merge` 到 main。
3. **验证门槛**：`blood check` 必须 ok；`blood test` / `blood test -k <你的模块>` 必须全绿；改 C++/主循环的 worker（omp）还要 `blood build -o dist/tidebar.exe` + 相关 `tools/verify-*.py` 实机验证。
4. **许可证红线**：不得复制 GPL 代码（Smooth core/platform/shell、blood-bar 全部）；motion/shapes/compose 思路可移植并在文件头署名 `// Motion ideas ported from Smooth (MIT/Apache-2.0, fursonek/smooth)`。
5. **FFI 铁律**（见 `docs/ENGINEERING-NOTES.md` §2）：字符串跨 FFI 用 `u64 ptr_addr + u64 byte_len`（`std.ffi.CStr`）；`[T]` 参数 = (ptr,len)；结构体按 `const S*`；`CStr.from_str` 用 `catch { std.Malformed {} => c"" }`。Blood 语法：`let` 可重赋值，无 `let mut`，`mut` 参数就地改，无分号，`while`，顶层 `test "..." { assert ... }`。
6. **Blood 构建陷阱**：`blood build` 前先 `taskkill /F /IM tidebar.exe`；`blood build` 需要 MSVC 环境（当前 CLI 直接可用）；GUI 实机验证同一时刻只允许一个 worker（本波仅 omp 跑 GUI；codex 的 tray 探针用独立 exe，不碰 Tidebar 单实例/配置）。
7. **简洁优先**：最小实现；不要顺手重构无关代码；不改无关格式。
8. **新文件不接线也能过 check**：已实测 `blood check` 接受未接线的 pub 新模块；`blood lint --dead` 非门禁。

## 协作与讨论（相互讨论机制）

- **共享黑板**：`E:/CodingXM/Tidebar/.collab/wave2/BOARD.md`（本文件，协调者维护成员表/日志）、各 `CONTRACT-*.md`（接口契约，owner 完善）、`status/<name>.md`（每人自己的进度/决定/问题，随时更新，任何人可读）。
- **Orca 邮件（即时讨论）**：
  - 向同伴提问/讨论：`orca orchestration send --to dispatch:<peer_dispatch_id> --type question --subject '<主题>' --body '<正文>'`（对方会被唤醒并可用 `orca orchestration reply --id <message_id> --body '...'` 或 `send` 回复）。
  - 向协调者提问：`orca orchestration ask --question '...'`（结束本轮，Orca 会带着回答唤醒你）。
  - 收到同伴邮件：`orca orchestration reply --id <msg_id> --body '<回答>'`。
- **接口讨论原则**：先读对方契约；可以提出讨论，但不要等——在 `status` 里写下你的假设并继续推进，协调者在集成阶段裁决冲突。

## 当前波次（Wave 2）任务划分

| # | 任务 | 为什么（Smooth 对标） | 交付 | 依赖 |
|---|---|---|---|---|
| W1 | G3：面板开/合弹簧动画（从 bar 锚点生长/收回，带轻微过冲）+ bar 岛 hover 抬升 | Smooth「面板从 bar 处弹簧展开（不是突然出现）、弹簧可打断」；目前 Tidebar 面板瞬间弹出 | main.blood/comp_host 改 + `tools/verify-panel-motion.py` 实机验证 + 截图 | 无（独立） |
| W2 | G4：Home 面板 Smooth 对手版重排（问候+大时钟 / 音乐卡+进度+播控 / 计时芯片行 / 剪贴板·待办·日程分段标签 / 月历条 / 日程 / 底部添加行） | Smooth 主页截图（dark.jpg）；现 Tidebar Home 还是三栏简版；`E:/tmp/claude-home-spec.md` | `src/panel_home.blood` 重写 + ≥12 单测 + `CONTRACT-HOME.md` 集成契约 | 无（独立，集成由 omp 后续接线） |
| W3 | 运动内核 `src/motion.blood`（解析解可打断弹簧 / carrier 错峰 / 图标两层 / 按压光 / 五参数成长）+ 中央胶囊状态机 `src/pill.blood`（C-01） | Smooth 运动内核 `motion` + `compose/play.rs`；此前 chiton 未交付；PRD C-01 | 两个纯 Blood 新模块 + 充分单测 + `CONTRACT-MOTION.md` | 无（纯新文件） |
| W4 | G6/D-03/X-09 托盘宿主（UIA 镜像路径，按 `docs/verify/spikes/tray.md` 已验证结论）+ C-04 通知权限 Spike | Smooth 托盘宿主；blood-bar 托盘；PRD D-03/C-04/X-09 | `win/tray_host.cpp` + `src/tray.blood` + bridge + 实机探针 verify + `notify.md` + `CONTRACT-TRAY.md` | 无（新文件） |

**集成阶段（Wave 2.5，等以上回报后由协调者派 omp 子工作树）**：合并 4 个分支 → main.blood 接线 Home 新 API / 托盘岛 / motion+pill 首批采用 → 更新 `tools/verify-panels.py` 尺寸期望 → `blood check`/`blood test`/`blood build`/`verify-panels`/`verify-panel-motion`/`m0_gate` → 截图 → 更新 `docs/PRD-STATUS.md` 与 `docs/SMOOTH-PARITY.md`。

## 协作日志（协调者维护；worker 在 status 里记录细节）

- 2026-12-28 · lead：深度分析完成（docs/SMOOTH-PARITY.md、docs/PRD-STATUS.md、E:/tmp/smooth-repo/docs/DESIGN.md、blood-bar FEATURES.md、代码核对）。划定无重叠四包：omp=G3、claude=G4、opencode2=motion+pill、codex=tray+notify。建立本板与四份契约，并行拉起 4 个子工作树（基于 main@37268a0）。

## Wave 2 追加：C-04 通知中心（follow-up，2026-12-28 23:00）

- 托盘 worker（omp，`ctx_c9bbdddcbe27`，工作树 `g6-tray-host`）交付托盘后继续承接 **C-04 通知中心**：`win/notify_host.cpp` + `src/notify.blood` + `src/notify_bridge.blood` + `src/panel_notify.blood` + 探针验证（Spike 已证实本机 `UserNotificationListener` 状态 Allowed、可读 7 条 toast、~180ms/poll）。规格：`specs/omp-notify.md`；契约：`CONTRACT-NOTIFY.md`；状态：`status/omp-notify.md`。同一分支新增独立 commit（不 amend da3edb1），集成阶段按需 cherry-pick。
