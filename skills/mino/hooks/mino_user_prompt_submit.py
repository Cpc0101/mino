#!/usr/bin/env python3
"""Detach the previous active test turn before classifying each new user request."""
from __future__ import annotations

import mino_events as events


def main() -> int:
    return events.run("UserPromptSubmit", events.prompt)


if __name__ == "__main__":
    raise SystemExit(main())
