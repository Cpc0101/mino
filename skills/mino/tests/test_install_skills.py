from __future__ import annotations

import sys
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import install_skills


class InstallSkillsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.source = self.base / "source"
        self.root = self.base / "skills"
        (self.source / "skills" / "mino").mkdir(parents=True)
        (self.source / "skills" / "mino" / "SKILL.md").write_text(
            "English is the maintained entry; [中文参考](SKILL-zh.md) is reference only.\n",
            encoding="utf-8",
        )
        (self.source / "skills" / "mino" / "SKILL-zh.md").write_text("中文\n", encoding="utf-8")
        (self.source / "skills" / "mino" / "reference.md").write_text(
            "[中文参考](reference-zh.md). English body.\n",
            encoding="utf-8",
        )
        (self.source / "skills" / "mino" / "reference-zh.md").write_text("中文\n", encoding="utf-8")
        (self.source / "skills" / "update-skills").mkdir(parents=True)
        (self.source / "skills" / "update-skills" / "SKILL.md").write_text("update\n", encoding="utf-8")
        (self.source / "VERSION").write_text("0.1.19\n", encoding="utf-8")
        (self.source / "CHANGELOG.md").write_text("changes\n", encoding="utf-8")

    def test_installs_real_directories_and_preserves_third_party_skills(self) -> None:
        third_party = self.root / "third-party"
        third_party.mkdir(parents=True)
        (third_party / "SKILL.md").write_text("keep\n", encoding="utf-8")
        old_mino = self.root / "mino"
        old_mino.mkdir()
        (old_mino / "SKILL.md").write_text("old\n", encoding="utf-8")

        result = install_skills.install_from_source(self.source, self.root, "0.1.19")

        self.assertTrue(result["ok"])
        self.assertEqual(result["version"], "0.1.19")
        self.assertEqual((self.root / "VERSION").read_text(encoding="utf-8").strip(), "0.1.19")
        self.assertEqual(
            (self.root / "mino" / "SKILL.md").read_text(encoding="utf-8"),
            "English is the maintained entry.\n",
        )
        self.assertEqual(
            (self.root / "mino" / "reference.md").read_text(encoding="utf-8"),
            "English body.\n",
        )
        self.assertFalse(any(self.root.rglob("*-zh.md")))
        self.assertEqual((third_party / "SKILL.md").read_text(encoding="utf-8"), "keep\n")
        self.assertFalse((self.root / "mino").is_symlink())
        self.assertFalse(any(path.is_symlink() for path in self.root.rglob("*")))

    def test_version_mismatch_does_not_modify_root(self) -> None:
        original = self.root / "mino" / "SKILL.md"
        original.parent.mkdir(parents=True)
        original.write_text("old\n", encoding="utf-8")

        with self.assertRaises(install_skills.InstallError):
            install_skills.install_from_source(self.source, self.root, "0.1.20")

        self.assertEqual(original.read_text(encoding="utf-8"), "old\n")

    def test_source_symlink_is_rejected(self) -> None:
        link = self.source / "skills" / "mino" / "linked.md"
        link.symlink_to(self.source / "VERSION")

        with self.assertRaises(install_skills.InstallError):
            install_skills.install_from_source(self.source, self.root, "0.1.19")

        self.assertFalse(self.root.exists())

    def test_failure_after_first_commit_rolls_back_all_changes(self) -> None:
        existing = self.root / "mino"
        existing.mkdir(parents=True)
        (existing / "SKILL.md").write_text("old\n", encoding="utf-8")
        real_commit = install_skills._commit_path
        calls = 0

        def fail_second(*args, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise OSError("simulated failure")
            return real_commit(*args, **kwargs)

        with mock.patch.object(install_skills, "_commit_path", side_effect=fail_second):
            with self.assertRaises(install_skills.InstallError):
                install_skills.install_from_source(self.source, self.root, "0.1.19")

        self.assertEqual((existing / "SKILL.md").read_text(encoding="utf-8"), "old\n")
        self.assertFalse((self.root / "update-skills").exists())

    def test_concurrent_release_installers_cannot_downgrade_newer_version(self) -> None:
        newer, older = self.base / "newer", self.base / "older"
        import shutil

        shutil.copytree(self.source, newer)
        shutil.copytree(self.source, older)
        (newer / "VERSION").write_text("0.1.20\n", encoding="utf-8")
        (older / "VERSION").write_text("0.1.19\n", encoding="utf-8")
        start = threading.Barrier(3)
        errors: list[Exception] = []

        def install(source: Path) -> None:
            start.wait()
            try:
                install_skills.install_from_source(source, self.root)
            except Exception as exc:
                errors.append(exc)

        workers = [threading.Thread(target=install, args=(source,)) for source in (newer, older)]
        for worker in workers:
            worker.start()
        start.wait()
        for worker in workers:
            worker.join(5)

        self.assertTrue(all(not worker.is_alive() for worker in workers))
        self.assertEqual((self.root / "VERSION").read_text(encoding="utf-8").strip(), "0.1.20")
        self.assertTrue(all(isinstance(error, install_skills.InstallError) for error in errors))

    def test_installer_lock_serializes_other_processes(self) -> None:
        lock_path = install_skills._install_lock_path(self.root)
        code = "\n".join((
            "import sys, time",
            "sys.path.insert(0, sys.argv[1])",
            "from maintenance_lock import file_lock",
            "from pathlib import Path",
            "with file_lock(Path(sys.argv[2])):",
            "    print('locked', flush=True)",
            "    time.sleep(.4)",
        ))
        child = subprocess.Popen(
            [sys.executable, "-c", code, str(SCRIPTS), str(lock_path)],
            stdout=subprocess.PIPE, text=True,
        )
        try:
            self.assertEqual(child.stdout.readline().strip(), "locked")
            started = time.monotonic()
            with install_skills.file_lock(lock_path, timeout=2):
                waited = time.monotonic() - started
            self.assertGreaterEqual(waited, 0.25)
        finally:
            child.stdout.close()
            try:
                child.wait(timeout=3)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait(timeout=3)
                raise
        self.assertEqual(child.returncode, 0)

    def test_failed_commit_restores_backup_via_outer_rollback(self) -> None:
        existing = self.root / "mino"
        existing.mkdir(parents=True)
        original = existing / "SKILL.md"
        original.write_text("preserve me\n", encoding="utf-8")
        real_replace = install_skills.os.replace
        failed = False

        def fail_staged_once(source, target):
            nonlocal failed
            if not failed and Path(source).name == "mino" and ".mino-install-" in str(source):
                failed = True
                raise OSError("simulated staged rename failure")
            return real_replace(source, target)

        with mock.patch.object(install_skills.os, "replace", side_effect=fail_staged_once):
            with self.assertRaises(install_skills.InstallError):
                install_skills.install_from_source(self.source, self.root)

        self.assertEqual(original.read_text(encoding="utf-8"), "preserve me\n")


if __name__ == "__main__":
    unittest.main()
