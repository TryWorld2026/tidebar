# W6 状态 — F-05 设置中心扩展页（settings_ext + AI/隐私扩展页）+ MTA 下 OLE 拖出 STA worker 修复 + shot_burn 防误覆盖副本

- 负责人：W6（worker `mod-settings-sta`，task `task_78b1175ab973`，dispatch `ctx_f34f992f836b`）
- 分支：`TryWorld2026/mod-settings-sta`
- 基线：`5612171`
- commit：`9cbef18`（主交付）+ `e711f87`（`fix(m06): keep untouched state exact on rejected import/confirm and add clone_state`；HEAD）
- 契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-M06-DRAG-SHOT.md`

## 当前状态：完成（已 commit `9cbef18` + `e711f87`；未 push / 未 merge main；`git status --short` 为空）

### 允许清单内 5 个文件（其余一律未碰）

| 文件 | 变更 | 说明 |
|---|---|---|
| `src/settings_ext.blood` | 新建 | `tidebar.settings_ext`：17 字段 `SettingsExt`（字体/缩放/不透明度、AI/Agents、Home、隐私联网矩阵 + 总闸），字段容错 JSON、`from_json`/`to_json`/`export_json`/`import_merge`、`reset_defaults`、`validate_invariants`、`effective_net_allowed`、`custom_url_ready`/`agents_ready`、字段/网络 toggle 辅助；**40 测试** |
| `src/panel_settings_ai.blood` | 新建 | `tidebar.panel_settings_ai`：AI/Agents 扩展页 `hit` / `toggle(st,id)->动作码` / `draw(px,py,p,st,font_str,hover)`；4 开关 + 2 编辑字段 + `NET_NOTES_*` 明示文案 + 联网隐私卡片；**13 测试** |
| `src/panel_settings_privacy.blood` | 新建 | `tidebar.panel_settings_privacy`：隐私联网矩阵页 `hit`/`hit_ex`/`click`/`draw`/`draw_ex`；总闸卡、5 行矩阵（数据去向）、导出/导入/恢复默认三按钮、`PrivState.confirm_pending` 二次确认门禁（确认前 `apply_import`/`apply_reset` 拒绝 -1）；**17 测试** |
| `win/drag_out.cpp` | 修改 | 根因：宿主 MTA 线程 `OleInitialize` 返回 `RPC_E_CHANGED_MODE (0x80010106)` → 旧代码返 -2。修复：`CreateThread` 专用 STA worker（`OleInitialize` → shell `IDataObject` + `IDropSource` → `SHDoDragDrop` → `OleUninitialize`），宿主 `WaitForSingleObject` 超时兜底（新增 -6），引用计数自释放；旧导出签名不变；新增 `tb_drag_out_selftest(host_must_be_mta)`（纯初始化往返，不进入拖拽，不碰剪贴板） |
| `win/shot_burn.cpp` | 最小增量 | 新增 `tb_shot_burn_copy_png(src,dst,data)`：`GetFullPathNameW` 规范化 + 大小写不敏感比较同路径返 **-7**；dst 已存在返 **-8**；从 src 解码、临时 `<dst>.tmp`、`MoveFileExW(MOVEFILE_WRITE_THROUGH)` 不带 `REPLACE_EXISTING`；旧 `tb_shot_burn_png` 原行为/签名不变（`burn_png_file(path,path,...,true)`） |

未修改：`src/main.blood`、`package.blood`、`win/comp_host.cpp`、`src/bridge.blood`、`src/settings.blood`、`src/panel_settings.blood`、`src/drag_out_bridge.blood`、`src/shot_burn_bridge.blood`、`docs/PRD-STATUS.md` 等。

### 验证记录（全部串行、非 GUI）

- `PYTHONUTF8=1 blood test -k settings_ext` → `listed=0 picked=40 executed=40 passed=40 failed=0 skipped=0 refused=0`（首轮 1 条文案断言笔误 + 后续 Blood 借用检查修订，复跑全绿）
- `PYTHONUTF8=1 blood test -k panel_settings_ai` → `listed=0 picked=13 executed=13 passed=13 failed=0 skipped=0 refused=0`
- `PYTHONUTF8=1 blood test -k panel_settings_privacy` → `listed=0 picked=17 executed=17 passed=17 failed=0 skipped=0 refused=0`（首轮 3 条 `mut` 调用/元组顺序/断言坐标问题 + 后续 clone_state 修订，复跑全绿）
- `PYTHONUTF8=1 blood check` → `ok: check`
- Temp C++ 探针（`D:/18225/Temp/settings-sta/run_probes.py`，日志 `probe-report.log`）：
  - drag：`RESULT: PASS (5/5)`；主线程 `CoInitializeEx(COINIT_MULTITHREADED)` 后 `OleInitialize` = `RPC_E_CHANGED_MODE`（复现根因），`tb_drag_out_selftest(1)==0`、`(0)==0`，退出码 0；未调用 `tb_do_drag_files`。
  - shot：`RESULT: PASS (34/34)`；旧 `tb_shot_burn_png` 原地 5 段烧录 + 像素断言 + 空数据 no-op 回归；新 `tb_shot_burn_copy_png` 新文件像素/源 SHA-256 不变/同路径 -7（含 `sub\..\src.png`）/已存在 -8 字节不动/坏数据 -4/空数据 0/缺源 -2/中文+空格目标路径 5/全程无 `.tmp` 残留；退出码 0。
  - 仅用 `package.blood` 既有 libs 重新链接验证：`SHOT_LINK_RC=0`（`windowscodecs gdi32 ole32 user32 shell32`，**无需 uuid**）、`DRAG_LINK_RC=0`（`ole32 shell32 user32`，**无需 oleaut32/uuid**）。
- `git status --short` → 空。

### 契约要点

- `package.blood` 本任务未改、**无新增 `.cpp`**：`win/drag_out.cpp` / `win/shot_burn.cpp` 已存在，由 Pass 2B 条件项 / Pass 3 加入 `c_sources`；两者所用到 DLL/库均已在现有 `libs` 中（无需追加）。
- `src/drag_out_bridge.blood` 保持原声明兼容；`src/shot_burn_bridge.blood` 可选追加 `burn_copy_png` 声明（见契约 §5）。
- `src/settings_ext.blood` 纯模型无 I/O；宿主读写 `%APPDATA%\Tidebar\settings_ext.json`；U-15：PRD `config.json` 口径为主 `%APPDATA%\Tidebar\settings.json` 的术语差异，不重命名旧文件。
- 宿主接线片段（状态、draw/hit/click、导入导出二次确认、`privacy_master_on`、截图副本调用）见 `CONTRACT-M06-DRAG-SHOT.md` §6。

### 遗留风险 / 待后续

- [ ] Pass 3 将 `settings_ext` 两个扩展页接入 `panel_id = 5` 的设置面板页签（不改 `panel_settings` 旧签名/断言）并实现 `settings_ext.json` 原子写、导出/导入系统文件框、URL/状态目录文本输入框。
- [ ] 宿主逐项消费 `SettingsExt` 字段（应用字体/缩放/不透明度、Home 刷新与 md 镜像、AI/Agents 读取、各联网功能接 `effective_net_allowed` / `custom_url_ready` / `agents_ready`）；`F-03` Agents 默认关闭联动。
- [ ] 真实 OLE 拖出实机验收（拖到资源管理器/记事本/聊天框、Esc 取消、失效路径降级、源文件不被改写）；本任务只证明 MTA 根因与 STA worker 对象链，探针不进入拖拽循环。
- [ ] 真实 `tidebar.exe` 完整 `blood build`（`drag_out.cpp` + `shot_burn.cpp` 加入 `c_sources`）与 PE 零第三方 DLL 门禁。
- [ ] `tools/verify-shot-burn.py` 25/25 未在本次运行（脚本写 `docs/verify` 且规则要求 CPU 礼让）；旧接口回归由 Temp 探针等效覆盖，建议 Hub 在安静窗口复跑一次。
- 文本/图片拖出与 `WM_DROPFILES` 接收仍不在 `drag_out.cpp` 范围（原契约边界）。
- 临时探针目录 `D:/18225/Temp/settings-sta/` 保留源码与 `probe-report.log`；大体积对象/exe 已按规则清理（见下）。
