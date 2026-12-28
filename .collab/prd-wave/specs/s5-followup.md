这是你（S5 音频 worker）的后续任务（同一工作树 `C:/Users/18225/orca/workspaces/Tidebar/s5-audio-net`）。你的 S5 已合入 main。当前你的分支就是 S5 分支，`git status` 先确认干净（若有未跟踪构建产物忽略；如有未提交改动只保留你自己的文件），然后执行 `git merge main`（应为快进或干净合并，包含你刚合入的 S5）把基线对齐最新 main。

# 后续任务 S5b：麦克风静音 + 默认输出设备切换落地 + 快捷设置 X-08 扩展磁贴模型
状态文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/status/s5b-ext-audio.md`
契约文件（新）：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-S5B-EXT-AUDIO.md`（同时把你新加函数追加补充到 `CONTRACT-S5-AUDIO.md` 末尾也可以，二者写其一清楚指明即可）

## 严格文件边界（只改/新建这些；不碰 `main.blood`、`package.blood`、`comp_host.cpp`、`panel_quick.blood`、`net_audio.cpp` 以外的 `win/*`）
- 修改 `win/net_audio.cpp`（你自己的 TU，追加麦克风与默认输出切换函数）
- 修改 `src/net_audio_bridge.blood`（你的桥，追加声明）
- 修改 `src/panel_audio.blood`（你的面板：补输出设备切换行按钮与顶部麦克风静音行/按钮——保持 `panel_audio` 纯绘制/命中不直接调 bridge 的设计，或只改纯几何/action 编码；保留已交付的 `draw`/`hit`/`click` 签名兼容！因为 integrator 会按旧契约接线，若改签名必须在契约顶部用「⚠️ 变更后的新签名」显著写出，最好新增 `draw2`/`hit2`/`click` 兼容包装）
- 新建 `src/quick_ext.blood`（namespace `tidebar.quick_ext`：PRD `X-08` 扩展磁贴纯模型与动作映射 + 测试）
- 新建 `tools/verify-audio-mic.py`（独立探针验证麦克风与输出切换，可复用/扩展你的 `tools/probe_audio.cpp` —— 允许修改你自己的 `tools/probe_audio.cpp` 与 `tools/verify-audio.py`）

## 任务内容
1. **麦克风静音（Core Audio 捕获端点 eCapture）**：在 `win/net_audio.cpp` 加：
   - `int32_t tb_na_mic_avail(void)`、`int32_t tb_na_mic_vol(void)`（0..100，不可用 -1）、`int32_t tb_na_mic_muted(void)`（0/1，不可用 -1）、`int32_t tb_na_mic_set_mute(int32_t on)`、`int32_t tb_na_mic_set_vol(int32_t pct)`（用 `IMMDeviceEnumerator::GetDefaultAudioEndpoint(eCapture, eConsole, ...)` → `Activate(IAudioEndpointVolume)`，`SetMute`/`SetMasterVolumeLevelScalar` 带 ref 事件上下文 `nullptr`，调用后回读缓存/状态返回）。
   - 独立探针验证（**允许短暂开关一次自己的默认麦克风静音再立刻恢复原状态**：先 `GetMute` 记录 `orig`，测试 `set_mute(!orig)` 回读确认生效，再 `set_mute(orig)` 恢复并断言等于 `orig`；若测试时机器占用麦克风失败可降级为只测读取与非负边界不崩，但优先完整恢复原值验证）。**绝不**把用户麦克风留在静音状态！
2. **默认输出设备切换（复用你已验证 `switch_supported=1` 的 `IPolicyConfig`）**：加导出 `int32_t tb_na_output_set_default(int32_t i)`（对缓存里的第 i 个输出设备调用 SetDefaultEndpoint，返回 1 成功 0 失败，成功后刷新 `output_is_default` 缓存）。
   - 探针安全验证：若 `outputs >= 2`，记录当前默认设备索引 `d0` → 切到另一个索引 `d1` → 检查 `output_is_default(d1)==1` → **立即切回 `d0`** → 断言恢复默认设备成功；若本机只有 1 个输出设备（报告日志里曾显示 `1 output`——本机可能只有 1 个活跃端点！只有 1 个时跳过实际切换、验证 `set_default(0)` 幂等成功和越界返回 0 即可），诚实记录到日志。
3. `src/quick_ext.blood`（PRD `X-08` 扩展磁贴纯模型，给 Quick 或设置页调用，≥ 12 条测试）：
   - 定义 8–10 个候选扩展动作磁贴纯元数据与动作码：`QE_MIC_MUTE`（麦克风静音开关，副标题显示「开/关」）、`QE_AUDIO_MIX`（打开音频混音器面板，动作码给宿主跳 panel_id 12）、`QE_OUTPUT_SWITCH`（切下一个输出设备或打开声音设置）、`QE_WIFI_SETTINGS`（打开 Wi-Fi 设置）、`QE_BT_SETTINGS`（打开蓝牙配对设置）、`QE_DARK_TOGGLE`（Tidebar 自身外观深色/浅色切换，副标题反映当前 `dark_ov`）、`QE_COLOR_PICKER`（触发屏幕取色/提示，映射到取色动作码由宿主决定）、`QE_NIGHT_LIGHT` / `QE_ACCESS_SETTINGS`（打开系统辅助功能设置 `ms-settings:easeofaccess` 或高对比说明——诚实：只是打开系统设置磁贴的 subtitle 必须写「系统设置」，不做假系统开关！）。
   - 纯函数 `tile_count()`、`tile_title(id)`、`tile_subtitle(id, mic_muted, dark_is_dark) -> str`（随实时状态变化）、`tile_action_kind(id) -> i32`（动作类型枚举常量：`QEA_MIC_TOGGLE`、`QEA_OPEN_PANEL_AUDIO`、`QEA_OPEN_SETTINGS_URI`（uri 用函数 `action_uri(id) -> str` 返回 `ms-settings:network-wifi` 等）、`QEA_CYCLE_DARK`、`QEA_CYCLE_OUTPUT`、`QEA_EYEDROPPER`）、`tile_uri(id) -> str`；测试状态副标题随输入翻转、动作与 uri 对应、id 唯一不重叠。
4. 验证：`blood check` ok、`blood test -k panel_audio` / `-k quick_ext` 全绿、全量 `blood test` 绿一次、`python tools/verify-audio.py`（含新增麦克风/输出断言，全过且不遗留改变的用户音频状态）通过（你的探针独立 exe，不启动 Tidebar、不碰鼠标键盘，可以安全运行）。
5. 写契约给 integrator 精确的补充接线片段：①`bridge_na` 新函数名与签名；②麦克风验证数字；③`panel_audio` 若签名变了给新接线片段（没变就写「沿用 S5 契约不变」）；④如何把 `quick_ext` 作为额外磁贴或动作接入（给 integrator 选择：加到音频混音面板页脚快捷按钮最干净——给出在 `panel_audio` 里集成或 main 点击分发的建议代码片段）。
6. commit 你的文件（一个干净的 follow-up commit 在当前分支之上），worker_done 简明回报（commit hash、测试数字、探针恢复验证结论）。目标 35 分钟。
