#!/usr/bin/env python3
"""Run Nexus facet diagnostics against a disposable account store, never the live pool."""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--nexus-root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(args.nexus_root.resolve()))
    with tempfile.TemporaryDirectory(prefix='mino-facet-diagnostics-') as root:
        os.environ.update(MINO_NEXUS_MODE='development', MINO_NEXUS_DATA_DIR=root,
                          MINO_NEXUS_DEV_DATA_DIR=root)
        import mino_nexus.startup
        from mino_nexus.core.database import ensure_db, engine
        from mino_nexus.platform.identity import execution_user
        from mino_nexus.resources import pool_account_store as store
        from mino_nexus.resources.accounts import lease
        from mino_nexus.resources.resource_pool import account_facet_values_for_match, match_requirements
        ensure_db()
        assert Path(engine.url.database).resolve().parent == Path(root).resolve()
        with execution_user('fixture-owner'):
            store.upsert_one('fixture-project', {'id': 'fixture-account', 'username': 'fixture-user', 'app_ids': ['fixture-app'],
                                                 'facets': {'tier': 'basic'}})
            row = store.get_account('fixture-project', 'fixture-account')
            assert row is not None
            outputs = {}
            with patch.object(lease, 'list_test_accounts', side_effect=lambda *a, **k: store.list_accounts('fixture-project')):
                for name, clauses in (
                    ('account_not_found', [{'facet': 'id', 'op': 'eq', 'value': 'absent'}]),
                    ('state_mismatch', [{'facet': 'id', 'op': 'eq', 'value': 'fixture-account'},
                                        {'facet': 'tier', 'op': 'eq', 'value': 'premium'}]),
                    ('facet_unsupported', [{'facet': 'undeclared_facet', 'op': 'eq', 'value': 'yes'}]),
                ):
                    req = {'all': clauses}
                    matched, _, reasons = match_requirements(account_facet_values_for_match(row), req)
                    assert not matched
                    hint = lease._lease_unavailable_hint({}, project_id='fixture-project', requirements=req,
                                                         run_id='fixture-request')
                    outputs[name] = {'hint': hint, 'matcher_reason_count': len(reasons)}
                assert len({item['hint'] for item in outputs.values()}) == 1
            result = {'scope': 'executed production diagnosis function, isolated actual SQLite account store; not Scout callback',
                      'distinct_input_failures_share_one_generic_hint': True, 'results': outputs}
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
            print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
