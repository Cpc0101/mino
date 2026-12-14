import assert from "node:assert/strict";
import fs from "node:fs";
import http from "node:http";
import { createRequire } from "node:module";
import os from "node:os";
import path from "node:path";
import test from "node:test";

import {
  MinoAccountUnavailableError,
  MinoConfigError,
  MinoError,
  MinoHumanOtpRequiredError,
  cookieMatchesOrigin,
  createMinoClient,
  createMinoTest,
  filterStorageState,
  mino,
  normalizeOrigin,
  resolveRuntimeConfig,
  test as lazyPlaywrightTest,
} from "../dist/esm/index.js";

const require = createRequire(import.meta.url);

function makeTempDir() {
  return fs.mkdtempSync(path.join(os.tmpdir(), "mino-sdk-test-"));
}

/**
 * Validates saved auth payload with the same rules as MinoNexus
 * `mino_nexus/resources/web_auth_snapshots.py::validate_payload`.
 */
function assertNexusValidAuthPayload(body) {
  const expectedOrigin = new URL(body.origin).origin;
  const host = new URL(expectedOrigin).hostname.replace(/^\[|\]$/g, "").toLowerCase();

  assert.ok(["username", "email", "phone"].includes(body.identity_field), `bad identity_field: ${body.identity_field}`);
  assert.ok(typeof body.identity_value === "string" && body.identity_value.length > 0);

  const state = body.storage_state;
  assert.deepEqual(Object.keys(state).sort(), ["cookies", "origins"]);
  assert.ok(Array.isArray(state.cookies));
  assert.ok(Array.isArray(state.origins));

  for (const cookie of state.cookies) {
    assert.equal(typeof cookie.domain, "string");
    const domain = cookie.domain.replace(/^\.+/, "").toLowerCase();
    const matches = host === domain || (cookie.domain.startsWith(".") && host.endsWith("." + domain));
    assert.ok(matches, `cookie domain ${cookie.domain} does not match ${expectedOrigin}`);
    assert.equal(typeof cookie.name, "string");
    assert.equal(typeof cookie.value, "string");
    assert.equal(typeof cookie.path, "string");
  }

  for (const item of state.origins) {
    assert.deepEqual(Object.keys(item).sort(), ["localStorage", "origin"]);
    assert.equal(item.origin, expectedOrigin);
    assert.ok(Array.isArray(item.localStorage));
    for (const entry of item.localStorage) {
      assert.deepEqual(Object.keys(entry).sort(), ["name", "value"]);
      assert.equal(typeof entry.name, "string");
      assert.equal(typeof entry.value, "string");
    }
  }

  const sessions = body.session_storage ?? {};
  for (const key of Object.keys(sessions)) {
    assert.equal(key, expectedOrigin, `unexpected session_storage origin: ${key}`);
    for (const [k, v] of Object.entries(sessions[key])) {
      assert.equal(typeof k, "string");
      assert.equal(typeof v, "string");
    }
  }
}

async function startMockNexusRuntime() {
  const requests = [];
  const snapshots = new Map();
  let revCounter = 0;
  const behavior = {
    expectedToken: "run-secret-token",
    leaseConflict: false,
    otpResponse: null,
    failReleaseFor: new Set(),
  };

  const accounts = {
    buyer: {
      account_id: "acc-buyer-1",
      slot: "buyer",
      project_id: "proj-1",
      app_id: "app-web",
      env: "staging",
      username: "buyer_qa",
      email: "buyer@example.com",
      phone: "+15550001111",
      password: "buyer-password!",
      otp: "",
      facets: { tier: "vip" },
      lease: { lease_id: "lease-b1", expires_at: 2_000_000_000 },
      reused: false,
    },
    seller: {
      account_id: "acc-seller-2",
      slot: "seller",
      project_id: "proj-1",
      app_id: "app-web",
      env: "staging",
      username: "seller_qa",
      email: "seller@example.com",
      phone: "+15550002222",
      password: "seller-password!",
      otp: "",
      facets: { tier: "pro" },
      lease: { lease_id: "lease-s2", expires_at: 2_000_000_000 },
      reused: false,
    },
  };

  const server = http.createServer(async (req, res) => {
    const chunks = [];
    for await (const chunk of req) {
      chunks.push(chunk);
    }
    const rawBody = Buffer.concat(chunks).toString("utf8");
    const body = rawBody ? JSON.parse(rawBody) : {};
    const auth = req.headers.authorization || "";

    requests.push({ method: req.method, url: req.url, auth, body });

    const send = (status, payload) => {
      const json = JSON.stringify(payload);
      res.writeHead(status, {
        "Content-Type": "application/json",
        "Content-Length": Buffer.byteLength(json),
      });
      res.end(json);
    };

    if (auth !== `Bearer ${behavior.expectedToken}`) {
      return send(401, { detail: "Invalid Fabric upload token" });
    }

    const prefix = "/fabric/runs/run-42/runtime";
    if (!req.url?.startsWith(prefix)) {
      return send(404, { detail: "Not found" });
    }
    const route = req.url.slice(prefix.length);

    if (route === "/account/lease") {
      if (behavior.leaseConflict) {
        return send(409, { detail: { code: "account_pool_exhausted", message: "No free account for role=buyer" } });
      }
      const role = body.role || body.slot || "buyer";
      const base = accounts[role] || accounts.buyer;
      return send(200, {
        ok: true,
        data: {
          ...base,
          slot: body.slot || base.slot,
        },
      });
    }

    if (route === "/account/release") {
      if (behavior.failReleaseFor.has(body.account_id)) {
        return send(500, { detail: "Simulated release failure" });
      }
      return send(200, {
        ok: true,
        data: {
          account_id: body.account_id || "acc-buyer-1",
          slot: body.slot || "default",
          released: true,
          tainted: Boolean(body.tainted),
          reason: body.reason || "",
        },
      });
    }

    if (route === "/account/otp") {
      if (behavior.otpResponse) {
        return send(200, { ok: true, data: behavior.otpResponse });
      }
      return send(200, {
        ok: true,
        data: {
          account_id: body.account_id || "acc-buyer-1",
          code: "482910",
          source: "imap",
          requires_human: false,
          hint: "",
        },
      });
    }

    if (route === "/auth/get") {
      const key = `${body.account_id}::${body.origin}::${body.surface || ""}`;
      const saved = snapshots.get(key);
      if (!saved) {
        return send(200, {
          ok: true,
          data: { state: "missing", account_id: body.account_id, origin: body.origin },
        });
      }
      if (saved.invalidated) {
        return send(200, {
          ok: true,
          data: {
            state: "invalidated",
            account_id: body.account_id,
            origin: body.origin,
            revision: saved.revision,
            expires_at: saved.expires_at,
          },
        });
      }
      return send(200, {
        ok: true,
        data: {
          state: "available",
          account_id: body.account_id,
          origin: body.origin,
          revision: saved.revision,
          expires_at: saved.expires_at,
          storage_state: saved.storage_state,
          session_storage: saved.session_storage,
          identity_field: saved.identity_field,
          identity_value: saved.identity_value,
        },
      });
    }

    if (route === "/auth/save") {
      assertNexusValidAuthPayload(body);
      revCounter += 1;
      const revision = `rev-${revCounter}`;
      const expiresAt = Math.floor(Date.now() / 1000) + (body.ttl_seconds || 3600);
      const key = `${body.account_id}::${body.origin}::${body.surface || ""}`;
      snapshots.set(key, {
        revision,
        expires_at: expiresAt,
        invalidated: false,
        storage_state: body.storage_state,
        session_storage: body.session_storage,
        identity_field: body.identity_field,
        identity_value: body.identity_value,
      });
      return send(200, {
        ok: true,
        data: {
          state: "available",
          account_id: body.account_id,
          origin: body.origin,
          revision,
          expires_at: expiresAt,
        },
      });
    }

    if (route === "/auth/invalidate") {
      const key = `${body.account_id}::${body.origin}::${body.surface || ""}`;
      const saved = snapshots.get(key);
      let invalidated = false;
      if (saved && saved.revision === body.revision) {
        saved.invalidated = true;
        invalidated = true;
      }
      return send(200, {
        ok: true,
        data: {
          account_id: body.account_id,
          origin: body.origin,
          invalidated,
        },
      });
    }

    return send(404, { detail: `Unknown route ${route}` });
  });

  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const address = server.address();
  const runtimeUrl = `http://127.0.0.1:${address.port}/fabric/runs/run-42/runtime`;

  return {
    runtimeUrl,
    requests,
    snapshots,
    behavior,
    close: () => new Promise((resolve) => server.close(resolve)),
  };
}

function createMockPlaywright({
  url = "https://app.example.com/dashboard",
  storageState = { cookies: [], origins: [] },
  sessionStorage = {},
} = {}) {
  const addedCookies = [];
  const initScripts = [];
  const evaluatedCalls = [];
  let currentUrl = url;

  const page = {
    url: () => currentUrl,
    setUrl: (next) => {
      currentUrl = next;
    },
    context: () => context,
    evaluate: async (fn, arg) => {
      evaluatedCalls.push({ fn, arg });
      // Read path passes marker string; write path passes StorageSeedPayload object.
      if (typeof arg === "string") {
        const filtered = {};
        for (const [k, v] of Object.entries(sessionStorage)) {
          if (k !== arg) {
            filtered[k] = v;
          }
        }
        return filtered;
      }
      if (arg && typeof arg === "object" && "sessionEntries" in arg) {
        for (const [k, v] of arg.sessionEntries) {
          sessionStorage[k] = v;
        }
      }
      return undefined;
    },
  };

  const context = {
    storageState: async () => structuredClone(storageState),
    addCookies: async (cookies) => {
      addedCookies.push(...cookies);
    },
    addInitScript: async (fn, arg) => {
      initScripts.push({ fn, arg });
    },
    pages: () => [page],
  };

  return { page, context, addedCookies, initScripts, evaluatedCalls, sessionStorage };
}

test("dual ESM + CJS exports load cleanly without @playwright/test installed", () => {
  const cjsMain = require("../dist/cjs/index.js");
  const cjsPlaywright = require("../dist/cjs/playwright.js");

  assert.equal(typeof cjsMain.createMinoClient, "function");
  assert.equal(typeof cjsMain.mino.account, "function");
  assert.equal(typeof cjsMain.createMinoTest, "function");
  assert.equal(typeof cjsPlaywright.createMinoTest, "function");
  assert.equal(typeof mino.auth, "function");

  assert.throws(
    () => lazyPlaywrightTest("should fail cleanly", async () => {}),
    (err) => err instanceof MinoConfigError && err.message.includes("@playwright/test"),
  );
});

test("config resolution honors priority: options > MINO_RUNTIME_FILE > env > offline MINO_ACCOUNT_*", () => {
  const dir = makeTempDir();
  try {
    const filePath = path.join(dir, "runtime.json");
    fs.writeFileSync(
      filePath,
      JSON.stringify({
        url: "https://nexus.invalid/fabric/runs/r9/runtime/",
        token: "file-tok",
        run_id: "r9",
        platform: "web",
        base_url: "https://app.example.com",
      }),
      { mode: 0o600 },
    );
    assert.equal(fs.statSync(filePath).mode & 0o777, 0o600);

    // 1. MINO_RUNTIME_FILE beats env vars.
    const fromFile = resolveRuntimeConfig({
      env: {
        MINO_RUNTIME_FILE: filePath,
        MINO_RUNTIME_URL: "https://env.invalid/runtime",
        MINO_RUNTIME_TOKEN: "env-tok",
      },
    });
    assert.deepEqual(fromFile, {
      mode: "runtime",
      runtimeUrl: "https://nexus.invalid/fabric/runs/r9/runtime",
      token: "file-tok",
      runId: "r9",
      platform: "web",
      baseUrl: "https://app.example.com",
      source: "file",
    });

    // 2. Explicit constructor options beat MINO_RUNTIME_FILE.
    const fromOpts = resolveRuntimeConfig({
      runtimeUrl: "https://explicit.invalid/runtime/",
      token: "explicit-tok",
      env: { MINO_RUNTIME_FILE: filePath },
    });
    assert.equal(fromOpts.mode, "runtime");
    assert.equal(fromOpts.runtimeUrl, "https://explicit.invalid/runtime");
    assert.equal(fromOpts.token, "explicit-tok");
    assert.equal(fromOpts.source, "options");

    // 3. Env vars fallback (MINO_RUNTIME_URL + MINO_UPLOAD_TOKEN).
    const fromEnv = resolveRuntimeConfig({
      env: {
        MINO_RUNTIME_URL: "https://env.invalid/runtime/",
        MINO_UPLOAD_TOKEN: "upload-tok",
        BASE_URL: "https://staging.example.com",
      },
    });
    assert.equal(fromEnv.mode, "runtime");
    assert.equal(fromEnv.runtimeUrl, "https://env.invalid/runtime");
    assert.equal(fromEnv.token, "upload-tok");
    assert.equal(fromEnv.baseUrl, "https://staging.example.com");
    assert.equal(fromEnv.source, "env");

    // 4. Offline MINO_ACCOUNT_* fallback.
    const offline = resolveRuntimeConfig({
      env: {
        MINO_ACCOUNT_ID: "local-1",
        MINO_ACCOUNT_EMAIL: "local@example.com",
        MINO_ACCOUNT_PASSWORD: "pw",
        MINO_ACCOUNT_OTP: "999000",
      },
    });
    assert.equal(offline.mode, "offline");
    assert.equal(offline.source, "offline_env");

    // 5. Missing MINO_RUNTIME_FILE raises MinoConfigError.
    assert.throws(
      () => resolveRuntimeConfig({ env: { MINO_RUNTIME_FILE: path.join(dir, "missing.json") } }),
      MinoConfigError,
    );
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test("offline MINO_ACCOUNT_* fallback supports account(), otp(), auth(), and releaseAll()", async () => {
  const client = createMinoClient({
    env: {
      MINO_ACCOUNT_ID: "acc-local",
      MINO_ACCOUNT_USERNAME: "dev_user",
      MINO_ACCOUNT_EMAIL: "dev@example.com",
      MINO_ACCOUNT_PASSWORD: "dev-password",
      MINO_ACCOUNT_OTP: "654321",
      BASE_URL: "https://local.example.com",
    },
  });

  const acc = await client.account({ slot: "primary" });
  assert.equal(acc.accountId, "acc-local");
  assert.equal(acc.id, "acc-local");
  assert.equal(acc.email, "dev@example.com");
  assert.equal(acc.offline, true);

  const code = await client.otp(acc);
  assert.equal(code, "654321");

  const { page } = createMockPlaywright({ url: "about:blank" });
  let loginCalled = 0;
  const authRes = await client.auth(page, {
    account: acc,
    login: async (a) => {
      assert.equal(a.username, "dev_user");
      loginCalled += 1;
    },
  });
  assert.equal(loginCalled, 1);
  assert.equal(authRes.restored, false);
  assert.equal(authRes.origin, "https://local.example.com");

  await client.releaseAll();
});

test("account leasing, multi-slot tracking, 409 unavailable, markTainted, and releaseAll cleanup", async () => {
  const mock = await startMockNexusRuntime();
  const dir = makeTempDir();
  try {
    const runtimeFile = path.join(dir, "runtime.json");
    fs.writeFileSync(
      runtimeFile,
      JSON.stringify({
        url: mock.runtimeUrl,
        token: mock.behavior.expectedToken,
        run_id: "run-42",
        platform: "web",
        base_url: "https://app.example.com",
      }),
      { mode: 0o600 },
    );

    const client = createMinoClient({ env: { MINO_RUNTIME_FILE: runtimeFile } });

    const buyer = await client.account({
      role: "buyer",
      slot: "buyer",
      env: "staging",
      facets: { tier: "vip" },
      ttlSeconds: 300,
    });
    const seller = await client.account({ role: "seller", slot: "seller" });

    assert.equal(buyer.accountId, "acc-buyer-1");
    assert.equal(buyer.slot, "buyer");
    assert.equal(buyer.email, "buyer@example.com");
    assert.equal(seller.accountId, "acc-seller-2");
    assert.equal(seller.slot, "seller");

    assert.deepEqual(mock.requests[0].body, {
      role: "buyer",
      slot: "buyer",
      env: "staging",
      facets: { tier: "vip" },
      ttl_seconds: 300,
    });

    // 409 maps to MinoAccountUnavailableError.
    mock.behavior.leaseConflict = true;
    await assert.rejects(
      () => client.account({ role: "buyer" }),
      (err) => err instanceof MinoAccountUnavailableError && err.status === 409 && err.code === "account_pool_exhausted",
    );
    mock.behavior.leaseConflict = false;

    // markTainted immediately releases seller with tainted=true.
    const taintedRes = await client.markTainted(seller, "Account locked during checkout");
    assert.equal(taintedRes.released, true);
    assert.equal(taintedRes.tainted, true);
    assert.equal(taintedRes.reason, "Account locked during checkout");

    // Re-lease seller and simulate failure releasing buyer: releaseAll must still release seller!
    const sellerAgain = await client.account({ role: "seller", slot: "seller" });
    mock.behavior.failReleaseFor.add(buyer.accountId);
    await client.releaseAll();

    const releaseCalls = mock.requests.filter((r) => r.url.endsWith("/account/release"));
    assert.equal(releaseCalls.length, 3);
    assert.deepEqual(releaseCalls[0].body, {
      account_id: seller.accountId,
      slot: "seller",
      tainted: true,
      reason: "Account locked during checkout",
    });
    assert.equal(releaseCalls[1].body.account_id, buyer.accountId);
    assert.equal(releaseCalls[2].body.account_id, sellerAgain.accountId);
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
    await mock.close();
  }
});

test("otp() resolves code and throws MinoHumanOtpRequiredError when requires_human=true", async () => {
  const mock = await startMockNexusRuntime();
  try {
    const client = createMinoClient({
      runtimeUrl: mock.runtimeUrl,
      token: mock.behavior.expectedToken,
    });
    const buyer = await client.account({ role: "buyer", slot: "buyer" });

    const code = await client.otp(buyer, {
      timeoutMs: 12_000,
      pollIntervalMs: 500,
      lookbackSeconds: 90,
      subjectContains: "Verification",
      fromAllowlist: ["no-reply@example.com"],
    });
    assert.equal(code, "482910");

    const otpReq = mock.requests.find((r) => r.url.endsWith("/account/otp"));
    assert.deepEqual(otpReq.body, {
      account_id: "acc-buyer-1",
      slot: "buyer",
      timeout_ms: 12_000,
      poll_interval_ms: 500,
      lookback_seconds: 90,
      subject_contains: "Verification",
      from_allowlist: ["no-reply@example.com"],
    });

    mock.behavior.otpResponse = {
      account_id: "acc-buyer-1",
      code: "",
      source: "sms_manual",
      requires_human: true,
      hint: "Enter SMS code sent to physical test phone",
    };

    const fullRes = await client.otpResult(buyer);
    assert.equal(fullRes.requiresHuman, true);
    assert.equal(fullRes.hint, "Enter SMS code sent to physical test phone");

    await assert.rejects(
      () => client.otp(buyer),
      (err) =>
        err instanceof MinoHumanOtpRequiredError
        && err.accountId === "acc-buyer-1"
        && err.source === "sms_manual"
        && err.hint === "Enter SMS code sent to physical test phone",
    );
  } finally {
    await mock.close();
  }
});

test("cookie/origin filtering mirrors Nexus web_auth_snapshots.validate_payload", () => {
  assert.equal(normalizeOrigin("https://App.Example.COM:443/login?next=1"), "https://app.example.com");
  assert.equal(normalizeOrigin("http://[::1]:3000/app"), "http://[::1]:3000");
  assert.throws(() => normalizeOrigin("about:blank"), MinoError);
  assert.throws(() => normalizeOrigin("https://user:pass@example.com"), MinoError);

  assert.equal(cookieMatchesOrigin("app.example.com", "https://app.example.com"), true);
  assert.equal(cookieMatchesOrigin(".example.com", "https://app.example.com"), true);
  assert.equal(cookieMatchesOrigin(".app.example.com", "https://app.example.com"), true);
  assert.equal(cookieMatchesOrigin("example.com", "https://app.example.com"), false);
  assert.equal(cookieMatchesOrigin(".badexample.com", "https://app.example.com"), false);
  assert.equal(cookieMatchesOrigin("sub.app.example.com", "https://app.example.com"), false);

  const filtered = filterStorageState(
    {
      cookies: [
        { name: "sid", value: "1", domain: "app.example.com", path: "/" },
        { name: "sso", value: "2", domain: ".example.com", path: "/" },
        { name: "parent_no_dot", value: "3", domain: "example.com", path: "/" },
        { name: "tracker", value: "4", domain: ".tracker.invalid", path: "/" },
      ],
      origins: [
        {
          origin: "https://app.example.com",
          localStorage: [{ name: "access_token", value: "tok-1" }],
        },
        {
          origin: "https://other.invalid",
          localStorage: [{ name: "leak", value: "nope" }],
        },
      ],
    },
    "https://app.example.com",
  );

  assert.deepEqual(
    filtered.cookies.map((c) => c.name),
    ["sid", "sso"],
  );
  assert.deepEqual(filtered.origins, [
    {
      origin: "https://app.example.com",
      localStorage: [{ name: "access_token", value: "tok-1" }],
    },
  ]);
});

test("auth() cache miss -> login -> saveAuth -> cache hit -> stale verify -> invalidate -> re-login -> saveAuth", async () => {
  const mock = await startMockNexusRuntime();
  try {
    const client = createMinoClient({
      runtimeUrl: mock.runtimeUrl,
      token: mock.behavior.expectedToken,
    });

    // 1. Cache miss -> runs login() -> saves strictly filtered storageState + sessionStorage.
    const firstBrowser = createMockPlaywright({
      url: "https://app.example.com/dashboard",
      storageState: {
        cookies: [
          { name: "session", value: "s1", domain: "app.example.com", path: "/", httpOnly: true },
          { name: "shared", value: "s2", domain: ".example.com", path: "/" },
          { name: "bad_parent", value: "x", domain: "example.com", path: "/" },
          { name: "third_party", value: "y", domain: ".analytics.invalid", path: "/" },
        ],
        origins: [
          {
            origin: "https://app.example.com",
            localStorage: [{ name: "jwt", value: "jwt-v1" }],
          },
          {
            origin: "https://cdn.invalid",
            localStorage: [{ name: "ignored", value: "1" }],
          },
        ],
      },
      sessionStorage: {
        tab_token: "tab-v1",
        __mino_auth_seeded__: "old-marker-must-strip",
      },
    });

    let loginCount = 0;
    const missResult = await client.auth(firstBrowser.page, {
      role: "buyer",
      slot: "buyer",
      origin: "https://App.Example.COM:443/login",
      surface: "web",
      ttlSeconds: 7200,
      login: async (acc) => {
        assert.equal(acc.accountId, "acc-buyer-1");
        loginCount += 1;
      },
    });

    assert.equal(loginCount, 1);
    assert.equal(missResult.restored, false);
    assert.equal(missResult.revision, "rev-1");
    assert.equal(missResult.origin, "https://app.example.com");

    const saveReq1 = mock.requests.find((r) => r.url.endsWith("/auth/save"));
    assert.equal(saveReq1.body.origin, "https://app.example.com");
    assert.equal(saveReq1.body.ttl_seconds, 7200);
    assert.equal(saveReq1.body.identity_field, "email");
    assert.equal(saveReq1.body.identity_value, "buyer@example.com");
    assert.deepEqual(
      saveReq1.body.storage_state.cookies.map((c) => c.name),
      ["session", "shared"],
    );
    assert.deepEqual(saveReq1.body.storage_state.origins, [
      { origin: "https://app.example.com", localStorage: [{ name: "jwt", value: "jwt-v1" }] },
    ]);
    assert.deepEqual(saveReq1.body.session_storage, {
      "https://app.example.com": { tab_token: "tab-v1" },
    });

    // 2. Cache hit -> restores cookies + initScript + page sessionStorage, SKIPS login().
    const secondBrowser = createMockPlaywright({ url: "https://app.example.com/home" });
    let hitLoginCount = 0;
    const hitResult = await client.auth(secondBrowser.page, {
      account: missResult.account,
      origin: "https://app.example.com",
      surface: "web",
      verify: async () => true,
      login: async () => {
        hitLoginCount += 1;
      },
    });

    assert.equal(hitLoginCount, 0);
    assert.equal(hitResult.restored, true);
    assert.equal(hitResult.revision, "rev-1");
    assert.deepEqual(
      secondBrowser.addedCookies.map((c) => c.name),
      ["session", "shared"],
    );
    assert.equal(secondBrowser.initScripts.length, 1);
    assert.equal(secondBrowser.initScripts[0].arg.expectedOrigin, "https://app.example.com");
    assert.deepEqual(secondBrowser.initScripts[0].arg.localEntries, [["jwt", "jwt-v1"]]);
    assert.deepEqual(secondBrowser.initScripts[0].arg.sessionEntries, [["tab_token", "tab-v1"]]);
    assert.equal(secondBrowser.sessionStorage.tab_token, "tab-v1");

    // 3. Stale verify() === false -> invalidates rev-1 -> runs login() -> saves rev-2!
    const thirdBrowser = createMockPlaywright({
      url: "https://app.example.com/dashboard",
      storageState: {
        cookies: [{ name: "session", value: "s-fresh", domain: "app.example.com", path: "/" }],
        origins: [{ origin: "https://app.example.com", localStorage: [{ name: "jwt", value: "jwt-v2" }] }],
      },
      sessionStorage: { tab_token: "tab-v2" },
    });

    let reloginCount = 0;
    const staleResult = await client.auth(thirdBrowser.page, {
      account: missResult.account,
      origin: "https://app.example.com",
      surface: "web",
      verify: async () => false,
      login: async () => {
        reloginCount += 1;
      },
    });

    assert.equal(reloginCount, 1);
    assert.equal(staleResult.restored, false);
    assert.equal(staleResult.revision, "rev-2");

    const invalidateReq = mock.requests.find((r) => r.url.endsWith("/auth/invalidate"));
    assert.deepEqual(invalidateReq.body, {
      account_id: "acc-buyer-1",
      slot: "buyer",
      origin: "https://app.example.com",
      surface: "web",
      revision: "rev-1",
    });

    // 4. fresh=true skips /auth/get and goes straight to login() + saveAuth().
    const getCountBefore = mock.requests.filter((r) => r.url.endsWith("/auth/get")).length;
    let freshLoginCount = 0;
    const freshResult = await client.auth(thirdBrowser.page, {
      account: missResult.account,
      origin: "https://app.example.com",
      surface: "web",
      fresh: true,
      login: async () => {
        freshLoginCount += 1;
      },
    });
    const getCountAfter = mock.requests.filter((r) => r.url.endsWith("/auth/get")).length;
    assert.equal(getCountAfter, getCountBefore);
    assert.equal(freshLoginCount, 1);
    assert.equal(freshResult.restored, false);
    assert.equal(freshResult.revision, "rev-3");
  } finally {
    await mock.close();
  }
});

test("createMinoTest() registers Playwright-compatible fixture and releases/taints on teardown", async () => {
  const mock = await startMockNexusRuntime();
  try {
    let registeredFixtures = null;
    const mockBaseTest = {
      extend(fixtures) {
        registeredFixtures = fixtures;
        return { extended: true, fixtures };
      },
    };

    createMinoTest(mockBaseTest, {
      runtimeUrl: mock.runtimeUrl,
      token: mock.behavior.expectedToken,
      autoTaintOnFailure: true,
    });

    assert.ok(registeredFixtures && typeof registeredFixtures.mino === "function");
    // Playwright enforces that fixture first parameter uses object destructuring `{}`.
    assert.match(registeredFixtures.mino.toString(), /^\s*async\s*\(\s*\{\s*\}/);

    // Passing test -> release without taint.
    await registeredFixtures.mino(
      {},
      async (scopedMino) => {
        await scopedMino.account({ role: "buyer", slot: "buyer" });
      },
      { status: "passed", expectedStatus: "passed", title: "passes cleanly" },
    );

    // Failing test with autoTaintOnFailure -> release with tainted=true and error reason.
    await registeredFixtures.mino(
      {},
      async (scopedMino) => {
        await scopedMino.account({ role: "seller", slot: "seller" });
      },
      {
        status: "failed",
        expectedStatus: "passed",
        title: "checkout fails",
        error: { message: "Expect locator visible failed" },
      },
    );

    const releases = mock.requests.filter((r) => r.url.endsWith("/account/release"));
    assert.equal(releases.length, 2);
    assert.equal(releases[0].body.account_id, "acc-buyer-1");
    assert.notEqual(releases[0].body.tainted, true);

    assert.equal(releases[1].body.account_id, "acc-seller-2");
    assert.equal(releases[1].body.tainted, true);
    assert.equal(releases[1].body.reason, "Expect locator visible failed");
  } finally {
    await mock.close();
  }
});
