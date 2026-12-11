#!/usr/bin/env python3
"""Detach the previous active test turn before classifying each new user request.

Idle sessions with no active Mino marker or unfinished ledger stay completely
silent (zero additionalContext) and skip importing mino_continuation, while
recording lightweight anonymous turn-start timing for TTFA measurement.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
import time
from pathlib import Path


def _session_key(value: object) -> str | None:
    if not isinstance(value, str) or not value.strip() or len(value) > 512:
        return None
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _record_fast_turn(hooks_root: Path, key: str, session_id: str, payload: dict) -> None:
    """Record anonymous turn start timing with stdlib only (no prompt text, no heavy import)."""
    try:
        turn_dir = hooks_root / "mino-turn-timing"
        turn_dir.mkdir(parents=True, exist_ok=True)
        path = turn_dir / f"{key}.json"
        previous: dict = {}
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                previous = raw
        except (OSError, ValueError, TypeError):
            pass
        turn_id = payload.get("turn_id")
        if not isinstance(turn_id, str) or len(turn_id) > 512:
            turn_id = ""
        now = time.time()
        if turn_id and previous.get("turn_id") == turn_id and type(previous.get("started_at")) in (int, float):
            record = {**previous, "updated_at": now}
        else:
            record = {
                "schema": 1, "session_id": session_id, "turn_id": turn_id,
                "index": int(previous.get("index") or 0) + 1, "started_at": now,
                "first_tool_at": None, "first_tool_name": "",
                "first_action_at": None, "first_action_tool": "",
                "tool_calls": 0, "tool_search_calls": 0, "tool_counts": {},
                "tool_counts_overflow": 0, "updated_at": now,
            }
        fd, name = tempfile.mkstemp(prefix=f".{path.name}.", dir=turn_dir)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(record, handle, ensure_ascii=False, sort_keys=True)
                handle.write("\n")
            os.chmod(name, 0o600)
            os.replace(name, path)
        except Exception:
            try:
                os.unlink(name)
            except OSError:
                pass
    except OSError:
        return


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception as exc:
        import mino_continuation as state
        state.log_hook_error("UserPromptSubmit", exc, stage="parse_stdin")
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
        # Fast-path idle turn: record anonymous timing only, emit zero prompt context.
        _record_fast_turn(hooks_root, key, session_id, payload)
        return 0

    import mino_continuation as state

    try:
        with state.session_transaction(session_id):
            result = handle(payload, session_id, state)
        prune(state)
        return result
    except Exception as exc:
        state.log_hook_error("UserPromptSubmit", exc, stage="handle")
        return 0


def prune(state) -> None:
    try:
        state.prune_hook_state()
    except (OSError, ValueError) as exc:
        state.log_hook_error("UserPromptSubmit", exc, stage="prune_state")


def handle(payload: dict, session_id: str, state=None) -> int:
    if state is None:
        import mino_continuation as state
    try:
        state.begin_turn(session_id, payload)
    except (OSError, ValueError) as exc:
        state.log_hook_error("UserPromptSubmit", exc, stage="begin_turn")
    ledger = state.read_ledger(session_id)
    marker = state.read_json(state.marker_path(session_id))
    if not marker and (not ledger.get("required") or ledger.get("awaiting_classification")):
        # Idle or already-detached session: stay silent so non-QA turns pay zero prompt tax.
        return 0
    state.deactivate(session_id)
    ledger.update(
        session_id=session_id,
        awaiting_classification=True,
        suspended_profile=marker.get("profile") or ledger.get("suspended_profile") or "testing",
    )
    if not ledger.get("workflow_id") and marker.get("workflow_id"):
        ledger["workflow_id"] = marker["workflow_id"]
    state.write_ledger(session_id, ledger)
    reference = ledger.get("workflow_id") or marker.get("workflow_id") or ""
    task_ref = ledger.get("agent_task_id") or marker.get("agent_task_id") or ""
    refs = []
    if task_ref:
        refs.append(f"task_id={task_ref}")
    if reference:
        refs.append(f"workflow_id={reference}")
    refs.append(f"profile={ledger['suspended_profile']}")
    context = (
        "[Mino routing review] Previous QA guard detached (server task not cancelled). "
        "Classify the CURRENT user request first; a task switch takes precedence. "
        "Development-time real-device validation and Attached documents are non-QA/context and stay detached. "
        "Same-task resume reuses the original binding (" + "; ".join(refs) + "); "
        "use agent_task_reconfigure for explicit mode correction and keep locked source/recovery IDs."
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
