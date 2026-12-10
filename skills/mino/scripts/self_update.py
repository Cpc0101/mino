"""Execute scoped, previously authorized Mino maintenance and verify its result."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import time

import check_updates
import install_skills
from maintenance_lock import file_lock
import update_policy as policy

TERMINAL = {'succeeded', 'failed', 'rolled_back', 'cancelled', 'expired', 'needs_operator'}


def maintenance_lock(path: Path, timeout: float = 0):
    return file_lock(path, timeout=timeout)


def command_json(command: list[str], timeout: float = 180) -> dict:
    result = subprocess.run(command, capture_output=True, text=True, timeout=timeout, check=False)
    try:
        data = json.loads(result.stdout)
    except (ValueError, RecursionError):
        try:
            data = json.loads(result.stderr)
        except (ValueError, RecursionError):
            raise RuntimeError('Maintenance command did not return JSON')
    if result.returncode or not isinstance(data, dict) or data.get('ok') is False:
        raise RuntimeError(str(data.get('error') or data.get('reason') or 'Maintenance command failed')
                           if isinstance(data, dict) else 'Maintenance command failed')
    return data


def scout_handoff(action: dict, status: dict) -> dict:
    node_id = status.get('scout_id')
    if not node_id:
        raise ValueError('Running Scout did not report its node identity')
    arguments = {'node_id': node_id, 'operation_id': action['operation_id'],
                 'build_id': action['build_id'], 'release_tag': action['release_tag'],
                 'wait_seconds': 1800, 'reason': 'User-authorized automatic maintenance; wait for idle, never interrupt work'}
    return {**arguments, 'state': 'pending_submission',
            'next_tool': {'name': 'scout_update', 'arguments': arguments},
            'next_action': 'Discover the current MCP schema, submit this exact operation once, '
                           'then record its original receipt. Never stop a running Scout.'}


def record_scout(receipt_path: Path, observed: dict) -> dict:
    if not isinstance(observed, dict):
        raise ValueError('MCP receipt must be an object')
    if 'operation' in observed:
        observed = observed['operation']
        if not isinstance(observed, dict):
            raise ValueError('MCP has no confirmed receipt for the original operation')
    receipt = policy.read_document(receipt_path)
    original = receipt.get('scout_operation') or {}
    if not isinstance(original, dict) or not all(isinstance(original.get(k), str) and original[k]
            for k in ('node_id', 'operation_id', 'build_id', 'release_tag')):
        raise ValueError('No valid original Scout maintenance operation is bound')
    if (observed.get('node_id') != original.get('node_id')
            or observed.get('operation_id') != original.get('operation_id')):
        raise ValueError('Scout receipt belongs to a different maintenance operation')
    params = observed.get('params') or {}
    if not isinstance(params, dict):
        raise ValueError('Scout receipt parameters must be an object')
    if any(params.get(k) != original.get(k) for k in ('build_id', 'release_tag')):
        raise ValueError('Scout receipt changed the fixed release identity')
    state = observed.get('state')
    if state not in TERMINAL | {'waiting_idle', 'installing', 'restarting', 'verifying'}:
        raise ValueError('Unrecognized Scout maintenance state')
    if state == 'succeeded':
        result = observed.get('result') or {}
        if not isinstance(result, dict):
            raise ValueError('Scout running verification must be an object')
        if (observed.get('running_version_verified') is not True
                or result.get('running_build_id') != original['build_id']
                or result.get('running_version_verified') is not True):
            raise ValueError('Installed files or acceptance do not prove a running Scout update')
    receipt['scout_operation'] = {**original, 'state': state,
                                  'running_version_verified': observed.get('running_version_verified') is True,
                                  'confirmed_receipt': observed}
    receipt['updated_at'] = int(time.time())
    if state in TERMINAL:
        receipt.pop('next_tool', None)
        receipt['state'] = 'needs_verification' if state == 'succeeded' else 'failed'
    else:
        receipt['state'] = 'pending'
        receipt['next_tool'] = {'name': 'scout_update_status', 'arguments': {
            'node_id': original['node_id'], 'operation_id': original['operation_id']}}
    policy.atomic_write(receipt_path, receipt)
    return receipt['scout_operation']


def poll_local(action: dict, wait_seconds: float) -> dict:
    command = [action['command'][0], 'update-status', action['operation_id']]
    end = time.monotonic() + wait_seconds
    while True:
        result = command_json(command, 15)
        if result.get('operation_id') != action['operation_id']:
            raise ValueError('Scout returned a different operation')
        if result.get('state') in TERMINAL | {'not_found'}:
            if result.get('state') == 'succeeded' and (
                    result.get('running_build_id') != action['build_id']
                    or result.get('running_version_verified') is not True):
                raise ValueError('Scout running build verification is missing or mismatched')
            return result
        if time.monotonic() >= end:
            return {**result, 'next_command': command}
        time.sleep(min(2, max(0, end - time.monotonic())))



def reconcile_local(receipt_path):
    """Observe one manually repaired stopped-node update without resubmitting it."""
    receipt = policy.read_document(receipt_path)
    original = receipt.get('scout_operation') or {}
    if original.get('state') != 'needs_operator' or original.get('transport') != 'cli':
        raise ValueError('Expected the original CLI needs_operator receipt')
    executable = check_updates.shutil.which('mino-scout')
    if not executable:
        raise ValueError('Original Scout CLI is unavailable')
    result = poll_local({**original, 'command': [executable]}, 0)
    if result['state'] not in ('succeeded', 'rolled_back', 'failed', 'cancelled'):
        raise ValueError('Original local operation still requires operator reconciliation')
    receipt['scout_operation'] = {**original, **result}
    receipt['scout_operation'].pop('next_command', None)
    receipt.pop('next_tool', None)
    receipt.pop('blocked_reason', None)
    receipt.update(state='needs_verification' if result['state'] == 'succeeded' else 'failed',
                   next_action='Verify the running Scout and retain the original operation receipt.',
                   updated_at=int(time.time()))
    policy.atomic_write(receipt_path, receipt)
    return receipt


def expired_recovery(previous: dict, approved: dict, schema: dict | None) -> tuple[dict | None, str]:
    """Build one CAS recovery from an original, confirmed pre-dispatch receipt."""
    if approved.get('enabled') is not True or approved.get('scout') is not True:
        return None, 'Original Scout update authorization is no longer active'
    observed = previous.get('confirmed_receipt')
    if not isinstance(observed, dict):
        return None, 'Original expired operation has no confirmed server receipt'
    params = observed.get('params')
    keys = {'build_id', 'release_tag', 'action', 'rollback_of', 'wait_seconds', 'reason'}
    if (not isinstance(params, dict) or set(params) != keys
            or any(not isinstance(previous.get(k), str) or not previous[k]
                   for k in ('node_id', 'operation_id', 'build_id', 'release_tag'))
            or any(observed.get(k) != previous.get(k) for k in ('node_id', 'operation_id'))
            or any(params.get(k) != previous.get(k) for k in ('build_id', 'release_tag', 'wait_seconds', 'reason'))
            or params.get('action') != previous.get('action', 'update')
            or params.get('rollback_of') != previous.get('rollback_of', '')
            or observed.get('state') != 'expired'):
        return None, 'Original identity or complete fixed parameters are missing or mismatched'
    if ('dispatched_at' not in observed or observed['dispatched_at'] is not None
            or observed.get('update_hold') is not False):
        return None, 'Server has not confirmed expired operation was never dispatched and hold released'
    deadline = observed.get('deadline')
    if type(deadline) not in (int, float) or not math.isfinite(deadline) or deadline <= 0:
        return None, 'Original server deadline CAS token is missing or invalid'
    if (params['action'] != 'update' or params['rollback_of'] != ''
            or type(params['wait_seconds']) is not int or not 1 <= params['wait_seconds'] <= 1800
            or not isinstance(params['reason'], str) or len(params['reason']) > 500):
        return None, 'Original update parameters are invalid or unsupported'
    if previous.get('expired_recovery'):
        return None, 'Single bounded recovery already handed off; reconcile original operation, never renew again'
    input_schema = schema.get('inputSchema') if isinstance(schema, dict) else None
    properties = input_schema.get('properties') if isinstance(input_schema, dict) else None
    if not isinstance(properties, dict) or 'resume_expired_deadline' not in properties:
        return None, 'Server schema lacks resume_expired_deadline; upgrade Nexus or obtain current native MCP schema'
    arguments = {**params, 'node_id': previous['node_id'],
                 'operation_id': previous['operation_id'], 'resume_expired_deadline': deadline}
    return {'name': 'scout_update', 'arguments': arguments}, ''


def _can_supersede_expired(previous: dict | None, scout: dict | None) -> bool:
    """Archive a confirmed never-dispatched expired operation only when a newer target release exists."""
    if not (isinstance(previous, dict) and isinstance(scout, dict)):
        return False
    if previous.get('state') != 'expired':
        return False
    if not scout.get('build_id') or scout.get('build_id') == previous.get('build_id'):
        return False
    observed = previous.get('confirmed_receipt')
    if not isinstance(observed, dict):
        return False
    if (observed.get('state') != 'expired'
            or observed.get('operation_id') != previous.get('operation_id')
            or observed.get('node_id') != previous.get('node_id')
            or 'dispatched_at' not in observed or observed['dispatched_at'] is not None
            or observed.get('update_hold') is not False):
        return False
    submit_obs = (observed.get('result') or {}).get('last_submit_observation') or {}
    return submit_obs.get('outcome') == 'not_attempted'


def _run_maintenance_locked(checks: dict, approved: dict, receipt_path: Path,
                             scout_update_schema: dict | None = None) -> dict:
    initial = policy.authorize(checks, approved)
    receipt = {'schema': 1, 'started_at': int(time.time()), 'actions': []}
    try:
        old = policy.read_document(receipt_path)
        if old.get('scout_operation'):
            if not isinstance(old['scout_operation'], dict):
                raise ValueError('Saved Scout maintenance state is invalid; preserve it for inspection')
            receipt['scout_operation'] = old['scout_operation']
        if 'scout_operation_history' in old:
            if not isinstance(old['scout_operation_history'], list):
                raise ValueError('Saved Scout maintenance history is invalid; preserve it for inspection')
            receipt['scout_operation_history'] = old['scout_operation_history']
    except FileNotFoundError:
        pass
    policy.atomic_write(receipt_path, receipt)
    changed = False
    new_session = False
    actions = initial['automatic_actions']
    skills = [a for a in actions if a['kind'] == 'update_skill']
    if skills:
        try:
            versions = {a['latest'] for a in skills}
            if len(versions) != 1:
                raise ValueError('Skill roots disagree on the target release')
            with tempfile.TemporaryDirectory(prefix='mino-self-update-') as directory:
                source = install_skills._clone_repository(install_skills.DEFAULT_REPO, 'main', Path(directory), 180)
                for action in skills:
                    try:
                        current = check_updates._read_version(Path(action['root']) / 'VERSION')
                        relation = check_updates._compare_state(current, action['latest'])
                        if relation != 'update_available':
                            receipt['actions'].append({'id': action['id'], 'state': 'skipped_current' if relation == 'current' else 'unknown',
                                                       'current': current, 'reason': 'Installed version changed after preflight; never downgrade'})
                            policy.atomic_write(receipt_path, receipt)
                            continue
                        result = install_skills.install_from_source(source, Path(action['root']), action['latest'])
                        receipt['actions'].append({'id': action['id'], 'state': 'succeeded', 'version': result['version']})
                        changed = new_session = True
                    except (OSError, ValueError, install_skills.InstallError) as exc:
                        receipt['actions'].append({'id': action['id'], 'state': 'failed', 'reason': str(exc)})
                    policy.atomic_write(receipt_path, receipt)
        except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
            receipt['actions'].append({'id': 'skills', 'state': 'failed', 'reason': str(exc)})

    # A fresh interpreter inspects the new hook sources after replacing skills.
    fresh = command_json([sys.executable, str(Path(__file__).with_name('check_updates.py')), '--json', '--refresh'], 90) if changed else checks
    for action in policy.authorize(fresh, approved)['automatic_actions']:
        if action['kind'] not in {'install_routing_policy', 'install_codex_guard'}:
            continue
        try:
            result = command_json(action['command'])
            if result.get('state') != 'current':
                raise ValueError('Managed routing/hooks did not verify current')
            receipt['actions'].append({'id': action['id'], 'state': 'succeeded'})
            changed = True
            new_session |= result.get('requires_new_session') is True
        except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
            receipt['actions'].append({'id': action['id'], 'state': 'failed', 'reason': str(exc)})
        policy.atomic_write(receipt_path, receipt)

    previous = receipt.get('scout_operation')
    scout = next((a for a in actions if a['kind'] == 'update_scout'), None)
    if _can_supersede_expired(previous, scout):
        history = list(receipt.get('scout_operation_history') or [])
        history.append({**previous, 'superseded_at': int(time.time()),
                        'superseded_by_build_id': scout['build_id'],
                        'superseded_by_release_tag': scout.get('release_tag', '')})
        receipt['scout_operation_history'] = history[-20:]
        receipt.pop('scout_operation', None)
        previous = None
    if previous and previous.get('state') == 'expired':
        tool, reason = expired_recovery(previous, approved, scout_update_schema)
        if tool:
            previous['expired_recovery'] = {'deadline': tool['arguments']['resume_expired_deadline'],
                                            'handed_off_at': int(time.time()), 'next_tool': tool}
            receipt['next_tool'] = tool
        else:
            receipt['actions'].append({'id': 'scout', 'state': 'unknown', 'reason': reason})
            receipt['blocked_reason'] = reason
    elif previous and previous.get('state') in TERMINAL - {'succeeded'}:
        receipt['blocked_reason'] = ('Original Scout operation ended in ' + previous['state']
                                     + '; preserve its receipt and reconcile before another update.')
    elif previous and previous.get('state') != 'succeeded':
        if previous.get('transport') == 'cli':
            try:
                executable = check_updates.shutil.which('mino-scout')
                if not executable:
                    raise ValueError('Scout CLI unavailable; keep the original operation')
                result = poll_local({**previous, 'command': [executable]}, 0)
                receipt['scout_operation'] = {**previous, **result}
            except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
                receipt['actions'].append({'id': 'scout', 'state': 'unknown', 'reason': str(exc)})
        else:
            receipt['next_tool'] = {'name': 'scout_update_status', 'arguments': {
                'node_id': previous['node_id'], 'operation_id': previous['operation_id']}}
    elif scout:
        try:
            status = command_json([scout['command'][0], 'status'], 15)
            if status.get('running') is True:
                receipt['scout_operation'] = scout_handoff(scout, status)
                receipt['next_tool'] = receipt['scout_operation'].pop('next_tool')
            elif status.get('running') is False:
                old_status = command_json([scout['command'][0], 'update-status', scout['operation_id']], 15)
                if old_status.get('operation_id') != scout['operation_id']:
                    raise ValueError('Scout status returned a different operation')
                receipt['scout_operation'] = {k: scout[k] for k in ('operation_id', 'build_id', 'release_tag')}
                receipt['scout_operation'].update(node_id=status.get('scout_id', ''), state=old_status['state'],
                                                  transport='cli', executable=scout['command'][0])
                if old_status.get('state') == 'not_found':
                    receipt['scout_operation']['state'] = 'submitting_local'
                    policy.atomic_write(receipt_path, receipt)
                    command_json(scout['command'])
                result = poll_local(scout, 0)
                receipt['scout_operation'] = {**receipt.get('scout_operation', {}), **result}
                changed |= result.get('state') == 'succeeded'
            else:
                raise ValueError('Scout running status is unknown; do not stop or replace it')
        except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
            receipt['actions'].append({'id': 'scout', 'state': 'unknown', 'reason': str(exc)})
    policy.atomic_write(receipt_path, receipt)
    final = command_json([sys.executable, str(Path(__file__).with_name('check_updates.py')), '--json', '--refresh'], 90) if changed else fresh
    final = policy.authorize(final, approved)
    failed = (any(a['state'] in {'failed', 'unknown'} for a in receipt['actions'])
              or (receipt.get('scout_operation') or {}).get('state') in {'failed', 'rolled_back', 'cancelled', 'needs_operator', 'not_found'})
    pending = bool(receipt.get('next_tool')) or final.get('update_available') or final.get('consent_required') or not final.get('check_complete')
    receipt.update(updated_at=int(time.time()), state='failed' if failed else 'pending' if pending else 'current',
                   changed=changed, requires_new_session=new_session, checks=final,
                   next_action=receipt.get('blocked_reason') or (
                       'Execute/query next_tool through Mino MCP and record-scout its original receipt.'
                       if receipt.get('next_tool') else 'Inspect remaining unknown/consent actions.' if pending else 'Maintenance verified.'))
    policy.atomic_write(receipt_path, receipt)
    return receipt


def finish_local_wait(receipt_path, receipt, approved, wait_seconds):
    """Observe outside the mutation lock; commit only against the operation we read."""
    original = receipt.get('scout_operation') or {}
    if (wait_seconds <= 0 or original.get('transport') != 'cli' or not original.get('next_command')
            or original.get('state') in TERMINAL | {'not_found'}):
        return receipt
    executable = check_updates.shutil.which('mino-scout')
    if not executable:
        raise ValueError('Scout CLI unavailable; keep the original operation')
    result = poll_local({**original, 'command': [executable]}, wait_seconds)
    # Successful running verification still requires a fresh component preflight.
    verified = result['state'] == 'succeeded'
    if verified:
        checks = command_json([sys.executable, str(Path(__file__).with_name('check_updates.py')),
                               '--json', '--refresh'], 90)
    with maintenance_lock(receipt_path.with_name('self-update.lock'), timeout=5):
        current = policy.read_document(receipt_path)
        if current.get('scout_operation') != original:
            return current
        operation = {**original, **result}
        if result['state'] in TERMINAL | {'not_found'}:
            operation.pop('next_command', None)
        current['scout_operation'] = operation
        if verified:
            checks = policy.authorize(checks, approved)
            fresh = checks.get('check_complete') and not (checks.get('update_available') or checks.get('consent_required'))
            current.update(changed=True, checks=checks,
                           state='failed' if current['state'] == 'failed' else 'current' if fresh else 'pending',
                           next_action='Inspect remaining actions and fresh component checks.')
        elif result['state'] in TERMINAL | {'not_found'}:
            current.update(state='failed', next_action='Inspect original Scout update receipt; do not replay.')
        current['updated_at'] = int(time.time())
        policy.atomic_write(receipt_path, current)
        return current


def run_maintenance(checks: dict, approved: dict, receipt_path: Path, wait_seconds: float = 120,
                    scout_update_schema: dict | None = None) -> dict:
    with maintenance_lock(receipt_path.with_name('self-update.lock')):
        receipt = _run_maintenance_locked(checks, approved, receipt_path, scout_update_schema)
    return finish_local_wait(receipt_path, receipt, approved, wait_seconds)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--policy-path', type=Path)
    parser.add_argument('--json', action='store_true')
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('status')
    commands.add_parser('disable')
    commands.add_parser('reconcile-local', help='After manual recovery, observe the original CLI operation once')
    enable = commands.add_parser('enable', help='Only after the human explicitly requests automatic updates')
    enable.add_argument('--components', default='skills,scout,routing,hooks')
    runner = commands.add_parser('run')
    runner.add_argument('--session-id')
    runner.add_argument('--scout-update-schema', type=Path, help='Current native MCP scout_update schema receipt')
    runner.add_argument('--refresh', action='store_true')
    runner.add_argument('--wait-seconds', type=float, default=120)
    record = commands.add_parser('record-scout')
    record.add_argument('--file', type=Path, required=True, help='Original MCP maintenance data, not a generated success claim')
    args = parser.parse_args(argv)
    path = args.policy_path or policy.policy_path()
    receipt_path = path.with_name('last-self-update.json')
    try:
        if args.command == 'status':
            result = {'path': str(path), 'policy': policy.read_policy(path)}
            if receipt_path.exists():
                receipt = policy.read_document(receipt_path)
                result['last_update'] = {k: receipt[k] for k in (
                    'state', 'updated_at', 'scout_operation', 'next_tool', 'requires_new_session') if k in receipt}
        else:
            with maintenance_lock(path.with_name('self-update.lock')):
                if args.command == 'disable':
                    current = policy.read_policy(path)
                    current.update(schema=1, enabled=False, scout=False, skill_roots=[])
                    policy.atomic_write(path, current)
                    result = {'enabled': False}
                elif args.command == 'enable':
                    components = set(args.components.split(','))
                    if not components or components - {'skills', 'scout', 'routing', 'hooks'}:
                        raise ValueError('Unsupported maintenance components')
                    result = policy.enable_policy(check_updates.get_checks(8), components, path)
                elif args.command == 'reconcile-local':
                    result = reconcile_local(receipt_path)
                elif args.command == 'record-scout':
                    result = record_scout(receipt_path, policy.read_document(args.file))
                else:
                    checks = check_updates.get_checks(8, args.session_id, args.refresh)
                    approved = policy.read_policy(path)
                    result = _run_maintenance_locked(checks, approved, receipt_path,
                        policy.read_document(args.scout_update_schema) if args.scout_update_schema else None)
            if args.command == 'run':
                result = finish_local_wait(receipt_path, result, approved, min(600, max(0, args.wait_seconds)))
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
        print(json.dumps({'state': 'unknown', 'error': str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result.get('state') == 'failed' else 0


if __name__ == '__main__':
    raise SystemExit(main())
