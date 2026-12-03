#!/usr/bin/env python3
"""Run one opt-in Codex exec with startup guidance and a fail-closed receipt."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from exec_startup import EXEC_INSTRUCTION, StartupAudit
from agent_preferences import read_preferences, startup_policy


def exclusive(path):
    path = path.expanduser().resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    return os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w', encoding='utf-8')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--codex', default='codex', help='Codex executable; never invoked through a shell')
    parser.add_argument('--cwd', type=Path, required=True)
    parser.add_argument('--model')
    parser.add_argument('--task-id', default='', help='Explicit current human-authorized task to audit when reusing a board; never automatically resumes it')
    parser.add_argument('--workflow-id', default='', help='Explicit verified workflow identity for that task')
    parser.add_argument('--prompt-file', type=Path, required=True)
    parser.add_argument('--events', type=Path, required=True)
    parser.add_argument('--receipt', type=Path, required=True)
    parser.add_argument('--last-message', type=Path)
    parser.add_argument('--codex-arg', action='append', default=[], help='Additional native CLI argument; use = for leading dashes')
    parser.add_argument('--require-startup', action='store_true', help='Also reject a completed run with no observed QA registration')
    args = parser.parse_args(argv)
    cwd = args.cwd.expanduser().resolve()
    if not cwd.is_dir():
        parser.error('--cwd must be an existing directory')
    if any(value.split('=', 1)[0] in {'resume', 'fork', 'review', '--remote', '--worktree'} for value in args.codex_arg):
        parser.error('this runner starts one local exec; resume/fork/review/remote/worktree are not supported')
    reserved = {'--json', '--cd', '-C', '--model', '-m', '--output-last-message', '-o'}
    if any(value.split('=', 1)[0] in reserved or value in {'-', '--'}
           or any(value.startswith(short) and value != short for short in ('-m', '-C', '-o'))
           for value in args.codex_arg):
        parser.error('use runner options for model, cwd, output and prompt; structured events cannot be overridden')
    outputs = [args.events, args.receipt] + ([args.last_message] if args.last_message else [])
    paths = [p.expanduser().resolve() for p in outputs]
    if len(set(paths)) != len(paths) or args.prompt_file.expanduser().resolve() in paths:
        parser.error('prompt, event, receipt and last-message paths must be distinct')
    if any(p.exists() or p.is_symlink() for p in paths):
        parser.error('output files must be new; existing evidence is never overwritten')
    try:
        prompt = args.prompt_file.expanduser().read_text(encoding='utf-8')
    except OSError:
        parser.error('cannot read --prompt-file')
    command = [args.codex, 'exec', '--json', '--cd', str(cwd)]
    if args.model:
        command += ['--model', args.model]
    if args.last_message:
        command += ['--output-last-message', str(args.last_message.expanduser().resolve())]
    command += [*args.codex_arg, '-']
    if args.workflow_id and not args.task_id:
        parser.error('--workflow-id requires an explicit --task-id')
    preferences = read_preferences()
    audit = StartupAudit(args.task_id, args.workflow_id)
    exit_code = None
    failure = ''
    # Reserve both evidence files before starting the child; no automatic retries.
    with ExitStack() as stack:
        try:
            events = stack.enter_context(exclusive(args.events))
            receipt_file = stack.enter_context(exclusive(args.receipt))
            if args.last_message:
                with exclusive(args.last_message):
                    pass
        except OSError as error:
            parser.exit(2, f'{type(error).__name__}: cannot reserve new output files\n')
        try:
            source = stack.enter_context(tempfile.TemporaryFile(mode='w+', encoding='utf-8'))
            source.write(EXEC_INSTRUCTION + '\n'
                         + startup_policy(preferences)
                         + ' If an active Mino QA guard returns a startup preference snapshot, use that snapshot.\n'
                         + '[Original human request]\n' + prompt)
            source.seek(0)
            # A seekable stdin avoids write/read pipe deadlocks on large prompts or early child exits.
            with subprocess.Popen(command, cwd=cwd, stdin=source, stdout=subprocess.PIPE,
                                  text=True, encoding='utf-8') as process:
                try:
                    for line in process.stdout:
                        events.write(line)
                        events.flush()
                        sys.stdout.write(line)
                        sys.stdout.flush()
                        try:
                            audit.consume(json.loads(line))
                        except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
                            audit.malformed_lines += 1
                    exit_code = process.wait()
                except BaseException:
                    process.terminate()
                    try:
                        process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
                    raise
        except KeyboardInterrupt:
            failure = 'runner_interrupted_execution_unknown'
        except (OSError, UnicodeError) as error:
            failure = 'runner_error:' + type(error).__name__
        result = audit.receipt()
        result['codex_exit_code'] = exit_code
        result['launcher_agent_preferences'] = preferences
        if failure:
            result.update(ok=False, reason_code=failure)
        elif exit_code != 0:
            result.update(ok=False, reason_code='codex_process_failed')
        elif args.require_startup and not result['applicable'] and result['ok']:
            result.update(ok=False, reason_code='startup_receipt_missing')
        receipt_file.write(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
        receipt_file.flush()
    if not result['ok']:
        print('[Mino exec checkpoint] ' + result['reason_code'] + '; receipt=' + str(args.receipt)
              + '; no automatic resume/replay; business result not evaluated', file=sys.stderr)
        return 130 if failure.startswith('runner_interrupted') else exit_code if exit_code and exit_code > 0 else 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
