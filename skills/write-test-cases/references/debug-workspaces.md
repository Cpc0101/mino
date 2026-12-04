# Local debugging and execution workspaces

These procedures apply only after explicit test-authoring classification; new messages reclassify/rebind per [mino](../../mino/SKILL.md).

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

## Explicit auxiliary probes

For source-less evidence collection, put a module outside `tests/` (for example `probes/surface.py`) with the literal `RUN_PURPOSE = "probe"` and a valid MODEL_POLICY. It may record bounded observations without case assertions. `script_path` still passes static safety admission; do not replace a rejected formal script with inline code to claim case completion. A probe under `tests/` or a known assertion-free business `run(case)` is rejected.

Debug returns `execution_kind=debug`, `result_semantics=auxiliary_probe|case_debug_only`, `formal_case_verdict=null` and separate execution_signals. A completed probe/available note/source-bound debug assertion contributes no formal verdict or native writeback. Only a fixed-revision formal run with complete original mapping and assertion evidence proves a business conclusion.

`debug_case_wait.wait_timeout_sec` is 0–30, separate from command timeout_sec 1–3600. Keep the returned version and original request. Discover one schema and reuse its schema_hash; parameter failures include legal boundaries and operation_executed=false, not product FAIL. Do not guess list/search/reset methods after an error. Multi-account slot/OTP rules: [sessions and authentication](session-authentication.md).

## Checkpoints and formal linkage

checkpoint(script_path,stage=draft|implemented|path_validated) captures source. Implemented requires static check; path_validated requires same-version/path successful evidence_request_id/assertions. Abort-only gap files are not complete. New edits require new checks.

status.authoring_progress lists paths/stages/version drift; formal_runs separately lists real linked formal pass/fail/blockage. These do not replace workflow investigation budgets.

After verified close/resource settlement/push, formal case_run pins full commit, script_targets, and debug_origin={session_id,checkpoint_id}. Nexus reads original path_validated checkpoint, target Scout checks checkout before actions. debug_version_mismatch requires real version repair, not omitting origin. One origin links one case; other cases use own checkpoint/task.

## Verified Web output and refresh boundaries (Scout 0.1.189)

`app.exec` Web stdout is a **2000-character** preview at the executor, not the Python debug-fragment output budget. The current executor slices `str(value)` before transport and emits no `stdout_truncated`, original length, or `parsed` field. A downstream event/artifact cannot recover characters already discarded. Do not describe `ActionResult.data.parsed` as a supported Web exec field. JSON.parse in the page does not create that SDK field.

There is no verified direct complete-stdout endpoint or exec limit override. Prefer source-verified bounded read-only facts/fields and supported structured observation/network contracts; for exec-only text, chunk at the page before the cut, keep stable snapshot/version/offset/total and validate complete reconstruction. Each piece must fit below 2000 characters. Do not refetch a mutating API for each chunk. Exact length 2000 is ambiguous, not proof of completeness; parse failures remain output/evidence gaps, not a guessed business failure. `case.nexus.note` sends structured safe fields (up to 65536 encoded bytes, depth 8, message 500 characters on this Scout), and oversize notes are rejected rather than silently sliced. Large original events may require session_artifact; notes are not an escape hatch for raw credentials.

Every fragment captures local files, removes workspace modules from sys.modules, loads captured bytes, and rebinds top-level module/function aliases. Existing instances, closures and references nested in lists/dicts can retain old code. Reconstruct those objects after flow edits; do not cargo-cult importlib.reload inside the snapshot loader. Compare command workspace_hash/code_hash and changed flow hashes. The isolated real worker verified that a new function is available in the second fragment without manual reload, while a module stashed inside a list stays stale. Config edits still require a new session. This does not establish the cause of an unrelated live AttributeError without its original receipts.

For supported Web, `app.close(); app.launch()` or `debug_case_reset` closes the current context and creates a fresh one when no authentication snapshot is injected. Synthetic-cookie executor reproduction verified retention across commands and zero cookies after close/launch. This is not a server-side logout, global revocation, native cache-clearing guarantee, or permission to reset an unknown write. Use a verified visible logout if server session termination is the expectation. Switching tabs never isolates accounts.

## Incremental notes during long commands

The execute response may be terminal-only, but `case.nexus.note` is recorded immediately as script/note, with an event cursor usable while the original command runs. There is no verified automatic progress_interval option on debug_case_execute. Instrument the existing bounded wait, not a second concurrent debug fragment:

```python
# Inside the original wait loop, at most once per ten seconds:
case.nexus.note("Authentication wait", progress_phase="identity_wait",
                elapsed_ms=elapsed_ms, identity_hash=observed_identity_hash)
```

`phase` is a reserved note keyword: use progress_phase. Read the original session_events with its exclusive from_seq/next_seq cursor; preserve that cursor and filter the original fragment's action bounds/request IDs locally. A page shorter than requested is not EOF; use has_more. Only emitted notes provide progress, not a promise that the runtime observes URL or identity automatically. Use a sanitized source-verified URL path or URL hash, never query tokens/full identity payloads. A note can be visible before command completion, but notes are not business assertions or PASS.
