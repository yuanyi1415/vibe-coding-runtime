from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "runtime"
SCRIPT = ROOT / "scripts/vibe.py"
sys.path.insert(0, str(RUNTIME))
import governance  # noqa: E402


class VibeScenarioCliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        governance.init(self.root, name="cli", mode="direct_development", goal="场景化命令")
        governance.register_team(self.root, "team-cli", "session-cli")
        governance.prepare_blueprint(self.root)
        self.ruc = governance.create_blueprint_ruc(self.root, "scope-check", "范围核查", ["outputs/product"])
        governance.transition_ruc(self.root, self.ruc["id"], "approved")
        self.material = self.root / "inputs" / "brief.md"
        self.material.parent.mkdir(parents=True)
        self.material.write_text("# 当前范围\n\n仅验证场景化命令。\n", encoding="utf-8")

    def tearDown(self) -> None:
        self.temp.cleanup()

    def run_vibe(self, *args: str, expected: int = 0) -> dict:
        completed = subprocess.run(
            [sys.executable, str(SCRIPT), str(self.root), *args],
            check=False, capture_output=True, text=True,
        )
        self.assertEqual(completed.returncode, expected, completed.stderr)
        return json.loads(completed.stdout)

    def test_status_and_preflight_produce_compact_actionable_cards(self) -> None:
        status = self.run_vibe("status")
        self.assertTrue(status["ok"])
        self.assertEqual(status["团队"]["session_id"], "session-cli")
        self.assertEqual(status["RUC"][0]["id"], self.ruc["id"])
        preflight = self.run_vibe("preflight", "--material", str(self.material))
        self.assertTrue(preflight["ok"])
        self.assertTrue(preflight["材料"][0]["ok"])

    def test_gate_reports_missing_conditions_without_advancing_state(self) -> None:
        gate = self.run_vibe("gate", "--target", "implementation", expected=2)
        self.assertFalse(gate["ok"])
        self.assertIn("尚未形成 implementation RUC", gate["阻塞项"])
        state = json.loads((self.root / ".vibe-coding/state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["rucs"][self.ruc["id"]]["status"], "approved")

    def test_next_iteration_gate_is_available_to_continued_development(self) -> None:
        with governance.locked_state(self.root) as state:
            for phase in state["blueprint"]["rucs"].values():
                phase["status"] = "done"
        governance.confirm_user(self.root, "delivery", "CONF-DELIVERY", "delivery-v1")

        before_choice = self.run_vibe("gate", "--target", "next_iteration", expected=2)
        self.assertIn("缺少进入下一迭代的用户确认", before_choice["阻塞项"])
        self.assertNotIn("只有 full_delivery 可以推进下一迭代", before_choice["阻塞项"])

        governance.confirm_user(self.root, "next_iteration", "CONF-NEXT", "continue-v1")
        ready = self.run_vibe("gate", "--target", "next_iteration")
        self.assertTrue(ready["ok"])

    def test_confirm_and_advance_are_available_only_through_the_scenario_wrapper(self) -> None:
        with governance.locked_state(self.root) as state:
            for phase in state["blueprint"]["rucs"].values():
                phase["status"] = "done"

        delivery = self.run_vibe(
            "confirm-user", "--checkpoint", "delivery", "--confirmation-id", "CONF-DELIVERY", "--version", "delivery-v1",
        )
        self.assertEqual(delivery["action"], "user_confirmation_recorded")
        self.run_vibe(
            "confirm-user", "--checkpoint", "next_iteration", "--confirmation-id", "CONF-NEXT", "--version", "continue-v1",
        )
        advanced = self.run_vibe("iteration-advance")
        self.assertEqual(advanced["结果"]["current_iteration"], 1)
        self.assertEqual(advanced["结果"]["mode"], "direct_development")

    def test_prepare_member_requires_confirmation_then_returns_agent_bootstrap(self) -> None:
        requested = self.run_vibe(
            "prepare-member", "--ruc", self.ruc["id"], "--role", "product-manager",
            "--session", "session-cli", "--member-name", "pm-cli-1",
            "--required", f"{self.material}#heading:当前范围",
        )
        self.assertEqual(requested["action"], "requires_user_confirmation")
        prepared = self.run_vibe(
            "prepare-member", "--ruc", self.ruc["id"], "--role", "product-manager",
            "--session", "session-cli", "--member-name", "pm-cli-1",
            "--confirmation-id", "CONF-PM-CLI",
            "--required", f"{self.material}#heading:当前范围",
        )
        self.assertEqual(prepared["action"], "formal_member_prepared")
        bootstrap = prepared["Agent创建参数"]
        self.assertEqual(bootstrap["name"], "pm-cli-1")
        self.assertNotIn("team_name", bootstrap)
        self.assertIn("bootstrap_only: true", bootstrap["prompt"])
        self.assertTrue(Path(prepared["ContextCard"]["path"]).is_file())

    def test_prepare_member_auto_cleans_partial_state_on_retry(self) -> None:
        """reserve_role 成功 → context_prepare 未执行 → 下次重试时自动清理半残状态。"""
        # Phase 1：部分完成——confirm + reserve 成功，模拟 context_prepare 失败
        governance.confirm_role_instantiation(
            self.root, self.ruc["id"], "product-manager", "CONF-PM-RETRY",
            governance.role_instantiation_version(self.root, self.ruc["id"], "product-manager"),
        )
        half = governance.reserve_role(self.root, self.ruc["id"], "product-manager", "session-cli")

        # Phase 2：用相同 confirmation-id 重试 → 自动清理旧 reservation 后成功
        prepared = self.run_vibe(
            "prepare-member", "--ruc", self.ruc["id"], "--role", "product-manager",
            "--session", "session-cli", "--member-name", "pm-retry",
            "--confirmation-id", "CONF-PM-RETRY",
            "--required", f"{self.material}#heading:当前范围",
        )
        self.assertEqual(prepared["action"], "formal_member_prepared")
        # 旧 reservation 已被清理，新 reservation 的是干净的（无旧 contract 引用）
        self.assertEqual(prepared["Skill合同"]["id"].startswith("SC-"), True)
        self.assertTrue(Path(prepared["ContextCard"]["path"]).is_file())


if __name__ == "__main__":
    unittest.main()
