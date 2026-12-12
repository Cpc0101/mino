## Reuse the correct task phases

| Situation | Route | Do not |
|---|---|---|
| Locked cases, implemented scripts, execute/reuse request | Recover original `workflow_id`, then `case_run` | Source reread, bootstrap/draft/init, analysis/design/authoring |
| Manual cases completed, scripts not implemented, authoring authorized | Reuse locked source/expected_units; `write-test-cases` → verification | Infer execute-only from “cases written”; reread/init a locked source |
| Script/repository/revision binding missing, implementation unknown | Bounded recovery of original work package and authorized repository/published mappings | Treat missing binding as proof of missing scripts or rebuild scope |
| Changed requirements/acceptance criteria | `agent_workflow_execution(action=impact)`, affected/unknown units, targeted revision and rerun | Rebuild workflow or reinterpret everything |
| Receipt proves script failure | `coverage.next_actions` authoring/repair_script, then rerun that case | Redesign requirements or all cases |
| Requirements but no cases | analysis → case_design → authoring → verification | Skip design and run |
| Existing manual-case source, not yet locked | case_source_read → agent_workflow_init → authoring → verification | Author before locking source |
| Traversal/exploration without individual cases | exploration | Claim locked-suite formal PASS |

Plans reflect actual work, not six mandatory phases. Execute-only uses `intent="execute_only"`; report the actual `activity_plan`. Nexus validates dependencies and rejects analysis/authoring reentry on locked implemented execute-only work. Older unplanned tasks may register their plan in `agent_task_event`; otherwise the board infers it from linked next_actions. Plan order is not completion evidence.

## Resolve assets before choosing execute-only

“Cases already written” may describe manual source rows, not executable Scout scripts. Select execute-only only for requested execution/reuse of implemented scripts with a locked source and recoverable script bindings; a task intent, hook profile, manual completion flag, or empty script_targets.case_ids is not implementation evidence. A request to complete testing from clearly supplied manual cases already includes implementing missing scripts as necessary preparation, unless the user explicitly forbids authoring or limits execution to a specified fixed script/revision. Do not ask the user to say “write the scripts” again or ask whether to proceed. Ask a short question only for a missing fact that would change the source, scope or expected outcome; resolve implementation/binding facts through bounded inspection instead of shifting preparation back to the user.

For a missing binding, distinguish unknown implementation, existing scripts needing association, and proven unimplemented units. Inspect only the original task/workflow summary, bounded work_package/coverage, and the authorized repository or published mapping at the known revision for the locked case IDs. Restore a proven association with supported binding APIs; do not infer absence from a missing ID or one empty checkout. Preserve source snapshot, expected_units, source order, targets and inputs. Record checked evidence and the specific unavailable binding/capability; keep dependent units non-final and continue independent authorized work. Only genuinely unavailable prerequisites justify stopping that path. If the user strictly forbids authoring and scripts are proven missing, report the gap; do not silently expand intent. If authoring is already authorized, route those units to write-test-cases, not another clarification or an execute-only dead end.

An execution preview labeled blocked with recovery.required_action=inspect_existing_repo/verify_source_identity/classify_source_mismatch is actionable preparation, not an external blocker. In an active current-turn marker bound to that workflow, the first Stop must continue to the concrete inspection/source comparison, not immediately exit or simply reread the same preview. Preserve unknown-write IDs and reconcile before writes. Unchanged previews do not reset stagnation; exhausted no-progress safeguards produce a non-final checkpoint with checked evidence and an unblock condition. Real unresolved writes, account decisions, auth dependencies, pause/terminal state, a detached/expired marker or another workflow still allow stopping; never auto-activate from read-only responses.

## Match the current source, not a title

An old workflow from the same project or with a similar title is not the current scope. Compare the user's current source identity (Feishu wiki/document/spreadsheet token, sheet/range and selected case set as applicable) with candidate locked source bindings/snapshot provenance. A historical CSV is not the current Feishu source merely because case titles overlap; an explicit verified import/provenance mapping is needed. If identity is unknown, resolve only that fact; do not relabel the old source or infer rows/IDs. Case existence anywhere is not a universal ban on source reading.

For a proven wrong association on the original task, either demote the exact old link using `agent_task_link(task_id,kind,reference,relation="reference")` (or dependency only when genuinely a dependency), or remove only that association using audited `agent_task_unlink`. Link roles are scope/reference/dependency; only scope contributes this task's coverage. Verify the corrected role/removal, then explicitly link the verified matching-source workflow as scope. Preserve the old workflow, locked snapshot, receipts, active calls and unknown writes; role changes/unlink never cancel or delete them. Reconfigure changes intent/plan through CAS and event_id idempotency, not source/scope/links/activecalls; link correction is a separate supported operation. Lost link/unlink ACKs are reconciled against exact original references/events, not replayed blindly.

Only confirmed same-task reuse/resume with a matching locked source and implemented fixed-revision scripts takes execute-only. A clearly new QA request without a matching lock uses testing/full: machine-read its actual source, lock the complete original case-ID list as agent_workflow_init.expected_units, and proceed with the requested activities. Feishu reading uses the official native Lark skill: wiki +node-get → sheets +sheet-list → sheets +cells-get, not a historical CSV or copied visible rows. This is a new source binding, not permission to rewrite an old workflow. Explicitly bind the new/matching workflow and profile locally; local workflow switches archive prior recovery ledgers and restore them only on explicit matching reactivation. Do not reuse an execute-only marker from an unrelated source.

## Audited same-task mode correction

A human correction from manual-case completion to script authoring/execution changes the activity mode, not the locked source. It does not require a source hash or expected_units change. Keep the original business task, board and correct workflow. Do not use agent_task_start, workflow init/bootstrap/draft, a new task, or agent_task_event to bypass the old mode gate.

1. Recover the original task's current revision and linked references through Mino MCP. Discover the exact deployed schemas for `agent_task_reconfigure` and, only for a proven wrong association, `agent_task_unlink`; do not assume intent/kind enum values or response fields.
2. Call `agent_task_reconfigure(task_id,event_id,expected_revision,intent,activity_plan,summary)` with the original task_id, a stable correction event_id, current expected_revision, `intent="full"` (confirm the deployed schema), and actual activities (normally authoring/preparation/verification/report; no redundant analysis/case_design). Summary records the human correction, evidence distinguishing manual cases from scripts, unchanged source/scope, and retained in-flight/unknown writes.
3. Verify the committed audit event, returned/current revision, intent and plan with the response or bounded agent_task_get. A revision conflict requires reading current state and reconciling the original correction; a lost ACK/timeout requires finding the original event before any supported idempotent retry. Never send a new event_id to replay an unknown write. If the interface is unavailable/rejected, report that precise capability/conflict as a non-final gap; do not pretend a chat statement or local profile changed the server.
4. For a proven wrong link only, use `agent_task_unlink(task_id,kind,reference,event_id)` with its exact reference and stable audit ID; verify removal and preserve the correct source/workflow association. Unlink is not cancellation, deletion, worker stop, or permission to discard unknown requests. Do not unlink the correct workflow just because scripts/bindings are missing. Recover an unknown unlink ACK by the original event as above.
5. Before correction, explicitly bind the real local session to the original business task with `--activate-session <session_id> --task-id <original task_id> --workflow-id <correct workflow_id>` using already installed hooks; keep its original profile. PostToolUse synchronizes an active execute-only marker to testing only for a successful same-task reconfigure response confirming full + authoring and a revision above expected_revision; it clears the stale execution-only checkpoint without dropping recovery data or resetting budgets. Read-only, failed/conflicting/unknown, other-task, detached or expired responses cannot make that transition or activate testing. Without applicable hooks use behavioral routing; a verified explicit `--profile testing` activation is local routing, not server reconfigure. Ordinary same-mode resume still restores the original profile. Refresh only the bounded original coverage/work package and continue coverage.next_units/next_actions. Preserve source snapshot, complete IDs/order/inputs, published revisions, formal task/session/attempt/client_request_id, writeback request IDs, receipts, isolation and recovery obligations. New script revisions apply only to authorized repaired/new units; never rewrite a running attempt's revision or replay an unknown dispatch/writeback.

For multi-round investigation, read [workflow ledger/budget](../references/workflow-ledger.md), record objective/budget, and honor `allowed/next`. Do not repeat the same gap without new facts. The agent chooses investigations/preparation; Nexus stores progress, not verdicts.

Formal `case_run` with `script_targets` requires current `workflow_id`, a successful source read, locked scope, and matching project. Emit an observable heartbeat every 60 seconds from `task_get.observability.active_cases` and immediately emit each terminal receipt with `receipt_id`. Use only `case.nexus.account()` for accounts; email/phone/password literals are blocked by Nexus static checks and Scout runtime.

| Goal | Skill |
|---|---|
| Architecture/tool boundaries | `overview` |
| Initial connection/Scout install | `onboarding` |
| Script repository/apps | `repo-config` |
| Testing brief/environment/surfaces/scope | `brief-test` |
| Multi-document case design/incremental maintenance | `design-test-cases` |
| Manual-case analysis | `analyze-test-case` |
| Script authoring | `write-test-cases` |
| Static checks | `check-test-cases` |
| Execution/evidence reporting | `run-test-cases` |
| Reviewed reusable knowledge | `retain-test-knowledge` |
| Skill updates | `update-skills` |

For an explicitly requested resume of a paused Agent board, read its current revision and call `agent_task_resume` with the original task ID, event ID and expected revision. A progress event never resumes the board, even with `status=running`. This is separate from workflow or run controls; it does not restart Scout.
