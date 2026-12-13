# Agent execution outcome recovery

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
5. Without a formal task_id, discover `task_admission` and read the original `client_request_id`. Match `request_id` to that original ID and require a valid `run_id`. If present, `task_id` must equal `run_id` and `admission_state` must be `accepted`. Older responses with only the two original IDs are supported. On a match, use `task_snapshot` for that task; an unavailable detail view never invalidates its admission. A missing receipt or an older server without the tool does not prove the write did not happen; report this gap without replay.

## Scoped fence

While a debug execution is unknown, the client hook denies execute/reset for that same debug session and new formal case_run in the active workflow. An unknown formal write denies new case_run. Original status/wait/evidence reads and ordinary local edits remain allowed; a different explicit debug session is not blocked by this new fence. Other workflow/budget guards may still apply.

Local checkpoints keep retry_same_probe=false while any unresolved write exists. This is a conservative recommendation against dispatching another probe, not a ban on read-only recovery. Hook support is client-dependent and is not a server-side guarantee. No automatic deadline clears unknown or cancels an executing command.

## Complete scope and incremental retests

`scope_manifest` reports full source/selected counts and hashes and each target's full case count/hash. `pages.*.complete=false` or `response_complete=false` means a preview, not missing target admission. Read the needed `target_matrix` page or exported recipe before changing bindings; never initialize again to repair a truncated preview.

For an explicitly authorized subset retest, retain the full source order/matrix and query `section=execution` with the exact ordered `rerun_case_ids` and stable `rerun_request_id`. Use the returned complete `run` recipe, including `rerun_base_run_id`, fixed revision and every frozen input combination of each selected case. A named incremental formal admission overlays its settled full-run lineage; an unmarked partial remains diagnostic. Unselected original formal PASS receipts remain traceable, not new executions. Spreadsheet PASS cells without original admissions are not reusable formal receipts. A missing original recipe is a binding gap, not permission to guess empty inputs or adopt source-table outcomes.

Execute-only checkpoints use `execution` or `binding_recovery`; a legacy authoring phase is projected as a recovery gap without changing its stored profile, source, request IDs or unknown writes. Only audited same-task mode correction authorizes missing-script repair. Preserve the rerun query through review/writeback and compaction.

## Verdict progress is a separate clock

Track these separately: dispatch accepted, debug completed, evidence available, assertions judged, formal case verdict, source writeback verified. Probe notes and debug assertions do not produce formal verdicts. Nexus `coverage.business_progress` is authoritative for current admitted formal target/input receipts; local `counts` remain Agent-reported. A new rerun receipt fingerprint is progress even when the count is unchanged. An old native readback does not confirm a newer receipt set.

Five minutes of tool activity without a new formal verdict yields a visible diagnostic, even while waiting; heartbeat/schema/list/shell/debug activity does not reset that business clock. Show the current case, original request/attempt, evidence and exact missing fact. Judge and persist each completed case and perform required native write/readback at case or small-batch boundaries, not only at final closeout. Post a bounded business question for a genuine information gap; fix invalid arguments/imports/decoding locally. Continue independent cases only when dependencies, original ordering and resource isolation permit. The notice neither cancels nor dispatches, releases leases, wakes a detached Agent, or changes a verdict.

`all_targets_decided` includes sealed, admitted BLOCKED outcomes. `testing_closed` means all required assertions/targets fully judged; FAIL can satisfy judgment, BLOCKED cannot. `all_verified` means all PASS. `final=false` reports real stage outcomes and gaps; final reports require `testing_closed`, not all PASS. Native writeback/readback is independently visible and is not implied by either report state.

## Authentication-worker backoff

`503 mcp_auth_unavailable` is a transient authentication-worker deadline/overload response, not proof that OAuth credentials expired. The observed error envelope declares retryable=true and operation_started=false. The current server source sets HTTP Retry-After: 2, bounds the auth pool to four workers and gives individual auth lookups a ten-second deadline; those implementation settings are not independently measured live worker metrics. The code identifies that class of failure, not the live cause of any particular incident; worker metrics and the original server trace are needed to distinguish load from a slow token/database lookup.

Honor the actual Retry-After header (seconds or HTTP date) and any returned server wait hint; do not shorten it. If the client hides headers, use bounded exponential delays 2, 4, 8, 16, 30 seconds with nonnegative jitter, at most five retries or two minutes total per incident, then report unavailable with the original call/error. This is client policy, not a claim that the server supplied those increasing values. Only a response explicitly stating operation_started=false permits retry of that unchanged call. Read-only calls can be retried under the bound; a write with absent/malformed operation_started or any ambiguous response remains unknown and is recovered read-only using its original identities. Never switch OAuth servers, request IDs, scopes, accounts or ports to bypass the failure. 401/auth_required follows onboarding repair, not this 503 policy.
