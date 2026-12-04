#!/usr/bin/env python3
"""Read only explicit exec event streams; audit startup, not business verdicts."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


EXEC_INSTRUCTION = """[Mino exec startup protocol]
Apply this only if the current human request authorizes a multi-step Mino QA task.
After agent_task_start succeeds, display the actual startup_message/board_url as
intermediate commentary, NOT as a terminal final_answer. In the SAME TURN call
agent_task_event(startup_delivered=true, summary containing the actual board_url,
actual phase and next_action), then verify the CURRENT task's workflow binding
and perform the next authorized preparation/execution action. A get/list/link or
heartbeat alone does not finish startup. Report the actual phase and next action,
verify the owned current workflow, then perform a bounded mutation/authoring/debug
or formal action. Keep using tools while the current authoritative workflow says
work remains; only a verified current-scope closeout or factual non-final checkpoint
permits ending exec. Query failures are not completion: missing unrelated history
is optional, response_too_large requires bounded paging, 429 follows backoff, and
unknown writes must be reconciled by original identity rather than replayed. Do not wait for
another user message. If the model transport does not reliably preserve the
commentary channel, keep progress text alongside the next tool call in the same
response; do not emit content-only startup text with no subsequent tool call.
Do not invent bindings or receipts, weaken assertions, rerun old sessions, or
replay unknown writes. Real missing credentials/decisions, unavailable dependency,
unknown writes or exhausted recovery budgets still require an evidenced non-final
checkpoint with original IDs. Registration, announcement, heartbeat, or an exec
process exiting zero is not business completion/PASS. This rule does not activate
QA for diagnostics/development and does not suppress Desktop progress messages.
"""


def documents(value):
    """Decode MCP content blocks without treating nested success as outer success."""
    if isinstance(value, str):
        try:
            yield from documents(json.loads(value))
        except (ValueError, RecursionError):
            return
    elif isinstance(value, list):
        for item in value:
            yield from documents(item)
    elif isinstance(value, dict):
        if value.get('isError') is True or value.get('ok') is False or value.get('error'):
            return
        if value.get('ok') is True and isinstance(value.get('data'), dict):
            yield value['data']
            if value.get('agent_task_id') and isinstance(value.get('startup_protocol'), dict):
                yield {'task_id': value['agent_task_id'], 'startup_protocol': value['startup_protocol']}
        elif isinstance(value.get('task_id'), str):
            yield value
        for key in ('content', 'structuredContent', 'output', 'text'):
            if key in value:
                yield from documents(value[key])


def tool_identity(name, args):
    if not isinstance(args, dict):
        try:
            args = json.loads(args)
        except (ValueError, TypeError):
            return '', {}
    name = re.sub(r'^mcp__mino__', '', str(name or ''))
    if name == 'tool_invoke':
        body = args.get('arguments')
        body = dict(body) if isinstance(body, dict) else {}
        if args.get('agent_task_id'):
            if body.get('agent_task_id') and body['agent_task_id'] != args['agent_task_id']:
                return '', {}
            body['agent_task_id'] = args['agent_task_id']
        return str(args.get('name') or ''), body
    return name, args


def visible_text(value):
    if isinstance(value, str):
        text = value
    elif isinstance(value, list):
        text = '\n'.join(str(item.get('text') or '') for item in value if isinstance(item, dict))
    else:
        text = ''
    text = re.sub(r'\[([^\]]+)\]\(([^)]+)\)', r'\2', text)
    return ' '.join(text.replace('\\n', '\n').split())


class StartupAudit:
    def __init__(self, task_id='', workflow_id=''):
        self.requested_task_id = task_id
        self.requested_workflow_id = workflow_id
        self.tasks = {}
        self.pending_calls = {}
        self.seen_calls = set()
        self.seen_messages = set()
        self.session_id = ''
        self.completed = False
        self.typed_error = False
        self.transport_errors = 0
        self.malformed_lines = 0
        self.line = 0

    def call(self, ident, name, args, result):
        if ident and ident in self.seen_calls:
            return
        if ident:
            self.seen_calls.add(ident)
            self.pending_calls.pop(ident, None)
        name, args = tool_identity(name, args)
        values = list(documents(result))
        if not values:
            return
        task_id = str(args.get('agent_task_id') or args.get('task_id') or '')
        if name.startswith('agent_task_') and args.get('task_id') and args['task_id'] != task_id:
            return
        fresh = name == 'agent_task_start' and not args.get('resume_task_id')
        explicit_resume = self.requested_task_id and task_id == self.requested_task_id and name in {'agent_task_start', 'agent_task_get'}
        if (fresh or explicit_resume) and task_id not in self.tasks:
            for data in values:
                if (data.get('task_id') == task_id and data.get('source') == 'external_agent'
                        and (data.get('requires_visible_startup') is True or explicit_resume)
                        and isinstance(data.get('activity_plan'), list) and len(data['activity_plan']) > 1
                        and (explicit_resume or data.get('registration', {}).get('new_task_created') is not False)):
                    if len(self.tasks) >= 128:
                        self.malformed_lines += 1
                        return
                    self.tasks[task_id] = {'task_id': task_id, 'board_url': str(data.get('board_url') or ''),
                        'startup_message': visible_text(data.get('startup_message', '')),
                        'registered_line': self.line, 'visible_line': 0, 'delivery_line': 0,
                        'work_line': 0, 'blocker_line': 0, 'phase_line': 0, 'binding_line': 0,
                        'terminal_line': 0, 'report_line': 0, 'workflow_ids': [],
                        'design_only': bool(data['activity_plan']) and set(data['activity_plan']) <= {'analysis', 'case_design'}, 'stage': 'registered_only'}
                    if explicit_resume and data.get('startup_delivered'):
                        self.tasks[task_id]['delivery_line'] = self.line
                    break
        task = self.tasks.get(task_id)
        if not task:
            return
        matched = next((data for data in values if data.get('task_id') == task_id), None)
        for data in values:
            if data.get('task_id') != task_id:
                continue
            protocol = data.get('startup_protocol') or {}
            if (data.get('phase') and data.get('next_action')) or protocol.get('phase_reported'):
                task['phase_line'] = self.line
            ids = protocol.get('workflow_ids') or [r['id'] for r in data.get('links', [])
                if r.get('kind') == 'workflow' and r.get('relation', 'scope') == 'scope']
            if self.requested_workflow_id and self.requested_workflow_id not in ids:
                ids = []
            if ids:
                task.update(workflow_ids=ids, binding_line=self.line)
            if protocol.get('startup_ready') and protocol.get('progress_receipt'):
                task['work_line'] = self.line

        if name == 'agent_task_event' and matched is not None:
            if (args.get('status') in {'waiting_user', 'paused', 'failed', 'cancelled'}
                    and args.get('summary') and args.get('next_action')
                    and matched.get('reported_status', matched.get('status')) == args['status']):
                task.update(blocker_line=self.line, stage='explicit_checkpoint')
            if (args.get('startup_delivered') is True and matched.get('startup_delivered') is True
                    and task['visible_line'] and (not task['board_url'] or task['board_url'] in args.get('summary', ''))):
                task['delivery_line'] = self.line
                if not task['work_line'] and not task['blocker_line']:
                    task['stage'] = 'announced_only'
        elif task['delivery_line']:
            workflow = args.get('workflow_id')
            if (workflow and workflow in task['workflow_ids'] and name in {
                    'agent_workflow_start', 'agent_workflow_plan', 'agent_workflow_draft',
                    'agent_workflow_context', 'agent_workflow_execution', 'debug_case_execute', 'case_run'}
                    and not (name == 'agent_workflow_execution' and (args.get('execution') or {}).get('action') == 'query')):
                task['work_line'] = self.line
            if name == 'agent_workflow_report' and workflow in task['workflow_ids']:
                report = next((v for v in values if v.get('workflow_id') == workflow
                    and v.get('report_id') and v.get('final') is True
                    and (v.get('coverage') or {}).get('testing_closed') is True), None)
                if report and args.get('final') is True:
                    task['report_line'] = self.line
        if (task['design_only'] and matched is not None and task['delivery_line'] and task['phase_line']
                and matched.get('reported_status', matched.get('status')) == 'completed'
                and any(r.get('kind') == 'design_baseline' and r.get('relation', 'scope') == 'scope'
                        for r in matched.get('links', []))):
            task['binding_line'] = task['work_line'] = self.line
            task['completion_path'] = 'published_design_baseline'
        ready = all(task[k] for k in ('delivery_line', 'phase_line', 'binding_line', 'work_line'))
        if ready and not task['blocker_line']:
            task['stage'] = 'continued_after_startup'
        if (ready and name in {'agent_task_event', 'agent_task_get'} and matched is not None
                and matched.get('reported_status', matched.get('status')) == 'completed'):
            task.update(terminal_line=self.line, stage='completed_protocol')


    def message(self, item):
        ident = item.get('id')
        if ident and ident in self.seen_messages:
            return
        if ident:
            self.seen_messages.add(ident)
        text = visible_text(item.get('content') or item.get('text') or '')
        for task in self.tasks.values():
            expected = task['startup_message']
            if expected and expected in text:
                task['visible_line'] = self.line
                task['message_phase'] = str(item.get('phase') or item.get('channel') or 'unreported')

    def consume(self, row):
        self.line += 1
        if not isinstance(row, dict):
            self.malformed_lines += 1
            return
        kind = row.get('type')
        if kind == 'session_meta':
            self.session_id = str(row.get('payload', {}).get('id') or '')
        if kind == 'thread.started':
            self.session_id = str(row.get('thread_id') or '')
        if kind in {'turn.completed', 'turn_complete'}:
            self.completed = True
        if kind == 'turn.failed':
            self.typed_error = True
        if kind == 'error':
            self.transport_errors += 1
        if kind == 'event_msg':
            row = row.get('payload') or {}
            kind = row.get('type')
            self.completed |= kind == 'task_complete'
            self.typed_error |= kind == 'turn_aborted'
            self.transport_errors += kind == 'error'
        if kind in {'item.completed', 'item_completed'}:
            item = row.get('item') or {}
            sub = item.get('type')
            if sub in {'McpToolCall', 'mcp_tool_call'} and item.get('server') == 'mino':
                self.call(item.get('id'), item.get('tool'), item.get('arguments'), item.get('result'))
            if sub in {'AgentMessage', 'agent_message'}:
                self.message(item)
        if kind == 'response_item':
            item = row.get('payload') or {}
            sub = item.get('type')
            if sub == 'function_call':
                name, args = tool_identity(item.get('name'), item.get('arguments'))
                if name.startswith('agent_') or name in {'case_run', 'debug_case', 'debug_case_execute', 'integration_entries', 'source_deliver', 'source_write_receipt'}:
                    ident = item.get('call_id')
                    if ident not in self.seen_calls:
                        self.pending_calls[ident] = (item.get('name'), item.get('arguments'))
            if sub == 'function_call_output':
                ident = item.get('call_id')
                if ident in self.pending_calls:
                    name, args = self.pending_calls.pop(ident)
                    self.call(ident, name, args, item.get('output'))
            if sub == 'message' and item.get('role') == 'assistant':
                self.message(item)

    def receipt(self):
        tasks = [{k: v for k, v in task.items() if k != 'startup_message'} for task in self.tasks.values()]
        incomplete = [task['task_id'] for task in tasks if task['stage'] not in
                      {'continued_after_startup', 'completed_protocol', 'explicit_checkpoint'}]
        unclosed = [task['task_id'] for task in tasks if task['stage'] != 'explicit_checkpoint'
                    and not task['terminal_line'] and not task['report_line']]
        only_announcement = any(not task['delivery_line'] or not (task['phase_line'] or task['binding_line'])
                                for task in tasks if task['task_id'] in incomplete)
        reason = ('event_stream_invalid' if self.malformed_lines else 'exec_transport_error' if self.typed_error
                  else 'exec_not_completed' if not self.completed
                  else ('startup_only_completion' if only_announcement else 'startup_chain_incomplete') if incomplete
                  else 'long_task_completion_unverified' if unclosed else '')
        return {'contract': 'exec_startup_audit.v2', 'ok': not bool(reason), 'reason_code': reason,
                'session_id': self.session_id, 'task_complete': self.completed,
                'applicable': bool(tasks), 'tasks': tasks, 'incomplete_task_ids': incomplete,
                'unclosed_task_ids': unclosed, 'transport_errors': self.transport_errors,
                'scope': 'startup_chain_and_current_scope_closeout', 'business_verdict': 'not_evaluated',
                'automatic_resume': False, 'writes_replayed': False, 'malformed_lines': self.malformed_lines}


def audit_file(path: Path):
    audit = StartupAudit()
    with path.open(encoding='utf-8') as stream:
        for line in stream:
            try:
                audit.consume(json.loads(line))
            except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
                audit.malformed_lines += 1
    return audit.receipt()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--jsonl', type=Path, required=True, help='Explicitly supplied rollout or exec --json event file')
    args = parser.parse_args()
    try:
        receipt = audit_file(args.jsonl)
    except OSError as error:
        parser.exit(2, f'{type(error).__name__}: cannot read supplied event file\n')
    print(json.dumps(receipt, ensure_ascii=False, indent=2))
    return 0 if receipt['ok'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
