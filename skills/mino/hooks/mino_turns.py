"""Anonymous per-turn timing. Idle and bound sessions share the same schema."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from mino_storage import TURN_DIR_NAME, atomic_write, read_json, session_key

MAX_TURN_TOOL_KINDS = 48
SETUP_TOOL_NAMES = {"mcp__mino__tool_search", "mcp__mino__agent_guide"}
SETUP_SCRIPT_MARKERS = ("check_updates.py", "self_update.py", "agent_preferences.py", "install_codex_guard.py")
LOCAL_SHELL_NAMES = {"exec", "exec_command", "shell", "shell_command", "bash",
                     "functions.exec", "functions_exec", "functions.exec_command", "functions_exec_command"}


def path_for(session_id: str, base: Path) -> Path | None:
    key = session_key(session_id)
    return base / TURN_DIR_NAME / (key + ".json") if key else None


def _empty(session_id: str) -> dict:
    return {
        "schema": 1, "session_id": session_id, "turn_id": "", "index": 1, "started_at": None,
        "first_tool_at": None, "first_tool_name": "", "first_action_at": None, "first_action_tool": "",
        "tool_calls": 0, "tool_search_calls": 0, "tool_counts": {}, "tool_counts_overflow": 0,
    }


def begin(session_id: str, payload: dict, base: Path, now: float) -> dict:
    path = path_for(session_id, base)
    if path is None:
        return {}
    previous = read_json(path)
    turn_id = payload.get("turn_id")
    if not isinstance(turn_id, str) or len(turn_id) > 512:
        turn_id = ""
    if turn_id and previous.get("turn_id") == turn_id and type(previous.get("started_at")) in (int, float):
        turn = previous
    else:
        turn = _empty(session_id)
        turn.update(turn_id=turn_id, index=int(previous.get("index") or 0) + 1, started_at=now)
    turn["updated_at"] = now
    atomic_write(path, turn)
    return turn


def setup_action(tool_name: str, tool_input: Any) -> bool:
    normalized_name = str(tool_name).lower()
    if normalized_name in SETUP_TOOL_NAMES:
        return True
    if normalized_name in LOCAL_SHELL_NAMES and isinstance(tool_input, dict):
        command = tool_input.get("cmd", tool_input.get("command", ""))
        if isinstance(command, str):
            return any(marker in command for marker in SETUP_SCRIPT_MARKERS)
    return False


def record_tool(session_id: str, payload: dict, base: Path, now: float, *, active: bool) -> dict:
    path = path_for(session_id, base)
    name = str(payload.get("tool_name") or "")[:200]
    if path is None or not name:
        return {}
    turn = read_json(path) or _empty(session_id)
    changed = False
    if turn.get("first_tool_at") is None:
        turn["first_tool_at"], turn["first_tool_name"] = now, name
        changed = True
    if not setup_action(name, payload.get("tool_input")) and turn.get("first_action_at") is None:
        turn["first_action_at"], turn["first_action_tool"] = now, name
        changed = True
    if active:
        turn["tool_calls"] = int(turn.get("tool_calls") or 0) + 1
        if name == "mcp__mino__tool_search":
            turn["tool_search_calls"] = int(turn.get("tool_search_calls") or 0) + 1
        counts = turn.get("tool_counts") if isinstance(turn.get("tool_counts"), dict) else {}
        if name in counts or len(counts) < MAX_TURN_TOOL_KINDS:
            counts[name] = int(counts.get(name) or 0) + 1
        else:
            turn["tool_counts_overflow"] = int(turn.get("tool_counts_overflow") or 0) + 1
        turn["tool_counts"] = counts
        changed = True
    if changed:
        turn["updated_at"] = now
        atomic_write(path, turn)
    return turn
