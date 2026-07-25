from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "runtime"))
sys.path.insert(0, str(ROOT / "hooks"))
import governance  # noqa: E402
import bridge  # noqa: E402
import guard  # noqa: E402


class GovernanceV4Tests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        governance.init(self.root, name="demo", mode="direct_development", goal="验证 V4")
        governance.register_team(self.root, "team-demo", "session-lead")
        governance.prepare_blueprint(self.root)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def bind_and_ack(self, ruc_id: str, role: str, agent_id: str) -> tuple[dict, dict]:
        version = governance.role_instantiation_version(self.root, ruc_id, role)
        governance.confirm_role_instantiation(self.root, ruc_id, role, f"CONF-{ruc_id}-{role}", version)
        reservation = governance.reserve_role(self.root, ruc_id, role, "session-lead")
        contract = governance.create_skill_contract(self.root, ruc_id, reservation["id"], [])
        card = governance.context_prepare(self.root, ruc_id, [f"{self.evidence(f'context-{ruc_id}.md')}#heading:当前 RUC 输入"], [])
        governance.record_agent_creation_receipt(self.root, reservation["id"], agent_id, reservation["cc_agent_type"], "session-lead", "team-demo", "teammate_spawned")
        governance.bind_agent(self.root, reservation["id"], agent_id, reservation["cc_agent_type"], "session-lead")
        for item in contract["skills"]:
            governance.skill_ack(self.root, contract["id"], agent_id, item["name"], item["path"], ["入口"])
        governance.context_ack(self.root, ruc_id, agent_id, card["hash"])
        self.complete_handshake(ruc_id, agent_id)
        return reservation, contract

    def complete_handshake(self, ruc_id: str, agent_id: str) -> str:
        with governance.locked_state(self.root) as state:
            handshake_id = f"HS-{ruc_id}-{agent_id}-{len(state['messages']) + 1}"
        probe = governance.record_critical_message(self.root, f"MSG-{handshake_id}-probe", ruc_id, "lead", agent_id, "liveness_probe", handshake_id)
        governance.acknowledge_critical_message(self.root, probe["id"], agent_id)
        online = governance.record_critical_message(self.root, f"MSG-{handshake_id}-online", ruc_id, agent_id, "lead", "liveness_online", handshake_id)
        governance.acknowledge_critical_message(self.root, online["id"], "lead")
        assignment = governance.record_critical_message(self.root, f"MSG-{handshake_id}-assignment", ruc_id, "lead", agent_id, "assignment", handshake_id)
        governance.acknowledge_critical_message(self.root, assignment["id"], agent_id)
        return handshake_id

    def send_unacknowledged_assignment(self, ruc_id: str, agent_id: str, suffix: str, kind: str = "assignment") -> dict:
        handshake_id = f"HS-{ruc_id}-{agent_id}-{suffix}"
        probe = governance.record_critical_message(self.root, f"MSG-{handshake_id}-probe", ruc_id, "lead", agent_id, "liveness_probe", handshake_id)
        governance.acknowledge_critical_message(self.root, probe["id"], agent_id)
        online = governance.record_critical_message(self.root, f"MSG-{handshake_id}-online", ruc_id, agent_id, "lead", "liveness_online", handshake_id)
        governance.acknowledge_critical_message(self.root, online["id"], "lead")
        return governance.record_critical_message(self.root, f"MSG-{handshake_id}-{kind}", ruc_id, "lead", agent_id, kind, handshake_id)

    def evidence(self, name: str) -> str:
        path = self.root / "evidence" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"# 当前 RUC 输入\n\nevidence: {name}\n\n# 范围与验收\n\n验证范围：{name}\n", encoding="utf-8")
        return str(path)

    def assert_guard_denied(self, data: dict) -> None:
        old_stdin, old_stdout = sys.stdin, sys.stdout
        try:
            sys.stdin = io.StringIO(json.dumps(data))
            captured = io.StringIO(); sys.stdout = captured
            self.assertEqual(guard.main(), 0)
            response = json.loads(captured.getvalue())
        finally:
            sys.stdin, sys.stdout = old_stdin, old_stdout
        self.assertEqual(response["hookSpecificOutput"]["hookEventName"], "PreToolUse")
        self.assertEqual(response["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("Vibe V4 Guard", response["systemMessage"])

    def register_reviewers(self) -> None:
        for role, agent in (
            ("code-reviewer", "code-reviewer-a"),
            ("backend-architect-reviewer", "backend-architecture-reviewer-a"),
            ("frontend-architect-reviewer", "frontend-architecture-reviewer-a"),
        ):
            self.register_shared_agent(role, agent)

    def register_ruc_planner(self) -> None:
        self.register_shared_agent("ruc-planner", "ruc-planner-a")

    def register_shared_agent(self, role: str, agent_id: str) -> dict:
        version = governance.role_instantiation_version(self.root, None, role, shared=True)
        governance.confirm_role_instantiation(self.root, None, role, f"CONF-shared-{role}", version, shared=True)
        reservation = governance.reserve_shared_role(self.root, role, "session-lead")
        contract = governance.create_shared_skill_contract(self.root, reservation["id"], [])
        governance.record_agent_creation_receipt(self.root, reservation["id"], agent_id, reservation["cc_agent_type"], "session-lead", "team-demo", "teammate_spawned", shared=True)
        agent = governance.bind_shared_agent(self.root, reservation["id"], agent_id, reservation["cc_agent_type"], "session-lead")
        for item in contract["skills"]:
            governance.shared_skill_ack(self.root, contract["id"], agent_id, item["name"], item["path"], ["入口"])
        return agent

    def activate_shared_agent(self, agent_id: str, ruc_id: str) -> None:
        card = governance.shared_context_prepare(self.root, agent_id, ruc_id, [f"{self.evidence(f'shared-{agent_id}-{ruc_id}.md')}#heading:当前 RUC 输入"], [])
        governance.shared_context_ack(self.root, agent_id, ruc_id, card["hash"])
        self.complete_handshake(ruc_id, agent_id)
        governance.notify_shared_agent(self.root, agent_id, ruc_id)

    def approve_plan(self, plan_id: str, approver: str = "ruc-planner-a") -> dict:
        with governance.locked_state(self.root) as state:
            ruc_id = state["plans"][plan_id]["ruc_id"]
        self.activate_shared_agent(approver, ruc_id)
        return governance.approve_plan(self.root, plan_id, approver)

    def review(self, ruc_id: str, kind: str, reviewer: str, decision: str, evidence: str) -> dict:
        self.activate_shared_agent(reviewer, ruc_id)
        return governance.review_ruc(self.root, ruc_id, kind, reviewer, decision, evidence)

    def submit_plan(self, ruc_id: str, plan_id: str, task_ids: list[str], owner: str, dependencies: dict | None = None) -> dict:
        return governance.submit_plan(self.root, ruc_id, plan_id, task_ids, owner, self.evidence(f"{plan_id}.md"), dependencies)

    def complete_plan_and_submit_rur(self, ruc_id: str, task_id: str, agent_id: str) -> None:
        governance.cc_task_event(self.root, task_id, "completed")
        governance.submit_rur(self.root, ruc_id, agent_id, self.evidence(f"{ruc_id}-RUR.md"))

    def confirm_ruc_dispatch(self, confirmation_id: str = "CONF-DISPATCH") -> str:
        with governance.locked_state(self.root) as state:
            version = governance.ruc_dispatch_version(state)
        governance.confirm_user(self.root, "ruc_dispatch", confirmation_id, version)
        return version

    def complete_design_ruc(self, key: str, role: str, agent_id: str) -> dict:
        ruc = governance.create_blueprint_ruc(self.root, key, key, [f"02_迭代设计/{key}.md"])
        governance.transition_ruc(self.root, ruc["id"], "approved")
        self.bind_and_ack(ruc["id"], role, agent_id)
        governance.transition_ruc(self.root, ruc["id"], "running")
        governance.submit_ruc_result(self.root, ruc["id"], agent_id, self.evidence(f"{ruc['id']}-result.md"))
        return governance.transition_ruc(self.root, ruc["id"], "done")

    def prepare_implementation_ruc(self) -> dict:
        self.complete_design_ruc("scope-check", "product-manager", "pm-a")
        self.complete_design_ruc("tech-review", "architect", "architect-a")
        ruc = governance.create_blueprint_ruc(self.root, "implementation", "实现", ["src/module"], role="backend")
        return governance.transition_ruc(self.root, ruc["id"], "approved")

    def test_only_four_v4_modes_are_allowed(self) -> None:
        for mode in ("full_delivery", "direct_development", "continued_development", "bug_fix"):
            with tempfile.TemporaryDirectory() as directory:
                governance.init(Path(directory), name=mode, mode=mode, goal="模式验证")
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "unsupported"):
                governance.init(Path(directory), name="bad", mode="specialized_task", goal="bad")

    def test_runtime_trace_and_repeated_agent_failure_are_observable_and_fail_closed(self) -> None:
        ruc = governance.create_blueprint_ruc(self.root, "scope-check", "范围", ["02_迭代设计/scope-check.md"])
        governance.transition_ruc(self.root, ruc["id"], "approved")
        self.bind_and_ack(ruc["id"], "product-manager", "pm-a")
        governance.transition_ruc(self.root, ruc["id"], "running")
        first = governance.report_agent_failure(self.root, ruc["id"], "pm-a", "tool_failure", self.evidence("failure-1.md"), "missing-input-schema")
        second = governance.report_agent_failure(self.root, ruc["id"], "pm-a", "tool_failure", self.evidence("failure-2.md"), "missing-input-schema")
        self.assertEqual((first["action"], second["action"]), ("retry_original_agent_once", "block_and_escalate_to_user"))
        state = json.loads((self.root / ".vibe-coding/state.json").read_text(encoding="utf-8"))
        trace_id = state["project"]["trace_id"]
        self.assertTrue(trace_id.startswith("TRACE-"))
        self.assertEqual(state["agents"]["pm-a"]["status"], "needs_attention")
        events = [json.loads(line) for line in (self.root / ".vibe-coding/events.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertTrue(events and all(event["trace_id"] == trace_id for event in events))

    def test_shared_agent_must_be_a_real_reserved_bound_and_context_acknowledged_instance(self) -> None:
        ruc = governance.create_blueprint_ruc(self.root, "scope-check", "范围", ["02_迭代设计/scope-check.md"])
        version = governance.role_instantiation_version(self.root, None, "code-reviewer", shared=True)
        governance.confirm_role_instantiation(self.root, None, "code-reviewer", "CONF-shared-code-reviewer", version, shared=True)
        reservation = governance.reserve_shared_role(self.root, "code-reviewer", "session-reviewer")
        contract = governance.create_shared_skill_contract(self.root, reservation["id"], [])
        prompt = "\n".join((
            "shared_role: true", "canonical_role: code-reviewer",
            f"shared_reservation_id: {reservation['id']}", f"profile_hash: {reservation['profile_hash']}",
            f"skill_contract_hash: {contract['hash']}",
            "bootstrap_only: true", "wait_for_lead_assignment: true",
        ))
        old_stdin, old_argv = sys.stdin, sys.argv
        try:
            # Claude Code Agent does not expose team_name on every surface.  The
            # receipt records it for audit; reservation and agent type bind the role.
            agent_input = {"prompt": prompt, "subagent_type": reservation["cc_agent_type"], "name": "code-reviewer-a"}
            sys.stdin = io.StringIO(json.dumps({"cwd": str(self.root), "tool_name": "Agent", "tool_input": agent_input}))
            self.assertEqual(guard.main(), 0)
            sys.stdin = io.StringIO(json.dumps({"cwd": str(self.root), "tool_name": "Agent", "tool_input": agent_input, "tool_response": {"status": "teammate_spawned", "teammate_id": "code-reviewer-a", "team_name": "cc-internal-team-value"}, "session_id": "session-lead"}))
            sys.argv = ["bridge.py", "--event", "post-tool"]
            self.assertEqual(bridge.main(), 0)
        finally:
            sys.stdin, sys.argv = old_stdin, old_argv
        for item in contract["skills"]:
            governance.shared_skill_ack(self.root, contract["id"], "code-reviewer-a", item["name"], item["path"], ["入口"])
        with self.assertRaisesRegex(ValueError, "Context Card"):
            governance.notify_shared_agent(self.root, "code-reviewer-a", ruc["id"])
        card = governance.shared_context_prepare(self.root, "code-reviewer-a", ruc["id"], [f"{self.evidence('review-context.md')}#heading:当前 RUC 输入"], [])
        governance.shared_context_ack(self.root, "code-reviewer-a", ruc["id"], card["hash"])
        self.complete_handshake(ruc["id"], "code-reviewer-a")
        self.assertEqual(governance.notify_shared_agent(self.root, "code-reviewer-a", ruc["id"])["status"], "reviewing")

    def test_design_ruc_cannot_close_without_original_owner_result_evidence(self) -> None:
        ruc = governance.create_blueprint_ruc(self.root, "scope-check", "范围", ["02_迭代设计/scope-check.md"])
        governance.transition_ruc(self.root, ruc["id"], "approved")
        self.bind_and_ack(ruc["id"], "product-manager", "pm-a")
        governance.transition_ruc(self.root, ruc["id"], "running")
        with self.assertRaisesRegex(ValueError, "result evidence"):
            governance.transition_ruc(self.root, ruc["id"], "done")
        with self.assertRaisesRegex(ValueError, "original bound Owner"):
            governance.submit_ruc_result(self.root, ruc["id"], "other", self.evidence("scope-result.md"))
        result = governance.submit_ruc_result(self.root, ruc["id"], "pm-a", self.evidence("scope-result.md"))
        self.assertEqual(result["owner_agent_id"], "pm-a")
        self.assertEqual(governance.transition_ruc(self.root, ruc["id"], "done")["status"], "done")

    def test_execution_plan_requires_project_evidence_and_rejects_drift_before_approval(self) -> None:
        ruc = self.prepare_implementation_ruc()
        self.confirm_ruc_dispatch()
        self.bind_and_ack(ruc["id"], "backend", "backend-a")
        with self.assertRaisesRegex(ValueError, "absolute"):
            governance.submit_plan(self.root, ruc["id"], "PLAN-1", ["cc-1"], "backend-a", "relative-plan.md")
        evidence = self.evidence("PLAN-1.md")
        governance.submit_plan(self.root, ruc["id"], "PLAN-1", ["cc-1"], "backend-a", evidence)
        Path(evidence).write_text("# 已漂移\n", encoding="utf-8")
        self.register_ruc_planner()
        with self.assertRaisesRegex(ValueError, "evidence is missing or drifted"):
            self.approve_plan("PLAN-1")

    def test_bug_fix_optional_architecture_blocks_fix_only_when_it_is_instantiated(self) -> None:
        def complete_impact(root: Path) -> None:
            impact = governance.create_blueprint_ruc(root, "impact-analysis", "影响", ["docs/impact.md"])
            governance.transition_ruc(root, impact["id"], "approved")
            version = governance.role_instantiation_version(root, impact["id"], "product-manager")
            governance.confirm_role_instantiation(root, impact["id"], "product-manager", "CONF-impact-pm", version)
            reservation = governance.reserve_role(root, impact["id"], "product-manager", "session")
            contract = governance.create_skill_contract(root, impact["id"], reservation["id"], [])
            context_file = root / "evidence/context.md"; context_file.parent.mkdir(parents=True, exist_ok=True); context_file.write_text("# 输入\n影响范围\n", encoding="utf-8")
            card = governance.context_prepare(root, impact["id"], [f"{context_file}#heading:输入"], [])
            governance.record_agent_creation_receipt(root, reservation["id"], "pm-a", reservation["cc_agent_type"], "session", "team", "teammate_spawned")
            governance.bind_agent(root, reservation["id"], "pm-a", reservation["cc_agent_type"], "session")
            for skill in contract["skills"]:
                governance.skill_ack(root, contract["id"], "pm-a", skill["name"], skill["path"], ["入口"])
            governance.context_ack(root, impact["id"], "pm-a", card["hash"])
            handshake = "HS-impact-pm"
            probe = governance.record_critical_message(root, "MSG-impact-probe", impact["id"], "lead", "pm-a", "liveness_probe", handshake)
            governance.acknowledge_critical_message(root, probe["id"], "pm-a")
            online = governance.record_critical_message(root, "MSG-impact-online", impact["id"], "pm-a", "lead", "liveness_online", handshake)
            governance.acknowledge_critical_message(root, online["id"], "lead")
            assignment = governance.record_critical_message(root, "MSG-impact-assignment", impact["id"], "lead", "pm-a", "assignment", handshake)
            governance.acknowledge_critical_message(root, assignment["id"], "pm-a")
            governance.transition_ruc(root, impact["id"], "running")
            result = root / "evidence/impact.md"; result.write_text("# 影响分析\n", encoding="utf-8")
            governance.submit_ruc_result(root, impact["id"], "pm-a", str(result))
            governance.transition_ruc(root, impact["id"], "done")

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); governance.init(root, name="bug", mode="bug_fix", goal="修复"); governance.register_team(root, "team", "session"); governance.prepare_blueprint(root)
            complete_impact(root)
            self.assertEqual(governance.create_blueprint_ruc(root, "fix", "直接修复", ["src/fix"], role="backend")["blueprint_key"], "fix")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); governance.init(root, name="bug", mode="bug_fix", goal="修复"); governance.register_team(root, "team", "session"); governance.prepare_blueprint(root)
            complete_impact(root)
            architecture = governance.create_blueprint_ruc(root, "architecture-impact", "架构影响", ["docs/architecture-impact.md"])
            with self.assertRaisesRegex(ValueError, "predecessor"):
                governance.create_blueprint_ruc(root, "fix", "应等待", ["src/fix"], role="backend")
            self.assertEqual(architecture["role"], "architect")

    def test_teamcreate_receipt_is_required_and_bridge_registers_the_team(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            governance.init(root, name="team", mode="direct_development", goal="团队回执")
            with self.assertRaisesRegex(ValueError, "TeamCreate receipt"):
                governance.prepare_blueprint(root)
            old_stdin, old_argv = sys.stdin, sys.argv
            try:
                sys.stdin = io.StringIO(json.dumps({"cwd": str(root), "tool_name": "TeamCreate", "tool_input": {"team_name": "team-hook"}, "tool_response": {"team_id": "team-hook"}, "session_id": "session-hook"}))
                sys.argv = ["bridge.py", "--event", "post-tool"]
                self.assertEqual(bridge.main(), 0)
            finally:
                sys.stdin, sys.argv = old_stdin, old_argv
            self.assertEqual(governance.prepare_blueprint(root)["status"], "prepared")
            with self.assertRaisesRegex(ValueError, "different Vibe Team"):
                governance.register_team(root, "team-other", "session-other")

    def test_root_execution_plane_is_lead_without_session_matching(self) -> None:
        ruc = self.complete_design_ruc("scope-check", "product-manager", "pm-a")
        with governance.locked_state(self.root) as state:
            state["team"].update({"lead_id": "team-lead", "session_id": "4cfdc74c"})
        probe_message = "\n".join((
            f"ruc_id: {ruc['id']}", "message_kind: liveness_probe", "handshake_id: HS-root-pm",
            "critical_message: true", "receipt_required: true",
        ))
        root_probe = {
            "cwd": str(self.root), "session_id": "4cfdc74c", "tool_name": "SendMessage",
            "tool_input": {"recipient": "pm-a", "message": probe_message}, "tool_use_id": "MSG-root-probe",
        }
        old_stdin = sys.stdin
        try:
            sys.stdin = io.StringIO(json.dumps(root_probe))
            self.assertEqual(guard.main(), 0)
        finally:
            sys.stdin = old_stdin
        foreign_session_probe = {**root_probe, "session_id": "session-f34fca78", "tool_use_id": "MSG-root-probe-foreign", "tool_input": {"recipient": "pm-a", "message": probe_message.replace("HS-root-pm", "HS-root-pm-foreign")}}
        old_stdin = sys.stdin
        try:
            sys.stdin = io.StringIO(json.dumps(foreign_session_probe))
            self.assertEqual(guard.main(), 0)
        finally:
            sys.stdin = old_stdin
        self.assert_guard_denied({**foreign_session_probe, "agent_id": "pm-a", "tool_use_id": "MSG-member-cannot-probe"})

        old_stdin, old_argv = sys.stdin, sys.argv
        try:
            sys.stdin = io.StringIO(json.dumps(root_probe))
            sys.argv = ["bridge.py", "--event", "post-tool"]
            self.assertEqual(bridge.main(), 0)
        finally:
            sys.stdin, sys.argv = old_stdin, old_argv
        state = json.loads((self.root / ".vibe-coding/state.json").read_text(encoding="utf-8"))
        self.assertEqual((state["messages"]["MSG-root-probe"]["sender"], state["liveness_handshakes"]["HS-root-pm"]["lead_id"]), ("team-lead", "team-lead"))

        governance.acknowledge_critical_message(self.root, "MSG-root-probe", "pm-a")
        online = governance.record_critical_message(self.root, "MSG-root-online", ruc["id"], "pm-a", "team-lead", "liveness_online", "HS-root-pm")
        governance.acknowledge_critical_message(self.root, online["id"], "team-lead")
        assignment = {**root_probe, "tool_use_id": "MSG-root-assignment", "tool_input": {"recipient": "pm-a", "message": probe_message.replace("liveness_probe", "assignment")}}
        old_stdin = sys.stdin
        try:
            sys.stdin = io.StringIO(json.dumps(assignment))
            self.assertEqual(guard.main(), 0)
        finally:
            sys.stdin = old_stdin

    def test_independent_member_session_is_bound_as_audit_evidence(self) -> None:
        ruc = governance.create_blueprint_ruc(self.root, "scope-check", "范围", ["02_迭代设计/scope-check.md"])
        governance.transition_ruc(self.root, ruc["id"], "approved")
        version = governance.role_instantiation_version(self.root, ruc["id"], "product-manager")
        governance.confirm_role_instantiation(self.root, ruc["id"], "product-manager", "CONF-member-session", version)
        reservation = governance.reserve_role(self.root, ruc["id"], "product-manager", "session-lead")
        governance.create_skill_contract(self.root, ruc["id"], reservation["id"], [])
        governance.record_agent_creation_receipt(
            self.root, reservation["id"], "pm-child", reservation["cc_agent_type"],
            "session-f34fca78", "cc-internal-team-value", "teammate_spawned",
        )
        bound = governance.bind_agent(self.root, reservation["id"], "pm-child", reservation["cc_agent_type"], "session-f34fca78")
        self.assertEqual(bound["session_id"], "session-f34fca78")
        state = json.loads((self.root / ".vibe-coding/state.json").read_text(encoding="utf-8"))
        receipt = state["agent_creation_receipts"][f"formal:{reservation['id']}"]
        self.assertEqual((receipt["team_name"], receipt["session_id"]), ("cc-internal-team-value", "session-f34fca78"))

    def test_user_confirmation_binds_the_approved_ruc_batch_before_dispatch(self) -> None:
        ruc = self.prepare_implementation_ruc()
        with self.assertRaisesRegex(ValueError, "ruc_dispatch confirmation"):
            governance.reserve_role(self.root, ruc["id"], "backend", "session-backend")
        with governance.locked_state(self.root) as state:
            version = governance.ruc_dispatch_version(state)
        with self.assertRaisesRegex(ValueError, "does not match"):
            governance.confirm_user(self.root, "ruc_dispatch", "CONF-1", "wrong-version")
        confirmed = governance.confirm_user(self.root, "ruc_dispatch", "CONF-1", version)
        self.assertEqual((confirmed["checkpoint"], confirmed["version"]), ("ruc_dispatch", version))
        role_version = governance.role_instantiation_version(self.root, ruc["id"], "backend")
        governance.confirm_role_instantiation(self.root, ruc["id"], "backend", "CONF-ROLE-1", role_version)
        governance.reserve_role(self.root, ruc["id"], "backend", "session-backend")
        with self.assertRaisesRegex(ValueError, "confirmation-locked"):
            governance.create_blueprint_ruc(self.root, "implementation", "追加实现", ["src/other"], role="frontend")

    def test_blueprint_forbids_manual_role_and_stage_skipping(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            governance.init(root, name="full", mode="full_delivery", goal="验证蓝图")
            with self.assertRaisesRegex(ValueError, "manual RUC"):
                governance.create_ruc(root, "RU-X", "backend", "wrong", "wrong", ["src"], [])
            with self.assertRaisesRegex(ValueError, "TeamCreate receipt"):
                governance.prepare_blueprint(root)
            governance.register_team(root, "team-full", "session-full")
            blueprint = governance.prepare_blueprint(root)
            self.assertEqual(blueprint["rucs"]["iteration-product"]["role"], "product-manager")
            with self.assertRaisesRegex(ValueError, "predecessor"):
                governance.create_blueprint_ruc(root, "iteration-architecture", "架构", ["02_迭代设计"])

    def test_implementation_blueprint_allows_only_backend_or_frontend_owners(self) -> None:
        self.complete_design_ruc("scope-check", "product-manager", "pm-a")
        self.complete_design_ruc("tech-review", "architect", "architect-a")
        with self.assertRaisesRegex(ValueError, "Owner"):
            governance.create_blueprint_ruc(self.root, "implementation", "错误 Owner", ["src/data"], role="tester")
        backend = governance.create_blueprint_ruc(self.root, "implementation", "后端", ["src/api"], role="backend")
        frontend = governance.create_blueprint_ruc(self.root, "implementation", "前端", ["src/ui"], role="frontend")
        self.assertEqual((backend["role"], frontend["role"]), ("backend", "frontend"))
        governance.transition_ruc(self.root, backend["id"], "approved")
        governance.transition_ruc(self.root, frontend["id"], "approved")
        self.confirm_ruc_dispatch()
        with self.assertRaisesRegex(ValueError, "must match"):
            governance.reserve_role(self.root, backend["id"], "frontend", "wrong-session")

    def test_runtime_refuses_a_sixth_implementation_ruc_in_one_iteration(self) -> None:
        first = self.prepare_implementation_ruc()
        for number in range(2, 6):
            ruc = governance.create_blueprint_ruc(
                self.root, "implementation", f"实现 {number}", [f"src/module-{number}"],
                role="frontend" if number % 2 == 0 else "backend",
            )
            governance.transition_ruc(self.root, ruc["id"], "approved")
        self.assertEqual(first["role"], "backend")
        with self.assertRaisesRegex(ValueError, "at most 5 implementation RUCs"):
            governance.create_blueprint_ruc(self.root, "implementation", "第六项", ["src/module-6"], role="backend")

    def test_test_ruc_waits_for_every_implementation_ruc_to_be_review_ready(self) -> None:
        backend = self.prepare_implementation_ruc()
        frontend = governance.create_blueprint_ruc(self.root, "implementation", "前端", ["src/ui"], role="frontend")
        with self.assertRaisesRegex(ValueError, "not ready"):
            governance.create_blueprint_ruc(self.root, "test", "集成测试", ["tests/integration"])
        self.register_reviewers()
        self.register_ruc_planner()
        governance.transition_ruc(self.root, frontend["id"], "approved")
        self.confirm_ruc_dispatch()
        for ruc, role, agent in ((backend, "backend", "backend-a"), (frontend, "frontend", "frontend-a")):
            self.bind_and_ack(ruc["id"], role, agent)
            self.submit_plan(ruc["id"], f"PLAN-{agent}", [f"task-{agent}"], agent)
            self.approve_plan(f"PLAN-{agent}")
            governance.transition_ruc(self.root, ruc["id"], "running")
            self.complete_plan_and_submit_rur(ruc["id"], f"task-{agent}", agent)
            self.review(ruc["id"], "code", "code-reviewer-a", "approved", self.evidence(f"{agent}-code-review.md"))
            architecture_reviewer = "backend-architecture-reviewer-a" if role == "backend" else "frontend-architecture-reviewer-a"
            self.review(ruc["id"], "architecture", architecture_reviewer, "approved", self.evidence(f"{agent}-architecture-review.md"))
            governance.transition_ruc(self.root, ruc["id"], "test")
        test_ruc = governance.create_blueprint_ruc(self.root, "test", "集成测试", ["tests/integration"])
        governance.transition_ruc(self.root, test_ruc["id"], "approved")
        self.bind_and_ack(test_ruc["id"], "tester", "tester-a")
        governance.transition_ruc(self.root, test_ruc["id"], "running")
        with self.assertRaisesRegex(ValueError, "test report"):
            governance.transition_ruc(self.root, test_ruc["id"], "done")
        governance.submit_test_result(self.root, test_ruc["id"], "tester-a", "passed", self.evidence("test-report.md"))
        self.assertEqual(governance.transition_ruc(self.root, test_ruc["id"], "done")["status"], "done")

    def test_review_requires_the_matching_registered_reviewer_and_a_real_report(self) -> None:
        ruc = self.prepare_implementation_ruc()
        self.confirm_ruc_dispatch()
        self.bind_and_ack(ruc["id"], "backend", "backend-a")
        self.submit_plan(ruc["id"], "PLAN-1", ["cc-1"], "backend-a")
        self.register_ruc_planner()
        self.approve_plan("PLAN-1")
        governance.transition_ruc(self.root, ruc["id"], "running")
        self.complete_plan_and_submit_rur(ruc["id"], "cc-1", "backend-a")
        with self.assertRaisesRegex(ValueError, "registered code-reviewer"):
            governance.review_ruc(self.root, ruc["id"], "code", "unregistered", "approved", self.evidence("code.md"))
        self.register_reviewers()
        with self.assertRaisesRegex(ValueError, "absolute"):
            self.review(ruc["id"], "code", "code-reviewer-a", "approved", "reports/code.md")
        with self.assertRaisesRegex(ValueError, "backend-architect-reviewer"):
            self.review(ruc["id"], "architecture", "frontend-architecture-reviewer-a", "approved", self.evidence("wrong-architecture.md"))
        self.assertEqual(
            self.review(ruc["id"], "code", "code-reviewer-a", "approved", self.evidence("code-review.md"))["reviews"]["code"]["reviewer_role"],
            "code-reviewer",
        )

    def test_rur_and_failed_test_route_back_to_the_original_formal_owner(self) -> None:
        implementation = self.prepare_implementation_ruc()
        self.confirm_ruc_dispatch()
        self.bind_and_ack(implementation["id"], "backend", "backend-a")
        self.submit_plan(implementation["id"], "PLAN-1", ["cc-1"], "backend-a")
        self.register_ruc_planner()
        self.approve_plan("PLAN-1")
        governance.transition_ruc(self.root, implementation["id"], "running")
        with self.assertRaisesRegex(ValueError, "all approved Execution Plan tasks"):
            governance.submit_rur(self.root, implementation["id"], "backend-a", self.evidence("too-early-rur.md"))
        self.complete_plan_and_submit_rur(implementation["id"], "cc-1", "backend-a")
        self.register_reviewers()
        self.review(implementation["id"], "code", "code-reviewer-a", "approved", self.evidence("code-review-1.md"))
        self.review(implementation["id"], "architecture", "backend-architecture-reviewer-a", "approved", self.evidence("architecture-review-1.md"))
        governance.transition_ruc(self.root, implementation["id"], "test")
        test_ruc = governance.create_blueprint_ruc(self.root, "test", "测试", ["tests/integration"])
        governance.transition_ruc(self.root, test_ruc["id"], "approved")
        self.bind_and_ack(test_ruc["id"], "tester", "tester-a")
        governance.transition_ruc(self.root, test_ruc["id"], "running")
        governance.submit_test_result(self.root, test_ruc["id"], "tester-a", "failed", self.evidence("failed-test.md"), [{"id": "DEF-1", "owner_ruc_id": implementation["id"]}])
        state = json.loads((self.root / ".vibe-coding/state.json").read_text(encoding="utf-8"))
        self.assertEqual((state["defects"]["DEF-1"]["owner_agent_id"], state["rucs"][implementation["id"]]["status"]), ("backend-a", "running"))
        self.complete_plan_and_submit_rur(implementation["id"], "cc-1", "backend-a")
        self.review(implementation["id"], "code", "code-reviewer-a", "approved", self.evidence("code-review-2.md"))
        self.review(implementation["id"], "architecture", "backend-architecture-reviewer-a", "approved", self.evidence("architecture-review-2.md"))
        governance.transition_ruc(self.root, implementation["id"], "test")
        governance.submit_test_result(self.root, test_ruc["id"], "tester-a", "passed", self.evidence("passed-test.md"))
        self.assertEqual(json.loads((self.root / ".vibe-coding/state.json").read_text())["rucs"][implementation["id"]]["status"], "done")

    def test_guard_requires_approved_plan_for_implementation_task_creation(self) -> None:
        ruc = self.prepare_implementation_ruc()
        self.confirm_ruc_dispatch()
        self.bind_and_ack(ruc["id"], "backend", "backend-a")
        self.submit_plan(ruc["id"], "PLAN-1", ["TASK-REF-1"], "backend-a")
        self.register_ruc_planner()
        self.approve_plan("PLAN-1")
        base = {"cwd": str(self.root), "agent_id": "backend-a", "tool_name": "TaskCreate", "tool_input": {"description": f"ruc_id: {ruc['id']}\nplan_id: PLAN-1\nplan_task_ref: TASK-REF-1"}}
        old_stdin = sys.stdin
        try:
            sys.stdin = io.StringIO(json.dumps(base))
            self.assertEqual(guard.main(), 0)
        finally:
            sys.stdin = old_stdin
        base["tool_input"]["description"] = f"ruc_id: {ruc['id']}"
        self.assert_guard_denied(base)

    def test_dependency_blocks_only_waiting_task_then_upstream_rur_emits_a_wake_up_impact(self) -> None:
        backend = self.prepare_implementation_ruc()
        frontend = governance.create_blueprint_ruc(
            self.root, "implementation", "前端依赖后端接口", ["src/ui"], role="frontend",
            dependencies=[{"upstream_ruc_id": backend["id"], "ready_when": "rur_submitted", "required_artifact": "后端 RUR 与接口契约"}],
        )
        governance.transition_ruc(self.root, frontend["id"], "approved")
        self.confirm_ruc_dispatch()
        self.bind_and_ack(backend["id"], "backend", "backend-a")
        self.bind_and_ack(frontend["id"], "frontend", "frontend-a")
        self.submit_plan(backend["id"], "PLAN-BACKEND", ["BACKEND-TASK"], "backend-a")
        self.submit_plan(frontend["id"], "PLAN-FRONTEND", ["UI-READY", "UI-WAITS"], "frontend-a", {"UI-READY": [], "UI-WAITS": [{"upstream_ruc_id": backend["id"]}]})
        self.register_ruc_planner()
        self.approve_plan("PLAN-BACKEND")
        self.approve_plan("PLAN-FRONTEND")
        governance.transition_ruc(self.root, backend["id"], "running")
        governance.transition_ruc(self.root, frontend["id"], "running")
        blocked = governance.check_plan_dependencies(self.root, "PLAN-FRONTEND", "frontend-a")
        self.assertEqual((blocked["task_states"]["UI-READY"], blocked["task_states"]["UI-WAITS"], blocked["execution_status"]), ("ready", "waiting_dependency", "active"))
        guard_payload = {"cwd": str(self.root), "agent_id": "frontend-a", "tool_name": "TaskCreate", "tool_input": {"description": f"ruc_id: {frontend['id']}\nplan_id: PLAN-FRONTEND\nplan_task_ref: UI-WAITS"}}
        self.assert_guard_denied(guard_payload)
        governance.cc_task_event(self.root, "UI-READY", "completed")
        all_waiting = governance.check_plan_dependencies(self.root, "PLAN-FRONTEND", "frontend-a")
        self.assertEqual(all_waiting["execution_status"], "dependency_blocked")
        self.complete_plan_and_submit_rur(backend["id"], "BACKEND-TASK", "backend-a")
        impacts = governance.list_dependency_impacts(self.root)
        self.assertEqual((len(impacts), impacts[0]["ruc_id"], impacts[0]["owner_agent_id"], impacts[0]["ready_task_refs"]), (1, frontend["id"], "frontend-a", ["UI-WAITS"]))
        wake = self.send_unacknowledged_assignment(frontend["id"], "frontend-a", "wake", "dependency_resolved")
        impact = governance.acknowledge_dependency_impact(self.root, impacts[0]["id"], wake["id"])
        self.assertEqual((impact["status"], impact["message_id"]), ("notified", wake["id"]))
        ready = governance.check_plan_dependencies(self.root, "PLAN-FRONTEND", "frontend-a")
        self.assertEqual((ready["task_states"]["UI-WAITS"], ready["execution_status"]), ("ready", "active"))

    def test_critical_message_requires_delivery_then_the_addressed_receipt(self) -> None:
        ruc = governance.create_blueprint_ruc(self.root, "scope-check", "范围", ["02_迭代设计/scope-check.md"])
        governance.transition_ruc(self.root, ruc["id"], "approved")
        self.bind_and_ack(ruc["id"], "product-manager", "pm-a")
        message = self.send_unacknowledged_assignment(ruc["id"], "pm-a", "critical")
        self.assertEqual(message["status"], "sent")
        with self.assertRaisesRegex(ValueError, "addressed recipient"):
            governance.acknowledge_critical_message(self.root, message["id"], "lead")
        received = governance.acknowledge_critical_message(self.root, message["id"], "pm-a")
        self.assertEqual(received["status"], "received")
        with self.assertRaisesRegex(ValueError, "sent critical message"):
            governance.acknowledge_critical_message(self.root, message["id"], "pm-a")

    def test_health_check_reports_unreceived_messages_and_stale_members_without_replacement(self) -> None:
        ruc = governance.create_blueprint_ruc(self.root, "scope-check", "范围", ["02_迭代设计/scope-check.md"])
        governance.transition_ruc(self.root, ruc["id"], "approved")
        self.bind_and_ack(ruc["id"], "product-manager", "pm-a")
        message = self.send_unacknowledged_assignment(ruc["id"], "pm-a", "health")
        with governance.locked_state(self.root) as state:
            state["agents"]["pm-a"]["last_event_at"] = (datetime.now(timezone.utc) - timedelta(seconds=1000)).isoformat()
        health = governance.monitor_health(self.root, 900)
        self.assertEqual((health["unreceived_messages"][0]["id"], health["stale_members"][0]["agent_instance_id"]), (message["id"], "pm-a"))
        state = json.loads((self.root / ".vibe-coding/state.json").read_text(encoding="utf-8"))
        self.assertEqual((state["agents"]["pm-a"]["status"], len(state["agents"])), ("needs_attention", 1))

    def test_design_ruc_needs_contract_but_not_execution_plan(self) -> None:
        ruc = governance.create_blueprint_ruc(self.root, "scope-check", "范围", ["02_迭代设计/scope-check.md"])
        governance.transition_ruc(self.root, ruc["id"], "approved")
        with self.assertRaisesRegex(ValueError, "Skill Contract"):
            governance.transition_ruc(self.root, ruc["id"], "running")
        self.bind_and_ack(ruc["id"], "product-manager", "pm-a")
        self.assertEqual(governance.transition_ruc(self.root, ruc["id"], "running")["status"], "running")
        with self.assertRaisesRegex(ValueError, "only required for implementation"):
            governance.submit_plan(self.root, ruc["id"], "PLAN-NOT-ALLOWED", [], "pm-a", self.evidence("PLAN-NOT-ALLOWED.md"))

    def test_running_requires_an_acknowledged_minimal_context_card(self) -> None:
        ruc = governance.create_blueprint_ruc(self.root, "scope-check", "范围", ["02_迭代设计/scope-check.md"])
        governance.transition_ruc(self.root, ruc["id"], "approved")
        version = governance.role_instantiation_version(self.root, ruc["id"], "product-manager")
        governance.confirm_role_instantiation(self.root, ruc["id"], "product-manager", "CONF-running-pm", version)
        reservation = governance.reserve_role(self.root, ruc["id"], "product-manager", "session-lead")
        contract = governance.create_skill_contract(self.root, ruc["id"], reservation["id"], [])
        governance.record_agent_creation_receipt(self.root, reservation["id"], "pm-a", reservation["cc_agent_type"], "session-lead", "team-demo", "teammate_spawned")
        governance.bind_agent(self.root, reservation["id"], "pm-a", reservation["cc_agent_type"], "session-lead")
        for item in contract["skills"]:
            governance.skill_ack(self.root, contract["id"], "pm-a", item["name"], item["path"], ["入口"])
        with self.assertRaisesRegex(ValueError, "Context Card acknowledgement"):
            governance.transition_ruc(self.root, ruc["id"], "running")
        with self.assertRaisesRegex(ValueError, "at least one required material"):
            governance.context_prepare(self.root, ruc["id"], [], [])
        with self.assertRaisesRegex(ValueError, "absolute"):
            governance.context_prepare(self.root, ruc["id"], ["relative.md#范围"], [])
        card = governance.context_prepare(self.root, ruc["id"], [f"{self.evidence('pm-context.md')}#heading:范围与验收"], [])
        governance.context_ack(self.root, ruc["id"], "pm-a", card["hash"])
        with self.assertRaisesRegex(ValueError, "three-way handshake"):
            governance.transition_ruc(self.root, ruc["id"], "running")
        self.complete_handshake(ruc["id"], "pm-a")
        self.assertEqual(governance.transition_ruc(self.root, ruc["id"], "running")["status"], "running")

    def test_new_instance_requires_user_confirmation_and_cannot_replace_original_owner(self) -> None:
        ruc = governance.create_blueprint_ruc(self.root, "scope-check", "范围", ["02_迭代设计/scope-check.md"])
        governance.transition_ruc(self.root, ruc["id"], "approved")
        with self.assertRaisesRegex(ValueError, "explicit user role instantiation confirmation"):
            governance.reserve_role(self.root, ruc["id"], "product-manager", "session-pm")
        version = governance.role_instantiation_version(self.root, ruc["id"], "product-manager")
        governance.confirm_role_instantiation(self.root, ruc["id"], "product-manager", "CONF-instance-pm", version)
        reservation = governance.reserve_role(self.root, ruc["id"], "product-manager", "session-lead")
        contract = governance.create_skill_contract(self.root, ruc["id"], reservation["id"], [])
        governance.record_agent_creation_receipt(self.root, reservation["id"], "pm-original", reservation["cc_agent_type"], "session-lead", "team-demo", "teammate_spawned")
        governance.bind_agent(self.root, reservation["id"], "pm-original", reservation["cc_agent_type"], "session-lead")
        with self.assertRaisesRegex(ValueError, "original Formal Agent"):
            governance.reserve_role(self.root, ruc["id"], "product-manager", "session-replacement")
        self.assertEqual(contract["ruc_id"], ruc["id"])

    def test_context_card_contains_real_excerpt_and_rejects_source_drift(self) -> None:
        ruc = governance.create_blueprint_ruc(self.root, "scope-check", "范围", ["02_迭代设计/scope-check.md"])
        governance.transition_ruc(self.root, ruc["id"], "approved")
        material = self.root / "materials" / "scope.md"
        material.parent.mkdir(parents=True)
        material.write_text("# 无关背景\n\n不进入上下文。\n\n# 当前范围\n\n只实现登录。\n", encoding="utf-8")
        card = governance.context_prepare(self.root, ruc["id"], [f"{material}#heading:当前范围"], [])
        rendered = Path(card["path"]).read_text(encoding="utf-8")
        self.assertIn("只实现登录", rendered)
        self.assertNotIn("不进入上下文", rendered)
        version = governance.role_instantiation_version(self.root, ruc["id"], "product-manager")
        governance.confirm_role_instantiation(self.root, ruc["id"], "product-manager", "CONF-context-pm", version)
        reservation = governance.reserve_role(self.root, ruc["id"], "product-manager", "session-lead")
        contract = governance.create_skill_contract(self.root, ruc["id"], reservation["id"], [])
        governance.record_agent_creation_receipt(self.root, reservation["id"], "pm-a", reservation["cc_agent_type"], "session-lead", "team-demo", "teammate_spawned")
        governance.bind_agent(self.root, reservation["id"], "pm-a", reservation["cc_agent_type"], "session-lead")
        for item in contract["skills"]:
            governance.skill_ack(self.root, contract["id"], "pm-a", item["name"], item["path"], ["入口"])
        material.write_text("# 当前范围\n\n范围已变化。\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "material drifted"):
            governance.context_ack(self.root, ruc["id"], "pm-a", card["hash"])

    def test_implementation_requires_ruc_planner_approved_plan(self) -> None:
        ruc = self.prepare_implementation_ruc()
        self.confirm_ruc_dispatch()
        self.bind_and_ack(ruc["id"], "backend", "backend-a")
        with self.assertRaisesRegex(ValueError, "approved Execution Plan"):
            governance.transition_ruc(self.root, ruc["id"], "running")
        with self.assertRaisesRegex(ValueError, "original bound Formal Agent"):
            governance.submit_plan(self.root, ruc["id"], "PLAN-WRONG", ["cc-wrong"], "lead", self.evidence("PLAN-WRONG.md"))
        self.submit_plan(ruc["id"], "PLAN-1", ["cc-1"], "backend-a")
        with self.assertRaisesRegex(ValueError, "registered ruc-planner"):
            governance.approve_plan(self.root, "PLAN-1", "lead")
        self.register_ruc_planner()
        self.approve_plan("PLAN-1")
        self.assertEqual(governance.transition_ruc(self.root, ruc["id"], "running")["status"], "running")

    def test_cc_task_is_observed_not_owned(self) -> None:
        ruc = self.prepare_implementation_ruc()
        self.confirm_ruc_dispatch()
        self.bind_and_ack(ruc["id"], "backend", "backend-a")
        self.submit_plan(ruc["id"], "PLAN-1", ["cc-1"], "backend-a")
        self.register_ruc_planner()
        self.approve_plan("PLAN-1")
        governance.transition_ruc(self.root, ruc["id"], "running")
        observed = governance.cc_task_event(self.root, "cc-1", "completed")
        self.assertEqual(observed["last_status"], "completed")
        state = json.loads((self.root / ".vibe-coding/state.json").read_text())
        self.assertEqual(state["rucs"][ruc["id"]]["status"], "running")
        governance.submit_rur(self.root, ruc["id"], "backend-a", self.evidence("RUR.md"))
        self.assertEqual(json.loads((self.root / ".vibe-coding/state.json").read_text())["rucs"][ruc["id"]]["status"], "review")
        self.assertTrue(any((self.root / ".vibe-coding/context/snapshots").glob("CS-*.json")))
        self.assertTrue(governance.cc_task_event(self.root, "other", "completed")["ignored"])

    def test_guard_rejects_direct_taskupdate_for_a_runtime_bound_vibe_task(self) -> None:
        ruc = self.prepare_implementation_ruc()
        self.confirm_ruc_dispatch()
        self.bind_and_ack(ruc["id"], "backend", "backend-a")
        self.submit_plan(ruc["id"], "PLAN-1", ["cc-1"], "backend-a")
        self.register_ruc_planner()
        self.approve_plan("PLAN-1")
        payload = {"cwd": str(self.root), "agent_id": "backend-a", "tool_name": "TaskUpdate", "tool_input": {"task_id": "cc-1", "status": "completed"}}
        self.assert_guard_denied(payload)

    def test_only_bound_formal_agent_can_delegate_scoped_subagent(self) -> None:
        ruc = self.prepare_implementation_ruc()
        self.confirm_ruc_dispatch()
        self.bind_and_ack(ruc["id"], "backend", "backend-a")
        self.submit_plan(ruc["id"], "PLAN-1", ["cc-1"], "backend-a")
        self.register_ruc_planner()
        self.approve_plan("PLAN-1")
        governance.transition_ruc(self.root, ruc["id"], "running")
        with self.assertRaisesRegex(ValueError, "scope"):
            governance.reserve_subagent(self.root, ruc["id"], "backend-a", "cc-1", ["other"])
        with self.assertRaisesRegex(ValueError, "Formal Agent"):
            governance.reserve_subagent(self.root, ruc["id"], "not-bound", "cc-1", ["src/module/worker"])
        subagent = governance.reserve_subagent(self.root, ruc["id"], "backend-a", "cc-1", ["src/module/worker"])
        governance.bind_subagent(self.root, subagent["id"], "subagent-a")
        completed = governance.complete_subagent(self.root, subagent["id"], "subagent-a", "evidence/subagent-a.md")
        self.assertEqual(completed["status"], "completed")

    def test_guard_is_inert_outside_vibe(self) -> None:
        self.assertEqual(guard.main.__module__, "guard")
        self.assertIsNone(guard.root_for({"cwd": str(Path(tempfile.gettempdir()))}))

    def test_guard_rejects_wrong_plugin_agent(self) -> None:
        ruc = governance.create_blueprint_ruc(self.root, "scope-check", "范围", ["02_迭代设计/scope-check.md"])
        governance.transition_ruc(self.root, ruc["id"], "approved")
        reservation, contract = self.bind_and_ack(ruc["id"], "product-manager", "pm-a")
        state = json.loads((self.root / ".vibe-coding/state.json").read_text())
        state["reservations"][reservation["id"]]["status"] = "reserved"
        state["agents"].pop("pm-a")
        state["rucs"][ruc["id"]]["agent_instance_id"] = None
        (self.root / ".vibe-coding/state.json").write_text(json.dumps(state), encoding="utf-8")
        body = f"canonical_role: product-manager\nruc_id: {ruc['id']}\nreservation_id: {reservation['id']}\nprofile_hash: {reservation['profile_hash']}\nskill_contract_hash: {contract['hash']}\nbootstrap_only: true\nwait_for_lead_assignment: true"
        self.assertEqual(guard.root_for({"cwd": str(self.root)}), self.root.resolve())
        data = {"cwd": str(self.root), "tool_name": "Agent", "tool_input": {"prompt": body, "subagent_type": "vibe-coding-runtime:backend", "team_name": "team-demo", "name": "pm-a"}}
        self.assert_guard_denied(data)

    def test_guard_ignores_agent_team_name_for_role_authorization(self) -> None:
        ruc = governance.create_blueprint_ruc(self.root, "scope-check", "范围", ["02_迭代设计/scope-check.md"])
        governance.transition_ruc(self.root, ruc["id"], "approved")
        version = governance.role_instantiation_version(self.root, ruc["id"], "product-manager")
        governance.confirm_role_instantiation(self.root, ruc["id"], "product-manager", "CONF-team-pm", version)
        reservation = governance.reserve_role(self.root, ruc["id"], "product-manager", "session-lead")
        contract = governance.create_skill_contract(self.root, ruc["id"], reservation["id"], [])
        prompt = "\n".join((
            "canonical_role: product-manager", f"ruc_id: {ruc['id']}", f"reservation_id: {reservation['id']}",
            f"profile_hash: {reservation['profile_hash']}", f"skill_contract_hash: {contract['hash']}",
            "bootstrap_only: true", "wait_for_lead_assignment: true",
        ))
        old_stdin, old_stdout = sys.stdin, sys.stdout
        try:
            captured = io.StringIO()
            sys.stdout = captured
            sys.stdin = io.StringIO(json.dumps({
            "cwd": str(self.root), "tool_name": "Agent",
            "tool_input": {"prompt": prompt, "subagent_type": reservation["cc_agent_type"], "name": "pm-a", "team_name": "other-team"},
            }))
            self.assertEqual(guard.main(), 0)
            self.assertEqual(captured.getvalue(), "")
        finally:
            sys.stdin, sys.stdout = old_stdin, old_stdout

    def test_formal_agent_cannot_bind_without_a_real_team_receipt(self) -> None:
        ruc = governance.create_blueprint_ruc(self.root, "scope-check", "范围", ["02_迭代设计/scope-check.md"])
        governance.transition_ruc(self.root, ruc["id"], "approved")
        version = governance.role_instantiation_version(self.root, ruc["id"], "product-manager")
        governance.confirm_role_instantiation(self.root, ruc["id"], "product-manager", "CONF-receipt-pm", version)
        reservation = governance.reserve_role(self.root, ruc["id"], "product-manager", "session-pm")
        governance.create_skill_contract(self.root, ruc["id"], reservation["id"], [])
        with self.assertRaisesRegex(ValueError, "real Agent Teams receipt"):
            governance.bind_agent(self.root, reservation["id"], "pm-a", reservation["cc_agent_type"], "session-lead")

    def test_bridge_refuses_one_shot_or_wrong_team_agent_before_binding(self) -> None:
        ruc = governance.create_blueprint_ruc(self.root, "scope-check", "范围", ["02_迭代设计/scope-check.md"])
        governance.transition_ruc(self.root, ruc["id"], "approved")
        version = governance.role_instantiation_version(self.root, ruc["id"], "product-manager")
        governance.confirm_role_instantiation(self.root, ruc["id"], "product-manager", "CONF-bridge-pm", version)
        reservation = governance.reserve_role(self.root, ruc["id"], "product-manager", "session-pm")
        contract = governance.create_skill_contract(self.root, ruc["id"], reservation["id"], [])
        prompt = "\n".join((
            "canonical_role: product-manager", f"ruc_id: {ruc['id']}", f"reservation_id: {reservation['id']}",
            f"profile_hash: {reservation['profile_hash']}", f"skill_contract_hash: {contract['hash']}",
            "bootstrap_only: true", "wait_for_lead_assignment: true",
        ))
        payload = {
            "cwd": str(self.root), "tool_name": "Agent", "session_id": "session-lead",
            "tool_input": {"prompt": prompt, "subagent_type": reservation["cc_agent_type"], "team_name": "team-demo", "name": "pm-a"},
            "tool_response": {"agent_id": "one-shot-agent"},
        }
        old_stdin, old_argv = sys.stdin, sys.argv
        try:
            sys.stdin = io.StringIO(json.dumps(payload)); sys.argv = ["bridge.py", "--event", "post-tool"]
            self.assertEqual(bridge.main(), 2)
        finally:
            sys.stdin, sys.argv = old_stdin, old_argv
        state = json.loads((self.root / ".vibe-coding/state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["reservations"][reservation["id"]]["status"], "reserved")
        self.assertFalse(state["agents"])

    def test_guard_denies_lead_runtime_state_mutation_through_bash(self) -> None:
        payload = {
            "cwd": str(self.root), "agent_id": "lead", "tool_name": "Bash",
            "tool_input": {"command": "python3 -c 'import governance; governance.locked_state(\".\")'"},
        }
        self.assert_guard_denied(payload)

    def test_guard_denies_lead_raw_governance_cli_but_allows_the_scenario_wrapper(self) -> None:
        raw = {
            "cwd": str(self.root), "agent_id": "lead", "tool_name": "Bash",
            "tool_input": {"command": "python3 /plugin/runtime/governance.py /project validate"},
        }
        self.assert_guard_denied(raw)
        safe = {
            "cwd": str(self.root), "agent_id": "lead", "tool_name": "Bash",
            "tool_input": {"command": "python3 /plugin/scripts/vibe.py /project status"},
        }
        old_stdin, old_stdout = sys.stdin, sys.stdout
        try:
            captured = io.StringIO(); sys.stdout = captured; sys.stdin = io.StringIO(json.dumps(safe))
            self.assertEqual(guard.main(), 0)
            self.assertEqual(captured.getvalue(), "")
        finally:
            sys.stdin, sys.stdout = old_stdin, old_stdout

    def test_migrate_v3_archives_supported_legacy_state(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / ".vibe-coding/state.json"
            path.parent.mkdir()
            path.write_text(json.dumps({"schema_version": 3, "project": {"name": "old", "mode": "full_delivery", "goal": "迁移"}}), encoding="utf-8")
            state = governance.migrate(root)
            self.assertEqual(state["schema_version"], 4)
            self.assertTrue((root / ".vibe-coding/state.v3.json").is_file())

    def test_existing_v4_state_is_normalized_and_every_mode_resets_the_next_iteration(self) -> None:
        state_path = self.root / ".vibe-coding/state.json"
        legacy_v4 = json.loads(state_path.read_text(encoding="utf-8"))
        for key in ("rurs", "defects", "messages", "user_confirmations"):
            legacy_v4.pop(key, None)
        legacy_v4["project"]["iteration_enabled"] = False
        state_path.write_text(json.dumps(legacy_v4), encoding="utf-8")
        with governance.locked_state(self.root) as normalized:
            self.assertTrue(all(key in normalized for key in ("rurs", "defects", "messages", "user_confirmations")))
            self.assertTrue(normalized["project"]["iteration_enabled"])
        for mode in ("full_delivery", "direct_development", "continued_development", "bug_fix"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                governance.init(root, name="iteration", mode=mode, goal="迭代重启")
                governance.register_team(root, "team-iteration", "session-iteration")
                governance.prepare_blueprint(root)
                with governance.locked_state(root) as state:
                    for item in state["blueprint"]["rucs"].values():
                        item["status"] = "done"
                governance.confirm_user(root, "delivery", "CONF-DELIVERY", "delivery-v1")
                governance.confirm_user(root, "next_iteration", "CONF-NEXT", "continue-v1")
                result = governance.advance_iteration(root)
                self.assertEqual((result["current_iteration"], result["mode"]), (1, mode))
                state = json.loads((root / ".vibe-coding/state.json").read_text(encoding="utf-8"))
                self.assertTrue(state["project"]["iteration_enabled"])
                self.assertEqual((state["blueprint"]["status"], state["user_confirmations"]), ("unprepared", {}))

    def test_next_iteration_archives_members_and_allows_fresh_same_roles(self) -> None:
        """No replacement is allowed in scope, but a completed iteration must not lock the next one."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            governance.init(root, name="iteration-members", mode="full_delivery", goal="成员生命周期")
            governance.register_team(root, "team-iteration", "session-iteration")
            governance.prepare_blueprint(root)

            # A Formal Owner is unique only within this iteration's RUC.
            product_ruc = governance.create_blueprint_ruc(root, "iteration-product", "第一轮产品核查", ["/project/product"])
            formal_version = governance.role_instantiation_version(root, product_ruc["id"], "product-manager")
            governance.confirm_role_instantiation(root, product_ruc["id"], "product-manager", "CONF-PM-0", formal_version)
            formal_reservation = governance.reserve_role(root, product_ruc["id"], "product-manager", "session-iteration")
            governance.record_agent_creation_receipt(root, formal_reservation["id"], "pm-iteration-0", formal_reservation["cc_agent_type"], "session-iteration", "team-iteration", "teammate_spawned")
            governance.bind_agent(root, formal_reservation["id"], "pm-iteration-0", formal_reservation["cc_agent_type"], "session-iteration")

            # A Shared member is unique only within the current iteration.
            shared_version = governance.role_instantiation_version(root, None, "ruc-planner", shared=True)
            governance.confirm_role_instantiation(root, None, "ruc-planner", "CONF-PLANNER-0", shared_version, shared=True)
            shared_reservation = governance.reserve_shared_role(root, "ruc-planner", "session-iteration")
            governance.record_agent_creation_receipt(root, shared_reservation["id"], "planner-iteration-0", shared_reservation["cc_agent_type"], "session-iteration", "team-iteration", "teammate_spawned", shared=True)
            governance.bind_shared_agent(root, shared_reservation["id"], "planner-iteration-0", shared_reservation["cc_agent_type"], "session-iteration")

            with governance.locked_state(root) as state:
                for phase in state["blueprint"]["rucs"].values():
                    phase["status"] = "done"
            governance.confirm_user(root, "delivery", "CONF-DELIVERY", "delivery-v1")
            governance.confirm_user(root, "next_iteration", "CONF-NEXT", "continue-v1")
            result = governance.advance_iteration(root)
            self.assertEqual(result["archived_members"], {"formal": 1, "shared": 1})

            state = json.loads((root / ".vibe-coding/state.json").read_text(encoding="utf-8"))
            self.assertFalse(state["agents"])
            self.assertFalse(state["shared_agents"])
            self.assertIn("0:pm-iteration-0", state["archived_agents"])
            self.assertIn("0:planner-iteration-0", state["archived_shared_agents"])

            governance.prepare_blueprint(root)
            new_shared_version = governance.role_instantiation_version(root, None, "ruc-planner", shared=True)
            self.assertNotEqual(shared_version, new_shared_version)
            governance.confirm_role_instantiation(root, None, "ruc-planner", "CONF-PLANNER-1", new_shared_version, shared=True)
            new_shared_reservation = governance.reserve_shared_role(root, "ruc-planner", "session-iteration")
            self.assertEqual(new_shared_reservation["iteration"], 1)

            new_product_ruc = governance.create_blueprint_ruc(root, "iteration-product", "第二轮产品核查", ["/project/product"])
            new_formal_version = governance.role_instantiation_version(root, new_product_ruc["id"], "product-manager")
            governance.confirm_role_instantiation(root, new_product_ruc["id"], "product-manager", "CONF-PM-1", new_formal_version)
            new_formal_reservation = governance.reserve_role(root, new_product_ruc["id"], "product-manager", "session-iteration")
            self.assertEqual(new_formal_reservation["iteration"], 1)

    def test_next_iteration_requires_delivery_and_prevents_project_closure(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            governance.init(root, name="continued", mode="continued_development", goal="继续迭代")
            governance.register_team(root, "team-continued", "session-continued")
            governance.prepare_blueprint(root)
            with governance.locked_state(root) as state:
                for item in state["blueprint"]["rucs"].values():
                    item["status"] = "done"

            with self.assertRaisesRegex(ValueError, "delivery confirmation first"):
                governance.confirm_user(root, "next_iteration", "CONF-NEXT", "continue-v1")

            governance.confirm_user(root, "delivery", "CONF-DELIVERY", "delivery-v1")
            governance.confirm_user(root, "next_iteration", "CONF-NEXT", "continue-v1")
            with self.assertRaisesRegex(ValueError, "advance it instead"):
                governance.complete_project(root)

    def test_new_iteration_dispatch_excludes_previous_iteration_implementation_rucs(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            governance.init(root, name="dispatch-scope", mode="direct_development", goal="跨轮次批次隔离")
            governance.register_team(root, "team-dispatch", "session-dispatch")
            governance.prepare_blueprint(root)
            with governance.locked_state(root) as state:
                state["blueprint"]["rucs"]["scope-check"]["status"] = "done"
                state["blueprint"]["rucs"]["tech-review"]["status"] = "done"
            old_rucs = [
                governance.create_blueprint_ruc(root, "implementation", f"第一轮实现 {index}", [f"/project/old-{index}"], role="backend")
                for index in range(5)
            ]
            for ruc in old_rucs:
                governance.transition_ruc(root, ruc["id"], "approved")
            with governance.locked_state(root) as state:
                for phase in state["blueprint"]["rucs"].values():
                    phase["status"] = "done"
            governance.confirm_user(root, "delivery", "CONF-DELIVERY-0", "delivery-v1")
            governance.confirm_user(root, "next_iteration", "CONF-NEXT-0", "continue-v1")
            governance.advance_iteration(root)

            governance.prepare_blueprint(root)
            with governance.locked_state(root) as state:
                state["blueprint"]["rucs"]["scope-check"]["status"] = "done"
                state["blueprint"]["rucs"]["tech-review"]["status"] = "done"
            new_ruc = governance.create_blueprint_ruc(root, "implementation", "第二轮实现", ["/project/new"], role="backend")
            self.assertEqual(new_ruc["iteration"], 1)
            governance.transition_ruc(root, new_ruc["id"], "approved")
            with governance.locked_state(root) as state:
                version = governance.ruc_dispatch_version(state)
            confirmation = governance.confirm_user(root, "ruc_dispatch", "CONF-DISPATCH-1", version)
            self.assertEqual(confirmation["ruc_ids"], [new_ruc["id"]])


if __name__ == "__main__":
    unittest.main()
