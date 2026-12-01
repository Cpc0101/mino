#!/usr/bin/env python3
"""Shared state for Mino Codex hooks: session marker, workflow ledger, output parsing.

Installed next to the event hooks under ``$CODEX_HOME/hooks``. Hooks are soft
client-side continuation: they keep an already-started Mino test workflow
within an explicitly classified testing turn. A new user message detaches
that turn before reclassification. They never claim Nexus runs an agent itself.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any

MARKER_TTL_SECONDS = 86400
MAX_CONTINUATIONS = 32
MAX_STAGNANT_CONTINUATIONS = 2
MAX_ENVELOPE_CHARS = 262144
MAX_TOOL_TEXT_CHARS = 250000
MAX_TOOL_CALLS = 200
MAX_AUTONOMOUS_SECONDS = 1800

_TERMINAL_DELIVERY = {"delivered", "delivered_with_findings", "delivered_with_gaps"}


def effective_tool(payload: dict) -> dict:
    """Unwrap the static MCP gateway before client-side routing checks."""
    if payload.get("tool_name") != "mcp__mino__tool_invoke":
        return payload
    args = payload.get("tool_input")
    if not isinstance(args, dict) or not isinstance(args.get("name"), str) or not isinstance(args.get("arguments"), dict):
        return payload
    nested = dict(args["arguments"])
    if args.get("agent_task_id"):
        nested.setdefault("agent_task_id", args["agent_task_id"])
    return {**payload, "tool_name": "mcp__mino__" + args["name"].replace(".", "_"), "tool_input": nested}


def _text_chars(value: Any) -> int:
    if isinstance(value, str):
        return len(value)
    if isinstance(value, dict):
        if value.get("type") == "image":
            return 0
        return sum(_text_chars(item) for key, item in value.items() if key not in {"image_base64", "image_url"})
    if isinstance(value, list):
        return sum(_text_chars(item) for item in value)
    return 0


def record_tool_cost(session_id: str, payload: dict) -> None:
    if not marker_active(session_id):
        return
    ledger = read_ledger(session_id)
    if not ledger:
        marker = read_json(marker_path(session_id))
        ledger = {"session_id": session_id, "workflow_id": marker.get("workflow_id", "")}
    ledger["tool_calls"] = int(ledger.get("tool_calls") or 0) + 1
    ledger["tool_text_chars"] = int(ledger.get("tool_text_chars") or 0) + _text_chars(payload.get("tool_response")) + _text_chars(payload.get("tool_input"))
    ledger.setdefault("budget_started_at", time.time())
    write_ledger(session_id, ledger)


def find_task_view(value: Any, depth: int = 0) -> dict | None:
    if depth > 8:
        return None
    if isinstance(value, str):
        parsed = _parse(value)
        return find_task_view(parsed, depth + 1) if not isinstance(parsed, str) else None
    if isinstance(value, dict):
        if isinstance(value.get("task_id"), str) and isinstance(value.get("version"), str) and "execution_pending" in value:
            return value
        values = value.values()
    elif isinstance(value, list):
        values = value[:64]
    else:
        return None
    for item in values:
        found = find_task_view(item, depth + 1)
        if found is not None:
            return found
    return None


def record_task_view(session_id: str, view: dict) -> None:
    if not marker_active(session_id):
        return
    ledger = read_ledger(session_id)
    original = ledger.get("waiting_task_id")
    if original and original != view["task_id"]:
        return
    if ledger.get("waiting_version") != view["version"]:
        ledger["stagnant_continuations"] = 0
    ledger.update(waiting_task_id=view["task_id"], waiting_version=view["version"],
                  waiting_for_task=view["execution_pending"] is True)
    write_ledger(session_id, ledger)


def session_key(value: Any) -> str | None:
    if not isinstance(value, str) or not value.strip() or len(value) > 512:
        return None
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def hooks_dir() -> Path:
    return Path(__file__).resolve().parent


def marker_path(session_id: str) -> Path | None:
    key = session_key(session_id)
    return hooks_dir() / "mino-test-sessions" / f"{key}.json" if key else None


def ledger_path(session_id: str) -> Path | None:
    key = session_key(session_id)
    return hooks_dir() / "mino-test-runs" / f"{key}.json" if key else None


def read_json(path: Path | None) -> dict:
    if path is None:
        return {}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return {}
    return value if isinstance(value, dict) else {}


def atomic_write(path: Path, payload: dict, mode: int = 0o600) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(name, mode)
        os.replace(name, path)
    except Exception:
        try:
            os.unlink(name)
        except OSError:
            pass
        raise


def marker_active(session_id: str) -> bool:
    path = marker_path(session_id)
    if path is None:
        return False
    state = read_json(path)
    expires = state.get("expires_at")
    now = time.time()
    return (state.get("session_id") == session_id and type(expires) in (int, float)
            and now < expires <= now + MARKER_TTL_SECONDS)


def activate(session_id: str, workflow_id: str = "") -> None:
    path = marker_path(session_id)
    if path is None:
        return
    previous = read_json(path) if marker_active(session_id) else {}
    payload = {"session_id": session_id, "expires_at": time.time() + MARKER_TTL_SECONDS}
    if previous.get("profile") == "execute-only":
        payload["profile"] = "execute-only"
    if workflow_id:
        payload["workflow_id"] = workflow_id
    atomic_write(path, payload, 0o600)


def deactivate(session_id: str) -> None:
    path = marker_path(session_id)
    if path is not None:
        try:
            path.unlink()
        except OSError:
            pass


def read_ledger(session_id: str) -> dict:
    return read_json(ledger_path(session_id))


def write_ledger(session_id: str, ledger: dict) -> None:
    path = ledger_path(session_id)
    if path is not None:
        atomic_write(path, ledger, 0o600)


def _parse(value: Any) -> Any:
    if not isinstance(value, str) or len(value) > MAX_ENVELOPE_CHARS:
        return value
    head = value.lstrip()[:1]
    if head not in ("{", "["):
        return value
    try:
        return json.loads(value)
    except ValueError:
        return value


def find_continuation(value: Any, depth: int = 0) -> dict | None:
    """Find the first ``continuation`` object in a tool response of unknown shape."""
    if depth > 8:
        return None
    if isinstance(value, str):
        return find_continuation(_parse(value), depth + 1)
    if isinstance(value, dict):
        candidate = value.get("continuation")
        if isinstance(candidate, dict) and "required" in candidate:
            return candidate
        for item in value.values():
            found = find_continuation(item, depth + 1)
            if found is not None:
                return found
        return None
    if isinstance(value, list):
        for item in value[:64]:
            found = find_continuation(item, depth + 1)
            if found is not None:
                return found
    return None


def find_execution_view(value: Any, depth: int = 0) -> dict | None:
    if depth > 8:
        return None
    if isinstance(value, str):
        parsed = _parse(value)
        return find_execution_view(parsed, depth + 1) if not isinstance(parsed, str) else None
    if isinstance(value, dict):
        if isinstance(value.get("workflow_id"), str) and isinstance(value.get("next_action"), dict) and "case_order" in value:
            return value
        items = value.values()
    elif isinstance(value, list):
        items = value[:64]
    else:
        return None
    for item in items:
        found = find_execution_view(item, depth + 1)
        if found is not None:
            return found
    return None


def record_execution_view(session_id: str, query: dict, view: dict) -> None:
    action = view["next_action"]
    unit = str(action.get("case_id") or "")[:128]
    reason = str(action.get("reason_code") or "")[:128]
    pending = action.get("action") in {"run_formal", "run_full_manifest", "wait_formal"}
    waiting = action.get("action") == "wait_formal"
    checkpoint = [view["workflow_id"], query.get("case_order", "locked"),
                  action.get("action"), unit, reason, action.get("task_id"), action.get("revision")]
    token = hashlib.sha256(json.dumps(checkpoint, ensure_ascii=False).encode()).hexdigest()
    args = {k: v[:128] for k, v in query.items()
            if k in {"case_order", "environment", "app_id", "surface", "expected_sheet_id",
                     "expected_spreadsheet_token"} and isinstance(v, str)}
    update_from_response(session_id, {"workflow_id": view["workflow_id"], "state_token": token,
        "required": pending, "blocked": action.get("action") == "blocked", "paused": False, "terminal": False,
        "next_action": f"{action.get('action', '')}: {unit}", "next_units": [unit] if unit else [],
        "reason": reason, "execution_query": args, "execution_checkpoint": True,
        "waiting_for_task": waiting, "waiting_task_id": action.get("task_id") if waiting else "",
        "waiting_version": (read_ledger(session_id).get("waiting_version", "")
                            if waiting and read_ledger(session_id).get("waiting_task_id") == action.get("task_id") else "")})


def normalize_envelope(raw: Any) -> dict | None:
    if not isinstance(raw, dict):
        return None
    workflow_id = raw.get("workflow_id")
    if not isinstance(workflow_id, str) or not workflow_id.strip():
        return None
    terminal = raw.get("terminal") is True
    paused = raw.get("paused") is True
    blocked = raw.get("blocked") is True
    required = raw.get("required") is True and not (terminal or paused or blocked)
    next_units = raw.get("next_units")
    return {
        "required": required,
        "workflow_id": workflow_id.strip()[:128],
        "original_goal": str(raw.get("original_goal") or "")[:500],
        "plan_hash": str(raw.get("plan_hash") or "")[:64],
        "current_phase": str(raw.get("current_phase") or "")[:80],
        "next_action": str(raw.get("next_action") or "")[:800],
        "next_units": [str(u)[:128] for u in next_units[:20]] if isinstance(next_units, list) else [],
        "state_token": str(raw.get("state_token") or "")[:64],
        "terminal": terminal,
        "paused": paused,
        "blocked": blocked,
        "reason": str(raw.get("reason") or "")[:500],
        "delivery_status": str(raw.get("delivery_status") or "")[:40],
    }


def update_from_response(session_id: str, envelope: dict) -> dict:
    """Persist the latest continuation envelope for one Codex session."""
    ledger = read_ledger(session_id)
    token = envelope["state_token"]
    progressed = not ledger or ledger.get("state_token") != token
    active = marker_active(session_id)
    marker = read_json(marker_path(session_id))
    binding = marker.get("workflow_id") or ledger.get("workflow_id")
    if binding and binding != envelope["workflow_id"]:
        return ledger
    ledger.update(envelope)
    ledger["awaiting_classification"] = not active
    ledger["session_id"] = session_id
    ledger["updated_at"] = time.time()
    ledger["continuations"] = int(ledger.get("continuations") or 0)
    # Only a changed state token proves forward progress. Re-reading an
    # unchanged workflow must not reset the stagnation counter, otherwise the
    # Stop hook can block forever without the task advancing.
    if progressed:
        ledger["stagnant_continuations"] = 0
        ledger.pop("stop_notice_sent", None)
    else:
        ledger["stagnant_continuations"] = int(ledger.get("stagnant_continuations") or 0)
    write_ledger(session_id, ledger)
    if envelope["terminal"] or envelope["paused"] or envelope["blocked"]:
        marker = read_json(marker_path(session_id))
        if envelope["terminal"] or marker.get("profile") != "execute-only":
            deactivate(session_id)
    elif active and envelope["required"]:
        activate(session_id, envelope["workflow_id"])
    elif active and marker.get("profile") != "execute-only":
        deactivate(session_id)
    return ledger


def execution_context(ledger: dict) -> str:
    workflow_id = ledger.get("workflow_id", "")
    if ledger.get("waiting_for_task") and ledger.get("waiting_task_id"):
        return ("[Mino execute-only wait] Retain workflow_id=" + workflow_id + "; wait on task_wait(task_id="
                + str(ledger["waiting_task_id"]) + ", after_version=" + str(ledger.get("waiting_version", ""))
                + "). No change: do not reread workflow, source, catalog, or evidence. On terminal/change, read only needed pages and recover the original next action. A user task switch takes precedence.")
    query = ledger.get("execution_query", {})
    detail = json.dumps({**query, "section": "execution", "workflow_id": workflow_id}, ensure_ascii=False)
    return (
        "[Mino execute-only] This turn is explicitly bound to this test workflow. "
        "Read agent_workflow_get(" + detail + ") for the fixed first case and next action. "
        "Preserve case_order and dispatch bindings. Do not repeat preflight, source reading, "
        "repository discovery, initialization, or authoring. Report missing bindings. "
        "A new user request takes precedence; do not continue after a task switch."
    )


def steer_context(ledger: dict) -> str:
    if read_json(marker_path(ledger.get("session_id", ""))).get("profile") == "execute-only":
        return execution_context(ledger)
    return (
        "[Mino test continuation] Continue only while the current request remains bound "
        "to this test task. A new request, pause, cancellation, or task switch takes precedence. "
        f"workflow_id={ledger.get('workflow_id', '')}; "
        f"goal={ledger.get('original_goal', '')}; phase={ledger.get('current_phase', '')}; "
        f"next_action={ledger.get('next_action', '')}; next_units={ledger.get('next_units', [])}. "
        "Use the recorded next action; refresh a bounded workflow section only when it changed or bindings are missing. "
        "Do not recreate the workflow or equate a partial pass with complete coverage."
    )[:1800]


def stop_reason(ledger: dict) -> str:
    return steer_context(ledger) + (
        " Continue the unfinished work in this explicitly bound turn. "
        "Stop on delivery, a user task switch/pause/cancellation, a recorded blocker, "
        "or the continuation budget limit."
    )


def budget_note(ledger: dict) -> str:
    if int(ledger.get("tool_text_chars") or 0) >= MAX_TOOL_TEXT_CHARS or int(ledger.get("tool_calls") or 0) >= MAX_TOOL_CALLS:
        return "Mino context budget reached (text characters/tool calls, not billed tokens); preserve the workflow and deliver a non-final checkpoint."
    started = ledger.get("budget_started_at")
    if type(started) in {int, float} and time.time() - started >= MAX_AUTONOMOUS_SECONDS:
        return "Mino autonomous time budget reached; preserve the workflow for explicit resume, not a completed verdict."
    return ""


def stop_allowed(ledger: dict) -> tuple[bool, str]:
    """Return (allow_stop, note)."""
    if ledger.get("awaiting_classification") or not marker_active(ledger.get("session_id", "")):
        return True, ""
    if not ledger.get("required"):
        return True, ""
    if ledger.get("terminal") or ledger.get("paused") or ledger.get("blocked"):
        return True, ""
    note = budget_note(ledger)
    if note:
        return True, note
    if int(ledger.get("continuations") or 0) >= MAX_CONTINUATIONS:
        return True, "Mino continuation limit reached; workflow state kept for manual resume."
    if int(ledger.get("stagnant_continuations") or 0) >= MAX_STAGNANT_CONTINUATIONS:
        return True, "Mino workflow made no progress across repeated continuations; stop to avoid a loop."
    return False, ""


def record_continuation(session_id: str) -> dict:
    ledger = read_ledger(session_id)
    ledger["continuations"] = int(ledger.get("continuations") or 0) + 1
    ledger["stagnant_continuations"] = int(ledger.get("stagnant_continuations") or 0) + 1
    ledger["last_continuation_at"] = time.time()
    write_ledger(session_id, ledger)
    return ledger
