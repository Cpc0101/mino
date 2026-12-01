---
name: overview
description: Explain Mino architecture and the responsibilities of Scout, Nexus, Workbench, and the Agent, including MCP versus mino-scout CLI. Use for product questions or tool-boundary clarification; explanation alone does not activate testing.
---

# Mino overview

[中文翻译](SKILL-zh.md). Mino converts existing manual cases into reliable, reusable automation with source/evidence traceability. Classify current intent through [mino](../mino/SKILL.md); product development/questions do not start a testing workflow.

| Component | Role | Responsibilities | Not responsible for |
|---|---|---|---|
| Nexus | Cloud service (`https://nexus.minocc.top`) | Project/app/requirement metadata, account pool, leases, dispatch, status indexes, forwarding record reads | Editing scripts, Git checkout, device control, permanent full screenshot/event storage |
| Scout | Executor (`mino-scout`) | Connects to Nexus, checks out formal revisions, isolated processes/device actions/assertions/screenshots, durable task records and reconnect summaries | Expanding scope or choosing next business cases |
| Workbench | Web app (`https://workbench.minocc.top`) | Reads Nexus task indexes/original Scout details; shows source/actions/assertions/evidence | Executing or replacing original evidence storage |
| Agent | Conversation side | Brief → source analysis/locking → local debug → pages/flows/scripts → checks → fixed-revision formal execution | Unrequested remote repositories, guessed environments/locators, collection-as-PASS |

Scout state is under `~/.mino/`; it connects outbound and opens no listening port. This is not permission to discover local Nexus/auth data.

## MCP versus CLI

| Work | Route |
|---|---|
| Nexus control plane | Mino MCP: project_list/create/script_repo_set, repo_apps_sync/get, scout_install_token, device tools, debug_case/execute, case_run, task_get, channel installers |
| Local Scout lifecycle/status/probes/static checks | `mino-scout` CLI, using installed --help |
| Local file editing/commit/push | Local Git/workspace; MCP does not edit repositories |

Cloud orchestration uses MCP; local readiness/script quality uses CLI. Neither replaces the other.

## Shared constraints, scoped to actual work

- Explicit Mino target QA uses scripts → debug_case_execute/case_run → Scout, not silent Computer Use/browser/Playwright/adb/Appium/WDA substitution. Exceptions require an explicit tool request or checked unavailability plus explanation. First testing session uses preflight/routing checks/agent_guide; installation/persistent config needs consent. Skill guidance, persistent routing, and administrator tool removal are distinct.
- Read relevant skills; do not guess app package/URL/repository/environment. Repair internal schema/mapping errors yourself; ask about real missing business choices.
- Briefly announce major test steps and report factual outcomes; do not silently chain business actions.
- Do not `gh repo create` or initialize/push a new remote unless explicitly requested. Use the supplied/authorized repository.
- `app_create` alone is not complete application configuration; see onboarding/repo-config.
- Missing/erroring MCP tools require concrete tool/step reporting, not Workbench/browser/manual HTTP substitutes.
- System mutations/install/channel installation/push/formal execution require matching user intent; Scout installation additionally requires consent to execute the installer.
- Credentials/one-time tokens never enter replies/logs/memory/commits.
- Test-script push requires `mino-scout check --require-cases .` at repository root, no unresolved actionable finding, plus necessary dynamic locator/assertion/evidence verification. Repository development checks do not create business testing.

## One testing flow

1. Prepare project/script-repository binding/apps using onboarding/repo-config.
2. Local debug_case observes and validates pages/flows incrementally against the authoring workspace, retaining state.
3. Static checks, selective commit/fixed SHA, and explicit debug closeout.
4. Synchronize changed config.yaml application identities with repo_apps_sync.
5. case_run dispatches fixed Git revision/device/task/session/attempt via Nexus.
6. Scout durably accepts, executes asynchronously, retains full local records, and syncs ACKed summaries.
7. Agent/Workbench read original Scout records through Nexus. Distinguish collection, static check, path execution, and expectation verification.

Authoring and formal workspaces are separate. Formal source/output/evidence persists by task/attempt; source is not deleted after completion. Remote Scout is formal-only. Offline details are unavailable, not live proof from a last-known Nexus status. Cancellation/reconnect/retry must not replay unknown writes.

## Skills

Use overview for architecture; onboarding for registration/OAuth/Scout/project/binding; repo-config for config/pages/apps; brief-test for testing scope/environment/matrices; analyze-test-case for manual source; design-test-cases for case design; write-test-cases for scripts; check-test-cases for static checks; run-test-cases for execution/evidence; retain-test-knowledge for reviewed reuse; update-skills for skill updates.

Scout install: MCP scout_install_token only after consent → matching local installer. Details belong to onboarding gate 3.
