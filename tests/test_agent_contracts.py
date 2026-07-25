from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "runtime"))
import governance  # noqa: E402


class AgentContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.profiles = json.loads((ROOT / "config/agent_profiles.json").read_text(encoding="utf-8"))["profiles"]
        self.lead_agent = (ROOT / "agents/lead.md").read_text(encoding="utf-8")
        self.lead_playbook = (ROOT / "playbooks/lead.md").read_text(encoding="utf-8")

    def test_lead_has_no_professional_skill_contract(self) -> None:
        lead = self.profiles["lead"]
        self.assertEqual(lead["skills"], [])
        self.assertEqual(lead["conditional_skills"], {})
        self.assertIn("不绑定、不确认、不代用", self.lead_agent)
        self.assertIn("不审批 Execution Plan", self.lead_agent)
        self.assertNotIn("TaskCreate, TaskUpdate", self.lead_agent)

    def test_lead_runtime_materials_are_absolute_and_exist(self) -> None:
        materials = self.profiles["lead"]["required_runtime_materials"]
        self.assertEqual(len(materials), 3)
        for material in materials:
            path = Path(material["path"])
            self.assertTrue(path.is_absolute())
            self.assertTrue(path.is_file())
            self.assertIn(str(path), self.lead_agent)
        self.assertTrue(any("07 vibe-coding-runtime 运行契约" in item["path"] for item in materials))

    def test_lead_requires_minimal_context_and_owner_reuse(self) -> None:
        for required in ("绝对路径", "Context Card", "完成回执", "原 Owner"):
            self.assertIn(required, self.lead_agent)
        self.assertIn("不做递归全文扫描", self.lead_playbook)
        self.assertIn("测试任务只由 Tester 执行", self.lead_agent)
        self.assertIn("不要求 PM/Architect 对 RUC 列表作额外会签", self.lead_playbook)

    def test_lead_uses_the_scenario_runtime_wrapper_for_mechanical_governance(self) -> None:
        wrapper = ROOT / "scripts/vibe.py"
        self.assertTrue(wrapper.is_file())
        for required in ("preflight", "status", "gate", "prepare-member", "confirm-user", "iteration-advance", "project-complete"):
            self.assertIn(required, wrapper.read_text(encoding="utf-8"))
            self.assertIn(required, self.lead_agent)
        self.assertIn("runtime/governance.py", self.lead_agent)

    def test_instance_confirmation_and_liveness_handshake_are_declared_end_to_end(self) -> None:
        entry = (ROOT / "skills/vibe-coding/SKILL.md").read_text(encoding="utf-8")
        frozen = (ROOT / "assets/frozen/Specifications/07 vibe-coding-runtime 运行契约（Runtime Operating Contract）.md").read_text(encoding="utf-8")
        direct_entry = (Path.home() / ".claude/agents/vibe-coding-lead.md").read_text(encoding="utf-8")
        for material in (self.lead_agent, self.lead_playbook, entry, frozen, direct_entry):
            self.assertIn("handshake_id", material)
            self.assertIn("liveness_probe", material)
        self.assertIn("角色配置哈希", frozen)
        self.assertIn("用户实例确认", entry)
        for agent_path in (ROOT / "agents").glob("*.md"):
            if agent_path.name == "lead.md":
                continue
            self.assertIn("liveness_probe", agent_path.read_text(encoding="utf-8"), agent_path.name)

    def test_member_reuse_is_scoped_not_a_cross_iteration_lock(self) -> None:
        entry = (ROOT / "skills/vibe-coding/SKILL.md").read_text(encoding="utf-8")
        frozen = (ROOT / "assets/frozen/Specifications/07 vibe-coding-runtime 运行契约（Runtime Operating Contract）.md").read_text(encoding="utf-8")
        direct_entry = (Path.home() / ".claude/agents/vibe-coding-lead.md").read_text(encoding="utf-8")
        for material in (self.lead_agent, entry, frozen, direct_entry):
            self.assertIn("同一 RUC", material)
            self.assertIn("下一迭代", material)
            self.assertIn("归档", material)
        self.assertIn("同一迭代", self.lead_agent)
        self.assertIn("重新逐项确认", entry)

    def test_iteration_is_a_common_lifecycle_not_a_full_delivery_only_feature(self) -> None:
        entry = (ROOT / "skills/vibe-coding/SKILL.md").read_text(encoding="utf-8")
        frozen = (ROOT / "assets/frozen/Specifications/07 vibe-coding-runtime 运行契约（Runtime Operating Contract）.md").read_text(encoding="utf-8")
        direct_entry = (Path.home() / ".claude/agents/vibe-coding-lead.md").read_text(encoding="utf-8")
        for material in (entry, frozen, direct_entry):
            self.assertIn("模式只决定", material)
            self.assertIn("下一迭代", material)
        self.assertNotIn("`full_delivery` 的下一迭代", entry)

    def test_existing_agents_absorb_reliability_without_adding_a_new_v4_role(self) -> None:
        frozen = (ROOT / "assets/frozen/Specifications/07 vibe-coding-runtime 运行契约（Runtime Operating Contract）.md").read_text(encoding="utf-8")
        architect = (ROOT / "agents/architect.md").read_text(encoding="utf-8")
        tester = (ROOT / "agents/tester.md").read_text(encoding="utf-8")
        reviewer = (ROOT / "agents/code-reviewer.md").read_text(encoding="utf-8")
        writer = (ROOT / "agents/technical-writer.md").read_text(encoding="utf-8")
        for required in ("trace_id", "至少含一份必需材料", "同一失败签名只允许一次修正重试", "不可信数据"):
            self.assertIn(required, frozen)
        self.assertIn("可逆性与验证影响", architect)
        self.assertIn("禁止用固定等待时间", tester)
        self.assertIn("重试只用于识别偶发失败", tester)
        self.assertIn("可读性/命名等非功能性建议不得伪装成阻塞", reviewer)
        self.assertIn("不能伪造可运行性", writer)
        self.assertNotIn("multi-agent-systems-architect", self.profiles)

    def test_global_direct_start_lead_is_a_strict_v4_boot_adapter(self) -> None:
        entry = (Path.home() / ".claude/agents/vibe-coding-lead.md").read_text(encoding="utf-8")
        for required in ("启动适配器", "installPath", "TeamCreate", "shared-agent-create", "architecture-impact", "所有模式均须", "trace_id"):
            self.assertIn(required, entry)
        self.assertNotIn("批准计划", entry)
        self.assertNotIn("TaskCreate, TaskUpdate", entry)

    def test_shared_lifecycle_result_evidence_and_bug_fix_optional_architecture_are_declared(self) -> None:
        runtime_object = (ROOT / "assets/frozen/Specifications/02 Runtime对象规范（Runtime Object Specification）.md").read_text(encoding="utf-8")
        workflow = (ROOT / "assets/frozen/Specifications/03 Runtime 运行机制（Runtime Workflow）.md").read_text(encoding="utf-8")
        blueprint = json.loads((ROOT / "config/delivery_blueprints.json").read_text(encoding="utf-8"))["modes"]["bug_fix"]
        self.assertIn("Shared Reservation / Shared Agent", runtime_object)
        self.assertIn("RUC Result", runtime_object)
        self.assertIn("Shared Skill Contract", workflow)
        self.assertIn("Plan 文件漂移即失效", workflow)
        architecture = next(item for item in blueprint if item["key"] == "architecture-impact")
        fix = next(item for item in blueprint if item["key"] == "fix")
        self.assertTrue(architecture["optional"])
        self.assertEqual(fix["optional_after"], ["architecture-impact"])
        self.assertIn("所有模式：交付 RUC 完成", self.lead_playbook)

    def test_v4_entry_and_templates_keep_the_dispatch_confirmation_and_evidence_gates(self) -> None:
        entry = (ROOT / "skills/vibe-coding/SKILL.md").read_text(encoding="utf-8")
        frozen_contract = (ROOT / "assets/frozen/Specifications/07 vibe-coding-runtime 运行契约（Runtime Operating Contract）.md").read_text(encoding="utf-8")
        review_template = (ROOT / "assets/frozen/Templates/Lifecycle/Review Report.md").read_text(encoding="utf-8")
        test_template = (ROOT / "assets/frozen/Templates/Lifecycle/Test Report.md").read_text(encoding="utf-8")
        self.assertIn("RUC Planner 批准本批全部实现 RUC 后", entry)
        self.assertIn("用户确认该批次", entry)
        self.assertIn("向 backend/frontend 下发前", frozen_contract)
        self.assertIn("Reviewer 实例 ID / 角色", review_template)
        self.assertIn("| ID | 级别 | 位置 | 发现 | 证据 | 处理要求 |", review_template)
        self.assertIn("报告绝对路径", review_template)
        self.assertIn("Tester 实例 ID", test_template)
        self.assertIn("原 Formal Owner", test_template)

    def test_dependency_waiting_uses_task_level_gate_and_original_owner_wake_up(self) -> None:
        entry = (ROOT / "skills/vibe-coding/SKILL.md").read_text(encoding="utf-8")
        frozen_contract = (ROOT / "assets/frozen/Specifications/07 vibe-coding-runtime 运行契约（Runtime Operating Contract）.md").read_text(encoding="utf-8")
        backend = (ROOT / "agents/backend.md").read_text(encoding="utf-8")
        self.assertIn("依赖绑定到具体 Task", entry)
        self.assertIn("waiting_dependency", frozen_contract)
        self.assertIn("dependency_blocked", frozen_contract)
        self.assertIn("同一原 Owner", frozen_contract)
        self.assertIn("每次创建下一项 Task 前", backend)
        ruc_template = (ROOT / "assets/frozen/Templates/Responsibility Unit/Responsibility Unit Contract（RUC）模板.md").read_text(encoding="utf-8")
        plan_template = (ROOT / "assets/frozen/Runtime Internal Templates/Execution Plan.md").read_text(encoding="utf-8")
        self.assertIn("upstream_ruc_id", ruc_template)
        self.assertIn("waiting_dependency", plan_template)

    def test_frozen_v4_sources_have_one_team_task_and_context_contract(self) -> None:
        frozen = ROOT / "assets/frozen"
        documents = [
            frozen / "Specifications/01 Skill 架构规范（Skill Architecture Specification）.md",
            frozen / "Specifications/02 Runtime对象规范（Runtime Object Specification）.md",
            frozen / "Specifications/03 Runtime 运行机制（Runtime Workflow）.md",
            frozen / "Templates/Responsibility Unit/Responsibility Unit Contract（RUC）生成规范.md",
        ]
        combined = "\n".join(item.read_text(encoding="utf-8") for item in documents)
        for obsolete in ("Lead 审批 Execution Plan", "交付治理经理核验", "Iteration Planner\n"):
            self.assertNotIn(obsolete, combined)
        self.assertIn("不创建 `data`、旧 project-manager、迭代规划师、交付治理经理", combined)
        for required in ("TeamCreate", "TaskUpdate", "ruc-planner", "实际摘录"):
            self.assertIn(required, combined)
        hooks = json.loads((ROOT / "hooks/hooks.json").read_text(encoding="utf-8"))["hooks"]
        self.assertIn("TeamCreate", hooks["PreToolUse"][0]["matcher"])
        self.assertIn("TaskUpdate", hooks["PreToolUse"][0]["matcher"])

    def test_ruc_planner_declares_only_its_three_required_skills(self) -> None:
        planner = self.profiles["ruc-planner"]
        self.assertEqual(planner["skills"], ["ruc-decomposition", "planning-and-task-breakdown", "context-engineering"])
        self.assertEqual(planner["conditional_skills"], {})
        for item in planner["skill_policy"]["required"]:
            path = Path(item["path"])
            self.assertTrue(path.is_absolute())
            self.assertTrue(path.is_file())

    def test_ruc_planner_and_template_fix_v4_plan_governance(self) -> None:
        planner_agent = (ROOT / "agents/ruc-planner.md").read_text(encoding="utf-8")
        planner_playbook = (ROOT / "playbooks/ruc-planner.md").read_text(encoding="utf-8")
        template = (ROOT / "assets/frozen/Runtime Internal Templates/Execution Plan.md").read_text(encoding="utf-8")
        self.assertIn("不得创建或建议未配置的 `data` 角色", planner_agent)
        self.assertIn("Lead 或未登记的同名角色均无权代替批准", planner_agent)
        self.assertIn("只由 RUC Planner", template)
        self.assertIn("Lead 不得代替审批", template)
        self.assertIn("不创建该 Skill 默认的 `tasks/plan.md`", planner_playbook)
        self.assertIn("ruc-decomposition", planner_agent)
        skill = Path("/Users/yuanyi/.claude/skills/ruc-decomposition/SKILL.md").read_text(encoding="utf-8")
        for required in ("logical_key", "upstream_ruc_id", "不创建或修改 `.vibe-coding/state.json`", "固定输出模板"):
            self.assertIn(required, skill)

    def test_declared_skill_paths_are_absolute_resolvable_and_not_drifted(self) -> None:
        for role in ("product-manager", "architect", "tester", "ruc-planner"):
            profile = self.profiles[role]
            for item in profile["skill_policy"]["required"] + profile["skill_policy"]["conditional"]:
                path = Path(item["path"])
                self.assertTrue(path.is_absolute(), f"{role}/{item['name']} 必须为绝对路径")
                self.assertTrue(path.is_file(), f"{role}/{item['name']} 路径不存在")
                declared = profile.get("skill_paths", {}).get(item["name"])
                if declared:
                    self.assertEqual(governance.resolve_skill(ROOT, item["name"], declared), path.resolve())

    def test_design_triangle_keeps_v4_boundaries(self) -> None:
        pm = (ROOT / "agents/product-manager.md").read_text(encoding="utf-8")
        architect = (ROOT / "agents/architect.md").read_text(encoding="utf-8")
        tester = (ROOT / "agents/tester.md").read_text(encoding="utf-8")
        tester_playbook = (ROOT / "playbooks/tester.md").read_text(encoding="utf-8")
        self.assertEqual(self.profiles["product-manager"]["conditional_skills"], {})
        self.assertIn("不得调用包外 Skill", pm)
        self.assertIn("技术栈、接口实现、数据库、部署与 ADR 均归 Architect", pm)
        self.assertIn("产品应用架构、范围或用户流程", architect)
        self.assertIn("不得修改业务实现", tester)
        self.assertIn("不得新建、替换或指挥新的开发 Agent", tester)
        self.assertNotIn("创建对应 RUC 的 Formal Agent", tester_playbook)

    def test_continued_development_runs_test_design_in_parallel_and_limits_rucs(self) -> None:
        blueprint = json.loads((ROOT / "config/delivery_blueprints.json").read_text(encoding="utf-8"))
        self.assertEqual(blueprint["max_implementation_rucs_per_iteration"], 5)
        continued = blueprint["modes"]["continued_development"]
        test_design = next(item for item in continued if item["key"] == "iteration-test")
        implementation = next(item for item in continued if item["key"] == "implementation")
        self.assertEqual((test_design["role"], test_design["ruc_kind"], test_design["after"]), ("tester", "test_design", ["tech-impact"]))
        self.assertIn("iteration-test", implementation["after"])
        for material in (
            self.lead_agent,
            self.lead_playbook,
            (ROOT / "skills/vibe-coding/SKILL.md").read_text(encoding="utf-8"),
            (ROOT / "agents/tester.md").read_text(encoding="utf-8"),
            (ROOT / "playbooks/tester.md").read_text(encoding="utf-8"),
        ):
            self.assertIn("本迭代测试设计", material)
        self.assertIn("最多 5 个实现 RUC", (ROOT / "agents/ruc-planner.md").read_text(encoding="utf-8"))

    def test_formal_agents_have_a_decision_rule_for_subagent_delegation(self) -> None:
        for agent_name in ("backend.md", "frontend.md"):
            agent = (ROOT / "agents" / agent_name).read_text(encoding="utf-8")
            self.assertIn("本体执行/临时 SubAgent", agent)
            self.assertIn("父 Formal Agent", agent)
            self.assertIn("最小 Scope", agent)

    def test_every_profile_has_an_agent_and_declared_skills_exist(self) -> None:
        for role, profile in self.profiles.items():
            self.assertTrue((ROOT / "agents" / f"{role}.md").is_file(), f"缺少 {role} Agent 文件")
            for item in profile.get("skill_policy", {}).get("required", []) + profile.get("skill_policy", {}).get("conditional", []):
                self.assertTrue(Path(item["path"]).is_file(), f"{role}/{item['name']} Skill 路径不存在")

    def test_formal_and_reviewer_boundaries_are_hard_coded(self) -> None:
        backend = (ROOT / "agents/backend.md").read_text(encoding="utf-8")
        frontend = (ROOT / "agents/frontend.md").read_text(encoding="utf-8")
        reviewer = (ROOT / "agents/code-reviewer.md").read_text(encoding="utf-8")
        backend_reviewer = (ROOT / "agents/backend-architect-reviewer.md").read_text(encoding="utf-8")
        frontend_reviewer = (ROOT / "agents/frontend-architect-reviewer.md").read_text(encoding="utf-8")
        writer = (ROOT / "agents/technical-writer.md").read_text(encoding="utf-8")
        self.assertIn("临时 SubAgent", backend)
        self.assertIn("经 Runtime 预留", frontend)
        self.assertIn("tools: Read, Bash, Write, Edit", reviewer)
        self.assertIn("tools: Read, Bash, Write, Edit", backend_reviewer)
        self.assertIn("tools: Read, Bash, Write, Edit", frontend_reviewer)
        self.assertIn("绝不修改 `state.json`", writer)


if __name__ == "__main__":
    unittest.main()
