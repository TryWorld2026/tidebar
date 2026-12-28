# PRD 全量冲刺 Board（2026-12-29 02:25 启动，目标中午前成熟惊艳成品）

基线：`main` @ `7886c88`（已推送 GitHub）。协调者：主工作树 Claude Code（lead）。
原则：文件单写者；非 Hub 零 GUI；共享文件只归 Hub 或后续整合 integrator；每完成一批立即合入 main、在安静环境跑全量门禁与展示采集、提交并推送 GitHub。

诚实物理边界（lead 已告知用户）：PRD M8 要求 24h 长稳压测在中午前无法真实跑满 24h（会交付可运行的长稳压测脚本并跑加速冒烟）；自更新代码签名证书需用户证书，代码层做好哈希/回滚与未签名拒绝逻辑并如实标注。

## Wave A 在跑的 8 个并行子工作树

| 代号 | Agent | Dispatch | 拥有文件（独占） | 目标 PRD 项 | 状态文件 |
|---|---|---|---|---|---|
| Hub | omp | ctx_c3ea9f44065e | `main.blood` `comp_host.cpp` `native.h` `win_enum.cpp` `input.cpp` `hotkeys.cpp`? (spec listed win/hotkeys via main/hotkeys.blood; 明确见 spec) `bridge.blood` `hotkeys.blood` `survival.*` `switcher*` | X-07/D-01 选中框弹簧滑动+Esc 归还焦点；A-03/X-11 生存 CLI 与 mock 安全闭环、保底热键 | status/hub-main.md |
| S1 | claude | ctx_2dd922b11960 | `src/home_store.blood` `src/panel_calendar.blood`（新） | C-06/C-07 Home 待办落盘+一句添加+.ics 合并+日历月视图（panel_id 13/cmd 311） | status/s1-home-data.md |
| S2 | claude | ctx_7c79b9ec0b61 | `win/clip_paste.cpp` `src/clip_paste_bridge.blood` `src/clip_session.blood`（新）+ `src/panel_clipboard.blood` | C-08 图片/文件入历史、Ctrl+P/Ctrl+Enter、粘贴回前窗会话 | status/s2-clip-session.md |
| S3 | claude | ctx_ddc7fe939f33 | `src/shortcuts.blood`（新） | B-02 词义快捷 timer/focus/yt/gh/wiki/maps + 电源确认模型 + 卸载匹配 | status/s3-shortcuts.md |
| S4 | claude | ctx_d148471e8ddc | `src/panel_pill.blood`（新） | C-01 中央液态胶囊绘制模块（surface 13） | status/s4-pill-ui.md |
| S5 | omp | ctx_7c98649e2919 | `win/net_audio.cpp` `src/net_audio_bridge.blood` `src/panel_audio.blood` `tools/probe_audio.cpp` `tools/verify-audio.py`（全为新文件） | D-02/X-08 每应用音量/输出设备/Wi-Fi 只读列表 + 混音面板（panel_id 12/cmd 310） | status/s5-audio-net.md |
| S6 | claude | ctx_a3aa5004f11b | `src/stash.blood` `src/panel_stash.blood` `src/shot_annotate.blood`（全为新文件） | C-09 Stash 暂存架 + E-04 涂鸦标注撤销模型 | status/s6-stash-shot.md |
| S7 | claude | ctx_d8789992a475 | `src/panel_settings.blood` `src/settings_map.blood`（新） | F-05 设置面板就地编辑 + 设置映射 | status/s7-settings-edit.md |

| B2 | claude | `ctx_dc40722aea35` | `src/verify_code.blood` `tools/probe_volume_osd.cpp` `tools/verify-volume-osd.py` `docs/verify/spikes/vol-osd.md`（全新） | C-05 验证码防误报模型 + X-04 M3 音量 OSD Spike | status/b2-code-spike.md |
| B4 | claude | `ctx_43f37d50003f` | `tools/soak_stability.py` `tools/package_release.py` `tools/test_release_manifest.py`（全新） | M8 长稳压测脚本（支持 24h）+ M7 发布打包与更新回滚校验 | status/b4-soak-release.md |

| B5 | claude | `ctx_d91cb9616413` | `win/tray_host.cpp` `win/content.cpp`(追加) `src/tray_host_bridge.blood` `src/tray.blood` `src/panel_tray.blood` `tools/tray_probe.cpp` `tools/verify-tray.py` | D-03/X-09 托盘真实图标 + 右键转发 + 面板图标 | status/b5-tray-plus.md |
| B6 | claude | `ctx_e62136293c10` | `src/panel_start.blood` `src/start_sections.blood` `win/uninstall.cpp` `src/uninstall_bridge.blood`（后三新） | B-01 Pinned/Recent 分区 + 卸载注册表只读枚举 | status/b6-start-plus.md |

菜单/面板编号分配：`panel_id` 12=音频混音、13=日历月视图、14=Stash；菜单 `cmd`：Hub 292–309、310=音频混音、311=日历、312=Stash、313=中央胶囊开关。surface 13=Pill。

## 后续 Wave B（这些 worker 交完即滚动启动，不等所有人）
- 托盘增强（真实图标位图 `tb_tray_icon`、右键转发、Explorer 重启跟随、Pin 分组）— D-03/X-09
- 输入法通用文本输入对话框 FFI（给 Home 快速添加、日历添加、搜索重命名等使用）+ Home 底部添加输入接线 — C-06/A-10
- 生存破坏性测试扩展（仅在 mock 与受控隔离窗口类下，绝不危及用户桌面）+ M3 音量 OSD Spike（X-04） — M2/M3
- 开始菜单 Pinned/Recent/A–Z 分区与右键卸载接入（接 S3 卸载匹配 + 注册表枚举小 C++ 桥） — B-01
- Stash 面板与涂鸦接主程序 + 截图标注烧录 PNG 小 C++ 桥 — C-09/E-04
- i18n 文案接入 C++ 菜单标签与面板文案（G-03）与快捷键表开关持久化（G-01 部分）
