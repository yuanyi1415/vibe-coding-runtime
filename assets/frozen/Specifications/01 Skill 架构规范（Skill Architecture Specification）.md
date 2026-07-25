# V4 Skill 架构规范

本规范定义 vibe-coding-runtime 的能力装配边界。它与 `07 vibe-coding-runtime 运行契约`、Runtime 配置共同构成唯一运行事实源；不沿用旧版项目经理、迭代规划师或交付治理链路。

## 分层

| 层级 | 位置 | 职责 | 禁止承担 |
|---|---|---|---|
| 入口 Skill | `skills/vibe-coding/SKILL.md` | 识别研发意图、启动与恢复协议 | 专业产出、状态绕过 |
| Runtime | `runtime/governance.py` | 状态、门禁、证据、版本与上下文账本 | 业务内容判断 |
| Hook | `hooks/` | 捕获 CC 事件并拒绝越权工具调用 | 推断或代写成员工作 |
| Agent 合同 | `agents/` | 角色边界、必需/按需 Skill、输入输出 | 替代 Runtime 状态机 |
| Playbook | `playbooks/` | 角色的最小动作次序 | 新建额外流程 |

## V4 角色与 Skill 规则

- Lead 不加载专业 Skill，只读取入口 Skill、运行契约和 Lead Playbook；只调度，不产出专业内容。
- RUC Planner 必须使用 `ruc-decomposition`、`planning-and-task-breakdown` 与 `context-engineering`：前者只生成可实例化的 RUC 候选清单，后两者提供粒度、依赖、验收和最小上下文方法；RUC Planner 再独立审批 Execution Plan。
- 产品经理、Architect、Tester、Formal Agent、Reviewer、Tech Writer 只能使用各自 Agent 合同列出的绝对路径 Skill；条件 Skill 必须有触发条件。
- backend 与 frontend 是唯一 Formal Agent；只有它们可在已批准 Plan 的局部 Task 中使用 Runtime 预留的临时 SubAgent。
- 禁止 `writing-plans`、旧 `project-manager`、旧 `iteration-planner` 或未配置角色改变 V4 RUC、Plan、Task、测试和验收状态。

## 加载与确认

1. Runtime 根据 Agent Profile 生成 Skill Contract，记录每个 Skill 的绝对路径与哈希。
2. Agent 必须 ACK Contract 和实际 Context Card 后才可运行。
3. Context Card 仅含精确定位后的真实摘录；材料、卡片或哈希漂移时必须重建并重新 ACK。
4. Skill、Agent Prompt、Playbook 与 Runtime 冲突时，以 Runtime 与 `07 vibe-coding-runtime 运行契约`为准。

## 维护规则

- 新能力必须先明确 Owner、输入、写入范围、验证证据和 Runtime 门禁，再加入 Profile。
- 不得用长 Prompt 替代状态、消息、Team、Task 或证据账本。
- 任何变更必须更新对应冻结材料哈希并通过契约测试。
