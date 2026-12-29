# 状态 — mod-home-weather-wall（W5：M-04 天气面板 + M-09 Home 后三卡片 + M-10 壁纸面板）

- 工作树：`C:/Users/18225/orca/workspaces/Tidebar/mod-home-weather-wall`
- 分支：`TryWorld2026/mod-home-weather-wall`
- 基线：`5612171`（`chore: ignore runtime GUI mutex lock directories`）
- 交付 commit：`808a65de44b71fbd845a53a3f41ca302158a5a41`（仅 5 个新文件；未改任何已有源码；`git status --short` 为空）
- 新建文件：
  - `src/panel_weather.blood`（25 单测）
  - `src/panel_home_extra.blood`（16 单测）
  - `src/panel_wallpaper.blood`（21 单测）
  - `win/wallpaper_ext.cpp`（只读 / 纯内存 C ABI，`tb_wpx_*`）
  - `src/wallpaper_ext_bridge.blood`（纯 FFI 声明，不被测试模块 import）
- 契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-M04-M09-M10-PANELS.md`

## 验证（零 GUI、零外网、零壁纸写入；所有命令串行执行）

| 命令 | 结果 |
|---|---|
| `PYTHONUTF8=1 blood check` | `ok: check` |
| `PYTHONUTF8=1 blood test -k panel_weather` | `picked=25 executed=25 passed=25 failed=0 skipped=0 refused=0`（目标 ≥ 20） |
| `PYTHONUTF8=1 blood test -k panel_home_extra` | `picked=16 executed=16 passed=16 failed=0 skipped=0 refused=0`（目标 ≥ 15） |
| `PYTHONUTF8=1 blood test -k panel_wallpaper` | `picked=21 executed=21 passed=21 failed=0 skipped=0 refused=0`（目标 ≥ 16） |
| `cl /std:c++20 /O2 /EHsc /utf-8 probe_wpx.cpp win/wallpaper_ext.cpp /link user32.lib` | 编译链接成功；探针 **`SUMMARY pass=49 fail=0`**，exit 0 |

C++ 探针要点（`D:/18225/Temp/home-wall/probe_wpx.cpp` → 报告保留在 `D:/18225/Temp/home-wall/probe_report.txt`）：

- `tb_wpx_list_images`：假目录含 `10.png / 2.png / a.png / B.png / C.jpeg / d.bmp / E.WEBP / 壁纸.png`、`notes.txt`、`.png`、子目录 `sub/inside.png`、隐藏 `hidden.png`、系统 `sys.png` → 返回 8 条，顺序 `10.png, 2.png, a.png, B.png, C.jpeg, d.bmp, E.WEBP, 壁纸.png`；`out_cap` 不足返回 `-3` 且缓冲未被写；恰好容量成功；不存在目录/文件当目录返回 `-2`；`dir_len==0`/空路径/null/`out_cap==0` 返回 `-1`；空目录返回 0；205 个文件截断为前 200（`img000..img199`）。
- `tb_wpx_parse_color`：`000000`/`#000000`→`0`、`FFFFFF`/`#ffffff`→`0xFFFFFF`、`a1B2c3`→`0xA1B2C3`、`#1E2A44`→`0x1E2A44`；空/5 位/7 位/`#12345`/`##`/非法字符/首空格/`0x` 前缀/UTF-8/null/零长 → `-1`。
- `tb_wpx_current`：只读返回非负且非空（实测 `C:\Windows\Web\Wallpaper\ThemeA\img20.jpg`），与独立 `SPI_GETDESKWALLPAPER` 读取一致；调用前后路径完全未变；过小缓冲返回 `-1` 且不写；null/`cap==0`→`-1`。探针未调用任何写壁纸函数，`win/wallpaper_ext.cpp` 源码不含 `SPI_SETDESKWALLPAPER` / `SetWallpaper` / `SetBackgroundColor`。

## 遗留风险 / 待集成事项（详见契约 §8.2）

1. **天气面板未接主程序**：`main.blood` 无 508/panel_id 19 分支、无 `bridge_weather` provide；`tb_http_get` 为同步调用，宿主需仅在显式动作/打开且过期时请求；天气缓存落盘、隐私配置持久化、时钟旁天气岛（E-02 岛面）与 About 署名待集成。
2. **Home 后三卡片未接主程序**：`home_cards_cfg` 配置加载/排序拖动、Home 扩展高度与 `home_draw_cfg` 切换、`panel_screen`/`panel_sys` 初始化待集成；未做 GUI 像素验证。
3. **壁纸应用原生缺口**：`wallpaper.cpp` 无纯色壁纸写接口；`SCOPE_ALL` 多显示器应用需 `IDesktopWallpaper::SetWallpaper` 扩展；选择文件夹对话框由宿主实现；F-04 调色板联动沿用宿主现有刷新路径；壁纸岛（X-10）未绘制。宿主调用 `tb_wp_fit` 需把 `FIT_CENTER(2)` 映射为原生 `3`（见契约 §7.5）。
4. **C++ 仅独立探针验证**：未跑全量 `blood build`（按规则禁止）；`wallpaper_ext_bridge.blood` 的 `[u8]` 降级与 C++ `uint64_t` 地址参数按 x64 Windows ABI 对齐，接入时需 `package.blood` `c_sources` 追加 `"win/wallpaper_ext.cpp"`（libs 无需新增，`user32` 已在）。
5. **视觉/实机**：draw 路径只通过 `blood check` 类型检查与几何/打包单测锁定，未截图；真实 Open-Meteo 响应、IME 输入、实机多显示器/纯色壁纸、便携屏 DPI 需实机验证。
6. **规则遵守**：未运行 `blood build`、未跑全量 `blood test`、未启动 `tidebar.exe`、未运行 `tools/verify-*.py`、未 `taskkill`、未对主工作树执行 git；临时构建产物已清理，仅保留小报告。
