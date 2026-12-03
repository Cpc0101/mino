#!/usr/bin/env python3
"""Re-arm the model after compaction with the exact local recovery snapshot."""
from __future__ import annotations

import json
import sys

import mino_continuation as state


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return 0
    if not isinstance(payload, dict) or payload.get("source") != "compact":
        return 0
    session_id = payload.get("session_id")
    if state.session_key(session_id) is None:
        return 0
    with state.session_transaction(session_id):
        context = state.compaction_recovery_context(session_id)
    if not context:
        return 0
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "SessionStart", "additionalContext": context,
    }}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
