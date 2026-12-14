"""Shared immutable inputs and a disposable checkout for each invocation."""

import hashlib
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import tempfile
import time
from contextlib import contextmanager


try:
    import fcntl
except ImportError as exc:
    raise RuntimeError("mino-runner requires POSIX file locking (fcntl)") from exc


class Cancelled(Exception):
    pass


class DeadlineExceeded(Exception):
    pass


def stop_group(proc):
    # The leader may exit before a worker that ignores TERM.
    # On macOS, killpg on a zombie/exited group or before setsid completes can raise PermissionError (EPERM).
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
            try:
                proc.terminate()
                proc.wait(timeout=0.5)
            except subprocess.TimeoutExpired:
                try:
                    proc.kill()
                except ProcessLookupError:
                    pass
            except ProcessLookupError:
                pass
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
def locked(root, key, control, *, shared=False):
    mode = fcntl.LOCK_SH if shared else fcntl.LOCK_EX
    root.mkdir(parents=True, exist_ok=True)
    with (root / f"{key}.lock").open("a") as lock:
        while True:
            control.remaining()
            try:
                fcntl.flock(lock, mode | fcntl.LOCK_NB)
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


def prune_dep_caches(cache_dir, keep_key, max_entries=None):
    if max_entries is None:
        try:
            max_entries = int(os.getenv("MINO_RUNNER_MAX_DEP_CACHES", "8"))
        except ValueError:
            max_entries = 8
    root = cache_dir / "deps"
    # Serialize scans so concurrent pruners don't each evict the same excess count.
    with (root / ".prune.lock").open("a") as guard:
        try:
            fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        entries = sorted(
            (p.stat().st_mtime_ns, p) for p in root.iterdir()
            if re.fullmatch("[0-9a-f]{64}", p.name) and not p.is_symlink() and p.is_dir()
        )
        excess = len(entries) - max(1, max_entries)
        for modified, entry in entries:
            if excess <= 0:
                break
            if entry.name == keep_key:
                continue
            with (root / f"{entry.name}.lock").open("a") as lock:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    continue
                if entry.stat().st_mtime_ns == modified:
                    shutil.rmtree(entry)
                    excess -= 1


@contextmanager
def link_dependencies(cache, project, digest, control):
    root = cache / "deps"
    target = root / digest
    modules = target / "node_modules"
    while True:
        # Hold a shared lock through execution. Other runs may use the same install.
        with locked(root, digest, control, shared=True):
            if modules.is_dir():
                link = project / "node_modules"
                if link.is_symlink() or not link.is_dir():
                    link.unlink(missing_ok=True)
                else:
                    shutil.rmtree(link)
                link.symlink_to(modules.resolve(), target_is_directory=True)
                os.utime(target, None)
                prune_dep_caches(cache, digest)
                yield modules
                return

        # Recheck after taking the writer lock, then reacquire a reader lock above.
        with locked(root, digest, control):
            if modules.is_dir():
                continue
            with tempfile.TemporaryDirectory(dir=root) as tmp:
                stage = Path(tmp)
                for name in ("package.json", "package-lock.json"):
                    shutil.copyfile(project / name, stage / name)
                control.run(["npm", "ci", "--ignore-scripts", "--no-audit", "--no-fund"],
                            cwd=stage)
                # npm may omit this directory for a dependency-free project.
                (stage / "node_modules").mkdir(exist_ok=True)
                stage.rename(target)
