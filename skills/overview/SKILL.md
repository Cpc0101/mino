---
name: overview
description: Explain Mino architecture and the responsibilities of CCG Fabric, mino-runner, Nexus, Workbench, and the Agent (plus legacy Scout compatibility). Use for product questions or tool-boundary clarification; explanation alone does not activate testing.
---

# Mino overview

Mino converts existing manual cases into reliable, reusable automation with source/evidence traceability. Classify current intent through [mino](../mino/SKILL.md); product development/questions do not start a testing workflow.

## Unified architecture (CCG Fabric + `mino-runner` + COS Server-Proxy)

| Component | Role | Responsibilities | Not responsible for |
|---|---|---|---|
| CCG Fabric (`ccg`) | Distributed device & execution plane | Hosts Web/iOS/Android/Desktop (`local:desktop-1`) targets across local/remote nodes, manages exclusive GUI/device leases and job execution, provides E2EE remote live screen-cast | Storing business metadata, choosing test cases, or authoring scripts |
| `mino-runner` | Stateless native Playwright/Appium CLI executor | Checks out one fixed Git revision, links cached `package-lock.json` deps, runs selected Web, Mobile, or Desktop (`--platform desktop`, Electron `_electron` / Appium Mac2 & Windows via `--app-path` & `--desktop-driver`) specs, emits `MINO_RUNNER_RESULT_JSON:` and uploads artifacts via presigned PUT or Nexus proxy | Running as a daemon, keeping a local run DB, or expanding business scope |
| MinoNexus | Cloud orchestration service (`https://nexus.minocc.top`) | Project/app/env/account metadata, leases, Fabric run orchestration (`fabric_*` MCP tools), centralized COS server-proxy artifact storage, and run/case status indexes | Editing scripts, direct device control, or inventing assertions |
| MinoWorkbench | Lightweight report & asset console (`https://workbench.minocc.top`) | Displays centralized run reports, per-case assertions, COS-backed screenshots/traces, and project/env/account assets | Executing tests or altering locked evidence |
| Agent | Conversation side | Brief → source analysis/locking → native Playwright/Appium authoring → `mino-runner check --json` → fixed-revision formal `fabric_run` → evidence-backed report | Unrequested remote repositories, guessed environments/locators, accepted-as-PASS |

> **Legacy compatibility (`mino-scout`)**: Existing legacy Python-script repositories may still run via `mino-scout` (`case_run` / `debug_case`). Scout state lives under `~/.mino/` and connects outbound without listening ports. New projects and migrations prefer **CCG Fabric + `mino-runner` + COS Server-Proxy**.

## MCP versus CLI

| Work | Route |
|---|---|
| Nexus + Fabric control plane (primary) | Mino MCP: `fabric_devices`, `fabric_run`, `fabric_run_status`, `fabric_runs_list`, `fabric_run_cancel`, `project_list/create/script_repo_set`, `repo_apps_sync/get`, resource/env/account tools |
| Local runner & device-host readiness | `mino-runner check --json` (Node/npm/git/Playwright browsers/`appium`/`adb`/`xcrun`/`simulators`/`desktop` GUI & drivers) and `ccg` CLI |
| Legacy Scout lifecycle/checks | `mino-scout` CLI (`status`, `probe`, `check`), plus legacy MCP `debug_case/execute`, `case_run`, `task_get`, `scout_install_token` |
| Local file editing/commit/push | Local Git/workspace; MCP does not edit repositories |

Cloud orchestration uses MCP; local readiness/script validation uses CLI. Neither replaces the other.

## Shared constraints, scoped to actual work

- Explicit Mino target QA uses formal Fabric runs (`fabric_run` → `mino-runner`) or legacy Scout (`debug_case_execute`/`case_run`), not silent ad-hoc Computer Use/browser/adb/Appium/WDA substitution. Exceptions require an explicit tool request or checked unavailability plus explanation. First testing session uses preflight/routing checks/`agent_guide`; installation/persistent config needs consent. Skill guidance, persistent routing, and administrator tool removal are distinct.
- Read relevant skills; do not guess app package/URL/repository/environment. Repair internal schema/mapping errors yourself; ask about real missing business choices.
- Briefly announce major test steps and report factual outcomes; do not silently chain business actions.
- Do not `gh repo create` or initialize/push a new remote unless explicitly requested. Use the supplied/authorized repository.
- `app_create` alone is not complete application configuration; see onboarding/repo-config.
- Missing/erroring MCP tools require concrete tool/step reporting, not Workbench/browser/manual HTTP substitutes.
- System mutations/install/channel installation/push/formal execution require matching user intent; local tool installation requires consent before running installers.
- Credentials/one-time tokens never enter replies/logs/memory/commits.
- Before formal execution, verify local readiness (`mino-runner check --json` for native Playwright/Appium repos; `mino-scout check --require-cases .` for legacy Python repos), fix unresolved actionable findings, and push a fixed 40-char Git SHA. Repository development checks do not create business testing.

## One testing flow

1. Prepare project/script-repository binding/environments/apps using `onboarding` and `repo-config`.
2. Verify device-host readiness (`mino-runner check --json`) and online Fabric inventory (`fabric_devices`).
3. Author native Playwright/Appium specs under `native/` (with `package.json` + `package-lock.json`) and verify deterministically before selective commit/push of a fixed 40-char SHA.
4. Dispatch formal execution via `fabric_run` with the fixed SHA, explicit case IDs, platform (`web`/`ios`/`android`/`desktop`), environment, and target device (e.g. `local:desktop-1` with exclusive GUI lease and CCG live screen-cast for Desktop runs).
5. CCG Fabric leases the device and invokes stateless `mino-runner`, which executes the selected specs, uploads screenshots/traces/receipts to centralized COS via Nexus presign/proxy, and returns `MINO_RUNNER_RESULT_JSON:`.
6. Agent inspects `fabric_run_status` (assertions, errors, centralized artifact URLs) and shares the Workbench report URL. Distinguish acceptance, static check, path execution, and expectation verification — only real assertions and verified evidence prove PASS.

Authoring and formal execution workspaces are separate (`mino-runner` checks out a disposable detached worktree per run and removes it on exit while artifacts persist centrally in COS/Nexus). Offline nodes or missing receipts never prove PASS. Cancellation/reconnect/retry must not replay unknown writes.

## Skills

Use `overview` for architecture; `onboarding` for registration/OAuth/CCG Fabric + `mino-runner` (or legacy Scout)/project/binding; `repo-config` for native `native/` layout, `config.yaml`, and apps; `brief-test` for testing scope/environment/matrices; `analyze-test-case` for manual source; `design-test-cases` for case design; `write-test-cases` for native Playwright/Appium (or legacy Scout) scripts; `check-test-cases` for static checks; `run-test-cases` for formal `fabric_run` (or legacy `case_run`) execution/evidence; `retain-test-knowledge` for reviewed reuse; `update-skills` for skill updates.
