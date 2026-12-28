# S5c — Quick 面板 X-08 扩展页（quick_ext 接入 panel_quick）

状态：**DONE**（2026-12-29），基线 `main` @ `dce0b89`（先 `git merge main` 对齐），提交 `2992df24de`（仅 `src/panel_quick.blood`）。

## 交付
- 仅修改 `src/panel_quick.blood`：
  - 新增 `ID_MORE = 410`（第 1 页 header 空白处药丸 `更多 ›`，rect `234,14,68,24`）、`ID_BACK = 411`（第 2 页 header `‹ 返回` + 底部 `‹ 返回快捷设置` 按钮，rect `20,388,360,36`）、`EXT_QID_BASE = 920`（扩展磁贴 qid = `920 + slot`，slot 0..8 → 920..928）。
  - 新纯几何/查询：`page_nav_rect`、`ext_back_rect`、`ext_count`、`ext_qid`、`ext_tile_rect`（3×3 网格：x0=20,y0=54,w=113.3333,h=100,gap=10）、`decode_ext_qid`（920..928 → `quick_ext.tile_action_kind(slot)`，否则 0）、`hit_ext_for`（第 2 页纯命中）、`hit_page(page,x,y)`（page 0 → 原 `hit`，否则 `hit_ext_for`）。
  - 新绘制：`draw_nav_pill`（第 1 页 header 画 `更多 ›`）、`draw_ext`（第 2 页：标题 `扩展工具` + 副标题 + `‹ 返回` + 9 个矢量图标磁贴（圆图标座 + `tile_title` + 动态 `tile_subtitle(slot, mic_muted, dark)`，麦克风静音/深色激活 accent 底+描边）+ 底部返回按钮 + 提示）、`draw_page(px,py,p,page,mic_muted,dark)`（page 0 → 原 `draw`）+ 私有图标（mic/moon/dropper/night/access）。
  - **旧 `hit`/`click`/`draw` 签名与第 1 页布局/id 完全不变**：W=400/H=468 不变，剪贴板磁贴仍 `x 206..380, y 134..206`，命中点 `(293,155) == ID_CLIPBOARD`（`verify-panels.py` 零回归）。
  - 模块仍无全局状态；页面状态 `quick_page` 由 `main.blood` 持有。
- 新增 10 条测试（`panel_quick` 24 条）：qid 编解码与动作一一对应、410/411/920..928 与旧 id 不冲突、`(293,155)` 仍为剪贴板、`ID_MORE` 药丸不与旧控件重叠且命中边界半开、3×3 网格在面板内互不重叠、第 2 页 hit 映射（磁贴/返回/空隙/面板外）、网格行列一致、副标题随 mic/dark 状态翻转且系统设置类诚实、qid 区间在旧 host id 之上、两页 nav 药丸分别返回 410/411。
- 契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-S5C-QUICK-EXT.md`（API 表 + `main.blood` 精确补丁：`quick_page` 状态、cmd 281 复位、sm_close 复位、`panel_id == 2` 点击分支 410/411/920..928 全动作分发、draw 分支 `draw_page` + `mic_muted` 取法、`QEA_OPEN_PANEL_AUDIO` 的 `AUDIO_SNAPSHOT` 注释处）。

## 验证（最后一次编辑后实跑）
- `blood check` → `ok: check`。
- `blood test -k panel_quick` → **24/24 passed**（原 14 + 新增 10）。
- 契约补丁实测：`ovnfs new --name s5c-check` 仓库外副本套用契约 §2 全部 main.blood 改动（含 `provide { tidebar.bridge_na.Native }` 与 run_app needs）→ `blood check` `ok: check`（随后 `ovnfs rm s5c-check` 清理；副本未提交未推送）。
- 未启动 tidebar.exe / 无 GUI verify / 无 taskkill（非 Hub）。
- 注：`main.blood` 当前尚未合并 S5/S5b 接线（无 `bridge_na` provide、无 panel_audio 面板分支），契约补丁假设 integrator 一并套用 S5 契约 §2；`QEA_OPEN_PANEL_AUDIO` 分支引用的 `panel_audio.W/H` 模块已存在，故 check 已通过；`AUDIO_SNAPSHOT` 处需 integrator 按 S5 契约变量名（`au_*`）补快照调用，否则音频面板首次进入为空态。

## Commit
- 分支 `TryWorld2026/s5-audio-net`：`2992df24de`（parent `dce0b89`），仅含 `src/panel_quick.blood`；未 push、未 merge main。
