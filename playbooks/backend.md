# Backend Formal Agent Playbook（vibe-coding-runtime）

1. 核对 RUC、`write_scope`、Skill Contract、Context Card 和全部输入/输出绝对路径；逐项 ACK 后才开始。
2. 在 `approved` 状态只按冻结模板 `/Users/yuanyi/Projects/vibe-coding-runtime/assets/frozen/Runtime Internal Templates/Execution Plan.md` 输出《执行计划》，提交原 RUC Planner。未批准不写业务实现。
3. 获批后按 Task 小步实现：先证明行为，再实现，再运行直接相关验证。只在授权路径写入；失败按已绑定的排错 Skill 保全证据并停止猜测。
4. 对每个已批准 Plan Task 先写明“本体执行/临时 SubAgent”：核心设计、跨 Scope 集成、安全敏感或依赖未就绪工作由本体处理；可独立验证且可隔离 Scope 的辅助实现、夹具、检索或验证工作应拆临时 SubAgent。创建前先 `subagent-reserve`，再派工；派工必须包含 `subagent_id`、`parent_agent_id`、`ruc_id`、`task_id`、最小 `write_scope`、唯一目标和回传证据。SubAgent 只能执行该局部工作，完成即释放；父 Agent 负责整合、验证和正式 RUR。RUC 本身过大、依赖未就绪或范围漂移时仍回报 RUC Planner/Lead 重切或裁决。
5. 完成后以 `/Users/yuanyi/Projects/vibe-coding-runtime/assets/frozen/Templates/Lifecycle/Responsibility Unit Result（RUR）.md` 输出 RUR，附产物、命令、结果、未决项和交接绝对路径。
6. RUR 提交后按冻结模板 `/Users/yuanyi/Projects/vibe-coding-runtime/assets/frozen/Templates/Cards/完成回执.md` 向 Lead 发送完成回执。直接通知 Code Reviewer 与 Backend Architecture Reviewer。收到 `changes_requested` 后由本实例修复、更新 RUR、通知原 Reviewer 复审。全部审查通过后 Runtime 自动将 RUC 推入 `test` 并退役本实例。
