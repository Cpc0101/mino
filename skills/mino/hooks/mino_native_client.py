#!/usr/bin/env python3
"""Translate native client callbacks to the shared turn-scoped guard engine."""
from __future__ import annotations

import argparse
from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import re
import shlex
import sys
import time

import mino_continuation as state
import mino_post_tool_use as post
import mino_pre_tool_use as pre
import mino_stop_continue as stop
import mino_user_prompt_submit as prompt

EVENTS = {
    'beforeSubmitPrompt': 'UserPromptSubmit', 'sessionStart': 'SessionStart',
    'preToolUse': 'PreToolUse', 'postToolUse': 'PostToolUse',
    'beforeMCPExecution': 'PreToolUse', 'afterMCPExecution': 'PostToolUse',
    'beforeShellExecution': 'PreToolUse', 'stop': 'Stop',
    'preCompact': 'PreCompact', 'afterAgentResponse': 'Response',
}
UI_COMMAND = re.compile(r'\b(?:adb|appium|pywinauto|osascript|cliclick)\b|\bxcrun\s+simctl\b', re.I)


def parse_json(value):
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return value
    return value


def normalize(client: str, raw: dict) -> dict:
    value = dict(raw)
    if client == 'cursor':
        value['session_id'] = raw.get('conversation_id') or raw.get('session_id')
        value['turn_id'] = raw.get('generation_id', '')
        value['hook_event_name'] = EVENTS.get(raw.get('hook_event_name'), raw.get('hook_event_name'))
        value['tool_response'] = parse_json(raw.get('result_json', raw.get('tool_output')))
    name = str(raw.get('tool_name') or '')
    if name.startswith('MCP:'):
        name = name[4:]
    server = str(raw.get('mcp_server_name') or '')
    if server.lower() in {'mino', 'nexus', 'mino-nexus', 'mino_nexus'}:
        server = 'mino'
    if name and not name.startswith('mcp__') and server:
        name = 'mcp__' + server + '__' + name
    value['tool_name'] = {'Bash': 'exec_command', 'PowerShell': 'exec_command',
                          'Shell': 'exec_command', 'Read': 'read_file'}.get(name, name)
    value['tool_input'] = parse_json(raw.get('tool_input', {}))
    if raw.get('hook_event_name') == 'beforeShellExecution':
        value.update(tool_name='exec_command', tool_input={'command': raw.get('command', '')})
    if client == 'claude':
        value['tool_response'] = raw.get('tool_response')
    return value


def client_record(session_id: str) -> Path:
    return state.hooks_dir() / 'mino-native-turns' / (state.session_key(session_id) + '.json')


def native_context(client: str, text: str) -> str:
    meta = state.read_json(state.hooks_dir().parent / 'native.json')
    command = shlex.quote(sys.executable) + ' ' + shlex.quote(meta['installer']) + ' --client ' + client
    text = text.replace('install_codex_guard.py', command)
    engine = state.hooks_dir().parent / 'engine.json'
    text += ('\nExplicit QA activation only: ' + command + ' --activate-startup-session <real-session-id> --profile testing|execute-only; '
             'verified binding: ' + command + ' --activate-session <real-session-id> --workflow-id <verified-id> --profile testing|execute-only; '
             'task switch: ' + command + ' --deactivate-session <real-session-id>. '
             'Native client: ' + client + '. Use only the activation command above for this client. '
             'For agent_context.py or cached QA preflight, pass --hooks-path ' + shlex.quote(str(engine))
             + ' or --session-cache-dir ' + shlex.quote(str(state.hooks_dir()))
             + ', respectively; never use another client\'s default state. Installation never activates QA.')
    return text


def capture(function, *args) -> dict:
    output = io.StringIO()
    with redirect_stdout(output):
        function(*args)
    rendered = output.getvalue().strip()
    return json.loads(rendered) if rendered else {}


def detach(client: str, value: dict) -> dict:
    return capture(prompt.handle, value, value['session_id'])


def response(client: str, event: str, engine: dict) -> dict:
    specific = engine.get('hookSpecificOutput', {})
    context = specific.get('additionalContext', '')
    if context:
        context = native_context(client, context)
    if client == 'claude':
        if context:
            engine = dict(engine, hookSpecificOutput=dict(specific, additionalContext=context))
        return engine
    if event == 'UserPromptSubmit':
        return {'continue': True}
    if event == 'PreToolUse':
        denied = specific.get('permissionDecision') == 'deny'
        result = {'permission': 'deny' if denied else 'allow'}
        if denied:
            reason = specific.get('permissionDecisionReason', 'Mino testing guard denied this action')
            result.update(agent_message=reason, user_message=reason)
        return result
    return {'additional_context': context} if context and event in {'SessionStart', 'PostToolUse'} else {}


def handle(client: str, raw: dict) -> dict:
    value = normalize(client, raw)
    session = value.get('session_id')
    event = value.get('hook_event_name')
    if state.session_key(session) is None:
        return response(client, event, {})
    with state.session_transaction(session):
        record_path = client_record(session)
        record = state.read_json(record_path)
        if event == 'SessionStart':
            meta = state.read_json(state.hooks_dir().parent / 'native.json')
            routing = Path(meta['routing_path']).read_text(encoding='utf-8')
            if raw.get('source') == 'compact':
                recovery = state.compaction_recovery_context(session)
            else:
                recovery = ''
                detach(client, value)
            identity = '[Mino native identity] Real session_id=' + json.dumps(session) + '. '
            return response(client, event, {'hookSpecificOutput': {
                'hookEventName': 'SessionStart', 'additionalContext': routing + '\n' + identity + recovery}})
        if event == 'UserPromptSubmit':
            pending = record.pop('followup', {})
            digest = hashlib.sha256(str(raw.get('prompt', '')).encode()).hexdigest()
            continuation = (client == 'cursor' and pending.get('sha256') == digest
                            and pending.get('expires_at', 0) > time.time() and state.marker_active(session))
            record.update(generation=value.get('turn_id', ''), last_response='', context_pending=True)
            state.atomic_write(record_path, record)
            if continuation:
                return {'continue': True}
            detached = response(client, event, detach(client, value))
            prompt.prune()
            return detached
        if client == 'cursor' and event in {'PreToolUse', 'PostToolUse', 'Stop'}:
            generation = value.get('turn_id')
            if generation and record.get('generation') != generation:
                detach(client, value)
                record.update(generation=generation, last_response='', context_pending=True)
                record.pop('followup', None)
                state.atomic_write(record_path, record)
        if event == 'Response':
            record['last_response'] = str(raw.get('text', ''))[:state.MAX_CHECKPOINT_MESSAGE_CHARS]
            state.atomic_write(record_path, record)
            return {}
        if event == 'PreToolUse':
            # Only beforeMCPExecution owns MCP tool guards and dispatch intents.
            # Cursor also emits generic preToolUse for the same physical MCP call.
            generic_mcp = client == 'cursor' and raw.get('hook_event_name') == 'preToolUse' and (
                str(raw.get('tool_name', '')).startswith('MCP:')
                or str(value.get('tool_name', '')).startswith('mcp__')
                or state.effective_tool(value).get('tool_name') in state.DISPATCH_TOOLS)
            if generic_mcp:
                return response(client, event, {})
            state.record_turn_tool(session, value)
            effective = state.effective_tool(value)
            args = effective.get('tool_input')
            command = json.dumps(args, ensure_ascii=False)
            shell = effective.get('tool_name') == 'exec_command'
            ui_tool = bool(re.search(r'(?:playwright|puppeteer|computer_use|browser_|cua_repl|capture_screen)',
                                     effective.get('tool_name', ''), re.I))
            if state.marker_active(session) and (ui_tool or shell and (
                    UI_COMMAND.search(command) or pre.browser_automation(effective))):
                result = {'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                          'permissionDecisionReason': 'Explicit Mino QA target UI actions must use Scout. '
                          'Deactivate this client guard before non-testing development.'}}
            else:
                result = capture(pre.handle, value)
            return response(client, event, result)
        if event == 'PostToolUse':
            # Cursor's MCP-specific callback carries the authoritative server identity and result.
            generic_mcp = client == 'cursor' and raw.get('hook_event_name') == 'postToolUse' and (
                str(raw.get('tool_name', '')).startswith('MCP:')
                or str(value.get('tool_name', '')).startswith('mcp__'))
            result = {} if generic_mcp else capture(post.handle, value, session)
            if client == 'cursor' and record.get('context_pending'):
                record['context_pending'] = False
                state.atomic_write(record_path, record)
                result.setdefault('hookSpecificOutput', {}).update(hookEventName='PostToolUse', additionalContext=
                    result.get('hookSpecificOutput', {}).get('additionalContext', '') +
                    '\n[Mino native identity] Real session_id=' + json.dumps(session) + '. Classify the CURRENT request; '
                    'non-testing and development-time real-device validation use normal tools. '
                    'Only explicit QA activates install_codex_guard.py --activate-startup-session ' + shlex.quote(session)
                    + ' --profile testing|execute-only. Never auto-resume old tasks.')
            return response(client, event, result)
        if event == 'Stop':
            if client == 'cursor' and raw.get('status') in {'aborted', 'error'}:
                return {}
            if client == 'cursor':
                value['last_assistant_message'] = record.get('last_response', '')
            result = capture(stop.handle, value, session)
            if client == 'cursor' and result.get('decision') == 'block':
                message = native_context(client, result['reason'])
                record['followup'] = {'sha256': hashlib.sha256(message.encode()).hexdigest(),
                                      'expires_at': time.time() + 120}
                state.atomic_write(record_path, record)
                return {'followup_message': message}
            return response(client, event, result)
        if event in {'PreCompact', 'PostCompact'}:
            state.capture_compact_capsule(session, value, completed=event == 'PostCompact')
        return {}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--client', required=True, choices=['cursor', 'claude'])
    args = parser.parse_args()
    try:
        raw = json.load(sys.stdin)
    except ValueError:
        raw = {}
    if not isinstance(raw, dict):
        raw = {}
    try:
        result = handle(args.client, raw)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        event = normalize(args.client, raw).get('hook_event_name')
        session = normalize(args.client, raw).get('session_id')
        active = state.session_key(session) is not None and state.marker_active(session)
        result = response(args.client, event, {'hookSpecificOutput': {
            'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
            'permissionDecisionReason': 'Native guard error: ' + type(exc).__name__}} if active and event == 'PreToolUse' else {})
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
