# Tidebar 补缺模块开发 worker 公共规则（6 路并行共用，必读）

你在独立子工作树开发「补缺模块」。核心原则：**只写你自己的新文件与单测，不碰任何宿主接线文件，与 Pass 2A/Pass 2B 等集成批次完全并行不冲突。**

## 1. 文件边界（铁律）
- **严禁修改**：`src/main.blood`、`package.blood`、`win/comp_host.cpp`、`src/bridge.blood`、`docs/PRD-STATUS.md`、`docs/PRD.md`、`.collab/prd-wave/MENU-IDS.md`，以及你任务书未明确列出的任何已存在源码文件。
- 只创建/修改你任务书「允许文件清单」里列出的路径（优先全部为**新文件**）。同一模块的单测直接写在 `.blood` 文件底部的 `test "..."` 块里（Tidebar 惯例，参考 `src/panel_calendar.blood` / `src/notes_files.blood`）。
- 不创建任何临时测试文件到 `src/` 或 `tools/` 下；C++ 临时探针源码、`obj`、`exe` 一律放在 `D:/18225/Temp/<你的专属子目录>/`（用 Python `tempfile.mkdtemp` 或固定专属目录，不污染工作树）。结束前清理你 `D:/18225/Temp/` 下的大体积构建产物目录（保留小报告即可）。
- **绝不**在你自己的工作树里 `git add .collab` 或改 `.collab` 内文件；契约/状态文档用 Write 工具直接写到**主工作树绝对路径** `E:/CodingXM/Tidebar/.collab/prd-wave/` 下（**绝不对 `E:/CodingXM/Tidebar` 主工作树执行任何 `git` 命令**，主工作树由协调者独占管理）。

## 2. Blood 架构与链接铁律（避免测试链接失败返工）
- `package.blood` 的 `c_sources` 在你开发期间不会包含你的新 `.cpp`。因此：
  - **被 `blood test` 编译的模块（含其 `test` 块）严禁 `needs` / 调用你的新 C 导出符号或 import 你自己的新 `*_bridge.blood`**（否则链接器找不到符号直接报错）。
  - **纯模型文件**只接收/返回字符串、数值、`Vec`、struct（文件读写、网络请求、剪贴板、系统命令由未来宿主 `main.blood` 按你契约里的片段执行）。需要 JSON 解析用项目现有惯用解析方式（先读 `src/ai_usage.blood`、`src/weather.blood`、`src/home_cards_cfg.blood` 看它们如何解析 JSON —— 是项目自带 JSON helper 还是手写扫描，严格沿用同款）。
  - **面板 UI 文件**的 `hit`/`click`/`state` 保持纯模型；`draw` 只依赖已有的绘制 service（标准写法参照 `src/panel_calendar.blood` 614 行：`needs { tidebar.bridge.Win, std.mem.Arena }`，绘制原语调用 `tidebar.draw.*` / `tidebar.bridge.Win` 既有方法，先读 `src/panel_calendar.blood`、`src/panel_screen.blood`、`src/palette.blood`、`src/draw.blood` 学习真实函数签名与颜色类型，**禁止凭记忆编造 `tidebar.draw` 函数名**）。
  - 测试块只测纯函数与 `hit`/`click`（不调用 `draw` 去截图），保证毫秒级纯 CPU 测试。
  - 你的新 C ABI 声明单独放进 `src/<slug>_bridge.blood`（新文件，参照 `src/shot_burn_bridge.blood` 或 `src/tray_host_bridge.blood` 的真实语法，注意 FFI 铁律：跨 FFI 的 Blood `str` 必须传 `(u64 ptr_addr, u64 byte_len)`，切片是 `(ptr, len)`，**绝不直接把 `str` 传给 C**）。此 bridge 文件不被你的纯模型/测试 import。同时在你的契约文档里给出宿主 `main()` `provide` / `run_app needs` / 调用处的精确 Blood 片段。
- **C++ 导出函数命名防撞车**：新 `.cpp` 的所有 `extern "C"` 导出函数名必须带专属前缀（任务书指定，如 `tb_gh_`、`tb_wfc_`、`tb_wpx_`、`tb_clip_img_`、`tb_shot_burnx_`），并在写完后用 `grep -rn "tb_<prefix>" win/` 确认没有和已有导出冲突。**绝不在生产 `.cpp` 中定义 `main` 或 `WinMain`**（探针的 `main` 只写在 `D:/18225/Temp/...` 下的独立 `.cpp` 中，通过命令行参数调用）。
- **PE 零 VC 运行时导入约束**：项目链接 `crt_min.cpp` 与 `libvcruntime`，门禁严禁 `VCRUNTIME140*.dll`/`MSVCP140*.dll`。新 `.cpp` 写成自包含风格（参考 `win/shot_burn.cpp`、`win/net_winhttp.cpp`），避免全局非平凡构造函数对象与 iostream/locale 依赖；先用 `#include <windows.h>` + `<wincodec.h>` 等标准 Win32/COM 头 + `<cstdint>/<cstring>/<cmath>` 等无 CRT 版本依赖写法。

## 3. C++ 验证方式（仅任务书含 `.cpp` 时适用；禁止 `blood build`）
本机有 MSVC BuildTools（`vswhere` 或 `C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat`）。参照 `tools/verify-shot-burn.py` 第 66–90 行找 `vcvars64.bat`（建议写一个小 Python 脚本或 `.bat` 放 `D:/18225/Temp/<slug>/` 执行，不要直接点 PowerShell 运行带 `%` 的 bat 字符串）：
```
call "<vcvars64.bat>" >nul 2>&1
cl /nologo /std:c++20 /O2 /EHsc /utf-8 "<你的探针.cpp>" "<你的新.cpp>" /Fe:"D:\18225\Temp\<slug>\probe.exe" /Fo:"D:\18225\Temp\<slug>\\" /link <需要的.lib，只用 package.blood libs 里已有的库，如 winhttp.lib windowscodecs.lib gdi32.lib user32.lib ole32.lib shell32.lib uuid.lib wlanapi.lib>
```
- **如果新模块需要 `package.blood` `libs` 里还没有的新 `.lib`**，先用 `cl /Zs` 语法检查并在契约里显著标出需要追加的 lib 名，不要为了链接新 lib 去改 `package.blood`。
- 探针只允许在 `D:/18225/Temp/` 下操作合成临时文件；**零 GUI 窗口、零 `tidebar.exe`、零真实系统副作用**（不启动外部浏览器/应用、不改用户壁纸、不改网络连接、不打开用户剪贴板 `OpenClipboard`、不装全局键盘 hook、不进入模态 `DoDragDrop` 循环、不访问任何外网 `https://`/`http://`）。

## 4. 测试命令与 CPU 礼让
- 本机同时有别的 worker 在跑 GUI 像素门禁，请**每次只串行跑一个编译/测试命令**（不要后台并发跑多个构建），**绝不运行 `blood build`、绝不运行不带 `-k` 的全量 `blood test`、绝不运行任何会启动 `tidebar.exe` 的 `tools/verify-*.py`、绝不执行 `taskkill`**。
- 允许且必须运行的验证：
  1. `PYTHONUTF8=1 blood test -k <你的模块独特前缀>`：输出必须包含 `picked=N executed=N passed=N failed=0` 且 **N ≥ 任务书要求的最低单测数**！**如果 `picked=0` 说明你测试名/过滤词没匹配上，等于没跑，绝不能当通过汇报**。让每个测试名都带上模块独特子串（如 `"ai_agents ..."`）确保 `-k ai_agents` 能稳定命中。
  2. `PYTHONUTF8=1 blood check`：必须输出 `ok: check`（确保你没破坏整仓编译图）。
  3. 有 `.cpp` 时：上述 `cl` 独立探针全绿（输出明确 PASS 计数，退出码 0）。
- Python 脚本打印中文时设 `PYTHONUTF8=1` 避免 GBK 控制台编码异常。

## 5. 安全与许可
- 默认关闭一切联网/监听类功能；隐私门禁接 `privacy_cfg` 时先读 `src/privacy_cfg.blood` 确认真实函数签名（如枚举常量与 `is_net_allowed` 真实参数）。
- 不打印任何 API key；代码与文档中绝不写入真实密钥。
- 原创 MIT 代码；GPL 项目（Smooth 的 `core/platform/shell`、blood-bar）只参考公开行为规格，**绝不复制代码或注释文本**。
- 绝不隐藏用户真实任务栏，不执行电源动作（锁屏/睡眠/重启/关机/注销）、不真实卸载软件。

## 6. 交付与报告
1. 只 `git add` 你允许文件清单里的文件并 commit 到你自己的分支（可 1–3 个清晰 commit），最后 `git status --short` **必须完全为空**。不 push、不 merge main、不开 PR。
2. 写契约文档到主工作树绝对路径 `E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-<你的标识>.md`，内容包含：
   - 新建/修改文件清单、commit hash；
   - **完整逐字复制**所有 `pub const` / `pub struct` / `pub fn` 签名（给后续集成 worker 直接照抄，绝不让对方猜）；
   - 若 `.cpp` 存在：每个 `extern "C"` 函数签名、参数 `(ptr_addr, byte_len)` 约定、返回值与错误码含义、需要 `package.blood` `c_sources` 追加的文件路径与 `libs` 是否需要追加；
   - 可直接粘贴进 `src/main.blood` 的接线指导（`panel_id` 是逻辑面板编号：弹窗面板复用现有弹窗表面，设置 `panel_id = <号>`、`panel_w = 模块.W`、`panel_h = 模块.H` 并在弹窗 draw/hit 分支按 `panel_id` 分派，**不占新 surface 槽位**。协调者已预分配逻辑 `panel_id`：`19 = panel_weather`、`20 = panel_shot_history`、`21 = panel_wallpaper`；设置扩展页属于设置面板 `panel_id = 5` 的内部页签绘制 helper，不分配新 `panel_id`。菜单 cmd 已预登记：`508` 天气、`509` 截图历史、`510` 壁纸——**默认全部放顶级菜单，不进「面板与工具」**，避免改变「面板与工具」项数断言；其它未登记 cmd 不要擅自编号，在契约写建议名由协调者分配）；
   - 安全红线说明（哪些动作必须由用户点击显式触发、哪些测试方式绝对禁止）；
   - 诚实说明哪些 PRD 子项模型已覆盖、哪些仍需宿主原生支持或实机验证。
3. 写状态文件到 `E:/CodingXM/Tidebar/.collab/prd-wave/status/<你的标识>.md`（基线、commit、`blood test -k` 精确 `picked/passed` 数字、`blood check` 结果、`cl` 探针断言通过数、遗留风险）。
