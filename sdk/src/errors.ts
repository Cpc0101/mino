export interface MinoErrorOptions {
  code?: string;
  status?: number;
  details?: unknown;
  cause?: unknown;
}

export class MinoError extends Error {
  readonly code: string;
  readonly status?: number;
  readonly details?: unknown;

  constructor(message: string, options: MinoErrorOptions = {}) {
    super(message, options.cause !== undefined ? { cause: options.cause } : undefined);
    this.name = "MinoError";
    this.code = options.code ?? "MINO_ERROR";
    this.status = options.status;
    this.details = options.details;
    Object.setPrototypeOf(this, new.target.prototype);
  }
}

export class MinoConfigError extends MinoError {
  constructor(message: string, options: Omit<MinoErrorOptions, "code"> & { code?: string } = {}) {
    super(message, {
      ...options,
      code: options.code ?? "MINO_CONFIG_ERROR",
    });
    this.name = "MinoConfigError";
  }
}

export class MinoAccountUnavailableError extends MinoError {
  constructor(message: string, options: Omit<MinoErrorOptions, "code" | "status"> & { code?: string; status?: number } = {}) {
    super(message, {
      ...options,
      code: options.code ?? "MINO_ACCOUNT_UNAVAILABLE",
      status: options.status ?? 409,
    });
    this.name = "MinoAccountUnavailableError";
  }
}

export interface MinoHumanOtpRequiredErrorOptions extends Omit<MinoErrorOptions, "code"> {
  accountId: string;
  source?: string;
  hint?: string;
  code?: string;
}

export class MinoHumanOtpRequiredError extends MinoError {
  readonly accountId: string;
  readonly source: string;
  readonly hint: string;

  constructor(message: string, options: MinoHumanOtpRequiredErrorOptions) {
    super(message, {
      ...options,
      code: options.code ?? "MINO_HUMAN_OTP_REQUIRED",
    });
    this.name = "MinoHumanOtpRequiredError";
    this.accountId = options.accountId;
    this.source = options.source ?? "";
    this.hint = options.hint ?? "";
  }
}
