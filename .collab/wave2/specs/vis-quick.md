你是 Tidebar Wave 3「视觉质感精修」的 **Quick Settings（快捷设置）质感精修** worker（Claude Code，独立子工作树，基于当前 main）。目标：把目前「大块紫色卡堆叠」的快捷设置升级成 **Smooth 级 Quick Settings**（参考 `E:/tmp/smooth-repo/docs/images/dark.jpg` 左下面板 与 `light.jpg` 左下面板）。

## 严格文件边界
- 只允许修改：**`src/panel_quick.blood`**（含文件内 `test`）。不改 `main.blood`、`win/*`、`sys_ext`、`draw.blood` 或任何其它仓库文件。
- 可写共享路径：`E:/CodingXM/Tidebar/.collab/wave2/CONTRACT-VIS-QUICK.md`、`E:/CodingXM/Tidebar/.collab/wave2/status/vis-quick.md`。
- 禁止运行 GUI / `dist/tidebar.exe` / `taskkill`（integrator 正在独占 GUI）。验证只用 `blood check` 与 `blood test -k panel_quick`（以及全量 `blood test`）。

## 先读代码（必须）
- `src/panel_quick.blood`（现状：W=400 H=468，`hit(x,y)`、`click(id)`、`draw(px,py,p)`；直接读 `tidebar.bridge_sysext.Native` 硬件状态、写回通过 bridge；`main.blood` 顶层已 `provide { tidebar.bridge_sysext.Native }` 与 `tidebar.bridge.Win`）。
- `src/main.blood` 的 quick 点击分支（`grep "panel_quick" src/main.blood`）：目前 `let qid = panel_quick.hit(...)`；宿主特殊处理 `qid == 900`（跳剪贴板面板）、`901`（跳计时器面板）、`902`（打开截图遮罩），其它 id 调 `panel_quick.click(qid)`（`click` 返回 i32）。同时 `panel_quick.W/H` 决定窗口扩窗尺寸（`panel_w = W; panel_h = H`）。
- `src/sys_ext_bridge.blood` / `win/sys_ext.cpp` 导出的全部读写接口（音量读/写/静音、亮度读/写（无 DDC/CI 时 brightness 不可用标志）、Wi-Fi 状态/SSID/信号、蓝牙开关、电源计划列表/循环、电池 present/pct/charging、`brightness_set` 等——以 `sys_ext_bridge.blood` 实际函数名为准，不要臆造）。注意 integrator 刚给 `sys_ext.cpp` 加了缓存（你工作树里 `sys_ext_bridge.blood` 签名不变，照常调用即可）。
- 视觉参考图：用 Read 打开 `E:/tmp/smooth-repo/docs/images/dark.jpg` 与 `light.jpg` 仔细看左下角 Quick 面板。

## main.blood 兼容要求（保证零 main.blood 改动也能工作）
必须保留旧签名可用：`W`、`H`（尺寸可微调，例如 `W=400 H=500` 以内，保持 `W ≤ 420`、窗口总高 ≤ 工作区；若改 W/H 必须在契约写明让 integrator 更新 verify-panels）、`pub fn hit(x: f32, y: f32) -> i32`、`pub fn click(id: i32) -> i32`、`pub fn draw(px: f32, py: f32, p: tidebar.palette.Palette)`（`needs` 按实际调用的 bridge 声明，main 已 provide）。内部 `hit` 与 `draw` 必须用**同一套几何**，`draw` 内每个形状/文字中心都在 `[0,W]×[0,H]` 面板内。

## 视觉与交互设计（Smooth 质感）
1. **2×2 磁贴区（Smooth 风）**：圆角卡（`p.tile` 柔和底、圆角 14–16，选中/开启态可用 `with_alpha(p.accent, 0.18)` 或实心 accent 仅用于主开关），左上有**小圆形图标座**（28–30 DIP 圆，accent 12–20% 底）内画**矢量小图标**（用 `draw.circle`/`rr`/`rrs`/`arc` 画 Wi-Fi 弧线、蓝牙符号、太阳（亮度/深色）、月亮（勿扰）等；不要依赖 emoji 字体），右侧/下方：
   - Tile 1「Wi-Fi」：图标 + 标题 `Wi-Fi` + 副标题 SSID（或「未连接」）+ 右侧小 `›`（只读展示也行，点击可开网络设置或 no-op；若点它没真实动作就画成纯信息磁贴）。
   - Tile 2「蓝牙」：图标 + `蓝牙` + 副标题 `已开启`/`已关闭`；点击调用现有蓝牙切换 bridge（沿用现有 ID_BT 功能）。
   - Tile 3/4：选一个平滑有用的功能对，优先「深色模式」（跟随当前主题状态显示 `浅色`/`深色`；若没有真实系统主题设置 bridge，**不要**伪造系统开关——可改为「电源」磁贴：标题 `电源` + 副标题当前电源计划名（平衡/高性能等）+ `›` 点击循环电源计划，已有 `ID_POWER` 真实可用！）和「截图」（`902`，宿主跳截图面板）或「剪贴板」（`900`）或「计时器」（`901`）。**优先全部用有真实后端/宿主动作的磁贴**（蓝牙、电源、截图、剪贴板/计时器）；信息型 Wi-Fi 磁贴保留在顶部组合里很好（Smooth 的 Wi-Fi 也可点右侧 ›，可设置 `›` 点击打开 `ms-settings:network`（`open_target`? sys_ext 有没有 open_settings? 若没有则信息磁贴纯展示，不返回假 id））。
2. **滑条（Smooth 核心特征：内嵌图标的全宽胶囊滑条）**：
   - 音量滑条：一条高 34–40 DIP 的宽圆角胶囊轨道（圆角=半高，底色 `p.tile`），左侧内嵌扬声器小图标（在轨道内左侧 x≈pad+22 画圆底小喇叭/文字图标），轨道左侧已填充部分用 `p.accent`（音量百分比），右侧/上方显示数值 `42%`（或轨道外右方，或条内居中——Smooth 是整条宽胶囊填充 accent 到百分比、左端图标叠在填充上、数值可放右上/不显示也行，参照 `dark.jpg`：亮度条和音量条就是两条宽胶囊，内左小图标，填充为淡紫 accent，非常干净！）。**点击轨道任意位置直接把音量设为对应百分比**（`hit` 返回 id 段编码百分比或固定轨道 id 由 click 无法拿到 x——`click(id)` 只有 id 没有 x！解决：把音量轨道横向分成 **10 个等宽段**，id 用 `VOLUME_SEG_BASE + k`（如 `100 + k`，k=0..9 对应 10%..100%，配合段上左部减/细调可选），或者 `hit` 根据 x 算 `10..100` 步进 5% 的 id（`id = pct` 落在 `20..200` 中不与其它按钮冲突的区间，如 `500 + pct`（pct 0..100，步进 5 或 2）），`click(id)` 解出 pct 调 `set_volume(pct)`。这样点滑条哪里就是多少音量，手感极顺！同样支持滚轮/±键不在 quick 键盘流可不接）。
   - 亮度滑条：同样一条宽胶囊轨道 + 内左太阳图标 + accent 填充；**仅当硬件亮度可用时显示**（检测 `brightness supported` bridge，保持现有不可用就不画的逻辑）。可用时同样分段 id（`600 + pct`）点击直接设亮度。
   - 静音：小型胶囊按钮 `静音`/`已静音`（放在音量行标题右侧或滑条旁），调现有静音 bridge。
3. **快捷小图标宫格（Smooth 的 2 行小磁贴）**：一排或两排小圆角方格（如 4 列 × 2 行，每格内画小符号/图标 + 下方 10pt 小标签）：从**真实可用**的功能里挑 4–8 个：`截图`(902)、`剪贴板`(900)、`计时`(901)、`静音`(现有 mute id)、`电源`(现有 cycle power 或留给磁贴)、`深色`（仅当真实可切）等——避免无后端假动作，不足 8 个就少画或放大间距留白，质感优先于数量。
4. **页脚（Smooth 底栏）**：左侧电池图标（小矩形 + 正极小凸点 + 内部填充比例表示电量，纯色）+ `98%` + `充电中`/`剩余` 小字（读现有电池 bridge）；右侧画 2 个圆角小图标按钮：设置（齿轮符号或 `⚙` 字形不行就用几何/简短文字「设置」→ 新增 host id `903` 让 integrator 接打开设置面板；为**零接线可用**，也可以只画「电池 98% · 电源计划」信息页脚，不为假按钮留空）。把额外 host id（若定义 903..）写进契约供 integrator 选择接线；默认 `click(903)` 先返回 0 不做事，保证安全。
5. **留白与配色**：卡片底色克制（`p.tile` / `with_alpha(p.text, 14)`），去掉大面积高饱和紫底；卡片间垂直间距 12–14 DIP；底部留白均匀不塌；字号：磁贴标题 13 `p.text`（weight 1/2）、副标题 10.5–11 `p.dim`、滑条标签 11.5 `p.dim`。整面板高度紧凑协调（如 `W=400 H=470~500`），所有元素不重叠、不越界。

## 测试与交付
- 单测：更新/新增 `test "panel_quick ..."` ≥ 12 条：所有几何在面板内、hit 与按钮 rect 一致、滑条分段 id 与百分比映射（点击 x → pct，单调、夹取 0..100）、无亮度硬件时亮度区命中 -1、页脚/宫格 id 不冲突、`click` 对宿主导航 id（900/901/902）与未知 id 安全不执行危险动作（单测里不要调改变系统音量/蓝牙的 bridge！纯几何/id 映射函数做测试，或把 `click` 的纯映射部分拆 `action_for_id(id)` 测试）。
  - 注意：现有 `blood test` 可能已有 `panel_quick` 测试，测试里**绝不能调用会真改系统音量/蓝牙/电源的 `click` bridge**——把纯映射拆出来测纯函数（查现有 `panel_quick` 测试怎么做的，沿用其安全做法）。
- `blood test -k panel_quick` 全绿，`blood check` ok，`blood test` 全绿。
- 写 `CONTRACT-VIS-QUICK.md`（W/H、id 表与对应宿主/bridge 行为、哪些 id 需要 integrator 在 main.blood 补分支（默认希望只有已有 900/901/902 之外最少新增，或 0 新增）、布局尺寸对 `verify-panels.py` 的影响、视觉要点）；更新 `status/vis-quick.md`；子工作树分支 commit 仅 `src/panel_quick.blood`，worker_done 简明回报。目标 35 分钟内。
