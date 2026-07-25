# 交付物清单与维护规范（Deliverable Specification）

> 本规范定义整个 Skill 中所有正式交付物的维护职责、输入输出关系及编写要求。

---

# 第一章 设计原则

所有交付物必须遵循：

1. 一份交付物只回答一个问题。
2. 同一事实只记录一次。
3. 必须引用，不复制。
4. 必须可追溯。
5. 必须支持 Agent 自动解析。

---

# 第二章 生命周期总览

项目级

Project Baseline
↓

Product Design
↓

Technical Architecture

↓

Iteration

↓

Iteration Product Design
↓

Iteration Technical Design
↓

Test Design

↓

RUC

↓

RUR

↓

Review Report

↓

Test Report

↓

Acceptance Record

↓

Iteration Summary

↓

Project Delivery Report

---

# 第三章 正式交付物清单

## 项目级

- Project Baseline
- Product Design
- Technical Architecture
- Project Delivery Report

---

## 迭代级

- Iteration Product Design
- Iteration Technical Design
- Test Design
- Iteration Summary

---

## RUC

- RUC
- RUR
- Review Report
- Test Report
- Acceptance Record

---

# 第四章 交付物说明模板

所有交付物统一采用以下说明格式。

---

## 作用

一句话说明：

该交付物解决什么问题。

---

## 生命周期

属于：

- Project
- Iteration
- RUC

---

## Owner

负责维护。

---

## Reviewer

负责专业审核。

---

## Validator

负责完整性核验。

---

## 上游输入

读取哪些交付物。

---

## 下游输出

提供给哪些对象。

---

## 编写要求

必须写：

哪些内容。

禁止写：

哪些内容。

---

## 完成标准

达到什么条件允许进入下一阶段。

---

## 存储位置

逻辑目录位置。

---

# 第五章 通用编写规范

所有交付物必须：

- 聚焦当前职责。
- 不复制其他交付物内容。
- 不跨职责描述。
- 标题固定。
- 结构固定。
- 内容最小化。

---

# 第六章 存储规范

## Document

格式：

Markdown

---

## Runtime Object

格式：

YAML

---

## Record

格式：

Markdown + YAML

---

## Artifact

保持原始文件格式。

例如：

- Java
- Vue
- SQL
- PPT
- PDF
- PNG
- DOCX

---

# 第七章 维护职责

Owner：

负责内容维护。

Reviewer：

负责专业审核。

Validator：

负责完整性及流程核验。

Approval：

负责最终接收决定。

---

# 第八章 Runtime约束

Runtime：

负责驱动流程。

不得维护正式内容。

---

Review：

只能提出整改意见。

不得直接修改交付物。

---

Test：

只能验证质量。

不得修改交付物。

---

Acceptance：

只能记录最终决定。

不得修改任何正式事实。

---

Artifact：

必须归属于唯一 RUC。

Task 不拥有正式交付物。

SubAgent 不产生正式交付物。

所有成果最终汇总到 RUR。

---

# 第九章 Work实施要求

Work 修改 Skill 时必须遵循：

1. 保留现有目录结构。
2. 按本规范映射模板。
3. 所有模板统一结构。
4. 严格区分 Runtime Object、Document、Record、Artifact。
5. 不新增职责重复交付物。
6. 所有 Agent、Task、守卫程序均遵循本规范。