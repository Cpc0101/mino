#!/usr/bin/env python3
"""Continue a finished turn while its original Mino workflow is still open."""
from __future__ import annotations

import mino_events as events


def main() -> int:
    return events.run("Stop", events.stop)


if __name__ == "__main__":
    raise SystemExit(main())
