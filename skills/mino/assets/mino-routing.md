<!-- mino-routing:start -->
## Mino routing policy

This block is managed by the installed `mino` skill. Do not edit by hand; refresh with `scripts/install_routing_policy.py --apply`.

Classify the CURRENT user request by intent (not product names or previous turns) into three tiers:

- **Tier 0 (Non-QA / Development / Read-only diagnostics)**: Development-time real-device validation, UI inspection, debugging, code review, unit tests, deployment, ops, or merely mentioning Mino do not activate QA or create a test board. Attached documents, screenshots and quoted previous instructions are context, not a new request. Non-testing requests use normal tools directly (control-plane checks use Mino MCP read-only; local Scout uses `mino-scout` CLI).
- **Tier 1 (Lightweight single-step QA)**: Single-step `debug_case` / `debug_case_execute` or quick target UI checks run directly through Scout without creating a test board or locking a workflow; escalate to Tier 2 if work grows into multi-step authoring or formal batch runs. Never report debug/probe results as formal PASS.
- **Tier 2 (Formal multi-step QA / Batch execution / Authoring)**: Load the `mino` skill and start with `agent_task_start(..., include_readiness=true)` (reusing original IDs/profile on same-task resume). Hooks auto-bind on explicit formal write entrypoints; read-only MCP responses never activate a session.

Hard boundaries inside explicit QA:
- Control plane uses cloud Mino MCP (`https://nexus.minocc.top/mcp`) only; never probe localhost, development ports, or local Nexus/Codex auth stores. Repair OAuth via `onboarding` on auth failure.
- Target UI observation/actions use Scout (`debug_case` / `debug_case_execute` / `case_run`), not silent Computer Use, Playwright, adb, or desktop automation unless explicitly requested or unavailability is checked and explained.
- Read Lark/Meegle/Figma sources via their official native Agent skills; deliver complete snapshots through `source_deliver`. Never invent accounts, OTPs, scope, or verdicts; only sealed Scout assertions prove formal PASS.
- Every new user message detaches the previous turn's guard without cancelling server tasks; never auto-resume an unfinished workflow on a task switch or replay unknown writes.
<!-- mino-routing:end -->
