#!/usr/bin/env python3
"""Read and update the current OS user's local Mino Agent preferences."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from maintenance_lock import file_lock
import stat
import tempfile


def preferences_path() -> Path:
    root = os.environ.get("APPDATA" if os.name == "nt" else "XDG_CONFIG_HOME")
    base = Path(root) if root and Path(root).is_absolute() else Path.home() / ".config"
    return base / "mino" / "agent-preferences.json"


def _read_document(path: Path) -> dict:
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0))
    with os.fdopen(fd, "rb") as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
            raise OSError("Agent preferences must be a regular file")
        content = handle.read(16_385)
    if len(content) > 16_384:
        raise ValueError("Agent preferences exceed 16 KiB")
    data = json.loads(content.decode("utf-8"))
    if not isinstance(data, dict) or type(data.get("schema")) is not int or data["schema"] != 1:
        raise ValueError("Unsupported Agent preferences schema")
    if type(data.get("startup_think", False)) is not bool:
        raise ValueError("startup_think must be a JSON boolean")
    return data


def read_preferences(path: Path | None = None) -> dict:
    path = path or preferences_path()
    try:
        data = _read_document(path)
    except FileNotFoundError:
        return {"startup_think": False, "source": "default"}
    except OSError:
        return {"startup_think": False, "source": "unavailable"}
    except (ValueError, RecursionError):
        return {"startup_think": False, "source": "invalid"}
    if "startup_think" not in data:
        return {"startup_think": False, "source": "default"}
    return {"startup_think": data["startup_think"], "source": "user"}


def set_startup_think(path: Path, enabled: bool) -> None:
    with file_lock(path.with_name("." + path.name + ".mino.lock")):
        return set_startup_think_locked(path, enabled)


def set_startup_think_locked(path: Path, enabled: bool) -> None:
    if type(enabled) is not bool:
        raise ValueError("startup_think must be a boolean")
    try:
        data = _read_document(path)
    except FileNotFoundError:
        data = {"schema": 1}
    data["startup_think"] = enabled
    content = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    if len(content.encode("utf-8")) > 16_384:
        raise ValueError("Agent preferences exceed 16 KiB")
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=".agent-preferences-")
    tmp = Path(name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def startup_policy(preferences: dict) -> str:
    think_first = preferences.get("startup_think") is True
    if think_first:
        instruction = (
            "Before the first Scout/authoring action, assess the bound target, first case, "
            "prerequisites and expected evidence; show a brief plan and continue in the same turn."
        )
    else:
        instruction = (
            "Do not do broad upfront planning. After mandatory readiness and binding checks, "
            "take the first authorized action in the original order and reason from its evidence."
        )
    return (
        f"[Mino QA startup preference: startup_think={'on' if think_first else 'off'}] "
        "Apply only to the current explicitly authorized QA task. "
        + instruction
        + " Do not skip gates, change scope or expectations, or replay an unknown write."
    )


def startup_snapshot(preferences: dict) -> dict:
    return {"agent_preferences": preferences, "startup_policy": startup_policy(preferences)}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", type=Path, help="Override the per-user preferences file")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("get", help="Show the effective preferences without writing")
    setter = commands.add_parser("set", help="Update a local preference")
    setter.add_argument("key", choices=["startup_think"])
    setter.add_argument("value", choices=["on", "off"])
    args = parser.parse_args(argv)
    path = args.path.expanduser() if args.path else preferences_path()
    try:
        if args.command == "set":
            set_startup_think(path, args.value == "on")
            preferences = {"startup_think": args.value == "on", "source": "user"}
        else:
            preferences = read_preferences(path)
    except (OSError, ValueError, RecursionError) as exc:
        parser.exit(1, f"Cannot update preferences at {path}: {exc}\n")
    print(json.dumps({"path": str(path), **startup_snapshot(preferences)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
