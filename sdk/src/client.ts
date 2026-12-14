import { readOfflineAccount, resolveRuntimeConfig } from "./config.js";
import {
  MinoAccountUnavailableError,
  MinoConfigError,
  MinoError,
  MinoHumanOtpRequiredError,
} from "./errors.js";
import type {
  AccountLeaseOptions,
  AuthOptions,
  AuthResult,
  FetchLike,
  GetAuthOptions,
  IdentityField,
  InvalidateAuthOptions,
  MinoAccount,
  MinoAccountLease,
  MinoClientOptions,
  OtpOptions,
  OtpResult,
  PlaywrightAuthTarget,
  PlaywrightContextLike,
  PlaywrightPageLike,
  ReleaseAllOptions,
  ReleaseOptions,
  ReleaseResult,
  ResolvedRuntimeConfig,
  RestoreAuthOptions,
  RestoreAuthResult,
  SaveAuthOptions,
  SaveAuthResult,
  StorageCookie,
  StorageLocalEntry,
  StorageOrigin,
  StorageState,
  WebAuthSnapshot,
  WebAuthSnapshotState,
} from "./types.js";

const DEFAULT_REQUEST_TIMEOUT_MS = 30_000;
const SEED_MARKER_KEY = "__mino_auth_seeded__";
const IDENTITY_FIELD_ORDER: readonly IdentityField[] = ["email", "phone", "username"];

interface TrackedLease {
  account: MinoAccount;
  tainted: boolean;
  reason: string;
}

interface StorageSeedPayload {
  expectedOrigin: string;
  seedKey: string;
  localEntries: Array<[string, string]>;
  sessionEntries: Array<[string, string]>;
}

function asString(value: unknown, fallback = ""): string {
  return typeof value === "string" ? value : fallback;
}

function asRecord(value: unknown): Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : {};
}

function omitUndefined(input: Record<string, unknown>): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  for (const [key, value] of Object.entries(input)) {
    if (value !== undefined) {
      out[key] = value;
    }
  }
  return out;
}

function isPageLike(target: PlaywrightAuthTarget): target is PlaywrightPageLike {
  return (
    typeof (target as PlaywrightPageLike).context === "function"
    && typeof (target as PlaywrightPageLike).url === "function"
  );
}

function isMinoAccount(value: unknown): value is MinoAccount {
  return (
    typeof value === "object"
    && value !== null
    && typeof (value as MinoAccount).accountId === "string"
    && "username" in value
    && "password" in value
  );
}

export function normalizeOrigin(rawUrl: string): string {
  let parsed: URL;
  try {
    parsed = new URL(rawUrl);
  } catch {
    throw new MinoError(`Invalid web auth origin: ${rawUrl}`, { code: "MINO_INVALID_ORIGIN" });
  }
  if (
    (parsed.protocol !== "http:" && parsed.protocol !== "https:")
    || !parsed.hostname
    || parsed.username
    || parsed.password
  ) {
    throw new MinoError(`Invalid web auth origin: ${rawUrl}`, { code: "MINO_INVALID_ORIGIN" });
  }
  return parsed.origin;
}

function normalizeOriginSafe(rawUrl: string | undefined | null): string | null {
  if (!rawUrl || typeof rawUrl !== "string") {
    return null;
  }
  try {
    return normalizeOrigin(rawUrl);
  } catch {
    return null;
  }
}

/**
 * Mirrors MinoNexus `web_auth_snapshots.validate_payload` domain rules:
 * - exact host match (`host === domain`)
 * - OR leading-dot cookie domain where host is a subdomain (`cookieDomain.startsWith(".") && host.endsWith("." + domain)`).
 */
export function cookieMatchesOrigin(cookieDomain: string, expectedOrigin: string): boolean {
  if (typeof cookieDomain !== "string" || !cookieDomain) {
    return false;
  }
  const normalizedOrigin = normalizeOriginSafe(expectedOrigin);
  if (!normalizedOrigin) {
    return false;
  }
  const host = new URL(normalizedOrigin).hostname.replace(/^\[|\]$/g, "").toLowerCase();
  const hasLeadingDot = cookieDomain.startsWith(".");
  const domain = cookieDomain.replace(/^\.+/, "").replace(/^\[|\]$/g, "").toLowerCase();
  if (!domain) {
    return false;
  }
  if (host === domain) {
    return true;
  }
  return hasLeadingDot && host.endsWith("." + domain);
}

export function filterStorageState(state: StorageState | undefined | null, expectedOrigin: string): StorageState {
  const origin = normalizeOrigin(expectedOrigin);
  const rawCookies = Array.isArray(state?.cookies) ? state.cookies : [];
  const cookies: StorageCookie[] = [];
  for (const cookie of rawCookies) {
    if (
      typeof cookie === "object"
      && cookie !== null
      && typeof cookie.name === "string"
      && typeof cookie.value === "string"
      && typeof cookie.path === "string"
      && typeof cookie.domain === "string"
      && cookieMatchesOrigin(cookie.domain, origin)
    ) {
      cookies.push({ ...cookie });
    }
  }

  const rawOrigins = Array.isArray(state?.origins) ? state.origins : [];
  const mergedLocalStorage = new Map<string, string>();
  let matchedOriginEntry = false;
  for (const item of rawOrigins) {
    if (typeof item !== "object" || item === null) {
      continue;
    }
    if (normalizeOriginSafe(item.origin) !== origin) {
      continue;
    }
    matchedOriginEntry = true;
    const entries = Array.isArray(item.localStorage) ? item.localStorage : [];
    for (const entry of entries) {
      if (
        typeof entry === "object"
        && entry !== null
        && typeof entry.name === "string"
        && typeof entry.value === "string"
      ) {
        mergedLocalStorage.set(entry.name, entry.value);
      }
    }
  }

  const origins: StorageOrigin[] = [];
  if (matchedOriginEntry && mergedLocalStorage.size > 0) {
    const localStorage: StorageLocalEntry[] = [];
    for (const [name, value] of mergedLocalStorage.entries()) {
      localStorage.push({ name, value });
    }
    origins.push({ origin, localStorage });
  }

  return { cookies, origins };
}

function applyBrowserStorage(payload: StorageSeedPayload): void {
  if (typeof window === "undefined") {
    return;
  }
  try {
    if (window.location.origin !== payload.expectedOrigin) {
      return;
    }
    const marker = "__mino_auth_seeded__";
    if (window.sessionStorage.getItem(marker) === payload.seedKey) {
      return;
    }
    for (const [name, value] of payload.localEntries) {
      window.localStorage.setItem(name, value);
    }
    for (const [name, value] of payload.sessionEntries) {
      window.sessionStorage.setItem(name, value);
    }
    window.sessionStorage.setItem(marker, payload.seedKey);
  } catch {
    // Ignore restricted/opaque origins.
  }
}

function readBrowserSessionStorage(markerKey: string): Record<string, string> {
  const result: Record<string, string> = {};
  if (typeof window === "undefined") {
    return result;
  }
  try {
    const storage = window.sessionStorage;
    for (let i = 0; i < storage.length; i += 1) {
      const key = storage.key(i);
      if (key === null || key === markerKey) {
        continue;
      }
      const value = storage.getItem(key);
      if (value !== null) {
        result[key] = value;
      }
    }
  } catch {
    // Ignore SecurityError on opaque origins.
  }
  return result;
}

function extractErrorDetails(body: unknown, fallbackMessage: string): { message: string; code?: string; details?: unknown } {
  if (typeof body !== "object" || body === null) {
    return { message: fallbackMessage };
  }
  const obj = body as Record<string, unknown>;
  if (typeof obj.detail === "string" && obj.detail.trim()) {
    return { message: obj.detail.trim(), details: body };
  }
  if (typeof obj.detail === "object" && obj.detail !== null) {
    const detail = obj.detail as Record<string, unknown>;
    const msg = asString(detail.message) || asString(detail.msg) || asString(detail.error) || fallbackMessage;
    const code = asString(detail.code) || undefined;
    return { message: msg, code, details: detail };
  }
  const msg = asString(obj.msg) || asString(obj.message) || asString(obj.error) || fallbackMessage;
  const code = asString(obj.code) || undefined;
  return { message: msg, code, details: body };
}

function resolveIdentity(
  account: MinoAccount,
  preferredField?: IdentityField,
): { field: IdentityField; value: string } | null {
  if (preferredField) {
    const value = asString(account[preferredField]).trim();
    if (!value) {
      throw new MinoError(
        `Account ${account.accountId} does not have a non-empty "${preferredField}" value for web auth snapshot binding`,
        { code: "MINO_IDENTITY_MISSING" },
      );
    }
    return { field: preferredField, value };
  }
  for (const field of IDENTITY_FIELD_ORDER) {
    const value = asString(account[field]).trim();
    if (value) {
      return { field, value };
    }
  }
  return null;
}

export class MinoClient {
  private readonly options: MinoClientOptions;
  private readonly leases = new Map<string, TrackedLease>();

  constructor(options: MinoClientOptions = {}) {
    this.options = { ...options };
  }

  resolveConfig(): ResolvedRuntimeConfig {
    return resolveRuntimeConfig(this.options);
  }

  private getEnv(): Record<string, string | undefined> {
    return this.options.env ?? process.env;
  }

  private leaseKey(accountId: string, slot: string): string {
    return `${slot || "default"}::${accountId}`;
  }

  private trackLease(account: MinoAccount): void {
    const key = this.leaseKey(account.accountId, account.slot);
    const existing = this.leases.get(key);
    this.leases.set(key, {
      account,
      tainted: existing?.tainted ?? false,
      reason: existing?.reason ?? "",
    });
  }

  private findTrackedLease(accountOrId?: MinoAccount | string, slot?: string): [string, TrackedLease] | null {
    if (accountOrId && isMinoAccount(accountOrId)) {
      const targetSlot = slot || accountOrId.slot || "default";
      const exactKey = this.leaseKey(accountOrId.accountId, targetSlot);
      const exact = this.leases.get(exactKey);
      if (exact) {
        return [exactKey, exact];
      }
      for (const entry of this.leases.entries()) {
        if (entry[1].account.accountId === accountOrId.accountId) {
          return entry;
        }
      }
      return null;
    }

    if (typeof accountOrId === "string" && accountOrId) {
      if (slot) {
        const exactKey = this.leaseKey(accountOrId, slot);
        const exact = this.leases.get(exactKey);
        if (exact) {
          return [exactKey, exact];
        }
      }
      for (const entry of this.leases.entries()) {
        if (entry[1].account.accountId === accountOrId) {
          return entry;
        }
      }
      for (const entry of this.leases.entries()) {
        if (entry[1].account.slot === accountOrId) {
          return entry;
        }
      }
      return null;
    }

    if (slot) {
      for (const entry of this.leases.entries()) {
        if (entry[1].account.slot === slot) {
          return entry;
        }
      }
      return null;
    }

    if (this.leases.size === 1) {
      const only = this.leases.entries().next();
      if (!only.done) {
        return only.value;
      }
    }

    return null;
  }

  private async request<T>(
    path: string,
    body: Record<string, unknown>,
    opts: { timeoutMs?: number; map409ToUnavailable?: boolean } = {},
  ): Promise<T> {
    const cfg = this.resolveConfig();
    if (cfg.mode !== "runtime" || !cfg.runtimeUrl) {
      throw new MinoConfigError(
        "Mino runtime endpoint is not configured. Run via mino-runner or set MINO_RUNTIME_FILE / MINO_RUNTIME_URL.",
      );
    }

    const fetchImpl: FetchLike = this.options.fetch ?? globalThis.fetch;
    if (typeof fetchImpl !== "function") {
      throw new MinoConfigError("Global fetch is unavailable; Node 18+ or a custom fetch option is required.");
    }

    const url = `${cfg.runtimeUrl}${path.startsWith("/") ? path : `/${path}`}`;
    const headers: Record<string, string> = {
      "Content-Type": "application/json",
      Accept: "application/json",
    };
    if (cfg.token) {
      headers.Authorization = `Bearer ${cfg.token}`;
    }

    const timeoutMs = opts.timeoutMs ?? this.options.timeoutMs ?? DEFAULT_REQUEST_TIMEOUT_MS;
    const controller = new AbortController();
    const timer = timeoutMs > 0 ? setTimeout(() => controller.abort(), timeoutMs) : undefined;

    let response: Response;
    try {
      response = await fetchImpl(url, {
        method: "POST",
        headers,
        body: JSON.stringify(body),
        signal: controller.signal,
      });
    } catch (error) {
      if (error instanceof Error && error.name === "AbortError") {
        throw new MinoError(`Mino runtime request timed out after ${timeoutMs}ms: POST ${path}`, {
          code: "MINO_REQUEST_TIMEOUT",
          cause: error,
        });
      }
      throw new MinoError(
        `Mino runtime request failed for POST ${path}: ${error instanceof Error ? error.message : String(error)}`,
        { code: "MINO_NETWORK_ERROR", cause: error },
      );
    } finally {
      if (timer !== undefined) {
        clearTimeout(timer);
      }
    }

    const text = await response.text();
    let parsed: unknown = null;
    if (text) {
      try {
        parsed = JSON.parse(text);
      } catch {
        parsed = null;
      }
    }

    if (!response.ok) {
      const { message, code, details } = extractErrorDetails(
        parsed,
        `Mino runtime HTTP ${response.status} on POST ${path}`,
      );
      if (response.status === 409 && opts.map409ToUnavailable) {
        throw new MinoAccountUnavailableError(message, {
          status: 409,
          code: code ?? "MINO_ACCOUNT_UNAVAILABLE",
          details,
        });
      }
      throw new MinoError(message, {
        status: response.status,
        code: code ?? `MINO_HTTP_${response.status}`,
        details,
      });
    }

    if (typeof parsed !== "object" || parsed === null || Array.isArray(parsed)) {
      throw new MinoError(`Malformed JSON response from Mino runtime on POST ${path}`, {
        status: response.status,
        code: "MINO_BAD_RESPONSE",
        details: text,
      });
    }

    const envelope = parsed as Record<string, unknown>;
    if (envelope.ok !== true) {
      const { message, code, details } = extractErrorDetails(
        envelope,
        `Mino runtime rejected POST ${path}`,
      );
      throw new MinoError(message, {
        status: response.status,
        code: code ?? "MINO_RUNTIME_ERROR",
        details,
      });
    }

    return envelope.data as T;
  }

  async account(opts: AccountLeaseOptions = {}): Promise<MinoAccount> {
    const cfg = this.resolveConfig();
    if (cfg.mode === "offline") {
      const offline = readOfflineAccount(this.getEnv(), opts);
      if (!offline) {
        throw new MinoConfigError("No MINO_ACCOUNT_* environment variables found for offline fallback.");
      }
      this.trackLease(offline);
      return offline;
    }

    const payload = omitUndefined({
      account_id: opts.accountId,
      role: opts.role,
      template_id: opts.templateId,
      env: opts.env,
      app_id: opts.appId,
      facets: opts.facets,
      lifecycle: opts.lifecycle,
      slot: opts.slot,
      ttl_seconds: opts.ttlSeconds,
    });

    const data = await this.request<Record<string, unknown>>("/account/lease", payload, {
      map409ToUnavailable: true,
    });

    const accountId = asString(data.account_id) || asString(data.id);
    if (!accountId) {
      throw new MinoError("Mino runtime returned an account lease without account_id", {
        code: "MINO_BAD_RESPONSE",
        details: data,
      });
    }

    const account: MinoAccount = {
      id: accountId,
      accountId,
      slot: asString(data.slot) || opts.slot || "default",
      projectId: asString(data.project_id),
      appId: asString(data.app_id),
      env: asString(data.env),
      username: asString(data.username),
      email: asString(data.email),
      phone: asString(data.phone),
      password: asString(data.password),
      otp: asString(data.otp),
      facets: asRecord(data.facets),
      lease: data.lease && typeof data.lease === "object" ? (data.lease as MinoAccountLease) : null,
      reused: Boolean(data.reused),
    };

    this.trackLease(account);
    return account;
  }

  async release(accountOrId?: MinoAccount | string, opts: ReleaseOptions = {}): Promise<ReleaseResult> {
    const trackedMatch = this.findTrackedLease(accountOrId, opts.slot);
    const trackedKey = trackedMatch?.[0];
    const tracked = trackedMatch?.[1];

    const accountId = isMinoAccount(accountOrId)
      ? accountOrId.accountId
      : typeof accountOrId === "string" && accountOrId
        ? (tracked?.account.accountId ?? accountOrId)
        : tracked?.account.accountId;

    const slot = opts.slot
      ?? (isMinoAccount(accountOrId) ? accountOrId.slot : undefined)
      ?? tracked?.account.slot;

    const tainted = opts.tainted ?? tracked?.tainted ?? false;
    const reason = opts.reason ?? (tracked?.reason || undefined);

    const cfg = this.resolveConfig();
    if (cfg.mode === "offline" || tracked?.account.offline) {
      if (trackedKey) {
        this.leases.delete(trackedKey);
      }
      return {
        accountId: accountId ?? "",
        slot: slot ?? "default",
        released: true,
        tainted: Boolean(tainted),
        reason: reason ?? "",
      };
    }

    const payload = omitUndefined({
      account_id: accountId,
      slot,
      tainted: tainted ? true : opts.tainted,
      reason,
    });

    const data = await this.request<Record<string, unknown>>("/account/release", payload);
    if (trackedKey) {
      this.leases.delete(trackedKey);
    } else if (accountId) {
      for (const [k, v] of this.leases.entries()) {
        if (v.account.accountId === accountId && (!slot || v.account.slot === slot)) {
          this.leases.delete(k);
        }
      }
    }

    return {
      accountId: asString(data.account_id) || accountId || "",
      slot: asString(data.slot) || slot || "default",
      released: Boolean(data.released),
      tainted: Boolean(data.tainted),
      reason: asString(data.reason),
    };
  }

  async markTainted(accountOrId: MinoAccount | string, reason?: string): Promise<ReleaseResult> {
    const trackedMatch = this.findTrackedLease(accountOrId);
    if (trackedMatch) {
      trackedMatch[1].tainted = true;
      if (reason) {
        trackedMatch[1].reason = reason;
      }
    }
    return this.release(accountOrId, { tainted: true, reason });
  }

  async releaseAll(opts: ReleaseAllOptions = {}): Promise<void> {
    const snapshot = Array.from(this.leases.entries());
    this.leases.clear();

    for (const [, entry] of snapshot) {
      const tainted = entry.tainted || Boolean(opts.taintOnError);
      const reason = entry.reason || (tainted ? opts.reason : undefined);
      try {
        await this.release(entry.account, {
          slot: entry.account.slot,
          tainted,
          reason,
        });
      } catch {
        // Best-effort cleanup across all tracked leases; never block teardown.
      }
    }
  }

  async otpResult(accountOrOpts?: MinoAccount | OtpOptions, opts?: OtpOptions): Promise<OtpResult> {
    let account: MinoAccount | undefined;
    let merged: OtpOptions;

    if (isMinoAccount(accountOrOpts)) {
      account = accountOrOpts;
      merged = {
        accountId: account.accountId,
        slot: account.slot,
        ...(opts ?? {}),
      };
    } else {
      merged = {
        ...(accountOrOpts ?? {}),
        ...(opts ?? {}),
      };
      if (!merged.accountId) {
        const tracked = this.findTrackedLease(undefined, merged.slot);
        if (tracked) {
          account = tracked[1].account;
          merged.accountId = account.accountId;
          merged.slot = merged.slot ?? account.slot;
        }
      }
    }

    const cfg = this.resolveConfig();
    if (cfg.mode === "offline" || account?.offline) {
      const env = this.getEnv();
      const code = (account?.otp || (env.MINO_ACCOUNT_OTP ?? "")).trim();
      if (!code) {
        throw new MinoConfigError(
          "OTP resolution requires a configured Mino runtime endpoint or MINO_ACCOUNT_OTP for local offline runs.",
        );
      }
      return {
        accountId: merged.accountId || account?.accountId || "offline-local",
        code,
        source: "env",
        requiresHuman: false,
        hint: "",
      };
    }

    const payload = omitUndefined({
      account_id: merged.accountId,
      slot: merged.slot,
      env_profile: merged.envProfile,
      env_surface: merged.envSurface,
      since_ts: merged.sinceTs,
      lookback_seconds: merged.lookbackSeconds,
      timeout_ms: merged.timeoutMs,
      poll_interval_ms: merged.pollIntervalMs,
      subject_contains: merged.subjectContains,
      from_allowlist: merged.fromAllowlist,
    });

    // Give the HTTP call headroom above the server-side OTP polling timeout.
    const httpTimeoutMs = Math.max(
      this.options.timeoutMs ?? DEFAULT_REQUEST_TIMEOUT_MS,
      (merged.timeoutMs ?? 60_000) + 15_000,
    );

    const data = await this.request<Record<string, unknown>>("/account/otp", payload, {
      timeoutMs: httpTimeoutMs,
    });

    return {
      accountId: asString(data.account_id) || merged.accountId || "",
      code: asString(data.code),
      source: asString(data.source),
      requiresHuman: Boolean(data.requires_human),
      hint: asString(data.hint),
    };
  }

  async otp(accountOrOpts?: MinoAccount | OtpOptions, opts?: OtpOptions): Promise<string> {
    const result = await this.otpResult(accountOrOpts, opts);
    if (result.requiresHuman || !result.code) {
      const hintSuffix = result.hint ? `: ${result.hint}` : "";
      throw new MinoHumanOtpRequiredError(
        `Human OTP resolution required for account "${result.accountId || "default"}"${hintSuffix}`,
        {
          accountId: result.accountId,
          source: result.source,
          hint: result.hint,
        },
      );
    }
    return result.code;
  }

  async getAuth(account: MinoAccount, opts: GetAuthOptions): Promise<WebAuthSnapshot> {
    const origin = normalizeOrigin(opts.origin);
    const cfg = this.resolveConfig();
    if (cfg.mode === "offline" || account.offline) {
      return {
        state: "missing",
        accountId: account.accountId,
        origin,
      };
    }

    const payload = omitUndefined({
      account_id: account.accountId,
      slot: account.slot,
      origin,
      surface: opts.surface,
    });

    const data = await this.request<Record<string, unknown>>("/auth/get", payload);
    const rawState = asString(data.state, "missing") as WebAuthSnapshotState;
    const state: WebAuthSnapshotState =
      rawState === "available" || rawState === "missing" || rawState === "expired" || rawState === "invalidated"
        ? rawState
        : "missing";

    const snapshot: WebAuthSnapshot = {
      state,
      accountId: asString(data.account_id) || account.accountId,
      origin: normalizeOriginSafe(asString(data.origin)) ?? origin,
    };

    if (typeof data.revision === "string" && data.revision) {
      snapshot.revision = data.revision;
    }
    if (typeof data.expires_at === "number" && Number.isFinite(data.expires_at)) {
      snapshot.expiresAt = data.expires_at;
    }
    if (data.storage_state && typeof data.storage_state === "object") {
      snapshot.storageState = data.storage_state as StorageState;
    }
    if (data.session_storage && typeof data.session_storage === "object") {
      snapshot.sessionStorage = data.session_storage as Record<string, Record<string, string>>;
    }
    if (
      data.identity_field === "email"
      || data.identity_field === "phone"
      || data.identity_field === "username"
    ) {
      snapshot.identityField = data.identity_field;
    }
    if (typeof data.identity_value === "string" && data.identity_value) {
      snapshot.identityValue = data.identity_value;
    }
    return snapshot;
  }

  private resolveTargetParts(target: PlaywrightAuthTarget): {
    context: PlaywrightContextLike;
    page: PlaywrightPageLike | null;
  } {
    if (isPageLike(target)) {
      return { context: target.context(), page: target };
    }
    return { context: target, page: null };
  }

  private resolveOriginForTarget(target: PlaywrightAuthTarget, explicitOrigin?: string): string {
    if (explicitOrigin) {
      return normalizeOrigin(explicitOrigin);
    }
    const { context, page } = this.resolveTargetParts(target);
    const fromPage = page ? normalizeOriginSafe(page.url()) : null;
    if (fromPage) {
      return fromPage;
    }
    const pages = typeof context.pages === "function" ? context.pages() : [];
    for (const candidate of pages) {
      const fromCandidate = normalizeOriginSafe(candidate.url());
      if (fromCandidate) {
        return fromCandidate;
      }
    }
    const cfg = this.resolveConfig();
    const fromBaseUrl = normalizeOriginSafe(cfg.baseUrl);
    if (fromBaseUrl) {
      return fromBaseUrl;
    }
    throw new MinoConfigError(
      "Unable to determine web auth origin. Pass opts.origin, navigate the page to an http(s) URL first, or set BASE_URL / MINO_BASE_URL.",
    );
  }

  private findPagesAtOrigin(target: PlaywrightAuthTarget, expectedOrigin: string): PlaywrightPageLike[] {
    const { context, page } = this.resolveTargetParts(target);
    const matched: PlaywrightPageLike[] = [];
    const seen = new Set<PlaywrightPageLike>();

    const check = (candidate: PlaywrightPageLike | null): void => {
      if (!candidate || seen.has(candidate)) {
        return;
      }
      if (normalizeOriginSafe(candidate.url()) === expectedOrigin) {
        seen.add(candidate);
        matched.push(candidate);
      }
    };

    check(page);
    if (typeof context.pages === "function") {
      for (const candidate of context.pages()) {
        check(candidate);
      }
    }
    return matched;
  }

  async saveAuth(
    target: PlaywrightAuthTarget,
    account: MinoAccount,
    opts: SaveAuthOptions = {},
  ): Promise<SaveAuthResult> {
    const origin = this.resolveOriginForTarget(target, opts.origin);
    const cfg = this.resolveConfig();
    if (cfg.mode === "offline" || account.offline) {
      return { revision: "", expiresAt: 0 };
    }

    const { context } = this.resolveTargetParts(target);
    const rawStorageState = await context.storageState();
    const storageState = filterStorageState(rawStorageState, origin);

    const sessionStorage: Record<string, Record<string, string>> = {};
    const matchingPages = this.findPagesAtOrigin(target, origin);
    if (matchingPages.length > 0) {
      try {
        const rawSession = await matchingPages[0].evaluate(readBrowserSessionStorage, SEED_MARKER_KEY);
        if (rawSession && typeof rawSession === "object") {
          const filtered: Record<string, string> = {};
          for (const [key, value] of Object.entries(rawSession)) {
            if (key !== SEED_MARKER_KEY && typeof key === "string" && typeof value === "string") {
              filtered[key] = value;
            }
          }
          if (Object.keys(filtered).length > 0) {
            sessionStorage[origin] = filtered;
          }
        }
      } catch {
        // Ignore evaluation errors (e.g. page closed or navigating).
      }
    }

    const identity = resolveIdentity(account, opts.identityField);

    const payload = omitUndefined({
      account_id: account.accountId,
      slot: account.slot,
      origin,
      surface: opts.surface,
      ttl_seconds: opts.ttlSeconds,
      storage_state: storageState,
      session_storage: sessionStorage,
      identity_field: identity?.field,
      identity_value: identity?.value,
    });

    const data = await this.request<Record<string, unknown>>("/auth/save", payload);
    return {
      revision: asString(data.revision),
      expiresAt: typeof data.expires_at === "number" ? data.expires_at : 0,
    };
  }

  async restoreAuth(
    target: PlaywrightAuthTarget,
    account: MinoAccount,
    opts: RestoreAuthOptions = {},
  ): Promise<RestoreAuthResult> {
    const origin = this.resolveOriginForTarget(target, opts.origin);
    const snapshot = await this.getAuth(account, { origin, surface: opts.surface });
    if (snapshot.state !== "available") {
      return {
        restored: false,
        state: snapshot.state,
        revision: snapshot.revision,
      };
    }

    const { context } = this.resolveTargetParts(target);
    const filteredState = filterStorageState(snapshot.storageState, origin);

    if (filteredState.cookies.length > 0) {
      await context.addCookies(filteredState.cookies);
    }

    const localEntries: Array<[string, string]> = [];
    for (const item of filteredState.origins) {
      if (item.origin === origin) {
        for (const entry of item.localStorage) {
          localEntries.push([entry.name, entry.value]);
        }
      }
    }

    const sessionEntries: Array<[string, string]> = [];
    const originSession = snapshot.sessionStorage?.[origin];
    if (originSession && typeof originSession === "object") {
      for (const [key, value] of Object.entries(originSession)) {
        if (key !== SEED_MARKER_KEY && typeof value === "string") {
          sessionEntries.push([key, value]);
        }
      }
    }

    if (localEntries.length > 0 || sessionEntries.length > 0) {
      const seedPayload: StorageSeedPayload = {
        expectedOrigin: origin,
        seedKey: snapshot.revision || "mino-auth",
        localEntries,
        sessionEntries,
      };
      await context.addInitScript(applyBrowserStorage, seedPayload);

      const matchingPages = this.findPagesAtOrigin(target, origin);
      for (const page of matchingPages) {
        try {
          await page.evaluate(applyBrowserStorage, seedPayload);
        } catch {
          // Page may be navigating or closed; init script will still seed on next load.
        }
      }
    }

    return {
      restored: true,
      state: "available",
      revision: snapshot.revision,
    };
  }

  async invalidateAuth(account: MinoAccount, opts: InvalidateAuthOptions): Promise<boolean> {
    const origin = normalizeOrigin(opts.origin);
    const cfg = this.resolveConfig();
    if (cfg.mode === "offline" || account.offline) {
      return false;
    }

    const payload = omitUndefined({
      account_id: account.accountId,
      slot: account.slot,
      origin,
      surface: opts.surface,
      revision: opts.revision,
    });

    const data = await this.request<Record<string, unknown>>("/auth/invalidate", payload);
    return Boolean(data.invalidated);
  }

  async auth(target: PlaywrightAuthTarget, opts: AuthOptions = {}): Promise<AuthResult> {
    const account = opts.account ?? (await this.account({
      accountId: opts.accountId,
      role: opts.role,
      templateId: opts.templateId,
      env: opts.env,
      appId: opts.appId,
      facets: opts.facets,
      lifecycle: opts.lifecycle,
      slot: opts.slot,
      ttlSeconds: opts.leaseTtlSeconds,
    }));

    const origin = this.resolveOriginForTarget(target, opts.origin);
    let restored = false;
    let revision: string | undefined;

    if (!opts.fresh) {
      const restoreResult = await this.restoreAuth(target, account, {
        origin,
        surface: opts.surface,
      });
      if (restoreResult.restored) {
        revision = restoreResult.revision;
        if (opts.verify) {
          const valid = await opts.verify(account);
          if (valid) {
            restored = true;
          } else {
            if (revision) {
              await this.invalidateAuth(account, {
                origin,
                revision,
                surface: opts.surface,
              }).catch(() => false);
            }
            revision = undefined;
          }
        } else {
          restored = true;
        }
      }
    }

    if (!restored && opts.login) {
      await opts.login(account);
      const saved = await this.saveAuth(target, account, {
        origin,
        surface: opts.surface,
        ttlSeconds: opts.ttlSeconds,
        identityField: opts.identityField,
      });
      revision = saved.revision || undefined;
    }

    return {
      account,
      restored,
      revision,
      origin,
    };
  }
}

export function createMinoClient(options?: MinoClientOptions): MinoClient {
  return new MinoClient(options);
}

export const mino: MinoClient = createMinoClient();
