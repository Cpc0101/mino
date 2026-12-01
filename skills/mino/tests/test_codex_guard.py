from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import install_codex_guard as guard


class CodexGuardTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.hooks = Path(self.temp.name) / "codex" / "hooks.json"

    def hook(self, name: str) -> Path:
        return Path(self.temp.name) / "codex" / "hooks" / name

    def run_hook(self, name: str, payload: dict) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(self.hook(name))],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            check=False,
        )

    def continuation(self, **overrides) -> dict:
        envelope = {
            "required": True,
            "workflow_id": "wf-1",
            "original_goal": "REQ-1 / SP-01",
            "plan_hash": "planhash",
            "current_phase": "verification",
            "next_action": "run_full_manifest: P1",
            "next_units": ["C1", "C2"],
            "state_token": "token-1",
            "terminal": False,
            "paused": False,
            "blocked": False,
            "reason": "",
            "delivery_status": "in_progress",
            "server_can_autostart": False,
        }
        envelope.update(overrides)
        return envelope

    def mcp_response(self, envelope: dict) -> dict:
        # Mirrors Mino MCP's nested content[].text JSON shape.
        return {"content": [{"type": "text", "text": json.dumps({"summary": {"continuation": envelope}})}]}

    def post(self, envelope: dict, session: str = "fixture-qa") -> subprocess.CompletedProcess:
        return self.run_hook("mino_post_tool_use.py", {
            "session_id": session,
            "tool_name": "mcp__mino__agent_workflow_get",
            "tool_response": self.mcp_response(envelope),
        })

    def ledger(self, session: str = "fixture-qa") -> dict:
        key = hashlib.sha256(session.encode()).hexdigest()
        path = Path(self.temp.name) / "codex" / "hooks" / "mino-test-runs" / f"{key}.json"
        return json.loads(path.read_text(encoding="utf-8"))

    def test_execute_only_profile_survives_continuation_and_blocked_checkpoint(self) -> None:
        guard._apply(self.hooks)
        guard.set_session(self.hooks, "fixture-qa", True, profile="execute-only")
        self.post(self.continuation())
        original = {"session_id": "fixture-qa", "tool_name": "mcp__mino__agent_workflow_init"}
        self.assertIn("deny", self.run_hook("mino_pre_tool_use.py", original).stdout)
        response = {"workflow_id": "wf-1", "case_order": "source_desc",
                    "next_action": {"action": "blocked", "case_id": "C99", "reason_code": "script_binding_missing"}}
        payload = {"session_id": "fixture-qa", "tool_name": "mcp__mino__agent_workflow_get",
                   "tool_input": {"workflow_id": "wf-1", "section": "execution", "case_order": "source_desc"},
                   "tool_response": response}
        self.assertEqual(self.run_hook("mino_post_tool_use.py", payload).returncode, 0)
        payload["tool_input"]["section"] = "work_package"
        payload["tool_response"]["next_action"]["case_id"] = "C98"
        self.assertEqual(self.run_hook("mino_post_tool_use.py", payload).returncode, 0)
        self.post(self.continuation(state_token="another"))
        self.assertEqual(self.ledger()["next_units"], ["C98"])
        self.assertTrue(self.ledger()["blocked"])
        self.assertIn("deny", self.run_hook("mino_pre_tool_use.py", original).stdout)
        prompt = self.run_hook("mino_user_prompt_submit.py", {"session_id": "fixture-qa"})
        self.assertIn("source_desc", prompt.stdout)
        self.assertNotIn("block", self.run_hook("mino_stop_continue.py", {"session_id": "fixture-qa"}).stdout)

    def test_execute_only_bounds_discovery_but_not_execution_checkpoints(self) -> None:
        guard._apply(self.hooks)
        guard.set_session(self.hooks, "fixture-qa", True, profile="execute-only")
        base = {"session_id": "fixture-qa", "tool_name": "mcp__mino__cli_query"}
        for cmd in (["help"], ["schema", "sheets.cells-get"], ["sheets", "--help"]):
            self.assertEqual(self.run_hook("mino_pre_tool_use.py", {
                **base, "tool_input": {"plugin": "feishu", "command": cmd}}).stdout, "")
        self.assertIn("discovery budget exhausted", self.run_hook("mino_pre_tool_use.py", {
            **base, "tool_input": {"plugin": "feishu", "command": ["sheets"], "options": {"help": True}}}).stdout)
        actual = {"plugin": "feishu", "command": ["sheets", "+cells-get"], "options": {"range": "A42:A42"}}
        self.assertEqual(self.run_hook("mino_pre_tool_use.py", {**base, "tool_input": actual}).stdout, "")

    def test_check_does_not_create_files(self) -> None:
        result = guard.inspect_guard(self.hooks)

        self.assertEqual(result["state"], "missing")
        self.assertFalse(self.hooks.exists())
        self.assertFalse(guard.default_script_path(self.hooks).exists())

    def test_apply_preserves_existing_hooks_and_is_idempotent(self) -> None:
        self.hooks.parent.mkdir(parents=True)
        original = {
            "description": "existing",
            "hooks": {
                "PreToolUse": [{"matcher": "^Bash$", "hooks": [{"type": "command", "command": "echo ok"}]}],
                "Stop": [{"hooks": [{"type": "command", "command": "echo stop"}]}],
            },
        }
        self.hooks.write_text(json.dumps(original), encoding="utf-8")

        first = guard._apply(self.hooks)
        second = guard._apply(self.hooks)
        payload = json.loads(self.hooks.read_text(encoding="utf-8"))

        self.assertTrue(first["changed"])
        self.assertFalse(second["changed"])
        self.assertTrue(first["trust_required"])
        self.assertEqual(first["activation"], "new_session_and_trust")
        self.assertIn("/hooks", first["next_step"])
        self.assertEqual(payload["description"], "existing")
        self.assertEqual(payload["hooks"]["PreToolUse"][0], original["hooks"]["PreToolUse"][0])
        self.assertIn("Stop", payload["hooks"])
        inspected = guard.inspect_guard(self.hooks)
        self.assertEqual(inspected["state"], "current")
        self.assertTrue(inspected["trust_required"])
        self.assertIn("/hooks", inspected["reason"])

    def test_guard_script_denies_ui_tools(self) -> None:
        guard._apply(self.hooks)
        script = guard.default_script_path(self.hooks)
        guard.set_session(self.hooks, "fixture-qa", True)

        for tool_name in (
            "mcp__cua_repl__js",
            "mcp__codex_app__capture_screen_context",
        ):
            result = subprocess.run(
                [sys.executable, str(script)],
                input=json.dumps({"session_id": "fixture-qa", "tool_name": tool_name}),
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0)
            decision = json.loads(result.stdout)
            self.assertEqual(decision["hookSpecificOutput"]["permissionDecision"], "deny")
            self.assertIn("Mino Scout", decision["hookSpecificOutput"]["permissionDecisionReason"])

    def test_guard_script_denies_browser_automation_inside_node_repl(self) -> None:
        guard._apply(self.hooks)
        script = guard.default_script_path(self.hooks)
        guard.set_session(self.hooks, "fixture-qa", True)

        result = subprocess.run(
            [sys.executable, str(script)],
            input=json.dumps({
                "session_id": "fixture-qa",
                "tool_name": "mcp__node_repl__js",
                "tool_input": {"code": "const { chromium } = await import('playwright');"},
            }),
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertEqual(result.returncode, 0)
        decision = json.loads(result.stdout)
        self.assertEqual(decision["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("Mino Scout", decision["hookSpecificOutput"]["permissionDecisionReason"])

    def test_guard_script_allows_ordinary_node_repl(self) -> None:
        guard._apply(self.hooks)
        guard.set_session(self.hooks, "fixture-qa", True)
        result = subprocess.run(
            [sys.executable, str(guard.default_script_path(self.hooks))],
            input=json.dumps({
                "session_id": "fixture-qa",
                "tool_name": "mcp__node_repl__js",
                "tool_input": {"code": "const total = [1, 2, 3].reduce((a, b) => a + b, 0);"},
            }),
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")

    def test_guard_script_allows_unmatched_tool(self) -> None:
        guard._apply(self.hooks)
        result = subprocess.run(
            [sys.executable, str(guard.default_script_path(self.hooks))],
            input=json.dumps({"tool_name": "mcp__mino__agent_guide"}),
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")

    def test_remove_preserves_other_hooks(self) -> None:
        self.hooks.parent.mkdir(parents=True)
        self.hooks.write_text(json.dumps({"hooks": {"PreToolUse": []}}), encoding="utf-8")
        guard._apply(self.hooks)

        result = guard._remove(self.hooks)
        payload = json.loads(self.hooks.read_text(encoding="utf-8"))

        self.assertTrue(result["changed"])
        self.assertEqual(payload["hooks"]["PreToolUse"], [])
        self.assertFalse(guard.default_script_path(self.hooks).exists())

    def test_apply_installs_four_events_and_five_scripts(self) -> None:
        guard._apply(self.hooks)
        payload = json.loads(self.hooks.read_text(encoding="utf-8"))

        self.assertEqual(set(payload["hooks"]), {"PreToolUse", "PostToolUse", "UserPromptSubmit", "Stop"})
        names = {path.name for path in guard.default_script_paths(self.hooks).values()}
        self.assertEqual(names, {
            "mino_pre_tool_use.py", "mino_post_tool_use.py", "mino_user_prompt_submit.py",
            "mino_stop_continue.py", "mino_continuation.py",
        })
        for name in names:
            self.assertTrue(self.hook(name).exists(), name)

    def test_remove_preserves_unrelated_hooks_for_every_event(self) -> None:
        self.hooks.parent.mkdir(parents=True)
        original = {
            "hooks": {
                event: [{"matcher": "^Bash$", "hooks": [{"type": "command", "command": f"echo {event}"}]}]
                for event in ("PreToolUse", "PostToolUse", "UserPromptSubmit", "Stop")
            }
        }
        self.hooks.write_text(json.dumps(original), encoding="utf-8")
        guard._apply(self.hooks)
        guard._remove(self.hooks)
        payload = json.loads(self.hooks.read_text(encoding="utf-8"))

        for event in ("PreToolUse", "PostToolUse", "UserPromptSubmit", "Stop"):
            self.assertEqual(payload["hooks"][event], original["hooks"][event], event)

    def test_post_tool_use_records_nested_continuation(self) -> None:
        guard._apply(self.hooks)

        result = self.post(self.continuation())

        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        ledger = self.ledger()
        self.assertEqual(ledger["workflow_id"], "wf-1")
        self.assertTrue(ledger["required"])
        self.assertEqual(ledger["next_action"], "run_full_manifest: P1")

    def test_post_tool_use_ignores_non_mino_tools(self) -> None:
        guard._apply(self.hooks)

        result = self.run_hook("mino_post_tool_use.py", {
            "session_id": "fixture-qa", "tool_name": "mcp__codex_app__list_projects",
            "tool_response": self.mcp_response(self.continuation()),
        })

        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        with self.assertRaises(FileNotFoundError):
            self.ledger()

    def test_user_prompt_submit_injects_only_when_active(self) -> None:
        guard._apply(self.hooks)
        silent = self.run_hook("mino_user_prompt_submit.py", {"session_id": "fixture-qa", "prompt": "可以测试了"})
        self.assertEqual(silent.stdout, "")

        self.post(self.continuation())
        active = self.run_hook("mino_user_prompt_submit.py", {"session_id": "fixture-qa", "prompt": "可以测试了"})

        context = json.loads(active.stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("wf-1", context)
        self.assertIn("不是取消", context)

    def test_user_prompt_submit_uses_marker_when_no_ledger(self) -> None:
        guard._apply(self.hooks)
        guard.set_session(self.hooks, "fixture-qa", True)

        result = self.run_hook("mino_user_prompt_submit.py", {"session_id": "fixture-qa", "prompt": "补充一句"})

        context = json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("Mino 测试任务", context)
        self.assertIn("不是取消信号", context)

    def test_stop_blocks_while_workflow_required(self) -> None:
        guard._apply(self.hooks)
        self.post(self.continuation())

        result = self.run_hook("mino_stop_continue.py", {"session_id": "fixture-qa", "stop_hook_active": False})

        decision = json.loads(result.stdout)
        self.assertEqual(decision["decision"], "block")
        self.assertIn("wf-1", decision["reason"])
        self.assertEqual(self.ledger()["continuations"], 1)

    def test_stop_continues_again_when_stop_hook_active(self) -> None:
        guard._apply(self.hooks)
        self.post(self.continuation())

        first = self.run_hook("mino_stop_continue.py", {"session_id": "fixture-qa", "stop_hook_active": True})

        decision = json.loads(first.stdout)
        self.assertEqual(decision["decision"], "block")
        self.assertIn("wf-1", decision["reason"])
        self.assertEqual(self.ledger()["continuations"], 1)

        second = self.run_hook("mino_stop_continue.py", {"session_id": "fixture-qa", "stop_hook_active": True})
        self.assertEqual(json.loads(second.stdout)["decision"], "block")
        self.assertEqual(self.ledger()["continuations"], 2)

    def test_stop_hook_active_still_obeys_stagnation_limit(self) -> None:
        guard._apply(self.hooks)
        self.post(self.continuation())

        for _ in range(guard_max := 2):
            self.run_hook("mino_stop_continue.py", {"session_id": "fixture-qa", "stop_hook_active": True})
        self.assertEqual(guard_max, 2)

        allowed = self.run_hook("mino_stop_continue.py", {"session_id": "fixture-qa", "stop_hook_active": True})
        self.assertEqual(allowed.returncode, 0)
        self.assertIn("systemMessage", json.loads(allowed.stdout))

        again = self.run_hook("mino_stop_continue.py", {"session_id": "fixture-qa", "stop_hook_active": True})
        self.assertEqual(again.returncode, 0)
        self.assertEqual(again.stdout, "", "limit notice must not repeat every stop")

    def test_stop_allows_terminal_paused_and_blocked(self) -> None:
        guard._apply(self.hooks)
        cases = [
            {"terminal": True, "required": False, "delivery_status": "delivered"},
            {"paused": True, "required": False},
            {"blocked": True, "required": False, "reason": "need source"},
        ]
        for index, overrides in enumerate(cases):
            session = f"fixture-{index}"
            self.post(self.continuation(**overrides), session=session)
            result = self.run_hook("mino_stop_continue.py", {"session_id": session, "stop_hook_active": False})
            self.assertEqual(result.returncode, 0)
            self.assertEqual(result.stdout, "", overrides)

    def test_stop_allows_without_ledger(self) -> None:
        guard._apply(self.hooks)

        result = self.run_hook("mino_stop_continue.py", {"session_id": "fixture-qa", "stop_hook_active": False})

        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")

    def test_stagnation_is_preserved_until_state_token_changes(self) -> None:
        guard._apply(self.hooks)
        self.post(self.continuation())

        self.run_hook("mino_stop_continue.py", {"session_id": "fixture-qa", "stop_hook_active": False})
        self.assertEqual(self.ledger()["stagnant_continuations"], 1)

        self.post(self.continuation())
        self.assertEqual(self.ledger()["stagnant_continuations"], 1, "unchanged token must not reset stagnation")

        self.run_hook("mino_stop_continue.py", {"session_id": "fixture-qa", "stop_hook_active": False})
        self.assertEqual(self.ledger()["stagnant_continuations"], 2)

        allowed = self.run_hook("mino_stop_continue.py", {"session_id": "fixture-qa", "stop_hook_active": False})
        self.assertEqual(allowed.returncode, 0)
        self.assertIn("systemMessage", json.loads(allowed.stdout))

    def test_changed_state_token_resets_stagnation(self) -> None:
        guard._apply(self.hooks)
        self.post(self.continuation())
        self.run_hook("mino_stop_continue.py", {"session_id": "fixture-qa", "stop_hook_active": False})
        self.assertEqual(self.ledger()["stagnant_continuations"], 1)

        self.post(self.continuation(state_token="token-2", next_action="run_formal: C1"))

        self.assertEqual(self.ledger()["stagnant_continuations"], 0)

    def test_stop_allows_at_continuation_limit(self) -> None:
        guard._apply(self.hooks)
        self.post(self.continuation())
        key = hashlib.sha256(b"fixture-qa").hexdigest()
        path = Path(self.temp.name) / "codex" / "hooks" / "mino-test-runs" / f"{key}.json"
        ledger = json.loads(path.read_text(encoding="utf-8"))
        ledger["continuations"] = guard_max = 32
        path.write_text(json.dumps(ledger), encoding="utf-8")

        result = self.run_hook("mino_stop_continue.py", {"session_id": "fixture-qa", "stop_hook_active": False})

        self.assertEqual(result.returncode, 0)
        self.assertIn("systemMessage", json.loads(result.stdout))
        self.assertEqual(guard_max, 32)

    def test_all_hooks_are_silent_without_state(self) -> None:
        guard._apply(self.hooks)
        for name in ("mino_post_tool_use.py", "mino_user_prompt_submit.py", "mino_stop_continue.py"):
            result = self.run_hook(name, {"session_id": "fixture-qa"})
            self.assertEqual(result.returncode, 0, name)
            self.assertEqual(result.stdout, "", name)


    def test_default_path_respects_codex_home(self) -> None:
        codex_home = Path(self.temp.name) / "home"
        with mock.patch.dict(os.environ, {"CODEX_HOME": str(codex_home)}, clear=False):
            self.assertEqual(guard.default_hooks_path(), codex_home / "hooks.json")


if __name__ == "__main__":
    unittest.main()
