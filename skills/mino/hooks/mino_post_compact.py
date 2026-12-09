#!/usr/bin/env python3
"""Mark the pre-compaction Mino capsule as completed; never closes the workflow."""
from __future__ import annotations

import json
import sys

import mino_continuation as state


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception as exc:
        state.log_hook_error("PostCompact", exc, stage="parse_stdin")
        return 0
    if not isinstance(payload, dict):
        return 0
    session_id = payload.get("session_id")
    if state.session_key(session_id) is None:
        return 0
    with state.session_transaction(session_id):
        try:
            state.capture_compact_capsule(session_id, payload, completed=True)
        except (OSError, ValueError) as exc:
            state.log_hook_error("PostCompact", exc, stage="capture_compact_capsule")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
