from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import install_codex_guard as guard


class ProgressiveContextTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.hooks = self.root / 'hooks.json'
        guard._apply(self.hooks)
        guard.set_session(self.hooks, 'fixture', True, profile='execute-only', workflow_id='wf')
        self.source = guard.default_script_path(self.hooks).parent
        self.ledger_path = self.source / 'mino-test-runs' / (hashlib.sha256(b'fixture').hexdigest() + '.json')

    def run_hook(self, name, **payload):
        result = subprocess.run([sys.executable, str(self.source / name)], input=json.dumps({'session_id': 'fixture', **payload}), text=True, capture_output=True, check=True)
        return json.loads(result.stdout) if result.stdout.strip() else {}

    def ledger(self):
        return json.loads(self.ledger_path.read_text())

    def execution(self):
        args = {'workflow_id': 'wf', 'section': 'execution', 'case_order': 'source_desc'}
        view = {'workflow_id': 'wf', 'case_order': 'source_desc', 'next_action': {'action': 'wait_formal', 'task_id': 'task', 'revision': 'fixed'}}
        self.run_hook('mino_post_tool_use.py', tool_name='mcp__mino__tool_invoke', tool_input={'name': 'agent_workflow_get', 'arguments': args}, tool_response={'content': [{'type': 'text', 'text': json.dumps({'data': view})}]})

    def test_gateway_cannot_bypass_execute_only(self):
        for name, args in [('case_source_read', {}), ('agent_workflow_start', {'stage': 'authoring'}), ('agent.workflow.init', {})]:
            result = self.run_hook('mino_pre_tool_use.py', tool_name='mcp__mino__tool_invoke', tool_input={'name': name, 'arguments': args})
            self.assertEqual(result['hookSpecificOutput']['permissionDecision'], 'deny')
        self.assertEqual(self.run_hook('mino_pre_tool_use.py', tool_name='mcp__mino__tool_invoke', tool_input={'name': 'task_wait', 'arguments': {'task_id': 'task'}}), {})

    def test_gateway_updates_checkpoint_and_retains_no_change_wait(self):
        self.execution()
        self.assertTrue(self.ledger()['execution_checkpoint'])
        self.assertEqual(self.ledger()['tool_calls'], 1)
        for _ in range(2):
            self.run_hook('mino_post_tool_use.py', tool_name='mcp__mino__tool_invoke', tool_input={'name': 'task_wait', 'arguments': {'task_id': 'task'}}, tool_response={'content': [{'type': 'text', 'text': json.dumps({'data': {'task_id': 'task', 'version': 'v1', 'execution_pending': True, 'changed': False}})}]})
        self.execution()
        self.assertEqual(self.ledger()['waiting_version'], 'v1')
        stop = self.run_hook('mino_stop_continue.py')
        self.assertEqual(stop['decision'], 'block')
        self.assertIn('task_wait', stop['reason'])
        self.assertNotIn('Read agent_workflow_get', stop['reason'])

    def test_budget_survives_progress_and_blocks_more_discovery(self):
        self.execution()
        self.run_hook('mino_post_tool_use.py', tool_name='mcp__mino__task_get', tool_input={}, tool_response='x' * 250001)
        self.execution()
        self.assertGreater(self.ledger()['tool_text_chars'], 250000)
        stop = self.run_hook('mino_stop_continue.py')
        self.assertIn('context budget', stop['systemMessage'])
        blocked = self.run_hook('mino_pre_tool_use.py', tool_name='mcp__mino__tool_search', tool_input={'query': 'case'})
        self.assertEqual(blocked['hookSpecificOutput']['permissionDecision'], 'deny')
        allowed = self.run_hook('mino_pre_tool_use.py', tool_name='mcp__mino__tool_invoke', tool_input={'name': 'agent_workflow_report', 'arguments': {'final': False}})
        self.assertEqual(allowed, {})
        guard.set_session(self.hooks, 'fixture', True)
        self.assertGreater(self.ledger()['tool_text_chars'], 250000)
        self.run_hook('mino_user_prompt_submit.py', prompt='继续原来的测试')
        guard.set_session(self.hooks, 'fixture', True)
        self.assertEqual(self.ledger()['tool_text_chars'], 0)
        self.assertEqual(self.ledger()['workflow_id'], 'wf')
        self.assertEqual(self.ledger()['execution_query']['case_order'], 'source_desc')

    def test_explicit_activation_after_expiry_resets_budget_not_bindings(self):
        self.execution()
        ledger = self.ledger()
        ledger.update(tool_calls=200, tool_text_chars=250000, budget_started_at=1,
                      continuations=32, stagnant_continuations=2)
        self.ledger_path.write_text(json.dumps(ledger))
        marker_path = self.source / 'mino-test-sessions' / self.ledger_path.name
        marker = json.loads(marker_path.read_text())
        marker['expires_at'] = 0
        marker_path.write_text(json.dumps(marker))
        result = guard.set_session(self.hooks, 'fixture', True)
        self.assertEqual(result['profile'], 'execute-only')
        self.assertEqual(self.ledger()['tool_calls'], 0)
        self.assertEqual(self.ledger()['tool_text_chars'], 0)
        self.assertEqual(self.ledger()['continuations'], 0)
        self.assertEqual(self.ledger()['workflow_id'], 'wf')
        self.assertEqual(self.ledger()['execution_query']['case_order'], 'source_desc')
        self.assertEqual(self.run_hook('mino_stop_continue.py')['decision'], 'block')

    def test_time_and_call_limits_allow_only_non_final_reporting(self):
        self.execution()
        for updates, label in [({'tool_calls': 200}, 'context budget'),
                               ({'tool_calls': 0, 'budget_started_at': 1}, 'time budget')]:
            ledger = self.ledger()
            ledger.update(updates)
            ledger.pop('stop_notice_sent', None)
            self.ledger_path.write_text(json.dumps(ledger))
            self.assertIn(label, self.run_hook('mino_stop_continue.py')['systemMessage'])
            denied = self.run_hook('mino_pre_tool_use.py', tool_name='mcp__mino__case_run', tool_input={})
            self.assertEqual(denied['hookSpecificOutput']['permissionDecision'], 'deny')
            final = self.run_hook('mino_pre_tool_use.py', tool_name='mcp__mino__agent_workflow_report', tool_input={'final': True})
            self.assertEqual(final['hookSpecificOutput']['permissionDecision'], 'deny')
            self.assertEqual(self.run_hook('mino_pre_tool_use.py', tool_name='mcp__mino__agent_workflow_report', tool_input={'final': False}), {})
            self.assertEqual(self.ledger()['workflow_id'], 'wf')

    def test_task_wait_response_cannot_switch_original_task(self):
        self.execution()
        self.run_hook('mino_post_tool_use.py', tool_name='mcp__mino__task_wait',
                      tool_input={'task_id': 'task'},
                      tool_response={'task_id': 'other', 'version': 'v1', 'execution_pending': True})
        self.assertEqual(self.ledger()['waiting_task_id'], 'task')
        self.assertEqual(self.ledger()['waiting_version'], '')

    def test_image_bytes_are_not_billed_token_estimates(self):
        self.execution()
        self.run_hook('mino_post_tool_use.py', tool_name='mcp__mino__session_screenshot', tool_response={'content': [{'type': 'image', 'data': 'x' * 500000, 'mimeType': 'image/png'}]})
        self.assertLess(self.ledger()['tool_text_chars'], 10000)
        self.assertNotIn('tokens', self.ledger())

    def test_explicit_resume_resets_discovery_but_active_renewal_does_not(self):
        payload = {'tool_name': 'mcp__mino__tool_search', 'tool_input': {'name': 'case_run'}}
        for _ in range(3):
            self.assertEqual(self.run_hook('mino_pre_tool_use.py', **payload), {})
        guard.set_session(self.hooks, 'fixture', True)
        self.assertEqual(self.run_hook('mino_pre_tool_use.py', **payload)['hookSpecificOutput']['permissionDecision'], 'deny')
        self.run_hook('mino_user_prompt_submit.py', prompt='继续原来的测试')
        guard.set_session(self.hooks, 'fixture', True)
        self.assertEqual(self.run_hook('mino_pre_tool_use.py', **payload), {})

    def test_repeated_exact_schema_discovery_is_bounded(self):
        for _ in range(3):
            self.assertEqual(self.run_hook('mino_pre_tool_use.py', tool_name='mcp__mino__tool_search', tool_input={'name': 'case_run'}), {})
        denied = self.run_hook('mino_pre_tool_use.py', tool_name='mcp__mino__tool_search', tool_input={'name': 'case_run'})
        self.assertEqual(denied['hookSpecificOutput']['permissionDecision'], 'deny')


    def test_large_bounded_dispatch_retains_continuation(self):
        envelope = {'workflow_id': 'wf', 'state_token': 'dispatch', 'required': True}
        reply = {'data': {'padding': 'x' * 100000, 'continuation': envelope}}
        self.run_hook('mino_post_tool_use.py', tool_name='mcp__mino__case_run',
                      tool_response={'content': [{'type': 'text', 'text': json.dumps(reply)}]})
        self.assertTrue(self.ledger()['required'])
        self.assertEqual(self.ledger()['state_token'], 'dispatch')


if __name__ == '__main__':
    unittest.main()
