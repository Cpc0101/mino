#!/usr/bin/env python3
"""Shared state for Mino Codex hooks: session marker, workflow ledger, output parsing.

Installed next to the event hooks under ``$CODEX_HOME/hooks``. Hooks are soft
client-side continuation: they keep an already-started Mino test workflow
alive after a mid-run chat message. They never claim that Nexus runs an agent
on its own.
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
MAX_ENVELOPE_CHARS = 20000

_TERMINAL_DELIVERY = {"delivered", "delivered_with_findings", "delivered_with_gaps"}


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
    checkpoint = [view["workflow_id"], query.get("case_order", "locked"),
                  action.get("action"), unit, reason, action.get("task_id"), action.get("revision")]
    token = hashlib.sha256(json.dumps(checkpoint, ensure_ascii=False).encode()).hexdigest()
    args = {k: v[:128] for k, v in query.items()
            if k in {"case_order", "environment", "app_id", "surface", "expected_sheet_id",
                     "expected_spreadsheet_token"} and isinstance(v, str)}
    update_from_response(session_id, {"workflow_id": view["workflow_id"], "state_token": token,
        "required": pending, "blocked": action.get("action") == "blocked", "paused": False, "terminal": False,
        "next_action": f"{action.get('action', '')}: {unit}", "next_units": [unit] if unit else [],
        "reason": reason, "execution_query": args, "execution_checkpoint": True})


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
    ledger.update(envelope)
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
    else:
        activate(session_id, envelope["workflow_id"])
    return ledger


def execution_context(ledger: dict) -> str:
    workflow_id = ledger.get("workflow_id", "")
    query = ledger.get("execution_query", {})
    detail = json.dumps({**query, "section": "execution", "workflow_id": workflow_id}, ensure_ascii=False)
    return (
        "【Mino 仅执行续接】用 agent_workflow_get(" + detail + ") 读取固定的首条与唯一下一动作。"
        "用户已给表序时沿用 case_order；只有拿到派单绑定才执行。"
        "不要重新预检、读需求、扫描仓库或回到编写阶段；缺口直接报告。"
    )


def steer_context(ledger: dict) -> str:
    if read_json(marker_path(ledger.get("session_id", ""))).get("profile") == "execute-only":
        return execution_context(ledger)
    goal = ledger.get("original_goal") or "（未记录）"
    action = ledger.get("next_action") or "调用 agent_workflow_get 读取 recovery.next_actions"
    units = ", ".join(ledger.get("next_units") or []) or "按 workflow 状态继续"
    reason = f"；阻塞原因：{ledger['reason']}" if ledger.get("reason") else ""
    return (
        "【Mino 长任务保持】本会话仍有未完成的 Mino 测试任务，workflow_id="
        f"{ledger.get('workflow_id', '')}。原始目标：{goal}。当前阶段：{ledger.get('current_phase', '') or '进行中'}。"
        f"下一步：{action}。待处理单元：{units}{reason}。\n"
        "你刚收到的用户消息是对同一任务的补充或引导，不是取消、不是新任务，也不能只回答这句话就结束。"
        "先回答/吸收这条消息，然后立即继续原 workflow：调用 agent_workflow_get 读取最新状态和 recovery.next_actions，"
        "按 next_actions 继续执行（全量分项、遍历任务、修复、验证、报告）。"
        "禁止新建替代 workflow，禁止把当前消息当作完成信号，禁止在任务未完成且未被用户明确取消时停止。"
        "只有用户明确 cancel/pause，或 workflow 已完成交付、或真实阻塞已用 agent_workflow_finish 记录时才结束。"
    )[:1800]


def stop_reason(ledger: dict) -> str:
    if read_json(marker_path(ledger.get("session_id", ""))).get("profile") == "execute-only":
        return execution_context(ledger)
    goal = ledger.get("original_goal") or "（未记录）"
    action = ledger.get("next_action") or "调用 agent_workflow_get 读取 recovery.next_actions"
    units = ", ".join(ledger.get("next_units") or []) or "按 workflow 状态继续"
    return (
        "继续执行原 Mino 测试任务，不要结束本轮。\n"
        f"workflow_id={ledger.get('workflow_id', '')}；原始目标={goal}；当前阶段={ledger.get('current_phase', '') or '进行中'}；"
        f"下一步={action}；待处理单元={units}。\n"
        "刚结束的这一轮只是回答了对话中的一句话，原测试任务仍未完成。立即调用 agent_workflow_get 读取最新状态与 "
        "recovery.next_actions，并按优先级继续执行遍历任务和全量用例；不要把一次脚本通过当作全量通过，"
        "不要新建替代 workflow，不要向用户重复索要确认。"
        "只有原 workflow 已交付、用户明确 cancel/pause、或真实阻塞已记录到 workflow 时才允许停止。"
    )[:1800]


def stop_allowed(ledger: dict) -> tuple[bool, str]:
    """Return (allow_stop, note)."""
    if not ledger.get("required"):
        return True, ""
    if ledger.get("terminal") or ledger.get("paused") or ledger.get("blocked"):
        return True, ""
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
