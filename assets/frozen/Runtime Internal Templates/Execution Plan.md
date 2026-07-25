# Execution Plan

> Formal Agent 针对单个 RUC 的执行契约。它只描述如何完成已确认 RUC，不改写需求、架构、RUC Owner 或 `write_scope`。

```yaml
id:
ruc:
revision:
objective:
runtime_evidence:
  # 提交时由 Runtime 固化：本文件绝对路径与 evidence_hash；修订后必须重新提交。
  absolute_path:
  evidence_hash:

tasks:
  # 每项必须包含：id、目标、ruc_dependencies、write_scope、验收标准、验证方式、状态
  # ruc_dependencies 只可引用 RUC 已声明的 upstream_ruc_id；未就绪时状态为 waiting_dependency。
  - id:
    objective:
    ruc_dependencies: []
    write_scope: []
    acceptance_criteria: []
    verification: []
    status: ready # ready | waiting_dependency | completed

dependencies:
  # RUC 级依赖的镜像清单：upstream_ruc_id、ready_when、required_artifact
parallel_groups:
estimated_artifacts:
risks_and_blockers:

approval:
  required_approver: ruc-planner
  status: submitted # submitted | approved | changes_requested | superseded
  submitted_evidence_path:
  submitted_evidence_hash:
  approved_by:
  approved_at:

status: draft # draft | submitted | approved | superseded | completed
```

## 使用规则

- **创建**：原 Formal Agent 收到 RUC、Skill Contract 和 Context Card 后创建，写入 RUC 允许的目录。
- **审批**：只由 RUC Planner 从 RUC 目标、依赖、粒度、`write_scope` 和验收标准角度审批；Lead 不得代替审批。
- **证据绑定**：提交路径必须是项目内的绝对路径；Runtime 在提交时记录内容哈希。审批前再次校验，文件不存在或内容漂移即退回原 Formal Agent 重提。
- **启动**：只有 `approval.status: approved` 且 Runtime 已登记批准回执，才能开始实际开发。
- **依赖**：原 Formal Agent 每次创建 Task 前查询 Runtime。`waiting_dependency` Task 不得创建；先执行同 RUC 的 `ready` Task。仅当全部剩余 Task 都在等待时，RUC 才为 `dependency_blocked`；它不能进入 Review 或提交 RUR。
- **修订**：范围、依赖、写入范围或验收标准变化时递增 `revision`、将旧版本标记为 `superseded`，并重新提交原 RUC Planner。
- **完成**：Task 全部完成并经验证后，原 Formal Agent 更新完成情况、生成 RUR，再进入审查。
