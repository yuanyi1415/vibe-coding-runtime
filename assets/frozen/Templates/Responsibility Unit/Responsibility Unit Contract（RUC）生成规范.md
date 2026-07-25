# V4 RUC 生成规范

RUC 是将本批已确认输入切分为可执行、可验证、可返工责任单元的 Runtime 契约；它不是产品、技术或测试设计的替代品。

## 生成与生效

1. RUC Planner 使用当前模式的 PM / Architect / Tester 产物、基准材料和验收标准拆分 RUC。`continued_development` 中，RUC 拆分与 Tester《本迭代测试设计》并行：两者共同输入为当前状态评估、技术影响评估和项目基准测试材料；Tester 不等待 RUC 列表，RUC Planner 不代写测试内容。
2. 每个 RUC 必须明确：唯一 Owner、目标、输入绝对路径、最小 `write_scope`、输出、验收标准、风险与依赖。
3. 跨 RUC 依赖必须写为上游 RUC、就绪条件（`rur_submitted` / `test_ready` / `done`）和所需交接物。
4. Lead 只检查结构完整性并按 Blueprint 实例化；RUC Planner 不代替 Lead 改状态，Lead 不代替 RUC Planner 作专业拆分。
5. 一个迭代/批次最多 5 个实现 RUC。若范围需要超过 5 个独立责任单元，RUC Planner 仅保留本批可交付闭环内的最多 5 个，其余列为下一迭代候选；不得创建第 6 个或把无关工作合并绕过上限。
6. 所有实现 RUC 为 `approved` 后，用户确认 Runtime 计算的批次版本；此前不得下发 backend/frontend。`continued_development` 还必须先有已登记的《本迭代测试设计》结果证据。

## Owner 规则

- 实现 RUC 的 Owner 只能是 backend 或 frontend；一个 RUC 只有一个原 Formal Agent。
- 设计、测试执行和交付 RUC 的 Owner 由 Blueprint 固定。
- 不创建 `data`、旧 project-manager、迭代规划师、交付治理经理或其他未配置角色。

## Execution Plan 约束

- 原 Formal Agent 将 RUC 依赖映射到具体 Task；每个 RUC 依赖至少关联一个 Task。
- RUC Planner 只批准目标、依赖、粒度、写入范围、验收和验证均完整的 Plan。
- 未批准 Plan 不得创建实现 Task 或 SubAgent；已绑定 Task 不得靠 TaskUpdate 改写 Runtime 状态。

## 返工

- 范围、RUC 列表或依赖本身有问题，退回同一 RUC Planner。
- 实现、审查或测试问题，退回对应原 Formal Agent。
- Lead 只路由和记录，不代写产物，也不新建替代成员。
