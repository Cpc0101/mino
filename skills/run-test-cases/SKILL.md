---
name: run-test-cases
description: Formally run implemented Mino QA cases through CCG Fabric + mino-runner via Nexus MCP (or legacy Scout case_run), read original assertions/COS evidence, and report or write back results. Use for explicit case execution, authorized run follow-up, or failure analysis; accepted tasks, gestures, and unavailable evidence are not PASS. Do not activate for product development.
---

# Execute existing cases with bounded context

Reply in the user's language.

## CCG Fabric + `mino-runner` formal execution (Primary)

For native Playwright/Appium repositories running on **CCG Fabric + `mino-runner` + COS Server-Proxy**, use the Nexus Fabric MCP tools as the primary formal execution and evidence path:

1. **Inspect online targets**: Call `fabric_devices` to verify the target node/device (`<node_id>:<udid>`, `local:desktop-1` for Desktop hosts, or web worker) and lease availability before dispatching. Desktop targets hold an exclusive GUI lease with CCG live screen-cast (one desktop run per host at a time). Do not guess devices or bypass Fabric with ad-hoc local commands.
2. **Recover before redispatch**: Call `fabric_runs_list` (read-only) when resuming or checking for an already-admitted run so you never blindly duplicate an in-flight execution or replay unknown writes.
3. **Dispatch fixed revision**: Call `fabric_run` once with the frozen 40-char Git SHA, explicit case IDs, target platform (`web`/`ios`/`android`/`desktop`), environment, and device/node target (passing `--app-path` / `--desktop-driver` options for Electron `_electron` or Appium Mac2/Windows desktop apps). Acceptance/queuing is **never** PASS.
4. **Poll status & read centralized evidence**: Call `fabric_run_status` to track progress and retrieve the final per-case statuses, real `expect(...)` assertion records, error details, centralized COS/Nexus artifact URLs (screenshots, Playwright traces, `_runner_result.json`), and the **MinoWorkbench report URL**.
5. **Explicit cancellation**: Use `fabric_run_cancel` only when the user explicitly cancels an in-flight run. A cancellation ACK does not imply worker stop or clear unknown-write isolation.
6. **Honest PASS/evidence rules (unchanged)**:
   - Only a completed run (`framework_status == "completed"`) with verified per-case assertions and non-empty test execution proves PASS.
   - Missing or malformed receipts, zero tests executed, skipped tests, upload/evidence gaps when visual proof is required, or accepted/queued status are **never** PASS.
   - Include the Workbench report URL and concise per-case receipts (assertions/failures/artifact links) in the reply; keep bulky per-case artifacts in Workbench/COS.

## Execute-only path

First distinguish completed manual cases from implemented scripts. Missing bindings do not prove missing scripts or justify an immediate whole-task exit: recover the original bounded work package and authorized repository/published mapping. If missing-script authoring is authorized, use write-test-cases; a human correction of an existing execute-only task requires audited `agent_task_reconfigure` on that same task before explicitly changing the local profile. See [asset recovery and mode correction](../mino/references/guide-reuse-the-correct-task-phases.md); do not rebuild locked source/scope, drop unknown writes, or unlink the correct workflow. Completing tests from clearly supplied manual cases includes missing-script implementation as necessary preparation unless authoring is explicitly forbidden or only a specified fixed script/revision may run. Do not ask for authoring authorization again; ask only for missing facts that would change source/scope/expectations. For that explicit fixed-script/no-authoring restriction and proven missing scripts, report the concrete non-final gap.

For confirmed execute-only work, reuse the original task/workflow, locked source, complete case IDs, target and fixed script revision. Do not rerun source reading, initialization, requirement analysis, authoring, preflight, or catalog discovery. Resolve recoverable missing bindings boundedly; they are not permission to reconstruct scope.

Read one `agent_workflow_get(section="execution",limit=5)` with the original environment/app/surface/order. For requested table-tail order use `case_order="source_desc"`; preserve locked sheet bindings. Follow `next_action`; `run_formal` dispatches the exact returned unit and fixed revision/client_request_id, `wait_formal` waits on the existing task. For first-case facts only, use the same query with `section="work_package"`. Never dispatch a truncated manifest.

For an explicit user retest, pair `rerun_case_ids` (a list of original IDs, not a string) with a stable `rerun_request_id` in execution/work_package queries and preserve both exactly in checkpoints, waits and resumed context. Only a new authorized retest request permits a new attempt; `run_full_manifest` uses the returned new stable client_request_id and sealed full-manifest recipe. An already admitted request returns `wait_formal` or `review_formal`: recover that original task/request read-only, do not mint a new ID or redispatch. `review_formal` remains unfinished work until original sealed evidence is judged, required receipts delivered and pending writeback/reconciliation completed; a terminal execution is not a final delivery. These read-only responses never activate a detached/inactive session.

For a selected subset, `run_formal` may return a complete incremental `run` recipe with `rerun_base_run_id`: use it unchanged, including all frozen inputs of each selected case. Preserve unselected original formal PASS receipts without rerunning them; source-table PASS alone is not a formal admission. Unmarked partial/debug results never overlay formal coverage. A missing original recipe is a concrete binding gap. Read [scope, lineage and verdict progress](../mino/references/guide-agent-write-recovery.md) for subset recovery, truncated previews or five minutes of activity without new conclusions.

The retained rerun query is recovery identity, not an endless polling instruction. Do actual judgment/writeback work first; after an evidenced change refresh the original request once and follow the server's deterministic completion/query transition. `writeback` and `reconcile_writeback` are pending actions: use the official native provider skill, verify the original row/object identity, and submit `source_write_receipt` with original write/readback references, hashes and the server candidate's workflow_id/case_id/receipt_set_hash. Unknown writes require a read-only native check and a new receipt with reconciles_request_id pointing to the original request. Never replay unknown writes; only verified readback completes external delivery. `report` means the query is complete, not PASS or final workflow delivery; derive verdicts from sealed evidence and delivery gates. Keep the rerun IDs, request ID and admitted task/client_request_id through reconciliation; never remove the pair to manufacture completion or redispatch. If the deployed server cannot express a supported transition after confirmed review/writeback completion, report that concrete non-final capability gap instead of repeatedly reading the same review preview.

For multi-step QA, announce the real task board before business actions and pass original `agent_task_id`. Use `intent="execute_only"` and actual preparation/verification/report stages, not analysis. With a real session ID and already installed hooks, use the execute-only profile; installation itself still requires confirmation.

## Dispatch → summary → changes → evidence (Legacy Scout `case_run` & shared workflow controls)

Testing admission does not require an external destination or all-case data readiness. Before external writeback, verify the destination with the official skill and preserve original source constraints. Missing output identity is a delivery gap, not permission to rewrite the source or a reason to block otherwise independent testing. Existing equivalent-output metadata is retained as history; see [native output identity](references/guide-equivalent-sheet-output.md).

For tail-first requests, complete the first pending case's authoring/preparation → formal verdict → durable writeback before preparing the next batch, unless its own evidenced prerequisite blocks it. Keep one original debug workspace/session; workspace copies and repeated initialization are not progress. Two identical no-progress recovery reads mean deliver the concrete missing binding/evidence, not repeat planning. Unexecuted, fixture-blocked, automation-error and product-failed remain distinct; only sealed formal business assertions justify PASS/FAIL colors.

1. Validate only missing/current execution prerequisites from returned bindings. Read [ownership/admission](references/guide-ownership-and-prerequisites.md) when a prerequisite is missing; [dispatch](references/guide-dispatch-and-follow-up.md) for dispatch fields. Don't scan unrelated repositories or reread known facts.
2. Call `case_run` once with the frozen revision, original workflow, explicit targets/IDs and original client_request_id. Lost ACK: recover the original request/task before any bounded idempotent retry. Acceptance is not PASS.
3. When supported by the deployed schema, read `task_snapshot(view="summary")`; retain task_id and version. Use `task_wait(after_version=version,timeout_sec=30)` while execution_pending. No change: keep the checkpoint, do not reread workflow/source/catalog/events. This is bounded waiting, not a server-driven wakeup.
4. On a meaningful change, read only needed `task_snapshot(view="page",status=<needed status>,limit=20,offset=...)`. Continue next_offset only when that result set is needed. `projection_omitted` points to original session evidence, never a complete verdict.
5. Fetch `session_record`, then cursor-based `session_events` for assertions/attribution when necessary. Screenshots/artifacts are conditional on visual requirements or insufficient structured evidence, not required for every passed case. Read [original result/recovery](references/guide-read-original-results.md) only for classification, failure, cancellation, isolation, or unavailable evidence.
6. Per-case evidence stays in Workbench; visible chat carries required immediate formal receipts, deduplicated by receipt_id, plus batch summaries, actionable problems and report links. A testing_plan board does not replace required receipts. Follow [reporting](references/guide-visible-reporting.md) at closeout. Incomplete scope/targets/unknown writes → final=false; only testing_closed=true permits final=true. Only all_verified=true proves full formal PASS.

When progressive MCP is exposed by the deployed schema, search names for the current action, fetch one selected schema and cache its hash, then `tool_invoke`; do not request the entire catalog. All original task, permission, source and evidence guards still apply.

## Load the exception, not everything

| Concrete need | Reference |
|---|---|
| New full-source scope, not execute-only | [Scope gate](references/guide-full-original-scope-before-dispatch.md) |
| Published baseline binding | [Baseline](references/guide-optional-quality-baseline.md) |
| Missing inputs or resources | [Preparation/convergence](references/guide-data-preparation-and-convergence.md) |
| Multi-target/time/statistics attribution | [Frozen receipts](references/guide-statistics-time-and-frozen-multi-target-receipts.md) |
| Long-running matrix | [Matrix](references/guide-long-running-matrices.md) |
| Formal Feishu result writeback | [Execute-only details](references/guide-execute-only-preparation-is-not-requirement-analysis.md) |

A preparation/debug pass is not formal verification. Product failures remain failures; repair only proven script/source issues, preserve original expectations, and rerun only affected authorized units. Cancellation ACK is not worker stop; unknown writes retain isolation. Don't retry a failure without new evidence. Hook call/text/time totals are metrics, not hard-stop budgets. Keep context small with bounded reads, cache reuse and compaction. Preserve real blockers and unknown writes; explicit or legacy hard server budgets may be adjusted through the same workflow’s audited adjust_budget action, never by resetting history.

Source/UI drift, mapping repair or stalled probes: read [source/runtime calibration](references/source-runtime-calibration.md). This does not activate a testing workflow for product development.

## Source authority for conflicting expectations

Apply [source authority](../product-context/references/source-authority.md) before treating a source disagreement as a blocker. Functional logic: confirmed chat > PRD > technical > Figma > cases. UI interaction: confirmed chat > Figma > PRD > technical > cases. Preserve the decision audit; same-rank conflicts need explicit replacement evidence, not timestamps or runtime behavior. Only unresolved decisions block dependent cases. Frozen source/revision changes use the supported change mechanism, not silent baseline edits.

## Case-first and standards

For new work apply [case-first execution](../mino/references/case-first.md) and [user standards](../quality-standards/SKILL.md). Freeze the whole source but prepare only the current case; ask immediately for business gaps, read the answer inbox at boundaries and verify before resuming affected cases. Native third-party sources use [official entrypoints](../tool-knowledge/SKILL.md), not Mino execution proxies. Existing execute-only source/script/profile bindings remain unchanged.
