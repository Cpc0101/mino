# Local debugging and execution workspaces

[中文翻译](debug-workspaces-zh.md). These procedures apply only after explicit test-authoring classification; new messages reclassify/rebind per [mino](../../mino/SKILL.md).

## Two workspaces

Agent edits existing local authoring app project (config/tests/pages/flows). debug_case requires local Scout access, without Git checkout/reset/commit. Cross-host authoring/sync is not assumed; remote Scout runs formal cases only.

```text
<Scout configuration>/accounts/<profile>/workspaces/execution/<task_id>/
  records.sqlite3
  artifacts/<attempt_id>/
  attempts/<attempt_id>/
    source/
    output/
```

records stores all attempt events/summaries/fragment requests; artifacts stores screenshots/trees/large facts; source is fixed formal Git checkout, not debug source; output is generated files/process cwd. case.workspace refers to authoring during debug, source during formal; case.output_dir is outputs. Actual session_record paths govern, not guessed config roots. Legacy records stay readable/unmoved.

## Sessions and commands

Read [session/authentication](session-authentication.md) for resumes/leases/OTP. Same chat/directory/sn is not same session. Reuse original session/request facts before opening/closing.

Use actual guide/schema, local mino-scout status, and MCP node/device IDs. debug_case receives absolute workspace/app_id/app_key/environment/stable request. Startup is asynchronous: poll status to ready before fragments.

debug_case_execute uses same session_id/new request and exactly one of code (Python statements with case/app) or workspace-relative .py script_path (run(case) entry when present). Initial observation:

```python
app.launch()
app.hierarchy()
app.screenshot()
```

Later fragments observe retained state without unnecessary launch. Debug does not implicitly run project/case pretest/posttest; explicitly call required preparation. Variables/app context persist; pages/local functions refresh per fragment, old instances need recreation. Config changes need a new session.

Record workspace_hash/code_hash/file hashes/action scope/assertions. Supplied workspace_hash rejects unexpected changes; omission captures at execution start. observed means fragment completion; assertions_passed covers only that fragment, not formal case PASS/new-source validity.

Same request redelivery preserves parameters and reads result; changed parameters require new ID. One active fragment/session. timeout_sec 1..3600 (default 60) bounds command, not total session life. Judge original command started/finished/budget, not session elapsed. Ready/idle may retain leases.

- debug_case_cancel: cancel original command; cooperative stop may retain scene, forced process stop interrupts session/preserves isolation.
- debug_case_reset: explicitly close/relaunch app and clear variables, retaining leases/evidence, not clearing cache.
- debug_case_close: durable close request; verified Scout stop precedes resource settlement. Request acceptance is not release.

Ordinary errors allow repair/next fragment. Unknown writes permit evidence reads only, not swallowed failures/new IDs/reset replay. Disconnect/restart/forced cancellation/TTL is not release proof. Preserve close errors; read original resources and obtain Scout stop/Nexus release receipts before declaring release. Do not recreate sessions to bypass isolation.

Formal runs close/reconcile debug, check/commit full dependencies/fixed SHA, and start reproducible independent state. No debug variables/browser context/partial conclusions transfer.

## Checkpoints and formal linkage

checkpoint(script_path,stage=draft|implemented|path_validated) captures source. Implemented requires static check; path_validated requires same-version/path successful evidence_request_id/assertions. Abort-only gap files are not complete. New edits require new checks.

status.authoring_progress lists paths/stages/version drift; formal_runs separately lists real linked formal pass/fail/blockage. These do not replace workflow investigation budgets.

After verified close/resource settlement/push, formal case_run pins full commit, script_targets, and debug_origin={session_id,checkpoint_id}. Nexus reads original path_validated checkpoint, target Scout checks checkout before actions. debug_version_mismatch requires real version repair, not omitting origin. One origin links one case; other cases use own checkpoint/task.
