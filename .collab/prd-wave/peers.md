PRD 冲刺并行同伴名册（同一 Run run_45aa24034b3b；只写自己契约允许的文件；有疑问可直接发邮件讨论，不要阻塞）：

- Hub（hub-main）：dispatch ctx_c3ea9f44065e
- S1（s1-home-data）：dispatch ctx_2dd922b11960
- S2（s2-clip-session）：dispatch ctx_7c79b9ec0b61
- S3（s3-shortcuts）：dispatch ctx_ddc7fe939f33
- S4（s4-pill-ui）：dispatch ctx_d148471e8ddc
- S5（s5-audio-net）：dispatch ctx_7c98649e2919
- S6（s6-stash-shot）：dispatch ctx_a3aa5004f11b
- S7（s7-settings-edit）：dispatch ctx_d8789992a475

提醒：
- 共享总板：E:/CodingXM/Tidebar/.collab/prd-wave/BOARD.md（绝对路径读写主工作树的共享文件）。
- 与同伴讨论：orca orchestration send --to dispatch:<peer_id> --type question --subject '...' --body '...'；回信 orca orchestration reply --id <msg_id> --body '...'。问 lead 用 orca orchestration ask --question '...'。
- 加速纪律：优先跑 blood test -k <你的模块>（快），全量 blood test 临近交付跑一次即可；除 Hub 外绝不启动 tidebar.exe / GUI verify / taskkill。完成后 commit 你拥有的文件并 worker_done。
