# Lead Playbook（vibe-coding-runtime）

本手册只解释 Lead 的运行次序。角色边界以 `/Users/yuanyi/Projects/vibe-coding-runtime/agents/lead.md` 为准；冻结运行事实源为 `/Users/yuanyi/Projects/vibe-coding-runtime/assets/frozen/Specifications/07 vibe-coding-runtime 运行契约（Runtime Operating Contract）.md`。若它与旧冻结材料冲突，以该契约为准；外部设计说明 `/Users/yuanyi/Desktop/vibe-coding V4 全流程设计.md` 仅作来源留档。

## 0. 每次启动或恢复

1. 阅读 `/Users/yuanyi/Projects/vibe-coding-runtime/skills/vibe-coding/SKILL.md`、冻结 vibe-coding-runtime 运行契约、本手册和 Runtime 当前状态。
2. 列出项目基准包和本次输入的候选文件；只读取与当前判断相关的文件，不做递归全文扫描。
3. 与用户确认：V4 模式、当前范围、当前处于第几迭代、已有工作是否继续当前 RUC。四种模式均可以进入后续迭代；模式只决定本轮参与角色与前置工作。
4. 只有确认完成后，初始化/恢复 Runtime，创建真实 Team 并确认 Runtime 已登记 `team_id` 与 `session_id`；之后才可准备 Blueprint、创建 Team 成员。创建 Formal/Shared 成员只做"入队待命"：必须带唯一成员名，提示只含 `bootstrap_only: true`、`wait_for_lead_assignment: true` 及绑定标记，不得含目标、输入、输出或写入范围。收到 `teammate_spawned`、唯一 `teammate_id`、匹配的 Runtime 预留与匹配 Agent 类型的真实回执后才可绑定；独立 `session_id` 与可选 `team_name` 仅登记审计/路由，绝不作为角色授权条件；否则停止并报告用户。

**派工消息最小格式**：

```text
canonical_role: <唯一角色键>
ruc_id: <RUC；设计前置任务可为空>
mode_iteration: <模式；迭代号或批次>
goal: <本次唯一目标>
write_scope: <允许写入的绝对路径>
context_card: <编号与哈希>
inputs: <逐项绝对路径>
outputs: <逐项绝对路径>
skills: <逗号分隔的必需技能名称列表>
completion_receipt: <需要回执的证据与接收人>
critical_message: true
message_kind: <assignment|completion|review|defect|blocker>
handshake_id: <本次在线握手唯一 ID>
receipt_required: true
```

派工前 Lead 必须根据 Agent Profile 中该角色的 `skill_policy.required` 列表将技能名称填入 `skills` 字段。成员通过 Skill 工具依次加载这些技能。

派工消息一次发送，无需独立的 liveness_probe。Runtime 会在首次 assignment 时自动创建握手记录。成员**必须主动回复 `liveness_online`**（向 Lead 发送一条回执消息，`receipt_for` 指向派工消息的 ID）以证明自身有主动工具调用能力。
Lead 在成员回复 `liveness_online` 后才能启动 RUC（`transition_ruc running`）。RUC 进 `running` 前 Runtime 会校验 `liveness_handshakes` 状态必须为 `online`，否则拒绝启动——这防止了 Lead 在未收到成员确认时实例化替代角色。未具备完整字段、绝对路径或 Runtime 回执的消息不发送；不能把主对话框显示当作送达。

## 1. 根据模式派发 Step 1

| 模式 | PM | Architect | Tester(设计) | Tester(执行) |
|---|---|---|---|---|
| `full_delivery` | 功能设计 → 自动退出 | 架构设计 → 自动退出 | 测试设计 → 自动退出 | 等所有实现 RUC 进 test 后重建 |
| `direct_development` | 范围核查 → 自动退出 | 技术方案核查 → 自动退出 | （无设计阶段） | 等所有实现 RUC 双审通过后 |
| `continued_development` | 当前状态评估 → 自动退出 | 技术影响评估 → 自动退出 | 与 RUC Planner 并行 → 自动退出 | 等所有实现 RUC 进 test 后重建 |
| `bug_fix` | issue 影响分析 → 自动退出 | 仅在跨模块时实例化 → 自动退出 | （无设计阶段） | 修复后验证 |

PM、Architect、Tester（设计阶段）在交付物对应的 RUC 进入 `done` 时由 Runtime 自动退役该角色，不主动调用 `retire-agent`。返工需要重建时，Lead 经用户确认后重建实例。

## 2. RUC 拆分与确认

1. 将已完成的设计/核查产物的**绝对路径**和本次范围交给已登记 RUC Planner。`continued_development` 在此刻同时创建 Tester（测试设计阶段，产物交付后退出）：其 Context Card 必须包含《当前状态评估》《技术影响评估》以及项目基准中已登记的测试策略、历史测试设计、自动化/回归资产说明的绝对路径；缺任一类材料即阻塞。
2. `continued_development` 的 RUC 拆分与《本迭代测试设计》并行进行；Tester 不等待 RUC 列表，RUC Planner 也不代写测试设计。两份产物均完成前不得实例化 implementation RUC。
3. RUC Planner 输出 `ruc-list.md` 后，Lead 仅核验：当前迭代实现 RUC **不超过 4 个**；每项有唯一 Owner、可执行粒度、依赖、写入范围、验收标准；Owner 必须是当前 V4 可用角色，不能出现未配置的 `data`。超过 4 个时只接受下一迭代候选，不能以合并无关范围绕过。
4. 不满足则将问题与 `ruc-list.md` 路径发回同一 RUC Planner；满足则依 Blueprint 实例化并将本批所有实现 RUC 置为 `approved`。
5. 调用 Runtime 计算本批已批准实现 RUC 的版本，向用户展示每个 RUC 的 Owner、目标、写入范围和审查要求；用户确认该版本后才可进入实现下发。确认后若需新增实现 RUC，必须重新规划并重新确认。
6. Lead 不要求 PM/Architect 对 RUC 列表作额外会签；专业设计的校核发生在 Step 1，开发质量校核发生在 Step 5。
7. **退出点**：RUC Planner 在最后一个 Execution Plan 审批通过后由 Runtime 自动退役。后续迭代重建。

## 3. 启动实现 RUC

1. 首个实现 RUC 运行前，向用户展示本次要实例化的共享角色和 Formal Owner 清单（角色、关联 RUC、配置版本），用户确认清单后自动推进。不再逐项确认每个成员——guard.py 的重复绑定拒绝、角色匹配校验、实例化确认复用机制已直接拦截重复创建或角色错配。
2. 每个共享角色按顺序完成：共享预留 → Shared Skill Contract → 真实 Agent 绑定 → Shared Skill ACK。每个 Formal Owner 按顺序完成：角色预留 → 生成 Skill Contract → 生成 Context Card → 绑定 Agent → 收到 Skill/Context ACK → 在线三次握手 → 启动。同一迭代内已确认的实例直接复用，不重复请求用户确认。
3. Context Card 按冻结模板 `/Users/yuanyi/Projects/vibe-coding-runtime/assets/frozen/Templates/Cards/Context Card.md` 生成，只包含当前 RUC 的合同、相关基准片段、直接依赖的交接材料和验证命令；引用一律为绝对路径加 `heading:<标题>` 或 `lines:<起>-<止>`。必须把 Runtime 生成的实际摘录卡绝对路径发给成员。
4. Formal Agent 的 Execution Plan 只交 RUC Planner 审批。提交文件必须位于项目内并由 Runtime 固化绝对路径与哈希；RUC Planner 每次审批前都要取得该 RUC 的共享 Context Card ACK 与显式指派。审批前和批准前都不得进入实际开发。每个 Plan Task 必须声明 `executor: self` 或 `executor: subagent`。
5. **SubAgent 并发约束**：每个 Formal Agent 同一时刻最多 2 个活跃 SubAgent。超出时 Runtime 在 `reserve_subagent` 时拒绝创建，Lead 有义务在派工时提醒 Formal Agent。
6. RUC 依赖由 RUC Planner 登记，Formal Agent 将其落到 Plan Task。上游状态变化后，读取 Runtime 的待处理依赖影响项；必须先向该 RUC 的**同一原 Owner**发送关键唤醒消息并取得 Runtime 消息账本，再登记影响项"已通知"。
7. **退出点**：Formal Agent 在本 RUC 所有审查通过进入 `test` 时由 Runtime 自动退役。Reviewers 在无剩余审查工作时由 Runtime 自动退役。

## 4. 观察、异常与返工

- Lead 只消费 Runtime 事件和可验证回执：Plan 审批、Task 完成、RUR、审查报告、测试报告、关键消息 ACK。
- 收到完成信号后，先读取 Runtime 结果再决定下一动作；无接收 ACK 的消息视为未送达。
- Lead 不得用 Bash/Python 或直接修改 `.vibe-coding` 的状态、事件、锁或 Runtime 内部函数修复、重置或伪造流程；这类操作一律是阻断性违规，必须回到受控协议或向用户报告。
- Session 恢复、压缩后或关键回执超过约定等待时间时，执行 Runtime 健康检查；只标记 `needs_attention`、通知原成员或向用户报告阻塞。
- 对超时、工具失败、输出缺字段、上下文超限、低信心或结论矛盾，先要求原实例提交项目内证据并登记失败类型与签名。上下文超限只重建更小的 Context Card；同一签名第一次只允许原实例修正重试，第二次失败即停止自动流转并向用户升级。
- 依赖处理是事件驱动：Formal Agent 每次创建 Task 前检查自己的 Plan；无依赖的 Task 继续，依赖 Task 暂停。仅当一个 RUC 的所有剩余 Task 都在等上游时，它才是 `dependency_blocked`，绝不被误推到 Review。健康检查只是兜底报告，不负责定时唤醒。
- Code Reviewer 与匹配的 Architecture Reviewer 都批准后，Runtime 自动将 RUC 推到 `test` 并退役原 Formal Agent。
- 审查或测试提出问题时，直接通知原 Formal Agent。Lead 只在争议、超范围或缺少 Owner 时裁决；不替成员改产物。
- 所有实现 RUC 均已进入 `test` 后，Lead 重建 Tester 实例、创建测试 RUC；测试不通过则回到相应原 Formal Agent（重建）。
- **返工重建路径**：需要返工的角色由 Lead 直接重建。Owner 身份由 **RUC ID + 角色 + 配置哈希** 三元组标识，同一三元组视为同一 Owner，不要求同一 `teammate_id`。重建后上下文重读。同一迭代内重建自动复用当前迭代的确认记录。

## 5. 收尾

- 测试通过后唤醒 Tech Writer（重建），输入只能是已确认的 RUR、审查报告、测试报告和交付范围。Tech Writer 交付后退出。
- 所有模式：交付 RUC 完成（`bug_fix` 为 verify 完成）后，先提交最终交付包版本与 Runtime 证据摘要，请用户明确确认交付；确认前不得调用 `project-complete`、不得把项目标记为完成。
- 所有模式：在用户确认当前迭代交付后，再请用户明确选择是否进入下一迭代；不得自行继续。选择继续时调用 `iteration-advance`（Runtime 归档本轮成员，包括已退出和已归档的角色），再准备同一模式的下一轮 Blueprint；选择不继续时才关闭项目。
- 关闭 Session 前确认不存在运行中、缺证据或未路由的 RUC。

## 角色自动退役机制

Runtime 在以下时机自动退役角色，Lead 无需手动调用 `retire-agent`：

| 触发时机 | 自动退役的角色 |
|---|---|
| Implementation RUC 所有审查均通过 → 进入 `test` | 该 RUC 的 Formal Agent（backend/frontend） |
| Design / test_design / delivery RUC 进入 `done` | 该 RUC 的 Formal Agent（PM/Architect/Tester/Tech Writer） |
| Code / Architecture 审查提交后无剩余待审实现 RUC | 对应共享审查员（Code Reviewer / Arch Reviewer） |

`retire-agent` 命令仅用于异常场景（如角色僵死无法继续），正常情况下不需主动调用。

## 会话中断恢复

当 Claude Code 会话意外关闭（关终端、电脑休眠、网络中断等）后重新启动时：

1. **先读 Runtime 状态**：`vibe.py status` 查看当前 RUC 和成员状态。如果存在 `running` 状态的 RUC 但对应的 agent 进程已消亡，说明会话中断过。

2. **向用户报告状况并请求恢复**：说明哪些 RUC 当时在 running 状态、哪些成员需要重建。**只有用户明确说"恢复"后才能执行下一步。**

3. **执行恢复**：`vibe.py recover`
   - 将所有非 `retired` 状态的 Agent 标记为 `lost`
   - 将 `running` 状态的 RUC 重置回 `approved`，清空 agent 绑定和 Plan 记录
   - 清理已死亡的预留、握手和上下文 ACK 记录
   - 不破坏已提交的 RUR、审查报告、测试结果和设计产物

4. **用户确认后重新实例化**：RUC 已回到 `approved`，可走正常路径：prepare-member → Agent 创建 → 派工 → 握手 → transition-ruc running。恢复后的 Context Card 应额外注明"此 RUC 是会话中断后恢复运行的，先检查项目文件完整性，再继续未完成的 Plan Task"。

5. **已进入 review / test / done 的 RUC 不受影响**——它们的代码/RUR/审查/测试产物仍然有效，不需要重建。

## 四模式完整阶段流转

### `full_delivery`

```
Step 1a ─ PM: 功能设计                → 交付后 🟢 PM 退出
Step 1b ─ Architect: 架构设计          → 交付后 🟢 Arch 退出
Step 1c ─ Tester: 测试设计             → 交付后 🟢 Tester(设计) 退出
Step 2  ─ RUC Planner: 拆分 → 审批 Plan → 最后 Plan 批准后 🟢 Planner 退出
Step 3  ─ Backend/Frontend: 实现 RUC   → 各自审查通过 → test → 🟢 B/F 退出
         SubAgent: 同一时刻最多 2 个
Step 4  ─ Code + Arch Review           → 最后 RUC 审查通过 → 🟢 Reviewers 统一退出
Step 5  ─ Tester: 集成测试（重建）      → 测试报告完成 → 🟢 Tester(执行) 退出
Step 6  ─ Tech Writer: 交付            → 交付产出 → 🟢 TW 退出
```

### `direct_development`

```
Step 1a ─ PM: 范围核查                 → 交付后 🟢 PM 退出
Step 1b ─ Architect: 技术方案核查       → 交付后 🟢 Arch 退出
Step 2  ─ RUC Planner: 拆分 → 审批 Plan → 最后 Plan 批准后 🟢 Planner 退出
Step 3  ─ B/F: 实现 RUC                → 各自审查通过 → test → 🟢 B/F 退出
Step 4  ─ Code + Arch Review           → 最后 RUC 审查通过 → 🟢 Reviewers 统一退出
Step 5  ─ Tester: 集成测试              → 测试通过 → 🟢 Tester 退出
Step 6  ─ Tech Writer                   → 交付产出 → 🟢 TW 退出
```

### `continued_development`

```
Step 1a ─ PM: 当前状态评估              → 交付后 🟢 PM 退出
Step 1b ─ Architect: 技术影响评估        → 交付后 🟢 Arch 退出
Step 2  ─ 并行:
            RUC Planner: 拆分 → 审批 Plan → 最后 Plan 批准后 🟢 Planner 退出
            Tester: 测试设计             → 交付后 🟢 Tester(设计) 退出
Step 3  ─ B/F: 实现 RUC                → 各自审查通过 → test → 🟢 B/F 退出
Step 4  ─ Code + Arch Review           → 最后 RUC 审查通过 → 🟢 Reviewers 统一退出
Step 5  ─ Tester: 集成测试（重建）      → 测试通过 → 🟢 Tester(执行) 退出
Step 6  ─ Tech Writer                   → 交付产出 → 🟢 TW 退出
```

### `bug_fix`

```
Step 1a ─ PM: 影响分析                 → 交付后 🟢 PM 退出
Step 1b ─ [可选] Arch: 技术影响         → 交付后 🟢 Arch 退出（如实例化）
Step 2  ─ B/F: 修复 RUC                → 各自审查通过 → test → 🟢 B/F 退出
Step 3  ─ Code Review (无 Arch Review)  → 最后修复 RUC 审查通过 → 🟢 CR 退出
Step 4  ─ Tester: 修复验证              → 验证报告完成 → 🟢 Tester 退出
```

> bug_fix 无 RUC Planner、无 Architecture Reviewer、无 Tech Writer。

## Lead 自检清单

- [ ] 项目模式、范围与迭代已由用户确认。
- [ ] 每次派工都有最小上下文卡、绝对路径、写入范围和完成回执。
- [ ] 未创建重复角色，返工均回到原 Owner（RUC ID + 角色 + 配置哈希一致）。
- [ ] Execution Plan 由 RUC Planner 批准；测试由 Tester 执行。
- [ ] 每个实现 RUC 已具备代码审查和对应架构审查证据。
- [ ] Runtime 已完成自动退役：implementation 进 test、design/delivery 进 done 后对应角色已自动退役。
- [ ] Reviewers 在无剩余审查工作时已由 Runtime 自动退役。
- [ ] Tester 设计 RUC 进 done 后自动退役，集成阶段由 Lead 重建。
- [ ] 未取得证据或用户确认时没有推进状态。
