---
name: write-test-cases
description: Implement or repair existing manual QA cases as native Playwright/Appium specs compatible with mino-runner with source mapping, verified locators, and effective assertions. Use for explicit business test-script authoring, not product code or ordinary unit tests; source analysis uses analyze-test-case.
---

# Author test scripts progressively (Native Playwright/Appium + `mino-runner`)

Preserve original case text/IDs and answer in the user's language.

## Scope first

This skill is for implementing/repairing case scripts, not executing already implemented locked cases. Unanalyzed, unlocked manual sources use `analyze-test-case`; new requirements use `design-test-cases`. Reuse locked expected_units, source snapshot and workflow; only new full-set authoring machine-reads and locks the original complete list. Never infer totals from tests/ or case_ids=[]. Read [formal/source gates](references/guide-full-set-and-formal-gates.md) when establishing that binding.

Completed manual cases are authoring inputs, not implemented scripts. Completing requested testing from clearly supplied manual cases includes missing-script implementation as necessary preparation unless explicitly forbidden or restricted to a specified fixed script/revision; do not ask again for authoring authorization. Missing bindings first need bounded recovery of the original work package and authorized repository/published mappings, not an assumption of missing scripts. When authoring is already authorized, implement only proven missing units from coverage.next_units without rereading/reinitializing the locked source or adding requirement analysis. A human correction of a wrongly execute-only task uses [audited same-task agent_task_reconfigure](../mino/references/guide-reuse-the-correct-task-phases.md); only its successful same-task full + authoring response synchronizes an active task-bound local profile to testing. `agent_task_unlink` removes only proven wrong associations. Match the current source identity, not project/title or an old CSV; a new QA without a matching source lock reads and locks its own full source. Preserve the original task/board/workflow, source/scope/order/inputs, fixed in-flight revisions, receipts and all unknown-write recovery IDs. A local profile change or agent_task_event is not a control-plane mode correction.

## Native Playwright/Appium specs for `mino-runner`

For CCG Fabric + `mino-runner` repositories (`native/` subdir by default), write standard Playwright Test TypeScript specs compatible with `mino-runner run --cases <ID1,ID2> ...`:

1. **Exact 1:1 filename & lockfile discipline**:
   - Place each case in exactly one `<CASE_ID>.spec.ts` under `native/` or `native/tests/**` (duplicate or missing filenames cause `mino-runner` to fail the case cleanly).
   - Keep `native/package.json` and `native/package-lock.json` committed so `mino-runner` hashes the lockfile and installs deterministically via `npm ci --ignore-scripts`.
   - Never commit `test.only` (`mino-runner` runs with `--forbid-only --workers=1 --retries=0 --trace=retain-on-failure`).
2. **Real `expect(...)` assertions & standard attachments**:
   - Register deterministic Playwright `expect(...)` assertions for every required business expectation; `mino-runner`'s reporter captures every `expect` step (title, pass/fail, line, error) into `MINO_RUNNER_RESULT_JSON:`.
   - Attach evidence with supported MIME types (`image/png`, `application/zip`, `application/json`, `text/html`) via `testInfo.attach(...)`; `mino-runner` hashes and uploads them to centralized COS via Nexus presign/proxy.
3. **Consume normalized runtime env vars (never hardcode secrets or host paths)**:
   - Web: read `process.env.BASE_URL`.
   - Mobile (`ios` / `android`): connect via `process.env.APPIUM_SESSION_URL` (managed per run by `mino-runner`), read `process.env.APP_BUNDLE_ID`, and use normalized device IDs (`MINO_DEVICE_SN` / `DEVICE_SN` / `APPIUM_UDID`, plus `IOS_UDID` & `SIMULATOR_UDID` on iOS or `ANDROID_SERIAL` on Android — Fabric `<node_id>:` prefixes are already stripped).
   - Desktop (`platform="desktop"`, target `local:desktop-1`): read `process.env.MINO_DESKTOP_APP` / `MINO_APP_PATH` / `MINO_BUNDLE_ID` / `MINO_DESKTOP_DRIVER` / `MINO_DESKTOP_OS`. Launch Electron apps directly with Playwright `_electron.launch({ executablePath: process.env.MINO_APP_PATH })` (`--desktop-driver electron` or `auto` without Appium), or connect native macOS/Windows specs to `process.env.APPIUM_SESSION_URL` under `--desktop-driver mac2` / `windows`. Failed desktop cases without a PNG attachment automatically capture a fallback OS screenshot (`desktop-failure.png`).
   - Keep accounts, tokens, and OTP policies in Nexus (`resource_account_*` / `resource_account_otp`), never in Git.
4. **Verify locally, then push a fixed 40-char Git SHA**:
   - Run `mino-runner check --json` to confirm Node/npm/Playwright/mobile/desktop readiness.
   - Run a local dry-run with `mino-runner run --run-id local-check --repo "$PWD" --sha "$(git rev-parse HEAD)" --platform <web|ios|android|desktop> [--app-path <path_or_bundle_id> --desktop-driver auto] --cases <CASE_ID>` to verify real assertions and artifacts (local dry-runs do not claim formal PASS).
   - Follow [delivery/Git](../mino/references/delivery-and-git.md): selectively commit, push, verify remote 40-char SHA, and hand off to `run-test-cases` for formal `fabric_run`.

## Authoring discipline & quality gates

1. One spec file owns one business case, preserves original case IDs and expectations, and registers actual `expect(...)` assertions. Do not invent controls, accounts, credentials, or source expectations.
2. Prefer deterministic text/state/count/value assertions. Do not use silent ad-hoc Computer Use or retired `mino-scout` / `debug_case` / `case_run` paths.
3. Use local `mino-runner run` dry-runs only to verify locators and assertions during authoring, never to claim formal PASS. Fix only evidenced issues, push the fixed 40-char SHA, and run formally via `fabric_run` in `run-test-cases`.

## Read only the needed extension

Fixture availability is current scoped evidence, not an account-table role label. User corrections and verified owner-as-admin mappings supersede old "no administrator" assumptions; the same account may have different roles in different teams. Check the actual team, membership, subscription and asset/job preconditions before declaring a fixture blocker. A `blocked()` call must cite the specific missing state and evidence; do not prewrite unconditional blockers or batch-label untouched cases BLOCKED.

If supported by the deployed schema, `agent_guide(section="extensions",topic=<needed topic>)` provides one server contract, not the full guide; otherwise use the available brief contract. Existing references: [debug workspaces](references/debug-workspaces.md), [session/authentication](references/session-authentication.md), [runtime data/flows](references/runtime-data-and-flows.md), [long flows](references/guide-long-flows.md). Missing reusable inputs use the authorized asset/preparation path; unknown writes are recovered, not replayed.

Report batches and concrete gaps alongside required immediate formal receipts, deduplicated by receipt_id. Detailed testing_plan evidence stays in Workbench; its board does not replace required receipts. Don't alter the source to manufacture PASS. `all_implemented` proves scripts written, not tests passed; incomplete verification is a non-final delivery. Client continuation budgets bound calls/text/time and do not cancel server execution or prove completion.

## Source understanding and tool contracts

For new/changed requirements or missing page-entry knowledge, read [product context](../product-context/SKILL.md) before UI probing. For the selected Feishu/Figma operation use [tool knowledge](../tool-knowledge/SKILL.md); installed CLI contracts and frozen source versions are authoritative. Existing execute-only work never rereads these sources.

Source/UI drift, mapping repair or stalled probes: read [source/runtime calibration](references/source-runtime-calibration.md). This does not activate a testing workflow for product development.

## Source authority for conflicting expectations

Apply [source authority](../product-context/references/source-authority.md) before treating a source disagreement as a blocker. Functional logic: confirmed chat > PRD > technical > Figma > cases. UI interaction: confirmed chat > Figma > PRD > technical > cases. Preserve the decision audit; same-rank conflicts need explicit replacement evidence, not timestamps or runtime behavior. Only unresolved decisions block dependent cases. Frozen source/revision changes use the supported change mechanism, not silent baseline edits.

## Case-first and standards

For new work apply [case-first execution](../mino/references/case-first.md) and [user standards](../quality-standards/SKILL.md). Freeze the whole source but prepare only the current case; ask immediately for business gaps, read the answer inbox at boundaries and verify before resuming affected cases. Native third-party sources use [official entrypoints](../tool-knowledge/SKILL.md), not Mino execution proxies. Existing execute-only source/script/profile bindings remain unchanged.
