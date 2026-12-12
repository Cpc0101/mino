#!/usr/bin/env python3
"""Record Mino workflow continuation state and auto-bind explicit formal QA writes."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path


def _session_key(value: object) -> str | None:
    if not isinstance(value, str) or not value.strip() or len(value) > 512:
        return None
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _is_mino_tool(tool_name: str) -> bool:
    return (tool_name.startswith("mcp__mino__")
            or tool_name == "tool_invoke"
            or tool_name.endswith("__tool_invoke"))


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception as exc:
        import mino_continuation as state
        state.log_hook_error("PostToolUse", exc, stage="parse_stdin")
        return 0
    if not isinstance(payload, dict):
        return 0
    session_id = payload.get("session_id")
    key = _session_key(session_id)
    if key is None:
        return 0
    tool_name = str(payload.get("tool_name") or "")
    marker_file = Path(__file__).resolve().parent / "mino-test-sessions" / f"{key}.json"
    if not _is_mino_tool(tool_name) and not marker_file.exists():
        # Fast-path exit: ordinary non-Mino tools in idle sessions skip heavy imports and locks.
        return 0

    import mino_continuation as state

    try:
        with state.session_transaction(session_id):
            return handle(payload, session_id, state)
    except Exception as exc:
        state.log_hook_error("PostToolUse", exc, stage="handle")
        return 0


def handle(payload: dict, session_id: str, state=None) -> int:
    if state is None:
        import mino_continuation as state
    with state.batch_ledger(session_id):
        return observe(payload, session_id, state)


def observe(payload: dict, session_id: str, state) -> int:
    payload = state.effective_tool(payload)
    tool_name = str(payload.get("tool_name") or "")
    if tool_name.startswith("mcp__mino__"):
        state.auto_bind_from_write_tool(session_id, payload)
    previous_wait = state.read_ledger(session_id).get("resource_wait")
    state.record_discovery(payload)
    state.record_rate_limit(session_id, payload)
    state.record_success(session_id, payload)
    state.record_tool_cost(session_id, payload)
    admission = state.record_agent_observation(session_id, payload)
    limited = state.rate_limit_response(payload.get("tool_response"))
    if tool_name.startswith("mcp__mino__") and state.marker_active(session_id) and limited:
        rate = state.rate_buckets(state.read_ledger(session_id)).get(
            limited["scope"] or state.rate_scope(tool_name))
        if rate:
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse",
                "additionalContext": "[Mino rate limit] Wait before the next MCP call; do not replay writes. "
                + ("Deliver a non-final blocked receipt; " if rate.get("blocked") else "")
                + json.dumps(rate, ensure_ascii=False)}}, ensure_ascii=False))
        return 0
    if not tool_name.startswith("mcp__mino__"):
        return 0
    state.record_startup_response(session_id, payload)
    tool_input = payload.get("tool_input")
    if tool_name == "mcp__mino__agent_task_reconfigure":
        if isinstance(tool_input, dict):
            state.sync_reconfigured_profile(session_id, tool_input, payload.get("tool_response"))
        return 0
    if tool_name in {"mcp__mino__case_run", "mcp__mino__task_wait", "mcp__mino__task_snapshot", "mcp__mino__task_get"}:
        view = state.find_task_view(admission if tool_name == "mcp__mino__case_run" else payload.get("tool_response"))
        if view is not None and isinstance(tool_input, dict) and (
                tool_name == "mcp__mino__case_run" or view["task_id"] == tool_input.get("task_id")):
            timeout = tool_input.get("timeout_sec", 20)
            waited = (tool_name == "mcp__mino__task_wait" and type(timeout) in (int, float)
                      and timeout >= 5 and tool_input.get("after_version") == view["version"])
            state.record_task_view(session_id, view, waited=waited)

    if tool_name in {"mcp__mino__case_run", "mcp__mino__task_wait", "mcp__mino__task_snapshot", "mcp__mino__task_get"}:
        resource_wait = state.read_ledger(session_id).get("resource_wait")
        if resource_wait and resource_wait != previous_wait:
            handoff = ("The original Scout record store must be verified; do not release or replay."
                       if resource_wait.get("recovery_required")
                       else "Nexus dispatches it after release, even if you leave this turn.")
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse",
                "additionalContext": "[Mino durable queue] Keep task_id=" + resource_wait["task_id"]
                + ". " + handoff + " "
                "Report the existing non-final waiting receipt; do not repeatedly poll or submit again."}},
                ensure_ascii=False))

    if (tool_name == "mcp__mino__agent_workflow_get" and isinstance(tool_input, dict)
            and tool_input.get("section") in {"execution", "work_package"}):
        view = state.find_execution_view(payload.get("tool_response"))
        if view is not None and view.get("workflow_id") == tool_input.get("workflow_id"):
            state.record_execution_view(session_id, tool_input, view)
            return 0
    if tool_name == "mcp__mino__agent_workflow_report" and isinstance(tool_input, dict):
        state.record_report_receipt(session_id, tool_input, payload.get("tool_response"))
    envelope = state.normalize_envelope(state.find_continuation(payload.get("tool_response")))
    if envelope is None:
        return 0
    ledger = state.read_ledger(session_id)
    execute_only = (state.marker_active(session_id)
                    and state.read_json(state.marker_path(session_id)).get("profile") == "execute-only")
    if (execute_only and ledger.get("execution_checkpoint") and ledger.get("workflow_id") == envelope["workflow_id"]
            and not (envelope["terminal"] or envelope["paused"] or envelope["blocked"])):
        return 0
    if not execute_only:
        envelope["execution_checkpoint"] = False
    if ledger.get("workflow_id") != envelope["workflow_id"]:
        envelope.update(execution_checkpoint=False, execution_query={})
    state.update_from_response(session_id, envelope)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
