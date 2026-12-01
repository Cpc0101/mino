#!/usr/bin/env python3
"""Block Codex UI tools that bypass Mino Scout for target UI work."""
from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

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


def testing_session(payload: dict) -> bool:
    session_id = payload.get("session_id")
    if not isinstance(session_id, str) or not session_id.strip() or len(session_id) > 512:
        return False
    path = Path(__file__).resolve().parent / "mino-test-sessions" / (hashlib.sha256(session_id.encode()).hexdigest() + ".json")
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
        expires = state.get("expires_at")
        now = time.time()
        return state.get("session_id") == session_id and type(expires) in (int, float) and now < expires <= now + 86400
    except (OSError, ValueError, TypeError, AttributeError):
        return False


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        payload = {}
    tool_name = str(payload.get("tool_name") or "") if isinstance(payload, dict) else ""
    if not isinstance(payload, dict) or not testing_session(payload):
        return 0
    blocked_ui = tool_name.startswith(BLOCKED_PREFIXES) or tool_name in BLOCKED_EXACT
    blocked_browser = tool_name.startswith(NODE_REPL_PREFIX) and browser_automation(payload)
    if blocked_ui or blocked_browser:
        reason = (
            "Mino target UI work must use Mino MCP debug_case/debug_case_execute "
            "for local authoring, or case_run for formal execution, routed to Mino Scout. "
            "Computer Use, screen capture, and browser automation are not valid substitutes. "
            "Do not bypass this guard through shell commands or another automation tool. "
            "Call agent_guide and use Scout; deactivate this session guard when the user switches to a non-testing task."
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
