"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { AlertCircle, Info, Loader2, UserPlus } from "lucide-react";
import { AuthShell } from "@/components/auth/auth-shell";
import { PasswordInput } from "@/components/auth/password-input";
import { useAuth } from "@/components/providers/auth-provider";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useLanguage } from "@/hooks/use-language";
import { ApiHttpError, ApiNotConfiguredError } from "@/lib/api-client";
import { registerSchema, sanitizeNextPath } from "@/lib/auth-validation";

type RegisterFieldErrors = Partial<
  Record<"name" | "email" | "password" | "confirmPassword", string>
>;

export function RegisterView() {
  const { t } = useLanguage();
  const router = useRouter();
  const searchParams = useSearchParams();
  const { status, backendConfigured, register } = useAuth();

  const nextPath = sanitizeNextPath(searchParams.get("next"));

  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [fieldErrors, setFieldErrors] = useState<RegisterFieldErrors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  // Redirect authenticated users away from /register
  useEffect(() => {
    if (status === "authenticated") {
      router.replace(nextPath);
    }
  }, [nextPath, router, status]);

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setFormError(null);

    const parsed = registerSchema.safeParse({
      name,
      email,
      password,
      confirmPassword,
    });
    if (!parsed.success) {
      const nextErrors: RegisterFieldErrors = {};
      for (const issue of parsed.error.issues) {
        const key = issue.path[0] as keyof RegisterFieldErrors;
        if (key && !nextErrors[key]) {
          nextErrors[key] = issue.message;
        }
      }
      setFieldErrors(nextErrors);
      return;
    }

    setFieldErrors({});
    setIsSubmitting(true);

    try {
      // Backend assigns lowest-privilege 'member' role and establishes HttpOnly session cookies.
      await register(parsed.data.name, parsed.data.email, parsed.data.password);
      router.replace(nextPath);
    } catch (error) {
      if (error instanceof ApiNotConfiguredError) {
        setFormError(t.auth.backendUnconfiguredDesc);
      } else if (error instanceof ApiHttpError) {
        setFormError(error.message);
      } else {
        setFormError(
          error instanceof Error
            ? error.message
            : "Unable to create account. Please try again."
        );
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  if (status === "loading" || status === "authenticated") {
    return (
      <AuthShell>
        <div className="flex flex-col items-center justify-center gap-3 py-12 text-center">
          <Loader2 className="h-6 w-6 animate-spin text-accent" aria-hidden="true" />
          <p className="text-sm font-medium text-muted-foreground">
            {status === "authenticated" ? t.auth.redirecting : t.auth.checkingSession}
          </p>
        </div>
      </AuthShell>
    );
  }

  return (
    <AuthShell>
      <Card className="shadow-sm">
        <CardHeader className="space-y-1.5 p-6 pb-4">
          <CardTitle className="text-xl font-bold tracking-tight">
            {t.auth.registerTitle}
          </CardTitle>
          <CardDescription className="text-xs">
            {t.auth.registerSubtitle}
          </CardDescription>
        </CardHeader>

        <CardContent className="space-y-4 px-6 pb-6 pt-0">
          {!backendConfigured ? (
            <div
              role="status"
              className="flex items-start gap-2.5 rounded-lg border border-blue-200 bg-accent-soft p-3 text-xs text-slate-800"
            >
              <Info className="mt-0.5 h-4 w-4 shrink-0 text-accent" aria-hidden="true" />
              <div className="space-y-0.5">
                <div className="font-semibold text-primary">
                  {t.auth.backendUnconfiguredTitle}
                </div>
                <p className="leading-relaxed text-slate-700">
                  {t.auth.backendUnconfiguredDesc}
                </p>
              </div>
            </div>
          ) : null}

          {formError ? (
            <div
              role="alert"
              className="flex items-start gap-2.5 rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-900"
            >
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-700" aria-hidden="true" />
              <p className="leading-relaxed">{formError}</p>
            </div>
          ) : null}

          <form onSubmit={handleSubmit} className="space-y-4" noValidate>
            <div className="space-y-1.5">
              <Label htmlFor="register-name">{t.auth.fullNameLabel}</Label>
              <Input
                id="register-name"
                name="name"
                type="text"
                autoComplete="name"
                placeholder={t.auth.fullNamePlaceholder}
                value={name}
                onChange={(e) => {
                  setName(e.target.value);
                  if (fieldErrors.name) {
                    setFieldErrors((prev) => ({ ...prev, name: undefined }));
                  }
                }}
                aria-invalid={Boolean(fieldErrors.name)}
                aria-describedby={fieldErrors.name ? "register-name-error" : undefined}
                disabled={isSubmitting}
                required
              />
              {fieldErrors.name ? (
                <p id="register-name-error" role="alert" className="text-[11px] font-medium text-red-700">
                  {fieldErrors.name}
                </p>
              ) : null}
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="register-email">{t.auth.emailLabel}</Label>
              <Input
                id="register-email"
                name="email"
                type="email"
                autoComplete="email"
                placeholder={t.auth.emailPlaceholder}
                value={email}
                onChange={(e) => {
                  setEmail(e.target.value);
                  if (fieldErrors.email) {
                    setFieldErrors((prev) => ({ ...prev, email: undefined }));
                  }
                }}
                aria-invalid={Boolean(fieldErrors.email)}
                aria-describedby={fieldErrors.email ? "register-email-error" : undefined}
                disabled={isSubmitting}
                required
              />
              {fieldErrors.email ? (
                <p id="register-email-error" role="alert" className="text-[11px] font-medium text-red-700">
                  {fieldErrors.email}
                </p>
              ) : null}
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="register-password">{t.auth.passwordLabel}</Label>
              <PasswordInput
                id="register-password"
                name="password"
                autoComplete="new-password"
                placeholder={t.auth.passwordPlaceholder}
                value={password}
                onChange={(e) => {
                  setPassword(e.target.value);
                  if (fieldErrors.password) {
                    setFieldErrors((prev) => ({ ...prev, password: undefined }));
                  }
                }}
                hasError={Boolean(fieldErrors.password)}
                aria-describedby="register-password-helper"
                disabled={isSubmitting}
                required
              />
              {fieldErrors.password ? (
                <p
                  id="register-password-helper"
                  role="alert"
                  className="text-[11px] font-medium text-red-700"
                >
                  {fieldErrors.password}
                </p>
              ) : (
                <p id="register-password-helper" className="text-[11px] text-muted-foreground">
                  {t.auth.passwordRules}
                </p>
              )}
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="register-confirm-password">
                {t.auth.confirmPasswordLabel}
              </Label>
              <PasswordInput
                id="register-confirm-password"
                name="confirmPassword"
                autoComplete="new-password"
                placeholder={t.auth.confirmPasswordPlaceholder}
                value={confirmPassword}
                onChange={(e) => {
                  setConfirmPassword(e.target.value);
                  if (fieldErrors.confirmPassword) {
                    setFieldErrors((prev) => ({ ...prev, confirmPassword: undefined }));
                  }
                }}
                hasError={Boolean(fieldErrors.confirmPassword)}
                aria-describedby={
                  fieldErrors.confirmPassword ? "register-confirm-error" : undefined
                }
                disabled={isSubmitting}
                required
              />
              {fieldErrors.confirmPassword ? (
                <p
                  id="register-confirm-error"
                  role="alert"
                  className="text-[11px] font-medium text-red-700"
                >
                  {fieldErrors.confirmPassword}
                </p>
              ) : null}
            </div>

            <Button type="submit" size="lg" className="w-full" disabled={isSubmitting}>
              {isSubmitting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                  <span>{t.auth.creatingAccount}</span>
                </>
              ) : (
                <>
                  <UserPlus className="h-4 w-4" aria-hidden="true" />
                  <span>{t.auth.createAccountButton}</span>
                </>
              )}
            </Button>
          </form>
        </CardContent>

        <CardFooter className="justify-center border-t border-border bg-muted/30 px-6 py-4 text-xs text-muted-foreground">
          <span>{t.auth.haveAccountPrompt}</span>
          <Link
            href={
              nextPath !== "/"
                ? `/login?next=${encodeURIComponent(nextPath)}`
                : "/login"
            }
            className="ml-1.5 font-semibold text-primary underline-offset-4 hover:underline"
          >
            {t.auth.signInLink}
          </Link>
        </CardFooter>
      </Card>
    </AuthShell>
  );
}
