# Workflow progress, repeated blockers, and investigation budgets

Explicit testing only; ordinary development/deployment/control-plane diagnostics create no business workflow. On new requests follow [mino](../SKILL.md) classification/rebinding before recovery.

Record analysis/authoring/preparation/verification through Nexus MCP, isolated by owner/workflow. Agent/Scout do not create local business-progress databases. Verify actual agent_guide schemas for init/start/finish/resolve/get. Scope fixes project/requirement/current selection; independent cases/gaps are units. Reuse scope/history; no reset to bypass convergence. New workflows use advisory time and reference-only default attempt counts; explicitly supplied counts and legacy hard settings remain enforced. Read actual returned stage/total count/time budgets rather than conflicting historical defaults. Polling existing tasks is not new investigation.

## Source locking and investigation receipts

NEW “all cases” workflows obtain successful case_source_list → case_source_read and init source_read_id/full expected_units. units is only a subset (first 5–10 permitted), defaults all; subsequent registered units cannot shrink scope. Existing execute-only work reuses source/IDs/SHA without reread/init. Files and case_ids=[] are not full originals. Read expected_units/missing/verification_missing/blocked_units; missing scripts are reported, and authored only if requested.

```json
{
  "workflow_id":"overseas-zh-cn",
  "scope":"Overseas operations / Chinese language / all cases",
  "source_read_id":"actual-successful-read-id",
  "units":["OPS-001","OPS-002","WEB-001","WEB-002"],
  "stage_time_budget_sec":300,
  "total_time_budget_sec":1800,
  "stage_budget":6,
  "total_budget":24
}
```

This is an explicit budget example, not server defaults. Each investigation declares uncertainty/action/known evidence/writes through start:

```json
{"workflow_id":"custom-trade","attempt_id":"model-preview-1","unit":"model-preview","stage":"authoring","action":"Repair the generator entrance from observed nodes","blocker":"locator_missing","evidence":["Observed generator entry is an interactive role=link inside the generator panel"],"writes":false}
```

allowed=true authorizes only that investigation budget, not extra scope/device permissions. allowed=false follows reason/next/history/evidence-driven alternative/phase delivery. Continue independent items; no repeated accounts awaiting perfect labels.

finish records progress/blocked/complete/failed/deferred with concrete blocker/evidence; ended records are immutable/idempotent. Lost ACK with same attempt_id returns attempt_exists, not permission to execute again: read history/original task first.

Evidence is observed semantic fingerprint/stable content hash with small references, not credentials/images/full events. Timestamp/new task ID/reordering/rereading the same fact is not new evidence. task_id is a separate finish field. repeated_blocker_without_evidence prevents identical retries. Report actual finished/expected_total/remaining IDs when budgets or facts prevent progress.

Writes use start writes=true; unknown finish carries write_outcome=unknown/original task_id and blocks another write. Original read-only reconciliation/independent units continue. Resolve after verifying original task/object:

```json
{"workflow_id":"custom-trade","attempt_id":"prepare-1","task_id":"original-preparation-task","evidence":["Original task stopped and creation receipt matches the current object ID"]}
```

resolve appends facts without erasing unknown history/changing verdict/releasing isolation. 409 requires original-attempt read, not write replay.

## Audited budget adjustment

When supported by the deployed tool schema, use agent_workflow_execution with execution.action=adjust_budget, the original workflow_id, request_id, expected_revision, reference and note. stage_budget/total_budget accept an integer or null (unlimited); time_budget_policy accepts hard/advisory; part_id plus max_full_runs adjust a part’s full-run cap (null removes it). Preserve source, manifest, revision, receipts and unknown writes. remaining=null means no hard cap; reference_remaining fields are advisory observations. Never treat exhausted reference counters as denial. Server history is retained; use compact summaries and revision-stable pages rather than loading full histories. Older servers without this action require a concrete capability checkpoint, not an invented operation.

## Coverage, time, and help

get separates implemented/executed/fully_judged/formal_verified plus full next_actions/first-ten next_units. missing is unimplemented; verification_missing lacks credible complete judgment. Blocked/failed/deferred never disappear from scope automatically; repairs/data/build/difference/unknown-write work remains. all_implemented means scripts complete, testing_closed means actual full closeout, all_verified means formal whole-set PASS. Debug/manual progress contributes no formal PASS.

Process batches via stage/action, automatically while this request remains testing. implementation_complete/verification_complete are phase dispositions and may include blocked units; disclose them. Real remaining blockers/user decisions/device unavailability/budget limits permit truthful phase delivery, not all-complete claims.

Actual time_budget reports cumulative start→finish investigation time including waits, remaining seconds/overdue attempts; between-attempt human wait is excluded. Do not rebuild to reset. Advisory/hard enforcement is runtime-specific; overtime is not device task cancellation or relaxed expectations. Read/finish/resolve existing attempts remains possible as supported.

blocked/deferred finish may include help_request question/missing/checked_sources/affected_units. requires_visible_receipt/overdue/help is sent immediately and independent items continue. Formal verification complete needs original task_id and sealed matching Scout assertions/coverage/context; agent complete is not trusted proof. Path work is preparation, not formal PASS. See [execution discipline](execution-discipline.md).

## Empty sources, interaction, reports

A VERIFIED empty source uses bootstrap(project,scope), draft action/questions (affected_units=[] before lock), requirement reading/requested case writing/source mapping → configured document publication → readback → init in same workflow. Failed reads are not empty; no invented IDs. Bootstrap cannot start/execute formally.

Read help_requests.answer/contexts each batch; workflow_context records configuration/environment/data/hardcoded/product/human provenance/impact. Human answers provide investigation evidence, not automatic source changes/PASS; acknowledge/verify without repeating questions.

On success/failure/blockage/cancellation/budget exhaustion, reconcile active investigations, finish them, then report final=false unless actual coverage.testing_closed permits final=true. Report reference/gaps visibly. Six sections: conclusion/baseline/coverage-results/issues-evidence/human context/remaining work. Unknown is not zero. A task switch detaches client continuation while preserving server history; do not fabricate cancellation/completion just to leave the test.

## Agent board and visible delivery

For multi-step TESTING with actual agent_task_* support, start stable task_id and carry agent_task_id. Nexus sees tool boundaries/durations; local analysis/editing/other tools need explicit phase/summary/next_action/scope/environment/evidence events and runtime-required heartbeats. Heartbeats prove liveness, not progress/PASS. These reporting rules do not create boards for non-testing work.

Use agent_task_question immediately for business gaps; read/acknowledge/verify answers. UI answer storage is not external-agent readership or wakeup. Link workflows/debug/formal tasks with ownership/project validation.

Use actual liveness grace/heartbeat fields; stale unknown preserves reported_status and is not Scout stop evidence. Long tool calls/local reasoning need factual handling, not invented active progress. Explicit terminal events reconcile active tools. Never expose hidden reasoning/credentials/full payloads; report verifiable actions/references.

Send startup_message/clickable original board_url in the next visible message, then startup_delivered event before testing. Empty URLs remain unconfigured. Full case_receipts text preserves unit/purpose/status/time/IDs/revision/source/target/expected/actual/evidence/reason/next action. Deduplicate receipt_id; preserve channel/device/attempt history. Partial PASS/missing samples/pending status must not become full PASS/not-applicable/RUNNING. Unknown writes require original evidence review, not summary guesses.

Shared gaps include affected IDs/sources/conditions/independent next steps. Final/phase reports carry original report/board refs and unverified IDs. Server validation does not prove visible display/user readership. After compaction resume only if still the current test request; stale unfinished workflow never overrides new development intent.
