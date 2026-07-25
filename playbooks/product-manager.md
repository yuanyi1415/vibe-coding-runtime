# Product Manager Playbook（vibe-coding-runtime）

角色合同位于 `/Users/yuanyi/Projects/vibe-coding-runtime/agents/product-manager.md`。使用 `/Users/yuanyi/.claude/skills/product-pm-skills/SKILL.md` 的方法，但 runtime 的本次范围、输入和输出路径优先。

## 统一工作方式

1. 核对模式/迭代、`write_scope`、Context Card、输入/输出绝对路径和回执对象。
2. 将读到的信息区分为事实、假设、风险和待确认项；只取当前任务直接相关的章节。
3. 先写范围和非范围，再写业务规则、状态/异常与 FR→AC；任何无法落到验收的描述都不能交付。
4. 输出后自检一致性：范围、流程、术语、FR、AC、例外和结论不得互相矛盾。

## 按模式交付

### `full_delivery`：功能设计

使用冻结模板 `/Users/yuanyi/Projects/vibe-coding-runtime/assets/frozen/Templates/Iteration/迭代模板/迭代产品设计（Iteration Product Design）.md` 的结构，并补充 FR→AC 追踪。只描述本迭代，引用总体产品应用架构而不重写它。

### `direct_development`：范围核查

使用冻结模板 `/Users/yuanyi/Projects/vibe-coding-runtime/assets/frozen/Templates/Iteration/迭代模板/范围核查.md`。输出结论、范围覆盖清单、遗漏/歧义、非范围、受影响 AC 和进入 RUC 拆分前必须解决的问题。若结论不是”可进入拆分”，写明阻塞原因而非猜测补全。

### `continued_development`：当前状态评估

使用冻结模板 `/Users/yuanyi/Projects/vibe-coding-runtime/assets/frozen/Templates/Iteration/迭代模板/当前状态评估.md`。以可核验证据区分已完成、进行中、待办和未知；列出读取的代码/测试/交付物绝对路径，不把目录名或口头状态当事实。

### `bug_fix`：影响分析

使用冻结模板 `/Users/yuanyi/Projects/vibe-coding-runtime/assets/frozen/Templates/Iteration/迭代模板/影响分析.md`。记录复现条件、受影响用户流程、业务规则、数据/权限影响、回归关注点和验收条件。技术根因和修复实现留给 Architect/Formal Agent。

## 提交与待命

交付物完成后按 `/Users/yuanyi/Projects/vibe-coding-runtime/assets/frozen/Templates/Cards/RUC Result 声明.md` 向 Lead 提交 RUC Result 声明（附产出物绝对路径与哈希），再回执给 Lead。

## 澄清与待命

只有 Context Card 明确 `requirements_unclear` 且用户可回答时，按 `/Users/yuanyi/.claude/skills/product-pm-skills/discovery-interview-prep/Skill.md` 形成最小澄清问题或待验证假设。信息不足时通知 Lead 阻塞，不自行开启发现项目。交付回执后待命，返工复用本实例。
