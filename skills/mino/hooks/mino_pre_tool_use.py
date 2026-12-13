#!/usr/bin/env python3
"""Reject Scout UI bypass and local Nexus discovery in explicit test sessions."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import sys
import time

continuation = None


def _session_key(value: object) -> str | None:
    if not isinstance(value, str) or not value.strip() or len(value) > 512:
        return None
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _marker_exists(session_id: object) -> bool:
    key = _session_key(session_id)
    if key is None:
        return False
    return (Path(__file__).resolve().parent / "mino-test-sessions" / f"{key}.json").exists()

EXECUTE_ONLY_BLOCKED = {
    "mcp__mino__source_deliver",
    "mcp__mino__case_source_read",
    "mcp__mino__case_source_save",
    "mcp__mino__agent_workflow_init",
    "mcp__mino__agent_workflow_bootstrap",
    "mcp__mino__agent_workflow_draft",
    "mcp__mino__agent_workflow_plan",
}
EXECUTE_ONLY_BLOCKED_STAGES = {"analysis", "authoring", "case_design"}
BLOCKED_PREFIXES = ("mcp__cua_repl__",)
BLOCKED_EXACT = {"mcp__codex_app__capture_screen_context"}
NODE_REPL_PREFIX = "mcp__node_repl__"
BROWSER_AUTOMATION_MARKERS = (
    "playwright", "puppeteer", "selenium", "webdriver",
    "chrome-remote-interface", "chromedriver", "browser.newpage",
    "page.goto(", "page.screenshot(", "page.locator(",
    "chromium.launch", "firefox.launch", "webkit.launch",
)


def browser_automation(payload: dict) -> bool:
    try:
        rendered = json.dumps(payload.get("tool_input", ""), ensure_ascii=False).lower()
    except (TypeError, ValueError):
        rendered = str(payload.get("tool_input", "")).lower()
    return any(marker in rendered for marker in BROWSER_AUTOMATION_MARKERS)


LOCAL_TOOLS = {"exec", "exec_command", "shell_command", "shell", "bash", "read", "read_file",
               "functions.exec", "functions_exec", "functions.exec_command", "functions_exec_command"}
LOCAL_BOUNDARIES = (
    re.compile(r"(?:\.mino(?:/|\b)|\.local/share/mino/nexus|\bmino\.db\b)"),
    re.compile(r"\.codex/(?:auth\.json|[^\s\"']*\.sqlite(?:3)?|sessions(?:/|\b)|history(?:\.|/|\b))"),
    re.compile(r"https?://(?:localhost(?:\.localdomain)?|127\.|\[::1\])(?::\d+)?(?:/|\b)"),
    re.compile(r"https?://[^\s\"']*:(?:8443|50104)(?:/|\b)"),
    re.compile(r"\b(?:ps|lsof|netstat)\b[^\n]*\bnexus\b"),
    re.compile(r"\b(?:curl|wget|httpx|requests|urllib|fetch)\b[\s\S]*https?://nexus\.minocc\.top/(?:mcp|\.well-known)(?:/|\b)"),
)


def local_nexus_discovery(payload: dict) -> bool:
    name = str(payload.get("tool_name") or "").lower()
    local = (name in LOCAL_TOOLS or name.startswith(NODE_REPL_PREFIX)
             or (name.startswith("mcp__") and name.rsplit("__", 1)[-1] in {"run_command", "read_file", "execute_command"}))
    if not local:
        return False
    rendered = json.dumps(payload.get("tool_input", ""), ensure_ascii=False).lower().replace("\\", "/")
    return any(pattern.search(rendered) for pattern in LOCAL_BOUNDARIES)


def _load_continuation():
    global continuation
    if continuation is None:
        import mino_continuation as _continuation
        continuation = _continuation
    return continuation


def session_state(payload: dict) -> dict | None:
    cont = _load_continuation()
    session_id = payload.get("session_id")
    if not isinstance(session_id, str) or not session_id.strip() or len(session_id) > 512:
        return None
    if not cont.marker_active(session_id):
        return None
    return cont.read_json(cont.marker_path(session_id))


def testing_session(payload: dict) -> bool:
    return session_state(payload) is not None


def execute_only_violation(payload: dict, state: dict) -> bool:
    if state.get("profile") != "execute-only":
        return False
    tool_name = str(payload.get("tool_name") or "")
    if tool_name in EXECUTE_ONLY_BLOCKED:
        return True
    if tool_name == "mcp__mino__agent_workflow_start":
        tool_input = payload.get("tool_input")
        stage = str(tool_input.get("stage") or "") if isinstance(tool_input, dict) else ""
        return stage in EXECUTE_ONLY_BLOCKED_STAGES
    return False


RESOURCE_RECOVERY_TARGET = {
    "mcp__mino__task_cancel": "task_id",
    "mcp__mino__task_resource_reconcile": "task_id",
    "mcp__mino__task_write_safety_baseline": "task_id",
    "mcp__mino__task_resource_recovery_observe": "run_id",
    "mcp__mino__task_resource_recovery_commit": "run_id",
}


def bound_recovery(payload: dict, ledger: dict) -> bool:
    """Admit recovery controls without admitting business execution or verdict writes."""
    args = payload.get("tool_input")
    if not isinstance(args, dict):
        return False
    marker = continuation.read_json(continuation.marker_path(payload.get("session_id")))
    if (ledger.get("awaiting_classification") or not ledger.get("workflow_id")
            or marker.get("workflow_id") != ledger["workflow_id"]):
        return False
    name = payload.get("tool_name")
    if name == "mcp__mino__agent_task_resume":
        return bool(marker.get("agent_task_id") and args.get("task_id") == marker["agent_task_id"]
                    and type(args.get("expected_revision")) is int and args["expected_revision"] >= 0
                    and isinstance(args.get("event_id"), str) and args["event_id"].strip())
    target_field = RESOURCE_RECOVERY_TARGET.get(name)
    if target_field:
        target = args.get(target_field)
        if not isinstance(target, str) or not target.strip():
            return False
        if target in (ledger.get("execution_task_id"), ledger.get("waiting_task_id")):
            return True
        return any(
            row.get("receipt", {}).get("task_id") == target
            for row in ledger.get("agent_dispatches", [])
            if row.get("tool") in continuation.DISPATCH_TOOLS
            and row.get("state") in {"accepted", "waiting", "terminal"}
            and row.get("workflow_id") == ledger["workflow_id"]
        )
    if name == "mcp__mino__debug_case_cancel" and args.get("session_id"):
        return any(row.get("tool") == "mcp__mino__debug_case_execute"
                   and row.get("workflow_id") == ledger["workflow_id"]
                   and row.get("request", {}).get("session_id") == args["session_id"]
                   and row.get("request", {}).get("client_request_id") == args.get("client_request_id")
                   for row in ledger.get("agent_dispatches", []))
    owner = marker.get("agent_task_id")
    if not owner or args.get("agent_task_id") != owner:
        return False
    if name == "mcp__mino__agent_workflow_answer":
        return bool(ledger.get("workflow_id")
                    and args.get("workflow_id") == ledger["workflow_id"]
                    and isinstance(args.get("attempt_id"), str) and args["attempt_id"].strip()
                    and isinstance(args.get("answer"), str) and args["answer"].strip())
    if name == "mcp__mino__debug_case_close":
        return bool(isinstance(args.get("session_id"), str) and args["session_id"].strip()
                    and args.get("review_unknown", False) is False)
    if name == "mcp__mino__scout_update":
        return (all(isinstance(args.get(key), str) and args[key].strip()
                    for key in ("node_id", "operation_id", "release_tag", "build_id"))
                and args.get("action", "update") == "update"
                and type(args.get("wait_seconds", 1)) is int
                and 1 <= args.get("wait_seconds", 1) <= 1800)
    return False


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception as exc:
        _load_continuation().log_hook_error("PreToolUse", exc, stage="parse_stdin")
        return 0
    if not isinstance(payload, dict):
        return 0
    session_id = payload.get("session_id")
    if not _marker_exists(session_id):
        # Fast-path exit: non-QA or inactive sessions pay zero import/lock overhead.
        return 0
    try:
        import mino_events as events
        cont = _load_continuation()
    except (ImportError, OSError, SyntaxError):
        # An interrupted runtime upgrade must not let an unrecorded dispatch through.
        tool = payload.get("tool_name")
        if tool == "mcp__mino__tool_invoke" and isinstance(payload.get("tool_input"), dict):
            tool = "mcp__mino__" + str(payload["tool_input"].get("name", "")).replace(".", "_")
        if tool in ("mcp__mino__case_run", "mcp__mino__debug_case_execute"):
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                "permissionDecision": "deny", "permissionDecisionReason":
                "Mino runtime is incomplete. Restore the managed hooks before dispatching."}}))
        return 0
    try:
        with cont.session_transaction(session_id):
            try:
                cont.record_turn_tool(session_id, payload)
            except (OSError, ValueError) as exc:
                cont.log_hook_error("PreToolUse", exc, stage="record_turn_tool")
            return events.emit(evaluate(payload))
    except Exception as exc:
        stage = "lock_timeout" if isinstance(exc, cont.StateLockTimeout) else "handle"
        cont.log_hook_error("PreToolUse", exc, stage=stage)
        effective = cont.effective_tool(payload)
        if str(effective.get("tool_name") or "") in cont.DISPATCH_TOOLS and cont.marker_active(session_id):
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                "permissionDecision": "deny", "permissionDecisionReason":
                "Mino could not confirm the durable dispatch intent. No new execution was sent; "
                "check the original request and local hook state before retrying."}}))
        return 0


def evaluate(payload: dict) -> dict:
    cont = _load_continuation()
    payload = cont.effective_tool(payload)
    state = session_state(payload)
    if state is None:
        return {}
    tool_name = str(payload.get("tool_name") or "")
    reporting = tool_name in {"mcp__mino__agent_task_event", "mcp__mino__agent_task_get", "mcp__mino__agent_task_question",
                              "mcp__mino__agent_task_reconfigure", "mcp__mino__agent_task_unlink"}
    if tool_name == "mcp__mino__agent_workflow_report":
        reporting = isinstance(payload.get("tool_input"), dict) and payload["tool_input"].get("final") is False
    if tool_name == "mcp__mino__agent_workflow_execution":
        args = payload.get("tool_input")
        action = args.get("execution") if isinstance(args, dict) else None
        reporting = isinstance(action, dict) and action.get("action") in {
            "adjust_budget", "pause", "resume", "cancel", "query",
        }
    ledger = continuation.read_ledger(payload.get("session_id"))
    buckets = continuation.rate_buckets(ledger)
    scoped = [buckets.get(key, {}) for key in ("auth", continuation.rate_scope(tool_name))]
    rate = max(scoped + continuation.transport_cooldowns(tool_name), key=lambda row: row.get("retry_at", 0))
    recovery_control = tool_name in {"mcp__mino__task_cancel", "mcp__mino__debug_case_cancel",
                                     "mcp__mino__task_snapshot", "mcp__mino__agent_task_inbox"}
    if tool_name.startswith("mcp__mino__") and not recovery_control and time.time() < rate.get("retry_at", 0):
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse",
            "permissionDecision": "deny", "permissionDecisionReason":
            "Mino MCP cooldown (" + str(rate.get("reason_code", "rate_limited")) + "): wait "
            + str(round(rate["retry_at"] - time.time(), 3))
            + " seconds (retry_after=" + str(rate.get("retry_after"))
            + "). Use a local wait; do not blindly retry or replay writes. "
            + ("Sustained rejection: deliver a non-final blocked receipt with original IDs." if rate.get("blocked") else "")}}
    checkpoint_open = ledger.get("stop_checkpoint", {}).get("status") in {"requested", "unconfirmed", "confirmed"}
    hard_blocked = bool(ledger.get("blocked") or ledger.get("paused") or ledger.get("external_blocked")
                        or ledger.get("unresolved_writes") or ledger.get("unknown_writes") or rate.get("blocked"))
    read_only_recovery = tool_name in {
        "mcp__mino__agent_workflow_get", "mcp__mino__agent_workflow_list",
        "mcp__mino__agent_workflow_sheet_output_get", "mcp__mino__agent_workflow_sheet_output_preview",
        "mcp__mino__agent_task_inbox", "mcp__mino__agent_guide", "mcp__mino__tool_search", "mcp__mino__agent_task_list",
        "mcp__mino__task_admission", "mcp__mino__task_get", "mcp__mino__task_wait", "mcp__mino__task_snapshot", "mcp__mino__task_report",
        "mcp__mino__task_list", "mcp__mino__task_resource_recovery_preview",
        "mcp__mino__case_sheet_reconcile", "mcp__mino__debug_case_status", "mcp__mino__debug_case_wait",
        "mcp__mino__session_artifact", "mcp__mino__session_events", "mcp__mino__session_list",
        "mcp__mino__session_record", "mcp__mino__session_screenshot", "mcp__mino__session_network",
        "mcp__mino__scout_list", "mcp__mino__scout_update_status", "mcp__mino__device_list",
    }
    unknown_note = continuation.agent_unknown_write_note(ledger, payload)
    if tool_name in continuation.DISPATCH_TOOLS:
        args = payload.get("tool_input")
        if not unknown_note and not continuation.valid_dispatch_id(
                args.get("client_request_id") if isinstance(args, dict) else None):
            unknown_note = ("Mino execution dispatch requires a stable client_request_id before sending. "
                            "Retain it for read-only admission recovery; do not replay an unknown write.")
        dispatches = ledger.get("agent_dispatches", [])
        if continuation.capacity_exhausted(dispatches):
            unknown_note = ("Mino original dispatch ledger is full. Read original admissions and task receipts "
                            "before dispatching; unresolved requests must not be evicted.")
    blocked_checkpoint = (tool_name.startswith("mcp__mino__") and (checkpoint_open or hard_blocked)
                          and not (reporting or read_only_recovery or bound_recovery(payload, ledger)))
    blocked_ui = tool_name.startswith(BLOCKED_PREFIXES) or tool_name in BLOCKED_EXACT
    blocked_browser = tool_name.startswith(NODE_REPL_PREFIX) and browser_automation(payload)
    blocked_environment = local_nexus_discovery(payload)
    blocked_redesign = execute_only_violation(payload, state)
    if blocked_ui or blocked_browser or blocked_environment or blocked_redesign or blocked_checkpoint or unknown_note:
        reason = (
            "Mino target UI work must use Mino MCP debug_case/debug_case_execute "
            "for local authoring, or case_run for formal execution, routed to Mino Scout. "
            "Computer Use, screen capture, and browser automation are not valid substitutes. "
            "Do not bypass this guard through shell commands or another automation tool. "
            "Call agent_guide and use Scout; deactivate this session guard when the user switches to a non-testing task."
        )
        if blocked_checkpoint:
            reason = ("Mino blocked/non-final checkpoint handoff; no new business actions. "
                      "Preserve original task/workflow IDs and deliver agent_workflow_report(final=false); "
                      "do not mark completed. Read original status and receipts; resume explicitly or after verified state progression.")
        if unknown_note:
            reason = unknown_note
        if blocked_redesign:
            reason = (
                "This session is configured execute-only; the marker is not proof that scripts exist. "
                "Reuse the original task/workflow IDs, source snapshot, complete case-ID list, and script revision; "
                "call agent_workflow_get and go straight to preparation/verification/report. Do not re-read the source, "
                "reinitialize the workflow, or re-enter analysis/authoring. If the workflow or script binding is missing, "
                "resolve the concrete binding gap without reconstructing scope or assuming scripts are absent. "
                "Manual cases completed is not script implementation. For an explicit human mode correction, "
                "use agent_task_reconfigure on the original task with its expected_revision and stable event_id, "
                "verify the audit result, then explicitly activate the corrected local profile. "
                "Keep locked source/scope and original unknown-write recovery IDs; do not rebuild the task."
            )
        if blocked_environment:
            reason = (
                "Mino Nexus data and control-plane state come only from the authenticated cloud MCP. "
                "Do not read local Nexus databases/releases, Codex auth/session stores, or probe development servers. "
                "On MCP authentication errors use onboarding OAuth repair, not local discovery or hand-made MCP requests. "
                "Use the portless configured MCP endpoint and retain the original task/workflow references."
            )
        return {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": reason,
            }
        }
    else:
        continuation.record_dispatch_intent(payload["session_id"], payload)
        note = ""
        if continuation.completed_discovery(payload):
            note = ("[Mino cache] This discovery already succeeded. Prefer the exact cached result "
                    "via agent_context.py cache; refresh when scope or evidence has changed.")
        elif not reporting:
            watchdog = continuation.agent_watchdog_note(ledger)
            if watchdog and time.time() - ledger.get("last_watchdog_notice_at", 0) >= 60:
                # Dispatch intent may have updated the ledger since the preflight read.
                ledger = continuation.read_ledger(payload["session_id"])
                ledger["last_watchdog_notice_at"] = time.time()
                continuation.write_ledger(payload["session_id"], ledger)
                note = watchdog
        if note:
            return {"hookSpecificOutput": {
                "hookEventName": "PreToolUse", "additionalContext": note,
            }}
    return {}


if __name__ == "__main__":
    raise SystemExit(main())
