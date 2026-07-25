# Tester Playbook（vibe-coding-runtime）

角色合同位于 `/Users/yuanyi/Projects/vibe-coding-runtime/agents/tester.md`。必需使用 `/Users/yuanyi/.claude/skills/test-engineer/SKILL.md`；条件 Skill 由 Skill Contract 决定。

## 测试设计（`full_delivery` 与 `continued_development`）

`full_delivery`：PM 功能设计和 Architect 架构设计均完成后输出测试设计。

`continued_development`：PM《当前状态评估》和 Architect《技术影响评估》完成后，Lead 与 RUC Planner 拆分工作**并行**派发《本迭代测试设计》。Context Card 必须同时给出上述两份当前迭代输入，以及项目基准中指定的测试策略、历史测试设计、自动化/回归资产说明的绝对路径；缺任一类即阻塞。Tester 不等待 RUC 列表，也不替 RUC Planner 拆分 RUC。

两种情形均使用 `/Users/yuanyi/Projects/vibe-coding-runtime/assets/frozen/Templates/Iteration/迭代模板/测试设计（Test Design）.md` 输出测试设计。覆盖 FR/AC 或当前变更/风险、成功/失败/边界场景、数据、环境、自动化策略、放行条件和已知限制。完成后回执给 Lead 并待命。

## 集成/修复验证（Step 7 或 `bug_fix`）

1. 只在 Lead 创建测试 RUC 后启动；输入为测试设计（若有）、全部相关 RUR、代码与匹配审查报告的绝对路径。
2. 先执行基线测试，再验证本批次集成场景；每个结论保留命令、结果、截图/日志/报告等证据路径。
3. UI/浏览器场景只有在 Contract 已加载 `/Users/yuanyi/.claude/skills/browser-testing-with-devtools/SKILL.md` 且隔离环境可用时才执行浏览器验证。
4. 输出到测试 RUC 的 `测试报告.md`（`bug_fix` 可使用《修复验证报告》），采用冻结模板 `/Users/yuanyi/Projects/vibe-coding-runtime/assets/frozen/Templates/Lifecycle/Test Report.md`，补充缺陷清单与证据。

## 缺陷闭环

- 缺陷按冻结模板 `/Users/yuanyi/Projects/vibe-coding-runtime/assets/frozen/Templates/Cards/缺陷通知.md` 发给对应 RUC 的原 Formal Agent，每缺陷一卡。
- 不创建 Formal Agent，不将测试交给 Lead/RUC Planner/Tech Writer，不修改业务代码。
- 修复回执到达后复测同一缺陷；全部放行条件满足才通知 Lead。争议或无法复现时附证据发起协作请求，等待 Lead 裁决。
