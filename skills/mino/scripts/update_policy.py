"""Per-user, explicitly enabled maintenance scope; never grants first installs."""
from __future__ import annotations

import json
import os
from pathlib import Path
import stat
import tempfile
import time


def policy_path() -> Path:
    override = os.environ.get('MINO_SELF_UPDATE_POLICY_PATH')
    if override:
        return Path(override).expanduser().absolute()
    base = os.environ.get('APPDATA' if os.name == 'nt' else 'XDG_CONFIG_HOME')
    root = Path(base) if base and Path(base).is_absolute() else Path.home() / '.config'
    return root / 'mino' / 'self-update.json'


def read_document(path: Path) -> dict:
    fd = os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0))
    with os.fdopen(fd, 'rb') as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
            raise ValueError('Maintenance state must be a regular file')
        content = handle.read(65537)
    if len(content) > 65536:
        raise ValueError('Maintenance state exceeds 64 KiB')
    data = json.loads(content)
    if not isinstance(data, dict):
        raise ValueError('Maintenance state must be an object')
    return data


def atomic_write(path: Path, data: dict) -> None:
    content = json.dumps(data, ensure_ascii=False, indent=2) + '\n'
    if len(content.encode()) > 65536:
        raise ValueError('Maintenance state exceeds 64 KiB')
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix='.mino-maintenance-')
    tmp = Path(name)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def read_policy(path: Path | None = None) -> dict:
    try:
        data = read_document(path or policy_path())
        if (type(data.get('schema')) is not int or data['schema'] != 1
                or type(data.get('enabled')) is not bool
                or type(data.get('scout')) is not bool
                or not isinstance(data.get('skill_roots'), list)
                or not all(isinstance(p, str) and Path(p).is_absolute() for p in data['skill_roots'])
                or not all(isinstance(data.get(k, ''), str) and (not data.get(k) or Path(data[k]).is_absolute())
                           for k in ('routing_path', 'guard_path'))):
            raise ValueError('Invalid self-update policy')
        return {**data, 'source': 'user'}
    except FileNotFoundError:
        return {'enabled': False, 'source': 'default'}
    except (OSError, ValueError, RecursionError):
        return {'enabled': False, 'source': 'invalid'}


def enable_policy(checks: dict, components: set[str], path: Path | None = None) -> dict:
    roots = [row['root'] for row in checks['skills']
             if row.get('current') and row.get('state') != 'not_installed'] if 'skills' in components else []
    data = {'schema': 1, 'enabled': True, 'approved_at': int(time.time()),
            'skill_roots': roots, 'scout': 'scout' in components and checks['scout']['state'] != 'not_installed',
            'routing_path': '', 'guard_path': ''}
    for component, key, state_key in [('routing', 'routing_path', 'routing_policy'), ('hooks', 'guard_path', 'codex_guard')]:
        state = checks[state_key]
        if component in components and state.get('state') in {'current', 'outdated'}:
            data[key] = state['path']
    atomic_write(path or policy_path(), data)
    return {**data, 'source': 'user'}


def authorize(checks: dict, policy: dict | None = None) -> dict:
    policy = read_policy() if policy is None else policy
    automatic, pending = [], []
    for original in [*checks.get('consent_actions', []), *checks.get('automatic_actions', [])]:
        action = dict(original)
        action['requires_user_confirmation'] = True
        action.pop('authorization', None)
        kind = action.get('kind')
        allowed = False
        if policy.get('enabled') is True:
            if kind == 'update_skill':
                allowed = action.get('root') in policy.get('skill_roots', [])
            elif kind == 'update_scout':
                allowed = (policy.get('scout') is True and bool(action.get('build_id'))
                           and bool(action.get('release_tag')) and action.get('command') is not None)
            elif kind == 'install_routing_policy':
                allowed = (checks['routing_policy'].get('state') == 'outdated'
                           and action.get('path') == policy.get('routing_path'))
            elif kind == 'install_codex_guard':
                allowed = (checks['codex_guard'].get('state') == 'outdated'
                           and action.get('path') == policy.get('guard_path'))
        if allowed:
            action.update(requires_user_confirmation=False, authorization='standing_user_consent')
            automatic.append(action)
        else:
            pending.append(action)
    return {**checks, 'self_update_policy': {'enabled': policy.get('enabled') is True,
                                            'source': policy.get('source', 'user')},
            'automatic_actions': automatic, 'consent_actions': pending, 'consent_required': bool(pending),
            'startup_policy': 'Run self_update.py run for automatic_actions already authorized by this user. '
                              'An explicit update request is approval for its stated scope; do not ask again. '
                              'Ask only for remaining consent_actions. Never interrupt running work, '
                              'install missing components, activate QA, or report accepted updates as completed.'}
