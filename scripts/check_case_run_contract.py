#!/usr/bin/env python3
"""Verify the installed hook against a freshly admitted in-process Nexus run."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def main():
    repo = Path(__file__).resolve().parents[1]
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--nexus", type=Path, default=repo.parent / "MinoNexus")
    cli.add_argument("--nexus-python", type=Path)
    cli.add_argument("--workbench", type=Path, help="Also verify lost-response recovery in both clients")
    args = cli.parse_args()
    producer = args.nexus.resolve() / "tools/capture_case_run_contract.py"
    python = args.nexus_python or args.nexus / ".venv/bin/python"
    with tempfile.TemporaryDirectory(prefix="mino-hook-contract-") as root:
        output = Path(root) / "call-result.json"
        capture = [str(python.absolute()), str(producer), str(output)]
        tests = ["test_agent_context.AgentContextTests.test_direct_case_run_contract_allows_recovery_and_followup_task_views"]
        env = {**os.environ, "MINO_CASE_RUN_CONTRACT_FIXTURE": str(output)}
        if args.workbench:
            recovery = Path(root) / "recovery.json"
            capture.extend(["--recovery-output", str(recovery)])
            env["MINO_RECOVERY_FIXTURE"] = str(recovery)
            tests.append("test_agent_context.AgentContextTests.test_lost_create_response_recovers_only_from_matching_admission")
        subprocess.run(capture, check=True, timeout=90)
        subprocess.run([sys.executable, "-m", "unittest", *tests], cwd=repo / "skills/mino/tests",
                       env=env, check=True, timeout=60)
        if args.workbench:
            for check in ("check-run-recovery.mjs", "check-run-status.mjs", "check-task-panel.mjs"):
                subprocess.run(["node", f"scripts/{check}", str(recovery)],
                               cwd=args.workbench, check=True, timeout=60)


if __name__ == "__main__":
    main()
