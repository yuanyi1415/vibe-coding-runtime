# V4 Runtime 运行机制

## 1. 启动与 Team 门禁

1. Lead 与用户确认模式、范围、迭代与基准材料。
2. Runtime 初始化后，Lead 必须先执行真实 TeamCreate；Hook 将 `team_id` 与 `session_id` 写入 Runtime。
3. 未登记 TeamCreate 回执时，Blueprint、成员预留、成员绑定和共享成员登记全部失败。
4. Lead 只按 Blueprint 实例化 RUC，不创建匿名、替代或未配置角色；同一 RUC 禁止替代 Formal Owner、同一迭代禁止替代共享成员。下一迭代经用户确认推进且旧成员归档后，可重新确认并创建新成员。

## 2. RUC 批次与用户确认

1. PM / Architect / Tester 按当前模式完成设计或核查；原 Owner 必须先提交项目内结果证据与哈希，Runtime 才允许其 RUC 完成；在同一 RUC 内完成后待命并复用。`continued_development` 中，当前状态评估与技术影响评估完成后，RUC Planner 拆分和 Tester《本迭代测试设计》并行启动；Tester 输入必须包含两份当前迭代材料及项目基准的测试材料。
2. RUC Planner 基于最小上下文输出 RUC 列表，登记 Owner、依赖、交接物、写入范围和验收标准；一个迭代/批次最多 5 个实现 RUC，超出部分必须作为下一迭代候选。
3. 仅当 RUC 列表与 `continued_development` 的《本迭代测试设计》均有结果证据，Lead 才可将合格实现 RUC 置为 `approved`；Runtime 计算含依赖在内的 RUC 批次版本。
4. 用户确认该版本后，才可向 backend/frontend 下发；确认后新增实现 RUC 必须重新规划和确认。

## 3. Formal Agent 执行

1. 对每个实现 RUC：预留原 Owner → Skill Contract → 生成实际 Context Card → 绑定 Agent → Skill/Context ACK → `running`。
2. 共享 RUC Planner 与 Reviewer：共享预留 → Shared Skill Contract → 真实 Agent 绑定 → Shared Skill ACK；每次处理一个 RUC 前还必须生成并 ACK 该 RUC 的共享 Context Card，Runtime 才能显式指派。
3. 原 Formal Agent 提交含绝对文件路径和哈希的 Execution Plan；只有 Runtime 登记且已获当前 RUC 共享上下文指派的 RUC Planner 可批准。Plan 文件漂移即失效。
4. 每个 CC Task 必须绑定已批准 Plan 引用。直接 TaskUpdate 不得改变 Vibe Task 状态；TaskCompleted 事件才可登记完成。
5. 原 Formal Agent 仅在 `write_scope` 内执行、验证并汇总 RUR；所有 Task 完成且证据齐全后，RUR 才可进入 Review。

## 4. 依赖与消息

- RUC 依赖落到具体 Task。Owner 每次创建下一项 Task 前检查 Runtime：`ready` 即执行，`waiting_dependency` 即跳过并继续其他 ready Task。
- 无 ready Task 时 RUC 标记为 `dependency_blocked`；不得空想循环、提交 RUR 或进入 Review。
- 上游提交 RUR、进入 `test` 或 `done` 时，Runtime 事件驱动重算下游。恢复可执行的下游 RUC 生成影响项；Lead 必须以关键消息唤醒同一原 Owner并登记通知。
- 所有派工、完成、审查、缺陷与阻塞消息都需要 Runtime 记录发送和收件人独立回执。

## 5. 审查、测试与交付

1. Code Reviewer 与匹配的 Architecture Reviewer 必须对同一 RUR 版本独立批准；任一修改意见返给原 Formal Agent。
2. 所有实现 RUC 进入 `test` 后，Lead 才可启动 Tester 的测试 RUC。
3. 测试失败或阻塞必须带缺陷 ID，路由给覆盖范围内的原 Formal Agent；测试通过才收口实现 RUC。
4. 测试通过后 Tech Writer 整理已确认事实。所有模式的本轮交付均需用户确认；确认后由用户决定进入同一模式的下一迭代，或将本轮作为最终交付关闭项目。模式只决定每轮的前置工作和角色参与深度。

## 6. 上下文与恢复

- Context Card 必须由存在的 UTF-8 文本、Markdown 标题或行范围提取真实摘录，受单材料与总预算限制。材料或卡片漂移后 ACK 失败，必须重建。
- SessionStart、PreCompact 与健康检查只保存快照、报告未接收消息/阻塞，不新建替代成员。
- Runtime 状态、事件、证据与冻结材料不一致时失败关闭；不得凭对话记忆补写状态。
