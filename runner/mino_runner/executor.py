from contextlib import nullcontext
import json
from math import isfinite
import os
from pathlib import Path
import shlex
import tempfile

from .appium_session import appium_session, mobile_device_env, normalize_device_sn
from .cache import checkout, link_dependencies, lock_digest
from .desktop_session import capture_desktop_screenshot, desktop_session, resolve_desktop_driver
from .uploader import ACCOUNT_FIELDS, collect, fetch_secrets


SAFE_ENV = (
    "PATH", "HOME", "TMPDIR", "TEMP", "USERPROFILE", "SYSTEMROOT",
    "PLAYWRIGHT_BROWSERS_PATH", "LANG", "LC_ALL", "SSL_CERT_FILE", "SSL_CERT_DIR",
    "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "no_proxy", "CI",
    "DISPLAY", "WAYLAND_DISPLAY", "XAUTHORITY", "DBUS_SESSION_BUS_ADDRESS",
    "MINO_PLATFORM", "MINO_DESKTOP_OS", "MINO_DESKTOP_APP", "MINO_APP_PATH", "MINO_DESKTOP_DRIVER",
    "MINO_CUA_URL", "MINO_CUA_TOKEN", "MINO_CUA_SOCKET_PATH", "MINO_CUA_VERSION",
    "MINO_DEVICE_SN", "APPIUM_UDID", "IOS_UDID", "SIMULATOR_UDID", "ANDROID_SERIAL",
    "MINO_ACCOUNT_ID", "MINO_ACCOUNT_USERNAME", "MINO_ACCOUNT_EMAIL",
    "MINO_ACCOUNT_PHONE", "MINO_ACCOUNT_PASSWORD", "MINO_ACCOUNT_OTP",
    "MINO_RUNTIME_URL", "MINO_RUNTIME_FILE",
)

REPORTER = r"""
const fs = require('node:fs'), path = require('node:path');
const out = process.env.MINO_RECEIPT_PATH;
const allowed = new Set(['image/png','application/zip','application/json','text/html']);
const message = e => String(e.message || e.stack || e.value || e).replace(/\x1b\[[0-9;]*m/g, '');
module.exports = class Reporter {
  tests = [];
  errors = [];
  serial = 0;
  onError(error) { this.errors.push(message(error)); }
  onTestEnd(test, result) {
    const assertions = [], attachments = [];
    function walk(steps) {
      for (const s of steps || []) {
        if (s.category === 'expect')
          assertions.push({title:s.title, passed:!s.error, line:s.location?.line ?? null,
                           error:s.error ? message(s.error) : null});
        walk(s.steps);
      }
    }
    walk(result.steps);
    for (const a of result.attachments || []) {
      if (!allowed.has(a.contentType)) continue;
      let file = a.path;
      if (!file && a.body != null) {
        file = path.join(path.dirname(out), 'attachment-' + this.serial++);
        fs.writeFileSync(file, a.body);
      }
      if (file) attachments.push({name:a.name, mime:a.contentType, path:path.resolve(file)});
    }
    this.tests.push({file:test.location.file, status:result.status,
                     duration_ms:Math.max(0, Math.round(Number(result.duration) || 0)),
                     assertions, errors:(result.errors || []).map(message), attachments});
  }
  onEnd(result) {
    fs.writeFileSync(out, JSON.stringify({tests:this.tests, errors:this.errors, status:result.status}));
  }
};
"""

MIMES = {"image/png", "application/zip", "application/json", "text/html"}

# Loaded into Node processes via NODE_OPTIONS. Wraps process.env in a Proxy that serves
# MINO_ACCOUNT_* directly from the 0600 file on property access without calling setenv(3), so
# credentials never enter OS environ (ps eww / /proc/*/environ) or leak to spawned child processes.
ACCOUNT_PRELOAD = r"""
const file = process.env.MINO_ACCOUNT_FILE;
if (file) {
  try {
    const raw = JSON.parse(require('node:fs').readFileSync(file, 'utf8'));
    const secrets = Object.create(null);
    for (const [key, value] of Object.entries(raw))
      if (/^MINO_ACCOUNT_[A-Z]+$/.test(key) && typeof value === 'string' && value)
        secrets[key] = value;
    const base = process.env;
    const proxy = new Proxy(base, {
      get(target, prop) {
        if (typeof prop === 'string' && Object.prototype.hasOwnProperty.call(secrets, prop) && target[prop] === undefined)
          return secrets[prop];
        return Reflect.get(target, prop, target);
      },
      has(target, prop) {
        if (typeof prop === 'string' && Object.prototype.hasOwnProperty.call(secrets, prop))
          return true;
        return Reflect.has(target, prop);
      },
      set(target, prop, value) {
        if (typeof prop === 'string' && Object.prototype.hasOwnProperty.call(secrets, prop))
          delete secrets[prop];
        target[prop] = value;
        return true;
      },
      deleteProperty(target, prop) {
        if (typeof prop === 'string' && Object.prototype.hasOwnProperty.call(secrets, prop))
          delete secrets[prop];
        return Reflect.deleteProperty(target, prop);
      },
    });
    Object.defineProperty(process, 'env', {value: proxy, configurable: true, enumerable: true, writable: true});
  } catch (error) {
    process.emitWarning('mino-runner could not load account file: ' + error.message);
  }
}
"""


def stage_account(args, tmp, env, control):
    url = getattr(args, "secrets_url", None)
    if not url:
        return
    for key in ACCOUNT_FIELDS.values():
        env.pop(key, None)
    values = fetch_secrets(url, args.upload_token, control)
    if not values:
        return
    account = Path(tmp) / "account.json"
    fd = os.open(account, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(values, handle)
    preload = Path(tmp) / "account-preload.cjs"
    preload.write_text(ACCOUNT_PRELOAD, encoding="utf-8")
    env["MINO_ACCOUNT_FILE"] = str(account)
    env["NODE_OPTIONS"] = "--require " + json.dumps(str(preload))


def resolve_runtime_url(args):
    explicit = getattr(args, "runtime_url", None)
    if isinstance(explicit, str) and explicit.strip():
        return explicit.strip()
    upload_url = getattr(args, "upload_url", None)
    if isinstance(upload_url, str) and upload_url.strip():
        cleaned = upload_url.strip().rstrip("/")
        if cleaned.endswith("/artifacts"):
            return cleaned[:-len("/artifacts")] + "/runtime"
    return None


def stage_runtime(args, tmp, env):
    env.pop("MINO_RUNTIME_TOKEN", None)
    env.pop("MINO_UPLOAD_TOKEN", None)
    runtime_url = resolve_runtime_url(args)
    token = getattr(args, "upload_token", None)
    if not runtime_url or not token:
        return None
    runtime_path = Path(tmp) / "runtime.json"
    payload = {
        "url": runtime_url,
        "token": token,
        "run_id": getattr(args, "run_id", "") or "",
        "platform": getattr(args, "platform", "") or "",
        "base_url": getattr(args, "base_url", None) or "",
    }
    fd = os.open(runtime_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(payload, handle)
    env["MINO_RUNTIME_FILE"] = str(runtime_path)
    env["MINO_RUNTIME_URL"] = runtime_url
    return runtime_path


def new_case(case_id):
    return dict(case_id=case_id, status="error", duration_ms=0, assertions=[], errors=[],
                artifacts=[], upload_errors=[])


def select_specs(project, cases):
    tests = project / "tests"
    nested = {}
    if tests.is_dir():
        for path in tests.rglob("*.spec.ts"):
            nested.setdefault(path.name, []).append(path)
    selected = {}
    for case in cases:
        name = case["case_id"] + ".spec.ts"
        candidates = [project / name, *nested.get(name, [])]
        matches = {p.resolve() for p in candidates if p.is_file() and p.resolve().is_relative_to(project)}
        if len(matches) != 1:
            reason = "Missing" if not matches else "Ambiguous"
            case["errors"].append(f"{reason} spec {name} ({len(matches)} matches)")
        else:
            spec = matches.pop()
            if spec in selected:
                case["errors"].append(f"Spec {name} resolves to another selected case")
            else:
                selected[spec] = case
    return selected


def valid_test(t):
    duration = t["duration_ms"]
    return (
        isinstance(t["file"], str) and bool(t["file"])
        and t["status"] in {"passed", "failed", "skipped", "timedOut", "interrupted"}
        and (type(duration) is int or (type(duration) is float and isfinite(duration)))
        and duration >= 0
        and all(isinstance(t[k], list) for k in ("assertions", "errors", "attachments"))
        and all(isinstance(e, str) for e in t["errors"])
        and all(isinstance(a["title"], str) and type(a["passed"]) is bool
                and (a["line"] is None or type(a["line"]) is int)
                and (a["error"] is None or isinstance(a["error"], str)) for a in t["assertions"])
        and all(isinstance(a["name"], str) and a["mime"] in MIMES
                and isinstance(a["path"], str) and a["path"] for a in t["attachments"])
    )


def read_receipt(path, project, selected):
    if not path.is_file():
        raise ValueError("Missing Playwright reporter receipt")
    grouped = {file: [] for file in selected}
    try:
        receipt = json.loads(path.read_text(encoding="utf-8"))
        tests = receipt["tests"]
        if not isinstance(tests, list) or not all(map(valid_test, tests)):
            raise ValueError("invalid test records")
        for test in tests:
            grouped[(project / test["file"]).resolve()].append(test)
        errors = receipt.get("errors", [])
        if not isinstance(errors, list) or not all(isinstance(e, str) for e in errors):
            raise ValueError("invalid reporter errors")
        status = receipt.get("status", "passed")
        if status not in {"passed", "failed", "timedout", "interrupted"}:
            raise ValueError("invalid run status")
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f"Malformed Playwright receipt: {exc}") from exc
    return grouped, errors, status


def summarize_case(case, tests):
    if not tests:
        case["errors"].append("Zero tests ran for this case")
        return
    for t in tests:
        case["duration_ms"] += int(round(t["duration_ms"]))
        case["assertions"].extend(t["assertions"])
        case["errors"].extend(t["errors"])
    statuses = {t["status"] for t in tests}
    if "interrupted" in statuses:
        case["errors"].append("Playwright test interrupted")
    elif statuses & {"failed", "timedOut"} or case["errors"] or any(
            not a["passed"] for a in case["assertions"]):
        case["status"] = "failed"
    elif "skipped" in statuses:
        case["status"] = "skipped"
    else:
        case["status"] = "passed"


def execute(args, result, control, app_path=None, desktop_driver="auto"):
    cache = args.cache_dir.expanduser().resolve()
    with checkout(cache, args.repo, args.sha, control) as workspace:
        project = (workspace / args.project_subdir).resolve()
        if not project.is_relative_to(workspace.resolve()):
            raise ValueError("Project subdirectory escapes checkout")
        digest = result["lock_sha256"] = lock_digest(project)
        selected = select_specs(project, result["cases"])
        if not selected:
            return
        with (
            link_dependencies(cache, project, digest, control) as modules,
            tempfile.TemporaryDirectory(prefix="mino-report-") as tmp,
        ):
            reporter = Path(tmp) / "reporter.cjs"
            reporter.write_text(REPORTER, encoding="utf-8")
            receipt = Path(tmp) / "receipt.json"
            cmd = (shlex.split(args.playwright_cmd) if args.playwright_cmd else
                   ["node", modules / "@playwright/test/cli.js"])
            cmd.extend(["test", *selected, "--workers=1", "--retries=0",
                        "--trace=retain-on-failure", "--forbid-only", f"--reporter={reporter}"])
            device_sn = normalize_device_sn(args.device_sn)
            env = {key: os.environ[key] for key in SAFE_ENV if key in os.environ}
            for dev_key in ("MINO_DEVICE_SN", "APPIUM_UDID", "IOS_UDID", "SIMULATOR_UDID", "ANDROID_SERIAL"):
                if dev_key in env:
                    normalized = normalize_device_sn(env[dev_key])
                    if normalized:
                        env[dev_key] = normalized
                    else:
                        env.pop(dev_key, None)
            env.update(MINO_RUN_ID=args.run_id, MINO_PLATFORM=args.platform,
                       MINO_RECEIPT_PATH=str(receipt), CI="1")
            for key, value in {"BASE_URL": args.base_url, "APP_BUNDLE_ID": args.bundle_id}.items():
                if value:
                    env[key] = value
            env.update(mobile_device_env(args.platform, device_sn))
            stage_account(args, tmp, env, control)
            stage_runtime(args, tmp, env)
            effective_app_path = app_path if app_path is not None else getattr(args, "app_path", None)
            effective_driver = (
                desktop_driver
                if desktop_driver != "auto" or getattr(args, "desktop_driver", None) is None
                else args.desktop_driver
            )
            if args.platform == "web":
                session = nullcontext({})
            elif args.platform == "desktop":
                resolved_driver = resolve_desktop_driver(effective_driver, effective_app_path or args.bundle_id)
                session = desktop_session(
                    resolved_driver,
                    effective_app_path,
                    args.bundle_id,
                    device_sn=device_sn,
                    control=control,
                )
            else:
                session = appium_session(args.platform, device_sn, args.bundle_id, control)
            with session as extra:
                for key, value in extra.items():
                    if value:
                        env[key] = value
                code = control.run(cmd, cwd=project, env=env, check=False)
            grouped, errors, status = read_receipt(receipt, project, selected)
            for file, case in selected.items():
                summarize_case(case, grouped[file])
            if errors or ((code or status != "passed") and not any(
                    c["status"] == "failed" for c in selected.values())):
                result["framework_status"] = "error"
                for case in selected.values():
                    if case["status"] == "passed":
                        case["status"] = "error"
                    case["errors"].extend(errors or [f"Playwright exited {code} ({status})"])
            fallback_shot = None
            if args.platform == "desktop":
                needs_fallback = any(
                    case["status"] in ("failed", "error")
                    and not any(a["mime"] == "image/png" for t in grouped[file] for a in t["attachments"])
                    for file, case in selected.items()
                )
                if needs_fallback:
                    fallback_shot = capture_desktop_screenshot(Path(tmp) / "desktop-failure.png")
            for file, case in selected.items():
                attachments = [a for t in grouped[file] for a in t["attachments"]]
                if (
                    fallback_shot is not None
                    and case["status"] in ("failed", "error")
                    and not any(a["mime"] == "image/png" for a in attachments)
                ):
                    attachments.append(dict(name="desktop-failure.png", mime="image/png", path=str(fallback_shot)))
                collect(case, attachments, project, args.upload_url, args.upload_token, control)
