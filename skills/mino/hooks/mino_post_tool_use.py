#!/usr/bin/env python3
"""Record the Mino workflow continuation envelope after each Mino MCP call."""
from __future__ import annotations

import json
import sys

import mino_continuation as state


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return 0
    if not isinstance(payload, dict):
        return 0
    session_id = payload.get("session_id")
    if state.session_key(session_id) is None:
        return 0
    tool_name = str(payload.get("tool_name") or "")
    if not tool_name.startswith("mcp__mino__"):
        return 0
    envelope = state.normalize_envelope(state.find_continuation(payload.get("tool_response")))
    if envelope is None:
        return 0
    state.update_from_response(session_id, envelope)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
