# Testing parts and admitted full-scope lineage

Explicit testing only. New full/traversal/multi-environment tasks use this contract when actual MCP supports agent_workflow_execution and init.testing_plan. Missing support is a capability gap, not claimed full-run admission/automatic continuation. This document does not authorize installs/updates/persistent routing changes.

## Task type and frozen scope

Locked implemented cases execute with original workflow, no source reread/init/analysis/design/authoring. Actual script failures follow targeted repair only when authorized; changed requirements register impact/affected units first. Missing cases/scripts require the appropriate design/authoring request. activity_plan reflects real dependencies, e.g. preparation → verification → report, not mandatory six phases.

NEW plans lock a successful full-source receipt and expected_units through agent_workflow_init.testing_plan; actual schema governs fields. Existing formally admitted legacy workflows cannot silently change contracts: only an explicitly requested new acceptance generation may create a separate migration workflow, preserving original history/gaps. Ordinary resume/source revision does not recreate it.

scopes classify each original case per app/platform/environment/surface/build: applicable/blocked/not_applicable/excluded/unknown. Outside-scope items require reason/reference; missing accounts/samples are blocked, not not_applicable. target_matrix.case_ids equals selection intersected with applicable/blocked IDs.

Each target has at most one case_suite containing ALL applicable original IDs. Its baseline is one formal full-manifest run; an explicitly admitted incremental retest may replace only selected complete case/input groups in that settled lineage. Arbitrary partial runs cannot be stitched into PASS; data_sweep does not fill missing suite cases. Traversal-only plans do not claim requirement full PASS. Parts freeze full script_commit/dataset_ref/rows/inputs, priority/depends_on/case_wall_budget_sec/optional max_full_runs/preparation_requirements. Dependencies first, then user priority; strict ordering is explicit, priority permits independent work. Never change expectations.

Freeze product list/filter/time and image content hashes, not filenames. Each product×image row has independent ID/input/failure, not one loop swallowing failures. Limit 100 rows/case and 10000 plan combinations; larger scope is explicitly batched/disclosed, not truncated. New products use explicit incremental scope.

## Reuse and formal execution

```text
mino-scout reuse-plan <workspace> --env <env> --requirement <REQ> --scope environment --select <full-applicable-IDs> --source-receipt <complete-read-receipt.json> --json
```

source.expected_units remains global; selected/cases is the environment subset. Unsupported environment scope is a reported gap, not smoke-as-full fallback. Targets without executable cases retain scope classifications without dispatch.

Read complete recovery.next_actions run recipes. For response_complete=false paginate recovery_actions; export oversized items. Verify plan_hash before dispatch, not first-20-row previews. Use real device/plan_part_id/full case_matrix/SHA/environment/build. `base_full_run_id`, `run_id` and `aggregation_mode` identify the baseline and current explicitly admitted lineage. Different environments use separate runs reported explicitly. `single_run_suite_targets_complete` is a retained compatibility field for manifest completeness, not proof that every current receipt came from one run.

Debug and unmarked partial formal work are diagnosis only. Explicit subset recipes carry `rerun_request_id` and `rerun_base_run_id`; preserve every selected case's frozen inputs and all unselected admitted receipts. They consume the same max_full_runs budget and cannot bypass pending/unknown writes, shared preparation or dependencies. A new full run supersedes the old lineage. Authorized script repair uses action=revise_script with new SHA/evidence, new plan generation, then full rerun; old full PASS does not carry across a revision. Changed acceptance/data/environment policy uses supported source/plan revision or explicitly requested migration, not locator-repair camouflage.

## User messages and recovery

Reclassify every current message BEFORE applying test controls. An unfinished workflow cannot turn development/questions/desktop work into testing. For the SAME task, supported query/supplement/reprioritize/pause/resume/cancel controls use request_id and current control_revision idempotently. A supplement cannot change scope. New testing tasks require their own explicit binding; genuinely ambiguous intent gets a short clarification, not auto-resume.

continuation.required is server recovery state, not authority over a new user request. Client new-message hooks detach tool protection/continuation, retaining source/plan/profile/IDs. Only explicit rebinding to the same test task permits next_action continuation. Stop also requires an active unexpired marker and current classification; inactive/stale ledgers never block development. state_token changes prove progress; repeated unchanged state allows bounded stop. Hook updates need new session/trust; Nexus does not wake external agents.

pause/cancel test controls stop NEW dispatch, not proof that running Scout stopped. Reconcile actual original tasks and requested cancellations. Detachment/task switching preserves server runs unless explicitly cancelled. Recover original source_read_id/plan_hash/runs/dependencies; automatic_agent_resume=false means waiting for external agent, not background reasoning.

After fixed scripts/environment reuse admission, explicitly requested action=managed/enabled=true/reference/note enables server frozen-manifest dispatch independent of chat. Queries/supplements do not stop it. Service advances dependencies/seals reports from full receipts, not authors scripts/reasons about arbitrary UI. Revisions require explicit rebind; unknown ACK uses original admission, not new IDs. Report server dispatch separately from external agent liveness.

## Preparation, diagnosis, impact

Scout persistent recipes back preparation_requirements recipe_id/revision. action=preparation registers same-owner/project sealed receipts/resource refs/expiry; ready must match recipe/version/target and be fresh, cleaned needs cleanup proof. No unrelated recipe or foreign-data cleanup. Preparation is not product PASS; independent parts continue while external dependencies wait.

action=diagnosis separates observed facts/hypotheses, original failure evidence/retest_run_id; category is not defect confirmation. changes_expectations=true is rejected and needs revised acceptance baseline. Product fixes are independent development tasks, not automatic test-tool deployment. quality_impact compares fixed baselines/reviewed mappings; unmapped changes stay unknown. Register impact source/affected_units/unknown_units; recommendations never shrink frozen scope. Verification-plan/quality-baseline links use original evidence, not model guesses.

## Delivery

For supported new-plan presentation, Workbench shows per-case details; chat reports meaningful changes/batch summaries/questions/entry, plus any specifically requested detail and required immediate formal receipts. Do not suppress required case_receipts because a board exists. action=notify only uses actual authorized bound IM destinations, ownership/disclosure/durable deduplication. Sent notifications are not test completion; missing config is not notification success.

coverage.testing_closed means all agreed plan targets fully judged. all_verified is full plan PASS; requirement_all_verified additionally requires no source exclusions/not-applicable cases/nonfull smoke scope. cumulative_all_verified is history, not this run. Report per-part expected/executed/fully judged/pass/fail/blocked/remaining/run_id. Only testing_closed permits final=true; gaps stay final=false while independent work continues.

For subset/resume, preview completeness, stalled verdict clocks and native write/readback identity, read [execution recovery](guide-agent-write-recovery.md). A sealed BLOCKED is a real formal decision, not full assertion judgment. Preserve truthful FAIL/BLOCKED in phase reports; do not demand all PASS to report findings.
