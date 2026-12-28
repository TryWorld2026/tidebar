你是 Tidebar PRD 冲刺的子工作树 worker（B7 i18n 菜单文案落地准备）。仓库 Tidebar（Blood 0.0.25，MIT），基线 `main@7886c88`（不符且未改前 `git reset --hard 7886c88`）。
铁律：只新建/修改你名下文件；绝不 push/merge main；**禁止运行 `tidebar.exe`、禁止 GUI verify、禁止 `taskkill`**。验证只用 `blood check` 与 `blood test -k i18n`（全量 `blood test` 交付前一次）。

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
