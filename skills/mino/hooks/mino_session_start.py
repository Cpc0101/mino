#!/usr/bin/env python3
"""Re-arm the model after compaction with the exact local recovery snapshot."""
from __future__ import annotations

import mino_events as events


def main() -> int:
    return events.run("SessionStart", events.session_start)


if __name__ == "__main__":
    raise SystemExit(main())
