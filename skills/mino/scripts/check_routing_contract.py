#!/usr/bin/env python3
"""在临时目录核对路由安装和显式测试会话 guard，不改用户配置。"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from install_codex_guard import GUARD_FILENAME, source_text, _apply, _remove, inspect_guard, set_session
from install_routing_policy import PolicyConflict, _apply as apply_policy, inspect_policy


def main() -> int:
    checks = 0
    with tempfile.TemporaryDirectory(prefix="mino-routing-check-") as directory:
        root = Path(directory)
        hooks = root / "hooks.json"
        hooks.write_text(json.dumps({"hooks": {"PreToolUse": [{"matcher": "other", "hooks": []}]}}))
        _apply(hooks)
        assert inspect_guard(hooks)["state"] == "current"
        assert json.loads(hooks.read_text())["hooks"]["PreToolUse"][0]["matcher"] == "other"
        script = root / "hooks" / "mino_pre_tool_use.py"
        assert script.read_text() == source_text(GUARD_FILENAME)
        checks += 3

        def denied(payload: object) -> bool:
            result = subprocess.run([sys.executable, str(script)], input=json.dumps(payload), text=True, capture_output=True, check=True)
            return bool(result.stdout.strip())

        ui = {"session_id": "qa/session", "tool_name": "mcp__cua_repl__js", "tool_input": {"code": "await cua.getState()"}}
        assert not denied(ui)
        set_session(hooks, "qa/session", True, profile="testing", workflow_id="wf")
        assert denied(ui)
        assert not denied({**ui, "session_id": "other"})
        assert not denied({**ui, "session_id": ""})
        assert not denied([])
        assert not denied({"tool_name": "mcp__cua_repl__js"})
        assert not denied({**ui, "tool_name": "mcp__node_repl__js", "tool_input": {"code": "2 + 2"}})
        assert denied({**ui, "tool_name": "mcp__node_repl__js", "tool_input": {"code": "import('playwright')"}})
        assert denied({**ui, "tool_name": "mcp__codex_app__capture_screen_context"})
        for tool, command in [
            ("exec_command", "python3 -c 'import sqlite3; sqlite3.connect(\"~/.mino/nexus/mino.db\")'"),
            ("functions.exec", "await tools.exec_command({cmd: 'curl http://127.0.0.1:50104/health'})"),
            ("mcp__mino__run_command", "curl https://nexus.minocc.top:8443/mcp"),
            ("read_file", "/Users/fixture/.codex/auth.json"),
            ("shell_command", "find ~/.local/share/mino/nexus -type f"),
            ("exec_command", "curl https://nexus.minocc.top/mcp"),
        ]:
            assert denied({**ui, "tool_name": tool, "tool_input": {"command": command}}), command
            assert not denied({**ui, "session_id": "ordinary-development", "tool_name": tool,
                               "tool_input": {"command": command}}), command
        for tool, tool_input in [("exec_command", {"command": "mino-scout status"}),
                                 ("read_file", {"path": "tests/REQ/C1.py"}),
                                 ("read_file", {"path": "/Users/fixture/.codex/config.toml"}),
                                 ("mcp__mino__agent_task_get", {"task_id": "fixture-task"})]:
            assert not denied({**ui, "tool_name": tool, "tool_input": tool_input}), tool
        set_session(hooks, "qa/debug-target", True, profile="testing", workflow_id="wf-debug")
        debug_target = {**ui, "session_id": "qa/debug-target", "tool_name": "mcp__mino__debug_case_execute",
                        "tool_input": {"client_request_id": "fixture-debug",
                                       "target_url": "http://127.0.0.1:50104/fixture-target"}}
        assert not denied(debug_target), debug_target
        checks += 26
        assert set_session(hooks, "qa/session", True, "execute-only")["profile"] == "execute-only"
        for tool in ("mcp__mino__case_source_read", "mcp__mino__agent_workflow_init",
                     "mcp__mino__agent_workflow_bootstrap", "mcp__mino__agent_workflow_draft",
                     "mcp__mino__agent_workflow_plan"):
            assert denied({**ui, "tool_name": tool}), tool
        assert denied({**ui, "tool_name": "mcp__mino__agent_workflow_start", "tool_input": {"stage": "analysis"}})
        assert denied({**ui, "tool_name": "mcp__mino__agent_workflow_start", "tool_input": {"stage": "authoring"}})
        for tool, tool_input in [
            ("mcp__mino__agent_workflow_get", {"workflow_id": "wf"}),
            ("mcp__mino__agent_workflow_start", {"stage": "verification"}),
            ("mcp__mino__case_run", {"app_id": "app", "client_request_id": "fixture-run"}),
            ("mcp__mino__agent_task_get", {"task_id": "tsk"}),
            ("mcp__mino__case_source_list", {"project_id": "p"}),
        ]:
            assert not denied({**ui, "tool_name": tool, "tool_input": tool_input}), tool
        assert not denied({**ui, "session_id": "qa/ordinary", "tool_name": "mcp__mino__case_source_read"})
        assert set_session(hooks, "qa/ordinary", True, profile="testing", workflow_id="wf-ordinary")["profile"] == "testing"
        assert not denied({**ui, "session_id": "qa/ordinary", "tool_name": "mcp__mino__case_source_read"})
        assert not denied({**ui, "session_id": "qa/ordinary", "tool_name": "mcp__mino__agent_workflow_init"})
        checks += 10
        marker = root / "hooks" / "mino-test-sessions" / (hashlib.sha256(b"qa/session").hexdigest() + ".json")
        state = json.loads(marker.read_text())
        marker.write_text(json.dumps({**state, "expires_at": time.time() - 1}))
        assert not denied(ui)
        marker.write_text('[]')
        assert not denied(ui)
        set_session(hooks, "qa/session", False)
        assert not denied(ui)
        _remove(hooks)
        assert json.loads(hooks.read_text())["hooks"]["PreToolUse"] == [{"matcher": "other", "hooks": []}]
        checks += 4
        policy = root / "AGENTS.md"
        policy.write_text("# User instructions\nKeep me.\n")
        apply_policy(policy)
        assert inspect_policy(policy)["state"] == "current"
        assert policy.read_text().startswith("# User instructions\nKeep me.\n")
        assert not apply_policy(policy)["changed"]
        policy.write_text(policy.read_text() + "<!-- mino-routing:start -->\n")
        try:
            apply_policy(policy)
        except PolicyConflict:
            checks += 1
        else:
            raise AssertionError("duplicate markers must fail closed")
        checks += 3
    print(f"routing_contract: {checks} checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
