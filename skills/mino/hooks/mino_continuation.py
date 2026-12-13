#!/usr/bin/env python3
"""Session binding and orchestration for Mino client hooks.

Installed next to the event hooks under ``$CODEX_HOME/hooks``. Hooks are soft
client-side continuation: they keep an already-started Mino test workflow
within an explicitly classified testing turn. A new user message detaches
that turn before reclassification. They never claim Nexus runs an agent itself.
"""
from __future__ import annotations

import hashlib
import inspect
import json
import os
import re
import time
from functools import wraps
from pathlib import Path
from typing import Any

import mino_binding as binding
import mino_stop as stop_policy
import mino_storage as storage
import mino_workflow as workflow
import mino_turns as turns
from mino_turns import LOCAL_SHELL_NAMES, setup_action
from mino_binding import AUTO_BIND_WRITE_TOOLS, DESIGN_DELIVERY_ACTIVITIES, MARKER_TTL_SECONDS
from mino_workflow import RECOVERY_ACTIONS, external_block, normalize_envelope, recoverable_action
from mino_context import (
    NON_EXECUTION_ACTIVITIES, NO_PROGRESS_SECONDS, cached_schemas, compact_view, next_tool_hint,
    recovery_prompt, turn_metrics, waiting_stalled, watchdog_note,
)
from mino_limits import rate_buckets, rate_limit_response, rate_scope, update_limits
from mino_storage import (
    STATE_LOCK_TIMEOUT_SECONDS, STATE_PRUNE_MAX_FILES, TURN_DIR_NAME, StateLockTimeout,
    atomic_write, read_json, session_key,
)
from mino_stop import checkpoint_acknowledged, checkpoint_facts, execution_context, recovery_context
from mino_dispatch import (
    DISPATCH_TOOLS, agent_recovery_actions, agent_unknown_write_note, capacity_exhausted,
    dispatch_identities, formal_selection, observe, observe_resource_wait, reserve, selections_disjoint,
    valid_dispatch_id,
)
from mino_receipts import (
    _parse, discovery_failed, discovery_response, dispatch_rejection, error_rows, execution_receipt,
    failed_envelope, find_continuation, find_execution_view, find_report_receipt, find_startup_receipt,
    find_task_view, response_objects, schema_changed, successful_agent_task,
)

# Dependency order is shared by the installer and the discovery cache fingerprint.
RUNTIME_FILES = (
    "mino_receipts.py", "mino_dispatch.py", "mino_storage.py", "mino_limits.py",
    "mino_context.py", "mino_binding.py", "mino_workflow.py", "mino_stop.py",
    "mino_turns.py", "mino_continuation.py", "mino_events.py",
)


def hooks_dir() -> Path:
    return Path(__file__).resolve().parent


def marker_path(session_id: str) -> Path | None:
    key = session_key(session_id)
    return hooks_dir() / "mino-test-sessions" / f"{key}.json" if key else None


def ledger_file(session_id: str, base: Path | None = None) -> Path | None:
    return storage.ledger_file(session_id, base or hooks_dir())


def turn_state_file(session_id: str, base: Path | None = None) -> Path | None:
    return turns.path_for(session_id, base or hooks_dir())


def read_turn_state(session_id: str, base: Path | None = None) -> dict:
    return read_json(turn_state_file(session_id, base))


def ledger_path(session_id: str) -> Path | None:
    return ledger_file(session_id)


def read_ledger(session_id: str) -> dict:
    return storage.read_ledger(ledger_path(session_id))


def write_ledger(session_id: str, ledger: dict) -> None:
    storage.write_ledger(ledger_path(session_id), ledger)


def batch_ledger(session_id: str):
    return storage.batch_ledger(session_id, hooks_dir())


def session_transaction(session_id: str, base: Path | None = None, *, timeout: float | None = STATE_LOCK_TIMEOUT_SECONDS):
    return storage.session_transaction(session_id, base or hooks_dir(), timeout=timeout)


def prune_hook_state(base: Path | None = None, *, now: float | None = None,
                     force: bool = False, max_files: int = STATE_PRUNE_MAX_FILES) -> int:
    return storage.prune_hook_state(base or hooks_dir(), now=now, force=force, max_files=max_files)


def log_hook_error(hook_name: str, exc: BaseException, *, stage: str = "", base: Path | None = None) -> None:
    storage.log_hook_error(hook_name, exc, stage=stage, base=base or hooks_dir())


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


@session_locked
def begin_turn(session_id: str, payload: dict, base: Path | None = None) -> dict:
    return turns.begin(session_id, payload, base or hooks_dir(), time.time())


@session_locked
def record_turn_tool(session_id: str, payload: dict, base: Path | None = None) -> dict:
    root = base or hooks_dir()
    now = time.time()
    marker = read_json(root / "mino-test-sessions" / (session_key(session_id) + ".json"))
    ledger = storage.read_ledger(ledger_file(session_id, root))
    return turns.record_tool(session_id, effective_tool(payload), root, now,
                             active=binding.active(session_id, marker, ledger, now))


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


def shared_cooldown_path(scope):
    # All Mino calls in this client installation route to the configured Nexus.
    # Persist only a transport deadline, never account/board/task identities.
    return hooks_dir() / "mino-mcp-cooldowns" / (scope + ".json")


def publish_cooldown(scope, rate):
    path = shared_cooldown_path(scope)
    key = hashlib.sha256(("mino-nexus-pool:" + scope).encode()).hexdigest()
    with storage.key_transaction(key, hooks_dir()):
        if read_json(path).get("retry_at", 0) < rate["retry_at"]:
            atomic_write(path, {k: rate[k] for k in ("scope", "retry_at", "retry_after", "reason_code")})


def transport_cooldowns(tool):
    if not tool.startswith("mcp__mino__"):
        return []
    now = time.time()
    rates = [read_json(shared_cooldown_path(scope)) for scope in ("auth", rate_scope(tool))]
    return [r for r in rates if type(r.get("retry_at")) in (int, float) and now < r["retry_at"] <= now + 3600]


def record_rate_limit(session_id: str, payload: dict) -> dict | None:
    tool = str(payload.get("tool_name", ""))
    if not marker_active(session_id) or not tool.startswith("mcp__mino__"):
        return
    args = payload.get("tool_input", {})
    owner = read_json(marker_path(session_id)).get("agent_task_id")
    if isinstance(args, dict) and owner and args.get("agent_task_id") not in (None, "", owner):
        return
    ledger = read_ledger(session_id)
    changed, rate, shared = update_limits(ledger, tool, payload.get("tool_response"), time.time())
    if shared:
        publish_cooldown(rate["scope"], rate)
    if changed:
        write_ledger(session_id, ledger)
    return rate


def compact_agent_context(session_id: str, base: Path | None = None) -> dict:
    """Return only the explicitly bound local checkpoint and cache references."""
    path = ledger_file(session_id, base)
    if path is None:
        raise ValueError("Invalid session ID")
    ledger = storage.read_ledger(path)
    marker = read_json((base or hooks_dir()) / "mino-test-sessions" / path.name)
    now = time.time()
    active = (marker.get("session_id") == session_id and type(marker.get("expires_at")) in (int, float)
              and now < marker["expires_at"] <= now + MARKER_TTL_SECONDS
              and not ledger.get("awaiting_classification"))
    if not active:
        return {"active": False, "session_id": session_id}
    if marker.get("workflow_id", "") != ledger.get("workflow_id", ""):
        return {"active": False, "session_id": session_id, "reason": "binding_mismatch"}
    cache = session_checks_path(session_id, base)
    return compact_view(session_id, marker=marker, ledger=ledger, checks=read_json(cache),
                        fingerprint=installation_fingerprint(base), cache_reference=str(cache),
                        turn=read_turn_state(session_id, base), now=now)


@session_locked
def capture_compact_capsule(session_id: str, payload: dict, base: Path | None = None,
                            completed: bool = False) -> dict:
    """Persist the exact compact-time snapshot before Codex drops context."""
    path = ledger_file(session_id, base)
    if path is None or not path.exists():
        return {}
    ledger = storage.read_ledger(path)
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
    storage.write_ledger(path, ledger)
    return capsule


def compaction_recovery_context(session_id: str, base: Path | None = None) -> str:
    """Bounded post-compaction model instruction; never a business verdict."""
    return recovery_prompt(session_id, compact_agent_context(session_id, base))


@session_locked
def record_dispatch_intent(session_id: str, payload: dict) -> None:
    """Persist before sending: transport failures can omit PostToolUse entirely."""
    if not marker_active(session_id):
        return
    payload = effective_tool(payload)
    name = payload.get("tool_name")
    args = payload.get("tool_input")
    if name not in DISPATCH_TOOLS or not isinstance(args, dict) or not valid_dispatch_id(args.get("client_request_id")):
        return
    ledger = read_ledger(session_id)
    marker = read_json(marker_path(session_id))
    reserve(ledger, name, dispatch_identities(args), marker.get("workflow_id"), time.time(), before_send=True)
    write_ledger(session_id, ledger)


@session_locked
def record_agent_observation(session_id: str, payload: dict) -> dict | None:
    if not marker_active(session_id) or not str(payload.get("tool_name") or "").startswith("mcp__mino__"):
        return None
    ledger = read_ledger(session_id)
    receipt = observe(ledger, read_json(marker_path(session_id)), payload, time.time())
    write_ledger(session_id, ledger)
    return receipt


def observe_business_progress(ledger: dict, progress: dict) -> None:
    workflow.observe_business_progress(ledger, progress, time.time())


def agent_watchdog_note(ledger: dict) -> str:
    return watchdog_note(ledger, time.time())


def _active_marker(session_id: str, ledger: dict, now: float) -> dict:
    marker = read_json(marker_path(session_id))
    return marker if binding.active(session_id, marker, ledger, now) else {}


def marker_active(session_id: str) -> bool:
    return bool(_active_marker(session_id, read_ledger(session_id), time.time()))


@session_locked
def record_task_view(session_id: str, view: dict, *, waited: bool = False) -> None:
    ledger = read_ledger(session_id)
    now = time.time()
    if _active_marker(session_id, ledger, now) and workflow.apply_task_view(ledger, view, now, waited=waited):
        write_ledger(session_id, ledger)


@session_locked
def activate(session_id: str, workflow_id: str = "") -> None:
    path = marker_path(session_id)
    if path is not None:
        now = time.time()
        previous = _active_marker(session_id, read_ledger(session_id), now)
        atomic_write(path, binding.renewed_marker(session_id, previous, workflow_id, now))


@session_locked
def deactivate(session_id: str) -> None:
    path = marker_path(session_id)
    if path is not None:
        try:
            path.unlink()
        except OSError:
            pass


def _commit_binding(session_id: str, previous: dict, change: binding.BindingChange | None) -> bool:
    if change is None:
        return False
    if change.marker is not None and change.marker != previous:
        atomic_write(marker_path(session_id), change.marker)
    write_ledger(session_id, change.ledger)
    if change.marker is None:
        deactivate(session_id)
    return True


@session_locked
def auto_bind_from_write_tool(session_id: str, payload: dict) -> bool:
    if str(payload.get("tool_name") or "") not in AUTO_BIND_WRITE_TOOLS:
        return False
    marker = read_json(marker_path(session_id))
    ledger = read_ledger(session_id)
    target = binding.auto_target(session_id, marker, ledger, payload, time.time())
    if not target:
        return False
    previous = ledger.get("workflow_id") or ""
    owner = ledger.get("agent_task_id") or ""
    workflow_id = target.get("workflow_id", "")
    task_id = target.get("agent_task_id", "")
    # Preserve unresolved writes before switching; a task-only binding must not
    # inherit the last workflow's delivery or execution state.
    if (previous and previous != workflow_id) or (owner and task_id and owner != task_id):
        path = ledger_path(session_id)
        atomic_write(storage.archive_path(path, previous, owner), ledger)
        ledger = storage.archived_ledger(path, session_id, workflow_id, task_id)
    elif workflow_id and not previous:
        saved = storage.archived_ledger(ledger_path(session_id), session_id, workflow_id, task_id)
        if saved:
            ledger = saved
    return _commit_binding(session_id, marker, binding.bind_target(target, ledger))


@session_locked
def record_startup_response(session_id: str, payload: dict) -> None:
    ledger = read_ledger(session_id)
    if not ledger.get("startup_pending"):
        return
    marker = _active_marker(session_id, ledger, time.time())
    if marker:
        _commit_binding(session_id, marker, binding.observe_startup(marker, ledger, payload))


@session_locked
def sync_reconfigured_profile(session_id: str, query: dict, response: Any) -> bool:
    ledger = read_ledger(session_id)
    marker = _active_marker(session_id, ledger, time.time())
    if not marker:
        return False
    return _commit_binding(session_id, marker, binding.reconfigure(marker, ledger, query, response))


def _commit_workflow(session_id: str, marker: dict, ledger: dict, envelope: dict, now: float) -> None:
    workflow.apply_envelope(ledger, session_id, envelope, now)
    write_ledger(session_id, ledger)
    if envelope["terminal"]:
        deactivate(session_id)
    else:
        atomic_write(marker_path(session_id), binding.renewed_marker(session_id, marker, envelope["workflow_id"], now))


@session_locked
def record_execution_view(session_id: str, query: dict, view: dict) -> None:
    ledger = read_ledger(session_id)
    now = time.time()
    marker = _active_marker(session_id, ledger, now)
    if not marker.get("workflow_id") or marker["workflow_id"] != view["workflow_id"]:
        return
    envelope = workflow.execution_envelope(ledger, query, view)
    _commit_workflow(session_id, marker, ledger, envelope, now)


@session_locked
def update_from_response(session_id: str, envelope: dict) -> dict:
    """Apply a generic continuation only to its active workflow."""
    ledger = read_ledger(session_id)
    now = time.time()
    marker = _active_marker(session_id, ledger, now)
    if not marker and ledger and ledger.get("workflow_id") == envelope["workflow_id"]:
        ledger["awaiting_classification"] = True
        write_ledger(session_id, ledger)
    if not marker.get("workflow_id") or marker["workflow_id"] != envelope["workflow_id"]:
        return ledger
    accepted = workflow.continuation_envelope(ledger, marker["profile"], envelope)
    if accepted is not None:
        _commit_workflow(session_id, marker, ledger, accepted, now)
    return ledger


def steer_context(ledger: dict) -> str:
    marker = read_json(marker_path(ledger.get("session_id", "")))
    return stop_policy.steer_context(ledger, marker.get("profile", ""))


def stop_reason(ledger: dict) -> str:
    marker = read_json(marker_path(ledger.get("session_id", "")))
    return stop_policy.stop_reason(ledger, marker.get("profile", ""))


@session_locked
def record_report_receipt(session_id: str, query: dict, response: Any) -> None:
    receipt = find_report_receipt(response)
    if receipt is None:
        return
    ledger = read_ledger(session_id)
    marker = _active_marker(session_id, ledger, time.time())
    if workflow.apply_report(ledger, marker.get("workflow_id", ""), query, receipt):
        write_ledger(session_id, ledger)


@session_locked
def checkpoint_stop(session_id: str, ledger: dict, note: str, message: Any) -> dict:
    reply = stop_policy.checkpoint_reply(ledger, note, message, time.time())
    write_ledger(session_id, ledger)
    return reply


def stop_allowed(ledger: dict) -> tuple[bool, str]:
    session_id = ledger.get("session_id", "")
    if ledger.get("awaiting_classification") or not marker_active(session_id):
        return True, ""
    return stop_policy.stop_decision(ledger, read_json(marker_path(session_id)), time.time())


@session_locked
def record_continuation(session_id: str) -> dict:
    ledger = read_ledger(session_id)
    workflow.count_continuation(ledger, time.time())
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
        *RUNTIME_FILES, 'mino_pre_tool_use.py', 'mino_post_tool_use.py',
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
