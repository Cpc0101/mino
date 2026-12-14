---
name: overview
description: Explain Mino architecture and the responsibilities of the 9 Golden MCP Primitives, CCG Fabric, mino-runner, @mino/test SDK, MinoNexus, MinoWorkbench, and the Agent. Use for product questions or tool-boundary clarification; explanation alone does not activate testing.
---

# Mino overview

Mino is a deterministic cross-platform verification plane (Web, iOS, Android, Desktop) for AI Coding Agents. Classify current intent through [mino](../mino/SKILL.md); product development, code review, and architecture questions do not start a testing workflow.

## Architecture: 9 Golden Primitives + CCG Fabric + `mino-runner` + `@mino/test`

| Component | Role | Responsibilities | Not responsible for |
|---|---|---|---|
| **MinoNexus** | Cloud control plane (`https://nexus.minocc.top`) | Exposes **9 Golden MCP Primitives** by default (`MINO_MCP_TOOL_MODE=golden`; optional `progressive` / `full` for enterprise workflows), manages projects, environments, account pools/leases, OTPs, encrypted web auth snapshots, Fabric dispatch, and centralized COS server-proxy / presigned artifact storage | Editing Git repos, direct device control, or inventing assertions |
| **CCG Fabric (`ccg`)** | Distributed device & GUI plane | Hosts Web, iOS, Android, and Desktop (`local:desktop-1`) targets across local/remote nodes, enforces exclusive device/GUI leases, executes E2EE RPC jobs, and streams remote live screen-cast | Storing business metadata or authoring specs |
| **`mino-runner`** | Stateless native Playwright/Appium CLI executor | Checks out one fixed 40-char Git SHA, links cached `package-lock.json` deps, runs selected Web, Mobile, or Desktop (`--platform desktop`, Electron `_electron` or Appium Mac2/Windows via `--app-path` & `--desktop-driver`) specs, emits `MINO_RUNNER_RESULT_JSON:`, and uploads screenshots/traces/receipts to centralized COS | Running as a daemon, keeping a local run DB, or modifying business scope |
| **`mino-radar`** | Local zero-dependency Feishu/Lark watch & triage CLI | Runs 100% on the user's machine over official `lark-cli`, stores raw group chat messages in a local SQLite ledger, drops noise locally with zero cloud calls, triages delivery signals via CN/EN rules (with optional local OpenAI-compatible LLM fallback), and syncs only distilled Delivery Board updates or `POST /fabric/runs` triggers to MinoNexus | Streaming raw company chat logs to cloud MinoNexus or bypassing local confirmation rules |
| **`@mino/test` SDK** | 1-line Playwright test runtime SDK | Wraps `@playwright/test` with Nexus account leases (`mino.account`), encrypted web auth snapshot reuse (`mino.auth(page, { role, login })`), live OTP fetch (`mino.otp`), and account hygiene (`mino.markTainted`, `mino.release`) | Storing credentials in Git or bypassing Nexus leases |
| **MinoWorkbench** | Lightweight report & asset console (`https://workbench.minocc.top`) | Displays live run status, per-case `expect(...)` assertions, COS-backed screenshots/Playwright traces, and project/env/account assets | Executing tests or altering locked evidence |
| **Agent** | Coding & verification side | Inspects targets, writes 1:1 native Playwright/Appium specs with `@mino/test`, verifies locally with `mino-runner check --json`, pushes a fixed 40-char SHA, runs `fabric_run`, and reports evidence-backed verdicts | Creating unrequested remotes, guessing credentials/locators, or claiming queued runs as PASS |

## The 9 Golden MCP Primitives (`MINO_MCP_TOOL_MODE=golden`)

| Primitive | Category | Function |
|---|---|---|
| `agent_guide` | Discovery | Read server capabilities, rules, and active mode on demand |
| `project_list` | Control plane | Inspect projects, bound script repos, branches, and environments |
| `fabric_devices` | Execution | List online CCG Fabric Web/Mobile/Desktop targets and lease state |
| `fabric_run` | Execution | Dispatch a formal `mino-runner` run against a fixed 40-char Git SHA |
| `fabric_run_status` | Evidence | Read live/final status, per-case `expect(...)` assertions, COS artifacts, and Workbench report URL |
| `fabric_runs_list` | Recovery | Inspect recent or in-flight runs before redispatching |
| `fabric_run_cancel` | Control | Cancel an in-flight run on explicit user request |
| `resource_account_list` | Accounts | List project test accounts, roles, and lease status |
| `resource_account_otp` | Accounts | Retrieve OTP/TOTP codes for a leased Nexus account |

## MCP versus local CLI

| Task | Interface |
|---|---|
| Cloud control plane, device inventory, formal runs, accounts/OTP | Mino MCP (`https://nexus.minocc.top/mcp`) |
| Local host/driver readiness & pre-push dry-runs | `mino-runner check --json`, local `mino-runner run`, and `ccg` CLI |
| Local Feishu/Lark group chat monitoring & triage | `mino-radar init`, `mino-radar check --json`, `mino-radar watch`, `mino-radar inbox` / `approve` / `dismiss` |
| Editing specs, committing, pushing fixed 40-char SHAs | Local Git/workspace (MCP never edits repositories) |

## Golden execution flow

1. Check bound project and online targets (`project_list`, `fabric_devices`, local `mino-runner check --json`).
2. Author 1:1 native Playwright/Appium specs under `native/<CASE_ID>.spec.ts` using `@mino/test`, commit `package.json` + `package-lock.json`, and push a fixed 40-char Git SHA.
3. Dispatch `fabric_run` with the fixed SHA, explicit case IDs, platform (`web`/`ios`/`android`/`desktop`), environment, and target device (`local:desktop-1` with exclusive GUI lease and CCG live screen-cast for Desktop).
4. CCG Fabric leases the target and invokes stateless `mino-runner`, which runs the specs in a disposable detached worktree, uploads artifacts and `_runner_result.json` to centralized COS, and cleans up on exit.
5. Inspect `fabric_run_status` and share the MinoWorkbench report URL. Only a completed run with real `expect(...)` assertions and verified COS evidence proves PASS; accepted/queued status, dry-runs, and missing receipts never do.

## Core constraints

- Never read `~/.mino`, `~/.codex`, keychains, localhost, or dev ports for auth; use OAuth on `https://nexus.minocc.top/mcp`.
- Never hardcode or log credentials, OTPs, or E2EE keys; never `gh repo create` or run local installers without user consent.
- For explicit formal QA, run via CCG Fabric + `mino-runner` rather than silent ad-hoc Computer Use or local script substitutes.

## Skills map

- **Golden Path**: `mino` (entry) · `onboarding` (5-min setup) · `repo-config` (`native/` layout) · `write-test-cases` (Playwright/Appium + `@mino/test`) · `check-test-cases` (static/readiness checks) · `run-test-cases` (formal `fabric_run` + evidence)
- **Opt-in Enterprise (`MINO_MCP_TOOL_MODE=progressive`)**: `brief-test` · `analyze-test-case` · `design-test-cases` · `product-context` · `tool-knowledge` · `quality-standards` · `retain-test-knowledge` · `update-skills`
