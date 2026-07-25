# V4 Runtime 对象规范

Runtime 保存流程事实与可验证证据，不保存专业交付物正文。

## Project 与 Team

| 对象 | Runtime 字段 | 不可绕过规则 |
|---|---|---|
| Project | 模式、目标、迭代、状态、上下文窗口 | 模式只允许 `full_delivery`、`direct_development`、`continued_development`、`bug_fix` |
| Team | `team_id`、`session_id`、Lead、创建时间 | 真实 TeamCreate 回执登记前，不得准备 Blueprint、预留/绑定成员或创建共享成员 |
| Blueprint | 模式阶段、阶段状态、RUC ID | 只从 `delivery_blueprints.json` 实例化；不得手写阶段或角色 |

## RUC 与成员

| 对象 | 核心字段 | 规则 |
|---|---|---|
| RUC | Owner、目标、`write_scope`、依赖、审查、生命周期 | 一实现 RUC 一 Formal Agent；实现 Owner 仅 backend/frontend |
| Reservation / Agent | 角色、会话、Agent ID、Profile 哈希、Contract 哈希 | 同一 RUC 只绑定原 Owner；返工不得新建替代成员 |
| Shared Reservation / Shared Agent | 共享角色、会话、Agent ID、Profile 哈希、Shared Contract 哈希、当前 RUC | RUC Planner 与 Reviewer 必须先预留、签约、真实绑定、Skill ACK；每次工作还须当前 RUC 的共享 Context Card ACK 与显式指派 |
| SubAgent | 父 Agent、Plan Task、最小写入范围、证据 | 只由原 Formal Agent 预留；不得创建 Task/Agent 或产生正式交付物 |

## Plan、Task 与依赖

- Execution Plan 记录原 Owner、任务引用、每项 Task 状态和 Task 级上游依赖；只有登记的 `ruc-planner` 实例可批准。
- Execution Plan 必须有项目内的绝对文件路径、提交时内容哈希和批准人/时间；文件缺失或漂移时不得批准或启动。
- Claude Code Task 仅是 Runtime 已批准 Plan Task 的执行载体。TaskCreate 必须携带 RUC、Plan 与任务引用。
- 已绑定的 Vibe Task 状态由 Runtime 观察 `TaskCompleted` 事件；禁止直接 TaskUpdate 推进状态。
- RUC 依赖的就绪条件只有 `rur_submitted`、`test_ready`、`done`。未就绪 Task 为 `waiting_dependency`；只有所有剩余 Task 均等待时，RUC 才为 `dependency_blocked`。

## 证据对象

| 对象 | 最低事实 |
|---|---|
| Context Card | 精确材料定位、实际摘录、来源哈希、卡片文件哈希、预算、ACK |
| RUR | 原 Owner、版本、项目内可读取证据 |
| RUC Result | 设计、测试设计或交付 RUC 的原 Owner、版本、项目内结果文件路径、内容哈希 |
| Review | 对应 Reviewer、决策、报告绝对路径 |
| Test Result / Defect | Tester、报告、缺陷 ID、原 Owner 路由 |
| Critical Message | 发送人、收件人、RUC、类型、独立接收回执 |
| User Confirmation | 检查点、版本、确认 ID、实现 RUC 批次 |

## 生命周期

- 实现 RUC：`draft → approved → running → review → test → done`；会签或测试返工只回到原 Owner 的 `running`。
- 设计、测试设计和交付 RUC：`draft → approved → running → done`；进入 `done` 前必须登记原 Owner 的 RUC Result。测试执行的通过 Test Result 仍是其专用关闭证据。
- `dependency_blocked` 是执行标记，不是生命周期状态，绝不等同于 `review` 或完成。
