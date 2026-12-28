你是 Tidebar PRD 冲刺的并行子工作树 worker。仓库 Tidebar（Blood 0.0.25 + C++20 Win32/WinRT，MIT），基线 main@7886c88（进入工作树确认 `git log -1` 为 7886c88，否则未改文件前 `git reset --hard 7886c88`）。
铁律：只改你名下文件；绝不 push、绝不 merge main；**禁止运行 `tidebar.exe`、禁止 GUI verify、禁止 `taskkill`**（其他 worker 在独占 GUI）；绝不改用户系统永久状态。验证用 `blood check`、`blood test -k <模块>`（全量 `blood test` 交付前跑一次即可，优先 `-k` 节省时间）。
Blood 规则：`let` 可重赋值、无 `let mut`、`mut` 参数、无分号、`while`、顶层 `test`；含 `str` 的 struct 不加 `@derive(Copy)`。共享板：`E:/CodingXM/Tidebar/.collab/prd-wave/BOARD.md`（用绝对路径读写主工作树下共享目录），进度写你指定的 status 文件（绝对路径）。

# 任务 B2：C-05 登录/验证码识别（防误报、纯内存零落盘零日志）+ X-04 音量键 OSD Spike（M3 门禁）
你的状态文件：`E:/CodingXM/Tidebar/.collab/prd-wave/status/b2-code-spike.md`（绝对路径）
你的契约文件：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-B2-CODE-SPIKE.md`

## 你的文件（只允许这些，全部新建）
- `src/verify_code.blood`（namespace `tidebar.verify_code`：纯识别模型 + 测试）
- `tools/probe_volume_osd.cpp`（独立 C++ Win32 探针）
- `tools/verify-volume-osd.py`（编译并运行探针、收集证据）
- `docs/verify/spikes/vol-osd.md`（Spike 报告）
禁止改 `clipboard.blood`、`main.blood`、`package.blood`、`win/hotkeys.cpp` 等任何现有文件。

## 先读
- `docs/PRD.md` 的 `C-05`（登录验证码识别：防误报、纯内存零落盘零日志；M5 门禁「验证码测试断言磁盘与日志文件零验证码明文」）与 `X-04` / M3 行（「硬件音量键接管与原生音量 OSD 抑制 Spike：实测钩子拦截 `VK_VOLUME_UP/DOWN/MUTE` 自调 Core Audio 后 Windows 11 `ShellExperienceHost` 原生音量 OSD 是否仍弹出」；M3 硬门禁要求 `docs/verify/spikes/vol-osd.md` 给出「原生可用 / 受限可用 / 不可行 + 替代交互」结论与实测日志）。
- `win/hotkeys.cpp`（只读学习现有 WH_KEYBOARD_LL 钩子、ring buffer、修饰键同步、管理员前台放行写法——参考结构不改它）。

## 交付 A：`src/verify_code.blood`（C-05 纯模型）
1. `find_code(text: str) -> str`：提取最可能的登录/验证码（默认只认 **4–8 位纯数字**，降低误报）。返回空串 `""` 表示没有可信验证码。
2. **防误报规则（每条都写测试）**：
   - 需上下文锚点：附近（≤40 字节内，或同句）出现「验证码」「校验码」「动态码」「登录码」「安全码」「verification code」「verify code」「security code」「OTP」「passcode」等关键词（大小写不敏感），或代码紧随其后。**没有关键词的 4–5 位裸数字不算验证码**（避免年份/数量/编号误判）。
   - 例外：trim 后**整串恰好是 6 位纯数字**（如用户单独复制了 `482913`）可直接认作验证码。
   - 负向排除：手机号（`1` 开头连续 11 位或其片段）、日期/时间（紧邻 `:` 的时间或 `-`/`/` 相邻数字段，如 `2026-12-29`、`13:00`）、小数/金额（紧邻 `.` 的数字或 `¥`/`$` 后紧跟数字）、连续长度 ≥ 9 的长数字串（订单/银行卡/身份证片段不得截取冒充）。
   - 多个候选选「离关键词最近」的；等距取靠后；无则返回 `""`。
   - UTF-8 安全：按字节扫描 ASCII 数字，子串匹配中文关键词不会切断多字节码点（先 read `src/clipboard.blood` 的子串查找/`contains_ci` 写法复用思路）。
3. **去重/节流 `Dedup`**：`last_code: str`（纯内存字段）、`last_min: i32`；`should_push(mut d, code, now_min) -> bool`：同码 10 分钟内不重复触发；纯函数模块，代码里绝不写文件/日志（天然满足零落盘零日志红线）。
4. `format_spaced(code: str) -> str`（`482913` → `482 913` 美化显示），`copy_payload` 即原码。
5. ≥ 24 条测试：中文短信、英文邮件、裸 6 位、含日期短信不误报、手机号不误报、金额不误报、长订单号不误报、4 位裸数字无关键词拒绝、多候选最近优先、去重窗口、空串。

## 交付 B：X-04 M3 Spike（安全实测音量 OSD 抑制）
在 `tools/probe_volume_osd.cpp` 写自包含 Win32 探针，实测：WH_KEYBOARD_LL 钩子吞掉 `VK_VOLUME_UP`/`DOWN`/`MUTE` 后，Windows 11 原生音量 OSD 是否仍弹？
**安全要求**：用 `IAudioEndpointVolume` 先读当前主音量 `GetMasterVolumeLevelScalar`，**在程序退出前无论如何恢复原音量**（RAII guard 或显式恢复）；注入音量键测试后恢复并断言恢复成功。
- 探针起一个消息循环线程装 `WH_KEYBOARD_LL`：当 `g_swallow != 0` 且 vk 为音量三键时 `return 1`（吞掉），否则 `CallNextHookEx`；同时探针自己收到被吞消息时通过 `PostThreadMessage`/事件记录并自调 `IAudioEndpointVolume::SetMasterVolumeLevelScalar`（±0.02）。
- 两组测试各做一次：
  - A 组（`g_swallow=0` 基线）：`SendInput` 按一次 `VK_VOLUME_DOWN` → 800ms 内高频 `EnumWindows` 记录新出现的可见顶层窗口（类名、标题、进程名）判断原生 OSD（如 `ShellExperienceHost` 窗口）是否弹出，用 Core Audio 恢复原音量；
  - B 组（`g_swallow=1`）：`SendInput` 按一次 `VK_VOLUME_UP`（hook 吞掉并由探针自己 ±0.02 调音量）→ 同样观测 1500ms 内原生 OSD 是否弹出、系统音量是否只按探针的增量变化 → 恢复原音量。
- 每次间隔 ≥ 2s，总时长 < 15s；stdout 输出可解析行 `baseline_osd=0/1 suppressed_osd=0/1 our_audio_changed=0/1 restored=0/1` 及观测到的窗口类名列表。
- `tools/verify-volume-osd.py`：编译探针（参考 `tools/verify-notify.py` 的 MSVC `vcvars64.bat` + `cl` 方式，链接 `ole32 user32 uuid`）→ 运行 → 断言探针 exit 0、`restored=1`、输出包含三个判定字段 → 写 `docs/verify/spikes/vol-osd.md`（日期、机器、关键原始日志行、结论「原生可用 / 受限可用 / 不可行」及 Tidebar 接入建议：如原生 OSD 无法单靠 LL 钩子抑制，诚实写明并建议 blood-bar 式处理或保留系统 OSD 默认行为）。若环境受干扰导致结论不明确，如实写「观测受干扰」，不伪造成功。

## 验证与交付
- `blood check` ok、`blood test -k verify_code` 全绿、全量 `blood test` 一次绿；`python tools/verify-volume-osd.py` exit 0 且报告文件非空。
- `CONTRACT-B2-CODE-SPIKE.md` 写明 `verify_code` API 与接入方式（给 main.blood 具体片段：在剪贴板 watcher 捕获新文本处调用 `find_code`，命中且 `should_push` 时调用中央胶囊 `pill_push`（先读 `src/pill.blood` 的 `event_new` / `pill_push` / `KIND_CODE` 精确签名再写片段，确保可编译）或预留回调）；说明隐私保证（纯内存、零文件、零日志）。
- commit 你的 4 个新文件（`vol-osd.md` 若记录窗口名正常提交），worker_done 简明回报（测试数、Spike 结论一句话）。目标 40 分钟内。
