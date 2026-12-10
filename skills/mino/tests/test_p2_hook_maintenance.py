from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

HOOKS = Path(__file__).resolve().parents[1] / "hooks"
sys.path.insert(0, str(HOOKS))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import mino_pre_tool_use as pre
import install_codex_guard as guard


class HookMaintenanceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.state = guard._STATE

    def write_old(self, path: Path, payload: dict, now: float):
        import os
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload), encoding="utf-8")
        old = now - 100 * 86400
        os.utime(path, (old, old))

    def test_pruner_removes_only_expired_cache_and_fully_delivered_state(self):
        now = 1_800_000_000.0
        terminal_key = hashlib.sha256(b"terminal").hexdigest()
        pending_key = hashlib.sha256(b"pending").hexdigest()
        active_key = hashlib.sha256(b"active").hexdigest()
        runs = self.root / "mino-test-runs"
        terminal = {"session_id": "terminal", "terminal": True, "required": False,
                    "report_pending": False, "agent_dispatches": [{"state": "terminal"}]}
        pending = {"session_id": "pending", "terminal": False, "required": True,
                   "unknown_writes": [{"request_id": "keep-me"}], "agent_dispatches": [{"state": "unknown"}]}
        active = {"session_id": "active", "terminal": True, "required": False,
                  "agent_dispatches": [{"state": "terminal"}]}
        self.write_old(runs / f"{terminal_key}.json", terminal, now)
        self.write_old(runs / f"{terminal_key}.checks.json", {"session_id": "terminal", "completed": {}}, now)
        self.write_old(runs / f"{terminal_key}.lock", {}, now)
        self.write_old(runs / f"{pending_key}.json", pending, now)
        self.write_old(runs / f"{active_key}.json", active, now)
        sessions = self.root / "mino-test-sessions"
        self.write_old(sessions / f"{terminal_key}.json", {"session_id": "terminal", "expires_at": now - 1}, now)
        self.write_old(sessions / f"{pending_key}.json", {"session_id": "pending", "expires_at": now - 1}, now)
        self.write_old(sessions / f"{active_key}.json", {"session_id": "active", "expires_at": now + 3600}, now)
        timing_key = hashlib.sha256(b"timer").hexdigest()
        timing = self.root / "mino-turn-timing" / f"{timing_key}.json"
        self.write_old(timing, {"session_id": "timer"}, now)

        removed = self.state.prune_hook_state(self.root, now=now, force=True)

        self.assertEqual(removed, 4)
        self.assertFalse((runs / f"{terminal_key}.json").exists())
        self.assertFalse((runs / f"{terminal_key}.checks.json").exists())
        self.assertFalse((sessions / f"{terminal_key}.json").exists())
        self.assertFalse(timing.exists())
        self.assertTrue((runs / f"{terminal_key}.lock").exists())
        self.assertTrue((runs / f"{pending_key}.json").exists())
        self.assertTrue((sessions / f"{pending_key}.json").exists())
        self.assertTrue((runs / f"{active_key}.json").exists())
        self.assertTrue((sessions / f"{active_key}.json").exists())
        self.assertEqual(self.state.prune_hook_state(self.root, now=now + 1), 0)

    def test_private_test_hosts_are_not_mistaken_for_local_nexus(self):
        def blocked(command):
            return pre.local_nexus_discovery({"tool_name": "exec_command", "tool_input": {"cmd": command}})

        self.assertFalse(blocked("curl http://10.42.0.12:8080/health"))
        self.assertFalse(blocked("python -c 'requests.get(\"http://192.168.2.5:3000\")'"))
        self.assertFalse(blocked("curl http://172.20.4.7:8080/app"))
        self.assertTrue(blocked("curl http://127.0.0.1:8080/health"))
        self.assertTrue(blocked("curl http://192.168.2.5:50104/health"))
        self.assertTrue(blocked("python -c 'requests.post(\"https://nexus.minocc.top/mcp\")'"))
        self.assertTrue(blocked("cat ~/.local/share/mino/nexus/config.json"))


if __name__ == "__main__":
    unittest.main()
