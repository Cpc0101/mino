from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import agent_context
import check_updates
import install_codex_guard as guard


class AgentContextTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.hooks = self.root / "hooks.json"
        guard._apply(self.hooks)
        guard.set_session(self.hooks, "fixture", True, "testing", "wf", "owner")
        self.base = guard.default_script_path(self.hooks).parent
        self.path = self.base / "mino-test-runs" / (guard._STATE.session_key("fixture") + ".json")

    def hook(self, tool, args, response):
        result = subprocess.run([sys.executable, str(self.base / "mino_post_tool_use.py")],
            input=json.dumps({"session_id": "fixture", "tool_name": tool,
                              "tool_input": args, "tool_response": response}),
            capture_output=True, text=True, check=True)
        return result

    def data(self):
        return {"workflow_id": "wf", "case_id": "OPS-006", "stage": "debug",
                "next_action": "verify renamed zone", "facts_hash": "same-semantic-facts",
                "evidence_refs": ["scout:original-session:event:24"], "counts": {"debugged": 1}}

    def test_checkpoint_recovery_keeps_unknown_writes_and_blocks_identical_probe(self):
        ledger = json.loads(self.path.read_text())
        ledger["unknown_writes"] = ["original-write"]
        self.path.write_text(json.dumps(ledger))
        for retry in (False, False, False):
            result = agent_context.checkpoint(self.base, "fixture", self.data())
            self.assertEqual(result["retry_same_probe"], retry)
        snapshot = guard._STATE.compact_agent_context("fixture", self.base)
        self.assertEqual(snapshot["checkpoint"]["unknown_writes"], ["original-write"])
        self.assertEqual(snapshot["checkpoint"]["agent_work"]["case_id"], "OPS-006")
        self.assertEqual(snapshot["metrics"]["agent_progress_count"], 1)
        self.assertEqual(snapshot["business_verdict"], "not_evaluated")
        with self.assertRaises(ValueError):
            agent_context.checkpoint(self.base, "fixture", {**self.data(), "workflow_id": "foreign"})
        guard.set_session(self.hooks, "fixture", False)
        self.assertFalse(guard._STATE.compact_agent_context("fixture", self.base)["active"])

    def test_all_tool_costs_count_and_only_owned_scout_dispatch_is_recorded(self):
        self.hook("functions.exec_command", {"cmd": "echo hello"}, {"output": "hello", "exit_code": 0})
        self.hook("mcp__mino__debug_case_execute",
                  {"agent_task_id": "foreign", "client_request_id": "bad", "code": "secret"},
                  {"ok": True})
        self.assertNotIn("first_dispatch_at", json.loads(self.path.read_text()))
        self.hook("mcp__mino__debug_case_execute",
                  {"agent_task_id": "owner", "client_request_id": "original", "code": "secret"},
                  {"ok": True})
        ledger = json.loads(self.path.read_text())
        self.assertEqual(ledger["tool_calls"], 3)
        self.assertIn("first_dispatch_at", ledger)
        self.assertNotIn("secret", json.dumps(ledger))
        self.assertEqual(ledger["last_agent_observation"]["identities"]["client_request_id"], "original")

    def test_unconfirmed_transport_never_counts_as_dispatch(self):
        for index, response in enumerate((None, {}, "timeout", {"isError": False},
                {"isError": False, "content": [{"type": "text", "text": "{}"}]},
                {"ok": False, "error": "timeout", "data": {"ok": True}})):
            self.hook("mcp__mino__debug_case_execute", {
                "agent_task_id": "owner", "client_request_id": str(index), "code": "private code"}, response)
        ledger = json.loads(self.path.read_text())
        self.assertNotIn("first_dispatch_at", ledger)
        self.assertTrue(all(row["state"] == "unknown" for row in ledger["agent_dispatches"]))
        self.assertNotIn("private code", json.dumps(ledger))
        self.assertFalse(agent_context.checkpoint(self.base, "fixture", self.data())["retry_same_probe"])

    def test_wait_terminal_and_restart_retain_original_request(self):
        self.hook("mcp__mino__case_run", {"agent_task_id": "owner", "client_request_id": "original",
                  "commit_sha": "fixed"}, {"ok": True, "data": {
                  "task_id": "run", "execution_pending": True, "version": "v1"}})
        self.hook("mcp__mino__task_wait", {"task_id": "other"},
                  {"task_id": "other", "execution_pending": False})
        self.assertEqual(json.loads(self.path.read_text())["agent_dispatches"][0]["state"], "waiting")
        args = [sys.executable, str(SCRIPTS / "agent_context.py"), "--session-id", "fixture",
                "--hooks-path", str(self.hooks), "get"]
        snapshot = json.loads(subprocess.run(args, capture_output=True, text=True, check=True).stdout)
        self.assertEqual(snapshot["checkpoint"]["agent_dispatches"][0]["request"]["commit_sha"], "fixed")
        self.hook("mcp__mino__task_wait", {"task_id": "run", "after_version": "v1"},
                  {"task_id": "run", "execution_pending": False, "version": "v2"})
        self.hook("mcp__mino__case_run", {"client_request_id": "original"}, {"error": "timeout"})
        row = json.loads(self.path.read_text())["agent_dispatches"][0]
        self.assertEqual(row["state"], "terminal")
        self.assertEqual(row["receipt"]["version"], "v2")
        self.assertEqual(row["request"]["commit_sha"], "fixed")
        self.assertEqual(guard._STATE.compact_agent_context("fixture", self.base)["business_verdict"], "not_evaluated")

    def test_unresolved_dispatches_are_bounded_without_eviction(self):
        for index in range(33):
            self.hook("mcp__mino__debug_case_execute", {"client_request_id": str(index)}, None)
        ledger = json.loads(self.path.read_text())
        self.assertEqual(len(ledger["agent_dispatches"]), 32)
        self.assertTrue(ledger["agent_dispatch_capacity_exhausted"])
        self.assertEqual(ledger["agent_dispatches"][0]["request"]["client_request_id"], "0")

    def test_full_dispatch_ledger_denies_new_dispatch_but_allows_receipt_lookup(self):
        for index in range(32):
            self.hook("mcp__mino__debug_case_execute", {"session_id": f"debug-{index}",
                      "client_request_id": str(index)}, None)
        denied = self.pre("mcp__mino__case_run", {"client_request_id": "new"})
        self.assertEqual(denied["permissionDecision"], "deny")
        self.assertIn("ledger is full", denied["permissionDecisionReason"])
        self.assertNotIn("permissionDecision", self.pre("mcp__mino__task_admission", {"client_request_id": "old"}))

    def pre(self, tool, args):
        result = subprocess.run([sys.executable, str(self.base / "mino_pre_tool_use.py")],
            input=json.dumps({"session_id": "fixture", "tool_name": tool, "tool_input": args}),
            capture_output=True, text=True, check=True)
        return json.loads(result.stdout).get("hookSpecificOutput", {}) if result.stdout else {}

    def test_unknown_debug_write_fences_scope_but_allows_receipt_reads_and_local_edits(self):
        args = {"session_id": "debug-1", "client_request_id": "original", "code": "app.tap()"}
        self.hook("mcp__mino__debug_case_execute", args, None)
        view = guard._STATE.compact_agent_context("fixture", self.base)
        self.assertEqual(view["recovery_actions"][0]["arguments"], {
            "session_id": "debug-1", "client_request_id": "original"})
        for tool, params in (("debug_case_execute", {**args, "client_request_id": "replacement"}),
                ("debug_case_reset", {"session_id": "debug-1", "client_request_id": "reset"}),
                ("case_run", {"client_request_id": "replacement"})):
            decision = self.pre("mcp__mino__" + tool, params)
            self.assertEqual(decision.get("permissionDecision"), "deny")
            self.assertIn("original", decision["permissionDecisionReason"])
        for tool, params in (("mcp__mino__debug_case_status", args),
                ("mcp__mino__session_events", {"session_id": "debug-1", "from_seq": 1}),
                ("functions.exec_command", {"cmd": "echo edit"}),
                ("mcp__mino__debug_case_execute", {**args, "session_id": "independent"})):
            self.assertNotEqual(self.pre(tool, params).get("permissionDecision"), "deny")

    def test_parallel_formal_dispatches_are_fenced_by_request_and_case_scope(self):
        self.hook("mcp__mino__case_run", {"agent_task_id": "owner", "client_request_id": "run-a",
                  "script_targets": [{"requirement_id": "REQ-1", "case_ids": ["CASE-1"]}]}, None)
        missing_id = self.pre("mcp__mino__case_run", {"script_targets": []})
        self.assertEqual(missing_id["permissionDecision"], "deny")
        self.assertIn("client_request_id", missing_id["permissionDecisionReason"])
        disjoint = self.pre("mcp__mino__case_run", {"client_request_id": "run-b",
                  "script_targets": [{"requirement_id": "REQ-1", "case_ids": ["CASE-2"]}]})
        self.assertNotEqual(disjoint.get("permissionDecision"), "deny")
        overlap = self.pre("mcp__mino__case_run", {"client_request_id": "run-c",
                  "script_targets": [{"requirement_id": "REQ-1", "case_ids": ["CASE-1"]}]})
        self.assertEqual(overlap["permissionDecision"], "deny")

    def test_debug_unknown_resolves_only_matching_command_and_preserves_terminal(self):
        args = {"session_id": "debug-1", "client_request_id": "original"}
        self.hook("mcp__mino__debug_case_execute", args, {"error": "transport_timeout"})
        for response in ({"ok": True, "data": {"task_id": "run", "session_id": "debug-1", "command": None}},
                {"ok": True, "data": {"task_id": "run", "session_id": "other", "command": {
                    "request_id": "original", "state": "completed"}}},
                {"ok": True, "data": {"task_id": "run", "session_id": "debug-1", "command": {
                    "request_id": "different", "state": "completed"}}}):
            self.hook("mcp__mino__debug_case_status", args, response)
            self.assertEqual(json.loads(self.path.read_text())["agent_dispatches"][0]["state"], "unknown")
        for command_state, expected in (("queued", "waiting"), ("running", "waiting"),
                                       ("completed", "terminal"), ("queued", "terminal")):
            self.hook("mcp__mino__debug_case_wait", args, {"ok": True, "data": {
                "task_id": "run", "session_id": "debug-1", "next_version": 3,
                "command": {"request_id": "original", "state": command_state,
                            "result": {"status": "failed", "stdout": "private-output"}}}})
            row = json.loads(self.path.read_text())["agent_dispatches"][0]
            self.assertEqual(row["state"], expected)
            self.assertNotIn("private-output", json.dumps(row))
        self.assertNotEqual(self.pre("mcp__mino__debug_case_execute", args).get("permissionDecision"), "deny")
        self.assertEqual(guard._STATE.compact_agent_context("fixture", self.base)["recovery_actions"], [])

    def test_late_formal_receipts_do_not_reopen_a_finished_run(self):
        run = {"task_id": "run-A", "version": "waiting-version", "execution_pending": True,
               "status": "queued", "waiting_resources": [{"reason_code": "device_busy"}]}
        request = {"agent_task_id": "owner", "client_request_id": "original"}
        self.hook("mcp__mino__case_run", request, {"ok": True, "data": run})
        self.hook("mcp__mino__task_snapshot", {"task_id": "run-A"}, {**run,
                  "execution_pending": False, "version": "final-version", "status": "completed", "waiting_resources": []})
        for name, args in (("task_wait", {"task_id": "run-A"}), ("case_run", request)):
            self.hook("mcp__mino__" + name, args, {"ok": True, "data": run})
            ledger = json.loads(self.path.read_text())
            self.assertFalse(ledger["waiting_for_task"], name)
            self.assertNotIn("resource_wait", ledger, name)
            self.assertEqual(ledger["waiting_version"], "final-version")
            self.assertEqual(ledger["agent_dispatches"][0]["receipt"]["version"], "final-version")

    def test_malformed_pending_flag_does_not_end_original_wait(self):
        self.hook("mcp__mino__case_run", {"agent_task_id": "owner", "client_request_id": "original"},
                  {"ok": True, "data": {"task_id": "run-A", "version": "v1", "execution_pending": True}})
        self.hook("mcp__mino__task_wait", {"task_id": "run-A"},
                  {"task_id": "run-A", "version": "bad", "execution_pending": "false"})
        ledger = json.loads(self.path.read_text())
        self.assertTrue(ledger["waiting_for_task"])
        self.assertEqual(ledger["waiting_version"], "v1")

    def test_conflicting_late_dispatch_cannot_replace_admitted_task_id(self):
        args = {"agent_task_id": "owner", "client_request_id": "same-request"}
        for task in ("run-original", "run-other"):
            self.hook("mcp__mino__case_run", args, {"ok": True, "data": {
                "request_id": "same-request", "task_id": task, "version": task, "execution_pending": True}})
        row = json.loads(self.path.read_text())["agent_dispatches"][0]
        self.assertEqual(row["receipt"]["task_id"], "run-original")
        self.assertTrue(row["receipt_mismatch"])

    def test_conflicting_dispatch_cannot_complete_another_admitted_runs_wait(self):
        def admission(request, task, pending):
            self.hook("mcp__mino__case_run", {"agent_task_id": "owner", "client_request_id": request},
                {"ok": True, "data": {"request_id": request, "task_id": task, "version": "v-" + str(pending),
                 "execution_pending": pending}})
        admission("first", "A", False)
        admission("second", "B", True)
        admission("first", "B", False)
        ledger = json.loads(self.path.read_text())
        self.assertEqual((ledger["waiting_task_id"], ledger["waiting_for_task"]), ("B", True))
        self.assertEqual(ledger["waiting_version"], "v-True")

    def test_task_snapshot_cannot_complete_an_individual_debug_command(self):
        args = {"session_id": "debug", "client_request_id": "one-fragment"}
        self.hook("mcp__mino__debug_case_execute", args, {"ok": True, "data": {"task_id": "debug-run",
                  "session_id": "debug", "command": {"request_id": "one-fragment", "state": "running"}}})
        self.hook("mcp__mino__task_snapshot", {"task_id": "debug-run"},
                  {"task_id": "debug-run", "execution_pending": False, "version": "summary"})
        row = json.loads(self.path.read_text())["agent_dispatches"][0]
        self.assertEqual(row["state"], "waiting")
        self.assertEqual(row["receipt"]["command_state"], "running")

    def test_debug_receipt_preserves_command_and_cursor_when_replies_arrive_late(self):
        args = {"session_id": "debug-1", "client_request_id": "original"}
        self.hook("mcp__mino__debug_case_execute", args, {"error": "transport_timeout"})
        def reply(state, version):
            self.hook("mcp__mino__debug_case_wait", args, {"ok": True, "data": {
                "task_id": "run-debug", "session_id": "debug-1", "next_version": version,
                "command": {"request_id": "original", "state": state}}})
            return json.loads(self.path.read_text())["agent_dispatches"][0]["receipt"]
        reply("running", 4)
        self.assertEqual(reply("queued", 2)["command_state"], "running")
        reply("completed", 5)
        final = reply("running", 3)
        self.assertEqual((final["command_state"], final["next_version"]), ("completed", 5))

    def test_foreign_dispatch_receipt_does_not_confirm_original_write(self):
        self.hook("mcp__mino__debug_case_execute", {
            "session_id": "debug-1", "client_request_id": "original"},
            {"ok": True, "session_id": "foreign", "client_request_id": "different"})
        ledger = json.loads(self.path.read_text())
        self.assertNotIn("first_dispatch_at", ledger)
        self.assertEqual(ledger["agent_dispatches"][0]["state"], "unknown")
        self.assertTrue(ledger["agent_dispatches"][0]["receipt_mismatch"])

    def test_repeated_semantic_facts_without_unknown_write_stop_third_probe(self):
        results = [agent_context.checkpoint(self.base, "fixture", self.data()) for _ in range(3)]
        self.assertEqual([row["retry_same_probe"] for row in results], [True, True, False])
        changed = {**self.data(), "facts_hash": "editor-opened"}
        self.assertTrue(agent_context.checkpoint(self.base, "fixture", changed)["retry_same_probe"])

    def test_failed_dispatch_is_not_first_action_and_task_switch_hides_checkpoint(self):
        self.hook("mcp__mino__debug_case_execute", {"agent_task_id": "owner", "client_request_id": "failed"},
                  {"ok": False, "error": "admission_failed"})
        self.assertNotIn("first_dispatch_at", json.loads(self.path.read_text()))
        agent_context.checkpoint(self.base, "fixture", self.data())
        guard.set_session(self.hooks, "fixture", False)
        result = subprocess.run([sys.executable, str(SCRIPTS / "agent_context.py"),
            "--session-id", "fixture", "--hooks-path", str(self.hooks), "get"],
            capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(result.stdout), {"active": False, "session_id": "fixture"})

    def test_cli_checkpoint_roundtrip_and_oversized_payload_rejected(self):
        file = self.root / "checkpoint.json"
        file.write_text(json.dumps(self.data()))
        args = [sys.executable, str(SCRIPTS / "agent_context.py"), "--session-id", "fixture",
                "--hooks-path", str(self.hooks), "checkpoint", "--file", str(file)]
        result = subprocess.run(args, capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(result.stdout)["checkpoint"]["case_id"], "OPS-006")
        file.write_text(" " * 8193)
        self.assertEqual(subprocess.run(args, capture_output=True, text=True).returncode, 1)

    def test_watchdog_does_not_cancel_or_block_pending_wait(self):
        state = guard._STATE
        with mock.patch.object(state.time, "time", return_value=1000):
            self.assertIn("startup delayed", state.agent_watchdog_note({"budget_started_at": 800}))
            self.assertIn("no-progress", state.agent_watchdog_note({"budget_started_at": 600}))
            self.assertEqual(state.agent_watchdog_note({
                "budget_started_at": 600, "waiting_for_task": True, "first_dispatch_at": 650}), "")

    def test_verified_ui_path_requires_native_control_and_state_transition_evidence(self):
        path = {"source_ref": "locked:OPS-006:S1", "steps": [{
            "screen": "template editor", "container": "zone 1", "control": "rename icon",
            "expected_transition": "name editor opens", "status": "verified",
        }]}
        with self.assertRaises(ValueError):
            agent_context.validate_ui_path(path)
        path["steps"][0].update(unique=True, observation_ref="scout:event:1", transition_ref="scout:event:2")
        agent_context.validate_ui_path(path)
        data = self.data()
        data["ui_path"] = path
        agent_context.checkpoint(self.base, "fixture", data)
        path["steps"][0]["unique"] = False
        with self.assertRaises(ValueError):
            agent_context.checkpoint(self.base, "fixture", data)

    def test_readiness_only_never_calls_remote_update_discovery(self):
        with mock.patch.object(check_updates.shutil, "which", return_value="fixture-scout"), \
             mock.patch.object(check_updates, "_scout_status_version", return_value="1.2.3"), \
             mock.patch.object(check_updates, "_check_routing_policy", return_value={"state": "current"}), \
             mock.patch.object(check_updates, "_check_codex_guard", return_value={"state": "current"}), \
             mock.patch.object(check_updates, "_fetch_latest_skill_version", side_effect=AssertionError), \
             mock.patch.object(check_updates, "_check_scout", side_effect=AssertionError):
            result = check_updates.readiness_checks(1)
        self.assertEqual(result["maintenance"], "not_checked")
        self.assertEqual(result["mcp"], "not_checked")
        self.assertFalse(result["execution_ready"])

    def test_cached_schema_can_be_read_without_new_tool_search(self):
        self.hook("mcp__mino__tool_search", {"name": "case_run"},
                  {"ok": True, "schema_hash": "fixed-schema", "data": {"parameters": {}}})
        view = guard._STATE.compact_agent_context("fixture", self.base)
        identity = view["completed_discovery"][0]
        result = subprocess.run([sys.executable, str(SCRIPTS / "agent_context.py"),
            "--session-id", "fixture", "--hooks-path", str(self.hooks),
            "cache", "--identity", identity], check=True, text=True, capture_output=True)
        self.assertEqual(json.loads(result.stdout)["result"]["schema_hash"], "fixed-schema")

    def test_rate_limit_cooldown_blocked_receipt_and_task_switch(self):
        for index in range(3):
            self.hook('mcp__mino__cli_query', {'agent_task_id': 'owner'}, {'isError': True,
                'content': [{'type': 'text', 'text': json.dumps({'ok': False, 'code': 'rate_limited',
                    'data': {'detail': {'retry_after': 7}}})}]})
        ledger = json.loads(self.path.read_text())
        self.assertEqual(ledger['rate_limit']['retry_after'], 7)
        self.assertEqual(ledger['rate_limit']['status'], 'blocked')
        self.assertEqual(self.pre('mcp__mino__cli_query', {})['permissionDecision'], 'deny')
        self.assertNotIn('permissionDecision', self.pre('functions.exec_command', {'cmd': 'echo local'}))
        with mock.patch.object(guard._STATE, 'marker_active', return_value=True):
            allowed, note = guard._STATE.stop_allowed(ledger)
        self.assertTrue(allowed)
        self.assertIn('blocked receipt', note)
        guard.set_session(self.hooks, 'fixture', False)
        self.assertNotIn('permissionDecision', self.pre('mcp__mino__cli_query', {}))
        self.assertFalse(guard._STATE.compact_agent_context('fixture', self.base)['active'])

    def test_transport_429_fallback_backoff_and_success_reset(self):
        state = guard._STATE
        self.assertEqual(state.rate_limit_response('exceeded retry limit, last status: 429 Too Many Requests')['hint_source'], 'fallback')
        self.hook('mcp__mino__cli_query', {}, 'exceeded retry limit, last status: 429 Too Many Requests')
        self.assertEqual(json.loads(self.path.read_text())['rate_limit']['retry_after'], 2)
        self.hook('mcp__mino__cli_query', {}, {'ok': True, 'data': {'complete': True}})
        self.assertNotIn('rate_limit', json.loads(self.path.read_text()))

    def test_pre_dispatch_rejection_releases_only_confirmed_write_and_auth_cooldown(self):
        response = {"isError": True, "content": [{"type": "text", "text": json.dumps({
            "ok": False, "reason_code": "mcp_auth_unavailable", "operation_started": False,
            "retry_after": 9})}]}
        self.hook("mcp__mino__case_run", {"agent_task_id": "owner", "client_request_id": "auth-retry"}, response)
        ledger = json.loads(self.path.read_text())
        row = ledger["agent_dispatches"][0]
        self.assertEqual(row["state"], "rejected")
        self.assertEqual(row["rejection_code"], "mcp_auth_unavailable")
        self.assertEqual(ledger["rate_limit"]["reason_code"], "mcp_auth_unavailable")
        self.assertEqual(ledger["rate_limit"]["retry_after"], 9)
        self.assertEqual(self.pre("mcp__mino__case_run", {"client_request_id": "next"})["permissionDecision"], "deny")

    def test_rejection_parser_requires_pre_dispatch_signal(self):
        state = guard._STATE
        self.assertEqual(state.dispatch_rejection({"status_code": 400}), "")
        self.assertEqual(state.dispatch_rejection({"status_code": 503, "operation_started": False}),
                         "operation_not_started")
        self.assertEqual(state.dispatch_rejection({"code": "tool_schema_changed"}), "tool_schema_changed")
        self.assertEqual(state.dispatch_rejection({"reason_code": "mcp_overloaded"}), "mcp_overloaded")
        self.assertEqual(state.dispatch_rejection({"operation_started": True, "code": "mcp_overloaded"}), "")

    def test_lost_create_response_recovers_only_from_matching_admission(self):
        fixture = os.environ.get("MINO_RECOVERY_FIXTURE")
        if fixture:
            data = json.loads(Path(fixture).read_text())
            args, response, receipt = data["payload"], data["mcp"], data["receipt"]
        else:
            args = {"agent_task_id": "owner", "client_request_id": "lost-request"}
            receipt = {"request_id": "lost-request", "run_id": "run", "task_id": "run",
                       "admission_state": "accepted"}
            response = {"ok": True, "data": receipt}
        request = args["client_request_id"]
        guard.set_session(self.hooks, "fixture", False)
        guard.set_session(self.hooks, "fixture", True, "testing", "recovery-workflow", args["agent_task_id"])
        self.assertNotEqual(self.pre("mcp__mino__case_run", args).get("permissionDecision"), "deny")
        # No PostToolUse for the original write. Only read-only lookups follow.
        query = {"request_id": request}
        def action():
            view = guard._STATE.compact_agent_context("fixture", self.base)
            self.assertEqual(view["business_verdict"], "not_evaluated")
            self.assertEqual(len(view["recovery_actions"]), 1)
            result = view["recovery_actions"][0]
            self.assertTrue(result["read_only"])
            self.assertFalse(result["replay_allowed"])
            return result

        for failure in ({"isError": True, "detail": "run_request_not_found"},
                        {"ok": False, "data": receipt}, None,
                        *({"ok": True, "data": {**receipt, **conflict}} for conflict in (
                            {"task_id": "foreign"}, {"client_request_id": "foreign"},
                            {"admission_state": "unknown"}, {"request_id": "foreign"},
                            {"agent_task_id": "foreign"}))):
            self.hook("mcp__mino__task_admission", query, failure)
            self.assertEqual(action()["tool"], "task_admission")
            self.assertEqual(self.pre("mcp__mino__case_run", args).get("permissionDecision"), "deny")

        self.hook("mcp__mino__task_admission", query, response)
        task = receipt["run_id"]
        self.assertEqual(action()["arguments"], {"task_id": task, "view": "summary"})
        self.hook("mcp__mino__task_get", {"task_id": task}, {"isError": True, "status": 404})
        self.hook("mcp__mino__task_admission", query, {"ok": True, "data": {
            "request_id": request, "run_id": "other"}})
        self.assertEqual(action()["arguments"], {"task_id": task, "view": "summary"})
        self.assertEqual(action()["state"], "accepted")

    def test_mismatched_task_aliases_never_change_wait_or_terminal_version(self):
        args = {"agent_task_id": "owner", "client_request_id": "request"}
        task = {"task_id": "A", "execution_pending": True, "version": "v1"}
        self.hook("mcp__mino__case_run", args, {"ok": True, "data": task})
        final = {**task, "execution_pending": False, "version": "final"}
        self.hook("mcp__mino__task_snapshot", {"task_id": "A"}, {**final, "run_id": "B"})
        self.assertTrue(json.loads(self.path.read_text())["waiting_for_task"])
        self.hook("mcp__mino__task_snapshot", {"task_id": "A"}, final)
        self.hook("mcp__mino__case_run", args, {"ok": True, "data": {**final, "version": "late"}})
        ledger = json.loads(self.path.read_text())
        self.assertEqual(ledger["waiting_version"], "final")
        self.assertEqual(ledger["agent_dispatches"][0]["receipt"]["version"], "final")

    def test_direct_case_run_contract_allows_recovery_and_followup_task_views(self):
        fixture = Path(os.environ.get("MINO_CASE_RUN_CONTRACT_FIXTURE")
                       or Path(__file__).with_name("fixtures") / "nexus_case_run.json")
        response = json.loads(fixture.read_text())
        body = json.loads(response["content"][0]["text"])
        original = body["data"]
        owner = body["agent_task_id"]
        guard.set_session(self.hooks, "fixture", False)
        guard.set_session(self.hooks, "fixture", True, "testing", "contract-workflow", owner)
        task = original["task_id"]
        self.assertEqual(original["run_id"], task)
        args = {"agent_task_id": owner, "client_request_id": "case-contract-request"}
        self.pre("mcp__mino__case_run", args)
        self.hook("mcp__mino__case_run", args, response)
        ledger = json.loads(self.path.read_text())
        row = ledger["agent_dispatches"][0]
        self.assertEqual(row["receipt"]["task_id"], task)
        self.assertEqual(row["state"], "accepted")
        ledger["blocked"] = True
        self.path.write_text(json.dumps(ledger))
        self.assertNotEqual(self.pre("mcp__mino__task_cancel", {"task_id": task}).get("permissionDecision"), "deny")
        self.assertEqual(self.pre("mcp__mino__task_cancel", {"task_id": "foreign"}).get("permissionDecision"), "deny")
        self.hook("mcp__mino__task_snapshot", {"task_id": task},
                  {"ok": True, "data": {"task_id": task, "version": "v1", "execution_pending": True}})
        self.hook("mcp__mino__task_wait", {"task_id": task, "after_version": "v1", "timeout_sec": 10},
                  {"ok": True, "data": {"task_id": task, "version": "v1",
                                        "execution_pending": True, "wait_timed_out": True}})
        ledger = json.loads(self.path.read_text())
        self.assertEqual(ledger["waiting_task_id"], task)
        self.assertEqual(ledger["waiting_poll_timed_out"], task)
        self.assertTrue(guard._STATE.waiting_stalled(
            {**ledger, "last_agent_progress_at": time.time() - 301}, time.time()))
        self.hook("mcp__mino__task_snapshot", {"task_id": task},
                  {"ok": True, "data": {"task_id": task, "version": "v2", "execution_pending": False}})
        self.assertEqual(json.loads(self.path.read_text())["agent_dispatches"][0]["state"], "terminal")

    def test_successful_business_429_does_not_trigger_or_clear_other_pool(self):
        rate = {"ok": False, "code": "rate_limited", "retry_after": 5}
        self.hook("mcp__mino__case_run", {"client_request_id": "limited"}, rate)
        checkpoint = {"status": "unconfirmed", "facts": {"rate_limit": rate}}
        ledger = json.loads(self.path.read_text())
        ledger["stop_checkpoint"] = checkpoint
        self.path.write_text(json.dumps(ledger))
        for tool in ("session_events", "task_snapshot", "agent_task_inbox"):
            self.hook("mcp__mino__" + tool, {}, {"isError": False,
                      "content": [{"type": "text", "text": json.dumps({"ok": True, "data": {
                          "status": 429, "detail": "429 Too Many Requests"}})}]})
        ledger = json.loads(self.path.read_text())
        self.assertEqual(ledger["stop_checkpoint"], checkpoint)
        self.assertEqual(ledger["rate_limits"]["tools"]["consecutive"], 1)
        self.assertNotIn("permissionDecision", self.pre("mcp__mino__task_snapshot", {}))
        self.assertNotIn("permissionDecision", self.pre("mcp__mino__agent_task_inbox", {}))

    def test_sibling_sessions_share_only_identified_nexus_pool_backoff(self):
        response = {"jsonrpc": "2.0", "error": {"code": -32001, "data": {
            "pool": "mcp-tools", "reason_code": "mcp_overloaded", "operation_started": False,
            "status": 429, "retry_after": 7}}}
        self.hook("mcp__mino__case_run", {"client_request_id": "capacity"}, response)
        guard.set_session(self.hooks, "sibling", True, "testing", "other-wf", "other-board")
        def sibling(name, args):
            res = subprocess.run([sys.executable, str(self.base / "mino_pre_tool_use.py")],
                input=json.dumps({"session_id": "sibling", "tool_name": "mcp__mino__" + name, "tool_input": args}),
                capture_output=True, text=True, check=True)
            return res.stdout
        self.assertIn("MCP cooldown", sibling("case_run", {"client_request_id": "other"}))
        self.assertNotIn("MCP cooldown", sibling("task_snapshot", {"task_id": "other-task"}))

    def test_transport_prefix_rejections_and_inconclusive_conflicts(self):
        state = guard._STATE
        value = 'HTTP 503 Service Unavailable: {"error":{"data":{"operation_started":false, "reason_code":"mcp_auth_unavailable","retry_after":999999}}}'
        self.assertEqual(state.dispatch_rejection(value), "mcp_auth_unavailable")
        self.assertEqual(state.rate_limit_response(value)["retry_after"], 3600)
        self.assertEqual(state.dispatch_rejection({"ok": False, "code": "conflict"}), "")
        self.assertEqual(state.dispatch_rejection({"ok": True, "data": {"code": "rate_limited"}}), "")
        for code in ("agent_task_paused", "agent_task_binding_required", "rate_limited", "invalid_argument"):
            self.assertEqual(state.dispatch_rejection({"isError": True, "content": [
                {"type": "text", "text": json.dumps({"ok": False, "code": code})}]}), code)

    def test_requirement_and_unscoped_case_identity(self):
        state = guard._STATE
        def select(requirement, case):
            if requirement is None:
                return state.formal_selection({"case_ids": [case]})
            return state.formal_selection({"script_targets": [{"requirement_id": requirement, "case_ids": [case]}]})
        a, b = select("123.a", "1.2"), select("234.b", "1.2")
        self.assertTrue(a and b and state.selections_disjoint(a, b))
        self.assertFalse(state.selections_disjoint(a, select(None, "1.2")))
        self.assertFalse(state.selections_disjoint(select(None, "1.2"), b))
        self.assertTrue(state.selections_disjoint(a, select(None, "other")))
        self.assertFalse(state.selections_disjoint([a[0].split(":")[0]], b))

    def test_exact_next_tool_in_checkpoint_is_preserved(self):
        data = {**self.data(), 'next_tool': {'tool': 'quality_document_get', 'arguments': {'revision_id': 'dr'}}}
        agent_context.checkpoint(self.base, 'fixture', data)
        view = guard._STATE.compact_agent_context('fixture', self.base)
        self.assertEqual(view['next_tool'], data['next_tool'])


if __name__ == "__main__":
    unittest.main()
