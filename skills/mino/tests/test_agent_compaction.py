from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import agent_context
import install_codex_guard as guard


class AgentCompactionTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.hooks = self.root / "hooks.json"
        guard._apply(self.hooks)
        self.session = "fixture-compact"
        self.base = guard.default_script_path(self.hooks).parent
        self.key = hashlib.sha256(self.session.encode()).hexdigest()
        self.ledger_path = self.base / "mino-test-runs" / f"{self.key}.json"
        guard.set_session(self.hooks, self.session, True, "testing", "wf-compact", "task-owner")

    def run_hook(self, name: str, payload: dict) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(self.base / name)], input=json.dumps(payload),
            capture_output=True, text=True, check=True,
        )

    def post(self, tool: str, args: dict, response) -> None:
        self.run_hook("mino_post_tool_use.py", {
            "session_id": self.session, "tool_name": tool,
            "tool_input": {"agent_task_id": "task-owner", **args},
            "tool_response": response,
        })

    def pre(self, tool: str, args: dict) -> dict:
        result = self.run_hook("mino_pre_tool_use.py", {
            "session_id": self.session, "tool_name": tool, "tool_input": args,
        })
        return json.loads(result.stdout) if result.stdout.strip() else {}

    def context(self) -> dict:
        result = subprocess.run(
            [sys.executable, str(SCRIPTS / "agent_context.py"), "--session-id", self.session,
             "--hooks-path", str(self.hooks), "get"],
            capture_output=True, text=True, check=True,
        )
        return json.loads(result.stdout)

    def ledger(self) -> dict:
        return json.loads(self.ledger_path.read_text(encoding="utf-8"))

    def checkpoint_data(self) -> dict:
        return {
            "workflow_id": "wf-compact", "case_id": "OPS-006", "stage": "debug",
            "next_action": "read the original debug command receipt",
            "facts_hash": "same-semantic-facts",
            "evidence_refs": ["scout:original-session:event:24"],
            "counts": {"authored": 2, "debugged": 1, "formally_judged": 0},
        }

    def seed_active_recovery_state(self) -> str:
        self.post("mcp__mino__tool_search", {"name": "case_run"},
                  {"ok": True, "schema_hash": "fixed-schema", "data": {"parameters": {}}})
        agent_context.checkpoint(self.base, self.session, self.checkpoint_data())
        ledger = self.ledger()
        ledger.update(current_phase="debug", next_action="read the original debug command receipt",
                      next_units=["C1", "C2"], budget_started_at=time.time() - 15.5,
                      tool_calls=7, tool_text_chars=1234)
        self.ledger_path.write_text(json.dumps(ledger), encoding="utf-8")
        self.post("mcp__mino__debug_case_execute", {
            "session_id": "debug-1", "client_request_id": "original-debug", "code": "private code",
        }, {"error": "transport_timeout"})
        view = self.context()
        self.assertEqual(view["checkpoint"]["agent_dispatches"][0]["state"], "unknown")
        self.assertFalse(view["checkpoint"]["agent_work"].get("business_verdict", ""))
        return view["completed_discovery"][0]

    def test_pre_and_post_compaction_preserve_state_and_rearm_without_a_verdict(self) -> None:
        identity = self.seed_active_recovery_state()
        self.assertNotEqual(self.pre("mcp__mino__debug_case_execute", {
            "session_id": "debug-1", "client_request_id": "replacement"}), {})
        self.assertFalse(agent_context.checkpoint(self.base, self.session, self.checkpoint_data())["retry_same_probe"])
        before = self.context()
        self.assertEqual(before["workflow_id"], "wf-compact")
        self.assertEqual(before["agent_task_id"], "task-owner")
        self.assertEqual(before["checkpoint"]["agent_work"]["case_id"], "OPS-006")

        pre = self.run_hook("mino_pre_compact.py", {
            "session_id": self.session, "trigger": "auto", "turn_id": "turn-before",
        })
        self.assertEqual(pre.stdout, "")
        capsule = self.ledger()["compact_capsule"]
        self.assertEqual(capsule["trigger"], "auto")
        self.assertEqual(capsule["turn_id"], "turn-before")
        snapshot = capsule["agent_context"]
        self.assertEqual(snapshot["workflow_id"], "wf-compact")
        self.assertEqual(snapshot["agent_task_id"], "task-owner")
        self.assertEqual(snapshot["profile"], "testing")
        self.assertEqual(snapshot["checkpoint"]["agent_work"]["case_id"], "OPS-006")
        self.assertEqual(snapshot["checkpoint"]["agent_dispatches"][0]["request"]["client_request_id"], "original-debug")
        self.assertIn(identity, snapshot["completed_discovery"])
        self.assertTrue(Path(snapshot["cache_reference"]).is_file())
        self.assertGreaterEqual(snapshot["metrics"]["budget_elapsed_seconds"], 15)
        self.assertEqual(snapshot["business_verdict"], "not_evaluated")

        post = self.run_hook("mino_post_compact.py", {
            "session_id": self.session, "trigger": "auto", "turn_id": "turn-after",
        })
        self.assertEqual(post.stdout, "")
        after = self.context()
        self.assertEqual(after["compaction"]["trigger"], "auto")
        self.assertEqual(after["compaction"]["turn_id"], "turn-before")
        self.assertEqual(after["compaction"]["post_compact_turn_id"], "turn-after")
        self.assertIn("completed_at", after["compaction"])
        self.assertEqual(after["workflow_id"], before["workflow_id"])
        self.assertEqual(after["agent_task_id"], before["agent_task_id"])
        self.assertEqual(after["profile"], before["profile"])
        self.assertEqual(after["checkpoint"], before["checkpoint"])
        self.assertEqual(after["completed_discovery"], before["completed_discovery"])
        self.assertEqual(after["cache_reference"], before["cache_reference"])
        self.assertEqual(after["metrics"]["tool_calls"], before["metrics"]["tool_calls"])
        self.assertEqual(after["metrics"]["tool_text_chars"], before["metrics"]["tool_text_chars"])
        self.assertGreaterEqual(after["metrics"]["budget_elapsed_seconds"], 15)
        self.assertEqual(after["recovery_actions"][0]["state"], "unknown")
        self.assertTrue(after["recovery_actions"][0]["read_only"])
        self.assertFalse(after["recovery_actions"][0]["replay_allowed"])
        self.assertEqual(after["business_verdict"], "not_evaluated")

        cached = subprocess.run(
            [sys.executable, str(SCRIPTS / "agent_context.py"), "--session-id", self.session,
             "--hooks-path", str(self.hooks), "cache", "--identity", identity],
            capture_output=True, text=True, check=True,
        )
        self.assertEqual(json.loads(cached.stdout)["result"]["schema_hash"], "fixed-schema")

        started = self.run_hook("mino_session_start.py", {
            "session_id": self.session, "source": "compact",
        })
        hook_output = json.loads(started.stdout)
        self.assertEqual(hook_output["hookSpecificOutput"]["hookEventName"], "SessionStart")
        recovery = hook_output["hookSpecificOutput"]["additionalContext"]
        self.assertIn("Same turn and workflow, not a new task or budget reset", recovery)
        self.assertIn("workflow_id=wf-compact", recovery)
        self.assertIn("agent_task_id=task-owner", recovery)
        self.assertIn("original-debug", recovery)
        self.assertIn("do not replay", recovery)
        self.assertIn("debug_case_status", recovery)
        self.assertIn("agent_context.py", recovery)
        self.assertIn("not a business PASS", recovery)
        self.assertLess(len(recovery), 5000)

    def test_session_start_is_silent_without_compact_source_or_active_binding(self) -> None:
        self.seed_active_recovery_state()
        startup = self.run_hook("mino_session_start.py", {
            "session_id": self.session, "source": "startup",
        })
        self.assertEqual(startup.stdout, "")
        guard.set_session(self.hooks, self.session, False)
        inactive = self.run_hook("mino_session_start.py", {
            "session_id": self.session, "source": "compact",
        })
        self.assertEqual(inactive.stdout, "")
        self.assertEqual(self.run_hook("mino_pre_compact.py", {
            "session_id": self.session, "trigger": "manual",
        }).stdout, "")
        self.assertEqual(self.run_hook("mino_post_compact.py", {
            "session_id": self.session, "trigger": "manual",
        }).stdout, "")
        self.assertNotIn("compact_capsule", self.ledger())

    def test_pre_dispatch_intent_fences_transport_timeout_without_post_tool_use(self) -> None:
        args = {"session_id": "debug-pre", "client_request_id": "original-pre", "code": "private code"}
        self.assertEqual(self.pre("mcp__mino__debug_case_execute", args), {})
        view = self.context()
        row = view["checkpoint"]["agent_dispatches"][0]
        self.assertEqual(row["state"], "unknown")
        self.assertEqual(row["request"]["client_request_id"], "original-pre")
        self.assertEqual(len(row["request"]["code_hash"]), 64)
        self.assertNotIn("private code", json.dumps(view))
        action = view["recovery_actions"][0]
        self.assertEqual(action["tool"], "debug_case_status")
        self.assertTrue(action["read_only"])
        self.assertFalse(action["replay_allowed"])
        self.assertEqual(view["business_verdict"], "not_evaluated")

        denied = self.pre("mcp__mino__debug_case_execute", {
            "session_id": "debug-pre", "client_request_id": "replacement-pre"})
        self.assertEqual(denied["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("original-pre", denied["hookSpecificOutput"]["permissionDecisionReason"])

        self.post("mcp__mino__debug_case_status", {
            "session_id": "debug-pre", "client_request_id": "original-pre",
        }, {"ok": True, "data": {"task_id": "run-pre", "session_id": "debug-pre",
                                  "command": {"request_id": "original-pre", "state": "running"}}})
        waiting = self.context()
        self.assertEqual(waiting["checkpoint"]["agent_dispatches"][0]["state"], "waiting")

        self.post("mcp__mino__debug_case_status", {
            "session_id": "debug-pre", "client_request_id": "original-pre",
        }, {"ok": True, "data": {"task_id": "run-pre", "session_id": "debug-pre",
                                  "command": {"request_id": "original-pre", "state": "completed"}}})
        terminal = self.context()
        self.assertEqual(terminal["checkpoint"]["agent_dispatches"][0]["state"], "terminal")
        self.assertEqual(terminal["recovery_actions"], [])
        self.assertEqual(terminal["business_verdict"], "not_evaluated")
        self.assertNotIn("PASS", json.dumps(terminal, sort_keys=True))

    def test_unknown_formal_write_recovers_admission_then_reads_original_task(self) -> None:
        self.post("mcp__mino__case_run", {
            "client_request_id": "formal-original", "commit_sha": "fixed-revision",
        }, {"error": "transport_timeout"})
        view = self.context()
        row = view["checkpoint"]["agent_dispatches"][0]
        self.assertEqual(row["state"], "unknown")
        self.assertEqual(row["request"]["commit_sha"], "fixed-revision")
        action = view["recovery_actions"][0]
        self.assertEqual(action["tool"], "task_admission")
        self.assertEqual(action["arguments"], {"request_id": "formal-original"})
        self.assertEqual(action["state"], "unknown")
        self.assertTrue(action["read_only"])
        self.assertFalse(action["replay_allowed"])
        denied = self.pre("mcp__mino__case_run", {"client_request_id": "replacement"})
        self.assertEqual(denied["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("formal-original", denied["hookSpecificOutput"]["permissionDecisionReason"])

        self.post("mcp__mino__task_admission", {"request_id": "formal-original"},
                  {"run_id": "wrong", "request_id": "other"})
        self.assertEqual(self.context()["checkpoint"]["agent_dispatches"][0]["state"], "unknown")
        self.post("mcp__mino__task_admission", {"request_id": "formal-original"},
                  {"run_id": "run-formal", "request_id": "formal-original"})
        waiting = self.context()
        self.assertEqual(waiting["checkpoint"]["agent_dispatches"][0]["state"], "accepted")
        action = waiting["recovery_actions"][0]
        self.assertEqual(action["tool"], "task_snapshot")
        self.assertEqual(action["arguments"]["task_id"], "run-formal")
        self.assertTrue(action["read_only"])
        self.assertFalse(action["replay_allowed"])

        self.post("mcp__mino__task_snapshot", {"task_id": "run-formal"},
                  {"task_id": "run-formal", "execution_pending": False, "version": "v2"})
        terminal = self.context()
        self.assertEqual(terminal["checkpoint"]["agent_dispatches"][0]["state"], "terminal")
        self.assertEqual(terminal["checkpoint"]["agent_dispatches"][0]["receipt"]["version"], "v2")
        self.assertEqual(terminal["recovery_actions"], [])
        self.assertEqual(terminal["business_verdict"], "not_evaluated")
        self.assertNotIn("PASS", json.dumps(terminal, sort_keys=True))
        self.assertNotIn("permissionDecision", self.pre("mcp__mino__case_run", {"client_request_id": "after-terminal"}))


if __name__ == "__main__":
    unittest.main()
