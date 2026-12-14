import fs from "node:fs";
import { MinoConfigError } from "./errors.js";
import type {
  AccountLeaseOptions,
  MinoAccount,
  MinoClientOptions,
  ResolvedRuntimeConfig,
} from "./types.js";

interface RuntimeFilePayload {
  url?: unknown;
  token?: unknown;
  run_id?: unknown;
  platform?: unknown;
  base_url?: unknown;
}

function cleanString(value: unknown): string {
  return typeof value === "string" ? value.trim() : "";
}

function stripTrailingSlash(url: string): string {
  return url.replace(/\/+$/, "");
}

function readRuntimeFile(filePath: string): RuntimeFilePayload {
  let raw: string;
  try {
    raw = fs.readFileSync(filePath, "utf8");
  } catch (error) {
    throw new MinoConfigError(
      `Failed to read MINO_RUNTIME_FILE (${filePath}): ${error instanceof Error ? error.message : String(error)}`,
      { cause: error },
    );
  }
  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch (error) {
    throw new MinoConfigError(
      `Failed to parse MINO_RUNTIME_FILE (${filePath}) as JSON: ${error instanceof Error ? error.message : String(error)}`,
      { cause: error },
    );
  }
  if (typeof parsed !== "object" || parsed === null || Array.isArray(parsed)) {
    throw new MinoConfigError(`MINO_RUNTIME_FILE (${filePath}) must contain a JSON object`);
  }
  return parsed as RuntimeFilePayload;
}

export function readOfflineAccount(
  env: Record<string, string | undefined> = process.env,
  opts?: AccountLeaseOptions,
): MinoAccount | null {
  const accountId = cleanString(env.MINO_ACCOUNT_ID);
  const username = cleanString(env.MINO_ACCOUNT_USERNAME);
  const email = cleanString(env.MINO_ACCOUNT_EMAIL);
  const phone = cleanString(env.MINO_ACCOUNT_PHONE);
  const password = cleanString(env.MINO_ACCOUNT_PASSWORD);
  const otp = cleanString(env.MINO_ACCOUNT_OTP);

  if (!accountId && !username && !email && !phone && !password && !otp) {
    return null;
  }

  const resolvedId = accountId || "offline-local";
  return {
    id: resolvedId,
    accountId: resolvedId,
    slot: cleanString(opts?.slot) || "default",
    projectId: "",
    appId: cleanString(opts?.appId),
    env: cleanString(opts?.env) || "local",
    username,
    email,
    phone,
    password,
    otp,
    facets: opts?.facets ? { ...opts.facets } : {},
    lease: null,
    reused: true,
    offline: true,
  };
}

export function resolveRuntimeConfig(options: MinoClientOptions = {}): ResolvedRuntimeConfig {
  const env = options.env ?? process.env;

  const optUrl = cleanString(options.runtimeUrl);
  const optToken = cleanString(options.token);
  const optRunId = cleanString(options.runId);
  const optPlatform = cleanString(options.platform);
  const optBaseUrl = cleanString(options.baseUrl);

  const envRunId = cleanString(env.MINO_RUN_ID);
  const envPlatform = cleanString(env.MINO_PLATFORM);
  const envBaseUrl = cleanString(env.MINO_BASE_URL) || cleanString(env.BASE_URL);

  // Priority 1: Explicit runtimeUrl + token in constructor options.
  if (optUrl && optToken) {
    return {
      mode: "runtime",
      runtimeUrl: stripTrailingSlash(optUrl),
      token: optToken,
      runId: optRunId || envRunId,
      platform: optPlatform || envPlatform,
      baseUrl: optBaseUrl || envBaseUrl,
      source: "options",
    };
  }

  // Priority 2: MINO_RUNTIME_FILE staged by mino-runner (0600 JSON).
  const runtimeFile = cleanString(env.MINO_RUNTIME_FILE);
  if (runtimeFile) {
    const fileData = readRuntimeFile(runtimeFile);
    const fileUrl = cleanString(fileData.url);
    const fileToken = cleanString(fileData.token);
    const url = optUrl || fileUrl;
    const token = optToken || fileToken;
    if (!url) {
      throw new MinoConfigError(`MINO_RUNTIME_FILE (${runtimeFile}) is missing a non-empty "url" field`);
    }
    return {
      mode: "runtime",
      runtimeUrl: stripTrailingSlash(url),
      token,
      runId: optRunId || cleanString(fileData.run_id) || envRunId,
      platform: optPlatform || cleanString(fileData.platform) || envPlatform,
      baseUrl: optBaseUrl || cleanString(fileData.base_url) || envBaseUrl,
      source: optUrl ? "options" : "file",
    };
  }

  // Priority 3: MINO_RUNTIME_URL + MINO_RUNTIME_TOKEN (or MINO_UPLOAD_TOKEN), or partial explicit runtimeUrl.
  const envUrl = cleanString(env.MINO_RUNTIME_URL);
  const resolvedUrl = optUrl || envUrl;
  if (resolvedUrl) {
    const token = optToken || cleanString(env.MINO_RUNTIME_TOKEN) || cleanString(env.MINO_UPLOAD_TOKEN);
    return {
      mode: "runtime",
      runtimeUrl: stripTrailingSlash(resolvedUrl),
      token,
      runId: optRunId || envRunId,
      platform: optPlatform || envPlatform,
      baseUrl: optBaseUrl || envBaseUrl,
      source: optUrl ? "options" : "env",
    };
  }

  // Priority 4: Local offline fallback via MINO_ACCOUNT_* env vars.
  if (readOfflineAccount(env)) {
    return {
      mode: "offline",
      runtimeUrl: "",
      token: "",
      runId: optRunId || envRunId,
      platform: optPlatform || envPlatform,
      baseUrl: optBaseUrl || envBaseUrl,
      source: "offline_env",
    };
  }

  return {
    mode: "unconfigured",
    runtimeUrl: "",
    token: "",
    runId: optRunId || envRunId,
    platform: optPlatform || envPlatform,
    baseUrl: optBaseUrl || envBaseUrl,
    source: "none",
  };
}
