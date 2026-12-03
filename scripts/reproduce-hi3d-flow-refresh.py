#!/usr/bin/env python3
"""Run two real Scout debug worker fragments with a changed local flow, off-target."""
import argparse
from dataclasses import asdict
import json
import multiprocessing
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--scout-root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(args.scout_root.resolve()))
    from mino_scout.runtime.records import RecordStore
    from mino_scout.runtime.worker_probe import _wait
    from mino_scout.server_comm.script_records import ScriptRecords
    from mino_scout.server_comm import protocol as P
    with tempfile.TemporaryDirectory(prefix='mino-flow-worker-') as tmp:
        base = Path(tmp)
        os.environ['MINO_SCOUT_HOME'] = str(base / 'home')
        os.environ['MINO_SCOUT_DEV_HOME'] = str(base / 'dev-home')
        root = base / 'source'
        (root / 'flows').mkdir(parents=True)
        (root / 'config.yaml').write_text('apps:\n  fixture:\n    platform: mac\n')
        (root / 'flows/__init__.py').write_text('')
        flow = root / 'flows/probe.py'
        flow.write_text('value = 1\n')
        def callback(request, timeout):
            assert request.capability_id == 'script.lease', request.capability_id
            return P.Result(run_id=request.run_id, status=P.EventStatus.PASS, data={'occupied': True})
        core = SimpleNamespace(node_id='isolated-fixture', nexus_call=callback,
            binding_guard=SimpleNamespace(process_generation='isolated-fixture'))
        store = RecordStore(base / 'records')
        manager = ScriptRecords(core, store, 'fixture-owner', 'fixture', origin='https://nexus.example.test')
        identity = {'owner_user_id': 'fixture-owner', 'task_id': 'refresh-fixture', 'attempt_id': 'refresh-fixture'}
        try:
            payload = P.ScriptRun(run_id='refresh-fixture', task_id='refresh-fixture', attempt_id='refresh-fixture',
                session_id='refresh-fixture', case_id='debug', sn='fixture', platform='mac', repo_url='',
                owner_user_id='fixture-owner', execution_kind='debug', workspace=str(root))
            manager.submit(P.Execute(run_id=payload.run_id, sn='fixture', platform='mac', step_idx=0,
                capability_id='script.submit', params=asdict(payload), device_hint={'app_key': 'fixture'}))
            _wait(lambda: store.status(payload.task_id, payload.attempt_id), lambda x: x.get('debug_state') == 'ready')
            outcomes = []
            def fragment(request, code):
                manager.read('debug.execute', {**identity, 'client_request_id': request, 'code': code, 'timeout_sec': 15})
                done = _wait(lambda: manager.read('debug.status', {**identity, 'client_request_id': request}),
                    lambda x: x['command']['state'] == 'completed')
                outcome = done['command']['result']
                assert outcome['status'] == 'completed', outcome
                outcomes.append({'request_id': request, 'status': outcome['status'],
                                 'workspace_hash': outcome.get('workspace_hash', ''),
                                 'code_hash': outcome.get('code_hash', '')})
            fragment('before', 'import flows.probe as probe\nassert probe.value == 1\nstashed = [probe]\n')
            flow.write_text('value = 2\ndef added(): return 3\n')
            fragment('after', 'assert probe.value == 2\nassert probe.added() == 3\nassert stashed[0].value == 1\nassert not hasattr(stashed[0], "added")\n')
            manager.read('debug.execute', {**identity, 'client_request_id': 'progress',
                'code': 'case.nexus.note("progress", progress_phase="waiting")\ncase.scout.wait(3000)\ncase.nexus.note("progress", progress_phase="finished")',
                'timeout_sec': 10})
            partial = _wait(lambda: store.events('refresh-fixture', 'refresh-fixture'),
                lambda x: any(event['type'] == 'script/note' for event in x['items']))
            progress_state = manager.read('debug.status', {**identity, 'client_request_id': 'progress'})
            assert progress_state['command']['state'] == 'running', progress_state
            done = _wait(lambda: manager.read('debug.status', {**identity, 'client_request_id': 'progress'}),
                lambda x: x['command']['state'] == 'completed')
            assert done['command']['result']['status'] == 'completed', done
            result = {'scope': 'real isolated Scout debug worker; synthetic lease callback; no target app',
                'script_note_visible_before_command_terminal': True,

                'flows_refreshed_without_manual_reload': True, 'object_stashed_in_container_remains_stale': True,
                'fragments': outcomes}
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(result, indent=2) + '\n')
            print(json.dumps(result))
        finally:
            manager.close()


if __name__ == '__main__':
    multiprocessing.freeze_support()
    main()
