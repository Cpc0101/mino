#!/usr/bin/env python3
"""Read/update explicitly bound Agent work checkpoints, without cloud operations."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import time

from install_codex_guard import _STATE as state, default_script_path


def validate_ui_path(path: dict) -> None:
    """Require runtime evidence for each validated path edge, not design labels."""
    if not isinstance(path, dict) or set(path) != {"source_ref", "steps"}:
        raise ValueError("UI path needs source_ref and steps")
    if not isinstance(path["source_ref"], str) or not path["source_ref"].strip():
        raise ValueError("UI path source_ref missing")
    if not isinstance(path["steps"], list) or not 1 <= len(path["steps"]) <= 20:
        raise ValueError("UI path must have 1–20 steps")
    for step in path["steps"]:
        required = {"screen", "container", "control", "expected_transition", "status"}
        optional = {"design_ref", "observation_ref", "transition_ref", "unique"}
        if not isinstance(step, dict) or not required <= set(step) or set(step) - required - optional:
            raise ValueError("Invalid UI path step")
        if any(not isinstance(step[key], str) or not step[key].strip() for key in required):
            raise ValueError("UI path step fields must be nonblank strings")
        if step["status"] not in {"candidate", "verified", "unresolved"}:
            raise ValueError("Invalid UI path status")
        if step["status"] == "verified" and (
            step.get("unique") is not True or any(
                not isinstance(step.get(key), str) or not step[key].strip()
                for key in ("observation_ref", "transition_ref")
            )
        ):
            raise ValueError("Verified UI step requires a unique runtime control and transition evidence")


def checkpoint(base: Path, session_id: str, data: dict) -> dict:
    allowed = {"workflow_id", "case_id", "stage", "next_action", "evidence_refs",
               "facts_hash", "counts", "blocker", "ui_path", "next_tool"}
    if not isinstance(data, dict) or set(data) - allowed:
        raise ValueError("Unknown checkpoint fields")
    for key in ("workflow_id", "case_id", "stage", "next_action", "facts_hash"):
        if not isinstance(data.get(key), str) or not data[key].strip() or len(data[key]) > 512:
            raise ValueError(f"Missing/invalid {key}")
    if data["stage"] not in {"authoring", "debug", "execution", "binding_recovery", "waiting", "review", "blocked"}:
        raise ValueError("Invalid checkpoint stage")
    refs = data.get("evidence_refs")
    if not isinstance(refs, list) or not 1 <= len(refs) <= 20 or any(
        not isinstance(ref, str) or not ref.strip() or len(ref) > 512 for ref in refs
    ):
        raise ValueError("Concrete evidence references required")
    counts = data.get("counts", {})
    if not isinstance(counts, dict) or set(counts) - {"authored", "debugged", "formally_judged", "dispatch_accepted", "debug_completed", "evidence_available", "assertions_judged", "formal_case_verdicts", "source_writeback_verified"} or any(
        type(value) is not int or value < 0 for value in counts.values()
    ):
        raise ValueError("Invalid counts")
    if len(json.dumps(data, ensure_ascii=False).encode()) > 8192:
        raise ValueError("Checkpoint exceeds 8 KiB")
    if "ui_path" in data:
        validate_ui_path(data["ui_path"])
    if "next_tool" in data:
        value = data["next_tool"]
        if (not isinstance(value, dict) or set(value) != {"tool", "arguments"}
                or not isinstance(value["tool"], str) or not value["tool"].strip()
                or len(value["tool"]) > 128 or not isinstance(value["arguments"], dict)):
            raise ValueError("next_tool needs an exact tool name and arguments")
    with state.session_transaction(session_id, base):
        context = state.compact_agent_context(session_id, base)
        if not context["active"] or context["workflow_id"] != data["workflow_id"]:
            raise ValueError("Checkpoint does not match an active, explicitly bound workflow")
        if context.get('profile') == 'execute-only' and data['stage'] in {'authoring', 'debug'}:
            raise ValueError('execute-only requires execution/binding_recovery; audited same-scope mode change is required before authoring/debug')
        path = base / "mino-test-runs" / (state.session_key(session_id) + ".json")
        ledger = state.read_json(path)
        previous = ledger.get("agent_work", {})
        same = previous.get("facts_hash") == data["facts_hash"] and previous.get("case_id") == data["case_id"]
        repeated = int(previous.get("no_progress", 0)) + 1 if same else 0
        ledger["agent_work"] = {**data, "at": time.time(), "no_progress": repeated,
                                "provenance": "agent_reported_not_formal_verdict"}
        if not same:
            ledger["last_agent_progress_at"] = time.time()
            ledger["agent_progress_count"] = int(ledger.get("agent_progress_count", 0)) + 1
        state.atomic_write(path, ledger)
        unknown = bool(ledger.get("unknown_writes") or ledger.get("unresolved_writes")) or any(
            row.get("state") == "unknown" for row in ledger.get("agent_dispatches", []))
        return {"checkpoint": ledger["agent_work"], "retry_same_probe": repeated < 2 and not unknown,
                "business_verdict": "not_evaluated"}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session-id", required=True)
    parser.add_argument("--hooks-path", type=Path)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("get")
    cached = sub.add_parser("cache")
    cache_key = cached.add_mutually_exclusive_group(required=True)
    cache_key.add_argument("--identity", help="Exact completed_discovery identity")
    cache_key.add_argument("--name", help="Exact cached tool name")
    save = sub.add_parser("checkpoint")
    save.add_argument("--file", type=Path, required=True, help="Explicit workspace JSON checkpoint")
    args = parser.parse_args(argv)
    if state.session_key(args.session_id) is None:
        parser.error("Invalid session ID")
    base = default_script_path(args.hooks_path).parent
    try:
        if args.action == "checkpoint":
            with args.file.open("rb") as handle:
                raw = handle.read(8193)
            if len(raw) > 8192:
                raise ValueError("Checkpoint exceeds 8 KiB")
            result = checkpoint(base, args.session_id, json.loads(raw))
        elif args.action == "cache":
            with state.session_transaction(args.session_id, base):
                context = state.compact_agent_context(args.session_id, base)
                identity = args.identity
                if args.name:
                    identity = context.get("schema_cache", {}).get(args.name, {}).get("identity")
                if not context["active"] or identity not in context["completed_discovery"]:
                    raise ValueError("No valid cached discovery in this active session")
                checks = state.read_json(state.session_checks_path(args.session_id, base))
                receipt = checks["completed"][identity]
                result = {"identity": identity, "result": receipt.get("result")}
                if result["result"] is None and identity == "startup:preflight":
                    result["result"] = checks.get("preflight", {}).get("result")
        else:
            with state.session_transaction(args.session_id, base):
                result = state.compact_agent_context(args.session_id, base)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except (OSError, ValueError, TypeError) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
