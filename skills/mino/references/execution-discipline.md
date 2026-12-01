# Test quality, gap handling, and visible receipts

[中文翻译](execution-discipline-zh.md). For supported testing_plan scope/presentation also read [testing plan](testing-plan.md). A board does not replace required immediate formal receipts. Applies only to explicit business testing; speed/tool research/locator improvements do not lower proof standards.

## Freeze the test contract

NEW workflows initialize from successful case_source_list → case_source_read; existing execute-only work recovers its locked receipt instead of rereading/init. Record each P/E, required account/object, evidence, shared dependencies, deployment/channel/API sources and verification state.

Case expectation/status/“requirement says” notes are not requirement authority. Read actual requirement/design before classifying non-strict whitespace/case/joining differences as accepted; strict wording/format remains failed. Never blanket-normalize different words or use table FAIL labels as defect proof.

Separate missing facts from observed nonconformance. Candidate 404/400 proves candidate failure, not feature/protocol removal. Do not replace dual-protocol consistency with single-protocol stability, template update with readable data, or history with newly generated data and claim original source_ref PASS. Actual changed acceptance requires a business decision/source-maintainer revision and supported workflow impact/generation, preserving frozen history. Supplemental probes are authoring diagnostics. Login/page arrival/HTTP 200 is not business-object or synchronization proof.

## Investigate, prepare, ask

File gaps follow [test assets](test-assets.md): search → explore → authorized budgeted shared preparation → register → resume. Internal parameters are agent repairs; missing resources do not automatically block the entire task.

Check applicable Nexus environment/account/object memory, original requirement/case/API/preparation sources via Feishu CLI, then current Scout facts. Preserve actual permission/truncation/unavailable errors; no repeated identical denials/screenshots/guessed source. Label fact/hypothesis/conflict/unknown with version/environment/evidence; asset memory is only a lead until verified.

Feishu: wiki +node-get → docs +fetch --doc-format markdown, or sheets +sheet-list/+cells-get. Authorized chat sources use im +chat-search --query <name> then im +chat-messages-list; bot-not-in-chat/permission/truncation remains concrete error, not copied visible fragments.

If unavailable source/decisive conflict/account/history/permission cannot be resolved within authorization or investigation stalls, ask immediately:

```json
{
  "outcome": "blocked",
  "blocker": "v1_endpoint_unknown",
  "evidence": ["Scout record: candidate v1 route returned 404; source has no canonical endpoint"],
  "help_request": {
    "question": "Provide the canonical v1 endpoint for this environment, or confirm a source-case revision.",
    "missing": "Verifiable v1/v2 access for the same account",
    "checked_sources": ["API document omits v1; observed candidate route returned 404"],
    "affected_units": ["CASE-002"]
  }
}
```

Use actual workflow/attempt with finish. Send the question visibly, not only to ledger. Pause dependent branches, continue independent cases; new user evidence creates a new attempt preserving old blockers/write history. Shared gaps are grouped once; unexecuted dependents remain not-executed, not fictitious Scout outcomes or PASS.

## Accounts and historical data

Read [session/authentication](../../write-test-cases/references/session-authentication.md). Same chat/page is not same execution/current authenticated identity; distinguish HTTP/business status and exit auth failures promptly.

Use verified-scope Nexus account_id; never invent credentials then register them to appear authoritative. Automatic preparation uses actual configured login policy only; preserve creation/registration receipts, do not silently enable auto.

New 0→1 cases separately verify registration/start business state and actual object ID/ownership/count/state; registration does not prove empty data. Historical cases need existing objects/version/time/before-state on same account/object; an old account may still lack samples. No new objects as historical proof/reset bypass. Unknown writes reconcile original task/attempt/object and stop/result evidence before recovery; no new account/object/replay.

## Observations and bounded investigations

Prefer current structured Scout state/results; screenshots only for visual expectations/insufficient structure. After iframe/page/dialog/object replacement, reobserve and discard stale node references; retain stable object IDs/features, not long-lived handles.

Wait actual conditions with bounded observation; stop waiting once reached. HTTP success/sleep is not a business assertion. Query required objects, not full asset inventory/events without need. Read back results after create/claim/delete/read-state actions.

Use actual returned stage_time_budget_sec/total_time_budget_sec/time_budget and enforcement mode. Deployments differ; do not hardcode conflicting historical defaults. Investigation duration includes start→finish waits, not between-attempt human wait, and is distinct from task/phase timeout. Advisory overtime requests fresh facts/visible receipts, not automatic device cancellation/failure/skip; hard limits stop only new allowed investigations as returned. Attempts/repetition/unknown-write gates remain. No changed wording/reinitialized workflow/timestamp budget bypass. Unsupported servers use disclosed local elapsed time, not claimed server enforcement.

## Immediate visible receipts and PASS

Before testing show scope/environment/phase/shared gaps/budget. Send each new terminal outcome immediately through commentary/current client progress. With no terminal state after roughly 60 seconds, use actual task_get.observability.active_cases/heartbeat_due_sec fields:

```text
[i/N] CASE | RUNNING | 92s | step: edit shipping template | waiting: list API | evidence: shot#3
```

Use actual started_at/elapsed_ms/step/waiting_on/last_evidence, not invented timings. Empty waiting/evidence is none/no-new-evidence. Older servers use disclosed local timing and returned case status/step.

Deduplicate case_receipts by stable receipt_id; updates are labeled result updates, new attempts preserve history. After compaction recover sent IDs, not “already queried” assumptions. Legacy deduplication uses task/case/device/attempt/summary_version. Example only:

```text
[7/20] CASE-007 | FORMAL | PASS | 32s
Conclusion: current object ownership, count change, and target state verified.
Evidence: original task / attempt / source_hash / assertion or artifact.

[8/20] CASE-008 | FORMAL | BLOCKED
Gap: no historical sample; account memory/preparation sources checked.
Required: suitable account or historical object. Independent cases continue.
```

delivery.acknowledged=false means the tool cannot confirm display. Data/log/report/final summary is not the per-case visible delivery.

Formal PASS needs original sealed Scout evidence/effective business assertions/full source coverage/matching task/case/session/attempt/SHA/source_hash. Static checks/authoring/preparation/partial success/agent self-report do not substitute. UNVERIFIED retains evidence gaps, BLOCKED prerequisites, SKIPPED only supported nonapplicability/user exclusion, FAIL separates product/automation. execution_pending/status_issue prevents whole-batch terminal claims. Terminal is not resource release; phase delivery may include blockers but must list unverified source items.

## Alerts, pause, admission

External system alerts are environment observations, not test evidence or proof this task caused them; no invented root cause. Concentrated alerts justify asking whether to continue that requirement without broadening scope. Explicit pause/exclusion stops new execution/preparation/script changes for that scope immediately; deliver existing archived outcomes, not more runs to “complete.” Task switches likewise detach prior test continuation; server cancellation/release requires actual supported user-authorized action.

Pre-admission checks identify required account/environment/data/entrance/prerequisites. Known blocked dependents need not occupy devices merely to fail identically. Show runnable/blocked IDs/shared needs/evidence-based duration information; do not invent an estimate or repeat shared setup per case.

## Complete delivery and reporting gate

Multi-step testing starts agent_task_start; visibly send startup_message/clickable board_url immediately, then event startup_delivered with original URL before business actions. Empty URL is unconfigured, not guessed. All calls keep original agent_task_id; report phase/factual summary/next_action/scope/environment. Sending declaration is not readership.

Prefer full case_receipts[].text: unit progress/purpose/terminal/time/task/case/device/attempt/session/revision/source_hash/environment/source expectation/actual/evidence availability/reason/next step/receipt_id. Unknown writes need original evidence review, not guessed summary attribution. Partial assertion PASS is not full case PASS, missing history is not not-applicable, pending is not RUNNING. Keep channels/devices/rerun history. Shared gaps show affected IDs/checked sources/needed facts/independent next steps.

Six-section report: conclusion, baseline, coverage/results, issues/evidence, human decisions/context, remaining work, plus report ID/board URL and unverified IDs. Service storage/validation is not visible display confirmation.

Only coverage.testing_closed permits final=true/Agent completed. Otherwise report final=false, preserving failure/cancellation/recovery queues. Frozen source/receipts determine verdicts; closeout is a review note, not override. Pending obligations/dependencies continue only while still the current authorized testing task; new development requests take precedence.
