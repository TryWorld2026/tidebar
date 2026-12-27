# Tidebar（潮汐栏）

为 Windows 11 做的「液态玻璃」停靠栏——核心逻辑用 **Blood** 语言编写，底层平台壳用一层薄 C++ Win32 / DWM Acrylic / DirectComposition / Direct2D shim。

[English README](README.md)

> **当前形态**：两个彼此分离的悬浮琉璃胶囊——应用胶囊 + 14 DIP 呼吸间隙 + 时钟胶囊。每个胶囊有真实的 Windows Acrylic 实时背景模糊、16 层柔和外投影、多层渐变琉璃体色、顶部镜面高光、4 段渐变边缘高光线；应用图标用 128×128 高清真图标直接“浮”在玻璃上（平时不套方块底托，悬停才浮出柔光胶囊）。点击时钟可在 4 套琉璃预设间循环切换。

| 液态暗色 LiquidDark（默认） | 珍珠奶白 LiquidLight（点击时钟或加 `--light`） |
| --- | --- |
| ![LiquidDark](design/liquid-glass-dark.png) | ![LiquidLight](design/liquid-glass-light.png) |

*两张都是 `dist/tidebar.exe` 在 Windows 11（150% 缩放）下的未修图实机截屏。玻璃里的模糊来自 Windows 真 Acrylic 实时模糊背后的桌面和窗口，不是截屏糊图。*

**边界说清楚**：当前仍是琉璃停靠栏原型，**不是完整的任务栏替代品**——固定 3 个应用槽位（点击启动资源管理器、终端、默认浏览器）+ 时钟，暂不接管系统任务栏按钮、系统托盘、电池/音量/网络弹窗（见文末路线）。

## 为什么是“真液态玻璃”质感

- **双 HWND 夹心结构（下模糊、上光学）**
  - 后层窗口 `TidebarBlur`：用 `SetWindowCompositionAttribute` 开启 `ACCENT_ENABLE_ACRYLICBLURBEHIND` 真模糊，并用 `SetWindowRgn` 把模糊区域严格裁剪成**两个圆角胶囊的并集**——两个胶囊之间的缝隙完全不挂模糊，彻底分开。
  - 前层窗口 `TidebarGlassWnd`：`WS_EX_NOREDIRECTIONBITMAP` + DirectComposition + D2D 预乘 alpha 交换链，清屏全透明。在这层画 16 层柔和外投影、烟熏/奶白琉璃渐变体色、顶部镜面高光带、4 段渐变高光线、悬停辉光，以及带柔和阴影的 DirectWrite 时钟文字。鼠标点击由前层接收，Acrylic 紧贴在它正下方，模糊正好透上来。
  - 为什么拆成两个 HWND？实测把 `SetWindowRgn` 直接套在带 `WS_EX_NOREDIRECTIONBITMAP` 的 DComp 窗口上会干扰胶囊外柔和投影和边缘表现；拆成两层后各自干净。
  - 为什么不用 WinRT `CreateHostBackdropBrush`？本机实测它只采到桌面壁纸颜色、采不到背后的应用窗口；而 `SWCA` Acrylic 能稳定模糊背后的应用窗口。
- **图标直接浮在玻璃上**：通过 `PrivateExtractIconsW` 提取 128×128 高清图标（资源管理器金黄文件夹、终端蓝、Edge 青色），预乘 alpha 后缓存为 D2D 位图。平时底托 alpha 为 `0`，鼠标悬停才显示一圈柔光底托。
- **弹簧物理全在纯 Blood 里**：阻尼简谐振子 + 子步积分（`physics.step`），悬停有回弹过冲，点击给向上冲量 Q 弹一下；掉帧 dt 会被钳制并细分子步，永远不会爆。
- **静止零渲染**：只有鼠标事件、整分钟跳动、主题切换或弹簧未停稳时才重绘；静止时循环 `sleep_ms(100)`，不碰 D2D、不提交帧。

## 构建、测试与运行

需要 Windows 10/11 和 Blood 工具链（`blood` 0.0.25+）。

注意 Blood 0.0.25 的入口命名：`package.blood` 里写的是点号全限定符号 `entry: "tidebar.main.main"`。如果给 `blood build` 传模块名 `tidebar.main`，会报误导性的 `expected exactly one build entry: tidebar.main`。另外 `blood build` 会拒绝存在未接线/死导出函数的工程，可用 `blood lint --dead --entry tidebar.main.main` 自查（当前为 0 findings / 0 dead）。

```bash
# 跑纯逻辑单元测试
blood test

# 编译独立 GUI 可执行文件（自动把 win/shim.cpp 编译链接进去）
blood build -o dist/tidebar.exe

# 默认液态暗色（交互模式）
./dist/tidebar.exe

# 珍珠奶白液态玻璃
./dist/tidebar.exe --light

# 自动扫动演示（截图用）
./dist/tidebar.exe --demo

# 自检：跑 61 帧演示后自动关窗，以退出码 0 结束
./dist/tidebar.exe --self-test
```

### 交互与启动参数

- **鼠标悬停图标**：按距离连续放大 + 弹簧抬升 + 柔光底托；
- **点击图标**：给弹簧一个速度脉冲（Q 弹）并启动应用：0 号资源管理器、1 号终端（`wt.exe` 失败退回系统终端）、2 号默认浏览器；
- **点击时钟胶囊**：循环切换 `LiquidDark → LiquidLight → Dark → Light → LiquidDark`，同时联动后层 Acrylic 色调和前层琉璃体色/高光线/文字色；
- **关窗（`Alt+F4` / `WM_CLOSE`）**：退出码 `0`，实测约 **0.04 秒**干净退出。
- 参数：`--light`（浅色奶白琉璃）、`--smoked`（经典烟熏琉璃）、`--demo`（自动扫动演示）、`--self-test`（自检退出）。

## 实测数据（当前版本，2560×1600 @ 150% DPI）

| 指标 | 实测结果 |
| --- | --- |
| 单元测试 | **9 / 9 通过**（`blood test`）；`lint --dead` **0 findings / 0 dead** |
| 静止 CPU（鼠标移开、非 `--demo`） | `GetProcessTimes` 实测 4.01 秒内消耗 **`0.000` CPU 秒**（单核 **0.00%**） |
| 工作集内存 WorkingSet | **约 63–70 MB**（双层窗口 + D3D/D2D 上下文 + 高清图标缓存） |
| 点击时钟切浅色验证 | 发送真实鼠标按下/抬起消息后，时钟区平均 RGB 从暗色 `(34.8, 38.9, 44.9)` 变为奶白 `(183.3, 183.7, 184.0)` |
| 正常关窗退出 | `WM_CLOSE` 退出码 **0**，耗时约 **0.04s** |

## 重新生成预览截图

`tools/capture-preview.ps1` 启动程序后按类名 `TidebarGlassWnd` 找到前层窗口（避免双窗口下误拿后层模糊窗口），以物理像素截屏，再发 `WM_CLOSE` 校验退出码：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools/capture-preview.ps1 `
  -OutPng design/liquid-glass-dark.png -LaunchArgs "--demo"
```

## 路线图

- **M1（下一步）**：接入系统真实任务窗口（`ITaskbarList` / AppUserModelID）、真实运行图标与活跃指示、点击激活/最小化、贴靠并隐藏系统原任务栏、多显示器支持。
- **M2**：系统托盘收纳弹窗、时钟日历弹窗、网络/音量/电量指示与快捷面板、自定义热键与设置。

## 工程笔记与协议

- Blood 所有权、0.0.25 入口规则、DPI 双缩放坑、Win11 玻璃模糊选型坑等细节见 [`docs/ENGINEERING-NOTES.md`](docs/ENGINEERING-NOTES.md)。
- 代码协议：MIT（见 `LICENSE`）。独立实现，未复制 `blood-bar` 的任何源代码。
