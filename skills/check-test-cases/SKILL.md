---
name: check-test-cases
description: Statically check MinoScout business test scripts using mino-scout check for case isolation, APIs, imports, source mapping, and ineffective assertions. Use during QA-script authoring/delivery, not ordinary product unit tests; static success does not prove device execution or business PASS.
---

# Check test scripts

Follow [delivery/Git](../mino/references/delivery-and-git.md) for each script batch: check, selective commit/push, verify full remote SHA, and report actual phase outcomes. Read [feedback-driven review](../mino/references/feedback-driven-review.md) for page-only assertions/full-set gaps.

The only static checker is Scout's `mino-scout check`; case_isolation is a finding type, not an independent bundled Python checker. Debug fragments require syntax but not commit/full-source mapping/business assertions; complete formal cases still require the following gates. Never add empty assertions to make drafts pass.

## Script-push gate

```bash
mino-scout check --require-cases .
```

Run at repository root before any script push. Fix error/warning findings and rerun; both cause nonzero exit. Info describes boundaries and is not actionable. Every CASE_SOURCE produces source_remote/info because static checking does not read remote source; keep it, not remove source/switch to YAML/repeat execution merely to silence it.

Dynamic source mappings/locators/assertions/device behavior still need target Scout execution/evidence. Static success means no errors/actionable warnings, not business PASS.

## Full-set gate

Static check and `case_ids=[]` only inspect/expand existing files. For “all cases,” compare actual tests/**/<case_id>.py and dependencies with locked expected_units using agent_workflow_get.coverage:

- missing must be empty for full implementation; verification_missing means formal validation still needed or explicitly unverified.
- all_implemented proves complete scripts; all_verified proves formal full-set PASS. implementation_complete/verification_complete mean no untreated items in that phase and may include blocked_units; complete is only an implementation_complete alias.
- Check each expected artifact/dependency, formal static admission, CASE_ACTIONS/CASE_KNOWLEDGE, and compound-expectation obligations. Blocked/failed/deferred evidence explains a gap, not implementation success.
- Never infer total from files, delete expectations, or use empty wrappers/central dispatchers to close differences.
- Report implemented/expected_total, path-validated/expected_total, formally-passed/expected_total separately.

Static structure, coverage, and Scout execution evidence are independent gates.

After changes to cases/CASE_SOURCE/config/pages/flows/scripts:

```bash
mino-scout check .
```

Before delivery:

```bash
mino-scout check --require-cases .
```

Requires installed Scout 0.1.150+. The command inspects repository source without importing/executing it or touching devices; it is not a portable standalone Python checker. English output:

```text
<path>:<line>: [<finding>] <message>
<path>:<line>: [<finding>/warning] <message>
<path>:<line>: [<finding>/info] <message>
```

Exit 1 for error/warning, 0 for info only. Resolve warning-related dynamic gaps through supported verification, then rerun the gate; info does not require elimination.

## Findings and repairs

| Finding | Repair |
|---|---|
| case_isolation | Put business prep/do/check, source_ref, assertions, and case-specific blockers directly in that file's run(case); shared modules contain mechanisms/calculations only |
| forbidden | Replace device libraries/subprocess/threads/exec/eval/platform branches with app APIs/app.exec and locator_spec platform cells; no script concurrency |
| reuse | Replace time.sleep/imaplib/direct-model calls with scout.wait/otp/llm/app.expect |
| case_attr | Initialize app with case.init(case.config.KEY); device actions belong on app |
| case_init | First argument must be case.config.KEY; only supported extra keyword is web_resolution for resolution cases |
| step_title | Give prep/do/check a concrete textual title |
| prep_missing/prep_reason | Provide actual preparation or a specific reason none is needed |
| config_missing/config_invalid | Root config.yaml with apps/platform and valid app references; use repo-config |
| page_layout | Place pages in pages/APP_KEY matching config |
| syntax/entry_missing/entry_signature | One synchronous module-level run(case) |
| import_missing/import_symbol_missing | Repair local file/symbol/import references |
| page_missing/control_unknown/locator_missing | Use verified current Scout hierarchy evidence, not guessed selectors |
| check_empty/check_no_assertion | Execute registered assertions for original expectations |
| model_implicit/model_policy | Deterministic checks by default; semantic exceptions need allow_model=True and literal MODEL_POLICY purpose/reference/budget, including helper calls |
| check_page_only | Add actual business text/state/count/data assertions; page arrival belongs in prep/action |
| assertion_constant | Compare observed actual values with source expectations, not equal constants |
| check_assertion_unresolved | Verify helper's assertion/result in actual check execution |
| source_remote/info | Keep CASE_SOURCE and verify frozen-source mapping and actual assertion coverage at runtime; not a defect |
| source_dynamic/source_unmapped warning | Verify dynamic coverage in execution records; unknown is not PASS |
| source_*/expectations_missing | Repair source configuration/reference IDs/types/coverage; do not delete expectations |
| cases_missing | Continue implementation; configuration is not completed cases |

## Case isolation

Each case file declares literal CASE_SOURCE and one synchronous run(case). Its run directly owns business prep/do/check, source_ref, assertions, and its own concrete note/fail/ScriptAbort paths. No empty placeholders, run_case(case,id), articulated-case dispatcher, handler table, case-key/number dispatch, or centralized BLOCKED table.

Shared flows/scripts accept app/page/scout/plain values, not the entire case. They do not call nexus prep/do/check/note/fail/assert_equal, hold case IDs/dispatchers, or decide source expectations/blockers/final verdicts. If a helper needs a case ID to decide behavior, move that business logic into each case.

## Boundaries and semantic review

New cases are Python+CASE_SOURCE; YAML remains legacy runtime compatibility only. Static success does not prove locators/accounts/OTP/assertions/device execution. Dynamic helpers/source_ref remain Python and require evidence, not a new fixed action language. Write locator_spec only from current debug/formal Scout nodes/hierarchy_text and verify it on the device. Missing CLI means onboarding gate 3, not a bare documentation link.

Review [session/authentication](../write-test-cases/references/session-authentication.md): chat/session distinction, old leases, current authenticated identity before writes, HTTP/business errors before taskId waits, login versus interest onboarding, nonparallel OTP, explicit inputs, and isolated run/attempt/request outputs. Missing fields/capabilities stay unknown. These semantics are not guaranteed by static checking; read actual Scout receipts/assertions. Skill-document validation is repository development, not business QA and needs no UI cases.
