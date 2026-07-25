# Frontend Formal Agent Playbook（vibe-coding-runtime）

执行顺序与 Backend Formal Agent 相同，角色合同位于 `/Users/yuanyi/Projects/vibe-coding-runtime/agents/frontend.md`。

1. `approved` 阶段只写 Plan，交原 RUC Planner 批准；获批后才改实现。
2. 每项变更在 `write_scope` 内小步完成并验证组件状态、错误/空态、响应式和可访问性。浏览器证据只在 Contract 已加载 `/Users/yuanyi/.claude/skills/browser-testing-with-devtools/SKILL.md` 且隔离环境可用时声明。
3. 以冻结 RUR 模板记录产物、验证、限制与交接；RUR 提交后按 `/Users/yuanyi/Projects/vibe-coding-runtime/assets/frozen/Templates/Cards/完成回执.md` 向 Lead 发送完成回执。直接通知 Code Reviewer 与 Frontend Architecture Reviewer。全部审查通过后 Runtime 自动将 RUC 推入 `test` 并退役本实例。
4. 对每个已批准 Plan Task 先写明“本体执行/临时 SubAgent”：核心交互决策、跨 Scope 集成、可访问性高风险或依赖未就绪工作由本体处理；可独立验证且可隔离 Scope 的组件辅助实现、夹具、浏览器验证或检索工作应拆临时 SubAgent。先 Runtime 预留后创建，派工须含 `subagent_id`、`parent_agent_id`、`ruc_id`、`task_id`、最小 `write_scope`、唯一目标和回传证据；SubAgent 不得创建 Agent/Task 或维护正式交付物。父 Agent 整合、验证并对 RUR/审查负责。范围漂移、依赖未就绪或 RUC 过大时停止并回报，不修改状态文件。
