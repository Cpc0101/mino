## Execute-only: preparation is not requirement analysis

[中文参考](guide-execute-only-preparation-is-not-requirement-analysis-zh.md). English is the maintained agent reference.

Only after confirming same-task reuse/resume of implemented fixed-revision scripts (not merely completed manual cases), reuse original task/workflow/source snapshot/full IDs/script revision. Confirm app/surface/environment, then prepare → formally execute → write back. No source reread/init/analysis/authoring or unrequested scope expansion. Missing original bindings are concrete gaps, not permission to reconstruct them. With real session_id, explicitly activate --profile execute-only and --workflow-id <original ID>; absent session ID means behavioral routing only, not claimed interception.

Read one bounded receipt:

```text
agent_workflow_get(workflow_id=<original>, section="execution",
                   environment=<selected>, app_id=<selected>, limit=5)
```

Use case_order=source_desc for bottom-up, source_asc for top-down. For a user-specified Feishu destination, pass expected_sheet_id and known expected_spreadsheet_token. CSV/other-source ordering cannot be repurposed as Feishu rows. Preserve this query across resumption/compaction; do not repeat preflight/guide/repository/old CSV/row-map scans.

- next_action=run_formal uses returned first case/target/fixed revision; run_full_manifest uses the sealed full-part recipe. Preserve client_request_id. Lost dispatch acknowledgment: query original workflow/task, wait existing formal task, otherwise bounded idempotent recovery with ORIGINAL ID/parameters. Strict serial ordering is not ordinary coverage next_units.
- Use section=work_package with identical query for that first case's criteria/project facts. Locked source, reviewed memory, historic navigation, and account inventory prove different things. Inventory is not current role/login; history is not current reachability; data/capability is not an implemented script. Missing context does not justify whole-source reread.
- blocked identifies the case/reason/missing binding or prerequisite; resolve recoverable bindings boundedly before treating it as a blocker. Missing bindings do not prove missing scripts. Authorized missing-script work follows [same-task mode correction](../../mino/references/guide-reuse-the-correct-task-phases.md), not an automatic task exit. Do not infer SHA/rows/script existence, guess targets, run unverified destinations, split a sealed full suite into serial fragments, or bypass strict user ordering.
- Write only judged writeback_candidates through case_sheet_writeback with original agent_task_id/workflow/case/target and explicit result columns/headers, preferably locked candidate bindings. Missing columns stay unknown. Nexus verifies IDs/headers/cells, persists request, writes and reads values/colors. Only confirmed proves delivery; skip confirmed records. Unknown/timeouts use case_sheet_reconcile; if ID absent first list original workflow/case receipts, then reconcile ORIGINAL ID. Strict case-by-case writeback must confirm this row before next dispatch. Unjudged/technical/precondition/no-candidate outcomes are not colored. No hand-built CLI writes/replayed unknown writes.
- Each probe needs a concrete fact. After initial search and one evidence-driven recheck without result, record checked paths/gap/unblock condition. No keyword/URL route guessing/endless help. Unsupported bounded receipts are a reported capability gap, not unbounded search fallback.

Use only declared preparation/verification/report phases. execute_only intent rejects analysis/case_design/authoring at task creation/event, including old board plans. Example:

```text
agent_task_start(task_id="hi3d-cn-web-teamspace-regress-20261201",
  title="Hi3D 国内 Web 用例逐条执行", project_id="<project>",
  scope="按锁定用例逐条执行并回写", environment="test",
  intent="execute_only", activity_plan=["preparation","verification","report"])
```

Only actual source/expectation/expected_units changes justify incremental requirement analysis. An explicit human correction authorizing missing-script authoring does not change the source; use audited agent_task_reconfigure(intent="full", activity_plan including authoring) on the original task, then the success-gated local profile synchronization. Missing bindings alone do not justify authoring or source reconstruction. Register impact/revision within the original workflow through supported APIs; do not silently rebuild it. If the user requested execution only, report changed-source binding needs instead of expanding into authoring.
