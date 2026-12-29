# 补缺 Worker W6：设置中心扩展页（F-05）+ 修复 MTA 下 OLE 拖出失败 + `shot_burn` 防误覆盖说明

先读并严格遵守：`E:/CodingXM/Tidebar/.collab/prd-wave/MODULE-WORKER-RULES.md`（但本任务**额外允许修改 2 个已存在的文件**，见下方明确白名单，其余已有文件一律不碰）。
再读 `E:/CodingXM/Tidebar/.collab/prd-wave/PRD-MODULE-ACCEPTANCE.md` 中 `## F-05` 原文（设置中心 7 类分类页、逐项联网说明、导入导出、恢复默认、`config.json` vs `settings.json` 差异注意 U-15 口径）。

## 允许修改/新建的文件清单（严格只这 6 个）
**新建（4 个）：**
1. `src/settings_ext.blood`（纯模型，≥ 24 单测，测试名含 `settings_ext`）
2. `src/panel_settings_ai.blood`（AI / Agents / 隐私联网说明页 draw/hit，≥ 10 单测，测试名含 `panel_settings_ai`）
3. `src/panel_settings_privacy.blood`（隐私/权限矩阵与导入导出确认页 draw/hit，≥ 10 单测，测试名含 `panel_settings_privacy`）
（若需绘制原语 helper 放进上述文件内部 `priv fn`，不要新建第 4 个 `.blood` 除非必要。）
**允许修改的已存在文件（仅 2 个）：**
4. `win/drag_out.cpp`（修复主线程 MTA 下 OLE 拖出失败；先读全文与 `src/drag_out_bridge.blood`、`src/drag_model.blood`）
5. `win/shot_burn.cpp`（**最小增量修改**：新增一个独立导出函数用于烧录到不同输出路径且不覆盖原图，**保留原有 `tb_shot_burn_png` 原行为与签名不变**——因为 `tools/verify-shot-burn.py` 25/25 测试依赖原函数对同一 `path` 原子替换的行为，不能破坏！）

严禁修改 `src/main.blood`、`package.blood`、`win/comp_host.cpp`、`src/bridge.blood`、`src/settings.blood`、`src/panel_settings.blood`、`docs/PRD-STATUS.md` 等一切不在上述 5 个清单内的文件。读它们学习接口即可。

## 任务 A：`src/settings_ext.blood`（F-05 扩展配置纯模型）
- 先读 `src/settings.blood`、`src/settings_map.blood`、`src/panel_settings.blood`、`src/privacy_cfg.blood`，弄清现有设置面板 6 页/20 项覆盖了什么、缺什么（Track 3 指出缺：字体/连续滑条补充、AI 分类页、Agents 页、Home 细项、隐私权限矩阵页、导入导出与恢复默认）。
- 设计 `SettingsExt` struct，覆盖扩展字段（每字段给安全默认值，联网/监听类一律**默认 false**）：
  - 字体与外观细项：`font_family: str`（默认 `"Microsoft YaHei UI"` 或空=系统默认，契约写明）、`ui_scale_pct: i32`（80..150）、`bar_opacity_pct`（0..100）或玻璃细节字段（不与 `settings.blood` 冲突，仅独立存于 `settings_ext.json` 文档）。
  - AI 与 Agents 开关：`ai_enabled`、`ai_multi_account`、`ai_agents_enabled`（默认 false，对应 F-03）、`ai_agents_state_dir: str`、`ai_custom_url_enabled`（默认 false）、`ai_custom_url: str`。
  - Home 细项：`home_auto_md: bool`（便签 md 镜像开关，默认 true 或按 C-06 PRD 原文）、`home_refresh_s: i32`（下限 2s）。
  - 隐私联网矩阵：weather / github_feed / ai_custom_url / agents / update_check 各项独立 bool（**全部默认 false**）+ `privacy_master_block: bool`（默认 false；为 true 时 `effective_net_allowed(st, feature)` 对所有联网项返回 false——先读 `src/privacy_cfg.blood` 的 `master_block` 逻辑保持语义一致）。
- 序列化与持久化模型（**纯字符串函数，模块内不做文件 I/O**，宿主读写 `settings_ext.json` 并调用这些函数）：
  - `to_json(st) -> str`、`from_json(text) -> SettingsExt`（坏 JSON/部分字段缺失时逐字段回退默认而不丢其它合法字段——部分容错 merge！）；测试往返等值、损坏 JSON 不崩、类型错误字段回默认。
  - `import_merge(cur, import_text) -> (SettingsExt, i32)`：导入 JSON 合并到当前配置（只覆盖导入文件中合法出现的键，未知键忽略防注入垃圾字段），返回 `(新状态, 接受字段数)`；导入 JSON 完全非法返回 `(原状态不变, -1)`。
  - `reset_defaults() -> SettingsExt` 恢复默认；`export_json(st)` 等于格式化后的 `to_json`（或 pretty 格式，往返等价）。
  - `validate_invariants(st)`：在写入前把数值钳到合法范围（如 `ui_scale_pct` clamp 80..150、`home_refresh_s` ≥2、URL 若非空必须 `https://` 否则视为关闭自定义 URL——可实现本地小校验或调用简单前缀检查）。

## 任务 B：两个设置扩展页绘制文件（供设置面板 `panel_id = 5` 内部扩展页签调用）
先读 `src/panel_calendar.blood`（`needs { tidebar.bridge.Win, std.mem.Arena }`）和 `src/panel_settings.blood`（看现有页签绘制与 `SetState` 惯例——**严禁改变 `panel_settings` 已有签名，本任务只提供独立新函数让宿主在设置面板内切到新页签时调用**）。
- `src/panel_settings_ai.blood`：`hit(x, y, st) -> i32` + `toggle(st, id) -> i32`（返回动作码）+ `draw(px, py, p, st, font_str, hover)`（AI 开关、多账号合并开关、Agents 默认关开关及状态目录说明、自定义 URL 输入展示与联网权限说明卡片；每项开关旁画/或模型文案给出「默认关 · 开启后将访问 xxx / 读取 xxx」的明示说明常量 `NET_NOTES_*`，测试断言每条联网开关都有非空明示说明文本）。
- `src/panel_settings_privacy.blood`：`hit` / `click` + `draw(px, py, p, st, privacy_master_on, hover)`（联网总闸提示卡、5 项联网权限矩阵行含开关与「数据去向」文案（如「仅 Open-Meteo 域名」「仅 GitHub 公开 Atom」「用户自填 HTTPS 地址」）、底部「导出配置」「导入配置」「恢复默认」三个按钮——导入与恢复默认在模型层要求 `confirm_pending` 二次确认状态才执行，防一键误清空！单测覆盖二次确认前不改状态、确认后才应用）。

## 任务 C：修复 `win/drag_out.cpp` 在宿主 MTA 下 OLE 拖出失败（Track 3 报告恒返 -2）
- 先读 `win/drag_out.cpp` 全文、`src/drag_out_bridge.blood`、`src/drag_model.blood` 以及契约 `CONTRACT-S2B-DRAG.md`（在主工作树 `E:/CodingXM/Tidebar/.collab/prd-wave/` 下）。
- 定位根因：Tidebar 宿主进程主线程很可能已被 WinRT/COM 初始化为 MTA（`COINIT_MULTITHREADED`），而 OLE `DoDragDrop` / `OleInitialize` 要求 STA（`OleInitialize` 在 MTA 线程返回 `RPC_E_CHANGED_MODE` 0x80010106）。
- 修复方案（**不改变已有导出 C ABI 函数签名**，保持 `src/drag_out_bridge.blood` 原声明兼容；如需改 `drag_out_bridge.blood` 不允许——它不在你的修改白名单里，保持二进制签名一致）：
  - 在 `win/drag_out.cpp` 内部实现一个专用 **STA 工作线程**（`_beginthreadex` 需 `<process.h>` 或直接用 Win32 `CreateThread`——用 `CreateThread` 零 CRT 线程依赖，注意参数结构体生命周期由堆分配在线程结束自释放或事件等待后释放）：宿主调用线程把参数拷贝到堆上 `DragJob`（路径列表 `CF_HDROP` 数据在宿主线程打包好一并传入或在线程内根据拷入字符串重建 `HDROP`），`CreateThread` 启动 STA worker → worker 内 `OleInitialize(NULL)`（成功或已是 STA 均视为可用）→ 创建 `IDataObject`（`CF_HDROP`/`CFSTR_FILEDESCRIPTOR`/`CFSTR_FILECONTENTS` 按原实现保持格式支持）与 `IDropSource` → **进入 `DoDragDrop`（仅真实用户拖拽调用时）** 或 **selftest 模式不进入 `DoDragDrop`** → `OleUninitialize()` → 退出线程 → 宿主线程 `WaitForSingleObject`（带超时兜底防无限卡死，例如拖拽正常由用户松手结束）取回结果。
  - 新增导出测试自检函数（允许新增导出符号，旧符号不动）：
    `extern "C" int32_t tb_drag_out_selftest(uint32_t host_must_be_mta)`（命名随意但带 `tb_drag_out_` 前缀）：内部执行一次**纯初始化的 STA worker 往返**——在 STA 线程里 `OleInitialize(NULL)`、创建一次内存 `HDROP`（`GlobalAlloc(GHND|GMEM_SHARE)` + `DROPFILES` 结构 + 一个 dummy 临时路径字符串写入）并用 `OleSetClipboard`？**不要用 `OleSetClipboard`（会碰剪贴板）！** 改为只创建并查询 `IDataObject` 对象（若代码里 data object 是自建类实例，直接 `new`/栈构造调用其 `QueryInterface(IID_IDataObject)`、`GetData` 或 `EnumFormatEtc` 验证非空且 `S_OK` 即可），验证 `IDropSource` 创建成功，随后释放并 `OleUninitialize`，返回 `0` 表示 STA OLE 对象链在 worker 内完整成功，失败返回原负错误码或 HRESULT 转换码。
- C++ 探针验证（放 `D:/18225/Temp/settings-sta/`，`cl` 编译 `win/drag_out.cpp` + 探针 `.cpp`）：探针 `main` 线程**先显式 `CoInitializeEx(NULL, COINIT_MULTITHREADED)` 把主线程设为 MTA**（模拟 Tidebar 主线程环境），断言此时 `OleInitialize` 确实返回 `RPC_E_CHANGED_MODE`（证明根因复现），随后调用导出的 selftest 函数断言返回 `0`（证明专用 STA worker 修复有效），最后 `CoUninitialize` 清理。**探针绝不调用进入 `DoDragDrop` 的真实拖拽导出函数（除非该函数有 dry_run 参数支持不进入循环）**，保证测试毫秒级结束不卡鼠标。如 `win/drag_out.cpp` 链接需 `ole32`/`shell32`/`uuid`/`user32` 按原文件注释链接。
- 若根因阅读代码后发现不是 MTA（例如原实现根本没调 `OleInitialize` 而是直接 `DoDragDrop`，Windows 10/11 上未初始化 OLE 的 MTA 线程 `DoDragDrop` 返回 `DRAGDROP_E_NOTREGISTERED` 或 E_OUTOFMEMORY 等），以实测探针结果为准找到真实原因并在契约里写明证据再修。

## 任务 D：`win/shot_burn.cpp` 增加「烧录到新文件」安全入口（不破坏旧接口）
- 新增导出函数 `extern "C" int32_t tb_shot_burn_copy_png(uint64_t src_addr, uint64_t src_len, uint64_t dst_addr, uint64_t dst_len, uint64_t data_addr, uint64_t data_len)`：
  - 将 `src` 与 `dst` 转 UTF-16 规范化绝对路径（`GetFullPathNameW`），比较相等则**直接返回 `-7`（绝不读写修改）**；
  - `dst` 已存在则返回 `-8`（绝不覆盖已有文件）；
  - 以 `src` 为输入解码、绘制 `data` 线段（复用文件内部已有的解析与绘制 helper——可把原 `tb_shot_burn_png` 的内部逻辑抽成 `static int burn_common(const std::wstring& src, const std::wstring& dst, ..., bool replace_dst)`，原 `tb_shot_burn_png` 继续调 `burn_common(path, path, ..., true)` 保持逐字节兼容行为，`tb_shot_burn_copy_png` 调 `burn_common(src, dst, ..., false)` 并加同路径/已存在保护；写临时文件 `<dst>.tmp` 用 `MoveFileExW(..., MOVEFILE_WRITE_THROUGH)` 不带 `REPLACE_EXISTING`）；
  - 返回烧录线段数或负码。
- 用 `tools/verify-shot-burn.py` 同款 `cl` 编译命令在 `D:/18225/Temp/settings-sta/` 编译 `shot_burn.cpp` + 你的小探针（不运行会写 `docs/` 的仓库脚本也可以，直接跑你自己 Temp 探针）：验证旧 `tb_shot_burn_png` 对 Temp 合成 PNG 原地烧录依然成功（回归！）、新 `tb_shot_burn_copy_png` 生成全新文件且源文件字节不变、同路径与已存在目标分别拒绝返 -7/-8 且文件字节未动。
- 探针如需生成初始合成 PNG，可在探针里用 GDI 画 bitmap 后 WIC 保存（只链 `windowscodecs.lib gdi32.lib ole32.lib user32.lib shell32.lib uuid.lib`，均在 `package.blood` libs 里），或复制一个仓库 `docs/verify/` 下现成的小 PNG 到 Temp 目录做副本测试（**只读复制仓库 png 到 Temp，绝不修改仓库原文件！**）。

## 完成标准
- `blood test -k settings_ext` ≥24、`blood test -k panel_settings_ai` ≥10、`blood test -k panel_settings_privacy` ≥10 全过（`picked` 精确匹配非 0）；`blood check` ok。
- 两个 C++ Temp 探针全绿、退出码 0、零 GUI 窗口、零真实拖拽、零剪贴板写入、零任务管理器/Explorer 操作。
- `git status` 里除允许清单内 5 个源码文件外无其它改动，全部 commit 到你自己分支。
- 写 `E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-M06-DRAG-SHOT.md`（写明 `package.blood` **不需要新增** `.cpp`——`drag_out.cpp` 由 Pass 2B 条件项或 Pass 3 加进 `c_sources`，`shot_burn.cpp` 也是 Pass 3 加进 `c_sources`，你把这点和 `win/drag_out.cpp`/`win/shot_burn.cpp` 的导出列表、参数 `(ptr_addr, byte_len)` 写清楚；若 `drag_out`/`shot_burn` 用到的 lib 都在 `package.blood` 现有 `libs` 里也写明核实结论）和 `status/mod-settings-sta.md`。最终回复报告 commit 与各测试结果。
