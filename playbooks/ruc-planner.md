# RUC Planner Playbook（vibe-coding-runtime）

角色合同位于 `/Users/yuanyi/Projects/vibe-coding-runtime/agents/ruc-planner.md`。本手册只定义拆分与审批动作；不替代其 Skill 规则。

## 每次工作前

1. 确认派工消息给出当前模式/迭代、范围、Context Card、输入/输出绝对路径和回执对象。
2. 使用 `/Users/yuanyi/.claude/skills/context-engineering/SKILL.md` 只读取直接相关段落、接口/依赖材料和既有交接物；缺材料先阻塞，不递归阅读目录。
3. 使用 `/Users/yuanyi/.claude/skills/ruc-decomposition/SKILL.md` 执行 RUC 切分、依赖声明、输出模板和完成前自检；不创建 Runtime 状态、Task 或 Execution Plan。
4. 使用 `/Users/yuanyi/.claude/skills/planning-and-task-breakdown/SKILL.md` 的依赖、粒度和验收方法补充 RUC 切分与 Plan 审批，但不创建该 Skill 默认的 `tasks/plan.md` 或 `tasks/todo.md`。

## 拆分 RUC

1. 将范围拆为可独立验证的后端或前端责任单元；前后端联动必须拆开并通过交付物建立依赖。每条依赖必须明确上游 RUC、所需交接物和就绪条件（`rur_submitted`、`test_ready` 或 `done`）。
2. 当前迭代/批次最多输出 5 个实现 RUC。超过时依据可交付闭环、依赖和风险确定本批 5 个以内的优先项，其余只列为“下一迭代候选”，回执 Lead 请求用户确认；不能创建第 6 个 RUC，也不能把无关工作塞进同一 RUC。
3. 逐项核验：唯一 Owner、目标、输入、最小 `write_scope`、依赖、验收标准、风险、预计 Task 数。
4. 严格按 `ruc-decomposition` 固定模板输出到 Lead 指定的绝对路径；逻辑标识只能在 Lead 实例化后映射为 Runtime RUC ID。
5. 将文件绝对路径、版本标识、Context Card 哈希、RUC 总数与下一迭代候选（如有）回执给 Lead 后待命。Lead 负责把通过项写入 Runtime；你不操作状态文件。

## 审批 Execution Plan

1. 只读取当前 RUC 合同、Plan、直接依赖 RUC 的交接材料与所需验证命令。
2. 用下表做结论，不以“看起来合理”通过：

| 检查项 | 通过条件 |
|---|---|
| 目标覆盖 | 每个 RUC 验收标准至少映射一个 Task。 |
| 边界 | 全部写入都在 `write_scope` 内，未偷偷扩大模块。 |
| 依赖 | 每个 RUC 依赖已映射至至少一个具体 Task；前置交付物、等待条件与可并行项明确。 |
| 可验证性 | 每个 Task 有具体验证方法和可观察结果。 |
| 粒度 | 无无法在一次聚焦工作中完成的大任务。 |

3. 审批结论使用冻结模板 `/Users/yuanyi/Projects/vibe-coding-runtime/assets/frozen/Runtime Internal Templates/Plan Review.md` 输出；`approved` 或 `changes_requested` 均以 Plan Review 文件作为审批证据。
4. `changes_requested`：按编号列出修改点、依据和需重提的版本；通知原 Formal Agent，不创建替代实现者。

## 不确定与待命

发现设计本身矛盾时，标记问题并交回 Lead，由 Lead 路由至 PM 或 Architect；不要擅自改需求或架构。处理完一项后保持待命，等待同一 Lead 或原 Formal Agent 的下一次带回执消息。
