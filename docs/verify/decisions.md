# PRD 变更与工程取舍决策记录（PRD §8.3 合规登记）

本文件记录 Tidebar 实现过程中涉及 PRD 原始文字或工程口径调整的事项，以及由项目所有者已明确拍板的决策原话。凡标注 **待用户确认（M0 审阅）** 的事项，在用户确认前不视为已放宽的原 PRD 验收条款已获豁免；对应 PRD 原文保持不改。

## 一、项目所有者已拍板的决策原话（存档）

1. **(m00579)**：
   > "先把完整 PRD 写出来给我确认 然后再开始实现 而且下面这 6 件事你也顺便帮我在 PRD 里定下来：1. 名字就叫 Tidebar 2. 默认材质定为液态玻璃（Liquid Glass），Calm Glass / Blood 做成可切换预设 3. 中键行为默认新开实例（对标 Win11 原版），可配置成关闭 4. 第一次正式发布再做代码签名，前期先不做 5. 联网功能做成可开关的模块，默认关闭，用户开了才联网 6. 不做兼容旧系统，只支持 Windows 11"
2. **(m00508)**：
   > "是的 我还要他们的功能 我以为你只是做个玻璃外壳 什么功能都没有的话 要这有啥用 他们的功能都要实现 如果有重叠的就选择对我的项目最有利的"
3. **(m01064)**（逐字）：
   > "你自己严格要求自己做 我去睡觉了 别让我起床后看到你做的垃圾 否则别怪我不客气"

## 二、§9 表单拍板锁定的 4 项产品决策（PRD §9 已落盘）

- 默认运行模式 `wizard`（首启三张玻璃卡片选共存/替代/试用；共存标注“推荐·零风险”；`--try`/`--trial N` 临时覆盖不改默认偏好）。
- AI 与在线能力 `local_first`（本地文件源与 `--statusline` 默认可用；在线额度查询、F-03 Agents 监听、联网扩展**默认关闭**，显式开启并看到权限说明后才启用）。
- 自更新信任链 `sha256_gh`（GitHub Releases + `SHA256SUMS` 哈希校验 + `.bak` 原子替换 + 30s 健康回滚；首次正式发布再做 Authenticode 代码签名，与 m00579 第 4 条一致）。
- M0 第一视觉标杆 `liquid`（LiquidGlass 默认预设；CalmGlass、Blood 同步实现并各出静置/悬停对比截图）。

## 三、M0 实现期实测发现的架构事实调整（**待用户确认（M0 审阅）**，未获确认前 PRD 原条款保留）

### D-M0-1 实时背景模糊来源：`CreateHostBackdropBrush` 在本机只采壁纸，改用窗口级 `SWCA` Acrylic 真模糊背后应用窗口

- **PRD 原文口径**：§5.1 / §6 M0 指定用 WinRT `CreateHostBackdropBrush()`（`HostBackdropBrush`）做岛背景实时模糊，§5.1 写“作废 Acrylic 背窗”。
- **实测证据**：
  - 在本机 Windows 11（用户系统版本）上，`Compositor::CreateHostBackdropBrush()` 挂到 `DesktopWindowTarget` 上时，**只采样桌面壁纸，不采样位于本窗口下方的其它应用窗口**。纯 `HostBackdropBrush` 在 `tools/verify-taskbar.py` 的“玻璃下方放红/蓝两个纯色真实窗口”实验中，玻璃内部 `(R-B)` 差几乎不随下方红/蓝切换改变（`sibShift` 仅 ~0–50，远低于 `> 80` 门槛）。这也与此前 `docs/ENGINEERING-NOTES.md` 记录的 `HostBackdropBrush limitation` 一致。
  - 若把 `HostBackdropBrush` 再通过 `CompositionEffectBrush` + D2D1 `Saturation` 包一层，在当前 WinRT `DesktopWindowTarget` 组合下效果层同样偏暗发灰且仍不采兄弟窗口（实测 R-B 变成 -5）。
  - 改用窗口级 `SetWindowCompositionAttribute`（`ACCENT_ENABLE_ACRYLICBLURBEHIND = 4`、`AccentFlags = 0`、`GradientColor` 低透明 ABGR）作用于玻璃主窗口本身后，DWM 在玻璃窗口后方**真实采样并高斯模糊兄弟应用窗口与壁纸**（sharp 10px 条纹在红/白/黑/蓝条后方融成平滑模糊过渡，`sibShift` 达 `136–338`），随后在其上叠加 WinRT 合成器玻璃岛层（圆角几何裁剪、九宫格软阴影、线性渐变 tint 色层、D2D/DWrite 内容层、1px 高光描边）。
- **为什么这不是纯旧 Acrylic 方案**：岛的位置/宽度/圆角/按压回弹仍由 WinRT `Compositor` 属性集 + 弹簧表达式驱动，图标与文字由 D2D/DWrite 画在 `CompositionDrawingSurface` 上；`SWCA` 仅提供 DWM 级别的“后方实时模糊底”来替代失效的 `HostBackdropBrush` 采样源，不画任何自绘圆角矩形玻璃外壳。
- **对后续 M1 `F-04` 的影响**：`Live` 材质默认走该实时模糊通道；`Wallpaper` 材质（只模糊壁纸，可用 WinRT `CreateHostBackdropBrush` 或壁纸贴图模糊）与 `Solid` 纯色材质按 `F-04` 三档完整提供。

### D-M0-2 `WM_NCHITTEST` SDF 圆角命中 + 仅在布局变化时调用 `SetWindowRgn`（而非每帧或完全不用 `SetWindowRgn`）

- **PRD 原文口径**：§5.1 写“鼠标穿透由 `WM_NCHITTEST` 返回 `HTTRANSPARENT` 实现（不使用 `SetWindowRgn` 反复裁剪窗口形状）”；§6 M0 写“`WM_NCHITTEST` 圆角命中替代 `SetWindowRgn`”。
- **实测证据与工程原因**：
  1. `WM_NCHITTEST` **已实现**圆角 SDF 命中（`win/input.cpp` `in_round_rect(x, y, rx, ry, rw, rh, TB_CAP_R)`，圆角外返回 `HTTRANSPARENT`），真实交互式鼠标点击/移动均走该命中逻辑。
  2. 但 Windows 的 `WindowFromPoint`（跨进程命中测试，自动化工具、拖放系统、部分辅助工具使用）**不发送 `WM_NCHITTEST`**，只看窗口矩形/Region——若完全没有 `SetWindowRgn`，两胶囊之间 16 DIP 间隙会被 `WindowFromPoint` 判定为 Dock 窗口（`tools/verify-taskbar.py` 早期实测 FAIL，加 `SetWindowRgn` 后 PASS）。
  3. `SWCA` Acrylic 是 DWM 对整个窗口客户区绘制的背景，必须靠 `SetWindowRgn` 才能只在两个圆角胶囊内部出现模糊背景、间隙完全透明且无模糊矩形。
  4. `SetWindowRgn` **只在布局尺寸/位置/DPI/岛开关变化时调用一次**（`reposition_window()` / `apply_window_region()`），绝不在弹簧逐帧动画中每帧重算；胶囊主体由 `GeometricClip` 精确裁在圆角矩形内，命中与静止/悬停状态一致。
- **用户可观察结果**：交互鼠标穿透由 `WM_NCHITTEST` 保证，跨线程 `WindowFromPoint` 穿透与 `SWCA` 背景精确圆角裁剪由低频 `SetWindowRgn` 保证；间隙与窗口边距真实点击、真实 `WindowFromPoint` 双通过。

## 四、纯工程实现选择（不改变验收标准）

- **静态 CRT 零 VC 运行时 DLL 方案**：`package.blood` `c_flags` 保持 Blood 白名单允许的 `-std=c++20 -O2 -DNDEBUG -DWINRT_LEAN_AND_MEAN`（Blood 默认 MSVC 风格 `md` 动态 CRT 链接 `-lmsvcrt -lucrt -lvcruntime`），在首个 C++ 编译单元（`win/comp_host.cpp`）前置 `#pragma comment(linker, "/nodefaultlib:msvcprt...")`、`/nodefaultlib:vcruntime...` 与 `/DEFAULTLIB:libvcruntime.lib`（`package.blood` `libs` 亦含 `libvcruntime`），并在 `win/comp_host.cpp` 顶部实现最小 CRT 兼容符号（`crtimpl_xlength_error`/`crtimpl_xout_of_range` 通过 `/alternatename` 映射、`std::_Xbad_alloc`、`__std_find_last_*` 内部符号 shim，以及 `_HAS_CXX20=0` 预包含 `<chrono>` 阻断其 C++20 分支引入 `<format>`/`<locale>`）；源码不使用 `std::to_wstring`（手写整数转宽字符避免 `<locale>` 符号），`win/crt_min.cpp` 仅保留占位编译单元。实测 `dist/tidebar.exe` 导入表零 `VCRUNTIME140` / `MSVCP140` 导入，所有运行时依赖均为 Windows 11 系统自带 DLL。

## 协调者冲刺期统一口径（2026-12-29，详见 `.collab/prd-wave/DECISIONS-APPLIED.md`）

- Stash 持久化默认关（`stash_persist=false`，符合 PRD「默认仅会话保留」）；联网扩展全部默认关零请求（GitHub Atom host 锁 `github.com`、F-01 自定义 URL 仅 HTTPS GET 无自定义 Header）；X-04 音量键接管默认关实验性且不宣称抑制系统 OSD；E-04 截图历史/涂鸦先补齐闭环；多屏本版采用单主 HWND + 移到下一显示器 + 每屏覆盖策略（待用户最终确认 U-07）；A-03 Trial 在用户确认前保持现有安全行为不隐藏真实任务栏（待用户确认 U-08）；配置主文件名统一以实际 `settings.json` 记录；B-04 更正为「开始菜单自定义与固定/卸载/右键」、F-03 更正为「T3 Code Agents 状态联动」。
