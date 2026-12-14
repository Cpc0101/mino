"""Command-line interface for mino-radar."""

from __future__ import annotations

import argparse
import json
import os
import shlex
import shutil
import signal
import subprocess
import sys
import threading
from typing import Any, Sequence

from . import __version__
from .config import (
    ALLOWED_MODES,
    ConfigError,
    DEFAULT_NEXUS_URL,
    load_config,
    resolve_config_path,
    resolve_db_path,
    write_template_config,
)
from .daemon import RadarEngine
from .lark_stream import (
    DEFAULT_EVENT_KEY,
    LarkStreamError,
    iter_lark_cli_events,
    iter_stdin_events,
)
from .nexus_client import NexusClient, NexusError
from .store import ACTION_STATUSES, RadarStore


def _probe_lark_cli(command: str) -> dict[str, Any]:
    parts = shlex.split(str(command or "lark-cli").strip() or "lark-cli")
    exe = parts[0] if parts else "lark-cli"
    resolved = shutil.which(exe)
    if not resolved and os.path.isfile(exe) and os.access(exe, os.X_OK):
        resolved = exe
    info: dict[str, Any] = {
        "command": command,
        "executable": exe,
        "path": resolved,
        "available": False,
        "version": None,
    }
    if not resolved:
        info["error"] = f"{exe} not found on PATH"
        return info
    try:
        probe = subprocess.run(
            [*parts, "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
        )
        info["available"] = probe.returncode == 0
        out = (probe.stdout or probe.stderr or "").strip()
        info["version"] = out.splitlines()[0] if out else None
        if probe.returncode != 0:
            info["error"] = out[:200] or f"exit {probe.returncode}"
    except (OSError, subprocess.TimeoutExpired) as exc:
        info["error"] = str(exc)
    return info


def run_check(config_path: str | None = None, db_path: str | None = None) -> dict[str, Any]:
    cfg_path = resolve_config_path(config_path)
    resolved_db = resolve_db_path(db_path)

    config_info: dict[str, Any] = {
        "path": str(cfg_path),
        "exists": cfg_path.is_file(),
        "valid": False,
        "watch_rules": 0,
        "enabled_rules": 0,
    }
    cfg = None
    try:
        cfg = load_config(cfg_path)
        config_info["valid"] = True
        config_info["watch_rules"] = len(cfg.watch_rules)
        config_info["enabled_rules"] = sum(1 for r in cfg.watch_rules if r.enabled)
    except ConfigError as exc:
        config_info["error"] = str(exc)

    lark_cmd = cfg.lark_cli.command if cfg is not None else "lark-cli"
    lark_info = _probe_lark_cli(lark_cmd)

    try:
        with RadarStore(resolved_db) as store:
            sqlite_info = store.check_writable()
    except Exception as exc:
        sqlite_info = {"path": str(resolved_db), "writable": False, "error": str(exc)}

    nexus_url = cfg.nexus.url if cfg is not None else DEFAULT_NEXUS_URL
    nexus_token = cfg.nexus.resolved_token() if cfg is not None else ""
    nexus_info: dict[str, Any] = {
        "url": nexus_url,
        "token_configured": bool(nexus_token),
        "reachable": False,
        "nexus_version": None,
    }
    if nexus_url:
        try:
            health = NexusClient(nexus_url, nexus_token, timeout_sec=5.0).health()
            nexus_info["reachable"] = bool(health.get("ok", True))
            nexus_info["nexus_version"] = health.get("nexus_version")
        except NexusError as exc:
            nexus_info["error"] = str(exc)

    if cfg is not None:
        llm_configured = cfg.llm.is_configured()
        llm_info = {
            "configured": llm_configured,
            "base_url": cfg.llm.base_url,
            "model": cfg.llm.model,
            "api_key_configured": bool(cfg.llm.resolved_api_key()),
            "mode": "llm+rule_fallback" if llm_configured else "rule_only",
        }
    else:
        llm_info = {
            "configured": False,
            "base_url": "",
            "model": "",
            "api_key_configured": False,
            "mode": "rule_only",
        }

    ready = bool(
        lark_info["available"]
        and config_info["valid"]
        and sqlite_info.get("writable")
        and nexus_info["reachable"]
    )
    return {
        "version": __version__,
        "ready": ready,
        "lark_cli": lark_info,
        "config": config_info,
        "sqlite": sqlite_info,
        "nexus": nexus_info,
        "llm": llm_info,
    }


def _print_json(data: Any) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))


def _cmd_init(args: argparse.Namespace) -> int:
    try:
        written = write_template_config(
            args.config,
            force=args.force,
            nexus_url=args.nexus_url,
            project_id=args.project_id,
            chat_id=args.chat_id,
            chat_name=args.chat_name,
            mode=args.mode,
            lark_command=args.lark_command,
        )
    except (FileExistsError, ConfigError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.json:
        _print_json({"ok": True, "config_path": str(written)})
    else:
        print(f"Created mino-radar config: {written}")
        print("Next steps:")
        print("  1. Export MINO_NEXUS_TOKEN (or set nexus.token) and edit watch_rules in the config.")
        print("  2. Verify readiness: mino-radar check --json")
        print("  3. Start watching:   mino-radar watch")
    return 0


def _cmd_check(args: argparse.Namespace) -> int:
    report = run_check(config_path=args.config, db_path=args.db)
    if args.json:
        _print_json(report)
    else:
        print(f"mino-radar {report['version']} — ready: {'YES' if report['ready'] else 'NO'}")
        lark = report["lark_cli"]
        print(f"  lark-cli : {'OK' if lark['available'] else 'MISSING'} ({lark.get('version') or lark.get('error') or ''})")
        cfg = report["config"]
        print(f"  config   : {'OK' if cfg['valid'] else 'INVALID'} ({cfg['path']})")
        if cfg.get("error"):
            print(f"             error: {cfg['error']}")
        sq = report["sqlite"]
        print(f"  sqlite   : {'OK' if sq.get('writable') else 'ERROR'} ({sq['path']}, inbox={sq.get('inbox_count', 0)})")
        nx = report["nexus"]
        print(
            f"  nexus    : {'OK' if nx['reachable'] else 'UNREACHABLE'} "
            f"({nx['url']}, token={'set' if nx['token_configured'] else 'unset'})"
        )
        llm = report["llm"]
        print(f"  llm      : {llm['mode']} (model={llm['model'] or '-'})")
    return 0


def _build_engine(config_path: str | None, db_path: str | None) -> tuple[RadarEngine, RadarStore]:
    cfg = load_config(config_path)
    store = RadarStore(resolve_db_path(db_path))
    client = NexusClient(
        cfg.nexus.url,
        cfg.nexus.resolved_token(),
        timeout_sec=cfg.nexus.timeout_sec,
    )
    return RadarEngine(cfg, store, client), store


def _cmd_watch(args: argparse.Namespace) -> int:
    try:
        engine, store = _build_engine(args.config, args.db)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    stop_event = threading.Event()
    prev_sigint = signal.getsignal(signal.SIGINT)
    prev_sigterm = signal.getsignal(signal.SIGTERM)

    def _on_signal(_signum: int, _frame: Any) -> None:
        stop_event.set()

    signal.signal(signal.SIGINT, _on_signal)
    signal.signal(signal.SIGTERM, _on_signal)

    def _log_status(message: str) -> None:
        if not args.json:
            print(f"[mino-radar] {message}", file=sys.stderr, flush=True)

    try:
        if args.source == "stdin":
            events = iter_stdin_events(sys.stdin, max_events=args.max_events)
        else:
            events = iter_lark_cli_events(
                engine.config.lark_cli.command,
                event_key=args.event_key,
                identity=engine.config.lark_cli.identity,
                stop_event=stop_event,
                max_events=args.max_events,
                timeout=args.timeout,
                on_status=_log_status,
            )
        engine.watch_stream(events, json_output=args.json, out=sys.stdout)
        return 0
    except LarkStreamError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    finally:
        signal.signal(signal.SIGINT, prev_sigint)
        signal.signal(signal.SIGTERM, prev_sigterm)
        store.close()


def _cmd_inbox(args: argparse.Namespace) -> int:
    try:
        with RadarStore(resolve_db_path(args.db)) as store:
            items = store.list_inbox(status=args.status, chat_id=args.chat_id, limit=args.limit)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    if args.json:
        _print_json({"ok": True, "count": len(items), "items": items})
        return 0

    if not items:
        print("Inbox is empty.")
        return 0

    for item in items:
        triage = item.get("triage") if isinstance(item.get("triage"), dict) else {}
        intent = triage.get("intent") or "-"
        stage = triage.get("stage_key") or "-"
        conf = float(triage.get("confidence") or 0.0)
        sender = item.get("sender_name") or item.get("sender_id") or "-"
        role = f"({item['sender_role']})" if item.get("sender_role") else ""
        text = str(item.get("raw_text") or "").replace("\n", " ")[:90]
        print(
            f"#{item['id']} [{item['action_status']}] intent={intent} stage={stage} conf={conf:.2f} "
            f"by={sender}{role} req={item.get('linked_requirement_uid') or '-'} run={item.get('linked_run_id') or '-'}"
        )
        print(f"   {text}")
        if item["action_status"] == "pending_confirm":
            print(
                f"   -> mino-radar approve {item['id']} --run"
                f" | mino-radar approve {item['id']}"
                f" | mino-radar dismiss {item['id']}"
            )
    return 0


def _cmd_approve(args: argparse.Namespace) -> int:
    try:
        engine, store = _build_engine(args.config, args.db)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    try:
        result = engine.approve(
            args.inbox_id,
            run=args.run,
            requirement_uid=args.requirement or "",
            stage_key=args.stage or "",
        )
    except (LookupError, ValueError, NexusError) as exc:
        if args.json:
            _print_json({"ok": False, "error": str(exc)})
        else:
            print(f"Error: {exc}", file=sys.stderr)
        return 1
    finally:
        store.close()

    if args.json:
        _print_json(result)
    else:
        print(
            f"Approved #{result['inbox_id']} -> status={result['action_status']} "
            f"req={result['linked_requirement_uid'] or '-'} run={result['linked_run_id'] or '-'}"
        )
        if result.get("actions"):
            print(f"  actions: {', '.join(result['actions'])}")
    return 0


def _cmd_dismiss(args: argparse.Namespace) -> int:
    try:
        with RadarStore(resolve_db_path(args.db)) as store:
            row = store.get_event(args.inbox_id)
            if row is None:
                raise LookupError(f"Inbox item #{args.inbox_id} not found")
            updated = store.update_event(args.inbox_id, action_status="dismissed", error_message="")
            result = {"ok": True, "inbox_id": args.inbox_id, "action_status": "dismissed", "item": updated}
    except LookupError as exc:
        if args.json:
            _print_json({"ok": False, "error": str(exc)})
        else:
            print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.json:
        _print_json(result)
    else:
        print(f"Dismissed #{result['inbox_id']}.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mino-radar",
        description="Zero-dependency local Feishu (Lark) message monitoring and triage daemon for Mino.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    subs = parser.add_subparsers(dest="command", required=True)

    # init
    p_init = subs.add_parser("init", help="Generate a template mino-radar JSON configuration file")
    p_init.add_argument("--config", help="Config file path (default: ~/.config/mino/radar.json)")
    p_init.add_argument("--nexus-url", default=DEFAULT_NEXUS_URL, help="MinoNexus base URL")
    p_init.add_argument("--project-id", default="proj_xxx", help="Default Mino project ID")
    p_init.add_argument("--chat-id", default="oc_xxx", help="Default Feishu group chat_id")
    p_init.add_argument("--chat-name", default="项目研发群", help="Display label for the chat")
    p_init.add_argument("--mode", default="confirm", choices=sorted(ALLOWED_MODES), help="Default watch mode")
    p_init.add_argument("--lark-command", default="lark-cli", help="Path or command for lark-cli")
    p_init.add_argument("--force", action="store_true", help="Overwrite existing config file")
    p_init.add_argument("--json", action="store_true", help="Emit JSON output")
    p_init.set_defaults(func=_cmd_init)

    # check
    p_check = subs.add_parser("check", help="Check lark-cli, config, local SQLite, Nexus reachability, and LLM status")
    p_check.add_argument("--config", help="Config file path")
    p_check.add_argument("--db", help="Local SQLite DB path")
    p_check.add_argument("--json", action="store_true", help="Emit JSON report")
    p_check.set_defaults(func=_cmd_check)

    # watch
    p_watch = subs.add_parser("watch", help="Stream Feishu events locally and triage them")
    p_watch.add_argument("--config", help="Config file path")
    p_watch.add_argument("--db", help="Local SQLite DB path")
    p_watch.add_argument("--source", choices=("lark-cli", "stdin"), default="lark-cli", help="Event stream source")
    p_watch.add_argument("--event-key", default=DEFAULT_EVENT_KEY, help="lark-cli EventKey to consume")
    p_watch.add_argument("--max-events", type=int, default=None, help="Stop after N events")
    p_watch.add_argument("--timeout", default=None, help="Optional lark-cli --timeout duration (e.g. 30s, 10m)")
    p_watch.add_argument("--json", action="store_true", help="Emit one compact JSON line per processed event")
    p_watch.set_defaults(func=_cmd_watch)

    # inbox
    p_inbox = subs.add_parser("inbox", help="Inspect locally recorded Feishu inbox entries")
    p_inbox.add_argument("--config", help="Config file path (unused for local-only read)")
    p_inbox.add_argument("--db", help="Local SQLite DB path")
    p_inbox.add_argument("--status", choices=sorted(ACTION_STATUSES), default=None, help="Filter by action_status")
    p_inbox.add_argument("--chat-id", default=None, help="Filter by chat_id")
    p_inbox.add_argument("--limit", type=int, default=50, help="Max rows to display")
    p_inbox.add_argument("--json", action="store_true", help="Emit JSON output")
    p_inbox.set_defaults(func=_cmd_inbox)

    # approve
    p_approve = subs.add_parser("approve", help="Approve a pending local inbox entry and sync to Nexus")
    p_approve.add_argument("inbox_id", type=int, help="Local inbox integer ID")
    p_approve.add_argument("--run", action="store_true", help="Also dispatch POST /fabric/runs on Nexus")
    p_approve.add_argument("--requirement", default="", help="Override target requirement_uid")
    p_approve.add_argument("--stage", default="", help="Override target delivery stage_key or stage_tag")
    p_approve.add_argument("--config", help="Config file path")
    p_approve.add_argument("--db", help="Local SQLite DB path")
    p_approve.add_argument("--json", action="store_true", help="Emit JSON output")
    p_approve.set_defaults(func=_cmd_approve)

    # dismiss
    p_dismiss = subs.add_parser("dismiss", help="Dismiss a pending local inbox entry without calling Nexus")
    p_dismiss.add_argument("inbox_id", type=int, help="Local inbox integer ID")
    p_dismiss.add_argument("--config", help="Config file path")
    p_dismiss.add_argument("--db", help="Local SQLite DB path")
    p_dismiss.add_argument("--json", action="store_true", help="Emit JSON output")
    p_dismiss.set_defaults(func=_cmd_dismiss)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
