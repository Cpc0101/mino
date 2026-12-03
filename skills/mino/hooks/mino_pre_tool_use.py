#!/usr/bin/env python3
"""Reject Scout UI bypass and local Nexus discovery in explicit test sessions."""
from __future__ import annotations

import hashlib
import json
import re
import sys
import time
from pathlib import Path

import mino_continuation as continuation

EXECUTE_ONLY_BLOCKED = {
    "mcp__mino__figma_read",
    "mcp__mino__quality_document_figma",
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
    re.compile(r"https?://(?:localhost|127\.|10\.|192\.168\.|172\.(?:1[6-9]|2\d|3[01])\.|\[::1\])"),
    re.compile(r"https?://[^\s\"']*:8443(?:/|\b)|\b50104\b"),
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


def session_state(payload: dict) -> dict | None:
    session_id = payload.get("session_id")
    if not isinstance(session_id, str) or not session_id.strip() or len(session_id) > 512:
        return None
    path = Path(__file__).resolve().parent / "mino-test-sessions" / (hashlib.sha256(session_id.encode()).hexdigest() + ".json")
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
        expires = state.get("expires_at")
        now = time.time()
        if not (state.get("session_id") == session_id and type(expires) in (int, float) and now < expires <= now + 86400):
            return None
    except (OSError, ValueError, TypeError, AttributeError):
        return None
    profile = state.get("profile")
    return {"profile": profile if isinstance(profile, str) else ""}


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


def repeated_discovery(payload: dict, state: dict) -> bool:
    if continuation.completed_discovery(payload):
        return True
    identity = continuation.discovery_identity(payload)
    name, args = payload.get("tool_name"), payload.get("tool_input")
    if not isinstance(args, dict):
        return False
    if name == 'mcp__mino__cli_capabilities':
        category = 'source-contract:' + json.dumps(args, sort_keys=True, ensure_ascii=False)
    elif name == 'mcp__mino__figma_read' and args.get('operation', 'index') == 'index':
        category = 'design-index:' + json.dumps(args, sort_keys=True, ensure_ascii=False)
    elif name == 'mcp__mino__cli_query' and args.get('plugin') == 'feishu':
        command, options = args.get('command'), args.get('options') or {}
        if not (isinstance(command, list) and any(x in ('help', 'schema', 'inspect', '--help') for x in command)
                or isinstance(options, dict) and options.get('help') is True):
            return False
        category = ('feishu-command-discovery' if state.get('profile') == 'execute-only'
                    else 'source-command:' + json.dumps(args, sort_keys=True, ensure_ascii=False))
    elif identity:
        category = identity
    elif state.get('profile') != 'execute-only':
        return False
    elif name == "mcp__mino__agent_guide":
        category = "guide:" + repr(args.get("detail"))
    elif name == "mcp__mino__tool_search":
        category = "tool-schema:" + json.dumps(args, sort_keys=True, ensure_ascii=False)
    elif name in LOCAL_TOOLS:
        command = args.get("cmd", args.get("command", ""))
        if not isinstance(command, str) or not (
            re.match(r"^\s*(?:rg|find|grep|git grep)\s", command)
            or re.match(r"^\s*python3?\s+\S*check_updates\.py(?:\s|$)", command)
        ):
            return False
        category = "local-read:" + json.dumps(args, sort_keys=True, ensure_ascii=False)
    else:
        return False
    key = continuation.session_key(payload.get("session_id"))
    if not key:
        return False
    path = continuation.hooks_dir() / "mino-test-runs" / f"{key}.discovery.json"
    now = time.time()
    window = 300
    recent = {k: [t for t in v if now - window <= t <= now]
              for k, v in continuation.read_json(path).items()
              if isinstance(v, list) and all(type(t) in {float, int} for t in v)}
    recent = {k: v for k, v in recent.items() if v}
    digest = hashlib.sha256(category.encode()).hexdigest()
    attempts = recent.get(digest, [])
    if len(attempts) >= 3:
        return True
    if len(recent) >= 128 and digest not in recent:
        return False
    recent[digest] = [*attempts, now]
    try:
        continuation.atomic_write(path, recent)
    except OSError:
        return False
    return False


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        payload = {}
    if not isinstance(payload, dict):
        return 0
    session_id = payload.get("session_id")
    if continuation.session_key(session_id) is None:
        return 0
    with continuation.session_transaction(session_id):
        try:
            continuation.record_turn_tool(session_id, payload)
        except (OSError, ValueError):
            pass
        return handle(payload)


def handle(payload: dict) -> int:
    payload = continuation.effective_tool(payload)
    state = session_state(payload)
    if state is None:
        return 0
    tool_name = str(payload.get("tool_name") or "")
    budget = continuation.budget_note(continuation.read_ledger(payload.get("session_id")))
    reporting = tool_name in {"mcp__mino__agent_task_event", "mcp__mino__agent_task_get", "mcp__mino__agent_task_question",
                              "mcp__mino__agent_task_reconfigure", "mcp__mino__agent_task_unlink"}
    if tool_name == "mcp__mino__agent_workflow_report":
        reporting = isinstance(payload.get("tool_input"), dict) and payload["tool_input"].get("final") is False
    ledger = continuation.read_ledger(payload.get("session_id"))
    checkpoint_open = ledger.get("stop_checkpoint", {}).get("status") in {"requested", "unconfirmed", "confirmed"}
    hard_blocked = bool(ledger.get("blocked") or ledger.get("paused") or ledger.get("external_blocked")
                        or ledger.get("unresolved_writes") or ledger.get("unknown_writes"))
    read_only_recovery = tool_name in {"mcp__mino__agent_workflow_get", "mcp__mino__task_get",
        "mcp__mino__task_wait", "mcp__mino__task_snapshot", "mcp__mino__case_sheet_reconcile"}
    unknown_note = continuation.agent_unknown_write_note(ledger, payload)
    blocked_budget = ((bool(budget or checkpoint_open) and not reporting)
                      or (hard_blocked and not (reporting or read_only_recovery)))
    blocked_ui = tool_name.startswith(BLOCKED_PREFIXES) or tool_name in BLOCKED_EXACT
    blocked_browser = tool_name.startswith(NODE_REPL_PREFIX) and browser_automation(payload)
    blocked_environment = local_nexus_discovery(payload)
    blocked_redesign = execute_only_violation(payload, state)
    blocked_discovery = not (blocked_ui or blocked_browser or blocked_environment or blocked_redesign) and repeated_discovery(payload, state)
    if blocked_ui or blocked_browser or blocked_environment or blocked_redesign or blocked_discovery or blocked_budget or unknown_note:
        reason = (
            "Mino target UI work must use Mino MCP debug_case/debug_case_execute "
            "for local authoring, or case_run for formal execution, routed to Mino Scout. "
            "Computer Use, screen capture, and browser automation are not valid substitutes. "
            "Do not bypass this guard through shell commands or another automation tool. "
            "Call agent_guide and use Scout; deactivate this session guard when the user switches to a non-testing task."
        )
        if blocked_budget:
            reason = (budget or "Mino blocked/non-final checkpoint handoff; no new business actions.") + " Preserve original task/workflow IDs and deliver agent_workflow_report(final=false); do not mark completed. Explicit human resume resets the turn budget."
        if unknown_note:
            reason = unknown_note
        if blocked_discovery:
            cached_reason = continuation.discovery_reuse_message(payload) if continuation.completed_discovery(payload) else ""
            reason = (
                "Mino source/tool discovery budget exhausted. Use the existing execution checkpoint or "
                "report which binding, source range, or UI fact is missing. Do not retry with cosmetic argument "
                "changes, scan unrelated paths, or restart preflight." + cached_reason
            )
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
        print(json.dumps({
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": reason,
            }
        }, ensure_ascii=False))
    else:
        continuation.record_dispatch_intent(payload["session_id"], payload)
        if not reporting:
            note = continuation.agent_watchdog_note(ledger)
            if note and time.time() - ledger.get("last_watchdog_notice_at", 0) >= 60:
                ledger["last_watchdog_notice_at"] = time.time()
                continuation.write_ledger(payload["session_id"], ledger)
                print(json.dumps({"hookSpecificOutput": {
                    "hookEventName": "PreToolUse", "additionalContext": note,
                }}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
