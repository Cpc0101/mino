from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
from exec_startup import EXEC_INSTRUCTION, StartupAudit, audit_file

TASK = 'fixture-current'
BOARD = 'https://fixture.invalid/testing/agents?agentTask=' + TASK
STARTUP = '已开始：隔离验证\n实时任务看板：' + BOARD


def success(data):
    return {'content': [{'type': 'text', 'text': json.dumps({'ok': True, 'data': data})}]}


def call(name, args, data, ident=None, outer=None):
    return {'type': 'item.completed', 'item': {'type': 'mcp_tool_call',
        'id': ident, 'server': 'mino', 'tool': 'tool_invoke',
        'arguments': {'name': name, 'arguments': args, **(outer or {})}, 'result': success(data)}}


def registration(**changes):
    data = {'task_id': TASK, 'source': 'external_agent', 'requires_visible_startup': True,
            'activity_plan': ['preparation', 'verification', 'report'],
            'board_url': BOARD, 'startup_message': STARTUP, **changes}
    return call('agent_task_start', {'task_id': TASK}, data, 'start')


def announcement(phase='commentary'):
    return {'type': 'item.completed', 'item': {'type': 'agent_message', 'id': 'announcement',
        'text': STARTUP.replace(BOARD, '[看板](' + BOARD + ')'), 'phase': phase}}


def delivery(**changes):
    return call('agent_task_event', {'task_id': TASK, 'startup_delivered': True,
                                   'summary': '已发送 ' + BOARD, 'phase': 'preparation', 'next_action': 'Bind owned workflow', **changes},
                {'task_id': TASK, 'startup_delivered': True, 'phase': 'preparation', 'next_action': 'Bind owned workflow'}, 'delivery')


def work(**changes):
    return call('agent_workflow_start', {'workflow_id': 'fixture-wf'},
                {'workflow_id': 'fixture-wf', 'next_action': {'action': 'prepare'}},
                'work', {'agent_task_id': TASK, **changes})


def binding():
    return call('agent_task_link', {'task_id': TASK, 'kind': 'workflow', 'reference': 'fixture-wf'},
        {'task_id': TASK, 'phase': 'preparation', 'links': [{'kind': 'workflow', 'id': 'fixture-wf'}]}, 'binding')


def closeout():
    return call('agent_task_event', {'task_id': TASK, 'status': 'completed', 'summary': 'Current scope delivered'},
        {'task_id': TASK, 'reported_status': 'completed'}, 'closeout')


def run_audit(*rows):
    audit = StartupAudit()
    for row in rows:
        audit.consume(row)
    audit.consume({'type': 'turn.completed'})
    return audit.receipt()


class ExecStartupAuditTests(unittest.TestCase):
    def assertNotBusinessPass(self, receipt):
        self.assertEqual(receipt['business_verdict'], 'not_evaluated')
        self.assertFalse(receipt['automatic_resume'])
        self.assertFalse(receipt['writes_replayed'])

    def test_startup_only_final_is_rejected_even_with_clean_completion(self):
        result = run_audit(registration(), announcement('final_answer'))
        self.assertFalse(result['ok'])
        self.assertTrue(result['task_complete'])
        self.assertEqual(result['reason_code'], 'startup_only_completion')
        self.assertEqual(result['tasks'][0]['message_phase'], 'final_answer')
        self.assertNotBusinessPass(result)

    def test_commentary_delivery_and_current_task_work_continue(self):
        result = run_audit(registration(), announcement(), delivery(), binding(), work(), closeout())
        self.assertTrue(result['ok'])
        self.assertEqual(result['tasks'][0]['stage'], 'completed_protocol')
        self.assertNotBusinessPass(result)

    def test_lookup_after_delivery_cannot_finish_startup(self):
        query = call('agent_workflow_get', {'workflow_id': 'fixture-wf'},
            {'workflow_id': 'fixture-wf'}, 'query', {'agent_task_id': TASK})
        result = run_audit(registration(), announcement(), delivery(), binding(), query)
        self.assertFalse(result['ok'])
        self.assertEqual(result['reason_code'], 'startup_chain_incomplete')

    def test_phase_without_next_action_is_not_a_complete_startup_milestone(self):
        row = delivery()
        row['item']['result'] = success({'task_id': TASK, 'startup_delivered': True,
                                       'phase': 'preparation', 'next_action': ''})
        result = run_audit(registration(), announcement(), row, binding(), work(), closeout())
        self.assertFalse(result['ok'])
        self.assertEqual(result['reason_code'], 'startup_chain_incomplete')

    def test_actual_progress_without_closeout_still_cannot_finish_long_exec(self):
        result = run_audit(registration(), announcement(), delivery(), binding(), work())
        self.assertFalse(result['ok'])
        self.assertEqual(result['reason_code'], 'long_task_completion_unverified')
        self.assertEqual(result['tasks'][0]['stage'], 'continued_after_startup')

    def test_explicit_resume_is_audited_without_passive_get_activation(self):
        row = call('agent_task_get', {'task_id': TASK}, {'task_id': TASK, 'source': 'external_agent',
            'requires_visible_startup': False, 'startup_delivered': True, 'phase': 'preparation',
            'activity_plan': ['preparation', 'verification', 'report'], 'links': [{'kind': 'workflow', 'id': 'fixture-wf'}]})
        audit = StartupAudit(TASK, 'fixture-wf')
        audit.consume(row); audit.consume({'type': 'turn.completed'})
        self.assertTrue(audit.receipt()['applicable'])
        self.assertFalse(audit.receipt()['ok'])
        self.assertFalse(run_audit(row)['applicable'])

    def test_recovered_transport_notice_does_not_destroy_verified_closeout(self):
        result = run_audit(registration(), announcement(), delivery(), binding(), work(),
                           {'type': 'error', 'message': 'Transient transport reconnect'}, closeout())
        self.assertTrue(result['ok'])
        self.assertEqual(result['transport_errors'], 1)

    def test_startup_declared_without_actual_message_does_not_count(self):
        result = run_audit(registration(), delivery(), work())
        self.assertFalse(result['ok'])
        self.assertEqual(result['tasks'][0]['delivery_line'], 0)

    def test_board_url_is_required_in_delivery_summary(self):
        result = run_audit(registration(), announcement(), delivery(summary='sent'), work())
        self.assertFalse(result['ok'])

    def test_heartbeat_discovery_unrelated_or_failed_work_are_not_continuation(self):
        for name, task_id in [('agent_task_heartbeat', TASK), ('tool_search', TASK),
                              ('agent_task_get', TASK), ('agent_workflow_get', 'another-task'),
                              ('unknown_write', TASK)]:
            with self.subTest(name=name, task_id=task_id):
                row = call(name, {'agent_task_id': task_id}, {'task_id': task_id}, 'not-work')
                result = run_audit(registration(), announcement(), delivery(), row)
                self.assertFalse(result['ok'])
        row = work()
        row['item']['result'] = {'ok': False, 'content': success({'task_id': TASK})['content']}
        self.assertFalse(run_audit(registration(), announcement(), delivery(), row)['ok'])

    def test_outer_and_inner_error_cannot_be_laundered(self):
        for result in ({'isError': True, **success({'task_id': TASK})},
                       {'ok': False, 'structuredContent': {'ok': True, 'data': {'task_id': TASK}}},
                       {'content': [{'type': 'text', 'text': json.dumps({'ok': False,
                           'data': {'ok': True, 'data': {'task_id': TASK}}})}]}):
            with self.subTest(result=result):
                row = work()
                row['item']['result'] = result
                self.assertFalse(run_audit(registration(), announcement(), delivery(), row)['ok'])

    def test_conflicting_task_bindings_are_rejected(self):
        row = call('agent_task_event', {'task_id': 'other', 'startup_delivered': True,
                    'summary': BOARD}, {'task_id': TASK, 'startup_delivered': True},
                    'conflict', {'agent_task_id': TASK})
        self.assertFalse(run_audit(registration(), announcement(), row, work())['ok'])
        row = call('agent_workflow_get', {'agent_task_id': 'other'}, {'workflow_id': 'wf'},
                    'conflict', {'agent_task_id': TASK})
        self.assertFalse(run_audit(registration(), announcement(), delivery(), row)['ok'])

    def test_resumed_read_only_or_internal_task_does_not_activate_audit(self):
        row = registration()
        row['item']['arguments']['arguments']['resume_task_id'] = TASK
        for example in (row, registration(source='tool_call'),
                        registration(requires_visible_startup=False),
                        registration(activity_plan=['analysis']),
                        registration(registration={'new_task_created': False}),
                        call('agent_task_get', {'task_id': TASK},
                             {'task_id': TASK, 'requires_visible_startup': True})):
            with self.subTest(example=example):
                result = run_audit(example)
                self.assertTrue(result['ok'])
                self.assertFalse(result['applicable'])

    def test_real_accepted_blocker_is_checkpoint_not_pass(self):
        row = call('agent_task_event', {'task_id': TASK, 'status': 'waiting_user',
                    'summary': 'Missing fixture credential', 'next_action': 'Await credential'},
                    {'task_id': TASK, 'reported_status': 'waiting_user'}, 'blocker')
        result = run_audit(registration(), row)
        self.assertTrue(result['ok'])
        self.assertEqual(result['tasks'][0]['stage'], 'explicit_checkpoint')
        self.assertNotBusinessPass(result)
        row['item']['result'] = success({'task_id': TASK, 'reported_status': 'running'})
        self.assertFalse(run_audit(registration(), row)['ok'])

    def test_duplicate_rollout_events_are_deduplicated(self):
        rows = [registration(), announcement(), delivery(), binding(), work(), closeout()]
        audit = StartupAudit()
        for row in rows:
            item = row['item']
            if item['type'] == 'mcp_tool_call':
                audit.consume({'type': 'response_item', 'payload': {'type': 'function_call',
                    'name': 'tool_invoke', 'namespace': 'mcp__mino',
                    'call_id': item['id'], 'arguments': json.dumps(item['arguments'])}})
                audit.consume({'type': 'event_msg', 'payload': {'type': 'item_completed', 'item': item}})
                audit.consume({'type': 'response_item', 'payload': {'type': 'function_call_output',
                    'call_id': item['id'], 'output': json.dumps(item['result'])}})
            else:
                audit.consume(row)
        audit.consume({'type': 'event_msg', 'payload': {'type': 'task_complete'}})
        result = audit.receipt()
        self.assertTrue(result['ok'])
        self.assertEqual(len(result['tasks']), 1)
        self.assertEqual(audit.pending_calls, {})

    def test_response_item_only_stream_is_supported(self):
        audit = StartupAudit()
        for index, row in enumerate((registration(), announcement(), delivery(), binding(), work(), closeout())):
            item = row['item']
            if item['type'] == 'agent_message':
                audit.consume({'type': 'response_item', 'payload': {'type': 'message',
                    'role': 'assistant', 'content': [{'type': 'output_text', 'text': STARTUP}]}})
            else:
                audit.consume({'type': 'response_item', 'payload': {'type': 'function_call',
                    'name': 'mcp__mino__tool_invoke', 'call_id': str(index),
                    'arguments': json.dumps(item['arguments'])}})
                audit.consume({'type': 'response_item', 'payload': {'type': 'function_call_output',
                    'call_id': str(index), 'output': json.dumps(item['result'])}})
        audit.consume({'type': 'turn.completed'})
        self.assertTrue(audit.receipt()['ok'])

    def test_repeated_delivery_cannot_erase_completed_handoff(self):
        second = delivery()
        second['item']['id'] = 'delivery2'
        self.assertTrue(run_audit(registration(), announcement(), delivery(), binding(), work(), closeout(), second)['ok'])

    def test_multiple_new_tasks_must_all_continue(self):
        row = registration(task_id='other')
        row['item']['arguments']['arguments']['task_id'] = 'other'
        row['item']['id'] = 'start-other'
        result = run_audit(registration(), announcement(), delivery(), binding(), work(), closeout(), row)
        self.assertFalse(result['ok'])
        self.assertEqual(result['incomplete_task_ids'], ['other'])

    def test_design_only_closeout_does_not_force_formal_execution(self):
        final = call('agent_task_event', {'task_id': TASK, 'status': 'completed'},
            {'task_id': TASK, 'reported_status': 'completed', 'phase': 'case_design',
             'next_action': 'Published design delivered', 'links': [{'kind': 'design_baseline', 'id': 'published'}]}, 'design-closeout')
        result = run_audit(registration(activity_plan=['analysis', 'case_design']), announcement(), delivery(), final)
        self.assertTrue(result['ok'])
        self.assertEqual(result['tasks'][0]['completion_path'], 'published_design_baseline')
        self.assertNotBusinessPass(result)

    def test_missing_termination_transport_failure_and_malformed_stream(self):
        self.assertEqual(StartupAudit().receipt()['reason_code'], 'exec_not_completed')
        self.assertEqual(run_audit({'type': 'turn.failed'})['reason_code'], 'exec_transport_error')
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'events'
            path.write_text('bad-json\n' + json.dumps({'type': 'turn.completed'}) + '\n')
            self.assertEqual(audit_file(path)['reason_code'], 'event_stream_invalid')


class ExecStartupRunnerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.prompt = self.root / 'prompt.txt'
        self.prompt.write_text('Only offline validation. Do not dispatch business cases.')
        self.fake = self.root / 'codex-fixture'
        self.events = self.root / 'events.jsonl'
        self.receipt = self.root / 'receipt.json'

    def fixture(self, rows, code=0):
        self.fake.write_text('#!' + sys.executable + '\nimport json,sys\nfrom pathlib import Path\n'
            + "p=Path(__file__).with_name('invocations.jsonl')\n"
            + "with p.open('a') as f: f.write(json.dumps({'argv':sys.argv[1:],'stdin':sys.stdin.read()})+'\\n')\n"
            + 'for row in ' + repr(rows) + ': print(json.dumps(row),flush=True)\n'
            + 'sys.exit(' + str(code) + ')\n')
        self.fake.chmod(0o700)

    def run_runner(self, *extra):
        config_variable = 'APPDATA' if os.name == 'nt' else 'XDG_CONFIG_HOME'
        return subprocess.run([sys.executable, str(SCRIPTS / 'run_codex_exec.py'),
            '--codex', str(self.fake), '--cwd', str(self.root), '--model', 'fixture-model',
            '--prompt-file', str(self.prompt), '--events', str(self.events),
            '--receipt', str(self.receipt), *extra], text=True, capture_output=True, timeout=15,
            env={**os.environ, config_variable: str(self.root / 'config')})

    def test_clean_child_startup_only_exit_becomes_nonzero_without_retry(self):
        self.fixture([registration(), announcement('final_answer'), {'type': 'turn.completed'}])
        result = self.run_runner('--require-startup')
        self.assertEqual(result.returncode, 2, result.stderr)
        receipt = json.loads(self.receipt.read_text())
        self.assertEqual(receipt['codex_exit_code'], 0)
        self.assertEqual(receipt['reason_code'], 'startup_only_completion')
        self.assertEqual(len((self.root / 'invocations.jsonl').read_text().splitlines()), 1)
        self.assertEqual(self.events.read_text(), result.stdout)
        self.assertEqual(self.events.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.receipt.stat().st_mode & 0o777, 0o600)

    def test_valid_continuation_preserves_model_cwd_request_and_native_arguments(self):
        self.fixture([registration(), announcement(), delivery(), binding(), work(), closeout(), {'type': 'turn.completed'}])
        result = self.run_runner('--require-startup', '--codex-arg=--ephemeral',
                                 '--codex-arg=-c', '--codex-arg=mcp_servers.mino.enabled=false')
        self.assertEqual(result.returncode, 0, result.stderr)
        invocation = json.loads((self.root / 'invocations.jsonl').read_text())
        self.assertEqual(invocation['argv'], ['exec', '--json', '--cd', str(self.root.resolve()),
            '--model', 'fixture-model', '--ephemeral', '-c', 'mcp_servers.mino.enabled=false', '-'])
        self.assertIn(EXEC_INSTRUCTION, invocation['stdin'])
        self.assertIn('startup_think=off', invocation['stdin'])
        self.assertTrue(invocation['stdin'].endswith(self.prompt.read_text()))
        self.assertEqual(json.loads(self.receipt.read_text())['business_verdict'], 'not_evaluated')

    def test_user_enabled_startup_think_is_policy_not_a_model_flag(self):
        self.fixture([{'type': 'turn.completed'}])
        path = self.root / 'config' / 'mino' / 'agent-preferences.json'
        path.parent.mkdir(parents=True)
        path.write_text('{"schema":1,"startup_think":true}')
        result = self.run_runner()
        self.assertEqual(result.returncode, 0, result.stderr)
        invocation = json.loads((self.root / 'invocations.jsonl').read_text())
        self.assertIn('startup_think=on', invocation['stdin'])
        self.assertEqual(invocation['argv'], ['exec', '--json', '--cd', str(self.root.resolve()),
                                             '--model', 'fixture-model', '-'])
        receipt = json.loads(self.receipt.read_text())
        self.assertEqual(receipt['launcher_agent_preferences'], {'startup_think': True, 'source': 'user'})
        self.assertFalse(receipt['applicable'])

    def test_completed_development_is_allowed_unless_registration_required(self):
        self.fixture([{'type': 'turn.completed'}])
        result = self.run_runner()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.events.unlink(); self.receipt.unlink()
        result = self.run_runner('--require-startup')
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(self.receipt.read_text())['reason_code'], 'startup_receipt_missing')

    def test_failed_child_preserves_nonzero_exit(self):
        self.fixture([{'type': 'turn.failed'}], code=7)
        result = self.run_runner()
        self.assertEqual(result.returncode, 7)
        self.assertEqual(json.loads(self.receipt.read_text())['reason_code'], 'codex_process_failed')

    def test_existing_evidence_is_never_overwritten(self):
        self.fixture([])
        self.events.write_text('original evidence')
        result = self.run_runner()
        self.assertEqual(result.returncode, 2)
        self.assertEqual(self.events.read_text(), 'original evidence')
        self.assertFalse((self.root / 'invocations.jsonl').exists())

    def test_reserved_and_resume_arguments_rejected_before_child(self):
        self.fixture([])
        for arg in ('resume', '--model=other', '--cd=/tmp', '--json', '--worktree', '--remote=other', '-mother', '-C/tmp', '-oother', '--'):
            with self.subTest(arg=arg):
                result = self.run_runner('--codex-arg=' + arg)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertFalse((self.root / 'invocations.jsonl').exists())

    def test_large_prompt_and_early_child_exit_do_not_deadlock(self):
        self.prompt.write_text('x' * 1048576)
        rows = [registration(), announcement('final_answer'), {'type': 'turn.completed'}]
        self.fake.write_text('#!' + sys.executable + '\nimport json\n'
            + 'for row in ' + repr(rows) + ': print(json.dumps(row),flush=True)\n')
        self.fake.chmod(0o700)
        result = self.run_runner('--require-startup')
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(self.receipt.read_text())['reason_code'], 'startup_only_completion')

    def test_interrupt_reports_execution_unknown_without_resume(self):
        self.fake.write_text('#!' + sys.executable + '\nimport os,signal,time\n'
            + 'time.sleep(0.1)\nos.kill(os.getppid(),signal.SIGINT)\ntime.sleep(30)\n')
        self.fake.chmod(0o700)
        result = self.run_runner()
        self.assertEqual(result.returncode, 130, result.stderr)
        receipt = json.loads(self.receipt.read_text())
        self.assertEqual(receipt['reason_code'], 'runner_interrupted_execution_unknown')
        self.assertFalse(receipt['automatic_resume'])
        self.assertFalse(receipt['writes_replayed'])

    def test_launch_error_still_has_failure_receipt(self):
        result = self.run_runner()
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(self.receipt.read_text())['reason_code'], 'runner_error:FileNotFoundError')


if __name__ == '__main__':
    unittest.main()
