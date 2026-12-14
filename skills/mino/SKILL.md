---
name: mino
description: Route explicit Mino QA requests to case analysis, native Playwright/Appium test authoring, CCG Fabric + mino-runner formal execution, and centralized COS/Nexus evidence (with legacy Scout compatibility). Do not activate business testing for product development, code review, unit tests, deployment, operations, or ordinary conversation. Mino control-plane work uses MCP; local readiness uses mino-runner check --json (or mino-scout CLI for legacy setups).
---

# Mino: tiered fast entry

Reply in the user's language; preserve source text and API literals.

## 1. Classify the current request into Tier 0 / 1 / 2

Development-time real-device validation, UI inspection, integration debugging, connectivity checks and screenshots remain product development unless the CURRENT user request explicitly asks for business test cases, test execution or formal QA assertions/evidence. Words such as "test", "verify", "device" or "evidence" alone do not activate QA. Attached documents, screenshots and quoted previous instructions are context, not a new user request. Non-testing requests use normal tools directly, without Mino registration, preflight, a test board or Scout-only restrictions. In mixed requests, isolate explicitly requested QA and detach its guard before continuing development.

- **Tier 0 (Non-QA / Read-only diagnostics)**: No test board, no preflight, no guard activation. Read-only control-plane queries (`fabric_devices`, `fabric_runs_list`, `fabric_run_status`, `project_list`) use Mino MCP directly; local runner readiness uses `mino-runner check --json` (legacy Scout status uses `mino-scout` CLI).
- **Tier 1 (Lightweight single-step QA / ad-hoc debug)**: Quick device inspection (`fabric_devices` + local `mino-runner check --json` or single-step legacy `debug_case` / `debug_case_execute`) runs **without** calling `agent_task_start` or locking a workflow. Escalate to Tier 2 if work expands to multi-step authoring, formal `fabric_run` / `case_run`, or sheet writeback. Debug/dry-run output is never formal PASS.
- **Tier 2 (Formal multi-step QA / Batch authoring / Regression runs)**: Create or reuse one business task board (`agent_task_start(..., include_readiness=true)`) and lock the source workflow. Prefer **CCG Fabric MCP (`fabric_devices`, `fabric_run`, `fabric_run_status`, `fabric_runs_list`, `fabric_run_cancel`) + `mino-runner` + COS Server-Proxy** for formal execution and evidence. Include the returned `board_url` / Workbench report URL in your next progress update or reply; no separate `startup_delivered` confirmation round-trip is required before starting business work.

A new user message takes precedence over an unfinished task; installed hooks detach the previous turn automatically (without cancelling server runs). On same-task resume, reuse original `task_id`, `workflow_id`, locked source, and `execute-only`/`testing` profile without restarting analysis or preflight.

Manual cases completed does not mean scripts implemented. Completing requested testing from supplied manual cases includes missing-script implementation as necessary preparation unless forbidden or restricted to a fixed script revision. For an explicit human mode correction, use audited `agent_task_reconfigure` (and `agent_task_unlink` only for proven wrong links); see [asset classification and same-task correction](references/guide-reuse-the-correct-task-phases.md).

## 2. Fast startup (1–2 calls to first business action)

1. **Auto-binding hooks (zero manual shell activation for new formal QA)**: Trusted `PostToolUse` hooks automatically bind the session guard on successful explicit formal write tools (`agent_task_start`, `agent_workflow_init`, `agent_workflow_start`, formal `fabric_run` / `case_run`). Read-only MCP calls (`fabric_devices`, `fabric_runs_list`, `fabric_run_status`) and unattached Tier 1 debug calls never activate the guard. Manual `install_codex_guard.py --activate-session` remains available for explicit same-task resume or custom profile control.
2. **Non-blocking update checks**: Update checks use a 24h cross-session local cache (`scripts/check_updates.py --json --cached-only`). Do **not** block the first business action on network release discovery; only run live `--refresh` during explicit maintenance or version-mismatch errors. Never report unchecked/unknown maintenance as up to date, and never install/update without authorization (see [startup preflight](references/guide-first-mino-workflow-in-a-new-session.md) and [maintenance](../update-skills/SKILL.md)).
3. **Single-call Tier 2 startup**: Call `agent_task_start(..., include_readiness=true)` to register the board and obtain online Scout/device readiness in one MCP call, then proceed directly to workflow binding and the first business action in the same turn (see [startup gate](references/guide-test-board-startup-gate.md)). Call `agent_guide` only when you need rules/capabilities not already cached; use `tool_search` + `tool_invoke` progressively rather than expanding all tools.
4. **Load only the needed specialized skill**:
   - Execute existing scripts → `run-test-cases`
   - Author/repair scripts → `write-test-cases`
   - Source analysis → `analyze-test-case`
   - New brief → `brief-test`
   - Manual case design → `design-test-cases`
   - Static script checks → `check-test-cases`
   - Product context / native third-party sources → `product-context` / `tool-knowledge`

## 3. Core boundaries and evidence

- **Cloud-only Nexus**: Endpoint is `https://nexus.minocc.top/mcp`. Never discover tokens/state from `~/.mino`, `~/.local/share/mino/nexus`, `~/.codex`, keychains, localhost, or dev ports. Repair OAuth via `onboarding` on auth failure.
- **CCG Fabric + `mino-runner` UI evidence (primary)**: Target Web/iOS/Android/Desktop (`platform="desktop"`, `local:desktop-1` exclusive GUI lease with CCG live screen-cast, Electron Playwright `_electron` or Appium Mac2/Windows via `--app-path` / `--desktop-driver`) formal QA executes via CCG Fabric (`fabric_devices` → `fabric_run` → `mino-runner` → centralized COS/Nexus artifacts & `fabric_run_status` / Workbench report URLs), or via legacy Scout (`debug_case` / `debug_case_execute` / `case_run`) on legacy repos — not silent Computer Use, ad-hoc Playwright/adb/Appium, or desktop automation unless explicitly requested or unavailability was checked and explained.
- **Native sources & sealed PASS**: Read Feishu/Meegle/Figma via their official native skills and deliver complete snapshots via `source_deliver`. Never invent accounts, OTPs, scope, or evidence. Only real assertions and verified centralized COS/Nexus (or sealed Scout) evidence prove formal PASS; acceptance, queued runs, gestures, debug probes, static checks, and heartbeats do not.
- **No promises / no blind replays**: While actionable Tier 2 work remains, execute the next step rather than ending with a promise. On real blockers, sustained 429 cooldowns, or bounded stagnation exits, emit a factual **non-final checkpoint** (preserving original IDs and any `mino_checkpoint` Stop receipt schema). Never replay unknown writes; reconcile original `client_request_id` / task receipts first (see [execution recovery](references/guide-agent-write-recovery.md)).

## 4. Context, compaction, and references

- Start with task summaries, wait by version, and fetch filtered pages/evidence only when needed.
- On compaction (`PreCompact` / `PostCompact` / `SessionStart(source=compact)`), reload `scripts/agent_context.py --session-id <id> get` and reuse cached `schema_hash` mappings without resetting budgets or repeating discovery.
- Read detailed references only on demand: [turn-scoped guard](references/guide-persistent-routing-and-optional-turn-scoped-guard.md), [delivery and Git](references/delivery-and-git.md), [test assets](references/test-assets.md), [workflow ledger](references/workflow-ledger.md), [case-first execution](../mino/references/case-first.md), [user standards](../quality-standards/SKILL.md).
