## Ownership and prerequisites

Read [testing extensions](../../mino/references/testing-extensions.md), [feedback review](../../mino/references/feedback-driven-review.md), [execution discipline](../../mino/references/execution-discipline.md), and [session/authentication](../../write-test-cases/references/session-authentication.md) when relevant.

MCP triggers/reads runs; local Scout operations use CLI. Nexus indexes/leases/projects; Scout checks out/executes/retains full records; Workbench forwards original Scout details. Formal task/attempt source/output persists separately from authoring. Remote Scout is formal-only. Formal runs do not inherit debug authentication; account_id constrains leasing, not login proof. Use actual session_record paths, not authoring directories for output.

Target UI actions/evidence use case_run → Scout, not Computer Use/browser/Playwright/adb/Appium/WDA/manual gestures. Briefly announce cases/device/environment. Resource gaps follow [test assets](../../mino/references/test-assets.md); authorized preparation continues independent cases and is not PASS.

### Structured admission, no spinning

Report returned blocking_code/busy_task_id/exact lane/run/sn; Web total/free/web_parallel_full or physical executable; retryable and release/wait condition; and rejected versus queued. Do not invent attribution or call a specific busy resource an unavailable entire node.

Identical blocker/resource without changed evidence forbids repeated case_run/admission/recheck/recovery. Normal capacity contention on a queueable target belongs to Nexus: submit once, preserve the receipt, and let independent free targets proceed. A rejected non-queueable target or unresolved isolation needs concrete facts and an unblock condition. execution_started=unknown stops writes; recovery preserves the original identity and evidence, without unchanged loops.
