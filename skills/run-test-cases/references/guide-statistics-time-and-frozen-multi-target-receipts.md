## Statistics, time, and frozen multi-target receipts

[中文参考](guide-statistics-time-and-frozen-multi-target-receipts-zh.md). English is the maintained agent reference.

Separate statistics.formal/authoring/preparation/unclassified; formal.pass_rate is null without valid judgment, not 0/100%. Refused/blocked/skipped/cancelled/unverified stay distinct. completed is terminal, executed needs script evidence; execution_started=no alone does not prove script body absent.

Case executions, source expectations, registered assertions, auxiliary assertions, requested_total, selected total, and original total are different metrics. Inspect cases_reported/cases_missing. Bind conclusions to same task/session/attempt/revision/source_hash/record times. Preparation/resume/historical partial evidence remain separate; do not merge them into original/current PASS.

Use actual timezone-aware statistics.timing; missing times are not provided. submitted/synchronized/generated times are not actual execution start/end. “Latest” uses real record time/identity, not task ID/file mtime/current HEAD. result_status determines formal verdict; preparation/probe done means ended only.

Freeze a batch's full SHA once, not a drifting branch per case. Source changes use supported impact/revision generation in the same workflow, preserving old receipts; new inputs/environment/targets need new admission. Full target_matrix is required for cross-app/environment/build scope. Reduce only the latest matching owner/project/workflow/source-read/hash/admission/target/SHA/input receipts; historical other-task PASS cannot fill current gaps. New admission reopens old success; all case targets need evidence.

Check case_body_started/execution_evidence.admission/source atom_counts/knowledge required_refs-used_refs/contract_hash/source_text_hash/actual build. Report implemented/executed/fully_judged/formal_verified separately. Worker/debug/preparation/acceptance/screenshots do not establish formal body/PASS. Old-contract reports are not upgraded by inference. Knowledge-use bindings do not prove every semantic interpretation correct.
