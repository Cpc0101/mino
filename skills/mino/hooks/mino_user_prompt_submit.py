#!/usr/bin/env python3
"""Keep an active Mino test workflow attached to every follow-up chat message."""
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
    ledger = state.read_ledger(session_id)
    if ledger.get("required") and not (ledger.get("terminal") or ledger.get("paused") or ledger.get("blocked")):
        context = state.steer_context(ledger)
    elif state.marker_active(session_id):
        marker = state.read_json(state.marker_path(session_id))
        context = state.execution_context({"workflow_id": marker.get("workflow_id", ""), **ledger}) if marker.get("profile") == "execute-only" else (
            "【Mino 测试会话】本会话属于已启用的 Mino 测试任务，workflow_id="
            f"{marker.get('workflow_id') or '（用 agent_workflow_get 确认）'}。"
            "回答用户消息前先调用 agent_workflow_get 确认原任务状态；这条消息不是取消信号。"
            "若原任务仍有 next_actions，先吸收本条消息，再继续执行原任务，不能只回答这句话就结束。"
        )
    else:
        return 0
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": context,
        }
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
