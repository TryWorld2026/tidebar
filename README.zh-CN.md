# Tidebar（潮汐栏）

为 Windows 11 做的克制系「液态玻璃」停靠栏——核心逻辑用 **Blood** 语言编写，底层平台壳用一层极薄的 **C++ Win32 / DWM / DirectComposition / Direct2D** shim。

[English README](README.md)

> **当前里程碑 M0（已跑通的玻璃与物理底座）。**
> M0 已经在你这台机器上实机验证：真·亚克力桌面模糊 + D2D 预乘 alpha 玻璃高光层叠加、150% DPI 下单重坐标变换不糊不溢出、弹簧放大物理、矢量图标 + 时钟绘制，全部状态逻辑为可单测的纯 Blood 函数。
> 实测**鼠标移开静止时全机 CPU 占用约 0.02%**、**工作集内存约 52 MB**、8/8 单测通过、关窗退出码 0。
>
> **边界说清楚**：M0 还**不是完整的任务栏替代品**——暂不接管系统任务栏按钮、系统托盘、电池/音量/网络弹窗，固定 3 个演示应用槽位（点击可真实启动资源管理器、终端、Edge）。这些属于 M1/M2（见文末路线）。

## 实机效果

| LiquidDark 液态暗色（`--demo --liquid`） | LiquidLight 奶白磨砂（`--demo --liquid --light`） |
| --- | --- |
| ![LiquidDark](design/m0-glass-dark.png) | ![LiquidLight](design/m0-glass-light.png) |

*两张都是 `dist/tidebar.exe` 实机截屏（后面放了一个开着的浏览器窗口）：玻璃里浏览器文字和头像的模糊来自 Windows 真 Acrylic，而不是把背景截一张图糊上去。*

## 分层设计（为什么玻璃有质感）

- **底层：DWM Acrylic 真模糊**
  - `SetWindowCompositionAttribute` 开启 `ACCENT_ENABLE_ACRYLICBLURBEHIND`，桌面壁纸和背后的窗口实时模糊；
  - `DWMWA_SYSTEMBACKDROP_TYPE` 设为 `DWMSBT_NONE`，避免 DWM 默认背景把我们的圆角胶囊盖住或搞出 1px 杂边；
  - `ACCENT_ENABLE_ACRYLICBLURBEHIND` 的 `dwFlags` 设 `0`（不强制画系统边框）。
- **上层：D2D 预乘透明层（画在 Acrylic 上面）**
  - 交换链使用 `DXGI_ALPHA_MODE_PREMULTIPLIED` + `D2D1_ALPHA_MODE_PREMULTIPLIED`，`Clear` 全透明；
  - 胶囊填充、1.3px 高光描边、顶部高光条、悬浮磁贴底、矢量图标、运行指示蓝点、Segoe UI 时钟全部用 Direct2D/DirectWrite 画在这一层，透过半透明底色看到的就是下面模糊过的画面。
- **Blood 与 C++ shim 分工**
  - Blood 管全部策略和状态：主题 token（4 套玻璃预设）、命中测试、高斯放大曲线、阻尼弹簧积分、12/24 小时时钟格式化、事件循环；
  - C++ shim 只管 Windows 平台活：窗口与消息泵、DWM 属性、D3D11/DXGI/DComp 交换链、D2D/DWrite 绘制原语。
  - 编译直接由 `package.blood` 的 `ffi.windows.Link.c_sources` 把 `win/shim.cpp` 一起编译链接进单个 `tidebar.exe`。

## 构建、测试与运行

需要 Blood 工具链在 PATH 里（Windows 10/11）。

```bash
# 跑纯逻辑单元测试
blood test --all-errors

# 编译独立 GUI 可执行文件
blood build -o dist/tidebar.exe

# LiquidDark 演示（自动模拟鼠标扫过图标）
./dist/tidebar.exe --demo --liquid

# LiquidLight 演示
./dist/tidebar.exe --demo --liquid --light

# 自检测试：跑 90 帧演示后自动关窗并以退出码 0 结束
./dist/tidebar.exe --self-test
```

### 交互与启动参数

- **鼠标悬停图标**：按距离高斯衰减放大 + 弹簧抬升过冲；
- **点击图标**：给弹簧一个速度脉冲（Q 弹一下）并真实启动应用：0 号资源管理器、1 号 Windows Terminal（无 `wt.exe` 自动退回 `cmd.exe`）、2 号 Edge；
- **点击时钟胶囊**：循环切换四套玻璃预设 `Dark → Light → LiquidLight → LiquidDark`，同时联动系统 Acrylic 深浅色调；
- 参数：`--light`（浅色玻璃）、`--liquid`（液态玻璃，加 `--light` 变奶白液态）、`--demo`（自动扫描演示）、`--self-test`（自检退出）。

## 实测数据（16 逻辑核，2560×1600 @ 150% DPI）

| 指标 | 静止（鼠标移开，无 `--demo`） | 演示中（`--demo --liquid` 连续弹簧） |
| --- | --- | --- |
| CPU（占整机 16 核比例） | **0.0195%**（约单核 0.31%） | **0.62%**（约单核 10%） |
| 工作集内存 WorkingSet | **51.62 MB** | **53.32 MB** |
| 私有内存 Private | **55.69 MB** | **57.29 MB** |
| 正常关窗退出 | **退出码 0** | **退出码 0** |

单元测试 **8/8 通过**。其中 12 小时制单测真的提前抓到一个线上会出的 Bug：两位小时 `10` 和 `11` 被送进只处理 `0..9` 的数字字符函数，中午/上午十点、十一点会显示成 `9:00`。修复后全绿。

## 路线图

- **M0（已完成）**：玻璃渲染管线 + DPI 正确映射 + 弹簧物理 + 纯 Blood 模块与单测 + 实机截图与性能测量工具。
- **M1（下一步）**：接入系统真实任务窗口（`Shell_TrayWnd` / AppUserModelID）、真实应用图标与运行态、点击激活/最小化、贴靠任务栏位置与隐藏系统原任务栏、多显示器支持。
- **M2**：系统托盘收纳弹窗、时钟日历弹窗、网络/音量/电量指示与快捷面板、自定义热键与设置。

## 工程笔记与协议

- Blood 所有权、`test` 内联语法、DPI 双缩放坑、PowerShell 截图坐标系坑等细节记录在 [`docs/ENGINEERING-NOTES.md`](docs/ENGINEERING-NOTES.md)。
- 代码协议：MIT（见 `LICENSE`）。独立实现，未复制 `blood-bar` 的任何源代码。
