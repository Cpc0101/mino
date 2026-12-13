from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import install_native_guard as native
import install_codex_guard as engine


class NativeGuardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)

    def install(self, client):
        self.client = client
        self.paths = native.layout(client, self.home)
        result = native.apply(client, self.home)
        self.assertEqual(result['state'], 'current')
        return result

    def hook(self, event, **values):
        payload = {'hook_event_name': event, **values}
        if self.client == 'cursor':
            payload.setdefault('conversation_id', 'fixture')
            payload.setdefault('generation_id', 'turn-1')
        else:
            payload.setdefault('session_id', 'fixture')
        result = subprocess.run([sys.executable, str(self.paths['adapter']), '--client', self.client],
                                input=json.dumps(payload), text=True, capture_output=True, timeout=90)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def activate(self, startup=False, profile='testing'):
        if startup:
            engine.set_startup_session(self.paths['engine'], 'fixture', profile)
        else:
            engine.set_session(self.paths['engine'], 'fixture', True, profile, 'wf-1')

    def marker(self):
        return self.paths['adapter'].parent / 'mino-test-sessions' / (hashlib.sha256(b'fixture').hexdigest() + '.json')

    def denied(self, result):
        return result.get('permission') == 'deny' or result.get('hookSpecificOutput', {}).get('permissionDecision') == 'deny'

    def post(self):
        continuation = {'required': True, 'workflow_id': 'wf-1', 'original_goal': 'fixture',
                        'plan_hash': 'hash', 'current_phase': 'verification', 'next_action': 'run',
                        'next_units': ['C1'], 'state_token': 'original', 'terminal': False,
                        'paused': False, 'blocked': False, 'reason': '', 'delivery_status': 'in_progress',
                        'server_can_autostart': False}
        result = {'summary': {'continuation': continuation}}
        if self.client == 'cursor':
            return self.hook('afterMCPExecution', tool_name='agent_workflow_get', mcp_server_name='mino',
                             tool_input=json.dumps({'workflow_id': 'wf-1'}), result_json=json.dumps(result))
        return self.hook('PostToolUse', tool_name='mcp__mino__agent_workflow_get',
                         tool_input={'workflow_id': 'wf-1'}, tool_response=result)

    def test_install_idempotent_preserves_unrelated_settings_and_routing(self):
        for client in ['cursor', 'claude']:
            with self.subTest(client=client):
                paths = native.layout(client, self.home)
                paths['config'].parent.mkdir(parents=True)
                event = 'stop' if client == 'cursor' else 'Stop'
                external = {'command': 'echo external'} if client == 'cursor' else {'hooks': [{'type': 'command', 'command': 'echo external'}]}
                original = {'permissions': {'allow': ['Read']}, 'hooks': {event: [external]}}
                paths['config'].write_text(json.dumps(original))
                paths['routing'].write_text('# Existing instructions\nKeep this.\n')
                self.install(client)
                self.assertEqual(json.loads(paths['config'].read_text())['permissions'], original['permissions'])
                self.assertEqual(json.loads(paths['config'].read_text())['hooks'][event][0], external)
                self.assertTrue(paths['routing'].read_text().startswith('# Existing instructions\nKeep this.\n'))
                before = paths['config'].read_bytes()
                native.apply(client, self.home)
                self.assertEqual(before, paths['config'].read_bytes())
                self.assertFalse(self.marker().exists())

    def test_native_session_context_contains_route_identity_and_client_activation(self):
        for client in ['cursor', 'claude']:
            with self.subTest(client=client):
                self.install(client)
                result = self.hook('sessionStart' if client == 'cursor' else 'SessionStart', source='startup')
                context = result.get('additional_context') or result['hookSpecificOutput']['additionalContext']
                self.assertIn('Development-time real-device validation', context)
                self.assertIn('Real session_id="fixture"', context)
                self.assertIn('--client ' + client, context)
                self.assertFalse(self.marker().exists())

    def test_non_testing_device_commands_pass_then_explicit_qa_blocks_then_switch_passes(self):
        for client in ['cursor', 'claude']:
            with self.subTest(client=client):
                self.install(client)
                prompt_event = 'beforeSubmitPrompt' if client == 'cursor' else 'UserPromptSubmit'
                tool_event = 'preToolUse' if client == 'cursor' else 'PreToolUse'
                tool = 'Shell' if client == 'cursor' else 'Bash'
                self.hook(prompt_event, prompt='继续开发与实机验证，不是业务测试')
                payload = {'tool_name': tool, 'tool_input': {'command': 'adb shell input tap 10 20'}}
                self.assertFalse(self.denied(self.hook(tool_event, **payload)))
                self.activate()
                self.assertTrue(self.denied(self.hook(tool_event, **payload)))
                self.assertFalse(self.denied(self.hook(tool_event, tool_name=tool, tool_input={'command': 'git status'})))
                self.hook(prompt_event, prompt='只修复产品接口和截图检查')
                self.assertFalse(self.marker().exists())
                self.assertFalse(self.denied(self.hook(tool_event, **payload)))
                self.assertEqual(self.hook('stop' if client == 'cursor' else 'Stop', status='completed'), {})

    def test_execute_only_gateway_normalization_and_read_only_no_activation(self):
        for client in ['cursor', 'claude']:
            with self.subTest(client=client):
                self.install(client)
                self.post()
                self.assertFalse(self.marker().exists())
                if client == 'cursor':
                    self.hook('beforeSubmitPrompt', prompt='运行已实现用例')
                self.activate(profile='execute-only')
                args = {'name': 'agent_workflow_init', 'arguments': {'project_id': 'p'}}
                result = self.hook('beforeMCPExecution', mcp_server_name='mino', tool_name='tool_invoke', tool_input=json.dumps(args)) if client == 'cursor' else self.hook('PreToolUse', tool_name='mcp__mino__tool_invoke', tool_input=args)
                self.assertTrue(self.denied(result), result)
                self.post()
                key = hashlib.sha256(b'fixture').hexdigest() + '.json'
                ledger = self.paths['adapter'].parent / 'mino-test-runs' / key
                self.assertEqual(json.loads(ledger.read_text())['state_token'], 'original')

    def test_native_prompt_routes_detachment_context_and_prunes(self):
        self.install('claude')
        self.activate()
        result = self.hook('UserPromptSubmit', prompt='switch to development')
        self.assertIn('wf-1', result['hookSpecificOutput']['additionalContext'])
        self.assertFalse(self.marker().exists())
        self.assertTrue((self.paths['adapter'].parent / '.mino-state-prune.json').exists())

    def test_cursor_late_completions_do_not_replace_the_new_generation(self):
        self.install('cursor')
        self.hook('beforeSubmitPrompt', prompt='development')
        self.hook('afterAgentResponse', text='not testing')
        record = self.paths['adapter'].parent / 'mino-native-turns' / self.marker().name
        self.assertEqual(json.loads(record.read_text())['last_response'], '')
        self.hook('beforeSubmitPrompt', generation_id='turn-2', prompt='QA')
        self.activate()
        self.hook('afterAgentResponse', generation_id='turn-2', text='current observation')
        self.hook('afterAgentResponse', text='old observation')
        self.assertEqual(self.hook('stop', status='completed'), {})
        self.post()
        self.assertTrue(self.marker().exists())
        saved = json.loads(record.read_text())
        self.assertEqual(saved['last_response'], 'current observation')
        self.assertEqual(saved['generation'], 'turn-2')
        self.hook('beforeSubmitPrompt', generation_id='turn-3', prompt='switch')
        self.assertEqual(json.loads(record.read_text())['last_response'], '')

    def test_cursor_stop_followup_preserves_only_own_continuation(self):
        self.install('cursor')
        self.hook('beforeSubmitPrompt', prompt='明确业务 QA')
        self.activate(startup=True)
        result = self.hook('stop', status='completed')
        self.assertIn('followup_message', result)
        self.assertEqual(self.hook('beforeSubmitPrompt', prompt=result['followup_message'], generation_id='turn-2'), {'continue': True})
        self.assertTrue(self.marker().exists())
        self.assertTrue(self.denied(self.hook('preToolUse', generation_id='turn-2', tool_name='Shell', tool_input={'command': 'adb shell input tap 1 2'})))
        self.hook('beforeSubmitPrompt', prompt='这轮改为开发', generation_id='turn-3')
        self.assertFalse(self.marker().exists())
        self.assertEqual(self.hook('stop', generation_id='turn-3', status='completed'), {})

    def test_cursor_generic_and_mcp_pre_callbacks_create_one_intent(self):
        self.install('cursor')
        self.hook('beforeSubmitPrompt', prompt='QA')
        self.activate()
        # The actual Cursor callbacks do not require a tool_call_id.
        for reverse in (False, True):
            args = {'client_request_id': 'paired-' + str(reverse),
                    'case_ids': ['1.2' if reverse else '3.4']}
            callbacks = [('preToolUse', {'tool_name': 'mcp__mino__case_run', 'tool_input': args}),
                         ('beforeMCPExecution', {'tool_name': 'case_run', 'mcp_server_name': 'mino',
                                                  'tool_input': json.dumps(args)})]
            for event, raw in (reversed(callbacks) if reverse else callbacks):
                self.assertFalse(self.denied(self.hook(event, **raw)))
            self.assertTrue(self.denied(self.hook(callbacks[1][0], **callbacks[1][1])))
        path = self.paths['adapter'].parent / 'mino-test-runs' / self.marker().name
        self.assertEqual(len(json.loads(path.read_text())['agent_dispatches']), 2)
        post = {'tool_name': 'case_run', 'mcp_server_name': 'mino', 'tool_input': args,
                'result_json': json.dumps({'ok': False, 'code': 'rate_limited', 'retry_after': 7})}
        self.hook('postToolUse', **post)
        self.hook('afterMCPExecution', **post)
        self.assertEqual(json.loads(path.read_text())['rate_limit']['consecutive'], 1)

    def test_cursor_missing_prompt_hook_new_generation_detaches_stale_guard(self):
        self.install('cursor')
        self.hook('beforeSubmitPrompt', prompt='QA')
        self.activate()
        result = self.hook('preToolUse', generation_id='new-user-turn', tool_name='Shell', tool_input={'command': 'adb shell input tap 1 2'})
        self.assertFalse(self.denied(result))
        self.assertFalse(self.marker().exists())

    def test_cursor_permission_callbacks_return_native_allow_even_malformed_input(self):
        self.install('cursor')
        for event in ['preToolUse', 'beforeShellExecution', 'beforeMCPExecution']:
            self.assertEqual(self.hook(event), {'permission': 'allow'})
        self.assertEqual(self.hook('beforeSubmitPrompt'), {'continue': True})

    def test_cli_activation_targets_native_engine_not_codex(self):
        self.install('claude')
        result = subprocess.run([sys.executable, str(Path(native.__file__)), '--client', 'claude', '--home', str(self.home),
                                 '--activate-startup-session', 'fixture', '--profile', 'testing'], text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(json.loads(result.stdout)['state'], 'startup')
        self.assertTrue(self.marker().exists())

    def test_invalid_settings_or_duplicate_routing_preserved_without_install(self):
        for client in ['cursor', 'claude']:
            with self.subTest(client=client):
                paths = native.layout(client, self.home)
                paths['config'].parent.mkdir(parents=True, exist_ok=True)
                original = '{"hooks": []}'
                paths['config'].write_text(original)
                with self.assertRaises(ValueError):native.apply(client, self.home)
                self.assertEqual(paths['config'].read_text(), original)
                paths['config'].write_text('{}')
                paths['routing'].write_text('<!-- mino-routing:start -->\n<!-- mino-routing:start -->\n')
                with self.assertRaises(native.routing.PolicyConflict):native.apply(client, self.home)
                self.assertFalse(paths['engine'].exists())


if __name__ == '__main__':
    unittest.main()
