from pathlib import Path
import json
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import agent_context
import install_codex_guard as guard


class VerdictWatchdogTests(unittest.TestCase):
    def test_activity_and_debug_do_not_reset_business_clock(self):
        state = guard._STATE
        ledger = {'budget_started_at': 1000, 'tool_calls': 1, 'first_dispatch_at': 1000, 'waiting_for_task': True}
        progress = {'authority': 'original_admitted_formal_receipts', 'formal_case_verdicts': 0,
                    'decision_fingerprint': 'empty', 'all_targets_decided': False}
        with patch.object(state.time, 'time', return_value=1000):
            state.observe_business_progress(ledger, progress)
        ledger.update(tool_calls=10, last_agent_progress_at=1301)
        with patch.object(state.time, 'time', return_value=1301):
            state.observe_business_progress(ledger, progress)
            self.assertIn('verdict stalled', state.agent_watchdog_note(ledger))
            state.observe_business_progress(ledger, {**progress, 'authority': 'agent_reported', 'formal_case_verdicts': 99})
            self.assertEqual(ledger['business_progress']['formal_case_verdicts'], 0)
            state.observe_business_progress(ledger, {**progress, 'formal_case_verdicts': 1, 'decision_fingerprint': 'receipt-1'})
            self.assertEqual(state.agent_watchdog_note(ledger), '')
        with patch.object(state.time, 'time', return_value=1602):
            ledger['tool_calls'] = 12
            state.observe_business_progress(ledger, {**progress, 'formal_case_verdicts': 1, 'decision_fingerprint': 'receipt-2'})
            self.assertEqual(ledger['last_business_progress_at'], 1602)
            self.assertEqual(state.agent_watchdog_note(ledger), '')
        with patch.object(state.time, 'time', return_value=1650):
            state.observe_business_progress(ledger, {**progress, 'formal_case_verdicts': 2, 'decision_fingerprint': 'receipts-2'})
        with patch.object(state.time, 'time', return_value=1700):
            state.observe_business_progress(ledger, {**progress, 'formal_case_verdicts': 1, 'decision_fingerprint': 'removed-by-pending-rerun'})
            self.assertEqual(ledger['last_business_progress_at'], 1650)

    def test_execute_only_recovery_preserves_raw_checkpoint_and_unknown_write(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); hooks = root / 'hooks.json'
            guard._apply(hooks)
            guard.set_session(hooks, 'fixture-recovery', True, profile='execute-only', workflow_id='w')
            base = guard.default_script_path(hooks).parent
            path = base / 'mino-test-runs' / (guard._STATE.session_key('fixture-recovery') + '.json')
            ledger = json.loads(path.read_text())
            ledger.update(current_phase='authoring', unknown_writes=['original'], execution_task_id='run',
                          execution_client_request_id='request', next_action='implement: C1')
            path.write_text(json.dumps(ledger))
            context = guard._STATE.compact_agent_context('fixture-recovery', base)
            self.assertFalse(context['mode_alignment']['aligned'])
            self.assertEqual(context['checkpoint']['current_phase'], 'binding_recovery')
            self.assertEqual(context['checkpoint']['unknown_writes'], ['original'])
            self.assertEqual(context['checkpoint']['execution_client_request_id'], 'request')
            self.assertEqual(json.loads(path.read_text())['current_phase'], 'authoring')
            data = {'workflow_id': 'w', 'case_id': 'C1', 'stage': 'authoring', 'next_action': 'inspect',
                    'facts_hash': 'f', 'evidence_refs': ['fixture-inspection']}
            with self.assertRaisesRegex(ValueError, 'execute-only'):
                agent_context.checkpoint(base, 'fixture-recovery', data)
            saved = agent_context.checkpoint(base, 'fixture-recovery', {**data, 'stage': 'binding_recovery'})
            self.assertEqual(saved['business_verdict'], 'not_evaluated')
            self.assertFalse(saved['retry_same_probe'])


if __name__ == '__main__':
    unittest.main()
