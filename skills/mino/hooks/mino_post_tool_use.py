#!/usr/bin/env python3
"""Record Mino workflow continuation state and auto-bind explicit formal QA writes."""
from __future__ import annotations

import json

import mino_events as events


def main() -> int:
    return events.run("PostToolUse", process)


def process(payload: dict, session_id: str, state) -> dict:
    with state.batch_ledger(session_id):
        return observe(payload, session_id, state)


def observe(payload: dict, session_id: str, state) -> dict:
    result = {}
    payload = state.effective_tool(payload)
    tool_name = str(payload.get("tool_name") or "")
    if tool_name.startswith("mcp__mino__"):
        state.auto_bind_from_write_tool(session_id, payload)
    previous_wait = state.read_ledger(session_id).get("resource_wait")
    state.record_discovery(payload)
    rate = state.record_rate_limit(session_id, payload)
    state.record_success(session_id, payload)
    state.record_tool_cost(session_id, payload)
    receipt = state.record_agent_observation(session_id, payload)
    if rate:
        return events.context("PostToolUse",
            "[Mino rate limit] Wait before the next MCP call; do not replay writes. "
            + ("Deliver a non-final blocked receipt; " if rate.get("blocked") else "")
            + json.dumps(rate, ensure_ascii=False))
    if not tool_name.startswith("mcp__mino__"):
        return result
    state.record_startup_response(session_id, payload)
    tool_input = payload.get("tool_input")
    if tool_name == "mcp__mino__agent_task_reconfigure":
        if isinstance(tool_input, dict):
            state.sync_reconfigured_profile(session_id, tool_input, payload.get("tool_response"))
        return result
    if tool_name in {"mcp__mino__case_run", "mcp__mino__task_wait", "mcp__mino__task_snapshot", "mcp__mino__task_get"}:
        view = state.find_task_view(receipt)
        if view is not None and isinstance(tool_input, dict) and (
                tool_name == "mcp__mino__case_run" or view["task_id"] == tool_input.get("task_id")):
            timeout = tool_input.get("timeout_sec", 20)
            waited = (tool_name == "mcp__mino__task_wait" and type(timeout) in (int, float)
                      and timeout >= 5 and tool_input.get("after_version") == view["version"])
            state.record_task_view(session_id, view, waited=waited)

        resource_wait = state.read_ledger(session_id).get("resource_wait")
        if resource_wait and resource_wait != previous_wait:
            handoff = ("The original Scout record store must be verified; do not release or replay."
                       if resource_wait.get("recovery_required")
                       else "Nexus dispatches it after release, even if you leave this turn.")
            result = events.context("PostToolUse",
                "[Mino durable queue] Keep task_id=" + resource_wait["task_id"]
                + ". " + handoff + " "
                "Report the existing non-final waiting receipt; do not repeatedly poll or submit again.")

    if (tool_name == "mcp__mino__agent_workflow_get" and isinstance(tool_input, dict)
            and tool_input.get("section") in {"execution", "work_package"}):
        view = state.find_execution_view(payload.get("tool_response"))
        if view is not None and view.get("workflow_id") == tool_input.get("workflow_id"):
            state.record_execution_view(session_id, tool_input, view)
            return result
    if tool_name == "mcp__mino__agent_workflow_report" and isinstance(tool_input, dict):
        state.record_report_receipt(session_id, tool_input, payload.get("tool_response"))
    envelope = state.normalize_envelope(state.find_continuation(payload.get("tool_response")))
    if envelope is None:
        return result
    state.update_from_response(session_id, envelope)
    return result


if __name__ == "__main__":
    raise SystemExit(main())
