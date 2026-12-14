import argparse
import json
import math
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys

from . import uploader
from .appium_session import normalize_device_sn
from .cache import Cancelled, DeadlineExceeded, RunControl
from .desktop_session import DESKTOP_DRIVERS, probe_desktop
from .executor import execute, new_case


def _list_simulators(xcrun_path):
    if not xcrun_path:
        return []
    try:
        probe = subprocess.run(
            [xcrun_path, "simctl", "list", "devices", "available", "-j"],
            capture_output=True, text=True, errors="replace", timeout=5,
        )
        if probe.returncode != 0:
            return []
        payload = json.loads(probe.stdout)
    except (OSError, subprocess.TimeoutExpired, ValueError, TypeError):
        return []
    devices = payload.get("devices")
    if not isinstance(devices, dict):
        return []
    simulators = []
    for runtime, items in devices.items():
        if not isinstance(items, list):
            continue
        short_runtime = runtime.rsplit(".", 1)[-1] if isinstance(runtime, str) else ""
        for item in items:
            if not isinstance(item, dict) or not item.get("isAvailable", True):
                continue
            udid = item.get("udid")
            if not isinstance(udid, str) or not udid:
                continue
            simulators.append({
                "udid": udid,
                "name": str(item.get("name") or ""),
                "state": str(item.get("state") or ""),
                "runtime": short_runtime,
            })
    simulators.sort(key=lambda s: (s["state"] != "Booted", s["runtime"], s["name"], s["udid"]))
    return simulators


def readiness():
    tools = {}
    for name in ("node", "npm", "npx", "git", "appium", "adb", "xcrun"):
        path = shutil.which(name)
        info = tools[name] = dict(path=path, available=False, version=None)
        if path:
            try:
                flag = "version" if name == "adb" else "--version"
                probe = subprocess.run([path, flag], capture_output=True, text=True,
                                       errors="replace", timeout=5)
                info["available"] = probe.returncode == 0
                info["version"] = (probe.stdout or probe.stderr).strip().split("\n")[0]
            except (OSError, subprocess.TimeoutExpired) as exc:
                info["error"] = str(exc)
    caches = []
    for raw in dict.fromkeys([os.getenv("PLAYWRIGHT_BROWSERS_PATH"),
                              "~/Library/Caches/ms-playwright", "~/.cache/ms-playwright"]):
        if not raw:
            continue
        path = Path(raw).expanduser()
        try:
            browsers = sorted(p.name for p in path.iterdir() if p.is_dir()
                              and p.name.startswith(("chromium", "firefox", "webkit")))
        except OSError:
            browsers = []
        caches.append(dict(path=str(path), exists=path.is_dir(), browsers=browsers))
    available = any(c["browsers"] for c in caches)
    core = all(tools[n]["available"] for n in ("node", "git", "npm"))
    simulators = _list_simulators(tools["xcrun"]["path"] if tools["xcrun"]["available"] else None)
    desktop_info = probe_desktop()
    return dict(tools=tools, playwright=dict(caches=caches, available=available),
                simulators=simulators, desktop=desktop_info,
                ready=core, platforms=dict(web=core and available,
                    desktop=desktop_info["ready"], **{
                    p: core and tools[n]["available"] and
                    (bool(os.getenv("APPIUM_URL")) or tools["appium"]["available"])
                    for p, n in (("ios", "xcrun"), ("android", "adb"))}))


def parse_args(argv):
    parser = argparse.ArgumentParser(prog="mino-runner")
    subs = parser.add_subparsers(dest="command", required=True)
    subs.add_parser("check").add_argument("--json", action="store_true")
    run = subs.add_parser("run")
    for name in ("run-id", "repo", "sha", "cases"):
        run.add_argument("--" + name, required=True)
    run.add_argument("--platform", required=True, choices=["web", "ios", "android", "desktop"])
    run.add_argument("--project-subdir", default="native")
    run.add_argument("--base-url")
    run.add_argument("--bundle-id")
    run.add_argument("--app-path")
    run.add_argument("--desktop-driver", choices=list(DESKTOP_DRIVERS), default="auto")
    run.add_argument("--device-sn", default=os.getenv("FABRIC_DEVICE_SN") or
                     os.getenv("MINO_DEVICE_SN") or os.getenv("IOS_UDID") or
                     os.getenv("SIMULATOR_UDID") or os.getenv("ANDROID_SERIAL") or
                     os.getenv("ADB_SERIAL"))
    for key in ("url", "token"):
        run.add_argument("--upload-" + key, default=os.getenv("MINO_UPLOAD_" + key.upper()))
    run.add_argument("--callback-url", default=os.getenv("MINO_CALLBACK_URL"))
    run.add_argument("--secrets-url", default=os.getenv("MINO_SECRETS_URL"))
    run.add_argument("--runtime-url", default=os.getenv("MINO_RUNTIME_URL"))
    run.add_argument("--cache-dir", type=Path, default=Path("~/.cache/mino-runner"))
    run.add_argument("--result-out", type=Path)
    run.add_argument("--timeout", type=float, default=600)
    run.add_argument("--playwright-cmd")
    args = parser.parse_args(argv)
    if args.command == "run":
        if not re.fullmatch("[a-fA-F0-9]{40}", args.sha):
            run.error("--sha must be a 40-character hexadecimal commit SHA")
        args.cases = list(dict.fromkeys(s.strip() for s in args.cases.split(",") if s.strip()))
        if not args.cases or any("/" in s or "\x00" in s for s in args.cases):
            run.error("--cases requires at least one valid case ID without path separators")
        if not math.isfinite(args.timeout) or args.timeout <= 0:
            run.error("--timeout must be finite and positive")
        args.device_sn = normalize_device_sn(args.device_sn)
    return args


def main(argv=None):
    args = parse_args(argv)
    if args.command == "check":
        print(json.dumps(readiness(), indent=2))
        return 0
    control = RunControl(args.timeout)
    cases = [new_case(name) for name in args.cases]
    result = dict(schema_version=1, run_id=args.run_id, revision=args.sha, lock_sha256="",
                  platform=args.platform, framework_status="completed", summary={}, cases=cases)
    handlers = {s: signal.signal(s, control.cancel) for s in (signal.SIGTERM, signal.SIGINT)}
    try:
        try:
            execute(args, result, control, app_path=args.app_path, desktop_driver=args.desktop_driver)
            control.remaining()
        except Exception as exc:
            if control.cancelled or isinstance(exc, Cancelled):
                result["framework_status"] = "cancelled"
            elif isinstance(exc, DeadlineExceeded) or control.expired():
                result["framework_status"] = "timed_out"
            else:
                result["framework_status"] = "error"
            for case in cases:
                if not case["errors"]:
                    case["errors"].append(str(exc) or type(exc).__name__)
        counts = {k: sum(c["status"] == k for c in cases)
                  for k in ("passed", "failed", "skipped", "error")}
        result["summary"] = dict(total=len(cases), **counts)
        if args.result_out:
            try:
                args.result_out.parent.mkdir(parents=True, exist_ok=True)
                args.result_out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
            except OSError as exc:
                print(exc, file=sys.stderr)
                result["framework_status"] = "error"
        receipt = json.dumps(result, separators=(",", ":"))
        if args.upload_url and not control.cancelled:
            try:
                uploader.upload_bytes(args.upload_url, args.upload_token, "_run",
                                      "_runner_result.json", "application/json",
                                      receipt.encode("utf-8"), control)
            except Exception as exc:
                print(f"Runner receipt upload failed: {exc}", file=sys.stderr)
        print("MINO_RUNNER_RESULT_JSON:" + receipt, flush=True)
        exit_code = int(result["framework_status"] != "completed" or counts["passed"] != len(cases))
        if args.callback_url and not control.cancelled:
            callback_status = (
                "cancelled" if result["framework_status"] == "cancelled"
                else "timed_out" if result["framework_status"] == "timed_out"
                else "completed" if exit_code == 0
                else "failed"
            )
            try:
                uploader.send_callback(
                    args.callback_url,
                    args.upload_token,
                    {"status": callback_status, "exit_code": exit_code, "receipt": result},
                )
            except Exception as exc:
                print(f"Runner callback push failed: {exc}", file=sys.stderr)
        return exit_code
    finally:
        for sig, handler in handlers.items():
            signal.signal(sig, handler)
