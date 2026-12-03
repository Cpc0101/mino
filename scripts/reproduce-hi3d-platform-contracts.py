#!/usr/bin/env python3
"""Off-target Scout executor reproduction; never touches an existing Scout session."""
import argparse
import json
import importlib.metadata
from pathlib import Path
import subprocess
import sys
import tempfile


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--scout-root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    scout = args.scout_root.resolve()
    commit = subprocess.check_output(['git', '-C', str(scout), 'rev-parse', 'HEAD'], text=True).strip()
    sys.path.insert(0, str(scout))
    from mino_scout.executors.playwright_executor import PlaywrightExecutor
    from mino_scout.executors.base import DeviceRef, ExecutorContext
    from mino_scout.platform.web.playwright_hub import get_hub
    from mino_scout.schemas import PlanEvent
    from mino_scout.runtime.debug_session import SnapshotImports
    import importlib

    result = {'scout_commit': commit, 'playwright_version': importlib.metadata.version('playwright'), 'scope': 'isolated Scout source executor; not live MCP or hi3d',
              'network_target': 'none', 'checks': {}}
    hub = get_hub()
    sn, run = 'webcontractfixture', 'contract-reproduction'
    ctx = ExecutorContext(DeviceRef(sn=sn, platform='web', extra={'headed': False}), run_id=run)
    executor = PlaywrightExecutor()
    def execute(capability, **params):
        event = PlanEvent(seq=1, capability_id=capability, params=params)
        outcome = executor.execute(event, ctx)
        assert outcome.status.value == 'pass', (outcome.status, outcome.error, outcome.summary)
        return outcome
    try:
        hub.open_case(sn, run_id=run, headed=False)
        output = execute('exec_script', script="'x'.repeat(6200)")
        raw = output.raw_response
        assert len(raw['stdout']) == 2000
        result['checks']['stdout'] = {'input_characters': 6200, 'returned_characters': len(raw['stdout']),
            'raw_keys': sorted(raw), 'truncation_flag': any('trunc' in k for k in raw),
            'parsed_field': 'parsed' in raw}
        page = hub.current_page(sn, run_id=run)
        # Synthetic cookie belongs only to this disposable context, with no navigation.
        page.context.add_cookies([{'name': 'fixture_identity', 'value': 'synthetic',
                                 'domain': 'fixture.example.test', 'path': '/'}])
        assert len(page.context.cookies()) == 1
        execute('exec_script', script="'retained-fragment'")
        retained = len(hub.current_page(sn, run_id=run).context.cookies())
        execute('close_app')
        execute('launch_app')
        fresh = len(hub.current_page(sn, run_id=run).context.cookies())
        assert retained == 1 and fresh == 0
        page = hub.current_page(sn, run_id=run)
        page.set_content('<form id="sign"><input type="email"><a class="login-btn login-btn-sign">Submit</a>'
                         '<button type="button">Other</button><div role="button" aria-label="synthetic@example.invalid">Role</div></form>')
        script = (Path(__file__).resolve().parents[1] / 'skills/write-test-cases/references/form-candidates.js').read_text()
        offset, total, candidates = 0, None, []
        while total is None or offset < total:
            response = execute('exec_script', script=f'({script})({offset})')
            stdout = response.raw_response['stdout']
            assert len(stdout) < 2000
            payload = json.loads(stdout)
            assert payload['offset'] == offset and payload['next_offset'] > offset
            if total is not None:
                assert payload['total'] == total
            total, offset = payload['total'], payload['next_offset']
            candidates.extend(payload['nodes'])
        assert len(candidates) == total == 5
        assert any(row['tag'] == 'a' and row['classes'] == 'login-btn login-btn-sign' for row in candidates)
        assert all('@' not in json.dumps(row) for row in candidates)
        result['checks']['form_dump'] = {'complete_nodes': total, 'roleless_anchor_included': True,
                                        'identity_redacted': True, 'every_page_below_stdout_cap': True}
        result['browser_version'] = page.context.browser.version
        result['checks']['fresh_context'] = {'cookie_count_across_commands': retained,
            'cookie_count_after_close_launch': fresh, 'credential_injection': False}
    finally:
        hub.close_run(sn, run, shutdown_browser=True)
    # Test the deployed import-loader primitive with captured bytes; worker-level
    # namespace rebinding is separately tested by the debug worker reproduction.
    with tempfile.TemporaryDirectory(prefix='mino-flow-contract-') as tmp:
        root = Path(tmp)
        first = {'flows/__init__.py': b'', 'flows/probe.py': b'def old(): return 1\n'}
        second = {**first, 'flows/probe.py': b'def old(): return 2\ndef added(): return 3\n'}
        saved = {k: v for k, v in sys.modules.items() if k == 'flows' or k.startswith('flows.')}
        for k in saved:
            sys.modules.pop(k)
        try:
            loader = SnapshotImports(root, first)
            sys.meta_path.insert(0, loader)
            try:
                old = importlib.import_module('flows.probe')
                assert old.old() == 1
            finally:
                sys.meta_path.remove(loader)
            for k in list(sys.modules):
                if k == 'flows' or k.startswith('flows.'):
                    sys.modules.pop(k)
            loader = SnapshotImports(root, second)
            sys.meta_path.insert(0, loader)
            try:
                new = importlib.import_module('flows.probe')
                assert new.old() == 2 and new.added() == 3
                assert not hasattr(old, 'added')
            finally:
                sys.meta_path.remove(loader)
            result['checks']['snapshot_import'] = {'new_module_has_added_function': True,
                'retained_old_object_is_stale': True, 'worker_namespace_rebinding_tested': False}
        finally:
            for k in list(sys.modules):
                if k == 'flows' or k.startswith('flows.'):
                    sys.modules.pop(k)
            sys.modules.update(saved)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
