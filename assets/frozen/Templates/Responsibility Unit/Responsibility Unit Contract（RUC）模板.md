# Responsibility Unit Contract（RUC）

> **由 RUC Planner 输出，Lead 从 blueprint 实例化后回填 Runtime 字段**
> **防爆炸规则**：每项依赖必须指向具体 RUC ID 和就绪条件；不写"等待上一阶段完成"这种模糊依赖。

---

## 1. 基础信息

| 字段 | 值 |
|---|---|
| RUC ID | `由 Lead 实例化后回填` |
| Blueprint Key | `iteration-product / iteration-architecture / iteration-test / implementation / test / delivery / fix / verify` |
| RUC 类型 | `design / test_design / implementation / test_execution / delivery` |
| 模式 | `full_delivery / direct_development / continued_development / bug_fix` |
| 迭代 | `<number>` |
| Owner 角色 | `product-manager / architect / backend / frontend / tester / technical-writer` |
| 状态 | `draft → approved → running → review → test → done` |

---

## 2. 目标与范围

**目标**：`<一句话本次 RUC 要完成什么>`

**写入范围（write_scope）**：
- `<绝对路径 1>`
- `<绝对路径 2>`

**非范围**：
- `<明确不包含的内容>`

---

## 3. 输入与依赖

| 输入/材料 | 绝对路径 |
|---|---|
| `<材料说明>` | `<path>` |

依赖（仅 implementation RUC）：

| 上游 RUC | 前置条件 | 所需交接物 |
|---|---|---|
| `<RUC ID>` | `rur_submitted / test_ready / done` | `<RUR / 测试报告>` |

---

## 4. 交付物

| 产物 | 路径 | 验收标准 |
|---|---|---|
| `<文件/接口>` | `<path>` | `<可验证条件>` |

---

## 5. 审查要求

| 审查类型 | 审查人角色 |
|---|---|
| `code` | `code-reviewer` |
| `architecture` | `backend-architect-reviewer / frontend-architect-reviewer` |

> design / test_design / delivery / test_execution RUC 无需代码或架构审查。

---

## 6. Runtime 字段（由 Lead 实例化后回填）

```yaml
ruc_id: "RU-xxx"
blueprint_key: "implementation"
agent_instance_id: "<由 bind_agent 回填>"
plan_id: "<由 submit_plan 回填>"
write_scope:
  - "<绝对路径>"
required_reviews:
  - code
  - architecture
```

---

## 7. RUC 生成规范

详见 `/Users/yuanyi/Projects/vibe-coding-runtime/assets/frozen/Templates/Responsibility Unit/Responsibility Unit Contract（RUC）生成规范.md`
