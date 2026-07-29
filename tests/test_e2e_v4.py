from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "runtime"))
import governance  # noqa: E402


class V4EndToEndTests(unittest.TestCase):
    """隔离项目中的完整 direct_development 闭环，不依赖模型网络。"""

    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        governance.init(self.root, name="e2e", mode="full_delivery", goal="端到端验证")
        governance.register_team(self.root, "team-e2e", "session-lead")
        governance.prepare_blueprint(self.root)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def evidence(self, name: str) -> str:
        path = self.root / "evidence" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"# 当前 RUC 输入\n\n证据：{name}\n\n# 范围与验收\n\n端到端验证。\n", encoding="utf-8")
        return str(path)

    def bind_formal(self, ruc: dict, role: str, agent: str) -> None:
        version = governance.role_instantiation_version(self.root, ruc["id"], role)
        governance.confirm_role_instantiation(self.root, ruc["id"], role, f"CONF-{ruc['id']}-{role}", version)
        reservation = governance.reserve_role(self.root, ruc["id"], role, "session-lead")
        contract = governance.create_skill_contract(self.root, ruc["id"], reservation["id"], [])
        context_evidence = self.evidence(f"{ruc['id']}-context.md")
        card = governance.context_prepare(self.root, ruc["id"], [f"{context_evidence}#heading:当前 RUC 输入"], [])
        governance.record_agent_creation_receipt(self.root, reservation["id"], agent, reservation["cc_agent_type"], "session-lead", "team-e2e", "teammate_spawned")
        governance.bind_agent(self.root, reservation["id"], agent, reservation["cc_agent_type"], "session-lead")
        for skill in contract["skills"]:
            governance.skill_ack(self.root, contract["id"], agent, skill["name"], skill["path"], ["入口"])
        governance.context_ack(self.root, ruc["id"], agent, card["hash"])
        self.complete_handshake(ruc["id"], agent)

    def bind_shared(self, role: str, agent: str) -> None:
        version = governance.role_instantiation_version(self.root, None, role, shared=True)
        governance.confirm_role_instantiation(self.root, None, role, f"CONF-shared-{role}", version, shared=True)
        reservation = governance.reserve_shared_role(self.root, role, "session-lead")
        contract = governance.create_shared_skill_contract(self.root, reservation["id"], [])
        governance.record_agent_creation_receipt(self.root, reservation["id"], agent, reservation["cc_agent_type"], "session-lead", "team-e2e", "teammate_spawned", shared=True)
        governance.bind_shared_agent(self.root, reservation["id"], agent, reservation["cc_agent_type"], "session-lead")
        for skill in contract["skills"]:
            governance.shared_skill_ack(self.root, contract["id"], agent, skill["name"], skill["path"], ["入口"])

    def assign_shared(self, agent: str, ruc_id: str) -> None:
        context_evidence = self.evidence(f"{agent}-{ruc_id}.md")
        card = governance.shared_context_prepare(self.root, agent, ruc_id, [f"{context_evidence}#heading:当前 RUC 输入"], [])
        governance.shared_context_ack(self.root, agent, ruc_id, card["hash"])
        self.complete_handshake(ruc_id, agent)
        governance.notify_shared_agent(self.root, agent, ruc_id)

    def complete_handshake(self, ruc_id: str, agent_id: str) -> None:
        handshake_id = f"HS-{ruc_id}-{agent_id}"
        probe = governance.record_critical_message(self.root, f"MSG-{handshake_id}-probe", ruc_id, "lead", agent_id, "liveness_probe", handshake_id)
        governance.acknowledge_critical_message(self.root, probe["id"], agent_id)
        online = governance.record_critical_message(self.root, f"MSG-{handshake_id}-online", ruc_id, agent_id, "lead", "liveness_online", handshake_id)
        governance.acknowledge_critical_message(self.root, online["id"], "lead")
        assignment = governance.record_critical_message(self.root, f"MSG-{handshake_id}-assignment", ruc_id, "lead", agent_id, "assignment", handshake_id)
        governance.acknowledge_critical_message(self.root, assignment["id"], agent_id)

    def complete_result_ruc(self, key: str, role: str, agent: str, scope: str) -> dict:
        ruc = governance.create_blueprint_ruc(self.root, key, key, [scope])
        governance.transition_ruc(self.root, ruc["id"], "approved")
        self.bind_formal(ruc, role, agent)
        governance.transition_ruc(self.root, ruc["id"], "running")
        governance.submit_ruc_result(self.root, ruc["id"], agent, self.evidence(f"{ruc['id']}-result.md"))
        return governance.transition_ruc(self.root, ruc["id"], "done")

    def test_direct_development_from_team_to_user_confirmed_delivery(self) -> None:
        self.complete_result_ruc("iteration-product", "product-manager", "pm-e2e", "02_迭代设计/product.md")
        self.complete_result_ruc("iteration-architecture", "architect", "architect-e2e", "02_迭代设计/arch.md")
        implementation = governance.create_blueprint_ruc(self.root, "implementation", "实现闭环", ["src/e2e"], role="backend")
        governance.transition_ruc(self.root, implementation["id"], "approved")
        with governance.locked_state(self.root) as state:
            dispatch_version = governance.ruc_dispatch_version(state)
        governance.confirm_user(self.root, "ruc_dispatch", "CONF-E2E-DISPATCH", dispatch_version)

        self.bind_formal(implementation, "backend", "backend-e2e")
        self.bind_shared("ruc-planner", "planner-e2e")
        plan = governance.submit_plan(self.root, implementation["id"], "PLAN-E2E", ["TASK-E2E"], "backend-e2e", self.evidence("execution-plan.md"))
        self.assign_shared("planner-e2e", implementation["id"])
        governance.approve_plan(self.root, plan["id"], "planner-e2e")
        governance.transition_ruc(self.root, implementation["id"], "running")
        governance.register_cc_task(self.root, plan["id"], "TASK-E2E", "cc-task-e2e")
        governance.cc_task_event(self.root, "cc-task-e2e", "completed")
        governance.submit_rur(self.root, implementation["id"], "backend-e2e", self.evidence("implementation-rur.md"))

        self.bind_shared("code-reviewer", "reviewer-e2e")
        self.bind_shared("backend-architect-reviewer", "architecture-reviewer-e2e")
        self.assign_shared("reviewer-e2e", implementation["id"])
        governance.review_ruc(self.root, implementation["id"], "code", "reviewer-e2e", "approved", self.evidence("code-review.md"))
        self.assign_shared("architecture-reviewer-e2e", implementation["id"])
        governance.review_ruc(self.root, implementation["id"], "architecture", "architecture-reviewer-e2e", "approved", self.evidence("architecture-review.md"))
        governance.transition_ruc(self.root, implementation["id"], "test")

        test_ruc = governance.create_blueprint_ruc(self.root, "test", "集成验证", ["tests/e2e"])
        governance.transition_ruc(self.root, test_ruc["id"], "approved")
        self.bind_formal(test_ruc, "tester", "tester-e2e")
        governance.transition_ruc(self.root, test_ruc["id"], "running")
        governance.submit_test_result(self.root, test_ruc["id"], "tester-e2e", "passed", self.evidence("test-report.md"))
        governance.transition_ruc(self.root, test_ruc["id"], "done")

        delivery = governance.create_blueprint_ruc(self.root, "delivery", "交付总结", ["03_交付/summary.md"])
        governance.transition_ruc(self.root, delivery["id"], "approved")
        self.bind_formal(delivery, "technical-writer", "writer-e2e")
        governance.transition_ruc(self.root, delivery["id"], "running")
        governance.submit_ruc_result(self.root, delivery["id"], "writer-e2e", self.evidence("delivery-summary.md"))
        governance.transition_ruc(self.root, delivery["id"], "done")
        governance.confirm_user(self.root, "delivery", "CONF-E2E-DELIVERY", "delivery-e2e-v1")
        self.assertEqual(governance.complete_project(self.root)["status"], "completed")


if __name__ == "__main__":
    unittest.main()
