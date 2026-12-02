---
name: mino
description: Route explicit Mino QA requests to case analysis, test-script authoring, execution, and Scout evidence. Do not activate business testing for product development, code review, unit tests, deployment, operations, or ordinary conversation. Mino control-plane work uses MCP; local Scout management uses its CLI.
---

# Mino: progressive entry

English is the maintained agent entry; [中文参考](SKILL-zh.md) is not an additional skill. Reply in the user's language; preserve source text and API literals.

## Route only the current request

Activate business testing only for explicit case design/analysis, Scout test-script authoring/execution, or target UI assertions/evidence. Product development, repository checks, deployment, operations, and ordinary conversation do not create a test board. Read-only control-plane diagnosis uses MCP without a business workflow. A new user request takes precedence over an unfinished task; never auto-resume it. Installed hooks detach the previous turn on each message. Explicit same-task activation restores its saved workflow/profile; a new testing task must bind its own workflow and explicit profile. Detachment is not server cancellation or resource release. For mixed requests, activate only around QA activities and deactivate before returning to development.

Manual cases completed does not mean scripts implemented. Completing requested testing from clearly supplied manual cases includes missing-script implementation as necessary preparation unless explicitly forbidden or restricted to a specified fixed script/revision; do not ask again for authoring authorization. Missing bindings do not prove missing scripts: recover only the original bounded work package and authorized script mappings. Execute-only requires requested reuse/execution of implemented scripts; authorized missing-script authoring uses write-test-cases with the locked source/scope unchanged. An explicit human mode correction uses audited `agent_task_reconfigure`, not a new task/workflow or merely a local profile switch; use `agent_task_unlink` only for proven wrong associations. Follow [asset classification and same-task correction](references/guide-reuse-the-correct-task-phases.md), then activate the verified corrected profile. Ordinary same-mode resume retains its profile and all unknown-write recovery IDs.

## Bind this turn before execution

Installed hooks are not an active testing binding. `UserPromptSubmit` supplies the real client `session_id` even for a fresh inactive turn, without starting QA. Once the current request is explicitly classified and its workflow is verified, run `install_codex_guard.py --activate-session <real-session-id> --workflow-id <verified-workflow-id> --profile testing|execute-only` (and original `--task-id` when known). Confirm the returned session/profile; never invent an ID or treat a read-only MCP response as activation. On same-task resume use the original binding/profile and fetch its bounded execution/work_package checkpoint; do not repeat preflight or initialization. Without a real ID or running trusted hooks, say interception is unverified and still follow the execution contract.

A promise such as “I will continue/check/run” is commentary, never an unfinished-task final answer. Execute the next action while actionable work remains. On a real blocker or bounded budget exit, give an evidenced **non-final checkpoint**: actual executed/writeback results, remaining work, concrete stop reason and original recovery IDs/unblock condition. No evidence means not verified. The Stop hook requires an identity/fact-bound visible `mino_checkpoint` receipt; a sent instruction is not acknowledgment. Follow its exact receipt schema and fill the factual summary. Two failed corrections yield a visible `unconfirmed` handoff without delivery/PASS or further business actions, not an infinite loop.

## Read progressively

1. On the first explicit QA task in a session, read [startup preflight](references/guide-first-mino-workflow-in-a-new-session.md); run its read-only checks once. Ask before installing/updating skills, Scout, routing, or hooks. Do not treat unknown as current.
2. Read `agent_guide` once in brief mode. When the deployed schema supports sections/topics, fetch only the current stage or extension topic; otherwise use the available brief contract. Do not load the full guide or all skills.
3. If the deployed MCP exposes progressive discovery, `tool_search(query/group,limit=5)` returns an index. `tool_search(name=<one selected tool>)` returns its schema. Cache `schema_hash`, then `tool_invoke(name,arguments,schema_hash,agent_task_id)`. This is still Mino MCP and retains the original guards; old directly exposed tools remain callable. Do not enumerate all pages unless the user requests a catalog audit.
4. Multi-step QA: [startup gate](references/guide-test-board-startup-gate.md): start the real task, immediately show its startup_message/board_url, then declare delivery via event; reuse the original business task ID.
5. Load only the selected specialized skill: execute existing scripts → `run-test-cases`; author/repair → `write-test-cases`; source analysis → `analyze-test-case`; new brief → `brief-test`; case design → `design-test-cases`; checks → `check-test-cases`. New/changed source understanding → `product-context`; selected Feishu/Figma command knowledge → `tool-knowledge`. These source skills do not activate QA or reopen execute-only analysis. Configuration/onboarding/knowledge/update work uses its named skill, not every testing skill.

## Boundaries and evidence

Control-plane facts come from authenticated Mino MCP; local Scout lifecycle/checks use `mino-scout` CLI. Target UI observation/actions must execute on Scout via `debug_case/debug_case_execute` or formal `case_run`, not silent Computer Use/Playwright/adb substitutes. Exceptions require explicit user tool choice or a checked and explained unavailability.

Nexus is cloud-only at `https://nexus.minocc.top/mcp`. Never discover facts/tokens from local Nexus state, Codex auth/history, keychains, browser stores, environment dumps, private hosts, or development ports. On auth failure report the error and use onboarding OAuth repair. Feishu source cases use MCP `cli_query(plugin=feishu)`, not visible fragments. Never invent accounts, OTPs, source scope, or evidence.

Execute-only reuses locked workflow/source/revision and existing request/task/attempt recovery IDs; an authorized new formal rerun gets its own attempt; do not reread/init/design. New full-set work locks the machine-read source IDs; file counts are not coverage. Only sealed original Scout assertions prove PASS; acceptance, gestures, static checks, partial coverage, and heartbeats do not.

## Context and continuation

Start with task summary, wait by the returned version, fetch filtered pages only after changes, and inspect original evidence only when needed. No-change waits do not justify another workflow/source/guide read. Use batch summaries, actionable findings, and report links alongside required immediate formal receipts, deduplicated by receipt_id. A testing_plan board does not replace those receipts. Never dispatch truncated manifests or replay unknown writes. Honor rate-limit hints.

Hooks unwrap `tool_invoke` to apply the same execute-only protections. Continuation has independent call/text/time budgets; text characters are not billed tokens. Budget exhaustion keeps the workflow and requires a non-final checkpoint, never PASS/completed. Only an explicit human resume resets the budget. Hooks cannot silently wake an external client.

Read [turn-scoped guard](references/guide-persistent-routing-and-optional-turn-scoped-guard.md) only when installing/activating/repairing hooks; [delivery and Git](references/delivery-and-git.md) when editing/publishing scripts; [assets](references/test-assets.md) for a concrete data gap; [workflow ledger](references/workflow-ledger.md) for investigation budgets. Do not preload these references.

Session preflight uses `check_updates.py --json --session-id <real-client-session-id>`. The completed result persists independently of turn activation and context compaction. No session ID means a standalone uncached diagnostic, not a QA startup. `--refresh` is only for explicit maintenance; local skill-version/Scout-binary changes invalidate the cached preflight automatically. A cached `checked_at` is the original observation time, not a new network verification. Completed brief/full guide sections and normalized tool-schema queries are reused through hook receipts in both QA profiles; errors and incomplete checks remain retryable.
