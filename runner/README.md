# mino-runner

A single invocation checks out one revision, runs selected Playwright specs, emits a
versioned result and removes the checkout. There is no daemon or run database.
The Python package uses only the Python 3.11+ standard library on POSIX systems.
Git, Node and npm must be on PATH. The project's locked dependencies supply
`@playwright/test`. Install the browsers or mobile drivers your project uses.
Run only trusted projects, since their tests execute with the runner's permissions
and share cached dependencies.

## Installation

```sh
curl -fsSL https://raw.githubusercontent.com/Cpc0101/mino/main/runner/install.sh | bash
```

Or install directly from this repository with `pipx`, `uv tool`, or `python3 -m pip install ./runner`.

## Usage

From the repository root, with the target project committed in Git:

```sh
export PYTHONPATH=runner
python3 -m mino_runner check --json
python3 -m mino_runner run --run-id example --repo "$PWD" --sha "$(git rev-parse HEAD)" \
  --platform web --cases SM-05,SM-06 --project-subdir native \
  --base-url http://127.0.0.1:8080 --result-out results/example.json
```

An installed package also exposes `mino-runner`. The check command reports paths
and versions for node, npm, npx, git, appium, adb and xcrun, plus available iOS
simulators from `xcrun simctl list devices available -j` when xcrun is present,
and a `desktop` summary (host OS, GUI availability, available drivers `electron`
/ `mac2` / `windows` / `none`, and screenshot tool). It checks browser
directory names in `PLAYWRIGHT_BROWSERS_PATH`, `~/Library/Caches/ms-playwright`
and `~/.cache/ms-playwright`. Top-level `ready` covers Git, Node and npm.
Platform estimates also check browser, desktop GUI, or mobile tooling availability. These
probes do not launch a browser or validate a connected device.

Run requires `--run-id`, `--repo` (URL or local path), `--sha` (40 hex digits),
`--platform` (web, ios, android, or desktop) and `--cases` (comma-separated IDs).
Whitespace and empty entries are removed and duplicate IDs run once.
The project defaults to `native`. Each ID must match exactly one
`<id>.spec.ts` at the project root or anywhere below its `tests/` directory.

| Option | Behavior |
| --- | --- |
| `--base-url` | Sets `BASE_URL` |
| `--bundle-id` | Sets `APP_BUNDLE_ID` and the corresponding mobile/desktop capability (`MINO_BUNDLE_ID` on desktop) |
| `--app-path` | Desktop target application path, `.app` bundle, executable, or bundle ID (`MINO_APP_PATH`, `MINO_DESKTOP_APP`) |
| `--desktop-driver` | Desktop driver selection: `auto` (default), `electron`, `mac2`, `windows`, or `none` |
| `--device-sn` | Normalizes Fabric `<node_id>:` prefixes (preserving raw UDIDs and `host:port` ADB TCP serials) and sets `DEVICE_SN`, `MINO_DEVICE_SN`, `APPIUM_UDID`, and `IOS_UDID`/`SIMULATOR_UDID` or `ANDROID_SERIAL`; defaults to `FABRIC_DEVICE_SN`, `MINO_DEVICE_SN`, `IOS_UDID`, `SIMULATOR_UDID`, `ANDROID_SERIAL`, then `ADB_SERIAL` |
| `--upload-url`, `--upload-token` | Default to `MINO_UPLOAD_URL`, `MINO_UPLOAD_TOKEN` |
| `--runtime-url` | Run-scoped Nexus Runtime API base URL (defaults to `MINO_RUNTIME_URL`, or auto-derived from `--upload-url` by replacing a trailing `/artifacts` with `/runtime`) |
| `--cache-dir` | Defaults to `~/.cache/mino-runner` |
| `--timeout` | Positive seconds for the run, default 600. Blocking I/O and cleanup can delay return |
| `--result-out` | Also write indented JSON, creating parent directories |
| `--playwright-cmd` | Shell-split executable and arguments replacing `node <cached node_modules>/@playwright/test/cli.js`. No shell is started |

## Desktop Automation

Run Electron or native macOS/Windows desktop specs with `--platform desktop`:

```sh
python3 -m mino_runner run --run-id desk-01 --repo "$PWD" --sha "$(git rev-parse HEAD)" \
  --platform desktop --app-path /Applications/MyApp.app --desktop-driver auto \
  --cases DESK-01 --result-out results/desk-01.json
```

Driver resolution (`--desktop-driver`):
- `auto` (default): selects `mac2` on macOS when `appium-mac2-driver` is installed and `--app-path` is a reverse-DNS bundle ID (`com.foo.bar`) or native `.app` bundle (not Electron), `windows` on Windows when `appium-windows-driver` / `appium-novawindows-driver` is installed and `--app-path` is provided, and otherwise defaults to `electron`.
- `electron` / `none`: zero-overhead session passing `MINO_PLATFORM=desktop`, `MINO_DESKTOP_OS`, `MINO_DESKTOP_DRIVER`, `MINO_DESKTOP_APP`, `MINO_APP_PATH`, `MINO_BUNDLE_ID`, and `MINO_DEVICE_SN` directly to Playwright `_electron.launch(...)` or native OS scripts without starting Appium.
- `mac2` / `windows`: starts an isolated local Appium server on a free port (or uses `APPIUM_URL`), opens a `Mac2` (`appium:bundleId` / `appium:appPath`) or `Windows` (`appium:app`) W3C session, exposes `APPIUM_SESSION_URL`, and cleans up the session and server on exit.

On desktop runs, if any failed or errored case has no `image/png` attachment after execution, `mino-runner` captures a best-effort native OS desktop screenshot (`screencapture` on macOS, PowerShell on Windows, `scrot`/`import`/`gnome-screenshot` on Linux) and attaches it as `desktop-failure.png` before uploading artifacts.

## Execution

The cache holds bare mirrors at `repos/<sha256(repo)>.git` and dependencies at
`deps/<sha256(package-lock.json)>/node_modules`. Separate file locks serialize
each mirror update and lockfile install. Missing revisions are fetched on demand.
A detached checkout links to the dependency directory. A miss runs
`npm ci --ignore-scripts --no-audit --no-fund` with both manifests in staging,
then publishes the directory by atomic rename. Use separate caches for
incompatible Node versions or architectures. The runner replaces any existing
`node_modules` in the checkout. It keeps up to `MINO_RUNNER_MAX_DEP_CACHES`
dependency installs (default 8), pruning the least recently used first.
Active installs stay locked and may temporarily exceed the limit.

For iOS and Android, the runner uses `APPIUM_URL` if set. Otherwise it starts
Appium on a dynamically chosen port and polls `/status`. It creates one W3C
session with XCUITest or UiAutomator2 and sets `APPIUM_SESSION_URL`. Cleanup
attempts DELETE on the session and stops any server the runner started.
Each session gets a separate driver port. iOS sessions also get a temporary
derived data directory. Local startup errors include up to 500 bytes of stderr.
SIGTERM, SIGINT and timeouts terminate active child process groups with TERM
and escalate to KILL after a short grace period.

Playwright receives `CI=1`, `MINO_RUN_ID`, `MINO_PLATFORM`, `MINO_RECEIPT_PATH`
and the configured target variables. Inherited variables are limited to paths,
locale, TLS certificates and proxy settings.
The runner appends `test <specs...> --workers=1 --retries=0 --trace=retain-on-failure
--forbid-only --reporter=<temporary.cjs>`. The reporter records each test's file,
status, duration, nested expect steps, errors and supported attachments.
A missing or malformed receipt, or no matching tests, gives a case error.
Any failure or timed-out test fails the case. Interrupted tests give an error.
A skip prevents a pass even when other tests in the case passed.

### Runtime Config & `@mino/test` Integration

When `--runtime-url` is provided (or auto-derived from an `--upload-url` ending
in `/artifacts` -> `/runtime`) together with `--upload-token`, `mino-runner`
stages a temporary `0600` JSON file (`runtime.json`) containing `url`, `token`,
`run_id`, `platform`, and `base_url`. Child test processes receive
`MINO_RUNTIME_FILE` and `MINO_RUNTIME_URL` in their environment, while the
bearer token is never placed in OS environment variables. The `@mino/test` SDK
automatically reads `MINO_RUNTIME_FILE` to lease/release pool accounts, resolve
OTP codes, and restore/save encrypted web auth snapshots. For local runs, a
pre-configured `MINO_RUNTIME_FILE` / `MINO_RUNTIME_URL` is forwarded through
the runner's environment allowlist.

## Artifacts and results

PNG, ZIP, JSON and HTML attachments are hashed with SHA-256. In local mode
the runner leaves copies in the system temporary directory for the caller to
remove. Metadata contains `name`, `mime`, `sha256`, `size` and `path`.

With an upload URL, the runner POSTs metadata and `case_id` to `<upload-url>/presign`.
For `presigned_put`, it streams the file directly to S3/COS without a temporary
copy or Mino token, then POSTs `{}` to the commit URL. For `multipart`, it sends
`case_id`, `name`, `mime`, `sha256` and a binary `file` to the supplied or original
upload URL. A 404 or 405 from presign also uses the original multipart endpoint.
Only Mino requests use the configured Bearer token.

The runner verifies the returned SHA-256 and size.
The JSON response must have `ok: true` and a `data` object with `artifact_id`,
`name`, `mime`, `sha256`, `size` and `url`. Upload problems populate
`upload_errors` independently of the test verdict.

With uploads enabled, the runner also attempts to upload the complete compact
result as `_runner_result.json` under case ID `_run` unless cancelled. Receipt
upload failures go to stderr and leave the result unchanged.

Stdout includes one line beginning with `MINO_RUNNER_RESULT_JSON:` immediately
followed by compact JSON. This example shows the same object formatted for reading.

```json
{
  "schema_version": 1,
  "run_id": "example",
  "revision": "0123456789abcdef0123456789abcdef01234567",
  "lock_sha256": "44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a",
  "platform": "web",
  "framework_status": "completed",
  "summary": {"total": 1, "passed": 1, "failed": 0, "skipped": 0, "error": 0},
  "cases": [{
    "case_id": "SM-05", "status": "passed", "duration_ms": 42,
    "assertions": [{"title": "expect.toBeVisible", "passed": true, "line": 9, "error": null}],
    "errors": [], "artifacts": [], "upload_errors": []
  }]
}
```

Framework status is `completed`, `error`, `cancelled` or `timed_out`.
The lock digest is empty if setup failed before hashing. Case statuses match the
four summary counters. Run exits 0 only for a completed run with every case
passed, and 1 otherwise. Check exits 0 when it produces its report. Invalid
arguments exit 2 before execution.

## Tests

Run `PYTHONPATH=runner python3 -m unittest discover -s runner/tests -v` from
the repository root. Tests use local Git fixtures and fake tools. Node runs the
reporter and environment tests when available. If TCP binding is prohibited, HTTP tests use
socket pairs and port allocation is checked with a mock socket.
