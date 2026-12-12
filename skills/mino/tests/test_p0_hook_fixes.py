import io
import json
import os
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

HOOKS_DIR = Path(__file__).resolve().parents[1] / "hooks"
if str(HOOKS_DIR) not in sys.path:
    sys.path.insert(0, str(HOOKS_DIR))

import mino_continuation as state
import mino_post_tool_use
import mino_pre_tool_use as pre
import mino_stop_continue
import mino_user_prompt_submit


class TestP0HookFixes(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.hooks_root = Path(self.tmp.name) / "hooks"
        self.hooks_root.mkdir(parents=True, exist_ok=True)
        patcher = mock.patch.object(state, "hooks_dir", return_value=self.hooks_root)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _arm_startup(self, session_id: str, task_id: str):
        state.hooks_dir().mkdir(parents=True, exist_ok=True)
        state.atomic_write(state.marker_path(session_id), {
            "session_id": session_id,
            "scope": "startup",
            "profile": "testing",
            "agent_task_id": task_id,
            "workflow_id": "",
            "expires_at": time.time() + 3600,
        })
        state.write_ledger(session_id, {
            "session_id": session_id,
            "required": True,
            "startup_pending": True,
            "startup_task_id": task_id,
            "startup_phase": "registered",
            "budget_started_at": time.time() - 180,
        })

    def test_design_with_report_completion_clears_startup_and_allows_stop(self):
        session_id = "sess-design-report"
        task_id = "AT-design-1"
        self._arm_startup(session_id, task_id)
        payload = {
            "session_id": session_id,
            "tool_name": "mcp__mino__agent_task_event",
            "tool_input": {"agent_task_id": task_id},
            "tool_response": json.dumps({
                "ok": True,
                "data": {
                    "task_id": task_id,
                    "revision": 370,
                    "intent": "full",
                    "source": "external_agent",
                    "status": "completed",
                    "startup_delivered": True,
                    "phase": "report",
                    "next_action": "none",
                    "activity_plan": ["analysis", "case_design", "report"],
                    "links": [{"kind": "design_baseline", "id": "QB-1", "relation": "scope"}],
                },
            }),
        }
        state.record_startup_response(session_id, payload)
        ledger = state.read_ledger(session_id)
        self.assertFalse(ledger.get("startup_pending"))
        self.assertTrue(ledger.get("terminal"))
        self.assertFalse(state.marker_active(session_id))
        allowed, note = state.stop_allowed(ledger)
        self.assertTrue(allowed)
        self.assertEqual(note, "")

    def test_watchdog_skips_scout_dispatch_warning_for_design_plan(self):
        now = time.time()
        design_ledger = {
            "budget_started_at": now - 180,
            "last_agent_progress_at": now,
            "startup_activity_plan": ["analysis", "case_design", "report"],
        }
        self.assertEqual(state.agent_watchdog_note(design_ledger), "")

        exec_ledger = {
            "budget_started_at": now - 180,
            "last_agent_progress_at": now,
            "startup_activity_plan": ["analysis", "case_design", "execution"],
        }
        self.assertIn("No first Scout dispatch", state.agent_watchdog_note(exec_ledger))

    def test_dispatch_is_denied_if_its_local_intent_cannot_be_written(self):
        session = "fixture-full-ledger-disk"
        self._arm_startup(session, "fixture-board")
        replace = os.replace
        def fail_ledger_write(src, dst):
            if Path(dst) == state.ledger_path(session):
                raise OSError("simulated ledger storage failure")
            return replace(src, dst)

        def run(tool, args):
            payload = {"session_id": session, "tool_name": tool, "tool_input": args}
            buf = io.StringIO()
            with mock.patch.object(sys, "stdin", io.StringIO(json.dumps(payload))), redirect_stdout(buf):
                self.assertEqual(pre.main(), 0)
            return json.loads(buf.getvalue() or "{}").get("hookSpecificOutput", {}).get("permissionDecision")

        with (mock.patch.object(pre, "continuation", state),
              mock.patch.object(pre, "_marker_exists", return_value=True),
              mock.patch.object(os, "replace", side_effect=fail_ledger_write)):
            for tool, args in (("mcp__mino__case_run", {"client_request_id": "original"}),
                               ("mcp__mino__tool_invoke", {"name": "debug.case.execute", "arguments":
                                    {"client_request_id": "fragment", "session_id": "debug"}})):
                self.assertEqual(run(tool, args), "deny")
            self.assertNotEqual(run("mcp__mino__task_snapshot", {"task_id": "original"}), "deny")
        self.assertFalse(state.read_ledger(session).get("agent_dispatches"))

    def test_hook_parse_error_writes_diagnostic_log_instead_of_silent_drop(self):
        buf = io.StringIO()
        with mock.patch.object(sys, "stdin", io.StringIO("{not-valid-json")), redirect_stdout(buf):
            self.assertEqual(mino_user_prompt_submit.main(), 0)
        with mock.patch.object(sys, "stdin", io.StringIO("{bad")), redirect_stdout(buf):
            self.assertEqual(mino_post_tool_use.main(), 0)
        with mock.patch.object(sys, "stdin", io.StringIO("{bad")), redirect_stdout(buf):
            self.assertEqual(mino_stop_continue.main(), 0)

        log_path = state.hooks_dir() / "mino-hook-errors.log"
        self.assertTrue(log_path.is_file())
        lines = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines() if line.strip()]
        hooks = [row["hook"] for row in lines]
        self.assertEqual(hooks, ["UserPromptSubmit", "PostToolUse", "Stop"])
        for row in lines:
            self.assertEqual(row["stage"], "parse_stdin")
            self.assertEqual(row["error_type"], "JSONDecodeError")


if __name__ == "__main__":
    unittest.main()
