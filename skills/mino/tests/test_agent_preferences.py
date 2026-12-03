from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import agent_preferences as prefs


class AgentPreferencesTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.path = self.root / "mino" / "agent-preferences.json"

    def test_default_read_does_not_create_file_or_directory(self):
        self.assertEqual(prefs.read_preferences(self.path), {"startup_think": False, "source": "default"})
        self.assertFalse(self.path.parent.exists())

    def test_cli_roundtrip_and_preserves_unrelated_preferences(self):
        command = [sys.executable, str(SCRIPTS / "agent_preferences.py"), "--path", str(self.path)]
        for value in ("on", "off"):
            with self.subTest(value=value):
                result = subprocess.run([*command, "set", "startup_think", value], check=True,
                                        capture_output=True, text=True, timeout=5)
                self.assertIn(f"startup_think={value}", json.loads(result.stdout)["startup_policy"])
                get = subprocess.run([*command, "get"], check=True, capture_output=True, text=True, timeout=5)
                self.assertEqual(json.loads(get.stdout)["agent_preferences"],
                                 {"startup_think": value == "on", "source": "user"})
                document = json.loads(self.path.read_text())
                document["future_setting"] = {"value": 3}
                self.path.write_text(json.dumps(document))
        self.assertEqual(json.loads(self.path.read_text())["future_setting"], {"value": 3})
        if os.name != "nt":
            self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)

    def test_invalid_documents_use_default_without_overwriting(self):
        self.path.parent.mkdir()
        for raw in (b"bad json", b"\xff", b'{"schema":2}', b'{"schema":1,"startup_think":"off"}',
                    b'{"schema":1,"startup_think":true}' + b" " * 16_384):
            with self.subTest(raw=raw[:50]):
                self.path.write_bytes(raw)
                self.assertEqual(prefs.read_preferences(self.path),
                                 {"startup_think": False, "source": "invalid"})
                with self.assertRaises(ValueError):
                    prefs.set_startup_think(self.path, True)
                self.assertEqual(self.path.read_bytes(), raw)

    def test_unavailable_file_is_a_nonblocking_default(self):
        self.path.mkdir(parents=True)
        self.assertEqual(prefs.read_preferences(self.path),
                         {"startup_think": False, "source": "unavailable"})

    def test_user_config_directory_honors_platform_environment(self):
        variable = "APPDATA" if os.name == "nt" else "XDG_CONFIG_HOME"
        with mock.patch.dict(os.environ, {variable: str(self.root)}):
            self.assertEqual(prefs.preferences_path(), self.path)


if __name__ == "__main__":
    unittest.main()
