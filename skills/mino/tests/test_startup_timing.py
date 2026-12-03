from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import install_codex_guard as guard


class StartupTimingTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.hooks = self.root / "hooks.json"
        guard._apply(self.hooks)
        self.base = guard.default_script_path(self.hooks).parent
        self.session = "fixture-timing"
        self.key = hashlib.sha256(self.session.encode()).hexdigest()
        self.turn_path = self.base / "mino-turn-timing" / f"{self.key}.json"

    def run_hook(self, name: str, payload: dict) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(self.base / name)], input=json.dumps(payload),
            capture_output=True, text=True, check=True,
        )

    def prompt(self, turn_id: str, text: str = "Run the first fixture case") -> None:
        self.run_hook("mino_user_prompt_submit.py", {
            "session_id": self.session, "turn_id": turn_id, "prompt": text,
        })

    def tool(self, name: str, args: dict) -> None:
        self.run_hook("mino_pre_tool_use.py", {
            "session_id": self.session, "tool_name": name, "tool_input": args,
        })

    def turn(self) -> dict:
        return json.loads(self.turn_path.read_text(encoding="utf-8"))

    def context(self) -> dict:
        result = subprocess.run(
            [sys.executable, str(SCRIPTS / "agent_context.py"), "--session-id", self.session,
             "--hooks-path", str(self.hooks), "get"],
            capture_output=True, text=True, check=True,
        )
        return json.loads(result.stdout)

    def test_prompt_timing_is_anonymous_and_does_not_activate_testing(self) -> None:
        marker_secret = "SECRET-USER-PROMPT-7f3a"
        self.prompt("turn-1", "Inspect " + marker_secret)

        self.assertFalse((self.base / "mino-test-sessions" / f"{self.key}.json").exists())
        self.assertFalse((self.base / "mino-test-runs" / f"{self.key}.json").exists())
        state = self.turn()
        self.assertEqual(state["session_id"], self.session)
        self.assertEqual(state["turn_id"], "turn-1")
        self.assertEqual(state["index"], 1)
        self.assertIsInstance(state["started_at"], (int, float))
        self.assertNotIn(marker_secret, self.turn_path.read_text(encoding="utf-8"))

    def test_setup_calls_do_not_become_first_authorized_action(self) -> None:
        self.prompt("turn-1")
        guard.set_session(self.hooks, self.session, True, profile="testing", workflow_id="wf-timing")
        self.tool("mcp__mino__tool_search", {"name": "debug_case_status"})
        self.tool("functions.exec_command", {"cmd": "python3 /tmp/agent_preferences.py get"})
        self.tool("mcp__mino__debug_case_status", {
            "session_id": "debug-1", "client_request_id": "original",
        })
        self.tool("mcp__mino__tool_search", {"name": "debug_case_wait"})

        state = self.turn()
        self.assertEqual(state["first_tool_name"], "mcp__mino__tool_search")
        self.assertEqual(state["first_action_tool"], "mcp__mino__debug_case_status")
        self.assertEqual(state["tool_search_calls"], 2)
        self.assertEqual(state["tool_calls"], 4)
        self.assertEqual(state["tool_counts"]["mcp__mino__tool_search"], 2)

    def test_real_codex_bash_setup_calls_do_not_become_first_authorized_action(self) -> None:
        self.prompt("turn-1")
        guard.set_session(self.hooks, self.session, True, profile="testing", workflow_id="wf-timing")
        self.tool("Bash", {"command": "python3 /tmp/agent_preferences.py get"})
        self.tool("Bash", {"command": "python3 /tmp/install_codex_guard.py --activate-startup-session s --profile testing"})
        self.tool("Bash", {"command": "cat fixture.txt"})

        state = self.turn()
        self.assertEqual(state["first_tool_name"], "Bash")
        self.assertEqual(state["first_action_tool"], "Bash")
        self.assertEqual(state["tool_calls"], 3)
        self.assertGreaterEqual(state["first_action_at"], state["first_tool_at"])

    def test_new_turn_resets_latency_but_preserves_the_bound_workflow(self) -> None:
        self.prompt("turn-1")
        guard.set_session(self.hooks, self.session, True, profile="testing", workflow_id="wf-timing")
        self.tool("mcp__mino__debug_case_status", {"session_id": "debug-1"})
        first = self.turn()
        self.assertIsNotNone(first["first_action_at"])

        self.prompt("turn-2", "Continue the same explicitly authorized case")
        second = self.turn()
        self.assertEqual(second["index"], 2)
        self.assertEqual(second["turn_id"], "turn-2")
        self.assertIsNone(second["first_tool_at"])
        self.assertIsNone(second["first_action_at"])
        self.assertEqual(second["tool_calls"], 0)
        ledger = json.loads((self.base / "mino-test-runs" / f"{self.key}.json").read_text())
        self.assertEqual(ledger["workflow_id"], "wf-timing")
        self.assertTrue(ledger["awaiting_classification"])

    def test_same_turn_retry_keeps_the_original_measurement(self) -> None:
        self.prompt("turn-same")
        guard.set_session(self.hooks, self.session, True, profile="testing", workflow_id="wf-timing")
        self.tool("mcp__mino__debug_case_status", {"session_id": "debug-1"})
        first = self.turn()
        self.prompt("turn-same")
        repeated = self.turn()

        self.assertEqual(repeated["index"], 1)
        self.assertEqual(repeated["first_tool_at"], first["first_tool_at"])
        self.assertEqual(repeated["first_action_at"], first["first_action_at"])
        self.assertEqual(repeated["first_action_tool"], "mcp__mino__debug_case_status")

    def test_agent_context_exposes_latency_after_a_fresh_process_restart(self) -> None:
        self.prompt("turn-1", "Do not persist this prompt body")
        guard.set_session(self.hooks, self.session, True, profile="testing", workflow_id="wf-timing")
        self.tool("mcp__mino__debug_case_status", {"session_id": "debug-1"})

        view = self.context()
        self.assertTrue(view["active"])
        self.assertEqual(view["workflow_id"], "wf-timing")
        self.assertEqual(view["turn"]["turn_id"], "turn-1")
        self.assertEqual(view["turn"]["first_tool_name"], "mcp__mino__debug_case_status")
        self.assertGreaterEqual(view["turn"]["first_tool_latency_ms"], 0)
        self.assertGreaterEqual(view["turn"]["first_action_latency_ms"], 0)
        self.assertGreaterEqual(view["metrics"]["budget_elapsed_seconds"], 0)
        self.assertNotIn("prompt body", self.turn_path.read_text(encoding="utf-8"))

    def test_latency_calculation_and_lock_use_the_installed_base(self) -> None:
        state = guard._STATE
        with mock.patch.object(state.time, "time", return_value=100.0):
            state.begin_turn(self.session, {"turn_id": "deterministic"}, base=self.base)
        with mock.patch.object(state.time, "time", return_value=101.25):
            turn = state.record_turn_tool(
                self.session, {"tool_name": "mcp__mino__debug_case_status", "tool_input": {}},
                base=self.base,
            )
        metrics = state.turn_metrics(turn, {})
        self.assertEqual(metrics["first_tool_latency_ms"], 1250)
        self.assertEqual(metrics["first_action_latency_ms"], 1250)
        self.assertTrue((self.base / "mino-test-runs" / f"{self.key}.lock").exists())


if __name__ == "__main__":
    unittest.main()
