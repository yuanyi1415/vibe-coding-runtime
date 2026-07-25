#!/usr/bin/env python3
"""Fail closed only for an active vibe-coding-runtime project."""
from __future__ import annotations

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


def reject(message: str) -> int:
    """Emit the Claude Code PreToolUse denial protocol, not merely a failing exit code.

    Claude Code treats a structured `permissionDecision: deny` as authoritative.  A
    stderr message plus a non-zero exit is diagnostic-only for some hook runners and
    must never be relied on as a workflow gate.
    """
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
        },
        "systemMessage": f"Vibe V4 Guard: {message}",
    }, ensure_ascii=False))
    return 0


def within(root: Path, scopes: list[str], file_path: object) -> bool:
    if not isinstance(file_path, str): return False
    candidate = Path(file_path).expanduser(); resolved = candidate.resolve() if candidate.is_absolute() else (root / candidate).resolve()
    return any(resolved == (root / item).resolve() or (root / item).resolve() in resolved.parents for item in scopes)


def main() -> int:
    data = payload(); root = root_for(data)
    if root is None: return 0
    tool = str(data.get("tool_name") or ""); input_data = data.get("tool_input") if isinstance(data.get("tool_input"), dict) else {}
    state = json.loads((root / ".vibe-coding/state.json").read_text(encoding="utf-8"))
    caller_id = str(data.get("agent_id") or data.get("teammate_id") or "")
    caller = state.get("agents", {}).get(caller_id)
    rl = state.get("team", {}).get("lead_id"); lead_id = str(rl) if rl is not None else "lead"
    is_lead = governance.caller_is_registered_lead(state, caller_id)
    if tool == "TeamCreate":
        if governance.team_is_active(state): return reject("a Vibe TeamCreate receipt already exists for this project")
        if caller and caller.get("role") != "lead": return reject("only the Lead may create the Vibe Team")
        return 0
    if tool == "Agent" and caller and caller.get("role") in {"backend", "frontend"}:
        text = "\n".join(str(input_data.get(key) or "") for key in ("prompt", "description"))
        subagent_id, parent_id, ruc_id, task_id = mark(text, "subagent_id"), mark(text, "parent_agent_id"), mark(text, "ruc_id"), mark(text, "task_id")
        item = state.get("subagents", {}).get(subagent_id or "")
        if not all((subagent_id, parent_id, ruc_id, task_id)) or not item: return reject("Formal Agent SubAgent requires reservation markers")
        if item["status"] != "reserved" or item["parent_agent_id"] != caller_id or parent_id != caller_id or item["ruc_id"] != ruc_id or item["task_id"] != task_id:
            return reject("invalid Formal Agent SubAgent reservation")
        return 0
    if tool == "Agent":
        if not governance.team_is_active(state): return reject("Agent creation requires a registered TeamCreate receipt")
        text = "\n".join(str(input_data.get(key) or "") for key in ("prompt", "description"))
        # ── Non-V4 session: Agent call without bootstrap markers -> allow ──
        # Root sessions (no agent_id in state) that don't use V4 bootstrap
        # format are ordinary Agent calls, not V4 member creation.
        # V4 Lead still has caller=None but uses bootstrap_only:true markers.
        if not caller and mark(text, "bootstrap_only") != "true":
            return 0
        member_name = str(input_data.get("name") or "")
        if not member_name:
            return reject("Formal or shared Agent must have a unique member name")
        if mark(text, "bootstrap_only") != "true" or mark(text, "wait_for_lead_assignment") != "true":
            return reject("Formal or shared Agent creation is bootstrap-only; task work must be sent after teammate binding")
        forbidden_bootstrap_markers = ("goal", "write_scope", "context_card", "inputs", "outputs", "completion_receipt")
        if any(mark(text, key) for key in forbidden_bootstrap_markers):
            return reject("Formal or shared Agent creation may not carry a professional task payload")
        if mark(text, "shared_role") == "true":
            role, reservation_id = mark(text, "canonical_role"), mark(text, "shared_reservation_id")
            profile_hash, contract_hash = mark(text, "profile_hash"), mark(text, "skill_contract_hash")
            reservation = state.get("shared_reservations", {}).get(reservation_id or "")
            if not all((role, reservation_id, profile_hash, contract_hash)) or not reservation:
                return reject("shared Agent requires role, shared reservation and contract markers")
            if reservation["status"] != "reserved" or reservation["role"] != role or reservation["profile_hash"] != profile_hash or reservation["contract_hash"] != contract_hash:
                return reject("no matching active shared role reservation or shared contract drift")
            actual = str(input_data.get("subagent_type") or input_data.get("agent_type") or "")
            if actual and actual != reservation["cc_agent_type"]: return reject("wrong shared plugin agent type")
            return 0
        role, ruc_id, reservation_id = mark(text, "canonical_role"), mark(text, "ruc_id"), mark(text, "reservation_id")
        profile_hash, contract_hash = mark(text, "profile_hash"), mark(text, "skill_contract_hash")
        if not all((role, ruc_id, reservation_id, profile_hash, contract_hash)): return reject("Agent requires V4 role, RUC, reservation and contract markers")
        reservation = state["reservations"].get(reservation_id)
        if not reservation or reservation["status"] != "reserved" or reservation["ruc_id"] != ruc_id or reservation["role"] != role: return reject("no matching active role reservation")
        if reservation["profile_hash"] != profile_hash or reservation["contract_hash"] != contract_hash: return reject("profile or Skill Contract drift")
        actual = str(input_data.get("subagent_type") or input_data.get("agent_type") or "")
        if actual and actual != reservation["cc_agent_type"]: return reject("wrong plugin agent type")
    if tool == "SendMessage":
        text = str(input_data.get("message") or input_data.get("content") or "")
        ruc_id = mark(text, "ruc_id")
        recipient = str(input_data.get("recipient") or input_data.get("to") or "")
        kind = mark(text, "message_kind") or "coordination"
        handshake_id = mark(text, "handshake_id")
        if "critical_message: true" in text or "critical_ack: true" in text:
            if not ruc_id or ruc_id not in state["rucs"] or not recipient:
                return reject("critical message requires a known RUC and recipient")
            if "receipt_required: true" not in text:
                return reject("critical message requires an explicit receipt")
        receipt_for = mark(text, "receipt_for")
        if receipt_for and receipt_for not in state.get("messages", {}):
            return reject("receipt refers to an unknown critical message")
        if kind == "liveness_online":
            handshake = state.get("liveness_handshakes", {}).get(handshake_id or "")
            if not handshake or not ruc_id or handshake.get("ruc_id") != ruc_id or handshake.get("agent_instance_id") != caller_id or handshake.get("lead_id") != recipient:
                return reject("liveness online reply must match the registered handshake")
            if receipt_for != handshake.get("probe_message_id"):
                return reject("liveness online reply must receipt the original assignment message first")
        elif kind in governance.TASK_DISPATCH_KINDS and is_lead and recipient != lead_id:
            handshake = state.get("liveness_handshakes", {}).get(handshake_id or "")
            if handshake:
                if not ruc_id or handshake.get("ruc_id") != ruc_id or handshake.get("agent_instance_id") != recipient or handshake.get("lead_id") != lead_id or handshake.get("status") != "online":
                    return reject("re-assignment requires the existing Agent to confirm online first")
            elif not ruc_id or not governance.registered_member_for_ruc(state, recipient, ruc_id):
                return reject("first assignment requires a known RUC and a registered member")
    agent_id = caller_id
    agent = state.get("agents", {}).get(agent_id)
    subagent = next((item for item in state.get("subagents", {}).values() if item.get("agent_instance_id") == agent_id and item.get("status") == "running"), None)
    if subagent and tool in {"Agent", "TaskCreate"}: return reject("SubAgent may not create Agents or Tasks")
    if subagent and tool in {"Write", "Edit"}:
        if not within(root, subagent.get("write_scope", []), input_data.get("file_path")): return reject("SubAgent write is outside the delegated scope")
    if agent and tool in {"Write", "Edit"}:
        ruc = state["rucs"].get(agent["ruc_id"], {})
        if ruc.get("status") != "running":
            return reject("Formal Agent may only write within a running RUC — requires completed handshake + Skill ACK + Context ACK")
        if not within(root, ruc.get("write_scope", []), input_data.get("file_path")): return reject("write is outside the RUC scope")
    if tool in {"Write", "Edit"} and is_lead:
        file_path = input_data.get("file_path")
        if within(root, [".vibe-coding"], file_path):
            return reject("Lead may not write Runtime state, events or generated governance material directly")
    if agent and tool == "Bash":
        command = str(input_data.get("command") or "")
        ruc_bash = state["rucs"].get(agent["ruc_id"], {})
        if ruc_bash.get("status") != "running":
            return reject("Formal Agent may only execute Bash within a running RUC — requires completed handshake + Skill ACK + Context ACK")
        if re.search(r"(?:^|[\s;&|])(sudo|launchctl|systemctl|security|osascript|osacompile|nc|ncat|netcat|curl|wget|ssh|scp|rm|mkfs|fdisk|parted)\b|\bgit\s+(push|reset|clean)\b|\b(drop|truncate)\b", command, re.I): return reject("dangerous operation requires CC/user confirmation outside normal RUC authority")
    if tool == "Bash" and is_lead:
        command = str(input_data.get("command") or "")
        if re.search(r"(?:\.vibe-coding/(?:state\.json|events\.jsonl|\.governance-v4\.lock)|(?:runtime/)?governance\.py\b|governance\.(?:locked_state|atomic_json|bind_agent|bind_shared_agent|reserve_role|reserve_shared_role|transition_ruc|confirm_role_instantiation))", command, re.I):
            return reject("Lead may not read, reset or mutate Runtime state through Bash/Python; use the governed Runtime protocol")
    if tool == "TaskCreate":
        text = str(input_data.get("description") or "")
        ruc_id, plan_id, task_ref = mark(text, "ruc_id"), mark(text, "plan_id"), mark(text, "plan_task_ref")
        if not ruc_id or ruc_id not in state["rucs"]: return reject("TaskCreate requires a known RUC")
        ruc = state["rucs"][ruc_id]
        if ruc.get("ruc_kind") == "implementation":
            plan = state["plans"].get(plan_id or "")
            task_refs = (plan or {}).get("task_refs", (plan or {}).get("cc_task_ids", []))
            if not plan or plan.get("ruc_id") != ruc_id or plan.get("status") != "approved" or not task_ref or task_ref not in task_refs:
                return reject("implementation TaskCreate requires an approved Plan task reference")
            if not caller or caller.get("ruc_id") != ruc_id or caller_id != ruc.get("agent_instance_id"):
                return reject("only the original Formal Agent may create an implementation Task")
            if plan.get("task_states", {}).get(task_ref, "ready") != "ready":
                return reject("implementation TaskCreate is waiting for an unresolved upstream RUC dependency")
    if tool == "TaskUpdate":
        task_id = str(input_data.get("task_id") or input_data.get("id") or "")
        if task_id in state.get("execution", {}).get("cc_task_bindings", {}):
            return reject("Vibe Task status is Runtime-owned; wait for the TaskCompleted event")
    return 0


if __name__ == "__main__": raise SystemExit(main())
