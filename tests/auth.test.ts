import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  getUserInitials,
  loginSchema,
  registerSchema,
  sanitizeNextPath,
} from "../src/lib/auth-validation.ts";
import { AuthSessionManager } from "../src/lib/auth-session.ts";
import type { AuthService, AuthSessionResponse, AuthUser } from "../src/services/api/interfaces.ts";

class FakeHttpError extends Error {
  readonly status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

const SAMPLE_USER: AuthUser = {
  id: "00000000-0000-4000-8000-000000000001",
  name: "Aditi Sharma",
  email: "aditi@example.com",
  role: "member",
  is_active: true,
  created_at: "2026-12-26T00:00:00Z",
  updated_at: "2026-12-26T00:00:00Z",
};

const SAMPLE_SESSION: AuthSessionResponse = {
  user: SAMPLE_USER,
  token_type: "bearer",
  expires_at: "2026-12-26T00:15:00Z",
  csrf_token: "csrf-token-1",
};

describe("loginSchema validation", () => {
  it("normalizes valid email and accepts non-empty password", () => {
    const result = loginSchema.safeParse({
      email: "  Aditi@Example.COM ",
      password: "Password1",
    });
    assert.equal(result.success, true);
    if (result.success) {
      assert.equal(result.data.email, "aditi@example.com");
    }
  });

  it("rejects invalid email and empty password", () => {
    assert.equal(loginSchema.safeParse({ email: "not-an-email", password: "x" }).success, false);
    assert.equal(loginSchema.safeParse({ email: "a@b.com", password: "" }).success, false);
  });
});

describe("registerSchema validation", () => {
  it("accepts valid strong registration payload", () => {
    const result = registerSchema.safeParse({
      name: "  Aditi Sharma ",
      email: "Aditi@Example.com",
      password: "StrongPassword9",
      confirmPassword: "StrongPassword9",
    });
    assert.equal(result.success, true);
    if (result.success) {
      assert.equal(result.data.name, "Aditi Sharma");
      assert.equal(result.data.email, "aditi@example.com");
    }
  });

  it("rejects short name, weak password, and mismatched confirmation", () => {
    assert.equal(
      registerSchema.safeParse({
        name: "A",
        email: "a@example.com",
        password: "StrongPassword9",
        confirmPassword: "StrongPassword9",
      }).success,
      false
    );
    assert.equal(
      registerSchema.safeParse({
        name: "Aditi",
        email: "a@example.com",
        password: "onlyletterslong",
        confirmPassword: "onlyletterslong",
      }).success,
      false
    );
    assert.equal(
      registerSchema.safeParse({
        name: "Aditi",
        email: "a@example.com",
        password: "StrongPassword9",
        confirmPassword: "DifferentPassword9",
      }).success,
      false
    );
  });
});

describe("sanitizeNextPath & getUserInitials", () => {
  it("blocks open redirects and auth-loop targets", () => {
    assert.equal(sanitizeNextPath("/new-search"), "/new-search");
    assert.equal(sanitizeNextPath("https://evil.com"), "/");
    assert.equal(sanitizeNextPath("//evil.com/path"), "/");
    assert.equal(sanitizeNextPath("/\\evil"), "/");
    assert.equal(sanitizeNextPath("/login"), "/");
    assert.equal(sanitizeNextPath("/register?next=/crm"), "/");
    assert.equal(sanitizeNextPath(null), "/");
  });

  it("computes initials cleanly", () => {
    assert.equal(getUserInitials("Aditi Sharma"), "AS");
    assert.equal(getUserInitials("Vikram"), "VI");
    assert.equal(getUserInitials(""), "LF");
  });
});

describe("AuthSessionManager", () => {
  it("returns unauthenticated when backend is not configured (never fakes login)", async () => {
    const unused = async () => {
      throw new Error("Should not be called");
    };
    const service: AuthService = {
      login: unused,
      register: unused,
      refresh: unused,
      logout: unused,
      me: unused,
    };
    const mgr = new AuthSessionManager({
      service,
      isConfigured: () => false,
      isUnauthorizedError: (e) => e instanceof FakeHttpError && e.status === 401,
    });
    const state = await mgr.resolveSession();
    assert.equal(state.status, "unauthenticated");
    assert.equal(state.user, null);
    assert.equal(state.backendConfigured, false);
  });

  it("recovers expired access token using one controlled refresh", async () => {
    let refreshCalls = 0;
    const service: AuthService = {
      login: async () => SAMPLE_SESSION,
      register: async () => SAMPLE_SESSION,
      refresh: async () => {
        refreshCalls += 1;
        return { ...SAMPLE_SESSION, csrf_token: "rotated-csrf" };
      },
      logout: async () => ({ revoked: true, message: "ok" }),
      me: async () => {
        throw new FakeHttpError(401, "Access token expired");
      },
    };
    const mgr = new AuthSessionManager({
      service,
      isConfigured: () => true,
      isUnauthorizedError: (e) => e instanceof FakeHttpError && e.status === 401,
    });
    const state = await mgr.resolveSession();
    assert.equal(state.status, "authenticated");
    assert.equal(state.user?.email, SAMPLE_USER.email);
    assert.equal(refreshCalls, 1);
    assert.equal(mgr.getCsrfToken(), "rotated-csrf");
  });

  it("coalesces concurrent refresh requests into a single in-flight call", async () => {
    let refreshCalls = 0;
    const service: AuthService = {
      login: async () => SAMPLE_SESSION,
      register: async () => SAMPLE_SESSION,
      refresh: async () => {
        refreshCalls += 1;
        await new Promise((resolve) => setTimeout(resolve, 25));
        return { ...SAMPLE_SESSION, csrf_token: "single-flight-csrf" };
      },
      logout: async () => ({ revoked: true, message: "ok" }),
      me: async () => SAMPLE_USER,
    };
    const mgr = new AuthSessionManager({
      service,
      isConfigured: () => true,
      isUnauthorizedError: (e) => e instanceof FakeHttpError && e.status === 401,
    });
    const results = await Promise.all([
      mgr.refreshSession(),
      mgr.refreshSession(),
      mgr.refreshSession(),
      mgr.refreshSession(),
      mgr.refreshSession(),
    ]);
    assert.equal(refreshCalls, 1);
    assert.equal(results.length, 5);
    assert.equal(mgr.getCsrfToken(), "single-flight-csrf");
  });

  it("marks session unauthenticated when refresh fails and clears CSRF on logout", async () => {
    let logoutCsrf: string | undefined;
    const service: AuthService = {
      login: async () => SAMPLE_SESSION,
      register: async () => SAMPLE_SESSION,
      refresh: async () => {
        throw new FakeHttpError(401, "Refresh revoked");
      },
      logout: async (csrf) => {
        logoutCsrf = csrf;
        return { revoked: true, message: "ok" };
      },
      me: async () => {
        throw new FakeHttpError(401, "Expired");
      },
    };
    const mgr = new AuthSessionManager({
      service,
      isConfigured: () => true,
      isUnauthorizedError: (e) => e instanceof FakeHttpError && e.status === 401,
    });

    await mgr.login(SAMPLE_USER.email, "StrongPass1");
    assert.equal(mgr.getCsrfToken(), "csrf-token-1");

    const expiredState = await mgr.resolveSession();
    assert.equal(expiredState.status, "unauthenticated");
    assert.equal(mgr.getCsrfToken(), null);

    await mgr.login(SAMPLE_USER.email, "StrongPass1");
    await mgr.logout();
    assert.equal(logoutCsrf, "csrf-token-1");
    assert.equal(mgr.getCsrfToken(), null);
  });
});
