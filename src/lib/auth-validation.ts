import { z } from "zod";

const HAS_LETTER = /[A-Za-z]/;
const HAS_DIGIT = /\d/;

export const loginSchema = z.object({
  email: z
    .string()
    .trim()
    .min(1, "Email is required.")
    .max(320, "Email is too long.")
    .email("Enter a valid email address.")
    .transform((val) => val.toLowerCase()),
  password: z
    .string()
    .min(1, "Password is required.")
    .max(128, "Password is too long."),
});

export const registerSchema = z
  .object({
    name: z
      .string()
      .trim()
      .min(2, "Full name must be at least 2 characters.")
      .max(160, "Full name is too long."),
    email: z
      .string()
      .trim()
      .min(1, "Email is required.")
      .max(320, "Email is too long.")
      .email("Enter a valid email address.")
      .transform((val) => val.toLowerCase()),
    password: z
      .string()
      .min(8, "Password must be at least 8 characters.")
      .max(128, "Password must be 128 characters or fewer.")
      .refine((val) => HAS_LETTER.test(val) && HAS_DIGIT.test(val), {
        message: "Password must contain at least one letter and one digit.",
      }),
    confirmPassword: z.string().min(1, "Please confirm your password."),
  })
  .refine((data) => data.password === data.confirmPassword, {
    message: "Passwords do not match.",
    path: ["confirmPassword"],
  });

export type LoginFormValues = z.infer<typeof loginSchema>;
export type RegisterFormValues = z.infer<typeof registerSchema>;

/**
 * Validates post-authentication redirect targets to prevent open-redirect
 * vulnerabilities. Only relative internal paths are permitted.
 */
export function sanitizeNextPath(raw: string | null | undefined): string {
  if (!raw) return "/";
  const trimmed = raw.trim();
  if (!trimmed.startsWith("/") || trimmed.startsWith("//")) return "/";
  if (trimmed.includes("\\") || trimmed.includes("\r") || trimmed.includes("\n")) {
    return "/";
  }
  if (trimmed === "/login" || trimmed.startsWith("/login?")) return "/";
  if (trimmed === "/register" || trimmed.startsWith("/register?")) return "/";
  return trimmed;
}

export function getUserInitials(name: string | null | undefined): string {
  if (!name) return "LF";
  const parts = name
    .trim()
    .split(/\s+/)
    .filter(Boolean);
  if (parts.length === 0) return "LF";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}
