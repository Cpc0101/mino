"""Project a bound session into a bounded recovery view without reading client files."""
from __future__ import annotations

import json
import re
from typing import Any

from mino_dispatch import agent_recovery_actions
from mino_receipts import response_objects

STARTUP_NOTICE_SECONDS = 120
NO_PROGRESS_SECONDS = 300
NON_EXECUTION_ACTIVITIES = frozenset({'analysis', 'case_design', 'report'})


def turn_metrics(turn: dict, ledger: dict) -> dict:
    started = turn.get("started_at")

    def latency(value: Any) -> int | None:
        if type(started) not in (int, float) or type(value) not in (int, float):
            return None
        return max(0, round((value - started) * 1000))

    counts = turn.get("tool_counts")
    return {
        "turn_id": turn.get("turn_id", ""),
        "index": int(turn.get("index") or 0),
        "started_at": started,
        "first_tool_at": turn.get("first_tool_at"),
        "first_tool_name": turn.get("first_tool_name", ""),
        "first_action_at": turn.get("first_action_at"),
        "first_action_tool": turn.get("first_action_tool", ""),
        "first_tool_latency_ms": latency(turn.get("first_tool_at")),
        "first_action_latency_ms": latency(turn.get("first_action_at")),
        "first_dispatch_latency_ms": latency(ledger.get("first_dispatch_at")),
        "tool_calls": int(turn.get("tool_calls") or 0),
        "tool_search_calls": int(turn.get("tool_search_calls") or 0),
        "tool_counts": counts if isinstance(counts, dict) else {},
        "tool_counts_overflow": int(turn.get("tool_counts_overflow") or 0),
    }


def cached_schemas(completed: dict, valid: list[str]) -> dict:
    schemas = {}
    for identity in valid:
        if not identity.startswith("schema:"):
            continue
        try:
            requested = json.loads(identity[7:])[0]
        except (ValueError, IndexError, TypeError):
            continue
        if not requested or not re.fullmatch(r"[A-Za-z0-9_]{1,128}", requested):
            continue
        receipt = completed[identity]
        for row in response_objects(receipt.get("result")):
            name, hashed = row.get("name", requested), row.get("schema_hash")
            if name != requested or not isinstance(hashed, str) or not 1 <= len(hashed) <= 128:
                continue
            if receipt.get("checked_at", 0) >= schemas.get(name, {}).get("checked_at", 0):
                schemas[name] = {"schema_hash": hashed, "identity": identity,
                                 "checked_at": receipt.get("checked_at", 0)}
    return dict(sorted(schemas.items()))


def next_tool_hint(ledger: dict) -> dict:
    actions = agent_recovery_actions(ledger)
    if actions:
        return actions[0]
    work = ledger.get("agent_work", {})
    if isinstance(work.get("next_tool"), dict) and work.get("at", 0) >= ledger.get("last_success", {}).get("at", 0):
        return work["next_tool"]
    success = ledger.get("last_success", {})
    if success.get("tool") == "quality_document_save" and success.get("revision_id"):
        assembly = success.get("content_assembly", {})
        if assembly.get("received_chars", 0) < assembly.get("total_chars", 0):
            return {"tool": "quality_document_save", "arguments": {
                **success.get("scope", {}), "document_id": success.get("document_id"),
                "expected_revision": success.get("revision"), "content_offset": assembly["received_chars"],
                "content_total_chars": assembly["total_chars"], "content_sha256": assembly["sha256"]},
                "required_arguments": ["request_id", "title", "source_url", "content", "completeness"],
                "hint": "Continue the same source hash from this offset; do not bind/publish an incomplete assembly."}
        return {"tool": "quality_requirement_document_bind", "arguments": {
            **success.get("scope", {}), "revision_id": success["revision_id"]},
            "required_arguments": ["requirement_id", "role"],
            "hint": "Inspect the current binding and pass its expected_revision_id before rebinding."}
    if ledger.get("execution_query"):
        return {"tool": "agent_workflow_get", "arguments": ledger["execution_query"], "read_only": True}
    if ledger.get("workflow_id"):
        return {"tool": "agent_workflow_get", "arguments": {
            "workflow_id": ledger["workflow_id"], "section": "work_package"}, "read_only": True}
    return {"tool": "agent_guide", "arguments": {"detail": "brief"}, "read_only": True}


def compact_view(session_id: str, *, marker: dict, ledger: dict, checks: dict, fingerprint: str,
                 cache_reference: str, turn: dict, now: float) -> dict:
    completed = checks.get("completed", {}) if checks.get("session_id") == session_id else {}
    valid = sorted(key for key, receipt in completed.items()
                   if isinstance(receipt, dict) and receipt.get("fingerprint") == fingerprint)
    schemas = cached_schemas(completed, valid)
    old_phase = ledger.get('current_phase', '')
    work_stage = (ledger.get('agent_work') or {}).get('stage', '')
    mismatch = marker.get('profile') == 'execute-only' and (old_phase in {'authoring', 'analysis', 'case_design'} or work_stage in {'authoring', 'debug'})
    checkpoint = {key: ledger[key] for key in (
        "current_phase", "next_action", "next_units", "execution_query", "execution_task_id",
        "execution_client_request_id", "waiting_task_id", "waiting_version",
        "unknown_writes", "unresolved_writes", "agent_work", "last_agent_observation",
        "agent_dispatches", "agent_dispatch_capacity_exhausted", "startup_pending", "startup_phase",
        "startup_task_id", "startup_blocker", "startup_previous_recovery", "last_success", "rate_limit",
        "business_progress", "last_business_progress_at",
    ) if key in ledger}
    if mismatch:
        checkpoint['current_phase'] = 'binding_recovery'
        checkpoint['next_action'] = ledger.get('next_action') if ledger.get('recovery_action') else 'verify_original_execution_binding'
    return {
        "active": True, "session_id": session_id, "workflow_id": marker.get("workflow_id", ""),
        "agent_task_id": marker.get("agent_task_id", ""), "profile": marker.get("profile", ""),
        "agent_preferences": ledger.get("agent_preferences", {}),
        "checkpoint": checkpoint,
        "mode_alignment": {'aligned': not mismatch, 'profile': marker.get('profile', ''),
                           'recorded_phase': old_phase, 'effective_phase': checkpoint.get('current_phase', ''),
                           'authoring_requires_audited_mode_change': marker.get('profile') == 'execute-only',
                           'preserve_original_binding': True},
        "completed_discovery": valid[:256],
        "schema_cache": schemas,
        "next_tool": next_tool_hint(ledger),
        "cache_reference": cache_reference,
        "turn": turn_metrics(turn, ledger),
        "metrics": {key: ledger[key] for key in (
            "budget_started_at", "tool_calls", "tool_text_chars", "first_dispatch_at",
            "last_agent_progress_at", "agent_progress_count",
        ) if key in ledger} | (
            {"budget_elapsed_seconds": round(max(0.0, now - ledger["budget_started_at"]), 3)}
            if type(ledger.get("budget_started_at")) in (int, float) else {}
        ),
        "compaction": {key: ledger["compact_capsule"][key] for key in (
            "trigger", "captured_at", "completed_at", "turn_id", "post_compact_turn_id",
        ) if key in ledger.get("compact_capsule", {})} if isinstance(ledger.get("compact_capsule"), dict) else {},
        "recovery_actions": agent_recovery_actions(ledger),
        "business_verdict": "not_evaluated",
    }


def recovery_prompt(session_id: str, context: dict) -> str:
    if not context.get("active"):
        return ""
    checkpoint = context.get("checkpoint", {})
    turn = context.get("turn", {})
    budget = context.get("metrics", {})
    actions = context.get("recovery_actions", [])
    unknown_ids = {str(item) for key in ("unknown_writes", "unresolved_writes")
                   for item in (checkpoint.get(key) or []) if isinstance(item, (str, int))}
    dispatches = [row for row in checkpoint.get("agent_dispatches", []) if isinstance(row, dict)]
    for row in dispatches:
        if row.get("state") != "unknown":
            continue
        request = row.get("request") if isinstance(row.get("request"), dict) else {}
        identity = request.get("client_request_id") or request.get("task_id")
        if identity is not None:
            unknown_ids.add(str(identity))
    unknown = sorted(unknown_ids)[:3]
    pending = [row for row in dispatches if row.get("state") in {"unknown", "accepted", "waiting"}]
    parts = [
        "[Mino compaction recovery] Same turn and workflow, not a new task or budget reset.",
        "workflow_id=" + (context.get("workflow_id") or "-")
        + " agent_task_id=" + (context.get("agent_task_id") or "-")
        + " profile=" + (context.get("profile") or "-") + ".",
    ]
    if checkpoint.get("startup_pending"):
        parts.append("startup_phase=" + str(checkpoint.get("startup_phase") or "preflight")
                     + " startup_pending=true; no workflow binding is claimed.")
    if checkpoint.get("next_action") or checkpoint.get("current_phase"):
        parts.append("phase=" + str(checkpoint.get("current_phase") or "-")
                     + " next_action=" + str(checkpoint.get("next_action") or "-") + ".")
    if unknown:
        parts.append("Unresolved writes stay unknown: " + ", ".join(unknown)
                     + "; keep their original client_request_ids, do not replay or reset that scope.")
    if pending:
        parts.append(str(len(pending)) + " original dispatch receipt(s) remain; read them via recovery_actions.")
    if actions:
        parts.append("recovery_actions=" + json.dumps(actions[:2], ensure_ascii=False)[:600])
    schemas = context.get("schema_cache", {})
    if schemas:
        # Full schemas stay on disk; only exact names and hashes enter model context.
        hashes = {}
        for name, row in schemas.items():
            candidate = {**hashes, name: row["schema_hash"]}
            if len(json.dumps(candidate, ensure_ascii=False)) > 3500:
                break
            hashes = candidate
        parts.append("cached_schema_hashes=" + json.dumps(hashes, ensure_ascii=False)
                     + "; use tool_invoke with these hashes. Read inputSchema via agent_context.py cache --name <name>"
                       " if needed, not tool_search; refresh only the tool returning tool_schema_changed.")
    if checkpoint.get("last_success"):
        parts.append("last_success=" + json.dumps(checkpoint["last_success"], ensure_ascii=False))
    parts.append("next_tool=" + json.dumps(context.get("next_tool", {}), ensure_ascii=False))
    parts.append("Metrics (not context limits): tool_calls=" + str(budget.get("tool_calls", 0))
                 + " text_chars=" + str(budget.get("tool_text_chars", 0))
                 + " elapsed_seconds=" + str(budget.get("budget_elapsed_seconds", 0)) + ".")
    if turn.get("first_action_latency_ms") is not None:
        parts.append("First action latency_ms=" + str(turn["first_action_latency_ms"]) + ".")
    parts.append("Run scripts/agent_context.py --session-id " + json.dumps(session_id)
                 + " get before continuing; reuse cache_reference and completed_discovery instead of "
                   "another tool_search. A local checkpoint or terminal execution state is not a business PASS; "
                   "re-read the original Scout evidence.")
    return " ".join(parts)


def waiting_stalled(ledger: dict, now: float) -> bool:
    last = ledger.get("last_agent_progress_at", ledger.get("budget_started_at"))
    task = ledger.get("waiting_task_id")
    return bool(task and task == ledger.get("waiting_poll_timed_out") and ledger.get("waiting_for_task") is True
                and type(last) in (int, float) and now - last >= NO_PROGRESS_SECONDS)


def watchdog_note(ledger: dict, now: float) -> str:
    start = ledger.get("budget_started_at")
    if type(start) not in (int, float):
        return ""
    business = ledger.get('business_progress')
    if isinstance(business, dict) and not business.get('all_targets_decided'):
        last_verdict = ledger.get('last_business_progress_at', ledger.get('business_observed_since', start))
        if (now - last_verdict >= NO_PROGRESS_SECONDS and
                ledger.get('tool_calls', 0) > ledger.get('business_progress_tool_watermark', 0)):
            return ('[Mino verdict stalled] Tool activity without a new admitted formal case verdict for 5 minutes. '
                    'Show the current case, original attempt/request, evidence and exact dependency; '
                    'judge and persist each completed case, ask a bounded business question for missing facts, '
                    'continue independent cases. Debug/heartbeat/schema/shell output are not formal progress. '
                    'Do not replay unknown writes, release resources, invent PASS, or retry indefinitely. '
                    'formal_case_verdicts=' + str(business.get('formal_case_verdicts')))
    waiting = ledger.get("waiting_for_task") is True or any(
        row.get("state") == "waiting" for row in ledger.get("agent_dispatches", []))
    last = ledger.get("last_agent_progress_at", start)
    if waiting_stalled(ledger, now):
        return ("[Mino wait stalled] The original task has not advanced for 5 minutes. "
                "Read its current status once and deliver a non-final waiting checkpoint; do not redispatch.")
    if not waiting and now - last >= NO_PROGRESS_SECONDS:
        return ("[Mino no-progress checkpoint] No evidence-backed Agent progress for 5 minutes. "
                "Show actual authored/debugged/formally judged counts and the specific missing dependency. "
                "Keep original requests and unknown writes; do not restart planning or publish PASS. "
                "last_success=" + json.dumps(ledger.get("last_success"), ensure_ascii=False)
                + "; next_tool=" + json.dumps(next_tool_hint(ledger), ensure_ascii=False))
    plan = {str(item) for item in (ledger.get("startup_activity_plan") or []) if isinstance(item, str) and item}
    expects_scout_dispatch = not (bool(plan) and plan <= NON_EXECUTION_ACTIVITIES)
    if expects_scout_dispatch and not ledger.get("first_dispatch_at") and now - start >= STARTUP_NOTICE_SECONDS:
        return ("[Mino startup delayed] No first Scout dispatch recorded after 2 minutes. "
                "Explain the exact missing binding/prerequisite with evidence, or perform the first "
                "authorized action in the locked order. Dispatch is not evidence or PASS.")
    return ""
