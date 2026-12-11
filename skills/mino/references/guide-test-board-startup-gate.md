## Test-board startup (Tier 2 formal multi-step QA)

Only **Tier 2** multi-step QA tasks (batch authoring, full source analysis/design, formal `case_run`, or sheet writeback) require a business task board. Single-step `debug_case` / `debug_case_execute` probes (Tier 1) and read-only diagnostics (Tier 0) do not require creating a board; escalate to a board when work expands to multi-step formal execution.

### Atomic single-call startup

1. Declare only the real `activity_plan` (for execute-only reruns use `["preparation","verification","report"]` and `intent="execute_only"`).
2. Call `agent_task_start(task_id, title, project_id, scope, environment, activity_plan, intent, include_readiness=true)`.
3. **Proceed immediately in the same turn**: Nexus no longer blocks subsequent business calls behind a separate `agent_task_event(startup_delivered=true)` round-trip (though the optional parameter remains supported for backward compatibility). Include the returned `board_url` naturally in your next visible progress commentary or final summary (if empty, report unconfigured entry; never invent a URL).
4. Pass `agent_task_id` on subsequent formal Mino calls, verify/bind the owned workflow, and execute the first authorized preparation/authoring/execution step without waiting for another user turn.

### Non-interactive exec and long-task closeout

- `codex exec` must not stop after registering a board with no business progress. Keep progress commentary alongside the next tool call when a transport does not preserve standalone commentary.
- Reuse one `agent_task_id`. After compaction/resumption, call `agent_task_get` to recover phases, answers, scope, and URL rather than creating a substitute task.
- Report invisible local analysis/authoring batches via `agent_task_event` (`phase`, `summary`, `next_action`); ask real business questions immediately via `agent_task_question` and acknowledge answers before resuming.
- For opt-in CLI enforcement, [exec startup protocol](exec-startup-protocol.md) remains available.
- Trusted `PostToolUse` hooks automatically bind the session guard upon successful `agent_task_start` / `agent_workflow_init` / `agent_workflow_start` / formal `case_run`. Explicit `install_codex_guard.py --activate-startup-session` / `--activate-session` remains supported for manual control or explicit same-task resumption.
- Only authoritative closeout or an evidenced non-final blocker/budget checkpoint permits terminating an open Tier 2 workflow.
