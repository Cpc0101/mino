<!-- mino-routing:start -->
## Mino routing policy

This block is managed by the installed `mino` skill. Do not edit by hand; refresh with `scripts/install_routing_policy.py --apply`.

Classify the CURRENT user request by intent (not product names or previous turns) into three tiers:

- **Tier 0 (Non-QA / Development / Read-only diagnostics)**: Development-time real-device validation, UI inspection, debugging, code review, unit tests, deployment, ops, or merely mentioning Mino do not activate QA or create a test board. Attached documents, screenshots and quoted previous instructions are context, not a new request. Non-testing requests use normal tools directly (control-plane checks use Mino MCP read-only: `fabric_devices`, `fabric_runs_list`, `fabric_run_status`, `project_list`; local host readiness uses `mino-runner check --json`).
- **Tier 1 (Lightweight single-step QA / local dry-run)**: Quick target readiness checks (`fabric_devices` + `mino-runner check --json`) or a single-case local `mino-runner run` dry-run run without creating a test board or locking a workflow; escalate to Tier 2 if work grows into multi-step authoring, formal `fabric_run` execution, or sheet writeback. Never report dry-run or probe output as formal PASS.
- **Tier 2 (Formal multi-step QA / Batch execution / Authoring)**: Load the `mino` skill, start with `agent_task_start(..., include_readiness=true)` (reusing original IDs/profile on same-task resume), author native Playwright/Appium specs under `native/` (with `package.json` + `package-lock.json`), push a fixed 40-char Git SHA, and execute formally through **CCG Fabric MCP (`fabric_devices` → `fabric_run` → `fabric_run_status`) + `mino-runner` + COS Server-Proxy**. Hooks auto-bind on explicit formal write entrypoints; read-only MCP responses never activate a session.

Hard boundaries inside explicit QA:
- Control plane uses cloud Mino MCP (`https://nexus.minocc.top/mcp`) only; never probe localhost, development ports, or local Nexus/Codex auth stores. Repair OAuth via `onboarding` on auth failure.
- Target UI execution and evidence use **CCG Fabric (`fabric_devices`, `fabric_run`, `fabric_run_status`, `fabric_runs_list`, `fabric_run_cancel`) + `mino-runner`** (covering Web, iOS, Android, and Desktop `local:desktop-1` with exclusive GUI lease & CCG live screen-cast), not silent Computer Use, ad-hoc Playwright/adb/Appium, or desktop automation unless explicitly requested or unavailability is checked and explained. Do not fall back to retired `mino-scout` / `debug_case` / `case_run` workflows.
- Read Lark/Meegle/Figma sources via their official native Agent skills; deliver complete snapshots through `source_deliver`. Never invent accounts, OTPs, scope, or verdicts; only real assertions and verified centralized COS/Nexus evidence prove formal PASS.
- Every new user message detaches the previous turn's guard without cancelling server runs; never auto-resume an unfinished workflow on a task switch or replay unknown writes.
<!-- mino-routing:end -->
