---
name: check-test-cases
description: Statically and locally verify native Playwright/Appium QA specs and mino-runner host readiness (lockfile hygiene, 1:1 CASE_ID filenames, forbid-only, real expect assertions, and dry-run checks) before pushing a fixed SHA for CCG Fabric execution. Use during QA-script authoring/delivery, not ordinary product unit tests; static/dry-run success does not prove formal PASS.
---

# Check test scripts (`mino-runner` + native Playwright/Appium)

Follow [delivery/Git](../mino/references/delivery-and-git.md) for each script batch: check host readiness and spec hygiene, selectively commit/push, verify the full 40-char remote SHA, and report actual phase outcomes. Read [feedback-driven review](../mino/references/feedback-driven-review.md) for page-only assertions or full-set gaps.

## Pre-push readiness & static gates

Run at repository root before pushing a fixed SHA for `fabric_run`:

```bash
mino-runner check --json
```

Confirm `ready: true` and the target `platforms.<web|ios|android|desktop>` flag is `true` (Playwright browsers for Web, `appium`/`adb`/`xcrun`/`simulators` for Mobile, and `desktop.drivers` for Desktop).

Then validate the `native/` project structure and specs:

1. **Lockfile & dependencies**: `native/package.json` and `native/package-lock.json` are committed and in sync (so `mino-runner` can run deterministic `npm ci --ignore-scripts`).
2. **Exact 1:1 case mapping**: Each locked `CASE_ID` maps to exactly one unique `<CASE_ID>.spec.ts` under `native/` or `native/tests/**` (no duplicate or missing case files).
3. **No `test.only` / no hardcoded secrets**: Verify no `test.only` (`mino-runner` enforces `--forbid-only`), no hardcoded passwords/tokens/host paths, and env vars (`BASE_URL`, `APPIUM_SESSION_URL`, `MINO_DEVICE_SN`, `MINO_APP_PATH`, etc.) are consumed dynamically.
4. **Typecheck & spec listing**:
   ```bash
   (cd native && npx playwright test --list)
   ```
5. **Real assertions**: Every spec contains real Playwright `expect(...)` assertions covering original source expectations and attaches visual/trace evidence (`testInfo.attach(...)`) where required. Empty assertions, arrival-only checks, or constant-equality checks are invalid.
6. **Optional local dry-run** (never claimed as formal PASS):
   ```bash
   mino-runner run --run-id local-check --repo "$PWD" --sha "$(git rev-parse HEAD)" --platform <web|ios|android|desktop> --cases <CASE_ID>
   ```

## Full-set gate

Local file checks only inspect existing files. For "all cases", compare actual `native/**/<CASE_ID>.spec.ts` files against locked `expected_units` using `agent_workflow_get.coverage`:

- `missing` must be empty for full implementation; `verification_missing` means formal `fabric_run` verification is still needed or explicitly unverified.
- `all_implemented` proves scripts are written; `all_verified` proves formal full-set PASS.
- Never infer total scope from file counts, delete source expectations, or use empty wrappers/central dispatchers to mask missing cases.
- Report `implemented/expected_total`, `dry-run-validated/expected_total`, and `formally-passed/expected_total` separately.

Static checks, local dry-runs, and formal CCG Fabric execution evidence in COS/Nexus are independent gates. Only formal `fabric_run` runs (`framework_status == "completed"`) with verified per-case assertions and centralized COS/Nexus evidence prove business PASS.
