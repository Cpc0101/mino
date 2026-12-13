"""Workflow transitions for a validated binding; no I/O or implicit clock.

The caller owns the working ledger. Updates never modify an incoming receipt.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

from mino_context import NO_PROGRESS_SECONDS
from mino_dispatch import observe_resource_wait

RECOVERY_ACTIONS = {"inspect_existing_repo", "verify_source_identity", "classify_source_mismatch"}


def observe_business_progress(ledger: dict, progress: dict | None, now: float) -> None:
    if (not isinstance(progress, dict) or progress.get('authority') != 'original_admitted_formal_receipts'
            or not isinstance(progress.get('decision_fingerprint'), str)
            or type(progress.get('formal_case_verdicts')) is not int):
        return
    previous = ledger.get('business_progress', {})
    changed = (progress['formal_case_verdicts'] > 0 and
               progress['decision_fingerprint'] != previous.get('decision_fingerprint') and
               (progress['formal_case_verdicts'] >= previous.get('formal_case_verdicts', 0)
                or bool(progress.get('last_decision_at') and
                        progress['last_decision_at'] > previous.get('last_decision_at', ''))))
    ledger.setdefault('business_observed_since', ledger.get('first_dispatch_at') or ledger.get('budget_started_at') or now)
    if changed:
        ledger['last_business_progress_at'] = now
        ledger['business_progress_tool_watermark'] = ledger.get('tool_calls', 0)
    ledger['business_progress'] = {k: progress[k] for k in (
        'authority', 'formal_case_verdicts', 'assertions_judged_cases', 'judgment_fingerprint',
        'decision_fingerprint', 'source_writeback_verified', 'dispatch_accepted', 'all_targets_decided',
        'last_decision_at') if k in progress}


def apply_task_view(ledger: dict, view: dict, now: float, *, waited: bool = False) -> bool:
    """Ignore unrelated tasks, and never reopen a terminal attempt on a stale poll."""
    original = ledger.get("waiting_task_id")
    admitted = [row for row in ledger.get("agent_dispatches", [])
            if row.get("tool") == "mcp__mino__case_run" and row.get("workflow_id") == ledger.get("workflow_id")
            and row.get("receipt", {}).get("task_id") == view["task_id"]
            and row.get("state") in {"accepted", "waiting", "terminal"}]
    if view["execution_pending"] and any(row["state"] == "terminal" for row in admitted):
        return False
    if original and original != view["task_id"]:
        if ledger.get("waiting_for_task") is True or not admitted:
            return False
    elif not original and not admitted:
        return False
    if ledger.get("waiting_version") != view["version"]:
        ledger["stagnant_continuations"] = 0
        ledger["last_agent_progress_at"] = now
        ledger.pop("stop_checkpoint", None)
        ledger.pop("waiting_poll_timed_out", None)
    elif waited and view.get("execution_pending") is True and view.get("wait_timed_out") is True:
        ledger["waiting_poll_timed_out"] = view["task_id"]
        last = ledger.get("last_agent_progress_at", ledger.get("budget_started_at"))
        if type(last) in (int, float) and now - last < NO_PROGRESS_SECONDS:
            ledger["stagnant_continuations"] = 0
    if view.get("execution_pending") is not True:
        ledger.pop("waiting_poll_timed_out", None)
    ledger.update(waiting_task_id=view["task_id"], waiting_version=view["version"],
                  waiting_for_task=view["execution_pending"] is True)
    observe_resource_wait(ledger, view)
    return True


def recoverable_action(raw: dict) -> str:
    recovery = raw.get("recovery")
    recovery = recovery if isinstance(recovery, dict) else {}
    required = recovery.get("required_action") or raw.get("required_action")
    action = required.get("action") if isinstance(required, dict) else required
    if (isinstance(action, str) and action in RECOVERY_ACTIONS
            and not (raw.get("unresolved_writes") or raw.get("unresolved_write_count")
                     or raw.get("external_blocked") or raw.get("unknown_writes") or raw.get("paused"))):
        return action
    return ""


def external_block(raw: dict) -> bool:
    return bool(raw.get("external_blocked") or raw.get("unresolved_writes") or raw.get("unknown_writes")
                or raw.get("blocked") is True and not recoverable_action(raw))


def normalize_envelope(raw: Any) -> dict | None:
    if not isinstance(raw, dict):
        return None
    workflow_id = raw.get("workflow_id")
    if not isinstance(workflow_id, str) or not workflow_id.strip():
        return None
    terminal = raw.get("terminal") is True
    paused = raw.get("paused") is True
    recovery = recoverable_action(raw)
    blocked = raw.get("blocked") is True and not recovery
    required = (raw.get("required") is True or bool(recovery)) and not (terminal or paused or blocked)
    next_units = raw.get("next_units")
    return {
        "required": required,
        "workflow_id": workflow_id.strip()[:128],
        "original_goal": str(raw.get("original_goal") or "")[:500],
        "plan_hash": str(raw.get("plan_hash") or "")[:64],
        "current_phase": str(raw.get("current_phase") or "")[:80],
        "next_action": (recovery or str(raw.get("next_action") or ""))[:800],
        "recovery_action": recovery,
        "external_blocked": external_block(raw),
        "next_units": [str(u)[:128] for u in next_units[:20]] if isinstance(next_units, list) else [],
        "state_token": str(raw.get("state_token") or "")[:64],
        "terminal": terminal,
        "paused": paused,
        "blocked": blocked,
        "reason": str(raw.get("reason") or "")[:500],
        "delivery_status": str(raw.get("delivery_status") or "")[:40],
        "business_progress": raw.get('business_progress') or (raw.get('coverage') or {}).get('business_progress'),
        **{k: raw[k] for k in ("unresolved_writes", "unknown_writes") if k in raw},
    }


def _execution_snapshot(ledger: dict, view: dict) -> tuple[dict, dict]:
    action = view["next_action"]
    execution_state = view.get("execution_state", ledger.get("execution_state"))
    execution_state = execution_state if isinstance(execution_state, dict) else {}
    combined = {**execution_state, **view, **action}
    for field in ("unresolved_writes", "unknown_writes", "active_attempts"):
        if field in combined and not execution_state.get("complete", False):
            # Partial previews cannot discard an identity omitted by pagination.
            previous = ledger.get(field, [])
            values = combined[field]
            if isinstance(previous, list) and isinstance(values, list):
                values = previous + values
            if isinstance(values, list):
                combined[field] = list({json.dumps(item, sort_keys=True): item for item in values}.values())
    return execution_state, combined


def _execution_identity(ledger: dict, query: dict, action: dict, combined: dict,
                        same_workflow: bool) -> tuple[str, str]:
    """A new rerun cannot inherit an old execution's request or task ID."""
    prior_rerun = ledger.get("rerun_recovery_context", {})
    previous_query = prior_rerun.get("execution_query") or ledger.get("execution_query", {})
    same_rerun = (same_workflow and bool(query.get("rerun_request_id"))
                  and query.get("rerun_request_id") == previous_query.get("rerun_request_id")
                  and query.get("rerun_case_ids") == previous_query.get("rerun_case_ids"))
    identities = combined.get("unresolved_writes", []) or combined.get("active_attempts", [])
    tasks = {item.get("task_id") for item in identities if isinstance(item, dict) and item.get("task_id")} if isinstance(identities, list) else set()
    retained_task = prior_rerun.get("task_id") if same_rerun else ""
    retained_request = prior_rerun.get("client_request_id") if same_rerun else ""
    new_rerun = bool(query.get("rerun_request_id") and query["rerun_request_id"] != previous_query.get("rerun_request_id"))
    if same_workflow and not new_rerun:
        retained_task = retained_task or ledger.get("execution_task_id", "")
        retained_request = retained_request or ledger.get("execution_client_request_id", "")
    task_id = action.get("task_id") or (next(iter(tasks)) if len(tasks) == 1 else "") or retained_task
    client_request_id = action.get("client_request_id") or retained_request
    return task_id, client_request_id


def _execution_query(query: dict) -> dict:
    args = {k: v[:128] for k, v in query.items()
            if k in {"case_order", "environment", "app_id", "surface", "expected_sheet_id",
                     "expected_spreadsheet_token"} and isinstance(v, str)}
    rerun_ids, rerun_request = query.get("rerun_case_ids"), query.get("rerun_request_id")
    if (isinstance(rerun_ids, list) and rerun_ids and all(isinstance(unit, str) for unit in rerun_ids)
            and isinstance(rerun_request, str) and rerun_request):
        args.update(rerun_case_ids=list(rerun_ids), rerun_request_id=rerun_request)
    return args


def execution_envelope(ledger: dict, query: dict, view: dict) -> dict:
    """Project the execution preview onto the same transition used by continuation receipts."""
    action = view["next_action"]
    execution_state, combined = _execution_snapshot(ledger, view)
    safety = {k: combined.get(k, ledger.get(k)) for k in ("unresolved_writes", "unknown_writes", "external_blocked")}
    safety["external_blocked"] = combined.get("external_blocked", False)
    unit = str(action.get("case_id") or "")[:128]
    reason = str(action.get("reason_code") or "")[:128]
    pending = action.get("action") in {"run_formal", "run_full_manifest", "wait_formal", "review_formal",
                                       "writeback", "reconcile_writeback", "report"}
    required_action = action.get("required_action")
    required_action = required_action if isinstance(required_action, dict) else {}
    recovery = recoverable_action({**combined, **safety}) if action.get("action") == "blocked" else ""
    external = external_block({**combined, **safety, "blocked": action.get("action") == "blocked"})
    external = external or bool(execution_state.get("unresolved_write_count"))
    waiting = action.get("action") == "wait_formal"
    same_workflow = ledger.get("workflow_id") == view["workflow_id"]
    task_id, client_request_id = _execution_identity(ledger, query, action, combined, same_workflow)
    checkpoint = [view["workflow_id"], query.get("case_order", "locked"),
                  action.get("action"), unit, reason, task_id, action.get("revision"), recovery,
                  query.get("rerun_case_ids"), query.get("rerun_request_id"), client_request_id,
                  required_action, execution_state, view.get("revision")]
    token = hashlib.sha256(json.dumps(checkpoint, ensure_ascii=False).encode()).hexdigest()
    delivered_query = (action.get("action") == "report" and ledger.get("query_delivery_confirmed")
                       and ledger.get("checkpoint_report", {}).get("state_token") == token)
    no_progress_reads = (int(ledger.get("recovery_no_progress_reads") or 0) + 1
                         if recovery and ledger.get("state_token") == token else 0)
    args = _execution_query(query)
    envelope = {"workflow_id": view["workflow_id"], "state_token": token,
        "current_phase": 'binding_recovery' if recovery else 'execution',
        "required": (pending and not delivered_query) or bool(recovery), "blocked": action.get("action") == "blocked" and not recovery,
        "paused": False, "terminal": False, "recovery_action": recovery, "external_blocked": external,
        "report_pending": action.get("action") == "report" and not delivered_query, "query_complete": action.get("action") == "report",
        "query_delivery_confirmed": bool(delivered_query), "execution_state": execution_state,
        "recovery_no_progress_reads": no_progress_reads,
        "next_action": f"{recovery or action.get('action', '')}: {unit}", "next_units": [unit] if unit else [],
        "reason": reason, "execution_query": args, "execution_checkpoint": True,
        "execution_action": action.get("action", ""), "execution_task_id": task_id,
        "execution_revision": action.get("revision") or (ledger.get("execution_revision", "") if same_workflow else ""),
        "execution_required_action": required_action,
        "execution_client_request_id": client_request_id,
        "waiting_for_task": waiting, "waiting_task_id": (action.get("task_id") if waiting else
            ledger.get("waiting_task_id", "") if recovery else ""),
        "waiting_version": (ledger.get("waiting_version", "")
                            if recovery or waiting and ledger.get("waiting_task_id") == action.get("task_id") else "")}
    envelope.update({k: combined[k] for k in ("unresolved_writes", "unknown_writes", "active_attempts") if k in combined})
    if "rerun_request_id" in args:
        # Recovery identity survives a server-directed change of active query.
        envelope["rerun_recovery_context"] = {"workflow_id": view["workflow_id"], "execution_query": args,
                                             "task_id": task_id, "client_request_id": client_request_id}
    envelope["business_progress"] = view.get("business_progress")
    return envelope


def continuation_envelope(ledger: dict, profile: str, envelope: dict) -> dict | None:
    """A generic success cannot replace a more precise execute-only checkpoint."""
    if ledger.get("workflow_id") != envelope["workflow_id"]:
        return dict(envelope, execution_checkpoint=False, execution_query={})
    if profile != "execute-only":
        return dict(envelope, execution_checkpoint=False)
    if ledger.get("execution_checkpoint") and not (envelope["terminal"] or envelope["paused"] or envelope["blocked"]):
        return None
    return envelope


def apply_envelope(ledger: dict, session_id: str, envelope: dict, now: float) -> None:
    """The caller has verified the workflow ID and the current turn binding."""
    token = envelope["state_token"]
    progressed = not ledger or ledger.get("state_token") != token
    # Some servers retain the source token while a dependency is resolved.
    # A bound authoritative unblock invalidates the old handoff, not write receipts.
    resumed = (envelope.get("required") is True
               and any(ledger.get(key) for key in ("blocked", "paused", "external_blocked"))
               and not any(envelope.get(key) for key in
                           ("blocked", "paused", "external_blocked", "terminal")))
    envelope = envelope.copy()
    if (ledger.get("report_pending") and "report_pending" not in envelope
            and not (envelope["terminal"] or envelope["paused"] or envelope["blocked"])):
        envelope["required"] = True
    progress = envelope.pop('business_progress', None)
    observe_business_progress(ledger, progress, now)
    ledger.update(envelope)
    ledger["checkpoint_pending"] = False
    ledger["awaiting_classification"] = False
    ledger["session_id"] = session_id
    ledger["updated_at"] = now
    ledger["continuations"] = int(ledger.get("continuations") or 0)
    # Identical reads do not reset stagnation; an authoritative unblock does.
    if progressed or resumed:
        ledger["stagnant_continuations"] = 0
        ledger.pop("stop_checkpoint", None)
    else:
        ledger["stagnant_continuations"] = int(ledger.get("stagnant_continuations") or 0)
    if envelope["terminal"]:
        ledger["report_pending"] = False


def apply_report(ledger: dict, workflow_id: str, query: dict, receipt: dict) -> bool:
    if (not workflow_id or workflow_id != query.get("workflow_id") or receipt["workflow_id"] != workflow_id
            or receipt["final"] != query.get("final", False)):
        return False
    ledger["checkpoint_report"] = {"report_id": receipt["report_id"], "final": receipt["final"],
        "workflow_id": receipt["workflow_id"], "execution_query": ledger.get("execution_query", {}),
        "state_token": ledger.get("state_token", ""), "coverage": receipt.get("coverage")}
    scope = ledger.get("execution_query", {})
    if (ledger.get("report_pending") and ledger.get("query_complete") and not receipt["final"]
            and scope.get("rerun_request_id") and scope.get("rerun_case_ids")):
        ledger.update(report_pending=False, query_delivery_confirmed=True, required=False)
    return True


def count_continuation(ledger: dict, now: float) -> None:
    ledger["continuations"] = int(ledger.get("continuations") or 0) + 1
    ledger["stagnant_continuations"] = int(ledger.get("stagnant_continuations") or 0) + 1
    ledger["last_continuation_at"] = now
