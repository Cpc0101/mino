## Persistent routing and optional turn-scoped guard

[中文参考](guide-persistent-routing-and-optional-turn-scoped-guard-zh.md). English is the maintained agent reference.

Skill selection/MCP instructions, persistent `AGENTS.md`, known-tool hook interception, and administrator tool removal are different enforcement levels. Do not claim they are equivalent or that every client tool is disabled. Ordinary development and normal MCP are outside the test-only bypass guard.

Installing hooks does not activate testing. Only after explicit QA classification and with a real client session ID:

```bash
python3 "<mino-skill-dir>/scripts/install_codex_guard.py" --activate-session <session_id> --profile testing --workflow-id <workflow_id>
```

For locked, implemented execute-only work use `--profile execute-only`; it rejects source read/save/init/bootstrap/draft/plan and workflow_start analysis/authoring/case_design. Recover original bindings and prepare/execute/report; report missing bindings, not reconstructed scope. Do not apply this profile to authoring or to a new QA request without a matching source lock. For a human correction, [reconfigure the original task](guide-reuse-the-correct-task-phases.md); explicitly bind --task-id for same-task success-gated profile synchronization. Failed/read-only responses cannot relax execute-only or activate a session.

On each new message, the hook detaches the previous turn, preserving server status and recovery metadata. To resume the SAME task, `--activate-session <session_id>` restores its profile and workflow binding; omit neither deliberately when switching to a NEW task: pass its `--workflow-id` and explicit `--profile testing` or `execute-only`. Read-only MCP responses cannot activate testing, and responses for another bound workflow cannot replace it. Explicit `--deactivate-session <session_id>` also suppresses stale ledger continuation. Markers expire after at most 24 hours; new sessions are inactive. Without a real session ID, use behavioral routing only and do not claim interception.

Register only real activities: design-only `["analysis","case_design"]`; execute-only `["preparation","verification","report"]` with `intent="execute_only"`, adjusted to actual scope. Do not fill the board with unused steps. For parallel activities, declare `activity_dependencies`, e.g. `{"verification":["authoring","preparation"]}`; report `phase` and `activity_status`. Activity completion never substitutes for Scout receipts or formal verdicts.

The progressive tool_invoke gateway is unwrapped by both PreToolUse and PostToolUse. Context budgets independently cap 200 Mino MCP calls, 250,000 Mino MCP input/output text characters, and 1,800 seconds per explicitly activated turn, in addition to existing continuation/stagnation limits. These are local context guards, not billed-token estimates. Stop with a non-final checkpoint; do not cancel the executor or mark testing complete. Explicit same-task resume after reclassification resets budgets; automatic state changes do not.

The prompt hook exposes its real client session ID for bootstrap without creating a marker/ledger or classifying intent. Explicit activation of a verified binding requires a fresh bounded workflow checkpoint before Stop may treat prior terminal/blocker state as current. An unrelated response cannot satisfy that checkpoint. A budget/stagnation exit blocks once to request a factual non-final checkpoint, then permits Stop without resetting the budget, marking delivery, or cancelling the executor. This does not prove hooks are trusted/running; installation checks only verify installed files.
