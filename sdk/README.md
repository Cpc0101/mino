# `@mino/test`

Zero-dependency TypeScript/Node SDK and Playwright fixtures for Mino's run-scoped runtime API:
- **Account pool leasing & automatic teardown** (`mino.account()`, `mino.release()`, `mino.markTainted()`, `mino.releaseAll()`)
- **Automated OTP resolution** (`mino.otp()`, `mino.otpResult()`)
- **Encrypted web auth snapshot caching** (`mino.auth()`, `mino.restoreAuth()`, `mino.saveAuth()`, `mino.invalidateAuth()`)

Works seamlessly inside `mino-runner` (reads the `0600` `MINO_RUNTIME_FILE` automatically without exposing tokens in OS environment variables) and falls back cleanly to local `MINO_ACCOUNT_*` variables for offline dry-runs.

## Install

```sh
npm install --save-dev @mino/test
```

`@playwright/test` is an optional peer dependency; importing `{ mino, createMinoClient }` works without Playwright installed (for Appium, WebdriverIO, Electron, or Node scripts).

## 1-Line Web Auth with Playwright Fixtures

```ts
import { test, expect } from "@mino/test/playwright";

test("authenticated checkout", async ({ page, mino }) => {
  const { account, restored } = await mino.auth(page, {
    role: "buyer",
    origin: process.env.BASE_URL,
    verify: async () => {
      await page.goto(`${process.env.BASE_URL}/dashboard`);
      return !page.url().includes("/login");
    },
    login: async (acc) => {
      await page.goto(`${process.env.BASE_URL}/login`);
      await page.getByLabel("Email").fill(acc.email);
      await page.getByLabel("Password").fill(acc.password);
      await page.getByRole("button", { name: "Sign in" }).click();
      await expect(page).toHaveURL(/\/dashboard/);
    },
  });

  // First run executes `login()` and saves an origin-scoped encrypted snapshot.
  // Subsequent runs restore cookies + localStorage + sessionStorage and skip `login()`.
  // If `verify()` returns false, `@mino/test` invalidates the stale snapshot and re-runs `login()`.
  // Fixture teardown automatically releases every leased account.
});
```

To taint leased accounts automatically when a test fails, create a customized test fixture:

```ts
import { test as base } from "@playwright/test";
import { createMinoTest } from "@mino/test/playwright";

export const test = createMinoTest(base, { autoTaintOnFailure: true });
```

## Multi-Account & OTP Flows

```ts
import { test, expect } from "@mino/test/playwright";

test("buyer and seller transfer with OTP", async ({ page, mino }) => {
  const buyer = await mino.account({ role: "buyer", slot: "buyer" });
  const seller = await mino.account({ role: "seller", slot: "seller" });

  await page.getByRole("button", { name: "Send verification code" }).click();
  const code = await mino.otp(buyer, { timeoutMs: 30_000, subjectContains: "Verification" });
  await page.getByLabel("OTP").fill(code);

  // Mark an account tainted immediately if its state is corrupted:
  // await mino.markTainted(seller, "Account locked during checkout");
});
```

## Appium / Desktop / Standalone Node Usage

```ts
import { createMinoClient } from "@mino/test";

const mino = createMinoClient();
try {
  const account = await mino.account({ role: "qa", env: "staging" });
  // Drive Appium / Electron / native desktop app using account.username, account.password
  const otp = await mino.otp(account, { lookbackSeconds: 60 });
} finally {
  await mino.releaseAll();
}
```

## Config Resolution Order

1. Explicit constructor options: `createMinoClient({ runtimeUrl, token })`
2. `MINO_RUNTIME_FILE` (`0600` JSON staged by `mino-runner`: `{ url, token, run_id, platform, base_url }`)
3. `MINO_RUNTIME_URL` + `MINO_RUNTIME_TOKEN` (or `MINO_UPLOAD_TOKEN`)
4. Local offline fallback via `MINO_ACCOUNT_*` (`MINO_ACCOUNT_ID`, `MINO_ACCOUNT_USERNAME`, `MINO_ACCOUNT_EMAIL`, `MINO_ACCOUNT_PHONE`, `MINO_ACCOUNT_PASSWORD`, `MINO_ACCOUNT_OTP`)
