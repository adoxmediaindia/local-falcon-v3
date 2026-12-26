import { publicEnv } from "@/config/env";

const CSRF_COOKIE_NAME = "lf_csrf_token";
const CSRF_HEADER_NAME = "X-CSRF-Token";
const MUTATING_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

export class ApiNotConfiguredError extends Error {
  constructor(
    message = "Backend API base URL (NEXT_PUBLIC_API_BASE_URL) is not configured."
  ) {
    super(message);
    this.name = "ApiNotConfiguredError";
  }
}

export class ApiHttpError extends Error {
  readonly status: number;
  readonly code: string | null;
  readonly requestId: string | null;

  constructor(
    status: number,
    message: string,
    code: string | null = null,
    requestId: string | null = null
  ) {
    super(message);
    this.name = "ApiHttpError";
    this.status = status;
    this.code = code;
    this.requestId = requestId;
  }
}

export interface RequestOptions extends Omit<RequestInit, "body"> {
  body?: unknown;
}

function readCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const escaped = name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const match = document.cookie.match(new RegExp(`(?:^|; )${escaped}=([^;]*)`));
  return match ? decodeURIComponent(match[1]) : null;
}

/**
 * Typed HTTP client for the FastAPI backend.
 *
 * Security model:
 * - Sends HttpOnly session cookies via `credentials: "include"`.
 * - Refresh tokens are NEVER stored in localStorage or sessionStorage.
 * - Echoes the readable double-submit CSRF cookie in `X-CSRF-Token` on
 *   state-changing requests.
 */
export async function apiRequest<TResponse>(
  path: string,
  options: RequestOptions = {}
): Promise<TResponse> {
  if (!publicEnv.apiBaseUrl) {
    throw new ApiNotConfiguredError();
  }

  const base = publicEnv.apiBaseUrl.replace(/\/+$/, "");
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  const url = `${base}${normalizedPath}`;
  const method = (options.method ?? "GET").toUpperCase();

  const headers = new Headers(options.headers);
  if (options.body !== undefined && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  if (MUTATING_METHODS.has(method) && !headers.has(CSRF_HEADER_NAME)) {
    const csrfToken = readCookie(CSRF_COOKIE_NAME);
    if (csrfToken) {
      headers.set(CSRF_HEADER_NAME, csrfToken);
    }
  }

  const response = await fetch(url, {
    ...options,
    method,
    credentials: options.credentials ?? "include",
    headers,
    body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
  });

  if (!response.ok) {
    let message = response.statusText || `API request failed with status ${response.status}`;
    let code: string | null = null;
    let requestId: string | null = response.headers.get("X-Request-ID");

    const rawText = await response.text().catch(() => "");
    if (rawText) {
      try {
        const parsed = JSON.parse(rawText) as {
          error?: { code?: string; message?: string; request_id?: string };
        };
        if (parsed.error?.message) message = parsed.error.message;
        if (parsed.error?.code) code = parsed.error.code;
        if (parsed.error?.request_id) requestId = parsed.error.request_id;
      } catch {
        message = rawText;
      }
    }

    throw new ApiHttpError(response.status, message, code, requestId);
  }

  return (await response.json()) as TResponse;
}

export async function apiDownloadBlob(
  path: string,
  options: { signal?: AbortSignal } = {}
): Promise<{ blob: Blob; filename: string | null }> {
  if (!publicEnv.apiBaseUrl) {
    throw new ApiNotConfiguredError();
  }
  const base = publicEnv.apiBaseUrl.replace(/\/+$/, "");
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  const url = `${base}${normalizedPath}`;

  const response = await fetch(url, {
    method: "GET",
    credentials: "include",
    signal: options.signal,
  });

  if (!response.ok) {
    const rawText = await response.text().catch(() => "");
    let message = response.statusText || `Download failed (${response.status})`;
    if (rawText) {
      try {
        const parsed = JSON.parse(rawText) as { error?: { message?: string } };
        if (parsed.error?.message) message = parsed.error.message;
      } catch {
        message = rawText;
      }
    }
    throw new ApiHttpError(response.status, message);
  }

  const disposition = response.headers.get("Content-Disposition") ?? "";
  const match = disposition.match(/filename="([^"]+)"/i);
  const blob = await response.blob();
  return { blob, filename: match ? match[1] : null };
}

export function isBackendConfigured(): boolean {
  return Boolean(publicEnv.apiBaseUrl);
}
