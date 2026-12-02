## Execute-only: preparation is not requirement analysis

[中文参考](guide-execute-only-preparation-is-not-requirement-analysis-zh.md). English is the maintained agent reference.

Only after confirming same-task reuse/resume of implemented fixed-revision scripts (not merely completed manual cases), reuse original task/workflow/source snapshot/full IDs/script revision. Confirm app/surface/environment, then prepare → formally execute → write back. No source reread/init/analysis/authoring or unrequested scope expansion. Missing original bindings are concrete gaps, not permission to reconstruct them. With real session_id, explicitly activate --profile execute-only and --workflow-id <original ID>; absent session ID means behavioral routing only, not claimed interception.

Read one bounded receipt:

```text
agent_workflow_get(workflow_id=<original>, section="execution",
                   environment=<selected>, app_id=<selected>, limit=5)
```

Use case_order=source_desc for bottom-up, source_asc for top-down. For a user-specified Feishu destination, pass expected_sheet_id and known expected_spreadsheet_token. CSV positions cannot be repurposed as Feishu rows. A separately audited equivalent sheets output uses its own verified positions; see [output binding](guide-equivalent-sheet-output.md). Preserve this query across resumption/compaction; do not repeat preflight/guide/repository/old CSV/row-map scans.

- next_action=run_formal uses returned first case/target/fixed revision; run_full_manifest uses the sealed full-part recipe. Preserve client_request_id. Lost dispatch acknowledgment: query original workflow/task, wait existing formal task, otherwise bounded idempotent recovery with ORIGINAL ID/parameters. Strict serial ordering is not ordinary coverage next_units.
- Use section=work_package with identical query for that first case's criteria/project facts. Locked source, reviewed memory, historic navigation, and account inventory prove different things. Inventory is not current role/login; history is not current reachability; data/capability is not an implemented script. Missing context does not justify whole-source reread.
- blocked identifies the case/reason/missing binding or prerequisite; resolve recoverable bindings boundedly before treating it as a blocker. Missing bindings do not prove missing scripts. Authorized missing-script work follows [same-task mode correction](../../mino/references/guide-reuse-the-correct-task-phases.md), not an automatic task exit. Do not infer SHA/rows/script existence, guess targets, run unverified destinations, split a sealed full suite into serial fragments, or bypass strict user ordering.
- Write only judged writeback_candidates through case_sheet_writeback with original agent_task_id/workflow/case/target and explicit result columns/headers, preferably locked candidate bindings. Missing columns stay unknown. Nexus verifies IDs/headers/cells, persists request, writes and reads values/colors. Only confirmed proves delivery; skip confirmed records. Unknown/timeouts use case_sheet_reconcile; if ID absent first list original workflow/case receipts, then reconcile ORIGINAL ID. Strict case-by-case writeback must confirm this row before next dispatch. Unjudged/technical/precondition/no-candidate outcomes are not colored. No hand-built CLI writes/replayed unknown writes.
- Each probe needs a concrete fact. After initial search and one evidence-driven recheck without result, record checked paths/gap/unblock condition. No keyword/URL route guessing/endless help. Unsupported bounded receipts are a reported capability gap, not unbounded search fallback.

## Registration is not execution

For a confirmed same-task resumption, first `agent_task_get(task_id=<original>)`; retain its original project, workflow links, source_read_id, complete manifest and implemented script revision. Do not call `agent_task_start` with a new ID merely because the chat, profile, heartbeat or browser context changed. On deployed versions supporting `resume_task_id`, a reread of the start receipt must use `task_id=resume_task_id=<original>` and the original title; it is not reconfiguration. Without this field, use get, not an invented start option. Only a genuinely new user-requested scope uses start.

A partial source/workflow with 60 cases cannot replace a locked 233-case workflow, even when the first bottom-up case is identical or the partial workflow declares its own scope_kind=full. Preserve all original IDs and source order; report the exact selection difference. Do not widen a partial lock in place, silently switch scope links, or merge cross-task progress. Scope correction uses audited supported operations on the original task after real source equivalence is established, not ID/name similarity.

Report separately: original creation time, project binding receipt, debug/authoring, formal dispatch, sealed source-bound business assertions, and confirmed sheet writeback. A new registration, board URL, debug completion or copied script never increases executed/PASS/FAIL/writeback counts. Count unexecuted units as not executed, not BLOCKED. Unknown writes and active sessions survive task switches.

Use only declared preparation/verification/report phases for a genuinely implemented execute_only task. A full task with missing implementations must not be described as a complete execute_only suite merely because the user requested resumption; correct mode only through the actual authorization and audited API.

Only actual source/expectation/expected_units changes justify incremental requirement analysis. An explicit human correction authorizing missing-script authoring does not change the source; use audited agent_task_reconfigure(intent="full", activity_plan including authoring) on the original task, then the success-gated local profile synchronization. Missing bindings alone do not justify authoring or source reconstruction. Register impact/revision within the original workflow through supported APIs; do not silently rebuild it. If the user requested execution only, report changed-source binding needs instead of expanding into authoring.
