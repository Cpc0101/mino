import { createRequire } from "node:module";
import path from "node:path";
import { createMinoClient, MinoClient } from "./client.js";
import { MinoConfigError } from "./errors.js";
import type { MinoClientOptions } from "./types.js";

export interface MinoFixtures {
  mino: MinoClient;
}

export interface MinoFixtureOptions extends MinoClientOptions {
  /** Automatically taint all leased accounts when a test finishes in failed/timedOut state. */
  autoTaintOnFailure?: boolean;
}

export interface PlaywrightTestInfoLike {
  status?: string;
  expectedStatus?: string;
  title?: string;
  error?: { message?: string };
}

export interface PlaywrightTestLike {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  extend: (...args: any[]) => any;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  [key: string]: any;
}

interface PlaywrightModuleLike {
  test: PlaywrightTestLike;
  expect: unknown;
}

/**
 * Extend any Playwright `test` instance with a per-test scoped `mino` fixture that
 * automatically releases (or taints on failure when `autoTaintOnFailure: true`)
 * all leased accounts during fixture teardown.
 */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export function createMinoTest<TBase extends PlaywrightTestLike>(
  baseTest: TBase,
  options: MinoFixtureOptions = {},
): any {
  const { autoTaintOnFailure = false, ...clientOptions } = options;
  return baseTest.extend({
    // Playwright parses the first argument text and requires an object destructuring pattern `{}`.
    mino: async (
      {}: Record<string, unknown>,
      use: (value: MinoClient) => Promise<void>,
      testInfo: PlaywrightTestInfoLike,
    ) => {
      const client = createMinoClient(clientOptions);
      try {
        await use(client);
      } finally {
        const failed = Boolean(
          testInfo
          && (
            (testInfo.status && testInfo.expectedStatus && testInfo.status !== testInfo.expectedStatus)
            || testInfo.status === "failed"
            || testInfo.status === "timedOut"
          ),
        );
        const shouldTaint = autoTaintOnFailure && failed;
        const reason = shouldTaint
          ? (testInfo?.error?.message || `Test failed: ${testInfo?.title || "unknown"}`).slice(0, 240)
          : undefined;
        await client.releaseAll({ taintOnError: shouldTaint, reason });
      }
    },
  });
}

let cachedPlaywrightModule: PlaywrightModuleLike | null = null;
let cachedDefaultTest: PlaywrightTestLike | null = null;

function tryLoadPlaywright(): PlaywrightModuleLike | null {
  if (cachedPlaywrightModule) {
    return cachedPlaywrightModule;
  }
  const searchRoots = [path.resolve(process.cwd(), "package.json")];
  for (const root of searchRoots) {
    try {
      const req = createRequire(root);
      const loaded = req("@playwright/test") as Partial<PlaywrightModuleLike>;
      if (loaded && typeof loaded.test?.extend === "function") {
        cachedPlaywrightModule = {
          test: loaded.test,
          expect: loaded.expect,
        };
        return cachedPlaywrightModule;
      }
    } catch {
      // Try next resolution root or fall back to lazy error.
    }
  }
  return null;
}

function requirePlaywright(): PlaywrightModuleLike {
  const mod = tryLoadPlaywright();
  if (!mod) {
    throw new MinoConfigError(
      "Optional peer dependency '@playwright/test' is not installed. Install '@playwright/test' or pass your Playwright test instance to createMinoTest(baseTest).",
    );
  }
  return mod;
}

function getDefaultMinoTest(): PlaywrightTestLike {
  if (!cachedDefaultTest) {
    cachedDefaultTest = createMinoTest(requirePlaywright().test) as PlaywrightTestLike;
  }
  return cachedDefaultTest!;
}

// eslint-disable-next-line @typescript-eslint/no-explicit-any
function createLazyCallableProxy(resolveTarget: () => any): any {
  const placeholder = function minoLazyProxy() {
    // Invoked via apply trap.
  };
  return new Proxy(placeholder, {
    apply(_target, thisArg, argArray) {
      const real = resolveTarget();
      return Reflect.apply(real, thisArg, argArray);
    },
    get(_target, prop, receiver) {
      const real = resolveTarget();
      const value = Reflect.get(real, prop, receiver);
      return typeof value === "function" ? value.bind(real) : value;
    },
    has(_target, prop) {
      return Reflect.has(resolveTarget(), prop);
    },
    ownKeys() {
      return Reflect.ownKeys(resolveTarget());
    },
    getOwnPropertyDescriptor(_target, prop) {
      return Reflect.getOwnPropertyDescriptor(resolveTarget(), prop);
    },
    getPrototypeOf() {
      return Reflect.getPrototypeOf(resolveTarget());
    },
  });
}

const eagerPlaywright = tryLoadPlaywright();

/**
 * Playwright `test` extended with the per-test `mino` fixture.
 * Lazily resolves `@playwright/test` if installed; importing this module never throws
 * when `@playwright/test` is absent.
 */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export const test: any = eagerPlaywright
  ? (cachedDefaultTest = createMinoTest(eagerPlaywright.test))
  : createLazyCallableProxy(() => getDefaultMinoTest());

/**
 * Re-exported Playwright `expect` (lazily resolved when `@playwright/test` is installed).
 */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export const expect: any = eagerPlaywright
  ? eagerPlaywright.expect
  : createLazyCallableProxy(() => requirePlaywright().expect);
