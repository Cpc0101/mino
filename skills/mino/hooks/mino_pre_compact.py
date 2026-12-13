#!/usr/bin/env python3
"""Snapshot the exact Mino recovery state before Codex compacts the chat."""
from __future__ import annotations

import mino_events as events


def main() -> int:
    return events.run("PreCompact", events.pre_compact)


if __name__ == "__main__":
    raise SystemExit(main())
