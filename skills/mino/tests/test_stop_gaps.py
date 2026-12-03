"""Regression coverage for the seven 0.1.47 early-stop audit gaps.

Fixtures execute installed hook copies, never business workflows or devices.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import install_codex_guard as guard


class StopGapTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.config = Path(self.temp.name) / 'hooks.json'
        guard._apply(self.config)
        self.session = 'gap-session'
        self.root = self.config.parent / 'hooks'
        self.key = hashlib.sha256(self.session.encode()).hexdigest()
        self.ledger_path = self.root / 'mino-test-runs' / f'{self.key}.json'
        self.marker_path = self.root / 'mino-test-sessions' / f'{self.key}.json'

    def activate(self, profile='testing', workflow='wf'):
        return guard.set_session(self.config, self.session, True, profile=profile, workflow_id=workflow)

    def event(self, script, **payload):
        result = subprocess.run([sys.executable, str(self.root / script)],
            input=json.dumps({'session_id': self.session, **payload}), text=True,
            capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout) if result.stdout.strip() else {}

    def post(self, view, tool='agent_workflow_get', gateway=False, **query):
        arguments = {'workflow_id': 'wf', **query}
        name = 'mcp__mino__' + tool
        if gateway:
            name = 'mcp__mino__tool_invoke'
            arguments = {'name': tool, 'arguments': arguments}
        return self.event('mino_post_tool_use.py', tool_name=name, tool_input=arguments,
            tool_response={'isError': False, 'content': [{'type': 'text',
                'text': json.dumps({'ok': True, 'data': view})}]})

    def envelope(self, **overrides):
        view = {'workflow_id': 'wf', 'required': True, 'state_token': 'v1', 'terminal': False,
            'paused': False, 'blocked': False, 'delivery_status': 'in_progress',
            'current_phase': 'verification', 'next_units': ['C2', 'C1'], 'next_action': 'run_formal: C2'}
        view.update(overrides)
        self.post({'continuation': view})

    def execution(self, action='run_full_manifest', **overrides):
        view = {'workflow_id': 'wf', 'revision': 7, 'case_order': 'source_desc', 'selected': 2,
                'next_action': {'action': action, 'case_id': 'C2', 'task_id': 'task',
                                'client_request_id': 'original-request'}}
        view.update(overrides)
        return view

    def ledger(self):
        return json.loads(self.ledger_path.read_text())

    def change(self, **updates):
        ledger = self.ledger()
        ledger.update(updates)
        self.ledger_path.write_text(json.dumps(ledger))

    def stop(self, message=None):
        return self.event('mino_stop_continue.py', last_assistant_message=message)

    def ack(self):
        checkpoint = self.ledger()['stop_checkpoint']
        ack = {k: checkpoint[k] for k in ('checkpoint_id', 'workflow_id', 'state_token', 'facts')}
        ack.update(final=False, summary={'actual_execution': 'No new execution verified',
            'actual_writeback': 'No new writeback confirmed', 'remaining': 'Original authorized scope is open',
            'unblock_condition': 'Resolve the recorded blocker and explicitly resume'})
        return {'mino_checkpoint': ack}

    def test_g1_live_execution_is_recorded_in_both_profiles_and_gateway(self):
        for profile in ('testing', 'execute-only'):
            for section in ('execution', 'work_package'):
                for gateway in (False, True):
                    with self.subTest(profile=profile, section=section, gateway=gateway):
                        self.activate(profile)
                        self.post(self.execution(), section=section, gateway=gateway, case_order='source_desc')
                        ledger = self.ledger()
                        self.assertFalse(ledger['checkpoint_pending'])
                        self.assertTrue(ledger['required'])
                        self.assertEqual(ledger['next_units'], ['C2'])
                        self.assertEqual(ledger['execution_query']['case_order'], 'source_desc')
                        self.assertEqual(ledger['execution_client_request_id'], 'original-request')
                        self.assertEqual(json.loads(self.marker_path.read_text())['profile'], profile)
                        self.assertEqual(self.stop()['decision'], 'block')
                        self.event('mino_user_prompt_submit.py', prompt='继续这个任务')

    def test_g1_mode_correction_preserves_authoring_and_source(self):
        self.activate('execute-only')
        self.post(self.execution(), section='execution', case_order='source_desc')
        self.change(source_snapshot='locked-source', expected_units=['C2', 'C1'], script_revision='fixed')
        self.event('mino_user_prompt_submit.py', prompt='脚本你写，继续原任务')
        self.activate('testing')
        self.post(self.execution('run_formal'), section='work_package', case_order='source_desc')
        ledger = self.ledger()
        self.assertFalse(ledger['checkpoint_pending'])
        self.assertEqual(ledger['source_snapshot'], 'locked-source')
        self.assertEqual(ledger['expected_units'], ['C2', 'C1'])
        self.assertEqual(ledger['script_revision'], 'fixed')
        self.assertEqual(self.event('mino_pre_tool_use.py', tool_name='mcp__mino__agent_workflow_start',
                                   tool_input={'stage': 'authoring'}), {})

    def test_g2_report_action_is_pending_not_terminal(self):
        for profile in ('testing', 'execute-only'):
            with self.subTest(profile=profile):
                self.activate(profile)
                self.post(self.execution('report', next_action={'action': 'report', 'rerun_completed': True}),
                    section='execution', case_order='source_desc', rerun_case_ids=['C2', 'C1'], rerun_request_id='retest')
                self.assertTrue(self.ledger()['query_complete'])
                self.assertTrue(self.ledger()['report_pending'])
                self.assertTrue(self.ledger()['required'])
                self.assertFalse(self.ledger()['terminal'])
                decision = self.stop()
                self.assertEqual(decision['decision'], 'block')
                self.assertIn('report', decision['reason'])
                self.assertIn('retest', decision['reason'])
                self.assertIn('Do not dispatch again', decision['reason'])
                guard.set_session(self.config, self.session, False)

    def test_g2_summary_without_delivery_cannot_clear_report_pending(self):
        self.activate()
        self.post(self.execution('report'), section='execution')
        self.envelope(required=False, state_token='query-done')
        self.assertTrue(self.ledger()['report_pending'])
        self.assertTrue(self.ledger()['required'])
        self.assertEqual(self.stop()['decision'], 'block')
        self.envelope(required=False, terminal=True, state_token='delivered', delivery_status='delivered_with_findings')
        self.assertFalse(self.ledger()['report_pending'])
        self.assertEqual(self.stop(), {})

    def test_g2_sealed_subset_report_requires_visible_receipt_not_whole_delivery(self):
        self.activate()
        view = self.execution('report')
        query = {'section': 'execution', 'case_order': 'source_desc',
                 'rerun_case_ids': ['C2', 'C1'], 'rerun_request_id': 'retest'}
        self.post(view, **query)
        self.post({'workflow_id': 'wf', 'report_id': 'sealed-stage', 'final': False,
                   'coverage': {'all_verified': False}}, tool='agent_workflow_report', final=False)
        self.assertFalse(self.ledger()['report_pending'])
        self.assertTrue(self.ledger()['query_delivery_confirmed'])
        self.assertFalse(self.ledger()['terminal'])
        self.assertEqual(self.stop('我会生成报告')['decision'], 'block')
        ack = self.ack()
        self.assertEqual(ack['mino_checkpoint']['facts']['checkpoint_report']['report_id'], 'sealed-stage')
        self.assertEqual(self.stop(json.dumps(ack)), {})
        self.assertEqual(self.ledger()['stop_checkpoint']['status'], 'confirmed')
        self.assertEqual(self.ledger()['execution_query']['rerun_case_ids'], ['C2', 'C1'])
        self.post(view, **query)
        self.assertFalse(self.ledger()['report_pending'], 'same query must not reopen a sealed report')

    def test_g2_failed_or_unrelated_report_does_not_confirm_scope(self):
        self.activate()
        self.post(self.execution('report'), section='execution', rerun_case_ids=['C2'], rerun_request_id='retest')
        receipt = {'workflow_id': 'wf', 'report_id': 'echo', 'final': False}
        for failure in ({'isError': True}, {'ok': False}, {'code': 500}, {'error': 'denied'}):
            self.event('mino_post_tool_use.py', tool_name='mcp__mino__agent_workflow_report',
                tool_input={'workflow_id': 'wf', 'final': False}, tool_response={**failure, 'data': receipt})
        self.post({**receipt, 'workflow_id': 'other'}, tool='agent_workflow_report', final=False)
        self.post(receipt, tool='agent_workflow_report', workflow_id='other', final=False)
        self.assertNotIn('checkpoint_report', self.ledger())
        self.assertTrue(self.ledger()['report_pending'])

    def test_new_rerun_does_not_attribute_the_old_admitted_task_to_the_new_request(self):
        self.activate('execute-only')
        self.post(self.execution('review_formal'), section='execution',
                  rerun_case_ids=['C2'], rerun_request_id='old-retest')
        self.post(self.execution(next_action={'action': 'run_full_manifest', 'client_request_id': 'new-request'}),
                  section='execution', rerun_case_ids=['C2'], rerun_request_id='new-retest')
        self.assertEqual(self.ledger()['execution_task_id'], '')
        self.assertEqual(self.ledger()['execution_client_request_id'], 'new-request')
        self.assertEqual(self.ledger()['execution_query']['rerun_request_id'], 'new-retest')

    def test_g3_identical_promises_are_rejected_then_unconfirmed_handoff_is_visible(self):
        self.activate()
        self.envelope()
        self.change(tool_calls=200, stagnant_continuations=2)
        promise = '我会继续测试，然后回写。'
        for _ in range(2):
            self.assertEqual(self.stop(promise)['decision'], 'block')
            self.assertEqual(self.ledger()['stop_checkpoint']['status'], 'requested')
        escape = self.stop(promise)
        self.assertNotIn('decision', escape)
        self.assertIn('UNCONFIRMED', escape['systemMessage'])
        self.assertIn('Retained non-final checkpoint=', escape['systemMessage'])
        self.assertIn(self.ledger()['stop_checkpoint']['checkpoint_id'], escape['systemMessage'])
        self.assertEqual(self.ledger()['stop_checkpoint']['status'], 'unconfirmed')
        self.assertTrue(self.ledger()['required'])
        self.assertFalse(self.ledger()['terminal'])
        self.assertEqual(self.ledger()['tool_calls'], 200)
        denied = self.event('mino_pre_tool_use.py', tool_name='mcp__mino__case_run', tool_input={})
        self.assertEqual(denied['hookSpecificOutput']['permissionDecision'], 'deny')

    def test_checkpoint_keeps_recovery_reads_and_local_work_available(self):
        self.activate()
        self.envelope()
        self.change(stagnant_continuations=2, execution_query={'padding': 'x' * 300000})
        requested = self.stop()
        self.assertLess(len(requested['reason']), 14000)
        facts = self.ledger()['stop_checkpoint']['facts']
        self.assertIn('facts_sha256', facts)
        for status in ('requested', 'confirmed'):
            if status == 'confirmed':
                self.assertEqual(self.stop(json.dumps(self.ack())), {})
            self.assertEqual(self.ledger()['stop_checkpoint']['status'], status)
            for tool in ('mcp__mino__task_get', 'mcp__mino__task_wait', 'mcp__mino__task_admission', 'mcp__mino__session_events',
                         'mcp__mino__case_sheet_reconcile', 'Bash'):
                self.assertEqual(self.event('mino_pre_tool_use.py', tool_name=tool, tool_input={}), {})
            self.assertEqual(self.event('mino_pre_tool_use.py', tool_name='mcp__mino__agent_workflow_execution',
                tool_input={'execution': {'action': 'adjust_budget'}}), {})
            denied = self.event('mino_pre_tool_use.py', tool_name='mcp__mino__case_run', tool_input={})
            self.assertEqual(denied['hookSpecificOutput']['permissionDecision'], 'deny')

    def test_g3_visible_ack_binds_facts_identity_and_nonfinal_summary(self):
        mutations = [('workflow_id', 'other'), ('state_token', 'old'), ('checkpoint_id', 'other'),
                     ('final', True), ('facts', {}), ('summary', {})]
        for field, value in mutations:
            with self.subTest(field=field):
                self.activate()
                self.envelope(state_token=field)
                self.change(tool_calls=200, stagnant_continuations=2)
                self.assertEqual(self.stop()['decision'], 'block')
                ack = self.ack()
                ack['mino_checkpoint'][field] = value
                self.assertEqual(self.stop(json.dumps(ack))['decision'], 'block')
                self.assertEqual(self.stop('```json\n' + json.dumps(self.ack()) + '\n```'), {})
                self.assertEqual(self.ledger()['stop_checkpoint']['status'], 'confirmed')
                self.event('mino_user_prompt_submit.py', prompt='继续同一个任务')

    def test_g3_receipt_is_invalidated_by_new_state_and_new_turn(self):
        self.activate()
        self.envelope()
        self.change(tool_calls=200, stagnant_continuations=2)
        self.stop()
        old = self.ack()
        self.envelope(state_token='v2')
        self.assertEqual(self.stop(json.dumps(old))['decision'], 'block')
        self.event('mino_user_prompt_submit.py', prompt='继续原任务')
        guard.set_session(self.config, self.session, True)
        self.assertNotIn('stop_checkpoint', self.ledger())
        self.assertTrue(self.ledger()['checkpoint_pending'])
        self.assertEqual(self.ledger()['tool_calls'], 0)
        self.change(tool_calls=200, stagnant_continuations=2)
        self.assertEqual(self.stop(json.dumps(old))['decision'], 'block')

    def test_g4_nested_unknown_identities_survive_blocker_and_resume(self):
        self.activate()
        writes = [{'attempt_id': 'unknown-a', 'task_id': 'old-task', 'unit': 'C2'}]
        view = self.execution(next_action={'action': 'blocked', 'reason_code': 'reconcile_original_attempt'},
            execution_state={'unresolved_write_count': 1, 'unresolved_writes': writes,
                'active_attempts': [{'attempt_id': 'active-a', 'task_id': 'old-task'}], 'complete': True})
        self.post(view, section='execution', case_order='source_desc')
        ledger = self.ledger()
        self.assertTrue(ledger['external_blocked'])
        self.assertEqual(ledger['unresolved_writes'], writes)
        self.assertEqual(ledger['execution_task_id'], 'old-task')
        denied = self.event('mino_pre_tool_use.py', tool_name='mcp__mino__case_run', tool_input={})
        self.assertEqual(denied['hookSpecificOutput']['permissionDecision'], 'deny')
        self.assertEqual(self.event('mino_pre_tool_use.py', tool_name='mcp__mino__task_snapshot',
            tool_input={'task_id': 'old-task'}), {})
        self.assertEqual(self.stop()['decision'], 'block')
        ack = self.ack()
        self.assertEqual(ack['mino_checkpoint']['facts']['unresolved_writes'], writes)
        self.assertEqual(self.stop(json.dumps(ack)), {})
        self.event('mino_user_prompt_submit.py', prompt='改产品代码，不继续测试')
        self.assertEqual(self.stop(), {})
        guard.set_session(self.config, self.session, True)
        self.assertEqual(self.ledger()['unresolved_writes'], writes)
        self.assertEqual(self.ledger()['execution_task_id'], 'old-task')
        self.assertTrue(self.ledger()['checkpoint_pending'])

    def test_g4_partial_views_do_not_drop_other_unknown_attempts(self):
        self.activate()
        for attempt, task in [('a1', 't1'), ('a2', 't2')]:
            self.post(self.execution(next_action={'action': 'blocked', 'reason_code': 'reconcile_original_attempt'},
                execution_state={'unresolved_write_count': 2, 'complete': False,
                    'unresolved_writes': [{'attempt_id': attempt, 'task_id': task}]}), section='execution')
        self.assertEqual({item['attempt_id'] for item in self.ledger()['unresolved_writes']}, {'a1', 'a2'})
        self.post(self.execution('report', execution_state={'complete': False, 'unresolved_writes': []}), section='execution')
        self.assertEqual(len(self.ledger()['unresolved_writes']), 2)
        self.assertTrue(self.ledger()['external_blocked'])
        self.post(self.execution('report', execution_state={'complete': True, 'unresolved_write_count': 0,
            'unresolved_writes': [], 'active_attempts': []}), section='execution')
        self.assertEqual(self.ledger()['unresolved_writes'], [])
        self.assertFalse(self.ledger()['external_blocked'])
        self.assertTrue(self.ledger()['report_pending'])

    def test_g5_fresh_activation_requires_workflow_and_profile(self):
        for profile, workflow in [('testing', ''), ('', ''), ('', 'wf')]:
            with self.subTest(profile=profile, workflow=workflow):
                with self.assertRaises(ValueError):
                    guard.set_session(self.config, self.session, True, profile=profile, workflow_id=workflow)
                self.assertFalse(self.marker_path.exists())
                self.assertFalse(self.ledger_path.exists())
        self.envelope()
        self.assertFalse(self.marker_path.exists())
        self.assertFalse(self.ledger_path.exists(), 'read-only responses cannot seed the next workflow binding')
        with self.assertRaises(ValueError):
            guard.set_session(self.config, self.session, True)
        self.assertEqual(self.stop(), {})

    def test_g5_saved_same_task_binding_and_profile_can_resume_without_arguments(self):
        self.activate('execute-only')
        self.envelope()
        self.event('mino_user_prompt_submit.py', prompt='继续原任务')
        result = guard.set_session(self.config, self.session, True)
        self.assertEqual(result['profile'], 'execute-only')
        self.assertEqual(self.ledger()['workflow_id'], 'wf')
        self.assertTrue(self.ledger()['checkpoint_pending'])
        self.assertEqual(self.stop()['decision'], 'block')

    def test_g5_legacy_passive_ledger_cannot_supply_the_missing_explicit_profile(self):
        self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
        self.ledger_path.write_text(json.dumps({'session_id': self.session, 'workflow_id': 'wf', 'required': True}))
        with self.assertRaises(ValueError):
            guard.set_session(self.config, self.session, True, workflow_id='wf')
        with self.assertRaises(ValueError):
            guard.set_session(self.config, self.session, True)
        self.assertFalse(self.marker_path.exists())
        self.activate('testing')
        self.assertTrue(self.ledger()['checkpoint_pending'])
        self.assertEqual(self.stop()['decision'], 'block')

    def test_g5_marker_only_resume_requires_a_fresh_bound_checkpoint(self):
        self.activate('execute-only')
        self.ledger_path.unlink()
        resumed = guard.set_session(self.config, self.session, True)
        self.assertEqual(resumed['profile'], 'execute-only')
        self.assertEqual(self.ledger()['session_id'], self.session)
        self.assertEqual(self.ledger()['workflow_id'], 'wf')
        self.assertTrue(self.ledger()['checkpoint_pending'])
        self.assertEqual(self.stop()['decision'], 'block')

    def test_g6_failed_wait_echo_never_changes_original_version_or_stagnation(self):
        self.activate('execute-only')
        self.post(self.execution('wait_formal'), section='execution')
        self.change(waiting_version='v1', stagnant_continuations=2)
        echo = {'task_id': 'task', 'version': 'echo-v2', 'execution_pending': False}
        for failure in ({'isError': True}, {'ok': False}, {'code': 503}, {'error': 'failed'}):
            for tool in ('task_wait', 'task_snapshot'):
                with self.subTest(failure=failure, tool=tool):
                    self.event('mino_post_tool_use.py', tool_name='mcp__mino__' + tool,
                        tool_input={'task_id': 'task'}, tool_response={'isError': False, 'content': [
                            {'type': 'text', 'text': json.dumps({**failure, 'data': echo})}]})
                    ledger = self.ledger()
                    self.assertEqual(ledger['waiting_task_id'], 'task')
                    self.assertEqual(ledger['waiting_version'], 'v1')
                    self.assertTrue(ledger['waiting_for_task'])
                    self.assertEqual(ledger['stagnant_continuations'], 2)
        self.post(echo, tool='task_wait', task_id='task')
        self.assertEqual(self.ledger()['waiting_version'], 'echo-v2')
        self.assertFalse(self.ledger()['waiting_for_task'])
        self.assertEqual(self.ledger()['stagnant_continuations'], 0)

    def test_g6_unrelated_successful_wait_does_not_select_a_task(self):
        self.activate()
        self.envelope()
        self.post({'task_id': 'other', 'version': 'v2', 'execution_pending': True}, tool='task_wait', task_id='other')
        self.assertNotIn('waiting_task_id', self.ledger())

    def test_g7_concurrent_posts_preserve_every_call_and_text_cost(self):
        for sample in range(3):
            with self.subTest(sample=sample):
                self.activate()
                self.envelope(state_token=f'concurrent-{sample}')
                before = self.ledger()
                def post(index):
                    return self.event('mino_post_tool_use.py', tool_name='mcp__mino__tool_search',
                        tool_input={'query': 'x'}, tool_response={'ok': True, 'data': 'abc'})
                with ThreadPoolExecutor(max_workers=16) as pool:
                    list(pool.map(post, range(40)))
                self.assertEqual(self.ledger()['tool_calls'], before['tool_calls'] + 40)
                self.assertEqual(self.ledger()['tool_text_chars'], before['tool_text_chars'] + 160)
                self.event('mino_user_prompt_submit.py', prompt='继续原测试任务')

    def test_g7_prompt_and_posts_are_one_transaction_without_reactivation_or_lost_ids(self):
        self.activate()
        self.envelope()
        self.change(unresolved_writes=[{'attempt_id': 'original', 'task_id': 'original-task'}])
        def action(index):
            if index == 0:
                return self.event('mino_user_prompt_submit.py', prompt='部署产品，不继续测试')
            return self.post({'continuation': {'workflow_id': 'wf', 'state_token': f'late-{index}',
                'required': True, 'terminal': False, 'paused': False, 'blocked': False}})
        with ThreadPoolExecutor(max_workers=12) as pool:
            list(pool.map(action, range(24)))
        self.assertFalse(self.marker_path.exists())
        self.assertTrue(self.ledger()['awaiting_classification'])
        self.assertEqual(self.ledger()['unresolved_writes'], [{'attempt_id': 'original', 'task_id': 'original-task'}])
        self.assertEqual(self.stop(), {})
        before = deepcopy(self.ledger())
        self.post({'continuation': {'workflow_id': 'other', 'state_token': 'other', 'required': True}})
        self.assertEqual(self.ledger(), before)

    def test_g7_active_rebinding_and_posts_share_the_same_transaction_lock(self):
        self.activate('execute-only')
        self.envelope()
        before = self.ledger()['tool_calls']
        def action(index):
            if index % 5 == 0:
                return guard.set_session(self.config, self.session, True)
            return self.event('mino_post_tool_use.py', tool_name='mcp__mino__tool_search',
                tool_input={'query': str(index)}, tool_response={'ok': True})
        with ThreadPoolExecutor(max_workers=16) as pool:
            list(pool.map(action, range(50)))
        self.assertEqual(self.ledger()['tool_calls'], before + 40)
        self.assertEqual(json.loads(self.marker_path.read_text())['profile'], 'execute-only')

    def test_g7_concurrent_stop_decisions_do_not_lose_continuations_or_checkpoint_attempts(self):
        self.activate()
        self.envelope()
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(lambda _: self.stop('我会继续'), range(8)))
        ledger = self.ledger()
        self.assertEqual(ledger['continuations'], 2)
        self.assertEqual(ledger['stagnant_continuations'], 2)
        self.assertEqual(ledger['stop_checkpoint']['corrections'], 2)
        self.assertEqual(ledger['stop_checkpoint']['status'], 'unconfirmed')
        self.assertEqual(sum(result.get('decision') == 'block' for result in results), 4)
        self.assertEqual(sum('UNCONFIRMED' in result.get('systemMessage', '') for result in results), 4)


if __name__ == '__main__':
    unittest.main()
