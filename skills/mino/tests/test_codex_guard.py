from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import install_codex_guard as guard


class CodexGuardTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.hooks = Path(self.temp.name) / "codex" / "hooks.json"

    def hook(self, name: str) -> Path:
        return Path(self.temp.name) / "codex" / "hooks" / name

    def run_hook(self, name: str, payload: dict) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(self.hook(name))],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            check=False,
        )

    def continuation(self, **overrides) -> dict:
        envelope = {
            "required": True,
            "workflow_id": "wf-1",
            "original_goal": "REQ-1 / SP-01",
            "plan_hash": "planhash",
            "current_phase": "verification",
            "next_action": "run_full_manifest: P1",
            "next_units": ["C1", "C2"],
            "state_token": "token-1",
            "terminal": False,
            "paused": False,
            "blocked": False,
            "reason": "",
            "delivery_status": "in_progress",
            "server_can_autostart": False,
        }
        envelope.update(overrides)
        return envelope

    def mcp_response(self, envelope: dict) -> dict:
        # Mirrors Mino MCP's nested content[].text JSON shape.
        return {"content": [{"type": "text", "text": json.dumps({"summary": {"continuation": envelope}})}]}

    def post(self, envelope: dict, session: str = "fixture-qa") -> subprocess.CompletedProcess:
        key = hashlib.sha256(session.encode()).hexdigest()
        path = self.hooks.parent / "hooks" / "mino-test-runs" / f"{key}.json"
        if path.exists() and json.loads(path.read_text()).get("suspended_profile"):
            guard.set_session(self.hooks, session, True)
        else:
            guard.set_session(self.hooks, session, True, profile="testing", workflow_id=envelope["workflow_id"])
        return self.run_hook("mino_post_tool_use.py", {
            "session_id": session,
            "tool_name": "mcp__mino__agent_workflow_get",
            "tool_response": self.mcp_response(envelope),
        })

    def ledger(self, session: str = "fixture-qa") -> dict:
        key = hashlib.sha256(session.encode()).hexdigest()
        path = Path(self.temp.name) / "codex" / "hooks" / "mino-test-runs" / f"{key}.json"
        return json.loads(path.read_text(encoding="utf-8"))

    def test_new_board_isolated_from_prior_workflow_and_late_callback(self):
        guard._apply(self.hooks)
        session = "fixture-qa"
        self.run_hook("mino_user_prompt_submit.py", {"session_id": session, "turn_id": "first"})
        guard.set_session(self.hooks, session, True, "testing", "wf-old", "old-board")
        sent = self.run_hook("mino_pre_tool_use.py", {
            "session_id": session, "tool_name": "mcp__mino__case_run",
            "tool_input": {"client_request_id": "uncertain", "case_ids": ["c"]}})
        self.assertEqual(sent.returncode, 0, sent.stderr)
        original = self.ledger()["agent_dispatches"]
        self.assertEqual(original[0]["state"], "unknown")
        self.run_hook("mino_user_prompt_submit.py", {"session_id": session, "turn_id": "second"})

        def start(turn, task):
            result = self.run_hook("mino_post_tool_use.py", {
                "session_id": session, "turn_id": turn, "tool_name": "mcp__mino__agent_task_start",
                "tool_input": {"task_id": task}, "tool_response": {"ok": True, "data": {
                    "task_id": task, "source": "external_agent", "revision": 1, "intent": "full",
                    "activity_plan": ["verification"]}}})
            self.assertEqual(result.returncode, 0, result.stderr)

        start("first", "old-board")
        self.assertTrue(self.ledger()["awaiting_classification"])
        start("second", "new-board")
        fresh = self.ledger()
        self.assertEqual(fresh["agent_task_id"], "new-board")
        self.assertEqual(fresh["workflow_id"], "")
        self.assertEqual(fresh.get("agent_dispatches", []), [])
        start("first", "old-board")
        self.assertEqual(self.ledger(), fresh)
        guard.set_session(self.hooks, session, True, "testing", "wf-old", "old-board")
        self.assertEqual(self.ledger()["agent_dispatches"], original)
        self.assertFalse(self.hook("mino-hook-errors.log").exists())

    def test_blocked_recovery_is_bound_and_does_not_open_business_dispatch(self) -> None:
        guard._apply(self.hooks)
        self.post(self.continuation(blocked=True))
        guard.set_session(self.hooks, "fixture-qa", True, profile="testing",
                          workflow_id="wf-1", task_id="task-1")
        for task, allowed in (("task-1", True), ("other-task", False)):
            result = self.run_hook("mino_pre_tool_use.py", {
                "session_id": "fixture-qa", "tool_name": "mcp__mino__tool_invoke",
                "tool_input": {"name": "agent_task_resume", "arguments": {
                    "task_id": task, "event_id": "resume", "expected_revision": 9}}})
            self.assertEqual('"deny"' not in result.stdout, allowed, result.stdout)
        controls = {
            "agent_workflow_answer": {"workflow_id": "wf-1", "attempt_id": "attempt-1", "answer": "human reply"},
            "debug_case_close": {"session_id": "original-debug"},
            "scout_update": {"node_id": "node-1", "operation_id": "op-1", "release_tag": "v1", "build_id": "fixed-1"},
        }
        for name, args in controls.items():
            for owner, allowed in (("task-1", True), ("other-task", False), ("", False)):
                result = self.run_hook("mino_pre_tool_use.py", {
                    "session_id": "fixture-qa", "tool_name": "mcp__mino__" + name,
                    "tool_input": dict(args, agent_task_id=owner)})
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual('"deny"' not in result.stdout, allowed, (name, result.stdout))
        for name, args in (
            ("agent_workflow_answer", dict(controls["agent_workflow_answer"], workflow_id="other")),
            ("agent_workflow_answer", dict(controls["agent_workflow_answer"], answer="")),
            ("debug_case_close", {"session_id": "original-debug", "review_unknown": True}),
            ("scout_update", dict(controls["scout_update"], action="rollback")),
            ("case_run", {}), ("debug_case_execute", {}), ("agent_workflow_resolve", {})):
            result = self.run_hook("mino_pre_tool_use.py", {
                "session_id": "fixture-qa", "tool_name": "mcp__mino__" + name,
                "tool_input": dict(args, agent_task_id="task-1")})
            self.assertIn('"deny"', result.stdout, (name, result.stderr))

    def test_recovery_gateway_preserves_cooldown_and_unknown_receipts(self) -> None:
        guard._apply(self.hooks)
        self.post(self.continuation(blocked=True))
        guard.set_session(self.hooks, "fixture-qa", True, profile="testing",
                          workflow_id="wf-1", task_id="task-1")
        path = self.hooks.parent / "hooks" / "mino-test-runs" / (hashlib.sha256(b"fixture-qa").hexdigest() + ".json")
        ledger = self.ledger()
        unknown = [{"tool": "mcp__mino__debug_case_execute", "state": "unknown",
                    "request": {"session_id": "debug-1", "client_request_id": "original"}}]
        ledger["agent_dispatches"] = unknown
        path.write_text(json.dumps(ledger))
        payload = {"session_id": "fixture-qa", "tool_name": "mcp__mino__tool_invoke",
                   "tool_input": {"name": "agent_workflow_answer", "arguments": {
                       "workflow_id": "wf-1", "attempt_id": "a1", "answer": "human reply",
                       "agent_task_id": "task-1"}}}
        result = self.run_hook("mino_pre_tool_use.py", payload)
        self.assertNotIn('"deny"', result.stdout)
        self.assertEqual(self.ledger()["agent_dispatches"], unknown)
        denied = self.run_hook("mino_pre_tool_use.py", {
            "session_id": "fixture-qa", "tool_name": "mcp__mino__case_run", "tool_input": {}})
        self.assertIn("original", denied.stdout)
        import time
        ledger = self.ledger()
        ledger["rate_limit"] = {"retry_at": time.time() + 60, "retry_after": 60}
        path.write_text(json.dumps(ledger))
        result = self.run_hook("mino_pre_tool_use.py", payload)
        self.assertIn("MCP cooldown", result.stdout)
        self.assertEqual(self.ledger()["agent_dispatches"], unknown)

    def test_blocked_turn_can_recover_original_run_via_gateway(self) -> None:
        guard._apply(self.hooks)
        self.post(self.continuation(blocked=True))
        guard.set_session(self.hooks, "fixture-qa", True, profile="execute-only",
                          workflow_id="wf-1", task_id="agent-task")
        path = self.hooks.parent / "hooks" / "mino-test-runs" / (hashlib.sha256(b"fixture-qa").hexdigest() + ".json")
        ledger = self.ledger()
        ledger.update(execution_task_id="run-original", unresolved_writes=[{"task_id": "run-original"}])
        ledger["agent_dispatches"] = [
            {"tool": "mcp__mino__case_run", "state": "terminal", "workflow_id": "wf-1", "receipt": {"task_id": "run-receipt"}},
            {"tool": "mcp__mino__case_run", "state": "waiting", "workflow_id": "wf-old", "receipt": {"task_id": "run-old"}},
        ]
        path.write_text(json.dumps(ledger))
        for tool, field in (("task_resource_reconcile", "task_id"), ("task_write_safety_baseline", "task_id"),
                            ("task_resource_recovery_observe", "run_id"), ("task_resource_recovery_commit", "run_id"),
                            ("task_cancel", "task_id"), ("case_run", "task_id")):
            for run in ("run-original", "run-receipt", "run-old", "agent-task", "different-run"):
                allowed = tool != "case_run" and run in {"run-original", "run-receipt"}
                args = {field: run}
                if tool in {"task_resource_recovery_observe", "task_resource_recovery_commit"}:
                    args["project_id"] = "project"
                result = self.run_hook("mino_pre_tool_use.py", {
                    "session_id": "fixture-qa", "tool_name": "mcp__mino__tool_invoke",
                    "tool_input": {"name": tool, "arguments": args}})
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual('"deny"' not in result.stdout, allowed, (tool, run, result.stdout))
        self.assertEqual(self.ledger()["unresolved_writes"], ledger["unresolved_writes"])

    def test_fresh_prompt_exposes_real_session_without_activating(self) -> None:
        guard._apply(self.hooks)
        result = self.prompt("Run the manual cases", session="real-client-session")
        # Idle turns stay completely silent (zero prompt injection tax).
        self.assertEqual(result.stdout, "")
        self.assertEqual(self.stop(session="real-client-session").stdout, "")
        self.assertFalse((self.hooks.parent / "hooks" / "mino-test-sessions").exists())
        self.assertFalse(list((self.hooks.parent / "hooks" / "mino-test-runs").glob("*.json")))
        key = hashlib.sha256(b"real-client-session").hexdigest()
        timing_path = self.hooks.parent / "hooks" / "mino-turn-timing" / f"{key}.json"
        self.assertTrue(timing_path.is_file())
        timing = json.loads(timing_path.read_text(encoding="utf-8"))
        self.assertEqual(timing["session_id"], "real-client-session")
        self.assertNotIn("Run the manual cases", timing_path.read_text(encoding="utf-8"))

    def test_explicit_binding_requires_fresh_checkpoint_before_stop(self) -> None:
        guard._apply(self.hooks)
        guard.set_session(self.hooks, "fixture-qa", True, profile="testing", workflow_id="wf-1")
        decision = json.loads(self.stop().stdout)
        self.assertEqual(decision["decision"], "block")
        self.assertIn("checkpoint", decision["reason"])
        self.assertIn("wf-1", decision["reason"])
        self.post(self.continuation(terminal=True, required=False, delivery_status="delivered"))
        self.assertEqual(self.stop().stdout, "")

    def test_unrelated_response_cannot_clear_initial_checkpoint(self) -> None:
        guard._apply(self.hooks)
        guard.set_session(self.hooks, "fixture-qa", True, profile="testing", workflow_id="wf-1")
        self.passive_post(self.continuation(workflow_id="other", terminal=True, required=False))
        self.assertTrue(self.ledger()["checkpoint_pending"])
        self.assertEqual(json.loads(self.stop().stdout)["decision"], "block")
        self.prompt("Deploy product, do not run tests")
        self.assertEqual(self.stop().stdout, "")

    def test_failed_response_cannot_clear_initial_checkpoint(self) -> None:
        guard._apply(self.hooks)
        guard.set_session(self.hooks, "fixture-qa", True, profile="testing", workflow_id="wf-1")
        for failure in ({"isError": True}, {"ok": False}, {"code": 500}):
            with self.subTest(failure=failure):
                response = {**failure, "data": {"continuation": self.continuation(
                    required=False, terminal=True, delivery_status="delivered")}}
                self.run_hook("mino_post_tool_use.py", {
                    "session_id": "fixture-qa", "tool_name": "mcp__mino__agent_workflow_get",
                    "tool_input": {"workflow_id": "wf-1"}, "tool_response": response})
                self.assertTrue(self.ledger()["checkpoint_pending"])
                self.assertFalse(self.ledger().get("terminal", False))
        self.assertEqual(json.loads(self.stop().stdout)["decision"], "block")

    def test_initial_checkpoint_recovery_has_bounded_exit(self) -> None:
        guard._apply(self.hooks)
        guard.set_session(self.hooks, "fixture-qa", True, profile="testing", workflow_id="wf-1")
        for _ in range(2):
            self.assertEqual(json.loads(self.stop().stdout)["decision"], "block")
        checkpoint = json.loads(self.stop().stdout)
        self.assertEqual(checkpoint["decision"], "block")
        self.assertIn("non-final checkpoint", checkpoint["reason"])
        self.assertEqual(self.ack_stop().stdout, "")
        self.assertTrue(self.ledger()["checkpoint_pending"])

    def test_stagnation_stop_requires_checkpoint_instead_of_future_promise(self) -> None:
        guard._apply(self.hooks)
        self.post(self.continuation())
        key = hashlib.sha256(b"fixture-qa").hexdigest()
        path = self.hooks.parent / "hooks" / "mino-test-runs" / f"{key}.json"
        ledger = self.ledger()
        ledger["stagnant_continuations"] = 2
        path.write_text(json.dumps(ledger))
        first = json.loads(self.stop().stdout)
        self.assertEqual(first["decision"], "block")
        self.assertIn("non-final checkpoint", first["reason"])
        self.assertIn("Do not promise", first["reason"])
        self.assertEqual(self.ack_stop().stdout, "")
        self.assertTrue(self.ledger()["required"])

    def test_execute_only_profile_survives_continuation_and_blocked_checkpoint(self) -> None:
        guard._apply(self.hooks)
        guard.set_session(self.hooks, "fixture-qa", True, profile="execute-only", workflow_id="wf-1")
        self.post(self.continuation())
        original = {"session_id": "fixture-qa", "tool_name": "mcp__mino__agent_workflow_init"}
        self.assertIn("deny", self.run_hook("mino_pre_tool_use.py", original).stdout)
        response = {"workflow_id": "wf-1", "case_order": "source_desc",
                    "next_action": {"action": "blocked", "case_id": "C99", "reason_code": "script_binding_missing"}}
        payload = {"session_id": "fixture-qa", "tool_name": "mcp__mino__agent_workflow_get",
                   "tool_input": {"workflow_id": "wf-1", "section": "execution", "case_order": "source_desc"},
                   "tool_response": response}
        self.assertEqual(self.run_hook("mino_post_tool_use.py", payload).returncode, 0)
        payload["tool_input"]["section"] = "work_package"
        payload["tool_response"]["next_action"]["case_id"] = "C98"
        self.assertEqual(self.run_hook("mino_post_tool_use.py", payload).returncode, 0)
        self.post(self.continuation(state_token="another"))
        self.assertEqual(self.ledger()["next_units"], ["C98"])
        self.assertTrue(self.ledger()["blocked"])
        self.assertIn("deny", self.run_hook("mino_pre_tool_use.py", original).stdout)
        prompt = self.run_hook("mino_user_prompt_submit.py", {"session_id": "fixture-qa"})
        self.assertIn("agent_task_reconfigure", prompt.stdout)
        self.assertTrue(self.ledger()["awaiting_classification"])
        self.assertNotIn("block", self.run_hook("mino_stop_continue.py", {"session_id": "fixture-qa"}).stdout)

    def test_execute_only_does_not_quota_distinct_discovery_reads(self) -> None:
        guard._apply(self.hooks)
        guard.set_session(self.hooks, "fixture-qa", True, profile="execute-only", workflow_id="wf-1")
        base = {"session_id": "fixture-qa", "tool_name": "mcp__mino__cli_query"}
        for cmd in (["help"], ["schema", "sheets.cells-get"], ["sheets", "--help"]):
            self.assertEqual(self.run_hook("mino_pre_tool_use.py", {
                **base, "tool_input": {"plugin": "feishu", "command": cmd}}).stdout, "")
        self.assertEqual(self.run_hook("mino_pre_tool_use.py", {
            **base, "tool_input": {"plugin": "feishu", "command": ["sheets"], "options": {"help": True}}}).stdout, "")
        actual = {"plugin": "feishu", "command": ["sheets", "+cells-get"], "options": {"range": "A42:A42"}}
        self.assertEqual(self.run_hook("mino_pre_tool_use.py", {**base, "tool_input": actual}).stdout, "")

    def test_check_does_not_create_files(self) -> None:
        result = guard.inspect_guard(self.hooks)

        self.assertEqual(result["state"], "missing")
        self.assertFalse(self.hooks.exists())
        self.assertFalse(guard.default_script_path(self.hooks).exists())

    def test_apply_preserves_existing_hooks_and_is_idempotent(self) -> None:
        self.hooks.parent.mkdir(parents=True)
        original = {
            "description": "existing",
            "hooks": {
                "PreToolUse": [{"matcher": "^Bash$", "hooks": [{"type": "command", "command": "echo ok"}]}],
                "Stop": [{"hooks": [{"type": "command", "command": "echo stop"}]}],
            },
        }
        self.hooks.write_text(json.dumps(original), encoding="utf-8")

        first = guard._apply(self.hooks)
        second = guard._apply(self.hooks)
        payload = json.loads(self.hooks.read_text(encoding="utf-8"))

        self.assertTrue(first["changed"])
        self.assertFalse(second["changed"])
        self.assertTrue(first["trust_required"])
        self.assertEqual(first["activation"], "new_session_and_trust")
        self.assertIn("/hooks", first["next_step"])
        self.assertEqual(payload["description"], "existing")
        self.assertEqual(payload["hooks"]["PreToolUse"][0], original["hooks"]["PreToolUse"][0])
        self.assertIn("Stop", payload["hooks"])
        inspected = guard.inspect_guard(self.hooks)
        self.assertEqual(inspected["state"], "current")
        self.assertTrue(inspected["trust_required"])
        self.assertIn("/hooks", inspected["reason"])

    def test_guard_script_denies_ui_tools(self) -> None:
        guard._apply(self.hooks)
        script = guard.default_script_path(self.hooks)
        guard.set_session(self.hooks, "fixture-qa", True, profile="testing", workflow_id="wf-1")

        for tool_name in (
            "mcp__cua_repl__js",
            "mcp__codex_app__capture_screen_context",
        ):
            result = subprocess.run(
                [sys.executable, str(script)],
                input=json.dumps({"session_id": "fixture-qa", "tool_name": tool_name}),
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0)
            decision = json.loads(result.stdout)
            self.assertEqual(decision["hookSpecificOutput"]["permissionDecision"], "deny")
            self.assertIn("Mino Scout", decision["hookSpecificOutput"]["permissionDecisionReason"])

    def test_guard_script_denies_browser_automation_inside_node_repl(self) -> None:
        guard._apply(self.hooks)
        script = guard.default_script_path(self.hooks)
        guard.set_session(self.hooks, "fixture-qa", True, profile="testing", workflow_id="wf-1")

        result = subprocess.run(
            [sys.executable, str(script)],
            input=json.dumps({
                "session_id": "fixture-qa",
                "tool_name": "mcp__node_repl__js",
                "tool_input": {"code": "const { chromium } = await import('playwright');"},
            }),
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertEqual(result.returncode, 0)
        decision = json.loads(result.stdout)
        self.assertEqual(decision["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("Mino Scout", decision["hookSpecificOutput"]["permissionDecisionReason"])

    def test_guard_script_allows_ordinary_node_repl(self) -> None:
        guard._apply(self.hooks)
        guard.set_session(self.hooks, "fixture-qa", True, profile="testing", workflow_id="wf-1")
        result = subprocess.run(
            [sys.executable, str(guard.default_script_path(self.hooks))],
            input=json.dumps({
                "session_id": "fixture-qa",
                "tool_name": "mcp__node_repl__js",
                "tool_input": {"code": "const total = [1, 2, 3].reduce((a, b) => a + b, 0);"},
            }),
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")

    def test_guard_script_allows_unmatched_tool(self) -> None:
        guard._apply(self.hooks)
        result = subprocess.run(
            [sys.executable, str(guard.default_script_path(self.hooks))],
            input=json.dumps({"tool_name": "mcp__mino__agent_guide"}),
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")

    def test_remove_preserves_other_hooks(self) -> None:
        self.hooks.parent.mkdir(parents=True)
        self.hooks.write_text(json.dumps({"hooks": {"PreToolUse": []}}), encoding="utf-8")
        guard._apply(self.hooks)

        result = guard._remove(self.hooks)
        payload = json.loads(self.hooks.read_text(encoding="utf-8"))

        self.assertTrue(result["changed"])
        self.assertEqual(payload["hooks"]["PreToolUse"], [])
        self.assertFalse(guard.default_script_path(self.hooks).exists())

    EVENTS = ("PreToolUse", "PostToolUse", "UserPromptSubmit", "Stop",
              "PreCompact", "PostCompact", "SessionStart")

    def test_apply_installs_seven_events_and_runtime_dependencies(self) -> None:
        guard._apply(self.hooks)
        payload = json.loads(self.hooks.read_text(encoding="utf-8"))

        self.assertEqual(set(payload["hooks"]), set(self.EVENTS))
        names = {path.name for path in guard.default_script_paths(self.hooks).values()}
        self.assertEqual(names, {
            "mino_pre_tool_use.py", "mino_post_tool_use.py", "mino_user_prompt_submit.py",
            "mino_stop_continue.py", "mino_pre_compact.py", "mino_post_compact.py",
            "mino_session_start.py", "mino_continuation.py", "mino_receipts.py", "mino_dispatch.py",
            "mino_storage.py", "mino_context.py", "mino_limits.py", "mino_stop.py",
            "mino_binding.py", "mino_workflow.py",
            "mino_turns.py", "mino_events.py",
        })
        self.assertEqual(payload["hooks"]["SessionStart"][0]["matcher"], "^compact$")
        for name in names:
            self.assertTrue(self.hook(name).exists(), name)

    def test_partial_runtime_install_cannot_lose_an_active_dispatch(self):
        guard._apply(self.hooks)
        guard.set_session(self.hooks, "fixture", True, "testing", "workflow", "board")
        for module in guard.RUNTIME_FILES:
            self.hook(module).unlink()
            self.assertEqual(guard.inspect_guard(self.hooks)["state"], "outdated")
            for tool, args in (("case_run", {}), ("tool_invoke", {"name": "debug.case.execute"})):
                result = self.run_hook("mino_pre_tool_use.py", {"session_id": "fixture",
                    "tool_name": "mcp__mino__" + tool, "tool_input": args})
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"], "deny")
            guard._apply(self.hooks)
            self.assertEqual(guard.inspect_guard(self.hooks)["state"], "current")

    def test_remove_preserves_unrelated_hooks_for_every_event(self) -> None:
        self.hooks.parent.mkdir(parents=True)
        original = {
            "hooks": {
                event: [{"matcher": "^Bash$", "hooks": [{"type": "command", "command": f"echo {event}"}]}]
                for event in self.EVENTS
            }
        }
        self.hooks.write_text(json.dumps(original), encoding="utf-8")
        guard._apply(self.hooks)
        guard._remove(self.hooks)
        payload = json.loads(self.hooks.read_text(encoding="utf-8"))

        for event in self.EVENTS:
            self.assertEqual(payload["hooks"][event], original["hooks"][event], event)

    def test_post_tool_use_records_nested_continuation(self) -> None:
        guard._apply(self.hooks)

        result = self.post(self.continuation())

        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        ledger = self.ledger()
        self.assertEqual(ledger["workflow_id"], "wf-1")
        self.assertTrue(ledger["required"])
        self.assertEqual(ledger["next_action"], "run_full_manifest: P1")

    def test_post_tool_use_ignores_non_mino_tools(self) -> None:
        guard._apply(self.hooks)

        result = self.run_hook("mino_post_tool_use.py", {
            "session_id": "fixture-qa", "tool_name": "mcp__codex_app__list_projects",
            "tool_response": self.mcp_response(self.continuation()),
        })

        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        with self.assertRaises(FileNotFoundError):
            self.ledger()

    def test_user_prompt_submit_exposes_identity_and_detaches_when_active(self) -> None:
        guard._apply(self.hooks)
        silent = self.run_hook("mino_user_prompt_submit.py", {"session_id": "fixture-qa", "prompt": "可以测试了"})
        self.assertEqual(silent.stdout, "")

        self.post(self.continuation())
        active = self.run_hook("mino_user_prompt_submit.py", {"session_id": "fixture-qa", "prompt": "可以测试了"})

        context = json.loads(active.stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("wf-1", context)
        self.assertIn("CURRENT user request", context)
        self.assertTrue(self.ledger()["awaiting_classification"])

    def test_user_prompt_submit_uses_marker_when_no_ledger(self) -> None:
        guard._apply(self.hooks)
        guard.set_session(self.hooks, "fixture-qa", True, profile="execute-only", workflow_id="wf-marker")
        key = hashlib.sha256(b"fixture-qa").hexdigest()
        (self.hooks.parent / "hooks" / "mino-test-runs" / f"{key}.json").unlink()

        result = self.run_hook("mino_user_prompt_submit.py", {"session_id": "fixture-qa", "prompt": "补充一句"})

        context = json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("Mino routing review", context)
        self.assertIn("task switch takes precedence", context)
        self.assertEqual(self.ledger()["workflow_id"], "wf-marker")
        self.assertEqual(self.ledger()["session_id"], "fixture-qa")
        self.assertEqual(guard.set_session(self.hooks, "fixture-qa", True)["profile"], "execute-only")
        marker_path = self.hooks.parent / "hooks" / "mino-test-sessions" / f"{key}.json"
        self.assertEqual(json.loads(marker_path.read_text())["workflow_id"], "wf-marker")

    def test_stop_blocks_while_workflow_required(self) -> None:
        guard._apply(self.hooks)
        self.post(self.continuation())

        result = self.run_hook("mino_stop_continue.py", {"session_id": "fixture-qa", "stop_hook_active": False})

        decision = json.loads(result.stdout)
        self.assertEqual(decision["decision"], "block")
        self.assertIn("wf-1", decision["reason"])
        self.assertEqual(self.ledger()["continuations"], 1)

    def test_stop_continues_again_when_stop_hook_active(self) -> None:
        guard._apply(self.hooks)
        self.post(self.continuation())

        first = self.run_hook("mino_stop_continue.py", {"session_id": "fixture-qa", "stop_hook_active": True})

        decision = json.loads(first.stdout)
        self.assertEqual(decision["decision"], "block")
        self.assertIn("wf-1", decision["reason"])
        self.assertEqual(self.ledger()["continuations"], 1)

        second = self.run_hook("mino_stop_continue.py", {"session_id": "fixture-qa", "stop_hook_active": True})
        self.assertEqual(json.loads(second.stdout)["decision"], "block")
        self.assertEqual(self.ledger()["continuations"], 2)

    def test_stop_hook_active_still_obeys_stagnation_limit(self) -> None:
        guard._apply(self.hooks)
        self.post(self.continuation())

        for _ in range(guard_max := 2):
            self.run_hook("mino_stop_continue.py", {"session_id": "fixture-qa", "stop_hook_active": True})
        self.assertEqual(guard_max, 2)

        allowed = self.run_hook("mino_stop_continue.py", {"session_id": "fixture-qa", "stop_hook_active": True})
        self.assertEqual(allowed.returncode, 0)
        self.assertEqual(json.loads(allowed.stdout)["decision"], "block")

        again = self.ack_stop()
        self.assertEqual(again.returncode, 0)
        self.assertEqual(again.stdout, "", "limit notice must not repeat every stop")

    def test_terminal_stops_but_paused_and_blocked_require_checkpoint(self) -> None:
        guard._apply(self.hooks)
        cases = [
            {"terminal": True, "required": False, "delivery_status": "delivered"},
            {"paused": True, "required": False},
            {"blocked": True, "required": False, "reason": "need source"},
        ]
        for index, overrides in enumerate(cases):
            session = f"fixture-{index}"
            self.post(self.continuation(**overrides), session=session)
            result = self.run_hook("mino_stop_continue.py", {"session_id": session, "stop_hook_active": False})
            self.assertEqual(result.returncode, 0)
            if overrides.get("terminal"):
                self.assertEqual(result.stdout, "", overrides)
            else:
                self.assertEqual(json.loads(result.stdout)["decision"], "block")
                self.assertEqual(self.ack_stop(session=session).stdout, "")

    def test_stop_allows_without_ledger(self) -> None:
        guard._apply(self.hooks)

        result = self.run_hook("mino_stop_continue.py", {"session_id": "fixture-qa", "stop_hook_active": False})

        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")

    def test_stagnation_is_preserved_until_state_token_changes(self) -> None:
        guard._apply(self.hooks)
        self.post(self.continuation())

        self.run_hook("mino_stop_continue.py", {"session_id": "fixture-qa", "stop_hook_active": False})
        self.assertEqual(self.ledger()["stagnant_continuations"], 1)

        self.post(self.continuation())
        self.assertEqual(self.ledger()["stagnant_continuations"], 1, "unchanged token must not reset stagnation")

        self.run_hook("mino_stop_continue.py", {"session_id": "fixture-qa", "stop_hook_active": False})
        self.assertEqual(self.ledger()["stagnant_continuations"], 2)

        allowed = self.run_hook("mino_stop_continue.py", {"session_id": "fixture-qa", "stop_hook_active": False})
        self.assertEqual(allowed.returncode, 0)
        self.assertEqual(json.loads(allowed.stdout)["decision"], "block")

    def test_changed_state_token_resets_stagnation(self) -> None:
        guard._apply(self.hooks)
        self.post(self.continuation())
        self.run_hook("mino_stop_continue.py", {"session_id": "fixture-qa", "stop_hook_active": False})
        self.assertEqual(self.ledger()["stagnant_continuations"], 1)

        self.post(self.continuation(state_token="token-2", next_action="run_formal: C1"))

        self.assertEqual(self.ledger()["stagnant_continuations"], 0)

    def test_total_continuation_count_does_not_trigger_handoff(self) -> None:
        guard._apply(self.hooks)
        self.post(self.continuation())
        key = hashlib.sha256(b"fixture-qa").hexdigest()
        path = Path(self.temp.name) / "codex" / "hooks" / "mino-test-runs" / f"{key}.json"
        ledger = json.loads(path.read_text(encoding="utf-8"))
        ledger["continuations"] = 100
        path.write_text(json.dumps(ledger), encoding="utf-8")

        result = self.run_hook("mino_stop_continue.py", {"session_id": "fixture-qa", "stop_hook_active": False})

        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout)["decision"], "block")
        self.assertNotIn("mino_checkpoint", result.stdout)
        self.assertEqual(self.ledger()["continuations"], 101)

    def test_all_hooks_are_silent_without_state(self) -> None:
        guard._apply(self.hooks)
        for name in ("mino_post_tool_use.py", "mino_stop_continue.py"):
            result = self.run_hook(name, {"session_id": "fixture-qa"})
            self.assertEqual(result.returncode, 0, name)
            self.assertEqual(result.stdout, "", name)


    def prompt(self, text: str, session: str = "fixture-qa") -> subprocess.CompletedProcess:
        return self.run_hook("mino_user_prompt_submit.py", {"session_id": session, "prompt": text})

    def stop(self, session: str = "fixture-qa") -> subprocess.CompletedProcess:
        return self.run_hook("mino_stop_continue.py", {"session_id": session})

    def ack_stop(self, session: str = "fixture-qa") -> subprocess.CompletedProcess:
        checkpoint = self.ledger(session)["stop_checkpoint"]
        ack = {k: checkpoint[k] for k in ("checkpoint_id", "workflow_id", "state_token", "facts")}
        ack.update(final=False, summary={"actual_execution": "No new verified execution",
            "actual_writeback": "No new confirmed writeback", "remaining": "Original scope remains open",
            "unblock_condition": "Recover the recorded capability and explicitly resume"})
        return self.run_hook("mino_stop_continue.py", {"session_id": session,
            "last_assistant_message": json.dumps({"mino_checkpoint": ack})})

    def passive_post(self, envelope: dict) -> subprocess.CompletedProcess:
        return self.run_hook("mino_post_tool_use.py", {
            "session_id": "fixture-qa", "tool_name": "mcp__mino__agent_workflow_get",
            "tool_response": self.mcp_response(envelope),
        })

    def test_new_user_requests_release_guard_and_do_not_resume_old_task(self) -> None:
        guard._apply(self.hooks)
        for text in (
            "先不测试了，帮我修复产品代码中的接口错误", "Review the product code",
            "修复单元测试", "部署 Nexus 到生产", "暂停测试", "取消当前任务",
            "继续", "Run the existing test cases", "顺便看看接口",
        ):
            with self.subTest(text=text):
                self.post(self.continuation())
                result = self.prompt(text)
                self.assertEqual(result.returncode, 0)
                context = json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"]
                self.assertIn("Classify the CURRENT user request", context)
                self.assertNotIn("immediately continue", context)
                self.assertEqual(self.ledger()["workflow_id"], "wf-1")
                self.assertTrue(self.ledger()["required"], "server progress remains intact")
                self.assertTrue(self.ledger()["awaiting_classification"])
                self.assertEqual(self.stop().stdout, "")
                self.assertEqual(self.run_hook("mino_pre_tool_use.py", {
                    "session_id": "fixture-qa", "tool_name": "mcp__cua_repl__js"}).stdout, "")
                self.assertEqual(self.prompt("Now build the product").stdout, "")

    def test_detached_ledger_overrides_leftover_marker_for_all_hooks(self) -> None:
        guard._apply(self.hooks)
        self.post(self.continuation())
        key = hashlib.sha256(b"fixture-qa").hexdigest() + ".json"
        ledger_path = self.hooks.parent / "hooks" / "mino-test-runs" / key
        ledger = self.ledger()
        ledger.update(awaiting_classification=True, rate_limit={"retry_at": 10**12},
                      unknown_writes=[{"request_id": "keep-original"}])
        ledger_path.write_text(json.dumps(ledger))
        for tool in ("mcp__cua_repl__js", "mcp__mino__case_run", "exec_command"):
            result = self.run_hook("mino_pre_tool_use.py", {
                "session_id": "fixture-qa", "tool_name": tool,
                "tool_input": {"cmd": "curl http://127.0.0.1:50104/health"}})
            self.assertEqual(result.stdout, "", result.stderr)
        self.assertEqual(self.stop().stdout, "")
        self.passive_post(self.continuation(state_token="late-response"))
        self.assertTrue(self.ledger()["awaiting_classification"])
        self.assertEqual(self.ledger()["unknown_writes"], ledger["unknown_writes"])
        self.prompt("继续开发并验证手机钥匙实机接入")
        marker = self.hooks.parent / "hooks" / "mino-test-sessions" / key
        self.assertFalse(marker.exists(), "new message must remove even a detached leftover marker")

    def test_invalid_profile_or_workflow_marker_does_not_intercept(self) -> None:
        guard._apply(self.hooks)
        for changes in ({"profile": "development"}, {"profile": ""},
                        {"workflow_id": ""}, {"workflow_id": "other-workflow"}):
            with self.subTest(changes=changes):
                guard.set_session(self.hooks, "fixture-qa", True, profile="testing", workflow_id="wf-1")
                self.passive_post(self.continuation())
                key = hashlib.sha256(b"fixture-qa").hexdigest() + ".json"
                marker = self.hooks.parent / "hooks" / "mino-test-sessions" / key
                marker.write_text(json.dumps(dict(json.loads(marker.read_text()), **changes)))
                result = self.run_hook("mino_pre_tool_use.py", {
                    "session_id": "fixture-qa", "tool_name": "mcp__cua_repl__js"})
                self.assertEqual(result.stdout, "", result.stderr)
                self.assertEqual(self.stop().stdout, "")

    def test_development_device_validation_releases_testing_and_uses_normal_tools(self) -> None:
        guard._apply(self.hooks)
        for text in (
            "继续已授权的开发与实机验证，接入日产车控和手机钥匙",
            "修复 iOS 接口后用真机验证，截图检查 UI",
            "Debug Android integration with adb and test connectivity",
            "附件是旧测试任务记录，这轮只解释路由逻辑",
        ):
            with self.subTest(text=text):
                self.post(self.continuation())
                result = self.prompt(text)
                context = json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"]
                self.assertIn("Development-time real-device validation", context)
                self.assertIn("Attached documents", context)
                for tool, args in (
                    ("mcp__cua_repl__js", {"code": "await cua.getState()"}),
                    ("exec_command", {"cmd": "adb shell input tap 10 20"}),
                    ("mcp__node_repl__js", {"code": "import('playwright')"}),
                ):
                    result = self.run_hook("mino_pre_tool_use.py", {
                        "session_id": "fixture-qa", "tool_name": tool, "tool_input": args})
                    self.assertEqual(result.stdout, "", result.stderr)
                self.assertEqual(self.stop().stdout, "")
                self.passive_post(self.continuation(state_token="late-device-response"))
                self.assertTrue(self.ledger()["awaiting_classification"])

    def test_explicit_deactivation_overrides_required_ledger(self) -> None:
        guard._apply(self.hooks)
        self.post(self.continuation())
        guard.set_session(self.hooks, "fixture-qa", False)
        self.assertTrue(self.ledger()["required"])
        self.assertTrue(self.ledger()["awaiting_classification"])
        self.assertEqual(self.stop().stdout, "")
        self.assertEqual(self.prompt("Build the product").stdout, "")

    def test_read_only_diagnostics_never_activate_testing(self) -> None:
        guard._apply(self.hooks)
        self.passive_post(self.continuation())
        key = hashlib.sha256(b"fixture-qa").hexdigest()
        self.assertFalse((self.hooks.parent / "hooks" / "mino-test-runs" / f"{key}.json").exists())
        self.assertEqual(self.stop().stdout, "")
        self.assertEqual(self.prompt("Develop the product").stdout, "")
        self.assertEqual(self.run_hook("mino_pre_tool_use.py", {
            "session_id": "fixture-qa", "tool_name": "mcp__cua_repl__js"}).stdout, "")

    def test_stale_mcp_response_after_task_switch_does_not_reactivate(self) -> None:
        guard._apply(self.hooks)
        self.post(self.continuation())
        self.prompt("Develop the product")
        self.passive_post(self.continuation(state_token="late-response"))
        self.assertTrue(self.ledger()["awaiting_classification"])
        self.assertEqual(self.stop().stdout, "")

    def test_explicit_resume_restores_execute_only_bindings(self) -> None:
        guard._apply(self.hooks)
        guard.set_session(self.hooks, "fixture-qa", True, profile="execute-only", workflow_id="wf-1")
        self.post(self.continuation())
        ledger = self.ledger()
        ledger.update(execution_checkpoint=True, execution_query={"case_order": "source_desc"})
        key = hashlib.sha256(b"fixture-qa").hexdigest()
        path = self.hooks.parent / "hooks" / "mino-test-runs" / f"{key}.json"
        path.write_text(json.dumps(ledger))
        self.prompt("Continue the existing tests")
        resumed = guard.set_session(self.hooks, "fixture-qa", True)
        self.assertEqual(resumed["profile"], "execute-only")
        self.assertFalse(self.ledger()["awaiting_classification"])
        self.assertEqual(self.ledger()["execution_query"], {"case_order": "source_desc"})
        self.assertIn("deny", self.run_hook("mino_pre_tool_use.py", {
            "session_id": "fixture-qa", "tool_name": "mcp__mino__agent_workflow_init"}).stdout)
        decision = json.loads(self.stop().stdout)
        self.assertEqual(decision["decision"], "block")
        self.assertIn("source_desc", decision["reason"])

    def test_bound_workflow_is_not_replaced_by_unrelated_response(self) -> None:
        guard._apply(self.hooks)
        self.post(self.continuation())
        self.passive_post(self.continuation(workflow_id="other-workflow", state_token="other"))
        self.assertEqual(self.ledger()["workflow_id"], "wf-1")
        self.assertEqual(self.ledger()["state_token"], "token-1")

    def test_detached_workflow_is_not_replaced_by_passive_diagnostics(self) -> None:
        guard._apply(self.hooks)
        self.post(self.continuation())
        self.prompt("Develop the product")
        self.passive_post(self.continuation(workflow_id="other-workflow", state_token="other"))
        self.assertEqual(self.ledger()["workflow_id"], "wf-1")
        self.assertEqual(self.ledger()["state_token"], "token-1")
        self.assertTrue(self.ledger()["awaiting_classification"])
        self.assertEqual(self.stop().stdout, "")
        resumed = guard.set_session(self.hooks, "fixture-qa", True)
        self.assertEqual(resumed["profile"], "testing")
        self.assertIn("wf-1", json.loads(self.stop().stdout)["reason"])

    def test_switching_workflow_requires_explicit_profile_and_preserves_old_state(self) -> None:
        guard._apply(self.hooks)
        guard.set_session(self.hooks, "fixture-qa", True, profile="execute-only", workflow_id="wf-1")
        self.passive_post(self.continuation())
        before = self.ledger()
        with self.assertRaisesRegex(ValueError, "explicit --profile"):
            guard.set_session(self.hooks, "fixture-qa", True, workflow_id="wf-2")
        self.assertEqual(self.ledger(), before)
        self.assertIn("deny", self.run_hook("mino_pre_tool_use.py", {
            "session_id": "fixture-qa", "tool_name": "mcp__mino__agent_workflow_init"}).stdout)

    def test_new_test_task_requires_explicit_new_binding(self) -> None:
        guard._apply(self.hooks)
        self.post(self.continuation())
        self.prompt("Test a different requirement")
        guard.set_session(self.hooks, "fixture-qa", True, profile="testing", workflow_id="wf-2")
        self.passive_post(self.continuation(workflow_id="wf-1"))
        self.assertEqual(self.ledger()["workflow_id"], "wf-2")
        self.assertFalse(self.ledger()["required"])
        self.passive_post(self.continuation(workflow_id="wf-2", state_token="new"))
        self.assertEqual(json.loads(self.stop().stdout)["decision"], "block")

    def test_expired_marker_cannot_block_stop_or_reactivate_from_mcp(self) -> None:
        guard._apply(self.hooks)
        self.post(self.continuation())
        key = hashlib.sha256(b"fixture-qa").hexdigest()
        path = self.hooks.parent / "hooks" / "mino-test-sessions" / f"{key}.json"
        marker = json.loads(path.read_text())
        marker["expires_at"] = 0
        path.write_text(json.dumps(marker))
        self.assertEqual(self.stop().stdout, "")
        self.passive_post(self.continuation())
        self.assertTrue(self.ledger()["awaiting_classification"])
        self.assertEqual(self.stop().stdout, "")

    def test_session_binding_cli_roundtrip(self) -> None:
        guard._apply(self.hooks)
        self.assertEqual(guard.main(["--path", str(self.hooks), "--activate-session", "fixture-qa",
                                     "--profile", "testing", "--workflow-id", "wf-cli"]), 0)
        self.assertEqual(self.ledger()["workflow_id"], "wf-cli")
        self.assertEqual(guard.main(["--path", str(self.hooks), "--deactivate-session", "fixture-qa"]), 0)
        self.assertTrue(self.ledger()["awaiting_classification"])
        self.assertEqual(self.stop().stdout, "")

    def test_default_path_respects_codex_home(self) -> None:
        codex_home = Path(self.temp.name) / "home"
        with mock.patch.dict(os.environ, {"CODEX_HOME": str(codex_home)}, clear=False):
            self.assertEqual(guard.default_hooks_path(), codex_home / "hooks.json")


if __name__ == "__main__":
    unittest.main()
