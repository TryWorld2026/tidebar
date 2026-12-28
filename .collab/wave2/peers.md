Wave 2 同伴名单（最终生效，均在 Run run_45aa24034b3b，子工作树基于 main@37268a0）：

- G3 面板弹簧 + 岛悬停抬升（omp，工作树 g3-panel-spring）：dispatch ctx_220067637266
- G4 Home 面板重写（Claude Code，工作树 g4-home-panel）：dispatch ctx_89e7ebd8b6c1
- 运动内核 motion + 中央胶囊 pill（Claude Code，工作树 motion-pill）：dispatch ctx_692ec0471bee
- G6 托盘宿主 + C-04 通知 Spike（omp，工作树 g6-tray-host）：dispatch ctx_c9bbdddcbe27
- 协调者（lead）：主工作树 Claude Code chat（你的邮件默认收件人；也可 orca orchestration ask --question '...'）

说明：原 opencode2 / codex / pi 因供应商故障（403/550）已在第 1 轮失败并被替换；如你之前在契约里看到旧名字，以本名单为准。旧失败工作树 g6-tray-host/motion-pill 已由新 worker 复用。

协作方式：
- 需要同伴确认接口/语义：orca orchestration send --to dispatch:<peer_id> --type question --subject '<主题>' --body '<内容>'（对方可用 orca orchestration reply --id <msg_id> --body '<回复>'，或直接 send 回你）。
- 不需要回答的进展/提醒用默认类型（status）即可；不要等待回复而停摆，把假设写进自己 status 文件继续推进。
- 共享黑板：E:/CodingXM/Tidebar/.collab/wave2/BOARD.md；契约 CONTRACT-*.md；你的进度写 status/<你的文件名>.md（注意：tray 写 status/omp-tray.md，motion 写 status/claude-motion.md）。
- 完成后按 Orca 规范以 worker_done 结束；不要 push、不要合并 main。
