# CONTRACT — B2: C-05 登录/验证码识别 + X-04 音量键 OSD Spike（M3）

- Worktree: `TryWorld2026/b2-code-spike`（基线 `7886c88`；出工树前 `73c9baa` 仅有 `.collab/` 文档）
- 交付文件（4 个，全部新建）:
  1. `src/verify_code.blood` — namespace `tidebar.verify_code`，C-05 纯识别模型 + 31 条单测
  2. `tools/probe_volume_osd.cpp` — 自包含 Win32 音量键 / 原生 OSD 探针
  3. `tools/verify-volume-osd.py` — 编译/运行/解析/生成 Spike 报告
  4. `docs/verify/spikes/vol-osd.md` — X-04 / M3 Spike 实测报告（自动机生成）
- 未修改任何现有文件（`clipboard.blood` / `main.blood` / `package.blood` / `win/hotkeys.cpp` 均只读）。

---

## 1. `tidebar.verify_code` API（已实现，31 tests 全绿）

```blood
pub const MIN_DIGITS: u64 = 4
pub const MAX_DIGITS: u64 = 8
pub const BARE_DIGITS: u64 = 6
pub const CONTEXT_BYTES: u64 = 40
pub const DEDUP_MIN: i32 = 10

pub struct Dedup { last_code: str, last_min: i32 }

pub fn new_dedup() -> Dedup
pub fn should_push(mut d: Dedup, code: str, now_min: i32) -> bool
pub fn find_code(text: str) -> str
pub fn format_spaced(code: str) -> str      // "482913" -> "482 913"；其余原样
pub fn copy_payload(code: str) -> str       // 恒为原码（可带空白原样返回）
```

### `find_code(text) -> str` 行为摘要

| 情形 | 结果 |
|---|---|
| trim 后整串恰好 6 位纯数字（`482913`） | 直接返回（唯一无上下文例外） |
| 4–8 位数字且附近 ≤40 字节 **或同句** 有上下文关键词（中/英文，ASCII 大小写不敏感） | 返回离关键词最近者；等距取靠后 |
| 无关键词的裸 4–5 / 7–8 位数字；句子中的 6 位无关键词数字 | `""` |
| 手机号（`1` 开头连续 11 位；或 `100-0000-0000` / `100 0000 0000` 分组形式） | 排除（连续 ≥9 位长串整段跳过，绝不截取片段） |
| 日期/时间（紧邻 `-`/`/`，或 `:` 两侧均为数字，如 `2026-12-29`、`13:00`） | 排除 |
| 小数/金额（`.` 紧邻数字；`$`/`¥`/`￥`/`€`/`£` 后紧跟数字；`12.34`、`482913.99`） | 排除 |
| 连续 ≥9 位数字（订单/银行卡/身份证） | 整段跳过，不截取 |
| 空串 / 无数字 / 仅关键词 | `""` |

关键词（`kw_len_at`，按完整 UTF-8 字节序列匹配，不切断多字节码点）：
`验证码 校验码 动态码 登录码 安全码 确认码 动态密码 一次性密码`；
`verification code / verify code / security code / authentication code / auth code /
login code / sign in code / sign-in code / sms code / confirmation code / one-time code /
one time code / one-time password / one time password / verification / passcode`；
整词边界短词 `otp`、`code`（`barcode`/`postcode`/`decode` 不锚定；`OTP482913`、`codes: 482913` 可锚定）。

`format_spaced` 仅对 6 位纯数字做 3+3 分组；`copy_payload` 返回原码；自动复制与胶囊 `text` 分别使用二者。

### `Dedup` 语义

- `new_dedup()`：`last_code=""`, `last_min=0`。
- `should_push(mut d, code, now_min)`：
  - `code == ""` → `false`，不改状态；
  - 与 `last_code` 相同且 `0 <= now_min - last_min < 10` → `false`（10 分钟内同码不重复触发）；
  - 新码、或同码已满 10 分钟、或时钟回拨（`now_min < last_min`）→ `true` 并更新 `last_code/last_min`。
- 纯内存字段；**模块内无任何文件、日志、网络、剪贴板、FFI 调用**。

---

## 2. `main.blood` 接入方式（确定性片段）

### 2.1 状态（与 `cl_hist` 同处，纯内存）

`main.blood` 约 1157 行，`let cl_hist = tidebar.clipboard.new_history()` 旁新增：

```blood
// C-05: 验证码去重状态（仅内存，不落盘、不写日志）。
let code_dedup = tidebar.verify_code.new_dedup()
```

### 2.2 剪贴板 watcher（`main.blood` 约 1404–1421 行）

在 `let ttxt = std.text.from_utf8_lossy(...)` 与 `add_text(...)` 之后（`add_text` 只读借用 `ttxt`）：

```blood
// C-05: 验证码识别（纯内存；不打印、不持久化、不写日志）。
let vcode = tidebar.verify_code.find_code(ttxt)
if vcode != "" {
    if tidebar.verify_code.should_push(mut code_dedup, vcode, mins) {
        // 显示用 format_spaced，复制/落内存用 copy_payload（原码）。
        let vshow = tidebar.verify_code.format_spaced(vcode)
        let vcopy = tidebar.verify_code.copy_payload(vcode)
        // 中央胶囊（当 main.blood 持有 Pill 实例时；见 2.3）。
        // 这里先预留回调/赋值，确保本片段在 Pill 未接入前也可编译：
        let _ = vcopy
        let _ = vshow
        // code_ev_pending = true   // 若由 UI 线程下一帧统一推胶囊，可在此置位
    }
}
```

说明：`mins` 为 `main.blood` 现有循环变量（`let mins = tidebar.bridge.Win.local_minutes()`，每轮
`m_now` 更新）。`ttxt` 在 `add_text` 后仍可直接传给 `find_code`（`add_text` 形参为只读 `str`）。
同一帧内若想避免 watcher 轮询 400 ms 才触发，可保持现状；C-05 的短信/通知路径后续直接把
`title + "\n" + body` 交给 `find_code` 即可（同样不打印正文）。

### 2.3 胶囊推送片段（S4/I 集成后，签名已对照 `src/pill.blood`）

`src/pill.blood` 精确签名：

```blood
pub const KIND_CODE: i32 = 5
pub fn event_new(kind: i32, move text: str, move sub: str, show_ms: i32) -> Event
pub fn pill_push(mut p: Pill, move ev: Event) -> i32   // PUSH_STARTED=1 / PUSH_QUEUED=2 / PUSH_IGNORED=0 / PUSH_DROPPED=3
```

当 `main.blood` 有胶囊实例 `let pill = tidebar.pill.pill_new()` 后，把 2.2 的占位替换为：

```blood
let vshow = tidebar.verify_code.format_spaced(vcode)
let vsub = "点击再复制"
// C-05 默认卡片停留 2–5 分钟；这里取 3 分钟（180000 ms），0 则回落 pill 默认 3 s。
let _ = tidebar.pill.pill_push(mut pill, tidebar.pill.event_new(tidebar.pill.KIND_CODE, move vshow, move vsub, 180000))
```

- `pill_push` 返回 `PUSH_DROPPED` 仅在非法 kind 或 Notification+DND；`KIND_CODE` 不受 DND 抑制（符合
  PRD「验证码与计时器高优先」）。
- `KIND_CODE` 优先级最高（`priority(KIND_CODE) == 6`），即使其他事件正在显示也会排队而非丢失。
- 胶囊点击「再复制」使用 `copy_payload(vcode)`（原码，不带空格）；显示用 `vshow` 带空格。
- 如果后续采用「先存 pending 事件、UI 线程统一 `pill_push`」模式，把 `event_new(...)` 的结果保存到
  `let pending_code_ev = tidebar.pill.event_new(...)`（`Event` 含 `str`，不要 `@derive(Copy)`）即可。

### 2.4 自动复制与剪贴板历史（重要边界，B2 未改 `win/clipboard.cpp`）

- `tidebar.bridge_clip.Native.write_text`（`tb_clip_write_text`）现状**未设置**
  `ExcludeClipboardContentFromMonitorProcessing` / `CanIncludeInClipboardHistory=0`，也未返回可抑制
  watcher 的 seq 标记。因此直接调用它会触发 `WM_CLIPBOARDUPDATE` → 下一轮 watcher 会把原码当普通文本
  调 `add_text` 写入 `cl_hist`，违反 C-05「不写入剪贴板持久化历史」。
- 集成时二选一（由后续 I / C-08 owner 落地）：
  1. 扩展 `win/clipboard.cpp` 的写入函数：`SetClipboardData` 后写入
     `ExcludeClipboardContentFromMonitorProcessing` 与 `CanIncludeInClipboardHistory=0` 格式，并在
     `win/clipboard.cpp` 记录自写 seq / 抑制标记，watcher 跳过该次；或
  2. 在 `main.blood` 写码前记录期望 `seq`，写入后下一轮 `cl_seq` 直接吞掉（并把 `ttxt` 与 `vcode`
     比对，禁止 `add_text`）。
- 在自动复制开关落地且上述抑制完成前，建议默认仅弹胶囊（点击再复制），避免验证码明文进入剪贴板历史。

### 2.5 验证码卡片生命周期（供 C-05/C-01 集成）

- 胶囊 `KIND_CODE` 事件建议 `show_ms = 180000`（3 分钟，PRD 2–5 分钟可配）；悬停时 `pill_tick` 暂停倒计时。
- 卡片倒计时结束/用户点击后，胶囊自然回调 `pill_tick` → `CHG_CONTENT`/`CHG_COLLAPSE`；不再需要额外状态。
- 同一个码被 watcher 重复捕获时，先由 `should_push` 拦截；若胶囊仍在显示，`pill_push` 还会按
  kind+text 去重返回 `PUSH_IGNORED`（双保险）。
- 取消/关闭自动复制或用户清空时，只清内存中的 `Dedup`/胶囊队列，无磁盘残留。

---

## 3. 隐私红线保证（C-05 / M5）

- **纯内存**：`src/verify_code.blood` 仅使用 `std.text`（`len`/`trim`/`byte`）和纯算术；无 `std.fs`、
  `std.io`、`std.Log`、`std.sys.*`、`ffi`/`extern`、网络或剪贴板调用；不持有任何全局可变状态。
- **零落盘、零日志**：没有文件写入/日志打印语句；`Dedup` 是调用方栈/堆内存中的普通 struct，重启即清。
  调用方片段中也不调用 `logger.*`/`dbg`/打印 `vcode`；`vcode`/`vshow`/`vcopy` 仅用于胶囊显示与复制。
- **不进剪贴板持久化历史**：见 2.4；在 `ExcludeClipboardContentFromMonitorProcessing` 抑制落地前，
  默认仅点击复制，不自动写入系统剪贴板。
- **M5 门禁「验证码测试断言磁盘与日志文件零验证码明文」**：本模块单测可断言纯模型行为（31 条，覆盖
  中英文短信/邮件、日期/手机号/金额/长订单号/裸数字/多候选/等距/UTF-8/去重/格式化）；集成后 M5 门禁脚本
  需在运行 watcher / 胶囊后扫描配置目录、日志目录与剪贴板持久化文件，断言测试验证码串（如 `482913`）
  不出现在任何磁盘/日志产物中。本模块自身不产生任何可扫描文件，天然满足「未 pin 不落盘、不进日志」。
- **测试数据不含真实 PII**：验证码均为合成数字；手机号用 `10000000000` 等非真实号码形态。

---

## 4. X-04 音量 OSD Spike 摘要（详见 `docs/verify/spikes/vol-osd.md`）

- **探针**：`tools/probe_volume_osd.cpp`；`IAudioEndpointVolume` 先读 `GetMasterVolumeLevelScalar` /
  `GetMute`，RAII `VolumeGuard` + 退出前显式恢复并读回断言（`restored=1`）；`WH_KEYBOARD_LL` 独立消息
  循环线程，`g_swallow=1` 时吞掉音量三键 down/up 并 `PostThreadMessage` 回主线程，主线程自调 ±0.02。
- **实测（2026-12-29，Windows 11 build 26300，普通非管理员会话）**：
  - `hook_ok=1`；`our_audio_changed=1`（B 组 `swallowed_down=1`/`swallowed_up=1`，`our_adjust_count=1`，
    音量 `0.140 → 0.160`，`native_extra=-0.000`）；
  - `restored=1`（`orig_scalar=0.140`→`final_scalar=0.140`，mute `0→0`）；`elapsed_ms=5094 < 15000`；
  - `baseline_osd=0`、`suppressed_osd=0`：A 组 `VK_VOLUME_DOWN` 确实使系统音量 `0.140→0.120`
    （`groupA_delta=-0.020`），但 800 ms 内（额外诊断 1.5 s 同样）未观测到任何新可见顶层 OSD 窗口
    （ShellExperienceHost 无顶层窗口；同期桌面有其他 worker 的 `tidebar.exe` 进程/窗口干扰）。
- **结论（诚实口径）**：**观测受干扰 / 无法判定原生 OSD 抑制；音量键接管 + Core Audio 自调已验证可用（受限可用）**。
  本轮**不能**声称「原生 OSD 已被抑制」，也不应把「接管后不弹系统 OSD」写成默认承诺。
- **Tidebar 接入建议**：
  1. 默认**不接管硬件音量键**、保留系统 OSD 默认行为（blood-bar 式保留系统交互）；胶囊仅在外部音量变化时
     被动显示（或本地音量 API 变化时显示）；
  2. 若提供「接管硬件音量键」开关：默认关闭/标注实验性，说明原生 OSD 可能仍弹出（双显示），不得虚假承诺；
  3. 待安静会话（无其他 worker GUI、无第三方 OSD 工具、最好真实硬件音量键）复测，`baseline_osd=1` 且
     `suppressed_osd=0` 后再把「接管即抑制原生 OSD」升级为默认/承诺；若测得 `suppressed_osd=1`，按
     「受限可用」落地：保留系统 OSD 或接受双显示，不注入/修改 Shell。

---

## 5. 验证记录

- `blood check` → `ok: check`
- `blood test -k verify_code` → `picked=31 executed=31 passed=31 failed=0`
- 全量 `blood test` → `picked=513 executed=513 passed=513 failed=0`（2026-12-29 03:21，exit 0）
- `python tools/verify-volume-osd.py` → exit 0，10/10 checks passed，`docs/verify/spikes/vol-osd.md` 非空
  （实测输出：`baseline_osd=0 suppressed_osd=0 our_audio_changed=1 restored=1`）
- 探针运行前后系统音量：`0.140, mute=0` → 测试中 `0.140→0.120/0.160` → `0.140, mute=0`。
