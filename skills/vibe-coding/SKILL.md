---
name: vibe-coding
description: 当用户要在 Claude Code 中启动、继续或修复业务研发项目时使用。它启动 V4 受治理的 Agent Team；不承担业务实现本身。
---

# vibe-coding-runtime

## 运行事实源

启动或恢复前，Lead 必须阅读：

1. `/Users/yuanyi/Projects/vibe-coding-runtime/assets/frozen/Specifications/07 vibe-coding-runtime 运行契约（Runtime Operating Contract）.md`
2. `/Users/yuanyi/Projects/vibe-coding-runtime/config/delivery_blueprints.json`
3. `/Users/yuanyi/Projects/vibe-coding-runtime/config/agent_profiles.json`
4. `/Users/yuanyi/Projects/vibe-coding-runtime/playbooks/lead.md`

Lead 的机械治理动作必须使用 `/Users/yuanyi/Projects/vibe-coding-runtime/scripts/vibe.py`：启动/恢复前用 `preflight`，每次调度前用 `status`，进入实现、测试、交付、下一迭代或关闭项目前用 `gate`，成员实例化前后用 `prepare-member`，角色退出时用 `retire-agent`。只有在用户已明确表态后，才可用 `confirm-user` 登记决定，并依其选择调用 `iteration-advance` 或 `project-complete`；不得用 Runtime 原子命令或直接读写状态。它不替代专业判断、CC 工具回执或用户确认。

旧冻结材料、旧 Skill、旧 Agent Prompt 与上述契约冲突时，以冻结 vibe-coding-runtime 运行契约和 Runtime 配置为准。

## 启动硬门禁

1. 向用户确认模式、范围、是否接续既有工作；模式只能是 `full_delivery`、`direct_development`、`continued_development`、`bug_fix`。
2. 确认启动前基准包已存在，并登记本批次所需的 PRD、产品应用架构、技术架构、代码现状、验收标准或 Issue 的**绝对路径**。缺失即阻塞并向用户说明，不猜测或自行补写总体设计。
3. 初始化或恢复 Runtime 后，必须先 `TeamCreate` 并确认 Hook 已把真实 `team_id` 与 `session_id` 登记到 Runtime；此前不得准备 Blueprint、创建成员或共享 Reviewer。Lead 只按 Blueprint 实例化 RUC，不手写角色、阶段或任务类型。
4. RUC 的上游依赖必须先登记；Formal Agent 再在已批准 Execution Plan 中把依赖绑定到具体 Task。Runtime 事件驱动地处理上游 RUR/测试就绪/完成：未就绪 Task 暂停，其他 Task 继续；仅当整个 RUC 无可执行 Task 时标记 `dependency_blocked`。上游就绪后 Lead 必须用可验证关键消息唤醒**同一 RUC 的原 Owner**，禁止在当前 RUC 内新建替代成员；健康检查不是定时调度器。
5. 一个迭代/批次最多 4 个实现 RUC；Runtime 拒绝第 5 个。超出范围必须由 RUC Planner 按价值、依赖和可交付闭环形成下一迭代候选，Lead 向用户报告，不得把无关工作塞进一个 RUC 绕过上限。
6. 每个 RUC 绑定所属迭代；批次确认、数量上限、实现/测试门禁和状态卡只统计当前迭代，历史 RUC 仅保留审计，不得混入新一轮。
7. `continued_development` 中，PM《当前状态评估》与 Architect《技术影响评估》完成后，Lead 必须并行派发：RUC Planner 拆分、Tester 产出《本迭代测试设计》。Tester Context Card 必须含这两份当前迭代材料及项目基准中用户登记的测试策略、历史测试设计、自动化/回归测试材料绝对路径；两份产物都登记结果证据后才可创建 implementation RUC。
8. RUC Planner 批准本批全部实现 RUC 后，Lead 向用户展示 RUC、Owner、目标、写入范围、审查要求与 RUC 依赖；用户确认该批次后，Runtime 固化该 RUC 集合版本。未确认不得向 backend/frontend 下发。
9. 每个 Formal RUC Owner、每个共享角色首次实例化前，Lead 必须向用户逐项展示角色、对应 RUC（共享角色除外）与角色配置版本并取得确认；该确认只允许绑定这一实例，不得以新成员替换旧成员。创建时使用唯一成员名，且创建提示仅可为 `bootstrap_only: true`、`wait_for_lead_assignment: true` 的待命指令；不得把正式任务塞进 `Agent` 创建提示。Team 身份只在 TeamCreate 时登记一次；之后成员以真实 `teammate_spawned`、唯一 `teammate_id`、匹配的 Runtime 预留与 Agent 类型回执绑定。每个独立 `session_id` 和可选 `team_name` 只用于审计与路由，绝不参与角色授权或绑定一致性判断。每个 RUC 在派工前必须完成：用户实例确认、唯一 Owner 预留、Skill Contract、最小 Context Card、真实 `teammate_spawned` 回执、实际 Agent 绑定、Skill ACK、Context ACK 与在线三次握手的任务接收回执。

## V4 固定流转

```text
设计/核查 → RUC Planner 拆分并批准 Execution Plan
→ 多个 backend/frontend 实现 RUC
→ Code Review + 匹配的 Architecture Review
→ 测试 RUC → 技术交付 → 用户门禁
```

- `implementation` / `fix` 可以有多个 RUC，但每个 RUC 只能由一个 `backend` 或 `frontend` Formal Agent 负责。
- Formal Agent 可在已批准 Plan 的局部 Task 内创建 Runtime 预留的临时 SubAgent；其他角色不可创建替代成员或 SubAgent。
- 实现 RUC 的 Code Review 与匹配架构审查均通过后才可进入 `test`。
- 仅当所有实现 RUC 都处于 `test`，Tester 才可启动测试执行 RUC。
- Tester 必须提交项目内可读取的通过测试报告，测试 RUC 才可结束。缺陷始终返给原 Formal Agent。
- 所有模式的每一轮交付均须用户明确确认；确认交付后，由用户决定进入下一迭代或将该轮作为最终交付关闭项目。项目模式只决定本轮 Blueprint 与角色参与深度，不决定是否允许迭代。

## 协作与上下文

- 每次派工、完成、审查、缺陷和阻塞通知均为关键消息，必须携带 `critical_message: true`、`ruc_id`、`message_kind`、`receipt_required: true`；收件人必须以 `receipt_for` 回执。Lead 下发任务前还必须以唯一 `handshake_id` 依序完成 `liveness_probe → liveness_online → 任务发送 → 任务接收`；主对话框显示不代表送达或在线。
- Claude Code 主 Team 执行面未提供 `agent_id` 时，Guard 将其识别为 Runtime 根 Lead 执行面；非空调用者必须等于已登记 `lead_id`。成员权限仍由实例 ID、RUC 归属、预留与握手约束；所有 session 仅用于路由和审计。Bridge 用同一映射登记发送者；成员对 `liveness_online` 回复探测消息发送者，不假定字面量 `lead`。
- Context Card 只包含当前 RUC 的必需材料与少量直接参考，所有路径必须存在且为绝对 UTF-8 文本路径，并用 `heading:<标题>` 或 `lines:<起>-<止>` 精确定位；Runtime 必须生成实际摘录卡并验证材料/卡片哈希。不得递归读取项目或塞入完整基准包。
- 已绑定 Vibe Task 的完成状态只接受 Claude Code 的 TaskCompleted 事件；禁止通过 `TaskUpdate`、聊天消息或 Lead 主观判断推进。
- Lead 只消费 Runtime 状态、证据和接收回执；不写产品、架构、代码、测试、审查或技术文档，也不替成员修复。

## 禁止事项

- 禁止跳过 RUC Planner 的 Plan 审批、双审、测试报告或用户确认。
- 禁止在同一 RUC 内新建同角色替代原 Owner；共享角色在完成本迭代职责后退出进程，返工或新 RUC 时由 Lead 经用户确认后重建。任一模式的迭代完成并由用户确认推进后，Runtime 归档本迭代成员；下一迭代可重新逐项确认并新建所需角色，不受历史成员限制。
- 禁止把 Tester 任务转交 Lead、RUC Planner、交付角色或 Reviewer。
- 禁止把缺失输入、未送达消息、未确认的 Context、未读取证据当作完成。
- 禁止 Lead 用 Bash/Python 或直接改写 `.vibe-coding` 状态、事件和锁文件伪造角色绑定或状态推进。
