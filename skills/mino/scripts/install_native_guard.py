#!/usr/bin/env python3
"""Install native Cursor/Claude callbacks without changing unrelated settings."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from maintenance_lock import file_lock
import shlex
import sys

import install_codex_guard as engine
import install_routing_policy as routing

ADAPTER = 'mino_native_client.py'
CURSOR_EVENTS = ['sessionStart', 'beforeSubmitPrompt', 'preToolUse', 'postToolUse',
                 'beforeShellExecution', 'beforeMCPExecution', 'afterMCPExecution',
                 'afterAgentResponse', 'preCompact', 'stop']
CLAUDE_EVENTS = ['SessionStart', 'UserPromptSubmit', 'PreToolUse', 'PostToolUse',
                 'PreCompact', 'PostCompact', 'Stop']


def layout(client: str, home: Path | None = None) -> dict:
    base = (home or Path.home()) / ('.' + client)
    return {'base': base, 'config': base / ('hooks.json' if client == 'cursor' else 'settings.json'),
            'routing': base / ('mino-routing.md' if client == 'cursor' else 'CLAUDE.md'),
            'engine': base / 'mino-guard' / 'engine.json',
            'adapter': base / 'mino-guard' / 'hooks' / ADAPTER,
            'metadata': base / 'mino-guard' / 'native.json'}


def groups(client: str, paths: dict) -> dict:
    command = shlex.quote(sys.executable) + ' ' + shlex.quote(str(paths['adapter'])) + ' --client ' + client
    if client == 'cursor':
        return {event: {'command': command, 'timeout': 10,
                        **({'loop_limit': None} if event == 'stop' else {})} for event in CURSOR_EVENTS}
    return {event: {'hooks': [{'type': 'command', 'command': command, 'timeout': 10}],
                    **({'matcher': '*'} if event not in {'Stop', 'UserPromptSubmit'} else {})}
            for event in CLAUDE_EVENTS}


def owned(entry: dict, adapter: Path) -> bool:
    commands = [entry.get('command', '')] + [row.get('command', '') for row in entry.get('hooks', [])]
    return any(str(adapter) in str(command) for command in commands)


def routing_block(client: str) -> str:
    block = routing._template_block()
    block = block.replace('re-run `scripts/install_routing_policy.py --apply`',
                          're-run `scripts/install_native_guard.py --client ' + client + ' --apply`')
    note = ('\nNative ' + client + ' binding: use `scripts/install_native_guard.py --client ' + client
            + ' --activate-startup-session <real-session-id> --profile testing|execute-only`, then '
            '`--activate-session <real-session-id> --workflow-id <verified-id> --profile testing|execute-only`. '
            'Use `--deactivate-session <real-session-id>` before returning to development. '
            'These commands target this client\'s own engine; installing hooks never activates QA.\n')
    return block.replace(routing.END_MARKER, note + routing.END_MARKER)


def inspect(client: str, home: Path | None = None) -> dict:
    paths = layout(client, home)
    result = {'client': client, 'config': str(paths['config']), 'routing_path': str(paths['routing']),
              'state': 'missing', 'default_active': False, 'runtime_loaded': 'unverified', 'events': {}}
    try:
        payload = engine._read_json(paths['config'])
        hooks = payload.get('hooks', {})
        if not isinstance(hooks, dict):
            raise ValueError('hooks must be an object')
        desired = groups(client, paths)
        for event, entry in desired.items():
            entries = hooks.get(event, [])
            if not isinstance(entries, list) or any(not isinstance(row, dict) for row in entries):
                raise ValueError('invalid hooks.' + event)
            result['events'][event] = 'current' if [row for row in entries if owned(row, paths['adapter'])] == [entry] else 'missing_or_outdated'
        text = routing._read_text(paths['routing'])
        span = routing._managed_span(text)
        result['routing'] = 'current' if span and text[span[0]:span[1]].replace('\r\n', '\n') == routing_block(client) else 'missing_or_outdated'
        result['engine'] = engine.inspect_guard(paths['engine'])['state']
        result['adapter'] = 'current' if paths['adapter'].is_file() and paths['adapter'].read_text() == engine.source_text(ADAPTER) else 'missing_or_outdated'
        meta = engine._read_json(paths['metadata'])
        result['metadata'] = 'current' if meta == {'client': client, 'installer': str(Path(__file__).resolve()),
                                                 'routing_path': str(paths['routing'])} else 'missing_or_outdated'
        disabled = client == 'claude' and (payload.get('disableAllHooks') is True or payload.get('allowManagedHooksOnly') is True)
        result['state'] = 'current' if not disabled and all(value == 'current' for value in result['events'].values()) and all(
            result.get(key) == 'current' for key in ['routing', 'engine', 'adapter', 'metadata']) else 'missing_or_outdated'
        if disabled:
            result['state'] = 'disabled'
    except (OSError, ValueError, routing.PolicyConflict) as exc:
        result.update(state='conflict', reason=str(exc))
    return result


def apply(client: str, home: Path | None = None) -> dict:
    paths = layout(client, home)
    with file_lock(paths['config'].with_name("." + paths['config'].name + ".mino.lock")):
        return _apply_locked(client, home, paths)


def _apply_locked(client, home, paths):
    for path in [paths['config'], paths['routing'], paths['engine'], paths['adapter'], paths['metadata']]:
        if path.is_symlink():
            raise ValueError('Refusing to replace a symlink: ' + str(path))
    payload = engine._read_json(paths['config'])
    hooks = payload.setdefault('hooks', {})
    if not isinstance(hooks, dict):
        raise ValueError('hooks must be an object')
    desired = groups(client, paths)
    if client == 'cursor' and payload.get('version', 1) != 1:
        raise ValueError('Unsupported Cursor hooks schema version')
    for event in desired:
        entries = hooks.get(event, [])
        if not isinstance(entries, list) or any(not isinstance(row, dict) for row in entries):
            raise ValueError('invalid hooks.' + event)
    if client == 'claude' and payload.get('allowManagedHooksOnly') is True:
        raise ValueError('Managed-only hook restriction is configured; preserve it rather than bypass policy')
    text = routing._read_text(paths['routing'])
    span = routing._managed_span(text)
    newline = routing._detect_newline(text)
    block = routing_block(client).replace('\n', newline)
    updated = text[:span[0]] + block + text[span[1]:] if span else text + routing._separator(text, newline) + block
    for target in [paths['config'], paths['routing']]:
        if target.is_file():
            data = target.read_bytes()
            backup = paths['metadata'].parent / 'backups' / (target.name + '.' + hashlib.sha256(data).hexdigest()[:16])
            if not backup.exists():
                engine._atomic_write(backup, data.decode('utf-8'), 0o600)
    engine._apply(paths['engine'])
    engine._atomic_write(paths['adapter'], engine.source_text(ADAPTER), 0o700)
    metadata = {'client': client, 'installer': str(Path(__file__).resolve()), 'routing_path': str(paths['routing'])}
    engine._atomic_write(paths['metadata'], json.dumps(metadata, indent=2) + '\n', 0o600)
    routing._atomic_write(paths['routing'], updated)
    for event, entry in desired.items():
        hooks[event] = [row for row in hooks.get(event, []) if not owned(row, paths['adapter'])] + [entry]
    if client == 'cursor':
        payload.setdefault('version', 1)
        if payload['version'] != 1:
            raise ValueError('Unsupported Cursor hooks schema version')
    elif payload.get('disableAllHooks') is True:
        payload['disableAllHooks'] = False
    engine._atomic_write(paths['config'], json.dumps(payload, ensure_ascii=False, indent=2) + '\n', 0o600)
    result = inspect(client, home)
    if result['state'] != 'current':
        raise ValueError('Native installation did not verify current: ' + json.dumps(result))
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--client', required=True, choices=['cursor', 'claude'])
    parser.add_argument('--home', type=Path, help='Explicit isolated test home')
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--apply', action='store_true')
    action.add_argument('--check', action='store_true')
    action.add_argument('--activate-startup-session')
    action.add_argument('--activate-session')
    action.add_argument('--deactivate-session')
    action.add_argument('--checkpoint-startup-session')
    parser.add_argument('--reason', default='')
    parser.add_argument('--next-action', default='')
    parser.add_argument('--evidence', action='append', default=[])
    parser.add_argument('--profile', choices=['testing', 'execute-only'], default='')
    parser.add_argument('--workflow-id', default='')
    parser.add_argument('--task-id', default='')
    args = parser.parse_args()
    try:
        if args.apply:
            result = apply(args.client, args.home)
        elif args.activate_startup_session or args.activate_session or args.deactivate_session or args.checkpoint_startup_session:
            if not args.deactivate_session and inspect(args.client, args.home)['state'] != 'current':
                raise ValueError('Install and verify this client\'s native hooks first')
            path = layout(args.client, args.home)['engine']
            if args.checkpoint_startup_session:
                result = engine.record_startup_checkpoint(path, args.checkpoint_startup_session, args.reason, args.next_action, args.evidence)
            elif args.activate_startup_session:
                result = engine.set_startup_session(path, args.activate_startup_session, args.profile, args.task_id)
            else:
                session = args.activate_session or args.deactivate_session
                result = engine.set_session(path, session, bool(args.activate_session), args.profile, args.workflow_id, args.task_id)
        else:
            result = inspect(args.client, args.home)
    except (OSError, ValueError, routing.PolicyConflict) as exc:
        print(json.dumps({'ok': False, 'error': str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
