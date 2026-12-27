# Tidebar

Windows 11 液态玻璃 Dock，用 **Blood** 编写，只配一层很薄的 C++ 原生 shim（Win32 / DWM Acrylic / WinRT Compositor / Direct2D）。

> **当前里程碑：M0 — 玻璃骨架。** 两个分离的悬浮玻璃胶囊（动态宽度的应用胶囊 + 时钟胶囊）：真实的桌面模糊、镜面高光描边、柔和投影、直接浮在玻璃上的真实应用图标、基于距离的弹簧放大，以及三档可切换预设：**LiquidGlass**（默认）、**CalmGlass**、**Blood**。

| LiquidGlass（默认） | CalmGlass | Blood |
| --- | --- | --- |
| ![LiquidGlass](docs/verify/m0/liquid-rest.png) | ![CalmGlass](docs/verify/m0/calm-rest.png) | ![Blood](docs/verify/m0/blood-rest.png) |

*`dist/tidebar.exe` 在 Windows 11 150% DPI 下的真实截屏，未做修图。胶囊里的模糊来自 Windows Acrylic 对窗口后方内容的实时模糊，不是静态壁纸图。*

**范围边界：** M0 是可用、轻量的任务栏，还不是完整 shell：最多 `MAX_GROUPS = 14` 组（每组最多 32 个窗口，暂无 `+N` 溢出角标），没有系统托盘、日历 / 网络 / 音量弹层、自动隐藏、开始菜单 / 搜索 / Alt-Tab。完整 50 项待办与状态见 [`docs/PRD-STATUS.md`](docs/PRD-STATUS.md)、[`docs/PRD.md`](docs/PRD.md)。

---

## 质感从哪来

1. **单个穿透 HWND：DWM Acrylic 实时模糊底 + WinRT Compositor 玻璃岛**
   - 实时模糊同级窗口：在 HWND 上用 `user32!SetWindowCompositionAttribute`（`ACCENT_ENABLE_ACRYLICBLURBEHIND = 4`），并用 `SetWindowRgn` 把模糊裁剪到两个圆角胶囊的并集，16 DIP 间隙和外边距保持透明。
   - 每个岛是一棵 `Windows.UI.Composition` `DesktopWindowTarget` 视觉树：九宫格 SDF 投影、圆角矩形 `GeometricClip` 主体（垂直 tint 渐变叠 D2D 内容表面）、1 px 渐变镜面高光描边。几何参数放在 `CompositionPropertySet` 里，由表达式动画驱动（宽度切换带弹簧）。
   - 为什么不用 `HostBackdropBrush`？在本机 Windows 11 上它只采样桌面壁纸，不模糊后方同级应用窗口；SWCA Acrylic 能模糊实时窗口。记录为 [`docs/verify/decisions.md`](docs/verify/decisions.md) 的 `D-M0-1`。
   - 点击穿透：`WM_NCHITTEST` 按每个胶囊的圆角 SDF 判定，外部返回 `HTTRANSPARENT`；窗口 region 只在布局 / DPI 变化时重建，同时保证跨线程 `WindowFromPoint` 正确（`D-M0-2`）。

2. **图标直接浮在玻璃上——静置无底托方块**
   - 分组图标按 `WM_GETICON`（`ICON_BIG` → `ICON_SMALL2`，35 ms 超时）→ 窗口类图标 → `SHGetFileInfoW` exe 图标依次解析，按组缓存为预乘 D2D 位图。静置 tile alpha 为 0；悬停显示柔和圆角 pill。

3. **纯 Blood 的弹簧物理**——子步进阻尼谐振子（`physics.step_row`），用真实 `GetTickCount64()` 帧间隔并钳在 4–50 ms：悬停放大 / 抬起带过冲、点击回弹、时钟悬停指示条。

4. **静止即零渲染**——只在指针事件、分钟跳变、预设切换、分组变化或弹簧未稳定时重绘；主循环阻塞在 `MsgWaitForMultipleObjectsEx`（`tb_wait_event`）：动画中 16 ms，稳定后 120 ms；每 500 ms 重新扫描窗口分组。

## 架构

```mermaid
flowchart LR
    subgraph Blood["Blood (src/*.blood)"]
        M["main.blood<br/>事件循环、输入策略"]
        P["physics.blood<br/>子步进弹簧"]
        L["layout.blood<br/>胶囊几何与命中检测"]
        T["theme.blood<br/>玻璃样式与色值"]
        R["preset.blood<br/>Liquid / Calm / Blood 调色板"]
        C["clock.blood<br/>12/24 小时格式化"]
        B["bridge.blood<br/>C FFI 声明"]
        M --> P & L & T & R & C
        M --> B
    end
    subgraph Native["原生 shim (win/*.cpp)"]
        CH["comp_host.cpp<br/>HWND、SWCA Acrylic、WinRT Compositor"]
        CN["content.cpp<br/>D2D 表面：图标、pill、圆点、DirectWrite 时钟"]
        WE["win_enum.cpp<br/>EnumWindows + AUMID 分组、图标、动作"]
        IN["input.cpp<br/>消息、命中检测、wait_event"]
        CH --- CN & WE & IN
    end
    B -- "extern \"C\" tb_*" --> Native
```

Blood 负责状态与策略（布局几何、命中检测、弹簧、预设 / 主题色值、12/24 小时格式化、事件分发）；C++ shim 负责 Win32 窗口 / region / WM_NCHITTEST、DWM Acrylic 属性、WinRT Compositor 视觉树、D2D/DirectWrite 内容、窗口枚举 / AUMID 分组与图标提取。

FFI 约定：字符串按 `(ptr_addr, byte_len)` 传，由 `std.ffi.CStr` 构造（Blood 的 `str` 是 24 字节值类型，绝不能直接当 C 字符串传）；`[T]` / `mut [T]` 形参展开为 `(ptr, len)`；非 `move` 结构体按 `const S*` 传。详见 [`docs/ENGINEERING-NOTES.md`](docs/ENGINEERING-NOTES.md)。

## 构建、测试、运行

需要 Windows 11 和 Blood 工具链（0.0.25+）。

```bash
blood test          # 纯逻辑单元测试
blood build -o dist/tidebar.exe
./dist/tidebar.exe              # LiquidGlass，可交互
./dist/tidebar.exe --light      # LiquidGlass 浅色
./dist/tidebar.exe --preset=1   # CalmGlass
./dist/tidebar.exe --preset=2   # Blood
```

`package.blood` 里 `entry: "tidebar.main.main"`（点分符号）。保持 `blood lint --dead --entry tidebar.main.main` 干净。

### 交互控制

图标是**真实打开的顶层窗口**，按 AppUserModelID 分组（回退：进程 exe 路径）。窗口带 `WS_EX_NOACTIVATE`，不抢焦点。

| 操作 | 效果 |
| --- | --- |
| 悬停在应用图标上 | 基于距离的弹簧放大 + 抬起 + 柔和悬停 pill |
| 左键点击应用图标 | 激活分组代表窗口；该组已在前台时再次点击→最小化 |
| 中键点击应用图标 | 新开实例（默认；`--middle=close` 关闭窗口，`--middle=cycle` 在组内轮换） |
| 在分组上滚轮 | 在组内切换窗口 |
| 点击时钟胶囊 | 循环切换预设 LiquidGlass → CalmGlass → Blood |
| 在时钟上滚轮 | 切换 12 / 24 小时制 |
| 右键点击时钟胶囊 | 干净退出 Tidebar（退出码 0） |
| 胶囊间隙 / 外边距 | 点击穿透：`WindowFromPoint` 返回下层窗口 |

### 命令行参数

| 参数 | 效果 |
| --- | --- |
| *（无）* | LiquidGlass 深色 |
| `--light` | LiquidGlass 浅色 |
| `--preset=1` | CalmGlass |
| `--preset=2` | Blood |
| `--middle=close` | 中键改为关闭窗口 |
| `--middle=cycle` | 中键改为组内轮换窗口 |

## 已验证结果（Windows 11，2560×1600 @ 150% DPI）

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| Blood 单测 / check / lint | `python tools/tests/run-blood-tests.py` | 18 / 18 通过，0 lint 告警，0 死代码 |
| 黑盒任务栏测试 | `python tools/verify-taskbar.py` | 14 / 14 PASS |
| M0 门禁 | `python tools/tests/m0_gate.py` | 9 / 9 PASS |
| 许可检查 | `python tools/check-license.py` | PASS |
| PRD 覆盖 | `python tools/check-prd-coverage.py` | PASS（50 个 ID 一一对应） |

要点：红 / 蓝背景实时模糊差异 `R-B = 136.7`（门禁 > 80）；3 秒空闲 CPU `0.000 s`；200 次岛开关循环泄漏 `GDI 0 / USER 0`；PE 导入表不含 `VCRUNTIME140`/`MSVCP140`；单实例互斥锁；3 预设静置 + 悬停截图含非空时钟文字像素。

## 文档

- [`docs/PRD.md`](docs/PRD.md) — 产品需求、50 个功能 ID、里程碑 M0–M8
- [`docs/PRD-STATUS.md`](docs/PRD-STATUS.md) — 各 ID 状态登记
- [`docs/ENGINEERING-NOTES.md`](docs/ENGINEERING-NOTES.md) — Blood FFI、合成器 / D2D 踩坑记录
- [`docs/verify/decisions.md`](docs/verify/decisions.md) — 决策与偏差记录
- [`THIRD-PARTY-NOTICES.md`](THIRD-PARTY-NOTICES.md) — 归属与许可说明

## 路线图

- **M0（完成）** — 玻璃骨架、FFI 契约、许可红线。
- **M1** — 核心 Dock 与外观引擎：多岛布局、实度 / 圆角调节、三种材质（Live / Wallpaper / Solid）、强调色与壁纸调色板、弹簧全面接入、拖拽排序、固定 pins、溢出、4 档尺寸、自定义图标、DWM 实时缩略图、右键菜单、自动隐藏、多屏、设置存储、blood-bar 继承项。
- **M2–M8** — 生存模式与防护栏、高风险 Spike（托盘、媒体键、音频、通知）、开始 / 搜索 / Alt-Tab、中央 pill / 媒体 / 首页 / 剪贴板 / 截图、快捷设置 / 托盘、AI 用量 / agents / 联网可选项、无障碍 / 国际化 / 更新器、打磨与发布。详见 PRD §6。

## 许可

MIT — 见 [LICENSE](LICENSE)。独立 clean-room 实现，仅做行为层面对标 Smooth 与 blood-bar（见 THIRD-PARTY-NOTICES.md）。
