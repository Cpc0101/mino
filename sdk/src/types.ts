export type IdentityField = "username" | "email" | "phone";

export interface MinoAccountLease {
  lease_id?: string;
  holder?: string;
  expires_at?: number;
  [key: string]: unknown;
}

export interface MinoAccount {
  /** Alias for accountId for developer ergonomics. */
  id: string;
  accountId: string;
  slot: string;
  projectId: string;
  appId: string;
  env: string;
  username: string;
  email: string;
  phone: string;
  password: string;
  otp: string;
  facets: Record<string, unknown>;
  lease: MinoAccountLease | null;
  reused: boolean;
  /** True when constructed from local MINO_ACCOUNT_* env fallback without a runtime endpoint. */
  offline?: boolean;
}

export interface AccountLeaseOptions {
  accountId?: string;
  role?: string;
  templateId?: string;
  env?: string;
  appId?: string;
  facets?: Record<string, unknown>;
  lifecycle?: string;
  slot?: string;
  ttlSeconds?: number;
}

export interface ReleaseOptions {
  slot?: string;
  tainted?: boolean;
  reason?: string;
}

export interface ReleaseResult {
  accountId: string;
  slot: string;
  released: boolean;
  tainted: boolean;
  reason: string;
}

export interface ReleaseAllOptions {
  taintOnError?: boolean;
  reason?: string;
}

export interface OtpOptions {
  accountId?: string;
  slot?: string;
  envProfile?: string;
  envSurface?: string;
  sinceTs?: number;
  lookbackSeconds?: number;
  timeoutMs?: number;
  pollIntervalMs?: number;
  subjectContains?: string;
  fromAllowlist?: string[];
}

export interface OtpResult {
  accountId: string;
  code: string;
  source: string;
  requiresHuman: boolean;
  hint: string;
}

export interface StorageCookie {
  name: string;
  value: string;
  domain: string;
  path: string;
  expires?: number;
  httpOnly?: boolean;
  secure?: boolean;
  sameSite?: "Strict" | "Lax" | "None";
  [key: string]: unknown;
}

export interface StorageLocalEntry {
  name: string;
  value: string;
}

export interface StorageOrigin {
  origin: string;
  localStorage: StorageLocalEntry[];
}

export interface StorageState {
  cookies: StorageCookie[];
  origins: StorageOrigin[];
}

export type WebAuthSnapshotState = "available" | "missing" | "expired" | "invalidated";

export interface WebAuthSnapshot {
  state: WebAuthSnapshotState;
  accountId: string;
  origin: string;
  revision?: string;
  expiresAt?: number;
  storageState?: StorageState;
  sessionStorage?: Record<string, Record<string, string>>;
  identityField?: IdentityField;
  identityValue?: string;
}

export interface GetAuthOptions {
  origin: string;
  surface?: string;
}

export interface SaveAuthOptions {
  origin?: string;
  surface?: string;
  ttlSeconds?: number;
  identityField?: IdentityField;
}

export interface SaveAuthResult {
  revision: string;
  expiresAt: number;
}

export interface RestoreAuthOptions {
  origin?: string;
  surface?: string;
}

export interface RestoreAuthResult {
  restored: boolean;
  state: WebAuthSnapshotState;
  revision?: string;
}

export interface InvalidateAuthOptions {
  origin: string;
  revision: string;
  surface?: string;
}

export interface PlaywrightPageLike {
  url(): string;
  context(): PlaywrightContextLike;
  evaluate<R, Arg = unknown>(
    pageFunction: ((arg: Arg) => R | Promise<R>) | string,
    arg?: Arg,
  ): Promise<R>;
}

export interface PlaywrightContextLike {
  storageState(options?: { path?: string }): Promise<StorageState>;
  addCookies(cookies: StorageCookie[]): Promise<void>;
  addInitScript<Arg = unknown>(
    script: ((arg: Arg) => unknown) | string | { path?: string; content?: string },
    arg?: Arg,
  ): Promise<void>;
  pages?(): PlaywrightPageLike[];
}

export type PlaywrightAuthTarget = PlaywrightPageLike | PlaywrightContextLike;

export interface AuthOptions extends Omit<AccountLeaseOptions, "ttlSeconds"> {
  /** Reuse an already-leased account instead of leasing a new one. */
  account?: MinoAccount;
  /** Target origin (e.g. "https://app.example.com"). Defaults to page.url(), MINO_BASE_URL, BASE_URL, or staged base_url. */
  origin?: string;
  /** Optional surface identifier (e.g. "web", "admin", "mweb"). */
  surface?: string;
  /** Snapshot TTL in seconds when saving after login (60..604800). */
  ttlSeconds?: number;
  /** Account lease TTL in seconds if leasing a new account. */
  leaseTtlSeconds?: number;
  /** Account identity field bound to the snapshot ("email" | "phone" | "username"). Auto-detected if omitted. */
  identityField?: IdentityField;
  /** Skip cached snapshot restore and always run login(). */
  fresh?: boolean;
  /** Verify whether a restored session is still authenticated; return false to invalidate and re-login. */
  verify?: (account: MinoAccount) => boolean | Promise<boolean>;
  /** Perform login when no valid cached snapshot is available. */
  login?: (account: MinoAccount) => unknown | Promise<unknown>;
}

export interface AuthResult {
  account: MinoAccount;
  restored: boolean;
  revision?: string;
  origin: string;
}

export type FetchLike = (
  input: string | URL,
  init?: RequestInit,
) => Promise<Response>;

export interface MinoClientOptions {
  runtimeUrl?: string;
  token?: string;
  runId?: string;
  platform?: string;
  baseUrl?: string;
  timeoutMs?: number;
  fetch?: FetchLike;
  env?: Record<string, string | undefined>;
}

export interface ResolvedRuntimeConfig {
  mode: "runtime" | "offline" | "unconfigured";
  runtimeUrl: string;
  token: string;
  runId: string;
  platform: string;
  baseUrl: string;
  source: "options" | "file" | "env" | "offline_env" | "none";
}
