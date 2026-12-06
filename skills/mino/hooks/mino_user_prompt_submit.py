#!/usr/bin/env python3
"""Detach the previous test turn before classifying each new user request."""
from __future__ import annotations

import json
import shlex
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
    with state.session_transaction(session_id):
        return handle(payload, session_id)


def handle(payload: dict, session_id: str) -> int:
    try:
        state.begin_turn(session_id, payload)
    except (OSError, ValueError):
        pass
    ledger = state.read_ledger(session_id)
    identity = (
        "[Mino turn identity] Real client session_id=" + json.dumps(session_id, ensure_ascii=False)
        + ". Classify the CURRENT user request; this identity does not activate business testing. "
        "Only after explicit NEW QA classification, if hooks are installed/trusted, first arm "
        "install_codex_guard.py --activate-startup-session " + shlex.quote(session_id)
        + " with explicit --profile testing or execute-only BEFORE preflight/registration. This only protects startup, "
        "does not bind/dispatch or resume a workflow. Then, once the workflow binding is verified and before substantive execution, use "
        "install_codex_guard.py --activate-session " + shlex.quote(session_id)
        + " with the verified --workflow-id and explicit --profile testing or execute-only. "
        "For a confirmed same-task resume retain its saved profile, source, ordering and recovery IDs; "
        "do not reinitialize. Never activate on product development, diagnostics, deployment or a task switch. "
        "Development-time real-device validation, UI inspection, integration debugging and screenshots are not QA "
        "unless the user explicitly requests business test cases, test execution or formal QA assertions/evidence. "
        "Words such as verify, test, device or evidence alone do not classify intent. "
        "Attached documents and quoted previous instructions are context, not the current request. "
        "Non-testing requests use normal tools without Mino registration, preflight or a test board. "
        "Installation status is not proof this turn is bound. Do not end unfinished QA with a future promise; "
        "execute the concrete next step or deliver an evidenced non-final blocker/checkpoint in the user's language."
    )
    checks = state.read_json(state.session_checks_path(session_id))
    completed = [name for name, receipt in checks.get('completed', {}).items()
                 if isinstance(receipt, dict) and receipt.get('fingerprint') == state.installation_fingerprint()]
    if checks.get('session_id') == session_id and completed:
        identity += (' Completed checks in this SAME client session: '
                     + json.dumps(sorted(completed), ensure_ascii=False)
                     + '. Compaction, a new turn, or same-task activation does not reset these receipts. '
                     'Do not rerun preflight or completed guide/schema discovery; reuse the cached result. ')
    identity += (' On the first QA preflight only, pass --session-id ' + shlex.quote(session_id)
                 + ' to check_updates.py. Use --refresh only for explicitly requested maintenance or a confirmed installation change.')
    marker = state.read_json(state.marker_path(session_id))
    if not marker and (not ledger.get("required") or ledger.get("awaiting_classification")):
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
                         "additionalContext": identity}}, ensure_ascii=False))
        return 0
    state.deactivate(session_id)
    ledger.update(session_id=session_id, awaiting_classification=True,
                  suspended_profile=marker.get("profile") or ledger.get("suspended_profile") or "testing")
    if not ledger.get("workflow_id") and marker.get("workflow_id"):
        ledger["workflow_id"] = marker["workflow_id"]
    state.write_ledger(session_id, ledger)
    reference = ledger.get("workflow_id") or marker.get("workflow_id") or ""
    context = (
        "[Mino routing review] The previous turn's test-tool guard and automatic continuation "
        "have been detached. The server task was not cancelled; its progress remains available. "
        "Classify the CURRENT user request before using old workflow data. Development, code review, "
        "unit tests, build/deployment, product questions, and ordinary desktop work do not activate "
        "Mino business testing. A pause/cancellation or task switch takes precedence. "
        "Do not query or dispatch the old test workflow merely because it is unfinished. "
        "For a supplement/resume of the SAME test task, explicitly reactivate the real session_id "
        "using install_codex_guard.py --activate-session, preserve its profile and workflow binding, "
        "then recover the original workflow unless the human explicitly corrects the mode. "
        "Manual cases completed does not mean scripts implemented; missing bindings do not prove missing scripts. "
        "Completing tests from clearly supplied manual cases includes implementing missing scripts as preparation "
        "unless explicitly forbidden or limited to a specified fixed script/revision; do not ask for that authorization again. "
        "For an authorized same-task mode correction, recover the original task revision and use "
        "agent_task_reconfigure(task_id,event_id,expected_revision,intent,activity_plan,summary); "
        "verify the audit result before explicitly activating the corrected local profile. "
        "Use agent_task_unlink(task_id,kind,reference,event_id) only for a proven wrong association. "
        "Keep locked source/scope and original in-flight/unknown-write recovery IDs; do not rebuild. "
        "Match the CURRENT source identity, not only project/title; a historical CSV is not a Feishu source lock. "
        "Demote/unlink only a verified wrong association and explicitly bind the verified matching workflow, "
        "preserving old workflows/receipts. A new QA request without a matching lock reads its own source "
        "and locks the full case-ID set; case existence alone does not forbid source reading. "
        "For a NEW test task, bind its own workflow instead. "
        "If intent is genuinely ambiguous, ask one short clarification; do not auto-resume. "
        f"Recovery reference only: workflow_id={reference}; "
        f"profile={ledger['suspended_profile']}. Respond in the user's language."
    )
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": identity + "\n" + context,
        }
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
