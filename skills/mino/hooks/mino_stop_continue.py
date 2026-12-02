#!/usr/bin/env python3
"""Continue a finished turn while its original Mino workflow is still open."""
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
    if not ledger:
        return 0
    allowed, note = state.stop_allowed(ledger)
    if allowed:
        if note and not ledger.get("stop_notice_sent"):
            ledger["stop_notice_sent"] = True
            state.write_ledger(session_id, ledger)
            checkpoint = {k: ledger.get(k) for k in (
                "workflow_id", "agent_task_id", "current_phase", "next_action", "next_units",
                "execution_task_id", "execution_client_request_id", "reason", "unknown_writes",
                "unresolved_writes", "checkpoint_pending") if ledger.get(k) is not None}
            reason = (
                note + " Do not promise future execution or claim completion. "
                "Replace the final answer with an evidenced non-final checkpoint in the user's language: "
                "what actually ran and was written back, what remains unexecuted, the concrete stop reason, "
                "and original recovery identity/unblock condition. Missing evidence means not verified, not PASS. "
                "Do not perform more business actions or replay unknown writes to bypass this limit. "
                "Retained checkpoint=" + json.dumps(checkpoint, ensure_ascii=False)
            )
            print(json.dumps({"decision": "block", "reason": reason}, ensure_ascii=False))
        return 0
    if not state.marker_active(session_id) and not ledger.get("required"):
        return 0
    state.record_continuation(session_id)
    print(json.dumps({"decision": "block", "reason": state.stop_reason(ledger)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
