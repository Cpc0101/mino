from __future__ import annotations
import hashlib
import json
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import install_codex_guard as guard
import agent_preferences as prefs


class StartupGuardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.hooks = Path(self.tmp.name) / 'hooks.json'
        guard._apply(self.hooks)
        self.base = guard.default_script_path(self.hooks).parent
        self.key = hashlib.sha256(b'fixture-startup').hexdigest() + '.json'
        variable = 'APPDATA' if os.name == 'nt' else 'XDG_CONFIG_HOME'
        config = mock.patch.dict(os.environ, {variable: str(Path(self.tmp.name) / 'config')})
        config.start()
        self.addCleanup(config.stop)

    def hook(self, name, **args):
        r = subprocess.run([sys.executable, str(self.base / name)],
            input=json.dumps({'session_id': 'fixture-startup', **args}), text=True,
            capture_output=True, check=True)
        return json.loads(r.stdout) if r.stdout.strip() else {}

    def ledger(self):
        return json.loads((self.base / 'mino-test-runs' / self.key).read_text())

    def view(self, **changes):
        return {'task_id': 'current-task', 'revision': 1, 'source': 'external_agent',
            'intent': 'full', 'activity_plan': ['authoring', 'verification', 'report'],
            'startup_delivered': False, 'reported_status': 'running', **changes}

    def post(self, name, args, data, fail=False):
        return self.hook('mino_post_tool_use.py', tool_name='mcp__mino__tool_invoke',
            tool_input={'name': name, 'arguments': args},
            tool_response={'content': [{'type': 'text', 'text': json.dumps({'ok': not fail, 'data': data})}]})

    def arm(self, profile='testing'):
        guard.set_startup_session(self.hooks, 'fixture-startup', profile)

    def stop(self):
        return self.hook('mino_stop_continue.py', last_assistant_message='已开始，我会继续。')

    def test_preflight_and_registration_cannot_stop_in_both_profiles(self):
        for profile in ('testing', 'execute-only'):
            with self.subTest(profile=profile):
                guard.set_session(self.hooks, 'fixture-startup', False)
                self.arm(profile)
                self.assertEqual(self.stop()['decision'], 'block')
                self.post('agent_task_start', {'task_id': 'current-task'}, self.view())
                self.assertEqual(self.ledger()['startup_phase'], 'registered')
                self.assertEqual(self.stop()['decision'], 'block')

    def test_no_activation_by_read_only_or_failed_or_foreign_response(self):
        # Read-only, failed, foreign-id, and unattached Tier 1 debug responses never activate a session.
        self.post('agent_task_get', {'task_id': 'current-task'}, self.view())
        self.post('agent_task_start', {'task_id': 'current-task'}, self.view(), fail=True)
        self.post('agent_task_start', {'task_id': 'other'}, self.view())
        self.post('debug_case_execute', {'session_id': 'tier1-dbg'}, {'ok': True, 'session_id': 'tier1-dbg'})
        self.assertFalse((self.base / 'mino-test-sessions' / self.key).exists())
        # Explicit valid agent_task_start auto-binds a task-scoped guard without manual shell activation.
        self.post('agent_task_start', {'task_id': 'current-task'}, self.view())
        marker = json.loads((self.base / 'mino-test-sessions' / self.key).read_text())
        self.assertEqual(marker['scope'], 'task')
        self.assertEqual(marker['agent_task_id'], 'current-task')
        self.assertTrue(marker['auto_bound'])
        guard.set_session(self.hooks, 'fixture-startup', False)
        self.arm()
        self.post('agent_task_start', {'task_id': 'current-task'}, self.view(), fail=True)
        self.assertEqual(self.ledger()['startup_phase'], 'preflight')
        self.post('agent_task_start', {'task_id': 'other'}, self.view())
        self.assertEqual(self.ledger()['startup_phase'], 'preflight')

    def test_delivery_get_and_binding_still_need_real_progress_and_promoted_guard(self):
        self.arm()
        self.post('agent_task_start', {'task_id': 'current-task'}, self.view())
        bound = self.view(startup_delivered=True, phase='authoring', next_action='Author first locked case',
            links=[{'kind': 'workflow', 'id': 'wf-current'}])
        self.post('agent_task_event', {'task_id': 'current-task'}, bound)
        self.assertEqual(self.ledger()['startup_phase'], 'workflow_bound')
        self.assertEqual(self.stop()['decision'], 'block')
        guard.set_session(self.hooks, 'fixture-startup', True, profile='testing',
                          workflow_id='wf-current', task_id='current-task')
        flow = {'workflow_id': 'wf-current', 'continuation': {'workflow_id': 'wf-current',
            'required': True, 'state_token': 'one', 'next_action': 'author first case'}}
        self.post('agent_workflow_get', {'workflow_id': 'wf-current', 'agent_task_id': 'current-task'}, flow)
        self.assertTrue(self.ledger()['startup_pending'])
        self.post('agent_workflow_start', {'workflow_id': 'wf-current', 'agent_task_id': 'current-task'}, flow)
        self.assertFalse(self.ledger()['startup_pending'])
        # Startup hands over to the existing unfinished-workflow Stop gate, not an unrestricted final.
        self.assertEqual(self.stop()['decision'], 'block')

    def test_formal_dispatch_protocol_hands_over_without_fake_workflow_query(self):
        self.arm()
        self.post('agent_task_start', {'task_id': 'current-task'}, self.view())
        self.post('agent_task_event', {'task_id': 'current-task'}, self.view(startup_delivered=True,
            phase='verification', next_action='Dispatch', links=[{'kind': 'workflow', 'id': 'wf-current'}]))
        guard.set_session(self.hooks, 'fixture-startup', True, profile='testing',
                          workflow_id='wf-current', task_id='current-task')
        response = {'ok': True, 'agent_task_id': 'current-task', 'data': {'task_id': 'durable-execution'},
            'startup_protocol': {'contract': 'agent_startup.v1', 'task_id': 'current-task',
                'stage': 'progressing', 'phase_reported': True, 'workflow_ids': ['wf-current'],
                'startup_ready': True, 'progress_receipt': {'workflow_id': 'wf-current', 'tool': 'case.run'}}}
        self.hook('mino_post_tool_use.py', tool_name='mcp__mino__tool_invoke',
            tool_input={'name': 'case_run', 'arguments': {'agent_task_id': 'current-task'}},
            tool_response={'content': [{'type': 'text', 'text': json.dumps(response)}]})
        self.assertFalse(self.ledger()['startup_pending'])
        self.assertEqual(self.stop()['decision'], 'block')

    def test_published_design_only_closeout_does_not_require_a_fake_workflow(self):
        self.arm()
        self.post('agent_task_start', {'task_id': 'current-task'},
            self.view(activity_plan=['analysis', 'case_design']))
        self.post('agent_task_event', {'task_id': 'current-task'}, self.view(
            activity_plan=['analysis', 'case_design'], reported_status='completed',
            startup_delivered=True, phase='case_design', next_action='Published baseline delivered',
            links=[{'kind': 'design_baseline', 'id': 'published'}]))
        self.assertFalse(self.ledger()['startup_pending'])
        self.assertNotIn('decision', self.stop())

    def test_task_switch_and_expiry_disable_startup_stop(self):
        self.arm()
        self.hook('mino_user_prompt_submit.py', prompt='只检查基础设施代码，不测试')
        self.assertNotIn('decision', self.stop())
        self.arm()
        path = self.base / 'mino-test-sessions' / self.key
        marker = json.loads(path.read_text()); marker['expires_at'] = 0
        path.write_text(json.dumps(marker))
        self.assertNotIn('decision', self.stop())

    def test_new_startup_archives_old_recovery_without_reusing_scope(self):
        guard.set_session(self.hooks, 'fixture-startup', True, profile='execute-only',
                          workflow_id='old-workflow', task_id='old-task')
        path = self.base / 'mino-test-runs' / self.key
        old = self.ledger(); old['unknown_writes'] = ['original-write']; old['execution_query'] = {'revision': 'fixed'}
        path.write_text(json.dumps(old))
        self.hook('mino_user_prompt_submit.py', prompt='新QA范围，不恢复旧任务')
        self.arm()
        fresh = self.ledger()
        self.assertEqual(fresh['workflow_id'], '')
        self.assertEqual(fresh['startup_task_id'], '')
        archived = json.loads(Path(fresh['startup_previous_recovery']).read_text())
        self.assertEqual(archived['unknown_writes'], ['original-write'])
        self.assertEqual(archived['execution_query'], {'revision': 'fixed'})
        self.assertEqual(archived['workflow_id'], 'old-workflow')

    def test_stagnation_exits_have_nonfinal_checkpoint_not_success(self):
        self.arm()
        path = self.base / 'mino-test-runs' / self.key
        ledger = self.ledger(); ledger['stagnant_continuations'] = 2
        path.write_text(json.dumps(ledger))
        first = self.stop()
        self.assertEqual(first['decision'], 'block')
        self.assertIn('mino_checkpoint', first['reason'])
        self.assertTrue(self.ledger()['startup_pending'])
        self.stop()
        handoff = self.stop()
        self.assertIn('UNCONFIRMED', handoff['systemMessage'])
        self.assertTrue(self.ledger()['startup_pending'])

    def test_real_preflight_blocker_can_handoff_before_any_cloud_registration(self):
        self.arm()
        receipt = guard.record_startup_checkpoint(self.hooks, 'fixture-startup',
            'MCP OAuth metadata discovery failed', 'Repair OAuth using onboarding', ['fixture-tool-error-1'])
        self.assertFalse(receipt['final'])
        self.assertEqual(receipt['business_verdict'], 'not_evaluated')
        first = self.stop()
        self.assertEqual(first['decision'], 'block')
        self.assertIn('fixture-tool-error-1', first['reason'])
        checkpoint = self.ledger()['stop_checkpoint']
        ack = {k: checkpoint[k] for k in ('checkpoint_id', 'workflow_id', 'state_token', 'facts')}
        ack.update(final=False, summary={'actual_execution': 'No business dispatch',
            'actual_writeback': 'No writeback', 'remaining': 'Startup blocked',
            'unblock_condition': 'Repair OAuth'})
        result = self.hook('mino_stop_continue.py', last_assistant_message=json.dumps({'mino_checkpoint': ack}))
        self.assertNotIn('decision', result)
        self.assertTrue(self.ledger()['startup_pending'])

    def test_promotion_preserves_same_turn_budget_and_unknown_write_receipts(self):
        self.arm()
        self.post('agent_task_start', {'task_id': 'current-task'}, self.view())
        path = self.base / 'mino-test-runs' / self.key
        before = self.ledger()
        before.update(tool_calls=199, tool_text_chars=123456, continuations=3,
                      unknown_writes=['fixture-original-request'])
        path.write_text(json.dumps(before))
        guard.set_session(self.hooks, 'fixture-startup', True, profile='testing',
                          workflow_id='wf-current')
        after = self.ledger()
        for key in ('tool_calls', 'tool_text_chars', 'continuations', 'budget_started_at', 'unknown_writes'):
            self.assertEqual(after[key], before[key])
        self.assertEqual(after['workflow_id'], 'wf-current')
        self.assertEqual(after['agent_task_id'], 'current-task')
        self.assertTrue(after['startup_pending'])

    def test_promotion_cannot_replace_current_task_or_profile(self):
        self.arm()
        self.post('agent_task_start', {'task_id': 'current-task'}, self.view())
        before = self.ledger()
        for profile, task in (('testing', 'other'), ('execute-only', 'current-task')):
            with self.subTest(profile=profile, task=task), self.assertRaises(ValueError):
                guard.set_session(self.hooks, 'fixture-startup', True, profile=profile,
                                  workflow_id='wf-other', task_id=task)
        self.assertEqual(self.ledger(), before)

    def test_rearming_active_startup_does_not_reset_budgets_or_task(self):
        self.arm()
        self.post('agent_task_start', {'task_id': 'current-task'}, self.view())
        before = self.ledger()
        self.assertFalse(guard.set_startup_session(self.hooks, 'fixture-startup', 'testing')['changed'])
        self.assertEqual(self.ledger(), before)
        with self.assertRaises(ValueError):
            guard.set_startup_session(self.hooks, 'fixture-startup', 'testing', 'other-task')

    def test_preference_snapshot_is_preserved_through_promotion_and_reloaded_next_turn(self):
        session = 'fixture-startup'
        prefs.set_startup_think(prefs.preferences_path(), True)
        armed = guard.set_startup_session(self.hooks, session, 'testing')
        self.assertEqual(armed['agent_preferences'], {'startup_think': True, 'source': 'user'})
        prefs.set_startup_think(prefs.preferences_path(), False)
        with mock.patch.object(guard, 'read_preferences', side_effect=AssertionError('unexpected read')):
            self.assertEqual(guard.set_startup_session(self.hooks, session, 'testing')['agent_preferences'],
                             armed['agent_preferences'])
            promoted = guard.set_session(self.hooks, session, True, 'testing', 'wf-current')
            self.assertEqual(promoted['agent_preferences'], armed['agent_preferences'])
            self.assertIn('startup_think=on', promoted['startup_policy'])
            self.assertEqual(self.ledger()['agent_preferences'], armed['agent_preferences'])
        self.hook('mino_user_prompt_submit.py', prompt='继续同一个测试任务')
        resumed = guard.set_session(self.hooks, session, True)
        self.assertEqual(resumed['agent_preferences'], {'startup_think': False, 'source': 'user'})
        self.assertIn('startup_think=off', resumed['startup_policy'])
        self.assertEqual(self.ledger()['workflow_id'], 'wf-current')


if __name__ == '__main__':
    unittest.main()
