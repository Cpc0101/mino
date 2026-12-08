import copy
import sys
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import self_update as updater
import update_policy as policy


class ExpiredRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.approved = {'enabled': True, 'scout': True}
        self.schema = {'inputSchema': {'properties': {'resume_expired_deadline': {}}}}
        self.original = dict(node_id='node-fixed', operation_id='operation-fixed',
                             build_id='build-fixed', release_tag='v1', state='expired')
        self.observed = {**self.original, 'params': dict(build_id='build-fixed', release_tag='v1',
                         action='update', rollback_of='', wait_seconds=1800, reason='original reason'),
                         'deadline': 1000.25, 'dispatched_at': None, 'update_hold': False}
        self.original.update(wait_seconds=1800, reason='original reason')
        self.original['confirmed_receipt'] = self.observed

    def test_exact_original_cas_and_no_retarget(self):
        tool, reason = updater.expired_recovery(self.original, self.approved, self.schema)
        self.assertFalse(reason)
        self.assertEqual(tool['arguments'], {**self.observed['params'], 'node_id': 'node-fixed',
                         'operation_id': 'operation-fixed', 'resume_expired_deadline': 1000.25})

    def test_fail_closed(self):
        for mutation in ('revoked', 'old_server', 'missing_params', 'dispatched', 'unknown_dispatch',
                         'held', 'wrong_id', 'wrong_build', 'wrong_reason', 'wrong_wait', 'nan', 'bool_deadline', 'repeat', 'rollback'):
            with self.subTest(mutation=mutation):
                original = copy.deepcopy(self.original)
                approved, schema = dict(self.approved), copy.deepcopy(self.schema)
                receipt = original['confirmed_receipt']
                if mutation == 'revoked': approved['enabled'] = False
                elif mutation == 'old_server': schema = {}
                elif mutation == 'missing_params': receipt['params'].pop('reason')
                elif mutation == 'dispatched': receipt['dispatched_at'] = 999
                elif mutation == 'unknown_dispatch': receipt.pop('dispatched_at')
                elif mutation == 'held': receipt['update_hold'] = True
                elif mutation == 'wrong_id': receipt['operation_id'] = 'other'
                elif mutation == 'wrong_build': receipt['params']['build_id'] = 'other'
                elif mutation == 'wrong_reason': receipt['params']['reason'] = 'changed'
                elif mutation == 'wrong_wait': receipt['params']['wait_seconds'] = 1
                elif mutation == 'nan': receipt['deadline'] = float('nan')
                elif mutation == 'bool_deadline': receipt['deadline'] = True
                elif mutation == 'repeat': original['expired_recovery'] = {'deadline': 999}
                elif mutation == 'rollback': receipt['params']['action'] = 'rollback'
                tool, reason = updater.expired_recovery(original, approved, schema)
                self.assertIsNone(tool)
                self.assertTrue(reason)

    def test_run_persists_once_and_second_expiry_blocks(self):
        checks = {'check_complete': True, 'update_available': False}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'receipt.json'
            policy.atomic_write(path, {'scout_operation': self.original})
            with patch.object(updater, 'command_json') as command:
                result = updater.run_maintenance(checks, self.approved, path, scout_update_schema=self.schema)
                self.assertEqual(result['next_tool']['name'], 'scout_update')
                result = updater.run_maintenance(checks, self.approved, path, scout_update_schema=self.schema)
                command.assert_not_called()
            self.assertNotIn('next_tool', result)
            self.assertIn('Single bounded recovery', result['blocked_reason'])
            self.assertEqual(result['scout_operation']['operation_id'], 'operation-fixed')


    def test_resumed_receipt_polls_original_then_second_deadline_cannot_renew(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'receipt.json'
            policy.atomic_write(path, {'scout_operation': self.original})
            checks = {'check_complete': True}
            first = updater.run_maintenance(checks, self.approved, path, scout_update_schema=self.schema)
            marker = first['scout_operation']['expired_recovery']
            resumed = {**self.observed, 'state': 'waiting_idle', 'deadline': 2800.25,
                       'update_hold': True}
            updater.record_scout(path, resumed)
            with patch.object(updater, 'command_json') as command:
                waiting = updater.run_maintenance(checks, self.approved, path, scout_update_schema=self.schema)
                command.assert_not_called()
            self.assertEqual(waiting['next_tool'], {'name': 'scout_update_status', 'arguments': {
                'node_id': 'node-fixed', 'operation_id': 'operation-fixed'}})
            updater.record_scout(path, {**resumed, 'state': 'expired', 'update_hold': False})
            blocked = updater.run_maintenance(checks, self.approved, path, scout_update_schema=self.schema)
            self.assertNotIn('next_tool', blocked)
            self.assertEqual(blocked['scout_operation']['expired_recovery'], marker)
            self.assertIn('Single bounded recovery', blocked['blocked_reason'])

    def test_incomplete_expired_never_status_polls_or_creates_replacement(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'receipt.json'
            original = {**self.original, 'confirmed_receipt': {}}
            policy.atomic_write(path, {'scout_operation': original})
            with patch.object(updater, 'command_json') as command:
                result = updater.run_maintenance({'check_complete': True}, self.approved, path)
                command.assert_not_called()
            self.assertNotIn('next_tool', result)
            self.assertEqual(result['state'], 'failed')
            self.assertTrue(result['blocked_reason'])


if __name__ == '__main__':
    unittest.main()
