#!/usr/bin/env python3
"""Offline defense against downgrade suggestions from an older Scout binary."""
from pathlib import Path
import json
import sys
from types import SimpleNamespace
from unittest.mock import patch
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'skills/mino/scripts'), str(ROOT / 'skills/mino/hooks')]
import check_updates as updates


def main():
    for current, latest, raw, state, available in [
            ('0.1.188', '0.1.187', True, 'current', False),
            ('0.1.190', '0.1.99', True, 'current', False),
            ('0.1.187', '0.1.188', True, 'update_available', True),
            ('0.1.188', '0.1.188', True, 'update_available', True),
            ('0.1.188', '0.1.188', False, 'current', False),
            ('0.1.188', '0.1.188-rc.1', True, 'current', False),
            ('0.1.188-alpha.10', '0.1.188-alpha.2', True, 'current', False),
            ('0.1.188+build.1', '0.1.188+build.2', False, 'current', False),
            ('dev-abcd', '0.1.188', True, 'unknown', False)]:
        payload = {'ok': True, 'current': current, 'latest': latest,
                   'update_available': raw, 'build_id': 'fixture', 'release_tag': 'fixture',
                   'layers': ['app'], 'bytes': 1024}
        process = SimpleNamespace(returncode=0, stdout=json.dumps(payload))
        with patch.object(updates.shutil, 'which', return_value='/fixture/scout'), \
             patch.object(updates.subprocess, 'run', return_value=process):
            result, needed = updates._check_scout(1)
            assert result['state'] == state and result['update_available'] == available, result
            assert result['requires_confirmation'] == available
            assert needed == (['scout'] if available else [])
            actions = updates._build_consent_actions([], result, {'state': 'current'}, {'state': 'current'})
            assert bool(actions) == available
            if current == '0.1.188' and latest == '0.1.187':
                assert result['version_relation'] == 'local_ahead' and result['layers'] == []
    print('PASS: older-binary downgrade defense; numeric order; equal-version layer repair; invalid versions unknown; no downgrade consent action')


if __name__ == '__main__': main()
