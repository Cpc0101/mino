"""Shared immutable inputs and a disposable checkout for each invocation."""

import fcntl
import hashlib
import os
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile
import time
from contextlib import contextmanager


class Cancelled(Exception):
    pass


class DeadlineExceeded(Exception):
    pass


def stop_group(proc):
    # The leader may exit before a worker that ignores TERM.
    # On macOS, killpg on a zombie/exited group can raise PermissionError (EPERM).
    try:
        os.killpg(proc.pid, signal.SIGTERM)
        end = time.monotonic() + 0.5
        while time.monotonic() < end:
            proc.poll()
            os.killpg(proc.pid, 0)
            time.sleep(0.025)
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    except PermissionError:
        if proc.poll() is None:
            raise
    finally:
        proc.wait()


class RunControl:
    def __init__(self, timeout):
        self.end = time.monotonic() + timeout
        self.cancelled = False

    def cancel(self, *_):
        self.cancelled = True

    def expired(self):
        return time.monotonic() >= self.end

    def remaining(self):
        if self.cancelled:
            raise Cancelled("Run cancelled by signal")
        left = self.end - time.monotonic()
        if left <= 0:
            raise DeadlineExceeded("Run timed out")
        return left

    def run(self, args, *, cwd=None, env=None, check=True):
        self.remaining()
        with tempfile.TemporaryFile() as log:
            proc = subprocess.Popen(args, cwd=cwd, env=env, start_new_session=True,
                                    stdout=log, stderr=subprocess.STDOUT)
            try:
                while proc.poll() is None:
                    time.sleep(min(0.05, self.remaining()))
                self.remaining()
            except BaseException:
                stop_group(proc)
                raise
            if check and proc.returncode:
                log.seek(max(0, log.tell() - 2048))
                detail = log.read().decode(errors="replace").strip()
                raise RuntimeError(f"{args[0]} exited {proc.returncode}: {detail}")
            return proc.returncode


@contextmanager
def locked(root, key, control):
    root.mkdir(parents=True, exist_ok=True)
    with (root / f"{key}.lock").open("a") as lock:
        while True:
            control.remaining()
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                time.sleep(0.05)
        yield


@contextmanager
def checkout(cache, repo, sha, control):
    root = cache / "repos"
    key = hashlib.sha256(repo.encode()).hexdigest()
    mirror = root / f"{key}.git"
    with tempfile.TemporaryDirectory(prefix="mino-work-") as tmp:
        workspace = Path(tmp)
        with locked(root, key, control):
            if not mirror.exists():
                with tempfile.TemporaryDirectory(dir=root) as stage:
                    target = Path(stage) / "mirror"
                    control.run(["git", "clone", "--mirror", "--no-local", "--", repo, target])
                    target.rename(mirror)
            git = ["git", "-C", mirror]
            if control.run(git + ["cat-file", "-e", sha + "^{commit}"], check=False):
                control.run(git + ["fetch", "origin", sha])
            control.run(["git", "clone", "--no-checkout", "--shared", mirror, workspace])
            control.run(["git", "-C", workspace, "checkout", "--detach", sha])
        yield workspace


def lock_digest(project):
    lock = project / "package-lock.json"
    if not lock.is_file():
        raise ValueError(f"Missing package-lock.json in {project}")
    with lock.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def link_dependencies(cache, project, digest, control):
    root = cache / "deps"
    target = root / digest
    modules = target / "node_modules"
    with locked(root, digest, control):
        if not modules.is_dir():
            with tempfile.TemporaryDirectory(dir=root) as tmp:
                stage = Path(tmp)
                for name in ("package.json", "package-lock.json"):
                    shutil.copyfile(project / name, stage / name)
                control.run(["npm", "ci", "--ignore-scripts", "--no-audit", "--no-fund"],
                            cwd=stage)
                # npm may omit this directory for a dependency-free project.
                (stage / "node_modules").mkdir(exist_ok=True)
                stage.rename(target)
    (project / "node_modules").symlink_to(modules.resolve(), target_is_directory=True)
    return modules
