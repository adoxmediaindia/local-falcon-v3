import { z } from "zod";

const DEFAULT_MAP_STYLE_URL = "https://tiles.openfreemap.org/styles/positron";
const DEFAULT_MAP_ATTRIBUTION = "© OpenStreetMap contributors · © OpenFreeMap";
const DEFAULT_GEOCODING_BASE_URL = "https://nominatim.openstreetmap.org";

function isDisallowedGoogleMapUrl(url: string): boolean {
  const lower = url.toLowerCase();
  return (
    lower.includes("maps.googleapis.com") ||
    lower.includes("maps.google.com") ||
    lower.includes("mt0.google.com") ||
    lower.includes("mt1.google.com")
  );
}

const optionalUrlSchema = z
  .string()
  .trim()
  .transform((val) => (val === "" ? undefined : val))
  .pipe(
    z
      .string()
      .url()
      .refine((url) => !isDisallowedGoogleMapUrl(url), {
        message: "Google Maps URLs are not permitted. Use an OSM-compatible style URL.",
      })
      .optional()
  );

const optionalApiBaseUrlSchema = z
  .string()
  .trim()
  .transform((val) => (val === "" ? undefined : val))
  .pipe(
    z
      .string()
      .refine(
        (val) => {
          // Allow safe same-origin relative paths like "/api" (for Vercel rewrites),
          // but reject protocol-relative "//..." URLs to prevent open/off-origin redirects.
          if (val.startsWith("/")) {
            return !val.startsWith("//") && !/\s/.test(val);
          }
          try {
            const parsed = new URL(val);
            return parsed.protocol === "http:" || parsed.protocol === "https:";
          } catch {
            return false;
          }
        },
        {
          message:
            "NEXT_PUBLIC_API_BASE_URL must be an http(s):// URL or a relative path like /api.",
        }
      )
      .optional()
  );

const envSchema = z.object({
  NEXT_PUBLIC_APP_NAME: z.string().trim().min(1).default("LOCAL FALCON V3"),
  NEXT_PUBLIC_APP_TAGLINE: z
    .string()
    .trim()
    .min(1)
    .default("Discover Local Demand. Win More Business."),
  NEXT_PUBLIC_DEFAULT_LOCALE: z.enum(["en", "hi"]).default("en"),
  NEXT_PUBLIC_MAP_STYLE_URL: optionalUrlSchema,
  NEXT_PUBLIC_MAP_ATTRIBUTION: z.string().trim().optional(),
  NEXT_PUBLIC_GEOCODING_PROVIDER: z.enum(["nominatim", "api"]).default("nominatim"),
  NEXT_PUBLIC_GEOCODING_BASE_URL: optionalUrlSchema,
  NEXT_PUBLIC_API_BASE_URL: optionalApiBaseUrlSchema,
});

export interface PublicEnvConfig {
  appName: string;
  appTagline: string;
  defaultLocale: "en" | "hi";
  mapStyleUrl: string;
  mapAttribution: string;
  geocodingProvider: "nominatim" | "api";
  geocodingBaseUrl: string;
  apiBaseUrl: string | null;
  validationIssues: string[];
}

function loadPublicEnv(): PublicEnvConfig {
  const raw = {
    NEXT_PUBLIC_APP_NAME: process.env.NEXT_PUBLIC_APP_NAME || undefined,
    NEXT_PUBLIC_APP_TAGLINE: process.env.NEXT_PUBLIC_APP_TAGLINE || undefined,
    NEXT_PUBLIC_DEFAULT_LOCALE: process.env.NEXT_PUBLIC_DEFAULT_LOCALE || undefined,
    NEXT_PUBLIC_MAP_STYLE_URL: process.env.NEXT_PUBLIC_MAP_STYLE_URL ?? "",
    NEXT_PUBLIC_MAP_ATTRIBUTION: process.env.NEXT_PUBLIC_MAP_ATTRIBUTION || undefined,
    NEXT_PUBLIC_GEOCODING_PROVIDER: process.env.NEXT_PUBLIC_GEOCODING_PROVIDER || undefined,
    NEXT_PUBLIC_GEOCODING_BASE_URL: process.env.NEXT_PUBLIC_GEOCODING_BASE_URL ?? "",
    NEXT_PUBLIC_API_BASE_URL: process.env.NEXT_PUBLIC_API_BASE_URL ?? "",
  };

  const parsed = envSchema.safeParse(raw);

  if (!parsed.success) {
    const issues = parsed.error.issues.map(
      (issue) => `${issue.path.join(".")}: ${issue.message}`
    );
    return {
      appName: "LOCAL FALCON V3",
      appTagline: "Discover Local Demand. Win More Business.",
      defaultLocale: "en",
      mapStyleUrl: DEFAULT_MAP_STYLE_URL,
      mapAttribution: DEFAULT_MAP_ATTRIBUTION,
      geocodingProvider: "nominatim",
      geocodingBaseUrl: DEFAULT_GEOCODING_BASE_URL,
      apiBaseUrl: null,
      validationIssues: issues,
    };
  }

  return {
    appName: parsed.data.NEXT_PUBLIC_APP_NAME,
    appTagline: parsed.data.NEXT_PUBLIC_APP_TAGLINE,
    defaultLocale: parsed.data.NEXT_PUBLIC_DEFAULT_LOCALE,
    mapStyleUrl: parsed.data.NEXT_PUBLIC_MAP_STYLE_URL ?? DEFAULT_MAP_STYLE_URL,
    mapAttribution: parsed.data.NEXT_PUBLIC_MAP_ATTRIBUTION ?? DEFAULT_MAP_ATTRIBUTION,
    geocodingProvider: parsed.data.NEXT_PUBLIC_GEOCODING_PROVIDER,
    geocodingBaseUrl: parsed.data.NEXT_PUBLIC_GEOCODING_BASE_URL ?? DEFAULT_GEOCODING_BASE_URL,
    apiBaseUrl: parsed.data.NEXT_PUBLIC_API_BASE_URL ?? null,
    validationIssues: [],
  };
}

export const publicEnv: PublicEnvConfig = loadPublicEnv();
