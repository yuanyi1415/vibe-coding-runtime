#!/usr/bin/env python3
"""vibe-coding-runtime 的场景化受控入口。

把 Lead 高频重复的状态读取、门禁判断和成员准备收敛为少数命令；
不替代 Claude Code 的 Team、Agent、SendMessage 或用户确认。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "runtime"))
import governance


def emit(value: dict[str, Any], exit_code: int = 0) -> int:
    print(json.dumps(value, ensure_ascii=False, indent=2))
    return exit_code


def read_state(root: Path) -> dict[str, Any]:
    path = governance.state_path(root)
    if not path.is_file():
        raise FileNotFoundError(f"未初始化 Vibe Runtime：{path}")
    state = json.loads(path.read_text(encoding="utf-8"))
    if state.get("schema_version") != governance.SCHEMA_VERSION or state.get("plugin_id") != governance.PLUGIN_ID:
        raise ValueError("不是有效的 vibe-coding-runtime 项目")
    governance.normalize_state(state)
    return state


def member_summary(state: dict[str, Any]) -> list[dict[str, Any]]:
    members: list[dict[str, Any]] = []
    for agent_id, item in state.get("agents", {}).items():
        members.append({"agent_id": agent_id, "role": item["role"], "ruc_id": item.get("ruc_id"), "status": item.get("status"), "shared": False})
    for agent_id, item in state.get("shared_agents", {}).items():
        members.append({"agent_id": agent_id, "role": item["role"], "ruc_id": item.get("current_ruc_id"), "status": item.get("status"), "shared": True})
    return sorted(members, key=lambda item: (item["shared"], item["role"], item["agent_id"]))


def ready_blueprint_keys(state: dict[str, Any]) -> list[str]:
    blueprint = state.get("blueprint", {})
    if blueprint.get("status") != "prepared":
        return []
    return [
        key for key, item in blueprint.get("rucs", {}).items()
        if item.get("status") == "pending" and governance.blueprint_predecessors_ready(state, item)
    ]


def health_summary(state: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    return {
        "未接收关键消息": [
            {key: item.get(key) for key in ("id", "ruc_id", "sender", "recipient", "kind")}
            for item in state.get("messages", {}).values() if item.get("status") == "sent"
        ],
        "待唤醒依赖影响": [
            {key: item.get(key) for key in ("id", "ruc_id", "owner_agent_id", "status")}
            for item in state.get("dependency_impacts", {}).values() if item.get("status") == "pending"
        ],
        "依赖阻塞 RUC": [
            {"ruc_id": item["id"], "owner_agent_id": item.get("agent_instance_id"), "plan_id": item.get("plan_id")}
            for item in state.get("rucs", {}).values() if item.get("execution_status") == "dependency_blocked"
        ],
    }


def command_status(root: Path) -> dict[str, Any]:
    state = read_state(root)
    blueprint = state["blueprint"]
    current_iteration = state["project"]["current_iteration"]
    rucs = [
        {key: item.get(key) for key in ("id", "blueprint_key", "ruc_kind", "role", "status", "agent_instance_id", "execution_status")}
        for item in state["rucs"].values() if governance.item_iteration(state, item) == current_iteration
    ]
    suggested: list[str] = []
    if not governance.team_is_active(state):
        suggested.append("等待真实 TeamCreate 回执；不得创建成员或准备 Blueprint")
    elif blueprint.get("status") == "unprepared":
        suggested.append("可准备当前模式的 Blueprint")
    else:
        keys = ready_blueprint_keys(state)
        if keys:
            suggested.append(f"可实例化 Blueprint 阶段：{', '.join(keys)}")
    health = health_summary(state)
    if health["待唤醒依赖影响"]:
        suggested.append("先按影响项向同一原 Owner 完成在线握手与唤醒")
    if health["未接收关键消息"]:
        suggested.append("先处理未接收关键消息；不得将其视为已送达")
    return {
        "ok": True,
        "项目": {key: state["project"].get(key) for key in ("name", "mode", "current_iteration", "status", "trace_id")},
        "团队": {key: state["team"].get(key) for key in ("status", "team_id", "session_id", "lead_id")},
        "Blueprint": {"status": blueprint.get("status"), "可实例化阶段": ready_blueprint_keys(state)},
        "RUC": rucs,
        "历史RUC数量": len(state["rucs"]) - len(rucs),
        "成员": member_summary(state),
        "健康状况": health,
        "建议下一步": suggested,
    }


def check_material(path_text: str) -> dict[str, Any]:
    path = Path(path_text).expanduser()
    item: dict[str, Any] = {"path": str(path), "ok": False}
    if not path.is_absolute():
        item["error"] = "必须使用绝对路径"
    elif not path.is_file():
        item["error"] = "文件不存在"
    else:
        try:
            path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            item["error"] = "必须是 UTF-8 文本材料"
        else:
            item.update({"ok": True, "hash": governance.digest(path.read_bytes())})
    return item


def command_preflight(root: Path, materials: list[str]) -> dict[str, Any]:
    blockers: list[str] = []
    frozen_errors = governance.validate_frozen()
    if frozen_errors:
        blockers.extend(frozen_errors)
    profile_errors: list[str] = []
    for role, profile in governance.load_config("agent_profiles.json")["profiles"].items():
        if not (governance.plugin_root() / "agents" / f"{role}.md").is_file():
            profile_errors.append(f"缺少 Agent 定义：{role}")
        for skill in profile.get("skills", []):
            try:
                governance.resolve_skill(root, skill, profile.get("skill_paths", {}).get(skill))
            except ValueError as exc:
                profile_errors.append(f"{role}/{skill}: {exc}")
    blockers.extend(profile_errors)
    checked_materials = [check_material(item) for item in materials]
    blockers.extend(f"启动材料不可用：{item['path']}（{item['error']}）" for item in checked_materials if not item["ok"])
    state_summary: dict[str, Any] = {"存在": False}
    if governance.state_path(root).exists():
        try:
            state = read_state(root)
            state_summary = {
                "存在": True,
                "模式": state["project"].get("mode"),
                "迭代": state["project"].get("current_iteration"),
                "Team": state["team"].get("status"),
                "Blueprint": state["blueprint"].get("status"),
            }
        except (ValueError, json.JSONDecodeError) as exc:
            blockers.append(str(exc))
    return {
        "ok": not blockers,
        "项目根目录": str(root),
        "Runtime": state_summary,
        "材料": checked_materials,
        "阻塞项": blockers,
        "下一步": "可初始化或恢复 Runtime" if not blockers else "先修复阻塞项，不得启动 Team 或派工",
    }


def gate_result(state: dict[str, Any], target: str) -> dict[str, Any]:
    blockers: list[str] = []
    details: dict[str, Any] = {}
    blueprint = state.get("blueprint", {})
    phases = blueprint.get("rucs", {})
    current_iteration = state["project"]["current_iteration"]
    implementation = [
        item for item in state["rucs"].values()
        if item.get("ruc_kind") == "implementation" and governance.item_iteration(state, item) == current_iteration
    ]
    if target == "implementation":
        details["implementation_rucs"] = [{"id": item["id"], "status": item["status"], "role": item["role"]} for item in implementation]
        if not implementation:
            blockers.append("尚未形成 implementation RUC")
        elif any(item["status"] != "approved" for item in implementation):
            blockers.append("存在未 approved 的 implementation RUC")
        try:
            version = governance.ruc_dispatch_version(state)
            confirmation = state.get("user_confirmations", {}).get("ruc_dispatch")
            details["ruc_dispatch_version"] = version
            if not confirmation or confirmation.get("version") != version:
                blockers.append("缺少与当前 RUC 批次一致的用户 ruc_dispatch 确认")
        except ValueError as exc:
            blockers.append(str(exc))
    elif target == "test":
        details["implementation_rucs"] = [{"id": item["id"], "status": item["status"]} for item in implementation]
        if not implementation:
            blockers.append("没有可测试的 implementation RUC")
        elif any(item["status"] != "test" for item in implementation):
            blockers.append("全部 implementation RUC 必须先完成双审并进入 test")
        if "test" not in phases:
            blockers.append("当前模式没有 test Blueprint 阶段")
    elif target == "delivery":
        phase = phases.get("test")
        details["test_phase"] = phase
        if not phase or phase.get("status") != "done":
            blockers.append("测试 RUC 尚未完成并形成通过测试证据")
        if "delivery" not in phases:
            blockers.append("当前模式没有 delivery Blueprint 阶段")
    elif target == "next_iteration":
        details["mode"] = state["project"].get("mode")
        if any(item.get("status") != "done" for item in phases.values()):
            blockers.append("当前 Blueprint 尚未全部完成")
        current_iteration = state["project"].get("current_iteration")
        delivery = state.get("user_confirmations", {}).get("delivery")
        if not delivery or delivery.get("iteration") != current_iteration:
            blockers.append("缺少当前交付包的用户确认")
        next_iteration = state.get("user_confirmations", {}).get("next_iteration")
        if not next_iteration or next_iteration.get("iteration") != current_iteration:
            blockers.append("缺少进入下一迭代的用户确认")
    elif target == "project_complete":
        if any(item.get("status") != "done" for item in phases.values()):
            blockers.append("当前 Blueprint 尚未全部完成")
        current_iteration = state["project"].get("current_iteration")
        delivery = state.get("user_confirmations", {}).get("delivery")
        if not delivery or delivery.get("iteration") != current_iteration:
            blockers.append("缺少最终交付包的用户确认")
        next_iteration = state.get("user_confirmations", {}).get("next_iteration")
        if next_iteration and next_iteration.get("iteration") == current_iteration:
            blockers.append("用户已确认进入下一迭代，应推进迭代而非关闭项目")
    else:
        raise ValueError(f"不支持的门禁目标：{target}")
    return {"ok": not blockers, "target": target, "阻塞项": blockers, "事实": details}


def command_gate(root: Path, target: str) -> dict[str, Any]:
    state = read_state(root)
    return gate_result(state, target)


def command_confirm_user(root: Path, checkpoint: str, confirmation_id: str, version: str) -> dict[str, Any]:
    """Persist a decision the Lead has already obtained explicitly from the user."""
    item = governance.confirm_user(root, checkpoint, confirmation_id, version)
    return {"ok": True, "action": "user_confirmation_recorded", "确认": item}


def command_advance_iteration(root: Path) -> dict[str, Any]:
    """Advance only after Runtime verifies the accepted delivery and continuation choice."""
    result = governance.advance_iteration(root)
    return {"ok": True, "action": "iteration_advanced", "结果": result}


def command_complete_project(root: Path) -> dict[str, Any]:
    """Close only after Runtime verifies the accepted final delivery decision."""
    result = governance.complete_project(root)
    return {"ok": True, "action": "project_completed", "结果": result}


def bootstrap_payload(role: str, reservation: dict[str, Any], contract: dict[str, Any], member_name: str, ruc_id: str | None, shared: bool) -> dict[str, str]:
    lines = [
        f"canonical_role: {role}",
        f"profile_hash: {reservation['profile_hash']}",
        f"skill_contract_hash: {contract['hash']}",
        "bootstrap_only: true",
        "wait_for_lead_assignment: true",
    ]
    if shared:
        lines = ["shared_role: true", f"shared_reservation_id: {reservation['id']}", *lines]
    else:
        lines = [f"ruc_id: {ruc_id}", f"reservation_id: {reservation['id']}", *lines]
    return {"name": member_name, "subagent_type": reservation["cc_agent_type"], "prompt": "\n".join(lines)}


def command_prepare_member(root: Path, args: argparse.Namespace) -> dict[str, Any]:
    shared = bool(args.shared)
    if shared == bool(args.ruc):
        raise ValueError("Formal 成员必须提供 --ruc；共享成员必须使用 --shared 且不提供 --ruc")
    state = read_state(root)
    if not governance.team_is_active(state):
        raise ValueError("必须先完成真实 TeamCreate 登记")
    if shared and args.role not in governance.SHARED_ROLES:
        raise ValueError("该角色不是共享角色")
    if not shared:
        ruc = state.get("rucs", {}).get(args.ruc)
        if not ruc:
            raise ValueError("RUC 不存在")
        if ruc.get("role") != args.role:
            raise ValueError("Formal 角色必须与 RUC Owner 一致")
        if not args.required:
            raise ValueError("Formal 成员必须至少提供一项 --required 最小上下文材料")
    version = governance.role_instantiation_version(root, args.ruc, args.role, shared=shared)
    manifest = governance.role_instantiation_manifest(state, args.ruc, args.role, shared)
    if not args.confirmation_id:
        return {
            "ok": True,
            "action": "requires_user_confirmation",
            "角色": args.role,
            "RUC": args.ruc,
            "共享角色": shared,
            "实例清单": manifest,
            "实例版本": version,
            "下一步": "向用户展示该实例清单；获得确认后以相同参数追加 --confirmation-id 再次调用。",
        }
    governance.confirm_role_instantiation(root, args.ruc, args.role, args.confirmation_id, version, shared=shared)
    if shared:
        reservation = governance.reserve_shared_role(root, args.role, args.session)
        contract = governance.create_shared_skill_contract(root, reservation["id"], args.condition)
        return {
            "ok": True,
            "action": "shared_member_prepared",
            "角色": args.role,
            "预留": reservation,
            "Skill合同": {"id": contract["id"], "hash": contract["hash"], "skills": contract["skills"]},
            "Agent创建参数": bootstrap_payload(args.role, reservation, contract, args.member_name, None, True),
            "下一步": "仅调用一次 CC Agent 创建；等待真实 teammate_spawned 回执自动绑定。随后按具体 RUC 准备共享 Context Card。",
        }
    governance.revert_partial_prepare(root, args.ruc, args.role)
    reservation = governance.reserve_role(root, args.ruc, args.role, args.session)
    contract = governance.create_skill_contract(root, args.ruc, reservation["id"], args.condition)
    card = governance.context_prepare(root, args.ruc, args.required, args.optional)
    return {
        "ok": True,
        "action": "formal_member_prepared",
        "角色": args.role,
        "RUC": args.ruc,
        "预留": reservation,
        "Skill合同": {"id": contract["id"], "hash": contract["hash"], "skills": contract["skills"]},
        "ContextCard": {"path": card["path"], "hash": card["hash"], "tokens": card["estimate_tokens"]},
        "Agent创建参数": bootstrap_payload(args.role, reservation, contract, args.member_name, args.ruc, False),
        "下一步": "仅调用一次 CC Agent 创建；等待真实 teammate_spawned 回执自动绑定。成员必须 ACK Skill 和 Context Card，再完成在线三次握手后才可派工。",
    }


def command_retire_agent(root: Path, ruc_id: str, role: str, reason: str) -> dict[str, Any]:
    """Mark an agent as retired so its process can exit cleanly."""
    state = read_state(root)
    if reason not in ("completed", "rework"):
        raise ValueError("retire reason must be 'completed' or 'rework'")
    found = None
    for agent_id, item in state["agents"].items():
        if item.get("ruc_id") == ruc_id and item["role"] == role:
            found = ("agent", agent_id, item)
            break
    if not found:
        for agent_id, item in state["shared_agents"].items():
            if item["role"] == role:
                found = ("shared", agent_id, item)
                break
    if not found:
        raise ValueError(f"no active {role} agent found for ruc {ruc_id}")
    kind, agent_id, _ = found
    with locked_state(root) as locked:
        if kind == "agent":
            locked["agents"][agent_id]["status"] = "retired"
        else:
            locked["shared_agents"][agent_id]["status"] = "retired"
        append_event(root, locked, "agent_retired", {"agent_id": agent_id, "ruc_id": ruc_id, "role": role, "reason": reason})
    return {"ok": True, "agent_id": agent_id, "ruc_id": ruc_id, "role": role, "reason": reason}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="vibe-coding-runtime 场景化受控入口")
    parser.add_argument("project_root", type=Path)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status")
    preflight = sub.add_parser("preflight")
    preflight.add_argument("--material", action="append", default=[])
    gate = sub.add_parser("gate")
    gate.add_argument("--target", required=True, choices=["implementation", "test", "delivery", "next_iteration", "project_complete"])
    confirm = sub.add_parser("confirm-user")
    confirm.add_argument("--checkpoint", required=True, choices=["ruc_dispatch", "delivery", "next_iteration"])
    confirm.add_argument("--confirmation-id", required=True)
    confirm.add_argument("--version", required=True)
    sub.add_parser("iteration-advance")
    sub.add_parser("project-complete")
    member = sub.add_parser("prepare-member")
    member.add_argument("--role", required=True)
    member.add_argument("--session", required=True)
    member.add_argument("--member-name", required=True)
    member.add_argument("--ruc")
    member.add_argument("--shared", action="store_true")
    member.add_argument("--confirmation-id")
    member.add_argument("--condition", action="append", default=[])
    member.add_argument("--required", action="append", default=[])
    member.add_argument("--optional", action="append", default=[])
    retire = sub.add_parser("retire-agent")
    retire.add_argument("--ruc", required=True)
    retire.add_argument("--role", required=True)
    retire.add_argument("--reason", required=True, choices=["completed", "rework"])
    trans = sub.add_parser("transition-ruc")
    trans.add_argument("--ruc", required=True)
    trans.add_argument("--to", required=True)
    sub.add_parser("recover")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    root = args.project_root.expanduser().resolve()
    try:
        if args.command == "status": result = command_status(root)
        elif args.command == "preflight": result = command_preflight(root, args.material)
        elif args.command == "gate": result = command_gate(root, args.target)
        elif args.command == "confirm-user": result = command_confirm_user(root, args.checkpoint, args.confirmation_id, args.version)
        elif args.command == "iteration-advance": result = command_advance_iteration(root)
        elif args.command == "project-complete": result = command_complete_project(root)
        elif args.command == "retire-agent": result = command_retire_agent(root, args.ruc, args.role, args.reason)
        elif args.command == "transition-ruc": result = governance.transition_ruc(root, args.ruc, args.to)
        elif args.command == "recover": result = governance.recover_session(root)
        else: result = command_prepare_member(root, args)
        return emit(result, 0 if result.get("ok", False) else 2)
    except (ValueError, FileNotFoundError, json.JSONDecodeError) as exc:
        return emit({"ok": False, "error": str(exc)}, 2)


if __name__ == "__main__":
    raise SystemExit(main())
