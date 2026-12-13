"""In-memory dispatch transitions. The caller holds the session lock and owns persistence."""
from __future__ import annotations

import hashlib
import re
from typing import Any

from mino_receipts import dispatch_rejection, execution_receipt

MAX_DISPATCHES = 32
SCRIPT_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,159}")
DISPATCH_TOOLS = {"mcp__mino__debug_case_execute", "mcp__mino__case_run"}


def valid_dispatch_id(value: Any) -> bool:
    return isinstance(value, str) and 0 < len(value) <= 160 and all(
        char.isalnum() or char in "_.:-" for char in value)


def formal_selection(args: dict) -> list[str]:
    """Hash a bounded, explicit selection; wildcard or ambiguous scope stays fenced."""
    targets = args.get("script_targets")
    if not targets and args.get("case_ids"):
        targets = [{"requirement_id": "", "case_ids": args["case_ids"]}]
    if not isinstance(targets, list) or not 0 < len(targets) <= 256:
        return []
    selection = set()
    count = 0
    for target in targets:
        if not isinstance(target, dict):
            return []
        requirement, cases = target.get("requirement_id"), target.get("case_ids")
        if not isinstance(requirement, str) or (requirement and not SCRIPT_ID.fullmatch(requirement.strip())):
            return []
        if not isinstance(cases, list) or not cases or count + len(cases) > 256:
            return []
        count += len(cases)
        for case in cases:
            if not isinstance(case, str) or not SCRIPT_ID.fullmatch(case.strip()):
                return []
            # Keep both dimensions: top-level case_ids may have no requirement.
            digest = hashlib.sha256(case.strip().encode()).hexdigest()
            scope = hashlib.sha256(requirement.strip().encode()).hexdigest() if requirement.strip() else "*"
            selection.add(digest + ":" + scope)
    return sorted(selection)


def selections_disjoint(prior, current):
    # A pre-upgrade hash without a requirement is a wildcard for that case.
    original = {}
    for item in prior:
        case, _, scope = item.partition(":")
        original.setdefault(case, set()).add(scope or "*")
    for item in current:
        case, _, scope = item.partition(":")
        scopes = original.get(case)
        if scopes and (scope == "*" or "*" in scopes or scope in scopes):
            return False
    return True


def dispatch_identities(args: dict) -> dict:
    keys = ("session_id", "task_id", "client_request_id", "script_path", "from_seq",
            "after_version", "script_revision", "workspace_hash", "code_hash", "commit_sha")
    identities = {key: args[key] for key in keys
                  if type(args.get(key)) in (str, int) and len(str(args[key])) <= 512}
    if isinstance(args.get("code"), str):
        identities["code_hash"] = hashlib.sha256(args["code"].encode()).hexdigest()
    selection = formal_selection(args)
    if selection:
        identities["formal_selection"] = selection
    return identities


def observe_resource_wait(ledger: dict, receipt: dict) -> None:
    task = receipt.get("task_id")
    if not isinstance(task, str) or not task:
        return
    waits = receipt.get("waiting_resources")
    if ((receipt.get("status") == "queued" or receipt.get("resource_wait_only") is True)
            and receipt.get("execution_pending") is True
            and isinstance(waits, list) and waits):
        blocked = next((row["reason_code"] for row in waits if isinstance(row, dict)
                        and row.get("reason_code") in ("record_store_changed", "scout_store_contract_unavailable",
                                                       "record_store_rollback", "record_history_unconfirmed")), "")
        ledger["resource_wait"] = {"task_id": task, **({"recovery_required": blocked} if blocked else {})}
    elif ledger.get("resource_wait", {}).get("task_id") == task:
        ledger.pop("resource_wait", None)


def agent_recovery_actions(ledger: dict) -> list[dict]:
    """Build read-only recovery routes from original dispatch identities."""
    actions = []
    for row in ledger.get("agent_dispatches", []):
        if row.get("state") not in {"unknown", "accepted", "waiting"}:
            continue
        original = row.get("request", {})
        receipt = row.get("receipt", {})
        session = original.get("session_id") or receipt.get("session_id")
        request = original.get("client_request_id")
        if row.get("tool") == "mcp__mino__debug_case_execute" and session and request:
            actions.append({"tool": "debug_case_status", "arguments": {
                "session_id": session, "client_request_id": request}, "state": row["state"],
                "read_only": True, "replay_allowed": False})
        elif receipt.get("task_id") or original.get("task_id"):
            actions.append({"tool": "task_snapshot", "arguments": {
                "task_id": receipt.get("task_id") or original["task_id"], "view": "summary"},
                "state": row["state"], "read_only": True, "replay_allowed": False})
        elif row.get("tool") == "mcp__mino__case_run" and request:
            actions.append({"tool": "task_admission", "arguments": {"request_id": request},
                            "state": row["state"], "read_only": True, "replay_allowed": False})
        else:
            actions.append({"state": row["state"], "client_request_id": request,
                            "gap": "original_task_receipt_missing",
                            "required_before_recovery": "original task_id or an operator-provided admission receipt",
                            "read_only": True, "replay_allowed": False})
    return actions


def agent_unknown_write_note(ledger: dict, payload: dict) -> str:
    """Fence only execution writes sharing the unresolved request's scope."""
    name, args = payload.get("tool_name"), payload.get("tool_input")
    if not isinstance(args, dict) or name not in {
            "mcp__mino__debug_case_execute", "mcp__mino__debug_case_reset", "mcp__mino__case_run"}:
        return ""
    for row in ledger.get("agent_dispatches", []):
        if row.get("state") != "unknown":
            continue
        original = row.get("request", {})
        if name == "mcp__mino__case_run" and row.get("tool") == name:
            current = formal_selection(args)
            prior = original.get("formal_selection")
            if (args.get("client_request_id") != original.get("client_request_id")
                    and current and isinstance(prior, list) and prior and selections_disjoint(prior, current)):
                continue
        if name == "mcp__mino__case_run" or (
                row.get("tool") == "mcp__mino__debug_case_execute" and
                (not original.get("session_id") or original["session_id"] == args.get("session_id"))):
            return ("Mino execution outcome unknown: preserve original client_request_id="
                    + str(original.get("client_request_id", ""))
                    + ". Do not replay or reset this execution scope. Read original receipts via "
                    "agent_context recovery_actions; status/evidence reads and local edits remain allowed.")
    return ""



def capacity_exhausted(rows: list[dict]) -> bool:
    return len(rows) >= MAX_DISPATCHES and not any(
        row.get("state") in {"terminal", "rejected"} for row in rows)


def reserve(ledger: dict, tool: str, identities: dict, workflow_id: str | None, now: float,
            *, before_send: bool) -> dict | None:
    """Pre and post may arrive independently. Never evict unresolved identities."""
    request = identities.get("client_request_id")
    if tool not in DISPATCH_TOOLS or not valid_dispatch_id(request):
        return None
    rows = ledger.setdefault("agent_dispatches", [])
    for row in rows:
        original = row["request"]
        if (row["tool"] == tool and original.get("client_request_id") == request
                and original.get("session_id") == identities.get("session_id")):
            if before_send and row["state"] == "rejected":
                row.update(request=identities, at=now, state="unknown", workflow_id=workflow_id)
                row.pop("rejection_code", None)
            return row
    if len(rows) >= MAX_DISPATCHES:
        finished = next((r for r in rows if r["state"] in {"terminal", "rejected"}), None)
        if finished is None:
            ledger["agent_dispatch_capacity_exhausted"] = True
            return None
        rows.remove(finished)
    row = {"tool": tool, "request": identities, "at": now, "state": "unknown", "workflow_id": workflow_id}
    rows.append(row)
    return row


def _submission(ledger, name, identities, response, receipt, marker, now):
    row = reserve(ledger, name, identities, marker.get("workflow_id"), now, before_send=False)
    if row is None:
        return None
    formal = name == "mcp__mino__case_run"
    if receipt is None or (formal and not valid_dispatch_id(receipt.get("task_id"))):
        if row["state"] == "unknown":
            rejected = dispatch_rejection(response)
            if rejected:
                row.update(state="rejected", rejection_code=rejected, updated_at=now)
        return None

    request = identities["client_request_id"]
    task = receipt.get("task_id")
    owner = marker.get("agent_task_id")
    admitted = row.get("receipt", {}).get("task_id")
    command = receipt.get("command")
    if ((admitted and task not in (None, admitted))
            or (owner and receipt.get("agent_task_id") not in (None, "", owner))
            or any(receipt.get(key) is not None and identities.get(key) is not None
                   and receipt[key] != identities[key] for key in ("client_request_id", "session_id"))
            or (formal and (receipt.get("request_id") not in (None, request)
                            or receipt.get("run_id", task) != task
                            or receipt.get("admission_state", "accepted") != "accepted"))
            or (isinstance(command, dict) and command.get("request_id") != request)):
        row["receipt_mismatch"] = True
        return None
    if formal and row["state"] == "terminal":
        return None  # A delayed create response cannot supersede a final snapshot.

    ledger.setdefault("first_dispatch_at", now)
    if row["state"] in {"unknown", "rejected"}:
        row["state"] = "accepted"
    for key in ("task_id", "session_id", "client_request_id", "version", "code_hash", "workspace_hash"):
        if type(receipt.get(key)) in (str, int) and len(str(receipt[key])) <= 512:
            row.setdefault("receipt", {})[key] = receipt[key]
    if formal:
        if type(receipt.get("execution_pending")) is bool:
            row["state"] = "waiting" if receipt["execution_pending"] else "terminal"
        if row.get("workflow_id") == ledger.get("workflow_id"):
            observe_resource_wait(ledger, receipt)
    return receipt


def _recover_admission(ledger, request, receipt, marker, now):
    task = receipt.get("run_id")
    owner = marker.get("agent_task_id")
    if (not valid_dispatch_id(request) or receipt.get("request_id") != request
            or not valid_dispatch_id(task) or receipt.get("task_id", task) != task
            or receipt.get("client_request_id", request) != request
            or receipt.get("admission_state", "accepted") != "accepted"
            or (owner and receipt.get("agent_task_id") not in (None, "", owner))):
        return
    for row in ledger["agent_dispatches"]:
        if (row["tool"] == "mcp__mino__case_run" and row["state"] == "unknown"
                and row["request"].get("client_request_id") == request):
            row.update(state="accepted", receipt={"task_id": task, "client_request_id": request}, updated_at=now)
            ledger.setdefault("first_dispatch_at", now)


def _task_progress(ledger, task, receipt, now):
    if (not task or receipt.get("task_id") != task or receipt.get("run_id", task) != task
            or type(receipt.get("execution_pending")) is not bool):
        return None
    for row in ledger["agent_dispatches"]:
        if row["tool"] != "mcp__mino__case_run" or row.get("receipt", {}).get("task_id") != task:
            continue
        if row["state"] == "terminal" and receipt["execution_pending"]:
            return None
        if row.get("workflow_id") and row["workflow_id"] == ledger.get("workflow_id"):
            observe_resource_wait(ledger, receipt)
        row["state"] = "waiting" if receipt["execution_pending"] else "terminal"
        if isinstance(receipt.get("version"), str) and len(receipt["version"]) <= 512:
            row["receipt"]["version"] = receipt["version"]
        row["updated_at"] = now
    return receipt


def _debug_progress(ledger, args, receipt, now):
    command = receipt.get("command")
    session = args.get("session_id")
    request = args.get("client_request_id")
    if (not isinstance(command, dict) or command.get("request_id") != request
            or receipt.get("session_id") != session):
        return
    phase = command.get("state")
    phases = ("queued", "running", "completed")
    if phase not in phases:
        return
    for row in ledger["agent_dispatches"]:
        if (row["tool"] != "mcp__mino__debug_case_execute"
                or row["request"].get("session_id") != session
                or row["request"].get("client_request_id") != request):
            continue
        saved = row.setdefault("receipt", {})
        prior = saved.get("command_state")
        if ((row["state"] == "terminal" and phase != "completed")
                or (prior in phases and phases.index(prior) > phases.index(phase))):
            continue
        row["state"] = "terminal" if phase == "completed" else "waiting"
        ledger.setdefault("first_dispatch_at", now)
        saved.update(session_id=session, client_request_id=request, command_state=phase)
        version = receipt.get("next_version")
        if type(version) is int and version >= saved.get("next_version", 0):
            saved["next_version"] = version
        row["updated_at"] = now


def observe(ledger: dict, marker: dict, payload: dict, now: float) -> dict | None:
    """Correlate observations before exposing a task view to the wait tracker."""
    args = payload.get("tool_input")
    name = str(payload.get("tool_name") or "")
    if not isinstance(args, dict) or not name.startswith("mcp__mino__"):
        return None
    owner = marker.get("agent_task_id")
    if args.get("agent_task_id") and owner and args["agent_task_id"] != owner:
        return None
    if args.get("workflow_id") and args["workflow_id"] != ledger.get("workflow_id"):
        return None

    identities = dispatch_identities(args)
    response = payload.get("tool_response")
    receipt = execution_receipt(response, admission=name == "mcp__mino__task_admission")
    rows = ledger.setdefault("agent_dispatches", [])
    if name in DISPATCH_TOOLS:
        receipt = _submission(ledger, name, identities, response, receipt, marker, now)
    elif name == "mcp__mino__task_admission" and receipt is not None:
        _recover_admission(ledger, args.get("request_id"), receipt, marker, now)
    elif name in {"mcp__mino__task_wait", "mcp__mino__task_snapshot", "mcp__mino__task_get"} and receipt is not None:
        receipt = _task_progress(ledger, args.get("task_id"), receipt, now)
    if name in {"mcp__mino__debug_case_execute", "mcp__mino__debug_case_status", "mcp__mino__debug_case_wait"} and receipt is not None:
        _debug_progress(ledger, args, receipt, now)
    if identities:
        ledger["last_agent_observation"] = {"tool": name, "identities": identities, "at": now,
                                            "accepted": receipt is not None}
    if not capacity_exhausted(rows):
        ledger.pop("agent_dispatch_capacity_exhausted", None)
    return receipt
