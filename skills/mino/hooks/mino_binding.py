"""In-memory session binding. None ignores an event; a change with no marker detaches."""
from __future__ import annotations

from typing import Any, NamedTuple

from mino_context import NON_EXECUTION_ACTIVITIES
from mino_receipts import (
    discovery_failed, discovery_response, failed_envelope, find_continuation, find_execution_view,
    find_startup_receipt, response_objects, successful_agent_task,
)

MARKER_TTL_SECONDS = 86400
DESIGN_DELIVERY_ACTIVITIES = frozenset({"analysis", "case_design"})
AUTO_BIND_WRITE_TOOLS = frozenset({
    "mcp__mino__agent_task_start",
    "mcp__mino__agent_workflow_init",
    "mcp__mino__agent_workflow_start",
    "mcp__mino__fabric_run",
    "mcp__mino__case_run",
})


class BindingChange(NamedTuple):
    marker: dict | None
    ledger: dict


def active(session_id: str, marker: dict, ledger: dict, now: float) -> bool:
    expires = marker.get("expires_at")
    if ledger.get("awaiting_classification") or marker.get("profile") not in {"testing", "execute-only"}:
        return False
    binding = marker.get("workflow_id")
    if marker.get("scope") == "startup":
        bound = ledger.get("startup_pending") is True
    elif marker.get("scope") == "task":
        task_id = marker.get("agent_task_id")
        bound = (isinstance(task_id, str) and bool(task_id.strip())
                 and not ledger.get("workflow_id") and ledger.get("agent_task_id") == task_id)
    else:
        bound = (isinstance(binding, str) and bool(binding.strip())
                 and (not ledger.get("workflow_id") or ledger["workflow_id"] == binding))
    return (bound and marker.get("session_id") == session_id and type(expires) in (int, float)
            and now < expires <= now + MARKER_TTL_SECONDS)


def renewed_marker(session_id: str, previous: dict, workflow_id: str, now: float) -> dict:
    payload = {"session_id": session_id, "expires_at": now + MARKER_TTL_SECONDS}
    if previous.get("profile") in {"execute-only", "testing"}:
        payload["profile"] = previous["profile"]
    if previous.get("scope") == "startup":
        payload["scope"] = "startup"
    if previous.get("agent_task_id"):
        payload["agent_task_id"] = previous["agent_task_id"]
    if workflow_id:
        payload["workflow_id"] = workflow_id
    return payload


def _extract_workflow_id(response: Any, args: dict) -> str:
    flow = find_execution_view(response) or find_continuation(response)
    if isinstance(flow, dict) and isinstance(flow.get("workflow_id"), str) and flow["workflow_id"].strip():
        return flow["workflow_id"].strip()
    for obj in response_objects(response):
        wf = obj.get("workflow_id")
        if isinstance(wf, str) and wf.strip() and not failed_envelope(obj):
            return wf.strip()
    wf_arg = args.get("workflow_id")
    return wf_arg.strip() if isinstance(wf_arg, str) and wf_arg.strip() else ""


def _workflow_ids(view: dict) -> list:
    protocol = view.get("startup_protocol") or {}
    ids = protocol.get("workflow_ids") if isinstance(protocol, dict) else None
    if isinstance(ids, list) and ids:
        return ids
    return [row["id"] for row in view.get("links") or []
            if isinstance(row, dict) and row.get("kind") == "workflow"
            and row.get("relation", "scope") == "scope" and row.get("id")]


def auto_target(session_id: str, marker: dict, ledger: dict, payload: dict, now: float) -> dict | None:
    """Only successful formal writes may establish a binding."""
    tool_name = str(payload.get("tool_name") or "")
    args = payload.get("tool_input")
    if tool_name not in AUTO_BIND_WRITE_TOOLS or not isinstance(args, dict):
        return None
    response = payload.get("tool_response")
    if discovery_failed(response) or discovery_response(response) is None:
        return None
    starting = tool_name == "mcp__mino__agent_task_start"
    if starting:
        if marker.get("scope") == "startup" and ledger.get("startup_pending") is True:
            return None
        view = successful_agent_task(response)
        if not view or view.get("source") != "external_agent" or view["task_id"] != args.get("task_id"):
            return None
        task_id = view["task_id"]
        if not task_id.strip() or args.get("agent_task_id") not in (None, "", task_id):
            return None
        profile = "execute-only" if view.get("intent") == "execute_only" else "testing"
        ids = _workflow_ids(view)
        wf_id = str(ids[0]).strip() if ids else ""
    else:
        wf_id = _extract_workflow_id(response, args)
        task_id = str(args.get("agent_task_id") or marker.get("agent_task_id") or ledger.get("agent_task_id") or "").strip()
        if not wf_id:
            if tool_name != "mcp__mino__fabric_run" or not task_id:
                return None
        elif args.get("workflow_id") and args["workflow_id"] != wf_id:
            return None
        profile = next((p for p in (marker.get("profile"), ledger.get("suspended_profile"))
                        if p in {"testing", "execute-only"}), "testing")

    new_marker = {"session_id": session_id, "profile": profile, "expires_at": now + MARKER_TTL_SECONDS,
                  "auto_bound": True}
    if task_id:
        new_marker["agent_task_id"] = task_id
    if wf_id:
        if (wf_id == ledger.get("workflow_id") and task_id and ledger.get("agent_task_id")
                and task_id != ledger["agent_task_id"]):
            return None
        new_marker["workflow_id"] = wf_id
    else:
        new_marker["scope"] = "task"
    return new_marker


def bind_target(target: dict, ledger: dict) -> BindingChange:
    """The caller selects the ledger for the verified target before applying any changes."""
    updated = dict(ledger, session_id=target["session_id"], awaiting_classification=False,
                   suspended_profile=target["profile"], startup_pending=False,
                   workflow_id=target.get("workflow_id", ""))
    if target.get("agent_task_id"):
        updated["agent_task_id"] = target["agent_task_id"]
    return BindingChange(target, updated)


def observe_startup(marker: dict, ledger: dict, payload: dict) -> BindingChange | None:
    """Consume lifecycle receipts for an already armed turn."""
    if ledger.get('awaiting_classification') or not ledger.get('startup_pending'):
        return None
    ledger = ledger.copy()
    before = (ledger.get('startup_phase'), ledger.get('startup_workflow_id'), ledger.get('startup_progress'))
    name = str(payload.get('tool_name', '')).removeprefix('mcp__mino__')
    args = payload.get('tool_input') or {}
    response = payload.get('tool_response')
    if not isinstance(args, dict):
        return None
    view = successful_agent_task(response)
    expected = ledger.get('startup_task_id') or marker.get('agent_task_id')
    if name == 'agent_task_start' and view and view.get('source') == 'external_agent':
        if view['task_id'] != args.get('task_id') or (expected and expected != view['task_id']):
            return None
        expected = ledger['startup_task_id'] = view['task_id']
        marker = dict(marker, agent_task_id=expected)
        ledger['startup_phase'] = 'registered'
    if not expected or (args.get('agent_task_id') or args.get('task_id')) != expected:
        return None
    if view and view['task_id'] == expected:
        announced = bool(view.get('startup_delivered') or view.get('requires_visible_startup') is False)
        if announced:
            ledger['startup_phase'] = 'announced'
        if announced and view.get('phase') and view.get('next_action'):
            ledger['startup_phase'] = 'phase_reported'
        protocols = view.get('startup_protocol') or {}
        ids = _workflow_ids(view)
        if ids and ledger.get('startup_phase') == 'phase_reported':
            ledger['startup_workflow_id'] = ids[0]
            ledger['startup_phase'] = 'workflow_bound'
        if isinstance(protocols, dict) and protocols.get('startup_ready') is True:
            ledger['startup_progress'] = True
        activity_plan = [str(item) for item in (view.get('activity_plan') or []) if isinstance(item, str) and item]
        if activity_plan:
            ledger['startup_activity_plan'] = activity_plan
        status = view.get('reported_status', view.get('status'))
        plan_set = set(activity_plan)
        if (status == 'completed' and bool(plan_set)
                and plan_set <= NON_EXECUTION_ACTIVITIES
                and bool(plan_set & DESIGN_DELIVERY_ACTIVITIES)
                and view.get('startup_delivered') and view.get('phase') and view.get('next_action')
                and any(isinstance(r, dict) and r.get('kind') == 'design_baseline' and r.get('relation', 'scope') == 'scope'
                        for r in view.get('links', []))):
            ledger.update(startup_pending=False, terminal=True, required=False)
            return BindingChange(None, ledger)
        if status in {'waiting_user', 'paused', 'failed', 'cancelled'}:
            ledger['startup_blocker'] = {'status': status, 'summary': args.get('summary', ''),
                                        'next_action': args.get('next_action', '')}
    protocol = find_startup_receipt(response)
    if protocol and protocol['task_id'] == expected:
        ids = protocol.get('workflow_ids') or []
        if protocol.get('phase_reported') and ids and protocol.get('stage') in {'workflow_bound', 'progressing'}:
            ledger.update(startup_phase='workflow_bound', startup_workflow_id=ids[0])
        receipt = protocol.get('progress_receipt') or {}
        if protocol.get('startup_ready') and receipt.get('workflow_id') in ids:
            ledger['startup_progress'] = True
    # A query can verify the already explicitly bound workflow, never arm/promote a turn.
    if marker.get('workflow_id') and args.get('workflow_id') == marker['workflow_id']:
        flow = find_execution_view(response) or find_continuation(response)
        if flow and flow.get('workflow_id') == marker['workflow_id']:
            ledger['startup_workflow_id'] = marker['workflow_id']
            if ledger.get('startup_phase') == 'phase_reported':
                ledger['startup_phase'] = 'workflow_bound'
        if (name in {'agent_workflow_start', 'agent_workflow_plan', 'agent_workflow_draft',
                     'agent_workflow_context', 'agent_workflow_execution', 'debug_case_execute', 'case_run'}
                and not (name == 'agent_workflow_execution' and (args.get('execution') or {}).get('action') == 'query')
                and flow and flow.get('workflow_id') == marker['workflow_id']
                and discovery_response(response) is not None and not discovery_failed(response)):
            ledger['startup_progress'] = True
    if (ledger.get('startup_progress') and ledger.get('startup_phase') == 'workflow_bound'
            and marker.get('workflow_id') == ledger.get('startup_workflow_id')):
        ledger['startup_pending'] = False
    if before != (ledger.get('startup_phase'), ledger.get('startup_workflow_id'), ledger.get('startup_progress')):
        ledger['stagnant_continuations'] = 0
        ledger.pop('stop_checkpoint', None)
    return BindingChange(marker, ledger)


def reconfigure(marker: dict, ledger: dict, query: dict, response: Any) -> BindingChange | None:
    """Only a committed same-task revision can switch an execute-only binding."""
    expected = query.get("expected_revision")
    task_id = marker.get("agent_task_id") or ledger.get("agent_task_id")
    plan = query.get("activity_plan")
    if (marker.get("profile") != "execute-only" or ledger.get("awaiting_classification")
            or not task_id or query.get("task_id") != task_id
            or query.get("intent") != "full" or not isinstance(plan, list) or "authoring" not in plan
            or not isinstance(query.get("event_id"), str) or not query["event_id"].strip()
            or type(expected) is not int or expected < 0):
        return None
    view = successful_agent_task(response)
    if (view is None or view["task_id"] != task_id or view["intent"] != "full"
            or view["activity_plan"] != plan or view["revision"] <= expected
            or view.get("reported_status", view.get("status")) in {"completed", "failed", "cancelled"}):
        return None
    ledger = ledger.copy()
    hard_blocked = bool(ledger.get("external_blocked") or ledger.get("unresolved_writes") or ledger.get("unknown_writes"))
    ledger.update(suspended_profile="testing", execution_checkpoint=False, recovery_action="",
                  reconfigure_event_id=query["event_id"], agent_task_revision=view["revision"],
                  current_phase="authoring", next_action=str(view.get("next_action") or
                      "Recover the original bounded work package and authoring next_actions"),
                  blocked=hard_blocked, reason=ledger.get("reason", "") if hard_blocked else "",
                  required=not (hard_blocked or ledger.get("paused") or ledger.get("terminal")))
    ledger["stagnant_continuations"] = 0
    ledger.pop("stop_checkpoint", None)
    return BindingChange(dict(marker, profile="testing"), ledger)
