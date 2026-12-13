"""Decode transport envelopes without consulting session state or task storage."""
from __future__ import annotations

import json
import re
from typing import Any

_HTTP_ERROR = re.compile(r"(?:^|\b|\()HTTP(?:/\d(?:\.\d)?)?\s+([45]\d\d)\b|last status:\s*([45]\d\d)\b", re.I)
_MCP_RPC_ERROR = re.compile(r"\bMCP error\s+(-3200[12])\b", re.I)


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


_RESULT_FIELDS = ("result", "data", "structuredContent", "content", "text")
_STARTUP_FIELDS = ("data", "result", "structuredContent", "content", "text")


def _successful_results(value: Any, success: bool, depth: int, *, accept_http: bool,
                        fields: tuple[str, ...] = _RESULT_FIELDS):
    """Carry success only down this result branch; never into a sibling or an error."""
    if depth > 8:
        return
    if isinstance(value, str):
        parsed = _parse(value)
        if isinstance(parsed, str):
            return
        items = (parsed,)
    elif isinstance(value, dict):
        if failed_envelope(value):
            return
        success = (success or value.get("ok") is True or value.get("isError") is False
                   or (accept_http and value.get("code") == 200))
        if success:
            yield value
        items = (value[key] for key in fields if key in value)
    elif isinstance(value, list):
        items = value[:64]
    else:
        return
    for item in items:
        yield from _successful_results(item, success, depth + 1, accept_http=accept_http, fields=fields)


def successful_agent_task(value: Any, success: bool = False, depth: int = 0) -> dict | None:
    for row in _successful_results(value, success, depth, accept_http=False):
        if (isinstance(row.get("task_id"), str) and type(row.get("revision")) is int
                and row.get("intent") in {"full", "execute_only"} and isinstance(row.get("activity_plan"), list)):
            return row
    return None


def find_startup_receipt(value: Any, success: bool = False, depth: int = 0) -> dict | None:
    for row in _successful_results(value, success, depth, accept_http=True, fields=_STARTUP_FIELDS):
        protocol = row.get("startup_protocol")
        task_id = row.get("agent_task_id") or row.get("task_id")
        if (isinstance(protocol, dict) and protocol.get("contract") == "agent_startup.v1"
                and task_id and protocol.get("task_id") == task_id):
            return protocol
    return None


def find_report_receipt(value: Any, success: bool = False, depth: int = 0) -> dict | None:
    for row in _successful_results(value, success, depth, accept_http=True):
        if (isinstance(row.get("workflow_id"), str)
                and isinstance(row.get("report_id"), str) and row["report_id"].strip() and len(row["report_id"]) <= 128
                and type(row.get("final")) is bool):
            return row
    return None


def _workflow_views(value: Any, depth: int):
    """Legacy workflow views can be embedded outside the standard result fields."""
    if depth > 8:
        return
    if isinstance(value, str):
        parsed = _parse(value)
        if not isinstance(parsed, str):
            yield from _workflow_views(parsed, depth + 1)
        return
    if isinstance(value, dict):
        if failed_envelope(value):
            return
        yield value
        items = value.values()
    elif isinstance(value, list):
        items = value[:64]
    else:
        return
    for item in items:
        yield from _workflow_views(item, depth + 1)


def find_continuation(value: Any, depth: int = 0) -> dict | None:
    for row in _workflow_views(value, depth):
        candidate = row.get("continuation")
        if isinstance(candidate, dict) and "required" in candidate:
            return candidate
    return None


def find_execution_view(value: Any, depth: int = 0) -> dict | None:
    for row in _workflow_views(value, depth):
        if isinstance(row.get("workflow_id"), str) and isinstance(row.get("next_action"), dict) and "case_order" in row:
            return row
    return None
