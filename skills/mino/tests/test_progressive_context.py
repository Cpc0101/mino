from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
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

    def rerun_execution(self, action, request='user-retest-1'):
        query = {'workflow_id': 'wf', 'section': 'execution', 'case_order': 'source_desc',
                 'rerun_case_ids': ['C2', 'C1'], 'rerun_request_id': request}
        view = {'workflow_id': 'wf', 'case_order': 'source_desc', 'next_action': {
            'action': action, 'task_id': 'rerun-task', 'revision': 'fixed',
            'client_request_id': 'stable-' + request}}
        self.run_hook('mino_post_tool_use.py', tool_name='mcp__mino__tool_invoke',
                      tool_input={'name': 'agent_workflow_get', 'arguments': query},
                      tool_response={'isError': False, 'content': [{'type': 'text',
                          'text': json.dumps({'ok': True, 'data': view})}]})

    def test_unblocked_same_token_clears_handoff_but_preserves_unknown_dispatch(self):
        envelope = {'workflow_id': 'wf', 'state_token': 'stable', 'required': True,
                    'blocked': True, 'next_action': 'run_formal', 'terminal': False}
        def observe():
            return self.run_hook('mino_post_tool_use.py', tool_name='mcp__mino__agent_workflow_get',
                                 tool_response={'continuation': envelope})
        observe()
        ledger = self.ledger()
        unknown = [{'tool': 'mcp__mino__debug_case_execute', 'state': 'unknown',
                    'request': {'session_id': 'original', 'client_request_id': 'fixed'}}]
        ledger['stop_checkpoint'] = {'status': 'confirmed'}
        ledger['agent_dispatches'] = unknown
        self.ledger_path.write_text(json.dumps(ledger))
        observe()
        self.assertIn('stop_checkpoint', self.ledger())
        envelope['blocked'] = False
        observe()
        self.assertNotIn('stop_checkpoint', self.ledger())
        self.assertFalse(self.ledger()['external_blocked'])
        self.assertEqual(self.ledger()['agent_dispatches'], unknown)
        result = self.run_hook('mino_pre_tool_use.py', tool_name='mcp__mino__case_run', tool_input={})
        self.assertIn('fixed', result['hookSpecificOutput']['permissionDecisionReason'])

    def test_rerun_checkpoint_preserves_paired_query_and_review_continues(self):
        for action in ('run_full_manifest', 'wait_formal', 'review_formal'):
            with self.subTest(action=action):
                self.rerun_execution(action)
                query = self.ledger()['execution_query']
                self.assertEqual(query['rerun_case_ids'], ['C2', 'C1'])
                self.assertEqual(query['rerun_request_id'], 'user-retest-1')
                self.assertTrue(self.ledger()['required'])
                self.assertEqual(self.marker()['profile'], 'execute-only')
                stop = self.run_hook('mino_stop_continue.py')
                self.assertEqual(stop['decision'], 'block')
                self.assertIn('"rerun_case_ids": ["C2", "C1"]', stop['reason'])
                self.assertIn('user-retest-1', stop['reason'])
                if action == 'review_formal':
                    self.assertIn('review_formal', stop['reason'])
                    self.assertIn('rerun-task', stop['reason'])
                    self.assertIn('sealed evidence', stop['reason'])
                    self.assertIn('writeback', stop['reason'])
                    self.assertNotIn('task_wait(', stop['reason'])
                    self.assertIn('Do not repeatedly read the same review query', stop['reason'])
                    self.assertIn('server-returned completion/query transition', stop['reason'])
        self.run_hook('mino_user_prompt_submit.py', prompt='继续这次复测结果回写')
        guard.set_session(self.hooks, 'fixture', True)
        self.assertEqual(self.ledger()['execution_query']['rerun_case_ids'], ['C2', 'C1'])
        self.assertEqual(self.ledger()['execution_query']['rerun_request_id'], 'user-retest-1')
        self.assertEqual(self.run_hook('mino_stop_continue.py')['decision'], 'block')

    def test_rerun_request_changes_checkpoint_but_old_request_only_recovers(self):
        self.rerun_execution('run_full_manifest')
        original = self.ledger()['state_token']
        self.rerun_execution('run_full_manifest')
        self.assertEqual(self.ledger()['state_token'], original)
        self.rerun_execution('run_full_manifest', 'user-retest-2')
        self.assertNotEqual(self.ledger()['state_token'], original)
        self.assertEqual(self.ledger()['execution_query']['rerun_request_id'], 'user-retest-2')

    def test_rerun_identity_survives_reconciliation_and_report_without_redispatch(self):
        self.rerun_execution('review_formal')
        query = {'workflow_id': 'wf', 'section': 'execution', **self.ledger()['execution_query']}
        for action in ({'action': 'blocked', 'reason_code': 'reconcile_original_attempt'},
                       {'action': 'report'}):
            self.run_hook('mino_post_tool_use.py', tool_name='mcp__mino__agent_workflow_get', tool_input=query,
                          tool_response={'ok': True, 'data': {'workflow_id': 'wf',
                                        'case_order': 'source_desc', 'next_action': action}})
            self.assertEqual(self.ledger()['execution_client_request_id'], 'stable-user-retest-1')
            self.assertEqual(self.ledger()['execution_task_id'], 'rerun-task')
            self.assertEqual(self.ledger()['execution_query']['rerun_case_ids'], ['C2', 'C1'])
            self.assertEqual(self.ledger()['execution_query']['rerun_request_id'], 'user-retest-1')
            self.assertEqual(self.run_hook('mino_stop_continue.py')['decision'], 'block')
        self.assertTrue(self.ledger()['required'])
        self.run_hook('mino_post_tool_use.py', tool_name='mcp__mino__agent_workflow_get',
                      tool_input={'workflow_id': 'wf', 'section': 'execution'},
                      tool_response={'ok': True, 'data': {'workflow_id': 'wf', 'case_order': 'locked',
                                                       'next_action': {'action': 'report'}}})
        retained = self.ledger()['rerun_recovery_context']
        self.assertEqual(retained['execution_query']['rerun_request_id'], 'user-retest-1')
        self.assertEqual(retained['execution_query']['rerun_case_ids'], ['C2', 'C1'])
        self.assertEqual(retained['client_request_id'], 'stable-user-retest-1')
        self.assertEqual(retained['task_id'], 'rerun-task')
        self.assertEqual(self.run_hook('mino_stop_continue.py')['decision'], 'block')

    def test_rerun_review_response_does_not_activate_inactive_or_expired_marker(self):
        for expired in (False, True):
            with self.subTest(expired=expired):
                guard.set_session(self.hooks, 'fixture', True, profile='execute-only')
                path = self.source / 'mino-test-sessions' / self.ledger_path.name
                if expired:
                    marker = self.marker()
                    marker['expires_at'] = 0
                    path.write_text(json.dumps(marker))
                else:
                    guard.set_session(self.hooks, 'fixture', False)
                before = path.read_text() if path.exists() else None
                self.rerun_execution('review_formal')
                self.assertEqual(path.read_text() if path.exists() else None, before)
                self.assertEqual(self.run_hook('mino_stop_continue.py'), {})

    def test_reviewed_rerun_writeback_transitions_continue_until_report(self):
        self.rerun_execution('review_formal')
        query = {'workflow_id': 'wf', 'section': 'execution', **self.ledger()['execution_query']}
        for action, tool in (('writeback', 'integration_entries'), ('reconcile_writeback', 'integration_entries')):
            arguments = {'project_id': 'project-fixture'}
            receipt_context = {'workflow_id': 'wf', 'case_id': 'C1', 'provider': 'lark', 'verdict': 'passed'}
            if action == 'reconcile_writeback':
                receipt_context['reconciles_request_id'] = 'durable-original-write'
            next_action = {'action': action, 'case_id': 'C1', 'required_action': {
                'action': action, 'tool': tool, 'arguments': arguments, 'receipt_context': receipt_context}}
            self.run_hook('mino_post_tool_use.py', tool_name='mcp__mino__agent_workflow_get', tool_input=query,
                          tool_response={'ok': True, 'data': {'workflow_id': 'wf', 'case_order': 'source_desc',
                                                            'next_action': next_action}})
            self.assertTrue(self.ledger()['required'])
            self.assertFalse(self.ledger()['blocked'])
            self.assertEqual(self.ledger()['execution_required_action'], next_action['required_action'])
            self.assertEqual(self.ledger()['execution_query'], {k: v for k, v in query.items()
                                                               if k not in ('workflow_id', 'section')})
            self.assertEqual(self.run_hook('mino_pre_tool_use.py', tool_name='mcp__mino__' + tool,
                                           tool_input=arguments), {})
            stop = self.run_hook('mino_stop_continue.py')
            self.assertEqual(stop['decision'], 'block')
            self.assertIn(tool, stop['reason'])
            self.assertIn('task_id=rerun-task', stop['reason'])
            self.assertIn('user-retest-1', stop['reason'])
            self.assertIn('stable-user-retest-1', stop['reason'])
            self.assertNotIn('Read agent_workflow_get', stop['reason'])
            if action == 'reconcile_writeback':
                self.assertIn('durable-original-write', stop['reason'])
                self.assertIn('read-only', stop['reason'])
            else:
                self.assertIn('verified result-column', stop['reason'])
            self.assertEqual(self.ledger()['rerun_recovery_context']['task_id'], 'rerun-task')
        self.run_hook('mino_post_tool_use.py', tool_name='mcp__mino__agent_workflow_get', tool_input=query,
                      tool_response={'ok': True, 'data': {'workflow_id': 'wf', 'case_order': 'source_desc',
                                                       'next_action': {'action': 'report'}}})
        self.assertTrue(self.ledger()['required'])
        self.assertTrue(self.ledger()['report_pending'])
        self.assertFalse(self.ledger()['terminal'])
        self.assertEqual(self.ledger()['execution_required_action'], {})
        self.assertEqual(self.ledger()['execution_client_request_id'], 'stable-user-retest-1')
        self.assertEqual(self.run_hook('mino_stop_continue.py')['decision'], 'block')

    def test_writeback_query_transitions_do_not_activate_inactive_session(self):
        for expired in (False, True):
            with self.subTest(expired=expired):
                guard.set_session(self.hooks, 'fixture', True, profile='execute-only')
                self.rerun_execution('review_formal')
                path = self.source / 'mino-test-sessions' / self.ledger_path.name
                if expired:
                    marker = self.marker()
                    marker['expires_at'] = 0
                    path.write_text(json.dumps(marker))
                else:
                    self.run_hook('mino_user_prompt_submit.py', prompt='修复源码，不执行业务 QA')
                before = path.read_text() if path.exists() else None
                for action in ('writeback', 'reconcile_writeback', 'report'):
                    self.rerun_execution(action)
                    self.assertEqual(path.read_text() if path.exists() else None, before)
                    self.assertEqual(self.ledger()['rerun_recovery_context']['execution_query']['rerun_request_id'],
                                     'user-retest-1')
                    self.assertEqual(self.run_hook('mino_stop_continue.py'), {})

    def test_writeback_no_progress_stops_at_non_final_checkpoint(self):
        for action in ('writeback', 'reconcile_writeback'):
            with self.subTest(action=action):
                self.run_hook('mino_user_prompt_submit.py', prompt='继续这次复测回写')
                guard.set_session(self.hooks, 'fixture', True)
                self.rerun_execution(action)
                token = self.ledger()['state_token']
                for _ in range(2):
                    self.assertEqual(self.run_hook('mino_stop_continue.py')['decision'], 'block')
                    self.rerun_execution(action)
                    self.assertEqual(self.ledger()['state_token'], token)
                stop = self.run_hook('mino_stop_continue.py')
                self.assertEqual(stop['decision'], 'block')
                self.assertIn('non-final checkpoint', stop['reason'])
                self.assertEqual(self.ledger()['execution_client_request_id'], 'stable-user-retest-1')
                self.assertTrue(self.ledger()['required'])
                self.assertFalse(self.ledger()['terminal'])

    def test_gateway_cannot_bypass_execute_only(self):
        for name, args in [('case_source_read', {}), ('agent_workflow_start', {'stage': 'authoring'}), ('agent.workflow.init', {})]:
            result = self.run_hook('mino_pre_tool_use.py', tool_name='mcp__mino__tool_invoke', tool_input={'name': name, 'arguments': args})
            self.assertEqual(result['hookSpecificOutput']['permissionDecision'], 'deny')
        self.assertEqual(self.run_hook('mino_pre_tool_use.py', tool_name='mcp__mino__tool_invoke', tool_input={'name': 'task_wait', 'arguments': {'task_id': 'task'}}), {})

    def test_corrected_profile_accepts_authoring_without_losing_recovery(self):
        self.execution()
        ledger = self.ledger()
        recovery = {'source_snapshot': 'locked-source', 'expected_units': ['C1', 'C2'],
                    'client_request_id': 'unknown-dispatch', 'writeback_request_id': 'unknown-write',
                    'script_revision': 'fixed'}
        ledger.update(recovery, blocked=True, required=False)
        self.ledger_path.write_text(json.dumps(ledger))
        prompt = self.run_hook('mino_user_prompt_submit.py', prompt='人工用例写完了，不是脚本；继续编写并执行')
        self.assertIn('agent_task_reconfigure', prompt['hookSpecificOutput']['additionalContext'])
        guard.set_session(self.hooks, 'fixture', True, profile='testing', workflow_id='wf')
        self.assertFalse(self.ledger()['execution_checkpoint'])
        for key, value in recovery.items():
            self.assertEqual(self.ledger()[key], value)
        self.assertEqual(self.ledger()['execution_query']['case_order'], 'source_desc')
        self.assertEqual(self.ledger()['waiting_task_id'], 'task')
        self.run_hook('mino_post_tool_use.py', tool_name='mcp__mino__agent_workflow_get',
                      tool_input={'workflow_id': 'wf'}, tool_response={'continuation': {
                          'workflow_id': 'wf', 'state_token': 'authoring', 'required': True,
                          'current_phase': 'authoring', 'next_action': 'author: C1', 'next_units': ['C1']}})
        self.assertFalse(self.ledger()['blocked'])
        self.assertEqual(self.ledger()['current_phase'], 'authoring')
        stop = self.run_hook('mino_stop_continue.py')
        self.assertEqual(stop['decision'], 'block')
        self.assertIn('author: C1', stop['reason'])
        self.assertNotIn('[Mino execute-only', stop['reason'])
        self.assertEqual(self.run_hook('mino_pre_tool_use.py', tool_name='mcp__mino__agent_workflow_start',
                                       tool_input={'stage': 'authoring'}), {})

    def test_stale_execution_checkpoint_cannot_suppress_testing_envelope(self):
        guard.set_session(self.hooks, 'fixture', True, profile='testing')
        ledger = self.ledger()
        ledger.update(execution_checkpoint=True, blocked=True, required=False)
        self.ledger_path.write_text(json.dumps(ledger))
        self.run_hook('mino_post_tool_use.py', tool_name='mcp__mino__agent_workflow_get',
                      tool_response={'continuation': {'workflow_id': 'wf', 'state_token': 'repair',
                                     'required': True, 'current_phase': 'authoring'}})
        self.assertEqual(self.ledger()['state_token'], 'repair')
        self.assertTrue(self.ledger()['required'])
        self.assertFalse(self.ledger()['execution_checkpoint'])

    def test_audit_correction_tools_remain_available_at_budget_limit(self):
        self.execution()
        ledger = self.ledger()
        ledger['tool_calls'] = 200
        self.ledger_path.write_text(json.dumps(ledger))
        for name, args in [('agent_task_reconfigure', {'task_id': 'board', 'event_id': 'correction',
                            'expected_revision': 7, 'intent': 'full',
                            'activity_plan': ['authoring', 'preparation', 'verification', 'report'],
                            'summary': 'Manual cases completed, scripts not implemented'}),
                           ('agent_task_unlink', {'task_id': 'board', 'kind': 'workflow',
                            'reference': 'wrong-workflow', 'event_id': 'unlink'})]:
            self.assertEqual(self.run_hook('mino_pre_tool_use.py', tool_name='mcp__mino__' + name,
                                           tool_input=args), {})
            self.assertEqual(self.run_hook('mino_pre_tool_use.py', tool_name='mcp__mino__tool_invoke',
                                           tool_input={'name': name, 'arguments': args}), {})
        self.assertEqual(self.ledger()['workflow_id'], 'wf')
        self.assertEqual(self.ledger()['tool_calls'], 200)

    def correction(self):
        return {'task_id': 'board', 'event_id': 'correction', 'expected_revision': 7, 'intent': 'full',
                'activity_plan': ['authoring', 'preparation', 'verification', 'report'],
                'summary': 'Manual cases completed, scripts missing; preserve locked source'}

    def corrected_view(self):
        return {'task_id': 'board', 'revision': 8, 'intent': 'full',
                'activity_plan': self.correction()['activity_plan'],
                'next_action': 'Inspect or implement missing scripts in original workflow',
                'links': [{'kind': 'workflow', 'id': 'wf', 'relation': 'scope'}]}

    def marker(self):
        return json.loads((self.source / 'mino-test-sessions' / self.ledger_path.name).read_text())

    def test_successful_same_task_reconfigure_syncs_profile_direct_and_gateway(self):
        for gateway in (False, True):
            with self.subTest(gateway=gateway):
                guard.set_session(self.hooks, 'fixture', True, profile='execute-only', task_id='board')
                self.execution()
                ledger = self.ledger()
                ledger.update(blocked=True, required=False, client_request_id='unknown-dispatch',
                              writeback_request_id='unknown-write', source_snapshot='locked',
                              expected_units=['C1', 'C2'], script_revision='fixed', tool_calls=200)
                self.ledger_path.write_text(json.dumps(ledger))
                before = self.marker()
                args = self.correction()
                name = 'mcp__mino__agent_task_reconfigure'
                if gateway:
                    name, args = 'mcp__mino__tool_invoke', {'name': 'agent.task.reconfigure', 'arguments': args}
                self.assertEqual(self.run_hook('mino_pre_tool_use.py', tool_name=name, tool_input=args), {})
                self.run_hook('mino_post_tool_use.py', tool_name=name, tool_input=args,
                              tool_response={'isError': False, 'content': [{'type': 'text', 'text': json.dumps({
                                  'ok': True, 'data': {'data': self.corrected_view()}})}]})
                self.assertEqual(self.marker(), {**before, 'profile': 'testing'})
                after = self.ledger()
                for key in ('workflow_id', 'source_snapshot', 'expected_units', 'script_revision',
                            'client_request_id', 'writeback_request_id', 'execution_query', 'waiting_task_id'):
                    self.assertEqual(after[key], ledger[key])
                self.assertGreater(after['tool_calls'], 200)
                self.assertFalse(after['execution_checkpoint'])
                self.assertFalse(after['blocked'])
                self.assertTrue(after['required'])
                self.assertEqual(after['reconfigure_event_id'], 'correction')
                self.run_hook('mino_user_prompt_submit.py', prompt='继续原任务')
                self.assertEqual(guard.set_session(self.hooks, 'fixture', True)['profile'], 'testing')
                self.assertEqual(self.run_hook('mino_pre_tool_use.py', tool_name='mcp__mino__agent_workflow_start',
                                               tool_input={'stage': 'authoring'}), {})
                self.assertEqual(self.run_hook('mino_stop_continue.py')['decision'], 'block')

    def test_only_successful_bound_full_authoring_reconfigure_can_sync(self):
        guard.set_session(self.hooks, 'fixture', True, task_id='board')
        self.execution()
        query = self.correction()
        view = self.corrected_view()
        for name, args, response in [
            ('agent_task_get', {'task_id': 'board'}, {'ok': True, 'data': view}),
            ('agent_task_unlink', {'task_id': 'board'}, {'ok': True, 'data': view}),
            ('agent_task_reconfigure', query, {'isError': True, 'data': view}),
            ('agent_task_reconfigure', query, {'ok': False, 'data': view}),
            ('agent_task_reconfigure', query, {'ok': True, 'code': 'conflict', 'data': view}),
            ('agent_task_reconfigure', query, {'isError': False, 'content': [{'type': 'text',
                'text': json.dumps({'ok': False, 'data': view})}]}),
            ('agent_task_reconfigure', query, {'ok': True, 'data': {**view, 'task_id': 'other'}}),
            ('agent_task_reconfigure', {**query, 'task_id': 'other'}, {'ok': True, 'data': view}),
            ('agent_task_reconfigure', query, {'ok': True, 'data': {**view, 'revision': 7}}),
            ('agent_task_reconfigure', query, {'ok': True, 'data': {**view, 'intent': 'execute_only'}}),
            ('agent_task_reconfigure', {**query, 'intent': 'execute_only'}, {'ok': True, 'data': view}),
            ('agent_task_reconfigure', {**query, 'activity_plan': ['verification']}, {'ok': True, 'data': view}),
            ('agent_task_reconfigure', query, {'ok': True, 'data': {**view, 'activity_plan': ['verification']}}),
            ('agent_task_reconfigure', query, view),
        ]:
            with self.subTest(name=name, response=response):
                before = self.marker()
                checkpoint = self.ledger()['execution_checkpoint']
                self.run_hook('mino_post_tool_use.py', tool_name='mcp__mino__' + name,
                              tool_input=args, tool_response=response)
                self.assertEqual(self.marker(), before)
                self.assertEqual(self.ledger()['execution_checkpoint'], checkpoint)
                self.assertNotIn('reconfigure_event_id', self.ledger())

    def test_successful_mode_sync_does_not_clear_real_unknown_write_block(self):
        guard.set_session(self.hooks, 'fixture', True, task_id='board')
        self.recovery_preview(unresolved_writes=['real-unknown-write'])
        self.run_hook('mino_post_tool_use.py', tool_name='mcp__mino__agent_task_reconfigure',
                      tool_input=self.correction(), tool_response={'ok': True, 'data': self.corrected_view()})
        self.assertEqual(self.marker()['profile'], 'testing')
        self.assertTrue(self.ledger()['blocked'])
        self.assertTrue(self.ledger()['external_blocked'])
        self.assertEqual(self.ledger()['unresolved_writes'], ['real-unknown-write'])
        self.assertFalse(self.ledger()['required'])
        self.assertEqual(self.run_hook('mino_stop_continue.py')['decision'], 'block')

    def test_detached_expired_and_unbound_reconfigure_cannot_activate(self):
        for condition in ('unbound', 'detached', 'expired'):
            with self.subTest(condition=condition):
                guard.set_session(self.hooks, 'fixture', True, profile='execute-only')
                marker_path = self.source / 'mino-test-sessions' / self.ledger_path.name
                marker = self.marker()
                marker.pop('agent_task_id', None)
                ledger = self.ledger()
                ledger.pop('agent_task_id', None)
                self.ledger_path.write_text(json.dumps(ledger))
                if condition != 'unbound':
                    marker['agent_task_id'] = 'board'
                if condition == 'expired':
                    marker['expires_at'] = 0
                marker_path.write_text(json.dumps(marker))
                if condition == 'detached':
                    self.run_hook('mino_user_prompt_submit.py', prompt='改源码不要测试')
                before = marker_path.read_text() if marker_path.exists() else None
                self.run_hook('mino_post_tool_use.py', tool_name='mcp__mino__agent_task_reconfigure',
                              tool_input=self.correction(), tool_response={'ok': True, 'data': self.corrected_view()})
                self.assertEqual(marker_path.read_text() if marker_path.exists() else None, before)
                stop = self.run_hook('mino_stop_continue.py')
                if condition == 'unbound':
                    self.assertEqual(stop['decision'], 'block')
                    self.assertIn('fresh checkpoint', stop['reason'])
                    self.assertEqual(self.marker()['profile'], 'execute-only')
                else:
                    self.assertEqual(stop, {})

    def test_explicit_verified_workflow_rebinding_archives_old_unknown_writes(self):
        guard.set_session(self.hooks, 'fixture', True, task_id='board')
        self.execution()
        ledger = self.ledger()
        ledger.update(client_request_id='unknown-dispatch', writeback_request_id='unknown-write')
        self.ledger_path.write_text(json.dumps(ledger))
        guard.set_session(self.hooks, 'fixture', True, profile='testing', workflow_id='feishu-wf', task_id='board')
        archive = self.ledger_path.parent / f'{self.ledger_path.stem}.workflows' / (hashlib.sha256(b'wf').hexdigest() + '.json')
        self.assertEqual(json.loads(archive.read_text()), ledger)
        self.assertEqual(self.ledger()['workflow_id'], 'feishu-wf')
        self.assertEqual(self.marker()['agent_task_id'], 'board')
        self.run_hook('mino_post_tool_use.py', tool_name='mcp__mino__agent_workflow_get',
                      tool_response={'continuation': {'workflow_id': 'wf', 'state_token': 'late', 'required': True}})
        self.assertEqual(self.ledger()['workflow_id'], 'feishu-wf')
        guard.set_session(self.hooks, 'fixture', True, profile='execute-only', workflow_id='wf', task_id='board')
        self.assertEqual(self.ledger()['client_request_id'], 'unknown-dispatch')
        self.assertEqual(self.ledger()['writeback_request_id'], 'unknown-write')
        self.assertEqual(self.ledger()['execution_query'], ledger['execution_query'])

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

    def test_original_task_long_polls_do_not_trigger_stagnation(self):
        self.execution()
        args = {'task_id': 'task', 'after_version': 'v1', 'timeout_sec': 20}
        view = {'task_id': 'task', 'version': 'v1', 'execution_pending': True, 'wait_timed_out': True}
        for _ in range(4):
            self.assertNotIn('mino_checkpoint', self.run_hook('mino_stop_continue.py')['reason'])
            self.run_hook('mino_post_tool_use.py', tool_name='mcp__mino__task_wait',
                          tool_input=args, tool_response=view)
            self.assertEqual(self.ledger()['stagnant_continuations'], 0)
        for _ in range(2):
            self.run_hook('mino_stop_continue.py')
            self.run_hook('mino_post_tool_use.py', tool_name='mcp__mino__task_wait',
                          tool_input={**args, 'timeout_sec': 0}, tool_response=view)
        self.assertIn('still pending', self.run_hook('mino_stop_continue.py')['reason'])

    def test_durable_device_queue_allows_handoff_without_forcing_poll(self):
        self.execution()
        args = {'task_id': 'task'}
        view = {'task_id': 'task', 'version': 'queued-v1', 'status': 'running', 'execution_pending': True,
                'resource_wait_only': True,
                'waiting_resources': [{'sns': ['A'], 'reason_code': 'resource_busy'}]}
        first = self.run_hook('mino_post_tool_use.py', tool_name='mcp__mino__task_snapshot',
                              tool_input=args, tool_response=view)
        self.assertIn('do not repeatedly poll', first['hookSpecificOutput']['additionalContext'])
        self.assertEqual(self.run_hook('mino_post_tool_use.py', tool_name='mcp__mino__task_snapshot',
                                       tool_input=args, tool_response=view), {})
        reason = self.run_hook('mino_stop_continue.py')['reason']
        self.assertIn('durably queued the original task task', reason)
        self.assertIn('mino_checkpoint', reason)
        self.run_hook('mino_post_tool_use.py', tool_name='mcp__mino__task_snapshot', tool_input=args,
                      tool_response={**view, 'version': 'running-v2', 'resource_wait_only': False, 'waiting_resources': []})
        self.assertNotIn('resource_wait', self.ledger())
        self.assertNotIn('durably queued', self.run_hook('mino_stop_continue.py')['reason'])

    def recovery_preview(self, reason='script_binding_missing', action='inspect_existing_repo', **extra):
        query = {'workflow_id': 'wf', 'section': 'execution', 'case_order': 'source_desc'}
        view = {'workflow_id': 'wf', 'case_order': 'source_desc', 'next_action': {
            'action': 'blocked', 'case_id': 'C1', 'reason_code': reason},
            'recovery': {'reason_code': reason, 'required_action': {'action': action}}, **extra}
        self.run_hook('mino_post_tool_use.py', tool_name='mcp__mino__agent_workflow_get',
                      tool_input=query, tool_response={'ok': True, 'data': view})

    def test_recoverable_block_continues_first_stop_then_stagnates_non_final(self):
        for action, reason in [('inspect_existing_repo', 'script_binding_missing'),
                               ('verify_source_identity', 'workflow_source_identity_mismatch'),
                               ('classify_source_mismatch', 'workflow_scope_source_mismatch')]:
            with self.subTest(action=action):
                self.run_hook('mino_user_prompt_submit.py', prompt='按人工用例完成测试')
                guard.set_session(self.hooks, 'fixture', True)
                ledger = self.ledger()
                ledger.update(client_request_id='unknown-dispatch', writeback_request_id='unknown-write')
                self.ledger_path.write_text(json.dumps(ledger))
                self.recovery_preview(reason, action)
                self.assertTrue(self.ledger()['required'])
                self.assertFalse(self.ledger()['blocked'])
                for _ in range(2):
                    stop = self.run_hook('mino_stop_continue.py')
                    self.assertEqual(stop['decision'], 'block')
                    self.assertIn('required_action=' + action, stop['reason'])
                    self.assertIn('Do not merely reread', stop['reason'])
                    self.assertNotIn('Read agent_workflow_get', stop['reason'])
                    self.recovery_preview(reason, action)
                self.assertEqual(self.ledger()['stagnant_continuations'], 2)
                self.assertIn('non-final checkpoint', self.run_hook('mino_stop_continue.py')['reason'])
                self.assertEqual(self.ledger()['client_request_id'], 'unknown-dispatch')
                self.assertEqual(self.ledger()['writeback_request_id'], 'unknown-write')

    def test_recovery_ignores_cumulative_metrics_but_obeys_real_blockers_and_turn_binding(self):
        self.recovery_preview()
        for updates in ({'tool_calls': 200}, {'tool_text_chars': 250000}, {'budget_started_at': 1}):
            ledger = self.ledger()
            ledger.update(tool_calls=0, tool_text_chars=0, budget_started_at=time.time())
            ledger.update(updates)
            ledger.pop('stop_checkpoint', None)
            self.ledger_path.write_text(json.dumps(ledger))
            stop = self.run_hook('mino_stop_continue.py')
            self.assertIn('required_action=inspect_existing_repo', stop['reason'])
            self.assertNotIn('mino_checkpoint', stop['reason'])
            ledger = self.ledger()
            ledger.update(continuations=0, stagnant_continuations=0)
            self.ledger_path.write_text(json.dumps(ledger))
        self.run_hook('mino_user_prompt_submit.py', prompt='修复技能源码，不跑QA')
        self.assertEqual(self.run_hook('mino_stop_continue.py'), {})

        guard.set_session(self.hooks, 'fixture', True)
        self.recovery_preview(unresolved_writes=['real-unknown-write'])
        self.assertTrue(self.ledger()['blocked'])
        self.assertEqual(self.run_hook('mino_stop_continue.py')['decision'], 'block')
        for reason in ('account_choice_required', 'auth_required'):
            self.recovery_preview(reason)
            self.assertTrue(self.ledger()['blocked'])
            self.assertEqual(self.run_hook('mino_stop_continue.py')['decision'], 'block')
        self.recovery_preview()
        marker_path = self.source / 'mino-test-sessions' / self.ledger_path.name
        marker = self.marker()
        marker['workflow_id'] = 'other'
        marker_path.write_text(json.dumps(marker))
        self.assertEqual(self.run_hook('mino_stop_continue.py'), {})

    def test_repeated_recovery_reads_without_inspection_do_not_loop(self):
        for _ in range(3):
            self.recovery_preview()
        self.assertEqual(self.ledger()['recovery_no_progress_reads'], 2)
        self.assertIn('non-final checkpoint', self.run_hook('mino_stop_continue.py')['reason'])
        self.run_hook('mino_user_prompt_submit.py', prompt='继续原任务')
        guard.set_session(self.hooks, 'fixture', True)
        self.assertEqual(self.ledger()['recovery_no_progress_reads'], 0)
        self.assertEqual(self.run_hook('mino_stop_continue.py')['decision'], 'block')

    def test_recovery_envelope_is_actionable_but_unknown_writes_override_preview(self):
        guard.set_session(self.hooks, 'fixture', True, profile='testing')
        envelope = {'workflow_id': 'wf', 'state_token': 'repo-gap', 'blocked': True, 'required': False,
                    'reason': 'script_binding_missing', 'recovery': {
                        'required_action': {'action': 'inspect_existing_repo'}}}
        self.run_hook('mino_post_tool_use.py', tool_name='mcp__mino__agent_workflow_get',
                      tool_response={'continuation': envelope})
        self.assertFalse(self.ledger()['blocked'])
        self.assertEqual(self.run_hook('mino_stop_continue.py')['decision'], 'block')
        guard.set_session(self.hooks, 'fixture', True, profile='execute-only')
        self.recovery_preview()
        self.run_hook('mino_post_tool_use.py', tool_name='mcp__mino__agent_workflow_get',
                      tool_response={'continuation': {**envelope, 'state_token': 'unknown',
                                                     'unresolved_writes': ['real-write']}})
        self.assertTrue(self.ledger()['blocked'])
        self.assertEqual(self.run_hook('mino_stop_continue.py')['decision'], 'block')

    def test_large_tool_response_keeps_metrics_without_blocking_progress(self):
        self.execution()
        self.run_hook('mino_post_tool_use.py', tool_name='mcp__mino__task_get', tool_input={}, tool_response='x' * 250001)
        self.execution()
        self.assertGreater(self.ledger()['tool_text_chars'], 250000)
        stop = self.run_hook('mino_stop_continue.py')
        self.assertNotIn('mino_checkpoint', stop['reason'])
        allowed_search = self.run_hook('mino_pre_tool_use.py', tool_name='mcp__mino__tool_search', tool_input={'query': 'case'})
        self.assertEqual(allowed_search, {})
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

    def test_cumulative_metrics_do_not_block_tools_or_force_handoff(self):
        self.execution()
        for updates in ({'tool_calls': 10000}, {'tool_text_chars': 10000000},
                        {'budget_started_at': 1}):
            with self.subTest(updates=updates):
                ledger = self.ledger()
                ledger.update(updates, continuations=0, stagnant_continuations=0)
                self.ledger_path.write_text(json.dumps(ledger))
                stop = self.run_hook('mino_stop_continue.py')
                self.assertEqual(stop['decision'], 'block')
                self.assertNotIn('mino_checkpoint', stop['reason'])
                for name in ('mcp__mino__case_run', 'mcp__mino__task_get', 'Bash'):
                    args = {'client_request_id': 'metrics-' + next(iter(updates))}
                    self.assertEqual(self.run_hook('mino_pre_tool_use.py',
                                                   tool_name=name, tool_input=args), {}, name)
                    if name == 'mcp__mino__case_run':
                        self.run_hook('mino_post_tool_use.py', tool_name=name, tool_input=args,
                                      tool_response={'ok': True, 'task_id': 'metrics-task',
                                                     'client_request_id': args['client_request_id']})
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

    def test_repeated_discovery_prefers_cache_without_denying_refresh(self):
        args = {'name': 'case_run'}
        for _ in range(5):
            self.assertEqual(self.run_hook('mino_pre_tool_use.py',
                tool_name='mcp__mino__tool_search', tool_input=args), {})
        self.run_hook('mino_post_tool_use.py', tool_name='mcp__mino__tool_search',
                      tool_input=args, tool_response={'ok': True, 'data': {'schema': {}}})
        hint = self.run_hook('mino_pre_tool_use.py', tool_name='mcp__mino__tool_search',
                             tool_input=args)['hookSpecificOutput']
        self.assertNotIn('permissionDecision', hint)
        self.assertIn('agent_context.py cache', hint['additionalContext'])
        for _ in range(5):
            self.assertEqual(self.run_hook('mino_pre_tool_use.py',
                tool_name='Bash', tool_input={'command': 'rg TODO cases'}), {})

    def test_large_dispatch_retains_continuation(self):
        envelope = {'workflow_id': 'wf', 'state_token': 'dispatch', 'required': True}
        reply = {'data': {'padding': 'x' * 300000, 'continuation': envelope}}
        self.run_hook('mino_post_tool_use.py', tool_name='mcp__mino__case_run',
                      tool_response={'content': [{'type': 'text', 'text': json.dumps(reply)}]})
        self.assertTrue(self.ledger()['required'])
        self.assertEqual(self.ledger()['state_token'], 'dispatch')

    def test_distinct_local_evidence_prevents_false_stagnation(self):
        self.recovery_preview()
        for index in range(3):
            self.assertNotIn('mino_checkpoint', self.run_hook('mino_stop_continue.py')['reason'])
            self.run_hook('mino_post_tool_use.py', tool_name='Bash', tool_input={'command': 'git diff --stat'},
                          tool_response={'exit_code': 0, 'output': f'{index+1} files changed'})
            self.assertEqual(self.ledger()['stagnant_continuations'], 0)
        for _ in range(2):
            self.run_hook('mino_stop_continue.py')
            self.run_hook('mino_post_tool_use.py', tool_name='Bash', tool_input={'command': 'git diff --stat'},
                          tool_response={'exit_code': 0, 'output': '3 files changed'})
        self.assertIn('made no progress', self.run_hook('mino_stop_continue.py')['reason'])

    def test_running_or_failed_local_command_does_not_reset_stagnation(self):
        self.recovery_preview()
        for response in ({'output': 'partial', 'session_id': 1},
                         {'exit_code': 1, 'output': 'failed'},
                         {'exit_code': 0, 'output': ''}):
            ledger = self.ledger()
            ledger['stagnant_continuations'] = 2
            self.ledger_path.write_text(json.dumps(ledger))
            self.run_hook('mino_post_tool_use.py', tool_name='Bash',
                          tool_input={'command': 'git diff --stat'}, tool_response=response)
            self.assertEqual(self.ledger()['stagnant_continuations'], 2)

    def test_deep_json_local_output_does_not_crash_hook(self):
        self.recovery_preview()
        self.run_hook('mino_post_tool_use.py', tool_name='Bash',
                      tool_input={'command': 'read fixture'},
                      tool_response={'exit_code': 0, 'output': '[' * 1500 + '0' + ']' * 1500})
        self.assertEqual(self.ledger()['stagnant_continuations'], 0)

    def test_new_reason_with_known_recovery_action_stays_actionable(self):
        self.recovery_preview(reason='new_script_mapping_gap')
        self.assertFalse(self.ledger()['external_blocked'])
        self.assertIn('required_action=inspect_existing_repo', self.run_hook('mino_stop_continue.py')['reason'])
        self.recovery_preview(reason='new_script_mapping_gap', execution_state={'unresolved_write_count': 1})
        self.assertTrue(self.ledger()['external_blocked'])
        self.assertFalse(self.ledger()['recovery_action'])


if __name__ == '__main__':
    unittest.main()
