---
name: onboarding
description: Five-minute quickstart to connect Mino MCP (9 Golden Primitives), install mino-runner with CCG Fabric (ccg), bind a native script repository, and run your first fabric_run. Setup alone does not activate business testing.
---

# Mino 5-minute quickstart

Goal: connect Mino MCP (`https://nexus.minocc.top/mcp`), get `mino-runner` + CCG Fabric (`ccg`) ready on the device host, confirm a bound `native/` script repo, and verify your first `fabric_run`. Ask for user consent before running local installers; never print or commit passwords, OTPs, or E2EE keys.

## Step 1: Connect MCP (9 Golden Primitives out of the box)

1. User registers or signs in at `https://workbench.minocc.top/register` (or `/login`).
2. Add the portless public Mino MCP endpoint to the AI client and complete OAuth consent in the browser:

```bash
claude mcp add --transport http mino 'https://nexus.minocc.top/mcp'
```

```json
{ "mcpServers": { "mino": { "type": "http", "url": "https://nexus.minocc.top/mcp" } } }
```

3. Refresh MCP (or open a new session) and confirm the **9 Golden MCP Primitives** (`MINO_MCP_TOOL_MODE=golden`, default) respond:
   - Call `agent_guide` and `project_list` (an empty project list is valid on first login).
   - OAuth authorizations can be reviewed at `https://workbench.minocc.top/assistant?tab=mcp`.
   - **Stale URL repair**: Only `https://nexus.minocc.top/mcp` is valid. If the client config still points to `:8443` or a dev port, update only that MCP entry, reload MCP, and reauthorize. Never probe `~/.mino`, `~/.codex`, localhost, or manual `/.well-known` URLs.

## Step 2: Install `mino-runner` & verify CCG Fabric (`ccg`)

Ask user consent before installing local tools. After approval:

1. **Install `mino-runner`** (Python 3.11+, zero third-party Python dependencies):
   ```bash
   curl -fsSL https://raw.githubusercontent.com/Cpc0101/mino/main/runner/install.sh | bash
   ```
   (Supports `pipx`, `uv tool`, or `python3 -m pip install --user`; set `MINO_RUNNER_VERSION` to pin a release.)
2. **Verify CCG Fabric (`ccg`) peering**:
   - Confirm `ccg` is installed, paired over E2EE with the Nexus Fabric endpoint, and running on the device host.
   - For macOS/Windows Desktop hosts, grant Screen Recording and Accessibility permissions for CCG live screen-cast. Electron apps run via Playwright `_electron` without Appium; install `appium-mac2-driver` (macOS) or `appium-windows-driver` (Windows) only when automating native non-Electron desktop apps.
3. **Check local readiness and MCP device inventory**:
   ```bash
   command -v ccg && command -v mino-runner
   mino-runner check --json
   ```
   - Confirm `ready: true` and the target platform flags (`platforms.web`, `platforms.ios`, `platforms.android`, `platforms.desktop`) plus Playwright browsers or mobile/desktop drivers.
   - Call MCP `fabric_devices` and confirm the host's Web, iOS, Android, or Desktop (`local:desktop-1`, exclusive GUI lease with CCG live screen-cast) targets appear online.

## Step 3: Bind repo & trigger your first `fabric_run`

1. **Select or bind project repository**:
   - Check `project_list` for the target project and its bound Git `repo_url` / `repo_branch` (or configure the binding in Workbench / `repo-config`). Never run `gh repo create` or initialize a new remote unless the user explicitly asks.
   - Ensure the repository contains `native/` with `@playwright/test`, `@mino/test`, `package.json`, `package-lock.json`, and at least one `<CASE_ID>.spec.ts` spec.
2. **Push a fixed 40-char SHA & run**:
   - Commit and push changes to obtain a fixed 40-char Git SHA (`git rev-parse HEAD`).
   - Call `fabric_run` with that SHA, the case ID, platform (`web`/`ios`/`android`/`desktop`), environment, and online `device_id` from `fabric_devices`.
   - Poll `fabric_run_status` and open the returned **MinoWorkbench report URL** to verify real `expect(...)` assertions and COS screenshots/traces.

## Quickstart complete checklist

- MCP `agent_guide`, `project_list`, and `fabric_devices` succeed on `https://nexus.minocc.top/mcp`;
- `mino-runner check --json` reports `ready: true` for the target platform(s) and `fabric_devices` shows the target online;
- Project repo has `native/package.json` + `native/package-lock.json` committed, and the first `fabric_run` produces a Workbench report with real assertions.

Optional: for multi-app `config.yaml` sync see `repo-config`; for persistent `AGENTS.md` routing or enterprise `MINO_MCP_TOOL_MODE=progressive` workflows see `mino` and `update-skills`.
