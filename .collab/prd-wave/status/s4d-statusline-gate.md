# S4d — M7 `--statusline` 黑盒门禁脚本（tools/verify-m7-statusline-gate.py）

状态：**已完成**（仅新建 `tools/verify-m7-statusline-gate.py` 与证据报告 `docs/verify/m7-statusline-report.json`；已 merge main 对齐 14472c2；未改任何现有文件）

## 交付
- `tools/verify-m7-statusline-gate.py` — M7 `--statusline` 黑盒门禁：
  - CLI：`--exe <path>`（默认 `<repo>/dist/tidebar.exe`）、`--selftest`（纯 Python 自测 24/24，不运行 exe）、`--report <path>`（默认 `docs/verify/m7-statusline-report.json`）；exe 不存在时 FAIL 退出 1（实测）
  - 隔离：子进程 `APPDATA`/`LOCALAPPDATA` 重定向临时目录；前后快照断言真实用户缓存未被触碰；断言运行前后 `FindWindowW("TidebarGlassWnd","Tidebar")` 保持 0
  - 21 项检查：PE 导入零 VCRUNTIME140/MSVCP140；典型 2.2KB JSON ×5（exit 0 / stdout 状态行 / 缓存字节+SHA-256==输入 / 延迟门禁 max<500ms 且 median<200ms + `m7_median_under_200ms`）；48KB 大负载（hash 一致、<500ms）；>64KiB oversize 安全降级（好缓存不覆盖）；坏 JSON 不覆盖好缓存；EOF（空输入与 DEVNULL 均 <1s、rc 0）；并发（独立 APPDATA 与共享 APPDATA 原子写）；无窗口；真实缓存未触碰
- 报告：`docs/verify/m7-statusline-report.json`（result PASS, 21 passed / 0 failed）

## 实测（dry-built exe D:/18225/Temp/s4c-dry/tidebar_sl.exe，1,344,000 字节，含 S4c 补丁的 blood build 产物，2026-12-29 04:05）
- `--selftest`：**24 passed, 0 failed**
- `--exe D:/18225/Temp/s4c-dry/tidebar_sl.exe`：**SUMMARY 21 passed, 0 failed**（exit 0）
  - typical 5 次 wall：97.7 / 66.0 / 49.8 / 59.6 / 76.8 ms → **min 49.8 / median 66.0 / max 97.7 ms**（全部 <200ms，门禁 PASS）
  - 缓存 2264 字节，SHA-256 == 输入（58dbf5e71732d7b7…），5 次全部一致
  - 48KB 负载：48018 字节、67.0 ms、SHA-256 一致；oversize 79904 字节：61.3 ms、好缓存未变
  - EOF：空输入 53.0 ms rc=0；DEVNULL 76.6 ms rc=0
  - 并发：独立 APPDATA 50.0 ms 双 exit 0；共享 APPDATA 双 exit 0、最终缓存为完整 payload（原子）
  - PE 导入 63 个系统 DLL、零 VC 运行时；窗口 before/after 0/0；真实用户 `%APPDATA%\\Tidebar\\statusline-usage.json` 保持不存在（exists=False）

## 备注
- 大负载取 48KB（S4c Blood 快路径 64KiB 读取缓冲上限；C++ host 层已由 verify-statusline.py 探针验证 200KB）。
- 按协调者要求，未启动主 GUI 模式 tidebar.exe、未跑全量 blood test/blood build；仅运行 dry exe 的 `--statusline` 快路径（无窗口、<0.1s）。
- 契约：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-M7-STATUSLINE-GATE.md`
