#!/usr/bin/env python3
from __future__ import annotations

import mino_events as events


def main() -> int:
    return events.run("PostCompact", events.post_compact)


if __name__ == "__main__":
    raise SystemExit(main())
