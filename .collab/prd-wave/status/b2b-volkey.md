# B2b — X-04 硬件音量键接管可选开关宿主 + 控制模型（状态）

- Worker: b2-code-spike / task_6a74907c648f / dispatch ctx_efdb5131180e
- Worktree: `C:\Users\18225\orca\workspaces\Tidebar\b2-code-spike`（`TryWorld2026/b2-code-spike`）
- 对齐：`git merge main` → `4aadf06`（merge(b2) 后 main 最新）
- 契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-X04-VOLKEY.md`（已写）
- 严格边界：只新建 `win/volkey_hook.cpp`、`src/volkey_hook_bridge.blood`、`src/volkey_ctrl.blood`、`tools/probe_volkey.py`；未改现有文件、未 push、未 merge main、未运行 `tidebar.exe`/GUI/模拟键鼠。

## 已完成

- [x] `win/volkey_hook.cpp`：自包含 C++20 TU，纯 C ABI `tb_vk_supported/enabled/set_enabled/poll/test_inject`；
      默认 `g_enabled=0` 不装钩子；`set_enabled(1)` 才起专用消息循环线程 + `WH_KEYBOARD_LL`（幂等），
      `set_enabled(0)` `PostThreadMessage(WM_QUIT)` + 卸载 + Wait（1500+500ms）+ 清 ring（幂等）；失败 -1 且强制回 0；
      仅吞 `VK_VOLUME_UP/DOWN/MUTE`（keydown 入无锁 64 SPSC ring：1/-1/2；keyup 吞而不入队），其余键一律
      `CallNextHookEx`，不动修饰键；回调无锁无分配；无 admin/锁屏检查（注释+契约说明）；不 include native.h。
- [x] `src/volkey_hook_bridge.blood`：`tidebar.bridge_vk.Native`（supported/enabled/set_enabled/poll/set_menu_checked）。
- [x] `src/volkey_ctrl.blood`：`VkState`（enabled/muted_cache/vol_cache/accum_step/last_apply_ms）、`new_state`、
      `set_enabled`（幂等）、`pending_step`、`plan_apply`（±2 夹取 0..100、mute 翻转 flag=2、20ms 合并窗口）、
      `flush`（尾包合并）；注释写明 restore_none 设计；**27 tests 全绿**。
- [x] `tools/probe_volkey.py`：MSVC 编译 `win/volkey_hook.cpp` + 内嵌 test main（链接 user32/kernel32/ole32）；
      **不 SendInput、不写 Core Audio**；验证初始禁用、幂等开关、enabled=0/1 判定缝、非音量键不吞、1/-1/2 事件顺序、
      keyup 不重复入队、ring 跨开关清空、真钩子 0.5s hold 与 5 轮启停、线程/handle 无增长；含静态审计
      （无注入/音频/消息调用、仅 1 处 SetWindowsHookExW、g_enabled 初值 0）。**21/21 checks passed**（C++ 自测 53/0）。
- [x] `CONTRACT-X04-VOLKEY.md`：API 表 + 精确接线片段（`package.blood` c_sources；`comp_host.cpp` 静态量
      `g_volkey_menu_checked` + `tb_set_volkey_checked` + 顶级菜单 cmd 320；`main.blood` provide/needs/状态/loop 轮询/
      cmd 320/勾选同步/idle_ms 32/退出清理）——已在仓库外临时副本（`C:/Users/18225/AppData/Local/Temp/b2b_contract_check`）
      贴入全部片段并 `blood check` → `ok: check`。
- [x] commit 4 个新文件：`fb5e6a3 feat(x04): experimental default-off hardware volume key hook host + control model`
- [x] 契约/状态文件已更新；未 push、未 merge main（仅已 `git merge main` 对齐）、未改现有文件

## 验证记录

- `blood check` → `ok: check`
- `blood test -k volkey_ctrl` → `picked=27 executed=27 passed=27 failed=0`
- `python tools/probe_volkey.py` → exit 0，21/21 checks passed（内嵌自测 `SUMMARY checks=53 failed=0`）
- 临时副本合同补丁 `blood check` → `ok: check`
- 未跑全量 `blood test`（Integrator Pass 1 独占 GUI/CPU 期间按任务要求只跑 -k 与探针）

## 诚实边界

- 基于 M3 Spike `docs/verify/spikes/vol-osd.md`：原生 OSD 抑制未验证；本功能默认关闭/实验性、不持久化、
  菜单文案标注默认关；不得宣称为「接管即不弹系统 OSD」。
- 未做 GUI 验证（任务禁止）；集成后由 integrator 手测菜单勾选 + 音量键 + 退出卸载。
- 与 `win/hotkeys.cpp` 并存未实机联测（两个独立 LL 钩子线程，各只吞自身键集合）。
