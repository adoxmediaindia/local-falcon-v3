import type { AuthService, AuthSessionResponse, AuthUser } from "@/services/api/interfaces";

export type AuthStatus = "loading" | "authenticated" | "unauthenticated";

export interface AuthState {
  status: AuthStatus;
  user: AuthUser | null;
  error: string | null;
  backendConfigured: boolean;
}

/**
 * Framework-agnostic session coordinator handling:
 * - Initial `/auth/me` probe with controlled single-flight refresh on HTTP 401.
 * - Coalescing concurrent refresh callers into one in-flight request (no races).
 * - In-memory-only CSRF token retention (refresh tokens NEVER enter localStorage).
 */
export class AuthSessionManager {
  private readonly service: AuthService;
  private readonly isConfigured: () => boolean;
  private readonly isUnauthorizedError: (error: unknown) => boolean;
  private csrfToken: string | null = null;
  private refreshInFlight: Promise<AuthSessionResponse> | null = null;

  constructor(deps: {
    service: AuthService;
    isConfigured: () => boolean;
    isUnauthorizedError: (error: unknown) => boolean;
  }) {
    this.service = deps.service;
    this.isConfigured = deps.isConfigured;
    this.isUnauthorizedError = deps.isUnauthorizedError;
  }

  getCsrfToken(): string | null {
    return this.csrfToken;
  }

  clearCsrfToken(): void {
    this.csrfToken = null;
  }

  /**
   * Executes at most one refresh request at a time. Concurrent callers share
   * the same Promise, preventing refresh token reuse false positives.
   */
  refreshSession(): Promise<AuthSessionResponse> {
    if (this.refreshInFlight) {
      return this.refreshInFlight;
    }

    const promise = this.service
      .refresh(this.csrfToken ?? undefined)
      .then((session) => {
        this.csrfToken = session.csrf_token;
        return session;
      })
      .catch((error: unknown) => {
        this.csrfToken = null;
        throw error;
      })
      .finally(() => {
        this.refreshInFlight = null;
      });

    this.refreshInFlight = promise;
    return promise;
  }

  async resolveSession(): Promise<AuthState> {
    if (!this.isConfigured()) {
      this.csrfToken = null;
      return {
        status: "unauthenticated",
        user: null,
        error: null,
        backendConfigured: false,
      };
    }

    try {
      const user = await this.service.me();
      return {
        status: "authenticated",
        user,
        error: null,
        backendConfigured: true,
      };
    } catch (error) {
      if (!this.isUnauthorizedError(error)) {
        return {
          status: "unauthenticated",
          user: null,
          error: error instanceof Error ? error.message : "Unable to verify session.",
          backendConfigured: true,
        };
      }

      // Access token may be expired — attempt a single controlled refresh.
      try {
        const refreshed = await this.refreshSession();
        return {
          status: "authenticated",
          user: refreshed.user,
          error: null,
          backendConfigured: true,
        };
      } catch {
        this.csrfToken = null;
        return {
          status: "unauthenticated",
          user: null,
          error: null,
          backendConfigured: true,
        };
      }
    }
  }

  async login(email: string, password: string): Promise<AuthSessionResponse> {
    const session = await this.service.login({ email, password });
    this.csrfToken = session.csrf_token;
    return session;
  }

  async register(
    name: string,
    email: string,
    password: string
  ): Promise<AuthSessionResponse> {
    const session = await this.service.register({ name, email, password });
    this.csrfToken = session.csrf_token;
    return session;
  }

  async logout(): Promise<void> {
    try {
      await this.service.logout(this.csrfToken ?? undefined);
    } finally {
      this.csrfToken = null;
    }
  }
}
