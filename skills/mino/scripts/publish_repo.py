#!/usr/bin/env python3
"""Publish an explicit, reviewed batch; retain all unrelated working-tree changes."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile


class PublishError(RuntimeError):
    pass


def run(repo, args, *, timeout=120, env=None):
    try:
        result = subprocess.run(args, cwd=repo, capture_output=True, timeout=timeout, env=env)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise PublishError('command_unavailable_or_timed_out') from exc
    return result


def git(repo, *args, check=True, env=None):
    result = run(repo, ['git', '--literal-pathspecs', *args], env=env)
    if check and result.returncode:
        raise PublishError('git_' + args[0] + '_failed')
    return result.stdout


@contextmanager
def repository_lock(common_dir):
    lock = common_dir / 'mino-publish.lock'
    with lock.open('a+b') as handle:
        try:
            if os.name == 'nt':
                import msvcrt
                if os.fstat(handle.fileno()).st_size == 0:
                    handle.write(b'\0')
                    handle.flush()
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise PublishError('repository_publish_already_in_progress') from exc
        yield


@contextmanager
def private_index(repo):
    """Git hooks see the candidate index; other Git writers honor index.lock."""
    index = repo / os.fsdecode(git(repo, 'rev-parse', '--git-path', 'index').rstrip(b'\n'))
    lock = index.with_name(index.name + '.lock')
    try:
        handle = lock.open('xb')
    except FileExistsError as exc:
        raise PublishError('repository_index_locked') from exc
    promoted = False
    try:
        with tempfile.TemporaryDirectory(prefix='.mino-index-', dir=index.parent) as directory:
            candidate = Path(directory) / 'index'
            if index.exists():
                # Git detects same-timestamp worktree edits using index mtime.
                shutil.copy2(index, candidate)

            def promote():
                nonlocal promoted
                with candidate.open('rb') as source:
                    shutil.copyfileobj(source, handle)
                handle.flush()
                stamp = candidate.stat()
                os.utime(lock, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
                os.fsync(handle.fileno())
                handle.close()
                os.replace(lock, index)
                promoted = True

            yield {**os.environ, 'GIT_INDEX_FILE': str(candidate)}, promote
    finally:
        handle.close()
        if not promoted:
            lock.unlink(missing_ok=True)


def paths_from(value):
    if not isinstance(value, list) or not value or any(not isinstance(p, str) for p in value):
        raise PublishError('explicit_file_paths_required')
    paths = sorted(set(value))
    for path in paths:
        p = PurePosixPath(path)
        if p.is_absolute() or '..' in p.parts or '.' in p.parts or not p.parts or path != p.as_posix() or '.git' in p.parts:
            raise PublishError('unsafe_path')
        if p.name.startswith('.env') or p.suffix in {'.pem', '.key', '.p12', '.pfx'}:
            raise PublishError('credential_file_not_publishable')
    return paths


def selected_snapshot(repo, paths, *, allow_missing=()):
    result = {}
    tracked = set(git(repo, 'ls-files', '-z').decode().split('\0'))
    for path in paths:
        file = repo / path
        if any(part.is_symlink() for part in [file, *file.parents] if part != repo.parent):
            raise PublishError('symlink_not_publishable')
        if file.is_dir() or not file.exists() and path not in tracked and path not in allow_missing:
            raise PublishError('path_not_a_file_or_tracked_deletion')
        data = file.read_bytes() if file.exists() else None
        if data is not None and (re.search(rb'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----', data)
                or re.search(rb'\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[A-Z0-9]{16})\b', data)
                or re.search(rb'(?i)(?:password|passwd|access_token|api_key|secret_key)\s*[=:]\s*[\"\'][A-Za-z0-9+/=_-]{12,}[\"\']', data)):
            raise PublishError('credential_literal_detected:' + path)
        result[path] = hashlib.sha256(data).hexdigest() if data is not None else None
    return result


def _scout_command(override=''):
    if override:
        parts = shlex.split(override)
        if parts:
            return parts
    found = shutil.which('mino-scout')
    if found:
        return [found]
    return [sys.executable, '-m', 'mino_scout.cli']


def _sync_repo_apps_via_scout(repo, commit, branch, remote, *, project_id='', scout_cmd=''):
    cmd = [
        *_scout_command(scout_cmd),
        'sync-repo-apps',
        '--repo', str(repo),
        '--revision', commit,
        '--branch', branch,
        '--remote', remote,
    ]
    if project_id:
        cmd.extend(['--project-id', project_id])
    try:
        proc = run(repo, cmd, timeout=60)
    except PublishError as exc:
        return {'triggered': True, 'synced': False, 'reason_code': str(exc), 'message': 'mino-scout sync-repo-apps 调用失败或超时'}
    stdout = proc.stdout.decode('utf-8', errors='replace').strip()
    stderr = proc.stderr.decode('utf-8', errors='replace').strip()
    parsed = None
    for blob in (stdout, stderr):
        if blob:
            try:
                parsed = json.loads(blob)
                break
            except json.JSONDecodeError:
                pass
    if proc.returncode == 0 and isinstance(parsed, dict) and parsed.get('ok'):
        return {
            'triggered': True,
            'synced': True,
            'project_id': parsed.get('project_id', ''),
            'revision': parsed.get('revision', commit),
            'branch': parsed.get('branch', branch),
            'apps': parsed.get('apps', {}),
            'synced_by': parsed.get('synced_by', ''),
            'synced_at': parsed.get('synced_at', 0),
        }
    if isinstance(parsed, dict):
        return {
            'triggered': True,
            'synced': False,
            'reason_code': str(parsed.get('reason_code') or 'repo_apps_sync_failed'),
            'message': str(parsed.get('message') or stderr or stdout or 'repo_apps_sync_failed'),
        }
    return {
        'triggered': True,
        'synced': False,
        'reason_code': 'repo_apps_sync_failed',
        'message': stderr or stdout or f'mino-scout sync-repo-apps exited {proc.returncode}',
    }


def publish(repo, paths, expected_head, message, *, remote='origin', recovery_reason='',
            project_id='', sync_repo_apps='auto', scout_cmd=''):
    repo = Path(repo).resolve()
    paths = paths_from(paths)
    if Path(git(repo, 'rev-parse', '--show-toplevel').decode().strip()).resolve() != repo:
        raise PublishError('repository_root_required')
    common_dir = repo / os.fsdecode(git(repo, 'rev-parse', '--git-common-dir').rstrip(b'\n'))
    with repository_lock(common_dir):
        return _publish_locked(repo, paths, expected_head, message, remote, recovery_reason,
                               project_id=project_id, sync_repo_apps=sync_repo_apps, scout_cmd=scout_cmd)


def _publish_locked(repo, paths, expected_head, message, remote, recovery_reason, *,
                    project_id='', sync_repo_apps='auto', scout_cmd=''):
    receipt = {'ok': False, 'published': False, 'formal_ready': False, 'repo': str(repo), 'paths': paths}
    head = git(repo, 'rev-parse', 'HEAD').decode().strip()
    if head != expected_head:
        raise PublishError('head_changed_before_publish')
    branch = git(repo, 'symbolic-ref', '--quiet', '--short', 'HEAD').decode().strip()
    if not branch or git(repo, 'check-ref-format', '--branch', branch, check=False).strip() != branch.encode():
        raise PublishError('named_branch_required')
    if not remote or remote.startswith('-') or remote not in git(repo, 'remote').decode().splitlines():
        raise PublishError('configured_remote_required')
    if recovery_reason and not branch.startswith('codex/recovery-'):
        raise PublishError('recovery_requires_isolated_branch')
    if not message.strip():
        raise PublishError('commit_message_required')
    if git(repo, 'diff', '--cached', '--name-only', '-z'):
        raise PublishError('preexisting_index_changes_preserved')
    original = selected_snapshot(repo, paths)
    with tempfile.TemporaryDirectory(prefix='mino-publish-check-') as directory:
        candidate = Path(directory)
        with tarfile.open(fileobj=io.BytesIO(git(repo, 'archive', '--format=tar', head))) as archive:
            archive.extractall(candidate, filter='data')
        for path, digest in original.items():
            target = candidate / path
            if digest is None:
                target.unlink(missing_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes((repo / path).read_bytes())
                if hashlib.sha256(target.read_bytes()).hexdigest() != digest:
                    raise PublishError('selected_files_changed_during_snapshot')
        check = run(candidate, [*_scout_command(scout_cmd), 'check', '--require-cases', '.'], timeout=300)
    counts = re.search(r'(\d+) error\(s\), (\d+) actionable warning\(s\), (\d+) informational item\(s\)',
                       (check.stdout + check.stderr).decode('utf-8', errors='replace'))
    receipt.update(branch=branch, base_commit=head, remote=remote,
                   static_check={'exit_code': check.returncode, 'passed': check.returncode == 0,
                                 'errors': int(counts[1]) if counts else None,
                                 'actionable_warnings': int(counts[2]) if counts else None,
                                 'informational_items': int(counts[3]) if counts else None},
                   recovery_reason=recovery_reason or None)
    if check.returncode and not recovery_reason:
        return {**receipt, 'reason_code': 'static_check_failed_no_commit_or_push'}
    allowed_missing = {p for p, h in original.items() if h is None}
    with private_index(repo) as (env, promote):
        if (git(repo, 'rev-parse', 'HEAD').decode().strip() != head
                or git(repo, 'symbolic-ref', '--quiet', '--short', 'HEAD').decode().strip() != branch
                or git(repo, 'diff', '--cached', '--name-only', '-z', env=env)):
            raise PublishError('repository_changed_during_check')
        if selected_snapshot(repo, paths, allow_missing=allowed_missing) != original:
            raise PublishError('selected_files_changed_during_check')
        git(repo, 'add', '--', *paths, env=env)
        staged = set(git(repo, 'diff', '--cached', '--name-only', '-z', env=env).decode().strip('\0').split('\0')) - {''}
        if staged - set(paths):
            raise PublishError('unexpected_staged_paths_preserved')
        if selected_snapshot(repo, paths, allow_missing=allowed_missing) != original:
            raise PublishError('selected_files_changed_during_stage')
        if staged:
            prefix = 'WIP recovery (NOT VERIFIED): ' if recovery_reason else ''
            try:
                git(repo, 'commit', '-m', prefix + message, env=env)
            except PublishError:
                # A timed-out post-commit hook may have run after Git moved HEAD.
                if git(repo, 'rev-parse', 'HEAD').decode().strip() != head and not git(
                        repo, 'diff', '--cached', '--name-only', '-z', env=env):
                    promote()
                raise
            promote()
        commit = git(repo, 'rev-parse', 'HEAD').decode().strip()
    receipt.update(commit=commit, committed=bool(staged), static_ready=check.returncode == 0 and not recovery_reason,
                   formal_ready=False, file_hashes=original)
    if staged:
        changed = set(git(repo, 'diff-tree', '--no-commit-id', '--name-only', '-r', '-z', commit).decode().strip('\0').split('\0')) - {''}
        if changed != staged:
            return {**receipt, 'reason_code': 'commit_hook_changed_scope_no_push'}
    for path, digest in original.items():
        content = run(repo, ['git', 'show', f'{commit}:{path}'])
        if digest is None and content.returncode == 0 or digest is not None and (content.returncode or hashlib.sha256(content.stdout).hexdigest() != digest):
            return {**receipt, 'reason_code': 'commit_content_mismatch_no_push'}
    try:
        pushed = run(repo, ['git', 'push', remote, f'{commit}:refs/heads/{branch}'])
        push_state = 'accepted' if pushed.returncode == 0 else 'failed'
    except PublishError:
        push_state = 'unknown'
    receipt['push_state'] = push_state
    try:
        result = run(repo, ['git', 'ls-remote', '--exit-code', remote, f'refs/heads/{branch}'])
        remote_head = result.stdout.split()[0].decode() if result.returncode == 0 and result.stdout.split() else None
    except PublishError:
        remote_head = None
    receipt['remote_commit'] = remote_head
    if remote_head != commit:
        reason = 'push_failed_local_commit_retained' if push_state == 'failed' else 'push_outcome_unknown_remote_unconfirmed' if push_state == 'unknown' else 'remote_commit_not_confirmed'
        return {**receipt, 'reason_code': reason}
    # A commit-SHA refspec cannot set upstream during push.
    if not (branch == git(repo, 'rev-parse', '--abbrev-ref', 'HEAD').decode().strip()
            and commit == git(repo, 'rev-parse', 'HEAD').decode().strip()):
        return {**receipt, 'published': True, 'reason_code': 'workspace_changed_after_publish'}
    git(repo, 'branch', '--set-upstream-to', f'{remote}/{branch}', '--', branch, check=False)
    if git(repo, 'rev-parse', 'HEAD').decode().strip() != commit or selected_snapshot(repo, paths, allow_missing={p for p, h in original.items() if h is None}) != original:
        return {**receipt, 'published': True, 'reason_code': 'workspace_changed_after_publish'}
    should_sync = (
        not recovery_reason
        and (sync_repo_apps == 'always' or (sync_repo_apps == 'auto' and 'config.yaml' in paths))
    )
    if should_sync:
        sync_result = _sync_repo_apps_via_scout(
            repo, commit, branch, remote, project_id=project_id, scout_cmd=scout_cmd,
        )
        receipt['repo_apps_sync'] = sync_result
        if not sync_result.get('synced'):
            return {**receipt, 'ok': False, 'published': True, 'reason_code': 'published_but_repo_apps_sync_failed'}
    else:
        receipt['repo_apps_sync'] = {'triggered': False, 'synced': False}
    return {**receipt, 'ok': True, 'published': True, 'reason_code': 'recovery_published_not_verified' if recovery_reason else 'published'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', required=True)
    parser.add_argument('--paths-json', required=True, help='JSON list of reviewed repository-relative file paths')
    parser.add_argument('--expected-head', required=True)
    parser.add_argument('--message', required=True)
    parser.add_argument('--remote', default='origin')
    parser.add_argument('--recovery-reason', default='')
    parser.add_argument('--project-id', default='', help='Optional Nexus project_id for Scout config.yaml sync')
    parser.add_argument('--sync-repo-apps', choices=['auto', 'always', 'never'], default='auto',
                        help='Automatically invoke mino-scout sync-repo-apps after publishing config.yaml')
    parser.add_argument('--scout-cmd', default='', help='Optional override for mino-scout command')
    parser.add_argument('--receipt', required=True, help='Receipt outside the Git checkout')
    args = parser.parse_args()
    receipt_path = Path(args.receipt).resolve()
    repo = Path(args.repo).resolve()
    if receipt_path == repo or repo in receipt_path.parents:
        parser.error('--receipt must be outside the Git checkout')
    try:
        result = publish(repo, json.loads(Path(args.paths_json).read_text()), args.expected_head,
                         args.message, remote=args.remote, recovery_reason=args.recovery_reason,
                         project_id=args.project_id, sync_repo_apps=args.sync_repo_apps,
                         scout_cmd=args.scout_cmd)
    except (PublishError, ValueError, OSError) as exc:
        result = {'ok': False, 'published': False, 'reason_code': str(exc) if isinstance(exc, PublishError) else 'invalid_input_or_io_error'}
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    receipt_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    os.chmod(receipt_path, 0o600)
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result.get('ok') else 1


if __name__ == '__main__':
    sys.exit(main())
