"""File-backed hook state. All callers supply the installation directory."""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import threading
import time
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
from typing import Any

STATE_PRUNE_INTERVAL_SECONDS = 86400
STATE_CACHE_RETENTION_SECONDS = 30 * 86400
STATE_LEDGER_RETENTION_SECONDS = 90 * 86400
STATE_PRUNE_MAX_FILES = 256
STATE_KEY_FILE = re.compile(r"^([a-f0-9]{64})(?:\.checks)?\.json$")
TURN_DIR_NAME = "mino-turn-timing"

_LOCKS: dict[str, threading.RLock] = {}
_LOCKS_GUARD = threading.Lock()
_HELD_LOCKS = threading.local()
STATE_LOCK_TIMEOUT_SECONDS = 2.0


class StateLockTimeout(TimeoutError):
    pass


def session_key(value: Any) -> str | None:
    if not isinstance(value, str) or not value.strip() or len(value) > 512:
        return None
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def ledger_file(session_id: str, base: Path) -> Path | None:
    key = session_key(session_id)
    return base / "mino-test-runs" / f"{key}.json" if key else None


def archive_path(path: Path, workflow_id: str, task_id: str = "") -> Path:
    """Keep the existing workflow archive layout; unbound boards use a separate namespace."""
    identity = workflow_id or task_id
    if not identity:
        raise ValueError("An archive requires a workflow or board identity")
    scope = "workflows" if workflow_id else "tasks"
    digest = hashlib.sha256(identity.encode()).hexdigest()
    return path.parent / f"{path.stem}.{scope}" / f"{digest}.json"


def archived_ledger(path: Path, session_id: str, workflow_id: str, task_id: str) -> dict:
    saved = read_json(archive_path(path, workflow_id, task_id))
    if (saved.get("session_id") != session_id or saved.get("workflow_id", "") != workflow_id
            or (task_id and saved.get("agent_task_id") != task_id)):
        return {}
    return saved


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


@contextmanager
def session_transaction(session_id: str, base: Path, *, timeout: float | None = STATE_LOCK_TIMEOUT_SECONDS):
    """Serialize marker, ledger and discovery read-modify-write across processes."""
    key = session_key(session_id)
    if key is None:
        raise ValueError("Invalid session_id")
    with key_transaction(key, base, timeout=timeout):
        yield


@contextmanager
def key_transaction(key: str, base: Path, *, blocking=True, timeout: float | None = STATE_LOCK_TIMEOUT_SECONDS):
    if not re.fullmatch(r"[a-f0-9]{64}", key):
        raise ValueError("Invalid state key")
    path = base / "mino-test-runs" / f"{key}.lock"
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


def prune_hook_state(base: Path, *, now: float | None = None,
                     force: bool = False, max_files: int = STATE_PRUNE_MAX_FILES) -> int:
    """Prune only expired managed caches and old, fully delivered ledgers."""
    root = base.resolve()
    now = time.time() if now is None else float(now)
    runs = root / "mino-test-runs"
    runs.mkdir(parents=True, exist_ok=True)
    gc_key = hashlib.sha256(b"mino-hook-state-maintenance").hexdigest()
    removed = 0
    with key_transaction(gc_key, root, blocking=False) as acquired:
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
                with key_transaction(key, root, blocking=False) as acquired:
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


HOOK_ERROR_LOG_MAX_BYTES = 65536


def log_hook_error(hook_name: str, exc: BaseException, *, stage: str = "", base: Path) -> None:
    """Append a bounded, redacted single-line diagnostic entry without failing the hook."""
    try:
        directory = base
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



@contextmanager
def batch_ledger(session_id: str, base: Path):
    """Flush a session's pending observations once, even on an observer exception."""
    with session_transaction(session_id, base):
        path = ledger_file(session_id, base)
        if not hasattr(_HELD_LOCKS, "batches"):
            _HELD_LOCKS.batches = {}
        batches = _HELD_LOCKS.batches
        if path in batches:
            yield
            return
        batches[path] = None
        try:
            yield
        finally:
            pending = batches.pop(path)
            if pending is not None:
                atomic_write(path, pending)


def read_ledger(path: Path | None) -> dict:
    pending = getattr(_HELD_LOCKS, "batches", {}).get(path)
    return deepcopy(pending) if pending is not None else read_json(path)


def write_ledger(path: Path | None, ledger: dict) -> None:
    if path is None:
        return
    batches = getattr(_HELD_LOCKS, "batches", {})
    if path in batches:
        batches[path] = deepcopy(ledger)
    else:
        atomic_write(path, ledger)
