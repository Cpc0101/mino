#!/usr/bin/env python3
"""Measure local, concurrent pre-dispatch hooks. No MCP write or device call."""
from concurrent.futures import ThreadPoolExecutor
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/mino/scripts"))
import install_codex_guard as guard


def check(root, workers):
    hooks = root / "hooks.json"
    script = guard.default_script_path(hooks)
    guard._apply(hooks)
    session = "load-fixture"
    guard.set_session(hooks, session, True, profile="testing", workflow_id="wf")
    start = threading.Barrier(workers, timeout=20)

    def pre(i):
        params = {"session_id": session, "tool_name": "mcp__mino__case_run",
                  "tool_input": {"client_request_id": str(i),
                                 "script_targets": [{"requirement_id": "REQ-1", "case_ids": [f"CASE-{i}"]}]}}
        start.wait()
        t = time.monotonic()
        p = subprocess.run([sys.executable, str(script)], input=json.dumps(params),
                           text=True, capture_output=True, check=True, timeout=10)
        assert not p.stderr and json.loads(p.stdout or "{}").get("hookSpecificOutput", {}).get("permissionDecision") != "deny"
        return time.monotonic() - t

    with ThreadPoolExecutor(workers) as executor:
        latencies = sorted(executor.map(pre, range(workers)))
    key = guard._STATE.session_key(session)
    rows = json.loads((script.parent / "mino-test-runs" / f"{key}.json").read_text())["agent_dispatches"]
    assert {r["request"]["client_request_id"] for r in rows} == {str(i) for i in range(workers)}
    assert len(rows) == workers and all(r["state"] == "unknown" for r in rows)
    p99 = latencies[math.ceil(.99 * len(latencies)) - 1]
    assert p99 < 3, f"hook callback budget exceeded at {workers} workers: {p99:.3f}s"
    return {"concurrent_hooks": workers, "unique_durable_intents": len(rows), "p99_ms": round(1000 * p99, 2)}


if __name__ == "__main__":
    for workers in (8, 16, 32):
        with tempfile.TemporaryDirectory() as root:
            print(json.dumps(check(Path(root), workers)))
