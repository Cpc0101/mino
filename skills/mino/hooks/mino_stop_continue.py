#!/usr/bin/env python3
"""Continue a finished turn while its original Mino workflow is still open."""
from __future__ import annotations

import json
import sys

import mino_continuation as state


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception as exc:
        state.log_hook_error("Stop", exc, stage="parse_stdin")
        return 0
    if not isinstance(payload, dict):
        return 0
    session_id = payload.get("session_id")
    if state.session_key(session_id) is None:
        return 0
    try:
        with state.session_transaction(session_id):
            return handle(payload, session_id)
    except Exception as exc:
        state.log_hook_error("Stop", exc, stage="handle")
        return 0


def handle(payload: dict, session_id: str) -> int:
    ledger = state.read_ledger(session_id)
    if not ledger:
        return 0
    allowed, note = state.stop_allowed(ledger)
    if allowed:
        if note:
            output = state.checkpoint_stop(session_id, ledger, note, payload.get("last_assistant_message"))
            if output:
                print(json.dumps(output, ensure_ascii=False))
        return 0
    if not state.marker_active(session_id) and not ledger.get("required"):
        return 0
    state.record_continuation(session_id)
    print(json.dumps({"decision": "block", "reason": state.stop_reason(ledger)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
