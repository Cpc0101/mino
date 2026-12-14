---
name: write-test-cases
description: Implement or repair QA cases as native Playwright/Appium specs with the @mino/test 1-line SDK for mino-runner, verified locators, and real expect(...) assertions. Use for explicit business test-script authoring, not product code or ordinary unit tests.
---

# Author native specs with `@mino/test` & `mino-runner`

Preserve original case IDs and expectations; reply in the user's language. Never hardcode passwords, tokens, or OTPs in Git.

## 1. 1-line auth, accounts & OTP with `@mino/test`

Import `test` and `expect` from `@mino/test` instead of `@playwright/test` to get automatic Nexus account leasing, encrypted web auth snapshot caching, live OTP fetching, and taint isolation:

```ts
import { test, expect } from '@mino/test';

test('LOGIN-01: member signs in and opens dashboard', async ({ page, mino }) => {
  const { account } = await mino.auth(page, {
    role: 'member',
    login: async (acc) => {
      await page.goto(`${process.env.BASE_URL}/login`);
      await page.getByLabel('Email').fill(acc.email || acc.username);
      await page.getByLabel('Password').fill(acc.password);
      await page.getByRole('button', { name: 'Continue' }).click();
      const { code } = await mino.otp({ accountId: acc.accountId });
      await page.getByLabel('Verification code').fill(code);
      await page.getByRole('button', { name: 'Verify' }).click();
    },
  });

  await page.goto(`${process.env.BASE_URL}/dashboard`);
  if (await page.getByText('Account suspended').isVisible()) {
    await mino.markTainted(account, 'account suspended in staging');
    throw new Error('Test account suspended');
  }
  await expect(page.getByRole('heading', { name: 'Dashboard' })).toBeVisible();
});
```

### `@mino/test` runtime primitives

- `mino.auth(page, { role, login })` — leases a Nexus account for `role`, restores a valid encrypted web auth snapshot when cached, or runs `login` once and persists a fresh snapshot.
- `mino.account({ role })` — leases a Nexus account directly (for API, mobile, or desktop specs) without web storage state caching.
- `mino.otp(account)` — fetches the live OTP/TOTP code for a leased account via Nexus.
- `mino.markTainted(account, reason)` — quarantines a broken/locked account in Nexus so future runs skip it.
- `mino.release(account)` — releases a lease early (leases also auto-release on teardown).

Use MCP `resource_account_list` / `resource_account_otp` when inspecting pool roles or debugging manually before writing specs.

## 2. `mino-runner` spec rules (`native/` layout)

1. **Exact 1:1 filename & lockfile discipline**:
   - Place each case in exactly one `<CASE_ID>.spec.ts` under `native/` or `native/tests/**` (duplicate or missing files fail the case).
   - Keep `native/package.json` and `native/package-lock.json` committed (`mino-runner` hashes the lockfile and runs `npm ci --ignore-scripts`).
   - Never commit `test.only` (`mino-runner` enforces `--forbid-only --workers=1 --retries=0 --trace=retain-on-failure`).
2. **Real `expect(...)` assertions & COS attachments**:
   - Assert every required business outcome with deterministic Playwright `expect(...)` checks (`mino-runner`'s reporter captures every `expect` step into `MINO_RUNNER_RESULT_JSON:`).
   - Attach evidence via `testInfo.attach(...)` using supported MIME types (`image/png`, `application/zip`, `application/json`, `text/html`); `mino-runner` hashes and uploads them to centralized COS.
3. **Normalized runtime env vars (multi-platform)**:
   - **Web**: read `process.env.BASE_URL`.
   - **Mobile (`ios` / `android`)**: connect Appium specs via `process.env.APPIUM_SESSION_URL` (managed per run by `mino-runner`), read `process.env.APP_BUNDLE_ID`, and use normalized device IDs (`MINO_DEVICE_SN` / `DEVICE_SN` / `APPIUM_UDID`, `IOS_UDID` / `SIMULATOR_UDID` on iOS, `ANDROID_SERIAL` on Android — Fabric `<node_id>:` prefixes are stripped automatically).
   - **Desktop (`platform="desktop"`, target `local:desktop-1`)**: read `process.env.MINO_DESKTOP_APP`, `process.env.MINO_APP_PATH`, `process.env.MINO_BUNDLE_ID`, `process.env.MINO_DESKTOP_DRIVER`, and `process.env.MINO_DESKTOP_OS`. Launch Electron apps via Playwright `_electron.launch({ executablePath: process.env.MINO_APP_PATH })` (`--desktop-driver electron` or `auto` without Appium), or connect native macOS/Windows apps to `process.env.APPIUM_SESSION_URL` (`--desktop-driver mac2` / `windows`). Failed desktop cases without a PNG attachment automatically capture a fallback OS screenshot (`desktop-failure.png`).

## 3. Local verification → fixed 40-char SHA

1. Run `mino-runner check --json` to confirm Node, npm, Playwright browsers, and mobile/desktop drivers.
2. Run a local dry-run to verify locators and assertions (dry-runs are **never** formal PASS):
   ```bash
   mino-runner run --run-id local-check --repo "$PWD" --sha "$(git rev-parse HEAD)" \
     --platform <web|ios|android|desktop> [--app-path <path_or_bundle_id> --desktop-driver auto] \
     --cases <CASE_ID>
   ```
3. Selectively commit and push to obtain a fixed 40-char Git SHA (see [delivery and Git](../mino/references/delivery-and-git.md)), then execute formally via `fabric_run` in `run-test-cases`.

## 4. Authoring quality rules & optional enterprise references

- Never invent controls, credentials, or source expectations; never alter expectations to manufacture PASS.
- Never silently substitute Computer Use or ad-hoc local automation for formal verification.
- **Enterprise locked-source mode (`MINO_MCP_TOOL_MODE=progressive`)**: When authoring against locked multi-source workflows, use `analyze-test-case` for unanalyzed manual sources, `design-test-cases` for new requirements, and preserve existing workflow bindings (use audited `agent_task_reconfigure` for mode corrections; see [phase reuse](../mino/references/guide-reuse-the-correct-task-phases.md)). Load deep references only when needed: [full-set gates](references/guide-full-set-and-formal-gates.md), [session/auth](references/session-authentication.md), [source calibration](references/source-runtime-calibration.md), [product context](../product-context/SKILL.md), [tool knowledge](../tool-knowledge/SKILL.md), and [quality standards](../quality-standards/SKILL.md).
