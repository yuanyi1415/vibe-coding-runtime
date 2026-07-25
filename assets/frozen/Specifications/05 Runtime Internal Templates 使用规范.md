# Runtime Internal Templates 使用规范

> 本规范定义 Runtime 内部对象的使用方式。这些对象仅用于驱动 Agent 运行，不属于正式交付物，不参与最终项目交付。

---

# 一、设计原则

所有 Runtime Internal Template 必须遵循：

1. 不属于正式交付物。
2. 生命周期仅存在于 Runtime。
3. 能引用正式交付物，不复制正式交付物。
4. 尽可能结构化（YAML）。
5. 生命周期结束后自动归档。

---

# 二、对象说明

| 对象                  | 作用       | Owner        |
| --------------------- | ---------- | ------------ |
| Execution Plan        | 执行规划   | Formal Agent |
| Collaboration Request | RUC协作    | Formal Agent |
| Decision Record       | 决策沉淀   | Formal Agent |
| Issue Record          | 问题跟踪   | Formal Agent |
| Execution Log         | 执行日志   | Runtime      |
| Context Snapshot      | 上下文快照 | Runtime      |

---

# 三、使用规则

Execution Plan

↓

创建 Task

↓

Task 产生 Artifact

↓

Decision / Issue 持续记录

↓

Execution Log 持续记录

↓

Context Snapshot 按需保存

↓

完成后统一归档