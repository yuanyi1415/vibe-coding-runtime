#!/usr/bin/env python3
"""vibe-coding-runtime governance state. Claude Code owns Team, Task and mailbox execution."""
from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import fcntl
import hashlib
import json
import os
import re
import tempfile
import uuid
from pathlib import Path
from typing import Any, Iterator

PLUGIN_ID = "vibe-coding-runtime"
SCHEMA_VERSION = 4
STATE_RELATIVE = Path(".vibe-coding/state.json")
EVENTS_RELATIVE = Path(".vibe-coding/events.jsonl")
SHARED_ROLES = {"ruc-planner", "code-reviewer", "backend-architect-reviewer", "frontend-architect-reviewer"}
TASK_DISPATCH_KINDS = {"assignment", "review", "test", "delivery", "defect", "blocker", "dependency_resolved", "wake_up"}
RUC_TRANSITIONS = {
    "draft": {"approved"}, "approved": {"running"},
    "running": {"review"}, "review": {"running", "test"},
    "test": {"running", "done"}, "done": set(),
}

FINAL_DELIVERY_TRANSITIONS = {
    "draft": {"approved"}, "approved": {"running"},
    "running": {"done"}, "done": set(),
}


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def digest(value: Any) -> str:
    raw = value if isinstance(value, bytes) else json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def plugin_root() -> Path:
    return Path(__file__).resolve().parents[1]


def load_config(name: str) -> dict[str, Any]:
    return json.loads((plugin_root() / "config" / name).read_text(encoding="utf-8"))


def state_path(root: Path) -> Path:
    return root.resolve() / STATE_RELATIVE


def atomic_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
        temp = Path(handle.name)
    os.replace(temp, path)


def atomic_text(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        handle.write(value)
        temp = Path(handle.name)
    os.replace(temp, path)


@contextlib.contextmanager
def locked_state(root: Path) -> Iterator[dict[str, Any]]:
    path = state_path(root)
    lock = path.parent / ".governance-v4.lock"
    lock.parent.mkdir(parents=True, exist_ok=True)
    with lock.open("a+", encoding="utf-8") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            state = json.loads(path.read_text(encoding="utf-8"))
            if state.get("schema_version") != SCHEMA_VERSION or state.get("plugin_id") != PLUGIN_ID:
                raise ValueError("not a vibe-coding-runtime governance project")
            normalize_state(state)
            yield state
            atomic_json(path, state)
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def append_event(root: Path, state: dict[str, Any], event: str, payload: dict[str, Any]) -> None:
    state["event_sequence"] += 1
    entry = {"sequence": state["event_sequence"], "at": now(), "trace_id": state["project"]["trace_id"], "event": event, "payload": payload}
    path = root.resolve() / EVENTS_RELATIVE
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        handle.write(json.dumps(entry, ensure_ascii=False, separators=(",", ":")) + "\n")
        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def normalize_state(state: dict[str, Any]) -> None:
    """Keep pre-hardening V4 sessions resumable without weakening new gates."""
    for key in ("rurs", "ruc_results", "defects", "messages", "user_confirmations", "critical_acknowledgements", "subagents", "shared_agents", "shared_reservations", "shared_skill_contracts", "shared_contexts", "dependency_impacts", "agent_failures", "role_instantiation_confirmations", "liveness_handshakes", "agent_creation_receipts", "archived_agents", "archived_shared_agents"):
        state.setdefault(key, {})
    project = state.setdefault("project", {})
    project.setdefault("status", "active")
    project.setdefault("current_iteration", 0)
    # 4.1.0 曾按模式写入 false；保留该值会让已接手的增量项目继续卡死。
    # runtime 的四种模式均支持多轮迭代，因此恢复时统一迁移为公共生命周期能力。
    project["iteration_enabled"] = True
    project.setdefault("trace_id", f"TRACE-{digest({key: project.get(key) for key in ('name', 'mode', 'goal')})[:16]}")
    state.setdefault("team", {"status": "uncreated", "team_id": None, "session_id": None, "lead_id": None})
    for plan in state.get("plans", {}).values():
        task_refs = plan.setdefault("task_refs", list(plan.get("cc_task_ids", [])))
        plan.setdefault("task_dependencies", {task_ref: [] for task_ref in task_refs})
        task_states = plan.setdefault("task_states", {})
        for task_ref in task_refs:
            task_states.setdefault(task_ref, "ready")


def validate_frozen() -> list[str]:
    manifest = load_config("frozen_materials.json")
    root = plugin_root() / manifest["root"]
    errors = []
    for relative, expected in manifest["required"].items():
        path = root / relative
        if not path.is_file(): errors.append(f"frozen material missing: {relative}")
        elif digest(path.read_bytes()) != expected: errors.append(f"frozen material drifted: {relative}")
    return errors


def init(root: Path, *, name: str, mode: str, goal: str, context_window: int = 65536) -> dict[str, Any]:
    modes = load_config("project_modes.json")["modes"]
    if mode not in modes: raise ValueError(f"unsupported V4 mode: {mode}")
    frozen_errors = validate_frozen()
    if frozen_errors: raise ValueError("; ".join(frozen_errors))
    path = state_path(root)
    if path.exists(): raise ValueError("Vibe state already exists; use migrate or resume")
    # 项目模式决定本轮 Blueprint，不决定是否存在后续迭代。所有 V4
    # 开发模式都允许在一轮交付经用户确认后进入下一轮。
    iteration_enabled = True
    state = {
        "schema_version": SCHEMA_VERSION, "plugin_id": PLUGIN_ID, "plugin_version": "4.3.0",
        "project": {"name": name, "mode": mode, "goal": goal, "trace_id": f"TRACE-{uuid.uuid4()}", "context_window_tokens": context_window, "iteration_enabled": iteration_enabled, "current_iteration": 0},
        "execution": {"adapter": "claude-code-agent-teams", "sessions": [], "cc_task_bindings": {}},
        "team": {"status": "uncreated", "team_id": None, "session_id": None, "lead_id": None},
        "rucs": {}, "plans": {}, "reservations": {}, "agents": {}, "subagents": {}, "skill_contracts": {}, "rurs": {}, "ruc_results": {}, "defects": {},
        "contexts": {}, "shared_contexts": {}, "critical_acknowledgements": {}, "messages": {}, "user_confirmations": {}, "dependency_impacts": {}, "agent_failures": {}, "role_instantiation_confirmations": {}, "liveness_handshakes": {}, "agent_creation_receipts": {}, "archived_agents": {}, "archived_shared_agents": {}, "blueprint": {"status": "unprepared", "rucs": {}}, "shared_agents": {}, "shared_reservations": {}, "shared_skill_contracts": {}, "event_sequence": 0,
    }
    atomic_json(path, state); append_event(root, state, "runtime_initialized", {"mode": mode}); atomic_json(path, state)
    return state


def team_is_active(state: dict[str, Any]) -> bool:
    team = state.get("team", {})
    return team.get("status") == "active" and bool(team.get("team_id"))


def caller_is_registered_lead(state: dict[str, Any], caller_id: str) -> bool:
    """Authorize the logical Lead without treating a CC session as identity.

    Claude Code runs the root Team execution plane without an ``agent_id`` and gives
    each spawned member an independent session.  A blank caller therefore denotes
    that root execution plane; a non-blank caller is Lead only when it equals the
    Runtime logical ``lead_id``.  Sessions are retained for routing and audit only.
    """
    team = state.get("team", {})
    rl = team.get("lead_id"); lead_id = str(rl) if rl is not None else "lead"
    return not caller_id or caller_id == lead_id


def register_team(root: Path, team_id: str, session_id: str, lead_id: str = "lead") -> dict[str, Any]:
    """Persist the real TeamCreate receipt before any V4 Blueprint work may begin."""
    if not team_id or not session_id:
        raise ValueError("TeamCreate receipt requires team_id and session_id")
    with locked_state(root) as state:
        team = state["team"]
        if team_is_active(state):
            if team["team_id"] == team_id and team["session_id"] == session_id:
                return team
            raise ValueError("a different Vibe Team is already registered for this project")
        if state["blueprint"].get("status") != "unprepared":
            raise ValueError("TeamCreate receipt must be registered before Blueprint preparation")
        team.update({"status": "active", "team_id": team_id, "session_id": session_id, "lead_id": lead_id, "created_at": now()})
        state["execution"].setdefault("sessions", []).append({"team_id": team_id, "session_id": session_id, "lead_id": lead_id, "created_at": team["created_at"]})
        append_event(root, state, "team_registered", {"team_id": team_id, "session_id": session_id, "lead_id": lead_id})
        return team


def profile(role: str) -> dict[str, Any]:
    item = load_config("agent_profiles.json")["profiles"].get(role)
    if not item: raise ValueError(f"unknown canonical role: {role}")
    return item


def role_instantiation_key(ruc_id: str | None, role: str, shared: bool, iteration: int | None = None) -> str:
    """Formal ownership is RUC-scoped; shared ownership is iteration-scoped."""
    if not shared:
        return f"formal:{ruc_id}:{role}"
    return f"shared:{iteration}:{role}" if iteration is not None else f"shared:{role}"


def item_iteration(state: dict[str, Any], item: dict[str, Any]) -> int:
    """Return the explicit lifecycle iteration; historic records are iteration zero.

    Old state did not persist an iteration on members or RUCs. Treating those records
    as *the current* iteration would make retired work block every later iteration
    after an upgrade. They are therefore safely interpreted as the original iteration.
    """
    return int(item.get("iteration", 0))


def active_shared_role_exists(state: dict[str, Any], role: str) -> bool:
    current = state["project"]["current_iteration"]
    return any(item.get("role") == role and item_iteration(state, item) == current for item in state["shared_agents"].values()) or any(
        item.get("role") == role and item.get("status") in {"reserved", "bound"} and item_iteration(state, item) == current
        for item in state["shared_reservations"].values()
    )


def archive_iteration_members(root: Path, state: dict[str, Any], iteration: int, reason: str) -> dict[str, int]:
    """Close only this iteration's member registry while retaining audit history."""
    formal_count = shared_count = 0
    for agent_id, item in list(state["agents"].items()):
        if item_iteration(state, item) != iteration:
            continue
        archived = {**item, "iteration": iteration, "archived_at": now(), "archive_reason": reason}
        state["archived_agents"][f"{iteration}:{agent_id}"] = archived
        state["agents"].pop(agent_id); formal_count += 1
    for agent_id, item in list(state["shared_agents"].items()):
        if item_iteration(state, item) != iteration:
            continue
        archived = {**item, "iteration": iteration, "archived_at": now(), "archive_reason": reason}
        state["archived_shared_agents"][f"{iteration}:{agent_id}"] = archived
        state["shared_agents"].pop(agent_id); shared_count += 1
    for reservation in state["shared_reservations"].values():
        if item_iteration(state, reservation) == iteration and reservation.get("status") in {"reserved", "bound"}:
            reservation.update({"status": "archived", "archived_at": now(), "archive_reason": reason})
    for key, confirmation in state["role_instantiation_confirmations"].items():
        if key in {role_instantiation_key(None, confirmation.get("role", ""), True), role_instantiation_key(None, confirmation.get("role", ""), True, iteration)}:
            confirmation.update({"status": "archived", "archived_at": now(), "archive_reason": reason})
    append_event(root, state, "iteration_members_archived", {"iteration": iteration, "formal": formal_count, "shared": shared_count, "reason": reason})
    return {"formal": formal_count, "shared": shared_count}


def role_instantiation_manifest(state: dict[str, Any], ruc_id: str | None, role: str, shared: bool) -> dict[str, Any]:
    expected = profile(role)
    if shared:
        if role not in SHARED_ROLES:
            raise ValueError("role is not a shared V4 role")
        return {"kind": "shared", "role": role, "mode": state["project"]["mode"], "iteration": state["project"]["current_iteration"], "cc_agent_type": expected["cc_agent_type"], "profile_hash": digest(expected)}
    ruc = state["rucs"].get(ruc_id or "")
    if not ruc or ruc["role"] != role:
        raise ValueError("formal role confirmation requires the matching known RUC Owner")
    return {"kind": "formal", "ruc_id": ruc["id"], "role": role, "objective": ruc["objective"], "write_scope": ruc["write_scope"], "required_reviews": ruc["required_reviews"], "cc_agent_type": expected["cc_agent_type"], "profile_hash": digest(expected)}


def role_instantiation_version(root: Path, ruc_id: str | None, role: str, shared: bool = False) -> str:
    """Return the exact member-instance manifest that must be explicitly approved by the user."""
    with locked_state(root) as state:
        if not team_is_active(state):
            raise ValueError("a registered TeamCreate receipt is required before role instantiation confirmation")
        return digest(role_instantiation_manifest(state, ruc_id, role, shared))


def confirm_role_instantiation(root: Path, ruc_id: str | None, role: str, confirmation_id: str, version: str, shared: bool = False) -> dict[str, Any]:
    """Freeze a user-approved formal/shared instance before it can be reserved or bound."""
    if not confirmation_id or not version:
        raise ValueError("role instantiation confirmation requires an id and version")
    with locked_state(root) as state:
        if not team_is_active(state):
            raise ValueError("a registered TeamCreate receipt is required before role instantiation confirmation")
        manifest = role_instantiation_manifest(state, ruc_id, role, shared)
        actual = digest(manifest)
        if version != actual:
            raise ValueError("role instantiation confirmation version does not match the current instance manifest")
        iteration = state["project"]["current_iteration"] if shared else None
        key = role_instantiation_key(ruc_id, role, shared, iteration)
        existing = state["role_instantiation_confirmations"].get(key)
        if existing:
            if existing["confirmation_id"] != confirmation_id or existing["version"] != version:
                raise ValueError("role instantiation confirmation is already bound to another version")
            return existing
        if shared:
            if active_shared_role_exists(state, role):
                raise ValueError("shared role already has an existing instance or reservation")
        else:
            ruc = state["rucs"][ruc_id or ""]
            if ruc.get("agent_instance_id") or any(item["ruc_id"] == ruc["id"] for item in state["reservations"].values()):
                raise ValueError("RUC Owner already has an existing instance or reservation")
        item = {"key": key, "kind": manifest["kind"], "ruc_id": ruc_id, "role": role, "confirmation_id": confirmation_id, "version": version, "manifest": manifest, "status": "confirmed", "reservation_id": None, "agent_instance_id": None, "at": now()}
        state["role_instantiation_confirmations"][key] = item
        append_event(root, state, "role_instantiation_user_confirmed", {"key": key, "ruc_id": ruc_id, "role": role, "kind": manifest["kind"], "confirmation_id": confirmation_id, "version": version})
        return item


def require_role_instantiation_confirmation(state: dict[str, Any], ruc_id: str | None, role: str, shared: bool) -> dict[str, Any]:
    iteration = state["project"]["current_iteration"] if shared else None
    key = role_instantiation_key(ruc_id, role, shared, iteration)
    item = state.get("role_instantiation_confirmations", {}).get(key)
    manifest = role_instantiation_manifest(state, ruc_id, role, shared)
    if not item or item.get("status") != "confirmed" or item.get("version") != digest(manifest):
        raise ValueError("explicit user role instantiation confirmation is required before creating a new Agent instance")
    return item


def ruc_dispatch_version(state: dict[str, Any]) -> str:
    items = [
        {key: ruc[key] for key in ("id", "role", "objective", "write_scope", "required_reviews", "dependencies")}
        for ruc in state["rucs"].values()
        if ruc.get("ruc_kind") == "implementation" and item_iteration(state, ruc) == state["project"]["current_iteration"]
    ]
    max_rucs = int(load_config("delivery_blueprints.json").get("max_implementation_rucs_per_iteration", 5))
    if len(items) > max_rucs:
        raise ValueError(f"an iteration may contain at most {max_rucs} implementation RUCs")
    if not items or any(state["rucs"][item["id"]]["status"] != "approved" for item in items):
        raise ValueError("ruc_dispatch confirmation requires every implementation RUC to be approved")
    return digest(sorted(items, key=lambda item: item["id"]))


def confirm_user(root: Path, checkpoint: str, confirmation_id: str, version: str) -> dict[str, Any]:
    """Record an explicit user decision against the exact V4 mode and material version."""
    if checkpoint not in {"ruc_dispatch", "delivery", "next_iteration"}:
        raise ValueError("unsupported user confirmation checkpoint")
    if not confirmation_id or not version:
        raise ValueError("user confirmation requires an id and version")
    with locked_state(root) as state:
        confirmations = state.setdefault("user_confirmations", {})
        existing = confirmations.get(checkpoint)
        if existing:
            if existing["confirmation_id"] != confirmation_id or existing["version"] != version:
                raise ValueError("user confirmation checkpoint is already bound to another version")
            return existing
        confirmed_ruc_ids: list[str] = []
        if checkpoint == "ruc_dispatch":
            if version != ruc_dispatch_version(state):
                raise ValueError("ruc_dispatch confirmation version does not match the approved RUC batch")
            confirmed_ruc_ids = sorted(
                ruc["id"] for ruc in state["rucs"].values()
                if ruc.get("ruc_kind") == "implementation" and item_iteration(state, ruc) == state["project"]["current_iteration"]
            )
        if checkpoint in {"delivery", "next_iteration"} and any(
            item["status"] != "done" for item in state["blueprint"].get("rucs", {}).values()
        ):
            raise ValueError("delivery confirmation requires every Blueprint phase to be done")
        if checkpoint == "next_iteration":
            delivery = confirmations.get("delivery")
            if not delivery or delivery.get("iteration") != state["project"]["current_iteration"]:
                raise ValueError("next_iteration confirmation requires the current iteration delivery confirmation first")
        item = {"checkpoint": checkpoint, "confirmation_id": confirmation_id, "version": version, "mode": state["project"]["mode"], "iteration": state["project"]["current_iteration"], "ruc_ids": confirmed_ruc_ids, "at": now()}
        confirmations[checkpoint] = item
        append_event(root, state, "user_confirmed", item)
        return item


def prepare_blueprint(root: Path, specialization: str | None = None) -> dict[str, Any]:
    with locked_state(root) as state:
        if not team_is_active(state): raise ValueError("a registered TeamCreate receipt is required before Blueprint preparation")
        if state["blueprint"]["status"] != "unprepared": raise ValueError("blueprint already prepared")
        templates = load_config("delivery_blueprints.json")["modes"][state["project"]["mode"]]
        entries = {}
        for template in templates:
            entries[template["key"]] = {**template, "status": "pending", "ruc_ids": []}
        state["blueprint"] = {"status": "prepared", "rucs": entries}
        append_event(root, state, "blueprint_prepared", {"mode": state["project"]["mode"], "keys": list(entries)})
        return state["blueprint"]


def blueprint_predecessors_ready(state: dict[str, Any], item: dict[str, Any]) -> bool:
    """Check a Blueprint dependency against the actual RUC state required by V4."""
    for prior_key in item.get("after", []):
        prior = state["blueprint"]["rucs"][prior_key]
        required_status = item.get("after_status", {}).get(prior_key, "done")
        ruc_ids = prior.get("ruc_ids", [])
        if required_status == "test":
            if not ruc_ids or any(state["rucs"][ruc_id]["status"] != "test" for ruc_id in ruc_ids):
                return False
        elif prior.get("status") != required_status:
            return False
    for prior_key in item.get("optional_after", []):
        prior = state["blueprint"]["rucs"][prior_key]
        if prior.get("ruc_ids") and prior.get("status") != "done":
            return False
    return True


def normalize_ruc_dependencies(state: dict[str, Any], ruc_id: str, dependencies: list[dict[str, str]]) -> list[dict[str, str]]:
    normalized: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in dependencies:
        upstream = item.get("upstream_ruc_id")
        ready_when = item.get("ready_when", "rur_submitted")
        if not upstream or upstream == ruc_id or upstream not in state["rucs"]:
            raise ValueError("RUC dependency must reference an existing different upstream RUC")
        if upstream in seen or ready_when not in {"rur_submitted", "test_ready", "done"}:
            raise ValueError("RUC dependencies must be unique and use a supported ready_when")
        seen.add(upstream)
        normalized.append({"upstream_ruc_id": upstream, "ready_when": ready_when, "required_artifact": item.get("required_artifact", "")})
    return normalized


def dependency_ready(state: dict[str, Any], dependency: dict[str, str]) -> bool:
    """Return whether a declared upstream RUC reached the requested handoff point."""
    upstream_id = dependency["upstream_ruc_id"]
    upstream = state["rucs"].get(upstream_id)
    if not upstream:
        return False
    ready_when = dependency["ready_when"]
    if ready_when == "rur_submitted":
        return upstream_id in state.get("rurs", {})
    if ready_when == "test_ready":
        return upstream.get("status") in {"test", "done"}
    return upstream.get("status") == "done"


def normalize_plan_task_dependencies(
    state: dict[str, Any], ruc: dict[str, Any], task_refs: list[str], task_dependencies: dict[str, list[dict[str, str]]] | None,
) -> dict[str, list[dict[str, str]]]:
    """Bind Task-level waits to dependencies already declared by the owning RUC."""
    supplied = task_dependencies or {}
    if set(supplied) - set(task_refs):
        raise ValueError("Task dependency references an unknown Plan task")
    declared = {item["upstream_ruc_id"]: item for item in ruc.get("dependencies", [])}
    normalized: dict[str, list[dict[str, str]]] = {}
    referenced: set[str] = set()
    for task_ref in task_refs:
        values = supplied.get(task_ref, [])
        if not isinstance(values, list):
            raise ValueError("Task dependencies must be a list for each Plan task")
        seen: set[str] = set()
        normalized[task_ref] = []
        for value in values:
            upstream_id = value.get("upstream_ruc_id") if isinstance(value, dict) else None
            if not upstream_id or upstream_id in seen or upstream_id not in declared:
                raise ValueError("Task dependency must reference a dependency declared by its RUC")
            seen.add(upstream_id); referenced.add(upstream_id)
            normalized[task_ref].append(dict(declared[upstream_id]))
    if set(declared) - referenced:
        raise ValueError("every declared RUC dependency must be assigned to at least one Plan task")
    return normalized


def refresh_plan_dependency_state(root: Path, state: dict[str, Any], plan: dict[str, Any]) -> list[dict[str, Any]]:
    """Recompute Task waits after a state event; emits an Owner wake-up item only on unblock."""
    ruc = state["rucs"][plan["ruc_id"]]
    task_refs = plan.setdefault("task_refs", list(plan.get("cc_task_ids", [])))
    task_dependencies = plan.setdefault("task_dependencies", {task_ref: [] for task_ref in task_refs})
    task_states = plan.setdefault("task_states", {task_ref: "ready" for task_ref in task_refs})
    was_blocked = ruc.get("execution_status") == "dependency_blocked"
    newly_ready: list[str] = []
    for task_ref in task_refs:
        if task_states.get(task_ref) == "completed":
            continue
        is_ready = all(dependency_ready(state, item) for item in task_dependencies.get(task_ref, []))
        next_state = "ready" if is_ready else "waiting_dependency"
        if task_states.get(task_ref) != "ready" and next_state == "ready":
            newly_ready.append(task_ref)
        task_states[task_ref] = next_state
    pending = [task_ref for task_ref in task_refs if task_states.get(task_ref) != "completed"]
    ready = [task_ref for task_ref in pending if task_states.get(task_ref) == "ready"]
    if pending and not ready:
        ruc["execution_status"] = "dependency_blocked"
    else:
        ruc["execution_status"] = "active"
    impacts: list[dict[str, Any]] = []
    if was_blocked and ready:
        impact = {
            "id": f"DEP-{len(state['dependency_impacts']) + 1:04d}",
            "ruc_id": ruc["id"],
            "owner_agent_id": plan["owner_agent_id"],
            "plan_id": plan["id"],
            "ready_task_refs": ready,
            "status": "pending",
            "at": now(),
        }
        state["dependency_impacts"][impact["id"]] = impact
        append_event(root, state, "ruc_dependency_resolved", impact)
        impacts.append(impact)
    elif newly_ready:
        append_event(root, state, "plan_task_dependencies_recomputed", {"plan_id": plan["id"], "ready_task_refs": newly_ready})
    return impacts


def refresh_all_dependency_states(root: Path, state: dict[str, Any]) -> list[dict[str, Any]]:
    impacts: list[dict[str, Any]] = []
    for plan in state["plans"].values():
        impacts.extend(refresh_plan_dependency_state(root, state, plan))
    return impacts


def check_plan_dependencies(root: Path, plan_id: str, owner_agent_id: str) -> dict[str, Any]:
    """Formal Owner checks which approved Plan Tasks may start now; no polling loop is created."""
    with locked_state(root) as state:
        plan = state["plans"].get(plan_id)
        if not plan or plan.get("status") != "approved":
            raise ValueError("dependency check requires an approved Execution Plan")
        if owner_agent_id != plan.get("owner_agent_id"):
            raise ValueError("only the original Formal Agent may check its Plan dependencies")
        impacts = refresh_plan_dependency_state(root, state, plan)
        return {"plan_id": plan_id, "ruc_id": plan["ruc_id"], "task_states": plan["task_states"], "execution_status": state["rucs"][plan["ruc_id"]].get("execution_status"), "new_impacts": impacts}


def list_dependency_impacts(root: Path) -> list[dict[str, Any]]:
    with locked_state(root) as state:
        return [item for item in state["dependency_impacts"].values() if item.get("status") == "pending"]


def acknowledge_dependency_impact(root: Path, impact_id: str, message_id: str, lead_id: str = "lead") -> dict[str, Any]:
    """Record that Lead sent the original downstream Owner a wake-up message."""
    with locked_state(root) as state:
        item = state["dependency_impacts"].get(impact_id)
        if not item or item.get("status") != "pending":
            raise ValueError("pending dependency impact is required")
        message = state["messages"].get(message_id)
        if not message or message.get("ruc_id") != item["ruc_id"] or message.get("sender") != lead_id or message.get("recipient") != item["owner_agent_id"]:
            raise ValueError("dependency impact requires a matching Lead wake-up critical message")
        item.update({"status": "notified", "lead_id": lead_id, "message_id": message_id, "notified_at": now()})
        append_event(root, state, "dependency_impact_acknowledged", {"impact_id": impact_id, "lead_id": lead_id, "owner_agent_id": item["owner_agent_id"], "message_id": message_id})
        return item


def create_blueprint_ruc(root: Path, key: str, objective: str, write_scope: list[str], role: str | None = None, dependencies: list[dict[str, str]] | None = None) -> dict[str, Any]:
    with locked_state(root) as state:
        item = state["blueprint"].get("rucs", {}).get(key)
        if not item: raise ValueError("unknown blueprint RUC")
        if item["status"] == "done": raise ValueError("blueprint RUC phase already completed")
        if item.get("optional") and any(
            key in successor.get("optional_after", []) and successor.get("ruc_ids")
            for successor in state["blueprint"]["rucs"].values()
        ):
            raise ValueError("optional blueprint RUC must be instantiated before its dependent implementation RUC")
        if not blueprint_predecessors_ready(state, item): raise ValueError("blueprint predecessor is not ready")
        if not write_scope: raise ValueError("RUC requires write_scope")
        if item.get("role_from"):
            if state.get("user_confirmations", {}).get("ruc_dispatch"):
                raise ValueError("approved RUC batch is confirmation-locked; replan before adding another implementation RUC")
            max_rucs = int(load_config("delivery_blueprints.json").get("max_implementation_rucs_per_iteration", 5))
            if len(item.get("ruc_ids", [])) >= max_rucs:
                raise ValueError(f"an iteration may contain at most {max_rucs} implementation RUCs; split the remainder into a later iteration")
            effective_role = role
            if not effective_role or effective_role not in item.get("allowed_roles", []): raise ValueError("valid implementation Owner is required by this blueprint")
        else:
            effective_role = item["role"]
            if role and role != effective_role: raise ValueError("blueprint role cannot be overridden")
            if item.get("cardinality", "one") == "one" and item.get("ruc_ids"): raise ValueError("blueprint phase permits only one RUC")
        ruc_id = f"RU-{len(state['rucs']) + 1}"
        spec = profile(effective_role)
        ruc = {"id": ruc_id, "blueprint_key": key, "ruc_kind": item.get("ruc_kind", "implementation"), "role": effective_role, "name": key, "objective": objective, "status": "draft", "write_scope": write_scope, "required_reviews": item.get("reviews", []), "reviews": {}, "capability_manifest": {"write_scope": write_scope, "capabilities": spec["capabilities"]}, "agent_instance_id": None, "session_id": None, "plan_id": None, "agent_history": [], "dependencies": [], "execution_status": "active", "iteration": state["project"]["current_iteration"]}
        ruc["dependencies"] = normalize_ruc_dependencies(state, ruc_id, dependencies or [])
        if ruc["ruc_kind"] == "test_execution":
            covered_key = item.get("after", [None])[0]
            ruc["covered_ruc_ids"] = list(state["blueprint"]["rucs"].get(covered_key, {}).get("ruc_ids", []))
        state["rucs"][ruc_id] = ruc; item.setdefault("ruc_ids", []).append(ruc_id)
        if item["status"] == "pending": item["status"] = "in_progress"
        append_event(root, state, "blueprint_ruc_instantiated", {"key": key, "ruc_id": ruc_id, "role": effective_role})
        return ruc


def resolve_skill(root: Path, name: str, declared_path: str | None = None) -> Path:
    """Resolve a Contract Skill, optionally from a Profile-declared absolute path."""
    candidates = [
        Path(declared_path).expanduser() if declared_path else None,
        plugin_root() / "skills" / name / "SKILL.md",
        root.resolve() / ".claude/skills" / name / "SKILL.md",
        Path.home() / ".claude/skills" / name / "SKILL.md",
        Path.home() / ".agents/skills" / name / "SKILL.md",
    ]
    found = next((path.resolve() for path in candidates if path and path.is_file()), None)
    if found is None: raise ValueError(f"required native Skill is unavailable: {name}")
    return found


def create_ruc(root: Path, ruc_id: str, role: str, name: str, objective: str, write_scope: list[str], required_reviews: list[str]) -> dict[str, Any]:
    spec = profile(role)
    if not write_scope: raise ValueError("RUC requires write_scope")
    with locked_state(root) as state:
        if state.get("blueprint", {}).get("status") in {"unprepared", "prepared"}: raise ValueError("manual RUC creation is forbidden; instantiate the prepared blueprint RUC")
        if ruc_id in state["rucs"]: raise ValueError("duplicate RUC")
        if not set(required_reviews).issubset({"code", "architecture", "test"}): raise ValueError("unknown review")
        ruc = {"id": ruc_id, "role": role, "name": name, "objective": objective, "status": "draft", "write_scope": write_scope, "required_reviews": required_reviews, "reviews": {}, "capability_manifest": {"write_scope": write_scope, "capabilities": spec["capabilities"]}, "agent_instance_id": None, "session_id": None, "plan_id": None, "agent_history": []}
        state["rucs"][ruc_id] = ruc; append_event(root, state, "ruc_created", {"ruc_id": ruc_id, "role": role})
        return ruc


def reserve_shared_role(root: Path, role: str, session_id: str) -> dict[str, Any]:
    """Reserve one real shared V4 member before Agent creation; fictional IDs are forbidden."""
    expected = profile(role)
    if role not in SHARED_ROLES:
        raise ValueError("role is not a shared V4 role")
    with locked_state(root) as state:
        if not team_is_active(state):
            raise ValueError("a registered TeamCreate receipt is required before shared role reservation")
        if active_shared_role_exists(state, role):
            raise ValueError("a shared role already has a registered original Agent instance; replacement is forbidden")
        require_role_instantiation_confirmation(state, None, role, shared=True)
        if active_shared_role_exists(state, role):
            raise ValueError("an active shared role reservation already exists")
        item = {
            "id": f"SRSV-{len(state['shared_reservations']) + 1:04d}", "role": role,
            "session_id": session_id, "cc_agent_type": expected["cc_agent_type"],
            "profile_hash": digest(expected), "contract_hash": None, "status": "reserved",
            "iteration": state["project"]["current_iteration"],
        }
        state["shared_reservations"][item["id"]] = item
        state["role_instantiation_confirmations"][role_instantiation_key(None, role, True, item["iteration"])].update({
            "status": "reserved", "reservation_id": item["id"], "reserved_at": now(),
        })
        append_event(root, state, "shared_role_reserved", {"id": item["id"], "role": role})
        return item


def create_shared_skill_contract(root: Path, reservation_id: str, conditions: list[str]) -> dict[str, Any]:
    with locked_state(root) as state:
        reservation = state["shared_reservations"].get(reservation_id)
        if not reservation or reservation["status"] != "reserved":
            raise ValueError("active shared role reservation required")
        spec = profile(reservation["role"])
        wanted = list(spec.get("skills", []))
        wanted += [name for trigger, name in spec.get("conditional_skills", {}).items() if trigger in conditions]
        declared_paths = spec.get("skill_paths", {})
        skills = [{"name": name, "path": str(resolve_skill(root, name, declared_paths.get(name))),
                   "hash": digest(resolve_skill(root, name, declared_paths.get(name)).read_bytes()), "sections": []}
                  for name in wanted]
        contract = {
            "id": f"SSC-{len(state['shared_skill_contracts']) + 1:04d}", "reservation_id": reservation_id,
            "role": reservation["role"], "skills": skills, "conditions": conditions, "acks": {}, "created_at": now(),
        }
        contract["hash"] = digest({key: value for key, value in contract.items() if key not in {"acks", "created_at"}})
        state["shared_skill_contracts"][contract["id"]] = contract
        reservation["contract_hash"] = contract["hash"]
        append_event(root, state, "shared_skill_contract_created", {"contract_id": contract["id"], "role": reservation["role"], "skills": wanted})
        return contract


def record_agent_creation_receipt(
    root: Path, reservation_id: str, agent_instance_id: str, cc_agent_type: str,
    session_id: str, team_name: str, response_status: str, *, shared: bool = False,
) -> dict[str, Any]:
    """Record an actual Agent Teams spawn receipt before a member may be bound.

    This receipt is deliberately separate from reservation.  A reservation proves the
    user authorized one member; it does not prove that Claude Code created that member
    inside the registered Team rather than a disposable one-shot Agent.
    """
    with locked_state(root) as state:
        if not team_is_active(state):
            raise ValueError("a registered TeamCreate receipt is required before Agent receipt registration")
        if not agent_instance_id or not session_id:
            raise ValueError("Agent Teams receipt requires teammate_id and session_id")
        if response_status != "teammate_spawned":
            raise ValueError("Agent binding requires a teammate_spawned receipt")
        reservations = state["shared_reservations"] if shared else state["reservations"]
        reservation = reservations.get(reservation_id)
        if not reservation or reservation["status"] != "reserved":
            raise ValueError("active role reservation required for Agent Teams receipt")
        if reservation["cc_agent_type"] != cc_agent_type:
            raise ValueError("Agent Teams receipt has the wrong plugin agent type")
        key = f"{'shared' if shared else 'formal'}:{reservation_id}"
        existing = state["agent_creation_receipts"].get(key)
        expected = {
            "reservation_id": reservation_id, "agent_instance_id": agent_instance_id,
            "cc_agent_type": cc_agent_type, "session_id": session_id,
            "team_name": team_name, "response_status": response_status, "shared": shared,
        }
        if existing:
            if all(existing.get(name) == value for name, value in expected.items()):
                return existing
            raise ValueError("role reservation already has a different Agent Teams receipt")
        receipt = {**expected, "recorded_at": now()}
        state["agent_creation_receipts"][key] = receipt
        append_event(root, state, "agent_creation_receipt_recorded", {
            "reservation_id": reservation_id, "agent_instance_id": agent_instance_id,
            "team_name": team_name, "shared": shared,
        })
        return receipt


def required_agent_creation_receipt(
    state: dict[str, Any], reservation_id: str, agent_instance_id: str,
    cc_agent_type: str, session_id: str, *, shared: bool,
) -> dict[str, Any]:
    key = f"{'shared' if shared else 'formal'}:{reservation_id}"
    receipt = state.get("agent_creation_receipts", {}).get(key)
    if not receipt:
        raise ValueError("binding requires a recorded real Agent Teams receipt")
    expected = {
        "reservation_id": reservation_id, "agent_instance_id": agent_instance_id,
        "cc_agent_type": cc_agent_type, "session_id": session_id,
        "response_status": "teammate_spawned", "shared": shared,
    }
    if any(receipt.get(name) != value for name, value in expected.items()):
        raise ValueError("Agent Teams receipt does not match the attempted binding")
    return receipt


def bind_shared_agent(root: Path, reservation_id: str, agent_instance_id: str, cc_agent_type: str, session_id: str) -> dict[str, Any]:
    with locked_state(root) as state:
        if not team_is_active(state):
            raise ValueError("a registered TeamCreate receipt is required before shared Agent binding")
        required_agent_creation_receipt(state, reservation_id, agent_instance_id, cc_agent_type, session_id, shared=True)
        reservation = state["shared_reservations"].get(reservation_id)
        if not reservation or reservation["status"] != "reserved":
            raise ValueError("active shared role reservation required")
        if reservation["cc_agent_type"] != cc_agent_type:
            raise ValueError("wrong shared plugin agent type")
        if agent_instance_id in state["shared_agents"]:
            raise ValueError("shared Agent instance is already registered")
        if any(
            item.get("role") == reservation["role"]
            and item_iteration(state, item) == state["project"]["current_iteration"]
            for item in state["shared_agents"].values()
        ):
            raise ValueError("a shared role already has a registered original Agent instance; replacement is forbidden")
        reservation.update({"status": "bound", "agent_instance_id": agent_instance_id})
        item = {
            "role": reservation["role"], "agent_instance_id": agent_instance_id, "reservation_id": reservation_id,
            "session_id": session_id, "status": "idle", "current_ruc_id": None, "last_event_at": now(),
            "iteration": reservation["iteration"],
        }
        state["shared_agents"][agent_instance_id] = item
        state["role_instantiation_confirmations"][role_instantiation_key(None, reservation["role"], True, reservation["iteration"])].update({
            "status": "bound", "agent_instance_id": agent_instance_id, "bound_at": now(),
        })
        append_event(root, state, "shared_agent_bound", {"reservation_id": reservation_id, "role": item["role"], "agent_instance_id": agent_instance_id})
        return item


def shared_skill_ack(root: Path, contract_id: str, agent_instance_id: str, skill_name: str, path: str, sections: list[str]) -> dict[str, Any]:
    with locked_state(root) as state:
        contract = state["shared_skill_contracts"].get(contract_id)
        agent = state["shared_agents"].get(agent_instance_id)
        if not contract or not agent or agent.get("reservation_id") != contract["reservation_id"]:
            raise ValueError("shared Agent is not bound to this Skill Contract")
        item = next((entry for entry in contract["skills"] if entry["name"] == skill_name), None)
        if item is None:
            raise ValueError("skill is not in shared contract")
        material = Path(path).expanduser().resolve()
        if not material.is_file() or str(material) != item["path"] or digest(material.read_bytes()) != item["hash"]:
            raise ValueError("acknowledged shared Skill path or hash drifted")
        item["sections"] = sections
        contract["acks"][skill_name] = {"agent_instance_id": agent_instance_id, "at": now()}
        append_event(root, state, "shared_skill_acknowledged", {"contract_id": contract_id, "skill": skill_name, "agent": agent_instance_id})
        return contract


def shared_context_prepare(root: Path, agent_instance_id: str, ruc_id: str, required: list[str], optional: list[str]) -> dict[str, Any]:
    policy = load_config("context_policy.json")
    if not required or len(required) > policy["max_required_sources"] or len(optional) > policy["max_optional_references"]:
        raise ValueError("shared Context Card has invalid material count")
    required_sources = [material_excerpt(context_source(item), policy) for item in required]
    optional_sources = [material_excerpt(context_source(item), policy) for item in optional]
    estimate = sum(item["excerpt_tokens"] for item in required_sources + optional_sources)
    budget = int(policy["default_context_window_tokens"] * policy["max_input_window_ratio"] * policy["max_card_budget_ratio"])
    if estimate > budget:
        raise ValueError("shared context excerpts exceed the conservative budget")
    with locked_state(root) as state:
        if agent_instance_id not in state["shared_agents"] or ruc_id not in state["rucs"]:
            raise ValueError("registered shared Agent and known RUC are required")
        card = {"id": f"SCC-{sum(len(item) for item in state['shared_contexts'].values()) + 1:04d}", "ruc_id": ruc_id,
                "agent_instance_id": agent_instance_id, "required": required_sources, "optional": optional_sources,
                "budget_tokens": budget, "estimate_tokens": estimate, "created_at": now()}
        content = render_context_card(card)
        path = root.resolve() / ".vibe-coding/context/shared" / agent_instance_id / f"{ruc_id}.md"
        atomic_text(path, content)
        card["path"] = str(path); card["content_hash"] = digest(content); card["hash"] = digest({key: value for key, value in card.items() if key != "hash"})
        state["shared_contexts"].setdefault(agent_instance_id, {})[ruc_id] = card
        append_event(root, state, "shared_context_replaced", {"agent": agent_instance_id, "ruc_id": ruc_id, "path": card["path"], "hash": card["hash"]})
        return card


def shared_context_ack(root: Path, agent_instance_id: str, ruc_id: str, card_hash: str) -> dict[str, Any]:
    policy = load_config("context_policy.json")
    with locked_state(root) as state:
        card = state["shared_contexts"].get(agent_instance_id, {}).get(ruc_id)
        if not card or card["hash"] != card_hash:
            raise ValueError("invalid shared Context Card acknowledgement")
        path = Path(card["path"])
        if not path.is_file() or digest(path.read_text(encoding="utf-8")) != card["content_hash"]:
            raise ValueError("shared Context Card file is missing or drifted")
        for source in card["required"] + card["optional"]:
            current = material_excerpt({"path": source["path"], "locator": source["locator"]}, policy)
            if current["source_hash"] != source["source_hash"] or current["excerpt_hash"] != source["excerpt_hash"]:
                raise ValueError("shared Context material drifted")
        card.setdefault("acks", {})[agent_instance_id] = now()
        append_event(root, state, "shared_context_acknowledged", {"agent": agent_instance_id, "ruc_id": ruc_id})
        return card


def shared_contract_complete(state: dict[str, Any], agent_instance_id: str) -> bool:
    agent = state["shared_agents"].get(agent_instance_id)
    if not agent:
        return False
    contract = next((item for item in state["shared_skill_contracts"].values() if item["reservation_id"] == agent["reservation_id"]), None)
    return bool(contract and contract_complete(contract))


def notify_shared_agent(root: Path, agent_instance_id: str, ruc_id: str) -> dict[str, Any]:
    """Assign a RUC to a shared agent for review."""
    with locked_state(root) as state:
        agent = state["shared_agents"].get(agent_instance_id)
        if not agent: raise ValueError("unknown shared agent")
        if not shared_contract_complete(state, agent_instance_id):
            raise ValueError("shared Agent complete Skill Contract is required before assignment")
        card = state["shared_contexts"].get(agent_instance_id, {}).get(ruc_id)
        if not card or agent_instance_id not in card.get("acks", {}):
            raise ValueError("shared Agent acknowledged Context Card is required before assignment")
        require_assignment_handshake(state, ruc_id, agent_instance_id)
        agent["current_ruc_id"] = ruc_id
        agent["status"] = "reviewing"
        agent["last_event_at"] = now()
        append_event(root, state, "shared_agent_assigned", {"agent": agent_instance_id, "ruc_id": ruc_id})
        return agent


def report_agent_failure(root: Path, ruc_id: str, agent_instance_id: str, kind: str, evidence: str, signature: str) -> dict[str, Any]:
    """Make a failed Agent attempt observable and prevent replacement-member recovery."""
    allowed = {"timeout", "incomplete_output", "context_overflow", "conflicting_output", "tool_failure", "low_confidence"}
    if kind not in allowed or not signature.strip():
        raise ValueError("failure report requires a supported kind and non-empty signature")
    with locked_state(root) as state:
        ruc = state["rucs"].get(ruc_id)
        formal = state["agents"].get(agent_instance_id)
        shared = state["shared_agents"].get(agent_instance_id)
        if not ruc or not (formal or shared):
            raise ValueError("failure report requires a known RUC and registered Agent")
        if formal and formal.get("ruc_id") != ruc_id:
            raise ValueError("Formal Agent failure must be reported against its own RUC")
        if shared and shared.get("current_ruc_id") not in {ruc_id, None}:
            raise ValueError("shared Agent failure must match its assigned RUC")
        report = evidence_path(root, evidence)
        matching = [item for item in state["agent_failures"].values() if item["ruc_id"] == ruc_id and item["agent_instance_id"] == agent_instance_id and item["kind"] == kind and item["signature"] == signature]
        attempt = len(matching) + 1
        if kind == "context_overflow":
            action = "rebuild_minimal_context"
        elif attempt < 2:
            action = "retry_original_agent_once"
        else:
            action = "block_and_escalate_to_user"
            if formal:
                formal["status"] = "needs_attention"
            if shared:
                shared["status"] = "needs_attention"
        item = {"id": f"AF-{len(state['agent_failures']) + 1:04d}", "ruc_id": ruc_id, "agent_instance_id": agent_instance_id,
                "kind": kind, "signature": signature, "attempt": attempt, "action": action, "evidence": str(report),
                "evidence_hash": digest(report.read_bytes()), "at": now()}
        state["agent_failures"][item["id"]] = item
        append_event(root, state, "agent_failure_reported", item)
        return item


def monitor_health(root: Path, max_idle_seconds: int = 900) -> dict[str, Any]:
    """Report unreceived critical messages and stale members without inventing replacement agents."""
    if max_idle_seconds < 1:
        raise ValueError("max_idle_seconds must be positive")
    with locked_state(root) as state:
        current = dt.datetime.now(dt.timezone.utc)
        unreceived = [item for item in state["messages"].values() if item.get("status") == "sent"]
        stale: list[dict[str, Any]] = []
        for collection in (state["agents"], state["shared_agents"]):
            for agent_id, agent in collection.items():
                stamp = agent.get("last_event_at")
                if not stamp:
                    continue
                elapsed = (current - dt.datetime.fromisoformat(stamp)).total_seconds()
                if elapsed > max_idle_seconds:
                    agent["status"] = "needs_attention"
                    stale.append({"agent_instance_id": agent_id, "role": agent["role"], "seconds_idle": int(elapsed)})
        dependency_blocked = [
            {"ruc_id": ruc["id"], "owner_agent_id": ruc.get("agent_instance_id"), "plan_id": ruc.get("plan_id")}
            for ruc in state["rucs"].values() if ruc.get("execution_status") == "dependency_blocked"
        ]
        impacts = [item for item in state["dependency_impacts"].values() if item.get("status") == "pending"]
        result = {"unreceived_messages": [{key: item[key] for key in ("id", "ruc_id", "sender", "recipient", "kind")} for item in unreceived], "stale_members": stale, "dependency_blocked_rucs": dependency_blocked, "pending_dependency_impacts": impacts}
        append_event(root, state, "health_checked", {"unreceived": len(unreceived), "stale": len(stale), "dependency_blocked": len(dependency_blocked), "pending_dependency_impacts": len(impacts)})
        return result


def advance_iteration(root: Path) -> dict[str, Any]:
    """Advance any V4 development mode after its current iteration is accepted."""
    with locked_state(root) as state:
        confirmation = state.get("user_confirmations", {}).get("next_iteration")
        if not confirmation or confirmation.get("iteration") != state["project"]["current_iteration"]:
            raise ValueError("every V4 mode requires explicit current-iteration user next_iteration confirmation")
        delivery = state.get("user_confirmations", {}).get("delivery")
        if not delivery or delivery.get("iteration") != state["project"]["current_iteration"]:
            raise ValueError("current iteration delivery must be explicitly confirmed before advancing")
        if any(item["status"] != "done" for item in state["blueprint"].get("rucs", {}).values()):
            raise ValueError("current iteration Blueprint must be done before advancing")
        previous_iteration = state["project"]["current_iteration"]
        archived = archive_iteration_members(root, state, previous_iteration, "iteration_completed")
        state["project"]["current_iteration"] += 1
        state["blueprint"] = {"status": "unprepared", "rucs": {}}
        for checkpoint in ("ruc_dispatch", "delivery", "next_iteration"):
            state["user_confirmations"].pop(checkpoint, None)
        append_event(root, state, "iteration_advanced", {"iteration": state["project"]["current_iteration"], "mode": state["project"]["mode"], "archived_members": archived})
        return {"current_iteration": state["project"]["current_iteration"], "mode": state["project"]["mode"], "archived_members": archived}


def complete_project(root: Path) -> dict[str, Any]:
    """Close a V4 batch only after the final user confirmation is version-bound."""
    with locked_state(root) as state:
        if any(item["status"] != "done" for item in state["blueprint"].get("rucs", {}).values()):
            raise ValueError("every Blueprint phase must be done before project completion")
        confirmation = state.get("user_confirmations", {}).get("delivery")
        if not confirmation or confirmation.get("iteration") != state["project"]["current_iteration"]:
            raise ValueError("final delivery requires explicit user confirmation")
        next_iteration = state.get("user_confirmations", {}).get("next_iteration")
        if next_iteration and next_iteration.get("iteration") == state["project"]["current_iteration"]:
            raise ValueError("the user confirmed a next iteration; advance it instead of completing the project")
        state["project"]["status"] = "completed"
        append_event(root, state, "project_completed", {"confirmation_id": confirmation["confirmation_id"], "version": confirmation["version"]})
        return state["project"]


def expected_reviewer_role(ruc: dict[str, Any], kind: str) -> str:
    if kind == "code":
        return "code-reviewer"
    if kind == "architecture" and ruc["role"] == "backend":
        return "backend-architect-reviewer"
    if kind == "architecture" and ruc["role"] == "frontend":
        return "frontend-architect-reviewer"
    raise ValueError("review kind has no eligible V4 reviewer for this RUC")


def evidence_path(root: Path, evidence: str) -> Path:
    path = Path(evidence).expanduser()
    if not path.is_absolute():
        raise ValueError("evidence path must be absolute")
    resolved = path.resolve()
    if not resolved.is_file():
        raise ValueError("evidence file does not exist")
    try:
        resolved.relative_to(root.resolve())
    except ValueError as exc:
        raise ValueError("evidence must be inside the project root") from exc
    return resolved


def all_plan_tasks_completed(state: dict[str, Any], ruc: dict[str, Any]) -> bool:
    plan = state["plans"].get(ruc.get("plan_id") or "")
    if not plan:
        return False
    task_refs = plan.setdefault("task_refs", list(plan.get("cc_task_ids", [])))
    task_states = plan.setdefault("task_states", {task_ref: "ready" for task_ref in task_refs})
    return bool(task_refs) and all(task_states.get(task_ref) == "completed" for task_ref in task_refs)


def submit_rur(root: Path, ruc_id: str, owner_agent_id: str, evidence: str) -> dict[str, Any]:
    """Formal Agent submits the versioned completion record that opens review."""
    with locked_state(root) as state:
        ruc = state["rucs"][ruc_id]
        agent = state["agents"].get(owner_agent_id)
        if ruc.get("ruc_kind") != "implementation" or ruc["status"] != "running":
            raise ValueError("RUR requires a running implementation RUC")
        if not agent or agent["ruc_id"] != ruc_id or owner_agent_id != ruc.get("agent_instance_id"):
            raise ValueError("only the original bound Formal Agent may submit the RUR")
        if not all_plan_tasks_completed(state, ruc):
            raise ValueError("all approved Execution Plan tasks must be completed before RUR submission")
        report = evidence_path(root, evidence)
        previous = state["rurs"].get(ruc_id)
        item = {"ruc_id": ruc_id, "owner_agent_id": owner_agent_id, "revision": (previous or {}).get("revision", 0) + 1, "evidence": str(report), "at": now()}
        state["rurs"][ruc_id] = item
        ruc["status"] = "review"
        append_event(root, state, "rur_submitted", item)
        snapshot_locked(root, state, ruc_id, f"RUR 第 {item['revision']} 版已提交，进入 Review", [str(report)])
        item["dependency_impacts"] = refresh_all_dependency_states(root, state)
        return item


def _auto_retire_shared_if_no_remaining_work(root: Path, state: dict[str, Any], reviewer_id: str) -> None:
    """Auto-retire a shared agent if its role has no more implementation RUCs needing review in this iteration."""
    shared = state.get("shared_agents", {}).get(reviewer_id)
    if not shared or shared.get("status") not in {"idle", "reviewing"}:
        return
    role = shared["role"]
    review_keys = {
        "code-reviewer": "code_review",
        "backend-architect-reviewer": "backend_architecture_review",
        "frontend-architect-reviewer": "frontend_architecture_review",
    }
    review_key = review_keys.get(role)
    if not review_key:
        return
    current_iteration = state["project"].get("current_iteration", 0)
    still_needed = any(
        item.get("ruc_kind") == "implementation"
        and item.get("iteration") == current_iteration
        and item.get("status") not in {"done", "test", "archived"}
        and review_key in item.get("required_reviews", [])
        for item in state.get("rucs", {}).values()
    )
    if still_needed:
        return
    shared["status"] = "retired"
    append_event(root, state, "shared_agent_retired", {"agent_id": reviewer_id, "role": role, "reason": "auto:no_remaining_work"})


def review_ruc(root: Path, ruc_id: str, kind: str, reviewer: str, decision: str, evidence: str) -> dict[str, Any]:
    if decision not in {"approved", "changes_requested"}: raise ValueError("invalid review decision")
    with locked_state(root) as state:
        ruc = state["rucs"][ruc_id]
        if kind not in ruc["required_reviews"]: raise ValueError("review not required by RUC")
        if ruc["status"] != "review": raise ValueError("RUC must be in review before a review can be recorded")
        expected_role = expected_reviewer_role(ruc, kind)
        shared = state["shared_agents"].get(reviewer)
        if not shared or shared["role"] != expected_role:
            raise ValueError(f"{kind} review requires registered {expected_role}")
        if shared.get("current_ruc_id") != ruc_id or shared.get("status") != "reviewing":
            raise ValueError("Reviewer requires an acknowledged Context Card and explicit Runtime assignment")
        if ruc.get("agent_instance_id") == reviewer:
            raise ValueError("RUC Owner cannot review their own work")
        report = evidence_path(root, evidence)
        ruc["reviews"][kind] = {"reviewer": reviewer, "reviewer_role": expected_role, "decision": decision, "evidence": str(report), "at": now()}
        shared.update({"status": "idle", "current_ruc_id": None})
        if decision == "changes_requested":
            ruc["status"] = "running"
            append_event(root, state, "ruc_revision_requested", {"ruc_id": ruc_id, "kind": kind, "owner_agent_id": ruc.get("agent_instance_id")})
        elif ruc.get("ruc_kind") == "implementation":
            # 检查是否所有必需审查均已通过 → 自动进入 test
            missing = [k for k in ruc.get("required_reviews", [])
                       if k not in ruc.get("reviews", {})
                       or ruc["reviews"][k].get("decision") != "approved"]
            if not missing:
                old_status = ruc["status"]
                ruc["status"] = "test"
                append_event(root, state, "ruc_transitioned", {"ruc_id": ruc_id, "status": "test", "auto": True})
                refresh_blueprint_phase(state, ruc)
                snapshot_locked(root, state, ruc_id, "RUC 自动进入 test（全部会签通过）")
                refresh_all_dependency_states(root, state)
                # 自动退役 implementation 角色
                agent_id = ruc.get("agent_instance_id")
                if agent_id and agent_id in state.get("agents", {}):
                    state["agents"][agent_id]["status"] = "retired"
                    append_event(root, state, "agent_retired", {"agent_id": agent_id, "ruc_id": ruc_id, "role": ruc.get("role"), "reason": "auto:ruc_entered_test"})
        # 自动退役无后续工作的共享审查角色
        _auto_retire_shared_if_no_remaining_work(root, state, reviewer)
        append_event(root, state, "ruc_reviewed", {"ruc_id": ruc_id, "kind": kind, "decision": decision})
        return ruc


def submit_test_result(root: Path, ruc_id: str, tester_agent_id: str, decision: str, evidence: str, defects: list[dict[str, str]] | None = None) -> dict[str, Any]:
    """Attach the Tester-owned report required before a verification RUC can close."""
    if decision not in {"passed", "failed", "blocked"}:
        raise ValueError("invalid test decision")
    defect_items = defects or []
    with locked_state(root) as state:
        ruc = state["rucs"][ruc_id]
        agent = state["agents"].get(tester_agent_id)
        if ruc.get("ruc_kind") != "test_execution" or ruc["status"] != "running":
            raise ValueError("test result requires a running test_execution RUC")
        if not agent or agent["ruc_id"] != ruc_id or agent["role"] != "tester":
            raise ValueError("only the bound Tester may submit a test result")
        if decision == "passed" and defect_items:
            raise ValueError("passed test result cannot contain open defects")
        report = evidence_path(root, evidence)
        covered = set(ruc.get("covered_ruc_ids", []))
        if decision in {"failed", "blocked"} and not defect_items:
            raise ValueError("failed or blocked test result requires routed defects")
        defect_ids: list[str] = []
        for defect in defect_items:
            defect_id, owner_ruc_id = defect.get("id"), defect.get("owner_ruc_id")
            if not defect_id or owner_ruc_id not in covered:
                raise ValueError("each defect must identify a covered original implementation RUC")
            owner = state["rucs"][owner_ruc_id]
            if owner.get("ruc_kind") != "implementation" or not owner.get("agent_instance_id"):
                raise ValueError("defect owner must be an active original Formal Agent RUC")
            item = {"id": defect_id, "test_ruc_id": ruc_id, "owner_ruc_id": owner_ruc_id, "owner_agent_id": owner["agent_instance_id"], "evidence": str(report), "status": "open", "at": now()}
            state["defects"][defect_id] = item
            defect_ids.append(defect_id)
            owner["status"] = "running"
            owner["reviews"] = {}
            append_event(root, state, "defect_routed_to_original_owner", item)
        if decision == "passed":
            for owner_ruc_id in covered:
                owner = state["rucs"][owner_ruc_id]
                if owner["status"] != "test":
                    raise ValueError("all covered implementation RUCs must be test-ready before test pass")
                owner["status"] = "done"
                refresh_blueprint_phase(state, owner)
        ruc["test_result"] = {
            "tester": tester_agent_id, "decision": decision, "evidence": str(report),
            "defect_ids": defect_ids, "at": now(),
        }
        append_event(root, state, "test_result_submitted", {"ruc_id": ruc_id, "decision": decision, "defect_ids": defect_ids})
        refresh_all_dependency_states(root, state)
        return ruc


def submit_ruc_result(root: Path, ruc_id: str, owner_agent_id: str, evidence: str) -> dict[str, Any]:
    """Record the required evidence for a completed design, test-design or delivery RUC."""
    with locked_state(root) as state:
        ruc = state["rucs"].get(ruc_id)
        agent = state["agents"].get(owner_agent_id)
        if not ruc or ruc.get("ruc_kind") not in {"design", "test_design", "delivery"} or ruc.get("status") != "running":
            raise ValueError("result submission requires a running design, test_design or delivery RUC")
        if not agent or agent.get("ruc_id") != ruc_id or ruc.get("agent_instance_id") != owner_agent_id:
            raise ValueError("only the original bound Owner may submit this RUC result")
        report = evidence_path(root, evidence)
        previous = state["ruc_results"].get(ruc_id)
        item = {"ruc_id": ruc_id, "owner_agent_id": owner_agent_id, "revision": (previous or {}).get("revision", 0) + 1,
                "evidence": str(report), "hash": digest(report.read_bytes()), "at": now()}
        state["ruc_results"][ruc_id] = item
        append_event(root, state, "ruc_result_submitted", item)
        snapshot_locked(root, state, ruc_id, f"RUC 结果第 {item['revision']} 版已提交", [str(report)])
        return item


def reserve_role(root: Path, ruc_id: str, role: str, session_id: str) -> dict[str, Any]:
    expected = profile(role)
    with locked_state(root) as state:
        if not team_is_active(state): raise ValueError("a registered TeamCreate receipt is required before role reservation")
        ruc = state["rucs"][ruc_id]
        if role != ruc["role"]: raise ValueError("reserved role must match the RUC Owner")
        if ruc.get("ruc_kind") == "implementation":
            confirmation = state.get("user_confirmations", {}).get("ruc_dispatch")
            if not confirmation or ruc_id not in confirmation.get("ruc_ids", []) or ruc["status"] != "approved":
                raise ValueError("approved implementation RUC batch requires matching user ruc_dispatch confirmation before dispatch")
        if ruc.get("agent_instance_id"):
            raise ValueError("the original Formal Agent is already bound to this RUC; replacement is forbidden")
        require_role_instantiation_confirmation(state, ruc_id, role, shared=False)
        active = [x for x in state["reservations"].values() if x["ruc_id"] == ruc_id and x["role"] == role and x["status"] in {"reserved", "bound"}]
        if active: raise ValueError("active role reservation already exists")
        item = {"id": f"RSV-{len(state['reservations']) + 1:04d}", "ruc_id": ruc_id, "role": role, "session_id": session_id, "cc_agent_type": expected["cc_agent_type"], "profile_hash": digest(expected), "status": "reserved", "contract_hash": None, "iteration": state["project"]["current_iteration"]}
        state["reservations"][item["id"]] = item
        state["role_instantiation_confirmations"][role_instantiation_key(ruc_id, role, False)].update({
            "status": "reserved", "reservation_id": item["id"], "reserved_at": now(),
        })
        append_event(root, state, "role_reserved", item)
        return item


def revert_partial_prepare(root: Path, ruc_id: str, role: str) -> dict[str, Any]:
    """清理 prepare-member 中途失败残留在 state 中的半残记录。

    prepare-member 四个步骤（confirm → reserve → contract → context）不是一个原子事务。
    如果 reserve_role、create_skill_contract 成功后 context_prepare 失败，
    下次重试时旧的 reservation 会阻塞 reserve_role。
    本函数在准备前清理这些残留，让用户无需手动编辑 state.json。
    """
    with locked_state(root) as state:
        cleaned: dict[str, Any] = {"reservations": [], "contracts": [], "confirmation_reset": False}

        # 1. 清理该 RUC 中无 Agent 绑定的半残 reservation
        for rid, res in list(state["reservations"].items()):
            if res.get("ruc_id") == ruc_id and res.get("role") == role and res.get("status") in {"reserved",} and not res.get("agent_instance_id"):
                del state["reservations"][rid]
                cleaned["reservations"].append(rid)

        # 2. 清理该 RUC 中未被 ACK 的 skill contract
        for cid, cont in list(state.get("skill_contracts", {}).items()):
            if cont.get("ruc_id") == ruc_id and not cont.get("acks"):
                del state["skill_contracts"][cid]
                cleaned["contracts"].append(cid)

        # 3. 将 role_instantiation_confirmation 状态从 "reserved" 退回 "confirmed"
        key = role_instantiation_key(ruc_id, role, False)
        confirmation = state["role_instantiation_confirmations"].get(key)
        if confirmation and confirmation.get("status") == "reserved":
            confirmation["status"] = "confirmed"
            confirmation.pop("reservation_id", None)
            confirmation.pop("reserved_at", None)
            cleaned["confirmation_reset"] = True

        if not cleaned["reservations"] and not cleaned["contracts"] and not cleaned["confirmation_reset"]:
            return {"action": "nothing_to_clean", **cleaned}

        if cleaned["reservations"] or cleaned["contracts"]:
            append_event(root, state, "partial_prepare_reverted",
                         {"ruc_id": ruc_id, **cleaned})

        append_event(root, state, "partial_prepare_checked",
                     {"ruc_id": ruc_id, "cleaned": bool(cleaned["reservations"] or cleaned["contracts"] or cleaned["confirmation_reset"])})
        return {"action": "cleaned", **cleaned}


def create_skill_contract(root: Path, ruc_id: str, reservation_id: str, conditions: list[str]) -> dict[str, Any]:
    with locked_state(root) as state:
        reservation = state["reservations"].get(reservation_id)
        if not reservation or reservation["ruc_id"] != ruc_id or reservation["status"] != "reserved": raise ValueError("active reservation required")
        spec = profile(reservation["role"]); wanted = list(spec.get("skills", []))
        wanted += [name for trigger, name in spec.get("conditional_skills", {}).items() if trigger in conditions]
        declared_paths = spec.get("skill_paths", {})
        skills = [
            {
                "name": name,
                "path": str(resolve_skill(root, name, declared_paths.get(name))),
                "hash": digest(resolve_skill(root, name, declared_paths.get(name)).read_bytes()),
                "sections": [],
            }
            for name in wanted
        ]
        contract = {"id": f"SC-{len(state['skill_contracts']) + 1:04d}", "ruc_id": ruc_id, "reservation_id": reservation_id, "skills": skills, "conditions": conditions, "acks": {}, "created_at": now()}
        contract["hash"] = digest({key: value for key, value in contract.items() if key not in {"acks", "created_at"}})
        state["skill_contracts"][contract["id"]] = contract; reservation["contract_hash"] = contract["hash"]
        append_event(root, state, "skill_contract_created", {"ruc_id": ruc_id, "contract_id": contract["id"], "skills": wanted})
        return contract


def bind_agent(root: Path, reservation_id: str, agent_instance_id: str, cc_agent_type: str, session_id: str) -> dict[str, Any]:
    with locked_state(root) as state:
        if not team_is_active(state): raise ValueError("a registered TeamCreate receipt is required before Agent binding")
        required_agent_creation_receipt(state, reservation_id, agent_instance_id, cc_agent_type, session_id, shared=False)
        item = state["reservations"].get(reservation_id)
        if not item or item["status"] != "reserved": raise ValueError("active reservation required")
        if item["cc_agent_type"] != cc_agent_type: raise ValueError("wrong plugin agent type")
        ruc = state["rucs"][item["ruc_id"]]
        if ruc.get("agent_instance_id"):
            raise ValueError("the original Formal Agent is already bound to this RUC; replacement is forbidden")
        if agent_instance_id in state["agents"]:
            raise ValueError("Formal Agent instance is already registered")
        item["status"] = "bound"; item["agent_instance_id"] = agent_instance_id
        state["agents"][agent_instance_id] = {"reservation_id": reservation_id, "ruc_id": item["ruc_id"], "role": item["role"], "session_id": session_id, "cc_agent_type": cc_agent_type, "status": "idle", "last_event_at": now(), "iteration": item["iteration"]}
        ruc["role"] = item["role"]; ruc["agent_instance_id"] = agent_instance_id; ruc["session_id"] = session_id
        state["role_instantiation_confirmations"][role_instantiation_key(item["ruc_id"], item["role"], False)].update({
            "status": "bound", "agent_instance_id": agent_instance_id, "bound_at": now(),
        })
        append_event(root, state, "agent_bound", {"reservation_id": reservation_id, "agent_instance_id": agent_instance_id})
        return ruc


def scope_is_within(parent_scopes: list[str], child_scopes: list[str]) -> bool:
    if not child_scopes: return False
    parent_paths = [Path(item) for item in parent_scopes]
    for child in (Path(item) for item in child_scopes):
        if child.is_absolute(): return False
        if not any(child == parent or parent in child.parents for parent in parent_paths): return False
    return True


def reserve_subagent(root: Path, ruc_id: str, parent_agent_id: str, task_id: str, write_scope: list[str]) -> dict[str, Any]:
    """Reserve one disposable SubAgent for an approved implementation Task."""
    with locked_state(root) as state:
        parent = state["agents"].get(parent_agent_id)
        ruc = state["rucs"].get(ruc_id)
        if not parent or not ruc or parent["ruc_id"] != ruc_id: raise ValueError("bound Formal Agent is required")
        if parent["role"] not in {"backend", "frontend"} or ruc["role"] != parent["role"]: raise ValueError("only the RUC Formal Agent may reserve a SubAgent")
        if ruc["status"] != "running": raise ValueError("SubAgent requires a running implementation RUC")
        plan = state["plans"].get(ruc.get("plan_id") or "")
        if not plan or plan.get("status") != "approved" or task_id not in plan["cc_task_ids"]: raise ValueError("SubAgent Task must belong to an approved Execution Plan")
        if not scope_is_within(ruc["write_scope"], write_scope): raise ValueError("SubAgent scope exceeds the RUC write_scope")
        active_count = sum(1 for sa in state["subagents"].values() if sa["parent_agent_id"] == parent_agent_id and sa["status"] in {"reserved", "running"})
        if active_count >= 2: raise ValueError("maximum 2 concurrent SubAgents per Formal Agent")
        item = {
            "id": f"SA-{len(state['subagents']) + 1:04d}", "ruc_id": ruc_id,
            "parent_agent_id": parent_agent_id, "task_id": task_id, "write_scope": write_scope,
            "status": "reserved", "agent_instance_id": None, "created_at": now(),
        }
        state["subagents"][item["id"]] = item
        append_event(root, state, "subagent_reserved", {key: item[key] for key in ("id", "ruc_id", "parent_agent_id", "task_id")})
        return item


def bind_subagent(root: Path, subagent_id: str, agent_instance_id: str) -> dict[str, Any]:
    with locked_state(root) as state:
        item = state["subagents"].get(subagent_id)
        if not item or item["status"] != "reserved": raise ValueError("active SubAgent reservation is required")
        item.update({"status": "running", "agent_instance_id": agent_instance_id, "bound_at": now()})
        append_event(root, state, "subagent_bound", {"id": subagent_id, "agent_instance_id": agent_instance_id})
        return item


def complete_subagent(root: Path, subagent_id: str, agent_instance_id: str, evidence: str) -> dict[str, Any]:
    with locked_state(root) as state:
        item = state["subagents"].get(subagent_id)
        if not item or item["status"] != "running" or item["agent_instance_id"] != agent_instance_id: raise ValueError("bound running SubAgent is required")
        item.update({"status": "completed", "evidence": evidence, "completed_at": now()})
        append_event(root, state, "subagent_completed", {"id": subagent_id, "ruc_id": item["ruc_id"], "evidence": evidence})
        return item


def skill_ack(root: Path, contract_id: str, agent_instance_id: str, skill_name: str, path: str, sections: list[str]) -> dict[str, Any]:
    with locked_state(root) as state:
        contract = state["skill_contracts"][contract_id]; agent = state["agents"].get(agent_instance_id)
        if not agent or agent["ruc_id"] != contract["ruc_id"]: raise ValueError("agent is not bound to contract RUC")
        item = next((x for x in contract["skills"] if x["name"] == skill_name), None)
        if item is None: raise ValueError("skill is not in contract")
        material = Path(path).expanduser().resolve()
        if not material.is_file(): raise ValueError("acknowledged Skill path does not exist")
        if str(material) != item["path"] or digest(material.read_bytes()) != item["hash"]: raise ValueError("acknowledged Skill path or hash drifted")
        item["sections"] = sections
        contract["acks"][skill_name] = {"agent_instance_id": agent_instance_id, "at": now()}
        append_event(root, state, "skill_acknowledged", {"contract_id": contract_id, "skill": skill_name})
        return contract


def contract_complete(contract: dict[str, Any]) -> bool:
    return all(item["name"] in contract["acks"] and item["path"] and item["hash"] for item in contract["skills"])


def allowed_transitions(ruc: dict[str, Any]) -> dict[str, set[str]]:
    """Implementation has a review loop; design, verification and delivery do not."""
    if ruc.get("ruc_kind") in {"design", "test_design", "test_execution", "delivery"}:
        return FINAL_DELIVERY_TRANSITIONS
    return RUC_TRANSITIONS


def refresh_blueprint_phase(state: dict[str, Any], ruc: dict[str, Any]) -> None:
    key = ruc.get("blueprint_key")
    if not key:
        return
    item = state["blueprint"]["rucs"][key]
    ruc_ids = item.get("ruc_ids", [])
    if ruc.get("ruc_kind") == "implementation" and ruc_ids and all(
        state["rucs"][ruc_id]["status"] == "test" for ruc_id in ruc_ids
    ):
        item["status"] = "test_ready"
    elif ruc_ids and all(state["rucs"][ruc_id]["status"] == "done" for ruc_id in ruc_ids):
        item["status"] = "done"


def transition_ruc(root: Path, ruc_id: str, target: str) -> dict[str, Any]:
    with locked_state(root) as state:
        ruc = state["rucs"][ruc_id]
        if target not in allowed_transitions(ruc).get(ruc["status"], set()): raise ValueError("illegal RUC transition")
        if target == "running":
            agent_id = ruc.get("agent_instance_id")
            reservation = next((x for x in state["reservations"].values() if x.get("agent_instance_id") == agent_id), None)
            contract = next((x for x in state["skill_contracts"].values() if x["ruc_id"] == ruc_id), None)
            if not reservation or not contract or not contract_complete(contract): raise ValueError("bound agent and complete Skill Contract required")
            card = state["contexts"].get(ruc_id)
            if not card or agent_id not in card.get("acks", {}):
                raise ValueError("bound agent Context Card acknowledgement required")
            require_assignment_handshake(state, ruc_id, agent_id)
            if ruc["role"] in {"backend", "frontend"}:
                plan = state["plans"].get(ruc.get("plan_id") or "")
                if not plan or plan.get("status") != "approved": raise ValueError("approved Execution Plan required")
        if target == "test":
            if ruc.get("ruc_kind") == "implementation" and ruc_id not in state.get("rurs", {}):
                raise ValueError("a submitted RUR is required before implementation can enter test")
            missing = [k for k in ruc.get("required_reviews", [])
                       if k not in ruc.get("reviews", {})
                       or ruc["reviews"][k].get("decision") != "approved"]
            if missing: raise ValueError(f"会签未全部通过，缺少: {', '.join(missing)}")
        if target == "done" and ruc.get("ruc_kind") == "test_execution":
            result = ruc.get("test_result")
            if not result or result.get("decision") != "passed":
                raise ValueError("passed Tester test report is required before closing a test RUC")
        if target == "done" and ruc.get("ruc_kind") in {"design", "test_design", "delivery"} and ruc_id not in state.get("ruc_results", {}):
            raise ValueError("submitted owner result evidence is required before closing this RUC")
        ruc["status"] = target; append_event(root, state, "ruc_transitioned", {"ruc_id": ruc_id, "status": target})
        refresh_blueprint_phase(state, ruc)
        snapshot_locked(root, state, ruc_id, f"RUC 状态切换为 {target}")
        refresh_all_dependency_states(root, state)
        # 自动退役：implementation 进入 test 时退出 Formal Agent
        if target == "test" and ruc.get("ruc_kind") == "implementation":
            agent_id = ruc.get("agent_instance_id")
            if agent_id and agent_id in state.get("agents", {}):
                state["agents"][agent_id]["status"] = "retired"
                append_event(root, state, "agent_retired", {"agent_id": agent_id, "ruc_id": ruc_id, "role": ruc.get("role"), "reason": "auto:ruc_entered_test"})
        # 自动退役：design/delivery/test 进入 done 时退出 Formal Agent
        if target == "done" and ruc.get("ruc_kind") in {"design", "test_design", "delivery", "test_execution"}:
            agent_id = ruc.get("agent_instance_id")
            if agent_id and agent_id in state.get("agents", {}):
                state["agents"][agent_id]["status"] = "retired"
                append_event(root, state, "agent_retired", {"agent_id": agent_id, "ruc_id": ruc_id, "role": ruc.get("role"), "reason": "auto:ruc_done"})
        return ruc


def recover_session(root: Path) -> dict[str, Any]:
    """Mark agents from a dead session as lost and reset running RUCs to approved for re-instance."""
    with locked_state(root) as state:
        lost_agents: list[str] = []
        reset_rucs: list[str] = []
        for agent_id, agent in list(state.get("agents", {}).items()):
            if agent.get("status") in ("retired", "lost"):
                continue
            agent["status"] = "lost"
            lost_agents.append(agent_id)
        for ruc_id, ruc in list(state.get("rucs", {}).items()):
            agent_id = ruc.get("agent_instance_id") or ""
            if ruc.get("status") == "running" and agent_id in state.get("agents", {}) and state["agents"][agent_id].get("status") == "lost":
                for pid in [ruc.get("plan_id", "")]:
                    if pid and pid in state.get("plans", {}):
                        del state["plans"][pid]
                ruc["agent_instance_id"] = None
                ruc["session_id"] = None
                ruc["plan_id"] = None
                ruc["pending_handshake_id"] = None
                ruc["reviews"] = {}
                ruc["status"] = "approved"
                reset_rucs.append(ruc_id)
            elif agent_id and state.get("agents", {}).get(agent_id, {}).get("status") == "lost":
                ruc["agent_instance_id"] = None
                ruc["session_id"] = None
        for rid in list(state.get("reservations", {}).keys()):
            item = state["reservations"][rid]
            if item.get("status") in ("reserved", "bound") and item.get("agent_instance_id") in lost_agents:
                del state["reservations"][rid]
        for cid in list(state.get("skill_contracts", {}).keys()):
            item = state["skill_contracts"][cid]
            if item.get("ruc_id") in reset_rucs:
                del state["skill_contracts"][cid]
        for lid in list(state.get("liveness_handshakes", {}).keys()):
            item = state["liveness_handshakes"][lid]
            if item.get("agent_instance_id") in lost_agents:
                del state["liveness_handshakes"][lid]
        for cid in list(state.get("contexts", {}).keys()):
            item = state["contexts"][cid]
            if any(aid in item.get("acks", {}) for aid in lost_agents):
                state["contexts"][cid]["acks"] = {k: v for k, v in item.get("acks", {}).items() if k not in lost_agents}
        for sid in list(state.get("shared_agents", {}).keys()):
            item = state["shared_agents"][sid]
            if item.get("status") not in ("retired", "lost"):
                item["status"] = "lost"
                lost_agents.append(sid)
        append_event(root, state, "session_recovered", {"lost_agents": len(lost_agents), "reset_rucs": reset_rucs})
        return {"lost_agents": lost_agents, "reset_rucs": reset_rucs, "ok": True}


def submit_plan(root: Path, ruc_id: str, plan_id: str, cc_task_ids: list[str], owner_agent_id: str, evidence: str, task_dependencies: dict[str, list[dict[str, str]]] | None = None) -> dict[str, Any]:
    with locked_state(root) as state:
        if plan_id in state["plans"]: raise ValueError("duplicate plan")
        ruc = state["rucs"][ruc_id]
        if ruc["role"] not in {"backend", "frontend"}: raise ValueError("Execution Plan is only required for implementation RUCs")
        agent = state["agents"].get(owner_agent_id)
        if not agent or agent["ruc_id"] != ruc_id or owner_agent_id != ruc.get("agent_instance_id"):
            raise ValueError("only the original bound Formal Agent may submit an Execution Plan")
        if not cc_task_ids or len(cc_task_ids) != len(set(cc_task_ids)):
            raise ValueError("Execution Plan requires unique task references")
        plan_file = evidence_path(root, evidence)
        normalized_dependencies = normalize_plan_task_dependencies(state, ruc, cc_task_ids, task_dependencies)
        plan = {"id": plan_id, "ruc_id": ruc_id, "owner_agent_id": owner_agent_id, "revision": 1, "status": "submitted", "evidence": str(plan_file), "evidence_hash": digest(plan_file.read_bytes()), "cc_task_ids": list(cc_task_ids), "task_refs": list(cc_task_ids), "task_dependencies": normalized_dependencies, "task_states": {task_ref: "ready" for task_ref in cc_task_ids}, "submitted_at": now()}
        state["plans"][plan_id] = plan; ruc["plan_id"] = plan_id
        for task_id in cc_task_ids: state["execution"]["cc_task_bindings"][task_id] = {"ruc_id": ruc_id, "plan_id": plan_id, "last_status": "pending"}
        append_event(root, state, "plan_submitted", {"ruc_id": ruc_id, "plan_id": plan_id, "evidence": str(plan_file), "cc_task_ids": cc_task_ids}); snapshot_locked(root, state, ruc_id, f"Execution Plan {plan_id} 已提交", [str(plan_file)])
        return plan


def approve_plan(root: Path, plan_id: str, approver_agent_id: str) -> dict[str, Any]:
    with locked_state(root) as state:
        approver = state["shared_agents"].get(approver_agent_id)
        if not approver or approver["role"] != "ruc-planner":
            raise ValueError("Execution Plan must be approved by a registered ruc-planner instance")
        plan = state["plans"][plan_id]
        if approver.get("current_ruc_id") != plan["ruc_id"] or approver.get("status") != "reviewing":
            raise ValueError("RUC Planner requires an acknowledged Context Card and explicit Runtime assignment")
        if plan["status"] != "submitted": raise ValueError("only submitted plan can be approved")
        plan_file = Path(plan.get("evidence", ""))
        if not plan_file.is_file() or digest(plan_file.read_bytes()) != plan.get("evidence_hash"):
            raise ValueError("Execution Plan evidence is missing or drifted")
        plan.update({"status": "approved", "approved_by": approver_agent_id, "approved_role": "ruc-planner", "approved_at": now()})
        append_event(root, state, "plan_approved", {"plan_id": plan_id, "approver": approver_agent_id}); snapshot_locked(root, state, plan["ruc_id"], f"Execution Plan {plan_id} 已批准")
        refresh_plan_dependency_state(root, state, plan)
        return plan


def register_cc_task(root: Path, plan_id: str, task_ref: str, cc_task_id: str) -> dict[str, Any]:
    """Bind the task ID generated by Claude Code to an already approved Plan task reference."""
    with locked_state(root) as state:
        plan = state["plans"].get(plan_id)
        task_refs = (plan or {}).get("task_refs", (plan or {}).get("cc_task_ids", []))
        if not plan or plan["status"] != "approved" or task_ref not in task_refs:
            raise ValueError("TaskCreate requires an approved Plan task reference")
        if plan.get("task_states", {}).get(task_ref, "ready") != "ready":
            raise ValueError("TaskCreate is blocked by an unresolved upstream RUC dependency")
        if cc_task_id in state["execution"]["cc_task_bindings"]:
            return state["execution"]["cc_task_bindings"][cc_task_id]
        binding = state["execution"]["cc_task_bindings"].pop(task_ref, None)
        if not binding:
            raise ValueError("Plan task reference is not available for binding")
        binding.update({"task_ref": task_ref, "last_status": "pending", "created_at": now()})
        state["execution"]["cc_task_bindings"][cc_task_id] = binding
        plan["cc_task_ids"] = [cc_task_id if item == task_ref else item for item in plan["cc_task_ids"]]
        append_event(root, state, "cc_task_bound_to_approved_plan", {"plan_id": plan_id, "task_ref": task_ref, "cc_task_id": cc_task_id})
        return binding


def cc_task_event(root: Path, task_id: str, status: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    with locked_state(root) as state:
        binding = state["execution"]["cc_task_bindings"].get(task_id)
        if not binding: return {"ignored": True, "reason": "non-vibe CC task"}
        binding["last_status"] = status; binding["updated_at"] = now()
        append_event(root, state, "cc_task_status_observed", {"task_id": task_id, "status": status, "payload": payload or {}})
        plan_id = binding.get("plan_id")
        plan = state["plans"].get(plan_id or "")
        task_ref = binding.get("task_ref", task_id)
        if plan and status == "completed":
            plan.setdefault("task_states", {})[task_ref] = "completed"
            refresh_plan_dependency_state(root, state, plan)
        if status == "completed":
            snapshot_locked(root, state, binding["ruc_id"], f"CC Task {task_id} 已完成", [task_id])
            if plan_id:
                if plan and plan["status"] == "approved":
                    ruc = state["rucs"].get(binding["ruc_id"])
                    if ruc and ruc["status"] == "running":
                        if all_plan_tasks_completed(state, ruc):
                            snapshot_locked(root, state, binding["ruc_id"], "所有 Plan Task 完成，等待原 Formal Agent 提交 RUR")
        return binding


def context_source(value: str) -> dict[str, str]:
    """Normalize `/absolute/path#heading:<title>` or `/absolute/path#lines:<start>-<end>`."""
    raw_path, separator, locator = value.partition("#")
    path = Path(raw_path).expanduser()
    if not path.is_absolute() or not path.is_file():
        raise ValueError("Context material must be an existing absolute file path")
    if not separator or not locator.strip():
        raise ValueError("Context material must include a precise #heading:<title> or #lines:<start>-<end> locator")
    return {"path": str(path.resolve()), "locator": locator.strip()}


def context_token_estimate(text: str) -> int:
    """Conservative cross-language estimate: one Unicode character consumes at most one token."""
    return max(1, len(text))


def material_excerpt(source: dict[str, str], policy: dict[str, Any]) -> dict[str, Any]:
    path = Path(source["path"])
    if path.stat().st_size > policy["max_source_file_bytes"]:
        raise ValueError("Context material exceeds the maximum readable source size; prepare a smaller excerpt first")
    raw = path.read_bytes()
    if b"\0" in raw:
        raise ValueError("Context material must be a UTF-8 text file; convert binary documents to a Markdown excerpt first")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("Context material must be UTF-8 text; convert it to a Markdown excerpt first") from exc
    lines = text.splitlines()
    locator = source["locator"]
    line_match = re.fullmatch(r"(?:lines:|L)(\d+)-(\d+)", locator, re.IGNORECASE)
    if line_match:
        start, end = (int(value) for value in line_match.groups())
        if start < 1 or end < start or end > len(lines):
            raise ValueError("Context line locator is outside the material")
        excerpt = "\n".join(lines[start - 1:end])
        resolved_locator = f"lines:{start}-{end}"
    else:
        title = locator.removeprefix("heading:").strip()
        target = next((index for index, line in enumerate(lines) if re.fullmatch(r"\s*#{1,6}\s+" + re.escape(title) + r"\s*#*\s*", line)), None)
        if target is None:
            raise ValueError("Context heading locator does not exist in the material")
        level = len(lines[target]) - len(lines[target].lstrip("#"))
        end = next((index for index in range(target + 1, len(lines)) if re.match(rf"\s*#{{1,{level}}}\s+", lines[index])), len(lines))
        excerpt = "\n".join(lines[target:end])
        resolved_locator = f"heading:{title}"
    estimate = context_token_estimate(excerpt)
    if estimate > policy["max_excerpt_tokens_per_source"]:
        raise ValueError("Context excerpt exceeds the per-source budget; narrow the locator")
    return {**source, "locator": resolved_locator, "excerpt": excerpt, "excerpt_hash": digest(excerpt), "excerpt_tokens": estimate, "source_hash": digest(raw)}


def render_context_card(card: dict[str, Any]) -> str:
    lines = [f"# Context Card {card['id']}", "", f"- RUC：{card['ruc_id']}", f"- 预算：{card['estimate_tokens']} / {card['budget_tokens']}（保守字符 Token 估算）", ""]
    for label, sources in (("必需材料", card["required"]), ("可选材料", card["optional"])):
        lines.extend([f"## {label}", ""])
        for index, source in enumerate(sources, start=1):
            lines.extend([f"### {index}. {source['path']}#{source['locator']}", "", source["excerpt"], ""])
    return "\n".join(lines).rstrip() + "\n"


def _role_template_references(role: str) -> list[str]:
    """Return template file references for a role, auto-injected into Context Card optional materials."""
    frozen = plugin_root() / "assets/frozen"
    cards = frozen / "Templates/Cards"
    lifecycle = frozen / "Templates/Lifecycle"
    iteration = frozen / "Templates/Iteration/迭代模板"
    iteration_end = frozen / "Templates/Iteration/迭代结束阶段模板"
    runtime_tmpl = frozen / "Runtime Internal Templates"
    ruc_tmpl = frozen / "Templates/Responsibility Unit"

    # H1 headings for accurate locator matching
    h1_overrides = {
        "完成回执": "完成回执",
        "RUC Result 声明": "RUC Result 声明",
        "Responsibility Unit Result（RUR）": "Responsibility Unit Result（RUR）",
        "Execution Plan": "Execution Plan",
        "审查报告": "审查报告",
        "测试报告": "测试报告",
        "缺陷通知": "缺陷通知",
        "审查结果通知": "审查结果通知",
        "Execution Plan 审批意见": "Execution Plan 审批意见",
        "Responsibility Unit Contract（RUC）模板": "Responsibility Unit Contract（RUC）",
        "下一轮输入索引": "下一轮输入索引",
        "迭代总结（Iteration Summary）": "迭代总结（Iteration Summary）",
    }

    def template_ref(path: Path) -> str:
        stem = h1_overrides.get(path.stem, path.stem)
        return str(path) + f"#heading:{stem}"

    common = [template_ref(cards / "完成回执.md")]

    role_templates: dict[str, list[Path]] = {
        "product-manager": [cards / "RUC Result 声明.md"],
        "architect": [cards / "RUC Result 声明.md"],
        "backend": [lifecycle / "Responsibility Unit Result（RUR）.md", runtime_tmpl / "Execution Plan.md"],
        "frontend": [lifecycle / "Responsibility Unit Result（RUR）.md", runtime_tmpl / "Execution Plan.md"],
        "tester": [lifecycle / "Test Report.md", cards / "缺陷通知.md"],
        "code-reviewer": [lifecycle / "Review Report.md", cards / "审查结果通知.md"],
        "backend-architect-reviewer": [lifecycle / "Review Report.md", cards / "审查结果通知.md"],
        "frontend-architect-reviewer": [lifecycle / "Review Report.md", cards / "审查结果通知.md"],
        "ruc-planner": [runtime_tmpl / "Plan Review.md", ruc_tmpl / "Responsibility Unit Contract（RUC）模板.md"],
        "technical-writer": [cards / "RUC Result 声明.md", iteration_end / "下一轮输入索引.md", iteration / "迭代总结（Iteration Summary）.md"],
    }
    return common + [template_ref(p) for p in role_templates.get(role, [])]


def context_prepare(root: Path, ruc_id: str, required: list[str], optional: list[str], context_window: int | None = None) -> dict[str, Any]:
    policy = load_config("context_policy.json")
    if not required:
        raise ValueError("Context Card requires at least one required material")
    # Auto-inject role-specific template references so members must read them as part of Context Card ACK
    state_pre = json.loads(state_path(root).read_text(encoding="utf-8"))
    role = (state_pre.get("rucs", {}).get(ruc_id) or {}).get("role", "")
    template_refs = _role_template_references(role)
    optional = list(template_refs) + optional
    # Exclude injected templates from the limit check
    if len(required) > policy["max_required_sources"]: raise ValueError("too many required context sources")
    if len(optional) - len(template_refs) > policy["max_optional_references"]: raise ValueError("too many optional context sources")
    window = context_window or policy["default_context_window_tokens"]
    budget = int(window * policy["max_input_window_ratio"] * policy["max_card_budget_ratio"])
    required_sources = [material_excerpt(context_source(item), policy) for item in required]
    optional_sources = [material_excerpt(context_source(item), policy) for item in optional]
    identities = [(item["path"], item["locator"]) for item in required_sources + optional_sources]
    if len(identities) != len(set(identities)):
        raise ValueError("Context Card cannot repeat the same material locator")
    estimate = sum(item["excerpt_tokens"] for item in required_sources + optional_sources)
    if estimate > budget: raise ValueError("context excerpts exceed the conservative budget")
    with locked_state(root) as state:
        if ruc_id not in state["rucs"]: raise ValueError("unknown RUC")
        card = {"id": f"CC-{len(state['contexts']) + 1:04d}", "ruc_id": ruc_id, "required": required_sources, "optional": optional_sources, "budget_tokens": budget, "estimate_tokens": estimate, "created_at": now()}
        content = render_context_card(card)
        path = root.resolve() / ".vibe-coding/context/cards" / f"{card['id']}.md"
        atomic_text(path, content)
        card["path"] = str(path); card["content_hash"] = digest(content); card["hash"] = digest({key: value for key, value in card.items() if key != "hash"})
        state["contexts"][ruc_id] = card
        append_event(root, state, "context_replaced", {"ruc_id": ruc_id, "card_id": card["id"], "path": card["path"], "hash": card["hash"], "estimate_tokens": estimate})
        return card


def context_ack(root: Path, ruc_id: str, agent_instance_id: str, card_hash: str) -> dict[str, Any]:
    policy = load_config("context_policy.json")
    with locked_state(root) as state:
        card = state["contexts"].get(ruc_id); agent = state["agents"].get(agent_instance_id)
        if not card or not agent or agent["ruc_id"] != ruc_id or card["hash"] != card_hash: raise ValueError("invalid Context Card acknowledgement")
        path = Path(card.get("path", ""))
        if not path.is_file() or digest(path.read_text(encoding="utf-8")) != card.get("content_hash"):
            raise ValueError("Context Card file is missing or drifted; regenerate it before acknowledgement")
        for source in card["required"] + card["optional"]:
            current = material_excerpt({"path": source["path"], "locator": source["locator"]}, policy)
            if current["source_hash"] != source["source_hash"] or current["excerpt_hash"] != source["excerpt_hash"]:
                raise ValueError("Context material drifted; regenerate the Context Card before acknowledgement")
        card.setdefault("acks", {})[agent_instance_id] = now(); append_event(root, state, "context_acknowledged", {"ruc_id": ruc_id, "agent": agent_instance_id, "card_path": card["path"]})
        return card


def registered_member_for_ruc(state: dict[str, Any], agent_instance_id: str, ruc_id: str) -> bool:
    """Whether a concrete, existing V4 member can receive this RUC's messages."""
    formal = state["agents"].get(agent_instance_id)
    if formal:
        return formal.get("ruc_id") == ruc_id
    shared = state["shared_agents"].get(agent_instance_id)
    return bool(shared)


def require_assignment_handshake(state: dict[str, Any], ruc_id: str, agent_instance_id: str) -> dict[str, Any]:
    formal = state.get("agents", {}).get(agent_instance_id)
    shared = state.get("shared_agents", {}).get(agent_instance_id)
    handshake_id = (state["rucs"].get(ruc_id, {}) if formal else (shared or {})).get("pending_handshake_id")
    item = state.get("liveness_handshakes", {}).get(handshake_id or "")
    if not item or item.get("ruc_id") != ruc_id or item.get("agent_instance_id") != agent_instance_id or item.get("status") != "online":
        raise ValueError("agent must confirm online via liveness_online before work starts — prevents blind agent dispatch")
    return item


def record_critical_message(root: Path, message_id: str, ruc_id: str, sender: str, recipient: str, kind: str, handshake_id: str | None = None) -> dict[str, Any]:
    with locked_state(root) as state:
        if ruc_id not in state["rucs"]:
            raise ValueError("critical message refers to an unknown RUC")
        if not sender or not recipient:
            raise ValueError("critical message requires sender and recipient")
        lead_id = state.get("team", {}).get("lead_id") or "lead"
        known_recipients = {lead_id, *state["agents"], *state["shared_agents"]}
        if recipient not in known_recipients:
            raise ValueError("critical message recipient is not a registered V4 member")
        previous = state["messages"].get(message_id)
        if previous:
            return previous
        if kind == "liveness_online":
            handshake = state["liveness_handshakes"].get(handshake_id or "")
            if not handshake or handshake.get("ruc_id") != ruc_id or handshake.get("lead_id") != recipient or handshake.get("agent_instance_id") != sender:
                raise ValueError("liveness online reply does not match the registered handshake")
            if handshake.get("status") != "assignment_sent":
                raise ValueError("liveness online requires a sent assignment handshake")
            probe_msg = state["messages"].get(handshake["probe_message_id"])
            if not probe_msg or probe_msg.get("status") != "received":
                raise ValueError("liveness online reply requires the addressed Agent to have received the assignment first")
            handshake.update({"status": "online", "online_message_id": message_id, "online_at": now()})
        elif kind in TASK_DISPATCH_KINDS and sender == lead_id and recipient != lead_id:
            handshake = state["liveness_handshakes"].get(handshake_id or "")
            if handshake:
                if handshake.get("ruc_id") != ruc_id or handshake.get("lead_id") != lead_id or handshake.get("agent_instance_id") != recipient or handshake.get("status") != "online":
                    raise ValueError("re-assignment requires the existing Agent to confirm online first")
                handshake.update({"status": "assignment_sent", "assignment_message_id": message_id, "assignment_kind": kind, "assignment_sent_at": now()})
            else:
                if not handshake_id:
                    raise ValueError("assignment requires a handshake_id for first contact")
                state["liveness_handshakes"][handshake_id] = {
                    "id": handshake_id, "ruc_id": ruc_id, "lead_id": lead_id,
                    "agent_instance_id": recipient, "probe_message_id": message_id,
                    "status": "assignment_sent", "created_at": now(), "assignment_message_id": message_id,
                    "assignment_kind": kind, "assignment_sent_at": now(),
                }
            if recipient in state["agents"]:
                state["rucs"][ruc_id]["pending_handshake_id"] = handshake_id
            else:
                state["shared_agents"][recipient]["pending_handshake_id"] = handshake_id
        item = {"id": message_id, "ruc_id": ruc_id, "kind": kind, "sender": sender, "recipient": recipient, "handshake_id": handshake_id, "status": "sent", "sent_at": now()}
        state["messages"][message_id] = item
        append_event(root, state, "critical_message_sent", item)
        return item


def acknowledge_critical_message(root: Path, message_id: str, recipient: str) -> dict[str, Any]:
    with locked_state(root) as state:
        item = state.get("messages", {}).get(message_id)
        if not item or item["status"] != "sent":
            raise ValueError("a sent critical message is required")
        if item["recipient"] != recipient:
            raise ValueError("only the addressed recipient may acknowledge this message")
        item.update({"status": "received", "received_at": now()})
        formal = state["agents"].get(recipient)
        shared = state["shared_agents"].get(recipient)
        if formal:
            formal["last_event_at"] = item["received_at"]
        if shared:
            shared["last_event_at"] = item["received_at"]
        handshake = state.get("liveness_handshakes", {}).get(item.get("handshake_id") or "")
        if item["kind"] == "liveness_online" and handshake:
            handshake["online_received_at"] = item["received_at"]
        elif item["kind"] in TASK_DISPATCH_KINDS and handshake:
            if handshake.get("status") != "assignment_sent":
                raise ValueError("task assignment acknowledgement has no sent liveness handshake")
            handshake.update({"status": "assignment_received", "assignment_received_at": item["received_at"]})
        state["critical_acknowledgements"][message_id] = {"id": message_id, "ruc_id": item["ruc_id"], "kind": item["kind"], "recipient": recipient, "at": item["received_at"]}
        append_event(root, state, "critical_message_received", {"id": message_id, "ruc_id": item["ruc_id"], "recipient": recipient})
        return item


def critical_ack(root: Path, ruc_id: str, ack_id: str, kind: str, recipient: str) -> dict[str, Any]:
    """Backward-compatible receipt endpoint; `kind` must match the sent message."""
    item = acknowledge_critical_message(root, ack_id, recipient)
    if item["ruc_id"] != ruc_id or item["kind"] != kind:
        raise ValueError("critical message receipt does not match its original message")
    return item


def snapshot_locked(root: Path, state: dict[str, Any], ruc_id: str, summary: str, references: list[str] | None = None) -> dict[str, Any]:
    item = {"id": f"CS-{state['event_sequence'] + 1:06d}", "ruc_id": ruc_id, "summary": summary, "references": references or [], "at": now()}
    path = root.resolve() / ".vibe-coding/context/snapshots" / f"{item['id']}.json"; atomic_json(path, item)
    append_event(root, state, "context_snapshot", {"ruc_id": ruc_id, "path": str(path.relative_to(root.resolve()))})
    return item


def snapshot(root: Path, ruc_id: str, summary: str) -> dict[str, Any]:
    with locked_state(root) as state: return snapshot_locked(root, state, ruc_id, summary)


def artifact_change(root: Path, artifact: str, text: str) -> dict[str, Any]:
    role = "product-manager" if artifact.startswith(("00_project/", "02_knowledge/")) else "technical-writer"
    ruc_id = f"RU-ART-{len(json.loads(state_path(root).read_text(encoding='utf-8')).get('rucs', {})) + 1:03d}"
    return create_ruc(root, ruc_id, role, "既有产物变更", text, [artifact], [])


def migrate(root: Path) -> dict[str, Any]:
    path = state_path(root)
    old = json.loads(path.read_text(encoding="utf-8"))
    version = str(old.get("schema_version", ""))
    if version == str(SCHEMA_VERSION): return old
    modes = {"full-delivery": "full_delivery", "product-design": "product_design", "technical-architecture": "architecture_design", "product-and-architecture": "implementation_preparation"}
    mode = (old.get("project") or {}).get("mode") or modes.get((old.get("workflow") or {}).get("profile"))
    if mode not in load_config("project_modes.json")["modes"]: raise ValueError("legacy state has unsupported mode")
    legacy = path.with_name(f"state.v{version or 'unknown'}.json"); atomic_json(legacy, old)
    path.unlink()
    result = init(root, name=(old.get("project") or {}).get("name", "migrated"), mode=mode, goal=(old.get("project") or old.get("workflow") or {}).get("goal", "迁移项目"))
    return result


def validate(root: Path) -> dict[str, Any]:
    errors = validate_frozen()
    try:
        state = json.loads(state_path(root).read_text(encoding="utf-8"))
        if state.get("schema_version") != SCHEMA_VERSION or state.get("plugin_id") != PLUGIN_ID: errors.append("invalid V4 state identity")
        for ruc in state.get("rucs", {}).values():
            if ruc["role"] not in load_config("agent_profiles.json")["profiles"]: errors.append(f"unknown role: {ruc['role']}")
    except (FileNotFoundError, json.JSONDecodeError) as exc: errors.append(str(exc))
    return {"ok": not errors, "errors": errors}


def main() -> int:
    parser = argparse.ArgumentParser(description="vibe-coding-runtime governance runtime")
    parser.add_argument("project_root", type=Path); sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("init"); p.add_argument("--name", required=True); p.add_argument("--mode", required=True); p.add_argument("--goal", required=True)
    p = sub.add_parser("team-register"); p.add_argument("--team", required=True); p.add_argument("--session", required=True); p.add_argument("--lead", default="lead")
    p = sub.add_parser("user-confirm"); p.add_argument("--checkpoint", required=True); p.add_argument("--id", required=True); p.add_argument("--version", required=True)
    p = sub.add_parser("ruc-dispatch-version")
    p = sub.add_parser("blueprint-prepare"); p.add_argument("--specialization")
    p = sub.add_parser("ruc-instantiate"); p.add_argument("--key", required=True); p.add_argument("--objective", required=True); p.add_argument("--write-scope", action="append", required=True); p.add_argument("--role"); p.add_argument("--dependency-json", action="append", default=[])
    p = sub.add_parser("ruc-review"); p.add_argument("--ruc", required=True); p.add_argument("--kind", required=True); p.add_argument("--reviewer", required=True); p.add_argument("--decision", required=True); p.add_argument("--evidence", required=True)
    p = sub.add_parser("test-result"); p.add_argument("--ruc", required=True); p.add_argument("--tester", required=True); p.add_argument("--decision", required=True); p.add_argument("--evidence", required=True); p.add_argument("--defect-json", action="append", default=[])
    p = sub.add_parser("rur-submit"); p.add_argument("--ruc", required=True); p.add_argument("--owner", required=True); p.add_argument("--evidence", required=True)
    p = sub.add_parser("ruc-result-submit"); p.add_argument("--ruc", required=True); p.add_argument("--owner", required=True); p.add_argument("--evidence", required=True)
    p = sub.add_parser("agent-failure-report"); p.add_argument("--ruc", required=True); p.add_argument("--agent", required=True); p.add_argument("--kind", required=True); p.add_argument("--evidence", required=True); p.add_argument("--signature", required=True)
    p = sub.add_parser("ruc-transition"); p.add_argument("--ruc", required=True); p.add_argument("--to", required=True)
    p = sub.add_parser("role-reserve"); p.add_argument("--ruc", required=True); p.add_argument("--role", required=True); p.add_argument("--session", required=True)
    p = sub.add_parser("skill-contract"); p.add_argument("--ruc", required=True); p.add_argument("--reservation", required=True); p.add_argument("--condition", action="append", default=[])
    p = sub.add_parser("role-bind"); p.add_argument("--reservation", required=True); p.add_argument("--agent", required=True); p.add_argument("--agent-type", required=True); p.add_argument("--session", required=True)
    p = sub.add_parser("subagent-reserve"); p.add_argument("--ruc", required=True); p.add_argument("--parent-agent", required=True); p.add_argument("--task", required=True); p.add_argument("--write-scope", action="append", required=True)
    p = sub.add_parser("subagent-bind"); p.add_argument("--subagent", required=True); p.add_argument("--agent", required=True)
    p = sub.add_parser("subagent-complete"); p.add_argument("--subagent", required=True); p.add_argument("--agent", required=True); p.add_argument("--evidence", required=True)
    p = sub.add_parser("skill-ack"); p.add_argument("--contract", required=True); p.add_argument("--agent", required=True); p.add_argument("--skill", required=True); p.add_argument("--path", required=True); p.add_argument("--section", action="append", default=[])
    p = sub.add_parser("plan-submit"); p.add_argument("--ruc", required=True); p.add_argument("--id", required=True); p.add_argument("--owner", required=True); p.add_argument("--evidence", required=True); p.add_argument("--cc-task", action="append", default=[]); p.add_argument("--task-dependencies-json")
    p = sub.add_parser("plan-approve"); p.add_argument("--plan", required=True); p.add_argument("--approver", required=True)
    p = sub.add_parser("task-observe"); p.add_argument("--cc-task", required=True); p.add_argument("--status", required=True)
    p = sub.add_parser("task-register"); p.add_argument("--plan", required=True); p.add_argument("--task-ref", required=True); p.add_argument("--cc-task", required=True)
    p = sub.add_parser("dependency-check"); p.add_argument("--plan", required=True); p.add_argument("--owner", required=True)
    p = sub.add_parser("dependency-impacts")
    p = sub.add_parser("dependency-impact-ack"); p.add_argument("--id", required=True); p.add_argument("--message", required=True); p.add_argument("--lead", default="lead")
    p = sub.add_parser("message-ack"); p.add_argument("--ruc", required=True); p.add_argument("--id", required=True); p.add_argument("--kind", required=True); p.add_argument("--recipient", required=True)
    p = sub.add_parser("context-prepare"); p.add_argument("--ruc", required=True); p.add_argument("--required", action="append", default=[]); p.add_argument("--optional", action="append", default=[])
    p = sub.add_parser("context-ack"); p.add_argument("--ruc", required=True); p.add_argument("--agent", required=True); p.add_argument("--card-hash", required=True)
    p = sub.add_parser("snapshot"); p.add_argument("--ruc", required=True); p.add_argument("--summary", required=True)
    p = sub.add_parser("shared-agent-notify"); p.add_argument("--agent", required=True); p.add_argument("--ruc", required=True)
    p = sub.add_parser("shared-role-reserve"); p.add_argument("--role", required=True); p.add_argument("--session", required=True)
    p = sub.add_parser("shared-skill-contract"); p.add_argument("--reservation", required=True); p.add_argument("--condition", action="append", default=[])
    p = sub.add_parser("shared-role-bind"); p.add_argument("--reservation", required=True); p.add_argument("--agent", required=True); p.add_argument("--agent-type", required=True); p.add_argument("--session", required=True)
    p = sub.add_parser("shared-skill-ack"); p.add_argument("--contract", required=True); p.add_argument("--agent", required=True); p.add_argument("--skill", required=True); p.add_argument("--path", required=True); p.add_argument("--section", action="append", default=[])
    p = sub.add_parser("shared-context-prepare"); p.add_argument("--agent", required=True); p.add_argument("--ruc", required=True); p.add_argument("--required", action="append", default=[]); p.add_argument("--optional", action="append", default=[])
    p = sub.add_parser("shared-context-ack"); p.add_argument("--agent", required=True); p.add_argument("--ruc", required=True); p.add_argument("--card-hash", required=True)
    p = sub.add_parser("health-check"); p.add_argument("--max-idle-seconds", type=int, default=900)
    p = sub.add_parser("iteration-advance")
    p = sub.add_parser("project-complete")
    p = sub.add_parser("artifact-change"); p.add_argument("--artifact", required=True); p.add_argument("--request", required=True)
    p = sub.add_parser("migrate")
    p = sub.add_parser("validate")
    args = parser.parse_args(); root = args.project_root.resolve()
    try:
        if args.command == "init": value = init(root, name=args.name, mode=args.mode, goal=args.goal)
        elif args.command == "team-register": value = register_team(root, args.team, args.session, args.lead)
        elif args.command == "ruc-dispatch-version":
            with locked_state(root) as state: value = {"version": ruc_dispatch_version(state)}
        elif args.command == "user-confirm": value = confirm_user(root, args.checkpoint, args.id, args.version)
        elif args.command == "blueprint-prepare": value = prepare_blueprint(root, args.specialization)
        elif args.command == "ruc-instantiate": value = create_blueprint_ruc(root, args.key, args.objective, args.write_scope, role=args.role, dependencies=[json.loads(item) for item in args.dependency_json])
        elif args.command == "ruc-review": value = review_ruc(root, args.ruc, args.kind, args.reviewer, args.decision, args.evidence)
        elif args.command == "test-result": value = submit_test_result(root, args.ruc, args.tester, args.decision, args.evidence, [json.loads(item) for item in args.defect_json])
        elif args.command == "rur-submit": value = submit_rur(root, args.ruc, args.owner, args.evidence)
        elif args.command == "ruc-result-submit": value = submit_ruc_result(root, args.ruc, args.owner, args.evidence)
        elif args.command == "agent-failure-report": value = report_agent_failure(root, args.ruc, args.agent, args.kind, args.evidence, args.signature)
        elif args.command == "ruc-transition": value = transition_ruc(root, args.ruc, args.to)
        elif args.command == "role-reserve": value = reserve_role(root, args.ruc, args.role, args.session)
        elif args.command == "skill-contract": value = create_skill_contract(root, args.ruc, args.reservation, args.condition)
        elif args.command == "role-bind": value = bind_agent(root, args.reservation, args.agent, args.agent_type, args.session)
        elif args.command == "subagent-reserve": value = reserve_subagent(root, args.ruc, args.parent_agent, args.task, args.write_scope)
        elif args.command == "subagent-bind": value = bind_subagent(root, args.subagent, args.agent)
        elif args.command == "subagent-complete": value = complete_subagent(root, args.subagent, args.agent, args.evidence)
        elif args.command == "skill-ack": value = skill_ack(root, args.contract, args.agent, args.skill, args.path, args.section)
        elif args.command == "plan-submit": value = submit_plan(root, args.ruc, args.id, args.cc_task, args.owner, args.evidence, json.loads(args.task_dependencies_json) if args.task_dependencies_json else None)
        elif args.command == "plan-approve": value = approve_plan(root, args.plan, args.approver)
        elif args.command == "task-observe": value = cc_task_event(root, args.cc_task, args.status)
        elif args.command == "task-register": value = register_cc_task(root, args.plan, args.task_ref, args.cc_task)
        elif args.command == "dependency-check": value = check_plan_dependencies(root, args.plan, args.owner)
        elif args.command == "dependency-impacts": value = {"impacts": list_dependency_impacts(root)}
        elif args.command == "dependency-impact-ack": value = acknowledge_dependency_impact(root, args.id, args.message, args.lead)
        elif args.command == "message-ack": value = critical_ack(root, args.ruc, args.id, args.kind, args.recipient)
        elif args.command == "context-prepare": value = context_prepare(root, args.ruc, args.required, args.optional)
        elif args.command == "context-ack": value = context_ack(root, args.ruc, args.agent, args.card_hash)
        elif args.command == "snapshot": value = snapshot(root, args.ruc, args.summary)
        elif args.command == "artifact-change": value = artifact_change(root, args.artifact, args.request)
        elif args.command == "shared-agent-notify": value = notify_shared_agent(root, args.agent, args.ruc)
        elif args.command == "shared-role-reserve": value = reserve_shared_role(root, args.role, args.session)
        elif args.command == "shared-skill-contract": value = create_shared_skill_contract(root, args.reservation, args.condition)
        elif args.command == "shared-role-bind": value = bind_shared_agent(root, args.reservation, args.agent, args.agent_type, args.session)
        elif args.command == "shared-skill-ack": value = shared_skill_ack(root, args.contract, args.agent, args.skill, args.path, args.section)
        elif args.command == "shared-context-prepare": value = shared_context_prepare(root, args.agent, args.ruc, args.required, args.optional)
        elif args.command == "shared-context-ack": value = shared_context_ack(root, args.agent, args.ruc, args.card_hash)
        elif args.command == "health-check": value = monitor_health(root, args.max_idle_seconds)
        elif args.command == "iteration-advance": value = advance_iteration(root)
        elif args.command == "project-complete": value = complete_project(root)
        elif args.command == "migrate": value = migrate(root)
        else: value = validate(root)
        print(json.dumps(value, ensure_ascii=False, indent=2)); return 0 if value.get("ok", True) else 2
    except (ValueError, KeyError, FileNotFoundError, json.JSONDecodeError) as exc:
        print(f"Vibe V4 Runtime: {exc}", file=__import__("sys").stderr); return 2


if __name__ == "__main__": raise SystemExit(main())
