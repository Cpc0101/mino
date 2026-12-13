"""Continuation, stop and checkpoint policy for a previously validated binding."""
from __future__ import annotations

import hashlib
import json
import os
import re
from typing import Any

from mino_context import next_tool_hint, waiting_stalled
from mino_receipts import _parse

MAX_STAGNANT_CONTINUATIONS = 2
MAX_CHECKPOINT_MESSAGE_CHARS = 262144
MAX_CHECKPOINT_CORRECTIONS = 2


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
    if action == "report":
        return ("[Mino report pending] The selected query has completed, not the workflow delivery. "
                "Deliver the evidenced report for ONLY the authorized scope using agent_workflow_report. "
                "Use final=true only when the whole locked workflow is closed; a subset rerun uses final=false. "
                "Expose the confirmed report_id and remaining scope, not a future promise. "
                "Do not dispatch again, expand rerun_case_ids, or drop rerun_request_id to manufacture completion."
                + request_context)
    if action in {"writeback", "reconcile_writeback"}:
        required = ledger.get("execution_required_action", {})
        return ("[Mino execute-only " + action + "] Use the official native provider skill. "
                "Retain server-required context=" + json.dumps(required, ensure_ascii=False) + ". "
                "Mino does not execute provider writes. Do not call retired case_sheet_writeback or case_sheet_reconcile. "
                "Reconcile an uncertain original request read-only; never replay it or redispatch the test. "
                "After native write/readback, discover source_write_receipt and supply its complete schema, "
                "original source/provider identity, formal receipt_set_hash and original request references. "
                "For reconciliation supply reconciles_request_id and preserve the original uncertain receipt. "
                "Only matching readback hashes and a confirmed receipt complete delivery. Use a verified result-column/object binding. "
                + request_context + " After a new evidenced receipt, refresh the original request once. "
                "No new evidence: deliver a non-final checkpoint, not a polling loop. A task switch takes precedence.")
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


def steer_context(ledger: dict, profile: str) -> str:
    if ledger.get("recovery_action"):
        return recovery_context(ledger)
    if profile == "execute-only":
        return execution_context(ledger)
    if ledger.get("report_pending"):
        return execution_context(ledger)
    return (
        "[Mino test continuation] Continue only while the current request remains bound "
        "to this test task. A new request, pause, cancellation, or task switch takes precedence. "
        f"workflow_id={ledger.get('workflow_id', '')}; "
        f"goal={ledger.get('original_goal', '')}; phase={ledger.get('current_phase', '')}; "
        f"next_action={ledger.get('next_action', '')}; next_units={ledger.get('next_units', [])}; "
        "execution_query=" + json.dumps(ledger.get("execution_query", {}), ensure_ascii=False)
        + "; recovery identities=" + json.dumps({k: ledger.get(k) for k in (
            "execution_task_id", "execution_client_request_id", "unresolved_writes", "active_attempts")}, ensure_ascii=False) + ". "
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
        "Repeated no-progress or genuine blockers require a non-final checkpoint, never PASS/completion. "
        "A new user request takes precedence."
    )


def stop_reason(ledger: dict, profile: str) -> str:
    if ledger.get('startup_pending'):
        return ('[Mino same-turn startup incomplete] stage=' + str(ledger.get('startup_phase', 'preflight'))
            + '; current task=' + str(ledger.get('startup_task_id', 'not_registered'))
            + '. Continue the authorized startup now: preflight once, actual task registration, commentary '
              '(not final_answer), delivery event with phase/next_action, verify current owned workflow, '
              'explicitly promote --activate-session with real workflow/task/profile, then perform the '
              'bounded preparation/authoring/debug/formal next action. A successful list/get/link or heartbeat '
              'alone is not progress. Do not reuse unrelated old tasks or replay unknown writes. '
              'Real blockers or stagnation require the exact non-final checkpoint, not a completion promise.')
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
    return steer_context(ledger, profile) + (
        " Continue the unfinished work in this explicitly bound turn. Do not promise future execution and stop. "
        "Stop on delivery, a user task switch/pause/cancellation, a recorded blocker, "
        "or repeated lack of progress."
    )


def checkpoint_facts(ledger: dict, note: str) -> dict:
    return {"stop_reason": note, "evidence_status": "not_verified_by_hook",
            "last_success": ledger.get("last_success"), "next_tool": next_tool_hint(ledger),
            "rate_limit": ledger.get("rate_limit"),
            **{key: ledger.get(key) for key in (
                "agent_task_id", "startup_task_id", "startup_phase", "startup_workflow_id", "startup_pending", "startup_blocker", "current_phase", "next_action", "next_units", "reason",
                "execution_query", "execution_task_id", "execution_client_request_id", "execution_revision", "execution_state",
                "execution_required_action", "rerun_recovery_context", "client_request_id", "writeback_request_id",
                "unresolved_writes", "unknown_writes", "active_attempts", "checkpoint_pending", "checkpoint_report", "resource_wait")}}


def checkpoint_acknowledged(message: Any, checkpoint: dict) -> bool:
    """Accept an identity-bound visible receipt, never a future-tense promise."""
    if not isinstance(message, str) or len(message) > MAX_CHECKPOINT_MESSAGE_CHARS:
        return False
    candidates = [message, *re.findall(r"```(?:json)?\s*\n(.*?)\n```", message, re.S)]
    for text in candidates:
        value = _parse(text)
        ack = value.get("mino_checkpoint") if isinstance(value, dict) else None
        if not isinstance(ack, dict):
            continue
        if any(ack.get(k) != checkpoint.get(k) for k in ("checkpoint_id", "workflow_id", "state_token", "facts")):
            continue
        if ack.get("final") is not False:
            continue
        summary = ack.get("summary")
        if (isinstance(summary, dict) and all(isinstance(summary.get(k), str) and summary[k].strip()
                for k in ("actual_execution", "actual_writeback", "remaining", "unblock_condition"))):
            return True
    return False


def checkpoint_reply(ledger: dict, note: str, message: Any, now: float) -> dict:
    facts = checkpoint_facts(ledger, note)
    encoded = json.dumps(facts, ensure_ascii=False, sort_keys=True)
    if len(encoded) > 12000:
        facts = {"stop_reason": note, "evidence_status": facts["evidence_status"],
                 "agent_task_id": facts["agent_task_id"], "facts_sha256": hashlib.sha256(encoded.encode()).hexdigest()}
    checkpoint = ledger.get("stop_checkpoint", {})
    if (checkpoint.get("facts") != facts or checkpoint.get("workflow_id") != ledger.get("workflow_id", "")
            or checkpoint.get("state_token") != ledger.get("state_token", "")):
        checkpoint = {"checkpoint_id": os.urandom(16).hex(), "workflow_id": ledger.get("workflow_id", ""),
                      "state_token": ledger.get("state_token", ""), "facts": facts,
                      "status": "requested", "corrections": 0}
    if checkpoint_acknowledged(message, checkpoint):
        checkpoint.update(status="confirmed", confirmed_at=now)
        ledger["stop_checkpoint"] = checkpoint
        return {}
    if checkpoint.get("corrections", 0) >= MAX_CHECKPOINT_CORRECTIONS:
        checkpoint["status"] = "unconfirmed"
        ledger["stop_checkpoint"] = checkpoint
        return {"systemMessage": "Mino checkpoint receipt remains UNCONFIRMED after bounded corrections. "
                "Work is unfinished; no delivery/PASS was recorded. Retain workflow_id=" + ledger.get("workflow_id", "")
                + " for explicit human resume. This is a client guard handoff failure, not test completion. "
                "Unknown execution/writeback is not verified/confirmed. Retained non-final checkpoint="
                + json.dumps({k: checkpoint[k] for k in (
                    "checkpoint_id", "workflow_id", "state_token", "facts", "status")}, ensure_ascii=False)}
    checkpoint["corrections"] += 1
    ledger["stop_checkpoint"] = checkpoint
    ack = {k: checkpoint[k] for k in ("checkpoint_id", "workflow_id", "state_token", "facts")}
    ack.update(final=False, summary={"actual_execution": "", "actual_writeback": "",
        "remaining": "", "unblock_condition": ""})
    return {"decision": "block", "reason": note + " Do not promise future execution or claim completion. "
            "Do not perform more business actions or replay unknown writes. Give a factual non-final checkpoint "
            "in the user's language, then include this JSON receipt with the exact identity/facts and replace "
            "the empty summary fields with observed execution/writeback, remaining scope and unblock facts "
            "(unknown is not verified). This receipt acknowledges "
            "handoff only, not business evidence or PASS: " + json.dumps({"mino_checkpoint": ack}, ensure_ascii=False)}


def stop_decision(ledger: dict, marker: dict, now: float) -> tuple[bool, str]:
    """Return (allow_stop, note); a nonempty note requests a non-final checkpoint."""
    if ledger.get("rate_limit", {}).get("blocked"):
        return True, "Mino sustained MCP cooldown; deliver a non-final blocked receipt with retry_after and original IDs. Do not replay writes."
    if ledger.get('startup_pending'):
        if ledger.get('unknown_writes') or ledger.get('unresolved_writes') or ledger.get('external_blocked'):
            return True, 'Mino startup has unresolved execution/write state; retain original IDs and deliver a non-final checkpoint, never replay.'
        if ledger.get('startup_blocker'):
            return True, 'Mino startup is explicitly blocked; retain task identity and deliver a non-final checkpoint.'
        if int(ledger.get('stagnant_continuations') or 0) >= MAX_STAGNANT_CONTINUATIONS:
            return True, 'Mino startup made no progress after bounded correction; record concrete missing stage and unblock condition.'
        return False, ''
    if not marker.get("workflow_id") or marker["workflow_id"] != ledger.get("workflow_id"):
        return True, ""
    if ledger.get("checkpoint_pending"):
        if int(ledger.get("stagnant_continuations") or 0) >= MAX_STAGNANT_CONTINUATIONS:
            return True, "Mino fresh checkpoint unavailable after bounded recovery; deliver a non-final checkpoint with the concrete capability failure and unblock condition."
        return False, ""
    if ledger.get("terminal"):
        return True, ""
    if (ledger.get("paused") or ledger.get("blocked")
            or ledger.get("unresolved_writes") or ledger.get("external_blocked") or ledger.get("unknown_writes")):
        return True, "Mino execution paused or externally blocked; preserve original recovery IDs and deliver a factual non-final checkpoint."
    queued_task = ledger.get("resource_wait", {}).get("task_id")
    current_task = ledger.get("waiting_task_id") or ledger.get("execution_task_id")
    if queued_task and (queued_task == current_task or not current_task):
        if ledger["resource_wait"].get("recovery_required"):
            return True, ("Nexus kept the original task " + queued_task
                          + " isolated pending its original Scout record store. Report this non-final blocker; "
                          "do not keep polling, release capacity from a mismatched store, or submit again.")
        return True, ("Nexus durably queued the original task " + queued_task
                      + "; report the waiting receipt without more polling or redispatch. "
                      "Nexus resumes it when resources become available; this is not a completed test.")
    if ledger.get("query_delivery_confirmed"):
        return True, "Mino selected query report sealed; deliver its visible non-final checkpoint without closing or expanding the original workflow."
    if not ledger.get("required") and not ledger.get("report_pending"):
        return True, "Mino workflow has no actionable continuation but is not delivered; provide a factual non-final capability checkpoint."
    if waiting_stalled(ledger, now):
        return True, "Mino original execution has not advanced for 5 minutes; deliver a non-final waiting checkpoint without redispatch."
    if int(ledger.get("stagnant_continuations") or 0) >= MAX_STAGNANT_CONTINUATIONS:
        if ledger.get("waiting_for_task"):
            return True, "Mino original execution is still pending; deliver a non-final waiting checkpoint without redispatch."
        return True, "Mino workflow made no progress across repeated continuations; stop to avoid a loop and deliver a non-final checkpoint with checked evidence and unblock condition."
    if ledger.get("recovery_action") and int(ledger.get("recovery_no_progress_reads") or 0) >= 2:
        return True, "Mino recovery preview reread without new evidence; deliver a non-final checkpoint with inspected paths, concrete gap and unblock condition."
    return False, ""
