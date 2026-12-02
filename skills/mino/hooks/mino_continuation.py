#!/usr/bin/env python3
"""Shared state for Mino Codex hooks: session marker, workflow ledger, output parsing.

Installed next to the event hooks under ``$CODEX_HOME/hooks``. Hooks are soft
client-side continuation: they keep an already-started Mino test workflow
within an explicitly classified testing turn. A new user message detaches
that turn before reclassification. They never claim Nexus runs an agent itself.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any

MARKER_TTL_SECONDS = 86400
MAX_CONTINUATIONS = 32
MAX_STAGNANT_CONTINUATIONS = 2
MAX_ENVELOPE_CHARS = 262144
MAX_TOOL_TEXT_CHARS = 250000
MAX_TOOL_CALLS = 200
MAX_AUTONOMOUS_SECONDS = 1800

RECOVERY_ACTIONS = {"inspect_existing_repo", "verify_source_identity", "classify_source_mismatch"}
RECOVERY_REASONS = {"script_binding_missing", "workflow_environment_reuse_scope_mismatch",
                    "workflow_source_unverified", "workflow_scope_source_mismatch",
                    "workflow_source_identity_mismatch", "workflow_writeback_source_mismatch",
                    "workflow_reuse_plan_source_mismatch"}

_TERMINAL_DELIVERY = {"delivered", "delivered_with_findings", "delivered_with_gaps"}


def effective_tool(payload: dict) -> dict:
    """Unwrap the static MCP gateway before client-side routing checks."""
    if payload.get("tool_name") != "mcp__mino__tool_invoke":
        return payload
    args = payload.get("tool_input")
    if not isinstance(args, dict) or not isinstance(args.get("name"), str) or not isinstance(args.get("arguments"), dict):
        return payload
    nested = dict(args["arguments"])
    if args.get("agent_task_id"):
        nested.setdefault("agent_task_id", args["agent_task_id"])
    return {**payload, "tool_name": "mcp__mino__" + args["name"].replace(".", "_"), "tool_input": nested}


def _text_chars(value: Any) -> int:
    if isinstance(value, str):
        return len(value)
    if isinstance(value, dict):
        if value.get("type") == "image":
            return 0
        return sum(_text_chars(item) for key, item in value.items() if key not in {"image_base64", "image_url"})
    if isinstance(value, list):
        return sum(_text_chars(item) for item in value)
    return 0


def record_tool_cost(session_id: str, payload: dict) -> None:
    if not marker_active(session_id):
        return
    ledger = read_ledger(session_id)
    if not ledger:
        marker = read_json(marker_path(session_id))
        ledger = {"session_id": session_id, "workflow_id": marker.get("workflow_id", "")}
    ledger["tool_calls"] = int(ledger.get("tool_calls") or 0) + 1
    ledger["tool_text_chars"] = int(ledger.get("tool_text_chars") or 0) + _text_chars(payload.get("tool_response")) + _text_chars(payload.get("tool_input"))
    ledger.setdefault("budget_started_at", time.time())
    write_ledger(session_id, ledger)


def find_task_view(value: Any, depth: int = 0) -> dict | None:
    if depth > 8:
        return None
    if isinstance(value, str):
        parsed = _parse(value)
        return find_task_view(parsed, depth + 1) if not isinstance(parsed, str) else None
    if isinstance(value, dict):
        if isinstance(value.get("task_id"), str) and isinstance(value.get("version"), str) and "execution_pending" in value:
            return value
        values = value.values()
    elif isinstance(value, list):
        values = value[:64]
    else:
        return None
    for item in values:
        found = find_task_view(item, depth + 1)
        if found is not None:
            return found
    return None


def record_task_view(session_id: str, view: dict) -> None:
    if not marker_active(session_id):
        return
    ledger = read_ledger(session_id)
    original = ledger.get("waiting_task_id")
    if original and original != view["task_id"]:
        return
    if ledger.get("waiting_version") != view["version"]:
        ledger["stagnant_continuations"] = 0
    ledger.update(waiting_task_id=view["task_id"], waiting_version=view["version"],
                  waiting_for_task=view["execution_pending"] is True)
    write_ledger(session_id, ledger)


def session_key(value: Any) -> str | None:
    if not isinstance(value, str) or not value.strip() or len(value) > 512:
        return None
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def hooks_dir() -> Path:
    return Path(__file__).resolve().parent


def marker_path(session_id: str) -> Path | None:
    key = session_key(session_id)
    return hooks_dir() / "mino-test-sessions" / f"{key}.json" if key else None


def ledger_path(session_id: str) -> Path | None:
    key = session_key(session_id)
    return hooks_dir() / "mino-test-runs" / f"{key}.json" if key else None


def read_json(path: Path | None) -> dict:
    if path is None:
        return {}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return {}
    return value if isinstance(value, dict) else {}


def atomic_write(path: Path, payload: dict, mode: int = 0o600) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(name, mode)
        os.replace(name, path)
    except Exception:
        try:
            os.unlink(name)
        except OSError:
            pass
        raise


def marker_active(session_id: str) -> bool:
    path = marker_path(session_id)
    if path is None:
        return False
    state = read_json(path)
    expires = state.get("expires_at")
    now = time.time()
    return (state.get("session_id") == session_id and type(expires) in (int, float)
            and now < expires <= now + MARKER_TTL_SECONDS)


def activate(session_id: str, workflow_id: str = "") -> None:
    path = marker_path(session_id)
    if path is None:
        return
    previous = read_json(path) if marker_active(session_id) else {}
    payload = {"session_id": session_id, "expires_at": time.time() + MARKER_TTL_SECONDS}
    if previous.get("profile") in {"execute-only", "testing"}:
        payload["profile"] = previous["profile"]
    if previous.get("agent_task_id"):
        payload["agent_task_id"] = previous["agent_task_id"]
    if workflow_id:
        payload["workflow_id"] = workflow_id
    atomic_write(path, payload, 0o600)


def deactivate(session_id: str) -> None:
    path = marker_path(session_id)
    if path is not None:
        try:
            path.unlink()
        except OSError:
            pass


def read_ledger(session_id: str) -> dict:
    return read_json(ledger_path(session_id))


def write_ledger(session_id: str, ledger: dict) -> None:
    path = ledger_path(session_id)
    if path is not None:
        atomic_write(path, ledger, 0o600)


def _parse(value: Any) -> Any:
    if not isinstance(value, str) or len(value) > MAX_ENVELOPE_CHARS:
        return value
    head = value.lstrip()[:1]
    if head not in ("{", "["):
        return value
    try:
        return json.loads(value)
    except ValueError:
        return value


def successful_agent_task(value: Any, success: bool = False, depth: int = 0) -> dict | None:
    """Read a task view only through successful MCP/HTTP result envelopes."""
    if depth > 8:
        return None
    if isinstance(value, str):
        parsed = _parse(value)
        return successful_agent_task(parsed, success, depth + 1) if not isinstance(parsed, str) else None
    if isinstance(value, dict):
        if (value.get("isError") is True or value.get("ok") is False or value.get("error")
                or ("code" in value and value["code"] != 200)):
            return None
        success = success or value.get("ok") is True or value.get("isError") is False
        if (success and isinstance(value.get("task_id"), str) and type(value.get("revision")) is int
                and value.get("intent") in {"full", "execute_only"} and isinstance(value.get("activity_plan"), list)):
            return value
        items = [value[k] for k in ("result", "data", "structuredContent", "content", "text") if k in value]
    elif isinstance(value, list):
        items = value[:64]
    else:
        return None
    for item in items:
        found = successful_agent_task(item, success, depth + 1)
        if found is not None:
            return found
    return None


def sync_reconfigured_profile(session_id: str, query: dict, response: Any) -> bool:
    """Synchronize an active same-task execute-only guard after a committed CAS."""
    if not marker_active(session_id):
        return False
    marker = read_json(marker_path(session_id))
    ledger = read_ledger(session_id)
    expected = query.get("expected_revision")
    task_id = marker.get("agent_task_id") or ledger.get("agent_task_id")
    plan = query.get("activity_plan")
    if (marker.get("profile") != "execute-only" or ledger.get("awaiting_classification")
            or not task_id or query.get("task_id") != task_id
            or query.get("intent") != "full" or not isinstance(plan, list) or "authoring" not in plan
            or not isinstance(query.get("event_id"), str) or not query["event_id"].strip()
            or type(expected) is not int or expected < 0):
        return False
    view = successful_agent_task(response)
    if (view is None or view["task_id"] != task_id or view["intent"] != "full"
            or view["activity_plan"] != plan or view["revision"] <= expected
            or view.get("reported_status", view.get("status")) in {"completed", "failed", "cancelled"}):
        return False
    marker["profile"] = "testing"
    atomic_write(marker_path(session_id), marker)
    hard_blocked = bool(ledger.get("external_blocked") or ledger.get("unresolved_writes") or ledger.get("unknown_writes"))
    ledger.update(suspended_profile="testing", execution_checkpoint=False, recovery_action="",
                  reconfigure_event_id=query["event_id"], agent_task_revision=view["revision"],
                  current_phase="authoring", next_action=str(view.get("next_action") or
                      "Recover the original bounded work package and authoring next_actions"),
                  blocked=hard_blocked, reason=ledger.get("reason", "") if hard_blocked else "",
                  required=not (hard_blocked or ledger.get("paused") or ledger.get("terminal")))
    ledger["stagnant_continuations"] = 0
    ledger.pop("stop_notice_sent", None)
    write_ledger(session_id, ledger)
    return True


def find_continuation(value: Any, depth: int = 0) -> dict | None:
    """Find the first ``continuation`` object in a tool response of unknown shape."""
    if depth > 8:
        return None
    if isinstance(value, str):
        return find_continuation(_parse(value), depth + 1)
    if isinstance(value, dict):
        if (value.get("isError") is True or value.get("ok") is False or value.get("error")
                or ("code" in value and value["code"] != 200)):
            return None
        candidate = value.get("continuation")
        if isinstance(candidate, dict) and "required" in candidate:
            return candidate
        for item in value.values():
            found = find_continuation(item, depth + 1)
            if found is not None:
                return found
        return None
    if isinstance(value, list):
        for item in value[:64]:
            found = find_continuation(item, depth + 1)
            if found is not None:
                return found
    return None


def find_execution_view(value: Any, depth: int = 0) -> dict | None:
    if depth > 8:
        return None
    if isinstance(value, str):
        parsed = _parse(value)
        return find_execution_view(parsed, depth + 1) if not isinstance(parsed, str) else None
    if isinstance(value, dict):
        if (value.get("isError") is True or value.get("ok") is False or value.get("error")
                or ("code" in value and value["code"] != 200)):
            return None
        if isinstance(value.get("workflow_id"), str) and isinstance(value.get("next_action"), dict) and "case_order" in value:
            return value
        items = value.values()
    elif isinstance(value, list):
        items = value[:64]
    else:
        return None
    for item in items:
        found = find_execution_view(item, depth + 1)
        if found is not None:
            return found
    return None


def recoverable_action(raw: dict) -> str:
    recovery = raw.get("recovery")
    recovery = recovery if isinstance(recovery, dict) else {}
    required = recovery.get("required_action") or raw.get("required_action")
    action = required.get("action") if isinstance(required, dict) else required
    reason = raw.get("reason_code") or raw.get("reason") or recovery.get("reason_code")
    if (isinstance(action, str) and isinstance(reason, str)
            and action in RECOVERY_ACTIONS and reason in RECOVERY_REASONS
            and not (raw.get("unresolved_writes") or raw.get("external_blocked") or raw.get("unknown_writes"))):
        return action
    return ""


def external_block(raw: dict) -> bool:
    reason = raw.get("reason_code") or raw.get("reason") or ""
    return bool(raw.get("external_blocked") or raw.get("unresolved_writes") or raw.get("unknown_writes")
                or raw.get("blocked") is True and (not isinstance(reason, str) or reason not in RECOVERY_REASONS))


def record_execution_view(session_id: str, query: dict, view: dict) -> None:
    action = view["next_action"]
    unit = str(action.get("case_id") or "")[:128]
    reason = str(action.get("reason_code") or "")[:128]
    pending = action.get("action") in {"run_formal", "run_full_manifest", "wait_formal", "review_formal",
                                       "writeback", "reconcile_writeback"}
    required_action = action.get("required_action")
    required_action = required_action if isinstance(required_action, dict) else {}
    recovery = recoverable_action({**view, **action}) if action.get("action") == "blocked" else ""
    external = external_block({**view, **action, "blocked": action.get("action") == "blocked"})
    waiting = action.get("action") == "wait_formal"
    ledger = read_ledger(session_id)
    prior_rerun = ledger.get("rerun_recovery_context", {})
    previous_query = prior_rerun.get("execution_query") or ledger.get("execution_query", {})
    same_rerun = (ledger.get("workflow_id") == view["workflow_id"] and bool(query.get("rerun_request_id"))
                  and query.get("rerun_request_id") == previous_query.get("rerun_request_id")
                  and query.get("rerun_case_ids") == previous_query.get("rerun_case_ids"))
    task_id = action.get("task_id") or ((prior_rerun.get("task_id") or ledger.get("execution_task_id", "")) if same_rerun else "")
    client_request_id = action.get("client_request_id") or ((prior_rerun.get("client_request_id") or ledger.get("execution_client_request_id", "")) if same_rerun else "")
    checkpoint = [view["workflow_id"], query.get("case_order", "locked"),
                  action.get("action"), unit, reason, task_id, action.get("revision"), recovery,
                  query.get("rerun_case_ids"), query.get("rerun_request_id"), client_request_id,
                  required_action.get("arguments")]
    token = hashlib.sha256(json.dumps(checkpoint, ensure_ascii=False).encode()).hexdigest()
    no_progress_reads = (int(ledger.get("recovery_no_progress_reads") or 0) + 1
                         if recovery and ledger.get("state_token") == token else 0)
    args = {k: v[:128] for k, v in query.items()
            if k in {"case_order", "environment", "app_id", "surface", "expected_sheet_id",
                     "expected_spreadsheet_token"} and isinstance(v, str)}
    rerun_ids, rerun_request = query.get("rerun_case_ids"), query.get("rerun_request_id")
    if (isinstance(rerun_ids, list) and rerun_ids and all(isinstance(unit, str) for unit in rerun_ids)
            and isinstance(rerun_request, str) and rerun_request):
        args.update(rerun_case_ids=list(rerun_ids), rerun_request_id=rerun_request)
    envelope = {"workflow_id": view["workflow_id"], "state_token": token,
        "required": pending or bool(recovery), "blocked": action.get("action") == "blocked" and not recovery,
        "paused": False, "terminal": False, "recovery_action": recovery, "external_blocked": external,
        "recovery_no_progress_reads": no_progress_reads,
        "next_action": f"{recovery or action.get('action', '')}: {unit}", "next_units": [unit] if unit else [],
        "reason": reason, "execution_query": args, "execution_checkpoint": True,
        "execution_action": action.get("action", ""), "execution_task_id": task_id,
        "execution_required_action": required_action,
        "execution_client_request_id": client_request_id,
        "waiting_for_task": waiting, "waiting_task_id": (action.get("task_id") if waiting else
            read_ledger(session_id).get("waiting_task_id", "") if recovery else ""),
        "waiting_version": (read_ledger(session_id).get("waiting_version", "")
                            if recovery or waiting and read_ledger(session_id).get("waiting_task_id") == action.get("task_id") else "")}
    combined = {**view, **action}
    envelope.update({k: combined[k] for k in ("unresolved_writes", "unknown_writes") if k in combined})
    if "rerun_request_id" in args:
        # Recovery identity survives a server-directed change of active query.
        envelope["rerun_recovery_context"] = {"workflow_id": view["workflow_id"], "execution_query": args,
                                             "task_id": task_id, "client_request_id": client_request_id}
    update_from_response(session_id, envelope)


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
        **{k: raw[k] for k in ("unresolved_writes", "unknown_writes") if k in raw},
    }


def update_from_response(session_id: str, envelope: dict) -> dict:
    """Persist the latest continuation envelope for one Codex session."""
    ledger = read_ledger(session_id)
    token = envelope["state_token"]
    progressed = not ledger or ledger.get("state_token") != token
    active = marker_active(session_id)
    marker = read_json(marker_path(session_id))
    binding = marker.get("workflow_id") or ledger.get("workflow_id")
    if binding and binding != envelope["workflow_id"]:
        return ledger
    ledger.update(envelope)
    ledger["checkpoint_pending"] = False
    ledger["awaiting_classification"] = not active
    ledger["session_id"] = session_id
    ledger["updated_at"] = time.time()
    ledger["continuations"] = int(ledger.get("continuations") or 0)
    # Only a changed state token proves forward progress. Re-reading an
    # unchanged workflow must not reset the stagnation counter, otherwise the
    # Stop hook can block forever without the task advancing.
    if progressed:
        ledger["stagnant_continuations"] = 0
        ledger.pop("stop_notice_sent", None)
    else:
        ledger["stagnant_continuations"] = int(ledger.get("stagnant_continuations") or 0)
    write_ledger(session_id, ledger)
    if envelope["terminal"] or envelope["paused"] or envelope["blocked"]:
        marker = read_json(marker_path(session_id))
        if envelope["terminal"] or marker.get("profile") != "execute-only":
            deactivate(session_id)
    elif active and envelope["required"]:
        activate(session_id, envelope["workflow_id"])
    elif active and marker.get("profile") != "execute-only":
        deactivate(session_id)
    return ledger


def execution_context(ledger: dict) -> str:
    workflow_id = ledger.get("workflow_id", "")
    if ledger.get("recovery_action"):
        return recovery_context(ledger)
    query = ledger.get("execution_query", {})
    detail = json.dumps({**query, "section": "execution", "workflow_id": workflow_id}, ensure_ascii=False)
    request_identity = (" Retain admitted task_id=" + str(ledger.get("execution_task_id", ""))
                        + "; client_request_id=" + str(ledger.get("execution_client_request_id", ""))
                        + ". Only an explicit new user retest request gets a new attempt; "
                        "recover an admitted old request read-only, never replace its request ID.")
    request_context = " Retain execution query=" + detail + "." + request_identity
    retained = ledger.get("rerun_recovery_context")
    if isinstance(retained, dict) and retained.get("execution_query") != query:
        request_context += " Original admitted rerun recovery identity=" + json.dumps(retained, ensure_ascii=False) + "."
    action = ledger.get("execution_action")
    if action in {"writeback", "reconcile_writeback"}:
        required = ledger.get("execution_required_action", {})
        tool = "case_sheet_reconcile" if action == "reconcile_writeback" else "case_sheet_writeback"
        arguments = required.get("arguments", {})
        mechanism = (
            "Reconcile the original durable writeback_id read-only; never replay an unknown write, "
            "create a replacement writeback or redispatch the admitted test."
            if action == "reconcile_writeback" else
            "Use the original linked agent_task_id, judged sealed-evidence candidate and verified result-column binding. "
            "Only a confirmed durable receipt completes writeback; acceptance is not confirmation."
        )
        return ("[Mino execute-only " + action + "] Follow " + tool + " arguments="
                + json.dumps(arguments, ensure_ascii=False) + ". " + mechanism + request_context
                + " After an evidenced receipt change, refresh the original request once and follow the server transition. "
                "Do not repeatedly read an unchanged query or replace the rerun identity. "
                "Server report means query complete, not PASS or final workflow delivery. "
                "Unresolved writes and exhausted budgets require a non-final checkpoint. A user task switch takes precedence.")
    if ledger.get("execution_action") == "review_formal":
        return ("[Mino execute-only review_formal] Read original sealed evidence for task_id="
                + str(ledger.get("execution_task_id", ""))
                + "; finish judgment, required receipts and pending writeback/reconciliation. "
                "Task termination alone is not delivery; do not redispatch the admitted request."
                + request_context
                + " Keep this query as recovery identity, not a polling requirement. "
                "Do not repeatedly read the same review query without new evidence. "
                "After evidenced judgment/writeback changes, refresh the original request once and follow the "
                "server-returned completion/query transition. Preserve the rerun identity through reconciliation; "
                "do not drop it to manufacture completion or invent a new request. "
                "If no supported transition is available, deliver a non-final capability checkpoint, not a review loop. "
                "A user task switch takes precedence.")
    if ledger.get("waiting_for_task") and ledger.get("waiting_task_id"):
        return ("[Mino execute-only wait] Retain workflow_id=" + workflow_id + "; wait on task_wait(task_id="
                + str(ledger["waiting_task_id"]) + ", after_version=" + str(ledger.get("waiting_version", ""))
                + "). No change: do not reread workflow, source, catalog, or evidence. On terminal/change, read only needed pages and recover the original next action."
                + request_context + " A user task switch takes precedence.")
    return (
        "[Mino execute-only] This turn is explicitly bound to this test workflow. "
        "Read agent_workflow_get(" + detail + ") for the fixed first case and next action. "
        "Preserve case_order and dispatch bindings. Do not repeat preflight, source reading, "
        "unrelated repository discovery, initialization, or authoring. Resolve missing bindings boundedly; "
        "they do not prove scripts are absent. Manual cases completed is not script implementation. "
        "An explicit human mode correction uses agent_task_reconfigure on the original task, "
        "then a verified, explicit local profile change; preserve locked scope and unknown writes. "
        + request_identity + " "
        "Use the returned stable client_request_id for a new run_full_manifest; never mint a replacement on recovery. "
        "A new user request takes precedence; do not continue after a task switch."
    )


def steer_context(ledger: dict) -> str:
    if ledger.get("recovery_action"):
        return recovery_context(ledger)
    if read_json(marker_path(ledger.get("session_id", ""))).get("profile") == "execute-only":
        return execution_context(ledger)
    return (
        "[Mino test continuation] Continue only while the current request remains bound "
        "to this test task. A new request, pause, cancellation, or task switch takes precedence. "
        f"workflow_id={ledger.get('workflow_id', '')}; "
        f"goal={ledger.get('original_goal', '')}; phase={ledger.get('current_phase', '')}; "
        f"next_action={ledger.get('next_action', '')}; next_units={ledger.get('next_units', [])}. "
        "Use the recorded next action; refresh a bounded workflow section only when it changed or bindings are missing. "
        "Do not recreate the workflow or equate a partial pass with complete coverage."
    )[:1800]


def recovery_context(ledger: dict) -> str:
    return (
        f"[Mino bounded preparation recovery] workflow_id={ledger.get('workflow_id', '')}; "
        f"required_action={ledger.get('recovery_action', '')}; units={ledger.get('next_units', [])}. "
        "Perform this concrete action now: inspect the existing authorized repository's case mapping and fixed revision, "
        "or compare the current requested source identity with the candidate locked provenance. "
        "Do not merely reread the same blocked workflow preview or scan unrelated repositories. "
        "Keep locked source/IDs/order/inputs, original task/attempt/request IDs and unknown writes; no blind write replay. "
        "Record checked paths/source facts and the evidence-driven branch. Existing scripts need verified binding repair; "
        "proven missing scripts need authorized same-task audited reconfigure before authoring. "
        "Wrong-source links need verified role correction, not source replacement. "
        "No-progress/stagnation or call/text/time limits require a non-final checkpoint, never PASS/completion. "
        "A new user request takes precedence."
    )


def stop_reason(ledger: dict) -> str:
    if ledger.get("checkpoint_pending"):
        return (
            "[Mino fresh checkpoint required] This turn was explicitly bound to workflow_id="
            + str(ledger.get("workflow_id", ""))
            + "; recover its bounded original work_package/execution checkpoint now, with saved query="
            + json.dumps(ledger.get("execution_query", {}), ensure_ascii=False)
            + ". Preserve source, scope, profile, request/attempt IDs and unknown writes. "
            "Read-only reconciliation precedes any dispatch; do not initialize, replay writes, "
            "or treat an old terminal/blocker as a fresh verdict. Do not promise future execution "
            "and end the turn before checking the original workflow."
        )
    return steer_context(ledger) + (
        " Continue the unfinished work in this explicitly bound turn. Do not promise future execution and stop. "
        "Stop on delivery, a user task switch/pause/cancellation, a recorded blocker, "
        "or the continuation budget limit."
    )


def budget_note(ledger: dict) -> str:
    if int(ledger.get("tool_text_chars") or 0) >= MAX_TOOL_TEXT_CHARS or int(ledger.get("tool_calls") or 0) >= MAX_TOOL_CALLS:
        return "Mino context budget reached (text characters/tool calls, not billed tokens); preserve the workflow and deliver a non-final checkpoint."
    started = ledger.get("budget_started_at")
    if type(started) in {int, float} and time.time() - started >= MAX_AUTONOMOUS_SECONDS:
        return "Mino autonomous time budget reached; preserve the workflow and deliver a non-final checkpoint for explicit resume, not a completed verdict."
    return ""


def stop_allowed(ledger: dict) -> tuple[bool, str]:
    """Return (allow_stop, note)."""
    if ledger.get("awaiting_classification") or not marker_active(ledger.get("session_id", "")):
        return True, ""
    marker = read_json(marker_path(ledger.get("session_id", "")))
    if not marker.get("workflow_id") or marker["workflow_id"] != ledger.get("workflow_id"):
        return True, ""
    if ledger.get("checkpoint_pending"):
        note = budget_note(ledger)
        if note:
            return True, note
        if int(ledger.get("stagnant_continuations") or 0) >= MAX_STAGNANT_CONTINUATIONS:
            return True, "Mino fresh checkpoint unavailable after bounded recovery; deliver a non-final checkpoint with the concrete capability failure and unblock condition."
        return False, ""
    if not ledger.get("required"):
        return True, ""
    if (ledger.get("terminal") or ledger.get("paused") or ledger.get("blocked")
            or ledger.get("unresolved_writes") or ledger.get("external_blocked") or ledger.get("unknown_writes")):
        return True, ""
    note = budget_note(ledger)
    if note:
        return True, note
    if int(ledger.get("continuations") or 0) >= MAX_CONTINUATIONS:
        return True, "Mino continuation limit reached; preserve original workflow and deliver a non-final checkpoint for explicit resume."
    if int(ledger.get("stagnant_continuations") or 0) >= MAX_STAGNANT_CONTINUATIONS:
        return True, "Mino workflow made no progress across repeated continuations; stop to avoid a loop and deliver a non-final checkpoint with checked evidence and unblock condition."
    if ledger.get("recovery_action") and int(ledger.get("recovery_no_progress_reads") or 0) >= 2:
        return True, "Mino recovery preview reread without new evidence; deliver a non-final checkpoint with inspected paths, concrete gap and unblock condition."
    return False, ""


def record_continuation(session_id: str) -> dict:
    ledger = read_ledger(session_id)
    ledger["continuations"] = int(ledger.get("continuations") or 0) + 1
    ledger["stagnant_continuations"] = int(ledger.get("stagnant_continuations") or 0) + 1
    ledger["last_continuation_at"] = time.time()
    write_ledger(session_id, ledger)
    return ledger
