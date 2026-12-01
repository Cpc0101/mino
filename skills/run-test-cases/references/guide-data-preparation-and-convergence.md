## Data preparation and convergence

[中文参考](guide-data-preparation-and-convergence-zh.md). English is the maintained agent reference.

Use workflow start/finish/budgets for investigations, not ordinary polling. Facts, not labels/memory absence, determine missing data. Agent chooses reuse/explicit preparation/substitute within authorization; flows do not autonomously replenish. Unknown creation is reconciled against the same attempt; identical blockers without new facts are not rerun. Continue independent units and separately report analysis/scripts/preparation/formal verification.

1. resource_account_select(project/env/app/data_requirements) returns candidates even without memory; match identity/environment, inventory is a clue.
2. case_inputs supplies account_id/model/object references by case ID/path. Read data_missing from actual cases output.
3. Choose an explicit preparation script from observed need; new case_run source_context={parent_task_id,purpose:prepare,data_need} with same account_id. Nexus does not choose data actions.
4. Read data_outputs, verify account/object/actions/assertions. Objects may exist after failed preparation; output alone is not preparation PASS. Unknown writes reconcile original attempt.
5. resource_account_data_save confirmed objects/source_task_id; resume original case with NEW client_request_id, purpose:resume/parent_task_id, same account/object. Restart script from entry, not old UI handles; preserve original task verdict.
6. Set goals/budgets; no repeated same-gap account requests/whole-case reruns. Budget exhaustion reports gaps/next steps while independent cases continue. Preparation never enters formal PASS/FAIL.
