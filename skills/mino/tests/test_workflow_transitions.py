"""Exercise state transitions without a client installation, clock or filesystem."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "hooks"))
import mino_binding as binding
import mino_receipts as receipts
import mino_workflow as workflow


class TransitionTests(unittest.TestCase):
    def test_success_cannot_leak_between_branches_or_override_a_failed_parent(self):
        task = dict(task_id="board", revision=2, intent="full", activity_plan=["authoring"])
        report = dict(workflow_id="wf", report_id="report", final=True)
        for find, item in ((receipts.successful_agent_task, task), (receipts.find_report_receipt, report)):
            self.assertIsNone(find([{"ok": True}, item]))
            self.assertIsNone(find({"ok": False, "result": {"ok": True, "data": item}}))
            self.assertIsNone(find({"ok": True, "data": {"isError": True, "result": item}}))
            self.assertEqual(find({"isError": False, "content": [{"text": json.dumps(item)}]}), item)
        self.assertEqual(receipts.find_report_receipt({"code": 200, "data": report}), report)
        self.assertIsNone(receipts.successful_agent_task({"code": 200, "data": task}))

    def test_startup_registration_is_staged_until_all_identities_match(self):
        marker = dict(session_id="s", scope="startup", profile="testing", expires_at=100)
        ledger = dict(startup_pending=True, startup_phase="preflight")
        task = dict(task_id="board", revision=1, source="external_agent", intent="full", activity_plan=["authoring"])
        payload = dict(tool_name="mcp__mino__agent_task_start", tool_input={"task_id": "board"},
                       tool_response={"ok": True, "data": task})
        before = deepcopy((marker, ledger, payload))
        conflict = dict(payload, tool_input={"task_id": "board", "agent_task_id": "another"})
        self.assertIsNone(binding.observe_startup(marker, ledger, conflict))
        change = binding.observe_startup(marker, ledger, payload)
        self.assertEqual(change.ledger["startup_phase"], "registered")
        self.assertEqual(change.marker["agent_task_id"], "board")
        self.assertTrue(binding.active("s", change.marker, change.ledger, 99))
        self.assertFalse(binding.active("s", change.marker, change.ledger, 100))
        self.assertEqual((marker, ledger, payload), before)

    def test_generic_success_cannot_replace_an_execution_checkpoint_or_consume_a_receipt(self):
        ledger = dict(workflow_id="wf", execution_checkpoint=True, report_pending=True)
        response = workflow.normalize_envelope(dict(workflow_id="wf", required=False, state_token="token"))
        before = deepcopy(response)
        self.assertIsNone(workflow.continuation_envelope(ledger, "execute-only", response))
        accepted = workflow.continuation_envelope(ledger, "testing", response)
        workflow.apply_envelope(ledger, "s", accepted, 100)
        self.assertFalse(ledger["execution_checkpoint"])
        self.assertTrue(ledger["required"])
        self.assertEqual(ledger["updated_at"], 100)
        self.assertEqual(response, before)
        self.assertIn("business_progress", accepted)

    def test_partial_preview_merges_identities_and_complete_preview_can_clear_them(self):
        ledger = dict(workflow_id="wf", unknown_writes=[{"request": "first"}])
        query = dict(workflow_id="wf", rerun_request_id="r1", rerun_case_ids=["C"])
        view = dict(workflow_id="wf", next_action={"action": "review_formal"},
                    execution_state={"complete": False, "unknown_writes": [{"request": "second"}]})
        before = deepcopy((ledger, query, view))
        envelope = workflow.execution_envelope(ledger, query, view)
        self.assertEqual((ledger, query, view), before)
        workflow.apply_envelope(ledger, "s", envelope, 100)
        self.assertEqual(ledger["unknown_writes"], [{"request": "first"}, {"request": "second"}])
        self.assertTrue(ledger["external_blocked"])
        view["execution_state"] = {"complete": True, "unknown_writes": []}
        workflow.apply_envelope(ledger, "s", workflow.execution_envelope(ledger, query, view), 101)
        self.assertFalse(ledger["unknown_writes"])
        self.assertFalse(ledger["external_blocked"])

    def test_report_closes_only_the_selected_rerun_and_preserves_its_identity(self):
        ledger = dict(workflow_id="wf", execution_task_id="t", execution_client_request_id="c")
        query = dict(workflow_id="wf", rerun_request_id="r1", rerun_case_ids=["C"])
        view = dict(workflow_id="wf", next_action={"action": "report", "task_id": "t", "client_request_id": "c"})
        workflow.apply_envelope(ledger, "s", workflow.execution_envelope(ledger, query, view), 100)
        report = dict(workflow_id="wf", report_id="report", final=False)
        before = deepcopy(ledger)
        self.assertFalse(workflow.apply_report(ledger, "wf", query, dict(report, workflow_id="wrong")))
        self.assertEqual(ledger, before)
        self.assertTrue(workflow.apply_report(ledger, "wf", query, report))
        self.assertTrue(ledger["query_delivery_confirmed"])
        self.assertFalse(ledger["terminal"])
        view["next_action"] = {"action": "report"}
        replay = workflow.execution_envelope(ledger, query, view)
        self.assertFalse(replay["report_pending"])
        fresh = workflow.execution_envelope(ledger, dict(query, rerun_request_id="r2"), view)
        self.assertTrue(fresh["report_pending"])
        self.assertFalse(fresh["execution_task_id"] or fresh["execution_client_request_id"])


if __name__ == "__main__":
    unittest.main()
