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
    args = cli.parse_args()
    producer = args.nexus.resolve() / "tools/capture_case_run_contract.py"
    python = args.nexus_python or args.nexus / ".venv/bin/python"
    with tempfile.TemporaryDirectory(prefix="mino-hook-contract-") as root:
        output = Path(root) / "call-result.json"
        subprocess.run([str(python.absolute()),
                        str(producer), str(output)], check=True, timeout=90)
        subprocess.run([sys.executable, "-m", "unittest",
                        "test_agent_context.AgentContextTests.test_direct_case_run_contract_allows_recovery_and_followup_task_views"],
                       cwd=repo / "skills/mino/tests", env={**os.environ, "MINO_CASE_RUN_CONTRACT_FIXTURE": str(output)},
                       check=True, timeout=60)


if __name__ == "__main__":
    main()
