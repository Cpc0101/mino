#!/usr/bin/env python3
"""安装可撤销的 Codex Mino hooks：Scout guard + 长任务续接。

管理七个用户级 hook：

- ``PreToolUse``：测试会话中阻断绕过 Scout 的 UI 工具和本地 Nexus 环境考古；
- ``PostToolUse``：从每个 Mino MCP 响应记录 workflow 续接信封；
- ``UserPromptSubmit``：在新消息前解除旧测试保护并提示重新分类；
- ``Stop``：原 workflow 未完成时继续该轮，而不是只回答一句就结束；
- ``PreCompact``：压缩前快照 workflow、检查点、缓存引用、预算与未知写；
- ``PostCompact``：记录压缩完成，不清除未知写、不改变业务状态；
- ``SessionStart``（仅 ``compact``）：在下一次模型请求前注入本地恢复快照。

这些是软性的客户端续接，不是 Codex 管理策略级 sandbox，也不表示 Nexus 能
自行启动 Agent。新装或修改后必须新开 Codex 会话并在 ``/hooks`` 中信任。
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import shlex
import stat
import sys
import tempfile
import time
from pathlib import Path
from maintenance_lock import file_lock
from typing import Any

from agent_preferences import read_preferences, startup_snapshot

GUARD_FILENAME = "mino_pre_tool_use.py"
SHARED_FILENAME = "mino_continuation.py"
PRE_MATCHER = "*"

HOOK_SPECS: dict[str, dict[str, Any]] = {
    "PreToolUse": {
        "script": GUARD_FILENAME,
        "matcher": PRE_MATCHER,
        "status": "Checking explicit Mino testing session",
        "timeout": 3,
    },
    "PostToolUse": {
        "script": "mino_post_tool_use.py",
        "matcher": "*",
        "status": "Recording Mino workflow continuation state",
        "timeout": 3,
    },
    "UserPromptSubmit": {
        "script": "mino_user_prompt_submit.py",
        "matcher": "*",
        "status": "Detaching previous testing turn before classification",
        "timeout": 3,
    },
    "Stop": {
        "script": "mino_stop_continue.py",
        "matcher": "*",
        "status": "Checking unfinished Mino test workflow",
        "timeout": 3,
    },
    "PreCompact": {
        "script": "mino_pre_compact.py",
        "matcher": "*",
        "status": "Snapshotting Mino recovery state before compaction",
        "timeout": 3,
    },
    "PostCompact": {
        "script": "mino_post_compact.py",
        "matcher": "*",
        "status": "Confirming Mino compaction capsule",
        "timeout": 3,
    },
    "SessionStart": {
        "script": "mino_session_start.py",
        "matcher": "^compact$",
        "status": "Re-arming Mino recovery after compaction",
        "timeout": 3,
    },
}
MANAGED_FILENAMES = {spec["script"] for spec in HOOK_SPECS.values()} | {SHARED_FILENAME}
SOURCE_DIR = Path(__file__).resolve().parents[1] / "hooks"
_STATE_SPEC = importlib.util.spec_from_file_location("_mino_guard_continuation", SOURCE_DIR / SHARED_FILENAME)
_STATE = importlib.util.module_from_spec(_STATE_SPEC)
_STATE_SPEC.loader.exec_module(_STATE)


def source_text(name: str) -> str:
    try:
        return (SOURCE_DIR / name).read_text(encoding="utf-8")
    except OSError as exc:
        raise ValueError(f"缺少 hook 源文件 {name}: {exc}") from exc


def default_hooks_path() -> Path:
    codex_home = os.environ.get("CODEX_HOME", "").strip() or "~/.codex"
    return Path(codex_home).expanduser() / "hooks.json"


def default_script_path(hooks_path: str | Path | None = None) -> Path:
    target = default_hooks_path() if hooks_path is None else Path(hooks_path).expanduser()
    return target.parent / "hooks" / GUARD_FILENAME


def default_script_paths(hooks_path: str | Path | None = None) -> dict[str, Path]:
    target = default_hooks_path() if hooks_path is None else Path(hooks_path).expanduser()
    base = target.parent / "hooks"
    return {name: base / name for name in sorted(MANAGED_FILENAMES)}


def _read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"无法读取 hooks 配置: {exc}") from exc
    if not isinstance(payload, dict):
        raise ValueError("hooks 配置必须是 JSON 对象")
    return payload


def _atomic_write(path: Path, content: str, mode: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temp_name, mode)
        os.replace(temp_name, path)
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def _command(script: Path) -> str:
    if os.name == "nt":
        return f'"{sys.executable}" "{script}"'
    return f"{shlex.quote(sys.executable)} {shlex.quote(str(script))}"


def _managed_hook(hook: Any) -> bool:
    command = str(hook.get("command") or "") if isinstance(hook, dict) else ""
    return any(name in command for name in MANAGED_FILENAMES)


def _managed_group(group: Any) -> bool:
    if not isinstance(group, dict):
        return False
    hooks = group.get("hooks")
    return isinstance(hooks, list) and any(_managed_hook(hook) for hook in hooks)


def _event_groups(payload: dict[str, Any], event: str) -> list[Any]:
    hooks = payload.get("hooks")
    if hooks is None:
        return []
    if not isinstance(hooks, dict):
        raise ValueError("hooks 必须是 JSON 对象")
    groups = hooks.get(event)
    if groups is None:
        return []
    if not isinstance(groups, list):
        raise ValueError(f"hooks.{event} 必须是数组")
    return groups


def _groups(payload: dict[str, Any]) -> list[Any]:
    return _event_groups(payload, "PreToolUse")


def _desired_group(event: str, scripts: dict[str, Path]) -> dict[str, Any]:
    spec = HOOK_SPECS[event]
    return {
        "matcher": spec["matcher"],
        "hooks": [
            {
                "type": "command",
                "command": _command(scripts[spec["script"]]),
                "statusMessage": spec["status"],
                "timeout": spec["timeout"],
            }
        ],
    }


def _scripts_current(hooks_path: Path) -> tuple[bool, list[str]]:
    outdated = []
    for name, path in default_script_paths(hooks_path).items():
        try:
            if path.read_text(encoding="utf-8") != source_text(name):
                outdated.append(name)
        except OSError:
            outdated.append(name)
    return not outdated, outdated


def inspect_guard(hooks_path: str | Path | None = None) -> dict[str, Any]:
    """只读检查全部 Mino hook 的事件组和脚本状态。"""
    target = default_hooks_path() if hooks_path is None else Path(hooks_path).expanduser()
    scripts = default_script_paths(target)
    result: dict[str, Any] = {
        "path": str(target),
        "script": str(scripts[GUARD_FILENAME]),
        "scripts": {name: str(path) for name, path in scripts.items()},
        "events": {},
        "state": "missing",
        "changed": False,
        "activation": "new_session_and_trust",
        "trust_required": True,
    }
    try:
        payload = _read_json(target)
        groups = {event: _event_groups(payload, event) for event in HOOK_SPECS}
    except ValueError as exc:
        result.update(state="conflict", reason=str(exc))
        return result
    missing, outdated = [], []
    for event, spec in HOOK_SPECS.items():
        managed = [group for group in groups[event] if _managed_group(group)]
        if not managed:
            missing.append(event)
            result["events"][event] = {"state": "missing"}
            continue
        if len(managed) != 1 or managed[0] != _desired_group(event, scripts):
            outdated.append(event)
            result["events"][event] = {"state": "outdated", "reason": "配置重复或与当前版本不一致"}
            continue
        result["events"][event] = {"state": "current", "matcher": spec["matcher"]}
    scripts_ok, script_gaps = _scripts_current(target)
    if missing:
        result.update(state="missing", reason="未安装完整 Mino hooks: " + ", ".join(missing))
    elif outdated:
        result.update(state="outdated", reason="Mino hook 配置与当前版本不一致: " + ", ".join(outdated))
    elif not scripts_ok:
        result.update(state="outdated", reason="Mino hook 脚本缺失或与当前版本不一致: " + ", ".join(script_gaps))
    else:
        result.update(state="current", reason=f"已安装 {len(HOOK_SPECS)} 个事件；新开会话并在 /hooks 中信任后才会生效")
    return result


def _apply(hooks_path: Path) -> dict[str, Any]:
    with file_lock(hooks_path.with_name("." + hooks_path.name + ".mino.lock")):
        return _apply_locked(hooks_path)


def _apply_locked(hooks_path: Path) -> dict[str, Any]:
    payload = _read_json(hooks_path)
    hooks = payload.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        raise ValueError("hooks 必须是 JSON 对象")
    scripts = default_script_paths(hooks_path)
    scripts_changed = not _scripts_current(hooks_path)[0]
    for name, path in scripts.items():
        _atomic_write(path, source_text(name), 0o700)
    for event in HOOK_SPECS:
        groups = hooks.setdefault(event, [])
        if not isinstance(groups, list):
            raise ValueError(f"hooks.{event} 必须是数组")
        hooks[event] = [group for group in groups if not _managed_group(group)] + [
            _desired_group(event, scripts)
        ]
    updated = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    previous = hooks_path.read_text(encoding="utf-8") if hooks_path.exists() else ""
    changed = previous != updated
    if changed:
        mode = stat.S_IMODE(hooks_path.stat().st_mode) if hooks_path.exists() else 0o600
        _atomic_write(hooks_path, updated, mode)
    return {
        "path": str(hooks_path),
        "script": str(scripts[GUARD_FILENAME]),
        "scripts": {name: str(path) for name, path in scripts.items()},
        "events": sorted(HOOK_SPECS),
        "state": "current",
        "changed": changed,
        "requires_new_session": changed or scripts_changed,
        "default_active": False,
        "activation": "new_session_and_trust",
        "trust_required": True,
        "next_step": "新开 Codex 会话，在 /hooks 中审查并信任这些用户级 hook；未信任时 Codex 会跳过。",
    }


def _remove(hooks_path: Path) -> dict[str, Any]:
    with file_lock(hooks_path.with_name("." + hooks_path.name + ".mino.lock")):
        return _remove_locked(hooks_path)


def _remove_locked(hooks_path: Path) -> dict[str, Any]:
    scripts = default_script_paths(hooks_path)
    if not hooks_path.exists():
        for path in scripts.values():
            path.unlink(missing_ok=True)
        return {"path": str(hooks_path), "state": "missing", "changed": False}
    payload = _read_json(hooks_path)
    changed = False
    hooks = payload.get("hooks")
    if isinstance(hooks, dict):
        for event in HOOK_SPECS:
            groups = hooks.get(event)
            if not isinstance(groups, list):
                continue
            retained = [group for group in groups if not _managed_group(group)]
            if len(retained) != len(groups):
                hooks[event] = retained
                changed = True
    if changed:
        mode = stat.S_IMODE(hooks_path.stat().st_mode)
        _atomic_write(hooks_path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n", mode)
    for path in scripts.values():
        if path.exists():
            path.unlink()
            changed = True
    return {
        "path": str(hooks_path),
        "script": str(scripts[GUARD_FILENAME]),
        "state": "removed" if changed else "missing",
        "changed": changed,
        "requires_new_session": changed,
    }


SESSION_PROFILES = {"": "testing", "testing": "testing", "execute-only": "execute-only"}


def set_startup_session(hooks_path: Path, session_id: str, profile: str, task_id: str = '') -> dict:
    """Explicit QA classification arms startup only; it is not a verified workflow binding."""
    if not isinstance(session_id, str) or not session_id.strip() or len(session_id) > 512:
        raise ValueError('A real client session ID is required')
    if profile not in {'testing', 'execute-only'} or not isinstance(task_id, str) or len(task_id) > 128:
        raise ValueError('Startup needs an explicit QA profile and valid optional task ID')
    if inspect_guard(hooks_path)['state'] != 'current':
        raise ValueError('Install/refresh and trust hooks before claiming startup protection')
    base = default_script_path(hooks_path).parent
    with _STATE.session_transaction(session_id, base):
        key = hashlib.sha256(session_id.encode()).hexdigest() + '.json'
        path, ledger_path = base / 'mino-test-sessions' / key, base / 'mino-test-runs' / key
        ledger = _read_json(ledger_path) if ledger_path.exists() else {}
        previous = _read_json(path) if path.exists() else {}
        active = (previous.get('session_id') == session_id and
                  time.time() < previous.get('expires_at', 0) <= time.time() + 86400)
        if active and previous.get('scope') == 'startup':
            if previous.get('profile') != profile or (task_id and previous.get('agent_task_id') not in ('', task_id)):
                raise ValueError('Detach/reclassify before replacing an active startup task')
            preferences = ledger.get('agent_preferences')
            if preferences is None:
                preferences = read_preferences()
                ledger['agent_preferences'] = preferences
                _atomic_write(ledger_path, json.dumps(ledger) + '\n', 0o600)
            return {'state': 'startup', 'session_id': session_id, 'changed': False,
                    **startup_snapshot(preferences)}
        if active and previous.get('workflow_id'):
            raise ValueError('An active verified workflow must not be replaced by startup activation')
        if ledger.get('workflow_id'):
            archive = ledger_path.parent / (ledger_path.stem + '.workflows') / (
                hashlib.sha256(ledger['workflow_id'].encode()).hexdigest() + '.json')
            _atomic_write(archive, json.dumps(ledger) + '\n', 0o600)
            ledger = {'session_id': session_id, 'startup_previous_recovery': str(archive)}
        ledger.pop('startup_blocker', None)
        preferences = read_preferences()
        ledger.update(session_id=session_id, workflow_id='', startup_pending=True, startup_task_id=task_id,
            startup_phase='preflight', startup_workflow_id='', startup_progress=False,
            awaiting_classification=False, suspended_profile=profile, continuations=0,
            stagnant_continuations=0, tool_calls=0, tool_text_chars=0, budget_started_at=time.time(),
            agent_preferences=preferences)
        ledger.pop('stop_checkpoint', None)
        _atomic_write(ledger_path, json.dumps(ledger) + '\n', 0o600)
        _atomic_write(path, json.dumps({'session_id': session_id, 'profile': profile, 'scope': 'startup',
            'agent_task_id': task_id, 'expires_at': time.time() + 86400}) + '\n', 0o600)
        return {'state': 'startup', 'session_id': session_id, 'changed': True,
                'workflow_binding_verified': False, 'execution_authorized': False,
                **startup_snapshot(preferences)}


def record_startup_checkpoint(hooks_path: Path, session_id: str, reason: str, next_action: str, evidence: list[str]) -> dict:
    if (not reason.strip() or not next_action.strip() or not evidence
            or len(reason) > 2000 or len(next_action) > 2000
            or any(not item.strip() or len(item) > 2000 for item in evidence)):
        raise ValueError('An actual startup blocker requires reason, next_action and concrete evidence references')
    base = default_script_path(hooks_path).parent
    with _STATE.session_transaction(session_id, base):
        key = hashlib.sha256(session_id.encode()).hexdigest() + '.json'
        marker_path, ledger_path = base / 'mino-test-sessions' / key, base / 'mino-test-runs' / key
        marker = _read_json(marker_path) if marker_path.exists() else {}
        ledger = _read_json(ledger_path) if ledger_path.exists() else {}
        if (marker.get('session_id') != session_id or not ledger.get('startup_pending')
                or ledger.get('awaiting_classification') or not time.time() < marker.get('expires_at', 0)):
            raise ValueError('No active explicitly classified startup in this session')
        ledger['startup_blocker'] = {'status': 'checkpoint', 'summary': reason,
                                    'next_action': next_action, 'evidence': evidence}
        _atomic_write(ledger_path, json.dumps(ledger) + '\n', 0o600)
        return {'contract': 'startup_checkpoint.v1', 'session_id': session_id,
                'task_id': ledger.get('startup_task_id', ''), 'final': False,
                'business_verdict': 'not_evaluated', 'checkpoint': ledger['startup_blocker']}


def set_session(hooks_path: Path, session_id: str, active: bool, profile: str = "", workflow_id: str = "", task_id: str = "") -> dict[str, Any]:
    if not isinstance(session_id, str) or not session_id.strip() or len(session_id) > 512:
        raise ValueError("需要客户端提供的非空 session_id（最长512字符）")
    with _STATE.session_transaction(session_id, default_script_path(hooks_path).parent):
        return _set_session(hooks_path, session_id, active, profile, workflow_id, task_id)


def _set_session(hooks_path: Path, session_id: str, active: bool, profile: str, workflow_id: str, task_id: str) -> dict[str, Any]:
    if not isinstance(workflow_id, str) or len(workflow_id) > 128 or (workflow_id and not workflow_id.strip()):
        raise ValueError("workflow_id must be a nonblank string of at most 128 characters")
    if profile not in SESSION_PROFILES:
        raise ValueError(f"未知会话 profile: {profile}（可选：{', '.join(sorted(k for k in SESSION_PROFILES if k))}）")
    if not isinstance(task_id, str) or len(task_id) > 128 or (task_id and not task_id.strip()):
        raise ValueError("task_id must be a nonblank string of at most 128 characters")
    script = default_script_path(hooks_path)
    if active and inspect_guard(hooks_path)["state"] != "current":
        raise ValueError("先安装/刷新会话级 guard，再启用测试会话")
    path = script.parent / "mino-test-sessions" / (hashlib.sha256(session_id.encode()).hexdigest() + ".json")
    ledger_path = script.parent / "mino-test-runs" / path.name
    def session_state(target):
        try:
            return _read_json(target)
        except (ValueError, OSError):
            return {}
    ledger = session_state(ledger_path)
    previous = session_state(path)
    startup = dict(ledger) if previous.get("scope") == "startup" else {}
    now = time.time()
    expires = previous.get("expires_at")
    was_active = (previous.get("session_id") == session_id
                  and type(expires) in (int, float) and now < expires <= now + 86400)
    if active:
        promoting_startup = bool(was_active and startup.get("startup_pending"))
        if promoting_startup:
            expected_task = startup.get("startup_task_id") or previous.get("agent_task_id")
            if task_id and expected_task and task_id != expected_task:
                raise ValueError("Detach/reclassify before replacing the current startup task")
            if profile and profile != previous.get("profile"):
                raise ValueError("Detach/reclassify before changing the current startup profile")
        saved_binding = ledger.get("workflow_id") or previous.get("workflow_id") or ""
        if not (workflow_id or saved_binding):
            raise ValueError("Fresh activation requires a verified nonempty --workflow-id and explicit --profile")
        if not workflow_id and not (previous.get("profile") or ledger.get("suspended_profile")):
            raise ValueError("Unverified saved workflow; supply explicit --workflow-id and --profile")
        saved_task = previous.get("agent_task_id") or ledger.get("agent_task_id") or ""
        if task_id and saved_task and task_id != saved_task and not (workflow_id and workflow_id != saved_binding):
            raise ValueError("A different task requires an explicit new workflow binding")
        new_binding = bool(workflow_id and saved_binding != workflow_id)
        saved_profile = previous.get("profile") or ledger.get("suspended_profile") or "testing"
        verified_saved_profile = previous.get("profile") or ledger.get("suspended_profile")
        if not profile and (new_binding or verified_saved_profile not in {"testing", "execute-only"}):
            raise ValueError("A new workflow binding requires explicit --profile testing or execute-only")
        if not profile:
            profile = (previous.get("profile") or ledger.get("suspended_profile") or "testing")
            if profile not in SESSION_PROFILES:
                profile = "testing"
        binding = workflow_id or ledger.get("workflow_id") or previous.get("workflow_id") or ""
        if new_binding:
            if saved_binding:
                archive = ledger_path.parent / f"{ledger_path.stem}.workflows" / (hashlib.sha256(saved_binding.encode()).hexdigest() + ".json")
                _atomic_write(archive, json.dumps(ledger) + "\n", 0o600)
            target_archive = ledger_path.parent / f"{ledger_path.stem}.workflows" / (hashlib.sha256(workflow_id.encode()).hexdigest() + ".json")
            archived = session_state(target_archive)
            if (archived.get("session_id") == session_id and archived.get("workflow_id") == workflow_id
                    and (not task_id or archived.get("agent_task_id") == task_id)):
                ledger = archived
            else:
                ledger = {"session_id": session_id, "workflow_id": workflow_id, "required": False}
        if startup and (not task_id or not startup.get("startup_task_id") or task_id == startup["startup_task_id"]):
            ledger.update(startup)
        needs_fresh_checkpoint = ledger.get("session_id") != session_id or ledger.get("workflow_id") != binding
        ledger.update(session_id=session_id, workflow_id=binding)
        if profile != (ledger.get("suspended_profile") or saved_profile):
            # A mode-specific preview must not suppress the corrected workflow's
            # continuation. Source, ordering, run IDs and unknown writes survive.
            ledger["execution_checkpoint"] = False
        payload = {"session_id": session_id, "expires_at": time.time() + 86400, "profile": profile}
        bound_task = task_id or (saved_task if not new_binding or promoting_startup else "")
        if bound_task:
            payload["agent_task_id"] = bound_task
            ledger["agent_task_id"] = bound_task
        if binding:
            payload["workflow_id"] = binding
        new_turn_binding = new_binding or not was_active or needs_fresh_checkpoint or ledger.get("awaiting_classification")
        if new_turn_binding:
            if not promoting_startup:
                ledger.update(continuations=0, stagnant_continuations=0, tool_calls=0,
                              tool_text_chars=0, recovery_no_progress_reads=0, budget_started_at=time.time())
                for key in ("first_dispatch_at", "last_agent_progress_at", "last_watchdog_notice_at", "local_progress_digests"):
                    ledger.pop(key, None)
            ledger["checkpoint_pending"] = bool(binding)
            ledger.pop("stop_notice_sent", None)
            ledger.pop("stop_checkpoint", None)
            (ledger_path.parent / f"{ledger_path.stem}.discovery.json").unlink(missing_ok=True)
        if (new_turn_binding and not promoting_startup) or "agent_preferences" not in ledger:
            ledger["agent_preferences"] = read_preferences()
        ledger["awaiting_classification"] = False
        ledger["suspended_profile"] = profile
        _atomic_write(path, json.dumps(payload) + "\n", 0o600)
        changed = True
    else:
        changed = path.exists()
        path.unlink(missing_ok=True)
        ledger["awaiting_classification"] = True
        ledger["suspended_profile"] = previous.get("profile") or ledger.get("suspended_profile") or "testing"
    if ledger:
        _atomic_write(ledger_path, json.dumps(ledger) + "\n", 0o600)
    return {
        "state": "testing" if active else "inactive",
        "session_id": session_id,
        "scope": "session",
        "profile": SESSION_PROFILES[profile] if active else "",
        "changed": changed,
        **(startup_snapshot(ledger["agent_preferences"]) if active else {}),
        **({"agent_context": _STATE.compact_agent_context(session_id, script.parent)} if active else {}),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--check", action="store_true", help="只读检查（默认）")
    action.add_argument("--apply", action="store_true", help="安装或刷新 Mino hooks")
    action.add_argument("--remove", action="store_true", help="移除 Mino hooks，保留其他 hooks")
    action.add_argument("--checkpoint-startup-session", metavar="SESSION_ID", help="记录真实预检阻塞，不关闭/派发工作流")
    action.add_argument("--activate-startup-session", metavar="SESSION_ID", help="明确QA分类后保护预检/登记空窗，不绑定或恢复工作流")
    action.add_argument("--activate-session", metavar="SESSION_ID", help="仅开启指定测试会话，最长24小时")
    action.add_argument("--deactivate-session", metavar="SESSION_ID", help="结束或切换任务时关闭指定会话保护")
    parser.add_argument("--path", default="", help="hooks.json 路径，默认 $CODEX_HOME/hooks.json")
    parser.add_argument("--profile", default="", choices=["", "testing", "execute-only"],
                        help="会话 profile：execute-only 阻断重读来源/重初始化/重进分析")
    parser.add_argument("--workflow-id", default="", help="Explicit workflow binding; omitted on same-task resume")
    parser.add_argument("--task-id", default="", help="Original business task ID for same-task audited mode synchronization")
    parser.add_argument('--reason', default='', help='Actual preflight blocker, not optional historical lookup failure')
    parser.add_argument('--next-action', default='', help='Concrete unblock condition/next action')
    parser.add_argument('--evidence', action='append', default=[], help='Actual tool error or file evidence reference')
    args = parser.parse_args(argv)
    target = Path(args.path).expanduser() if args.path else default_hooks_path()
    try:
        if (args.profile or args.workflow_id or args.task_id) and not (args.activate_session or args.activate_startup_session):
            raise ValueError("--profile / --workflow-id / --task-id 只能与 --activate-session 一起使用")
        if (args.reason or args.next_action or args.evidence) and not args.checkpoint_startup_session:
            raise ValueError('Checkpoint facts require --checkpoint-startup-session')
        if args.checkpoint_startup_session:
            result = record_startup_checkpoint(target, args.checkpoint_startup_session,
                                              args.reason, args.next_action, args.evidence)
        elif args.activate_startup_session:
            if args.workflow_id:
                raise ValueError('Startup activation cannot claim a workflow binding; use --activate-session after verification')
            result = set_startup_session(target, args.activate_startup_session, args.profile, args.task_id)
        elif args.activate_session:
            result = set_session(target, args.activate_session, True, args.profile, args.workflow_id, args.task_id)
        elif args.deactivate_session:
            result = set_session(target, args.deactivate_session, False)
        elif args.apply:
            result = _apply(target)
        elif args.remove:
            result = _remove(target)
        else:
            result = inspect_guard(target)
    except (OSError, ValueError) as exc:
        result = {"path": str(target), "state": "conflict", "changed": False, "error": str(exc)}
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.check:
        return 0 if result.get("state") == "current" else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
