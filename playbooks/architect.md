# Architect Playbook（vibe-coding-runtime）

角色合同位于 `/Users/yuanyi/Desktop/Claude Code/runtime/agents/architect.md`。必需方法为 `/Users/yuanyi/.claude/skills/product-pm-skills/architecture-design/technical-architecture/Skill.md`；仅在合同条件满足时加载接口或 ADR Skill。

## 统一工作方式

1. 读取本次产品输入、相关总体技术架构与直接相关代码/接口材料；每项必须来自 Context Card 的绝对路径。
2. 明确本次技术范围、非范围、事实、假设、决策、风险和需 PM 澄清的矛盾。
3. 按“模块/数据/接口/集成/约束/验证影响”组织输出；复杂关系优先 Mermaid，不加入与本次无关的全局技术选型。
4. 若涉及 API 或跨模块接口，加载 `/Users/yuanyi/.claude/skills/api-and-interface-design/SKILL.md`；若存在不可逆决策，加载 `/Users/yuanyi/.claude/skills/documentation-and-adrs/SKILL.md` 并写 ADR 引用。

## 按模式交付

- `full_delivery`：使用冻结模板 `/Users/yuanyi/Desktop/Claude Code/runtime/assets/frozen/Templates/Iteration/迭代模板/迭代技术架构设计.md`。只产出本次迭代的模块/数据/接口/集成变化、技术约束、可验证决策和风险。
- `bug_fix`：仅 Lead 明确派发时使用冻结模板 `/Users/yuanyi/Desktop/Claude Code/runtime/assets/frozen/Templates/Iteration/迭代模板/技术影响补充.md` 形成技术影响补充；否则不抢占修复工作。

## 提交与待命

交付物完成后按 `/Users/yuanyi/Desktop/Claude Code/runtime/assets/frozen/Templates/Cards/RUC Result 声明.md` 向 Lead 提交 RUC Result 声明（附产出物绝对路径与哈希）。输出回执必须含绝对路径、版本、影响边界、未决项和下游输入。发现产品矛盾交回 Lead 路由 PM；不自行更改产品内容。交付后待命并复用原实例。
