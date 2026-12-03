# Agent execution outcome recovery

[中文翻译](guide-agent-write-recovery-zh.md).

## Component ownership

Agent hooks/scripts own startup policy, schema reuse, compact checkpoints and next-action decisions. Nexus owns authenticated dispatch/admission and forwards original Scout record reads. Scout owns durable execution receipts, idempotent debug requests, command state and UI evidence. An Agent checkpoint never replaces authoritative execution records.

Change Nexus when the public contract lacks an original-request lookup, stable admission receipt or record forwarding. Change Scout when durable command state, replay protection, control hierarchy, screenshot or locator evidence is missing. Keeping this implementation in mino is not a permanent constraint on other components.

## Unknown is not failure

An execution write with no confirmable response remains unknown: timeout, empty/malformed output, transport error or mismatched receipt cannot establish whether the action ran. The client hook records dispatch intent (identities and hashes, never source code) before the MCP call leaves the client, so a transport failure with no `PostToolUse` still leaves a durable unknown row. Do not change the request ID and submit again. Even the same ID is recovered read-only here; Scout idempotency is not permission to blindly retry changed parameters.

States describe execution, not business verdicts:
- unknown: admission/execution cannot be confirmed.
- accepted: explicit successful receipt; command completion is not established.
- waiting: matching task execution_pending=true or debug command queued/running.
- terminal: matching task execution_pending=false or debug command completed; original assertions/evidence are still required.

## Recovery loop

1. Reload agent_context using the real active client session. After compaction, `PreCompact`/`SessionStart(source=compact)` re-arm the same binding; they do not reset its budget or unknown writes. Keep original workflow, debug session, request and source hashes.
2. Use recovery_actions, checking the current tool schema. For debug writes, debug_case_status receives the original session_id and client_request_id. Wait on that same command using debug_case_wait and its returned version when appropriate. Do not infer command completion from an idle/closed session or a missing command.
3. Only a matching session and command.request_id with queued/running/completed resolves a debug unknown. A timeout, offline record, foreign command or command=null leaves it unresolved. Terminal reads do not regress on stale queued results.
4. Read original session_events/assertions/artifacts before a business verdict. Receipt recovery is not a test pass.
5. Without a formal task_id, expose original_task_receipt_missing. The verified MCP surface has no supported original-formal-request lookup keyed only by `client_request_id`; do not hand-call Nexus HTTP, invent a query, or replay case_run. Recovery needs the original task_id or an operator-provided admission receipt, and this adapter does not automatically resolve that gap.

## Scoped fence

While a debug execution is unknown, the client hook denies execute/reset for that same debug session and new formal case_run in the active workflow. An unknown formal write denies new case_run. Original status/wait/evidence reads and ordinary local edits remain allowed; a different explicit debug session is not blocked by this new fence. Other workflow/budget guards may still apply.

Local checkpoints keep retry_same_probe=false while any unresolved write exists. This is a conservative recommendation against dispatching another probe, not a ban on read-only recovery. Hook support is client-dependent and is not a server-side guarantee. No automatic deadline clears unknown or cancels an executing command.
