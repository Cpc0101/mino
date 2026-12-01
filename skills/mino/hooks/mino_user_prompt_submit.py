#!/usr/bin/env python3
"""Detach the previous test turn before classifying each new user request."""
from __future__ import annotations

import json
import sys

import mino_continuation as state


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return 0
    if not isinstance(payload, dict):
        return 0
    session_id = payload.get("session_id")
    if state.session_key(session_id) is None:
        return 0
    ledger = state.read_ledger(session_id)
    if not state.marker_active(session_id) and (not ledger.get("required") or ledger.get("awaiting_classification")):
        return 0
    marker = state.read_json(state.marker_path(session_id))
    state.deactivate(session_id)
    ledger.update(session_id=session_id, awaiting_classification=True,
                  suspended_profile=marker.get("profile") or ledger.get("suspended_profile") or "testing")
    if not ledger.get("workflow_id") and marker.get("workflow_id"):
        ledger["workflow_id"] = marker["workflow_id"]
    state.write_ledger(session_id, ledger)
    if ledger.get("terminal") or ledger.get("paused") or ledger.get("blocked"):
        return 0
    reference = ledger.get("workflow_id") or marker.get("workflow_id") or ""
    context = (
        "[Mino routing review] The previous turn's test-tool guard and automatic continuation "
        "have been detached. The server task was not cancelled; its progress remains available. "
        "Classify the CURRENT user request before using old workflow data. Development, code review, "
        "unit tests, build/deployment, product questions, and ordinary desktop work do not activate "
        "Mino business testing. A pause/cancellation or task switch takes precedence. "
        "Do not query or dispatch the old test workflow merely because it is unfinished. "
        "For a supplement/resume of the SAME test task, explicitly reactivate the real session_id "
        "using install_codex_guard.py --activate-session, preserve its profile and workflow binding, "
        "then recover the original workflow. For a NEW test task, bind its own workflow instead. "
        "If intent is genuinely ambiguous, ask one short clarification; do not auto-resume. "
        f"Recovery reference only: workflow_id={reference}; "
        f"profile={ledger['suspended_profile']}. Respond in the user's language."
    )
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": context,
        }
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
