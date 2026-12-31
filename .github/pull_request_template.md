## 变更说明 / Summary

<!-- 说明这个 PR 解决什么问题、如何实现，以及关联的 Issue（例如 Closes #123）。 -->

## 变更类型 / Type

- [ ] 修复（fix）
- [ ] 新功能或移植模块（feat）
- [ ] 文档 / 工程配置 / CI（docs / chore / ci）
- [ ] 重构 / 性能（refactor / perf）
- [ ] 测试（test）

## 验证 / Verification

- [ ] `blood check --frozen` 无错误
- [ ] `blood test`（默认引擎）与 `blood test --engine native` 通过（涉及真实开始菜单宿主目录的用例如在本机跳过请说明）
- [ ] `python -X utf8 tools/smoke.py --self-test` 与 `python -X utf8 -m unittest discover -s tools -p test_reference.py` 通过
- [ ] `tools/build.ps1` 成功，`dist/Tidebar.exe --version` 与 `--render` 冒烟正常
- [ ] 涉及界面或交互：已在 Windows 本机验证（建议 `--try` + 临时 `TIDEBAR_HOME`），并附截图或 `--render` 对照
- [ ] 涉及任务栏接管、全局钩子、自启或 `--restore` 恢复路径：已验证正常恢复与异常退出回退，并在下方说明

请粘贴关键命令结果或说明未运行的检查及原因：

```text

```

## 安全、隐私与兼容性 / Security, privacy and compatibility

- 是否改变任务栏接管/恢复、键盘钩子、模拟输入、注册表自启、权限提升或文件写入行为？
- 是否新增或改变联网请求（URL、主机、触发时机、发送的数据字段）？默认是否仍为关闭/需显式配置？
- 是否修改 `package.blood` 的 `ffi.symbols` / `libs` 或 `src/abi.blood` 原生 ABI？是否引入新依赖（`package.lock` 已同步更新且 `blood check --frozen` 通过）？

## Checklist

- [ ] 已阅读 [CONTRIBUTING.md](CONTRIBUTING.md) 并遵守 [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)
- [ ] 变更聚焦，未包含 `build/`、`dist/`、`outputs/` 等生成物、个人路径、密钥或无关格式化
- [ ] 新增/修改界面文案已处理 `res/lang/` 多语言资源（如未同步全部 16 种语言，已在上方说明）
- [ ] 保留 `SPDX-License-Identifier` 与 Smooth 归属声明；同意本次贡献按 **GPL-3.0-only** 发布
