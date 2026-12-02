#!/usr/bin/env python3
"""Offline session-discovery receipts and preflight-cache smoke."""
import contextlib
import io
import json
import sys
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'skills/mino/hooks'), str(ROOT / 'skills/mino/scripts')]
import mino_continuation as state
import mino_pre_tool_use as pre
import install_codex_guard as guard
import check_updates as updates


def main():
    with tempfile.TemporaryDirectory(prefix='mino-session-discovery-') as directory:
        base = Path(directory) / 'hooks'
        config = Path(directory) / 'hooks.json'
        guard._apply(config)
        with patch.object(state, 'hooks_dir', return_value=base):
            for profile in ('testing', 'execute-only'):
                session = 'fixture-' + profile
                guard.set_session(config, session, True, profile=profile, workflow_id='fixture-workflow')
                guide = {'session_id': session, 'tool_name': 'mcp__mino__agent_guide', 'tool_input': {}}
                assert not pre.repeated_discovery(guide, {'profile': profile})
                with state.session_transaction(session):
                    state.record_discovery({**guide, 'tool_response': {'ok': True, 'data': {'contract': 'fixture-guide'}}})
                with patch.object(pre.time, 'time', return_value=time.time() + 600):
                    assert pre.repeated_discovery(guide, {'profile': profile})
                equivalent = {**guide, 'tool_input': {'detail': 'brief', 'agent_task_id': 'different-wrapper'}}
                assert state.completed_discovery(equivalent)
                assert not state.completed_discovery({**guide, 'tool_input': {'detail': 'full', 'topic': 'new-topic'}})
                guard.set_session(config, session, False)
                guard.set_session(config, session, True)
                assert state.completed_discovery(guide)
                guard.set_session(config, session, True, profile=profile, workflow_id='other-workflow')
                assert state.completed_discovery(guide)
                assert 'fixture-guide' in state.discovery_reuse_message(guide)
                assert not state.completed_discovery({**guide, 'session_id': 'new-session'})
                with patch.object(state, 'installation_fingerprint', return_value='changed-installation'):
                    assert not state.completed_discovery(guide)

                schema = {**guide, 'tool_name': 'mcp__mino__tool_search', 'tool_input': {'name': 'case_run', 'limit': 5}}
                for _ in range(6):
                    assert not pre.repeated_discovery(schema, {'profile': profile})
                    state.record_discovery({**schema, 'tool_response': {'isError': False, 'content': [
                        {'type': 'text', 'text': json.dumps({'ok': False, 'data': {'ok': True}, 'reason_code': 'fixture-failure'})}]}})
                    assert not state.completed_discovery(schema)
                state.record_discovery({**schema, 'tool_response': {'ok': True, 'data': {'name': 'case_run', 'schema_hash': 'fixture-hash'}}})
                assert state.completed_discovery({**schema, 'tool_input': {'name': ' case_run ', 'limit': 1}})
                assert not state.completed_discovery({**schema, 'tool_input': {'name': 'debug_case'}})
                state.record_discovery({'session_id': session, 'tool_name': 'mcp__mino__case_run',
                                        'tool_response': {'isError': True, 'content': [{'type': 'text', 'text': json.dumps({'error': 'tool_schema_changed'})}]}})
                assert not state.completed_discovery(schema)
                assert state.completed_discovery(guide)


            command = {'session_id': 'fixture-cli', 'tool_name': 'functions.exec_command',
                       'tool_input': {'cmd': "python3 '/fixture/check_updates.py' --json"}}
            state.record_discovery({**command, 'tool_response': {'exit_code': 0, 'output': json.dumps({
                'schema': 4, 'check_complete': True, 'overall_state': 'current'})}})
            assert state.completed_discovery({**command, 'tool_input': {'cmd': '/fixture/python3.12 /fixture/check_updates.py --timeout 20 --json'}})
            assert not state.completed_discovery({**command, 'tool_input': {'cmd': 'python3 /fixture/check_updates.py --refresh'}})
            assert not state.discovery_identity({**command, 'tool_input': {'cmd': 'cat /fixture/check_updates.py'}})

            integration = {'session_id': 'fixture-integration', 'tool_name': 'functions.exec_command',
                           'tool_input': {'cmd': 'python3 /fixture/check_updates.py --json'}}
            guard.set_session(config, 'fixture-integration', True, profile='testing', workflow_id='integration-workflow')
            def hook(name, payload):
                result = subprocess.run([sys.executable, str(base / name)], input=json.dumps(payload),
                                        text=True, capture_output=True, check=True)
                return json.loads(result.stdout) if result.stdout.strip() else {}
            hook('mino_post_tool_use.py', {**integration, 'tool_response': {'exit_code': 0, 'output': json.dumps({
                'schema': 4, 'check_complete': True, 'overall_state': 'current'})}})
            denied = hook('mino_pre_tool_use.py', integration)['hookSpecificOutput']
            assert denied['permissionDecision'] == 'deny' and 'Cached result:' in denied['permissionDecisionReason']
            prompt = hook('mino_user_prompt_submit.py', {'session_id': 'fixture-integration', 'prompt': '继续'})
            assert 'startup:preflight' in prompt['hookSpecificOutput']['additionalContext']
            assert json.loads(config.read_text())['hooks']['PostToolUse'][0]['matcher'] == '*'

            fixture = {'schema': 4, 'checked_at': 123, 'check_complete': True, 'overall_state': 'current'}
            arguments = ['--session-id', 'fixture-cli-cache', '--session-cache-dir', str(base)]
            with patch.object(updates, 'local_fingerprint', return_value='fixture-build'), patch.object(updates, 'run_checks', return_value=fixture) as run, contextlib.redirect_stdout(io.StringIO()):
                updates.main(arguments)
                updates.main(arguments)
                assert run.call_count == 1
                updates.main(arguments + ['--refresh'])
                assert run.call_count == 2
            with patch.object(updates, 'local_fingerprint', return_value='changed-build'), patch.object(updates, 'run_checks', return_value={**fixture, 'check_complete': False}) as run, contextlib.redirect_stdout(io.StringIO()):
                updates.main(arguments)
                updates.main(arguments)
                assert run.call_count == 2
            calls = []
            def checked(_):
                calls.append(True)
                time.sleep(0.03)
                return fixture
            errors = []
            def worker():
                try:
                    updates.main(['--session-id', 'fixture-concurrent', '--session-cache-dir', str(base)])
                except Exception as exc:
                    errors.append(exc)
            with patch.object(updates, 'local_fingerprint', return_value='fixture-build'), patch.object(updates, 'run_checks', side_effect=checked), contextlib.redirect_stdout(io.StringIO()):
                threads = [threading.Thread(target=worker) for _ in range(4)]
                for thread in threads:
                    thread.start()
                for thread in threads:
                    thread.join(timeout=10)
                assert not any(thread.is_alive() for thread in threads)
            assert not errors and len(calls) == 1
    print('PASS: both profiles; ten-minute reuse; normalized guide/schema/commands; task switch and resume; session isolation; cached original results; nested-error retries; explicit refresh; changed-build invalidation; incomplete retries; concurrent preflight once')
    print('Temporary managed state only; no network, existing client state, or business execution.')


if __name__ == '__main__':
    main()
