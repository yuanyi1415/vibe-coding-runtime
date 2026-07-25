#!/usr/bin/env python3
"""Idempotent adapter from Claude Code events to V4 governance evidence."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "runtime"))
import governance


def payload() -> dict:
    try: return json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError: return {}


def root_for(data: dict) -> Path | None:
    for candidate in (data.get("cwd"), data.get("project_dir"), Path.cwd()):
        if not candidate: continue
        path = Path(str(candidate)).expanduser().resolve()
        for current in (path, *path.parents):
            try:
                state = json.loads((current / ".vibe-coding/state.json").read_text(encoding="utf-8"))
                if state.get("schema_version") == 4 and state.get("plugin_id") == governance.PLUGIN_ID: return current
            except (FileNotFoundError, json.JSONDecodeError): pass
    return None


def mark(text: str, key: str) -> str | None:
    found = re.search(rf"(?:^|\n)\s*{re.escape(key)}\s*[:：]\s*`?([^\s`]+)", text)
    return found.group(1) if found else None


def response_field(response: dict, *keys: str) -> str:
    for key in keys:
        value = response.get(key)
        if value:
            return str(value)
    team = response.get("team")
    if isinstance(team, dict):
        for key in keys:
            value = team.get(key)
            if value:
                return str(value)
    return ""


def canonical_sender(root: Path, data: dict) -> str:
    """Map the root execution plane to Runtime's logical Lead identity.

    Sessions are routing/audit data, never a role-authorization condition.
    """
    caller_id = str(data.get("agent_id") or data.get("teammate_id") or "")
    if caller_id:
        return caller_id
    state = json.loads(governance.state_path(root).read_text(encoding="utf-8"))
    if governance.caller_is_registered_lead(state, caller_id):
        return str(state.get("team", {}).get("lead_id") or "lead")
    return ""


def main() -> int:
    parser = argparse.ArgumentParser(); parser.add_argument("--event", required=True, choices=["session-start", "pre-compact", "post-tool", "subagent-start", "task-created", "task-completed"])
    event = parser.parse_args().event; data = payload(); root = root_for(data)
    if root is None: return 0
    input_data = data.get("tool_input") if isinstance(data.get("tool_input"), dict) else {}; response = data.get("tool_response") if isinstance(data.get("tool_response"), dict) else {}
    try:
        if event in {"session-start", "pre-compact"}:
            with governance.locked_state(root) as state:
                for ruc_id, ruc in state["rucs"].items():
                    if ruc["status"] not in {"archived", "accepted"}: governance.snapshot_locked(root, state, ruc_id, f"Claude Code {event}")
        elif event == "post-tool" and str(data.get("tool_name") or "") == "TeamCreate":
            team_id = response_field(response, "team_id", "id", "team_name") or str(input_data.get("team_name") or input_data.get("name") or "")
            session_id = str(data.get("session_id") or response_field(response, "session_id") or "")
            lead_id = str(data.get("agent_id") or data.get("teammate_id") or "lead")
            governance.register_team(root, team_id, session_id, lead_id)
        elif event == "post-tool" and str(data.get("tool_name") or "") == "Agent":
            text = "\n".join(str(input_data.get(key) or "") for key in ("prompt", "description")); reservation = mark(text, "reservation_id"); shared_reservation = mark(text, "shared_reservation_id"); subagent_id = mark(text, "subagent_id")
            agent_id = response_field(response, "teammate_id", "agent_id", "id")
            agent_type = str(input_data.get("subagent_type") or input_data.get("agent_type") or "")
            # Child sessions are independent from the Lead session.  Record the
            # Agent receipt's session for audit and future message routing.
            session_id = response_field(response, "session_id") or str(data.get("session_id") or "")
            receipt_team_name = response_field(response, "team_id", "team_name") or str(input_data.get("team_name") or "")
            receipt_status = response_field(response, "status")
            if shared_reservation:
                governance.record_agent_creation_receipt(root, shared_reservation, agent_id, agent_type, session_id, receipt_team_name, receipt_status, shared=True)
                governance.bind_shared_agent(root, shared_reservation, agent_id, agent_type, session_id)
            elif reservation:
                governance.record_agent_creation_receipt(root, reservation, agent_id, agent_type, session_id, receipt_team_name, receipt_status, shared=False)
                governance.bind_agent(root, reservation, agent_id, agent_type, session_id)
            elif subagent_id and agent_id: governance.bind_subagent(root, subagent_id, agent_id)
        elif event == "subagent-start":
            text = "\n".join(str(input_data.get(key) or "") for key in ("prompt", "description")); subagent_id = mark(text, "subagent_id")
            agent_id = str(data.get("agent_id") or data.get("teammate_id") or "")
            if subagent_id and agent_id: governance.bind_subagent(root, subagent_id, agent_id)
        elif event == "post-tool" and str(data.get("tool_name") or "") == "SendMessage":
            text = str(input_data.get("message") or input_data.get("content") or "")
            recipient = str(input_data.get("recipient") or input_data.get("to") or "")
            receipt_for = mark(text, "receipt_for")
            critical = "critical_message: true" in text or "critical_ack: true" in text
            sender = canonical_sender(root, data) if receipt_for or critical else ""
            if (receipt_for or critical) and not sender:
                raise ValueError("critical SendMessage has no registered Team member or primary Lead session identity")
            if receipt_for:
                governance.acknowledge_critical_message(root, receipt_for, sender)
            if critical:
                ruc_id = mark(text, "ruc_id"); message_id = str(data.get("tool_use_id") or data.get("event_id") or "")
                kind = mark(text, "message_kind") or "coordination"
                handshake_id = mark(text, "handshake_id")
                if not ruc_id or not message_id:
                    raise ValueError("critical message requires ruc_id and a tool event id")
                governance.record_critical_message(root, message_id, ruc_id, sender, recipient, kind, handshake_id)
        elif event in {"task-created", "task-completed"}:
            task_id = str(data.get("task_id") or input_data.get("task_id") or "")
            if event == "task-created":
                text = str(input_data.get("description") or "")
                plan_id, task_ref = mark(text, "plan_id"), mark(text, "plan_task_ref")
                if task_id and plan_id and task_ref:
                    governance.register_cc_task(root, plan_id, task_ref, task_id)
            elif task_id:
                governance.cc_task_event(root, task_id, "completed", data)
    except (ValueError, KeyError, FileNotFoundError, json.JSONDecodeError) as exc:
        print(f"Vibe V4 bridge rejected: {exc}", file=sys.stderr); return 2
    return 0


if __name__ == "__main__": raise SystemExit(main())
