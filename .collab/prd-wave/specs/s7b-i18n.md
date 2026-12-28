
## 额外追加任务：`src/settings.blood` 增加 `lang` 字段持久化（解决 S7 指出的语言不落盘）
你的文件边界**额外包含** `src/settings.blood`（已核实当前没有任何其他并行 worker 拥有它，你独占修改；同时你刚完成的 `src/panel_settings.blood` 若需要也可以微调兼容，但保持 S7 已交付的 `SetState`/`draw_ex`/`hit_ex`/`click_ex` 与旧签名兼容）。不改 `main.blood`。
1. 先读 `src/settings.blood` 的 struct（叫 `Config` 或 `Settings` 以实际为准）、`default`/`decode`/`encode`/保存加载函数、`.corrupt` 隔离和迁移测试；保持旧测试通过，遵循项目风格给 struct 增加字段 `lang: i32`（默认 `-1` 表示跟随系统，合法 `-1..15` 或按 i18n 语言索引范围），在 `decode` 里缺字段时回 `-1`（兼容现有 `settings.json` 不 quarantine），在 `encode` 输出 `"lang"` 字段，并在 `apply/clamp` 类函数里夹取范围。
2. 为 `settings.blood` 增加 ≥ 4 条测试：默认 `-1`、编码包含 `"lang":3` 且解码回 3、旧 JSON 无 `lang` 字段解码成功且 `lang == -1` 不被隔离、超范围值被夹取。
3. 在 `CONTRACT-B7-I18N.md` 里写明：①`settings.blood` 的 `Config` 字段新增 `lang` 后 `main.blood` 的 `persist(...)` 签名/调用是否需要同步加参数（读当前 `main.blood` 的 `persist` 与 `settings.blood` 调用关系——若 `persist` 构造 `Config` 字面量则 Blood 必须填 `lang` 字段否则编译报错！给出 `main.blood` 里 `persist` 构造处加 `lang: cur_lang` 或 `lang: -1` 的精确补丁和 `run_app` 里 `cur_lang` 变量与热重载同步代码片段，确保 integrator 照贴后 `blood check` 直接通过，绝不留编译雷！）；②启动加载 `settings.json` 时初始化 `set_lang` / `cur_lang` 的位置；③语言切换后调 `i18n_menu.pack_menu_table(lang)` → `Win.set_menu_labels` 推送给 C++ 并即时刷新菜单的完整闭环片段（含 `set_menu_labels` C++ 侧代码与 `AppendMenuW` 包装替换清单）。**重要：你必须确认你的补丁在所有新增字段下能通过 `blood check`**——可以在临时目录复制一份仓库，按你自己的契约补丁改一份临时 `main.blood` 跑 `blood check` 验证（推荐！S7 你已经做过同样预演，继续沿用这个好习惯），预演目录放仓库外（如 `D:/18225/Temp/`）不 commit。

本任务工作方式：你在原有工作树（分支 `TryWorld2026/s7-settings-edit`，你的 S7 已合并进 main）继续开发。先 `git merge main`（干净快进/合并到最新 main 再写）。`b7-i18n-menu.md` 下面的任务全部有效，其中「状态文件」写 `E:/CodingXM/Tidebar/.collab/prd-wave/status/b7-i18n.md`，契约写 `E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-B7-I18N.md`。

---

# 原 B7 任务正文


# B7：i18n 文案到菜单 cmd / 面板元素映射表（G-03 前置纯模块）
状态文件：`E:/CodingXM/Tidebar/.collab/prd-wave/status/b7-i18n.md`（绝对路径写主工作树共享目录）
契约文件：`E:/CodingXM/Tidebar/.collab/prd-wave/CONTRACT-B7-I18N.md`

## 你的文件（只允许这些）
- 新建 `src/i18n_menu.blood`（namespace `tidebar.i18n_menu`，测试同文件）
- 新建 `src/i18n_store.blood`（语言偏好解析/标签映射纯辅助：BCP-47 标签 ↔ `i18n` 语言索引、字符串推送给 C++ 的编码格式）
不修改 `src/i18n.blood`（只读它现有的 `pub fn`、key 常量或字符串 key 命名、16 语言列表顺序与索引范围、查找/回退函数签名）以及任何其它文件。

## 先读
- `src/i18n.blood`（通读文件头和全部 `pub fn`/`pub const`：`lookup`/`t`/`parse_tag`/语言列表等真实 API 名称与参数类型；列出 119 个翻译 key 的实际字符串字面量——必须核对真实 key 字符串，不要自己编 key 名导致查出来全是回退英文！）。运行一个快速测试或打印验证你使用的 key 在 16 种语言下 `lookup` 返回非空（测试里断言对 `en`/`zh` 返回值非空且与中文默认不同或等于预期）。
- `win/comp_host.cpp` 的菜单构建段（grep `AppendMenuW`，只读：列出顶级菜单与子菜单里的 `cmd` 编号和中文标签文本，例如 100/101/102 预设、110/111/112 材质、150..154 `Bar 上显示的内容`、280..291 面板工具、260..264 玻璃强度、160 打开设置文件夹、161 退出 Tidebar 等——把真实 `cmd` 号完整抄下来）。

## 交付：`src/i18n_menu.blood` + `src/i18n_store.blood`
1. `menu_key_for_cmd(cmd: i32) -> str`：对能从 `i18n.blood` 119 个 key 里匹配上的菜单 `cmd` 返回**真实存在**的 i18n key 字符串；没有对应翻译 key 的菜单项返回 `""`（诚实：不为凑覆盖率硬配错误的 key！列出哪些 cmd 映射成功、哪些留默认中文）。如果 `i18n.blood` 的 119 个 key 和现有菜单项重合较少，明确在契约报告**重合数量**（比如只重合 15 个就写 15，不造假）。
2. `menu_label(cmd: i32, lang: i32, fallback_zh: str) -> str`：`lang` 合法（按 i18n 语言索引范围，含 BCP-47 解析入口 `lang_from_tag(s: str) -> i32`）且 `menu_key_for_cmd(cmd)` 非空时调 `i18n` 真实查表函数返回翻译（空/缺 key 自动回退到 `fallback_zh`）；测试遍历至少 4 种语言（zh/en/ja/de 或实际前几种）断言映射 cmd 的返回值非空且语言间确有差异的项有差异。
3. **C++ 菜单标签推送编码**（为了让 C++ 无需回调 Blood 就能本地化菜单，设计一个简单行格式供 C++ 解析缓存）：
   - `pack_menu_table(lang: i32) -> str`：把 `[(cmd, label)...]` 打包为行字符串，每行 `cmd\tlabel\n`（`label` 内若含 `\t` 或 `\n` 替换为空格保证行格式永不破）——纯函数测试：对每种语言生成后解析行数、cmd 唯一且都 >= 100、无空行。
   - `i18n_store` 提供 `resolve_lang(setting_lang: i32, tags_str: str) -> i32`（设置里语言索引优先；`-1` 表示跟随系统则按系统 BCP-47 列表首匹配解析到 i18n 索引，失败回退中文/英文——按 `i18n.blood` 的默认语言写清）。
4. ≥ 14 条测试全绿，`blood check` ok，全量 `blood test` 绿。
5. 契约 `CONTRACT-B7-I18N.md` 给 integrator 提供 **C++ 菜单本地化最小接线方案**（不需要 C++ 回调 Blood）：
   - 在 `win/comp_host.cpp` 增加一个静态标签表（`std::wstring g_loc_labels[512]` 或 `std::map<int, std::wstring>` + SRWLOCK/普通单线程即可因为都在 UI 线程）与新导出 `tb_set_menu_labels(ptr_addr: u64, byte_len: u64)`（解析 UTF-8 `cmd\tlabel\n` 文本填充 map）以及辅助函数 `HMENU` 构建后 `AppendMenuW` 处用一个包装小 lambda `loc_append(menu, flags, id, default_wstr)`：若 map 有 `id` 且非空就用 map 里的宽串，否则用 `default_wstr`。给出 `win/comp_host.cpp` 可直接插入的 C++ 代码与替换 `AppendMenuW` 的脚本式说明（替换覆盖 `cmd` 命中的那些 `AppendMenuW` 调用——注意含动态标签如 `恢复隐藏的应用 (N)` 或带 `%` 的项保持默认或拼接 N，契约里写清排除规则）。
   - `bridge.blood` `Win` service 加 `fn set_menu_labels(ptr_addr: u64, byte_len: u64) = "tb_set_menu_labels";` 的声明片段；`main.blood` 启动与设置里语言 `set_lang` 改变时构造 `pack_menu_table(lang)` 用 `std.ffi.CStr` 调 `Win.set_menu_labels` 后 `repaint` 的 Blood 片段；以及设置面板语言下拉切换的 hook 位置（读当前 `panel_settings` 点击里语言 id 处理位置）。
- commit 你的两个新文件，worker_done 简明回报（映射成功的菜单 cmd 数 / 总 cmd 数、测试数）。目标 30 分钟。
