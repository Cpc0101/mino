#!/usr/bin/env python3
"""Shared state for Mino Codex hooks: session marker, workflow ledger, output parsing.

Installed next to the event hooks under ``$CODEX_HOME/hooks``. Hooks are soft
client-side continuation: they keep an already-started Mino test workflow
within an explicitly classified testing turn. A new user message detaches
that turn before reclassification. They never claim Nexus runs an agent itself.
"""
from __future__ import annotations

import hashlib
import inspect
import json
import math
import os
import re
import tempfile
import threading
import time
from contextlib import contextmanager
from copy import deepcopy
from functools import wraps
from pathlib import Path
from typing import Any

MARKER_TTL_SECONDS = 86400
MAX_STAGNANT_CONTINUATIONS = 2
MAX_CHECKPOINT_MESSAGE_CHARS = 262144
MAX_CHECKPOINT_CORRECTIONS = 2
STARTUP_NOTICE_SECONDS = 120
NO_PROGRESS_SECONDS = 300
STATE_PRUNE_INTERVAL_SECONDS = 86400
STATE_CACHE_RETENTION_SECONDS = 30 * 86400
STATE_LEDGER_RETENTION_SECONDS = 90 * 86400
STATE_PRUNE_MAX_FILES = 256
SCRIPT_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,159}")
STATE_KEY_FILE = re.compile(r"^([a-f0-9]{64})(?:\.checks)?\.json$")
TURN_DIR_NAME = "mino-turn-timing"
MAX_TURN_TOOL_KINDS = 48
SETUP_TOOL_NAMES = {"mcp__mino__tool_search", "mcp__mino__agent_guide"}
SETUP_SCRIPT_MARKERS = ("check_updates.py", "self_update.py", "agent_preferences.py", "install_codex_guard.py")
LOCAL_SHELL_NAMES = {"exec", "exec_command", "shell", "shell_command", "bash",
                     "functions.exec", "functions_exec", "functions.exec_command", "functions_exec_command"}

_LOCKS: dict[str, threading.RLock] = {}
_LOCKS_GUARD = threading.Lock()
_HELD_LOCKS = threading.local()
STATE_LOCK_TIMEOUT_SECONDS = 2.0


class StateLockTimeout(TimeoutError):
    pass


@contextmanager
def session_transaction(session_id: str, base: Path | None = None, *, timeout: float | None = STATE_LOCK_TIMEOUT_SECONDS):
    """Serialize marker, ledger and discovery read-modify-write across processes."""
    key = session_key(session_id)
    if key is None:
        raise ValueError("Invalid session_id")
    with _key_transaction(key, base, timeout=timeout):
        yield


@contextmanager
def _key_transaction(key: str, base: Path | None = None, *, blocking=True, timeout: float | None = STATE_LOCK_TIMEOUT_SECONDS):
    if not re.fullmatch(r"[a-f0-9]{64}", key):
        raise ValueError("Invalid state key")
    path = (base or hooks_dir()) / "mino-test-runs" / f"{key}.lock"
    identity = str(path.resolve())
    with _LOCKS_GUARD:
        lock = _LOCKS.setdefault(identity, threading.RLock())
    deadline = None if (not blocking or timeout is None) else (time.monotonic() + max(0.0, float(timeout)))
    if not blocking:
        acquired = lock.acquire(blocking=False)
    elif deadline is None:
        acquired = lock.acquire()
    else:
        acquired = lock.acquire(timeout=max(0.0, deadline - time.monotonic()))
    if not acquired:
        if blocking:
            raise StateLockTimeout(f"Timed out waiting for session thread lock: {path.name}")
        yield False
        return
    try:
        held = getattr(_HELD_LOCKS, "paths", set())
        if identity in held:
            yield True
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            if os.name == "nt":
                import msvcrt
                if os.fstat(fd).st_size == 0:
                    os.write(fd, b"\0")
                os.lseek(fd, 0, os.SEEK_SET)
                while True:
                    try:
                        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                        break
                    except OSError:
                        if not blocking:
                            yield False
                            return
                        if deadline is not None and time.monotonic() >= deadline:
                            raise StateLockTimeout(f"Timed out waiting for session file lock: {path.name}") from None
                        time.sleep(0.01)
            else:
                import fcntl
                while True:
                    try:
                        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        break
                    except BlockingIOError:
                        if not blocking:
                            yield False
                            return
                        if deadline is not None and time.monotonic() >= deadline:
                            raise StateLockTimeout(f"Timed out waiting for session file lock: {path.name}") from None
                        time.sleep(0.01)
            _HELD_LOCKS.paths = held | {identity}
            try:
                yield True
            finally:
                _HELD_LOCKS.paths = held
        finally:
            os.close(fd)
    finally:
        lock.release()


def _ledger_is_prunable(ledger: dict) -> bool:
    rate_limit = ledger.get("rate_limit", {})
    if not isinstance(rate_limit, dict):
        return False
    if (not ledger or ledger.get("terminal") is not True or ledger.get("required") is not False
            or ledger.get("report_pending") is True or ledger.get("startup_pending") is True
            or ledger.get("awaiting_classification") is True or ledger.get("blocked") is True
            or ledger.get("paused") is True or ledger.get("external_blocked") is True
            or ledger.get("unresolved_writes") or ledger.get("unknown_writes")
            or ledger.get("agent_dispatch_capacity_exhausted")
            or rate_limit.get("blocked")):
        return False
    dispatches = ledger.get("agent_dispatches", [])
    return (isinstance(dispatches, list)
            and all(isinstance(row, dict) and row.get("state") in {"terminal", "rejected"}
                    for row in dispatches))


def prune_hook_state(base: Path | None = None, *, now: float | None = None,
                     force: bool = False, max_files: int = STATE_PRUNE_MAX_FILES) -> int:
    """Prune only expired managed caches and old, fully delivered ledgers."""
    root = (base or hooks_dir()).resolve()
    now = time.time() if now is None else float(now)
    runs = root / "mino-test-runs"
    runs.mkdir(parents=True, exist_ok=True)
    gc_key = hashlib.sha256(b"mino-hook-state-maintenance").hexdigest()
    removed = 0
    with _key_transaction(gc_key, root, blocking=False) as acquired:
        if not acquired:
            return 0
        stamp = root / ".mino-state-prune.json"
        previous = read_json(stamp)
        last_run = previous.get("last_run_at", 0)
        if not force and type(last_run) in (int, float) and now - last_run < STATE_PRUNE_INTERVAL_SECONDS:
            return 0
        budget = max(1, min(int(max_files), 4096))
        for dirname, retention in ((TURN_DIR_NAME, STATE_CACHE_RETENTION_SECONDS),
                                   ("mino-test-runs", STATE_LEDGER_RETENTION_SECONDS),
                                   ("mino-test-sessions", STATE_CACHE_RETENTION_SECONDS)):
            directory = root / dirname
            if not directory.is_dir():
                continue
            try:
                entries = sorted(directory.iterdir(), key=lambda path: path.stat().st_mtime)
            except OSError:
                continue
            for path in entries:
                if budget <= 0:
                    break
                match = STATE_KEY_FILE.fullmatch(path.name)
                if match is None or not path.is_file() or path.is_symlink():
                    continue
                try:
                    if now - path.stat().st_mtime < retention:
                        continue
                except OSError:
                    continue
                key = match.group(1)
                with _key_transaction(key, root, blocking=False) as acquired:
                    if not acquired:
                        continue
                    try:
                        if now - path.stat().st_mtime < retention:
                            continue
                    except OSError:
                        continue
                    marker = read_json(root / "mino-test-sessions" / f"{key}.json")
                    if type(marker.get("expires_at")) in (int, float) and marker["expires_at"] > now:
                        continue
                    if dirname == "mino-test-runs":
                        if path.name.endswith(".checks.json"):
                            pass
                        else:
                            ledger = read_json(path)
                            if not _ledger_is_prunable(ledger):
                                continue
                    elif dirname == "mino-test-sessions":
                        expires = marker.get("expires_at")
                        ledger_path = runs / f"{key}.json"
                        ledger = read_json(ledger_path)
                        if (type(expires) not in (int, float) or expires > now
                                or (ledger_path.exists() and not _ledger_is_prunable(ledger))):
                            continue
                    try:
                        path.unlink()
                        removed += 1
                        budget -= 1
                    except OSError:
                        continue
        atomic_write(stamp, {"last_run_at": now, "removed": removed})
    return removed


def session_locked(function):
    @wraps(function)
    def wrapped(session_id, *args, **kwargs):
        base = kwargs.get("base")
        if base is None:
            try:
                bound = inspect.signature(function).bind_partial(session_id, *args, **kwargs)
                base = bound.arguments.get("base")
            except TypeError:
                base = None
        with session_transaction(session_id, base):
            return function(session_id, *args, **kwargs)
    return wrapped

RECOVERY_ACTIONS = {"inspect_existing_repo", "verify_source_identity", "classify_source_mismatch"}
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


def ledger_file(session_id: str, base: Path | None = None) -> Path | None:
    key = session_key(session_id)
    return (base or hooks_dir()) / "mino-test-runs" / (key + ".json") if key else None


def turn_state_file(session_id: str, base: Path | None = None) -> Path | None:
    key = session_key(session_id)
    return (base or hooks_dir()) / TURN_DIR_NAME / (key + ".json") if key else None


def read_turn_state(session_id: str, base: Path | None = None) -> dict:
    return read_json(turn_state_file(session_id, base))


@session_locked
def begin_turn(session_id: str, payload: dict, base: Path | None = None) -> dict:
    """Open a fresh per-turn timing record. Prompt text is never persisted."""
    path = turn_state_file(session_id, base)
    if path is None:
        return {}
    previous = read_json(path)
    turn_id = payload.get("turn_id")
    if not isinstance(turn_id, str) or len(turn_id) > 512:
        turn_id = ""
    now = time.time()
    if turn_id and previous.get("turn_id") == turn_id and type(previous.get("started_at")) in (int, float):
        previous["updated_at"] = now
        atomic_write(path, previous)
        return previous
    turn = {
        "schema": 1, "session_id": session_id, "turn_id": turn_id,
        "index": int(previous.get("index") or 0) + 1, "started_at": now,
        "first_tool_at": None, "first_tool_name": "",
        "first_action_at": None, "first_action_tool": "",
        "tool_calls": 0, "tool_search_calls": 0, "tool_counts": {},
        "tool_counts_overflow": 0, "updated_at": now,
    }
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


@session_locked
def record_turn_tool(session_id: str, payload: dict, base: Path | None = None) -> dict:
    """Record first-tool/first-action latency; count tools only while QA is active."""
    path = turn_state_file(session_id, base)
    if path is None:
        return {}
    payload = effective_tool(payload)
    name = str(payload.get("tool_name") or "")[:200]
    if not name:
        return {}
    turn = read_json(path)
    now = time.time()
    if not turn:
        turn = {"schema": 1, "session_id": session_id, "turn_id": "", "index": 1,
                "started_at": None, "first_tool_at": None, "first_tool_name": "",
                "first_action_at": None, "first_action_tool": "",
                "tool_calls": 0, "tool_search_calls": 0, "tool_counts": {},
                "tool_counts_overflow": 0}
    changed = False
    if turn.get("first_tool_at") is None:
        turn["first_tool_at"], turn["first_tool_name"] = now, name
        changed = True
    if not setup_action(name, payload.get("tool_input")) and turn.get("first_action_at") is None:
        turn["first_action_at"], turn["first_action_tool"] = now, name
        changed = True
    if marker_active(session_id):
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


def turn_metrics(turn: dict, ledger: dict) -> dict:
    started = turn.get("started_at")

    def latency(value: Any) -> int | None:
        if type(started) not in (int, float) or type(value) not in (int, float):
            return None
        return max(0, round((value - started) * 1000))

    counts = turn.get("tool_counts")
    return {
        "turn_id": turn.get("turn_id", ""),
        "index": int(turn.get("index") or 0),
        "started_at": started,
        "first_tool_at": turn.get("first_tool_at"),
        "first_tool_name": turn.get("first_tool_name", ""),
        "first_action_at": turn.get("first_action_at"),
        "first_action_tool": turn.get("first_action_tool", ""),
        "first_tool_latency_ms": latency(turn.get("first_tool_at")),
        "first_action_latency_ms": latency(turn.get("first_action_at")),
        "first_dispatch_latency_ms": latency(ledger.get("first_dispatch_at")),
        "tool_calls": int(turn.get("tool_calls") or 0),
        "tool_search_calls": int(turn.get("tool_search_calls") or 0),
        "tool_counts": counts if isinstance(counts, dict) else {},
        "tool_counts_overflow": int(turn.get("tool_counts_overflow") or 0),
    }


@session_locked
def record_tool_cost(session_id: str, payload: dict) -> None:
    if not marker_active(session_id):
        return
    ledger = read_ledger(session_id)
    if not ledger:
        marker = read_json(marker_path(session_id))
        ledger = {"session_id": session_id, "workflow_id": marker.get("workflow_id", "")}
    ledger["tool_calls"] = int(ledger.get("tool_calls") or 0) + 1
    ledger["tool_text_chars"] = int(ledger.get("tool_text_chars") or 0) + _text_chars(payload.get("tool_response")) + _text_chars(payload.get("tool_input"))
    name = str(payload.get("tool_name") or "").lower()
    result = payload.get("tool_response")
    if (name in LOCAL_SHELL_NAMES and isinstance(result, dict) and not discovery_failed(result)
            and (result.get("exit_code") == 0 or result.get("returncode") == 0)
            and not setup_action(name, payload.get("tool_input"))):
        output = next((result[k] for k in ("output", "stdout", "text")
                       if isinstance(result.get(k), str) and result[k].strip()), "")
        if output:
            digest = hashlib.sha256(output.encode()).hexdigest()
            seen = ledger.get("local_progress_digests", [])
            if digest not in seen:
                ledger["local_progress_digests"] = [*seen[-63:], digest]
                ledger["stagnant_continuations"] = 0
                ledger["recovery_no_progress_reads"] = 0
                ledger["last_agent_progress_at"] = time.time()
    ledger.setdefault("budget_started_at", time.time())
    write_ledger(session_id, ledger)


def response_objects(value: Any, depth: int = 0, *, response_envelope: bool = False):
    """Walk bounded envelope fields, not source text, arguments or provenance."""
    if depth > 8:
        return
    if isinstance(value, str):
        try:
            yield from response_objects(json.loads(value), depth + 1, response_envelope=response_envelope)
        except (ValueError, RecursionError):
            pass
    elif isinstance(value, dict):
        yield value
        keys = ("data", "result", "error", "detail", "structuredContent", "content")
        if not response_envelope:
            keys += ("output", "stdout", "items")
        for key in keys:
            nested = value.get(key)
            if isinstance(nested, list):
                for item in nested[:64]:
                    if isinstance(item, dict) and item.get("type") == "text":
                        yield from response_objects(item.get("text"), depth + 1, response_envelope=response_envelope)
                    else:
                        yield from response_objects(item, depth + 1, response_envelope=response_envelope)
            else:
                yield from response_objects(nested, depth + 1, response_envelope=response_envelope)


def cached_schemas(completed: dict, valid: list[str]) -> dict:
    schemas = {}
    for identity in valid:
        if not identity.startswith("schema:"):
            continue
        try:
            requested = json.loads(identity[7:])[0]
        except (ValueError, IndexError, TypeError):
            continue
        if not requested or not re.fullmatch(r"[A-Za-z0-9_]{1,128}", requested):
            continue
        receipt = completed[identity]
        for row in response_objects(receipt.get("result")):
            name, hashed = row.get("name", requested), row.get("schema_hash")
            if name != requested or not isinstance(hashed, str) or not 1 <= len(hashed) <= 128:
                continue
            if receipt.get("checked_at", 0) >= schemas.get(name, {}).get("checked_at", 0):
                schemas[name] = {"schema_hash": hashed, "identity": identity,
                                 "checked_at": receipt.get("checked_at", 0)}
    return dict(sorted(schemas.items()))


def next_tool_hint(ledger: dict) -> dict:
    actions = agent_recovery_actions(ledger)
    if actions:
        return actions[0]
    work = ledger.get("agent_work", {})
    if isinstance(work.get("next_tool"), dict) and work.get("at", 0) >= ledger.get("last_success", {}).get("at", 0):
        return work["next_tool"]
    success = ledger.get("last_success", {})
    if success.get("tool") == "quality_document_save" and success.get("revision_id"):
        assembly = success.get("content_assembly", {})
        if assembly.get("received_chars", 0) < assembly.get("total_chars", 0):
            return {"tool": "quality_document_save", "arguments": {
                **success.get("scope", {}), "document_id": success.get("document_id"),
                "expected_revision": success.get("revision"), "content_offset": assembly["received_chars"],
                "content_total_chars": assembly["total_chars"], "content_sha256": assembly["sha256"]},
                "required_arguments": ["request_id", "title", "source_url", "content", "completeness"],
                "hint": "Continue the same source hash from this offset; do not bind/publish an incomplete assembly."}
        return {"tool": "quality_requirement_document_bind", "arguments": {
            **success.get("scope", {}), "revision_id": success["revision_id"]},
            "required_arguments": ["requirement_id", "role"],
            "hint": "Inspect the current binding and pass its expected_revision_id before rebinding."}
    if ledger.get("execution_query"):
        return {"tool": "agent_workflow_get", "arguments": ledger["execution_query"], "read_only": True}
    if ledger.get("workflow_id"):
        return {"tool": "agent_workflow_get", "arguments": {
            "workflow_id": ledger["workflow_id"], "section": "work_package"}, "read_only": True}
    return {"tool": "agent_guide", "arguments": {"detail": "brief"}, "read_only": True}


SUCCESS_TOOLS = frozenset({"quality_document_save", "quality_document_figma",
    "quality_requirement_document_bind", "quality_baseline_publish", "quality_memory_propose",
    "quality_memory_revise", "quality_memory_decide", "quality_context_build",
    "agent_workflow_finish", "agent_workflow_resolve", "agent_workflow_report", "agent_task_event"})


def record_success(session_id: str, payload: dict) -> None:
    name = str(payload.get("tool_name") or "").removeprefix("mcp__mino__")
    args = payload.get("tool_input")
    if name not in SUCCESS_TOOLS or not isinstance(args, dict) or not marker_active(session_id):
        return
    ledger = read_ledger(session_id)
    owner = read_json(marker_path(session_id)).get("agent_task_id")
    if ((owner and args.get("agent_task_id") and args["agent_task_id"] != owner)
            or (args.get("workflow_id") and args["workflow_id"] != ledger.get("workflow_id"))):
        return
    result = discovery_response(payload.get("tool_response"))
    if result is None:
        return
    for row in response_objects(result):
        refs = {key: row[key] for key in ("revision", "revision_id", "id", "version", "report_id", "content_hash",
                                        "document_id", "completeness")
                if type(row.get(key)) in (str, int) and len(str(row[key])) <= 256}
        if not refs:
            continue
        if name in {"quality_document_save", "quality_document_figma"} and "id" in refs:
            refs["revision_id"] = refs["id"]
            previous = ledger.get("last_success", {})
            if previous.get("revision_id") == refs["revision_id"] and previous.get("content_assembly"):
                refs["content_assembly"] = previous["content_assembly"]
            assembly = row.get("provenance", {}).get("content_assembly") if isinstance(row.get("provenance"), dict) else None
            if (isinstance(assembly, dict) and type(assembly.get("total_chars")) is int
                    and type(assembly.get("received_chars")) is int and isinstance(assembly.get("sha256"), str)
                    and re.fullmatch(r"[a-f0-9]{64}", assembly["sha256"])):
                refs["content_assembly"] = {key: assembly[key] for key in ("total_chars", "received_chars", "sha256")}
        success = {"tool": name, **refs, "scope": {key: args[key] for key in ("project_id", "requirement_id")
                   if isinstance(args.get(key), str) and len(args[key]) <= 256}}
        if success != {k: v for k, v in ledger.get("last_success", {}).items() if k != "at"}:
            ledger["last_success"] = {**success, "at": time.time()}
            ledger["last_agent_progress_at"] = time.time()
            write_ledger(session_id, ledger)
        return


_HTTP_ERROR = re.compile(r"(?:^|\b|\()HTTP(?:/\d(?:\.\d)?)?\s+([45]\d\d)\b|last status:\s*([45]\d\d)\b", re.I)
_MCP_RPC_ERROR = re.compile(r"\bMCP error\s+(-3200[12])\b", re.I)
_POOL_TOOLS = {
    "control": {"agent_guide", "tool_search", "agent_task_inbox", "agent_task_get", "agent_task_list", "task_get",
                "task_list", "task_snapshot", "task_admission", "session_list"},
    "task-cancel": {"task_cancel"},
    "evidence": {"debug_case_status", "session_record", "session_events", "session_artifact", "session_screenshot"},
    "cancel": {"debug_case_cancel", "debug_case_close"},
    "wait": {"task_wait", "debug_case_wait"},
}


def rate_scope(tool):
    name = tool.removeprefix("mcp__mino__")
    return next((pool for pool, names in _POOL_TOOLS.items() if name in names), "tools")


def error_rows(value, depth=0, *, failed=False):
    """Inspect only transport metadata until an error envelope is established."""
    if depth > 8:
        return
    if isinstance(value, str):
        parsed = _parse(value)
        if isinstance(parsed, str):
            text = value.strip()
            match = _HTTP_ERROR.search(text)
            rpc_match = _MCP_RPC_ERROR.search(text) if not match else None
            if match or rpc_match:
                if match:
                    yield {"status": int(match[1] or match[2])}
                elif rpc_match:
                    yield {"code": "mcp_overloaded" if rpc_match[1] == "-32001" else "mcp_outcome_unknown"}
                start = value.find("{")
                if start >= 0:
                    try:
                        parsed, _ = json.JSONDecoder().raw_decode(value[start:])
                    except (ValueError, RecursionError):
                        return
                    yield from error_rows(parsed, depth + 1, failed=True)
            return
        yield from error_rows(parsed, depth + 1, failed=failed)
        return
    if not isinstance(value, dict) or value.get("ok") is True:
        return
    # A successful MCP result's text may contain arbitrary application traffic.
    if value.get("isError") is False:
        return
    failed = failed or failed_envelope(value) or any(key in value for key in
                ("reason_code", "operation_started", "operation_executed")) or (
                str(value.get("status", value.get("status_code", ""))) == "429")
    if failed:
        yield value
    for key in ("result", "error", "detail", "structuredContent", "data"):
        if key in value and (failed or key in {"result", "structuredContent"}):
            yield from error_rows(value[key], depth + 1, failed=failed)
    for part in value.get("content", [])[:64] if isinstance(value.get("content"), list) else []:
        if isinstance(part, dict) and part.get("type") == "text":
            yield from error_rows(part.get("text"), depth + 1, failed=failed)


def rate_limit_response(value: Any) -> dict | None:
    rows = list(error_rows(value))
    auth_busy = any(row.get("reason_code") in ("mcp_auth_unavailable", "mcp_session_unavailable") for row in rows)
    limited = any(str(row.get("status", row.get("status_code", ""))) == "429"
                  or row.get("code") in ("rate_limited", "mcp_overloaded")
                  or row.get("reason_code") in ("rate_limited", "mcp_overloaded", "figma_rate_limited")
                  for row in rows)
    if not limited and not auth_busy:
        return None
    waits = []
    for row in rows:
        for key in ("retry_after", "retry_after_sec", "retry_after_seconds", "retry_after_ms"):
            try:
                seconds = float(row.get(key)) / (1000 if key.endswith("_ms") else 1)
                if math.isfinite(seconds) and seconds > 0:
                    waits.append(min(seconds, 3600))
            except (ValueError, TypeError, OverflowError):
                pass
    scope = next((row["pool"].removeprefix("mcp-") for row in rows
                  if row.get("pool") in ("mcp-tools", "mcp-control", "mcp-task-cancel", "mcp-wait", "mcp-evidence", "mcp-cancel")), "")
    return {"retry_after": max(waits) if waits else None, "hint_source": "server" if waits else "fallback",
            "scope": "auth" if auth_busy else scope,
            "reason_code": "mcp_auth_unavailable" if auth_busy else "rate_limited"}


def shared_cooldown_path(scope):
    # All Mino calls in this client installation route to the configured Nexus.
    # Persist only a transport deadline, never account/board/task identities.
    return hooks_dir() / "mino-mcp-cooldowns" / (scope + ".json")


def publish_cooldown(scope, rate):
    path = shared_cooldown_path(scope)
    key = hashlib.sha256(("mino-nexus-pool:" + scope).encode()).hexdigest()
    with _key_transaction(key):
        if read_json(path).get("retry_at", 0) < rate["retry_at"]:
            atomic_write(path, {k: rate[k] for k in ("scope", "retry_at", "retry_after", "reason_code")})


def transport_cooldowns(tool):
    if not tool.startswith("mcp__mino__"):
        return []
    now = time.time()
    rates = [read_json(shared_cooldown_path(scope)) for scope in ("auth", rate_scope(tool))]
    return [r for r in rates if type(r.get("retry_at")) in (int, float) and now < r["retry_at"] <= now + 3600]


def rate_buckets(ledger):
    if "rate_limits" in ledger:
        return dict(ledger["rate_limits"])
    old = ledger.get("rate_limit") or {}
    return {old.get("scope") or rate_scope(old.get("tool", "")): old} if old else {}


def record_rate_limit(session_id: str, payload: dict) -> None:
    tool = str(payload.get("tool_name", ""))
    if not marker_active(session_id) or not tool.startswith("mcp__mino__"):
        return
    args = payload.get("tool_input", {})
    owner = read_json(marker_path(session_id)).get("agent_task_id")
    if isinstance(args, dict) and owner and args.get("agent_task_id") not in (None, "", owner):
        return
    ledger = read_ledger(session_id)
    limits = rate_buckets(ledger)
    limited = rate_limit_response(payload.get("tool_response"))
    scope = rate_scope(tool)
    if limited is not None:
        scope = limited["scope"] or scope
        count = int(limits.get(scope, {}).get("consecutive", 0)) + 1
        wait = limited["retry_after"] or min(60, 2 ** min(count, 6))
        limits[scope] = {"reason_code": limited["reason_code"], "tool": tool, "scope": scope,
            "consecutive": count, "retry_after": wait, "retry_at": time.time() + wait,
            "observed_at": time.time(), "status": "blocked" if count >= 3 else "retrying",
            "hint_source": limited["hint_source"], "blocked": count >= 3,
            "business_verdict": "not_evaluated", "automatic_replay_allowed": False}
        if limited["scope"]:
            # Nexus supplied a transport pool (or auth failure). A provider's
            # tool-specific rate limit must not throttle unrelated sessions.
            publish_cooldown(scope, limits[scope])
    elif limits and discovery_response(payload.get("tool_response")) is not None:
        limits.pop(scope, None)
        limits.pop("auth", None)
    else:
        return
    if limits:
        ledger["rate_limits"] = limits
        ledger["rate_limit"] = max(limits.values(), key=lambda row: (row.get("blocked", False), row.get("observed_at", 0)))
    else:
        ledger.pop("rate_limit", None)
        ledger.pop("rate_limits", None)
    write_ledger(session_id, ledger)


def compact_agent_context(session_id: str, base: Path | None = None) -> dict:
    """Return only the explicitly bound local checkpoint and cache references."""
    key = session_key(session_id)
    if key is None:
        raise ValueError("Invalid session ID")
    path = (base or hooks_dir()) / "mino-test-runs" / (key + ".json")
    ledger = read_json(path)
    marker = read_json((base or hooks_dir()) / "mino-test-sessions" / path.name)
    active = (marker.get("session_id") == session_id and type(marker.get("expires_at")) in (int, float)
              and time.time() < marker["expires_at"] <= time.time() + MARKER_TTL_SECONDS
              and not ledger.get("awaiting_classification"))
    if not active:
        return {"active": False, "session_id": session_id}
    if marker.get("workflow_id", "") != ledger.get("workflow_id", ""):
        return {"active": False, "session_id": session_id, "reason": "binding_mismatch"}
    checks = read_json(session_checks_path(session_id, base))
    fingerprint = installation_fingerprint(base)
    completed = checks.get("completed", {}) if checks.get("session_id") == session_id else {}
    valid = sorted(key for key, receipt in completed.items()
                   if isinstance(receipt, dict) and receipt.get("fingerprint") == fingerprint)
    schemas = cached_schemas(completed, valid)
    old_phase = ledger.get('current_phase', '')
    work_stage = (ledger.get('agent_work') or {}).get('stage', '')
    mismatch = marker.get('profile') == 'execute-only' and (old_phase in {'authoring', 'analysis', 'case_design'} or work_stage in {'authoring', 'debug'})
    checkpoint = {key: ledger[key] for key in (
        "current_phase", "next_action", "next_units", "execution_query", "execution_task_id",
        "execution_client_request_id", "waiting_task_id", "waiting_version",
        "unknown_writes", "unresolved_writes", "agent_work", "last_agent_observation",
        "agent_dispatches", "agent_dispatch_capacity_exhausted", "startup_pending", "startup_phase",
        "startup_task_id", "startup_blocker", "startup_previous_recovery", "last_success", "rate_limit",
        "business_progress", "last_business_progress_at",
    ) if key in ledger}
    if mismatch:
        checkpoint['current_phase'] = 'binding_recovery'
        checkpoint['next_action'] = ledger.get('next_action') if ledger.get('recovery_action') else 'verify_original_execution_binding'
    return {
        "active": True, "session_id": session_id, "workflow_id": marker.get("workflow_id", ""),
        "agent_task_id": marker.get("agent_task_id", ""), "profile": marker.get("profile", ""),
        "agent_preferences": ledger.get("agent_preferences", {}),
        "checkpoint": checkpoint,
        "mode_alignment": {'aligned': not mismatch, 'profile': marker.get('profile', ''),
                           'recorded_phase': old_phase, 'effective_phase': checkpoint.get('current_phase', ''),
                           'authoring_requires_audited_mode_change': marker.get('profile') == 'execute-only',
                           'preserve_original_binding': True},
        "completed_discovery": valid[:256],
        "schema_cache": schemas,
        "next_tool": next_tool_hint(ledger),
        "cache_reference": str(session_checks_path(session_id, base)),
        "turn": turn_metrics(read_turn_state(session_id, base), ledger),
        "metrics": {key: ledger[key] for key in (
            "budget_started_at", "tool_calls", "tool_text_chars", "first_dispatch_at",
            "last_agent_progress_at", "agent_progress_count",
        ) if key in ledger} | (
            {"budget_elapsed_seconds": round(max(0.0, time.time() - ledger["budget_started_at"]), 3)}
            if type(ledger.get("budget_started_at")) in (int, float) else {}
        ),
        "compaction": {key: ledger["compact_capsule"][key] for key in (
            "trigger", "captured_at", "completed_at", "turn_id", "post_compact_turn_id",
        ) if key in ledger.get("compact_capsule", {})} if isinstance(ledger.get("compact_capsule"), dict) else {},
        "recovery_actions": agent_recovery_actions(ledger),
        "business_verdict": "not_evaluated",
    }


@session_locked
def capture_compact_capsule(session_id: str, payload: dict, base: Path | None = None,
                            completed: bool = False) -> dict:
    """Persist the exact compact-time snapshot before Codex drops context."""
    path = ledger_file(session_id, base)
    if path is None or not path.exists():
        return {}
    ledger = read_json(path)
    capsule = ledger.get("compact_capsule") if isinstance(ledger.get("compact_capsule"), dict) else {}
    context = compact_agent_context(session_id, base)
    if not context.get("active"):
        return {}
    now = time.time()
    value = str(payload.get("trigger") or "")[:16]
    turn_id = str(payload.get("turn_id") or "")[:512]
    if completed and capsule.get("captured_at"):
        capsule["completed_at"] = now
        capsule["post_compact_turn_id"] = turn_id
    else:
        capsule = {"schema": 1, "captured_at": now, "trigger": value,
                   "turn_id": turn_id, "agent_context": context}
        if completed:
            capsule["completed_at"] = now
            capsule["post_compact_turn_id"] = turn_id
    ledger["compact_capsule"] = capsule
    atomic_write(path, ledger)
    return capsule


def compaction_recovery_context(session_id: str, base: Path | None = None) -> str:
    """Bounded post-compaction model instruction; never a business verdict."""
    context = compact_agent_context(session_id, base)
    if not context.get("active"):
        return ""
    checkpoint = context.get("checkpoint", {})
    turn = context.get("turn", {})
    budget = context.get("metrics", {})
    actions = context.get("recovery_actions", [])
    unknown_ids = {str(item) for key in ("unknown_writes", "unresolved_writes")
                   for item in (checkpoint.get(key) or []) if isinstance(item, (str, int))}
    dispatches = [row for row in checkpoint.get("agent_dispatches", []) if isinstance(row, dict)]
    for row in dispatches:
        if row.get("state") != "unknown":
            continue
        request = row.get("request") if isinstance(row.get("request"), dict) else {}
        identity = request.get("client_request_id") or request.get("task_id")
        if identity is not None:
            unknown_ids.add(str(identity))
    unknown = sorted(unknown_ids)[:3]
    pending = [row for row in dispatches if row.get("state") in {"unknown", "accepted", "waiting"}]
    parts = [
        "[Mino compaction recovery] Same turn and workflow, not a new task or budget reset.",
        "workflow_id=" + (context.get("workflow_id") or "-")
        + " agent_task_id=" + (context.get("agent_task_id") or "-")
        + " profile=" + (context.get("profile") or "-") + ".",
    ]
    if checkpoint.get("startup_pending"):
        parts.append("startup_phase=" + str(checkpoint.get("startup_phase") or "preflight")
                     + " startup_pending=true; no workflow binding is claimed.")
    if checkpoint.get("next_action") or checkpoint.get("current_phase"):
        parts.append("phase=" + str(checkpoint.get("current_phase") or "-")
                     + " next_action=" + str(checkpoint.get("next_action") or "-") + ".")
    if unknown:
        parts.append("Unresolved writes stay unknown: " + ", ".join(unknown)
                     + "; keep their original client_request_ids, do not replay or reset that scope.")
    if pending:
        parts.append(str(len(pending)) + " original dispatch receipt(s) remain; read them via recovery_actions.")
    if actions:
        parts.append("recovery_actions=" + json.dumps(actions[:2], ensure_ascii=False)[:600])
    schemas = context.get("schema_cache", {})
    if schemas:
        # Full schemas stay on disk; only exact names and hashes enter model context.
        hashes = {}
        for name, row in schemas.items():
            candidate = {**hashes, name: row["schema_hash"]}
            if len(json.dumps(candidate, ensure_ascii=False)) > 3500:
                break
            hashes = candidate
        parts.append("cached_schema_hashes=" + json.dumps(hashes, ensure_ascii=False)
                     + "; use tool_invoke with these hashes. Read inputSchema via agent_context.py cache --name <name>"
                       " if needed, not tool_search; refresh only the tool returning tool_schema_changed.")
    if checkpoint.get("last_success"):
        parts.append("last_success=" + json.dumps(checkpoint["last_success"], ensure_ascii=False))
    parts.append("next_tool=" + json.dumps(context.get("next_tool", {}), ensure_ascii=False))
    parts.append("Metrics (not context limits): tool_calls=" + str(budget.get("tool_calls", 0))
                 + " text_chars=" + str(budget.get("tool_text_chars", 0))
                 + " elapsed_seconds=" + str(budget.get("budget_elapsed_seconds", 0)) + ".")
    if turn.get("first_action_latency_ms") is not None:
        parts.append("First action latency_ms=" + str(turn["first_action_latency_ms"]) + ".")
    parts.append("Run scripts/agent_context.py --session-id " + json.dumps(session_id)
                 + " get before continuing; reuse cache_reference and completed_discovery instead of "
                   "another tool_search. A local checkpoint or terminal execution state is not a business PASS; "
                   "re-read the original Scout evidence.")
    return " ".join(parts)


def agent_recovery_actions(ledger: dict) -> list[dict]:
    """Build read-only recovery routes from original dispatch identities."""
    actions = []
    for row in ledger.get("agent_dispatches", []):
        if row.get("state") not in {"unknown", "accepted", "waiting"}:
            continue
        original = row.get("request", {})
        receipt = row.get("receipt", {})
        session = original.get("session_id") or receipt.get("session_id")
        request = original.get("client_request_id")
        if row.get("tool") == "mcp__mino__debug_case_execute" and session and request:
            actions.append({"tool": "debug_case_status", "arguments": {
                "session_id": session, "client_request_id": request}, "state": row["state"],
                "read_only": True, "replay_allowed": False})
        elif receipt.get("task_id") or original.get("task_id"):
            actions.append({"tool": "task_snapshot", "arguments": {
                "task_id": receipt.get("task_id") or original["task_id"], "view": "summary"},
                "state": row["state"], "read_only": True, "replay_allowed": False})
        elif row.get("tool") == "mcp__mino__case_run" and request:
            actions.append({"tool": "task_admission", "arguments": {"request_id": request},
                            "state": row["state"], "read_only": True, "replay_allowed": False})
        else:
            actions.append({"state": row["state"], "client_request_id": request,
                            "gap": "original_task_receipt_missing",
                            "required_before_recovery": "original task_id or an operator-provided admission receipt",
                            "read_only": True, "replay_allowed": False})
    return actions


def agent_unknown_write_note(ledger: dict, payload: dict) -> str:
    """Fence only execution writes sharing the unresolved request's scope."""
    name, args = payload.get("tool_name"), payload.get("tool_input")
    if not isinstance(args, dict) or name not in {
            "mcp__mino__debug_case_execute", "mcp__mino__debug_case_reset", "mcp__mino__case_run"}:
        return ""
    for row in ledger.get("agent_dispatches", []):
        if row.get("state") != "unknown":
            continue
        original = row.get("request", {})
        if name == "mcp__mino__case_run" and row.get("tool") == name:
            current = formal_selection(args)
            prior = original.get("formal_selection")
            if (args.get("client_request_id") != original.get("client_request_id")
                    and current and isinstance(prior, list) and prior and selections_disjoint(prior, current)):
                continue
        if name == "mcp__mino__case_run" or (
                row.get("tool") == "mcp__mino__debug_case_execute" and
                (not original.get("session_id") or original["session_id"] == args.get("session_id"))):
            return ("Mino execution outcome unknown: preserve original client_request_id="
                    + str(original.get("client_request_id", ""))
                    + ". Do not replay or reset this execution scope. Read original receipts via "
                    "agent_context recovery_actions; status/evidence reads and local edits remain allowed.")
    return ""


def execution_receipt(value: Any, depth: int = 0, *, admission: bool = False) -> dict | None:
    """Extract explicit execution fields, ignoring transport-only success flags."""
    if depth > 8 or discovery_failed(value):
        return None
    if isinstance(value, str):
        parsed = _parse(value)
        return execution_receipt(parsed, depth + 1, admission=admission) if not isinstance(parsed, str) else None
    if not isinstance(value, dict):
        return None
    if value.get("ok") is True or (admission and isinstance(value.get("run_id"), str)
                                   and isinstance(value.get("request_id"), str)) or (
            isinstance(value.get("task_id"), str) and (type(value.get("execution_pending")) is bool
                or isinstance(value.get("command"), dict))):
        result = dict(value)
        for key in ("data", "result"):
            nested = execution_receipt(value.get(key), depth + 1, admission=admission)
            if nested is not None:
                result.update(nested)
            elif (value.get("ok") is True and isinstance(value.get(key), dict)
                  and isinstance(value[key].get("task_id"), str)):
                result.update(value[key])
        return result
    for key in ("data", "result", "structuredContent"):
        found = execution_receipt(value.get(key), depth + 1, admission=admission)
        if found is not None:
            return found
    for item in value.get("content", []) if isinstance(value.get("content"), list) else []:
        if isinstance(item, dict) and item.get("type") == "text":
            found = execution_receipt(item.get("text"), depth + 1, admission=admission)
            if found is not None:
                return found
    return None


DISPATCH_TOOLS = {"mcp__mino__debug_case_execute", "mcp__mino__case_run"}


def valid_dispatch_id(value: Any) -> bool:
    return isinstance(value, str) and 0 < len(value) <= 160 and all(
        char.isalnum() or char in "_.:-" for char in value)


def formal_selection(args: dict) -> list[str]:
    """Hash a bounded, explicit selection; wildcard or ambiguous scope stays fenced."""
    targets = args.get("script_targets")
    if not targets and args.get("case_ids"):
        targets = [{"requirement_id": "", "case_ids": args["case_ids"]}]
    if not isinstance(targets, list) or not 0 < len(targets) <= 256:
        return []
    selection = set()
    count = 0
    for target in targets:
        if not isinstance(target, dict):
            return []
        requirement, cases = target.get("requirement_id"), target.get("case_ids")
        if not isinstance(requirement, str) or (requirement and not SCRIPT_ID.fullmatch(requirement.strip())):
            return []
        if not isinstance(cases, list) or not cases or count + len(cases) > 256:
            return []
        count += len(cases)
        for case in cases:
            if not isinstance(case, str) or not SCRIPT_ID.fullmatch(case.strip()):
                return []
            # Keep both dimensions: top-level case_ids may have no requirement.
            digest = hashlib.sha256(case.strip().encode()).hexdigest()
            scope = hashlib.sha256(requirement.strip().encode()).hexdigest() if requirement.strip() else "*"
            selection.add(digest + ":" + scope)
    return sorted(selection)


def selections_disjoint(prior, current):
    # A pre-upgrade hash without a requirement is a wildcard for that case.
    original = {}
    for item in prior:
        case, _, scope = item.partition(":")
        original.setdefault(case, set()).add(scope or "*")
    for item in current:
        case, _, scope = item.partition(":")
        scopes = original.get(case)
        if scopes and (scope == "*" or "*" in scopes or scope in scopes):
            return False
    return True


def dispatch_rejection(value: Any) -> str:
    """Accept explicit pre-dispatch codes/flags, not generic HTTP or transport failure."""
    rows = list(error_rows(value))
    if any(row.get("operation_started") is True or row.get("operation_executed") is True for row in rows):
        return ""
    if any(row.get("reason_code") in ("mcp_outcome_unknown", "result_uncertain")
           or row.get("code") == "result_uncertain" for row in rows):
        return ""
    for row in rows:
        code = row.get("reason_code") or row.get("code")
        if (row.get("operation_started") is False or row.get("operation_executed") is False
                or code in ("mcp_auth_unavailable", "mcp_overloaded", "tool_schema_changed", "rate_limited",
                            "agent_task_binding_required", "agent_task_paused", "auth_required", "forbidden",
                            "not_found", "invalid_argument")):
            return str(code or "operation_not_started")[:160]
    return ""


def dispatch_identities(args: dict) -> dict:
    keys = ("session_id", "task_id", "client_request_id", "script_path", "from_seq",
            "after_version", "script_revision", "workspace_hash", "code_hash", "commit_sha")
    identities = {key: args[key] for key in keys
                  if type(args.get(key)) in (str, int) and len(str(args[key])) <= 512}
    if isinstance(args.get("code"), str):
        identities["code_hash"] = hashlib.sha256(args["code"].encode()).hexdigest()
    selection = formal_selection(args)
    if selection:
        identities["formal_selection"] = selection
    return identities


def observe_resource_wait(ledger: dict, receipt: dict) -> None:
    task = receipt.get("task_id")
    if not isinstance(task, str) or not task:
        return
    waits = receipt.get("waiting_resources")
    if ((receipt.get("status") == "queued" or receipt.get("resource_wait_only") is True)
            and receipt.get("execution_pending") is True
            and isinstance(waits, list) and waits):
        blocked = next((row["reason_code"] for row in waits if isinstance(row, dict)
                        and row.get("reason_code") in ("record_store_changed", "scout_store_contract_unavailable",
                                                       "record_store_rollback", "record_history_unconfirmed")), "")
        ledger["resource_wait"] = {"task_id": task, **({"recovery_required": blocked} if blocked else {})}
    elif ledger.get("resource_wait", {}).get("task_id") == task:
        ledger.pop("resource_wait", None)


@session_locked
def record_dispatch_intent(session_id: str, payload: dict) -> None:
    """Persist a conservative unknown row before an execution write leaves the client.

    Codex does not emit PostToolUse for every MCP transport failure, so the
    pre-dispatch identity is the only durable fence available to the client.
    """
    if not marker_active(session_id):
        return
    payload = effective_tool(payload)
    name = str(payload.get("tool_name") or "")
    args = payload.get("tool_input")
    if name not in DISPATCH_TOOLS or not isinstance(args, dict):
        return
    identities = dispatch_identities(args)
    request = identities.get("client_request_id")
    if not valid_dispatch_id(request):
        return
    ledger = read_ledger(session_id)
    dispatches = ledger.setdefault("agent_dispatches", [])
    previous = next((row for row in dispatches if row["tool"] == name
                     and row["request"].get("client_request_id") == request
                     and row["request"].get("session_id") == identities.get("session_id")), None)
    if previous is not None:
        if previous["state"] == "rejected":
            previous.update(request=identities, at=time.time(), state="unknown",
                            workflow_id=read_json(marker_path(session_id)).get("workflow_id"))
            previous.pop("rejection_code", None)
            write_ledger(session_id, ledger)
        return
    if len(dispatches) >= 32:
        terminal = next((row for row in dispatches if row["state"] in {"terminal", "rejected"}), None)
        if terminal is None:
            ledger["agent_dispatch_capacity_exhausted"] = True
            write_ledger(session_id, ledger)
            return
        dispatches.remove(terminal)
    dispatches.append({"tool": name, "request": identities, "at": time.time(), "state": "unknown",
                       "workflow_id": read_json(marker_path(session_id)).get("workflow_id")})
    write_ledger(session_id, ledger)


@session_locked
def record_agent_observation(session_id: str, payload: dict) -> dict | None:
    """Update the original dispatch and return its correlated formal admission, if any."""
    if not marker_active(session_id):
        return
    ledger = read_ledger(session_id)
    args = payload.get("tool_input")
    name = str(payload.get("tool_name") or "")
    if not isinstance(args, dict) or not name.startswith("mcp__mino__"):
        return
    owner = read_json(marker_path(session_id)).get("agent_task_id")
    if args.get("agent_task_id") and owner and args["agent_task_id"] != owner:
        return
    if args.get("workflow_id") and args["workflow_id"] != ledger.get("workflow_id"):
        return
    # Persist hashes and routing identities, never source code or raw results.
    identities = dispatch_identities(args)
    receipt = execution_receipt(payload.get("tool_response"), admission=name == "mcp__mino__task_admission")
    if name == "mcp__mino__case_run" and receipt and not isinstance(receipt.get("task_id"), str):
        receipt = None
    if identities:
        ledger["last_agent_observation"] = {"tool": name, "identities": identities,
                                          "at": time.time(), "accepted": receipt is not None}
    dispatches = ledger.setdefault("agent_dispatches", [])
    if name in {"mcp__mino__debug_case_execute", "mcp__mino__case_run"}:
        request = identities.get("client_request_id")
        if not valid_dispatch_id(request):
            write_ledger(session_id, ledger)
            return
        previous = next((row for row in dispatches if row["tool"] == name
                         and row["request"].get("client_request_id") == request
                         and row["request"].get("session_id") == identities.get("session_id")), None)
        if previous is None:
            # Never evict unresolved requests to make room for later dispatches.
            if len(dispatches) >= 32:
                terminal = next((row for row in dispatches if row["state"] in {"terminal", "rejected"}), None)
                if terminal is None:
                    ledger["agent_dispatch_capacity_exhausted"] = True
                    write_ledger(session_id, ledger)
                    return
                dispatches.remove(terminal)
            previous = {"tool": name, "request": identities, "at": time.time(), "state": "unknown",
                        "workflow_id": read_json(marker_path(session_id)).get("workflow_id")}
            dispatches.append(previous)
        admitted_task = previous.get("receipt", {}).get("task_id")
        mismatch = receipt is not None and ((admitted_task and receipt.get("task_id") not in (None, admitted_task))
                or (owner and receipt.get("agent_task_id") not in (None, "", owner)) or any(
                receipt.get(key) is not None and identities.get(key) is not None
                and receipt[key] != identities[key] for key in ("client_request_id", "session_id")) or (
                    name == "mcp__mino__case_run" and receipt.get("request_id") not in (None, request)) or (
                    isinstance(receipt.get("command"), dict)
                    and receipt["command"].get("request_id") != request))
        if mismatch:
            previous["receipt_mismatch"] = True
            receipt = None
        elif (receipt is not None and name == "mcp__mino__case_run" and previous["state"] == "terminal"
              and receipt.get("execution_pending") is not False):
            receipt = None  # Late admission cannot replace the final snapshot/version.
        if receipt is not None:
            ledger.setdefault("first_dispatch_at", time.time())
            if previous["state"] in {"unknown", "rejected"}:
                previous["state"] = "accepted"
            for key in ("task_id", "session_id", "client_request_id", "version", "code_hash", "workspace_hash"):
                if type(receipt.get(key)) in (str, int) and len(str(receipt[key])) <= 512:
                    previous.setdefault("receipt", {})[key] = receipt[key]
            if name == "mcp__mino__case_run" and previous["state"] != "terminal" and type(receipt.get("execution_pending")) is bool:
                previous["state"] = "waiting" if receipt["execution_pending"] else "terminal"
            if name == "mcp__mino__case_run" and previous.get("workflow_id") == ledger.get("workflow_id"):
                observe_resource_wait(ledger, receipt)
        elif not mismatch and previous["state"] == "unknown":
            rejected = dispatch_rejection(payload.get("tool_response"))
            if rejected:
                previous.update(state="rejected", rejection_code=rejected, updated_at=time.time())
    elif name == "mcp__mino__task_admission" and receipt is not None:
        task = receipt.get("run_id")
        request = args.get("request_id")
        if request and receipt.get("request_id") == request and isinstance(task, str) and task:
            for row in dispatches:
                if (row["tool"] == "mcp__mino__case_run" and row["state"] == "unknown"
                        and row["request"].get("client_request_id") == request):
                    row["state"] = "accepted"
                    row["receipt"] = {"task_id": task, "client_request_id": request}
                    row["updated_at"] = time.time()
                    ledger.setdefault("first_dispatch_at", time.time())
    elif name in {"mcp__mino__task_wait", "mcp__mino__task_snapshot", "mcp__mino__task_get"} and receipt is not None:
        task = receipt.get("task_id")
        if task and task == args.get("task_id") and type(receipt.get("execution_pending")) is bool:
            for row in dispatches:
                if (row["tool"] == "mcp__mino__case_run" and row.get("receipt", {}).get("task_id") == task
                        and not (row["state"] == "terminal" and receipt["execution_pending"])):
                    if row.get("workflow_id") and row["workflow_id"] == ledger.get("workflow_id"):
                        observe_resource_wait(ledger, receipt)
                    if row["state"] != "terminal":
                        row["state"] = "waiting" if receipt["execution_pending"] else "terminal"
                    if isinstance(receipt.get("version"), str) and len(receipt["version"]) <= 512:
                        row["receipt"]["version"] = receipt["version"]
                    row["updated_at"] = time.time()
    if name in {"mcp__mino__debug_case_execute", "mcp__mino__debug_case_status", "mcp__mino__debug_case_wait"} and receipt is not None:
        command = receipt.get("command")
        session = args.get("session_id")
        request = args.get("client_request_id")
        if (isinstance(command, dict) and command.get("request_id") == request
                and receipt.get("session_id") == session):
            for row in dispatches:
                if (row["tool"] == "mcp__mino__debug_case_execute"
                        and row["request"].get("session_id") == session
                        and row["request"].get("client_request_id") == request):
                    command_state = command.get("state")
                    phases = ("queued", "running", "completed")
                    if command_state in phases:
                        saved = row.setdefault("receipt", {})
                        prior = saved.get("command_state")
                        if ((row["state"] == "terminal" and command_state != "completed")
                                or (prior in phases and phases.index(prior) > phases.index(command_state))):
                            continue
                        if row["state"] != "terminal":
                            row["state"] = "terminal" if command_state == "completed" else "waiting"
                        ledger.setdefault("first_dispatch_at", time.time())
                        saved.update(session_id=session, client_request_id=request, command_state=command_state)
                        if type(receipt.get("next_version")) is int and receipt["next_version"] >= saved.get("next_version", 0):
                            saved["next_version"] = receipt["next_version"]
                        row["updated_at"] = time.time()
    if len(dispatches) < 32 or any(row["state"] in {"terminal", "rejected"} for row in dispatches):
        ledger.pop("agent_dispatch_capacity_exhausted", None)
    write_ledger(session_id, ledger)
    return receipt if name == "mcp__mino__case_run" else None


def observe_business_progress(ledger: dict, progress: dict) -> None:
    if (not isinstance(progress, dict) or progress.get('authority') != 'original_admitted_formal_receipts'
            or not isinstance(progress.get('decision_fingerprint'), str)
            or type(progress.get('formal_case_verdicts')) is not int):
        return
    now = time.time()
    previous = ledger.get('business_progress', {})
    changed = (progress['formal_case_verdicts'] > 0 and
               progress['decision_fingerprint'] != previous.get('decision_fingerprint') and
               (progress['formal_case_verdicts'] >= previous.get('formal_case_verdicts', 0)
                or bool(progress.get('last_decision_at') and
                        progress['last_decision_at'] > previous.get('last_decision_at', ''))))
    ledger.setdefault('business_observed_since', ledger.get('first_dispatch_at') or ledger.get('budget_started_at') or now)
    if changed:
        ledger['last_business_progress_at'] = now
        ledger['business_progress_tool_watermark'] = ledger.get('tool_calls', 0)
    ledger['business_progress'] = {k: progress[k] for k in (
        'authority', 'formal_case_verdicts', 'assertions_judged_cases', 'judgment_fingerprint',
        'decision_fingerprint', 'source_writeback_verified', 'dispatch_accepted', 'all_targets_decided',
        'last_decision_at') if k in progress}


def waiting_stalled(ledger: dict, now: float) -> bool:
    last = ledger.get("last_agent_progress_at", ledger.get("budget_started_at"))
    task = ledger.get("waiting_task_id")
    return bool(task and task == ledger.get("waiting_poll_timed_out") and ledger.get("waiting_for_task") is True
                and type(last) in (int, float) and now - last >= NO_PROGRESS_SECONDS)


def agent_watchdog_note(ledger: dict) -> str:
    start = ledger.get("budget_started_at")
    if type(start) not in (int, float):
        return ""
    now = time.time()
    business = ledger.get('business_progress')
    if isinstance(business, dict) and not business.get('all_targets_decided'):
        last_verdict = ledger.get('last_business_progress_at', ledger.get('business_observed_since', start))
        if (now - last_verdict >= NO_PROGRESS_SECONDS and
                ledger.get('tool_calls', 0) > ledger.get('business_progress_tool_watermark', 0)):
            return ('[Mino verdict stalled] Tool activity without a new admitted formal case verdict for 5 minutes. '
                    'Show the current case, original attempt/request, evidence and exact dependency; '
                    'judge and persist each completed case, ask a bounded business question for missing facts, '
                    'continue independent cases. Debug/heartbeat/schema/shell output are not formal progress. '
                    'Do not replay unknown writes, release resources, invent PASS, or retry indefinitely. '
                    'formal_case_verdicts=' + str(business.get('formal_case_verdicts')))
    waiting = ledger.get("waiting_for_task") is True or any(
        row.get("state") == "waiting" for row in ledger.get("agent_dispatches", []))
    last = ledger.get("last_agent_progress_at", start)
    if waiting_stalled(ledger, now):
        return ("[Mino wait stalled] The original task has not advanced for 5 minutes. "
                "Read its current status once and deliver a non-final waiting checkpoint; do not redispatch.")
    if not waiting and now - last >= NO_PROGRESS_SECONDS:
        return ("[Mino no-progress checkpoint] No evidence-backed Agent progress for 5 minutes. "
                "Show actual authored/debugged/formally judged counts and the specific missing dependency. "
                "Keep original requests and unknown writes; do not restart planning or publish PASS. "
                "last_success=" + json.dumps(ledger.get("last_success"), ensure_ascii=False)
                + "; next_tool=" + json.dumps(next_tool_hint(ledger), ensure_ascii=False))
    plan = {str(item) for item in (ledger.get("startup_activity_plan") or []) if isinstance(item, str) and item}
    expects_scout_dispatch = not (bool(plan) and plan <= NON_EXECUTION_ACTIVITIES)
    if expects_scout_dispatch and not ledger.get("first_dispatch_at") and now - start >= STARTUP_NOTICE_SECONDS:
        return ("[Mino startup delayed] No first Scout dispatch recorded after 2 minutes. "
                "Explain the exact missing binding/prerequisite with evidence, or perform the first "
                "authorized action in the locked order. Dispatch is not evidence or PASS.")
    return ""


def find_task_view(value: Any, depth: int = 0) -> dict | None:
    if depth > 8:
        return None
    if isinstance(value, str):
        parsed = _parse(value)
        return find_task_view(parsed, depth + 1) if not isinstance(parsed, str) else None
    if isinstance(value, dict):
        if failed_envelope(value):
            return None
        if (isinstance(value.get("task_id"), str) and value["task_id"] and isinstance(value.get("version"), str)
                and value["version"] and type(value.get("execution_pending")) is bool):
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


@session_locked
def record_task_view(session_id: str, view: dict, *, waited: bool = False) -> None:
    if not marker_active(session_id):
        return
    ledger = read_ledger(session_id)
    original = ledger.get("waiting_task_id")
    admitted = [row for row in ledger.get("agent_dispatches", [])
            if row.get("tool") == "mcp__mino__case_run" and row.get("workflow_id") == ledger.get("workflow_id")
            and row.get("receipt", {}).get("task_id") == view["task_id"]
            and row.get("state") in {"accepted", "waiting", "terminal"}]
    if view["execution_pending"] and any(row["state"] == "terminal" for row in admitted):
        return
    if original and original != view["task_id"]:
        if ledger.get("waiting_for_task") is True or not admitted:
            return
    elif not original and not admitted:
        return
    if ledger.get("waiting_version") != view["version"]:
        ledger["stagnant_continuations"] = 0
        ledger["last_agent_progress_at"] = time.time()
        ledger.pop("stop_checkpoint", None)
        ledger.pop("waiting_poll_timed_out", None)
    elif waited and view.get("execution_pending") is True and view.get("wait_timed_out") is True:
        ledger["waiting_poll_timed_out"] = view["task_id"]
        last = ledger.get("last_agent_progress_at", ledger.get("budget_started_at"))
        if type(last) in (int, float) and time.time() - last < NO_PROGRESS_SECONDS:
            ledger["stagnant_continuations"] = 0
    if view.get("execution_pending") is not True:
        ledger.pop("waiting_poll_timed_out", None)
    ledger.update(waiting_task_id=view["task_id"], waiting_version=view["version"],
                  waiting_for_task=view["execution_pending"] is True)
    observe_resource_wait(ledger, view)
    write_ledger(session_id, ledger)


def session_key(value: Any) -> str | None:
    if not isinstance(value, str) or not value.strip() or len(value) > 512:
        return None
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


NON_EXECUTION_ACTIVITIES = frozenset({'analysis', 'case_design', 'report'})
DESIGN_DELIVERY_ACTIVITIES = frozenset({'analysis', 'case_design'})
HOOK_ERROR_LOG_MAX_BYTES = 65536


def log_hook_error(hook_name: str, exc: BaseException, *, stage: str = "", base: Path | None = None) -> None:
    """Append a bounded, redacted single-line diagnostic entry without failing the hook."""
    try:
        directory = base or hooks_dir()
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / "mino-hook-errors.log"
        if path.exists() and path.stat().st_size > HOOK_ERROR_LOG_MAX_BYTES:
            try:
                tail = path.read_bytes()[-(HOOK_ERROR_LOG_MAX_BYTES // 2):]
                path.write_bytes(tail)
            except OSError:
                pass
        entry = {
            "ts": round(time.time(), 3),
            "hook": str(hook_name or "unknown")[:64],
            "stage": str(stage or "")[:64],
            "error_type": type(exc).__name__,
            "error": str(exc).replace("\n", " ")[:200],
        }
        line = json.dumps(entry, ensure_ascii=False) + "\n"
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        try:
            os.write(fd, line.encode("utf-8"))
        finally:
            os.close(fd)
    except OSError:
        return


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
    ledger = read_ledger(session_id)
    if ledger.get("awaiting_classification") or state.get("profile") not in {"testing", "execute-only"}:
        return False
    binding = state.get("workflow_id")
    if state.get("scope") == "startup":
        bound = ledger.get("startup_pending") is True
    elif state.get("scope") == "task":
        task_id = state.get("agent_task_id")
        bound = isinstance(task_id, str) and bool(task_id.strip())
    else:
        bound = (isinstance(binding, str) and bool(binding.strip())
                 and (not ledger.get("workflow_id") or ledger["workflow_id"] == binding))
    return (bound and state.get("session_id") == session_id and type(expires) in (int, float)
            and now < expires <= now + MARKER_TTL_SECONDS)


@session_locked
def activate(session_id: str, workflow_id: str = "") -> None:
    path = marker_path(session_id)
    if path is None:
        return
    previous = read_json(path) if marker_active(session_id) else {}
    payload = {"session_id": session_id, "expires_at": time.time() + MARKER_TTL_SECONDS}
    if previous.get("profile") in {"execute-only", "testing"}:
        payload["profile"] = previous["profile"]
    if previous.get("scope") == "startup":
        payload["scope"] = "startup"
    if previous.get("agent_task_id"):
        payload["agent_task_id"] = previous["agent_task_id"]
    if workflow_id:
        payload["workflow_id"] = workflow_id
    atomic_write(path, payload, 0o600)


@session_locked
def deactivate(session_id: str) -> None:
    path = marker_path(session_id)
    if path is not None:
        try:
            path.unlink()
        except OSError:
            pass


@contextmanager
def batch_ledger(session_id):
    """Commit the post-call observers' ledger updates once under the session lock."""
    with session_transaction(session_id):
        pending = {}
        _HELD_LOCKS.batch = (session_id, pending)
        try:
            yield
        finally:
            del _HELD_LOCKS.batch
            if "ledger" in pending:
                write_ledger(session_id, pending["ledger"])


def read_ledger(session_id: str) -> dict:
    ident, pending = getattr(_HELD_LOCKS, "batch", (None, {}))
    if ident == session_id and "ledger" in pending:
        return deepcopy(pending["ledger"])
    return read_json(ledger_path(session_id))


def write_ledger(session_id: str, ledger: dict) -> None:
    ident, pending = getattr(_HELD_LOCKS, "batch", (None, {}))
    if ident == session_id:
        pending["ledger"] = deepcopy(ledger)
        return
    path = ledger_path(session_id)
    if path is not None:
        atomic_write(path, ledger, 0o600)


def _parse(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    head = value.lstrip()[:1]
    if head not in ("{", "["):
        return value
    try:
        return json.loads(value)
    except (ValueError, RecursionError):
        return value


def failed_envelope(value: dict) -> bool:
    return (value.get("isError") is True or value.get("ok") is False or bool(value.get("error"))
            or ("code" in value and value["code"] != 200))


def successful_agent_task(value: Any, success: bool = False, depth: int = 0) -> dict | None:
    """Read a task view only through successful MCP/HTTP result envelopes."""
    if depth > 8:
        return None
    if isinstance(value, str):
        parsed = _parse(value)
        return successful_agent_task(parsed, success, depth + 1) if not isinstance(parsed, str) else None
    if isinstance(value, dict):
        if failed_envelope(value):
            return None
        success = success or value.get("ok") is True or value.get("isError") is False
        if (success and isinstance(value.get("task_id"), str) and type(value.get("revision")) is int
                and value.get("intent") in {"full", "execute_only"} and isinstance(value.get("activity_plan"), list)):
            return value
        items = [value[k] for k in ("result", "data", "structuredContent", "content", "text") if k in value]
    elif isinstance(value, list):
        items = value[:64]
    else:
        return None
    for item in items:
        found = successful_agent_task(item, success, depth + 1)
        if found is not None:
            return found
    return None


def find_startup_receipt(value: Any, success: bool = False, depth: int = 0) -> dict | None:
    if depth > 8:
        return None
    if isinstance(value, str):
        parsed = _parse(value)
        return find_startup_receipt(parsed, success, depth + 1) if not isinstance(parsed, str) else None
    if isinstance(value, dict):
        if failed_envelope(value):
            return None
        success = success or value.get('ok') is True or value.get('isError') is False or value.get('code') == 200
        protocol = value.get('startup_protocol')
        task_id = value.get('agent_task_id') or value.get('task_id')
        if (success and isinstance(protocol, dict) and protocol.get('contract') == 'agent_startup.v1'
                and task_id and protocol.get('task_id') == task_id):
            return protocol
        items = [value[k] for k in ('data', 'result', 'structuredContent', 'content', 'text') if k in value]
    elif isinstance(value, list):
        items = value[:64]
    else:
        return None
    for item in items:
        found = find_startup_receipt(item, success, depth + 1)
        if found:
            return found
    return None


AUTO_BIND_WRITE_TOOLS = frozenset({
    "mcp__mino__agent_task_start",
    "mcp__mino__agent_workflow_init",
    "mcp__mino__agent_workflow_start",
    "mcp__mino__case_run",
})


def _extract_workflow_id(response: Any, args: dict) -> str:
    flow = find_execution_view(response) or find_continuation(response)
    if isinstance(flow, dict) and isinstance(flow.get("workflow_id"), str) and flow["workflow_id"].strip():
        return flow["workflow_id"].strip()
    for obj in response_objects(response):
        wf = obj.get("workflow_id")
        if isinstance(wf, str) and wf.strip() and not failed_envelope(obj):
            return wf.strip()
    wf_arg = args.get("workflow_id")
    return wf_arg.strip() if isinstance(wf_arg, str) and wf_arg.strip() else ""


@session_locked
def auto_bind_from_write_tool(session_id: str, payload: dict) -> bool:
    """Auto-arm session guard only from successful explicit formal QA write tools.

    Read-only MCP tools, failed responses, and unattached Tier-1 debug tools
    never activate a testing session.
    """
    tool_name = str(payload.get("tool_name") or "")
    if tool_name not in AUTO_BIND_WRITE_TOOLS:
        return False
    args = payload.get("tool_input")
    if not isinstance(args, dict):
        return False
    response = payload.get("tool_response")
    if discovery_failed(response) or discovery_response(response) is None:
        return False
    mpath = marker_path(session_id)
    if mpath is None:
        return False
    marker = read_json(mpath)
    ledger = read_ledger(session_id)
    now = time.time()
    existing_profile = (marker.get("profile") if marker.get("profile") in {"testing", "execute-only"}
                        else ledger.get("suspended_profile") if ledger.get("suspended_profile") in {"testing", "execute-only"}
                        else "testing")

    if tool_name == "mcp__mino__agent_task_start":
        if marker.get("scope") == "startup" and ledger.get("startup_pending") is True:
            return False
        view = successful_agent_task(response)
        if not view or view.get("source") != "external_agent":
            return False
        if view["task_id"] != args.get("task_id"):
            return False
        task_id = view["task_id"]
        profile = "execute-only" if view.get("intent") == "execute_only" else "testing"
        protocols = view.get("startup_protocol") or {}
        wf_ids = protocols.get("workflow_ids") or [
            r["id"] for r in view.get("links", [])
            if isinstance(r, dict) and r.get("kind") == "workflow" and r.get("relation", "scope") == "scope" and r.get("id")
        ]
        wf_id = str(wf_ids[0]).strip() if wf_ids else ""
        new_marker: dict[str, Any] = {
            "session_id": session_id,
            "profile": profile,
            "agent_task_id": task_id,
            "expires_at": now + MARKER_TTL_SECONDS,
            "auto_bound": True,
        }
        if wf_id:
            new_marker["workflow_id"] = wf_id
        else:
            new_marker["scope"] = "task"
        atomic_write(mpath, new_marker, 0o600)
        ledger.update(
            session_id=session_id,
            agent_task_id=task_id,
            awaiting_classification=False,
            suspended_profile=profile,
            startup_pending=False,
        )
        if wf_id:
            ledger["workflow_id"] = wf_id
        elif ledger.get("agent_task_id") == task_id:
            ledger.setdefault("workflow_id", "")
        write_ledger(session_id, ledger)
        return True

    # Formal workflow init/start or formal case_run (only when bound to a workflow_id)
    wf_id = _extract_workflow_id(response, args)
    if not wf_id:
        return False
    task_id = str(args.get("agent_task_id") or marker.get("agent_task_id") or ledger.get("agent_task_id") or "").strip()
    new_marker = {
        "session_id": session_id,
        "profile": existing_profile,
        "workflow_id": wf_id,
        "expires_at": now + MARKER_TTL_SECONDS,
        "auto_bound": True,
    }
    if task_id:
        new_marker["agent_task_id"] = task_id
    atomic_write(mpath, new_marker, 0o600)
    if ledger.get("workflow_id") and ledger["workflow_id"] != wf_id:
        ledger.update(execution_checkpoint=False, execution_query={}, stagnant_continuations=0)
        ledger.pop("stop_checkpoint", None)
    ledger.update(
        session_id=session_id,
        workflow_id=wf_id,
        awaiting_classification=False,
        suspended_profile=existing_profile,
        startup_pending=False,
    )
    if task_id:
        ledger["agent_task_id"] = task_id
    write_ledger(session_id, ledger)
    return True


@session_locked
def record_startup_response(session_id: str, payload: dict) -> None:
    """Only an explicitly armed current turn may consume startup lifecycle receipts."""
    if not marker_active(session_id):
        return
    marker, ledger = read_json(marker_path(session_id)), read_ledger(session_id)
    if ledger.get('awaiting_classification') or not ledger.get('startup_pending'):
        return
    before = (ledger.get('startup_phase'), ledger.get('startup_workflow_id'), ledger.get('startup_progress'))
    name = str(payload.get('tool_name', '')).removeprefix('mcp__mino__')
    args = payload.get('tool_input') or {}
    response = payload.get('tool_response')
    if not isinstance(args, dict):
        return
    view = successful_agent_task(response)
    expected = ledger.get('startup_task_id') or marker.get('agent_task_id')
    if name == 'agent_task_start' and view and view.get('source') == 'external_agent':
        if view['task_id'] != args.get('task_id') or (expected and expected != view['task_id']):
            return
        expected = ledger['startup_task_id'] = view['task_id']
        marker['agent_task_id'] = expected
        atomic_write(marker_path(session_id), marker)
        ledger['startup_phase'] = 'registered'
    if not expected or (args.get('agent_task_id') or args.get('task_id')) != expected:
        return
    if view and view['task_id'] == expected:
        announced = bool(view.get('startup_delivered') or view.get('requires_visible_startup') is False)
        if announced:
            ledger['startup_phase'] = 'announced'
        if announced and view.get('phase') and view.get('next_action'):
            ledger['startup_phase'] = 'phase_reported'
        protocols = view.get('startup_protocol') or {}
        ids = protocols.get('workflow_ids') or [r['id'] for r in view.get('links', [])
            if r.get('kind') == 'workflow' and r.get('relation', 'scope') == 'scope']
        if ids and ledger.get('startup_phase') == 'phase_reported':
            ledger['startup_workflow_id'] = ids[0]
            ledger['startup_phase'] = 'workflow_bound'
        if protocols.get('startup_ready') is True:
            ledger['startup_progress'] = True
        activity_plan = [str(item) for item in (view.get('activity_plan') or []) if isinstance(item, str) and item]
        if activity_plan:
            ledger['startup_activity_plan'] = activity_plan
        status = view.get('reported_status', view.get('status'))
        plan_set = set(activity_plan)
        if (status == 'completed' and bool(plan_set)
                and plan_set <= NON_EXECUTION_ACTIVITIES
                and bool(plan_set & DESIGN_DELIVERY_ACTIVITIES)
                and view.get('startup_delivered') and view.get('phase') and view.get('next_action')
                and any(r.get('kind') == 'design_baseline' and r.get('relation', 'scope') == 'scope'
                        for r in view.get('links', []))):
            ledger.update(startup_pending=False, terminal=True, required=False)
            write_ledger(session_id, ledger)
            deactivate(session_id)
            return
        if status in {'waiting_user', 'paused', 'failed', 'cancelled'}:
            ledger['startup_blocker'] = {'status': status, 'summary': args.get('summary', ''),
                                        'next_action': args.get('next_action', '')}
    protocol = find_startup_receipt(response)
    if protocol and protocol['task_id'] == expected:
        ids = protocol.get('workflow_ids') or []
        if protocol.get('phase_reported') and ids and protocol.get('stage') in {'workflow_bound', 'progressing'}:
            ledger.update(startup_phase='workflow_bound', startup_workflow_id=ids[0])
        receipt = protocol.get('progress_receipt') or {}
        if protocol.get('startup_ready') and receipt.get('workflow_id') in ids:
            ledger['startup_progress'] = True
    # A query can verify the already explicitly bound workflow, never arm/promote a turn.
    if marker.get('workflow_id') and args.get('workflow_id') == marker['workflow_id']:
        flow = find_execution_view(response) or find_continuation(response)
        if flow and flow.get('workflow_id') == marker['workflow_id']:
            ledger['startup_workflow_id'] = marker['workflow_id']
            if ledger.get('startup_phase') == 'phase_reported':
                ledger['startup_phase'] = 'workflow_bound'
        if (name in {'agent_workflow_start', 'agent_workflow_plan', 'agent_workflow_draft',
                     'agent_workflow_context', 'agent_workflow_execution', 'debug_case_execute', 'case_run'}
                and not (name == 'agent_workflow_execution' and (args.get('execution') or {}).get('action') == 'query')
                and flow and flow.get('workflow_id') == marker['workflow_id']
                and discovery_response(response) is not None and not discovery_failed(response)):
            ledger['startup_progress'] = True
    if (ledger.get('startup_progress') and ledger.get('startup_phase') == 'workflow_bound'
            and marker.get('workflow_id') == ledger.get('startup_workflow_id')):
        ledger['startup_pending'] = False
    if before != (ledger.get('startup_phase'), ledger.get('startup_workflow_id'), ledger.get('startup_progress')):
        ledger['stagnant_continuations'] = 0
        ledger.pop('stop_checkpoint', None)
    write_ledger(session_id, ledger)



@session_locked
def sync_reconfigured_profile(session_id: str, query: dict, response: Any) -> bool:
    """Synchronize an active same-task execute-only guard after a committed CAS."""
    if not marker_active(session_id):
        return False
    marker = read_json(marker_path(session_id))
    ledger = read_ledger(session_id)
    expected = query.get("expected_revision")
    task_id = marker.get("agent_task_id") or ledger.get("agent_task_id")
    plan = query.get("activity_plan")
    if (marker.get("profile") != "execute-only" or ledger.get("awaiting_classification")
            or not task_id or query.get("task_id") != task_id
            or query.get("intent") != "full" or not isinstance(plan, list) or "authoring" not in plan
            or not isinstance(query.get("event_id"), str) or not query["event_id"].strip()
            or type(expected) is not int or expected < 0):
        return False
    view = successful_agent_task(response)
    if (view is None or view["task_id"] != task_id or view["intent"] != "full"
            or view["activity_plan"] != plan or view["revision"] <= expected
            or view.get("reported_status", view.get("status")) in {"completed", "failed", "cancelled"}):
        return False
    marker["profile"] = "testing"
    atomic_write(marker_path(session_id), marker)
    hard_blocked = bool(ledger.get("external_blocked") or ledger.get("unresolved_writes") or ledger.get("unknown_writes"))
    ledger.update(suspended_profile="testing", execution_checkpoint=False, recovery_action="",
                  reconfigure_event_id=query["event_id"], agent_task_revision=view["revision"],
                  current_phase="authoring", next_action=str(view.get("next_action") or
                      "Recover the original bounded work package and authoring next_actions"),
                  blocked=hard_blocked, reason=ledger.get("reason", "") if hard_blocked else "",
                  required=not (hard_blocked or ledger.get("paused") or ledger.get("terminal")))
    ledger["stagnant_continuations"] = 0
    ledger.pop("stop_checkpoint", None)
    write_ledger(session_id, ledger)
    return True


def find_continuation(value: Any, depth: int = 0) -> dict | None:
    """Find the first ``continuation`` object in a tool response of unknown shape."""
    if depth > 8:
        return None
    if isinstance(value, str):
        parsed = _parse(value)
        return find_continuation(parsed, depth + 1) if not isinstance(parsed, str) else None
    if isinstance(value, dict):
        if failed_envelope(value):
            return None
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
        if failed_envelope(value):
            return None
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


def recoverable_action(raw: dict) -> str:
    recovery = raw.get("recovery")
    recovery = recovery if isinstance(recovery, dict) else {}
    required = recovery.get("required_action") or raw.get("required_action")
    action = required.get("action") if isinstance(required, dict) else required
    if (isinstance(action, str) and action in RECOVERY_ACTIONS
            and not (raw.get("unresolved_writes") or raw.get("unresolved_write_count")
                     or raw.get("external_blocked") or raw.get("unknown_writes") or raw.get("paused"))):
        return action
    return ""


def external_block(raw: dict) -> bool:
    return bool(raw.get("external_blocked") or raw.get("unresolved_writes") or raw.get("unknown_writes")
                or raw.get("blocked") is True and not recoverable_action(raw))


@session_locked
def record_execution_view(session_id: str, query: dict, view: dict) -> None:
    ledger = read_ledger(session_id)
    marker = read_json(marker_path(session_id))
    if (not marker_active(session_id) or ledger.get("awaiting_classification")
            or not marker.get("workflow_id") or marker["workflow_id"] != view["workflow_id"]):
        return
    observe_business_progress(ledger, view.get('business_progress'))
    write_ledger(session_id, ledger)
    action = view["next_action"]
    execution_state = view.get("execution_state", ledger.get("execution_state"))
    execution_state = execution_state if isinstance(execution_state, dict) else {}
    combined = {**execution_state, **view, **action}
    for field in ("unresolved_writes", "unknown_writes", "active_attempts"):
        if field in combined and not execution_state.get("complete", False):
            # Partial previews cannot discard an identity omitted by pagination.
            values = ledger.get(field, []) + combined[field] if isinstance(combined[field], list) and isinstance(ledger.get(field, []), list) else combined[field]
            if isinstance(values, list):
                combined[field] = list({json.dumps(item, sort_keys=True): item for item in values}.values())
    safety = {k: combined.get(k, ledger.get(k)) for k in ("unresolved_writes", "unknown_writes", "external_blocked")}
    safety["external_blocked"] = combined.get("external_blocked", False)
    unit = str(action.get("case_id") or "")[:128]
    reason = str(action.get("reason_code") or "")[:128]
    pending = action.get("action") in {"run_formal", "run_full_manifest", "wait_formal", "review_formal",
                                       "writeback", "reconcile_writeback", "report"}
    required_action = action.get("required_action")
    required_action = required_action if isinstance(required_action, dict) else {}
    recovery = recoverable_action({**combined, **safety}) if action.get("action") == "blocked" else ""
    external = external_block({**combined, **safety, "blocked": action.get("action") == "blocked"})
    external = external or bool(execution_state.get("unresolved_write_count"))
    waiting = action.get("action") == "wait_formal"
    prior_rerun = ledger.get("rerun_recovery_context", {})
    previous_query = prior_rerun.get("execution_query") or ledger.get("execution_query", {})
    same_rerun = (ledger.get("workflow_id") == view["workflow_id"] and bool(query.get("rerun_request_id"))
                  and query.get("rerun_request_id") == previous_query.get("rerun_request_id")
                  and query.get("rerun_case_ids") == previous_query.get("rerun_case_ids"))
    identities = combined.get("unresolved_writes", []) or combined.get("active_attempts", [])
    tasks = {item.get("task_id") for item in identities if isinstance(item, dict) and item.get("task_id")} if isinstance(identities, list) else set()
    same_workflow = ledger.get("workflow_id") == view["workflow_id"]
    retained_task = prior_rerun.get("task_id") if same_rerun else ""
    retained_request = prior_rerun.get("client_request_id") if same_rerun else ""
    new_rerun = bool(query.get("rerun_request_id") and query["rerun_request_id"] != previous_query.get("rerun_request_id"))
    if same_workflow and not new_rerun:
        retained_task = retained_task or ledger.get("execution_task_id", "")
        retained_request = retained_request or ledger.get("execution_client_request_id", "")
    task_id = action.get("task_id") or (next(iter(tasks)) if len(tasks) == 1 else "") or retained_task
    client_request_id = action.get("client_request_id") or retained_request
    checkpoint = [view["workflow_id"], query.get("case_order", "locked"),
                  action.get("action"), unit, reason, task_id, action.get("revision"), recovery,
                  query.get("rerun_case_ids"), query.get("rerun_request_id"), client_request_id,
                  required_action, execution_state, view.get("revision")]
    token = hashlib.sha256(json.dumps(checkpoint, ensure_ascii=False).encode()).hexdigest()
    delivered_query = (action.get("action") == "report" and ledger.get("query_delivery_confirmed")
                       and ledger.get("checkpoint_report", {}).get("state_token") == token)
    no_progress_reads = (int(ledger.get("recovery_no_progress_reads") or 0) + 1
                         if recovery and ledger.get("state_token") == token else 0)
    args = {k: v[:128] for k, v in query.items()
            if k in {"case_order", "environment", "app_id", "surface", "expected_sheet_id",
                     "expected_spreadsheet_token"} and isinstance(v, str)}
    rerun_ids, rerun_request = query.get("rerun_case_ids"), query.get("rerun_request_id")
    if (isinstance(rerun_ids, list) and rerun_ids and all(isinstance(unit, str) for unit in rerun_ids)
            and isinstance(rerun_request, str) and rerun_request):
        args.update(rerun_case_ids=list(rerun_ids), rerun_request_id=rerun_request)
    envelope = {"workflow_id": view["workflow_id"], "state_token": token,
        "current_phase": 'binding_recovery' if recovery else 'execution',
        "required": (pending and not delivered_query) or bool(recovery), "blocked": action.get("action") == "blocked" and not recovery,
        "paused": False, "terminal": False, "recovery_action": recovery, "external_blocked": external,
        "report_pending": action.get("action") == "report" and not delivered_query, "query_complete": action.get("action") == "report",
        "query_delivery_confirmed": bool(delivered_query), "execution_state": execution_state,
        "recovery_no_progress_reads": no_progress_reads,
        "next_action": f"{recovery or action.get('action', '')}: {unit}", "next_units": [unit] if unit else [],
        "reason": reason, "execution_query": args, "execution_checkpoint": True,
        "execution_action": action.get("action", ""), "execution_task_id": task_id,
        "execution_revision": action.get("revision") or (ledger.get("execution_revision", "") if same_workflow else ""),
        "execution_required_action": required_action,
        "execution_client_request_id": client_request_id,
        "waiting_for_task": waiting, "waiting_task_id": (action.get("task_id") if waiting else
            ledger.get("waiting_task_id", "") if recovery else ""),
        "waiting_version": (ledger.get("waiting_version", "")
                            if recovery or waiting and ledger.get("waiting_task_id") == action.get("task_id") else "")}
    envelope.update({k: combined[k] for k in ("unresolved_writes", "unknown_writes", "active_attempts") if k in combined})
    if "rerun_request_id" in args:
        # Recovery identity survives a server-directed change of active query.
        envelope["rerun_recovery_context"] = {"workflow_id": view["workflow_id"], "execution_query": args,
                                             "task_id": task_id, "client_request_id": client_request_id}
    update_from_response(session_id, envelope)


def normalize_envelope(raw: Any) -> dict | None:
    if not isinstance(raw, dict):
        return None
    workflow_id = raw.get("workflow_id")
    if not isinstance(workflow_id, str) or not workflow_id.strip():
        return None
    terminal = raw.get("terminal") is True
    paused = raw.get("paused") is True
    recovery = recoverable_action(raw)
    blocked = raw.get("blocked") is True and not recovery
    required = (raw.get("required") is True or bool(recovery)) and not (terminal or paused or blocked)
    next_units = raw.get("next_units")
    return {
        "required": required,
        "workflow_id": workflow_id.strip()[:128],
        "original_goal": str(raw.get("original_goal") or "")[:500],
        "plan_hash": str(raw.get("plan_hash") or "")[:64],
        "current_phase": str(raw.get("current_phase") or "")[:80],
        "next_action": (recovery or str(raw.get("next_action") or ""))[:800],
        "recovery_action": recovery,
        "external_blocked": external_block(raw),
        "next_units": [str(u)[:128] for u in next_units[:20]] if isinstance(next_units, list) else [],
        "state_token": str(raw.get("state_token") or "")[:64],
        "terminal": terminal,
        "paused": paused,
        "blocked": blocked,
        "reason": str(raw.get("reason") or "")[:500],
        "delivery_status": str(raw.get("delivery_status") or "")[:40],
        "business_progress": raw.get('business_progress') or (raw.get('coverage') or {}).get('business_progress'),
        **{k: raw[k] for k in ("unresolved_writes", "unknown_writes") if k in raw},
    }


@session_locked
def update_from_response(session_id: str, envelope: dict) -> dict:
    """Persist the latest continuation envelope for one Codex session."""
    ledger = read_ledger(session_id)
    token = envelope["state_token"]
    progressed = not ledger or ledger.get("state_token") != token
    # Some servers retain the source token while a dependency is resolved.
    # A bound authoritative unblock invalidates the old handoff, not write receipts.
    resumed = (envelope.get("required") is True
               and any(ledger.get(key) for key in ("blocked", "paused", "external_blocked"))
               and not any(envelope.get(key) for key in
                           ("blocked", "paused", "external_blocked", "terminal")))
    active = marker_active(session_id)
    marker = read_json(marker_path(session_id))
    binding = marker.get("workflow_id")
    if not active and ledger and ledger.get("workflow_id") == envelope["workflow_id"]:
        ledger["awaiting_classification"] = True
        write_ledger(session_id, ledger)
    if (not active or ledger.get("awaiting_classification") or not binding
            or binding != envelope["workflow_id"]):
        return ledger
    if (ledger.get("report_pending") and "report_pending" not in envelope
            and not (envelope["terminal"] or envelope["paused"] or envelope["blocked"])):
        envelope["required"] = True
    progress = envelope.pop('business_progress', None)
    observe_business_progress(ledger, progress)
    ledger.update(envelope)
    ledger["checkpoint_pending"] = False
    ledger["awaiting_classification"] = not active
    ledger["session_id"] = session_id
    ledger["updated_at"] = time.time()
    ledger["continuations"] = int(ledger.get("continuations") or 0)
    # Identical reads do not reset stagnation; an authoritative unblock does.
    if progressed or resumed:
        ledger["stagnant_continuations"] = 0
        ledger.pop("stop_checkpoint", None)
    else:
        ledger["stagnant_continuations"] = int(ledger.get("stagnant_continuations") or 0)
    write_ledger(session_id, ledger)
    if envelope["terminal"]:
        ledger["report_pending"] = False
        write_ledger(session_id, ledger)
        deactivate(session_id)
    elif active:
        activate(session_id, envelope["workflow_id"])
    return ledger


def execution_context(ledger: dict) -> str:
    workflow_id = ledger.get("workflow_id", "")
    if ledger.get("recovery_action"):
        return recovery_context(ledger)
    query = ledger.get("execution_query", {})
    detail = json.dumps({**query, "section": "execution", "workflow_id": workflow_id}, ensure_ascii=False)
    request_identity = (" Retain admitted task_id=" + str(ledger.get("execution_task_id", ""))
                        + "; client_request_id=" + str(ledger.get("execution_client_request_id", ""))
                        + ". Only an explicit new user retest request gets a new attempt; "
                        "recover an admitted old request read-only, never replace its request ID.")
    request_context = " Retain execution query=" + detail + "." + request_identity
    retained = ledger.get("rerun_recovery_context")
    if isinstance(retained, dict) and retained.get("execution_query") != query:
        request_context += " Original admitted rerun recovery identity=" + json.dumps(retained, ensure_ascii=False) + "."
    action = ledger.get("execution_action")
    if action == "report":
        return ("[Mino report pending] The selected query has completed, not the workflow delivery. "
                "Deliver the evidenced report for ONLY the authorized scope using agent_workflow_report. "
                "Use final=true only when the whole locked workflow is closed; a subset rerun uses final=false. "
                "Expose the confirmed report_id and remaining scope, not a future promise. "
                "Do not dispatch again, expand rerun_case_ids, or drop rerun_request_id to manufacture completion."
                + request_context)
    if action in {"writeback", "reconcile_writeback"}:
        required = ledger.get("execution_required_action", {})
        return ("[Mino execute-only " + action + "] Use the official native provider skill. "
                "Retain server-required context=" + json.dumps(required, ensure_ascii=False) + ". "
                "Mino does not execute provider writes. Do not call retired case_sheet_writeback or case_sheet_reconcile. "
                "Reconcile an uncertain original request read-only; never replay it or redispatch the test. "
                "After native write/readback, discover source_write_receipt and supply its complete schema, "
                "original source/provider identity, formal receipt_set_hash and original request references. "
                "For reconciliation supply reconciles_request_id and preserve the original uncertain receipt. "
                "Only matching readback hashes and a confirmed receipt complete delivery. Use a verified result-column/object binding. "
                + request_context + " After a new evidenced receipt, refresh the original request once. "
                "No new evidence: deliver a non-final checkpoint, not a polling loop. A task switch takes precedence.")
    if ledger.get("execution_action") == "review_formal":
        return ("[Mino execute-only review_formal] Read original sealed evidence for task_id="
                + str(ledger.get("execution_task_id", ""))
                + "; finish judgment, required receipts and pending writeback/reconciliation. "
                "Task termination alone is not delivery; do not redispatch the admitted request."
                + request_context
                + " Keep this query as recovery identity, not a polling requirement. "
                "Do not repeatedly read the same review query without new evidence. "
                "After evidenced judgment/writeback changes, refresh the original request once and follow the "
                "server-returned completion/query transition. Preserve the rerun identity through reconciliation; "
                "do not drop it to manufacture completion or invent a new request. "
                "If no supported transition is available, deliver a non-final capability checkpoint, not a review loop. "
                "A user task switch takes precedence.")
    if ledger.get("waiting_for_task") and ledger.get("waiting_task_id"):
        return ("[Mino execute-only wait] Retain workflow_id=" + workflow_id + "; wait on task_wait(task_id="
                + str(ledger["waiting_task_id"]) + ", after_version=" + str(ledger.get("waiting_version", ""))
                + "). No change: do not reread workflow, source, catalog, or evidence. On terminal/change, read only needed pages and recover the original next action."
                + request_context + " A user task switch takes precedence.")
    return (
        "[Mino execute-only] This turn is explicitly bound to this test workflow. "
        "Read agent_workflow_get(" + detail + ") for the fixed first case and next action. "
        "Preserve case_order and dispatch bindings. Do not repeat preflight, source reading, "
        "unrelated repository discovery, initialization, or authoring. Resolve missing bindings boundedly; "
        "they do not prove scripts are absent. Manual cases completed is not script implementation. "
        "An explicit human mode correction uses agent_task_reconfigure on the original task, "
        "then a verified, explicit local profile change; preserve locked scope and unknown writes. "
        + request_identity + " "
        "Use the returned stable client_request_id for a new run_full_manifest; never mint a replacement on recovery. "
        "A new user request takes precedence; do not continue after a task switch."
    )


def steer_context(ledger: dict) -> str:
    if ledger.get("recovery_action"):
        return recovery_context(ledger)
    if read_json(marker_path(ledger.get("session_id", ""))).get("profile") == "execute-only":
        return execution_context(ledger)
    if ledger.get("report_pending"):
        return execution_context(ledger)
    return (
        "[Mino test continuation] Continue only while the current request remains bound "
        "to this test task. A new request, pause, cancellation, or task switch takes precedence. "
        f"workflow_id={ledger.get('workflow_id', '')}; "
        f"goal={ledger.get('original_goal', '')}; phase={ledger.get('current_phase', '')}; "
        f"next_action={ledger.get('next_action', '')}; next_units={ledger.get('next_units', [])}; "
        "execution_query=" + json.dumps(ledger.get("execution_query", {}), ensure_ascii=False)
        + "; recovery identities=" + json.dumps({k: ledger.get(k) for k in (
            "execution_task_id", "execution_client_request_id", "unresolved_writes", "active_attempts")}, ensure_ascii=False) + ". "
        "Use the recorded next action; refresh a bounded workflow section only when it changed or bindings are missing. "
        "Do not recreate the workflow or equate a partial pass with complete coverage."
    )[:1800]


def recovery_context(ledger: dict) -> str:
    return (
        f"[Mino bounded preparation recovery] workflow_id={ledger.get('workflow_id', '')}; "
        f"required_action={ledger.get('recovery_action', '')}; units={ledger.get('next_units', [])}. "
        "Perform this concrete action now: inspect the existing authorized repository's case mapping and fixed revision, "
        "or compare the current requested source identity with the candidate locked provenance. "
        "Do not merely reread the same blocked workflow preview or scan unrelated repositories. "
        "Keep locked source/IDs/order/inputs, original task/attempt/request IDs and unknown writes; no blind write replay. "
        "Record checked paths/source facts and the evidence-driven branch. Existing scripts need verified binding repair; "
        "proven missing scripts need authorized same-task audited reconfigure before authoring. "
        "Wrong-source links need verified role correction, not source replacement. "
        "Repeated no-progress or genuine blockers require a non-final checkpoint, never PASS/completion. "
        "A new user request takes precedence."
    )


def stop_reason(ledger: dict) -> str:
    if ledger.get('startup_pending'):
        return ('[Mino same-turn startup incomplete] stage=' + str(ledger.get('startup_phase', 'preflight'))
            + '; current task=' + str(ledger.get('startup_task_id', 'not_registered'))
            + '. Continue the authorized startup now: preflight once, actual task registration, commentary '
              '(not final_answer), delivery event with phase/next_action, verify current owned workflow, '
              'explicitly promote --activate-session with real workflow/task/profile, then perform the '
              'bounded preparation/authoring/debug/formal next action. A successful list/get/link or heartbeat '
              'alone is not progress. Do not reuse unrelated old tasks or replay unknown writes. '
              'Real blockers or stagnation require the exact non-final checkpoint, not a completion promise.')
    if ledger.get("checkpoint_pending"):
        return (
            "[Mino fresh checkpoint required] This turn was explicitly bound to workflow_id="
            + str(ledger.get("workflow_id", ""))
            + "; recover its bounded original work_package/execution checkpoint now, with saved query="
            + json.dumps(ledger.get("execution_query", {}), ensure_ascii=False)
            + ". Preserve source, scope, profile, request/attempt IDs and unknown writes. "
            "Read-only reconciliation precedes any dispatch; do not initialize, replay writes, "
            "or treat an old terminal/blocker as a fresh verdict. Do not promise future execution "
            "and end the turn before checking the original workflow."
        )
    return steer_context(ledger) + (
        " Continue the unfinished work in this explicitly bound turn. Do not promise future execution and stop. "
        "Stop on delivery, a user task switch/pause/cancellation, a recorded blocker, "
        "or repeated lack of progress."
    )


def find_report_receipt(value: Any, success: bool = False, depth: int = 0) -> dict | None:
    if depth > 8:
        return None
    if isinstance(value, str):
        parsed = _parse(value)
        return find_report_receipt(parsed, success, depth + 1) if not isinstance(parsed, str) else None
    if isinstance(value, dict):
        if failed_envelope(value):
            return None
        success = success or value.get("ok") is True or value.get("isError") is False or value.get("code") == 200
        if (success and isinstance(value.get("workflow_id"), str)
                and isinstance(value.get("report_id"), str) and value["report_id"].strip() and len(value["report_id"]) <= 128
                and type(value.get("final")) is bool):
            return value
        items = [value[k] for k in ("result", "data", "structuredContent", "content", "text") if k in value]
    elif isinstance(value, list):
        items = value[:64]
    else:
        return None
    for item in items:
        found = find_report_receipt(item, success, depth + 1)
        if found is not None:
            return found
    return None


@session_locked
def record_report_receipt(session_id: str, query: dict, response: Any) -> None:
    receipt = find_report_receipt(response)
    ledger = read_ledger(session_id)
    marker = read_json(marker_path(session_id))
    if (receipt is None or not marker_active(session_id) or ledger.get("awaiting_classification")
            or not marker.get("workflow_id") or marker["workflow_id"] != query.get("workflow_id")
            or receipt["workflow_id"] != marker["workflow_id"] or receipt["final"] != query.get("final", False)):
        return
    ledger["checkpoint_report"] = {"report_id": receipt["report_id"], "final": receipt["final"],
        "workflow_id": receipt["workflow_id"], "execution_query": ledger.get("execution_query", {}),
        "state_token": ledger.get("state_token", ""), "coverage": receipt.get("coverage")}
    scope = ledger.get("execution_query", {})
    if (ledger.get("report_pending") and ledger.get("query_complete") and not receipt["final"]
            and scope.get("rerun_request_id") and scope.get("rerun_case_ids")):
        ledger.update(report_pending=False, query_delivery_confirmed=True, required=False)
    write_ledger(session_id, ledger)


def checkpoint_facts(ledger: dict, note: str) -> dict:
    return {"stop_reason": note, "evidence_status": "not_verified_by_hook",
            "last_success": ledger.get("last_success"), "next_tool": next_tool_hint(ledger),
            "rate_limit": ledger.get("rate_limit"),
            **{key: ledger.get(key) for key in (
                "agent_task_id", "startup_task_id", "startup_phase", "startup_workflow_id", "startup_pending", "startup_blocker", "current_phase", "next_action", "next_units", "reason",
                "execution_query", "execution_task_id", "execution_client_request_id", "execution_revision", "execution_state",
                "execution_required_action", "rerun_recovery_context", "client_request_id", "writeback_request_id",
                "unresolved_writes", "unknown_writes", "active_attempts", "checkpoint_pending", "checkpoint_report", "resource_wait")}}


def checkpoint_acknowledged(message: Any, checkpoint: dict) -> bool:
    """Accept an identity-bound visible receipt, never a future-tense promise."""
    if not isinstance(message, str) or len(message) > MAX_CHECKPOINT_MESSAGE_CHARS:
        return False
    candidates = [message, *re.findall(r"```(?:json)?\s*\n(.*?)\n```", message, re.S)]
    for text in candidates:
        value = _parse(text)
        ack = value.get("mino_checkpoint") if isinstance(value, dict) else None
        if not isinstance(ack, dict):
            continue
        if any(ack.get(k) != checkpoint.get(k) for k in ("checkpoint_id", "workflow_id", "state_token", "facts")):
            continue
        if ack.get("final") is not False:
            continue
        summary = ack.get("summary")
        if (isinstance(summary, dict) and all(isinstance(summary.get(k), str) and summary[k].strip()
                for k in ("actual_execution", "actual_writeback", "remaining", "unblock_condition"))):
            return True
    return False


@session_locked
def checkpoint_stop(session_id: str, ledger: dict, note: str, message: Any) -> dict:
    facts = checkpoint_facts(ledger, note)
    encoded = json.dumps(facts, ensure_ascii=False, sort_keys=True)
    if len(encoded) > 12000:
        facts = {"stop_reason": note, "evidence_status": facts["evidence_status"],
                 "agent_task_id": facts["agent_task_id"], "facts_sha256": hashlib.sha256(encoded.encode()).hexdigest()}
    checkpoint = ledger.get("stop_checkpoint", {})
    if (checkpoint.get("facts") != facts or checkpoint.get("workflow_id") != ledger.get("workflow_id", "")
            or checkpoint.get("state_token") != ledger.get("state_token", "")):
        checkpoint = {"checkpoint_id": os.urandom(16).hex(), "workflow_id": ledger.get("workflow_id", ""),
                      "state_token": ledger.get("state_token", ""), "facts": facts,
                      "status": "requested", "corrections": 0}
    if checkpoint_acknowledged(message, checkpoint):
        checkpoint.update(status="confirmed", confirmed_at=time.time())
        ledger["stop_checkpoint"] = checkpoint
        write_ledger(session_id, ledger)
        return {}
    if checkpoint.get("corrections", 0) >= MAX_CHECKPOINT_CORRECTIONS:
        checkpoint["status"] = "unconfirmed"
        ledger["stop_checkpoint"] = checkpoint
        write_ledger(session_id, ledger)
        return {"systemMessage": "Mino checkpoint receipt remains UNCONFIRMED after bounded corrections. "
                "Work is unfinished; no delivery/PASS was recorded. Retain workflow_id=" + ledger.get("workflow_id", "")
                + " for explicit human resume. This is a client guard handoff failure, not test completion. "
                "Unknown execution/writeback is not verified/confirmed. Retained non-final checkpoint="
                + json.dumps({k: checkpoint[k] for k in (
                    "checkpoint_id", "workflow_id", "state_token", "facts", "status")}, ensure_ascii=False)}
    checkpoint["corrections"] += 1
    ledger["stop_checkpoint"] = checkpoint
    write_ledger(session_id, ledger)
    ack = {k: checkpoint[k] for k in ("checkpoint_id", "workflow_id", "state_token", "facts")}
    ack.update(final=False, summary={"actual_execution": "", "actual_writeback": "",
        "remaining": "", "unblock_condition": ""})
    return {"decision": "block", "reason": note + " Do not promise future execution or claim completion. "
            "Do not perform more business actions or replay unknown writes. Give a factual non-final checkpoint "
            "in the user's language, then include this JSON receipt with the exact identity/facts and replace "
            "the empty summary fields with observed execution/writeback, remaining scope and unblock facts "
            "(unknown is not verified). This receipt acknowledges "
            "handoff only, not business evidence or PASS: " + json.dumps({"mino_checkpoint": ack}, ensure_ascii=False)}


def stop_allowed(ledger: dict) -> tuple[bool, str]:
    """Return (allow_stop, note)."""
    if ledger.get("awaiting_classification") or not marker_active(ledger.get("session_id", "")):
        return True, ""
    if ledger.get("rate_limit", {}).get("blocked"):
        return True, "Mino sustained MCP cooldown; deliver a non-final blocked receipt with retry_after and original IDs. Do not replay writes."
    marker = read_json(marker_path(ledger.get("session_id", "")))
    if ledger.get('startup_pending'):
        if ledger.get('unknown_writes') or ledger.get('unresolved_writes') or ledger.get('external_blocked'):
            return True, 'Mino startup has unresolved execution/write state; retain original IDs and deliver a non-final checkpoint, never replay.'
        if ledger.get('startup_blocker'):
            return True, 'Mino startup is explicitly blocked; retain task identity and deliver a non-final checkpoint.'
        if int(ledger.get('stagnant_continuations') or 0) >= MAX_STAGNANT_CONTINUATIONS:
            return True, 'Mino startup made no progress after bounded correction; record concrete missing stage and unblock condition.'
        return False, ''
    if not marker.get("workflow_id") or marker["workflow_id"] != ledger.get("workflow_id"):
        return True, ""
    if ledger.get("checkpoint_pending"):
        if int(ledger.get("stagnant_continuations") or 0) >= MAX_STAGNANT_CONTINUATIONS:
            return True, "Mino fresh checkpoint unavailable after bounded recovery; deliver a non-final checkpoint with the concrete capability failure and unblock condition."
        return False, ""
    if ledger.get("terminal"):
        return True, ""
    if (ledger.get("paused") or ledger.get("blocked")
            or ledger.get("unresolved_writes") or ledger.get("external_blocked") or ledger.get("unknown_writes")):
        return True, "Mino execution paused or externally blocked; preserve original recovery IDs and deliver a factual non-final checkpoint."
    queued_task = ledger.get("resource_wait", {}).get("task_id")
    current_task = ledger.get("waiting_task_id") or ledger.get("execution_task_id")
    if queued_task and (queued_task == current_task or not current_task):
        if ledger["resource_wait"].get("recovery_required"):
            return True, ("Nexus kept the original task " + queued_task
                          + " isolated pending its original Scout record store. Report this non-final blocker; "
                          "do not keep polling, release capacity from a mismatched store, or submit again.")
        return True, ("Nexus durably queued the original task " + queued_task
                      + "; report the waiting receipt without more polling or redispatch. "
                      "Nexus resumes it when resources become available; this is not a completed test.")
    if ledger.get("query_delivery_confirmed"):
        return True, "Mino selected query report sealed; deliver its visible non-final checkpoint without closing or expanding the original workflow."
    if not ledger.get("required") and not ledger.get("report_pending"):
        return True, "Mino workflow has no actionable continuation but is not delivered; provide a factual non-final capability checkpoint."
    if waiting_stalled(ledger, time.time()):
        return True, "Mino original execution has not advanced for 5 minutes; deliver a non-final waiting checkpoint without redispatch."
    if int(ledger.get("stagnant_continuations") or 0) >= MAX_STAGNANT_CONTINUATIONS:
        if ledger.get("waiting_for_task"):
            return True, "Mino original execution is still pending; deliver a non-final waiting checkpoint without redispatch."
        return True, "Mino workflow made no progress across repeated continuations; stop to avoid a loop and deliver a non-final checkpoint with checked evidence and unblock condition."
    if ledger.get("recovery_action") and int(ledger.get("recovery_no_progress_reads") or 0) >= 2:
        return True, "Mino recovery preview reread without new evidence; deliver a non-final checkpoint with inspected paths, concrete gap and unblock condition."
    return False, ""


@session_locked
def record_continuation(session_id: str) -> dict:
    ledger = read_ledger(session_id)
    ledger["continuations"] = int(ledger.get("continuations") or 0) + 1
    ledger["stagnant_continuations"] = int(ledger.get("stagnant_continuations") or 0) + 1
    ledger["last_continuation_at"] = time.time()
    write_ledger(session_id, ledger)
    return ledger

def discovery_identity(payload: dict) -> str:
    """Normalize stable discovery purposes independently of request formatting."""
    payload = effective_tool(payload)
    name, args = payload.get('tool_name'), payload.get('tool_input')
    if not isinstance(args, dict):
        return ''
    def clean(value):
        return ' '.join(str(value or '').split())
    if name == 'mcp__mino__agent_guide':
        return 'guide:' + json.dumps([clean(args.get('detail') or 'brief'), clean(args.get('section')), clean(args.get('topic'))])
    if name == 'mcp__mino__tool_search':
        return 'schema:' + json.dumps([clean(args.get('name')), clean(args.get('query')), clean(args.get('group'))])
    if name in {'exec', 'exec_command', 'shell_command', 'shell', 'bash', 'functions.exec_command', 'functions_exec_command'}:
        import shlex
        try:
            tokens = shlex.split(str(args.get('cmd', args.get('command', ''))))
        except ValueError:
            return ''
        for index, token in enumerate(tokens[:-1]):
            if re.fullmatch(r'python(?:3(?:\.\d+)?)?', Path(token).name) and Path(tokens[index + 1]).name == 'check_updates.py':
                if '--refresh' not in tokens:
                    return 'startup:preflight'
    return ''


def session_checks_path(session_id: str, base: Path | None = None) -> Path:
    key = session_key(session_id)
    if key is None:
        raise ValueError('Invalid session_id')
    return (base or hooks_dir()) / 'mino-test-runs' / f'{key}.checks.json'


def installation_fingerprint(base: Path | None = None) -> str:
    import shutil
    configured = os.environ.get('MINO_SKILL_ROOTS', '').strip()
    if configured:
        roots = [Path(item).expanduser() for item in configured.split(os.pathsep) if item.strip()]
    else:
        roots = [Path(os.environ.get('CODEX_HOME') or '~/.codex').expanduser() / 'skills',
                 Path('~/.cursor/skills').expanduser(), Path('~/.claude/skills').expanduser()]
        roots = [root for root in roots if root.exists()]
    versions = []
    for root in roots:
        try:
            version = (root / 'VERSION').read_text().strip().lstrip('vV')
        except OSError:
            version = ''
        versions.append((str(root), version))
    paths = [(base or hooks_dir()).resolve() / name for name in (
        'mino_continuation.py', 'mino_pre_tool_use.py', 'mino_post_tool_use.py',
        'mino_user_prompt_submit.py', 'mino_stop_continue.py')]
    exe = shutil.which('mino-scout')
    if exe:
        paths.append(Path(exe))
    stamps = []
    for path in paths:
        try:
            stat = path.stat()
            stamps.append((str(path), stat.st_size, stat.st_mtime_ns))
        except OSError:
            stamps.append((str(path), None, None))
    return hashlib.sha256(json.dumps([versions, stamps, os.environ.get('MINO_SKILL_LATEST_VERSION', '')], sort_keys=True).encode()).hexdigest()


def completed_discovery(payload: dict) -> bool:
    identity = discovery_identity(payload)
    if not identity or session_key(payload.get('session_id')) is None:
        return False
    checks = read_json(session_checks_path(payload['session_id']))
    receipt = checks.get('completed', {}).get(identity)
    return (checks.get('session_id') == payload['session_id'] and isinstance(receipt, dict)
            and receipt.get('fingerprint') == installation_fingerprint())


def discovery_failed(value: Any, depth: int = 0) -> bool:
    if depth > 8:
        return True
    if isinstance(value, str):
        try:
            return discovery_failed(json.loads(value), depth + 1)
        except (ValueError, RecursionError):
            return False
    if not isinstance(value, dict):
        return False
    if failed_envelope(value) or value.get('exit_code') not in (None, 0) or value.get('returncode') not in (None, 0):
        return True
    if any(discovery_failed(value.get(key), depth + 1) for key in ('data', 'result', 'output', 'stdout')):
        return True
    return any(discovery_failed(item.get('text'), depth + 1)
               for item in value.get('content', []) if isinstance(item, dict) and item.get('type') == 'text') if isinstance(value.get('content'), list) else False


def discovery_response(value: Any, depth: int = 0) -> dict | None:
    """Accept explicit success envelopes, never an error's nested echoed data."""
    if depth > 8:
        return None
    if isinstance(value, str):
        try:
            return discovery_response(json.loads(value), depth + 1)
        except (ValueError, RecursionError):
            return None
    if not isinstance(value, dict) or discovery_failed(value):
        return None
    if value.get('check_complete') is True and value.get('schema') == 4:
        return value
    if value.get('ok') is True or value.get('isError') is False:
        return value
    if value.get('exit_code') not in (None, 0) or value.get('returncode') not in (None, 0):
        return None
    for key in ('data', 'output', 'stdout', 'result'):
        found = discovery_response(value.get(key), depth + 1)
        if found is not None:
            return found
    for item in value.get('content', []) if isinstance(value.get('content'), list) else []:
        if isinstance(item, dict) and item.get('type') == 'text':
            found = discovery_response(item.get('text'), depth + 1)
            if found is not None:
                return found
    return None


def schema_changed(value: Any, depth: int = 0) -> bool:
    if depth > 8:
        return False
    if isinstance(value, str):
        try:
            return schema_changed(json.loads(value), depth + 1)
        except ValueError:
            return value.strip() == 'tool_schema_changed'
    if not isinstance(value, dict):
        return False
    if any(value.get(key) == 'tool_schema_changed' for key in ('code', 'reason_code', 'error', 'message')):
        return True
    if any(schema_changed(value.get(key), depth + 1) for key in ('data', 'result', 'error')):
        return True
    return any(schema_changed(item.get('text'), depth + 1) for item in value.get('content', [])
               if isinstance(item, dict)) if isinstance(value.get('content'), list) else False


def record_discovery(payload: dict) -> None:
    identity = discovery_identity(payload)
    session_id = payload.get('session_id')
    if session_key(session_id) is None:
        return
    response = payload.get('tool_response')
    if discovery_failed(response) and schema_changed(response):
        path = session_checks_path(session_id)
        checks = read_json(path)
        if checks.get('session_id') == session_id:
            name = str(effective_tool(payload).get('tool_name') or '').removeprefix('mcp__mino__')
            stale = {row['identity'] for tool, row in cached_schemas(checks.get('completed', {}),
                list(checks.get('completed', {}))).items() if tool == name}
            checks['completed'] = {key: receipt for key, receipt in checks.get('completed', {}).items() if key not in stale}
            atomic_write(path, checks)
    if not identity:
        return
    result = discovery_response(payload.get('tool_response'))
    if result is None or (identity == 'startup:preflight' and result.get('check_complete') is not True):
        return
    path = session_checks_path(session_id)
    checks = read_json(path)
    if checks.get('session_id') != session_id:
        checks = {'session_id': session_id, 'completed': {}}
    completed = checks.setdefault('completed', {})
    if len(completed) >= 256 and identity not in completed:
        return
    encoded = json.dumps(result, ensure_ascii=False)
    if len(encoded.encode('utf-8')) > 65536:
        return
    completed[identity] = {'checked_at': time.time(), 'result': result, 'fingerprint': installation_fingerprint()}
    if len(json.dumps(checks, ensure_ascii=False).encode('utf-8')) <= 1048576:
        atomic_write(path, checks)
