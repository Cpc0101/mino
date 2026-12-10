"""Small cross-process lock for local Mino maintenance transactions."""
from __future__ import annotations

from contextlib import contextmanager
import errno
import os
from pathlib import Path
import stat
import threading
import time
from typing import Iterator


_LOCKS_GUARD = threading.Lock()
_THREAD_LOCKS: dict[str, threading.Lock] = {}


def _thread_lock(path: Path) -> threading.Lock:
    key = os.path.normcase(str(path.absolute()))
    with _LOCKS_GUARD:
        return _THREAD_LOCKS.setdefault(key, threading.Lock())


@contextmanager
def file_lock(path: Path, timeout: float = 30.0) -> Iterator[None]:
    """Serialize threads and processes; reject symlink/non-regular lock paths."""
    path = Path(path).absolute()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    thread_lock = _thread_lock(path)
    deadline = time.monotonic() + max(0.0, timeout)
    if not thread_lock.acquire(timeout=max(0.0, timeout)):
        raise TimeoutError(f"Timed out waiting for maintenance lock: {path}")
    fd = -1
    try:
        if path.is_symlink():
            raise OSError(f"Refusing symlink maintenance lock: {path}")
        flags = os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(path, flags, 0o600)
        if not stat.S_ISREG(os.fstat(fd).st_mode) or path.is_symlink():
            raise OSError(f"Maintenance lock is not a regular file: {path}")
        while True:
            try:
                if os.name == "nt":
                    import msvcrt

                    if os.fstat(fd).st_size == 0:
                        os.write(fd, b"0")
                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError as exc:
                if exc.errno not in {errno.EACCES, errno.EAGAIN, errno.EDEADLK}:
                    raise
                if time.monotonic() >= deadline:
                    raise TimeoutError(f"Timed out waiting for maintenance lock: {path}")
                time.sleep(min(0.05, max(0.001, deadline - time.monotonic())))
        yield
    finally:
        if fd >= 0:
            try:
                if os.name == "nt":
                    import msvcrt

                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(fd, fcntl.LOCK_UN)
            except OSError:
                pass
            os.close(fd)
        thread_lock.release()
