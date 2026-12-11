#!/usr/bin/env python3
"""Continue a finished turn while its original Mino workflow is still open."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path


def _session_key(value: object) -> str | None:
    if not isinstance(value, str) or not value.strip() or len(value) > 512:
        return None
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception as exc:
        import mino_continuation as state
        state.log_hook_error("Stop", exc, stage="parse_stdin")
        return 0
    if not isinstance(payload, dict):
        return 0
    session_id = payload.get("session_id")
    key = _session_key(session_id)
    if key is None:
        return 0
    hooks_root = Path(__file__).resolve().parent
    marker_file = hooks_root / "mino-test-sessions" / f"{key}.json"
    ledger_file = hooks_root / "mino-test-runs" / f"{key}.json"
    if not marker_file.exists() and not ledger_file.exists():
        # Fast-path exit: idle sessions never import mino_continuation or acquire locks.
        return 0

    import mino_continuation as state

    try:
        with state.session_transaction(session_id):
            return handle(payload, session_id, state)
    except Exception as exc:
        state.log_hook_error("Stop", exc, stage="handle")
        return 0


def handle(payload: dict, session_id: str, state=None) -> int:
    if state is None:
        import mino_continuation as state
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
