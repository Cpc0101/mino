from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import publish_repo
from publish_repo import PublishError, publish


class PublishTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.repo = self.base / 'repo'
        self.remote = self.base / 'remote.git'
        self.repo.mkdir()
        self.command(self.base, 'git', 'init', '--bare', str(self.remote))
        self.command(self.repo, 'git', 'init', '-b', 'main')
        self.command(self.repo, 'git', 'config', 'user.name', 'Fixture')
        self.command(self.repo, 'git', 'config', 'user.email', 'fixture@example.invalid')
        self.command(self.repo, 'git', 'remote', 'add', 'origin', str(self.remote))
        (self.repo / 'case.py').write_text('value = 1\n')
        (self.repo / 'other.py').write_text('value = 1\n')
        self.command(self.repo, 'git', 'add', '.')
        self.command(self.repo, 'git', 'commit', '-m', 'initial')
        self.head = self.command(self.repo, 'git', 'rev-parse', 'HEAD').strip()
        self.bin = self.base / 'bin'
        self.bin.mkdir()
        self.checker(0)
        self.env = patch.dict(os.environ, {'PATH': str(self.bin) + os.pathsep + os.environ['PATH']})
        self.env.start()
        self.addCleanup(self.env.stop)
        (self.repo / 'case.py').write_text('value = 2\n')

    def command(self, cwd, *args):
        return subprocess.check_output(args, cwd=cwd, stderr=subprocess.DEVNULL, text=True)

    def checker(self, code, extra=''):
        file = self.bin / 'mino-scout'
        file.write_text('#!/bin/sh\n' + extra + '\nexit ' + str(code) + '\n')
        file.chmod(0o755)

    def do_publish(self, **kwargs):
        return publish(self.repo, ['case.py'], self.head, 'change case', **kwargs)

    def test_commit_push_exact_remote_and_preserve_unrelated_dirty_file(self):
        (self.repo / 'other.py').write_text('value = 99\n')
        result = self.do_publish()
        self.assertTrue(result['published'])
        self.assertTrue(result['static_ready'])
        self.assertFalse(result['formal_ready'])
        self.assertEqual(result['commit'], result['remote_commit'])
        self.assertEqual(self.command(self.repo, 'git', 'status', '--porcelain').strip(), 'M other.py')
        self.assertEqual(self.command(self.repo, 'git', 'show', 'HEAD:other.py'), 'value = 1\n')

    def test_failing_check_keeps_head_and_index(self):
        self.checker(1)
        result = self.do_publish()
        self.assertFalse(result['published'])
        self.assertEqual(self.command(self.repo, 'git', 'rev-parse', 'HEAD').strip(), self.head)
        self.assertFalse(self.command(self.repo, 'git', 'diff', '--cached', '--name-only'))

    def test_recovery_is_not_formal_ready_even_if_check_passes(self):
        self.command(self.repo, 'git', 'switch', '-c', 'codex/recovery-fixture')
        result = self.do_publish(recovery_reason='preserve unfinished code')
        self.assertTrue(result['published'])
        self.assertFalse(result['formal_ready'])
        self.assertIn('NOT VERIFIED', self.command(self.repo, 'git', 'log', '-1', '--format=%s'))

    def test_recovery_publishes_failed_check_only_on_isolated_branch(self):
        self.checker(1)
        with self.assertRaisesRegex(PublishError, 'isolated_branch'):
            self.do_publish(recovery_reason='preserve')
        self.command(self.repo, 'git', 'switch', '-c', 'codex/recovery-fixture')
        self.assertTrue(self.do_publish(recovery_reason='preserve')['published'])

    def test_preexisting_staged_files_are_not_committed(self):
        self.command(self.repo, 'git', 'add', 'case.py')
        with self.assertRaisesRegex(PublishError, 'preexisting_index'):
            self.do_publish()
        self.assertEqual(self.command(self.repo, 'git', 'diff', '--cached', '--name-only').strip(), 'case.py')

    def test_repository_lock_rejects_parallel_publish_without_touching_index(self):
        with publish_repo.repository_lock(self.repo / '.git'):
            with self.assertRaisesRegex(PublishError, 'repository_publish_already_in_progress'):
                self.do_publish()
        self.assertEqual(self.command(self.repo, 'git', 'rev-parse', 'HEAD').strip(), self.head)
        self.assertEqual(self.command(self.repo, 'git', 'diff', '--cached', '--name-only'), '')

    def test_failed_commit_hook_keeps_real_index_clean_and_releases_lock(self):
        hook = self.repo / '.git' / 'hooks' / 'pre-commit'
        hook.write_text('#!/bin/sh\nexit 1\n')
        hook.chmod(0o755)
        with self.assertRaisesRegex(PublishError, 'git_commit_failed'):
            self.do_publish()
        self.assertEqual(self.command(self.repo, 'git', 'rev-parse', 'HEAD').strip(), self.head)
        self.assertEqual(self.command(self.repo, 'git', 'diff', '--cached', '--name-only'), '')
        hook.unlink()
        self.assertTrue(self.do_publish()['published'])

    def test_head_change_and_unsafe_paths(self):
        with self.assertRaisesRegex(PublishError, 'head_changed'):
            publish(self.repo, ['case.py'], 'wrong', 'message')
        for path in ('../case.py', '/case.py', '.git/config', 'flows/../case.py', '.env', 'secret.pem'):
            with self.subTest(path=path), self.assertRaises(PublishError):
                publish(self.repo, [path], self.head, 'message')

    def test_secrets_and_symlinks_are_not_published(self):
        (self.repo / 'case.py').write_text('password = "' + 'a' * 20 + '"\n')
        with self.assertRaisesRegex(PublishError, 'credential_literal'):
            self.do_publish()
        (self.repo / 'case.py').unlink()
        (self.repo / 'case.py').symlink_to(self.repo / 'other.py')
        with self.assertRaisesRegex(PublishError, 'symlink'):
            self.do_publish()

    def test_check_that_changes_selected_source_is_rejected(self):
        self.checker(0, f"printf 'changed\\n' >> '{self.repo / 'case.py'}'")
        with self.assertRaisesRegex(PublishError, 'changed_during_check'):
            self.do_publish()
        self.assertEqual(self.command(self.repo, 'git', 'rev-parse', 'HEAD').strip(), self.head)

    def test_push_failure_retains_commit_and_reports_not_published(self):
        hook = self.remote / 'hooks' / 'pre-receive'
        hook.write_text('#!/bin/sh\nexit 1\n')
        hook.chmod(0o755)
        result = self.do_publish()
        self.assertFalse(result['published'])
        self.assertEqual(result['reason_code'], 'push_failed_local_commit_retained')
        self.assertNotEqual(result['commit'], self.head)

    def test_lost_push_ack_is_resolved_by_remote_sha_without_replay(self):
        original_run = publish_repo.run
        def lost_ack(repo, args, **kwargs):
            result = original_run(repo, args, **kwargs)
            if args[:2] == ['git', 'push']:
                raise PublishError('simulated_lost_ack')
            return result
        with patch.object(publish_repo, 'run', side_effect=lost_ack):
            result = self.do_publish()
        self.assertTrue(result['published'])
        self.assertEqual(result['push_state'], 'unknown')
        self.assertEqual(result['remote_commit'], result['commit'])

    def test_deletion_is_preserved_in_remote_commit(self):
        (self.repo / 'case.py').unlink()
        result = self.do_publish()
        self.assertTrue(result['published'])
        self.assertNotIn('case.py', self.command(self.repo, 'git', 'ls-tree', '--name-only', 'HEAD').splitlines())

    def test_static_check_uses_published_tree_not_other_dirty_edits(self):
        (self.repo / 'other.py').write_text('value = 99\n')
        self.checker(0, '[ "$(cat other.py)" = "value = 1" ] || exit 1')
        self.assertTrue(self.do_publish()['published'])

    def test_commit_hook_cannot_sneak_extra_files_into_remote(self):
        hook = self.repo / '.git' / 'hooks' / 'pre-commit'
        hook.write_text("#!/bin/sh\nprintf 'extra\\n' > sneaked.py\ngit add sneaked.py\n")
        hook.chmod(0o755)
        result = self.do_publish()
        self.assertFalse(result['published'])
        self.assertEqual(result['reason_code'], 'commit_hook_changed_scope_no_push')

    def test_retry_without_new_changes_pushes_same_commit(self):
        first = self.do_publish()
        self.head = first['commit']
        second = self.do_publish()
        self.assertTrue(second['published'])
        self.assertFalse(second['committed'])
        self.assertEqual(second['commit'], first['commit'])


if __name__ == '__main__':
    unittest.main()
