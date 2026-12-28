你是 Tidebar PRD 冲刺的并行子工作树 worker（续作任务，沿用你当前工作树）。**Integration Pass 1 integrator 正在独占运行 Tidebar GUI 测试 —— 你绝对禁止运行 `tidebar.exe`、禁止 GUI verify、禁止 `taskkill`、禁止模拟鼠标/键盘到系统！** 验证只用 `blood check`、`blood test -k <你的模块>`（优先 -k，除非临时无冲突否则不跑全量血 test）以及纯内存/纯文件/纯注册的只读探针。
先在工作树 `git status` 确认干净后 `git merge main`（与最新 main 干净合并对齐）。
只改/新建分配给你的文件；绝不 push/merge main。共享契约/status 写主工作树绝对路径 `E:/CodingXM/Tidebar/.collab/prd-wave/...`。Blood：`let` 可重赋值、无 `let mut`、`mut` 参数、无分号、`while`、顶层 `test`；含 `str` 的 struct 不加 `@derive(Copy)`。

# B2b：PRD `X-04` 硬件音量键接管可选开关宿主（`win/volkey_hook.cpp`，默认关闭、实验性）+ 控制模型（`src/volkey_ctrl.blood`）
状态文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/status/b2b-volkey.md`
契约文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-X04-VOLKEY.md`

## 严格文件边界（只允许这些新文件；不改 `win/hotkeys.cpp`、`main.blood`、`package.blood` 等任何现有文件）
- 新建 `win/volkey_hook.cpp`（独立 C++20 TU：一个自包含的低层键盘钩子线程（参考你 Spike `tools/probe_volume_osd.cpp` 里写过的 WH_KEYBOARD_LL 线程+消息循环，以及 `win/hotkeys.cpp` 的修饰键/快速返回思想），纯 C ABI `tb_vk_*`，不 include `native.h`）
- 新建 `src/volkey_hook_bridge.blood`（namespace `tidebar.bridge_vk`，声明 `Native` 服务）
- 新建 `src/volkey_ctrl.blood`（namespace `tidebar.volkey_ctrl`：纯状态机/步进/节流/防残留模型 + ≥ 18 条测试）
- 新建 `tools/probe_volkey.py`（独立探针：验证编译链接 + **不真装全局钩子不真按音量键**的内部逻辑测试与线程启停零泄漏测试）
共享：`CONTRACT-X04-VOLKEY.md`、`status/b2b-volkey.md`（绝对路径写主工作树共享目录）。

## 设计原则（基于你自己的 Spike `docs/verify/spikes/vol-osd.md` 诚实结论：默认保留系统 OSD，音量键接管标实验性、**默认关闭**）
1. `win/volkey_hook.cpp`：
   - 钩子**默认未安装/未激活**（进程启动时绝不自动 `SetWindowsHookEx` 接管系统音量！）。
   - 当宿主显式调用 `tb_vk_set_enabled(on)`（参数 0/1）时：`on=1` 才在工作线程创建消息队列 + 安装 `WH_KEYBOARD_LL` 并进入消息循环；`on=0` 时 `PostThreadMessage(WM_QUIT)` 通知钩子线程卸载（`UnhookWindowsHookEx`）并 `WaitForSingleObject` 等待线程退出（超时 1500ms）清理句柄。重复 `on=1` 幂等、重复 `on=0` 幂等。
   - 钩子回调要求极快（< 1ms）：只对 `VK_VOLUME_UP(0xAF)/VK_VOLUME_DOWN(0xAE)/VK_VOLUME_MUTE(0xAD)` 且 `g_enabled_atomic == 1` 且**前台不是管理员/锁屏**（读 `win/hotkeys.cpp` 的快速检查或简化跳过管理员检查若代价高就写注释并在契约提醒）执行：按下（`wParam == WM_KEYDOWN` 且非自动重复或允许自动重复计数）时往无锁环形缓冲 push 一个事件（1=up, -1=down, 2=mute），并 `return 1` 吞掉按键（避免原生动作重复）；其余所有键一律 `CallNextHookEx` 绝不拦截！**任何修饰键状态不动**。
   - 导出：
     - `int32_t tb_vk_supported(void)` → 返回 1；
     - `int32_t tb_vk_enabled(void)` → 当前开关状态（0/1）；
     - `int32_t tb_vk_set_enabled(int32_t on)` → 启用/停用，成功返回新状态（1/0），失败返回 -1 并确保内部状态回 false；
     - `int32_t tb_vk_poll(void)` → 从环形缓冲弹出一个事件码（1/-1/2），无事件返回 0（宿主每次主循环调用几次或累加净步数）。
   - **测试安全导出（只测内部状态与队列，不触发全局钩子/不动系统音量）**：
     - `int32_t tb_vk_test_inject(int32_t vk_code, int32_t is_down)` → 直接调用内部判定函数（内部函数把钩子判断逻辑抽成 `int should_swallow_and_queue(int vk, bool down)`），返回是否吞掉（`should_swallow`）——这样探针在 `enabled=0` 和 `enabled=1` 下验证吞键/排队行为，**全程不装系统全局钩子、不注入真实按键、不改系统音量**！
   - **钩子线程生命周期测试**也可测：`tb_vk_set_enabled(1)` 真装钩子 1 秒（在探针里不设前台音量键没人按就不会触发任何动作！）然后 `tb_vk_set_enabled(0)` 卸载，断言 `enabled` 恢复 0 且进程退出码 0、GDI/句柄无明显泄漏——安装期间不模拟按键所以不会改用户音量，安全可测（若探针担心与 Tidebar 现有钩子并发也只是被动调用 CallNextHookEx，无副作用，可测；保守起见把「真装钩子开关测试」放在探针里只做一次 0.5s 且确认退出后干净卸载）。
2. `src/volkey_ctrl.blood`（纯模型）：
   - `VkState { enabled: bool, muted_cache: i32, vol_cache: i32, accum_step: i32, last_apply_ms: i64 }`：默认 `enabled=false, step=2`（音量步进 ±2%，符合 blood-bar/Smooth 细步进）；
   - `plan_apply(mut st, ev: i32, now_ms: i64, cur_vol: i32, cur_mute: i32) -> (i32, i32, i32)`（返回 `(new_vol, new_mute, apply_flag)`：st.enabled=false 返回原值 apply_flag=0 不动；ev=1 up → `min(100, cur_vol + step)`；ev=-1 down → `max(0, cur_vol - step)`；ev=2 mute → 翻转 `cur_mute`（mute 切换返回 `(cur_vol, 1-cur_mute, 2)` 表示 mute 指令）；节流：距上次 apply < 20ms 时累加到 `accum_step` 合并（注释写清节流合并策略，测试简单：直接应用或累加合并均可选简单规则））。
   - `restore_none` 自然保证：关开关无需恢复系统音量（因为每个按键调整是真实作用于系统 Core Audio 音量，停下即停，不存在临时虚拟音量——在注释与契约明确写出这条设计优点）。
   - ≥ 18 条测试：默认禁用不动、开关幂等、±2 边界 0/100 夹取、mute 翻转、多事件连按累加、禁用后立即忽略事件。
3. 探针 `tools/probe_volkey.py`：编译 `win/volkey_hook.cpp` + 内嵌测试 `main`（链接 `user32 kernel32 ole32`）→ 测：
   - `enabled` 初始 0；`set_enabled(1)` 后 `enabled()==1` 再 `set_enabled(0)` 后 `0`（若真钩子线程启停也顺便在这步验证，确保干净启停）；
   - 用 `tb_vk_test_inject` 注入 up/down/mute 在 `enabled=0` 时返回 0 不吞、`tb_vk_poll` 为 0；`enabled=1` 时返回 1 吞掉且 `poll` 依次弹 1/-1/2；非音量键（如 `'A'`、VK_TAB）即使 `enabled=1` 也返回 0 不吞不弹队列；
   - 退出后无残留线程（进程正常 exit 0）。全程不注入系统音量键、不改变真实系统音量。

## 契约（给 integrator）
写 `CONTRACT-X04-VOLKEY.md`：①`package.blood` `c_sources` 加 `"win/volkey_hook.cpp"`；②`main()` `provide` 合并加入 `tidebar.bridge_vk.Native`（勿覆盖别人）与 `run_app` `needs`；③`main.blood` 菜单 cmd 分配 **320**（顶级菜单「实验：接管音量键（默认关）」勾选子菜单/切换项，不进「面板与工具」；菜单状态勾选 `tb_vk_enabled`；**注意与现有 `Win.set_menu_state` 参数数量**：别动 `set_menu_state` 加参数——在菜单打开时用 `TrackPopupMenu` 构建菜单的地方加 `MF_CHECKED` 时怎么读 enabled？简单方案：加在 `comp_host` 的 `AppendMenuW` 用静态 `g_volkey_menu_checked` 由新导出 `tb_set_volkey_checked(int)` 设置（契约给出 comp_host 加这个 3 行小静态量与 `AppendMenuW` 项的片段，与 S3c 的 `tb_set_steam_games` 模式一致！））；④主循环每次 tick 若 `tb_vk_enabled` 则轮询 `tb_vk_poll()` 取出事件调 `volkey_ctrl` 计算新音量/静音并通过 `bridge_sysext.Native` 现有 `audio_set_volume`/`audio_set_muted`（读 `src/sys_ext_bridge.blood` 真实函数名写准！）写回 Core Audio。⑤进程正常退出路径调一次 `set_enabled(0)` 确保钩子卸载（`WM_CLOSE` 退出钩子随进程结束由 OS 也会回收 LL 钩子，但显式停更干净）。在仓库外临时副本跑 `blood check` 验证片段。commit 你的新文件，worker_done 简明回报。目标 35 分钟。
