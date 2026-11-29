"""Run the seven-capability isolated verification suite without installing or deploying."""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time


def main(args):
    base = Path(__file__).resolve().parents[1]
    repos = {'skills': base, 'scout': base.parent / 'MinoScout', 'nexus': base.parent / 'MinoNexus', 'workbench': base.parent / 'MinoWorkbench'}
    output = args.output.resolve()
    if any(output.is_relative_to(path.resolve()) for path in repos.values()):
        raise ValueError('verification_output_must_be_outside_script_and_service_repositories')
    output.mkdir(parents=True, exist_ok=True)
    for path in (args.web_deps, args.browser_cache, args.jdk, args.jars):
        if not path.is_dir(): raise FileNotFoundError(str(path))
    if not shutil.which('npm') or not shutil.which('swiftc'): raise RuntimeError('npm_and_swiftc_required')
    py = sys.executable
    steps = []
    def add(repo, name, *command): steps.append((repo, name, list(command)))
    add('scout', 'allure-render', py, 'scripts/check_agent_capabilities.py', '--renderer', *args.allure_command)
    for name in ('api_target', 'testing_settings', 'defect_writeback', 'defect_coordination', 'defect_pagination', 'page_assets', 'code_completion', 'execution_hardening'):
        add('scout', name, py, f'scripts/check_{name}.py')
    add('scout', 'android-network-sdk-host', py, 'scripts/check_mobile_network.py', '--jdk', str(args.jdk.resolve()), '--jars', str(args.jars.resolve()))
    add('scout', 'ios-network-sdk-host', py, 'scripts/check_mobile_network.py', '--swift')
    for name in ('web_network', 'web_page_assets'):
        add('scout', name, py, f'scripts/check_{name}.py')
    for name in ('api_dispatch', 'api_target', 'defect_coordination', 'agent_capabilities', 'report_generations', 'code_completion', 'execution_hardening'):
        add('nexus', name, py, f'tools/check_{name}.py')
    add('nexus', 'allure-multinode', py, 'tools/check_allure_multinode.py', '--html-output', str(output / 'allure-real.html'), '--renderer', *args.allure_command)
    add('nexus', 'architecture', py, 'tools/arch_report.py', '--check')
    add('workbench', 'release-check', 'npm', 'run', 'check:release')
    add('workbench', 'browser-forms-report', py, 'scripts/check-testing-ui.py', '--dist', 'dist', '--output', str(output / 'ui'), '--report-html', str(output / 'allure-real.html'))
    for repo in repos: add(repo, 'diff-whitespace', 'git', 'diff', '--check')
    results = []
    with tempfile.TemporaryDirectory(prefix='mino-suite-isolation-') as temp:
        env = {**os.environ, 'MINO_NEXUS_DATA_DIR': temp, 'MINO_NEXUS_DEV_DATA_DIR': temp,
            'MINO_SCOUT_DEV_HOME': str(Path(temp) / 'scout'), 'PYTHONPATH': str(args.web_deps.resolve()),
            'PLAYWRIGHT_BROWSERS_PATH': str(args.browser_cache.resolve()), 'PYTHONDONTWRITEBYTECODE': '1'}
        for repo, name, command in steps:
            start = time.monotonic()
            log = output / f'{repo}-{name}.log'
            with log.open('wb') as stream:
                try:
                    process = subprocess.run(command, cwd=repos[repo], env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=300)
                    code = process.returncode
                except subprocess.TimeoutExpired: code = 124
                except OSError as exc: stream.write(str(exc).encode()); code = 127
            result = {'repo': repo, 'check': name, 'exit_code': code, 'seconds': round(time.monotonic() - start, 2), 'log': str(log)}
            results.append(result)
            print(json.dumps(result), flush=True)
    for name, left, right in (
        ('protocol', repos['nexus'] / 'mino_nexus/core/protocol.py', repos['scout'] / 'mino_scout/server_comm/protocol.py'),
        ('protocol-document', repos['nexus'] / 'docs/接口/协议.md', repos['scout'] / 'docs/PROTOCOL.md'),
    ):
        results.append({'check': name, 'exit_code': 0 if left.read_bytes() == right.read_bytes() else 1})
    report = {'verified_at': datetime.now(timezone.utc).isoformat(), 'ok': all(row['exit_code'] == 0 for row in results),
        'checks': results, 'scope': 'source delivery; temporary databases, HTTP provider fixtures, real host SDKs, Chromium and Allure',
        'not_executed': ['Android/iOS application integration and physical devices (application source not available)',
            'live Jira/Meego tenant writes', 'installation upgrades, Git push, deployment']}
    (output / 'verification.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps({'ok': report['ok'], 'checks': len(results), 'report': str(output / 'verification.json')}))
    return 0 if report['ok'] else 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--web-deps', type=Path, required=True)
    parser.add_argument('--browser-cache', type=Path, required=True)
    parser.add_argument('--jdk', type=Path, required=True)
    parser.add_argument('--jars', type=Path, required=True)
    parser.add_argument('--allure-command', nargs='+', required=True)
    sys.exit(main(parser.parse_args()))
