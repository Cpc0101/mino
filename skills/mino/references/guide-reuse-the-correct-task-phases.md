## Reuse the correct task phases

[中文参考](guide-reuse-the-correct-task-phases-zh.md). English is the maintained agent reference.

| Situation | Route | Do not |
|---|---|---|
| Locked cases, implemented scripts, execute/reuse request | Recover original `workflow_id`, then `case_run` | Source reread, bootstrap/draft/init, analysis/design/authoring |
| Changed requirements/acceptance criteria | `agent_workflow_execution(action=impact)`, affected/unknown units, targeted revision and rerun | Rebuild workflow or reinterpret everything |
| Receipt proves script failure | `coverage.next_actions` authoring/repair_script, then rerun that case | Redesign requirements or all cases |
| Requirements but no cases | analysis → case_design → authoring → verification | Skip design and run |
| Existing manual-case source | case_source_read → agent_workflow_init → authoring → verification | Author before locking source |
| Traversal/exploration without individual cases | exploration | Claim locked-suite formal PASS |

Plans reflect actual work, not six mandatory phases. Execute-only uses `intent="execute_only"`; report the actual `activity_plan`. Nexus validates dependencies and rejects analysis/authoring reentry on locked implemented execute-only work. Older unplanned tasks may register their plan in `agent_task_event`; otherwise the board infers it from linked next_actions. Plan order is not completion evidence.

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
