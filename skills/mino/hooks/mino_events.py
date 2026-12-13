"""Common session lifecycle. Client adapters own wire formats; handlers return data."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import time

from mino_storage import session_key
from mino_turns import begin


def context(event: str, text: str) -> dict:
    return {"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}} if text else {}


def emit(result: dict) -> int:
    if result:
        print(json.dumps(result, ensure_ascii=False))
    return 0


def stale_callback(event: str, payload: dict, current_turn: str) -> bool:
    """A completion may arrive after the next prompt; it cannot start a turn."""
    incoming = payload.get("turn_id")
    return (event in {"PostToolUse", "Stop", "Response"} and bool(current_turn)
            and isinstance(incoming, str) and bool(incoming) and incoming != current_turn)


def _idle(event: str, payload: dict, key: str) -> bool:
    """Keep unbound callbacks out of the continuation engine and session lock."""
    root = Path(__file__).resolve().parent
    if event == "PostToolUse":
        name = str(payload.get("tool_name") or "")
        if name.startswith("mcp__mino__") or name == "tool_invoke" or name.endswith("__tool_invoke"):
            return False
    elif event not in {"UserPromptSubmit", "Stop"}:
        return False
    if (root / "mino-test-sessions" / f"{key}.json").exists():
        return False
    if event == "PostToolUse":
        return True
    if (root / "mino-test-runs" / f"{key}.json").exists():
        return False
    if event == "UserPromptSubmit":
        begin(payload["session_id"], payload, root, time.time())
    return True


def run(event: str, handler) -> int:
    """Codex non-dispatch callbacks. PreToolUse retains its fail-closed bootstrap."""
    stage = "parse_stdin"
    try:
        payload = json.load(sys.stdin)
        if not isinstance(payload, dict) or (event == "SessionStart" and payload.get("source") != "compact"):
            return 0
        session_id = payload.get("session_id")
        key = session_key(session_id)
        stage = "idle"
        if key is None or _idle(event, payload, key):
            return 0
        import mino_continuation as state
        stage = "handle"
        with state.session_transaction(session_id):
            if payload.get("turn_id") and event in {"PostToolUse", "Stop"}:
                if stale_callback(event, payload, state.read_turn_state(session_id).get("turn_id", "")):
                    return 0
            result = handler(payload, session_id, state)
        if event == "UserPromptSubmit":
            prune(state)
        return emit(result)
    except Exception as exc:
        import mino_continuation as state
        state.log_hook_error(event, exc, stage=stage)
        return 0


def prune(state) -> None:
    try:
        state.prune_hook_state()
    except (OSError, ValueError) as exc:
        state.log_hook_error("UserPromptSubmit", exc, stage="prune_state")


def prompt(payload: dict, session_id: str, state) -> dict:
    try:
        state.begin_turn(session_id, payload)
    except (OSError, ValueError) as exc:
        state.log_hook_error("UserPromptSubmit", exc, stage="begin_turn")
    ledger = state.read_ledger(session_id)
    marker = state.read_json(state.marker_path(session_id))
    if not marker and (not ledger.get("required") or ledger.get("awaiting_classification")):
        # Idle or already-detached session: stay silent so non-QA turns pay zero prompt tax.
        return {}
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
    context_text = (
        "[Mino routing review] Previous QA guard detached (server task not cancelled). "
        "Classify the CURRENT user request first; a task switch takes precedence. "
        "Development-time real-device validation and Attached documents are non-QA/context and stay detached. "
        "Same-task resume reuses the original binding (" + "; ".join(refs) + "); "
        "use agent_task_reconfigure for explicit mode correction and keep locked source/recovery IDs."
    )
    return context("UserPromptSubmit", context_text)


def stop(payload: dict, session_id: str, state) -> dict:
    ledger = state.read_ledger(session_id)
    if not ledger:
        return {}
    allowed, note = state.stop_allowed(ledger)
    if allowed:
        if not note:
            return {}
        return state.checkpoint_stop(session_id, ledger, note, payload.get("last_assistant_message"))
    if not state.marker_active(session_id) and not ledger.get("required"):
        return {}
    state.record_continuation(session_id)
    return {"decision": "block", "reason": state.stop_reason(ledger)}


def pre_compact(payload: dict, session_id: str, state) -> dict:
    state.capture_compact_capsule(session_id, payload)
    return {}


def post_compact(payload: dict, session_id: str, state) -> dict:
    state.capture_compact_capsule(session_id, payload, completed=True)
    return {}


def session_start(payload: dict, session_id: str, state) -> dict:
    if payload.get("source") != "compact":
        return {}
    return context("SessionStart", state.compaction_recovery_context(session_id))
