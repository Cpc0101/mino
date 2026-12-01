#!/usr/bin/env python3
"""Reject Scout UI bypass and local Nexus discovery in explicit test sessions."""
from __future__ import annotations

import hashlib
import json
import re
import sys
import time
from pathlib import Path

EXECUTE_ONLY_BLOCKED = {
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


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        payload = {}
    if not isinstance(payload, dict):
        return 0
    state = session_state(payload)
    if state is None:
        return 0
    tool_name = str(payload.get("tool_name") or "")
    blocked_ui = tool_name.startswith(BLOCKED_PREFIXES) or tool_name in BLOCKED_EXACT
    blocked_browser = tool_name.startswith(NODE_REPL_PREFIX) and browser_automation(payload)
    blocked_environment = local_nexus_discovery(payload)
    blocked_redesign = execute_only_violation(payload, state)
    if blocked_ui or blocked_browser or blocked_environment or blocked_redesign:
        reason = (
            "Mino target UI work must use Mino MCP debug_case/debug_case_execute "
            "for local authoring, or case_run for formal execution, routed to Mino Scout. "
            "Computer Use, screen capture, and browser automation are not valid substitutes. "
            "Do not bypass this guard through shell commands or another automation tool. "
            "Call agent_guide and use Scout; deactivate this session guard when the user switches to a non-testing task."
        )
        if blocked_redesign:
            reason = (
                "This session is execute-only: the user already locked the case source, workflow, and scripts. "
                "Reuse the original task/workflow IDs, source snapshot, complete case-ID list, and script revision; "
                "call agent_workflow_get and go straight to preparation/verification/report. Do not re-read the source, "
                "reinitialize the workflow, or re-enter analysis/authoring. If the workflow or script binding is missing, "
                "report the concrete gap instead of reconstructing scope."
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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
