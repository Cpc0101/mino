from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HOOKS = Path(__file__).resolve().parents[1] / "hooks"
sys.path.insert(0, str(HOOKS))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import mino_pre_tool_use as pre
import mino_storage as storage
from mino_limits import update_limits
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

    def test_reentrant_batch_preserves_unresolved_dispatch_and_isolates_roots(self):
        path = self.state.ledger_file("same", self.root)
        other = self.state.ledger_file("same", self.root / "other")
        intent = {"agent_dispatches": [{"state": "unknown", "request": {"client_request_id": "r"}}]}
        with patch.object(storage, "atomic_write", wraps=storage.atomic_write) as writes:
            with storage.batch_ledger("same", self.root):
                storage.write_ledger(path, intent)
                with storage.batch_ledger("same", self.root):
                    view = storage.read_ledger(path)
                    view["agent_dispatches"].clear()
                    self.assertEqual(storage.read_ledger(path), intent)
                    storage.write_ledger(path, {**intent, "tool_calls": 1})
                self.assertFalse(path.exists())
                with storage.batch_ledger("same", self.root / "other"):
                    self.assertEqual(storage.read_ledger(other), {})
                    storage.write_ledger(other, {"tool_calls": 5})
                self.assertFalse(path.exists())
                self.assertEqual(storage.read_json(other), {"tool_calls": 5})
            self.assertEqual(writes.call_count, 2)
        self.assertEqual(storage.read_json(path), {**intent, "tool_calls": 1})

    def test_observer_exception_flushes_pending_state_and_clears_batch(self):
        path = self.state.ledger_file("original", self.root)
        with self.assertRaisesRegex(RuntimeError, "observer"):
            with storage.batch_ledger("original", self.root):
                storage.write_ledger(path, {"unknown_writes": ["keep"]})
                raise RuntimeError("observer")
        self.assertEqual(storage.read_json(path)["unknown_writes"], ["keep"])
        storage.write_ledger(path, {"terminal": True})
        self.assertEqual(storage.read_json(path), {"terminal": True})

    def test_limits_distinguish_provider_and_shared_transport_deadlines(self):
        ledger = {}
        tool = "mcp__mino__task_snapshot"
        transport = update_limits(ledger, tool, {"status": 429, "pool": "mcp-control",
                                                 "retry_after_ms": 4000}, now=10)
        self.assertTrue(transport.shared)
        self.assertEqual(transport.rate["retry_at"], 14)
        provider = update_limits(ledger, "mcp__mino__cli_query",
                                 {"reason_code": "figma_rate_limited"}, now=11)
        self.assertFalse(provider.shared)
        self.assertFalse(provider.rate["automatic_replay_allowed"])
        resumed = update_limits(ledger, tool, {"ok": True}, now=15)
        self.assertTrue(resumed.changed)
        self.assertIsNone(resumed.rate)
        self.assertEqual(ledger["rate_limit"], provider.rate)
        self.assertNotIn("control", ledger["rate_limits"])

    def test_runtime_only_imports_already_installed_hook_modules(self):
        installed = set()
        for filename in guard.RUNTIME_FILES:
            tree = ast.parse((HOOKS / filename).read_text(encoding="utf-8"))
            imports = {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.module}
            imports.update(alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names)
            local = {name.split(".")[0] for name in imports if name.startswith("mino_")}
            self.assertFalse(local - installed, f"{filename} imports unavailable modules: {local - installed}")
            installed.add(Path(filename).stem)

    def test_runtime_dependencies_all_invalidate_discovery_cache(self):
        config = self.root / "hooks.json"
        guard._apply(config)
        base = guard.default_script_path(config).parent
        for filename in guard.RUNTIME_FILES:
            before = self.state.installation_fingerprint(base)
            with (base / filename).open("a") as module:
                module.write("# changed runtime\n")
            self.assertNotEqual(before, self.state.installation_fingerprint(base), filename)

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
