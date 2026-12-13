#!/usr/bin/env python3
"""Mark the pre-compaction Mino capsule as completed; never closes the workflow."""
from __future__ import annotations

import mino_events as events


def main() -> int:
    return events.run("PostCompact", events.post_compact)


if __name__ == "__main__":
    raise SystemExit(main())
