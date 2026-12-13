"""MCP backoff rules. Only explicitly identified transport pools share a deadline."""
from __future__ import annotations

import math
from typing import Any, NamedTuple

from mino_receipts import discovery_response, error_rows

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


def rate_buckets(ledger):
    if "rate_limits" in ledger:
        return dict(ledger["rate_limits"])
    old = ledger.get("rate_limit") or {}
    return {old.get("scope") or rate_scope(old.get("tool", "")): old} if old else {}


class RateUpdate(NamedTuple):
    changed: bool
    rate: dict | None = None
    shared: bool = False


def update_limits(ledger: dict, tool: str, response: Any, now: float) -> RateUpdate:
    """Update the local ledger; share only an explicit Nexus pool or auth deadline."""
    limits = rate_buckets(ledger)
    limited = rate_limit_response(response)
    scope = rate_scope(tool)
    if limited is not None:
        scope = limited["scope"] or scope
        count = int(limits.get(scope, {}).get("consecutive", 0)) + 1
        wait = limited["retry_after"] or min(60, 2 ** min(count, 6))
        limits[scope] = {"reason_code": limited["reason_code"], "tool": tool, "scope": scope,
            "consecutive": count, "retry_after": wait, "retry_at": now + wait,
            "observed_at": now, "status": "blocked" if count >= 3 else "retrying",
            "hint_source": limited["hint_source"], "blocked": count >= 3,
            "business_verdict": "not_evaluated", "automatic_replay_allowed": False}
    elif limits and discovery_response(response) is not None:
        limits.pop(scope, None)
        limits.pop("auth", None)
    else:
        return RateUpdate(False)
    if limits:
        ledger["rate_limits"] = limits
        ledger["rate_limit"] = max(limits.values(), key=lambda row: (row.get("blocked", False), row.get("observed_at", 0)))
    else:
        ledger.pop("rate_limit", None)
        ledger.pop("rate_limits", None)
    return RateUpdate(True, limits.get(scope), bool(limited and limited["scope"]))
