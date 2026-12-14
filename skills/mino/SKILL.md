---
name: mino
description: Fast Golden Path entry for explicit Mino QA using 9 Golden MCP Primitives, CCG Fabric + stateless mino-runner, @mino/test SDK, and centralized COS evidence. Do not activate business testing for product development, code review, unit tests, deployment, or ordinary conversation.
---

# Mino: Golden Path QA entry

Reply in the user's language; preserve original case IDs, UI literals, and API names.

## 1. Intent boundary (zero friction for non-QA)

Development-time real-device validation, UI inspection, integration debugging, connectivity checks, and screenshots remain product development unless the CURRENT request explicitly asks for business test cases, test execution, or formal QA assertions/evidence. Attached documents, screenshots and quoted previous instructions are context, not a new test request. Non-testing requests use normal tools directly with no preflight, task board, or QA guard.

For explicit testing, call Mino's **9 Golden MCP Primitives** directly (`MINO_MCP_TOOL_MODE=golden`, the default) — no mandatory `agent_task_start`, `agent_workflow_init`, `tool_search`, or local hook rituals.

## 2. The 9 Golden MCP Primitives

| Tool | Purpose |
|---|---|
| `agent_guide` | Server rules, capabilities, and active MCP mode on demand |
| `project_list` | List bound projects, script repo URLs, branches, and environments |
| `fabric_devices` | Inspect online CCG Fabric targets (Web, iOS, Android, Desktop `local:desktop-1`) |
| `fabric_run` | Dispatch a formal `mino-runner` run at a fixed 40-char Git SHA |
| `fabric_run_status` | Poll status, real `expect(...)` assertions, COS artifacts, and Workbench report URL |
| `fabric_runs_list` | List recent or in-flight runs to recover before redispatching |
| `fabric_run_cancel` | Cancel an in-flight run on explicit user request |
| `resource_account_list` | Inspect Nexus test accounts, roles, and leases (never hardcode secrets in Git) |
| `resource_account_otp` | Fetch OTP/TOTP verification codes for a leased Nexus test account |

## 3. Three-step Golden Loop

1. **Check targets**: Call `project_list` and `fabric_devices` via MCP (`https://nexus.minocc.top/mcp`), and run `mino-runner check --json` locally when validating a host or repo.
2. **Author & freeze**: Write 1:1 native Playwright/Appium specs under `native/<CASE_ID>.spec.ts` (with `package.json` + `package-lock.json`) using `@mino/test` (`mino.auth(page, { role, login })`, `mino.account`, `mino.otp`, `mino.markTainted`, `mino.release`). Push a fixed 40-char Git SHA. See `write-test-cases` and `check-test-cases`.
3. **Run & verify (Honest PASS)**: Check `fabric_runs_list` if resuming, call `fabric_run` (for Desktop `platform="desktop"`, target `local:desktop-1` with CCG live screen-cast and `--app-path` / `--desktop-driver` for Electron `_electron` or Appium Mac2/Windows), then inspect `fabric_run_status`. Only `framework_status == "completed"` with real `expect(...)` assertions and verified COS evidence proves PASS — never queued/accepted status, gestures, or local dry-runs. See `run-test-cases`.

## 4. Boundaries & optional enterprise mode

- **Cloud-only Nexus**: Endpoint is `https://nexus.minocc.top/mcp`. Never read `~/.mino`, `~/.codex`, keychains, localhost, or dev ports; repair OAuth via `onboarding`.
- **No silent substitutes**: Formal UI QA runs via CCG Fabric + `mino-runner`, not silent Computer Use or ad-hoc Playwright/adb/Appium. Never invent accounts, OTPs, or evidence.
- **Core skills**: `onboarding` (5-min setup), `overview` (architecture), `repo-config` (`native/` & apps), `write-test-cases`, `check-test-cases`, `run-test-cases`.
- **Enterprise workflow mode (opt-in)**: Multi-source locking, Feishu/Meegle sheet writeback, quality baselines, and audited `agent_task_reconfigure` remain available under `MINO_MCP_TOOL_MODE=progressive` (or `full`) via `brief-test`, `analyze-test-case`, `design-test-cases`, `retain-test-knowledge`, and [task phase reuse](references/guide-reuse-the-correct-task-phases.md).
